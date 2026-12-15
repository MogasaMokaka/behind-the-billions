# Recording Guide — `costco-pilot`

Save each recording into `projects/costco-pilot/audio/` with the exact file name listed below (M4A or MP3, under 20 MB each).

## Quick Recording Tips
- Record in a **quiet room** (close windows, turn off fans/AC if possible; a room with curtains or carpet reduces echo).
- Hold your phone **15–20 cm (6–8 inches)** from your mouth, slightly off to the side so "p" and "b" sounds don't pop.
- **Read each section silently once** before hitting record so the rhythm feels natural.
- Speak **slightly slower than normal conversation** and pause briefly (~0.5 seconds) between sentences.
- If you stumble on a sentence, pause 1 second and re-read that section cleanly — each section is short (~6–22 seconds).

---

## Section 1 — Hook (~7 seconds)
**Save as:** `projects/costco-pilot/audio/s01.m4a`

> You have heard the famous myth about Costco. People say it makes all its profit from fees.

---

## Section 2 — The Twist (~22 seconds)
**Save as:** `projects/costco-pilot/audio/s02.m4a`

> Ten years ago, fees made up about 70 percent of Costco's business profit. Since then, membership fees more than doubled to 5.9 billion dollars last year. Yet today, those fees are only about half of its profit. The stores themselves now earn almost 5.8 billion dollars on their own. How can a store sell stuff so cheap and still earn billions?

---

## Section 3 — How The Stores Win (~22 seconds)
**Save as:** `projects/costco-pilot/audio/s03.m4a`

> Costco keeps just 11 cents on every dollar of sales. Walmart keeps 24 cents. To keep costs tiny, each warehouse stocks fewer than 4,000 items. Your cart moves so fast that Costco often sells goods before paying suppliers. Low prices keep 84 million paying members coming back every year. In the U.S. and Canada, more than 9 out of 10 renew.

---

## Section 4 — The Takeaway (~9 seconds)
**Save as:** `projects/costco-pilot/audio/s04.m4a`

> That is the real secret. Costco no longer runs on fees alone. It runs on two giant engines working together. Subscribe for more breakdowns.

---

## After Recording
Once all four files (`s01.m4a` through `s04.m4a`) are in `projects/costco-pilot/audio/`, run:
```powershell
.\.venv\Scripts\python.exe -m btb pilot costco-pilot
```
The pipeline will clean your audio, align your voice to the exact script text, check for any mismatched lines, burn in captions, export `costco-pilot.srt`, and render `projects/costco-pilot/out/costco-pilot_PILOT.mp4`.
