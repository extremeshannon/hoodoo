# Package 004 — Manufacturing Services pages. Exec'd from build.py (shares its helpers).

_MD = json.load(open(Path(__file__).with_name("src_mfg.json")))
SP_LOC, EMB_LOC, EMB_NOTE, EMB_NOTES = _MD["sp_loc"], _MD["emb_loc"], _MD["emb_note"], _MD["notes"]
PR_DISCLAIMER, PR_UPDATED = _MD["disc"], _MD["upd"]
MFG_HEAD = '  <link rel="stylesheet" href="css/studio.css">\n  <link rel="stylesheet" href="css/mfg.css">\n'
MFG_SCRIPTS = '<script src="js/mfg-data.js"></script>\n<script src="js/mfg.js"></script>\n<script src="js/store.js"></script>'
SVC = [("manufacturing.html", "Overview", "grid4"), ("mfg-dye-sublimation.html", "Dye Sublimation", "drop"), ("mfg-screen-printing.html", "Screen Printing", "screen"),
       ("mfg-embroidery.html", "Embroidery", "spool"), ("mfg-cut-and-sew.html", "Cut & Sew", "scissors"), ("mfg-technical-textiles.html", "Technical Textiles", "layers"),
       ("mfg-team-corporate.html", "Team & Corporate", "users"), ("mfg-process.html", "Our Process", "gear"), ("mfg-pricing.html", "Pricing", "file")]
MFG_PAGES = {s[0] for s in SVC}
STUDIO_PAGES |= set()  # keep studio label set unchanged


def svcnav(cur):
    items = "".join(f'<li><a href="{h}"{" aria-current=\"page\"" if h == cur else ""}><svg class="i"><use href="#{ic if ic != "grid4" else "gridicon"}"/></svg>{n}</a></li>' for h, n, ic in SVC)
    return f'<nav class="svcnav" aria-label="Manufacturing services"><div class="in"><span class="ttl">Manufacturing Services</span><ul>{items}</ul></div></nav>'


def mhero(cur, img, kicker, title, tags, lede, real=False, cta=None, crumb=None):
    cta = cta or [("#quote", "Request a quote", "file", "solid"), ("design-studio.html", "Open Design Studio", "design", "ghost")]
    btns = "".join(f'<a class="btn btn-{k}" href="{h}"><svg class="i"><use href="#{i}"/></svg> {t} <svg class="i"><use href="#chevr"/></svg></a>' for h, t, i, k in cta)
    name = next(n for h, n, _ in SVC if h == cur)
    cr = crumbs(("Home", "index.html"), ("Manufacturing Services", "manufacturing.html"), *([] if cur == "manufacturing.html" else [(name, cur)]))
    tag = '<span class="real tagpos">Our shop</span>' if real else '<span class="concept-tag tagpos">Concept image</span>'
    return f"""{svcnav(cur)}<section class="mhero"><div class="art" style="background-image:url(img/mfg/{img})" aria-hidden="true"></div>{tag}
<div class="wrap">{cr}<p class="kicker">{kicker}</p><h1>{title}</h1><p class="tags">{tags}</p><p class="lede">{lede}</p><div class="hero-cta">{btns}</div></div></section>"""


def strip(items):
    return '<section class="feat-strip" aria-label="Highlights"><div class="wrap"><ul>' + "".join(f'<li><svg class="i"><use href="#{i}"/></svg>{t}</li>' for i, t in items) + "</ul></div></section>"


def ticks(items):
    return '<ul class="ticks">' + "".join(f"<li>{t}</li>" for t in items) + "</ul>"


def card(title, icon, body, extra=""):
    return f'<section class="card"{extra}><h3><svg class="i"><use href="#{icon}"/></svg>{title}</h3>{body}</section>'


def gallery(items, n=4, tag="concept"):
    t = '<span class="concept-tag">Concept image</span>' if tag == "concept" else '<span class="real">Our shop</span>'
    return f'<div class="gal" style="--n:{n}">' + "".join(f'<figure><img src="img/mfg/{s}" alt="{a}" loading="lazy">{t}<figcaption>{c}</figcaption></figure>' for s, c, a in items) + "</div>"


def steps(items, numbered=True):
    return f'<ol class="chev-steps{" num" if numbered else ""}" style="--n:{len(items)}">' + "".join(f'<li><svg class="i"><use href="#{i}"/></svg><b>{t}</b><span>{d}</span></li>' for i, t, d in items) + "</ol>"


