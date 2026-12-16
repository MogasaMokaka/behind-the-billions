# PHASE_IMAGES_FLUX — Automatic scene images with Cloudflare Workers AI (free), tested on Spotify

**Permission:** Jaqcus gives you full permission to run every step yourself (commands, installs, `wrangler` deploys, Telegram bot messages, git commit/push) without stopping to ask. Fix anything else you find broken along the way and list every change in plain words in the report. Only ask before deleting anything outside the project folder, touching system folders, or `git push --force`.

Run the steps in order. After each step, check for errors and fix them before moving on. **Strict $0:** stay inside the Workers AI free allocation (10,000 neurons per day, resets 00:00 UTC). Never enable paid usage.

## Goal
One command makes all scene and thumbnail images for an episode, with no typing in Gemini: `/autoimages <slug>` in Telegram, or `python -m btb images auto <slug>`. Jaqcus then only approves or redoes single images.

## Step 1 — Pick the model (read-only checks first)
1. List the Workers AI text-to-image models available on the account and read their input schemas (`npx wrangler ai models` / the models API).
2. Prefer, in this order:
   1. a FLUX.2 model that accepts **width/height** (e.g. `@cf/black-forest-labs/flux-2-klein-4b` or `-9b`) at **1536×864** (16:9) for scenes and **1024×1024** for thumbnail objects;
   2. else `@cf/black-forest-labs/flux-1-schnell` (`steps: 8`). If it only makes squares, generate 1024×1024 and crop the center to 16:9.
3. Work out the neuron cost per image from the Cloudflare pricing page and write it in the report. Plan so that one episode (12 scenes + 6 thumbnail images, plus up to 6 redos) fits in one day's free allocation. If it doesn't fit, lower the resolution and upscale locally (step 3).

## Step 2 — Generate through our existing Worker (no new API token needed)
- Add an AI binding to `cloud/worker/wrangler.toml` (`[ai] binding = "AI"`).
- Add the endpoint `POST /pc/image` (requires the `X-PC-Key` header). It takes `{model, prompt, width, height, steps, seed}`, returns the image bytes, and adds the estimated neurons to a daily counter in D1. It refuses with a clear message if the next image would push today's total over **9,000 neurons**, keeping a safety margin.
- Redeploy the Worker. The Telegram webhook must keep working; test `/status` after deploying.

## Step 3 — `btb images auto <slug>`
1. Read the episode's image prompts (`projects/<slug>/image_prompts.md`). Every prompt gets the channel style suffix: flat 2D cartoon, thick dark outlines, brand colors, no people, no detective, no text, no logos.
   - Add a FLUX-friendly prefix: "flat vector cartoon illustration, bold outlines, limited palette navy, gold, green, white".
   - Add the negative wording inside the prompt: "no text, no letters, no words, no people, no hands".
2. Use one fixed `seed` per episode, so all images share the same look.
3. Make IMG01–IMG12 at 16:9 and `thumb_bg_A/B/C` at 16:9. Make `thumb_obj_A/B/C` square on a plain white background, then cut them out with rembg.
4. Upscale every scene to **1920×1080** locally with a free upscaler (Real-ESRGAN ncnn Vulkan, anime/illustration model; works on CPU if there's no GPU). Install it inside the project's `tools/` folder.
5. Quality guard (local, free):
   - **Text check:** run OCR (e.g. `rapidocr-onnxruntime`) on each image. If it finds 3+ letters, automatically redo once with a new seed.
   - **Blank check:** if the image is nearly one flat color, redo once.
6. Save to `projects/<slug>/images/` and `thumbs_src/` with the correct names, and write the model, seed and neurons used to `images/auto_log.json`.
7. Build a labeled contact sheet and send it to Jaqcus in Telegram with buttons:
   - **✅ Use all**
   - one **🔁 IMGxx** button per image (redo that image with a new seed)
   - **✍️ Redo with note** (Jaqcus types e.g. `IMG05 make the desk brighter, no guitar`)
8. Priority rule: if Jaqcus later drops Gemini images into the Drive Inbox and runs `/pullimages`, those replace the FLUX ones image by image.

## Step 4 — Wire it into the bot and the queue
- `/autoimages <slug>` becomes a PC job through the Cloudflare queue (like `/pullimages`).
- `/reimage <slug> IMGxx [note]` also becomes a PC job.
- `/status` also shows today's neurons used and how many are left.

## Step 5 — Dry run, then the real Spotify test
1. Dry run: generate only IMG01 and thumb_obj_A for `spotify-ep2`. Check the size, cost and quality guard, then send both to Telegram.
2. Then run the full `/autoimages spotify-ep2`. If Jaqcus already put Gemini images in the Inbox for spotify-ep2, don't overwrite them: save the FLUX set to `images_flux/` instead, and send a side-by-side sheet (Gemini | FLUX) for each image.
3. Save the sheet as `handoff/review_frames/ep2_flux.jpg`.

## Step 6 — Tests, commit, report, STOP
- Tests:
  - the neuron budget guard
  - the seed is fixed per episode
  - file names and sizes
  - the OCR redo logic (mocked)
  - the priority rule (Gemini overrides FLUX)
- Run `pytest -q`, commit and push (`git pull --rebase` first; no secrets).
- Write `handoff/REPORT_IMAGES_FLUX.md`: the model chosen, cost per image, neurons used today, time per episode, and every change in plain words.
- Stop. Don't render the final Spotify video yet; Jaqcus and Claude pick the images first.
