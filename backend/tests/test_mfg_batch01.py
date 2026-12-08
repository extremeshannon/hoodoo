"""HF-APP-BATCH-01 handoff helpers (no Dropbox)."""

import json
from pathlib import Path

from app.mfg import batch01


def test_handoff_sha256_matches_repo_copy():
    path = batch01._handoff_path()
    assert path.is_file()
    digest = __import__("hashlib").sha256(path.read_bytes()).hexdigest()
    assert digest in batch01.HANDOFF_SHA256_ALLOWED


def test_parse_sizes_field():
    assert batch01.parse_sizes_field("XS-5XL") == list(batch01.sizing.SIZES)
    assert batch01.parse_sizes_field("XS-3XL") == ["XS", "S", "M", "L", "XL", "2XL", "3XL"]
    assert batch01.parse_sizes_field("YXS-YXL")[0] == "YXS"


def test_public_chart_key_for_mens_raglan():
    handoff = json.loads(
        batch01._handoff_path().read_text(encoding="utf-8")
    )
    product = next(p for p in handoff["products"] if p["key"] == "RAG-M-LS")
    key = batch01._public_chart_key(product)
    assert key and "SIZE-CHART" in key and key.endswith(".json")


def test_womens_chart_is_internal_only_in_handoff():
    handoff = json.loads(
        batch01._handoff_path().read_text(encoding="utf-8")
    )
    product = next(p for p in handoff["products"] if p["key"] == "RAG-W-LS")
    charts = [f for f in product["files"] if "SIZE-CHART" in f["name"] and f["name"].endswith(".json")]
    assert charts and charts[0]["visibility"] == "internal"
    assert batch01.size_chart_on_hold(product)


def test_batch01_handoff_has_seventeen_products():
    handoff = json.loads(batch01._handoff_path().read_text(encoding="utf-8"))
    assert len(handoff["products"]) == len(batch01.BATCH01_PRODUCT_KEYS)


def test_public_chart_products():
    handoff = json.loads(batch01._handoff_path().read_text(encoding="utf-8"))
    product_map = {p["key"]: p for p in handoff["products"]}
    assert not batch01.size_chart_on_hold(product_map["POL-001"])
    assert batch01.size_chart_on_hold(product_map["POL-003"])