def quote_panel(service, title="Request a quote"):
    return f"""<section class="block qpanel" id="quote" aria-labelledby="q-h"><div class="wrap"><div class="card" style="padding:22px">
<h3 id="q-h" style="font-size:26px"><svg class="i"><use href="#file"/></svg>{title}</h3>
<p>Tell us about the job. We reply with pricing, materials and a production timeline before anything is made.</p>
<div id="quote-form-host" data-quote="{service}"><div class="state"><div class="spinner" aria-hidden="true"></div><p>Loading form…</p></div></div>
<noscript><p>Email <a href="mailto:shannon@hoodooak.com">shannon@hoodooak.com</a> or call 907.202.5634.</p></noscript></div></div></section>"""


def verify(text):
    return f'<div class="note-band"><svg class="i"><use href="#alert"/></svg><span>{text}</span></div>'


def mpage(fname, title, desc, body, note_text, service):
    page(fname, title + " | Hoodoo AK", desc, "Manufacturing", body, note_text, head=MFG_HEAD, scripts=MFG_SCRIPTS)
    # tag body with the service so quote + pricing remember it
    p = SITE / fname
    p.write_text(p.read_text().replace("<body>", f'<body data-service="{service}">' if service else "<body>", 1))


EQ = M_EQ = json.load(open(Path(__file__).with_name("src_eq.json")))
eq_list = '<ul class="eqlist">' + "".join(
    f'<li><svg class="i"><use href="#{"drop" if e["category"] == "sublimation_printer" else "needle"}"/></svg><span>{e["name"]}<small>{ {"sewing": "Sewing", "serger": "Serger / overlock", "coverstitch": "Cover stitch", "sublimation_printer": "Dye-sublimation printer"}.get(e["category"], "")}</small></span></li>'
    for e in EQ) + "</ul>"
shop_photos = lambda items: '<div class="shopphotos">' + "".join(f'<figure><img src="img/mfg/{s}" alt="{a}" loading="lazy"><span class="real">Our shop</span><figcaption>{c}</figcaption></figure>' for s, c, a in items) + "</div>"
PHOTO = {"f6200": ("f6200.jpg", "Epson SureColor F6200", "Epson SureColor F6200 dye-sublimation printer in the Hoodoo AK shop"),
         "bartack": ("bartack.jpg", "Juki LK1901 bartack", "Juki bartack machine on a sewing table"),
         "walking": ("walking.jpg", "Consew 255RB walking foot", "Consew walking foot sewing machine"),
         "serger": ("serger.jpg", "New Tech serger", "Four-thread serger"),
         "cover": ("cover.jpg", "New Tech cover stitch", "Cover stitch machine with thread cones"),
         "dn": ("dn-foot.jpg", "PFAFF 442 double needle", "Close-up of a double-needle presser foot"),
         "straight": ("straight.jpg", "New Tech lock stitch", "Single-needle lock stitch machine")}

# ---------- 004-01 Overview ----------
svc_cards = [("mfg-dye-sublimation.html", "Dye Sublimation", "drop", "img/mfg/f6200.jpg", True, "Full-color prints dyed into polyester. Single pieces to team runs."),
             ("mfg-screen-printing.html", "Screen Printing", "screen", "img/mfg/cap-1.jpg", False, "Spot-color prints for team, event and shop apparel."),
             ("mfg-embroidery.html", "Embroidery", "spool", "img/mfg/cap-2.jpg", False, "Stitched logos and names on hats, jackets and uniforms."),
             ("mfg-cut-and-sew.html", "Cut & Sew", "scissors", "img/mfg/walking.jpg", True, "Pattern to finished product on our own industrial machines."),
             ("mfg-technical-textiles.html", "Technical Textiles", "layers", "img/mfg/bartack.jpg", True, "Reinforced gear, covers and soft goods for hard use."),
             ("mfg-team-corporate.html", "Team & Corporate", "users", "img/mfg/cap-5.jpg", False, "Uniforms and branded apparel with rosters and names.")]
svc_html = '<div class="svc6">' + "".join(
    f'<a class="svcc" href="{h}"><div class="ph" style="background-image:url({img})"></div>{"<span class=real>Our shop</span>" if real else "<span class=concept-tag>Concept image</span>"}<div class="bd"><h3><svg class="i"><use href="#{ic}"/></svg>{t}</h3><p>{d}</p><span class="go"><svg class="i"><use href="#arrow"/></svg></span></div></a>'
    for h, t, ic, img, real, d in svc_cards) + "</div>"
inds = [("chute", "Skydiving", "mfg-cut-and-sew.html"), ("gauntlet", "Snowmachine riders", "paw-covers.html"), ("users", "Teams &amp; events", "mfg-team-corporate.html"),
        ("box", "Businesses", "mfg-team-corporate.html"), ("peaks", "Outdoor &amp; Alaska gear", "mfg-technical-textiles.html")]
