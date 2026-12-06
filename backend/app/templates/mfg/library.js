(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function materials(view, api, setStatus) {
    view.innerHTML = "<h2>Materials</h2><p class='mfg-muted'>This catalog does not purchase material or change shop inventory. Blank measurements stay unset.</p><div class='mfg-row'><label>Search<input id='mat-q' type='search' /></label><button type='button' id='mat-search'>Search</button><button type='button' id='mat-new'>New material</button></div><div id='mat-body'>Loading…</div>";
    var matBody = view.querySelector("#mat-body");
    var search = view.querySelector("#mat-q");
    document.getElementById("mat-search").addEventListener("click", load);
    document.getElementById("mat-new").addEventListener("click", form);
    load();

    function load() {
      if (!matBody.isConnected) return;
      var body = matBody;
      api.fetchJson("/mfg/library/materials?q=" + encodeURIComponent(search.value.trim())).then(function (data) {
        if (!body.isConnected) return;
        var rows = data.materials || [];
        if (!rows.length) {
          body.innerHTML = "<p class='mfg-muted'>No materials yet.</p>";
          return;
        }
        body.innerHTML = rows.map(function (row) {
          var fabric = row.category_code === "fabric";
          var tape = row.category_code === "webbing" || row.category_code === "binding";
          var variants = (row.variants || []).map(function (item) {
            var bits = [esc(item.code)];
            bits.push(item.color ? esc(item.color) : "color not set");
            if (fabric) bits.push(item.denier ? esc(item.denier) + " denier" : "denier not set");
            if (item.width) bits.push(esc(item.width) + " " + esc(item.width_unit || ""));
            else if (tape) bits.push("width not set");
            if (item.purchase_cost) bits.push("$" + esc(item.purchase_cost));
            else if (fabric) bits.push("purchase cost not set");
            if (item.supplier) bits.push(esc(item.supplier));
            else if (fabric) bits.push("supplier not set");
            if (item.buyer_part_number) bits.push("buyer " + esc(item.buyer_part_number));
            else if (fabric) bits.push("buyer part number not set");
            return "<li>" + bits.join(" · ") + "</li>";
          }).join("");
          var fabricFields = fabric ? "<label>Denier<input name='denier' inputmode='numeric' /></label>" : "";
          var tapeFields = tape ? "<label>Width<input name='width' inputmode='decimal' /></label><label>Width unit<input name='width_unit' value='in' /></label>" : "";
          return "<section><h3>" + esc(row.code) + " · " + esc(row.name) + "</h3><p class='mfg-muted'>" + esc(row.category) + (row.description ? " · " + esc(row.description) : "") + "</p><ul>" + (variants || "<li>No variants yet.</li>") + "</ul><form class='mfg-row var-form' data-id='" + row.id + "'><label>Variant code<input name='code' required /></label><label>Color<input name='color' /></label>" + fabricFields + tapeFields + "<label>Purchase cost<input name='purchase_cost' inputmode='decimal' /></label><label>Supplier<input name='supplier' /></label><label>Buyer part number<input name='buyer_part_number' /></label><button type='submit'>Add variant</button></form></section>";
        }).join("");
        body.querySelectorAll(".var-form").forEach(function (item) {
          item.addEventListener("submit", function (event) {
            event.preventDefault();
            var data = Object.fromEntries(new FormData(item).entries());
            api.fetchJson("/mfg/library/materials/" + item.getAttribute("data-id") + "/variants", { method: "POST", body: JSON.stringify(data) }).then(function () {
              setStatus(data.width ? "Variant saved." : "Variant saved. Width was left unset.");
              load();
            }).catch(function (err) { setStatus(err.message); });
          });
        });
      }).catch(function (err) { if (body.isConnected) body.textContent = err.message; });
    }

    function form() {
      api.fetchJson("/mfg/library/materials").then(function (data) {
        var body = matBody;
        if (!body.isConnected) return;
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
      }).catch(function (err) { if (matBody.isConnected) matBody.textContent = err.message; });
    }
  }

  function sizeText(item) {
    var names = { tex: "Tex", wt: "wt", denier: "denier", commercial: "commercial", ticket: "ticket", other: "other" };
    return (names[item.size_system] || item.size_system) + " " + item.size_label;
  }

  function threads(view, api, setStatus) {
    view.innerHTML = "<h2>Thread</h2><p class='mfg-muted'>Color numbers are stored exactly as the manufacturer prints them. A new thread is saved as Tex 70 unless you change the size.</p><div class='mfg-row'><label>Search<input id='thr-q' type='search' /></label><button type='button' id='thr-search'>Search</button></div><form id='thr-add' class='mfg-row'><label>Maker code<input name='manufacturer_code' required /></label><label>Maker name<input name='manufacturer_name' required /></label><label>Line<input name='line' required /></label><label>Use<select name='thread_use'><option value='sewing'>Sewing</option><option value='embroidery'>Embroidery</option><option value='both'>Sewing and embroidery</option></select></label><label>Color number<input name='color_number' required /></label><label>Color name<input name='color_name' required /></label><label>Size system<select name='size_system'><option value='tex' selected>Tex</option><option value='wt'>wt</option><option value='denier'>denier</option><option value='ticket'>ticket</option><option value='commercial'>commercial</option></select></label><label>Size<input name='size_label' value='70' required /></label><button type='submit'>Add thread</button></form><div id='thr-body'>Loading…</div>";
    var thrBody = view.querySelector("#thr-body");
    var search = view.querySelector("#thr-q");
    document.getElementById("thr-search").addEventListener("click", load);
    document.getElementById("thr-add").addEventListener("submit", function (event) {
      event.preventDefault();
      var data = Object.fromEntries(new FormData(event.target).entries());
      api.fetchJson("/mfg/library/threads", { method: "POST", body: JSON.stringify(data) }).then(function (row) {
        if (!thrBody.isConnected) return;
        setStatus("Thread saved at " + sizeText(row) + ".");
        event.target.reset();
        document.querySelector("#thr-add [name='size_label']").value = "70";
        document.querySelector("#thr-add [name='size_system']").value = "tex";
        load();
      }).catch(function (err) { setStatus(err.message); });
    });
    load();

    function load() {
      if (!thrBody.isConnected) return;
      var body = thrBody;
      api.fetchJson("/mfg/library/threads?q=" + encodeURIComponent(search.value.trim())).then(function (data) {
        if (!body.isConnected) return;
        var rows = data.threads || [];
        if (!rows.length) {
          body.innerHTML = "<p class='mfg-muted'>No thread colors yet.</p>";
          return;
        }
        body.innerHTML = "<table class='mfg-table'><thead><tr><th>Maker</th><th>Number</th><th>Name</th><th>Use</th><th>Sizes</th></tr></thead><tbody>" + rows.map(function (row) {
          var sizes = (row.variants || []).map(sizeText).join(", ");
          return "<tr><td>" + esc(row.manufacturer) + "</td><td>" + esc(row.number) + "</td><td>" + esc(row.color_name) + "</td><td>" + esc(row.thread_use) + "</td><td>" + esc(sizes || "Not configured") + "</td></tr>";
        }).join("") + "</tbody></table>";
      }).catch(function (err) { if (thrBody.isConnected) thrBody.textContent = err.message; });
    }
  }

  window.HoodooLibrary = { materials: materials, threads: threads };
})();
