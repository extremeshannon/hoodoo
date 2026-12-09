# Package 008 — Company & Support pages. Exec'd from build.py (after mfg_pages for helpers like card/ticks/steps/PHOTO/EQ).
CO_HEAD = '  <link rel="stylesheet" href="css/studio.css">\n  <link rel="stylesheet" href="css/mfg.css">\n  <link rel="stylesheet" href="css/company.css">\n'
CO_SCRIPTS = '<script src="js/catalog.js"></script>\n<script src="js/store.js"></script>\n<script src="js/company.js"></script>'
CO = [("about.html", "About Hoodoo AK", "peaks"), ("our-story.html", "Our Story", "alaska"), ("equipment.html", "Equipment", "gear"), ("showcase.html", "Showcase", "image"),
      ("contact.html", "Contact", "mail"), ("faq.html", "FAQ", "file"), ("shipping-returns.html", "Shipping &amp; Returns", "truck"), ("product-care.html", "Product Care", "shield")]
DRAFT = '<span class="ph-tag">Draft copy — owner approval</span>'


def conav(cur):
    return '<nav class="svcnav" aria-label="Company and support"><div class="in"><span class="ttl">Company &amp; Support</span><ul>' + "".join(
        f'<li><a href="{h}"{" aria-current=\"page\"" if h == cur else ""}><svg class="i"><use href="#{ic}"/></svg>{n}</a></li>' for h, n, ic in CO) + "</ul></div></nav>"


def chero(cur, img, kicker, title, lede, cta="", real=False):
    tag = '<span class="real tagpos">Our shop</span>' if real else '<span class="concept-tag tagpos">Concept image</span>'
    name = next(n for h, n, _ in CO if h == cur)
    return f"""{conav(cur)}<section class="mhero"><div class="art" style="background-image:url({img})" aria-hidden="true"></div>{tag}
<div class="wrap">{crumbs(("Home", "index.html"), (name, cur))}<p class="kicker">{kicker}</p><h1>{title}</h1><p class="lede">{lede}</p>{cta}</div></section>"""


def cpage(fname, title, desc, body, note_text, active="About"):
    page(fname, title + " | Hoodoo AK", desc, active, body, note_text, head=CO_HEAD, scripts=CO_SCRIPTS)
    p = SITE / fname
    p.write_text(p.read_text().replace("<b>Store mockup.</b>", "<b>Company mockup.</b>"))


CONTACT = '<ul class="clist"><li><svg class="i"><use href="#phone"/></svg><a href="tel:+19072025634">907.202.5634</a></li><li><svg class="i"><use href="#mail"/></svg><a href="mailto:shannon@hoodooak.com">shannon@hoodooak.com</a></li><li><svg class="i"><use href="#pin"/></svg><span>Hoodoo Alaska<br>7362 W Parks Hwy PMB 213<br>Wasilla, AK 99623</span></li></ul>'

