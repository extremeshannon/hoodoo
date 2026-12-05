(function () {
  var esc = HoodooShell.esc;
  HoodooShell.activate("orders");
  var main = document.getElementById("hf-main");
  var tab = new URLSearchParams(location.search).get("tab") || "orders";

  function section(data, title) {
    var found = (data.sections || []).filter(function (item) { return item.title === title; })[0];
    if (!found) return '<p class="hf-empty">This list is not available.</p>';
    var rows = (found.items || []).map(function (item) { return "<li>" + esc(item) + "</li>"; }).join("");
    return rows ? "<ul>" + rows + "</ul>" : '<p class="hf-empty">' + esc(found.empty) + "</p>";
  }

  function tabs() {
    var items = [["orders", "Orders"], ["workspace", "Order workspace"], ["approvals", "Approvals"], ["customer", "Customer portal"]];
    return '<nav class="hf-tabs" aria-label="Orders">' + items.map(function (item) {
      return '<a class="hf-btn' + (tab === item[0] ? " active" : "") + '" href="/forge/orders?tab=' + item[0] + '">' + item[1] + "</a>";
    }).join("") + "</nav>";
  }

  function render(flow, approvals) {
    var body = "";
    if (tab === "workspace") {
      body = '<section class="hf-panel"><h2>Order workspace</h2><p class="hf-note">No order is selected. Stored sales orders are listed below. Lines, sizing, BOM, shipping, and financial detail are not included in this list.</p>' + section(flow, "Sales orders") + '<p><a href="/manufacturing#sales">Open the existing sales tools</a></p></section>';
    } else if (tab === "approvals") {
      body = '<section class="hf-panel"><h2>Staff approvals</h2><p class="hf-note">' + esc(approvals.note) + "</p>" + section(approvals, "Revisions") + section(approvals, "Releases") + '<p>This page does not approve or release a revision.</p></section>';
    } else if (tab === "customer") {
      body = '<section class="hf-panel"><h2>Customer approval portal</h2><p class="hf-empty">A customer-scoped proof portal is not available. This screen cannot approve a revision, request changes, or show another customer’s files.</p></section>';
    } else {
      body = '<div class="hf-grid main"><section class="hf-panel"><h2>Sales orders</h2>' + section(flow, "Sales orders") + '</section><section class="hf-panel"><h2>Shop orders</h2>' + section(flow, "Shop orders") + "</section></div>";
    }
    main.innerHTML = '<p class="hf-crumb">Orders</p><header class="hf-head"><div><h1>Orders and approvals</h1><p class="hf-note">' + esc(flow.note) + '</p></div><a class="hf-btn" href="/manufacturing#sales">Existing sales tools</a></header>' + tabs() + body +
      '<section class="hf-panel"><h2>Staff order</h2><p class="hf-note" id="order-result">Public checkout and payment stay off. A staff quote becomes an order only after it is accepted. This is not the full create-order wizard.</p><form id="staff-order" class="hf-actions"><label>Customer <select name="customer_id" required><option value="">Loading customers</option></select></label><label>Product <select name="product_id"><option value="">Custom line</option></select></label><label>Line <input name="description" required></label><label>Notes <input name="notes"></label><label>Quantity <input name="quantity" value="1"></label><label>Unit price <input name="unit_price" required></label><button class="primary" type="submit">Create accepted quote order</button></form></section>';
    var customerSelect = document.querySelector("#staff-order select[name=customer_id]");
    var productSelect = document.querySelector("#staff-order select[name=product_id]");
    HoodooShell.api("/api/mfg/sales/customers").then(function (payload) {
      var rows = payload.customers || [];
      customerSelect.innerHTML = rows.length ? rows.map(function (row) { return '<option value="' + esc(row.id) + '">' + esc(row.name) + "</option>"; }).join("") : '<option value="">No customers are stored</option>';
    }).catch(function () {
      customerSelect.innerHTML = '<option value="">Customer list is not available to this account</option>';
    });
    HoodooShell.api("/api/mfg/products?include_archived=false").then(function (products) {
      productSelect.insertAdjacentHTML("beforeend", (products || []).map(function (row) { return '<option value="' + esc(row.id) + '">' + esc(row.code) + " · " + esc(row.name) + "</option>"; }).join(""));
    }).catch(function () {});
    productSelect.addEventListener("change", function () {
      var chosen = productSelect.options[productSelect.selectedIndex];
      var line = document.querySelector("#staff-order input[name=description]");
      if (productSelect.value && line && !line.value) line.value = chosen.textContent;
    });
    document.getElementById("staff-order").addEventListener("submit", function (event) {
      event.preventDefault();
      var form = event.target;
      var note = document.getElementById("order-result");
      HoodooShell.send("/api/mfg/sales/quotes", { body: JSON.stringify({ customer_id: form.customer_id.value, notes: form.notes.value }) }).then(function (quote) {
        if (!quote.ok) { note.textContent = quote.status + " " + HoodooShell.detail(quote.body); return; }
        return HoodooShell.send("/api/mfg/sales/quotes/" + quote.body.id + "/lines", { body: JSON.stringify({ description: form.description.value, quantity: form.quantity.value, unit_price: form.unit_price.value, kind: "custom" }) }).then(function (line) {
          if (!line.ok) { note.textContent = line.status + " " + HoodooShell.detail(line.body); return; }
          return HoodooShell.send("/api/mfg/sales/quotes/" + quote.body.id + "/status", { body: JSON.stringify({ status: "accepted" }) }).then(function (status) {
            if (!status.ok) { note.textContent = status.status + " " + HoodooShell.detail(status.body); return; }
            return HoodooShell.send("/api/mfg/sales/quotes/" + quote.body.id + "/convert", { body: "{}" }).then(function (order) {
              note.textContent = order.ok ? order.body.number + " created" : (order.status + " " + HoodooShell.detail(order.body));
            });
          });
        });
      });
    });
  }

  Promise.all([HoodooShell.api("/api/v1/forge/flow"), HoodooShell.api("/api/v1/forge/approve")]).then(function (rows) {
    render(rows[0], rows[1]);
  }).catch(function (error) {
    if (error.message === "unauthorized") return;
    main.innerHTML = '<p class="hf-error">Orders are not available to this account.</p>';
  });
})();
