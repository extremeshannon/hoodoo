(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function show(view, api, setStatus) {
    view.innerHTML = "<h2>Owner setup</h2><p class='mfg-muted'>These counts are stored records. A section with no rows is not configured. Product checklist work stays on each product.</p><div id='setup-body'><p class='mfg-muted'>Loading.</p></div>";
    api.fetchJson("/mfg/setup").then(function (data) {
      var body = document.getElementById("setup-body");
      if (!body) return;
      var services = data.services || {};
      var rows = (data.sections || []).map(function (row) {
        var state = row.state === "recorded" ? "Recorded" : "Not configured";
        return "<tr><td><a href='" + esc(row.href) + "'>" + esc(row.title) + "</a></td><td>" + esc(state) + "</td><td>" + esc(row.count) + "</td><td>" + esc(row.next_action) + "</td><td>" + esc((row.depends_on || []).join(", ") || "None") + "</td></tr>";
      }).join("");
      var dropbox = (services.dropbox || []).map(function (row) {
        return esc(row.purpose) + ": " + esc(row.status);
      }).join("; ") || "Not configured";
      body.innerHTML = "<p>" + esc(data.recorded_sections) + " of " + esc(data.applicable_sections) + " setup sections have at least one record.</p><table class='mfg-table'><thead><tr><th>Section</th><th>Status</th><th>Records</th><th>Next</th><th>Depends on</th></tr></thead><tbody>" + rows + "</tbody></table><h3>External services</h3><ul><li>Public storefront: " + (services.public_storefront ? "on" : "off") + "</li><li>Live card payments: " + (services.live_payments_enabled ? "on" : "off") + "</li><li>Email: " + esc(services.email_delivery) + "</li><li>Stripe: " + esc(services.stripe) + "</li><li>Carrier billing: " + esc(services.carrier_billing) + "</li><li>Dropbox: " + dropbox + "</li><li>Enabled report jobs: " + esc(services.scheduled_jobs_enabled) + "</li><li>Latest verified backup: " + esc(services.latest_verified_backup || "Not recorded") + "</li><li>Offline recovery-key copies: " + esc(services.recovery_key_offline_copies) + "</li></ul>";
    }).catch(function (err) { setStatus(err.message); });
  }

  window.HoodooSetup = { show: show };
})();
