"""Governed allocation and revisioned intake for HF-STD-001."""

import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.mfg.forge_lifecycle import (
    FORGE_LIFECYCLE_LABELS,
    classification_mismatch,
    id_status,
    normalize_lifecycle,
)
from app.mfg.models import MfgFileVersion, MfgProduct, MfgProductRevision, MfgProductSizing, MfgProductVariant
from app.mfg.products import ProductError, attach_product_file, create_product
from app.models import Product

DIMENSIONS = {
    "category", "product_type", "brand", "collection", "application", "age_group",
    "fit", "size", "color", "lifecycle", "asset_type", "manufacturing_method",
    "sleeve_construction", "sleeve_length", "hem", "neckline", "development_status", "checklist_status",
}


class RegistryError(ProductError):
    pass


def export_timestamp(value: datetime | None) -> str | None:
    """ISO-8601 for CSV/JSON handoffs (T separator, timezone preserved)."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.isoformat()
    return str(value)


def _lock(db):
    # One lock covers legacy alias reconciliation and insertion across all prefixes.
    db.execute(text("SELECT pg_advisory_xact_lock(141942457, 1001)"))


def _term(db, dimension, code):
    if db.execute(text("SELECT 1 FROM mfg_registry_terms WHERE dimension=:dimension AND code=:code"),
                  {"dimension": dimension, "code": code}).scalar() is None:
        raise RegistryError(f"Unregistered {dimension}: {code}", 409)


def _aliases(values):
    return {value.strip().upper(): value.strip() for value in values if value.strip()}


def _same_name(db, name):
    return db.scalar(select(MfgProduct.id).where(func.lower(MfgProduct.name) == name.lower()).limit(1))


def allocate(db: Session, request: dict, actor_id):
    _lock(db)
    intake = request["intake_id"]
    current = db.execute(text("SELECT permanent_id, product_id, request, retired_at, allocated_at FROM mfg_registry_products WHERE intake_id=:intake"),
                         {"intake": intake}).mappings().one_or_none()
    if current:
        if current["request"] != request or current["retired_at"]:
            raise RegistryError("Intake already has a different or retired allocation", 409)
        return dict(current)
    classification = request["classification"]
    category, kind = classification["category"], classification["product_type"]
    for dimension, code in classification.items():
        _term(db, dimension, code)

    aliases = _aliases(request["legacy_aliases"])
    existing_id = request.get("existing_product_id")
    product = db.get(MfgProduct, UUID(existing_id)) if existing_id else None
    if existing_id and product is None:
        raise RegistryError("Existing manufacturing product not found", 404)
    if product:
        aliases.update(_aliases([product.code]))
        if product.status == "archived":
            raise RegistryError("An archived product cannot be registered", 409)
    if aliases and db.execute(text("SELECT 1 FROM mfg_registry_aliases WHERE normalized = ANY(:aliases)"),
                              {"aliases": list(aliases)}).first():
        raise RegistryError("A legacy alias belongs to an existing allocation", 409)
    matches = set()
    if aliases:
        matches = set(db.execute(text("""
            SELECT id FROM mfg_products WHERE upper(code)=ANY(:aliases)
            UNION SELECT l.product_id FROM products p LEFT JOIN mfg_product_retail_links l ON l.retail_product_id=p.id
                WHERE upper(p.sku)=ANY(:aliases) OR upper(p.slug)=ANY(:aliases)
            UNION SELECT product_id FROM mfg_product_variants WHERE upper(sku)=ANY(:aliases)
        """), {"aliases": list(aliases)}).scalars())
    if (not product and (_same_name(db, request["name"]) or matches)) or (product and matches - {product.id}):
        raise RegistryError("A legacy product or SKU needs explicit reconciliation", 409)
    if product and db.execute(text("SELECT 1 FROM mfg_registry_products WHERE product_id=:id"), {"id": product.id}).first():
        raise RegistryError("This product already has a permanent identity", 409)

    while True:
        number = db.execute(text("""
            INSERT INTO mfg_registry_counters (category, product_type, last_number) VALUES (:category,:kind,1)
            ON CONFLICT (category, product_type) DO UPDATE SET last_number=mfg_registry_counters.last_number+1
            RETURNING last_number
        """), {"category": category, "kind": kind}).scalar()
        identifier = f"HF-{category}-{kind}-{number:03d}"
        if not (
            db.scalar(select(MfgProduct.id).where(MfgProduct.code == identifier))
            or db.scalar(select(Product.id).where(Product.sku == identifier).limit(1))
            or db.scalar(select(MfgProductVariant.id).where(MfgProductVariant.sku == identifier))
            or db.execute(text("SELECT 1 FROM mfg_registry_products WHERE permanent_id=:id"), {"id": identifier}).first()
        ):
            break
    if not product:
        if not request.get("legacy_category_id"):
            raise RegistryError("Select the existing workspace category for new products", 409)
        product = create_product(db, {
            "code": identifier, "name": request["name"], "description": request.get("description"),
            "category_id": UUID(request["legacy_category_id"]), "product_type": "manufactured",
            "fulfillment_type": "quote_required",
        }, actor_id, registry=True, commit=False)
    allocated_at = db.execute(text("""INSERT INTO mfg_registry_products
        (permanent_id,intake_id,product_id,request,classification,allocated_by)
        VALUES (:identifier,:intake,:product,CAST(:request AS jsonb),CAST(:classification AS jsonb),:actor) RETURNING allocated_at"""),
        {"identifier": identifier, "intake": intake, "product": product.id, "request": json.dumps(request),
         "classification": json.dumps(classification), "actor": actor_id}).scalar_one()
    for normalized, alias in aliases.items():
        db.execute(text("INSERT INTO mfg_registry_aliases VALUES (:normalized,:alias,:id)"),
                   {"normalized": normalized, "alias": alias, "id": identifier})
    return {
        "permanent_id": identifier,
        "product_id": product.id,
        "request": request,
        "retired_at": None,
        "allocated_at": export_timestamp(allocated_at),
    }


def register(db, permanent_id, kind, manifest, actor_id):
    row = db.execute(text("SELECT product_id,retired_at FROM mfg_registry_products WHERE permanent_id=:id FOR UPDATE"),
                     {"id": permanent_id}).mappings().one_or_none()
    if row is None or row["retired_at"]:
        raise RegistryError("Active product identity not found", 404)
    keys = {"id": permanent_id, "kind": kind, "sequence": manifest["sequence"]}
    previous = db.execute(text("""SELECT payload FROM mfg_registry_manifests
        WHERE permanent_id=:id AND kind=:kind AND sequence=:sequence"""), keys).scalar()
    if previous is not None:
        if previous != manifest:
            raise RegistryError("Manifest sequence already used for different content", 409)
        return {"id": permanent_id, "sequence": manifest["sequence"]}
    current = db.execute(text("SELECT coalesce(max(sequence),0) FROM mfg_registry_manifests WHERE permanent_id=:id AND kind=:kind"),
                         keys).scalar()
    if manifest["sequence"] <= current:
        raise RegistryError("Stale manifest sequence", 409)
    revision = db.scalar(select(MfgProductRevision).where(
        MfgProductRevision.product_id == row["product_id"], MfgProductRevision.revision_number == manifest["product_revision"]
    ))
    latest = db.scalar(select(func.max(MfgProductRevision.revision_number)).where(
        MfgProductRevision.product_id == row["product_id"]
    ))
    if revision is None or revision.revision_number != latest:
        raise RegistryError("Manifest requires the current product revision", 409)
    db.execute(text("""INSERT INTO mfg_registry_manifests VALUES
        (:id,:kind,:sequence,CAST(:payload AS jsonb),:actor,now())"""),
        {**keys, "payload": json.dumps(manifest), "actor": actor_id})
    for entry in manifest["files"]:
        version = db.get(MfgFileVersion, UUID(entry["version_id"]))
        if version is None:
            raise RegistryError("Manifest file version not found", 404)
        if entry.get("sha256") and entry["sha256"] != version.sha256:
            raise RegistryError("Manifest file checksum does not match the stored revision", 409)
        if revision.status in {"approved", "superseded", "archived"}:
            raise RegistryError("File changes require a working product revision", 409)
        attach_product_file(db, row["product_id"], version.file_id, entry["role"], actor_id, commit=False)
        db.execute(text("INSERT INTO mfg_registry_manifest_files VALUES (:id,:kind,:sequence,:file,:role)"),
                   {**keys, "file": version.id, "role": entry["role"]})
    return {"id": permanent_id, "sequence": manifest["sequence"]}


def import_provisional(db, intake_id, revision, record_class, record, actor_id):
    """Append one provisional register record. Never allocates an identifier."""
    _lock(db)
    if db.execute(text("SELECT 1 FROM mfg_registry_products WHERE intake_id=:id"), {"id": intake_id}).first():
        raise RegistryError("This intake already has a permanent identifier", 409)
    same = db.execute(text("""SELECT record_class, record FROM mfg_registry_provisional
        WHERE intake_id=:id AND register_revision=:revision"""), {"id": intake_id, "revision": revision}).mappings().one_or_none()
    if same is not None:
        if same["record"] != record or same["record_class"] != record_class:
            raise RegistryError("Register revision already used for different content", 409)
        return {"intake_id": intake_id, "register_revision": revision, "unchanged": True}
    newest = db.execute(text("SELECT coalesce(max(register_revision),0) FROM mfg_registry_provisional WHERE intake_id=:id"),
                        {"id": intake_id}).scalar()
    if revision <= newest:
        raise RegistryError("Stale register revision", 409)
    db.execute(text("""INSERT INTO mfg_registry_provisional (intake_id,register_revision,record_class,record,imported_by)
        VALUES (:id,:revision,:class,CAST(:record AS jsonb),:actor)"""),
        {"id": intake_id, "revision": revision, "class": record_class, "record": json.dumps(record), "actor": actor_id})
    return {"intake_id": intake_id, "register_revision": revision, "unchanged": False}


def provisional_records(db):
    rows = db.execute(text("""SELECT DISTINCT ON (p.intake_id) p.intake_id, p.register_revision, p.record_class, p.record,
            p.imported_at, r.permanent_id
        FROM mfg_registry_provisional p LEFT JOIN mfg_registry_products r ON r.intake_id=p.intake_id
        ORDER BY p.intake_id, p.register_revision DESC""")).mappings().all()
    return [dict(row) for row in rows]


THUMBNAIL_DIR = "/Hoodoo Forge/Development Status/Product Library/thumbnails"
PLANNED = ("PLANNED_WITH_SOURCE_PATTERNS",)


def _labels(db, dimension):
    return dict(db.execute(text("SELECT code,label FROM mfg_registry_terms WHERE dimension=:d"), {"d": dimension}).all())


def _thumbnail_versions(db):
    """Individual thumbnails linked from the Product Library thumbnails folder, keyed by intake id."""
    rows = db.execute(text("""SELECT r.path, r.file_version_id FROM mfg_remote_files r
        WHERE r.provider='dropbox' AND r.deleted_remote=false AND lower(r.path) LIKE :prefix"""),
        {"prefix": THUMBNAIL_DIR.lower() + "/%"}).all()
    found = {}
    for path, version in rows:
        name = path.rsplit("/", 1)[-1]
        if name.lower().endswith(".jpg"):
            found[name[:-4].upper()] = version
    return found


def _kind(record_class):
    if record_class in PLANNED:
        return "planned"
    if record_class == "ASSET_NOT_PRODUCT":
        return "asset"
    return "provisional"


def _sizing_library_map(db):
    """Product sizing previews (customer chart pages) keyed by manufacturing product id."""
    rows = db.scalars(select(MfgProductSizing)).all()
    out = {}
    for row in rows:
        thumb = "HF-APP-TSH-005_D006_M_ART-FORGE-GLOW-V1_3D-GHOST-FRONT.png"
        if row.preview_images:
            thumb = row.preview_images[0].get("asset_key") or thumb
        meta = row.sizing_meta or {}
        out[str(row.product_id)] = {
            "sizing_preview_path": f"/forge/preview/{row.permanent_id}",
            "sizing_thumb_asset": thumb,
            "preview_status": row.preview_status,
            "design_theme": meta.get("design_theme"),
            "concept_preview": bool(meta.get("concept_preview")),
        }
    return out


def library(db):
    """Every registered, provisional and planned record in one list, using HF-STD-001 labels only."""
    categories, types = _labels(db, "category"), _labels(db, "product_type")
    thumbs = _thumbnail_versions(db)
    sizing_map = _sizing_library_map(db)
    rows = []
    permanent = db.execute(text("""
        SELECT r.permanent_id,r.intake_id,r.product_id,p.name,r.classification,r.request,r.retired_at,r.allocated_at,
               p.updated_at, p.lifecycle_stage, p.id_category_mismatch, p.audience_for,
               p.apparel_fit, p.sleeve_construction, p.sleeve_length, p.apparel_hem, p.pocket, m.payload
        FROM mfg_registry_products r JOIN mfg_products p ON p.id=r.product_id
        LEFT JOIN LATERAL (SELECT payload FROM mfg_registry_manifests WHERE permanent_id=r.permanent_id AND kind='development'
            ORDER BY sequence DESC LIMIT 1) m ON TRUE
        ORDER BY r.permanent_id""")).mappings().all()
    for row in permanent:
        classification = row["classification"] or {}
        payload = row["payload"] or {}
        sizing = sizing_map.get(str(row["product_id"]), {})
        has_registry_thumb = row["intake_id"].upper() in thumbs
        has_thumb = has_registry_thumb or bool(sizing.get("sizing_thumb_asset"))
        lc = normalize_lifecycle(row["lifecycle_stage"])
        cat_code = classification.get("category")
        item = {
            "key": row["permanent_id"], "kind": "permanent", "record_class": None, "permanent_id": row["permanent_id"],
            "intake_id": row["intake_id"], "product_id": row["product_id"], "name": row["name"],
            "category_code": cat_code, "category": categories.get(cat_code),
            "product_type_code": classification.get("product_type"), "product_type": types.get(classification.get("product_type")),
            "lifecycle_stage": lc,
            "lifecycle_label": FORGE_LIFECYCLE_LABELS.get(lc, lc),
            "id_status": id_status(permanent_id=row["permanent_id"], intake_id=row["intake_id"], kind="permanent"),
            "id_category_mismatch": bool(row["id_category_mismatch"])
            or classification_mismatch(row["permanent_id"], cat_code),
            "status": "Retired" if row["retired_at"] else lc,
            "has_thumbnail": has_thumb, "has_registry_thumbnail": has_registry_thumb,
            "updated_at": row["updated_at"] or row["allocated_at"],
            "source": (row["request"] or {}).get("intake_id"),
            "concept_preview": sizing.get("preview_status") == "preview" or sizing.get("concept_preview"),
            "fit": row["apparel_fit"],
            "sleeve_construction": row["sleeve_construction"],
        }
        item.update(sizing)
        rows.append(item)
    for row in provisional_records(db):
        if row["permanent_id"]:
            continue
        record = row["record"]
        lc = normalize_lifecycle(record.get("lifecycle_stage") or "concept")
        linked = record.get("manufacturing_product_id")
        fit = sleeve = None
        if linked:
            try:
                prod = db.get(MfgProduct, UUID(str(linked)))
            except ValueError:
                prod = None
            if prod:
                fit = prod.apparel_fit
                sleeve = prod.sleeve_construction
                if lc != "archived":
                    lc = normalize_lifecycle(prod.lifecycle_stage)
        rows.append({
            "key": row["intake_id"], "kind": _kind(row["record_class"]), "record_class": row["record_class"],
            "permanent_id": None, "intake_id": row["intake_id"], "product_id": linked, "name": record.get("name") or row["intake_id"],
            "category_code": record.get("category"), "category": categories.get(record.get("category")),
            "product_type_code": record.get("product_type"), "product_type": types.get(record.get("product_type")),
            "lifecycle_stage": lc,
            "lifecycle_label": FORGE_LIFECYCLE_LABELS.get(lc, lc),
            "id_status": id_status(permanent_id=None, intake_id=row["intake_id"], kind=_kind(row["record_class"])),
            "status": lc,
            "has_thumbnail": row["intake_id"].upper() in thumbs, "updated_at": row["imported_at"],
            "source": record.get("source_location"),
            "fit": fit,
            "sleeve_construction": sleeve,
        })
    return rows


def _resolve(db, key):
    """Accept a permanent id, an intake id, or the manufacturing product id."""
    try:
        row = db.execute(text("SELECT permanent_id,intake_id FROM mfg_registry_products WHERE product_id=CAST(:k AS uuid)"), {"k": str(UUID(key))}).first()
    except ValueError:
        row = db.execute(text("SELECT permanent_id,intake_id FROM mfg_registry_products WHERE intake_id=:k OR permanent_id=upper(:k)"), {"k": key}).first()
    if row:
        return {"permanent_id": row[0], "intake_id": row[1]}
    if db.execute(text("SELECT 1 FROM mfg_registry_provisional WHERE intake_id=:k"), {"k": key}).first():
        return {"permanent_id": None, "intake_id": key}
    raise RegistryError("Product record not found", 404)


def library_detail(db, key):
    ref = _resolve(db, key)
    entry = next((item for item in library(db) if item["intake_id"] == ref["intake_id"]), None)
    if entry is None:
        raise RegistryError("Product record not found", 404)
    if ref["permanent_id"]:
        found = history(db, ref["permanent_id"])
        request = db.execute(text("SELECT request FROM mfg_registry_products WHERE permanent_id=:id"), {"id": ref["permanent_id"]}).scalar()
        entry["detail"] = {
            "description": request.get("description"), "legacy_aliases": request.get("legacy_aliases", []),
            "unresolved_issues": request.get("unresolved_issues", []),
            "manifests": [{"kind": m["kind"], "sequence": m["sequence"], "imported_at": m["imported_at"]} for m in found["manifests"]],
            "files": list({(f["version_id"], f["role"]): {"role": f["role"], "filename": f["original_filename"], "version": f["version_number"]}
                           for f in found["files"]}.values()),
        }
    else:
        record = db.execute(text("""SELECT record FROM mfg_registry_provisional WHERE intake_id=:k
            ORDER BY register_revision DESC LIMIT 1"""), {"k": ref["intake_id"]}).scalar()
        entry["detail"] = {
            "source_location": record.get("source_location"), "master_source_file": record.get("master_source_file"),
            "outstanding_decisions": record.get("outstanding_decisions", []), "possible_duplicates": record.get("possible_duplicates", []),
            "reference_images": record.get("images", []),
        }
    return entry


def thumbnail_version(db, key):
    ref = _resolve(db, key)
    return _thumbnail_versions(db).get(ref["intake_id"].upper())


def attach_photograph(db, identifier, actor_id):
    """Make the linked individual thumbnail the product's photograph (idempotent)."""
    ref = _resolve(db, identifier)
    if not ref["permanent_id"]:
        raise RegistryError("Only products with a permanent identifier have a photograph", 409)
    found = thumbnail_version(db, identifier)
    if found is None:
        raise RegistryError("No thumbnail is stored for this product", 404)
    version = db.get(MfgFileVersion, found)
    product_id = db.execute(text("SELECT product_id FROM mfg_registry_products WHERE permanent_id=:id"), {"id": ref["permanent_id"]}).scalar()
    attach_product_file(db, product_id, version.file_id, "photograph", actor_id)
    return {"permanent_id": ref["permanent_id"], "file_id": version.file_id}


