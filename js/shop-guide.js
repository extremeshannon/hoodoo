/* Guided shop page. Steps and prices: window.HAK_GUIDE (app/storefront_guide.py). Cart: window.HAKCart (js/store.js). */
const G = window.HAK_GUIDE || { lines: [], palettes: {}, staff: false };
const host = document.getElementById("guide");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (n) => (n < 0 ? "−$" : "$") + Math.abs(n).toFixed(Math.round(n * 100) % 100 ? 2 : 0);
const icon = (n) => '<svg class="i" aria-hidden="true"><use href="#' + n + '"/></svg>';
const NONE = new Set(["STANDARD", "NONE", "NO", "N", "STOCK"]);
/* The pictures in img/store are drawings of an idea, not photos of the product, and say so. */
const concept = (src) => (src.startsWith("img/store/") ? '<span class="concept-tag">Concept image</span>' : "");
let viewer = null, turn = 0, first = true;

/* ---------- which step are we on ---------- */
function locate() {
  const trail = []; let level = G.lines, img = "";
  const parts = (new URLSearchParams(location.search).get("p") || "").split("/").filter(Boolean);
  // addresses from before the landing pages (wing-covers/...) still work
  if (parts.length && !level.some((x) => x.slug === parts[0])) { const up = level.find((x) => x.landing && x.children.some((k) => k.slug === parts[0])); if (up) parts.unshift(up.slug); }
  for (const slug of parts) {
    const n = level.find((x) => x.slug === slug); if (!n) break;
    if (trail.length === 1 && trail[0].landing) img = "";  // a landing page's picture isn't of everything under it
    img = n.img || img; trail.push({ ...n, img, own: n.img }); level = n.children || [];  // a copy, so a visit never changes the tiles
  }
  return trail;
}
/* A step with a single choice isn't a choice, so go straight through it. */
function settle(n) { while (n.children && n.children.length === 1) n = n.children[0]; return n; }
function go(path) { history.pushState(null, "", "shop-guide.html" + (path ? "?p=" + encodeURIComponent(path).replace(/%2F/g, "/") : "")); render(); }
addEventListener("popstate", render);

