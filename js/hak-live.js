/* Hoodoo AK storefront: live API helpers. Loaded only on the live site (window.HAK_LIVE = true).
   Uses the shared token storage in js/api.js (HoodooApi) so the old and new pages share one sign-in. */
(function () {
  if (!window.HAK_LIVE) return;
  var A = window.HoodooApi;
  var ME_KEY = "hak-live-me";
  function token() { return A ? A.getToken() : null; }
  function headers(extra) {
    var h = extra || {};
    var t = token(); if (t) h.Authorization = "Bearer " + t;
    return h;
  }
  function detail(j, r) {
    if (j && typeof j.detail === "string") return j.detail;
    if (j && Array.isArray(j.detail) && j.detail[0] && j.detail[0].msg) return j.detail[0].msg.replace(/^Value error, /, "");
    return r.status === 429 ? "Too many requests. Please wait a few minutes and try again." : "Something went wrong (" + r.status + "). Please try again.";
  }
  function req(method, path, body, opts) {
    opts = opts || {};
    var h = headers(opts.headers || {});
    var init = { method: method, headers: h, credentials: "same-origin" };
    if (body instanceof FormData) init.body = body;
    else if (body !== undefined) { h["Content-Type"] = "application/json"; init.body = JSON.stringify(body); }
    return fetch(path, init).then(function (r) {
      return r.text().then(function (t) {
        var j = null; try { j = t ? JSON.parse(t) : null; } catch (e) { j = null; }
        if (!r.ok) { var e = new Error(detail(j, r)); e.status = r.status; throw e; }
        return j;
      });
    }, function () { var e = new Error("Can’t reach Hoodoo AK right now. Check your connection and try again."); e.status = 0; throw e; });
  }
  function cachedMe() { try { return JSON.parse(localStorage.getItem(ME_KEY) || "null"); } catch (e) { return null; } }
  function session() {
    var me = cachedMe();
    if (!token() || !me) return null;
    return { email: me.email, name: me.full_name || "", role: me.role, id: me.id };
  }
  function signIn(email, password, remember) {
    var f = new URLSearchParams(); f.set("username", email); f.set("password", password);
    return fetch("/api/auth/token", { method: "POST", body: f, credentials: "same-origin", headers: { "Content-Type": "application/x-www-form-urlencoded" } })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok && j && j.detail && j.detail.mfa_required) return mfaStep(j.detail);
        if (!r.ok) { var e = new Error(r.status === 401 ? "That email and password don’t match." : detail(j, r)); e.status = r.status; throw e; } return j; }); })
      .then(function (j) { A.setToken(j.access_token, remember !== false); return refreshMe(); });
  }
  // Shared accounts with a two-step code (Forge ID): ask for the 6-digit code, then finish signing in.
  function mfaStep(d) {
    var code = (window.prompt(d.message || "Enter the 6-digit code from your authenticator app.") || "").replace(/\s+/g, "");
    if (!code) { var e0 = new Error("Sign-in cancelled."); e0.status = 401; return Promise.reject(e0); }
    return fetch("/api/auth/token/mfa", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mfa_token: d.mfa_token, code: code }) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) { var e = new Error(detail(j, r)); e.status = r.status; throw e; } return j; }); });
  }
  function refreshMe() {
    return req("GET", "/api/auth/me").then(function (me) { localStorage.setItem(ME_KEY, JSON.stringify(me)); return me; }, function (e) {
      if (e.status === 401) signOutLocal();
      throw e;
    });
  }
  function signOutLocal() {
    try { localStorage.removeItem(ME_KEY); } catch (e) { }
    if (A && A.clearToken) A.clearToken(); else { try { localStorage.removeItem("hoodoo_access_token"); sessionStorage.removeItem("hoodoo_access_token_session"); } catch (e) { } }
  }
  function signOut() { return req("POST", "/api/auth/logout").catch(function () { }).then(signOutLocal); }

  var STAGE = { submitted: "submitted", received: "submitted", confirmed: "confirmed", paid: "confirmed", artwork: "artwork", in_production: "production", production: "production", qc: "qc", ready: "ready", shipped: "ready", completed: "done", done: "done", cancelled: "done" };
  function mapOrder(o) {
    var byId = {}; ((window.HAK || {}).products || []).forEach(function (p) { byId[p.id] = p; });
    var ful = o.fulfillment || {};
    var lines = o.lines.map(function (l) {
      var p = byId[l.product_slug] || {}; var cfg = l.configuration || {};
      return { product: l.product_slug, name: l.product_name, img: p.img || "img/store/p-tee.jpg", qty: l.quantity, unit: +l.unit_price, label: l.label,
        sel: cfg.option_selections || {}, addons: cfg.addon_ids || [], design: cfg.design || null };
    });
    var dest = ful.destination || null;
    return {
      id: o.id, number: "HAK-" + o.id.replace(/-/g, "").slice(0, 8).toUpperCase(), status: o.status, stage: STAGE[o.status] || "submitted",
      created: o.created_at, sub: +o.subtotal, total: +o.total, note: o.customer_note || "",
      method: ful.method || "pickup", addr: ful.method === "shipping" && dest ? { line1: dest.line1, line2: dest.line2, city: dest.city, region: dest.region, postal: dest.postal, country: dest.country } : null,
      ship: { label: o.fulfillment_label || ful.rate_label || "", amount: +o.shipping, quoted: !!ful.quoted }, payment: o.payment_status === "paid" ? "paid" : o.payment_status === "processing" ? "processing" : "awaiting",
      paymentMode: o.payment_mode || null, amountPaid: o.amount_paid ? +o.amount_paid : null, lines: lines, live: true
    };
  }
  function orders() { return req("GET", "/api/orders").then(function (list) { return list.map(mapOrder); }); }

  function upload(file, onProgress) {
    return new Promise(function (resolve, reject) {
      var x = new XMLHttpRequest(); x.open("POST", "/api/store/uploads");
      var t = token(); if (t) x.setRequestHeader("Authorization", "Bearer " + t);
      x.upload.onprogress = function (e) { if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total); };
      x.onload = function () { var j = null; try { j = JSON.parse(x.responseText); } catch (e) { } if (x.status >= 200 && x.status < 300) resolve(j); else reject(new Error(detail(j, { status: x.status }))); };
      x.onerror = function () { reject(new Error("Upload failed. Check your connection and try again.")); };
      var fd = new FormData(); fd.append("file", file); x.send(fd);
    });
  }
  function inquiry(body, key) { return req("POST", "/api/store/inquiries", body, { headers: key ? { "Idempotency-Key": key } : {} }); }
  function uuid() { return crypto.randomUUID ? crypto.randomUUID() : "10000000-1000-4000-8000-100000000000".replace(/[018]/g, function (c) { return (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16); }); }

  window.HAKLive = { req: req, token: token, session: session, signIn: signIn, signOut: signOut, refreshMe: refreshMe, orders: orders, mapOrder: mapOrder, upload: upload, inquiry: inquiry, uuid: uuid };

  /* Header account icon shows who is signed in. */
  document.addEventListener("DOMContentLoaded", function () {
    var s = session(); var a = document.querySelector('.top a[href="portal.html"]');
    if (a) a.setAttribute("aria-label", s ? "My account (" + (s.name || s.email) + ")" : "Sign in");
  });
})();

