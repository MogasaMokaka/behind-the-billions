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
        self.mascot_box: tuple[int, int, int, int] | None = None
        self.visual_bbox: tuple[int, int, int, int] = (0, 0, W, H)
        self.text_boxes: list[tuple[int, int, int, int]] = []
        if self.vertical:
            lay = C.brand().get("layout", {}).get("short", {})
            vband = lay.get("visual_band", [0.10, 0.62])
            vx1 = int(round(W * 0.05))
            vx2 = int(round(W * 0.95))
            vy1 = int(round(H * float(vband[0])))
            vy2 = int(round(H * float(vband[1])))
            self.visual_bbox = (vx1, vy1, vx2, vy2)
            self._v_bg = navy_background(W, H)
            self._stage_w = vx2 - vx1
            self._stage_h = vy2 - vy1
        self.setup()

    def _paste_vertical_stage(self, stage: Image.Image) -> Image.Image:
        """Composite a vertical visual stage strictly inside visual_bbox (18-62% H, 4-85% W)."""
        vx1, vy1, vx2, vy2 = self.visual_bbox
        sw, sh = vx2 - vx1, vy2 - vy1
        if stage.size != (sw, sh):
            stage = stage.resize((sw, sh), Image.BILINEAR)
        frame = self._v_bg.copy()
        rad = max(12, int(24 * self.s))
        mask = Image.new("L", (sw, sh), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, sw - 1, sh - 1], radius=rad, fill=255)
        frame.paste(stage.convert("RGB"), (vx1, vy1), mask)
        d = ImageDraw.Draw(frame)
        d.rounded_rectangle([vx1, vy1, vx2 - 1, vy2 - 1], radius=rad,
                            outline=C.rgb("gold"), width=max(2, int(4 * self.s)))
        return frame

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
            self.mascot_box = None
            return
        m = self.mascot
        fw, fh = frame.size
        margin = fw * 0.04
        x = (fw - margin - m.width / 2) if self.mascot_side == "right" else (margin + m.width / 2)
        y = fh * 1.02  # feet slightly below stage edge
        eff_motion = "none" if self.sc.get("instant_final") else motion
        eff_delay = 0.0 if self.sc.get("instant_final") else delay
        xf = layer_motion(eff_motion, t, fw, fh, delay=eff_delay, idle_float=True)
        place(frame, m, x, y, xf, anchor="bottom")
        # Record approximate bounding box for caption collision avoidance (Step 4.1)
        vx1, vy1 = (self.visual_bbox[0], self.visual_bbox[1]) if self.vertical else (0, 0)
        mx = vx1 + x + xf.dx
        my_bot = vy1 + y + xf.dy
        mw, mh = m.width * xf.scale, m.height * xf.scale
        self.mascot_box = (int(mx - mw / 2), int(my_bot - mh), int(mx + mw / 2), int(my_bot))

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
        sw, sh = (self._stage_w, self._stage_h) if self.vertical else (self.W, self.H)
        self.sw, self.sh = sw, sh
        self.bg, ph = background_image(self.proj, self.assets.get("background"), sw, sh,
                                       label=Path(self.assets.get("background")).stem if self.assets.get("background") else "",
                                       description=self.sc.get("visual", ""), overscan=OVERSCAN)
        if ph:
            self.placeholders.append(self.assets.get("background"))
        self._load_mascot(0.80 if not self.vertical else 0.38)
        self.prop, ph = prop_image(self.proj, self.assets.get("prop"))
        if ph:
            self.placeholders.append(self.assets.get("prop"))
        if self.prop is not None:
            ph_ = int(sh * 0.42)
            self.prop = self.prop.resize((int(self.prop.width * ph_ / self.prop.height), ph_), Image.LANCZOS)
        text = self.sc.get("text")
        self.text_img = None
        if text:
            maxw = sw * (0.48 if not self.vertical else 0.86)
            self.text_img = self._panel(self._headline(text, maxw, 70 if not self.vertical else 56))
            if self.text_img.width > int(sw * 0.94):
                sc_r = (sw * 0.94) / self.text_img.width
                self.text_img = self.text_img.resize((int(self.text_img.width * sc_r), int(self.text_img.height * sc_r)), Image.LANCZOS)

    def frame(self, t):
        self.text_boxes = []
        bgm = self.motion if self.motion.startswith(("kenburns", "pan")) else "none"
        zoom, px, py = background_view(bgm, t, self.dur)
        bsw, bsh = self.bg.size
        z = max(1.0, float(zoom))
        cw, ch = bsw / z, bsh / z
        cx, cy = bsw / 2 + px * (bsw - cw) / 2, bsh / 2 + py * (bsh - ch) / 2
        x0 = max(0.0, min(float(bsw) - 1.0, cx - cw / 2))
        y0 = max(0.0, min(float(bsh) - 1.0, cy - ch / 2))
        x1 = max(x0 + 1.0, min(float(bsw), cx + cw / 2))
        y1 = max(y0 + 1.0, min(float(bsh), cy + ch / 2))
        stage = self.bg.resize((self.sw, self.sh), Image.BILINEAR, box=(x0, y0, x1, y1))
        other_x = self.sw / 2 if self.vertical else self.sw * (0.30 if self.mascot_side == "right" else 0.70)
        if self.prop is not None:
            place(stage, self.prop, other_x, self.sh * (0.50 if self.vertical else 0.55),
                  layer_motion("pop", t, self.sw, self.sh, delay=0.15, idle_float=True))
        if self.text_img is not None:
            ty = self.sh * (0.16 if self.vertical else (0.24 if self.prop is not None else 0.36))
            place(stage, self.text_img, other_x, ty, layer_motion("pop", t, self.sw, self.sh, delay=0.10))
            vx1, vy1 = (self.visual_bbox[0], self.visual_bbox[1]) if self.vertical else (0, 0)
            tx1 = int(vx1 + other_x - self.text_img.width / 2)
            ty1 = int(vy1 + ty - self.text_img.height / 2)
            self.text_boxes.append((tx1, ty1, tx1 + self.text_img.width, ty1 + self.text_img.height))
        mm = self.motion if not self.motion.startswith(("kenburns", "pan")) else "slide_in_right"
        if mm == "none":
            mm = "slide_in_left" if self.mascot_side == "left" else "slide_in_right"
        self._draw_mascot(stage, t, mm)
        return self._paste_vertical_stage(stage) if self.vertical else stage


