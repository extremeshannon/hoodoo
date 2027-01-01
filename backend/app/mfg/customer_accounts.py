"""Customer record details and customer sign-in, managed from Forge.

A customer's main contact (name, email, phone) is their first portal contact, else their first
contact. The billing address is their first billing address. Turning on sign-in gives that contact a
hoodooak.com customer account (or links the existing one with that email) and sends a set-password
link; turning it off removes portal access. Staff accounts are never linked or changed here.
"""

from __future__ import annotations

import logging
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import shared_customers as shared
from app.mfg.business_models import MfgCustomer
from app.mfg.sales_models import MfgCustomerAddress, MfgCustomerContact
from app.mfg.terms import TERMS

logger = logging.getLogger(__name__)

KINDS = ("business", "individual", "wholesale", "retail")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CustomerError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def main_contact(db: Session, customer_id) -> MfgCustomerContact | None:
    rows = list(db.scalars(select(MfgCustomerContact).where(MfgCustomerContact.customer_id == customer_id)).all())
    return next((c for c in rows if c.can_access_portal), None) or (rows[0] if rows else None)


def billing_address(db: Session, customer_id) -> MfgCustomerAddress | None:
    rows = list(db.scalars(select(MfgCustomerAddress).where(MfgCustomerAddress.customer_id == customer_id)).all())
    return next((a for a in rows if a.kind == "billing"), None) or (rows[0] if rows else None)


def _clean(value) -> str | None:
    value = (value or "").strip()
    return value or None


def save_customer(db: Session, customer_id, data: dict) -> MfgCustomer:
    """Create (customer_id None) or update a customer with its main contact and billing address."""
    name = (data.get("name") or "").strip()
    if not name:
        raise CustomerError("A customer needs a name")
    kind = data.get("kind") or "business"
    if kind not in KINDS:
        raise CustomerError("Customer type is not configured")
    email = _clean(data.get("email"))
    if email:
        email = email.lower()
        if not _EMAIL_RE.match(email):
            raise CustomerError("That email address doesn't look right")
    old = db.get(MfgCustomer, customer_id) if customer_id is not None else None
    dup = shared.email_owner(db, email, not_loft_id=old.loft_customer_id if old else None)
    if dup:
        raise CustomerError(f"{dup['name']} already has that email on the customer list. Open their record instead.", 409)
    if customer_id is None:
        row = MfgCustomer(kind=kind, name=name)
        db.add(row)
        db.flush()
    else:
        row = db.get(MfgCustomer, customer_id, with_for_update=True)
        if row is None:
            raise CustomerError("Customer not found", 404)
    row.name, row.kind = name, kind
    row.notes = _clean(data.get("notes"))
    terms = _clean(data.get("payment_terms"))
    if terms:  # blank or not on the form: leave as is
        if terms not in TERMS:
            raise CustomerError("Payment terms are not on the list")
        row.payment_terms = terms
    row.active = bool(data.get("active", True))
    if not row.active:
        # An inactive customer can't see their orders and proofs.
        for c in db.scalars(select(MfgCustomerContact).where(MfgCustomerContact.customer_id == row.id)).all():
            c.can_access_portal = False

    contact_name = _clean(data.get("contact_name"))
    phone = _clean(data.get("phone"))
    contact = main_contact(db, row.id)
    if contact_name or email or phone:
        if contact is None:
            contact = MfgCustomerContact(customer_id=row.id, name=contact_name or name)
            db.add(contact)
        else:
            if contact.user_id and contact.can_access_portal and email != contact.email:
                raise CustomerError("Turn off sign-in before changing the email of a contact who can sign in", 409)
            contact.name = contact_name or contact.name or name
        contact.email, contact.phone = email, phone

    lines = _clean(data.get("address"))
    city, region, postal, country = (_clean(data.get(k)) for k in ("city", "region", "postal_code", "country"))
    address = billing_address(db, row.id)
    if lines or city or region or postal or country:
        text_lines = "\n".join(x for x in (lines, city) if x)
        if not text_lines:
            raise CustomerError("Add a street address or city")
        if address is None:
            address = MfgCustomerAddress(customer_id=row.id, kind="billing", lines=text_lines)
            db.add(address)
        address.lines, address.region, address.postal_code, address.country = text_lines, region, postal, country
    try:
        shared.push_to_loft(db, row)  # name, email, phone, address and active are shared with the loft
    except shared.SharedCustomerError as exc:
        db.rollback()
        raise CustomerError(str(exc)) from exc
    db.commit()
    return row


