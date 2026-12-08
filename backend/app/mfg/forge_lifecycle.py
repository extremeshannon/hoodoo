"""Forge product lifecycle stages (six-stage model) and owner edit rules."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.mfg.models import MfgProduct, MfgProductCategory, MfgProductChangeLog
from app.mfg.products import ProductError, _category
from app.models import User

FORGE_LIFECYCLE_STAGES = ("concept", "in_work", "sample", "production", "on_hold", "archived")

FORGE_LIFECYCLE_LABELS = {
    "concept": "Concept",
    "in_work": "In Work",
    "sample": "Sample",
    "production": "Production",
    "on_hold": "On Hold",
    "archived": "Archived",
}

OLD_LIFECYCLE_MAP = {
    "design": "in_work",
    "prototyping": "in_work",
    "testing": "sample",
    "pre_production": "in_work",
    "approved_for_production": "production",
    "ready_for_sale": "production",
    "active_production": "production",
    "discontinued": "archived",
    "concept": "concept",
    "in_work": "in_work",
    "sample": "sample",
    "production": "production",
    "on_hold": "on_hold",
    "archived": "archived",
}

AUDIENCE_VALUES = ("men", "women", "youth", "adult")

SEED_REASON = "Initial lifecycle stage (owner list 2026-12-08)"

# permanent_id, intake_id (optional), stage
APPAREL_LIFECYCLE_SEED: list[dict[str, Any]] = [
    {"permanent_id": "HF-APP-TSH-001", "intake_id": "INTAKE-APP-0001", "stage": "in_work"},
    {"permanent_id": "HF-APP-TSH-005", "intake_id": "REGISTERED-APP-TSH-005", "stage": "concept"},
    {"permanent_id": "HF-APP-TSH-002", "intake_id": "LEGACY-TEE-HVY", "stage": "archived"},
    {"permanent_id": "HF-APP-TSH-003", "intake_id": "LEGACY-TEE-PERF", "stage": "archived"},
    {"permanent_id": "HF-APP-TSH-004", "intake_id": "LEGACY-TEE-PRM", "stage": "archived"},
    {"permanent_id": "HF-APP-JSY-001", "intake_id": "LEGACY-JRSY-MSH", "stage": "concept"},
    {"permanent_id": "HF-APP-JSY-002", "intake_id": "LEGACY-JRSY-SUB", "stage": "archived"},
    {"permanent_id": "HF-APP-HDY-001", "intake_id": "LEGACY-LAY-HOOD", "stage": "concept"},
    {"permanent_id": "HF-APP-POL-001", "intake_id": "INTAKE-APP-0023", "stage": "concept"},
    {"permanent_id": "HF-APP-POL-002", "intake_id": "INTAKE-APP-0024", "stage": "concept"},
    {"permanent_id": "HF-APP-POL-003", "intake_id": "INTAKE-APP-0025", "stage": "concept"},
    {"permanent_id": "HF-APP-SWT-001", "intake_id": "INTAKE-APP-0026", "stage": "concept"},
    {"permanent_id": "HF-APP-SWT-002", "intake_id": "INTAKE-APP-0027", "stage": "concept"},
    {"permanent_id": "HF-APP-SWT-003", "intake_id": "INTAKE-APP-0028", "stage": "concept"},
    {"permanent_id": "HF-APP-PNT-001", "intake_id": "INTAKE-APP-0032", "stage": "concept"},
    {"permanent_id": "HF-APP-BRA-001", "intake_id": "INTAKE-APP-0034", "stage": "concept"},
    {"permanent_id": "HF-APP-TSH-006", "intake_id": "BATCH01-RAG-M-LS", "stage": "concept"},
    {"permanent_id": "HF-APP-TSH-007", "intake_id": "BATCH01-RAG-M-QRT", "stage": "concept"},
    {"permanent_id": "HF-APP-TSH-008", "intake_id": "BATCH01-RAG-M-SS", "stage": "concept"},
    {"permanent_id": "HF-APP-TSH-009", "intake_id": "BATCH01-RAG-W-LS", "stage": "concept"},
    {"permanent_id": "HF-APP-TSH-010", "intake_id": "BATCH01-RAG-W-QRT", "stage": "concept"},
    {"permanent_id": "HF-APP-TSH-011", "intake_id": "BATCH01-RAG-W-SS", "stage": "concept"},
    {"permanent_id": "HF-APP-TSH-012", "intake_id": "BATCH01-RAG-Y-LS", "stage": "concept"},
    {"permanent_id": "HF-APP-TSH-013", "intake_id": "INTAKE-APP-0018", "stage": "in_work"},
    {"permanent_id": "HF-APP-TSH-014", "intake_id": "INTAKE-APP-0019", "stage": "in_work"},
    {"permanent_id": "HF-APP-TSH-015", "intake_id": "INTAKE-APP-0002", "stage": "in_work"},
    {"permanent_id": "HF-APP-TSH-016", "intake_id": "INTAKE-APP-0004", "stage": "in_work"},
    {"permanent_id": "HF-APP-TSH-017", "intake_id": "INTAKE-APP-0005", "stage": "in_work"},
    {"permanent_id": "HF-APP-TSH-018", "intake_id": "INTAKE-APP-0006", "stage": "in_work"},
    {"permanent_id": "HF-APP-TSH-019", "intake_id": "INTAKE-APP-0007", "stage": "in_work"},
    {"permanent_id": "HF-APP-TSH-020", "intake_id": "INTAKE-APP-0008", "stage": "in_work"},
    {"permanent_id": "HF-APP-TSH-021", "intake_id": "INTAKE-APP-0009", "stage": "in_work"},
    {"permanent_id": "HF-APP-TSH-022", "intake_id": "INTAKE-APP-0012", "stage": "in_work"},
    {"permanent_id": "HF-APP-HDY-002", "intake_id": "INTAKE-APP-0043", "stage": "in_work"},
    {"permanent_id": "HF-APP-HDY-003", "intake_id": "INTAKE-APP-0044", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0002", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0003", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0004", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0005", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0006", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0007", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0008", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0009", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0010", "stage": "concept", "also_permanent": "HF-APP-TSH-006"},
    {"intake_id": "INTAKE-APP-0011", "stage": "concept", "also_permanent": "HF-APP-TSH-012"},
    {"intake_id": "INTAKE-APP-0012", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0013", "stage": "concept", "also_permanent": "HF-APP-TSH-007"},
    {"intake_id": "INTAKE-APP-0014", "stage": "concept", "also_permanent": "HF-APP-TSH-008"},
    {"intake_id": "INTAKE-APP-0015", "stage": "concept", "also_permanent": "HF-APP-TSH-009"},
    {"intake_id": "INTAKE-APP-0016", "stage": "concept", "also_permanent": "HF-APP-TSH-010"},
    {"intake_id": "INTAKE-APP-0017", "stage": "concept", "also_permanent": "HF-APP-TSH-011"},
    {"intake_id": "INTAKE-APP-0018", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0019", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0021", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0022", "stage": "in_work"},
    {"intake_id": "INTAKE-APP-0029", "stage": "concept"},
    {"intake_id": "INTAKE-APP-0031", "stage": "concept"},
    {"intake_id": "INTAKE-APP-0033", "stage": "concept"},
    {"intake_id": "INTAKE-APP-0035", "stage": "on_hold"},
    {"intake_id": "INTAKE-APP-0037", "stage": "concept"},
    {"intake_id": "INTAKE-APP-0038", "stage": "concept"},
    {"intake_id": "INTAKE-APP-0039", "stage": "concept"},
]


def is_forge_owner(user: User, settings: Settings) -> bool:
    if user.role == "admin":
        return True
    owner = (settings.mfg_owner_email or "").strip().lower()
    return bool(owner and user.email.lower() == owner)


def normalize_lifecycle(stage: str | None) -> str:
    key = (stage or "concept").strip().lower()
    return OLD_LIFECYCLE_MAP.get(key, key if key in FORGE_LIFECYCLE_STAGES else "concept")


def permanent_id_category_code(permanent_id: str | None) -> str | None:
    if not permanent_id or not permanent_id.startswith("HF-"):
        return None
    parts = permanent_id.split("-")
    return parts[1] if len(parts) >= 3 else None


def id_status(*, permanent_id: str | None, intake_id: str | None, kind: str) -> str:
    if kind == "asset":
        return "asset"
    if permanent_id:
        return "permanent"
    if intake_id:
        return "provisional"
    return "unassigned"


def classification_mismatch(permanent_id: str | None, category_code: str | None) -> bool:
    if not permanent_id or not category_code:
        return False
    return permanent_id_category_code(permanent_id) != category_code


def log_change(db: Session, product_id: UUID, field: str, old: Any, new: Any, reason: str, actor_id: UUID) -> None:
    db.add(
        MfgProductChangeLog(
            product_id=product_id,
            field=field,
            old_value=None if old is None else str(old),
            new_value=None if new is None else str(new),
            reason=reason,
            changed_by=actor_id,
        )
    )


def validate_stage_change(
    *,
    current: str,
    new: str,
    physical_sample_validated: bool,
) -> None:
    current = normalize_lifecycle(current)
    new = normalize_lifecycle(new)
    if new not in FORGE_LIFECYCLE_STAGES:
        raise ProductError("Unknown lifecycle stage", 400)
    if new == current:
        return
    if new == "production":
        if current != "sample":
            raise ProductError("Production can only be set from Sample after physical validation.", 409)
        if not physical_sample_validated:
            raise ProductError("Check “Physical sample validated and approved by owner” before Production.", 409)
    if current == "production" and new in {"on_hold", "archived"}:
        return
    if current == "production" and new not in {"on_hold", "archived", "production"}:
        raise ProductError("Leaving Production requires moving to On Hold or Archived (with a reason).", 409)


def category_for_registry_code(db: Session, code: str) -> MfgProductCategory:
    """Resolve workspace category row for a registry category code (APP → Apparel filing)."""
    code = code.strip().upper()
    template_map = {
        "APP": "APPAREL",
        "HAT": "APPAREL",
        "SKY": "SKYDIVING",
        "BAG": "BAGS",
        "PRO": "CUSTOM",
        "PRT": "CUSTOM",
        "PWR": "POWERSPORTS",
        "JMP": "SKYDIVING",
        "JKT": "SKYDIVING",
        "PNT": "APPAREL",
    }
    template = template_map.get(code, "APPAREL")
    row = db.scalar(
        select(MfgProductCategory).where(MfgProductCategory.template_code == template, MfgProductCategory.status == "active").limit(1)
    )
    if row is None:
        raise ProductError(f"No workspace category for registry code {code}", 409)
    return row


def apply_owner_edit(db: Session, product: MfgProduct, payload: dict[str, Any], actor_id: UUID, settings: Settings) -> MfgProduct:
    reason = (payload.get("reason") or "").strip()
    if not reason:
        raise ProductError("Reason for change is required", 400)

    registry = db.execute(
        text("SELECT permanent_id, classification FROM mfg_registry_products WHERE product_id=:id AND retired_at IS NULL"),
        {"id": product.id},
    ).mappings().one_or_none()

    changes: list[tuple[str, Any, Any]] = []

    if "name" in payload and payload["name"] and payload["name"].strip() != product.name:
        changes.append(("name", product.name, payload["name"].strip()))
        product.name = payload["name"].strip()

    if "description" in payload:
        new_desc = payload["description"]
        if new_desc != product.description:
            changes.append(("description", product.description, new_desc))
            product.description = new_desc

    if "notes" in payload:
        new_notes = payload["notes"]
        if new_notes != product.notes:
            changes.append(("notes", product.notes, new_notes))
            product.notes = new_notes

    if "audience_for" in payload:
        aud = (payload["audience_for"] or "").strip().lower()
        if aud and aud not in AUDIENCE_VALUES:
            raise ProductError("For must be men, women, youth, or adult", 400)
        if aud != (product.audience_for or ""):
            changes.append(("audience_for", product.audience_for, aud or None))
            product.audience_for = aud or None

    category_code = payload.get("registry_category")
    product_type_code = payload.get("registry_product_type")
    if registry and (category_code or product_type_code):
        classification = dict(registry["classification"] or {})
        if category_code and category_code != classification.get("category"):
            if registry["permanent_id"]:
                # permanent ID kept by design
                classification["category"] = category_code.strip().upper()
                cat_row = category_for_registry_code(db, category_code)
                if cat_row.id != product.category_id:
                    changes.append(("category_id", str(product.category_id), str(cat_row.id)))
                    product.category_id = cat_row.id
                mismatch = classification_mismatch(registry["permanent_id"], classification["category"])
                if mismatch != product.id_category_mismatch:
                    changes.append(("id_category_mismatch", product.id_category_mismatch, mismatch))
                    product.id_category_mismatch = mismatch
            else:
                classification["category"] = category_code.strip().upper()
        old_classification = dict(registry["classification"] or {})
        if product_type_code:
            classification["product_type"] = product_type_code.strip().upper()
        if classification != old_classification:
            db.execute(
                text("UPDATE mfg_registry_products SET classification=CAST(:c AS jsonb) WHERE product_id=:id"),
                {"c": json.dumps(classification), "id": product.id},
            )
            changes.append(("classification", old_classification, classification))

    if "lifecycle_stage" in payload:
        new_stage = normalize_lifecycle(payload["lifecycle_stage"])
        physical_ok = bool(payload.get("physical_sample_validated"))
        validate_stage_change(current=product.lifecycle_stage, new=new_stage, physical_sample_validated=physical_ok)
        if new_stage != product.lifecycle_stage:
            changes.append(("lifecycle_stage", product.lifecycle_stage, new_stage))
            product.lifecycle_stage = new_stage
            product.stage_changed_at = datetime.now(UTC)
            product.stage_changed_by = actor_id

    attr_fields = (
        ("fit", "apparel_fit"),
        ("sleeve_construction", "sleeve_construction"),
        ("sleeve_length", "sleeve_length"),
        ("hem", "apparel_hem"),
        ("pocket", "pocket"),
        ("default_collar", "default_collar"),
    )
    for payload_key, column in attr_fields:
        if payload_key not in payload:
            continue
        new_val = (payload.get(payload_key) or "").strip() or None
        old_val = getattr(product, column)
        if new_val != old_val:
            changes.append((column, old_val, new_val))
            setattr(product, column, new_val)

    if "collar_options" in payload:
        new_collars = list(payload.get("collar_options") or [])
        if list(product.collar_options or []) != new_collars:
            changes.append(("collar_options", product.collar_options, new_collars))
            product.collar_options = new_collars

    if not changes:
        raise ProductError("No changes to save", 400)

    for field, old, new in changes:
        log_change(db, product.id, field, old, new, reason, actor_id)

    product.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(product)
    return product


ASSET_INTAKE_CLO_BASE = "INTAKE-APP-0036"


def reclassify_provisional_as_asset(db: Session, intake_id: str, actor_id: UUID) -> bool:
    from app.mfg.registry import import_provisional

    row = db.execute(
        text(
            """SELECT record_class, record, register_revision FROM mfg_registry_provisional
               WHERE intake_id=:id ORDER BY register_revision DESC LIMIT 1"""
        ),
        {"id": intake_id},
    ).mappings().one_or_none()
    if row is None or row["record_class"] == "ASSET_NOT_PRODUCT":
        return False
    record = dict(row["record"] or {})
    record["lifecycle_note"] = "Moved to Assets (CLO base file, not a product)."
    revision = int(row["register_revision"]) + 1
    import_provisional(db, intake_id, revision, "ASSET_NOT_PRODUCT", record, actor_id)
    return True


def _seed_provisional_lifecycle(db: Session, intake_id: str, stage: str, actor_id: UUID | None) -> bool:
    from app.mfg.registry import import_provisional

    if db.execute(text("SELECT 1 FROM mfg_registry_products WHERE intake_id=:id"), {"id": intake_id}).first():
        return False
    row = db.execute(
        text(
            """SELECT record_class, record, register_revision, imported_by FROM mfg_registry_provisional
               WHERE intake_id=:id ORDER BY register_revision DESC LIMIT 1"""
        ),
        {"id": intake_id},
    ).mappings().one_or_none()
    if row is None or row["record_class"] == "ASSET_NOT_PRODUCT":
        return False
    record = dict(row["record"] or {})
    norm = normalize_lifecycle(stage)
    if normalize_lifecycle(record.get("lifecycle_stage")) == norm:
        return True
    record["lifecycle_stage"] = norm
    revision = int(row["register_revision"]) + 1
    actor = actor_id or row["imported_by"]
    if actor is None:
        return False
    import_provisional(db, intake_id, revision, row["record_class"], record, actor)
    return True


def seed_apparel_lifecycle(db: Session, actor_id: UUID | None) -> dict[str, Any]:
    matched: list[str] = []
    missed: list[str] = []
    defaulted: list[str] = []
    assets_moved: list[str] = []

    if actor_id is not None and reclassify_provisional_as_asset(db, ASSET_INTAKE_CLO_BASE, actor_id):
        assets_moved.append(ASSET_INTAKE_CLO_BASE)

    for row in APPAREL_LIFECYCLE_SEED:
        stage = normalize_lifecycle(row["stage"])
        pid = row.get("permanent_id")
        intake = row.get("intake_id")
        product_id = None
        if pid:
            product_id = db.execute(
                text("SELECT product_id FROM mfg_registry_products WHERE permanent_id=:p"),
                {"p": pid},
            ).scalar()
        if product_id is None and intake:
            product_id = db.execute(
                text("SELECT product_id FROM mfg_registry_products WHERE intake_id=:i"),
                {"i": intake},
            ).scalar()
        if product_id:
            product = db.get(MfgProduct, product_id)
            if product and product.lifecycle_stage != stage:
                log_change(db, product.id, "lifecycle_stage", product.lifecycle_stage, stage, SEED_REASON, actor_id)
                product.lifecycle_stage = stage
                product.stage_changed_at = datetime.now(UTC)
                product.stage_changed_by = actor_id
            matched.append(pid or intake)
            continue
        if intake:
            if intake == ASSET_INTAKE_CLO_BASE:
                matched.append(intake)
                continue
            if actor_id and _seed_provisional_lifecycle(db, intake, stage, actor_id):
                matched.append(intake)
            else:
                missed.append(intake)

    # Default other APP registry products to concept
    others = db.execute(
        text("""
            SELECT r.permanent_id, p.id FROM mfg_registry_products r
            JOIN mfg_products p ON p.id=r.product_id
            WHERE r.classification->>'category' = 'APP' AND r.retired_at IS NULL
        """)
    ).all()
    for permanent_id, product_id in others:
        if permanent_id in {m.get("permanent_id") for m in APPAREL_LIFECYCLE_SEED if m.get("permanent_id")}:
            continue
        product = db.get(MfgProduct, product_id)
        if product and normalize_lifecycle(product.lifecycle_stage) not in FORGE_LIFECYCLE_STAGES:
            product.lifecycle_stage = normalize_lifecycle(product.lifecycle_stage)
        if product and product.lifecycle_stage == "concept":
            defaulted.append(permanent_id)

    # Non-APP → concept
    non_app = db.execute(
        text("""
            SELECT r.permanent_id, p.id, p.lifecycle_stage FROM mfg_registry_products r
            JOIN mfg_products p ON p.id=r.product_id
            WHERE COALESCE(r.classification->>'category','') <> 'APP' AND r.retired_at IS NULL
        """)
    ).all()
    for permanent_id, product_id, lc in non_app:
        product = db.get(MfgProduct, product_id)
        if product is None:
            continue
        norm = normalize_lifecycle(lc)
        if norm not in FORGE_LIFECYCLE_STAGES or lc != norm:
            log_change(db, product.id, "lifecycle_stage", lc, "concept", SEED_REASON, actor_id)
            product.lifecycle_stage = "concept"
            defaulted.append(permanent_id)

    db.commit()
    return {"matched": matched, "missed_intakes": missed, "defaulted_concept": defaulted, "assets_moved": assets_moved}