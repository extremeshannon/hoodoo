/* Hoodoo AK — Company & Support mockup (Package 008): FAQ search, showcase filter, contact inquiry. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };

  /* FAQ */
  var fq = $("#faq-q");
  if (fq) {
    var cat = "all";
    function run() {
      var q = fq.value.trim().toLowerCase(), n = 0;
      $$(".faq details").forEach(function (d) {
        var ok = (cat === "all" || d.dataset.cat === cat) && (!q || d.textContent.toLowerCase().indexOf(q) > -1);
        d.hidden = !ok; if (ok) n++; if (q && ok) d.open = true;
      });
      $("#faq-empty").hidden = n > 0; $("#faq-count").textContent = n + " question" + (n === 1 ? "" : "s");
    }
    fq.addEventListener("input", run);
    $$("[data-fcat]").forEach(function (b) { b.addEventListener("click", function () { cat = b.dataset.fcat; $$("[data-fcat]").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); }); run(); }); });
    $("#faq-open").onclick = function () { $$(".faq details:not([hidden])").forEach(function (d) { d.open = true; }); };
    $("#faq-close").onclick = function () { $$(".faq details").forEach(function (d) { d.open = false; }); };
    run();
  }

  /* Showcase filter */
  if ($("#sc-grid")) {
    $$("[data-scat]").forEach(function (b) { b.addEventListener("click", function () {
      var c = b.dataset.scat; $$("[data-scat]").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
      var n = 0; $$("#sc-grid [data-cat]").forEach(function (el) { var ok = c === "all" || el.dataset.cat === c; el.hidden = !ok; if (ok) n++; });
      $("#sc-empty").hidden = n > 0;
    }); });
  }

  /* Contact inquiry */
  var f = $("#inq"), sending = false;
  function done(ref, email) {
    $("#inq-err").textContent = ""; f.hidden = true; $("#inq-done").hidden = false;
    $("#inq-done").innerHTML = '<svg class="i" style="width:44px;height:44px;color:#8fe3a6"><use href="#badge"/></svg><h3>Message received</h3><p>Reference <b>' + esc(ref) + "</b>. We’ll reply to " + esc(email) + '.</p><p class="hint">' + ((window.HAK || {}).mail ? "We’ve emailed you a copy. " : "No confirmation email is sent yet. ") + 'Keep this reference if you call us.</p><button class="btn btn-ghost btn-sm" type="button" id="inq-again">Send another message</button>';
    $("#inq-again").onclick = function () { f.reset(); f.dataset.key = ""; f.hidden = false; $("#inq-done").hidden = true; f.elements.first.focus(); };
    $("#inq-done").focus();
  }
  function sendLive(v, fl) {
    if (sending) return; sending = true;
    var LV = window.HAKLive, btn = f.querySelector("[type=submit]"), label = btn.innerHTML;
    btn.disabled = true; btn.textContent = "Sending…";
    f.dataset.key = f.dataset.key || LV.uuid();
    var up = fl ? LV.upload(fl) : Promise.resolve(null);
    up.then(function (u) {
      return LV.inquiry({ kind: "contact", name: v("first") + " " + v("last"), email: v("email"), phone: v("phone") || null, topic: v("topic"), message: v("msg"),
        attachments: u ? [u.token] : [], website: f.elements.website.value || null }, f.dataset.key);
    }).then(function (r) { sending = false; btn.disabled = false; btn.innerHTML = label; done(r.reference, v("email")); }, function (e) {
      sending = false; btn.disabled = false; btn.innerHTML = label; $("#inq-err").textContent = e.message;
    });
  }
  if (f) {
    var pre = new URLSearchParams(location.search).get("topic"); if (pre && f.elements.topic) f.elements.topic.value = pre;
    // from a shop page that can't be ordered yet
    var about = (new URLSearchParams(location.search).get("about") || "").slice(0, 120), ready = new URLSearchParams(location.search).get("ready");
    if (about && !f.elements.msg.value) f.elements.msg.value = ready ? "Please let me know when this is ready: " + about + "." : "I'd like you to use mine to make a pattern for: " + about + ".\nModel and year: \nModifications: \nWhere it is: ";
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      var v = function (n) { return (f.elements[n].value || "").trim(); }, errs = {};
      if (!v("first")) errs.first = "Required."; if (!v("last")) errs.last = "Required.";
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v("email"))) errs.email = "Enter a valid email.";
      if (v("phone") && v("phone").replace(/\D/g, "").length < 10) errs.phone = "Enter a 10-digit phone number.";
      if (!v("topic")) errs.topic = "Choose a topic.";
      if (v("msg").length < 10) errs.msg = "Tell us a little more (10+ characters).";
      var fl = f.elements.file.files[0];
      if (fl && (fl.size > 25 * 1048576 || !/\.(png|jpe?g|pdf|ai|eps|svg)$/i.test(fl.name))) errs.file = "PNG, JPG, PDF, AI, EPS or SVG, up to 25 MB.";
      if (f.elements.website.value) return; // honeypot
      $$(".err", f).forEach(function (x) { x.textContent = ""; }); $$(".bad", f).forEach(function (x) { x.classList.remove("bad"); x.removeAttribute("aria-invalid"); });
      var ks = Object.keys(errs); ks.forEach(function (k) { $("#in-" + k + "-e").textContent = errs[k]; var el = f.elements[k]; el.classList.add("bad"); el.setAttribute("aria-invalid", "true"); });
      if (ks.length) { $("#inq-err").textContent = "Check the highlighted fields."; f.elements[ks[0]].focus(); return; }
      if (window.HAK_LIVE) { sendLive(v, fl); return; }
      var log = []; try { log = JSON.parse(localStorage.getItem("hak-inq-times") || "[]"); } catch (x) { }
      var now = Date.now(); log = log.filter(function (t) { return now - t < 10 * 60e3; });
      if (log.length >= 3) { $("#inq-err").textContent = "You’ve sent several messages in a few minutes. Please wait a bit, or call us."; return; }
      log.push(now); try { localStorage.setItem("hak-inq-times", JSON.stringify(log)); } catch (x) { }
      var ref = "HAK-MSG-" + now.toString(36).toUpperCase().slice(-6);
      $("#inq-err").textContent = "";
      f.hidden = true;
      $("#inq-done").hidden = false;
      $("#inq-done").innerHTML = '<svg class="i" style="width:44px;height:44px;color:#8fe3a6"><use href="#badge"/></svg><h3>Message received</h3><p>Reference <b>' + ref + "</b>. We’ll reply to " + esc(v("email")) + (fl ? ". Your attachment is held for a file check first" : "") + '.</p><p class="hint">Mockup: messages aren’t delivered and no confirmation email is sent.</p><button class="btn btn-ghost btn-sm" type="button" id="inq-again">Send another message</button>';
      $("#inq-again").onclick = function () { f.reset(); f.hidden = false; $("#inq-done").hidden = true; f.elements.first.focus(); };
      $("#inq-done").focus();
    });
  }
})();