@dataclass
class SignInResult:
    message: str
    link: str | None = None  # set only when the email could not be sent, so staff can pass it on


def set_sign_in(db: Session, customer_id, enabled: bool, site_url: str | None = None) -> SignInResult:
    """Give the customer's main contact a hoodooak.com customer login, or take portal access away."""
    from app.config import get_settings
    from app.models import PasswordResetToken, User
    from app.password_reset_mail import send_account_setup_email
    from app.security import hash_password, hash_reset_token

    row = db.get(MfgCustomer, customer_id)
    if row is None:
        raise CustomerError("Customer not found", 404)
    contact = main_contact(db, row.id)
    if not enabled:
        if contact is not None:
            contact.can_access_portal = False
        if row.loft_customer_id is not None:
            shared.set_login(db, row.loft_customer_id, None)
        db.commit()
        return SignInResult(f"{row.name} can no longer see their orders, rigs or invoices when signed in")
    if not row.active:
        raise CustomerError("Make the customer active before turning on sign-in", 409)
    if contact is None or not contact.email:
        raise CustomerError("Add the contact's email first; it is their sign-in name")
    user = db.scalar(select(User).where(User.email == contact.email))
    if user is not None and user.role != "customer":
        raise CustomerError("That email belongs to a staff account. Use the customer's own email.", 409)
    created = user is None
    if created:
        user = User(
            email=contact.email,
            hashed_password=hash_password(secrets.token_urlsafe(32)),  # replaced when they set a password
            full_name=contact.name,
            role="customer",
        )
        db.add(user)
        db.flush()
        from app import forgeid
        forgeid.user_created_or_linked(user)
    elif not user.is_active:
        user.is_active = True
    contact.user_id = user.id
    contact.can_access_portal = True
    if row.loft_customer_id is not None:  # one login for hoodooak.com and heres-hopin-it-opens.com
        db.flush()
        try:
            shared.set_login(db, row.loft_customer_id, user.id)
        except shared.SharedCustomerError as exc:
            db.rollback()
            raise CustomerError(str(exc), 409) from exc

    settings = get_settings()
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None)))
    raw = secrets.token_urlsafe(32)
    hours = max(int(getattr(settings, "password_reset_token_hours", 24) or 24), 72)
    db.add(PasswordResetToken(user_id=user.id, token_sha256=hash_reset_token(raw), expires_at=datetime.now(UTC) + timedelta(hours=hours)))
    db.commit()
    # site_url is the customer site (hoodooak.com) as seen from the Forge request; the configured
    # PUBLIC_BASE_URL is localhost in the production compose file.
    link = f"{(site_url or settings.public_base_url).rstrip('/')}/reset-password?token={raw}"
    what = "Account created" if created else "Existing account linked"
    status = send_account_setup_email(user.email, link, hours, user.full_name or contact.name or "")
    if status == "sent":
        return SignInResult(f"{what} for {user.email}. A welcome email with a set-password link was sent.")
    if status == "test":
        return SignInResult(f"{what} for {user.email}. Store emails are in test mode, so the welcome email went to the store mailbox, "
                            f"not the customer. Send them this set-password link (valid {hours} hours):", link)
    logger.warning("Customer sign-in link for %s (email not sent: %s)", user.email, status)
    return SignInResult(
        f"{what} for {user.email}. The email couldn't be sent, so send them this set-password link (valid {hours} hours):",
        link,
    )


def portal_enabled(db: Session) -> bool:
    from app.mfg.sales_models import MfgSalesSettings

    row = db.get(MfgSalesSettings, 1)
    return bool(row and row.portal_enabled)


def set_portal_enabled(db: Session, enabled: bool) -> None:
    """Shop-wide switch for the customer pages on hoodooak.com/account (proofs and orders)."""
    from app.mfg.sales import _settings

    row = _settings(db)
    row.portal_enabled = bool(enabled)
    db.commit()