overview = mhero("manufacturing.html", "hero-overview.jpg", "Alaska-built", 'Manufacturing <span class="h-blue" style="font:inherit">capabilities</span>',
                 "Design • Print • Cut • Sew • Finish",
                 "Custom apparel and technical soft goods made in our Wasilla shop, from a single piece to a full team run.",
                 cta=[("design-studio.html", "Design your gear", "design", "solid"), ("#quote", "Request a quote", "file", "ghost")]) + f"""
<section class="block" aria-labelledby="cap-h"><div class="wrap"><div class="sec-head"><h2 id="cap-h">Our capabilities</h2><span class="bar"></span><small>Small batch to full production</small></div>{svc_html}</div></section>
<section class="block" style="padding-top:0"><div class="wrap grid2">
  {card("How a job runs", "gear", steps([("design", "Design", "Concept &amp; artwork"), ("layers", "Build", "Materials &amp; setup"), ("gear", "Produce", "Print · cut · sew"), ("badge", "Finish", "Inspect &amp; pack"), ("truck", "Deliver", "Pickup or ship")], numbered=False) + '<p style="margin-top:12px"><a style="color:var(--cyan2);text-decoration:underline" href="mfg-process.html">See every step and approval</a></p>')}
  {card("Who we make for", "users", '<div class="ind">' + "".join(f'<a href="{h}"><svg class="i"><use href="#{i}"/></svg>{t}</a>' for i, t, h in inds) + "</div>")}
</div></section>
<section class="block" style="padding-top:0" aria-labelledby="eq-h"><div class="wrap"><div class="sec-head"><h2 id="eq-h">In our shop</h2><span class="bar"></span><small>Real equipment</small></div>
  {shop_photos([PHOTO[k] for k in ("f6200", "walking", "bartack", "cover")])}
  <details style="margin-top:14px"><summary style="cursor:pointer;color:var(--cyan2);font-weight:600">All <span data-eqtotal>{len(EQ)}</span> machines on the floor</summary><div style="margin-top:10px">{eq_list}</div></details>
  {verify("The equipment register lists the F6200 printer and 16 sewing machines. No embroidery machine or screen-print press is listed yet — confirm those services are in-house (or outsourced) before this goes live.")}
</div></section>
{quote_panel("dye-sub", "Ready to start? Request a quote")}"""
mpage("manufacturing.html", "Manufacturing Services", "Dye sublimation, screen printing, embroidery, cut and sew and technical textiles, made in Wasilla, Alaska.", overview,
      "Photos tagged “Our shop” and the machine list are real. Prices on the Pricing page are your published guide rates. Unverified claims from the concept art (fast turnaround, certifications) are left out.", "")

# ---------- 004-02 Dye sublimation ----------
ds = mhero("mfg-dye-sublimation.html", "hero-dyesub.jpg", "Custom apparel manufacturing", "Dye sublimation", "Full-color | Durable | Alaska-built",
           "Full-color graphics dyed into polyester, so they won’t crack or peel. Printed in-house on our Epson SureColor F6200.",
           cta=[("#quote", "Request a quote", "file", "solid"), ("/dyesub.html", "Open the dye-sub designer", "design", "ghost")]) + f"""
<section class="block"><div class="wrap grid3">
  {card("Our capabilities", "drop", ticks(["Full-color, edge-to-edge graphics", "No order minimum — one piece is fine", "Price per piece drops as the run grows", "Jerseys, suit panels and accessories", "Color proof before production"]) + '<p class="hint">Sublimation needs polyester or high-poly fabric.</p>')}
  {card("Examples", "image", gallery([("ds-0.jpg", "Jerseys", "Concept sublimated jersey"), ("ds-1.jpg", "Hoodies", "Concept sublimated hoodie"), ("ds-2.jpg", "Long sleeves", "Concept long-sleeve shirt"), ("ds-3.jpg", "Accessories", "Concept neck gaiter")], 2))}
  {card("Supported products", "shirt", '<div id="ds-filter"></div>' + ticks(['<a href="custom-jerseys.html" style="text-decoration:underline">Pro Sublimated Jersey</a>', '<a href="skydiving.html" style="text-decoration:underline">Skydiving suits — dye-sub art panels</a>', '<a href="product.html?id=tee-performance" style="text-decoration:underline">Performance Tri-Blend tee</a> (panels)', '<a href="product.html?id=tee-heavy" style="text-decoration:underline">Heavyweight Box Tee</a> (poly-blend front panel)']) + '<p class="hint">From the shop catalog: products with a sublimation option.</p>')}
</div></section>
<section class="block" style="padding-top:0"><div class="wrap"><div class="grid2">
  {card("Our printer", "drop", shop_photos([PHOTO["f6200"]]).replace('class="shopphotos"', 'class="shopphotos" style="grid-template-columns:1fr 1fr"') + "<p>Epson SureColor F6200 dye-sublimation printer.</p>")}
  {card("Guide pricing", "file", '<div data-ptable="dye-sub"></div><a class="btn btn-ghost btn-sm" href="mfg-pricing.html?method=dye-sub#estimate">Full pricing &amp; estimate</a>')}
</div></div></section>
<section class="block" style="padding-top:0"><div class="wrap"><h2 class="sl">The process</h2>
{steps([("monitor", "Design", "Create in the Design Studio or send artwork."), ("drop", "Print", "Printed on transfer paper with color proofing."), ("layers", "Transfer", "Heat and pressure dye the ink into the fabric."), ("scissors", "Finish", "Cut, sew if needed, inspect and pack.")])}</div></section>
{quote_panel("dye-sub")}"""
mpage("mfg-dye-sublimation.html", "Dye Sublimation", "Full-color dye sublimation printed in Wasilla, Alaska on an Epson SureColor F6200.", ds,
      "Printer photo and model are real. Prices are your guide rates. The concept’s “precision color matching” and “fade-resistant” claims were dropped until verified.", "dye-sub")

