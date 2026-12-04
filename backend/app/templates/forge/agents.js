(function () {
  var agentId = document.getElementById("agent-id");
  var agentName = document.getElementById("agent-name");
  var status = document.getElementById("status");
  var once = document.getElementById("once");
  var tokenBox = document.getElementById("token");
  var list = document.getElementById("list");

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function headers(json) {
    var result = { Accept: "application/json" };
    if (json) result["Content-Type"] = "application/json";
    if (window.HoodooApi && HoodooApi.getToken && HoodooApi.getToken()) result.Authorization = "Bearer " + HoodooApi.getToken();
    return result;
  }

  async function call(url, options) {
    var response = await fetch(url, Object.assign({ credentials: "same-origin", cache: "no-store", headers: headers(!!(options && options.body)) }, options || {}));
    if (response.status === 401) {
      window.location.href = "/login?next=/forge/agents";
      return null;
    }
    var body = null;
    try { body = await response.json(); } catch (error) { body = null; }
    return { response: response, body: body };
  }

  function showToken(value) {
    tokenBox.value = value;
    once.hidden = false;
    tokenBox.focus();
    tokenBox.select();
  }

  async function load() {
    var result = await call("/api/v1/forge/agents");
    if (!result) return;
    if (result.response.status === 404) {
      status.textContent = "A manufacturing admin account is required to create this credential.";
      list.textContent = "";
      return;
    }
    if (!result.response.ok) {
      status.textContent = "The agent list could not be loaded.";
      return;
    }
    var agents = (result.body && result.body.agents) || [];
    if (!agents.length) {
      list.innerHTML = "<p class=\"muted\">No agent credential has been created.</p>";
      return;
    }
    list.innerHTML = agents.map(function (agent) {
      var state = agent.revoked ? "Revoked" : "Active";
      return "<div class=\"row\"><span>" + esc(agent.agent_id) + " · " + state + "</span>" +
        (agent.revoked ? "" : "<button type=\"button\" data-revoke=\"" + esc(agent.agent_id) + "\">Revoke</button>") + "</div>";
    }).join("");
    list.querySelectorAll("[data-revoke]").forEach(function (button) {
      button.addEventListener("click", function () { revoke(button.getAttribute("data-revoke")); });
    });
  }

  async function revoke(id) {
    var result = await call("/api/v1/forge/agents/" + encodeURIComponent(id) + "/revoke", { method: "POST" });
    if (!result) return;
    status.textContent = result.response.ok ? "Revoked. Create a new credential when the agent needs one." : "The credential was not revoked.";
    once.hidden = true;
    tokenBox.value = "";
    load();
  }

  document.getElementById("issue").addEventListener("submit", async function (event) {
    event.preventDefault();
    once.hidden = true;
    tokenBox.value = "";
    var result = await call("/api/v1/forge/agents", {
      method: "POST",
      body: JSON.stringify({ agent_id: agentId.value.trim(), name: agentName.value.trim() }),
    });
    if (!result) return;
    if (result.response.status === 409) {
      status.textContent = "This agent already has an active credential. Revoke it, then create another. The previous token stops working.";
      return;
    }
    if (result.response.status === 404) {
      status.textContent = "A manufacturing admin account is required to create this credential.";
      return;
    }
    if (!result.response.ok || !result.body || !result.body.token) {
      status.textContent = "The credential was not created.";
      return;
    }
    status.textContent = "Copy the token into the Windows Forge Monitor agent now. It will not be shown again.";
    showToken(result.body.token);
    load();
  });

  document.getElementById("copy").addEventListener("click", function () {
    if (!tokenBox.value) return;
    navigator.clipboard.writeText(tokenBox.value).then(function () {
      status.textContent = "Copied. Paste it into the Windows agent, then leave this page.";
    }, function () {
      status.textContent = "Select the token and copy it manually.";
    });
  });

  load();
})();
