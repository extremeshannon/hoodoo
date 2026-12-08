(function () {
  "use strict";
  var match = location.pathname.match(/\/forge\/preview\/([^/]+)/i);
  var PID = match ? decodeURIComponent(match[1]).toUpperCase() : "";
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

  if (!PID) {
    app.innerHTML = "<p>Preview product id missing from URL.</p>";
    return;
  }
  Promise.all([
    get("/api/mfg/sizing/preview/" + encodeURIComponent(PID)),
    get("/api/mfg/sizing/internal/" + encodeURIComponent(PID)).catch(function () { return null; })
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