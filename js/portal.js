/* Hoodoo AK — Customer Portal mockup (Package 007).
   Reads what this browser actually created: orders (checkout), projects (quote builder), saved designs (3D studio).
   Proofs, quotes and invoices only exist after "Load sample data" and are clearly labelled as samples.
   Live site: GET /api/orders, customer-scoped project/proof/quote APIs (to build), existing auth + reset. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var money = function (n) { return "$" + (Math.round(n * 100) / 100).toFixed(2); };
  var get = function (k, d) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } };
  var put = function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } };
  var fmt = function (iso, t) { var d = new Date(iso); return isNaN(d) ? "—" : d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) + (t ? " " + d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" }) : ""); };
  var D = window.HAK || { products: [] }, byId = {}; D.products.forEach(function (p) { byId[p.id] = p; });
  var page = document.body.getAttribute("data-portal");
  var LIVE = !!window.HAK_LIVE, LV = window.HAKLive;
  var session = LIVE ? LV.session() : get("hak-session", null);
  function toast(m) { $(".toast") && $(".toast").remove(); var t = document.createElement("div"); t.className = "toast"; t.setAttribute("role", "status"); t.innerHTML = m; document.body.appendChild(t); setTimeout(function () { t.remove(); }, 4200); }

  /* ---------- auth gate ---------- */
  if (page !== "login" && page !== "verify" && page !== "reset" && !session) { location.replace("portal-login.html?next=" + encodeURIComponent(location.pathname.split("/").pop() + location.search)); return; }

  /* ---------- data ---------- */
  var liveOrders = null;
  var orders = function () { return LIVE ? (liveOrders || []) : get("hak-orders", []); };
  var both = { linked: false, orders: [], invoices: [], rigs: [], jobs: [] };  // shared HHIO + Hoodoo customer record (live)
  var owed = function () { return both.invoices.filter(function (i) { return +i.balance > 0; }); };
  var day = function (d) { return d ? fmt(d.length === 10 ? d + "T12:00:00" : d) : "—"; };
  var projects = function () { return get("hak-projects", []); };
  var designs = function () { return get("hak-designs", []); };
  var S = get("hak-portal", { proofs: [], quotes: [], invoices: [], activity: [], favs: {}, archived: {}, sample: false });
  var save = function () { put("hak-portal", S); };
  function log(text) { S.activity.unshift({ at: new Date().toISOString(), text: text }); S.activity = S.activity.slice(0, 30); save(); }
  var STAGES = [["submitted", "Order received"], ["confirmed", "Confirmed &amp; paid"], ["artwork", "Artwork approved"], ["production", "In production"], ["qc", "Quality check"], ["ready", "Ready / shipped"], ["done", "Completed"]];
  function stageIx(o) { return Math.max(0, STAGES.findIndex(function (s) { return s[0] === (o.stage || "submitted"); })); }
  function statusLabel(o) { return STAGES[stageIx(o)][1].replace("&amp;", "&"); }

  /* ---------- sidebar ---------- */
  var NAV = [["dash", "portal.html", "Dashboard", "gridicon"], ["orders", "portal-orders.html", "My orders", "box"], ["designs", "portal-designs.html", "Saved designs", "image"], ["approvals", "portal-approvals.html", "Approvals", "badge"], ["revisions", "portal-revisions.html", "Revision workspace", "design"], ["quotes", "portal-quotes.html", "Quotes &amp; invoices", "file"], ["settings", "portal-settings.html", "Account settings", "gear"]];
  var side = $("#pt-side");
  if (side && session) side.innerHTML = '<div class="pt-who"><span class="av" aria-hidden="true">' + esc((session.name || session.email).split(/\s+/).map(function (w) { return w[0]; }).join("").slice(0, 2).toUpperCase()) + "</span><div><b>" + esc(session.name || "Customer") + "</b><small>" + esc(session.email) + '</small></div></div><nav aria-label="Customer portal"><ul>' +
    NAV.map(function (n) { return '<li><a href="' + n[1] + '"' + (n[0] === page || (page === "order" && n[0] === "orders") ? ' aria-current="page"' : "") + '><svg class="i"><use href="#' + n[3] + '"/></svg>' + n[2] + (n[0] === "approvals" && pendingProofs().length ? '<span class="cnt">' + pendingProofs().length + "</span>" : "") + "</a></li>"; }).join("") +
    '</ul></nav><div class="pt-help"><b>Need help?</b><p>Questions about an order, design or quote.</p><a class="btn btn-ghost btn-sm" href="contact.html">Contact us</a></div><button class="linkbtn" type="button" id="pt-out">Sign out</button>';
  var out = $("#pt-out"); if (out) out.onclick = function () { if (LIVE) { LV.signOut().then(function () { location.href = "portal-login.html"; }); return; } localStorage.removeItem("hak-session"); location.href = "portal-login.html"; };
  function pendingProofs() { return S.proofs.filter(function (p) { return p.status === "awaiting"; }); }

  /* ---------- sample data (mockup) ---------- */
  function loadSample() {
    var j = byId["jersey-pro-sub"], u = byId["upc-custom"];
    S.sample = true;
    S.proofs = [{ id: "PRF-S1", title: "Team jersey — sample", product: "jersey-pro-sub", status: "awaiting", versions: [{ v: 1, img: "img/store/p-jersey-mesh.jpg", at: new Date(Date.now() - 4 * 864e5).toISOString(), note: "Initial proof" }, { v: 2, img: "img/store/p-jersey-pro.jpg", at: new Date(Date.now() - 864e5).toISOString(), note: "Long sleeve, larger chest logo, blue accents" }], comments: [{ by: "Hoodoo AK", at: new Date(Date.now() - 864e5).toISOString(), text: "Updated per your notes. Please review v2." }], approvals: [] }];
    S.quotes = [{ id: "Q-SAMPLE-1", title: j.name + " × 12", amount: (j.base + 16) * 12, expires: new Date(Date.now() + 14 * 864e5).toISOString(), status: "open", at: new Date().toISOString() }];
    S.invoices = [{ id: "INV-SAMPLE-1", title: u.name + " × 1", amount: u.base, status: "due", at: new Date().toISOString() }];
    log("Sample data loaded (mockup)"); save(); render();
    toast("Sample proof, quote and invoice added. They’re labelled as samples.");
  }
  function sampleBanner() { return S.sample ? '<div class="note-band"><svg class="i"><use href="#alert"/></svg><span>Mockup sample data is loaded (marked “sample”). <button class="linkbtn" type="button" id="clr-sample">Remove samples</button></span></div>' : ""; }
  document.addEventListener("click", function (e) {
    if (e.target.id === "clr-sample") { S.proofs = []; S.quotes = []; S.invoices = []; S.sample = false; save(); render(); }
    if (e.target.id === "load-sample" && !LIVE) loadSample();
  });

  /* ---------- 007-01 login ---------- */
  function renderLogin() {
    var next = new URLSearchParams(location.search).get("next") || "portal.html";
    if (!/^\/?[A-Za-z0-9]/.test(next) || /^\/\//.test(next)) next = "portal.html";
    if (session && LIVE && next !== "portal.html") { location.replace(next); return; }
    if (session) { $("#pt-main").innerHTML = '<div class="state"><svg class="i"><use href="#user"/></svg><h3>You’re signed in</h3><p>' + esc(session.email) + '</p><a class="btn btn-solid btn-sm" href="portal.html">Go to your portal</a> <button class="btn btn-ghost btn-sm" type="button" id="so">Sign out</button></div>'; $("#so").onclick = function () { if (LIVE) { LV.signOut().then(function () { location.reload(); }); return; } localStorage.removeItem("hak-session"); location.reload(); }; return; }
    $("#pt-main").innerHTML = '<div class="auth"><section class="box"><div class="bh"><svg class="i"><use href="#user"/></svg>Sign in</div><div class="bb"><form novalidate id="si">' +
      '<div class="frow"><label for="si-e">Email</label><input class="field" id="si-e" type="email" autocomplete="email"></div>' +
      '<div class="frow"><label for="si-p">Password</label><div class="pw"><input class="field" id="si-p" type="password" autocomplete="current-password"><button type="button" class="linkbtn" data-show="si-p" aria-label="Show password">Show</button></div></div>' +
      '<label class="consent"><input type="checkbox" id="si-r"> Keep me signed in on this device</label><p class="formerr" id="si-err" role="alert"></p>' +
      '<button class="btn btn-solid" type="submit" style="width:100%;justify-content:center">Sign in</button><p style="margin:12px 0 0"><button class="linkbtn" type="button" id="forgot">Forgot password?</button></p></form>' +
      '<form novalidate id="rs" hidden><p>Enter your email and we’ll send a reset link if an account exists.</p><div class="frow"><label for="rs-e">Email</label><input class="field" id="rs-e" type="email" autocomplete="email"></div><p class="okmsg" id="rs-ok" role="status"></p><button class="btn btn-solid btn-sm" type="submit">Send reset link</button> <button class="linkbtn" type="button" id="rs-back">Back to sign in</button></form></div></section>' +
      '<section class="box"><div class="bh"><svg class="i"><use href="#users"/></svg>Create account</div><div class="bb"><form novalidate id="rg">' +
      '<div class="frow"><label for="rg-n">Full name</label><input class="field" id="rg-n" autocomplete="name"></div><div class="frow"><label for="rg-e">Email</label><input class="field" id="rg-e" type="email" autocomplete="email"></div>' +
      '<div class="two"><div class="frow"><label for="rg-p">Password <small>12+ characters</small></label><input class="field" id="rg-p" type="password" autocomplete="new-password"></div><div class="frow"><label for="rg-c">Confirm password</label><input class="field" id="rg-c" type="password" autocomplete="new-password"></div></div>' +
      '<label class="consent"><input type="checkbox" id="rg-t"> I agree to the terms of service and privacy policy <span class="ph-tag">Pages needed</span></label>' +
      '<label class="consent"><input type="checkbox" id="rg-m"> Email me product news and offers (optional)</label><p class="formerr" id="rg-err" role="alert"></p>' +
      '<button class="btn btn-solid" type="submit" style="width:100%;justify-content:center">Create account</button><p class="hint">We’ll send a link to confirm your email before your account is active.</p></form></div></section></div>' +
      '<section class="strip" aria-label="Portal features" style="margin-top:16px;border-radius:8px"><div class="wrap" style="width:auto;padding:0 16px"><ul>' + [["box", "Track orders"], ["file", "Manage projects"], ["badge", "Approve designs"], ["upload", "Upload artwork"], ["file", "Quotes &amp; invoices"]].map(function (x) { return '<li><svg class="i"><use href="#' + x[0] + '"/></svg><div><b>' + x[1] + "</b></div></li>"; }).join("") + "</ul></div></section>";
    $$("[data-show]").forEach(function (b) { b.onclick = function () { var i = $("#" + b.dataset.show); i.type = i.type === "password" ? "text" : "password"; b.textContent = i.type === "password" ? "Show" : "Hide"; }; });
    var tries = 0;
    $("#si").onsubmit = function (e) {
      e.preventDefault(); var em = $("#si-e").value.trim(), pw = $("#si-p").value, err = $("#si-err");
      if (++tries > 5) { err.textContent = "Too many attempts. Wait a few minutes and try again."; return; }
      if (LIVE) {
        if (!em || !pw) { err.textContent = "Enter your email and password."; return; }
        var b = this.querySelector("[type=submit]"); b.disabled = true; err.textContent = "";
        LV.signIn(em, pw, $("#si-r").checked).then(function () { location.href = next; }, function (x) { b.disabled = false; err.textContent = x.message; $("#si-p").value = ""; $("#si-p").focus(); });
        return;
      }
      var users = get("hak-users", {});
      if (!users[em.toLowerCase()] || users[em.toLowerCase()].pw !== pw) { err.textContent = "That email and password don’t match."; $("#si-p").value = ""; $("#si-p").focus(); return; }
      put("hak-session", { email: em, name: users[em.toLowerCase()].name }); location.href = next;
    };
    $("#forgot").onclick = function () { $("#si").hidden = true; $("#rs").hidden = false; $("#rs-e").focus(); };
    $("#rs-back").onclick = function () { $("#si").hidden = false; $("#rs").hidden = true; };
    if (LIVE) $("#rs").onsubmit = function (e) {
      e.preventDefault(); var em = $("#rs-e").value.trim(), ok = $("#rs-ok");
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(em)) { ok.textContent = ""; $("#rs-e").focus(); return; }
      if (!(window.HAK || {}).mail) { ok.innerHTML = "Password resets are handled by the shop for now. Call <a class=\"lnk\" href=\"tel:+19072025634\">907.202.5634</a> or email <a class=\"lnk\" href=\"mailto:shannon@hoodooak.com\">shannon@hoodooak.com</a>."; return; }
      LV.req("POST", "/api/auth/forgot-password", { email: em }).then(function (r) { ok.textContent = r.message; }, function (x) { ok.textContent = x.message; });
    };
    else $("#rs").onsubmit = function (e) { e.preventDefault(); $("#rs-ok").textContent = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test($("#rs-e").value.trim()) ? "If an account exists for that email, a reset link is on its way." : ""; if (!$("#rs-ok").textContent) $("#rs-e").focus(); };
    if (LIVE && (window.HAK || {}).maintenance) {
      var rgm = $("#rg"); rgm.innerHTML = '<p>Online accounts open when the store does. For orders and quotes now, call <a class="lnk" href="tel:+19072025634">907.202.5634</a> or email <a class="lnk" href="mailto:shannon@hoodooak.com">shannon@hoodooak.com</a>.</p><p class="hint">Hoodoo AK staff: sign in on the left with your Forge account to review the store.</p>';
      rgm.onsubmit = function (e) { e.preventDefault(); };
      return;
    }
    if (LIVE) {
      $("#rg").onsubmit = function (e) {
        e.preventDefault(); var n = $("#rg-n").value.trim(), em = $("#rg-e").value.trim(), p = $("#rg-p").value, c = $("#rg-c").value, err = $("#rg-err");
        var msg = !n ? "Enter your name." : !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(em) ? "Enter a valid email." : p.length < 12 ? "Use at least 12 characters for your password." : p !== c ? "Passwords don’t match." : !$("#rg-t").checked ? "Please agree to the terms." : "";
        err.textContent = msg; if (msg) return;
        var b = this.querySelector("[type=submit]"); b.disabled = true;
        LV.req("POST", "/api/store/account/register", { full_name: n, email: em, password: p, marketing: $("#rg-m").checked }).then(function (t) {
          window.HoodooApi.setToken(t.access_token, true); return LV.refreshMe();
        }).then(function () { location.href = next === "portal.html" ? "portal.html?welcome=1" : next; }, function (x) { b.disabled = false; err.textContent = x.message; });
      };
      var hint = $("#rg .hint"); if (hint) hint.textContent = (window.HAK || {}).mail ? "We’ll email you a link to confirm your address before your first order." : "You can order as soon as your account is created.";
      return;
    }
    $("#rg").onsubmit = function (e) {
      e.preventDefault(); var n = $("#rg-n").value.trim(), em = $("#rg-e").value.trim(), p = $("#rg-p").value, c = $("#rg-c").value, err = $("#rg-err");
      var msg = !n ? "Enter your name." : !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(em) ? "Enter a valid email." : p.length < 12 ? "Use at least 12 characters for your password." : p !== c ? "Passwords don’t match." : !$("#rg-t").checked ? "Please agree to the terms." : "";
      err.textContent = msg; if (msg) return;
      var users = get("hak-users", {}); users[em.toLowerCase()] = { name: n, pw: p, marketing: $("#rg-m").checked }; put("hak-users", users);
      put("hak-session", { email: em, name: n }); location.href = next;
    };
  }

  /* ---------- 007-02 dashboard ---------- */
  function renderDash() {
    var os = orders(), pj = projects(), ds = designs(), act = os.filter(function (o) { return stageIx(o) < 6; });
    var cards = [["box", "Active orders", act.length, "portal-orders.html?status=active"], ["gear", "In production", os.filter(function (o) { return o.stage === "production"; }).length, "portal-orders.html?status=production"], ["image", "Saved designs", ds.length, "portal-designs.html"],
      ["badge", "Pending approvals", pendingProofs().length, "portal-approvals.html"], ["file", "Open quotes", S.quotes.filter(function (q) { return q.status === "open"; }).length + pj.length, "portal-quotes.html"], ["file", "Invoices due", LIVE ? owed().length : S.invoices.filter(function (i) { return i.status === "due"; }).length, "portal-quotes.html?tab=invoices"]];
    var acts = S.activity.slice(0, 6).concat(os.slice(0, 3).map(function (o) { return { at: o.created, text: "Order " + o.number + " placed" }; })).concat(pj.slice(0, 3).map(function (p) { return { at: p.at, text: "Project " + p.ref + " submitted" }; })).sort(function (a, b) { return b.at.localeCompare(a.at); }).slice(0, 6);
    var focus = os[0];
    $("#pt-main").innerHTML = sampleBanner() + '<div class="kpis">' + cards.map(function (c) { return '<a class="kpi" href="' + c[3] + '"><svg class="i"><use href="#' + c[0] + '"/></svg><span>' + c[1] + "</span><b>" + c[2] + "</b></a>"; }).join("") + "</div>" +
      '<div class="two" style="margin-top:14px"><section class="box"><div class="bh"><svg class="i"><use href="#box"/></svg>Recent orders<a class="lnk" href="portal-orders.html" style="margin-left:auto;font:600 14px var(--body);text-transform:none">View all</a></div><div class="bb">' + (os.length ? ordersTable(os.slice(0, 4), true) : empty("No orders yet", "Orders you place show up here.", '<a class="btn btn-solid btn-sm" href="shop.html">Shop</a>')) + "</div></section>" +
      '<section class="box"><div class="bh"><svg class="i"><use href="#gear"/></svg>Production overview</div><div class="bb">' + (focus ? '<p style="margin:0 0 8px"><b>' + esc(focus.number) + "</b> · " + esc(focus.lines.map(function (l) { return l.name; }).join(", ")) + "</p>" + milestones(focus) + '<a class="btn btn-ghost btn-sm" href="portal-order.html?id=' + encodeURIComponent(focus.id) + '#tracking" style="margin-top:10px">View tracking</a>' : empty("Nothing in production", "Your next order’s progress appears here.")) + "</div></section></div>" +
      '<div class="two" style="margin-top:14px"><section class="box"><div class="bh"><svg class="i"><use href="#refresh"/></svg>Recent activity</div><div class="bb">' + (acts.length ? '<ul class="profiles">' + acts.map(function (a) { return "<li><span>" + esc(a.text) + '</span><small class="muted" style="margin-left:auto">' + fmt(a.at, true) + "</small></li>"; }).join("") + "</ul>" : empty("No activity yet", "")) + "</div></section>" +
      '<section class="box"><div class="bh"><svg class="i"><use href="#sliders"/></svg>Quick actions</div><div class="bb"><div class="qa">' + [["design-studio.html", "design", "Start a new design"], ["project-artwork.html", "upload", "Upload artwork"], ["request-quote.html", "file", "Request a quote"], ["shop.html", "cart", "Place an order"], ["portal-orders.html", "refresh", "Reorder"], ["contact.html", "mail", "Get support"]].map(function (q) { return '<a href="' + q[0] + '"><svg class="i"><use href="#' + q[1] + '"/></svg>' + q[2] + "</a>"; }).join("") + "</div>" +
      ((S.sample || LIVE) ? "" : '<p class="hint" style="margin-top:12px">Mockup: no proofs, quotes or invoices exist yet. <button class="linkbtn" type="button" id="load-sample">Load sample data</button> to preview those pages.</p>') + "</div></section></div>" + sharedBoxes();
  }
  function empty(t, p, extra) { return '<div class="state" style="padding:22px"><h3 style="font-size:20px">' + t + "</h3>" + (p ? "<p>" + p + "</p>" : "") + (extra || "") + "</div>"; }
  function milestones(o) {
    var ix = stageIx(o);
    return '<ol class="miles">' + STAGES.slice(0, 6).map(function (s, i) { return '<li class="' + (i < ix ? "done" : i === ix ? "cur" : "") + '"><span class="dot" aria-hidden="true">' + (i < ix ? "✓" : i + 1) + "</span>" + s[1] + (i === ix ? '<small>Current</small>' : i < ix ? '<small>Done</small>' : '<small>Pending</small>') + "</li>"; }).join("") + "</ol>";
  }
  function ordersTable(list, compact) {
    return '<div class="tscroll" tabindex="0" role="region" aria-label="Orders"><table class="ptable" style="min-width:' + (compact ? 420 : 640) + 'px"><thead><tr><th scope="col">Order</th><th scope="col">Date</th>' + (compact ? "" : '<th scope="col">Items</th>') + '<th scope="col">Status</th><th scope="col">Total</th><th scope="col"><span class="sr">Actions</span></th></tr></thead><tbody>' +
      list.map(function (o) { return '<tr><th scope="row"><a class="lnk" href="portal-order.html?id=' + encodeURIComponent(o.id) + '">' + esc(o.number) + "</a></th><td>" + fmt(o.created) + "</td>" + (compact ? "" : "<td>" + esc(o.lines.map(function (l) { return l.qty + "× " + l.name; }).join(", ")) + "</td>") + '<td><span class="st">' + esc(statusLabel(o)) + "</span></td><td>" + money(o.total) + (o.ship && o.ship.quoted ? "*" : "") + "</td><td>" + (compact ? "" : '<button class="btn btn-ghost btn-sm" type="button" data-reorder="' + esc(o.id) + '">Reorder</button>') + "</td></tr>"; }).join("") + "</tbody></table></div>";
  }

  /* ---------- 007-03 orders ---------- */
  function renderOrders() {
    var q = new URLSearchParams(location.search), st = { q: "", status: q.get("status") || "", sort: "new", page: 1 };
    $("#pt-main").innerHTML = '<div class="kpis">' + [["box", "Total orders", orders().length], ["gear", "In production", orders().filter(function (o) { return o.stage === "production"; }).length], ["truck", "Ready / shipped", orders().filter(function (o) { return o.stage === "ready"; }).length], ["badge", "Completed", orders().filter(function (o) { return o.stage === "done"; }).length]].map(function (c) { return '<div class="kpi"><svg class="i"><use href="#' + c[0] + '"/></svg><span>' + c[1] + "</span><b>" + c[2] + "</b></div>"; }).join("") + "</div>" +
      '<section class="box" style="margin-top:14px"><div class="bb"><div class="toolbar" style="margin:0 0 12px"><div class="searchbar" style="margin:0;flex:1 1 260px"><div class="box" style="border:0;background:none;flex:1;position:relative"><svg class="i" style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)"><use href="#search"/></svg><label class="sr" for="oq">Search orders</label><input class="field" id="oq" type="search" placeholder="Order number or product" style="padding-left:40px;height:44px;font-size:16px"></div></div>' +
      '<label for="ost">Status <select class="field" id="ost"><option value="">All</option><option value="active">Active</option>' + STAGES.map(function (s) { return '<option value="' + s[0] + '">' + s[1] + "</option>"; }).join("") + '</select></label><label for="osort">Sort <select class="field" id="osort"><option value="new">Newest</option><option value="old">Oldest</option><option value="hi">Total: high</option><option value="lo">Total: low</option></select></label></div><div id="olist"></div></div></section>';
    $("#ost").value = st.status;
    function draw() {
      var list = orders().filter(function (o) {
        if (st.status === "active" && stageIx(o) >= 6) return false; if (st.status && st.status !== "active" && o.stage !== st.status && !(st.status === "submitted" && !o.stage)) return false;
        return !st.q || (o.number + " " + o.lines.map(function (l) { return l.name; }).join(" ")).toLowerCase().indexOf(st.q.toLowerCase()) > -1;
      });
      list.sort(function (a, b) { return st.sort === "old" ? a.created.localeCompare(b.created) : st.sort === "hi" ? b.total - a.total : st.sort === "lo" ? a.total - b.total : b.created.localeCompare(a.created); });
      var per = 10, pages = Math.max(1, Math.ceil(list.length / per)); st.page = Math.min(st.page, pages);
      $("#olist").innerHTML = !orders().length ? empty("No orders yet", "Orders placed through checkout show up here.", '<a class="btn btn-solid btn-sm" href="shop.html">Shop</a>') : !list.length ? empty("No matching orders", "Try a different search or status.") :
        ordersTable(list.slice((st.page - 1) * per, st.page * per)) + '<p class="hint">* Shipping quoted separately. Showing ' + ((st.page - 1) * per + 1) + "–" + Math.min(list.length, st.page * per) + " of " + list.length + "</p>" + (pages > 1 ? '<div class="pager">' + Array.from({ length: pages }, function (_, i) { return '<button type="button" data-pg="' + (i + 1) + '"' + (i + 1 === st.page ? ' aria-current="page"' : "") + ">" + (i + 1) + "</button>"; }).join("") + "</div>" : "");
      $$("[data-pg]").forEach(function (b) { b.onclick = function () { st.page = +b.dataset.pg; draw(); }; });
      wireReorder();
    }
    $("#oq").oninput = function () { st.q = this.value.trim(); st.page = 1; draw(); };
    $("#ost").onchange = function () { st.status = this.value; st.page = 1; draw(); };
    $("#osort").onchange = function () { st.sort = this.value; draw(); };
    draw();
  }
  function wireReorder() {
    $$("[data-reorder]").forEach(function (b) {
      b.onclick = function () {
        var o = orders().filter(function (x) { return x.id === b.dataset.reorder; })[0]; if (!o || !window.HAKCart) return;
        var added = 0;
        o.lines.forEach(function (l) { var p = byId[l.product]; if (!p) return; window.HAKCart.add({ product: p.id, name: p.name, img: p.img, href: p.href, sel: l.sel || {}, addons: l.addons || [], addonOnly: l.addonOnly, qty: l.qty }); added++; });
        toast(added ? "Added " + added + ' item(s) to your cart at today’s prices. Check options before checkout. <a class="lnk" href="checkout-cart.html">View cart</a>' : "These items can’t be reordered automatically. Request a quote instead.");
      };
    });
  }

  /* ---------- 007-04 / 007-05 order details + tracking ---------- */
  function renderOrder() {
    var id = new URLSearchParams(location.search).get("id"), o = orders().filter(function (x) { return x.id === id; })[0];
    if (!o) { $("#pt-main").innerHTML = empty("Order not found", "It doesn’t exist or it belongs to another account.", '<a class="btn btn-ghost btn-sm" href="portal-orders.html">Back to orders</a>'); return; }
    var upd = o.updated || o.created;
    $("#pt-main").innerHTML = '<p style="margin:0 0 10px"><a class="lnk" href="portal-orders.html">‹ Back to my orders</a></p><section class="box"><div class="bb ordhead"><svg class="i" style="width:40px;height:40px;color:var(--cyan2)"><use href="#box"/></svg><div><h2>Order ' + esc(o.number) + '</h2><p class="muted">Placed ' + fmt(o.created, true) + '</p></div><span class="st big">' + esc(statusLabel(o)) + '</span><span class="grow"></span><button class="btn btn-ghost btn-sm" type="button" data-reorder="' + esc(o.id) + '">Reorder</button><button class="btn btn-ghost btn-sm" type="button" onclick="window.print()">Print</button></div></section>' +
      '<div class="tabs" role="tablist" aria-label="Order" style="margin-top:12px"><button type="button" role="tab" id="t-ov" aria-controls="p-ov">Overview</button><button type="button" role="tab" id="t-tr" aria-controls="p-tr">Production tracking</button><button type="button" role="tab" id="t-files" aria-controls="p-files">Artwork &amp; files</button></div>' +
      '<div class="tabpanel" role="tabpanel" id="p-ov" aria-labelledby="t-ov"><div class="two"><section class="box"><div class="bh">Items</div><div class="bb"><ul class="mini">' + o.lines.map(function (l) { return '<li><img src="' + esc(l.img) + '" alt=""><span><b>' + esc(l.name) + "</b><small>" + esc(l.label || "") + (l.design ? "<br>Design " + esc(l.design.id) + " R" + l.design.rev : "") + "</small><small>Qty " + l.qty + " × " + money(l.unit) + "</small></span><em>" + money(l.unit * l.qty) + "</em></li>"; }).join("") + "</ul><p class=\"hint\">Order lines are locked once placed.</p></div></section>" +
      '<div style="display:grid;gap:14px"><section class="box"><div class="bh">' + (o.method === "pickup" ? "Pickup" : "Shipping") + '</div><div class="bb"><p>' + (o.method === "pickup" ? "Pickup in Wasilla — we’ll call to schedule." : esc([o.addr.line1, o.addr.line2, o.addr.city + ", " + o.addr.region + " " + o.addr.postal].filter(Boolean).join(", ")) + "<br>" + esc(o.ship.label) + (o.ship.quoted ? " — quoted" : " flat rate")) + '</p><p class="muted">Tracking number: not assigned yet</p></div></section>' +
      '<section class="box"><div class="bh">Payment</div><div class="bb"><table class="spec price-tbl"><tbody><tr><td>Subtotal</td><td>' + money(o.sub) + "</td></tr><tr><td>" + (o.method === "pickup" ? "Pickup" : "Shipping") + "</td><td>" + (o.method === "pickup" ? "Free" : o.ship.quoted ? "Quoted" : money(o.ship.amount)) + '</td></tr><tr><td><b>Total</b></td><td><b>' + money(o.total) + '</b></td></tr></tbody></table>' + (o.payment === "paid" ? '<p><span class="st">Paid by card' + (o.paymentMode === "test" ? " (test mode)" : "") + '</span></p><p class="hint">Paid ' + money(o.amountPaid || o.total) + '.</p>' : '<p><span class="st">Payment pending</span></p><p class="hint">We’ll send payment instructions with the confirmed total.</p>') + '</div></section></div></div></div>' +
      '<div class="tabpanel" role="tabpanel" id="p-tr" aria-labelledby="t-tr"><section class="box"><div class="bh"><svg class="i"><use href="#gear"/></svg>Manufacturing progress</div><div class="bb">' + milestones(o) +
      '<div class="two" style="margin-top:14px"><div class="card"><h3 style="font-size:17px">Current status</h3><p><b>' + esc(statusLabel(o)) + '</b></p><p class="muted">Last update: ' + fmt(upd, true) + '</p><p class="muted">Estimated completion: not scheduled yet</p></div><div class="card"><h3 style="font-size:17px">Activity</h3><ul class="profiles"><li><span>Order received</span><small class="muted" style="margin-left:auto">' + fmt(o.created, true) + '</small></li></ul><p class="hint">Updates appear here when our shop records them. We don’t show percentages or guesses.</p></div></div></div></section></div>' +
      '<div class="tabpanel" role="tabpanel" id="p-files" aria-labelledby="t-files">' + empty("No files yet", "Approved proofs and files you’re allowed to download appear here.") + "</div>";
    var tabs = $$("[role=tab]"); function sel(t) { tabs.forEach(function (x) { var on = x === t; x.setAttribute("aria-selected", on); x.tabIndex = on ? 0 : -1; $("#" + x.getAttribute("aria-controls")).hidden = !on; }); }
    tabs.forEach(function (t, i) { t.onclick = function () { sel(t); }; t.onkeydown = function (e) { var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : null; if (j == null) return; var n = tabs[(j + tabs.length) % tabs.length]; sel(n); n.focus(); }; });
    sel(location.hash === "#tracking" ? tabs[1] : tabs[0]); wireReorder();
  }

  /* ---------- 007-06 saved designs ---------- */
  function renderDesigns() {
    var st = { q: "", show: "active" };
    $("#pt-main").innerHTML = '<section class="box"><div class="bb"><div class="toolbar" style="margin:0 0 12px"><div style="flex:1 1 240px;position:relative"><label class="sr" for="dq">Search designs</label><input class="field" id="dq" type="search" placeholder="Search saved designs" style="height:44px;font-size:16px"></div><label for="dshow">Show <select class="field" id="dshow"><option value="active">Active</option><option value="fav">Favorites</option><option value="archived">Archived</option></select></label><a class="btn btn-solid btn-sm" href="studio.html?new=1#colors">+ New design</a></div><div id="dgrid"></div></div></section>';
    function draw() {
      var list = designs().filter(function (d) { var k = d.name; if (st.show === "archived") return S.archived[k]; if (S.archived[k]) return false; if (st.show === "fav" && !S.favs[k]) return false; return !st.q || k.toLowerCase().indexOf(st.q.toLowerCase()) > -1; });
      $("#dgrid").innerHTML = !designs().length ? empty("No saved designs", "Designs you save in the 3D studio show up here.", '<a class="btn btn-solid btn-sm" href="studio.html?new=1#colors">Open the Design Studio</a>') : !list.length ? empty("Nothing here", "Try another filter.") :
        '<div class="pgrid">' + list.map(function (d, i) {
          var s = d.s || {}, cols = s.colors || {};
          return '<article class="pcard"><div class="ph" style="aspect-ratio:4/3;display:flex"><span class="swbar">' + ["front", "back", "sleeves", "collar"].map(function (k) { return '<i title="' + k + '" style="background:' + (({ raven: "#000", charcoal: "#424242", silver: "#9fa4a5", white: "#fff", navy: "#2b3347", cobalt: "#2a4285", royal: "#364490", turquoise: "#00aea7", purple: "#534196", red: "#ba1637", crimson: "#852839", tangerine: "#d24628", canary: "#ecd733", "apple-green": "#00913c" })[cols[k]] || "#333") + '"></i>'; }).join("") + '</span></div>' +
            '<button class="fav" type="button" data-fav="' + esc(d.name) + '" aria-pressed="' + !!S.favs[d.name] + '" aria-label="Favorite ' + esc(d.name) + '">★</button><div class="pbody"><h3>' + esc(d.name) + '</h3><p class="sub">Pro Sublimated Jersey · revision R' + (s.rev || 1) + " · saved " + fmt(d.at) + '</p><div class="pact"><a class="btn btn-solid btn-sm" href="studio.html#colors" data-open="' + i + '">Open</a><button class="btn btn-ghost btn-sm" type="button" data-dup="' + esc(d.name) + '">Duplicate</button><button class="btn btn-ghost btn-sm" type="button" data-arch="' + esc(d.name) + '">' + (S.archived[d.name] ? "Restore" : "Archive") + '</button><a class="btn btn-ghost btn-sm" href="request-quote.html?service=dye-sub">Quote</a></div></div></article>';
        }).join("") + "</div>";
      $$("[data-fav]").forEach(function (b) { b.onclick = function () { S.favs[b.dataset.fav] = !S.favs[b.dataset.fav]; save(); draw(); }; });
      $$("[data-arch]").forEach(function (b) { b.onclick = function () { S.archived[b.dataset.arch] = !S.archived[b.dataset.arch]; save(); draw(); }; });
      $$("[data-dup]").forEach(function (b) { b.onclick = function () { var all = designs(), d = all.filter(function (x) { return x.name === b.dataset.dup; })[0]; var c = JSON.parse(JSON.stringify(d)); c.name = d.name + " copy"; c.at = new Date().toISOString(); all.unshift(c); put("hak-designs", all); log("Duplicated design " + d.name); draw(); }; });
      $$("[data-open]").forEach(function (a) { a.onclick = function () { var d = designs()[+a.dataset.open]; put("hak-studio-design-v1", d.s); }; });
    }
    $("#dq").oninput = function () { st.q = this.value.trim(); draw(); }; $("#dshow").onchange = function () { st.show = this.value; draw(); };
    draw();
  }

  /* ---------- 007-07 approvals ---------- */
  function renderApprovals() {
    if (!S.proofs.length) { $("#pt-main").innerHTML = empty("No proofs to review", "When our team sends a proof for your order or project, it appears here for approval.", (S.sample || LIVE) ? "" : '<button class="btn btn-ghost btn-sm" type="button" id="load-sample">Load sample proof (mockup)</button>'); return; }
    var pf = S.proofs[0], cur = pf.versions[pf.versions.length - 1], prev = pf.versions[pf.versions.length - 2];
    var appr = pf.approvals.filter(function (a) { return a.v === cur.v; })[0];
    $("#pt-main").innerHTML = sampleBanner() + '<section class="box"><div class="bb proofhead"><div><h2>' + esc(pf.title) + ' <span class="ph-tag">Sample</span></h2><p class="muted">Proof ' + esc(pf.id) + " · current version v" + cur.v + " · sent " + fmt(cur.at, true) + '</p></div><span class="st big">' + (pf.status === "approved" ? "Approved v" + appr.v : pf.status === "changes" ? "Changes requested" : "Awaiting your review") + "</span></div></section>" +
      '<div class="two" style="margin-top:14px"><section class="box"><div class="bh">Version comparison</div><div class="bb"><div class="cmp">' + (prev ? '<figure><img src="' + prev.img + '" alt="Proof version ' + prev.v + '"><figcaption>v' + prev.v + " · " + fmt(prev.at) + "</figcaption></figure>" : "") + '<figure class="on"><img src="' + cur.img + '" alt="Proof version ' + cur.v + ' (current)"><figcaption>v' + cur.v + " (current) · " + fmt(cur.at) + "</figcaption></figure></div><p><b>Changes in v" + cur.v + ":</b> " + esc(cur.note) + '</p><p class="hint">Proof images are concept art in this mockup.</p></div></section>' +
      '<div style="display:grid;gap:14px"><section class="box"><div class="bh">Approval</div><div class="bb">' + (appr ? '<p class="okmsg">Approved by ' + esc(appr.by) + " on " + fmt(appr.at, true) + " for version v" + appr.v + ".</p>" :
        '<label class="consent"><input type="checkbox" id="ap-ok"> I approve version v' + cur.v + " for production as shown, including spelling, colors and sizes.</label>" +
        '<div class="ckbar"><button class="btn btn-solid btn-sm" type="button" id="ap-go" data-v="' + cur.v + '">Approve v' + cur.v + '</button><a class="btn btn-ghost btn-sm" href="portal-revisions.html">Request revisions</a></div><p class="formerr" id="ap-err" role="alert"></p>') +
      '<p class="hint">Approval records your name, time and the exact version. Requesting revisions doesn’t start production.</p></div></section>' +
      '<section class="box"><div class="bh">Comments</div><div class="bb"><ul class="profiles">' + pf.comments.map(function (c) { return "<li><span><b>" + esc(c.by) + "</b>: " + esc(c.text) + '</span><small class="muted" style="margin-left:auto">' + fmt(c.at, true) + "</small></li>"; }).join("") + '</ul><form id="cm" style="display:flex;gap:8px;margin-top:10px"><label class="sr" for="cm-t">Add a comment</label><input class="field" id="cm-t" placeholder="Add a comment" maxlength="1000"><button class="btn btn-ghost btn-sm" type="submit">Post</button></form></div></section></div></div>' +
      '<p class="hint" style="margin-top:10px">Mockup test: <button class="linkbtn" type="button" id="newv">Simulate the shop sending v' + (cur.v + 1) + "</button> while this page is open, then try approving v" + cur.v + ".</p>";
    var go = $("#ap-go");
    if (go) go.onclick = function () {
      var fresh = get("hak-portal", S).proofs[0], latest = fresh.versions[fresh.versions.length - 1].v;
      if (!$("#ap-ok").checked) { $("#ap-err").textContent = "Tick the box to confirm."; $("#ap-ok").focus(); return; }
      if (+go.dataset.v !== latest) { $("#ap-err").textContent = "A newer version (v" + latest + ") was sent. Review it before approving."; S = get("hak-portal", S); setTimeout(render, 1500); return; }
      pf.approvals.push({ v: latest, by: session.name || session.email, at: new Date().toISOString() }); pf.status = "approved"; log("Approved proof " + pf.id + " v" + latest); save(); render();
    };
    $("#cm").onsubmit = function (e) { e.preventDefault(); var t = $("#cm-t").value.trim(); if (!t) return; pf.comments.push({ by: session.name || "You", at: new Date().toISOString(), text: t }); save(); render(); };
    $("#newv").onclick = function () { var st2 = get("hak-portal", S); var p2 = st2.proofs[0]; p2.versions.push({ v: p2.versions.length + 1, img: "img/store/p-jersey-back.jpg", at: new Date().toISOString(), note: "Name and number on back" }); p2.status = "awaiting"; put("hak-portal", st2); toast("v" + p2.versions.length + " arrived in the background. The page you’re looking at is now stale."); };
  }

  /* ---------- 007-08 revision workspace ---------- */
  function renderRevisions() {
    if (!S.proofs.length) { $("#pt-main").innerHTML = empty("Nothing to mark up", "Revision requests start from a proof.", (S.sample || LIVE) ? "" : '<button class="btn btn-ghost btn-sm" type="button" id="load-sample">Load sample proof (mockup)</button>'); return; }
    var pf = S.proofs[0], cur = pf.versions[pf.versions.length - 1], key = pf.id + ":v" + cur.v;
    S.marks = S.marks || {}; var M = S.marks[key] = S.marks[key] || { view: "front", pins: [], files: [], submitted: false };
    var VIEWS = { front: cur.img, back: "img/store/p-jersey-back.jpg" };
    function draw() {
      var pins = M.pins.filter(function (p) { return p.view === M.view; });
      $("#pt-main").innerHTML = '<section class="box"><div class="bb proofhead"><div><h2>Revision workspace <span class="ph-tag">Sample</span></h2><p class="muted">' + esc(pf.title) + " · marking up v" + cur.v + '</p></div><span class="st big">' + (M.submitted ? "Revision request sent" : "Draft") + "</span></div></section>" +
        '<div class="rw"><section class="box"><div class="bh">Mark up<span style="margin-left:auto" class="seg" role="group" aria-label="View">' + Object.keys(VIEWS).map(function (v) { return '<button type="button" data-view="' + v + '" aria-pressed="' + (M.view === v) + '">' + v[0].toUpperCase() + v.slice(1) + "</button>"; }).join("") + '</span></div><div class="bb"><p class="hint" style="margin-top:0">Click or tap the image to add a note. Use Tab to reach existing notes.</p>' +
        '<div class="markup" id="mk" role="application" aria-label="Proof image. Click to add a note."><img src="' + VIEWS[M.view] + '" alt="Proof, ' + M.view + ' view">' + pins.map(function (p) { return '<button type="button" class="pin" style="left:' + (p.x * 100) + "%;top:" + (p.y * 100) + '%" data-pin="' + p.n + '" aria-label="Note ' + p.n + ": " + esc(p.text || "empty") + '">' + p.n + "</button>"; }).join("") + "</div>" +
        '<div class="ckbar" style="margin-top:10px"><button class="btn btn-ghost btn-sm" type="button" id="undo"' + (M.pins.length ? "" : " disabled") + '>Undo last note</button><span class="grow"></span><span class="hint" style="margin:0">' + M.pins.length + " note(s) on all views</span></div></div></section>" +
        '<div style="display:grid;gap:14px"><section class="box"><div class="bh">Notes</div><div class="bb">' + (M.pins.length ? '<ol class="notes">' + M.pins.map(function (p, i) { return '<li><span class="pnum">' + p.n + '</span><div><small class="muted">' + p.view + " · " + Math.round(p.x * 100) + "%, " + Math.round(p.y * 100) + '%</small><label class="sr" for="nt-' + i + '">Note ' + p.n + '</label><textarea class="field" id="nt-' + i + '" data-note="' + i + '" rows="2" style="height:auto;padding:8px 10px" placeholder="What should change here?"' + (M.submitted ? " disabled" : "") + ">" + esc(p.text) + "</textarea></div></li>"; }).join("") + "</ol>" : '<p class="muted">No notes yet.</p>') + "</div></section>" +
        '<section class="box"><div class="bh">Attachments</div><div class="bb"><label class="drop" style="padding:12px"><b>Add files</b><small>PNG, JPG, PDF, AI, EPS, SVG · checked on upload</small><input type="file" id="rwf" multiple class="sr" accept=".png,.jpg,.jpeg,.pdf,.ai,.eps,.svg"' + (M.submitted ? " disabled" : "") + "></label>" + (M.files.length ? '<ul class="profiles" style="margin-top:8px">' + M.files.map(function (f, i) { return "<li>" + esc(f) + '<button class="del" type="button" data-rf="' + i + '">Remove</button></li>'; }).join("") + "</ul>" : "") + "</div></section>" +
        '<section class="box"><div class="bh">Revision history</div><div class="bb"><ul class="profiles">' + pf.versions.slice().reverse().map(function (v) { return "<li><b>v" + v.v + "</b><span class=\"muted\">" + esc(v.note) + '</span><small class="muted" style="margin-left:auto">' + fmt(v.at) + "</small></li>"; }).join("") + "</ul></div></section></div></div>" +
        '<p class="formerr" id="rw-err" role="alert"></p><div class="ckbar"><a class="btn btn-ghost" href="portal-approvals.html">‹ Back to approval</a><span class="grow"></span><span class="hint" id="rw-saved" style="margin:0"></span><button class="btn btn-solid" type="button" id="rw-send"' + (M.submitted ? ' aria-disabled="true"' : "") + ">" + (M.submitted ? "Request sent" : "Submit revision request") + "</button></div>";
      $$("[data-view]").forEach(function (b) { b.onclick = function () { M.view = b.dataset.view; save(); draw(); }; });
      $("#mk").onclick = function (e) {
        if (M.submitted || e.target.classList.contains("pin")) return;
        var r = this.getBoundingClientRect(); var n = (M.pins.reduce(function (m, p) { return Math.max(m, p.n); }, 0)) + 1;
        M.pins.push({ n: n, view: M.view, x: +((e.clientX - r.left) / r.width).toFixed(4), y: +((e.clientY - r.top) / r.height).toFixed(4), text: "" }); save(); draw();
        var t = $('[data-note="' + (M.pins.length - 1) + '"]'); if (t) t.focus();
      };
      $$("[data-pin]").forEach(function (b) { b.onclick = function () { var i = M.pins.findIndex(function (p) { return p.n === +b.dataset.pin; }); var t = $('[data-note="' + i + '"]'); if (t) t.focus(); }; });
      $$("[data-note]").forEach(function (t) { t.oninput = function () { M.pins[+t.dataset.note].text = t.value; save(); $("#rw-saved").textContent = "Draft saved"; }; });
      var u = $("#undo"); if (u) u.onclick = function () { M.pins.pop(); save(); draw(); };
      $("#rwf").onchange = function () { Array.prototype.forEach.call(this.files, function (f) { if (/\.(png|jpe?g|pdf|ai|eps|svg)$/i.test(f.name) && f.size < 25 * 1048576) M.files.push(f.name); else toast(esc(f.name) + " wasn’t accepted (type or size)."); }); save(); draw(); };
      $$("[data-rf]").forEach(function (b) { b.onclick = function () { M.files.splice(+b.dataset.rf, 1); save(); draw(); }; });
      $("#rw-send").onclick = function () {
        if (M.submitted) return;
        if (!M.pins.length) { $("#rw-err").textContent = "Add at least one note."; return; }
        if (M.pins.some(function (p) { return !p.text.trim(); })) { $("#rw-err").textContent = "Every note needs a description."; return; }
        M.submitted = true; pf.status = "changes"; pf.comments.push({ by: session.name || "You", at: new Date().toISOString(), text: "Revision request with " + M.pins.length + " note(s)" + (M.files.length ? " and " + M.files.length + " file(s)" : "") + "." }); log("Requested revisions on " + pf.id + " v" + cur.v); save(); draw();
        toast("Revision request recorded. Production stays on hold until you approve a new version.");
      };
    }
    draw();
  }

  /* ---------- 007-09 quotes & invoices ---------- */
  function rowsTable(h, rows) { return '<div class="tscroll" tabindex="0" role="region"><table class="ptable" style="min-width:520px"><thead><tr>' + h.map(function (x) { return '<th scope="col">' + x + "</th>"; }).join("") + "</tr></thead><tbody>" + rows.map(function (r) { return "<tr>" + r.map(function (c, i) { return i ? "<td>" + c + "</td>" : '<th scope="row">' + c + "</th>"; }).join("") + "</tr>"; }).join("") + "</tbody></table></div>"; }
  function sharedBoxes() {
    var h = "";
    if (both.orders.length) h += '<section class="box" style="margin-top:14px"><div class="bh"><svg class="i"><use href="#box"/></svg>Shop orders</div><div class="bb">' + rowsTable(["Order", "Date", "Items", "Status", "Payment"], both.orders.map(function (o) { return [esc(o.number), day(o.date), esc(o.items), esc(o.status), esc(o.payment)]; })) + "</div></section>";
    if (both.rigs.length || both.jobs.length) h += '<section class="box" style="margin-top:14px"><div class="bh"><svg class="i"><use href="#chute"/></svg>Parachute loft<a class="lnk" href="https://www.heres-hopin-it-opens.com/account" style="margin-left:auto;font:600 14px var(--body);text-transform:none">Full loft records</a></div><div class="bb"><p class="hint">Hoodoo is a division of Here’s Hopin It Opens. Your login works on both sites.</p>' +
      (both.rigs.length ? rowsTable(["Rig", "Container", "Reserve due"], both.rigs.map(function (r) { return [esc(r.label), esc(r.container || "—"), day(r.reserve_due)]; })) : "") +
      (both.jobs.length ? rowsTable(["Loft job", "Date", "Rig", "Services", "Status"], both.jobs.map(function (w) { return [esc(w.number), day(w.date), esc(w.rig || "—"), esc(w.services), esc(w.status)]; })) : "") + "</div></section>";
    return h;
  }
  function renderQuotes() {
    var tab = new URLSearchParams(location.search).get("tab") === "invoices" ? "inv" : "q";
    function draw() {
      var pj = projects(), qrows = pj.map(function (p) { return { id: p.ref, title: p.project.details.name, amount: null, status: "review", at: p.at }; }).concat(S.quotes);
      var due = LIVE ? owed().reduce(function (n, i) { return n + +i.balance; }, 0) : S.invoices.filter(function (i) { return i.status === "due"; }).reduce(function (n, i) { return n + i.amount; }, 0);
      var nDue = LIVE ? owed().length : S.invoices.filter(function (i) { return i.status === "due"; }).length, nInv = LIVE ? both.invoices.length : S.invoices.length;
      $("#pt-main").innerHTML = sampleBanner() + '<div class="kpis">' + [["file", "Open quotes", qrows.filter(function (q) { return q.status === "open" || q.status === "review"; }).length], ["file", "Open invoices", nDue], ["cart", "Total due", money(due)], ["badge", "Paid", LIVE ? both.invoices.filter(function (i) { return i.status === "Paid"; }).length : S.invoices.filter(function (i) { return i.status === "paid"; }).length]].map(function (c) { return '<div class="kpi"><svg class="i"><use href="#' + c[0] + '"/></svg><span>' + c[1] + "</span><b>" + c[2] + "</b></div>"; }).join("") + "</div>" +
        '<div class="tabs" role="tablist" style="margin-top:14px"><button type="button" role="tab" aria-selected="' + (tab === "q") + '" data-tab="q">Quotes (' + qrows.length + ')</button><button type="button" role="tab" aria-selected="' + (tab === "inv") + '" data-tab="inv">Invoices (' + nInv + ")</button></div>" +
        '<div class="tabpanel">' + (tab === "q" ? (qrows.length ? table(["Quote", "Date", "Description", "Amount", "Status", ""], qrows.map(function (q) { return ["<b>" + esc(q.id) + "</b>" + (/SAMPLE/.test(q.id) ? ' <span class="ph-tag">Sample</span>' : ""), fmt(q.at), esc(q.title), q.amount == null ? '<span class="muted">Pending review</span>' : money(q.amount), '<span class="st">' + ({ review: "Awaiting our review", open: "Open · expires " + fmt(q.expires), accepted: "Accepted", expired: "Expired" })[q.status] + "</span>", q.status === "open" ? '<button class="btn btn-solid btn-sm" type="button" data-accept="' + esc(q.id) + '">Accept</button>' : ""]; })) : empty("No quotes yet", "Quotes for your projects appear here.", '<a class="btn btn-solid btn-sm" href="request-quote.html">Request a quote</a>')) :
          LIVE ? (nInv ? rowsTable(["Invoice", "From", "Date", "Due", "Total", "Balance", "Status", ""], both.invoices.map(function (i) { return [esc(i.number), esc(i.from), day(i.date), day(i.due), money(+i.total), money(+i.balance), '<span class="st">' + esc(i.status) + "</span>", (i.pay ? '<a class="btn btn-solid btn-sm" href="' + esc(i.pay) + '">Pay now</a> ' : "") + '<a class="btn btn-ghost btn-sm" target="_blank" rel="noopener" href="' + esc(i.pdf) + '">PDF</a>']; })) : empty("No invoices", "Invoices from Hoodoo and the parachute loft appear here.")) :
          (S.invoices.length ? table(["Invoice", "Date", "Description", "Amount", "Status", ""], S.invoices.map(function (i) { return ["<b>" + esc(i.id) + '</b> <span class="ph-tag">Sample</span>', fmt(i.at), esc(i.title), money(i.amount), '<span class="st">' + (i.status === "due" ? "Payment due" : "Paid") + "</span>", i.status === "due" ? '<button class="btn btn-solid btn-sm" type="button" data-pay="' + esc(i.id) + '">Pay now</button>' : ""]; })) : empty("No invoices", "Invoices appear here once a quote is accepted.", (S.sample || LIVE) ? "" : '<button class="btn btn-ghost btn-sm" type="button" id="load-sample">Load sample data (mockup)</button>'))) + "</div>";
      $$("[data-tab]").forEach(function (b) { b.onclick = function () { tab = b.dataset.tab; draw(); }; });
      $$("[data-accept]").forEach(function (b) { b.onclick = function () { var q = S.quotes.filter(function (x) { return x.id === b.dataset.accept; })[0]; if (!q || q.status !== "open") { toast("This quote was already accepted."); return; } if (new Date(q.expires) < new Date()) { q.status = "expired"; save(); draw(); return; } q.status = "accepted"; log("Accepted quote " + q.id); save(); draw(); toast("Quote " + esc(q.id) + " accepted. We’ll issue an invoice."); }; });
      $$("[data-pay]").forEach(function (b) { b.onclick = function () { toast("<b>Online payment isn’t connected yet.</b> We’ll send payment instructions, or you can pay at pickup."); }; });
    }
    function table(h, rows) { return '<div class="tscroll" tabindex="0" role="region" aria-label="Documents"><table class="ptable" style="min-width:620px"><thead><tr>' + h.map(function (x) { return '<th scope="col">' + x + "</th>"; }).join("") + "</tr></thead><tbody>" + rows.map(function (r) { return "<tr>" + r.map(function (c, i) { return i ? "<td>" + c + "</td>" : '<th scope="row">' + c + "</th>"; }).join("") + "</tr>"; }).join("") + "</tbody></table></div>"; }
    draw();
  }

  /* ---------- 007-10 settings ---------- */
  function renderSettings() {
    var users = get("hak-users", {}), me = users[session.email.toLowerCase()] || { name: session.name };
    var pref = Object.assign({ orders: true, approvals: true, quotes: true, marketing: false, sms: false }, me.prefs || {});
    var team = me.team || [];
    $("#pt-main").innerHTML = '<div class="two"><section class="box"><div class="bh"><svg class="i"><use href="#user"/></svg>Profile</div><div class="bb"><form novalidate id="pf">' +
      '<div class="frow"><label for="pf-n">Full name</label><input class="field" id="pf-n" value="' + esc(me.name || "") + '" autocomplete="name"></div><div class="frow"><label for="pf-e">Email</label><input class="field" id="pf-e" value="' + esc(session.email) + '" disabled><p class="hint" style="margin:0">Changing your email needs your password and a confirmation link.</p></div>' +
      '<div class="two"><div class="frow"><label for="pf-p">Phone</label><input class="field" id="pf-p" type="tel" value="' + esc(me.phone || "") + '" autocomplete="tel"></div><div class="frow"><label for="pf-c">Company / team</label><input class="field" id="pf-c" value="' + esc(me.company || "") + '" autocomplete="organization"></div></div>' +
      '<div class="frow"><label for="pf-a">Default address</label><textarea class="field" id="pf-a" rows="2" style="height:auto;padding:10px 12px" autocomplete="street-address">' + esc(me.addr || "") + '</textarea></div><button class="btn btn-solid btn-sm" type="submit">Save profile</button><p class="okmsg" id="pf-ok" role="status"></p></form></div></section>' +
      '<section class="box"><div class="bh"><svg class="i"><use href="#lockic"/></svg>Password &amp; security</div><div class="bb"><form novalidate id="pw"><div class="frow"><label for="pw-c">Current password</label><input class="field" id="pw-c" type="password" autocomplete="current-password"></div><div class="two"><div class="frow"><label for="pw-n">New password <small>12+ characters</small></label><input class="field" id="pw-n" type="password" autocomplete="new-password"></div><div class="frow"><label for="pw-r">Repeat new password</label><input class="field" id="pw-r" type="password" autocomplete="new-password"></div></div><button class="btn btn-ghost btn-sm" type="submit">Change password</button><p class="formerr" id="pw-err" role="alert"></p><p class="okmsg" id="pw-ok" role="status"></p></form>' +
      '<div class="ckbar" style="margin-top:12px"><button class="btn btn-ghost btn-sm" type="button" id="sess">Sign out of other devices</button></div><p class="hint">Two-factor sign-in isn’t available yet.</p></div></section></div>' +
      '<div class="two" style="margin-top:14px"><section class="box"><div class="bh"><svg class="i"><use href="#mail"/></svg>Notifications</div><div class="bb"><p class="hint" style="margin-top:0">Email only for now. Marketing is off unless you turn it on.</p>' + [["orders", "Order updates (confirmation, production, shipping)"], ["approvals", "Design and artwork approvals"], ["quotes", "Quotes and invoices"], ["marketing", "Product news and offers"]].map(function (n) { return '<label class="consent"><input type="checkbox" data-pref="' + n[0] + '"' + (pref[n[0]] ? " checked" : "") + "> " + n[1] + "</label>"; }).join("") + '<p class="okmsg" id="np-ok" role="status"></p></div></section>' +
      '<section class="box"><div class="bh"><svg class="i"><use href="#users"/></svg>People on this account</div><div class="bb"><table class="spec"><tbody><tr><th scope="row">' + esc(me.name || session.email) + " (you)</th><td>Owner</td></tr>" + team.map(function (t, i) { return '<tr><th scope="row">' + esc(t.email) + '</th><td>' + esc(t.role) + ' · invited <button class="linkbtn" type="button" data-rmu="' + i + '">Remove</button></td></tr>'; }).join("") + '</tbody></table><form novalidate id="inv" style="display:grid;grid-template-columns:1fr 130px auto;gap:8px;margin-top:10px"><label class="sr" for="inv-e">Invite by email</label><input class="field" id="inv-e" type="email" placeholder="name@example.com"><label class="sr" for="inv-r">Role</label><select class="field" id="inv-r"><option>Viewer</option><option>Manager</option></select><button class="btn btn-ghost btn-sm" type="submit">Invite</button></form><p class="formerr" id="inv-err" role="alert"></p><p class="hint">Viewers see orders and designs. Managers can also approve proofs and accept quotes.</p></div></section></div>' +
      '<section class="box" style="margin-top:14px"><div class="bh"><svg class="i"><use href="#folder"/></svg>Your files</div><div class="bb"><p>Artwork and proofs are stored privately for your account and shared only with the Hoodoo AK team. Download them from each order or project.</p></div></section>';
    function persist() { users[session.email.toLowerCase()] = me; put("hak-users", users); }
    $("#pf").onsubmit = function (e) { e.preventDefault(); me.name = $("#pf-n").value.trim(); me.phone = $("#pf-p").value.trim(); me.company = $("#pf-c").value.trim(); me.addr = $("#pf-a").value.trim(); persist(); session.name = me.name; put("hak-session", session); $("#pf-ok").textContent = "Saved."; };
    $("#pw").onsubmit = function (e) { e.preventDefault(); var err = $("#pw-err"); $("#pw-ok").textContent = ""; if (!me.pw || $("#pw-c").value !== me.pw) { err.textContent = "Your current password is incorrect."; return; } if ($("#pw-n").value.length < 12) { err.textContent = "Use at least 12 characters."; return; } if ($("#pw-n").value !== $("#pw-r").value) { err.textContent = "New passwords don’t match."; return; } me.pw = $("#pw-n").value; persist(); err.textContent = ""; $("#pw-ok").textContent = "Password changed. Other devices were signed out."; this.reset(); };
    $("#sess").onclick = function () { toast("Other sessions signed out (mockup)."); };
    $$("[data-pref]").forEach(function (c) { c.onchange = function () { pref[c.dataset.pref] = c.checked; me.prefs = pref; persist(); $("#np-ok").textContent = "Preferences saved."; }; });
    $("#inv").onsubmit = function (e) { e.preventDefault(); var em = $("#inv-e").value.trim(); if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(em)) { $("#inv-err").textContent = "Enter a valid email."; return; } if (em.toLowerCase() === session.email.toLowerCase() || team.some(function (t) { return t.email.toLowerCase() === em.toLowerCase(); })) { $("#inv-err").textContent = "That person is already on this account."; return; } team.push({ email: em, role: $("#inv-r").value }); me.team = team; persist(); renderSettings(); toast("Invitation recorded. (Invitation emails aren’t connected in the mockup.)"); };
    $$("[data-rmu]").forEach(function (b) { b.onclick = function () { team.splice(+b.dataset.rmu, 1); me.team = team; persist(); renderSettings(); }; });
  }

  var R = { login: renderLogin, dash: renderDash, orders: renderOrders, order: renderOrder, designs: renderDesigns, approvals: renderApprovals, revisions: renderRevisions, quotes: renderQuotes, settings: renderSettings };
  var acct = null;
  function addrLine(a) { a = a || {}; return [a.line1, a.line2, a.city && (a.city + ", " + (a.region || "") + " " + (a.postal || "")), a.country].filter(Boolean).join(", "); }
  function liveBanners() {
    if (!acct) return "";
    var out = "";
    if (!acct.email_confirmed) out += '<div class="note-band" role="status"><svg class="i"><use href="#mail"/></svg><span>Confirm your email to place orders. Check your inbox for the link from Hoodoo AK. <button class="linkbtn" type="button" id="resend">Send a new link</button> <span id="resend-ok"></span></span></div>';
    if (/welcome=1/.test(location.search)) out += '<div class="note-band" role="status"><svg class="i"><use href="#badge"/></svg><span>Welcome to Hoodoo AK. Add your phone and address in <a class="lnk" href="portal-settings.html">Account settings</a> to speed up checkout.</span></div>';
    return out;
  }
  document.addEventListener("click", function (e) {
    if (e.target.id === "resend") { LV.req("POST", "/api/store/account/verify/resend").then(function (r) { $("#resend-ok").textContent = r.confirmed ? "Your email is already confirmed." : r.sent ? "Sent. Check your inbox." : "Email isn’t set up yet — call 907.202.5634."; }, function (x) { $("#resend-ok").textContent = x.message; }); }
  });
  if (LIVE) {
    var origDash = R.dash;
    R.dash = function () { origDash(); $("#pt-main").insertAdjacentHTML("afterbegin", liveBanners()); };
    R.settings = function () {
      var a = acct || {}, ad = a.address || {}, m = a.measurements || {};
      var X = window.HAK_CHECKOUT || { regions: {} };
      var regOpts = function (country, sel) { return '<option value="">Choose…</option>' + (X.regions[country] || []).map(function (r) { return '<option value="' + r.id + '"' + (r.id === sel ? " selected" : "") + ">" + esc(r.label) + "</option>"; }).join(""); };
      var fld = function (id, lbl, val, attrs) { return '<div class="frow"><label for="' + id + '">' + lbl + '</label><input class="field" id="' + id + '" value="' + esc(val || "") + '" ' + (attrs || "") + "></div>"; };
      $("#pt-main").innerHTML = liveBanners() + '<div class="two"><section class="box"><div class="bh"><svg class="i"><use href="#user"/></svg>Profile &amp; address</div><div class="bb"><form novalidate id="pf">' +
        fld("pf-n", "Full name", a.full_name, 'autocomplete="name"') + '<div class="frow"><label for="pf-e">Email</label><input class="field" id="pf-e" value="' + esc(a.email) + '" disabled><p class="hint" style="margin:0">' + (a.email_confirmed ? "Confirmed." : "Not confirmed yet.") + " To change your email, contact us.</p></div>" +
        '<div class="two">' + fld("pf-p", "Phone", a.phone, 'type="tel" autocomplete="tel"') + fld("pf-c", "Company / team", a.company, 'autocomplete="organization"') + "</div>" +
        fld("pf-l1", "Street address", ad.line1, 'autocomplete="address-line1"') + fld("pf-l2", "Apt, suite (optional)", ad.line2, 'autocomplete="address-line2"') +
        '<div class="two">' + fld("pf-city", "City", ad.city, 'autocomplete="address-level2"') + '<div class="frow"><label for="pf-reg">State / province</label><select class="field" id="pf-reg">' + regOpts(ad.country || "US", ad.region) + "</select></div></div>" +
        '<div class="two">' + fld("pf-zip", "ZIP / postal code", ad.postal, 'autocomplete="postal-code"') + '<div class="frow"><label for="pf-ctry">Country</label><select class="field" id="pf-ctry"><option value="US"' + ((ad.country || "US") === "US" ? " selected" : "") + '>United States</option><option value="CA"' + (ad.country === "CA" ? " selected" : "") + ">Canada</option></select></div></div>" +
        '<label class="consent"><input type="checkbox" id="pf-m"' + (a.marketing ? " checked" : "") + "> Email me product news and offers</label>" +
        '<p class="formerr" id="pf-err" role="alert"></p><button class="btn btn-solid btn-sm" type="submit">Save profile</button><p class="okmsg" id="pf-ok" role="status"></p></form></div></section>' +
        '<div style="display:grid;gap:14px;align-content:start"><section class="box"><div class="bh"><svg class="i"><use href="#ruler"/></svg>Body measurements</div><div class="bb">' +
        (a.measurements_complete ? "<p>On file (" + esc(m.unit || "in") + ", fit: " + esc(m.fit || "") + "), updated " + fmt(a.measurements_updated_at) + '.</p><table class="spec"><tbody>' + (a.suit_fields || []).map(function (k) { return '<tr><th scope="row">' + esc(k[0].toUpperCase() + k.slice(1)) + "</th><td>" + esc((m.values || {})[k]) + " " + esc(m.unit || "in") + "</td></tr>"; }).join("") + "</tbody></table>" : "<p>No measurements on file. Custom suits need them before you can order.</p>") +
        '<a class="btn btn-ghost btn-sm" href="measure-suit.html">' + (a.measurements_complete ? "Update measurements" : "Add measurements") + "</a></div></section>" +
        '<section class="box"><div class="bh"><svg class="i"><use href="#lockic"/></svg>Password</div><div class="bb"><form novalidate id="pw">' +
        '<div class="frow"><label for="pw-c">Current password</label><input class="field" id="pw-c" type="password" autocomplete="current-password"></div>' +
        '<div class="frow"><label for="pw-n">New password <small>12+ characters</small></label><input class="field" id="pw-n" type="password" autocomplete="new-password"></div>' +
        '<div class="frow"><label for="pw-r">Repeat new password</label><input class="field" id="pw-r" type="password" autocomplete="new-password"></div>' +
        '<p class="formerr" id="pw-err" role="alert"></p><button class="btn btn-solid btn-sm" type="submit">Change password</button><p class="okmsg" id="pw-ok" role="status"></p><p class="hint">Changing your password signs you out on other devices.</p></form>' +
        '<div class="ckbar"><button class="btn btn-ghost btn-sm" type="button" id="so2">Sign out</button></div></div></section></div></div>';
      $("#pf-ctry").onchange = function () { $("#pf-reg").innerHTML = regOpts(this.value, ""); };
      $("#pf").onsubmit = function (e) {
        e.preventDefault(); $("#pf-ok").textContent = ""; var err = $("#pf-err");
        if (!$("#pf-n").value.trim()) { err.textContent = "Enter your name."; $("#pf-n").focus(); return; }
        err.textContent = "";
        LV.req("PUT", "/api/store/account", { full_name: $("#pf-n").value.trim(), phone: $("#pf-p").value.trim() || null, company: $("#pf-c").value.trim() || null, marketing: $("#pf-m").checked,
          address: { line1: $("#pf-l1").value.trim(), line2: $("#pf-l2").value.trim(), city: $("#pf-city").value.trim(), region: $("#pf-reg").value, postal: $("#pf-zip").value.trim(), country: $("#pf-ctry").value } })
          .then(function (r) { acct = r; LV.refreshMe().catch(function () { }); $("#pf-ok").textContent = "Saved."; }, function (x) { err.textContent = x.message; });
      };
      $("#pw").onsubmit = function (e) {
        e.preventDefault(); var err = $("#pw-err"); $("#pw-ok").textContent = "";
        if ($("#pw-n").value.length < 12) { err.textContent = "Use at least 12 characters."; return; }
        if ($("#pw-n").value !== $("#pw-r").value) { err.textContent = "New passwords don’t match."; return; }
        err.textContent = "";
        LV.req("POST", "/api/store/account/password", { current: $("#pw-c").value, new: $("#pw-n").value }).then(function (t) {
          window.HoodooApi.setToken(t.access_token, true); $("#pw").reset(); $("#pw-ok").textContent = "Password changed. Other devices are signed out.";
        }, function (x) { err.textContent = x.message; });
      };
      $("#so2").onclick = function () { LV.signOut().then(function () { location.href = "portal-login.html"; }); };
    };
    R.verify = function () {
      var tok = new URLSearchParams(location.search).get("token") || "";
      $("#pt-main").innerHTML = '<div class="state"><div class="spinner" aria-hidden="true"></div><p>Confirming your email…</p></div>';
      LV.req("POST", "/api/store/account/verify", { token: tok }).then(function () {
        $("#pt-main").innerHTML = '<div class="state"><svg class="i"><use href="#badge"/></svg><h3>Email confirmed</h3><p>You can place orders now.</p><a class="btn btn-solid btn-sm" href="' + (session ? "shop.html" : "portal-login.html") + '">' + (session ? "Go to the shop" : "Sign in") + "</a></div>";
      }, function (x) { $("#pt-main").innerHTML = '<div class="state err"><svg class="i"><use href="#alert"/></svg><h3>We couldn’t confirm that link</h3><p>' + esc(x.message) + '</p><a class="btn btn-ghost btn-sm" href="portal.html">My account</a></div>'; });
    };
    R.reset = function () {
      var tok = new URLSearchParams(location.search).get("token") || "";
      $("#pt-main").innerHTML = '<div class="auth" style="grid-template-columns:minmax(0,520px)"><section class="box"><div class="bh"><svg class="i"><use href="#lockic"/></svg>Choose a new password</div><div class="bb"><form novalidate id="rp">' +
        '<div class="frow"><label for="rp-n">New password <small>12+ characters</small></label><input class="field" id="rp-n" type="password" autocomplete="new-password"></div>' +
        '<div class="frow"><label for="rp-r">Repeat new password</label><input class="field" id="rp-r" type="password" autocomplete="new-password"></div>' +
        '<p class="formerr" id="rp-err" role="alert"></p><button class="btn btn-solid" type="submit" style="width:100%;justify-content:center">Save new password</button></form><div id="rp-ok" hidden></div></div></section></div>';
      $("#rp").onsubmit = function (e) {
        e.preventDefault(); var err = $("#rp-err"), p = $("#rp-n").value;
        if (!tok) { err.textContent = "This page needs the link from your reset email."; return; }
        if (p.length < 12) { err.textContent = "Use at least 12 characters."; return; }
        if (p !== $("#rp-r").value) { err.textContent = "Passwords don’t match."; return; }
        LV.req("POST", "/api/auth/reset-password", { token: tok, password: p }).then(function () {
          $("#rp").hidden = true; var ok = $("#rp-ok"); ok.hidden = false; ok.innerHTML = '<div class="state"><svg class="i"><use href="#badge"/></svg><h3>Password updated</h3><a class="btn btn-solid btn-sm" href="portal-login.html">Sign in</a></div>';
        }, function (x) { err.textContent = x.message; });
      };
    };
  }
  function render() { R[page](); }
  if (LIVE && page !== "login" && page !== "verify" && page !== "reset") {
    $("#pt-main").innerHTML = '<div class="state"><div class="spinner" aria-hidden="true"></div><p>Loading your account…</p></div>';
    LV.refreshMe().then(function (me) {
      session = { email: me.email, name: me.full_name || "", role: me.role };
      return Promise.all([LV.orders(), LV.req("GET", "/api/store/account"), LV.req("GET", "/api/store/account/together").catch(function () { return both; })]);
    }).then(function (res) { liveOrders = res[0]; acct = res[1]; both = res[2]; render(); }, function (e) {
      if (e.status === 401) { location.replace("portal-login.html?next=" + encodeURIComponent(location.pathname.split("/").pop() + location.search)); return; }
      $("#pt-main").innerHTML = '<div class="state err"><svg class="i"><use href="#alert"/></svg><h3>We couldn’t load your account</h3><p>' + esc(e.message) + '</p><a class="btn btn-ghost btn-sm" href="">Try again</a></div>';
    });
  } else render();
})();
