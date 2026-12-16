# Claude's review of Queue A + B (16 Dec 2026)

Verdict: solid build. Architecture, tests, safe-zones, plain-language checker, verified-only channel and the education disclaimer are all good. Fix the items below (all in `PHASE_POLISH.md`) before Episode 1.

## High — fix before Episode 1
1. **Final render can silently use the TTS voice.** `render/pipeline.py` falls back to edge-tts whenever section audio is missing (`use_tts=True` default). One missing `s04.m4a` = AI voice in a published video (monetization risk). → Final (non-preview) renders must refuse TTS unless `--allow-tts`; the bot must never offer a TTS final.
2. **Unverified facts can reach the screen.** The bot lets Jaqcus tick facts, but nothing blocks a final render or packaging when facts are unverified. → Scenes now carry `fact_ids`; final render + `package` + `/published` refuse if any referenced fact is unverified (override flag for emergencies, logged).
3. **Scripts only see a 3–5 sentence summary** (`run_script` passes `research_meta.summary`, or 1,500 chars). This is the biggest quality + "inauthentic/generic" risk: thin research → generic scripts. → Pass the full research notes (Deep Research import) as `{research_notes}`.
4. **Episodes will drift into one template.** Same hook style / structure every week is exactly what the July 2026 "repetitive content" review catches. → Track `hook_style` + `structure` per project and feed the last 4 into `{recent_hook_styles}` (topics + script).
5. **Git conflict trap.** The daily GitHub Action commits `data/facts_bank.json` to `main` every day; local commits/pushes from the PC will be rejected or conflict. → Local code that commits must `git pull --rebase` first; the workflow must `git pull --rebase` before push and use a `concurrency` group.
6. **Shorts captions overlap visuals** (Jaqcus flagged). → Dedicated caption band (see polish step 3).

## Medium
7. Chart source text sits just above the 1-line caption: reserve a bottom caption band in long-form (source line ≥ 24 px above the caption box) and add a test.
8. `pose_shocked.png` halo: rembg needs alpha matting + 1–2 px edge erosion + white-fringe removal for all cutouts (fixes it everywhere, not just one pose).
9. Description: add **chapters** automatically from section timings (YouTube rewards them; viewers use them). Exclude weak-source URLs from the Sources list.
10. Hybrid image workload: scenes prompt now caps distinct images at 20 per episode and reuses them with motion.
11. `BACKUP_DIR` (decision below).

## Low / confirmations
- `daily_channel.yml` is already light (no whisper/rembg) — keep; add pip cache, `timeout-minutes: 5`, concurrency, rebase-before-push. Gemini client imports `google-genai` lazily, so CI is fine without it.
- 30 fps: keep. Already configurable in `config/brand.yaml`.
- Music: only YouTube Audio Library tracks that need no attribution; log track name per episode in `projects/<slug>/music.txt`.
- Synthetic-media disclosure: not required for our flat cartoon style; when Phase 08 uploads via API, set `status.containsSyntheticMedia: false` and `paidProductPlacementDetails.hasPaidProductPlacement: false`.
- Company logos in thumbnails = nominative/editorial use: unaltered official logo, small, secondary, no implied endorsement, Jaqcus supplies the file (never auto-download).

## BACKUP_DIR decision
Two triggers, both to Google Drive for Desktop (`BACKUP_DIR`), code/.venv/.git never copied:
- **After every final render** → `BACKUP_DIR/Review/<slug>/` (video, Shorts, thumbnails, srt, packaging.json). This is also the Phase 08 review inbox, so we build it once.
- **On `/published`** → move to `BACKUP_DIR/Published/<slug>/` + raw sources (script.md, facts.json, research.md, audio/, images/).

## Prompts
Final versions are in `handoff/prompts_v1/` (9 files). New placeholders: `{research_notes}` and `{recent_hook_styles}` (script), `{recent_hook_styles}` (topics). New optional output fields: `structure` (script), `fact_ids` (scenes), `use_logo` + `chapters` (packaging). agy wires these in polish step 1, then copies the files into `prompts/`.
