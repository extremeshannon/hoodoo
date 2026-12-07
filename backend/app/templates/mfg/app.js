(function () {
  var api = window.HoodooApi;
  var state = { me: null, section: "dashboard", categories: [], files: [], selected: null };
  var nav = document.getElementById("mfg-nav");
  var view = document.getElementById("mfg-view");
  var statusEl = document.getElementById("mfg-status");
  var denied = document.getElementById("mfg-denied");
  var labels = {
    dashboard: "Dashboard",
    branding: "Customers",
    products: "Products",
    patterns: "Patterns",
    files: "Files",
    materials: "Materials",
    thread: "Thread",
    inventory: "Inventory",
    purchasing: "Purchasing",
    sales: "Sales",
    designs: "Designs",
    equipment: "Equipment",
    instructions: "Instructions",
    suppliers: "Suppliers",
    locations: "Storage locations",
    bom: "BOM",
    configurator: "Configurator",
    store: "Store",
    shipping: "Shipping",
    reports: "Reports",
    floor: "Shop floor",
    production: "Production",
    setup: "Owner setup",
    shop: "Shop intake",
    accounts: "Accounts",
    settings: "Settings"
  };

  function setStatus(text) { statusEl.textContent = text || ""; }
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function renderNav() {
    var sections = (state.me && state.me.sections) || {};
    nav.innerHTML = "";
    Object.keys(labels).forEach(function (key) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.innerHTML = "<svg viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='1.8' aria-hidden='true'><rect x='4' y='4' width='7' height='7' rx='1'/><rect x='13' y='4' width='7' height='7' rx='1'/><rect x='4' y='13' width='7' height='7' rx='1'/><rect x='13' y='13' width='7' height='7' rx='1'/></svg><span>" + labels[key] + "</span>";
      var enabled = !!sections[key];
      if (key === "settings") enabled = !!(state.me && (state.me.can_admin || state.me.can_backup));
      if (key === "accounts") enabled = !!(state.me && state.me.shop_role === "admin");
      btn.disabled = !enabled;
      if (!enabled) {
        btn.title = key === "settings"
          ? "Manufacturing administrator required"
          : key === "accounts"
            ? "Admin login required"
            : key === "products"
              ? "Manufacturing product access required"
              : "Not in this phase";
      }
      if (key === state.section) btn.setAttribute("aria-current", "page");
      btn.addEventListener("click", function () {
        var next = "#" + key;
        if ((location.hash || "") === next) {
          openFromHash();
          return;
        }
        location.hash = next;
      });
      nav.appendChild(btn);
    });
  }

  // Section scripts load on first use instead of all 17 on every page view.
  var SECTION_SCRIPTS = {
    products: ["products"], patterns: ["patterns"], materials: ["library"], thread: ["library"],
    inventory: ["inventory"], purchasing: ["inventory"], sales: ["sales"], equipment: ["equipment"],
    bom: ["costing"], configurator: ["configurator"], store: ["commerce"], production: ["production"],
    shipping: ["fulfillment"], reports: ["reports"], floor: ["floor"], setup: ["setup"], shop: ["shop"],
    accounts: ["accounts"]
  };
  var scriptLoads = {};

  function loadScript(name) {
    if (!scriptLoads[name]) {
      scriptLoads[name] = new Promise(function (resolve) {
        var tag = document.createElement("script");
        tag.src = "/manufacturing/" + name + ".js";
        tag.onload = tag.onerror = function () { resolve(); };  // a failed load shows the normal "not available" view
        document.head.appendChild(tag);
      });
    }
    return scriptLoads[name];
  }

  function sectionScripts(section) {
    var names = (SECTION_SCRIPTS[section] || []).filter(function (name) { return !scriptLoads[name] || !scriptLoads[name].done; });
    if (!names.length) return null;
    return Promise.all(names.map(function (name) {
      return loadScript(name).then(function () { scriptLoads[name].done = true; });
    }));
  }

  function openFromHash() {
    var early = (location.hash || "").replace(/^#/, "").split("/").filter(Boolean)[0];
    var pending = early && labels[early] ? sectionScripts(early) : null;
    if (pending) {
      pending.then(openFromHash);
      return;
    }
    var bits = (location.hash || "").replace(/^#/, "").split("/").filter(Boolean);
    var section = bits[0] && labels[bits[0]] ? bits[0] : "dashboard";
    var sections = (state.me && state.me.sections) || {};
    state.section = section;
    state.selected = null;
    setStatus("");
    var heading = document.querySelector("h1.app-title");
    if (heading) heading.hidden = section === "products";
    renderNav();
    var allowed = section === "accounts" ? state.me.shop_role === "admin" : sections[section];
    if (!allowed) {
      view.innerHTML = "<h2>" + esc(labels[section]) + "</h2><p>You do not have access to this section.</p>";
      return;
    }
    if (section === "products" && window.HoodooProducts) {
      window.HoodooProducts.show(view, api, setStatus, bits[1] || null, state.me.can_approve);
      return;
    }
    if (section === "patterns" && window.HoodooPatterns) {
      window.HoodooPatterns.show(view, api, setStatus, bits[1] || null, bits[2] || null);
      return;
    }
    if (section === "materials" && window.HoodooLibrary) {
      window.HoodooLibrary.materials(view, api, setStatus);
      return;
    }
    if (section === "thread" && window.HoodooLibrary) {
      window.HoodooLibrary.threads(view, api, setStatus);
      return;
    }
    showSection();
  }

  function showSection() {
    if (state.section === "dashboard") return showDashboard();
    if (state.section === "branding" && window.HoodooBranding) return window.HoodooBranding.show(view, api, setStatus);
    if (state.section === "products" && window.HoodooProducts) return window.HoodooProducts.show(view, api, setStatus, null, state.me.can_approve);
    if (state.section === "patterns" && window.HoodooPatterns) return window.HoodooPatterns.show(view, api, setStatus, null, null);
    if (state.section === "materials" && window.HoodooLibrary) return window.HoodooLibrary.materials(view, api, setStatus);
    if (state.section === "thread" && window.HoodooLibrary) return window.HoodooLibrary.threads(view, api, setStatus);
    if ((state.section === "inventory" || state.section === "purchasing") && window.HoodooInventory) return window.HoodooInventory.show(view, api, setStatus, state.section);
    if (state.section === "sales" && window.HoodooSales) return window.HoodooSales.show(view, api, setStatus);
    if (state.section === "equipment" && window.HoodooEquipment) return window.HoodooEquipment.show(view, api, setStatus);
    if (state.section === "instructions") {
      view.innerHTML = "<h2>Instructions</h2><p class='mfg-muted'>Instructions stay with the approved revision. None are invented here.</p><div id='inst-list'>Loading.</div>";
      var host = view.querySelector("#inst-list");
      api.fetchJson("/mfg/equipment/instructions").then(function (rows) {
        if (!host.isConnected) return;
        if (!rows.length) { host.textContent = "Not configured. No manufacturing instructions are recorded."; return; }
        host.innerHTML = "<table class='mfg-table'><tbody>" + rows.map(function (row) {
          return "<tr><td>" + esc(row.code) + "</td><td>" + esc(row.name) + "</td><td>" + esc(row.kind) + "</td></tr>";
        }).join("") + "</tbody></table>";
      }).catch(function (err) { if (host.isConnected) host.textContent = err.message; });
      return;
    }
    if (state.section === "bom" && window.HoodooCosting) return window.HoodooCosting.show(view, api, setStatus);
    if (state.section === "configurator" && window.HoodooConfigurator) return window.HoodooConfigurator.show(view, api, setStatus);
    if (state.section === "store" && window.HoodooCommerce) return window.HoodooCommerce.show(view, api, setStatus);
    if (state.section === "production" && window.HoodooProduction) return window.HoodooProduction.show(view, api, setStatus);
    if (state.section === "shipping" && window.HoodooFulfillment) return window.HoodooFulfillment.show(view, api, setStatus);
    if (state.section === "reports" && window.HoodooReports) return window.HoodooReports.show(view, api, setStatus);
    if (state.section === "floor" && window.HoodooFloor) return window.HoodooFloor.show(view, api, setStatus);
    if (state.section === "setup" && window.HoodooSetup) return window.HoodooSetup.show(view, api, setStatus);
    if (state.section === "shop" && window.HoodooShop) return window.HoodooShop.show(view, api, setStatus);
    if (state.section === "designs") {
      view.innerHTML = "<h2>Designs</h2><p class='mfg-muted'>These are customer artwork records. Garment models are separate, and none are loaded.</p><div id='design-list'>Loading.</div>";
      var host = view.querySelector("#design-list");
      api.fetchJson("/mfg/branding/designs").then(function (rows) {
        if (!host.isConnected) return;
        if (!rows.length) { host.textContent = "Not configured. No customer designs are recorded."; return; }
        host.innerHTML = "<table class='mfg-table'><tbody>" + rows.map(function (row) {
          return "<tr><td>" + esc(row.customer_code) + "</td><td>" + esc(row.design_code) + "</td><td>" + esc(row.name) + "</td><td>" + esc(row.approval_status) + "</td></tr>";
        }).join("") + "</tbody></table>";
      }).catch(function (err) { if (host.isConnected) host.textContent = err.message; });
      return;
    }
    if (state.section === "files") return showFiles();
    if (state.section === "suppliers") return showSuppliers();
    if (state.section === "locations") return showLocations();
    if (state.section === "accounts" && window.HoodooAccounts) return window.HoodooAccounts.show(view, api, setStatus);
    if (state.section === "settings") return showSettings();
    view.innerHTML = "<p class='mfg-muted'>This section is not in the current phase.</p>";
  }

  function showDashboard() {
    view.innerHTML = "<p class='mfg-muted'>Library foundation. Pattern geometry is stored in millimetres when pattern records are added. No sample products are loaded.</p><div class='mfg-cards' id='mfg-cards'>Loading summary…</div>";
    var cards = view.querySelector("#mfg-cards");
    api.fetchJson("/mfg/summary").then(function (data) {
      if (!cards.isConnected) return;
      cards.textContent = "";
      [["Files", data.files], ["Unassigned", data.unassigned], ["Suppliers", data.suppliers], ["Locations", data.locations]].forEach(function (pair) {
        var card = document.createElement("div");
        card.className = "mfg-card";
        card.innerHTML = "<strong>" + esc(pair[1]) + "</strong>" + esc(pair[0]);
        cards.appendChild(card);
      });
    }).catch(function (err) { if (cards.isConnected) { cards.textContent = err.message; } });
  }

  function loadCategories() {
    return api.fetchJson("/mfg/file-categories").then(function (rows) {
      state.categories = rows || [];
      return state.categories;
    });
  }

  function categoryOptions(selected) {
    return state.categories.map(function (cat) {
      return "<option value='" + cat.id + "'" + (String(cat.id) === String(selected) ? " selected" : "") + ">" + esc(cat.name) + "</option>";
    }).join("");
  }

  function showFiles() {
    view.innerHTML = ""
      + "<div class='mfg-drop' id='mfg-drop'><p>Drop files here, or choose files. Pick a category before upload.</p>"
      + "<div class='mfg-row'><label>Category<select id='mfg-category'></select></label>"
      + "<label>Description<input id='mfg-description' type='text' maxlength='2000' /></label>"
      + "<label>Tags<input id='mfg-tags' type='text' placeholder='comma separated' /></label>"
      + "<label>Files<input id='mfg-file' type='file' multiple /></label>"
      + "<button type='button' class='btn btn-primary' id='mfg-upload'>Upload</button></div></div>"
      + "<div class='mfg-row'><label>Search<input id='mfg-q' type='search' /></label>"
      + "<label>Tag<input id='mfg-tag' type='text' /></label>"
      + "<label><span>Unassigned</span><input id='mfg-unassigned' type='checkbox' /></label>"
      + "<button type='button' id='mfg-search'>Search</button></div>"
      + "<div class='mfg-row'><label>Move selected to<select id='mfg-bulk-category'></select></label>"
      + "<button type='button' id='mfg-bulk'>Categorize</button></div>"
      + "<div class='mfg-table-scroll'><table class='mfg-table'><thead><tr><th></th><th>File</th><th>Category</th><th>Version</th><th>Status</th><th>Tags</th></tr></thead><tbody id='mfg-files'></tbody></table></div>"
      + "<div id='mfg-detail'></div>";
    var category = document.getElementById("mfg-category");
    var bulk = document.getElementById("mfg-bulk-category");
    var upload = document.getElementById("mfg-upload");
    var categorize = document.getElementById("mfg-bulk");
    var categoryError = document.createElement("p");
    categoryError.setAttribute("role", "alert");
    categoryError.hidden = true;
    var retry = document.createElement("button");
    retry.type = "button";
    retry.textContent = "Retry loading categories";
    retry.hidden = true;
    category.parentNode.after(categoryError, retry);
    retry.addEventListener("click", refreshCategories);
    bindFiles();
    refreshFiles();
    refreshCategories();

    function refreshCategories() {
      retry.hidden = true;
      categoryError.hidden = true;
      upload.disabled = categorize.disabled = true;
      loadCategories().then(function () {
        if (!category.isConnected) return;
        category.innerHTML = bulk.innerHTML = categoryOptions();
        upload.disabled = !state.me.can_upload || !category.options.length;
        categorize.disabled = !state.me.can_upload || !bulk.options.length;
      }).catch(function (err) {
        if (!category.isConnected) return;
        retry.hidden = false;
        categoryError.textContent = "Could not load file categories. " + err.message;
        categoryError.hidden = false;
      });
    }
  }

  function bindFiles() {
    var drop = document.getElementById("mfg-drop");
    ["dragenter", "dragover"].forEach(function (name) {
      drop.addEventListener(name, function (event) { event.preventDefault(); drop.classList.add("drag"); });
    });
    ["dragleave", "drop"].forEach(function (name) {
      drop.addEventListener(name, function (event) { event.preventDefault(); drop.classList.remove("drag"); });
    });
    drop.addEventListener("drop", function (event) {
      var input = document.getElementById("mfg-file");
      input.files = event.dataTransfer.files;
    });
    document.getElementById("mfg-upload").addEventListener("click", uploadSelected);
    document.getElementById("mfg-search").addEventListener("click", refreshFiles);
    document.getElementById("mfg-bulk").addEventListener("click", categorizeSelected);
  }

  var fileListRequest = 0;

  function refreshFiles() {
    var body = document.getElementById("mfg-files");
    if (!body.isConnected) return;
    var request = ++fileListRequest;
    body.innerHTML = "<tr><td colspan='6'>Loading files…</td></tr>";
    var params = [];
    var q = document.getElementById("mfg-q").value.trim();
    var tag = document.getElementById("mfg-tag").value.trim();
    if (q) params.push("q=" + encodeURIComponent(q));
    if (tag) params.push("tag=" + encodeURIComponent(tag));
    if (document.getElementById("mfg-unassigned").checked) params.push("unassigned=true");
    var path = "/mfg/files" + (params.length ? "?" + params.join("&") : "");
    api.fetchJson(path).then(function (rows) {
      if (!body.isConnected || request !== fileListRequest) return;
      if (!Array.isArray(rows)) throw new Error("Unexpected file list response.");
      state.files = rows;
      body.innerHTML = "";
      if (!state.files.length) {
        body.innerHTML = "<tr><td colspan='6' class='mfg-muted'>No files yet.</td></tr>";
        return;
      }
      state.files.forEach(function (file) {
        var tr = document.createElement("tr");
        var latest = file.latest || {};
        tr.innerHTML = "<td><input type='checkbox' data-id='" + file.id + "' /></td><td><button type='button' data-open='" + file.id + "'>" + esc(file.title) + "</button></td><td>" + esc(file.category_name) + "</td><td>" + esc(latest.version_number || "") + "</td><td>" + esc(latest.status || "") + "</td><td>" + esc((file.tags || []).join(", ")) + "</td>";
        body.appendChild(tr);
      });
      body.querySelectorAll("[data-open]").forEach(function (btn) {
        btn.addEventListener("click", function () { openFile(btn.getAttribute("data-open")); });
      });
    }).catch(function (err) {
      if (!body.isConnected || request !== fileListRequest) return;
      body.innerHTML = "<tr><td colspan='6'><span role='alert'>" + esc("Could not load files. " + err.message)
        + "</span> <button type='button'>Retry</button></td></tr>";
      body.querySelector("button").addEventListener("click", refreshFiles);
    });
  }

  function uploadSelected() {
    var input = document.getElementById("mfg-file");
    if (!input.files || !input.files.length) { setStatus("Choose one or more files."); return; }
    var data = new FormData();
    data.append("category_id", document.getElementById("mfg-category").value);
    data.append("description", document.getElementById("mfg-description").value);
    data.append("tags", document.getElementById("mfg-tags").value);
    Array.prototype.forEach.call(input.files, function (file) { data.append("files", file); });
    setStatus("Uploading…");
    fetch(api.apiUrl("/mfg/files"), {
      method: "POST",
      headers: { Authorization: "Bearer " + api.getToken() },
      body: data,
      credentials: "same-origin"
    }).then(function (res) { return res.json().then(function (body) { return { ok: res.ok, body: body }; }); })
      .then(function (result) {
        if (!result.ok) throw new Error((result.body && result.body.detail) || "Upload failed");
        var dupes = (result.body.items || []).filter(function (item) { return item.duplicate; }).length;
        setStatus("Uploaded " + (result.body.items || []).length + " file(s)." + (dupes ? " " + dupes + " matched an existing checksum." : ""));
        input.value = "";
        refreshFiles();
      }).catch(function (err) { setStatus(err.message); });
  }

  function categorizeSelected() {
    var ids = [];
    document.querySelectorAll("#mfg-files input[type=checkbox]:checked").forEach(function (box) { ids.push(box.getAttribute("data-id")); });
    if (!ids.length) { setStatus("Select files to categorize."); return; }
    api.fetchJson("/mfg/files/categorize", {
      method: "POST",
      body: JSON.stringify({ file_ids: ids, category_id: Number(document.getElementById("mfg-bulk-category").value) })
    }).then(function () { setStatus("Categories updated."); refreshFiles(); })
      .catch(function (err) { setStatus(err.message); });
  }

  var fileDetailRequest = 0;

  function openFile(id) {
    var detail = view.querySelector("#mfg-detail");
    if (!detail) return;
    var request = ++fileDetailRequest;
    detail.textContent = "Loading file…";
    api.fetchJson("/mfg/files/" + id).then(function (file) {
      if (!detail.isConnected || request !== fileDetailRequest) return;
      state.selected = file;
      var versions = (file.versions || []).map(function (version) {
        return "<li>v" + esc(version.version_number) + " · " + esc(version.status) + " · " + esc(version.original_filename)
          + " · " + esc(version.byte_size) + " bytes"
          + (state.me.can_download ? " · <button type='button' data-dl='" + version.id + "'>Download</button>" : "")
          + "</li>";
      }).join("");
      detail.innerHTML = "<div class='mfg-detail'><h2>" + esc(file.title) + "</h2><p>" + esc(file.description || "No description") + "</p><ul>" + versions + "</ul>"
        + (state.me.can_upload ? "<div class='mfg-row'><label>New version<input id='mfg-new-version' type='file' /></label><button type='button' id='mfg-add-version'>Add version</button></div>" : "")
        + "<div id='mfg-used'></div></div>";
      detail.querySelectorAll("[data-dl]").forEach(function (btn) {
        btn.addEventListener("click", function () { downloadVersion(btn.getAttribute("data-dl")); });
      });
      var add = document.getElementById("mfg-add-version");
      if (add) add.addEventListener("click", function () { addVersion(file.id); });
      api.fetchJson("/mfg/files/" + id + "/where-used").then(function (used) {
        var box = document.getElementById("mfg-used");
        if (!box.isConnected) return;
        var count = (used.associations || []).length + (used.derivatives || []).length + (used.derived_from || []).length;
        box.innerHTML = "<p class='mfg-muted'>Where-used links: " + count + "</p>";
      }).catch(function () {});
    }).catch(function (err) {
      if (detail.isConnected && request === fileDetailRequest) detail.textContent = err.message;
    });
  }

  function addVersion(fileId) {
    var input = document.getElementById("mfg-new-version");
    if (!input.files || !input.files[0]) { setStatus("Choose a file for the new version."); return; }
    var data = new FormData();
    data.append("file", input.files[0]);
    fetch(api.apiUrl("/mfg/files/" + fileId + "/versions"), {
      method: "POST",
      headers: { Authorization: "Bearer " + api.getToken() },
      body: data,
      credentials: "same-origin"
    }).then(function (res) { return res.json().then(function (body) { return { ok: res.ok, body: body }; }); })
      .then(function (result) {
        if (!result.ok) throw new Error((result.body && result.body.detail) || "Version upload failed");
        setStatus("Version " + result.body.version_number + " added.");
        openFile(fileId);
        refreshFiles();
      }).catch(function (err) { setStatus(err.message); });
  }

  function downloadVersion(id) {
    api.downloadManufacturingVersion(id).catch(function (err) { setStatus(err.message); });
  }

  function showSuppliers() {
    view.innerHTML = "<h2>Suppliers</h2><div class='mfg-row'><label>Name<input id='sup-name' /></label><label>Code<input id='sup-code' /></label><button type='button' id='sup-add'>Add supplier</button><a id='sup-export' href='#'>Export CSV</a></div><table class='mfg-table'><thead><tr><th>Code</th><th>Name</th><th>Phone</th></tr></thead><tbody id='sup-rows'><tr><td colspan='3'>Loading suppliers…</td></tr></tbody></table>";
    var body = view.querySelector("#sup-rows");
    document.getElementById("sup-add").addEventListener("click", function () {
      api.fetchJson("/mfg/suppliers", { method: "POST", body: JSON.stringify({ name: document.getElementById("sup-name").value, code: document.getElementById("sup-code").value || null }) })
        .then(function () { if (body.isConnected) { setStatus("Supplier saved."); showSuppliers(); } })
        .catch(function (err) { setStatus(err.message); });
    });
    document.getElementById("sup-export").addEventListener("click", function (event) {
      event.preventDefault();
      fetch(api.apiUrl("/mfg/suppliers/export.csv"), { headers: { Authorization: "Bearer " + api.getToken() } })
        .then(function (res) { return res.blob(); })
        .then(function (blob) {
          var url = URL.createObjectURL(blob);
          var link = document.createElement("a");
          link.href = url;
          link.download = "suppliers.csv";
          link.click();
          URL.revokeObjectURL(url);
        });
    });
    api.fetchJson("/mfg/suppliers").then(function (rows) {
      if (!body.isConnected) return;
      body.textContent = "";
      if (!rows.length) { body.innerHTML = "<tr><td class='mfg-muted'>No suppliers yet.</td></tr>"; return; }
      body.innerHTML = rows.map(function (row) {
        return "<tr class='mfg-click' data-id='" + row.id + "'><td>" + esc(row.code || "") + "</td><td><button type='button' class='mfg-text-link' data-id='" + row.id + "'>" + esc(row.name) + "</button></td><td>" + esc(row.phone || "") + "</td></tr>";
      }).join("");
      body.querySelectorAll("[data-id]").forEach(function (el) {
        el.addEventListener("click", function () {
          var found = rows.filter(function (row) { return String(row.id) === el.getAttribute("data-id"); })[0];
          if (found) openSupplier(found);
        });
      });
    }).catch(function (err) { if (body.isConnected) { body.textContent = ""; setStatus(err.message); } });
  }

  function openSupplier(row) {
    view.innerHTML = "<p><button type='button' id='sup-back'>All suppliers</button></p><h2>" + esc(row.name) + "</h2><form id='sup-edit' class='mfg-row'><label>Name<input name='name' required value='" + esc(row.name) + "' /></label><label>Code<input name='code' value='" + esc(row.code || "") + "' /></label><label>Contact<input name='contact_name' value='" + esc(row.contact_name || "") + "' /></label><label>Phone<input name='phone' value='" + esc(row.phone || "") + "' /></label><label>Email<input name='email' type='email' value='" + esc(row.email || "") + "' /></label><label class='mfg-address'>Address<textarea name='address' rows='3'>" + esc(row.address || "") + "</textarea></label><button type='submit'>Save supplier</button></form>";
    document.getElementById("sup-back").addEventListener("click", showSuppliers);
    var form = view.querySelector("#sup-edit");
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var data = Object.fromEntries(new FormData(event.target).entries());
      ["code", "contact_name", "phone", "email", "address"].forEach(function (key) {
        if (!data[key]) data[key] = null;
      });
      data.active = row.active !== false;
      api.fetchJson("/mfg/suppliers/" + row.id, { method: "PATCH", body: JSON.stringify(data) }).then(function (saved) {
        if (!form.isConnected) return;
        setStatus("Supplier saved.");
        openSupplier(saved);
      }).catch(function (err) { setStatus(err.message); });
    });
  }

  function showLocations() {
    view.innerHTML = "<div class='mfg-row'><label>Code<input id='loc-code' /></label><label>Name<input id='loc-name' /></label><label>Kind<select id='loc-kind'><option>bin</option><option>shelf</option><option>rack</option><option>room</option><option>other</option></select></label><button type='button' id='loc-add'>Add location</button></div><table class='mfg-table'><tbody id='loc-rows'><tr><td colspan='3'>Loading locations…</td></tr></tbody></table>";
    var body = view.querySelector("#loc-rows");
    document.getElementById("loc-add").addEventListener("click", function () {
      api.fetchJson("/mfg/locations", { method: "POST", body: JSON.stringify({ code: document.getElementById("loc-code").value, name: document.getElementById("loc-name").value, kind: document.getElementById("loc-kind").value }) })
        .then(function () { if (body.isConnected) { setStatus("Location saved."); showLocations(); } })
        .catch(function (err) { setStatus(err.message); });
    });
    api.fetchJson("/mfg/locations").then(function (rows) {
      if (!body.isConnected) return;
      body.textContent = "";
      if (!rows.length) { body.innerHTML = "<tr><td class='mfg-muted'>No storage locations yet.</td></tr>"; return; }
      rows.forEach(function (row) {
        var tr = document.createElement("tr");
        tr.innerHTML = "<td>" + esc(row.code) + "</td><td>" + esc(row.name) + "</td><td>" + esc(row.kind) + "</td>";
        body.appendChild(tr);
      });
    }).catch(function (err) { if (body.isConnected) { body.textContent = ""; setStatus(err.message); } });
  }

  function showSettings() {
    view.innerHTML = "<h2>Storage providers</h2><div id='mfg-storage'>Loading storage…</div><h2>Backup management</h2><div id='mfg-backup'>Loading backup status…</div>";
    if (state.me.can_admin) loadStorage(view.querySelector("#mfg-storage"));
    else document.getElementById("mfg-storage").innerHTML = "<p class='mfg-muted'>Provider connections require manufacturing administration.</p>";
    if (state.me.can_backup) loadBackup(view.querySelector("#mfg-backup"));
    else document.getElementById("mfg-backup").innerHTML = "<p class='mfg-muted'>Backup controls require the separate backup permission.</p>";
  }

  function loadStorage(box) {
    if (!box.isConnected) return;
    api.fetchJson("/mfg/settings/storage").then(function (data) {
      if (!box.isConnected) return;
      var quota = data.quota || {};
      box.innerHTML = ""
        + "<p>Connection: " + esc(data.connection) + "</p>"
        + "<p>Account: " + esc(data.account || "Not connected") + "</p>"
        + "<p>Default provider: " + esc(data.default_provider) + "</p>"
        + "<p>Roots: " + esc((data.roots || []).join(", ") || "None selected") + "</p>"
        + "<p>Quota used: " + esc(quota.used == null ? "Unknown" : quota.used) + " / " + esc(quota.allocated == null ? "Unknown" : quota.allocated) + "</p>"
        + "<p>Available: " + esc(quota.available == null ? "Unknown" : quota.available) + "</p>"
        + "<p>Last synchronization: " + esc(data.last_sync || "Never") + "</p>"
        + "<p>Files linked: " + esc(data.files_linked) + "</p>"
        + "<p>Pending revisions: " + esc(data.pending_revisions) + "</p>"
        + "<p>Missing files: " + esc(data.missing_files) + "</p>"
        + "<p>Errors: " + esc((data.errors || []).join("; ") || "None") + "</p>"
        + "<div class='mfg-row'><button type='button' id='mfg-connect'>Connect Dropbox</button>"
        + "<button type='button' id='mfg-reconnect'>Reconnect</button>"
        + "<button type='button' id='mfg-disconnect'>Disconnect</button>"
        + "<button type='button' id='mfg-sync'>Synchronize</button></div>"
        + "<div class='mfg-row'><label>Manufacturing root<input id='mfg-root' placeholder='/Manufacturing' /></label>"
        + "<button type='button' id='mfg-save-root'>Save root</button></div>"
        + "<p class='mfg-muted'>Callback to register: " + esc(data.callback_url) + "</p>";
      document.getElementById("mfg-connect").addEventListener("click", function () { connectDropbox("manufacturing"); });
      document.getElementById("mfg-reconnect").addEventListener("click", function () { connectDropbox("manufacturing"); });
      document.getElementById("mfg-disconnect").addEventListener("click", function () {
        api.fetchJson("/mfg/dropbox/manufacturing/disconnect", { method: "POST", body: "{}" }).then(function () { loadStorage(box); }).catch(function (err) { setStatus(err.message); });
      });
      document.getElementById("mfg-sync").addEventListener("click", function () {
        api.fetchJson("/mfg/dropbox/sync", { method: "POST", body: "{}" }).then(function () { if (box.isConnected) { setStatus("Synchronization finished."); loadStorage(box); } }).catch(function (err) { setStatus(err.message); });
      });
      document.getElementById("mfg-save-root").addEventListener("click", function () {
        api.fetchJson("/mfg/dropbox/roots", { method: "POST", body: JSON.stringify({ paths: [document.getElementById("mfg-root").value], replace: false }) })
          .then(function () { if (box.isConnected) { setStatus("Root saved."); loadStorage(box); } }).catch(function (err) { setStatus(err.message); });
      });
    }).catch(function (err) { if (box.isConnected) { box.textContent = err.message; } });
  }

  function loadBackup(box) {
    if (!box.isConnected) return;
    api.fetchJson("/mfg/settings/backup").then(function (data) {
      if (!box) return;
      var next = data.next_scheduled || {};
      box.innerHTML = ""
        + "<p>Backup connection: " + esc(data.connection) + "</p>"
        + "<p>Account: " + esc(data.account || "Not connected") + "</p>"
        + "<p>Last successful backup: " + esc(data.last_success || "Never") + "</p>"
        + "<p>Next database backup: " + esc(next.database || "") + "</p>"
        + "<p>Database: " + esc((data.database || {}).status) + " · " + esc((data.database || {}).bytes || 0) + " bytes</p>"
        + "<p>Website: " + esc((data.website || {}).status) + " · " + esc((data.website || {}).bytes || 0) + " bytes</p>"
        + (data.configuration ? "<p>Configuration: " + esc(data.configuration.status) + " · " + esc(data.configuration.bytes || 0) + " bytes</p>" : "")
        + "<p>Manufacturing archive: " + esc((data.manufacturing || {}).status) + " · " + esc((data.manufacturing || {}).bytes || 0) + " bytes</p>"
        + "<p>Integrity: " + esc(data.integrity) + "</p>"
        + "<p>Last restore verification: " + esc(data.last_restore_verification || "Never") + "</p>"
        + "<p>Verified generations: " + esc((data.retention || {}).verified_generations || 0) + "</p>"
        + "<p>Errors: " + esc((data.errors || []).join("; ") || "None") + "</p>"
        + "<p class='mfg-muted'>Callback to register: " + esc(data.callback_url) + "</p>"
        + "<div class='mfg-row'><button type='button' id='bak-connect'>Connect backup Dropbox</button>"
        + "<button type='button' id='bak-run'>Run backup</button>"
        + "<button type='button' id='bak-verify'>Verify</button></div>";
      document.getElementById("bak-connect").addEventListener("click", function () { connectDropbox("backup"); });
      document.getElementById("bak-run").addEventListener("click", function () {
        api.fetchJson("/mfg/backups/run", { method: "POST", body: JSON.stringify({ kind: "all" }) }).then(function (result) {
          if (!box.isConnected) return;
          setStatus("Backup " + (result.recovery_point || "") + " finished.");
          loadBackup(box);
        }).catch(function (err) { setStatus(err.message); });
      });
      document.getElementById("bak-verify").addEventListener("click", function () {
        api.fetchJson("/mfg/backups/run", { method: "POST", body: JSON.stringify({ kind: "verify" }) }).then(function () {
          setStatus("Verification finished.");
        }).catch(function (err) { setStatus(err.message); });
      });
    }).catch(function (err) { if (box.isConnected) { box.textContent = err.message; } });
  }

  function connectDropbox(purpose) {
    api.fetchJson("/mfg/dropbox/" + purpose + "/connect", { method: "POST", body: "{}" }).then(function (data) {
      if (!data.authorize_url) throw new Error("Dropbox did not return an authorization URL");
      window.location.href = data.authorize_url;
    }).catch(function (err) { setStatus(err.message); });
  }

  if (!api || !api.getToken()) {
    denied.hidden = false;
    denied.textContent = "Sign in with a manufacturing account to use this page.";
    return;
  }
  api.fetchJson("/mfg/me").then(function (me) {
    state.me = me;
    window.addEventListener("hashchange", openFromHash);
    openFromHash();
  }).catch(function () {
    denied.hidden = false;
  });
})();
