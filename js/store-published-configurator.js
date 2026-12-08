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

function staffHeaders() {
  const token = globalThis.HoodooApi?.getToken?.();
  return token ? { Authorization: "Bearer " + token } : {};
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

async function loadConfiguratorBody(noteEl) {
  const share = params().get("share");
  if (share) {
    const res = await fetch("/api/store/configurator/shared/" + encodeURIComponent(share) + "/configurator", {
      credentials: "same-origin",
    });
    if (!res.ok) {
      noteEl.textContent = "This shared design link is invalid or has expired.";
      return null;
    }
    return res.json();
  }
  const id = productId();
  if (!id) {
    noteEl.textContent = "Missing product_id or share token in the URL.";
    return null;
  }
  let res = await fetch("/api/store/configurator/products/" + encodeURIComponent(id), { credentials: "same-origin" });
  if (res.status === 404 && globalThis.HoodooApi?.getToken?.()) {
    res = await fetch("/api/store/configurator/products/" + encodeURIComponent(id) + "/staff-snapshot", {
      credentials: "same-origin",
      headers: staffHeaders(),
    });
  }
  if (res.status === 404) {
    noteEl.textContent = "This product does not have a live 3D configurator yet. Try the legacy configurator or contact us for a quote.";
    return null;
  }
  if (!res.ok) {
    noteEl.textContent = "Could not load configurator (" + res.status + ").";
    return null;
  }
  return res.json();
}

function panelMaterialsByZone(panels) {
  const map = {};
  (panels || []).forEach(panel => {
    if (panel.zone_code) map[panel.zone_code] = panel;
  });
  return map;
}

export async function mountPublishedConfigurator(root) {
  const titleEl = root.querySelector("[data-store-config-title]");
  const noteEl = root.querySelector("[data-store-config-note]");
  const priceEl = root.querySelector("[data-store-config-price]");
  const panelEl = root.querySelector("[data-store-config-panel]");
  const viewportEl = root.querySelector("[data-store-config-viewport]");

  noteEl.textContent = "Loading published configuration…";
  const body = await loadConfiguratorBody(noteEl);
  if (!body) return;

  const snap = body.snapshot || {};
  const publicationId = body.publication_id;
  const contract = snap.model_contract || {};
  const zones = contract.zones || {};
  const zoneKeys = Object.keys(zones);
  const options = snap.options || [];
  const basePrice = snap.base_price;
  const materialsByZone = panelMaterialsByZone(snap.panels);
  const shareToken = params().get("share") || "";

  titleEl.textContent = body.shared_design?.name || "Configure product";
  let statusNote = "Revision " + body.revision + " · published " + new Date(body.published_at).toLocaleString();
  if (body.staff_preview) statusNote += " · staff preview (not public)";
  if (body.shared_design) statusNote += " · shared design";
  noteEl.textContent = statusNote;

  const state = { optionIds: new Set(), colors: {} };
  for (const key of zoneKeys) {
    state.colors[key] = "#888888";
  }

  async function applyExternalSelection(selection) {
    if (!selection) return;
    (selection.option_ids || []).forEach(id => state.optionIds.add(String(id)));
    const colors = selection.colors || {};
    Object.keys(colors).forEach(zone => {
      if (zoneKeys.includes(zone)) state.colors[zone] = colors[zone];
    });
  }

  if (body.shared_design) {
    await applyExternalSelection(body.shared_design);
  } else {
    const designId = params().get("design_id");
    const customerId = params().get("customer_id");
    if (designId && customerId && globalThis.HoodooApi?.getToken?.()) {
      const dres = await fetch(
        "/api/store/configurator/designs/" + encodeURIComponent(designId) + "?customer_id=" + encodeURIComponent(customerId),
        { credentials: "same-origin", headers: staffHeaders() },
      );
      if (dres.ok) {
        const design = await dres.json();
        await applyExternalSelection(design.selections);
        titleEl.textContent = design.name || titleEl.textContent;
        noteEl.textContent += " · resumed design " + designId;
      }
    }
  }

  async function refreshPrice() {
    priceEl.textContent = "Calculating…";
    const res = await fetch("/api/store/configurator/publications/" + encodeURIComponent(publicationId) + "/price", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...staffHeaders() },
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
      const zoneLabel = (contract.labels && contract.labels[zone]) || materialsByZone[zone]?.customer_label || zone;
      label.textContent = zoneLabel + " ";
      const input = document.createElement("input");
      input.type = "color";
      input.value = state.colors[zone];
      input.addEventListener("input", () => {
        state.colors[zone] = input.value;
        preview?.color(zone, input.value);
      });
      label.appendChild(input);
      li.appendChild(label);
      const mat = materialsByZone[zone]?.materials?.default;
      if (mat && mat.material_name) {
        const hint = document.createElement("p");
        hint.className = "config-meta";
        hint.textContent = "Approved material: " + mat.material_name + (mat.color_name ? " (" + mat.color_name + ")" : "");
        li.appendChild(hint);
      }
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
      if (state.optionIds.has(String(opt.id)) || opt.required) {
        input.checked = true;
        state.optionIds.add(String(opt.id));
      }
      if (opt.required) input.disabled = true;
      input.addEventListener("change", () => {
        if (input.checked) state.optionIds.add(String(opt.id));
        else state.optionIds.delete(String(opt.id));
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

  const saveSec = document.createElement("section");
  saveSec.className = "config-panel-block";
  saveSec.innerHTML =
    '<h2 class="config-panel-heading">Save design</h2>' +
    '<p class="config-meta">Staff session required. Design is stored against a manufacturing customer.</p>' +
    '<label>Customer ID <input name="customer_id" type="text" autocomplete="off"></label>' +
    '<label>Design name <input name="design_name" type="text" value="Storefront design"></label>' +
    '<button type="button" class="btn btn-ghost" data-save-design>Save design</button>' +
    '<button type="button" class="btn btn-ghost" data-share-design disabled>Create share link</button>' +
    '<p class="config-meta" data-share-url></p>';
  panelEl.appendChild(saveSec);
  panelEl.appendChild(actions);

  let lastSavedDesignId = null;

  async function saveDesign() {
    const token = globalThis.HoodooApi?.getToken?.();
    if (!token) {
      noteEl.textContent = "Sign in as staff to save a design.";
      return;
    }
    const customerId = saveSec.querySelector("[name=customer_id]").value.trim();
    const designName = saveSec.querySelector("[name=design_name]").value.trim() || "Storefront design";
    if (!customerId) {
      noteEl.textContent = "Enter the manufacturing customer UUID.";
      return;
    }
    const res = await fetch(
      "/api/store/configurator/publications/" + encodeURIComponent(publicationId) + "/designs",
      {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
        body: JSON.stringify({
          customer_id: customerId,
          name: designName,
          option_ids: [...state.optionIds],
          colors: state.colors,
        }),
      },
    );
    if (!res.ok) {
      noteEl.textContent = "Save failed (" + res.status + ").";
      return;
    }
    const saved = await res.json();
    lastSavedDesignId = saved.id;
    saveSec.querySelector("[data-share-design]").disabled = false;
    noteEl.textContent = "Saved design " + saved.id + " (revision " + saved.revision + ").";
  }

  saveSec.querySelector("[data-save-design]").addEventListener("click", saveDesign);
  saveSec.querySelector("[data-share-design]").addEventListener("click", async () => {
    const token = globalThis.HoodooApi?.getToken?.();
    const customerId = saveSec.querySelector("[name=customer_id]").value.trim();
    if (!token || !lastSavedDesignId || !customerId) return;
    const res = await fetch(
      "/api/store/configurator/designs/" + encodeURIComponent(lastSavedDesignId) + "/share?customer_id=" + encodeURIComponent(customerId),
      { method: "POST", credentials: "same-origin", headers: staffHeaders() },
    );
    if (!res.ok) {
      noteEl.textContent = "Share link failed (" + res.status + ").";
      return;
    }
    const payload = await res.json();
    const url = location.origin + "/shop-configure.html?share=" + encodeURIComponent(payload.token);
    saveSec.querySelector("[data-share-url]").textContent = url;
    noteEl.textContent = "Share link created (expires " + new Date(payload.expires_at).toLocaleString() + ").";
  });

  let preview = null;
  const controller = new AbortController();
  const modelQuery = shareToken ? "?share=" + encodeURIComponent(shareToken) : "";
  if (contract.zones && publicationId && viewportEl) {
    try {
      preview = await modelPreview(
        viewportEl,
        "/api/store/configurator/publications/" + encodeURIComponent(publicationId) + "/model" + modelQuery,
        contract,
        staffHeaders(),
        controller.signal,
      );
      if (preview) {
        zoneKeys.forEach(zone => {
          if (state.colors[zone] && state.colors[zone] !== "#888888") {
            try {
              preview.color(zone, state.colors[zone]);
            } catch {
              /* ignore */
            }
            return;
          }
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
            headers: { "Content-Type": "application/json", ...staffHeaders() },
            body: JSON.stringify({ option_ids: [...state.optionIds], colors: state.colors }),
          },
        );
        if (!cfgRes.ok) throw new Error("Could not build cart configuration.");
        const configuration = await cfgRes.json();
        const cartRes = await fetch("/api/cart/items", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", ...staffHeaders() },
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