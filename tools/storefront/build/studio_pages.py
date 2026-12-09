# Package 003 — Custom Design Studio pages. Exec'd from build.py (shares its helpers).

STUDIO_HEAD = '  <link rel="stylesheet" href="css/studio.css">\n'
SHOW_HOW = [("shirt", "Choose", "Pick a product and style."), ("palette", "Customize", "Panel colors on a real 3D model."),
            ("image", "Add artwork", "Upload logos, add names and numbers."), ("ruler", "Get the fit", "Pick sizes or enter measurements."),
            ("cart", "Review &amp; order", "Approve the design and order or get a quote.")]


def how_list():
    return '<ol class="how">' + "".join(f'<li><svg class="i"><use href="#{i}"/></svg><div><b>{t}</b><span>{d}</span></div></li>' for i, t, d in SHOW_HOW) + "</ol>"


def sband(title, sub=""):
    return f'<div class="sband"><div class="in"><h1>{title}{" <small>" + sub + "</small>" if sub else ""}</h1></div></div>'


# ---------- 003-01 Design Studio landing ----------
cats = [("jerseys", "Jerseys", "shirt", "img/studio/cat-jersey.jpg", "Sublimated team jerseys with names, numbers and your art.", "studio.html?new=1#colors", "Design a jersey", True),
        ("apparel", "Apparel", "layers", "img/studio/cat-apparel.jpg", "Tees, hoodies and beanies decorated with print or embroidery.", "studio-select.html?cat=apparel", "Design apparel", False),
        ("suits", "Skydiving Suits", "chute", "img/studio/cat-suit.jpg", "Jumpsuits, freefly and camera jackets, and pants built to order.", "studio-select.html?cat=suits", "Design a suit", False)]
cat_cards = "".join(f'''<article class="catc"><div class="ph" style="background-image:url({img})"><span class="concept-tag">Concept image</span></div>
  <div class="bd"><h3><svg class="i"><use href="#{ic}"/></svg>{t}</h3><p>{d}</p><a class="btn btn-solid" href="{h}">{b} <svg class="i"><use href="#chevr"/></svg></a></div></article>'''
                    for _, t, ic, img, d, h, b, _3d in cats)
feats = [("cube", "3D live preview", "Panel colors and art on a real pattern model."), ("palette", "Full customization", "Colors, artwork, names and numbers."),
         ("ruler", "Get the fit", "Size picker, measurement guides and saved profiles."), ("users", "Team rosters", "Import a CSV of names, numbers and sizes."),
         ("upload", "Your artwork", "Upload logos and graphics.")]
land_body = hero("hero-shop.jpg", "Design • Customize • Personalize • Preview • Order", "Custom Design", "Studio",
                 "Build your gear your way, then send it straight to our Wasilla shop.",
                 crumbs(("Home", "index.html"), ("Design Studio", "design-studio.html")), slim=True) + f"""
<div class="wrap land">
  <aside aria-labelledby="bg-h"><h2 class="sl" id="bg-h" style="font-size:28px">Build your gear <span class="h-blue" style="font:inherit;display:block">your way</span></h2>
    <ul class="side-feats">{"".join(f'<li><svg class="i"><use href="#{i}"/></svg><div><b>{t}</b><span>{d}</span></div></li>' for i, t, d in feats)}</ul></aside>
  <section aria-labelledby="sel-h"><h2 class="sl" id="sel-h">Select a product to start</h2><div class="cat3">{cat_cards}</div></section>
  <aside aria-labelledby="how-h"><h2 class="sl" id="how-h" style="font-size:28px">How it works</h2>{how_list()}</aside>
</div>
<section class="quote"><div class="wrap"><a class="btn btn-solid" href="studio-select.html">Start designing <svg class="i"><use href="#chevr"/></svg></a>
  <div class="msg"><h3>Ready to create?</h3><p>Design custom gear for your team, event or brand, all in one place.</p></div></div></section>"""
page("design-studio.html", "Design Studio | Hoodoo AK", "Design custom jerseys, apparel and skydiving suits in 3D and order from Hoodoo AK in Alaska.",
     "Custom Design", land_body, "Jerseys open the new 3D studio. Suits and Paw Covers use the existing suit builder (/suit.html).", head=STUDIO_HEAD)

