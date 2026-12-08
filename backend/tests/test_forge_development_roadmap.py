"""Bundled development roadmap loads in API-shaped environments (no docs tree)."""

from pathlib import Path

from app.forge.development_roadmap import BUNDLED_PATH, clear_roadmap_cache, load_roadmap


def test_bundled_roadmap_has_items():
    clear_roadmap_cache()
    assert BUNDLED_PATH.is_file()
    data = load_roadmap()
    assert data.get("state") == "loaded"
    assert len(data.get("items") or []) >= 5
    assert data.get("overall_priority")


def test_load_from_explicit_path(tmp_path: Path):
    clear_roadmap_cache()
    path = tmp_path / "roadmap.json"
    path.write_text(
        '{"schema":"forge.development_roadmap.v1","items":[{"id":"x","title":"t"}],"overall_priority":"test"}',
        encoding="utf-8",
    )
    data = load_roadmap(path)
    assert data["items"][0]["id"] == "x"