# ---------- 008-01 About ----------
about = chero("about.html", "img/company/hero-about.jpg", "About Hoodoo AK", 'Alaska-built <span class="h-blue" style="font:inherit">custom gear</span>',
              "We design and make custom apparel, skydiving suits and snowmachine gear in our shop in Wasilla, Alaska.",
              '<div class="hero-cta"><a class="btn btn-solid" href="shop.html"><svg class="i"><use href="#cart"/></svg> Shop products</a><a class="btn btn-ghost" href="manufacturing.html"><svg class="i"><use href="#gear"/></svg> Our manufacturing</a></div>') + f"""
{strip([("alaska", "Wasilla, Alaska"), ("gear", "In-house production"), ("layers", "Print, embroider, cut &amp; sew"), ("users", "Teams to one-offs")])}
<section class="block"><div class="wrap grid2">
  {card("Who we are", "peaks", '<p>Hoodoo AK is a custom apparel and soft-goods shop in Wasilla. We sublimate, sew and finish gear on our own machines, from one jersey to a full team order.</p><p>Our products include Ultimate Paw Covers — insulated snowmachine handlebar gauntlets — custom skydiving jumpsuits and team apparel.</p>' + DRAFT + '<p style="margin-top:12px"><a class="btn btn-ghost btn-sm" href="our-story.html">Read our story</a></p>')}
  {card("In our shop", "gear", shop_photos([PHOTO[k] for k in ("f6200", "walking")]).replace('class="shopphotos"', 'class="shopphotos" style="grid-template-columns:1fr 1fr"'))}
</div></section>
<section class="block" style="padding-top:0"><div class="wrap"><div class="sec-head"><h2>What we do</h2><span class="bar"></span></div><div class="svc6">{"".join(
    f'<a class="svcc" href="{h}"><div class="ph" style="background-image:url({i})"></div>{"<span class=real>Our shop</span>" if r else "<span class=concept-tag>Concept image</span>"}<div class="bd"><h3><svg class="i"><use href="#{ic}"/></svg>{t}</h3><p>{d}</p><span class="go"><svg class="i"><use href="#arrow"/></svg></span></div></a>'
    for h, t, ic, i, r, d in [("shop.html", "Apparel &amp; gear", "shirt", "img/store/p-hoodie.jpg", False, "Tees, hoodies, jerseys and beanies."), ("paw-covers.html", "Snowmachine gear", "gauntlet", "img/store/p-upc.jpg", False, "Ultimate Paw Covers handlebar gauntlets."),
                              ("skydiving.html", "Skydiving suits", "chute", "img/store/p-suit.jpg", False, "Jumpsuits, jackets and pants built to order."), ("design-studio.html", "Custom design", "design", "img/studio/cat-jersey.jpg", False, "Design in 3D before we make it."),
                              ("manufacturing.html", "Manufacturing", "gear", "img/mfg/bartack.jpg", True, "Dye sublimation, cut and sew, technical textiles."), ("mfg-team-corporate.html", "Team orders", "users", "img/mfg/cap-5.jpg", False, "Rosters, names and numbers.")])}</div></div></section>
<div class="wrap" style="padding-bottom:40px">{verify("The concept showed welding and metal fabrication. Hoodoo AK doesn’t offer that, so it’s removed.")}</div>"""
cpage("about.html", "About Hoodoo AK", "Hoodoo AK makes custom apparel, skydiving suits and snowmachine gear in Wasilla, Alaska.", about,
      "Company copy is a short draft built from verified facts (location, products, equipment) and needs your approval.")

# ---------- 008-02 Story ----------
story = chero("our-story.html", "img/company/hero-story.jpg", "Alaska built", 'Our <span class="h-blue" style="font:inherit">story</span>',
              "Designed, built and tested in Alaska.") + f"""
<section class="block"><div class="wrap grid2">
  {card("Built in Alaska", "alaska", '<div class="figwrap" style="margin-bottom:10px"><img src="img/mfg/doubleneedle.jpg" alt="Double-needle sewing machine in the Hoodoo AK shop" style="aspect-ratio:16/9;object-fit:cover"><span class="real" style="top:8px;left:8px">Our shop</span></div><p>We make gear in Wasilla for Alaska conditions: insulated Paw Covers for snowmachine riders, custom suits for skydivers, and apparel for teams and businesses.</p>' + DRAFT)}
  {card("What we care about", "award", '<div class="ind">' + "".join(f'<div><svg class="i"><use href="#{i}"/></svg>{t}</div>' for i, t in [("alaska", "Made in Alaska"), ("sliders", "Built to order"), ("users", "Working with you"), ("badge", "Checked before it ships")]) + "</div>")}
</div></section>
<section class="block" style="padding-top:0"><div class="wrap"><div class="sec-head"><h2>Our timeline</h2><span class="bar"></span></div>
<div class="state"><svg class="i"><use href="#refresh"/></svg><h3>Milestones coming</h3><p>Founding year, first products and key moments go here once you confirm them. The concept’s timeline wasn’t verified, so it isn’t shown.</p></div></div></section>
<section class="quote"><div class="wrap"><a class="btn btn-solid" href="shop.html">Explore our products <svg class="i"><use href="#chevr"/></svg></a><div class="msg"><h3>Alaska experience in every stitch</h3><p>Performance apparel and custom gear, made here.</p></div></div></section>"""
cpage("our-story.html", "Our Story", "The Hoodoo AK story: custom gear designed and built in Wasilla, Alaska.", story,
      "The video button and milestones are hidden until real ones exist. Story copy is a draft for your approval.")

