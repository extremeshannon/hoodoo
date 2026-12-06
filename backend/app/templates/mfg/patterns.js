(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function fieldText(field) {
    if (!field || field.state !== "value" || field.value == null || field.value === "") return "Not configured";
    return String(field.value);
  }

  function show(view, api, setStatus, scope, scopeId) {
    var state = { view: "cards" };
    var detailHost;
    if (scope && scope.length > 20) {
      view.innerHTML = "<div id='pat-detail'>Loading pattern…</div>";
      detailHost = view.querySelector("#pat-detail");
      openPattern(scope);
      return;
    }
    view.innerHTML = "<h2>Patterns</h2><div class='mfg-row'><label>Search<input id='pat-q' type='search' /></label><label>Status<select id='pat-status'><option value=''>Any</option><option>draft</option><option>in_review</option><option>approved</option><option>superseded</option><option>archived</option></select></label><button type='button' id='pat-search'>Search</button><button type='button' id='pat-cards'>Cards</button><button type='button' id='pat-table'>Table</button><button type='button' id='pat-new'>New pattern</button></div><h3>LightBurn cut file</h3><p class='mfg-muted'>Category on a new pattern means garment, accessory, component, or fixture. It is not the cutter file. The list shows file versions pinned by a manufacturing release.</p><form id='lbrn-form' class='mfg-row'><label>Product<select id='lbrn-product' required></select></label><label>LightBurn file<input id='lbrn-file' type='file' accept='.lbrn,.lbrn2' required /></label><button type='submit'>Upload LightBurn file</button></form><div id='cut-list'>Loading released cut files…</div><div id='pat-body'>Loading patterns…</div>";
    var body = view.querySelector("#pat-body");
    var cuts = view.querySelector("#cut-list");
    var select = view.querySelector("#lbrn-product");
    function loadCuts() {
      if (!cuts.isConnected) return;
      api.fetchJson("/mfg/patterns/cut-files").then(function (data) {
        var host = cuts;
        if (!host.isConnected) return;
        var files = data.files || [];
        if (!files.length) {
          host.innerHTML = "<p class='mfg-muted'>No released cut files yet.</p>";
          return;
        }
        host.innerHTML = "<table class='mfg-table'><thead><tr><th>Product</th><th>Cut file</th></tr></thead><tbody>" + files.map(function (file) {
          return "<tr><td>" + esc(file.code) + " · " + esc(file.name) + "</td><td><button type='button' class='mfg-text-link' data-version='" + esc(file.version_id) + "'>" + esc(file.title) + "</button></td></tr>";
        }).join("") + "</tbody></table>";
        host.querySelectorAll("[data-version]").forEach(function (btn) {
          btn.addEventListener("click", function () {
            api.downloadManufacturingVersion(btn.getAttribute("data-version")).catch(function (err) { setStatus(err.message); });
          });
        });
      }).catch(function (err) { if (cuts.isConnected) cuts.textContent = err.message; });
    }
    loadCuts();
    api.fetchJson("/mfg/products").then(function (rows) {
      if (!select.isConnected) return;
      select.innerHTML = (rows || []).map(function (row) {
        return "<option value='" + row.id + "'>" + esc(row.code) + " · " + esc(row.name) + "</option>";
      }).join("") || "<option value=''>No products yet</option>";
    }).catch(function (err) { setStatus(err.message); });
    document.getElementById("lbrn-form").addEventListener("submit", function (event) {
      event.preventDefault();
      var productId = document.getElementById("lbrn-product").value;
      var file = document.getElementById("lbrn-file").files[0];
      if (!productId || !file) return;
      var data = new FormData();
      data.append("folder", "05 - Cutting/Cut Files");
      data.append("role", "lightburn");
      data.append("upload", file);
      api.fetchJson("/mfg/products/" + productId + "/files", { method: "POST", body: data }).then(function () {
        setStatus("LightBurn file saved in 05 - Cutting/Cut Files.");
        event.target.reset();
        loadCuts();
      }).catch(function (err) { setStatus(err.message); });
    });
    document.getElementById("pat-search").addEventListener("click", refresh);
    document.getElementById("pat-cards").addEventListener("click", function () { state.view = "cards"; refresh(); });
    document.getElementById("pat-table").addEventListener("click", function () { state.view = "table"; refresh(); });
    document.getElementById("pat-new").addEventListener("click", newPattern);
    refresh();

    function refresh() {
      var path = "/mfg/patterns?q=" + encodeURIComponent(document.getElementById("pat-q").value.trim());
      var status = document.getElementById("pat-status").value;
      if (status) path += "&status=" + encodeURIComponent(status);
      if (scope === "product" && scopeId) path += "&product_id=" + encodeURIComponent(scopeId);
      if (scope === "variant" && scopeId) path += "&variant_id=" + encodeURIComponent(scopeId);
      api.fetchJson(path).then(function (data) {
        renderList(data.patterns || []);
      }).catch(function (err) { if (body.isConnected) body.textContent = err.message; });
    }

    function renderList(rows) {
      if (!body.isConnected) return;
      if (!rows.length) {
        body.innerHTML = "<p class='mfg-muted'>No patterns yet. A product can have no pattern until one is created.</p>";
        return;
      }
      if (state.view === "table") {
        body.innerHTML = "<table class='mfg-table'><thead><tr><th>Code</th><th>Name</th><th>Type</th><th>Status</th><th>Working</th><th>Approved</th></tr></thead><tbody>" + rows.map(function (row) {
          return "<tr><td><button type='button' data-id='" + row.id + "'>" + esc(row.code) + "</button></td><td>" + esc(row.name) + "</td><td>" + esc(row.pattern_type) + "</td><td>" + esc(row.status) + "</td><td>" + esc(row.working_revision || "") + "</td><td>" + esc(row.approved_revision || "") + "</td></tr>";
        }).join("") + "</tbody></table>";
      } else {
        body.innerHTML = "<div class='mfg-cards'>" + rows.map(function (row) {
          return "<button type='button' class='mfg-card' data-id='" + row.id + "'><strong>" + esc(row.code) + "</strong>" + esc(row.name) + "<span class='mfg-muted'>" + esc(row.pattern_type) + " · " + esc(row.status) + "</span></button>";
        }).join("") + "</div>";
      }
      body.querySelectorAll("[data-id]").forEach(function (btn) {
        btn.addEventListener("click", function () { location.hash = "#patterns/" + btn.getAttribute("data-id"); });
      });
    }

    function newPattern() {
      api.fetchJson("/mfg/patterns/categories").then(function (categories) {
        if (!body.isConnected) return;
        body.innerHTML = "<h3>New pattern</h3><p class='mfg-muted'>Category is the kind of pattern. Leave it as None if you only need to store a LightBurn file.</p><form id='pat-form' class='mfg-row'><label>Code<input name='code' required /></label><label>Name<input name='name' required /></label><label>Type<select name='pattern_type'><option>master</option><option>graded</option><option>variant</option><option>reusable</option><option>template</option><option>fixture</option></select></label><label>Category<select name='category_id'><option value=''>None</option>" + categories.map(function (row) {
          return "<option value='" + row.id + "'>" + esc(row.name) + "</option>";
        }).join("") + "</select></label><label>Description<textarea name='description'></textarea></label><button type='submit'>Save pattern</button></form>";
        document.getElementById("pat-form").addEventListener("submit", function (event) {
          event.preventDefault();
          var data = Object.fromEntries(new FormData(event.target).entries());
          if (!data.category_id) delete data.category_id;
          api.fetchJson("/mfg/patterns", { method: "POST", body: JSON.stringify(data) }).then(function (row) {
            setStatus("Pattern saved. No measurements were assumed.");
            location.hash = "#patterns/" + row.id;
          }).catch(function (err) { setStatus(err.message); });
        });
      }).catch(function (err) { setStatus(err.message); });
    }

    function openPattern(id) {
      api.fetchJson("/mfg/patterns/" + id).then(function (row) {
        if (!detailHost.isConnected) return;
        detailHost.innerHTML = "<p><button type='button' id='pat-back'>All patterns</button></p><h2>" + esc(row.code) + " · " + esc(row.name) + "</h2><p class='mfg-muted'>" + esc(row.pattern_type) + " · " + esc(row.status) + " · working " + esc(row.working_revision || "none") + " · approved " + esc(row.approved_revision || "none") + "</p><p>" + esc(row.description || "") + "</p><h3>Pieces</h3><table class='mfg-table'><thead><tr><th>Code</th><th>Name</th><th>Cut qty</th><th>Seam allowance</th><th>Material</th><th>Status</th></tr></thead><tbody>" + (row.pieces || []).map(function (piece) {
          return "<tr><td>" + esc(piece.piece_code) + "</td><td>" + esc(piece.name) + "</td><td>" + esc(fieldText(piece.cut_quantity)) + "</td><td>" + esc(fieldText(piece.seam_allowance)) + "</td><td>" + esc(fieldText(piece.material_ref)) + "</td><td>" + esc(piece.approval_status) + "</td></tr>";
        }).join("") + "</tbody></table><form id='piece-form' class='mfg-row'><label>Piece code<input name='piece_code' required /></label><label>Name<input name='name' required /></label><button type='submit'>Add piece</button></form><h3>Revisions</h3><ul>" + (row.revisions || []).map(function (revision) {
          return "<li>Revision " + esc(revision.revision_number) + " · " + esc(revision.status) + (revision.status === "draft" || revision.status === "in_review" ? " <button type='button' data-approve='" + revision.id + "'>Approve</button>" : "") + "</li>";
        }).join("") + "</ul><button type='button' id='pat-draft'>Open new draft</button><h3>Files</h3><ul>" + (row.files || []).map(function (file) {
          return "<li>" + esc(file.role) + " · " + esc(file.filename || "linked file") + " · revision " + esc(file.revision_number) + " · folder " + esc(file.suggested_folder) + "</li>";
        }).join("") + "</ul><p class='mfg-muted'>Attaching a file does not approve the pattern. Suggested folders are inside the product template and existing Dropbox files are not moved.</p><h3>Grading</h3><ul>" + (row.gradings || []).map(function (item) {
          return "<li>" + esc(item.status) + " · " + esc(item.size_range || "Size range not configured") + "</li>";
        }).join("") + "</ul><form id='grade-form' class='mfg-row'><label>Size range<input name='size_range' placeholder='Leave blank if this pattern is not graded' /></label><button type='submit'>Add grading record</button></form><h3>History</h3><ul>" + (row.audit || []).map(function (item) {
          return "<li>" + esc(item.created_at) + " · " + esc(item.action) + "</li>";
        }).join("") + "</ul>";
        document.getElementById("pat-back").addEventListener("click", function () { location.hash = "#patterns"; });
        document.getElementById("piece-form").addEventListener("submit", function (event) {
          event.preventDefault();
          var data = Object.fromEntries(new FormData(event.target).entries());
          api.fetchJson("/mfg/patterns/" + id + "/pieces", { method: "POST", body: JSON.stringify(data) }).then(function () {
            setStatus("Piece added. Unset measurements stay not configured.");
            openPattern(id);
          }).catch(function (err) { setStatus(err.message); });
        });
        document.getElementById("pat-draft").addEventListener("click", function () {
          api.fetchJson("/mfg/patterns/" + id + "/drafts", { method: "POST" }).then(function () { openPattern(id); }).catch(function (err) { setStatus(err.message); });
        });
        view.querySelectorAll("[data-approve]").forEach(function (btn) {
          btn.addEventListener("click", function () {
            api.fetchJson("/mfg/patterns/" + id + "/revisions/" + btn.getAttribute("data-approve"), { method: "POST", body: JSON.stringify({ status: "approved" }) }).then(function () {
              setStatus("Revision approved. The approved files stay pinned.");
              openPattern(id);
            }).catch(function (err) { setStatus(err.message); });
          });
        });
        document.getElementById("grade-form").addEventListener("submit", function (event) {
          event.preventDefault();
          var data = Object.fromEntries(new FormData(event.target).entries());
          api.fetchJson("/mfg/patterns/" + id + "/gradings", { method: "POST", body: JSON.stringify(data) }).then(function () { openPattern(id); }).catch(function (err) { setStatus(err.message); });
        });
      }).catch(function (err) { if (detailHost.isConnected) detailHost.textContent = err.message; });
    }
  }

  window.HoodooPatterns = { show: show };
})();
