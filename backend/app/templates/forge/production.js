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
    var records = (flow.records && flow.records.work_orders) || [];
    var listed = records.map(function (row) {
      return "<li>" + esc(row.number) + " · " + esc(row.product_code) + " · " + esc(row.status) + " · quantity " + esc(row.quantity) + "</li>";
    }).join("");
    main.innerHTML = '<p class="hf-crumb">Production</p><header class="hf-head"><div><h1>Production</h1><p class="hf-note">' + esc(flow.note) + '</p></div><a class="hf-btn" href="/manufacturing#production">Existing production tools</a></header>' + tabs() + body +
      '<section class="hf-panel"><h2>Work order records</h2>' + (listed ? "<ul>" + listed + "</ul>" : '<p class="hf-empty">No work orders are stored.</p>') +
      '<p class="hf-note" id="production-result">Completion still requires a passed inspection. Missing materials are not invented.</p>' +
      '<form id="new-work" class="hf-actions"><label>Product id <input name="product_id" required></label><label>Quantity <input name="quantity" value="1"></label><label>Origin <select name="origin"><option>prototype</option><option>replenishment</option><option>sample</option><option>rework</option><option>sales_order</option></select></label><button type="submit">Create work order</button></form>' +
      '<form id="work-status" class="hf-actions"><label>Work order id <input name="order_id" required></label><label>Status <select name="status"><option>awaiting_approval</option><option>awaiting_materials</option><option>ready</option><option>in_progress</option><option>on_hold</option><option>awaiting_inspection</option><option>completed</option><option>rework</option><option>closed</option><option>cancelled</option></select></label><button type="submit">Change status</button></form>' +
      '<form id="work-center" class="hf-actions"><label>Center code <input name="code" required></label><label>Name <input name="name" required></label><button type="submit">Add work center</button></form>' +
      '<form id="work-operation" class="hf-actions"><label>Work order id <input name="order_id" required></label><label>Operation <input name="name" required></label><button type="submit">Add operation</button></form>' +
      '<form id="work-reserve" class="hf-actions"><label>Work order id <input name="order_id" required></label><label>Inventory item id <input name="item_id" required></label><label>Quantity <input name="quantity" required></label><button type="submit">Reserve material</button></form>' +
      '<form id="work-inspect" class="hf-actions"><label>Work order id <input name="order_id" required></label><label>Result <select name="result"><option>pass</option><option>fail</option></select></label><button type="submit">Record inspection</button></form>' +
      '<p class="hf-note">Completed status is refused until an inspection passes. Customer approval is not a manufacturing release. A manufacturing release is requested from the product workspace and is refused while the revision, checklist, or file versions are missing.</p></section>';
    function productionResult(result) {
      document.getElementById("production-result").textContent = result.ok ? ((result.body.number || result.body.id || "Saved") + (result.body.status ? " · " + result.body.status : "")) : (result.status + " " + HoodooShell.detail(result.body));
    }
    document.getElementById("new-work").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/orders", { body: JSON.stringify({ product_id: event.target.product_id.value, origin: event.target.origin.value, quantity: event.target.quantity.value }) }).then(productionResult);
    });
    document.getElementById("work-status").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/orders/" + event.target.order_id.value + "/status", { body: JSON.stringify({ status: event.target.status.value }) }).then(productionResult);
    });
    document.getElementById("work-center").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/centers", { body: JSON.stringify({ code: event.target.code.value, name: event.target.name.value }) }).then(productionResult);
    });
    document.getElementById("work-operation").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/orders/" + event.target.order_id.value + "/operations", { body: JSON.stringify({ name: event.target.name.value }) }).then(productionResult);
    });
    document.getElementById("work-reserve").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/orders/" + event.target.order_id.value + "/reserve", { body: JSON.stringify({ item_id: event.target.item_id.value, quantity: event.target.quantity.value }) }).then(productionResult);
    });
    document.getElementById("work-inspect").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/orders/" + event.target.order_id.value + "/inspect", { body: JSON.stringify({ result: event.target.result.value, quantity: "0" }) }).then(productionResult);
    });
  }

  HoodooShell.api("/api/v1/forge/flow").then(render).catch(function (error) {
    if (error.message === "unauthorized") return;
    main.innerHTML = '<p class="hf-error">Production is not available to this account.</p>';
  });
})();