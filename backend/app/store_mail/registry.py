"""Every automatic Hoodoo AK store email: what sends it, when, and sample data for previews.

Each email has two templates in app/templates/email/store/: <key>.html (body, inside _base.html) and <key>.txt
(plain-text version). The subject is a Jinja string here. To restyle, edit _base.html (shared header, footer,
colours) or one email's own .html. Nothing else needs to change.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

GROUPS = [("account", "Accounts & sign-in"), ("order", "Orders"), ("cart", "Cart reminders"),
          ("inquiry", "Messages & quotes"), ("staff", "Shop alerts (to Hoodoo AK)")]


@dataclass(frozen=True)
class Email:
    key: str
    group: str
    label: str
    subject: str
    trigger: str
    timing: str
    default_on: bool = True
    to_staff: bool = False
    can_turn_off: bool = True  # security emails (reset, password changed) always send
    sample: dict[str, Any] = field(default_factory=dict)


_LINES = [
    {"qty": 1, "name": "Dog Sled Power Bag", "label": "Black · Large", "unit": "250.00", "total": "250.00", "img": ""},
    {"qty": 2, "name": "Hoodoo AK Tee", "label": "Glacier Blue · M", "unit": "32.00", "total": "64.00", "img": ""},
]
_ORDER = {"number": "HAK-1A2B3C4D", "id": "00000000-0000-0000-0000-000000000000", "lines": _LINES, "subtotal": "314.00",
          "shipping": "18.50", "total": "332.50", "delivery": "USPS Priority", "method": "shipping", "paid": True,
          "payment_mode": "test", "note": "", "address": "Pat Musher, 123 Trail Rd, Wasilla, AK 99654"}

EMAILS: list[Email] = [
    # ------------------------------------------------------------------ accounts
    Email("account_welcome", "account", "Welcome + confirm email", "Welcome to Hoodoo AK: confirm your email",
          "A customer creates an account on hoodooak.com (or in the Hoodoo AK app).",
          "Right away. The confirm link works for 72 hours.", True, False, False,
          {"name": "Pat", "link": "https://www.hoodooak.com/portal-verify.html?token=SAMPLE", "hours": 72}),
    Email("email_confirm", "account", "Confirm email (resend)", "Confirm your Hoodoo AK email",
          "The customer asks for a new confirm link from their account page.",
          "Right away. Link works for 72 hours.", True, False, False,
          {"name": "Pat", "link": "https://www.hoodooak.com/portal-verify.html?token=SAMPLE", "hours": 72}),
    Email("account_setup", "account", "Account set up by staff (set your password)", "Your Hoodoo AK account is ready",
          "Staff turn on “Customer can sign in” for a customer in Forge.",
          "Right away. The set-password link works for 72 hours.", True, False, False,
          {"name": "Pat", "email": "pat@example.com", "link": "https://www.hoodooak.com/reset-password?token=SAMPLE", "hours": 72}),
    Email("password_reset", "account", "Password reset link", "Reset your Hoodoo AK password",
          "Someone uses “Forgot password” with this account's email.",
          "Right away. The link works once, for 24 hours.", True, False, False,
          {"name": "Pat", "link": "https://www.hoodooak.com/reset-password?token=SAMPLE", "hours": 24}),
    Email("password_changed", "account", "Your password was changed", "Your Hoodoo AK password was changed",
          "The password changes: reset link used, changed in the account page, or set by an admin.",
          "Right away.", True, False, False,
          {"name": "Pat", "when": "Dec 17, 2026 4:05 AM AKST", "how": "with a reset link", "link": "https://www.hoodooak.com/forgot-password"}),
    # ------------------------------------------------------------------ orders
    Email("order_received", "order", "Order confirmation (thank you)", "{{ tag }}Thanks for your order {{ order.number }}",
          "An order is placed. With card payment on, it waits until Stripe confirms the payment.",
          "Right away.", True, sample={"name": "Pat", "order": _ORDER, "link": "https://www.hoodooak.com/portal-order.html?id=SAMPLE"}),
    Email("order_confirmed", "order", "Status: confirmed", "Order {{ order.number }} is confirmed",
          "Staff set a web order to “Confirmed & paid”.", "When the status is saved.", True,
          sample={"name": "Pat", "order": _ORDER, "link": "https://www.hoodooak.com/portal-order.html?id=SAMPLE"}),
    Email("order_artwork", "order", "Status: artwork approved", "Artwork approved for order {{ order.number }}",
          "Staff set a web order to “Artwork approved”.", "When the status is saved.", True,
          sample={"name": "Pat", "order": _ORDER, "link": "https://www.hoodooak.com/portal-order.html?id=SAMPLE"}),
    Email("order_in_production", "order", "Status: in production", "Order {{ order.number }} is being made",
          "Staff set a web order to “In production”.", "When the status is saved.", True,
          sample={"name": "Pat", "order": _ORDER, "link": "https://www.hoodooak.com/portal-order.html?id=SAMPLE"}),
    Email("order_qc", "order", "Status: quality check", "Order {{ order.number }} is in final checks",
          "Staff set a web order to “Quality check”.", "When the status is saved. Off by default (short step).", False,
          sample={"name": "Pat", "order": _ORDER, "link": "https://www.hoodooak.com/portal-order.html?id=SAMPLE"}),
    Email("order_shipped", "order", "Status: shipped (with tracking)", "Order {{ order.number }} has shipped",
          "Staff set a shipping order to “Ready / shipped” (add the tracking number first).", "When the status is saved.", True,
          sample={"name": "Pat", "order": _ORDER, "carrier": "USPS", "tracking": "9400 1000 0000 0000 0000 00",
                  "tracking_url": "https://tools.usps.com/go/TrackConfirmAction?tLabels=9400100000000000000000",
                  "link": "https://www.hoodooak.com/portal-order.html?id=SAMPLE"}),
    Email("order_ready_pickup", "order", "Status: ready for pickup", "Order {{ order.number }} is ready for pickup",
          "Staff set a pickup order to “Ready / shipped”.", "When the status is saved.", True,
          sample={"name": "Pat", "order": dict(_ORDER, method="pickup", delivery="Pickup in Wasilla"),
                  "link": "https://www.hoodooak.com/portal-order.html?id=SAMPLE"}),
    Email("order_completed", "order", "Status: completed", "Order {{ order.number }} is complete. Thank you!",
          "Staff set a web order to “Completed”.", "When the status is saved.", True,
          sample={"name": "Pat", "order": _ORDER, "link": "https://www.hoodooak.com/portal-order.html?id=SAMPLE"}),
    Email("order_cancelled", "order", "Status: cancelled / refund", "Order {{ order.number }} was cancelled",
          "Staff set a web order to “Cancelled”. If it was paid by card, it says a refund is on the way.",
          "When the status is saved.", True,
          sample={"name": "Pat", "order": _ORDER, "link": "https://www.hoodooak.com/portal-order.html?id=SAMPLE"}),
    # ------------------------------------------------------------------ cart
    Email("cart_reminder_1", "cart", "Cart reminder (first)", "You left something in your Hoodoo AK cart",
          "A signed-in customer's cart sits untouched with items in it and they haven't ordered.",
          "{first} hours after the cart was last changed.", True,
          sample={"name": "Pat", "lines": _LINES, "subtotal": "314.00", "count": 3, "link": "https://www.hoodooak.com/checkout-cart.html?restore=1",
                  "optout": "https://www.hoodooak.com/api/store/emails/optout?t=SAMPLE"}),
    Email("cart_reminder_2", "cart", "Cart reminder (second nudge)", "Still thinking it over? Your cart is saved",
          "Same cart is still there and nothing was ordered after the first reminder.",
          "{second} hours after the cart was last changed.", True,
          sample={"name": "Pat", "lines": _LINES, "subtotal": "314.00", "count": 3, "link": "https://www.hoodooak.com/checkout-cart.html?restore=1",
                  "optout": "https://www.hoodooak.com/api/store/emails/optout?t=SAMPLE"}),
    # ------------------------------------------------------------------ inquiries
    Email("inquiry_received", "inquiry", "Message / quote received", "We got your {{ kind }} ({{ ref }})",
          "Someone sends the contact form, a quote request or a project request.", "Right away.", True,
          sample={"name": "Pat", "kind": "quote request", "ref": "Q-20261217-01"}),
    # ------------------------------------------------------------------ staff alerts
    Email("staff_new_order", "staff", "New web order alert", "{{ tag }}New web order {{ order.number }}{{ ' (paid)' if order.paid }}",
          "Same moment as the customer's order confirmation.", "Right away, to the shop alert address.", True, True,
          sample={"name": "Pat Musher", "email": "pat@example.com", "order": _ORDER, "link": "https://forge.hoodooak.com/forge/orders/web"}),
    Email("staff_new_inquiry", "staff", "New message / quote alert", "New {{ kind }} {{ ref }}: {{ name }}",
          "Same moment as the customer's receipt.", "Right away, to the shop alert address.", True, True,
          sample={"name": "Pat Musher", "email": "pat@example.com", "phone": "907-555-0100", "kind": "quote request", "ref": "Q-20261217-01",
                  "topic": "Team jerseys", "message": "We need 14 jerseys for the Iron Dog crew.", "files": "logo.ai",
                  "link": "https://forge.hoodooak.com/forge/customers/web-inquiries"}),
]

BY_KEY = {e.key: e for e in EMAILS}

STATUS_EMAIL = {  # web order status -> email key (ready splits by pickup / shipping)
    "confirmed": "order_confirmed", "artwork": "order_artwork", "in_production": "order_in_production",
    "qc": "order_qc", "completed": "order_completed", "cancelled": "order_cancelled",
}


def status_email_key(status: str, method: str) -> str | None:
    if status == "ready":
        return "order_ready_pickup" if (method or "pickup") == "pickup" else "order_shipped"
    return STATUS_EMAIL.get(status)
