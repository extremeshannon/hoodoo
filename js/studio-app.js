/* Hoodoo AK Design Studio mockup (Package 003).
   Real pieces: the CLO3D Male Jersey (Blunt Collar) GLB with its six panel materials, the Taslan stock palette
   from the shared suit configurator, and Pro Sublimated Jersey options/prices from the catalog.
   Mockup-only pieces: designs, roster and measurement profiles are kept in this browser (localStorage). */
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { DecalGeometry } from "three/addons/geometries/DecalGeometry.js";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (n) => "$" + n.toFixed(2);
const IN = 0.0254;

/* ---------- real data ---------- */
const PALETTE = [ // Taslan stock palette (js/suit-configurator.js FALLBACK_MATERIALS.taslan)
  ["raven", "Raven", "#000000"], ["charcoal", "Charcoal", "#424242"], ["silver", "Silver", "#9fa4a5"], ["white", "White", "#FFFFFF"],
  ["navy", "Navy", "#2b3347"], ["cobalt", "Cobalt", "#2a4285"], ["royal", "Royal", "#364490"], ["turquoise", "Turquoise", "#00aea7"],
  ["purple", "Purple", "#534196"], ["red", "Red", "#ba1637"], ["crimson", "Crimson", "#852839"], ["tangerine", "Tangerine", "#d24628"],
  ["canary", "Canary", "#ecd733"], ["apple-green", "Apple Green", "#00913c"], ["od-khaki", "OD-Khaki", "#525344"], ["khaki", "Khaki", "#92795b"],
  ["chocolate", "Chocolate", "#3d322c"], ["blooming-pink", "Blooming Pink", "#ff7bc6"],
].map(([id, name, hex]) => ({ id, name, hex }));
const PAL = Object.fromEntries(PALETTE.map((c) => [c.id, c]));
const PANELS = [ // GLB materials in MaleJersey-BluntCollar.glb
  { id: "front", label: "Front", mats: ["Front"] },
  { id: "back", label: "Back", mats: ["Back"] },
  { id: "sleeves", label: "Sleeves", mats: ["Sleeves", "Sleeves Right"] },
  { id: "collar", label: "Collar", mats: ["Collar", "Collar Inner"] },
];
const MAT2PANEL = {};
PANELS.forEach((p) => p.mats.forEach((m) => (MAT2PANEL[m] = p.id)));
const DEFAULT_COLORS = { front: "raven", back: "raven", sleeves: "cobalt", collar: "raven" };
const PRESETS = [
  { name: "Shop default", c: { front: "white", back: "silver", sleeves: "silver", collar: "charcoal" } },
  { name: "Raven / Cobalt", c: { front: "raven", back: "raven", sleeves: "cobalt", collar: "raven" } },
  { name: "Turquoise / Raven", c: { front: "turquoise", back: "turquoise", sleeves: "raven", collar: "raven" } },
  { name: "Red / Raven", c: { front: "red", back: "red", sleeves: "raven", collar: "raven" } },
  { name: "Navy / Silver", c: { front: "navy", back: "navy", sleeves: "silver", collar: "navy" } },
  { name: "Canary / Raven", c: { front: "canary", back: "raven", sleeves: "raven", collar: "raven" } },
];
const PRINT_COLORS = ["white", "raven", "silver", "turquoise", "cobalt", "navy", "red", "canary", "tangerine", "apple-green"];
const HAK = window.HAK || { products: [] };
const PRODUCT = HAK.products.find((p) => p.id === window.HAK_STUDIO_PRODUCT);
const SIZE_G = PRODUCT.groups.find((g) => g.id === "size");
const CUT_G = PRODUCT.groups.find((g) => g.id === "fit");
const ADDON = Object.fromEntries(PRODUCT.addons.map((a) => [a.id, a]));
const NUMNAME = PRODUCT.addons.find((a) => /number/i.test(a.label));
const CAPTAIN = PRODUCT.addons.find((a) => /captain/i.test(a.label));
const MEAS = [
  { id: "chest", l: "A", label: "Chest", sub: "Fullest part, tape level", min: 20, max: 70 },
  { id: "waist", l: "B", label: "Waist", sub: "Natural waist", min: 18, max: 66 },
  { id: "hips", l: "C", label: "Hips", sub: "Fullest part of hips and seat", min: 20, max: 70 },
  { id: "length", l: "D", label: "Body length", sub: "High point of shoulder to desired hem", min: 16, max: 40 },
  { id: "sleeve", l: "E", label: "Sleeve length", sub: "Shoulder to wrist bone", min: 14, max: 38 },
];

/* ---------- state ---------- */
const KEY = "hak-studio-design-v1";
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } },
};
function fresh() {
  return {
    v: 1, product: "jersey-pro-sub", cut: "", size: "", qty: 1, captain: false,
    colors: { ...DEFAULT_COLORS }, panel: "front",
    art: [
      { id: "a1", name: "Left chest logo", src: "img/logo.png", side: "front", x: 3.6, y: 3.2, w: 3.6, rot: 0, op: 100, vis: true, method: "sublimation" },
      { id: "a2", name: "Back neck logo", src: "img/logo.png", side: "back", x: 0, y: 8.6, w: 2.6, rot: 0, op: 100, vis: true, method: "sublimation" },
    ],
    artSel: "a1",
    np: { name: "", number: "", style: "standard", nameColor: "white", numColor: "white", outline: "none" },
    roster: [], rosterSel: -1,
    meas: { units: "in", group: "men", vals: {}, consent: false },
    approved: false, rev: 1, savedName: "",
  };
}
let S = Object.assign(fresh(), store.get(KEY, {}));
const P = new URLSearchParams(location.search);
if (P.get("new") === "1") { S = fresh(); history.replaceState(null, "", location.pathname + location.hash); }
let saveTimer;
function changed(opts = {}) {
  if (S.approved && !opts.keepApproval) { S.approved = false; S.rev += 1; }
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    const ok = store.set(KEY, S);
    const st = $("#savestate");
    if (st) st.textContent = ok ? "Draft saved in this browser" : "Couldn't save the draft (browser storage is full — remove large uploads)";
    if (st) st.style.color = ok ? "" : "#f19a8f";
  }, 250);
}
function toast(msg) {
  $(".toast")?.remove();
  const t = document.createElement("div");
  t.className = "toast"; t.setAttribute("role", "status"); t.innerHTML = msg;
  document.body.appendChild(t); setTimeout(() => t.remove(), 4500);
}

/* ---------- steps ---------- */
const STEPS = [
  { id: "product", label: "Product", href: "studio-select.html" },
  { id: "colors", label: "Colors & Materials" },
  { id: "artwork", label: "Artwork" },
  { id: "personalize", label: "Personalize" },
  { id: "measure", label: "Measure & Size" },
  { id: "review", label: "Review" },
];
let step = (location.hash || "#colors").slice(1);
if (!STEPS.some((s) => s.id === step && !s.href)) step = "colors";
function renderSteps() {
  const i = STEPS.findIndex((s) => s.id === step);
  $("#steps").innerHTML = STEPS.map((s, j) => {
    const cur = s.id === step;
    const href = s.href || "#" + s.id;
    return `<li class="${j < i ? "done" : ""}"><a href="${href}"${cur ? ' aria-current="step"' : ""}><b>${j < i ? "✓" : j + 1}</b><span class="lbl-x">${s.label}</span></a></li>`;
  }).join("");
}
window.addEventListener("hashchange", () => { step = (location.hash || "#colors").slice(1); if (!STEPS.some((s) => s.id === step && !s.href)) step = "colors"; render(); });

