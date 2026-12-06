(function () {
  function show(view) {
    view.innerHTML = "<h2>Shipping</h2><p class='mfg-muted'>Alaska shipping is not priced from a lower-48 table. A zone without a configured rate stays not configured. Mock labels are not purchased from a carrier.</p>";
    var note = document.createElement("p");
    note.textContent = "Loading…";
    view.appendChild(note);
    window.HoodooApi.fetchJson("/mfg/fulfillment/rates/alaska").then(function (data) {
      note.textContent = data.state === "not_configured" ? "Alaska rate: not configured." : "Alaska rate: " + data.amount;
    }).catch(function (err) {
      note.textContent = err.message;
    });
  }
  window.HoodooFulfillment = { show: show };
})();