# ---------- 004-03 Screen printing ----------
sp = mhero("mfg-screen-printing.html", "hero-screen.jpg", "Custom apparel manufacturing", "Screen printing", "Durable • Vibrant • Professional",
           "Spot-color screen printing for teams, businesses, events and shop apparel.",
           cta=[("#quote", "Request a quote", "file", "solid"), ("/screenprint.html", "Open the screen-print designer", "design", "ghost")]) + f"""
<section class="block"><div class="wrap grid3">
  {card("Screen printing capabilities", "screen", ticks(["Priced in 1, 2, 3 and 4+ color bands", "Front, back, chest, sleeve and nape locations", "No order minimum; screen setup waived at 72+ pieces", "Tees, long sleeves, tanks, hoodies, crews, jerseys and polos"]) + '<p class="hint">We confirm ink type and color limits for your artwork before we burn screens.</p>')}
  {card("Ideal for", "users", '<div class="ind">' + "".join(f'<div><svg class="i"><use href="#{i}"/></svg>{t}</div>' for i, t in [("users", "Team uniforms"), ("box", "Business &amp; corporate"), ("award", "Events &amp; promotions"), ("peaks", "Alaska lifestyle")]) + "</div>")}
  {card("Print locations", "ruler", '<table class="spec"><tbody>' + "".join(f'<tr><th scope="row">{l["label"]}</th><td>up to {l["maxW"]} × {l["maxH"]} in</td></tr>' for l in SP_LOC) + "</tbody></table>")}
</div></section>
<section class="block" style="padding-top:0"><div class="wrap"><div class="grid2">
  {card("Samples", "image", gallery([("ss-0.jpg", "Logo print", "Concept logo print"), ("ss-1.jpg", "Scenic print", "Concept mountain print"), ("ss-2.jpg", "Flag print", "Concept distressed flag print"), ("ss-3.jpg", "Numbers", "Concept number print")], 2))}
  {card("Guide pricing", "file", '<div data-ptable="screen"></div><a class="btn btn-ghost btn-sm" href="mfg-pricing.html?method=screen#estimate">Full pricing &amp; estimate</a>')}
</div>
{verify("No screen-print press is in the shop equipment register. The concept showed an automatic press; it’s left out until we confirm how screen printing is produced.")}
</div></section>
<section class="block" style="padding-top:0"><div class="wrap"><h2 class="sl">The screen printing process</h2>
{steps([("monitor", "Design", "Your artwork or our design help."), ("screen", "Create screens", "One screen per color."), ("drop", "Print", "Ink pressed through each screen."), ("layers", "Cure", "Heat-cured for durability."), ("box", "Finish &amp; ship", "Check, pack and deliver.")])}</div></section>
{quote_panel("screen")}"""
mpage("mfg-screen-printing.html", "Screen Printing", "Screen printing for teams, businesses and events in Wasilla, Alaska.", sp,
      "Locations, color bands and prices come from your screen-print data. “Thousands of prints per run”, plastisol / water-based inks and turnaround claims were dropped until verified.", "screen")