# ---------- 008-03 Equipment ----------
EQ_PHOTOS = {"sublimation_printer": [PHOTO["f6200"]], "sewing": [PHOTO[k] for k in ("walking", "dn", "straight", "bartack")], "serger": [PHOTO["serger"]], "coverstitch": [PHOTO["cover"]]}
CATN = {"sublimation_printer": "Dye-sublimation printing", "sewing": "Industrial sewing", "serger": "Sergers / overlock", "coverstitch": "Cover stitch"}
eqhtml = ""
for c in ("sublimation_printer", "sewing", "serger", "coverstitch"):
    items = [e for e in EQ if e["category"] == c]
    eqhtml += f'<section class="card eqcat" data-eqcat="{c}"><h3><svg class="i"><use href="#{"drop" if c == "sublimation_printer" else "needle"}"/></svg>{CATN[c]} <small class="muted">(<span data-eqn>{len(items)}</span>)</small></h3>' + shop_photos(EQ_PHOTOS[c][:2]).replace('class="shopphotos"', 'class="shopphotos" style="grid-template-columns:repeat(2,1fr)"') + '<ul class="eqlist" style="margin-top:10px">' + "".join(f'<li><span>{e["name"]}</span></li>' for e in items) + "</ul></section>"
equip = chero("equipment.html", "img/mfg/f6200.jpg", "Manufacturing", 'Equipment &amp; <span class="h-blue" style="font:inherit">capabilities</span>',
              f"The machines on our floor: <span data-eqtotal>{len(EQ)}</span> pieces of equipment from the shop register.", real=True) + f"""
<section class="block"><div class="wrap"><div class="eqgrid">{eqhtml}</div>
{verify("Only equipment in the shop register is listed. The concept’s CO₂ laser, Bambu 3D printer and CNC cutting aren’t in the register, so they’re left out. No embroidery machine or screen press is listed yet either.")}</div></section>
<section class="block" style="padding-top:0"><div class="wrap grid2">
  {card("Materials we use", "layers", ticks(["500D Cordura", "Ripstop nylon", "High-loft insulation / batting", "Taslan", "Nylon webbing and binding", "Polyester for sublimation"]))}
  {card("Capabilities", "gear", ticks(['<a class="lnk" href="mfg-dye-sublimation.html">Dye sublimation</a>', '<a class="lnk" href="mfg-cut-and-sew.html">Cut and sew</a>', '<a class="lnk" href="mfg-technical-textiles.html">Technical textiles</a>', '<a class="lnk" href="design-studio.html">3D design with CLO3D patterns</a>']))}
</div></section>"""
cpage("equipment.html", "Equipment & Capabilities", "The sewing and printing equipment in the Hoodoo AK shop in Wasilla, Alaska.", equip,
      "Equipment names and photos come from your shop equipment register. Internal codes, status and maintenance data are not shown.")

# ---------- 008-04 Showcase ----------
SC = [("snow", "Ultimate Paw Covers", "Snowmachine handlebar gauntlets — 500D Cordura, high-loft insulation, ripstop liner.", "img/store/p-upc.jpg", "paw-covers.html"),
      ("sky", "Custom jumpsuits", "Made-to-order skydiving suits in your colors.", "img/store/p-suit.jpg", "skydiving.html"),
      ("sky", "Freefly &amp; camera jackets", "Head-down, sit-fly and camera-flyer tops.", "img/store/p-suit-fly.jpg", "skydiving.html"),
      ("apparel", "Sublimated team jerseys", "Full-color jerseys with names and numbers.", "img/store/p-jersey-pro.jpg", "custom-jerseys.html"),
      ("apparel", "Hoodies &amp; tees", "Decorated with embroidery or print.", "img/store/p-hoodie.jpg", "category.html"),
      ("apparel", "Beanies", "Embroidered and patched watch caps.", "img/store/p-beanie.jpg", "product.html?id=beanie-watch")]