# ---------- 003-02 Product & style selection ----------
STYLE = {
    "jerseys": [("Pro Sublimated Jersey", "img/store/p-jersey-pro.jpg", "Full-color sublimated body. Set-in or raglan cut.", "studio.html?new=1#colors", ("y", "3D studio")),
                ("Classic Mesh Jersey", "img/store/p-jersey-mesh.jpg", "Mesh body, screen print or tackle twill. Quoted per design.", "product.html?id=jersey-mesh", ("n", "Order from shop"))],
    "apparel": [("Hoodoo Premium Tee", "img/store/p-tee.jpg", "Midweight ringspun cotton.", "product.html?id=tee-premium", ("n", "Order from shop")),
                ("Heavyweight Box Tee", "img/store/p-tee.jpg", "Structured collar, dense knit.", "product.html?id=tee-heavy", ("n", "Order from shop")),
                ("Performance Tri-Blend", "img/store/p-tee.jpg", "Stretch and moisture movement.", "product.html?id=tee-performance", ("n", "Order from shop")),
                ("Pullover Hoodie", "img/store/p-hoodie.jpg", "Fleece-lined, embroidery or screen.", "product.html?id=hood-pullover", ("n", "Order from shop")),
                ("Watch Cap Beanie", "img/store/p-beanie.jpg", "Patch- and embroidery-friendly.", "product.html?id=beanie-watch", ("n", "Order from shop"))],
    "suits": [("Jumpsuit", "img/store/p-suit.jpg", "Full custom suit. Male and female patterns.", "/suit.html", ("s", "Suit builder")),
              ("Freefly Jacket", "img/store/p-suit-fly.jpg", "Head-down / sit-fly top.", "/suit.html", ("s", "Suit builder")),
              ("Camera Jacket", "img/store/p-suit-fly.jpg", "Camera-flyer top with extra Cordura.", "/suit.html", ("s", "Suit builder")),
              ("Pants", "img/store/p-suit.jpg", "Optional booties and Cordura knees.", "/suit.html", ("s", "Suit builder")),
              ("Ultimate Paw Covers", "img/store/p-upc.jpg", "Snowmachine gauntlets in your colors.", "/suit.html", ("s", "Suit builder"))],
}
cat_sel = "".join(f'''<article class="catc"><div class="ph" style="background-image:url(img/studio/sel-{ {"jerseys": "jersey", "suits": "suit"}.get(k, k)}.jpg)"><span class="concept-tag">Concept image</span></div>
  <div class="bd"><h3><svg class="i"><use href="#{ic}"/></svg>{t}</h3><p>{d}</p><a class="btn btn-ghost" href="?cat={k}#styles" data-cat="{k}">Choose {t.lower()} <svg class="i"><use href="#chevr"/></svg></a></div></article>'''
                  for k, t, ic, d in [("jerseys", "Jerseys", "shirt", "Custom jerseys for teams, events and performance."),
                                      ("apparel", "Apparel", "layers", "Tees, hoodies and beanies. Your design, your style."),
                                      ("suits", "Skydiving Suits", "chute", "Custom suits built for fit and durability.")])
style_panels = "".join(f'''<div class="styles-pick" data-styles="{k}" {"" if k == "jerseys" else "hidden"}>{"".join(f'<a class="stylec" href="{h}"><img src="{im}" alt=""><span><b>{n}</b><span>{d}</span><span class="tg {tg[0]}">{tg[1]}</span></span></a>' for n, im, d, h, tg in v)}</div>'''
                       for k, v in STYLE.items())