# ---------- 004-04 Embroidery ----------
emb = mhero("mfg-embroidery.html", "hero-emb.jpg", "Manufacturing services", "Embroidery", "Team • Corporate • Outdoor",
            "Stitched logos, names and call signs on hats, beanies, jackets and uniforms.",
            cta=[("#quote", "Request a quote", "file", "solid"), ("/embroidery.html", "Open the embroidery designer", "design", "ghost")]) + strip(
    [("spool", "Thread colors included"), ("file", "Bring a DST — no digitizing fee"), ("users", "Team &amp; event orders"), ("award", "Names &amp; call signs")]) + f"""
<section class="block"><div class="wrap grid3">
  {card("Our embroidery capabilities", "spool", ticks(["Logos, team names and numbers", "Hats, beanies and headwear", "Jackets, hoodies and outerwear", "Names and call signs, priced per name", "One piece or a full program — no minimum"]) + '<p class="hint">' + EMB_NOTE + "</p>")}
  {card("Ideal for", "users", '<div class="ind">' + "".join(f'<div><svg class="i"><use href="#{i}"/></svg>{t}</div>' for i, t in [("users", "Sports teams"), ("peaks", "Outdoor brands"), ("box", "Businesses"), ("award", "Events"), ("gear", "Workwear"), ("user", "Personalized")]) + "</div>")}
  {card("Headwear placements", "ruler", '<table class="spec"><tbody>' + "".join(f'<tr><th scope="row">{l["label"]}</th><td>up to {l["maxW"]} × {l["maxH"]} in</td></tr>' for l in EMB_LOC) + "</tbody></table>")}
</div></section>
<section class="block" style="padding-top:0"><div class="wrap">{card("Stitch samples", "image", gallery([("em-0.jpg", "Logo", "Concept embroidered bear logo"), ("em-1.jpg", "Mountains", "Concept stitched mountains"), ("em-2.jpg", "Flag patch", "Concept flag patch"), ("em-3.jpg", "Alaska", "Concept Alaska outline"), ("em-4.jpg", "Lettering", "Concept AK lettering"), ("em-5.jpg", "Scene", "Concept mountain scene")], 6))}
<div class="grid2" style="margin-top:16px">{card("Guide pricing", "file", '<div data-ptable="embroidery"></div><a class="btn btn-ghost btn-sm" href="mfg-pricing.html?method=embroidery#estimate">Full pricing &amp; estimate</a>')}
{card("How we price it", "sliders", ticks([s for s in EMB_NOTES]))}</div>
{verify("No embroidery machine is in the shop equipment register. The concept showed a multi-head machine; it’s left out until the equipment is confirmed.")}</div></section>
{quote_panel("embroidery")}"""
mpage("mfg-embroidery.html", "Embroidery", "Custom embroidery for hats, jackets and uniforms in Wasilla, Alaska.", emb,
      "Pricing rules and placements come from your embroidery data. 3D puff, “premium threads” and turnaround claims were dropped until verified.", "embroidery")

# ---------- 004-05 Cut and sew ----------
cs = mhero("mfg-cut-and-sew.html", "doubleneedle.jpg", "Alaska-built manufacturing", 'Cut and sew', "From pattern to finished product",
           "Our own industrial machines turn your pattern, sample or idea into a production-ready product.", real=True) + strip(
    [("scissors", "Custom patterns"), ("layers", "Samples &amp; prototypes"), ("gear", "Production runs"), ("ruler", "Custom sizing"), ("badge", "Final inspection")]) + f"""
<section class="block"><div class="wrap grid2">
  {card("Our cut and sew capabilities", "scissors", ticks(["Skydiving jumpsuits, freefly and camera jackets, pants", "Ultimate Paw Covers and other insulated gear", "Walking-foot and harness machines for heavy materials", "Bartacks for straps and stress points", "Sergers and cover stitch for knits and hems", "Built to your measurements, reviewed before cutting"]))}
  {card("Built for performance", "shield", '<p>Example: Ultimate Paw Covers use a 500D Cordura outer, high-loft batting and a ripstop liner, finished with folded 1-inch nylon binding on a ¼-inch double needle.</p><a class="btn btn-ghost btn-sm" href="paw-covers.html">See Paw Covers</a> <a class="btn btn-ghost btn-sm" href="skydiving.html">See suits</a>')}
</div></section>
<section class="block" style="padding-top:0"><div class="wrap"><div class="sec-head"><h2>On the floor</h2><span class="bar"></span><small>Real machines</small></div>
{shop_photos([PHOTO[k] for k in ("walking", "dn", "serger", "bartack")])}</div></section>
<section class="block" style="padding-top:0"><div class="wrap"><h2 class="sl">The process</h2>
{steps([("monitor", "Design &amp; spec", "Sketch, sample or CLO3D pattern."), ("scissors", "Pattern &amp; cut", "Pattern made or checked, then cut."), ("needle", "Sew &amp; assemble", "Built on industrial machines."), ("badge", "Inspect &amp; finish", "Checked against the spec."), ("box", "Deliver", "Pickup in Wasilla or shipped.")])}
<div class="grid2" style="margin-top:16px">{card("Suit &amp; gear pricing", "file", '<div data-ptable="suits"></div>')}{card("Custom projects", "file", '<p>Bags, covers, prototypes and one-off builds are quoted per project.</p><a class="btn btn-solid btn-sm" href="#quote">Request a quote</a>')}</div></div></section>
{quote_panel("cut-sew")}"""
mpage("mfg-cut-and-sew.html", "Cut and Sew", "Industrial cut and sew in Wasilla, Alaska: skydiving suits, insulated gear, prototypes and production.", cs,
      "Hero and machine photos are from your shop. Capabilities are tied to machines in the register and products you already make. “Automatic grading” isn’t claimed.", "cut-sew")

