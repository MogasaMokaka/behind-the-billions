"""Frame engine: composites every frame with PIL and pipes raw RGB into ffmpeg (H.264 + AAC)."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

from .. import brand_assets as BA
from .. import config as C
from ..audio.io import ffmpeg_exe
from . import easing as E
from . import transitions as T
from .compose import zoom_frame
from .scenes_draw import make_renderer


class FrameSource:
    """Produces the composed frame for any time t (scenes + transitions + captions)."""

    def __init__(self, proj, scenes: list[dict], timings: list[dict], W: int, H: int, fps: int,
                 captions=None, transition_s: float | None = None):
        self.proj, self.scenes, self.timings = proj, scenes, timings
        self.W, self.H, self.fps = W, H, fps
        self.captions = captions
        self.tr = C.brand()["timing"]["transition_seconds"] if transition_s is None else transition_s
        self.kinds = [T.pick(sc, i) for i, sc in enumerate(scenes)]
        self.cache: dict[int, object] = {}
        self.placeholders: set[str] = set()
        self.total = timings[-1]["end"] if timings else 0.0
        # Watermark corner bug: disabled by default (YouTube Studio adds channel watermark)
        self.bug_opacity = 0.70
        self.bug_img: Image.Image | None = None
        self.bug_box: tuple[int, int, int, int] | None = None
        if W > H and C.watermark_enabled():
            try:
                bp = BA.ensure_bug_head()
                raw_bug = Image.open(bp).convert("RGBA")
                bw = max(24, int(round(W * 0.07)))
                bh = max(24, int(round(raw_bug.height * bw / max(1, raw_bug.width))))
                bug = raw_bug.resize((bw, bh), Image.LANCZOS)
                r, g, b, a = bug.split()
                a = a.point(lambda v: int(round(v * self.bug_opacity)))
                self.bug_img = Image.merge("RGBA", (r, g, b, a))
                margin = max(16, int(round(W * 0.02)))
                bx1 = W - margin - bw
                by1 = margin
                self.bug_box = (bx1, by1, bx1 + bw, by1 + bh)
            except Exception:
                self.bug_img = None
                self.bug_box = None

    def renderer(self, i: int):
        r = self.cache.get(i)
        if r is None:
            tm = self.timings[i]
            dur = tm["end"] - tm["start"]
            r = make_renderer(self.proj, self.scenes[i], self.W, self.H, dur)
            self.placeholders.update(p for p in r.placeholders if p)
            self.cache[i] = r
            # free scenes we have passed (keep the previous one for transitions)
            for k in [k for k in self.cache if k < i - 1]:
                del self.cache[k]
        return r

    def index_at(self, t: float) -> int:
        for i, tm in enumerate(self.timings):
            if t < tm["end"]:
                return i
        return len(self.timings) - 1

    def frame(self, t: float) -> Image.Image:
        i = self.index_at(t)
        tm = self.timings[i]
        local = t - tm["start"]
        dur = tm["end"] - tm["start"]
        img = self.renderer(i).frame(local)
        # mid-scene punch-in zoom for longer scenes (> 5.5 s) so something changes every 3-5 s
        if dur > 5.5 and local > dur * 0.50:
            p = E.ease_out_cubic((local - dur * 0.50) / 0.35)
            img = zoom_frame(img, 1.0 + 0.06 * p, 0.5, 0.45)
        kind = self.kinds[i]
        if i > 0 and kind != "cut" and local < self.tr:
            prev = self.timings[i - 1]
            out = self.renderer(i - 1).frame(t - prev["start"])
            img = T.blend(kind, out, img, local / self.tr)
        if img.size != (self.W, self.H):
            img = img.resize((self.W, self.H))
        if img.mode != "RGB":
            img = img.convert("RGB")
        # Corner bug on every non-mascot scene in long videos (never during intro/outro or Shorts)
        sc_type = self.scenes[i].get("type", "")
        if self.bug_img is not None and self.bug_box is not None and sc_type not in ("mascot", "case_intro", "case_outro"):
            img.paste(self.bug_img, (self.bug_box[0], self.bug_box[1]), self.bug_img)
        if self.captions is not None:
            r = self.renderer(i)
            avoid = getattr(r, "mascot_box", None) if sc_type == "mascot" else None
            try:
                self.captions.overlay(img, t, avoid_box=avoid)
            except TypeError:
                self.captions.overlay(img, t)
        return img


def encode(src: FrameSource, audio_wav: Path | None, out_path: Path, preset: str, crf: int,
           duration: float | None = None, quiet: bool = False) -> Path:
    """Render all frames and encode to H.264/yuv420p + AAC 192k."""
    enc = C.brand()["encoding"]
    dur = duration if duration is not None else src.total
    n_frames = max(1, int(round(dur * src.fps)))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".part.mp4")
    cmd = [ffmpeg_exe(), "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{src.W}x{src.H}", "-r", str(src.fps), "-i", "-"]
    if audio_wav is not None:
        cmd += ["-i", str(audio_wav)]
    cmd += ["-map", "0:v"]
    if audio_wav is not None:
        cmd += ["-map", "1:a", "-c:a", enc["acodec"], "-b:a", enc["audio_bitrate"], "-ar", "48000"]
    cmd += ["-c:v", enc["vcodec"], "-preset", preset, "-crf", str(crf), "-pix_fmt", enc["pix_fmt"],
            "-r", str(src.fps), "-movflags", "+faststart", "-t", f"{n_frames / src.fps:.3f}", str(tmp)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    t0 = time.time()
    try:
        for f in range(n_frames):
            img = src.frame(f / src.fps)
            proc.stdin.write(img.tobytes())
            if not quiet and (f % (src.fps * 5) == 0 or f == n_frames - 1):
                el = time.time() - t0
                eta = el / (f + 1) * (n_frames - f - 1)
                sys.stdout.write(f"\r  frame {f + 1}/{n_frames}  ({el:5.0f}s elapsed, ~{eta:4.0f}s left)   ")
                sys.stdout.flush()
        proc.stdin.close()
    except BrokenPipeError:
        pass
    err = proc.stderr.read().decode(errors="ignore")
    rc = proc.wait()
    if not quiet:
        sys.stdout.write("\n")
    if rc != 0:
        raise RuntimeError(f"ffmpeg encode failed ({rc}): {err[:800]}")
    if out_path.exists():
        out_path.unlink()
    tmp.rename(out_path)
    return out_path
