"""Thumbnail generator: 3 variants per video (big number / chart / versus), 1280x720 PNG."""
from __future__ import annotations

from pathlib import Path

import aggdraw
from PIL import Image, ImageDraw, ImageFilter

from .. import style as S
from ..brand import _mark

W, H = 1280, 720


def _base() -> Image.Image:
    img = Image.new("RGB", (W, H), S.rgb(S.INK))
    glow = Image.new("RGB", (W, H), S.rgb(S.INK))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W * 0.35, -H * 0.3, W * 1.3, H * 1.1], fill=S.rgb("#16243c"))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    img = Image.blend(img, glow, 0.9)
    d = ImageDraw.Draw(img)
    for x in range(0, W, 64):
        d.line([(x, 0), (x, H)], fill=S.rgb("#101a2c"))
    for y in range(0, H, 64):
        d.line([(0, y), (W, y)], fill=S.rgb("#101a2c"))
    m = _mark(86)
    img.paste(m, (36, 30), m)
    return img


def _text_block(d, text: str, x: int, y: int, maxw: int, size: int, color=S.PAPER, kind="display", max_lines=2):
    size_ = size
    while size_ > 40:
        f = S.font(kind, size_)
        lines = S.wrap_text(text.upper() if kind == "display" else text, f, maxw)
        if len(lines) <= max_lines:
            break
        size_ -= 6
    f = S.font(kind, size_)
    lines = S.wrap_text(text.upper() if kind == "display" else text, f, maxw)[:max_lines]
    for ln in lines:
        # dark outline for readability on any device
        d.text((x, y), ln, font=f, fill=color, stroke_width=4, stroke_fill=S.rgb(S.INK))
        y += int(size_ * 1.05)
    return y


def big_number(v: dict) -> Image.Image:
    img = _base()
    d = S.SafeDraw(img)
    num = v.get("number", "")
    f = S.fit_font("mono_heavy", num, W - 120, 250, 60)
    d.text((60, 150), num, font=f, fill=S.AMBER, stroke_width=6, stroke_fill=S.rgb(S.INK))
    yy = 150 + f.size + 30
    _text_block(d, v.get("text", ""), 64, yy, W - 140, 92)
    sub = v.get("subtext")
    if sub:
        d.rounded_rectangle([60, H - 92, 60 + S.font("body_bold", 34).getlength(sub) + 40, H - 38], radius=12, fill=S.MINT)
        d.text((80, H - 86), sub, font=S.font("body_bold", 34), fill=S.INK)
    return img


def chart(v: dict, series: list | None = None) -> Image.Image:
    img = _base()
    A = aggdraw.Draw(img)
    pts_sets = series or [[(i, 1.0 * 1.07 ** i) for i in range(40)], [(i, 1.0 * 1.07 ** max(0, i - 10) if i >= 10 else 0) for i in range(40)]]
    allx = [p[0] for s in pts_sets for p in s]
    ally = [p[1] for s in pts_sets for p in s]
    x0, x1, y0, y1 = 560, W - 70, 120, H - 90
    def X(x): return x0 + (x - min(allx)) / ((max(allx) - min(allx)) or 1) * (x1 - x0)
    def Y(y): return y1 - (y - min(0, min(ally))) / ((max(ally) - min(0, min(ally))) or 1) * (y1 - y0)
    for i, sset in enumerate(pts_sets[:3]):
        c = [S.MINT, S.CORAL if v.get("down") else S.SKY, S.AMBER][i]
        P = [q for x, y in sset for q in (X(x), Y(y))]
        if i == 0:
            A.polygon(P + [X(sset[-1][0]), y1, X(sset[0][0]), y1], aggdraw.Brush(S.rgb(c), 45))
        A.line(P, aggdraw.Pen(S.rgb(c), 14))
        ex, ey = X(sset[-1][0]), Y(sset[-1][1])
        A.ellipse((ex - 18, ey - 18, ex + 18, ey + 18), aggdraw.Brush(S.rgb(S.AMBER if i == 0 else c)))
    A.flush()
    d = S.SafeDraw(img)
    y = _text_block(d, v.get("text", ""), 56, 150, 520, 96, max_lines=3)
    num = v.get("number")
    if num:
        f = S.fit_font("mono_heavy", num, 500, 120, 40)
        d.text((56, y + 20), num, font=f, fill=S.AMBER, stroke_width=5, stroke_fill=S.rgb(S.INK))
    return img


def versus(v: dict) -> Image.Image:
    img = _base()
    d = S.SafeDraw(img)
    left, right = v.get("left", "A"), v.get("right", "B")
    lf = S.fit_font("mono_heavy", left, 430, 200, 50)
    rf = S.fit_font("mono_heavy", right, 430, 200, 50)
    d.text((W * 0.27, H * 0.46), left, font=lf, fill=S.SKY, anchor="mm", stroke_width=6, stroke_fill=S.rgb(S.INK))
    d.text((W * 0.73, H * 0.46), right, font=rf, fill=S.MINT, anchor="mm", stroke_width=6, stroke_fill=S.rgb(S.INK))
    d.ellipse([W / 2 - 52, H * 0.46 - 52, W / 2 + 52, H * 0.46 + 52], fill=S.AMBER)
    d.text((W / 2, H * 0.46), "VS", font=S.font("display", 50), fill=S.INK, anchor="mm")
    t = v.get("text", "")
    f = S.fit_font("display", t.upper(), W - 160, 84, 40)
    d.text((W / 2, H * 0.80), t.upper(), font=f, fill=S.PAPER, anchor="mm", stroke_width=4, stroke_fill=S.rgb(S.INK))
    return img


def make_thumbnails(variants: list[dict], out_dir: Path, series: list | None = None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, v in enumerate(variants[:3]):
        st = v.get("style", "big_number")
        img = {"big_number": big_number, "versus": versus}.get(st, None)
        im = img(v) if img else chart(v, series)
        p = out_dir / f"thumb_{chr(65 + i)}.png"
        im.save(p, optimize=True)
        # YouTube limit is 2 MB; fall back to JPEG if needed
        if p.stat().st_size > 1_900_000:
            p = p.with_suffix(".jpg")
            im.save(p, quality=90)
        paths.append(p)
    return paths
