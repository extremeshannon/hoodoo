"""Ensure Forge UI JavaScript bundles parse (node --check)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FORGE_JS = ROOT / "backend/app/templates/forge"
API_JS = ROOT / "js/api.js"


@pytest.mark.parametrize(
    "path",
    sorted(FORGE_JS.glob("*.js")) + ([API_JS] if API_JS.is_file() else []),
    ids=lambda p: p.name,
)
def test_javascript_syntax(path: Path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    subprocess.run([node, "--check", str(path)], check=True)