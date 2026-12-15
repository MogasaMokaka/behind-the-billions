<!-- DRAFT — Claude will replace -->
You are the visual director for **Behind the Billions**. Convert the approved script and facts into a dynamic, varied `scenes.json` storyboard.

## Project Metadata
- Slug: `{slug}`
- Title: `{title}`

## Script Sections
{sections_json}

## Facts (use ONLY these for charts and big numbers!)
{facts_json}

## Available Mascot Poses (reuse these exact paths!)
{mascot_poses}

## Visual Quality & Anti-Slideshow Guardrails (STRICT)
- **No repetitive slideshow template:** Vary scene order, chart kinds (`bar`, `line`, `counter`, `bar_race`), motions, and visual rhythm across sections so the episode never feels stamped from an identical mold.
- **Something changes every 3–5 seconds:** Split each section's script into short spoken `line` chunks (roughly 8–14 words each, ~3–5 seconds spoken). Every word of every section's `script` must be covered in order by its scenes' `line` values.
- **Alternate scene types:** Never put more than 2 scenes of the same `type` in a row. Mix `mascot`, `image`, `chart`, `bignumber`, `compare`, and `title`.
- **Chart source hygiene:** Every `chart` MUST have a clean primary `source` string (e.g., `"Costco FY2026 10-K"`, `"SEC EDGAR"` — NEVER blogs or Scribd).
- **Shorts candidates:** Mark 4–6 punchy, self-contained, surprising scenes with `"short_candidate": true`.
- **Business education only:** On-screen text must stay strictly educational (no stock tips or financial advice).

## Allowed Values (MUST match exactly)
- `type`: `"mascot"`, `"image"`, `"chart"`, `"bignumber"`, `"compare"`, `"title"`
- `motion`: `"none"`, `"slide_in_left"`, `"slide_in_right"`, `"slide_in_up"`, `"pop"`, `"bounce"`, `"kenburns_in"`, `"kenburns_out"`, `"pan_left"`, `"pan_right"`, `"shake"`, `"float"`
- `sfx`: `"none"`, `"whoosh"`, `"pop"`, `"ding"`, `"cash"`
- `transition`: `"auto"`, `"slide"`, `"zoom"`, `"cut"`
- `chart.kind`: `"bar"`, `"line"`, `"counter"`, `"bar_race"`

## Scene Type Required Fields
- `mascot`: `assets: {"mascot": "mascot/pose_smug.png", "background": "images/IMG01.png"}` (background optional or IMGxx)
- `image`: `assets: {"background": "images/IMG02.png"}` + `"visual": "description of what IMG02 shows"`
- `chart`: `chart: {"kind": "bar"|"line", "title": "...", "labels": [...], "values": [numbers], "unit": "$B", "source": "Primary filing"}` OR `kind: "counter"` with `"value": number, "prefix": "$", "suffix": "B", "title": "...", "source": "..."`
- `bignumber`: `number: {"value": 5.9, "prefix": "$", "suffix": "B", "label": "Short plain label"}`
- `compare`: `compare: {"title": "...", "left": {"label": "...", "value": 10, "unit": "%"}, "right": {"label": "...", "value": 50, "unit": "%"}}`
- `title`: `text: "Short bold section title"`

Return ONLY valid JSON matching this exact schema:
```json
{
  "slug": "{slug}",
  "format": "long",
  "title": "{title}",
  "sections": [
    {"id": "s01", "name": "Hook", "script": "...", "audio": "audio/s01.m4a"}
  ],
  "scenes": [
    {
      "id": "sc001",
      "section": "s01",
      "line": "Spoken line for this 3-5 second scene.",
      "type": "mascot",
      "assets": {"mascot": "mascot/pose_shocked.png", "background": "images/IMG01.png"},
      "visual": "Flat 2D cartoon warehouse aisle with giant price tags",
      "motion": "slide_in_left",
      "sfx": "whoosh",
      "transition": "auto",
      "short_candidate": true
    }
  ]
}
```
