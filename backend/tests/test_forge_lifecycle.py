"""Forge six-stage lifecycle rules (unit)."""

import pytest

from app.mfg.forge_lifecycle import (
    classification_mismatch,
    normalize_lifecycle,
    permanent_id_category_code,
    validate_stage_change,
)
from app.mfg.products import ProductError


def test_normalize_maps_legacy_stages():
    assert normalize_lifecycle("design") == "in_work"
    assert normalize_lifecycle("testing") == "sample"
    assert normalize_lifecycle("discontinued") == "archived"


def test_production_only_from_sample_with_checkbox():
    validate_stage_change(current="sample", new="production", physical_sample_validated=True)
    with pytest.raises(ProductError) as exc:
        validate_stage_change(current="in_work", new="production", physical_sample_validated=True)
    assert exc.value.status_code == 409
    with pytest.raises(ProductError):
        validate_stage_change(current="sample", new="production", physical_sample_validated=False)


def test_leaving_production_requires_hold_or_archived():
    validate_stage_change(current="production", new="on_hold", physical_sample_validated=False)
    validate_stage_change(current="production", new="archived", physical_sample_validated=False)
    with pytest.raises(ProductError):
        validate_stage_change(current="production", new="concept", physical_sample_validated=False)


def test_permanent_id_category_mismatch():
    assert permanent_id_category_code("HF-APP-TSH-001") == "APP"
    assert classification_mismatch("HF-APP-TSH-001", "SKY") is True
    assert classification_mismatch("HF-APP-TSH-001", "APP") is False