"""
Lógica pura de conversión de video/audio.
No imprime nada. No lee sys.argv.
Comunica el progreso mediante un callback opcional.
"""
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional

from .exceptions import (
    ConversionCancelled, ConversionFailed, FFmpegNotFound, InputFileNotFound,
)
from .models import CancellationToken, ConversionResult, ProgressEvent, VideoJob


# ─── Detección de encoders ────────────────────────────────────────────────────

@lru_cache(maxsize=1)
def _available_encoders() -> str:
    """
    Detecta los encoders disponibles una sola vez por proceso.
    lru_cache garantiza que el subprocess de ffmpeg -encoders
    se lanza una única vez sin importar cuántas conversiones se encolen.
    """
    try:
        result = subprocess.run(
            ["ffmpeg", "-encoders"],
            capture_output=True, text=True
        )
        return result.stdout.lower()
    except FileNotFoundError:
        raise FFmpegNotFound()


@lru_cache(maxsize=1)
def detect_best_encoder() -> tuple[str, str]:
    """
    Devuelve (encoder, hw_label). Resultado cacheado — se evalúa una sola vez.
    Nunca falla: siempre hay CPU como fallback.
    """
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
    try:
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(input_path),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        return float(result.stdout.strip())
    except (ValueError, AttributeError, FileNotFoundError):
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

    - cancel: cuando se activa, termina ffmpeg y borra el archivo parcial.
    - on_progress: llamado desde este hilo cada vez que ffmpeg reporta avance.
    - Lanza FFmpegNotFound si ffmpeg no está instalado.
    - Lanza ConversionCancelled, ConversionFailed o InputFileNotFound según el caso.
    """
    if not job.input_path.exists():
        raise InputFileNotFound(job.input_path)

    # Reutiliza el resultado cacheado — no lanza un subprocess extra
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

    try:
        process = subprocess.Popen(
            cmd,
            stderr=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            text=True,
        )
    except FileNotFoundError:
        raise FFmpegNotFound()

    stderr_lines: list[str] = []
    try:
        for line in process.stderr:
            if cancel and cancel.is_cancelled:
                process.terminate()
                process.wait()
                raise ConversionCancelled()

            stderr_lines.append(line)
            if on_progress and duration:
                match = re.search(r"time=(\d+:\d+:\d+\.\d+)", line)
                if match:
                    current = _parse_time(match.group(1))
                    on_progress(ProgressEvent(current_seconds=current, total_seconds=duration))

        process.wait()

        # Comprobar cancelación tras el wait (carrera improbable pero posible)
        if cancel and cancel.is_cancelled:
            raise ConversionCancelled()

        if process.returncode != 0:
            raise ConversionFailed(process.returncode, "".join(stderr_lines[-10:]))

    except ConversionCancelled:
        job.output_path.unlink(missing_ok=True)
        raise

    size_kb = job.output_path.stat().st_size / 1024
    return ConversionResult(
        output_path=job.output_path,
        final_size_kb=size_kb,
        encoder_used=f"{encoder} ({hw})",
    )
