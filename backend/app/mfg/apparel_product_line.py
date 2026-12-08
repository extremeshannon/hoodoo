"""Owner apparel product line (45 tees, jerseys, hoodies) — sync without new permanent IDs."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.mfg.batch01 import APPAREL_LEGACY_CATEGORY_ID
from app.mfg.forge_lifecycle import log_change, normalize_lifecycle
from app.mfg.models import MfgProduct
from app.mfg.products import ProductError, create_product
from app.mfg.registry import import_provisional

LINE_REASON = "Owner apparel product list 2026-12-08"
MERGE_0003_REASON = "Merged into HF-APP-TSH-005"
MERGE_0029_REASON = "Merged: Blunt collar is now a collar option on HF-APP-TSH-001"
MERGED_PROVISIONAL_INTAKES = frozenset({"INTAKE-APP-0003", "INTAKE-APP-0029"})
HOODIE_POCKET_NOTE = "Pattern needs kangaroo pocket added; current BATCH-01 renders show no pocket."

BATCH_INTAKE_TO_PERMANENT: dict[str, str] = {
    "INTAKE-APP-0010": "HF-APP-TSH-006",
    "INTAKE-APP-0011": "HF-APP-TSH-012",
    "INTAKE-APP-0013": "HF-APP-TSH-007",
    "INTAKE-APP-0014": "HF-APP-TSH-008",
    "INTAKE-APP-0015": "HF-APP-TSH-009",
    "INTAKE-APP-0016": "HF-APP-TSH-010",
    "INTAKE-APP-0017": "HF-APP-TSH-011",
}

COLLAR_DEFAULT = ["Crew", "V-neck", "Blunt"]


def _audience(value: str) -> str:
    return {"Men": "men", "Women": "women", "Youth": "youth", "Adult": "adult"}[value]


def _pocket(value: str | None) -> str | None:
    if not value or value == "—":
        return "None"
    return value


def _line_row(
    num: int,
    name: str,
    fit: str,
    ptype: str,
    audience: str,
    sleeve: str,
    slen: str,
    hem: str,
    pocket: str | None,
    match: dict[str, Any],
    *,
    create_intake: str | None = None,
) -> dict[str, Any]:
    collars = COLLAR_DEFAULT if ptype in {"TSH", "JSY"} else []
    return {
        "num": num,
        "name": name,
        "fit": fit,
        "product_type_code": ptype,
        "audience_for": _audience(audience),
        "sleeve_construction": sleeve,
        "sleeve_length": slen,
        "hem": hem,
        "pocket": _pocket(pocket),
        "collar_options": collars,
        "default_collar": "Crew" if collars else None,
        "match": match,
        "create_intake": create_intake,
    }


APPAREL_LINE_ROWS: list[dict[str, Any]] = [
    _line_row(1, "Men's Raglan Long Sleeve Tee", "Standard", "TSH", "Men", "Raglan", "Long", "Straight", None, {"intakes": ["INTAKE-APP-0010"]}),
    _line_row(2, "Men's Raglan 3/4 Sleeve Tee", "Standard", "TSH", "Men", "Raglan", "3/4", "Straight", None, {"intakes": ["INTAKE-APP-0013"]}),
    _line_row(3, "Men's Raglan Short Sleeve Tee", "Standard", "TSH", "Men", "Raglan", "Short", "Straight", None, {"intakes": ["INTAKE-APP-0014"]}),
    _line_row(4, "Women's Raglan Long Sleeve Tee", "Standard", "TSH", "Women", "Raglan", "Long", "Straight", None, {"intakes": ["INTAKE-APP-0015"]}),
    _line_row(5, "Women's Raglan 3/4 Sleeve Tee", "Standard", "TSH", "Women", "Raglan", "3/4", "Straight", None, {"intakes": ["INTAKE-APP-0016"]}),
    _line_row(6, "Women's Raglan Short Sleeve Tee", "Standard", "TSH", "Women", "Raglan", "Short", "Straight", None, {"intakes": ["INTAKE-APP-0017"]}),
    _line_row(7, "Youth Raglan Long Sleeve Tee", "Standard", "TSH", "Youth", "Raglan", "Long", "Straight", None, {"intakes": ["INTAKE-APP-0011"]}),
    _line_row(8, "Youth Raglan 3/4 Sleeve Tee", "Standard", "TSH", "Youth", "Raglan", "3/4", "Straight", None, {"intakes": ["INTAKE-APP-0018"]}),
    _line_row(9, "Youth Raglan Short Sleeve Tee", "Standard", "TSH", "Youth", "Raglan", "Short", "Straight", None, {"intakes": ["INTAKE-APP-0019"]}),
    _line_row(10, "Men's Set-In Long Sleeve Shirt", "Standard", "TSH", "Men", "Set-In", "Long", "Straight", None, {"permanent_id": "HF-APP-TSH-001", "intakes": ["INTAKE-APP-0001"]}),
    _line_row(11, "Men's Set-In 3/4 Sleeve Shirt", "Standard", "TSH", "Men", "Set-In", "3/4", "Straight", None, {"intakes": ["INTAKE-APP-0002"]}),
    _line_row(12, "Men's Set-In Short Sleeve Shirt", "Standard", "TSH", "Men", "Set-In", "Short", "Straight", None, {"permanent_id": "HF-APP-TSH-005", "intakes": ["INTAKE-APP-0003"]}),
    _line_row(13, "Kids Set-In Long Sleeve Shirt", "Standard", "TSH", "Youth", "Set-In", "Long", "Straight", None, {"intakes": ["INTAKE-APP-0006"]}),
    _line_row(14, "Kids Set-In 3/4 Sleeve Shirt", "Standard", "TSH", "Youth", "Set-In", "3/4", "Straight", None, {"intakes": ["INTAKE-APP-0005"]}),
    _line_row(15, "Kids Set-In Short Sleeve Shirt", "Standard", "TSH", "Youth", "Set-In", "Short", "Straight", None, {"intakes": ["INTAKE-APP-0004"]}),
    _line_row(16, "Women's Set-In Long Sleeve Shirt", "Standard", "TSH", "Women", "Set-In", "Long", "Straight", None, {"intakes": ["INTAKE-APP-0009"]}),
    _line_row(17, "Women's Set-In 3/4 Sleeve Shirt", "Standard", "TSH", "Women", "Set-In", "3/4", "Straight", None, {"intakes": ["INTAKE-APP-0008"]}),
    _line_row(18, "Women's Set-In Short Sleeve Shirt", "Standard", "TSH", "Women", "Set-In", "Short", "Straight", None, {"intakes": ["INTAKE-APP-0007"]}),
    _line_row(19, "Women's Raglan 3/4 Sleeve Shirt, Shirt-Tail Hem", "Standard", "TSH", "Women", "Raglan", "3/4", "Shirt-tail", None, {"intakes": ["INTAKE-APP-0012"]}),
    _line_row(20, "Women's Raglan Long Sleeve Shirt, Shirt-Tail Hem", "Standard", "TSH", "Women", "Raglan", "Long", "Shirt-tail", None, {}, create_intake="INTAKE-APP-0040"),
    _line_row(21, "Women's Raglan Short Sleeve Shirt, Shirt-Tail Hem", "Standard", "TSH", "Women", "Raglan", "Short", "Shirt-tail", None, {}, create_intake="INTAKE-APP-0041"),
    _line_row(22, "Men's Pullover Hoodie, Kangaroo Pocket, Set-In", "Standard", "HDY", "Men", "Set-In", "Long", "Banded", "Kangaroo", {}, create_intake="INTAKE-APP-0042"),
    _line_row(23, "Men's Pullover Hoodie, Kangaroo Pocket, Raglan", "Standard", "HDY", "Men", "Raglan", "Long", "Banded", "Kangaroo", {"permanent_id": "HF-APP-HDY-001"}),
    _line_row(24, "Women's Pullover Hoodie, Kangaroo Pocket, Set-In", "Standard", "HDY", "Women", "Set-In", "Long", "Banded", "Kangaroo", {}, create_intake="INTAKE-APP-0043"),
    _line_row(25, "Women's Pullover Hoodie, Kangaroo Pocket, Raglan", "Standard", "HDY", "Women", "Raglan", "Long", "Banded", "Kangaroo", {"intakes": ["INTAKE-APP-0022"]}),
    _line_row(26, "Youth Pullover Hoodie, Kangaroo Pocket, Set-In", "Standard", "HDY", "Youth", "Set-In", "Long", "Banded", "Kangaroo", {}, create_intake="INTAKE-APP-0044"),
    _line_row(27, "Youth Pullover Hoodie, Kangaroo Pocket, Raglan", "Standard", "HDY", "Youth", "Raglan", "Long", "Banded", "Kangaroo", {"intakes": ["INTAKE-APP-0021"]}),
]
# Rows 28–45 oversized jerseys
for idx, (num, name, aud, slen) in enumerate(
    [
        (28, "Men's Raglan Long Sleeve Oversized Jersey", "Men", "Long"),
        (29, "Men's Raglan 3/4 Sleeve Oversized Jersey", "Men", "3/4"),
        (30, "Men's Raglan Short Sleeve Oversized Jersey", "Men", "Short"),
        (31, "Women's Raglan Long Sleeve Oversized Jersey", "Women", "Long"),
        (32, "Women's Raglan 3/4 Sleeve Oversized Jersey", "Women", "3/4"),
        (33, "Women's Raglan Short Sleeve Oversized Jersey", "Women", "Short"),
        (34, "Youth Raglan Long Sleeve Oversized Jersey", "Youth", "Long"),
        (35, "Youth Raglan 3/4 Sleeve Oversized Jersey", "Youth", "3/4"),
        (36, "Youth Raglan Short Sleeve Oversized Jersey", "Youth", "Short"),
        (37, "Men's Set-In Long Sleeve Oversized Jersey", "Men", "Long"),
        (38, "Men's Set-In 3/4 Sleeve Oversized Jersey", "Men", "3/4"),
        (39, "Men's Set-In Short Sleeve Oversized Jersey", "Men", "Short"),
        (40, "Kids Set-In Long Sleeve Oversized Jersey", "Youth", "Long"),
        (41, "Kids Set-In 3/4 Sleeve Oversized Jersey", "Youth", "3/4"),
        (42, "Kids Set-In Short Sleeve Oversized Jersey", "Youth", "Short"),
        (43, "Women's Set-In Long Sleeve Oversized Jersey", "Women", "Long"),
        (44, "Women's Set-In 3/4 Sleeve Oversized Jersey", "Women", "3/4"),
        (45, "Women's Set-In Short Sleeve Oversized Jersey", "Women", "Short"),
    ],
    start=0,
):
    sleeve = "Raglan" if "Raglan" in name else "Set-In"
    intake = f"INTAKE-APP-{45 + idx:04d}"
    APPAREL_LINE_ROWS.append(
        _line_row(num, name, "Oversized Jersey", "JSY", aud, sleeve, slen, "Straight", None, {}, create_intake=intake)
    )


def _latest_provisional(db: Session, intake_id: str) -> dict[str, Any] | None:
    row = db.execute(
        text(
            """SELECT record_class, record, register_revision, imported_by
               FROM mfg_registry_provisional WHERE intake_id=:id ORDER BY register_revision DESC LIMIT 1"""
        ),
        {"id": intake_id},
    ).mappings().one_or_none()
    return dict(row) if row else None


def _product_id_from_intake(db: Session, intake_id: str) -> UUID | None:
    pid = db.execute(text("SELECT product_id FROM mfg_registry_products WHERE intake_id=:i"), {"i": intake_id}).scalar()
    if pid:
        return pid
    mapped = BATCH_INTAKE_TO_PERMANENT.get(intake_id)
    if mapped:
        pid = db.execute(text("SELECT product_id FROM mfg_registry_products WHERE permanent_id=:p"), {"p": mapped}).scalar()
        if pid:
            return pid
    prov = _latest_provisional(db, intake_id)
    if prov:
        mid = (prov.get("record") or {}).get("manufacturing_product_id")
        if mid:
            return UUID(str(mid))
    return None


def resolve_line_product_id(db: Session, row: dict[str, Any]) -> UUID | None:
    match = row["match"]
    if match.get("permanent_id"):
        pid = db.execute(
            text("SELECT product_id FROM mfg_registry_products WHERE permanent_id=:p"),
            {"p": match["permanent_id"]},
        ).scalar()
        if pid:
            return pid
    for intake in match.get("intakes", []):
        found = _product_id_from_intake(db, intake)
        if found:
            return found
    if row.get("create_intake"):
        return _product_id_from_intake(db, row["create_intake"])
    return None


def _log_attrs(db: Session, product: MfgProduct, field: str, old: Any, new: Any, actor_id: UUID) -> None:
    if old == new:
        return
    log_change(db, product.id, field, old, new, LINE_REASON, actor_id)


def apply_line_attributes(db: Session, product: MfgProduct, spec: dict[str, Any], actor_id: UUID) -> None:
    mapping = [
        ("name", "name"),
        ("apparel_fit", "fit"),
        ("audience_for", "audience_for"),
        ("sleeve_construction", "sleeve_construction"),
        ("sleeve_length", "sleeve_length"),
        ("apparel_hem", "hem"),
        ("pocket", "pocket"),
        ("default_collar", "default_collar"),
    ]
    for attr, key in mapping:
        new_val = spec.get(key)
        old_val = getattr(product, attr)
        if new_val is not None and new_val != old_val:
            _log_attrs(db, product, attr, old_val, new_val, actor_id)
            setattr(product, attr, new_val)
    new_collars = spec.get("collar_options") or []
    if list(product.collar_options or []) != new_collars:
        _log_attrs(db, product, "collar_options", product.collar_options, new_collars, actor_id)
        product.collar_options = new_collars
    product.updated_at = datetime.now(UTC)


def ensure_provisional_product(
    db: Session,
    intake_id: str,
    spec: dict[str, Any],
    actor_id: UUID,
) -> MfgProduct:
    existing = _product_id_from_intake(db, intake_id)
    if existing:
        product = db.get(MfgProduct, existing)
        if product:
            return product
    if db.execute(text("SELECT product_id FROM mfg_registry_products WHERE intake_id=:i"), {"i": intake_id}).scalar():
        raise ProductError(f"Intake {intake_id} already has registry allocation", 409)
    by_name = db.scalar(select(MfgProduct.id).where(MfgProduct.name == spec["name"]).limit(1))
    if by_name:
        product = db.get(MfgProduct, by_name)
        if product:
            return product
    code = intake_id
    product = create_product(
        db,
        {
            "code": code,
            "name": spec["name"],
            "category_id": APPAREL_LEGACY_CATEGORY_ID,
            "product_type": "manufactured",
            "fulfillment_type": "quote_required",
            "manufacturing_status": "development",
        },
        actor_id,
        commit=False,
    )
    product.lifecycle_stage = "concept"
    apply_line_attributes(db, product, spec, actor_id)
    prov = _latest_provisional(db, intake_id)
    if prov is None:
        record = {
            "ref": intake_id,
            "name": spec["name"],
            "category": "APP",
            "product_type": spec["product_type_code"],
            "lifecycle_stage": "concept",
            "manufacturing_product_id": str(product.id),
            "development_status": "QUEUED",
        }
        import_provisional(db, intake_id, 1, "PROVISIONAL_UNRESOLVED", record, actor_id)
    else:
        record = dict(prov["record"] or {})
        record.update(
            {
                "name": spec["name"],
                "category": "APP",
                "product_type": spec["product_type_code"],
                "manufacturing_product_id": str(product.id),
                "lifecycle_stage": record.get("lifecycle_stage") or "concept",
            }
        )
        import_provisional(db, intake_id, int(prov["register_revision"]) + 1, prov["record_class"], record, actor_id)
    log_change(db, product.id, "created", None, intake_id, LINE_REASON, actor_id)
    return product


def update_registry_classification(db: Session, product_id: UUID, ptype: str, actor_id: UUID) -> None:
    row = db.execute(
        text("SELECT permanent_id, classification FROM mfg_registry_products WHERE product_id=:id"),
        {"id": product_id},
    ).mappings().one_or_none()
    if not row:
        return
    classification = dict(row["classification"] or {})
    if classification.get("product_type") == ptype and classification.get("category") == "APP":
        return
    old = dict(classification)
    classification["category"] = "APP"
    classification["product_type"] = ptype
    db.execute(
        text("UPDATE mfg_registry_products SET classification=CAST(:c AS jsonb) WHERE product_id=:id"),
        {"c": json.dumps(classification), "id": product_id},
    )
    log_change(db, product_id, "classification", old, classification, LINE_REASON, actor_id)


def archive_provisional_intake(db: Session, intake_id: str, reason: str, actor_id: UUID) -> None:
    prov = _latest_provisional(db, intake_id)
    if prov is None:
        return
    record = dict(prov["record"] or {})
    if normalize_lifecycle(record.get("lifecycle_stage")) == "archived":
        return
    record["lifecycle_stage"] = "archived"
    record["archive_reason"] = reason
    rev = int(prov["register_revision"]) + 1
    record.pop("register_revision", None)
    import_provisional(db, intake_id, rev, prov["record_class"], record, actor_id)
    mid = record.get("manufacturing_product_id")
    if mid:
        has_permanent = db.execute(
            text("SELECT 1 FROM mfg_registry_products WHERE product_id=CAST(:id AS uuid) AND retired_at IS NULL"),
            {"id": str(mid)},
        ).first()
        if not has_permanent:
            product = db.get(MfgProduct, UUID(str(mid)))
            if product and product.lifecycle_stage != "archived":
                log_change(db, product.id, "lifecycle_stage", product.lifecycle_stage, "archived", reason, actor_id)
                product.lifecycle_stage = "archived"


def link_intake_alias(db: Session, permanent_id: str, intake_id: str, actor_id: UUID) -> None:
    """Record intake merge in change log only (registry request JSON is immutable)."""
    row = db.execute(
        text("SELECT product_id FROM mfg_registry_products WHERE permanent_id=:p"),
        {"p": permanent_id},
    ).mappings().one_or_none()
    if not row:
        return
    log_change(db, row["product_id"], "linked_intake_id", None, intake_id, MERGE_0003_REASON, actor_id)


def normalize_short_provisional_intakes(db: Session, actor_id: UUID) -> int:
    """Move INTAKE-APP-45 style register rows to zero-padded INTAKE-APP-0045."""
    fixed = 0
    for num in range(45, 63):
        short = f"INTAKE-APP-{num}"
        long_id = f"INTAKE-APP-{num:04d}"
        prov = _latest_provisional(db, short)
        if prov is None or _latest_provisional(db, long_id):
            continue
        record = dict(prov["record"] or {})
        record["ref"] = long_id
        import_provisional(db, long_id, 1, prov["record_class"], record, actor_id)
        fixed += 1
    return fixed


def sync_apparel_product_line(db: Session, actor_id: UUID) -> dict[str, Any]:
    report: list[dict[str, Any]] = []
    skipped: list[str] = []

    for row in APPAREL_LINE_ROWS:
        spec = row
        match = row.get("match", {})
        product_id = resolve_line_product_id(db, row)
        action = "updated"
        matched_ref = None

        if product_id is None:
            intake_for_create = row.get("create_intake") or (match.get("intakes") or [None])[0]
            if not intake_for_create:
                skipped.append(f"#{row['num']}: no match for {row['name']}")
                continue
            product = ensure_provisional_product(db, intake_for_create, spec, actor_id)
            product_id = product.id
            action = "created" if row.get("create_intake") else "created_provisional"
            matched_ref = intake_for_create
        else:
            product = db.get(MfgProduct, product_id)
            if product is None:
                skipped.append(f"#{row['num']}: missing product {product_id}")
                continue
            matched_ref = match.get("permanent_id") or (match.get("intakes") or [None])[0]
            apply_line_attributes(db, product, spec, actor_id)
            intake_keys = match.get("intakes", [])
            if row.get("create_intake"):
                intake_keys = [row["create_intake"]]
            for intake in intake_keys:
                if intake in MERGED_PROVISIONAL_INTAKES:
                    continue
                prov = _latest_provisional(db, intake)
                if prov and not (prov["record"] or {}).get("manufacturing_product_id"):
                    record = dict(prov["record"] or {})
                    record["manufacturing_product_id"] = str(product_id)
                    record["name"] = spec["name"]
                    rev = int(prov["register_revision"]) + 1
                    import_provisional(db, intake, rev, prov["record_class"], record, actor_id)

        if spec["product_type_code"] == "HDY" and spec.get("pocket") == "Kangaroo":
            product = db.get(MfgProduct, product_id)
            note = (product.notes or "").strip()
            if HOODIE_POCKET_NOTE not in note:
                new_note = (note + "\n\n" + HOODIE_POCKET_NOTE).strip() if note else HOODIE_POCKET_NOTE
                _log_attrs(db, product, "notes", product.notes, new_note, actor_id)
                product.notes = new_note

        update_registry_classification(db, product_id, spec["product_type_code"], actor_id)
        report.append({"num": row["num"], "name": row["name"], "action": action, "product_id": str(product_id), "matched": matched_ref})

    link_intake_alias(db, "HF-APP-TSH-005", "INTAKE-APP-0003", actor_id)
    archive_provisional_intake(db, "INTAKE-APP-0003", MERGE_0003_REASON, actor_id)
    archive_provisional_intake(db, "INTAKE-APP-0029", MERGE_0029_REASON, actor_id)
    padded = normalize_short_provisional_intakes(db, actor_id)

    db.commit()
    return {"rows": report, "skipped": skipped, "row_count": len(report), "padded_intakes": padded}