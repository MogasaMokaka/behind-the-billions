"""Behind the Billions command line.

Usage:
    python -m btb [--dry-run] doctor
    python -m btb [--dry-run] render <slug> [--preview]
    python -m btb [--dry-run] pilot <slug>
"""
from __future__ import annotations

import argparse
import sys


def _add_dry(p: argparse.ArgumentParser) -> None:
    # accepted both before and after the sub-command
    p.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS,
                   help="validate and plan only; never renders, sends messages or calls paid APIs")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="btb", description="Behind the Billions video pipeline")
    ap.add_argument("--dry-run", action="store_true", default=False,
                    help="validate and plan only; never renders, sends messages or calls paid APIs")
    sub = ap.add_subparsers(dest="command", required=True)

    d = sub.add_parser("doctor", help="check the environment")
    _add_dry(d)

    r = sub.add_parser("render", help="render a project's scenes.json to video")
    r.add_argument("slug")
    r.add_argument("--preview", action="store_true", help="720p, fast preset")
    _add_dry(r)

    p = sub.add_parser("pilot", help="clean audio, align captions, render final pilot")
    p.add_argument("slug")
    p.add_argument("--preview", action="store_true", help="720p preview instead of 1080p final")
    p.add_argument("--force-tts", action="store_true", help="ignore recorded audio and use TTS placeholder")
    _add_dry(p)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    dry = bool(getattr(args, "dry_run", False))
    if args.command == "doctor":
        from . import doctor
        return 0 if doctor.run(dry_run=dry) else 1
    if args.command == "render":
        from .render.pipeline import render_project
        render_project(args.slug, preview=args.preview, dry_run=dry)
        return 0
    if args.command == "pilot":
        from .pilot import run_pilot
        run_pilot(args.slug, dry_run=dry, preview=args.preview, force_tts=args.force_tts)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
