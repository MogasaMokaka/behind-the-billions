"""Frame engine: composites every frame with PIL and pipes raw RGB into ffmpeg (H.264 + AAC)."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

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
        if self.captions is not None:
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
