"""
gui/theme.py — Color tokens, typography constants, and theme registry.

Adding a new theme:
    1. Create a dict following the DARK / LIGHT structure below.
    2. Register it: THEMES["My Theme"] = MY_THEME
    The menu in app.py reads THEMES automatically — nothing else to change.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict


@dataclass
class Theme:
    name: str

    # ── Window / chrome ──────────────────────────────────────────────
    bg_window: str = "#0F0F11"       # outermost background
    bg_surface: str = "#1A1A1F"      # panels, cards, fields
    bg_sidebar: str = "#0F0F11"      # left queue panel
    bg_titlebar: str = "#0A0A0D"     # macOS-style title bar
    bg_footer: str = "#0F0F11"       # bottom status strip
    bg_hover: str = "#1E1E2A"        # list-item hover
    bg_active: str = "#1A1A2A"       # selected list item

    # ── Borders ───────────────────────────────────────────────────────
    border: str = "#2A2A32"          # default separator / field outline
    border_focus: str = "#534AB7"    # focused input ring

    # ── Text ─────────────────────────────────────────────────────────
    fg_primary: str = "#E8E6F0"
    fg_muted: str = "#888780"
    fg_placeholder: str = "#3A3A48"

    # ── Accent (purple) ───────────────────────────────────────────────
    accent: str = "#7F77DD"          # primary CTA, active node fill
    accent_dim: str = "#26215C"      # node background (active)
    accent_text: str = "#AFA9EC"     # text on accent_dim
    accent_line: str = "#534AB7"     # pipeline connector line (active)

    # ── Status colours ────────────────────────────────────────────────
    success: str = "#1D9E75"         # done dot, output icon
    success_dim: str = "#04342C"
    success_text: str = "#9FE1CB"

    warning: str = "#EF9F27"
    warning_dim: str = "#412402"
    warning_text: str = "#FAC775"

    danger: str = "#E24B4A"
    danger_dim: str = "#501313"
    danger_text: str = "#F7C1C1"

    pending: str = "#3A3A48"         # inactive node / pending dot

    # ── Buttons ───────────────────────────────────────────────────────
    btn_primary_bg: str = "#7F77DD"
    btn_primary_fg: str = "#FFFFFF"
    btn_secondary_bg: str = "#1A1A1F"
    btn_secondary_fg: str = "#888780"
    btn_secondary_border: str = "#2A2A32"
    btn_danger_bg: str = "#1A1A1F"
    btn_danger_fg: str = "#E24B4A"
    btn_danger_border: str = "#3A2020"

    # ── Progressbar ───────────────────────────────────────────────────
    progress_track: str = "#2A2A32"
    progress_fill: str = "#7F77DD"

    # ── Combobox / OptionMenu ─────────────────────────────────────────
    combo_bg: str = "#1A1A1F"
    combo_fg: str = "#E8E6F0"
    combo_arrow: str = "#888780"

    # ── Font families (resolved at runtime by FontManager) ────────────
    font_ui: str = "Inter"           # fallback chain handled in app.py
    font_mono: str = "JetBrains Mono"


# ── Built-in themes ──────────────────────────────────────────────────────────

DARK = Theme(name="Dark")  # all defaults are already dark

LIGHT = Theme(
    name="Light",
    bg_window="#F4F4F6",
    bg_surface="#FFFFFF",
    bg_sidebar="#EFEFF2",
    bg_titlebar="#E8E8ED",
    bg_footer="#F4F4F6",
    bg_hover="#EAEAF0",
    bg_active="#E0DFFF",
    border="#D0D0D8",
    border_focus="#7F77DD",
    fg_primary="#111118",
    fg_muted="#66666E",
    fg_placeholder="#BBBBCC",
    accent="#534AB7",
    accent_dim="#EEEDFE",
    accent_text="#534AB7",
    accent_line="#7F77DD",
    success="#0F6E56",
    success_dim="#E1F5EE",
    success_text="#0F6E56",
    warning="#854F0B",
    warning_dim="#FAEEDA",
    warning_text="#854F0B",
    danger="#A32D2D",
    danger_dim="#FCEBEB",
    danger_text="#A32D2D",
    pending="#BBBBCC",
    btn_primary_bg="#534AB7",
    btn_primary_fg="#FFFFFF",
    btn_secondary_bg="#FFFFFF",
    btn_secondary_fg="#66666E",
    btn_secondary_border="#D0D0D8",
    btn_danger_bg="#FFFFFF",
    btn_danger_fg="#A32D2D",
    btn_danger_border="#F0C0C0",
    progress_track="#D0D0D8",
    progress_fill="#534AB7",
    combo_bg="#FFFFFF",
    combo_fg="#111118",
    combo_arrow="#66666E",
)

NORD = Theme(
    name="Nord",
    bg_window="#2E3440",
    bg_surface="#3B4252",
    bg_sidebar="#2E3440",
    bg_titlebar="#242933",
    bg_footer="#2E3440",
    bg_hover="#3B4252",
    bg_active="#434C5E",
    border="#4C566A",
    border_focus="#88C0D0",
    fg_primary="#ECEFF4",
    fg_muted="#9099A8",
    fg_placeholder="#4C566A",
    accent="#88C0D0",
    accent_dim="#3B4F5A",
    accent_text="#88C0D0",
    accent_line="#5E81AC",
    success="#A3BE8C",
    success_dim="#2D3B2D",
    success_text="#A3BE8C",
    warning="#EBCB8B",
    warning_dim="#3B3820",
    warning_text="#EBCB8B",
    danger="#BF616A",
    danger_dim="#3B2020",
    danger_text="#EBAAAA",
    pending="#4C566A",
    btn_primary_bg="#5E81AC",
    btn_primary_fg="#ECEFF4",
    btn_secondary_bg="#3B4252",
    btn_secondary_fg="#9099A8",
    btn_secondary_border="#4C566A",
    btn_danger_bg="#3B4252",
    btn_danger_fg="#BF616A",
    btn_danger_border="#5A3B3B",
    progress_track="#4C566A",
    progress_fill="#88C0D0",
    combo_bg="#3B4252",
    combo_fg="#ECEFF4",
    combo_arrow="#9099A8",
)

# ── Registry — this is what app.py reads ─────────────────────────────────────
THEMES: Dict[str, Theme] = {
    "Dark":  DARK,
    "Light": LIGHT,
    "Nord":  NORD,
}

DEFAULT_THEME = "Dark"
