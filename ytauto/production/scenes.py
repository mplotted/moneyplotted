"""Data-driven animated scene renderer.

Every frame is drawn from the scene's data with PIL + aggdraw (anti-aliased), so visuals are
original by construction. Scene types (spec["type"]):
  title, big_number, line_chart, bar_compare, versus, bullets, unit_grid, formula,
  timeline, quote, donut, end_card
Each scene receives `cues`: [(start, end, sentence)] from the narration so elements can appear
in sync with the voice.
"""
from __future__ import annotations

import math
from functools import lru_cache

import aggdraw
from PIL import Image, ImageDraw

from .. import style as S
from ..style import ease_in_out, ease_out_back, ease_out_cubic, fmt_value

SCENE_TYPES = ["title", "big_number", "line_chart", "bar_compare", "versus", "bullets",
               "unit_grid", "formula", "timeline", "quote", "donut", "end_card"]


@lru_cache(maxsize=8)
def background(W: int, H: int, vignette: bool = True) -> Image.Image:
    img = Image.new("RGB", (W, H), S.rgb(S.INK))
    d = ImageDraw.Draw(img)
    step = max(40, int(min(W, H) / 18))
    for x in range(0, W, step):
        d.line([(x, 0), (x, H)], fill=S.rgb("#0E1727"), width=1)
    for y in range(0, H, step):
        d.line([(0, y), (W, y)], fill=S.rgb("#0E1727"), width=1)
    if not vignette:
        return img
    # vignette
    vig = Image.new("L", (W, H), 0)
    vd = ImageDraw.Draw(vig)
    for i in range(24):
        a = int(255 * (i / 24) ** 2 * 0.55)
        inset = int(i * min(W, H) / 60)
        vd.rectangle([inset, inset, W - inset, H - inset], outline=255 - a)
    from PIL import ImageFilter
    vig = vig.filter(ImageFilter.GaussianBlur(min(W, H) / 10))
    dark = Image.new("RGB", (W, H), S.rgb("#060B14"))
    return Image.composite(img, dark, vig)


def nice_ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    if hi <= lo:
        hi = lo + 1
    span = hi - lo
    raw = span / max(1, n)
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if span / step <= n:
            break
    start = math.floor(lo / step) * step
    ticks, v = [], start
    while v <= hi + step * 0.001:
        if v >= lo - step * 0.001:
            ticks.append(round(v, 10))
        v += step
    return ticks


def lerp(a, b, t):
    return a + (b - a) * t


def clip01(x):
    return max(0.0, min(1.0, x))


class Scene:
    def __init__(self, spec: dict, dur: float, cues: list, W: int, H: int, s: float):
        self.spec, self.dur, self.cues, self.W, self.H, self.s = spec, dur, cues or [], W, H, s
        self.mx = int(110 * s * (W / max(W, H) if W < H else 1))
        self.setup()

    # ---- helpers ----
    def setup(self):
        pass

    def cue_t(self, i: int, default: float) -> float:
        return self.cues[i][0] if i < len(self.cues) else default

    def ga(self, t: float) -> float:
        return clip01(t / 0.3) * clip01((self.dur - t) / 0.25)

    def col(self, c: str, a: float = 1.0):
        return S.mix(S.INK, c, clip01(a) * self._ga)

    def F(self, kind: str, px: float):
        return S.font(kind, max(10, int(px * self.s)))

    def text(self, d, xy, txt, kind, px, color, a=1.0, anchor="la"):
        d.text(xy, txt, font=self.F(kind, px), fill=self.col(color, a), anchor=anchor)

    def header(self, d, t):
        k = self.spec.get("kicker")
        y = int(64 * self.s)
        if k:
            a = clip01((t - 0.05) / 0.4)
            sz = int(16 * self.s)
            d.rectangle([self.mx, y + 4 * self.s, self.mx + sz, y + 4 * self.s + sz], fill=self.col(S.MINT, a))
            self.text(d, (self.mx + sz + 14 * self.s, y), k.upper(), "mono", 26, S.MUTED, a)
        title = self.spec.get("title")
        if title and self.spec.get("type") not in ("title", "quote", "end_card"):
            a = clip01((t - 0.1) / 0.5)
            f = S.fit_font("display", title, self.W - 2 * self.mx, int(58 * self.s))
            d.text((self.mx, y + 44 * self.s - (1 - ease_out_cubic(a)) * 12 * self.s), title,
                   font=f, fill=self.col(S.PAPER, a))

    def footer(self, d, t):
        src = self.spec.get("source")
        if src:
            a = clip01((t - 0.8) / 0.6)
            f = S.fit_font("mono_medium", f"Source: {src}", self.W - 2 * self.mx, int(22 * self.s), 12)
            d.text((self.mx, self.H - int(58 * self.s)), f"Source: {src}", font=f, fill=self.col(S.MUTED, a))

    def frame(self, t: float) -> Image.Image:
        self._ga = self.ga(t)
        img = background(self.W, self.H, not self.spec.get("_plain")).copy()
        d = S.SafeDraw(img)
        self.header(d, t)
        self.draw(img, d, t)
        self.footer(d, t)
        return img

    def draw(self, img, d, t):
        raise NotImplementedError

    def agg(self, img):
        return aggdraw.Draw(img)

    def pen(self, color, width, a=1.0):
        return aggdraw.Pen(self.col(color, a), max(1, width * self.s))

    def brush(self, color, a=1.0, opacity=255):
        return aggdraw.Brush(self.col(color, a), opacity)


