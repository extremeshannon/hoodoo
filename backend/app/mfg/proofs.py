"""Quote proofs belong to a customer and capture the exact files and design shown."""

from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.mfg.configurator_models import MfgConfigAsset, MfgConfigProduct, MfgSavedDesign
from app.mfg.business_models import MfgCustomer
from app.mfg.models import MfgBrandingFile, MfgFile, MfgFileVersion
from app.mfg.sales_models import (
    MfgCustomerContact,
    MfgQuote,
    MfgQuoteLine,
    MfgQuoteProofRevision,
    MfgSalesSettings,
)

PREVIEW_TYPES = {"application/pdf", "image/png", "image/jpeg", "image/webp"}


class ProofError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.status_code = status_code


def customer_scope(db: Session, user):
    settings = db.get(MfgSalesSettings, 1)
    if user.role != "customer" or not settings or not settings.portal_enabled:
        raise ProofError("The customer portal is unavailable", 403)
    return select(MfgCustomerContact.customer_id).where(
        MfgCustomerContact.user_id == user.id,
        MfgCustomerContact.can_access_portal.is_(True),
    )


def _latest(db: Session, line_id):
    return db.scalar(
        select(MfgQuoteProofRevision)
        .where(MfgQuoteProofRevision.quote_line_id == line_id)
        .order_by(MfgQuoteProofRevision.revision.desc())
        .limit(1)
    )


def _check_design_current(db: Session, design_id):
    design = db.get(MfgSavedDesign, design_id, with_for_update=True, populate_existing=True)
    if db.scalar(select(MfgSavedDesign.id).where(MfgSavedDesign.prior_design_id == design_id)):
        raise ProofError("The configuration has a newer revision")
    return design


def authorize_association(db: Session, customer_id, file_ids):
    # Serializes ownership checks when two quotes attach versions of the same file.
    db.scalars(select(MfgFile).where(MfgFile.id.in_(file_ids)).order_by(MfgFile.id).with_for_update()).all()
    versions = select(MfgFileVersion.id).where(MfgFileVersion.file_id.in_(file_ids))
    foreign_proof = db.scalar(
        select(MfgQuoteProofRevision.id)
        .join(MfgQuoteLine, MfgQuoteLine.id == MfgQuoteProofRevision.quote_line_id)
        .join(MfgQuote, MfgQuote.id == MfgQuoteLine.quote_id)
        .where(
            MfgQuote.customer_id != customer_id,
            or_(MfgQuoteProofRevision.artwork_version_id.in_(versions), MfgQuoteProofRevision.preview_version_id.in_(versions)),
        ).limit(1)
    )
    customer = db.get(MfgCustomer, customer_id)
    if customer is None:
        raise ProofError("Customer not found", 404)
    foreign_branding = db.scalar(select(MfgBrandingFile.file_id).where(
        MfgBrandingFile.file_id.in_(file_ids), MfgBrandingFile.customer_id.is_distinct_from(customer.branding_customer_id)
    ).limit(1))
    if foreign_proof or foreign_branding:
        raise ProofError("A selected file belongs to another customer", 409)


def create_revision(db: Session, line_id, design_id, artwork_id, preview_id, actor_id):
    line = db.get(MfgQuoteLine, line_id)
    if line is None:
        raise ProofError("Quote line not found", 404)
    quote = db.get(MfgQuote, line.quote_id, with_for_update=True, populate_existing=True)
    if quote.status != "draft" or line.revision != quote.revision:
        raise ProofError("Proofs require a line on the current draft revision")
    design = db.get(MfgSavedDesign, design_id)
    if design is None or design.customer_id != quote.customer_id:
        raise ProofError("Design not found for this customer", 404)
    design = _check_design_current(db, design.id)
    config = db.get(MfgConfigProduct, design.config_id)
    if not line.product_id or config.product_id != line.product_id:
        raise ProofError("The configuration must belong to the selected product")
    placement = (design.selections or {}).get("artwork_placement") or {}
    if placement.get("artwork_version_id") and placement["artwork_version_id"] != str(artwork_id):
        raise ProofError("The artwork must match the saved configuration revision")
    asset = db.get(MfgConfigAsset, design.asset_revision_id) if design.asset_revision_id else None
    artwork = db.get(MfgFileVersion, artwork_id)
    preview = db.get(MfgFileVersion, preview_id)
    if artwork is None or preview is None:
        raise ProofError("File version not found", 404)
    if preview.mime_type not in PREVIEW_TYPES:
        raise ProofError("A customer preview requires PDF, PNG, JPEG, or WebP", 400)
    if any(version.status == "archived" for version in (artwork, preview)):
        raise ProofError("Archived files cannot be sent for proof review")

    authorize_association(db, quote.customer_id, {artwork.file_id, preview.file_id})
    previous = _latest(db, line.id)
    revision = MfgQuoteProofRevision(
        quote_line_id=line.id,
        revision=previous.revision + 1 if previous else 1,
        design_id=design.id,
        configuration={
            "design_revision": design.revision,
            "asset_revision_id": str(design.asset_revision_id) if design.asset_revision_id else None,
            "model": {"revision": asset.revision, **asset.model_contract} if asset and asset.model_contract else None,
            "name": design.name,
            "selections": design.selections,
            "product_id": str(line.product_id),
            "variant_id": str(line.variant_id) if line.variant_id else None,
        },
        artwork_version_id=artwork.id,
        preview_version_id=preview.id,
        created_by=actor_id,
    )
    db.add(revision)
    db.commit()
    return revision


