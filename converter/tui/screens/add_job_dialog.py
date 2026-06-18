from pathlib import Path
from typing import Optional, Union

from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, RadioButton, RadioSet
from textual.containers import Horizontal, Vertical

from ...core.models import ImageJob, JobType, VideoJob


class AddJobDialog(ModalScreen):
    """
    Modal para agregar o editar un trabajo de conversión.

    Si se pasa `job` al constructor, el diálogo se abre en modo edición
    con todos los campos precargados y el botón dice "Guardar cambios".
    Si no, es un diálogo de creación normal.
    """

    BINDINGS = [
        ("escape", "dismiss(None)", "Cancelar"),
    ]

    def __init__(self, job: Optional[Union[VideoJob, ImageJob]] = None) -> None:
        super().__init__()
        self._job = job  # None → modo agregar; job → modo editar

    def compose(self) -> ComposeResult:
        job = self._job
        is_edit = job is not None
        is_image = is_edit and job.job_type == JobType.IMAGE

        # Valores iniciales
        source_val   = str(job.input_path)  if is_edit else ""
        dest_val     = str(job.output_path) if is_edit else ""
        max_size_val = str(job.max_size_kb) if (is_edit and is_image and job.max_size_kb) else ""  # type: ignore[union-attr]

        title  = "Editar trabajo" if is_edit else "Agregar trabajo"
        btn_ok = "Guardar cambios" if is_edit else "Agregar"

        with Vertical(id="dialog-container"):
            yield Label(title, id="dialog-title")

            yield Label("Archivo de entrada", classes="dialog-label")
            yield Input(value=source_val, placeholder="/ruta/al/archivo.mp4", id="input-source")

            yield Label("Archivo de salida", classes="dialog-label")
            yield Input(value=dest_val, placeholder="/ruta/al/resultado.mkv", id="input-dest")

            yield Label("Tipo", id="dialog-type-label")
            with RadioSet(id="job-type"):
                yield RadioButton("Video / Audio", value=not is_image, id="rb-video")
                yield RadioButton("Imagen",        value=is_image,     id="rb-image")

            with Horizontal(id="size-row"):
                yield Label("Tamaño máx. (KB, solo imagen):", id="size-label")
                yield Input(value=max_size_val, placeholder="ej: 500", id="input-max-size")

            with Horizontal(classes="dialog-buttons"):
                yield Button("Cancelar",  variant="default", id="btn-cancel",  classes="secondary")
                yield Button(btn_ok,      variant="primary",  id="btn-confirm", classes="primary")

    def on_mount(self) -> None:
        self.query_one("#input-source", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
            return

        source  = self.query_one("#input-source",  Input).value.strip()
        dest    = self.query_one("#input-dest",     Input).value.strip()
        rb_set  = self.query_one("#job-type",       RadioSet)
        max_str = self.query_one("#input-max-size", Input).value.strip()

        if not source or not dest:
            self.query_one("#input-source", Input).focus()
            return

        job_type = "image" if rb_set.pressed_index == 1 else "video"
        max_size: Optional[int] = None
        if job_type == "image" and max_str.isdigit():
            max_size = int(max_str)

        self.dismiss({
            "source":   source,
            "dest":     dest,
            "job_type": job_type,
            "max_size": max_size,
        })
