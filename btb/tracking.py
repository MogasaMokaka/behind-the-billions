"""Phase 06 — Buffer view, YouTube Studio tracking CSV (`data/tracking.csv`), and stats."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from . import config as C
from .bot import state as ST

TRACKING_CSV = C.ROOT / "data" / "tracking.csv"

COLUMNS = [
    "slug",
    "title",
    "publish_date",
    "url",
    "views_48h",
    "views_7d",
    "ctr",
    "avg_view_duration",
    "retention_30s_pct",
    "end_screen_ctr",
    "shorts_views",
    "shorts_to_long_clicks",
    "subs_gained",
    "watch_hours_total",
    "notes",
]

TRACK_PROMPT_FIELDS = [
    "views_48h",
    "views_7d",
    "ctr",
    "avg_view_duration",
    "retention_30s_pct",
    "end_screen_ctr",
    "shorts_views",
    "shorts_to_long_clicks",
    "subs_gained",
    "watch_hours_total",
    "notes",
]

GOAL_SUBS = 1000
GOAL_WATCH_HOURS = 8000.0
READY_STAGES = {"rendered", "shorts_done", "thumbs_done"}


def ensure_csv(csv_path: Path | None = None) -> Path:
    p = csv_path or TRACKING_CSV
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.is_file():
        with open(p, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
    return p


def read_rows(csv_path: Path | None = None, *, include_tests: bool = False) -> list[dict[str, str]]:
    p = ensure_csv(csv_path)
    with open(p, "r", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if include_tests:
        return rows
    return [r for r in rows if not C.is_test_project(str(r.get("slug", "")).strip())]


def write_rows(rows: list[dict[str, Any]], csv_path: Path | None = None) -> Path:
    p = ensure_csv(csv_path)
    with open(p, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for r in rows:
            clean = {col: r.get(col, "") for col in COLUMNS}
            writer.writerow(clean)
    return p


def upsert_row(slug: str, updates: dict[str, Any], csv_path: Path | None = None) -> dict[str, Any]:
    rows = read_rows(csv_path)
    found = None
    for r in rows:
        if r.get("slug") == slug:
            found = r
            break
    if found is None:
        found = {col: "" for col in COLUMNS}
        found["slug"] = slug
        rows.append(found)
    for k, v in updates.items():
        if k in COLUMNS and v is not None:
            found[k] = str(v)
    write_rows(rows, csv_path)
    return found


def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip().rstrip("%").replace(",", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def compute_stats(csv_path: Path | None = None) -> dict[str, Any]:
    rows = read_rows(csv_path)
    total_subs = sum(_to_float(r.get("subs_gained")) or 0.0 for r in rows)
    total_hours = sum(_to_float(r.get("watch_hours_total")) or 0.0 for r in rows)
    weekly_hours = round(total_hours / max(1, len(rows)), 2) if rows else 0.0

    ctr_rows = [(r["slug"], _to_float(r.get("ctr"))) for r in rows if _to_float(r.get("ctr")) is not None]
    ret_rows = [(r["slug"], _to_float(r.get("retention_30s_pct"))) for r in rows if _to_float(r.get("retention_30s_pct")) is not None]

    best_ctr = max(ctr_rows, key=lambda x: x[1]) if ctr_rows else None
    worst_ctr = min(ctr_rows, key=lambda x: x[1]) if ctr_rows else None
    best_ret = max(ret_rows, key=lambda x: x[1]) if ret_rows else None
    worst_ret = min(ret_rows, key=lambda x: x[1]) if ret_rows else None

    return {
        "videos_tracked": len(rows),
        "subs_total": int(round(total_subs)),
        "subs_goal": GOAL_SUBS,
        "subs_pct": round(min(100.0, (total_subs / GOAL_SUBS) * 100.0), 1),
        "watch_hours_total": round(total_hours, 2),
        "watch_hours_goal": GOAL_WATCH_HOURS,
        "watch_hours_pct": round(min(100.0, (total_hours / GOAL_WATCH_HOURS) * 100.0), 1),
        "weekly_watch_hours_avg": weekly_hours,
        "best_ctr": best_ctr,
        "worst_ctr": worst_ctr,
        "best_retention_30s": best_ret,
        "worst_retention_30s": worst_ret,
    }


def format_stats(stats: dict[str, Any]) -> str:
    lines = [
        "Behind the Billions — Channel Stats",
        f"  Videos tracked: {stats['videos_tracked']}",
        f"  Subscribers:    {stats['subs_total']} / {stats['subs_goal']} ({stats['subs_pct']}%)",
        f"  Watch hours:    {stats['watch_hours_total']} / {stats['watch_hours_goal']:.0f} ({stats['watch_hours_pct']}%)",
        f"  Avg hours/vid:  {stats['weekly_watch_hours_avg']} h",
    ]
    if stats["best_ctr"]:
        lines.append(f"  Best CTR:       {stats['best_ctr'][0]} ({stats['best_ctr'][1]}%)")
    if stats["worst_ctr"]:
        lines.append(f"  Worst CTR:      {stats['worst_ctr'][0]} ({stats['worst_ctr'][1]}%)")
    if stats["best_retention_30s"]:
        lines.append(f"  Best 30s ret:   {stats['best_retention_30s'][0]} ({stats['best_retention_30s'][1]}%)")
    if stats["worst_retention_30s"]:
        lines.append(f"  Worst 30s ret:  {stats['worst_retention_30s'][0]} ({stats['worst_retention_30s'][1]}%)")
    return "\n".join(lines)


def get_buffer(root: Path | None = None) -> list[dict[str, Any]]:
    """Return finished-but-unpublished non-test projects (target: keep 3 ready)."""
    return [
        p for p in ST.list_projects(root=root)
        if p.get("stage") in READY_STAGES and not C.is_test_project(str(p.get("slug", "")), root=root)
    ]
