"""Official Dropbox HTTP API. No sharing endpoints are called."""

from __future__ import annotations

import json
from typing import Callable, Iterator
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.mfg.dropbox_paths import PathRejected, enforce_roots, normalize_dropbox_path, safe_backup_name
from app.mfg.secrets import redact

API = "https://api.dropboxapi.com"
CONTENT = "https://content.dropboxapi.com"
SCOPES = (
    "account_info.read",
    "files.metadata.read",
    "files.metadata.write",
    "files.content.read",
    "files.content.write",
)
CHUNK = 8 * 1024 * 1024

Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, dict[str, str], bytes]]


class DropboxApiError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def urllib_transport(method: str, url: str, headers: dict[str, str], body: bytes | None):
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=120) as response:
            return response.status, dict(response.headers.items()), response.read()
    except HTTPError as exc:
        payload = exc.read()
        return exc.code, dict(exc.headers.items()), payload
    except URLError as exc:
        raise DropboxApiError("Dropbox could not be reached") from exc


def _error_text(payload: bytes, secrets: list[str]) -> str:
    try:
        body = json.loads(payload.decode("utf-8"))
        message = str(body.get("error_summary") or body.get("error") or "Dropbox request failed")
    except Exception:
        message = "Dropbox request failed"
    return redact(message, secrets)


