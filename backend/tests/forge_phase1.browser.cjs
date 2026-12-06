const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const root = path.resolve(__dirname, "../..");
const baseline = process.env.FORGE_BROWSER_BASELINE;
const screenshots = process.env.FORGE_BROWSER_SCREENSHOTS;
const fixtures = [
  ["/api/mfg/reports/inventory", {state: "not_configured", unknown_items: 0, customer_owned_items: 0}, "Reports", "Inventory value:"],
  ["/api/mfg/inventory/reorder", {recommendations: []}, "Purchasing", "No reorder recommendations."],
  ["/api/mfg/sales/dashboard", {invoiced: 0, collected: 0, outstanding: 0}, "Sales", "Outstanding"],
  ["/api/mfg/settings/storage", {connection: "disconnected"}, "Settings", "Connection: disconnected"],
  ["/api/mfg/production/centers", {centers: []}, "Production", "Work centers: not configured."],
  ["/api/mfg/files", [], "Files", "No files yet."],
  ["/api/mfg/patterns", {patterns: []}, "Patterns", "No patterns yet."],
  ["/api/mfg/library/materials", {materials: []}, "Materials", "No materials yet."],
  ["/api/mfg/library/threads", {threads: []}, "Thread", "No thread colors yet."]
];

function read(file) {
  return baseline ? execFileSync("git", ["show", baseline + ":" + file], {cwd: root}) : fs.readFileSync(path.join(root, file));
}

function deferred() {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return {promise, resolve};
}

