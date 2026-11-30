"""Grant manufacturing administration to one configured owner account."""

from __future__ import annotations

import logging

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.mfg.models import MfgRole, MfgUserRole
from app.models import User

logger = logging.getLogger(__name__)


def bootstrap_mfg_owner(db: Session, settings: Settings) -> None:
    email = (settings.mfg_owner_email or "").strip().lower()
    if not email:
        return
    user = db.scalar(select(User).where(User.email == email))
    if not user or not user.is_active or user.role not in ("staff", "admin"):
        logger.info("Manufacturing owner grant skipped; no active staff user for the configured email")
        return
    if db.execute(text("SELECT to_regclass('public.mfg_roles')")).scalar() is None:
        logger.info("Manufacturing owner grant skipped; roles are not migrated yet")
        return
    granted = False
    for code in ("mfg_admin", "mfg_backup"):
        role = db.scalar(select(MfgRole).where(MfgRole.code == code))
        if role is None:
            logger.info("Manufacturing owner grant skipped %s; roles are not migrated yet", code)
            continue
        existing = db.scalar(
            select(MfgUserRole).where(MfgUserRole.user_id == user.id, MfgUserRole.role_id == role.id)
        )
        if existing:
            continue
        db.add(MfgUserRole(user_id=user.id, role_id=role.id, granted_by=user.id))
        granted = True
    if granted:
        db.commit()
        logger.info("Granted manufacturing administration and backup operation to %s", user.email)
