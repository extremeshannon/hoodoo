(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function materials(view, api, setStatus) {
    view.innerHTML = "<h2>Materials</h2><p class='mfg-muted'>This catalog does not purchase material or change shop inventory. Blank measurements stay unset.</p><div class='mfg-row'><label>Search<input id='mat-q' type='search' /></label><button type='button' id='mat-search'>Search</button><button type='button' id='mat-new'>New material</button></div><div id='mat-body'></div>";
    document.getElementById("mat-search").addEventListener("click", load);
    document.getElementById("mat-new").addEventListener("click", form);
    load();

    function load() {
      api.fetchJson("/mfg/library/materials?q=" + encodeURIComponent(document.getElementById("mat-q").value.trim())).then(function (data) {
        var body = document.getElementById("mat-body");
        var rows = data.materials || [];
        if (!rows.length) {
          body.innerHTML = "<p class='mfg-muted'>No materials yet.</p>";
          return;
        }
        body.innerHTML = rows.map(function (row) {
          var fabric = row.category_code === "fabric";
          var variants = (row.variants || []).map(function (item) {
            var bits = [esc(item.code)];
            bits.push(item.color ? esc(item.color) : "color not set");
            if (fabric) bits.push(item.denier ? esc(item.denier) + " denier" : "denier not set");
            if (item.width) bits.push(esc(item.width) + " " + esc(item.width_unit || ""));
            bits.push(item.purchase_cost ? "$" + esc(item.purchase_cost) : "purchase cost not set");
            bits.push(item.supplier ? esc(item.supplier) : "supplier not set");
            bits.push(item.buyer_part_number ? "buyer " + esc(item.buyer_part_number) : "buyer part number not set");
            return "<li>" + bits.join(" · ") + "</li>";
          }).join("");
          var fabricFields = fabric ? "<label>Denier<input name='denier' inputmode='numeric' /></label>" : "";
          return "<section><h3>" + esc(row.code) + " · " + esc(row.name) + "</h3><p class='mfg-muted'>" + esc(row.category) + "</p><ul>" + (variants || "<li>No variants yet.</li>") + "</ul><form class='mfg-row var-form' data-id='" + row.id + "'><label>Variant code<input name='code' required /></label><label>Color<input name='color' /></label>" + fabricFields + "<label>Purchase cost<input name='purchase_cost' inputmode='decimal' /></label><label>Supplier<input name='supplier' /></label><label>Buyer part number<input name='buyer_part_number' /></label><button type='submit'>Add variant</button></form></section>";
        }).join("");
        body.querySelectorAll(".var-form").forEach(function (item) {
          item.addEventListener("submit", function (event) {
            event.preventDefault();
            var data = Object.fromEntries(new FormData(item).entries());
            api.fetchJson("/mfg/library/materials/" + item.getAttribute("data-id") + "/variants", { method: "POST", body: JSON.stringify(data) }).then(function () {
              setStatus("Variant saved. Width was left unset.");
              load();
            }).catch(function (err) { setStatus(err.message); });
          });
        });
      }).catch(function (err) { setStatus(err.message); });
    }

    function form() {
      api.fetchJson("/mfg/library/materials").then(function (data) {
        var body = document.getElementById("mat-body");
        body.innerHTML = "<form id='mat-form' class='mfg-row'><label>Category<select name='category_id'>" + (data.categories || []).map(function (row) {
          return "<option value='" + row.id + "'>" + esc(row.name) + "</option>";
        }).join("") + "</select></label><label>Code<input name='code' required /></label><label>Name<input name='name' required /></label><button type='submit'>Save material</button></form>";
        document.getElementById("mat-form").addEventListener("submit", function (event) {
          event.preventDefault();
          var payload = Object.fromEntries(new FormData(event.target).entries());
          api.fetchJson("/mfg/library/materials", { method: "POST", body: JSON.stringify(payload) }).then(function () {
            setStatus("Material saved.");
            load();
          }).catch(function (err) { setStatus(err.message); });
        });
      }).catch(function (err) { setStatus(err.message); });
    }
  }

  function threads(view, api, setStatus) {
    view.innerHTML = "<h2>Thread</h2><p class='mfg-muted'>Color numbers are stored exactly as the manufacturer prints them. A substitution is not approved until you approve it.</p><div class='mfg-row'><label>Search<input id='thr-q' type='search' /></label><button type='button' id='thr-search'>Search</button></div><form id='thr-maker' class='mfg-row'><label>Maker code<input name='code' required /></label><label>Maker name<input name='name' required /></label><button type='submit'>Add manufacturer</button></form><div id='thr-body'></div>";
    document.getElementById("thr-search").addEventListener("click", load);
    document.getElementById("thr-maker").addEventListener("submit", function (event) {
      event.preventDefault();
      var data = Object.fromEntries(new FormData(event.target).entries());
      api.fetchJson("/mfg/library/threads/manufacturers", { method: "POST", body: JSON.stringify(data) }).then(function (maker) {
        var line = window.prompt("Thread line name");
        if (!line) return;
        return api.fetchJson("/mfg/library/threads/lines", { method: "POST", body: JSON.stringify({ manufacturer_id: maker.id, name: line, thread_use: "both" }) });
      }).then(function () {
        setStatus("Manufacturer saved.");
        load();
      }).catch(function (err) { setStatus(err.message); });
    });
    load();

    function load() {
      api.fetchJson("/mfg/library/threads?q=" + encodeURIComponent(document.getElementById("thr-q").value.trim())).then(function (data) {
        var body = document.getElementById("thr-body");
        var rows = data.threads || [];
        if (!rows.length) {
          body.innerHTML = "<p class='mfg-muted'>No thread colors yet.</p>";
          return;
        }
        body.innerHTML = "<table class='mfg-table'><thead><tr><th>Maker</th><th>Number</th><th>Name</th><th>Use</th><th>Sizes</th></tr></thead><tbody>" + rows.map(function (row) {
          var sizes = (row.variants || []).map(function (item) { return item.size_system + " " + item.size_label; }).join(", ");
          return "<tr><td>" + esc(row.manufacturer) + "</td><td>" + esc(row.number) + "</td><td>" + esc(row.color_name) + "</td><td>" + esc(row.thread_use) + "</td><td>" + esc(sizes || "Not configured") + "</td></tr>";
        }).join("") + "</tbody></table>";
      }).catch(function (err) { setStatus(err.message); });
    }
  }

  window.HoodooLibrary = { materials: materials, threads: threads };
})();
