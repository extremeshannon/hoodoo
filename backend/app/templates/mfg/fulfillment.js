(function () {
  function show(view) {
    view.innerHTML = "<h2>Shipping</h2><p class='mfg-muted'>Alaska shipping is not priced from a lower-48 table. A zone without a configured rate stays not configured. Mock labels are not purchased from a carrier.</p>";
    window.HoodooApi.fetchJson("/mfg/fulfillment/rates/alaska").then(function (data) {
      var note = document.createElement("p");
      note.textContent = data.state === "not_configured" ? "Alaska rate: not configured." : "Alaska rate: " + data.amount;
      view.appendChild(note);
    }).catch(function (err) {
      var note = document.createElement("p");
      note.textContent = err.message;
      view.appendChild(note);
    });
  }
  window.HoodooFulfillment = { show: show };
})();