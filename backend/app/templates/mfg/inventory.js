(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function show(view, api, setStatus, section) {
    if (section === "purchasing") return purchasing(view, api, setStatus);
    view.innerHTML = "<h2>Inventory</h2><p class='mfg-muted'>On-hand quantities come from the ledger. Unknown cost is not shown as zero. Shop stock is separate.</p><div class='mfg-cards' id='inv-cards'></div><div id='inv-body'></div>";
    api.fetchJson("/mfg/inventory/dashboard").then(function (data) {
      var cards = document.getElementById("inv-cards");
      var value = data.inventory_value || {};
      var shown = value.state === "value" || value.state === "partial" ? value.known_value : value.state;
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