class ImageScene(SceneRenderer):
    def setup(self):
        sw, sh = (self._stage_w, self._stage_h) if self.vertical else (self.W, self.H)
        self.sw, self.sh = sw, sh
        rel = self.assets.get("background") or self.assets.get("image")
        self.bg, ph = background_image(self.proj, rel, sw, sh, label=Path(rel).stem if rel else "",
                                       description=self.sc.get("visual", ""), overscan=OVERSCAN)
        if ph:
            self.placeholders.append(rel)
        self.prop, ph = prop_image(self.proj, self.assets.get("prop"))
        if ph:
            self.placeholders.append(self.assets.get("prop"))
        if self.prop is not None:
            ph_ = int(sh * 0.5)
            self.prop = self.prop.resize((int(self.prop.width * ph_ / self.prop.height), ph_), Image.LANCZOS)
        self._load_mascot(0.55 if not self.vertical else 0.36)
        text = self.sc.get("text")
        self.text_img = self._panel(self._headline(text, sw * 0.84, 70 if not self.vertical else 54)) if text else None
        if self.text_img is not None and self.text_img.width > int(sw * 0.94):
            sc_r = (sw * 0.94) / self.text_img.width
            self.text_img = self.text_img.resize((int(self.text_img.width * sc_r), int(self.text_img.height * sc_r)), Image.LANCZOS)

    def frame(self, t):
        bgm = self.motion if self.motion.startswith(("kenburns", "pan")) else "kenburns_in"
        zoom, px, py = background_view(bgm, t, self.dur)
        bsw, bsh = self.bg.size
        z = max(1.0, float(zoom))
        cw, ch = bsw / z, bsh / z
        cx, cy = bsw / 2 + px * (bsw - cw) / 2, bsh / 2 + py * (bsh - ch) / 2
        x0 = max(0.0, min(float(bsw) - 1.0, cx - cw / 2))
        y0 = max(0.0, min(float(bsh) - 1.0, cy - ch / 2))
        x1 = max(x0 + 1.0, min(float(bsw), cx + cw / 2))
        y1 = max(y0 + 1.0, min(float(bsh), cy + ch / 2))
        stage = self.bg.resize((self.sw, self.sh), Image.BILINEAR, box=(x0, y0, x1, y1))
        if self.motion == "shake":
            stage = zoom_frame(stage, 1.03)
            xf = layer_motion("shake", t, self.sw, self.sh)
            stage = stage.rotate(xf.angle, resample=Image.BILINEAR, translate=(xf.dx, 0))
        if self.prop is not None:
            pm = self.motion if self.motion in ("pop", "bounce", "slide_in_left", "slide_in_right", "slide_in_up") else "pop"
            place(stage, self.prop, self.sw / 2, self.sh * 0.5, layer_motion(pm, t, self.sw, self.sh, delay=0.3, idle_float=True))
        if self.text_img is not None:
            place(stage, self.text_img, self.sw / 2, self.sh * 0.18,
                  layer_motion("slide_in_up" if self.prop is None else "pop", t, self.sw, self.sh, delay=0.4))
        self._draw_mascot(stage, t, "slide_in_right", delay=0.5)
        return self._paste_vertical_stage(stage) if self.vertical else stage


