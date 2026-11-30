#!/bin/sh
# Authorize Hoodoo Manufacturing from a private terminal. Does not restart the API.
set -eu
exec docker run --rm -it --network host \
  -v /home/ubuntu/projects/hoodoo:/repo \
  -v /home/ubuntu/hoodoo-secrets:/home/ubuntu/hoodoo-secrets \
  -e PYTHONPATH=/repo/backend \
  -w /repo/backend \
  hoodoo-api:latest python -m app.backup.connect manufacturing
