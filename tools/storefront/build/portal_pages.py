# Package 007 — Customer portal pages. Exec'd from build.py.
PT_HEAD = '  <link rel="stylesheet" href="css/studio.css">\n  <link rel="stylesheet" href="css/checkout.css">\n  <link rel="stylesheet" href="css/mfg.css">\n  <link rel="stylesheet" href="css/portal.css">\n'
PT_SCRIPTS = '<script src="js/catalog.js"></script>\n<script src="js/store.js"></script>\n<script src="js/portal.js"></script>'
PT = [("login", "portal-login.html", "Customer portal", "Sign in or create an account", "Mockup accounts live in this browser only. Errors never reveal whether an email has an account. Social sign-in is left out until it’s configured."),
      ("dash", "portal.html", "Customer portal", "Dashboard", "Counts come from what you did in this mockup (orders, projects, saved designs). Use “Load sample data” to preview proofs, quotes and invoices."),
      ("orders", "portal-orders.html", "My orders", "Search, filter and reorder", "Reorder adds the same options to the cart at today’s catalog prices."),
      ("order", "portal-order.html", "Order details", "Items, delivery, payment and tracking", "Tracking shows milestones only, with last update and no invented percentages or ETA."),
      ("designs", "portal-designs.html", "Saved designs", "Your 3D studio designs", "Designs saved with “Save design” in the 3D studio. Open, duplicate, favorite, archive or quote."),
      ("approvals", "portal-approvals.html", "Artwork &amp; design approvals", "Review proofs", "Approval records who, when and the exact version. Try “Simulate the shop sending” to see a stale approval get refused."),
      ("revisions", "portal-revisions.html", "Revision workspace", "Mark up a proof", "Notes are saved with normalized x/y per view and version. Submitting doesn’t release production."),
      ("quotes", "portal-quotes.html", "Quotes &amp; invoices", "Documents and payment", "Your submitted projects appear as quotes awaiting review. Pay now says payment isn’t connected."),
      ("settings", "portal-settings.html", "Account settings", "Profile, security and notifications", "Password changes need the current password. Marketing is off by default. No Dropbox paths are shown.")]
for key, fname, title, sub, note_text in PT:
    if key == "login":
        body = f'<div class="sband"><div class="in"><h1>{title} <small>{sub}</small></h1></div></div><div class="wrap" style="padding:20px 0 50px"><div id="pt-main" aria-live="polite"></div></div>'
    else:
        body = f'<div class="sband"><div class="in"><h1>{title} <small>{sub}</small></h1></div></div><div class="pt"><aside class="pt-side" id="pt-side" aria-label="Portal navigation"></aside><div class="pt-main" id="pt-main" aria-live="polite"><div class="state"><div class="spinner" aria-hidden="true"></div><p>Loading…</p></div></div></div>'
    page(fname, f"{title.replace('&amp;', '&')} | Hoodoo AK", "Hoodoo AK customer portal.", "", body, note_text, head=PT_HEAD, scripts=PT_SCRIPTS)
    p = SITE / fname
    p.write_text(p.read_text().replace("<body>", f'<body data-portal="{key}">', 1).replace("<b>Store mockup.</b>", "<b>Portal mockup.</b>"))
