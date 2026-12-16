"""Caption overlay renderers: Long-video (1 line bottom) and Shorts (2-4 words gold highlight)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from .. import config as C
from ..render.layers import navy_background
from ..render.text import font_file, render_text, text_size
from .srt import chunk_long_captions, chunk_short_captions


class LongCaptions:
    """1-line bottom-centred karaoke captions for 16:9 long videos.

    - Layout each line ONCE (word positions fixed; zero jitter when highlight moves).
    - Highlights the currently spoken word in brand gold with a 3 px gold underline.
    - Soft dark rounded backing (~45% opacity) for readability on light art.
    - Keeps >= 24 px clear below chart source text.
    """

    def __init__(self, words: list[dict], W: int, H: int, max_chars: int | None = None):
        self.W, self.H = W, H
        cfg = C.brand()["captions"]["long"]
        self.chunks = chunk_long_captions(words, max_chars=max_chars or cfg["max_chars"])
        self._ensure_word_timings()
        self.font_path = str(C.ROOT / cfg["font"])
        self.base_size = max(14, int(round(H * float(cfg["size_ratio"]))))
        self.stroke = max(1, int(round(float(cfg["outline_px"]) * (H / 1080.0))))
        self.color = C.rgb(cfg.get("spoken_color", cfg["color"]))
        self.upcoming_color = C.rgb(cfg.get("upcoming_color", cfg["color"]))
        self.highlight = bool(cfg.get("highlight", True))
        self.hi_color = C.rgb(cfg.get("highlight_color", "#F5B700"))
        self.outline = C.rgb(cfg["outline_color"])
        self.backing_alpha = int(round(255 * float(cfg.get("backing_opacity", 0.45))))
        self.navy = C.rgb("navy")
        self.bottom_y = int(round(H * (1.0 - float(cfg["bottom_margin_ratio"]))))
        self.pad_x = max(14, int(round(W * 0.014)))
        self.pad_y = max(6, int(round(H * 0.008)))
        self.radius = max(10, int(round(18 * (H / 1080.0))))
        self._layout_cache: dict[int, dict] = {}
        self._frame_cache: dict[tuple[int, int | None], Image.Image] = {}

    def _ensure_word_timings(self) -> None:
        """Fallback to even word timing inside a chunk when word timestamps are missing."""
        for ch in self.chunks:
            ws = ch.get("words") or []
            if not ws:
                continue
            if all("start" in w and "end" in w for w in ws):
                continue
            st = float(ch.get("start", 0.0))
            en = float(ch.get("end", st + 1.0))
            step = max(0.05, (en - st) / len(ws))
            for i, w in enumerate(ws):
                w["start"] = round(st + i * step, 3)
                w["end"] = round(st + (i + 1) * step, 3)

    def shift_after(self, split_t: float, delta: float) -> None:
        """Shift all chunk & word timestamps starting at/after split_t by +delta seconds."""
        for ch in self.chunks:
            if float(ch["start"]) >= split_t - 0.05:
                ch["start"] = round(float(ch["start"]) + delta, 3)
                ch["end"] = round(float(ch["end"]) + delta, 3)
                for w in ch.get("words") or []:
                    w["start"] = round(float(w["start"]) + delta, 3)
                    w["end"] = round(float(w["end"]) + delta, 3)

    def _active_index(self, t: float) -> int | None:
        for i, ch in enumerate(self.chunks):
            if ch["start"] <= t <= ch["end"] + 0.08:
                return i
        return None

    def active_word_index(self, idx: int, t: float) -> int | None:
        """Return index of currently highlighted word, or None on silence > 0.6s."""
        if not self.highlight:
            return None
        ws = self.chunks[idx].get("words") or []
        if not ws:
            return None
        chosen: int | None = None
        for wi, w in enumerate(ws):
            if t >= float(w["start"]):
                chosen = wi
        if chosen is None:
            return 0 if t >= float(self.chunks[idx]["start"]) else None
        # Silence > 0.6 s after the last spoken word's end -> keep line with no highlight
        if t - float(ws[chosen]["end"]) > 0.6:
            return None
        return chosen

    def active_word_at(self, t: float) -> int | None:
        idx = self._active_index(t)
        if idx is None:
            return None
        return self.active_word_index(idx, t)

    def _layout_chunk(self, idx: int) -> dict:
        lay = self._layout_cache.get(idx)
        if lay is not None:
            return lay
        ch = self.chunks[idx]
        words = [w["word"] for w in (ch.get("words") or [])] or ch["text"].split()
        full_text = " ".join(words)
        max_w = int(self.W * 0.90) - self.pad_x * 2
        sz = self.base_size
        f = font_file(self.font_path, sz)
        while sz > 14 and text_size(full_text, f, self.stroke)[0] > max_w:
            sz = int(sz * 0.92)
            f = font_file(self.font_path, sz)

        # Step 5: measure exact font space width & glyph advances so spacing matches plain text
        raw_space = max(4, int(round(f.getlength(" "))))
        shadow = max(1, self.stroke)
        # Measure every word ONCE at fixed font size (identical box regardless of color)
        normal_imgs = [render_text(tok, f, self.color, stroke=self.stroke, stroke_fill=self.outline, shadow=shadow) for tok in words]
        hi_imgs = [render_text(tok, f, self.hi_color, stroke=self.stroke, stroke_fill=self.outline, shadow=shadow) for tok in words]
        advances = [max(1, int(round(f.getlength(tok)))) for tok in words]

        max_h = max((im.height for im in normal_imgs), default=sz)
        # Word positions advance by exact glyph width + 1 normal space (transparent padding overlaps cleanly)
        positions: list[tuple[int, int, int, int]] = []
        ul_spans: list[tuple[int, int]] = []
        cx = self.pad_x
        right_edge = self.pad_x
        for im, adv in zip(normal_imgs, advances):
            wy = self.pad_y + (max_h - im.height) // 2
            positions.append((cx, wy, im.width, im.height))
            # Underline spans the actual glyph width (excluding outer stroke/shadow padding)
            pad_l = max(0, (im.width - adv) // 2)
            ul_spans.append((cx + pad_l, adv))
            right_edge = max(right_edge, cx + im.width)
            cx += adv + raw_space

        pill_w = (right_edge - self.pad_x) + self.pad_x * 2
        pill_h = max_h + self.pad_y * 2 + max(3, int(round(3 * (self.H / 1080.0))))

        box_x = (self.W - pill_w) // 2
        box_y = self.bottom_y - pill_h

        lay = {
            "words": words,
            "normal_imgs": normal_imgs,
            "hi_imgs": hi_imgs,
            "positions": positions,
            "ul_spans": ul_spans,
            "space_w": raw_space,
            "pill_size": (pill_w, pill_h),
            "box": (box_x, box_y, box_x + pill_w, box_y + pill_h),
        }
        self._layout_cache[idx] = lay
        return lay

    def word_positions(self, idx: int) -> list[tuple[int, int, int, int]]:
        """Fixed (x, y, w, h) coordinates of every word in chunk idx (in screen coords)."""
        lay = self._layout_chunk(idx)
        bx, by, _, _ = lay["box"]
        return [(bx + x, by + y, w, h) for x, y, w, h in lay["positions"]]

    def _render_chunk(self, idx: int, hi_idx: int | None) -> Image.Image:
        key = (idx, hi_idx)
        cached = self._frame_cache.get(key)
        if cached is not None:
            return cached
        from PIL import ImageDraw

        lay = self._layout_chunk(idx)
        pw, ph = lay["pill_size"]
        canvas = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        d.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=self.radius, fill=self.navy + (self.backing_alpha,))
        ul_h = max(2, int(round(3 * (self.H / 1080.0))))
        for i, (wx, wy, ww, wh) in enumerate(lay["positions"]):
            im = lay["hi_imgs"][i] if (hi_idx is not None and i == hi_idx) else lay["normal_imgs"][i]
            canvas.alpha_composite(im, (wx, wy))
            if hi_idx is not None and i == hi_idx:
                ux, uw = lay["ul_spans"][i]
                uy = min(ph - ul_h - 2, wy + wh - 1)
                d.rectangle([ux, uy, ux + uw, uy + ul_h], fill=self.hi_color + (255,))
        self._frame_cache[key] = canvas
        return canvas

    def caption_box(self, t: float) -> tuple[int, int, int, int] | None:
        idx = self._active_index(t)
        if idx is None:
            return None
        return self._layout_chunk(idx)["box"]

    def overlay(self, frame: Image.Image, t: float) -> Image.Image:
        idx = self._active_index(t)
        if idx is None:
            return frame
        hi_idx = self.active_word_index(idx, t)
        im = self._render_chunk(idx, hi_idx)
        bx, by, _, _ = self._layout_chunk(idx)["box"]
        rgba = frame.convert("RGBA")
        rgba.alpha_composite(im, (bx, by))
        frame.paste(rgba.convert("RGB"))
        return frame


class ShortsCaptions:
    """2-4 word captions for 9:16 Shorts in dedicated 66-78% caption band with navy pill & gold highlight."""

    def __init__(self, words: list[dict], W: int, H: int):
        self.W, self.H = W, H
        b = C.brand()
        cfg = b["captions"]["short"]
        lay = b.get("layout", {}).get("short", {})
        c_band = lay.get("caption_band", [0.66, 0.78])
        safe_right = float(lay.get("safe_right", 0.85))

        self.chunks = chunk_short_captions(words, cfg["words_min"], cfg["words_max"])
        self.font_path = str(C.ROOT / cfg["font"])
        self.base_size = max(18, int(round(H * float(cfg["size_ratio"]))))
        self.stroke = max(2, int(round(float(cfg["outline_px"]) * (W / 1080.0))))
        self.color = C.rgb(cfg["color"])
        self.hi_color = C.rgb(cfg["highlight_color"])
        self.outline = C.rgb(cfg["outline_color"])
        self.navy = C.rgb("navy")

        self.band_top = int(round(H * float(c_band[0])))
        self.band_bottom = int(round(H * float(c_band[1])))
        self.center_y = int(round(H * float(cfg.get("y_ratio", 0.72))))
        self.safe_left = int(round(W * 0.04))
        self.safe_right = int(round(W * min(safe_right, 0.84)))
        self.pill_pad_x = max(12, int(round(W * 0.022)))
        self.pill_pad_y = max(8, int(round(H * 0.008)))
        self.pill_radius = max(10, int(round(24 * (W / 1080.0))))

    def _active(self, t: float) -> tuple[dict, int] | None:
        for ch in self.chunks:
            if ch["start"] <= t <= ch["end"] + 0.08:
                hi = 0
                for wi, w in enumerate(ch["words"]):
                    if t >= w["start"]:
                        hi = wi
                return ch, hi
        return None

    def _layout_chunk(self, words: list[str], hi_idx: int) -> tuple[list[list[tuple[int, Image.Image]]], tuple[int, int, int, int]]:
        """Split into 1 or 2 lines and shrink font until pill fits strictly inside caption_band."""
        max_pill_w = self.safe_right - self.safe_left
        max_pill_h = self.band_bottom - self.band_top
        max_text_w = max_pill_w - self.pill_pad_x * 2
        max_text_h = max_pill_h - self.pill_pad_y * 2

        sz = self.base_size
        best_lines: list[list[tuple[int, Image.Image]]] = []
        best_dims = (0, 0)

        while sz >= 16:
            f = font_file(self.font_path, sz)
            space_w = max(6, int(sz * 0.26))
            line_gap = max(4, int(sz * 0.14))

            # Build rendered word images
            word_imgs: list[tuple[int, Image.Image]] = []
            for i, tok in enumerate(words):
                col = self.hi_color if i == hi_idx else self.color
                im = render_text(tok, f, col, stroke=self.stroke, stroke_fill=self.outline,
                                 shadow=max(2, self.stroke // 2))
                if i == hi_idx:
                    im = im.resize((int(im.width * 1.05), int(im.height * 1.05)), Image.BILINEAR)
                word_imgs.append((i, im))

            # Try 1 line first, else balanced 2 lines
            one_w = sum(im.width for _, im in word_imgs) + space_w * max(0, len(word_imgs) - 1)
            one_h = max((im.height for _, im in word_imgs), default=0)
            if one_w <= max_text_w and one_h <= max_text_h:
                best_lines = [word_imgs]
                best_dims = (one_w, one_h)
                break

            if len(word_imgs) >= 2:
                mid = (len(word_imgs) + 1) // 2
                l1, l2 = word_imgs[:mid], word_imgs[mid:]
                w1 = sum(im.width for _, im in l1) + space_w * max(0, len(l1) - 1)
                w2 = sum(im.width for _, im in l2) + space_w * max(0, len(l2) - 1)
                h1 = max((im.height for _, im in l1), default=0)
                h2 = max((im.height for _, im in l2), default=0)
                two_w = max(w1, w2)
                two_h = h1 + h2 + line_gap
                if two_w <= max_text_w and two_h <= max_text_h:
                    best_lines = [l1, l2]
                    best_dims = (two_w, two_h)
                    break

            sz = int(sz * 0.88)
            best_lines = [word_imgs]
            best_dims = (min(one_w, max_text_w), min(one_h, max_text_h))

        pill_w = min(max_pill_w, best_dims[0] + self.pill_pad_x * 2)
        pill_h = min(max_pill_h, best_dims[1] + self.pill_pad_y * 2)
        x1 = self.safe_left + max(0, (max_pill_w - pill_w) // 2)
        y1 = max(self.band_top, min(self.band_bottom - pill_h, self.center_y - pill_h // 2))
        return best_lines, (x1, y1, x1 + pill_w, y1 + pill_h)

    def caption_box(self, t: float) -> tuple[int, int, int, int] | None:
        """Return (x1, y1, x2, y2) of the rendered caption pill at time t."""
        active = self._active(t)
        if active is None:
            return None
        ch, hi_idx = active
        words = [w["word"] for w in ch["words"]]
        _, box = self._layout_chunk(words, hi_idx)
        return box

    def overlay(self, frame: Image.Image, t: float) -> Image.Image:
        from PIL import ImageDraw

        active = self._active(t)
        if active is None:
            return frame
        ch, hi_idx = active
        words = [w["word"] for w in ch["words"]]
        lines, (x1, y1, x2, y2) = self._layout_chunk(words, hi_idx)
        pill_w, pill_h = x2 - x1, y2 - y1

        # Draw subtle translucent navy pill (~55% opacity)
        pill = Image.new("RGBA", (pill_w, pill_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(pill)
        d.rounded_rectangle([0, 0, pill_w - 1, pill_h - 1], radius=self.pill_radius,
                            fill=self.navy + (140,))
        frame_rgba = frame.convert("RGBA")
        frame_rgba.alpha_composite(pill, (x1, y1))

        # Paste lines centred inside pill
        space_w = max(6, int(self.base_size * 0.22))
        line_gap = max(4, int(self.base_size * 0.12))
        line_heights = [max((im.height for _, im in ln), default=0) for ln in lines]
        total_h = sum(line_heights) + line_gap * max(0, len(lines) - 1)
        cur_y = y1 + max(0, (pill_h - total_h) // 2)

        for ln, lh in zip(lines, line_heights):
            lw = sum(im.width for _, im in ln) + space_w * max(0, len(ln) - 1)
            cur_x = x1 + max(0, (pill_w - lw) // 2)
            for _, im in ln:
                iy = cur_y + max(0, (lh - im.height) // 2)
                frame_rgba.alpha_composite(im, (cur_x, iy))
                cur_x += im.width + space_w
            cur_y += lh + line_gap

        frame.paste(frame_rgba.convert("RGB"))
        return frame


def render_shorts_caption_sample(out_path: Path, words: list[dict] | None = None,
                                 W: int = 1080, H: int = 1920, fps: int = 30,
                                 duration: float = 5.0) -> Path:
    """Render a short vertical MP4 demonstrating ShortsCaptions (gold word highlight)."""
    from ..render import engine

    if words is None:
        sample = [
            "Costco", "makes", "almost", "half", "its", "profit",
            "from", "the", "stores", "themselves,", "not", "just", "fees!",
        ]
        step = duration / len(sample)
        words = [
            {"word": w, "start": round(i * step, 3), "end": round((i + 1) * step, 3)}
            for i, w in enumerate(sample)
        ]

    caps = ShortsCaptions(words, W, H)
    bg = navy_background(W, H)

    class _SampleSource:
        def __init__(self):
            self.W, self.H, self.fps, self.total = W, H, fps, duration

        def frame(self, t: float) -> Image.Image:
            im = bg.copy()
            caps.overlay(im, t)
            return im

    return engine.encode(_SampleSource(), None, out_path, preset="veryfast", crf=23,
                         duration=duration, quiet=True)
