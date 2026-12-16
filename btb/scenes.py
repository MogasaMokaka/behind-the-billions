"""Scene list loader + validator (`projects/<slug>/scenes.json`, brief section 8)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import config as C

SCENE_TYPES = {"mascot", "image", "chart", "bignumber", "compare", "title"}
MOTIONS = {"none", "slide_in_left", "slide_in_right", "slide_in_up", "pop", "bounce",
           "kenburns_in", "kenburns_out", "pan_left", "pan_right", "shake", "float"}
SFX = {"none", "whoosh", "pop", "ding", "cash"}
CHART_KINDS = {"bar", "hbar", "line", "counter", "bar_race"}
TRANSITIONS = {"auto", "slide", "zoom", "cut"}
FORMATS = {"long", "short"}


class SceneValidationError(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("scenes.json is invalid:\n  - " + "\n  - ".join(errors))


@dataclass
class Project:
    slug: str
    dir: Path
    data: dict
    missing_assets: list[str] = field(default_factory=list)

    @property
    def scenes(self) -> list[dict]:
        return self.data["scenes"]

    @property
    def sections(self) -> list[dict]:
        return self.data["sections"]

    @property
    def build(self) -> Path:
        return self.dir / "build"

    @property
    def out(self) -> Path:
        return self.dir / "out"

    def section(self, sid: str) -> dict:
        for s in self.sections:
            if s["id"] == sid:
                return s
        raise KeyError(sid)

    def resolve_asset(self, rel: str | None) -> Path | None:
        """Find an asset: project folder first, then the shared assets/ library. None if missing."""
        if not rel:
            return None
        cands = [self.dir / rel, C.ASSETS / rel, C.MASCOT_DIR / Path(rel).name]
        for c in cands:
            if c.is_file():
                return c
        return None


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _validate_chart(sid: str, ch, errs: list[str]) -> None:
    p = f"scene {sid}: chart"
    if not isinstance(ch, dict):
        errs.append(f"{p} must be an object")
        return
    kind = ch.get("kind")
    if kind not in CHART_KINDS:
        errs.append(f"{p}.kind '{kind}' unknown (use one of {sorted(CHART_KINDS)})")
        return
    if kind in ("bar", "hbar", "line"):
        labels, values = ch.get("labels"), ch.get("values")
        if not isinstance(labels, list) or not labels:
            errs.append(f"{p}.labels must be a non-empty list")
        if not isinstance(values, list) or not values or not all(_num(v) for v in values):
            errs.append(f"{p}.values must be a non-empty list of numbers")
        elif isinstance(labels, list) and len(labels) != len(values):
            errs.append(f"{p}: labels ({len(labels)}) and values ({len(values)}) differ in length")
    elif kind == "counter":
        if not _num(ch.get("value")):
            errs.append(f"{p}.value must be a number for kind 'counter'")
    elif kind == "bar_race":
        labels, frames = ch.get("labels"), ch.get("frames")
        if not isinstance(labels, list) or not labels:
            errs.append(f"{p}.labels must be a non-empty list for bar_race")
        if not isinstance(frames, list) or len(frames) < 2:
            errs.append(f"{p}.frames must be a list of at least 2 {{label, values}} objects")
        else:
            for i, fr in enumerate(frames):
                vals = fr.get("values") if isinstance(fr, dict) else None
                if not isinstance(vals, list) or not all(_num(v) for v in vals):
                    errs.append(f"{p}.frames[{i}].values must be a list of numbers")
                elif isinstance(labels, list) and len(vals) != len(labels):
                    errs.append(f"{p}.frames[{i}] has {len(vals)} values but {len(labels)} labels")
    if "source" not in ch or not str(ch.get("source", "")).strip():
        errs.append(f"{p}.source is required (every chart shows its source)")


def validate(data) -> list[str]:
    """Return a list of human-readable problems (empty list = valid)."""
    errs: list[str] = []
    if not isinstance(data, dict):
        return ["top level must be a JSON object"]
    for k in ("slug", "title"):
        if not isinstance(data.get(k), str) or not data.get(k, "").strip():
            errs.append(f"missing or empty '{k}'")
    if data.get("format", "long") not in FORMATS:
        errs.append(f"format '{data.get('format')}' unknown (use 'long' or 'short')")

    sections = data.get("sections")
    sec_ids: set[str] = set()
    if not isinstance(sections, list) or not sections:
        errs.append("'sections' must be a non-empty list")
        sections = []
    for i, s in enumerate(sections):
        if not isinstance(s, dict):
            errs.append(f"sections[{i}] must be an object")
            continue
        for k in ("id", "name", "script"):
            if not isinstance(s.get(k), str) or not s.get(k, "").strip():
                errs.append(f"sections[{i}] missing '{k}'")
        sid = s.get("id")
        if sid in sec_ids:
            errs.append(f"duplicate section id '{sid}'")
        if isinstance(sid, str):
            sec_ids.add(sid)

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        errs.append("'scenes' must be a non-empty list")
        return errs
    seen: set[str] = set()
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            errs.append(f"scenes[{i}] must be an object")
            continue
        sid = sc.get("id") or f"#{i}"
        if not sc.get("id"):
            errs.append(f"scenes[{i}] missing 'id'")
        elif sid in seen:
            errs.append(f"duplicate scene id '{sid}'")
        seen.add(sid)
        if sc.get("section") not in sec_ids:
            errs.append(f"scene {sid}: section '{sc.get('section')}' does not exist")
        if not isinstance(sc.get("line"), str) or not sc.get("line", "").strip():
            errs.append(f"scene {sid}: missing 'line' (the narration for this scene)")
        t = sc.get("type")
        if t not in SCENE_TYPES:
            errs.append(f"scene {sid}: type '{t}' unknown (use one of {sorted(SCENE_TYPES)})")
        m = sc.get("motion", "none")
        if m not in MOTIONS:
            errs.append(f"scene {sid}: motion '{m}' unknown (use one of {sorted(MOTIONS)})")
        fx = sc.get("sfx", "none") or "none"
        if fx not in SFX:
            errs.append(f"scene {sid}: sfx '{fx}' unknown (use one of {sorted(SFX)})")
        tr = sc.get("transition", "auto")
        if tr not in TRANSITIONS:
            errs.append(f"scene {sid}: transition '{tr}' unknown (use one of {sorted(TRANSITIONS)})")
        assets = sc.get("assets", {})
        if not isinstance(assets, dict):
            errs.append(f"scene {sid}: 'assets' must be an object")
            assets = {}
        if t == "mascot" and not assets.get("mascot"):
            errs.append(f"scene {sid}: mascot scene needs assets.mascot")
        if t == "image" and not (assets.get("background") or assets.get("image")):
            errs.append(f"scene {sid}: image scene needs assets.background")
        if t == "chart":
            _validate_chart(sid, sc.get("chart"), errs)
        if t == "bignumber":
            n = sc.get("number")
            if not isinstance(n, dict) or not _num(n.get("value")):
                errs.append(f"scene {sid}: bignumber needs number.value (a number)")
        if t == "compare":
            cmp_ = sc.get("compare")
            if not isinstance(cmp_, dict):
                errs.append(f"scene {sid}: compare scene needs a 'compare' object with left/right")
            else:
                for side in ("left", "right"):
                    v = cmp_.get(side)
                    if not isinstance(v, dict) or not _num(v.get("value")) or not v.get("label"):
                        errs.append(f"scene {sid}: compare.{side} needs label and numeric value")
        if t == "title" and not (isinstance(sc.get("text"), str) and sc["text"].strip()):
            errs.append(f"scene {sid}: title scene needs 'text'")
    return errs


def validate_warnings(data: dict) -> list[str]:
    """Return non-fatal validator warnings (numeric scenes missing fact_ids, mascot coverage)."""
    from . import gates
    if not isinstance(data, dict):
        return []
    scenes = data.get("scenes")
    if not isinstance(scenes, list):
        return []
    warns = list(gates.scene_fact_warnings(scenes))

    # Step 9 coverage check: warn if any section has no mascot scene or mascot < 25% of scenes
    if scenes:
        mascot_count = sum(1 for sc in scenes if isinstance(sc, dict) and sc.get("type") == "mascot")
        if (mascot_count / len(scenes)) < 0.25:
            warns.append(f"Mascot coverage low: {mascot_count}/{len(scenes)} scenes ({mascot_count*100//len(scenes)}% < 25%)")
        sections = data.get("sections") or []
        for sec in sections:
            if not isinstance(sec, dict) or not sec.get("id"):
                continue
            sid = sec["id"]
            sec_scenes = [sc for sc in scenes if isinstance(sc, dict) and sc.get("section") == sid]
            if sec_scenes and not any(sc.get("type") == "mascot" for sc in sec_scenes):
                warns.append(f"Section {sid} ({sec.get('name', sid)}) has no mascot scene")
    return warns


def asset_refs(sc: dict) -> list[tuple[str, str]]:
    """(role, relative path) for every file asset a scene references."""
    out = []
    for role, rel in (sc.get("assets") or {}).items():
        if isinstance(rel, str) and rel:
            out.append((role, rel))
    return out


def load_project(slug: str, root: Path | None = None) -> Project:
    pdir = (root or C.PROJECTS) / slug
    path = pdir / "scenes.json"
    if not path.exists():
        raise FileNotFoundError(f"no scenes.json at {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SceneValidationError([f"scenes.json is not valid JSON: {e}"]) from e
    errs = validate(data)
    if errs:
        raise SceneValidationError(errs)
    proj = Project(slug=slug, dir=pdir, data=data)
    for sc in proj.scenes:
        for role, rel in asset_refs(sc):
            if proj.resolve_asset(rel) is None:
                proj.missing_assets.append(f"{sc['id']}\t{role}\t{rel}\t{sc.get('visual', '')}")
    return proj


def write_missing(proj: Project) -> Path:
    proj.build.mkdir(parents=True, exist_ok=True)
    p = proj.build / "missing_assets.txt"
    lines = ["# scene\trole\tfile\tdescription (rendered as branded placeholder)"] + proj.missing_assets
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
