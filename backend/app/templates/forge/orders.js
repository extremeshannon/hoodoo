(function () {
  var esc = HoodooShell.esc;
  HoodooShell.activate("orders");
  var main = document.getElementById("hf-main");
  var tab = new URLSearchParams(location.search).get("tab") || "orders";

  function section(data, title) {
    var found = (data.sections || []).filter(function (item) { return item.title === title; })[0];
    if (!found) return '<p class="hf-empty">This list is not available.</p>';
    var rows = (found.items || []).map(function (item) { return "<li>" + esc(item) + "</li>"; }).join("");
    return rows ? "<ul>" + rows + "</ul>" : '<p class="hf-empty">' + esc(found.empty) + "</p>";
  }

  function tabs() {
    var items = [["orders", "Orders"], ["workspace", "Order workspace"], ["approvals", "Approvals"], ["customer", "Customer portal"]];
    return '<nav class="hf-tabs" aria-label="Orders">' + items.map(function (item) {
      return '<a class="hf-btn' + (tab === item[0] ? " active" : "") + '" href="/forge/orders?tab=' + item[0] + '">' + item[1] + "</a>";
    }).join("") + "</nav>";
  }

  function render(flow, approvals) {
    var body = "";
    if (tab === "workspace") {
      var sales = (flow.records && flow.records.sales_orders) || [];
      var orderOptions = sales.length
        ? sales.map(function (row) { return '<option value="' + esc(row.id) + '">' + esc(row.number) + " · " + esc(row.status) + " · " + esc(row.fulfillment) + "</option>"; }).join("")
        : '<option value="">No sales orders are stored</option>';
      body = '<section class="hf-panel"><h2>Order workspace</h2><p class="hf-note">Stored sales-order lines are listed for the selected order. Sizing, shipping, and a customer proof are not on this record.</p><label>Order <select id="workspace-order">' + orderOptions + '</select></label><div id="order-lines"><p class="hf-empty">No order is selected.</p></div></section>';
    } else if (tab === "approvals") {
      body = '<section class="hf-panel"><h2>Staff approvals</h2><p class="hf-note">' + esc(approvals.note) + "</p>" + section(approvals, "Revisions") + section(approvals, "Releases") + '<p>This page does not approve or release a revision.</p></section>';
    } else if (tab === "customer") {
      body = '<section class="hf-panel"><h2>Customer approval portal</h2><p class="hf-empty">A customer-scoped proof portal is not available. This screen cannot approve a revision, request changes, or show another customer’s files.</p></section>';
    } else {
      body = '<div class="hf-grid main"><section class="hf-panel"><h2>Sales orders</h2>' + section(flow, "Sales orders") + '</section><section class="hf-panel"><h2>Shop orders</h2>' + section(flow, "Shop orders") + "</section></div>";
    }
    main.innerHTML = '<p class="hf-crumb">Orders</p><header class="hf-head"><div><h1>Orders and approvals</h1><p class="hf-note">' + esc(flow.note) + '</p></div><a class="hf-btn" href="/manufacturing#sales">Existing sales tools</a></header>' + tabs() + body;
    var workspace = document.getElementById("workspace-order");
    function showOrder(orderId) {
      var box = document.getElementById("order-lines");
      if (!box) return;
      if (!orderId) { box.innerHTML = '<p class="hf-empty">No sales orders are stored.</p>'; return; }
      HoodooShell.api("/api/mfg/sales/orders/" + encodeURIComponent(orderId)).then(function (order) {
        var lines = order.lines || [];
        box.innerHTML = "<p>" + esc(order.number) + " · " + esc(order.status) + " · " + esc(order.fulfillment) + "</p>" + (lines.length
          ? "<ul>" + lines.map(function (line) { return "<li>" + esc(line.description) + " · quantity " + esc(line.quantity) + " · unit price " + esc(line.unit_price) + "</li>"; }).join("") + "</ul>"
          : '<p class="hf-empty">This order has no lines.</p>');
      }).catch(function () {
        box.innerHTML = '<p class="hf-error">This order is not available to this account.</p>';
      });
    }
    if (workspace) {
      workspace.addEventListener("change", function () { showOrder(workspace.value); });
      showOrder(workspace.value);
    }
    if (tab !== "orders") return;
    main.insertAdjacentHTML("beforeend",
      '<section class="hf-panel" id="create-order"><h2>Create order</h2><p class="hf-note" id="order-result">Public checkout and payment stay off. The quote stays a draft until you accept it. Accepting does not send email. An artwork line is a description and a price. It does not attach a file. The quote keeps the selected product and variant alongside the line description and price. A customer proof revision is not stored.</p>' +
      '<form id="quote-draft" class="hf-actions"><label>Customer <select name="customer_id" required disabled><option value="">Loading customers</option></select></label><label>Notes <input name="notes"></label><button class="primary" type="submit" disabled>Create draft quote</button><p id="quote-customers-status" role="status"></p></form>' +
      '<form id="quote-line" class="hf-actions"><label>Kind <select name="kind"><option>product</option><option>custom</option><option>artwork</option><option>material</option><option>labor</option><option>setup</option></select></label><label>Product <select name="product_id"><option value="">No stored product</option></select></label><label>Variant <select name="variant_id"><option value="">No variant</option></select></label><label>Line <input name="description" required></label><label>Quantity <input name="quantity" value="1"></label><label>Unit price <input name="unit_price" required></label><button type="submit" disabled>Add line</button></form>' +
      '<div id="quote-lines"><p class="hf-empty">No draft lines yet.</p></div>' +
      '<form id="quote-accept" class="hf-actions"><button class="primary" type="submit" disabled>Accept and create order</button></form></section>');
    var draftId = null;
    var note = document.getElementById("order-result");
    var draftForm = document.getElementById("quote-draft");
    var customerSelect = draftForm.elements.customer_id;
    var draftButton = draftForm.querySelector("button");
    var customerStatus = document.getElementById("quote-customers-status");
    var draftBusy = false;
    var lineBusy = false;
    var acceptBusy = false;
    function updateDraftButton() {
      draftButton.disabled = !customerSelect.value || draftBusy || lineBusy || acceptBusy;
    }
    customerSelect.addEventListener("change", updateDraftButton);
    var productSelect = document.querySelector("#quote-line select[name=product_id]");
    var lineButton = document.querySelector("#quote-line button");
    var acceptButton = document.querySelector("#quote-accept button");
    function showLines(lines) {
      var current = lines || [];
      document.getElementById("quote-lines").innerHTML = current.length
        ? "<ul>" + current.map(function (line) { return "<li>" + esc(line.description) + " · quantity " + esc(line.quantity) + " · unit price " + esc(line.unit_price) + "</li>"; }).join("") + "</ul>"
        : '<p class="hf-empty">No draft lines yet.</p>';
      acceptButton.disabled = !current.length;
    }
    var customerRequest = new AbortController();
    var customerTimeout = setTimeout(function () { customerRequest.abort(); }, 12000);
    HoodooShell.api("/api/mfg/sales/customers", { signal: customerRequest.signal }).then(function (payload) {
      if (!Array.isArray(payload.customers)) throw new Error("Unexpected customer list");
      var rows = payload.customers;
      customerSelect.innerHTML = rows.length ? '<option value="">Choose a customer</option>' + rows.map(function (row) {
        return '<option value="' + esc(row.id) + '">' + esc(row.name) + "</option>";
      }).join("") : '<option value="">No eligible customers</option>';
      customerSelect.disabled = !rows.length;
      if (!rows.length) customerStatus.textContent = "No sales customers are available for a draft quote.";
    }).catch(function (error) {
      customerSelect.innerHTML = '<option value="">Customer list unavailable</option>';
      customerStatus.textContent = [401, 403, 404].includes(error.status)
        ? "This account does not have access to sales customers."
        : "Could not load customers. Reload the page to try again.";
    }).finally(function () { clearTimeout(customerTimeout); });
    HoodooShell.api("/api/mfg/products?include_archived=false").then(function (products) {
      productSelect.insertAdjacentHTML("beforeend", (products || []).map(function (row) { return '<option value="' + esc(row.id) + '">' + esc(row.code) + " · " + esc(row.name) + "</option>"; }).join(""));
    }).catch(function () {});
    var variantSelect = document.querySelector("#quote-line select[name=variant_id]");
    function applyLineText() {
      var product = productSelect.options[productSelect.selectedIndex];
      var variant = variantSelect.options[variantSelect.selectedIndex];
      var line = document.querySelector("#quote-line input[name=description]");
      if (!line) return;
      var text = productSelect.value ? product.textContent : "";
      if (variantSelect.value) text = text + " · " + variant.textContent;
      if (text) line.value = text;
    }
    var variantRequest = 0;
    productSelect.addEventListener("change", function () {
      var request = ++variantRequest;
      var kind = document.querySelector("#quote-line select[name=kind]");
      if (productSelect.value && kind && kind.value === "custom") kind.value = "product";
      variantSelect.innerHTML = '<option value="">No variant</option>';
      if (!productSelect.value) { applyLineText(); return; }
      applyLineText();
      HoodooShell.api("/api/mfg/products/" + encodeURIComponent(productSelect.value)).then(function (product) {
        if (request !== variantRequest) return;
        variantSelect.innerHTML = '<option value="">No variant</option>' + (product.variants || []).filter(function (variant) { return variant.active !== false; }).map(function (variant) {
          return '<option value="' + esc(variant.id) + '">' + esc(variant.sku || "No SKU") + "</option>";
        }).join("");
        applyLineText();
      }).catch(function () {
        if (request !== variantRequest) return;
        variantSelect.innerHTML = '<option value="">Variants are not available</option>';
        applyLineText();
      });
    });
    variantSelect.addEventListener("change", applyLineText);
    draftForm.addEventListener("submit", async function (event) {
      event.preventDefault();
      if (draftButton.disabled) return;
      draftBusy = true;
      updateDraftButton();
      var oldLineDisabled = lineButton.disabled;
      var oldAcceptDisabled = acceptButton.disabled;
      lineButton.disabled = acceptButton.disabled = true;
      try {
        var quote = await HoodooShell.send("/api/mfg/sales/quotes", {
          body: JSON.stringify({ customer_id: customerSelect.value, notes: draftForm.elements.notes.value })
        });
        if (!quote.ok) throw new Error(HoodooShell.detail(quote.body));
        draftId = quote.body.id;
        showLines([]);
        lineButton.disabled = false;
        note.textContent = quote.body.number + " is a draft. Add a line before accepting it.";
      } catch (error) {
        lineButton.disabled = oldLineDisabled;
        acceptButton.disabled = oldAcceptDisabled;
        note.textContent = error.message;
      } finally {
        draftBusy = false;
        updateDraftButton();
      }
    });
    document.getElementById("quote-line").addEventListener("submit", async function (event) {
      event.preventDefault();
      if (!draftId || lineButton.disabled) return;
      var form = event.target.elements;
      lineBusy = true;
      updateDraftButton();
      lineButton.disabled = true;
      var oldAcceptDisabled = acceptButton.disabled;
      acceptButton.disabled = true;
      try {
        var line = await HoodooShell.send("/api/mfg/sales/quotes/" + draftId + "/lines", {
          body: JSON.stringify({ kind: form.kind.value, product_id: productSelect.value || null, variant_id: variantSelect.value || null, description: form.description.value, quantity: form.quantity.value, unit_price: form.unit_price.value })
        });
        if (!line.ok) throw new Error(HoodooShell.detail(line.body));
        form.description.value = "";
        var quote = await HoodooShell.api("/api/mfg/sales/quotes/" + draftId);
        showLines(quote.lines || []);
        note.textContent = "Line added. The quote is still a draft.";
      } catch (error) {
        acceptButton.disabled = oldAcceptDisabled;
        note.textContent = error.message;
      } finally {
        lineBusy = false;
        lineButton.disabled = false;
        updateDraftButton();
      }
    });
    document.getElementById("quote-accept").addEventListener("submit", async function (event) {
      event.preventDefault();
      if (!draftId || acceptButton.disabled) return;
      acceptBusy = true;
      updateDraftButton();
      acceptButton.disabled = lineButton.disabled = true;
      try {
        var order = await HoodooShell.send("/api/mfg/sales/quotes/" + draftId + "/accept");
        if (!order.ok) throw new Error(HoodooShell.detail(order.body));
        note.textContent = order.body.number + " created. No payment was taken.";
        draftId = null;
      } catch (error) {
        acceptButton.disabled = lineButton.disabled = false;
        note.textContent = error.message;
      } finally {
        acceptBusy = false;
        updateDraftButton();
      }
    });
  }

  Promise.all([HoodooShell.api("/api/v1/forge/flow"), HoodooShell.api("/api/v1/forge/approve")]).then(function (rows) {
    render(rows[0], rows[1]);
  }).catch(function (error) {
    if (error.message === "unauthorized") return;
    main.innerHTML = '<p class="hf-error">Orders are not available to this account.</p>';
  });
})();