cats = [("all", "All"), ("snow", "Snowmachine gear"), ("sky", "Skydiving"), ("apparel", "Apparel &amp; team gear")]
show = chero("showcase.html", "img/store/p-upc.jpg", "Showcase", 'Products &amp; <span class="h-blue" style="font:inherit">projects</span>',
             "Gear we design and build in Wasilla.") + f"""
<section class="block"><div class="wrap">
<div class="feature card"><div class="fimg"><img src="img/store/p-upc.jpg" alt="Concept image of Ultimate Paw Covers mounted on snowmachine handlebars"><span class="concept-tag" style="position:absolute;left:8px;bottom:8px">Concept image</span></div><div><p class="kicker" style="margin:0;letter-spacing:.2em;text-transform:uppercase;color:var(--cyan2);font:700 13px var(--body)">Featured</p><h2 class="sl" style="margin:6px 0 10px">Ultimate Paw Covers</h2>
<table class="spec"><tbody><tr><th scope="row">Product</th><td>Insulated snowmachine handlebar gauntlets</td></tr><tr><th scope="row">Materials</th><td>500D Cordura outer, high-loft batting, ripstop liner</td></tr><tr><th scope="row">Finish</th><td>Folded 1-inch nylon binding, ¼-inch double needle</td></tr><tr><th scope="row">Made in</th><td>Wasilla, Alaska</td></tr></tbody></table><a class="btn btn-solid btn-sm" href="paw-covers.html" style="margin-top:12px">View product</a></div></div>
<div class="tabs-cat" role="group" aria-label="Filter" style="margin-top:20px">{"".join(f'<button class="chip" type="button" data-scat="{k}" aria-pressed="{str(k == "all").lower()}">{n}</button>' for k, n in cats)}</div>
<div class="gal" id="sc-grid" style="--n:3">{"".join(f'<a href="{h}" data-cat="{c}" style="display:block"><figure><img src="{i}" alt="" loading="lazy"><span class="concept-tag">Concept image</span><figcaption>{t}<br><small style="text-transform:none;font-weight:500;color:var(--muted)">{d}</small></figcaption></figure></a>' for c, t, d, i, h in SC)}</div>
<div class="state" id="sc-empty" hidden><h3>Nothing in this category yet</h3></div>
{verify("Customer projects need written permission before they’re shown. Until then this lists our own product lines. Paw Covers are snowmachine gear, not pet gear.")}</div></section>"""
cpage("showcase.html", "Showcase", "Hoodoo AK product lines: Ultimate Paw Covers, custom skydiving suits and team apparel.", show,
      "No customer names or projects are shown without permission. Images are concept art until real photos are shot.")

