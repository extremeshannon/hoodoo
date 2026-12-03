(function (global) {
  var TOKEN_KEY = "hoodoo_access_token";
  var TOKEN_SESSION_KEY = "hoodoo_access_token_session";

  function parseDetail(data) {
    if (!data || typeof data !== "object") return "Request failed";
    var d = data.detail;
    if (typeof d === "string" && d.trim()) return d;
    if (Array.isArray(d) && d.length) {
      var first = d[0];
      if (first && typeof first.msg === "string") return first.msg;
      if (first && typeof first.message === "string") return first.message;
    }
    if (d && typeof d === "object" && typeof d.msg === "string") return d.msg;
    return "Request failed";
  }

  /** Parse fetch Response body (JSON or plain text) and surface API errors. */
  function parseResponse(r, text) {
    var j = null;
    try {
      j = text ? JSON.parse(text) : null;
    } catch (e) {
      j = null;
    }
    if (!r.ok) {
      var msg = parseDetail(j);
      if (!msg || msg === "Request failed") {
        msg = (r.status ? r.status + " " : "") + (r.statusText || "Error");
      }
      return { ok: false, error: msg };
    }
    return { ok: true, data: j };
  }

  global.HoodooApi = {
    tokenKey: TOKEN_KEY,
    base: function () {
      return global.HOODOO_API_BASE || "";
    },
    apiUrl: function (path) {
      return this.base() + "/api" + path;
    },
    getToken: function () {
      return global.sessionStorage.getItem(TOKEN_SESSION_KEY) || global.localStorage.getItem(TOKEN_KEY);
    },
    /** @param {boolean} [remember] If false, session-only (tab); default true = localStorage */
    setToken: function (t, remember) {
      global.sessionStorage.removeItem(TOKEN_SESSION_KEY);
      global.localStorage.removeItem(TOKEN_KEY);
      if (!t) return;
      if (remember === false) global.sessionStorage.setItem(TOKEN_SESSION_KEY, t);
      else global.localStorage.setItem(TOKEN_KEY, t);
    },
    clearToken: function () {
      global.localStorage.removeItem(TOKEN_KEY);
      global.sessionStorage.removeItem(TOKEN_SESSION_KEY);
    },
    parseDetail: parseDetail,
    parseResponse: parseResponse,
    downloadManufacturingVersion: function (version, preview) {
      var tab = preview ? window.open("about:blank", "_blank") : null;
      if (tab) tab.opener = null;
      return fetch(this.apiUrl("/mfg/file-versions/" + version + "/content"), {
        headers: { Authorization: "Bearer " + this.getToken() },
        credentials: "same-origin"
      }).then(function (response) {
        if (!response.ok) throw new Error("Could not open file (HTTP " + response.status + ").");
        var disposition = response.headers.get("Content-Disposition") || "";
        return response.blob().then(function (blob) {
          var url = URL.createObjectURL(blob);
          if (tab && !tab.closed && /^inline(?:;|$)/i.test(disposition)
              && /^(image\/(png|jpeg|gif|webp)|application\/pdf)$/.test(blob.type)) {
            tab.location.replace(url);
          } else {
            if (tab) tab.close();
            var match = /filename="([^"]+)"/i.exec(disposition);
            var link = document.createElement("a");
            link.href = url;
            link.download = match ? match[1] : "download";
            document.body.appendChild(link);
            link.click();
            link.remove();
          }
          window.setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
        });
      }).catch(function (err) {
        if (tab) tab.close();
        throw err;
      });
    },
    fetchJson: function (path, opts) {
      opts = opts || {};
      var headers = Object.assign({}, opts.headers || {});
      var tok = this.getToken();
      if (tok) headers.Authorization = "Bearer " + tok;
      if (opts.body && typeof opts.body === "string" && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
      var req = Object.assign({}, opts, {
        credentials: "same-origin",
        headers: headers,
      });
      return fetch(this.apiUrl(path), req).then(function (r) {
        if (r.status === 204) return null;
        return r.text().then(function (text) {
          if (r.status === 204 || r.status === 205 || (!text && r.ok)) return null;
          var j = null;
          try {
            j = text ? JSON.parse(text) : null;
          } catch (e) {
            j = null;
          }
          if (!r.ok) throw new Error(parseDetail(j) || r.statusText);
          return j;
        });
      });
    },
  };
})(typeof window !== "undefined" ? window : this);
