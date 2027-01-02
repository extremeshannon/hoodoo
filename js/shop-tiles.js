/* shop.html: the guided shop's first step (Aircraft, Tactical, ...) replaces the category tiles and the product wall. */
(function () {
  const G = window.HAK_GUIDE; if (!G || !G.lines.length) return;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const box = document.querySelector(".tiles");
  box.classList.add("g-home");
  box.innerHTML = G.lines.map((n) => '<a class="tile" href="shop-guide.html?p=' + esc(n.path) + '"' + (n.img ? ' style="background-image:url(' + esc(n.img) + ')"' : "") + ">" + ((n.img || "").startsWith("img/store/") ? '<span class="concept-tag">Concept image</span>' : "") + "<span><b>" + esc(n.title) + ' <svg class="i"><use href="#chevr"/></svg></b><small>' + esc(n.blurb) + "</small></span></a>").join("");
  document.getElementById("cats-h").textContent = "What are you shopping for?";
  document.querySelector(".hero-cta .btn-solid").href = "shop-guide.html";
  const wall = document.querySelector("[data-cards]"); if (wall) wall.closest("section").hidden = true;
})();
