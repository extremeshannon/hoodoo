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

  function render(flow, products, centers, items) {
    var body = "";
    if (tab === "work") body = '<section class="hf-panel"><h2>Work orders</h2>' + section(flow, "Work orders") + '<p class="hf-note">Status, inspection, routing, and finished-goods actions are in the records section. A status the service refuses is shown and is not saved.</p></section>';
    else if (tab === "schedule") body = '<section class="hf-panel"><h2>Scheduling</h2><label>Work order <select id="schedule-order" name="order_id"></select></label><ul id="schedule-list"></ul><p id="schedule-result" role="status"></p><div id="schedule-controls" hidden><form id="schedule-form" class="hf-actions"><label>Operation <select name="operation_id" required></select></label><label>Work center <select name="work_center_id" required></select></label><label>Employee <select name="employee_id" required></select></label><label>Start (local) <input type="datetime-local" name="start" required></label><label>End (local) <input type="datetime-local" name="end" required></label><button type="submit">Save schedule</button></form></div></section>';
    else if (tab === "floor") body = '<section class="hf-panel"><h2>Shop floor</h2>' + section(flow, "Work centers") + '<p class="hf-note">Load a work order to start, pause, or complete a stored operation. Routed operations must be assigned in Scheduling and completed in sequence.</p><form id="work-floor" class="hf-actions"><label>Work order <select name="order_id"></select></label><button type="button" id="load-ops">Load operations</button></form><div id="op-list"><p class="hf-empty">No operations are loaded.</p></div></section>';
    else if (tab === "routing") body = '<section class="hf-panel"><h2>Routing</h2><p class="hf-note">A draft route and its operation sequence can be stored below. Approving a route is still done by the existing service. No Gantt or capacity chart is stored.</p></section>';
    else if (tab === "goods") body = '<section class="hf-panel"><h2>Finished goods</h2><p class="hf-note">Receipt stays refused until the work order is completed and an inspection has passed. Accepted output is available for order fulfillment.</p></section>';
    else body = '<div class="hf-grid main"><section class="hf-panel"><h2>Work orders</h2>' + section(flow, "Work orders") + '</section><section class="hf-panel"><h2>Work centers</h2>' + section(flow, "Work centers") + "</section></div>";
    var records = (flow.records && flow.records.work_orders) || [];
    var listed = records.map(function (row) {
      return "<li>" + esc(row.number) + " · " + esc(row.product_code) + " · " + esc(row.status) + " · quantity " + esc(row.quantity) + "</li>";
    }).join("");
    main.innerHTML = '<p class="hf-crumb">Production</p><header class="hf-head"><div><h1>Production</h1><p class="hf-note">' + esc(flow.note) + '</p></div><a class="hf-btn" href="/manufacturing#production">Existing production tools</a></header>' + tabs() + body +
      '<section class="hf-panel"><h2>Work order records</h2>' + (listed ? "<ul>" + listed + "</ul>" : '<p class="hf-empty">No work orders are stored.</p>') +
      '<p class="hf-note" id="production-result">Completion still requires a passed inspection. Missing materials are not invented.</p>' +
      '<form id="new-work" class="hf-actions"><label>Product <select name="product_id" required></select></label><label>Quantity <input name="quantity" value="1"></label><label>Origin <select name="origin"><option>prototype</option><option>replenishment</option><option>sample</option><option>rework</option><option>sales_order</option></select></label><label>Released sales line ID <input name="sales_order_line_id"></label><label>Approved route revision ID <input name="route_revision_id"></label><button type="submit">Create work order</button></form>' +
      '<form id="work-status" class="hf-actions"><label>Work order <select name="order_id" required></select></label><label>Status <select name="status"><option>awaiting_approval</option><option>awaiting_materials</option><option>ready</option><option>in_progress</option><option>on_hold</option><option>awaiting_inspection</option><option>completed</option><option>rework</option><option>closed</option><option>cancelled</option></select></label><button type="submit">Change status</button></form>' +
      '<form id="work-center" class="hf-actions"><label>Center code <input name="code" required></label><label>Name <input name="name" required></label><button type="submit">Add work center</button></form>' +
      '<form id="work-operation" class="hf-actions"><label>Work order <select name="order_id" required></select></label><label>Work center <select name="work_center_id"><option value="">No work center</option></select></label><label>Operation <input name="name" required></label><button type="submit">Add operation</button></form>' +
      '<form id="work-reserve" class="hf-actions"><label>Work order <select name="order_id" required></select></label><label>Inventory item <select name="item_id" required></select></label><label>Quantity <input name="quantity" required></label><button type="submit">Reserve material</button></form>' +
      '<form id="work-inspect" class="hf-actions"><label>Work order <select name="order_id" required></select></label><label>Result <select name="result"><option>pass</option><option>fail</option></select></label><button type="submit">Record inspection</button></form>' +
      '<form id="work-route" class="hf-actions"><label>Product <select name="product_id" required></select></label><label>Route name <input name="name" value="Manufacturing route"></label><button type="submit">Create draft route</button></form>' +
      '<form id="route-step" class="hf-actions"><label>Route id <input name="route_id" required></label><label>Operation <input name="name" required></label><button type="submit">Add route operation</button></form>' +
      '<form id="work-output" class="hf-actions"><label>Work order <select name="order_id" required></select></label><label>Finished item <select name="item_id" required></select></label><label>Quantity <input name="quantity" value="1"></label><button type="submit">Receive finished goods</button></form>' +
      '<p class="hf-note">Completed status is refused until an inspection passes. Customer approval is not a manufacturing release. A manufacturing release is requested from the product workspace and is refused while the revision, checklist, or file versions are missing.</p></section>';
    var productOptions = (products || []).length
      ? products.map(function (row) { return '<option value="' + esc(row.id) + '">' + esc(row.code) + " · " + esc(row.name) + "</option>"; }).join("")
      : '<option value="">No products are stored</option>';
    var orderOptions = records.length
      ? records.map(function (row) { return '<option value="' + esc(row.id) + '">' + esc(row.number) + " · " + esc(row.status) + "</option>"; }).join("")
      : '<option value="">No work orders are stored</option>';
    var centerOptions = '<option value="">No work center</option>' + (centers || []).map(function (row) { return '<option value="' + esc(row.id) + '">' + esc(row.code) + "</option>"; }).join("");
    var itemOptions = (items || []).length
      ? items.map(function (row) { return '<option value="' + esc(row.id) + '">' + esc(row.code) + " · " + esc(row.name) + "</option>"; }).join("")
      : '<option value="">No inventory items are stored</option>';
    main.querySelectorAll("select[name=product_id]").forEach(function (select) { select.innerHTML = productOptions; });
    main.querySelectorAll("select[name=order_id]").forEach(function (select) { select.innerHTML = orderOptions; });
    var centerSelect = document.querySelector("#work-operation select[name=work_center_id]");
    if (centerSelect) centerSelect.innerHTML = centerOptions;
    main.querySelectorAll("select[name=item_id]").forEach(function (select) { select.innerHTML = itemOptions; });
    var scheduleOrder = document.getElementById("schedule-order");
    if (scheduleOrder) {
      var scheduleInfo = document.getElementById("schedule-result");
      var scheduleList = document.getElementById("schedule-list");
      var scheduleForm = document.getElementById("schedule-form");
      var scheduleControls = document.getElementById("schedule-controls");
      var allowed = false;
      var scheduleRequest = 0;
      scheduleForm.elements.work_center_id.innerHTML = centerOptions;
      async function loadSchedule() {
        var request = ++scheduleRequest;
        var orderId = scheduleOrder.value;
        scheduleList.replaceChildren();
        scheduleControls.hidden = true;
        scheduleInfo.textContent = orderId ? "Loading operations…" : "No work order is selected.";
        if (!orderId) return;
        try {
          var data = await HoodooShell.api("/api/mfg/production/orders/" + encodeURIComponent(orderId) + "/operations");
          if (request !== scheduleRequest) return;
          scheduleForm.elements.operation_id.replaceChildren();
          data.operations.forEach(function (item) {
            var row = document.createElement("li");
            row.textContent = item.name + " · " + (item.scheduled_start
              ? new Date(item.scheduled_start).toLocaleString() + " to " + new Date(item.scheduled_end).toLocaleString()
              : "Unscheduled");
            scheduleList.appendChild(row);
            if (item.status === "ready") scheduleForm.elements.operation_id.appendChild(new Option(item.name, item.id));
          });
          scheduleInfo.textContent = data.operations.length ? "" : "No operations are stored for this work order.";
          scheduleControls.hidden = !allowed || !scheduleForm.elements.operation_id.options.length;
        } catch (error) {
          if (request === scheduleRequest) scheduleInfo.textContent = error.message;
        }
      }
      HoodooShell.api("/api/mfg/production/employees").then(function (data) {
        allowed = true;
        data.employees.forEach(function (item) {
          scheduleForm.elements.employee_id.appendChild(new Option(item.name, item.id));
        });
        loadSchedule();
      }).catch(function () {});
      scheduleOrder.addEventListener("change", loadSchedule);
      scheduleForm.addEventListener("submit", async function (event) {
        event.preventDefault();
        var fields = scheduleForm.elements;
        var button = scheduleForm.querySelector("button");
        button.disabled = true;
        try {
          var result = await HoodooShell.send("/api/mfg/production/operations/" + encodeURIComponent(fields.operation_id.value) + "/schedule", {
            method: "PUT", body: JSON.stringify({
              work_center_id: fields.work_center_id.value, employee_id: fields.employee_id.value,
              start: new Date(fields.start.value).toISOString(), end: new Date(fields.end.value).toISOString()
            })
          });
          if (result.ok) await loadSchedule();
          scheduleInfo.textContent = result.ok ? "Schedule saved." : HoodooShell.detail(result.body);
        } catch (error) {
          scheduleInfo.textContent = error.message;
        } finally {
          button.disabled = false;
        }
      });
      loadSchedule();
    }
    function productionResult(result) {
      document.getElementById("production-result").textContent = result.ok ? ((result.body.number || result.body.id || "Saved") + (result.body.status ? " · " + result.body.status : "")) : (result.status + " " + HoodooShell.detail(result.body));
    }
    document.getElementById("new-work").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/orders", { body: JSON.stringify({ product_id: event.target.product_id.value, origin: event.target.origin.value, quantity: event.target.quantity.value, sales_order_line_id: event.target.sales_order_line_id.value || null, route_revision_id: event.target.route_revision_id.value || null }) }).then(productionResult);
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
      HoodooShell.send("/api/mfg/production/orders/" + event.target.order_id.value + "/operations", { body: JSON.stringify({ name: event.target.name.value, work_center_id: event.target.work_center_id.value || null }) }).then(productionResult);
    });
    document.getElementById("work-reserve").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/orders/" + event.target.order_id.value + "/reserve", { body: JSON.stringify({ item_id: event.target.item_id.value, quantity: event.target.quantity.value }) }).then(productionResult);
    });
    document.getElementById("work-inspect").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/orders/" + event.target.order_id.value + "/inspect", { body: JSON.stringify({ result: event.target.result.value, quantity: "0" }) }).then(productionResult);
    });
    document.getElementById("work-route").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/equipment/routes", { body: JSON.stringify({ product_id: event.target.product_id.value, name: event.target.name.value }) }).then(productionResult);
    });
    document.getElementById("route-step").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/equipment/routes/" + event.target.route_id.value + "/operations", { body: JSON.stringify({ name: event.target.name.value }) }).then(productionResult);
    });
    document.getElementById("work-output").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/orders/" + event.target.order_id.value + "/output", { body: JSON.stringify({ item_id: event.target.item_id.value, quantity: event.target.quantity.value }) }).then(productionResult);
    });
    var loadOps = document.getElementById("load-ops");
    if (loadOps) {
      loadOps.addEventListener("click", function () {
        var orderId = document.querySelector("#work-floor select[name=order_id]").value;
        var list = document.getElementById("op-list");
        if (!orderId) { list.innerHTML = '<p class="hf-empty">No work order is stored.</p>'; return; }
        HoodooShell.api("/api/mfg/production/orders/" + encodeURIComponent(orderId) + "/operations").then(function (payload) {
          var operations = payload.operations || [];
          if (!operations.length) { list.innerHTML = '<p class="hf-empty">This work order has no operations.</p>'; return; }
          var next = { ready: ["in_progress"], in_progress: ["paused", "complete"], paused: ["in_progress"] };
          list.innerHTML = operations.map(function (operation) {
            var choices = next[operation.status] || [];
            var controls = choices.length
              ? '<form class="hf-actions op-status"><input type="hidden" name="operation_id" value="' + esc(operation.id) + '"><label>Next <select name="status">' + choices.map(function (status) { return "<option>" + status + "</option>"; }).join("") + '</select></label><button type="submit">Update operation</button></form>'
              : "<p>No further operation change is stored for this status.</p>";
            return "<section><h3>" + esc(operation.position) + ". " + esc(operation.name) + "</h3><p>" + esc(operation.status) + "</p>" + controls + "</section>";
          }).join("");
          list.querySelectorAll(".op-status").forEach(function (form) {
            form.addEventListener("submit", function (event) {
              event.preventDefault();
              HoodooShell.send("/api/mfg/production/operations/" + form.operation_id.value, { body: JSON.stringify({ status: form.status.value, completed_qty: "0", rejected_qty: "0" }) }).then(function (result) {
                document.getElementById("production-result").textContent = result.ok ? "Operation " + result.body.status : (result.status + " " + HoodooShell.detail(result.body));
                if (result.ok) loadOps.click();
              });
            });
          });
        }).catch(function () {
          list.innerHTML = '<p class="hf-error">Operations are not available to this account.</p>';
        });
      });
    }
  }

  Promise.all([
    HoodooShell.api("/api/v1/forge/flow"),
    HoodooShell.api("/api/mfg/products?include_archived=false").catch(function () { return []; }),
    HoodooShell.api("/api/mfg/production/centers").catch(function () { return { centers: [] }; }),
    HoodooShell.api("/api/mfg/inventory/items").catch(function () { return { items: [] }; })
  ]).then(function (rows) {
    render(rows[0], rows[1], (rows[2] && rows[2].centers) || [], (rows[3] && rows[3].items) || []);
  }).catch(function (error) {
    if (error.message === "unauthorized") return;
    main.innerHTML = '<p class="hf-error">Production is not available to this account.</p>';
  });
})();