def approved_revisions(db: Session, quote, lines):
    """Preserve existing unproofed quotes. A proof workflow cannot skip approval on a new draft revision."""
    has_proofs = db.scalar(
        select(MfgQuoteProofRevision.id)
        .join(MfgQuoteLine, MfgQuoteLine.id == MfgQuoteProofRevision.quote_line_id)
        .where(MfgQuoteLine.quote_id == quote.id)
        .limit(1)
    )
    if has_proofs is None:
        return {}
    approved = {}
    for line in lines:
        if line.product_id is None:
            continue
        proof = _latest(db, line.id)
        if proof is None or proof.decision != "approved":
            raise ProofError("Current customer proof approval is required for each configured line")
        _check_design_current(db, proof.design_id)
        approved[line.id] = proof.id
    if not approved:
        raise ProofError("The current quote revision has no approved proof")
    return approved


def list_customer_proofs(db: Session, user):
    rows = db.execute(
        select(MfgQuoteProofRevision, MfgQuoteLine.revision, MfgQuote.revision, MfgQuote.status)
        .join(MfgQuoteLine, MfgQuoteLine.id == MfgQuoteProofRevision.quote_line_id)
        .join(MfgQuote, MfgQuote.id == MfgQuoteLine.quote_id)
        .where(MfgQuote.customer_id.in_(customer_scope(db, user)))
        .order_by(MfgQuoteProofRevision.quote_line_id, MfgQuoteProofRevision.revision.desc())
    ).all()
    designs = {proof.design_id for proof, _, _, _ in rows}
    revised = set(db.scalars(select(MfgSavedDesign.prior_design_id).where(MfgSavedDesign.prior_design_id.in_(designs))))
    seen_lines = set()
    history = []
    for proof, line_revision, quote_revision, status in rows:
        current = proof.quote_line_id not in seen_lines and line_revision == quote_revision and proof.design_id not in revised
        seen_lines.add(proof.quote_line_id)
        history.append({
            **proof_payload(proof),
            "current": current,
            "can_decide": current and proof.decision is None and status in {"draft", "sent", "viewed"},
        })
    return history


def customer_proof(db: Session, user, proof_id):
    row = db.execute(
        select(MfgQuoteProofRevision, MfgQuoteLine, MfgQuote)
        .join(MfgQuoteLine, MfgQuoteLine.id == MfgQuoteProofRevision.quote_line_id)
        .join(MfgQuote, MfgQuote.id == MfgQuoteLine.quote_id)
        .where(MfgQuoteProofRevision.id == proof_id, MfgQuote.customer_id.in_(customer_scope(db, user)))
    ).one_or_none()
    if row is None:
        raise ProofError("Proof not found", 404)
    return row


def decide(db: Session, user, proof_id, decision: str, comment: str | None):
    proof, line, quote = customer_proof(db, user, proof_id)
    quote = db.get(MfgQuote, quote.id, with_for_update=True, populate_existing=True)
    db.refresh(proof)
    if line.revision != quote.revision or _latest(db, line.id).id != proof.id:
        raise ProofError("This proof has been superseded")
    _check_design_current(db, proof.design_id)
    if proof.decision is not None:
        if proof.decided_by == user.id and proof.decision == decision and proof.comment == comment:
            return proof
        raise ProofError("A decision has already been recorded")
    if quote.status not in {"draft", "sent", "viewed"}:
        raise ProofError("This quote is closed for proof review")
    proof.decision = decision
    proof.comment = comment
    proof.decided_by = user.id
    proof.decided_at = datetime.now(timezone.utc)
    db.commit()
    return proof


def customer_model(proof):
    model = proof.configuration.get("model")
    if not model or (model.get("test") and not get_settings().mfg_allow_test_proof_models):
        return None
    selections = proof.configuration.get("selections") or {}
    placement = selections.get("artwork_placement") or {}
    if placement.get("artwork_version_id") != str(proof.artwork_version_id):
        placement = None
    return {**model, "colors": selections.get("colors") or {}, "placement": placement}


def proof_payload(proof):
    return {
        "id": proof.id,
        "quote_line_id": proof.quote_line_id,
        "revision": proof.revision,
        "configuration": {
            key: proof.configuration[key] for key in ("design_revision", "name", "product_id", "variant_id")
        },
        "model": customer_model(proof),
        "decision": proof.decision,
        "comment": proof.comment,
    }
