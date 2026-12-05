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
      '<section class="hf-panel"><h2>Staff order</h2><p class="hf-note" id="order-result">Public checkout and payment stay off. A staff quote becomes an order only after it is accepted.</p><form id="staff-order" class="hf-actions"><label>Customer id <input name="customer_id" required></label><label>Notes <input name="notes"></label><label>Line <input name="description" required></label><label>Quantity <input name="quantity" value="1"></label><label>Unit price <input name="unit_price" required></label><button class="primary" type="submit">Create accepted quote order</button></form></section>';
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
