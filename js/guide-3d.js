/* 3D previews for the guided shop (shop-guide.html).
   Shirts and suits are our own CLO3D patterns (models/guide, made by tools/storefront/guide_models.py).
   The airplane, seats and plate carrier are simple shapes drawn here: they show colors and options, not exact fit. */
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const IN = 0.0254;
const V = (x, y, z) => new THREE.Vector3(x, y, z);

/* ---------- materials ---------- */
function clothTexture() {
  const c = document.createElement("canvas"); c.width = c.height = 64;
  const g = c.getContext("2d"); g.fillStyle = "#808080"; g.fillRect(0, 0, 64, 64);
  for (let i = 0; i < 64; i += 4) { g.fillStyle = "rgba(255,255,255,.16)"; g.fillRect(i, 0, 2, 64); g.fillStyle = "rgba(0,0,0,.16)"; g.fillRect(0, i, 64, 2); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; return t;
}
function quiltTexture() {
  const c = document.createElement("canvas"); c.width = c.height = 128;
  const g = c.getContext("2d"), d = g.createRadialGradient(64, 64, 4, 64, 64, 90);
  d.addColorStop(0, "#fff"); d.addColorStop(1, "#666"); g.fillStyle = d; g.fillRect(0, 0, 128, 128);
  g.strokeStyle = "#000"; g.lineWidth = 7; g.beginPath(); g.moveTo(0, 0); g.lineTo(128, 128); g.moveTo(128, 0); g.lineTo(0, 128); g.stroke();
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; return t;
}
class Kit {
  constructor() { this.zones = {}; this.root = new THREE.Group(); this.flags = {}; this.cloth = clothTexture(); }
  zone(name, opts = {}) {
    if (!this.zones[name]) this.zones[name] = new THREE.MeshStandardMaterial({ color: "#777", roughness: 0.88, metalness: 0, side: THREE.DoubleSide, ...opts });
    return this.zones[name];
  }
  fixed(color, opts = {}) { return new THREE.MeshStandardMaterial({ color, roughness: 0.6, side: THREE.DoubleSide, ...opts }); }
  add(geo, mat, parent) { const m = new THREE.Mesh(geo, mat); (parent || this.root).add(m); return m; }
  group(parent) { const g = new THREE.Group(); (parent || this.root).add(g); return g; }
  flag(name, fn) { (this.flags[name] = this.flags[name] || []).push(fn); }
}

/* Surface through cross-sections. rings: arrays of Vector3 with the same length. */
function loft(rings, capStart, capEnd) {
  const n = rings[0].length, pos = [], uv = [], idx = [];
  rings.forEach((r, i) => r.forEach((p, j) => { pos.push(p.x, p.y, p.z); uv.push(j / (n - 1), i / (rings.length - 1)); }));
  for (let i = 0; i < rings.length - 1; i++) for (let j = 0; j < n - 1; j++) { const a = i * n + j, b = a + n; idx.push(a, b, a + 1, b, b + 1, a + 1); }
  const cap = (i, flip) => { const c = V(0, 0, 0); rings[i].forEach((p) => c.add(p)); c.multiplyScalar(1 / n); const k = pos.length / 3; pos.push(c.x, c.y, c.z); uv.push(0.5, 0.5); for (let j = 0; j < n - 1; j++) { const a = i * n + j; flip ? idx.push(k, a + 1, a) : idx.push(k, a, a + 1); } };
  if (capStart) cap(0, false); if (capEnd) cap(rings.length - 1, true);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals();
  return g;
}
function lerpTable(t, x) {
  if (x <= t[0][0]) return t[0].slice(1);
  for (let i = 1; i < t.length; i++) if (x <= t[i][0]) { const a = t[i - 1], b = t[i], f = (x - a[0]) / (b[0] - a[0]); return a.slice(1).map((v, k) => v + (b[k + 1] - v) * f); }
  return t[t.length - 1].slice(1);
}
const range = (a, b, n) => Array.from({ length: n + 1 }, (_, i) => a + ((b - a) * i) / n);
/* Box with rounded edges, centered. */
function roundBox(w, h, d, r, seg = 4) {
  r = Math.min(r, w / 2 - 1e-4, h / 2 - 1e-4, d / 2 - 1e-4);
  const g = new THREE.BoxGeometry(w, h, d, seg * 3, seg * 3, seg * 3), p = g.attributes.position, v = V(0, 0, 0), c = V(0, 0, 0);
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i);
    c.set(THREE.MathUtils.clamp(v.x, -w / 2 + r, w / 2 - r), THREE.MathUtils.clamp(v.y, -h / 2 + r, h / 2 - r), THREE.MathUtils.clamp(v.z, -d / 2 + r, d / 2 - r));
    v.sub(c); if (v.lengthSq() > 1e-12) v.normalize().multiplyScalar(r); v.add(c); p.setXYZ(i, v.x, v.y, v.z);
  }
  // texture runs at the same real size on every face
  const uv = g.attributes.uv, per = uv.count / 6, dims = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];
  for (let i = 0; i < uv.count; i++) { const q = dims[Math.floor(i / per)]; uv.setXY(i, (uv.getX(i) - 0.5) * q[0] * 10, (uv.getY(i) - 0.5) * q[1] * 10); }
  g.computeVertexNormals(); return g;
}

