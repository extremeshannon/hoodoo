(function () {
  var NAV = [
    { id: "dashboard", href: "/forge", label: "Dashboard" },
    { id: "orders", href: "/forge/orders", label: "Orders" },
    { id: "products", href: "/forge/products", label: "Products" },
    { id: "design", href: "/forge/config", label: "Design" },
    { id: "materials", href: "/forge/materials", label: "Materials" },
    { id: "inventory", href: "/manufacturing#inventory", label: "Inventory" },
    { id: "production", href: "/forge/production", label: "Production" },
    { id: "equipment", href: "/forge/equipment", label: "Equipment" },
    { id: "documents", href: "/forge/vault", label: "Documents" },
    { id: "quality", href: "/forge/qc", label: "Quality" },
    { id: "approvals", href: "/forge/orders?tab=approvals", label: "Approvals" },
    { id: "monitor", href: "/forge/monitor", label: "Monitor" },
    { id: "command", href: "/forge/command", label: "Command" },
    { id: "command-agents", href: "/forge/command/agents", label: "Agents" },
    { id: "command-tasks", href: "/forge/command/tasks", label: "Tasks" },
    { id: "command-computers", href: "/forge/command/computers", label: "Computers" },
    { id: "command-approvals", href: "/forge/command/approvals", label: "Owner actions" },
    { id: "command-activity", href: "/forge/command/activity", label: "Activity" },
    { id: "settings", href: "/manufacturing#settings", label: "Settings" }
  ];

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  var main = document.getElementById("hf-main");
  var app = document.createElement("div");
  app.className = "hf-app";
  var header = document.createElement("header");
  header.className = "hf-top";
  header.innerHTML =
    '<button type="button" class="hf-menu" aria-expanded="false" aria-controls="hf-nav">Menu</button>' +
    '<a class="hf-brand" href="/forge"><svg class="hf-mark" viewBox="0 0 36 28" aria-hidden="true"><path fill="#f97316" d="M2 26 L14 6 L20 16 L24 10 L34 26 Z"/></svg><span><p class="hf-word">HOODOO <span>FORGE</span></p><p class="hf-tag">DESIGN · BUILD · MANUFACTURE</p></span></a>' +
    '<form class="hf-search" role="search"><label class="hf-muted" for="hf-q" style="position:absolute;left:-999px">Search</label><input id="hf-q" name="q" type="search" placeholder="Search products, materials, files" /></form>' +
    '<div class="hf-top-side"><button type="button" class="hf-find" aria-expanded="false">Search</button><div class="hf-user" id="hf-user"><strong>Staff</strong><span>Checking session</span></div></div>';
  var nav = document.createElement("nav");
  nav.className = "hf-nav";
  nav.id = "hf-nav";
  nav.setAttribute("aria-label", "Forge");
  nav.innerHTML = NAV.map(function (item) {
    return '<a data-nav="' + item.id + '" href="' + item.href + '">' + esc(item.label) + "</a>";
  }).join("");
  var overlay = document.createElement("button");
  overlay.className = "hf-overlay";
  overlay.type = "button";
  overlay.setAttribute("aria-label", "Close menu");
  main.parentNode.insertBefore(app, main);
  app.appendChild(header);
  app.appendChild(nav);
  app.appendChild(main);
  app.appendChild(overlay);

  function closeNav() {
    app.classList.remove("nav-open");
    header.querySelector(".hf-menu").setAttribute("aria-expanded", "false");
  }
  header.querySelector(".hf-menu").addEventListener("click", function () {
    var open = app.classList.toggle("nav-open");
    this.setAttribute("aria-expanded", open ? "true" : "false");
  });
  overlay.addEventListener("click", closeNav);
  header.querySelector(".hf-find").addEventListener("click", function () {
    var form = header.querySelector(".hf-search");
    var open = form.classList.toggle("open");
    this.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) header.querySelector("#hf-q").focus();
  });
  header.querySelector(".hf-search").addEventListener("submit", function (event) {
    event.preventDefault();
    var query = header.querySelector("#hf-q").value.trim();
    var handled = !window.dispatchEvent(new CustomEvent("hf-search", { cancelable: true, detail: { q: query } }));
    if (!handled) location.href = "/forge/products?q=" + encodeURIComponent(query);
  });

  // Identical GETs that are in flight at the same moment share one network request (no stale
  // caching: the entry is removed as soon as the response arrives). Each caller parses its own copy.
  var inflight = {};
  async function api(path, options) {
    var signal = options && options.signal;
    var shared = !signal && inflight[path];
    if (!shared) {
      var headers = { Accept: "application/json" };
      if (window.HoodooApi && HoodooApi.getToken && HoodooApi.getToken()) headers.Authorization = "Bearer " + HoodooApi.getToken();
      shared = fetch(path, { headers: headers, credentials: "same-origin", cache: "no-store", signal: signal }).then(function (response) {
        return response.text().then(function (text) { return { status: response.status, ok: response.ok, text: text }; });
      });
      if (!signal) {
        inflight[path] = shared;
        var clear = function () { if (inflight[path] === shared) delete inflight[path]; };
        shared.then(clear, clear);
      }
    }
    var response = await shared;
    if (response.status === 401) {
      location.href = "/login?next=" + encodeURIComponent(location.pathname + location.search);
      throw new Error("unauthorized");
    }
    if (!response.ok) {
      var error = new Error("unavailable");
      error.status = response.status;
      throw error;
    }
    return JSON.parse(response.text);
  }

  api("/api/auth/me").then(function (user) {
    var name = user.full_name || user.username || user.email || "Staff";
    document.getElementById("hf-user").innerHTML = "<strong>" + esc(name) + "</strong><span>" + esc(user.role || "staff") + "</span>";
  }).catch(function () {
    document.getElementById("hf-user").innerHTML = "<strong>Staff</strong><span>Not available</span>";
  });

  api("/api/mfg/me").then(function (me) {
    if (me.sections && me.sections.purchasing) {
      var purchasing = document.createElement("a");
      purchasing.href = "/manufacturing#purchasing";
      purchasing.textContent = "Purchasing";
      nav.insertBefore(purchasing, nav.querySelector("[data-nav=production]"));
    }
    if (me.shop_role === "admin") {
      var accounts = document.createElement("a");
      accounts.href = "/manufacturing#accounts";
      accounts.textContent = "Accounts";
      nav.insertBefore(accounts, nav.querySelector("[data-nav=settings]"));
    }
  }).catch(function () {
    // Granted destinations stay hidden when the session cannot be verified.
  });

  async function send(path, options) {
    options = options || {};
    var headers = { Accept: "application/json" };
    if (window.HoodooApi && HoodooApi.getToken && HoodooApi.getToken()) headers.Authorization = "Bearer " + HoodooApi.getToken();
    if (options.body && !(options.body instanceof FormData)) headers["Content-Type"] = "application/json";
    var response = await fetch(path, { method: options.method || "POST", headers: headers, body: options.body || null, credentials: "same-origin" });
    var text = await response.text();
    var payload = {};
    if (text) {
      try { payload = JSON.parse(text); } catch (error) { payload = { detail: text }; }
    }
    return { ok: response.ok, status: response.status, body: payload };
  }

  window.HoodooShell = {
    esc: esc,
    api: api,
    send: send,
    detail: function (body) {
      if (!body) return "The server did not return a result.";
      if (typeof body.detail === "string") return body.detail;
      if (body.detail && body.detail.message) return body.detail.message;
      return "Saved.";
    },
    activate: function (id) {
      Array.prototype.forEach.call(nav.querySelectorAll("a"), function (link) {
        link.classList.toggle("active", link.getAttribute("data-nav") === id);
      });
    }
  };
})();
