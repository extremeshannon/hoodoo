// Maintenance Development Center: review dialog, expand/collapse, item filter, table filters, photo preview (local only).
(function () {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const dlg = $("#mdc-dlg");
  $$("[data-review]").forEach((b) => b.addEventListener("click", () => {
    if (!dlg) return;
    const t = b.dataset.review, f = dlg.querySelector("form");
    f.reset(); f.elements["target"].value = t;
    dlg.querySelector("[data-target-label]").textContent = t;
    const li = document.getElementById(t);
    const txt = li && li.querySelector(".txt") ? li.querySelector(".txt").firstChild.textContent.trim() : "";
    dlg.querySelector("[data-target-text]").textContent = txt;
    dlg.showModal ? dlg.showModal() : dlg.setAttribute("open", "");
  }));
  if (dlg) dlg.querySelector("[data-close]").addEventListener("click", () => dlg.close ? dlg.close() : dlg.removeAttribute("open"));
  const secs = () => $$("details.mdc-sec");
  $$("[data-expand]").forEach((b) => b.addEventListener("click", () => secs().forEach((d) => (d.open = true))));
  $$("[data-collapse]").forEach((b) => b.addEventListener("click", () => secs().forEach((d) => (d.open = false))));
  window.addEventListener("beforeprint", () => secs().forEach((d) => (d.open = true)));
  if (location.hash) { const el = document.getElementById(location.hash.slice(1)); if (el) { const d = el.closest("details"); if (d) d.open = true; } }
  const flt = $("[data-filter]"), cnt = $("[data-count]");
  function applyFilter() {
    if (!flt) return;
    const v = flt.value; let n = 0;
    $$(".mdc-items>li").forEach((li) => {
      const ok = !v || (v === "__flag" ? li.dataset.flag === "1" : li.dataset.status === v);
      li.hidden = !ok; if (ok) n++;
    });
    secs().forEach((d) => { d.hidden = v && !d.querySelector(".mdc-items>li:not([hidden])"); });
    if (cnt) cnt.textContent = n + " item" + (n === 1 ? "" : "s") + " shown";
  }
  if (flt) { flt.addEventListener("change", applyFilter); applyFilter(); }
  $$("[data-tablefilter]").forEach((inp) => {
    const tb = $(inp.dataset.tablefilter);
    const sel = $('[data-colfilter="' + inp.dataset.tablefilter + '"]');
    const run = () => {
      const q = inp.value.toLowerCase(), c = sel ? sel.value : "";
      $$("tbody>tr", tb).forEach((tr) => {
        const okQ = !q || tr.textContent.toLowerCase().includes(q);
        const okC = !c || (tr.children[+sel.dataset.col] && tr.children[+sel.dataset.col].textContent.trim() === c);
        tr.hidden = !(okQ && okC);
      });
    };
    inp.addEventListener("input", run); if (sel) sel.addEventListener("change", run);
  });
  const thumbs = $("#mdc-thumbs");
  $$("[data-mdc-preview]").forEach((inp) => inp.addEventListener("change", () => {
    if (!thumbs) return;
    if (thumbs.querySelector(".empty")) thumbs.innerHTML = "";
    Array.from(inp.files || []).forEach((f) => {
      const fig = document.createElement("figure"), img = document.createElement("img"), cap = document.createElement("figcaption");
      img.src = URL.createObjectURL(f); img.alt = "Preview"; cap.textContent = f.name + " · preview only, not uploaded";
      fig.append(img, cap); thumbs.append(fig);
    });
    inp.value = "";
  }));
  // owner additions: add item / add section dialogs
  const openD = (d) => (d.showModal ? d.showModal() : d.setAttribute("open", ""));
  const closeD = (d) => (d.close ? d.close() : d.removeAttribute("open"));
  const ai = $("#mdc-add-item"), as = $("#mdc-add-sec");
  [ai, as].forEach((d) => { if (d) d.querySelector("[data-close]").addEventListener("click", () => closeD(d)); });
  $$("[data-add-item]").forEach((b) => b.addEventListener("click", () => {
    if (!ai) return;
    const f = ai.querySelector("form"), key = b.dataset.addItem;
    f.reset(); f.elements["section_key"].value = key;
    ai.querySelector("[data-sec-label]").textContent = b.dataset.secTitle || key;
    const sel = f.elements["after_ref"];
    sel.length = 1;
    const sec = b.closest("details");
    $$(".mdc-items>li", sec).forEach((li) => {
      const t = li.querySelector(".txt") ? li.querySelector(".txt").firstChild.textContent.trim() : "";
      const o = document.createElement("option");
      o.value = li.id; o.textContent = "After " + li.id.split("-").slice(-2).join("-") + " · " + t.slice(0, 60);
      sel.append(o);
    });
    openD(ai);
  }));
  $$("[data-add-section]").forEach((b) => b.addEventListener("click", () => { if (as) { as.querySelector("form").reset(); openD(as); } }));
})();
