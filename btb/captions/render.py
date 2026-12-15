"""Caption overlay renderers: Long-video (1 line bottom) and Shorts (2-4 words gold highlight)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from .. import config as C
from ..render.layers import navy_background
from ..render.text import font_file, render_text, text_size
from .srt import chunk_long_captions, chunk_short_captions


class LongCaptions:
    """1-line bottom-centred captions for 16:9 long videos (never overlaps chart source text)."""

    def __init__(self, words: list[dict], W: int, H: int, max_chars: int | None = None):
        self.W, self.H = W, H
        cfg = C.brand()["captions"]["long"]
        self.chunks = chunk_long_captions(words, max_chars=max_chars or cfg["max_chars"])
        self.font_path = str(C.ROOT / cfg["font"])
        self.base_size = max(14, int(round(H * float(cfg["size_ratio"]))))
        self.stroke = max(1, int(round(float(cfg["outline_px"]) * (H / 1080.0))))
        self.color = C.rgb(cfg["color"])
        self.outline = C.rgb(cfg["outline_color"])
        self.bottom_y = int(round(H * (1.0 - float(cfg["bottom_margin_ratio"]))))
        self._cache: dict[int, Image.Image] = {}

    def _active_index(self, t: float) -> int | None:
        for i, ch in enumerate(self.chunks):
            if ch["start"] <= t <= ch["end"] + 0.08:
                return i
        return None

    def _render_chunk(self, idx: int) -> Image.Image:
        im = self._cache.get(idx)
        if im is not None:
            return im
        text = self.chunks[idx]["text"]
        max_w = int(self.W * 0.90)
        sz = self.base_size
        f = font_file(self.font_path, sz)
        while sz > 14 and text_size(text, f, self.stroke)[0] > max_w:
            sz = int(sz * 0.92)
            f = font_file(self.font_path, sz)
        im = render_text(text, f, self.color, stroke=self.stroke, stroke_fill=self.outline,
                         shadow=max(1, self.stroke))
        self._cache[idx] = im
        return im

    def overlay(self, frame: Image.Image, t: float) -> Image.Image:
        idx = self._active_index(t)
        if idx is None:
            return frame
        im = self._render_chunk(idx)
        x = (self.W - im.width) // 2
        y = self.bottom_y - im.height
        frame.paste(im, (x, y), im)
        return frame


class ShortsCaptions:
    """2-4 word mid-screen captions for 9:16 Shorts with current word highlighted in accent gold."""

    def __init__(self, words: list[dict], W: int, H: int):
        self.W, self.H = W, H
        cfg = C.brand()["captions"]["short"]
        self.chunks = chunk_short_captions(words, cfg["words_min"], cfg["words_max"])
        self.font_path = str(C.ROOT / cfg["font"])
        self.base_size = max(18, int(round(H * float(cfg["size_ratio"]))))
        self.stroke = max(2, int(round(float(cfg["outline_px"]) * (W / 1080.0))))
        self.color = C.rgb(cfg["color"])
        self.hi_color = C.rgb(cfg["highlight_color"])
        self.outline = C.rgb(cfg["outline_color"])
        self.center_y = int(round(H * float(cfg["y_ratio"])))

    def _active(self, t: float) -> tuple[dict, int] | None:
        for ch in self.chunks:
            if ch["start"] <= t <= ch["end"] + 0.08:
                hi = 0
                for wi, w in enumerate(ch["words"]):
                    if t >= w["start"]:
                        hi = wi
                return ch, hi
        return None

    def caption_box(self, t: float) -> tuple[int, int, int, int] | None:
        """Return (x1, y1, x2, y2) of the rendered caption box at time t (for safe-zone checks)."""
        active = self._active(t)
        if active is None:
            return None
        ch, _ = active
        words = [w["word"] for w in ch["words"]]
        full_text = " ".join(words)
        # Safe zone: keep clear of right ~15% TikTok/Shorts UI and bottom ~20%
        safe_left = int(self.W * 0.04)
        safe_right = int(self.W * 0.84)
        max_w = safe_right - safe_left
        sz = self.base_size
        f = font_file(self.font_path, sz)
        while sz > 18 and text_size(full_text, f, self.stroke)[0] > max_w:
            sz = int(sz * 0.92)
            f = font_file(self.font_path, sz)
        w_est, h_est = text_size(full_text, f, self.stroke)
        w_est = min(w_est, max_w)
        x1 = safe_left + max(0, (max_w - w_est) // 2)
        y1 = self.center_y - h_est // 2
        return (x1, y1, x1 + w_est, y1 + h_est)

    def overlay(self, frame: Image.Image, t: float) -> Image.Image:
        active = self._active(t)
        if active is None:
            return frame
        ch, hi_idx = active
        words = [w["word"] for w in ch["words"]]
        full_text = " ".join(words)
        # Keep caption strictly inside safe zone (x <= 0.84*W, y <= 0.78*H)
        safe_left = int(self.W * 0.04)
        safe_right = int(self.W * 0.84)
        max_w = safe_right - safe_left
        sz = self.base_size
        f = font_file(self.font_path, sz)
        while sz > 18 and text_size(full_text, f, self.stroke)[0] > max_w:
            sz = int(sz * 0.92)
            f = font_file(self.font_path, sz)

        space_w = max(8, int(sz * 0.28))
        imgs = []
        for i, tok in enumerate(words):
            col = self.hi_color if i == hi_idx else self.color
            im = render_text(tok, f, col, stroke=self.stroke, stroke_fill=self.outline,
                             shadow=max(2, self.stroke // 2))
            if i == hi_idx:
                im = im.resize((int(im.width * 1.06), int(im.height * 1.06)), Image.BILINEAR)
            imgs.append(im)

        total_w = sum(im.width for im in imgs) + space_w * max(0, len(imgs) - 1)
        if total_w > max_w and total_w > 0:
            scale = max_w / total_w
            imgs = [im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR) for im in imgs]
            space_w = max(4, int(space_w * scale))
            total_w = sum(im.width for im in imgs) + space_w * max(0, len(imgs) - 1)

        x = safe_left + max(0, (max_w - total_w) // 2)
        for im in imgs:
            y = self.center_y - im.height // 2
            frame.paste(im, (x, y), im)
            x += im.width + space_w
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
