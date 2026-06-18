"""
Converter TUI — aplicación principal.

Distribución:
┌─────────────────────────────────────────────────────┐
│  CONVERTER  vX.X                         [titlebar] │
├─────────────────────────────┬───────────────────────┤
│  Cola de trabajos           │  Trabajo activo        │
│  ┌──┬─────────────┬───┬──┐ │  archivo.mp4 → .mkv   │
│  │# │ Archivo     │ T │St│ │  Encoder: h264_nvenc   │
│  ├──┼─────────────┼───┼──┤ │  ████████░░░░  62%    │
│  │1 │ video.mp4   │ V │⏳│ │  0:34 / 0:55           │
│  │2 │ photo.jpg   │ I │✓ │ │                        │
│  └──┴─────────────┴───┴──┘ │  [mensajes de estado] │
├─────────────────────────────┴───────────────────────┤
│  Log de salida                                      │
├─────────────────────────────────────────────────────┤
│  a Agregar  del Eliminar  s Iniciar  q Salir         │
└─────────────────────────────────────────────────────┘
"""

import asyncio
from pathlib import Path
from typing import Optional, Union

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import (
    DataTable, Footer, Label, ProgressBar, RichLog, Static
)

from ..core.models import (
    ConversionResult, ImageJob, JobStatus, JobType,
    ProgressEvent, VideoJob,
)
from ..core.exceptions import ConverterError
from ..services.video_service import VideoService
from ..services.image_service import ImageService
from .screens.add_job_dialog import AddJobDialog
from .screens.help_dialog import HelpDialog
from .widgets.help_bar import HelpBar

VERSION = "1.0"

# Iconos de estado (caracteres ASCII seguros en cualquier terminal)
STATUS_ICON = {
    JobStatus.PENDING:   "[ ]",
    JobStatus.RUNNING:   "[~]",
    JobStatus.DONE:      "[+]",
    JobStatus.ERROR:     "[!]",
    JobStatus.CANCELLED: "[-]",
}

STATUS_LABEL = {
    JobStatus.PENDING:   "Pendiente",
    JobStatus.RUNNING:   "Convirtiendo",
    JobStatus.DONE:      "Listo",
    JobStatus.ERROR:     "Error",
    JobStatus.CANCELLED: "Cancelado",
}


