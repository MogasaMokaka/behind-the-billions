# Phase Images FLUX Report — Free Automatic Scene & Thumbnail Images (Cloudflare Workers AI)

## 1. Model Choice & Neuron Math (Step 1)
- **Model chosen:** `@cf/black-forest-labs/flux-2-klein-4b` (available on account alongside `flux-2-klein-9b` and `flux-1-schnell`).
- **Why:** Native custom `width`/`height` support (**1536×864** for 16:9 scenes & thumbnail backgrounds, **1024×1024** for square thumbnail objects), ultra-fast 4-step distilled inference, and lowest neuron cost:
  - **26.05 neurons per 512×512 output tile** (Cloudflare Workers AI pricing).
  - **1536×864 (16:9):** ~**132 neurons** per image.
  - **1024×1024 (1:1):** ~**105 neurons** per image.
  - **Full episode (15 × 16:9 + 3 × 1:1 = 18 images):** **~2,295 neurons** (~23% of the 10,000 daily free allocation; even with 6 redos = ~3,087 neurons, well below our **9,000-neuron daily safety cap**).
- **Measured on Case #002 (`spotify-ep2`):**
  - **2-image dry run (`IMG01` + `thumb_obj_A`):** **16.1 s**, **237 neurons**.
  - **Full 18-image run:** **109.5 s (~1.8 min)**, **2,295 neurons** (today's total: **2,532 / 10,000 neurons**, 7,468 remaining).

## 2. Changes in Plain Words
- **Cloudflare Worker (`cloud/worker/wrangler.toml`, `cloud/worker/src/index.ts`):**
  - Added `[ai] binding = "AI"` and `POST /pc/image` (authenticated via `X-PC-Key`).
  - Uses `multipart` FormData (`contentType`) for `flux-2-*` models and JSON for `flux-1-schnell`.
  - Tracks daily neurons in D1 (`state` key `neurons_YYYY-MM-DD`, auto-resets at 00:00 UTC) and returns `HTTP 429` if the next image would exceed **9,000 neurons**.
  - Updated `/status` to display `⚡ AI neurons today: <used> / 10,000 (<left> left, cap 9,000)`.
  - Redeployed `btb-bot` cleanly (`env.DB`, `env.AI`, `env.GITHUB_REPO` bound).
- **Local Generator (`btb/images_auto.py`):**
  - Reads `projects/<slug>/image_prompts.md`, applies FLUX-friendly style prefix + negative wording (`no text, no letters, no words, no people, no hands, no detective, no logos`), and uses a **fixed deterministic seed per episode** (`episode_seed(slug)`).
  - Runs local **RapidOCR** (`rapidocr-onnxruntime`) text guard (auto-redoes once with `seed + 101` if ≥ 3 letters detected) and blank-frame guard.
  - Upscales every 16:9 scene to **1920×1080** locally (uses `tools/realesrgan/realesrgan-ncnn-vulkan.exe` if present, else crisp Lanczos + UnsharpMask) and cuts out square `thumb_obj_A/B/C` with `rembg` alpha matting.
  - Writes `auto_log.json` (model, seed, per-image neurons, retries).
  - **Priority / non-destructive rule:** Because `G:\My Drive\BehindTheBillions\Inbox\spotify-ep2\` already contained Jaqcus's Gemini `img01.png`, saved the FLUX set into `projects/spotify-ep2/images_flux/` without overwriting Gemini and built a **side-by-side (`Gemini | FLUX`) contact sheet** at [handoff/review_frames/ep2_flux.jpg](file:///C:/Users/mokaka/behind-the%20billions/handoff/review_frames/ep2_flux.jpg). Running `/pullimages <slug>` later always lets Gemini images override FLUX image-by-image.
  - Sent the labeled contact sheet to Telegram with **✅ Use all**, **🔁 IMGxx**, and **✍️ Redo with note** buttons.
- **CLI & PC Worker (`btb/cli.py`, `btb/worker.py`):**
  - Added `python -m btb images auto <slug> [--only ...]` and `python -m btb images redo <slug> <IMGxx> [note]`.
  - Wired `/autoimages <slug>`, `/reimage <slug> IMGxx [note]`, and `flux_use_all` / `flux_redo` / `flux_note` callbacks into the PC worker queue.

## 3. Test Results
- Added [tests/test_images_flux.py](file:///C:/Users/mokaka/behind-the%20billions/tests/test_images_flux.py) covering the 9,000-neuron budget guard, fixed seed per episode, 1920×1080 sizing, mocked OCR auto-redo logic, and Gemini-overrides-FLUX priority rule.
- Full test suite: **`pytest -q` → 121 passed, 0 failed**.

## 4. Stopped Here
Did NOT render the final Spotify video yet. Jaqcus and Claude can review [handoff/review_frames/ep2_flux.jpg](file:///C:/Users/mokaka/behind-the%20billions/handoff/review_frames/ep2_flux.jpg) (and the interactive sheet in Telegram), tap **✅ Use all** or **🔁 IMGxx** / `/reimage spotify-ep2 IMGxx <note>`, or drop Gemini replacements into Drive Inbox.
