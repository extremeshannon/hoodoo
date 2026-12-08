/**
 * Customer configurator: published snapshots only (GET /api/store/configurator/*).
 */
import { modelPreview } from "/js/mfg-glb-preview.js";

function params() {
  return new URLSearchParams(location.search);
}

function productId() {
  const raw = params().get("product_id") || params().get("product");
  if (!raw) return null;
  return raw.trim();
}

function money(value, currency) {
  if (value == null || value === "") return "—";
  const n = Number(value);
  if (Number.isNaN(n)) return String(value);
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency: currency || "USD" }).format(n);
  } catch {
    return "$" + n.toFixed(2);
  }
}

export async function mountPublishedConfigurator(root) {
  const id = productId();
  const titleEl = root.querySelector("[data-store-config-title]");
  const noteEl = root.querySelector("[data-store-config-note]");
  const priceEl = root.querySelector("[data-store-config-price]");
  const panelEl = root.querySelector("[data-store-config-panel]");
  const viewportEl = root.querySelector("[data-store-config-viewport]");
  if (!id) {
    noteEl.textContent = "Missing product_id in the URL.";
    return;
  }
  noteEl.textContent = "Loading published configuration…";
  const meta = await fetch("/api/store/configurator/products/" + encodeURIComponent(id), { credentials: "same-origin" });
  if (meta.status === 404) {
    noteEl.textContent = "This product does not have a live 3D configurator yet. Try the legacy configurator or contact us for a quote.";
    return;
  }
  if (!meta.ok) {
    noteEl.textContent = "Could not load configurator (" + meta.status + ").";
    return;
  }
  const body = await meta.json();
  const snap = body.snapshot || {};
  const publicationId = body.publication_id;
  const contract = snap.model_contract || {};
  const zones = contract.zones || {};
  const zoneKeys = Object.keys(zones);
  const options = snap.options || [];
  const basePrice = snap.base_price;
  titleEl.textContent = "Configure product";
  noteEl.textContent = "Revision " + body.revision + " · published " + new Date(body.published_at).toLocaleString();
  const state = { optionIds: new Set(), colors: {} };
  for (const key of zoneKeys) {
    state.colors[key] = "#888888";
  }

  async function refreshPrice() {
    priceEl.textContent = "Calculating…";
    const res = await fetch("/api/store/configurator/publications/" + encodeURIComponent(publicationId) + "/price", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ option_ids: [...state.optionIds] }),
    });
    if (!res.ok) {
      priceEl.textContent = money(basePrice);
      return;
    }
    const priced = await res.json();
    priceEl.textContent = money(priced.total ?? priced.price_total ?? basePrice);
  }

  panelEl.replaceChildren();
  if (zoneKeys.length) {
    const colorsBlock = document.createElement("section");
    colorsBlock.className = "config-panel-block";
    colorsBlock.innerHTML = "<h2 class=\"config-panel-heading\">Colors</h2>";
    const list = document.createElement("ul");
    list.className = "config-color-list";
    zoneKeys.forEach(zone => {
      const li = document.createElement("li");
      const label = document.createElement("label");
      label.textContent = (contract.labels && contract.labels[zone]) || zone;
      const input = document.createElement("input");
      input.type = "color";
      input.value = state.colors[zone];
      input.addEventListener("input", () => {
        state.colors[zone] = input.value;
        preview?.color(zone, input.value);
      });
      label.appendChild(input);
      li.appendChild(label);
      list.appendChild(li);
    });
    colorsBlock.appendChild(list);
    panelEl.appendChild(colorsBlock);
  }
  if (options.length) {
    const optBlock = document.createElement("section");
    optBlock.className = "config-panel-block";
    optBlock.innerHTML = "<h2 class=\"config-panel-heading\">Options</h2>";
    const list = document.createElement("ul");
    list.className = "config-option-list";
    options.forEach(opt => {
      const li = document.createElement("li");
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = opt.id;
      if (opt.required) {
        input.checked = true;
        input.disabled = true;
        state.optionIds.add(opt.id);
      }
      input.addEventListener("change", () => {
        if (input.checked) state.optionIds.add(opt.id);
        else state.optionIds.delete(opt.id);
        refreshPrice();
      });
      label.append(input, document.createTextNode(" " + (opt.name || opt.code)));
      if (opt.price_delta && opt.price_delta !== "0") {
        label.append(document.createTextNode(" (+" + money(opt.price_delta) + ")"));
      }
      li.appendChild(label);
      list.appendChild(li);
    });
    optBlock.appendChild(list);
    panelEl.appendChild(optBlock);
  }
  const actions = document.createElement("div");
  actions.className = "config-actions";
  const cartBtn = document.createElement("button");
  cartBtn.type = "button";
  cartBtn.className = "btn btn-primary";
  cartBtn.textContent = "Add to cart";
  const retailSlug = body.retail_product_slug;
  if (!retailSlug) {
    cartBtn.disabled = true;
    cartBtn.title = "This manufactured product is not linked to a shop catalog entry.";
  }
  actions.appendChild(cartBtn);
  panelEl.appendChild(actions);

  let preview = null;
  const controller = new AbortController();
  if (contract.zones && publicationId && viewportEl) {
    try {
      preview = await modelPreview(
        viewportEl,
        "/api/store/configurator/publications/" + encodeURIComponent(publicationId) + "/model",
        contract,
        {},
        controller.signal,
      );
      if (preview) {
        zoneKeys.forEach(zone => {
          try {
            state.colors[zone] = preview.initialColor(zone);
          } catch {
            /* zone may be absent in mesh map */
          }
        });
        panelEl.querySelectorAll("input[type=color]").forEach((input, index) => {
          const zone = zoneKeys[index];
          if (zone && state.colors[zone]) input.value = state.colors[zone];
        });
      }
    } catch (err) {
      viewportEl.innerHTML = "<p class=\"config-fallback\">" + (err.message || "3D preview unavailable.") + "</p>";
    }
  }
  await refreshPrice();

  if (retailSlug) {
    cartBtn.addEventListener("click", async () => {
      cartBtn.disabled = true;
      try {
        const cfgRes = await fetch(
          "/api/store/configurator/publications/" + encodeURIComponent(publicationId) + "/cart-configuration",
          {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ option_ids: [...state.optionIds], colors: state.colors }),
          },
        );
        if (!cfgRes.ok) throw new Error("Could not build cart configuration.");
        const configuration = await cfgRes.json();
        const cartRes = await fetch("/api/cart/items", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ product_slug: retailSlug, quantity: 1, configuration }),
        });
        if (cartRes.status === 401) {
          noteEl.textContent = "Sign in as staff to use the cart, then try again.";
          return;
        }
        if (!cartRes.ok) throw new Error("Cart rejected this configuration.");
        window.location.href = "/cart.html";
      } catch (err) {
        noteEl.textContent = err.message || "Add to cart failed.";
      } finally {
        cartBtn.disabled = false;
      }
    });
  }
}