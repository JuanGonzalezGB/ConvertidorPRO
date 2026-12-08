class ConverterError(Exception):
    """Base para todos los errores del dominio."""


class InputFileNotFound(ConverterError):
    def __init__(self, path):
        super().__init__(f"Archivo de entrada no encontrado: {path}")


class FFmpegNotFound(ConverterError):
    def __init__(self):
        super().__init__(
            "ffmpeg no está instalado o no se encuentra en el PATH. "
            "Consulta el README para instrucciones de instalación."
        )


class ConversionFailed(ConverterError):
    def __init__(self, returncode: int, stderr: str = ""):
        super().__init__(f"ffmpeg terminó con código {returncode}. {stderr[:200]}")
        self.returncode = returncode
        self.stderr = stderr


class ConversionCancelled(ConverterError):
    def __init__(self):
        super().__init__("Conversión cancelada por el usuario")


class UnsupportedFormat(ConverterError):
    def __init__(self, ext: str):
        super().__init__(f"Formato no soportado: {ext}")
