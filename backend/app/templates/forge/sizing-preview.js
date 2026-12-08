(function () {
  "use strict";
  var PID = "HF-APP-TSH-005";
  var app = document.getElementById("app");
  var state = { unit: "in", size: "M", bundle: null, internal: null };

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
  }

  function assetUrl(key) {
    return "/api/mfg/sizing/assets/" + encodeURIComponent(key) + "/content";
  }

  function authHeaders() {
    var h = {};
    if (window.HoodooApi && HoodooApi.getToken) {
      h.Authorization = "Bearer " + HoodooApi.getToken();
    }
    return h;
  }

  function get(path) {
    return fetch(path, { credentials: "same-origin", headers: authHeaders() }).then(function (r) {
      if (!r.ok) throw new Error(path + " " + r.status);
      return r.json();
    });
  }

  function garmentRows(chart, unit) {
    var letters = chart.garment_letters || {};
    var labels = chart.garment_labels || {};
    return Object.keys(chart.garment || {}).map(function (name) {
      var block = chart.garment[name];
      var vals = (block[unit] || []).map(function (v) { return typeof v === "number" ? v.toFixed(2) : v; });
      return {
        letter: letters[name] || "",
        label: labels[name] || name,
        values: vals
      };
    });
  }

  function tableHtml(title, rowLabel, rows, sizes) {
    var head = sizes.map(function (s) { return "<th>" + esc(s) + "</th>"; }).join("");
    var body = rows.map(function (row) {
      var cells = row.values.map(function (v) { return "<td>" + esc(v) + "</td>"; }).join("");
      return "<tr><th scope=\"row\">" + esc(row.letter ? row.letter + " · " : "") + esc(row.label) + "</th>" + cells + "</tr>";
    }).join("");
    return "<h2>" + esc(title) + "</h2><div class=\"hf-table-wrap\"><table><thead><tr><th>" + esc(rowLabel) + "</th>" + head + "</tr></thead><tbody>" + body + "</tbody></table></div>";
  }

  function bodyTable(chart, unit) {
    var key = unit === "in" ? "fits_chest_in" : "fits_chest_cm";
    var vals = (chart.body && chart.body[key]) || [];
    return tableHtml("Your body", "Fits chest (" + unit + ")", [{ letter: "", label: "Fits chest", values: vals }], chart.sizes || []);
  }

  function render() {
    var b = state.bundle;
    if (!b || !b.chart) return;
    var chart = b.chart;
    var unit = state.unit;
    var gRows = garmentRows(chart, unit);
    var sizes = chart.sizes || [];
    var sizeBtns = sizes.map(function (sz) {
      var on = sz === state.size ? " is-on" : "";
      return "<button type=\"button\" data-size=\"" + esc(sz) + "\"" + on + ">" + esc(sz) + "</button>";
    }).join("");
    var diag = chart.diagram_assets || {};
    var html = "<div class=\"hf-wrap\">" +
      "<motion-div class=\"hf-banner\"><strong>PREVIEW</strong> — Not indexed. Add-to-cart disabled. Not production approved.</motion-div>" +
      "<h1>" + esc(chart.product_name) + "</h1>" +
      "<p class=\"hf-meta\">" + esc(chart.classification && chart.classification.gender_age) + " · Fit " + esc(chart.fit && chart.fit.description) +
      " · Chart " + esc(chart.chart_revision) + "</p>" +
      "<p>" + esc(chart.fabric_line || "") + "</p>" +
      "<motion-div class=\"hf-toggle\"><button type=\"button\" data-unit=\"in\"" + (unit === "in" ? " class=\"is-on\"" : "") + ">Inches</button>" +
      "<button type=\"button\" data-unit=\"cm\"" + (unit === "cm" ? " class=\"is-on\"" : "") + ">Centimetres</button></motion-div>" +
      "<p>Size <span class=\"hf-badge\">preview only</span></p><div class=\"hf-sizes\">" + sizeBtns + "</div>" +
      "<motion-div class=\"hf-diagrams\">" +
      (diag.garment_png ? "<figure><figcaption>Garment A–D</figcaption><img alt=\"Garment diagram\" data-auth-src=\"" + esc(assetUrl(diag.garment_png)) + "\"></figure>" : "") +
      (diag.body_png ? "<figure><figcaption>Body chest</figcaption><img alt=\"Body diagram\" data-auth-src=\"" + esc(assetUrl(diag.body_png)) + "\"></figure>" : "") +
      "</motion-div>" +
      bodyTable(chart, unit) +
      tableHtml("The shirt (measured flat)", "Measurement (" + unit + ")", gRows, sizes) +
      "<h2>How to measure</h2><ul>" + (chart.how_to_measure || []).map(function (t) { return "<li>" + esc(t) + "</li>"; }).join("") + "</ul>" +
      "<p><strong>Between sizes:</strong> " + esc(chart.between_sizes || "") + "</p>";
    if (state.internal) {
      html += "<section class=\"hf-internal\"><h2>Manufacturing (staff)</h2><p class=\"hf-badge\">NOT CUT-READY: no seam allowance</p>" +
        "<p>Not production approved until owner sign-off and physical sample.</p><ul>";
      (state.internal.assets || []).slice(0, 12).forEach(function (a) {
        html += "<li><a href=\"" + esc(assetUrl(a.asset_key)) + "\">" + esc(a.asset_key) + "</a> · " + esc(a.verify_state) + "</li>";
      });
      html += "</ul></section>";
    }
    html += "</div>";
    app.innerHTML = html.replace(/<motion-div/g, "<div").replace(/<\/motion-div>/g, "</div>");
    app.querySelectorAll("img[data-auth-src]").forEach(function (img) {
      var url = img.getAttribute("data-auth-src");
      fetch(url, { credentials: "same-origin", headers: authHeaders() }).then(function (r) {
        if (!r.ok) throw new Error(String(r.status));
        return r.blob();
      }).then(function (blob) {
        img.src = URL.createObjectURL(blob);
      }).catch(function () {});
    });
    app.querySelectorAll("[data-unit]").forEach(function (btn) {
      btn.addEventListener("click", function () { state.unit = btn.getAttribute("data-unit"); render(); });
    });
    app.querySelectorAll("[data-size]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.size = btn.getAttribute("data-size");
        render();
        get("/api/mfg/sizing/internal/" + PID + "/size/" + encodeURIComponent(state.size)).catch(function () {});
      });
    });
  }

  Promise.all([
    get("/api/mfg/sizing/preview/" + PID),
    get("/api/mfg/sizing/internal/" + PID).catch(function () { return null; })
  ]).then(function (parts) {
    state.bundle = parts[0];
    state.internal = parts[1];
    render();
  }).catch(function (err) {
    app.innerHTML = "<div class=\"hf-wrap\"><p>Preview unavailable. Sign in as staff with manufacturing access.</p><pre>" + esc(err.message) + "</pre></div>";
  });
})();