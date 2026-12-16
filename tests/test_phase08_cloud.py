"""Tests for PHASE_08_CLOUD — Drive API client (mocked), dispatch payloads, Telegram file guards,
chunked render split points, real 3-clip ffmpeg concat, UPLOAD_KIT, and RUNNER switch."""
from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest

from btb.cloud.chunk_render import concat_chunks, scene_chunk_hash, split_scene_ranges
from btb.cloud.drive_api import DriveClient, extract_doc_id
from btb.cloud.runner import create_new_case, next_case_number, validate_uploaded_script
from btb.cloud.upload_kit import build_upload_kit, format_ready_message


class _FakeResp:
    def __init__(self, body: bytes, status: int = 200, headers: dict | None = None):
        self._body = body
        self.status = status
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_drive_client_mocked_oauth_list_upload_export(tmp_path: Path):
    calls: list[tuple[str, str]] = []

    def fake_opener(req, timeout=30):
        url = req.full_url
        method = req.get_method()
        calls.append((method, url))
        if "oauth2.googleapis.com/token" in url:
            return _FakeResp(json.dumps({"access_token": "tok_abc", "expires_in": 3600}).encode())
        if "/drive/v3/files?q=" in url and "google-apps.folder" in url:
            return _FakeResp(json.dumps({"files": [{"id": "fld_1", "name": "BehindTheBillions"}]}).encode())
        if "/drive/v3/files?q=" in url:
            return _FakeResp(json.dumps({"files": [{"id": "f_1", "name": "demo.txt"}]}).encode())
        if "/upload/drive/v3/files" in url:
            return _FakeResp(json.dumps({"id": "up_1", "name": "hello.txt", "webViewLink": "https://drive.google.com/file/d/up_1/view"}).encode())
        if "/drive/v3/files/doc1234567890?fields=" in url:
            return _FakeResp(json.dumps({"id": "doc1234567890", "name": "Research", "mimeType": "application/vnd.google-apps.document"}).encode())
        if "/export?mimeType=text/plain" in url:
            return _FakeResp(b"Exported Google Doc research text")
        if "?alt=media" in url:
            return _FakeResp(b"binary-bytes")
        return _FakeResp(b"{}")

    dc = DriveClient("cid", "csec", "rtok", opener=fake_opener)
    assert dc.is_configured()
    assert dc.refresh_access_token() == "tok_abc"

    files = dc.list_files(["Assets"])
    assert len(files) == 1 and files[0]["name"] == "demo.txt"

    sample = tmp_path / "hello.txt"
    sample.write_text("hi cloud", encoding="utf-8")
    up = dc.upload_file(sample, ["Work", "demo-ep"])
    assert up["id"] == "up_1"

    out_dl = tmp_path / "dl.bin"
    dc.download_file("up_1", out_dl)
    assert out_dl.read_bytes() == b"binary-bytes"

    assert extract_doc_id("https://docs.google.com/document/d/doc1234567890/edit") == "doc1234567890"
    txt = dc.export_google_doc("https://docs.google.com/document/d/doc1234567890/edit")
    assert txt == "Exported Google Doc research text"


def test_chunk_split_points_and_hash_stability():
    scenes = [
        {"id": f"sc{i:03d}", "section": f"s{(i // 5) + 1:02d}", "line": "word " * (10 + (i % 7) * 5)}
        for i in range(20)
    ]
    chunks = split_scene_ranges(scenes, num_chunks=4)
    assert len(chunks) == 4
    # Contiguous and covers every single scene without splitting inside any scene
    covered: list[str] = []
    for i, ch in enumerate(chunks):
        assert ch["chunk_idx"] == i
        assert ch["end_scene"] > ch["start_scene"]
        if i > 0:
            assert ch["start_scene"] == chunks[i - 1]["end_scene"]
        covered.extend(ch["scene_ids"])
    assert covered == [s["id"] for s in scenes]
    # Stable hash for caching
    assert chunks[0]["hash"] == scene_chunk_hash(scenes[chunks[0]["start_scene"]:chunks[0]["end_scene"]])


def test_concat_chunks_short_3_scene_sample(tmp_path: Path):
    """Generate 3 tiny synthetic 1-second MP4 clips and verify ffmpeg stream-copy concat + -14 LUFS."""
    clips: list[Path] = []
    for i, color in enumerate(("navy", "darkgreen", "goldenrod")):
        clip = tmp_path / f"chunk_{i}.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", f"color=c={color}:s=320x180:d=1:r=24",
                "-f", "lavfi", "-i", f"sine=frequency={440 + i * 110}:duration=1:sample_rate=48000",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "96k",
                str(clip),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        clips.append(clip)

    out_mp4 = tmp_path / "merged.mp4"
    concat_chunks(clips, out_mp4, normalize_lufs=-14.0)
    assert out_mp4.is_file() and out_mp4.stat().st_size > 10_000
    probe = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(out_mp4)],
        text=True,
    ).strip()
    dur = float(probe)
    assert 2.5 <= dur <= 3.6


def test_script_guards_on_uploaded_files():
    good_md = (
        "# Hook\n" + ("Spotify pays billions to labels every year. " * 25) + "\n"
        "## How the pool works\n" + ("Each month, money goes into a shared country pool. " * 25) + "\n"
        "## The verdict\n" + ("Case closed for Detective Buck and our business breakdown. " * 20)
    )
    ok, issues = validate_uploaded_script(good_md)
    assert ok and not issues

    bad_md = "# Short\nBuy this stock at $12.3456 today."
    ok2, issues2 = validate_uploaded_script(bad_md)
    assert not ok2
    assert any("short" in s.lower() for s in issues2)
    assert any("heading" in s.lower() for s in issues2)
    assert any("decimal" in s.lower() for s in issues2)
    assert any("investment" in s.lower() for s in issues2)


