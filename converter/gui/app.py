"""
gui/app.py — ConverterApp main window.

Architecture
────────────
  • Tkinter runs on the main thread (mandatory).
  • asyncio event loop runs on a dedicated background thread via AsyncRunner.
  • Service calls (`await service.convert(...)`) live entirely in that thread.
  • Progress callbacks arrive from FFmpeg executor threads; they are bounced
    back to the asyncio loop via loop.call_soon_threadsafe(), then forwarded
    to Tkinter with root.after(0, ...) — never touching Tk from a foreign thread.

Usage
─────
    from gui.app import ConverterApp
    app = ConverterApp()
    app.run()
"""

from __future__ import annotations

import asyncio
import threading
import uuid
import os
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, Optional, List

from .theme import THEMES, DEFAULT_THEME, Theme
from .widgets import (
    JobItem,
    JobDisplayInfo,
    PipelineBar,
    FileField,
    OptionRow,
    ThemedButton,
)

# ── Format / codec tables ─────────────────────────────────────────────────────

VIDEO_EXTS  = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".mpg", ".mpeg"}
AUDIO_EXTS  = {".mp3", ".aac", ".ogg", ".flac"}
IMAGE_EXTS  = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".gif"}
ALL_EXTS    = VIDEO_EXTS | AUDIO_EXTS | IMAGE_EXTS

VIDEO_FMTS  = ["mp4", "mov", "mkv", "webm", "avi"]
AUDIO_FMTS  = ["mp3", "aac", "ogg", "flac"]
IMAGE_FMTS  = ["jpg", "png", "webp", "bmp", "tiff", "gif"]

VIDEO_CODECS = ["auto", "h264", "h265", "vp9", "av1"]
AUDIO_CODECS = ["auto", "aac", "mp3", "opus", "flac"]


# ── Internal job state ────────────────────────────────────────────────────────

@dataclass
class _Job:
    job_id: str
    input_path: Path
    output_fmt: str = ""
    video_codec: str = "auto"
    audio_codec: str = "auto"
    status: str = "pending"       # pending | running | done | error | cancelled
    progress: float = 0.0
    status_msg: str = ""
    error_msg: str = ""
    asyncio_task: Optional[asyncio.Task] = field(default=None, repr=False)

    @property
    def kind(self) -> str:
        ext = self.input_path.suffix.lower()
        if ext in VIDEO_EXTS:
            return "video"
        if ext in AUDIO_EXTS:
            return "audio"
        return "image"

    @property
    def output_choices(self) -> list[str]:
        if self.kind == "video":
            return VIDEO_FMTS
        if self.kind == "audio":
            return AUDIO_FMTS
        return IMAGE_FMTS

    def to_display(self) -> JobDisplayInfo:
        return JobDisplayInfo(
            job_id=self.job_id,
            filename=self.input_path.name,
            status=self.status,
            output_fmt=self.output_fmt,
            progress=self.progress,
        )


# ── Asyncio runner (background thread) ───────────────────────────────────────

class _AsyncRunner:
    """Owns the asyncio event loop running on a daemon thread."""

    def __init__(self):
        self._loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._loop.run_forever, daemon=True, name="converter-async"
        )
        self._thread.start()

    @property
    def loop(self) -> asyncio.AbstractEventLoop:
        return self._loop

    def submit(self, coro) -> asyncio.Task:
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def schedule(self, coro) -> asyncio.Task:
        """Schedule a coroutine and return the asyncio.Task."""
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        # Wrap concurrent.futures.Future in asyncio.Task-like object
        return future

    def stop(self):
        self._loop.call_soon_threadsafe(self._loop.stop)


# ── Main application ──────────────────────────────────────────────────────────

