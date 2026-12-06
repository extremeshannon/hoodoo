(function () {
  var kind = location.pathname.replace(/\/+$/, "").split("/").pop();
  var titles = {
    vault: "Forge Vault", materials: "Forge Materials", equipment: "Forge Equipment",
    config: "Forge Config", fit: "Forge Fit", flow: "Forge Flow", approve: "Forge Approve",
    cost: "Forge Cost", qc: "Forge QC", stitch: "Forge Stitch",
    connect: "Forge Connect", patterns: "Stored patterns",
    suppliers: "Suppliers", requirements: "Requirements"
  };

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function unknown(value, suffix) {
    if (value == null || value === "") return "Unknown";
    return esc(value) + (suffix ? " " + esc(suffix) : "");
  }

  function stageName(value) {
    if (value === "production") return "Production";
    if (value === "in_work") return "In Work";
    if (value === "archive") return "Archive";
    if (value == null || value === "") return "Not staged";
    return esc(value);
  }

  function vault(data) {
    var stages = data.stages || {};
    var products = (data.products || []).map(function (item) {
      var name = "<strong>" + esc(item.code) + "</strong> " + esc(item.name);
      var label = item.href ? '<a href="' + esc(item.href) + '">' + name + "</a>" : name;
      return "<li>" + label + " · " + stageName(item.organization_stage) + "</li>";
    }).join("") || "<li>No manufacturing products are stored.</li>";
    var files = (data.files || []).map(function (item) {
      var links = (item.links || []).map(function (link) {
        var text = esc(link.product_code) + " · " + esc(link.role) + " · " + stageName(link.organization_stage);
        return link.href ? '<a href="' + esc(link.href) + '">' + text + "</a>" : text;
      }).join("; ") || "Not linked to a product";
      var title = esc(item.title);
      if (item.content_href) title = '<a href="' + esc(item.content_href) + '">' + title + "</a>";
      else if (item.missing) title += " · Remote content is missing";
      else title += " · No downloadable version";
      return "<li>" + title + " " + unknown(item.filename) + " · " + unknown(item.version_status) + " · " + (item.remote_linked ? "Remote link stored" : "No remote link") + "<br><span class=\"note\">" + links + "</span></li>";
    }).join("") || "<li>No files are stored.</li>";
    return '<p class="note">' + esc(data.note) + '</p><section class="card"><h2>Organization</h2><ul><li>Production ' + esc(stages.production) + "</li><li>In Work " + esc(stages.in_work) + "</li><li>Archive " + esc(stages.archive) + "</li><li>Not staged " + esc(stages.unstaged) + "</li></ul></section>" +
      '<section class="card"><h2>Products</h2><ul>' + products + "</ul></section>" +
      '<section class="card"><h2>Files</h2><ul>' + files + '</ul><p><a href="' + esc(data.editor_href) + '">Open the existing file page</a></p></section>';
  }

  function materials(data) {
    var items = data.items || [];
    var selected = items[0];
    var list = items.map(function (item, index) {
      return '<button type="button" data-material="' + index + '">' + esc(item.name) + " · " + esc(item.code) + "</button>";
    }).join("") || "<p>No material rows are stored.</p>";
    var detail = selected ? materialDetail(selected) : "<p>No material is selected.</p>";
    return '<p class="hf-crumb">Materials</p><header class="hf-head"><div><h1>Materials, thread, and colors</h1><p class="hf-note">' + esc(data.note) + "</p></div><a class=\"hf-btn\" href=\"" + esc(data.editor_href) + "\">Open the existing materials page</a></header>" +
      '<div class="hf-cards"><section class="hf-card"><h2>Stored materials</h2><p class="hf-stat">' + esc(data.count) + '</p></section><section class="hf-card"><h2>Stock</h2><p class="hf-metric na">' + unknown(data.inventory) + "</p></section><section class=\"hf-card\"><h2>Thread</h2><p class=\"hf-note\">No separate thread library is stored.</p></section><section class=\"hf-card\"><h2>Assignments</h2><p class=\"hf-note\">Product assignments are not stored on this library.</p></section></div>" +
      '<div class="hf-split"><section class="hf-panel"><h2>Library</h2><div class="hf-actions" id="material-list">' + list + '</div></section><section class="hf-panel" id="material-detail">' + detail + "</section></div>";
  }

  function materialDetail(item) {
    var variants = (item.variants || []).map(function (variant) {
      return "<li>" + esc(variant.code) + " · color " + unknown(variant.color) + " · width " + unknown(variant.width, variant.width_unit) + " · content " + unknown(variant.content) + " · cost " + unknown(variant.purchase_cost) + "</li>";
    }).join("") || "<li>No variants stored.</li>";
    return "<h2>" + esc(item.name) + "</h2><p>" + esc(item.code) + " · " + esc(item.category) + " · " + esc(item.status) + "</p><p>" + esc(item.description || "No description is stored.") + "</p><ul>" + variants + "</ul><p class=\"hf-note\">Inventory quantity is not a cost. Unknown cost stays unknown.</p>";
  }

  function qcRecords(data) {
    var records = data.records || {};
    var inspections = (records.inspections || []).map(function (row) {
      var tolerance = row.tolerance ? esc(row.tolerance) : "unknown";
      return "<li>" + esc(row.work_order) + " · " + esc(row.name) + " · " + esc(row.result) + " · tolerance " + tolerance + "</li>";
    }).join("");
    var issues = (records.nonconformances || []).map(function (row) {
      return "<li>" + esc(row.work_order) + " · " + esc(row.product_code) + " · " + esc(row.disposition) + " · quantity " + esc(row.quantity) + "</li>";
    }).join("");
    return '<section class="card"><h2>Inspection records</h2>' + (inspections ? "<ul>" + inspections + "</ul>" : "<p>No inspections are stored.</p>") + "</section>" +
      '<section class="card"><h2>Nonconformance records</h2>' + (issues ? "<ul>" + issues + "</ul>" : "<p>No nonconformances are stored.</p>") + "</section>" +
      '<p class="hf-note">No pass rate is calculated. Recording an inspection stays on the production page, and a passed inspection is still required before a work order can be completed.</p><p><a class="hf-btn" href="/forge/production">Open production</a></p>';
  }

  function listed(data) {
    var sections = (data.sections || []).map(function (section) {
      var items = (section.items || []).map(function (item) {
        return "<li>" + esc(item) + "</li>";
      }).join("") || "<li>" + esc(section.empty) + "</li>";
      return '<section class="card"><h2>' + esc(section.title) + "</h2><ul>" + items + "</ul></section>";
    }).join("");
    var editor = data.editor_href ? '<p><a href="' + esc(data.editor_href) + '">Open the existing manufacturing page</a></p>' : "";
    return '<p class="note">' + esc(data.note) + "</p>" + sections + editor;
  }

  function equipment(data) {
    var items = (data.items || []).map(function (item) {
      return "<li><strong>" + esc(item.name) + "</strong> " + esc(item.code) + " · model " + unknown(item.model) + " · cost " + unknown(item.purchase_cost) + "</li>";
    }).join("") || "<li>No equipment library rows are stored.</li>";
    var stated = (data.stated || []).map(function (item) {
      return "<li><strong>" + esc(item.name) + "</strong> " + unknown(item.known) + " <span class=\"note\">" + esc(item.unknown) + "</span></li>";
    }).join("");
    return '<p class="note">' + esc(data.note) + '</p><section class="card"><h2>Library</h2><p>Stored rows ' + esc(data.count) + "</p><ul>" + items + '</ul></section><section class="card"><h2>Stated facts</h2><ul>' + stated + '</ul><p><a href="' + esc(data.editor_href) + '">Open the existing equipment page</a></p></section>';
  }

  var navFor = {
    vault: "documents", materials: "materials", equipment: "equipment", config: "design",
    fit: "design", flow: "production", approve: "approvals", cost: "materials", qc: "quality",
    stitch: "design", connect: "design", patterns: "design", suppliers: "materials", requirements: "products"
  };

  async function load() {
    if (window.HoodooShell) HoodooShell.activate(navFor[kind] || "dashboard");
    document.title = (titles[kind] || "Hoodoo Forge") + " · Hoodoo Forge";
    var headers = { Accept: "application/json" };
    if (window.HoodooApi && HoodooApi.getToken && HoodooApi.getToken()) headers.Authorization = "Bearer " + HoodooApi.getToken();
    var response = await fetch("/api/v1/forge/" + kind, { headers: headers, credentials: "same-origin", cache: "no-store" });
    if (response.status === 401) {
      location.href = "/login?next=" + encodeURIComponent(location.pathname);
      return;
    }
    var panel = document.getElementById("hf-main");
    if (!response.ok) {
      panel.textContent = "These records are not available to this account.";
      return;
    }
    var data = await response.json();
    if (kind === "materials") {
      panel.innerHTML = materials(data);
      HoodooShell.api("/api/mfg/inventory/dashboard").then(function (inventory) {
        var value = inventory.inventory_value || {};
        panel.insertAdjacentHTML("beforeend", '<section class="hf-panel"><h2>Physical inventory</h2><p>Value state ' + esc(value.state || "Not reported") + ". Low stock rows " + ((inventory.low_stock || []).length) + ". Out of stock rows " + ((inventory.out_of_stock || []).length) + ".</p><p class=\"hf-note\">Catalog materials stay separate from physical inventory. Opening this page does not create stock quantities.</p></section>");
      }).catch(function () {
        panel.insertAdjacentHTML("beforeend", '<section class="hf-panel"><h2>Physical inventory</h2><p class="hf-note">Inventory is not available to this account. Catalog materials were not turned into stock.</p></section>');
      });
      panel.querySelectorAll("[data-material]").forEach(function (button) {
        button.addEventListener("click", function () {
          var item = (data.items || [])[Number(button.getAttribute("data-material"))];
          document.getElementById("material-detail").innerHTML = materialDetail(item);
        });
      });
    } else if (kind === "equipment") panel.innerHTML = '<p class="hf-crumb">Equipment</p><h1>' + esc(titles[kind]) + "</h1>" + equipment(data);
    else if (kind === "vault") panel.innerHTML = '<p class="hf-crumb">Documents</p><h1>' + esc(titles[kind]) + "</h1>" + vault(data);
    else if (kind === "qc") panel.innerHTML = '<p class="hf-crumb">Quality</p><h1>' + esc(titles[kind]) + "</h1>" + listed(data) + qcRecords(data);
    else panel.innerHTML = '<p class="hf-crumb">' + esc(titles[kind] || "Records") + "</p><h1>" + esc(titles[kind] || "Stored records") + "</h1>" + listed(data);
  }

  load();
})();
