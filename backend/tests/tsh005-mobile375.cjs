const { chromium } = require("playwright");
const base = process.env.FORGE_SMOKE_BASE || "http://127.0.0.1:8004";
const login = process.env.FORGE_SMOKE_LOGIN;
const pass = process.env.FORGE_SMOKE_PASSWORD;
const out = process.env.TSH005_SCREENSHOT || "/tmp/CURSOR_TO_CLAUDE_TSH-005_MOBILE-375_2026-12-08.png";

(async () => {
  if (!login || !pass) throw new Error("missing credentials");
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 375, height: 812 } });
  await page.goto(base + "/forge/login");
  await page.fill('input[name="username"], input[type="email"]', login);
  await page.fill('input[name="password"]', pass);
  await page.click('button[type="submit"]');
  await page.waitForURL(/\/forge/, { timeout: 20000 });
  await page.goto(base + "/forge/preview/HF-APP-TSH-005", { waitUntil: "networkidle" });
  await page.waitForSelector(".hf-sizing-table-wrap", { timeout: 30000 });
  await page.screenshot({ path: out, fullPage: true });
  await browser.close();
  console.log("wrote", out);
})();