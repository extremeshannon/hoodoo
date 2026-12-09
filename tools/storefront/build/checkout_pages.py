# Package 006 — checkout pages. Exec'd from build.py.
CK_HEAD = '  <link rel="stylesheet" href="css/studio.css">\n  <link rel="stylesheet" href="css/checkout.css">\n'
CK_SCRIPTS = '<script src="js/catalog.js"></script>\n<script src="js/store.js"></script>\n<script src="js/checkout-data.js"></script>\n<script src="js/checkout.js"></script>'
CK = [("cart", "checkout-cart.html", "Shopping cart", "Review your items"),
      ("info", "checkout-info.html", "Secure checkout", "Contact &amp; address"),
      ("shipping", "checkout-shipping.html", "Secure checkout", "Delivery method"),
      ("payment", "checkout-payment.html", "Secure checkout", "Payment &amp; review"),
      ("done", "checkout-confirmation.html", "Order confirmation", "Thank you")]
CK_NOTES = {
    "cart": "Cart lines are priced from the catalog and saved in this browser. Try <code>?state=loading</code> or <code>?state=error</code>. Promo codes always fail: no promotions exist yet.",
    "info": "Guest checkout is shown, but the live POST /api/orders still requires sign-in — guest orders need a backend change.",
    "shipping": "Pickup and zone rates come from data/shipping.json with the server’s zone rules. Try <code>?state=error</code> for a rate failure.",
    "payment": "paymentGateway is null in data/shipping.json, so no card fields are shown. Place order uses one idempotency key per attempt. Try <code>?state=fail</code>.",
    "done": "Shows only the order this browser just placed. No email claim, since order emails aren’t connected.",
}
for key, fname, title, sub in CK:
    body = f"""<div class="sband"><div class="in"><h1>{title} <small>{sub}</small></h1><ol class="steps" id="ck-steps" aria-label="Checkout steps"></ol></div></div>
<div class="ck"><div class="ck-main" id="ck-main" aria-live="polite"><div class="state"><div class="spinner" aria-hidden="true"></div><p>Loading…</p></div></div><aside class="box" id="ck-summary" aria-label="Order summary"></aside></div>"""
    page(fname, f"{title} | Hoodoo AK", "Hoodoo AK checkout.", "Shop", body, CK_NOTES[key], head=CK_HEAD, scripts=CK_SCRIPTS)
    p = SITE / fname
    p.write_text(p.read_text().replace("<body>", f'<body data-step="{key}">', 1).replace("<b>Store mockup.</b>", "<b>Checkout mockup.</b>"))