class DropboxClient:
    def __init__(
        self,
        app_key: str,
        app_secret: str,
        refresh_token: str,
        *,
        transport: Transport | None = None,
        allowed_roots: list[str] | None = None,
        chunk_size: int = CHUNK,
        on_token: Callable[[str], None] | None = None,
    ):
        self.app_key = app_key
        self.app_secret = app_secret
        self.refresh_token = refresh_token
        self.transport = transport or urllib_transport
        self.allowed_roots = allowed_roots
        self.chunk_size = chunk_size
        self.on_token = on_token
        self._access = ""

    def _secrets(self) -> list[str]:
        return [self.app_secret, self.refresh_token, self._access]

    def _guard(self, path: str) -> str:
        if self.allowed_roots is None:
            return normalize_dropbox_path(path)
        return enforce_roots(path, self.allowed_roots)

    def _send(self, method: str, url: str, headers: dict[str, str], body: bytes | None, retry: bool = True):
        status, response_headers, payload = self.transport(method, url, headers, body)
        if status == 429 and retry:
            import time

            delay = response_headers.get("Retry-After") or response_headers.get("retry-after") or "1"
            try:
                time.sleep(min(int(str(delay)), 5))
            except ValueError:
                time.sleep(1)
            return self._send(method, url, headers, body, retry=False)
        if status == 401 and retry and self.refresh_token:
            self.refresh_access_token()
            headers = dict(headers)
            headers["Authorization"] = f"Bearer {self._access}"
            return self._send(method, url, headers, body, retry=False)
        if status >= 400:
            raise DropboxApiError(_error_text(payload, self._secrets()), 502 if status >= 500 else 400)
        return response_headers, payload

    def refresh_access_token(self) -> None:
        body = urlencode_bytes(
            {
                "grant_type": "refresh_token",
                "refresh_token": self.refresh_token,
                "client_id": self.app_key,
                "client_secret": self.app_secret,
            }
        )
        headers, payload = self._send(
            "POST",
            f"{API}/oauth2/token",
            {"Content-Type": "application/x-www-form-urlencoded"},
            body,
            retry=False,
        )
        del headers
        data = json.loads(payload.decode("utf-8"))
        self._access = str(data.get("access_token") or "")
        rotated = data.get("refresh_token")
        if rotated and rotated != self.refresh_token:
            self.refresh_token = str(rotated)
            if self.on_token:
                self.on_token(self.refresh_token)
        if not self._access:
            raise DropboxApiError("Dropbox did not return an access token", 502)

    def _auth(self) -> dict[str, str]:
        if not self._access:
            self.refresh_access_token()
        return {"Authorization": f"Bearer {self._access}"}

    def rpc(self, endpoint: str, payload: dict) -> dict:
        headers = self._auth()
        headers["Content-Type"] = "application/json"
        _headers, body = self._send("POST", f"{API}/2/{endpoint}", headers, json.dumps(payload).encode("utf-8"))
        if not body:
            return {}
        return json.loads(body.decode("utf-8"))

    def account(self) -> dict:
        data = self.rpc("users/get_current_account", {})
        name = ((data.get("name") or {}).get("display_name")) or ""
        return {"account_id": data.get("account_id") or "", "label": name}

    def space_usage(self) -> dict:
        data = self.rpc("users/get_space_usage", {})
        allocation = data.get("allocation") or {}
        allocated = int(allocation.get("allocated") or 0)
        used = int(data.get("used") or 0)
        return {"used": used, "allocated": allocated, "available": max(allocated - used, 0)}

    def list_folder_start(self, path: str, *, recursive: bool = False) -> dict:
        folder = self._guard(path) if path else ("" if self.allowed_roots is None else self._guard(path))
        if path:
            folder = self._guard(path)
        return self.rpc(
            "files/list_folder",
            {"path": folder, "recursive": recursive, "include_deleted": True, "limit": 2000},
        )

    def list_folder_continue(self, cursor: str) -> dict:
        return self.rpc("files/list_folder/continue", {"cursor": cursor})

    def list_folder(self, path: str, *, recursive: bool = False) -> list[dict]:
        result = self.list_folder_start(path, recursive=recursive)
        entries = list(result.get("entries") or [])
        while result.get("has_more"):
            result = self.list_folder_continue(result.get("cursor") or "")
            entries.extend(result.get("entries") or [])
        return entries

    def iter_folder_pages(
        self,
        path: str,
        *,
        recursive: bool = False,
        cursor: str | None = None,
    ):
        """Yield (entries, page_cursor, has_more) for resumable crawls."""
        result = self.list_folder_continue(cursor) if cursor else self.list_folder_start(path, recursive=recursive)
        while True:
            entries = list(result.get("entries") or [])
            page_cursor = str(result.get("cursor") or "")
            has_more = bool(result.get("has_more"))
            yield entries, page_cursor, has_more
            if not has_more:
                break
            result = self.list_folder_continue(page_cursor)

    def metadata(self, path: str) -> dict:
        folder = self._guard(path)
        return self.rpc("files/get_metadata", {"path": folder})

    def create_folder(self, path: str) -> dict:
        folder = self._guard(path)
        return self.rpc("files/create_folder_v2", {"path": folder, "autorename": False})

    def download_id(self, remote_id: str, rev: str) -> Iterator[bytes]:
        if not str(remote_id).startswith("id:"):
            raise DropboxApiError("A stable Dropbox id is required", 400)
        arg = json.dumps({"path": f"rev:{rev}"})
        headers = self._auth()
        headers["Dropbox-API-Arg"] = arg
        _response_headers, payload = self._send("POST", f"{CONTENT}/2/files/download", headers, b"")
        yield payload

    def upload(self, path: str, payload: bytes, *, mode: str = "add") -> dict:
        folder = self._guard(path)
        chunks = _split(payload, self.chunk_size)
        write_mode = "overwrite" if mode == "overwrite" else "add"
        if len(chunks) == 1:
            arg = json.dumps({"path": folder, "mode": write_mode, "autorename": write_mode == "add", "mute": True})
            headers = self._auth()
            headers["Content-Type"] = "application/octet-stream"
            headers["Dropbox-API-Arg"] = arg
            _headers, body = self._send("POST", f"{CONTENT}/2/files/upload", headers, chunks[0])
            return json.loads(body.decode("utf-8"))
        headers = self._auth()
        headers["Content-Type"] = "application/octet-stream"
        headers["Dropbox-API-Arg"] = json.dumps({"close": False})
        _headers, body = self._send("POST", f"{CONTENT}/2/files/upload_session/start", headers, chunks[0])
        session = json.loads(body.decode("utf-8"))["session_id"]
        offset = len(chunks[0])
        for piece in chunks[1:-1]:
            headers = self._auth()
            headers["Content-Type"] = "application/octet-stream"
            headers["Dropbox-API-Arg"] = json.dumps({"cursor": {"session_id": session, "offset": offset}, "close": False})
            self._send("POST", f"{CONTENT}/2/files/upload_session/append_v2", headers, piece)
            offset += len(piece)
        headers = self._auth()
        headers["Content-Type"] = "application/octet-stream"
        headers["Dropbox-API-Arg"] = json.dumps(
            {
                "cursor": {"session_id": session, "offset": offset},
                "commit": {"path": folder, "mode": write_mode, "autorename": write_mode == "add", "mute": True},
            }
        )
        _headers, body = self._send("POST", f"{CONTENT}/2/files/upload_session/finish", headers, chunks[-1])
        return json.loads(body.decode("utf-8"))

    def upload_backup(self, recovery_point: str, filename: str, payload: bytes) -> dict:
        path = safe_backup_name(recovery_point, filename)
        previous = self.allowed_roots
        self.allowed_roots = [f"/{recovery_point}"]
        try:
            return self.upload(path, payload)
        finally:
            self.allowed_roots = previous

    def delete_backup_generation(self, recovery_point: str, filename: str) -> None:
        """Remove an old backup object. This is never used for manufacturing files."""
        path = safe_backup_name(recovery_point, filename)
        self.rpc("files/delete_v2", {"path": path})

    def file_metadata(self, path: str) -> dict:
        return self.rpc("files/get_metadata", {"path": path})


