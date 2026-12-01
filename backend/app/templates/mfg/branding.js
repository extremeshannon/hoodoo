(function () {
  var TABS = [
    ["overview", "Overview"],
    ["artwork", "Artwork"],
    ["embroidery", "Embroidery"],
    ["screen", "Screen Printing"],
    ["dyesub", "Dye Sublimation"],
    ["clo3d", "CLO3D"],
    ["laser", "Laser & Embossing"],
    ["products", "Products"],
    ["approvals", "Approvals"],
    ["orders", "Orders"],
    ["files", "Files"],
    ["contacts", "Contacts"],
    ["notes", "Notes"]
  ];
  var FOLDERS = {
    artwork: "01 - Artwork/Original Customer Files",
    embroidery: "02 - Embroidery/Native Design Files",
    screen: "03 - Screen Printing/Master Designs",
    dyesub: "04 - Dye Sublimation/Master Artwork",
    clo3d: "05 - CLO3D/Projects",
    laser: "06 - Laser Cutting & Engraving",
    products: "08 - Products",
    approvals: "09 - Approvals",
    orders: "10 - Orders & Projects",
    files: "10 - Orders & Projects"
  };
  var PLANNED = {
    products: "Product variants and costing are planned. Files for this customer can be stored here.",
    approvals: "A customer approval workflow is planned. Approved files can be stored here.",
    orders: "Invoices and production orders are planned. Existing shop orders can be linked by id."
  };

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function show(view, api, setStatus) {
    var state = { tab: "overview", customer: null };
    view.innerHTML = "<h2>Customers</h2><div class='mfg-row'><label>Search<input id='brand-q' type='search' /></label><label>Status<select id='brand-status'><option value=''>Open</option><option value='active'>Active</option><option value='inactive'>Inactive</option><option value='archived'>Archived</option></select></label><button type='button' id='brand-search'>Search</button><button type='button' id='brand-new'>New customer</button></div><div id='brand-body'></div>";
    function refresh() {
      var q = document.getElementById("brand-q").value.trim();
      var status = document.getElementById("brand-status").value;
      var path = "/mfg/branding/customers?include_archived=" + (status === "archived" ? "true" : "false");
      if (q) path += "&q=" + encodeURIComponent(q);
      if (status) path += "&status=" + encodeURIComponent(status);
      api.fetchJson(path).then(renderList).catch(function (err) { setStatus(err.message); });
    }
    function renderList(rows) {
      state.customer = null;
      var body = document.getElementById("brand-body");
      if (!rows.length) {
        body.innerHTML = "<p class='mfg-muted'>No customers yet.</p>";
        return;
      }
      body.innerHTML = "<table class='mfg-table'><thead><tr><th>Code</th><th>Name</th><th>Type</th><th>Status</th><th>Dropbox</th></tr></thead><tbody>" + rows.map(function (row) {
        return "<tr class='mfg-click' data-id='" + row.id + "'><td>" + esc(row.code) + "</td><td><button type='button' class='mfg-text-link' data-id='" + row.id + "'>" + esc(row.display_name) + "</button></td><td>" + esc(row.customer_type) + "</td><td>" + esc(row.status) + "</td><td>" + esc(row.dropbox_path || "Not linked") + "</td></tr>";
      }).join("") + "</tbody></table>";
      body.querySelectorAll("[data-id]").forEach(function (el) {
        el.addEventListener("click", function () { openCustomer(el.getAttribute("data-id")); });
      });
    }
    function openCustomer(id) {
      api.fetchJson("/mfg/branding/customers/" + id).then(function (row) {
        state.customer = row;
        state.tab = "overview";
        renderCustomer();
      }).catch(function (err) { setStatus(err.message); });
    }
    function renderCustomer() {
      var row = state.customer;
      var body = document.getElementById("brand-body");
      body.innerHTML = "<p><button type='button' id='brand-back'>All customers</button></p><h2>" + esc(row.display_name) + "</h2><p class='mfg-muted'>" + esc(row.code) + " · " + esc(row.customer_type) + " · " + esc(row.status) + "</p><div class='mfg-tabs' id='brand-tabs'></div><div id='brand-tab'></div>";
      document.getElementById("brand-back").addEventListener("click", refresh);
      var tabs = document.getElementById("brand-tabs");
      TABS.forEach(function (pair) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = pair[1];
        if (pair[0] === state.tab) btn.setAttribute("aria-current", "true");
        btn.addEventListener("click", function () { state.tab = pair[0]; renderCustomer(); });
        tabs.appendChild(btn);
      });
      renderTab();
    }
    function renderTab() {
      var row = state.customer;
      var box = document.getElementById("brand-tab");
      if (state.tab === "overview") {
        box.innerHTML = "<form id='brand-access' class='mfg-row'><label class='mfg-address'>Address<textarea name='address' rows='3'>" + esc(row.address || "") + "</textarea></label><label class='mfg-switch'>Web access<input type='checkbox' name='web_access'" + (row.web_access ? " checked" : "") + " /></label><button type='submit'>Save customer</button></form><p>Dropbox: " + esc(row.dropbox_path || "Not linked") + "</p><p>Folder id: " + esc(row.dropbox_id || "None") + "</p><p>Template version: " + esc(row.template_version || "Not applied") + "</p><p>Sync: " + esc(row.sync_status) + "</p><div class='mfg-row'><button type='button' id='brand-preview'>Preview template</button><button type='button' id='brand-create-folders'>Create folder structure</button><button type='button' id='brand-sync'>Synchronize</button><button type='button' id='brand-archive'>Archive</button></div><label>Link existing folder<input id='brand-link-path' placeholder='/Apps/Hoodoo/01 - Branding/EXISTING' /></label><button type='button' id='brand-link'>Link folder</button><pre id='brand-preview-box' class='mfg-muted'></pre>";
        document.getElementById("brand-access").addEventListener("submit", function (event) {
          event.preventDefault();
          var form = event.target;
          api.fetchJson("/mfg/branding/customers/" + row.id, { method: "PATCH", body: JSON.stringify({ address: form.address.value, web_access: form.web_access.checked }) }).then(function () {
            setStatus(form.web_access.checked ? "Web access is on. No login was created." : "Web access is off.");
            openCustomer(row.id);
          }).catch(function (err) { setStatus(err.message); });
        });
        document.getElementById("brand-preview").addEventListener("click", function () {
          api.fetchJson("/mfg/branding/template").then(function (data) {
            document.getElementById("brand-preview-box").textContent = data.directories.map(function (item) { return (item.required ? "" : "(optional) ") + item.path; }).join("\n");
          }).catch(function (err) { setStatus(err.message); });
        });
        document.getElementById("brand-create-folders").addEventListener("click", function () {
          api.fetchJson("/mfg/branding/customers/" + row.id + "/folders", { method: "POST", body: JSON.stringify({ mode: "create" }) }).then(function () { setStatus("Folder structure is ready."); openCustomer(row.id); }).catch(function (err) { setStatus(err.message); });
        });
        document.getElementById("brand-link").addEventListener("click", function () {
          api.fetchJson("/mfg/branding/customers/" + row.id + "/folders", { method: "POST", body: JSON.stringify({ mode: "link", path: document.getElementById("brand-link-path").value }) }).then(function () { setStatus("Folder linked. Nothing was moved."); openCustomer(row.id); }).catch(function (err) { setStatus(err.message); });
        });
        document.getElementById("brand-sync").addEventListener("click", function () {
          api.fetchJson("/mfg/branding/customers/" + row.id + "/sync", { method: "POST", body: "{}" }).then(function () { setStatus("Synchronization finished."); openCustomer(row.id); }).catch(function (err) { setStatus(err.message); });
        });
        document.getElementById("brand-archive").addEventListener("click", function () {
          api.fetchJson("/mfg/branding/customers/" + row.id + "/archive", { method: "POST", body: "{}" }).then(function () { setStatus("Customer archived."); refresh(); }).catch(function (err) { setStatus(err.message); });
        });
        return;
      }
      if (state.tab === "contacts") {
        box.innerHTML = (row.contacts || []).map(function (item) {
          return "<p>" + esc(item.name) + (item.is_primary ? " · primary" : "") + "<br>" + esc(item.email || "") + " " + esc(item.phone || "") + "</p>";
        }).join("") || "<p class='mfg-muted'>No contacts yet.</p>";
        return;
      }
      if (state.tab === "notes") {
        box.innerHTML = "<p>" + esc(row.notes || "No notes.") + "</p><p class='mfg-muted'>Audit entries: " + (row.audit || []).length + "</p>";
        return;
      }
      var note = PLANNED[state.tab] ? "<p class='mfg-muted'>" + esc(PLANNED[state.tab]) + "</p>" : "";
      if (state.tab === "embroidery") {
        note += "<p class='mfg-muted'>Thread colors and stitch counts stay blank until you enter them. The thread library is planned.</p>" + (row.designs || []).map(function (item) {
          return "<p>" + esc(item.design_code) + " · " + esc(item.name) + " · " + esc(item.approval_status) + "</p>";
        }).join("") + "<div class='mfg-row'><label>Design name<input id='design-name' /></label><label>Code<input id='design-code' /></label><button type='button' id='design-save'>Save draft</button></div>";
      }
      var folder = FOLDERS[state.tab] || "";
      var files = (row.files || []).filter(function (file) {
        return !folder || !file.dropbox_path || file.dropbox_path.indexOf(folder) !== -1 || (file.folder || "").indexOf(folder) !== -1;
      });
      box.innerHTML = note + box.innerHTML + "<p>Directory: " + esc(folder || "Customer folder") + "</p><ul>" + files.map(function (file) {
        return "<li>" + esc(file.title) + " · " + esc(file.status || "") + "</li>";
      }).join("") + "</ul>" + (folder ? "<div class='mfg-row'><label>Upload<input id='brand-file' type='file' /></label><button type='button' id='brand-upload'>Upload into this directory</button></div>" : "");
      var saveDesign = document.getElementById("design-save");
      if (saveDesign) saveDesign.addEventListener("click", function () {
        api.fetchJson("/mfg/branding/customers/" + row.id + "/designs", { method: "POST", body: JSON.stringify({ name: document.getElementById("design-name").value, design_code: document.getElementById("design-code").value }) }).then(function () { setStatus("Draft saved."); openCustomer(row.id); }).catch(function (err) { setStatus(err.message); });
      });
      var upload = document.getElementById("brand-upload");
      if (upload) upload.addEventListener("click", function () {
        var input = document.getElementById("brand-file");
        if (!input.files || !input.files[0]) { setStatus("Choose a file."); return; }
        var data = new FormData();
        data.append("folder", folder);
        data.append("upload", input.files[0]);
        fetch(api.apiUrl("/mfg/branding/customers/" + row.id + "/files"), { method: "POST", headers: { Authorization: "Bearer " + api.getToken() }, body: data, credentials: "same-origin" }).then(function (res) { return res.json().then(function (body) { return { ok: res.ok, body: body }; }); }).then(function (result) {
          if (!result.ok) throw new Error((result.body && result.body.detail) || "Upload failed");
          setStatus("Uploaded into the customer folder.");
          openCustomer(row.id);
        }).catch(function (err) { setStatus(err.message); });
      });
    }
    document.getElementById("brand-search").addEventListener("click", refresh);
    document.getElementById("brand-new").addEventListener("click", function () {
      document.getElementById("brand-body").innerHTML = "<form id='brand-form' class='mfg-row'><label>Code<input name='code' required /></label><label>Display name<input name='display_name' required /></label><label>Legal name<input name='legal_name' /></label><label>Type<select name='customer_type'><option>business</option><option>individual</option><option>organization</option><option>internal</option></select></label><label>Website<input name='website' /></label><label>Primary contact<input name='contact_name' /></label><label>Email<input name='email' /></label><label>Phone<input name='phone' /></label><label class='mfg-address'>Address<textarea name='address' rows='3'></textarea></label><label class='mfg-switch'>Web access<input type='checkbox' name='web_access' /></label><label>Notes<textarea name='notes'></textarea></label><button type='submit'>Save customer</button></form><p class='mfg-muted'>Web access records that this customer may use the website. It does not create a login or open the public site. Saving the customer creates its Dropbox folder.</p>";
      document.getElementById("brand-form").addEventListener("submit", function (event) {
        event.preventDefault();
        var form = event.target;
        var payload = {
          code: form.code.value,
          display_name: form.display_name.value,
          legal_name: form.legal_name.value,
          customer_type: form.customer_type.value,
          website: form.website.value,
          notes: form.notes.value,
          address: form.address.value,
          web_access: form.web_access.checked,
          contacts: form.contact_name.value ? [{ name: form.contact_name.value, email: form.email.value, phone: form.phone.value, is_primary: true }] : []
        };
        api.fetchJson("/mfg/branding/customers", { method: "POST", body: JSON.stringify(payload) }).then(function (row) {
          if (row.dropbox_path && row.sync_status === "ready") setStatus("Customer saved. Dropbox folder created at " + row.dropbox_path + ".");
          else setStatus("Customer saved. The Dropbox folder was not created" + (row.sync_error ? ": " + row.sync_error : "."));
          openCustomer(row.id);
        }).catch(function (err) { setStatus(err.message); });
      });
    });
    refresh();
  }

  window.HoodooBranding = { show: show };
})();
