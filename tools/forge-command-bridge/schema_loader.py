"""Load canonical Dropbox schema from the repo backend when available."""

from __future__ import annotations

import sys
from pathlib import Path


def load_schema_module():
    repo = Path(__file__).resolve().parents[2]
    backend = repo / "backend"
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    from app.forge import dropbox_schema

    return dropbox_schema