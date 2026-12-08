from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path
from threading import Event
from typing import Optional


class JobType(Enum):
    VIDEO = auto()
    IMAGE = auto()


class JobStatus(Enum):
    PENDING   = "pending"
    RUNNING   = "running"
    DONE      = "done"
    ERROR     = "error"
    CANCELLED = "cancelled"


@dataclass
class VideoJob:
    input_path: Path
    output_path: Path
    job_type: JobType = JobType.VIDEO
    status: JobStatus = JobStatus.PENDING
    encoder: str = ""
    hw_accel: str = ""


@dataclass
class ImageJob:
    input_path: Path
    output_path: Path
    max_size_kb: Optional[int] = None
    job_type: JobType = JobType.IMAGE
    status: JobStatus = JobStatus.PENDING


@dataclass
class ProgressEvent:
    current_seconds: float
    total_seconds: float

    @property
    def percent(self) -> float:
        if self.total_seconds <= 0:
            return 0.0
        return min(100.0, (self.current_seconds / self.total_seconds) * 100)

    @property
    def elapsed_str(self) -> str:
        return _fmt_seconds(self.current_seconds)

    @property
    def total_str(self) -> str:
        return _fmt_seconds(self.total_seconds)


@dataclass
class ConversionResult:
    output_path: Path
    final_size_kb: float
    encoder_used: str = ""


class CancellationToken:
    """
    Token de cancelación cooperativa thread-safe.

    Internamente usa threading.Event, que garantiza visibilidad entre hilos
    sin depender del GIL de CPython. El core lo consulta entre iteraciones;
    el servicio lo activa cuando el frontend cancela la Task de asyncio.

    Limitación conocida: cuando asyncio cancela la Task, el hilo del executor
    sigue vivo hasta detectar el token en su próxima iteración. No es posible
    esperar al executor desde un except CancelledError sin bloquear el event
    loop, por lo que esta pequeña ventana de solapamiento es inherente al
    patrón run_in_executor + cancelación cooperativa.
    """
    def __init__(self) -> None:
        self._event = Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()


def _fmt_seconds(s: float) -> str:
    s = int(s)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m}:{sec:02d}"
