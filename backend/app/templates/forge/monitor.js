(function () {
  var tab = "overview";
  var screenMode = "live";
  var data = null;

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function missing(value) {
    return value == null || value === "";
  }

  function shown(value) {
    return missing(value) ? "Not reported" : esc(value);
  }

  function count(value) {
    return value == null ? "Not reported" : String(value);
  }

  function when(iso) {
    if (!iso) return "Not reported";
    var date = new Date(iso);
    if (Number.isNaN(date.getTime())) return esc(iso) + " UTC";
    return esc(date.toISOString().replace("T", " ").replace(/\.\d+Z$/, " UTC"));
  }

  function age(seconds) {
    if (seconds == null) return "Not reported";
    if (seconds < 60) return seconds + "s ago";
    var minutes = Math.floor(seconds / 60);
    if (minutes < 60) return minutes + "m ago";
    return Math.floor(minutes / 60) + "h ago";
  }

  function clock(seconds) {
    if (seconds == null) return "Not reported";
    var whole = Math.max(0, seconds);
    var hours = Math.floor(whole / 3600);
    var minutes = Math.floor((whole % 3600) / 60);
    var secs = whole % 60;
    return [hours, minutes, secs].map(function (part) { return String(part).padStart(2, "0"); }).join(":");
  }

  async function load() {
    var headers = { Accept: "application/json" };
    if (window.HoodooApi && HoodooApi.getToken && HoodooApi.getToken()) {
      headers.Authorization = "Bearer " + HoodooApi.getToken();
    }
    var response = await fetch("/api/v1/forge/monitor", { headers: headers, credentials: "same-origin", cache: "no-store" });
    if (response.status === 401) {
      location.href = "/login?next=" + encodeURIComponent("/forge/monitor");
      return;
    }
    if (!response.ok) {
      document.getElementById("panel").innerHTML = '<p class="empty">Manufacturing access is required to read Forge Monitor.</p>';
      return;
    }
    data = await response.json();
    paint();
  }

  function paint() {
    var demo = document.getElementById("demo-banner");
    var stale = document.getElementById("stale-banner");
    demo.hidden = !(data.connection && data.connection.demonstration);
    stale.hidden = !(data.connection && data.connection.state === "stale");
    if (data.connection && data.connection.publisher === "claude-snapshot" && data.connection.state === "stale") {
      stale.textContent = "This snapshot was published during a Claude session. Updates stop between sessions, so an old time does not by itself mean the computer is off.";
    }
    document.getElementById("panel").innerHTML = render();
    bind();
  }

  function render() {
    if (tab === "activity") return activity();
    if (tab === "screens") return screens();
    if (tab === "roadmap") return roadmap();
    if (tab === "more") return more();
    return overview();
  }

  function overview() {
    var connection = data.connection || {};
    var operation = data.operation || {};
    var tests = data.tests || {};
    var actions = data.owner_actions || {};
    var label = connection.state === "online" ? "Online" : connection.state === "stale" ? "Report is old" : "Not reported";
    var klass = connection.state === "online" ? "ok" : connection.state === "stale" ? "bad" : "muted";
    var progress = "";
    if (operation.progress != null) {
      progress = '<div class="bar" aria-label="Reported progress"><span style="width:' + operation.progress + '%"></span></div>';
    } else if (operation.progress_text && operation.progress_text !== operation.summary) {
      progress = "<p>" + esc(operation.progress_text) + "</p>";
    } else if (!operation.summary) {
      progress = '<p class="muted">Progress not reported</p>';
    }
    if (connection.reported_state) {
      label += " · agent said " + esc(connection.reported_state);
    }
    var task = data.current_task || {};
    var taskLabel = { current: "Current", last_known: "Last known", idle: "Idle", unknown: "Unknown" }[task.state] || "Unknown";
    var alerts = data.alerts || {};
    var alertTotal = alerts.state === "reported" ? (alerts.critical || 0) + (alerts.warning || 0) + (alerts.info || 0) : null;
    var stations = data.workstations || [];
    var stationHtml = stations.length < 2 ? "" : (
      '<section class="card"><h2>Workstations</h2>' + stations.map(function (station) {
        var stationTask = station.task || {};
        var stationLabel = { current: "Current", last_known: "Last known", idle: "Idle", unknown: "Unknown" }[stationTask.state] || "Unknown";
        return "<p><b>" + esc(station.name) + "</b> · " + esc(station.connection_state) + (station.primary ? " · primary" : "") + "<br><span class=\"muted\">" + esc(stationLabel) + " · " + when(stationTask.at) + " · " + shown(stationTask.text) + "</span></p>";
      }).join("") + "</section>"
    );
    var apps = (data.applications && data.applications.items) || [];
    var appState = data.applications && data.applications.state;
    var appHtml = appState !== "reported"
      ? '<p class="empty">Applications not reported</p>'
      : apps.length
        ? apps.map(function (item) {
            return '<div class="app"><span>' + esc(item.name) + "</span><span class=\"muted\">" + esc(item.state) + "</span></div>";
          }).join("")
        : '<p class="empty">No applications in the latest report.</p>';
    return (
      '<section class="card"><div class="row"><h2>' + esc(connection.workstation_name || "Development computer") + '</h2><b class="' + klass + '">' + label + "</b></div>" +
      "<p>Last report " + when(connection.generated_at_utc) + " · " + age(connection.age_seconds) + "</p>" +
      "<p class=\"muted\">Session " + shown(connection.session_id) + " · Uptime " + clock(connection.uptime_seconds) + "</p></section>" +
      '<section class="card"><h2>Current operation</h2><p>' + shown(operation.application) + "</p><p>" + shown(operation.summary) + "</p>" + progress +
      '<p class="muted">Task ' + esc(taskLabel) + " · " + when(task.at) + "</p><p>" + shown(task.text) + "</p></section>" +
      '<section class="tiles">' +
      tile("Tests passed", tests.passed, "ok") + tile("Tests failed", tests.failed, "bad") + tile("Owner actions", actions.open_count, "") +
      tile("Alerts", alertTotal, alertTotal ? "bad" : "") +
      "</section>" +
      stationHtml +
      '<section class="card"><h2>Active applications</h2>' + appHtml + "</section>"
    );
  }

  function tile(label, value, klass) {
    return '<article class="tile"><span class="muted">' + esc(label) + '</span><b class="' + klass + '">' + count(value) + "</b></article>";
  }

  function activity() {
    var events = data.events || [];
    if (!data.reported) return '<section class="card"><h2>Activity</h2><p class="empty">No events have been reported.</p></section>';
    if (!events.length) return '<section class="card"><h2>Activity</h2><p class="empty">The agent has not sent an activity event.</p></section>';
    return '<section class="card"><h2>Activity</h2>' + events.map(function (item) {
      return '<div class="event"><span><b>' + esc(item.message || item.type) + '</b><br><span class="muted">' + esc(item.agent_name || item.source) + " · " + esc(item.type) + "</span></span><span class=\"muted\">" + when(item.ts_utc) + "</span></div>";
    }).join("") + "</section>";
  }

  function screens() {
    var shots = data.screenshots || [];
    var live = shots[0];
    var body;
    if (screenMode === "live") {
      body = !live
        ? '<p class="empty">No screenshot has been reported. This view is a still image when one arrives, not a live video.</p>'
        : figure(live);
    } else if (!shots.length) {
      body = '<p class="empty">The gallery is empty.</p>';
    } else {
      body = shots.map(figure).join("");
    }
    return '<section class="card"><div class="seg"><button type="button" data-screen="live"' + (screenMode === "live" ? ' aria-current="true"' : "") + '>Live view</button><button type="button" data-screen="gallery"' + (screenMode === "gallery" ? ' aria-current="true"' : "") + ">Gallery</button></div>" + body + "</section>";
  }

  function figure(shot) {
    var note = shot.stale ? " · stale" : "";
    return '<figure><img class="shot" alt="' + esc(shot.app || shot.kind) + '" src="' + esc(shot.url) + '" /><figcaption class="muted">' + esc(shot.app || "Application") + " · " + when(shot.captured_at_utc) + " (" + age(shot.age_seconds) + note + "). Still image.</figcaption></figure>";
  }

  function roadmap() {
    var road = data.roadmap || {};
    if (road.state !== "reported") return '<section class="card"><h2>Roadmap</h2><p class="empty">Phase progress has not been reported. Nothing here is estimated.</p></section>';
    var phases = (road.phases || []).map(function (item) {
      var bar = item.progress == null ? '<p class="muted">Progress not reported</p>' : '<div class="bar"><span style="width:' + item.progress + '%"></span></div><p>' + item.progress + "% reported · " + esc(item.status) + "</p>";
      return "<div class=\"action\"><span>" + esc(item.name) + "</span></div>" + bar;
    }).join("");
    var plan = (road.plan || []).map(function (item) { return "<li>" + esc(item) + "</li>"; }).join("");
    return '<section class="card"><h2>Roadmap</h2><p>Current phase ' + shown(road.phase) + "</p><p>Milestone " + shown(road.milestone) + "</p>" +
      (phases || '<p class="empty">No phase list was included.</p>') +
      (plan ? "<h2>Remaining plan</h2><ul>" + plan + "</ul>" : "") + "</section>";
  }

  function more() {
    var pref = (data.notifications || {});
    var alerts = data.alerts || {};
    var health = data.connection || {};
    return (
      '<section class="card"><h2>Development status</h2><p>This screen shows reports from the Windows agent. It does not start work, control a machine, or change the store.</p></section>' +
      '<section class="card"><h2>Alerts</h2><p>Critical ' + count(alerts.critical) + " · Warning " + count(alerts.warning) + " · Info " + count(alerts.info) + "</p>" + alertItems(alerts) + "</section>" +
      '<section class="card"><h2>Owner actions</h2>' + actionItems() + "</section>" +
      '<section class="card"><h2>System health</h2><p>Publisher ' + shown(health.publisher) + "</p><p>Agent " + shown(health.agent_id) + "</p></section>" +
      '<section class="card"><h2>Settings</h2><label class="switch"><span>In-app alerts</span><input id="in-app" type="checkbox"' + (pref.in_app === false ? "" : " checked") + " /></label><p class=\"muted\">Phone push is not configured.</p></section>" +
      '<section class="card"><h2>Production jobs</h2><p class="empty">Forge Monitor does not open or release production jobs. Use Manufacturing for shop records.</p><p><a href="/manufacturing">Manufacturing</a></p></section>' +
      '<section class="card"><h2>About</h2><p>Hoodoo Forge</p><p class="muted">Intelligent Design &amp; Manufacturing</p><p class="muted">From imagination to manufacturing</p><p class="muted">The name is not a registered trademark.</p><p><a href="/forge/agents">Agent credential</a></p></section>'
    );
  }

  function alertItems(alerts) {
    var items = alerts.items || [];
    if (alerts.state !== "reported") return '<p class="empty">Alerts have not been reported.</p>';
    if (!items.length) return '<p class="empty">No alerts in the latest report.</p>';
    return items.map(function (item) {
      return '<div class="action"><span>' + esc(item.message) + '</span><span class="muted">' + esc(item.severity) + "</span></div>";
    }).join("");
  }

  function actionItems() {
    var block = data.owner_actions || {};
    if (block.state !== "reported") return '<p class="empty">Owner actions have not been reported.</p>';
    if (!block.items.length) return '<p class="empty">None at this time.</p>';
    return block.items.map(function (item) {
      var button = item.state === "open" && item.id
        ? '<button type="button" data-resolve="' + esc(item.id) + '">Resolve</button>'
        : '<span class="muted">' + esc(item.state) + "</span>";
      return '<div class="action"><span>' + esc(item.message) + "</span>" + button + "</div>";
    }).join("");
  }

  function bind() {
    document.querySelectorAll("[data-screen]").forEach(function (button) {
      button.addEventListener("click", function () {
        screenMode = button.getAttribute("data-screen");
        paint();
      });
    });
    document.querySelectorAll("[data-resolve]").forEach(function (button) {
      button.addEventListener("click", function () {
        send("/api/v1/forge/owner-actions/" + encodeURIComponent(button.getAttribute("data-resolve")) + "/resolve", { method: "POST" }).then(load);
      });
    });
    var box = document.getElementById("in-app");
    if (box) {
      box.addEventListener("change", function () {
        send("/api/v1/forge/notifications/preferences", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ in_app: box.checked }),
        });
      });
    }
  }

  function send(url, options) {
    var headers = Object.assign({ Accept: "application/json" }, (options && options.headers) || {});
    if (window.HoodooApi && HoodooApi.getToken && HoodooApi.getToken()) headers.Authorization = "Bearer " + HoodooApi.getToken();
    return fetch(url, Object.assign({ credentials: "same-origin", cache: "no-store" }, options, { headers: headers }));
  }

  document.querySelectorAll(".tabs button").forEach(function (button) {
    button.addEventListener("click", function () {
      tab = button.getAttribute("data-tab");
      document.querySelectorAll(".tabs button").forEach(function (item) {
        if (item === button) item.setAttribute("aria-current", "page");
        else item.removeAttribute("aria-current");
      });
      if (data) paint();
    });
  });

  document.getElementById("alerts-button").addEventListener("click", function () {
    tab = "more";
    document.querySelectorAll(".tabs button").forEach(function (item) {
      if (item.getAttribute("data-tab") === "more") item.setAttribute("aria-current", "page");
      else item.removeAttribute("aria-current");
    });
    if (data) paint();
  });

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/forge/monitor/sw.js", { scope: "/forge/monitor" }).catch(function () {});
  }
  load();
  setInterval(load, 15000);
})();
