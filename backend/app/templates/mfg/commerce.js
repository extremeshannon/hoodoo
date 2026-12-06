(function () {
  function show(view) {
    view.innerHTML = "<h2>Store</h2><p class='mfg-muted'>The public storefront is not activated. Publishing a listing does not put it on the website, and live card payments stay off. Prices are calculated on the server. Adding a product to a cart does not reserve stock.</p>";
    var note = document.createElement("p");
    note.textContent = "Loading…";
    view.appendChild(note);
    window.HoodooApi.fetchJson("/mfg/commerce/catalog").then(function (data) {
      note.textContent = data.state === "not_activated" ? "Public catalog: not activated." : "Public catalog is on.";
    }).catch(function (err) {
      note.textContent = err.message;
    });
  }
  window.HoodooCommerce = { show: show };
})();