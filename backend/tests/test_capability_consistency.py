from pathlib import Path

from app.forge.capability_consistency import validate_all_examples


def test_published_chatgpt_examples_pass_capability_checks():
    root = Path(__file__).resolve().parents[2]
    report = validate_all_examples(root)
    assert report["ok"], report["errors"]