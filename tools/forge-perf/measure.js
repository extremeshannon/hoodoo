const { chromium, devices } = require(process.env.PLAYWRIGHT_CORE || 'playwright-core');
const fs = require('fs');
const BASE = process.env.BASE || 'http://127.0.0.1:8770';
const OUT = process.argv[2];
const PID = process.env.PRODUCT_ID || '';
const USER = process.env.PERF_USER || 'perf@example.com', PASS = process.env.PERF_PASS || 'perf-pass-12345';
const PAGES = [
  ['Command Center', '/forge/command'], ['Computers', '/forge/command/computers'], ['Computer detail', '/forge/command/computers/HOODOO-FORGE'],
  ['AI Agents', '/forge/command/agents'], ['Tasks', '/forge/command/tasks'], ['Activity', '/forge/command/activity'],
  ['Forge home', '/forge'], ['Forge monitor (mobile dashboard)', '/forge/monitor'], ['Credential page', '/forge/agents'],
  ['Products (forge)', '/forge/products'], ['Product detail (forge)', '/forge/products/' + PID], ['Material Library', '/forge/materials'], ['Design Library', '/forge/vault'],
  ['Production (forge)', '/forge/production'], ['Orders (forge)', '/forge/orders'], ['Equipment (forge)', '/forge/equipment'],
  ['Manufacturing dashboard', '/manufacturing#dashboard'], ['Mfg Products', '/manufacturing#products'], ['Mfg Product detail', '/manufacturing#products/' + PID],
  ['Mfg Materials', '/manufacturing#materials'], ['Mfg Files', '/manufacturing#files'], ['Mfg Designs', '/manufacturing#designs'], ['Mfg Inventory', '/manufacturing#inventory'],
  ['Mfg Production', '/manufacturing#production'], ['Mfg Accounts (staff admin)', '/manufacturing#accounts'], ['Mfg Setup', '/manufacturing#setup'],
];
const VPS = [['desktop', { viewport: { width: 1440, height: 900 } }, 1], ['mobile', { ...devices['iPhone 13'] }, 4]];
const median = (a) => { const s = a.filter((x) => x != null).sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : null; };
async function one(page, url) {
  const reqs = [];
  const onReq = (r) => { r._t0 = Date.now(); };
  const onDone = async (r) => { reqs.push({ url: r.url(), t1: Date.now() - r._t0, type: r.resourceType() }); };
  page.on('request', onReq); page.on('requestfinished', onDone);
  const errs = []; const onErr = (m) => { if (m.type() === 'error') errs.push(m.text().slice(0, 120)); };
  page.on('console', onErr);
  const t0 = Date.now();
  let status = 0;
  try { const resp = await page.goto(BASE + url, { waitUntil: 'load', timeout: 60000 }); status = resp ? resp.status() : 0; } catch (e) { status = -1; }
  const loadMs = Date.now() - t0;
  try { await page.waitForLoadState('networkidle', { timeout: 30000 }); } catch (e) {}
  const settledMs = Date.now() - t0;
  const nav = await page.evaluate(() => {
    const n = performance.getEntriesByType('navigation')[0] || {};
    const res = performance.getEntriesByType('resource');
    const sum = (f) => res.filter(f).reduce((a, r) => a + (r.encodedBodySize || 0), 0);
    return { ttfb: Math.round(n.responseStart || 0), dcl: Math.round(n.domContentLoadedEventEnd || 0), docBytes: n.encodedBodySize || 0,
      resources: res.length, totalBytes: sum(() => true) + (n.encodedBodySize || 0), jsBytes: sum((r) => /\.js(\?|$)/.test(r.name)), cssBytes: sum((r) => /\.css(\?|$)/.test(r.name)),
      imgBytes: sum((r) => r.initiatorType === 'img' || /\.(png|jpe?g|webp|gif|svg)(\?|$)/.test(r.name)), jsCount: res.filter((r) => /\.js(\?|$)/.test(r.name)).length };
  });
  page.off('request', onReq); page.off('requestfinished', onDone); page.off('console', onErr);
  const api = reqs.filter((r) => /\/api\//.test(r.url));
  api.sort((a, b) => b.t1 - a.t1);
  return { status, loadMs, settledMs, ...nav, apiCalls: api.length, apiSlowestMs: api[0] ? api[0].t1 : 0, apiSlowest: api[0] ? api[0].url.replace(BASE, '').slice(0, 90) : '', apiSumMs: api.reduce((a, r) => a + r.t1, 0), dupApi: api.length - new Set(api.map((r) => r.url)).size, errors: errs.length, firstError: errs[0] || '' };
}
(async () => {
  const browser = await chromium.launch();
  const out = [];
  for (const [vp, opts, cpu] of VPS) {
    for (const [name, url] of PAGES) {
      if (/undefined|\/$/.test(url) && !PID && /PRODUCT|detail/i.test(name)) continue;
      const ctx = await browser.newContext({ ...opts, timezoneId: 'America/Anchorage' });
      const login = await ctx.request.post(BASE + '/api/auth/token', { form: { username: USER, password: PASS } });
      const token = (await login.json()).access_token;
      await ctx.addInitScript((t) => { try { localStorage.setItem('hoodoo_access_token', t); } catch (e) {} }, token);
      const page = await ctx.newPage();
      if (cpu > 1) { const cdp = await ctx.newCDPSession(page); await cdp.send('Emulation.setCPUThrottlingRate', { rate: cpu }); }
      const cold = await one(page, url);
      const warm = await one(page, url);
      const warm2 = await one(page, url);
      out.push({ viewport: vp, page: name, url, cold, warm, warm2 });
      process.stderr.write(`${vp} ${name} cold=${cold.settledMs} warm=${warm.settledMs} ttfb=${cold.ttfb} api=${cold.apiCalls} bytes=${cold.totalBytes}\n`);
      await ctx.close();
    }
  }
  await browser.close();
  fs.writeFileSync(OUT, JSON.stringify(out, null, 1));
})();
