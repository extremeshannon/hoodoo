/* Hoodoo AK store mockup — listing, search, filters, product buy box, tabs.
   Product data comes from js/catalog.js (snapshot of data/catalog.json + data/shipping.json). */
(function () {
  "use strict";
  var D = window.HAK || { products: [], shipping: {} };
  var P = D.products;
  var byId = {};
  P.forEach(function (p) { byId[p.id] = p; });
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var money = function (n) { return "$" + (Math.round(n * 100) / 100).toFixed(n % 1 ? 2 : 0); };
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var SWATCH = { black: "#111418", white: "#f2f4f6", heather: "#5d6b78", navy: "#1b2a4a", natural: "#e8dcc4", charcoal: "#3a3f45", royal: "#2456c8", "athletic-heather": "#9aa0a6", blaze: "#ff6a13" };
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var preview = "normal";

  /* ---------- helpers ---------- */
  function group(p, kind) {
    return (p.groups || []).filter(function (g) { return kind === "color" ? /^color/i.test(g.label) : g.id === kind; })[0];
  }
  function fromPrice(p) {
    var min = p.base;
    (p.groups || []).forEach(function (g) {
      if (g.required) min += Math.min.apply(null, g.choices.map(function (c) { return c.priceAdjust || 0; }));
    });
    return min;
  }
  function avail(p) { return p.mto ? "mto" : "stock"; }
  function availLabel(p) { return p.mto ? "Made to order" : "Available"; }
  function sizeKey(label) { return label.replace(/^Adult\s+/i, ""); }
  function toast(msg) {
    var t = $(".toast");
    if (t) t.remove();
    t = document.createElement("div");
    t.className = "toast"; t.setAttribute("role", "status"); t.innerHTML = msg;
    document.body.appendChild(t);
    setTimeout(function () { t.remove(); }, 4200);
  }
  /* ---------- mockup cart (localStorage; the live site uses the server cart) ---------- */
  var CK = "hak-cart-v1";
  var HAKCart = window.HAKCart = {
    get: function () { try { return JSON.parse(localStorage.getItem(CK) || "[]"); } catch (e) { return []; } },
    set: function (lines) { try { localStorage.setItem(CK, JSON.stringify(lines)); } catch (e) { return false; } HAKCart.badge(); return true; },
    add: function (line) {
      var lines = HAKCart.get(), sig = JSON.stringify([line.product, line.sel, line.addons, line.design && line.design.id, line.design && line.design.rev]);
      var hit = lines.filter(function (l) { return JSON.stringify([l.product, l.sel, l.addons, l.design && l.design.id, l.design && l.design.rev]) === sig; })[0];
      if (hit) hit.qty = Math.min(999, hit.qty + line.qty); else { line.key = "L" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); lines.push(line); }
      return HAKCart.set(lines);
    },
    count: function () { return HAKCart.get().reduce(function (n, l) { return n + l.qty; }, 0); },
    badge: function () { var n = HAKCart.count(); $$(".iconbtn .count").forEach(function (c) { c.textContent = String(n); }); $$('a.iconbtn[aria-label="Cart"]').forEach(function (a) { a.setAttribute("href", "checkout-cart.html"); a.setAttribute("aria-label", "Cart, " + n + " item" + (n === 1 ? "" : "s")); }); },
    unit: function (line) {
      var p = byId[line.product]; if (!p) return null;
      var u = line.addonOnly ? 0 : p.base;
      if (!line.addonOnly) (p.groups || []).forEach(function (g) { var c = g.choices.filter(function (x) { return x.id === (line.sel || {})[g.id]; })[0]; if (c) u += c.priceAdjust || 0; });
      (line.addons || []).forEach(function (id) { var a = p.addons.filter(function (x) { return x.id === id; })[0]; if (a) u += a.price; });
      return u;
    },
  };
  HAKCart.badge();
  /* ---------- saved cart (signed-in customers on the live site) ----------
     A copy of the cart is saved to the account so it follows them to other devices and so the store can send a
     "you left something in your cart" reminder. Prices in the copy are for display only. */
  (function () {
    var LV = window.HAKLive;
    if (!window.HAK_LIVE || !LV) return;
    function me() { var s = LV.session(); return s && s.role === "customer" ? s : null; }
    var timer = null, setRaw = HAKCart.set;
    function push() {
      if (!me()) return;
      var lines = HAKCart.get().slice(0, 40).map(function (l) {
        var u = HAKCart.unit(l);
        return { name: String(l.name || "").slice(0, 160), qty: l.qty || 0, unit: u == null ? null : u, label: (l.design && l.design.summary) || "",
          img: String(l.img || "").slice(0, 300), href: String(l.href || "").slice(0, 300), raw: l };
      });
      LV.req("PUT", "/api/store/cart/saved", { lines: lines }).catch(function () { });
    }
    HAKCart.set = function (lines) { var ok = setRaw(lines); clearTimeout(timer); timer = setTimeout(push, 2500); return ok; };
    // Signed in with an empty cart on this device: bring back the cart saved on the account (from a reminder link or another device).
    if (me() && HAKCart.count() === 0) {
      LV.req("GET", "/api/store/cart/saved").then(function (r) {
        var lines = (r && r.lines || []).filter(function (l) { return l && l.product && l.qty > 0; });
        lines.forEach(function (l) { var p = byId[l.product] || {}; if (!l.img && p.img) l.img = p.img; if (!l.href && p.href) l.href = p.href; if (!l.key) l.key = "L" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); });
        if (lines.length && HAKCart.count() === 0) { setRaw(lines); if (HAKCart.count() > 0 && /checkout-cart\.html/.test(location.pathname)) location.reload(); }
      }, function () { });
    }
  })();
  function bumpCart() { HAKCart.badge(); }

  /* ---------- header: mobile menu ---------- */
  var menu = $(".menu-btn");
  if (menu) {
    menu.setAttribute("aria-expanded", "false");
    menu.addEventListener("click", function (e) {
      e.preventDefault();
      var top = $(".top"); var open = !top.classList.contains("nav-open");
      top.classList.toggle("nav-open", open); menu.setAttribute("aria-expanded", String(open));
      if (open) { var f = $(".top .nav a"); if (f) f.focus(); }
    });
    var closeMenu = function (refocus) {
      var top = $(".top"); if (!top || !top.classList.contains("nav-open")) return;
      top.classList.remove("nav-open"); menu.setAttribute("aria-expanded", "false"); if (refocus) menu.focus();
    };
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeMenu(true); });
    document.addEventListener("click", function (e) {
      if (e.target.closest(".top .nav a")) closeMenu(false);
      else if (!e.target.closest(".top")) closeMenu(false);
    });
  }

  /* ---------- 009 mobile bottom nav ---------- */
  (function () {
    if (document.querySelector(".mbar")) return;
    var f = location.pathname.split("/").pop() || "index.html";
    var sec = /^(shop|category|product|paw-covers|skydiving|custom-jerseys|checkout)/.test(f) ? "shop" :
      /^(design-studio|studio|measure)/.test(f) ? "design" : /^portal/.test(f) ? "account" : f === "index.html" ? "home" : "";
    var items = [["home", "index.html", "home", "Home"], ["shop", "shop.html", "cart", "Shop"], ["design", "design-studio.html", "design", "Design"], ["account", "portal.html", "user", "Account"]];
    var nav = document.createElement("nav"); nav.className = "mbar"; nav.setAttribute("aria-label", "Quick navigation");
    nav.innerHTML = "<ul>" + items.map(function (i) {
      return '<li><a href="' + i[1] + '"' + (sec === i[0] ? ' aria-current="page"' : "") + '><svg class="i" aria-hidden="true"><use href="#' + i[2] + '"/></svg><span>' + i[3] + "</span></a></li>";
    }).join("") + "</ul>";
    document.body.appendChild(nav); document.body.classList.add("has-mbar");
  })();

  /* ---------- product card ---------- */
  function card(p) {
    var colors = group(p, "color");
    var dots = colors ? '<div class="dots" aria-label="Colors: ' + esc(colors.choices.map(function (c) { return c.label; }).join(", ")) + '">' +
      colors.choices.map(function (c) { return '<span style="background:' + (SWATCH[c.id] || "#555") + '" title="' + esc(c.label) + '"></span>'; }).join("") + "</div>" : "";
    var na = preview === "unavailable";
    var cust = p.customize ? '<a class="btn btn-ghost btn-sm" href="' + p.customize + '">Customize</a>' : "";
    return '<article class="pcard">' +
      (p.badge ? '<span class="badge">' + esc(p.badge) + "</span>" : "") +
      '<a class="ph" href="' + p.href + '" tabindex="-1" aria-hidden="true"><img src="' + p.img + '" alt="" loading="lazy"></a>' +
      '<span class="concept-tag">Concept image</span>' +
      '<div class="pbody"><h3><a href="' + p.href + '">' + esc(p.name) + "</a></h3>" +
      '<p class="sub">' + esc(p.short) + "</p>" + dots +
      '<div class="prow"><span class="price"><small>From </small>' + money(fromPrice(p)) + "</span>" +
      (na ? '<span class="stock na">Unavailable</span>' : '<span class="stock ' + (p.mto ? "mto" : "") + '">' + availLabel(p) + "</span>") + "</div>" +
      '<div class="pact">' + cust + (na ? '<a class="btn btn-solid btn-sm" aria-disabled="true" role="link">Unavailable</a>' : '<a class="btn btn-solid btn-sm" href="' + p.href + '">Choose options</a>') + "</div>" +
      "</div></article>";
  }

  /* ---------- listings ---------- */
  var list = $("[data-list]");
  if (list) initList(list);

  function initList(root) {
    var scope = root.getAttribute("data-list");
    var only = (root.getAttribute("data-ids") || "").split(",").filter(Boolean);
    var base = P.filter(function (p) {
      if (only.length) return only.indexOf(p.id) > -1;
      return scope === "all" || p.cat === scope;
    });
    var grid = $("#grid"), count = $("#count"), stateBox = $("#state"), fbox = $("#filter-body");
    var sortSel = $("#sort"), q = $("#q");
    var S = { type: [], size: [], color: [], avail: [], min: "", max: "", q: "", sort: "featured" };
    var params = new URLSearchParams(location.search);
    if (q) { S.q = params.get("q") != null ? params.get("q") : (q.value || ""); q.value = S.q; }
    if (params.get("type")) S.type = [params.get("type")];

    // build filter options with counts
    function tally(fn) {
      var m = {}, order = [];
      base.forEach(function (p) { fn(p).forEach(function (k) { if (!m[k[0]]) { m[k[0]] = { label: k[1], n: 0, extra: k[2] }; order.push(k[0]); } m[k[0]].n++; }); });
      return order.map(function (k) { return { key: k, label: m[k].label, n: m[k].n, extra: m[k].extra }; });
    }
    var types = tally(function (p) { return [[p.type, p.type]]; });
    var sizes = tally(function (p) { var g = group(p, "size"); return g ? g.choices.map(function (c) { var k = sizeKey(c.label); return [k, k]; }) : []; });
    var colors = tally(function (p) { var g = group(p, "color"); return g ? g.choices.map(function (c) { return [c.id, c.label, SWATCH[c.id]]; }) : []; });
    var avails = tally(function (p) { return [[avail(p), availLabel(p)]]; });
    var uid = 0;
    function checks(name, opts) {
      return '<div class="opts">' + opts.map(function (o) {
        var id = "f" + (++uid);
        return '<label class="chk" for="' + id + '"><input type="checkbox" id="' + id + '" name="' + name + '" value="' + esc(o.key) + '"' + (S[name].indexOf(o.key) > -1 ? " checked" : "") + '> ' + esc(o.label) + ' <span class="n">(' + o.n + ")</span></label>";
      }).join("") + "</div>";
    }
    function sws(opts) {
      return '<div class="sw-opts" role="group" aria-label="Color">' + opts.map(function (o) {
        return '<label class="sw" title="' + esc(o.label) + '"><input type="checkbox" name="color" value="' + esc(o.key) + '" aria-label="' + esc(o.label) + " (" + o.n + ')"><span style="background:' + (o.extra || "#555") + '"></span></label>';
      }).join("") + "</div>";
    }
    var chev = '<svg class="i"><use href="#chev"/></svg>';
    var html = "";
    if (types.length > 1) html += '<details open><summary>Product type ' + chev + "</summary>" + checks("type", types) + "</details>";
    if (sizes.length) html += '<details open><summary>Size ' + chev + "</summary>" + checks("size", sizes) + "</details>";
    if (colors.length) html += '<details open><summary>Color ' + chev + "</summary>" + sws(colors) + "</details>";
    html += '<details open><summary>Price ' + chev + '</summary><div class="price-in"><label class="sr" for="pmin">Minimum price</label><input class="field" id="pmin" inputmode="numeric" placeholder="$ min"><span aria-hidden="true">to</span><label class="sr" for="pmax">Maximum price</label><input class="field" id="pmax" inputmode="numeric" placeholder="$ max"></div></details>';
    if (avails.length > 1) html += '<details open><summary>Availability ' + chev + "</summary>" + checks("avail", avails) + "</details>";
    fbox.innerHTML = html;

    fbox.addEventListener("change", function (e) {
      var t = e.target;
      if (t.type === "checkbox") {
        var arr = S[t.name]; var i = arr.indexOf(t.value);
        if (t.checked && i < 0) arr.push(t.value); if (!t.checked && i > -1) arr.splice(i, 1);
      }
      render();
    });
    fbox.addEventListener("input", function (e) {
      if (e.target.id === "pmin") S.min = e.target.value.replace(/[^\d.]/g, "");
      if (e.target.id === "pmax") S.max = e.target.value.replace(/[^\d.]/g, "");
      render();
    });
    if (sortSel) sortSel.addEventListener("change", function () { S.sort = sortSel.value; render(); });
    var form = $("#searchform");
    if (form) form.addEventListener("submit", function (e) { e.preventDefault(); S.q = q.value.trim(); history.replaceState(null, "", "?q=" + encodeURIComponent(S.q)); render(); });
    if (q) q.addEventListener("input", function () { S.q = q.value.trim(); syncChips(); render(); });
    var clr = $("#q-clear");
    if (clr) clr.addEventListener("click", function () { q.value = ""; S.q = ""; q.focus(); syncChips(); render(); });
    $$("[data-q]").forEach(function (b) { b.addEventListener("click", function () { q.value = b.getAttribute("data-q"); S.q = q.value; syncChips(); render(); }); });
    function syncChips() { $$("[data-q]").forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-q") === S.q)); }); }
    syncChips();
    $$("[data-clear]").forEach(function (b) { b.addEventListener("click", clearAll); });
    function clearAll() {
      S.type = []; S.size = []; S.color = []; S.avail = []; S.min = ""; S.max = "";
      $$("input[type=checkbox]", fbox).forEach(function (c) { c.checked = false; });
      $$("#pmin,#pmax").forEach(function (i) { i.value = ""; });
      render();
    }

    function matchQ(p, qq) {
      if (!qq) return true;
      var hay = (p.name + " " + p.short + " " + p.type + " " + p.sku + " " + (p.keywords || "")).toLowerCase();
      return qq.toLowerCase().split(/\s+/).every(function (w) { return hay.indexOf(w.replace(/s$/, "")) > -1; });
    }
    function filtered() {
      var out = base.filter(function (p) {
        if (S.type.length && S.type.indexOf(p.type) < 0) return false;
        if (S.size.length) { var g = group(p, "size"); if (!g || !g.choices.some(function (c) { return S.size.indexOf(sizeKey(c.label)) > -1; })) return false; }
        if (S.color.length) { var cg = group(p, "color"); if (!cg || !cg.choices.some(function (c) { return S.color.indexOf(c.id) > -1; })) return false; }
        if (S.avail.length && S.avail.indexOf(avail(p)) < 0) return false;
        var fp = fromPrice(p);
        if (S.min !== "" && fp < +S.min) return false;
        if (S.max !== "" && fp > +S.max) return false;
        return matchQ(p, S.q);
      });
      if (S.sort === "price-asc") out.sort(function (a, b) { return fromPrice(a) - fromPrice(b); });
      if (S.sort === "price-desc") out.sort(function (a, b) { return fromPrice(b) - fromPrice(a); });
      if (S.sort === "name") out.sort(function (a, b) { return a.name.localeCompare(b.name); });
      return out;
    }
    function nActive() { return S.type.length + S.size.length + S.color.length + S.avail.length + (S.min ? 1 : 0) + (S.max ? 1 : 0); }
    function showState(kind) {
      var html = "";
      if (kind === "loading") {
        stateBox.hidden = true; grid.hidden = false; grid.setAttribute("aria-busy", "true");
        grid.innerHTML = new Array(Math.min(base.length || 4, 8) + 1).join('<div class="skel" aria-hidden="true"><i></i><i></i><i></i></div>');
        count.innerHTML = "Loading products…"; return;
      }
      grid.removeAttribute("aria-busy");
      if (kind === "empty") html = '<svg class="i"><use href="#search"/></svg><h3>No matching products</h3><p>Nothing in the catalog matches ' + (S.q ? "“" + esc(S.q) + "” with " : "") + 'these filters. Try fewer filters or a different search.</p><button class="btn btn-ghost btn-sm" type="button" data-reset>Clear filters</button>';
      if (kind === "error") html = '<svg class="i"><use href="#alert"/></svg><h3>Products didn\'t load</h3><p>We couldn\'t reach the catalog. Check your connection and try again.</p><button class="btn btn-ghost btn-sm" type="button" data-retry>Try again</button>';
      stateBox.className = "state" + (kind === "error" ? " err" : "");
      stateBox.innerHTML = html; stateBox.hidden = false; grid.hidden = true;
      var r = $("[data-reset]", stateBox); if (r) r.addEventListener("click", function () { if (q) { q.value = ""; S.q = ""; } clearAll(); });
      var t = $("[data-retry]", stateBox); if (t) t.addEventListener("click", function () { preview = "normal"; var ps = $("#preview-state"); if (ps) ps.value = "normal"; boot(); });
    }
    function render() {
      var fo = $(".filter-open .n"); if (fo) fo.textContent = nActive() ? "(" + nActive() + ")" : "";
      if (preview === "loading") return showState("loading");
      if (preview === "error") { count.textContent = ""; return showState("error"); }
      var items = preview === "empty" ? [] : filtered();
      count.innerHTML = items.length ? "Showing <b>" + items.length + "</b> of " + base.length + " product" + (base.length === 1 ? "" : "s") + (S.q ? " for “" + esc(S.q) + "”" : "") : "0 products" + (S.q ? " for “" + esc(S.q) + "”" : "");
      if (!items.length) return showState("empty");
      stateBox.hidden = true; grid.hidden = false;
      grid.innerHTML = items.map(card).join("");
    }
    function boot() { showState("loading"); setTimeout(render, reduce ? 0 : 450); }
    root._render = render; root._boot = boot;
    boot();

    // filter drawer (mobile)
    var panel = $("#filters"), opener = $(".filter-open"), closer = $(".drawer-close"), bd;
    function openDrawer() {
      panel.classList.add("open"); panel.setAttribute("role", "dialog"); panel.setAttribute("aria-modal", "true");
      opener.setAttribute("aria-expanded", "true");
      bd = document.createElement("div"); bd.className = "backdrop"; bd.addEventListener("click", closeDrawer); document.body.appendChild(bd);
      document.body.style.overflow = "hidden"; setTimeout(function () { closer.focus(); }, 60);
    }
    function closeDrawer() {
      if (!panel.classList.contains("open")) return;
      panel.classList.remove("open"); panel.removeAttribute("role"); panel.removeAttribute("aria-modal");
      opener.setAttribute("aria-expanded", "false"); if (bd) bd.remove(); document.body.style.overflow = ""; opener.focus();
    }
    if (opener) opener.addEventListener("click", openDrawer);
    if (closer) closer.addEventListener("click", closeDrawer);
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeDrawer();
      if (e.key === "Tab" && panel.classList.contains("open")) {
        var f = $$("button, input, select, summary, a[href]", panel).filter(function (el) { return el.offsetParent !== null; });
        if (!f.length) return;
        if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
        else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
      }
    });
  }

  /* ---------- featured rows (shop dashboard, related) ---------- */
  $$("[data-cards]").forEach(function (el) {
    el.innerHTML = el.getAttribute("data-cards").split(",").map(function (id) { return byId[id] ? card(byId[id]) : ""; }).join("");
  });

  /* ---------- product detail ---------- */
  var buy = $("#buy");
  if (buy) initBuy(buy);

  function initBuy(root) {
    var id = root.getAttribute("data-product") || new URLSearchParams(location.search).get("id") || "jersey-pro-sub";
    var p = byId[id];
    if (!p && id.indexOf("slot:") === 0) p = D.products.filter(function (x) { return x.slot === id.slice(5); })[0];
    if (!p && window.HAK_LIVE) {
      root.innerHTML = '<div class="state"><svg class="i"><use href="#cart"/></svg><h3>Not in the store yet</h3><p>This product isn’t available to order online right now. Ask us about it and we’ll quote it for you.</p><div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center"><a class="btn btn-solid btn-sm" href="request-quote.html">Request a quote</a><a class="btn btn-ghost btn-sm" href="shop.html">Back to the shop</a></div></div>';
      return;
    }
    if (p && p.measurements) {
      root.insertAdjacentHTML("beforebegin", '<div class="note-band" role="note" style="margin-bottom:12px"><svg class="i"><use href="#ruler"/></svg><span><b>Made to your measurements.</b> This product needs your body measurements before you can check out. <a class="lnk" href="measure-suit.html">Add or check your measurements</a>.</span></div>');
    }
    if (!p) {
      root.innerHTML = '<div class="state err"><svg class="i"><use href="#alert"/></svg><h3>Product not found</h3><p>This item isn\'t in the catalog.</p><a class="btn btn-ghost btn-sm" href="shop.html">Back to the shop</a></div>';
      return;
    }
    // generic product page fills its own text
    $$("[data-fill]").forEach(function (el) {
      var k = el.getAttribute("data-fill");
      if (k === "name") el.textContent = p.name;
      if (k === "summary") el.textContent = p.summary;
      if (k === "type") el.textContent = p.type;
      if (k === "sku") el.textContent = p.sku;
      if (k === "crumb-cat") { el.textContent = p.catName; el.href = p.catHref; }
    });
    if ($("[data-fill=name]")) document.title = p.name + " | Hoodoo AK Shop";
    var gal = $("#gallery");
    if (gal && !gal.children.length) {
      var imgs = p.imgs && p.imgs.length ? p.imgs : [p.img];
      gal.innerHTML = '<div class="main"><img id="gmain" src="' + imgs[0] + '" alt="Concept image of the ' + esc(p.name) + '"><span class="concept-tag">Concept image — product photos to come</span></div>' +
        (imgs.length > 1 ? '<div class="thumbs" role="group" aria-label="Product images">' + imgs.map(function (s, i) {
          return '<button type="button" aria-pressed="' + (i === 0) + '" aria-label="Show image ' + (i + 1) + ' of ' + imgs.length + '"><img src="' + s + '" alt=""></button>';
        }).join("") + "</div>" : "");
      $$(".thumbs button", gal).forEach(function (b, i) {
        b.addEventListener("click", function () {
          $("#gmain").src = imgs[i];
          $$(".thumbs button", gal).forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
        });
      });
    }

    /* What a choice adds to the price. Some need a quote first (app/storefront_guide.py), so they never look free. */
    function extra(c) { return c.quote ? " (needs a quote)" : c.priceAdjust ? " (" + (c.priceAdjust > 0 ? "+" : "−") + money(Math.abs(c.priceAdjust)) + ")" : ""; }
    var html = '<form novalidate><div class="bigprice"><span id="unit">' + money(fromPrice(p)) + '</span><small id="unit-note">' + (p.groups.some(function (g) { return g.choices.some(function (c) { return c.priceAdjust; }); }) ? "starting price" : "each") + "</small></div>" +
      '<p class="stock ' + (p.mto ? "mto" : "") + '" id="stockline">' + (p.mto ? "Made to order — built after you order" : "Available") + "</p>";
    var zones = p.colors || [];  // fabric colors from the Shop Guide; they don't change the price
    zones.forEach(function (z) {
      html += '<fieldset><legend>' + esc(z.label) + ' color <span class="swname" data-zone="' + esc(z.zone) + '"></span></legend><div class="swrow">' +
        z.colors.map(function (c, i) { return '<label class="sw" title="' + esc(c[1]) + '"><input type="radio" name="color:' + esc(z.zone) + '" value="' + esc(c[0]) + '" aria-label="' + esc(c[1]) + '"' + (c[0] === z.default || (i === 0 && !z.colors.some(function (x) { return x[0] === z.default; })) ? " checked" : "") + '><span style="background:' + esc(c[2]) + '"></span></label>'; }).join("") + "</div></fieldset>";
    });
    if (p.guide) html += '<p style="margin:0 0 16px"><a class="btn btn-ghost" href="' + esc(p.guide) + '">See it in 3D</a></p>';
    p.groups.forEach(function (g) {
      var isColor = /^color/i.test(g.label);
      var nm = "g-" + g.id;
      if (g.id === "size" && g.choices.length > 4) {
        html += '<div class="lbl-wrap" style="margin-bottom:16px"><label class="lbl" for="' + nm + '">' + esc(g.label) + (g.required ? "" : " <small>(optional)</small>") + '</label><select class="field" id="' + nm + '" name="' + g.id + '"' + (g.required ? " required" : "") + '><option value="">Select ' + esc(g.label.toLowerCase()) + "</option>" +
          g.choices.map(function (c) { return '<option value="' + c.id + '">' + esc(c.label) + extra(c) + "</option>"; }).join("") + "</select></div>";
      } else if (isColor) {
        html += '<fieldset><legend>' + esc(g.label) + ' <span class="swname" id="' + nm + '-name"></span></legend><div class="swrow">' +
          g.choices.map(function (c) { return '<label class="sw" title="' + esc(c.label) + '"><input type="radio" name="' + g.id + '" value="' + c.id + '" aria-label="' + esc(c.label) + extra(c) + '"' + (g.required ? " required" : "") + '><span style="background:' + (SWATCH[c.id] || "#555") + '"></span></label>'; }).join("") + "</div></fieldset>";
      } else {
        html += '<fieldset><legend>' + esc(g.label) + "</legend><div class=\"pills\">" +
          g.choices.map(function (c, i) { return '<label class="pill"><input type="radio" name="' + g.id + '" value="' + c.id + '"' + (g.choices.length === 1 && i === 0 ? " checked" : "") + (g.required ? " required" : "") + "><span>" + esc(c.label) + extra(c) + "</span></label>"; }).join("") + "</div></fieldset>";
      }
    });
    if (p.addons.length) {
      html += '<fieldset><legend>Add-ons <small>(optional)</small></legend>' + p.addons.map(function (a) {
        return '<label class="addon"><input type="checkbox" name="addon" value="' + a.id + '"> ' + esc(a.label) + " <b>+" + money(a.price) + "</b></label>";
      }).join("") + "</fieldset>";
    }
    html += '<div class="qtyrow"><div><span class="lbl" id="qty-l">Quantity</span><div class="qty" role="group" aria-labelledby="qty-l"><button type="button" data-step="-1" aria-label="Decrease quantity">−</button><input id="qty" type="number" min="1" max="999" value="1" aria-label="Quantity"><button type="button" data-step="1" aria-label="Increase quantity">+</button></div></div>' +
      '<div class="total"><small>Item total</small><b id="total" aria-live="polite">' + money(fromPrice(p)) + "</b></div></div>" +
      '<p id="quotenote" role="status" style="margin:0 0 12px" hidden>We quote that choice first, so it isn’t in the total above. Request a quote or call 907.202.5634.</p><p class="formerr" id="formerr" role="alert"></p>' +
      '<div class="actions"><button class="btn btn-solid" type="submit"><svg class="i"><use href="#cart"/></svg> Add to cart</button><a class="btn btn-ghost" href="request-quote.html"><svg class="i"><use href="#file"/></svg> Request a quote</a></div>' +
      '<div class="ship-line"><span><svg class="i"><use href="#pin"/></svg>Free pickup in Wasilla</span><span><svg class="i"><use href="#truck"/></svg>Ships from Alaska — rates at checkout</span></div>' +
      (p.customize ? '<p style="margin:12px 0 0;font-size:14px;color:var(--muted)">Want your own colors or art? <a style="color:var(--cyan2);text-decoration:underline" href="' + p.customize + '">Open it in the 3D Design Studio</a>.</p>' : "") +
      "</form>";
    root.innerHTML = html;
    var form = $("form", root), qty = $("#qty", root);

    function picked(z) { var v = form.elements["color:" + z.zone].value; return (z.colors.filter(function (c) { return c[0] === v; })[0] || ["", ""])[1]; }
    function calc() {
      zones.forEach(function (z) { $('[data-zone="' + z.zone + '"]', root).textContent = "— " + picked(z); });
      var unit = p.base, chosenAll = true, quote = false;
      p.groups.forEach(function (g) {
        var v = (form.elements[g.id] || {}).value;
        var c = g.choices.filter(function (x) { return x.id === v; })[0];
        if (c && c.quote) quote = true;
        if (c) unit += c.priceAdjust || 0; else if (g.required) { chosenAll = false; unit += Math.min.apply(null, g.choices.map(function (x) { return x.priceAdjust || 0; })); }
        var nameEl = $("#g-" + g.id + "-name", root); if (nameEl) nameEl.textContent = c ? "— " + c.label : "";
      });
      $$("input[name=addon]:checked", form).forEach(function (cb) { unit += p.addons.filter(function (a) { return a.id === cb.value; })[0].price; });
      var n = Math.max(1, Math.min(999, parseInt(qty.value, 10) || 1));
      $("#unit", root).textContent = money(unit);
      $("#unit-note", root).textContent = chosenAll ? "each" : "starting price";
      $("#total", root).textContent = money(unit * n);
      $("#quotenote", root).hidden = !quote; $("button[type=submit]", form).hidden = quote;
      return { unit: unit, n: n, quote: quote };
    }
    form.addEventListener("change", function () { $("#formerr", root).textContent = ""; calc(); });
    qty.addEventListener("input", calc);
    $$("[data-step]", root).forEach(function (b) {
      b.addEventListener("click", function () { qty.value = Math.max(1, Math.min(999, (parseInt(qty.value, 10) || 1) + +b.getAttribute("data-step"))); calc(); });
    });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var missing = p.groups.filter(function (g) { return g.required && !(form.elements[g.id] || {}).value; });
      if (missing.length) {
        $("#formerr", root).textContent = "Choose " + missing.map(function (g) { return g.label.toLowerCase(); }).join(" and ") + " first.";
        var first = form.elements[missing[0].id]; (first.length ? first[0] : first).focus(); return;
      }
      var r = calc(), sel = {}; if (r.quote) return;
      p.groups.forEach(function (g) { var v = (form.elements[g.id] || {}).value; if (v) sel[g.id] = v; });
      var line = { product: p.id, name: p.name, img: p.img, href: p.href, sel: sel, addons: $$("input[name=addon]:checked", form).map(function (c) { return c.value; }), qty: r.n };
      if (zones.length) {  // the colors go on the order the same way as from the Shop Guide
        var text = zones.map(function (z) { return z.label + ": " + picked(z); }).join(", "), h = 7;
        for (var i = 0; i < text.length; i++) h = (h * 31 + text.charCodeAt(i)) >>> 0;
        line.design = { id: "C-" + h.toString(36).toUpperCase(), rev: 1, summary: text };
      }
      var ok = HAKCart.add(line);
      toast(ok ? "<b>Added to cart:</b> " + r.n + " × " + esc(p.name) + " — " + money(r.unit * r.n) + '<br><a href="checkout-cart.html" style="color:#43c3ff;text-decoration:underline">View cart &amp; check out</a>' : "<b>Couldn’t add to cart.</b> Browser storage is full or blocked.");
    });
    calc();
  }

  /* ---------- tabs ---------- */
  $$("[role=tablist]").forEach(function (tl) {
    var tabs = $$("[role=tab]", tl);
    function sel(t, focus) {
      tabs.forEach(function (x) {
        var on = x === t; x.setAttribute("aria-selected", String(on)); x.tabIndex = on ? 0 : -1;
        document.getElementById(x.getAttribute("aria-controls")).hidden = !on;
      });
      if (focus) t.focus();
    }
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () { sel(t); });
      t.addEventListener("keydown", function (e) {
        var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : null;
        if (j === null) return; e.preventDefault(); sel(tabs[(j + tabs.length) % tabs.length], true);
      });
    });
    sel(tabs[0]);
  });

  /* ---------- shipping table ---------- */
  $$("[data-shipping]").forEach(function (el) {
    var s = D.shipping; if (!s.zones) return;
    el.innerHTML = '<table class="tbl"><caption class="sr">Shipping rates</caption><thead><tr><th scope="col">Destination</th><th scope="col">First item</th></tr></thead><tbody>' +
      '<tr><td>Pickup — Wasilla</td><td>Free</td></tr>' +
      s.zones.map(function (z) { return "<tr><td>" + esc(z.label) + "</td><td>" + (z.quoted ? "Quoted" : money(z.price) + " + " + money(z.perAdditional) + " each add'l") + "</td></tr>"; }).join("") +
      "</tbody></table>";
  });

  /* ---------- mockup state preview ---------- */
  var ps = $("#preview-state");
  if (ps) ps.addEventListener("change", function () {
    preview = ps.value;
    var l = $("[data-list]");
    if (l && l._render) l._render();
    $$("[data-cards]").forEach(function (el) { el.innerHTML = el.getAttribute("data-cards").split(",").map(function (id) { return byId[id] ? card(byId[id]) : ""; }).join(""); });
  });
})();