/* Body measurements page: save to the customer's account, and load what's on file. */
(function () {
  if (!window.HAK_LIVE) return;
  document.addEventListener("DOMContentLoaded", function () {
    var save = document.getElementById("s-save"); if (!save || !window.HAKLive) return;
    var LV = window.HAKLive, ok = document.getElementById("s-ok"), err = document.getElementById("s-err");
    var next = new URLSearchParams(location.search).get("next");
    if (!LV.session()) {
      ok.innerHTML = '<a class="lnk" href="portal-login.html?next=' + encodeURIComponent("measure-suit.html" + location.search) + '">Sign in</a> to save measurements to your account. Custom suit orders use the measurements on your account.';
    } else {
      LV.req("GET", "/api/store/account").then(function (a) {
        var m = a.measurements || {}; if (!m.values) return;
        Object.keys(m.values).forEach(function (k) { var i = document.getElementById("s-" + k); if (i) i.value = m.values[k]; });
        var u = document.querySelector('[data-su="' + (m.unit || "in") + '"]'); if (u) u.click();
        if (m.fit) document.getElementById("s-fit").value = m.fit;
        ok.textContent = "Loaded the measurements on your account (updated " + new Date(a.measurements_updated_at).toLocaleDateString() + ").";
      }, function () { });
    }
    save.addEventListener("click", function () {
      if (err.textContent || !LV.session()) return; // the page's own checks failed, or not signed in
      var vals = {}, unit = (document.querySelector('[data-su][aria-pressed="true"]') || {}).getAttribute ? document.querySelector('[data-su][aria-pressed="true"]').getAttribute("data-su") : "in";
      document.querySelectorAll("[data-sm]").forEach(function (i) { if (i.value.trim()) vals[i.getAttribute("data-sm")] = +i.value; });
      ok.textContent = "Saving to your account…";
      LV.req("PUT", "/api/store/account/measurements", { unit: unit, fit: document.getElementById("s-fit").value, values: vals }).then(function () {
        ok.textContent = "Saved to your account."; if (next && /^[a-z0-9-]+\.html$/.test(next)) location.href = next;
      }, function (x) { err.textContent = x.message; ok.textContent = ""; });
    });
  });
})();
