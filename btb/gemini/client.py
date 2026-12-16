"""Gemini text client (`google-genai`) + offline DryRunClient.

Rules:
- Never hardcode `gemini-2.5-flash` (returns 404 for new keys).
- Read `GEMINI_API_KEY` and `GEMINI_TEXT_MODEL` from `.env`, defaulting to
  `gemini-3.5-flash-lite`.
- If `GEMINI_TEXT_MODEL` is empty in `.env`, discover available models via
  `client.models.list()`, pick a current free-tier text model, persist it to
  `.env` (preserving all other keys/secrets), and report which one.
- Retries with backoff on 429/5xx, enforces a simple rate limit, logs token use.
- Requests JSON output; on invalid JSON or validation error, retries once with
  the error message.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .. import config as C

DEFAULT_TEXT_MODEL = "gemini-3.5-flash-lite"
PREFERRED_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash-lite",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
]
BLOCKED_MODELS = {"gemini-2.5-flash"}

log = logging.getLogger("btb.gemini")


class GeminiError(RuntimeError):
    """Raised when Gemini fails after retries or returns unrecoverable JSON."""


def _strip_code_fences(raw: str) -> str:
    txt = (raw or "").strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", txt, flags=re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return txt


def parse_json_response(raw: str) -> dict[str, Any]:
    cleaned = _strip_code_fences(raw)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        # Try extracting first top-level JSON object as fallback
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                data = json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError:
                raise ValueError(f"Invalid JSON from Gemini: {exc}") from exc
        else:
            raise ValueError(f"Invalid JSON from Gemini: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected top-level JSON object, got {type(data).__name__}")
    return data


def _update_env_model(model: str, env_path: Path | None = None) -> None:
    """Write GEMINI_TEXT_MODEL into .env without disturbing any other lines/secrets."""
    path = env_path or (C.ROOT / ".env")
    if not path.is_file():
        return
    lines = path.read_text(encoding="utf-8").splitlines()
    found = False
    out = []
    for line in lines:
        if re.match(r"^\s*GEMINI_TEXT_MODEL\s*=", line):
            out.append(f"GEMINI_TEXT_MODEL={model}")
            found = True
        else:
            out.append(line)
    if not found:
        out.append(f"GEMINI_TEXT_MODEL={model}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def _pick_model_from_list(available: list[str]) -> str:
    norm = [m.removeprefix("models/") for m in available if m]
    allowed = [m for m in norm if m not in BLOCKED_MODELS and "embedding" not in m and "imagen" not in m and "veo" not in m]
    for pref in PREFERRED_MODELS:
        if pref in allowed:
            return pref
    for m in allowed:
        if "flash-lite" in m:
            return m
    for m in allowed:
        if "flash" in m:
            return m
    return allowed[0] if allowed else DEFAULT_TEXT_MODEL


@dataclass
class TokenUsage:
    calls: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0

    def add(self, prompt: int, output: int, total: int | None = None) -> None:
        self.calls += 1
        self.prompt_tokens += int(prompt or 0)
        self.output_tokens += int(output or 0)
        self.total_tokens += int(total if total is not None else (prompt or 0) + (output or 0))


class GeminiClient:
    """Real Google Gemini API client using `google-genai`."""

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 min_interval_s: float = 1.0, max_retries: int = 6):
        C.load_env()
        self.api_key = (api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
        if not self.api_key:
            raise GeminiError("GEMINI_API_KEY is not set in .env")
        self.min_interval_s = min_interval_s
        self.max_retries = max_retries
        self._last_call = 0.0
        self.usage = TokenUsage()

        from google import genai  # lazy import so dry-run works cleanly
        self._genai = genai
        self._client = genai.Client(api_key=self.api_key)

        env_model = (model if model is not None else os.environ.get("GEMINI_TEXT_MODEL", "")).strip()
        if not env_model:
            env_model = self._discover_and_save_model()
        elif env_model in BLOCKED_MODELS:
            log.warning("Model '%s' is blocked (returns 404); falling back to %s", env_model, DEFAULT_TEXT_MODEL)
            env_model = DEFAULT_TEXT_MODEL
        self.model = env_model

    def _discover_and_save_model(self) -> str:
        available: list[str] = []
        try:
            for m in self._client.models.list():
                name = getattr(m, "name", "") or ""
                actions = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or []
                if not actions or any("generateContent" in str(a) for a in actions):
                    available.append(name)
        except Exception as exc:
            log.warning("Could not list Gemini models (%s); using default %s", exc, DEFAULT_TEXT_MODEL)
            return DEFAULT_TEXT_MODEL
        chosen = _pick_model_from_list(available)
        _update_env_model(chosen)
        os.environ["GEMINI_TEXT_MODEL"] = chosen
        log.info("Auto-selected Gemini text model '%s' and saved to .env", chosen)
        print(f"[gemini] Auto-selected GEMINI_TEXT_MODEL={chosen} and saved to .env")
        return chosen

    def _wait_rate_limit(self) -> None:
        dt = time.monotonic() - self._last_call
        if dt < self.min_interval_s:
            time.sleep(self.min_interval_s - dt)
        self._last_call = time.monotonic()

    def _call_raw(self, prompt: str, use_search: bool = False) -> tuple[str, bool]:
        from google.genai import types

        config_kwargs: dict[str, Any] = {"response_mime_type": "application/json"}
        grounded = False
        if use_search:
            config_kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
            grounded = True

        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._wait_rate_limit()
            try:
                resp = self._client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                meta = getattr(resp, "usage_metadata", None)
                if meta is not None:
                    self.usage.add(
                        getattr(meta, "prompt_token_count", 0) or 0,
                        getattr(meta, "candidates_token_count", 0) or 0,
                        getattr(meta, "total_token_count", 0) or 0,
                    )
                    log.info(
                        "Gemini call model=%s prompt=%s output=%s total=%s",
                        self.model,
                        getattr(meta, "prompt_token_count", 0),
                        getattr(meta, "candidates_token_count", 0),
                        getattr(meta, "total_token_count", 0),
                    )
                text = getattr(resp, "text", None) or ""
                if not text and getattr(resp, "candidates", None):
                    parts = getattr(resp.candidates[0].content, "parts", []) or []
                    text = "".join(getattr(p, "text", "") or "" for p in parts)
                return text, grounded
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                if use_search and any(k in msg for k in ("search", "grounding", "tool", "400", "403", "429", "resource_exhausted", "quota", "unsupported")):
                    log.info("Google Search grounding unavailable on free tier (%s); retrying without search", exc)
                    config_kwargs.pop("tools", None)
                    use_search = False
                    grounded = False
                    continue
                is_retryable = any(k in msg for k in ("429", "resource_exhausted", "500", "502", "503", "504", "timeout", "unavailable"))
                if is_retryable and attempt < self.max_retries:
                    delay = min(30.0, 2.0 ** attempt)
                    log.warning("Gemini transient error (attempt %d/%d): %s — sleeping %.1fs", attempt, self.max_retries, exc, delay)
                    time.sleep(delay)
                    continue
                raise GeminiError(f"Gemini API error ({self.model}): {exc}") from exc
        raise GeminiError(f"Gemini API failed after {self.max_retries} retries: {last_exc}")

    def generate_json(
        self,
        prompt: str,
        step: str = "generic",
        validator: Callable[[dict[str, Any]], list[str]] | None = None,
        use_search: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        """Call Gemini expecting JSON; retry once with error details on invalid JSON/schema."""
        raw, grounded = self._call_raw(prompt, use_search=use_search)
        err_msg: str | None = None
        try:
            data = parse_json_response(raw)
            if validator is not None:
                errs = validator(data)
                if errs:
                    err_msg = "Validation errors:\n- " + "\n- ".join(errs)
            if err_msg is None:
                return data, grounded
        except ValueError as exc:
            err_msg = str(exc)

        retry_prompt = (
            f"{prompt}\n\n"
            f"IMPORTANT: Your previous response was rejected because:\n{err_msg}\n"
            f"Return ONLY valid JSON fixing every issue above."
        )
        raw2, grounded2 = self._call_raw(retry_prompt, use_search=False)
        try:
            data2 = parse_json_response(raw2)
        except ValueError as exc:
            raise GeminiError(f"Gemini returned invalid JSON twice in step '{step}': {exc}") from exc
        if validator is not None:
            errs2 = validator(data2)
            if errs2:
                raise GeminiError(f"Gemini JSON failed validation twice in step '{step}': {'; '.join(errs2)}")
        return data2, grounded2


class DryRunClient:
    """Offline fixture client for `--dry-run` and tests. Zero API/network calls."""

    def __init__(self, model: str | None = None):
        C.load_env()
        self.model = (model or os.environ.get("GEMINI_TEXT_MODEL", "") or DEFAULT_TEXT_MODEL).strip()
        if self.model in BLOCKED_MODELS:
            self.model = DEFAULT_TEXT_MODEL
        self.usage = TokenUsage()

    def generate_json(
        self,
        prompt: str,
        step: str = "generic",
        validator: Callable[[dict[str, Any]], list[str]] | None = None,
        use_search: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        self.usage.add(100, 200, 300)
        data = _dry_run_fixture(step, prompt)
        if validator is not None:
            errs = validator(data)
            if errs:
                raise GeminiError(f"DryRunClient fixture failed validation in '{step}': {errs}")
        return data, False


def _extract_field(prompt: str, label: str, default: str) -> str:
    m = re.search(rf"^{re.escape(label)}:\s*`?([^\n`]+)`?", prompt, flags=re.MULTILINE)
    if m:
        return m.group(1).strip()
    m2 = re.search(rf"##\s*{re.escape(label)}\s*\n([^\n]+)", prompt, flags=re.MULTILINE)
    if m2:
        return m2.group(1).strip()
    return default


def _dry_run_fixture(step: str, prompt: str) -> dict[str, Any]:
    if step == "topics":
        return {
            "topics": [
                {
                    "slug": "how-spotify-makes-money",
                    "series": "How X makes money",
                    "title": "How Spotify Makes Money Paying Artists",
                    "topic": "How Spotify makes money",
                    "hook_style": "cost-breakdown",
                    "hook": "Spotify pays out most of its cash before it keeps a dime.",
                    "why_click": "Everyone uses music apps, yet few know why streaming profit is so thin.",
                },
                {
                    "slug": "how-ikea-makes-money",
                    "series": "How X makes money",
                    "title": "How IKEA Turns Cheap Meatballs Into Billions",
                    "topic": "How IKEA makes money",
                    "hook_style": "hidden-fee-reveal",
                    "hook": "IKEA makes you walk a maze so your cart fills itself.",
                    "why_click": "People recognize the store layout trick and love learning the real math.",
                },
                {
                    "slug": "real-cost-of-budget-airlines",
                    "series": "The real cost of X",
                    "title": "The Real Cost of a $29 Plane Ticket",
                    "topic": "The real cost of budget airlines",
                    "hook_style": "counter-intuitive",
                    "hook": "A cheap flight ticket is often sold below the cost of fuel.",
                    "why_click": "Travelers wonder how low-cost airlines turn a profit on tiny fares.",
                },
                {
                    "slug": "why-movie-theaters-sell-popcorn",
                    "series": "How X makes money",
                    "title": "Why Movie Theaters Are Really Popcorn Businesses",
                    "topic": "How movie theaters make money",
                    "hook_style": "mystery",
                    "hook": "Your movie ticket pays the studio, not the theater owner.",
                    "why_click": "Every moviegoer has complained about $10 popcorn.",
                },
                {
                    "slug": "how-lego-makes-money",
                    "series": "How X makes money",
                    "title": "How Plastic Bricks Built a Billion-Dollar Giant",
                    "topic": "How LEGO makes money",
                    "hook_style": "pivot",
                    "hook": "LEGO almost went broke until it changed how it designed sets.",
                    "why_click": "A beloved global brand with a dramatic business turnaround.",
                },
            ]
        }

    if step == "research":
        topic = _extract_field(prompt, "Topic", "How Demo Corp makes money")
        return {
            "topic": topic,
            "summary": (
                f"{topic} is a classic business-model breakdown. "
                "The company attracts huge user volume with a simple front-end offer. "
                "Most of its steady profit comes from recurring fees and scale."
            ),
            "key_angles": [
                "Front-end product runs on thin profit to pull in millions of users.",
                "Recurring subscriptions and add-ons drive steady yearly cash.",
                "Scale lowers the cost of serving each extra customer.",
            ],
            "research_markdown": (
                f"# Research Notes: {topic}\n\n"
                "## Overview\n"
                f"Educational business-model study for {topic}, based on public annual filings.\n\n"
                "## Money Coming In\n"
                "- Core paid users generate roughly $13.2B per year.\n"
                "- Ad-supported users bring in about $1.8B per year.\n\n"
                "## Cost Structure\n"
                "- Roughly 70% of cash goes right back to partners and suppliers.\n"
                "- Operating costs stay flat as user count grows.\n\n"
                "## Primary Sources\n"
                "- Company Annual Report (SEC EDGAR 20-F / 10-K)\n"
            ),
            "facts": [
                {
                    "id": "F01",
                    "claim": "Total yearly sales across all plans",
                    "value": 15.0,
                    "unit": "$B",
                    "year": "2025",
                    "source": "Company Annual Report (SEC EDGAR)",
                    "source_url": "https://www.sec.gov/edgar/searchedgar/companysearch",
                    "verified": False,
                },
                {
                    "id": "F02",
                    "claim": "Paid subscription sales",
                    "value": 13.2,
                    "unit": "$B",
                    "year": "2025",
                    "source": "Company Annual Report (SEC EDGAR)",
                    "source_url": "https://www.sec.gov/edgar/searchedgar/companysearch",
                    "verified": False,
                },
                {
                    "id": "F03",
                    "claim": "Ad-supported sales",
                    "value": 1.8,
                    "unit": "$B",
                    "year": "2025",
                    "source": "Company Annual Report (SEC EDGAR)",
                    "source_url": "https://www.sec.gov/edgar/searchedgar/companysearch",
                    "verified": False,
                },
                {
                    "id": "F04",
                    "claim": "Share of sales paid out to rights holders",
                    "value": 70,
                    "unit": "%",
                    "year": "2025",
                    "source": "Company Annual Report (SEC EDGAR)",
                    "source_url": "https://www.sec.gov/edgar/searchedgar/companysearch",
                    "verified": False,
                },
                {
                    "id": "F05",
                    "claim": "Total active users worldwide",
                    "value": 640,
                    "unit": "M",
                    "year": "2025",
                    "source": "Company Annual Report (SEC EDGAR)",
                    "source_url": "https://www.sec.gov/edgar/searchedgar/companysearch",
                    "verified": False,
                },
                {
                    "id": "F06",
                    "claim": "Paying subscribers worldwide",
                    "value": 250,
                    "unit": "M",
                    "year": "2025",
                    "source": "Company Annual Report (SEC EDGAR)",
                    "source_url": "https://www.sec.gov/edgar/searchedgar/companysearch",
                    "verified": False,
                },
                {
                    "id": "F07",
                    "claim": "Yearly sales in 2023",
                    "value": 12.1,
                    "unit": "$B",
                    "year": "2023",
                    "source": "Company Annual Report (SEC EDGAR)",
                    "source_url": "https://www.sec.gov/edgar/searchedgar/companysearch",
                    "verified": False,
                },
                {
                    "id": "F08",
                    "claim": "Yearly sales in 2024",
                    "value": 13.6,
                    "unit": "$B",
                    "year": "2024",
                    "source": "Company Annual Report (SEC EDGAR)",
                    "source_url": "https://www.sec.gov/edgar/searchedgar/companysearch",
                    "verified": False,
                },
            ],
        }

    if step == "script":
        topic = _extract_field(prompt, "Topic", "How Demo Corp makes money")
        return {
            "title": topic if len(topic) <= 58 else topic[:55] + "...",
            "hook_style": "cost-breakdown",
            "structure": "mystery-reveal",
            "sections": [
                {
                    "id": "s01",
                    "name": "Hook",
                    "script": "Out of every ten dollars this company collects, seven dollars leave right away. So how does it survive?",
                },
                {
                    "id": "s02",
                    "name": "The Free Funnel",
                    "script": "First, the free plan pulls in hundreds of millions of people. Ads only bring in a small slice of cash. The real goal is turning free listeners into monthly payers.",
                },
                {
                    "id": "s03",
                    "name": "Where The Money Goes",
                    "script": "Paid plans bring in over thirteen billion dollars a year. That sounds huge at first glance. Yet roughly seventy percent goes straight to rights holders.",
                },
                {
                    "id": "s04",
                    "name": "The Scale Secret",
                    "script": "Here is the clever part of the model. Once the app is built, adding one more user costs very little. Small monthly price bumps flow straight to the bottom line.",
                },
                {
                    "id": "s05",
                    "name": "The Big Takeaway",
                    "script": "Great businesses do not always keep a huge slice of each sale. Sometimes they win by keeping millions of people paying every single month.",
                },
            ],
        }

    if step == "scenes":
        slug = _extract_field(prompt, "- Slug", "demo-topic")
        title = _extract_field(prompt, "- Title", "How Demo Corp Makes Money")
        return {
            "slug": slug,
            "format": "long",
            "title": title,
            "sections": [
                {"id": "s01", "name": "Hook", "script": "Out of every ten dollars this company collects, seven dollars leave right away. So how does it survive?", "audio": "audio/s01.m4a"},
                {"id": "s02", "name": "The Free Funnel", "script": "First, the free plan pulls in hundreds of millions of people. Ads only bring in a small slice of cash. The real goal is turning free listeners into monthly payers.", "audio": "audio/s02.m4a"},
                {"id": "s03", "name": "Where The Money Goes", "script": "Paid plans bring in over thirteen billion dollars a year. That sounds huge at first glance. Yet roughly seventy percent goes straight to rights holders.", "audio": "audio/s03.m4a"},
                {"id": "s04", "name": "The Scale Secret", "script": "Here is the clever part of the model. Once the app is built, adding one more user costs very little. Small monthly price bumps flow straight to the bottom line.", "audio": "audio/s04.m4a"},
                {"id": "s05", "name": "The Big Takeaway", "script": "Great businesses do not always keep a huge slice of each sale. Sometimes they win by keeping millions of people paying every single month.", "audio": "audio/s05.m4a"},
            ],
            "scenes": [
                {
                    "id": "sc001", "section": "s01",
                    "line": "Out of every ten dollars this company collects, seven dollars leave right away.",
                    "type": "mascot",
                    "assets": {"mascot": "mascot/pose_shocked.png", "background": "images/IMG01.png"},
                    "visual": "Cartoon cash bills flying out of a bright vault door",
                    "motion": "slide_in_left", "sfx": "whoosh", "transition": "auto", "short_candidate": True,
                },
                {
                    "id": "sc002", "section": "s01",
                    "line": "So how does it survive?",
                    "type": "title",
                    "text": "HOW DOES IT SURVIVE?",
                    "motion": "pop", "sfx": "pop", "transition": "cut", "short_candidate": True,
                },
                {
                    "id": "sc003", "section": "s02",
                    "line": "First, the free plan pulls in hundreds of millions of people.",
                    "type": "bignumber",
                    "number": {"value": 640, "prefix": "", "suffix": "M", "label": "Active users worldwide"},
                    "fact_ids": ["F05"],
                    "motion": "bounce", "sfx": "ding", "transition": "slide", "short_candidate": True,
                },
                {
                    "id": "sc004", "section": "s02",
                    "line": "Ads only bring in a small slice of cash.",
                    "type": "compare",
                    "compare": {
                        "title": "Yearly Sales Split",
                        "left": {"label": "Paid Plans", "value": 13.2, "unit": "$B"},
                        "right": {"label": "Ads", "value": 1.8, "unit": "$B"},
                    },
                    "fact_ids": ["F02", "F03"],
                    "motion": "slide_in_up", "sfx": "pop", "transition": "auto", "short_candidate": True,
                },
                {
                    "id": "sc005", "section": "s02",
                    "line": "The real goal is turning free listeners into monthly payers.",
                    "type": "image",
                    "assets": {"background": "images/IMG02.png"},
                    "visual": "Cartoon funnel turning free icons into gold subscription cards",
                    "motion": "kenburns_in", "sfx": "none", "transition": "auto", "short_candidate": False,
                },
                {
                    "id": "sc006", "section": "s03",
                    "line": "Paid plans bring in over thirteen billion dollars a year.",
                    "type": "chart",
                    "chart": {
                        "kind": "bar", "title": "Yearly Sales Growth",
                        "labels": ["2023", "2024", "2025"], "values": [12.1, 13.6, 15.0],
                        "unit": "$B", "source": "Company Annual Report (SEC EDGAR)",
                    },
                    "fact_ids": ["F01", "F07", "F08"],
                    "motion": "none", "sfx": "cash", "transition": "auto", "short_candidate": True,
                },
                {
                    "id": "sc007", "section": "s03",
                    "line": "That sounds huge at first glance.",
                    "type": "mascot",
                    "assets": {"mascot": "mascot/pose_thinking.png"},
                    "motion": "float", "sfx": "none", "transition": "cut", "short_candidate": False,
                },
                {
                    "id": "sc008", "section": "s03",
                    "line": "Yet roughly seventy percent goes straight to rights holders.",
                    "type": "chart",
                    "chart": {
                        "kind": "counter", "title": "Paid Out To Partners",
                        "value": 70, "prefix": "", "suffix": "%",
                        "source": "Company Annual Report (SEC EDGAR)",
                    },
                    "fact_ids": ["F04"],
                    "motion": "none", "sfx": "ding", "transition": "zoom", "short_candidate": True,
                },
                {
                    "id": "sc009", "section": "s04",
                    "line": "Here is the clever part of the model.",
                    "type": "mascot",
                    "assets": {"mascot": "mascot/pose_aha.png", "background": "images/IMG03.png"},
                    "visual": "Cartoon lightbulb above a glowing subscription calendar",
                    "motion": "slide_in_right", "sfx": "pop", "transition": "slide", "short_candidate": False,
                },
                {
                    "id": "sc010", "section": "s04",
                    "line": "Once the app is built, adding one more user costs very little.",
                    "type": "image",
                    "assets": {"background": "images/IMG04.png"},
                    "visual": "Cartoon server racks beaming music notes to millions of phones",
                    "motion": "pan_right", "sfx": "none", "transition": "auto", "short_candidate": False,
                },
                {
                    "id": "sc011", "section": "s04",
                    "line": "Small monthly price bumps flow straight to the bottom line.",
                    "type": "chart",
                    "chart": {
                        "kind": "line", "title": "Paying Subscribers",
                        "labels": ["2023", "2024", "2025"], "values": [210, 230, 250],
                        "unit": "M", "source": "Company Annual Report (SEC EDGAR)",
                    },
                    "fact_ids": ["F06"],
                    "motion": "none", "sfx": "cash", "transition": "auto", "short_candidate": False,
                },
                {
                    "id": "sc012", "section": "s05",
                    "line": "Great businesses do not always keep a huge slice of each sale.",
                    "type": "mascot",
                    "assets": {"mascot": "mascot/pose_smug.png"},
                    "motion": "bounce", "sfx": "whoosh", "transition": "auto", "short_candidate": False,
                },
                {
                    "id": "sc013", "section": "s05",
                    "line": "Sometimes they win by keeping millions of people paying every single month.",
                    "type": "title",
                    "text": "MILLIONS PAYING EVERY MONTH",
                    "motion": "pop", "sfx": "ding", "transition": "cut", "short_candidate": False,
                },
            ],
        }

    if step == "image_prompts":
        suffix = C.brand().get("image_style", {}).get("suffix", "flat 2D cartoon, not photorealistic, no real people")
        return {
            "prompts": [
                {
                    "filename": "IMG01.png",
                    "scene_ids": ["sc001"],
                    "is_cutout": False,
                    "aspect": "16:9",
                    "prompt": f"Cartoon green dollar bills flying out of an open navy vault door, {suffix}",
                },
                {
                    "filename": "IMG02.png",
                    "scene_ids": ["sc005"],
                    "is_cutout": False,
                    "aspect": "16:9",
                    "prompt": f"Large cartoon funnel turning simple white music icons into shiny gold membership cards, {suffix}",
                },
                {
                    "filename": "IMG03.png",
                    "scene_ids": ["sc009"],
                    "is_cutout": False,
                    "aspect": "16:9",
                    "prompt": f"Bright gold cartoon lightbulb glowing above a giant monthly calendar with checkmarks, {suffix}",
                },
                {
                    "filename": "IMG04.png",
                    "scene_ids": ["sc010"],
                    "is_cutout": False,
                    "aspect": "16:9",
                    "prompt": f"Clean cartoon server tower sending bright gold waves to dozens of floating smartphones, {suffix}",
                },
            ]
        }

    if step == "packaging":
        title = _extract_field(prompt, "- Title", "How This Company Makes Money")
        return {
            "titles": [
                title,
                "The Hidden Math Behind This $15B Business",
                "Why 70% of Its Money Vanishes Immediately",
                "How Tiny Monthly Fees Built a Giant",
                "Inside the Business Model Everyone Uses Daily",
            ],
            "thumbnails": [
                {
                    "id": "A",
                    "mascot_pose": "mascot/pose_shocked.png",
                    "object": "Stack of flying bills",
                    "text": "70% GONE?!",
                    "accent_color": "gold",
                    "use_logo": True,
                    "bg_prompt": "Simple navy cartoon vault background with bold gold rays",
                },
                {
                    "id": "B",
                    "mascot_pose": "mascot/pose_smug.png",
                    "object": "Gold subscription card",
                    "text": "THE $15B TRICK",
                    "accent_color": "green",
                    "use_logo": False,
                    "bg_prompt": "Simple navy cartoon stage with floating green coins",
                },
                {
                    "id": "C",
                    "mascot_pose": "mascot/pose_moneybag.png",
                    "object": "Giant monthly calendar",
                    "text": "HOW IT WORKS",
                    "accent_color": "gold",
                    "use_logo": False,
                    "bg_prompt": "Simple navy cartoon chart grid background",
                },
            ],
            "chapters": [
                {"section": "s01", "title": "The 70% Payout Mystery"},
                {"section": "s02", "title": "How The Free Funnel Works"},
                {"section": "s03", "title": "Where The Money Actually Goes"},
                {"section": "s04", "title": "The Scale Secret"},
                {"section": "s05", "title": "The Big Takeaway"},
            ],
            "description": (
                "Ever wondered how a company that pays out 70% of its cash still grows into a multi-billion-dollar giant? "
                "In this breakdown, we open the public filings and follow every dollar in plain English.\n\n"
                "Subscribe to Behind the Billions for weekly business breakdowns told with clear data."
            ),
            "tags": ["business breakdown", "how companies make money", "economics", "behind the billions", "business model"],
        }

    if step == "rewrite_plain":
        sid = _extract_field(prompt, "- ID", "s01")
        return {
            "id": sid,
            "script": "Here is the simple version. Each sentence is short and easy to follow. Anyone can read this out loud.",
        }

    if step == "shorts_pick":
        return {
            "shorts": [
                {
                    "id": "short1",
                    "title": "Where 70% Of The Money Goes",
                    "scene_ids": ["sc001", "sc002", "sc003", "sc004"],
                    "hook_text": "70% LEAVES RIGHT AWAY",
                    "end_card_text": "Full breakdown on the channel",
                    "caption": "Most of the cash leaves before the company keeps a dime.",
                    "hashtags": ["#business", "#economics", "#behindthebillions"],
                },
                {
                    "id": "short2",
                    "title": "The Free Funnel Secret",
                    "scene_ids": ["sc003", "sc004", "sc005", "sc006"],
                    "hook_text": "WHY FREE PLANS WIN",
                    "end_card_text": "Full breakdown on the channel",
                    "caption": "Free users are not the profit — they are the funnel.",
                    "hashtags": ["#businessmodel", "#money", "#behindthebillions"],
                },
                {
                    "id": "short3",
                    "title": "How Scale Creates Profit",
                    "scene_ids": ["sc008", "sc009", "sc010", "sc011"],
                    "hook_text": "THE SCALE SECRET",
                    "end_card_text": "Full breakdown on the channel",
                    "caption": "Adding one more digital user costs almost nothing.",
                    "hashtags": ["#techbusiness", "#economics", "#behindthebillions"],
                },
            ]
        }

    if step == "daily_facts":
        return {
            "facts": [
                {
                    "company": "Costco",
                    "headline": "50% of profit comes from cards",
                    "fact": "More than half of Costco's operating profit comes from membership fees, not store markups.",
                    "explanation": "Cheap prices pull shoppers in, while yearly cards lock in steady profit.",
                    "source": "Costco FY2026 10-K (SEC EDGAR)",
                    "source_url": "https://www.sec.gov/edgar/searchedgar/companysearch",
                    "verified": False,
                },
                {
                    "company": "McDonald's",
                    "headline": "Real estate beats burgers",
                    "fact": "McDonald's earns billions in rent and franchise fees from restaurant operators every year.",
                    "explanation": "Owning the land under busy stores creates steady rent even when food costs jump.",
                    "source": "McDonald's Annual Report (SEC EDGAR)",
                    "source_url": "https://www.sec.gov/edgar/searchedgar/companysearch",
                    "verified": False,
                },
                {
                    "company": "Ryanair",
                    "headline": "Extras pay for cheap seats",
                    "fact": "Roughly a third of Ryanair's sales come from bags, seats, and onboard extras rather than base fares.",
                    "explanation": "Low headline fares fill planes while add-on fees drive the real profit.",
                    "source": "Ryanair Annual Report",
                    "source_url": "https://investor.ryanair.com/",
                    "verified": False,
                },
            ]
        }

    return {"ok": True}


def get_client(dry_run: bool = False, model: str | None = None) -> GeminiClient | DryRunClient:
    if dry_run:
        return DryRunClient(model=model)
    return GeminiClient(model=model)
