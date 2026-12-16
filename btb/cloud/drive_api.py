"""Google Drive & Google Docs REST API client for GitHub Actions (zero heavy SDK deps).

Uses OAuth2 refresh-token flow with credentials stored in environment / GitHub Secrets:
  GDRIVE_CLIENT_ID
  GDRIVE_CLIENT_SECRET
  GDRIVE_REFRESH_TOKEN

Folder layout under Drive root `BehindTheBillions/`:
  Inbox/       — user drops / incoming files
  Review/      — finished 1080p MP4s, thumbnails, UPLOAD_KIT.txt
  Published/   — published episodes
  Archive/     — archived projects
  Assets/      — shared brand assets (mascot PNGs, gems)
  Work/<slug>/ — intermediate cloud files (audio, images, scenes, chunks)
"""
from __future__ import annotations

import http.server
import json
import mimetypes
import os
import re
import socketserver
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

from .. import config as C

TOKEN_URL = "https://oauth2.googleapis.com/token"
DRIVE_API = "https://www.googleapis.com/drive/v3"
DRIVE_UPLOAD = "https://www.googleapis.com/upload/drive/v3"
FOLDER_MIME = "application/vnd.google-apps.folder"
GDOC_MIME = "application/vnd.google-apps.document"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive"
ROOT_FOLDER_NAME = "BehindTheBillions"
RESUMABLE_THRESHOLD = 5 * 1024 * 1024  # 5 MB
STANDARD_SUBFOLDERS = ("Inbox", "Review", "Published", "Archive", "Assets", "Work")


def extract_doc_id(url_or_id: str) -> str:
    """Extract a Google Doc or Drive file ID from a URL or raw ID string."""
    s = str(url_or_id or "").strip()
    m = re.search(r"/d/([A-Za-z0-9_-]{10,})", s)
    if m:
        return m.group(1)
    m = re.search(r"[?&]id=([A-Za-z0-9_-]{10,})", s)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{10,}", s):
        return s
    raise ValueError(f"Could not extract Google Doc/Drive ID from: {url_or_id!r}")


class DriveAuthExpiredError(RuntimeError):
    """Raised when Google OAuth refresh_token is expired or revoked (e.g. 7-day Testing mode)."""


