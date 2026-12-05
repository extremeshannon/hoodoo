(function () {
  var esc = HoodooShell.esc;
  HoodooShell.activate("production");
  var main = document.getElementById("hf-main");
  var tab = new URLSearchParams(location.search).get("tab") || "dashboard";

  function section(data, title) {
    var found = (data.sections || []).filter(function (item) { return item.title === title; })[0];
    if (!found) return '<p class="hf-empty">This list is not available.</p>';
    var rows = (found.items || []).map(function (item) { return "<li>" + esc(item) + "</li>"; }).join("");
    return rows ? "<ul>" + rows + "</ul>" : '<p class="hf-empty">' + esc(found.empty) + "</p>";
  }

  function unavailable(title, note) {
    return '<section class="hf-panel"><h2>' + esc(title) + '</h2><p class="hf-empty">' + esc(note) + "</p></section>";
  }

  function tabs() {
    var items = [["dashboard", "Dashboard"], ["work", "Work orders"], ["schedule", "Scheduling"], ["floor", "Shop floor"], ["routing", "Routing"], ["goods", "Finished goods"]];
    return '<nav class="hf-tabs" aria-label="Production">' + items.map(function (item) {
      return '<a class="hf-btn' + (tab === item[0] ? " active" : "") + '" href="/forge/production?tab=' + item[0] + '">' + item[1] + "</a>";
    }).join("") + "</nav>";
  }

  function render(flow) {
    var body = "";
    if (tab === "work") body = '<section class="hf-panel"><h2>Work orders</h2>' + section(flow, "Work orders") + '<p class="hf-note">Operations, labor, and inspections are not listed until a work order exists. Status changes are not made from this screen.</p></section>';
    else if (tab === "schedule") body = unavailable("Scheduling", "No schedule, capacity, or dependency records are stored.");
    else if (tab === "floor") body = '<section class="hf-panel"><h2>Shop floor</h2>' + section(flow, "Work centers") + '<p class="hf-note">Start, pause, complete, and barcode actions are not available on this screen.</p></section>';
    else if (tab === "routing") body = unavailable("Routing", "No revision-controlled routing is stored.");
    else if (tab === "goods") body = unavailable("Finished goods", "No finished-goods receipt, location, or shipment handoff is stored.");
    else body = '<div class="hf-grid main"><section class="hf-panel"><h2>Work orders</h2>' + section(flow, "Work orders") + '</section><section class="hf-panel"><h2>Work centers</h2>' + section(flow, "Work centers") + "</section></div>";
    main.innerHTML = '<p class="hf-crumb">Production</p><header class="hf-head"><div><h1>Production</h1><p class="hf-note">' + esc(flow.note) + '</p></div><a class="hf-btn" href="/manufacturing#production">Existing production tools</a></header>' + tabs() + body;
  }

  HoodooShell.api("/api/v1/forge/flow").then(render).catch(function (error) {
    if (error.message === "unauthorized") return;
    main.innerHTML = '<p class="hf-error">Production is not available to this account.</p>';
  });
})();