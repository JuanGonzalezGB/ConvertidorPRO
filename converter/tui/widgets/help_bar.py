"""
HelpBar — barra de ayuda adaptativa.

Tres niveles según el ancho disponible:
  FULL  (≥ 100 cols): tecla + descripción para cada atajo
  MINI  (≥ 60 cols) : solo las teclas + " ? ayuda"
  ICON  (< 60 cols) : solo " ? "
"""
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widget import Widget
from textual.widgets import Label

# Atajos en orden de prioridad visual
_FULL = [
    ("a",       "Agregar"),
    ("e",       "Editar"),
    ("del/d",   "Eliminar"),
    ("s",       "Iniciar"),
    ("c",       "Cancelar"),
    ("ctrl+l",  "Limpiar"),
    ("?",       "Ayuda"),
    ("q",       "Salir"),
]

_MINI_KEYS = ["a", "e", "d", "s", "c", "?", "q"]

THRESHOLD_FULL = 100
THRESHOLD_MINI = 60


class HelpBar(Widget):
    """Barra de ayuda que se adapta al ancho disponible."""

    DEFAULT_CSS = """
    HelpBar {
        height: 1;
        layout: horizontal;
    }
    """

    def __init__(self) -> None:
        super().__init__(id="help-bar")
        self._current_mode: str = ""   # "full" | "mini" | "icon"

    def compose(self) -> ComposeResult:
        # Se renderizan vacío; _rebuild lo llena en on_mount y on_resize
        yield Label("", id="help-bar-content")

    def on_mount(self) -> None:
        self._rebuild(self.app.size.width)

    def on_resize(self, event) -> None:
        self._rebuild(event.size.width)

    def _rebuild(self, width: int) -> None:
        mode = self._mode_for(width)
        if mode == self._current_mode:
            return  # sin cambios, no redibujar
        self._current_mode = mode

        label = self.query_one("#help-bar-content", Label)

        if mode == "full":
            parts = []
            for key, desc in _FULL:
                parts.append(f"[bold cyan] {key} [/bold cyan][dim]{desc}  [/dim]")
            label.update("".join(parts))

        elif mode == "mini":
            parts = []
            for key in _MINI_KEYS:
                parts.append(f"[bold cyan] {key} [/bold cyan]")
            parts.append("[dim]  — ? para ayuda[/dim]")
            label.update("".join(parts))

        else:  # icon
            label.update("[bold cyan] ? [/bold cyan][dim]ayuda[/dim]")

    @staticmethod
    def _mode_for(width: int) -> str:
        if width >= THRESHOLD_FULL:
            return "full"
        if width >= THRESHOLD_MINI:
            return "mini"
        return "icon"