sel_steps = '<ol class="steps" aria-label="Design steps"><li><span aria-current="step"><b>1</b>Select product</span></li><li><span><b>2</b>Design &amp; customize</span></li><li><span><b>3</b>Measure &amp; fit</span></li><li><span><b>4</b>Review &amp; order</span></li></ol>'
sel_body = f"""<div class="sband"><div class="in"><h1>Design Studio <small>Product &amp; style selection</small></h1>{sel_steps}</div></div>
<div class="wrap" style="padding:24px 0 10px"><p style="margin:0 0 18px;color:#cdd7e2;font-size:17px">Choose a product category, then a style. Jerseys open in the 3D studio; suits and Paw Covers open in the suit builder.</p>
<div class="cat3">{cat_sel}</div>
<section id="styles" style="padding-top:28px" aria-labelledby="sty-h"><h2 class="sl" id="sty-h">Choose a style — <span id="sty-cat">Jerseys</span></h2>
<div class="tabs-cat" role="group" aria-label="Category"><button class="chip" type="button" data-cat="jerseys" aria-pressed="true">Jerseys</button><button class="chip" type="button" data-cat="apparel" aria-pressed="false">Apparel</button><button class="chip" type="button" data-cat="suits" aria-pressed="false">Skydiving suits</button></div>
{style_panels}
<div class="note-band"><svg class="i"><use href="#alert"/></svg><span>3D models exist today for the men’s blunt-collar jersey, the suits and Paw Covers. Tees, hoodies and beanies don’t have models yet, so they order from the shop with print or embroidery options.</span></div></section></div>
<section class="strip" aria-label="Studio features"><div class="wrap"><ul>
<li><svg class="i"><use href="#palette"/></svg><div><b>Full customization</b><span>Colors, artwork and fit</span></div></li>
<li><svg class="i"><use href="#layers"/></svg><div><b>Approved materials</b><span>Taslan stock palette</span></div></li>
<li><svg class="i"><use href="#ruler"/></svg><div><b>Fit options</b><span>Set-in or raglan, sized per player</span></div></li>
<li><svg class="i"><use href="#users"/></svg><div><b>Team orders</b><span>Rosters with names and numbers</span></div></li>
<li><svg class="i"><use href="#gear"/></svg><div><b>Design support</b><span>Artwork and sizing help</span></div></li></ul></div></section>
<script>
(function(){{
  var cur = new URLSearchParams(location.search).get("cat") || "jerseys";
  var names = {{jerseys:"Jerseys", apparel:"Apparel", suits:"Skydiving suits"}};
  function set(k){{ if(!names[k]) return; cur=k;
    document.querySelectorAll("[data-styles]").forEach(function(p){{ p.hidden = p.getAttribute("data-styles")!==k; }});
    document.querySelectorAll("button[data-cat]").forEach(function(b){{ b.setAttribute("aria-pressed", String(b.getAttribute("data-cat")===k)); }});
    document.getElementById("sty-cat").textContent = names[k]; }}
  document.querySelectorAll("[data-cat]").forEach(function(b){{ b.addEventListener("click", function(e){{ e.preventDefault(); set(b.getAttribute("data-cat")); history.replaceState(null,"","?cat="+cur+"#styles"); document.getElementById("styles").scrollIntoView({{behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"}}); }}); }});
  set(cur);
}})();
</script>"""
page("studio-select.html", "Choose a Product | Design Studio | Hoodoo AK", "Pick a product and style to start a custom design.", "Custom Design", sel_body,
     "Style cards point at real products. 3D badges reflect which products have exported CLO3D models.", head=STUDIO_HEAD)

# ---------- 003-03..07 + 003-10 Studio app ----------
IMPORTMAP = '''  <script type="importmap">{"imports":{"three":"./js/vendor/three/three.module.js","three/addons/":"./js/vendor/three/addons/"}}</script>
'''
vbtns = "".join(f'<button class="vbtn" type="button" data-view="{v}" aria-pressed="{str(v == "front").lower()}"><svg class="i"><use href="#{ic}"/></svg>{l}</button>'
                for v, l, ic in [("three", "3D view", "cube"), ("front", "Front", "shirt"), ("back", "Back", "shirt"), ("left", "Left", "shirt"), ("right", "Right", "shirt")])
app_body = f"""<div class="sband"><div class="in"><h1>Design Studio <small id="stitle">Colors &amp; materials</small></h1><ol class="steps" id="steps" aria-label="Design steps"></ol></div></div>
<div class="studio-app">
  <div class="pane left" id="left" aria-label="Design options"></div>
  <section class="viewer" id="viewer" aria-label="3D preview">
    <div class="stage" id="stage">
      <div class="grid-floor" aria-hidden="true"></div>
      <div class="vtools" role="group" aria-label="Camera views">{vbtns}</div>
      <div class="vtools r" role="group" aria-label="View tools">
        <button class="vbtn" type="button" id="vfull" aria-label="Full screen"><svg class="i"><use href="#expand"/></svg></button>
        <button class="vbtn" type="button" id="zin" aria-label="Zoom in"><svg class="i"><use href="#zoomin"/></svg></button>
        <button class="vbtn" type="button" id="zout" aria-label="Zoom out"><svg class="i"><use href="#zoomout"/></svg></button>
        <button class="vbtn" type="button" id="vreset" aria-label="Reset view"><svg class="i"><use href="#refresh"/></svg></button>
      </div>
      <div class="vstate" id="vstate" role="status"><div class="spinner" aria-hidden="true"></div><h3>Loading 3D model</h3><p><span id="vprog">0%</span></p></div>
      <div class="vhint" aria-hidden="true">Drag to turn · scroll to zoom · click a panel</div>
    </div>
    <div id="vfoot-extra"></div>
    <div class="vfoot"><span><span class="tag-model">● Real pattern model</span> CLO3D Male Jersey (Blunt Collar)</span><span>Colors are approximate on screen</span></div>
  </section>
  <div class="pane right" id="right" aria-label="More design options"></div>
</div>
<div class="actionbar" id="actionbar"></div>"""
page("studio.html", "Design Studio | Hoodoo AK", "Design your custom jersey in 3D: panel colors, artwork, names, numbers, rosters and sizing.", "Custom Design", app_body,
     "The 3D jersey is your real CLO3D export with its six panel materials, colored from the Taslan stock palette. Prices come from the catalog. Designs, rosters and profiles save in this browser only.",
     head=STUDIO_HEAD + IMPORTMAP, scripts='<script src="js/catalog.js"></script>\n<script src="js/store.js"></script>\n<script type="module" src="js/studio.js"></script>')

