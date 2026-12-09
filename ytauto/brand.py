"""Generates the channel's brand assets as real files (logo, profile, banner, watermark).

Usage:  python -m ytauto.cli brand  -> writes PNGs to brand/
All shapes are drawn at 4x and downsampled for clean anti-aliasing.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import style as S

SS = 4  # supersampling factor


def _mark(size: int, tile: bool = True, bg: str = S.INK) -> Image.Image:
    """The logo mark: a rising data line on a grid, ending in an amber point."""
    W = size * SS
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if tile:
        d.rounded_rectangle([0, 0, W - 1, W - 1], radius=int(W * 0.22), fill=S.rgb(bg, 255))
        # soft inner panel glow
        glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse([W * 0.15, W * 0.05, W * 1.05, W * 0.95], fill=S.rgb(S.PANEL, 255))
        glow = glow.filter(ImageFilter.GaussianBlur(W * 0.12))
        mask = Image.new("L", (W, W), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, W - 1], radius=int(W * 0.22), fill=255)
        img.alpha_composite(Image.composite(glow, Image.new("RGBA", (W, W)), mask))
        d = ImageDraw.Draw(img)
    # grid
    gw = max(2, int(W * 0.012))
    for y in (0.34, 0.52, 0.70):
        d.line([(W * 0.16, W * y), (W * 0.84, W * y)], fill=S.rgb(S.GRID, 255), width=gw)
    # axis
    d.line([(W * 0.16, W * 0.80), (W * 0.84, W * 0.80)], fill=S.rgb(S.MUTED, 255), width=int(W * 0.018))
    # data line
    pts = [(0.18, 0.68), (0.36, 0.56), (0.52, 0.62), (0.80, 0.27)]
    P = [(x * W, y * W) for x, y in pts]
    lw = int(W * 0.075)
    d.line(P, fill=S.rgb(S.MINT, 255), width=lw, joint="curve")
    r = lw / 2
    for (x, y) in P[:-1]:
        d.ellipse([x - r, y - r, x + r, y + r], fill=S.rgb(S.MINT, 255))
    # end point: amber dot with ink ring
    x, y = P[-1]
    R = W * 0.085
    d.ellipse([x - R, y - R, x + R, y + R], fill=S.rgb(bg, 255))
    R2 = W * 0.06
    d.ellipse([x - R2, y - R2, x + R2, y + R2], fill=S.rgb(S.AMBER, 255))
    return img.resize((size, size), Image.LANCZOS)


def logo(out: Path, size: int = 1024):
    _mark(size).save(out / "logo_mark_1024.png")


def profile(out: Path, size: int = 800):
    """Profile picture: YouTube crops to a circle, so the mark sits inside the circle-safe area."""
    bg = Image.new("RGBA", (size, size), S.rgb(S.INK, 255))
    m = _mark(int(size * 0.74), tile=True, bg=S.PANEL)
    off = (size - m.width) // 2
    bg.alpha_composite(m, (off, off))
    bg.convert("RGB").save(out / "profile_800.png")


def watermark(out: Path, size: int = 150):
    _mark(size).save(out / "watermark_150.png")


def _wordmark(draw: ImageDraw.ImageDraw, x: int, y: int, size: int):
    f = S.font("display", size)
    draw.text((x, y), "Money,", font=f, fill=S.PAPER)
    w = f.getlength("Money, ")
    draw.text((x + w, y), "Plotted", font=f, fill=S.MINT)
    return int(w + f.getlength("Plotted"))


def banner(out: Path):
    """2560x1440 channel art. Everything important is inside the 1546x423 safe area."""
    W, H = 2560, 1440
    img = Image.new("RGBA", (W, H), S.rgb(S.INK, 255))
    d = ImageDraw.Draw(img)
    # background grid
    for x in range(0, W, 80):
        d.line([(x, 0), (x, H)], fill=S.rgb("#101a2c", 255), width=1)
    for y in range(0, H, 80):
        d.line([(0, y), (W, y)], fill=S.rgb("#101a2c", 255), width=1)
    # faint background data lines (visible on TV/desktop crops)
    import math
    for k, col in enumerate([S.SKY, S.VIOLET, S.MINT]):
        pts = []
        for i in range(0, W + 40, 40):
            t = i / W
            yv = H * (0.78 - 0.35 * t ** (1.4 + k * 0.4)) + 26 * math.sin(i / (90 + 25 * k) + k)
            pts.append((i, yv))
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).line(pts, fill=S.rgb(col, 60), width=5)
        img.alpha_composite(layer)
    # dark band behind safe area for legibility
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(band).rectangle([0, 520, W, 920], fill=S.rgb(S.INK, 150))
    band = band.filter(ImageFilter.GaussianBlur(110))
    img.alpha_composite(band)
    d = ImageDraw.Draw(img)
    # safe area content (centered 1546x423 -> x 507..2053, y 508..931)
    mark = _mark(300)
    img.alpha_composite(mark, (560, 570))
    ww = _wordmark(d, 910, 585, 150)
    d.text((914, 775), "Every claim, a chart. Every chart, a source.", font=S.font("body_medium", 54), fill=S.PAPER)
    d.text((914, 858), "NEW DATA STORIES  MON · WED · FRI", font=S.font("mono", 34), fill=S.AMBER)
    img.convert("RGB").save(out / "banner_2560x1440.png", optimize=True)
    # preview of how it looks on mobile (safe area crop)
    img.crop((507, 508, 2053, 931)).convert("RGB").save(out / "banner_safe_area_preview.png")


def thumbnail_style_sheet(out: Path):
    """A palette/typography reference sheet (also used in docs)."""
    W, H = 1600, 900
    img = Image.new("RGB", (W, H), S.rgb(S.INK))
    d = ImageDraw.Draw(img)
    d.text((60, 50), "Money, Plotted · Brand sheet", font=S.font("display", 64), fill=S.PAPER)
    x = 60
    for name, hx in S.PALETTE.items():
        d.rounded_rectangle([x, 170, x + 130, 300], radius=18, fill=hx, outline=S.GRID, width=3)
        d.text((x, 315), name, font=S.font("body_semibold", 26), fill=S.PAPER)
        d.text((x, 350), hx, font=S.font("mono_medium", 22), fill=S.MUTED)
        x += 150
    d.text((60, 440), "Space Grotesk Bold: titles & thumbnails", font=S.font("display", 52), fill=S.PAPER)
    d.text((60, 520), "Inter: narration captions, labels, body text", font=S.font("body_medium", 40), fill=S.PAPER)
    d.text((60, 590), "JetBrains Mono: $1,234,567 · 7.0% · 1995-2025", font=S.font("mono", 40), fill=S.AMBER)
    img.paste(_mark(220).convert("RGB"), (1320, 620))
    img.save(out / "brand_sheet.png")


def build_all(out_dir: str | Path = S.ROOT / "brand") -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    logo(out)
    profile(out)
    watermark(out)
    banner(out)
    thumbnail_style_sheet(out)
    return sorted(out.glob("*.png"))


if __name__ == "__main__":
    for p in build_all():
        print(p)
