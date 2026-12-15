"""Prompt template loader (`prompts/*.md`).

Templates use `{placeholder}` tokens. Only known keys are substituted so literal
JSON braces in examples never need double-escaping.
"""
from __future__ import annotations

import re
from pathlib import Path

from .. import config as C

PROMPTS_DIR = C.ROOT / "prompts"


def list_templates() -> list[str]:
    if not PROMPTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROMPTS_DIR.glob("*.md"))


def load_template(name: str, prompts_dir: Path | None = None) -> str:
    base = prompts_dir or PROMPTS_DIR
    fname = name if name.endswith(".md") else f"{name}.md"
    path = base / fname
    if not path.is_file():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    return path.read_text(encoding="utf-8")


def render_template(name: str, values: dict[str, object], prompts_dir: Path | None = None) -> str:
    text = load_template(name, prompts_dir=prompts_dir)

    def _repl(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in values:
            return str(values[key])
        return match.group(0)

    return re.sub(r"\{([a-zA-Z0-9_]+)\}", _repl, text)