class ConverterApp(App):
    """Aplicación principal de conversión de archivos."""

    CSS_PATH = "app.tcss"

    BINDINGS = [
        Binding("a",         "add_job",    "Agregar",    priority=True),
        Binding("e",         "edit_job",   "Editar",     priority=True),
        Binding("delete,d",  "remove_job", "Eliminar",   priority=True),
        Binding("s",         "start_queue","Iniciar",    priority=True),
        Binding("c",         "cancel_job", "Cancelar",   priority=True),
        Binding("ctrl+l",    "clear_done", "Limpiar ok", priority=True),
        Binding("question_mark", "show_help", "Ayuda",   priority=True),
        Binding("q",         "quit",       "Salir",      priority=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._jobs: list[Union[VideoJob, ImageJob]] = []
        self._video_svc = VideoService()
        self._image_svc = ImageService()
        self._queue_running = False
        self._active_job: Optional[Union[VideoJob, ImageJob]] = None
        self._active_future: Optional[asyncio.Task] = None

    # ─── Composición ─────────────────────────────────────────────────────────

    def compose(self) -> ComposeResult:
        yield Label(
            f"  CONVERTER {VERSION}  —  Conversor de video, audio e imágenes  ",
            id="titlebar"
        )

        with Horizontal(id="main-layout"):
            # Panel izquierdo — cola
            with Vertical(id="left-panel"):
                yield Label(" Cola de trabajos", id="queue-title")
                yield DataTable(id="job-table", cursor_type="row")

            # Panel derecho — detalles del trabajo activo
            with Vertical(id="right-panel"):
                yield Label(" Trabajo activo", id="detail-title")
                with Vertical(id="detail-body"):
                    yield Static("Sin trabajo activo", id="detail-filename")
                    yield Static("",                   id="detail-info")
                    yield Static("",                   id="detail-encoder")
                    yield ProgressBar(total=100, id="progress-bar", show_eta=False)
                    yield Static("",                   id="progress-label")
                    yield Static("",                   id="status-message")

        yield Label(" Registro", id="log-title")
        yield RichLog(id="output-log", highlight=True, markup=True, wrap=True)
        yield HelpBar()

    # ─── Montaje ──────────────────────────────────────────────────────────────

    def on_mount(self) -> None:
        # Columnas de la tabla
        table = self.query_one("#job-table", DataTable)
        table.add_columns("#", "Archivo entrada", "Salida", "T", "Estado")
        table.cursor_type = "row"

        # Encoder disponible en el log
        enc   = self._video_svc.default_encoder
        hw    = self._video_svc.default_hw
        self._log(f"[cyan]Listo.[/cyan] Encoder de video: [bold]{enc}[/bold] ({hw})")

        # Ocultar barra de progreso hasta que haya trabajo activo
        self.query_one("#progress-bar", ProgressBar).update(progress=0)

    # ─── Acciones ─────────────────────────────────────────────────────────────

    def action_add_job(self) -> None:
        self.push_screen(AddJobDialog(), callback=self._on_dialog_result)

    def _on_dialog_result(self, result) -> None:
        if result is None:
            return
        if result["job_type"] == "video":
            job = self._video_svc.make_job(result["source"], result["dest"])
        else:
            job = self._image_svc.make_job(
                result["source"], result["dest"], result.get("max_size")
            )
        self._jobs.append(job)
        self._refresh_table()
        self._log(
            f"[cyan]Agregado:[/cyan] {Path(result['source']).name} "
            f"→ {Path(result['dest']).name}"
        )

    def action_remove_job(self) -> None:
        table = self.query_one("#job-table", DataTable)
        if table.row_count == 0:
            return
        row_key = table.cursor_row
        if row_key >= len(self._jobs):
            return
        job = self._jobs[row_key]
        if job.status == JobStatus.RUNNING:
            self._log("[amber]No se puede eliminar un trabajo en curso.[/amber]")
            return
        name = job.input_path.name
        self._jobs.pop(row_key)
        self._refresh_table()
        self._log(f"[amber]Eliminado:[/amber] {name}")

    def action_edit_job(self) -> None:
        table = self.query_one("#job-table", DataTable)
        if table.row_count == 0:
            return
        row_idx = table.cursor_row
        if row_idx >= len(self._jobs):
            return
        job = self._jobs[row_idx]
        if job.status == JobStatus.RUNNING:
            self._log("[amber]No se puede editar un trabajo en curso.[/amber]")
            return
        self.push_screen(
            AddJobDialog(job=job),
            callback=lambda result: self._on_edit_result(result, row_idx),
        )

    def _on_edit_result(self, result, row_idx: int) -> None:
        if result is None:
            return
        old_job = self._jobs[row_idx]

        # Construir el job nuevo con los datos editados
        if result["job_type"] == "video":
            new_job = self._video_svc.make_job(result["source"], result["dest"])
        else:
            new_job = self._image_svc.make_job(
                result["source"], result["dest"], result.get("max_size")
            )

        # Reemplazar en la misma posición y resetear a PENDING
        new_job.status = JobStatus.PENDING
        self._jobs[row_idx] = new_job
        self._refresh_table()
        self._log(
            f"[cyan]Editado:[/cyan] {new_job.input_path.name} "
            f"→ {new_job.output_path.name}"
        )

    def action_start_queue(self) -> None:
        if self._queue_running:
            self._log("[amber]La cola ya está en marcha.[/amber]")
            return
        # Reintentar cancelados y con error resetéandolos a PENDING
        retried = 0
        for job in self._jobs:
            if job.status in (JobStatus.CANCELLED, JobStatus.ERROR):
                job.status = JobStatus.PENDING
                retried += 1
        if retried:
            self._refresh_table()
            self._log(f"[cyan]Reintentando {retried} trabajo(s) cancelado(s)/con error.[/cyan]")

        pending = [j for j in self._jobs if j.status == JobStatus.PENDING]
        if not pending:
            self._log("[amber]No hay trabajos pendientes.[/amber]")
            return
        self._process_queue()

    def action_cancel_job(self) -> None:
        if self._active_future and not self._active_future.done():
            self._active_future.cancel()
            if self._active_job:
                self._active_job.status = JobStatus.CANCELLED
                self._refresh_table()
                self._log(
                    f"[amber]Cancelado:[/amber] {self._active_job.input_path.name}"
                )

    def action_clear_done(self) -> None:
        before = len(self._jobs)
        self._jobs = [j for j in self._jobs if j.status != JobStatus.DONE]
        removed = before - len(self._jobs)
        self._refresh_table()
        self._log(f"[cyan]Limpieza:[/cyan] {removed} trabajo(s) completado(s) eliminado(s).")

    def action_show_help(self) -> None:
        self.push_screen(HelpDialog())

    # ─── Cola ────────────────────────────────────────────────────────────────

    @work(exclusive=False)
    async def _process_queue(self) -> None:
        self._queue_running = True
        self._log("[cyan]Iniciando cola de conversión...[/cyan]")

        while True:
            pending = [j for j in self._jobs if j.status == JobStatus.PENDING]
            if not pending:
                break
            job = pending[0]
            self._active_job = job
            await self._run_single_job(job)

        self._queue_running = False
        self._active_job = None
        self._update_detail_idle()
        self._log("[green]Cola completada.[/green]")

    async def _run_single_job(self, job: Union[VideoJob, ImageJob]) -> None:
        name = job.input_path.name
        self._log(f"[cyan]Convirtiendo:[/cyan] {name}")
        self._update_detail_start(job)

        try:
            if job.job_type == JobType.VIDEO:
                task = asyncio.create_task(
                    self._video_svc.convert(job, on_progress=self._on_progress)
                )
            else:
                task = asyncio.create_task(
                    self._image_svc.convert(job)
                )
            self._active_future = task
            result: ConversionResult = await task
            self._on_job_done(job, result)

        except asyncio.CancelledError:
            pass
        except ConverterError as exc:
            self._on_job_error(job, str(exc))
        except Exception as exc:
            self._on_job_error(job, f"Error inesperado: {exc}")
        finally:
            self._refresh_table()

    # ─── Callbacks de progreso ────────────────────────────────────────────────

    def _on_progress(self, event: ProgressEvent) -> None:
        """Llamado desde el executor thread — usar call_from_thread."""
        self.call_from_thread(self._apply_progress, event)

    def _apply_progress(self, event: ProgressEvent) -> None:
        pct = event.percent
        self.query_one("#progress-bar",  ProgressBar).update(progress=pct)
        self.query_one("#progress-label", Static).update(
            f"{pct:5.1f}%  —  {event.elapsed_str} / {event.total_str}"
        )

    # ─── Finalización de trabajo ──────────────────────────────────────────────

    def _on_job_done(self, job: Union[VideoJob, ImageJob], result: ConversionResult) -> None:
        size = f"{result.final_size_kb:.1f} KB"
        enc  = result.encoder_used
        self._log(
            f"[green]Listo:[/green] {job.input_path.name} → "
            f"{result.output_path.name}  [{enc}]  {size}"
        )
        self.query_one("#progress-bar",  ProgressBar).update(progress=100)
        self.query_one("#progress-label", Static).update("100%  —  Completado")
        self.query_one("#status-message", Static).update(
            f"Guardado en {result.output_path}  ({size})"
        )

    def _on_job_error(self, job: Union[VideoJob, ImageJob], msg: str) -> None:
        self._log(f"[red]Error:[/red] {job.input_path.name}  —  {msg}")
        self.query_one("#status-message", Static).update(f"[!] {msg}")

    # ─── Actualización del panel de detalles ──────────────────────────────────

    def _update_detail_start(self, job: Union[VideoJob, ImageJob]) -> None:
        type_label = "Video/Audio" if job.job_type == JobType.VIDEO else "Imagen"
        self.query_one("#detail-filename", Static).update(
            f"{job.input_path.name}  →  {job.output_path.name}"
        )
        self.query_one("#detail-info", Static).update(
            f"Tipo: {type_label}   Entrada: {job.input_path.parent}"
        )
        encoder_text = ""
        if job.job_type == JobType.VIDEO and hasattr(job, "encoder") and job.encoder:
            encoder_text = f"Encoder: {job.encoder} ({job.hw_accel})"
        elif job.job_type == JobType.IMAGE and hasattr(job, "max_size_kb") and job.max_size_kb:
            encoder_text = f"Tamaño máximo: {job.max_size_kb} KB"
        self.query_one("#detail-encoder",  Static).update(encoder_text)
        self.query_one("#progress-label",  Static).update("0.0%")
        self.query_one("#status-message",  Static).update("En progreso...")
        self.query_one("#progress-bar",    ProgressBar).update(progress=0)

    def _update_detail_idle(self) -> None:
        self.query_one("#detail-filename", Static).update("Sin trabajo activo")
        self.query_one("#detail-info",     Static).update("")
        self.query_one("#detail-encoder",  Static).update("")
        self.query_one("#progress-label",  Static).update("")
        self.query_one("#status-message",  Static).update("")
        self.query_one("#progress-bar",    ProgressBar).update(progress=0)

    # ─── Tabla de trabajos ────────────────────────────────────────────────────

    def _refresh_table(self) -> None:
        table = self.query_one("#job-table", DataTable)
        table.clear()
        for i, job in enumerate(self._jobs, 1):
            type_ch = "V" if job.job_type == JobType.VIDEO else "I"
            icon    = STATUS_ICON[job.status]
            label   = STATUS_LABEL[job.status]
            table.add_row(
                str(i),
                _truncate(job.input_path.name, 30),
                _truncate(job.output_path.name, 22),
                type_ch,
                f"{icon} {label}",
            )

    # ─── Log ─────────────────────────────────────────────────────────────────

    def _log(self, msg: str) -> None:
        log = self.query_one("#output-log", RichLog)
        log.write(msg)


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"
