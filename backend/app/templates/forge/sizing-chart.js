/* Shared Section 14 customer sizing chart (staff session). */
window.HoodooSizingChart = (function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
  }

  function assetUrl(key) {
    return "/api/mfg/sizing/assets/" + encodeURIComponent(key) + "/content";
  }

  function authHeaders() {
    var h = {};
    if (window.HoodooApi && HoodooApi.getToken) h.Authorization = "Bearer " + HoodooApi.getToken();
    return h;
  }

  function paintAuthImages(root) {
    (root || document).querySelectorAll("img[data-auth-src]").forEach(function (img) {
      var url = img.getAttribute("data-auth-src");
      fetch(url, { credentials: "same-origin", headers: authHeaders() }).then(function (r) {
        if (!r.ok) throw new Error(String(r.status));
        return r.blob();
      }).then(function (blob) {
        img.src = URL.createObjectURL(blob);
      }).catch(function () {});
    });
  }

  function garmentRows(chart, unit) {
    var letters = chart.garment_letters || {};
    var labels = chart.garment_labels || {};
    return Object.keys(chart.garment || {}).map(function (name) {
      var block = chart.garment[name];
      var vals = (block[unit] || []).map(function (v) { return typeof v === "number" ? v.toFixed(2) : v; });
      return { letter: letters[name] || "", label: labels[name] || name, values: vals };
    });
  }

  function tableHtml(title, rowLabel, rows, sizes) {
    var head = sizes.map(function (s) { return "<th>" + esc(s) + "</th>"; }).join("");
    var body = rows.map(function (row) {
      var cells = row.values.map(function (v) { return "<td>" + esc(v) + "</td>"; }).join("");
      return "<tr><th scope=\"row\">" + esc(row.letter ? row.letter + " · " : "") + esc(row.label) + "</th>" + cells + "</tr>";
    }).join("");
    return "<h2>" + esc(title) + "</h2><div class=\"hf-sizing-table-wrap\"><table><thead><tr><th>" + esc(rowLabel) +
      "</th>" + head + "</tr></thead><tbody>" + body + "</tbody></table></div>";
  }

  function bodyTable(chart, unit) {
    var key = unit === "in" ? "fits_chest_in" : "fits_chest_cm";
    var vals = (chart.body && chart.body[key]) || [];
    return tableHtml("Your body", "Fits chest (" + unit + ")", [{ letter: "", label: "Fits chest", values: vals }], chart.sizes || []);
  }

  function galleryHtml(images) {
    if (!images || !images.length) return "";
    return "<div class=\"hf-sizing-gallery\">" + images.map(function (img, i) {
      return "<img" + (i === 0 ? " class=\"is-main\"" : "") + " alt=\"" + esc(img.alt) + "\" data-auth-src=\"" +
        esc(assetUrl(img.asset_key)) + "\">";
    }).join("") + "</div>";
  }

  function internalHtml(internal, permanentId) {
    if (!internal) return "";
    var reg = internal.validation_summary || {};
    var counts = reg.counts ? ("PASS " + reg.counts.pass + " · BLOCKED " + reg.counts.blocked + " · NOT TESTED " + reg.counts.not_tested) : "";
    var html = "<section class=\"hf-sizing-internal\"><h2>Manufacturing (staff)</h2>" +
      "<p><span class=\"hf-sizing-badge\">" + esc(internal.pattern_badge || "NOT CUT-READY") + "</span> " +
      "<span class=\"hf-sizing-badge\">FIRST SAMPLE ONLY</span> · Dev build D006</p>" +
      "<p>Not production approved until owner sign-off and physical sample.</p>";
    if (counts) html += "<p class=\"hf-sizing-meta\">Acceptance tests: " + esc(counts) + "</p>";
    html += "<h3>Pattern net (no seam allowance)</h3><ul>";
    var sizes = internal.size_manufacturing_assets ? Object.keys(internal.size_manufacturing_assets).sort() : [];
    sizes.forEach(function (sz) {
      var ref = internal.size_manufacturing_assets[sz];
      if (ref && ref.asset_key) {
        html += "<li>" + esc(sz) + ": <a href=\"" + esc(assetUrl(ref.asset_key)) + "\">" + esc(ref.asset_key) + "</a></li>";
      }
    });
    html += "</ul><h3>Other internal files</h3><ul>";
    (internal.assets || []).slice(0, 40).forEach(function (a) {
      if (!/PATTERN-NET/.test(a.asset_key)) {
        html += "<li><a href=\"" + esc(assetUrl(a.asset_key)) + "\">" + esc(a.asset_key) + "</a> · " + esc(a.verify_state || "") + "</li>";
      }
    });
    html += "</ul></section>";
    return html;
  }

  function mount(container, previewBundle, options) {
    options = options || {};
    var state = { unit: options.unit || "in", size: options.size || "M" };
    var permanentId = previewBundle.permanent_id || options.permanentId;
    var internal = options.internal || null;
    var showGallery = options.gallery !== false;
    var compact = !!options.compact;

    function onSizeSelect(size) {
      if (!permanentId || options.traceSize === false) return;
      fetch("/api/mfg/sizing/internal/" + encodeURIComponent(permanentId) + "/size/" + encodeURIComponent(size), {
        credentials: "same-origin", headers: authHeaders()
      }).catch(function () {});
    }

    function render() {
      var chart = previewBundle.chart;
      if (!chart) return;
      if (chart.size_chart_hold) {
        var holdHtml = "";
        if (!compact) {
          holdHtml += "<div class=\"hf-sizing-banner\"><strong>PREVIEW</strong> — Not indexed. Add-to-cart disabled. Not production approved.</div>";
        }
        if (!compact) holdHtml += "<h1>" + esc(chart.product_name) + "</h1>";
        if (chart.design_theme) {
          holdHtml += "<p class=\"hf-sizing-meta\"><strong>Concept:</strong> " + esc(chart.design_theme);
          if (chart.design_story) holdHtml += " — " + esc(chart.design_story);
          holdHtml += "</p>";
        }
        if (chart.trademark_note) holdHtml += "<p class=\"hf-note\">" + esc(chart.trademark_note) + "</p>";
        holdHtml += "<p class=\"hf-sizing-meta\">" + esc(chart.gender_label_display) + " · Chart on hold</p>";
        holdHtml += "<p>" + esc(chart.fabric_line || previewBundle.fabric_line || "") + "</p>";
        if (showGallery && previewBundle.product_images && previewBundle.product_images.length) {
          holdHtml += "<h2>Product images (preview)</h2>" + galleryHtml(previewBundle.product_images);
        }
        holdHtml += "<p class=\"hf-sizing-banner\"><strong>" + esc(chart.size_chart_hold_message || "Size chart coming soon") + "</strong></p>";
        if (internal && !compact) holdHtml += internalHtml(internal, permanentId);
        container.innerHTML = holdHtml;
        paintAuthImages(container);
        return;
      }
      var unit = state.unit;
      var gRows = garmentRows(chart, unit);
      var sizes = chart.sizes || [];
      var sizeBtns = sizes.map(function (sz) {
        return "<button type=\"button\" data-size=\"" + esc(sz) + "\"" + (sz === state.size ? " class=\"is-on\"" : "") + ">" + esc(sz) + "</button>";
      }).join("");
      var diag = chart.diagram_assets || {};

      function diagramBlock(d) {
        if (d.guide_image) {
          return "<figure class=\"hf-sizing-guide\"><figcaption>Measurement guide</figcaption><img alt=\"Apparel measurement guide — garment and body\" data-auth-src=\"" +
            esc(assetUrl(d.guide_image)) + "\"></figure>";
        }
        return "<div class=\"hf-sizing-diagrams\">" +
          (d.garment_png ? "<figure><figcaption>Garment A–D</figcaption><img alt=\"Garment diagram\" data-auth-src=\"" + esc(assetUrl(d.garment_png)) + "\"></figure>" : "") +
          (d.body_png ? "<figure><figcaption>Body chest</figcaption><img alt=\"Body diagram\" data-auth-src=\"" + esc(assetUrl(d.body_png)) + "\"></figure>" : "") +
          "</div>";
      }
      var gender = chart.classification && chart.classification.gender_age;
      if (chart.gender_label_display) gender = chart.gender_label_display;
      var html = "";
      if (!compact) {
        html += "<div class=\"hf-sizing-banner\"><strong>PREVIEW</strong> — Not indexed. Add-to-cart disabled. Not production approved.</div>";
      }
      if (!compact) html += "<h1>" + esc(chart.product_name) + "</h1>";
      if (chart.design_theme) {
        html += "<p class=\"hf-sizing-meta\"><strong>Concept:</strong> " + esc(chart.design_theme);
        if (chart.design_story) html += " — " + esc(chart.design_story);
        html += "</p>";
      }
      if (chart.trademark_note) html += "<p class=\"hf-note\">" + esc(chart.trademark_note) + "</p>";
      html += "<p class=\"hf-sizing-meta\">" + esc(gender) + " · Fit " + esc(chart.fit && chart.fit.description) +
        " · Chart " + esc(chart.chart_revision) + "</p>";
      html += "<p>" + esc(chart.fabric_line || previewBundle.fabric_line || "") + "</p>";
      if (showGallery && previewBundle.product_images && previewBundle.product_images.length) {
        html += "<h2>Product images (preview)</h2>" + galleryHtml(previewBundle.product_images);
      }
      html += "<div class=\"hf-sizing-toggle\"><button type=\"button\" data-unit=\"in\"" + (unit === "in" ? " class=\"is-on\"" : "") +
        ">Inches</button><button type=\"button\" data-unit=\"cm\"" + (unit === "cm" ? " class=\"is-on\"" : "") + ">Centimetres</button></div>" +
        "<p>Size <span class=\"hf-sizing-badge\">preview only</span></p><div class=\"hf-sizing-sizes\">" + sizeBtns + "</div>" +
        diagramBlock(diag) + bodyTable(chart, unit) +
        tableHtml("The shirt (measured flat)", "Measurement (" + unit + ")", gRows, sizes) +
        "<h2>How to measure</h2><ul>" + (chart.how_to_measure || []).map(function (t) { return "<li>" + esc(t) + "</li>"; }).join("") + "</ul>" +
        "<p><strong>Between sizes:</strong> " + esc(chart.between_sizes || "") + "</p>";
      if (internal && !compact) html += internalHtml(internal, permanentId);
      container.innerHTML = html;
      paintAuthImages(container);
      container.querySelectorAll("[data-unit]").forEach(function (btn) {
        btn.addEventListener("click", function () { state.unit = btn.getAttribute("data-unit"); render(); });
      });
      container.querySelectorAll("[data-size]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          state.size = btn.getAttribute("data-size");
          render();
          onSizeSelect(state.size);
        });
      });
    }
    render();
    return { rerender: render };
  }

  return { mount: mount, paintAuthImages: paintAuthImages, assetUrl: assetUrl };
})();