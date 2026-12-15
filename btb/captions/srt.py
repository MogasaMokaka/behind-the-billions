"""Caption chunking (natural phrase breaks) and SRT export from script text."""
from __future__ import annotations

from pathlib import Path

from .. import config as C

_BREAK_PUNCT = (".", "!", "?", ";", ":", ",")


def _is_sentence_end(tok: str) -> bool:
    if tok.endswith(("!", "?", ";", ":")):
        return True
    if tok.endswith("."):
        # Avoid splitting on abbreviations like "U.S." or "U.K."
        if tok[:-1].count(".") >= 1:
            return False
        return True
    return False


def _split_balanced(words: list[dict], limit: int) -> list[list[dict]]:
    """Split a phrase into <= limit char lines, balancing two-line splits to avoid 1-word orphans."""
    if not words:
        return []
    full = " ".join(w["word"] for w in words)
    if len(full) <= limit:
        return [words]
    # Try balanced 2-line split first if total fits in 2 lines
    if len(full) <= limit * 2 and len(words) >= 4:
        best_i = None
        best_score = 10**9
        for i in range(2, len(words) - 1):
            a = " ".join(w["word"] for w in words[:i])
            b = " ".join(w["word"] for w in words[i:])
            if len(a) <= limit and len(b) <= limit:
                # prefer breaking after a comma, then most balanced lengths
                comma_bonus = -10 if words[i - 1]["word"].endswith(",") else 0
                score = abs(len(a) - len(b)) + comma_bonus
                if score < best_score:
                    best_score = score
                    best_i = i
        if best_i is not None:
            return [words[:best_i], words[best_i:]]
    # Greedy fallback for longer phrases
    lines: list[list[dict]] = []
    cur: list[dict] = []
    cur_len = 0
    for w in words:
        tok = w["word"]
        add = len(tok) if not cur else len(tok) + 1
        if cur and cur_len + add > limit:
            lines.append(cur)
            cur = [w]
            cur_len = len(tok)
        else:
            cur.append(w)
            cur_len += add
            if tok.endswith(",") and cur_len >= int(limit * 0.55):
                lines.append(cur)
                cur = []
                cur_len = 0
    if cur:
        lines.append(cur)
    return lines


def chunk_long_captions(words: list[dict], max_chars: int | None = None) -> list[dict]:
    """Group aligned script words into 1-line captions <= max_chars, preferring balanced phrase breaks.

    Returns [{"text": str, "start": float, "end": float, "words": list[dict]}, ...].
    """
    limit = int(C.brand()["captions"]["long"]["max_chars"] if max_chars is None else max_chars)
    phrases: list[list[dict]] = []
    cur: list[dict] = []

    for w in words:
        if cur and w.get("scene_id") and cur[-1].get("scene_id") and w["scene_id"] != cur[-1]["scene_id"]:
            phrases.append(cur)
            cur = []
        cur.append(w)
        if _is_sentence_end(w["word"]):
            phrases.append(cur)
            cur = []
    if cur:
        phrases.append(cur)

    chunks: list[dict] = []
    for ph in phrases:
        for group in _split_balanced(ph, limit):
            chunks.append({
                "text": " ".join(w["word"] for w in group),
                "start": float(group[0]["start"]),
                "end": float(group[-1]["end"]),
                "words": list(group),
            })
    return chunks


def chunk_short_captions(words: list[dict], words_min: int | None = None,
                         words_max: int | None = None) -> list[dict]:
    """Group aligned script words into 2-4 word chunks for vertical Shorts captions."""
    cfg = C.brand()["captions"]["short"]
    wmin = int(cfg["words_min"] if words_min is None else words_min)
    wmax = int(cfg["words_max"] if words_max is None else words_max)
    chunks: list[dict] = []
    cur: list[dict] = []

    def _flush():
        nonlocal cur
        if not cur:
            return
        chunks.append({
            "text": " ".join(w["word"] for w in cur),
            "start": float(cur[0]["start"]),
            "end": float(cur[-1]["end"]),
            "words": list(cur),
        })
        cur = []

    for w in words:
        cur.append(w)
        tok = w["word"]
        if len(cur) >= wmax:
            _flush()
        elif len(cur) >= wmin and tok.endswith(_BREAK_PUNCT):
            _flush()
    _flush()
    return chunks


def _fmt_srt_time(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1_000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_srt(chunks: list[dict]) -> str:
    """Format caption chunks as standard SubRip (.srt) text."""
    blocks: list[str] = []
    for idx, ch in enumerate(chunks, start=1):
        st = _fmt_srt_time(ch["start"])
        en = _fmt_srt_time(max(ch["end"], ch["start"] + 0.1))
        blocks.append(f"{idx}\n{st} --> {en}\n{ch['text']}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def write_srt(words: list[dict], out_path: Path, max_chars: int | None = None) -> Path:
    """Chunk aligned words and write an .srt file from script text."""
    chunks = chunk_long_captions(words, max_chars=max_chars)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(format_srt(chunks), encoding="utf-8")
    return out_path