# ---------- 008-05 Contact ----------
contact = chero("contact.html", "img/company/hero-contact.jpg", "Get in touch", 'Contact <span class="h-blue" style="font:inherit">us</span>',
                "A question, a custom project or a manufacturing request — send it here.") + f"""
<section class="block"><div class="wrap contactgrid">
<section class="card"><h3><svg class="i"><use href="#mail"/></svg>Send us a message</h3>
<form novalidate id="inq"><div class="two">
<div class="frow"><label for="in-first">First name <span class="req" aria-hidden="true">*</span></label><input class="field" id="in-first" name="first" autocomplete="given-name" aria-describedby="in-first-e"><p class="err" id="in-first-e"></p></div>
<div class="frow"><label for="in-last">Last name <span class="req" aria-hidden="true">*</span></label><input class="field" id="in-last" name="last" autocomplete="family-name" aria-describedby="in-last-e"><p class="err" id="in-last-e"></p></div>
<div class="frow"><label for="in-email">Email <span class="req" aria-hidden="true">*</span></label><input class="field" id="in-email" name="email" type="email" autocomplete="email" aria-describedby="in-email-e"><p class="err" id="in-email-e"></p></div>
<div class="frow"><label for="in-phone">Phone <small>(optional)</small></label><input class="field" id="in-phone" name="phone" type="tel" autocomplete="tel" aria-describedby="in-phone-e"><p class="err" id="in-phone-e"></p></div></div>
<div class="frow"><label for="in-topic">Topic <span class="req" aria-hidden="true">*</span></label><select class="field" id="in-topic" name="topic" aria-describedby="in-topic-e"><option value="">Choose…</option><option value="project">Custom project</option><option value="manufacturing">Manufacturing services</option><option value="product">Product question</option><option value="order">An existing order</option><option value="return">Return or repair</option><option value="other">Something else</option></select><p class="err" id="in-topic-e"></p></div>
<div class="frow"><label for="in-msg">Message <span class="req" aria-hidden="true">*</span></label><textarea class="field" id="in-msg" name="msg" rows="5" maxlength="4000" style="height:auto;padding:10px 12px" aria-describedby="in-msg-e"></textarea><p class="err" id="in-msg-e"></p></div>
<div class="frow"><label for="in-file">Attachment <small>(optional · PNG, JPG, PDF, AI, EPS, SVG · 25 MB)</small></label><input class="field" id="in-file" name="file" type="file" accept=".png,.jpg,.jpeg,.pdf,.ai,.eps,.svg" style="padding:8px" aria-describedby="in-file-e"><p class="err" id="in-file-e"></p></div>
<div class="sr" aria-hidden="true"><label for="in-web">Leave empty</label><input id="in-web" name="website" tabindex="-1" autocomplete="off"></div>
<p class="formerr" id="inq-err" role="alert"></p><button class="btn btn-solid" type="submit"><svg class="i"><use href="#mail"/></svg> Send message</button></form>
<div class="state" id="inq-done" hidden tabindex="-1"></div></section>
<div style="display:grid;gap:16px;align-content:start">{card("Contact information", "phone", CONTACT)}
{card("Hours", "file", '<p>Pickup and visits by arrangement — we’ll confirm a time.</p><p class="hint">Regular business hours <span class="ph-tag">To confirm</span></p>')}
{card("Ready to start a project?", "file", '<p>Get pricing, upload artwork and build a roster.</p><a class="btn btn-solid btn-sm" href="quote-request.html">Request a quote</a>')}</div>
</div></section>"""
cpage("contact.html", "Contact Us", "Contact Hoodoo AK in Wasilla, Alaska: 907.202.5634, shannon@hoodooak.com.", contact,
      "Contact details are the real ones from your shipping config. The form validates, rate-limits and shows a reference; nothing is sent and no email is claimed.", active="Contact")

# ---------- 008-06 FAQ ----------
FAQS = [("orders", "Is there an order minimum?", "No. One piece is fine; the per-piece price drops as the run grows."),
        ("orders", "Can I pick up my order?", "Yes, free pickup in Wasilla by arrangement. We call or text when it’s ready."),
        ("orders", "Where do you ship and how much is it?", "Flat guide rates: Alaska $14 first item + $4 each additional; Lower 48 $19 + $5; Hawaii &amp; US territories $28 + $6. Canada and international are quoted before payment."),
        ("orders", "Can I pay by card online?", "Not yet. Place your order and we’ll confirm the total and send payment instructions, or you can pay at pickup."),
        ("design", "Can I use my own artwork or logo?", "Yes. Upload it with your quote or in the 3D studio. Vector files (AI, EPS, SVG, PDF) work best."),
        ("design", "Do you charge for embroidery digitizing?", "Digitizing is $55 for the first location, $35 for each extra and $25 for text only. Bring a DST or EMB stitch file and we waive it."),
        ("design", "Can I see my design before you make it?", "Yes. Design jerseys in our 3D studio, and we send a proof for your approval before production."),
        ("materials", "What fabric does sublimation need?", "Polyester or high-polyester fabric. The dye bonds with polyester fibers."),
        ("materials", "What are Ultimate Paw Covers made of?", "A 500D Cordura outer, high-loft batting and a ripstop liner, finished with folded 1-inch nylon binding."),
        ("sizing", "How do I measure for a custom suit?", 'Follow the <a class="lnk" href="measure-suit.html">skydiving suit measurement guide</a>. We review every custom suit’s measurements before cutting.'),
        ("sizing", "Do you have size charts?", 'Verified charts are coming. Until then use the <a class="lnk" href="measure-apparel.html">apparel measurement guide</a> or ask us.'),
        ("returns", "What is your return policy?", 'Our return and warranty policy is being finalized. <a class="lnk" href="contact.html?topic=return">Contact us</a> about any problem with an order.')]
