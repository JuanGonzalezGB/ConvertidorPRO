from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Button, Label
from textual.containers import Vertical, Horizontal


# Tabla completa de atajos — fuente única de verdad
SHORTCUTS = [
    ("a",        "Agregar trabajo a la cola"),
    ("e",        "Editar trabajo seleccionado"),
    ("del / d",  "Eliminar trabajo seleccionado"),
    ("s",        "Iniciar / reintentar cola"),
    ("c",        "Cancelar trabajo en curso"),
    ("ctrl+l",   "Limpiar trabajos completados"),
    ("?",        "Mostrar esta ayuda"),
    ("q",        "Salir"),
]


class HelpDialog(ModalScreen):
    """Modal con todos los atajos de teclado."""

    BINDINGS = [
        ("escape,q,?", "dismiss", "Cerrar"),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog-container"):
            yield Label("Atajos de teclado", id="dialog-title")
            for key, desc in SHORTCUTS:
                with Horizontal(classes="help-row"):
                    yield Label(f" {key} ", classes="help-key")
                    yield Label(f"  {desc}", classes="help-desc")
            with Horizontal(classes="dialog-buttons"):
                yield Button("Cerrar", variant="primary", id="btn-close", classes="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss()
