"""Configurator administration. Public publishing is refused."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.configurator_manufacturing import build_manufacturing_configuration
from app.mfg.configurator_materials import assign_panel_material, panel_material_settings
from app.mfg.configurator import (
    panel_payload,
    ConfiguratorError,
    add_asset,
    add_model_revision,
    archive_publication,
    build_snapshot,
    list_panels,
    list_publications,
    model_revision_payload,
    add_option,
    add_panel,
    add_rule,
    approve_design,
    create_config,
    design_for,
    design_quote,
    measurement_for,
    price_configuration,
    publish,
    readiness,
    save_design,
    save_measurement,
    specification,
    storefront_publication_for_product,
    update_design,
    append_panel_mesh,
    update_panel,
    validate_for_publication,
    public_snapshot_view,
    _latest_model_asset,
)
from app.mfg.glb_inspect import GlbInspectError, inspect_glb
from app.mfg.storage import StorageError, safe_storage_path
from app.mfg.configurator_models import MfgConfigAsset
from app.mfg.deps import permission_codes, require_mfg, user_can
from app.routers.mfg import _root, file_version_response
from app.models import User

router = APIRouter(prefix="/mfg/configurator", tags=["manufacturing-configurator"])


class ConfigIn(BaseModel):
    product_id: UUID
    mode: str = "options"
    base_price: str | None = None


class AssetIn(BaseModel):
    kind: str
    uri: str | None = None


class PanelIn(BaseModel):
    name: str
    material_slot: str | None = None
    locked: bool = False
    zone_code: str | None = None
    customer_label: str | None = None
    mesh_names: list[str] = Field(default_factory=list, max_length=64)
    settings: dict = Field(default_factory=dict)


class PanelMaterialIn(BaseModel):
    material_variant_id: UUID | None = None
    allowed_material_variant_ids: list[UUID] = Field(default_factory=list, max_length=32)
    material_upgrade_price: str | None = None


class PanelMeshIn(BaseModel):
    mesh_name: str = Field(min_length=1, max_length=120)


class PanelPatchIn(BaseModel):
    name: str | None = None
    material_slot: str | None = None
    zone_code: str | None = None
    customer_label: str | None = None
    mesh_names: list[str] | None = Field(default=None, max_length=64)
    locked: bool | None = None


class OptionIn(BaseModel):
    code: str
    name: str
    price_delta: str = "0"
    required: bool = False


class RuleIn(BaseModel):
    left_option_id: UUID
    right_option_id: UUID


class PriceIn(BaseModel):
    option_ids: list[UUID] = []
    client_price: str | None = None


class ArtworkRegionIn(BaseModel):
    zone: str
    left: float = Field(ge=0, lt=1)
    top: float = Field(ge=0, lt=1)
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)


class ModelRevisionIn(BaseModel):
    file_version_id: UUID
    family: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    zones: dict[Annotated[str, StringConstraints(min_length=1, max_length=40)], Annotated[str, StringConstraints(min_length=1, max_length=120)]] = Field(max_length=32)
    required_zones: list[Annotated[str, StringConstraints(min_length=1, max_length=40)]] | None = Field(default=None, max_length=32)
    test: bool = False
    artwork_regions: dict[str, ArtworkRegionIn] = Field(default_factory=dict, max_length=24)


class PublishIn(BaseModel):
    storefront_visible: bool = False


class ArtworkPlacementIn(BaseModel):
    zone: str
    region: str | None = None
    artwork_version_id: UUID | None = None
    rotation: float = Field(default=0, ge=-180, le=180)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    scale: float = Field(gt=0, le=1)


class DesignIn(BaseModel):
    config_id: UUID
    customer_id: UUID
    name: str
    option_ids: list[UUID] = []
    client_price: str | None = None
    asset_revision_id: UUID | None = None
    prior_design_id: UUID | None = None
    colors: dict[str, Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]] = Field(default_factory=dict, max_length=24)
    artwork_placement: ArtworkPlacementIn | None = None
    notes: str | None = None


class MeasureIn(BaseModel):
    customer_id: UUID
    name: str
    payload: dict = {}


def _http(exc: ConfiguratorError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("", status_code=201)
def post_config(body: ConfigIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = create_config(db, body.model_dump())
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "published": row.published}


@router.get("/products/{product_id}")
def get_ready(product_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return readiness(db, product_id)


@router.post("/{config_id}/assets", status_code=201)
def post_asset(config_id: UUID, body: AssetIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_asset(db, config_id, body.model_dump())
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "status": row.status, "supported": bool(row.uri)}


@router.post("/{config_id}/panels", status_code=201)
def post_panel(config_id: UUID, body: PanelIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_panel(db, config_id, body.model_dump())
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/panels/{panel_id}/meshes", status_code=201)
def post_panel_mesh(panel_id: UUID, body: PanelMeshIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = append_panel_mesh(db, panel_id, body.mesh_name)
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return panel_payload(row)


@router.patch("/panels/{panel_id}")
def patch_panel(panel_id: UUID, body: PanelPatchIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = update_panel(db, panel_id, body.model_dump(exclude_unset=True))
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return panel_payload(row)


@router.patch("/panels/{panel_id}/material")
def patch_panel_material(panel_id: UUID, body: PanelMaterialIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = assign_panel_material(
            db,
            panel_id,
            material_variant_id=body.material_variant_id,
            allowed_material_variant_ids=body.allowed_material_variant_ids or None,
            material_upgrade_price=body.material_upgrade_price,
        )
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "materials": panel_material_settings(db, row)}


@router.post("/{config_id}/options", status_code=201)
def post_option(config_id: UUID, body: OptionIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_option(db, config_id, body.model_dump())
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/{config_id}/rules", status_code=201)
def post_rule(config_id: UUID, body: RuleIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = add_rule(db, config_id, body.model_dump())
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/{config_id}/price")
def post_price(config_id: UUID, body: PriceIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        return price_configuration(db, config_id, body.option_ids, body.client_price)
    except ConfiguratorError as exc:
        raise _http(exc) from exc


@router.get("/{config_id}/panels")
def get_panels(config_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return {"panels": list_panels(db, config_id)}


@router.get("/{config_id}/publications")
def get_publications(config_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    return {"publications": list_publications(db, config_id)}


@router.post("/{config_id}/validate-publish")
def post_validate_publish(config_id: UUID, body: PublishIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.configurator_models import MfgConfigProduct

    config = db.get(MfgConfigProduct, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="Configuration not found")
    return validate_for_publication(db, config, storefront_visible=body.storefront_visible)


@router.post("/{config_id}/publish")
def post_publish(config_id: UUID, body: PublishIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.admin"))):
    try:
        row = publish(db, config_id, user.id, storefront_visible=body.storefront_visible)
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {
        "published": True,
        "publication_id": row.id,
        "revision": row.revision,
        "storefront_visible": row.storefront_visible,
    }


@router.post("/publications/{publication_id}/archive")
def post_archive_publication(publication_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.admin"))):
    try:
        row = archive_publication(db, publication_id)
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"status": row.status}


@router.get("/products/{product_id}/customer-preview")
def get_customer_preview(product_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    from app.mfg.configurator_models import MfgConfigProduct

    config = db.scalar(select(MfgConfigProduct).where(MfgConfigProduct.product_id == product_id))
    if config is None:
        raise HTTPException(status_code=404, detail="Configurator not found")
    model_asset = _latest_model_asset(db, config.id)
    return {
        "schema": "forge.configurator.preview.v1",
        "draft": build_snapshot(db, config, model_asset),
        "readiness": readiness(db, product_id),
        "published": public_snapshot_view(pub) if (pub := storefront_publication_for_product(db, product_id)) else None,
    }


@router.post("/designs", status_code=201)
def post_design(body: DesignIn, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.products"))):
    if body.artwork_placement and body.artwork_placement.artwork_version_id and not user_can(
        permission_codes(db, user.id), "mfg.download"
    ):
        raise HTTPException(status_code=404, detail="Artwork not found")
    try:
        row = save_design(db, body.model_dump())
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "revision": row.revision, "asset_revision_id": row.asset_revision_id, "price_state": row.price_state, "price_total": None if row.price_total is None else str(row.price_total)}


@router.get("/designs/{design_id}")
def get_design(design_id: UUID, customer_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = design_for(db, design_id, customer_id)
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "config_id": row.config_id, "name": row.name, "revision": row.revision, "asset_revision_id": row.asset_revision_id, "selections": row.selections}


@router.post("/designs/{design_id}/approve")
def post_approve(design_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.approve"))):
    try:
        row = approve_design(db, design_id)
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"status": row.status}


@router.patch("/designs/{design_id}")
def patch_design(design_id: UUID, name: str, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = update_design(db, design_id, {"name": name})
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"name": row.name}


@router.get("/designs/{design_id}/specification")
def get_spec(design_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        return specification(db, design_id)
    except ConfiguratorError as exc:
        raise _http(exc) from exc


@router.get("/designs/{design_id}/manufacturing-configuration")
def get_manufacturing_configuration(design_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.production"))):
    try:
        return build_manufacturing_configuration(db, design_id)
    except ConfiguratorError as exc:
        raise _http(exc) from exc


@router.post("/designs/{design_id}/quote", status_code=201)
def post_design_quote(design_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        return design_quote(db, design_id)
    except ConfiguratorError as exc:
        raise _http(exc) from exc


@router.post("/measurements", status_code=201)
def post_measurement(body: MeasureIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = save_measurement(db, body.model_dump())
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.get("/measurements/{measurement_id}")
def get_measurement(measurement_id: UUID, customer_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = measurement_for(db, measurement_id, customer_id)
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "name": row.name}

@router.post("/{config_id}/model-revisions", status_code=201)
def post_model_revision(
    config_id: UUID, body: ModelRevisionIn, db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.products")),
    __: User = Depends(require_mfg("mfg.files")),
):
    try:
        row = add_model_revision(
            db,
            config_id,
            body.file_version_id,
            body.family,
            body.zones,
            body.test,
            body.model_dump()["artwork_regions"],
            required_zones=body.required_zones,
        )
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return model_revision_payload(row)


@router.get("/model-revisions/{asset_id}/inspection")
def get_model_inspection(
    asset_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products")),
):
    row = db.get(MfgConfigAsset, asset_id)
    if row is None or row.file_version_id is None:
        raise HTTPException(status_code=404, detail="Model revision not found")
    from app.mfg.models import MfgFileVersion

    file_version = db.get(MfgFileVersion, row.file_version_id)
    if file_version is None:
        raise HTTPException(status_code=404, detail="Model revision not found")
    try:
        path = safe_storage_path(_root(), file_version.storage_key)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Stored file is missing")
    data = path.read_bytes()
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Model too large to inspect")
    try:
        return inspect_glb(data)
    except GlbInspectError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/model-revisions/{asset_id}/content")
def get_model_revision(
    asset_id: UUID, db: Session = Depends(get_db),
    _: User = Depends(require_mfg("mfg.products")),
    __: User = Depends(require_mfg("mfg.download")),
):
    row = db.get(MfgConfigAsset, asset_id)
    if row is None or row.file_version_id is None:
        raise HTTPException(status_code=404, detail="Model revision not found")
    response = file_version_response(db, row.file_version_id)
    response.headers["Cache-Control"] = "private, no-store"
    return response
