# REPORT 03 — Gemini text layer (topics, research, script, scene list, image prompts, packaging)

## 1. Summary
Phase 03 is complete. The `google-genai` text client (`btb/gemini/client.py`), dynamic prompt template loader (`btb/gemini/prompts.py`), plain-language readability & jargon checker (`btb/gemini/plain.py`), all 8 CLI commands (`topics`, `research`, `script`, `scenes`, `imageprompts`, `package`, `make`, `facts`), and 9 draft prompt templates in `prompts/` are built, tested (51/51 passing), and verified on both offline `--dry-run` and a live `gemini-3.5-flash-lite` run for "How Costco makes money" (`projects/costco-gemini-test/`).

## 2. What was built
- **Gemini client + dry-run fixtures**: [btb/gemini/client.py](btb/gemini/client.py) — reads `GEMINI_API_KEY` and `GEMINI_TEXT_MODEL` from `.env` (defaults to `gemini-3.5-flash-lite`, blocks deprecated `gemini-2.5-flash`), auto-discovers and saves a working free-tier text model if `GEMINI_TEXT_MODEL` is blank without touching other `.env` keys, retries with exponential backoff on 429/5xx (up to 6 attempts), logs token usage, requests strict JSON with 1 validation-error retry, gracefully falls back when free-tier Google Search grounding is unavailable, and includes an offline `DryRunClient`.
- **Prompt templates** (`DRAFT — Claude will replace`):
  - [prompts/topics.md](prompts/topics.md)
  - [prompts/research.md](prompts/research.md)
  - [prompts/script.md](prompts/script.md)
  - [prompts/scenes.md](prompts/scenes.md)
  - [prompts/image_prompts.md](prompts/image_prompts.md)
  - [prompts/packaging.md](prompts/packaging.md)
  - [prompts/shorts_pick.md](prompts/shorts_pick.md)
  - [prompts/rewrite_plain.md](prompts/rewrite_plain.md)
  - [prompts/daily_facts.md](prompts/daily_facts.md)
  - All templates enforce **Section 5 YouTube Monetization & Inauthentic Content Guardrails** (strictly business education from primary filings, never investment/stock advice; varied hook styles, scene types, and chart types to avoid repetitive slideshow flags; 2D flat cartoon only, no photorealistic people) and **Brief Section 7b** plain-language rules.
- **Template loader**: [btb/gemini/prompts.py](btb/gemini/prompts.py) — regex `{placeholder}` substitution so literal JSON braces in prompt templates never break formatting.
- **Plain-language checker**: [btb/gemini/plain.py](btb/gemini/plain.py) + [config/jargon.yaml](config/jargon.yaml) — checks sentences > 20 words, unexplained finance jargon (seeded with 45+ common terms), and Flesch Reading Ease < 60 (`textstat` with offline `pyphen` fallback so it never tries to download NLTK `cmudict` or spam stderr). Flagged sections are sent back to Gemini once to rewrite; anything still failing is marked `⚠️` in `script.md` alongside a readability summary at the top.
- **Pipeline steps & CLI**: [btb/gemini/steps.py](btb/gemini/steps.py) and [btb/cli.py](btb/cli.py) — `topics`, `research`, `script`, `scenes`, `imageprompts`, `package`, `make`, and `facts [--verify FACT_ID]`.
- **Config & deps**: Added `image_style.suffix` / `cutout_suffix` to [config/brand.yaml](config/brand.yaml), updated [.env.example](.env.example) to reference `gemini-3.5-flash-lite`, installed `textstat==0.7.13` and pinned it in [requirements.txt](requirements.txt).
- **Tests**: [tests/test_phase03.py](tests/test_phase03.py) — 7 new tests covering template loading/rendering, Section 5 guardrails, JSON fence/error parsing, blocked `gemini-2.5-flash` avoidance, plain-language flagging, offline `make` end-to-end + Phase 01 `scenes.json` validation + fact verification, and `topics --dry-run`.

## 3. Every change in plain words
- Installed `textstat==0.7.13` into `.venv` and pinned it in `requirements.txt`.
- Built `btb/gemini/client.py` around `google-genai`, reading `GEMINI_TEXT_MODEL` from `.env` (defaulting to `gemini-3.5-flash-lite`). During live testing, free-tier Google Search grounding returned `429 RESOURCE_EXHAUSTED`, so I updated the grounding fallback to treat `429`/`quota` as "grounding unavailable on free tier" and immediately retry ungrounded (marking facts `UNVERIFIED` as specified). Also bumped transient 503 retries from 4 to 6 so brief high-demand spikes recover cleanly.
- Fixed an offline quirk in `btb/gemini/plain.py` where `textstat` tried to download NLTK's `cmudict` over the network on first run (printing stderr noise and falling back when offline). It now uses `textstat` if `cmudict` is cached locally and otherwise computes the exact Flesch Reading Ease formula with offline `pyphen` syllable counts.
- Added all 8 Phase 03 CLI subcommands to `btb/cli.py` and wired `packaging.json` to automatically append a `Sources:` block from `facts.json` plus a short educational-only disclaimer.
- Verified a full live run (`projects/costco-gemini-test/`) on `gemini-3.5-flash-lite` producing `research.md`, `facts.json` (8 facts), `script.json` + `script.md` (7 sections, 0 flagged), `scenes.json` (27 scenes, passed Phase 01 validator), `image_prompts.md`, and `packaging.json` (5 titles, 3 thumbnails).

## 4. Tests and dry-runs run + results
- `.venv\Scripts\python -m pytest -q`: **PASS (51 passed)** — all Phase 00–03 tests.
- `.venv\Scripts\python -m btb make demo-topic "How Spotify makes money" --dry-run` + `render demo-topic --preview --dry-run`: **PASS** (8 facts, 5 sections, 13 scenes, 5 titles, valid `plan.json`).
- Live Gemini run on `costco-gemini-test` ("How Costco makes money") using `gemini-3.5-flash-lite`: **PASS** (8 facts, 7 sections, 27 scenes validated OK, `image_prompts.md` + `packaging.json` saved).
- `.venv\Scripts\python -m btb render costco-gemini-test --preview --dry-run`: **PASS** (27 scenes, ~148.8s, valid `plan.json`).

## 5. Needs Jaqcus
- None blocking for Phase 03 (`GEMINI_API_KEY` and `GEMINI_TEXT_MODEL=gemini-3.5-flash-lite` are already configured and verified).
- Claude can review and replace any `prompts/*.md` drafts (`DRAFT — Claude will replace`) whenever ready — no Python changes needed.

## 6. Known issues / ideas for next phase
- `gemini-3.5-flash-lite` occasionally returns temporary `503 UNAVAILABLE` during peak traffic; the 6-attempt exponential backoff recovered automatically on all steps.
- Free-tier Google Search grounding is quota-limited (returns 429), so `research` falls back to ungrounded generation and marks all facts `UNVERIFIED` for human verification (matching the brief's rule).