class ConverterApp:
    """
    Main Tkinter window for Converter.

    Parameters
    ----------
    video_service : optional VideoService instance.  If None the app runs in
                    demo mode (no real ffmpeg calls).
    image_service : optional ImageService instance.
    """

    WIN_W, WIN_H = 900, 580
    SIDEBAR_W = 230

    def __init__(self, video_service=None, image_service=None):
        self._video_service = video_service
        self._image_service = image_service
        self._runner = _AsyncRunner()

        self._jobs: Dict[str, _Job] = {}
        self._job_order: List[str] = []
        self._selected_id: Optional[str] = None

        self._theme_name = DEFAULT_THEME
        self._theme: Theme = THEMES[self._theme_name]

        self._root = tk.Tk()
        self._root.title("Converter")
        self._root.geometry(f"{self.WIN_W}x{self.WIN_H}")
        self._root.minsize(720, 480)
        self._root.resizable(True, True)

        self._build_ui()
        self._apply_theme(self._theme)

    # ══════════════════════════════════════════════════════════════════
    # UI CONSTRUCTION
    # ══════════════════════════════════════════════════════════════════

    def _build_ui(self):
        self._build_menu()
        self._build_titlebar()
        self._build_body()

    # ── Menu bar ──────────────────────────────────────────────────────

    def _build_menu(self):
        menubar = tk.Menu(self._root, tearoff=False)

        # File menu
        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(label="Add file…", accelerator="Ctrl+O",
                              command=self._cmd_add_file)
        file_menu.add_separator()
        file_menu.add_command(label="Quit", accelerator="Ctrl+Q",
                              command=self._cmd_quit)
        menubar.add_cascade(label="File", menu=file_menu)

        # Theme menu — built from THEMES registry automatically
        self._theme_menu = tk.Menu(menubar, tearoff=False)
        self._theme_var = tk.StringVar(value=self._theme_name)
        for name in THEMES:
            self._theme_menu.add_radiobutton(
                label=name,
                value=name,
                variable=self._theme_var,
                command=lambda n=name: self._cmd_set_theme(n),
            )
        menubar.add_cascade(label="Theme", menu=self._theme_menu)

        # Help menu
        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(label="About Converter",
                              command=self._cmd_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self._root.config(menu=menubar)
        self._menubar = menubar

        # Keyboard shortcuts
        self._root.bind("<Control-o>", lambda _: self._cmd_add_file())
        self._root.bind("<Control-q>", lambda _: self._cmd_quit())

    # ── Title bar ─────────────────────────────────────────────────────

    def _build_titlebar(self):
        self._titlebar = tk.Frame(self._root, height=40)
        self._titlebar.pack(fill="x", side="top")
        self._titlebar.pack_propagate(False)

        self._lbl_title = tk.Label(
            self._titlebar, text="Converter", font=("", 13),
        )
        self._lbl_title.pack(side="left", padx=16)

        # Add-file button in titlebar
        self._btn_titlebar_add = ThemedButton(
            self._titlebar,
            theme=self._theme,
            text="+ Add file",
            variant="primary",
            command=self._cmd_add_file,
        )
        self._btn_titlebar_add.pack(side="right", padx=16, pady=6)

    # ── Body (sidebar + main panel) ───────────────────────────────────

    def _build_body(self):
        body = tk.Frame(self._root)
        body.pack(fill="both", expand=True)

        self._body = body
        self._build_sidebar(body)
        self._build_divider(body)
        self._build_main(body)

    # ── Sidebar ───────────────────────────────────────────────────────

    def _build_sidebar(self, parent: tk.Widget):
        sidebar = tk.Frame(parent, width=self.SIDEBAR_W)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        self._sidebar = sidebar

        # Header
        hdr = tk.Frame(sidebar)
        hdr.pack(fill="x", pady=(10, 4), padx=12)

        self._lbl_queue = tk.Label(hdr, text="QUEUE", font=("", 9), anchor="w")
        self._lbl_queue.pack(side="left")

        # Scrollable job list
        self._jobs_canvas = tk.Canvas(sidebar, highlightthickness=0)
        scrollbar = tk.Scrollbar(sidebar, orient="vertical",
                                 command=self._jobs_canvas.yview)
        self._jobs_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self._jobs_canvas.pack(fill="both", expand=True)

        self._jobs_frame = tk.Frame(self._jobs_canvas)
        self._jobs_canvas_window = self._jobs_canvas.create_window(
            (0, 0), window=self._jobs_frame, anchor="nw"
        )
        self._jobs_frame.bind(
            "<Configure>",
            lambda e: self._jobs_canvas.configure(
                scrollregion=self._jobs_canvas.bbox("all")
            ),
        )
        self._jobs_canvas.bind(
            "<Configure>",
            lambda e: self._jobs_canvas.itemconfig(
                self._jobs_canvas_window, width=e.width
            ),
        )
        # Mouse-wheel scrolling
        self._jobs_canvas.bind(
            "<MouseWheel>",
            lambda e: self._jobs_canvas.yview_scroll(-1 * (e.delta // 120), "units"),
        )

        self._job_widgets: Dict[str, JobItem] = {}

        # Empty state label
        self._lbl_empty = tk.Label(
            self._jobs_frame,
            text='No files yet.\nDrag & drop or use\n"File > Add file".',
            font=("", 11), justify="center",
        )
        self._lbl_empty.pack(pady=40)

    # ── Vertical divider ──────────────────────────────────────────────

    def _build_divider(self, parent: tk.Widget):
        self._divider = tk.Frame(parent, width=1)
        self._divider.pack(side="left", fill="y")

    # ── Main panel ────────────────────────────────────────────────────

    def _build_main(self, parent: tk.Widget):
        main = tk.Frame(parent)
        main.pack(side="left", fill="both", expand=True)
        self._main = main

        # ── Scrollable detail area
        canvas = tk.Canvas(main, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        self._detail_canvas = canvas

        self._detail_frame = tk.Frame(canvas)
        self._detail_window = canvas.create_window(
            (0, 0), window=self._detail_frame, anchor="nw"
        )
        self._detail_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.bind(
            "<Configure>",
            lambda e: canvas.itemconfig(self._detail_window, width=e.width),
        )

        self._build_detail_content(self._detail_frame)
        self._build_footer(main)

    def _build_detail_content(self, parent: tk.Widget):
        px = 24

        # ── Empty / placeholder state
        self._placeholder = tk.Frame(parent)
        self._placeholder.pack(fill="both", expand=True)
        tk.Label(
            self._placeholder,
            text="Select a job from the queue\nor add a new file to get started.",
            font=("", 13), justify="center",
        ).pack(expand=True)

        # ── Job detail (hidden until a job is selected)
        self._detail = tk.Frame(parent)

        # Section: Source & output
        self._lbl_sec_io = tk.Label(
            self._detail, text="SOURCE & OUTPUT",
            font=("", 9), anchor="w",
        )
        self._lbl_sec_io.pack(fill="x", padx=px, pady=(20, 6))

        io_row = tk.Frame(self._detail)
        io_row.pack(fill="x", padx=px, pady=(0, 16))

        self._field_input = FileField(
            io_row, theme=self._theme, icon="📄",
            filename="No file", meta="",
        )
        self._field_input.pack(side="left", fill="both", expand=True)

        arrow = tk.Label(io_row, text="->", font=("", 16))
        arrow.pack(side="left", padx=10)
        self._lbl_arrow = arrow

        self._field_output = FileField(
            io_row, theme=self._theme, icon="✓",
            filename="output", meta="",
            accent=True,
        )
        self._field_output.pack(side="left", fill="both", expand=True)

        # Section: Options
        self._lbl_sec_opts = tk.Label(
            self._detail, text="OPTIONS",
            font=("", 9), anchor="w",
        )
        self._lbl_sec_opts.pack(fill="x", padx=px, pady=(0, 6))

        opts_grid = tk.Frame(self._detail)
        opts_grid.pack(fill="x", padx=24, pady=(0, 16))
        opts_grid.columnconfigure(0, weight=1)
        opts_grid.columnconfigure(1, weight=1)

        self._opt_format = OptionRow(
            opts_grid, self._theme,
            label="Output format",
            choices=VIDEO_FMTS,
            on_change=self._on_format_change,
        )
        self._opt_format.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self._opt_vcodec = OptionRow(
            opts_grid, self._theme,
            label="Video codec",
            choices=VIDEO_CODECS,
        )
        self._opt_vcodec.grid(row=0, column=1, sticky="nsew")

        self._opt_acodec = OptionRow(
            opts_grid, self._theme,
            label="Audio codec",
            choices=AUDIO_CODECS,
        )
        self._opt_acodec.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(8, 0))

        # Section: Progress
        self._lbl_sec_prog = tk.Label(
            self._detail, text="PROGRESS",
            font=("", 9), anchor="w",
        )
        self._lbl_sec_prog.pack(fill="x", padx=px, pady=(0, 6))

        pipeline_wrap = tk.Frame(self._detail)
        pipeline_wrap.pack(fill="x", padx=24, pady=(0, 20))
        self._pipeline = PipelineBar(pipeline_wrap, theme=self._theme)
        self._pipeline.pack(fill="x")

    def _build_footer(self, parent: tk.Widget):
        self._footer = tk.Frame(parent, height=52)
        self._footer.pack(fill="x", side="bottom")
        self._footer.pack_propagate(False)

        # Left: status indicator
        status_area = tk.Frame(self._footer)
        status_area.pack(side="left", padx=16, fill="y")

        self._status_dot = tk.Canvas(status_area, width=8, height=8,
                                     highlightthickness=0)
        self._status_dot.pack(side="left", pady=20, padx=(0, 6))

        self._lbl_status = tk.Label(
            status_area, text="Idle", font=("", 11), anchor="w",
        )
        self._lbl_status.pack(side="left", pady=20)

        # Right: action buttons
        btn_area = tk.Frame(self._footer)
        btn_area.pack(side="right", padx=16, fill="y")

        self._btn_cancel = ThemedButton(
            btn_area, self._theme, "✕  Cancel",
            variant="danger", command=self._cmd_cancel,
        )
        self._btn_cancel.pack(side="right", pady=10, padx=(6, 0))

        self._btn_convert = ThemedButton(
            btn_area, self._theme, "▶  Convert",
            variant="primary", command=self._cmd_convert,
        )
        self._btn_convert.pack(side="right", pady=10)

    # ══════════════════════════════════════════════════════════════════
    # THEME
    # ══════════════════════════════════════════════════════════════════

    def _apply_theme(self, theme: Theme):
        self._theme = theme
        t = theme

        self._root.configure(bg=t.bg_window)

        # Title bar
        self._titlebar.configure(bg=t.bg_titlebar)
        self._lbl_title.configure(bg=t.bg_titlebar, fg=t.fg_primary)
        self._btn_titlebar_add.apply_theme(t)

        # Body
        self._body.configure(bg=t.bg_window)
        self._divider.configure(bg=t.border)

        # Sidebar
        self._sidebar.configure(bg=t.bg_sidebar)
        self._lbl_queue.configure(bg=t.bg_sidebar, fg=t.fg_muted)
        self._jobs_canvas.configure(bg=t.bg_sidebar)
        self._jobs_frame.configure(bg=t.bg_sidebar)
        self._lbl_empty.configure(bg=t.bg_sidebar, fg=t.fg_muted)

        for jw in self._job_widgets.values():
            jw.apply_theme(t)

        # Main / detail
        self._main.configure(bg=t.bg_window)
        self._detail_canvas.configure(bg=t.bg_window)
        self._detail_frame.configure(bg=t.bg_window)
        self._placeholder.configure(bg=t.bg_window)
        for w in self._placeholder.winfo_children():
            try:
                w.configure(bg=t.bg_window, fg=t.fg_muted)
            except tk.TclError:
                pass

        self._detail.configure(bg=t.bg_window)

        for lbl in (self._lbl_sec_io, self._lbl_sec_opts,
                    self._lbl_sec_prog):
            lbl.configure(bg=t.bg_window, fg=t.fg_muted)

        self._lbl_arrow.configure(bg=t.bg_window, fg=t.fg_muted)
        self._field_input.apply_theme(t)
        self._field_output.apply_theme(t)
        self._opt_format.apply_theme(t)
        self._opt_vcodec.apply_theme(t)
        self._opt_acodec.apply_theme(t)

        # opts_grid frame
        for w in self._detail.winfo_children():
            if isinstance(w, tk.Frame):
                try:
                    w.configure(bg=t.bg_window)
                except tk.TclError:
                    pass

        self._pipeline.apply_theme(t)

        # Footer
        self._footer.configure(bg=t.bg_footer)
        for w in self._footer.winfo_children():
            try:
                w.configure(bg=t.bg_footer)
            except tk.TclError:
                pass

        self._lbl_status.configure(bg=t.bg_footer, fg=t.fg_muted)
        self._status_dot.configure(bg=t.bg_footer)
        self._btn_convert.apply_theme(t)
        self._btn_cancel.apply_theme(t)
        self._redraw_status_dot()

        # Menu bar colors (limited on most platforms)
        try:
            self._menubar.configure(bg=t.bg_titlebar, fg=t.fg_primary)
            self._theme_menu.configure(bg=t.bg_surface, fg=t.fg_primary,
                                       activebackground=t.accent,
                                       activeforeground=t.btn_primary_fg)
        except tk.TclError:
            pass

    # ══════════════════════════════════════════════════════════════════
    # QUEUE / JOB MANAGEMENT
    # ══════════════════════════════════════════════════════════════════

    def _add_job(self, path: Path):
        job_id = str(uuid.uuid4())
        ext = path.suffix.lower()
        if ext not in ALL_EXTS:
            messagebox.showerror(
                "Unsupported format",
                f"The file extension {path.suffix!r} is not supported.\n\n"
                "Supported: " + ", ".join(sorted(ALL_EXTS)),
            )
            return

        job = _Job(job_id=job_id, input_path=path)
        # Default output format = same kind, first in list
        job.output_fmt = job.output_choices[0]

        self._jobs[job_id] = job
        self._job_order.append(job_id)
        self._rebuild_job_list()
        self._select_job(job_id)

    def _rebuild_job_list(self):
        # Remove old widgets
        for w in self._job_widgets.values():
            w.destroy()
        self._job_widgets.clear()

        if not self._job_order:
            self._lbl_empty.pack(pady=40)
            return

        self._lbl_empty.pack_forget()

        for job_id in self._job_order:
            job = self._jobs[job_id]
            widget = JobItem(
                self._jobs_frame,
                info=job.to_display(),
                theme=self._theme,
                on_select=self._select_job,
            )
            widget.pack(fill="x")
            self._job_widgets[job_id] = widget

        if self._selected_id:
            self._highlight_selected()

    def _select_job(self, job_id: str):
        self._selected_id = job_id
        self._highlight_selected()
        self._refresh_detail()

    def _highlight_selected(self):
        for jid, widget in self._job_widgets.items():
            widget.set_selected(jid == self._selected_id)

    # ══════════════════════════════════════════════════════════════════
    # DETAIL PANEL
    # ══════════════════════════════════════════════════════════════════

    def _refresh_detail(self):
        job = self._jobs.get(self._selected_id or "")

        if job is None:
            self._detail.pack_forget()
            self._placeholder.pack(fill="both", expand=True)
            return

        self._placeholder.pack_forget()
        self._detail.pack(fill="both", expand=True)

        # Source field
        size_str = _human_size(job.input_path)
        ext_str = job.input_path.suffix.upper().lstrip(".")
        self._field_input.update_content(
            icon="🎬" if job.kind in ("video", "audio") else "🖼",
            filename=job.input_path.name,
            meta=f"{size_str} · {ext_str}",
        )

        # Output field
        out_name = job.input_path.stem + "." + job.output_fmt
        out_dir = str(job.input_path.parent)
        self._field_output.update_content(
            icon="✓",
            filename=out_name,
            meta=out_dir,
        )

        # Options — repopulate choices for file kind
        self._repopulate_options(job)

        # Pipeline
        stage, prog = _job_to_pipeline_state(job)
        remaining = job.status_msg or ""
        self._pipeline.set_state(
            stage=stage,
            progress=prog,
            label_left=f"{int(prog * 100)}% · {remaining}" if remaining else f"{int(prog * 100)}%",
            label_right="",
        )

        # Footer status
        self._update_status_from_job(job)

    def _repopulate_options(self, job: _Job):
        choices = job.output_choices
        current = job.output_fmt if job.output_fmt in choices else choices[0]
        self._opt_format._var.set(current)
        self._opt_format._menu["menu"].delete(0, "end")
        for ch in choices:
            self._opt_format._menu["menu"].add_command(
                label=ch,
                command=lambda v=ch: (
                    self._opt_format._var.set(v),
                    self._on_format_change(v),
                ),
            )

        if job.kind == "image":
            self._opt_vcodec.configure(state="disabled" if hasattr(self._opt_vcodec, "state") else None)
            self._opt_acodec.configure(state="disabled" if hasattr(self._opt_acodec, "state") else None)

    def _update_status_from_job(self, job: _Job):
        t = self._theme
        dot_color = {
            "pending":   t.pending,
            "running":   t.accent,
            "done":      t.success,
            "error":     t.danger,
            "cancelled": t.fg_muted,
        }.get(job.status, t.pending)

        msg = {
            "pending":   "Ready to convert",
            "running":   job.status_msg or "Converting…",
            "done":      "Conversion complete",
            "error":     f"Error: {job.error_msg}" if job.error_msg else "Conversion failed",
            "cancelled": "Cancelled",
        }.get(job.status, "")

        self._lbl_status.configure(text=msg)
        self._status_dot_color = dot_color
        self._redraw_status_dot()

    def _redraw_status_dot(self):
        t = self._theme
        color = getattr(self, "_status_dot_color", t.pending)
        self._status_dot.configure(bg=t.bg_footer)
        self._status_dot.delete("all")
        self._status_dot.create_oval(0, 0, 8, 8, fill=color, outline="")

    # ══════════════════════════════════════════════════════════════════
    # COMMANDS
    # ══════════════════════════════════════════════════════════════════

    def _cmd_add_file(self):
        exts = " ".join(f"*{e}" for e in sorted(ALL_EXTS))
        path_str = filedialog.askopenfilename(
            title="Select a file to convert",
            filetypes=[
                ("All supported", exts),
                ("Video files", " ".join(f"*{e}" for e in sorted(VIDEO_EXTS))),
                ("Audio files", " ".join(f"*{e}" for e in sorted(AUDIO_EXTS))),
                ("Image files", " ".join(f"*{e}" for e in sorted(IMAGE_EXTS))),
            ],
        )
        if path_str:
            self._add_job(Path(path_str))

    def _cmd_convert(self):
        job = self._jobs.get(self._selected_id or "")
        if job is None:
            return
        if job.status == "running":
            return  # already running

        # Read current UI options into job
        job.output_fmt = self._opt_format.value
        job.video_codec = self._opt_vcodec.value
        job.audio_codec = self._opt_acodec.value
        job.status = "running"
        job.progress = 0.0
        job.error_msg = ""

        self._rebuild_job_list()
        self._highlight_selected()
        self._refresh_detail()

        if job.kind in ("video", "audio") and self._video_service:
            self._runner.submit(self._run_video_job(job))
        elif job.kind == "image" and self._image_service:
            self._runner.submit(self._run_image_job(job))
        else:
            # Demo mode — simulate progress
            self._runner.submit(self._demo_conversion(job))

    def _cmd_cancel(self):
        job = self._jobs.get(self._selected_id or "")
        if job is None or job.status != "running":
            return
        if job.asyncio_task:
            self._runner.loop.call_soon_threadsafe(job.asyncio_task.cancel)

    def _cmd_set_theme(self, name: str):
        if name in THEMES:
            self._theme_name = name
            self._apply_theme(THEMES[name])

    def _cmd_quit(self):
        self._runner.stop()
        self._root.destroy()

    def _cmd_about(self):
        messagebox.showinfo(
            "Converter",
            "Converter — video, audio & image conversion tool.\n\n"
            "Backend: FFmpeg + Pillow\n"
            "Frontend: Tkinter GUI\n\n"
            "Add a theme: edit gui/theme.py → THEMES dict.",
        )

    def _on_format_change(self, fmt: str):
        job = self._jobs.get(self._selected_id or "")
        if job is None:
            return
        job.output_fmt = fmt
        out_name = job.input_path.stem + "." + fmt
        self._field_output.update_content(
            icon="✓",
            filename=out_name,
            meta=str(job.input_path.parent),
        )

    # ══════════════════════════════════════════════════════════════════
    # ASYNC CONVERSION COROUTINES
    # ══════════════════════════════════════════════════════════════════

    async def _run_video_job(self, job: _Job):
        """Real video/audio conversion via VideoService."""
        from converter.core.models import VideoJob, JobStatus
        from converter.core.exceptions import ConverterError

        out_path = job.input_path.with_suffix("." + job.output_fmt)
        vj = VideoJob(
            input_path=str(job.input_path),
            output_path=str(out_path),
        )
        loop = self._runner.loop

        def _on_progress(event):
            def _update():
                job.progress = event.progress
                job.status_msg = event.message or ""
                self._ui_refresh_job(job)
            loop.call_soon_threadsafe(
                lambda: self._root.after(0, _update)
            )

        try:
            await self._video_service.convert(vj, on_progress=_on_progress)
            job.status = "done"
            job.progress = 1.0
        except asyncio.CancelledError:
            job.status = "cancelled"
        except ConverterError as exc:
            job.status = "error"
            job.error_msg = str(exc)
        finally:
            self._root.after(0, lambda: self._ui_refresh_job(job))

    async def _run_image_job(self, job: _Job):
        """Real image conversion via ImageService."""
        from converter.core.models import ImageJob
        from converter.core.exceptions import ConverterError

        out_path = job.input_path.with_suffix("." + job.output_fmt)
        ij = ImageJob(
            input_path=str(job.input_path),
            output_path=str(out_path),
        )
        try:
            await self._image_service.convert(ij)
            job.status = "done"
            job.progress = 1.0
        except asyncio.CancelledError:
            job.status = "cancelled"
        except Exception as exc:
            job.status = "error"
            job.error_msg = str(exc)
        finally:
            self._root.after(0, lambda: self._ui_refresh_job(job))

    async def _demo_conversion(self, job: _Job):
        """Simulates conversion progress — used when no service is injected."""
        import math
        steps = 60
        for i in range(steps + 1):
            if job.status == "cancelled":
                return
            await asyncio.sleep(0.08)
            job.progress = i / steps
            # Simulate pipeline stages
            job.status_msg = (
                f"{int(job.progress * 100)}%"
                f" · {max(0, int((1 - job.progress) * 8))}s remaining"
            )
            self._root.after(0, lambda j=job: self._ui_refresh_job(j))

        job.status = "done"
        job.progress = 1.0
        self._root.after(0, lambda: self._ui_refresh_job(job))

    # ══════════════════════════════════════════════════════════════════
    # UI UPDATE (from async → main thread)
    # ══════════════════════════════════════════════════════════════════

    def _ui_refresh_job(self, job: _Job):
        """Called on the Tk main thread to refresh one job's display."""
        widget = self._job_widgets.get(job.job_id)
        if widget:
            widget.update_info(job.to_display())
        if self._selected_id == job.job_id:
            self._refresh_detail()

    # ══════════════════════════════════════════════════════════════════
    # RUN
    # ══════════════════════════════════════════════════════════════════

    def run(self):
        self._root.protocol("WM_DELETE_WINDOW", self._cmd_quit)
        self._root.mainloop()


# ── Utilities ─────────────────────────────────────────────────────────────────

def _human_size(path: Path) -> str:
    try:
        s = path.stat().st_size
    except OSError:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if s < 1024:
            return f"{s:.0f} {unit}"
        s /= 1024
    return f"{s:.1f} TB"


def _job_to_pipeline_state(job: _Job) -> tuple[int, float]:
    """Return (stage 0-4, progress 0.0-1.0) for PipelineBar."""
    if job.status == "pending":
        return 0, 0.0
    if job.status == "running":
        p = job.progress
        if p < 0.15:
            stage = 1   # Read
        elif p < 0.90:
            stage = 2   # Encode
        else:
            stage = 3   # Write
        return stage, p
    if job.status == "done":
        return 4, 1.0
    return 0, 0.0
