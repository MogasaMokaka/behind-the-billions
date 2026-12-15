"""Temporary narration with edge-tts (placeholder until Jaqcus records the real voice).

Needs internet. Output files are cached by text hash so re-renders don't re-download.
"""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

DEFAULT_VOICE = "en-US-AndrewNeural"
FALLBACK_VOICES = ["en-US-GuyNeural", "en-US-ChristopherNeural"]


def _key(text: str, voice: str, rate: str) -> str:
    return hashlib.sha1(f"{voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:16]


async def _synth(text: str, out: Path, voice: str, rate: str) -> None:
    import edge_tts
    comm = edge_tts.Communicate(text, voice, rate=rate)
    await comm.save(str(out))


def synth(text: str, cache_dir: Path, voice: str = DEFAULT_VOICE, rate: str = "+4%") -> Path:
    """Synthesize `text` to an mp3 in cache_dir and return its path (cached)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    last_err = None
    for v in [voice] + [x for x in FALLBACK_VOICES if x != voice]:
        out = cache_dir / f"tts_{_key(text, v, rate)}.mp3"
        if out.exists() and out.stat().st_size > 1000:
            return out
        for attempt in range(3):
            try:
                asyncio.run(_synth(text, out, v, rate))
                if out.exists() and out.stat().st_size > 1000:
                    return out
            except Exception as e:  # network hiccups: retry, then try another voice
                last_err = e
    raise RuntimeError(f"edge-tts failed (needs internet): {last_err}")
