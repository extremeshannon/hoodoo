(function () {
  function show(view) {
    view.innerHTML = "<h2>Shop floor</h2><p class='mfg-muted'>Scan a code or type it. A code does not sign anyone in. No printer model is assumed. Labels can be printed as PDF or downloaded as ZPL.</p><label>Code<input id='floor-code' inputmode='text' autocomplete='off' style='font-size:1.25rem;padding:0.6rem;width:100%'></label><p><button type='button' id='floor-go' style='font-size:1.1rem;padding:0.7rem 1rem'>Look up</button></p><div id='floor-result'></div>";
    document.getElementById("floor-code").addEventListener("keydown", function (event) {
      if (event.key === "Enter") document.getElementById("floor-go").click();
    });
    document.getElementById("floor-go").addEventListener("click", function () {
      var code = document.getElementById("floor-code").value.trim();
      window.HoodooApi.fetchJson("/mfg/scan?code=" + encodeURIComponent(code)).then(function (data) {
        document.getElementById("floor-result").textContent = data.label + " · " + data.record_type;
      }).catch(function (err) {
        document.getElementById("floor-result").textContent = err.message;
      });
    });
  }
  window.HoodooFloor = { show: show };
})();