"""Authorize the backup Dropbox app from a private terminal.

The refresh token is encrypted outside Git and outside the manufacturing database.
Nothing secret is printed.
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
import stat
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from app.mfg.dropbox_api import DropboxApiError, DropboxClient, authorize_url, exchange_code
from app.mfg.secrets import decrypt_token, encrypt_token, load_key

ENV_PATH = Path("/home/ubuntu/hoodoo-secrets/manufacturing.env")
SECRETS = Path("/home/ubuntu/hoodoo-secrets")
PURPOSES = {
    "backup": {
        "key": "MFG_BACKUP_DROPBOX_APP_KEY",
        "secret": "MFG_BACKUP_DROPBOX_APP_SECRET",
        "redirect": "https://www.hoodooak.com/api/mfg/dropbox/backups/callback",
        "token": SECRETS / "backup-refresh.bin",
        "label": "Hoodoo Backups",
    },
    "manufacturing": {
        "key": "MFG_DROPBOX_APP_KEY",
        "secret": "MFG_DROPBOX_APP_SECRET",
        "redirect": "https://www.hoodooak.com/api/mfg/dropbox/manufacturing/callback",
        "token": SECRETS / "manufacturing-refresh.bin",
        "label": "Hoodoo Manufacturing",
    },
}


def load_env(path: Path = ENV_PATH) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value
    return values


def save_refresh_token(token: str, key_file: str, path: Path = PURPOSES["backup"]["token"]) -> None:
    nonce, ciphertext = encrypt_token(token, load_key(key_file))
    temporary = path.with_suffix(".partial")
    temporary.write_bytes(nonce + ciphertext)
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def load_refresh_token(key_file: str, path: Path = PURPOSES["backup"]["token"]) -> str:
    raw = path.read_bytes()
    return decrypt_token(raw[:12], raw[12:], load_key(key_file))


def _code_from_input(value: str, expected_state: str) -> str:
    text = value.strip()
    if "code=" not in text:
        return text
    parsed = urlparse(text if "://" in text else "https://hoodoo.local/?" + text.lstrip("?"))
    query = parse_qs(parsed.query)
    state = (query.get("state") or [""])[0]
    if state and state != expected_state:
        raise SystemExit("That redirect belongs to a different authorization attempt. Run this command again.")
    code = (query.get("code") or [""])[0]
    if not code:
        raise SystemExit("No authorization code was found.")
    return code


def main(argv: list[str] | None = None) -> int:
    if not sys.stdin.isatty():
        print("Run this in your own terminal on the server.", file=sys.stderr)
        return 1
    args = list(sys.argv[1:] if argv is None else argv)
    purpose = args[0] if args else "backup"
    chosen = PURPOSES.get(purpose)
    if chosen is None:
        print("Use backup or manufacturing.", file=sys.stderr)
        return 2
    env = load_env()
    app_key = env.get(chosen["key"], "").strip()
    app_secret = env.get(chosen["secret"], "").strip()
    key_file = env.get("MFG_TOKEN_KEY_FILE", "").strip()
    token_path = chosen["token"]
    redirect = chosen["redirect"]
    if not app_key or not app_secret or not key_file:
        print("Dropbox credentials are not configured.", file=sys.stderr)
        return 1
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("utf-8")).digest()).rstrip(b"=").decode("ascii")
    state = secrets.token_urlsafe(32)
    url = authorize_url(app_key=app_key, redirect_uri=redirect, state=state, code_challenge=challenge)
    print("Open this address in the browser where you are signed into Dropbox:")
    print(url)
    print()
    print(f"Approve {chosen['label']}. The site page may show an error because the connection is not in the database yet.")
    print("Copy the full browser address, paste it here, and press Enter. Do not paste it into chat.")
    entered = input("Redirect address: ")
    code = _code_from_input(entered, state)
    try:
        refresh = exchange_code(
            app_key=app_key,
            app_secret=app_secret,
            code=code,
            redirect_uri=redirect,
            code_verifier=verifier,
        )
    except DropboxApiError:
        print("Dropbox did not accept the authorization. Run this command again.", file=sys.stderr)
        return 1
    save_refresh_token(refresh, key_file, token_path)

    def rotated(new_token: str) -> None:
        save_refresh_token(new_token, key_file, token_path)

    client = DropboxClient(app_key, app_secret, refresh, allowed_roots=None, on_token=rotated)
    try:
        account = client.account()
    except DropboxApiError:
        print("The token was saved but Dropbox account access failed.", file=sys.stderr)
        return 1
    label = account.get("label") or "Dropbox account"
    print(f"{chosen['label']} is authorized for {label}.")
    if stat.S_IMODE(token_path.stat().st_mode) != 0o600:
        os.chmod(token_path, 0o600)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
