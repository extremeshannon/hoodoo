"""Owner implementation center. It reads existing records and does not create a second checklist."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.deps import require_mfg
from app.mfg.setup import implementation_center
from app.models import User

router = APIRouter(prefix="/mfg/setup", tags=["manufacturing-setup"])


@router.get("")
def get_setup(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    return implementation_center(db)