function crumbs(trail) {
  // a step with one choice was skipped, so it is named but not a link
  const shown = trail, skipped = (n) => !n.landing && n.children && n.children.length < 2;
  return '<nav class="g-crumbs" aria-label="Your choices"><button type="button" data-go="">Shop</button>' + shown.map((n, i) => icon("chevr") + (i === shown.length - 1 ? '<b aria-current="page">' + esc(n.title) + "</b>" : skipped(n) ? "<span>" + esc(n.title) + "</span>" : '<button type="button" data-go="' + esc(n.path) + '">' + esc(n.title) + "</button>")).join("") + "</nav>";
}
/* A step whose every choice is still waiting on a pattern says so on its tile. */
function stageOf(n) { const all = (n.children || []).map((c) => c.stage || stageOf(c)); return all.length && all.every((x) => x && x === all[0]) ? all[0] : ""; }
/* Everything under a step, so "PA-18" finds Piper. */
function words(n) { return [n.title, n.hint || "", ...(n.children || []).map(words)].join(" ").toLowerCase(); }
function asks(n) { return n.stage || (n.children || []).some(asks); }
function tile(n, quiet) {
  const only = n.stage || (n.leaf ? "" : stageOf(n));
  const note = n.landing || n.link || only || asks(n) || !G.staff ? "" : n.hidden ? "Hidden from customers" : n.sale ? "" : "Staff only: not for sale yet";
  return '<li' + (n.children ? ' data-find="' + esc(words(n)) + '"' : "") + '>' + (n.link ? '<a href="' + esc(n.link) + '"' : '<button type="button" data-go="' + esc((n.landing ? n : settle(n)).path) + '"') + ' class="g-tile' + (n.img ? "" : " plain") + '"><span class="ph">' + (n.img ? '<img src="' + esc(n.img) + '" alt="" loading="lazy">' + concept(n.img) : "") + '</span><span class="tx"><b>' + esc(n.title) + "</b>" + icon("chevr") +
    (n.blurb ? "<small>" + esc(n.blurb) + "</small>" : "") + (n.from != null && !n.landing ? '<span class="pr">From ' + money(n.from) + "</span>" : "") + (only && !n.sale && !quiet ? '<span class="g-stage-tag">' + (only === "testing" ? "Pattern in testing" : "We can measure yours") + "</span>" : "") + (note ? '<span class="g-staff">' + note + "</span>" : "") + "</span>" + (n.link ? "</a>" : "</button>") + "</li>";
}
/* The top of a landing page: Aircraft, Tactical and so on. */
function landing(n, prompt, any) {
  return '<header class="g-land"><div><h1 tabindex="-1">' + esc(n.title) + "</h1><p>" + esc(n.intro || n.blurb) + '</p><a class="btn btn-ghost" href="request-quote.html">Request a quote</a></div>' + (n.img ? '<figure><img src="' + esc(n.img) + '" alt="">' + concept(n.img) + "</figure>" : "") + "</header>" + (any ? '<h2 class="g-q">' + esc(prompt) + "</h2>" : "");
}
function render() {
  turn++; if (viewer) { viewer.dispose(); viewer = null; }
  const trail = locate(), here = trail[trail.length - 1];
  if (here && here.leaf) (here.leaf.ask ? ask : build)(trail, here);
  else {
    const list = here ? here.children || [] : G.lines;
    const title = here ? here.prompt || "Choose one" : "What are you shopping for?";
    // Models share their series' picture. A long list is for reading, so those tiles are words only. So are makes we have no picture of.
    const pic = (n) => (list.length > 12 ? "" : n.img || (here && !here.landing && here.own) || "");
    // A long list where nearly every tile would say "We can measure yours" is easier to read without it.
    const quiet = list.length > 12;
    const land = here && here.landing;
    host.innerHTML = (here ? crumbs(trail) : "") + (land ? landing(here, title, list.length) : '<header class="g-head"><h1 tabindex="-1">' + esc(title) + "</h1><p>" + (here ? esc(trail.map((n) => n.title).join(", ") + (here.hint ? ". " + here.hint : "")) : "Pick one and we’ll walk you through it.") + "</p></header>") +
      (list.length > 12 ? '<label class="g-find">Find yours<input type="search" placeholder="Type a make or model" autocomplete="off"></label>' : "") +
      (list.length ? '<ul class="g-tiles' + (here ? "" : " g-first") + '">' + list.map((n) => tile({ ...n, img: pic(n) }, quiet)).join("") + "</ul>" : '<p class="g-load">' + (land ? "We make these to order, so nothing is listed online yet." : "Nothing here to order online yet.") + ' Call 907.202.5634 or <a class="lnk" href="request-quote.html">request a quote</a>.</p>');
    document.title = (here ? here.title : "Shop") + " | Hoodoo AK";
  }
  if (!first) { scrollTo(0, 0); host.querySelector("h1")?.focus({ preventScroll: true }); }
  first = false;
}
host.addEventListener("input", (e) => {
  if (!e.target.closest(".g-find")) return;
  const typed = e.target.value.toLowerCase().split(/\s+/).filter(Boolean); let n = 0;
  host.querySelectorAll(".g-tiles > li").forEach((li) => { li.hidden = !typed.every((w) => (li.textContent.toLowerCase() + " " + (li.dataset.find || "")).includes(w)); n += !li.hidden; });
  let none = host.querySelector(".g-none"); if (!none) { none = document.createElement("p"); none.className = "g-load g-none"; none.innerHTML = 'Not on the list? <a class="lnk" href="contact.html?topic=project">Tell us what you have</a>.'; none.setAttribute("role", "status"); host.append(none); }
  none.hidden = n > 0;
});
host.addEventListener("click", (e) => { const b = e.target.closest("[data-go]"); if (b) go(b.getAttribute("data-go")); });

