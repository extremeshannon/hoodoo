(function () {
  var esc = HoodooShell.esc;
  HoodooShell.activate("dashboard");

  function count(value) {
    return value == null ? null : Number(value);
  }

  function metric(title, value, note, tone, href) {
    var shown = value == null ? "Not available" : esc(value);
    var klass = value == null ? "na" : tone || "";
    var link = href ? '<p><a href="' + esc(href) + '">Open</a></p>' : "";
    return '<section class="hf-card"><h2>' + esc(title) + '</h2><p class="hf-metric ' + klass + '">' + shown + '</p><p class="hf-note">' + esc(note) + "</p>" + link + "</section>";
  }

  function render(data) {
    var s = data.sections;
    var orders = count(s.orders.shop_orders) + count(s.orders.sales_orders);
    var work = (s.production.work_orders || []).reduce(function (sum, row) { return sum + count(row.count); }, 0);
    var queue = (s.production.work_orders || []).map(function (row) {
      return "<tr><td>" + esc(row.status) + "</td><td>" + esc(row.count) + "</td></tr>";
    }).join("");
    var connectors = (data.connectors.names || []).map(function (name) {
      return "<li><span>" + esc(name) + "</span><span class=\"chip na\">Not operational</span></li>";
    }).join("");
    var stated = (s.equipment.stated || []).map(function (item) {
      return "<li><span>" + esc(item.name) + "</span><span class=\"chip na\">Not recorded</span></li>";
    }).join("");
    var monitor = data.monitoring || {};
    document.getElementById("hf-main").innerHTML =
      '<p class="hf-crumb">Manufacturing</p>' +
      '<header class="hf-head"><div><h1>Manufacturing Dashboard</h1><p class="hf-note">' + esc(data.brand.tagline) + ". The name is not a registered trademark.</p></div></header>" +
      '<div class="hf-cards">' +
      metric("Open orders", orders, "Shop orders " + s.orders.shop_orders + ". Sales orders " + s.orders.sales_orders + ".", "", "/forge/orders") +
      metric("In production", work, work ? "Stored work-order statuses." : "No work orders are stored.", "", "/forge/production") +
      metric("Awaiting materials", null, "No material-shortage queue is stored.", "", "/forge/materials") +
      metric("Ready to ship", null, "No ready-to-ship status is stored.", "", null) +
      "</div>" +
      '<div class="hf-grid main"><section class="hf-panel hf-queue"><h2>Production queue</h2>' +
      (queue ? '<div class="hf-table-wrap"><table><thead><tr><th>Status</th><th>Count</th></tr></thead><tbody>' + queue + "</tbody></table></div>" : '<p class="hf-empty">No work orders are stored. Individual order rows are not invented.</p>') +
      '<p class="hf-note">' + esc(s.production.note) + "</p></section>" +
      '<section class="hf-panel"><h2>Needs attention</h2><p class="hf-empty">No attention queue is stored. Owner actions: ' + esc(data.owner_actions.open_count == null ? "Not reported" : data.owner_actions.open_count) + '.</p></section></div>' +
      '<div class="hf-lower">' +
      '<section class="hf-panel"><h2>Quick actions</h2><div class="hf-actions"><a class="hf-btn primary" href="/forge/products">New product</a><button type="button" disabled>Templates · Not available</button><a class="hf-btn" href="/forge/vault">Upload files</a><a class="hf-btn" href="/forge/requirements">Requirements</a><button type="button" disabled>Scan barcode · Not available</button><button type="button" disabled>Open CLO3D · Not operational</button></div></section>' +
      '<section class="hf-panel"><h2>Integration capability</h2><ul class="hf-status-list">' + connectors + '</ul><p class="hf-note">Integration capability is separate from the agent process. ' + esc(data.connectors.note) + '</p></section>' +
      '<section class="hf-panel"><h2>Workstations and equipment</h2><p>Library rows ' + esc(s.equipment.count == null ? "Not available" : s.equipment.count) + '.</p><ul class="hf-status-list">' + stated + '</ul><p class="hf-note">Stated facts are not equipment-library rows and are not online status. Resource percentages are not reported.</p></section>' +
      '<section class="hf-panel"><h2>Agent process</h2><p>Monitor ' + esc(monitor.state || "Not reported") + '. Age ' + (monitor.age_seconds == null ? "Not reported" : esc(monitor.age_seconds) + " seconds") + '. Times are UTC.</p><p class="hf-note">This is the agent process state, not connector capability.</p><p><a href="/forge/monitor">Open Monitor</a></p></section>' +
      "</div>" +
      '<section class="hf-panel" style="margin-top:12px"><h2>Command</h2><p class="hf-note">Shift start, pause, and stop are not on this dashboard. Forge Command remains a separate control, and this screen does not start it.</p><p><a class="hf-btn" href="/forge/command">Open Command</a></p><p class="hf-note">Today\'s focus and a production-completion percentage are not stored.</p></section>';
  }

  HoodooShell.api("/api/v1/forge/home").then(render).catch(function (error) {
    if (error.message === "unauthorized") return;
    document.getElementById("hf-main").innerHTML = '<p class="hf-error">The dashboard is not available to this account.</p>';
  });
})();