async function run(browser) {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.addInitScript(() => sessionStorage.setItem("hoodoo_access_token_session", "browser-fixture"));
  let pending = new Map();
  let customerResult = {status: 200, json: {customers: []}};
  let permitted = true;
  let admin = true;
  await page.route("http://forge.fixture/**", async route => {
    const url = new URL(route.request().url());
    const name = url.pathname;
    if (pending.has(name)) {
      const request = pending.get(name);
      pending.delete(name);
      request.started.resolve();
      const json = await request.response.promise;
      try {
        await route.fulfill({json});
      } catch (error) {
        if (!request.mayAbort) throw error;
      } finally {
        request.finished.resolve();
      }
      return;
    }
    if (name === "/api/mfg/sales/customers") return route.fulfill(customerResult);
    if (name === "/api/mfg/me") return route.fulfill({json: {
      sections: Object.fromEntries(["dashboard", "reports", "purchasing", "sales", "settings", "production", "files", "patterns", "materials", "thread"].map(section => [section, section !== "purchasing" || permitted])),
      shop_role: admin ? "admin" : "staff", can_admin: admin, can_backup: false
    }});
    if (name.startsWith("/api/")) {
      if (name === "/api/mfg/files/test-file") return route.fulfill({json: {title: "Fixture file"}});
      const fixture = fixtures.find(row => row[0] === name);
      const lists = ["/api/mfg/file-categories", "/api/mfg/products"];
      return route.fulfill({json: fixture ? fixture[1] : lists.includes(name) ? [] : {}});
    }
    let file = name.slice(1);
    if (name === "/manufacturing") file = "backend/app/templates/mfg/index.html";
    else if (name.startsWith("/manufacturing/")) file = "backend/app/templates/mfg/" + path.basename(name);
    else if (name.startsWith("/forge/")) file = "backend/app/templates/forge/" + path.basename(name) + (name === "/forge/orders" ? ".html" : "");
    if (!fs.existsSync(path.join(root, file))) return route.fulfill({status: 404, body: ""});
    const types = {".js": "text/javascript", ".html": "text/html", ".css": "text/css"};
    return route.fulfill({body: read(file), contentType: types[path.extname(file)]});
  });

  await page.goto("http://forge.fixture/manufacturing#reports");
  for (const [, , label, expected] of fixtures) {
    await page.goto("http://forge.fixture/manufacturing#" + label.toLowerCase());
    await page.locator("#mfg-view").getByText(expected, {exact: false}).waitFor();
  }
  const staleErrors = [];
  for (const [endpoint, data, label, expected] of [...fixtures, ...fixtures]) {
    const request = {started: deferred(), response: deferred(), finished: deferred()};
    pending.set(endpoint, request);
    await page.getByRole("button", {name: label, exact: true}).click();
    await request.started.promise;
    // Settle the request after its tab has been removed.
    await page.getByRole("button", {name: "Dashboard", exact: true}).click();
    await page.locator("#mfg-cards").waitFor();
    request.response.resolve(data);
    await request.finished.promise;
    await page.waitForLoadState("networkidle");
    const status = await page.locator("#mfg-status").innerText();
    const view = await page.locator("#mfg-view").innerText();
    for (const text of [status, view]) {
      const error = text.match(/Cannot set properties of null \(setting '[^']+'\)/);
      if (error) staleErrors.push(label + ": " + error[0]);
    }
    await page.getByRole("button", {name: label, exact: true}).click();
    await page.locator("#mfg-view").getByText(expected, {exact: false}).waitFor();
  }
  if (baseline) {
    assert.ok(staleErrors.some(error => error.includes("textContent")));
    assert.ok(staleErrors.some(error => error.includes("innerHTML")));
    console.log("Baseline reproduction:", [...new Set(staleErrors)].join(" | "));
    await page.goto("http://forge.fixture/forge/orders");
    const customerRequest = {started: deferred(), response: deferred(), finished: deferred()};
    pending.set("/api/mfg/sales/customers", customerRequest);
    await page.reload();
    await customerRequest.started.promise;
    assert.equal(await page.locator("#quote-draft select option").innerText(), "Loading customers");
    customerRequest.response.resolve({customers: []});
    await customerRequest.finished.promise;
    return;
  }
  assert.deepEqual(staleErrors, []);
  assert.deepEqual(errors, []);

  const firstReport = {started: deferred(), response: deferred(), finished: deferred()};
  pending.set("/api/mfg/reports/inventory", firstReport);
  await page.getByRole("button", {name: "Reports", exact: true}).click();
  await firstReport.started.promise;
  await page.getByRole("button", {name: "Dashboard", exact: true}).click();
  await page.locator("#mfg-cards").waitFor();
  await page.getByRole("button", {name: "Reports", exact: true}).click();
  await page.getByText("Inventory value: not configured.", {exact: false}).waitFor();
  firstReport.response.resolve({state: "value", known_value: 999, unknown_items: 0, customer_owned_items: 0});
  await firstReport.finished.promise;
  await page.waitForLoadState("networkidle");
  assert.match(await page.locator("#rpt").innerText(), /Inventory value: not configured/);
  assert.deepEqual(errors, []);

  await page.clock.install();
  const stalled = {started: deferred(), response: deferred(), finished: deferred(), mayAbort: true};
  pending.set("/api/mfg/sales/customers", stalled);
  await page.goto("http://forge.fixture/forge/orders");
  await stalled.started.promise;
  assert.equal(await page.locator("#quote-draft select option").innerText(), "Loading customers");
  await page.clock.fastForward(12001);
  await page.getByText("Could not load customers.", {exact: false}).waitFor();
  assert.equal(await page.getByRole("button", {name: "Create draft quote"}).isDisabled(), true);
  stalled.response.resolve({customers: [{id: "too-late", name: "Late customer"}]});
  await stalled.finished.promise;
  assert.equal(await page.locator("#quote-draft select").isDisabled(), true);

  const cases = [
    [{status: 200, json: {customers: []}}, "No eligible customers", true],
    [{status: 404, json: {detail: "Not found"}}, "This account does not have access to sales customers.", true],
    [{status: 500, json: {}}, "Could not load customers.", true],
    [{status: 200, json: {customers: [{id: "fixture", name: "Fixture customer"}]}}, "Fixture customer", false]
  ];
  for (const [result, expected, disabled] of cases) {
    customerResult = result;
    await page.goto("http://forge.fixture/forge/orders");
    await page.getByText(expected, {exact: false}).waitFor({state: "attached"});
    assert.equal(await page.locator("#quote-draft select").isDisabled(), disabled);
    assert.equal(await page.getByRole("button", {name: "Create draft quote"}).isDisabled(), true);
  }
  await page.locator("#quote-draft select").selectOption("fixture");
  assert.equal(await page.getByRole("button", {name: "Create draft quote"}).isEnabled(), true);
  assert.equal(await page.getByRole("link", {name: "Accounts", exact: true}).getAttribute("href"), "/manufacturing#accounts");
  await page.goto("http://forge.fixture/forge/orders?tab=customer");
  await page.getByRole("heading", {name: "Customer approval portal"}).waitFor();
  assert.equal(await page.locator("#quote-draft").count(), 0);
  await page.getByRole("link", {name: "Purchasing", exact: true}).click();
  await page.getByText("No reorder recommendations.").waitFor();
  permitted = false;
  admin = false;
  await page.goto("http://forge.fixture/forge/orders");
  await page.waitForLoadState("networkidle");
  assert.equal(await page.getByRole("link", {name: "Purchasing", exact: true}).count(), 0);
  assert.equal(await page.getByRole("link", {name: "Accounts", exact: true}).count(), 0);
  await page.goto("http://forge.fixture/manufacturing#purchasing");
  await page.getByText("You do not have access to this section.").waitFor();
  if (screenshots) {
    permitted = admin = true;
    fs.mkdirSync(screenshots, {recursive: true});
    for (const [width, height] of [[1920, 1080], [1440, 900], [1024, 768], [390, 844]]) {
      await page.setViewportSize({width, height});
      await page.goto("http://forge.fixture/forge/orders");
      await page.getByRole("link", {name: "Purchasing", exact: true}).waitFor({state: "attached"});
      await page.locator("#quote-draft select").selectOption("fixture");
      assert.deepEqual(await page.evaluate(() => [innerWidth, innerHeight]), [width, height]);
      await page.screenshot({path: path.join(screenshots, "orders-fixture-" + width + "x" + height + ".png")});
    }
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    await run(browser);
    if (!baseline) console.log("Manufacturing navigation and quote customer state checks passed.");
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
