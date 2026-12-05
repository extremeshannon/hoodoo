"""Forge Command mailbox. ChatGPT posts an assignment. Cursor posts the result."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge.models import ForgeCommandAssignment
from app.forge.router import _staff
from app.models import User

router = APIRouter(prefix="/v1/forge/command", tags=["forge-command"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)
KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,80}$")
MAX_TEXT = 8000


class AssignmentIn(BaseModel):
    key: str
    assignment: str = Field(min_length=1, max_length=MAX_TEXT)


class ResultIn(BaseModel):
    result: str = Field(min_length=1, max_length=MAX_TEXT)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_key(key: str) -> str:
    cleaned = key.strip()
    if not KEY_RE.fullmatch(cleaned):
        raise HTTPException(status_code=422, detail="Assignment key must be 8 to 80 letters, numbers, or . _ : -")
    return cleaned


def _out(row: ForgeCommandAssignment) -> dict:
    return {
        "key": row.key,
        "assignment": row.assignment,
        "result": row.result,
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def staff_user(
    request: Request,
    db: Session = Depends(get_db),
    token: str | None = Depends(oauth2_scheme),
) -> User:
    return _staff(db, request, token, "mfg.view")


@router.post("/assignments", status_code=status.HTTP_201_CREATED)
def submit_assignment(
    body: AssignmentIn,
    db: Session = Depends(get_db),
    user: User = Depends(staff_user),
):
    key = _check_key(body.key)
    digest = _sha(body.assignment)
    existing = db.scalar(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key == key))
    if existing is not None:
        if existing.assignment_sha256 != digest:
            raise HTTPException(status_code=409, detail="This assignment key was already used for different text.")
        return _out(existing)
    row = ForgeCommandAssignment(
        id=uuid4(),
        key=key,
        assignment=body.assignment,
        assignment_sha256=digest,
        status="open",
        created_by=user.id,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get("/assignments/{key}")
def read_assignment(
    key: str,
    db: Session = Depends(get_db),
    _: User = Depends(staff_user),
):
    cleaned = _check_key(key)
    row = db.scalar(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key == cleaned))
    if row is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    return _out(row)


@router.get("/assignments")
def list_open(
    db: Session = Depends(get_db),
    _: User = Depends(staff_user),
):
    rows = db.scalars(
        select(ForgeCommandAssignment)
        .where(ForgeCommandAssignment.status == "open")
        .order_by(ForgeCommandAssignment.created_at)
    ).all()
    return {"assignments": [_out(row) for row in rows]}


@router.post("/assignments/{key}/result")
def submit_result(
    key: str,
    body: ResultIn,
    db: Session = Depends(get_db),
    _: User = Depends(staff_user),
):
    cleaned = _check_key(key)
    row = db.scalar(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key == cleaned))
    if row is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    digest = _sha(body.result)
    if row.result_sha256 is not None and row.result_sha256 != digest:
        raise HTTPException(status_code=409, detail="This assignment already has a different result.")
    if row.result is None:
        row.result = body.result
        row.result_sha256 = digest
        row.status = "done"
        row.updated_at = datetime.now(UTC)
        db.commit()
        db.refresh(row)
    return _out(row)
