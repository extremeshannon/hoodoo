(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function roleChecks(name, roles, selected) {
    var chosen = {};
    (selected || []).forEach(function (code) { chosen[code] = true; });
    return "<fieldset class='mfg-sections'><legend>Manufacturing access</legend>"
      + roles.map(function (role) {
        return "<label><input type='checkbox' name='" + name + "' value='" + esc(role.code) + "'"
          + (chosen[role.code] ? " checked" : "") + "> " + esc(role.name) + "</label>";
      }).join("")
      + "</fieldset>";
  }

  function checkedCodes(form, name) {
    return Array.prototype.map.call(form.querySelectorAll("input[name='" + name + "']:checked"), function (box) {
      return box.value;
    });
  }

  function show(view, api, setStatus) {
    var catalog = { shop_roles: [], manufacturing_roles: [], accounts: [] };
    var editing = null;
    var showInactive = false;

    view.innerHTML = ""
      + "<h2>Accounts</h2>"
      + "<p class='mfg-muted'>Create logins, set a new password, and change shop or manufacturing access. Setting a login to Inactive blocks sign-in; set it back to Active to reactivate it. Accounts are not deleted, so past orders stay attached. The shop does not email the password.</p>"
      + "<h3>New login</h3>"
      + "<form id='acct-create' class='mfg-row'></form>"
      + "<h3>Logins</h3>"
      + "<label class='mfg-switch'>Show inactive<input id='acct-show-inactive' type='checkbox'></label>"
      + "<div id='acct-list'><p class='mfg-muted'>Loading.</p></div>"
      + "<div id='acct-edit'></div>";

    var createForm = view.querySelector("#acct-create");
    var listHost = view.querySelector("#acct-list");
    var editHost = view.querySelector("#acct-edit");
    view.querySelector("#acct-show-inactive").addEventListener("change", function (event) {
      showInactive = event.target.checked;
      paintList();
    });

    function shopOptions(selected) {
      return catalog.shop_roles.map(function (role) {
        return "<option value='" + esc(role.code) + "'" + (role.code === selected ? " selected" : "") + ">" + esc(role.name) + "</option>";
      }).join("");
    }

    function paintCreate() {
      var form = createForm;
      form.innerHTML = ""
        + "<label>Username<input name='username' autocomplete='off' maxlength='32'></label>"
        + "<label>Email<input name='email' type='email' autocomplete='off' required></label>"
        + "<label>Name<input name='full_name' autocomplete='off'></label>"
        + "<label>Password<input name='password' type='password' autocomplete='new-password' minlength='8' required></label>"
        + "<label>Shop role<select name='role'>" + shopOptions("staff") + "</select></label>"
        + roleChecks("mfg", catalog.manufacturing_roles, [])
        + "<button type='submit'>Create login</button>";
      form.onsubmit = function (event) {
        event.preventDefault();
        var data = {
          username: form.username.value,
          email: form.email.value,
          full_name: form.full_name.value,
          password: form.password.value,
          role: form.role.value,
          manufacturing_roles: checkedCodes(form, "mfg")
        };
        api.fetchJson("/admin/accounts", { method: "POST", body: JSON.stringify(data) }).then(function () {
          form.password.value = "";
          form.reset();
          setStatus("Login created.");
          load();
        }).catch(function (err) { setStatus(err.message); });
      };
    }

    function paintEdit() {
      var host = editHost;
      var row = catalog.accounts.filter(function (item) { return item.id === editing; })[0];
      if (!row) { host.innerHTML = ""; return; }
      host.innerHTML = ""
        + "<h3>Change " + esc(row.username || row.email) + "</h3>"
        + "<form id='acct-save' class='mfg-row'>"
        + "<label>Username<input name='username' autocomplete='off' maxlength='32' value='" + esc(row.username || "") + "'></label>"
        + "<label>Email<input name='email' type='email' autocomplete='off' required value='" + esc(row.email) + "'></label>"
        + "<label>Name<input name='full_name' autocomplete='off' value='" + esc(row.full_name || "") + "'></label>"
        + "<label>Shop role<select name='role'>" + shopOptions(row.role) + "</select></label>"
        + "<label class='mfg-switch'>Active<input name='is_active' type='checkbox'" + (row.is_active ? " checked" : "") + "></label>"
        + roleChecks("mfg", catalog.manufacturing_roles, row.manufacturing_roles)
        + "<button type='submit'>Save changes</button>"
        + "</form>"
        + "<form id='acct-password' class='mfg-row'>"
        + "<label>New password<input name='password' type='password' autocomplete='new-password' minlength='8' required></label>"
        + "<button type='submit'>Set password</button>"
        + "</form>";
      document.getElementById("acct-save").onsubmit = function (event) {
        event.preventDefault();
        var form = event.target;
        if (!form.is_active.checked && row.is_active && !window.confirm("Make this login inactive? They will not be able to sign in until it is set back to Active.")) return;
        var data = {
          username: form.username.value,
          email: form.email.value,
          full_name: form.full_name.value,
          role: form.role.value,
          is_active: form.is_active.checked,
          manufacturing_roles: checkedCodes(form, "mfg")
        };
        api.fetchJson("/admin/accounts/" + row.id, { method: "PATCH", body: JSON.stringify(data) }).then(function () {
          setStatus("Account saved.");
          load();
        }).catch(function (err) { setStatus(err.message); });
      };
      document.getElementById("acct-password").onsubmit = function (event) {
        event.preventDefault();
        var form = event.target;
        api.fetchJson("/admin/accounts/" + row.id + "/password", {
          method: "POST",
          body: JSON.stringify({ password: form.password.value })
        }).then(function () {
          form.password.value = "";
          setStatus("Password updated.");
        }).catch(function (err) { setStatus(err.message); });
      };
    }

    function paintList() {
      var host = listHost;
      var nInactive = catalog.accounts.filter(function (row) { return !row.is_active; }).length;
      var rows = catalog.accounts.filter(function (row) { return showInactive || row.is_active; });
      if (!rows.length) {
        host.innerHTML = "<p class='mfg-muted'>" + (catalog.accounts.length ? "No active logins." : "No logins yet.") + "</p>";
        return;
      }
      var names = {};
      catalog.manufacturing_roles.forEach(function (role) { names[role.code] = role.name; });
      host.innerHTML = "<table class='mfg-table'><thead><tr><th>Login</th><th>Shop role</th><th>Manufacturing</th><th>Status</th><th></th></tr></thead><tbody>"
        + rows.map(function (row) {
          var access = (row.manufacturing_roles || []).map(function (code) { return names[code] || code; }).join(", ");
          return "<tr><td>" + esc(row.username || "—") + "<br><span class='mfg-muted'>" + esc(row.email) + (row.full_name ? " · " + esc(row.full_name) : "") + "</span></td>"
            + "<td>" + esc(row.role) + "</td>"
            + "<td>" + esc(access || "None") + "</td>"
            + "<td>" + (row.is_active ? "Active" : "<span class='mfg-muted'>Inactive</span>") + "</td>"
            + "<td><button type='button' class='mfg-text-link' data-id='" + esc(row.id) + "'>Change</button></td></tr>";
        }).join("")
        + "</tbody></table>"
        + (!showInactive && nInactive ? "<p class='mfg-muted'>" + nInactive + " inactive login" + (nInactive === 1 ? " is" : "s are") + " hidden. Tick Show inactive to see or reactivate them.</p>" : "");
      host.querySelectorAll("button[data-id]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          editing = btn.getAttribute("data-id");
          paintEdit();
        });
      });
    }

    function load() {
      if (!listHost.isConnected) return;
      api.fetchJson("/admin/accounts").then(function (data) {
        if (!listHost.isConnected) return;
        catalog = data;
        paintCreate();
        paintList();
        paintEdit();
      }).catch(function (err) { if (listHost.isConnected) listHost.textContent = err.message; });
    }

    load();
  }

  window.HoodooAccounts = { show: show };
})();
