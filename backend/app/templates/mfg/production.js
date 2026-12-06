(function () {
  function show(view) {
    view.innerHTML = "<h2>Production</h2><p class='mfg-muted'>No shop work centers were created. A traveler does not approve a manufacturing release. Unknown labor cost stays unknown.</p><div id='prod-centers' role='status'>Loading…</div>";
    var host = view.querySelector("#prod-centers");
    window.HoodooApi.fetchJson("/mfg/production/centers").then(function (data) {
      if (!host.isConnected) return;
      host.textContent = data.centers.length ? data.centers.length + " work centers. None were seeded." : "Work centers: not configured.";
    }).catch(function (err) { if (host.isConnected) host.textContent = err.message; });
  }
  window.HoodooProduction = { show: show };
})();