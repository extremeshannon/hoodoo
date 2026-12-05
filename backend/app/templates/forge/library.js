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
      return "<li><strong>" + esc(item.code) + "</strong> " + esc(item.name) + " · " + stageName(item.organization_stage) + "</li>";
    }).join("") || "<li>No manufacturing products are stored.</li>";
    var files = (data.files || []).map(function (item) {
      var links = (item.links || []).map(function (link) {
        return esc(link.product_code) + " · " + esc(link.role) + " · " + stageName(link.organization_stage);
      }).join("; ") || "Not linked to a product";
      return "<li><strong>" + esc(item.title) + "</strong> " + unknown(item.filename) + " · " + unknown(item.version_status) + " · " + (item.remote_linked ? "Remote link stored" : "No remote link") + "<br><span class=\"note\">" + links + "</span></li>";
    }).join("") || "<li>No files are stored.</li>";
    return '<p class="note">' + esc(data.note) + '</p><section class="card"><h2>Organization</h2><ul><li>Production ' + esc(stages.production) + "</li><li>In Work " + esc(stages.in_work) + "</li><li>Archive " + esc(stages.archive) + "</li><li>Not staged " + esc(stages.unstaged) + "</li></ul></section>" +
      '<section class="card"><h2>Products</h2><ul>' + products + "</ul></section>" +
      '<section class="card"><h2>Files</h2><ul>' + files + '</ul><p><a href="' + esc(data.editor_href) + '">Open the existing file page</a></p></section>';
  }

  function materials(data) {
    var items = (data.items || []).map(function (item) {
      var variants = (item.variants || []).map(function (variant) {
        return "<li>" + esc(variant.code) + " · color " + unknown(variant.color) + " · width " + unknown(variant.width, variant.width_unit) + " · content " + unknown(variant.content) + " · cost " + unknown(variant.purchase_cost) + "</li>";
      }).join("") || "<li>No variants stored.</li>";
      return '<section class="card"><h2>' + esc(item.name) + '</h2><p>' + esc(item.code) + " · " + esc(item.category) + " · " + esc(item.status) + "</p><ul>" + variants + "</ul></section>";
    }).join("") || '<section class="card"><p>No material rows are stored.</p></section>';
    return '<p class="note">' + esc(data.note) + "</p><p>Stored rows " + esc(data.count) + ". Stock " + unknown(data.inventory) + '.</p>' + items +
      '<p><a href="' + esc(data.editor_href) + '">Open the existing materials page</a></p>';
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

  async function load() {
    document.getElementById("library-title").textContent = titles[kind] || "Stored records";
    document.title = titles[kind] || "Hoodoo Forge";
    var headers = { Accept: "application/json" };
    if (window.HoodooApi && HoodooApi.getToken && HoodooApi.getToken()) headers.Authorization = "Bearer " + HoodooApi.getToken();
    var response = await fetch("/api/v1/forge/" + kind, { headers: headers, credentials: "same-origin", cache: "no-store" });
    if (response.status === 401) {
      location.href = "/login?next=" + encodeURIComponent(location.pathname);
      return;
    }
    var panel = document.getElementById("library");
    if (!response.ok) {
      panel.textContent = "These records are not available to this account.";
      return;
    }
    var data = await response.json();
    if (kind === "materials") panel.innerHTML = materials(data);
    else if (kind === "equipment") panel.innerHTML = equipment(data);
    else if (kind === "vault") panel.innerHTML = vault(data);
    else panel.innerHTML = listed(data);
  }

  load();
})();
