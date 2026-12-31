"""Forge > Embroidery: thread colors on the ZSK and on the shelf.

Reading, counting and threading a needle need mfg.view; adding and removing colors need mfg.admin.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.embroidery import service as sv
from app.forge.north_actions import FLASH_KEY, actor
from app.forge.north_ui import render_page
from app.forge.router import reader
from app.mfg.deps import permission_codes, user_can
from app.mfg.inventory import InventoryError
from app.mfg.library import LibraryError
from app.models import User

router = APIRouter(prefix="/forge/embroidery", include_in_schema=False)
DB = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(reader)]
Worker = Annotated[User, Depends(actor("mfg.view"))]
Editor = Annotated[User, Depends(actor("mfg.admin"))]
ERRORS = (ValueError, InventoryError, LibraryError)


def _back(request: Request, msg: str, kind: str = "ok") -> RedirectResponse:
    request.session[FLASH_KEY] = [kind, msg[:300]]
    return RedirectResponse("/forge/embroidery", status_code=303)


def _int(value, label: str) -> int:
    try:
        return int(str(value).strip())
    except ValueError:
        raise ValueError(f"{label} must be a whole number") from None


@router.get("")
def index(request: Request, db: DB, user: Reader):
    if not sv.available(db):
        raise HTTPException(status_code=503, detail="Thread colors haven't been set up in this database")
    return render_page(request, "embroidery", active="embroidery", user=user, ctx={
        "title": "Embroidery", "E": sv.overview(db), "CHART": sv.palette(),
        "CAN_EDIT": user_can(permission_codes(db, user.id), "mfg.admin")})


@router.post("/add")
async def add(request: Request, db: DB, user: Editor):
    f = await request.form()
    try:
        items = sv.parse_list(str(f.get("colors") or ""))
        for number, sealed, opened in items:
            sv.add(db, number, sealed, opened, user.id)
    except ERRORS as e:
        db.rollback()
        return _back(request, str(e), "err")
    return _back(request, f"Saved {len(items)} color{'' if len(items) == 1 else 's'}: " + ", ".join(f"{n} {sv.palette()[n][0]}" for n, _, _ in items))


@router.post("/needles/{needle}")
async def needle(request: Request, needle: int, db: DB, user: Worker):
    f = await request.form()
    try:
        sv.set_needle(db, needle, f.get("item_id"), _int(f.get("cones") or sv.DEFAULT_CONES, "Cones"),
                      user.full_name or user.username or user.email, user.id)
    except ERRORS as e:
        db.rollback()
        return _back(request, str(e), "err")
    return _back(request, f"Needle {needle} updated")


@router.post("/threads/{item_id}/count")
async def count(request: Request, item_id: str, db: DB, user: Worker):
    f = await request.form()
    try:
        sv.set_shelf(db, item_id, _int(f.get("sealed"), "Sealed"), _int(f.get("open"), "Open"), user.id)
    except ERRORS as e:
        db.rollback()
        return _back(request, str(e), "err")
    return _back(request, "Count saved")


@router.post("/threads/{item_id}/remove")
async def remove(request: Request, item_id: str, db: DB, user: Editor):
    try:
        sv.remove(db, item_id, user.id)
    except ERRORS as e:
        db.rollback()
        return _back(request, str(e), "err")
    return _back(request, "Color removed")
