"""Scene renderers: one class per scene type, each returns an RGB frame for local time t."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from .. import config as C
from ..charts.draw import make_chart, unit_affixes
from . import easing as E
from .compose import place, zoom_frame
from .layers import background_image, mascot_image, navy_background, prop_image
from .motion import Xform, background_view, layer_motion
from .text import fit_font, fmt_number, font, render_lines, render_text, text_size, wrap

OVERSCAN = 1.15


class SceneRenderer:
    def __init__(self, proj, sc: dict, W: int, H: int, dur: float):
        self.proj, self.sc, self.W, self.H, self.dur = proj, sc, W, H, dur
        self.s = H / 1080 if W >= H else W / 1080
        self.vertical = H > W
        self.motion = sc.get("motion", "none") or "none"
        self.assets = sc.get("assets") or {}
        self.placeholders: list[str] = []
        self.mascot = None
        self.mascot_side = "right"
        self.setup()

    # -- helpers ---------------------------------------------------------
    def _bg(self, rel: str | None):
        img, ph = background_image(self.proj, rel, self.W, self.H, label=Path(rel).stem if rel else "",
                                   description=self.sc.get("visual", ""), overscan=OVERSCAN)
        if ph:
            self.placeholders.append(rel)
        return img

    def _view(self, src: Image.Image, motion: str, t: float) -> Image.Image:
        zoom, px, py = background_view(motion, t, self.dur)
        sw, sh = src.size
        cw, ch = sw / zoom, sh / zoom
        # at zoom=1 we see the whole overscanned source
        cx = sw / 2 + px * (sw - cw) / 2
        cy = sh / 2 + py * (sh - ch) / 2
        box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
        return src.resize((self.W, self.H), Image.BILINEAR, box=box)

    def _load_mascot(self, height_frac: float):
        rel = self.assets.get("mascot")
        if not rel:
            return
        img, ph = mascot_image(self.proj, rel)
        if ph:
            self.placeholders.append(rel)
        h = int(self.H * height_frac)
        w = int(img.width * h / img.height)
        if w > self.W * 0.45:
            w = int(self.W * 0.45)
            h = int(img.height * w / img.width)
        self.mascot = img.resize((w, h), Image.LANCZOS)
        if self.mascot_side == "left":
            self.mascot = self.mascot.transpose(Image.FLIP_LEFT_RIGHT)

    def _draw_mascot(self, frame: Image.Image, t: float, motion: str, delay: float = 0.0):
        if self.mascot is None:
            return
        m = self.mascot
        margin = self.W * 0.04
        if self.vertical:
            x = self.W * (0.72 if self.mascot_side == "right" else 0.28)
        else:
            x = (self.W - margin - m.width / 2) if self.mascot_side == "right" else (margin + m.width / 2)
        y = self.H * 1.02  # feet slightly below frame edge
        xf = layer_motion(motion, t, self.W, self.H, delay=delay, idle_float=True)
        place(frame, m, x, y, xf, anchor="bottom")

    def _headline(self, text: str, max_w: float, size: int = 76, color="white") -> Image.Image:
        f = font("title", int(size * self.s))
        lines = wrap(text, f, int(max_w))
        if len(lines) > 3:
            f = font("title", int(size * self.s * 0.8))
            lines = wrap(text, f, int(max_w))
        return render_lines(lines, f, C.rgb(color), stroke=int(5 * self.s), stroke_fill=(0, 0, 0),
                            shadow=int(6 * self.s))

    def _panel(self, content: Image.Image, pad: int | None = None) -> Image.Image:
        pad = pad or int(36 * self.s)
        w, h = content.width + pad * 2, content.height + pad * 2
        p = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(p)
        d.rounded_rectangle([0, 0, w - 1, h - 1], radius=int(28 * self.s), fill=C.rgb("navy") + (235,),
                            outline=C.rgb("gold") + (255,), width=max(3, int(6 * self.s)))
        p.alpha_composite(content, (pad, pad))
        return p

    # -- interface ---------------------------------------------------------
    def setup(self):
        pass

    def frame(self, t: float) -> Image.Image:  # pragma: no cover
        raise NotImplementedError


class MascotScene(SceneRenderer):
    def setup(self):
        if self.motion == "slide_in_left":
            self.mascot_side = "left"
        self.bg = self._bg(self.assets.get("background"))
        self._load_mascot(0.80 if not self.vertical else 0.42)
        self.prop, ph = prop_image(self.proj, self.assets.get("prop"))
        if ph:
            self.placeholders.append(self.assets.get("prop"))
        if self.prop is not None:
            ph_ = int(self.H * 0.42)
            self.prop = self.prop.resize((int(self.prop.width * ph_ / self.prop.height), ph_), Image.LANCZOS)
        text = self.sc.get("text")
        self.text_img = None
        if text:
            maxw = self.W * (0.48 if not self.vertical else 0.8)
            self.text_img = self._panel(self._headline(text, maxw))

    def frame(self, t):
        bgm = self.motion if self.motion.startswith(("kenburns", "pan")) else "none"
        frame = self._view(self.bg, bgm, t)
        other_x = self.W * (0.30 if self.mascot_side == "right" else 0.70)
        if self.vertical:
            other_x = self.W / 2
        if self.prop is not None:
            place(frame, self.prop, other_x, self.H * (0.55 if not self.vertical else 0.40),
                  layer_motion("pop", t, self.W, self.H, delay=0.35, idle_float=True))
        if self.text_img is not None:
            ty = self.H * (0.24 if self.prop is not None else 0.42) if not self.vertical else self.H * 0.2
            place(frame, self.text_img, other_x, ty, layer_motion("pop", t, self.W, self.H, delay=0.25))
        mm = self.motion if not self.motion.startswith(("kenburns", "pan")) else "slide_in_right"
        if mm == "none":
            mm = "slide_in_left" if self.mascot_side == "left" else "slide_in_right"
        self._draw_mascot(frame, t, mm)
        return frame


class ImageScene(SceneRenderer):
    def setup(self):
        self.bg = self._bg(self.assets.get("background") or self.assets.get("image"))
        self.prop, ph = prop_image(self.proj, self.assets.get("prop"))
        if ph:
            self.placeholders.append(self.assets.get("prop"))
        if self.prop is not None:
            ph_ = int(self.H * 0.5)
            self.prop = self.prop.resize((int(self.prop.width * ph_ / self.prop.height), ph_), Image.LANCZOS)
        self._load_mascot(0.55 if not self.vertical else 0.32)
        text = self.sc.get("text")
        self.text_img = self._panel(self._headline(text, self.W * 0.8, 70)) if text else None

    def frame(self, t):
        bgm = self.motion if self.motion.startswith(("kenburns", "pan")) else "kenburns_in"
        frame = self._view(self.bg, bgm, t)
        if self.motion == "shake":
            frame = zoom_frame(frame, 1.03)
            xf = layer_motion("shake", t, self.W, self.H)
            frame = frame.rotate(xf.angle, resample=Image.BILINEAR, translate=(xf.dx, 0))
        if self.prop is not None:
            pm = self.motion if self.motion in ("pop", "bounce", "slide_in_left", "slide_in_right", "slide_in_up") else "pop"
            place(frame, self.prop, self.W / 2, self.H * 0.5, layer_motion(pm, t, self.W, self.H, delay=0.3, idle_float=True))
        if self.text_img is not None:
            place(frame, self.text_img, self.W / 2, self.H * (0.16 if not self.vertical else 0.18),
                  layer_motion("slide_in_up" if self.prop is None else "pop", t, self.W, self.H, delay=0.4))
        self._draw_mascot(frame, t, "slide_in_right", delay=0.5)
        return frame


class ChartScene(SceneRenderer):
    def setup(self):
        self._load_mascot(0.42 if not self.vertical else 0.25)
        reserve = 0.16 if (self.mascot is not None and not self.vertical) else 0.0
        self.chart = make_chart(self.sc["chart"], self.W, self.H, self.dur, right_reserve=reserve)

    def frame(self, t):
        frame = self.chart.frame(t)
        # slow camera drift so long chart scenes keep moving
        frame = zoom_frame(frame, 1.0 + 0.025 * E.ease_in_out_sine(t / max(self.dur, 0.1)), 0.5, 0.4)
        self._draw_mascot(frame, t, "slide_in_right", delay=0.6)
        return frame


class BigNumberScene(SceneRenderer):
    def setup(self):
        n = self.sc["number"]
        self.value = float(n["value"])
        self.dec = int(n.get("decimals", 0 if self.value.is_integer() else 1))
        pre, suf = unit_affixes(str(n.get("unit", "")))
        self.prefix = n.get("prefix", pre)
        self.suffix = n.get("suffix", suf)
        self.colour = C.rgb(n.get("color", "gold"))
        self.count_s = min(1.6, max(0.8, self.dur * 0.4))
        final = fmt_number(self.value, self.dec, self.prefix, self.suffix)
        self.big = fit_font(final, "title", int(self.W * 0.86), int(260 * self.s))
        self.final_w = text_size(final, self.big, int(7 * self.s))[0]
        lab = n.get("label") or self.sc.get("text") or ""
        self.label_img = None
        if lab:
            f = font("title_bold", int(56 * self.s))
            self.label_img = render_lines(wrap(lab, f, int(self.W * 0.8)), f, C.rgb("white"),
                                          stroke=int(3 * self.s), stroke_fill=(0, 0, 0))
        self.bg = navy_background(self.W, self.H)
        self._load_mascot(0.45 if not self.vertical else 0.26)
        self.mascot_side = "right"
        src = n.get("source")
        self.source_img = render_text(f"Source: {src}", font("label", int(26 * self.s)), (200, 210, 225)) if src else None

    def frame(self, t):
        frame = self.bg.copy()
        s = self.s
        p = E.ease_out_cubic((t - 0.15) / self.count_s)
        txt = fmt_number(self.value * p, self.dec, self.prefix, self.suffix)
        ti = render_text(txt, self.big, self.colour, stroke=int(7 * s), stroke_fill=(0, 0, 0), shadow=int(9 * s))
        cy = self.H * (0.40 if not self.vertical else 0.40)
        m = self.motion if self.motion in ("pop", "bounce", "slide_in_left", "slide_in_right", "slide_in_up", "shake") else "pop"
        xf = layer_motion(m, t, self.W, self.H)
        done = (t - 0.15) - self.count_s
        if 0 < done < 0.3:  # punch when the count lands
            xf.scale *= 1 + 0.07 * (1 - abs(done / 0.15 - 1))
        # keep the left edge fixed while digits change (no jitter)
        x = (self.W - self.final_w) / 2 + ti.width / 2
        place(frame, ti, x, cy, xf)
        if self.label_img is not None:
            place(frame, self.label_img, self.W / 2, cy + ti.height / 2 + 40 * s + self.label_img.height / 2,
                  layer_motion("slide_in_up", t, self.W, self.H, delay=0.45))
        if self.source_img is not None:
            frame.paste(self.source_img, (int(0.042 * self.W), int(self.H * (0.776 if not self.vertical else 0.665))), self.source_img)
        frame = zoom_frame(frame, 1.0 + 0.03 * E.ease_in_out_sine(t / max(self.dur, 0.1)))
        self._draw_mascot(frame, t, "slide_in_right", delay=0.7)
        return frame


class CompareScene(SceneRenderer):
    def setup(self):
        c = self.sc["compare"]
        self.sides = []
        vals = [abs(float(c[k]["value"])) for k in ("left", "right")]
        vmax = max(vals) or 1.0
        for k, default in (("left", "green"), ("right", "red")):
            d = c[k]
            v = float(d["value"])
            pre, suf = unit_affixes(str(d.get("unit", c.get("unit", ""))))
            self.sides.append({
                "label": str(d["label"]), "value": v,
                "dec": int(d.get("decimals", 0 if v.is_integer() else 1)),
                "prefix": d.get("prefix", pre), "suffix": d.get("suffix", suf),
                "colour": C.rgb(d.get("color", default)), "frac": abs(v) / vmax,
                "note": d.get("note", ""),
            })
        self.bg = navy_background(self.W, self.H)
        title = c.get("title") or self.sc.get("text")
        self.title_img = self._headline(title, self.W * 0.85, 64) if title else None
        pw = int(self.W * (0.40 if not self.vertical else 0.84))
        ph = int(self.H * (0.52 if not self.vertical else 0.25))
        self.panel_size = (pw, ph)
        self.vs = render_text("VS", font("title", int(70 * self.s)), C.rgb("navy"))
        src = c.get("source")
        self.source_img = render_text(f"Source: {src}", font("label", int(26 * self.s)), (200, 210, 225)) if src else None
        self.lab_font = fit_font(max((sd["label"] for sd in self.sides), key=len), "title", int(pw * 0.86), int(60 * self.s))
        final_strs = [fmt_number(sd["value"], sd["dec"], sd["prefix"], sd["suffix"]) for sd in self.sides]
        self.val_font = fit_font(max(final_strs, key=len), "title", int(pw * 0.86), int(130 * self.s))

    def _panel_img(self, sd: dict, p_count: float) -> Image.Image:
        pw, ph = self.panel_size
        s = self.s
        img = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=int(30 * s), fill=C.rgb("navy_light") + (255,),
                            outline=sd["colour"] + (255,), width=max(4, int(8 * s)))
        lt = render_text(sd["label"], self.lab_font, C.rgb("white"))
        img.alpha_composite(lt, ((pw - lt.width) // 2, int(ph * 0.08)))
        vt = render_text(fmt_number(sd["value"] * p_count, sd["dec"], sd["prefix"], sd["suffix"]), self.val_font,
                         sd["colour"], stroke=int(5 * s), stroke_fill=(0, 0, 0))
        img.alpha_composite(vt, ((pw - vt.width) // 2, int(ph * 0.30)))
        # proportional bar
        bx0, bx1 = int(pw * 0.1), int(pw * 0.9)
        by0, by1 = int(ph * 0.74), int(ph * 0.86)
        d.rounded_rectangle([bx0, by0, bx1, by1], radius=int(10 * s), fill=C.rgb("navy") + (255,))
        bw = int((bx1 - bx0) * sd["frac"] * p_count)
        if bw > 4:
            d.rounded_rectangle([bx0, by0, bx0 + bw, by1], radius=int(10 * s), fill=sd["colour"] + (255,),
                                outline=(0, 0, 0, 255), width=max(2, int(3 * s)))
        return img

    def frame(self, t):
        frame = self.bg.copy()
        s = self.s
        p_count = E.ease_out_cubic((t - 0.55) / min(1.4, max(0.8, self.dur * 0.4)))
        pw, ph = self.panel_size
        if self.title_img is not None:
            place(frame, self.title_img, self.W / 2, self.H * (0.15 if not self.vertical else 0.14),
                  layer_motion("pop", t, self.W, self.H))
        if self.vertical:
            pos = [(self.W / 2, self.H * 0.36), (self.W / 2, self.H * 0.64)]
            mot = ["slide_in_left", "slide_in_right"]
        else:
            pos = [(self.W * 0.27, self.H * 0.52), (self.W * 0.73, self.H * 0.52)]
            mot = ["slide_in_left", "slide_in_right"]
        for k, sd in enumerate(self.sides):
            place(frame, self._panel_img(sd, p_count), pos[k][0], pos[k][1],
                  layer_motion(mot[k], t, self.W, self.H, delay=0.1 + 0.12 * k))
        # VS badge
        r = int(68 * s)
        badge = Image.new("RGBA", (2 * r + 8, 2 * r + 8), (0, 0, 0, 0))
        bd = ImageDraw.Draw(badge)
        bd.ellipse([4, 4, 2 * r + 4, 2 * r + 4], fill=C.rgb("gold") + (255,), outline=(0, 0, 0, 255), width=max(3, int(6 * s)))
        badge.alpha_composite(self.vs, ((badge.width - self.vs.width) // 2, (badge.height - self.vs.height) // 2))
        cy = self.H * (0.52 if not self.vertical else 0.50)
        place(frame, badge, self.W / 2, cy, layer_motion("pop", t, self.W, self.H, delay=0.45))
        if self.source_img is not None:
            frame.paste(self.source_img, (int(0.042 * self.W), int(self.H * (0.80 if not self.vertical else 0.80))), self.source_img)
        return zoom_frame(frame, 1.0 + 0.025 * E.ease_in_out_sine(t / max(self.dur, 0.1)))


class TitleScene(SceneRenderer):
    def setup(self):
        self.bg = self._bg(self.assets.get("background")) if self.assets.get("background") else navy_background(
            int(self.W * OVERSCAN), int(self.H * OVERSCAN))
        self.text_img = self._headline(self.sc["text"], self.W * 0.82, 110)
        sub = self.sc.get("subtitle")
        self.sub_img = None
        if sub:
            f = font("title_bold", int(50 * self.s))
            self.sub_img = render_lines(wrap(sub, f, int(self.W * 0.8)), f, C.rgb("gold"), stroke=int(3 * self.s))
        self._load_mascot(0.5 if not self.vertical else 0.3)

    def frame(self, t):
        frame = self._view(self.bg, "kenburns_in", t)
        s = self.s
        m = self.motion if self.motion in ("pop", "bounce", "slide_in_left", "slide_in_right", "slide_in_up", "shake") else "pop"
        cy = self.H * 0.42
        place(frame, self.text_img, self.W / 2, cy, layer_motion(m, t, self.W, self.H))
        # gold bar grows from the centre
        uw = int(self.text_img.width * 0.5 * E.ease_out_cubic((t - 0.3) / 0.5))
        if uw > 2:
            d = ImageDraw.Draw(frame)
            y = int(cy + self.text_img.height / 2 + 26 * s)
            d.rectangle([self.W // 2 - uw // 2, y, self.W // 2 + uw // 2, y + int(10 * s)], fill=C.rgb("gold"),
                        outline=(0, 0, 0), width=max(1, int(2 * s)))
        if self.sub_img is not None:
            place(frame, self.sub_img, self.W / 2, cy + self.text_img.height / 2 + 90 * s + self.sub_img.height / 2,
                  layer_motion("slide_in_up", t, self.W, self.H, delay=0.5))
        self._draw_mascot(frame, t, "slide_in_right", delay=0.6)
        return frame


RENDERERS = {
    "mascot": MascotScene, "image": ImageScene, "chart": ChartScene,
    "bignumber": BigNumberScene, "compare": CompareScene, "title": TitleScene,
}


def make_renderer(proj, sc: dict, W: int, H: int, dur: float) -> SceneRenderer:
    return RENDERERS[sc["type"]](proj, sc, W, H, dur)