# ---------- 004-06 Technical textiles ----------
tt = mhero("mfg-technical-textiles.html", "hero-tech.jpg", "Performance textiles • Precision construction", "Technical textile manufacturing", "Alaska tough",
           "Covers, gear and soft goods for snow, wind, abrasion and hard use, built on heavy-duty machines in Wasilla.") + f"""
<section class="block"><div class="wrap"><div class="sec-head"><h2>Our capabilities</h2><span class="bar"></span></div>
<div class="gal" style="--n:4">{"".join(f'<figure><img src="img/mfg/{s}" alt="" loading="lazy"><span class="concept-tag">Concept image</span><figcaption>{c}</figcaption></figure>' for s, c in [("tt-0.jpg", "Weather &amp; water resistant materials"), ("tt-1.jpg", "Reinforced construction"), ("tt-2.jpg", "Specialty hardware"), ("tt-3.jpg", "Insulated systems")])}</div>
{verify("The concept also showed CNC cutting and high-vis reflective work. Neither is offered, so they’re left out. Laser cutting runs on the shop’s 80 W CO₂ laser.")}</div></section>
<section class="block" style="padding-top:0"><div class="wrap grid3">
  {card("Materials we work with", "layers", '<div class="figwrap" style="margin-bottom:10px"><img src="img/mfg/tech-materials.jpg" alt="Concept stack of technical fabrics"><span class="concept-tag">Concept image</span></div>' + ticks(["500D Cordura (Paw Covers)", "Ripstop nylon", "High-loft insulation / batting", "Taslan (suits)", "Nylon webbing and binding"]) + '<p class="hint">Listed from products we make today. Ask about others.</p>')}
  {card("Common applications", "gear", '<div class="ind">' + "".join(f'<div><svg class="i"><use href="#{i}"/></svg>{t}</div>' for i, t in [("snow", "Snowmachine gear"), ("chute", "Skydiving suits &amp; gear"), ("box", "Bags &amp; covers"), ("peaks", "Outdoor gear"), ("users", "Team gear"), ("gear", "Custom OEM")]) + "</div>")}
  {card("Heavy-duty machines", "needle", ticks(["Consew 255RB and Saiko walking foot", "Singer 7-31 and 7-34 harness stitchers", "Juki LK1901 and Singer 69 bartack", "PFAFF 442 lock stitch"]) + shop_photos([PHOTO["bartack"]]).replace('class="shopphotos"', 'class="shopphotos" style="grid-template-columns:1fr 1fr;margin-top:10px"'))}
</div></section>
<section class="block" style="padding-top:0"><div class="wrap"><h2 class="sl">Our process</h2>
{steps([("file", "Consult", "Define the use, conditions and requirements."), ("monitor", "Design", "Pattern and materials, prototype if needed."), ("gear", "Manufacture", "Cut, sew and reinforce with quality checks."), ("box", "Deliver", "Field-ready, built in Alaska.")])}
<div style="margin-top:16px" data-ptable="none"></div></div></section>
{quote_panel("technical")}"""
mpage("mfg-technical-textiles.html", "Technical Textile Manufacturing", "Technical soft goods and covers built for Alaska conditions.", tt,
      "Materials and machines are limited to what’s verified. No certification, waterproof rating or tactical claims are made.", "technical")

# ---------- 004-07 Team & corporate ----------
aud = [("users", "Sports teams &amp; leagues"), ("box", "Corporate &amp; workplace"), ("award", "Events &amp; promotions"), ("peaks", "Outdoor &amp; adventure groups"),
       ("shield", "First responders &amp; agencies"), ("file", "Schools"), ("user", "Clubs &amp; associations")]
cols = [("team-0.jpg", "Team uniforms", "custom-jerseys.html"), ("team-1.jpg", "Corporate apparel", "category.html"), ("team-2.jpg", "Event apparel", "category.html?type=Hoodies"),
        ("team-4.jpg", "Branded accessories", "product.html?id=beanie-watch")]
