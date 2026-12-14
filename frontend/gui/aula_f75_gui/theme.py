"""
theme.py
========
Design tokens for the AULA F75 control centre: colours, type, motion.

Everything visual reads from here so the look can be retuned in one place.
Custom widgets paint themselves with these tokens; the small stylesheet at
the bottom only covers the few stock widgets we still use (line edits and
tooltips) so nothing falls back to the default Qt look.
"""
from __future__ import annotations

from PyQt6.QtCore import QEasingCurve
from PyQt6.QtGui import QColor, QFont, QFontDatabase

# ------------------------------------------------------------------ colour --
BG = QColor("#0d0f14")
BG_DEEP = QColor("#090b0f")
CARD = QColor("#161a23")
CARD_HI = QColor("#1b202b")
INSET = QColor("#10131a")
BORDER = QColor("#232837")
BORDER_HI = QColor("#323a4f")

TEXT = QColor("#e9edf5")
TEXT_DIM = QColor("#97a0b3")
TEXT_MUTED = QColor("#5d6579")

ACCENT = QColor("#22E4FF")        # toolkit cyan
ACCENT_DEEP = QColor("#0a8fa6")
VIOLET = QColor("#8B5CFF")        # decorative secondary
WARN = QColor("#FFB547")          # secondary accent for warnings
DANGER = QColor("#FF4D6D")
OK = QColor("#3DDC84")
MID = QColor("#FFC531")

KEYCAP_TOP = QColor("#262b37")
KEYCAP_BOT = QColor("#1a1e28")
KEYCAP_SKIRT = QColor("#12151c")
CHASSIS_TOP = QColor("#1a1e27")
CHASSIS_BOT = QColor("#0e1016")

PRESETS = [
    ("Red", "#FF1E3C"),
    ("Orange", "#FF7A00"),
    ("Amber", "#FFD400"),
    ("Green", "#00FF6A"),
    ("Cyan", "#22E4FF"),
    ("Blue", "#2A5BFF"),
    ("Violet", "#A24BFF"),
    ("White", "#FFFFFF"),
]

# ------------------------------------------------------------------ motion --
DUR_FAST = 150
DUR = 200
DUR_SLOW = 250
EASE = QEasingCurve.Type.OutCubic

RADIUS = 12

# -------------------------------------------------------------------- type --
_DISPLAY_CANDIDATES = ["Barlow Semi Condensed", "Barlow", "Inter Display", "Inter", "Noto Sans"]
_BODY_CANDIDATES = ["Inter", "Barlow", "Noto Sans", "DejaVu Sans"]
_MONO_CANDIDATES = ["JetBrains Mono", "Fira Code", "Cascadia Mono", "DejaVu Sans Mono", "Monospace"]

DISPLAY_FAMILY = ""
BODY_FAMILY = ""
MONO_FAMILY = ""


def _pick(cands: list[str]) -> str:
    fams = set(QFontDatabase.families())
    for c in cands:
        if c in fams:
            return c
    return QFont().defaultFamily()


def init_fonts() -> None:
    """Resolve font families once a QApplication exists."""
    global DISPLAY_FAMILY, BODY_FAMILY, MONO_FAMILY
    DISPLAY_FAMILY = _pick(_DISPLAY_CANDIDATES)
    BODY_FAMILY = _pick(_BODY_CANDIDATES)
    MONO_FAMILY = _pick(_MONO_CANDIDATES)


def font(px: int, weight: QFont.Weight = QFont.Weight.Normal, *, display: bool = False,
         mono: bool = False, spacing: float = 0.0, caps: bool = False) -> QFont:
    fam = MONO_FAMILY if mono else (DISPLAY_FAMILY if display else BODY_FAMILY)
    f = QFont(fam)
    f.setPixelSize(px)
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    if caps:
        f.setCapitalization(QFont.Capitalization.AllUppercase)
    return f


def label_font() -> QFont:
    """Small caps section label (CARD TITLES)."""
    return font(11, QFont.Weight.Bold, spacing=1.4, caps=True)


# ---------------------------------------------------------------- helpers --
def mix(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor.fromRgbF(
        a.redF() + (b.redF() - a.redF()) * t,
        a.greenF() + (b.greenF() - a.greenF()) * t,
        a.blueF() + (b.blueF() - a.blueF()) * t,
        a.alphaF() + (b.alphaF() - a.alphaF()) * t,
    )


def alpha(c: QColor, a: float) -> QColor:
    out = QColor(c)
    out.setAlphaF(max(0.0, min(1.0, a)))
    return out


def stylesheet() -> str:
    return f"""
    QWidget {{ color: {TEXT.name()}; font-family: "{BODY_FAMILY}"; }}
    QToolTip {{
        background: {CARD_HI.name()}; color: {TEXT.name()};
        border: 1px solid {BORDER_HI.name()}; border-radius: 8px;
        padding: 6px 9px; font-size: 12px;
    }}
    QLineEdit {{
        background: {INSET.name()}; border: 1px solid {BORDER.name()};
        border-radius: 8px; padding: 0 10px; color: {TEXT.name()};
        selection-background-color: {ACCENT_DEEP.name()};
        font-family: "{MONO_FAMILY}"; font-size: 13px; font-weight: 600;
    }}
    QLineEdit:hover {{ border-color: {BORDER_HI.name()}; }}
    QLineEdit:focus {{ border-color: {ACCENT.name()}; }}
    """
