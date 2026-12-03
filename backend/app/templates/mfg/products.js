(function () {
  var TABS = [
    ["overview", "Overview"],
    ["development", "Development Status"],
    ["variants", "Variants"],
    ["patterns", "Patterns"],
    ["cutting", "Cut files"],
    ["clo3d", "CLO3D"],
    ["artwork", "Artwork"],
    ["embroidery", "Embroidery"],
    ["screen", "Screen Printing"],
    ["dyesub", "Dye Sublimation"],
    ["laser", "Laser & Embossing"],
    ["materials", "Materials"],
    ["instructions", "Instructions"],
    ["equipment", "Equipment"],
    ["bom", "Bill of Materials"],
    ["costing", "Costing"],
    ["inventory", "Inventory"],
    ["store", "Online Store"],
    ["quality", "Quality Control"],
    ["packaging", "Packaging"],
    ["revisions", "Revisions"],
    ["tasks", "Tasks"],
    ["files", "Files"],
    ["history", "History"]
  ];
  var LIFECYCLES = [
    ["concept", "Concept"],
    ["design", "Design and Development"],
    ["prototyping", "Prototyping"],
    ["testing", "Testing and Validation"],
    ["pre_production", "Pre-production"],
    ["approved_for_production", "Approved for Production"],
    ["ready_for_sale", "Ready for Sale"],
    ["active_production", "Active Production"],
    ["discontinued", "Discontinued"]
  ];
  var FILE_TABS = {
    patterns: ["04 - Patterns/Master Patterns", "pattern"],
    cutting: ["05 - Cutting/Cut Files", "lightburn"],
    clo3d: ["03 - CLO3D/Project Files", "clo3d"],
    artwork: ["02 - Artwork & Branding/Original Artwork", "artwork"],
    embroidery: ["06 - Embroidery/Machine Production Files", "embroidery"],
    screen: ["07 - Screen Printing/Separations", "screen"],
    dyesub: ["08 - Dye Sublimation/Print Files", "dyesub"],
    laser: ["09 - Embossing & Engraving/Machine Production Files", "emboss"],
    materials: ["10 - Materials & Components/Fabric", "material"],
    instructions: ["11 - Manufacturing Instructions", "instruction"],
    equipment: ["13 - Equipment & Settings", "equipment"],
    quality: ["14 - Quality Control", "quality"],
    packaging: ["15 - Packaging", "packaging"],
    files: ["01 - Product Specifications", "specification"]
  };
  var PLANNED_TABS = {
    bom: "Bills of materials are planned. A reserved component relationship exists and is not a working BOM.",
    costing: "Costing is planned. The costing folder stays restricted and no costs are calculated here.",
    inventory: "Manufacturing inventory is planned. Shop stock is not changed from this screen."
  };

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function metricText(metric) {
    if (!metric) return "Not configured";
    if (metric.state === "module_not_implemented") return "Module not implemented";
    if (metric.state === "not_configured") return "Not configured";
    if (metric.label === "Retail price" && Array.isArray(metric.value)) {
      return metric.value.map(function (item) { return item.base_price; }).join(", ");
    }
    return String(metric.value);
  }

  function progressText(value) {
    return value == null ? "Not configured" : value + "%";
  }

  function show(view, api, setStatus, productId, canApprove) {
    var state = { tab: "overview", product: null, view: "cards", categories: [], development: null, catalogStage: "production", fileStage: "production", subjectRole: "", hideEmpty: false };
    view.innerHTML = "<div id='prod-tools'><div class='mfg-page-head'><div><h2 id='prod-title'>Products</h2><p class='mfg-sub'>Manufacturing products, files, revisions and production readiness</p></div><div class='mfg-page-actions'><button type='button' class='mfg-primary' id='prod-new'>+ New product</button><details class='mfg-import'><summary>Import</summary><div><button type='button' id='prod-folders'>Folder preview</button><button type='button' id='prod-assignments'>Checklist preview</button><button type='button' id='prod-categories'>Categories</button></div></details></div></div><div id='prod-summary' hidden></div><div id='prod-stage-tabs'></div><div class='mfg-filters'><input id='prod-q' type='search' placeholder='Search products by name, code, or category...' /><select id='prod-cat'><option value=''>All categories</option></select><select id='prod-sort'><option value='name'>Name (A–Z)</option><option value='progress'>Progress</option><option value='updated'>Last updated</option><option value='outstanding'>Outstanding work</option></select><div class='mfg-view-toggle'><button type='button' id='prod-cards' aria-pressed='true' aria-label='Cards'>▦</button><button type='button' id='prod-table' aria-pressed='false' aria-label='Table'>☰</button></div></div><select id='prod-life' hidden><option value=''>Any stage</option><option value='concept'>Concept</option><option value='design'>Design and Development</option><option value='prototyping'>Prototyping</option><option value='testing'>Testing and Validation</option><option value='pre_production'>Pre-production</option><option value='approved_for_production'>Approved for Production</option><option value='ready_for_sale'>Ready for Sale</option><option value='active_production'>Active Production</option><option value='discontinued'>Discontinued</option></select><select id='prod-status' hidden><option value=''>Open</option><option value='active'>Active</option><option value='inactive'>Inactive</option><option value='archived'>Archived</option></select><button type='button' id='prod-search' hidden>Search</button><button type='button' id='prod-blocked' hidden>Blocked</button></div><div id='prod-body'></div>";
    var tools = view.firstElementChild;
    var catalogRequest = 0;

    function showLoadError(host, message, retry) {
      if (!host || !host.isConnected) return;
      host.innerHTML = "<p role='alert'>" + esc(message) + "</p><button type='button'>Retry</button>";
      host.querySelector("button").addEventListener("click", retry);
    }

    document.getElementById("prod-search").addEventListener("click", function () { state.blocked = false; refresh(); });
    document.getElementById("prod-q").addEventListener("change", function () { state.blocked = false; refresh(); });
    document.getElementById("prod-sort").addEventListener("change", refresh);
    document.getElementById("prod-cat").addEventListener("change", refresh);
    document.getElementById("prod-new").addEventListener("click", newProduct);
    document.getElementById("prod-categories").addEventListener("click", showCategories);
    document.getElementById("prod-cards").addEventListener("click", function () { state.view = "cards"; refresh(); });
    document.getElementById("prod-table").addEventListener("click", function () { state.view = "table"; refresh(); });
    document.getElementById("prod-blocked").addEventListener("click", function () { state.blocked = true; refresh(); });
    document.getElementById("prod-assignments").addEventListener("click", showAssignments);
    document.getElementById("prod-folders").addEventListener("click", showFolderPlan);
    if (productId && productId !== "production" && productId !== "inwork" && productId !== "archive") openProduct(productId, true);
    else {
      state.catalogStage = productId === "inwork" || productId === "archive" ? productId : "production";
      refresh();
    }

    function listChrome(show) {
      var title = document.getElementById("prod-title");
      var tools = document.getElementById("prod-tools");
      if (title) title.hidden = !show;
      if (tools) tools.hidden = !show;
    }

    function refresh() {
      listChrome(true);
      var bits = (location.hash || "").replace(/^#/, "").split("/");
      var catalogHash = !bits[1] || bits[1] === "production" || bits[1] === "inwork" || bits[1] === "archive";
      if (bits[0] === "products" && bits[1] && !catalogHash) {
        location.hash = "#products/" + (state.catalogStage || "production");
        return;
      }
      state.catalogStage = bits[1] === "inwork" || bits[1] === "archive" ? bits[1] : "production";
      var q = document.getElementById("prod-q").value.trim();
      var status = document.getElementById("prod-status").value;
      var life = document.getElementById("prod-life").value;
      var sort = document.getElementById("prod-sort").value;
      var organization = state.catalogStage === "inwork" ? "in_work" : state.catalogStage;
      var category = document.getElementById("prod-cat").value;
      var path = "/mfg/products/dashboard?sort=" + encodeURIComponent(sort) + "&include_archived=" + (status === "archived" ? "true" : "false") + "&organization=" + encodeURIComponent(organization);
      if (q) path += "&q=" + encodeURIComponent(q);
      if (status) path += "&status=" + encodeURIComponent(status);
      if (life) path += "&lifecycle=" + encodeURIComponent(life);
      if (category) path += "&category_id=" + encodeURIComponent(category);
      if (state.blocked) path += "&blocked=true";
      if (!state.categories.length) {
        api.fetchJson("/mfg/products/categories").then(function (rows) {
          state.categories = rows || [];
          var sel = document.getElementById("prod-cat");
          if (!tools.isConnected || !sel || sel.options.length > 1) return;
          state.categories.forEach(function (row) {
            var opt = document.createElement("option");
            opt.value = row.id;
            opt.textContent = row.name;
            sel.appendChild(opt);
          });
        }).catch(function () {});
      }
      var request = ++catalogRequest;
      var host = document.getElementById("prod-body");
      renderCatalogTabs({});
      host.textContent = "Loading products…";
      api.fetchJson(path).then(function (data) {
        if (!tools.isConnected || request !== catalogRequest) return;
        if (!data || !Array.isArray(data.products)) throw new Error("Unexpected catalog response.");
        renderDashboard(data);
      }).catch(function (err) {
        if (request === catalogRequest) showLoadError(host, "Could not load products. " + err.message, refresh);
      });
    }

    function stageWord(value) {
      return ({ production: "Production", in_work: "In work", archive: "Archive" })[value] || "Not assigned";
    }

    function lifeClass(label) {
      var text = (label || "").toLowerCase();
      if (text.indexOf("concept") === 0 || text.indexOf("design") === 0 || text.indexOf("prototyp") === 0) return "mfg-life";
      return "mfg-life is-on";
    }

    function renderCatalogTabs(stages) {
      var tabsHost = document.getElementById("prod-stage-tabs");
      var current = state.catalogStage === "inwork" ? "inwork" : state.catalogStage;
      var tabs = [["production", "Production", stages.production ?? "…"], ["inwork", "In work", stages.in_work ?? "…"], ["archive", "Archive", stages.archive ?? "…"]];
      if (tabsHost) {
        tabsHost.innerHTML = "<div class='mfg-stage-tabs'>" + tabs.map(function (tab) {
          return "<button type='button' data-catalog='" + tab[0] + "'" + (tab[0] === current ? " aria-current='true'" : "") + ">" + tab[1] + "  " + esc(tab[2]) + "</button>";
        }).join("") + "</div>";
        tabsHost.querySelectorAll("[data-catalog]").forEach(function (btn) {
          btn.addEventListener("click", function () { location.hash = "#products/" + btn.getAttribute("data-catalog"); });
        });
      }
    }

    function renderDashboard(data) {
      state.product = null;
      renderCatalogTabs(data.stage_counts || {});
      var current = state.catalogStage;
      var body = document.getElementById("prod-body");
      var rows = data.products || [];
      var unassigned = current === "production" ? (data.unassigned_products || []) : [];
      var word = stageWord(current === "inwork" ? "in_work" : current);
      var extra = "";
      if (unassigned.length) {
        extra = "<details class='mfg-fold'" + (rows.length ? "" : " open") + "><summary>" + esc(unassigned.length) + " products are not assigned</summary><p class='mfg-sub'>These stay out of Production until a stage is chosen. Choosing a stage does not approve a revision.</p>" + catalogRows(unassigned) + "</details>";
      }
      body.innerHTML = "<p class='mfg-sub'>" + esc(rows.length) + (rows.length === 1 ? " product" : " products") + " in " + esc(word) + "</p>" + (state.view === "table" ? catalogTable(rows) : catalogRows(rows)) + extra;
      document.getElementById("prod-cards").setAttribute("aria-pressed", state.view === "table" ? "false" : "true");
      document.getElementById("prod-table").setAttribute("aria-pressed", state.view === "table" ? "true" : "false");
      body.querySelectorAll("[data-open]").forEach(function (btn) {
        btn.addEventListener("click", function () { location.hash = "#products/" + btn.getAttribute("data-open"); });
      });
    }

    function catalogRows(rows) {
      if (!rows.length) return "<p class='mfg-sub'>No products in this stage.</p>";
      return rows.map(function (row) {
        var files = row.file_count == null ? "" : (row.file_count === 1 ? "1 file" : row.file_count + " files");
        var working = row.working_revision == null ? "None" : row.working_revision + (row.approved_revision == null ? " (draft)" : "");
        return "<button type='button' class='mfg-catalog-row' data-open='" + row.id + "'><span class='mfg-thumb' aria-hidden='true'>▣</span><span><strong>" + esc(row.name) + "</strong><span class='mfg-kicker'>" + esc(row.code || "") + (row.category ? " · " + esc(row.category) : "") + "</span></span><span class='" + lifeClass(row.lifecycle_label) + "'>" + esc(row.lifecycle_label || "Concept") + "</span><span class='mfg-rev'><span>Working revision: <em>" + esc(working) + "</em></span><span>Approved revision: " + esc(row.approved_revision == null ? "None" : row.approved_revision) + "</span></span><span class='mfg-count'>" + esc(files) + "</span><span class='mfg-chevron' aria-hidden='true'>›</span></button>";
      }).join("");
    }

    function catalogTable(rows) {
      if (!rows.length) return "<p class='mfg-sub'>No products in this stage.</p>";
      return "<div class='mfg-table-scroll'><table class='mfg-table'><thead><tr><th>Product</th><th>Category</th><th>Lifecycle</th><th>Working</th><th>Approved</th><th>Files</th></tr></thead><tbody>" + rows.map(function (row) {
        return "<tr><td><button type='button' class='mfg-text-link' data-open='" + row.id + "'>" + esc(row.name) + "</button><div class='mfg-kicker'>" + esc(row.code || "") + "</div></td><td>" + esc(row.category || "") + "</td><td>" + esc(row.lifecycle_label || "") + "</td><td>" + esc(row.working_revision == null ? "None" : row.working_revision) + "</td><td>" + esc(row.approved_revision == null ? "None" : row.approved_revision) + "</td><td>" + esc(row.file_count == null ? "" : row.file_count) + "</td></tr>";
      }).join("") + "</tbody></table></div>";
    }

    function showAssignments() {
      api.fetchJson("/mfg/products/checklist-assignments").then(function (data) {
        var rows = data.assignments || [];
        var body = document.getElementById("prod-body");
        body.innerHTML = "<h3>Proposed checklist assignments</h3><p class='mfg-muted'>Nothing is marked complete. Approving a row only marks unused processes not applicable.</p><table class='mfg-table'><thead><tr><th></th><th>Product</th><th>Processes</th><th>Items that would be waived</th></tr></thead><tbody>" + rows.map(function (row) {
          return "<tr><td><input type='checkbox' data-assign='" + row.id + "' checked /></td><td>" + esc(row.code) + " " + esc(row.name) + "</td><td>" + esc((row.process_labels || []).join(", ")) + "</td><td>" + esc((row.would_waive || []).length) + "</td></tr>";
        }).join("") + "</tbody></table><button type='button' id='assign-apply'>Approve selected assignments</button>";
        document.getElementById("assign-apply").addEventListener("click", function () {
          var ids = Array.prototype.map.call(body.querySelectorAll("[data-assign]:checked"), function (box) { return box.getAttribute("data-assign"); });
          api.fetchJson("/mfg/products/checklist-assignments", { method: "POST", body: JSON.stringify({ product_ids: ids }) }).then(function (result) {
            setStatus("Assignment saved. " + result.waived + " unused requirements marked not applicable. None were marked complete.");
            showAssignments();
          }).catch(function (err) { setStatus(err.message); });
        });
      }).catch(function (err) { setStatus(err.message); });
    }

    function showFolderPlan() {
      api.fetchJson("/mfg/products/folders/plan").then(function (data) {
        var rows = data.folders || [];
        var body = document.getElementById("prod-body");
        body.innerHTML = "<h3>Proposed product folders</h3><p class='mfg-muted'>Preview only until you create the selected folders. Existing Dropbox files are not moved or deleted.</p><table class='mfg-table'><thead><tr><th></th><th>Product</th><th>Proposed path</th><th>Linked</th></tr></thead><tbody>" + rows.map(function (row) {
          return "<tr><td><input type='checkbox' data-folder='" + row.id + "' " + (row.linked ? "" : "checked") + " /></td><td>" + esc(row.code) + " " + esc(row.name) + "</td><td>" + esc(row.proposed_path) + "</td><td>" + (row.linked ? "Linked" : "Not linked") + "</td></tr>";
        }).join("") + "</tbody></table><button type='button' id='folder-create'>Create selected folders</button>";
        document.getElementById("folder-create").addEventListener("click", function () {
          var ids = Array.prototype.map.call(body.querySelectorAll("[data-folder]:checked"), function (box) { return box.getAttribute("data-folder"); });
          var pending = ids.slice();
          function next() {
            var id = pending.shift();
            if (!id) {
              setStatus("Selected folders created or already present. Existing files were left in place.");
              showFolderPlan();
              return;
            }
            api.fetchJson("/mfg/products/" + id + "/folders", { method: "POST", body: JSON.stringify({ mode: "create" }) }).then(next).catch(function (err) { setStatus(err.message); });
          }
          next();
        });
      }).catch(function (err) { setStatus(err.message); });
    }

    function newProduct() {
      api.fetchJson("/mfg/products/categories").then(function (categories) {
        var body = document.getElementById("prod-body");
        body.innerHTML = "<h3>New product</h3><p class='mfg-muted'>This does not publish a shop listing or change a retail price.</p><form id='prod-form' class='mfg-row'></form>";
        var form = document.getElementById("prod-form");
        form.innerHTML = "<label>Category<select name='category_id'>" + categories.map(function (row) {
          return "<option value='" + row.id + "'>" + esc(row.name) + "</option>";
        }).join("") + "</select></label><label>Code<input name='code' required /></label><label>Name<input name='name' required /></label><label>Type<select name='product_type'><option>manufactured</option><option>purchased</option><option>blank</option><option>subassembly</option><option>custom</option><option>prototype</option></select></label><label>Fulfillment<select name='fulfillment_type'><option>made_to_order</option><option>stocked</option><option>configured</option><option>quote_required</option></select></label><label>Notes<textarea name='notes'></textarea></label><button type='submit'>Save product</button>";
        form.addEventListener("submit", function (event) {
          event.preventDefault();
          var data = Object.fromEntries(new FormData(form).entries());
          api.fetchJson("/mfg/products", { method: "POST", body: JSON.stringify(data) }).then(function (row) {
            setStatus("Product saved. No Dropbox folder was created.");
            openProduct(row.id);
          }).catch(function (err) { setStatus(err.message); });
        });
      }).catch(function (err) { setStatus(err.message); });
    }

    function showCategories() {
      api.fetchJson("/mfg/products/categories?include_archived=true").then(function (rows) {
        var body = document.getElementById("prod-body");
        body.innerHTML = "<h3>Categories</h3><table class='mfg-table'><thead><tr><th>Name</th><th>Template</th><th>Order</th><th>Status</th></tr></thead><tbody>" + rows.map(function (row) {
          return "<tr><td>" + esc(row.name) + "</td><td>" + esc(row.template_code) + "</td><td>" + esc(row.sort_order) + "</td><td>" + esc(row.status) + "</td></tr>";
        }).join("") + "</tbody></table><form id='cat-form' class='mfg-row'><label>Code<input name='code' required /></label><label>Name<input name='name' required /></label><label>Order<input name='sort_order' type='number' value='10' /></label><button type='submit'>Add category</button></form>";
        document.getElementById("cat-form").addEventListener("submit", function (event) {
          event.preventDefault();
          var data = Object.fromEntries(new FormData(event.target).entries());
          data.sort_order = Number(data.sort_order || 0);
          data.template_code = "product";
          api.fetchJson("/mfg/products/categories", { method: "POST", body: JSON.stringify(data) }).then(function () {
            setStatus("Category saved.");
            showCategories();
          }).catch(function (err) { setStatus(err.message); });
        });
      }).catch(function (err) { setStatus(err.message); });
    }

    function openProduct(id, fromHash) {
      if (!fromHash && (location.hash || "").indexOf("#products/" + id) !== 0) {
        location.hash = "#products/" + id;
        return;
      }
      Promise.all([
        api.fetchJson("/mfg/products/" + id),
        api.fetchJson("/mfg/products/categories").catch(function () { return []; })
      ]).then(function (result) {
        if (!tools.isConnected) return;
        state.product = result[0];
        state.categories = result[1] || [];
        state.development = null;
        state.developmentLoading = false;
        state.tab = tabFromHash(id);
        renderProduct();
      }).catch(function (err) {
        if (tools.isConnected) showLoadError(document.getElementById("prod-body"), "Could not load product. " + err.message, function () { openProduct(id, true); });
      });
    }

    function openProductTab(tab) {
      var row = state.product;
      if (!row) return;
      if (tab !== "inwork" && tab !== "archive") tab = "production";
      state.tab = tab;
      var next = "#products/" + row.id + (tab === "production" ? "" : "/" + tab);
      if (history.pushState) history.pushState(null, "", next);
      renderProduct();
    }

    function renderProduct() {
      if (!tools.isConnected) return;
      var row = state.product;
      listChrome(false);
      readProductHash(row.id);
      if (state.tab === "subject") renderSubject(row);
      else renderFileOverview(row);
    }

    function readProductHash(id) {
      var bits = (location.hash || "").replace(/^#/, "").split("/");
      state.subjectRole = "";
      state.fileStage = "production";
      state.tab = "overview";
      if (bits[0] !== "products" || bits[1] !== String(id)) return;
      if (bits[2] === "subject") {
        state.tab = "subject";
        state.subjectRole = bits[3] || "lightburn";
        if (state.subjectRole === "cutting") state.subjectRole = "lightburn";
        state.fileStage = bits[4] === "inwork" || bits[4] === "archive" ? bits[4] : "production";
        return;
      }
      if (bits[2] === "inwork" || bits[2] === "archive" || bits[2] === "production") state.fileStage = bits[2];
    }

    function fileStageQuery() {
      return state.fileStage === "inwork" ? "in_work" : (state.fileStage || "production");
    }

    function renderFileOverview(row) {
      var body = document.getElementById("prod-body");
      var stageName = stageWord(fileStageQuery());
      body.innerHTML = "<div class='mfg-hero-wrap'><article class='mfg-hero' id='prod-hero'></article><div class='mfg-hero-actions'><label>Catalog <select id='prod-org-stage'><option value='' disabled>Not assigned</option><option value='production'>Production</option><option value='in_work'>In work</option><option value='archive'>Archive</option></select></label><button type='button' id='prod-edit'>Edit product</button></div></div><div id='prod-edit-box' hidden></div><div class='mfg-stage-tabs' id='prod-file-tabs'></div><div class='mfg-section-head'><h3 id='prod-files-title'>" + esc(stageName) + " files</h3><div class='mfg-tools-inline'><input id='prod-file-q' type='search' placeholder='Search files in this product...' /><button type='button' class='mfg-primary' id='prod-add-files'>+ Add files</button></div></div><div id='prod-files'></div><div id='prod-upload' hidden></div><details class='mfg-fold'><summary>Product summary</summary><div id='prod-summary-body'></div></details><details class='mfg-fold' id='prod-checklist'><summary>Production checklist</summary><div></div></details><details class='mfg-fold' id='prod-release-panel'><summary>Revisions and releases</summary><div id='prod-revisions'></div><p>Complete the production checklist and approve the product revision before granting a manufacturing release.</p>" + (canApprove ? "<button type='button' id='prod-grant-release'>Grant manufacturing release</button>" : "") + "</details>";
      paintCard(row, state.development);
      bindProductStage(row);
      document.getElementById("prod-edit").addEventListener("click", function () { openEdit(row); });
      document.getElementById("prod-add-files").addEventListener("click", function () { openUpload(row); });
      document.getElementById("prod-file-q").addEventListener("input", function (event) {
        state.fileQuery = event.target.value;
        if (state.dashboard) paintBoard(row, null);
      });
      paintFileTabs(document.getElementById("prod-file-tabs"), row, null);
      loadFileBoard(row, null);
      loadSummary(row);
      renderRevisions(document.getElementById("prod-revisions"), row);
      var checklist = document.getElementById("prod-checklist");
      var releasePanel = document.getElementById("prod-release-panel");
      releasePanel.open = !!state.releasePanelOpen;
      releasePanel.addEventListener("toggle", function () { state.releasePanelOpen = releasePanel.open; });
      checklist.addEventListener("toggle", function () {
        var content = checklist.querySelector("div");
        if (checklist.open && !content.hasChildNodes()) {
          content.textContent = "Loading checklist…";
          renderDevelopment(content, row);
        }
      });
      var release = document.getElementById("prod-grant-release");
      if (release) release.addEventListener("click", function () {
        release.disabled = true;
        api.fetchJson("/mfg/products/" + row.id + "/releases/manufacturing", {
          method: "POST", body: "{}"
        }).then(function () {
          setStatus("Manufacturing release recorded.");
          openProduct(row.id);
        }).catch(function (err) {
          setStatus(err.message);
        }).finally(function () { release.disabled = false; });
      });
    }

    function renderSubject(row) {
      var body = document.getElementById("prod-body");
      body.innerHTML = "<p><button type='button' class='mfg-text-link' id='prod-back'>← " + esc(row.name) + "</button></p><article class='mfg-hero' id='prod-hero'></article><div class='mfg-section-head'><h3 id='prod-subject-title'>Files</h3><button type='button' class='mfg-primary' id='prod-add-files'>+ Add files</button></div><div class='mfg-stage-tabs' id='prod-file-tabs'></div><div id='prod-files'></div><div id='prod-upload' hidden></div>";
      paintCard(row, state.development);
      document.getElementById("prod-back").addEventListener("click", function () {
        location.hash = "#products/" + row.id + (state.fileStage === "production" ? "" : "/" + state.fileStage);
      });
      paintFileTabs(document.getElementById("prod-file-tabs"), row, state.subjectRole);
      document.getElementById("prod-add-files").addEventListener("click", function () { openUpload(row); });
      loadFileBoard(row, state.subjectRole);
    }

    function bindProductStage(row) {
      var select = document.getElementById("prod-org-stage");
      if (!select) return;
      select.value = row.organization_stage || "";
      select.addEventListener("change", function () {
        if (!select.value) return;
        api.fetchJson("/mfg/products/" + row.id + "/organization-stage", { method: "PATCH", body: JSON.stringify({ stage: select.value }) }).then(function (saved) {
          state.product = saved;
          setStatus("Product stage saved. The file list was not moved, and the revision was not approved.");
          renderProduct();
        }).catch(function (err) { setStatus(err.message); });
      });
    }

    function openEdit(row) {
      var host = document.getElementById("prod-edit-box");
      if (!host) return;
      host.hidden = false;
      var enabled = row.enabled_subjects || [];
      if (!state.dashboard) {
        setStatus("Load the product file list before editing file sections.");
        return;
      }
      var subjects = state.dashboard.subjects;
      host.innerHTML = "<form id='prod-edit-form' class='mfg-row'><label>Name<input name='name' value='" + esc(row.name || "") + "' required /></label><label>Description<input name='description' value='" + esc(row.description || "") + "' /></label><label>Notes<input name='notes' value='" + esc(row.notes || "") + "' /></label><fieldset class='mfg-sections'><legend>File sections</legend>" + subjects.map(function (subject) {
        var on = enabled.includes(subject.role) || (subject.role === "lightburn" && enabled.includes("cutting"));
        return "<label><input type='checkbox' name='subject' value='" + esc(subject.role) + "'" + (on ? " checked" : "") + " /> " + esc(subject.label) + "</label>";
      }).join("") + "</fieldset><button type='submit' class='mfg-primary'>Save</button></form>";
      document.getElementById("prod-edit-form").addEventListener("submit", function (event) {
        event.preventDefault();
        var data = Object.fromEntries(new FormData(event.target).entries());
        delete data.subject;
        if (subjects.length) {
          data.enabled_subjects = Array.prototype.map.call(event.target.querySelectorAll("[name='subject']:checked"), function (box) { return box.value; });
        }
        api.fetchJson("/mfg/products/" + row.id, { method: "PATCH", body: JSON.stringify(data) }).then(function (saved) {
          state.product = saved;
          setStatus("Product details saved. Price and stock were not changed.");
          renderProduct();
        }).catch(function (err) { setStatus(err.message); });
      });
    }

    function paintFileTabs(host, row, role) {
      if (!host) return;
      var data = state.dashboard || {};
      var counts = (role ? (data.subject_counts || {})[role] : data.counts) || {};
      [["production", "Production"], ["inwork", "In work"], ["archive", "Archive"]].forEach(function (pair) {
        var btn = document.createElement("button");
        btn.type = "button";
        var key = pair[0] === "inwork" ? "in_work" : pair[0];
        btn.textContent = pair[1] + " (" + (counts[key] == null ? "…" : counts[key]) + ")";
        if (pair[0] === state.fileStage) btn.setAttribute("aria-current", "true");
        btn.addEventListener("click", function () {
          state.fileStage = pair[0];
          var next = role ? "#products/" + row.id + "/subject/" + role + "/" + pair[0] : "#products/" + row.id + (pair[0] === "production" ? "" : "/" + pair[0]);
          location.hash = next;
        });
        host.appendChild(btn);
      });
    }

    function loadFileBoard(row, role) {
      var host = document.getElementById("prod-files");
      state.dashboard = null;
      host.textContent = "Loading product files…";
      api.fetchJson("/mfg/products/" + row.id + "/file-dashboard?stage=" + encodeURIComponent(fileStageQuery())).then(function (data) {
        if (!host.isConnected) return;
        if (!data || !Array.isArray(data.subjects)) throw new Error("Unexpected file response.");
        state.dashboard = data;
        var tabs = document.getElementById("prod-file-tabs");
        if (tabs) {
          tabs.innerHTML = "";
          paintFileTabs(tabs, row, role);
        }
        paintBoard(row, role);
      }).catch(function (err) {
        showLoadError(host, "Could not load product files. " + err.message, function () { loadFileBoard(row, role); });
      });
      if (role && !state.development && !state.developmentLoading) {
        state.developmentLoading = true;
        api.fetchJson("/mfg/products/" + row.id + "/development").then(function (dev) {
          state.development = dev;
          state.developmentLoading = false;
          if (tools.isConnected) paintCard(row, dev);
        }).catch(function () { state.developmentLoading = false; });
      }
    }

    function paintBoard(row, role) {
      var data = state.dashboard || {};
      var host = document.getElementById("prod-files");
      if (!host) return;
      var query = (state.fileQuery || "").trim().toLowerCase();
      var enabled = (state.product && state.product.enabled_subjects) || [];
      var subjects = (data.subjects || []).filter(function (subject) {
        if (role) return subject.role === role;
        return subject.files.length > 0 || enabled.indexOf(subject.role) >= 0
          || (subject.role === "lightburn" && enabled.indexOf("cutting") >= 0)
          || (data.unassigned || []).some(function (file) { return file.subject === subject.role; });
      });
      var title = document.getElementById("prod-subject-title");
      if (title && subjects[0]) title.textContent = subjects[0].label;
      var filesTitle = document.getElementById("prod-files-title");
      if (filesTitle) filesTitle.textContent = stageWord(fileStageQuery()) + " files";
      var unassigned = (data.unassigned || []).filter(function (file) {
        if (role && (file.subject || file.role) !== role) return false;
        return !query || (file.title || "").toLowerCase().indexOf(query) >= 0;
      });
      if (role) {
        var files = ((subjects[0] && subjects[0].files) || []).filter(function (file) {
          return !query || (file.title || "").toLowerCase().indexOf(query) >= 0;
        });
        host.innerHTML = (unassigned.length ? "<h3>No stage yet</h3>" + fileCards(unassigned) : "") + (files.length ? fileCards(files) : (unassigned.length ? "" : emptyStage()));
      } else {
        var opened = false;
        host.innerHTML = (unassigned.length ? "<h3>No stage yet</h3>" + fileCards(unassigned) : "") + (subjects.length ? "" : "<p class='mfg-sub'>No file sections are turned on. Use Edit product to choose the sections this product uses.</p>") + subjects.map(function (subject) {
          var files = (subject.files || []).filter(function (file) {
            return !query || (file.title || "").toLowerCase().indexOf(query) >= 0;
          });
          var open = files.length && !opened;
          if (open) opened = true;
          var note = files.length ? (files.length === 1 ? "1 file" : files.length + " files") : "No files in " + stageWord(fileStageQuery());
          return "<section class='mfg-subject" + (open ? " is-open" : "") + "'><div class='mfg-subject-row'><button type='button' class='mfg-text-link' data-subject='" + esc(subject.role) + "'>" + esc(subject.label) + "</button><span class='mfg-note'>" + esc(note) + "</span>" + (files.length ? "<button type='button' data-toggle aria-label='Show files'>⌃</button>" : "") + "</div>" + (files.length ? "<div class='mfg-subject-body'" + (open ? "" : " hidden") + ">" + fileTable(files) + "</div>" : "") + "</section>";
        }).join("");
      }
      host.querySelectorAll("[data-subject]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          location.hash = "#products/" + row.id + "/subject/" + btn.getAttribute("data-subject");
        });
      });
      host.querySelectorAll("[data-toggle]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var body = btn.parentNode.nextElementSibling;
          if (body) body.hidden = !body.hidden;
        });
      });
      bindFileRows(host, row);
    }

    function emptyStage() {
      return "<div class='mfg-empty'><div class='mfg-empty-ico' aria-hidden='true'>▢</div><strong>No files in " + esc(stageWord(fileStageQuery())) + "</strong><p>Upload files or move existing files into this stage.</p><button type='button' id='prod-add-empty'>+ Add files</button></div>";
    }

    function fileKind(file) {
      if (file.missing) return "Missing file";
      var names = { lightburn: "LightBurn cutting file", clo3d: "CLO3D project", pattern: "Pattern", embroidery: "Embroidery file", screen: "Screen print file", dyesub: "Dye sublimation file", photograph: "Photograph" };
      return names[file.role] || file.category || "File";
    }

    function fileSize(bytes) {
      if (bytes == null || bytes === "") return "";
      var size = Number(bytes);
      if (!isFinite(size)) return "";
      if (size < 1024) return size + " B";
      if (size < 1048576) return Math.max(1, Math.round(size / 1024)) + " KB";
      return (size / 1048576).toFixed(1) + " MB";
    }

    function fileDate(value) {
      if (!value) return "";
      var date = new Date(value);
      if (isNaN(date.getTime())) return "";
      return date.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
    }

    function stageSelect(file) {
      var current = file.organization_stage || "";
      var scope = file.scope === "variant" ? "variant" : "product";
      return "<select data-file-stage='" + file.link_id + "' data-scope='" + scope + "'><option value='' disabled" + (current ? "" : " selected") + ">Not assigned</option><option value='production'" + (current === "production" ? " selected" : "") + ">Production</option><option value='in_work'" + (current === "in_work" ? " selected" : "") + ">In work</option><option value='archive'" + (current === "archive" ? " selected" : "") + ">Archive</option></select>";
    }

    function fileCards(files) {
      return files.map(function (file) {
        var revision = file.version_number == null ? "No revision" : String(file.version_number);
        var status = file.status ? " (" + file.status.charAt(0).toUpperCase() + file.status.slice(1).replace("_", " ") + ")" : "";
        var added = fileDate(file.added_at);
        var size = fileSize(file.byte_size);
        var versions = file.version_number == null ? "Versions" : "Versions (" + file.version_number + ")";
        var facts = "<span>Revision: <strong>" + esc(revision) + esc(status) + "</strong></span>" + (added ? "<span>Added: " + esc(added) + "</span>" : "") + (size ? "<span>Size: " + esc(size) + "</span>" : "") + (file.scope === "variant" ? "<span>Variant file</span>" : "<span>Shared file</span>");
        return "<article class='mfg-file-card'><div class='mfg-file-card-top'><span class='mfg-file-ico' aria-hidden='true'>✂</span><div><h3><button type='button' class='mfg-text-link' data-file='" + file.id + "' data-mime='" + esc(file.mime_type || "") + "' data-version='" + esc(file.version_id || "") + "'>" + esc(file.title || "Untitled") + "</button></h3><div class='mfg-sub'>" + esc(fileKind(file)) + "</div></div><label class='mfg-file-stage'>File stage" + stageSelect(file) + "</label></div><div class='mfg-file-facts'>" + facts + "</div><div class='mfg-file-actions'><label><input type='checkbox' data-pick='" + file.link_id + "' data-scope='" + esc(file.scope || "product") + "' data-version='" + esc(file.version_id || "") + "' /> Select</label><button type='button' data-act='details' data-link='" + file.link_id + "'>File details</button><button type='button' data-act='versions' data-version='" + esc(file.version_id || "") + "'>" + esc(versions) + "</button><button type='button' data-act='dropbox' data-path='" + esc(file.dropbox_path || "") + "'>Dropbox</button><button type='button' data-act='download' data-version='" + esc(file.version_id || "") + "'>Download</button><details class='mfg-menu'><summary aria-label='File actions'>⋯</summary>" + fileMenu(file) + "</details></div><p class='mfg-sub' id='file-detail-" + file.link_id + "' hidden>" + esc(file.dropbox_path || "No Dropbox path") + (file.dropbox_id ? " · " + file.dropbox_id : "") + "</p></article>";
      }).join("") + (files.length > 1 ? "<div class='mfg-row'><button type='button' data-bulk='production'>Move selected to Production</button><button type='button' data-bulk='in_work'>Move selected to In work</button><button type='button' data-bulk='archive'>Move selected to Archive</button><button type='button' data-bulk='download'>Download selected</button></div>" : "");
    }

    function fileTable(files) {
      return "<table class='mfg-table'><thead><tr><th>File name</th><th>Type</th><th>Revision</th><th>Description</th><th></th></tr></thead><tbody>" + files.map(function (file) {
        var revision = file.version_number == null ? "—" : "v" + file.version_number + (file.status ? " (" + file.status + ")" : "");
        return "<tr><td><button type='button' class='mfg-text-link' data-file='" + file.id + "' data-mime='" + esc(file.mime_type || "") + "' data-version='" + esc(file.version_id || "") + "'>" + esc(file.title || "Untitled") + "</button></td><td>" + esc(fileKind(file)) + "</td><td>" + esc(revision) + "</td><td>" + esc(file.description || "—") + "</td><td><button type='button' data-act='download' data-version='" + esc(file.version_id || "") + "'>↓</button> <details class='mfg-menu'><summary aria-label='File actions'>⋯</summary>" + fileMenu(file) + "</details></td></tr>";
      }).join("") + "</tbody></table>";
    }

    function fileRows(files) {
      return fileCards(files);
    }

    function revisionMenu(file) {
      var version = esc(file.version_id || "");
      if (!file.version_id) return "";
      if (file.status === "draft") return "<button type='button' data-act='revision' data-status='in_review' data-version='" + version + "'>Send to review</button>";
      if (file.status === "in_review") return (canApprove ? "<button type='button' data-act='revision' data-status='approved' data-version='" + version + "'>Approve this file</button>" : "") + "<button type='button' data-act='revision' data-status='draft' data-version='" + version + "'>Return to draft</button>";
      return "";
    }

    function fileMenu(file) {
      var scope = file.scope === "variant" ? "variant" : "product";
      return revisionMenu(file) + "<button type='button' data-act='open' data-link='" + file.link_id + "' data-scope='" + scope + "' data-version='" + esc(file.version_id || "") + "'>Open</button><button type='button' data-act='download' data-version='" + esc(file.version_id || "") + "'>Download</button><button type='button' data-act='dropbox' data-path='" + esc(file.dropbox_path || "") + "'>Open in Dropbox</button><button type='button' data-act='details' data-link='" + file.link_id + "'>File details</button><button type='button' data-act='describe' data-link='" + file.link_id + "' data-scope='" + scope + "'>Edit description</button><button type='button' data-act='version' data-link='" + file.link_id + "' data-scope='" + scope + "'>Upload new version</button><button type='button' data-act='stage' data-stage='production' data-link='" + file.link_id + "' data-scope='" + scope + "'>Move to Production</button><button type='button' data-act='stage' data-stage='in_work' data-link='" + file.link_id + "' data-scope='" + scope + "'>Move to In work</button><button type='button' data-act='stage' data-stage='archive' data-link='" + file.link_id + "' data-scope='" + scope + "'>Move to Archive</button><button type='button' data-act='unlink' data-link='" + file.link_id + "' data-scope='" + scope + "'>Remove from this product</button>";
    }

    function bindFileRows(host, row) {
      host.querySelectorAll("[data-file]").forEach(function (btn) {
        btn.addEventListener("click", function () { openFile(btn); });
      });
      host.querySelectorAll("[data-act]").forEach(function (btn) {
        btn.addEventListener("click", function () { runFileAction(btn, row); });
      });
      host.querySelectorAll("[data-bulk]").forEach(function (btn) {
        btn.addEventListener("click", function () { runBulk(btn, row, host); });
      });
      host.querySelectorAll("[data-file-stage]").forEach(function (select) {
        select.addEventListener("change", function () {
          if (!select.value) return;
          api.fetchJson("/mfg/products/" + row.id + "/file-links/" + select.getAttribute("data-file-stage") + "/stage", {
            method: "PATCH",
            body: JSON.stringify({ stage: select.value, scope: select.getAttribute("data-scope") || "product" })
          }).then(function (result) {
            setStatus(result.warning || "File stage saved for this product. Dropbox was not changed.");
            renderProduct();
          }).catch(function (err) { setStatus(err.message); });
        });
      });
      var add = host.querySelector("#prod-add-empty");
      if (add) add.addEventListener("click", function () { openUpload(row); });
    }

    function openFile(btn) {
      var version = btn.getAttribute("data-version");
      var mime = btn.getAttribute("data-mime");
      var inline = /^(image\/(png|jpeg|gif|webp)|application\/pdf)$/.test(mime);
      downloadVersion(version, inline);
    }

    function downloadVersion(version, preview) {
      if (!version) {
        setStatus("This file has no stored version to download.");
        return;
      }
      api.downloadManufacturingVersion(version, preview).catch(function (err) { setStatus(err.message); });
    }

    function runFileAction(btn, row) {
      var act = btn.getAttribute("data-act");
      var link = btn.getAttribute("data-link");
      var scope = btn.getAttribute("data-scope") || "product";
      if (act === "revision") {
        var target = btn.getAttribute("data-status");
        var version = btn.getAttribute("data-version");
        if (target === "approved" && !window.confirm("Approve this file version? The product revision stays a draft.")) return;
        api.fetchJson("/mfg/file-versions/" + version + "/status", { method: "POST", body: JSON.stringify({ status: target }) }).then(function () {
          var note = target === "in_review" ? "File sent to review." : target === "approved" ? "File version approved. The product revision was not approved." : "File returned to draft.";
          setStatus(note);
          renderProduct();
        }).catch(function (err) { setStatus(err.message); });
        return;
      }
      if (act === "open" || act === "download") return downloadVersion(btn.getAttribute("data-version"));
      if (act === "dropbox") {
        var stored = btn.getAttribute("data-path") || "";
        if (!stored) {
          setStatus("This file has no Dropbox path yet.");
          return;
        }
        window.open("https://www.dropbox.com/home" + stored, "_blank");
        return;
      }
      if (act === "details") {
        var box = document.getElementById("file-detail-" + link);
        if (box) box.hidden = !box.hidden;
        return;
      }
      if (act === "versions") {
        setStatus(btn.textContent + ". A new version is stored beside the current Dropbox file.");
        return;
      }
      if (act === "version") {
        var picker = document.createElement("input");
        picker.type = "file";
        picker.addEventListener("change", function () {
          var file = picker.files && picker.files[0];
          if (!file) return;
          if (!window.confirm("Upload " + file.name + " as a new version? The current Dropbox file is kept.")) return;
          var data = new FormData();
          data.append("scope", scope);
          data.append("upload", file, file.name);
          api.fetchJson("/mfg/products/" + row.id + "/file-links/" + link + "/versions", { method: "POST", body: data }).then(function () {
            setStatus("New version stored beside the existing file. The approved release was not replaced.");
            renderProduct();
          }).catch(function (err) { setStatus(err.message); });
        });
        picker.click();
        return;
      }
      if (act === "describe") {
        var text = window.prompt("Description");
        if (text == null) return;
        api.fetchJson("/mfg/products/" + row.id + "/file-links/" + link + "/description", { method: "PATCH", body: JSON.stringify({ description: text, scope: scope }) }).then(function () {
          setStatus("Description saved.");
          renderProduct();
        }).catch(function (err) { setStatus(err.message); });
        return;
      }
      if (act === "stage") {
        api.fetchJson("/mfg/products/" + row.id + "/file-links/" + link + "/stage", { method: "PATCH", body: JSON.stringify({ stage: btn.getAttribute("data-stage"), scope: scope }) }).then(function (result) {
          setStatus(result.warning || "File stage saved for this product only. Dropbox was not changed.");
          renderProduct();
        }).catch(function (err) { setStatus(err.message); });
        return;
      }
      if (act === "unlink") {
        if (!window.confirm("Remove this file from the product? The stored file is kept.")) return;
        api.fetchJson("/mfg/products/" + row.id + "/file-links/" + link + "?scope=" + encodeURIComponent(scope), { method: "DELETE" }).then(function () {
          setStatus("Association removed. The stored file was not deleted.");
          renderProduct();
        }).catch(function (err) { setStatus(err.message); });
      }
    }

    function runBulk(btn, row, host) {
      var action = btn.getAttribute("data-bulk");
      var picked = Array.prototype.map.call(host.querySelectorAll("[data-pick]:checked"), function (box) {
        return { link_id: box.getAttribute("data-pick"), scope: box.getAttribute("data-scope") || "shared", version_id: box.getAttribute("data-version") };
      });
      if (!picked.length) {
        setStatus("Select at least one file.");
        return;
      }
      if (action === "download") {
        picked.forEach(function (item) { downloadVersion(item.version_id); });
        return;
      }
      var word = stageWord(action);
      if (!window.confirm("Move " + picked.length + " file association" + (picked.length === 1 ? "" : "s") + " to " + word + "? Dropbox files stay where they are.")) return;
      api.fetchJson("/mfg/products/" + row.id + "/file-links/stages", { method: "POST", body: JSON.stringify({ stage: action, items: picked.map(function (item) { return { link_id: item.link_id, scope: item.scope === "variant" ? "variant" : "product" }; }) }) }).then(function (result) {
        var failed = (result.failures || []).map(function (item) { return item.error; }).join(" ");
        setStatus("Moved " + (result.changed || []).length + "." + (failed ? " " + failed : ""));
        renderProduct();
      }).catch(function (err) { setStatus(err.message); });
    }

    function openUpload(row) {
      var host = document.getElementById("prod-upload");
      if (!host) return;
      var subjects = (state.dashboard && state.dashboard.subjects) || [];
      var selected = state.subjectRole ? subjects.find(function (subject) {
        return subject.role === state.subjectRole;
      }) : subjects[0];
      if (!selected) {
        setStatus("Load the product file list before uploading.");
        return;
      }
      var folder = selected.folder;
      var role = selected.role;
      host.hidden = false;
      var subjectField = "";
      if (!state.subjectRole && subjects.length) {
        subjectField = "<label>Subject<select name='role'>" + subjects.map(function (subject) {
          return "<option value='" + esc(subject.role) + "' data-folder='" + esc(subject.folder) + "'>" + esc(subject.label) + "</option>";
        }).join("") + "</select></label>";
      }
      host.innerHTML = "<form id='prod-upload-form' class='mfg-row'><p class='mfg-muted'>Destination: " + esc(folder) + ". Stage: In work, unless you change it. A file with the same name is not overwritten.</p>" + subjectField + "<label>Stage<select name='organization_stage'><option value='in_work' selected>In work</option><option value='production'>Production</option><option value='archive'>Archive</option></select></label><label>Description<input name='description' /></label><label>Files<input name='upload' type='file' multiple required /></label><button type='submit' class='mfg-primary'>Upload</button></form>";
      var roleSelect = host.querySelector("[name='role']");
      if (roleSelect) roleSelect.addEventListener("change", function () {
        var option = roleSelect.options[roleSelect.selectedIndex];
        folder = option.getAttribute("data-folder") || folder;
        role = roleSelect.value;
        var note = host.querySelector("p");
        if (note) note.textContent = "Destination: " + folder + ". Stage: In work, unless you change it. A file with the same name is not overwritten.";
      });
      document.getElementById("prod-upload-form").addEventListener("submit", function (event) {
        event.preventDefault();
        var form = event.target;
        var files = form.upload.files;
        var stage = form.organization_stage.value;
        var description = form.description.value;
        var pending = Array.prototype.slice.call(files);
        if (!window.confirm("Upload " + pending.length + " file" + (pending.length === 1 ? "" : "s") + " to " + folder + " as " + stageWord(stage) + "?")) return;
        function next() {
          var file = pending.shift();
          if (!file) {
            setStatus("Upload finished.");
            renderProduct();
            return;
          }
          var data = new FormData();
          data.append("folder", folder);
          data.append("role", role);
          data.append("description", description);
          data.append("organization_stage", stage);
          data.append("upload", file, file.name);
          api.fetchJson("/mfg/products/" + row.id + "/files", { method: "POST", body: data }).then(next).catch(function (err) { setStatus(file.name + ": " + err.message); });
        }
        next();
      });
    }

    function loadSummary(row) {
      var host = document.getElementById("prod-summary-body");
      if (!host) return;
      api.fetchJson("/mfg/products/" + row.id + "/development").then(function (dev) {
        if (!host.isConnected) return;
        state.development = dev;
        paintCard(row, dev);
        var metrics = dev.metrics || {};
        host.innerHTML = "<div class='mfg-metrics'>" + Object.keys(metrics).map(function (key) {
          var metric = metrics[key] || {};
          if (!metric || typeof metric !== "object" || metric.state === "not_configured" || metric.value == null) return "";
          return metricCell(metric.value, key.replace(/_/g, " "), "#products/" + row.id);
        }).join("") + "</div>" + patternSummary(row, dev);
        host.querySelectorAll("[data-released-version]").forEach(function (button) {
          button.addEventListener("click", function () { downloadVersion(button.getAttribute("data-released-version")); });
        });
        host.querySelectorAll("[data-go]").forEach(function (button) {
          button.addEventListener("click", function () { location.hash = button.getAttribute("data-go"); });
        });
      }).catch(function (err) { host.textContent = err.message; });
    }

    function renderCutPage(row) {
      var body = document.getElementById("prod-body");
      body.innerHTML = "<article class='mfg-hero' id='prod-hero'></article><div class='mfg-tabs' id='prod-tabs'></div><div id='prod-tab'></div>";
      paintCard(row, state.development);
      var tabs = document.getElementById("prod-tabs");
      [["production", "Production"], ["inwork", "In work"], ["archive", "Archive"]].forEach(function (pair) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = pair[1];
        if (pair[0] === state.tab) btn.setAttribute("aria-current", "true");
        btn.addEventListener("click", function () {
          location.hash = "#products/" + row.id + "/" + pair[0];
        });
        tabs.appendChild(btn);
      });
      var pane = document.getElementById("prod-tab");
      if (state.tab === "inwork") renderInWork(pane, row);
      else if (state.tab === "archive") renderArchive(pane, row);
      else renderFiles(pane, row, FILE_TABS.cutting[0], FILE_TABS.cutting[1]);
      if (!state.development && !state.developmentLoading) {
        state.developmentLoading = true;
        api.fetchJson("/mfg/products/" + row.id + "/development").then(function (dev) {
          state.development = dev;
          state.developmentLoading = false;
          paintCard(row, dev);
        }).catch(function (err) {
          state.developmentLoading = false;
          setStatus(err.message);
        });
      }
    }

    function renderTab() {
      var row = state.product;
      var pane = document.getElementById("prod-tab");
      if (PLANNED_TABS[state.tab]) {
        pane.innerHTML = "<p>" + esc(PLANNED_TABS[state.tab]) + "</p>";
        return;
      }
      if (state.tab === "inwork") return renderInWork(pane, row);
      if (state.tab === "archive") return renderArchive(pane, row);
      if (state.tab === "production") return renderFiles(pane, row, FILE_TABS.cutting[0], FILE_TABS.cutting[1]);
      if (state.tab === "overview") return renderOverview(pane, row);
      if (state.tab === "development") return renderDevelopment(pane, row);
      if (state.tab === "tasks") return renderTasks(pane, row);
      if (state.tab === "history") return renderHistory(pane, row);
      if (state.tab === "variants") return renderVariants(pane, row);
      if (state.tab === "revisions") return renderRevisions(pane, row);
      if (state.tab === "store") return renderStore(pane, row);
      if (FILE_TABS[state.tab]) return renderFiles(pane, row, FILE_TABS[state.tab][0], FILE_TABS[state.tab][1]);
      pane.innerHTML = "<p class='mfg-muted'>This section is planned.</p>";
    }

    function statusLabel(value) {
      return ({ development: "In development", ready: "Ready", on_hold: "On hold", discontinued: "Discontinued" })[value] || value || "In development";
    }

    function tabFromHash(id) {
      var bits = (location.hash || "").replace(/^#/, "").split("/");
      if (bits[0] === "products" && bits[1] === String(id)) {
        if (bits[2] === "production" || bits[2] === "cutting") return "production";
        if (bits[2] === "inwork" || bits[2] === "archive") return bits[2];
      }
      return "overview";
    }

    function categoryName(id) {
      var match = (state.categories || []).filter(function (row) { return row.id === id; })[0];
      return match ? match.name : "";
    }

    function metricCell(value, label, target) {
      if (!target) return "<div class='mfg-metric'><strong>" + esc(value) + "</strong><span>" + esc(label) + "</span></div>";
      return "<button type='button' class='mfg-metric' data-go='" + esc(target) + "'><strong>" + esc(value) + "</strong><span>" + esc(label) + "</span></button>";
    }

    function patternSummary(row, dev) {
      var summary = dev && dev.pattern_summary;
      if (!summary) return "";
      var bits = [
        ["pattern_pieces", "pieces"],
        ["approved_pieces", "approved"],
        ["draft_pieces", "draft"],
        ["cutting_layouts", "layouts"]
      ].map(function (item) {
        var metric = summary[item[0]] || {};
        return (metric.value == null ? "not set" : metric.value) + " " + item[1];
      }).join(" · ");
      return "<h3>Patterns</h3><p class='mfg-muted'>" + esc(bits) + " · <button type='button' class='mfg-text-link' data-go='#patterns/product/" + row.id + "'>Open patterns</button></p>";
    }

    function paintHero(row, dev) {
      var host = document.getElementById("prod-hero");
      if (!host) return;
      var revisions = row.revisions || [];
      var latest = revisions.length ? revisions[revisions.length - 1] : null;
      var revisionText = latest ? "Revision " + latest.revision_number : "No revision";
      var category = (dev && dev.category) || categoryName(row.category_id);
      var progress = dev ? dev.progress : null;
      var progressLabel = progressText(progress);
      var variants = dev && dev.metrics && dev.metrics.variants ? metricText(dev.metrics.variants) : String((row.variants || []).length);
      var files = row.files || {};
      var linked = ((files.shared || []).length);
      if (dev && dev.metrics && dev.metrics.linked_files) linked = metricText(dev.metrics.linked_files);
      var metrics = (dev && dev.metrics) || {};
      function shown(key, fallback) {
        return metrics[key] ? metricText(metrics[key]) : fallback;
      }
      var unimplemented = "Not configured";
      var milestones = [
        ["Design ready", "Not configured"],
        ["Patterns ready", "Not configured"],
        ["Manufacturing ready", "Not configured"],
        ["Store ready", "Not configured"]
      ];
      if (dev && dev.milestones) {
        milestones = ["design", "pattern", "manufacturing", "store"].map(function (key) {
          var item = dev.milestones[key] || {};
          var label = item.ready ? "Complete" : (item.state === "not_configured" ? "Not configured" : "In progress");
          return [item.label || key, label];
        });
      }
      var working = dev && dev.working_revision != null ? "Working revision " + dev.working_revision : revisionText;
      var approved = dev && dev.approved_revision != null ? "Approved revision " + dev.approved_revision : "No approved production revision";
      var lifecycle = dev && dev.lifecycle_label ? dev.lifecycle_label : statusLabel(row.manufacturing_status);
      var outstanding = dev && dev.outstanding ? dev.outstanding.map(function (item) { return item.title; }).slice(0, 5).join("; ") : "";
      var blockers = dev && dev.blockers && dev.blockers.length ? dev.blockers.map(function (item) { return item.title; }).join("; ") : "None";
      var actions = dev && dev.actions && dev.actions.length ? dev.actions.join("; ") : "None";
      var updated = dev && dev.updated_at ? dev.updated_at.slice(0, 10) : "";
      var cuts = dev && dev.pattern_summary && dev.pattern_summary.cut_files && dev.pattern_summary.cut_files.files || [];
      var cutTarget = "#products/" + row.id + "/subject/lightburn";
      var cutBlock = "<h3>Released cut files</h3>" + (cuts.length
        ? "<ul class='mfg-cut-list'>" + cuts.map(function (file) {
          return "<li><button type='button' class='mfg-text-link' data-released-version='" + esc(file.version_id) + "'>" + esc(file.title) + "</button></li>";
        }).join("") + "</ul>"
        : "<p class='mfg-muted'>No released cut files yet.</p>") + "<p><button type='button' class='mfg-text-link' data-go='" + cutTarget + "'>Open cut files</button></p>";
      var catalog = [
        ["pattern_pieces", "Pattern pieces", "#patterns/product/" + row.id],
        ["assembly_steps", "Assembly steps", "#equipment"],
        ["materials", "Materials", "#materials"],
        ["thread_colors", "Thread colors", "#thread"],
        ["embroidery_designs", "Embroidery designs", "#branding"],
        ["estimated_labor", "Estimated labor", "#bom"],
        ["variants", "Variants", "#products/" + row.id + "/variants"],
        ["linked_files", "Linked files", "#files"],
        ["manufacturing_cost", "Unit cost", "#bom"],
        ["configurator", "Configurator", "#products/" + row.id + "/clo3d"],
        ["retail_price", "Retail price", "#store"],
        ["inventory", "Available inventory", "#inventory"],
        ["manufacturing_inventory", "Manufacturing inventory", "#inventory"],
        ["production_orders", "Production orders", "#production"],
        ["store_listing", "Store listing", "#store"]
      ];
      var recorded = [];
      var unset = [];
      catalog.forEach(function (item) {
        var text = item[0] === "variants" ? shown("variants", variants) : (item[0] === "linked_files" ? shown("linked_files", String(linked)) : shown(item[0], unimplemented));
        if (text === "Not configured" || text === "Module not implemented") unset.push(item);
        else recorded.push([text, item[1], item[2]]);
      });
      var recordedHtml = recorded.length ? "<h3>On this product</h3><div class='mfg-metrics'>" + recorded.map(function (item) {
        return metricCell(item[0], item[1], item[2]);
      }).join("") + "</div>" : "";
      var unsetHtml = unset.length ? "<p class='mfg-muted'>Not set up yet: " + unset.map(function (item) {
        return "<button type='button' class='mfg-text-link' data-go='" + esc(item[2]) + "'>" + esc(item[1]) + "</button>";
      }).join(", ") + ".</p>" : "";
      host.innerHTML = "<div class='mfg-hero-top'><div class='mfg-photo-frame' id='prod-photo'>No photograph</div><div><p class='mfg-kicker'>Manufacturing product · " + esc(row.code) + "</p><h2>" + esc(row.name) + "</h2><p class='mfg-muted'>" + esc(working) + " · " + esc(approved) + (category ? " · " + esc(category) : "") + "</p><span class='mfg-badge'>" + esc(lifecycle) + "</span></div></div>" + cutBlock + recordedHtml + unsetHtml + "<h3>Readiness summary</h3><ul class='mfg-readiness'>" + milestones.map(function (item) {
        var tone = item[1] === "Complete" ? "mfg-ready" : (item[1] === "In progress" ? "mfg-wait" : "mfg-muted");
        return "<li><span>" + esc(item[0]) + "</span><span class='" + tone + "'>" + esc(item[1]) + "</span></li>";
      }).join("") + "</ul>" + patternSummary(row, dev) + "<p><strong>Outstanding</strong> " + esc(outstanding || "None recorded") + "</p><p><strong>Blockers</strong> " + esc(blockers) + "</p><p><strong>Next</strong> " + esc(actions) + "</p><p class='mfg-muted'>Updated " + esc(updated || "unknown") + " · Dropbox: " + esc((dev && dev.dropbox_path) || row.dropbox_path || "Not linked") + " · sync " + esc((dev && dev.sync_status) || row.sync_status) + "</p>";
      host.querySelectorAll("[data-go]").forEach(function (btn) {
        btn.addEventListener("click", function () { location.hash = btn.getAttribute("data-go"); });
      });
      host.querySelectorAll("[data-pattern-filter]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          location.hash = "#patterns/product/" + row.id;
        });
      });
      var versionId = dev && dev.photograph && dev.photograph.version_id;
      if (versionId && api.getToken) {
        fetch(api.apiUrl("/mfg/file-versions/" + versionId + "/content"), { headers: { Authorization: "Bearer " + api.getToken() } }).then(function (response) {
          if (!response.ok) return null;
          return response.blob();
        }).then(function (blob) {
          var frame = document.getElementById("prod-photo");
          if (!blob || !frame) return;
          frame.innerHTML = "";
          var img = document.createElement("img");
          img.alt = row.name;
          img.className = "mfg-photo";
          img.src = URL.createObjectURL(blob);
          frame.appendChild(img);
        }).catch(function () {});
      }
    }



    function paintCard(row, dev) {
      var host = document.getElementById("prod-hero");
      if (!host) return;
      var revisions = row.revisions || [];
      var latest = revisions.length ? revisions[revisions.length - 1] : null;
      var revisionText = latest ? "Revision " + latest.revision_number : "No revision";
      var category = (dev && dev.category) || categoryName(row.category_id);
      var working = dev && dev.working_revision != null ? "Working revision " + dev.working_revision : revisionText;
      var approved = dev && dev.approved_revision != null ? "Approved revision " + dev.approved_revision : "No approved production revision";
      var lifecycle = row.lifecycle_stage || "concept";
      var lifeOptions = LIFECYCLES.map(function (pair) {
        return "<option value='" + pair[0] + "'" + (pair[0] === lifecycle ? " selected" : "") + ">" + pair[1] + "</option>";
      }).join("");
      host.innerHTML = "<div class='mfg-hero-top'><div class='mfg-photo-frame' id='prod-photo'>No photograph</div><div><p class='mfg-kicker'>Manufacturing product · " + esc(row.code) + "</p><h2>" + esc(row.name) + "</h2><p class='mfg-muted'>" + esc(working) + " · " + esc(approved) + (category ? " · " + esc(category) : "") + "</p><label class='mfg-life-label'>Lifecycle <select id='prod-lifecycle' class='mfg-life-select'>" + lifeOptions + "</select></label></div></div>";
      var life = document.getElementById("prod-lifecycle");
      if (life) life.addEventListener("change", function () {
        var previous = row.lifecycle_stage || "concept";
        api.fetchJson("/mfg/products/" + row.id + "/lifecycle", { method: "POST", body: JSON.stringify({ stage: life.value }) }).then(function (result) {
          row.lifecycle_stage = result.lifecycle_stage;
          if (state.product) state.product.lifecycle_stage = result.lifecycle_stage;
          setStatus("Lifecycle saved. Approved for Production, Ready for Sale, and Active Production still require a manufacturing release.");
        }).catch(function (err) {
          life.value = previous;
          setStatus(err.message);
        });
      });
      var versionId = dev && dev.photograph && dev.photograph.version_id;
      if (versionId && api.getToken) {
        fetch(api.apiUrl("/mfg/file-versions/" + versionId + "/content"), { headers: { Authorization: "Bearer " + api.getToken() } }).then(function (response) {
          if (!response.ok) return null;
          return response.blob();
        }).then(function (blob) {
          var frame = document.getElementById("prod-photo");
          if (!blob || !frame) return;
          frame.innerHTML = "";
          var img = document.createElement("img");
          img.alt = row.name;
          img.className = "mfg-photo";
          img.src = URL.createObjectURL(blob);
          frame.appendChild(img);
        }).catch(function () {});
      }
    }

    function renderOverview(pane, row) {
      pane.innerHTML = "<p class='mfg-muted'>" + esc(row.description || row.notes || "") + "</p><div class='mfg-row'><button type='button' id='prod-preview'>Preview folder template</button><button type='button' id='prod-create-folder'>Create folder structure</button><button type='button' id='prod-sync'>Synchronize</button><button type='button' id='prod-archive'>Archive</button></div><label>Link an existing folder<input id='prod-link-path' placeholder='/Apps/Hoodoo/02 - Products/...' /></label><button type='button' id='prod-link'>Link folder</button><pre id='prod-preview-box' class='mfg-muted'></pre>";
      api.fetchJson("/mfg/products/" + row.id + "/development").then(function (dev) {
        state.development = dev;
        paintHero(row, dev);
      }).catch(function (err) { setStatus(err.message); });
      document.getElementById("prod-preview").addEventListener("click", function () {
        api.fetchJson("/mfg/products/template?category_id=" + row.category_id).then(function (data) {
          document.getElementById("prod-preview-box").textContent = data.directories.map(function (item) {
            return (item.required ? "required  " : "optional  ") + item.path;
          }).join("\n");
        }).catch(function (err) { setStatus(err.message); });
      });
      document.getElementById("prod-create-folder").addEventListener("click", function () {
        api.fetchJson("/mfg/products/" + row.id + "/folders", { method: "POST", body: JSON.stringify({ mode: "create" }) }).then(function () {
          setStatus("Folder structure created. Existing files were left in place.");
          openProduct(row.id);
        }).catch(function (err) { setStatus(err.message); });
      });
      document.getElementById("prod-link").addEventListener("click", function () {
        api.fetchJson("/mfg/products/" + row.id + "/folders", { method: "POST", body: JSON.stringify({ mode: "link", path: document.getElementById("prod-link-path").value }) }).then(function () {
          setStatus("Existing folder linked. Nothing was moved.");
          openProduct(row.id);
        }).catch(function (err) { setStatus(err.message); });
      });
      document.getElementById("prod-sync").addEventListener("click", function () {
        api.fetchJson("/mfg/products/" + row.id + "/sync", { method: "POST" }).then(function (result) {
          setStatus("Sync " + result.status + (result.missing ? " · missing " + result.missing : ""));
        }).catch(function (err) { setStatus(err.message); });
      });
      document.getElementById("prod-archive").addEventListener("click", function () {
        api.fetchJson("/mfg/products/" + row.id + "/archive", { method: "POST" }).then(function () {
          setStatus("Product archived. It was not deleted.");
          refresh();
        }).catch(function (err) { setStatus(err.message); });
      });
    }

    function renderDevelopment(pane, row, message) {
      var productPath = "/mfg/products/" + row.id;
      api.fetchJson(productPath + "/development").then(function (dev) {
        if (!pane.isConnected) return;
        var sections = dev.sections || [];
        pane.innerHTML = "<p role='status'>" + esc(message || "") + "</p>"
          + (sections.length ? "" : "<p>Enable file sections in Edit product to add their checklist items here.</p>")
          + sections.map(function (section) {
            var items = section.items.map(function (item) {
              var done = ["complete", "approved", "not_applicable"].includes(item.status);
              var action = "";
              if (!done && item.needs_approval && canApprove) {
                action = "<button type='button' data-approve='" + item.id + "'>Approve</button>";
              } else if (!done && !item.needs_approval) {
                action = "<button type='button' data-req='" + item.id + "' data-status='complete'>Complete</button>";
              }
              var otherActions = " <button type='button' data-req='" + item.id + "' data-status='not_applicable'>Not applicable</button>"
                + " <button type='button' data-req='" + item.id + "' data-status='blocked'>Blocked</button>";
              return "<li><span class='mfg-status-" + esc(item.status) + "'>" + esc(item.status.replaceAll("_", " ")) + "</span> "
                + esc(item.title) + (item.required ? "" : " · optional") + (item.blocker ? " · " + esc(item.blocker) : "")
                + " " + action + otherActions + "<span role='alert'></span></li>";
            }).join("");
            return "<section><h3>" + esc(section.name) + " · " + esc(progressText(section.progress)) + "</h3>"
              + "<button type='button' data-section='" + esc(section.code) + "'>Mark section not applicable</button><ul>" + items + "</ul></section>";
          }).join("");

        var buttons = pane.querySelectorAll("[data-req], [data-approve], [data-section]");
        buttons.forEach(function (button) {
          button.addEventListener("click", function () {
            var status = button.getAttribute("data-status");
            var approval = button.getAttribute("data-approve");
            var section = button.getAttribute("data-section");
            var path = section ? "/sections/" + section + "/not-applicable"
              : "/requirements/" + (approval || button.getAttribute("data-req")) + (approval ? "/approve" : "");
            var options = { method: "POST" };
            if (status) {
              var body = { status: status };
              if (status === "blocked") body.blocker = "Blocked from the product dashboard";
              options = { method: "PATCH", body: JSON.stringify(body) };
            }
            var feedback = button.parentElement.querySelector("[role='alert']") || pane.querySelector("[role='status']");
            feedback.textContent = " Saving…";
            buttons.forEach(function (control) { control.disabled = true; });
            api.fetchJson(productPath + path, options).then(function () {
              renderDevelopment(pane, row, approval ? "Requirement approved." : "Checklist updated.");
              var revisions = document.getElementById("prod-revisions");
              if (!revisions) return;
              api.fetchJson(productPath).then(function (saved) {
                if (!revisions.isConnected) return;
                state.product = saved;
                renderRevisions(revisions, saved);
              }).catch(function (err) { setStatus(err.message); });
            }).catch(function (err) {
              feedback.textContent = " " + err.message;
              buttons.forEach(function (control) { control.disabled = false; });
            });
          });
        });
      }).catch(function (err) {
        showLoadError(pane, "Could not load checklist. " + err.message, function () { renderDevelopment(pane, row); });
      });
    }

    function renderTasks(pane, row) {
      api.fetchJson("/mfg/products/" + row.id + "/development").then(function (dev) {
        var tasks = (dev.tasks || []).map(function (task) {
          return "<li>" + esc(task.title) + " · " + esc(task.status) + (task.blocker ? " · " + esc(task.blocker) : "") + "</li>";
        }).join("");
        pane.innerHTML = "<ul>" + (tasks || "<li>No tasks yet.</li>") + "</ul><form id='task-form' class='mfg-row'><label>Title<input name='title' required /></label><label>Priority<select name='priority'><option>normal</option><option>high</option><option>low</option></select></label><button type='submit'>Add task</button></form><p class='mfg-muted'>Tasks stay on this product. They do not create a production order.</p>";
        document.getElementById("task-form").addEventListener("submit", function (event) {
          event.preventDefault();
          var data = Object.fromEntries(new FormData(event.target).entries());
          api.fetchJson("/mfg/products/" + row.id + "/tasks", { method: "POST", body: JSON.stringify(data) }).then(function () {
            renderTasks(pane, row);
          }).catch(function (err) { setStatus(err.message); });
        });
      }).catch(function (err) { setStatus(err.message); });
    }

    function renderHistory(pane, row) {
      api.fetchJson("/mfg/products/" + row.id + "/development").then(function (dev) {
        var events = (dev.lifecycle_events || []).map(function (event) {
          return "<li>" + esc(event.from || "start") + " → " + esc(event.to) + (event.notes ? " · " + esc(event.notes) : "") + "</li>";
        }).join("");
        pane.innerHTML = "<p>Current stage: " + esc(dev.lifecycle_label) + "</p><form id='life-form' class='mfg-row'><label>Stage<select name='stage'><option value='concept'>Concept</option><option value='design'>Design and Development</option><option value='prototyping'>Prototyping</option><option value='testing'>Testing and Validation</option><option value='pre_production'>Pre-production</option><option value='approved_for_production'>Approved for Production</option><option value='ready_for_sale'>Ready for Sale</option><option value='active_production'>Active Production</option><option value='discontinued'>Discontinued</option></select></label><label>Notes<input name='notes' /></label><button type='submit'>Record transition</button></form><ul>" + (events || "<li>No transitions yet.</li>") + "</ul><button type='button' id='prod-release'>Grant manufacturing release</button><p class='mfg-muted'>A release requires the approved revision and the production checklist. It does not publish the shop listing.</p>";
        document.getElementById("life-form").addEventListener("submit", function (event) {
          event.preventDefault();
          var data = Object.fromEntries(new FormData(event.target).entries());
          api.fetchJson("/mfg/products/" + row.id + "/lifecycle", { method: "POST", body: JSON.stringify(data) }).then(function () {
            renderHistory(pane, row);
          }).catch(function (err) { setStatus(err.message); });
        });
        document.getElementById("prod-release").addEventListener("click", function () {
          api.fetchJson("/mfg/products/" + row.id + "/releases/manufacturing", { method: "POST", body: JSON.stringify({ notes: "Manufacturing release" }) }).then(function () {
            setStatus("Manufacturing release recorded.");
            renderHistory(pane, row);
          }).catch(function (err) { setStatus(err.message); });
        });
      }).catch(function (err) { setStatus(err.message); });
    }

    function renderVariants(pane, row) {
      var options = (row.options || []).map(function (option) {
        var values = (option.values || []).map(function (value) { return esc(value.label); }).join(", ");
        return "<div><strong>" + esc(option.name) + "</strong> " + esc(values) + "<form class='mfg-row value-form' data-option='" + option.id + "'><label>Value code<input name='code' required /></label><label>Label<input name='label' required /></label><button type='submit'>Add value</button></form></div>";
      }).join("");
      var picks = (row.options || []).map(function (option) {
        var choices = (option.values || []).map(function (value) {
          return "<option value='" + value.id + "'>" + esc(value.label) + "</option>";
        }).join("");
        return "<label>" + esc(option.name) + "<select name='value'>" + choices + "</select></label>";
      }).join("");
      var variants = (row.variants || []).map(function (variant) {
        var label = (variant.options || []).map(function (item) { return item.option + " " + item.value; }).join(" · ");
        return "<li>" + esc(variant.sku) + (label ? " · " + esc(label) : "") + " <button type='button' data-variant-patterns='" + variant.id + "'>Patterns</button></li>";
      }).join("");
      pane.innerHTML = "<p class='mfg-muted'>A product can exist with no variants. Options are defined per product and are not limited to clothing sizes. Variant files inherit the product files until a role is overridden.</p>" + (options || "<p>No options yet.</p>") + "<ul>" + (variants || "<li>No variants yet.</li>") + "</ul><form id='opt-form' class='mfg-row'><label>Option code<input name='code' required /></label><label>Option name<input name='name' required /></label><button type='submit'>Add option</button></form><form id='var-form' class='mfg-row'><label>SKU<input name='sku' required /></label><label>Description<input name='description' /></label>" + picks + "<button type='submit'>Add variant</button></form>";
      pane.querySelectorAll("[data-variant-patterns]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          location.hash = "#patterns/variant/" + btn.getAttribute("data-variant-patterns");
        });
      });
      document.getElementById("opt-form").addEventListener("submit", function (event) {
        event.preventDefault();
        var data = Object.fromEntries(new FormData(event.target).entries());
        api.fetchJson("/mfg/products/" + row.id + "/options", { method: "POST", body: JSON.stringify(data) }).then(function () {
          openProduct(row.id);
        }).catch(function (err) { setStatus(err.message); });
      });
      pane.querySelectorAll(".value-form").forEach(function (form) {
        form.addEventListener("submit", function (event) {
          event.preventDefault();
          var data = Object.fromEntries(new FormData(form).entries());
          api.fetchJson("/mfg/products/" + row.id + "/options/" + form.getAttribute("data-option") + "/values", { method: "POST", body: JSON.stringify(data) }).then(function () {
            openProduct(row.id);
          }).catch(function (err) { setStatus(err.message); });
        });
      });
      document.getElementById("var-form").addEventListener("submit", function (event) {
        event.preventDefault();
        var data = new FormData(event.target);
        var ids = [];
        event.target.querySelectorAll("select[name='value']").forEach(function (select) {
          if (select.value) ids.push(select.value);
        });
        api.fetchJson("/mfg/products/" + row.id + "/variants", { method: "POST", body: JSON.stringify({ sku: data.get("sku"), description: data.get("description"), option_value_ids: ids }) }).then(function () {
          openProduct(row.id);
        }).catch(function (err) { setStatus(err.message); });
      });
    }

    function renderInWork(pane, row) {
      var drafts = (row.revisions || []).filter(function (revision) {
        return revision.status === "draft" || revision.status === "in_review";
      });
      pane.innerHTML = drafts.length
        ? "<h3>In work</h3><ul>" + drafts.map(function (revision) {
          return "<li>Revision " + esc(revision.revision_number) + " · " + esc(revision.status) + (revision.change_notes ? " · " + esc(revision.change_notes) : "") + "</li>";
        }).join("") + "</ul><p class='mfg-muted'>A draft is not an approved production revision. The current cut files stay on Production.</p>"
        : "<h3>In work</h3><p class='mfg-muted'>Nothing is in work.</p>";
    }

    function renderArchive(pane, row) {
      var old = (row.revisions || []).filter(function (revision) {
        return revision.status === "superseded" || revision.status === "archived";
      });
      pane.innerHTML = old.length
        ? "<h3>Archive</h3><ul>" + old.map(function (revision) {
          return "<li>Revision " + esc(revision.revision_number) + " · " + esc(revision.status) + (revision.change_notes ? " · " + esc(revision.change_notes) : "") + "</li>";
        }).join("") + "</ul>"
        : "<h3>Archive</h3><p class='mfg-muted'>Nothing is archived.</p>";
    }

    function renderFiles(pane, row, folder, role) {
      var files = ((row.files || {}).shared || []).filter(function (item) { return item.role === role || state.tab === "files"; });
      var extra = "";
      if (role === "clo3d") extra = "<p class='mfg-muted'>No configurator model is set up for this product. No GLB file was added, and this does not publish the product.</p>";
      if (role === "lightburn") extra = "<h3>Cut files</h3><p class='mfg-muted'>These are the cutter files for this product. Upload a .lbrn or .lbrn2 file. The product folder has to exist first.</p>";
      var accept = role === "lightburn" ? " accept='.lbrn,.lbrn2'" : "";
      pane.innerHTML = extra + "<p class='mfg-muted'>Files are stored once in the manufacturing library. A missing Dropbox file is marked on the record.</p><ul id='file-list'>" + files.map(function (item) {
        return "<li>" + esc(item.title) + (item.missing ? " · missing" : "") + "</li>";
      }).join("") + "</ul><form id='file-form' class='mfg-row'><input type='file' name='upload' required" + accept + " /><button type='submit'>Upload into " + esc(folder) + "</button></form>";
      if (role === "lightburn") {
        api.fetchJson("/mfg/products/" + row.id + "/cut-files").then(function (data) {
          var list = document.getElementById("file-list");
          if (!list) return;
          var linked = data.files || [];
          list.innerHTML = linked.length ? linked.map(function (item) {
            return "<li>" + esc(item.title) + (item.missing ? " · missing" : "") + "</li>";
          }).join("") : "<li>No cut files linked yet.</li>";
        }).catch(function (err) { setStatus(err.message); });
      }
      document.getElementById("file-form").addEventListener("submit", function (event) {
        event.preventDefault();
        var data = new FormData(event.target);
        data.append("folder", folder);
        data.append("role", role);
        api.fetchJson("/mfg/products/" + row.id + "/files", { method: "POST", body: data }).then(function () {
          setStatus("File uploaded into the product folder.");
          openProduct(row.id);
        }).catch(function (err) { setStatus(err.message); });
      });
    }

    function renderRevisions(pane, row) {
      pane.innerHTML = "<ul>" + (row.revisions || []).map(function (revision) {
        return "<li>Rev " + esc(revision.revision_number) + " · " + esc(revision.status) + " · " + esc(revision.change_notes || "") + (canApprove && (revision.status === "draft" || revision.status === "in_review") ? " <button type='button' data-rev='" + revision.id + "'>Approve product revision</button>" : "") + "</li>";
      }).join("") + "</ul><p class='mfg-muted'>Approving pins individually approved shared file versions and excludes archived associations. Variant files do not alter an approved shared revision.</p>";
      pane.querySelectorAll("[data-rev]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          api.fetchJson("/mfg/products/" + row.id + "/revisions/" + btn.getAttribute("data-rev") + "/approve", { method: "POST" }).then(function () {
            setStatus("Revision approved.");
            openProduct(row.id);
          }).catch(function (err) { setStatus(err.message); });
        });
      });
    }

    function renderStore(pane, row) {
      pane.innerHTML = "<p>Linked retail products: " + esc((row.customers && row.retail_products || row.retail_products || []).join(", ") || "None") + "</p><p>Linked branding customers: " + esc((row.customers || []).map(function (item) { return item.customer_id; }).join(", ") || "None") + "</p><p class='mfg-muted'>Linking does not publish the product, change its price, change shop inventory, or alter checkout. Customer artwork stays on the branding customer.</p><div class='mfg-row'><label>Retail product id<input id='retail-id' type='number' /></label><button type='button' id='retail-link'>Link retail product</button></div>";
      document.getElementById("retail-link").addEventListener("click", function () {
        api.fetchJson("/mfg/products/" + row.id + "/retail", { method: "POST", body: JSON.stringify({ retail_product_id: Number(document.getElementById("retail-id").value) }) }).then(function () {
          setStatus("Retail product linked. The shop listing was not changed.");
          openProduct(row.id);
        }).catch(function (err) { setStatus(err.message); });
      });
    }
  }

  window.HoodooProducts = { show: show };
})();
