"""Private manufacturing file store. Content never goes in PostgreSQL or the git tree."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

STRUCTURED_DOCUMENT_EXTENSIONS = {"csv", "json"}
STRUCTURED_DOCUMENT_MAX_BYTES = 8 * 1024 * 1024

STORAGE_KEY_RE = re.compile(r"^[a-f0-9]{2}/[a-f0-9]{64}$")
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")

EXECUTABLE_PREFIXES = (b"MZ", b"\x7fELF", b"#!")


class StorageError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def storage_root(configured: str) -> Path:
    raw = (configured or "").strip()
    if not raw:
        raise StorageError("Manufacturing file storage is not configured", 503)
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        root.mkdir(parents=True, exist_ok=True)
    incoming = root / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(root, 0o750)
    except OSError:
        pass
    return root


def safe_storage_path(root: Path, storage_key: str) -> Path:
    if not STORAGE_KEY_RE.fullmatch(storage_key or ""):
        raise StorageError("Invalid storage key", 400)
    root = root.resolve()
    path = (root / storage_key).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise StorageError("Invalid storage key", 400) from exc
    return path


def original_filename(raw: str | None) -> str:
    name = (raw or "").replace("\\", "/").split("/")[-1].strip()
    name = SAFE_NAME_RE.sub("_", name).strip(" .")
    if not name or name in {".", ".."}:
        name = "upload"
    return name[:255]


def extension_of(filename: str) -> str:
    suffix = Path(filename).suffix.lower().lstrip(".")
    if not suffix or len(suffix) > 16:
        raise StorageError("This file needs a recognized extension")
    return suffix


def _looks_executable(blob: bytes) -> bool:
    head = blob[:8]
    return any(head.startswith(prefix) for prefix in EXECUTABLE_PREFIXES)


_EXT_MODE = {
    "png": "png",
    "jpg": "jpeg",
    "jpeg": "jpeg",
    "gif": "gif",
    "webp": "webp",
    "tif": "tiff",
    "tiff": "tiff",
    "pdf": "pdf",
    "svg": "svg",
    "dxf": "dxf",
    "glb": "glb",
    "gltf": "gltf",
    "mp4": "mp4",
    "mov": "mov",
    "webm": "webm",
    "txt": "text",
    "csv": "structured_text",
    "json": "structured_text",
    "ai": "vector",
    "eps": "vector",
}


def sniff_extension(ext: str, blob: bytes) -> str:
    """Return a MIME type, or raise when the bytes do not match the extension.

    SVG is stored as an opaque attachment so the browser does not render it.
    Proprietary CAD and stitch files are accepted when they are not executables.
    """
    if not blob:
        raise StorageError("Empty file")
    mode = _EXT_MODE.get(ext, "proprietary")
    if mode == "png":
        if not blob.startswith(b"\x89PNG\r\n\x1a\n"):
            raise StorageError("File content is not a PNG")
        return "image/png"
    if mode == "jpeg":
        if blob[:3] != b"\xff\xd8\xff":
            raise StorageError("File content is not a JPEG")
        return "image/jpeg"
    if mode == "gif":
        if blob[:6] not in (b"GIF87a", b"GIF89a"):
            raise StorageError("File content is not a GIF")
        return "image/gif"
    if mode == "webp":
        if not (blob[:4] == b"RIFF" and blob[8:12] == b"WEBP"):
            raise StorageError("File content is not a WebP")
        return "image/webp"
    if mode == "tiff":
        if blob[:4] not in (b"II*\x00", b"MM\x00*"):
            raise StorageError("File content is not a TIFF")
        return "image/tiff"
    if mode == "pdf":
        if not blob.startswith(b"%PDF"):
            raise StorageError("File content is not a PDF")
        return "application/pdf"
    if mode == "glb":
        if not blob.startswith(b"glTF"):
            raise StorageError("File content is not a GLB")
        return "model/gltf-binary"
    if mode == "gltf":
        if not (blob.lstrip().startswith(b"{") and b'"asset"' in blob[:400].lower()):
            raise StorageError("File content is not glTF")
        return "model/gltf+json"
    if mode == "mp4":
        if not (len(blob) >= 8 and blob[4:8] == b"ftyp"):
            raise StorageError("File content is not an MP4")
        return "video/mp4"
    if mode == "mov":
        if not (len(blob) >= 8 and blob[4:8] == b"ftyp"):
            raise StorageError("File content is not a QuickTime movie")
        return "video/quicktime"
    if mode == "webm":
        if not blob.startswith(b"\x1a\x45\xdf\xa3"):
            raise StorageError("File content is not a WebM")
        return "video/webm"
    if mode == "svg":
        text = blob[:4096].lstrip().decode("utf-8", errors="ignore").lower()
        if "<svg" not in text:
            raise StorageError("File content is not SVG")
        return "application/octet-stream"
    if mode == "dxf":
        text = blob[:300].decode("latin-1", errors="ignore").lstrip()
        if not (text.startswith("0") or "SECTION" in text[:200].upper()):
            raise StorageError("File content is not a DXF")
        return "application/dxf"
    if mode == "structured_text":
        try:
            content = blob.decode("utf-8-sig")
            if not content.strip() or "\x00" in content or _looks_executable(blob):
                raise ValueError("Invalid document text")
            if ext == "json" and not isinstance(json.loads(content), (dict, list)):
                raise ValueError("Expected a JSON object or array")
        except (ValueError, RecursionError) as exc:
            raise StorageError(f"Invalid {ext.upper()} evidence document") from exc
        return "application/json" if ext == "json" else "text/csv"
    if mode == "text":
        if b"\x00" in blob[:512]:
            raise StorageError("Text file contains binary data")
        return "text/plain"
    if mode == "vector":
        if _looks_executable(blob):
            raise StorageError("Executable content is not accepted")
        if blob.startswith(b"%PDF"):
            return "application/pdf"
        if blob.startswith(b"%!PS"):
            return "application/postscript"
        return "application/octet-stream"
    if _looks_executable(blob):
        raise StorageError("Executable content is not accepted")
    return "application/octet-stream"


def download_headers(mime: str, filename: str) -> dict[str, str]:
    """SVG and unknown types download as attachments and are not rendered inline."""
    safe = original_filename(filename).replace('"', "")
    inline_ok = mime in {"image/png", "image/jpeg", "image/webp", "image/gif", "application/pdf"}
    disposition = "inline" if inline_ok else "attachment"
    return {
        "Content-Disposition": f'{disposition}; filename="{safe}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }


async def write_upload(root: Path, upload, max_bytes: int, ext: str) -> tuple[str, int, str, bool, str]:
    """Stream to a temp file, hash, sniff, and publish by content address.

    Returns sha256, size, storage_key, created_new, mime.
    The temp file is removed on every failure, including a failed content check.
    """
    incoming = root / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    tmp = incoming / f".{os.getpid()}.{os.urandom(8).hex()}"
    hasher = hashlib.sha256()
    size = 0
    prefix = b""
    try:
        with tmp.open("wb") as out:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise StorageError("File exceeds the size limit for this category", 413)
                if len(prefix) < 4096:
                    prefix += chunk[: 4096 - len(prefix)]
                hasher.update(chunk)
                out.write(chunk)
        if size == 0:
            raise StorageError("Empty file")
        if ext in STRUCTURED_DOCUMENT_EXTENSIONS:
            if size > STRUCTURED_DOCUMENT_MAX_BYTES:
                raise StorageError("Evidence document exceeds the size limit", 413)
            prefix = tmp.read_bytes()
        mime = sniff_extension(ext, prefix)
        digest = hasher.hexdigest()
        key = f"{digest[:2]}/{digest}"
        dest = safe_storage_path(root, key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_file():
            tmp.unlink(missing_ok=True)
            return digest, size, key, False, mime
        os.replace(tmp, dest)
        try:
            os.chmod(dest, 0o640)
        except OSError:
            pass
        return digest, size, key, True, mime
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def discard_new_blob(root: Path, storage_key: str, created_new: bool) -> None:
    if not created_new:
        return
    try:
        path = safe_storage_path(root, storage_key)
    except StorageError:
        return
    path.unlink(missing_ok=True)
