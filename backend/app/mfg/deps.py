"""Manufacturing authorization. Shop role is required, then an explicit mfg grant."""

from __future__ import annotations

from typing import Annotated, Callable

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.mfg.models import MfgPermission, MfgRolePermission, MfgUserRole
from app.models import User

# Pages that have a working screen in this phase. The rest stay visible and disabled.
IMPLEMENTED_SECTIONS = {
    "dashboard": True,
    "branding": True,
    "files": True,
    "suppliers": True,
    "locations": True,
    "products": True,
    "patterns": True,
    "materials": True,
    "thread": True,
    "inventory": True,
    "purchasing": True,
    "sales": True,
    "equipment": True,
    "instructions": True,
    "bom": True,
    "production": True,
    "settings": True,
    "configurator": True,
    "store": True,
    "shipping": True,
    "reports": True,
    "floor": True,
    "setup": True,
    "shop": True,
    "designs": True,
}


def permission_codes(db: Session, user_id) -> set[str]:
    rows = db.execute(
        select(MfgPermission.code)
        .join(MfgRolePermission, MfgRolePermission.permission_id == MfgPermission.id)
        .join(MfgUserRole, MfgUserRole.role_id == MfgRolePermission.role_id)
        .where(MfgUserRole.user_id == user_id)
    ).all()
    return {row[0] for row in rows}


def user_can(codes: set[str], required: str, *, implied: bool = True) -> bool:
    # Backup access is a separate grant. Manufacturing administration does not include it.
    if implied and required != "mfg.backup" and "mfg.admin" in codes:
        return True
    return required in codes


def require_mfg_member() -> Callable:
    """Staff with any manufacturing grant, including backup-only operators."""

    def _dep(
        db: Annotated[Session, Depends(get_db)],
        user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if user.role not in ("staff", "admin"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        codes = permission_codes(db, user.id)
        if not codes or not (user_can(codes, "mfg.view") or "mfg.backup" in codes):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        return user

    return _dep


def require_mfg_any(*accepted: str) -> Callable:
    """Any one of the listed grants. Administrators keep access through the implied admin grant."""

    def _dep(
        db: Annotated[Session, Depends(get_db)],
        user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if user.role not in ("staff", "admin"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        codes = permission_codes(db, user.id)
        if not codes or not any(user_can(codes, code) for code in accepted):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        return user

    return _dep


def require_mfg(code: str) -> Callable:
    def _dep(
        db: Annotated[Session, Depends(get_db)],
        user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if user.role not in ("staff", "admin"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        codes = permission_codes(db, user.id)
        if not codes or not user_can(codes, code):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        return user

    return _dep
