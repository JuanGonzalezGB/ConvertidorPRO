"""
Lógica pura de conversión de video/audio.
No imprime nada. No lee sys.argv.
Comunica el progreso mediante un callback opcional.
"""
import os
import re
import subprocess
from pathlib import Path
from typing import Callable, Optional

from .exceptions import ConversionCancelled, ConversionFailed, InputFileNotFound
from .models import CancellationToken, ConversionResult, ProgressEvent, VideoJob


# ─── Detección de encoders ────────────────────────────────────────────────────

def _available_encoders() -> str:
    result = subprocess.run(
        ["ffmpeg", "-encoders"],
        capture_output=True, text=True
    )
    return result.stdout.lower()


def detect_best_encoder() -> tuple[str, str]:
    """Devuelve (encoder, hw_label). Nunca falla — siempre hay CPU como fallback."""
    encoders = _available_encoders()
    if "h264_nvenc" in encoders:
        return "h264_nvenc", "NVIDIA"
    if "h264_qsv" in encoders:
        return "h264_qsv", "Intel"
    if "h264_amf" in encoders:
        return "h264_amf", "AMD"
    return "libx264", "CPU"


# ─── Codecs por formato ───────────────────────────────────────────────────────

def choose_codecs(output_path: Path, video_encoder: str) -> tuple[Optional[str], Optional[str]]:
    """Devuelve (video_codec, audio_codec). None significa 'sin stream de ese tipo'."""
    ext = output_path.suffix.lower()
    mapping = {
        ".mp4":  (video_encoder, "aac"),
        ".mov":  (video_encoder, "aac"),
        ".mkv":  (video_encoder, "aac"),
        ".webm": ("libvpx-vp9", "libopus"),
        ".mpg":  ("mpeg2video", "mp2"),
        ".mpeg": ("mpeg2video", "mp2"),
        ".avi":  ("mpeg4",      "mp3"),
        ".mp3":  (None,         "libmp3lame"),
        ".aac":  (None,         "aac"),
        ".ogg":  (None,         "libvorbis"),
        ".flac": (None,         "flac"),
    }
    return mapping.get(ext, (video_encoder, "aac"))


# ─── Duración ─────────────────────────────────────────────────────────────────

def get_duration(input_path: Path) -> Optional[float]:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(input_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    try:
        return float(result.stdout.strip())
    except (ValueError, AttributeError):
        return None


# ─── Parseo de tiempo ─────────────────────────────────────────────────────────

def _parse_time(t: str) -> float:
    h, m, s = t.split(":")
    return float(h) * 3600 + float(m) * 60 + float(s)


# ─── Conversión ───────────────────────────────────────────────────────────────

def run_conversion(
    job: VideoJob,
    on_progress: Optional[Callable[[ProgressEvent], None]] = None,
    cancel: Optional[CancellationToken] = None,
) -> ConversionResult:
    """
    Ejecuta ffmpeg de forma síncrona.
    cancel: cuando se activa, termina el proceso ffmpeg inmediatamente y
            borra el archivo de salida parcial.
    Llama a on_progress(ProgressEvent) cada vez que ffmpeg reporta avance.
    Lanza ConversionCancelled, ConversionFailed o InputFileNotFound según el caso.
    """
    if not job.input_path.exists():
        raise InputFileNotFound(job.input_path)

    encoder, hw = detect_best_encoder()
    job.encoder  = encoder
    job.hw_accel = hw

    v_codec, a_codec = choose_codecs(job.output_path, encoder)
    duration = get_duration(job.input_path)

    cmd = ["ffmpeg", "-y", "-i", str(job.input_path)]
    if v_codec:
        cmd += ["-c:v", v_codec]
    if a_codec:
        cmd += ["-c:a", a_codec]
    cmd.append(str(job.output_path))

    process = subprocess.Popen(
        cmd,
        stderr=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        text=True,
    )

    stderr_lines: list[str] = []
    for line in process.stderr:
        # Comprobar cancelación en cada línea de stderr de ffmpeg
        if cancel and cancel.is_cancelled:
            process.terminate()
            process.wait()
            if job.output_path.exists():
                job.output_path.unlink(missing_ok=True)
            raise ConversionCancelled()

        stderr_lines.append(line)
        if on_progress and duration:
            m = re.search(r"time=(\d+:\d+:\d+\.\d+)", line)
            if m:
                current = _parse_time(m.group(1))
                on_progress(ProgressEvent(current_seconds=current, total_seconds=duration))

    process.wait()

    # Comprobar cancelación también tras el wait (carrera improbable pero posible)
    if cancel and cancel.is_cancelled:
        if job.output_path.exists():
            job.output_path.unlink(missing_ok=True)
        raise ConversionCancelled()

    if process.returncode != 0:
        raise ConversionFailed(process.returncode, "".join(stderr_lines[-10:]))

    size_kb = job.output_path.stat().st_size / 1024
    return ConversionResult(
        output_path=job.output_path,
        final_size_kb=size_kb,
        encoder_used=f"{encoder} ({hw})",
    )
