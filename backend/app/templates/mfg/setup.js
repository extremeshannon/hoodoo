(function () {
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
    });
  }

  function show(view, api, setStatus) {
    view.innerHTML = "<h2>Owner setup</h2><p class='mfg-muted'>These counts are stored records. A section with no rows is not configured. Product checklist work stays on each product.</p><div id='setup-body'><p class='mfg-muted'>Loading.</p></div>";
    var body = view.querySelector("#setup-body");
    api.fetchJson("/mfg/setup").then(function (data) {
      if (!body.isConnected) return;
      var services = data.services || {};
      var rows = (data.sections || []).map(function (row) {
        var state = row.state === "recorded" ? "Recorded" : "Not configured";
        var tone = row.state === "recorded" ? "mfg-ready" : "mfg-muted";
        return "<tr><td><button type='button' class='mfg-text-link' data-href='" + esc(row.href) + "'>" + esc(row.title) + "</button></td><td class='" + tone + "'>" + esc(state) + "</td><td>" + esc(row.count) + "</td><td>" + esc(row.next_action) + "</td><td class='mfg-muted'>" + esc((row.depends_on || []).join(", ") || "None") + "</td></tr>";
      }).join("");
      var dropbox = (services.dropbox || []).map(function (row) {
        return esc(row.purpose) + ": " + esc(row.status);
      }).join("; ") || "Not configured";
      body.innerHTML = "<p class='mfg-muted'>" + esc(data.recorded_sections) + " of " + esc(data.applicable_sections) + " setup sections have at least one record.</p><table class='mfg-table'><thead><tr><th>Section</th><th>Status</th><th>Records</th><th>Next</th><th>Depends on</th></tr></thead><tbody>" + rows + "</tbody></table><h3>External services</h3><ul class='mfg-muted'><li>Public storefront: " + (services.public_storefront ? "on" : "off") + "</li><li>Live card payments: " + (services.live_payments_enabled ? "on" : "off") + "</li><li>Email: " + esc(services.email_delivery) + "</li><li>Stripe: " + esc(services.stripe) + "</li><li>Carrier billing: " + esc(services.carrier_billing) + "</li><li>Dropbox: " + dropbox + "</li><li>Enabled report jobs: " + esc(services.scheduled_jobs_enabled) + "</li><li>Latest verified backup: " + esc(services.latest_verified_backup || "Not recorded") + "</li><li>Offline recovery-key copies: " + esc(services.recovery_key_offline_copies) + "</li></ul>";
      body.querySelectorAll("[data-href]").forEach(function (btn) {
        btn.addEventListener("click", function () { location.hash = btn.getAttribute("data-href"); });
      });
    }).catch(function (err) { if (body.isConnected) body.textContent = err.message; });
  }

  window.HoodooSetup = { show: show };
})();