/* ---------- 3D viewer ---------- */
const V = { ready: false, meshes: {}, decals: [], tex: new Map() };
function initViewer() {
  const host = $("#stage");
  const stateEl = $("#vstate");
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  } catch (e) {
    stateEl.innerHTML = '<svg class="i" style="width:40px;height:40px;margin:auto;color:#f19a8f"><use href="#alert"/></svg><h3>3D preview unavailable</h3><p>This browser can’t show WebGL. You can still pick colors, art and sizes; the review page lists every choice.</p>';
    return;
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  host.appendChild(renderer.domElement);
  renderer.domElement.setAttribute("role", "img");
  renderer.domElement.setAttribute("aria-label", "3D preview of your jersey. Use the view buttons to turn it.");
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(28, 1, 0.05, 50);
  scene.add(new THREE.HemisphereLight(0xdfefff, 0x1a2430, 1.4));
  const key = new THREE.DirectionalLight(0xffffff, 2.2); key.position.set(1.5, 2.6, 2.2); scene.add(key);
  const fill = new THREE.DirectionalLight(0xbfe6ff, 1.0); fill.position.set(-2, 1.6, -1.8); scene.add(fill);
  const rim = new THREE.DirectionalLight(0x70b9dd, 1.2); rim.position.set(0, 2, -3); scene.add(rim);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; controls.minDistance = 0.6; controls.maxDistance = 3.2; controls.enablePan = false;
  const target = new THREE.Vector3(0, 1.28, 0);
  controls.target.copy(target);
  Object.assign(V, { renderer, scene, camera, controls, target, host });
  setView("front", true);
  function size() {
    const r = host.getBoundingClientRect();
    renderer.setSize(r.width, r.height, false);
    camera.aspect = r.width / Math.max(1, r.height); camera.fov = Math.min(55, 28 * Math.max(1, 1.3 / camera.aspect)); camera.updateProjectionMatrix();
  }
  new ResizeObserver(size).observe(host); size();
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  (function loop() { requestAnimationFrame(loop); if (V.tween) V.tween(); controls.update(); renderer.render(scene, camera); })();

  new GLTFLoader().load("models/jersey.gltf.json", (g) => {
    const root = g.scene;
    root.traverse((o) => {
      if (o.isMesh) {
        o.material = o.material.clone();
        o.material.side = THREE.DoubleSide;
        o.material.roughness = 0.78; o.material.metalness = 0;
        V.meshes[o.material.name] = o;
      }
    });
    scene.add(root); root.updateMatrixWorld(true);
    V.ready = true; stateEl.hidden = true;
    applyColors(); rebuildDecals();
  }, (ev) => {
    if (ev.total) $("#vprog").textContent = Math.round((ev.loaded / ev.total) * 100) + "%";
  }, () => {
    stateEl.innerHTML = '<svg class="i" style="width:40px;height:40px;margin:auto;color:#f19a8f"><use href="#alert"/></svg><h3>Model didn’t load</h3><p>We couldn’t load the 3D jersey. Your choices are still saved.</p><button class="btn btn-ghost btn-sm" type="button" onclick="location.reload()">Try again</button>';
  });

  // click a panel to select it
  let down;
  renderer.domElement.addEventListener("pointerdown", (e) => (down = [e.clientX, e.clientY]));
  renderer.domElement.addEventListener("pointerup", (e) => {
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4 || !V.ready) return;
    const r = renderer.domElement.getBoundingClientRect();
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
    const hit = ray.intersectObjects(Object.values(V.meshes), false)[0];
    if (hit && MAT2PANEL[hit.object.material.name]) {
      S.panel = MAT2PANEL[hit.object.material.name]; changed({ keepApproval: true });
      if (step !== "colors") location.hash = "#colors"; else render();
    }
  });
  V.reduce = reduce;
}
const VIEWS = { front: [0, 0], back: [Math.PI, 0], left: [-Math.PI / 2, 0], right: [Math.PI / 2, 0], three: [Math.PI / 5, 0.12] };
function setView(name, instant) {
  if (!V.camera) return;
  const [az, el] = VIEWS[name] || VIEWS.front;
  const dist = V.camera.position.distanceTo(V.target) || 2.1;
  const d = instant ? 2.1 : dist;
  const to = new THREE.Vector3(V.target.x + d * Math.sin(az) * Math.cos(el), V.target.y + d * Math.sin(el), V.target.z + d * Math.cos(az) * Math.cos(el));
  if (instant || V.reduce) { V.camera.position.copy(to); V.tween = null; return; }
  const from = V.camera.position.clone(); let t = 0;
  // swing around the target, not through it
  const a0 = Math.atan2(from.x - V.target.x, from.z - V.target.z);
  let da = az - a0; while (da > Math.PI) da -= 2 * Math.PI; while (da < -Math.PI) da += 2 * Math.PI;
  const y0 = from.y;
  V.tween = () => {
    t = Math.min(1, t + 0.06); const k = 1 - Math.pow(1 - t, 3);
    const a = a0 + da * k;
    const flat = d * Math.cos(el);
    V.camera.position.set(V.target.x + flat * Math.sin(a), y0 + (to.y - y0) * k, V.target.z + flat * Math.cos(a));
    if (t >= 1) V.tween = null;
  };
  $$("[data-view]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === name)));
}
function zoom(f) { if (!V.camera) return; const off = V.camera.position.clone().sub(V.target).multiplyScalar(f); const d = off.length(); if (d < 0.6 || d > 3.2) return; V.camera.position.copy(V.target).add(off); }
function applyColors() {
  if (!V.ready) return;
  PANELS.forEach((p) => p.mats.forEach((m) => V.meshes[m] && V.meshes[m].material.color.set(PAL[S.colors[p.id]].hex)));
}
function loadTex(src) {
  if (V.tex.has(src)) return V.tex.get(src);
  const pr = new Promise((res, rej) => {
    const img = new Image();
    img.onload = () => { const t = new THREE.Texture(img); t.colorSpace = THREE.SRGBColorSpace; t.needsUpdate = true; t.anisotropy = 4; res({ t, ar: img.naturalHeight / img.naturalWidth || 1 }); };
    img.onerror = rej; img.src = src;
  });
  V.tex.set(src, pr); return pr;
}
function hitPoint(side, x, y) {
  const mesh = V.meshes[side === "back" ? "Back" : "Front"];
  if (!mesh) return null;
  const ray = new THREE.Raycaster();
  const wx = side === "back" ? -x * IN : x * IN; // x is measured from the viewer's side of that panel
  const wy = 1.36 + y * IN;
  ray.set(new THREE.Vector3(wx, wy, side === "back" ? -1 : 1), new THREE.Vector3(0, 0, side === "back" ? 1 : -1));
  const h = ray.intersectObject(mesh, false)[0];
  return h ? { mesh, point: h.point } : null;
}
async function addDecal(src, side, x, y, w, rot, op) {
  const hp = hitPoint(side, x, y);
  if (!hp) return false;
  const { t, ar } = await loadTex(src);
  const ori = new THREE.Euler(0, side === "back" ? Math.PI : 0, (-rot * Math.PI) / 180 * (side === "back" ? -1 : 1));
  const geo = new DecalGeometry(hp.mesh, hp.point, ori, new THREE.Vector3(w * IN, w * IN * ar, 0.16));
  const mat = new THREE.MeshStandardMaterial({ map: t, transparent: true, opacity: op / 100, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, roughness: 0.8 });
  const m = new THREE.Mesh(geo, mat); V.scene.add(m); V.decals.push(m); return true;
}
let decalJob = 0;
async function rebuildDecals() {
  if (!V.ready) return;
  const job = ++decalJob;
  V.decals.forEach((d) => { V.scene.remove(d); d.geometry.dispose(); d.material.dispose(); }); V.decals = [];
  for (const a of S.art) { if (a.vis) { try { await addDecal(a.src, a.side, a.x, a.y, a.w, a.rot, a.op); } catch (e) { /* bad image */ } } if (job !== decalJob) return; }
  const pl = currentPlayer();
  if (pl.name || pl.number) {
    const c = await npCanvas(pl.name, pl.number);
    if (job !== decalJob) return;
    V.tex.delete("np"); V.tex.set("np", Promise.resolve({ t: Object.assign(new THREE.CanvasTexture(c), { colorSpace: THREE.SRGBColorSpace }), ar: 1 }));
    await addDecalTex("np", 0, -0.4, 12.5);
  }
}
async function addDecalTex(key, x, y, w) { return addDecal(key, "back", x, y, w, 0, 100); }
// loadTex() keys on src; the name/number canvas is stored under the key "np"
async function npCanvas(name, number) {
  try { await document.fonts.load('italic 900 120px "Barlow Condensed"'); } catch (e) { }
  const c = document.createElement("canvas"); c.width = c.height = 1024;
  const g = c.getContext("2d");
  const np = S.np;
  const draw = (txt, size, y, color) => {
    g.font = `italic 900 ${size}px "Barlow Condensed", "Arial Narrow", sans-serif`;
    g.textAlign = "center"; g.textBaseline = "alphabetic";
    let s = size; while (g.measureText(txt).width > 940 && s > 40) { s -= 8; g.font = `italic 900 ${s}px "Barlow Condensed", sans-serif`; }
    g.lineJoin = "round";
    if (np.style === "shadow") { g.fillStyle = "rgba(0,0,0,.55)"; g.fillText(txt, 512 + s * 0.04, y + s * 0.04); }
    if (np.style === "outlined" || np.outline !== "none") {
      g.strokeStyle = PAL[np.outline !== "none" ? np.outline : np.numColor === "raven" ? "white" : "raven"].hex;
      g.lineWidth = s * 0.09; g.strokeText(txt, 512, y);
    }
    g.fillStyle = PAL[color].hex; g.fillText(txt, 512, y);
  };
  if (name) draw(String(name).toUpperCase(), 170, 190, np.nameColor);
  if (number) draw(String(number), 600, 800, np.numColor);
  return c;
}
function currentPlayer() {
  const r = S.roster[S.rosterSel];
  return r ? { name: r.name, number: r.num } : { name: S.np.name, number: S.np.number };
}

/* ---------- pricing (estimate; the server reprices before cart) ---------- */
function adj(group, id) { const c = group.choices.find((x) => x.id === id); return c ? c.priceAdjust || 0 : 0; }
function quote() {
  const lines = [];
  const cutAdj = adj(CUT_G, S.cut);
  const players = S.roster.length ? S.roster.map((r) => ({ size: r.size, np: !!(r.name || r.num) })) : Array.from({ length: S.qty }, () => ({ size: S.size, np: !!(S.np.name || S.np.number) }));
  let total = 0;
  const bySize = {};
  players.forEach((p) => { const k = p.size || ""; bySize[k] = (bySize[k] || 0) + 1; });
  Object.entries(bySize).forEach(([sz, n]) => {
    const unit = PRODUCT.base + adj(SIZE_G, sz);
    const lbl = SIZE_G.choices.find((c) => c.id === sz)?.label || "size not chosen";
    lines.push([`${PRODUCT.name} — ${lbl} × ${n}`, unit * n]); total += unit * n;
  });
  if (cutAdj) { lines.push([`${CUT_G.choices.find((c) => c.id === S.cut).label} cut × ${players.length}`, cutAdj * players.length]); total += cutAdj * players.length; }
  const npN = players.filter((p) => p.np).length;
  if (npN && NUMNAME) { lines.push([`${NUMNAME.label} × ${npN}`, NUMNAME.price * npN]); total += NUMNAME.price * npN; }
  if (S.captain && CAPTAIN) { lines.push([CAPTAIN.label + " × 1", CAPTAIN.price]); total += CAPTAIN.price; }
  lines.push(["Artwork layers (" + S.art.filter((a) => a.vis).length + ")", 0]);
  return { lines, total, count: players.length };
}
function checks() {
  const out = [];
  out.push(S.cut ? [true, "Cut chosen: " + CUT_G.choices.find((c) => c.id === S.cut).label] : [false, 'Choose a cut — <a href="#measure">Measure &amp; Size</a>']);
  if (S.roster.length) {
    const bad = S.roster.filter((r) => rosterErr(r)).length;
    out.push(bad ? [false, `${bad} roster row(s) need fixing — <a href="#personalize">Personalize</a>`] : [true, `Roster: ${S.roster.length} players, each with a size`]);
  } else out.push(S.size ? [true, "Size: " + SIZE_G.choices.find((c) => c.id === S.size).label + " × " + S.qty] : [false, 'Choose a size — <a href="#measure">Measure &amp; Size</a>']);
  const off = S.art.filter((a) => a.vis && !inArea(a));
  out.push(off.length ? [false, `${off.length} artwork layer(s) are outside the print area — <a href="#artwork">Artwork</a>`] : [true, "Artwork inside the print area"]);
  const m = Object.keys(S.meas.vals).length;
  out.push([true, m ? `Body measurements entered (${m}) for production reference` : "Body measurements: optional for standard sizes"]);
  return out;
}
function inArea(a) { return hitPoint(a.side, a.x, a.y) !== null || !V.ready ? Math.abs(a.x) <= 8 && a.y <= 9.5 && a.y >= -11 && a.w <= 12 : false; }

/* ---------- rendering of panes ---------- */
function swatches(sel, attr) {
  return `<div class="pal" role="group" aria-label="Colors">${PALETTE.map((c) => `<button type="button" ${attr}="${c.id}" aria-pressed="${c.id === sel}" aria-label="${c.name}" title="${c.name}" style="background:${c.hex}"></button>`).join("")}</div>`;
}
function small(sel, attr, ids, none) {
  return `<div class="pal" role="group" style="grid-template-columns:repeat(auto-fill,minmax(32px,1fr))">${none ? `<button type="button" ${attr}="none" aria-pressed="${sel === "none"}" aria-label="No outline" title="None" style="background:repeating-linear-gradient(45deg,#1a2533 0 4px,#0b1622 4px 8px)"></button>` : ""}${ids.map((id) => `<button type="button" ${attr}="${id}" aria-pressed="${id === sel}" aria-label="${PAL[id].name}" title="${PAL[id].name}" style="background:${PAL[id].hex}"></button>`).join("")}</div>`;
}
function prodBox() {
  return `<section class="box"><h2><span class="num">1</span>Product &amp; style</h2><div class="bb">
    <div class="prodsum"><img src="img/store/p-jersey-pro.jpg" alt=""><div><b>${esc(PRODUCT.name)}</b><span>SKU ${PRODUCT.sku} · from ${money(PRODUCT.base + Math.min(...SIZE_G.choices.map((c) => c.priceAdjust)))}</span></div><a href="studio-select.html">Change</a></div>
    <p class="hint">3D model: CLO3D Male Jersey (Blunt Collar). Women’s and youth models aren’t exported yet.</p></div></section>`;
}
const L = {}, R = {};
L.colors = () => prodBox() + `<section class="box"><h2><span class="num">2</span>Panels</h2><div class="bb"><p>Select a panel, then pick its color. You can also click the model.</p>
  <ul class="plist">${PANELS.map((p) => `<li><button type="button" data-panel="${p.id}" aria-pressed="${S.panel === p.id}"><span class="chip-c" style="background:${PAL[S.colors[p.id]].hex}"></span>${p.label}<small>${PAL[S.colors[p.id]].name}</small></button></li>`).join("")}</ul>
  <p class="hint">Hem and topstitch aren’t separate pieces in this pattern export, so they follow the body panels.</p></div></section>
  <section class="box"><h2><span class="num">3</span>Material</h2><div class="bb">
  <div class="matcard"><span class="tx" aria-hidden="true"></span><div><b>Taslan — stock palette</b><span>18 colors · same palette as the suit builder</span></div></div>
  <p class="hint">Fabric content, weight and finish <span class="ph-tag">To confirm</span>. Other fabrics appear here once they’re approved materials.</p></div></section>`;
R.colors = () => {
  const p = PANELS.find((x) => x.id === S.panel);
  return `<section class="box"><h2><span class="num">4</span>Color — ${p.label}</h2><div class="bb">${swatches(S.colors[p.id], "data-color")}
    <p class="colorname">Selected: <b>${PAL[S.colors[p.id]].name}</b> on ${p.label.toLowerCase()}</p></div></section>
  <section class="box"><h2><span class="num">5</span>Color presets <small style="font:500 13px var(--body);text-transform:none;color:var(--muted)">(optional)</small></h2><div class="bb"><div class="presets">${PRESETS.map((pr, i) => `<button type="button" data-preset="${i}"><span class="strip">${PANELS.map((pp) => `<span style="background:${PAL[pr.c[pp.id]].hex}"></span>`).join("")}</span>${pr.name}</button>`).join("")}</div></div></section>
  <section class="box"><h2><span class="num">6</span>Tools</h2><div class="bb"><div class="tools4">
    <button type="button" data-act="paintall"><svg class="i"><use href="#drop"/></svg>Paint all</button>
    <button type="button" data-act="resetpanel"><svg class="i"><use href="#refresh"/></svg>Reset panel</button>
    <button type="button" data-act="resetall"><svg class="i"><use href="#refresh"/></svg>Reset all</button>
    <button type="button" data-act="mydesigns"><svg class="i"><use href="#folder"/></svg>My designs</button></div></div></section>`;
};
L.artwork = () => {
  const sel = S.art.find((a) => a.id === S.artSel);
  return `<section class="box"><h2>Artwork layers</h2><div class="bb">
  ${S.art.length ? `<ul class="layers-l">${S.art.map((a, i) => `<li class="${a.id === S.artSel ? "sel" : ""}">
    <button class="eye" type="button" data-vis="${a.id}" aria-pressed="${a.vis}" aria-label="${a.vis ? "Hide" : "Show"} ${esc(a.name)}"><svg class="i"><use href="#${a.vis ? "eye" : "eyeoff"}"/></svg></button>
    <img src="${esc(a.src)}" alt="">
    <button class="nm" type="button" data-sel="${a.id}" aria-pressed="${a.id === S.artSel}">${esc(a.name)}<small>${a.side === "front" ? "Front" : "Back"} · ${a.method === "embroidery" ? "Embroidery" : "Sublimation"}</small></button>
    <span style="color:var(--dim);font-size:12px">${i + 1}</span></li>`).join("")}</ul>` : '<div class="state" style="padding:24px"><h3 style="font-size:20px">No artwork yet</h3><p>Upload a logo or add text.</p></div>'}
  <div class="tools2" style="margin-top:10px"><button type="button" data-act="upload"><svg class="i"><use href="#upload"/></svg>Add artwork</button><button type="button" data-act="addtext"><svg class="i"><use href="#type"/></svg>Add text layer</button></div>
  </div></section>
  <section class="box"><h2>Layer options</h2><div class="bb"><div class="tools4">
    <button type="button" data-act="dup" ${sel ? "" : "disabled"}><svg class="i"><use href="#copy"/></svg>Duplicate</button>
    <button type="button" data-act="up" ${sel && S.art.indexOf(sel) > 0 ? "" : "disabled"}><svg class="i"><use href="#up"/></svg>Move up</button>
    <button type="button" data-act="down" ${sel && S.art.indexOf(sel) < S.art.length - 1 ? "" : "disabled"}><svg class="i"><use href="#down"/></svg>Move down</button>
    <button type="button" data-act="del" ${sel ? "" : "disabled"}><svg class="i"><use href="#trash"/></svg>Delete</button></div>
    <p class="hint">Layers draw in list order; lower layers print on top.</p></div></section>`;
};
R.artwork = () => {
  const a = S.art.find((x) => x.id === S.artSel);
  const up = `<section class="box"><h2>Upload artwork</h2><div class="bb">
    <label class="drop" id="dropzone" tabindex="0"><svg class="i" style="width:34px;height:34px"><use href="#upload"/></svg><b>Drag &amp; drop or click to upload</b><small>PNG, JPG, WEBP or SVG · up to 10 MB</small>
    <input type="file" id="artfile" accept=".png,.jpg,.jpeg,.webp,.svg,image/png,image/jpeg,image/webp,image/svg+xml" class="sr"></label>
    <p class="err" id="uperr" role="alert"></p>
    <p class="hint">On the live site the server checks every upload and cleans SVG files before saving them. Vector art (SVG, AI, EPS, PDF) can also be sent with a quote.</p>
    <div class="lbl2" style="margin:12px 0 6px;color:#dfe7ef;font:600 14px var(--body)">Brand assets</div>
    <div class="lib"><button type="button" data-lib="img/logo.png" aria-label="Add Hoodoo AK logo"><img src="img/logo.png" alt=""></button></div></div></section>`;
  if (!a) return up;
  const rng = (k, label, min, max, st, unit) => `<div class="range"><label for="r-${k}">${label}</label><input type="range" id="r-${k}" data-tf="${k}" min="${min}" max="${max}" step="${st}" value="${a[k]}"><output for="r-${k}" id="o-${k}">${a[k]}${unit}</output></div>`;
  return `<section class="box"><h2>Placement &amp; transform</h2><div class="bb">
    <div class="frow"><label for="lname">Layer name</label><input class="field" id="lname" value="${esc(a.name)}" maxlength="40"></div>
    <div class="frow"><span class="lbl2">Side</span><div class="seg" role="group" aria-label="Side"><button type="button" data-side="front" aria-pressed="${a.side === "front"}">Front</button><button type="button" data-side="back" aria-pressed="${a.side === "back"}">Back</button></div></div>
    ${rng("x", "Across", -8, 8, 0.1, " in")}${rng("y", "Up / down", -11, 9.5, 0.1, " in")}${rng("w", "Width", 0.5, 12, 0.1, " in")}${rng("rot", "Rotation", -180, 180, 1, "°")}${rng("op", "Opacity", 10, 100, 1, "%")}
    <div class="tools2" style="margin-top:6px"><button type="button" data-act="center"><svg class="i"><use href="#sliders"/></svg>Center across</button><button type="button" data-act="chest"><svg class="i"><use href="#shirt"/></svg>Left chest spot</button></div>
    <p class="err" id="areaerr">${inArea(a) ? "" : "This layer is outside the print area."}</p>
    <p class="hint">Measured from the center of the chest (front) or center back. Sizes are approximate until the print file is proofed.</p></div></section>
    <section class="box"><h2>Print method</h2><div class="bb">
    <div class="seg" role="group" aria-label="Print method"><button type="button" data-method="sublimation" aria-pressed="${a.method === "sublimation"}">Sublimation</button><button type="button" data-method="embroidery" aria-pressed="${a.method === "embroidery"}">Embroidery</button></div>
    <p class="hint">Embroidery on a sublimated jersey is quoted per design.</p></div></section>` + up;
};
L.personalize = () => `<section class="box"><h2><svg class="i"><use href="#user"/></svg>Personalization</h2><div class="bb">
  <div class="frow"><label for="np-name">Player name <span class="cnt" id="c-name">${S.np.name.length} / 15</span></label><input class="field" id="np-name" maxlength="15" autocomplete="off" value="${esc(S.np.name)}"></div>
  <div class="frow"><label for="np-num">Number <span class="cnt">0–99</span></label><input class="field" id="np-num" inputmode="numeric" maxlength="2" autocomplete="off" value="${esc(S.np.number)}"><p class="err" id="e-num"></p></div>
  <p class="hint">${NUMNAME ? `Name + number adds ${money(NUMNAME.price)} per jersey.` : ""} With a roster, each player’s row overrides these.</p></div></section>
  <section class="box"><h2><span style="font:900 italic 22px var(--head);color:var(--cyan2)">A</span>Font</h2><div class="bb"><div class="fontlist">
  <button type="button" aria-pressed="true">Barlow Condensed</button>
  <button type="button" disabled>Varsity, block and script fonts are added once they’re licensed for print.</button></div></div></section>
  <section class="box"><h2><span style="font:900 italic 22px var(--head);color:var(--cyan2)">#</span>Name &amp; number style</h2><div class="bb"><div class="np-styles">
  ${[["standard", "Standard"], ["outlined", "Outlined"], ["shadow", "Drop shadow"]].map(([id, l]) => `<button type="button" data-npstyle="${id}" aria-pressed="${S.np.style === id}"><span class="dm" style="${id === "outlined" ? "-webkit-text-stroke:1.5px #32b0d5;color:transparent" : id === "shadow" ? "text-shadow:3px 3px 0 #000" : ""}">23</span><small>${l}</small></button>`).join("")}</div></div></section>`;
R.personalize = () => `<section class="box"><h2><svg class="i"><use href="#drop"/></svg>Colors</h2><div class="bb">
  <div class="frow"><span class="lbl2">Name color</span>${small(S.np.nameColor, "data-ncol", PRINT_COLORS)}</div>
  <div class="frow"><span class="lbl2">Number color</span>${small(S.np.numColor, "data-mcol", PRINT_COLORS)}</div>
  <div class="frow"><span class="lbl2">Outline</span>${small(S.np.outline, "data-ocol", PRINT_COLORS, true)}</div></div></section>
  <section class="box"><div class="bh"><svg class="i"><use href="#users"/></svg>Team roster <span style="margin-left:auto;display:flex;gap:6px"><button class="btn btn-ghost btn-sm" type="button" data-act="csv" style="height:32px;font-size:13px">Import CSV</button><button class="btn btn-solid btn-sm" type="button" data-act="addplayer" style="height:32px;font-size:13px">+ Player</button></span></div><div class="bb">
  <input type="file" id="csvfile" accept=".csv,text/csv" class="sr">
  ${S.roster.length ? `<div class="roster-wrap"><table class="roster"><caption class="sr">Team roster</caption><thead><tr><th scope="col">Preview</th><th scope="col">#</th><th scope="col">Name</th><th scope="col">Size</th><th scope="col"><span class="sr">Delete</span></th></tr></thead><tbody>
    ${S.roster.map((r, i) => `<tr class="${i === S.rosterSel ? "sel" : ""} ${rosterErr(r) ? "bad" : ""}"><td><input type="radio" name="rsel" data-rsel="${i}" ${i === S.rosterSel ? "checked" : ""} aria-label="Preview row ${i + 1}" style="width:18px;height:18px;accent-color:#32b0d5"></td>
      <td class="num"><input data-rnum="${i}" value="${esc(r.num)}" maxlength="2" inputmode="numeric" aria-label="Number, row ${i + 1}"></td>
      <td><input data-rname="${i}" value="${esc(r.name)}" maxlength="15" aria-label="Name, row ${i + 1}"></td>
      <td><select data-rsize="${i}" aria-label="Size, row ${i + 1}"><option value="">—</option>${SIZE_G.choices.map((c) => `<option value="${c.id}" ${c.id === r.size ? "selected" : ""}>${c.label.replace("Adult ", "")}</option>`).join("")}</select></td>
      <td><button class="rowbtn" type="button" data-rdel="${i}" aria-label="Delete row ${i + 1}"><svg class="i" style="width:18px;height:18px"><use href="#trash"/></svg></button></td></tr>`).join("")}
  </tbody></table></div><p class="err" id="rerr">${S.roster.some(rosterErr) ? "Highlighted rows need a valid number (0–99) and a size." : ""}</p>` : '<p>No roster yet. Add players one at a time or import a CSV with columns <code>number,name,size</code>.</p>'}
  <div class="tools2" style="margin-top:8px"><button type="button" data-act="export" ${S.roster.length ? "" : "disabled"}><svg class="i"><use href="#download"/></svg>Export roster</button><button type="button" data-act="clearroster" ${S.roster.length ? "" : "disabled"}><svg class="i"><use href="#trash"/></svg>Clear roster</button></div>
  <p class="err" id="csverr" role="alert"></p></div></section>`;
function rosterErr(r) { return !SIZE_G.choices.some((c) => c.id === r.size) || (r.num !== "" && !/^\d{1,2}$/.test(r.num)) || r.name.length > 15; }
L.measure = () => `<section class="box"><h2><svg class="i"><use href="#ruler"/></svg>Size &amp; cut</h2><div class="bb">
  <div class="frow"><label for="m-size">Size ${S.roster.length ? "<small>(roster sets sizes per player)</small>" : ""}</label><select class="field" id="m-size" ${S.roster.length ? "disabled" : ""}><option value="">Select size</option>${SIZE_G.choices.map((c) => `<option value="${c.id}" ${c.id === S.size ? "selected" : ""}>${c.label}${c.priceAdjust ? ` (${c.priceAdjust > 0 ? "+" : "−"}${money(Math.abs(c.priceAdjust))})` : ""}</option>`).join("")}</select></div>
  <div class="frow"><span class="lbl2">Cut</span><div class="seg" role="group" aria-label="Cut">${CUT_G.choices.map((c) => `<button type="button" data-cut="${c.id}" aria-pressed="${S.cut === c.id}">${c.label}${c.priceAdjust ? ` (+${money(c.priceAdjust)})` : ""}</button>`).join("")}</div></div>
  <div class="frow"><label for="m-qty">Quantity</label><input class="field" id="m-qty" type="number" min="1" max="500" value="${S.roster.length || S.qty}" ${S.roster.length ? "disabled" : ""}></div></div></section>
  <section class="box"><h2><svg class="i"><use href="#user"/></svg>Saved profiles</h2><div class="bb">${profilesHtml()}</div></section>
  <section class="box"><h2><svg class="i"><use href="#file"/></svg>Guides</h2><div class="bb"><ul class="profiles"><li><a style="color:var(--cyan2);text-decoration:underline" href="measure-apparel.html">Apparel measurement guide</a></li><li><a style="color:var(--cyan2);text-decoration:underline" href="measure-suit.html">Skydiving suit measurement guide</a></li></ul></div></section>`;
function profilesHtml() {
  const pr = store.get("hak-meas-profiles", []);
  return pr.length ? `<ul class="profiles">${pr.map((p, i) => `<li><b>${esc(p.name)}</b><button type="button" data-pload="${i}">Use</button><button type="button" class="del" data-pdel="${i}" aria-label="Delete ${esc(p.name)}">Delete</button></li>`).join("")}</ul>` : "<p>No saved profiles in this browser yet.</p>";
}
R.measure = () => {
  const u = S.meas.units;
  return `<section class="box"><div class="bh"><svg class="i"><use href="#ruler"/></svg>Body measurements <span class="seg" role="group" aria-label="Units" style="margin-left:auto"><button type="button" data-units="in" aria-pressed="${u === "in"}">in</button><button type="button" data-units="cm" aria-pressed="${u === "cm"}">cm</button></span></div><div class="bb">
  <div class="seg" role="group" aria-label="Fit group" style="margin-bottom:12px">${[["men", "Men’s"], ["women", "Women’s"], ["youth", "Youth"]].map(([id, l]) => `<button type="button" data-mgroup="${id}" aria-pressed="${S.meas.group === id}">${l}</button>`).join("")}</div>
  <div class="mlist">${MEAS.map((m) => { const v = S.meas.vals[m.id]; const shown = v ? (v.unit === u ? v.value : +(v.unit === "in" ? v.value * 2.54 : v.value / 2.54).toFixed(1)) : "";
    return `<div class="mrow"><span class="badge-l" aria-hidden="true">${m.l}</span><label for="m-${m.id}">${m.label}<small>${m.sub}</small></label><span class="uin"><input class="field" id="m-${m.id}" data-meas="${m.id}" inputmode="decimal" value="${shown}" aria-describedby="me-${m.id}"><span>${u}</span></span><p class="err" id="me-${m.id}"></p></div>`; }).join("")}</div>
  <p class="hint">These are <b>body</b> measurements, not garment measurements. We keep the numbers in the units you typed them in.</p>
  <label class="consent"><input type="checkbox" id="m-consent" ${S.meas.consent ? "checked" : ""}> Save my measurements to a profile I can reuse. I can delete it anytime.</label>
  <div class="two"><input class="field" id="m-pname" placeholder="Profile name (e.g. My fit)" aria-label="Profile name" maxlength="30"><button class="btn btn-solid btn-sm" type="button" data-act="saveprofile" style="height:42px;justify-content:center">Save profile</button></div>
  <p class="err" id="perr" role="alert"></p></div></section>
  <section class="box"><h2><svg class="i"><use href="#layers"/></svg>Size chart</h2><div class="bb"><div class="state" style="padding:22px"><h3 style="font-size:19px">Verified chart coming</h3><p>Finished garment measurements per size are published once they’re checked against the production pattern. Until then we don’t recommend a size from your numbers.</p></div></div></section>`;
};
L.review = () => {
  const q = quote();
  return `<section class="box"><h2>Design specifications</h2><div class="bb"><table class="spec"><tbody>
  <tr><th scope="row">Product</th><td>${esc(PRODUCT.name)} (${PRODUCT.sku})</td></tr>
  <tr><th scope="row">Cut</th><td>${S.cut ? CUT_G.choices.find((c) => c.id === S.cut).label : '<span style="color:#f19a8f">Not chosen</span>'}</td></tr>
  <tr><th scope="row">Material</th><td>Taslan stock palette <span class="ph-tag">Specs to confirm</span></td></tr>
  ${PANELS.map((p) => `<tr><th scope="row">${p.label}</th><td><span class="chip-c" style="display:inline-block;width:16px;height:12px;border:1px solid #4a5d72;border-radius:2px;vertical-align:-1px;background:${PAL[S.colors[p.id]].hex}"></span> ${PAL[S.colors[p.id]].name}</td></tr>`).join("")}
  <tr><th scope="row">Artwork</th><td>${S.art.filter((a) => a.vis).map((a) => esc(a.name) + ` (${a.side}, ${a.w}" wide, ${a.method})`).join("<br>") || "None"}</td></tr>
  <tr><th scope="row">Personalization</th><td>${S.roster.length ? `Roster of ${S.roster.length}` : S.np.name || S.np.number ? `${esc(S.np.name || "—")} · #${esc(S.np.number || "—")}` : "None"}${S.np.name || S.np.number || S.roster.length ? ` · ${S.np.style}` : ""}</td></tr>
  </tbody></table></div></section>
  <section class="box"><h2>Sizing summary</h2><div class="bb">${S.roster.length ? `<p>${Object.entries(S.roster.reduce((m, r) => ((m[r.size || "?"] = (m[r.size || "?"] || 0) + 1), m), {})).map(([k, n]) => `${SIZE_G.choices.find((c) => c.id === k)?.label || "No size"} × ${n}`).join(" · ")}</p>` : `<p>${S.size ? SIZE_G.choices.find((c) => c.id === S.size).label + " × " + S.qty : "No size chosen"}</p>`}
  ${Object.keys(S.meas.vals).length ? `<table class="spec"><tbody>${MEAS.filter((m) => S.meas.vals[m.id]).map((m) => `<tr><th scope="row">${m.label} (body)</th><td>${S.meas.vals[m.id].value} ${S.meas.vals[m.id].unit}</td></tr>`).join("")}</tbody></table>` : ""}</div></section>`;
};
R.review = () => {
  const q = quote(); const ck = checks(); const ok = ck.every((c) => c[0]);
  return `<section class="box"><h2>Pricing summary</h2><div class="bb"><table class="spec price-tbl"><tbody>${q.lines.map(([l, v]) => `<tr><td>${esc(l)}</td><td>${v ? money(v) : "Included"}</td></tr>`).join("")}</tbody></table>
  <div class="price-total"><span>Estimated total (${q.count} item${q.count === 1 ? "" : "s"})</span><b>${money(q.total)}</b></div>
  <p class="hint">Estimate from catalog prices. The server reprices and validates this design revision before it goes in the cart. Shipping at checkout.</p></div></section>
  <section class="box"><h2>Checks</h2><div class="bb"><ul class="checks">${ck.map(([y, t]) => `<li class="${y ? "" : "no"}">${t}</li>`).join("")}</ul>
  ${CAPTAIN ? `<label class="consent" style="margin-top:12px"><input type="checkbox" id="captain" ${S.captain ? "checked" : ""}> Add ${esc(CAPTAIN.label.toLowerCase())} (+${money(CAPTAIN.price)}, one jersey)</label>` : ""}
  <label class="consent"><input type="checkbox" id="approve" ${S.approved ? "checked" : ""} ${ok ? "" : "disabled"}> I’ve checked colors, artwork, spelling and sizes. Approve revision R${S.rev}.</label>
  <p class="hint">Design ID: <b>Draft</b> (assigned when saved to your account) · Revision R${S.rev}</p></div></section>`;
};

function viewerFoot() {
  if (step === "review") return `<div class="snaps" style="padding:12px;border-top:1px solid var(--line)">${["front", "back", "left", "right"].map((v) => `<figure><img data-snap="${v}" alt="${v} view of the design"><figcaption>${v[0].toUpperCase() + v.slice(1)}</figcaption></figure>`).join("")}</div>`;
  return "";
}
function actionbar() {
  const i = STEPS.findIndex((s) => s.id === step);
  const prev = STEPS[i - 1], next = STEPS[i + 1];
  const back = prev ? `<a class="btn btn-ghost" href="${prev.href || "#" + prev.id}"><svg class="i" style="transform:rotate(180deg)"><use href="#chevr"/></svg> Back: ${prev.label}</a>` : "";
  const mid = `<button class="btn btn-ghost" type="button" data-act="save"><svg class="i"><use href="#save"/></svg> Save design</button><button class="btn btn-ghost" type="button" data-act="mydesigns"><svg class="i"><use href="#folder"/></svg> My designs</button>`;
  let fwd;
  if (next) fwd = `<a class="btn btn-solid" href="#${next.id}">Next: ${next.label} <svg class="i"><use href="#chevr"/></svg></a>`;
  else fwd = `<a class="btn btn-ghost" href="request-quote.html"><svg class="i"><use href="#file"/></svg> Request quote</a><button class="btn btn-solid" type="button" data-act="cart" ${S.approved ? "" : 'aria-disabled="true"'}><svg class="i"><use href="#cart"/></svg> Add to cart</button>`;
  return `${back}<span class="grow status" id="savestate" aria-live="polite">Draft saved in this browser</span>${mid}${fwd}`;
}
function render() {
  renderSteps();
  document.title = (STEPS.find((s) => s.id === step)?.label || "Design") + " | Design Studio | Hoodoo AK";
  $("#left").innerHTML = L[step]();
  $("#right").innerHTML = R[step]();
  $("#vfoot-extra").innerHTML = viewerFoot();
  $("#actionbar").innerHTML = actionbar();
  $("#stitle").textContent = { colors: "Colors & materials", artwork: "Artwork & logo placement", personalize: "Personalization & team numbers", measure: "Sizing & measurements", review: "Design review & pricing" }[step];
  if (step === "artwork" && S.art.find((a) => a.id === S.artSel)?.side === "back") setView("back");
  if (step === "personalize") setView("back");
  if (step === "colors" || step === "measure") setView("front");
  if (step === "review") snapAll();
  wire();
}
async function snapAll() {
  if (!V.ready) { setTimeout(snapAll, 400); return; }
  await rebuildDecals();
  const keep = V.camera.position.clone(); const tw = V.tween; V.tween = null;
  const cv = V.renderer.domElement, w0 = cv.clientWidth, h0 = cv.clientHeight, a0 = V.camera.aspect;
  V.renderer.setSize(640, 480, false); V.camera.aspect = 4 / 3; V.camera.updateProjectionMatrix();
  for (const v of ["front", "back", "left", "right"]) {
    setView(v, true); V.controls.update(); V.renderer.render(V.scene, V.camera);
    const img = $(`[data-snap="${v}"]`); if (img) img.src = cv.toDataURL("image/jpeg", 0.85);
  }
  V.renderer.setSize(w0, h0, false); V.camera.aspect = a0; V.camera.updateProjectionMatrix();
  V.camera.position.copy(keep); V.tween = tw;
}

/* ---------- events ---------- */
function wire() {
  $$("[data-panel]").forEach((b) => b.onclick = () => { S.panel = b.dataset.panel; changed({ keepApproval: true }); render(); });
  $$("[data-color]").forEach((b) => b.onclick = () => { S.colors[S.panel] = b.dataset.color; applyColors(); changed(); render(); $(`[data-color="${b.dataset.color}"]`)?.focus(); });
  $$("[data-preset]").forEach((b) => b.onclick = () => { S.colors = { ...PRESETS[+b.dataset.preset].c }; applyColors(); changed(); render(); });
  $$("[data-act]").forEach((b) => b.onclick = () => act(b.dataset.act, b));
  // artwork
  $$("[data-sel]").forEach((b) => b.onclick = () => { S.artSel = b.dataset.sel; changed({ keepApproval: true }); render(); const a = S.art.find((x) => x.id === S.artSel); setView(a.side); });
  $$("[data-vis]").forEach((b) => b.onclick = () => { const a = S.art.find((x) => x.id === b.dataset.vis); a.vis = !a.vis; changed(); rebuildDecals(); render(); });
  const a = S.art.find((x) => x.id === S.artSel);
  $$("[data-tf]").forEach((inp) => inp.oninput = () => {
    a[inp.dataset.tf] = +inp.value; $("#o-" + inp.dataset.tf).textContent = inp.value + ({ rot: "°", op: "%" }[inp.dataset.tf] || " in");
    $("#areaerr").textContent = inArea(a) ? "" : "This layer is outside the print area.";
    changed(); queueDecals();
  });
  const ln = $("#lname"); if (ln) ln.onchange = () => { a.name = ln.value.trim() || "Layer"; changed(); render(); };
  $$("[data-side]").forEach((b) => b.onclick = () => { a.side = b.dataset.side; changed(); rebuildDecals(); setView(a.side); render(); });
  $$("[data-method]").forEach((b) => b.onclick = () => { a.method = b.dataset.method; changed(); render(); });
  $$("[data-lib]").forEach((b) => b.onclick = () => addLayer(b.dataset.lib, "Hoodoo AK logo"));
  const file = $("#artfile"), drop = $("#dropzone");
  if (file) {
    file.onchange = () => file.files[0] && readArt(file.files[0]);
    drop.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); file.click(); } };
    ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
    ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
    drop.addEventListener("drop", (e) => e.dataTransfer.files[0] && readArt(e.dataTransfer.files[0]));
  }
  // personalization
  const nm = $("#np-name"), nu = $("#np-num");
  if (nm) nm.oninput = () => { S.np.name = nm.value; $("#c-name").textContent = nm.value.length + " / 15"; S.rosterSel = -1; changed(); queueDecals(); };
  if (nu) nu.oninput = () => { const ok = /^\d{0,2}$/.test(nu.value); $("#e-num").textContent = ok ? "" : "Numbers only, 0–99."; nu.classList.toggle("bad", !ok); if (ok) { S.np.number = nu.value; S.rosterSel = -1; changed(); queueDecals(); } };
  $$("[data-npstyle]").forEach((b) => b.onclick = () => { S.np.style = b.dataset.npstyle; changed(); queueDecals(); render(); });
  $$("[data-ncol]").forEach((b) => b.onclick = () => { S.np.nameColor = b.dataset.ncol; changed(); queueDecals(); render(); });
  $$("[data-mcol]").forEach((b) => b.onclick = () => { S.np.numColor = b.dataset.mcol; changed(); queueDecals(); render(); });
  $$("[data-ocol]").forEach((b) => b.onclick = () => { S.np.outline = b.dataset.ocol; changed(); queueDecals(); render(); });
  $$("[data-rsel]").forEach((r) => r.onchange = () => { S.rosterSel = +r.dataset.rsel; changed({ keepApproval: true }); queueDecals(); render(); });
  $$("[data-rnum]").forEach((r) => r.onchange = () => { S.roster[+r.dataset.rnum].num = r.value.trim(); changed(); queueDecals(); render(); });
  $$("[data-rname]").forEach((r) => r.onchange = () => { S.roster[+r.dataset.rname].name = r.value.trim().toUpperCase(); changed(); queueDecals(); render(); });
  $$("[data-rsize]").forEach((r) => r.onchange = () => { S.roster[+r.dataset.rsize].size = r.value; changed(); render(); });
  $$("[data-rdel]").forEach((r) => r.onclick = () => { S.roster.splice(+r.dataset.rdel, 1); S.rosterSel = Math.min(S.rosterSel, S.roster.length - 1); changed(); queueDecals(); render(); });
  const csv = $("#csvfile"); if (csv) csv.onchange = () => csv.files[0] && importCsv(csv.files[0]);
  // measure
  const sz = $("#m-size"); if (sz) sz.onchange = () => { S.size = sz.value; changed(); };
  const qt = $("#m-qty"); if (qt) qt.oninput = () => { S.qty = Math.max(1, Math.min(500, parseInt(qt.value, 10) || 1)); changed(); };
  $$("[data-cut]").forEach((b) => b.onclick = () => { S.cut = b.dataset.cut; changed(); render(); });
  $$("[data-units]").forEach((b) => b.onclick = () => { S.meas.units = b.dataset.units; changed({ keepApproval: true }); render(); });
  $$("[data-mgroup]").forEach((b) => b.onclick = () => { S.meas.group = b.dataset.mgroup; changed({ keepApproval: true }); render(); });
  $$("[data-meas]").forEach((inp) => inp.onchange = () => {
    const m = MEAS.find((x) => x.id === inp.dataset.meas); const raw = inp.value.trim(); const err = $("#me-" + m.id);
    if (!raw) { delete S.meas.vals[m.id]; err.textContent = ""; inp.classList.remove("bad"); changed(); return; }
    const v = Number(raw); const inches = S.meas.units === "in" ? v : v / 2.54;
    if (!isFinite(v) || inches < m.min || inches > m.max) {
      err.textContent = `Enter ${m.label.toLowerCase()} between ${S.meas.units === "in" ? m.min + " and " + m.max + " in" : Math.round(m.min * 2.54) + " and " + Math.round(m.max * 2.54) + " cm"}.`;
      inp.classList.add("bad"); return;
    }
    err.textContent = ""; inp.classList.remove("bad");
    S.meas.vals[m.id] = { value: +v.toFixed(1), unit: S.meas.units }; changed();
  });
  const cons = $("#m-consent"); if (cons) cons.onchange = () => { S.meas.consent = cons.checked; changed({ keepApproval: true }); };
  $$("[data-pload]").forEach((b) => b.onclick = () => { const p = store.get("hak-meas-profiles", [])[+b.dataset.pload]; S.meas.vals = { ...p.vals }; S.meas.group = p.group; changed(); render(); toast("Loaded profile <b>" + esc(p.name) + "</b>"); });
  $$("[data-pdel]").forEach((b) => b.onclick = () => { const pr = store.get("hak-meas-profiles", []); pr.splice(+b.dataset.pdel, 1); store.set("hak-meas-profiles", pr); render(); });
  // review
  const ap = $("#approve"); if (ap) ap.onchange = () => { S.approved = ap.checked; changed({ keepApproval: true }); $("#actionbar").innerHTML = actionbar(); wireBar(); };
  const cp = $("#captain"); if (cp) cp.onchange = () => { S.captain = cp.checked; changed(); render(); };
}
function wireBar() { $$("#actionbar [data-act]").forEach((b) => b.onclick = () => act(b.dataset.act, b)); }
let dq; function queueDecals() { clearTimeout(dq); dq = setTimeout(rebuildDecals, 80); }
function addLayer(src, name) {
  const id = "a" + Date.now().toString(36);
  S.art.push({ id, name, src, side: "front", x: 0, y: 0, w: 6, rot: 0, op: 100, vis: true, method: "sublimation" });
  S.artSel = id; changed(); rebuildDecals(); setView("front"); render();
}
function readArt(f) {
  const err = $("#uperr");
  const okType = /^image\/(png|jpeg|webp|svg\+xml)$/.test(f.type) || /\.(png|jpe?g|webp|svg)$/i.test(f.name);
  if (!okType) { err.textContent = "That file type isn’t supported here. Use PNG, JPG, WEBP or SVG — or send vector files with a quote."; return; }
  if (f.size > 10 * 1024 * 1024) { err.textContent = "That file is over 10 MB."; return; }
  const r = new FileReader();
  r.onload = () => { err.textContent = ""; addLayer(r.result, f.name.replace(/\.[^.]+$/, "").slice(0, 40)); };
  r.onerror = () => (err.textContent = "Couldn’t read that file.");
  r.readAsDataURL(f);
}
function importCsv(f) {
  const r = new FileReader();
  r.onload = () => {
    const rows = String(r.result).split(/\r?\n/).map((l) => l.split(",").map((x) => x.trim().replace(/^"|"$/g, ""))).filter((c) => c.some(Boolean));
    if (rows.length && /num|#/i.test(rows[0][0])) rows.shift();
    const sizeOf = (s) => { s = (s || "").toLowerCase().replace(/^adult\s*/, "").replace(/\s+/g, ""); return SIZE_G.choices.find((c) => c.id === s || c.label.toLowerCase().replace(/^adult\s*/, "").replace(/\s+/g, "") === s)?.id || ""; };
    const add = rows.slice(0, 200).map((c) => ({ num: c[0] || "", name: (c[1] || "").toUpperCase().slice(0, 15), size: sizeOf(c[2]) }));
    if (!add.length) { $("#csverr").textContent = "No rows found. Use columns: number,name,size"; return; }
    S.roster = S.roster.concat(add); S.rosterSel = S.rosterSel < 0 ? 0 : S.rosterSel; changed(); queueDecals(); render();
    const bad = add.filter(rosterErr).length;
    toast(`Imported ${add.length} player${add.length === 1 ? "" : "s"}${bad ? ` — <b>${bad}</b> need a fix (highlighted)` : ""}.`);
  };
  r.readAsText(f);
}
function act(a, el) {
  const sel = S.art.find((x) => x.id === S.artSel);
  if (a === "paintall") { PANELS.forEach((p) => (S.colors[p.id] = S.colors[S.panel])); applyColors(); changed(); render(); }
  if (a === "resetpanel") { S.colors[S.panel] = DEFAULT_COLORS[S.panel]; applyColors(); changed(); render(); }
  if (a === "resetall") { S.colors = { ...DEFAULT_COLORS }; applyColors(); changed(); render(); }
  if (a === "upload") { location.hash = "#artwork"; setTimeout(() => $("#artfile")?.click(), 50); }
  if (a === "addtext") {
    const t = prompt("Text for the new layer (up to 24 characters):", "HOODOO AK"); if (!t) return;
    const c = document.createElement("canvas"); c.width = 1200; c.height = 300; const g = c.getContext("2d");
    g.font = 'italic 900 220px "Barlow Condensed", sans-serif'; g.fillStyle = "#ffffff"; g.textAlign = "center"; g.textBaseline = "middle";
    let s = 220; while (g.measureText(t).width > 1160 && s > 40) { s -= 10; g.font = `italic 900 ${s}px "Barlow Condensed", sans-serif`; }
    g.fillText(t.slice(0, 24).toUpperCase(), 600, 160); addLayer(c.toDataURL("image/png"), "Text — " + t.slice(0, 24));
  }
  if (a === "dup" && sel) { const id = "a" + Date.now().toString(36); S.art.splice(S.art.indexOf(sel) + 1, 0, { ...sel, id, name: sel.name + " copy", x: sel.x + 0.5 }); S.artSel = id; changed(); rebuildDecals(); render(); }
  if ((a === "up" || a === "down") && sel) { const i = S.art.indexOf(sel), j = a === "up" ? i - 1 : i + 1; [S.art[i], S.art[j]] = [S.art[j], S.art[i]]; changed(); rebuildDecals(); render(); }
  if (a === "del" && sel) { S.art.splice(S.art.indexOf(sel), 1); S.artSel = S.art[0]?.id || ""; changed(); rebuildDecals(); render(); }
  if (a === "center" && sel) { sel.x = 0; changed(); rebuildDecals(); render(); }
  if (a === "chest" && sel) { Object.assign(sel, { side: "front", x: 3.6, y: 3.2, w: Math.min(sel.w, 4) }); changed(); rebuildDecals(); setView("front"); render(); }
  if (a === "addplayer") { S.roster.push({ num: "", name: "", size: S.size || "" }); S.rosterSel = S.roster.length - 1; changed(); render(); $$("[data-rnum]").pop()?.focus(); }
  if (a === "csv") $("#csvfile").click();
  if (a === "clearroster") { if (confirm("Remove all players from the roster?")) { S.roster = []; S.rosterSel = -1; changed(); queueDecals(); render(); } }
  if (a === "export") {
    const txt = "number,name,size\n" + S.roster.map((r) => [r.num, r.name, SIZE_G.choices.find((c) => c.id === r.size)?.label || ""].join(",")).join("\n");
    const link = document.createElement("a"); link.href = URL.createObjectURL(new Blob([txt], { type: "text/csv" })); link.download = "hoodoo-roster.csv"; link.click();
  }
  if (a === "saveprofile") {
    const err = $("#perr"); const name = $("#m-pname").value.trim();
    if (!S.meas.consent) { err.textContent = "Tick the box to allow saving your measurements."; return; }
    if (!Object.keys(S.meas.vals).length) { err.textContent = "Enter at least one measurement first."; return; }
    if (!name) { err.textContent = "Give the profile a name."; return; }
    const pr = store.get("hak-meas-profiles", []); pr.push({ name, group: S.meas.group, vals: { ...S.meas.vals } });
    err.textContent = store.set("hak-meas-profiles", pr) ? "" : "Couldn’t save the profile in this browser."; render(); toast("Saved profile <b>" + esc(name) + "</b>");
  }
  if (a === "save") {
    const name = prompt("Name this design:", S.savedName || "My jersey"); if (!name) return;
    S.savedName = name; const list = store.get("hak-designs", []);
    const i = list.findIndex((d) => d.name === name); const snap = { name, at: new Date().toISOString(), s: S };
    if (i > -1) list[i] = snap; else list.unshift(snap);
    toast(store.set("hak-designs", list.slice(0, 12)) ? `Saved <b>${esc(name)}</b> in this browser.<br><small style="color:#9fb0c3">On the live site, designs save to your account.</small>` : "<b>Couldn’t save.</b> Browser storage is full — remove large uploads and try again.");
  }
  if (a === "mydesigns") openDesigns();
  if (a === "cart") {
    if (!S.approved) { toast("Approve the design on this page before adding it to the cart."); $("#approve")?.focus(); return; }
    const q = quote();
    if (!window.HAKCart) { toast("Cart unavailable."); return; }
    const did = S.designId || (S.designId = "D-" + Date.now().toString(36).toUpperCase());
    const groups = {};
    (S.roster.length ? S.roster : [{ size: S.size, name: S.np.name, num: S.np.number, n: S.qty }]).forEach((r) => {
      const np = !!(r.name || r.num); const k = r.size + "|" + np;
      groups[k] = groups[k] || { size: r.size, np, qty: 0 }; groups[k].qty += r.n || 1;
    });
    let ok = true;
    Object.values(groups).forEach((g) => {
      const addons = []; if (g.np && NUMNAME) addons.push(NUMNAME.id);
      ok = window.HAKCart.add({ product: PRODUCT.id, name: PRODUCT.name, img: PRODUCT.img, href: "studio.html#review", sel: { size: g.size, fit: S.cut }, addons, qty: g.qty,
        design: { id: did, rev: S.rev, summary: PANELS.map((p) => p.label + " " + PAL[S.colors[p.id]].name).join(", ") + (S.roster.length ? " · roster" : "") } }) && ok;
    });
    if (S.captain && CAPTAIN) ok = window.HAKCart.add({ product: PRODUCT.id, name: CAPTAIN.label, img: PRODUCT.img, href: "studio.html#review", sel: { size: Object.values(groups)[0].size, fit: S.cut }, addons: [CAPTAIN.id], qty: 1, addonOnly: true, design: { id: did, rev: S.rev, summary: "Captain / alternate patch" } }) && ok;
    changed({ keepApproval: true });
    toast(ok ? `<b>Added to cart:</b> ${q.count} × ${esc(PRODUCT.name)}, design ${did} R${S.rev}.<br><a href="checkout-cart.html" style="color:#43c3ff;text-decoration:underline">View cart &amp; check out</a>` : "<b>Couldn’t add to cart.</b> Browser storage is full.");
  }
}
function openDesigns() {
  const list = store.get("hak-designs", []);
  const m = document.createElement("div"); m.className = "modal";
  m.innerHTML = `<div class="dlg" role="dialog" aria-modal="true" aria-labelledby="dl-h"><h2 id="dl-h">My designs</h2>
    ${list.length ? `<ul class="profiles">${list.map((d, i) => `<li><b>${esc(d.name)}</b><span style="color:var(--muted);font-size:12.5px">${new Date(d.at).toLocaleString()}</span><button type="button" data-dload="${i}">Open</button><button type="button" class="del" data-ddel="${i}">Delete</button></li>`).join("")}</ul>` : '<div class="state" style="padding:22px"><h3 style="font-size:20px">No saved designs</h3><p>Use “Save design” to keep a copy in this browser.</p></div>'}
    <div style="display:flex;gap:10px;margin-top:14px"><a class="btn btn-ghost btn-sm" href="studio.html?new=1#colors">Start a new design</a><button class="btn btn-solid btn-sm" type="button" data-close style="margin-left:auto">Close</button></div></div>`;
  document.body.appendChild(m);
  const close = () => { m.remove(); document.removeEventListener("keydown", esc_); };
  const esc_ = (e) => e.key === "Escape" && close();
  document.addEventListener("keydown", esc_);
  m.onclick = (e) => e.target === m && close();
  $("[data-close]", m).onclick = close; $("[data-close]", m).focus();
  $$("[data-dload]", m).forEach((b) => b.onclick = () => { S = Object.assign(fresh(), list[+b.dataset.dload].s); changed({ keepApproval: true }); applyColors(); rebuildDecals(); close(); render(); });
  $$("[data-ddel]", m).forEach((b) => b.onclick = () => { list.splice(+b.dataset.ddel, 1); store.set("hak-designs", list); close(); openDesigns(); });
}

/* ---------- viewer buttons ---------- */
$$("[data-view]").forEach((b) => b.onclick = () => setView(b.dataset.view));
$("#zin").onclick = () => zoom(0.85); $("#zout").onclick = () => zoom(1.18);
$("#vreset").onclick = () => setView("front", true);
$("#vfull").onclick = () => { const v = $("#viewer"); if (document.fullscreenElement) document.exitFullscreen(); else v.requestFullscreen?.(); };

initViewer();
render();
