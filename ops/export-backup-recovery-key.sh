#!/bin/sh
# Show the backup recovery key in this terminal only.
# Copy it onto the encrypted USB drive and into the password manager, then clear the screen.
# This script does not write the key to a file, to Dropbox, or to the repository.
set -eu
python3 - <<'PY'
import base64
import hashlib
import pathlib
import sys

path = pathlib.Path("/home/ubuntu/hoodoo-secrets/backup.key")
raw = path.read_bytes()
if len(raw) != 32:
    sys.exit("The recovery key file is not a 32-byte key.")
print("Store this line offline, then run clear.")
print(base64.urlsafe_b64encode(raw).decode("ascii"))
print("Fingerprint", hashlib.sha256(raw).hexdigest()[:16])
PY
