// Package 010 — Financials page behaviours (row links, live search, record payment demo)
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
  // Invoice detail: Record Payment marks the invoice paid (mock — POST /api/invoices/{id}/payments)
  const rp = $("#rec-pay");
  if (rp) rp.addEventListener("click", async () => {
    const r = await fetch("/api/invoices/INV-001876/payments", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ amount: 2846.5, method: "Visa" }) });
    const d = await r.json();
    $("#ph-body").innerHTML = `<tr><td>${d.date}</td><td>${d.method}</td><td>$2,846.50</td><td><span class="ffqs fqs-g">Cleared</span></td></tr>`;
    $("#iv-paid").textContent = "$2,846.50"; $("#iv-bal").textContent = "$0.00"; $("#iv-bal2").textContent = "$0.00";
    const st = $("#iv-st"); st.textContent = "Paid"; st.className = "fqs fqs-g";
    rp.disabled = true; window.hfToast && hfToast("Payment of $2,846.50 recorded");
  });
})();