/* ---------- airplane (high-wing Cessna shape) ---------- */
const PLANES = { // meters, from published overall sizes; the shape itself is simplified
  c150: { half: 4.98, scale: 1, len: 1 }, c206: { half: 5.55, scale: 1.14, len: 1.12 }, c207: { half: 5.55, scale: 1.14, len: 1.27 },
};
function plane(k, s) {
  const P = PLANES[s.size] || PLANES.c150, L = P.len, S = P.scale;
  const white = k.fixed("#e9ecee", { roughness: 0.35 }), trim = k.fixed("#7b8893", { roughness: 0.4 }), glass = k.fixed("#1b2b38", { roughness: 0.08, metalness: 0.3 }), dark = k.fixed("#1a1c1f"), metal = k.fixed("#9aa3aa", { metalness: 0.6, roughness: 0.35 });
  // x, bottom, top, half width, squareness
  const F = [[-2.72, 0.86, 1.2, 0.24, 2.2], [-2.6, 0.76, 1.28, 0.37, 2.4], [-2.2, 0.66, 1.34, 0.45, 2.8], [-1.62, 0.58, 1.38, 0.5, 3], [-1.35, 0.56, 1.52, 0.52, 3], [-0.82, 0.55, 1.9, 0.53, 3.2], [-0.3, 0.55, 1.95, 0.53, 3.4], [0.55, 0.56, 1.94, 0.5, 3.2], [1.1, 0.64, 1.72, 0.42, 2.8], [1.7, 0.76, 1.5, 0.32, 2.4], [3.9, 1.06, 1.4, 0.06, 2]].map((r) => [r[0] * L, r[1] * S, r[2] * S, r[3] * S, r[4]]);
  const at = (x, a, off) => { const [b, t, w, n] = lerpTable(F, x), cy = (b + t) / 2, ry = (t - b) / 2 + off, rz = w + off, c = Math.cos(a), si = Math.sin(a); return V(x, cy + Math.sign(si) * Math.pow(Math.abs(si), 2 / n) * ry, Math.sign(c) * Math.pow(Math.abs(c), 2 / n) * rz); };
  const skin = (x0, x1, a0, a1, off, nx = 12, na = 40) => range(x0, x1, nx).map((x) => range(a0, a1, na).map((a) => at(x, a, off)));
  const air = k.group();
  k.add(loft(range(F[0][0], F[F.length - 1][0], 60).map((x) => range(0, Math.PI * 2, 48).map((a) => at(x, a, 0))), true, true), white, air);
  k.add(loft(skin(-1.34 * L, -0.84 * L, 0.5, Math.PI - 0.5, 0.008)), glass, air);
  [[0.06, 0.62], [Math.PI - 0.62, Math.PI - 0.06]].forEach(([a, b]) => { k.add(loft(skin(-0.78 * L, 0.0 * L, a, b, 0.008)), glass, air); k.add(loft(skin(0.07 * L, 0.62 * L, a, b, 0.008)), glass, air); });
  [[-0.32, -0.12], [Math.PI + 0.12, Math.PI + 0.32]].forEach(([a, b]) => k.add(loft(skin(-2.4 * L, 3.2 * L, a, b, 0.006, 40, 4)), trim, air));
  // wing: z from root to tip
  const wingY = 1.98 * S, le = -0.95 * L, chord = (z) => { const f = Math.abs(z) / P.half; return 1.63 * S * (f < 0.55 ? 1 : 1 - ((f - 0.55) / 0.45) * 0.31); };
  const foil = [[1, 0], [0.75, 0.045], [0.5, 0.082], [0.3, 0.098], [0.15, 0.085], [0.06, 0.057], [0.015, 0.028], [0, 0.004], [0.015, -0.014], [0.06, -0.026], [0.15, -0.034], [0.3, -0.037], [0.5, -0.03], [0.75, -0.016], [1, 0]];
  const ring = (z, off, cuff = 0) => { const c = chord(z), f = Math.abs(z) / P.half, x0 = le + (f < 0.55 ? 0 : ((f - 0.55) / 0.45) * 0.14 * S); return foil.map(([u, t]) => V(x0 - cuff * (1 - u) + u * c + (u - 0.45) * off * 2.2, wingY + Math.abs(z) * 0.03 + t * c * 1.15 + (t >= 0.003 || u === 0 ? off : -off) * (u === 1 ? 0 : 1), z)); };
  const tip = (z0, sign, off, out) => [0, 0.45, 0.78, 0.95].map((f) => { const r = ring(z0, off), c = V(0, 0, 0); r.forEach((p) => c.add(p)); c.multiplyScalar(1 / r.length); const q = Math.sqrt(1 - f * f); return r.map((p) => V(c.x + (p.x - c.x) * (0.55 + 0.45 * q), c.y + (p.y - c.y) * q, z0 + sign * out * f)); });
  const wing = k.group(air), cover = k.group(), main = k.zone("main", { bumpMap: k.cloth, bumpScale: 0.6 });
  function buildWing(ext, vg, stol) {
    [wing, cover].forEach((g) => { g.children.slice().forEach((m) => { m.geometry.dispose(); g.remove(m); }); });
    const end = P.half - 0.12, cuff = stol ? 0.05 * S : 0;
    [1, -1].forEach((sg) => {
      const zs = (a, b, n) => range(a, b, n).map((z) => z * sg);
      const grow = ext ? 0.457 : 0; // 18 in each side
      const zmap = (z) => z; // spans past the stock tip keep the tip chord
      k.add(loft(zs(0.3 * S, end + grow, 24).map((z) => ring(Math.sign(z) * Math.min(Math.abs(zmap(z)), end), 0, cuff).map((p) => V(p.x, p.y, z)))), white, wing);
      k.add(loft(tip(end * sg, sg, 0, 0.14).map((r) => r.map((p) => V(p.x, p.y, p.z + grow * sg))), false, true), white, wing);
      if (s.cover !== "wing") return;
      const off = 0.028, root = 0.6 * S, stop = end + grow, cz = (z) => ring(Math.min(z, end) * sg, off, cuff).map((p) => V(p.x, p.y, z * sg));
      // solid panels with narrow mesh vents between them
      const mesh = k.fixed("#2a3036", { roughness: 1 }), vents = [0.36, 0.7].map((f) => root + (stop - root) * f), tipAt = stop - 0.55, edges = [root, ...vents.flatMap((v) => [v - 0.055, v + 0.055]), tipAt], tips = k.zone("tips", { bumpMap: k.cloth, bumpScale: 0.6 });
      for (let i = 0; i < edges.length - 1; i++) k.add(loft(range(edges[i], edges[i + 1], i % 2 ? 1 : 10).map(cz)), i % 2 ? mesh : main, cover);
      k.add(loft(tip(end * sg, sg, off, 0.17).map((r) => r.map((p) => V(p.x, p.y, p.z + grow * sg))), false, true), tips, cover); k.add(loft(range(tipAt, stop, 4).map(cz)), tips, cover);
      if (vg) k.add(loft(range(root + 0.03, stop - 0.03, 12).map((z) => cz(z).slice(4, 6).map((p) => V(p.x, p.y + 0.012, p.z)))), k.fixed("#c9d2d9", { roughness: 0.25 }), cover);
      const red = k.fixed("#d3202a");
      [0.25, 0.75].forEach((f) => { const z = root + (stop - root) * f, p = cz(z)[7]; const m = k.add(new THREE.PlaneGeometry(0.076, 0.6), red, cover); m.position.set(p.x - 0.01, p.y - 0.3, p.z); m.rotation.y = Math.PI / 2; });
    });
  }
  const st = { ext: false, vg: false, stol: false }; buildWing(false, false, false);
  ["ext", "vg", "stol"].forEach((n) => k.flag(n, (on) => { if (st[n] !== on) { st[n] = on; buildWing(st.ext, st.vg, st.stol); } }));
  // tail
  const flat = (rows) => loft(rows.map(([c, y, z, len, t]) => [[1, 0], [0.5, t], [0, 0], [0.5, -t], [1, 0]].map(([u, q]) => V(c + u * len, y + (z === null ? 0 : q), z === null ? q : z))), true, true);
  [1, -1].forEach((sg) => k.add(flat([[2.95 * L, 1.3 * S, 0.04 * sg, 1.05, 0.05], [3.25 * L, 1.3 * S, 1.5 * S * sg, 0.72, 0.03]]), white, air));
  k.add(flat([[2.75 * L, 1.3 * S, null, 1.25, 0.05], [3.45 * L, 2.35 * S, null, 0.75, 0.03]]), white, air);
  if (s.cover !== "tail") k.add(flat([[3.46 * L, 1.45 * S, null, 0.5, 0.052], [3.7 * L, 2.3 * S, null, 0.44, 0.034]]), trim, air);
  if (s.cover === "tail") { // slightly larger copies of the tail surfaces
    const main = k.zone("main", { bumpMap: k.cloth, bumpScale: 0.6 });
    [1, -1].forEach((sg) => k.add(flat([[2.92 * L, 1.3 * S, 0.16 * sg, 1.12, 0.08], [3.21 * L, 1.3 * S, 1.56 * S * sg, 0.8, 0.055]]), main, cover));
    k.add(flat([[2.78 * L, 1.42 * S, null, 1.27, 0.08], [3.4 * L, 2.4 * S, null, 0.85, 0.055]]), main, cover);
  }
  // struts, gear, prop
  const rod = (a, b, r, m) => { const d = b.clone().sub(a), g = new THREE.CylinderGeometry(r, r, d.length(), 10); const q = k.add(g, m, air); q.position.copy(a).addScaledVector(d, 0.5); q.quaternion.setFromUnitVectors(V(0, 1, 0), d.normalize()); };
  const wheel = (x, y, z, r) => { const m = k.add(new THREE.TorusGeometry(r * 0.68, r * 0.34, 12, 24), dark, air); m.position.set(x, y, z); k.add(new THREE.CylinderGeometry(r * 0.4, r * 0.4, 0.1, 16).rotateX(Math.PI / 2), metal, air).position.set(x, y, z); };
  [1, -1].forEach((sg) => { rod(V(-0.55 * L, 0.72 * S, 0.5 * S * sg), V(-0.45 * L, 2.0 * S, 2.15 * S * sg), 0.032, white); rod(V(0.1 * L, 0.62 * S, 0.45 * S * sg), V(0.15 * L, 0.24, 1.15 * S * sg), 0.03, metal); wheel(0.15 * L, 0.21, 1.2 * S * sg, 0.21); });
  rod(V(-1.95 * L, 0.7 * S, 0), V(-2.02 * L, 0.22, 0), 0.035, metal); wheel(-2.02 * L, 0.19, 0, 0.19);
  const hub = V(-2.74 * L, 1.03 * S, 0); k.add(new THREE.SphereGeometry(0.15, 20, 14).scale(1.5, 1, 1), trim, air).position.copy(hub);
  [1, -1].forEach((sg) => { const b = k.add(roundBox(0.03, 0.86, 0.13, 0.012), dark, air); b.position.set(hub.x - 0.05, hub.y + 0.47 * sg, 0); b.rotation.y = 0.35 * sg; });
  if (s.cover === "cowl") {
    const a = [0, Math.PI * 2], r = skin(-2.7 * L, -1.58 * L, a[0], a[1], 0.045, 16, 64), q = k.zone("main", { bumpMap: quiltTexture(), bumpScale: 2.2 }); q.bumpMap.repeat.set(26, 9);
    k.add(loft(r), q, cover);
    // closed nose with the prop shaft through it
    const c = V(-2.74 * L, 1.03 * S, 0); k.add(loft([r[0], r[0].map((p) => p.clone().lerp(c, 0.5).setX(-2.76 * L)), r[0].map((p) => p.clone().lerp(c, 0.6).setX(-2.76 * L))]), q, cover);
    const red = k.fixed("#d3202a"); k.add(loft(range(-1.64 * L, -1.58 * L, 2).map((x) => range(0, Math.PI * 2, 64).map((t) => at(x, t, 0.05)))), red, cover);
  }
  if (s.cover === "windscreen") {
    k.add(loft(skin(-1.46 * L, 0.12 * L, 0.02, Math.PI - 0.02, 0.03, 22, 60)), main, cover);
    const strap = k.fixed("#16181b"); [-1.2, -0.25].forEach((x) => k.add(loft(range(x * L, x * L + 0.04, 1).map((q) => range(Math.PI, Math.PI * 2, 40).map((t) => at(q, t, 0.02)))), strap, cover));
  }
  const tail = s.cover === "tail", near = s.cover !== "wing", mid = tail ? V(2.9 * L, 1.45 * S, 0) : near ? V((s.cover === "cowl" ? -1.9 : -1.0) * L, 1.15 * S, 0) : V(-0.1, 1.5 * S, 0), r = near ? 5.6 * S : 13.4 * S;
  k.frame = { target: mid, views: { Front: tail ? [0.6, 0.34, 0.72] : near ? [-0.72, 0.34, 0.62] : [-0.86, 0.42, 0.4], Side: [0, 0.16, 1], Top: [-0.02, 1, 0.08], Back: [0.72, 0.42, 0.6] }, radius: r, ground: 0, wide: near ? 1.15 : 1.45 };
}