def allocations(db, query):
    rows = db.execute(text("""
        SELECT r.permanent_id,r.intake_id,r.product_id,p.name,r.classification,r.retired_at,r.allocated_at,
               r.request->'unresolved_issues' AS unresolved_issues,
               ARRAY(SELECT a.alias FROM mfg_registry_aliases a WHERE a.permanent_id=r.permanent_id ORDER BY a.normalized) AS legacy_aliases
        FROM mfg_registry_products r JOIN mfg_products p ON p.id=r.product_id
        WHERE :q='' OR upper(r.permanent_id)=:q OR upper(p.code)=:q OR EXISTS (
            SELECT 1 FROM mfg_registry_aliases a WHERE a.permanent_id=r.permanent_id AND a.normalized=:q
        ) ORDER BY r.permanent_id
    """), {"q": query.strip().upper()}).mappings()
    rows_out = []
    for row in rows:
        item = dict(row)
        item["allocated_at"] = export_timestamp(item.get("allocated_at"))
        if item.get("retired_at") is not None:
            item["retired_at"] = export_timestamp(item["retired_at"])
        rows_out.append(item)
    return rows_out


def history(db, identifier):
    manifests = db.execute(text("""SELECT kind,sequence,payload,importer_id,imported_at FROM mfg_registry_manifests
        WHERE permanent_id=:id ORDER BY kind,sequence DESC"""), {"id": identifier}).mappings().all()
    files = db.execute(text("""
        SELECT f.kind,f.sequence,f.role,v.id AS version_id,v.original_filename,v.version_number,v.sha256
        FROM mfg_registry_manifest_files f JOIN mfg_file_versions v ON v.id=f.version_id
        WHERE f.permanent_id=:id ORDER BY f.kind,f.sequence DESC,v.original_filename
    """), {"id": identifier}).mappings()
    return {"manifests": [dict(row) for row in manifests], "files": [dict(row) for row in files]}


