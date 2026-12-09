/* Hoodoo Forge — shared UI behaviour (no framework, no build step).
   Every behaviour is wired with data-* attributes so templates stay declarative. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  // ---------- toast
  const toastEl = $("#toast");
  let toastT;
  window.hfToast = (msg) => {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastT);
    toastT = setTimeout(() => toastEl.classList.remove("show"), 2200);
  };
  // Demo toasts are disabled — only elements with data-toast-live show feedback.
  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-toast-live]");
    if (t?.dataset.toastLive) hfToast(t.dataset.toastLive);
  });

  // ---------- sidebar + dropdowns
  document.addEventListener("click", (e) => {
    const a = e.target.closest("[data-action]");
    if (a?.dataset.action === "toggle-sidebar") {
      document.body.classList.toggle(innerWidth < 900 ? "sidebar-open" : "sidebar-collapsed");
    }
    if (a?.dataset.action === "toggle-dropdown") {
      const d = a.closest(".dropdown");
      const was = d.classList.contains("open");
      $$(".dropdown.open").forEach((x) => x.classList.remove("open"));
      if (!was) d.classList.add("open");
      e.stopPropagation();
      return;
    }
    if (a?.dataset.action === "refresh") tickClock();
    if (!e.target.closest(".dropdown-menu")) $$(".dropdown.open").forEach((x) => x.classList.remove("open"));
  });

  // ---------- Ctrl+K focuses global search
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); $("#global-search")?.focus(); }
    if (e.key === "Escape") $$(".dropdown.open").forEach((x) => x.classList.remove("open"));
  });

  // ---------- segmented filter: <div class="seg" data-filter-target="#tbody"> <button data-filter="Cutting">
  $$(".seg[data-filter-target]").forEach((seg) => {
    const body = $(seg.dataset.filterTarget);
    seg.addEventListener("click", (e) => {
      const b = e.target.closest(".seg-b"); if (!b) return;
      $$(".seg-b", seg).forEach((x) => x.classList.toggle("on", x === b));
      const f = b.dataset.filter;
      $$("tr", body).forEach((tr) => (tr.hidden = f !== "all" && tr.dataset.stage !== f));
    });
  });

  // ---------- generic "pick one" groups: <div data-pick> children with [data-pick-item]
  $$("[data-pick]").forEach((g) => {
    g.addEventListener("click", (e) => {
      const it = e.target.closest("[data-pick-item]"); if (!it || it.closest("[data-pick]") !== g) return;
      $$("[data-pick-item]", g).forEach((x) => x.classList.toggle(g.dataset.pick || "on", x === it));
      // optional: swap an image  data-swap-target="#hero" + data-src on item
      if (g.dataset.swapTarget && it.dataset.src) $(g.dataset.swapTarget).src = it.dataset.src;
      g.dispatchEvent(new CustomEvent("pick", { detail: it }));
    });
  });

  // ---------- checkbox select-all + row highlight
  $$("[data-select-all]").forEach((cb) => {
    const body = $(cb.dataset.selectAll);
    cb.addEventListener("change", () => $$("input[type=checkbox]", body).forEach((x) => { x.checked = cb.checked; x.closest("tr").classList.toggle("sel", cb.checked); }));
  });
  document.addEventListener("change", (e) => {
    if (e.target.matches("tbody input[type=checkbox]")) e.target.closest("tr").classList.toggle("sel", e.target.checked);
  });

  // ---------- live clock (AKST) + monitor polling (dashboard only)
  function tickClock() {
    const d = new Date();
    const opt = { timeZone: "America/Anchorage" };
    const date = d.toLocaleDateString("en-US", { ...opt, weekday: "short", month: "short", day: "numeric", year: "numeric" });
    const time = d.toLocaleTimeString("en-US", { ...opt, hour: "numeric", minute: "2-digit" });
    if ($("#clock-date")) { $("#clock-date").textContent = date; $("#clock-time").textContent = time + " AKST"; $("#last-upd").textContent = time; }
  }
  if ($("#clock-date")) { tickClock(); setInterval(tickClock, 30000); }
  const liveClock = () => {
    const d = new Date(), o = { timeZone: "America/Anchorage" };
    $$("[data-clock-date]").forEach((e) => (e.textContent = d.toLocaleDateString("en-US", { ...o, weekday: "short", month: "short", day: "numeric", year: "numeric" })));
    $$("[data-clock-time]").forEach((e) => (e.innerHTML = d.toLocaleTimeString("en-US", { ...o, hour: "numeric", minute: "2-digit" }) + " &nbsp;AKST"));
  };
  if ($("[data-clock-time]")) { liveClock(); setInterval(liveClock, 30000); }

  // A stored image that can't be fetched right now (e.g. Dropbox offline) shows the neutral placeholder.
  document.addEventListener("error", (e) => {
    const img = e.target;
    if (img instanceof HTMLImageElement && !img.src.endsWith("/placeholder.svg")) img.src = "/forge/north/static/img/placeholder.svg";
  }, true);
  // #new-work-order etc. opens that page's form.
  const openDrawer = () => {
    const d = location.hash && document.getElementById(location.hash.slice(1));
    if (d && d.matches("details.ndrawer")) { d.open = true; d.scrollIntoView({ block: "start" }); }
  };
  openDrawer(); window.addEventListener("hashchange", openDrawer);
  // Clickable rows: <tr data-href="..."> (ignores clicks on checkboxes, links, buttons)
  $$("tr[data-href]").forEach((tr) => tr.addEventListener("click", (e) => {
    if (e.target.closest("input,a,button,select,form")) return;
    location.href = tr.dataset.href;
  }));
  // Live text search: <input data-row-search="#tbody">
  $$("[data-row-search]").forEach((inp) => inp.addEventListener("input", () => {
    const q = inp.value.trim().toLowerCase();
    $$("tr", $(inp.dataset.rowSearch)).forEach((tr) => (tr.style.display = !q || tr.textContent.toLowerCase().includes(q) ? "" : "none"));
  }));
  // Sortable columns: any header showing the up/down arrow sorts its table by that column.
  $$("th").forEach((th) => {
    if (!th.querySelector('use[href$="#arrow-up-down"]')) return;
    th.style.cursor = "pointer";
    th.addEventListener("click", (e) => {
      if (e.target.closest("input")) return;
      const table = th.closest("table"), body = table.tBodies[0];
      if (!body) return;
      const idx = [...th.parentElement.children].indexOf(th);
      const dir = th.dataset.sort === "asc" ? "desc" : "asc";
      $$("th", table).forEach((h) => delete h.dataset.sort);
      th.dataset.sort = dir;
      const key = (tr) => {
        const t = (tr.children[idx]?.innerText || "").trim();
        const n = parseFloat(t.replace(/[$,%\s]/g, ""));
        return t !== "" && t !== "—" && !isNaN(n) && /^[-$\d.,%\s]+$/.test(t) ? n : t.toLowerCase();
      };
      const rows = [...body.rows].filter((r) => r.children.length > idx);
      rows.sort((a, b) => {
        const x = key(a), y = key(b);
        const c = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true });
        return dir === "asc" ? c : -c;
      });
      rows.forEach((r) => body.appendChild(r));
    });
  });
})();
