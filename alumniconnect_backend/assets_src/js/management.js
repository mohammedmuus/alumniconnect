(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  /* loading bar */
  var bar = $("#loadbar");
  var startBar = function () { if (bar) { bar.className = "loadbar"; void bar.offsetWidth; bar.className = "loadbar go"; } };
  var stopBar = function () { if (bar) bar.className = "loadbar done"; };

  /* toasts */
  var toasts = $("#toasts");
  var closeToast = function (t) { t.classList.add("out"); setTimeout(function () { t.remove(); }, 350); };
  var toast = function (text, bad) {
    if (!toasts) return;
    var t = document.createElement("div"); t.className = "toast " + (bad ? "bad" : "ok"); t.setAttribute("role", "status");
    var s = document.createElement("span"); s.textContent = text;
    var b = document.createElement("button"); b.type = "button"; b.setAttribute("aria-label", "Close"); b.innerHTML = "&#215;";
    b.addEventListener("click", function () { closeToast(t); });
    t.appendChild(s); t.appendChild(b); toasts.appendChild(t);
    setTimeout(function () { closeToast(t); }, 5000);
  };
  $$(".toast").forEach(function (t, k) {
    t.querySelector("button").addEventListener("click", function () { closeToast(t); });
    setTimeout(function () { closeToast(t); }, 6000 + k * 800);
  });

  /* confirm dialog */
  var confirmBox = function (text, onYes, danger) {
    var m = document.createElement("div"); m.className = "modal"; m.setAttribute("role", "dialog"); m.setAttribute("aria-modal", "true");
    m.innerHTML = '<div class="box"><b style="font-size:16px">Please confirm</b><p></p><div class="acts" style="justify-content:flex-end"><button type="button" class="btn" data-no>Cancel</button><button type="button" class="btn ' + (danger ? "dd" : "p") + '" data-yes>Yes, continue</button></div></div>';
    m.querySelector("p").textContent = text;
    var close = function () { m.remove(); document.removeEventListener("keydown", esc); };
    var esc = function (e) { if (e.key === "Escape") close(); };
    m.addEventListener("click", function (e) { if (e.target === m) close(); });
    m.querySelector("[data-no]").addEventListener("click", close);
    m.querySelector("[data-yes]").addEventListener("click", function () { close(); onYes(); });
    document.addEventListener("keydown", esc);
    document.body.appendChild(m); m.querySelector("[data-yes]").focus();
  };

  /* busy submit buttons, guarded forms and confirmations */
  var dirty = false;
  $$("form[data-guard]").forEach(function (f) { f.addEventListener("input", function () { dirty = true; }); f.addEventListener("change", function () { dirty = true; }); });
  window.addEventListener("beforeunload", function (e) { if (dirty) { e.preventDefault(); e.returnValue = ""; } });

  $$("form").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      var b = e.submitter;
      if (b && b.dataset.confirm && !b.dataset.ok) {
        e.preventDefault();
        confirmBox(b.dataset.confirm, function () { b.dataset.ok = "1"; f.requestSubmit ? f.requestSubmit(b) : b.click(); }, b.classList.contains("d") || b.classList.contains("dd"));
        return;
      }
      if (f.dataset.sent) { e.preventDefault(); return; }
      dirty = false;
      if (f.method.toLowerCase() === "get") { startBar(); return; }
      f.dataset.sent = "1";
      if (b && b.dataset.downloadPost !== undefined) {
        toast("Preparing your file. The download starts in a moment.");
        setTimeout(function () { delete f.dataset.sent; b.classList.remove("busy"); b.disabled = false; stopBar(); }, 4000);
      }
      startBar();
      if (b) {
        if (b.name) { var h = document.createElement("input"); h.type = "hidden"; h.name = b.name; h.value = b.value; f.appendChild(h); }
        b.classList.add("busy"); b.setAttribute("aria-busy", "true");
        setTimeout(function () { b.disabled = true; }, 0);
      }
    });
  });
  window.addEventListener("pageshow", function () {
    stopBar();
    $$("form[data-sent]").forEach(function (f) { delete f.dataset.sent; });
    $$("button.busy").forEach(function (b) { b.disabled = false; b.classList.remove("busy"); b.removeAttribute("aria-busy"); });
  });

  /* links: loading bar, downloads */
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || a.target === "_blank") return;
    if (a.hasAttribute("data-download")) {
      a.classList.add("busy"); toast("Preparing your file. The download starts in a moment.");
      setTimeout(function () { a.classList.remove("busy"); }, 3500);
      return;
    }
    var url = new URL(a.href, location.href);
    if (url.origin !== location.origin || (url.pathname === location.pathname && url.hash && !url.search)) return;
    if (dirty) {
      e.preventDefault();
      confirmBox("You have changes that are not saved. Leave this page?", function () { dirty = false; startBar(); location.href = a.href; }, true);
      return;
    }
    startBar();
    var list = $("[data-list]");
    if (list && url.pathname === location.pathname) list.classList.add("loading");
  });

  /* filters submit by themselves, with a skeleton over the list */
  $$("form[data-filters]").forEach(function (f) {
    var list = f.closest("[data-list]") || $("[data-list]");
    var go = function () { if (list) list.classList.add("loading"); startBar(); f.submit(); };
    $$("select, input[type=date]", f).forEach(function (el) { el.addEventListener("change", go); });
    var q = $("input[type=search]", f), t;
    if (q) q.addEventListener("input", function () { clearTimeout(t); t = setTimeout(go, 550); });
  });

  /* account menu and phone sheet */
  var me = $("[data-me]"), menu = $("[data-me-menu]");
  if (me && menu) {
    me.addEventListener("click", function (e) { e.stopPropagation(); menu.hidden = !menu.hidden; me.setAttribute("aria-expanded", String(!menu.hidden)); });
    document.addEventListener("click", function (e) { if (!menu.contains(e.target)) { menu.hidden = true; me.setAttribute("aria-expanded", "false"); } });
  }
  var sheetBtn = $("[data-sheet]"), sheet = $("[data-sheet-panel]");
  if (sheetBtn && sheet) {
    sheetBtn.addEventListener("click", function (e) { e.stopPropagation(); var open = sheet.classList.toggle("open"); sheetBtn.setAttribute("aria-expanded", String(open)); });
    document.addEventListener("click", function (e) { if (!sheet.contains(e.target)) { sheet.classList.remove("open"); sheetBtn.setAttribute("aria-expanded", "false"); } });
  }

  /* row selection */
  $$("form[data-select]").forEach(function (f) {
    var selBar = $("[data-sel-bar]", f), count = $("[data-sel-count]", f), all = $("[data-all]", f);
    var boxes = function () { return $$("input[name=ids]", f); };
    var update = function () {
      var ids = {}; boxes().forEach(function (b) { if (b.checked) ids[b.value] = 1; });
      var n = Object.keys(ids).length;
      if (count) count.textContent = n;
      if (selBar) selBar.hidden = n === 0;
    };
    f.addEventListener("change", function (e) {
      if (e.target === all) boxes().forEach(function (b) { b.checked = all.checked; });
      else if (e.target.name === "ids") boxes().forEach(function (b) { if (b.value === e.target.value) b.checked = e.target.checked; });
      update();
    });
    update();
  });

  /* show hidden panels */
  $$("[data-show]").forEach(function (b) {
    b.addEventListener("click", function () { var t = $(b.dataset.show); if (t) { t.hidden = !t.hidden; if (!t.hidden) { var i = $("input,textarea", t); if (i) i.focus(); } } });
  });

  /* send an event back with a note */
  $$("[data-reject]").forEach(function (b) {
    b.addEventListener("click", function () {
      var m = document.createElement("div"); m.className = "modal"; m.setAttribute("role", "dialog"); m.setAttribute("aria-modal", "true");
      var token = $("input[name=csrfmiddlewaretoken]").value;
      m.innerHTML = '<form class="box" method="post"><b style="font-size:16px">Send back to the member</b><p>Tell them what to change. They get this by email.</p><input type="hidden" name="csrfmiddlewaretoken"><input type="hidden" name="decision" value="reject"><label class="fld"><span class="sr">Reason</span><textarea name="note" maxlength="240" required style="min-height:90px"></textarea></label><div class="acts" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn" data-no>Cancel</button><button class="btn dd" type="submit">Send back</button></div></form>';
      var form = m.querySelector("form"); form.action = b.dataset.reject; form.querySelector("[name=csrfmiddlewaretoken]").value = token;
      form.addEventListener("submit", function () { startBar(); form.querySelector("button[type=submit]").classList.add("busy"); });
      m.querySelector("[data-no]").addEventListener("click", function () { m.remove(); });
      m.addEventListener("click", function (e) { if (e.target === m) m.remove(); });
      document.body.appendChild(m); m.querySelector("textarea").focus();
    });
  });

  /* file inputs show the chosen file */
  $$(".drop input[type=file]").forEach(function (input) {
    input.addEventListener("change", function () {
      var drop = input.closest(".drop"), file = input.files && input.files[0];
      if (!file) return;
      drop.classList.add("has");
      var label = $("[data-file-label]", drop); if (label) label.textContent = file.name;
      if (/^image\//.test(file.type)) {
        var img = $("img", drop) || document.createElement("img");
        img.alt = ""; img.src = URL.createObjectURL(file);
        if (!img.parentNode) drop.insertBefore(img, drop.firstChild);
        var svg = $("svg", drop); if (svg) svg.remove();
      }
      if (file.size > 5 * 1024 * 1024) toast("This file is larger than 5 MB. Choose a smaller one.", true);
    });
  });

  /* app control: move blocks and update the preview */
  var blocks = $("[data-blocks]"), preview = $("[data-preview]");
  var heights = { "Upcoming events": 54, "Feed": 110, "People you may know": 46, "Jobs for you": 46, "Giving campaigns": 40 };
  var drawPreview = function () {
    if (!blocks || !preview) return;
    $$(".pb", preview).forEach(function (x) { x.remove(); });
    $$("[data-block]", blocks).forEach(function (row) {
      var on = $("input[type=checkbox]", row).checked;
      row.classList.toggle("off", !on);
      var label = row.dataset.block;
      if (label === "Banner") { var bn = $("[data-preview-banner]", preview); if (bn) bn.hidden = !on || !bn.textContent.trim(); return; }
      if (!on) return;
      var d = document.createElement("div"); d.className = "pb swap"; d.style.height = (heights[label] || 40) + "px"; d.textContent = label; preview.appendChild(d);
    });
  };
  if (blocks) {
    blocks.addEventListener("click", function (e) {
      var btn = e.target.closest("button"); if (!btn) return;
      var row = btn.closest("[data-block]");
      if (btn.hasAttribute("data-up") && row.previousElementSibling) blocks.insertBefore(row, row.previousElementSibling);
      if (btn.hasAttribute("data-down") && row.nextElementSibling) blocks.insertBefore(row.nextElementSibling, row);
      dirty = true; drawPreview();
    });
    blocks.addEventListener("change", drawPreview);
    var bannerInput = $("input[name=banner]"), bn = preview && $("[data-preview-banner]", preview);
    if (bannerInput && bn) bannerInput.addEventListener("input", function () { bn.textContent = bannerInput.value; drawPreview(); });
    drawPreview();
  }

  /* group permissions: phone checkboxes mirror the table */
  $$("[data-perm-for]").forEach(function (m) {
    m.addEventListener("change", function () { var t = $('[data-perm="' + m.dataset.permFor + '"]'); if (t) t.checked = m.checked; dirty = true; });
  });

  /* image skeletons */
  $$("img[data-skel-img]").forEach(function (img) {
    var sk = img.parentNode.querySelector("[data-img-skel]");
    var done = function () { if (sk) sk.remove(); };
    if (img.complete && img.naturalWidth) done(); else { img.style.opacity = "0"; img.addEventListener("load", function () { img.style.transition = "opacity .4s"; img.style.opacity = "1"; done(); }); }
  });

  /* backups: the page checks every few seconds and reloads when the zip is ready */
  var backupPoll = document.querySelector("[data-backup-poll]");
  if (backupPoll) {
    var checkBackup = function () {
      fetch(backupPoll.getAttribute("data-backup-poll"), { headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (d) { if (d.making) setTimeout(checkBackup, 4000); else location.reload(); })
        .catch(function () { setTimeout(checkBackup, 8000); });
    };
    setTimeout(checkBackup, 4000);
  }
})();