/* ---------- no price yet: get in touch ---------- */
function fullName(n) { const noun = n.leaf.noun; return n.title + (noun && !n.title.toLowerCase().includes(noun.toLowerCase()) ? " " + noun : ""); }
function ask(trail, node) {
  const L = node.leaf, title = fullName(node), testing = L.ask.stage === "testing", mine = turn;
  const href = "contact.html?topic=" + (testing ? "product" : "project") + "&about=" + encodeURIComponent(title + (node.blurb ? " (" + node.blurb + ")" : "")) + (testing ? "&ready=1" : "");
  document.title = title + " | Hoodoo AK";
  host.innerHTML = crumbs(trail) + '<div class="g-build"><div class="g-stage"><div class="g-view"></div><div class="g-views" role="group" aria-label="Turn the 3D view"></div><p class="g-cap"></p></div><div class="g-panel">' +
    (G.staff ? '<div class="g-todo"><b>Staff note</b><ul><li>' + (testing ? "Marked Pattern in testing" : "Marked No pattern yet") + ', so customers get this page and can’t order.</li></ul><a href="https://forge.hoodooak.com/forge/shop-guide?open=' + esc(node.path) + '">Change it in the Shop Guide</a></div>' : "") +
    '<h1 tabindex="-1">' + esc(title) + '</h1>' + (node.blurb ? '<p class="g-years">' + esc(node.blurb) + "</p>" : "") + '<p class="g-ask">' + esc(L.ask.text) + '</p><div class="g-buy"><a class="btn btn-solid" href="' + esc(href) + '">' + icon("mail") + (testing ? " Ask when it’s ready" : " Tell us about yours") + '</a><a class="btn btn-ghost" href="tel:+19072025634">Call 907.202.5634</a></div>' +
    ((L.notes || []).length ? '<ul class="g-notes">' + L.notes.map((n) => "<li>" + esc(n) + "</li>").join("") + "</ul>" : "") + "</div></div>";
  const box = host.querySelector(".g-view"), cap = host.querySelector(".g-cap"), views = host.querySelector(".g-views");
  const pic = () => { box.innerHTML = node.img ? '<img src="' + esc(node.img) + '" alt="">' : ""; cap.textContent = "Example picture. We make yours to fit."; };
  if (!L.scene) return pic();
  import("./guide-3d.js").then((m) => m.mount(box, L.scene, { label: "3D example of " + title + ". Drag, or use the left and right arrow keys, to turn it." })).then((v) => {
    if (mine !== turn) return v.dispose();
    viewer = v; (L.colors || []).forEach((c) => { const x = (G.palettes[c.palette] || { colors: [] }).colors.find((q) => q[0] === c.default); if (x) v.color(c.zone, x[2]); });
    views.innerHTML = v.views.map((n, i) => '<button type="button" data-view="' + n + '" aria-pressed="' + !i + '">' + n + "</button>").join("");
    views.addEventListener("click", (e) => { const b = e.target.closest("[data-view]"); if (!b) return; v.view(b.getAttribute("data-view")); views.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); });
    cap.textContent = "Example only. We make yours to fit.";
  }).catch((e) => { console.warn("3D view:", e); if (mine === turn) pic(); });
}

