async function api(method, path, body) {
  const options = { method, credentials: "include", headers: {} };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!response.ok) {
    throw new Error((data && data.detail) || response.statusText || "Request failed");
  }
  return data;
}

function setMessage(text) {
  document.getElementById("message").textContent = text || "";
}

function hoursFromSeconds(seconds) {
  return Math.round((seconds / 3600) * 10) / 10;
}

function render(session) {
  document.getElementById("display-status").textContent = session.display_status || session.mode || "stopped";
  document.getElementById("bridge-seen").textContent = session.bridge_last_seen_at || "not reported";
  document.getElementById("pending-count").textContent = String(session.bridge_pending_count ?? 0);
  const execution = session.cursor_execution || {};
  document.getElementById("exec-id").textContent = execution.assignment_id || "none";
  document.getElementById("exec-category").textContent = execution.category || "not reported";
  document.getElementById("exec-stage").textContent = execution.stage || "not reported";
  document.getElementById("exec-elapsed").textContent = execution.elapsed_s == null ? "not reported" : String(execution.elapsed_s) + " s";
  document.getElementById("exec-activity").textContent = execution.last_activity || "not reported";
  document.getElementById("exec-result").textContent = execution.result || "not reported";
  document.getElementById("exec-failure").textContent = execution.failure_reason || "none";
  const developers = document.getElementById("developers");
  developers.style.whiteSpace = "pre-wrap";
  const cards = Array.isArray(session.developers) ? session.developers : [];
  developers.textContent = cards.length
    ? cards.map((card) => [
        card.id,
        card.presence || "offline",
        card.activity || "idle",
        card.enabled ? "enabled" : "disabled",
        "assignment " + (card.current_assignment || "none"),
        "progress " + (card.progress || "not reported"),
        "heartbeat " + (card.last_heartbeat || "not reported"),
        "result " + (card.last_result || "not reported"),
        "error " + (card.error || "none"),
        "pending " + ((card.pending || []).join(", ") || "none"),
      ].join(" · ")).join("\n")
    : "not reported";
  document.getElementById("enable-chatgpt").checked = !!session.enable_chatgpt;
  document.getElementById("enable-cursor").checked = !!session.enable_cursor;
  document.getElementById("enable-claude").checked = !!session.enable_claude;
  document.getElementById("poll-interval").value = session.poll_interval_s || 30;
  document.getElementById("session-hours").value = hoursFromSeconds(session.session_duration_s || 14400);
}

function renderMobileSummary(overview) {
  const modeEl = document.getElementById("operational-mode");
  const backupEl = document.getElementById("backup-summary");
  const queueEl = document.getElementById("queue-summary");
  if (!overview) return;
  const op = overview.operational_mode || (overview.session && overview.session.operational_mode) || {};
  if (modeEl) modeEl.textContent = op.mode || "STANDBY";
  const backup = overview.backup || {};
  if (backupEl) {
    backupEl.textContent = backup.last_success_at
      ? "Last backup " + backup.last_success_at + (backup.deploy_labels && backup.deploy_labels.length ? " · deploy " + backup.deploy_labels.join(", ") : "")
      : backup.deploy_verified_artifacts
        ? "Deploy artifacts verified: " + backup.deploy_verified_artifacts
        : "Not reported";
  }
  const queue = overview.development_queue && overview.development_queue.counts;
  if (queueEl && queue) {
    queueEl.textContent = "Queued " + (queue.queued || 0) + " · active " + (queue.active || 0) + " · review " + (queue.review || 0);
  }
}

async function refresh() {
  const session = await api("GET", "/api/v1/forge/command/bridge/session");
  render(session);
  try {
    const overview = await api("GET", "/api/v1/forge/command/overview");
    renderMobileSummary(overview);
  } catch {
    renderMobileSummary(null);
  }
}

async function action(path) {
  setMessage("");
  const session = await api("POST", path);
  render(session);
  setMessage("Updated.");
}

async function saveSettings() {
  setMessage("");
  const hours = parseFloat(document.getElementById("session-hours").value || "4");
  const body = {
    poll_interval_s: parseInt(document.getElementById("poll-interval").value || "30", 10),
    session_duration_s: Math.max(60, Math.round(hours * 3600)),
    enable_chatgpt: document.getElementById("enable-chatgpt").checked,
    enable_cursor: document.getElementById("enable-cursor").checked,
    enable_claude: document.getElementById("enable-claude").checked,
  };
  const session = await api("PUT", "/api/v1/forge/command/bridge/session", body);
  render(session);
  setMessage("Settings saved.");
}

document.getElementById("btn-start").addEventListener("click", () => action("/api/v1/forge/command/bridge/session/start"));
document.getElementById("btn-pause").addEventListener("click", () => action("/api/v1/forge/command/bridge/session/pause"));
document.getElementById("btn-stop").addEventListener("click", () => action("/api/v1/forge/command/bridge/session/stop"));
document.getElementById("btn-check").addEventListener("click", () => action("/api/v1/forge/command/bridge/session/check-now"));
document.getElementById("btn-save").addEventListener("click", () => saveSettings().catch((err) => setMessage(err.message)));

refresh().catch((err) => setMessage(err.message));
setInterval(() => refresh().catch(() => {}), 15000);