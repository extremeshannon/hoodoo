"""Admin login management. Shop role admin only. Passwords are never returned."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, nulls_last, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_admin
from app.mfg.models import MfgRole, MfgUserRole
from app.models import PasswordResetToken, User
from app.schemas import USERNAME_RE
from app import forgeid
from app.security import hash_password

router = APIRouter(prefix="/admin/accounts", tags=["accounts"])

SHOP_ROLES = (
    ("customer", "Customer"),
    ("staff", "Staff"),
    ("admin", "Admin"),
)


class RoleOut(BaseModel):
    code: str
    name: str


class AccountOut(BaseModel):
    id: UUID
    email: str
    username: str | None
    full_name: str | None
    role: str
    is_active: bool
    created_at: datetime
    manufacturing_roles: list[str]


class AccountList(BaseModel):
    shop_roles: list[RoleOut]
    manufacturing_roles: list[RoleOut]
    accounts: list[AccountOut]


class AccountCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    username: str | None = Field(None, max_length=32)
    full_name: str | None = Field(None, max_length=255)
    role: str = "staff"
    manufacturing_roles: list[str] = []


class AccountPatch(BaseModel):
    email: EmailStr | None = None
    username: str | None = Field(None, max_length=32)
    full_name: str | None = Field(None, max_length=255)
    role: str | None = None
    is_active: bool | None = None
    manufacturing_roles: list[str] | None = None


class PasswordIn(BaseModel):
    password: str = Field(..., min_length=8, max_length=128)


def _clean_username(raw: str | None) -> str | None:
    uname = (raw or "").strip().lower()
    if not uname:
        return None
    if not USERNAME_RE.fullmatch(uname):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username must be 3–32 characters: letters, digits, period, underscore, or hyphen.",
        )
    return uname


def _shop_role(role: str) -> str:
    if role not in {code for code, _name in SHOP_ROLES}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown shop role.")
    return role


def _known_mfg(db: Session) -> dict[str, MfgRole]:
    rows = db.scalars(select(MfgRole).order_by(MfgRole.code)).all()
    return {row.code: row for row in rows}


def _mfg_codes(db: Session, user_id: UUID) -> list[str]:
    rows = db.execute(
        select(MfgRole.code)
        .join(MfgUserRole, MfgUserRole.role_id == MfgRole.id)
        .where(MfgUserRole.user_id == user_id)
        .order_by(MfgRole.code)
    ).all()
    return [row[0] for row in rows]


def _account_out(db: Session, user: User) -> AccountOut:
    return AccountOut(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        manufacturing_roles=_mfg_codes(db, user.id),
    )


def _catalog(db: Session) -> tuple[list[RoleOut], list[RoleOut]]:
    shop = [RoleOut(code=code, name=name) for code, name in SHOP_ROLES]
    manufacturing = [RoleOut(code=row.code, name=row.name) for row in _known_mfg(db).values()]
    return shop, manufacturing


def _other_active_admins(db: Session, user_id: UUID) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == "admin", User.is_active.is_(True), User.id != user_id)
        )
        or 0
    )


def _keep_an_admin(db: Session, actor: User, target: User, next_role: str, next_active: bool) -> None:
    losing_admin = target.role == "admin" and target.is_active and not (next_role == "admin" and next_active)
    if not losing_admin:
        return
    if _other_active_admins(db, target.id) < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Keep at least one active admin.",
        )
    if actor.id == target.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot remove your own admin access.",
        )


def _set_mfg_roles(db: Session, user: User, codes: list[str], granted_by: UUID) -> None:
    wanted = []
    seen: set[str] = set()
    for code in codes:
        clean = (code or "").strip()
        if not clean or clean in seen:
            continue
        seen.add(clean)
        wanted.append(clean)
    if user.role == "customer" and wanted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Manufacturing access requires a staff or admin login.",
        )
    known = _known_mfg(db)
    unknown = [code for code in wanted if code not in known]
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unknown manufacturing role.",
        )
    db.execute(delete(MfgUserRole).where(MfgUserRole.user_id == user.id))
    for code in wanted:
        db.add(MfgUserRole(user_id=user.id, role_id=known[code].id, granted_by=granted_by))


def _username_taken(db: Session, username: str, except_id: UUID | None = None) -> bool:
    found = db.scalar(select(User).where(User.username == username))
    return found is not None and found.id != except_id


def _email_taken(db: Session, email: str, except_id: UUID | None = None) -> bool:
    found = db.scalar(select(User).where(User.email == email))
    return found is not None and found.id != except_id


@router.get("", response_model=AccountList)
def list_accounts(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    shop, manufacturing = _catalog(db)
    users = db.scalars(select(User).order_by(nulls_last(User.username.asc()), User.email.asc())).all()
    return AccountList(
        shop_roles=shop,
        manufacturing_roles=manufacturing,
        accounts=[_account_out(db, user) for user in users],
    )


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(body: AccountCreate, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    email = body.email.lower().strip()
    username = _clean_username(body.username)
    role = _shop_role(body.role)
    if _email_taken(db, email):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already used.")
    if username and _username_taken(db, username):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already used.")
    name = (body.full_name or "").strip() or None
    if forgeid.email_in_use(email):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="That email already has a shared account from another site. They can sign in here with it; then give them staff access.")
    user = User(
        email=email,
        username=username,
        hashed_password=hash_password(body.password),
        full_name=name,
        role=role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    forgeid.user_created(user)
    _set_mfg_roles(db, user, body.manufacturing_roles, actor.id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That login is already used.")
    db.refresh(user)
    return _account_out(db, user)


@router.patch("/{user_id}", response_model=AccountOut)
def update_account(
    user_id: UUID,
    body: AccountPatch,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('hoodoo-account-access', 0))"))
    db.refresh(actor)
    if not actor.is_active or actor.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    user = db.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    data = body.model_dump(exclude_unset=True)
    next_role = _shop_role(data["role"]) if "role" in data and data["role"] is not None else user.role
    next_active = data["is_active"] if "is_active" in data and data["is_active"] is not None else user.is_active
    _keep_an_admin(db, actor, user, next_role, next_active)
    if "email" in data and data["email"] is not None:
        email = data["email"].lower().strip()
        if _email_taken(db, email, user.id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already used.")
        if email != user.email:
            user.email = email
            forgeid.email_changed(user)
    if "username" in data:
        username = _clean_username(data["username"])
        if username and _username_taken(db, username, user.id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already used.")
        if username != user.username:
            forgeid.username_changed(user, username)
        user.username = username
    if "full_name" in data:
        user.full_name = (data["full_name"] or "").strip() or None
    user.role = next_role
    user.is_active = next_active
    if next_role == "customer":
        incoming = data.get("manufacturing_roles") or []
        if incoming:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Manufacturing access requires a staff or admin login.",
            )
        _set_mfg_roles(db, user, [], actor.id)
    elif "manufacturing_roles" in data:
        _set_mfg_roles(db, user, data["manufacturing_roles"] or [], actor.id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That login is already used.")
    db.refresh(user)
    return _account_out(db, user)


@router.post("/{user_id}/password")
def set_password(
    user_id: UUID,
    body: PasswordIn,
    background: BackgroundTasks,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    user.hashed_password = hash_password(body.password)
    user.credential_version += 1
    forgeid.password_set(user)
    db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None)
        )
    )
    db.commit()
    from app.password_reset_mail import queue_password_changed

    queue_password_changed(background, user, "by a Hoodoo AK admin")
    return {"ok": True}
