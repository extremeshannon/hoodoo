(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }
  function show(view, api, setStatus) {
    view.innerHTML = "<h2>Sales</h2><p class='mfg-muted'>Quotes are not sent automatically. Live card charges are off. This is not a general ledger.</p><div class='mfg-cards' id='sales-cards'>Loading sales…</div>";
    var cards = view.querySelector("#sales-cards");
    api.fetchJson("/mfg/sales/dashboard").then(function (data) {
      if (!cards.isConnected) return;
      cards.textContent = "";
      [["Invoiced", data.invoiced], ["Collected", data.collected], ["Outstanding", data.outstanding]].forEach(function (pair) {
        var card = document.createElement("button");
        card.type = "button";
        card.className = "mfg-card";
        card.innerHTML = "<strong>" + esc(pair[1]) + "</strong>" + esc(pair[0]);
        cards.appendChild(card);
      });
    }).catch(function (err) { if (cards.isConnected) cards.textContent = err.message; });
  }
  window.HoodooSales = { show: show };
})();