team = mhero("mfg-team-corporate.html", "hero-team.jpg", "Manufacturing services", "Custom team &amp; corporate apparel", "Designed • Manufactured • Alaska-built",
             "Fully custom apparel for teams, businesses, organizations and events.",
             cta=[("#quote", "Request a team quote", "file", "solid"), ("studio.html?new=1#personalize", "Build a roster in the studio", "users", "ghost")]) + f"""
<section class="block"><div class="wrap"><div class="sec-head"><h2>Apparel for your team or organization</h2><span class="bar"></span></div>
<div class="ind">{"".join(f'<div><svg class="i"><use href="#{i}"/></svg>{t}</div>' for i, t in aud)}</div></div></section>
<section class="block" style="padding-top:0"><div class="wrap"><div class="gal" style="--n:4">{"".join(f'<a href="{h}" style="display:block"><figure><img src="img/mfg/{s}" alt="" loading="lazy"><span class="concept-tag">Concept image</span><figcaption>{c} ›</figcaption></figure></a>' for s, c, h in cols)}</div>
{verify("The concept showed high-vis workwear programs. Hi-vis isn’t in the catalog or verified materials, so it’s not offered here.")}</div></section>
<section class="block" style="padding-top:0"><div class="wrap grid2">
  {card("How team orders work", "users", ticks(["Pick products from the shop or design in the 3D studio", "Upload or build your roster: names, numbers and sizes", "Names and numbers: +$16 per sublimated jersey", "Embroidered names priced per name by quantity", "We send a proof before production"]))}
  {card("Ready-made team products", "shirt", '<div class="pgrid" data-cards="jersey-pro-sub,hood-pullover" style="grid-template-columns:1fr 1fr"></div>')}
</div></section>
{quote_panel("team", "Request a team or corporate quote")}"""
mpage("mfg-team-corporate.html", "Team & Corporate Apparel", "Custom team uniforms and corporate apparel made in Alaska, with rosters, names and numbers.", team,
      "Collections link to real catalog products. Roster pricing comes from the catalog add-ons and embroidery name rates.", "team")

# ---------- 004-08 Process ----------
P6 = [("proc-0.jpg", "Consultation", "We talk through goals, requirements, quantities and deadline.", "Quote sent"),
      ("proc-1.jpg", "Design &amp; development", "Design in the studio or with our team. Patterns checked or created.", "You approve the proof"),
      ("proc-2.jpg", "Materials &amp; production setup", "Fabric, blanks and trims sourced. Print, stitch and cut files prepared.", ""),
      ("proc-3.jpg", "Cutting &amp; components", "Pieces cut from approved patterns. Custom suits are measured and reviewed before cutting.", "Measurements reviewed"),
      ("proc-4.jpg", "Manufacturing &amp; quality control", "Printed, stitched and sewn, with checks at each stage.", ""),
      ("proc-5.jpg", "Finishing &amp; delivery", "Final inspection and packing. Free pickup in Wasilla or shipped.", "Final inspection")]
proc = mhero("mfg-process.html", "hero-process.jpg", "Manufacturing services", "The Hoodoo AK manufacturing process", "From idea to finished gear",
             "How a custom order moves through the shop, and where you approve it.") + f"""
<section class="block"><div class="wrap"><div class="sec-head"><h2>Our process</h2><span class="bar"></span><small>Six stages</small></div>
<ol class="proc6">{"".join(f'<li><img src="img/mfg/{s}" alt="" loading="lazy"><div class="bd"><b>{t}</b><p>{d}</p>{f"<span class=gate>{g}</span>" if g else ""}</div></li>' for s, t, d, g in P6)}</ol>
<p class="hint" style="margin-top:10px">Step photos are concept art. Green tags mark approval points.</p></div></section>
<section class="block" style="padding-top:0"><div class="wrap grid2">
  {card("Tracking your order", "user", '<p>This page is a general overview. Once you order, sign in to your account to see your order’s actual status, proofs and messages.</p><a class="btn btn-ghost btn-sm" href="portal.html">Sign in to your account</a>')}
  {card("Contact", "mail", '<div class="contact-bar"><span><svg class="i"><use href="#pin"/></svg>Wasilla, Alaska</span><span><svg class="i"><use href="#phone"/></svg><a href="tel:+19072025634">907.202.5634</a></span><span><svg class="i"><use href="#mail"/></svg><a href="mailto:shannon@hoodooak.com">shannon@hoodooak.com</a></span></div>' + verify("The concept’s phone (907) 744-2256, sales@hoodooak.com and “Anchorage” were wrong; replaced with the shop’s real contact details."))}
</div></section>
{strip([("award", "Proven process"), ("gear", "Technical expertise"), ("badge", "Checks at every step"), ("alaska", "Built in Alaska")])}
<section class="quote"><div class="wrap"><a class="btn btn-solid" href="manufacturing.html#quote"><svg class="i"><use href="#file"/></svg> Request a quote <svg class="i"><use href="#chevr"/></svg></a>
<div class="msg"><h3>Have a project?</h3><p>Or <a href="design-studio.html" style="color:var(--cyan2);text-decoration:underline">launch the Design Studio</a>.</p></div></div></section>"""
mpage("mfg-process.html", "Manufacturing Process", "How Hoodoo AK takes a custom order from consultation to delivery.", proc,
      "Stages and approval points describe the public overview only; order status lives behind sign-in.", "")