/* ---------- build page ---------- */
function build(trail, node) {
  const L = node.leaf, mine = turn, S = { pick: { ...L.items[0].pick }, colors: {}, sel: {}, addons: new Set(), acc: new Set(), qty: 1, view: "" };
  const pal = (c) => (G.palettes[c.palette] || { colors: [] }).colors;
  L.colors.forEach((c) => { const list = pal(c); S.colors[c.zone] = (list.find((x) => x[0] === c.default) || list[0] || [])[0]; });
  const item = () => L.items.find((i) => L.dims.every((d) => i.pick[d.id] === S.pick[d.id])) || L.items[0];
  // Staff see planned options until the Forge product has its own.
  const groups = (it) => it.groups.concat(it.sale ? [] : L.draft_options.filter((o) => !it.groups.some((g) => g.id === o.code) && !(o.code in it.sel)).map((o) => ({ id: o.code, label: o.label, draft: true, choices: o.choices.map((c) => ({ id: c[0], label: c[1], priceAdjust: 0 })) })));
  // A color that costs extra is a Forge option with the same name as the 3D part, and it paints that part.
  const zoneOf = (g) => (g.id.toUpperCase() === "COLOR" ? L.colors[0] : null) || L.colors.find((c) => c.zone === g.id.toLowerCase() || c.label.toLowerCase() === g.label.toLowerCase());
  const free = (it) => L.colors.filter((c) => !groups(it).some((g) => zoneOf(g) === c));
  const swatch = (c, id, label) => { const l = pal(c), k = String(id).toLowerCase(), n = String(label).toLowerCase(); return (l.find((x) => x[0] === k || x[1].toLowerCase() === n) || [])[2]; };
  const title = fullName(node);
  document.title = title + " | Hoodoo AK";

  function radios(name, label, choices, cur, hint) {
    return "<fieldset><legend>" + esc(label) + (hint ? " <span>" + esc(hint) + "</span>" : "") + '</legend><div class="g-pick">' + choices.map((c) => '<label><input type="radio" name="' + esc(name) + '" value="' + esc(c.id) + '"' + (cur === c.id ? " checked" : "") + (c.off ? " disabled" : "") + "><span>" + esc(c.label) + (c.extra ? " <em>" + esc(c.extra) + "</em>" : "") + "</span></label>").join("") + "</div></fieldset>";
  }
  function swatches(name, label, list, cur) {
    const on = list.find((x) => x[0] === cur);
    return "<fieldset><legend>" + esc(label) + " <span>" + esc(on ? on[1] : "Choose one") + '</span></legend><div class="g-sw">' + list.map((x) => '<label title="' + esc(x[1]) + '"><input type="radio" name="' + esc(name) + '" value="' + esc(x[0]) + '" aria-label="' + esc(x[1] + (x[3] ? " (" + x[3] + ")" : "")) + '"' + (cur === x[0] ? " checked" : "") + '><span style="background:' + esc(x[2] || "#555") + '"></span></label>').join("") + "</div></fieldset>";
  }
  const plus = (n) => (n ? (n > 0 ? "+" : "") + money(n) : "");

  function price() {
    const it = item(), rows = []; let unit = it.base, missing = [], quote = false, ask = false;
    groups(it).forEach((g) => {
      const c = g.choices.find((x) => x.id === S.sel[g.id]);
      if (!c) { missing.push(g.label.toLowerCase()); return; }
      if (c.priceAdjust) { rows.push([g.label + ": " + c.label, c.priceAdjust]); if (unit != null) unit += c.priceAdjust; }
      if ((L.quote_if[g.id] || []).includes(c.id)) quote = true;
      if (c.quote) ask = true;
    });
    it.addons.forEach((a) => { if (S.addons.has(a.id)) { rows.push([a.label, a.price]); if (unit != null) unit += a.price; } });
    const acc = L.accessories.filter((a) => a.sale && S.acc.has(a.product));
    return { it, rows, unit, missing, quote: quote || ask, pattern: quote, acc };
  }
  function summary(it) { return free(it).map((c) => c.label + ": " + (pal(c).find((x) => x[0] === S.colors[c.zone]) || ["", "?"])[1]).join(", "); }

  function paint() {
    const it = item();
    L.colors.forEach((c) => {
      let hex = (pal(c).find((x) => x[0] === S.colors[c.zone]) || [])[2];
      const g = groups(it).find((x) => zoneOf(x) === c), ch = g && g.choices.find((x) => x.id === S.sel[g.id]);
      if (g) hex = (ch && swatch(c, ch.id, ch.label)) || "#8a949e";
      if (hex) viewer.color(c.zone, hex);
    });
    const on = (code) => S.sel[code] !== undefined && !NONE.has(S.sel[code]);
    const kind = L.scene && L.scene.kind;
    if (kind === "plane") viewer.flags({ ext: on("EXT"), vg: on("VG"), stol: on("STOL") });
    if (kind === "seat") viewer.flags({ front: S.sel.SEATS !== "REAR", rear: S.sel.SEATS === "REAR" || S.sel.SEATS === "BOTH", molle: on("MOLLE") || on("POUCHES"), pouches: on("POUCHES") });
  }
  async function show() {
    const box = host.querySelector(".g-view"), views = host.querySelector(".g-views"), cap = host.querySelector(".g-cap");
    const pic = () => { box.innerHTML = node.img ? '<img src="' + esc(node.img) + '" alt="">' : '<p class="wait">No picture yet.</p>'; cap.textContent = L.scene ? "The 3D view didn’t load on this device. You can still pick your colors." : "There’s no 3D view for this one yet. You can still choose below."; };
    if (!L.scene) return pic();
    const name = L.scene.pick ? S.pick[L.scene.pick] : "";
    if (!viewer) box.innerHTML = '<p class="wait">Loading 3D view…</p>';
    try {
      const { mount } = await import("./guide-3d.js");
      if (mine !== turn) return;
      const old = viewer; viewer = null; if (old) old.dispose();
      const v = await mount(box, L.scene, { model: name, label: "3D view of " + title + ". Drag, or use the left and right arrow keys, to turn it." });
      if (mine !== turn || name !== (L.scene.pick ? S.pick[L.scene.pick] : "")) { v.dispose(); return; }
      viewer = v; if (!v.views.includes(S.view)) S.view = v.views[0];
      views.innerHTML = v.views.map((n) => '<button type="button" data-view="' + n + '" aria-pressed="' + (n === S.view) + '">' + n + "</button>").join("");
      cap.textContent = "Drag to turn it. This shows colors and options, not exact fit. Screen colors can differ from the fabric.";
      paint(); v.view(S.view);
    } catch (e) { console.warn("3D view:", e); if (mine === turn) pic(); }
  }

  function form() {
    const it = item();
    // Keep picks that still exist; start "None / No" choices there so nothing is added by surprise.
    groups(it).forEach((g) => { if (!g.choices.some((c) => c.id === S.sel[g.id])) { const d = g.choices.length === 1 ? g.choices[0] : g.choices.find((c) => NONE.has(c.id)) || (g.draft ? g.choices[0] : null); if (d) S.sel[g.id] = d.id; else delete S.sel[g.id]; } });
    let h = "";
    L.dims.forEach((d, n) => {
      const vals = [...new Set(L.items.map((i) => i.pick[d.id]))];
      h += radios("pick:" + d.id, d.label, vals.map((v) => ({ id: v, label: v, off: !L.items.some((i) => i.pick[d.id] === v && L.dims.slice(0, n).every((q) => i.pick[q.id] === S.pick[q.id])) })), S.pick[d.id]);
    });
    free(it).forEach((c) => { h += swatches("color:" + c.zone, c.label, pal(c), S.colors[c.zone]); });
    groups(it).forEach((g) => {
      const z = zoneOf(g);
      h += z ? swatches("opt:" + g.id, g.label, g.choices.map((c) => [c.id, c.label + (c.priceAdjust ? " " + plus(c.priceAdjust) : ""), swatch(z, c.id, c.label)]), S.sel[g.id])
        : radios("opt:" + g.id, g.label, g.choices.map((c) => ({ id: c.id, label: c.label, extra: c.quote ? "Ask for price" : plus(c.priceAdjust) })), S.sel[g.id], g.draft ? "(planned, staff only)" : "");
    });
    const extras = it.addons.map((a) => '<label class="g-add"><input type="checkbox" name="addon" value="' + esc(a.id) + '"' + (S.addons.has(a.id) ? " checked" : "") + "> " + esc(a.label) + "<em>+" + money(a.price) + "</em></label>")
      .concat(L.accessories.map((a) => '<label class="g-add"><input type="checkbox" name="acc" value="' + esc(a.product) + '"' + (S.acc.has(a.product) ? " checked" : "") + (a.sale ? "" : " disabled") + "> " + esc(a.name) + "<em>" + (a.price == null ? "Price not set" : "+" + money(a.price) + (a.sale ? "" : " (not in store)")) + "</em></label>"));
    if (extras.length) h += "<fieldset><legend>Extras <span>(optional)</span></legend>" + extras.join("") + "</fieldset>";
    host.querySelector(".g-form").innerHTML = h;
    totals();
  }
  function totals() {
    const p = price(), it = p.it, base = it.base;
    host.querySelector(".g-base").innerHTML = base == null ? "<strong>Price not set</strong>" : "<strong>" + money(base) + "</strong>Base price";
    host.querySelector(".g-sum").textContent = it.summary || "";
    const acc = p.acc.reduce((n, a) => n + a.price, 0);
    host.querySelector(".g-tot").innerHTML = base == null ? '<p style="margin:0">The total shows here once this has a price.</p>' : "<dl><dt>Base price</dt><dd>" + money(base) + "</dd>" + p.rows.map((r) => "<dt>" + esc(r[0]) + "</dt><dd>" + plus(r[1]) + "</dd>").join("") +
      (S.qty > 1 ? "<dt>Quantity</dt><dd>× " + S.qty + "</dd>" : "") + p.acc.map((a) => "<dt>" + esc(a.name) + "</dt><dd>+" + money(a.price) + "</dd>").join("") + '<dt class="all">Total</dt><dd class="all">' + money(p.unit * S.qty + acc) + "</dd></dl>";
    const btn = host.querySelector("[data-cart]"), note = host.querySelector("[data-quote-note]");
    btn.hidden = p.quote; btn.toggleAttribute("disabled", !it.sale); btn.style.opacity = it.sale ? "" : ".45";
    note.hidden = !p.quote; note.textContent = p.pattern ? "That choice changes the whole pattern, so we quote it first." : "Ask us for the price of that choice. It isn’t in the total above."; host.querySelector(".g-err").textContent = "";
    const todo = host.querySelector(".g-todo");
    if (todo) {
      const list = it.missing.concat([...new Set(L.colors.map((c) => c.palette))].filter((k) => (G.palettes[k] || {}).sample).map((k) => "These colors are examples. Set the real ones under " + G.palettes[k].label + " in the Shop Guide."));
      todo.hidden = !list.length;
      todo.innerHTML = "<b>" + (it.sale ? "Staff note" : "Only staff can see this. To sell it:") + "</b><ul>" + list.map((m) => "<li>" + esc(m) + "</li>").join("") + "</ul>" + (it.product ? '<a href="https://forge.hoodooak.com/forge/products/' + encodeURIComponent(it.product) + '">Open ' + esc(it.product) + " in Forge</a> · " : "") + '<a href="https://forge.hoodooak.com/forge/shop-guide">Shop Guide</a>';
    }
    const ph = host.querySelector(".g-photos"); ph.innerHTML = (it.photos || []).map((u) => '<img src="' + esc(u) + '" alt="Photo of ' + esc(it.name) + '" loading="lazy">').join(""); ph.hidden = !(it.photos || []).length;
  }

  host.innerHTML = crumbs(trail) + '<div class="g-build"><div class="g-stage"><div class="g-view"></div><div class="g-views" role="group" aria-label="Turn the 3D view"></div><p class="g-cap"></p><div class="g-photos" hidden></div></div>' +
    '<div class="g-panel">' + (G.staff ? '<div class="g-todo" hidden></div>' : "") + '<h1 tabindex="-1">' + esc(title) + '</h1><p class="g-base"></p><p class="g-sum"></p><form novalidate><div class="g-form"></div>' +
    (L.measure ? '<p class="g-sum">Made to your measurements. <a class="lnk" href="measure-suit.html">Add or check your measurements</a>.</p>' : "") +
    '<div class="g-tot" aria-live="polite"></div><div class="g-buy"><label class="g-qty">Qty <input type="number" name="qty" min="1" max="99" value="1" inputmode="numeric"></label><button class="btn btn-solid" type="submit" data-cart>' + icon("cart") + ' Add to cart</button><a class="btn btn-ghost" href="request-quote.html">Request a quote</a><p class="g-sum" data-quote-note hidden></p><p class="g-err" role="alert"></p></div></form>' +
    (L.notes.length ? '<ul class="g-notes">' + L.notes.map((n) => "<li>" + esc(n) + "</li>").join("") + "</ul>" : "") + "</div></div>";

  const f = host.querySelector("form");
  f.addEventListener("change", (e) => {
    const t = e.target, [kind, key] = t.name.split(/:(.*)/s), focus = [t.name, t.value];
    if (t.name === "qty") { S.qty = Math.max(1, Math.min(99, parseInt(t.value, 10) || 1)); t.value = S.qty; return totals(); }
    if (t.name === "addon") { t.checked ? S.addons.add(t.value) : S.addons.delete(t.value); return totals(); }
    if (t.name === "acc") { t.checked ? S.acc.add(t.value) : S.acc.delete(t.value); return totals(); }
    if (kind === "pick") {
      S.pick[key] = t.value;
      if (!L.items.some((i) => L.dims.every((d) => i.pick[d.id] === S.pick[d.id]))) S.pick = { ...(L.items.find((i) => i.pick[key] === t.value) || L.items[0]).pick };
      S.addons.clear();
    }
    if (kind === "color") S.colors[key] = t.value;
    if (kind === "opt") S.sel[key] = t.value;
    form();
    [...f.elements].find((x) => x.name === focus[0] && x.value === focus[1])?.focus({ preventScroll: true });
    if (kind === "pick" && L.scene && L.scene.pick === key) show(); else if (viewer) paint();
  });
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    const p = price(), it = p.it, err = host.querySelector(".g-err");
    if (!it.sale || p.quote) return;
    if (p.missing.length) { err.textContent = "Choose " + p.missing.join(" and ") + " first."; return; }
    const sum = summary(it), sel = { ...it.sel }; it.groups.forEach((g) => (sel[g.id] = S.sel[g.id]));
    const styles = L.dims.map((d) => d.label + ": " + S.pick[d.id]).join(", ");
    const text = [styles, sum].filter(Boolean).join(", ");
    let n = 7; for (const ch of text) n = (n * 31 + ch.charCodeAt(0)) >>> 0;
    const line = { product: it.product, name: it.name, img: (it.photos || [])[0] || node.img || "img/store/p-tee.jpg", href: "shop-guide.html?p=" + node.path, sel, addons: it.addons.filter((a) => S.addons.has(a.id)).map((a) => a.id), qty: S.qty };
    if (sum) line.design = { id: "C-" + n.toString(36).toUpperCase(), rev: 1, summary: text };
    const ok = window.HAKCart && HAKCart.add(line) && p.acc.every((a) => HAKCart.add({ product: a.product, name: a.name, img: "img/logo.png", href: "shop-guide.html?p=" + node.path, sel: {}, addons: [], qty: 1 }));
    if (ok) location.href = "checkout-cart.html"; else err.textContent = "That didn’t go in the cart. Your browser may be blocking storage.";
  });
  host.querySelector(".g-views").addEventListener("click", (e) => { const b = e.target.closest("[data-view]"); if (!b || !viewer) return; S.view = b.getAttribute("data-view"); viewer.view(S.view); host.querySelectorAll("[data-view]").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); });
  form(); show();
}
render();
