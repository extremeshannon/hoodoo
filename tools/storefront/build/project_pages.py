# Package 005 — Quotes & Projects pages. Exec'd from build.py.
PJ_HEAD = '  <link rel="stylesheet" href="css/studio.css">\n  <link rel="stylesheet" href="css/checkout.css">\n  <link rel="stylesheet" href="css/project.css">\n'
PJ_SCRIPTS = '<script src="js/catalog.js"></script>\n<script src="js/store.js"></script>\n<script src="js/project.js"></script>'
PJ = [("details", "quote-request.html", "Request a quote", "Tell us about your project", "Required fields are checked here; the live site needs a general quote-intake endpoint (today only the dye-sub, screen-print and embroidery designers can send quote requests)."),
      ("product", "project-builder.html", "Custom project builder", "Product &amp; style", "Products, options and add-ons are your catalog. Sizes move to the team step."),
      ("artwork", "project-artwork.html", "Artwork upload &amp; management", "Files and placement", "Progress, retry and remove work in the browser; only file names and placements are saved — never file contents. Try <code>?state=fail</code> for an interrupted upload."),
      ("team", "project-team.html", "Team order builder", "Roster &amp; sizes", "Duplicate numbers, sizes from the chosen product and quantities are checked. CSV import shows a preview with row errors."),
      ("review", "project-review.html", "Quote review", "Check before you submit", "Estimate uses catalog prices only when a catalog product is chosen. Submit is idempotent: double-clicks create one project."),
      ("done", "project-confirmation.html", "Project submitted", "Thank you", "Reference is from the saved submission. No payment, approval or email is implied.")]
for key, fname, title, sub, note_text in PJ:
    body = f"""<div class="sband"><div class="in"><h1>{title} <small>{sub}</small></h1>{'' if key == 'done' else '<ol class="steps" id="pj-steps" aria-label="Quote steps"></ol>'}</div></div>
<div class="ck"><div class="ck-main" id="pj-main" aria-live="polite"><div class="state"><div class="spinner" aria-hidden="true"></div><p>Loading…</p></div></div>{'' if key == 'done' else '<aside class="box" id="pj-summary" aria-label="Project summary" style="position:sticky;top:96px"></aside>'}</div>"""
    page(fname, f"{title.replace('&amp;', '&')} | Hoodoo AK", "Request a quote for custom apparel and manufacturing from Hoodoo AK.", "Quotes &amp; Projects", body, note_text, head=PJ_HEAD, scripts=PJ_SCRIPTS)
    p = SITE / fname
    p.write_text(p.read_text().replace("<body>", f'<body data-step="{key}">', 1).replace("<b>Store mockup.</b>", "<b>Quotes &amp; projects mockup.</b>"))
