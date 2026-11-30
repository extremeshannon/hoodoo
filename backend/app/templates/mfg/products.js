(function () {
  var TABS = [
    ["overview", "Overview"],
    ["variants", "Variants"],
    ["patterns", "Patterns"],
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
    ["files", "Files"]
  ];
  var FILE_TABS = {
    patterns: ["04 - Patterns/Master Patterns", "pattern"],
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

  function show(view, api, setStatus) {
    var state = { tab: "overview", product: null };
    view.innerHTML = "<h2>Products</h2><div id='prod-summary'></div><div class='mfg-row'><label>Search<input id='prod-q' type='search' /></label><label>Status<select id='prod-status'><option value=''>Open</option><option value='active'>Active</option><option value='inactive'>Inactive</option><option value='archived'>Archived</option></select></label><button type='button' id='prod-search'>Search</button><button type='button' id='prod-new'>New product</button><button type='button' id='prod-categories'>Categories</button></div><div id='prod-body'></div>";
    api.fetchJson("/mfg/products/summary").then(function (data) {
      var box = document.getElementById("prod-summary");
      if (!box) return;
      box.innerHTML = "<div class='mfg-cards'><div class='mfg-card'><strong>" + esc(data.products) + "</strong>Products</div><div class='mfg-card'><strong>" + esc(data.variants) + "</strong>Variants</div><div class='mfg-card'><strong>" + esc(data.categories) + "</strong>Categories</div></div>";
    }).catch(function (err) { setStatus(err.message); });
    document.getElementById("prod-search").addEventListener("click", refresh);
    document.getElementById("prod-new").addEventListener("click", newProduct);
    document.getElementById("prod-categories").addEventListener("click", showCategories);
    refresh();

    function refresh() {
      var q = document.getElementById("prod-q").value.trim();
      var status = document.getElementById("prod-status").value;
      var path = "/mfg/products?include_archived=" + (status === "archived" ? "true" : "false");
      if (q) path += "&q=" + encodeURIComponent(q);
      if (status) path += "&status=" + encodeURIComponent(status);
      api.fetchJson(path).then(renderList).catch(function (err) { setStatus(err.message); });
    }

    function renderList(rows) {
      state.product = null;
      var body = document.getElementById("prod-body");
      if (!rows.length) {
        body.innerHTML = "<p class='mfg-muted'>No manufacturing products yet. Shop products are not imported automatically.</p>";
        return;
      }
      body.innerHTML = "<table class='mfg-table'><thead><tr><th>Code</th><th>Name</th><th>Type</th><th>Manufacturing</th><th>Dropbox</th></tr></thead><tbody>" + rows.map(function (row) {
        return "<tr><td><button type='button' data-id='" + row.id + "'>" + esc(row.code) + "</button></td><td>" + esc(row.name) + "</td><td>" + esc(row.product_type) + "</td><td>" + esc(row.manufacturing_status) + "</td><td>" + esc(row.dropbox_path || "Not linked") + "</td></tr>";
      }).join("") + "</tbody></table>";
      body.querySelectorAll("[data-id]").forEach(function (btn) {
        btn.addEventListener("click", function () { openProduct(btn.getAttribute("data-id")); });
      });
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

    function openProduct(id) {
      api.fetchJson("/mfg/products/" + id).then(function (row) {
        state.product = row;
        state.tab = "overview";
        renderProduct();
      }).catch(function (err) { setStatus(err.message); });
    }

    function renderProduct() {
      var row = state.product;
      var body = document.getElementById("prod-body");
      body.innerHTML = "<p><button type='button' id='prod-back'>All products</button></p><h2>" + esc(row.name) + "</h2><p class='mfg-muted'>" + esc(row.code) + " · " + esc(row.product_type) + " · " + esc(row.fulfillment_type) + " · manufacturing " + esc(row.manufacturing_status) + "</p><div class='mfg-tabs' id='prod-tabs'></div><div id='prod-tab'></div>";
      document.getElementById("prod-back").addEventListener("click", refresh);
      var tabs = document.getElementById("prod-tabs");
      TABS.forEach(function (pair) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = pair[1];
        if (pair[0] === state.tab) btn.setAttribute("aria-current", "true");
        btn.addEventListener("click", function () {
          state.tab = pair[0];
          renderProduct();
        });
        tabs.appendChild(btn);
      });
      renderTab();
    }

    function renderTab() {
      var row = state.product;
      var pane = document.getElementById("prod-tab");
      if (PLANNED_TABS[state.tab]) {
        pane.innerHTML = "<p>" + esc(PLANNED_TABS[state.tab]) + "</p>";
        return;
      }
      if (state.tab === "overview") return renderOverview(pane, row);
      if (state.tab === "variants") return renderVariants(pane, row);
      if (state.tab === "revisions") return renderRevisions(pane, row);
      if (state.tab === "store") return renderStore(pane, row);
      if (FILE_TABS[state.tab]) return renderFiles(pane, row, FILE_TABS[state.tab][0], FILE_TABS[state.tab][1]);
      pane.innerHTML = "<p class='mfg-muted'>This section is planned.</p>";
    }

    function renderOverview(pane, row) {
      pane.innerHTML = "<p>Dropbox: " + esc(row.dropbox_path || "Not linked") + " · sync " + esc(row.sync_status) + "</p><p class='mfg-muted'>" + esc(row.notes || "") + "</p><div class='mfg-row'><button type='button' id='prod-preview'>Preview folder template</button><button type='button' id='prod-create-folder'>Create folder structure</button><button type='button' id='prod-sync'>Synchronize</button><button type='button' id='prod-archive'>Archive</button></div><label>Link an existing folder<input id='prod-link-path' placeholder='/Apps/Hoodoo/02 - Products/...' /></label><button type='button' id='prod-link'>Link folder</button><pre id='prod-preview-box' class='mfg-muted'></pre>";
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
        return "<li>" + esc(variant.sku) + (label ? " · " + esc(label) : "") + "</li>";
      }).join("");
      pane.innerHTML = "<p class='mfg-muted'>A product can exist with no variants. Options are defined per product and are not limited to clothing sizes. Variant files inherit the product files until a role is overridden.</p>" + (options || "<p>No options yet.</p>") + "<ul>" + (variants || "<li>No variants yet.</li>") + "</ul><form id='opt-form' class='mfg-row'><label>Option code<input name='code' required /></label><label>Option name<input name='name' required /></label><button type='submit'>Add option</button></form><form id='var-form' class='mfg-row'><label>SKU<input name='sku' required /></label><label>Description<input name='description' /></label>" + picks + "<button type='submit'>Add variant</button></form>";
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

    function renderFiles(pane, row, folder, role) {
      var files = ((row.files || {}).shared || []).filter(function (item) { return item.role === role || state.tab === "files"; });
      pane.innerHTML = "<p class='mfg-muted'>Files are stored once in the manufacturing library. A missing Dropbox file is marked on the record.</p><ul>" + files.map(function (item) {
        return "<li>" + esc(item.title) + (item.missing ? " · missing" : "") + "</li>";
      }).join("") + "</ul><form id='file-form' class='mfg-row'><input type='file' name='upload' required /><button type='submit'>Upload into " + esc(folder) + "</button></form>";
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
