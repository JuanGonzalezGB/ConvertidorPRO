from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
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
    Flag de cancelación cooperativa.
    El core lo consulta entre iteraciones; el servicio lo activa cuando
    el frontend cancela la Task de asyncio.
    """
    def __init__(self) -> None:
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    @property
    def is_cancelled(self) -> bool:
        return self._cancelled


def _fmt_seconds(s: float) -> str:
    s = int(s)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m}:{sec:02d}"
