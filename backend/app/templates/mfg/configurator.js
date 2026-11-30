(function () {
  function show(view) {
    view.innerHTML = "<h2>Configurator</h2><p class='mfg-muted'>The existing shop configurator is unchanged. No GLB models were added. Public publishing stays off until it is authorized separately. A saved design does not consume inventory, and a 3D preview is not production approval.</p><p class='mfg-muted'>If a browser cannot use WebGL, the shop keeps the existing photo and option panel.</p>";
  }
  window.HoodooConfigurator = { show: show };
})();