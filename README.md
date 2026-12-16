# Behind the Billions

Automated video-production pipeline for the **Behind the Billions** YouTube channel (2D explainer videos, charts, captions, thumbnails, and Telegram release workflows).

> **Personal project — not accepting external contributions, pull requests, or issues.**

## Architecture
- **Telegram Bot (`cloud/worker/`):** 24/7 Cloudflare Worker + D1 + Workers AI (FLUX) webhook bot.
- **Cloud Runner (`.github/workflows/episode.yml`):** GitHub Actions (`ubuntu-latest`) runs script import, scene planning, FLUX image generation, voice synthesis, chunked 1080p rendering, and thumbnail composition.
- **Storage:** Large media, brand mascot assets, and rendered videos live in Google Drive (`BehindTheBillions/{Inbox,Review,Published,Archive,Assets,Work}`), not in git.

## License
- Source code is licensed under the MIT License — see [LICENSE](LICENSE).
- All brand assets, logos, scripts, and the **Detective Buck** mascot (`assets/`, `research/`, `projects/`) are **All Rights Reserved** and may not be reused without permission.
