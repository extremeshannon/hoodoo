"""Storefront emails: order receipts and shop alerts, inquiry receipts and alerts, order status updates.

The emails themselves (wording, layout) are templates in app/templates/email/store/, listed in
app/store_mail/registry.py. This module only gathers the data and queues them. Staff turn each one on or off,
preview it and send a test in Forge > Orders > Store Emails.
"""

from __future__ import annotations

from typing import Any

from fastapi import BackgroundTasks

from app.store_mail import send as sm
from app.store_mail.registry import status_email_key

STATUS_TEXT = {
    "submitted": "Order received", "confirmed": "Confirmed & paid", "artwork": "Artwork approved",
    "in_production": "In production", "qc": "Quality check", "ready": "Ready / shipped",
    "completed": "Completed", "cancelled": "Cancelled",
}

CARRIERS = {  # carrier -> tracking page (number appended)
    "USPS": "https://tools.usps.com/go/TrackConfirmAction?tLabels=",
    "UPS": "https://www.ups.com/track?tracknum=",
    "FedEx": "https://www.fedex.com/fedextrack/?trknbr=",
    "DHL": "https://www.dhl.com/us-en/home/tracking/tracking-express.html?tracking-id=",
}


def order_number(order_id) -> str:
    return "HAK-" + str(order_id).replace("-", "")[:8].upper()


def order_link(order_id) -> str:
    return f"{sm.site_url()}/portal-order.html?id={order_id}"


def tracking_url(carrier: str | None, number: str | None) -> str:
    if not number:
        return ""
    base = CARRIERS.get((carrier or "").strip())
    return base + "".join(number.split()) if base else ""


def _first(name: str | None) -> str:
    return (name or "").strip().split(" ")[0]


def queue_order_placed(bg: BackgroundTasks, order: dict[str, Any], customer_email: str, customer_name: str) -> bool:
    """order: id, number, lines[{qty,name,label,total}], subtotal, shipping, total, delivery, note, address; optional paid
    (card payment confirmed by Stripe) and payment_mode ('test' adds a Stripe TEST tag to the subjects)."""
    tag = "[Stripe TEST] " if order.get("payment_mode") == "test" else ""
    ref = f"order:{order['id']}"
    try:
        from app import push
        push.staff_alert(f"New web order {order.get('number') or ''}".strip(), f"{customer_name or customer_email} placed an order.",
                         {"type": "web_order", "order_id": str(order["id"])})
    except Exception:  # noqa: BLE001 - a push never blocks an order
        pass
    sent = sm.queue(bg, "order_received", customer_email,
                    {"name": _first(customer_name), "order": order, "tag": tag, "link": order_link(order["id"])}, ref=ref)
    sm.queue(bg, "staff_new_order", sm.staff_address(sm.load_settings()),
             {"name": customer_name or customer_email, "email": customer_email, "order": order, "tag": tag,
              "link": f"{sm.forge_url()}/forge/orders/web"}, ref=ref, reply_to=customer_email)
    return sent


def order_email_data(o) -> dict[str, Any]:
    """The order fields the order emails use, from an Order with .lines loaded."""
    from app.orders_format import order_to_out

    out = order_to_out(o)
    ful = o.fulfillment if isinstance(o.fulfillment, dict) else {}
    dest = ful.get("destination") or {}
    method = ful.get("method") or "pickup"
    address = ", ".join(str(dest.get(k) or "") for k in ("name", "line1", "line2", "city", "region", "postal") if dest.get(k)) \
        if method != "pickup" else ""
    return {
        "id": str(o.id), "number": order_number(o.id), "subtotal": out.subtotal, "shipping": out.shipping, "total": out.total,
        "delivery": out.fulfillment_label or ("Pickup" if method == "pickup" else "Shipping"),
        "method": method, "address": address, "note": o.customer_note,
        "paid": getattr(o, "payment_status", None) == "paid", "payment_mode": getattr(o, "payment_mode", None),
        "lines": [{"qty": l.quantity, "name": l.product_name, "label": l.label, "total": l.line_total} for l in out.lines],
    }


def queue_order_status(bg: BackgroundTasks, o, status: str, customer_email: str, customer_name: str = "") -> str | None:
    """Queue the email for a web order's new status (o = Order with .lines). Returns the email key, or None."""
    data = order_email_data(o)
    try:
        from app import push
        if getattr(o, "user_id", None):
            push.order_status(o.user_id, o.id, data["number"], status, data["method"])
    except Exception:  # noqa: BLE001
        pass
    if not customer_email:
        return None
    key = status_email_key(status, data["method"])
    if key is None:
        return None
    ful = o.fulfillment if isinstance(o.fulfillment, dict) else {}
    tr = ful.get("tracking") or {}
    ctx = {"name": _first(customer_name), "order": data, "link": order_link(o.id),
           "carrier": tr.get("carrier") or "", "tracking": tr.get("number") or "",
           "tracking_url": tr.get("url") or tracking_url(tr.get("carrier"), tr.get("number"))}
    sm.queue(bg, key, customer_email, ctx, ref=f"order:{o.id}")
    return key


KIND_TEXT = {"contact": "message", "quote": "quote request", "project": "project request"}


def queue_inquiry(bg: BackgroundTasks, inq: dict[str, Any]) -> bool:
    kind = KIND_TEXT.get(inq["kind"], "message")
    ref = inq["reference"]
    try:
        from app import push
        push.staff_alert(f"New website {kind}", f"{inq['name']}: {(inq.get('topic') or inq.get('message') or '')[:120]}",
                         {"type": "inquiry", "ref": ref})
    except Exception:  # noqa: BLE001
        pass
    sent = sm.queue(bg, "inquiry_received", inq["email"], {"name": _first(inq["name"]), "kind": kind, "ref": ref}, ref=f"inquiry:{ref}")
    files = ", ".join(a["name"] for a in inq.get("attachments") or [])
    sm.queue(bg, "staff_new_inquiry", sm.staff_address(sm.load_settings()),
             {"name": inq["name"], "email": inq["email"], "phone": inq.get("phone") or "", "kind": kind, "ref": ref,
              "topic": inq.get("topic") or "", "message": inq.get("message") or "", "files": files,
              "link": f"{sm.forge_url()}/forge/customers/web-inquiries"}, ref=f"inquiry:{ref}", reply_to=inq["email"])
    return sent