# ---------- 003-08 Apparel measurement guide ----------
gnav = lambda cur: f"""<nav class="gnav" aria-label="Design Studio"><h2>Design Studio</h2><ol>
  <li><a href="studio-select.html"><b>1</b> Select product</a></li><li><a href="studio.html#colors"><b>2</b> Colors &amp; materials</a></li>
  <li><a href="studio.html#artwork"><b>3</b> Artwork</a></li><li><a href="studio.html#personalize"><b>4</b> Personalize</a></li>
  <li><a href="studio.html#measure"><b>5</b> Measure &amp; size</a></li><li><a href="studio.html#review"><b>6</b> Review</a></li></ol>
  <h2>Guides</h2><ul><li><a href="measure-apparel.html"{' aria-current="page"' if cur == "a" else ""}>Apparel measurement guide</a></li>
  <li><a href="measure-suit.html"{' aria-current="page"' if cur == "s" else ""}>Skydiving suit guide</a></li>
  <li><a href="#" onclick="window.print();return false">Print this guide</a></li></ul></nav>"""
tips = '<ul class="ticks"><li>Use a soft measuring tape.</li><li>Wear a fitted shirt or measure over light clothing.</li><li>Keep the tape level and snug, not tight.</li><li>Stand naturally. Have someone help if you can.</li></ul>'
pending = lambda what: f'<div class="state" style="padding:24px"><svg class="i"><use href="#ruler"/></svg><h3 style="font-size:20px">{what} coming</h3><p>Size charts are published once each size is checked against the production pattern. The numbers in the concept art were samples, so they aren’t shown.</p></div>'
app_guide = sband("Apparel measurement guide", "Garment &amp; body measurements") + f"""
<div class="wrap guide">{gnav("a")}
<div>
  <div class="ill">
    <section class="card"><h3><svg class="i"><use href="#shirt"/></svg>Garment measurements</h3>
      <p>Lay a shirt that fits you well flat and measure it. Use these to compare with a garment you already own.</p>
      <div class="figwrap"><img src="img/studio/g-flat.jpg" alt="Flat shirt showing chest width, body length, shoulder width and sleeve length"><span class="concept-tag">Illustration — to be verified</span></div>
      <ol class="points" style="margin-top:10px"><li><span><b>Chest width (A)</b><span>Armpit to armpit, laid flat.</span></span></li><li><span><b>Body length (B)</b><span>High point of the shoulder to the hem.</span></span></li>
      <li><span><b>Shoulder width (C)</b><span>Shoulder seam to shoulder seam.</span></span></li><li><span><b>Sleeve length (D)</b><span>Shoulder seam to sleeve hem.</span></span></li></ol></section>
    <section class="card"><h3><svg class="i"><use href="#user"/></svg>Body measurements</h3>
      <p>Measure your body with a soft tape. These are different from garment measurements.</p>
      <div class="figwrap"><img src="img/studio/g-body.jpg" alt="Front views of a man and a woman with chest, waist and hip lines"><span class="concept-tag">Illustration — to be verified</span></div>
      <ol class="points" style="margin-top:10px"><li><span><b>Chest</b><span>Around the fullest part of your chest, under your arms.</span></span></li><li><span><b>Waist</b><span>Around your natural waistline.</span></span></li>
      <li><span><b>Hips</b><span>Around the fullest part of your hips and seat.</span></span></li><li><span><b>Sleeve (long sleeve)</b><span>Center back of neck, over the shoulder, down to the wrist.</span></span></li></ol></section>
  </div>
  <section class="card" style="margin-top:16px"><h3><svg class="i"><use href="#layers"/></svg>Size charts <small style="font:500 14px var(--body);text-transform:none;color:var(--muted)">finished garment measurements</small></h3>
    <div class="tabs-cat" role="group" aria-label="Chart"><button class="chip" type="button" aria-pressed="true">Men’s</button><button class="chip" type="button" aria-pressed="false" disabled>Women’s</button><button class="chip" type="button" aria-pressed="false" disabled>Youth</button></div>{pending("Verified size charts")}</section>
  <section class="card" style="margin-top:16px"><h3><svg class="i"><use href="#award"/></svg>Measuring tips</h3>{tips}<p style="margin-top:10px">For the best fit, compare your body measurements with the size chart, or send your numbers with a quote.</p></section>
</div></div>"""
page("measure-apparel.html", "Apparel Measurement Guide | Hoodoo AK", "How to measure for Hoodoo AK custom apparel: garment and body measurements.", "Custom Design", app_guide,
     "Guide text is from the approved mockup. Illustrations and landmarks need production review; sample size charts are left out.", head=STUDIO_HEAD)