/* ---------- truck seats ---------- */
function seats(k, s) {
  const quilt = k.zone("center", { bumpMap: quiltTexture(), bumpScale: 2.4 }); quilt.bumpMap.repeat.set(1.4, 1.4);
  const side = k.zone("sides", { bumpMap: k.cloth, bumpScale: 0.6 }); k.cloth.repeat.set(3, 3);
  const web = k.zone("webbing"), dark = k.fixed("#17191c"), pouchGroup = [], molleGroup = [];
  function seat(parent, x, z, w, { bolster = true, head = true, back = true, high = 0.64 } = {}) {
    const g = k.group(parent); g.position.set(x, 0, z);
    const b = bolster ? 0.085 : 0.02, mid = w - b * 2;
    k.add(roundBox(mid + 0.02, 0.15, 0.5, 0.05), quilt, g).position.set(0, 0.42, 0.02);
    k.add(roundBox(w - 0.03, 0.14, 0.5, 0.04), side, g).position.set(0, 0.36, 0);
    if (bolster) [-1, 1].forEach((q) => k.add(roundBox(b, 0.19, 0.51, 0.04), side, g).position.set(q * (w / 2 - b / 2), 0.43, 0.01));
    k.add(roundBox(w * 0.8, 0.22, 0.42, 0.02), dark, g).position.set(0, 0.19, -0.02);
    if (back) {
      const t = k.group(g); t.position.set(0, 0.46, -0.22); t.rotation.x = -0.24;
      k.add(roundBox(mid + 0.02, high - 0.02, 0.11, 0.045), quilt, t).position.set(0, high / 2, 0.02);
      k.add(roundBox(w - 0.03, high, 0.11, 0.05), side, t).position.set(0, high / 2, -0.03);
      if (bolster) [-1, 1].forEach((q) => k.add(roundBox(b, high - 0.05, 0.17, 0.045), side, t).position.set(q * (w / 2 - b / 2), high / 2 - 0.01, 0.01));
      // straps and buckles over the back, plate-carrier style
      [-1, 1].forEach((q) => { k.add(roundBox(0.035, 0.1, 0.012, 0.004), web, t).position.set(q * mid * 0.34, high - 0.05, 0.078); k.add(roundBox(0.05, 0.04, 0.018, 0.006), dark, t).position.set(q * mid * 0.34, high - 0.11, 0.083); });
      if (head) { [-1, 1].forEach((q) => k.add(new THREE.CylinderGeometry(0.007, 0.007, 0.1, 8), k.fixed("#aab2b8", { metalness: 0.7, roughness: 0.3 }), t).position.set(q * 0.06, high + 0.03, -0.02)); k.add(roundBox(Math.min(0.27, w * 0.7), 0.17, 0.1, 0.045), side, t).position.set(0, high + 0.14, -0.01); }
      if (bolster || back) {
        const m = k.group(t); m.position.set(0, high * 0.48, -0.093); m.visible = false; molleGroup.push(m);
        const pw = Math.min(w - 0.1, 12 * IN); k.add(roundBox(pw, 9 * IN, 0.008, 0.003), side, m);
        for (let i = 0; i < 4; i++) k.add(roundBox(pw - 0.01, IN, 0.007, 0.002), web, m).position.set(0, (3 - i * 2) * IN, -0.007);
        if (pw > 0.24) { const p = k.group(m); p.visible = false; pouchGroup.push(p);
          k.add(roundBox(6 * IN, 7 * IN, 2.5 * IN, 0.014), side, p).position.set(-pw / 2 + 3.2 * IN, -0.01, -0.045); k.add(roundBox(6.1 * IN, 3 * IN, 2.7 * IN, 0.014), side, p).position.set(-pw / 2 + 3.2 * IN, 0.045, -0.048); k.add(roundBox(IN, 3.6 * IN, 0.006, 0.002), web, p).position.set(-pw / 2 + 3.2 * IN, 0.03, -0.086);
          k.add(new THREE.CylinderGeometry(1.5 * IN, 1.5 * IN, 7 * IN, 18), side, p).position.set(pw / 2 - 2 * IN, -0.01, -0.045); }
      }
    }
    return g;
  }
  const front = k.group(), rear = k.group();
  if (s.layout === "bench") { seat(front, -0.49, 0, 0.56); seat(front, 0.49, 0, 0.56); seat(front, 0, 0.01, 0.4, { bolster: false, head: false, high: 0.56 }); seat(rear, 0, 0, 1.45, { bolster: true, head: false, high: 0.56 }); }
  else { seat(front, -0.4, 0, 0.56); seat(front, 0.4, 0, 0.56); seat(rear, 0.47, 0, 0.5, { bolster: true, high: 0.6 }); seat(rear, -0.27, 0, 0.94, { bolster: true, head: false, high: 0.6 }); }
  rear.position.z = -1.05;
  const show = { front: true, rear: false };
  const place = () => { front.visible = show.front; rear.visible = show.rear; k.reframe && k.reframe(show.front && show.rear ? 1.25 : 1, V(0, 0.55, show.front && show.rear ? -0.45 : show.rear ? -1.05 : 0)); };
  k.flag("front", (on) => { show.front = on; place(); }); k.flag("rear", (on) => { show.rear = on; place(); });
  k.flag("molle", (on) => molleGroup.forEach((m) => (m.visible = on))); k.flag("pouches", (on) => { pouchGroup.forEach((m) => (m.visible = on)); });
  k.after = place;
  k.frame = { target: V(0, 0.55, 0), views: { Front: [0.45, 0.35, 1], Side: [1, 0.22, 0.12], Back: [-0.5, 0.4, -1], Top: [0.05, 1, 0.5] }, radius: 3.05, ground: 0 };
}

