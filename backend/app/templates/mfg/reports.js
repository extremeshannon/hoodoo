(function () {
  function show(view) {
    view.innerHTML = "<h2>Reports</h2><p class='mfg-muted'>These figures are operational. This is not a general ledger. Customer-owned stock is excluded from Hoodoo value, and unknown cost is not shown as zero. Scheduled delivery is off.</p><div id='rpt'></div>";
    window.HoodooApi.fetchJson("/mfg/reports/inventory").then(function (data) {
      var host = document.getElementById("rpt");
      var value = data.state === "value" || data.state === "partial" ? data.known_value : data.state.replaceAll("_", " ");
      host.textContent = "Inventory value: " + value + ". Unknown items: " + data.unknown_items + ". Customer-owned items excluded: " + data.customer_owned_items + ".";
    }).catch(function (err) { view.insertAdjacentHTML("beforeend", "<p>" + err.message + "</p>"); });
  }
  window.HoodooReports = { show: show };
})();