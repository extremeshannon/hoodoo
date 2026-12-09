/* Hoodoo AK — Quotes & Projects mockup (Package 005).
   One shared project draft across six pages. Products, options, sizes and prices come from the catalog (window.HAK).
   Mockup-only: the draft, file references and submitted projects are kept in this browser; file bytes are never stored. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var money = function (n) { return "$" + (Math.round(n * 100) / 100).toFixed(2); };
  var LIVE = !!window.HAK_LIVE, LV = window.HAKLive;
  var D = window.HAK || { products: [] }, byId = {}; D.products.forEach(function (p) { byId[p.id] = p; });
  var KEY = "hak-project-v1";
  var get = function (k, d) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } };
  var put = function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } };
  var blank = function () { return { details: { name: "", services: [], type: "", qty: "", date: "", desc: "" }, contact: { name: "", company: "", email: "", phone: "" }, product: { id: "", sel: {}, addons: [], qty: "" }, files: [], placement: "front-chest", notes: "", team: { org: "", project: "", date: "", notes: "", roster: [] } }; };
  var P = Object.assign(blank(), get(KEY, {}));
  var mem = {}; // file previews live only in memory
  var saveT;
  function save(msg) { clearTimeout(saveT); saveT = setTimeout(function () { var ok = put(KEY, P); var s = $("#pj-saved"); if (s) { s.textContent = ok ? (msg || "Draft saved") : "Couldn’t save the draft in this browser"; s.style.color = ok ? "" : "#f19a8f"; } }, 200); }
  var step = document.body.getAttribute("data-step");
  var SERV = [["dye-sub", "Dye sublimation"], ["screen", "Screen printing"], ["embroidery", "Embroidery"], ["cut-sew", "Cut and sew"], ["technical", "Technical textiles"], ["team", "Team / corporate program"]];
  var TYPES = ["Jerseys / team apparel", "Tees, hoodies & casual apparel", "Hats & beanies", "Skydiving suits", "Snowmachine gear (Paw Covers)", "Bags, covers & technical gear", "Something else"];
  var SVC_LABEL = {}; SERV.forEach(function (s) { SVC_LABEL[s[0]] = s[1]; });

  /* ---------- steps ---------- */
  var STEPS = [["details", "Project details", "request-quote.html"], ["product", "Product & style", "project-builder.html"], ["artwork", "Artwork", "project-artwork.html"], ["team", "Team details", "project-team.html"], ["review", "Review", "project-review.html"]];
  var si = STEPS.findIndex(function (s) { return s[0] === step; });
  var sb = $("#pj-steps");
  if (sb) sb.innerHTML = STEPS.map(function (s, i) {
    var cur = i === si, done = si < 0 || i < si;
    return '<li class="' + (done && si >= 0 ? "done" : "") + '"><a href="' + s[2] + '"' + (cur ? ' aria-current="step"' : "") + "><b>" + (si >= 0 && i < si ? "✓" : i + 1) + '</b><span class="lbl-x">' + s[1] + "</span></a></li>";
  }).join("");

  /* ---------- summary ---------- */
  function estimate() {
    var p = byId[P.product.id]; if (!p) return null;
    var q = P.team.roster.length ? P.team.roster.reduce(function (n, r) { return n + (parseInt(r.qty, 10) || 0); }, 0) : parseInt(P.product.qty || P.details.qty, 10) || 0;
    if (!q) return { unit: null, p: p };
    var unit = p.base;
    (p.groups || []).forEach(function (g) { if (g.id === "size") return; var c = g.choices.filter(function (x) { return x.id === P.product.sel[g.id]; })[0]; if (c) unit += c.priceAdjust || 0; });
    (P.product.addons || []).forEach(function (id) { var a = p.addons.filter(function (x) { return x.id === id; })[0]; if (a) unit += a.price; });
    return { unit: unit, qty: q, total: unit * q, p: p };
  }
  function summary() {
    var el = $("#pj-summary"); if (!el) return;
    var p = byId[P.product.id], e = estimate(), d = P.details;
    el.innerHTML = '<div class="bh"><svg class="i"><use href="#file"/></svg>Project summary</div><div class="bb">' +
      (p ? '<div class="prodsum" style="margin-bottom:10px"><img src="' + p.img + '" alt=""><div><b>' + esc(p.name) + "</b><span>" + esc(p.sku) + "</span></div></div>" : "") +
      '<table class="spec"><tbody><tr><th scope="row">Project</th><td>' + (esc(d.name) || '<span class="muted">Not named yet</span>') + '</td></tr><tr><th scope="row">Status</th><td><span class="tg s">Draft</span></td></tr>' +
      '<tr><th scope="row">Services</th><td>' + (d.services.map(function (s) { return esc(SVC_LABEL[s]); }).join(", ") || '<span class="muted">—</span>') + "</td></tr>" +
      '<tr><th scope="row">Artwork</th><td>' + P.files.filter(function (f) { return f.status !== "rejected"; }).length + " file" + (P.files.filter(function (f) { return f.status !== "rejected"; }).length === 1 ? "" : "s") + '</td></tr><tr><th scope="row">Roster</th><td>' + (P.team.roster.length ? P.team.roster.length + " players" : '<span class="muted">None</span>') + "</td></tr>" +
      (e && e.unit != null ? '<tr><th scope="row">Catalog estimate</th><td>' + money(e.unit) + " × " + e.qty + " = <b>" + money(e.total) + "</b></td></tr>" : '<tr><th scope="row">Price</th><td class="muted">Quoted after review</td></tr>') +
      '</tbody></table><p class="hint">Final pricing and artwork are confirmed in your quote. <span id="pj-saved" aria-live="polite"></span></p></div>';
  }

  /* ---------- helpers ---------- */
  function fld(id, lbl, val, attrs, req, extra) { return '<div class="frow"><label for="' + id + '">' + lbl + (req ? ' <span class="req" aria-hidden="true">*</span>' : ' <small>(optional)</small>') + '</label><input class="field" id="' + id + '" value="' + esc(val) + '" ' + (attrs || "") + (req ? ' aria-required="true"' : "") + ' aria-describedby="' + id + '-e">' + (extra || "") + '<p class="err" id="' + id + '-e"></p></div>'; }
  function errs(form, map) {
    $$(".err", form).forEach(function (x) { x.textContent = ""; }); $$(".bad", form).forEach(function (x) { x.classList.remove("bad"); x.removeAttribute("aria-invalid"); });
    var ks = Object.keys(map); ks.forEach(function (k) { var e = $("#" + k + "-e"), i = $("#" + k); if (e) e.textContent = map[k]; if (i && i.classList) { i.classList.add("bad"); i.setAttribute("aria-invalid", "true"); } });
    if (ks.length) { var f = $("#" + ks[0]); if (f && f.focus) f.focus(); else if (f) { var x = $("input", f); if (x) x.focus(); } }
    return !ks.length;
  }
  function bar(back, next, nextLabel) { return '<div class="ckbar">' + (back ? '<a class="btn btn-ghost" href="' + back[0] + '"><svg class="i" style="transform:rotate(180deg)"><use href="#chevr"/></svg> ' + back[1] + "</a>" : "") + '<button class="btn btn-ghost" type="button" data-savenow><svg class="i"><use href="#save"/></svg> Save draft</button><span class="grow"></span><button class="btn btn-solid" type="submit">' + nextLabel + ' <svg class="i"><use href="#chevr"/></svg></button></div>'; }
  document.addEventListener("click", function (e) { var b = e.target.closest && e.target.closest("[data-savenow]"); if (b) { save("Draft saved in this browser"); } });

  /* ---------- 005-01 details ---------- */
  function renderDetails() {
    var d = P.details, c = P.contact;
    var pre = new URLSearchParams(location.search).get("service") || get("hak-mfg-service", "");
    if (pre && SVC_LABEL[pre] && !d.services.length) d.services = [pre];
    $("#pj-main").innerHTML = '<form novalidate id="f1"><section class="box"><div class="bh"><svg class="i"><use href="#file"/></svg>Project information</div><div class="bb">' +
      fld("pname", "Project name", d.name, 'placeholder="e.g. Team jerseys, custom suits, event apparel" maxlength="120"', 1) +
      '<fieldset class="frow" id="psvc" style="border:0;padding:0;margin:0 0 12px"><legend class="lbl2" style="color:#dfe7ef;font:600 14px var(--body)">Services needed <span class="req" aria-hidden="true">*</span></legend><div class="chkgrid">' + SERV.map(function (s) { return '<label class="consent" style="margin:0"><input type="checkbox" name="svc" value="' + s[0] + '"' + (d.services.indexOf(s[0]) > -1 ? " checked" : "") + "> " + s[1] + "</label>"; }).join("") + '</div><p class="err" id="psvc-e"></p></fieldset>' +
      '<div class="two"><div class="frow"><label for="ptype">Product type <span class="req" aria-hidden="true">*</span></label><select class="field" id="ptype" aria-describedby="ptype-e"><option value="">Choose…</option>' + TYPES.map(function (t) { return "<option" + (d.type === t ? " selected" : "") + ">" + t + "</option>"; }).join("") + '</select><p class="err" id="ptype-e"></p></div>' +
      fld("pqty", "Estimated quantity", d.qty, 'inputmode="numeric" placeholder="e.g. 24"', 1) + "</div>" +
      fld("pdate", "Needed by", d.date, 'type="date"', 0) +
      '<div class="frow"><label for="pdesc">Project description <span class="req" aria-hidden="true">*</span></label><textarea class="field" id="pdesc" rows="4" maxlength="4000" style="height:auto;padding:10px 12px" placeholder="Design goals, materials, colors, anything special" aria-describedby="pdesc-e">' + esc(d.desc) + '</textarea><p class="err" id="pdesc-e"></p></div></div></section>' +
      '<section class="box"><div class="bh"><svg class="i"><use href="#user"/></svg>Contact information</div><div class="bb"><div class="two">' +
      fld("cname", "Full name", c.name, 'autocomplete="name"', 1) + fld("ccomp", "Company / team", c.company, 'autocomplete="organization"', 0) +
      fld("cemail", "Email", c.email, 'type="email" autocomplete="email"', 1) + fld("cphone", "Phone", c.phone, 'type="tel" autocomplete="tel"', 1) + "</div></div></section>" +
      '<p class="hint">Artwork is added on step 3. You can save and come back any time.</p><p class="formerr" id="f1-err" role="alert"></p>' + bar(null, "project-builder.html", "Continue to product &amp; style") + "</form>";
    var f = $("#f1");
    function pull() { P.details = { name: $("#pname").value.trim(), services: $$("input[name=svc]:checked").map(function (x) { return x.value; }), type: $("#ptype").value, qty: $("#pqty").value.trim(), date: $("#pdate").value, desc: $("#pdesc").value.trim() }; P.contact = { name: $("#cname").value.trim(), company: $("#ccomp").value.trim(), email: $("#cemail").value.trim(), phone: $("#cphone").value.trim() }; save(); summary(); }
    f.addEventListener("input", pull); f.addEventListener("change", pull);
    f.onsubmit = function (e) {
      e.preventDefault(); pull(); var d = P.details, c = P.contact, m = {};
      if (!d.name) m.pname = "Name your project."; if (!d.services.length) m.psvc = "Pick at least one service."; if (!d.type) m.ptype = "Choose a product type.";
      if (!/^\d+$/.test(d.qty) || +d.qty < 1 || +d.qty > 99999) m.pqty = "Enter a whole number (1 or more).";
      if (d.date) { var t = new Date(); t.setHours(0, 0, 0, 0); if (new Date(d.date + "T00:00:00") <= t) m.pdate = "Pick a date after today."; }
      if (d.desc.length < 10) m.pdesc = "Tell us a little more (10+ characters).";
      if (!c.name) m.cname = "Required."; if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(c.email)) m.cemail = "Enter a valid email."; if (c.phone.replace(/\D/g, "").length < 10) m.cphone = "Enter a 10-digit phone number.";
      $("#f1-err").textContent = Object.keys(m).length ? "Check the highlighted fields." : "";
      if (errs(f, m)) { put(KEY, P); location.href = "project-builder.html"; }
    };
    summary();
  }

  /* ---------- 005-02 product & style ---------- */
  function renderProduct() {
    var cats = [["apparel", "Apparel", "shirt"], ["upc", "Snowmachine", "snow"], ["jumpsuits", "Skydiving", "chute"], ["custom", "Custom project", "gear"]];
    var cur = (byId[P.product.id] || {}).cat || (P.product.id === "custom" ? "custom" : "apparel");
    function draw() {
      var p = byId[P.product.id];
      $("#pj-main").innerHTML = '<form novalidate id="f2"><section class="box"><div class="bh"><svg class="i"><use href="#shirt"/></svg>Select product</div><div class="bb builder">' +
        '<div class="catnav" role="tablist" aria-label="Category">' + cats.map(function (c) { return '<button type="button" role="tab" aria-selected="' + (c[0] === cur) + '" data-cat="' + c[0] + '"><svg class="i"><use href="#' + c[2] + '"/></svg>' + c[1] + "</button>"; }).join("") + "</div>" +
        '<div><div class="pickgrid" role="radiogroup" aria-label="Product">' + (cur === "custom" ? '<label class="pick"><input type="radio" name="prod" value="custom"' + (P.product.id === "custom" ? " checked" : "") + '><span><img src="img/mfg/walking.jpg" alt=""><b>Something new</b><small>Bags, covers, prototypes</small></span></label>' :
          D.products.filter(function (x) { return x.cat === cur; }).map(function (x) { return '<label class="pick"><input type="radio" name="prod" value="' + x.id + '"' + (P.product.id === x.id ? " checked" : "") + '><span><img src="' + x.img + '" alt=""><b>' + esc(x.name) + "</b><small>from " + money(x.base + Math.min.apply(null, (x.groups.filter(function (g) { return g.id === "size"; })[0] || { choices: [{ priceAdjust: 0 }] }).choices.map(function (c) { return c.priceAdjust || 0; }))) + "</small></span></label>"; }).join("")) + '</div><p class="err" id="prod-e"></p>' +
        (p ? '<div class="styleopts"><h3 class="sl" style="font-size:22px;margin:14px 0 10px">Style options</h3>' + p.groups.filter(function (g) { return g.id !== "size"; }).map(function (g) {
          return '<fieldset class="frow" style="border:0;padding:0;margin:0 0 12px" id="g-' + g.id + '"><legend class="lbl2" style="color:#dfe7ef;font:600 14px var(--body);margin-bottom:6px">' + esc(g.label.replace(" (blank)", "")) + '</legend><div class="pills">' + g.choices.map(function (c) { return '<label class="pill"><input type="radio" name="g_' + g.id + '" value="' + c.id + '"' + (P.product.sel[g.id] === c.id || (g.choices.length === 1) ? " checked" : "") + "><span>" + esc(c.label) + (c.priceAdjust ? " (" + (c.priceAdjust > 0 ? "+" : "−") + money(Math.abs(c.priceAdjust)) + ")" : "") + "</span></label>"; }).join("") + '</div><p class="err" id="g-' + g.id + '-e"></p></fieldset>';
        }).join("") + (p.addons.length ? '<fieldset class="frow" style="border:0;padding:0;margin:0"><legend class="lbl2" style="color:#dfe7ef;font:600 14px var(--body);margin-bottom:6px">Options</legend>' + p.addons.map(function (a) { return '<label class="addon"><input type="checkbox" name="addon" value="' + a.id + '"' + (P.product.addons.indexOf(a.id) > -1 ? " checked" : "") + "> " + esc(a.label) + " <b>+" + money(a.price) + "</b></label>"; }).join("") + "</fieldset>" : "") +
          (p.groups.some(function (g) { return g.id === "size"; }) ? '<p class="hint">Sizes are set per person on the team step.</p>' : "") +
          (p.customize ? '<p class="hint">Want to set colors and art in 3D? <a class="lnk" href="' + p.customize + '">Open it in the designer</a>.</p>' : "") + "</div>" : P.product.id === "custom" ? '<p class="hint" style="margin-top:12px">We’ll scope materials and construction from your description and artwork.</p>' : "") +
        '<div class="frow" style="max-width:240px;margin-top:12px"><label for="bqty">Quantity <small>(if no roster)</small></label><input class="field" id="bqty" inputmode="numeric" value="' + esc(P.product.qty || P.details.qty) + '" aria-describedby="bqty-e"><p class="err" id="bqty-e"></p></div></div></div></section>' +
        '<p class="formerr" id="f2-err" role="alert"></p>' + bar(["request-quote.html", "Back: project details"], "", "Continue to artwork") + "</form>";
      $$("[data-cat]").forEach(function (b) { b.onclick = function () { cur = b.dataset.cat; draw(); $('[data-cat="' + cur + '"]').focus(); }; });
      var f = $("#f2");
      f.addEventListener("change", function (e) {
        if (e.target.name === "prod") { P.product = { id: e.target.value, sel: {}, addons: [], qty: P.product.qty }; save(); draw(); summary(); var r = $('input[name=prod][value="' + e.target.value + '"]'); if (r) r.focus(); return; }
        var p2 = byId[P.product.id];
        if (p2) { p2.groups.forEach(function (g) { var c = $('input[name="g_' + g.id + '"]:checked'); if (c) P.product.sel[g.id] = c.value; }); P.product.addons = $$("input[name=addon]:checked").map(function (x) { return x.value; }); }
        P.product.qty = $("#bqty").value.trim(); save(); summary();
      });
      $("#bqty").oninput = function () { P.product.qty = this.value.trim(); save(); summary(); };
      f.onsubmit = function (e) {
        e.preventDefault(); var m = {}, p3 = byId[P.product.id];
        if (!P.product.id) m.prod = "Choose a product or “Custom project”.";
        if (p3) p3.groups.forEach(function (g) { if (g.id !== "size" && g.required && !P.product.sel[g.id]) m["g-" + g.id] = "Choose one."; });
        if (P.product.qty && !(/^\d+$/.test(P.product.qty) && +P.product.qty >= 1)) m.bqty = "Whole number, 1 or more.";
        $("#f2-err").textContent = Object.keys(m).length ? "Check the highlighted options." : "";
        if (errs(f, m)) { put(KEY, P); location.href = "project-artwork.html"; }
      };
      summary();
    }
    draw();
  }

  /* ---------- 005-03 artwork ---------- */
  var OK_EXT = /\.(ai|eps|pdf|psd|png|jpe?g|svg|dst|emb)$/i, LIMIT = 25 * 1024 * 1024;
  var PLACES = [["front-chest", "Front chest"], ["full-front", "Full front"], ["full-back", "Full back"], ["sleeves", "Sleeves"], ["hat-front", "Hat front"], ["all-over", "All-over (sublimation)"], ["reference", "Reference only"]];
  function renderArtwork() {
    $("#pj-main").innerHTML = '<form novalidate id="f3"><section class="box"><div class="bh"><svg class="i"><use href="#upload"/></svg>Upload artwork</div><div class="bb">' +
      '<label class="drop" id="dropzone" tabindex="0"><svg class="i" style="width:34px;height:34px"><use href="#upload"/></svg><b>Drag and drop your artwork here</b><small>or click to choose files · AI, EPS, PDF, PSD, PNG, JPG, SVG, DST, EMB · up to 25 MB each</small><input type="file" id="pfiles" multiple class="sr" accept=".ai,.eps,.pdf,.psd,.png,.jpg,.jpeg,.svg,.dst,.emb"></label>' +
      '<p class="hint">Uploads are held for a virus and file check before our team can open them. Only you and the Hoodoo AK team can see them.</p>' +
      '<h3 class="sl" style="font-size:20px;margin:16px 0 8px">Project files</h3><ul class="files" id="flist"></ul></div></section>' +
      '<section class="box"><div class="bh"><svg class="i"><use href="#ruler"/></svg>Placement and instructions</div><div class="bb"><div class="frow" style="max-width:360px"><label for="aplace">Main artwork placement</label><select class="field" id="aplace">' + PLACES.map(function (p) { return '<option value="' + p[0] + '"' + (P.placement === p[0] ? " selected" : "") + ">" + p[1] + "</option>"; }).join("") + '</select></div>' +
      '<div class="frow"><label for="anotes">Production notes <small>(optional)</small></label><textarea class="field" id="anotes" rows="3" maxlength="2000" style="height:auto;padding:10px 12px" placeholder="Placement, colors, sizes or special requirements">' + esc(P.notes) + "</textarea></div></div></section>" +
      '<p class="formerr" id="f3-err" role="alert"></p>' + bar(["project-builder.html", "Back: product &amp; style"], "", "Continue to team details") + "</form>";
    var input = $("#pfiles"), drop = $("#dropzone");
    input.onchange = function () { add(input.files); input.value = ""; };
    drop.onkeydown = function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } };
    ["dragenter", "dragover"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add("over"); }); });
    ["dragleave", "drop"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove("over"); }); });
    drop.addEventListener("drop", function (e) { add(e.dataTransfer.files); });
    $("#aplace").onchange = function () { P.placement = this.value; save(); };
    $("#anotes").oninput = function () { P.notes = this.value; save(); };
    $("#f3").onsubmit = function (e) { e.preventDefault(); if (P.files.some(function (f) { return f.status === "uploading"; })) { $("#f3-err").textContent = "Wait for uploads to finish."; return; } put(KEY, P); location.href = "project-team.html"; };
    list(); summary();
  }
  var fail = new URLSearchParams(location.search).get("state") === "fail";
  function add(files) {
    Array.prototype.forEach.call(files, function (f) {
      var rec = { id: "F" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5), name: f.name, size: f.size, type: f.type, status: "uploading", pct: 0, place: P.placement };
      if (!OK_EXT.test(f.name)) { rec.status = "rejected"; rec.why = "File type not accepted"; }
      else if (f.size > LIMIT) { rec.status = "rejected"; rec.why = "Over 25 MB"; }
      P.files.push(rec); list();
      if (rec.status === "uploading") upload(rec, f);
    });
    save(); summary();
  }
  function upload(rec, f) {
    if (LIVE) {
      if (/\.(png|jpe?g|svg)$/i.test(f.name) && f.size < 8 * 1024 * 1024) { var r0 = new FileReader(); r0.onload = function () { mem[rec.id] = r0.result; list(); }; r0.readAsDataURL(f); }
      rec._file = f;
      LV.upload(f, function (x) { rec.pct = Math.round(x * 100); list(); }).then(function (u) {
        rec.status = "uploaded"; rec.token = u.token; delete rec.pct; delete rec._file; save(); list(); summary();
      }, function (e) { rec.status = "failed"; rec.why = e.message; save(); list(); });
      return;
    }
    if (/\.(png|jpe?g|svg)$/i.test(f.name) && f.size < 8 * 1024 * 1024) { var r = new FileReader(); r.onload = function () { mem[rec.id] = r.result; list(); }; r.readAsDataURL(f); }
    var t = setInterval(function () {
      rec.pct = Math.min(100, rec.pct + 12 + Math.random() * 18);
      if (fail && rec.pct > 55 && !rec.retried) { clearInterval(t); rec.status = "failed"; rec.why = "Upload interrupted"; rec._file = f; save(); list(); return; }
      if (rec.pct >= 100) { clearInterval(t); rec.status = "quarantined"; delete rec.pct; save(); summary(); }
      list();
    }, 180);
  }
  function list() {
    var ul = $("#flist"); if (!ul) return;
    if (!P.files.length) { ul.innerHTML = '<li class="state" style="padding:20px"><p>No files yet. Artwork is optional — you can send it later.</p></li>'; return; }
    ul.innerHTML = P.files.map(function (f) {
      var st = { uploading: "Uploading… " + Math.round(f.pct || 0) + "%", uploaded: "Uploaded", quarantined: "Uploaded · awaiting file check", failed: "Failed · " + esc(f.why), rejected: "Not accepted · " + esc(f.why) }[f.status];
      var cls = f.status === "failed" || f.status === "rejected" ? "bad" : "";
      return '<li class="' + cls + '"><span class="th">' + (mem[f.id] ? '<img src="' + mem[f.id] + '" alt="">' : '<svg class="i"><use href="#file"/></svg>') + '</span><span class="fn"><b>' + esc(f.name) + "</b><small>" + (f.size / 1048576).toFixed(1) + " MB · " + st + "</small>" +
        (f.status === "uploading" ? '<span class="prog" role="progressbar" aria-label="Uploading ' + esc(f.name) + '" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + Math.round(f.pct || 0) + '"><i style="width:' + (f.pct || 0) + '%"></i></span>' : "") + "</span>" +
        '<select class="field fplace" data-place="' + f.id + '" aria-label="Placement for ' + esc(f.name) + '">' + PLACES.map(function (p) { return '<option value="' + p[0] + '"' + (f.place === p[0] ? " selected" : "") + ">" + p[1] + "</option>"; }).join("") + "</select>" +
        '<span class="fa">' + (f.status === "failed" && f._file ? '<button class="btn btn-ghost btn-sm" type="button" data-retry="' + f.id + '">Retry</button>' : "") + (mem[f.id] ? '<button class="btn btn-ghost btn-sm" type="button" data-prev="' + f.id + '">Preview</button>' : "") + '<button class="btn btn-ghost btn-sm" type="button" data-del="' + f.id + '">Remove</button></span></li>';
    }).join("");
    $$("[data-del]").forEach(function (b) { b.onclick = function () { P.files = P.files.filter(function (f) { return f.id !== b.dataset.del; }); delete mem[b.dataset.del]; save(); list(); summary(); }; });
    $$("[data-retry]").forEach(function (b) { b.onclick = function () { var f = P.files.filter(function (x) { return x.id === b.dataset.retry; })[0]; f.status = "uploading"; f.pct = 0; f.retried = true; upload(f, f._file); list(); }; });
    $$("[data-place]").forEach(function (s) { s.onchange = function () { P.files.filter(function (x) { return x.id === s.dataset.place; })[0].place = s.value; save(); }; });
    $$("[data-prev]").forEach(function (b) { b.onclick = function () { modal('<img src="' + mem[b.dataset.prev] + '" alt="Preview of your artwork" style="max-width:100%;max-height:70vh;display:block;margin:auto;background:#fff;border-radius:6px">'); }; });
  }
  function modal(inner) {
    var m = document.createElement("div"); m.className = "modal"; m.innerHTML = '<div class="dlg" role="dialog" aria-modal="true" aria-label="Preview">' + inner + '<div style="text-align:right;margin-top:12px"><button class="btn btn-solid btn-sm" type="button">Close</button></div></div>';
    document.body.appendChild(m); var close = function () { m.remove(); document.removeEventListener("keydown", k); }; var k = function (e) { if (e.key === "Escape") close(); };
    document.addEventListener("keydown", k); $("button", m).onclick = close; m.onclick = function (e) { if (e.target === m) close(); }; $("button", m).focus();
  }

  /* ---------- 005-04 team ---------- */
  function sizes() { var p = byId[P.product.id], g = p && p.groups.filter(function (x) { return x.id === "size"; })[0]; return g ? g.choices.map(function (c) { return [c.id, c.label.replace("Adult ", "")]; }) : [["xs", "XS"], ["s", "S"], ["m", "M"], ["l", "L"], ["xl", "XL"], ["2xl", "2XL"], ["3xl", "3XL"]]; }
  function rowErrors(rows) {
    var nums = {}, out = rows.map(function () { return []; }), sz = sizes().map(function (s) { return s[0]; });
    rows.forEach(function (r, i) {
      if (!r.name && !r.num) out[i].push("Add a name or number");
      if (r.num !== "" && !/^\d{1,2}$/.test(r.num)) out[i].push("Number must be 0–99");
      if (r.num !== "" && nums[r.num] != null) { out[i].push("Duplicate #" + r.num); out[nums[r.num]].push("Duplicate #" + r.num); } else if (r.num !== "") nums[r.num] = i;
      if (sz.indexOf(r.size) < 0) out[i].push("Pick a size");
      if (!/^\d+$/.test(String(r.qty)) || +r.qty < 1 || +r.qty > 99) out[i].push("Qty 1–99");
      if ((r.name || "").length > 15) out[i].push("Name over 15 characters");
    });
    return out.map(function (e) { return e.filter(function (x, j) { return e.indexOf(x) === j; }); });
  }
  function renderTeam() {
    var t = P.team;
    $("#pj-main").innerHTML = '<form novalidate id="f4"><section class="box"><div class="bh"><svg class="i"><use href="#users"/></svg>Team details</div><div class="bb"><div class="two">' +
      fld("torg", "Team / organization", t.org || P.contact.company, 'autocomplete="organization"', 1) + fld("tproj", "Project name", t.project || P.details.name, "", 0) + "</div>" +
      fld("tdate", "Need by", t.date || P.details.date, 'type="date"', 0) +
      '<div class="frow"><label for="tnotes">Notes <small>(optional)</small></label><textarea class="field" id="tnotes" rows="2" style="height:auto;padding:10px 12px">' + esc(t.notes) + "</textarea></div></div></section>" +
      '<section class="box"><div class="bh"><svg class="i"><use href="#users"/></svg>Roster &amp; sizes<span style="margin-left:auto;display:flex;gap:6px;flex-wrap:wrap"><button class="btn btn-ghost btn-sm" type="button" id="rimp" style="height:32px;font-size:13px"><svg class="i"><use href="#upload"/></svg> Import CSV</button><button class="btn btn-ghost btn-sm" type="button" id="rexp" style="height:32px;font-size:13px"><svg class="i"><use href="#download"/></svg> Export</button></span></div><div class="bb">' +
      '<input type="file" id="rcsv" accept=".csv,text/csv" class="sr"><div id="rtable"></div><div class="ckbar" style="margin-top:10px"><button class="btn btn-ghost btn-sm" type="button" id="radd">+ Add row</button><button class="btn btn-ghost btn-sm" type="button" id="rdel">Delete selected</button><span class="grow"></span><span id="rtot" class="hint" style="margin:0"></span></div>' +
      '<p class="hint">No roster? Skip this — the quantity from step 2 is used. Sizes come from the product you picked.</p></div></section>' +
      '<p class="formerr" id="f4-err" role="alert"></p>' + bar(["project-artwork.html", "Back: artwork"], "", "Continue to review") + "</form>";
    var sz = sizes();
    function table() {
      var rows = t.roster, er = rowErrors(rows);
      $("#rtable").innerHTML = rows.length ? '<div class="roster-wrap" style="max-height:none"><table class="roster"><caption class="sr">Roster</caption><thead><tr><th scope="col"><span class="sr">Select</span></th><th scope="col">#</th><th scope="col">Name</th><th scope="col">Number</th><th scope="col">Size</th><th scope="col">Qty</th><th scope="col"><span class="sr">Delete</span></th></tr></thead><tbody>' +
        rows.map(function (r, i) {
          return '<tr class="' + (er[i].length ? "bad" : "") + '"><td><input type="checkbox" data-sel="' + i + '" aria-label="Select row ' + (i + 1) + '" style="width:18px;height:18px;accent-color:#32b0d5"' + (r._sel ? " checked" : "") + "></td><td>" + (i + 1) + '</td><td><input data-k="name" data-i="' + i + '" value="' + esc(r.name) + '" maxlength="30" aria-label="Name, row ' + (i + 1) + '"></td><td class="num"><input data-k="num" data-i="' + i + '" value="' + esc(r.num) + '" inputmode="numeric" maxlength="3" aria-label="Number, row ' + (i + 1) + '"></td>' +
            '<td><select data-k="size" data-i="' + i + '" aria-label="Size, row ' + (i + 1) + '"><option value="">—</option>' + sz.map(function (s) { return '<option value="' + s[0] + '"' + (s[0] === r.size ? " selected" : "") + ">" + s[1] + "</option>"; }).join("") + '</select></td><td class="num"><input data-k="qty" data-i="' + i + '" value="' + esc(r.qty) + '" inputmode="numeric" aria-label="Quantity, row ' + (i + 1) + '"></td><td><button class="rowbtn" type="button" data-rm="' + i + '" aria-label="Delete row ' + (i + 1) + '"><svg class="i" style="width:18px;height:18px"><use href="#trash"/></svg></button></td></tr>' +
            (er[i].length ? '<tr class="rowerr"><td></td><td colspan="6"><span class="err" style="margin:0">' + er[i].join(" · ") + "</span></td></tr>" : "");
        }).join("") + "</tbody></table></div>" : '<div class="state" style="padding:22px"><h3 style="font-size:20px">No players yet</h3><p>Add rows or import a CSV with columns name, number, size, qty.</p></div>';
      var q = rows.reduce(function (n, r) { return n + (parseInt(r.qty, 10) || 0); }, 0);
      $("#rtot").textContent = rows.length ? rows.length + " players · " + q + " items" : "";
      $$("[data-k]").forEach(function (el) { el.onchange = function () { var r = rows[+el.dataset.i]; r[el.dataset.k] = el.dataset.k === "name" ? el.value.trim().toUpperCase() : el.value.trim(); save(); table(); summary(); }; });
      $$("[data-sel]").forEach(function (c) { c.onchange = function () { rows[+c.dataset.sel]._sel = c.checked; }; });
      $$("[data-rm]").forEach(function (b) { b.onclick = function () { rows.splice(+b.dataset.rm, 1); save(); table(); summary(); }; });
    }
    $("#radd").onclick = function () { t.roster.push({ name: "", num: "", size: "", qty: "1" }); save(); table(); var x = $$('[data-k="name"]').pop(); if (x) x.focus(); };
    $("#rdel").onclick = function () { t.roster = t.roster.filter(function (r) { return !r._sel; }); save(); table(); summary(); };
    $("#rexp").onclick = function () { var a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["name,number,size,qty\n" + t.roster.map(function (r) { return [r.name, r.num, (sz.filter(function (s) { return s[0] === r.size; })[0] || ["", ""])[1], r.qty].join(","); }).join("\n")], { type: "text/csv" })); a.download = "hoodoo-roster.csv"; a.click(); };
    $("#rimp").onclick = function () { $("#rcsv").click(); };
    $("#rcsv").onchange = function () {
      var fl = this.files[0]; if (!fl) return; var rd = new FileReader();
      rd.onload = function () {
        var lines = String(rd.result).split(/\r?\n/).map(function (l) { return l.split(",").map(function (x) { return x.trim().replace(/^"|"$/g, ""); }); }).filter(function (c) { return c.some(Boolean); });
        if (lines.length && /name/i.test(lines[0][0])) lines.shift();
        var map = function (s) { s = (s || "").toLowerCase().replace(/^adult\s*/, "").replace(/\s+/g, ""); var hit = sz.filter(function (x) { return x[0] === s || x[1].toLowerCase().replace(/\s+/g, "") === s; })[0]; return hit ? hit[0] : ""; };
        var rows = lines.slice(0, 300).map(function (c) { return { name: (c[0] || "").toUpperCase(), num: c[1] || "", size: map(c[2]), qty: c[3] || "1", _raw: c[2] || "" }; });
        var er = rowErrors(t.roster.concat(rows)).slice(t.roster.length), ok = rows.filter(function (r, i) { return !er[i].length; });
        modal('<h2>Import preview</h2><p>' + rows.length + " rows found · <b>" + ok.length + "</b> ready · <b>" + (rows.length - ok.length) + '</b> with problems</p><div class="roster-wrap"><table class="roster"><thead><tr><th>Name</th><th>#</th><th>Size</th><th>Qty</th><th>Problems</th></tr></thead><tbody>' +
          rows.map(function (r, i) { return '<tr class="' + (er[i].length ? "bad" : "") + '"><td>' + esc(r.name) + "</td><td>" + esc(r.num) + "</td><td>" + esc(r.size || r._raw) + "</td><td>" + esc(r.qty) + '</td><td class="err" style="margin:0">' + esc(er[i].join(", ")) + "</td></tr>"; }).join("") +
          '</tbody></table></div><div class="ckbar" style="margin-top:12px"><button class="btn btn-solid btn-sm" type="button" id="imp-ok">Import all rows (' + rows.length + ')</button><button class="btn btn-ghost btn-sm" type="button" id="imp-valid">Import ready rows only</button></div>');
        $("#imp-ok").onclick = function () { t.roster = t.roster.concat(rows.map(function (r) { delete r._raw; return r; })); save(); $(".modal").remove(); table(); summary(); };
        $("#imp-valid").onclick = function () { t.roster = t.roster.concat(ok.map(function (r) { delete r._raw; return r; })); save(); $(".modal").remove(); table(); summary(); };
      };
      rd.readAsText(fl); this.value = "";
    };
    var f = $("#f4");
    f.addEventListener("input", function (e) { if (e.target.dataset && e.target.dataset.k) return; t.org = $("#torg").value.trim(); t.project = $("#tproj").value.trim(); t.date = $("#tdate").value; t.notes = $("#tnotes").value; save(); });
    f.onsubmit = function (e) {
      e.preventDefault(); t.org = $("#torg").value.trim(); t.project = $("#tproj").value.trim(); t.date = $("#tdate").value; t.notes = $("#tnotes").value; var m = {};
      var teamy = P.details.services.indexOf("team") > -1 || t.roster.length;
      if (teamy && !t.org) m.torg = "Required for team orders.";
      var bad = rowErrors(t.roster).filter(function (x) { return x.length; }).length;
      $("#f4-err").textContent = bad ? bad + " roster row" + (bad === 1 ? " needs" : "s need") + " fixing." : Object.keys(m).length ? "Check the highlighted fields." : "";
      if (errs(f, m) && !bad) { put(KEY, P); location.href = "project-review.html"; }
    };
    table(); summary();
  }

  /* ---------- 005-05 review ---------- */
  function renderReview() {
    var d = P.details, c = P.contact, p = byId[P.product.id], e = estimate(), t = P.team;
    var missing = [];
    if (!d.name || !d.services.length || !c.email) missing.push(['request-quote.html', "Project details and contact"]);
    if (!P.product.id) missing.push(["project-builder.html", "Product"]);
    if (rowErrors(t.roster).some(function (x) { return x.length; })) missing.push(["project-team.html", "Roster"]);
    function sect(title, href, body) { return '<section class="box"><div class="bh">' + title + '<a class="btn btn-ghost btn-sm" href="' + href + '" style="margin-left:auto;height:32px;font-size:13px"><svg class="i"><use href="#design"/></svg> Edit</a></div><div class="bb">' + body + "</div></section>"; }
    var sel = p ? p.groups.filter(function (g) { return g.id !== "size" && P.product.sel[g.id]; }).map(function (g) { return g.label.replace(" (blank)", "") + ": " + g.choices.filter(function (x) { return x.id === P.product.sel[g.id]; })[0].label; }).concat(P.product.addons.map(function (id) { return p.addons.filter(function (a) { return a.id === id; })[0].label; })) : [];
    $("#pj-main").innerHTML = (missing.length ? '<div class="note-band" role="alert"><svg class="i"><use href="#alert"/></svg><span>Before submitting, finish: ' + missing.map(function (m) { return '<a class="lnk" href="' + m[0] + '">' + m[1] + "</a>"; }).join(", ") + ".</span></div>" : "") +
      sect("Project", "request-quote.html", '<table class="spec"><tbody><tr><th scope="row">Name</th><td>' + esc(d.name) + '</td></tr><tr><th scope="row">Services</th><td>' + d.services.map(function (s) { return esc(SVC_LABEL[s]); }).join(", ") + '</td></tr><tr><th scope="row">Type</th><td>' + esc(d.type) + '</td></tr><tr><th scope="row">Quantity</th><td>' + esc(d.qty) + '</td></tr><tr><th scope="row">Needed by</th><td>' + (esc(d.date) || "Flexible") + '</td></tr><tr><th scope="row">Description</th><td>' + esc(d.desc) + "</td></tr></tbody></table>") +
      sect("Product &amp; style", "project-builder.html", p ? '<div class="prodsum"><img src="' + p.img + '" alt=""><div><b>' + esc(p.name) + "</b><span>" + esc(sel.join(" · ") || "Default options") + "</span></div></div>" : P.product.id === "custom" ? "<p>Custom project — scoped from your description.</p>" : '<p class="muted">Not chosen</p>') +
      sect("Artwork &amp; notes", "project-artwork.html", (P.files.length ? '<ul class="profiles">' + P.files.map(function (f) { return "<li><b>" + esc(f.name) + '</b><span class="muted" style="margin-left:auto">' + ({ quarantined: "Awaiting file check", rejected: "Not accepted", failed: "Failed", uploading: "Uploading" }[f.status]) + " · " + esc((PLACES.filter(function (x) { return x[0] === f.place; })[0] || ["", ""])[1]) + "</span></li>"; }).join("") + "</ul>" : "<p>No files — you can send artwork later.</p>") + (P.notes ? "<p><b>Notes:</b> " + esc(P.notes) + "</p>" : "")) +
      sect("Team &amp; roster", "project-team.html", t.roster.length ? "<p><b>" + esc(t.org) + "</b> · " + t.roster.length + " players · " + t.roster.reduce(function (n, r) { return n + (+r.qty || 0); }, 0) + " items</p><p class=\"hint\">" + esc(t.roster.slice(0, 8).map(function (r) { return (r.name || "—") + (r.num ? " #" + r.num : ""); }).join(", ")) + (t.roster.length > 8 ? "…" : "") + "</p>" : "<p>No roster.</p>") +
      sect("Contact", "request-quote.html", "<p>" + esc(c.name) + (c.company ? " · " + esc(c.company) : "") + "<br>" + esc(c.email) + " · " + esc(c.phone) + "</p>") +
      '<section class="box"><div class="bh"><svg class="i"><use href="#file"/></svg>Estimate</div><div class="bb">' + (e && e.unit != null ? "<p>Catalog price for " + esc(p.name) + " with your options: <b>" + money(e.unit) + "</b> each × " + e.qty + " = <b>" + money(e.total) + '</b>.</p><p class="hint">Starting point only. Your quote confirms art setup, sizes, shipping and timing.</p>' : '<p>This project is priced after our team reviews it — there’s no catalog price for this combination.</p>') + "</div></section>" +
      '<section class="box"><div class="bh"><svg class="i"><use href="#gear"/></svg>What happens after you submit</div><div class="bb"><ol class="points"><li><span><b>We review</b><span>Your details and artwork.</span></span></li><li><span><b>You get a quote</b><span>Price, materials and a production date.</span></span></li><li><span><b>You approve</b><span>Nothing is made or charged before you approve.</span></span></li><li><span><b>We make it</b><span>Then pickup in Wasilla or shipping.</span></span></li></ol><p class="hint">Turnaround depends on the project and is confirmed in your quote.</p></div></section>' +
      '<p class="formerr" id="f5-err" role="alert"></p><div class="ckbar"><a class="btn btn-ghost" href="project-team.html"><svg class="i" style="transform:rotate(180deg)"><use href="#chevr"/></svg> Back to edit</a><button class="btn btn-ghost" type="button" data-savenow><svg class="i"><use href="#save"/></svg> Save for later</button><span class="grow"></span><button class="btn btn-solid" type="button" id="psubmit"' + (missing.length ? ' aria-disabled="true"' : "") + '><svg class="i"><use href="#file"/></svg> Submit quote request</button></div>';
    var busy = false;
    $("#psubmit").onclick = function () {
      if (missing.length) { $("#f5-err").textContent = "Finish the sections listed at the top first."; return; }
      if (busy) return; busy = true; var b = this; b.setAttribute("aria-disabled", "true"); b.innerHTML = '<span class="spinner" style="width:20px;height:20px;border-width:3px;margin:0" aria-hidden="true"></span> Submitting…';
      P.idem = P.idem || (LV ? LV.uuid() : (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()))); put(KEY, P);
      if (LIVE) {
        var good = P.files.filter(function (f) { return f.status === "uploaded" && f.token; });
        var prod = byId[P.product.id];
        var body = { kind: "project", name: P.contact.name, email: P.contact.email, phone: P.contact.phone || null, organization: P.contact.company || P.team.org || null,
          topic: (P.details.name || "Project").slice(0, 80), message: P.details.desc || null,
          details: { project: P.details, product: { id: P.product.id, name: prod ? prod.name : "", sel: P.product.sel, addons: P.product.addons, qty: P.product.qty },
            placement: P.placement, artwork_notes: P.notes, files: good.map(function (f) { return { name: f.name, place: f.place }; }), team: P.team, estimate: (function (e) { return e && e.unit != null ? { unit: e.unit, qty: e.qty, total: e.total } : null; })(estimate()) },
          attachments: good.map(function (f) { return f.token; }) };
        LV.inquiry(body, P.idem).then(function (res) {
          var all = get("hak-projects", []).filter(function (x) { return x.idem !== P.idem; });
          all.unshift({ idem: P.idem, ref: res.reference, at: res.created_at, status: "submitted", project: JSON.parse(JSON.stringify(P)) }); put("hak-projects", all.slice(0, 20));
          put(KEY, blank()); location.href = "project-confirmation.html?ref=" + encodeURIComponent(res.reference);
        }, function (e) { busy = false; b.removeAttribute("aria-disabled"); b.innerHTML = "Try again"; $("#f5-err").textContent = e.message; });
        return;
      }
      setTimeout(function () {
        var all = get("hak-projects", []), hit = all.filter(function (x) { return x.idem === P.idem; })[0];
        var rec = hit || { idem: P.idem, ref: "HAK-PRJ-" + P.idem.replace(/\D/g, "").slice(0, 6).padEnd(6, "0"), at: new Date().toISOString(), status: "submitted", project: JSON.parse(JSON.stringify(P)) };
        if (!hit) { all.unshift(rec); put("hak-projects", all.slice(0, 20)); }
        put(KEY, blank()); location.href = "project-confirmation.html?ref=" + encodeURIComponent(rec.ref);
      }, 800);
    };
    summary();
  }

  /* ---------- 005-06 confirmation ---------- */
  function renderDone() {
    var ref = new URLSearchParams(location.search).get("ref"), rec = get("hak-projects", []).filter(function (x) { return x.ref === ref; })[0];
    if (!rec) { $("#pj-main").innerHTML = '<div class="state"><svg class="i"><use href="#file"/></svg><h3>No project to show</h3><p>We couldn’t find that project in this browser. Signed-in customers can see their projects in their account.</p><a class="btn btn-solid btn-sm" href="request-quote.html">Start a quote</a></div>'; return; }
    var pr = rec.project, p = byId[pr.product.id];
    $("#pj-main").innerHTML = '<section class="box"><div class="bb conf"><svg class="i big"><use href="#badge"/></svg><div><h2>Project submitted</h2><p>Thanks, ' + esc(pr.contact.name.split(" ")[0]) + ". Your request is in our queue. It hasn’t been reviewed, priced or approved yet, and nothing has been charged.</p></div></div>" +
      '<div class="bb"><div class="refbar"><span>Reference number</span><b>' + esc(rec.ref) + "</b><small>Use this when you contact us about the project.</small></div>" +
      '<div class="two" style="margin-top:14px"><div><h3 class="sl" style="font-size:20px">Submitted</h3><table class="spec"><tbody><tr><th scope="row">Project</th><td>' + esc(pr.details.name) + '</td></tr><tr><th scope="row">Services</th><td>' + pr.details.services.map(function (s) { return esc(SVC_LABEL[s]); }).join(", ") + '</td></tr><tr><th scope="row">Product</th><td>' + (p ? esc(p.name) : "Custom project") + '</td></tr><tr><th scope="row">Quantity</th><td>' + (pr.team.roster.length ? pr.team.roster.reduce(function (n, r) { return n + (+r.qty || 0); }, 0) + " (roster of " + pr.team.roster.length + ")" : esc(pr.product.qty || pr.details.qty)) + '</td></tr><tr><th scope="row">Artwork</th><td>' + pr.files.filter(function (f) { return f.status === "quarantined"; }).length + ' file(s), awaiting file check</td></tr><tr><th scope="row">Needed by</th><td>' + (esc(pr.team.date || pr.details.date) || "Flexible") + "</td></tr></tbody></table></div>" +
      '<div><h3 class="sl" style="font-size:20px">What happens next</h3><ol class="track" style="grid-template-columns:1fr"><li class="on"><svg class="i"><use href="#badge"/></svg>Submitted</li><li><svg class="i"><use href="#file"/></svg>We review and send your quote</li><li><svg class="i"><use href="#user"/></svg>You approve the quote</li><li><svg class="i"><use href="#gear"/></svg>Production</li><li><svg class="i"><use href="#box"/></svg>Pickup or delivery</li></ol></div></div>' +
      '<div class="paynote" style="margin-top:14px"><svg class="i"><use href="#mail"/></svg><div><b>' + ((window.HAK || {}).mail && window.HAK_LIVE ? "We’ve emailed you a copy." : "No confirmation email was sent.") + '</b><p>' + ((window.HAK || {}).mail && window.HAK_LIVE ? "" : "Project emails aren’t connected yet. ") + 'Save this reference; we’ll reply to ' + esc(pr.contact.email) + '. Questions: <a class="lnk" href="tel:+19072025634">907.202.5634</a> · <a class="lnk" href="mailto:shannon@hoodooak.com">shannon@hoodooak.com</a></p></div></div>' +
      '<div class="ckbar" style="margin-top:14px"><a class="btn btn-solid" href="portal.html"><svg class="i"><use href="#user"/></svg> Project status (sign in)</a><button class="btn btn-ghost" type="button" onclick="window.print()"><svg class="i"><use href="#download"/></svg> Print</button><a class="btn btn-ghost" href="index.html">Home</a></div></div></section>';
  }

  ({ details: renderDetails, product: renderProduct, artwork: renderArtwork, team: renderTeam, review: renderReview, done: renderDone })[step]();
})();