/* ---------- plate carrier ---------- */
function carrier(k, s) {
  const shell = k.zone("shell", { bumpMap: k.cloth, bumpScale: 0.7 }), web = k.zone("webbing"), dark = k.fixed("#101215", { roughness: 1 });
  k.cloth.repeat.set(9, 9);
  const W = 0.34, H = 0.44, bend = 1.5, gap = 0.115;
  const wrap = (g, off = 0) => { const p = g.attributes.position; for (let i = 0; i < p.count; i++) { const x = p.getX(i); p.setZ(i, p.getZ(i) + off - bend * x * x); } g.computeVertexNormals(); return g; };
  const grid = (w, h, d, r) => { const g = roundBox(w, h, d, r, 6); return g; };
  // outline with arm and neck curves, built as rows so it can bend around the body
  const half = (y) => { const f = y / H; return f < 0.5 ? W / 2 : f < 0.72 ? W / 2 - (1 - Math.cos(((f - 0.5) / 0.22) * Math.PI)) * 0.022 : W / 2 - 0.044; };
  function panel(neck, sg, g) {
    const t = 0.02, rows = range(0, H, 26), top = (x) => { const u = Math.abs(x) / 0.072; return u < 1 ? neck * Math.sqrt(1 - u * u) : 0; };
    const sheet = (z) => { const pos = [], uv = [], idx = [], n = 32; rows.forEach((y) => range(-1, 1, n).forEach((u) => { const x = u * half(y), yy = y * (1 - (top(x) / H)); pos.push(x, yy, z - bend * x * x); uv.push(u / 2 + 0.5, y / H); })); for (let i = 0; i < rows.length - 1; i++) for (let j = 0; j < n; j++) { const a = i * (n + 1) + j, b = a + n + 1; idx.push(a, a + 1, b, b, a + 1, b + 1); } const q = new THREE.BufferGeometry(); q.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); q.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); q.setIndex(idx); q.computeVertexNormals(); return q; };
    k.add(sheet(gap + t), shell, g); k.add(sheet(gap), dark, g);
    const edge = []; rows.forEach((y) => edge.push([half(y), y])); range(1, -1, 32).slice(1).forEach((u) => { const x = u * half(H); edge.push([x, H - top(x)]); }); rows.slice().reverse().forEach((y) => edge.push([-half(y), y])); edge.push([half(0), 0]);
    edge.forEach((e) => { e[1] = Math.abs(e[0]) < 0.072 && e[1] > H * 0.9 ? e[1] : e[1]; });
    const tape = [0, 0.33, 0.66, 1].map((f) => edge.map(([x, y]) => V(x * (1 + 0.012 * Math.sin(f * Math.PI)), y, gap + t * f * 1.05 - bend * x * x))); k.add(loft(tape), web, g);
    g.rotation.y = sg > 0 ? 0 : Math.PI;
  }
  function plateShape(w, h) {
    const q = new THREE.Shape(), c = s.cut === "rect" ? [0.012, 0.012] : s.cut === "shooter" ? [w * 0.3, h * 0.24] : [w * 0.2, h * 0.16], x = w / 2;
    q.moveTo(-x, 0); q.lineTo(x, 0); q.lineTo(x, h - c[1]); q.lineTo(x - c[0], h); q.lineTo(-x + c[0], h); q.lineTo(-x, h - c[1]); q.closePath(); return q;
  }
  function pocket(g, front) {
    const w = (s.w || 10) * IN + 0.006, h = (s.h || 12) * IN + 0.006, z = gap + 0.018, d = 0.032, y0 = 0.035;
    const shape = plateShape(w, h), pts = shape.getPoints(), dense = []; pts.forEach((p, i) => { const q = pts[(i + 1) % pts.length]; range(0, 1, 10).slice(0, -1).forEach((f) => dense.push(p.clone().lerp(q, f))); });
    const ring = (z0, inset) => dense.concat([dense[0]]).map((p) => { const x = p.x * (1 - inset), y = h / 2 + (p.y - h / 2) * (1 - inset); return V(x, y + y0, z + z0 - bend * x * x); });
    k.add(loft([ring(0, 0), ring(d * 0.85, 0), ring(d, 0.025), ring(d, 0.35), ring(d, 0.7), ring(d, 0.999)]), shell, g);
    const molle = (y, ww) => k.add(wrap(grid(ww, IN, 0.004, 0.0015), z + d + 0.002).translate(0, y, 0), web, g);
    const cutTop = (y) => { const t = (y - y0 - (h - (s.cut === "rect" ? 0.012 : s.cut === "shooter" ? h * 0.24 : h * 0.16))) / (s.cut === "shooter" ? h * 0.24 : h * 0.16); return t > 0 && s.cut !== "rect" ? w - 2 * t * (s.cut === "shooter" ? w * 0.3 : w * 0.2) : w; };
    for (let y = y0 + 0.03; y < y0 + h - 0.1; y += 2 * IN) molle(y, w - 0.014);
    const y = y0 + h - 0.05; k.add(wrap(grid(Math.min(cutTop(y + 0.03), w) - 0.03, 0.062, 0.003, 0.001), z + d + 0.0025).translate(0, y, 0), dark, g); // ID loop panel
    if (!front) { const c = new THREE.CatmullRomCurve3([V(-0.055, H - 0.03, gap + 0.02), V(-0.045, H + 0.02, gap + 0.05), V(0.045, H + 0.02, gap + 0.05), V(0.055, H - 0.03, gap + 0.02)]); k.add(new THREE.TubeGeometry(c, 30, 0.009, 10), web, g); }
  }
  const f = k.group(), b = k.group(); panel(0.05, 1, f); pocket(f, true); panel(0.022, -1, b); pocket(b, false);
  // shoulder straps
  [-1, 1].forEach((q) => { const x = q * 0.103, zf = gap + 0.014 - bend * x * x, c = new THREE.CatmullRomCurve3([V(x, H - 0.05, zf + 0.012), V(x, H + 0.0, zf + 0.006), V(x, H + 0.062, 0.05), V(x, H + 0.07, -0.02), V(x, H + 0.02, -zf), V(x, H - 0.05, -zf - 0.012)]), P = c.getPoints(40), sw = 0.033;
    [[shell, sw, 0], [web, 0.013, 0.007]].forEach(([m, hw, lift]) => k.add(loft(P.map((p, i) => { const n = P[Math.min(i + 1, 40)].clone().sub(P[Math.max(i - 1, 0)]).normalize(), up = V(0, -n.z, n.y).multiplyScalar(n.z < 0 || Math.abs(n.z) < 0.2 ? 1 : -1); return [-1, 1].map((e) => V(p.x + e * hw, p.y, p.z).addScaledVector(up, lift)); })), m)); });
  // side bands
  [-1, 1].forEach((q) => { const edge = W / 2 - 0.012, z0 = gap + 0.022 - bend * edge * edge, c = new THREE.CatmullRomCurve3([V(q * (edge - 0.05), 0, gap + 0.024 - bend * (edge - 0.05) ** 2), V(q * edge, 0, z0), V(q * (edge + 0.024), 0, 0), V(q * edge, 0, -z0), V(q * (edge - 0.05), 0, -(gap + 0.024 - bend * (edge - 0.05) ** 2))]), P = c.getPoints(36);
    k.add(loft(P.map((p) => [V(p.x, 0.03, p.z), V(p.x, 0.18, p.z)])), shell); [0.055, 0.105, 0.155].forEach((y) => k.add(loft(P.map((p) => { const o = V(p.x, 0, p.z).multiplyScalar(1.018); return [V(o.x, y - 0.0127, o.z), V(o.x, y + 0.0127, o.z)]; })), web)); });
  k.frame = { target: V(0, 0.25, 0), views: { Front: [0.35, 0.16, 1], Side: [1, 0.12, 0.25], Back: [-0.35, 0.2, -1], Detail: [0.25, 0.1, 0.6] }, radius: 1.12 };
}

