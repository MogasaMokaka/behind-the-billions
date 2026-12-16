# Behind the Billions — Video Pipeline

Automated 2D explainer video pipeline for **Behind the Billions** (YouTube 16:9 + YouTube Shorts / TikTok 9:16 + daily Telegram channel).

## Quick Start

```powershell
# 1. Check environment health (offline dry-run, or omit --dry-run to test live Gemini + Telegram keys)
.\.venv\Scripts\python.exe -m btb doctor --dry-run

# 2. Start the Telegram control-panel bot (auto-restarts on crash)
.\run_bot.ps1
```

## Full Weekly Workflow (Jaqcus — Plain Steps)

1. **Research & Claude Script (Standard Flow)**
   - Run Deep Research in Gemini Pro, export `.md`/`.docx`, and import via `/import <slug>` (or `python -m btb research-import <slug> <file>`).
   - Ask Claude to write `projects/<slug>/script_claude_v1.md` (and `FACT_CHECK.md`).
   - Send `/usescript <slug>` (or `python -m btb script-import <slug>`) — this loads Claude's script without rewriting it, generates `RECORD_ME.md`, scenes, `image_prompts.md`, and `packaging.json`. (Tap **⚡ Use Gemini backup script** if Claude isn't available.)
2. **Verify numbers & approve the script**
   - Review each section and tap **✅ Verified** or **✏️ Needs fix** on every fact from primary filings (SEC EDGAR / annual reports / World Bank).
   - Tap **✅ Approve script** (or **🔄 Regenerate script**).
3. **Generate cartoon images**
   - Copy the numbered prompts from `image_prompts.md` into the Gemini app.
   - Send the images back to the bot **as Files** named `IMG01.png`, `IMG02.png`… (or put `IMG01` in the caption).
   - Existing mascot poses in `assets/mascot/` are reused automatically. Use `/skipimages` to render missing ones as branded placeholders.
4. **Record your real voice (section by section)**
   - Read each section sent by the bot and upload it **as a File** (`s01.m4a`, `s02.m4a`…, under 20 MB).
   - The pipeline cleans your audio (80 Hz high-pass, noise reduction, compression), aligns script words with `faster-whisper` (captions always use exact script text), and flags any mismatched line (< 0.8 match ratio) so you can re-record just that section or accept it.
5. **Render long video, Shorts & thumbnails**
   - The bot renders your 1080p 30 fps video (-14 LUFS audio, 1-line burned-in captions + `.srt`) and sends a compressed preview (< 50 MB) plus titles and description.
   - Tap **🎬 Make Shorts** to generate 3–4 vertical 1080x1920 Shorts (30–45 s, gold word-highlight captions, hook banner, pointing-mascot end card, and `shorts_posting.md`).
   - Tap **🖼️ Make Thumbnails** to generate 3 variants (`thumb_A/B/C.png`) + a phone-size contact sheet (`thumbs_small.png`).
6. **Upload to YouTube Studio & publish**
   - Upload the full-quality 1080p video from `projects/<slug>/out/` and run **A/B test titles & thumbnails** on YouTube Studio desktop.
   - Upload the Shorts and set each Short's **Related Video** link to the main long video.
   - Send `/published <slug> <youtube_url>` to log it in `data/tracking.csv`, back up the project to `BACKUP_DIR`, and post the announcement to the public Telegram channel.
7. **Track weekly progress & clean caches**
   - Use `/buffer` (or `python -m btb buffer`) to keep 3 finished videos ready.
   - Use `/track <slug>` to enter YouTube Studio metrics; run `python -m btb stats` to track progress toward **1,000 subs + 8,000 watch hours**.
   - Use `/clean <slug>` (or `python -m btb clean <slug>`) to delete `build/` caches for published projects.

## CLI Reference

```powershell
# Health & monitoring
python -m btb doctor [--dry-run]
python -m btb buffer
python -m btb stats

# Gemini text layer
python -m btb topics [--dry-run]
python -m btb make <slug> "<topic>" [--dry-run]
python -m btb facts <slug> [--verify F01]

# Rendering, Shorts & Thumbnails
python -m btb render <slug> [--preview] [--dry-run]
python -m btb pilot <slug> [--preview] [--force-tts] [--dry-run]
python -m btb shorts <slug> [--preview] [--dry-run]
python -m btb thumbs <slug>

# Full resumable pipeline, publishing & cleanup
python -m btb run <slug> [--topic "..."] [--force] [--preview] [--dry-run]
python -m btb published <slug> <youtube_url> [--dry-run]
python -m btb clean <slug> [--yes]

# Telegram control bot & daily channel
python -m btb bot [--dry-run] [--ping]
python -m btb channel build-bank
python -m btb channel post [--dry-run] [--count 3]
```

## Content & Monetization Guardrails
- **Business education only:** Strictly explains how companies make money from primary filings (SEC EDGAR, annual reports, World Bank) — never investment or stock advice.
- **Real voice for published videos:** `edge-tts` is for fast offline pilots/previews only.
- **Anti-slideshow variety:** Hooks, scene types, and chart types (`bar`, `line`, `counter`, `bar_race`) vary across episodes.
- **Secrets stay local:** `.env` is never committed (see `.env.example`).
