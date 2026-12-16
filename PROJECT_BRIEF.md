# Behind the Billions — Project Brief

> Read this file fully before starting any phase. It is the single source of truth.
> Planner: Claude (writes all prompts, reviews reports). Builder: agy. Owner: Jaqcus.

## 1. What we are building

A YouTube + TikTok channel called **Behind the Billions** that explains how companies make money
(business breakdowns), plus some economics and tech stories, told with data.

This repo is the **video pipeline**: it turns a topic into a finished 10–15 minute 16:9 video,
3–4 vertical Shorts, captions, thumbnails, titles and a description. Jaqcus uploads by hand.

**Hybrid mode (current standard workflow):**
- **Research & Script:** Gemini Pro Deep Research export (`/import <slug>` / `btb research-import`) → **Claude writes the script** (`projects/<slug>/script_claude_vN.md` + `FACT_CHECK.md`) → `/usescript <slug>` (`btb script-import`) builds scenes, image prompts, packaging, and `RECORD_ME.md`. (Gemini `script` remains available as a backup when Claude isn't available.)
- Automated: topic ideas, scene list, charts, rendering, audio cleanup,
  captions, Shorts, thumbnails layout, official logo fetch, titles, descriptions.
- Jaqcus does: picks topic, exports Deep Research, ticks facts, records real voice (per section), generates cartoon images in the
  Gemini app from `image_prompts.md`, approves logo, watches the final video, uploads.
- Telegram bot = Jaqcus's control panel.

## 2. Machine and environment

- Windows PC, PowerShell. Project root: `C:\Users\mokaka\behind-the billions` (path has a SPACE — always quote paths).
- Use a venv at `.venv`. Install with `.venv\Scripts\python -m pip install ...` (calling pip.exe directly has failed on this PC before).
- GitHub CLI (`gh`) is installed. Repos are always **private**.
- ffmpeg must be on PATH (install via `winget install Gyan.FFmpeg` if missing).
- Secrets only in `.env` (never committed). `.env.example` is committed.

## 3. Brand and style (do not drift)

- Style: **flat 2D cartoon**, thick outlines, simple shapes, no gradients, **never photorealistic**.
- Mascot: a flat 2D **detective** (trench coat, hat, big magnifying glass, slightly smug face).
- Colours (config/brand.yaml):
  - navy background `#0B1F3A`
  - white `#FFFFFF`
  - profit green `#22C55E`
  - loss red `#EF4444`
  - accent gold `#F5B700`
- Fonts (OFL, download from the google/fonts GitHub repo): **Montserrat ExtraBold** (titles, captions, big numbers), **Inter** (chart labels).
- Long video: 1920x1080, 30 fps. Shorts: 1080x1920, 30 fps. Thumbnails: 1280x720.

## 3b. Brand identity: the detective (locked)

The detective mascot IS the brand. He appears everywhere, always looks the same, and is never replaced by another character.

- **Look (locked):** use only the approved art in `assets/mascot/` (`sheet_reference.png` is the master). Navy trench coat + hat, gold hat band and buttons, gold magnifying glass, **dark navy necktie**. Never recolour, redraw in another style, or generate new versions of him with AI tools outside the approved pose set. New poses are made only from the reference sheet and approved by Jaqcus before use.
- **Name:** stored in `config/brand.yaml` → `mascot.name` (decided by Jaqcus; used in scripts, end screens and channel posts).
- **Every long video:**
  - opens with the **case-file intro**: a 2–3 s sting after the hook: detective + "CASE #NNN" stamp + episode title (episode number auto-increments from the tracking sheet)
  - detective on screen in at least 1 scene per section (≥ 25% of scenes overall), pose matched to the line
  - **no burned-in watermark** in videos (`watermark.enabled: false`; YouTube Studio adds the channel watermark)
  - ends with the **"Case closed" outro**: detective + stamp + next-episode tease, 5–8 s, matches YouTube end-screen layout (space for 1 video + subscribe element)
- **Every Short:** detective in the first 2 seconds (hook pill corner) and the end card.
- **Every thumbnail:** detective is the largest element. Never a thumbnail without him.
- **Telegram channel cards + channel avatar/banner:** detective badge.
- **Voice of the brand:** curious, fair, a little playful. "Let's follow the money." "Case closed."
- **Signature lines (use, don't overuse):** opener after the hook "Let's investigate." / outro "Case closed." Max once each per video.

## 4. Quality rules (the video must not look like a slideshow)

- Something changes on screen every **3–5 seconds**.
- **Layers**: background, props, mascot are separate. Mascot images get background-removed (rembg) and animate on their own (slide in, bounce, pop, point).
- Motion presets: `slide_in_left/right/up`, `pop`, `bounce`, `kenburns_in/out`, `pan_left/right`, `shake`, `float`.
- Scene types alternate: mascot scene, illustrated scene, animated chart, big-number card, map/compare card, title card.
- Animated charts: bars grow, lines draw, numbers count up, in brand colours, with a small source line.
- Sound effects on cuts and reveals (whoosh, pop, ding, cash). Background music ducked under the voice.
- Hook lands in the **first 8 seconds**.

## 5. Captions (very important)

- Caption **text always comes from the script**, never from speech recognition. Jaqcus's spoken English may differ.
- faster-whisper is used **only for timing** (word timestamps). Script words are aligned to the heard words; unmatched words get interpolated timings.
- Any script line whose match ratio is below 0.8 is flagged as a mismatch ("line 14 doesn't match, re-record?").
- Long video: **1 line**, bottom, max ~42 chars, white with black outline/shadow on a soft dark backing; the **word being spoken is highlighted in gold `#F5B700`** (karaoke style, **no underline**, no bar/line under words), line layout fixed so nothing jitters, shifting away from Detective Buck by ≥ 40 px so captions never overlap him. Also export a `.srt` from script text.
- Shorts: 2–4 words at a time, big, current word highlighted in accent gold, placed in the dedicated 66–78% caption band below the 18–62% visual band (away from TikTok/Shorts UI at the bottom and right).

## 6. Audio

- Jaqcus records each script **section** separately (M4A or MP3, under 20 MB) and sends it via Telegram as a file.
- Cleanup per section: high-pass ~80 Hz, noise reduction, gentle compression, then join in order.
- Final mix loudness about **-14 LUFS** integrated. Music ducked (sidechain) under the voice.
- SFX: synthesize simple licence-free defaults with numpy (whoosh, pop, ding, cash) into `assets/sfx/`. Jaqcus may drop better ones in later.
- Music: optional, from `assets/music/` (Jaqcus adds tracks from Flow Music / YouTube Audio Library). If empty, render without music.

## 7. Content and safety rules

- English only. Audience: US/UK.
- No stock footage (reused-content risk). Visuals = our charts + AI cartoon images + rare Flow clips.
- No photorealistic images, no realistic depictions of real people (CEOs etc.).
- Company logos: downloaded automatically from Wikidata/Wikimedia Commons (official logo files) and approved by Jaqcus in Telegram; used unaltered, small and secondary, for identification only.
- Every number in a script must have a source URL in `facts.json`; unverified numbers are marked `UNVERIFIED` and shown to Jaqcus for checking.
- Descriptions list sources.
- No betting/crypto-hype/get-rich-quick framing.

## 7b. Language rules (every script, title, caption and on-screen text)

The video must be easy for ANYONE to follow: a 13-year-old, a non-native English speaker, someone who never studied business. Jaqcus also has to read it aloud comfortably.

- **Simple words.** Write like you're explaining to a friend. Reading level about grade 6–8 (Flesch reading ease 60+).
- **Short sentences.** Aim for 8–15 words; never more than 20. One idea per sentence.
- **No jargon without a translation.** Swap or explain finance words the first time:
  - operating income → "the profit from running the business"
  - gross margin → "how much it keeps from each sale"
  - revenue → "all the money coming in"
  - SKU → "items"; FY2026 → "last year" / "in 2026"; renewal rate → "how many people sign up again"
- **Round numbers when speaking/on screen**: "$5.9 billion", "about half", "9 out of 10 people". Exact figures stay in facts.json and the description.
- **Make numbers feel real** with everyday comparisons ("that's about 300 chickens every minute").
- **Talk to the viewer** ("you", "your cart"), active voice, no long lists in one sentence.
- **Easy to say out loud**: avoid tongue-twisters, stacked numbers, and long names back to back.
- The pipeline checks every script: flags sentences over 20 words, unexplained jargon from a banned-words list, and a reading score below 60, and rewrites them before Jaqcus sees the script.

## 8. Core data format: the scene list (`projects/<slug>/scenes.json`)

```json
{
  "slug": "costco-pilot",
  "format": "long",
  "title": "How Costco Makes Money Selling Cheap Stuff",
  "sections": [
    {"id": "s01", "name": "Hook", "script": "Costco makes almost no profit on the stuff it sells...", "audio": "audio/s01.m4a"}
  ],
  "scenes": [
    {
      "id": "sc001", "section": "s01",
      "line": "Costco makes almost no profit on the stuff it sells.",
      "type": "mascot",
      "assets": {"background": "images/IMG01.png", "mascot": "mascot/pose_shocked.png"},
      "motion": "slide_in_left", "sfx": "whoosh",
      "short_candidate": true
    },
    {
      "id": "sc002", "section": "s01",
      "line": "Its membership fees bring in billions a year.",
      "type": "chart",
      "chart": {"kind": "bar", "title": "Membership fee income", "labels": ["2021","2022","2023"],
                "values": [3.9, 4.2, 4.6], "unit": "$B", "source": "Costco annual report"},
      "motion": "none", "sfx": "pop"
    }
  ]
}
```

- Scene duration comes from the aligned audio timing of its `line` (fallback: estimated at 150 words/min).
- Missing image → render a branded placeholder card and list it as missing (never crash).

## 9. Repo layout (target)

```
behind-the billions/
  PROJECT_BRIEF.md
  handoff/            # PHASE_xx.md (from Claude), REPORT_xx.md (from agy)
  config/brand.yaml
  assets/fonts/ assets/sfx/ assets/music/ assets/mascot/ (pose cutouts library)
  prompts/            # Gemini prompt templates (Claude supplies final versions)
  btb/                # python package: render/, audio/, captions/, charts/, gemini/, bot/, shorts/, thumbs/
  projects/<slug>/    # per-video: scenes.json, audio/, images/, build/, out/
  data/tracking.csv
  tests/
  .env.example  .gitignore  requirements.txt  README.md
```

## 10. Working rules for agy (every phase)

- Jaqcus gives agy full permission to run every step itself — installs, commands, scripts, git
  commit/push, creating the GitHub repo, sending/editing/deleting messages from his own bot — without stopping to ask.
- Fix anything else found broken along the way directly; list every change in plain words in the report.
- **Every change is dry-run tested** before it counts as done (`--dry-run` mode + pytest smoke tests; dry-run never sends Telegram messages or calls paid APIs).
- After each phase: run the phase's checks, **fix all errors before moving on**, commit and push, then write `handoff/REPORT_xx.md`.
- Queue mode: run phases in order without stopping, except at the gates listed in the queue file.
- If something truly cannot be done (missing key, needs Jaqcus's account), skip only that part, keep going, and list it under "Needs Jaqcus" in the report.

### Report format (`handoff/REPORT_xx.md`)

1. Summary (2–3 lines)
2. What was built (files/modules)
3. Every change in plain words (including fixes to other things)
4. Tests and dry-runs run + results
5. Needs Jaqcus (manual steps, keys, assets)
6. Known issues / ideas for next phase
