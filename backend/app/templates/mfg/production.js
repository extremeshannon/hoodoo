(function () {
  function show(view) {
    view.innerHTML = "<h2>Production</h2><p class='mfg-muted'>No shop work centers were created. A traveler does not approve a manufacturing release. Unknown labor cost stays unknown.</p><div id='prod-centers'></div>";
    window.HoodooApi.fetchJson("/mfg/production/centers").then(function (data) {
      var host = document.getElementById("prod-centers");
      host.textContent = data.centers.length ? data.centers.length + " work centers. None were seeded." : "Work centers: not configured.";
    }).catch(function (err) { view.insertAdjacentHTML("beforeend", "<p>" + err.message + "</p>"); });
  }
  window.HoodooProduction = { show: show };
})();