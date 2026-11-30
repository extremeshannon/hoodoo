(function () {
  function show(view) {
    view.innerHTML = "<h2>Costing</h2><p class='mfg-muted'>A missing material or labor cost stays unknown. This screen does not change shop prices. Markup and gross margin are calculated separately when a cost snapshot exists.</p>";
  }
  window.HoodooCosting = { show: show };
})();