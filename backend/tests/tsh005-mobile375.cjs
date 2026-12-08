const { chromium, devices } = require("playwright");
const { request } = require("playwright");

const base = process.env.FORGE_SMOKE_BASE || "http://127.0.0.1:8004";
const login = process.env.FORGE_SMOKE_LOGIN;
const pass = process.env.FORGE_SMOKE_PASSWORD;
const out = process.env.TSH005_SCREENSHOT || "/tmp/CURSOR_TO_CLAUDE_TSH-005_MOBILE-375_2026-12-08.png";

(async () => {
  if (!login || !pass) throw new Error("missing credentials");
  const browser = await chromium.launch();
  const api = await request.newContext({ baseURL: base });
  const resp = await api.post("/api/auth/token", { form: { username: login, password: pass } });
  if (!resp.ok()) throw new Error("login failed " + resp.status());
  const { access_token: token } = await resp.json();
  const storage = await api.storageState();
  await api.dispose();
  const iphone = devices["iPhone 12"];
  const context = await browser.newContext({ ...iphone, storageState: storage });
  const page = await context.newPage();
  await page.addInitScript((t) => {
    window.localStorage.setItem("hoodoo_access_token", t);
    window.sessionStorage.setItem("hoodoo_access_token_session", t);
  }, token);
  await page.goto(base + "/forge/preview/HF-APP-TSH-005", { waitUntil: "domcontentloaded" });
  await page.waitForSelector(".hf-sizing-table-wrap", { timeout: 45000 });
  await page.screenshot({ path: out, fullPage: true });
  await browser.close();
  console.log("wrote", out);
})();