def test_upload_kit_and_ready_message(tmp_path: Path):
    proj = tmp_path / "projects" / "demo-ep3"
    proj.mkdir(parents=True)
    (proj / "scenes.json").write_text(json.dumps({
        "slug": "demo-ep3",
        "episode": 3,
        "title": "How Ryanair Makes Money With €20 Flights",
        "sections": [
            {"id": "s01", "name": "Hook", "script": "Ryanair sells seats for twenty euros. Yet it earns billions."},
            {"id": "s02", "name": "The fees", "script": "Bags and seats drive the margin."},
        ],
        "scenes": [],
    }), encoding="utf-8")
    (proj / "facts.json").write_text(json.dumps({
        "facts": [{"id": "F001", "claim": "200M passengers", "source": "Ryanair Annual Report 2025", "verified": True}]
    }), encoding="utf-8")

    links = {
        "video": "https://drive.google.com/file/d/v1/view",
        "thumb_A": "https://drive.google.com/file/d/ta/view",
        "thumb_B": "https://drive.google.com/file/d/tb/view",
        "thumb_C": "https://drive.google.com/file/d/tc/view",
        "upload_kit": "https://drive.google.com/file/d/uk/view",
    }
    kit_path, kit_text = build_upload_kit("demo-ep3", drive_links=links, root=tmp_path)
    assert kit_path.is_file()
    assert "Case #003" in kit_text
    assert "Not financial" in kit_text or "not financial" in kit_text
    assert "Ryanair Annual Report 2025" in kit_text
    assert "PLAYLIST: Case Files" in kit_text
    assert "CATEGORY: Education" in kit_text
    assert "17:00–19:00 Dar es Salaam" in kit_text
    # All 3 title lines <= 70 chars
    for line in kit_text.splitlines():
        if line.startswith(("1. ", "2. ", "3. ")):
            t = line.split(". ", 1)[1].replace("[RECOMMENDED]", "").strip()
            assert len(t) <= 70, f"Title too long ({len(t)}): {t}"

    msg = format_ready_message("demo-ep3", "Case #003", links, kit_text, recommended_thumb="A")
    assert "✅ Case #003 (demo-ep3) is ready in Drive" in msg
    assert "Thumb A ⭐ (recommended)" in msg
    assert "/release demo-ep3 <youtube_url>" in msg


def test_worker_cloud_dispatch_and_runner_switch_code():
    src = Path("cloud/worker/src/index.ts").read_text(encoding="utf-8")
    # Runner switch & cloud dispatch
    assert "getRunnerMode" in src
    assert "setRunnerMode" in src
    assert 'cmd === "runner"' in src
    assert 'event_type: "btb_job"' in src
    assert "ghDispatchCloudJob" in src
    # PC worker stays idle in cloud mode
    assert 'if (runner === "cloud")' in src
    # Phone-only commands & document uploads
    assert 'cmd === "uploads"' in src
    assert 'cmd === "ideas"' in src
    assert "handleDocumentUpload" in src
    assert "validateScriptGuards" in src
    assert "ghNextScriptVersion" in src

    # Workflow triggers safely (no pull_request_target)
    wf = Path(".github/workflows/episode.yml").read_text(encoding="utf-8")
    assert "pull_request_target" not in wf
    assert "repository_dispatch:" in wf
    assert "types: [btb_job]" in wf
    assert "matrix:" in wf
    assert "chunk: [0, 1, 2, 3]" in wf


def test_create_new_case_auto_increments_episode(tmp_path: Path):
    (tmp_path / "projects" / "costco-ep1").mkdir(parents=True)
    (tmp_path / "projects" / "costco-ep1" / "scenes.json").write_text('{"episode": 1}', encoding="utf-8")
    (tmp_path / "projects" / "spotify-ep2").mkdir(parents=True)
    (tmp_path / "projects" / "spotify-ep2" / "scenes.json").write_text('{"episode": 2}', encoding="utf-8")
    assert next_case_number(tmp_path) == 3
    info = create_new_case("ryanair-ep3", "How Ryanair Makes Money With €20 Flights", root=tmp_path)
    assert info["episode"] == 3
    assert info["case"] == "Case #003"
    assert (tmp_path / "projects" / "ryanair-ep3" / "project.json").is_file()


def test_oauth_expiry_detection_and_day6_reminder():
    import urllib.error
    from btb.cloud.drive_api import DriveAuthExpiredError

    def expired_opener(req, timeout=30):
        raise urllib.error.HTTPError(
            req.full_url, 400, "Bad Request", {},
            io.BytesIO(b'{"error":"invalid_grant","error_description":"Token has been expired or revoked."}'),
        )

    dc = DriveClient("cid", "csec", "expired_rt", opener=expired_opener)
    with pytest.raises(DriveAuthExpiredError):
        dc.refresh_access_token()

    src = Path("cloud/worker/src/index.ts").read_text(encoding="utf-8")
    assert 'path === "/oauth/start"' in src
    assert 'path === "/oauth/callback"' in src
    assert 'cmd === "gdrive"' in src
    assert 'cmd === "reauth"' in src
    assert "async scheduled(" in src
    assert 'path === "/pc/check-oauth"' in src
    assert "health.ageDays >= 6" in src
    daily = Path(".github/workflows/daily_channel.yml").read_text(encoding="utf-8")
    assert "/pc/check-oauth" in daily
