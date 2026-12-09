/**
 * Authenticated Forge browser smoke (production or local).
 * Supports legacy shell (#hf-main) and North UI (#main).
 */
const assert = require("node:assert/strict");
const { chromium, devices } = require("playwright");

const { request } = require("playwright");
const BASE = process.env.FORGE_SMOKE_BASE || "http://127.0.0.1:8004";
const LOGIN_ID = process.env.FORGE_SMOKE_LOGIN || "";
const PASS = process.env.FORGE_SMOKE_PASSWORD || "";
const LOAD_MS = Number(process.env.FORGE_SMOKE_LOAD_MS || 25000);

if (!LOGIN_ID || !PASS) {
  console.error("FORGE_SMOKE_LOGIN and FORGE_SMOKE_PASSWORD required");
  process.exit(1);
}

async function staffContext(browser) {
  const api = await request.newContext({ baseURL: BASE });
  const resp = await api.post("/api/auth/token", {
    form: { username: LOGIN_ID, password: PASS },
  });
  if (!resp.ok()) {
    throw new Error("login failed " + resp.status());
  }
  const { access_token: token } = await resp.json();
  const storage = await api.storageState();
  await api.dispose();
  const context = await browser.newContext({ storageState: storage });
  const page = await context.newPage();
  await page.addInitScript((t) => {
    window.localStorage.setItem("hoodoo_access_token", t);
    window.sessionStorage.setItem("hoodoo_access_token_session", t);
  }, token);
  return { context, page };
}

function mainLocator(page) {
  return page.locator("#main, #hf-main").first();
}

async function assertPageReady(page, label) {
  await page.waitForFunction(
    () => {
      const main = document.getElementById("main") || document.getElementById("hf-main");
      if (!main) return false;
      const text = (main.innerText || "").trim();
      return text.length > 0 && !/^Loading recorded sections\.?$/i.test(text);
    },
    { timeout: LOAD_MS }
  );
  const text = await mainLocator(page).innerText();
  assert(text.trim().length > 20, label + " main content too short");
}

async function runDesktop(browser) {
  const { context, page } = await staffContext(browser);
  await page.setViewportSize({ width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));

  await page.goto(BASE + "/forge", { waitUntil: "domcontentloaded", timeout: LOAD_MS });
  await page.getByRole("heading", { name: /Manufacturing Dashboard/i }).waitFor({ timeout: LOAD_MS });

  await page.goto(BASE + "/forge/command", { waitUntil: "domcontentloaded", timeout: LOAD_MS });
  await assertPageReady(page, "Command Center");
  await page.getByRole("heading", { name: /Forge Command Center|Command Center/i }).waitFor({ timeout: LOAD_MS });

  await page.goto(BASE + "/forge/products", { waitUntil: "domcontentloaded", timeout: LOAD_MS });
  await mainLocator(page).waitFor({ timeout: LOAD_MS });
  await page.getByRole("heading", { level: 1 }).first().waitFor({ timeout: LOAD_MS });

  const syntax = errors.filter((m) => /SyntaxError|Unexpected token/i.test(m));
  assert.strictEqual(syntax.length, 0, "JS errors: " + syntax.join("; "));
  await context.close();
}

async function runMobile(browser) {
  const iphone = devices["iPhone 12"];
  const { context, page } = await staffContext(browser);
  await page.setViewportSize(iphone.viewport);
  await page.goto(BASE + "/forge/command", { waitUntil: "domcontentloaded", timeout: LOAD_MS });
  await assertPageReady(page, "Command Center (mobile)");
  await page.getByRole("heading", { name: /Forge Command Center|Command Center/i }).waitFor({ timeout: LOAD_MS });
  await context.close();
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    await runDesktop(browser);
    await runMobile(browser);
    console.log("FORGE_BROWSER_SMOKE OK");
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error("FORGE_BROWSER_SMOKE FAIL:", err.message || err);
  process.exit(1);
});