(function () {
  var esc = HoodooShell.esc;
  var main = document.getElementById("hf-main");
  var path = location.pathname.replace(/\/+$/, "");
  var page = "command";
  if (path.endsWith("/agents")) page = "command-agents";
  else if (path.endsWith("/tasks")) page = "command-tasks";
  else if (/\/computers(\/[^/]+)?$/.test(path)) page = "command-computers";
  else if (path.endsWith("/approvals")) page = "command-approvals";
  else if (path.endsWith("/activity")) page = "command-activity";
  HoodooShell.activate(page);

  var links = [
    ["/forge/command", "Command Center"],
    ["/forge/command/agents", "Agents"],
    ["/forge/command/tasks", "Tasks"],
    ["/forge/command/computers", "Computers"],
    ["/forge/command/approvals", "Approvals"],
    ["/forge/command/activity", "Activity"]
  ];

  function when(value) {
    if (!value) return "Not recorded";
    return esc(String(value).replace("T", " ").slice(0, 19)) + " UTC";
  }

  function text(value) {
    if (value == null || value === "") return "Not recorded";
    return esc(value);
  }

  function nav() {
    return '<nav class="hf-command-nav" aria-label="Command pages">' + links.map(function (item) {
      var here = location.pathname.replace(/\/+$/, "");
      var current = here === item[0] || (item[0] === "/forge/command/computers" && here.indexOf(item[0] + "/") === 0);
      return '<a class="hf-btn' + (current ? " primary" : "") + '" href="' + item[0] + '">' + item[1] + "</a>";
    }).join("") + "</nav>";
  }

  function fail(message) {
    main.innerHTML = nav() + '<p class="hf-error">' + esc(message) + "</p>";
  }

  function operationalModePanel(mode) {
    mode = mode || {};
    var modes = ["ACTIVE", "STANDBY", "MAINTENANCE", "EMERGENCY_STOP"];
    var resume = mode.mode === "EMERGENCY_STOP" ? '<label><input type="checkbox" id="op-resume"> Resume authorized (required to return to ACTIVE)</label>' : "";
    return '<section class="hf-panel hf-mode"><h2>Operational mode</h2><p class="hf-note">Server-side mode enforced on assignment dispatch and scheduled token use. Passive telemetry, website, database, Dropbox sync and backups stay up.</p>' +
      '<p><strong>' + esc(mode.mode || "STANDBY") + "</strong> · " + esc(mode.reason || "No reason recorded") + "</p>" +
      '<p class="hf-note">Changed ' + when(mode.changed_at) + " by " + text(mode.changed_by) + (mode.acknowledged_at ? " · Ack " + when(mode.acknowledged_at) : "") + "</p>" +
      '<div class="hf-actions">' + modes.map(function (m) {
        return '<button type="button" class="hf-btn' + (mode.mode === m ? " primary" : "") + '" data-op-mode="' + m + '">' + m + "</button>";
      }).join("") + "</div>" +
      '<label>Reason <input id="op-reason" type="text" maxlength="500" placeholder="Why this mode changed"></label>' + resume +
      '<p id="op-result" class="hf-note"></p></section>';
  }

  function bindOperationalMode() {
    document.querySelectorAll("[data-op-mode]").forEach(function (button) {
      button.addEventListener("click", function () {
        var mode = button.getAttribute("data-op-mode");
        var reasonEl = document.getElementById("op-reason");
        var resumeEl = document.getElementById("op-resume");
        var body = { mode: mode, reason: reasonEl ? reasonEl.value : "", resume_authorized: !!(resumeEl && resumeEl.checked) };
        HoodooShell.send("/api/v1/forge/command/operational-mode", { method: "POST", body: JSON.stringify(body) }).then(function (result) {
          var note = document.getElementById("op-result");
          note.textContent = result.ok ? "Mode set to " + mode + "." : HoodooShell.detail(result.body);
          if (result.ok) load();
        });
      });
    });
  }

  function controls(session) {
    return '<section class="hf-panel"><h2>Session controls</h2><p class="hf-note">These are the existing Start, Pause, Stop, and Check now actions. Automated communication stays off unless the stored session already allows it.</p>' +
      '<div class="hf-actions"><button type="button" id="btn-start">Start development</button><button type="button" id="btn-pause">Pause</button><button type="button" id="btn-stop">Stop</button><button type="button" id="btn-check">Check now</button></div>' +
      '<p id="control-result" class="hf-note">Session ' + esc(session.display_status || session.mode || "stopped") + ". Dispatch allowed: " + (session.dispatch_allowed ? "yes" : "no") + ".</p></section>";
  }

  function grantPanel(session) {
    var g = session.submission_grant || {};
    var summary = g.active
      ? "Active until " + when(g.expires_at) + ". Operations: " + esc((g.operations || []).join(", ")) + ". Recipients: " + esc((g.assignees || []).join(", ")) + ". Open limit " + esc(g.max_open) + "."
      : "No active grant (" + esc(g.state || "none") + "). ChatGPT envelopes in the Dropbox Inbox are held, not run.";
    var running = (session.running_work || []).length ? "Running now: " + esc(session.running_work.join(", ")) + ". " : "No assignment is running. ";
    return '<section class="hf-panel"><h2>ChatGPT submission grant</h2><p class="hf-note">Dropbox access alone does not authorize work. A grant lets read-only ChatGPT assignments register while a session is running. ' + esc(session.pause_stop_note || "") + "</p>" +
      '<p>' + summary + "</p><p>" + running + "</p>" +
      '<div class="hf-actions"><button type="button" id="btn-grant">Grant read-only submissions for 1 hour</button><button type="button" id="btn-revoke">Revoke grant</button></div>' +
      '<p id="grant-result" class="hf-note"></p></section>';
  }

  function devGrantPanel(session) {
    var g = session.development_grant || {};
    var summary = g.active
      ? "Active until " + when(g.expires_at) + ". Scopes: " + esc((g.scopes || []).join(", ")) + ". Recipients: " + esc((g.assignees || []).join(", ")) + ". Open limit " + esc(g.max_open) + "."
      : "No active development grant (" + esc(g.state || "none") + "). Development assignments from ChatGPT are held.";
    return '<section class="hf-panel"><h2>ChatGPT development grant</h2><p class="hf-note">Lets ChatGPT submit narrowly scoped development assignments (isolated scratch folder for Cursor). It never authorizes production deployment, computer restarts, application termination, destructive operations or manufacturing release.</p>' +
      "<p>" + summary + "</p>" +
      '<div class="hf-actions"><button type="button" id="btn-dev-grant">Grant scratch development for 1 hour</button><button type="button" id="btn-dev-revoke">Revoke development grant</button></div>' +
      '<p id="dev-grant-result" class="hf-note"></p></section>';
  }

  function bindGrant() {
    [["btn-dev-grant", "/api/v1/forge/command/bridge/development-grant", { body: "{}" }], ["btn-dev-revoke", "/api/v1/forge/command/bridge/development-grant/revoke", {}]].forEach(function (item) {
      var button = document.getElementById(item[0]);
      if (!button) return;
      button.addEventListener("click", function () {
        HoodooShell.send(item[1], item[2]).then(function (result) {
          var note = document.getElementById("dev-grant-result");
          note.textContent = result.ok ? "Updated." : HoodooShell.detail(result.body);
          if (result.ok) load();
        });
      });
    });
    [["btn-grant", "/api/v1/forge/command/bridge/submission-grant", { body: "{}" }], ["btn-revoke", "/api/v1/forge/command/bridge/submission-grant/revoke", {}]].forEach(function (item) {
      var button = document.getElementById(item[0]);
      if (!button) return;
      button.addEventListener("click", function () {
        HoodooShell.send(item[1], item[2]).then(function (result) {
          var note = document.getElementById("grant-result");
          note.textContent = result.ok ? "Updated." : HoodooShell.detail(result.body);
          if (result.ok) load();
        });
      });
    });
  }

  function bindControls() {
    var map = { "btn-start": "/api/v1/forge/command/bridge/session/start", "btn-pause": "/api/v1/forge/command/bridge/session/pause", "btn-stop": "/api/v1/forge/command/bridge/session/stop", "btn-check": "/api/v1/forge/command/bridge/session/check-now" };
    Object.keys(map).forEach(function (id) {
      var button = document.getElementById(id);
      if (!button) return;
      button.addEventListener("click", function () {
        HoodooShell.send(map[id]).then(function (result) {
          var note = document.getElementById("control-result");
          note.textContent = result.ok ? "Updated. Session " + ((result.body && result.body.display_status) || "") + "." : HoodooShell.detail(result.body);
          if (result.ok) load();
        });
      });
    });
  }

  function showShots(root) {
    root.querySelectorAll("img[data-shot]").forEach(function (image) {
      fetch(image.getAttribute("data-shot"), { credentials: "same-origin", headers: window.HoodooApi && HoodooApi.getToken ? { Authorization: "Bearer " + HoodooApi.getToken() } : {} })
        .then(function (response) { return response.ok ? response.blob() : null; })
        .then(function (blob) { if (blob) image.src = URL.createObjectURL(blob); });
    });
  }

  function center(data) {
    var session = data.session || {};
    var counts = data.assignments || {};
    var owner = data.owner_actions || {};
    var roadmap = data.roadmap || {};
    var plan = roadmap.state === "reported" && roadmap.plan && roadmap.plan.length ? "<ul>" + roadmap.plan.map(function (item) { return "<li>" + esc(item) + "</li>"; }).join("") + "</ul>" : "<p>Not reported</p>";
    var events = (data.recent_events || []).map(function (item) {
      return "<li>" + when(item.ts_utc) + " · " + text(item.agent_name) + " · " + text(item.type) + " · " + text(item.message) + "</li>";
    }).join("") || "<li>Not recorded</li>";
    var recentTasks = (data.assignment_rows || []).slice(0, 5).map(function (row) {
      return "<li>" + esc(row.key) + " · " + esc(row.status) + (row.historical ? " · historical, not dispatchable" : "") + "</li>";
    }).join("") || "<li>Not recorded</li>";
    main.className = "hf-main hf-command";
    var op = data.operational_mode || session.operational_mode || {};
    main.innerHTML = nav() + '<header class="hf-head"><h1>Command Center</h1><p class="hf-note">Stored session, assignments, monitor events, and owner actions. Missing fields stay unreported.</p></header>' +
      operationalModePanel(op) +
      '<div class="hf-cards">' +
      card("Operational mode", op.mode || "STANDBY") +
      card("Session", session.display_status || session.mode || "stopped") +
      card("Automated communication", session.automated_communication ? "On" : "Off") +
      card("Bridge last seen", session.bridge_last_seen_at ? when(session.bridge_last_seen_at) : "Not recorded") +
      card("Dispatch", session.dispatch_allowed ? "Allowed" : "Not allowed") +
      card("Enabled participants", String(data.enabled_participants)) +
      card("Connected computers", String(data.connected_computers)) +
      card("Active assignments", String(counts.active)) +
      card("Completed assignments", String(counts.completed)) +
      card("Historical still open", String(counts.historical_open)) +
      card("Blocked assignments", counts.blocked == null ? "Not stored" : String(counts.blocked)) +
      card("Pending owner actions", owner.state === "reported" ? String(owner.open_count) : "Not reported") +
      card("VPS disk", (data.storage && data.storage.used_percent != null) ? (data.storage.used_percent + "% · " + (data.storage.alert_level || "normal")) : "Not collected") +
      card("Backup", (data.backup && data.backup.last_success_at) ? when(data.backup.last_success_at) : ((data.backup && data.backup.deploy_verified_artifacts) ? (data.backup.deploy_verified_artifacts + " deploy artifacts") : "Not reported")) +
      card("Queue", data.development_queue && data.development_queue.counts ? ("queued " + data.development_queue.counts.queued + " · active " + data.development_queue.counts.active) : "Not reported") +
      card("AI budget", data.ai_budget && data.ai_budget.spent_usd ? (data.ai_budget.spent_usd + " / " + (data.ai_budget.monthly_budget_usd || "?")) : "Not reported") +
      "</div>" +
      '<div class="hf-mobile-bar hf-command-mobile" aria-label="Mobile controls"><button type="button" id="btn-mobile-ack" class="hf-btn">Ack mode</button><button type="button" id="btn-mobile-check" class="hf-btn primary">Check now</button></div>' +
      controls(session) +
      grantPanel(session) +
      devGrantPanel(session) +
      '<div class="hf-split"><section class="hf-panel"><h2>Recent communication</h2><ul>' + events + "</ul></section>" +
      '<section class="hf-panel"><h2>Recent assignments</h2><ul>' + recentTasks + "</ul></section></div>" +
      '<section class="hf-panel"><h2>Agent heartbeats</h2>' + hearts(data.participants) + "</section>" +
      '<section class="hf-panel"><h2>Current development priorities</h2><p>Phase ' + text(data.phase) + " · Milestone " + text(data.milestone) + "</p>" + plan + "</section>";
    bindControls();
    bindGrant();
    bindOperationalMode();
    var mobAck = document.getElementById("btn-mobile-ack");
    if (mobAck) {
      mobAck.addEventListener("click", function () {
        HoodooShell.send("/api/v1/forge/command/operational-mode/ack", { method: "POST" }).then(function (result) {
          if (result.ok) load();
        });
      });
    }
    var mobCheck = document.getElementById("btn-mobile-check");
    if (mobCheck) {
      mobCheck.addEventListener("click", function () {
        HoodooShell.send("/api/v1/forge/command/bridge/session/check-now", { method: "POST" }).then(function (result) {
          if (result.ok) load();
        });
      });
    }
  }

  function card(label, value) {
    return '<section class="hf-card"><h2>' + esc(label) + '</h2><p class="hf-stat">' + value + "</p></section>";
  }

  function hearts(rows) {
    return (rows || []).map(function (row) {
      var beat = row.telemetry === "unavailable" ? "Heartbeat unavailable" : "Last heartbeat " + when(row.last_heartbeat);
      return "<p>" + esc(row.id) + " · " + esc(row.communication) + " communication · " + beat + (row.standby ? " · standby" : "") + "</p>";
    }).join("");
  }

  function agents(data) {
    var body = (data.participants || []).map(function (row) {
      return '<section class="hf-panel"><h2>' + esc(row.id) + (row.standby ? " · standby" : "") + "</h2>" +
        "<p>Role " + text(row.role) + "</p>" +
        "<p>Current assignment " + text(row.current_assignment) + "</p>" +
        "<p>Activity " + text(row.activity) + "</p>" +
        "<p>Communication " + esc(row.communication) + "</p>" +
        "<p>Telemetry " + esc(row.telemetry) + (row.presence ? " · presence " + esc(row.presence) : "") + "</p>" +
        "<p>Last heartbeat " + (row.telemetry === "unavailable" ? "Unavailable" : when(row.last_heartbeat)) + "</p>" +
        "<p>Completed assignments " + (row.completed_assignments == null ? "Not recorded" : esc(row.completed_assignments)) + "</p>" +
        "<p>Blockers " + ((row.blockers || []).length ? esc(row.blockers.join(", ")) : "Not recorded") + "</p>" +
        "<p>Latest report " + text(row.last_result || row.error) + "</p>" +
        "<p>Pending queue " + ((row.pending || []).length ? esc(row.pending.join(", ")) : "Not recorded") + "</p></section>";
    }).join("");
    main.className = "hf-main hf-command";
    main.innerHTML = nav() + '<header class="hf-head"><h1>Agents</h1><p class="hf-note">ChatGPT, Cursor, and Claude are the active participants. Codex is standby. Manual communication is the Dropbox review path. Heartbeats appear only when a heartbeat file or monitor record exists.</p></header>' + body;
  }

  function tasks(rows) {
    var filter = params().get("filter") || "active";
    var visible = rows.filter(function (row) {
      if (filter === "completed") return row.status === "done";
      if (filter === "historical") return row.historical;
      if (filter === "blocked") return false;
      return row.status === "open" && !row.historical;
    });
    var body = visible.map(function (row) {
      var close = row.historical && row.status === "open" ? '<button type="button" data-close="' + esc(row.key) + '">Close without execution</button>' : "";
      return "<tr><td>" + esc(row.key) + "</td><td>" + text(row.participant) + "</td><td>" + esc(row.assignment) + "</td><td>" + esc(row.status) + (row.historical ? " · not dispatchable" : "") + "</td><td>" + text(row.priority) + "</td><td>" + when(row.created_at) + "</td><td>" + when(row.updated_at) + "</td><td>" + when(row.completed_at) + "</td><td>" + text(row.result) + "</td><td>Not recorded " + close + "</td></tr>";
    }).join("") || '<tr><td colspan="10">No stored assignments match this filter.</td></tr>';
    main.className = "hf-main hf-command";
    main.innerHTML = nav() + '<header class="hf-head"><h1>Tasks</h1><p class="hf-note">Rows are forge_command_assignments. Participant, priority, and title are read from the stored envelope when it has them. Blocked state comes from the status document. Historical keys cannot be dispatched or given a new result.</p></header>' +
      '<div class="hf-actions">' + ["active", "completed", "blocked", "historical"].map(function (item) {
        return '<a class="hf-btn' + (filter === item ? " primary" : "") + '" href="?filter=' + item + '">' + item + "</a>";
      }).join("") + "</div>" +
      '<div class="hf-table-wrap" role="region" aria-label="Assignments" tabindex="0"><table class="hf-table"><thead><tr><th>Identifier</th><th>Participant</th><th>Assignment</th><th>Status</th><th>Priority</th><th>Created</th><th>Updated</th><th>Completed</th><th>Result</th><th>Owner actions</th></tr></thead><tbody>' + body + "</tbody></table></div><p id=\"task-result\" class=\"hf-note\"></p>";
    main.querySelectorAll("[data-close]").forEach(function (button) {
      button.addEventListener("click", function () {
        HoodooShell.send("/api/v1/forge/command/assignments/" + encodeURIComponent(button.getAttribute("data-close")) + "/close").then(function (result) {
          document.getElementById("task-result").textContent = result.ok ? "Closed without execution." : HoodooShell.detail(result.body);
          if (result.ok) load();
        });
      });
    });
  }

  function computers(data) {
    var body = (data.computers || []).map(function (row) {
      var apps = row.applications && row.applications.state === "reported" ? row.applications.items.map(function (item) { return esc(item.name) + " · " + esc(item.state); }).join(", ") : "Not reported";
      var warnings = row.warnings && row.warnings.state === "reported" ? (row.warnings.items || []).map(function (item) { return esc(item.message); }).join("; ") || "None recorded" : "Not reported";
      var shots = (row.screenshots || []).map(function (shot) {
        return '<figure><img alt="' + esc(shot.app || "Screenshot") + '" data-shot="' + esc(shot.url) + '" width="280"><figcaption>' + text(shot.app) + " · " + when(shot.captured_at) + "</figcaption></figure>";
      }).join("") || "<p>No screenshot is stored.</p>";
      return '<section class="hf-panel"><h2>' + esc(row.name) + "</h2>" +
        "<p>" + (row.registered ? "Registered" : "Not registered") + " · " + text(row.connection_state) + "</p>" +
        "<p>Agent " + text(row.agent_id) + "</p>" +
        (row.reported_by ? "<p>Reported by " + esc(row.reported_by) + "</p>" : "") +
        "<p>Last heartbeat " + when(row.last_heartbeat) + "</p>" +
        "<p>Activity " + text(row.activity && row.activity.text) + "</p>" +
        "<p>Applications " + apps + "</p>" +
        "<p>Resource utilization " + (row.resource_utilization ? esc(JSON.stringify(row.resource_utilization)) : "Not reported") + "</p>" +
        "<p>Warnings " + warnings + "</p>" + shots + "</section>";
    }).join("");
    main.className = "hf-main hf-command";
    main.innerHTML = nav() + '<header class="hf-head"><h1>Computers</h1><p class="hf-note">HOODOO-NORTH, HOODOO-BASE, and HOODOO-FORGE are listed from registered agents. An unregistered name stays unregistered. Resource figures appear only when a status document stored them.</p></header>' + body;
    showShots(main);
  }

  function approvals(data) {
    var owner = data.owner_actions || { state: "not_reported", items: [] };
    var items = owner.state === "reported" ? owner.items : [];
    var body = items.map(function (item) {
      var button = item.state === "open" && item.id ? '<button type="button" data-resolve="' + esc(item.id) + '">Resolve</button>' : "";
      return '<section class="hf-panel"><h2>' + text(item.message) + "</h2><p>State " + esc(item.state || "not recorded") + "</p><p>Requesting agent Not recorded</p><p>Related assignment Not recorded</p><p>Resolution origin " + text(item.origin) + "</p><p>Resolution date Not recorded</p>" + button + "</section>";
    }).join("") || '<p class="hf-empty">' + (owner.state === "reported" ? "No owner actions are stored." : "Owner actions are not reported.") + "</p>";
    main.className = "hf-main hf-command";
    main.innerHTML = nav() + '<header class="hf-head"><h1>Approvals</h1><p class="hf-note">These are the owner actions stored on the monitor status. Resolve uses the existing owner-action control. This page does not authorize a production deployment.</p></header>' + body + '<p id="approval-result" class="hf-note"></p>';
    main.querySelectorAll("[data-resolve]").forEach(function (button) {
      button.addEventListener("click", function () {
        HoodooShell.send("/api/v1/forge/owner-actions/" + encodeURIComponent(button.getAttribute("data-resolve")) + "/resolve").then(function (result) {
          document.getElementById("approval-result").textContent = result.ok ? "Resolved." : HoodooShell.detail(result.body);
          if (result.ok) load();
        });
      });
    });
  }

  function activity(data) {
    var query = params();
    var rows = (data.items || []).map(function (item) {
      var shot = item.url ? ' <a href="' + esc(item.url) + '">Open screenshot</a>' : "";
      return "<tr><td>" + when(item.at) + "</td><td>" + text(item.type) + "</td><td>" + text(item.event_type) + "</td><td>" + text(item.participant) + "</td><td>" + text(item.computer) + "</td><td>" + text(item.summary) + shot + "</td></tr>";
    }).join("") || '<tr><td colspan="6">No stored activity matches these filters.</td></tr>';
    var page = Number(query.get("page") || "1");
    var last = Math.max(1, Math.ceil((data.total || 0) / (data.page_size || 20)));
    main.className = "hf-main hf-command";
    main.innerHTML = nav() + '<header class="hf-head"><h1>Activity</h1><p class="hf-note">Events, assignments, resolutions, screenshots, and the current session. ' + esc(data.total || 0) + " matching records. Page " + page + " of " + last + ".</p></header>" +
      '<form class="hf-filters" id="activity-filters"><label>Participant <input name="participant" value="' + esc(query.get("participant") || "") + '"></label><label>Computer <input name="computer" value="' + esc(query.get("computer") || "") + '"></label><label>Type <select name="event_type"><option value="">All</option>' +
      ["event", "assignment", "resolution", "screenshot", "session"].map(function (item) {
        return '<option' + (query.get("event_type") === item ? " selected" : "") + ">" + item + "</option>";
      }).join("") + '</select></label><label>Date <input name="day" type="date" value="' + esc(query.get("day") || "") + '"></label><button type="submit">Filter</button></form>' +
      '<div class="hf-table-wrap" role="region" aria-label="Activity" tabindex="0"><table class="hf-table"><thead><tr><th>When</th><th>Record</th><th>Type</th><th>Participant</th><th>Computer</th><th>Summary</th></tr></thead><tbody>' + rows + "</tbody></table></div>" +
      '<div class="hf-actions"><a class="hf-btn" href="' + activityHref(Math.max(1, page - 1)) + '">Previous</a><a class="hf-btn" href="' + activityHref(page + 1) + '">Next</a></div>';
    document.getElementById("activity-filters").addEventListener("submit", function (event) {
      event.preventDefault();
      var form = new FormData(event.target);
      var next = new URLSearchParams();
      ["participant", "computer", "event_type", "day"].forEach(function (key) {
        var value = String(form.get(key) || "");
        if (value) next.set(key, value);
      });
      location.search = next.toString();
    });
  }

  function params() {
    return new URLSearchParams(location.search);
  }

  function activityHref(page) {
    var next = params();
    next.set("page", String(page));
    return location.pathname + "?" + next.toString();
  }

  function load() {
    if (page === "command-computers") {
      HoodooInfra.mount(main, nav());
      main.className = "hf-main hf-command";
      return;
    }
    if (page === "command-tasks") {
      HoodooShell.api("/api/v1/forge/command/assignments?view=all").then(function (data) {
        tasks(data.assignments || []);
      }).catch(function () { fail("Assignments could not be loaded."); });
      return;
    }
    if (page === "command-activity") {
      var query = params();
      var search = new URLSearchParams();
      ["participant", "computer", "event_type", "day", "page"].forEach(function (key) {
        if (query.get(key)) search.set(key, query.get(key));
      });
      HoodooShell.api("/api/v1/forge/command/activity?" + search.toString()).then(activity).catch(function () { fail("Activity could not be loaded."); });
      return;
    }
    HoodooShell.api("/api/v1/forge/command/overview").then(function (data) {
      if (page === "command-agents") agents(data);
      else if (page === "command-computers") computers(data);
      else if (page === "command-approvals") approvals(data);
      else center(data);
    }).catch(function () { fail("Command records could not be loaded."); });
  }

  load();
})();
