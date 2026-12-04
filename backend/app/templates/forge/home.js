(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function label(state) {
    if (state === "available" || state === "recorded") return "Available";
    if (state === "none_recorded") return "None recorded";
    if (state === "not_available") return "Not available";
    if (state === "not_reported") return "Not reported";
    return esc(state || "Not reported");
  }

  function link(href) {
    return href ? '<p><a href="' + esc(href) + '">Open</a></p>' : "";
  }

  function render(data) {
    var mods = (data.modules || []).map(function (mod) {
      var inner = '<p class="state">' + label(mod.state) + "</p><strong>" + esc(mod.name) + "</strong>";
      if (mod.note) inner += '<p class="note">' + esc(mod.note) + "</p>";
      if (mod.href && mod.state === "available") return '<a class="mod" href="' + esc(mod.href) + '">' + inner + "</a>";
      return '<div class="mod off">' + inner + "</div>";
    }).join("");
    var s = data.sections;
    var org = s.production.organization || {};
    var requirements = s.development.requirements_by_status || {};
    var req = Object.keys(requirements).map(function (key) {
      return "<li>" + esc(key) + ": " + esc(requirements[key]) + "</li>";
    }).join("") || "<li>No requirement rows</li>";
    var stated = (s.equipment.stated || []).map(function (item) {
      return "<li><strong>" + esc(item.name) + "</strong> " + esc(item.known || "Unknown") + " <span class=\"note\">" + esc(item.unknown) + "</span></li>";
    }).join("");
    var monitor = data.monitoring || {};
    var owner = data.owner_actions || {};
    var admin = data.administration || {};
    document.getElementById("home").innerHTML =
      '<p class="note">' + esc(data.brand.tagline) + ". The name is not a registered trademark.</p>" +
      '<nav class="nav" aria-label="Modules">' + mods + "</nav>" +
      '<div class="grid">' +
      card("Orders", '<p class="state">' + label(s.orders.state) + "</p><p>Shop " + esc(s.orders.shop_orders) + "</p><p>Sales " + esc(s.orders.sales_orders) + '</p><p class="note">' + esc(s.orders.note) + "</p>", s.orders.href) +
      card("Production", '<p class="state">' + label(s.production.state) + "</p><ul><li>Production " + esc(org.production) + "</li><li>In Work " + esc(org.in_work) + "</li><li>Archive " + esc(org.archive) + "</li><li>Not staged " + esc(s.production.unstaged_products) + '</li></ul><p class="note">' + esc(s.production.note) + "</p>", s.production.href) +
      card("Products", '<p class="state">' + label(s.products.state) + "</p><p>Shop " + esc(s.products.shop_products) + "</p><p>Manufacturing " + esc(s.products.manufacturing_products) + '</p><p class="note">' + esc(s.products.note) + "</p>", s.products.href) +
      card("Files", '<p class="state">' + label(s.files.state) + "</p><p>Stored " + esc(s.files.stored_files) + "</p><p>Linked " + esc(s.files.linked_files) + '</p><p class="note">' + esc(s.files.note) + "</p>", s.files.href) +
      card("Development", '<p class="state">' + label(s.development.state) + "</p><ul>" + req + '</ul><p class="note">' + esc(s.development.note) + "</p>", s.development.href) +
      card("Materials", simple(s.materials), s.materials.href) +
      card("Equipment", '<p class="state">' + label(s.equipment.state) + "</p><p>Library rows " + (s.equipment.count == null ? "Not reported" : esc(s.equipment.count)) + "</p><ul>" + stated + '</ul><p class="note">Stated facts are not equipment-library rows and are not costs.</p>', s.equipment.href) +
      card("Approvals", simple(s.approvals), s.approvals.href) +
      card("Quality", simple(s.quality), s.quality.href) +
      card("Scheduling", simple(s.scheduling), null) +
      card("Monitor", '<p class="state">' + label(monitor.state) + "</p><p>" + esc(monitor.note) + "</p>", monitor.href) +
      card("Owner actions", '<p class="state">' + label(owner.state) + "</p><p>Open " + (owner.open_count == null ? "Not reported" : esc(owner.open_count)) + "</p>", "/forge/monitor") +
      card("Administration", "<p>Storefront " + (admin.public_storefront ? "on" : "off") + "</p><p>Live payments " + (admin.live_payments_enabled ? "on" : "off") + "</p><p>Email " + esc(admin.email_delivery) + "</p>", admin.settings_href) +
      card("Connectors", '<p class="state">' + label(data.connectors.state) + '</p><p class="note">' + esc(data.connectors.note) + "</p>", null) +
      "</div>";
  }

  function card(title, body, href) {
    return '<section class="card"><h2>' + esc(title) + "</h2>" + body + link(href) + "</section>";
  }

  function simple(section) {
    var count = section.count == null ? "Not reported" : String(section.count);
    return '<p class="state">' + label(section.state) + "</p><p>" + esc(count) + '</p><p class="note">' + esc(section.note) + "</p>";
  }

  async function load() {
    var headers = { Accept: "application/json" };
    if (window.HoodooApi && HoodooApi.getToken && HoodooApi.getToken()) headers.Authorization = "Bearer " + HoodooApi.getToken();
    var response = await fetch("/api/v1/forge/home", { headers: headers, credentials: "same-origin", cache: "no-store" });
    if (response.status === 401) {
      window.location.href = "/login?next=/forge";
      return;
    }
    if (!response.ok) {
      document.getElementById("home").textContent = "Forge is not available to this account.";
      return;
    }
    render(await response.json());
  }

  load();
})();
