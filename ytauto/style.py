"""Brand style system: palette, fonts and drawing helpers shared by every visual module."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "assets" / "fonts"

# Brand palette (HEX). Documented in docs/03-marka-kimligi.md
INK = "#0B1220"       # background
PANEL = "#131C2E"     # cards / panels
GRID = "#22304A"      # chart grid lines
PAPER = "#F4F1EA"     # primary text
MUTED = "#8A94A6"     # secondary text, axis labels
MINT = "#2EE59D"      # primary accent, growth
CORAL = "#FF5A5F"     # decline, warnings
AMBER = "#FFB020"     # highlight, key numbers
SKY = "#4DA3FF"       # secondary series
VIOLET = "#A78BFA"    # tertiary series

SERIES = [MINT, SKY, AMBER, VIOLET, CORAL]
PALETTE = {
    "ink": INK, "panel": PANEL, "grid": GRID, "paper": PAPER, "muted": MUTED,
    "mint": MINT, "coral": CORAL, "amber": AMBER, "sky": SKY, "violet": VIOLET,
}


def rgb(hex_color: str, alpha: int | None = None):
    h = hex_color.lstrip("#")
    c = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return c + (alpha,) if alpha is not None else c


def mix(a: str, b: str, t: float) -> tuple:
    ca, cb = rgb(a), rgb(b)
    return tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))


FONT_FILES = {
    "display": "SpaceGrotesk-700.ttf",
    "display_medium": "SpaceGrotesk-500.ttf",
    "body": "Inter-Regular.otf",
    "body_medium": "Inter-Medium.otf",
    "body_semibold": "Inter-SemiBold.otf",
    "body_bold": "Inter-Bold.otf",
    "body_black": "Inter-Black.otf",
    "mono": "JetBrainsMono-700.ttf",
    "mono_medium": "JetBrainsMono-500.ttf",
    "mono_heavy": "JetBrainsMono-800.ttf",
}


FALLBACK_CHARS = {"≈": "~", "→": "->", "←": "<-", "−": "-", "×": "x", "…": "...", "’": "'", "‘": "'",
                  "“": '"', "”": '"', "–": "-", "—": "-", "≥": ">=", "≤": "<=", "•": "·"}


@lru_cache(maxsize=32)
def _cmap(path: str) -> frozenset:
    from fontTools.ttLib import TTFont
    return frozenset(TTFont(path).getBestCmap().keys())


def safe_text(text: str, f) -> str:
    """Replace characters the font cannot render (avoids tofu boxes)."""
    try:
        cm = _cmap(f.path)
    except Exception:
        return text
    if all(ord(c) in cm for c in text):
        return text
    return "".join(c if ord(c) in cm else FALLBACK_CHARS.get(c, "?" if not c.isspace() else c) for c in text)


class SafeDraw:
    """ImageDraw wrapper whose text() never draws missing glyphs."""

    def __init__(self, img):
        from PIL import ImageDraw
        self._d = ImageDraw.Draw(img)

    def text(self, xy, text, font=None, **kw):
        return self._d.text(xy, safe_text(str(text), font) if font is not None else text, font=font, **kw)

    def __getattr__(self, name):
        return getattr(self._d, name)


@lru_cache(maxsize=256)
def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONT_DIR / FONT_FILES[kind]
    return ImageFont.truetype(str(path), size)


def fit_font(kind: str, text: str, max_width: int, start: int, min_size: int = 18):
    """Largest font size (<= start) so that text fits in max_width."""
    size = start
    while size > min_size:
        f = font(kind, size)
        if f.getlength(text) <= max_width:
            return f
        size -= 2
    return font(kind, min_size)


def wrap_text(text: str, f: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if f.getlength(trial) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 3 * t * t - 2 * t * t * t


def ease_out_back(t: float, s: float = 1.4) -> float:
    t = max(0.0, min(1.0, t)) - 1
    return t * t * ((s + 1) * t + s) + 1


def fmt_money(v: float, decimals: int | None = None, prefix: str = "$") -> str:
    a = abs(v)
    sign = "-" if v < 0 else ""
    if a >= 1e12:
        s = f"{a / 1e12:.{1 if decimals is None else decimals}f}T"
    elif a >= 1e9:
        s = f"{a / 1e9:.{1 if decimals is None else decimals}f}B"
    elif a >= 1e6:
        s = f"{a / 1e6:.{2 if decimals is None else decimals}f}M"
    elif a >= 1e4:
        s = f"{a:,.0f}"
    else:
        s = f"{a:,.{0 if decimals is None else decimals}f}"
    return f"{sign}{prefix}{s}"


def fmt_value(v: float, unit: str = "", decimals: int | None = None) -> str:
    """Format a number by unit kind: '$', '%', 'x', '' or any suffix like ' yrs'."""
    if unit == "$":
        return fmt_money(v, decimals)
    if unit == "%":
        return f"{v:.{1 if decimals is None else decimals}f}%"
    if unit == "x":
        return f"{v:.{1 if decimals is None else decimals}f}x"
    d = 0 if decimals is None else decimals
    if abs(v) >= 1e6 and decimals is None:
        return fmt_money(v, None, prefix="") + unit
    return f"{v:,.{d}f}{unit}"
