/* Forge Command status helpers — pills, tones, live countdowns (no framework). */
window.HoodooFcStatus = (function () {
  var MODE_DESC = {
    ACTIVE: "Development dispatch and grants may proceed when the session allows.",
    STANDBY: "Default safe mode. New assignment dispatch is blocked.",
    MAINTENANCE: "Limited operations; dispatch remains restricted.",
    EMERGENCY_STOP: "All dispatch blocked until owner resumes with authorization."
  };

  function esc(s) {
    return window.HoodooShell ? HoodooShell.esc(s) : String(s);
  }

  function pill(label, tone, icon) {
    var t = tone || "gray";
    var sym = icon ? '<span class="hf-pill-icon" aria-hidden="true">' + icon + "</span>" : "";
    return '<span class="hf-pill hf-pill--' + t + '">' + sym + "<span>" + esc(label) + "</span></span>";
  }

  function parseIso(value) {
    if (!value) return null;
    var d = new Date(String(value).replace("Z", "+00:00"));
    return isNaN(d.getTime()) ? null : d;
  }

  function formatCountdown(expiresIso) {
    var end = parseIso(expiresIso);
    if (!end) return "Not recorded";
    var sec = Math.max(0, Math.floor((end.getTime() - Date.now()) / 1000));
    var h = Math.floor(sec / 3600);
    var m = Math.floor((sec % 3600) / 60);
    var s = sec % 60;
    return (h ? h + "h " : "") + m + "m " + s + "s";
  }

  function formatLocal(expiresIso) {
    var end = parseIso(expiresIso);
    if (!end) return "Not recorded";
    try {
      return end.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
    } catch (e) {
      return end.toISOString();
    }
  }

  function bridgeOnline(session) {
    var at = parseIso(session && session.bridge_last_seen_at);
    if (!at) return false;
    return Date.now() - at.getTime() < 120000;
  }

  function sessionState(session) {
    var st = (session && (session.display_status || session.mode)) || "stopped";
    st = String(st).toLowerCase();
    if (st === "running") return { label: "RUNNING", tone: "green", icon: "▶" };
    if (st === "paused") return { label: "PAUSED", tone: "amber", icon: "⏸" };
    if (st === "expired") return { label: "ERROR", tone: "red", icon: "!" };
    if (st === "starting") return { label: "STARTING", tone: "blue", icon: "…" };
    return { label: "STOPPED", tone: "gray", icon: "■" };
  }

  function grantState(grant) {
    grant = grant || {};
    if (!grant.active && grant.revoked_at) return { label: "REVOKED", tone: "red", icon: "✕" };
    if (!grant.active && grant.state === "expired") return { label: "EXPIRED", tone: "gray", icon: "⏱" };
    if (grant.active) {
      var end = parseIso(grant.expires_at);
      if (end && end.getTime() - Date.now() < 15 * 60 * 1000) {
        return { label: "EXPIRING SOON", tone: "amber", icon: "!" };
      }
      return { label: "GRANTED", tone: "green", icon: "✓" };
    }
    return { label: "NOT GRANTED", tone: "gray", icon: "○" };
  }

  function modeTone(mode) {
    mode = (mode || "STANDBY").toUpperCase();
    if (mode === "ACTIVE") return "green";
    if (mode === "STANDBY") return "amber";
    if (mode === "MAINTENANCE") return "blue";
    if (mode === "EMERGENCY_STOP") return "red";
    return "gray";
  }

  function readiness(data) {
    var session = data.session || {};
    var op = data.operational_mode || session.operational_mode || {};
    var mode = (op.mode || "STANDBY").toUpperCase();
    var sg = grantState(session.submission_grant || {});
    var dg = grantState(session.development_grant || {});
    var bridge = bridgeOnline(session);
    var cursorOn = (data.participants || []).some(function (p) {
      return p.id === "cursor" && (p.presence === "online" || p.enabled);
    });
    var items = [
      { key: "mode", label: "Operational mode ACTIVE", ok: mode === "ACTIVE", href: "#fc-op-mode" },
      { key: "session", label: "Development session RUNNING", ok: sessionState(session).label === "RUNNING", href: "#fc-session" },
      { key: "bridge", label: "Bridge ONLINE", ok: bridge, href: "#fc-session" },
      { key: "dispatch", label: "Dispatch ALLOWED", ok: !!session.dispatch_allowed, href: "#fc-session" },
      { key: "sub", label: "ChatGPT submission GRANTED", ok: sg.label === "GRANTED" || sg.label === "EXPIRING SOON", href: "#fc-sub-grant" },
      { key: "dev", label: "ChatGPT development GRANTED", ok: dg.label === "GRANTED" || dg.label === "EXPIRING SOON", href: "#fc-dev-grant" },
      { key: "agent", label: "Execution agent AVAILABLE", ok: cursorOn, href: "/forge/command/agents" }
    ];
    var ready = items.every(function (i) { return i.ok; });
    return { items: items, ready: ready };
  }

  function updateLiveCountdowns(data) {
    var session = data.session || {};
    ["submission_grant", "development_grant"].forEach(function (key) {
      var el = document.querySelector('[data-countdown="' + key + '"]');
      if (!el) return;
      var g = session[key] || {};
      el.textContent = g.active ? formatCountdown(g.expires_at) : "—";
    });
    var bridgeEl = document.getElementById("fc-bridge-pill");
    if (bridgeEl) {
      var on = bridgeOnline(session);
      bridgeEl.outerHTML = pill(on ? "Bridge online" : "Bridge stale", on ? "green" : "amber", on ? "✓" : "!");
    }
  }

  var pollTimer = null;
  var tickTimer = null;
  var lastSession = null;

  function startLivePoll(fetchOverview, onData) {
    if (pollTimer) clearInterval(pollTimer);
    if (tickTimer) clearInterval(tickTimer);
    tickTimer = setInterval(function () {
      if (lastSession) updateLiveCountdowns({ session: lastSession });
    }, 1000);
    pollTimer = setInterval(function () {
      fetchOverview().then(function (data) {
        lastSession = data.session || {};
        updateLiveCountdowns(data);
        if (onData) onData(data);
      }).catch(function () {
        var stale = document.getElementById("fc-stale-note");
        if (stale) stale.textContent = "Live status unavailable; last render may be stale.";
      });
    }, 20000);
    fetchOverview().then(function (data) {
      lastSession = data.session || {};
      updateLiveCountdowns(data);
      if (onData) onData(data);
    }).catch(function () {});
  }

  function stopLivePoll() {
    if (pollTimer) clearInterval(pollTimer);
    if (tickTimer) clearInterval(tickTimer);
    pollTimer = null;
    tickTimer = null;
    lastSession = null;
  }

  return {
    pill: pill,
    MODE_DESC: MODE_DESC,
    modeTone: modeTone,
    sessionState: sessionState,
    grantState: grantState,
    bridgeOnline: bridgeOnline,
    formatCountdown: formatCountdown,
    formatLocal: formatLocal,
    readiness: readiness,
    updateLiveCountdowns: updateLiveCountdowns,
    startLivePoll: startLivePoll,
    stopLivePoll: stopLivePoll
  };
})();