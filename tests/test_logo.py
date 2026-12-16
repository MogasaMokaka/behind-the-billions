"""Phase Logo tests — Wikidata/Wikimedia Commons logo fetcher (mocked network) + approval gate."""
from __future__ import annotations

import io
import json
from pathlib import Path

from PIL import Image

from btb.gemini import steps as GSTEPS
from btb.thumbs import compose as THUMBS
from btb.thumbs import logo as LOGO


def _make_sample_png_bytes() -> bytes:
    buf = io.BytesIO()
    im = Image.new("RGBA", (400, 140), (0, 0, 0, 0))
    for x in range(40, 360):
        for y in range(20, 120):
            im.putpixel((x, y), (227, 24, 55, 255))
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_logo_fetch_costco_p154_and_approval_gate(tmp_path: Path):
    png_bytes = _make_sample_png_bytes()
    svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="140"><rect width="400" height="140" fill="red"/></svg>'

    def fake_get_json(url: str):
        if "wbsearchentities" in url:
            return {
                "search": [
                    {"id": "Q715583", "label": "Costco", "description": "American multinational warehouse club retail corporation"},
                    {"id": "Q999999", "label": "Costco (disambiguation)", "description": "Wikimedia disambiguation page"},
                ]
            }
        if "wbgetentities" in url:
            return {
                "entities": {
                    "Q715583": {
                        "claims": {
                            "P154": [{"mainsnak": {"datavalue": {"value": "Costco_Wholesale_logo_2010-10-26.svg"}}}]
                        }
                    }
                }
            }
        if "imageinfo" in url:
            return {
                "query": {
                    "pages": {
                        "123": {
                            "imageinfo": [{
                                "url": "https://upload.wikimedia.org/wikipedia/commons/costco.svg",
                                "thumburl": "https://upload.wikimedia.org/wikipedia/commons/thumb/costco.svg/1024px-costco.svg.png",
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Costco_Wholesale_logo_2010-10-26.svg",
                                "extmetadata": {"LicenseShortName": {"value": "Public domain (trademarked)"}},
                            }]
                        }
                    }
                }
            }
        raise AssertionError(f"Unexpected URL: {url}")

    def fake_get_bytes(url: str) -> bytes:
        return svg_bytes if url.endswith(".svg") else png_bytes

    GSTEPS.run_make("costco-logo-test", "How Costco makes money", dry_run=True, root=tmp_path)
    res = LOGO.fetch_company_logo(
        "costco-logo-test", "Costco", root=tmp_path,
        get_json=fake_get_json, get_bytes=fake_get_bytes,
    )
    assert res["status"] == "ok"
    logo_png = Path(res["logo_png"])
    assert logo_png.is_file()
    with Image.open(logo_png) as im:
        assert im.mode == "RGBA"
        assert max(im.size) == 1024

    src_meta = json.loads(Path(res["logo_source"]).read_text(encoding="utf-8"))
    assert src_meta["wikidata_id"] == "Q715583"
    assert src_meta["approved"] is False

    # Before approval: thumbnail must NOT include the logo
    th_before = THUMBS.generate_thumbnails("costco-logo-test", root=tmp_path)
    assert th_before["variants"][0]["logo_box"] is None

    # After Telegram ✅ approval: thumbnail includes logo with <= 18% width and zero overlap
    LOGO.approve_logo("costco-logo-test", approved=True, root=tmp_path)
    th_after = THUMBS.generate_thumbnails("costco-logo-test", root=tmp_path)
    v0 = th_after["variants"][0]
    assert v0["logo_box"] is not None
    lx1, ly1, lx2, ly2 = v0["logo_box"]
    tx1, ty1, tx2, ty2 = v0["text_box"]
    mx1, my1, mx2, my2 = v0["mascot_box"]
    assert (lx2 - lx1) <= int(1280 * 0.18) + 1
    assert not (lx1 < tx2 and lx2 > tx1 and ly1 < ty2 and ly2 > ty1)
    assert not (lx1 < mx2 and lx2 > mx1 and ly1 < my2 and ly2 > my1)


def test_logo_fetch_ambiguous_returns_top3(tmp_path: Path):
    def fake_get_json(url: str):
        return {
            "search": [
                {"id": "Q188920", "label": "Delta", "description": "American major airline company"},
                {"id": "Q5254624", "label": "Delta", "description": "American faucet manufacturing company"},
                {"id": "Q123", "label": "Delta", "description": "Greek letter"},
            ]
        }

    res = LOGO.fetch_company_logo("delta-test", "Delta", root=tmp_path, get_json=fake_get_json)
    assert res["status"] == "ambiguous"
    assert len(res["candidates"]) == 3


def test_logo_fetch_missing_p154_asks_for_file(tmp_path: Path):
    def fake_get_json(url: str):
        if "wbsearchentities" in url:
            return {"search": [{"id": "Q42", "label": "TinyCo", "description": "small software company"}]}
        return {"entities": {"Q42": {"claims": {}}}}

    res = LOGO.fetch_company_logo("tiny-test", "TinyCo", root=tmp_path, get_json=fake_get_json)
    assert res["status"] == "not_found"
    assert "/logo tiny-test" in res["message"]
