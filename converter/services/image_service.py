"""
ImageService: orquesta la ejecución de ImageJob.
"""
import asyncio
from pathlib import Path
from typing import Optional

from ..core import models as m
from ..core import image_core
from ..core.exceptions import ConverterError, ConversionCancelled


class ImageService:
    async def convert(self, job: m.ImageJob) -> m.ConversionResult:
        loop = asyncio.get_running_loop()
        job.status = m.JobStatus.RUNNING

        # El token se almacena en el job para que cancel() pueda activarlo
        cancel = m.CancellationToken()
        job._cancel_token = cancel  # type: ignore[attr-defined]

        def _run():
            return image_core.run_conversion(job, cancel=cancel)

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
            # La Task de asyncio fue cancelada: activar el token para que el
            # hilo del executor deje de trabajar en la próxima iteración
            cancel.cancel()
            job.status = m.JobStatus.CANCELLED
            raise
        except Exception:
            job.status = m.JobStatus.ERROR
            raise

    def make_job(
        self,
        input_path: str,
        output_path: str,
        max_size_kb: Optional[int] = None,
    ) -> m.ImageJob:
        return m.ImageJob(
            input_path=Path(input_path),
            output_path=Path(output_path),
            max_size_kb=max_size_kb,
        )
