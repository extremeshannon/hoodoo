(function () {
  var api = window.HoodooApi;
  var token = api.getToken();
  if (!token) return;
  var portal = "/mfg/sales/portal";
  var section = document.getElementById("forge-customer-work");
  var status = document.getElementById("forge-customer-status");
  var proofs = document.getElementById("forge-customer-proofs");
  var orders = document.getElementById("forge-customer-orders");

  function element(parent, tag, text) {
    var node = document.createElement(tag);
    node.textContent = text;
    parent.appendChild(node);
    return node;
  }

  async function preview(proof, row, button) {
    button.disabled = true;
    try {
      var response = await fetch(api.apiUrl(portal + "/proofs/" + proof.id + "/preview"), {
        credentials: "same-origin", headers: {Authorization: "Bearer " + token}
      });
      if (!response.ok) throw new Error("Could not open this proof.");
      var file = await response.blob();
      var url = URL.createObjectURL(file);
      var link = element(row, "a", "Open proof revision " + proof.revision);
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener";
      button.replaceWith(link);
      window.addEventListener("pagehide", function () { URL.revokeObjectURL(url); }, {once: true});
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
  }

  function paintProof(proof) {
    var row = element(proofs, "li", "");
    element(row, "p", proof.configuration.name + " · Proof " + proof.revision + " · Configuration " + proof.configuration.design_revision);
    var label = proof.decision === "approved" ? "Approved" : proof.decision === "changes_requested" ? "Changes requested" : "Awaiting review";
    element(row, "p", proof.current ? label : "Superseded · " + label);
    if (proof.comment) element(row, "p", proof.comment);
    var open = element(row, "button", "Load proof");
    open.type = "button";
    open.addEventListener("click", function () { preview(proof, row, open); });
    if (!proof.can_decide) return;

    var form = element(row, "form", "");
    var labelComment = element(form, "label", "Comment");
    var comment = element(labelComment, "textarea", "");
    comment.maxLength = 2000;
    var approve = element(form, "button", "Approve this revision");
    approve.value = "approved";
    var change = element(form, "button", "Request changes");
    change.value = "changes_requested";
    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      approve.disabled = change.disabled = true;
      try {
        await api.fetchJson(portal + "/proofs/" + proof.id + "/decision", {
          method: "POST", body: JSON.stringify({decision: event.submitter.value, comment: comment.value.trim() || null})
        });
        await load();
        status.textContent = "Proof decision recorded.";
      } catch (error) {
        status.textContent = error.message;
        approve.disabled = change.disabled = false;
      }
    });
  }

  async function load() {
    var results = await Promise.all([api.fetchJson(portal + "/proofs"), api.fetchJson(portal + "/orders")]);
    section.hidden = false;
    proofs.replaceChildren();
    orders.replaceChildren();
    results[0].proofs.forEach(paintProof);
    results[1].orders.forEach(function (order) {
      var row = element(orders, "li", "");
      var details = element(row, "details", "");
      element(details, "summary", order.number + " · " + order.status);
      details.addEventListener("toggle", async function () {
        if (!details.open || details.childElementCount > 1) return;
        var list = element(details, "ul", "");
        try {
          var data = await api.fetchJson(portal + "/orders/" + order.id);
          data.lines.forEach(function (line) { element(list, "li", line.description + " · Quantity " + line.quantity); });
        } catch (error) {
          list.remove();
          status.textContent = error.message;
        }
      });
    });
    status.textContent = proofs.childElementCount || orders.childElementCount ? "" : "No manufacturing proofs or orders yet.";
  }

  load().catch(function (error) {
    if (error.message === "The customer portal is unavailable") return;
    section.hidden = false;
    status.textContent = "Could not load manufacturing proofs and orders.";
  });
})();
