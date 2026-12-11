"""Storefront emails: order receipts and shop alerts, inquiry receipts and alerts, order status updates."""

from __future__ import annotations

from typing import Any

from fastapi import BackgroundTasks

from app.mailer import base_url, button, esc, mail_enabled, notify_address, send_mail

STATUS_TEXT = {
    "submitted": "Order received", "confirmed": "Confirmed & paid", "artwork": "Artwork approved",
    "in_production": "In production", "qc": "Quality check", "ready": "Ready / shipped",
    "completed": "Completed", "cancelled": "Cancelled",
}


def order_number(order_id) -> str:
    return "HAK-" + str(order_id).replace("-", "")[:8].upper()


def _lines_html(lines: list[dict[str, Any]]) -> str:
    rows = "".join(
        f'<tr><td style="padding:6px 0;border-bottom:1px solid #22303c">{esc(l["qty"])} × <b>{esc(l["name"])}</b><br><small style="color:#9fb0c3">{esc(l["label"])}</small></td>'
        f'<td align="right" style="padding:6px 0;border-bottom:1px solid #22303c">${esc(l["total"])}</td></tr>'
        for l in lines
    )
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-size:14px">{rows}</table>'


def _lines_text(lines: list[dict[str, Any]]) -> str:
    return "\n".join(f"  {l['qty']} x {l['name']} ({l['label']}) ${l['total']}" for l in lines)


def queue_order_placed(bg: BackgroundTasks, order: dict[str, Any], customer_email: str, customer_name: str) -> bool:
    """order: number, lines[{qty,name,label,total}], subtotal, shipping, total, delivery, note; optional paid (card payment
    confirmed by Stripe) and payment_mode ('test' adds a TEST tag to the subjects)."""
    if not mail_enabled():
        return False
    link = f"{base_url()}/portal-order.html?id={order['id']}"
    totals = f"Subtotal ${order['subtotal']} · {order['delivery']} ${order['shipping']} · Total ${order['total']}"
    paid = bool(order.get("paid"))
    tag = "[TEST] " if order.get("payment_mode") == "test" else ""
    pay_line = (f"Paid by card: ${order['total']}. We'll confirm the production date." if paid else
                "We'll review it and confirm the total and production date. We'll send payment instructions.")
    text = (f"Thanks{(' ' + customer_name) if customer_name else ''}, your order {order['number']} is in.\n\n{_lines_text(order['lines'])}\n\n{totals}\n\n"
            f"{pay_line}\n\n"
            f"Track it: {link}")
    body = (f"<p>Thanks{(' ' + esc(customer_name)) if customer_name else ''}, your order <b>{esc(order['number'])}</b> is in.</p>"
            + _lines_html(order["lines"]) + f'<p style="margin-top:10px">{esc(totals)}</p>'
            + f"<p>{esc(pay_line)}</p>"
            + button(link, "Track your order"))
    bg.add_task(send_mail, customer_email, f"{tag}Hoodoo AK order {order['number']} received", text, body)
    shop = notify_address()
    if shop:
        staff_link = f"{base_url().replace('://www.', '://forge.')}/forge/orders/web"
        stext = f"{'PAID by card. ' if paid else ''}New web order {order['number']} from {customer_name} <{customer_email}>\n\n{_lines_text(order['lines'])}\n\n{totals}\n{order.get('note') or ''}\n\n{staff_link}"
        sbody = (f"<p>New web order <b>{esc(order['number'])}</b> from {esc(customer_name)} &lt;{esc(customer_email)}&gt;.</p>" + _lines_html(order["lines"])
                 + f"<p>{esc(totals)}</p>" + (f'<p style="white-space:pre-wrap">{esc(order.get("note"))}</p>' if order.get("note") else "")
                 + button(staff_link, "Open Web Orders in Forge"))
        bg.add_task(send_mail, shop, f"{tag}New web order {order['number']}{' (paid)' if paid else ''}", stext, sbody, customer_email)
    return True


def queue_order_status(bg: BackgroundTasks, order_id, status: str, customer_email: str) -> bool:
    if not mail_enabled() or not customer_email or status == "submitted":
        return False
    num, label = order_number(order_id), STATUS_TEXT.get(status, status)
    link = f"{base_url()}/portal-order.html?id={order_id}"
    bg.add_task(send_mail, customer_email, f"Hoodoo AK order {num}: {label}",
                f"Your order {num} is now: {label}.\n\n{link}",
                f"<p>Your order <b>{esc(num)}</b> is now <b>{esc(label)}</b>.</p>" + button(link, "View your order"))
    return True


KIND_TEXT = {"contact": "message", "quote": "quote request", "project": "project request"}


def queue_inquiry(bg: BackgroundTasks, inq: dict[str, Any]) -> bool:
    if not mail_enabled():
        return False
    kind = KIND_TEXT.get(inq["kind"], "message")
    ref = inq["reference"]
    text = (f"Thanks {inq['name']}, we got your {kind} ({ref}). We'll reply by email or phone, usually within a business day.\n\n"
            "Keep this reference if you call us: 907.202.5634.")
    body = (f"<p>Thanks {esc(inq['name'])}, we got your {kind}.</p><p>Reference <b>{esc(ref)}</b>. We’ll reply by email or phone.</p>"
            "<p style=\"color:#9fb0c3\">Keep this reference if you call us: 907.202.5634.</p>")
    bg.add_task(send_mail, inq["email"], f"Hoodoo AK {kind} received ({ref})", text, body)
    shop = notify_address()
    if shop:
        staff_link = f"{base_url().replace('://www.', '://forge.')}/forge/customers/web-inquiries"
        files = ", ".join(a["name"] for a in inq.get("attachments") or []) or "none"
        stext = (f"New {kind} {ref} from {inq['name']} <{inq['email']}> {inq.get('phone') or ''}\nTopic: {inq.get('topic') or ''}\n\n"
                 f"{inq.get('message') or ''}\n\nFiles: {files}\n\n{staff_link}")
        sbody = (f"<p>New {kind} <b>{esc(ref)}</b> from {esc(inq['name'])} &lt;{esc(inq['email'])}&gt; {esc(inq.get('phone') or '')}</p>"
                 f"<p><b>Topic:</b> {esc(inq.get('topic') or '')}</p><p style=\"white-space:pre-wrap\">{esc(inq.get('message') or '')}</p>"
                 f"<p><b>Files:</b> {esc(files)}</p>" + button(staff_link, "Open Web Inquiries in Forge"))
        bg.add_task(send_mail, shop, f"New {kind} {ref}: {inq['name']}", stext, sbody, inq["email"])
    return True
