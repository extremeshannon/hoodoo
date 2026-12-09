// Package 011 — Reports behaviours: library filtering, builder chart switching / run / save, toggles
(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const toast = (m) => window.hfToast && hfToast(m);
  // Toggle switches <button class="sw" data-sw>
  $$("[data-sw]").forEach((b) => b.addEventListener("click", () => { b.classList.toggle("on"); b.setAttribute("aria-pressed", b.classList.contains("on")); }));
  // Scheduled report Active/Paused toggles
  $$(".rtog").forEach((b) => b.addEventListener("click", () => { const on = b.classList.toggle("on"); b.textContent = on ? "Active" : "Paused"; b.setAttribute("aria-pressed", on); }));

  // ---- Report Library: category + text filter over favorites and recent lists
  const cats = $("#rl-cats");
  if (cats) {
    let cat = "all";
    const apply = () => {
      const q = ($("#rl-q").value || "").toLowerCase();
      $$(".rfav a, .rrec li").forEach((el) => {
        const okCat = cat === "all" || el.dataset.k === cat, okQ = !q || el.textContent.toLowerCase().includes(q);
        el.hidden = !(okCat && okQ);
      });
    };
    cats.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-cat]"); if (!b) return;
      $$("button", cats).forEach((x) => x.classList.toggle("on", x === b));
      cat = b.dataset.cat; $("#rl-cat-l").textContent = cat === "all" ? "All Categories" : $("span", b).textContent; apply();
    });
    $("#rl-q").addEventListener("input", apply);
  }

  // ---- Report Builder
  const viz = $("#rb-viz");
  if (viz) {
    $("#rb-chart").addEventListener("pick", (e) => { viz.dataset.mode = e.detail?.item?.dataset.v || viz.dataset.mode; });
    $("#rb-chart").addEventListener("click", (e) => { const b = e.target.closest("[data-v]"); if (b) viz.dataset.mode = b.dataset.v; });
    $("#rb-type").addEventListener("click", (e) => {
      const b = e.target.closest("[data-v]"); if (!b) return;
      $("#rb-title").textContent = b.dataset.v; $("#rb-name").value = b.dataset.v + " – Last 30 Days";
    });
    $("#rb-run").addEventListener("click", async () => {
      const r = await fetch("/api/reports/run", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ type: $("#rb-title").textContent, chart: viz.dataset.mode }) });
      const d = await r.json(); toast(`${d.type}: ${d.rows} rows generated`);
    });
    $("#rb-save").addEventListener("click", () => toast(`Saved “${$("#rb-name").value}”`));
  }
})();