fcats = [("all", "All questions"), ("orders", "Orders &amp; shipping"), ("design", "Design &amp; artwork"), ("materials", "Materials"), ("sizing", "Sizing"), ("returns", "Returns")]
faq = chero("faq.html", "img/company/hero-faq.jpg", "Support", 'Frequently asked <span class="h-blue" style="font:inherit">questions</span>', "Answers about products, custom designs, orders and shipping.") + f"""
<section class="block"><div class="wrap faqgrid">
<nav class="card" aria-label="FAQ categories"><h3>Categories</h3><div class="fcats">{"".join(f'<button class="chip" type="button" data-fcat="{k}" aria-pressed="{str(k == "all").lower()}">{n}</button>' for k, n in fcats)}</div></nav>
<div><div class="searchbar" role="search" style="margin-bottom:10px"><div class="box" style="border:0;background:none;flex:1;position:relative"><svg class="i"><use href="#search"/></svg><label class="sr" for="faq-q">Search questions</label><input class="field" id="faq-q" type="search" placeholder="Search FAQs (e.g. shipping, artwork, Cordura)"></div></div>
<div class="toolbar" style="margin-bottom:8px"><span class="count" id="faq-count"></span><button class="linkbtn" type="button" id="faq-open">Expand all</button><button class="linkbtn" type="button" id="faq-close">Collapse all</button></div>
<div class="faq">{"".join(f'<details data-cat="{c}"><summary>{q}<svg class="i"><use href="#chev"/></svg></summary><p>{a}</p></details>' for c, q, a in FAQS)}</div>
<div class="state" id="faq-empty" hidden><h3>No matching questions</h3><p>Try another word, or <a class="lnk" href="contact.html">ask us</a>.</p></div></div>
<aside style="display:grid;gap:16px;align-content:start">{card("Still need help?", "mail", CONTACT)}{card("Popular links", "file", ticks(['<a class="lnk" href="portal-orders.html">Track my order</a>', '<a class="lnk" href="measure-apparel.html">Sizing guides</a>', '<a class="lnk" href="shipping-returns.html">Shipping &amp; returns</a>', '<a class="lnk" href="product-care.html">Product care</a>']))}</aside>
</div></section>"""
cpage("faq.html", "FAQ", "Answers to common questions about Hoodoo AK products, custom designs, orders and shipping.", faq,
      "Every answer comes from verified data (pricing, shipping config, catalog, tech packs). Turnaround and return answers are left open until you approve them.")