# ---------- 003-09 Skydiving suit measurement guide ----------
SUIT_M = [("neck", "Neck", "Base of the neck (for the collar).", 10, 30), ("chest", "Chest", "Fullest part of the chest, tape level.", 20, 70),
          ("waist", "Waist", "Natural waistline (navel area).", 18, 66), ("hips", "Hips", "Fullest part of hips and seat.", 20, 70),
          ("torso", "Torso (girth)", "Top of one shoulder, down the front, through the crotch, up the back to the same shoulder.", 40, 90),
          ("sleeve", "Sleeve length", "Shoulder seam to wrist bone.", 14, 38), ("inseam", "Inseam", "Crotch to desired ankle length.", 20, 42),
          ("outseam", "Outseam", "Waist to ankle along the outside of the leg.", 28, 52), ("thigh", "Thigh", "Fullest part of the upper thigh.", 12, 40),
          ("bicep", "Bicep", "Fullest part of the upper arm.", 7, 24)]
suit_inputs = "".join(f'''<div class="mrow"><span class="badge-l" aria-hidden="true">{i + 1}</span><label for="s-{k}">{n}<small>{d}</small></label><span class="uin"><input class="field" id="s-{k}" data-sm="{k}" data-min="{lo}" data-max="{hi}" data-label="{n}" inputmode="decimal" aria-describedby="se-{k}"><span class="u">in</span></span><p class="err" id="se-{k}"></p></div>'''
                      for i, (k, n, d, lo, hi) in enumerate(SUIT_M))
