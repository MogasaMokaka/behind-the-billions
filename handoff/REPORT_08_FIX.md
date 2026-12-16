# REPORT — PHASE_08_FIX (Phone-Only Pipeline Polish & Case #003 Cloud Run)

**Status:** Complete & live-verified in the cloud. Stopped after Case #003 (`ryanair-ep3`) preview + logo + FLUX image sheet delivery, waiting for Jaqcus's phone approval.

## 1. Diagnosis (Step 1 — Read-Only Check)
1. **No `push` trigger workflow:** `.github/workflows/` only had `daily_channel.yml`, `episode.yml`, and `release_poster.yml` (only `schedule`, `repository_dispatch`, `workflow_dispatch`), so commits pushed by Claude did not automatically trigger builds or send research prompts.
2. **Cloud `build` was preview-only:** `btb/cloud/runner.py` rendered a preview directly without running `script_import.import_claude_script(...)`, applying `FACT_CHECK.md` `Approved:` lines, preserving Claude's `scenes.json`, generating `GEMINI_IMAGE_PACK.md`, sending a 30-frame contact sheet, fetching the company logo, or auto-starting FLUX `autoimages`. (Also, `autoimages` imported a nonexistent `btb.images.flux` module instead of `btb.images_auto.run_auto_images`.)
3. **Cloud `research` `facts.json` shape:** `runner.py` saved `{"slug", "facts"}` without `"topic"`, whereas `script_import` and `ryanair-ep3/facts.json` expect `{"slug", "topic", "facts": [...]}`.
4. **Stale `/status` Ready buffer (`1/3` instead of `2/3`):** `cloud/worker/src/index.ts` read a cached D1 `buffer_count` last written by the PC worker before Case #002 (Spotify) finished.
5. **Release packs & `/uploads`:** Both `release/costco-ep1/` and `release/spotify-ep2/` (`post.md`, `teaser.mp4`, `thumb.jpg`) already existed and were listed in `release/schedule.yaml` with `status: waiting_url`, so `/uploads` lists both.

## 2. What Was Changed (Plain Words)
- **Step 2 — Push triggers (`.github/workflows/claude_push.yml` & `btb/cloud/push_trigger.py`):**
  - Added `claude_push.yml` triggered on `push` to `main` (never on forks, ignores `[skip ci]` / `[ci skip]`, minimal `permissions: contents: read`) for:
    - `research/*/PROMPT_deep_research.md` → sends the `.md` file as a Telegram document (`"📚 New research prompt: paste into Gemini Deep Research, then Export to Docs"`).
    - `projects/*/CASE.yaml` → runs `newcase` (creates `project.json` + Drive `Work/<slug>/` & `Inbox/<slug>/`).
    - `projects/*/script_claude_v*.md`, `FACT_CHECK.md`, `scenes.json` → sends `"✍️ Claude pushed Case #00N files → building preview"` to Telegram and dispatches cloud `build` via the Worker's new `POST /pc/dispatch` endpoint (same path as `/build`).
- **Step 3 — Smarter cloud `build`, `research` shape, `autoimages` & logo (`btb/cloud/runner.py` & `.github/workflows/episode.yml`):**
  - Fixed `research` to save `{"slug", "topic", "facts": [...]}`.
  - Added `prepare_build_project(slug)`: imports `script_claude_v*.md` (`run_chain=False`) and applies `FACT_CHECK.md` approvals; keeps existing `scenes.json` untouched if Claude wrote it (only runs scenes→imageprompts→package when missing); generates `GEMINI_IMAGE_PACK.md` if missing.
  - Upgraded cloud `build` to render the 720p preview, build & send a 30-frame contact sheet + 60s clip to Telegram, fetch the official company logo from Wikidata/Commons + send Approve/Reject buttons, and automatically run `btb.images_auto.run_auto_images` (18 FLUX images via Worker AI + contact sheet with ✅ / 🔁 buttons).
  - Added cloud `callback` handling (`logo_ok:`, `logo_no:`, `flux_use_all:`) and expanded `.github/workflows/episode.yml`'s `[skip ci]` commit step to include `script.json`, `script.md`, `RECORD_ME.md`, `facts.json`, `image_prompts.md`, `GEMINI_IMAGE_PACK.md`, and `assets/logo_source.json`.
- **Step 4 — Live Ready buffer counter (`cloud/worker/src/index.ts` & `btb/cloud/runner.py`):**
  - Updated Cloudflare Worker (`btb-bot`, deployed live as version `ed9199eb`) so `/status` dynamically counts `waiting_url` episodes from `release/schedule.yaml` (and updates D1 `buffer_count`), showing **`2/3`** (Costco + Spotify) even with the PC off. Added `count_ready_buffer()` in `btb/cloud/runner.py` checking Drive `Review/` + `release/schedule.yaml`.

## 3. Step 5 — Live Cloud Build for Case #003 (`ryanair-ep3`)
- **Workflow run:** `#49820043016` — **PASSED in 42m 19s** (`ubuntu-latest`, $0).
- **Results:**
  - `imported=True`, `kept_scenes=True`, `approved_facts=44`
  - 720p preview rendered (`490.33s`, `-14.18 LUFS`), uploaded to `Drive/Work/ryanair-ep3/`, and 30-frame contact sheet + 60s preview clip sent to Telegram.
  - Official Ryanair logo fetched from Wikidata (`Q170614`, `Ryanair wordmark.svg`, Public domain) and sent to Telegram with Approve/Reject buttons (`approved: false` until Jaqcus taps).
  - All **18 FLUX images** generated (`~2,295 neurons`), uploaded to `Drive/Work/ryanair-ep3/images_flux/`, and contact sheet with ✅ / 🔁 buttons sent to Telegram.
  - Cloud bot auto-committed `projects/ryanair-ep3/GEMINI_IMAGE_PACK.md` and `projects/ryanair-ep3/assets/logo_source.json` with `[skip ci]` (`987b0cc`).

## 4. Tests
- Added `tests/test_phase08_fix.py` covering push trigger path filters & `[skip ci]`, `prepare_build_project` preserving existing `scenes.json` + applying `FACT_CHECK.md` approvals, and Ready buffer count (`>= 2`).
- Full suite: `pytest -q` → **137 passed, 0 failed** (100% green).
