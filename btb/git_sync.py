"""Phase Polish Step 7 — Git rebase hygiene & facts_bank.json conflict auto-merge."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from . import config as C


def merge_facts_bank_dicts(local_bank: dict[str, Any], remote_bank: dict[str, Any]) -> dict[str, Any]:
    """Merge two facts_bank.json dicts by union of facts and union of posted IDs."""
    merged: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    for src in (remote_bank, local_bank):
        for f in src.get("facts", []):
            fid = str(f.get("id", "")).strip()
            if not fid:
                continue
            if fid not in merged:
                merged[fid] = dict(f)
                order.append(fid)
            else:
                cur = merged[fid]
                # Union of posted status (never un-post a fact!)
                if f.get("posted") or cur.get("posted"):
                    cur["posted"] = True
                    cur["posted_at"] = cur.get("posted_at") or f.get("posted_at") or ""
                # Preserve verified=True if either side verified it
                if f.get("verified") or cur.get("verified"):
                    cur["verified"] = True
                    cur["rejected"] = False

    return {"facts": [merged[fid] for fid in order]}


def _read_git_stage_json(repo_dir: Path, rel_path: str, stage: int) -> dict[str, Any]:
    res = subprocess.run(
        ["git", "show", f":{stage}:{rel_path}"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
    )
    if res.returncode == 0 and res.stdout.strip():
        try:
            return json.loads(res.stdout)
        except Exception:
            pass
    return {"facts": []}


def pull_rebase_with_bank_merge(repo_dir: Path | None = None) -> tuple[bool, str]:
    """Run `git pull --rebase --autostash`; auto-resolve conflicts in data/facts_bank.json by union of posted IDs."""
    base = repo_dir or C.ROOT
    res = subprocess.run(
        ["git", "pull", "--rebase", "--autostash"],
        cwd=str(base),
        capture_output=True,
        text=True,
        timeout=30,
    )
    if res.returncode == 0:
        return True, "git pull --rebase OK"

    # Check if conflict is specifically in data/facts_bank.json
    st = subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"], cwd=str(base), capture_output=True, text=True)
    conflicts = [ln.strip() for ln in st.stdout.splitlines() if ln.strip()]
    if conflicts == ["data/facts_bank.json"]:
        ours = _read_git_stage_json(base, "data/facts_bank.json", 2)
        theirs = _read_git_stage_json(base, "data/facts_bank.json", 3)
        merged = merge_facts_bank_dicts(ours, theirs)
        bank_file = base / "data" / "facts_bank.json"
        bank_file.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        subprocess.run(["git", "add", "data/facts_bank.json"], cwd=str(base), capture_output=True)
        cont = subprocess.run(["git", "rebase", "--continue"], cwd=str(base), capture_output=True, text=True)
        if cont.returncode == 0:
            return True, "Resolved data/facts_bank.json conflict by union of posted IDs"
    return False, (res.stderr or res.stdout or "git pull --rebase failed").strip()[:200]


def check_behind_origin(repo_dir: Path | None = None, dry_run: bool = False) -> tuple[bool, str]:
    """Warn if local main is behind origin/main."""
    base = repo_dir or C.ROOT
    if not dry_run:
        subprocess.run(["git", "fetch", "origin", "main", "--quiet"], cwd=str(base), capture_output=True, timeout=15)
    res = subprocess.run(
        ["git", "rev-list", "--count", "HEAD..origin/main"],
        cwd=str(base),
        capture_output=True,
        text=True,
        timeout=10,
    )
    if res.returncode != 0:
        return True, "origin/main not tracked"
    try:
        behind = int(res.stdout.strip() or "0")
    except ValueError:
        return True, "unknown"
    if behind > 0:
        return False, f"local main is {behind} commit(s) behind origin/main (run `git pull --rebase`)"
    return True, "up to date with origin/main"
