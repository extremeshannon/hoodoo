(function () {
  "use strict";
  var PID = "HF-APP-TSH-005";
  var app = document.getElementById("app");

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
  }

  function authHeaders() {
    var h = {};
    if (window.HoodooApi && HoodooApi.getToken) h.Authorization = "Bearer " + HoodooApi.getToken();
    return h;
  }

  function get(path) {
    return fetch(path, { credentials: "same-origin", headers: authHeaders() }).then(function (r) {
      if (!r.ok) throw new Error(path + " " + r.status);
      return r.json();
    });
  }

  Promise.all([
    get("/api/mfg/sizing/preview/" + PID),
    get("/api/mfg/sizing/internal/" + PID).catch(function () { return null; })
  ]).then(function (parts) {
    if (!window.HoodooSizingChart) {
      app.innerHTML = "<p>Sizing chart module failed to load.</p>";
      return;
    }
    HoodooSizingChart.mount(app, parts[0], { internal: parts[1], permanentId: PID });
  }).catch(function (err) {
    app.innerHTML = "<div><p>Preview unavailable. Sign in as staff with manufacturing access.</p><pre>" + esc(err.message) + "</pre></div>";
  });
})();