# ---------- 004-09 Pricing ----------
side = '<nav class="pside" aria-label="Manufacturing services"><ul>' + "".join(f'<li><a href="{h}"{" aria-current=\"page\"" if h == "mfg-pricing.html" else ""}>{n}</a></li>' for h, n, _ in SVC) + "</ul></nav>"
pricing = svcnav("mfg-pricing.html") + f"""<section class="mhero" style="min-height:0"><div class="art" style="background-image:url(img/mfg/hero-pricing.jpg)" aria-hidden="true"></div><span class="concept-tag tagpos">Concept image</span>
<div class="wrap">{crumbs(("Home", "index.html"), ("Manufacturing Services", "manufacturing.html"), ("Pricing", "mfg-pricing.html"))}<p class="kicker">Manufacturing services</p><h1>Pricing &amp; quantity discounts</h1>
<p class="lede">Guide rates for decoration in our Wasilla shop. The more you order, the lower the per-piece price.</p></div></section>
{strip([("file", "Volume tiers: 1, 6, 12, 24, 48, 72, 144+"), ("alaska", "Made in Alaska"), ("layers", "Sublimation, screen, embroidery, cut &amp; sew"), ("award", "No order minimum")])}
<div class="wrap playout">
  {side}
  <div>
    <h2 class="sl" style="margin-bottom:6px">Guide pricing</h2>
    <p class="hint" style="margin:0 0 14px">Guide rates from our decoration pricing table, updated {PR_UPDATED}. Not a final invoice — we confirm artwork, materials and quantities before production.</p>
    <div class="note-band" id="tier-warn" hidden><svg class="i"><use href="#alert"/></svg><span></span></div>
    <section aria-labelledby="ds-h" style="margin-top:14px"><h3 id="ds-h" class="sr">Dye sublimation</h3><div data-ptable="dye-sub"></div></section>
    <section aria-labelledby="sp-h"><h3 id="sp-h" class="sr">Screen printing</h3><div data-ptable="screen"></div></section>
    <section aria-labelledby="em-h"><h3 id="em-h" class="sr">Embroidery</h3><div data-ptable="embroidery"></div></section>
    <div class="grid2"><section><div data-ptable="blanks"></div></section><section><div data-ptable="suits"></div></section></div>
    <section class="card" style="margin-top:6px"><h3><svg class="i"><use href="#layers"/></svg>Technical textiles &amp; custom cut and sew</h3><p>No published price table — every project is quoted.</p><a class="btn btn-ghost btn-sm" href="mfg-technical-textiles.html#quote">Request a quote</a></section>
  </div>
  <aside class="pquote"><section class="card" id="estimate" style="scroll-margin-top:90px"><h3><svg class="i"><use href="#sliders"/></svg>Get an estimate</h3>
    <div id="estimator"><div class="state"><div class="spinner" aria-hidden="true"></div><p>Loading…</p></div></div></section>
    <section class="card" style="margin-top:14px"><h3>Get your custom price</h3>{ticks(["Project-specific quoting", "Team, corporate and event orders", "Material and production options"])}<a class="btn btn-solid btn-sm" href="manufacturing.html#quote">Request a quote</a> <a class="btn btn-ghost btn-sm" href="design-studio.html">Design Studio</a></section></aside>
</div>
<section class="quote"><div class="wrap"><div class="msg" style="border:0;padding:0"><h3 style="font-size:32px">Bigger orders. Bigger savings.</h3><p>Per-piece prices drop at every tier shown above.</p></div></div></section>"""
mpage("mfg-pricing.html", "Pricing & Quantity Discounts", "Guide pricing and quantity tiers for dye sublimation, screen printing, embroidery and cut and sew in Wasilla, Alaska.", pricing,
      "Every number here is from data/decoration-pricing.json (the same file the live /api/quote/estimate uses). The concept’s sample tables ($49 jersey etc.) are not shown.", "")
