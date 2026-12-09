/* Live site: open the jersey studio only when Forge has a product on the studio page slot. */
const P = ((window.HAK || {}).products || []).find((p) => p.slot === "studio-jersey");
const ok = P && P.groups.some((g) => g.id === "size") && P.groups.some((g) => g.id === "fit");
if (ok) {
  window.HAK_STUDIO_PRODUCT = P.id;
  import("./studio-app.js");
} else {
  const m = document.getElementById("main");
  if (m) m.innerHTML = '<section class="block"><div class="wrap"><div class="state"><svg class="i"><use href="#design"/></svg><h3>The jersey designer isn’t open yet</h3><p>We’re setting up the jersey for online ordering. Send us your idea and we’ll design it with you.</p><div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center"><a class="btn btn-solid btn-sm" href="request-quote.html">Request a quote</a><a class="btn btn-ghost btn-sm" href="shop.html">Shop products</a></div></div></div></section>';
}