class ChartScene(SceneRenderer):
    def setup(self):
        sw, sh = (self._stage_w, self._stage_h) if self.vertical else (self.W, self.H)
        self.sw, self.sh = sw, sh
        self._load_mascot(0.42 if not self.vertical else 0.20)
        reserve = 0.16 if (self.mascot is not None and not self.vertical) else 0.0
        self.chart = make_chart(self.sc["chart"], sw, sh, self.dur, right_reserve=reserve)

    def frame(self, t):
        stage = self.chart.frame(t)
        # slow camera drift so long chart scenes keep moving
        stage = zoom_frame(stage, 1.0 + 0.025 * E.ease_in_out_sine(t / max(self.dur, 0.1)), 0.5, 0.4)
        self._draw_mascot(stage, t, "slide_in_right", delay=0.6)
        return self._paste_vertical_stage(stage) if self.vertical else stage


class BigNumberScene(SceneRenderer):
    def setup(self):
        from .. import onscreen as ON
        sw, sh = (self._stage_w, self._stage_h) if self.vertical else (self.W, self.H)
        self.sw, self.sh = sw, sh
        n = self.sc["number"]
        self.display_text = str(n.get("display") or "").strip()
        self.value = float(n.get("value", 0) or 0)
        pre, suf = unit_affixes(str(n.get("unit", "")))
        self.prefix, self.suffix = ON.sanitize_unit_affixes(n.get("prefix", pre), n.get("suffix", suf))
        keep_cents = (self.prefix == "$" and self.suffix == "" and 0 < abs(self.value) < 10.0 and abs(self.value - round(self.value)) > 1e-6)
        default_dec = 2 if keep_cents else (0 if float(self.value).is_integer() else 1)
        self.dec = int(n.get("decimals", default_dec))
        if keep_cents:
            self.dec = 2
        self.colour = C.rgb(n.get("color", "gold"))
        self.count_s = 0.55 if self.vertical else min(1.15, max(0.6, self.dur * 0.35))
        final = self.display_text or fmt_number(self.value, self.dec, self.prefix, self.suffix)
        # In vertical Shorts, big number >= 160 px tall at 1080p
        max_big = int(240 * self.s if self.vertical else 250 * self.s)
        min_big = int(160 * self.s) if self.vertical else 48
        self.big = fit_font(final, "title", int(sw * 0.88), max_big, min_big)
        self.final_w = text_size(final, self.big, int(7 * self.s))[0]
        raw_lab = n.get("label") or self.sc.get("text") or ""
        lab, _ = ON.clean_onscreen_text(raw_lab, max_words=8)
        self.label_img = None
        if lab:
            f = font("title_bold", int(46 * self.s if self.vertical else 54 * self.s))
            self.label_img = render_lines(wrap(lab, f, int(sw * 0.84)), f, C.rgb("white"),
                                          stroke=int(3 * self.s), stroke_fill=(0, 0, 0))
        self.bg = navy_background(sw, sh)
        self._load_mascot(0.45 if not self.vertical else 0.22)
        self.mascot_side = "right"
        src = n.get("source")
        self.source_img = render_text(f"Source: {src}", font("label", int(24 * self.s)), (200, 210, 225)) if src else None

    def frame(self, t):
        stage = self.bg.copy()
        s = self.s
        p = 1.0 if self.sc.get("instant_final") else E.ease_out_cubic(max(0.18 if self.vertical else 0.0, (t - (0.0 if self.vertical else 0.05)) / self.count_s))
        txt = self.display_text if self.display_text else fmt_number(self.value * p, self.dec, self.prefix, self.suffix)
        ti = render_text(txt, self.big, self.colour, stroke=int(7 * s), stroke_fill=(0, 0, 0), shadow=int(9 * s))
        cy = self.sh * 0.38
        m = self.motion if self.motion in ("pop", "bounce", "slide_in_left", "slide_in_right", "slide_in_up", "shake") else "pop"
        xf = layer_motion(m, t, self.sw, self.sh)
        done = (t - 0.15) - self.count_s
        if 0 < done < 0.3:  # punch when the count lands
            xf.scale *= 1 + 0.07 * (1 - abs(done / 0.15 - 1))
        x = (self.sw - self.final_w) / 2 + ti.width / 2
        place(stage, ti, x, cy, xf)
        if self.label_img is not None:
            place(stage, self.label_img, self.sw / 2, cy + ti.height / 2 + 32 * s + self.label_img.height / 2,
                  layer_motion("slide_in_up", t, self.sw, self.sh, delay=0.45))
        if self.source_img is not None:
            sy = int(self.sh * (0.776 if not self.vertical else 0.90))
            stage.paste(self.source_img, (int(0.042 * self.sw), sy), self.source_img)
        stage = zoom_frame(stage, 1.0 + 0.03 * E.ease_in_out_sine(t / max(self.dur, 0.1)))
        self._draw_mascot(stage, t, "slide_in_right", delay=0.7)
        return self._paste_vertical_stage(stage) if self.vertical else stage