# --------------------------------------------------------------------------------------------
class TitleScene(Scene):
    """Kinetic headline. spec: text, highlight (list of words), kicker"""

    def setup(self):
        self.words = self.spec.get("text", "").split()
        hl = self.spec.get("highlight") or []
        self.hl = {w.lower().strip(".,!?:;") for h in hl for w in h.split()}
        size = int(104 * self.s) if self.W >= self.H else int(92 * self.s)
        maxw = self.W - 2 * self.mx
        while size > 30:
            f = S.font("display", size)
            lines = S.wrap_text(self.spec.get("text", ""), f, maxw)
            if len(lines) <= 4 and all(f.getlength(l) <= maxw for l in lines):
                break
            size -= 4
        self.f = S.font("display", size)
        self.lines = S.wrap_text(self.spec.get("text", ""), self.f, maxw)
        self.lh = int(size * 1.12)

    def draw(self, img, d, t):
        total_h = self.lh * len(self.lines)
        y = (self.H - total_h) // 2
        k = 0
        for line in self.lines:
            x = self.mx
            for w in line.split():
                start = 0.15 + k * 0.07
                p = ease_out_cubic(clip01((t - start) / 0.45))
                c = S.AMBER if w.lower().strip(".,!?:;") in self.hl else S.PAPER
                d.text((x, y + (1 - p) * 26 * self.s), w, font=self.f, fill=self.col(c, p))
                x += self.f.getlength(w + " ")
                k += 1
            y += self.lh
        sub = self.spec.get("subtitle")
        if sub:
            a = clip01((t - 0.4 - k * 0.07) / 0.5)
            f = S.fit_font("body_medium", sub, self.W - 2 * self.mx, int(40 * self.s))
            d.text((self.mx, y + 24 * self.s), sub, font=f, fill=self.col(S.MUTED, a))


