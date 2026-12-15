"""Phase 07 tests — Daily Telegram channel: verified-only gate, no duplicates, 1080x1080 cards, scheduler."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from PIL import Image

from btb import config as C
from btb.channel import bank as BK
from btb.channel import card as CARD
from btb.channel import poster as POST


def test_never_posts_unverified_facts(tmp_path: Path):
    bank_path = tmp_path / "facts_bank.json"
    cards_dir = tmp_path / "cards"
    BK.save_bank({
        "facts": [
            {
                "id": "BF_UNV1",
                "company": "TestCo",
                "headline": "Unverified stat",
                "fact": "TestCo made $10B.",
                "explanation": "Should never be posted.",
                "source": "SEC EDGAR",
                "source_url": "https://www.sec.gov/",
                "verified": False,
                "posted": False,
            }
        ]
    }, bank_path=bank_path)

    res = POST.post_daily(count=3, dry_run=True, bank_path=bank_path, cards_dir=cards_dir)
    assert res["count"] == 0
    with pytest.raises(ValueError):
        BK.mark_posted("BF_UNV1", bank_path=bank_path)


def test_no_duplicate_posts_and_build_bank(tmp_path: Path):
    proj_root = tmp_path / "projects"
    pdir = proj_root / "costco"
    pdir.mkdir(parents=True)
    (pdir / "facts.json").write_text(json.dumps({
        "slug": "costco",
        "topic": "How Costco makes money",
        "facts": [
            {"id": "F01", "claim": "Membership fees", "value": 5.91, "unit": "$B", "year": "2026", "source": "Costco 10-K", "verified": True},
            {"id": "F02", "claim": "Unchecked rumor", "value": 99, "unit": "%", "year": "2026", "source": "Blog", "verified": False},
        ],
    }), encoding="utf-8")

    bank_path = tmp_path / "facts_bank.json"
    res = BK.build_bank_from_projects(projects_root=proj_root, bank_path=bank_path)
    assert res["total"] == 1
    assert res["unposted_verified"] == 1

    # Rebuilding does not duplicate
    res2 = BK.build_bank_from_projects(projects_root=proj_root, bank_path=bank_path)
    assert res2["total"] == 1
    assert res2["added"] == 0

    nxt = BK.next_fact_to_post(bank_path=bank_path)
    assert nxt is not None and nxt["verified"] is True
    BK.mark_posted(nxt["id"], bank_path=bank_path)
    assert BK.next_fact_to_post(bank_path=bank_path) is None


def test_card_image_size_is_1080x1080_and_dry_run_3_posts(tmp_path: Path):
    bank_path = tmp_path / "facts_bank.json"
    cards_dir = tmp_path / "cards"
    facts = [
        {
            "id": f"BF_V{i}",
            "company": f"Company {i}",
            "headline": f"${i}.5B Hidden Profit",
            "fact": f"Company {i} earns ${i}.5 billion a year from recurring fees.",
            "explanation": "Recurring fees turn thin store margins into steady yearly profit.",
            "source": "SEC EDGAR Annual Report",
            "source_url": "https://www.sec.gov/",
            "verified": True,
            "posted": False,
        }
        for i in range(1, 4)
    ]
    BK.save_bank({"facts": facts}, bank_path=bank_path)
    res = POST.post_daily(count=3, dry_run=True, bank_path=bank_path, cards_dir=cards_dir)
    assert res["count"] == 3
    for item in res["posted"]:
        p = Path(item["card"])
        assert p.is_file()
        with Image.open(p) as im:
            assert im.size == (1080, 1080)


def test_draft_new_facts_are_always_unverified(tmp_path: Path):
    bank_path = tmp_path / "facts_bank.json"
    drafts = BK.draft_new_facts(count=3, dry_run=True, bank_path=bank_path)
    assert len(drafts) == 3
    assert all(d["verified"] is False for d in drafts)


def test_github_actions_scheduler_config():
    wf = C.ROOT / ".github" / "workflows" / "daily_channel.yml"
    assert wf.is_file()
    data = yaml.safe_load(wf.read_text(encoding="utf-8"))
    # PyYAML parses `on` as boolean True in YAML 1.1
    triggers = data.get("on") or data.get(True)
    assert triggers is not None
    crons = [s["cron"] for s in triggers["schedule"]]
    assert "0 15 * * *" in crons  # 18:00 Africa/Dar_es_Salaam (UTC+3)
