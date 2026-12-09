/* Hoodoo AK — Manufacturing Services mockup (Package 004).
   Prices come from data/decoration-pricing.json (window.HAK_MFG). The estimator is a line-for-line
   port of backend/app/decoration.py estimate(); on the live site this calls POST /api/quote/estimate. */
(function () {
  "use strict";
  var M = window.HAK_MFG; if (!M) return;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var r2 = function (n) { return Math.round((n + Number.EPSILON) * 100) / 100; };
  var money = function (n) { return "$" + r2(n).toFixed(2); };
  var P = M.pricing, TIERS = P.meta.qtyTiers, TL = P.meta.qtyTierLabels;
  var store = { get: function (k, d) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } }, set: function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } } };
  var SERVICES = { "dye-sub": "Dye sublimation", "screen": "Screen printing", "embroidery": "Embroidery", "cut-sew": "Cut and sew", "technical": "Technical textiles", "team": "Team & corporate apparel" };

  /* remember the service the visitor is looking at, so quote + pricing open on it */
  var page = document.body.getAttribute("data-service");
  if (page) store.set("hak-mfg-service", page);

  /* ---------- estimator (port of decoration.estimate) ---------- */
  function tierFor(q) { var t = TIERS[0]; TIERS.forEach(function (x) { if (q >= x) t = x; }); return t; }
  function estimate(p) {
    var qty = Math.max(1, Math.min(999, parseInt(p.quantity, 10) || 1)), tier = tierFor(qty);
    var loc = Math.max(1, Math.min(6, parseInt(p.locations, 10) || 1));
    var g = P.garments.filter(function (x) { return x.id === p.garment; })[0] || P.garments[0];
    var blank = r2(g.blank), lines = [{ label: g.name + " blank × " + qty, amount: r2(blank * qty) }], notes = [];
    var setup = 0, decoTotal = 0, unit = 0, extra = 0, extraLoc = loc - 1;
    if (p.method === "embroidery") {
      var E = P.embroidery, billed = Math.max(parseInt(p.stitches, 10) || 5000, E.minStitchesBilled);
      var band = E.stitchBands[E.stitchBands.length - 1];
      if (!(E.oversizedQuoteAt && billed >= E.oversizedQuoteAt)) for (var i = 0; i < E.stitchBands.length; i++) if (billed <= E.stitchBands[i].maxStitches) { band = E.stitchBands[i]; break; }
      unit = r2(E.perPiece[band.id][tier]); decoTotal = unit * qty;
      extra = r2(unit * E.extraLocationFactor * extraLoc * qty);
      if (!p.hasDst) setup = r2(p.textOnly ? E.digitizingTextOnly : E.digitizingFirst) + r2(E.digitizingAdditional) * extraLoc;
      lines.push({ label: "Embroidery · " + band.label + " · " + tier + "+ rate × " + qty, amount: r2(decoTotal) });
      if (extra) lines.push({ label: "Additional locations (" + extraLoc + ")", amount: extra });
      if (g.hatHoop) { var hoop = r2(E.hatHoop[tier]) * qty; lines.push({ label: "Hat hoop surcharge × " + qty, amount: r2(hoop) }); decoTotal += hoop; }
      var names = Math.max(0, parseInt(p.names, 10) || 0);
      if (names) { var nt = r2(E.individualName[tier]) * names; lines.push({ label: "Individual names × " + names, amount: r2(nt) }); decoTotal += nt; }
      if (setup) lines.push({ label: "Digitizing / setup", amount: setup }); else if (p.hasDst) notes.push("Digitizing waived — stitch file on file.");
      decoTotal += extra;
      if (E.oversizedQuoteAt && billed >= E.oversizedQuoteAt) notes.push("Over 15,000 stitches — this is a starting number; we’ll confirm the run.");
    } else if (p.method === "screen") {
      var S = P.screenPrint, c = Math.max(1, parseInt(p.colors, 10) || 1), cb = S.colorBands[S.colorBands.length - 1];
      for (var j = 0; j < S.colorBands.length; j++) if (c <= S.colorBands[j].colors) { cb = S.colorBands[j]; break; }
      unit = r2(S.perPiece[cb.id][tier]); decoTotal = unit * qty;
      extra = r2(unit * S.extraLocationFactor * extraLoc * qty);
      if (qty < S.screenFeeWaivedAtQty) setup = r2(S.screenFeePerColor) * cb.colors;
      lines.push({ label: "Screen print · " + cb.label + " · " + tier + "+ rate × " + qty, amount: r2(decoTotal) });
      if (extra) lines.push({ label: "Additional locations (" + extraLoc + ")", amount: extra });
      if (setup) lines.push({ label: "Screen setup (" + cb.colors + " color)", amount: setup });
      decoTotal += extra;
    } else {
      var D = P.dyeSub; unit = r2(D.perPiece[tier]); decoTotal = unit * qty; setup = r2(D.setup);
      lines.push({ label: "Dye sublimation · " + tier + "+ rate × " + qty, amount: r2(decoTotal) });
      lines.push({ label: "Art / print setup", amount: setup });
    }
    var subtotal = blank * qty + decoTotal + setup;
    return { qty: qty, tier: tier, unit: unit, each: r2(subtotal / qty), subtotal: r2(subtotal), lines: lines, notes: notes };
  }

  /* ---------- price tables ---------- */
  function tierHead() { return TIERS.map(function (t) { return '<th scope="col">' + esc(TL[t]) + "</th>"; }).join(""); }
  function row(label, obj, sub) { return '<tr><th scope="row">' + esc(label) + (sub ? "<small>" + esc(sub) + "</small>" : "") + "</th>" + TIERS.map(function (t) { return "<td>" + money(obj[t]) + "</td>"; }).join("") + "</tr>"; }
  function table(caption, rows) { return '<div class="tscroll" tabindex="0" role="region" aria-label="' + esc(caption) + '"><table class="ptable"><caption>' + esc(caption) + '</caption><thead><tr><th scope="col">Per piece, decoration only</th>' + tierHead() + "</tr></thead><tbody>" + rows + "</tbody></table></div>"; }
  $$("[data-ptable]").forEach(function (el) {
    var k = el.getAttribute("data-ptable"), h = "";
    if (k === "dye-sub") h = table("Dye sublimation", row("Per piece", P.dyeSub.perPiece)) + '<p class="hint">Plus ' + money(P.dyeSub.setup) + " art / print setup per order.</p>";
    if (k === "screen") h = table("Screen printing — one location", P.screenPrint.colorBands.map(function (b) { return row(b.label, P.screenPrint.perPiece[b.id]); }).join("")) + '<p class="hint">Screen setup ' + money(P.screenPrint.screenFeePerColor) + " per color, waived at " + P.screenPrint.screenFeeWaivedAtQty + "+ pieces. Each extra location is " + Math.round(P.screenPrint.extraLocationFactor * 100) + "% of the first.</p>";
    if (k === "embroidery") h = table("Embroidery — one location", P.embroidery.stitchBands.map(function (b) { return row(b.label, P.embroidery.perPiece[b.id], b.hint); }).join("") + row("Hat hoop surcharge", P.embroidery.hatHoop) + row("Individual name", P.embroidery.individualName)) + '<p class="hint">Digitizing ' + money(P.embroidery.digitizingFirst) + " first location, " + money(P.embroidery.digitizingAdditional) + " each extra, " + money(P.embroidery.digitizingTextOnly) + " text only — waived with your DST/EMB file. Minimum billed " + P.embroidery.minStitchesBilled.toLocaleString() + " stitches; over " + (P.embroidery.oversizedQuoteAt - 1).toLocaleString() + " is quoted.</p>";
    if (k === "blanks") h = '<div class="tscroll" tabindex="0" role="region" aria-label="Garment blanks"><table class="ptable"><caption>Garment blanks (shop rate, each)</caption><thead><tr><th scope="col">Garment</th><th scope="col">Blank</th></tr></thead><tbody>' + P.garments.map(function (g) { return '<tr><th scope="row">' + esc(g.name) + "</th><td>" + money(g.blank) + "</td></tr>"; }).join("") + "</tbody></table></div>";
    if (k === "suits" && M.jumpsuit) h = '<div class="tscroll" tabindex="0" role="region" aria-label="Custom suits"><table class="ptable"><caption>Custom suits and gauntlets (base sew, each)</caption><thead><tr><th scope="col">Pattern</th><th scope="col">Base</th></tr></thead><tbody>' + M.jumpsuit.patterns.map(function (g) { return '<tr><th scope="row">' + esc(g.name) + "</th><td>" + money(g.base) + "</td></tr>"; }).join("") + '</tbody></table></div><div class="tscroll" tabindex="0" role="region" aria-label="Suit add-ons"><table class="ptable"><caption>Suit add-ons</caption><thead><tr><th scope="col">Add-on</th><th scope="col">Price</th></tr></thead><tbody>' + M.jumpsuit.addons.map(function (g) { return '<tr><th scope="row">' + esc(g.name) + "</th><td>" + money(g.price) + "</td></tr>"; }).join("") + "</tbody></table></div>";
    if (k === "none") h = '<div class="state"><svg class="i"><use href="#file"/></svg><h3>Quoted per project</h3><p>There’s no approved price table for this service yet. Send the details and we’ll price it.</p><a class="btn btn-solid btn-sm" href="#quote">Request a quote</a></div>';
    el.innerHTML = h;
  });

  /* price-table sanity checks (tier boundaries must not get cheaper at a smaller band) */
  var warn = $("#tier-warn");
  if (warn) {
    var issues = [];
    P.embroidery.stitchBands.forEach(function (b, i) { if (!i) return; var prev = P.embroidery.stitchBands[i - 1]; TIERS.forEach(function (t) { if (P.embroidery.perPiece[b.id][t] < P.embroidery.perPiece[prev.id][t]) issues.push("Embroidery " + b.label + " at " + TL[t] + " (" + money(P.embroidery.perPiece[b.id][t]) + ") is cheaper than " + prev.label + " (" + money(P.embroidery.perPiece[prev.id][t]) + ")."); }); });
    function mono(name, obj) { TIERS.forEach(function (t, i) { if (i && obj[t] > obj[TIERS[i - 1]]) issues.push(name + " goes up at " + TL[t] + "."); }); }
    mono("Dye sublimation", P.dyeSub.perPiece);
    P.screenPrint.colorBands.forEach(function (b) { mono("Screen print " + b.label, P.screenPrint.perPiece[b.id]); });
    P.embroidery.stitchBands.forEach(function (b) { mono("Embroidery " + b.label, P.embroidery.perPiece[b.id]); });
    if (issues.length && !window.HAK_LIVE) { warn.hidden = false; warn.querySelector("span").innerHTML = "<b>Price data check (owner review):</b> " + issues.map(esc).join(" "); }
  }

  /* ---------- estimator widget ---------- */
  var est = $("#estimator");
  if (est) {
    var q = new URLSearchParams(location.search);
    var svc = q.get("method") || store.get("hak-mfg-service", "dye-sub");
    var method = ["embroidery", "screen", "dye-sub"].indexOf(svc) > -1 ? svc : "dye-sub";
    est.innerHTML = '<form novalidate id="estform">' +
      '<fieldset><legend>Method</legend><div class="seg" role="radiogroup" aria-label="Method">' + ["dye-sub", "screen", "embroidery"].map(function (m) { return '<label class="segr"><input type="radio" name="method" value="' + m + '"' + (m === method ? " checked" : "") + "><span>" + SERVICES[m] + "</span></label>"; }).join("") + "</div></fieldset>" +
      '<div class="two"><div class="frow"><label for="e-g">Garment</label><select class="field" id="e-g" name="garment">' + P.garments.map(function (g) { return '<option value="' + g.id + '">' + esc(g.name) + " (" + money(g.blank) + " blank)</option>"; }).join("") + "</select></div>" +
      '<div class="frow"><label for="e-q">Quantity <small>1–999</small></label><input class="field" id="e-q" name="quantity" type="number" min="1" max="999" value="' + (parseInt(q.get("qty"), 10) || 24) + '" inputmode="numeric"><p class="err" id="e-qerr"></p></div></div>' +
      '<div class="two"><div class="frow"><label for="e-l">Print / stitch locations <small>1–6</small></label><input class="field" id="e-l" name="locations" type="number" min="1" max="6" value="1"></div>' +
      '<div class="frow" data-m="screen"><label for="e-c">Ink colors <small>1–8</small></label><input class="field" id="e-c" name="colors" type="number" min="1" max="8" value="1"></div>' +
      '<div class="frow" data-m="embroidery"><label for="e-s">Stitches <small>1,000–40,000</small></label><input class="field" id="e-s" name="stitches" type="number" min="1000" max="40000" step="500" value="5000"></div></div>' +
      '<div data-m="embroidery"><div class="frow"><label for="e-n">Individual names</label><input class="field" id="e-n" name="names" type="number" min="0" max="999" value="0"></div>' +
      '<label class="consent"><input type="checkbox" name="hasDst"> I have a DST / EMB stitch file (waives digitizing)</label><label class="consent"><input type="checkbox" name="textOnly"> Name / text only</label></div>' +
      "</form>" +
      '<div class="estout" aria-live="polite"><div class="price-total" style="border:0;margin:0;padding:0"><span>Estimated subtotal</span><b id="e-sub">—</b></div><p class="hint" id="e-each"></p><table class="spec price-tbl" id="e-lines"></table><p class="hint" id="e-notes"></p>' +
      '<p class="hint">' + esc(P.meta.disclaimer) + " Shipping not included.</p></div>";
    var f = $("#estform");
    function vis() { var m = f.elements.method.value; $$("[data-m]", est).forEach(function (el) { el.hidden = el.getAttribute("data-m") !== m; }); }
    function run() {
      vis();
      var qv = f.elements.quantity.value, ok = /^\d+$/.test(qv) && +qv >= 1 && +qv <= 999;
      $("#e-qerr").textContent = ok ? "" : "Enter a quantity from 1 to 999. Larger runs are quoted.";
      f.elements.quantity.classList.toggle("bad", !ok);
      if (!ok) { $("#e-sub").textContent = "—"; $("#e-lines").innerHTML = ""; $("#e-each").textContent = ""; return; }
      var clamp = function (el, lo, hi) { var v = parseInt(el.value, 10); if (!(v >= lo && v <= hi)) { el.classList.add("bad"); return Math.min(hi, Math.max(lo, v || lo)); } el.classList.remove("bad"); return v; };
      var r = estimate({ method: f.elements.method.value, garment: f.elements.garment.value, quantity: +qv, locations: clamp(f.elements.locations, 1, 6), colors: clamp(f.elements.colors, 1, 8), stitches: clamp(f.elements.stitches, 1000, 40000), names: clamp(f.elements.names, 0, 999), hasDst: f.elements.hasDst.checked, textOnly: f.elements.textOnly.checked });
      $("#e-sub").textContent = money(r.subtotal);
      $("#e-each").textContent = money(r.each) + " each · " + TL[r.tier] + " price tier";
      $("#e-lines").innerHTML = "<tbody>" + r.lines.map(function (l) { return "<tr><td>" + esc(l.label) + "</td><td>" + money(l.amount) + "</td></tr>"; }).join("") + "</tbody>";
      $("#e-notes").textContent = r.notes.join(" ");
      store.set("hak-mfg-service", f.elements.method.value);
    }
    f.addEventListener("input", run); f.addEventListener("change", run); run();
  }

  /* ---------- service quote request panel ---------- */
  var common = [
    { n: "name", l: "Your name", t: "text", req: 1, ac: "name" }, { n: "email", l: "Email", t: "email", req: 1, ac: "email" }, { n: "phone", l: "Phone", t: "tel", ac: "tel" },
  ];
  var opt = function (a) { return a.map(function (x) { return typeof x === "string" ? [x, x] : x; }); };
  var FORMS = {
    "dye-sub": [{ n: "product", l: "Product", t: "select", req: 1, o: opt(["Jerseys", "Hoodies", "T-shirts / long sleeves", "Skydiving suit panels", "Accessories", "Something else"]) },
      { n: "material", l: "Fabric", t: "select", o: opt(["Polyester (needed for sublimation)", "Poly blend", "Not sure — help me pick"]) }],
    "screen": [{ n: "garment", l: "Garment", t: "select", req: 1, o: M.screen.garments.map(function (g) { return [g.id, g.vendor + " " + g.model + " — " + g.name]; }).concat([["own", "I’ll supply garments"]]) },
      { n: "locations", l: "Print locations", t: "checks", req: 1, o: M.screen.locations.map(function (l) { return [l.id, l.label + " (max " + l.maxW + "×" + l.maxH + " in)"]; }) },
      { n: "colors", l: "Ink colors (largest location)", t: "number", min: 1, max: 8, v: 1 }],
    "embroidery": [{ n: "garment", l: "Garment", t: "select", req: 1, o: M.emb.garments.map(function (g) { return [g.id, g.vendor + " " + g.model + " — " + g.name]; }).concat([["apparel", "Shirts, jackets or hoodies"], ["own", "I’ll supply items"]]) },
      { n: "placement", l: "Placement", t: "select", req: 1, o: opt(["Left chest", "Hat / cap front", "Hat back or side", "Sleeve", "Jacket / hoodie back", "Other"]) },
      { n: "size", l: "Design size (W × H inches)", t: "text", ph: "e.g. 3.5 × 2" }, { n: "dst", l: "I have a DST / EMB stitch file", t: "check" }],
    "cut-sew": [{ n: "product", l: "What are we making?", t: "text", req: 1, ph: "e.g. custom bag, jacket, cover" }, { n: "dims", l: "Size / dimensions", t: "text" },
      { n: "materials", l: "Materials", t: "text", ph: "e.g. 500D Cordura, ripstop, webbing" },
      { n: "pattern", l: "Pattern", t: "radios", req: 1, o: opt(["I have a pattern or CAD file", "I have a sample to copy", "I need a pattern made"]) }],
    "technical": [{ n: "use", l: "Intended use", t: "text", req: 1, ph: "e.g. snowmachine cover, gear bag" },
      { n: "env", l: "Conditions it has to handle", t: "checks", o: opt(["Snow / water", "Extreme cold", "Abrasion", "UV / sun", "High load / straps", "Fire or chemical exposure"]) },
      { n: "dims", l: "Dimensions", t: "text" }, { n: "materials", l: "Material preferences", t: "text" },
      { n: "cert", l: "", t: "note", text: "If you need a certified or rated product, tell us the standard. We don’t claim certifications we haven’t tested for." }],
    "team": [{ n: "org", l: "Team or organization", t: "text", req: 1, ac: "organization" },
      { n: "orgtype", l: "Type", t: "select", o: opt(["Sports team / league", "Business / workplace", "Event", "Club / association", "School", "Agency / first responders", "Other"]) },
      { n: "items", l: "Items", t: "checks", req: 1, o: opt(["Jerseys", "Tees", "Hoodies", "Jackets / outerwear", "Hats / beanies", "Skydiving suits"]) },
      { n: "roster", l: "Names and numbers per person", t: "check" }],
  };
  var qp = $("#quote-form-host");
  if (qp) {
    var service = qp.getAttribute("data-quote");
    var fields = common.concat(FORMS[service] || []).concat([
      { n: "qty", l: "Quantity", t: "number", req: 1, min: 1, max: 9999, v: "" }, { n: "deadline", l: "Needed by", t: "date" },
      { n: "art", l: "Artwork (optional)", t: "file" }, { n: "notes", l: "Anything else?", t: "textarea" }]);
    var draft = store.get("hak-quote-draft-" + service, {});
    var uid = 0;
    var html = fields.map(function (fd) {
      var id = "qf-" + fd.n, rq = fd.req ? ' required aria-required="true"' : "", star = fd.req ? ' <span aria-hidden="true" style="color:#f19a8f">*</span>' : "", v = draft[fd.n];
      var err = '<p class="err" id="' + id + '-e"></p>';
      if (fd.t === "select") return '<div class="frow"><label for="' + id + '">' + fd.l + star + '</label><select class="field" id="' + id + '" name="' + fd.n + '"' + rq + ' aria-describedby="' + id + '-e"><option value="">Choose…</option>' + fd.o.map(function (o) { return '<option value="' + esc(o[0]) + '"' + (v === o[0] ? " selected" : "") + ">" + esc(o[1]) + "</option>"; }).join("") + "</select>" + err + "</div>";
      if (fd.t === "checks" || fd.t === "radios") return '<fieldset class="frow" aria-describedby="' + id + '-e"><legend class="lbl2">' + fd.l + star + '</legend><div class="chkgrid">' + fd.o.map(function (o) { var cid = id + "-" + (++uid); return '<label class="consent" for="' + cid + '" style="margin:0"><input id="' + cid + '" type="' + (fd.t === "checks" ? "checkbox" : "radio") + '" name="' + fd.n + '" value="' + esc(o[0]) + '"' + ((v || []).indexOf ? ((fd.t === "checks" ? v || [] : [v]).indexOf(o[0]) > -1 ? " checked" : "") : "") + "> " + esc(o[1]) + "</label>"; }).join("") + "</div>" + err + "</fieldset>";
      if (fd.t === "check") return '<label class="consent"><input type="checkbox" name="' + fd.n + '"' + (v ? " checked" : "") + "> " + fd.l + "</label>";
      if (fd.t === "note") return '<p class="hint">' + esc(fd.text) + "</p>";
      if (fd.t === "textarea") return '<div class="frow"><label for="' + id + '">' + fd.l + '</label><textarea class="field" id="' + id + '" name="' + fd.n + '" rows="3" style="height:auto;padding:10px 12px">' + esc(v || "") + "</textarea></div>";
      if (fd.t === "file") return '<div class="frow"><label for="' + id + '">' + fd.l + '</label><input class="field" id="' + id + '" name="' + fd.n + '" type="file" accept=".png,.jpg,.jpeg,.pdf,.svg,.ai,.eps,.dst,.emb" style="padding:8px" aria-describedby="' + id + '-e"><p class="hint" style="margin:0">PNG, JPG, PDF, SVG, AI, EPS, DST or EMB · up to 25 MB. Files are checked on the server.</p>' + err + "</div>";
      return '<div class="frow"><label for="' + id + '">' + fd.l + star + '</label><input class="field" id="' + id + '" name="' + fd.n + '" type="' + fd.t + '"' + (fd.min != null ? ' min="' + fd.min + '"' : "") + (fd.max != null ? ' max="' + fd.max + '"' : "") + (fd.ph ? ' placeholder="' + esc(fd.ph) + '"' : "") + (fd.ac ? ' autocomplete="' + fd.ac + '"' : "") + ' value="' + esc(v != null ? v : fd.v != null ? fd.v : "") + '"' + rq + ' aria-describedby="' + id + '-e">' + err + "</div>";
    }).join("");
    qp.innerHTML = '<form novalidate id="qform"><input type="hidden" name="service" value="' + service + '"><p class="hint" style="margin-top:0">Service: <b style="color:#fff">' + SERVICES[service] + '</b> · <span aria-hidden="true" style="color:#f19a8f">*</span> required</p><div class="qgrid">' + html + '</div><p class="formerr" id="qerr" role="alert"></p><div style="display:flex;flex-wrap:wrap;gap:10px"><button class="btn btn-solid" type="submit"><svg class="i"><use href="#file"/></svg> Send quote request</button>' + (["dye-sub", "screen", "embroidery"].indexOf(service) > -1 ? '<a class="btn btn-ghost" href="mfg-pricing.html?method=' + service + '#estimate">Instant estimate</a>' : "") + '</div><p class="okmsg" id="qok" role="status"></p></form>';
    var qf = $("#qform");
    function collect() {
      var o = {};
      fields.forEach(function (fd) {
        var el = qf.elements[fd.n]; if (!el || fd.t === "note") return;
        if (fd.t === "checks") o[fd.n] = $$('input[name="' + fd.n + '"]:checked', qf).map(function (x) { return x.value; });
        else if (fd.t === "radios") { var c = $('input[name="' + fd.n + '"]:checked', qf); o[fd.n] = c ? c.value : ""; }
        else if (fd.t === "check") o[fd.n] = el.checked;
        else if (fd.t === "file") o[fd.n] = el.files && el.files[0] ? el.files[0].name : "";
        else o[fd.n] = el.value.trim();
      });
      return o;
    }
    qf.addEventListener("change", function () { var o = collect(); delete o.art; store.set("hak-quote-draft-" + service, o); });
    qf.addEventListener("submit", function (e) {
      e.preventDefault(); var o = collect(), bad = [];
      $$(".err", qf).forEach(function (x) { x.textContent = ""; }); $$(".bad", qf).forEach(function (x) { x.classList.remove("bad"); });
      function fail(n, msg) { var el = $("#qf-" + n + "-e"); if (el) el.textContent = msg; var inp = qf.elements[n]; if (inp && inp.classList) inp.classList.add("bad"); bad.push(n); }
      fields.forEach(function (fd) { if (fd.req && (!o[fd.n] || (o[fd.n].length === 0))) fail(fd.n, "Required."); });
      if (o.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(o.email)) fail("email", "Enter a valid email address.");
      if (o.qty && !(/^\d+$/.test(o.qty) && +o.qty >= 1 && +o.qty <= 9999)) fail("qty", "Enter a quantity from 1 to 9,999.");
      if (o.colors && !(+o.colors >= 1 && +o.colors <= 8)) fail("colors", "1 to 8 colors.");
      if (o.deadline) { var d = new Date(o.deadline + "T00:00:00"), t = new Date(); t.setHours(0, 0, 0, 0); if (!(d > t)) fail("deadline", "Pick a date after today."); }
      var fi = qf.elements.art; if (fi && fi.files && fi.files[0]) { var fl = fi.files[0]; if (fl.size > 25 * 1024 * 1024) fail("art", "That file is over 25 MB."); else if (!/\.(png|jpe?g|pdf|svg|ai|eps|dst|emb)$/i.test(fl.name)) fail("art", "That file type isn’t accepted."); }
      if (bad.length) { $("#qerr").textContent = "Check the highlighted fields."; var first = qf.elements[bad[0]]; if (first) (first.focus ? first : first[0]).focus(); $("#qok").textContent = ""; return; }
      $("#qerr").textContent = "";
      if (window.HAK_LIVE) {
        var LV = window.HAKLive, btn = qf.querySelector("[type=submit]"), lab = btn.innerHTML; if (btn.disabled) return;
        btn.disabled = true; btn.textContent = "Sending…"; qf.dataset.key = qf.dataset.key || LV.uuid();
        var fl2 = fi && fi.files && fi.files[0];
        (fl2 ? LV.upload(fl2) : Promise.resolve(null)).then(function (u) {
          var det = {}; Object.keys(o).forEach(function (k) { if (["name", "email", "phone", "org", "notes", "art"].indexOf(k) < 0) det[k] = o[k]; });
          det.service = service;
          return LV.inquiry({ kind: "quote", name: o.name, email: o.email, phone: o.phone || null, organization: o.org || o.company || null, topic: SERVICES[service], message: o.notes || null, details: det, attachments: u ? [u.token] : [] }, qf.dataset.key);
        }).then(function (r) {
          btn.disabled = false; btn.innerHTML = lab; store.set("hak-quote-draft-" + service, {}); qf.dataset.key = "";
          $("#qok").innerHTML = "Thanks, " + esc(o.name.split(" ")[0]) + " — your " + SERVICES[service].toLowerCase() + " request is in. Reference <b>" + esc(r.reference) + "</b>. We’ll reply with pricing and a timeline." + ((window.HAK || {}).mail ? "" : "<br><small style=\"color:#9fb0c3\">No confirmation email is sent yet.</small>");
        }, function (er) { btn.disabled = false; btn.innerHTML = lab; $("#qerr").textContent = er.message; });
        return;
      }
      $("#qok").innerHTML = "Thanks, " + esc(o.name.split(" ")[0]) + " — your " + SERVICES[service].toLowerCase() + " request is ready. <br><small style=\"color:#9fb0c3\">Mockup only: the live site sends this to the quote inbox and emails you a copy.</small>";
    });
  }
})();