/* ---------- shirts and suits ---------- */
async function garment(k, s, name) {
  const file = s.models[name] || s.models[Object.keys(s.models)[0]];
  const gltf = await new GLTFLoader().loadAsync("models/guide/" + file + ".glb");
  gltf.scene.traverse((o) => { if (o.isMesh) { const m = o.material.name; o.material.dispose(); o.material = k.zone(m); } });
  k.root.add(gltf.scene);
  const box = new THREE.Box3().setFromObject(gltf.scene), c = box.getCenter(V(0, 0, 0)), z = box.getSize(V(0, 0, 0));
  k.frame = { target: c, views: { Front: [0.12, 0.08, 1], Side: [1, 0.08, 0.15], Back: [-0.12, 0.08, -1] }, radius: Math.max(z.y, z.x * 0.9) * 2.05 };
}

/* ---------- viewer ---------- */
export async function mount(host, scene, opts = {}) {
  const k = new Kit();
  if (scene.kind === "plane") plane(k, scene); else if (scene.kind === "seat") seats(k, scene); else if (scene.kind === "carrier") carrier(k, scene); else if (scene.kind === "garment") await garment(k, scene, opts.model); else throw new Error("No 3D preview for this product");
  const R = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: !!opts.still });
  R.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2)); R.toneMapping = THREE.ACESFilmicToneMapping; R.toneMappingExposure = 1.15;
  R.shadowMap.enabled = true; R.shadowMap.type = THREE.PCFSoftShadowMap;
  const S = new THREE.Scene(), F = k.frame, cam = new THREE.PerspectiveCamera(32, 1, F.radius / 60, F.radius * 12), ctl = new OrbitControls(cam, R.domElement);
  S.add(k.root, new THREE.HemisphereLight("#eaf5ff", "#56616c", 2.3));
  const key = new THREE.DirectionalLight("#fff4e6", 2.5), rim = new THREE.DirectionalLight("#8fd0ff", 1.5), r = F.radius;
  key.position.set(-0.5 * r, 1.1 * r, 0.8 * r); rim.position.set(0.7 * r, 0.6 * r, -0.9 * r); key.castShadow = true; key.shadow.mapSize.set(1024, 1024); key.shadow.bias = -0.0005; key.shadow.normalBias = r * 0.003;
  Object.assign(key.shadow.camera, { left: -r * 0.7, right: r * 0.7, top: r * 0.7, bottom: -r * 0.7, near: 0.01, far: r * 4 }); S.add(key, key.target, rim);
  k.root.traverse((o) => { if (o.isMesh) o.castShadow = o.receiveShadow = true; });
  if (F.ground !== undefined) { const g = new THREE.Mesh(new THREE.CircleGeometry(r * 3, 48), new THREE.ShadowMaterial({ opacity: 0.45 })); g.rotation.x = -Math.PI / 2; g.position.y = F.ground; g.receiveShadow = true; S.add(g); }
  let target = F.target.clone(), zoom = 1, cur = Object.keys(F.views)[0], dead = false, queued = false;
  const draw = () => { if (queued || dead) return; queued = true; requestAnimationFrame(() => { queued = false; if (!dead) R.render(S, cam); }); };
  ctl.enablePan = false; ctl.addEventListener("change", draw);
  function view(n) { if (F.views[n]) cur = n; const d = V(...F.views[cur]).normalize(), wide = F.wide || 1.15, fit = cam.aspect < wide ? wide / cam.aspect : 1; ctl.target.copy(target); key.target.position.copy(target); cam.position.copy(target).addScaledVector(d, r * zoom * fit * (cur === "Detail" ? 0.6 : 1)); ctl.minDistance = r * 0.3; ctl.maxDistance = r * 2.6 * fit; ctl.update(); draw(); }
  k.reframe = (z, t) => { if (z !== zoom || !t.equals(target)) { zoom = z; target = t; view(cur); } };
  function size() { const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return; R.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); draw(); }
  R.domElement.setAttribute("role", "img"); R.domElement.setAttribute("aria-label", opts.label || "3D preview. Drag to turn it."); R.domElement.tabIndex = 0;
  R.domElement.addEventListener("keydown", (e) => { const m = { ArrowLeft: -0.2, ArrowRight: 0.2 }[e.key]; if (!m) return; e.preventDefault(); const q = new THREE.Spherical().setFromVector3(cam.position.clone().sub(ctl.target)); q.theta += m; cam.position.setFromSpherical(q).add(ctl.target); ctl.update(); draw(); });
  host.replaceChildren(R.domElement);
  const watch = new ResizeObserver(size); watch.observe(host); size(); if (k.after) k.after(); view(cur);
  // one finger scrolls the page; the preview only turns sideways on touch
  R.domElement.style.touchAction = "pan-y";
  return {
    views: Object.keys(F.views), view,
    color(zone, hex) { const m = k.zones[zone]; if (m) { m.color.set(hex); draw(); } },
    flags(o) { Object.keys(o).forEach((n) => (k.flags[n] || []).forEach((fn) => fn(!!o[n]))); k.root.traverse((x) => { if (x.isMesh) x.castShadow = x.receiveShadow = true; }); draw(); },
    still(w, h) { R.setPixelRatio(1); R.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); R.render(S, cam); return R.domElement.toDataURL("image/png"); },
    dispose() { dead = true; watch.disconnect(); ctl.dispose(); S.traverse((o) => { if (o.geometry) o.geometry.dispose(); [o.material].flat().forEach((m) => m && m.dispose && m.dispose()); }); R.dispose(); R.forceContextLoss(); },
  };
}