def _split(payload: bytes, size: int) -> list[bytes]:
    return [payload[index : index + size] for index in range(0, len(payload), size)] or [b""]


def urlencode_bytes(values: dict[str, str]) -> bytes:
    from urllib.parse import urlencode

    return urlencode(values).encode("utf-8")


def authorize_url(*, app_key: str, redirect_uri: str, state: str, code_challenge: str) -> str:
    from urllib.parse import urlencode

    query = urlencode(
        {
            "client_id": app_key,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "state": state,
            "token_access_type": "offline",
            "scope": " ".join(SCOPES),
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"https://www.dropbox.com/oauth2/authorize?{query}"


def exchange_code(
    *,
    app_key: str,
    app_secret: str,
    code: str,
    redirect_uri: str,
    code_verifier: str,
    transport: Transport | None = None,
) -> str:
    sender = transport or urllib_transport
    body = urlencode_bytes(
        {
            "grant_type": "authorization_code",
            "code": code,
            "client_id": app_key,
            "client_secret": app_secret,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
        }
    )
    status, _headers, payload = sender(
        "POST",
        f"{API}/oauth2/token",
        {"Content-Type": "application/x-www-form-urlencoded"},
        body,
    )
    if status >= 400:
        raise DropboxApiError(redact("Dropbox authorization failed", [app_secret, code]), 400)
    data = json.loads(payload.decode("utf-8"))
    token = str(data.get("refresh_token") or "")
    if not token:
        raise DropboxApiError("Dropbox did not grant offline access", 400)
    return token


def content_hash(payload: bytes, block: int = 4 * 1024 * 1024) -> str:
    """Dropbox content hash: SHA-256 of the SHA-256 of each 4 MiB block."""
    import hashlib

    hashes = b""
    for index in range(0, max(len(payload), 1), block):
        piece = payload[index : index + block]
        if not piece and payload:
            break
        hashes += hashlib.sha256(piece).digest()
        if not payload:
            break
    if not payload:
        hashes = hashlib.sha256(b"").digest()
    return hashlib.sha256(hashes).hexdigest()