def sku(db, identifier, selections):
    if not db.execute(text("SELECT 1 FROM mfg_registry_products WHERE permanent_id=:id AND retired_at IS NULL"),
                      {"id": identifier}).first():
        raise RegistryError("Active product identity not found", 404)
    for field in ("fit", "size"):
        _term(db, field, selections[field])
    colorway = selections["colorway"]
    if colorway == "C000":
        raise RegistryError("C000 is for custom order configurations and has no stocked SKU", 409)
    if not db.execute(text("SELECT 1 FROM mfg_registry_colorways WHERE permanent_id=:id AND sequence=:number"),
                      {"id": identifier, "number": int(colorway[1:])}).first():
        raise RegistryError("Colorway is not confirmed for this product", 409)
    values = [identifier, selections["fit"], selections["size"], selections["colorway"]]
    if selections.get("stocked_configuration") == "V000":
        raise RegistryError("Stocked configuration numbers start at V001", 400)
    if selections.get("stocked_configuration"):
        values.append(selections["stocked_configuration"])
    return "-".join(values)


def development_products(db, apparel_only):
    from app.mfg.development import _applicable, _done, _photograph, _readiness, _requirements, progress_percent

    rows = db.execute(text("""
        SELECT r.permanent_id,r.intake_id,r.product_id,r.classification,r.request,r.allocated_at,m.payload,m.imported_at
        FROM mfg_registry_products r JOIN mfg_products p ON p.id=r.product_id
        LEFT JOIN LATERAL (SELECT payload,imported_at FROM mfg_registry_manifests
            WHERE permanent_id=r.permanent_id AND kind='development'
            ORDER BY sequence DESC LIMIT 1) m ON TRUE
        WHERE (NOT :apparel_only OR r.classification->>'category' IN ('APP', 'HAT'))
          AND r.retired_at IS NULL AND p.status<>'archived'
        ORDER BY r.permanent_id
    """), {"apparel_only": apparel_only}).mappings().all()
    result = []
    thumbs = _thumbnail_versions(db)
    for row in rows:
        product = db.get(MfgProduct, row["product_id"])
        requirements = _requirements(db, product.id)
        readiness = _readiness(db, product)["manufacturing_ready"]
        if product.lifecycle_stage == "discontinued":
            continue
        status = row["payload"] or {}
        result.append({
            "id": product.id, "name": product.name, "permanent_id": row["permanent_id"],
            "classification": row["classification"], "stage": product.lifecycle_stage,
            "priority": status.get("priority", (row["request"] or {}).get("priority")),
            "work_state": status.get("work_state", (row["request"] or {}).get("work_state") or "registered"),
            "blocker": status.get("blocker") or next((item.blocker for item in requirements if item.blocker), None),
            "progress": progress_percent(requirements),
            "missing": sum(not _done(item) for item in _applicable(requirements)),
            "ready": readiness, "photograph": _photograph(db, product.id),
            "has_thumbnail": row["intake_id"].upper() in thumbs,
            "updated_at": max(value for value in (product.updated_at, row["imported_at"], row["allocated_at"]) if value),
        })
    return result

def add_colorway(db, identifier, payload, actor_id):
    product = db.execute(text("SELECT retired_at FROM mfg_registry_products WHERE permanent_id=:id FOR UPDATE"),
                         {"id": identifier}).mappings().one_or_none()
    if product is None or product["retired_at"] is not None:
        raise RegistryError("Active product identity not found", 404)
    for color in payload["regions"].values():
        _term(db, "color", color)
    number = db.execute(text("SELECT coalesce(max(sequence),0)+1 FROM mfg_registry_colorways WHERE permanent_id=:id"),
                        {"id": identifier}).scalar()
    db.execute(text("""INSERT INTO mfg_registry_colorways (permanent_id, sequence, label, regions, source, created_by)
        VALUES (:id,:number,:label,CAST(:regions AS jsonb),:source,:actor)"""),
        {**payload, "id": identifier, "number": number, "regions": json.dumps(payload["regions"]), "actor": actor_id})
    return {"code": f"C{number:03d}", **payload}
