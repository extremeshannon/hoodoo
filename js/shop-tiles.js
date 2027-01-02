/* shop.html: when the guided shop has something for this visitor, its first step replaces the product wall. */
(function () {
  const G = window.HAK_GUIDE; if (!G || !G.lines.length) return;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const box = document.querySelector(".tiles"), have = new Set(G.lines.map((n) => n.slug));
  // the guide takes over from these two; paw covers, custom jerseys and manufacturing keep their own pages
  box.querySelectorAll("[data-guide]").forEach((a) => { if (have.has(a.getAttribute("data-guide"))) a.remove(); });
  box.classList.add("g-home");
  box.insertAdjacentHTML("afterbegin", G.lines.map((n) => '<a class="tile" href="shop-guide.html?p=' + esc(n.path) + '"' + (n.img ? ' style="background-image:url(' + esc(n.img) + ')"' : "") + '>' + (n.sale || n.asks || !G.staff ? "" : '<span class="concept-tag">Staff only</span>') + "<span><b>" + esc(n.title) + ' <svg class="i"><use href="#chevr"/></svg></b><small>' + esc(n.blurb) + "</small></span></a>").join(""));
  document.getElementById("cats-h").textContent = "What are you shopping for?";
  document.querySelector(".hero-cta .btn-solid").href = "shop-guide.html";
  const wall = document.querySelector("[data-cards]"); if (wall) wall.closest("section").hidden = true;
})();