class BigNumberScene(Scene):
    """Counter. spec: value, unit ($,%,x,'' or suffix), from, decimals, label, sublabel, color"""

    def draw(self, img, d, t):
        v1 = float(self.spec.get("value", 0))
        v0 = float(self.spec.get("from", 0))
        unit = self.spec.get("unit", "")
        dec = self.spec.get("decimals")
        color = getattr(S, str(self.spec.get("color", "amber")).upper(), S.AMBER)
        p = ease_out_cubic(clip01((t - 0.3) / 1.5))
        v = lerp(v0, v1, p)
        txt = fmt_value(v, unit, dec)
        final = fmt_value(v1, unit, dec)
        f = S.fit_font("mono_heavy", final, int(self.W - 2.4 * self.mx), int(230 * self.s), 40)
        cy = int(self.H * 0.47)
        d.text((self.W // 2, cy), txt, font=f, fill=self.col(color, clip01(t / 0.3)), anchor="mm")
        # underline growing
        uw = f.getlength(final) * ease_out_cubic(clip01((t - 0.6) / 0.8))
        uy = cy + f.size * 0.62
        d.rectangle([self.W / 2 - uw / 2, uy, self.W / 2 + uw / 2, uy + 6 * self.s], fill=self.col(color, 0.9))
        lab = self.spec.get("label")
        if lab:
            a = clip01((t - 0.7) / 0.5)
            fl = S.fit_font("body_semibold", lab, self.W - 2 * self.mx, int(48 * self.s))
            lines = S.wrap_text(lab, fl, self.W - 2 * self.mx)
            yy = uy + 40 * self.s
            for ln in lines[:2]:
                d.text((self.W // 2, yy), ln, font=fl, fill=self.col(S.PAPER, a), anchor="ma")
                yy += fl.size * 1.2
            sub = self.spec.get("sublabel")
            if sub:
                fs = S.fit_font("body", sub, self.W - 2 * self.mx, int(34 * self.s))
                d.text((self.W // 2, yy + 10 * self.s), sub, font=fs,
                       fill=self.col(S.MUTED, clip01((t - 1.1) / 0.5)), anchor="ma")


class LineChartScene(Scene):
    """spec: series[{name, points[[x,y]], color}], unit, x_unit, y_min, annotations[{x,text}],
    gap{between:[i,j], label}, x_label, draw_seconds, log"""

    def setup(self):
        self.series = [s for s in self.spec.get("series", []) if s.get("points")]
        xs = [p[0] for s in self.series for p in s["points"]]
        ys = [p[1] for s in self.series for p in s["points"]]
        self.xmin, self.xmax = min(xs), max(xs)
        ymin = self.spec.get("y_min")
        lo = min(0.0, min(ys)) if ymin is None else float(ymin)
        hi = max(ys) * 1.06 if max(ys) > 0 else 1
        self.yt = nice_ticks(lo, hi, 5)
        self.ylo, self.yhi = self.yt[0], max(self.yt[-1], hi)
        s = self.s
        self.unit = self.spec.get("unit", "")
        ylab_w = max(S.font("mono_medium", int(24 * s)).getlength(fmt_value(v, self.unit)) for v in self.yt)
        self.x0 = self.mx + ylab_w + 24 * s
        self.x1 = self.W - self.mx - int(230 * s if self.W >= self.H else 170 * s)
        self.y0 = int((262 if len(self.series) > 1 else 220) * s)
        self.y1 = self.H - int(150 * s)
        self.xt = nice_ticks(self.xmin, self.xmax, 6 if self.W >= self.H else 4)
        self.xt = [x for x in self.xt if self.xmin <= x <= self.xmax]
        dsec = self.spec.get("draw_seconds")
        self.draw_t = float(dsec) if dsec else max(2.5, min(self.dur * 0.62, 10.0))
        self.t0 = 0.5

    def X(self, x):
        return self.x0 + (x - self.xmin) / ((self.xmax - self.xmin) or 1) * (self.x1 - self.x0)

    def Y(self, y):
        return self.y1 - (y - self.ylo) / ((self.yhi - self.ylo) or 1) * (self.y1 - self.y0)

    def head(self, pts, xh):
        out = []
        for i, (x, y) in enumerate(pts):
            if x <= xh:
                out.append((x, y))
            else:
                if i > 0:
                    xa, ya = pts[i - 1]
                    f = (xh - xa) / ((x - xa) or 1)
                    out.append((xh, ya + (y - ya) * f))
                break
        return out

    def draw(self, img, d, t):
        s = self.s
        ax_a = clip01((t - 0.1) / 0.5)
        fy = self.F("mono_medium", 24)
        for v in self.yt:
            y = self.Y(v)
            d.line([(self.x0, y), (self.x1, y)], fill=self.col(S.GRID, ax_a), width=max(1, int(2 * s)))
            d.text((self.x0 - 16 * s, y), fmt_value(v, self.unit), font=fy, fill=self.col(S.MUTED, ax_a), anchor="rm")
        for x in self.xt:
            lab = str(int(x)) if float(x).is_integer() else f"{x:g}"
            lab += self.spec.get("x_unit", "")
            d.text((self.X(x), self.y1 + 18 * s), lab, font=fy, fill=self.col(S.MUTED, ax_a), anchor="ma")
        if self.spec.get("x_label"):
            d.text((self.x1, self.y1 + 56 * s), self.spec["x_label"], font=self.F("body_medium", 24),
                   fill=self.col(S.MUTED, ax_a), anchor="ra")
        # legend
        if len(self.series) > 1:
            lx, ly = self.mx, 176 * s
            for i, se in enumerate(self.series):
                c = se.get("color_hex") or S.SERIES[i % len(S.SERIES)]
                d.ellipse([lx, ly + 6 * s, lx + 18 * s, ly + 24 * s], fill=self.col(c, ax_a))
                nm = se.get("name", "")
                d.text((lx + 28 * s, ly), nm, font=self.F("body_semibold", 26), fill=self.col(S.PAPER, ax_a))
                lx += 28 * s + self.F("body_semibold", 26).getlength(nm) + 40 * s
        p = ease_in_out(clip01((t - self.t0) / self.draw_t))
        xh = lerp(self.xmin, self.xmax, p)
        # annotations (vertical markers)
        for an in (self.spec.get("annotations") or [])[:3]:
            ax = float(an["x"])
            if xh >= ax:
                a = clip01((t - self.t0 - (ax - self.xmin) / ((self.xmax - self.xmin) or 1) * self.draw_t) / 0.4)
                X = self.X(ax)
                yy = self.y0
                while yy < self.y1:
                    d.line([(X, yy), (X, min(self.y1, yy + 10 * s))], fill=self.col(S.MUTED, a * 0.8), width=max(1, int(2 * s)))
                    yy += 20 * s
                f = self.F("body_semibold", 24)
                tw = f.getlength(an["text"])
                bx = min(max(self.x0, X - tw / 2 - 12 * s), self.x1 - tw - 24 * s)
                d.rounded_rectangle([bx, self.y0 - 4 * s, bx + tw + 24 * s, self.y0 + 38 * s],
                                    radius=int(8 * s), fill=self.col(S.PANEL, a), outline=self.col(S.GRID, a))
                d.text((bx + 12 * s, self.y0 + 2 * s), an["text"], font=f, fill=self.col(S.PAPER, a))
        A = self.agg(img)
        heads = []
        for i, se in enumerate(self.series):
            c = se.get("color_hex") or S.SERIES[i % len(S.SERIES)]
            pts = self.head(se["points"], xh)
            if len(pts) < 1:
                continue
            P = [v for x, y in pts for v in (self.X(x), self.Y(y))]
            if i == 0 and len(pts) > 1:
                A.polygon(P + [self.X(pts[-1][0]), self.Y(max(self.ylo, 0)), self.X(pts[0][0]), self.Y(max(self.ylo, 0))],
                          aggdraw.Brush(self.col(c), 38))
            if len(pts) > 1:
                A.line(P, self.pen(c, 6))
            hx, hy = self.X(pts[-1][0]), self.Y(pts[-1][1])
            r = 10 * s
            A.ellipse((hx - r - 4 * s, hy - r - 4 * s, hx + r + 4 * s, hy + r + 4 * s), aggdraw.Brush(self.col(S.INK)))
            A.ellipse((hx - r, hy - r, hx + r, hy + r), aggdraw.Brush(self.col(c)))
            heads.append([hy, pts[-1][1], c, hx])
        A.flush()
        # value labels at heads, de-overlapped
        heads.sort(key=lambda h: h[0])
        f = self.F("mono", 34)
        min_gap = 44 * s
        for k in range(1, len(heads)):
            if heads[k][0] - heads[k - 1][0] < min_gap:
                heads[k][0] = heads[k - 1][0] + min_gap
        for hy, val, c, hx in heads:
            d.text((hx + 22 * s, hy), fmt_value(val, self.unit), font=f, fill=self.col(c), anchor="lm")
        # gap bracket between two series at the end
        g = self.spec.get("gap")
        if g and p >= 0.999 and len(self.series) >= 2:
            i, j = g.get("between", [0, 1])
            a = clip01((t - self.t0 - self.draw_t - 0.2) / 0.5)
            yi, yj = self.series[i]["points"][-1][1], self.series[j]["points"][-1][1]
            X = self.x1 + 8 * s
            Yi, Yj = self.Y(yi), self.Y(yj)
            d.line([(X, Yi), (X, Yj)], fill=self.col(S.AMBER, a), width=int(4 * s))
            lab = g.get("label") or ("+" + fmt_value(abs(yi - yj), self.unit))
            fg = self.F("display", 40)
            tw = fg.getlength(lab)
            bx = min(X - tw - 40 * s, self.x1 - tw - 30 * s)
            by = (Yi + Yj) / 2
            d.rounded_rectangle([bx - 14 * s, by - 32 * s, bx + tw + 14 * s, by + 32 * s], radius=int(10 * s),
                                fill=self.col(S.AMBER, a))
            d.text((bx, by), lab, font=fg, fill=S.mix(S.AMBER, S.INK, a * self._ga) if a > 0 else self.col(S.INK, 0), anchor="lm")


class BarCompareScene(Scene):
    """spec: bars[{label, value, color}], unit, highlight(index), decimals"""

    def draw(self, img, d, t):
        s = self.s
        bars = self.spec.get("bars", [])[:8]
        if not bars:
            return
        unit, dec = self.spec.get("unit", ""), self.spec.get("decimals")
        vmax = max(abs(b["value"]) for b in bars) or 1
        hl = self.spec.get("highlight")
        top, bottom = int(220 * s), self.H - int(140 * s)
        n = len(bars)
        slot = (bottom - top) / n
        bh = min(78 * s, slot * 0.62)
        fl = self.F("body_semibold", 34 if self.W >= self.H else 30)
        lab_w = min(max(fl.getlength(b["label"]) for b in bars) + 30 * s, self.W * 0.36)
        x0 = self.mx + lab_w
        maxw = self.W - self.mx - x0 - 210 * s
        fv = self.F("mono", 34)
        for i, b in enumerate(bars):
            st = 0.4 + i * (min(2.2, self.dur * 0.35) / n)
            p = ease_out_cubic(clip01((t - st) / 0.9))
            a = clip01((t - st) / 0.35)
            cy = top + slot * i + slot / 2
            c = b.get("color_hex") or (S.AMBER if hl == i else (S.MINT if hl is None else S.MUTED))
            lab = b["label"]
            lf = S.fit_font("body_semibold", lab, int(lab_w - 30 * s), fl.size, 14)
            d.text((x0 - 24 * s, cy), lab, font=lf, fill=self.col(S.PAPER, a), anchor="rm")
            w = maxw * abs(b["value"]) / vmax * p
            d.rounded_rectangle([x0, cy - bh / 2, x0 + max(w, 2), cy + bh / 2], radius=int(min(10 * s, bh / 2)),
                                fill=self.col(c, a))
            d.text((x0 + w + 16 * s, cy), fmt_value(b["value"] * p, unit, dec), font=fv, fill=self.col(c, a), anchor="lm")


class VersusScene(Scene):
    """spec: left{title,value,unit,note,color}, right{...}, verdict"""

    def card(self, d, side: dict, x0, x1, t, st, default_color):
        s = self.s
        p = ease_out_cubic(clip01((t - st) / 0.6))
        a = clip01((t - st) / 0.4)
        dx = (1 - p) * 60 * s * (-1 if x0 < self.W / 2 else 1)
        y0, y1 = int(self.H * 0.25), int(self.H * 0.74)
        c = getattr(S, str(side.get("color", default_color)).upper(), default_color)
        d.rounded_rectangle([x0 + dx, y0, x1 + dx, y1], radius=int(26 * s), fill=self.col(S.PANEL, a),
                            outline=self.col(c, a * 0.9), width=max(2, int(3 * s)))
        cx = (x0 + x1) / 2 + dx
        w = x1 - x0 - 50 * s
        ft = S.fit_font("display", side.get("title", ""), int(w), int(46 * s))
        d.text((cx, y0 + 40 * s), side.get("title", ""), font=ft, fill=self.col(S.PAPER, a), anchor="ma")
        if "value" in side:
            pv = ease_out_cubic(clip01((t - st - 0.3) / 1.2))
            final = fmt_value(float(side["value"]), side.get("unit", ""), side.get("decimals"))
            fv = S.fit_font("mono_heavy", final, int(w), int(104 * s), 24)
            d.text((cx, (y0 + y1) / 2), fmt_value(float(side["value"]) * pv, side.get("unit", ""), side.get("decimals")),
                   font=fv, fill=self.col(c, a), anchor="mm")
        note = side.get("note")
        if note:
            fn = self.F("body", 30)
            lines = S.wrap_text(note, fn, int(w))
            yy = y1 - 40 * s - len(lines[:3]) * fn.size * 1.2
            for ln in lines[:3]:
                d.text((cx, yy), ln, font=fn, fill=self.col(S.MUTED, a), anchor="ma")
                yy += fn.size * 1.2

    def draw(self, img, d, t):
        s = self.s
        gap = 90 * s
        mid = self.W / 2
        self.card(d, self.spec.get("left", {}), self.mx, mid - gap / 2, t, 0.25, S.SKY)
        self.card(d, self.spec.get("right", {}), mid + gap / 2, self.W - self.mx, t, 0.55, S.MINT)
        a = clip01((t - 0.8) / 0.4)
        r = 40 * s
        cy = self.H * 0.495
        d.ellipse([mid - r, cy - r, mid + r, cy + r], fill=self.col(S.INK, a), outline=self.col(S.MUTED, a), width=int(3 * s))
        d.text((mid, cy), "vs", font=self.F("display", 34), fill=self.col(S.PAPER, a), anchor="mm")
        v = self.spec.get("verdict")
        if v:
            st = max(1.6, self.cue_t(1, self.dur * 0.55))
            av = clip01((t - st) / 0.5)
            fvv = S.fit_font("body_bold", v, self.W - 2 * self.mx, int(40 * s))
            d.text((self.W / 2, self.H * 0.80), v, font=fvv, fill=self.col(S.AMBER, av), anchor="ma")


class BulletsScene(Scene):
    """spec: title, items[str]"""

    def draw(self, img, d, t):
        s = self.s
        items = self.spec.get("items", [])[:5]
        n = len(items)
        if not n:
            return
        top = int(230 * s)
        avail = self.H - top - int(130 * s)
        f = self.F("body_semibold", 44 if self.W >= self.H else 40)
        maxw = self.W - 2 * self.mx - 110 * s
        blocks = [S.wrap_text(it, f, int(maxw))[:3] for it in items]
        total = sum(len(b) * f.size * 1.25 for b in blocks) + (n - 1) * 34 * s
        y = top + max(0, (avail - total) / 2)
        for i, lines in enumerate(blocks):
            st = self.cue_t(i + (1 if len(self.cues) > n else 0), 0.4 + i * (self.dur * 0.7 / n)) if self.cues else 0.4 + i * 0.6
            st = min(st, self.dur - 1.0)
            p = ease_out_cubic(clip01((t - st) / 0.5))
            x = self.mx + (1 - p) * 30 * s
            r = 30 * s
            cy = y + f.size * 0.62
            d.ellipse([x, cy - r, x + 2 * r, cy + r], fill=self.col(S.MINT, p))
            d.text((x + r, cy), str(i + 1), font=self.F("display", 32), fill=self.col(S.INK, p) if p > 0 else self.col(S.INK, 0), anchor="mm")
            yy = y
            for ln in lines:
                d.text((x + 2 * r + 30 * s, yy), ln, font=f, fill=self.col(S.PAPER, p))
                yy += f.size * 1.25
            y = yy + 34 * s


class UnitGridScene(Scene):
    """spec: highlight (count out of 100), label, sublabel, color"""

    def draw(self, img, d, t):
        s = self.s
        n_hl = int(self.spec.get("highlight", 0))
        c = getattr(S, str(self.spec.get("color", "amber")).upper(), S.AMBER)
        landscape = self.W >= self.H
        size = (self.H - 400 * s) if landscape else (self.W - 2 * self.mx)
        size = min(size, self.H * 0.62)
        gx = self.mx + 20 * s if landscape else (self.W - size) / 2
        gy = int(230 * s) if landscape else int(200 * s)
        cell = size / 10
        r = cell * 0.36
        A = self.agg(img)
        p = clip01((t - 0.6) / 1.8)
        lit = int(round(n_hl * ease_in_out(p)))
        base_a = clip01((t - 0.1) / 0.6)
        for k in range(100):
            row, colm = divmod(k, 10)
            cx, cy = gx + colm * cell + cell / 2, gy + row * cell + cell / 2
            on = k < lit
            br = aggdraw.Brush(self.col(c if on else S.GRID, base_a))
            A.ellipse((cx - r, cy - r, cx + r, cy + r), br)
        A.flush()
        a = clip01((t - 1.0) / 0.6)
        if landscape:
            tx = gx + size + 90 * s
            ty = gy + size * 0.18
            maxw = self.W - tx - self.mx
        else:
            tx, ty, maxw = self.mx, gy + size + 50 * s, self.W - 2 * self.mx
        d.text((tx, ty), f"{lit} in 100", font=self.F("mono_heavy", 110 if landscape else 90), fill=self.col(c, base_a))
        lab = self.spec.get("label", "")
        fl = self.F("body_semibold", 42)
        yy = ty + 140 * s
        for ln in S.wrap_text(lab, fl, int(maxw))[:3]:
            d.text((tx, yy), ln, font=fl, fill=self.col(S.PAPER, a))
            yy += fl.size * 1.25
        sub = self.spec.get("sublabel")
        if sub:
            fs = self.F("body", 30)
            for ln in S.wrap_text(sub, fs, int(maxw))[:3]:
                d.text((tx, yy + 10 * s), ln, font=fs, fill=self.col(S.MUTED, a))
                yy += fs.size * 1.25


class FormulaScene(Scene):
    """spec: lines[str], result(str)"""

    def draw(self, img, d, t):
        s = self.s
        lines = self.spec.get("lines", [])[:5]
        res = self.spec.get("result")
        allx = lines + ([res] if res else [])
        f = S.fit_font("mono", max(allx, key=len) if allx else "x", self.W - 2 * self.mx, int(60 * s), 20)
        lh = f.size * 1.6
        total = lh * len(allx)
        y = (self.H - total) / 2 + 30 * s
        n = len(allx)
        for i, ln in enumerate(allx):
            st = self.cue_t(i, 0.4 + i * self.dur * 0.6 / max(1, n))
            st = min(st, self.dur - 1.0)
            a = clip01((t - st) / 0.45)
            is_res = res is not None and i == n - 1
            c = S.AMBER if is_res else S.PAPER
            ff = S.fit_font("mono_heavy", ln, self.W - 2 * self.mx, int(f.size * 1.35), 20) if is_res else f
            d.text((self.W / 2, y + (1 - ease_out_cubic(a)) * 16 * s), ln, font=ff, fill=self.col(c, a), anchor="ma")
            y += lh * (1.25 if is_res else 1)


class TimelineScene(Scene):
    """spec: events[{label, text}]"""

    def draw(self, img, d, t):
        s = self.s
        ev = self.spec.get("events", [])[:6]
        n = len(ev)
        if not n:
            return
        y = self.H * 0.55
        span = self.W - 2 * self.mx
        # labels alternate above/below the line, so each one may use up to ~2 gaps of width
        ww = min(span / max(1, n - 1) * 1.7 if n > 1 else span * 0.6, 520 * s)
        x0, x1 = self.mx + ww / 2, self.W - self.mx - ww / 2
        q = (t - 0.2) / max(1.5, self.dur * 0.7)   # unclipped, so the last event can finish fading in
        p = ease_in_out(clip01(q))
        d.line([(x0, y), (lerp(x0, x1, p), y)], fill=self.col(S.MUTED), width=int(4 * s))
        fw = ww / 2
        for i, e in enumerate(ev):
            fx = i / max(1, n - 1) if n > 1 else 0.5
            if p < fx - 1e-6:
                continue
            X = lerp(x0, x1, fx)
            a = clip01((q - fx) * 6 + 0.25)
            r = 14 * s
            d.ellipse([X - r, y - r, X + r, y + r], fill=self.col(S.MINT, a), outline=self.col(S.INK, a), width=int(4 * s))
            up = i % 2 == 0
            fl = self.F("mono", 32)
            ft = self.F("body_medium", 28)
            lines = S.wrap_text(e.get("text", ""), ft, int(ww * 0.95))[:3]
            if up:
                yy = y - 50 * s - len(lines) * ft.size * 1.2
                d.text((X, yy - 44 * s), e.get("label", ""), font=fl, fill=self.col(S.AMBER, a), anchor="ma")
            else:
                yy = y + 40 * s
                d.text((X, yy), e.get("label", ""), font=fl, fill=self.col(S.AMBER, a), anchor="ma")
                yy += 46 * s
            for ln in lines:
                d.text((X, yy), ln, font=ft, fill=self.col(S.PAPER, a), anchor="ma")
                yy += ft.size * 1.2


class QuoteScene(Scene):
    """spec: text, attribution"""

    def draw(self, img, d, t):
        s = self.s
        txt = self.spec.get("text", "")
        maxw = self.W - 2 * self.mx - 60 * s
        size = int(64 * s)
        while size > 24:
            f = S.font("display_medium", size)
            lines = S.wrap_text(txt, f, int(maxw))
            if len(lines) <= 5:
                break
            size -= 4
        f = S.font("display_medium", size)
        lines = S.wrap_text(txt, f, int(maxw))
        lh = size * 1.25
        y = (self.H - lh * len(lines)) / 2 - 20 * s
        a = clip01((t - 0.2) / 0.6)
        d.rectangle([self.mx, y, self.mx + 8 * s, y + lh * len(lines)], fill=self.col(S.MINT, a))
        for i, ln in enumerate(lines):
            ai = clip01((t - 0.25 - i * 0.12) / 0.5)
            d.text((self.mx + 40 * s, y + i * lh), ln, font=f, fill=self.col(S.PAPER, ai))
        at = self.spec.get("attribution")
        if at:
            d.text((self.mx + 40 * s, y + lh * len(lines) + 30 * s), "— " + at, font=self.F("mono_medium", 28),
                   fill=self.col(S.MUTED, clip01((t - 0.8) / 0.5)))


class DonutScene(Scene):
    """spec: segments[{label, value, color}], center_label, unit"""

    def draw(self, img, d, t):
        s = self.s
        seg = self.spec.get("segments", [])[:6]
        tot = sum(max(0, x["value"]) for x in seg) or 1
        landscape = self.W >= self.H * 1.3   # 16:9 -> legend beside; square (Shorts) / portrait -> legend below
        R = (self.H * 0.30) if landscape else min(self.W * 0.28, self.H * 0.22)
        cx = self.mx + R + 40 * s if landscape else self.W / 2
        cy = self.H * 0.55 if landscape else self.H * 0.47
        p = ease_in_out(clip01((t - 0.3) / 1.6))
        A = self.agg(img)
        ang = 90.0
        for i, x in enumerate(seg):
            c = x.get("color_hex") or S.SERIES[i % len(S.SERIES)]
            sweep = 360 * x["value"] / tot * p
            if sweep > 0.2:
                A.pieslice((cx - R, cy - R, cx + R, cy + R), ang - sweep, ang, aggdraw.Brush(self.col(c)))
            ang -= sweep
        ri = R * 0.62
        A.ellipse((cx - ri, cy - ri, cx + ri, cy + ri), aggdraw.Brush(S.rgb(S.INK)))
        A.flush()
        cl = self.spec.get("center_label")
        if cl:
            f = S.fit_font("display", cl, int(ri * 1.6), int(56 * s))
            d.text((cx, cy), cl, font=f, fill=self.col(S.PAPER, clip01((t - 1.2) / 0.5)), anchor="mm")
        lf, mf = self.F("body_semibold", 34), self.F("mono", 34)
        rows_w = max((46 * s + lf.getlength(x["label"]) + 24 * s + mf.getlength("100%") for x in seg), default=0)
        lx = cx + R + 90 * s if landscape else max(self.mx, (self.W - rows_w) / 2)
        ly = cy - R * 0.8 if landscape else cy + R + 50 * s
        for i, x in enumerate(seg):
            c = x.get("color_hex") or S.SERIES[i % len(S.SERIES)]
            a = clip01((t - 0.5 - i * 0.2) / 0.4)
            d.rounded_rectangle([lx, ly + 6 * s, lx + 28 * s, ly + 34 * s], radius=int(6 * s), fill=self.col(c, a))
            pct = 100 * x["value"] / tot
            d.text((lx + 46 * s, ly), f"{x['label']}", font=self.F("body_semibold", 34), fill=self.col(S.PAPER, a))
            lw = self.F("body_semibold", 34).getlength(x["label"])
            d.text((lx + 46 * s + lw + 24 * s, ly), f"{pct:.0f}%", font=self.F("mono", 34), fill=self.col(c, a))
            ly += 66 * s


class EndCardScene(Scene):
    """spec: next_title, cta. Leaves space for YouTube end-screen elements (right side)."""

    def draw(self, img, d, t):
        s = self.s
        a = clip01((t - 0.2) / 0.5)
        d.text((self.mx, self.H * 0.16), "Watch next", font=self.F("mono", 34), fill=self.col(S.MINT, a))
        # video element placeholder (YouTube end screen: left)
        bx0, by0 = self.mx, self.H * 0.25
        bw = self.W * 0.42
        bh = bw * 9 / 16
        d.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=int(20 * s), outline=self.col(S.GRID, a),
                            width=int(4 * s), fill=self.col(S.PANEL, a))
        nt = self.spec.get("next_title", "")
        f = self.F("display", 46)
        yy = by0 + bh / 2 - 60 * s
        for ln in S.wrap_text(nt, f, int(bw - 60 * s))[:3]:
            d.text((bx0 + bw / 2, yy), ln, font=f, fill=self.col(S.PAPER, a), anchor="ma")
            yy += f.size * 1.2
        # subscribe placeholder (right)
        r = self.H * 0.17
        cx, cy = self.W * 0.74, by0 + bh / 2
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=self.col(S.MINT, a), width=int(5 * s), fill=self.col(S.PANEL, a))
        d.text((cx, cy + r + 30 * s), self.spec.get("cta", "Subscribe for a new chart every week"),
               font=self.F("body_semibold", 32), fill=self.col(S.PAPER, a), anchor="ma")
        from ..brand import _mark
        m = _mark(int(r * 1.2)).convert("RGBA")
        if a > 0.05:
            if a < 1:
                alpha = m.getchannel("A").point(lambda v: int(v * a))
                m.putalpha(alpha)
            img.paste(m, (int(cx - m.width / 2), int(cy - m.height / 2)), m)
        d.text((self.mx, self.H - 110 * s), "Money, Plotted · Every claim, a chart. Every chart, a source.",
               font=self.F("body_medium", 28), fill=self.col(S.MUTED, a))


REGISTRY = {
    "title": TitleScene, "big_number": BigNumberScene, "line_chart": LineChartScene,
    "bar_compare": BarCompareScene, "versus": VersusScene, "bullets": BulletsScene,
    "unit_grid": UnitGridScene, "formula": FormulaScene, "timeline": TimelineScene,
    "quote": QuoteScene, "donut": DonutScene, "end_card": EndCardScene,
}


def make_scene(spec: dict, dur: float, cues, W: int, H: int, s: float) -> Scene:
    cls = REGISTRY.get(spec.get("type"))
    if not cls:
        raise ValueError(f"unknown scene type {spec.get('type')}")
    return cls(spec, dur, cues, W, H, s)
