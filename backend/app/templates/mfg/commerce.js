(function () {
  function show(view) {
    view.innerHTML = "<h2>Store</h2><p class='mfg-muted'>The public storefront is not activated. Publishing a listing does not put it on the website, and live card payments stay off. Prices are calculated on the server. Adding a product to a cart does not reserve stock.</p>";
    window.HoodooApi.fetchJson("/mfg/commerce/catalog").then(function (data) {
      var note = document.createElement("p");
      note.textContent = data.state === "not_activated" ? "Public catalog: not activated." : "Public catalog is on.";
      view.appendChild(note);
    }).catch(function (err) {
      var note = document.createElement("p");
      note.textContent = err.message;
      view.appendChild(note);
    });
  }
  window.HoodooCommerce = { show: show };
})();