suit_guide = sband("Skydiving suit measurement guide", "Custom suit fit") + f"""
<div class="wrap guide">{gnav("s")}
<div>
  <div class="ill">
    <section class="card"><h3><svg class="i"><use href="#chute"/></svg>Measurement points</h3>
      <div class="figwrap"><img src="img/studio/g-suit.jpg" alt="Front, back and side views of a skydiving suit with numbered measurement points"><span class="concept-tag">Illustration — landmarks to be verified</span></div></section>
    <section class="card"><h3><svg class="i"><use href="#ruler"/></svg>How to measure</h3><ol class="points">{"".join(f'<li><span><b>{n}</b><span>{d}</span></span></li>' for _, n, d, _a, _b in SUIT_M)}</ol></section>
  </div>
  <section class="card" style="margin-top:16px" aria-labelledby="sm-h"><h3 id="sm-h"><svg class="i"><use href="#file"/></svg>Enter your measurements</h3>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin-bottom:12px"><span class="seg" role="group" aria-label="Units"><button type="button" data-su="in" aria-pressed="true">Inches</button><button type="button" data-su="cm" aria-pressed="false">Centimeters</button></span>
      <label style="display:flex;gap:8px;align-items:center;color:#dfe7ef;font-size:14px">Fit preference <select class="field" id="s-fit" style="width:auto;height:38px"><option value="">Choose…</option><option>Performance / snug</option><option>Standard</option><option>Relaxed</option></select></label></div>
    <div class="mlist" style="grid-template-columns:repeat(auto-fill,minmax(min(340px,100%),1fr))">{suit_inputs}</div>
    <label class="consent"><input type="checkbox" id="s-consent"> Save these measurements in a profile I can reuse. I can delete it anytime.</label>
    <div style="display:flex;flex-wrap:wrap;gap:10px"><button class="btn btn-solid btn-sm" type="button" id="s-save">Save measurements</button><a class="btn btn-ghost btn-sm" href="/suit.html">Continue in the suit builder</a></div>
    <p class="err" id="s-err" role="alert"></p><p class="okmsg" id="s-ok" role="status"></p></section>
  <div class="info-grid" style="margin-top:16px">
    <section class="card"><h3><svg class="i"><use href="#award"/></svg>Tools &amp; tips</h3>{tips}</section>
    <section class="card"><h3><svg class="i"><use href="#alert"/></svg>Measurement notes</h3><ul class="ticks"><li>All of these are body measurements.</li><li>Use inches or centimeters; we keep what you type.</li><li>If you’re between sizes, choose a fit preference.</li><li>Our team reviews every custom suit’s measurements before cutting.</li></ul></section>
  </div>
</div></div>
<script>
(function(){{
  var unit="in", KEY="hak-suit-measure";
  function get(){{ try{{ return JSON.parse(localStorage.getItem(KEY)||"null"); }}catch(e){{ return null; }} }}
  var saved=get();
  if(saved){{ unit=saved.unit||"in"; Object.keys(saved.vals||{{}}).forEach(function(k){{ var i=document.getElementById("s-"+k); if(i) i.value=saved.vals[k]; }}); document.getElementById("s-fit").value=saved.fit||""; document.getElementById("s-consent").checked=true; }}
  function setU(u){{ unit=u; document.querySelectorAll("[data-su]").forEach(function(b){{ b.setAttribute("aria-pressed", String(b.getAttribute("data-su")===u)); }}); document.querySelectorAll(".uin .u").forEach(function(s){{ s.textContent=u; }}); }}
  setU(unit);
  document.querySelectorAll("[data-su]").forEach(function(b){{ b.onclick=function(){{ setU(b.getAttribute("data-su")); validateAll(); }}; }});
  function check(i){{ var v=i.value.trim(), e=document.getElementById("se-"+i.getAttribute("data-sm")); if(!v){{ e.textContent=""; i.classList.remove("bad"); return true; }}
    var n=Number(v), inch=unit==="in"?n:n/2.54, lo=+i.getAttribute("data-min"), hi=+i.getAttribute("data-max");
    if(!isFinite(n)||inch<lo||inch>hi){{ e.textContent="Enter "+i.getAttribute("data-label").toLowerCase()+" between "+(unit==="in"?lo+" and "+hi+" in":Math.round(lo*2.54)+" and "+Math.round(hi*2.54)+" cm")+"."; i.classList.add("bad"); return false; }}
    e.textContent=""; i.classList.remove("bad"); return true; }}
  function validateAll(){{ var ok=true; document.querySelectorAll("[data-sm]").forEach(function(i){{ ok=check(i)&&ok; }}); return ok; }}
  document.querySelectorAll("[data-sm]").forEach(function(i){{ i.addEventListener("change", function(){{ check(i); }}); }});
  document.getElementById("s-save").onclick=function(){{
    var err=document.getElementById("s-err"), ok=document.getElementById("s-ok"); ok.textContent="";
    if(!validateAll()){{ err.textContent="Fix the highlighted measurements first."; return; }}
    var vals={{}}, n=0; document.querySelectorAll("[data-sm]").forEach(function(i){{ if(i.value.trim()){{ vals[i.getAttribute("data-sm")]=+(+i.value).toFixed(1); n++; }} }});
    if(n<10){{ err.textContent="A custom suit needs all 10 measurements ("+n+" of 10 entered)."; return; }}
    if(!document.getElementById("s-fit").value){{ err.textContent="Choose a fit preference."; return; }}
    if(!document.getElementById("s-consent").checked){{ err.textContent="Tick the box to allow saving your measurements."; return; }}
    try{{ localStorage.setItem(KEY, JSON.stringify({{unit:unit, vals:vals, fit:document.getElementById("s-fit").value}})); err.textContent=""; ok.textContent="Saved in this browser ("+unit+"). They’ll be reviewed before cutting."; }}
    catch(e){{ err.textContent="Couldn’t save in this browser."; }}
  }};
}})();
</script>"""
page("measure-suit.html", "Skydiving Suit Measurement Guide | Hoodoo AK", "How to measure for a Hoodoo AK custom skydiving suit.", "Custom Design", suit_guide,
     "Measurement points and instructions are from the approved mockup and need production review (torso loop, landmarks, sleeve definition). Nothing here grades a pattern automatically.", head=STUDIO_HEAD)
