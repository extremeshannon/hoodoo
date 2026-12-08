"""Staff registry, intake, and manifest endpoints."""

import csv
import io
import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg import registry
from app.mfg.forge_lifecycle import normalize_lifecycle
from app.mfg.deps import require_mfg, require_mfg_any
from app.mfg.products import ProductError
from app.models import User

router = APIRouter(prefix="/mfg/registry", tags=["manufacturing-registry"])
Code = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]+(?:[-_][A-Z0-9]+)*$", max_length=40)]
Prefix = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Alias = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Identity = Annotated[str, StringConstraints(pattern=r"^HF-[A-Z]{3}-[A-Z]{3}-(?:[0-9]{3}|[1-9][0-9]{3,})$", max_length=40)]


class RegistryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Term(RegistryInput):
    dimension: str
    code: Code
    label: Label
    source: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class Classification(RegistryInput):
    category: Prefix
    product_type: Prefix
    brand: Code | None = None
    collection: Code | None = None
    application: Code | None = None
    age_group: Code | None = None
    fit: Code | None = None
    sleeve_construction: Code | None = None
    sleeve_length: Code | None = None
    hem: Code | None = None
    neckline: Code | None = None
    lifecycle: Code | None = None


class IntakeEvidence(RegistryInput):
    manifest_revision: int = Field(gt=0)
    manifest_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    assessment_path: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Intake(RegistryInput):
    contract: Literal["R001"]
    intake_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,124}$")]
    name: Label
    classification: Classification
    description: str | None = Field(default=None, max_length=8000)
    family_key: Label | None = None
    evidence: IntakeEvidence | None = None
    existing_product_id: UUID | None = None
    legacy_category_id: UUID | None = None
    legacy_aliases: list[Alias] = Field(default_factory=list, max_length=100)
    work_state: Literal["queued", "active"] = "queued"
    priority: int | None = Field(default=None, ge=1, le=10000)
    unresolved_issues: list[Label] = Field(default_factory=list, max_length=30)


class ManifestFile(RegistryInput):
    version_id: UUID
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None
    role: Annotated[str, StringConstraints(pattern=r"^[a-z_0-9]+$", max_length=40)]


class Manifest(RegistryInput):
    contract: Literal["R001"]
    sequence: int = Field(gt=0, le=2147483647)
    product_revision: int = Field(gt=0, le=2147483647)
    files: list[ManifestFile] = Field(default_factory=list, max_length=200)
    folder_id: Annotated[str, StringConstraints(pattern=r"^id:[A-Za-z0-9_-]+$", max_length=120)] | None = None
    source_reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)] | None = None
    work_state: Literal["queued", "active"] | None = None
    priority: int | None = Field(default=None, ge=1, le=10000)
    blocker: Label | None = None
    note: str | None = Field(default=None, max_length=8000)

    @model_validator(mode="after")
    def unique_file_roles(self):
        if len({(file.version_id, file.role) for file in self.files}) != len(self.files):
            raise ValueError("Duplicate file version and role")
        return self


class SKUIn(RegistryInput):
    fit: Code
    size: Code
    colorway: Annotated[str, StringConstraints(pattern=r"^C(?:[0-9]{3}|[1-9][0-9]{3,})$", max_length=20)]
    stocked_configuration: Annotated[str, StringConstraints(pattern=r"^V(?:[0-9]{3}|[1-9][0-9]{3,})$", max_length=20)] | None = None


