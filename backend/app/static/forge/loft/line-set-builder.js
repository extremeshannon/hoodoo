(function () {
  const mfr = document.getElementById("manufacturer_id");
  const model = document.getElementById("model_id");
  const lineType = document.getElementById("line_type_id");
  const size = document.getElementById("size_sqft");
  const btn = document.getElementById("generate-btn");

  if (!mfr || !model) return;

  function resetSelect(el, placeholder, disabled) {
    el.innerHTML = "";
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = placeholder;
    el.appendChild(opt);
    el.disabled = disabled;
  }

  function setOptions(el, items, valueKey, labelKey) {
    resetSelect(el, "— Select —", false);
    items.forEach(function (item) {
      const opt = document.createElement("option");
      opt.value = item[valueKey];
      opt.textContent = item[labelKey];
      el.appendChild(opt);
    });
  }

  function updateBtn() {
    const ok = mfr.value && model.value && lineType.value && size.value;
    btn.disabled = !ok;
  }

  function loadSizes() {
    resetSelect(size, "Loading…", true);
    updateBtn();
    if (!model.value) {
      resetSelect(size, "— Select model first —", true);
      return;
    }
    let url = "/forge/loft/line-sets/api/sizes?model_id=" + encodeURIComponent(model.value);
    if (lineType.value) {
      url += "&line_type_id=" + encodeURIComponent(lineType.value);
    }
    fetch(url)
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!data.ok) return;
        if (data.sizes.length === 0) {
          resetSelect(size, "No sizes in catalog", true);
        } else {
          resetSelect(size, "— Select —", false);
          data.sizes.forEach(function (item) {
            const opt = document.createElement("option");
            opt.value = item.value;
            opt.textContent = item.label;
            size.appendChild(opt);
          });
        }
        updateBtn();
      });
  }

  mfr.addEventListener("change", function () {
    resetSelect(model, "Loading…", true);
    resetSelect(lineType, "— Select model first —", true);
    resetSelect(size, "— Select model first —", true);
    updateBtn();
    if (!mfr.value) {
      resetSelect(model, "— Select manufacturer first —", true);
      return;
    }
    fetch("/forge/loft/line-sets/api/models?manufacturer_id=" + encodeURIComponent(mfr.value))
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!data.ok) return;
        setOptions(model, data.models, "id", "family_name");
      });
  });

  model.addEventListener("change", function () {
    resetSelect(lineType, "Loading…", true);
    resetSelect(size, "— Select line type first —", true);
    updateBtn();
    if (!model.value) {
      resetSelect(lineType, "— Select model first —", true);
      resetSelect(size, "— Select model first —", true);
      return;
    }
    fetch("/forge/loft/line-sets/api/line-types?model_id=" + encodeURIComponent(model.value))
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!data.ok) return;
        if (data.line_types.length === 0) {
          resetSelect(lineType, "No line types configured — ask loft admin", true);
        } else {
          setOptions(lineType, data.line_types, "id", "code");
          data.line_types.forEach(function (lt) {
            if (lt.is_default) lineType.value = String(lt.id);
          });
          loadSizes();
        }
        updateBtn();
      });
  });

  lineType.addEventListener("change", function () {
    loadSizes();
    updateBtn();
  });

  size.addEventListener("change", updateBtn);
})();
