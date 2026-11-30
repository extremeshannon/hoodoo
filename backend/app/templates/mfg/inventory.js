(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function show(view, api, setStatus, section) {
    if (section === "purchasing") return purchasing(view, api, setStatus);
    view.innerHTML = "<h2>Inventory</h2><p class='mfg-muted'>Manufacturing value comes only from the ledger. An empty ledger is not configured, not zero. Shop stock is listed separately.</p><div class='mfg-cards' id='inv-cards'></div><div id='inv-body'></div><h3>Shop stock</h3><p class='mfg-muted'>These units stay on the retail products. They are not a manufacturing value.</p><div id='inv-shop'></div>";
    api.fetchJson("/mfg/inventory/dashboard").then(function (data) {
      var cards = document.getElementById("inv-cards");
      var value = data.inventory_value || {};
      var shown = "Not configured";
      if (value.state === "not_authorized") shown = "Not authorized";
      else if (value.state === "unknown") shown = "Unknown";
      else if (value.state === "partial") shown = value.known_value + " known";
      else if (value.state === "value" && data.items) shown = value.known_value;
      [["Value", shown], ["Low stock", (data.low_stock || []).length], ["Out of stock", (data.out_of_stock || []).length], ["Open POs", data.open_purchase_orders]].forEach(function (pair) {
        var card = document.createElement("button");
        card.type = "button";
        card.className = "mfg-card";
        card.innerHTML = "<strong>" + esc(pair[1]) + "</strong>" + esc(pair[0]);
        card.addEventListener("click", function () { location.hash = pair[0] === "Open POs" ? "#purchasing" : "#inventory"; });
        cards.appendChild(card);
      });
    }).catch(function (err) { setStatus(err.message); });
    api.fetchJson("/mfg/inventory/items").then(function (data) {
      var rows = data.items || [];
      var body = document.getElementById("inv-body");
      if (!rows.length) {
        body.innerHTML = "<p class='mfg-muted'>No inventory items yet. Nothing was invented.</p>";
        return;
      }
      body.innerHTML = "<table class='mfg-table'><thead><tr><th>Code</th><th>Name</th><th>On hand</th><th>Available</th><th>Incoming</th><th>Cost</th></tr></thead><tbody>" + rows.map(function (row) {
        var cost = row.average_cost_state === "known" ? row.average_unit_cost : row.average_cost_state;
        return "<tr><td><a href='#inventory/" + row.id + "'>" + esc(row.code) + "</a></td><td>" + esc(row.name) + "</td><td>" + esc(row.on_hand) + "</td><td>" + esc(row.available) + "</td><td>" + esc(row.incoming) + "</td><td>" + esc(cost) + "</td></tr>";
      }).join("") + "</tbody></table>";
    }).catch(function (err) { setStatus(err.message); });
    api.fetchJson("/mfg/inventory/retail").then(function (data) {
      var rows = data.policies || [];
      var total = rows.reduce(function (sum, row) { return sum + Number(row.shop_inventory || 0); }, 0);
      var host = document.getElementById("inv-shop");
      if (!host) return;
      host.innerHTML = "<p><strong>" + total + "</strong> units across " + rows.length + " shop products.</p><table class='mfg-table'><thead><tr><th>Product</th><th>Shop units</th><th>Source</th></tr></thead><tbody>" + rows.map(function (row) {
        return "<tr><td>" + esc(row.name) + "</td><td>" + esc(row.shop_inventory) + "</td><td>Existing retail stock</td></tr>";
      }).join("") + "</tbody></table>";
    }).catch(function (err) { setStatus(err.message); });
  }

  function purchasing(view, api, setStatus) {
    view.innerHTML = "<h2>Purchasing</h2><p class='mfg-muted'>Recommendations become draft purchase orders. Hoodoo does not send them.</p><div id='po-body'></div>";
    api.fetchJson("/mfg/inventory/reorder").then(function (data) {
      var rows = data.recommendations || [];
      document.getElementById("po-body").innerHTML = rows.length ? "<ul>" + rows.map(function (row) {
        return "<li>" + esc(row.code) + " available " + esc(row.available) + ", incoming " + esc(row.incoming) + ", suggested " + esc(row.suggested_qty) + "</li>";
      }).join("") + "</ul>" : "<p class='mfg-muted'>No reorder recommendations.</p>";
    }).catch(function (err) { setStatus(err.message); });
  }

  window.HoodooInventory = { show: show };
})();
