// Package 010 — Financials page behaviours (row links, live search)
(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  // Clickable rows: <tr data-href="..."> (ignores clicks on checkboxes, links, buttons)
  $$("tr[data-href]").forEach((tr) => tr.addEventListener("click", (e) => {
    if (e.target.closest("input,a,button")) return;
    location.href = tr.dataset.href;
  }));
  // Live text search: <input data-row-search="#tbody">
  $$("[data-row-search]").forEach((inp) => inp.addEventListener("input", () => {
    const q = inp.value.trim().toLowerCase();
    $$("tr", $(inp.dataset.rowSearch)).forEach((tr) => (tr.style.display = !q || tr.textContent.toLowerCase().includes(q) ? "" : "none"));
  }));
})();
