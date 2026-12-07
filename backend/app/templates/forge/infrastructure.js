(function () {
  var esc = HoodooShell.esc;
  var STATE_CLASS = { online: "ok", restarting: "warn", stale: "warn", offline: "bad", unverified: "warn", unregistered: "na", healthy: "ok", degraded: "warn", silent: "bad", not_installed: "na", reported: "ok", partial: "warn", not_reported: "na", unsupported: "na" };
  var STATE_LABEL = { online: "Online", offline: "Offline", stale: "Stale", unregistered: "Unregistered", unverified: "Unverified", restarting: "Restarting", healthy: "Healthy", degraded: "Degraded", silent: "Silent", not_installed: "Not installed", not_reported: "Not reported", reported: "Reported", partial: "Partial", unsupported: "Unsupported" };
  var timer = null;

  function chip(state, label) {
    return '<span class="chip ' + (STATE_CLASS[state] || "na") + '">' + esc(label || STATE_LABEL[state] || state || "Not reported") + "</span>";
  }

  function when(stamp) {
    if (!stamp || !stamp.local) return "Not recorded";
    return '<time title="' + esc(stamp.utc) + ' UTC">' + esc(stamp.local) + "</time>";
  }

  function ago(seconds) {
    if (seconds == null) return "never";
    if (seconds < 90) return seconds + "s ago";
    if (seconds < 5400) return Math.round(seconds / 60) + "m ago";
    if (seconds < 172800) return Math.round(seconds / 3600) + "h ago";
    return Math.round(seconds / 86400) + "d ago";
  }

  function span(seconds) {
    if (seconds == null) return "Not reported";
    var d = Math.floor(seconds / 86400), h = Math.floor((seconds % 86400) / 3600), m = Math.floor((seconds % 3600) / 60);
    return (d ? d + "d " : "") + (d || h ? h + "h " : "") + m + "m";
  }

  function bytes(value) {
    if (value == null) return "";
    var units = ["B", "KB", "MB", "GB", "TB"], i = 0, n = value;
    while (n >= 1024 && i < units.length - 1) { n /= 1024; i += 1; }
    return n.toFixed(n >= 100 || i === 0 ? 0 : 1) + " " + units[i];
  }

  function meter(label, metric, detail, current) {
    if (!metric || metric.state !== "reported" || metric.percent == null) {
      return '<div class="inf-meter na"><span>' + esc(label) + '</span><em>' + (metric && metric.state === "unsupported" ? "Unsupported" : "Not reported") + "</em></div>";
    }
    var tone = metric.percent >= 90 ? "bad" : metric.percent >= 75 ? "warn" : "ok";
    return '<div class="inf-meter' + (current ? "" : " old") + '"><span>' + esc(label) + '</span><div class="inf-bar ' + tone + '" role="img" aria-label="' + esc(label) + " " + metric.percent + ' percent"><i style="width:' + metric.percent + '%"></i></div><b>' + metric.percent + "%</b>" + (detail ? "<small>" + esc(detail) + "</small>" : "") + "</div>";
  }

  function hardware(hw, full) {
    if (hw.state === "not_reported" && !full) {
      return '<div class="inf-meter na"><span>CPU · Memory · Disk</span><em>Not reported by this monitor</em></div>';
    }
    var out = meter("CPU", hw.cpu, hw.cpu.cores ? hw.cpu.cores + " cores" : "", hw.current);
    var mem = hw.memory;
    out += meter("Memory", mem, mem.used_bytes != null ? bytes(mem.used_bytes) + " of " + bytes(mem.total_bytes) : "", hw.current);
    if (hw.disks.state === "reported") {
      (full ? hw.disks.items : hw.disks.items.slice(0, 1)).forEach(function (d) {
        out += meter("Disk " + d.mount, { state: "reported", percent: d.percent }, bytes(d.used_bytes) + " of " + bytes(d.total_bytes), hw.current);
      });
    } else {
      out += meter("Disk", null, "", true);
    }
    if (full || (hw.gpu.state === "reported")) {
      if (hw.gpu.state === "reported") {
        hw.gpu.items.forEach(function (g) { out += meter("GPU " + (g.name || ""), g.percent == null ? null : { state: "reported", percent: g.percent }, g.temperature_c != null ? g.temperature_c + " °C" : "", hw.current); });
      } else if (full) {
        out += meter("GPU", { state: hw.gpu.state }, "", true);
      }
    }
    if (hw.state !== "not_reported" && !hw.current) out += '<p class="inf-old">Last known values from ' + when(hw.as_of) + ". The computer is not currently reporting.</p>";
    return out;
  }

  function summaryCards(s) {
    var attention = s.offline + s.stale + s.unverified + s.unregistered + s.restarting;
    function card(label, value, tone, note) { return '<div class="hf-card"><h2>' + esc(label) + '</h2><div class="hf-metric ' + tone + '">' + esc(value) + "</div>" + (note ? '<p class="hf-note">' + esc(note) + "</p>" : "") + "</div>"; }
    return '<div class="inf-summary">' +
      card("Online", s.online + " / " + s.computers, s.online === s.computers ? "ok" : "warn", "Heartbeat within limit") +
      card("Need attention", String(attention), attention ? "warn" : "ok", s.offline + " offline · " + s.stale + " stale · " + s.unverified + " unverified · " + s.unregistered + " unregistered") +
      card("Warnings", String(s.warnings), s.warnings ? "warn" : "ok", "Current only; history is on each computer") +
      card("AI assignments", String(s.active_ai_assignments), "", "Open, Claude and Cursor") +
      card("Stale assignments", String(s.stale_assignments), s.stale_assignments ? "bad" : "ok", "No update for over 4 hours") +
      card("Hardware telemetry", s.with_hardware_telemetry + " / " + s.computers, s.with_hardware_telemetry === s.computers ? "ok" : "warn", "Computers reporting CPU, memory or disk") + "</div>";
  }

  function agentLines(c) {
    if (!c.ai_agents.length) return '<p class="inf-line"><span>AI agent</span><em>None assigned to this computer</em></p>';
    return c.ai_agents.map(function (a) {
      var current = a.current_assignment ? esc(a.current_assignment) : "no assignment";
      return '<p class="inf-line"><span>' + esc(a.id) + "</span><b>" + chip(a.presence === "online" ? "online" : a.presence === "offline" ? "offline" : "not_reported", a.presence === "online" ? "Active" : a.presence === "offline" ? "Not reporting" : "Not reported") + " " + current + "</b></p>";
    }).join("");
  }

  function thumb(c) {
    var s = c.latest_screenshot;
    if (!s) return '<div class="inf-thumb none">No screenshot stored</div>';
    return '<figure class="inf-thumb"><img alt="Latest screenshot, ' + esc(s.app || c.name) + '" data-shot="' + esc(s.url) + '" loading="lazy"><figcaption>' + when(s.captured_at) + " · " + c.screenshot_count + " stored</figcaption></figure>";
  }

  function computerCard(c) {
    var warn = c.warnings.count;
    return '<article class="hf-panel inf-card state-' + esc(c.state) + '"><header><div><h2><a href="/forge/command/computers/' + encodeURIComponent(c.name) + '">' + esc(c.name) + '</a></h2><p class="hf-note">' + esc(c.role) + " · " + esc(c.os) + "</p></div>" + chip(c.state) + "</header>" +
      '<p class="inf-reason">' + esc(c.connectivity.reason) + "</p>" +
      '<div class="inf-indicators"><p class="inf-line"><span>Computer</span><b>' + chip(c.state) + "</b></p>" +
      '<p class="inf-line"><span>Monitor</span><b>' + chip(c.monitoring.state) + "</b></p>" + agentLines(c) + "</div>" +
      '<div class="inf-hw">' + hardware(c.hardware, false) + "</div>" +
      '<p class="inf-line"><span>Last heartbeat</span><b>' + when(c.connectivity.last_heartbeat) + " <small>(" + ago(c.connectivity.age_seconds) + ")</small></b></p>" +
      '<p class="inf-line"><span>Uptime</span><b>' + (c.uptime.computer_seconds != null ? span(c.uptime.computer_seconds) : c.uptime.computer_seconds_last_known != null ? "Last known " + span(c.uptime.computer_seconds_last_known) : "Not reported") + "</b></p>" +
      '<p class="inf-line"><span>Warnings</span><b>' + chip(warn ? "degraded" : "healthy", warn + (warn === 1 ? " warning" : " warnings")) + "</b></p>" +
      thumb(c) +
      '<a class="hf-btn" href="/forge/command/computers/' + encodeURIComponent(c.name) + '">Details</a></article>';
  }

  function showShots(root) {
    root.querySelectorAll("img[data-shot]").forEach(function (image) {
      fetch(image.getAttribute("data-shot"), { credentials: "same-origin", headers: window.HoodooApi && HoodooApi.getToken ? { Authorization: "Bearer " + HoodooApi.getToken() } : {} })
        .then(function (response) { return response.ok ? response.blob() : null; })
        .then(function (blob) { if (blob) image.src = URL.createObjectURL(blob); });
    });
  }

  // ---- computer agent registration ---------------------------------------------------------------

  var INSTALL = {
    "HOODOO-NORTH": { agent: "forge-agent-hoodoo-north-telemetry", name: "HOODOO-NORTH telemetry", launcher: "Install Forge Telemetry - HOODOO-NORTH.cmd", token: "hoodoo-north.token" },
    "HOODOO-BASE": { agent: "forge-agent-hoodoo-base", name: "HOODOO-BASE", launcher: "Install Forge Telemetry - HOODOO-BASE.cmd", token: "hoodoo-base.token" },
    "HOODOO-LAPTOP": { agent: "forge-agent-hoodoo-laptop", name: "HOODOO-LAPTOP", launcher: "Install Forge Telemetry - HOODOO-LAPTOP.cmd", token: "hoodoo-laptop.token" },
    "HOODOO-FORGE": { agent: "forge-agent-hoodoo-forge", name: "HOODOO-FORGE", launcher: "Install Forge Telemetry - HOODOO-FORGE.cmd", token: "hoodoo-forge.token" }
  };
  var DROPBOX_DIR = "/Hoodoo Forge/Modules/Forge Monitor/windows-telemetry/";

  function instructions(computer) {
    var i = INSTALL[computer];
    if (!i) return '<p class="hf-note">Install the collector for this computer with its own credential. The existing Forge Monitor credential is not reused.</p>';
    return "<ol><li>Generate the credential below (shown once; copy it).</li>" +
      "<li>On <strong>" + esc(computer) + "</strong> open the Dropbox folder <code>" + esc(DROPBOX_DIR) + "</code>.</li>" +
      "<li>Right-click <code>" + esc(i.launcher) + "</code> and choose <em>Run as administrator</em>.</li>" +
      "<li>Paste the credential at the hidden prompt. It is stored in <code>C:\\ProgramData\\Forge\\" + esc(i.token) + "</code> (SYSTEM and Administrators only).</li>" +
      "<li>Press <em>Verify connection</em> here. It turns Connected within about a minute.</li></ol>" +
      '<p class="hf-note">No restart and no application is stopped. Needs Python 3.9+ already on the computer.</p>';
  }

  function registrationPanel(data) {
    var byId = {};
    (data.registrations || []).forEach(function (r) { byId[r.agent_id] = r; });
    var rows = (data.expected_agents || []).map(function (e) {
      var r = byId[e.agent_id];
      var hint = INSTALL[e.computer] && INSTALL[e.computer].agent === e.agent_id ? INSTALL[e.computer] : null;
      var status = !r ? "not_registered" : r.status === "revoked" ? "revoked" : "active";
      var buttons = !r
        ? '<button type="button" data-act="register" data-agent="' + esc(e.agent_id) + '" data-name="' + esc(hint ? hint.name : e.computer) + '">Register computer agent</button>'
        : status === "revoked"
          ? '<button type="button" data-act="generate" data-agent="' + esc(e.agent_id) + '" data-name="' + esc(r.name) + '">Generate credential</button>'
          : '<button type="button" data-act="rotate" data-agent="' + esc(e.agent_id) + '">Rotate credential</button> <button type="button" data-act="revoke" data-agent="' + esc(e.agent_id) + '" data-existing="' + (hint ? "0" : "1") + '">Revoke credential</button>';
      return "<tr><td>" + esc(e.computer) + "</td><td><code>" + esc(e.agent_id) + "</code>" + (hint ? "" : ' <small>(existing Forge Monitor)</small>') + "</td><td>" + chip(status === "active" ? "healthy" : "not_reported", status.replace("_", " ")) + "</td><td>" + when(r && r.last_seen) + '</td><td class="inf-actions">' + buttons +
        ' <button type="button" data-act="verify" data-agent="' + esc(e.agent_id) + '"' + (r ? "" : " disabled") + ">Verify connection</button></td></tr>" +
        '<tr class="inf-reg-detail"><td colspan="5"><details><summary>Installation instructions</summary>' + instructions(e.computer) + '</details><div class="inf-reg-out" id="out-' + esc(e.agent_id) + '" aria-live="polite"></div></td></tr>';
    }).join("");
    return '<section class="hf-panel inf-register"><h2>Computer monitoring agents</h2><p class="hf-note">Register a computer agent, then generate, rotate or revoke its credential. A credential is shown once and never stored in readable form. Existing registrations and their history are never changed by these controls except by rotating or revoking the one you choose.</p>' +
      '<div class="hf-table-wrap"><table><thead><tr><th>Computer</th><th>Agent</th><th>Status</th><th>Last seen</th><th>Controls</th></tr></thead><tbody>' + rows + "</tbody></table></div></section>";
  }

  function bindRegistration(main, reload) {
    function out(agent) { return document.getElementById("out-" + agent); }
    function secretBox(target, result) {
      target.innerHTML = '<p><strong>Credential (shown once):</strong></p><input readonly class="inf-token" value="' + esc(result.token) + '" aria-label="New credential"> <button type="button" data-copy>Copy</button><p class="hf-note">Paste it into the installer on the computer. Leaving this page clears it.</p>';
      var copy = target.querySelector("[data-copy]");
      copy.addEventListener("click", function () {
        var box = target.querySelector("input"); box.select();
        (navigator.clipboard ? navigator.clipboard.writeText(box.value) : Promise.resolve(document.execCommand("copy"))).then(function () { copy.textContent = "Copied"; });
      });
    }
    main.querySelectorAll(".inf-register [data-act]").forEach(function (b) {
      b.addEventListener("click", function () {
        var act = b.getAttribute("data-act"), agent = b.getAttribute("data-agent"), target = out(agent);
        target.textContent = "Working…";
        var base = "/api/v1/forge/agents";
        var call;
        if (act === "register" || act === "generate") call = HoodooShell.send(base, { body: JSON.stringify({ agent_id: agent, name: b.getAttribute("data-name") }) });
        else if (act === "rotate") {
          if (!window.confirm("Rotate " + agent + "? The current credential stops working immediately.")) { target.textContent = ""; return; }
          call = HoodooShell.send(base + "/" + encodeURIComponent(agent) + "/rotate", {});
        } else if (act === "revoke") {
          if (!window.confirm("Revoke " + agent + (b.getAttribute("data-existing") === "1" ? " (an existing Forge Monitor registration)" : "") + "? It stops being accepted. History is kept.")) { target.textContent = ""; return; }
          call = HoodooShell.send(base + "/" + encodeURIComponent(agent) + "/revoke", {});
        } else call = HoodooShell.send(base + "/" + encodeURIComponent(agent) + "/verify", { method: "GET" });
        call.then(function (result) {
          if (!result.ok) { target.textContent = HoodooShell.detail(result.body); return; }
          if (result.body.token) { secretBox(target, result.body); reload(false); return; }
          if (act === "verify") { target.innerHTML = chip(result.body.state === "connected" ? "online" : result.body.state === "silent" ? "stale" : "not_reported", result.body.state.replace("_", " ")) + " " + esc(result.body.note) + (result.body.telemetry_in_heartbeat ? " Hardware telemetry is arriving." : "") + (result.body.last_seen_at ? " Last seen " + esc(result.body.last_seen_at) + " UTC." : ""); return; }
          target.textContent = "Done."; reload(true);
        });
      });
    });
  }

  function overview(main, nav, data) {
    var regs = data.registrations.map(function (r) {
      return "<tr><td>" + esc(r.name) + "</td><td>" + esc(r.agent_id) + "</td><td>" + chip(r.status === "active" ? "healthy" : "not_reported", r.status) + "</td><td>" + esc(r.computer || "—") + "</td><td>" + when(r.last_seen) + "</td><td>" + esc(r.reason || "") + "</td></tr>";
    }).join("");
    main.innerHTML = nav + '<header class="hf-head"><div><h1>Infrastructure</h1><p class="hf-note">All times America/Anchorage (UTC kept in records). Updated ' + when(data.generated_at) + '. Refreshes every 30 seconds. Missing telemetry is shown as Not reported, never as zero.</p></div><button type="button" id="inf-refresh">Refresh</button></header>' +
      summaryCards(data.summary) + '<div class="inf-computers">' + data.computers.map(computerCard).join("") + "</div>" +
      registrationPanel(data) +
      '<details class="hf-panel inf-regs"><summary>Agent registrations (' + data.registrations.length + ")</summary><div class=\"hf-table-wrap\"><table><thead><tr><th>Name</th><th>Agent</th><th>Status</th><th>Computer</th><th>Last seen</th><th>Note</th></tr></thead><tbody>" + regs + "</tbody></table></div><p class=\"hf-note\">Superseded registrations are kept for audit and are never deleted.</p></details>";
    showShots(main);
    bindRegistration(main, function (full) { if (full) mountOverview(main, nav); });
    var button = document.getElementById("inf-refresh");
    if (button) button.addEventListener("click", function () { mountOverview(main, nav); });
  }

  function mountOverview(main, nav) {
    HoodooShell.api("/api/v1/forge/infrastructure").then(function (data) { overview(main, nav, data); }).catch(function () {
      main.innerHTML = nav + '<p class="hf-error">Infrastructure status could not be loaded.</p>';
    });
  }

  // ---- detail page ----------------------------------------------------------------------------

  function eventRows(events) {
    if (!events.items.length) return '<p class="hf-empty">No events match.</p>';
    return '<ul class="inf-events">' + events.items.map(function (e) {
      return "<li" + (e.derived ? ' class="derived"' : "") + "><span>" + when(e.at) + "</span><b>" + esc(e.type) + "</b><span>" + esc(e.message) + '</span><small>' + esc(e.source) + "</small></li>";
    }).join("") + "</ul>";
  }

  function warnings(w) {
    var now = w.items.filter(function (i) { return i.scope === "current" && i.severity !== "info"; });
    var info = w.items.filter(function (i) { return i.severity === "info"; });
    var old = w.items.filter(function (i) { return i.scope === "historical"; });
    function li(i) { return '<li class="' + esc(i.severity) + '">' + chip(i.severity === "critical" ? "offline" : i.severity === "info" ? "not_reported" : "degraded", i.severity) + " " + esc(i.message) + (i.since && i.since.local ? " <small>since " + esc(i.since.local) + "</small>" : "") + "</li>"; }
    return (now.length ? "<ul class=\"inf-warn\">" + now.map(li).join("") + "</ul>" : '<p class="hf-empty">No current warnings.</p>') +
      (info.length ? "<p class=\"hf-note\">Notices</p><ul class=\"inf-warn\">" + info.map(li).join("") + "</ul>" : "") +
      (old.length ? "<details><summary>" + old.length + " historical, no longer current</summary><ul class=\"inf-warn old\">" + old.map(li).join("") + "</ul></details>" : "");
  }

  function layer(title, state, body) {
    return '<section class="hf-panel inf-layer"><h2>' + esc(title) + " " + chip(state) + "</h2>" + body + "</section>";
  }

  function detail(main, nav, name, payload, query) {
    var c = payload.computer;
    var apps = c.applications.items.length ? "<ul>" + c.applications.items.map(function (a) { return "<li>" + esc(a.name) + " " + chip(a.state === "running" ? "healthy" : a.state === "not running" ? "offline" : "not_reported", a.state) + " <small>" + esc(a.source) + "</small></li>"; }).join("") + "</ul>" : '<p class="hf-empty">No application status reported.</p>';
    var creds = (c.credentials || []).length ? "<ul>" + c.credentials.map(function (cr) {
      return "<li><code>" + esc(cr.agent_id) + "</code> · " + esc(cr.name) + " · " + (cr.revoked ? chip("offline", "revoked") : chip("healthy", "active")) + " · last " + when(cr.last_seen) + "</li>";
    }).join("") + "</ul>" : '<p class="hf-empty">No active credentials.</p>';
    var caps = (c.capabilities || []).length ? "<table><thead><tr><th>Capability</th><th>State</th><th>Detail</th></tr></thead><tbody>" + c.capabilities.map(function (cap) {
      return "<tr><td>" + esc(cap.id) + "</td><td>" + chip(cap.state === "verified" ? "healthy" : cap.state === "unavailable" ? "offline" : "stale", cap.state) + "</td><td>" + esc(cap.detail || "") + "</td></tr>";
    }).join("") + "</tbody></table>" : '<p class="hf-empty">No capability report.</p>';
    var ai = c.ai_agents.length ? c.ai_agents.map(function (a) {
      return "<p><b>" + esc(a.id) + "</b> " + chip(a.presence === "online" ? "online" : a.presence === "offline" ? "offline" : "not_reported", a.presence) + "</p><p class=\"hf-note\">Activity: " + esc(a.activity || "not reported") + " · Assignment: " + esc(a.current_assignment || "none") + " · Heartbeat " + when(a.last_heartbeat) + "</p><p class=\"hf-note\">Open: " + esc(a.open_assignments.join(", ") || "none") + (a.stale_assignments.length ? " · Stale: " + esc(a.stale_assignments.join(", ")) : "") + "</p><p class=\"hf-note\">" + esc(a.source) + "</p>";
    }).join("") : '<p class="hf-empty">No AI agent is assigned to this computer.</p>';
    var up = c.uptime;
    var types = ['<option value="">All types</option>'].concat(c.event_types.map(function (t) { return '<option value="' + esc(t) + '"' + (query.event_type === t ? " selected" : "") + ">" + esc(t) + "</option>"; })).join("");
    var shots = c.screenshots.items.map(function (s) { return '<button type="button" class="inf-shot" data-full="' + esc(s.url) + '"><img alt="Screenshot ' + esc(s.app || s.kind) + '" data-shot="' + esc(s.url) + '" loading="lazy"><span>' + when(s.captured_at) + (s.current ? "" : " · historical") + "</span></button>"; }).join("");
    var shotPages = Math.ceil(c.screenshots.total / c.screenshots.page_size);
    var evPages = Math.max(1, Math.ceil(c.events.total / c.events.page_size));
    main.innerHTML = nav + '<p class="hf-crumb"><a href="/forge/command/computers">Infrastructure</a> / ' + esc(c.name) + "</p>" +
      '<header class="hf-head"><div><h1>' + esc(c.name) + " " + chip(c.state) + '</h1><p class="hf-note">' + esc(c.role) + " · " + esc(c.os) + " · " + esc(c.agent_id || "no agent registered") + ". Times America/Anchorage.</p><p>" + esc(c.connectivity.reason) + "</p></div></header>" +
      '<section class="hf-panel"><h2>Monitoring credentials on this computer</h2>' + creds + '<p class="hf-note">Multiple credentials may belong to one physical computer (for example monitor status vs host telemetry).</p></section>' +
      '<section class="hf-panel"><h2>Agent capabilities</h2><p class="hf-note">Computer online does not imply connector health. States: verified, unavailable, stale, unknown.</p>' + caps + "</section>" +
      '<div class="inf-layers">' +
      layer("Computer connectivity", c.state, "<p>Last heartbeat " + when(c.connectivity.last_heartbeat) + " (" + ago(c.connectivity.age_seconds) + "). Limit " + (c.connectivity.offline_after_seconds || "n/a") + "s.</p>") +
      layer("Monitoring service", c.monitoring.state, "<p>" + esc(c.monitoring.reason) + "</p><p class=\"hf-note\">Collector: " + esc(c.monitoring.collector.replace("_", " ")) + " · monitor uptime " + span(c.monitoring.monitor_uptime_seconds) + " · publishes every " + (c.monitoring.publish_every_seconds || "?") + "s</p>") +
      layer("Application status", c.applications.state, apps) +
      layer("AI agent activity", c.ai_agents.length ? "reported" : "not_reported", ai) + "</div>" +
      '<div class="inf-two"><section class="hf-panel"><h2>Hardware ' + chip(c.hardware.state) + "</h2>" + hardware(c.hardware, true) + "</section>" +
      '<section class="hf-panel"><h2>Uptime and restarts</h2><p class="inf-line"><span>Computer uptime</span><b>' + (up.computer_seconds != null ? span(up.computer_seconds) : up.computer_seconds_last_known != null ? "Last known " + span(up.computer_seconds_last_known) : "Not reported") + "</b></p>" +
      '<p class="inf-line"><span>Booted</span><b>' + when(up.boot_time) + "</b></p>" +
      '<p class="inf-line"><span>Last restart</span><b>' + (up.last_restart ? when(up.last_restart.at) + " · " + esc(up.last_restart.type.replace(/_/g, " ")) : "None recorded") + "</b></p>" +
      '<p class="inf-line"><span>Restarts, 7 days</span><b>' + (up.restarts_7d == null ? "Not reported" : up.restarts_7d) + "</b></p>" +
      '<p class="inf-line"><span>Unexpected shutdowns, 7 days</span><b>' + (up.unexpected_shutdowns_7d == null ? "Not reported" : up.unexpected_shutdowns_7d) + "</b></p>" +
      '<p class="inf-line"><span>Previous shutdown</span><b>' + esc(String(up.previous_shutdown).replace("_", " ")) + "</b></p></section></div>" +
      '<section class="hf-panel"><h2>Warnings ' + chip(c.warnings.count ? "degraded" : "healthy", c.warnings.count + " current") + "</h2>" + warnings(c.warnings) + "</section>" +
      '<section class="hf-panel"><h2>Screenshots (' + c.screenshots.total + ')</h2>' + (shots ? '<details class="inf-gallery"' + (query.shots ? " open" : "") + "><summary>Show gallery</summary><div class=\"inf-shots\">" + shots + "</div>" + (shotPages > 1 ? '<div class="inf-pager"><button type="button" data-shotpage="' + (c.screenshots.page - 1) + '"' + (c.screenshots.page <= 1 ? " disabled" : "") + '>Newer</button><span>Page ' + c.screenshots.page + " of " + shotPages + '</span><button type="button" data-shotpage="' + (c.screenshots.page + 1) + '"' + (c.screenshots.page >= shotPages ? " disabled" : "") + ">Older</button></div>" : "") + "</details>" : '<p class="hf-empty">No screenshots are stored for this computer.</p>') + "</section>" +
      '<section class="hf-panel"><h2>Event history (' + c.events.total + ')</h2><form class="hf-filters" id="inf-search"><label>Search<input name="q" type="search" value="' + esc(query.q || "") + '" placeholder="Message, type or source"></label><label>Type<select name="event_type">' + types + '</select></label><button type="submit" class="primary">Search</button></form>' + eventRows(c.events) +
      '<div class="inf-pager"><button type="button" data-evpage="' + (c.events.page - 1) + '"' + (c.events.page <= 1 ? " disabled" : "") + '>Newer</button><span>Page ' + c.events.page + " of " + evPages + '</span><button type="button" data-evpage="' + (c.events.page + 1) + '"' + (c.events.page >= evPages ? " disabled" : "") + ">Older</button></div></section>" +
      '<dialog id="inf-dialog"><img alt="Screenshot, enlarged"><form method="dialog"><button>Close</button></form></dialog>';
    showShots(main);
    function go(patch) { var q = Object.assign({}, query, patch); mountDetail(main, nav, name, q); }
    var form = document.getElementById("inf-search");
    form.addEventListener("submit", function (e) { e.preventDefault(); go({ q: form.q.value, event_type: form.event_type.value, page: 1 }); });
    main.querySelectorAll("[data-evpage]").forEach(function (b) { b.addEventListener("click", function () { go({ page: Number(b.getAttribute("data-evpage")) }); }); });
    main.querySelectorAll("[data-shotpage]").forEach(function (b) { b.addEventListener("click", function () { go({ shot_page: Number(b.getAttribute("data-shotpage")), shots: 1 }); }); });
    var dialog = document.getElementById("inf-dialog");
    main.querySelectorAll(".inf-shot").forEach(function (b) {
      b.addEventListener("click", function () {
        var img = dialog.querySelector("img"); var url = b.getAttribute("data-full");
        fetch(url, { credentials: "same-origin", headers: window.HoodooApi && HoodooApi.getToken ? { Authorization: "Bearer " + HoodooApi.getToken() } : {} }).then(function (r) { return r.ok ? r.blob() : null; }).then(function (blob) { if (blob) { img.src = URL.createObjectURL(blob); dialog.showModal(); } });
      });
    });
  }

  function mountDetail(main, nav, name, query) {
    var qs = new URLSearchParams();
    ["q", "event_type", "page", "shot_page"].forEach(function (k) { if (query[k]) qs.set(k, query[k]); });
    HoodooShell.api("/api/v1/forge/infrastructure/computers/" + encodeURIComponent(name) + "?" + qs.toString()).then(function (data) { detail(main, nav, name, data, query); }).catch(function () {
      main.innerHTML = nav + '<p class="hf-error">This computer could not be loaded.</p>';
    });
  }

  window.HoodooInfra = {
    mount: function (main, nav) {
      var match = location.pathname.replace(/\/+$/, "").match(/\/computers\/([^/]+)$/);
      if (timer) clearInterval(timer);
      if (match) {
        mountDetail(main, nav, decodeURIComponent(match[1]), {});
        return;
      }
      mountOverview(main, nav);
      timer = setInterval(function () { if (!document.hidden && !document.querySelector("details[open], .inf-token")) mountOverview(main, nav); }, 30000);
    }
  };
})();