@router.get("/terms")
def terms(db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    rows = db.execute(text("SELECT dimension,code,label,source FROM mfg_registry_terms ORDER BY dimension,code")).mappings()
    return {"contract": "R001", "terms": [dict(row) for row in rows]}


@router.post("/terms", status_code=201)
def add_term(body: Term, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.admin"))):
    if body.dimension not in registry.DIMENSIONS or (
        body.dimension in {"category", "product_type"} and (len(body.code) != 3 or not body.code.isascii() or not body.code.isalpha())
    ) or (body.dimension == "category" and body.code == "DOG"):
        raise HTTPException(400, "Unsupported registry dimension or code")
    values = {**body.model_dump(), "actor": user.id}
    row = db.execute(text("""INSERT INTO mfg_registry_terms (dimension,code,label,source,created_by)
        VALUES (:dimension,:code,:label,:source,:actor) ON CONFLICT DO NOTHING RETURNING code"""), values).scalar()
    if row is None:
        raise HTTPException(409, "Registry code is already governed")
    db.commit()
    return body


def _mutate(db, action, *args):
    try:
        result = action(db, *args)
        db.commit()
    except ProductError as exc:
        db.rollback()
        raise HTTPException(exc.status_code, str(exc)) from exc
    return result


@router.post("/allocations")
def allocate(body: Intake, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.registry"))):
    return _mutate(db, registry.allocate, body.model_dump(mode="json", exclude_none=True), user.id)


@router.get("/allocations")
def allocations(q: str = "", db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    return {"contract": "R001", "allocations": registry.allocations(db, q)}


@router.post("/allocations/{permanent_id}/retire")
def retire(permanent_id: Identity, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.admin"))):
    updated = db.execute(text("""UPDATE mfg_registry_products SET retired_at=now(),retired_by=:actor
        WHERE permanent_id=:id AND retired_at IS NULL RETURNING permanent_id"""), {"id": permanent_id, "actor": user.id}).scalar()
    if updated is None:
        raise HTTPException(404, "Active allocation not found")
    db.commit()
    return {"permanent_id": updated}


@router.put("/allocations/{permanent_id}/manifests/{kind}")
def manifest(permanent_id: Identity, kind: Literal["registration", "development"], body: Manifest,
             db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.registry"))):
    return _mutate(db, registry.register, permanent_id, kind, body.model_dump(mode="json", exclude_none=True), user.id)


class ProvisionalIn(RegistryInput):
    register_revision: int = Field(gt=0, le=2147483647)
    record_class: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{2,39}$")]
    record: dict

    @model_validator(mode="after")
    def bounded(self):
        if len(json.dumps(self.record)) > 200_000:
            raise ValueError("Provisional record is too large")
        return self


IntakeId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,124}$")]


@router.put("/provisional/{intake_id}")
def provisional_import(intake_id: IntakeId, body: ProvisionalIn, db: Session = Depends(get_db),
                       user: User = Depends(require_mfg("mfg.registry"))):
    return _mutate(db, registry.import_provisional, intake_id, body.register_revision, body.record_class, body.record, user.id)


@router.get("/provisional")
def provisional_list(db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    return {"contract": "R001", "records": registry.provisional_records(db)}


LibraryKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,124}$")]


def _read(action, *args):
    try:
        return action(*args)
    except ProductError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.get("/library")
def library(db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    """The whole manufacturing product library: permanent, provisional, planned and asset records."""
    rows = registry.library(db)
    counts = {kind: sum(1 for row in rows if row["kind"] == kind) for kind in ("permanent", "provisional", "planned", "asset")}
    lifecycle_counts = {stage: 0 for stage in ("concept", "in_work", "sample", "production", "on_hold", "archived")}
    for row in rows:
        if row.get("kind") == "asset":
            continue
        stage = normalize_lifecycle(row.get("lifecycle_stage"))
        if stage in lifecycle_counts:
            lifecycle_counts[stage] += 1
    return {"contract": "R001", "counts": counts, "lifecycle_counts": lifecycle_counts, "records": rows}


@router.get("/library/{key}")
def library_item(key: LibraryKey, db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    return _read(registry.library_detail, db, key)


@router.get("/library/{key}/thumbnail")
def library_thumbnail(key: LibraryKey, db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    """The one thumbnail linked for this record; it authorizes only that exact version."""
    from app.routers.mfg import file_version_response

    from app.mfg.models import MfgFileVersion

    version_id = _read(registry.thumbnail_version, db, key)
    version = db.get(MfgFileVersion, version_id) if version_id else None
    if version is None or (version.mime_type or "") not in ("image/jpeg", "image/png"):
        return Response(status_code=204)  # a known record without a thumbnail is not an error
    response = file_version_response(db, version_id)
    response.headers["Cache-Control"] = "private, max-age=300"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@router.put("/library/{key}/photograph")
def library_photograph(key: LibraryKey, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.registry"))):
    return _mutate(db, registry.attach_photograph, key, user.id)


@router.get("/allocations/{permanent_id}/manifests")
def history(permanent_id: Identity, db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    return registry.history(db, permanent_id)


@router.post("/allocations/{permanent_id}/sku")
def sku(permanent_id: Identity, body: SKUIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        return {"sku": registry.sku(db, permanent_id, body.model_dump(exclude_none=True))}
    except ProductError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.get("/apparel-development")
def apparel(db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    return {"products": registry.development_products(db, apparel_only=True)}


@router.get("/development")
def development(db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    return {"products": registry.development_products(db, apparel_only=False)}


@router.get("/allocations.csv")
def allocations_csv(db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    data = io.StringIO(newline="")
    writer = csv.writer(data)
    columns = ("intake_id", "permanent_id", "product_id", "name", "classification", "legacy_aliases", "unresolved_issues")
    writer.writerow(columns)
    for row in registry.allocations(db, ""):
        cells = []
        for key in columns:
            value = row[key]
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                value = "'" + value
            cells.append(value)
        writer.writerow(cells)
    return Response(data.getvalue(), media_type="text/csv")


@router.get("/products/{product_id}")
def product_registry(product_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    identifier = db.execute(text("SELECT permanent_id FROM mfg_registry_products WHERE product_id=:id"), {"id": product_id}).scalar()
    return {"permanent_id": identifier, **(registry.history(db, identifier) if identifier else {"files": [], "manifests": []})}


class FilenameIn(RegistryInput):
    file_version_id: UUID
    size: Code
    asset_type: Code
    description: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$", max_length=70)]
    extension: Annotated[str, StringConstraints(pattern=r"^[a-z0-9]{1,12}$")]


@router.post("/allocations/{permanent_id}/filename")
def generated_filename(permanent_id: Identity, body: FilenameIn, db: Session = Depends(get_db),
                       _: User = Depends(require_mfg_any("mfg.products", "mfg.registry"))):
    try:
        if body.size != "ALL":
            registry._term(db, "size", body.size)
        registry._term(db, "asset_type", body.asset_type)
    except ProductError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    revision = db.execute(text("""SELECT v.version_number
        FROM mfg_registry_products r JOIN mfg_registry_manifest_files f ON f.permanent_id=r.permanent_id
        JOIN mfg_file_versions v ON v.id=f.version_id
        WHERE r.permanent_id=:id AND r.retired_at IS NULL AND v.id=:version LIMIT 1"""),
        {"id": permanent_id, "version": body.file_version_id}).scalar()
    if revision is None:
        raise HTTPException(404, "Registered asset revision not found")
    return {"filename": f"{permanent_id}_R{revision:03d}_{body.size}_{body.asset_type}-{body.description}.{body.extension}"}


class ColorwayIn(RegistryInput):
    label: Label
    regions: dict[Label, Code] = Field(min_length=1, max_length=30)
    source: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


@router.post("/allocations/{permanent_id}/colorways", status_code=201)
def add_colorway(permanent_id: Identity, body: ColorwayIn,
                 db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.admin"))):
    return _mutate(db, registry.add_colorway, permanent_id, body.model_dump(), user.id)
