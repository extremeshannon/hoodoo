/* Hoodoo AK checkout mockup (Package 006): Cart → Information → Shipping → Payment & Review → Confirmation.
   Real rules: catalog prices (window.HAK), pickup + zone rates and the "payment gateway coming soon" status from
   data/shipping.json, zone logic from backend/app/shipping.py, idempotent order submission like POST /api/orders.
   Mockup-only: the cart and order live in this browser. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var money = function (n) { return "$" + (Math.round(n * 100) / 100).toFixed(2); };
  var D = window.HAK, C = window.HAKCart, X = window.HAK_CHECKOUT, SHIP = D.shipping;
  var byId = {}; D.products.forEach(function (p) { byId[p.id] = p; });
  var KEY = "hak-checkout-v1";
  var load = function () { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { return {}; } };
  var S = Object.assign({ contact: { email: "", first: "", last: "", phone: "", marketing: false, account: false }, addr: { company: "", line1: "", line2: "", city: "", region: "AK", postal: "", country: "US" }, pickupOnly: false, method: "", billingSame: true, note: "", terms: false }, load());
  var save = function () { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { } };
  var step = document.body.getAttribute("data-step");
  var preview = new URLSearchParams(location.search).get("state") || "";
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var LIVE = !!window.HAK_LIVE, LV = window.HAKLive;
  if (LIVE) preview = "";

  /* ---------- steps bar ---------- */
  var STEPS = [["cart", "Cart", "checkout-cart.html"], ["info", "Information", "checkout-info.html"], ["shipping", "Shipping", "checkout-shipping.html"], ["payment", "Payment &amp; Review", "checkout-payment.html"], ["done", "Confirmation", "checkout-confirmation.html"]];
  var si = STEPS.findIndex(function (s) { return s[0] === step; });
  $("#ck-steps").innerHTML = STEPS.map(function (s, i) {
    var cur = i === si, done = i < si && step !== "done";
    var inner = "<b>" + (i < si ? "✓" : i + 1) + '</b><span class="lbl-x">' + s[1] + "</span>";
    return '<li class="' + (i < si ? "done" : "") + '">' + (done ? '<a href="' + s[2] + '">' + inner + "</a>" : "<span" + (cur ? ' aria-current="step"' : "") + ">" + inner + "</span>") + "</li>";
  }).join("");

  /* ---------- pricing ---------- */
  function label(line) {
    var p = byId[line.product]; if (!p) return "";
    var out = [];
    (p.groups || []).forEach(function (g) { var c = g.choices.filter(function (x) { return x.id === (line.sel || {})[g.id]; })[0]; if (c && !line.addonOnly) out.push(g.label.replace(" (blank)", "") + ": " + c.label); });
    (line.addons || []).forEach(function (id) { var a = p.addons.filter(function (x) { return x.id === id; })[0]; if (a && !line.addonOnly) out.push("+ " + a.label); });
    return out.join(" · ");
  }
  function lineErr(line) {
    var p = byId[line.product]; if (!p) return "This product is no longer available.";
    if (line.addonOnly) return "";
    var miss = (p.groups || []).filter(function (g) { return g.required && !g.choices.some(function (c) { return c.id === (line.sel || {})[g.id]; }); });
    return miss.length ? "Choose " + miss.map(function (g) { return g.label.toLowerCase(); }).join(" and ") + " before checkout." : "";
  }
  function totals() {
    var lines = C.get(), sub = 0, n = 0;
    lines.forEach(function (l) { var u = C.unit(l); if (u != null) { sub += u * l.qty; n += l.qty; } });
    var ship = shipQuote(n);
    return { lines: lines, sub: sub, count: n, ship: ship, total: sub + (ship && !ship.quoted && ship.amount != null ? ship.amount : 0) };
  }
  function zoneFor(a) {
    var c = (a.country || "US").toUpperCase(), r = (a.region || "").toUpperCase(), z = (a.postal || "").replace(/\D/g, "");
    if (c === "US") {
      if (r === "AK" || X.akPrefix.some(function (p) { return z.indexOf(p) === 0; })) return "alaska";
      if (r === "HI" || X.hiPrefix.some(function (p) { return z.indexOf(p) === 0; }) || X.territory.indexOf(r) > -1) return "hawaii";
      return "continental_us";
    }
    return c === "CA" ? "canada" : "international";
  }
  function addrComplete() { var a = S.addr; return !!(S.contact.first && S.contact.last && a.line1 && a.city && a.region && a.postal && a.country); }
  function shipQuote(n) {
    if (S.method === "pickup") return { id: "pickup", label: SHIP.pickup.title, amount: 0, detail: SHIP.pickup.detail };
    if (S.method !== "shipping") return null;
    if (!addrComplete()) return { id: null, label: "Enter a shipping address", needs: true };
    var zid = zoneFor(S.addr), z = SHIP.zones.filter(function (x) { return x.id === zid; })[0] || { id: zid, label: zid, quoted: true };
    if (z.quoted || z.price == null) return { id: zid, label: z.label, quoted: true, detail: z.detail };
    return { id: zid, label: z.label, amount: z.price + z.perAdditional * Math.max(0, (n || 1) - 1), detail: z.detail, first: z.price, each: z.perAdditional };
  }

  /* ---------- summary panel ---------- */
  function summary(opts) {
    var t = totals(); opts = opts || {};
    var el = $("#ck-summary"); if (!el) return;
    var shipRow = !t.ship ? '<tr><td>Shipping</td><td class="muted">Next steps</td></tr>' :
      t.ship.needs ? '<tr><td>Shipping</td><td class="muted">Needs address</td></tr>' :
      t.ship.quoted ? "<tr><td>Shipping · " + esc(t.ship.label) + '</td><td class="muted">Quoted before payment</td></tr>' :
      "<tr><td>" + (t.ship.id === "pickup" ? "Pickup in Wasilla" : "Shipping · " + esc(t.ship.label)) + "</td><td>" + (t.ship.amount ? money(t.ship.amount) : "Free") + "</td></tr>";
    el.innerHTML = '<div class="bh"><svg class="i"><use href="#cart"/></svg>Order summary <span style="margin-left:auto;font:600 14px var(--body);text-transform:none">' + t.count + " item" + (t.count === 1 ? "" : "s") + (step !== "cart" && step !== "done" ? ' · <a href="checkout-cart.html" style="color:var(--cyan2);text-decoration:underline">Edit</a>' : "") + "</span></div>" +
      '<div class="bb">' + (opts.lines !== false ? '<ul class="mini">' + t.lines.map(function (l) {
        var u = C.unit(l); return '<li><img src="' + esc(l.img) + '" alt=""><span><b>' + esc(l.name) + "</b><small>" + esc(label(l)) + (l.design ? "<br>Design " + esc(l.design.id) + " R" + l.design.rev : "") + "</small><small>Qty " + l.qty + "</small></span><em>" + (u == null ? "—" : money(u * l.qty)) + "</em></li>";
      }).join("") + "</ul>" : "") +
      '<table class="spec price-tbl"><tbody><tr><td>Subtotal</td><td>' + money(t.sub) + "</td></tr>" + shipRow +
      '<tr><td>Sales tax (0%)</td><td>$0.00</td></tr></tbody></table>' +
      '<div class="ordertotal"><span>Order total</span><b>' + money(t.total) + "</b></div>" +
      (t.ship && t.ship.quoted ? '<p class="hint">Shipping to ' + esc(t.ship.label) + " is quoted and added before you pay.</p>" : "") +
      '<p class="hint">Prices from the catalog. The server recalculates every line and total when the order is placed.</p></div>';
  }

  /* ---------- 1. cart ---------- */
  function renderCart() {
    var host = $("#ck-main");
    if (preview === "loading") { host.innerHTML = '<div class="box"><div class="bb">' + new Array(4).join('<div class="skel" style="display:flex;gap:12px;padding:10px;margin-bottom:8px" aria-hidden="true"><i style="width:84px;aspect-ratio:1"></i><i style="flex:1;margin:10px"></i></div>') + "</div></div>"; $("#ck-summary").innerHTML = ""; return; }
    if (preview === "error") { host.innerHTML = '<div class="state err"><svg class="i"><use href="#alert"/></svg><h3>We couldn’t load your cart</h3><p>Check your connection. Your items are still saved.</p><a class="btn btn-ghost btn-sm" href="checkout-cart.html">Try again</a></div>'; $("#ck-summary").innerHTML = ""; return; }
    var lines = C.get();
    if (!lines.length) {
      host.innerHTML = '<div class="state"><svg class="i"><use href="#cart"/></svg><h3>Your cart is empty</h3><p>Find something in the shop or design your own gear.</p><div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center"><a class="btn btn-solid btn-sm" href="shop.html">Shop products</a><a class="btn btn-ghost btn-sm" href="design-studio.html">Design Studio</a><button class="btn btn-ghost btn-sm" type="button" id="ck-sample">Add sample items (mockup)</button></div></div>';
      if (LIVE && $("#ck-sample")) $("#ck-sample").remove();
      if ($("#ck-sample")) $("#ck-sample").onclick = function () {
        C.add({ product: "jersey-pro-sub", name: "Pro Sublimated Jersey", img: "img/store/p-jersey-pro.jpg", href: "product.html?id=jersey-pro-sub", sel: { size: "l", fit: "raglan" }, addons: ["num-name"], qty: 2, design: { id: "D-SAMPLE", rev: 1, summary: "Front Raven, Back Raven, Sleeves Cobalt, Collar Raven" } });
        C.add({ product: "upc-custom", name: "Ultimate Paw Covers", img: "img/store/p-upc.jpg", href: "paw-covers.html", sel: { fit: "unisex" }, addons: [], qty: 1 });
        C.add({ product: "hood-pullover", name: "Pullover Hoodie", img: "img/store/p-hoodie.jpg", href: "product.html?id=hood-pullover", sel: { size: "xl", color: "black" }, addons: ["emb-front"], qty: 1 });
        renderCart(); summary({ lines: false });
      };
      summary({ lines: false }); return;
    }
    var bad = lines.filter(lineErr).length;
    host.innerHTML = '<section class="box"><div class="bh"><svg class="i"><use href="#cart"/></svg>Your cart (' + C.count() + ')<button class="btn btn-ghost btn-sm" type="button" id="ck-clear" style="margin-left:auto;height:34px;font-size:14px"><svg class="i"><use href="#trash"/></svg> Clear cart</button></div><div class="bb"><ul class="cartlines">' +
      lines.map(function (l) {
        var u = C.unit(l), e = lineErr(l);
        return '<li class="' + (e ? "bad" : "") + '"><a href="' + esc(l.href || "#") + '" class="ci"><img src="' + esc(l.img) + '" alt=""></a><div class="cm"><b><a href="' + esc(l.href || "#") + '">' + esc(l.name) + "</a></b><small>" + esc(label(l)) + "</small>" + (l.design ? '<small class="did">Custom design ' + esc(l.design.id) + " · revision R" + l.design.rev + (l.design.summary ? " · " + esc(l.design.summary) : "") + "</small>" : "") + (e ? '<p class="err">' + esc(e) + "</p>" : "") + "</div>" +
          '<div class="qty" role="group" aria-label="Quantity for ' + esc(l.name) + '"><button type="button" data-dec="' + l.key + '" aria-label="Decrease">−</button><input value="' + l.qty + '" inputmode="numeric" data-q="' + l.key + '" aria-label="Quantity"><button type="button" data-inc="' + l.key + '" aria-label="Increase">+</button></div>' +
          '<div class="cp"><b>' + (u == null ? "—" : money(u * l.qty)) + "</b><small>" + (u == null ? "" : money(u) + " each") + '</small></div><button class="rowbtn" type="button" data-rm="' + l.key + '" aria-label="Remove ' + esc(l.name) + '"><svg class="i"><use href="#trash"/></svg></button></li>';
      }).join("") + '</ul><div class="cartfoot"><a class="btn btn-ghost btn-sm" href="shop.html"><svg class="i" style="transform:rotate(180deg)"><use href="#chevr"/></svg> Continue shopping</a>' +
      '<form class="promo" id="promo" novalidate><label class="sr" for="promo-code">Promo code</label><input class="field" id="promo-code" placeholder="Promo code" autocomplete="off"><button class="btn btn-ghost btn-sm" type="submit">Apply</button><p class="err" id="promo-msg" role="status"></p></form></div></div></section>' +
      (bad ? '<p class="formerr" role="alert">' + bad + " item" + (bad === 1 ? " needs" : "s need") + " attention before checkout.</p>" : "") +
      '<div class="ckbar"><span class="grow"></span><a class="btn btn-solid" href="checkout-info.html" id="ck-go"' + (bad ? ' aria-disabled="true"' : "") + '><svg class="i"><use href="#shield"/></svg> Proceed to checkout <svg class="i"><use href="#chevr"/></svg></a></div>';
    function upd(key, fn) { var ls = C.get(); ls.forEach(function (l) { if (l.key === key) fn(l); }); C.set(ls.filter(function (l) { return l.qty > 0; })); renderCart(); summary({ lines: false }); }
    $$("[data-inc]").forEach(function (b) { b.onclick = function () { upd(b.dataset.inc, function (l) { l.qty = Math.min(999, l.qty + 1); }); $('[data-inc="' + b.dataset.inc + '"]').focus(); }; });
    $$("[data-dec]").forEach(function (b) { b.onclick = function () { upd(b.dataset.dec, function (l) { l.qty = Math.max(1, l.qty - 1); }); var x = $('[data-dec="' + b.dataset.dec + '"]'); if (x) x.focus(); }; });
    $$("[data-q]").forEach(function (i) { i.onchange = function () { var v = parseInt(i.value, 10); upd(i.dataset.q, function (l) { l.qty = v >= 1 && v <= 999 ? v : l.qty; }); }; });
    $$("[data-rm]").forEach(function (b) { b.onclick = function () { upd(b.dataset.rm, function (l) { l.qty = 0; }); }; });
    $("#ck-clear").onclick = function () { if (confirm("Remove everything from your cart?")) { C.set([]); renderCart(); } };
    $("#promo").onsubmit = function (e) { e.preventDefault(); var v = $("#promo-code").value.trim(); $("#promo-msg").textContent = v ? "“" + v + "” isn’t a valid code. No promotions are running right now." : "Enter a code."; };
    var go = $("#ck-go"); go.onclick = function (e) { if (go.getAttribute("aria-disabled")) e.preventDefault(); };
    summary({ lines: false });
  }

  /* ---------- guards ---------- */
  function needCart() {
    if (C.get().length) return false;
    $("#ck-main").innerHTML = '<div class="state"><svg class="i"><use href="#cart"/></svg><h3>Your cart is empty</h3><p>Add something before checking out.</p><a class="btn btn-solid btn-sm" href="checkout-cart.html">Back to cart</a></div>';
    summary({ lines: false }); return true;
  }

  /* ---------- 2. information ---------- */
  function field(id, lbl, val, attrs, req, half) {
    return '<div class="frow' + (half ? "" : "") + '"><label for="' + id + '">' + lbl + (req ? ' <span aria-hidden="true" class="req">*</span>' : ' <small>(optional)</small>') + '</label><input class="field" id="' + id + '" value="' + esc(val) + '" ' + (attrs || "") + (req ? ' aria-required="true"' : "") + ' aria-describedby="' + id + '-e"><p class="err" id="' + id + '-e"></p></div>';
  }
  function regionOptions() { var list = X.regions[S.addr.country] || []; return '<option value="">Choose…</option>' + list.map(function (r) { return '<option value="' + r.id + '"' + (r.id === S.addr.region ? " selected" : "") + ">" + esc(r.label) + "</option>"; }).join(""); }
  var prefilled = false;
  function renderInfo() {
    if (needCart()) return;
    if (LIVE && !prefilled && LV.session() && !S.contact.email) {
      prefilled = true;
      LV.req("GET", "/api/store/account").then(function (acc) {
        var parts = (acc.full_name || "").split(" ");
        S.contact.email = acc.email; S.contact.first = S.contact.first || parts[0] || ""; S.contact.last = S.contact.last || parts.slice(1).join(" ");
        S.contact.phone = S.contact.phone || acc.phone || "";
        var ad = acc.address || {};
        if (ad.line1) S.addr = { company: acc.company || "", line1: ad.line1, line2: ad.line2 || "", city: ad.city || "", region: ad.region || "", postal: ad.postal || "", country: ad.country || "US" };
        save(); renderInfo();
      }, function () { });
    }
    var c = S.contact, a = S.addr;
    $("#ck-main").innerHTML = '<form novalidate id="info"><section class="box"><div class="bh"><svg class="i"><use href="#user"/></svg>Contact</div><div class="bb">' +
      '<div class="seg" role="group" aria-label="Checkout as" style="margin-bottom:14px"><button type="button" aria-pressed="true">Check out as guest</button><a class="segl" href="portal-login.html?next=checkout-info.html">Sign in</a></div>' +
      '<div class="two">' + field("f-email", "Email", c.email, 'type="email" autocomplete="email"', 1) + field("f-phone", "Phone", c.phone, 'type="tel" autocomplete="tel"', S.pickupOnly) + "</div>" +
      '<label class="consent"><input type="checkbox" id="f-account"' + (c.account ? " checked" : "") + "> Create an account after checkout to track orders and save designs</label>" +
      '<label class="consent"><input type="checkbox" id="f-marketing"' + (c.marketing ? " checked" : "") + "> Email me about new products and offers (optional — order updates are sent either way)</label></div></section>" +
      '<section class="box"><div class="bh"><svg class="i"><use href="#truck"/></svg>Shipping address<label class="consent" style="margin:0 0 0 auto;font:500 14px var(--body);text-transform:none"><input type="checkbox" id="f-pickupOnly"' + (S.pickupOnly ? " checked" : "") + "> I’ll pick up in Wasilla</label></div><div class=\"bb\">" +
      '<div class="two">' + field("f-first", "First name", c.first, 'autocomplete="given-name"', 1) + field("f-last", "Last name", c.last, 'autocomplete="family-name"', 1) + "</div>" +
      '<fieldset id="addrset"' + (S.pickupOnly ? " disabled hidden" : "") + ' style="border:0;margin:0;padding:0"><legend class="sr">Address</legend>' + field("f-company", "Company", a.company, 'autocomplete="organization"', 0) +
      '<div class="two">' + field("f-line1", "Address", a.line1, 'autocomplete="address-line1"', 1) + field("f-line2", "Apt, suite, etc.", a.line2, 'autocomplete="address-line2"', 0) + "</div>" +
      '<div class="three">' + field("f-city", "City", a.city, 'autocomplete="address-level2"', 1) +
      '<div class="frow"><label for="f-region">' + (a.country === "CA" ? "Province" : "State") + ' <span aria-hidden="true" class="req">*</span></label><select class="field" id="f-region" autocomplete="address-level1" aria-describedby="f-region-e">' + regionOptions() + '</select><p class="err" id="f-region-e"></p></div>' +
      field("f-postal", a.country === "CA" ? "Postal code" : "ZIP code", a.postal, 'autocomplete="postal-code"', 1) + "</div>" +
      '<div class="frow" style="max-width:320px"><label for="f-country">Country</label><select class="field" id="f-country" autocomplete="country"><option value="US"' + (a.country === "US" ? " selected" : "") + '>United States</option><option value="CA"' + (a.country === "CA" ? " selected" : "") + ">Canada</option></select></div></fieldset>" +
      '<label class="consent"><input type="checkbox" id="f-billingSame"' + (S.billingSame ? " checked" : "") + "> Billing address is the same as shipping</label>" +
      '<p class="hint">Billing details are collected by the payment provider once card payments are turned on.</p></div></section>' +
      '<p class="formerr" id="info-err" role="alert"></p><div class="ckbar"><a class="btn btn-ghost" href="checkout-cart.html"><svg class="i" style="transform:rotate(180deg)"><use href="#chevr"/></svg> Return to cart</a><span class="grow"></span><button class="btn btn-solid" type="submit">Continue to shipping <svg class="i"><use href="#chevr"/></svg></button></div></form>';
    var f = $("#info");
    function pull() {
      S.contact = { email: $("#f-email").value.trim(), first: $("#f-first").value.trim(), last: $("#f-last").value.trim(), phone: $("#f-phone").value.trim(), marketing: $("#f-marketing").checked, account: $("#f-account").checked };
      S.addr = { company: $("#f-company").value.trim(), line1: $("#f-line1").value.trim(), line2: $("#f-line2").value.trim(), city: $("#f-city").value.trim(), region: $("#f-region").value, postal: $("#f-postal").value.trim().toUpperCase(), country: $("#f-country").value };
      S.billingSame = $("#f-billingSame").checked; save(); summary();
    }
    f.addEventListener("input", pull); f.addEventListener("change", pull);
    $("#f-country").onchange = function () { S.addr.country = this.value; S.addr.region = ""; save(); renderInfo(); $("#f-country").focus(); };
    $("#f-pickupOnly").onchange = function () { pull(); S.pickupOnly = this.checked; if (S.pickupOnly) S.method = "pickup"; save(); renderInfo(); $("#f-pickupOnly").focus(); };
    f.onsubmit = function (e) {
      e.preventDefault(); pull();
      var errs = {};
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(S.contact.email)) errs.email = "Enter a valid email address.";
      var digits = S.contact.phone.replace(/\D/g, "");
      if (S.contact.phone && digits.length < 10) errs.phone = "Enter a 10-digit phone number.";
      if (S.pickupOnly && !S.contact.phone) errs.phone = "We need a phone number to arrange pickup.";
      if (!S.contact.first) errs.first = "Required."; if (!S.contact.last) errs.last = "Required.";
      if (!S.pickupOnly) {
        if (!S.addr.line1) errs.line1 = "Required."; if (!S.addr.city) errs.city = "Required."; if (!S.addr.region) errs.region = "Choose one.";
        if (S.addr.country === "US" && !/^\d{5}(-\d{4})?$/.test(S.addr.postal)) errs.postal = "Enter a 5-digit ZIP.";
        if (S.addr.country === "CA" && !/^[A-Z]\d[A-Z] ?\d[A-Z]\d$/.test(S.addr.postal)) errs.postal = "Use the format A1A 1A1.";
        if (S.addr.country === "US" && S.addr.region === "AK" && /^\d{5}/.test(S.addr.postal) && !/^99[5-9]/.test(S.addr.postal)) errs.postal = "That ZIP isn’t an Alaska ZIP.";
      }
      $$(".err", f).forEach(function (x) { x.textContent = ""; }); $$(".bad", f).forEach(function (x) { x.classList.remove("bad"); });
      var keys = Object.keys(errs);
      keys.forEach(function (k) { $("#f-" + k + "-e").textContent = errs[k]; $("#f-" + k).classList.add("bad"); $("#f-" + k).setAttribute("aria-invalid", "true"); });
      if (keys.length) { $("#info-err").textContent = "Check the highlighted fields."; $("#f-" + keys[0]).focus(); return; }
      if (!S.method) S.method = S.pickupOnly ? "pickup" : "shipping";
      if (S.pickupOnly) S.method = "pickup";
      save(); location.href = "checkout-shipping.html";
    };
    summary();
  }

  /* ---------- 3. shipping ---------- */
  function infoReady() { return S.contact.email && S.contact.first && S.contact.last && (S.pickupOnly || addrComplete()); }
  function renderShipping() {
    if (needCart()) return;
    if (!infoReady()) { $("#ck-main").innerHTML = '<div class="state"><svg class="i"><use href="#user"/></svg><h3>Contact details needed</h3><p>Fill in your contact and address first.</p><a class="btn btn-solid btn-sm" href="checkout-info.html">Go to information</a></div>'; summary(); return; }
    var host = $("#ck-main");
    host.innerHTML = '<section class="box"><div class="bh"><svg class="i"><use href="#truck"/></svg>Delivery method</div><div class="bb" id="rates" aria-busy="true"><div class="state" style="padding:26px"><div class="spinner" aria-hidden="true"></div><p>Getting delivery options…</p></div></div></section>';
    setTimeout(function () {
      var box = $("#rates"); box.removeAttribute("aria-busy");
      if (preview === "error") { box.innerHTML = '<div class="state err" style="padding:26px"><svg class="i"><use href="#alert"/></svg><h3>Couldn’t get shipping rates</h3><p>You can still choose pickup, or try again.</p><a class="btn btn-ghost btn-sm" href="checkout-shipping.html">Try again</a></div>'; summary(); return; }
      var n = C.count(), opts = [];
      opts.push({ id: "pickup", title: SHIP.pickup.title, price: "Free", detail: SHIP.pickup.line1 + ", " + SHIP.pickup.city + " " + SHIP.pickup.region + " " + SHIP.pickup.postal + ". " + SHIP.pickup.hours });
      if (!S.pickupOnly) {
        var save0 = S.method; S.method = "shipping"; var q = shipQuote(n); S.method = save0;
        opts.push({ id: "shipping", title: "Ship to " + esc(S.addr.city) + ", " + esc(S.addr.region), price: q.quoted ? "Quoted" : money(q.amount),
          detail: (q.quoted ? q.detail : esc(q.label) + " flat rate: " + money(q.first) + " first item + " + money(q.each) + " each additional (" + n + " items). " + q.detail) });
      }
      if (!opts.some(function (o) { return o.id === S.method; })) S.method = opts[opts.length - 1].id;
      box.innerHTML = '<fieldset class="rates"><legend class="sr">Choose a delivery method</legend>' + opts.map(function (o) {
        return '<label class="rate"><input type="radio" name="dm" value="' + o.id + '"' + (S.method === o.id ? " checked" : "") + '><span class="rb"><span class="rt"><svg class="i"><use href="#' + (o.id === "pickup" ? "pin" : "truck") + '"/></svg>' + o.title + '</span><b>' + o.price + '</b><small>' + o.detail + "</small></span></label>";
      }).join("") + "</fieldset>" +
        '<div class="two" style="margin-top:12px"><div class="card"><h3 style="font-size:17px"><svg class="i"><use href="#gear"/></svg>Production time</h3><p>Custom and made-to-order items are built after you order. We confirm the production date with your order.</p></div>' +
        '<div class="card"><h3 style="font-size:17px"><svg class="i"><use href="#truck"/></svg>Transit time</h3><p>Starts after production. Flat zone rates for now; carrier delivery estimates come when a carrier is connected.</p></div></div>' +
        '<div class="frow" style="margin-top:12px"><label for="f-note">Order note <small>(optional)</small></label><textarea class="field" id="f-note" rows="2" maxlength="2000" style="height:auto;padding:10px 12px">' + esc(S.note) + "</textarea></div>";
      $$('input[name="dm"]').forEach(function (r) { r.onchange = function () { S.method = r.value; save(); summary(); }; });
      $("#f-note").oninput = function () { S.note = this.value; save(); };
      save(); summary();
    }, preview === "loading" ? 1e9 : reduce ? 0 : 500);
    host.insertAdjacentHTML("beforeend", '<div class="box" style="margin-top:14px"><div class="bb shipto"><b>Contact</b><span>' + esc(S.contact.email) + '</span><a href="checkout-info.html">Change</a>' + (S.pickupOnly ? "" : "<b>Ship to</b><span>" + esc([S.addr.line1, S.addr.line2, S.addr.city, S.addr.region, S.addr.postal].filter(Boolean).join(", ")) + '</span><a href="checkout-info.html">Change</a>') + "</div></div>" +
      '<div class="ckbar"><a class="btn btn-ghost" href="checkout-info.html"><svg class="i" style="transform:rotate(180deg)"><use href="#chevr"/></svg> Back: information</a><span class="grow"></span><a class="btn btn-solid" href="checkout-payment.html">Continue to payment &amp; review <svg class="i"><use href="#chevr"/></svg></a></div>');
    summary();
  }

  /* ---------- 4. payment & review ---------- */
  function uuid() { return (crypto.randomUUID ? crypto.randomUUID() : "k-" + Date.now() + Math.random()).toString(); }
  function renderPayment() {
    if (needCart()) return;
    if (!infoReady() || !S.method) { location.href = infoReady() ? "checkout-shipping.html" : "checkout-info.html"; return; }
    var t = totals(), gw = SHIP.checkout && SHIP.checkout.paymentGateway;
    if (LIVE && LV.session() && PAY === undefined) {
      PAY = null; // loading
      LV.req("GET", "/api/payments/config").then(function (c) { PAY = c && c.enabled ? c : false; renderPayment(); }, function () { PAY = false; renderPayment(); });
      return;
    }
    var card = !!(LIVE && PAY && !(t.ship && t.ship.quoted));
    gw = gw || card;
    $("#ck-main").innerHTML = '<section class="box"><div class="bh"><svg class="i"><use href="#lockic"/></svg>Payment' + (card ? '<span style="margin-left:auto;font:500 13px var(--body);text-transform:none;color:var(--muted)">Secured by Stripe</span>' : "") + '</div><div class="bb">' +
      (card && PAY.mode === "test" ? '<div class="paynote" style="margin-bottom:12px;border-color:#a8792a;background:rgba(242,170,31,.08)"><svg class="i" style="color:#f2b84b"><use href="#alert"/></svg><div><b>Test mode. No real charges.</b><p>Use card 4242 4242 4242 4242, any future date, any CVC and any ZIP.</p></div></div>' : "") +
      (gw ? '<div id="pay-fields" style="min-height:120px"><div class="state" style="padding:20px"><div class="spinner" aria-hidden="true"></div><p>Loading secure card fields…</p></div></div><p class="hint">Card details go straight to Stripe. Hoodoo AK never sees or stores card numbers or security codes.</p>' :
        '<div class="paynote"><svg class="i"><use href="#alert"/></svg><div><b>Online card payment isn’t turned on yet.</b><p>Place your order now and we’ll confirm the total' + (t.ship && t.ship.quoted ? " (including shipping)" : "") + " and send payment instructions" + (S.method === "pickup" ? ", or you can pay at pickup" : "") + ".</p></div></div>" +
        '<p class="hint">When a provider is connected, its secure card fields appear here. Hoodoo AK never sees or stores card numbers or security codes.</p>') +
      "</div></section>" +
      '<section class="box"><div class="bh"><svg class="i"><use href="#file"/></svg>Review your order</div><div class="bb"><table class="spec"><tbody>' +
      '<tr><th scope="row">Contact</th><td>' + esc(S.contact.first + " " + S.contact.last) + "<br>" + esc(S.contact.email) + (S.contact.phone ? "<br>" + esc(S.contact.phone) : "") + ' <a class="lnk" href="checkout-info.html">Change</a></td></tr>' +
      '<tr><th scope="row">Delivery</th><td>' + (S.method === "pickup" ? esc(SHIP.pickup.title) + " — " + esc(SHIP.pickup.hours) : esc([S.addr.company, S.addr.line1, S.addr.line2, S.addr.city + ", " + S.addr.region + " " + S.addr.postal, S.addr.country].filter(Boolean).join(", ")) + "<br>" + esc(t.ship.label) + (t.ship.quoted ? " (quoted)" : " " + money(t.ship.amount))) + ' <a class="lnk" href="checkout-shipping.html">Change</a></td></tr>' +
      (S.note ? '<tr><th scope="row">Note</th><td>' + esc(S.note) + "</td></tr>" : "") +
      '<tr><th scope="row">Items</th><td>' + t.lines.map(function (l) { return l.qty + " × " + esc(l.name) + (l.design ? " (design " + esc(l.design.id) + " R" + l.design.rev + ")" : ""); }).join("<br>") + ' <a class="lnk" href="checkout-cart.html">Edit</a></td></tr></tbody></table>' +
      '<label class="consent"><input type="checkbox" id="f-terms"' + (S.terms ? " checked" : "") + ' aria-describedby="f-terms-e"> I agree to the <a class="lnk" href="#" onclick="return false">terms of sale</a> <span class="ph-tag">Terms page needed</span> and confirm my custom designs and sizes are correct.</label><p class="err" id="f-terms-e"></p></div></section>' +
      '<p class="formerr" id="pay-err" role="alert"></p><div class="ckbar"><a class="btn btn-ghost" href="checkout-shipping.html"><svg class="i" style="transform:rotate(180deg)"><use href="#chevr"/></svg> Back: shipping</a><span class="grow"></span><button class="btn btn-solid" type="button" id="place"><svg class="i"><use href="#lockic"/></svg> Place order · ' + money(t.total) + "</button></div>";
    $("#f-terms").onchange = function () { S.terms = this.checked; $("#f-terms-e").textContent = ""; save(); };
    if (card) mountCard(t.total);
    if (LIVE && !LV.session()) {
      $("#place").outerHTML = '<a class="btn btn-solid" href="portal-login.html?next=checkout-payment.html"><svg class="i"><use href="#user"/></svg> Sign in to place your order</a>';
      $("#pay-err").innerHTML = 'Orders are placed from your Hoodoo AK account. No account yet? <a class="lnk" href="contact.html?topic=order">Contact us</a> and we’ll set one up.';
      summary(); return;
    }
    if (LIVE) {
      var needM = C.get().filter(function (l) { var pr = byId[l.product]; return pr && pr.measurements; });
      if (needM.length) {
        var plc = $("#place"); plc.setAttribute("aria-disabled", "true"); plc.disabled = true;
        $("#pay-err").textContent = "Checking your measurements…";
        LV.req("GET", "/api/store/account").then(function (a) {
          if (a.measurements_complete) { plc.disabled = false; plc.removeAttribute("aria-disabled"); $("#pay-err").textContent = ""; return; }
          $("#pay-err").innerHTML = esc(needM.map(function (l) { return l.name; }).join(", ")) + ' is made to your measurements. <a class="lnk" href="measure-suit.html?next=checkout-payment.html">Add your body measurements</a> to place this order.';
        }, function (x) { $("#pay-err").textContent = x.message; });
      }
    }
    var busy = false;
    $("#place").onclick = function () {
      if (busy) return;
      if (!S.terms) { $("#f-terms-e").textContent = "Please agree to the terms to place your order."; $("#f-terms").focus(); return; }
      var bad = C.get().filter(lineErr); if (bad.length) { $("#pay-err").textContent = "Some cart items need attention."; return; }
      busy = true; var btn = this; btn.setAttribute("aria-disabled", "true"); btn.innerHTML = '<span class="spinner" style="width:20px;height:20px;border-width:3px;margin:0" aria-hidden="true"></span> Placing order…';
      S.idem = S.idem || (LV ? LV.uuid() : uuid()); save();   // same key on retry → server returns the same order
      if (LIVE && card) { placeAndPay(btn, function () { busy = false; }); return; }
      if (LIVE) { placeLive(btn, function () { busy = false; }); return; }
      setTimeout(function () {
        if (preview === "fail") { busy = false; btn.removeAttribute("aria-disabled"); btn.innerHTML = "Try again"; $("#pay-err").textContent = "We couldn’t place your order. Nothing was charged. Please try again."; return; }
        var t2 = totals(), prior = (function () { try { return JSON.parse(localStorage.getItem("hak-orders") || "[]"); } catch (e) { return []; } })();
        var existing = prior.filter(function (o) { return o.idem === S.idem; })[0];
        var order = existing || { id: S.idem, number: "HAK-" + S.idem.replace(/-/g, "").slice(0, 8).toUpperCase(), idem: S.idem, status: "submitted", payment: "awaiting", created: new Date().toISOString(), contact: S.contact, method: S.method, addr: S.method === "pickup" ? null : S.addr, ship: t2.ship, sub: t2.sub, total: t2.total, note: S.note,
          lines: t2.lines.map(function (l) { return { product: l.product, sel: l.sel, addons: l.addons, addonOnly: !!l.addonOnly, name: l.name, img: l.img, qty: l.qty, unit: C.unit(l), label: label(l), design: l.design || null }; }) };
        if (!existing) { prior.unshift(order); try { localStorage.setItem("hak-orders", JSON.stringify(prior.slice(0, 20))); } catch (e) { } }
        C.set([]); S.lastOrder = order.id; delete S.idem; S.terms = false; save();
        location.href = "checkout-confirmation.html?order=" + encodeURIComponent(order.id);
      }, reduce ? 50 : 900);
    };
    summary();
  }

  /* ---------- card payment (Stripe Payment Element) ---------- */
  var PAY, stripe = null, elements = null, cardReady = false;
  function loadStripeJs() {
    if (window.Stripe) return Promise.resolve(window.Stripe);
    return new Promise(function (ok, no) {
      var s = document.createElement("script"); s.src = "https://js.stripe.com/v3/"; s.async = true;
      s.onload = function () { ok(window.Stripe); }; s.onerror = function () { no(new Error("Couldn’t load the secure card form. Check your connection and try again.")); };
      document.head.appendChild(s);
    });
  }
  function mountCard(total) {
    var host = $("#pay-fields"); cardReady = false;
    loadStripeJs().then(function (Stripe) {
      stripe = stripe || Stripe(PAY.publishable_key);
      elements = stripe.elements({ mode: "payment", amount: Math.round(total * 100), currency: "usd", paymentMethodTypes: ["card"],
        appearance: { theme: "night", variables: { colorPrimary: "#32B0D5", colorBackground: "#0f1a26", fontFamily: "system-ui, sans-serif", borderRadius: "6px" } } });
      host.innerHTML = "";
      var pe = elements.create("payment", { layout: "tabs", fields: { billingDetails: { name: "auto", email: "never" } } });
      pe.on("ready", function () { cardReady = true; });
      pe.mount(host);
    }, function (e) { host.innerHTML = '<p class="err">' + esc(e.message) + "</p>"; });
  }
  function orderBody() {
    var lines = C.get().filter(function (l) { return !l.addonOnly; }).map(function (l) {
      var cfg = { option_selections: l.sel || {}, addon_ids: l.addons || [] };
      if (l.design) cfg.design = l.design;
      return { product_slug: l.product, quantity: l.qty, configuration: cfg };
    });
    var a = S.addr, c = S.contact;
    var contactNote = "Contact: " + [c.first + " " + c.last, c.email, c.phone].filter(Boolean).join(" · ");
    var designs = C.get().filter(function (l) { return l.design; }).map(function (l) { return "Design " + l.design.id + " R" + l.design.rev + ": " + (l.design.summary || ""); });
    return {
      lines: lines,
      customer_note: [S.note, contactNote].concat(designs).filter(Boolean).join("\n").slice(0, 2000),
      fulfillment: S.method === "pickup" ? { method: "pickup", phone: c.phone || null } :
        { method: "shipping", name: (c.first + " " + c.last).trim(), line1: a.line1, line2: a.line2 || null, city: a.city, region: a.region, postal: a.postal, country: a.country, phone: c.phone || null }
    };
  }
  function finishOrder(o) {
    var order = LV.mapOrder(o); order.contact = S.contact; order.idem = S.idem;
    if (order.method === "shipping" && !order.addr) order.addr = S.addr;
    var prior = (function () { try { return JSON.parse(localStorage.getItem("hak-orders") || "[]"); } catch (e) { return []; } })();
    prior = prior.filter(function (x) { return x.id !== order.id; }); prior.unshift(order);
    try { localStorage.setItem("hak-orders", JSON.stringify(prior.slice(0, 20))); } catch (e) { }
    C.set([]); S.lastOrder = order.id; delete S.idem; S.terms = false; save();
    location.href = "checkout-confirmation.html?order=" + encodeURIComponent(order.id);
  }
  function placeAndPay(btn, unbusy) {
    var fail = function (msg, charged) { unbusy(); btn.removeAttribute("aria-disabled"); btn.innerHTML = '<svg class="i"><use href="#refresh"/></svg> Try again'; $("#pay-err").textContent = msg + (charged ? "" : " Your card was not charged."); };
    if (!stripe || !elements || !cardReady) { fail("The card form is still loading."); return; }
    btn.innerHTML = '<span class="spinner" style="width:20px;height:20px;border-width:3px;margin:0" aria-hidden="true"></span> Processing payment…';
    elements.submit().then(function (r) {
      if (r.error) throw { message: r.error.message, card: true };
      // Same Idempotency-Key on retry: the server returns the same order instead of making a second one.
      return LV.req("POST", "/api/orders", orderBody(), { headers: { "Idempotency-Key": S.idem } });
    }).then(function (o) {
      if (o.payment_status === "paid") return o;
      return LV.req("POST", "/api/orders/" + o.id + "/pay").then(function (p) {
        return stripe.confirmPayment({ elements: elements, clientSecret: p.client_secret, redirect: "if_required",
          confirmParams: { return_url: location.origin + "/checkout-confirmation.html?order=" + encodeURIComponent(o.id) + "&verify=1" } });
      }).then(function (res) {
        if (res.error) throw { message: res.error.message, card: true };
        return LV.req("POST", "/api/orders/" + o.id + "/pay/verify");
      }).then(function (o2) {
        if (o2.payment_status === "paid" || o2.payment_status === "processing") return o2;
        throw { message: "Stripe didn’t confirm the payment." };
      }, function (e) { if (e && e.message && /already paid/i.test(e.message)) return LV.req("POST", "/api/orders/" + o.id + "/pay/verify"); throw e; });
    }).then(finishOrder, function (e) {
      if (e && e.status === 401) { location.href = "portal-login.html?next=checkout-payment.html"; return; }
      fail((e && e.message) || "We couldn’t take the payment.");
    });
  }

  function placeLive(btn, unbusy) {
    var t2 = totals();
    var lines = C.get().filter(function (l) { return !l.addonOnly; }).map(function (l) {
      var cfg = { option_selections: l.sel || {}, addon_ids: l.addons || [] };
      if (l.design) cfg.design = l.design;
      return { product_slug: l.product, quantity: l.qty, configuration: cfg };
    });
    var a = S.addr, c = S.contact;
    var contactNote = "Contact: " + [c.first + " " + c.last, c.email, c.phone].filter(Boolean).join(" · ");
    var designs = C.get().filter(function (l) { return l.design; }).map(function (l) { return "Design " + l.design.id + " R" + l.design.rev + ": " + (l.design.summary || ""); });
    var body = {
      lines: lines,
      customer_note: [S.note, contactNote].concat(designs).filter(Boolean).join("\n").slice(0, 2000),
      fulfillment: S.method === "pickup" ? { method: "pickup", phone: c.phone || null } :
        { method: "shipping", name: (c.first + " " + c.last).trim(), line1: a.line1, line2: a.line2 || null, city: a.city, region: a.region, postal: a.postal, country: a.country, phone: c.phone || null }
    };
    var fail = function (msg) { unbusy(); btn.removeAttribute("aria-disabled"); btn.innerHTML = '<svg class="i"><use href="#refresh"/></svg> Try again'; $("#pay-err").textContent = msg + " Nothing was charged."; };
    LV.req("POST", "/api/orders", body, { headers: { "Idempotency-Key": S.idem } }).then(function (o) {
      var order = LV.mapOrder(o); order.contact = S.contact; order.idem = S.idem;
      if (order.method === "shipping" && !order.addr) order.addr = S.addr;
      var prior = (function () { try { return JSON.parse(localStorage.getItem("hak-orders") || "[]"); } catch (e) { return []; } })();
      prior = prior.filter(function (x) { return x.id !== order.id; }); prior.unshift(order);
      try { localStorage.setItem("hak-orders", JSON.stringify(prior.slice(0, 20))); } catch (e) { }
      C.set([]); S.lastOrder = order.id; delete S.idem; S.terms = false; save();
      location.href = "checkout-confirmation.html?order=" + encodeURIComponent(order.id);
    }, function (e) {
      if (e.status === 401) { location.href = "portal-login.html?next=checkout-payment.html"; return; }
      fail(e.message || "We couldn’t place your order.");
    });
  }

  /* ---------- 5. confirmation ---------- */
  function renderDone() {
    var qs = new URLSearchParams(location.search), id = qs.get("order") || S.lastOrder;
    if (LIVE && id && qs.get("verify") && LV.session()) {
      $("#ck-main").innerHTML = '<div class="state"><div class="spinner" aria-hidden="true"></div><p>Confirming your payment…</p></div>';
      LV.req("POST", "/api/orders/" + encodeURIComponent(id) + "/pay/verify").then(function (o) {
        if (o.payment_status === "paid" || o.payment_status === "processing") { S.idem = S.idem || "x"; finishOrder(o); return; }
        $("#ck-main").innerHTML = '<div class="state err"><svg class="i"><use href="#alert"/></svg><h3>Payment not completed</h3><p>Your card was not charged. You can try again from checkout.</p><a class="btn btn-solid btn-sm" href="checkout-payment.html">Back to payment</a></div>';
      }, function (e) { $("#ck-main").innerHTML = '<div class="state err"><svg class="i"><use href="#alert"/></svg><h3>We couldn’t confirm the payment</h3><p>' + esc(e.message) + '</p><a class="btn btn-ghost btn-sm" href="portal-orders.html">My orders</a></div>'; });
      $("#ck-summary").innerHTML = ""; return;
    }
    var orders = (function () { try { return JSON.parse(localStorage.getItem("hak-orders") || "[]"); } catch (e) { return []; } })();
    var o = orders.filter(function (x) { return x.id === id; })[0];
    if (!o) { $("#ck-main").innerHTML = '<div class="state"><svg class="i"><use href="#file"/></svg><h3>No order to show</h3><p>We couldn’t find that order in this browser. Signed-in customers can see every order in their account.</p><a class="btn btn-ghost btn-sm" href="portal.html">My account</a> <a class="btn btn-solid btn-sm" href="shop.html">Shop</a></div>'; $("#ck-summary").innerHTML = ""; return; }
    var d = new Date(o.created);
    $("#ck-main").innerHTML = '<section class="box"><div class="bb conf"><svg class="i big"><use href="#badge"/></svg><div><h2>Order received</h2><p>Thanks, ' + esc(o.contact.first) + '. Your order is in' + (o.payment === "paid" ? " and paid. We’ll confirm the production date." : ". We’ll review it and confirm the total and production date.") + '</p></div></div>' +
      '<div class="bb"><div class="facts"><div><small>Order number</small><b>' + esc(o.number) + '</b></div><div><small>Order date</small><b>' + d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) + '</b></div><div><small>Status</small><b>' + (o.payment === "paid" ? "Paid by card" + (o.paymentMode === "test" ? " (test)" : "") : o.payment === "processing" ? "Payment processing" : "Submitted · payment pending") + '</b></div><div><small>' + (o.method === "pickup" ? "Pickup" : "Delivery") + "</small><b>" + (o.method === "pickup" ? "Wasilla — we’ll call to schedule" : "Date confirmed after production") + "</b></div></div>" +
      '<div class="paynote" style="margin-top:12px"><svg class="i"><use href="#mail"/></svg><div><b>' + ((D.mail && LIVE) ? "Confirmation email on its way." : "No email has been sent.") + "</b><p>" + ((D.mail && LIVE) ? "We’ve emailed a copy of this order to " + esc(o.contact.email) + "." : "Order emails aren’t connected yet. Print or save this page for your records; we’ll contact you at " + esc(o.contact.email) + ".") + "</p></div></div>" +
      '<h3 class="sl" style="font-size:22px;margin:18px 0 10px">What’s next</h3><ol class="track"><li class="on"><svg class="i"><use href="#badge"/></svg>Order received</li><li' + (o.payment === "paid" ? ' class="on"' : "") + '><svg class="i"><use href="#file"/></svg>' + (o.payment === "paid" ? "Paid" : "Total &amp; payment confirmed") + '</li><li><svg class="i"><use href="#gear"/></svg>In production</li><li><svg class="i"><use href="#award"/></svg>Quality check</li><li><svg class="i"><use href="#' + (o.method === "pickup" ? "pin" : "truck") + '"/></svg>' + (o.method === "pickup" ? "Ready for pickup" : "Shipped") + "</li></ol>" +
      '<div class="ckbar" style="margin-top:16px"><a class="btn btn-solid" href="shop.html"><svg class="i"><use href="#cart"/></svg> Continue shopping</a><a class="btn btn-ghost" href="portal-orders.html"><svg class="i"><use href="#user"/></svg> Track in my account</a><button class="btn btn-ghost" type="button" onclick="window.print()"><svg class="i"><use href="#download"/></svg> Print receipt</button></div></div></section>';
    $("#ck-summary").innerHTML = '<div class="bh"><svg class="i"><use href="#cart"/></svg>Order summary</div><div class="bb"><ul class="mini">' + o.lines.map(function (l) { return '<li><img src="' + esc(l.img) + '" alt=""><span><b>' + esc(l.name) + "</b><small>" + esc(l.label) + (l.design ? "<br>Design " + esc(l.design.id) + " R" + l.design.rev : "") + "</small><small>Qty " + l.qty + "</small></span><em>" + money(l.unit * l.qty) + "</em></li>"; }).join("") + '</ul><table class="spec price-tbl"><tbody><tr><td>Subtotal</td><td>' + money(o.sub) + "</td></tr><tr><td>" + esc(o.method === "pickup" ? "Pickup" : "Shipping · " + o.ship.label) + "</td><td>" + (o.method === "pickup" ? "Free" : o.ship.quoted ? "Quoted" : money(o.ship.amount)) + '</td></tr><tr><td>Sales tax (0%)</td><td>$0.00</td></tr></tbody></table><div class="ordertotal"><span>Total</span><b>' + money(o.total) + "</b></div>" + (o.payment === "paid" ? '<p class="hint">Paid ' + money(o.amountPaid || o.total) + " by card" + (o.paymentMode === "test" ? " in Stripe test mode (no real charge)" : "") + ".</p>" : "") + "</div>";
  }

  ({ cart: renderCart, info: renderInfo, shipping: renderShipping, payment: renderPayment, done: renderDone })[step]();
})();
