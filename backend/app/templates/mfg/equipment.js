(function () {
  function show(view, api, setStatus) {
    view.innerHTML = "<h2>Equipment</h2><p class='mfg-muted'>No machine specifications are invented. A maintenance interval does not mark a machine safe. Instructions are revision controlled.</p><p class='mfg-muted'>Open a record from the API-backed equipment list once machines are entered. None are preloaded.</p>";
    api.fetchJson("/mfg/summary").catch(function (err) { setStatus(err.message); });
  }
  window.HoodooEquipment = { show: show };
})();