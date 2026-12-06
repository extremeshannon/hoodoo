"""Sales API. Live card capture is not enabled."""

from __future__ import annotations

import json
import os
from uuid import UUID
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.mfg.deps import require_mfg
from app.mfg import proofs
from app.mfg.sales_models import MfgSalesOrder
from app.mfg.configurator_models import MfgConfigAsset
from app.routers.mfg import file_version_response
from app.mfg.sales import (
    SalesError,
    accept_mock_webhook,
    add_address,
    add_contact,
    add_exemption,
    add_quote_line,
    add_tax_rule,
    allocate_payment,
    convert_quote,
    order_detail,
    create_invoice,
    create_quote,
    customer_summary,
    financial_dashboard,
    list_customers,
    invoice_pdf,
    invoices_csv,
    issue_invoice,
    portal_quotes,
    quote_detail,
    record_payment,
    release_order_line,
    revise_quote,
    set_quote_status,
    update_quote_line,
    void_invoice,
)
from app.models import User

router = APIRouter(prefix="/mfg/sales", tags=["manufacturing-sales"])


class ContactIn(BaseModel):
    name: str
    email: str | None = None
    phone: str | None = None
    user_id: UUID | None = None
    can_access_portal: bool = False


class AddressIn(BaseModel):
    kind: str
    lines: str
    region: str | None = None
    postal_code: str | None = None
    country: str | None = None


class TaxIn(BaseModel):
    jurisdiction: str
    rate: str
    category: str = "general"
    shipping_taxable: bool = False


class ExemptIn(BaseModel):
    jurisdiction: str
    certificate: str | None = None


class QuoteIn(BaseModel):
    customer_id: UUID
    jurisdiction: str | None = None
    notes: str | None = None


class QuoteLineIn(BaseModel):
    kind: str = "custom"
    description: str
    quantity: str
    unit_price: str
    taxable: bool = True
    product_id: UUID | None = None
    variant_id: UUID | None = None
    inventory_item_id: UUID | None = None
    price_break_qty: str | None = None
    price_break_price: str | None = None


class LinePatch(BaseModel):
    unit_price: str


class StatusIn(BaseModel):
    status: str


class InvoiceLineIn(BaseModel):
    sales_order_line_id: UUID
    quantity: str


class InvoiceIn(BaseModel):
    sales_order_id: UUID | None = None
    customer_id: UUID | None = None
    kind: str = "standard"
    jurisdiction: str | None = None
    shipping_amount: str | None = None
    amount: str | None = None
    lines: list[InvoiceLineIn] = []
    notes: str | None = None


class PaymentIn(BaseModel):
    customer_id: UUID
    method: str
    amount: str
    invoice_id: UUID | None = None
    allocate: str | None = None
    external_reference: str | None = None
    event_id: str | None = None
    card_number: str | None = None
    security_code: str | None = None


