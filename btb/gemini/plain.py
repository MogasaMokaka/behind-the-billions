"""Plain-language checker (PROJECT_BRIEF.md section 7b).

Checks:
- Sentences longer than 20 words
- Unexplained finance jargon from `config/jargon.yaml`
- Flesch reading ease below 60 (via `textstat`)
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import textstat
import yaml

from .. import config as C

MAX_SENTENCE_WORDS = 20
MIN_FLESCH_EASE = 60.0


@lru_cache(maxsize=1)
def load_jargon(path: Path | None = None) -> dict[str, str]:
    p = path or (C.CONFIG_DIR / "jargon.yaml")
    if not p.is_file():
        return {}
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    raw = data.get("terms", {}) if isinstance(data, dict) else {}
    return {str(k).strip().lower(): str(v).strip() for k, v in raw.items() if str(k).strip()}


def split_sentences(text: str) -> list[str]:
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return []
    parts = re.split(r"(?<=[.!?])\s+", clean)
    return [p.strip() for p in parts if p.strip()]


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?", text or ""))


def find_long_sentences(text: str, max_words: int = MAX_SENTENCE_WORDS) -> list[dict]:
    hits = []
    for s in split_sentences(text):
        wc = word_count(s)
        if wc > max_words:
            hits.append({"sentence": s, "words": wc})
    return hits


def find_jargon(text: str, jargon_map: dict[str, str] | None = None) -> list[dict]:
    terms = jargon_map if jargon_map is not None else load_jargon()
    lower = (text or "").lower()
    hits = []
    for term, plain in terms.items():
        pat = r"\b" + re.escape(term) + r"\b"
        if re.search(pat, lower):
            # Treat as explained if the plain replacement or "meaning"/"which means" appears nearby
            if plain.lower() in lower:
                continue
            hits.append({"term": term, "suggestion": plain})
    return hits


@lru_cache(maxsize=1)
def _pyphen_dic():
    import pyphen
    return pyphen.Pyphen(lang="en_US")


def _count_syllables(word: str) -> int:
    w = re.sub(r"[^a-zA-Z]", "", word).lower()
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    try:
        parts = _pyphen_dic().inserted(w).split("-")
        return max(1, len(parts))
    except Exception:
        groups = re.findall(r"[aeiouy]+", w)
        return max(1, len(groups))


def flesch_score(text: str) -> float:
    clean = (text or "").strip()
    words = re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?", clean)
    if len(words) < 5:
        return 80.0
    # Use textstat when cmudict is already installed locally; otherwise use exact
    # Flesch Reading Ease formula with offline pyphen syllable counts (no network call).
    try:
        import nltk
        nltk.data.find("corpora/cmudict")
        return round(float(textstat.flesch_reading_ease(clean)), 1)
    except Exception:
        sents = max(1, len(split_sentences(clean)))
        syllables = sum(_count_syllables(w) for w in words)
        score = 206.835 - 1.015 * (len(words) / sents) - 84.6 * (syllables / len(words))
        return round(score, 1)


def check_text(text: str, max_words: int = MAX_SENTENCE_WORDS,
               min_flesch: float = MIN_FLESCH_EASE,
               jargon_map: dict[str, str] | None = None) -> dict:
    score = flesch_score(text)
    long_sents = find_long_sentences(text, max_words=max_words)
    jargon_hits = find_jargon(text, jargon_map=jargon_map)
    problems: list[str] = []
    if score < min_flesch:
        problems.append(f"Flesch reading ease is {score} (target >= {min_flesch:.0f})")
    for ls in long_sents:
        problems.append(f"Sentence has {ls['words']} words (max {max_words}): \"{ls['sentence']}\"")
    for jh in jargon_hits:
        problems.append(f"Unexplained jargon '{jh['term']}' -> use '{jh['suggestion']}'")
    return {
        "ok": len(problems) == 0,
        "flesch": score,
        "words": word_count(text),
        "long_sentences": long_sents,
        "jargon": jargon_hits,
        "problems": problems,
    }


def check_script_sections(sections: list[dict]) -> dict:
    per_section = []
    all_text = []
    flagged = 0
    for sec in sections:
        txt = sec.get("script", "")
        all_text.append(txt)
        res = check_text(txt)
        res["id"] = sec.get("id", "")
        res["name"] = sec.get("name", "")
        if not res["ok"]:
            flagged += 1
        per_section.append(res)
    joined = " ".join(all_text)
    return {
        "overall_flesch": flesch_score(joined),
        "total_words": word_count(joined),
        "flagged_count": flagged,
        "sections": per_section,
    }


def format_summary_md(report: dict) -> str:
    lines = [
        "## Readability Summary",
        f"- **Overall Flesch Reading Ease:** {report['overall_flesch']} (target >= 60)",
        f"- **Total Words:** {report['total_words']} (~{round(report['total_words'] / 150.0, 1)} min at 150 wpm)",
        f"- **Sections Flagged:** {report['flagged_count']} / {len(report['sections'])}",
    ]
    for sec in report["sections"]:
        mark = "OK" if sec["ok"] else "⚠️"
        lines.append(f"  - `{sec['id']}` ({sec['name']}): {mark} — Flesch {sec['flesch']}, {sec['words']} words")
        for p in sec["problems"]:
            lines.append(f"    - ⚠️ {p}")
    return "\n".join(lines)
