"""Animated charts drawn frame-by-frame with PIL in brand colours.

Each chart is an object with .frame(t) -> RGB PIL image (W x H) so it can be rendered as its own
30 fps clip. Layout is designed on a 1920x1080 reference and scaled.

Kinds: bar (bars grow), line (line draws), counter (number counts up), bar_race (simple).
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from .. import config as C
from ..render import easing as E
from ..render.layers import navy_background
from ..render.text import fmt_number, font, render_text, text_size

PALETTE = ["gold", "green", "#5B8DEF", "red", "white"]


def _col(name: str) -> tuple[int, int, int]:
    return C.rgb(name)


def _auto_decimals(values: list[float]) -> int:
    if all(float(v).is_integer() for v in values):
        return 0
    return 1 if all(round(v, 1) == v for v in values) else 2


def unit_affixes(unit: str) -> tuple[str, str]:
    """'$B' -> ('$', 'B'); '%' -> ('', '%'); 'M members' -> ('', ' M members')."""
    unit = unit or ""
    for cur in ("$", "£", "€"):
        if unit.startswith(cur):
            return cur, unit[1:]
    if unit in ("%", "x"):
        return "", unit
    return "", (" " + unit) if unit else ""


class ChartBase:
    def __init__(self, spec: dict, W: int, H: int, dur: float, right_reserve: float = 0.0):
        self.spec, self.W, self.H, self.dur = spec, W, H, dur
        self.s = H / 1080
        self.vertical = H > W
        self.bg = navy_background(W, H)
        s = self.s
        # plot rectangle (reference coords scaled); keep bottom free for source + captions
        if self.vertical:
            self.plot = (int(0.04 * W), int(0.13 * H), int(0.96 * W), int(0.88 * H))
        else:
            right = int(W * (0.915 - right_reserve))
            self.plot = (int(0.083 * W), int(230 * s), right, int(790 * s))
        self.unit = str(spec.get("unit", ""))
        self.prefix, self.suffix = unit_affixes(self.unit)
        self.prefix = spec.get("prefix", self.prefix)
        self.suffix = spec.get("suffix", self.suffix)
        self.title_img = None
        if spec.get("title"):
            f = font("title", int(64 * s))
            self.title_img = render_text(spec["title"], f, _col("white"))
            if self.title_img.width > W * 0.88:
                f = font("title", int(64 * s * W * 0.88 / self.title_img.width))
                self.title_img = render_text(spec["title"], f, _col("white"))
        src = spec.get("source", "")
        self.source_img = render_text(f"Source: {src}", font("label", int(26 * s)), (200, 210, 225)) if src else None

    def base(self, t: float) -> Image.Image:
        img = self.bg.copy()
        s = self.s
        if self.title_img is not None:
            p = E.ease_out_cubic(t / 0.45)
            ty = int((70 * s if not self.vertical else 0.13 * self.H) - (1 - p) * 40 * s)
            tl = self.title_img
            if p < 1:
                tl = tl.copy()
                tl.putalpha(tl.getchannel("A").point(lambda v: int(v * p)))
            img.paste(tl, ((self.W - tl.width) // 2, ty), tl)
            # gold underline grows
            uw = int(tl.width * 0.25 * E.ease_out_cubic((t - 0.15) / 0.5))
            if uw > 0:
                d = ImageDraw.Draw(img)
                y = ty + tl.height + int(14 * s)
                d.rectangle([self.W // 2 - uw // 2, y, self.W // 2 + uw // 2, y + int(7 * s)], fill=_col("gold"))
        if self.source_img is not None:
            if self.vertical:
                sy = int(0.92 * self.H) - self.source_img.height
            else:
                lay = C.brand().get("layout", {}).get("long", {})
                cap_top = int(round(self.H * float(lay.get("caption_band", [0.87, 0.96])[0])))
                gap = max(24, int(round(float(lay.get("source_gap_px", 24)) * s)))
                max_sy = cap_top - gap - self.source_img.height
                sy = min(int(838 * s), max_sy)
            sx = int(0.042 * self.W)
            self.source_box = (sx, sy, sx + self.source_img.width, sy + self.source_img.height)
            img.paste(self.source_img, (sx, sy), self.source_img)
        else:
            self.source_box = None
        return img

    def frame(self, t: float) -> Image.Image:  # pragma: no cover - abstract
        raise NotImplementedError


class BarChart(ChartBase):
    def __init__(self, spec, W, H, dur, right_reserve=0.0):
        super().__init__(spec, W, H, dur, right_reserve)
        self.values = [float(v) for v in spec["values"]]
        self.labels = [str(x) for x in spec["labels"]]
        self.dec = spec.get("decimals", _auto_decimals(self.values))
        hl = spec.get("highlight", len(self.values) - 1)
        self.highlight = hl if isinstance(hl, int) else None
        n = len(self.values)
        self.grow = 0.7
        self.stagger = min(0.18, max(0.06, (dur * 0.45) / max(n, 1)))
        self.lab_font = font("label_semibold", int((34 if (self.vertical or n <= 8) else 28) * self.s))
        val_sz = int((44 if n <= 8 else 32) * self.s)
        slot_w = (self.plot[2] - self.plot[0]) / max(n, 1)
        widest_val = max((fmt_number(v, self.dec, self.prefix, self.suffix) for v in self.values), key=len)
        while val_sz > int(16 * self.s):
            vf = font("title", val_sz)
            if text_size(widest_val, vf, max(1, int(3 * self.s)))[0] <= slot_w * 0.92:
                break
            val_sz = int(val_sz * 0.9)
        self.val_font = font("title", val_sz)

    def frame(self, t: float) -> Image.Image:
        img = self.base(t)
        d = ImageDraw.Draw(img)
        x0, y0, x1, y1 = self.plot
        s = self.s
        vmax = max(max(self.values), 0) or 1.0
        vmin = min(min(self.values), 0)
        rng = (vmax - vmin) * 1.18 or 1.0
        lab_h = int(60 * s)
        base_y = y1 - lab_h - int((-vmin) / rng * (y1 - lab_h - y0))
        # grid
        for k in range(1, 5):
            gy = base_y - int(k / 4 * (base_y - y0) * 0.9)
            d.line([(x0, gy), (x1, gy)], fill=_col("navy_light"), width=max(1, int(2 * s)))
        n = len(self.values)
        slot = (x1 - x0) / n
        bw = slot * 0.62
        for i, (v, lab) in enumerate(zip(self.values, self.labels)):
            p = 1.0 if self.spec.get("instant_final") else E.ease_out_cubic((t - 0.05 - i * self.stagger) / self.grow)
            cx = x0 + slot * (i + 0.5)
            hpx = (abs(v) / rng) * (y1 - lab_h - y0) * p
            colour = _col("red") if v < 0 else (_col("gold") if i == self.highlight else _col("green"))
            if p > 0:
                top, bot = (base_y - hpx, base_y) if v >= 0 else (base_y, base_y + hpx)
                d.rounded_rectangle([cx - bw / 2, top, cx + bw / 2, bot], radius=int(10 * s) if hpx > 20 * s else 0,
                                    fill=colour, outline=(0, 0, 0), width=max(2, int(4 * s)))
                vt = render_text(fmt_number(v * p, self.dec, self.prefix, self.suffix), self.val_font, _col("white"),
                                 stroke=max(1, int(3 * s)), stroke_fill=(0, 0, 0))
                vy = (top - vt.height - 10 * s) if v >= 0 else (bot + 8 * s)
                img.paste(vt, (int(cx - vt.width / 2), int(vy)), vt)
            lt = render_text(lab, self.lab_font, _col("white"))
            img.paste(lt, (int(cx - lt.width / 2), int(y1 - lab_h + 14 * s)), lt)
        d.line([(x0, base_y), (x1, base_y)], fill=_col("white"), width=max(2, int(4 * s)))
        return img


class LineChart(ChartBase):
    def __init__(self, spec, W, H, dur, right_reserve=0.0):
        super().__init__(spec, W, H, dur, right_reserve)
        self.values = [float(v) for v in spec["values"]]
        self.labels = [str(x) for x in spec["labels"]]
        self.dec = spec.get("decimals", _auto_decimals(self.values))
        self.draw_s = min(1.2, max(0.6, dur * 0.45))
        up = self.values[-1] >= self.values[0]
        self.colour = _col(spec.get("color", "green" if up else "red"))
        self.lab_font = font("label_semibold", int((34 if self.vertical else 30) * self.s))
        self.val_font = font("title", int(46 * self.s))

    def _points(self):
        x0, y0, x1, y1 = self.plot
        s = self.s
        lab_h = int(60 * s)
        vmin, vmax = min(self.values), max(self.values)
        pad = (vmax - vmin) * 0.15 or abs(vmax) * 0.1 or 1.0
        lo, hi = vmin - pad, vmax + pad
        if vmin >= 0 and lo < 0:
            lo = 0
        n = len(self.values)
        inner_l, inner_r = x0 + 40 * s, x1 - 40 * s
        top, bot = y0 + 70 * s, y1 - lab_h
        pts = []
        for i, v in enumerate(self.values):
            x = inner_l + (inner_r - inner_l) * (i / max(n - 1, 1))
            y = bot - (v - lo) / (hi - lo) * (bot - top)
            pts.append((x, y))
        return pts, bot

    def frame(self, t: float) -> Image.Image:
        img = self.base(t)
        s = self.s
        x0, y0, x1, y1 = self.plot
        pts, bot = self._points()
        d = ImageDraw.Draw(img)
        for k in range(0, 5):
            gy = bot - k / 4 * (bot - y0 - 70 * s)
            d.line([(x0, gy), (x1, gy)], fill=_col("navy_light"), width=max(1, int(2 * s)))
        # x labels (thin out if many)
        n = len(pts)
        step = 1 if n <= 10 else max(1, n // 8)
        for i in range(0, n, step):
            lt = render_text(self.labels[i], self.lab_font, _col("white"))
            img.paste(lt, (int(pts[i][0] - lt.width / 2), int(bot + 16 * s)), lt)
        p = E.ease_in_out_cubic(max(0.05, (t - 0.05) / self.draw_s))
        if p <= 0:
            return img
        # partial polyline up to progress p
        total = n - 1
        pos = p * total
        k = int(pos)
        frac = pos - k
        seg = pts[: k + 1]
        if k < total:
            ax, ay = pts[k]
            bx, by = pts[k + 1]
            seg = seg + [(ax + (bx - ax) * frac, ay + (by - ay) * frac)]
        # supersampled line layer (plot region only) for smooth edges
        ss = 2
        lw = int(10 * s)
        ox, oy = int(x0 - 40 * s), int(y0 - 20 * s)
        rw, rh = int(x1 - ox + 40 * s), int(bot - oy + 40 * s)
        big = Image.new("RGBA", (rw * ss, rh * ss), (0, 0, 0, 0))
        bd = ImageDraw.Draw(big)
        sp = [((x - ox) * ss, (y - oy) * ss) for x, y in seg]
        if len(sp) >= 2:
            bd.line(sp, fill=(0, 0, 0, 255), width=(lw + int(8 * s)) * ss, joint="curve")
            bd.line(sp, fill=self.colour + (255,), width=lw * ss, joint="curve")
        for (x, y) in sp[:-1]:
            r = 9 * s * ss
            bd.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=int(3 * s * ss))
        hx, hy = sp[-1]
        r = 16 * s * ss
        bd.ellipse([hx - r, hy - r, hx + r, hy + r], fill=_col("gold") + (255,), outline=(0, 0, 0, 255), width=int(4 * s * ss))
        small = big.resize((rw, rh), Image.BILINEAR)
        img.paste(small, (ox, oy), small)
        hx, hy = hx / ss + ox, hy / ss + oy
        # head value label counts along the line
        hv = self.values[min(k, total)] if k >= total else self.values[k] + (self.values[k + 1] - self.values[k]) * frac
        vt = render_text(fmt_number(hv, self.dec, self.prefix, self.suffix), self.val_font, _col("white"),
                         stroke=max(1, int(3 * s)), stroke_fill=(0, 0, 0))
        lx = min(max(hx - vt.width / 2, x0), x1 - vt.width)
        img.paste(vt, (int(lx), int(hy - vt.height - 26 * s)), vt)
        return img


class CounterChart(ChartBase):
    def __init__(self, spec, W, H, dur, right_reserve=0.0):
        super().__init__(spec, W, H, dur, right_reserve)
        self.value = float(spec["value"])
        self.dec = spec.get("decimals", _auto_decimals([self.value]))
        self.count_s = 0.55 if self.vertical else min(1.15, max(0.6, dur * 0.35))
        self.big = font("title", int(230 * self.s * (0.62 if self.vertical else 1)))
        final = fmt_number(self.value, self.dec, self.prefix, self.suffix)
        self.final_w = text_size(final, self.big, int(6 * self.s))[0]
        self.colour = _col(spec.get("color", "gold"))
        lab = spec.get("label", "")
        self.label_img = render_text(lab, font("title_bold", int(54 * self.s)), _col("white")) if lab else None

    def frame(self, t: float) -> Image.Image:
        img = self.base(t)
        s = self.s
        p = 1.0 if self.spec.get("instant_final") else E.ease_out_cubic(max(0.20 if self.vertical else 0.0, (t - (0.0 if self.vertical else 0.05)) / self.count_s))
        txt = fmt_number(self.value * p, self.dec, self.prefix, self.suffix)
        ti = render_text(txt, self.big, self.colour, stroke=int(6 * s), stroke_fill=(0, 0, 0), shadow=int(8 * s))
        cy = self.H * (0.43 if not self.vertical else 0.42)
        pulse = 1.0
        done = (t - 0.3) - self.count_s
        if 0 < done < 0.3:
            pulse = 1 + 0.06 * (1 - abs(done / 0.15 - 1))
        if pulse != 1.0:
            ti = ti.resize((int(ti.width * pulse), int(ti.height * pulse)), Image.BILINEAR)
        x = (self.W - self.final_w * pulse) / 2
        img.paste(ti, (int(x), int(cy - ti.height / 2)), ti)
        if self.label_img is not None:
            a = E.ease_out_cubic((t - 0.5) / 0.4)
            li = self.label_img.copy()
            li.putalpha(li.getchannel("A").point(lambda v: int(v * a)))
            img.paste(li, ((self.W - li.width) // 2, int(cy + ti.height / 2 + 30 * s)), li)
        return img


class BarRace(ChartBase):
    def __init__(self, spec, W, H, dur, right_reserve=0.0):
        super().__init__(spec, W, H, dur, right_reserve)
        self.labels = [str(x) for x in spec["labels"]]
        self.frames = spec["frames"]
        allv = [v for fr in self.frames for v in fr["values"]]
        self.dec = spec.get("decimals", _auto_decimals(allv))
        cols = spec.get("colors") or [PALETTE[i % len(PALETTE)] for i in range(len(self.labels))]
        self.colours = [_col(c) for c in cols]
        self.lab_font = font("label_semibold", int(34 * self.s))
        self.val_font = font("title", int(36 * self.s))
        self.year_font = font("title", int(120 * self.s))
        self.lead = 0.4
        self.hold = 0.6
        self.ranks = []
        for fr in self.frames:
            order = sorted(range(len(self.labels)), key=lambda i: -fr["values"][i])
            r = [0] * len(self.labels)
            for pos, i in enumerate(order):
                r[i] = pos
            self.ranks.append(r)

    def frame(self, t: float) -> Image.Image:
        img = self.base(t)
        s = self.s
        d = ImageDraw.Draw(img)
        nf = len(self.frames)
        span = max(0.1, self.dur - self.lead - self.hold)
        pos = E.clamp((t - self.lead) / span) * (nf - 1)
        k = min(int(pos), nf - 2)
        f = E.ease_in_out_cubic(pos - k)
        va, vb = self.frames[k]["values"], self.frames[k + 1]["values"]
        ra, rb = self.ranks[k], self.ranks[k + 1]
        vals = [a + (b - a) * f for a, b in zip(va, vb)]
        ranks = [a + (b - a) * f for a, b in zip(ra, rb)]
        x0, y0, x1, y1 = self.plot
        n = len(self.labels)
        lab_w = int(230 * s)
        bx0 = x0 + lab_w
        slot = (y1 - y0) / n
        bh = slot * 0.7
        vmax = max(vals) or 1.0
        for i in range(n):
            cy = y0 + slot * (ranks[i] + 0.5)
            w = (x1 - bx0 - int(200 * s)) * max(vals[i], 0) / vmax
            grow = E.ease_out_cubic((t - 0.1) / 0.5)
            w *= grow
            d.rounded_rectangle([bx0, cy - bh / 2, bx0 + max(w, 2), cy + bh / 2], radius=int(8 * s),
                                fill=self.colours[i], outline=(0, 0, 0), width=max(2, int(3 * s)))
            lt = render_text(self.labels[i], self.lab_font, _col("white"))
            img.paste(lt, (int(bx0 - lt.width - 20 * s), int(cy - lt.height / 2)), lt)
            vt = render_text(fmt_number(vals[i] * grow, self.dec, self.prefix, self.suffix), self.val_font, _col("white"),
                             stroke=max(1, int(3 * s)), stroke_fill=(0, 0, 0))
            img.paste(vt, (int(bx0 + w + 14 * s), int(cy - vt.height / 2)), vt)
        cur = self.frames[k + 1 if f > 0.5 else k].get("label", "")
        if cur:
            yt = render_text(str(cur), self.year_font, (90, 120, 170))
            img.paste(yt, (int(x1 - yt.width), int(y1 - yt.height)), yt)
        return img


class HBarChart(ChartBase):
    """Horizontal bar chart (supports log_scale=True for wide-range counts like 80 / 1,540 / 81,100)."""

    def __init__(self, spec, W, H, dur, right_reserve=0.0):
        super().__init__(spec, W, H, dur, right_reserve)
        self.values = [float(v) for v in spec["values"]]
        self.labels = [str(x) for x in spec["labels"]]
        self.dec = spec.get("decimals", 0)
        self.log_scale = bool(spec.get("log_scale", False))
        self.highlight = spec.get("highlight")
        self.stagger = min(0.18, 0.5 / max(len(self.values), 1))
        self.grow = 0.55
        self.lab_font = font("title_bold", int((34 if self.vertical else 42) * self.s))
        self.val_font = font("title", int((36 if self.vertical else 46) * self.s))

    def frame(self, t: float) -> Image.Image:
        import math
        img = self.base(t)
        d = ImageDraw.Draw(img)
        x0, y0, x1, y1 = self.plot
        s = self.s
        n = len(self.values)
        lab_w = int((x1 - x0) * 0.28)
        bx0 = x0 + lab_w
        max_bar_w = max(80, int((x1 - bx0) * 0.78))
        slot = (y1 - y0) / max(n, 1)
        bh = min(slot * 0.58, 110 * s)

        def _norm(v: float) -> float:
            if self.log_scale:
                return math.log10(max(1.0, abs(v)) + 1.0)
            return max(0.0, abs(v))

        vmax = max((_norm(v) for v in self.values), default=1.0) or 1.0
        for i, (v, lab) in enumerate(zip(self.values, self.labels)):
            p = 1.0 if self.spec.get("instant_final") else E.ease_out_cubic((t - 0.05 - i * self.stagger) / self.grow)
            cy = y0 + slot * (i + 0.5)
            frac = _norm(v) / vmax
            w = max(14 * s, max_bar_w * frac * p) if p > 0 else 0
            colour = _col("gold") if i == self.highlight else _col("green")
            lt = render_text(lab, self.lab_font, _col("white"))
            img.paste(lt, (int(bx0 - lt.width - 24 * s), int(cy - lt.height / 2)), lt)
            if p > 0:
                d.rounded_rectangle(
                    [bx0, cy - bh / 2, bx0 + w, cy + bh / 2],
                    radius=int(12 * s),
                    fill=colour,
                    outline=(0, 0, 0),
                    width=max(2, int(4 * s)),
                )
                vt = render_text(
                    fmt_number(v * p, self.dec, self.prefix, self.suffix),
                    self.val_font,
                    _col("white"),
                    stroke=max(1, int(3 * s)),
                    stroke_fill=(0, 0, 0),
                )
                img.paste(vt, (int(bx0 + w + 18 * s), int(cy - vt.height / 2)), vt)
        d.line([(bx0, y0), (bx0, y1)], fill=_col("white"), width=max(2, int(4 * s)))
        return img


KINDS = {"bar": BarChart, "hbar": HBarChart, "line": LineChart, "counter": CounterChart, "bar_race": BarRace}


def make_chart(spec: dict, W: int, H: int, dur: float, right_reserve: float = 0.0) -> ChartBase:
    return KINDS[spec["kind"]](spec, W, H, dur, right_reserve)