def _http(exc: SalesError | proofs.ProofError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    return financial_dashboard(db)


@router.get("/customers")
def get_customers(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    return {"customers": list_customers(db)}


@router.get("/customers/{customer_id}")
def get_customer(customer_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        return customer_summary(db, customer_id)
    except SalesError as exc:
        raise _http(exc) from exc


@router.post("/customers/{customer_id}/contacts", status_code=201)
def post_contact(customer_id: UUID, body: ContactIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = add_contact(db, customer_id, body.model_dump())
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/customers/{customer_id}/addresses", status_code=201)
def post_address(customer_id: UUID, body: AddressIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = add_address(db, customer_id, body.model_dump())
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/customers/{customer_id}/exemptions", status_code=201)
def post_exemption(customer_id: UUID, body: ExemptIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = add_exemption(db, customer_id, body.model_dump())
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/tax-rules", status_code=201)
def post_tax(body: TaxIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.admin"))):
    try:
        row = add_tax_rule(db, body.model_dump())
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "rate": str(row.rate)}


@router.post("/quotes", status_code=201)
def post_quote(body: QuoteIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = create_quote(db, body.model_dump())
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "number": row.number, "sent": False}


@router.post("/quotes/{quote_id}/lines", status_code=201)
def post_quote_line(quote_id: UUID, body: QuoteLineIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = add_quote_line(db, quote_id, body.model_dump())
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "unit_price": str(row.unit_price)}


@router.get("/quotes/{quote_id}")
def get_quote(quote_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        return quote_detail(db, quote_id)
    except SalesError as exc:
        raise _http(exc) from exc


@router.post("/quotes/{quote_id}/revise")
def post_revise(quote_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = revise_quote(db, quote_id)
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "revision": row.revision}


@router.patch("/quote-lines/{line_id}")
def patch_line(line_id: UUID, body: LinePatch, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = update_quote_line(db, line_id, body.model_dump())
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "unit_price": str(row.unit_price), "revision": row.revision}


@router.post("/quotes/{quote_id}/status")
def post_quote_status(quote_id: UUID, body: StatusIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = set_quote_status(db, quote_id, body.status)
    except SalesError as exc:
        raise _http(exc) from exc
    return {"status": row.status, "sent": False}


@router.post("/quotes/{quote_id}/convert", status_code=201)
def post_convert(quote_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = convert_quote(db, quote_id, user.id)
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "number": row.number}


@router.post("/quotes/{quote_id}/accept")
def post_accept(quote_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = convert_quote(db, quote_id, user.id, accept_draft=True)
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "number": row.number}


@router.get("/orders/{order_id}")
def get_order(order_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        return order_detail(db, order_id)
    except SalesError as exc:
        raise _http(exc) from exc


@router.post("/invoices", status_code=201)
def post_invoice(body: InvoiceIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = create_invoice(db, body.model_dump())
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "number": row.number, "subtotal": str(row.subtotal), "tax_state": row.tax_state, "tax_amount": str(row.tax_amount), "total": str(row.total), "status": row.status}


@router.post("/invoices/{invoice_id}/issue")
def post_issue(invoice_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = issue_invoice(db, invoice_id)
    except SalesError as exc:
        raise _http(exc) from exc
    return {"status": row.status}


@router.post("/invoices/{invoice_id}/void")
def post_void(invoice_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.approve"))):
    try:
        row = void_invoice(db, invoice_id)
    except SalesError as exc:
        raise _http(exc) from exc
    return {"status": row.status}


@router.get("/invoices/{invoice_id}/pdf")
def get_invoice_pdf(invoice_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        payload = invoice_pdf(db, invoice_id)
    except SalesError as exc:
        raise _http(exc) from exc
    return Response(content=payload, media_type="application/pdf")


@router.get("/export/invoices")
def get_export(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    return Response(content=invoices_csv(db), media_type="text/csv")


@router.post("/payments", status_code=201)
def post_payment(body: PaymentIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = record_payment(db, body.model_dump())
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "amount": str(row.amount)}


@router.post("/payments/{payment_id}/allocations", status_code=201)
def post_allocation(payment_id: UUID, invoice_id: UUID, amount: str, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.sales"))):
    try:
        row = allocate_payment(db, payment_id, invoice_id, amount)
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id}


@router.post("/payments/webhook")
async def post_webhook(request: Request, db: Session = Depends(get_db)):
    secret = os.environ.get("HOODOO_PAYMENT_WEBHOOK_SECRET", "")
    body = await request.body()
    if not secret:
        raise HTTPException(status_code=503, detail="Payment webhook secret is not configured")
    try:
        payload = json.loads(body.decode() or "{}")
        row = accept_mock_webhook(db, secret, body, request.headers.get("x-hoodoo-signature", ""), payload)
    except SalesError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "live": False}


@router.get("/portal/quotes")
def get_portal(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        return {"quotes": portal_quotes(db, user.id)}
    except SalesError as exc:
        raise _http(exc) from exc

class ProofRevisionIn(BaseModel):
    design_id: UUID
    artwork_version_id: UUID
    preview_version_id: UUID


class ProofDecisionIn(BaseModel):
    decision: Literal["approved", "changes_requested"]
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/quote-lines/{line_id}/proofs", status_code=201)
def post_proof(
    line_id: UUID, body: ProofRevisionIn, db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.sales")),
    _: User = Depends(require_mfg("mfg.files")),
):
    try:
        row = proofs.create_revision(db, line_id, body.design_id, body.artwork_version_id, body.preview_version_id, user.id)
        return proofs.proof_payload(row)
    except proofs.ProofError as exc:
        raise _http(exc) from exc


@router.get("/portal/proofs")
def get_portal_proofs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        return {"proofs": proofs.list_customer_proofs(db, user)}
    except proofs.ProofError as exc:
        raise _http(exc) from exc


@router.get("/portal/proofs/{proof_id}/preview")
def get_portal_proof_preview(proof_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        proof, _, _ = proofs.customer_proof(db, user, proof_id)
    except proofs.ProofError as exc:
        raise _http(exc) from exc
    response = file_version_response(db, proof.preview_version_id)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@router.get("/portal/proofs/{proof_id}/model/{resource}")
def get_portal_proof_model_resource(
    proof_id: UUID, resource: Literal["glb", "artwork"],
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    try:
        proof, _, _ = proofs.customer_proof(db, user, proof_id)
        model = proofs.customer_model(proof)
        if model is None:
            raise proofs.ProofError("Model preview not found", 404)
        if resource == "artwork":
            if not model["placement"]:
                raise proofs.ProofError("Model artwork not found", 404)
            version_id = proof.artwork_version_id
        else:
            asset = db.get(MfgConfigAsset, UUID(proof.configuration["asset_revision_id"]))
            if not asset or not asset.file_version_id:
                raise proofs.ProofError("Model preview not found", 404)
            version_id = asset.file_version_id
    except proofs.ProofError as exc:
        raise _http(exc) from exc
    response = file_version_response(db, version_id)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@router.post("/portal/proofs/{proof_id}/decision")
def post_portal_proof_decision(proof_id: UUID, body: ProofDecisionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        return proofs.proof_payload(proofs.decide(db, user, proof_id, body.decision, body.comment))
    except proofs.ProofError as exc:
        raise _http(exc) from exc


@router.get("/portal/orders")
def get_portal_orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        rows = db.scalars(select(MfgSalesOrder).where(MfgSalesOrder.customer_id.in_(proofs.customer_scope(db, user))))
        return {"orders": [{"id": row.id, "number": row.number, "status": row.status} for row in rows]}
    except proofs.ProofError as exc:
        raise _http(exc) from exc


@router.get("/portal/orders/{order_id}")
def get_portal_order(order_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        row = db.scalar(select(MfgSalesOrder).where(
            MfgSalesOrder.id == order_id, MfgSalesOrder.customer_id.in_(proofs.customer_scope(db, user))
        ))
        if row is None:
            raise proofs.ProofError("Order not found", 404)
        detail = order_detail(db, row.id)
        return {
            "id": detail["id"], "number": detail["number"], "status": detail["status"], "fulfillment": detail["fulfillment"],
            "lines": [
                {key: line[key] for key in ("description", "quantity", "unit_price", "proof_revision_id")}
                for line in detail["lines"]
            ],
        }
    except proofs.ProofError as exc:
        raise _http(exc) from exc

class OrderLineReleaseIn(BaseModel):
    product_release_id: UUID


@router.post("/order-lines/{line_id}/manufacturing-release")
def post_order_line_release(
    line_id: UUID, body: OrderLineReleaseIn, db: Session = Depends(get_db),
    user: User = Depends(require_mfg("mfg.approve")),
):
    try:
        row = release_order_line(db, line_id, body.product_release_id, user.id)
        return {"id": row.id, "product_release_id": row.product_release_id, "released_at": row.released_at}
    except SalesError as exc:
        raise _http(exc) from exc