class DriveClient:
    """Lightweight OAuth2 Google Drive API v3 client."""

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        refresh_token: str | None = None,
        opener: Any = None,
    ) -> None:
        C.load_env()
        self.client_id = (client_id or os.environ.get("GDRIVE_CLIENT_ID", "")).strip()
        self.client_secret = (client_secret or os.environ.get("GDRIVE_CLIENT_SECRET", "")).strip()
        self.refresh_token = (refresh_token or os.environ.get("GDRIVE_REFRESH_TOKEN", "")).strip()
        self._access_token: str = ""
        self._token_expiry: float = 0.0
        self._folder_cache: dict[tuple[str, ...], str] = {}
        self._opener = opener or urllib.request.urlopen
        # If running in cloud (no custom opener), check Worker D1 for a newer phone-reauthorized refresh token
        if opener is None and not refresh_token:
            self._pull_worker_refresh_token()

    def _pull_worker_refresh_token(self) -> None:
        base = os.environ.get("CLOUD_WORKER_URL", "").strip().rstrip("/")
        key = os.environ.get("PC_WORKER_KEY", "").strip()
        if not base or not key:
            return
        try:
            req = urllib.request.Request(
                f"{base}/pc/gdrive-token",
                headers={"X-PC-Key": key, "User-Agent": "btb-worker/1.0"},
                method="GET",
            )
            with self._opener(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            rt = str(data.get("refresh_token") or "").strip()
            if rt:
                self.refresh_token = rt
        except Exception:
            pass

    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret and self.refresh_token)

    def refresh_access_token(self, force: bool = False) -> str:
        if not force and self._access_token and time.time() < self._token_expiry - 60:
            return self._access_token
        if not self.is_configured():
            raise RuntimeError("Google Drive OAuth secrets (GDRIVE_CLIENT_ID/SECRET/REFRESH_TOKEN) are not set.")
        body = urllib.parse.urlencode({
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "refresh_token": self.refresh_token,
            "grant_type": "refresh_token",
        }).encode("utf-8")
        req = urllib.request.Request(
            TOKEN_URL,
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with self._opener(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")[:400]
            low = err_body.lower()
            if e.code in (400, 401) and ("invalid_grant" in low or "expired" in low or "revoked" in low):
                raise DriveAuthExpiredError(
                    "Google Drive OAuth refresh token has expired or been revoked (7-day Testing mode). Re-authorization required."
                ) from e
            raise RuntimeError(f"Google OAuth token refresh failed ({e.code}): {err_body}") from e
        tok = str(data.get("access_token") or "")
        if not tok:
            raise RuntimeError(f"Google OAuth token refresh failed: {data}")
        self._access_token = tok
        self._token_expiry = time.time() + int(data.get("expires_in", 3600))
        return tok

    def _request(
        self,
        url: str,
        *,
        method: str = "GET",
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: int = 120,
        retry_401: bool = True,
    ) -> tuple[int, dict[str, str], bytes]:
        tok = self.refresh_access_token()
        hdrs = {"Authorization": f"Bearer {tok}"}
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with self._opener(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                resp_hdrs = {k.lower(): v for k, v in dict(getattr(resp, "headers", {})).items()}
                return status, resp_hdrs, resp.read()
        except urllib.error.HTTPError as e:
            if e.code == 401 and retry_401:
                self.refresh_access_token(force=True)
                return self._request(url, method=method, data=data, headers=headers, timeout=timeout, retry_401=False)
            err_body = e.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"Drive API {method} {url} failed ({e.code}): {err_body}") from e

    def _json(self, url: str, *, method: str = "GET", payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        hdrs = {"Content-Type": "application/json"} if payload is not None else None
        _, _, raw = self._request(url, method=method, data=data, headers=hdrs)
        return json.loads(raw.decode("utf-8")) if raw else {}

    def _find_child(self, parent_id: str | None, name: str, mime_type: str | None = None) -> dict[str, Any] | None:
        safe_name = name.replace("\\", "\\\\").replace("'", "\\'")
        clauses = [f"name = '{safe_name}'", "trashed = false"]
        if parent_id:
            clauses.append(f"'{parent_id}' in parents")
        else:
            clauses.append("'root' in parents")
        if mime_type:
            clauses.append(f"mimeType = '{mime_type}'")
        q = urllib.parse.quote(" and ".join(clauses))
        url = f"{DRIVE_API}/files?q={q}&fields=files(id,name,mimeType,size,webViewLink)&pageSize=10"
        data = self._json(url)
        files = data.get("files") or []
        return files[0] if files else None

    def find_or_create_folder(self, path: str | list[str] | tuple[str, ...]) -> str:
        """Ensure folder path under BehindTheBillions/ exists and return its Drive folder ID."""
        if isinstance(path, str):
            parts = [p for p in path.replace("\\", "/").split("/") if p]
        else:
            parts = [str(p) for p in path if str(p)]
        if not parts or parts[0] != ROOT_FOLDER_NAME:
            parts = [ROOT_FOLDER_NAME, *parts]
        key = tuple(parts)
        if key in self._folder_cache:
            return self._folder_cache[key]

        parent_id: str | None = None
        acc: list[str] = []
        for part in parts:
            acc.append(part)
            ck = tuple(acc)
            if ck in self._folder_cache:
                parent_id = self._folder_cache[ck]
                continue
            found = self._find_child(parent_id, part, mime_type=FOLDER_MIME)
            if found:
                fid = found["id"]
            else:
                meta: dict[str, Any] = {"name": part, "mimeType": FOLDER_MIME}
                if parent_id:
                    meta["parents"] = [parent_id]
                created = self._json(f"{DRIVE_API}/files?fields=id,name", method="POST", payload=meta)
                fid = created["id"]
            self._folder_cache[ck] = fid
            parent_id = fid
        assert parent_id is not None
        return parent_id

    def list_files(self, folder_path: str | list[str]) -> list[dict[str, Any]]:
        """List non-trashed files inside a folder under BehindTheBillions/."""
        fid = self.find_or_create_folder(folder_path)
        q = urllib.parse.quote(f"'{fid}' in parents and trashed = false")
        url = f"{DRIVE_API}/files?q={q}&fields=files(id,name,mimeType,size,modifiedTime,webViewLink)&pageSize=200"
        data = self._json(url)
        return list(data.get("files") or [])

    def download_file(self, file_id: str, dest_path: Path) -> Path:
        """Download a binary file from Drive to dest_path."""
        dest_path = Path(dest_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        url = f"{DRIVE_API}/files/{file_id}?alt=media"
        _, _, raw = self._request(url, method="GET", timeout=300)
        dest_path.write_bytes(raw)
        return dest_path

    def export_google_doc(self, doc_url_or_id: str) -> str:
        """Export a Google Doc as plain text (or download directly if it is a .txt/.md file)."""
        fid = extract_doc_id(doc_url_or_id)
        meta = self._json(f"{DRIVE_API}/files/{fid}?fields=id,name,mimeType")
        if meta.get("mimeType") == GDOC_MIME:
            url = f"{DRIVE_API}/files/{fid}/export?mimeType=text/plain"
            _, _, raw = self._request(url, method="GET", timeout=120)
            return raw.decode("utf-8", errors="replace")
        url = f"{DRIVE_API}/files/{fid}?alt=media"
        _, _, raw = self._request(url, method="GET", timeout=120)
        return raw.decode("utf-8", errors="replace")

    def upload_file(
        self,
        local_path: Path,
        remote_folder: str | list[str],
        remote_name: str | None = None,
    ) -> dict[str, Any]:
        """Upload (or overwrite by name) a local file to Drive. Uses resumable upload for > 5 MB."""
        local_path = Path(local_path)
        if not local_path.is_file():
            raise FileNotFoundError(f"Local file not found: {local_path}")
        name = remote_name or local_path.name
        folder_id = self.find_or_create_folder(remote_folder)
        existing = self._find_child(folder_id, name)
        mime, _ = mimetypes.guess_type(name)
        mime = mime or "application/octet-stream"
        size = local_path.stat().st_size

        if size > RESUMABLE_THRESHOLD:
            return self._upload_resumable(local_path, name, folder_id, existing["id"] if existing else None, mime)
        return self._upload_multipart(local_path.read_bytes(), name, folder_id, existing["id"] if existing else None, mime)

    def _upload_multipart(
        self,
        content: bytes,
        name: str,
        folder_id: str,
        existing_id: str | None,
        mime: str,
    ) -> dict[str, Any]:
        boundary = "btb_drive_boundary_7f9a2c"
        meta: dict[str, Any] = {"name": name}
        if not existing_id:
            meta["parents"] = [folder_id]
        parts = [
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode("utf-8"),
            json.dumps(meta).encode("utf-8"),
            f"\r\n--{boundary}\r\nContent-Type: {mime}\r\n\r\n".encode("utf-8"),
            content,
            f"\r\n--{boundary}--\r\n".encode("utf-8"),
        ]
        body = b"".join(parts)
        if existing_id:
            url = f"{DRIVE_UPLOAD}/files/{existing_id}?uploadType=multipart&fields=id,name,size,webViewLink"
            method = "PATCH"
        else:
            url = f"{DRIVE_UPLOAD}/files?uploadType=multipart&fields=id,name,size,webViewLink"
            method = "POST"
        _, _, raw = self._request(
            url,
            method=method,
            data=body,
            headers={"Content-Type": f"multipart/related; boundary={boundary}"},
            timeout=180,
        )
        return json.loads(raw.decode("utf-8"))

    def _upload_resumable(
        self,
        local_path: Path,
        name: str,
        folder_id: str,
        existing_id: str | None,
        mime: str,
        chunk_size: int = 8 * 1024 * 1024,
    ) -> dict[str, Any]:
        meta: dict[str, Any] = {"name": name}
        if not existing_id:
            meta["parents"] = [folder_id]
        if existing_id:
            init_url = f"{DRIVE_UPLOAD}/files/{existing_id}?uploadType=resumable&fields=id,name,size,webViewLink"
            init_method = "PATCH"
        else:
            init_url = f"{DRIVE_UPLOAD}/files?uploadType=resumable&fields=id,name,size,webViewLink"
            init_method = "POST"
        total = local_path.stat().st_size
        _, hdrs, _ = self._request(
            init_url,
            method=init_method,
            data=json.dumps(meta).encode("utf-8"),
            headers={
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Type": mime,
                "X-Upload-Content-Length": str(total),
            },
            timeout=60,
        )
        session_uri = hdrs.get("location")
        if not session_uri:
            raise RuntimeError("Drive resumable upload did not return a Location header.")

        with open(local_path, "rb") as f:
            offset = 0
            while offset < total:
                chunk = f.read(chunk_size)
                end = offset + len(chunk) - 1
                req = urllib.request.Request(
                    session_uri,
                    data=chunk,
                    headers={
                        "Content-Type": mime,
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {offset}-{end}/{total}",
                    },
                    method="PUT",
                )
                try:
                    with self._opener(req, timeout=300) as resp:
                        raw = resp.read()
                        if raw:
                            return json.loads(raw.decode("utf-8"))
                except urllib.error.HTTPError as e:
                    if e.code == 308:
                        offset += len(chunk)
                        continue
                    err_body = e.read().decode("utf-8", errors="replace")[:400]
                    raise RuntimeError(f"Drive resumable chunk failed ({e.code}): {err_body}") from e
                offset += len(chunk)
        raise RuntimeError("Drive resumable upload finished without response metadata.")

    def download_folder(self, remote_folder: str | list[str], local_dir: Path) -> list[Path]:
        """Download all files (non-folders) from remote_folder into local_dir."""
        local_dir = Path(local_dir)
        local_dir.mkdir(parents=True, exist_ok=True)
        out: list[Path] = []
        for item in self.list_files(remote_folder):
            if item.get("mimeType") == FOLDER_MIME:
                continue
            dst = local_dir / item["name"]
            self.download_file(item["id"], dst)
            out.append(dst)
        return out

    def upload_folder(self, local_dir: Path, remote_folder: str | list[str], patterns: tuple[str, ...] = ("*",)) -> list[dict[str, Any]]:
        """Upload matching files from local_dir into remote_folder."""
        local_dir = Path(local_dir)
        if not local_dir.is_dir():
            return []
        uploaded: list[dict[str, Any]] = []
        seen: set[Path] = set()
        for pat in patterns:
            for fp in sorted(local_dir.glob(pat)):
                if fp.is_file() and fp not in seen:
                    seen.add(fp)
                    uploaded.append(self.upload_file(fp, remote_folder))
        return uploaded

    def sync_assets_down(self, root: Path | None = None) -> int:
        """Download shared mascot PNGs from Drive/Assets/mascot/ into assets/mascot/."""
        base = Path(root) if root else C.ROOT
        dst = base / "assets" / "mascot"
        files = self.download_folder(["Assets", "mascot"], dst)
        return len(files)

    def sync_work_down(self, slug: str, root: Path | None = None) -> dict[str, int]:
        """Download Drive/Work/<slug>/{images,thumbs_src,audio,assets} into projects/<slug>/."""
        base = Path(root) if root else C.ROOT
        proj = base / "projects" / slug
        counts: dict[str, int] = {}
        for sub in ("images", "thumbs_src", "audio", "assets"):
            files = self.download_folder(["Work", slug, sub], proj / sub)
            counts[sub] = len(files)
        return counts

    def sync_work_up(self, slug: str, root: Path | None = None) -> dict[str, int]:
        """Upload projects/<slug>/{images,thumbs_src,audio,assets} to Drive/Work/<slug>/."""
        base = Path(root) if root else C.ROOT
        proj = base / "projects" / slug
        counts: dict[str, int] = {}
        for sub in ("images", "thumbs_src", "audio", "assets"):
            up = self.upload_folder(proj / sub, ["Work", slug, sub])
            counts[sub] = len(up)
        return counts


def run_local_oauth_flow(client_secret_path: Path, *, set_gh_secrets: bool = True) -> dict[str, str]:
    """One-time Desktop-app OAuth consent flow using a local browser.

    Reads client_id + client_secret from Google Cloud's downloaded client_secret_*.json,
    opens the consent screen in the default browser, captures the authorization code on
    localhost, exchanges it for a refresh_token, and optionally uploads GDRIVE_CLIENT_ID,
    GDRIVE_CLIENT_SECRET, and GDRIVE_REFRESH_TOKEN directly to GitHub Actions secrets.
    """
    raw = json.loads(Path(client_secret_path).read_text(encoding="utf-8"))
    cfg = raw.get("installed") or raw.get("web") or raw
    client_id = str(cfg["client_id"]).strip()
    client_secret = str(cfg["client_secret"]).strip()

    code_box: dict[str, str] = {}

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in qs:
                code_box["code"] = qs["code"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<h2>Google Drive connected! You can close this tab.</h2>")
            else:
                code_box["error"] = qs.get("error", ["unknown"])[0]
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"<h2>Authorization cancelled or failed.</h2>")

        def log_message(self, format: str, *args: Any) -> None:
            return

    with socketserver.TCPServer(("127.0.0.1", 0), _Handler) as httpd:
        port = httpd.server_address[1]
        redirect_uri = f"http://127.0.0.1:{port}"
        params = urllib.parse.urlencode({
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": DRIVE_SCOPE,
            "access_type": "offline",
            "prompt": "consent",
        })
        auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{params}"
        print(f"Opening Google OAuth consent screen in browser...\n{auth_url}")
        webbrowser.open(auth_url)
        httpd.handle_request()

    if "code" not in code_box:
        raise RuntimeError(f"OAuth failed: {code_box.get('error', 'no code returned')}")

    body = urllib.parse.urlencode({
        "code": code_box["code"],
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }).encode("utf-8")
    req = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        tok_data = json.loads(resp.read().decode("utf-8"))
    refresh_token = str(tok_data.get("refresh_token") or "")
    if not refresh_token:
        raise RuntimeError("Google did not return a refresh_token. Ensure prompt=consent and In Production status.")

    if set_gh_secrets:
        for k, v in (
            ("GDRIVE_CLIENT_ID", client_id),
            ("GDRIVE_CLIENT_SECRET", client_secret),
            ("GDRIVE_REFRESH_TOKEN", refresh_token),
        ):
            subprocess.run(["gh", "secret", "set", k], input=v, text=True, check=True)
        print("Uploaded GDRIVE_CLIENT_ID, GDRIVE_CLIENT_SECRET, and GDRIVE_REFRESH_TOKEN to GitHub Secrets.")

    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
    }
