(function () {
  var esc = HoodooShell.esc;
  var main = document.getElementById("hf-main");
  var path = location.pathname.replace(/\/+$/, "");
  var page = "command";
  if (path.endsWith("/agents")) page = "command-agents";
  else if (/\/forge\/command\/tasks\/[^/]+$/.test(path)) page = "command-task-detail";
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

  function safeSection(label, render) {
    try {
      return render();
    } catch (err) {
      return '<section class="hf-panel hf-panel--degraded"><h2>' + esc(label) + '</h2><p class="hf-error">This section could not be rendered.</p></section>';
    }
  }

  function apiWithTimeout(path, ms) {
    var timeoutMs = ms || 45000;
    if (!window.AbortController || !HoodooShell.api) return HoodooShell.api(path);
    var ctrl = new AbortController();
    var timer = setTimeout(function () { ctrl.abort(); }, timeoutMs);
    return HoodooShell.api(path, { signal: ctrl.signal }).then(
      function (data) { clearTimeout(timer); return data; },
      function (err) { clearTimeout(timer); throw err; }
    );
  }

  var S = window.HoodooFcStatus;
  var GRANT_OPS = ["read_only", "question", "review", "blocker", "handoff", "completion", "heartbeat"];
  var GRANT_ASSIGNEES = ["cursor", "claude"];
  var DEV_SCOPES = ["scratch", "workstream"];
  var livePoll = null;

  function sessionDuration(session) {
    session = session || {};
    if (!session.started_at) return "Not running";
    var left = S ? S.formatCountdown(session.expires_at) : "";
    return "Started " + when(session.started_at) + (session.expires_at ? " · remaining " + left : "");
  }

  function sessionButtons(session) {
    var st = S ? S.sessionState(session).label : "STOPPED";
    return {
      start: st === "STOPPED" || st === "PAUSED" || st === "ERROR",
      pause: st === "RUNNING",
      stop: st === "RUNNING" || st === "PAUSED" || st === "STARTING",
      check: st !== "STOPPED"
    };
  }

  function readinessPanel(data) {
    if (!S) return "";
    var r = S.readiness(data);
    var head = r.ready
      ? S.pill("READY TO DISPATCH", "green", "✓")
      : S.pill("NOT READY", "amber", "!");
    var list = r.items.map(function (item) {
      var mark = item.ok ? S.pill("OK", "green", "✓") : S.pill("Missing", "red", "✕");
      var link = item.ok ? esc(item.label) : '<a href="' + esc(item.href) + '">' + esc(item.label) + "</a>";
      return "<li>" + mark + " " + link + "</li>";
    }).join("");
    return '<section id="fc-readiness" class="hf-readiness' + (r.ready ? " hf-readiness--ready" : "") + '" aria-live="polite">' +
      '<div class="hf-section-head"><h2>Command readiness</h2>' + head + "</div>" +
      "<ul id=\"fc-readiness-list\">" + list + "</ul></section>";
  }

  function operationalModePanel(mode, session) {
    mode = mode || {};
    session = session || {};
    var cur = (mode.mode || "STANDBY").toUpperCase();
    var tone = S ? S.modeTone(cur) : "gray";
    var desc = S ? (S.MODE_DESC[cur] || "") : "";
    var modes = ["ACTIVE", "STANDBY", "MAINTENANCE", "EMERGENCY_STOP"];
    var resume = cur === "EMERGENCY_STOP" ? '<label class="hf-check-row"><input type="checkbox" id="op-resume"> Resume authorized (required to return to ACTIVE)</label>' : "";
    var dispatch = session.dispatch_allowed ? S.pill("Dispatch allowed", "green", "✓") : S.pill("Dispatch blocked", "red", "✕");
    var ack = mode.acknowledged_at
      ? S.pill("Bridge acknowledged", "green", "✓")
      : S.pill("Awaiting bridge ack", "amber", "!");
    return '<section id="fc-op-mode" class="hf-panel hf-mode"><div class="hf-section-head"><h2>Operational mode</h2>' +
      (S ? S.pill(cur, tone, "●") : "") + "</div>" +
      '<div class="hf-mode-banner hf-mode-banner--' + tone + '"><p class="hf-note">' + esc(desc) + "</p>" +
      "<p><strong>Reason:</strong> " + text(mode.reason || "No reason recorded") + "</p>" +
      "<p><strong>Last changed:</strong> " + when(mode.changed_at) + " · <strong>Changed by:</strong> " + text(mode.changed_by) + "</p>" +
      "<p>" + ack + " " + dispatch + "</p></div>" +
      '<div class="hf-mode-grid hf-actions">' + modes.map(function (m) {
        var sel = cur === m ? " selected" : "";
        return '<button type="button" class="hf-btn hf-op-mode-btn' + sel + '" data-op-mode="' + m + '" data-mode="' + m + '">' + m + "</button>";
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
    var st = S ? S.sessionState(session) : { label: "STOPPED", tone: "gray", icon: "■" };
    var btns = sessionButtons(session);
    var bridge = S && S.bridgeOnline(session);
    var dispatch = session.dispatch_allowed ? S.pill("Dispatch allowed", "green", "✓") : S.pill("Dispatch blocked", "red", "✕");
    return '<section id="fc-session" class="hf-panel"><div class="hf-section-head"><h2>Development session</h2>' +
      S.pill(st.label, st.tone, st.icon) + "</div>" +
      '<p class="hf-note">Start, Pause, Stop, and Check now. Automated communication stays off unless the stored session already allows it.</p>' +
      '<p id="fc-session-meta">' + esc(sessionDuration(session)) + ' · <span id="fc-bridge-pill">' +
      S.pill(bridge ? "Bridge online" : "Bridge stale / offline", bridge ? "green" : "amber", bridge ? "✓" : "!") +
      "</span> · " + dispatch + "</p>" +
      '<div class="hf-actions">' +
      '<button type="button" id="btn-start" class="hf-btn hf-btn--start"' + (btns.start ? "" : " disabled") + ">Start development</button>" +
      '<button type="button" id="btn-pause" class="hf-btn hf-btn--pause"' + (btns.pause ? "" : " disabled") + ">Pause</button>" +
      '<button type="button" id="btn-stop" class="hf-btn hf-btn--stop"' + (btns.stop ? "" : " disabled") + ">Stop</button>" +
      '<button type="button" id="btn-check" class="hf-btn hf-btn--check"' + (btns.check ? "" : " disabled") + ">Check now</button></div>" +
      '<p id="control-result" class="hf-note"></p></section>';
  }

  function grantAuthCard(g, session, openCount) {
    g = g || {};
    if (!g.active && g.state === "none") return "<p class=\"hf-note\">No grant on record. Inbox envelopes are held, not executed.</p>";
    var st = String(session.display_status || "").toUpperCase();
    var sessRem = session.expires_at && (st === "RUNNING" || st === "PAUSED" || st === "STARTING")
      ? "<dt>Session remaining</dt><dd data-countdown=\"session\">" + S.formatCountdown(session.expires_at) + "</dd>"
      : "";
    return '<dl class="hf-auth-card">' + sessRem +
      "<dt>Remaining</dt><dd data-countdown=\"submission_grant\">" + (g.active ? S.formatCountdown(g.expires_at) : "—") + "</dd>" +
      "<dt>Expires (local)</dt><dd>" + (g.active ? esc(S.formatLocal(g.expires_at)) : when(g.expires_at)) + "</dd>" +
      "<dt>Authorized operations</dt><dd>" + esc((g.operations || []).join(", ") || "Not recorded") + "</dd>" +
      "<dt>Recipients</dt><dd>" + esc((g.assignees || []).join(", ") || "Not recorded") + "</dd>" +
      "<dt>Max open assignments</dt><dd>" + text(g.max_open) + "</dd>" +
      "<dt>Open executable now</dt><dd>" + esc(String(openCount)) + "</dd>" +
      "</dl><p class=\"hf-note\">" + ((session.running_work || []).length ? "Running: " + esc(session.running_work.join(", ")) : "No assignment is running.") + "</p>";
  }

  function grantConfigureForm(kind) {
    if (kind === "submission") {
      var ops = GRANT_OPS.map(function (op) {
        var on = op === "read_only" || op === "question" || op === "review" || op === "heartbeat";
        return '<label><input type="checkbox" name="sub-op" value="' + op + '"' + (on ? " checked" : "") + "> " + op + "</label>";
      }).join("");
      var ag = GRANT_ASSIGNEES.map(function (a) {
        return '<label><input type="checkbox" name="sub-assignee" value="' + a + '" checked> ' + a + "</label>";
      }).join("");
      return '<details class="hf-grant-config"><summary>Configure grant</summary>' +
        '<div class="hf-check-row">' + ops + "</div>" +
        "<p>Recipients</p><div class=\"hf-check-row\">" + ag + "</div>" +
        '<label>Duration (seconds, 60–86400) <input id="sub-duration" type="number" min="60" max="86400" value="3600"></label>' +
        '<label>Max open (1–10) <input id="sub-max-open" type="number" min="1" max="10" value="2"></label>' +
        '<button type="button" id="btn-grant-custom" class="hf-btn hf-btn--grant">Issue configured grant</button></details>';
    }
    var scopes = DEV_SCOPES.map(function (sc) {
      return '<label><input type="radio" name="dev-scope" value="' + sc + '"' + (sc === "scratch" ? " checked" : "") + "> " + sc + "</label>";
    }).join("");
    return '<details class="hf-grant-config"><summary>Configure development grant</summary>' +
      '<div class="hf-check-row">' + scopes + "</div>" +
      '<p class="hf-note">Assignees must match scope (scratch → cursor, workstream → claude).</p>' +
      '<label>Duration (seconds, 60–14400) <input id="dev-duration" type="number" min="60" max="14400" value="3600"></label>' +
      '<label>Max open (1–3) <input id="dev-max-open" type="number" min="1" max="3" value="1"></label>' +
      '<button type="button" id="btn-dev-grant-custom" class="hf-btn hf-btn--grant">Issue configured development grant</button></details>';
  }

  function grantPanel(session, openCount) {
    var g = session.submission_grant || {};
    var gs = S.grantState(g);
    return '<section id="fc-sub-grant" class="hf-panel"><div class="hf-section-head"><h2>ChatGPT submission authorization</h2>' +
      S.pill(gs.label, gs.tone, gs.icon) + "</div>" +
      '<p class="hf-note">Dropbox access alone does not authorize work. ' + esc(session.pause_stop_note || "") + "</p>" +
      grantAuthCard(g, session, openCount) +
      '<div class="hf-actions">' +
      '<button type="button" id="btn-grant" class="hf-btn hf-btn--grant">Grant 1 hour (default operations)</button>' +
      '<button type="button" id="btn-revoke" class="hf-btn hf-btn--revoke"' + (g.active ? "" : " disabled") + ">Revoke</button></div>" +
      grantConfigureForm("submission") +
      '<p id="grant-result" class="hf-note"></p></section>';
  }

  function devGrantCard(g, openCount) {
    g = g || {};
    var rec = g.never_authorizes || [];
    return '<dl class="hf-auth-card">' +
      "<dt>Duration issued</dt><dd>" + (g.granted_at && g.expires_at ? "See expiry below" : "Not granted") + "</dd>" +
      "<dt>Remaining</dt><dd data-countdown=\"development_grant\">" + (g.active ? S.formatCountdown(g.expires_at) : "—") + "</dd>" +
      "<dt>Expires (local)</dt><dd>" + (g.expires_at ? esc(S.formatLocal(g.expires_at)) : "Not recorded") + "</dd>" +
      "<dt>Authorized agents</dt><dd>" + esc((g.assignees || []).join(", ") || "Not recorded") + "</dd>" +
      "<dt>Authorized scopes</dt><dd>" + esc((g.scopes || []).join(", ") || "Not recorded") + "</dd>" +
      "<dt>Max open assignments</dt><dd>" + text(g.max_open) + "</dd>" +
      "<dt>Current open executable</dt><dd>" + esc(String(openCount)) + "</dd>" +
      "<dt>Never authorizes</dt><dd>" + esc(rec.join("; ") || "Production deployment, restarts, destructive ops") + "</dd>" +
      "</dl>";
  }

  function devGrantPanel(session, openCount) {
    var g = session.development_grant || {};
    var gs = S.grantState(g);
    return '<section id="fc-dev-grant" class="hf-panel"><div class="hf-section-head"><h2>ChatGPT development authorization</h2>' +
      S.pill(gs.label, gs.tone, gs.icon) + "</div>" +
      "<p class=\"hf-note\">Narrow development assignments only. Requires ACTIVE operational mode. Never authorizes production deployment, restarts, termination, destructive operations, or manufacturing release.</p>" +
      devGrantCard(g, openCount) +
      '<div class="hf-actions">' +
      '<button type="button" id="btn-dev-grant" class="hf-btn hf-btn--grant">Quick grant: 1 hour scratch</button>' +
      '<button type="button" id="btn-dev-revoke" class="hf-btn hf-btn--revoke"' + (g.active ? "" : " disabled") + ">Revoke</button></div>" +
      grantConfigureForm("development") +
      '<p id="dev-grant-result" class="hf-note"></p></section>';
  }

  function bindGrant() {
    function postGrant(url, body, noteId) {
      HoodooShell.send(url, { method: "POST", body: JSON.stringify(body) }).then(function (result) {
        var note = document.getElementById(noteId);
        if (note) note.textContent = result.ok ? "Updated." : HoodooShell.detail(result.body);
        if (result.ok) load();
      });
    }
    var devQuick = document.getElementById("btn-dev-grant");
    if (devQuick) devQuick.addEventListener("click", function () { postGrant("/api/v1/forge/command/bridge/development-grant", {}, "dev-grant-result"); });
    var devRevoke = document.getElementById("btn-dev-revoke");
    if (devRevoke) devRevoke.addEventListener("click", function () { postGrant("/api/v1/forge/command/bridge/development-grant/revoke", {}, "dev-grant-result"); });
    var subQuick = document.getElementById("btn-grant");
    if (subQuick) subQuick.addEventListener("click", function () { postGrant("/api/v1/forge/command/bridge/submission-grant", {}, "grant-result"); });
    var subRevoke = document.getElementById("btn-revoke");
    if (subRevoke) subRevoke.addEventListener("click", function () { postGrant("/api/v1/forge/command/bridge/submission-grant/revoke", {}, "grant-result"); });
    var subCustom = document.getElementById("btn-grant-custom");
    if (subCustom) subCustom.addEventListener("click", function () {
      var ops = [].map.call(document.querySelectorAll('input[name="sub-op"]:checked'), function (el) { return el.value; });
      var assignees = [].map.call(document.querySelectorAll('input[name="sub-assignee"]:checked'), function (el) { return el.value; });
      var duration = Number(document.getElementById("sub-duration").value || 3600);
      var maxOpen = Number(document.getElementById("sub-max-open").value || 2);
      postGrant("/api/v1/forge/command/bridge/submission-grant", { operations: ops, assignees: assignees, duration_s: duration, max_open: maxOpen }, "grant-result");
    });
    var devCustom = document.getElementById("btn-dev-grant-custom");
    if (devCustom) devCustom.addEventListener("click", function () {
      var scopeEl = document.querySelector('input[name="dev-scope"]:checked');
      var scope = scopeEl ? scopeEl.value : "scratch";
      var duration = Number(document.getElementById("dev-duration").value || 3600);
      var maxOpen = Number(document.getElementById("dev-max-open").value || 1);
      postGrant("/api/v1/forge/command/bridge/development-grant", { scopes: [scope], duration_s: duration, max_open: maxOpen }, "dev-grant-result");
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

  function aiBudgetLabel(budget) {
    budget = budget || {};
    var rep = budget.reporting || {};
    if (!budget.cost_available && rep.state === "unavailable") return "Cost data unavailable";
    if (rep.state === "partial_unavailable") return (budget.spent_display || budget.spent_usd || "?") + " measured (partial)";
    if (budget.spent_display == null && budget.spent_usd == null) return "Not reported";
    return (budget.spent_display || budget.spent_usd) + " / " + (budget.monthly_budget_usd || "?");
  }

  function supervisionCheckinPanel(data) {
    var sup = data.supervision || {};
    var checkin = sup.last_chatgpt_supervisory_checkin;
    var review = (sup.assignments_awaiting_review || []).length;
    var hist = (sup.assignments_awaiting_review_historical || []).length;
    var body;
    if (checkin && checkin.at) {
      body = "<p><strong>Last ChatGPT supervisory check-in:</strong> " + when(checkin.at) +
        (checkin.checkin_id ? " · " + esc(checkin.checkin_id) : "") +
        (checkin.note ? "<br><span class=\"hf-muted\">" + esc(checkin.note) + "</span>" : "") + "</p>";
    } else {
      body = '<p class="hf-muted">No ChatGPT supervisory check-in recorded yet (submit forge.command.supervision_checkin.v1 to Inbox).</p>';
    }
    body += "<p>Actionable reviews: <strong>" + review + "</strong> · Historical acceptance tests (preserved): <strong>" + hist + "</strong></p>";
    if (sup.chatgpt_supervision_due) {
      body += '<p class="hf-note">ChatGPT status poll is due.</p>';
    }
    return '<section class="hf-panel hf-supervision"><h2>Supervision</h2>' + body + "</section>";
  }

  function activeWorkStrip(data) {
    var session = data.session || {};
    var devs = (session.developers || data.participants || []);
    var lines = devs.filter(function (d) { return !d.standby && d.id !== "codex"; }).map(function (d) {
      var pres = d.presence || "unknown";
      var prog = d.progress || d.activity || "—";
      return "<li><strong>" + esc(d.id) + "</strong> · " + esc(pres) + " · " + esc(String(prog).slice(0, 80)) + "</li>";
    }).join("") || '<li class="hf-muted">No agent status.</li>';
    var running = (session.running_work || []).length ? session.running_work.join(", ") : "none";
    return '<section class="hf-panel hf-active-work"><h2>Active work</h2><p class="hf-note">Running: ' + esc(running) + "</p><ul>" + lines + "</ul></section>";
  }

  function developmentRoadmapPanel(data) {
    var block = data.development_roadmap || {};
    if (block.state === "unavailable" || !(block.items || []).length) {
      return '<section class="hf-panel hf-roadmap"><h2>Development roadmap</h2><p class="hf-muted">Roadmap not loaded.</p></section>';
    }
    var items = (block.items || []).slice(0, 8).map(function (item) {
      var st = esc(item.status || "unknown");
      var pri = esc(item.priority || "");
      return "<li><strong>" + esc(item.title || item.id) + "</strong> · " + st + (pri ? " · " + pri : "") +
        (item.blocked ? " · blocked" : "") + (item.agent ? " · " + esc(item.agent) : "") + "</li>";
    }).join("");
    if (!items) {
      items = "<li class=\"hf-muted\">Roadmap not loaded.</li>";
    }
    var head = block.overall_priority ? "<p class=\"hf-note\">" + esc(block.overall_priority) + "</p>" : "";
    return '<section class="hf-panel hf-roadmap"><h2>Development roadmap</h2>' + head + "<ul>" + items + "</ul></section>";
  }

  function notificationsPanel(data) {
    var block = data.notifications || {};
    var items = (block.items || []).slice(0, 10).map(function (item) {
      var tone = item.tone || "gray";
      return '<li class="hf-notify hf-notify--' + esc(tone) + '">' + esc(item.message || item.code) + (item.assignment ? " · " + esc(item.assignment) : "") + "</li>";
    }).join("") || '<li class="hf-muted">No notifications.</li>';
    return '<section class="hf-panel hf-notifications"><h2>Notifications</h2><ul class="hf-notify-list">' + items + "</ul></section>";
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
    var openExec = counts.active != null ? counts.active : 0;
    main.innerHTML = nav() + '<header class="hf-head"><h1>Command Center</h1><p class="hf-note">Operational status, session, grants, and inventory at a glance. <span id="fc-stale-note" class="hf-muted">Loading live timers…</span></p></header>' +
      safeSection("Active work", function () { return activeWorkStrip(data); }) +
      safeSection("Command readiness", function () { return readinessPanel(data); }) +
      safeSection("Notifications", function () { return notificationsPanel(data); }) +
      safeSection("Supervision", function () { return supervisionCheckinPanel(data); }) +
      safeSection("Operational mode", function () { return operationalModePanel(op, session); }) +
      safeSection("Development roadmap", function () { return developmentRoadmapPanel(data); }) +
      '<div class="hf-cards">' +
      inventoryCards(data) +
      card("Operational mode", esc(op.mode || "STANDBY")) +
      card("Session", esc(session.display_status || session.mode || "stopped")) +
      card("Dispatch", session.dispatch_allowed ? "Allowed" : "Not allowed") +
      card("Automated communication", session.automated_communication ? "On" : "Off") +
      card("Development queue", data.development_queue && data.development_queue.counts ? ("queued " + data.development_queue.counts.queued + " · active " + data.development_queue.counts.active) : "Not reported") +
      card("Pending owner actions", owner.state === "reported" ? String(owner.open_count) : "Not reported") +
      card("VPS disk", (data.storage && data.storage.used_percent != null) ? (data.storage.used_percent + "% · " + (data.storage.alert_level || "normal")) : "Not collected") +
      card("Backup", (data.backup && data.backup.last_success_at) ? when(data.backup.last_success_at) : ((data.backup && data.backup.deploy_verified_artifacts) ? (data.backup.deploy_verified_artifacts + " deploy artifacts") : "Not reported")) +
      card("AI budget", esc(aiBudgetLabel(data.ai_budget))) +
      "</div>" +
      '<div class="hf-mobile-bar hf-command-mobile" aria-label="Mobile controls"><button type="button" id="btn-mobile-ack" class="hf-btn hf-btn--check">Ack mode</button><button type="button" id="btn-mobile-check" class="hf-btn hf-btn--check">Check now</button></div>' +
      controls(session) +
      grantPanel(session, openExec) +
      devGrantPanel(session, openExec) +
      '<div class="hf-split"><section class="hf-panel"><h2>Recent communication</h2><ul>' + events + "</ul></section>" +
      '<section class="hf-panel"><h2>Recent assignments</h2><ul>' + recentTasks + "</ul></section></div>" +
      '<section class="hf-panel"><h2>Agent heartbeats</h2>' + hearts(data.participants) + "</section>" +
      '<section class="hf-panel"><h2>Current development priorities</h2><p>Phase ' + text(data.phase) + " · Milestone " + text(data.milestone) + "</p>" + plan + "</section>";
    bindControls();
    bindGrant();
    bindOperationalMode();
    startCommandLivePoll();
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

  function card(label, value, sub) {
    return '<section class="hf-card"><h2>' + esc(label) + '</h2><p class="hf-stat">' + value + "</p>" +
      (sub ? '<p class="hf-stat-sub">' + sub + "</p>" : "") + "</section>";
  }

  function inventoryCards(data) {
    var inv = data.inventory || {};
    var counts = data.assignments || {};
    return card("Physical computers", String(inv.physical_computers != null ? inv.physical_computers : "Not reported"), "Registered hardware count") +
      card("Physical online", String(inv.physical_computers_online != null ? inv.physical_computers_online : "Not reported"), "Not separate per credential") +
      card("Agent identities", String(inv.agent_identities != null ? inv.agent_identities : "Not reported")) +
      card("Active credentials", String(inv.active_credentials != null ? inv.active_credentials : "Not reported")) +
      card("Connected AI participants", String(inv.connected_ai_participants != null ? inv.connected_ai_participants : data.enabled_participants)) +
      card("Executable open assignments", String(counts.active != null ? counts.active : "0"), "Excludes historical keys") +
      card("Dispatchable open", String(counts.dispatchable_open != null ? counts.dispatchable_open : "Not reported")) +
      card("Historical open (not executable)", String(counts.historical_open != null ? counts.historical_open : "0"), counts.note || "") +
      card("Completed assignments", String(counts.completed != null ? counts.completed : "0"));
  }

  function startCommandLivePoll() {
    if (!S || page !== "command") return;
    if (livePoll) S.stopLivePoll();
    S.startLivePoll(function () {
      return HoodooShell.api("/api/v1/forge/command/overview");
    }, function (data) {
      S.updateLiveCountdowns(data);
      var stale = document.getElementById("fc-stale-note");
      if (stale) stale.textContent = "Live · updated " + new Date().toLocaleTimeString();
      var meta = document.getElementById("fc-session-meta");
      if (meta && data.session) {
        var session = data.session;
        var bridge = S.bridgeOnline(session);
        var dispatch = session.dispatch_allowed ? S.pill("Dispatch allowed", "green", "✓") : S.pill("Dispatch blocked", "red", "✕");
        meta.innerHTML = esc(sessionDuration(session)) + ' · <span id="fc-bridge-pill">' +
          S.pill(bridge ? "Bridge online" : "Bridge stale / offline", bridge ? "green" : "amber", bridge ? "✓" : "!") +
          "</span> · " + dispatch;
      }
    });
  }

  function hearts(rows) {
    return (rows || []).map(function (row) {
      var beat = row.telemetry === "unavailable" ? "Heartbeat unavailable" : "Last heartbeat " + when(row.last_heartbeat);
      var pres = row.presence ? " · presence " + row.presence : "";
      return "<p>" + esc(row.id) + pres + " · " + esc(row.communication) + " communication · " + beat + (row.standby ? " · standby" : "") + "</p>";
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

  var TASK_FILTERS = [
    ["all", "All"],
    ["active", "Active"],
    ["awaiting_review", "Awaiting Review"],
    ["accepted", "Accepted"],
    ["completed", "Completed"],
    ["failed", "Failed"],
    ["blocked", "Blocked"],
    ["historical", "Historical"]
  ];

  function lifecyclePill(row) {
    var life = String(row.lifecycle_state || "QUEUED").toUpperCase();
    var tone = "gray";
    if (life === "FAILED" || row.execution_failed) tone = "red";
    else if (life === "RUNNING" || life === "DISPATCHED" || life === "RETRY_PENDING") tone = "blue";
    else if (life === "AWAITING_REVIEW" || life === "ACCEPTED") tone = "amber";
    else if (life === "COMPLETED") tone = "green";
    else if (life === "ACCEPTED") tone = "green";
    else if (life === "BLOCKED") tone = "red";
    return window.HoodooFcStatus ? HoodooFcStatus.pill(life.replace(/_/g, " "), tone) : esc(life);
  }

  function taskRetryButton(row) {
    if (!row.retry_eligible) return "";
    return '<button type="button" class="hf-btn hf-btn--check" data-retry="' + esc(row.key) + '">Retry</button>';
  }

  function taskBlockers(row) {
    var list = row.authorization_blockers || [];
    if (!list.length) return "";
    return '<p class="hf-task-blockers">' + list.map(function (b) { return esc(String(b).replace(/^grant_blocked:|^runner_blocked:/, "")); }).join(" · ") + "</p>";
  }

  function bindTaskActions(root) {
    root.querySelectorAll("[data-retry]").forEach(function (button) {
      button.addEventListener("click", function () {
        var target = root.querySelector("#task-result") || document.getElementById("task-result");
        HoodooShell.send("/api/v1/forge/command/assignments/" + encodeURIComponent(button.getAttribute("data-retry")) + "/retry", { method: "POST", body: "{}" }).then(function (result) {
          if (target) target.textContent = result.ok ? "Retry queued for automated execution." : HoodooShell.detail(result.body);
          if (result.ok) load();
        });
      });
    });
    root.querySelectorAll("[data-close]").forEach(function (button) {
      button.addEventListener("click", function () {
        var target = root.querySelector("#task-result") || document.getElementById("task-result");
        HoodooShell.send("/api/v1/forge/command/assignments/" + encodeURIComponent(button.getAttribute("data-close")) + "/close").then(function (result) {
          if (target) target.textContent = result.ok ? "Closed without execution." : HoodooShell.detail(result.body);
          if (result.ok) load();
        });
      });
    });
  }

  function tasks(payload) {
    var rows = payload.assignments || payload || [];
    var counts = payload.filter_counts || {};
    var filter = params().get("filter") || "all";
    var visible = rows.filter(function (row) {
      var buckets = row.filter_buckets || [];
      if (filter === "all") return true;
      return buckets.indexOf(filter) >= 0;
    });
    var body = visible.map(function (row) {
      var title = text(row.title || row.key);
      var idLink = '<a class="hf-task-id" href="/forge/command/tasks/' + encodeURIComponent(row.key) + '">' + esc(row.key) + "</a>";
      var close = row.historical && row.status === "open" ? '<button type="button" class="hf-btn" data-close="' + esc(row.key) + '">Close</button>' : "";
      var retry = taskRetryButton(row);
      var retryMeta = row.retries_remaining != null ? ("Retries left: " + row.retries_remaining) : "";
      if (!row.retry_eligible && (row.execution_failed || row.status === "failed") && retryMeta) {
        retryMeta += row.authorization_blockers && row.authorization_blockers.length ? " · Not eligible" : "";
      }
      var exec = row.last_execution ? (esc(row.last_execution.profile_key || row.last_execution.profile || "") + " · exit " + esc(row.last_execution.exit_code)) : "Not recorded";
      return "<tr><td>" + idLink + "</td><td>" + title + "</td><td>" + text(row.participant) + "</td><td>" + lifecyclePill(row) + "</td><td>" + exec + "</td><td>" + when(row.updated_at) + "</td><td>" + esc(retryMeta) + taskBlockers(row) + "</td><td class=\"hf-task-actions\">" + retry + close + "</td></tr>";
    }).join("") || '<tr><td colspan="8">No assignments match this filter.</td></tr>';
    var filters = '<nav class="hf-task-filters" aria-label="Assignment filters">' + TASK_FILTERS.map(function (pair) {
      var key = pair[0];
      var label = pair[1];
      var n = counts[key] != null ? counts[key] : 0;
      return '<a class="hf-task-filter' + (filter === key ? " is-active" : "") + '" href="?filter=' + key + '"><span>' + label + '</span><span class="hf-task-filter-count">' + n + "</span></a>";
    }).join("") + "</nav>";
    main.className = "hf-main hf-command hf-command-tasks";
    main.innerHTML = nav() + '<header class="hf-head"><h1>Tasks</h1><p class="hf-note">Assignments sorted by most recently updated. Use filters to find failed work and authorized retries. Identifiers link to detail.</p></header>' +
      filters +
      '<div class="hf-table-wrap hf-task-table" role="region" aria-label="Assignments" tabindex="0"><table class="hf-table"><thead><tr><th>Identifier</th><th>Title</th><th>Participant</th><th>Lifecycle</th><th>Last execution</th><th>Updated</th><th>Retry</th><th>Actions</th></tr></thead><tbody>' + body + "</tbody></table></div>" +
      '<div class="hf-task-cards" aria-label="Assignments (mobile)"></div><p id="task-result" class="hf-note"></p>';
    var cards = main.querySelector(".hf-task-cards");
    cards.innerHTML = visible.map(function (row) {
      return '<article class="hf-task-card"><h2><a href="/forge/command/tasks/' + encodeURIComponent(row.key) + '">' + text(row.title || row.key) + "</a></h2><p>" + esc(row.key) + "</p><p>" + lifecyclePill(row) + "</p><p>Updated " + when(row.updated_at) + '</p><div class="hf-task-actions">' + taskRetryButton(row) + "</div></article>";
    }).join("") || "<p>No assignments match this filter.</p>";
    bindTaskActions(main);
  }

  function taskDetail(row) {
    var attempts = (row.execution_attempts || []).map(function (a, i) {
      return "<li>#" + (i + 1) + " " + esc(a.attempt_id || "") + " · " + esc(a.stage || "") + " · exit " + esc(a.exit_code) + " · " + when(a.at) + "</li>";
    }).join("") || "<li>No execution attempts recorded.</li>";
    main.className = "hf-main hf-command hf-command-task-detail";
    main.innerHTML = nav() +
      '<header class="hf-head"><p><a href="/forge/command/tasks?filter=failed">← Tasks</a></p><h1>' + text(row.title || row.key) + "</h1><p class=\"hf-note\">" + esc(row.key) + " · " + text(row.participant) + "</p></header>" +
      '<section class="hf-panel"><h2>Status</h2><p>' + lifecyclePill(row) + "</p><p>API status " + esc(row.status) + (row.execution_failed ? " · execution failed" : "") + "</p><p>Bridge stage " + text(row.bridge_stage) + "</p><p>Retries remaining " + esc(row.retries_remaining != null ? row.retries_remaining : "Not recorded") + "</p>" + taskBlockers(row) + "</section>" +
      '<section class="hf-panel"><h2>Assignment</h2><p>' + text(row.assignment_text || row.assignment) + "</p></section>" +
      '<section class="hf-panel"><h2>Result</h2><pre class="hf-pre">' + text(row.result) + "</pre></section>" +
      '<section class="hf-panel"><h2>Execution attempts</h2><ul>' + attempts + "</ul></section>" +
      '<div class="hf-actions hf-task-actions">' + taskRetryButton(row) + "</div><p id=\"task-result\" class=\"hf-note\"></p>";
    bindTaskActions(main);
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

  function renderOverview(data) {
    try {
      if (page === "command-agents") agents(data);
      else if (page === "command-computers") computers(data);
      else if (page === "command-approvals") approvals(data);
      else center(data);
    } catch (err) {
      fail("Command Center could not render. Try refreshing; if this persists, report the browser console error.");
    }
  }

  function load() {
    if (page === "command-computers") {
      HoodooInfra.mount(main, nav());
      main.className = "hf-main hf-command";
      return;
    }
    if (page === "command-tasks") {
      apiWithTimeout("/api/v1/forge/command/assignments?view=all").then(tasks).catch(function (err) {
        fail(err && err.name === "AbortError" ? "Assignments request timed out." : "Assignments could not be loaded.");
      });
      return;
    }
    if (page === "command-task-detail") {
      var key = path.split("/").pop();
      apiWithTimeout("/api/v1/forge/command/assignments/" + encodeURIComponent(key)).then(taskDetail).catch(function (err) {
        fail(err && err.name === "AbortError" ? "Assignment request timed out." : "Assignment could not be loaded.");
      });
      return;
    }
    if (page === "command-activity") {
      var query = params();
      var search = new URLSearchParams();
      ["participant", "computer", "event_type", "day", "page"].forEach(function (key) {
        if (query.get(key)) search.set(key, query.get(key));
      });
      apiWithTimeout("/api/v1/forge/command/activity?" + search.toString()).then(activity).catch(function (err) {
        fail(err && err.name === "AbortError" ? "Activity request timed out." : "Activity could not be loaded.");
      });
      return;
    }
    apiWithTimeout("/api/v1/forge/command/overview").then(renderOverview).catch(function (err) {
      fail(err && err.name === "AbortError" ? "Command records timed out. The server may be busy — try again." : "Command records could not be loaded.");
    });
  }

  load();
})();
