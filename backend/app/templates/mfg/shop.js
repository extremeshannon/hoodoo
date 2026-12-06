(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function show(view, api, setStatus) {
    view.innerHTML = "<h2>Shop intake</h2><p class='mfg-muted'>Preview a location plan before anything is saved. A location is not inventoried just because it exists. Opening stock posts only after you confirm it.</p><div id='shop-summary'></div><h3>Location plan</h3><form id='shop-plan' class='mfg-row'><label>Prefix<input name='prefix' required /></label><label>Name<input name='name' /></label><label>Kind<select name='kind'><option>rack</option><option>cabinet</option><option>room</option></select></label><label>Shelves<input name='shelves' type='number' value='0' min='0' /></label><label>Bins per shelf<input name='bins_per_shelf' type='number' value='0' min='0' /></label><label>Drawers<input name='drawers' type='number' value='0' min='0' /></label><button type='submit'>Preview</button><button type='button' id='shop-save'>Save preview</button></form><pre id='shop-preview' class='mfg-muted'></pre><h3>Opening intake</h3><form id='shop-intake' class='mfg-row'><label>Location code<input name='location_code' required /></label><label>Item code<input name='item_code' required /></label><label>Name<input name='name' /></label><label>Quantity<input name='quantity' required /></label><button type='button' id='shop-review'>Review</button><button type='submit'>Confirm posting</button></form><p id='shop-intake-result' class='mfg-muted'></p><p class='mfg-links'><a href='/api/mfg/shop/templates/locations'>Location template</a><a href='/api/mfg/shop/templates/thread'>Thread template</a><a href='/api/mfg/shop/templates/rolls'>Roll template</a><a href='/api/mfg/shop/templates/opening'>Opening inventory template</a></p>";
    var plan = null;
    var host = view.querySelector("#shop-summary");
    var preview = view.querySelector("#shop-preview");
    var result = view.querySelector("#shop-intake-result");
    api.fetchJson("/mfg/shop/summary").then(function (data) {
      if (!host.isConnected) return;
      host.textContent = data.locations + " locations, " + data.locations_inventoried + " marked inventoried, " + data.rolls + " rolls, " + data.draft_materials + " draft materials.";
    }).catch(function (err) { if (host.isConnected) setStatus(err.message); });
    document.getElementById("shop-plan").addEventListener("submit", function (event) {
      event.preventDefault();
      var form = event.target;
      plan = { prefix: form.prefix.value, name: form.name.value, kind: form.kind.value, shelves: Number(form.shelves.value), bins_per_shelf: Number(form.bins_per_shelf.value), drawers: Number(form.drawers.value) };
      api.fetchJson("/mfg/shop/locations/preview", { method: "POST", body: JSON.stringify(plan) }).then(function (data) {
        preview.textContent = data.locations.map(function (row) { return row.code + (row.duplicate ? " already exists" : ""); }).join("\n");
      }).catch(function (err) { if (host.isConnected) setStatus(err.message); });
    });
    document.getElementById("shop-save").addEventListener("click", function () {
      if (!plan) { setStatus("Preview the locations first."); return; }
      api.fetchJson("/mfg/shop/locations", { method: "POST", body: JSON.stringify(Object.assign({ confirm: true }, plan)) }).then(function () {
        setStatus("Locations saved. They are not marked inventoried.");
      }).catch(function (err) { if (host.isConnected) setStatus(err.message); });
    });
    document.getElementById("shop-review").addEventListener("click", function () {
      var form = document.getElementById("shop-intake");
      api.fetchJson("/mfg/shop/intake", { method: "POST", body: JSON.stringify({ location_code: form.location_code.value, item_code: form.item_code.value, name: form.name.value, quantity: form.quantity.value, confirm: false }) }).then(function (data) {
        result.textContent = "Not posted. " + data.item_code + " · " + data.quantity;
      }).catch(function (err) { if (host.isConnected) setStatus(err.message); });
    });
    document.getElementById("shop-intake").addEventListener("submit", function (event) {
      event.preventDefault();
      var form = event.target;
      api.fetchJson("/mfg/shop/intake", { method: "POST", body: JSON.stringify({ location_code: form.location_code.value, item_code: form.item_code.value, name: form.name.value, quantity: form.quantity.value, idempotency_key: form.location_code.value + ":" + form.item_code.value + ":" + form.quantity.value, confirm: true }) }).then(function (data) {
        result.textContent = "Posted. On hand " + data.on_hand + (data.duplicate ? " · duplicate ignored" : "");
      }).catch(function (err) { if (host.isConnected) setStatus(err.message); });
    });
  }

  window.HoodooShop = { show: show };
})();
