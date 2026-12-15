"""Scene timing: real (build/timings.json) or estimated at 150 words/min."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import config as C


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9$%£€][\w'.,%$£€-]*", text))


def estimate_seconds(line: str, wpm: float | None = None, min_s: float | None = None) -> float:
    b = C.brand()["timing"]
    wpm = wpm or b["words_per_minute"]
    min_s = b["min_scene_seconds"] if min_s is None else min_s
    return max(min_s, word_count(line) / wpm * 60.0)


def compute_timings(scenes: list[dict], timings_path: Path | None = None) -> tuple[list[dict], str]:
    """Return ([{id,start,end}], source) where source is 'timings.json' or 'estimate'.

    timings.json format: {"scenes": [{"id": "sc001", "start": 0.0, "end": 3.2}, ...], "total": 60.1}
    Scenes are made contiguous (no gaps) and each lasts at least min_scene_seconds.
    """
    min_s = C.brand()["timing"]["min_scene_seconds"]
    real: dict[str, dict] = {}
    if timings_path and timings_path.exists():
        data = json.loads(timings_path.read_text(encoding="utf-8"))
        real = {s["id"]: s for s in data.get("scenes", [])}
    use_real = bool(real) and all(sc["id"] in real for sc in scenes)
    out: list[dict] = []
    if use_real:
        t = 0.0
        for i, sc in enumerate(scenes):
            r = real[sc["id"]]
            start = t
            if i + 1 < len(scenes):
                end = float(real[scenes[i + 1]["id"]]["start"])
            else:
                end = float(r["end"])
            end = max(end, start + min_s)
            out.append({"id": sc["id"], "start": round(start, 3), "end": round(end, 3)})
            t = end
        return out, "timings.json"
    t = 0.0
    for sc in scenes:
        d = estimate_seconds(sc["line"])
        out.append({"id": sc["id"], "start": round(t, 3), "end": round(t + d, 3)})
        t += d
    return out, "estimate"


def write_timings(path: Path, timings: list[dict], extra: dict | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"scenes": timings, "total": timings[-1]["end"] if timings else 0.0}
    if extra:
        data.update(extra)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
