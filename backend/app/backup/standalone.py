"""Encrypt and upload one backup generation without manufacturing database tables."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

from app.backup.connect import load_env, load_refresh_token
from app.backup.crypto import decrypt_file, encrypt_file
from app.backup.service import build_tree_archive
from app.mfg.dropbox_api import DropboxClient, content_hash
from app.mfg.secrets import load_key

FOLDERS = {
    "database": "/Database",
    "website": "/Website",
    "configuration": "/Configuration",
    "manufacturing": "/Manufacturing Archive",
}


def _client() -> tuple[DropboxClient, bytes]:
    env = load_env()
    token = load_refresh_token(env["MFG_TOKEN_KEY_FILE"])
    key = load_key(env["MFG_BACKUP_KEY_FILE"])
    client = DropboxClient(
        env["MFG_BACKUP_DROPBOX_APP_KEY"],
        env["MFG_BACKUP_DROPBOX_APP_SECRET"],
        token,
        allowed_roots=None,
    )
    client.refresh_access_token()
    return client, key


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def upload_verified(client: DropboxClient, key: bytes, source: Path, remote_path: str, work: Path) -> dict:
    cipher = work / (source.name + ".hbak")
    plaintext_sha = encrypt_file(source, cipher, key)
    payload = cipher.read_bytes()
    uploaded = client.upload(remote_path, payload)
    remote = uploaded.get("path_display") or remote_path
    downloaded = b"".join(client.download_id(uploaded["id"], uploaded["rev"]))
    if downloaded != payload:
        raise SystemExit(f"Downloaded bytes did not match the upload for {source.name}")
    if content_hash(downloaded) != uploaded.get("content_hash"):
        raise SystemExit(f"Dropbox content hash did not match for {source.name}")
    restored = work / (source.name + ".restored")
    restored_sha = decrypt_file(cipher, restored, key)
    if restored_sha != plaintext_sha or _sha256(restored) != plaintext_sha:
        raise SystemExit(f"Decrypted archive did not match for {source.name}")
    cipher.unlink(missing_ok=True)
    return {
        "remote": remote,
        "bytes": len(payload),
        "sha256": plaintext_sha,
        "content_hash": uploaded.get("content_hash"),
        "id_prefix": str(uploaded.get("id", "")).startswith("id:"),
        "restored": str(restored),
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    point, work_text = args
    work = Path(work_text)
    client, key = _client()
    results = {"recovery_point": point}
    database = work / "database.dump"
    if database.is_file():
        results["database"] = upload_verified(client, key, database, f"/Database/{point}-database.hbak", work)
        database.unlink()
        print("database uploaded", results["database"]["bytes"], flush=True)
    website = work / "website.tar"
    repo = Path("/repo")
    if repo.is_dir():
        build_tree_archive(repo, website, None)
        results["website"] = upload_verified(client, key, website, f"/Website/{point}-website.hbak", work)
        website.unlink()
        results["website"].pop("restored", None)
        print("website uploaded", results["website"]["bytes"], flush=True)
    config_dir = work / "config-src"
    config_tar = work / "configuration.tar"
    if config_dir.is_dir():
        build_tree_archive(config_dir, config_tar, None)
        results["configuration"] = upload_verified(client, key, config_tar, f"/Configuration/{point}-configuration.hbak", work)
        config_tar.unlink()
        results["configuration"].pop("restored", None)
        print("configuration uploaded", results["configuration"]["bytes"], flush=True)
    manufacturing = work / "manufacturing.tar"
    store = Path("/mfg-store")
    if store.is_dir():
        build_tree_archive(store, manufacturing, None)
        results["manufacturing"] = upload_verified(
            client, key, manufacturing, f"/Manufacturing Archive/{point}-manufacturing.hbak", work
        )
        manufacturing.unlink()
        results["manufacturing"].pop("restored", None)
        print("manufacturing uploaded", results["manufacturing"]["bytes"], flush=True)
    manifest = work / "manifest.json"
    public = {
        name: {key: value for key, value in item.items() if key != "restored"}
        for name, item in results.items()
        if isinstance(item, dict)
    }
    public["recovery_point"] = point
    manifest.write_text(json.dumps(public, indent=2), encoding="utf-8")
    os.chmod(manifest, 0o600)
    log = client.upload(f"/Backup Logs/{point}-manifest.json", manifest.read_bytes())
    print("manifest", log.get("path_display"), flush=True)
    print(json.dumps(public), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
