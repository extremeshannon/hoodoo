(function () {
  var esc = HoodooShell.esc;
  HoodooShell.activate("products");
  var main = document.getElementById("hf-main");
  var parts = location.pathname.replace(/\/+$/, "").split("/");
  var productId = parts.length > 3 ? parts[3] : "";
  var page = 1;
  var pageSize = 8;
  var selected = "";
  var rows = [];
  var categories = [];
  var summary = null;
  var sortKey = "name";
  var sortDir = 1;

  function params() {
    return new URLSearchParams(location.search);
  }

  function chip(text, tone) {
    return '<span class="chip ' + (tone || "na") + '">' + esc(text) + "</span>";
  }

  var LIFECYCLE_CHIP = {
    concept: "lc-concept", in_work: "lc-work", sample: "lc-sample",
    production: "lc-prod", on_hold: "lc-hold", archived: "lc-arch"
  };

  function lifecycleChip(stage, label) {
    var key = String(stage || "concept").toLowerCase();
    return chip(label || key, LIFECYCLE_CHIP[key] || "na");
  }

  function apparelSpec(row) {
    var parts = [];
    if (row.fit) parts.push("Fit " + row.fit);
    if (row.sleeve_construction) parts.push("Sleeve " + row.sleeve_construction);
    if (row.sleeve_length) parts.push("Length " + row.sleeve_length);
    if (row.hem) parts.push("Hem " + row.hem);
    if (row.pocket) parts.push("Pocket " + row.pocket);
    if (row.audience_for) parts.push("For " + row.audience_for);
    if (row.collar_options && row.collar_options.length) {
      parts.push("Collars " + row.collar_options.join(", ") + (row.default_collar ? " (default " + row.default_collar + ")" : ""));
    }
    if (!parts.length) return "";
    return '<section class="hf-panel hf-spec"><h2>Apparel spec</h2><p class="hf-note">' + esc(parts.join(" · ")) + "</p></section>";
  }

  function idStatusChip(status) {
    var labels = { permanent: "Permanent ID", provisional: "Provisional", unassigned: "Unassigned", asset: "Asset" };
    return chip(labels[status] || status || "ID", status === "permanent" ? "ok" : "na");
  }

  function when(value) {
    if (!value) return "Not recorded";
    return esc(String(value).slice(0, 10)) + " UTC";
  }

  function statusChip(row) {
    var status = row.manufacturing_status || row.status || "Not recorded";
    var tone = row.status === "archived" ? "na" : "ok";
    return chip(status, tone);
  }

  function stageName(value) {
    if (value === "production") return "Production";
    if (value === "in_work") return "In Work";
    if (value === "archive") return "Archive";
    return "Not staged";
  }

  function gauntlet(row) {
    var text = ((row.name || "") + " " + (row.code || "") + " " + (row.product_type || "")).toLowerCase();
    return text.indexOf("paw") >= 0 || text.indexOf("gauntlet") >= 0 || text.indexOf("upc") >= 0;
  }

  function fail(message) {
    main.innerHTML = '<p class="hf-error">' + esc(message) + "</p>";
  }

  function compare(a, b) {
    var left = a[sortKey] || "";
    var right = b[sortKey] || "";
    return String(left).localeCompare(String(right)) * sortDir;
  }

  function filtered() {
    var query = params();
    var q = (query.get("q") || "").toLowerCase();
    var category = query.get("category_id") || "";
    var status = query.get("manufacturing_status") || "";
    var organization = query.get("organization") || "production";
    return rows.filter(function (row) {
      if (q && (row.name + " " + row.code + " " + (row.permanent_id || "")).toLowerCase().indexOf(q) < 0) return false;
      if (category && String(row.category_id) !== category) return false;
      if (status && row.manufacturing_status !== status) return false;
      if (organization === "all") return true;
      if (organization === "unstaged") return !row.organization_stage;
      return row.organization_stage === organization;
    }).sort(compare);
  }

  function setQuery(key, value) {
    var query = params();
    if (!value || value === "all" && key !== "organization") query.delete(key);
    else query.set(key, value);
    if (key !== "page") page = 1;
    history.replaceState(null, "", location.pathname + "?" + query.toString());
    renderList();
  }

  function renderList() {
    var query = params();
    var organization = query.get("organization") || "production";
    var visible = filtered();
    var pages = Math.max(1, Math.ceil(visible.length / pageSize));
    if (page > pages) page = pages;
    var slice = visible.slice((page - 1) * pageSize, page * pageSize);
    if (!selected && slice[0]) selected = String(slice[0].id);
    var cats = categories.map(function (cat) {
      return '<option value="' + esc(cat.id) + '"' + (query.get("category_id") === String(cat.id) ? " selected" : "") + ">" + esc(cat.name) + "</option>";
    }).join("");
    var body = slice.map(function (row) {
      var href = "/forge/products/" + encodeURIComponent(row.id);
      var category = categories.filter(function (item) { return String(item.id) === String(row.category_id); })[0];
      var variants = row.variant_count == null ? "Not reported" : String(row.variant_count);
      return '<tr data-id="' + esc(row.id) + '"' + (String(row.id) === selected ? ' class="selected"' : "") + ">" +
        '<td><a href="' + href + '">' + esc(row.name) + "</a>" +
        (row.permanent_id && row.permanent_id !== row.code ? "<br>" + esc(row.permanent_id) : "") + "</td>" +
        "<td>" + esc(row.code) + "</td><td>" + esc(row.registry_category || (category ? category.name : "Not recorded")) + "</td><td>" + esc(variants) + "</td><td>" + chip("Not recorded", "na") + "</td><td>" + statusChip(row) + "</td><td>" + when(row.updated_at) + "</td>" +
        '<td><a class="hf-btn" href="' + href + '">Open</a></td></tr>';
    }).join("");
    var chips = ["production", "in_work", "archive", "unstaged", "all"].map(function (key) {
      var label = { production: "Production", in_work: "In Work", archive: "Archive", unstaged: "Not staged", all: "All" }[key];
      var total = rows.filter(function (row) {
        if (key === "all") return true;
        if (key === "unstaged") return !row.organization_stage;
        return row.organization_stage === key;
      }).length;
      return '<button type="button" class="' + (organization === key ? "primary" : "") + '" data-org="' + key + '">' + label + " (" + total + ")</button>";
    }).join("");
    main.innerHTML =
      '<p class="hf-crumb"><a href="/forge/products">Products</a> · Manufacturing records</p><header class="hf-head"><div><h1>Manufacturing records</h1><p class="hf-note">Manufacturing product records. Shop products stay separate. Inventory and price are not on this list.</p></div>' +
      '<div class="hf-actions"><a class="hf-btn" href="/forge/products">Product library</a><a class="hf-btn" href="/forge/products?view=development">In Development</a><a class="hf-btn primary" href="/forge/products?view=records#create-product-panel">New product</a><button type="button" disabled>Templates · Not available</button><button type="button" disabled>Import · Not available</button><button type="button" disabled>Export · Not available</button></div></header>' +
      '<section class="hf-panel" id="create-product-panel"><h2>Create product</h2><p class="hf-note" id="create-result">A new product starts in development. Existing product stages are not changed.</p><form id="create-product" class="hf-actions"><label>Category <select name="category_id" required>' + cats + '</select></label><label>Code <input name="code" required></label><label>Name <input name="name" required></label><label>Type <select name="product_type"><option>manufactured</option><option>custom</option><option>prototype</option><option>subassembly</option><option>purchased</option><option>blank</option></select></label><label>Fulfillment <select name="fulfillment_type"><option>made_to_order</option><option>configured</option><option>quote_required</option><option>stocked</option></select></label><button class="primary" type="submit">Create product</button></form></section>' +
      '<div class="hf-cards"><section class="hf-card"><h2>Products</h2><p class="hf-stat">' + esc(summary ? summary.products : "…") + '</p></section><section class="hf-card"><h2>Variants</h2><p class="hf-stat">' + esc(summary ? summary.variants : "…") + '</p></section><section class="hf-card"><h2>Categories</h2><p class="hf-stat">' + esc(summary ? summary.categories : "…") + '</p></section><section class="hf-card"><h2>Archived</h2><p class="hf-note">Hidden unless Include archived is on. The summary excludes archived products.</p></section></div>' +
      '<div class="hf-filters">' + chips +
      '<label>Status <select id="status"><option value="">All</option>' + ["development", "ready", "on_hold", "discontinued"].map(function (item) {
        return '<option' + (query.get("manufacturing_status") === item ? " selected" : "") + ">" + item + "</option>";
      }).join("") + '</select></label>' +
      '<label>Category <select id="category"><option value="">All</option>' + cats + '</select></label>' +
      '<label>Material <select disabled title="Material is not a product-list filter"><option>Not available</option></select></label>' +
      '<label><input id="archived" type="checkbox"' + (query.get("include_archived") === "1" ? " checked" : "") + "> Include archived</label>" +
      '<button type="button" id="clear">Clear filters</button></div>' +
      '<div class="hf-split"><section class="hf-panel"><div class="hf-table-wrap"><table><thead><tr><th><button type="button" data-sort="name">Product</button></th><th><button type="button" data-sort="code">SKU</button></th><th>Category</th><th><button type="button" data-sort="variant_count">Variants</button></th><th>Inventory</th><th><button type="button" data-sort="manufacturing_status">Status</button></th><th><button type="button" data-sort="updated_at">Updated</button></th><th>Open</th></tr></thead><tbody>' +
      (body || '<tr><td colspan="8">No products match these filters.</td></tr>') +
      '</tbody></table></div><p class="hf-note">Showing ' + (visible.length ? ((page - 1) * pageSize + 1) + "–" + Math.min(page * pageSize, visible.length) : "0") + " of " + visible.length + "</p>" +
      '<div class="hf-actions"><button type="button" id="prev"' + (page <= 1 ? " disabled" : "") + '>Previous</button><span>Page ' + page + " of " + pages + '</span><button type="button" id="next"' + (page >= pages ? " disabled" : "") + ">Next</button></div></section>" +
      '<aside class="hf-panel" id="preview"><p class="hf-muted">Loading the selected product.</p></aside></div>';
    document.getElementById("hf-q").value = query.get("q") || "";
    document.getElementById("create-product").addEventListener("submit", function (event) {
      event.preventDefault();
      var form = event.target;
      HoodooShell.send("/api/mfg/products", { body: JSON.stringify({ category_id: form.category_id.value, code: form.code.value, name: form.name.value, product_type: form.product_type.value, fulfillment_type: form.fulfillment_type.value }) }).then(function (result) {
        var note = document.getElementById("create-result");
        if (!result.ok) { note.textContent = result.status + " " + HoodooShell.detail(result.body); return; }
        location.href = "/forge/products/" + encodeURIComponent(result.body.id);
      });
    });
    bindList();
    loadPreview();
  }

  function bindList() {
    main.querySelectorAll("[data-org]").forEach(function (button) {
      button.addEventListener("click", function () { setQuery("organization", button.getAttribute("data-org")); });
    });
    main.querySelector("#status").addEventListener("change", function () { setQuery("manufacturing_status", this.value); });
    main.querySelector("#category").addEventListener("change", function () { setQuery("category_id", this.value); });
    main.querySelector("#archived").addEventListener("change", function () {
      var query = params();
      if (this.checked) query.set("include_archived", "1");
      else query.delete("include_archived");
      location.search = query.toString();
    });
    main.querySelector("#clear").addEventListener("click", function () { location.href = "/forge/products?view=records&organization=all"; });
    main.querySelector("#prev").addEventListener("click", function () { page -= 1; renderList(); });
    main.querySelector("#next").addEventListener("click", function () { page += 1; renderList(); });
    main.querySelectorAll("[data-sort]").forEach(function (button) {
      button.addEventListener("click", function () {
        var key = button.getAttribute("data-sort");
        sortDir = sortKey === key ? -sortDir : 1;
        sortKey = key;
        renderList();
      });
    });
    main.querySelectorAll("tr[data-id]").forEach(function (row) {
      row.addEventListener("click", function (event) {
        if (event.target.closest("a")) return;
        selected = row.getAttribute("data-id");
        renderList();
      });
    });
  }

  function loadPreview() {
    var box = document.getElementById("preview");
    if (!box || !selected) {
      if (box) box.innerHTML = '<p class="hf-empty">No product is selected.</p>';
      return;
    }
    HoodooShell.api("/api/mfg/products/" + encodeURIComponent(selected)).then(function (row) {
      var variants = (row.variants || []).length;
      var files = ((row.files || {}).effective || (row.files || {}).shared || []).length;
      box.innerHTML = previewBox(row) + '<h2>' + esc(row.name) + "</h2><p>" + esc(row.code) + " · " + statusChip(row) + "</p><p>" + esc(row.description || "No description is stored.") + "</p><p>Variants " + variants + ". Files " + files + ".</p><p>Inventory, price, and lead time are not recorded on this product.</p>" +
        '<p><a class="hf-btn primary" href="/forge/products/' + encodeURIComponent(row.id) + '">Open product</a></p>';
      paintThumbs(box);
    }).catch(function () {
      box.innerHTML = '<p class="hf-error">The selected product could not be loaded.</p>';
    });
  }

  function tabs(row, current) {
    var items = [
      ["overview", "Overview"],
      ["variants", "Variants & Sizing"],
      ["materials", "Materials & Colors"],
      ["directions", "Build Directions"],
      ["files", "Files & Artwork"],
      ["config", "3D Configurator"],
      ["registration", "Registration"]
    ];
    return '<nav class="hf-tabs" aria-label="Product sections">' + items.map(function (item) {
      return '<a class="hf-btn' + (item[0] === current ? " active" : "") + '" href="/forge/products/' + encodeURIComponent(row.id) + "?tab=" + item[0] + '">' + item[1] + "</a>";
    }).join("") + "</nav>";
  }

  function header(row) {
    var revision = (row.revisions || [])[0];
    var identity = row.permanent_id && row.permanent_id !== row.code ? esc(row.permanent_id) + " · " + esc(row.code) : esc(row.code);
    return '<p class="hf-crumb"><a href="/forge/products">Products</a> · ' + esc(row.name) + '</p><header class="hf-head"><div><div class="hf-product-title"><h1>' + esc(row.name) + '</h1>' + statusChip(row) + '</div><p class="hf-note">' + identity + ' · ' + stageName(row.organization_stage) + ' · Updated ' + when(row.updated_at) + (revision ? ' · Revision ' + esc(revision.revision_number) + ' is ' + esc(revision.status) : ' · No product revision is stored') + '</p></div>' +
      '<div class="hf-actions"><a class="hf-btn" href="/forge/products">Back to products</a><a class="hf-btn primary" href="#recorded-actions">Edit product</a><button type="button" disabled>Templates · Not available</button><button type="button" disabled>Duplicate · Not available</button></div></header>';
  }

  function overview(row) {
    var variants = row.variants || [];
    var files = ((row.files || {}).shared || []);
    return header(row) + tabs(row, "overview") +
      '<div class="hf-split"><section class="hf-panel">' + previewBox(row) + '<h2>Product details</h2><p>Name ' + esc(row.name) + "</p><p>Code " + esc(row.code) + "</p>" +
      (row.permanent_id ? "<p>Permanent identifier " + esc(row.permanent_id) + "</p>" : "<p>Permanent identifier Not assigned</p>") +
      (row.id_category_mismatch ? '<p class="hf-sizing-banner" style="margin-top:8px"><strong>ID / category mismatch</strong> — Permanent ID prefix does not match the registry category.</p>' : "") +
      (row.design_theme ? '<p class="hf-note"><strong>Concept:</strong> ' + esc(row.design_theme) + "</p>" : "") +
      (row.concept_preview || row.sizing_preview_path ? '<p class="hf-sizing-banner" style="margin-top:8px"><strong>PREVIEW</strong> — Web concept. Not production approved. Trademark pending; not for retail.</p>' : "") +
      (row.sizing_preview_path ? '<p><a class="hf-btn" href="' + esc(row.sizing_preview_path) + '">Full preview page</a></p>' : "") +
      "<p>" + lifecycleChip(row.lifecycle_stage) + " " + idStatusChip(row.id_status || (row.permanent_id ? "permanent" : (row.intake_id ? "provisional" : "unassigned"))) + "</p>" +
      "<p>Type " + esc(row.product_type || "Not recorded") + "</p><p>Manufacturing status " + esc(row.manufacturing_status || "Not recorded") + "</p><p>Organization " + esc(stageName(row.organization_stage)) + "</p><p>" + esc(row.description || "No description is stored.") + "</p>" +
      apparelSpec(row) +
      '<p class="hf-actions" id="forge-edit-anchor"></p></section>' +
      '<div><section class="hf-panel"><h2>Production</h2><p class="hf-note">Lead time, build method, and last build are not recorded.</p>' + (gauntlet(row) ? '<p class="hf-note">A revision-controlled CLO3D master can be stored as a product file. This screen does not generate geometry and does not change cutting files.</p>' : '') + '</section><section class="hf-panel"><h2>Inventory</h2><p class="hf-note">On hand, allocated, and available quantities are not recorded for this product. Catalog materials do not create stock.</p></section><section class="hf-panel"><h2>Records</h2><p>Variants ' + variants.length + ". Files " + files.length + ". Customers " + (row.customers || []).length + ".</p></section></div></div>" +
      '<section class="hf-panel" id="forge-change-log"><h2>Change history</h2><p class="hf-note">Loading…</p></section>' +
      '<section class="hf-panel" id="recorded-actions"><h2>Recorded actions</h2><p class="hf-note" id="action-result">Nothing has been submitted.</p>' +
      '<form id="edit-product" class="hf-actions"><label>Description <input name="description" value="' + esc(row.description || "") + '"></label><button class="primary" type="submit">Save description</button></form>' +
      '<form id="stage-product" class="hf-actions"><label>Organization <select name="stage"><option value="production">Production</option><option value="in_work">In Work</option><option value="archive">Archive</option></select></label><button type="submit">Save stage</button></form>' +
      '<form id="add-option" class="hf-actions"><label>Option code <input name="code" required></label><label>Option name <input name="name" required></label><button type="submit">Add option</button></form>' +
      '<form id="add-variant" class="hf-actions"><label>Variant SKU <input name="sku" required></label><label>Description <input name="description"></label><button type="submit">Add variant</button></form>' +
      '<form id="add-bom" class="hf-actions"><label>BOM name <input name="name" value="Bill of materials"></label><button type="submit">Create BOM</button></form>' +
      '<form id="add-revision" class="hf-actions"><label>Revision notes <input name="change_notes"></label><button type="submit">Create revision</button></form>' +
      '<form id="add-file" class="hf-actions"><label>Folder <input name="folder" required placeholder="Existing product folder"></label><label>Role <select name="role"><option>clo3d</option><option>pattern</option><option>lightburn</option><option>cutting</option><option>artwork</option><option>photograph</option><option>material</option><option>instruction</option><option>quality</option><option>specification</option><option>costing</option><option>other</option></select></label><label>File <input name="upload" type="file" required></label><button type="submit">Upload file</button></form>' +
      '<form id="add-work" class="hf-actions"><label>Quantity <input name="quantity" value="1"></label><label>Origin <select name="origin"><option>prototype</option><option>replenishment</option><option>sample</option><option>rework</option><option>sales_order</option></select></label><button type="submit">Create work order</button></form>' +
      '<form id="release-product" class="hf-actions"><button type="submit">Request manufacturing release</button></form>' +
      '<p class="hf-note">A manufacturing release is refused until the current revision is approved and its checklist and file versions pass. Customer proof approval is a separate record and is not stored. Uploading a file does not change a cutting file that is already stored.</p></section>';
  }

  function variants(row) {
    var body = (row.variants || []).map(function (variant) {
      var options = (variant.options || []).map(function (option) { return esc(option.option) + ": " + esc(option.value); }).join(", ") || "No options stored";
      return "<tr><td>" + esc(variant.sku || "No SKU") + "</td><td>" + esc(variant.description || "No description") + "</td><td>" + options + "</td><td>" + chip(variant.active ? "Active" : "Inactive", variant.active ? "ok" : "na") + "</td><td>" + chip("Not recorded", "na") + "</td></tr>";
    }).join("");
    var sizing = row.sizing_preview_path
      ? "Body and flat measurements are on the customer sizing preview (not production approved)."
      : gauntlet(row)
        ? "Ultimate Paw Covers are snowmachine handlebar gauntlets. Garment sizes are not applied. No gauntlet measurements are stored on this record."
        : "Body and flat measurements are not stored on this product. Missing sizes stay unset.";
    var sizingPanel = row.sizing_preview_path
      ? '<section class="hf-panel"><h2>Size chart</h2><p class="hf-note">Measurements come from the Dropbox customer chart (revision on chart). Add-to-cart disabled.</p>' +
        '<p class="hf-actions"><a class="hf-btn" href="' + esc(row.sizing_preview_path) + '">Open full preview</a></p>' +
        '<div id="hf-sizing-chart"></div></section>'
      : "";
    var optionList = (row.options || []).map(function (option) {
      var values = (option.values || []).map(function (value) {
        return '<label><input type="checkbox" name="option_value_ids" value="' + esc(value.id) + '"> ' + esc(value.label) + "</label>";
      }).join(" ") || '<span class="hf-note">No values stored</span>';
      return "<li><strong>" + esc(option.code) + " · " + esc(option.name) + "</strong> " + values + "</li>";
    }).join("");
    var optionChoices = (row.options || []).map(function (option) {
      return '<option value="' + esc(option.id) + '">' + esc(option.name) + "</option>";
    }).join("");
    return header(row) + tabs(row, "variants") +
      '<section class="hf-panel"><h2>Variants</h2><div class="hf-table-wrap"><table><thead><tr><th>SKU</th><th>Description</th><th>Options</th><th>Status</th><th>Inventory / price</th></tr></thead><tbody>' +
      (body || '<tr><td colspan="5">No variants are stored.</td></tr>') + "</tbody></table></div><p class=\"hf-note\">" + sizing + ' <a href="/forge/fit">Open stored fit records</a></p>' + sizingPanel +
      (optionList ? "<ul>" + optionList + "</ul>" : '<p class="hf-empty">No product options are stored. Add an option from the product overview.</p>') +
      '<p class="hf-note" id="variant-result">A variant stores the selected option values. Garment sizes are not created here.</p>' +
      (optionChoices ? '<form id="add-value" class="hf-actions"><label>Option <select name="option_id" required>' + optionChoices + '</select></label><label>Value code <input name="code" required></label><label>Label <input name="label" required></label><button type="submit">Add option value</button></form>' : "") +
      '<form id="add-variant-values" class="hf-actions"><label>Variant SKU <input name="sku" required></label><label>Description <input name="description"></label><button class="primary" type="submit">Add variant</button></form></section>';
  }

  function materials(row, boms) {
    var bills = (boms || []).map(function (bom) {
      var lines = (bom.lines || []).map(function (line) {
        return "<li>" + esc(line.description) + " · quantity " + esc(line.quantity) + " · " + esc(line.role) + "</li>";
      }).join("");
      return "<section><h3>" + esc(bom.name) + "</h3><p>Revision " + esc(bom.revision) + " · " + esc(bom.status) + "</p>" + (lines ? "<ul>" + lines + "</ul>" : '<p class="hf-empty">This bill has no lines.</p>') +
        '<form class="hf-actions bom-line"><input type="hidden" name="bom_id" value="' + esc(bom.id) + '"><label>Line <input name="description" required></label><label>Quantity <input name="quantity" value="1" required></label><label>Component product <select name="component_product_id"><option value="">None</option></select></label><button type="submit">Add bill line</button></form></section>';
    }).join("");
    return header(row) + tabs(row, "materials") +
      '<section class="hf-panel"><h2>Materials, thread, and colors</h2><p>' + esc(row.name) + '</p><div id="bom-result">' + (boms ? (bills || '<p class="hf-empty">No bill of materials is stored.</p>') : '<p class="hf-empty">The bill of materials is not available to this account.</p>') + '</div><p class="hf-note">A bill line needs a stored component product or a stored inventory item. This form uses a component product. Thread, colorway, supplier, and cost are not stored on the product. Unknown cost stays unknown. Inventory stock is separate.</p><p><a class="hf-btn" href="?tab=overview#recorded-actions">Create a bill</a> <a class="hf-btn" href="/forge/materials">Open the materials library</a> <a class="hf-btn" href="/forge/cost">Open stored costs</a></p><button type="button" disabled>Save color selections · Not available</button></section>';
  }

  function files(row) {
    var list = ((row.files || {}).effective || (row.files || {}).shared || []);
    var groups = {};
    list.forEach(function (file) {
      var role = file.role || "unassigned";
      groups[role] = groups[role] || [];
      groups[role].push(file);
    });
    var roles = Object.keys(groups).sort();
    var tree = roles.map(function (role) {
      return "<li><strong>" + esc(role) + "</strong> (" + groups[role].length + ")<ul>" + groups[role].map(function (file) {
        var name = esc(file.title || "Untitled");
        var href = file.version_id && !file.missing ? "/api/mfg/file-versions/" + encodeURIComponent(file.version_id) + "/content" : "";
        var link = href ? '<a href="' + href + '">' + name + "</a>" : name;
        var preview = href && String(file.mime_type || "").indexOf("image/") === 0
          ? '<img alt="' + name + '" src="' + href + '" style="display:block;max-width:160px;max-height:120px;margin-top:6px">'
          : "";
        return "<li>" + link + preview + " · file status " + esc(file.status || "Not recorded") + " · stage " + esc(file.organization_stage || "Not staged") + (file.missing ? " · file missing" : "") + "</li>";
      }).join("") + "</ul></li>";
    }).join("");
    var revisions = (row.revisions || []).map(function (revision) {
      return "<li>Revision " + esc(revision.revision_number) + " · " + esc(revision.status) + " · " + when(revision.created_at) + "</li>";
    }).join("") || "<li>No product revision is stored.</li>";
    return header(row) + tabs(row, "files") +
      '<div class="hf-split"><section class="hf-panel"><h2>Files</h2>' + (tree ? "<ul>" + tree + "</ul>" : '<p class="hf-empty">No files are linked to this product.</p>') +
      '<p class="hf-note">A filename opens the authorized download for that stored version. Product revision and file status stay separate. Connector applications are not operational.</p></section>' +
      '<section class="hf-panel"><h2>Product revisions</h2><ul>' + revisions + "</ul><p class=\"hf-note\">This list does not approve or release the product.</p></section></div>";
  }

  function configSectionNav(ready) {
    var sections = (ready && ready.sections) || [];
    return sections.map(function (section, index) {
      return '<button type="button" data-config-section="' + esc(section.id) + '"' + (index === 0 ? ' class="is-on"' : "") + ">" +
        esc(section.label) + ' <span aria-hidden="true">' + esc(section.status) + "</span></button>";
    }).join("") || "<p class=\"hf-note\">No dashboard sections.</p>";
  }

  function configurator(row, ready) {
    var status = !ready ? "not_configured" : (ready.readiness_status || ready.state || "development");
    var statusLabel = pretty(status.replace(/_/g, " "));
    var score = ready && typeof ready.readiness_score === "number" ? ready.readiness_score : 0;
    var views = (ready && ready.model_revisions && ready.model_revisions.length ? ["Front", "Back", "Left", "Right", "Detail"] : []).map(function (name) {
      return '<button type="button" data-view="' + name + '" aria-pressed="false">' + name + "</button>";
    }).join("");
    var options = ((ready && ready.options) || []).map(function (option) {
      return "<li>" + esc(option.code) + " · " + esc(option.name) + "</li>";
    }).join("");
    var setup = ready && ready.id
      ? '<form id="config-option" class="hf-actions"><label>Option code <input name="code" required></label><label>Option name <input name="name" required></label><label>Price change <input name="price_delta" value="0"></label><button type="submit">Add configurator option</button></form>' +
        '<form id="config-design" class="hf-actions"><label>Customer <select name="customer_id" required><option value="">Loading customers</option></select></label><label>Design name <input name="name" required></label><label>Saved design ID <input name="saved_design_id"></label><button type="button" data-restore>Restore design</button><button type="submit">Save design</button></form>' +
        '<p class="hf-note">A saved design does not consume inventory, send email, or publish the configurator. Price change 0 is stored as zero. Leave it only when there is no price difference.</p>'
      : '<form id="config-create" class="hf-actions"><button class="primary" type="submit">Create options configuration</button></form><p class="hf-note">This creates an unpublished options configuration. It does not store a base price and it does not load a model.</p>';
    var model = ready && ready.model_stored
      ? "A model reference is stored."
      : "No 3D model is stored for this product.";
    return header(row) + tabs(row, "config") +
      '<section class="hf-panel"><motion-div class="hf-config-head"><motion-div><h2>3D Configurator</h2><p id="config-result">Status ' + esc(statusLabel) +
      " · Mode " + esc((ready && ready.mode) || "none") + " · Published " + (ready && ready.published ? "yes" : "no") + ".</p></motion-div>" +
      '<p class="hf-config-score" aria-label="Readiness score">' + score + '<span class="hf-note"> / 100</span></p></motion-div>' +
      '<motion-div class="hf-config-workspace"><nav class="hf-config-nav" aria-label="Configurator sections">' + configSectionNav(ready) +
      '</nav><motion-div class="hf-config-stage">' +
      '<div class="hf-preview" id="view-label">' + model + '</div><div class="hf-views" role="group" aria-label="Named views">' + views + "</div>" +
      '<p class="hf-note" id="view-note" role="status"></p><div id="model-controls"></div>' +
      (options ? "<ul>" + options + "</ul>" : "<p>No configurator options are stored.</p>") + setup +
      '</motion-div><aside class="hf-config-props" id="config-props"><h3>Section</h3><p id="config-section-note">Select a section. Materials, templates and manufacturing mapping use the shared engine and are not finished in this build.</p></aside></motion-div>' +
      '<form id="config-panel-add" class="hf-actions"><label>Zone name <input name="name" required></label><label>Material slot <input name="material_slot" required></label><label>Zone code <input name="zone_code"></label><button type="submit">Add zone panel</button></form>' +
      '<button type="button" class="hf-btn" id="config-validate-publish">Validate for publish</button>' +
      '<a class="hf-btn" id="config-customer-preview" href="/shop-configure.html?product_id=' + encodeURIComponent(row.id) + '" target="_blank" rel="noopener">Open shop preview</a>' +
      '<p class="hf-note">Staff-only publications load via staff snapshot when you are signed in to Forge.</p>' +
      '<form id="config-publish" class="hf-actions"><label><input type="checkbox" name="storefront_visible"> Storefront visible</label><button class="primary" type="submit">Publish configurator revision</button></form>' +
      (ready && ready.publications && ready.publications.length ? "<p class=\"hf-note\">Publications: " + ready.publications.map(function (p) { return "r" + p.revision + (p.storefront_visible ? " (live)" : ""); }).join(", ") + "</p>" : "") +
      '<div class="hf-actions"><button type="button" disabled>Share · Not available</button></div>' +
      "<p class=\"hf-note\">" + (gauntlet(row) ? "Ultimate Paw Covers: snowmachine handlebar gauntlets. UPC models use shell, cuff and binding zones." : "Reuse the shared configurator engine. Do not hard-code garment-only behavior on this page.") + "</p></section>"
        .replace(/<motion-div/g, "<div").replace(/<\/motion-div>/g, "</div>");
  }

  function report(result) {
    var node = document.getElementById("action-result");
    if (!node) return;
    var saved = result.body && result.body.number ? result.body.number + " · " + (result.body.status || "saved") : HoodooShell.detail(result.body);
    node.textContent = result.ok ? saved : (result.status + " " + HoodooShell.detail(result.body));
  }

  function bindActions(row) {
    var stage = document.querySelector("#stage-product select");
    if (stage && row.organization_stage) stage.value = row.organization_stage;
    document.getElementById("edit-product").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/products/" + row.id, { method: "PATCH", body: JSON.stringify({ description: event.target.description.value }) }).then(function (result) {
        report(result);
        if (result.ok) location.reload();
      });
    });
    document.getElementById("stage-product").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/products/" + row.id + "/organization-stage", { method: "PATCH", body: JSON.stringify({ stage: event.target.stage.value }) }).then(report);
    });
    document.getElementById("add-option").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/products/" + row.id + "/options", { method: "POST", body: JSON.stringify({ code: event.target.code.value, name: event.target.name.value }) }).then(function (result) {
        report(result);
        if (result.ok) location.reload();
      });
    });
    document.getElementById("add-variant").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/products/" + row.id + "/variants", { method: "POST", body: JSON.stringify({ sku: event.target.sku.value, description: event.target.description.value, option_value_ids: [] }) }).then(function (result) {
        report(result);
        if (result.ok) location.reload();
      });
    });
    document.getElementById("add-bom").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/costing/boms", { method: "POST", body: JSON.stringify({ product_id: row.id, name: event.target.name.value }) }).then(report);
    });
    document.getElementById("add-revision").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/products/" + row.id + "/revisions", { method: "POST", body: JSON.stringify({ change_notes: event.target.change_notes.value }) }).then(function (result) {
        report(result);
        if (result.ok) location.reload();
      });
    });
    document.getElementById("add-file").addEventListener("submit", function (event) {
      event.preventDefault();
      var data = new FormData(event.target);
      HoodooShell.send("/api/mfg/products/" + row.id + "/files", { method: "POST", body: data }).then(report);
    });
    document.getElementById("add-work").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/production/orders", { method: "POST", body: JSON.stringify({ product_id: row.id, origin: event.target.origin.value, quantity: event.target.quantity.value }) }).then(report);
    });
    document.getElementById("release-product").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/products/" + row.id + "/releases/manufacturing", { method: "POST", body: JSON.stringify({ notes: null }) }).then(report);
    });
  }

  function bindVariantForms(row) {
    var note = document.getElementById("variant-result");
    var valueForm = document.getElementById("add-value");
    if (valueForm) {
      valueForm.addEventListener("submit", function (event) {
        event.preventDefault();
        HoodooShell.send("/api/mfg/products/" + row.id + "/options/" + event.target.option_id.value + "/values", { body: JSON.stringify({ code: event.target.code.value, label: event.target.label.value }) }).then(function (result) {
          if (!result.ok) { note.textContent = result.status + " " + HoodooShell.detail(result.body); return; }
          location.reload();
        });
      });
    }
    document.getElementById("add-variant-values").addEventListener("submit", function (event) {
      event.preventDefault();
      var selected = Array.prototype.map.call(main.querySelectorAll("input[name=option_value_ids]:checked"), function (input) { return input.value; });
      HoodooShell.send("/api/mfg/products/" + row.id + "/variants", { body: JSON.stringify({ sku: event.target.sku.value, description: event.target.description.value, option_value_ids: selected }) }).then(function (result) {
        if (!result.ok) { note.textContent = result.status + " " + HoodooShell.detail(result.body); return; }
        location.reload();
      });
    });
  }

  function bindBomLines(row) {
    var note = document.getElementById("bom-result");
    HoodooShell.api("/api/mfg/products?include_archived=false").then(function (products) {
      var options = (products || []).filter(function (product) { return String(product.id) !== String(row.id); }).map(function (product) {
        return '<option value="' + esc(product.id) + '">' + esc(product.code) + " · " + esc(product.name) + "</option>";
      }).join("");
      main.querySelectorAll("select[name=component_product_id]").forEach(function (select) {
        select.insertAdjacentHTML("beforeend", options);
      });
    }).catch(function () {});
    main.querySelectorAll(".bom-line").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        event.preventDefault();
        if (!form.component_product_id.value) {
          note.insertAdjacentHTML("afterbegin", '<p class="hf-error">Choose a stored component product. An inventory item is not selected on this form.</p>');
          return;
        }
        HoodooShell.send("/api/mfg/costing/boms/" + form.bom_id.value + "/lines", { body: JSON.stringify({ description: form.description.value, quantity: form.quantity.value, component_product_id: form.component_product_id.value, role: "material" }) }).then(function (result) {
          if (!result.ok) {
            note.insertAdjacentHTML("afterbegin", '<p class="hf-error">' + esc(result.status + " " + HoodooShell.detail(result.body)) + "</p>");
            return;
          }
          location.reload();
        });
      });
    });
  }

  function bindViews() {
    main.querySelectorAll("[data-view]").forEach(function (button) {
      button.addEventListener("click", function () {
        main.querySelectorAll("[data-view]").forEach(function (other) { other.setAttribute("aria-pressed", "false"); });
        button.setAttribute("aria-pressed", "true");
        document.getElementById("view-note").textContent = "Named view: " + button.getAttribute("data-view") + ". No model is loaded.";
      });
    });
  }

  function bindModelRevisions(models) {
    if (!models || !models.length) return {revisionId: null, colors: {}};
    var info = {revisionId: null, colors: {}};
    var control = document.getElementById("model-controls");
    var host = document.getElementById("view-label");
    var note = document.getElementById("view-note");
    var choices = document.createElement("select");
    choices.setAttribute("aria-label", "Model revision");
    models.forEach(function (model) {
      choices.appendChild(new Option((model.test ? "TEST · " : "") + model.family + " revision " + model.revision, model.id));
    });
    control.appendChild(choices);
    var colors = document.createElement("div");
    colors.className = "hf-actions";
    control.appendChild(colors);
    var request;
    var preview;
    var artwork;
    var placementForm;
    var artworkRequest = 0;
    var headers = {Authorization: "Bearer " + HoodooApi.getToken()};

    function clearArtwork() {
      artworkRequest += 1;
      if (artwork) artwork.close();
      artwork = null;
      info.placement = null;
    }

    function drawArtwork(version) {
      if (!artwork || !placementForm || !preview) return;
      var fields = placementForm.elements;
      var model = models.find(function (item) { return item.id === choices.value; });
      var region = fields.region.value;
      var placement = {
        artwork_version_id: version, region: region, zone: model.artwork_regions[region].zone,
        x: Number(fields.x.value), y: Number(fields.y.value),
        scale: Number(fields.scale.value), rotation: Number(fields.rotation.value)
      };
      preview.artwork(artwork, placement);
      info.placement = placement;
    }

    function buildPlacementControls(model, lib, signal) {
      if (!Object.keys(model.artwork_regions || {}).length) return;
      control.insertAdjacentHTML("beforeend",
        '<form id="model-artwork" class="hf-actions"><label>Artwork version ID <input name="artwork_version" required></label>' +
        '<label>Artwork region <select name="region"></select></label>' +
        '<label>Horizontal position <input name="x" type="range" min="0" max="1" step="0.01" value="0.5"></label>' +
        '<label>Vertical position <input name="y" type="range" min="0" max="1" step="0.01" value="0.5"></label>' +
        '<label>Artwork scale <input name="scale" type="range" min="0.01" max="1" step="0.01" value="0.5"></label>' +
        '<label>Artwork rotation <input name="rotation" type="range" min="-180" max="180" step="1" value="0"></label>' +
        '<button type="submit">Load artwork</button><button type="button" data-clear>Remove artwork</button><p role="status"></p></form>');
      placementForm = control.querySelector("#model-artwork");
      var form = placementForm;
      var status = form.querySelector("[role=status]");
      Object.keys(model.artwork_regions).forEach(function (region) {
        form.elements.region.appendChild(new Option(region, region));
      });
      form.querySelector("[data-clear]").addEventListener("click", function () {
        clearArtwork();
        preview.artwork(null, null);
        form.elements.artwork_version.value = "";
        status.textContent = "Artwork removed.";
      });
      form.addEventListener("input", function (event) {
        if (event.target === form.elements.artwork_version || !info.placement) return;
        try {
          drawArtwork(info.placement.artwork_version_id);
        } catch (error) {
          status.textContent = error.message;
        }
      });
      info.loadArtwork = async function (version) {
        var active = ++artworkRequest;
        status.textContent = "Loading artwork…";
        try {
          var image = await lib.artworkImage(HoodooApi.apiUrl("/mfg/file-versions/" + encodeURIComponent(version) + "/content"), headers, signal);
          if (signal.aborted || active !== artworkRequest) { image.close(); return; }
          if (artwork) artwork.close();
          artwork = image;
          info.placement = null;
          preview.artwork(null, null);
          drawArtwork(version);
          status.textContent = "Artwork loaded.";
        } catch (error) {
          if (!signal.aborted && active === artworkRequest) status.textContent = error.message;
        }
      };
      form.addEventListener("submit", function (event) {
        event.preventDefault();
        info.loadArtwork(form.elements.artwork_version.value.trim());
      });
    }

    async function load() {
      if (request) request.abort();
      clearArtwork();
      if (placementForm) placementForm.remove();
      placementForm = info.loadArtwork = null;
      request = new AbortController();
      var signal = request.signal;
      var model = models.find(function (item) { return item.id === choices.value; });
      info.revisionId = null;
      info.colors = {};
      preview = null;
      colors.replaceChildren();
      host.textContent = "Loading model…";
      note.textContent = model.test ? "TEST model · Development preview" : "Loading stored model revision.";
      try {
        var lib = await import("/js/mfg-glb-preview.js");
        var current = await lib.modelPreview(host, "/api/mfg/configurator/model-revisions/" + model.id + "/content", model, headers, signal);
        if (!current || signal.aborted) return;
        preview = current;
        info.revisionId = model.id;
        note.textContent = model.test ? "TEST model · Development preview" : "Model revision " + model.revision;
        Object.keys(model.zones).forEach(function (zone) {
          var label = document.createElement("label");
          label.textContent = zone + " color";
          var input = document.createElement("input");
          input.type = "color";
          input.dataset.zone = zone;
          input.value = preview.initialColor(zone);
          info.colors[zone] = input.value;
          input.addEventListener("input", function () {
            info.colors[zone] = input.value;
            preview.color(zone, input.value);
          });
          label.appendChild(input);
          colors.appendChild(label);
        });
        buildPlacementControls(model, lib, signal);
        if (info.pickDispose) info.pickDispose();
        info.lastPick = null;
        info.pickDispose = preview.enableMaterialPick(function (hit) {
          info.lastPick = hit.materialName || hit.meshName;
          note.textContent = "Picked " + info.lastPick + (hit.meshName && hit.materialName !== hit.meshName ? " · mesh " + hit.meshName : "") + ".";
          var slot = document.querySelector("#config-panel-add input[name=material_slot]");
          if (slot) slot.value = hit.materialName || hit.meshName;
          var lastMesh = document.getElementById("config-last-mesh");
          if (lastMesh) lastMesh.value = hit.meshName || hit.materialName;
        });
      } catch (error) {
        if (signal.aborted) return;
        host.textContent = error.message || "The model could not be displayed.";
        note.textContent = "Model preview unavailable.";
      }
    }
    info.restore = async function (design) {
      if (!models.some(function (model) { return model.id === design.asset_revision_id; })) {
        throw new Error("The saved design's model revision is unavailable.");
      }
      choices.value = design.asset_revision_id;
      await load();
      if (info.revisionId !== design.asset_revision_id) throw new Error("The saved model could not be restored.");
      var savedColors = design.selections.colors || {};
      colors.querySelectorAll("input").forEach(function (input) {
        var zone = input.dataset.zone;
        if (!savedColors[zone]) return;
        input.value = savedColors[zone];
        input.dispatchEvent(new Event("input"));
      });
      var placement = design.selections.artwork_placement;
      if (placement && placement.artwork_version_id) {
        if (!placementForm) throw new Error("The saved artwork region is unavailable.");
        placementForm.elements.artwork_version.value = placement.artwork_version_id;
        ["region", "x", "y", "scale", "rotation"].forEach(function (key) {
          placementForm.elements[key].value = placement[key] ?? 0;
        });
        await info.loadArtwork(placement.artwork_version_id);
        if (!info.placement) throw new Error("The exact artwork revision could not be restored.");
      }
    };
    choices.addEventListener("change", load);
    main.querySelectorAll("[data-view]").forEach(function (button) {
      button.addEventListener("click", function () {
        if (preview) preview.view(button.dataset.view);
      });
    });
    window.addEventListener("pagehide", function (event) {
      if (!event.persisted) { if (request) request.abort(); clearArtwork(); }
    });
    load();
    return info;
  }

  function bindConfigurator(row, ready) {
    var modelSelection = bindModelRevisions(ready && ready.model_revisions);
    var note = document.getElementById("config-result");
    var sectionNote = document.getElementById("config-section-note");
    main.querySelectorAll("[data-config-section]").forEach(function (button) {
      button.addEventListener("click", function () {
        main.querySelectorAll("[data-config-section]").forEach(function (other) { other.classList.remove("is-on"); });
        button.classList.add("is-on");
        var id = button.getAttribute("data-config-section");
        var match = (ready && ready.sections || []).find(function (section) { return section.id === id; });
        if (!sectionNote || !match) return;
        var extra = "";
        if (id === "materials" && ready && ready.panels && ready.panels.length) {
          extra = "<ul>" + ready.panels.map(function (panel) {
            var mat = panel.materials && panel.materials.default;
            var label = mat ? esc(mat.material_name + (mat.color_name ? " · " + mat.color_name : "")) : "no material assigned";
            return "<li>" + esc(panel.name || panel.zone_code || "Zone") + " — " + label +
              "<form class=\"hf-actions\" data-panel-material=\"" + esc(panel.id) + "\">" +
              "<label>Material variant ID <input name=\"material_variant_id\" placeholder=\"uuid\"></label>" +
              "<button type=\"submit\">Assign</button></form></li>";
          }).join("") + "</ul><p class=\"hf-note\">Use a variant ID from <a href=\"/forge/materials\">Material Library</a>. Supplier costs are not shown here.</p>";
        }
        if (id === "zones") {
          var panelOpts = (ready.panels || []).map(function (panel) {
            return '<option value="' + esc(panel.id) + '">' + esc(panel.name) + "</option>";
          }).join("");
          extra = "<p class=\"hf-note\">Click a mesh in the 3D viewport to pick a material slot. Assign the last pick to a stored panel below.</p>" +
            (panelOpts ? '<form id="config-mesh-assign" class="hf-actions"><label>Panel <select name="panel_id" required>' + panelOpts +
            '</select></label><label>Mesh / material label <input name="mesh_name" id="config-last-mesh"></label><button type="submit">Append mesh to panel</button></form>' : "") +
            "<ul>" + (ready.panels || []).map(function (panel) {
            var meshes = (panel.mesh_names || []).join(", ");
            return "<li>" + esc(panel.name) + " · slot " + esc(panel.material_slot || "") + " · zone " + esc(panel.zone_code || "") +
              (meshes ? " · meshes " + esc(meshes) : "") + "</li>";
          }).join("") + "</ul>";
        }
        if (id === "publishing" && ready && ready.publications) {
          extra = "<p>Revisions: " + ready.publications.length + ". Storefront visible: " + (ready.storefront_visible ? "yes" : "no") + ".</p>";
        }
        sectionNote.innerHTML = match.label + " — " + pretty(match.status) + ". " +
          (match.status === "missing" ? "Not implemented or no records stored yet." :
            "Use the viewport and forms in the center column.") + extra;
        var meshForm = sectionNote.querySelector("#config-mesh-assign");
        if (meshForm) {
          meshForm.addEventListener("submit", function (event) {
            event.preventDefault();
            var panelId = meshForm.elements.panel_id.value;
            var mesh = meshForm.elements.mesh_name.value.trim();
            if (!mesh) return;
            HoodooShell.send("/api/mfg/configurator/panels/" + encodeURIComponent(panelId) + "/meshes", {
              body: JSON.stringify({ mesh_name: mesh })
            }).then(function (result) {
              note.textContent = result.ok ? "Mesh stored on panel." : (result.status + " " + HoodooShell.detail(result.body));
              if (result.ok) setTimeout(function () { location.reload(); }, 400);
            });
          });
        }
        sectionNote.querySelectorAll("[data-panel-material]").forEach(function (form) {
          form.addEventListener("submit", function (event) {
            event.preventDefault();
            var panelId = form.getAttribute("data-panel-material");
            var vid = form.elements.material_variant_id.value.trim();
            if (!vid) return;
            HoodooShell.send("/api/mfg/configurator/panels/" + encodeURIComponent(panelId) + "/material", {
              method: "PATCH",
              body: JSON.stringify({ material_variant_id: vid })
            }).then(function (result) {
              note.textContent = result.ok ? "Material assigned." : (result.status + " " + HoodooShell.detail(result.body));
              if (result.ok) setTimeout(function () { location.reload(); }, 400);
            });
          });
        });
      });
    });
    var create = document.getElementById("config-create");
    if (create) {
      create.addEventListener("submit", function (event) {
        event.preventDefault();
        HoodooShell.send("/api/mfg/configurator", { body: JSON.stringify({ product_id: row.id, mode: "options" }) }).then(function (result) {
          if (!result.ok) { note.textContent = result.status + " " + HoodooShell.detail(result.body); return; }
          location.reload();
        });
      });
      return;
    }
    var customers = document.querySelector("#config-design select[name=customer_id]");
    HoodooShell.api("/api/mfg/sales/customers").then(function (payload) {
      var rows = payload.customers || [];
      customers.innerHTML = rows.length ? rows.map(function (item) { return '<option value="' + esc(item.id) + '">' + esc(item.name) + "</option>"; }).join("") : '<option value="">No customers are stored</option>';
    }).catch(function () {
      customers.innerHTML = '<option value="">Customer list is not available to this account</option>';
    });
    var panelForm = document.getElementById("config-panel-add");
    if (panelForm) {
      panelForm.addEventListener("submit", function (event) {
        event.preventDefault();
        HoodooShell.send("/api/mfg/configurator/" + ready.id + "/panels", {
          body: JSON.stringify({
            name: event.target.name.value,
            material_slot: event.target.material_slot.value,
            zone_code: event.target.zone_code.value || null
          })
        }).then(function (result) {
          if (!result.ok) { note.textContent = result.status + " " + HoodooShell.detail(result.body); return; }
          location.reload();
        });
      });
    }
    var validateBtn = document.getElementById("config-validate-publish");
    if (validateBtn) {
      validateBtn.addEventListener("click", function () {
        var storefront = !!document.querySelector("#config-publish input[name=storefront_visible]")?.checked;
        HoodooShell.send("/api/mfg/configurator/" + ready.id + "/validate-publish", {
          body: JSON.stringify({ storefront_visible: storefront })
        }).then(function (result) {
          if (!result.ok) { note.textContent = result.status + " " + HoodooShell.detail(result.body); return; }
          var body = result.body;
          note.textContent = body.ok ? "Ready to publish." : ("Blocked: " + (body.errors || []).join("; "));
        });
      });
    }
    var publishForm = document.getElementById("config-publish");
    if (publishForm) {
      publishForm.addEventListener("submit", function (event) {
        event.preventDefault();
        HoodooShell.send("/api/mfg/configurator/" + ready.id + "/publish", {
          body: JSON.stringify({ storefront_visible: !!event.target.storefront_visible.checked })
        }).then(function (result) {
          note.textContent = result.ok
            ? "Published revision " + result.body.revision + (result.body.storefront_visible ? " (storefront)" : " (staff only)")
            : (result.status + " " + HoodooShell.detail(result.body));
          if (result.ok) setTimeout(function () { location.reload(); }, 600);
        });
      });
    }
    document.getElementById("config-option").addEventListener("submit", function (event) {
      event.preventDefault();
      HoodooShell.send("/api/mfg/configurator/" + ready.id + "/options", { body: JSON.stringify({ code: event.target.code.value, name: event.target.name.value, price_delta: event.target.price_delta.value || "0" }) }).then(function (result) {
        if (!result.ok) { note.textContent = result.status + " " + HoodooShell.detail(result.body); return; }
        location.reload();
      });
    });
    var designForm = document.getElementById("config-design");
    var restored = null;
    customers.addEventListener("change", function () { restored = null; });
    designForm.querySelector("[data-restore]").addEventListener("click", async function () {
      var fields = designForm.elements;
      var id = fields.saved_design_id.value.trim();
      if (!id || !customers.value) { note.textContent = "Select the customer and enter a saved design ID."; return; }
      var button = this;
      var save = designForm.querySelector("[type=submit]");
      button.disabled = save.disabled = true;
      var customerId = customers.value;
      restored = null;
      try {
        var design = await HoodooShell.api("/api/mfg/configurator/designs/" + encodeURIComponent(id) + "?customer_id=" + encodeURIComponent(customerId));
        if (design.config_id !== ready.id) throw new Error("The saved design belongs to a different product.");
        if (design.asset_revision_id) {
          if (!modelSelection.restore) throw new Error("The saved design's model revision is unavailable.");
          await modelSelection.restore(design);
        }
        if (customers.value !== customerId) throw new Error("The selected customer changed during restoration.");
        fields.name.value = design.name;
        restored = design;
        note.textContent = "Restored configuration revision " + design.revision + ".";
      } catch (error) {
        note.textContent = error.message;
      } finally {
        button.disabled = save.disabled = false;
      }
    });
    designForm.addEventListener("submit", function (event) {
      event.preventDefault();
      if (!event.target.customer_id.value) { note.textContent = "A stored customer is required before a design can be saved."; return; }
      var optionIds = restored ? restored.selections.option_ids : (ready.options || []).map(function (option) { return option.id; });
      HoodooShell.send("/api/mfg/configurator/designs", { body: JSON.stringify({ config_id: ready.id, customer_id: event.target.customer_id.value, name: event.target.name.value, option_ids: optionIds, asset_revision_id: modelSelection.revisionId, colors: modelSelection.colors, artwork_placement: modelSelection.placement || null, prior_design_id: restored ? restored.id : null }) }).then(function (result) {
        if (result.ok) designForm.elements.saved_design_id.value = result.body.id;
        note.textContent = result.ok ? "Design saved · " + result.body.id : (result.status + " " + HoodooShell.detail(result.body));
      });
    });
  }

  function developmentLibrary(products, apparelOnly) {
    main.classList.add("hf-main", "hf-apparel-development");
    main.innerHTML = '<p class="hf-crumb"><a href="/forge/products">Products</a>' + (apparelOnly ? ' · Apparel' : '') + '</p>' +
      '<header class="hf-head"><h1>In Development</h1><nav class="hf-actions" aria-label="Product scope"><a class="hf-btn" href="/forge/products?view=development">All products</a><a class="hf-btn" href="/forge/products?view=apparel-development">Apparel</a></nav></header><div class="hf-filters" id="apparel-filters"></div><p id="apparel-count" class="hf-note"></p>' +
      '<section class="hf-panel"><div class="hf-table-wrap" role="region" aria-label="Development products" tabindex="0"><table class="hf-table"><thead><tr>' +
      '<th>Product</th><th>Classification</th><th>Priority</th><th>Status</th><th>Stage</th><th>Checklist</th><th>Blocker</th><th>Updated</th><th>Readiness</th>' +
      '</tr></thead><tbody id="apparel-rows"></tbody></table></div><p id="apparel-empty" class="hf-empty" hidden>No registered products match these filters.</p></section>';
    var columns = [
      ["Category", function (row) { return termLabel.category[row.classification.category] || row.classification.category; }],
      ["Type", function (row) { return termLabel.product_type[row.classification.product_type] || row.classification.product_type; }],
      ["Fit", function (row) { return row.classification.fit; }],
      ["Age group", function (row) { return row.classification.age_group; }],
      ["Stage", function (row) { return row.stage; }],
      ["Priority", function (row) { return row.priority; }],
      ["Readiness", function (row) { return row.ready ? "Ready" : "In development"; }]
    ];
    var filters = columns.map(function (column) {
      var label = document.createElement("label");
      label.textContent = column[0] + " ";
      var input = document.createElement("select");
      input.add(new Option("All", ""));
      var options = [...new Set(products.map(function (row) { return column[1](row); }).filter(Boolean).map(String))].sort();
      options.forEach(function (option) { input.add(new Option(option, option)); });
      input.addEventListener("change", paint);
      label.appendChild(input);
      main.querySelector("#apparel-filters").appendChild(label);
      return {input: input, value: column[1]};
    });
    function matchesDevelopmentQuery(row, query) {
      if (!query) return true;
      var classification = row.classification || {};
      var haystack = [row.name, row.permanent_id, row.work_state, row.stage, row.blocker,
        classification.category, termLabel.category[classification.category], classification.product_type,
        termLabel.product_type[classification.product_type], classification.fit, classification.age_group]
        .filter(Boolean).join(" ").toLowerCase();
      return haystack.indexOf(query) >= 0;
    }
    function paint() {
      var queryText = (params().get("q") || "").trim().toLowerCase();
      var visible = products.filter(function (row) {
        return matchesDevelopmentQuery(row, queryText) && filters.every(function (filter) { return !filter.input.value || filter.input.value === String(filter.value(row)); });
      });
      main.querySelector("#apparel-rows").innerHTML = visible.map(function (row) {
        var photo = row.has_thumbnail;
        return '<tr><td>' + (photo ? '<img hidden width="56" alt="" data-thumb="' + esc(row.permanent_id) + '">' : '') +
          '<a href="/forge/products/' + encodeURIComponent(row.id) + '">' + esc(row.name) + '</a><br>' + esc(row.permanent_id) +
          '</td><td>' + esc([termLabel.product_type[row.classification.product_type] || row.classification.product_type, row.classification.fit, row.classification.age_group].filter(Boolean).join(" · ")) +
          '</td><td>' + esc(row.priority ?? "Unprioritized") + '</td><td>' + esc(row.work_state) + '</td><td>' + esc(row.stage) +
          '</td><td>' + esc(row.progress == null ? "No requirements" : row.progress + "% · " + row.missing + " remaining") +
          '</td><td>' + esc(row.blocker || "None recorded") + '</td><td>' + when(row.updated_at) +
          '</td><td>' + (row.ready ? "Ready" : "In development") + '</td></tr>';
      }).join("");
      main.querySelector("#apparel-empty").hidden = visible.length > 0;
      main.querySelector("#apparel-count").textContent = visible.length + " of " + products.length + " registered products";
      paintThumbs(main.querySelector("#apparel-rows"));
    }
    window.addEventListener("pagehide", function (event) {
      if (!event.persisted) thumbCache.forEach(function (result) {
        result.then(function (url) { if (url) URL.revokeObjectURL(url); });
      });
    });
    developmentPaint = paint;
    paint();
  }

  function registration(row) {
    main.classList.add("hf-main");
    main.innerHTML = header(row) + tabs(row, "registration") + '<section class="hf-panel" id="registry-detail"><p>Loading registration…</p></section>';
    var detail = main.querySelector("#registry-detail");
    HoodooShell.api("/api/mfg/registry/products/" + encodeURIComponent(row.id)).then(function (data) {
      if (!data.permanent_id) {
        detail.textContent = "No permanent registry identity has been assigned.";
        return;
      }
      detail.innerHTML = '<h2>' + esc(data.permanent_id) + '</h2><p>' + esc(data.manifests.length) + ' imported manifests</p>' +
        (data.files.length ? '<ul>' + data.files.map(function (file) {
          return '<li><button type="button" data-exact="' + esc(file.version_id) + '">' + esc(file.original_filename) +
            '</button> · File version ' + esc(file.version_number) + ' · ' + esc(file.role) + '</li>';
        }).join("") + '</ul>' : '<p>No versioned files have been registered.</p>') + '<p role="status"></p>';
      detail.querySelectorAll("[data-exact]").forEach(function (button) {
        button.addEventListener("click", function () {
          HoodooApi.downloadManufacturingVersion(button.dataset.exact, true).catch(function (error) {
            detail.querySelector("[role=status]").textContent = error.message;
          });
        });
      });
    }).catch(function () { detail.textContent = "Registration details could not be loaded."; });
  }

  // Build directions: per-variant cut list, steps by section, diagrams (stored instruction records).
  var directionImageCache = new Map();
  function loadDirectionImage(versionId) {
    if (!directionImageCache.has(versionId)) {
      directionImageCache.set(versionId, fetch(HoodooApi.apiUrl("/mfg/file-versions/" + encodeURIComponent(versionId) + "/content"), {
        headers: { Authorization: "Bearer " + HoodooApi.getToken() }
      }).then(function (response) {
        if (!response.ok || !/^image\//.test(response.headers.get("Content-Type") || "")) return null;
        return response.blob().then(function (blob) { return URL.createObjectURL(blob); });
      }).catch(function () { return null; }));
    }
    return directionImageCache.get(versionId);
  }

  function directionsBody(item) {
    var variant = item.variant;
    var head = '<section class="hf-panel"><h2>' + esc(item.name) + "</h2><p>" +
      (variant ? esc(variant.sku) + " · " + esc(variant.description || "") + " " + chip(variant.active ? "Active" : "Coming soon", variant.active ? "ok" : "na") + " " : "") +
      (item.revision ? chip("Revision " + item.revision.number + " " + item.revision.status, item.revision.status === "approved" ? "ok" : "warn") : chip("No revision", "na")) +
      (item.pending_count ? " " + chip(item.pending_count + " to be written", "warn") : "") + "</p>" +
      (item.notes ? '<div class="hf-bd-notes">' + esc(item.notes).replace(/\n/g, "<br>") + "</div>" : "") + "</section>";
    var perSet = item.units_per_set;
    var cut = (item.cut_list || []).map(function (group) {
      return '<h3>' + esc(group.category) + '</h3><div class="hf-table-wrap"><table class="hf-bd-cut"><thead><tr><th>' + (perSet ? "Per bag" : "Qty") + "</th>" + (perSet ? "<th>Per set (x" + perSet + ")</th>" : "") + '<th>Size</th><th>Item</th><th>Note</th></tr></thead><tbody>' +
        group.items.map(function (c) {
          var setCell = perSet ? "<td>" + esc(c.set_quantity || (c.applies_to ? (c.quantity || "—") : (c.quantity ? "x" + perSet : "—"))) + (c.applies_to ? " <span class=\"hf-note\">" + esc(c.applies_to) + " only</span>" : "") + "</td>" : "";
          return '<tr' + (c.pending ? ' class="hf-bd-pending"' : "") + "><td>" + esc(c.quantity || "—") + "</td>" + setCell + "<td>" + esc(c.size || "—") + "</td><td>" + esc(c.description) +
            (c.pending ? ' <span class="hf-bd-flag">To be written</span>' : "") + "</td><td>" + esc(c.note || "") + "</td></tr>";
        }).join("") + "</tbody></table></div>";
    }).join("");
    var cutPanel = '<section class="hf-panel"><h2>Cut list</h2>' + (cut || '<p class="hf-empty">No cut list is stored.</p>') + "</section>";
    var sections = (item.sections || []).map(function (section) {
      var html = "", group, open = false, n = 0, sub = 0;
      section.steps.forEach(function (s) {
        if (s.group !== group) {
          if (open) html += "</ul>";
          group = s.group;
          if (group) html += "<h4>" + esc(group) + "</h4>";
          html += '<ul class="hf-bd-steps">';
          open = true;
        }
        var mark;
        if (!s.depth) { n += 1; sub = 0; mark = n + "."; } else { sub += 1; mark = "abcdefghijklmnopqrstuvwxyz".charAt((sub - 1) % 26) + "."; }
        html += '<li class="d' + Math.min(s.depth || 0, 3) + (s.pending ? " hf-bd-pending" : "") + '"><span class="hf-bd-n">' + mark + "</span><span>" + esc(s.text) + (s.pending ? ' <span class="hf-bd-flag">To be written</span>' : "") + "</span></li>";
      });
      if (open) html += "</ul>";
      var pics = section.images.map(function (im) {
        return '<figure class="hf-bd-fig"><a href="#" data-bd-open="' + esc(im.version_id) + '"><img alt="' + esc(im.caption || "Diagram") + '" data-bd-image="' + esc(im.version_id) + '" hidden><span class="hf-thumb-empty">Loading diagram</span></a><figcaption>' + esc(im.caption || "") + "</figcaption></figure>";
      }).join("");
      return '<section class="hf-panel hf-bd-section"><h2>' + esc(section.name) + '</h2><div class="hf-bd-grid"><div>' + (html || '<p class="hf-empty">No steps stored.</p>') + "</div>" +
        (pics ? '<div class="hf-bd-pics">' + pics + "</div>" : "") + "</div></section>";
    }).join("");
    return head + cutPanel + sections;
  }

  function buildDirections(row) {
    main.innerHTML = header(row) + tabs(row, "directions") + '<section class="hf-panel" id="bd-root"><p>Loading build directions.</p></section>';
    HoodooShell.api("/api/mfg/products/" + encodeURIComponent(row.id) + "/build-directions").then(function (payload) {
      var list = payload.instructions || [];
      var root = main.querySelector("#bd-root");
      if (!list.length) {
        root.innerHTML = '<h2>Build directions</h2><p class="hf-empty">No build directions are stored for this product.</p>';
        return;
      }
      var wanted = params().get("v");
      var current = list.filter(function (i) { return i.variant && i.variant.sku === wanted; })[0] || list.filter(function (i) { return !i.variant || i.variant.active; })[0] || list[0];
      var picker = '<nav class="hf-tabs" aria-label="Variants">' + list.map(function (i) {
        var label = i.variant ? i.variant.description.split(":")[0] : i.name;
        return '<a class="hf-btn' + (i === current ? " active" : "") + '" href="/forge/products/' + encodeURIComponent(row.id) + "?tab=directions&v=" + encodeURIComponent(i.variant ? i.variant.sku : "") + '">' + esc(label) + "</a>";
      }).join("") + '<button type="button" class="hf-btn" id="bd-print">Print</button></nav>';
      root.outerHTML = '<div id="bd-root">' + picker + directionsBody(current) + "</div>";
      var box = main.querySelector("#bd-root");
      box.querySelector("#bd-print").addEventListener("click", function () { window.print(); });
      box.querySelectorAll("img[data-bd-image]").forEach(function (img) {
        loadDirectionImage(img.getAttribute("data-bd-image")).then(function (url) {
          var empty = img.parentNode.querySelector(".hf-thumb-empty");
          if (!url) { if (empty) empty.textContent = "Diagram could not be loaded"; return; }
          img.src = url; img.hidden = false; if (empty) empty.hidden = true;
        });
      });
      box.querySelectorAll("[data-bd-open]").forEach(function (a) {
        a.addEventListener("click", function (event) {
          event.preventDefault();
          loadDirectionImage(a.getAttribute("data-bd-open")).then(function (url) { if (url) window.open(url, "_blank", "noopener"); });
        });
      });
    }).catch(function () {
      main.querySelector("#bd-root").innerHTML = '<h2>Build directions</h2><p class="hf-error">Build directions could not be loaded.</p>';
    });
  }

  function renderProduct(row) {
    var tab = params().get("tab") || "overview";
    if (tab === "registration") return registration(row);
    if (tab === "directions") return buildDirections(row);
    if (tab === "variants") {
      main.innerHTML = variants(row);
      bindVariantForms(row);
      if (row.sizing_preview_path) {
        HoodooShell.api("/api/mfg/sizing/internal/" + encodeURIComponent(row.permanent_id)).then(function (internal) {
          mountSizingChart(row, internal);
        }).catch(function () { mountSizingChart(row, null); });
      }
    }
    else if (tab === "materials") {
      HoodooShell.api("/api/mfg/costing/products/" + encodeURIComponent(row.id) + "/boms").then(function (payload) {
        main.innerHTML = materials(row, payload.boms || []);
        bindBomLines(row);
      }).catch(function () {
        main.innerHTML = materials(row, null);
      });
      return;
    }
    else if (tab === "files") main.innerHTML = files(row);
    else if (tab === "config") {
      HoodooShell.api("/api/mfg/configurator/products/" + encodeURIComponent(row.id)).then(function (ready) {
        main.innerHTML = configurator(row, ready);
        bindConfigurator(row, ready);
      }).catch(function () {
        main.innerHTML = configurator(row, null);
        bindViews();
      });
      return;
    } else {
      main.innerHTML = overview(row);
      bindActions(row);
      paintThumbs(main);
      mountPreviewGallery(row, main);
      loadChangeLog(row);
      bindForgeOwnerEdit(row);
    }
  }

  function loadChangeLog(row) {
    var box = main.querySelector("#forge-change-log");
    if (!box) return;
    HoodooShell.api("/api/mfg/products/" + encodeURIComponent(row.id) + "/change-log").then(function (payload) {
      var entries = payload.entries || [];
      if (!entries.length) {
        box.innerHTML = "<h2>Change history</h2><p class=\"hf-note\">No owner edits recorded yet.</p>";
        return;
      }
      box.innerHTML = "<h2>Change history</h2><ul>" + entries.map(function (e) {
        return "<li><strong>" + esc(e.field) + "</strong> " + esc(e.old_value || "—") + " → " + esc(e.new_value || "—") +
          "<br><span class=\"hf-note\">" + esc(e.reason) + " · " + when(e.changed_at) + "</span></li>";
      }).join("") + "</ul>";
    }).catch(function () {
      box.innerHTML = "<h2>Change history</h2><p class=\"hf-note\">Change history could not be loaded.</p>";
    });
  }

  function bindForgeOwnerEdit(row) {
    var anchor = main.querySelector("#forge-edit-anchor");
    if (!anchor) return;
    HoodooShell.api("/api/mfg/me").then(function (me) {
      if (!me.forge_owner) return;
      anchor.innerHTML = '<button type="button" class="hf-btn primary" id="forge-edit-open">Edit product</button>' +
        '<dialog id="forge-edit-dialog" class="hf-panel"><form id="forge-edit-form" method="dialog">' +
        "<h2>Edit product</h2>" +
        '<label>Name <input name="name" required value="' + esc(row.name) + '"></label>' +
        '<label>Lifecycle stage <select name="lifecycle_stage">' +
        ["concept", "in_work", "sample", "production", "on_hold", "archived"].map(function (s) {
          return '<option value="' + s + '"' + (row.lifecycle_stage === s ? " selected" : "") + ">" + s + "</option>";
        }).join("") + "</select></label>" +
        '<label>For <select name="audience_for"><option value="">Not set</option>' +
        ["men", "women", "youth", "adult"].map(function (s) {
          return '<option value="' + s + '"' + (row.audience_for === s ? " selected" : "") + ">" + s + "</option>";
        }).join("") + "</select></label>" +
        '<label>Registry category <select name="registry_category"><option value="">Not set</option>' +
        ["APP", "SKY", "BAG", "HAT", "PRO", "PRT", "PWR", "JMP", "JKT", "PNT"].map(function (c) {
          return '<option value="' + c + '"' + (row.registry_category === c ? " selected" : "") + ">" + c + "</option>";
        }).join("") + "</select></label>" +
        '<label>Product type <input name="registry_product_type" value="' + esc(row.registry_product_type || "") + '" placeholder="TSH"></label>' +
        '<label>Description <textarea name="description" rows="3">' + esc(row.description || "") + "</textarea></label>" +
        '<label>Internal notes <textarea name="notes" rows="2">' + esc(row.notes || "") + "</textarea></label>" +
        '<label>Fit <select name="fit"><option value="">Not set</option><option value="Standard">Standard</option><option value="Oversized Jersey">Oversized Jersey</option></select></label>' +
        '<label>Sleeve construction <select name="sleeve_construction"><option value="">Not set</option><option value="Raglan">Raglan</option><option value="Set-In">Set-In</option></select></label>' +
        '<label>Sleeve length <select name="sleeve_length"><option value="">Not set</option><option value="Long">Long</option><option value="3/4">3/4</option><option value="Short">Short</option></select></label>' +
        '<label>Hem <select name="hem"><option value="">Not set</option><option value="Straight">Straight</option><option value="Shirt-tail">Shirt-tail</option><option value="Banded">Banded</option></select></label>' +
        '<label>Pocket <select name="pocket"><option value="">Not set</option><option value="None">None</option><option value="Kangaroo">Kangaroo</option></select></label>' +
        '<fieldset><legend>Collar options</legend>' +
        ["Crew", "V-neck", "Blunt"].map(function (c) {
          return '<label class="hf-check"><input type="checkbox" name="collar_opt" value="' + c + '"' +
            ((row.collar_options || []).indexOf(c) >= 0 ? " checked" : "") + "> " + c + "</label>";
        }).join("") + '</fieldset>' +
        '<label>Default collar <select name="default_collar"><option value="">Not set</option><option value="Crew">Crew</option><option value="V-neck">V-neck</option><option value="Blunt">Blunt</option></select></label>' +
        '<label class="hf-check" id="forge-sample-check" hidden><input type="checkbox" name="physical_sample_validated"> Physical sample validated and approved by owner</label>' +
        '<label>Reason for change <input name="reason" required minlength="3"></label>' +
        '<p class="hf-note" id="forge-category-warn" hidden>If this product has a permanent ID, changing category keeps the ID. A mismatch badge may appear.</p>' +
        '<div class="hf-actions"><button type="submit" class="primary">Save</button><button type="button" id="forge-edit-cancel">Cancel</button></div>' +
        '<p class="hf-note" id="forge-edit-status"></p></form></dialog>';
      var dialog = main.querySelector("#forge-edit-dialog");
      var form = main.querySelector("#forge-edit-form");
      var sampleCheck = main.querySelector("#forge-sample-check");
      function toggleSample() {
        var stage = form.lifecycle_stage.value;
        sampleCheck.hidden = stage !== "production";
      }
      form.lifecycle_stage.addEventListener("change", toggleSample);
      if (row.permanent_id) main.querySelector("#forge-category-warn").hidden = false;
      if (row.fit) form.fit.value = row.fit;
      if (row.sleeve_construction) form.sleeve_construction.value = row.sleeve_construction;
      if (row.sleeve_length) form.sleeve_length.value = row.sleeve_length;
      if (row.hem) form.hem.value = row.hem;
      if (row.pocket) form.pocket.value = row.pocket;
      if (row.default_collar) form.default_collar.value = row.default_collar;
      main.querySelector("#forge-edit-open").addEventListener("click", function () { dialog.showModal(); toggleSample(); });
      main.querySelector("#forge-edit-cancel").addEventListener("click", function () { dialog.close(); });
      form.addEventListener("submit", function (event) {
        event.preventDefault();
        var body = {
          name: form.name.value,
          lifecycle_stage: form.lifecycle_stage.value,
          audience_for: form.audience_for.value || null,
          registry_category: form.registry_category.value || null,
          registry_product_type: form.registry_product_type.value || null,
          description: form.description.value,
          notes: form.notes.value,
          fit: form.fit.value || null,
          sleeve_construction: form.sleeve_construction.value || null,
          sleeve_length: form.sleeve_length.value || null,
          hem: form.hem.value || null,
          pocket: form.pocket.value || null,
          default_collar: form.default_collar.value || null,
          collar_options: Array.prototype.map.call(form.querySelectorAll('input[name="collar_opt"]:checked'), function (el) { return el.value; }),
          physical_sample_validated: form.physical_sample_validated.checked,
          reason: form.reason.value
        };
        fetch(HoodooApi.apiUrl("/mfg/products/" + encodeURIComponent(row.id) + "/forge-owner-edit"), {
          method: "PATCH",
          credentials: "same-origin",
          headers: Object.assign({ "Content-Type": "application/json" }, HoodooApi.getToken() ? { Authorization: "Bearer " + HoodooApi.getToken() } : {}),
          body: JSON.stringify(body)
        }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); }).then(function (res) {
          if (!res.ok) throw new Error(res.j.detail || "Save failed");
          dialog.close();
          renderProduct(res.j);
        }).catch(function (err) {
          main.querySelector("#forge-edit-status").textContent = err.message;
        });
      });
    });
  }

  // ---- Product library: permanent, provisional and planned records, HF-STD-001 names only ----
  var UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
  var LIB_KINDS = {
    permanent: ["Permanent ID", "ok"], provisional: ["Provisional", "warn"],
    planned: ["Planned", "na"], asset: ["Asset, not a product", "na"]
  };
  // Legacy filing categories keep their records, but users only see HF-STD-001 category names.
  var STD_CATEGORY = {
    APPAREL: "Apparel", SKY: "Skydiving", BAGS: "Bags and storage", DOG: "Powersports",
    RND: "Research and development", CUSTOM: "Other products"
  };
  var termLabel = { category: {}, product_type: {} };
  var thumbCache = new Map();
  var libraryPaint = null;
  var libraryPage = 1;

  function stdCategory(cat) {
    return cat ? (STD_CATEGORY[cat.code] || cat.name) : "Not recorded";
  }

  function pretty(value) {
    var text = String(value == null ? "" : value).replace(/^(PROVISIONAL|PLANNED)_/, "").replace(/_/g, " ").toLowerCase();
    return text ? text.charAt(0).toUpperCase() + text.slice(1) : "Not recorded";
  }

  function loadThumb(key) {
    if (!thumbCache.has(key)) {
      thumbCache.set(key, fetch(HoodooApi.apiUrl("/mfg/registry/library/" + encodeURIComponent(key) + "/thumbnail"), {
        headers: { Authorization: "Bearer " + HoodooApi.getToken() }
      }).then(function (response) {
        if (!response.ok || !/^image\/(png|jpeg)/.test(response.headers.get("Content-Type") || "")) return null;
        return response.blob().then(function (blob) { return URL.createObjectURL(blob); });
      }).catch(function () { return null; }));
    }
    return thumbCache.get(key);
  }

  var sizingThumbCache = new Map();
  function loadSizingAsset(assetKey) {
    if (!sizingThumbCache.has(assetKey)) {
      sizingThumbCache.set(assetKey, fetch(HoodooApi.apiUrl("/mfg/sizing/assets/" + encodeURIComponent(assetKey) + "/content"), {
        headers: { Authorization: "Bearer " + HoodooApi.getToken() }
      }).then(function (response) {
        if (!response.ok) return null;
        return response.blob().then(function (blob) { return URL.createObjectURL(blob); });
      }).catch(function () { return null; }));
    }
    return sizingThumbCache.get(assetKey);
  }

  // Thumbnails load only when they scroll near the viewport (one request each, cached per key).
  var thumbObserver = null;
  function paintThumb(image) {
    loadThumb(image.getAttribute("data-thumb")).then(function (url) {
      if (!url || !image.isConnected) return;
      image.src = url;
      image.hidden = false;
      var empty = image.parentNode.querySelector(".hf-thumb-empty");
      if (empty) empty.hidden = true;
    });
  }

  function paintSizingThumb(image) {
    loadSizingAsset(image.getAttribute("data-sizing-asset")).then(function (url) {
      if (!url || !image.isConnected) return;
      image.src = url;
      image.hidden = false;
      var empty = image.parentNode.querySelector(".hf-thumb-empty");
      if (empty) empty.hidden = true;
    });
  }

  function paintThumbImage(image) {
    if (image.hasAttribute("data-sizing-asset")) paintSizingThumb(image);
    else paintThumb(image);
  }

  function paintThumbs(scope) {
    var images = scope.querySelectorAll("img[data-thumb], img[data-sizing-asset]");
    if (!("IntersectionObserver" in window)) {
      images.forEach(paintThumbImage);
      return;
    }
    if (!thumbObserver) {
      thumbObserver = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          thumbObserver.unobserve(entry.target);
          var image = entry.target.querySelector("img[data-thumb], img[data-sizing-asset]");
          if (image) paintThumbImage(image);
        });
      }, { rootMargin: "200px" });
    }
    // Hidden images never intersect, so observe their visible wrapper.
    images.forEach(function (image) { thumbObserver.observe(image.parentNode); });
  }

  function thumbBox(key, has, large) {
    return '<span class="hf-thumb' + (large ? " large" : "") + '">' +
      (has ? '<img hidden alt="" data-thumb="' + esc(key) + '">' : "") + '<span class="hf-thumb-empty">No image yet</span></span>';
  }

  function libraryThumb(row) {
    if (row.has_registry_thumbnail) return thumbBox(row.key, true);
    if (row.sizing_thumb_asset) {
      return '<span class="hf-thumb"><img hidden alt="" data-sizing-asset="' + esc(row.sizing_thumb_asset) +
        '"><span class="hf-thumb-empty">No image yet</span></span>';
    }
    return thumbBox(row.key, false);
  }

  function previewBox(row) {
    if (row.sizing_thumb_asset) {
      return '<div class="hf-preview hf-sizing-gallery"><img class="is-main" hidden alt="' + esc(row.name) +
        '" data-sizing-asset="' + esc(row.sizing_thumb_asset) + '"><span class="hf-thumb-empty">Loading preview image…</span></div>';
    }
    if (!row.permanent_id) return '<div class="hf-preview">No product image is stored.</div>';
    return '<div class="hf-preview"><img hidden alt="' + esc(row.name) + '" data-thumb="' + esc(row.permanent_id) + '"><span class="hf-thumb-empty">No product image is stored.</span></div>';
  }

  function mountPreviewGallery(row, scope) {
    if (!row.sizing_preview_path) return;
    var panel = (scope || main).querySelector(".hf-panel .hf-preview");
    if (!panel) return;
    HoodooShell.api("/api/mfg/sizing/preview/" + encodeURIComponent(row.permanent_id)).then(function (bundle) {
      if (!bundle.product_images || !bundle.product_images.length) return;
      panel.className = "hf-preview hf-sizing-gallery";
      panel.innerHTML = bundle.product_images.map(function (img, i) {
        return "<img" + (i === 0 ? " class=\"is-main\"" : "") + " hidden alt=\"" + esc(img.alt) +
          "\" data-sizing-asset=\"" + esc(img.asset_key) + "\">";
      }).join("") + '<span class="hf-thumb-empty">Loading preview image…</span>';
      paintThumbs(panel);
    }).catch(function () { /* registry thumb fallback */ });
  }

  function mountSizingChart(row, internal) {
    if (!window.HoodooSizingChart || !row.sizing_preview_path) return;
    var host = main.querySelector("#hf-sizing-chart");
    if (!host) return;
    var permanent = row.permanent_id;
    if (!permanent) return;
    HoodooShell.api("/api/mfg/sizing/preview/" + encodeURIComponent(permanent)).then(function (bundle) {
      HoodooSizingChart.mount(host, bundle, {
        permanentId: permanent,
        internal: internal || null,
        compact: true,
        gallery: false
      });
    }).catch(function () {
      host.innerHTML = "<p class=\"hf-note\">Sizing chart could not be loaded.</p>";
    });
  }

  function libraryHref(row) {
    return "/forge/products/" + encodeURIComponent(row.product_id || row.key);
  }

  function libraryView(data, canManage, options) {
    options = options || {};
    main.classList.add("hf-main", "hf-library");
    var all = data.records;
    var counts = data.counts;
    var size = 24;
    var lifecycleOrder = ["concept", "in_work", "sample", "production", "on_hold", "archived"];
    function deriveLifecycleCounts(rows) {
      var out = { concept: 0, in_work: 0, sample: 0, production: 0, on_hold: 0, archived: 0 };
      rows.forEach(function (row) {
        if (row.kind === "asset") return;
        var lc = String(row.lifecycle_stage || "concept").toLowerCase();
        if (Object.prototype.hasOwnProperty.call(out, lc)) out[lc]++;
        else out.concept++;
      });
      return out;
    }
    var lifecycleCounts = data.lifecycle_counts || {};
    var lifecycleSum = lifecycleOrder.reduce(function (n, key) { return n + (lifecycleCounts[key] || 0); }, 0);
    if (!lifecycleSum && data.records && data.records.length) {
      lifecycleCounts = deriveLifecycleCounts(data.records);
    }
    var lifecycleLabels = {
      concept: "Concept", in_work: "In Work", sample: "Sample", production: "Production",
      on_hold: "On Hold", archived: "Archived"
    };
    var productRows = all.filter(function (row) { return row.kind !== "asset"; });
    var scopes = lifecycleOrder.map(function (key) {
      return [key, lifecycleLabels[key], lifecycleCounts[key] || 0];
    }).concat([["all", "All", productRows.length]]);
    var seen = {};
    all.forEach(function (row) { seen[row.category_code || ""] = row.category || "Not classified"; });
    var cats = Object.keys(seen).sort(function (a, b) { return seen[a].localeCompare(seen[b]); }).map(function (code) {
      return '<option value="' + esc(code) + '">' + esc(seen[code]) + "</option>";
    }).join("");
    main.innerHTML = '<p class="hf-crumb"><a href="/forge/products?scope=concept">Products</a>' + (options.assetsOnly ? ' · Assets' : '') + '</p><header class="hf-head"><div><h1>' + (options.assetsOnly ? "Assets (not products)" : "Products") + '</h1>' +
      '<p class="hf-note">' + (options.assetsOnly ? "CLO bases and other files kept outside the product lifecycle." : "Filter by lifecycle stage. ID status is separate from stage.") + '</p></div>' +
      '<div class="hf-actions"><a class="hf-btn" href="/forge/products?view=development">In Development</a>' +
      (canManage ? '<a class="hf-btn" href="/forge/products?view=records">Manufacturing records</a>' : "") + '</div></header>' +
      (options.assetsOnly ? '' : '<div class="hf-scopes" id="lib-scopes" role="group" aria-label="Product scope"></div>') +
      '<div class="hf-filters">' + (options.assetsOnly ? '' :
      '<label>Category <select id="lib-category"><option value="">All categories</option>' + cats + '</select></label>' +
      '<label>ID status <select id="lib-id-status"><option value="">All IDs</option><option value="permanent">Permanent</option><option value="provisional">Provisional</option><option value="unassigned">Unassigned</option></select></label>' +
      '<label>Fit <select id="lib-fit"><option value="">All fits</option><option value="Standard">Standard</option><option value="Oversized Jersey">Oversized Jersey</option></select></label>' +
      '<label>Sleeve <select id="lib-sleeve"><option value="">All constructions</option><option value="Raglan">Raglan</option><option value="Set-In">Set-In</option></select></label>' +
      '<label class="hf-check"><input type="checkbox" id="lib-show-archived"> Show archived in All</label>') +
      (options.assetsOnly ? '<a class="hf-btn" href="/forge/products?scope=concept">Back to products</a>' :
      '<a class="hf-btn" href="/forge/products?view=assets">Assets (' + (counts.asset || 0) + ')</a>') +
      '<button type="button" id="lib-clear">Clear filters</button><span class="hf-note" id="lib-count" role="status"></span></div>' +
      '<div class="hf-pgrid" id="lib-grid"></div><nav class="hf-actions" id="lib-pager" aria-label="Pages"></nav>';
    var category = main.querySelector("#lib-category");
    var idStatusFilter = main.querySelector("#lib-id-status");
    var fitFilter = main.querySelector("#lib-fit");
    var sleeveFilter = main.querySelector("#lib-sleeve");
    var showArchived = main.querySelector("#lib-show-archived");
    if (category) category.value = params().get("category") || "";
    if (idStatusFilter) idStatusFilter.value = params().get("id_status") || "";
    if (fitFilter) fitFilter.value = params().get("fit") || "";
    if (sleeveFilter) sleeveFilter.value = params().get("sleeve") || "";
    if (showArchived) showArchived.checked = params().get("archived") === "1";

    function paint() {
      if (options.assetsOnly) {
        main.querySelector("#lib-grid").innerHTML = all.map(function (row) {
          return '<a class="hf-pcard" href="/forge/products/' + esc(row.key) + '">' + libraryThumb(row) +
            '<span class="hf-pname">' + esc(row.name) + '</span><span class="hf-pid">' + esc(row.intake_id) + "</span>" +
            '<span class="hf-pmeta">' + esc(row.source || "Asset file") + "</span>" +
            '<span class="hf-pchips">' + idStatusChip("asset") + "</span></a>";
        }).join("") || '<p class="hf-empty">No assets registered.</p>';
        main.querySelector("#lib-count").textContent = all.length ? all.length + " asset(s)" : "0 assets";
        paintThumbs(main.querySelector("#lib-grid"));
        return;
      }
      var query = params();
      var scope = query.get("scope") || "concept";
      var code = query.get("category") || "";
      var idFilter = query.get("id_status") || "";
      var fitVal = query.get("fit") || "";
      var sleeveVal = query.get("sleeve") || "";
      var includeArchived = query.get("archived") === "1";
      var text = (query.get("q") || "").toLowerCase();
      var list = all.filter(function (row) {
        if (row.kind === "asset") return false;
        var lc = row.lifecycle_stage || "concept";
        if (scope !== "all" && lc !== scope) return false;
        if (scope === "all" && lc === "archived" && !includeArchived) return false;
        if (idFilter && (row.id_status || "") !== idFilter) return false;
        if (fitVal && (row.fit || "") !== fitVal) return false;
        if (sleeveVal && (row.sleeve_construction || "") !== sleeveVal) return false;
        if (code && (row.category_code || "") !== code) return false;
        return !text || [row.name, row.permanent_id, row.intake_id, row.category, row.product_type, row.design_theme].join(" ").toLowerCase().indexOf(text) >= 0;
      });
      list.sort(function (a, b) {
        return String(a.permanent_id || a.intake_id || a.name || "").localeCompare(String(b.permanent_id || b.intake_id || b.name || ""));
      });
      var pages = Math.max(1, Math.ceil(list.length / size));
      if (libraryPage > pages) libraryPage = pages;
      var slice = list.slice((libraryPage - 1) * size, libraryPage * size);
      main.querySelector("#lib-scopes").innerHTML = scopes.map(function (item) {
        return '<button type="button" data-scope="' + item[0] + '" aria-pressed="' + (scope === item[0]) + '">' + item[1] + " (" + item[2] + ")</button>";
      }).join("");
      main.querySelector("#lib-grid").innerHTML = slice.map(function (row) {
        return '<a class="hf-pcard" href="' + esc(libraryHref(row)) + '">' + libraryThumb(row) +
          '<span class="hf-pname">' + esc(row.name) + '</span><span class="hf-pid">' + esc(row.permanent_id || row.intake_id) + "</span>" +
          '<span class="hf-pmeta">' + esc([row.category, row.product_type].filter(Boolean).join(" · ") || "Category not recorded") + "</span>" +
          '<span class="hf-pchips">' + lifecycleChip(row.lifecycle_stage, row.lifecycle_label) + idStatusChip(row.id_status) +
          (row.id_category_mismatch ? chip("ID / category mismatch", "warn") : "") +
          (row.concept_preview ? chip("Web concept", "warn") : "") + "</span></a>";
      }).join("") || '<p class="hf-empty">No products match these filters.</p>';
      main.querySelector("#lib-count").textContent = list.length ? "Showing " + ((libraryPage - 1) * size + 1) + "–" + Math.min(libraryPage * size, list.length) + " of " + list.length : "0 products";
      main.querySelector("#lib-pager").innerHTML = pages > 1 ?
        '<button type="button" data-page="-1"' + (libraryPage <= 1 ? " disabled" : "") + '>Previous</button><span>Page ' + libraryPage + " of " + pages + '</span><button type="button" data-page="1"' + (libraryPage >= pages ? " disabled" : "") + ">Next</button>" : "";
      paintThumbs(main.querySelector("#lib-grid"));
    }

    function setParam(key, value) {
      var query = params();
      if (value) query.set(key, value);
      else query.delete(key);
      history.replaceState(null, "", location.pathname + (query.toString() ? "?" + query.toString() : ""));
      libraryPage = 1;
      paint();
    }
    var scopesEl = main.querySelector("#lib-scopes");
    if (scopesEl) {
      scopesEl.addEventListener("click", function (event) {
        var button = event.target.closest("button[data-scope]");
        if (button) setParam("scope", button.getAttribute("data-scope"));
      });
    }
    main.querySelector("#lib-pager").addEventListener("click", function (event) {
      var button = event.target.closest("button[data-page]");
      if (!button) return;
      libraryPage += Number(button.getAttribute("data-page"));
      paint();
      main.querySelector("h1").scrollIntoView();
    });
    if (category) category.addEventListener("change", function () { setParam("category", category.value); });
    if (idStatusFilter) idStatusFilter.addEventListener("change", function () { setParam("id_status", idStatusFilter.value); });
    if (fitFilter) fitFilter.addEventListener("change", function () { setParam("fit", fitFilter.value); });
    if (sleeveFilter) sleeveFilter.addEventListener("change", function () { setParam("sleeve", sleeveFilter.value); });
    if (showArchived) showArchived.addEventListener("change", function () { setParam("archived", showArchived.checked ? "1" : ""); });
    main.querySelector("#lib-clear").addEventListener("click", function () {
      history.replaceState(null, "", location.pathname + (options.assetsOnly ? "?view=assets" : "?scope=concept"));
      if (category) category.value = "";
      if (idStatusFilter) idStatusFilter.value = "";
      if (fitFilter) fitFilter.value = "";
      if (sleeveFilter) sleeveFilter.value = "";
      if (showArchived) showArchived.checked = false;
      document.getElementById("hf-q").value = "";
      libraryPage = 1;
      paint();
    });
    document.getElementById("hf-q").value = params().get("q") || "";
    libraryPaint = function () { libraryPage = 1; paint(); };
    paint();
  }

  function assetRole(file) {
    return /^(thumbs_\d+|LIBRARY_THUMBNAILS)/i.test(file.filename) ? "contact sheet (reference)" : file.role;
  }

  function assetSummary(files) {
    var counts = {};
    files.forEach(function (file) { var role = assetRole(file); counts[role] = (counts[role] || 0) + 1; });
    return '<p class="hf-note">' + Object.keys(counts).sort().map(function (role) { return esc(role) + " " + counts[role]; }).join(" · ") + "</p>";
  }

  function listItems(values) {
    return values && values.length ? "<ul>" + values.map(function (value) { return "<li>" + esc(value) + "</li>"; }).join("") + "</ul>" : '<p class="hf-note">None recorded.</p>';
  }

  function baseName(path) {
    return String(path || "").split("/").pop();
  }

  // The registry view of one record. It reads only registry endpoints, so a registry-only account can open it.
  function registryProduct(row) {
    main.classList.add("hf-main");
    var d = row.detail || {};
    var kind = LIB_KINDS[row.kind] || LIB_KINDS.provisional;
    var facts = [
      ["Permanent identifier", row.permanent_id || "Not assigned yet"], ["Intake reference", row.intake_id],
      ["Category", row.category || "Not recorded"], ["Product type", row.product_type || "Not recorded"],
      ["Status", pretty(row.status)], ["Record class", row.record_class ? pretty(row.record_class) : "Registered product"]
    ].map(function (pair) { return "<p><strong>" + esc(pair[0]) + "</strong><br>" + esc(pair[1]) + "</p>"; }).join("");
    var right = row.permanent_id ?
      '<section class="hf-panel"><h2>Description</h2><p>' + esc(d.description || "No description is stored.") + "</p></section>" +
      '<section class="hf-panel"><h2>Known as</h2>' + listItems(d.legacy_aliases) + "</section>" +
      '<section class="hf-panel"><h2>Unresolved issues</h2>' + listItems((d.unresolved_issues || []).map(function (issue) { return typeof issue === "string" ? issue : JSON.stringify(issue); })) + "</section>" +
      (row.sizing_preview_path ? '<section class="hf-panel"><h2>Sizing preview</h2><p class="hf-note">Customer-facing size chart. Add-to-cart disabled; not production approved.</p><p class="hf-actions"><a class="hf-btn primary" href="' + esc(row.sizing_preview_path) + '">Open sizing preview</a></p></section>' : "") +
      '<section class="hf-panel"><h2>Registered assets (' + (d.files ? d.files.length : 0) + ')</h2>' + (d.files && d.files.length ?
        assetSummary(d.files) + "<details" + (d.files.length <= 12 ? " open" : "") + "><summary>All " + d.files.length + " assets</summary><ul>" + d.files.map(function (file) { return "<li>" + esc(file.filename) + " · " + esc(assetRole(file)) + " · version " + esc(file.version) + "</li>"; }).join("") + "</ul></details>" :
        '<p class="hf-note">No manufacturing assets are associated yet. They are added as manifests are published.</p>') + "</section>" :
      '<section class="hf-panel"><h2>Decisions needed</h2>' + listItems(d.outstanding_decisions) + "</section>" +
      '<section class="hf-panel"><h2>Possible duplicates</h2>' + listItems((d.possible_duplicates || []).map(function (item) { return typeof item === "string" ? item : JSON.stringify(item); })) + "</section>" +
      '<section class="hf-panel"><h2>Source records</h2><p class="hf-note">Recorded locations only. The source files are not connected to this workspace.</p>' +
      "<p><strong>Location</strong><br>" + esc(d.source_location || "Not recorded") + "</p><p><strong>Master file</strong><br>" + esc(d.master_source_file || "Not recorded") + "</p>" +
      (d.reference_images && d.reference_images.length ? "<p><strong>Reference images</strong></p>" + listItems(d.reference_images.map(baseName)) : "") + "</section>";
    main.innerHTML = '<p class="hf-crumb"><a href="/forge/products">Products</a> · ' + esc(row.name) + '</p><header class="hf-head"><div><div class="hf-product-title"><h1>' + esc(row.name) +
      "</h1>" + chip(kind[0], kind[1]) + '</div><p class="hf-note">' + esc(row.permanent_id || row.intake_id) + (row.category ? " · " + esc(row.category) : "") +
      '</p></div><div class="hf-actions"><a class="hf-btn" href="/forge/products">Back to products</a><a class="hf-btn" href="/forge/products?view=development">In Development</a></div></header>' +
      '<div class="hf-split"><section class="hf-panel">' + libraryThumb(row) + "<h2>Record</h2>" + facts + "</section><div>" + right + "</div></div>";
    paintThumbs(main);
  }

  function openRegistryRecord(key) {
    HoodooShell.api("/api/mfg/registry/library/" + encodeURIComponent(key)).then(registryProduct).catch(function (error) {
      if (error.message === "unauthorized") return;
      fail(error.status === 404 ? "Product not found." : "This product is not available to this account.");
    });
  }

  var developmentView = params().get("view");
  var onDevelopment = !productId && ["development", "apparel-development"].includes(developmentView);
  var developmentPaint = null;
  window.addEventListener("hf-search", function (event) {
    if (productId) return;
    event.preventDefault();
    if (libraryPaint) {
      var libraryQuery = params();
      if (event.detail.q) libraryQuery.set("q", event.detail.q);
      else libraryQuery.delete("q");
      history.replaceState(null, "", location.pathname + (libraryQuery.toString() ? "?" + libraryQuery.toString() : ""));
      libraryPaint();
      return;
    }
    if (onDevelopment) {
      var query = params();
      if (event.detail.q) query.set("q", event.detail.q);
      else query.delete("q");
      history.replaceState(null, "", location.pathname + "?" + query.toString());
      if (developmentPaint) developmentPaint();
      return;
    }
    setQuery("q", event.detail.q);
  });

  if (!productId && ["development", "apparel-development"].includes(developmentView)) {
    HoodooShell.api("/api/mfg/registry/terms").then(function (found) {
      (found.terms || []).forEach(function (term) { if (termLabel[term.dimension]) termLabel[term.dimension][term.code] = term.label; });
    }).catch(function () { /* codes are shown when labels are unavailable */ }).then(function () {
      return HoodooShell.api("/api/mfg/registry/" + developmentView);
    }).then(function (data) {
      developmentLibrary(data.products, developmentView === "apparel-development");
      if (developmentView !== "development") return;
      HoodooShell.api("/api/mfg/registry/provisional").then(function (result) {
        var records = result.records || [];
        var section = document.createElement("section");
        section.className = "hf-panel";
        section.id = "provisional-records";
        var heading = document.createElement("h2");
        heading.textContent = "Provisional and planned records (" + records.length + ")";
        var note = document.createElement("p");
        note.className = "hf-note";
        note.textContent = "Registered for visibility only. These have no permanent identifier until the product is confirmed as distinct.";
        var wrap = document.createElement("div");
        wrap.className = "hf-table-wrap";
        var table = document.createElement("table");
        table.className = "hf-table";
        var head = table.createTHead().insertRow();
        ["Intake", "Name", "Class", "Category", "Type", "Status", "Register"].forEach(function (label) {
          var cell = document.createElement("th");
          cell.textContent = label;
          head.appendChild(cell);
        });
        var body = table.createTBody();
        records.forEach(function (row) {
          var record = row.record || {};
          var line = body.insertRow();
          [row.intake_id, record.name, pretty(row.record_class), termLabel.category[record.category] || record.category,
            termLabel.product_type[record.product_type] || record.product_type,
            pretty(record.development_status || record.status), "R" + row.register_revision].forEach(function (value, index) {
            var cell = line.insertCell();
            if (index === 1) {
              var link = document.createElement("a");
              link.href = "/forge/products/" + encodeURIComponent(row.intake_id);
              link.textContent = value == null ? "" : String(value);
              cell.appendChild(link);
            } else cell.textContent = value == null ? "" : String(value);
          });
        });
        wrap.appendChild(table);
        section.appendChild(heading);
        section.appendChild(note);
        section.appendChild(wrap);
        main.appendChild(section);
      }).catch(function () { /* the registered list above remains usable */ });
    }).catch(function () { fail("The development library could not be loaded."); });
    return;
  }

  function canManageProducts() {
    return HoodooShell.api("/api/mfg/me").then(function (me) {
      var codes = me.permissions || [];
      return codes.indexOf("mfg.products") >= 0 || codes.indexOf("mfg.admin") >= 0;
    }).catch(function () { return false; });
  }

  if (!productId && params().get("view") === "records") {
    // The manufacturing-record list. It reads the product endpoints, so it needs the products permission.
    var archived = params().get("include_archived") === "1";
    Promise.all([
      HoodooShell.api("/api/mfg/products?include_archived=" + (archived ? "true" : "false")),
      HoodooShell.api("/api/mfg/products/categories"),
      HoodooShell.api("/api/mfg/products/summary"),
      HoodooShell.api("/api/mfg/registry/library").catch(function () { return null; })
    ]).then(function (result) {
      rows = result[0];
      categories = result[1].map(function (cat) { return Object.assign({}, cat, { name: stdCategory(cat) }); });
      summary = result[2];
      if (result[3]) {
        var byProduct = {};
        result[3].records.forEach(function (record) { if (record.product_id) byProduct[record.product_id] = record.category; });
        rows.forEach(function (row) { if (byProduct[row.id]) row.registry_category = byProduct[row.id]; });
      }
      renderList();
    }).catch(function (error) {
      if (error.message === "unauthorized") return;
      fail(error.status === 403 || error.status === 404 ? "Manufacturing records are not available to this account. Use the product library instead." : "Products could not be loaded.");
    });
    return;
  }

  if (!productId && params().get("view") === "assets") {
    Promise.all([HoodooShell.api("/api/mfg/registry/library"), canManageProducts()]).then(function (result) {
      var assets = result[0].records.filter(function (row) { return row.kind === "asset"; });
      libraryView(Object.assign({}, result[0], { records: assets, lifecycle_counts: {} }), result[1], { assetsOnly: true });
    }).catch(function (error) {
      if (error.message === "unauthorized") return;
      fail("The asset library could not be loaded.");
    });
    return;
  }

  if (!productId) {
    Promise.all([HoodooShell.api("/api/mfg/registry/library"), canManageProducts()]).then(function (result) {
      libraryView(result[0], result[1]);
    }).catch(function (error) {
      if (error.message === "unauthorized") return;
      fail(error.status === 403 || error.status === 404 ? "The product library is not available to this account." : "The product library could not be loaded.");
    });
    return;
  }

  canManageProducts().then(function (canManage) {
    if (!canManage || !UUID.test(productId)) return openRegistryRecord(productId);
    return HoodooShell.api("/api/mfg/products/" + encodeURIComponent(productId)).then(renderProduct).catch(function (error) {
      if (error.message === "unauthorized") return;
      fail(error.status === 404 ? "Product not found." : "This product could not be loaded.");
    });
  });
})();
