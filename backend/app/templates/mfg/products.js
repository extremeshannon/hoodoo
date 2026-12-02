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

  function show(view, api, setStatus, productId) {
    var state = { tab: "overview", product: null, view: "cards", categories: [], development: null };
    view.innerHTML = "<h2 id='prod-title'>Products</h2><div id='prod-tools'><div id='prod-summary'></div><div class='mfg-row'><label>Search<input id='prod-q' type='search' /></label><label>Lifecycle<select id='prod-life'><option value=''>Any stage</option><option value='concept'>Concept</option><option value='design'>Design and Development</option><option value='prototyping'>Prototyping</option><option value='testing'>Testing and Validation</option><option value='pre_production'>Pre-production</option><option value='approved_for_production'>Approved for Production</option><option value='ready_for_sale'>Ready for Sale</option><option value='active_production'>Active Production</option><option value='discontinued'>Discontinued</option></select></label><label>Sort<select id='prod-sort'><option value='name'>Name</option><option value='progress'>Progress</option><option value='updated'>Last updated</option><option value='outstanding'>Outstanding work</option></select></label><label>Status<select id='prod-status'><option value=''>Open</option><option value='active'>Active</option><option value='inactive'>Inactive</option><option value='archived'>Archived</option></select></label><button type='button' id='prod-search'>Search</button><button type='button' id='prod-cards'>Cards</button><button type='button' id='prod-table'>Table</button><button type='button' id='prod-blocked'>Blocked</button><button type='button' id='prod-assignments'>Checklist preview</button><button type='button' id='prod-folders'>Folder preview</button><button type='button' id='prod-new'>New product</button><button type='button' id='prod-categories'>Categories</button></div></div><div id='prod-body'></div>";
    document.getElementById("prod-search").addEventListener("click", function () { state.blocked = false; refresh(); });
    document.getElementById("prod-new").addEventListener("click", newProduct);
    document.getElementById("prod-categories").addEventListener("click", showCategories);
    document.getElementById("prod-cards").addEventListener("click", function () { state.view = "cards"; refresh(); });
    document.getElementById("prod-table").addEventListener("click", function () { state.view = "table"; refresh(); });
    document.getElementById("prod-blocked").addEventListener("click", function () { state.blocked = true; refresh(); });
    document.getElementById("prod-assignments").addEventListener("click", showAssignments);
    document.getElementById("prod-folders").addEventListener("click", showFolderPlan);
    if (productId) openProduct(productId, true);
    else refresh();

    function listChrome(show) {
      var title = document.getElementById("prod-title");
      var tools = document.getElementById("prod-tools");
      if (title) title.hidden = !show;
      if (tools) tools.hidden = !show;
    }

    function refresh() {
      listChrome(true);
      if ((location.hash || "").indexOf("#products/") === 0) {
        location.hash = "#products";
        return;
      }
      var q = document.getElementById("prod-q").value.trim();
      var status = document.getElementById("prod-status").value;
      var life = document.getElementById("prod-life").value;
      var sort = document.getElementById("prod-sort").value;
      var path = "/mfg/products/dashboard?sort=" + encodeURIComponent(sort) + "&include_archived=" + (status === "archived" ? "true" : "false");
      if (q) path += "&q=" + encodeURIComponent(q);
      if (status) path += "&status=" + encodeURIComponent(status);
      if (life) path += "&lifecycle=" + encodeURIComponent(life);
      if (state.blocked) path += "&blocked=true";
      api.fetchJson("/mfg/products/summary").then(function (data) {
        var box = document.getElementById("prod-summary");
        if (!box) return;
        box.innerHTML = "<div class='mfg-cards'><div class='mfg-card'><strong>" + esc(data.products) + "</strong>Products</div><div class='mfg-card'><strong>" + esc(data.variants) + "</strong>Variants</div><div class='mfg-card'><strong>" + esc(data.categories) + "</strong>Categories</div></div>";
      }).catch(function () {});
      api.fetchJson(path).then(function (data) {
        if (!data || !data.products) throw new Error("Not Found");
        setStatus("");
        renderDashboard(data);
      }).catch(function () {
        var old = "/mfg/products?include_archived=" + (status === "archived" ? "true" : "false");
        if (q) old += "&q=" + encodeURIComponent(q);
        if (status) old += "&status=" + encodeURIComponent(status);
        api.fetchJson(old).then(function (rows) {
          setStatus("");
          renderList(rows);
        }).catch(function (fallback) { setStatus(fallback.message); });
      });
    }

    function renderDashboard(data) {
      state.product = null;
      var counts = data.counts || {};
      var box = document.getElementById("prod-summary");
      if (box) {
        box.innerHTML = "<div class='mfg-cards'><div class='mfg-card'><strong>" + esc(counts.total) + "</strong>Products</div><div class='mfg-card'><strong>" + esc(counts.in_development) + "</strong>In development</div><div class='mfg-card'><strong>" + esc(counts.blocked) + "</strong>Blocked</div><div class='mfg-card'><strong>" + esc(counts.approved_for_production) + "</strong>Approved for production</div><div class='mfg-card'><strong>" + esc(counts.ready_for_sale) + "</strong>Ready for sale</div><div class='mfg-card'><strong>" + esc(counts.missing_dropbox) + "</strong>Missing Dropbox folders</div><div class='mfg-card'><strong>" + esc(counts.missing_checklists) + "</strong>Missing checklists</div></div>";
      }
      var rows = data.products || [];
      var body = document.getElementById("prod-body");
      if (!rows.length) {
        body.innerHTML = "<p class='mfg-muted'>No manufacturing products yet. Shop products are not imported automatically.</p>";
        return;
      }
      if (state.view === "table") {
        body.innerHTML = "<table class='mfg-table'><thead><tr><th>Product</th><th>Category</th><th>Lifecycle</th><th>Progress</th><th>Revision</th><th>Manufacturing</th><th>Store</th><th>Open</th><th>Blocked</th><th>Updated</th></tr></thead><tbody>" + rows.map(function (row) {
          return "<tr><td><button type='button' data-id='" + row.id + "'>" + esc(row.code) + "</button> " + esc(row.name) + "</td><td>" + esc(row.category || "") + "</td><td>" + esc(row.lifecycle_label) + "</td><td>" + esc(progressText(row.progress)) + "</td><td>" + esc(row.working_revision || "") + "</td><td>" + (row.manufacturing_ready ? "Ready" : "Not ready") + "</td><td>" + (row.store_ready ? "Ready" : "Not ready") + "</td><td>" + esc(row.outstanding) + "</td><td>" + esc(row.blocked) + "</td><td>" + esc((row.updated_at || "").slice(0, 10)) + "</td></tr>";
        }).join("") + "</tbody></table>";
      } else {
        body.innerHTML = "<div class='mfg-cards'>" + rows.map(function (row) {
          return "<button type='button' class='mfg-card mfg-product-card' data-id='" + row.id + "'><div class='mfg-progress'><span style='width:" + (row.progress || 0) + "%'></span></div><strong>" + esc(row.code) + "</strong>" + esc(row.name) + "<span class='mfg-muted'>" + esc(row.category || "") + " · " + esc(row.lifecycle_label) + "</span><span>" + esc(progressText(row.progress)) + " · manufacturing " + (row.manufacturing_ready ? "ready" : "not ready") + " · store " + (row.store_ready ? "ready" : "not ready") + "</span><span>" + esc(row.outstanding) + " open · " + esc(row.blocked) + " blocked · " + esc((row.updated_at || "").slice(0, 10)) + "</span></button>";
        }).join("") + "</div>";
      }
      body.querySelectorAll("[data-id]").forEach(function (btn) {
        btn.addEventListener("click", function () { location.hash = "#products/" + btn.getAttribute("data-id"); });
      });
    }

    function renderList(rows) {
      state.product = null;
      var body = document.getElementById("prod-body");
      if (!rows.length) {
        body.innerHTML = "<p class='mfg-muted'>No manufacturing products yet. Shop products are not imported automatically.</p>";
        return;
      }
      if (state.view === "cards") {
        body.innerHTML = "<div class='mfg-cards'>" + rows.map(function (row) {
          return "<button type='button' class='mfg-card mfg-product-card' data-id='" + row.id + "'><strong>" + esc(row.code) + "</strong>" + esc(row.name) + "<span class='mfg-muted'>" + esc(row.product_type) + " · " + esc(row.manufacturing_status) + "</span></button>";
        }).join("") + "</div>";
      } else {
        body.innerHTML = "<table class='mfg-table'><thead><tr><th>Code</th><th>Name</th><th>Type</th><th>Manufacturing</th><th>Dropbox</th></tr></thead><tbody>" + rows.map(function (row) {
          return "<tr><td><button type='button' data-id='" + row.id + "'>" + esc(row.code) + "</button></td><td>" + esc(row.name) + "</td><td>" + esc(row.product_type) + "</td><td>" + esc(row.manufacturing_status) + "</td><td>" + esc(row.dropbox_path || "Not linked") + "</td></tr>";
        }).join("") + "</tbody></table>";
      }
      body.querySelectorAll("[data-id]").forEach(function (btn) {
        btn.addEventListener("click", function () { openProduct(btn.getAttribute("data-id")); });
      });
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
        state.product = result[0];
        state.categories = result[1] || [];
        state.development = null;
        state.developmentLoading = false;
        state.tab = tabFromHash(id);
        renderProduct();
      }).catch(function (err) { setStatus(err.message); });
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
      var row = state.product;
      listChrome(false);
      if (state.tab === "production" || state.tab === "inwork" || state.tab === "archive") {
        renderCutPage(row);
        return;
      }
      var body = document.getElementById("prod-body");
      body.innerHTML = "<article class='mfg-hero' id='prod-hero'></article><div class='mfg-tabs' id='prod-tabs'></div><div id='prod-tab'></div>";
      paintHero(row, state.development);
      var tabs = document.getElementById("prod-tabs");
      TABS.forEach(function (pair) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = pair[1];
        if (pair[0] === state.tab) btn.setAttribute("aria-current", "true");
        btn.addEventListener("click", function () {
          location.hash = "#products/" + row.id + (pair[0] === "overview" ? "" : "/" + pair[0]);
        });
        tabs.appendChild(btn);
      });
      renderTab();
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
        if (TABS.some(function (pair) { return pair[0] === bits[2]; })) return bits[2];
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
      var fromSummary = dev && dev.pattern_summary && dev.pattern_summary.cut_files && dev.pattern_summary.cut_files.files;
      var fromProduct = ((row.files || {}).shared || []).filter(function (item) {
        var name = String(item.title || "").toLowerCase();
        return item.role === "lightburn" || item.role === "cutting" || name.endsWith(".lbrn") || name.endsWith(".lbrn2");
      }).map(function (item) {
        return { id: item.id, title: item.title, path: item.dropbox_path };
      });
      var cuts = (fromSummary && fromSummary.length) ? fromSummary : fromProduct;
      var cutTarget = "#products/" + row.id + "/production";
      var cutBlock = "<h3>Cut files</h3>" + (cuts.length
        ? "<ul class='mfg-cut-list'>" + cuts.map(function (file) {
          return "<li><button type='button' class='mfg-text-link' data-go='" + cutTarget + "'>" + esc(file.title) + "</button></li>";
        }).join("") + "</ul><p class='mfg-muted'>Stored in this product’s 05 - Cutting/Cut Files folder.</p>"
        : "<p class='mfg-muted'>No cut files yet.</p>") + "<p><button type='button' class='mfg-text-link' data-go='" + cutTarget + "'>Open cut files</button></p>";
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
      var lifecycle = dev && dev.lifecycle_label ? dev.lifecycle_label : statusLabel(row.manufacturing_status);
      host.innerHTML = "<div class='mfg-hero-top'><div class='mfg-photo-frame' id='prod-photo'>No photograph</div><div><p class='mfg-kicker'>Manufacturing product · " + esc(row.code) + "</p><h2>" + esc(row.name) + "</h2><p class='mfg-muted'>" + esc(working) + " · " + esc(approved) + (category ? " · " + esc(category) : "") + "</p><span class='mfg-badge'>" + esc(lifecycle) + "</span></div></div>";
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

    function renderDevelopment(pane, row) {
      api.fetchJson("/mfg/products/" + row.id + "/development").then(function (dev) {
        pane.innerHTML = (dev.sections || []).map(function (section) {
          var items = (section.items || []).map(function (item) {
            return "<li><span class='mfg-status-" + esc(item.status) + "'>" + esc(item.status) + "</span> " + esc(item.title) + (item.required ? "" : " · optional") + (item.needs_approval ? " · approval" : "") + (item.blocker ? " · " + esc(item.blocker) : "") + " <button type='button' data-req='" + item.id + "' data-status='complete'>Complete</button> <button type='button' data-req='" + item.id + "' data-status='not_applicable'>Not applicable</button> <button type='button' data-req='" + item.id + "' data-status='blocked'>Blocked</button>" + (item.needs_approval ? " <button type='button' data-approve='" + item.id + "'>Approve</button>" : "") + "</li>";
          }).join("");
          return "<section><h3>" + esc(section.name) + " · " + esc(progressText(section.progress)) + "</h3><button type='button' data-section='" + esc(section.code) + "'>Mark section not applicable</button><ul>" + items + "</ul></section>";
        }).join("") + "<p class='mfg-muted'>Not applicable and optional items are left out of the default percentage. A file upload does not approve a requirement.</p>";
        pane.querySelectorAll("[data-req]").forEach(function (btn) {
          btn.addEventListener("click", function () {
            var body = { status: btn.getAttribute("data-status") };
            if (body.status === "blocked") body.blocker = "Blocked from the product dashboard";
            api.fetchJson("/mfg/products/" + row.id + "/requirements/" + btn.getAttribute("data-req"), { method: "PATCH", body: JSON.stringify(body) }).then(function () {
              renderDevelopment(pane, row);
            }).catch(function (err) { setStatus(err.message); });
          });
        });
        pane.querySelectorAll("[data-approve]").forEach(function (btn) {
          btn.addEventListener("click", function () {
            api.fetchJson("/mfg/products/" + row.id + "/requirements/" + btn.getAttribute("data-approve") + "/approve", { method: "POST" }).then(function () {
              renderDevelopment(pane, row);
            }).catch(function (err) { setStatus(err.message); });
          });
        });
        pane.querySelectorAll("[data-section]").forEach(function (btn) {
          btn.addEventListener("click", function () {
            api.fetchJson("/mfg/products/" + row.id + "/sections/" + btn.getAttribute("data-section") + "/not-applicable", { method: "POST" }).then(function () {
              renderDevelopment(pane, row);
            }).catch(function (err) { setStatus(err.message); });
          });
        });
      }).catch(function (err) {
        pane.innerHTML = "<p class='mfg-muted'>Development status is not available on this server yet.</p>";
        setStatus(err.message);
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
        return "<li>Rev " + esc(revision.revision_number) + " · " + esc(revision.status) + " · " + esc(revision.change_notes || "") + (revision.status === "draft" || revision.status === "in_review" ? " <button type='button' data-rev='" + revision.id + "'>Approve</button>" : "") + "</li>";
      }).join("") + "</ul><p class='mfg-muted'>Approving pins the current shared file versions and keeps that revision unchanged. Variant files do not alter an approved shared revision.</p>";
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