# ---------- 008-07 Shipping & returns ----------
zrows = "".join(f'<tr><th scope="row">{z["label"]}</th><td>{"Quoted before payment" if z.get("quoted") else "$%d first item + $%d each additional" % (z["price"], z["perAdditional"])}</td></tr>' for z in src["shipping"]["zones"])
ship = chero("shipping-returns.html", "img/company/hero-ship.jpg", "Policies", 'Shipping &amp; <span class="h-blue" style="font:inherit">returns</span>', "How orders get to you, and what to do if something’s wrong.") + f"""
<section class="block"><div class="wrap grid2">
  {card("Shipping", "truck", '<table class="spec"><caption class="sr">Shipping rates</caption><tbody><tr><th scope="row">Pickup in Wasilla</th><td>Free, by arrangement</td></tr>' + zrows + '</tbody></table><p class="hint">Guide flat rates. Custom and made-to-order items ship after production; we confirm the production date with your order. Carriers and transit times are confirmed when a carrier is connected.</p>')}
  {card("Pickup", "pin", "<p>Hoodoo Alaska, 7362 W Parks Hwy PMB 213, Wasilla, AK 99623.</p><p>We’ll call or text when your order is ready and confirm a pickup window.</p>")}
</div></section>
<section class="block" style="padding-top:0"><div class="wrap grid2">
  {card("Returns", "refresh", '<div class="state" style="padding:20px"><h3 style="font-size:20px">Policy coming</h3><p>Our return policy hasn’t been published yet. The concept’s 30-day policy isn’t approved, so it isn’t shown.</p><a class="btn btn-ghost btn-sm" href="contact.html?topic=return">Start a return request</a></div>')}
  {card("Warranty", "shield", '<div class="state" style="padding:20px"><h3 style="font-size:20px">Policy coming</h3><p>Warranty terms will be listed here once approved. If something’s wrong with your gear, contact us.</p><a class="btn btn-ghost btn-sm" href="contact.html?topic=return">Contact us</a></div>')}
</div></section>"""
cpage("shipping-returns.html", "Shipping & Returns", "Hoodoo AK shipping rates, pickup in Wasilla, returns and warranty.", ship,
      "Shipping comes from data/shipping.json. Return and warranty terms are intentionally blank until you approve them.")

# ---------- 008-08 Product care ----------
CARE = [("Ultimate Paw Covers", "img/store/p-upc.jpg", "Snowmachine accessory · 500D Cordura · high-loft insulation · ripstop", "paw-covers.html",
         [("Cleaning", "Brush off snow and dirt after riding. Spot clean with mild soap and cool water."), ("Drying", "Air dry away from direct heat before storing."), ("Maintenance", "Check straps and binding for wear each season."), ("Storage", "Store clean and dry, uncompressed, out of sunlight.")]),
        ("Sublimated jerseys &amp; apparel", "img/store/p-jersey-pro.jpg", "Polyester · dye sublimation", "custom-jerseys.html",
         [("Cleaning", "Machine wash cold, inside out, with like colors."), ("Drying", "Tumble dry low or hang dry."), ("Maintenance", "No bleach or fabric softener."), ("Storage", "Fold or hang; avoid long-term direct sunlight.")]),
        ("Skydiving suits", "img/store/p-suit.jpg", "Taslan · Cordura reinforcements", "skydiving.html",
         [("Cleaning", "Spot clean, or gentle cold wash with zippers closed."), ("Drying", "Hang dry away from heat."), ("Maintenance", "Check zippers, grips and seams regularly."), ("Storage", "Hang in a dry place.")]),
        ("Embroidered items", "img/store/p-beanie.jpg", "Hats, beanies, jackets", "product.html?id=beanie-watch",
         [("Cleaning", "Wash cold, gentle cycle, inside out."), ("Drying", "Air dry to protect stitching."), ("Maintenance", "Don’t iron directly on embroidery."), ("Storage", "Store flat or hung.")])]
care = chero("product-care.html", "img/company/hero-care.jpg", "Support", 'Product care &amp; <span class="h-blue" style="font:inherit">maintenance</span>', "Keep your gear working season after season.") + f"""
<section class="block"><div class="wrap">
{verify("These care notes are drafts. Each needs checking against the actual fabric labels and your production team before publishing.")}
{"".join(f'''<section class="card caredoc" id="{n.split()[0].lower()}"><div class="chead"><img src="{img}" alt=""><div><h2 class="sl" style="margin:0 0 4px;font-size:26px">{n} <span class="ph-tag">Draft — verify</span></h2><p class="muted" style="margin:0">{m}</p><a class="lnk" href="{h}">View product</a></div></div><div class="care4">{"".join(f'<div><h3>{t}</h3><p>{d}</p></div>' for t, d in steps4)}</div></section>''' for n, img, m, h, steps4 in CARE)}
</div></section>"""
cpage("product-care.html", "Product Care", "How to clean, dry and store Hoodoo AK Paw Covers, jerseys, suits and embroidered gear.", care,
      "Care guides are structured per product and linkable from product pages; text is a draft pending fabric-label verification.")
