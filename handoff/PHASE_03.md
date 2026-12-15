# PHASE 03 — Gemini text layer (topics, research, script, scene list, image prompts, packaging)

**Read `PROJECT_BRIEF.md` first.** Full permission to run every step yourself without asking. Fix anything else you find broken and list every change in plain words in your report.

## Goal
From a topic, generate everything text-based: research notes with sources, a spoken-style script in sections, the scene list, a numbered image-prompt list for Jaqcus, titles, thumbnail ideas and a description. Uses the **free tier** of the Gemini API (text models only, no billing).

## Tasks
1. **Client** (`btb/gemini/client.py`) with `google-genai`: reads `GEMINI_API_KEY` and `GEMINI_TEXT_MODEL` from `.env`. If `GEMINI_TEXT_MODEL` is empty, list the models the key can use, pick a current free-tier text model, write it into `.env`, and report which one. Retries with backoff on 429/5xx, respects rate limits, logs token use. All outputs requested as **JSON** and validated; on invalid JSON, retry once with the error message.
2. **Prompt templates** in `prompts/` as `.md` files with `{placeholders}`: `topics.md`, `research.md`, `script.md`, `scenes.md`, `image_prompts.md`, `packaging.md`, `shorts_pick.md`. Write solid first versions marked `DRAFT — Claude will replace`. Code must load templates from files (no prompts hard-coded in Python) so Claude can swap them without code changes.
3. **Steps** (each a CLI command, each writes into `projects/<slug>/`):
   - `topics` → `topics.json`: 5 ideas fitting the brand (series: "How X makes money", "Why X is failing", "The real cost of X"), each with a working title, hook and why people would click.
   - `research <slug> "<topic>"` → `research.md` + `facts.json` (every number: value, unit, year, source URL, `verified: false`). Use Google Search grounding **only if** the free tier allows it for the chosen model; otherwise mark all facts `UNVERIFIED`.
   - `script <slug>` → sections (Hook ≤ 8 s spoken, then 5–8 sections, ~1,500–2,000 words total), spoken style, short sentences, no tongue-twisters; also `script.md` for reading.
   - `scenes <slug>` → `scenes.json` matching brief section 8: a new scene every 3–5 s of speech, scene types alternate, charts filled from `facts.json`, 4–6 lines marked `short_candidate`.
   - `imageprompts <slug>` → `image_prompts.md`: numbered `IMG01…`, each prompt ends with the fixed style suffix from `config/brand.yaml` (flat 2D cartoon, thick outlines, brand colours, plain background for cutouts, **not photorealistic, no real people**). Reuse mascot poses from `assets/mascot/` instead of asking for new mascot images where possible.
   - `package <slug>` → `packaging.json`: 5 title options, 3 thumbnail concepts (mascot pose + object + 2–4 words), description with a sources list built from `facts.json`, tags.
   - `make <slug> "<topic>"` → runs research → script → scenes → imageprompts → package in order.
4. **Plain-language checker** (`btb/gemini/plain.py`, uses `textstat`): applies brief section 7b to every script and on-screen text. Flags sentences over 20 words, words from `config/jargon.yaml` (jargon → plain replacement list, seed it with the brief's examples plus common finance terms) used without explanation, and a Flesch reading ease below 60. Flagged sections are sent back to Gemini once with the exact problems to rewrite; anything still failing is shown to Jaqcus marked ⚠️. `script.md` gets a small readability summary at the top.
5. **Fact check helper**: `facts <slug>` prints all numbers with their sources and verified flags, and `facts <slug> --verify FACT_ID` marks one as verified.
5. **Dry-run**: `--dry-run` uses a fake client returning fixture JSON (no API calls) so the whole chain can be tested offline.
6. **Tests**: JSON validation tests, template loading, dry-run `make` end-to-end producing a valid `scenes.json` that the Phase 01 validator accepts.

## Gate
- `pytest` passes; `make demo-topic "How Spotify makes money" --dry-run` works end to end.
- If `GEMINI_API_KEY` is set: one real `make` run on "How Costco makes money" succeeds and the result renders with `python -m btb render <slug> --preview --dry-run`. If the key is missing, skip the real run and list it under "Needs Jaqcus".
- Fix all errors, commit + push, write `handoff/REPORT_03.md`, continue to Phase 04.
