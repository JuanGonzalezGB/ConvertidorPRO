"""
VideoService: orquesta la ejecución de VideoJob.
Corre ffmpeg en un hilo executor para no bloquear el event loop.
"""
import asyncio
from pathlib import Path
from typing import Callable, Optional

from ..core import models as m
from ..core import video_core
from ..core.exceptions import ConverterError, ConversionCancelled, FFmpegNotFound


class VideoService:
    def __init__(self) -> None:
        try:
            encoder, hw = video_core.detect_best_encoder()
        except FFmpegNotFound:
            raise
        self.default_encoder = encoder
        self.default_hw      = hw

    async def convert(
        self,
        job: m.VideoJob,
        on_progress: Optional[Callable[[m.ProgressEvent], None]] = None,
    ) -> m.ConversionResult:
        loop = asyncio.get_running_loop()
        job.status = m.JobStatus.RUNNING

        cancel = m.CancellationToken()
        job._cancel_token = cancel  # type: ignore[attr-defined]

        def _run():
            return video_core.run_conversion(job, on_progress=on_progress, cancel=cancel)

        try:
            result = await loop.run_in_executor(None, _run)
            job.status = m.JobStatus.DONE
            return result
        except ConversionCancelled:
            job.status = m.JobStatus.CANCELLED
            raise
        except ConverterError:
            job.status = m.JobStatus.ERROR
            raise
        except asyncio.CancelledError:
            cancel.cancel()
            job.status = m.JobStatus.CANCELLED
            raise
        except Exception:
            job.status = m.JobStatus.ERROR
            raise
        finally:
            if job.status in (m.JobStatus.RUNNING, m.JobStatus.PENDING):
                job.status = m.JobStatus.CANCELLED

    def make_job(self, input_path: str, output_path: str) -> m.VideoJob:
        return m.VideoJob(
            input_path=Path(input_path),
            output_path=Path(output_path),
        )
