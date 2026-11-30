"""Configurator administration. Public publishing is refused."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.configurator import (
    ConfiguratorError,
    add_asset,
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
    update_design,
)
from app.mfg.deps import require_mfg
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


class DesignIn(BaseModel):
    config_id: UUID
    customer_id: UUID
    name: str
    option_ids: list[UUID] = []
    client_price: str | None = None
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


@router.post("/{config_id}/publish")
def post_publish(config_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.admin"))):
    try:
        publish(db, config_id)
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"published": False}


@router.post("/designs", status_code=201)
def post_design(body: DesignIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = save_design(db, body.model_dump())
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "price_state": row.price_state, "price_total": None if row.price_total is None else str(row.price_total)}


@router.get("/designs/{design_id}")
def get_design(design_id: UUID, customer_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.products"))):
    try:
        row = design_for(db, design_id, customer_id)
    except ConfiguratorError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "name": row.name}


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
