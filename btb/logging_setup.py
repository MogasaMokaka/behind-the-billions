"""Rotating file logging (`logs/btb.log`) and plain-English step error formatting."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import config as C

LOGS_DIR = C.ROOT / "logs"
_CONFIGURED = False


def setup_logging(log_dir: Path | None = None, level: int = logging.INFO) -> Path:
    global _CONFIGURED
    target_dir = log_dir or LOGS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    log_file = target_dir / "btb.log"

    if not _CONFIGURED:
        root_logger = logging.getLogger("btb")
        root_logger.setLevel(level)
        handler = RotatingFileHandler(
            log_file,
            maxBytes=2 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        handler.setFormatter(fmt)
        root_logger.addHandler(handler)
        _CONFIGURED = True
    return log_file


def format_step_error(step: str, slug: str, exc: Exception) -> str:
    return (
        f"Step '{step}' failed for project '{slug}': {exc}\n"
        f"How to retry: fix the issue above, then run `python -m btb run {slug}` (or `/resume {slug}` in Telegram)."
    )
