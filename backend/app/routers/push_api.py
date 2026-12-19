"""POST /api/push/register and /api/push/unregister: phones of the Hoodoo apps (Forge, HHIO, Hoodoo AK) send their
Expo push token after sign-in, and remove it on sign-out. See app/push.py."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import push
from app.database import get_db
from app.deps import get_current_user
from app.models import User

router = APIRouter(prefix="/api/push", tags=["push"])


class TokenIn(BaseModel):
    token: str
    app: str | None = None


@router.post("/register")
def register(body: TokenIn, user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    if not push.TOKEN_RE.match((body.token or "").strip()):
        raise HTTPException(status_code=400, detail="Not an Expo push token")
    push.register(db, user.id, body.token, body.app)
    return {"ok": True}


@router.post("/unregister")
def unregister(body: TokenIn, user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    push.unregister(db, user.id, body.token)
    return {"ok": True}
