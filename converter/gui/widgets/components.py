"""
gui/widgets/components.py — Reusable UI components.

Each component accepts a `theme` kwarg and exposes an `apply_theme(theme)`
method so the app can re-skin everything on a theme switch without rebuilding.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional
from dataclasses import dataclass

from ..theme import Theme


# ── Helpers ──────────────────────────────────────────────────────────────────

def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))  # type: ignore


def _blend(color: str, alpha: float, bg: str = "#000000") -> str:
    """Alpha-composite `color` over `bg` (for simulated hover states)."""
    r1, g1, b1 = _hex_to_rgb(color)
    r2, g2, b2 = _hex_to_rgb(bg)
    r = int(r1 * alpha + r2 * (1 - alpha))
    g = int(g1 * alpha + g2 * (1 - alpha))
    b = int(b1 * alpha + b2 * (1 - alpha))
    return f"#{r:02x}{g:02x}{b:02x}"


# ── JobItem ───────────────────────────────────────────────────────────────────

@dataclass
class JobDisplayInfo:
    job_id: str
    filename: str
    status: str          # "pending" | "running" | "done" | "error" | "cancelled"
    output_fmt: str
    progress: float = 0.0   # 0.0 – 1.0


class JobItem(tk.Frame):
    """Single row in the jobs queue sidebar."""

    STATUS_DOTS = {
        "pending":   lambda t: t.pending,
        "running":   lambda t: t.accent,
        "done":      lambda t: t.success,
        "error":     lambda t: t.danger,
        "cancelled": lambda t: t.fg_muted,
    }

    def __init__(
        self,
        parent: tk.Widget,
        info: JobDisplayInfo,
        theme: Theme,
        on_select: Callable[[str], None],
        **kwargs,
    ):
        super().__init__(parent, **kwargs)
        self._info = info
        self._theme = theme
        self._on_select = on_select
        self._selected = False
        self._build()
        self.apply_theme(theme)
        self.bind("<Button-1>", self._handle_click)
        for child in self.winfo_children():
            child.bind("<Button-1>", self._handle_click)

    # ── Build ─────────────────────────────────────────────────────────

    def _build(self):
        self._accent_bar = tk.Frame(self, width=2)
        self._accent_bar.pack(side="left", fill="y")

        inner = tk.Frame(self)
        inner.pack(side="left", fill="both", expand=True, padx=(8, 10), pady=8)
        inner.bind("<Button-1>", self._handle_click)

        top_row = tk.Frame(inner)
        top_row.pack(fill="x")
        top_row.bind("<Button-1>", self._handle_click)

        self._lbl_name = tk.Label(top_row, anchor="w", font=("", 12))
        self._lbl_name.pack(side="left", fill="x", expand=True)
        self._lbl_name.bind("<Button-1>", self._handle_click)

        self._lbl_badge = tk.Label(top_row, font=("", 9), padx=5, pady=1)
        self._lbl_badge.pack(side="right")
        self._lbl_badge.bind("<Button-1>", self._handle_click)

        meta_row = tk.Frame(inner)
        meta_row.pack(fill="x", pady=(2, 0))
        meta_row.bind("<Button-1>", self._handle_click)

        self._canvas_dot = tk.Canvas(meta_row, width=8, height=8, highlightthickness=0)
        self._canvas_dot.pack(side="left", padx=(0, 4))
        self._canvas_dot.bind("<Button-1>", self._handle_click)

        self._lbl_meta = tk.Label(meta_row, anchor="w", font=("", 10))
        self._lbl_meta.pack(side="left")
        self._lbl_meta.bind("<Button-1>", self._handle_click)

    # ── Public ────────────────────────────────────────────────────────

    def update_info(self, info: JobDisplayInfo):
        self._info = info
        self.apply_theme(self._theme)

    def set_selected(self, selected: bool):
        self._selected = selected
        self.apply_theme(self._theme)

    def apply_theme(self, theme: Theme):
        self._theme = theme
        t = theme

        bg = t.bg_active if self._selected else t.bg_sidebar
        self.configure(bg=bg)
        self._accent_bar.configure(
            bg=t.accent if self._selected else t.bg_sidebar
        )

        for w in self.winfo_children():
            try:
                w.configure(bg=bg)
            except tk.TclError:
                pass

        # Recurse into inner frames
        def _repaint(widget, color):
            try:
                widget.configure(bg=color)
            except tk.TclError:
                pass
            for ch in widget.winfo_children():
                _repaint(ch, color)

        _repaint(self, bg)
        self._accent_bar.configure(bg=t.accent if self._selected else bg)

        # Name label
        name = self._info.filename
        if len(name) > 22:
            name = name[:19] + "…"
        self._lbl_name.configure(
            text=name,
            fg=t.fg_primary,
            bg=bg,
            font=("", 12, "bold" if self._selected else "normal"),
        )

        # Badge
        status = self._info.status
        if status == "running":
            badge_text = f"{int(self._info.progress * 100)}%"
            badge_bg, badge_fg = t.accent_dim, t.accent_text
        elif status == "done":
            badge_text = "done"
            badge_bg, badge_fg = t.success_dim, t.success_text
        elif status == "error":
            badge_text = "error"
            badge_bg, badge_fg = t.danger_dim, t.danger_text
        elif status == "cancelled":
            badge_text = "–"
            badge_bg, badge_fg = bg, t.fg_muted
        else:
            badge_text = ""
            badge_bg, badge_fg = bg, t.fg_muted

        self._lbl_badge.configure(
            text=badge_text, bg=badge_bg, fg=badge_fg
        )

        # Meta label
        fmt_part = f" · {self._info.output_fmt.upper()}" if self._info.output_fmt else ""
        self._lbl_meta.configure(
            text=f"{status}{fmt_part}",
            fg=t.fg_muted,
            bg=bg,
            font=("", 10),
        )

        # Status dot
        dot_color = self.STATUS_DOTS.get(status, lambda t: t.pending)(t)
        self._canvas_dot.configure(bg=bg)
        self._canvas_dot.delete("all")
        self._canvas_dot.create_oval(1, 1, 7, 7, fill=dot_color, outline="")

    # ── Events ────────────────────────────────────────────────────────

    def _handle_click(self, _event=None):
        self._on_select(self._info.job_id)


# ── PipelineBar ───────────────────────────────────────────────────────────────

class PipelineBar(tk.Frame):
    """
    Read → Encode → Write node diagram with progress bar beneath.
    stage: 0 = idle, 1 = read active, 2 = encode active, 3 = write active, 4 = done
    """

    STAGES = ["Read", "Encode", "Write"]

    def __init__(self, parent: tk.Widget, theme: Theme, **kwargs):
        super().__init__(parent, **kwargs)
        self._theme = theme
        self._stage = 0
        self._progress = 0.0
        self._label_text = ""
        self._right_text = ""
        self._build()
        self.apply_theme(theme)

    # ── Build ─────────────────────────────────────────────────────────

    def _build(self):
        # Nodes row
        nodes_frame = tk.Frame(self)
        nodes_frame.pack(fill="x", pady=(0, 10))

        self._node_canvases: list[tk.Canvas] = []
        self._node_labels: list[tk.Label] = []
        self._line_canvases: list[tk.Canvas] = []

        for i, stage_name in enumerate(self.STAGES):
            col = tk.Frame(nodes_frame)
            col.pack(side="left", expand=True)

            c = tk.Canvas(col, width=36, height=36, highlightthickness=0)
            c.pack()
            self._node_canvases.append(c)

            lbl = tk.Label(col, text=stage_name, font=("", 10))
            lbl.pack()
            self._node_labels.append(lbl)

            if i < len(self.STAGES) - 1:
                line = tk.Canvas(nodes_frame, height=2, highlightthickness=0)
                line.pack(side="left", expand=True, fill="x", pady=(0, 22))
                self._line_canvases.append(line)

        # Progress bar (custom Canvas-based for theme control)
        self._bar_canvas = tk.Canvas(self, height=4, highlightthickness=0)
        self._bar_canvas.pack(fill="x", pady=(0, 4))
        self._bar_canvas.bind("<Configure>", self._redraw_bar)

        # Labels row
        labels_frame = tk.Frame(self)
        labels_frame.pack(fill="x")

        self._lbl_left = tk.Label(labels_frame, font=("", 10), anchor="w")
        self._lbl_left.pack(side="left")

        self._lbl_right = tk.Label(labels_frame, font=("", 10), anchor="e")
        self._lbl_right.pack(side="right")

    # ── Public ────────────────────────────────────────────────────────

    def set_state(
        self,
        stage: int,
        progress: float,
        label_left: str = "",
        label_right: str = "",
    ):
        self._stage = stage
        self._progress = max(0.0, min(1.0, progress))
        self._label_text = label_left
        self._right_text = label_right
        self.apply_theme(self._theme)

    def apply_theme(self, theme: Theme):
        self._theme = theme
        t = theme

        self.configure(bg=t.bg_surface)
        for w in self.winfo_children():
            try:
                w.configure(bg=t.bg_surface)
            except tk.TclError:
                pass

        # Nodes
        for i, (canvas, label) in enumerate(
            zip(self._node_canvases, self._node_labels)
        ):
            canvas.configure(bg=t.bg_surface)
            canvas.delete("all")

            active = (self._stage == i + 1) or (self._stage == 4)
            done = self._stage > i + 1 or self._stage == 4

            if active or done:
                fill = t.accent_dim
                symbol_color = t.accent_text
            else:
                fill = t.bg_window
                symbol_color = t.pending

            canvas.create_oval(0, 0, 36, 36, fill=fill, outline="")
            # Simple icon text (unicode)
            icons = ["↓", "⚙", "↑"]
            canvas.create_text(18, 18, text=icons[i], fill=symbol_color, font=("", 14))
            label.configure(
                fg=t.accent_text if (active or done) else t.fg_muted,
                bg=t.bg_surface,
            )

        # Connector lines
        for i, line in enumerate(self._line_canvases):
            line.configure(bg=t.bg_surface)
            line.delete("all")
            active_line = self._stage > i + 1 or self._stage == 4
            color = t.accent_line if active_line else t.border
            line.create_rectangle(0, 0, 9999, 2, fill=color, outline="")

        # Progress bar
        self._redraw_bar()

        # Labels
        self._lbl_left.configure(
            text=self._label_text, fg=t.fg_muted, bg=t.bg_surface
        )
        self._lbl_right.configure(
            text=self._right_text, fg=t.fg_muted, bg=t.bg_surface
        )

    def _redraw_bar(self, _event=None):
        t = self._theme
        c = self._bar_canvas
        c.configure(bg=t.bg_surface)
        c.delete("all")
        w = c.winfo_width() or 300
        c.create_rectangle(0, 0, w, 4, fill=t.progress_track, outline="")
        fill_w = int(w * self._progress)
        if fill_w > 0:
            c.create_rectangle(0, 0, fill_w, 4, fill=t.progress_fill, outline="")


# ── FileField ─────────────────────────────────────────────────────────────────

class FileField(tk.Frame):
    """Displays a file path with icon prefix and muted metadata line."""

    def __init__(
        self,
        parent: tk.Widget,
        theme: Theme,
        icon: str = "📄",
        filename: str = "No file selected",
        meta: str = "",
        accent: bool = False,
        **kwargs,
    ):
        super().__init__(parent, **kwargs)
        self._theme = theme
        self._accent = accent
        self._build(icon, filename, meta)
        self.apply_theme(theme)

    def _build(self, icon: str, filename: str, meta: str):
        self._lbl_icon = tk.Label(self, text=icon, font=("", 16))
        self._lbl_icon.pack(side="left", padx=(10, 8))

        info = tk.Frame(self)
        info.pack(side="left", fill="both", expand=True, pady=8)

        self._lbl_name = tk.Label(
            info, text=filename, anchor="w", font=("", 12)
        )
        self._lbl_name.pack(fill="x")

        self._lbl_meta = tk.Label(
            info, text=meta, anchor="w", font=("", 10)
        )
        self._lbl_meta.pack(fill="x")

    def update_content(self, icon: str, filename: str, meta: str):
        self._lbl_icon.configure(text=icon)
        self._lbl_name.configure(text=filename)
        self._lbl_meta.configure(text=meta)

    def apply_theme(self, theme: Theme):
        self._theme = theme
        t = theme

        border_color = t.accent if self._accent else t.border
        self.configure(
            bg=t.bg_surface,
            highlightbackground=border_color,
            highlightthickness=1,
        )
        for w in (self._lbl_icon, self._lbl_name, self._lbl_meta):
            try:
                w.configure(bg=t.bg_surface)
            except tk.TclError:
                pass

        self._lbl_icon.configure(
            fg=t.accent if self._accent else t.fg_muted
        )
        self._lbl_name.configure(fg=t.fg_primary)
        self._lbl_meta.configure(fg=t.fg_muted)


# ── OptionRow ─────────────────────────────────────────────────────────────────

class OptionRow(tk.Frame):
    """A labeled OptionMenu (dropdown) row for format/codec selection."""

    def __init__(
        self,
        parent: tk.Widget,
        theme: Theme,
        label: str,
        choices: list[str],
        default: str | None = None,
        on_change: Callable[[str], None] | None = None,
        **kwargs,
    ):
        super().__init__(parent, **kwargs)
        self._theme = theme
        self._var = tk.StringVar(value=default or (choices[0] if choices else ""))
        self._on_change = on_change
        self._build(label, choices)
        self.apply_theme(theme)
        if on_change:
            self._var.trace_add("write", lambda *_: on_change(self._var.get()))

    def _build(self, label: str, choices: list[str]):
        self._lbl = tk.Label(self, text=label, font=("", 10), anchor="w")
        self._lbl.pack(fill="x", padx=14, pady=(10, 2))

        self._menu = tk.OptionMenu(self, self._var, *choices)
        self._menu.configure(
            relief="flat", borderwidth=0,
            anchor="w", font=("", 12),
        )
        self._menu.pack(fill="x", padx=10, pady=(0, 10))

    @property
    def value(self) -> str:
        return self._var.get()

    def set_value(self, v: str):
        self._var.set(v)

    def apply_theme(self, theme: Theme):
        self._theme = theme
        t = theme
        self.configure(
            bg=t.bg_surface,
            highlightbackground=t.border,
            highlightthickness=1,
        )
        self._lbl.configure(bg=t.bg_surface, fg=t.fg_muted)
        self._menu.configure(
            bg=t.combo_bg, fg=t.combo_fg,
            activebackground=t.bg_hover,
            activeforeground=t.fg_primary,
        )
        self._menu["menu"].configure(
            bg=t.combo_bg, fg=t.combo_fg,
            activebackground=t.accent,
            activeforeground=t.btn_primary_fg,
        )


# ── ThemedButton ─────────────────────────────────────────────────────────────

class ThemedButton(tk.Label):
    """
    Clickable label styled as a button.  variant: "primary" | "secondary" | "danger"
    Using Label instead of Button gives full control over background color.
    """

    def __init__(
        self,
        parent: tk.Widget,
        theme: Theme,
        text: str,
        variant: str = "secondary",
        command: Callable | None = None,
        **kwargs,
    ):
        super().__init__(parent, text=text, cursor="hand2", **kwargs)
        self._theme = theme
        self._variant = variant
        self._command = command
        self._pressed = False
        self.apply_theme(theme)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def apply_theme(self, theme: Theme):
        self._theme = theme
        t = theme
        if self._variant == "primary":
            bg, fg = t.btn_primary_bg, t.btn_primary_fg
        elif self._variant == "danger":
            bg, fg = t.btn_danger_bg, t.btn_danger_fg
        else:
            bg, fg = t.btn_secondary_bg, t.btn_secondary_fg
        self.configure(
            bg=bg, fg=fg, font=("", 12),
            padx=14, pady=6,
            relief="flat",
            highlightbackground=t.btn_secondary_border
            if self._variant != "primary"
            else bg,
            highlightthickness=1,
        )

    def _on_press(self, _e=None):
        self._pressed = True

    def _on_release(self, _e=None):
        if self._pressed and self._command:
            self._command()
        self._pressed = False