/* Live site: equipment lists come from the shop register (window.HAK_MFG.equipment). */
(function () {
  if (!window.HAK_LIVE || !window.HAK_MFG || !Array.isArray(window.HAK_MFG.equipment)) return;
  var EQ = window.HAK_MFG.equipment;
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var CAT = { sewing: "Sewing", serger: "Serger / overlock", coverstitch: "Cover stitch", sublimation_printer: "Dye-sublimation printer" };
  document.querySelectorAll("[data-eqtotal]").forEach(function (el) { el.textContent = EQ.length; });
  document.querySelectorAll("details .eqlist").forEach(function (ul) {
    ul.innerHTML = EQ.map(function (e) { return '<li><svg class="i"><use href="#' + (e.category === "sublimation_printer" ? "drop" : "needle") + '"/></svg><span>' + esc(e.name) + "<small>" + esc(CAT[e.category] || e.category) + "</small></span></li>"; }).join("");
  });
  document.querySelectorAll("[data-eqcat]").forEach(function (sec) {
    var items = EQ.filter(function (e) { return e.category === sec.getAttribute("data-eqcat"); });
    var n = sec.querySelector("[data-eqn]"); if (n) n.textContent = items.length;
    var ul = sec.querySelector(".eqlist"); if (ul) ul.innerHTML = items.map(function (e) { return "<li><span>" + esc(e.name) + "</span></li>"; }).join("");
  });
  var grid = document.querySelector(".eqgrid");
  if (grid) {
    var shown = {}; grid.querySelectorAll("[data-eqcat]").forEach(function (s) { shown[s.getAttribute("data-eqcat")] = 1; });
    var extra = {}; EQ.forEach(function (e) { if (!shown[e.category]) (extra[e.category] = extra[e.category] || []).push(e); });
    Object.keys(extra).forEach(function (c) {
      var label = CAT[c] || c.replace(/_/g, " ").replace(/^./, function (x) { return x.toUpperCase(); });
      grid.insertAdjacentHTML("beforeend", '<section class="card eqcat" data-eqcat="' + esc(c) + '"><h3><svg class="i"><use href="#gear"/></svg>' + esc(label) + ' <small class="muted">(' + extra[c].length + ')</small></h3><ul class="eqlist">' + extra[c].map(function (e) { return "<li><span>" + esc(e.name) + "</span></li>"; }).join("") + "</ul></section>");
    });
  }
})();
