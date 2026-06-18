"""
Lógica pura de conversión y compresión de imágenes.
No imprime nada. No lee sys.argv.
"""
import os
from pathlib import Path
from typing import Optional

from PIL import Image

from .exceptions import ConversionCancelled, InputFileNotFound, UnsupportedFormat
from .models import CancellationToken, ConversionResult, ImageJob

SUPPORTED_FORMATS = {
    ".jpg", ".jpeg", ".png", ".webp",
    ".bmp", ".tiff", ".tif", ".gif",
}


def infer_format(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    return "jpeg" if ext == "jpg" else ext


def _save(img: Image.Image, output_path: Path, fmt: str, quality: int = 95) -> None:
    if fmt in ("jpg", "jpeg"):
        img.convert("RGB").save(output_path, format="JPEG", quality=quality, optimize=True)
    elif fmt == "webp":
        img.save(output_path, format="WEBP", quality=quality, method=6)
    elif fmt == "png":
        img.save(output_path, format="PNG", optimize=True)
    else:
        img.save(output_path)


def _compress_to_target(
    img: Image.Image,
    output_path: Path,
    fmt: str,
    max_size_kb: int,
    cancel: Optional[CancellationToken] = None,
) -> None:
    quality = 95
    width, height = img.size

    while True:
        # Punto de cancelación cooperativa — se comprueba antes de cada guardado
        if cancel and cancel.is_cancelled:
            # Borrar el archivo parcial si existe
            if output_path.exists():
                output_path.unlink(missing_ok=True)
            raise ConversionCancelled()

        _save(img, output_path, fmt, quality)
        size_kb = output_path.stat().st_size / 1024

        if size_kb <= max_size_kb:
            break

        if fmt in ("jpg", "jpeg", "webp") and quality > 20:
            quality -= 5
        else:
            width  = int(width  * 0.9)
            height = int(height * 0.9)
            if width < 100 or height < 100:
                break
            img = img.resize((width, height), Image.LANCZOS)


def run_conversion(
    job: ImageJob,
    cancel: Optional[CancellationToken] = None,
) -> ConversionResult:
    """
    Convierte o comprime una imagen.
    cancel: token de cancelación cooperativa — se comprueba entre iteraciones.
    Lanza ConversionCancelled si se activa antes o durante la compresión.
    """
    # Comprobar cancelación antes de empezar
    if cancel and cancel.is_cancelled:
        raise ConversionCancelled()

    if not job.input_path.exists():
        raise InputFileNotFound(job.input_path)

    ext = job.output_path.suffix.lower()
    if ext not in SUPPORTED_FORMATS:
        raise UnsupportedFormat(ext)

    fmt = infer_format(job.output_path)
    img = Image.open(job.input_path)

    if job.max_size_kb:
        _compress_to_target(img, job.output_path, fmt, job.max_size_kb, cancel=cancel)
    else:
        # Sin compresión iterativa: un solo guardado — comprobar antes de escribir
        if cancel and cancel.is_cancelled:
            raise ConversionCancelled()
        _save(img, job.output_path, fmt)

    size_kb = job.output_path.stat().st_size / 1024
    return ConversionResult(
        output_path=job.output_path,
        final_size_kb=size_kb,
        encoder_used=fmt.upper(),
    )