class CompareScene(SceneRenderer):
    def setup(self):
        sw, sh = (self._stage_w, self._stage_h) if self.vertical else (self.W, self.H)
        self.sw, self.sh = sw, sh
        c = self.sc["compare"]
        self.sides = []
        vals = [abs(float(c[k]["value"])) for k in ("left", "right")]
        vmax = max(vals) or 1.0
        for k, default in (("left", "gold"), ("right", "white")):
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
        self.bg = navy_background(sw, sh)
        title = c.get("title") or self.sc.get("text")
        self.title_img = self._headline(title, sw * 0.88, 52 if self.vertical else 64) if title else None
        pw = int(sw * (0.40 if not self.vertical else 0.92))
        ph = int(sh * (0.52 if not self.vertical else 0.36))
        self.panel_size = (pw, ph)
        self.vs = render_text("VS", font("title", int(52 * self.s if self.vertical else 70 * self.s)), C.rgb("navy"))
        src = c.get("source")
        self.source_img = render_text(f"Source: {src}", font("label", int(24 * self.s)), (200, 210, 225)) if src else None
        self.lab_font = fit_font(max((sd["label"] for sd in self.sides), key=len), "title", int(pw * 0.86), int(48 * self.s if self.vertical else 60 * self.s))
        final_strs = [fmt_number(sd["value"], sd["dec"], sd["prefix"], sd["suffix"]) for sd in self.sides]
        self.val_font = fit_font(max(final_strs, key=len), "title", int(pw * 0.86), int(96 * self.s if self.vertical else 130 * self.s))

    def _panel_img(self, sd: dict, p_count: float) -> Image.Image:
        pw, ph = self.panel_size
        s = self.s
        img = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=int(24 * s), fill=C.rgb("navy_light") + (255,),
                            outline=sd["colour"] + (255,), width=max(4, int(7 * s)))
        lt = render_text(sd["label"], self.lab_font, C.rgb("white"))
        img.alpha_composite(lt, ((pw - lt.width) // 2, int(ph * 0.08)))
        vt = render_text(fmt_number(sd["value"] * p_count, sd["dec"], sd["prefix"], sd["suffix"]), self.val_font,
                         sd["colour"], stroke=int(5 * s), stroke_fill=(0, 0, 0))
        img.alpha_composite(vt, ((pw - vt.width) // 2, int(ph * 0.30)))
        bx0, bx1 = int(pw * 0.1), int(pw * 0.9)
        by0, by1 = int(ph * 0.74), int(ph * 0.86)
        d.rounded_rectangle([bx0, by0, bx1, by1], radius=int(10 * s), fill=C.rgb("navy") + (255,))
        bw = int((bx1 - bx0) * sd["frac"] * p_count)
        if bw > 4:
            d.rounded_rectangle([bx0, by0, bx0 + bw, by1], radius=int(10 * s), fill=sd["colour"] + (255,),
                                outline=(0, 0, 0, 255), width=max(2, int(3 * s)))
        return img

    def frame(self, t):
        stage = self.bg.copy()
        s = self.s
        p_count = 1.0 if self.sc.get("instant_final") else E.ease_out_cubic((t - 0.15) / min(1.1, max(0.55, self.dur * 0.35)))
        if self.title_img is not None:
            place(stage, self.title_img, self.sw / 2, self.sh * (0.15 if not self.vertical else 0.10),
                  layer_motion("pop", t, self.sw, self.sh))
        if self.vertical:
            pos = [(self.sw / 2, self.sh * 0.36), (self.sw / 2, self.sh * 0.74)]
            mot = ["slide_in_left", "slide_in_right"]
        else:
            pos = [(self.sw * 0.27, self.sh * 0.52), (self.sw * 0.73, self.sh * 0.52)]
            mot = ["slide_in_left", "slide_in_right"]
        for k, sd in enumerate(self.sides):
            panel_mot = "none" if self.sc.get("instant_final") else mot[k]
            panel_del = 0.0 if self.sc.get("instant_final") else (0.05 + 0.08 * k)
            place(stage, self._panel_img(sd, p_count), pos[k][0], pos[k][1],
                  layer_motion(panel_mot, t, self.sw, self.sh, delay=panel_del))
        r = int((48 if self.vertical else 68) * s)
        badge = Image.new("RGBA", (2 * r + 8, 2 * r + 8), (0, 0, 0, 0))
        bd = ImageDraw.Draw(badge)
        bd.ellipse([4, 4, 2 * r + 4, 2 * r + 4], fill=C.rgb("gold") + (255,), outline=(0, 0, 0, 255), width=max(3, int(6 * s)))
        badge.alpha_composite(self.vs, ((badge.width - self.vs.width) // 2, (badge.height - self.vs.height) // 2))
        cy = self.sh * (0.52 if not self.vertical else 0.55)
        vs_mot = "none" if self.sc.get("instant_final") else "pop"
        place(stage, badge, self.sw / 2, cy, layer_motion(vs_mot, t, self.sw, self.sh, delay=0.0 if self.sc.get("instant_final") else 0.15))
        if self.source_img is not None:
            sy = int(self.sh * (0.80 if not self.vertical else 0.93))
            stage.paste(self.source_img, (int(0.042 * self.sw), sy), self.source_img)
        stage = zoom_frame(stage, 1.0 + 0.025 * E.ease_in_out_sine(t / max(self.dur, 0.1)))
        return self._paste_vertical_stage(stage) if self.vertical else stage


class TitleScene(SceneRenderer):
    def setup(self):
        sw, sh = (self._stage_w, self._stage_h) if self.vertical else (self.W, self.H)
        self.sw, self.sh = sw, sh
        rel = self.assets.get("background")
        if rel:
            from PIL import ImageFilter
            bg_raw, ph = background_image(self.proj, rel, sw, sh, label=Path(rel).stem,
                                          description=self.sc.get("visual", ""), overscan=OVERSCAN)
            if ph:
                self.placeholders.append(rel)
            # Step 10: dim + gently blur background behind section titles so text stays crisp
            blurred = bg_raw.filter(ImageFilter.GaussianBlur(radius=6)).convert("RGBA")
            tint = Image.new("RGBA", blurred.size, C.rgb("navy") + (145,))
            self.bg = Image.alpha_composite(blurred, tint).convert("RGB")
        else:
            self.bg = navy_background(int(sw * OVERSCAN), int(sh * OVERSCAN))
        self.text_img = self._headline(self.sc["text"], sw * 0.84, 84 if self.vertical else 110)
        sub = self.sc.get("subtitle")
        self.sub_img = None
        if sub:
            f = font("title_bold", int(42 * self.s if self.vertical else 50 * self.s))
            self.sub_img = render_lines(wrap(sub, f, int(sw * 0.82)), f, C.rgb("gold"), stroke=int(3 * self.s))
        self._load_mascot(0.5 if not self.vertical else 0.24)

    def frame(self, t):
        zoom, px, py = background_view("kenburns_in", t, self.dur)
        bsw, bsh = self.bg.size
        cw, ch = bsw / zoom, bsh / zoom
        cx, cy_bg = bsw / 2 + px * (bsw - cw) / 2, bsh / 2 + py * (bsh - ch) / 2
        stage = self.bg.resize((self.sw, self.sh), Image.BILINEAR, box=(cx - cw / 2, cy_bg - ch / 2, cx + cw / 2, cy_bg + ch / 2))
        s = self.s
        m = self.motion if self.motion in ("pop", "bounce", "slide_in_left", "slide_in_right", "slide_in_up", "shake") else "pop"
        cy = self.sh * 0.40
        place(stage, self.text_img, self.sw / 2, cy, layer_motion(m, t, self.sw, self.sh))
        uw = int(self.text_img.width * 0.5 * E.ease_out_cubic((t - 0.3) / 0.5))
        if uw > 2:
            d = ImageDraw.Draw(stage)
            y = int(cy + self.text_img.height / 2 + 22 * s)
            d.rectangle([self.sw // 2 - uw // 2, y, self.sw // 2 + uw // 2, y + int(10 * s)], fill=C.rgb("gold"),
                        outline=(0, 0, 0), width=max(1, int(2 * s)))
        if self.sub_img is not None:
            place(stage, self.sub_img, self.sw / 2, cy + self.text_img.height / 2 + 76 * s + self.sub_img.height / 2,
                  layer_motion("slide_in_up", t, self.sw, self.sh, delay=0.5))
        self._draw_mascot(stage, t, "slide_in_right", delay=0.6)
        return self._paste_vertical_stage(stage) if self.vertical else stage


class CaseIntroScene(SceneRenderer):
    def frame(self, t):
        from .. import brand_assets as BA
        return BA.draw_case_intro_frame(self.proj, self.W, self.H, t, dur=self.dur)


class CaseOutroScene(SceneRenderer):
    def frame(self, t):
        from .. import brand_assets as BA
        return BA.draw_case_outro_frame(self.proj, self.W, self.H, t, dur=self.dur)


RENDERERS = {
    "mascot": MascotScene, "image": ImageScene, "chart": ChartScene,
    "bignumber": BigNumberScene, "compare": CompareScene, "title": TitleScene,
    "case_intro": CaseIntroScene, "case_outro": CaseOutroScene,
}


def make_renderer(proj, sc: dict, W: int, H: int, dur: float) -> SceneRenderer:
    return RENDERERS[sc["type"]](proj, sc, W, H, dur)
