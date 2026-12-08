"""HF-APP-TSH-005 sizing seed and ISO reconcile helpers."""

from datetime import UTC, datetime

from app.mfg.registry import export_timestamp as reg_export


def test_export_timestamp_t_separator():
    value = reg_export(datetime(2026, 12, 7, 0, 46, 40, 925873, tzinfo=UTC))
    assert value and value.startswith("2026-12-07T")