(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* loading bar and toasts */
  var bar = $("#loadbar");
  var startBar = function () { if (bar) { bar.className = "loadbar"; void bar.offsetWidth; bar.className = "loadbar go"; } };
  var stopBar = function () { if (bar) bar.className = "loadbar done"; };
  var toasts = $("#toasts");
  var closeToast = function (t) { t.classList.add("out"); setTimeout(function () { t.remove(); }, 350); };
  var toast = function (text, bad, action) {
    if (!toasts) return null;
    var t = document.createElement("div"); t.className = "toast " + (bad ? "bad" : "ok"); t.setAttribute("role", "status");
    var s = document.createElement("span"); s.textContent = text; t.appendChild(s);
    if (action) {
      var a = document.createElement("button"); a.type = "button"; a.className = "toast-act"; a.textContent = action.label;
      a.addEventListener("click", function () { closeToast(t); action.run(); }); t.appendChild(a);
    }
    var b = document.createElement("button"); b.type = "button"; b.setAttribute("aria-label", "Close"); b.innerHTML = "&#215;";
    b.addEventListener("click", function () { closeToast(t); });
    t.appendChild(b); toasts.appendChild(t);
    setTimeout(function () { if (t.isConnected) closeToast(t); }, action ? 7000 : 5000);
    return t;
  };
  window.acToast = toast;
  $$(".toast").forEach(function (t, k) {
    t.querySelector("button").addEventListener("click", function () { closeToast(t); });
    setTimeout(function () { closeToast(t); }, 6000 + k * 800);
  });

  /* confirm dialog */
  var confirmBox = function (text, onYes) {
    var m = document.createElement("div"); m.className = "modal"; m.setAttribute("role", "dialog"); m.setAttribute("aria-modal", "true");
    m.innerHTML = '<div class="box"><b style="font-size:16px">Please confirm</b><p></p><div class="acts"><button type="button" class="btn-line sm" data-no>Cancel</button><button type="button" class="btn-danger sm" data-yes>Yes, continue</button></div></div>';
    m.querySelector("p").textContent = text;
    var close = function () { m.remove(); };
    m.addEventListener("click", function (e) { if (e.target === m) close(); });
    m.querySelector("[data-no]").addEventListener("click", close);
    m.querySelector("[data-yes]").addEventListener("click", function () { close(); onYes(); });
    document.body.appendChild(m); m.querySelector("[data-yes]").focus();
  };
  window.acConfirm = confirmBox;

  /* forms: busy buttons, confirmations and unsaved changes */
  var dirty = false;
  $$("form[data-guard]").forEach(function (f) { f.addEventListener("input", function () { dirty = true; }); });
  window.addEventListener("beforeunload", function (e) { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
  document.addEventListener("submit", function (e) {
    var f = e.target, b = e.submitter || $("button[type=submit]", f);
    if (b && b.dataset.confirm && !b.dataset.ok) {
      e.preventDefault();
      confirmBox(b.dataset.confirm, function () { b.dataset.ok = "1"; f.requestSubmit ? f.requestSubmit(b) : b.click(); setTimeout(function () { delete b.dataset.ok; }, 0); });
      return;
    }
    if (f.dataset.ajax !== undefined || f.dataset.act !== undefined || f.hasAttribute("data-create-form") || f.hasAttribute("data-chat-form")) return;
    if (f.dataset.sent) { e.preventDefault(); return; }
    f.dataset.sent = "1"; dirty = false; startBar();
    if (b) {
      if (b.name) { var h = document.createElement("input"); h.type = "hidden"; h.name = b.name; h.value = b.value; f.appendChild(h); }
      b.classList.add("busy"); setTimeout(function () { b.disabled = true; }, 0);
    }
  });
  window.addEventListener("pageshow", function () {
    stopBar();
    $$("form[data-sent]").forEach(function (f) { delete f.dataset.sent; });
    $$("button.busy").forEach(function (b) { b.disabled = false; b.classList.remove("busy"); });
  });
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || a.target === "_blank" || a.closest("[data-nobar]")) return;
    if (a.hasAttribute("data-download")) { toast("Preparing your file. The download starts in a moment."); return; }
    var url = new URL(a.href, location.href);
    if (url.origin !== location.origin || (url.pathname === location.pathname && url.hash)) return;
    if (dirty) { e.preventDefault(); confirmBox("You have changes that are not saved. Leave this page?", function () { dirty = false; location.href = a.href; }); return; }
    startBar();
  });

  /* image skeletons */
  $$("img[data-skel-img]").forEach(function (img) {
    var sk = img.parentNode.querySelector("[data-img-skel]");
    var done = function () { if (sk) sk.remove(); img.style.opacity = "1"; };
    if (img.complete && img.naturalWidth) done(); else { img.style.opacity = "0"; img.style.transition = "opacity .4s"; img.addEventListener("load", done); }
  });

  /* show or hide a password */
  $$("[data-show-pw]").forEach(function (b) {
    b.addEventListener("click", function () {
      var input = b.parentNode.querySelector("input");
      var show = input.type === "password"; input.type = show ? "text" : "password"; b.textContent = show ? "Hide" : "Show";
    });
  });

  /* sign in and join tabs swap without reloading */
  var tabs = $("[data-tabs]");
  if (tabs) {
    var showMode = function (mode, push) {
      tabs.dataset.mode = mode;
      $$("[data-tab]", tabs).forEach(function (t) { t.setAttribute("aria-selected", t.dataset.tab === mode ? "true" : "false"); });
      $$("[data-panel]").forEach(function (p) { p.hidden = p.dataset.panel !== mode; });
      if (push) history.replaceState(null, "", mode === "join" ? "/portal/join/" : "/portal/");
    };
    $$("[data-tab], [data-go]").forEach(function (a) {
      a.addEventListener("click", function (e) { e.preventDefault(); showMode(a.dataset.tab || a.dataset.go, true); });
    });
  }

  /* password or one time code */
  var signin = $("form[data-signin]");
  if (signin) {
    var pwBlock = $("[data-pw-block]", signin), note = $("[data-code-note]", signin), btn = $("[data-in-btn]", signin);
    var sync = function () {
      var code = $("input[name=method]:checked", signin).value === "code";
      pwBlock.hidden = code; note.hidden = !code; btn.textContent = code ? "Send code" : "Sign in";
    };
    $$("input[name=method]", signin).forEach(function (r) { r.addEventListener("change", sync); });
    sync();
  }

  /* join steps */
  var join = $("form[data-join]");
  if (join) {
    var step = +join.dataset.step || 1;
    var panel = join.closest("[data-panel]");
    var labels = $$(".steps-l span", panel), no = $("[data-step-no]", panel);
    var back = $("[data-back]", join), next = $("[data-next]", join), create = $("[data-create]", join);
    var draw = function () {
      $$("[data-jstep]", join).forEach(function (s) { s.hidden = +s.dataset.jstep !== step; });
      panel.dataset.step = step; join.dataset.step = step;
      labels.forEach(function (l, k) { l.classList.toggle("on", k === step - 1); });
      if (no) no.textContent = step;
      back.hidden = step === 1; next.hidden = step === 3; create.hidden = step !== 3;
    };
    var stepValid = function () {
      var ok = true;
      $$("[data-jstep='" + step + "'] input[required], [data-jstep='" + step + "'] select[required]", join).forEach(function (el) {
        if (!el.value.trim()) { ok = false; el.closest(".fld") && el.closest(".fld").classList.add("bad"); }
      });
      if (!ok) toast("Fill in the highlighted fields to continue.", true);
      return ok;
    };
    join.addEventListener("input", function (e) { var f = e.target.closest(".fld"); if (f) f.classList.remove("bad"); });
    next.addEventListener("click", function () { if (stepValid()) { step++; draw(); } });
    back.addEventListener("click", function () { step--; draw(); });
    var photo = $("input[name=photo]", join), ring = $("[data-photo-preview]", join);
    if (photo && ring) photo.addEventListener("change", function () {
      var f = photo.files && photo.files[0]; if (!f) return;
      if (f.size > 5 * 1024 * 1024) { toast("Choose a photo smaller than 5 MB.", true); photo.value = ""; return; }
      ring.innerHTML = ""; var img = document.createElement("img"); img.alt = ""; img.src = URL.createObjectURL(f); ring.appendChild(img);
    });
    draw();
  }

  /* six digit code boxes */
  $$("[data-code6]").forEach(function (box) {
    var cells = $$("input[maxlength]", box), hidden = $("input[type=hidden]", box), form = box.closest("form");
    var collect = function () {
      hidden.value = cells.map(function (c) { return c.value; }).join("");
      if (hidden.value.length === 6 && !form.querySelector("input[name=password1]")) { form.requestSubmit ? form.requestSubmit() : form.submit(); }
    };
    cells.forEach(function (c, i) {
      c.addEventListener("input", function () {
        c.value = c.value.replace(/\D/g, "").slice(-1);
        if (c.value && cells[i + 1]) cells[i + 1].focus();
        collect();
      });
      c.addEventListener("keydown", function (e) { if (e.key === "Backspace" && !c.value && cells[i - 1]) { cells[i - 1].focus(); cells[i - 1].value = ""; } });
      c.addEventListener("paste", function (e) {
        var text = (e.clipboardData || window.clipboardData).getData("text").replace(/\D/g, "").slice(0, 6);
        if (!text) return; e.preventDefault();
        cells.forEach(function (x, k) { x.value = text[k] || ""; });
        (cells[text.length] || cells[5]).focus(); collect();
      });
    });
    if (box.parentNode.querySelector(".err")) box.classList.add("bad");
    cells[0].focus();
  });

  /* file inputs */
  $$(".fld.file input[type=file]").forEach(function (input) {
    input.addEventListener("change", function () {
      var f = input.files && input.files[0]; if (!f) return;
      if (f.size > 5 * 1024 * 1024) { toast("Choose a file smaller than 5 MB.", true); input.value = ""; return; }
      var drop = input.closest(".drop"), label = $("[data-file-label]", drop); if (label) label.textContent = f.name;
      if (/^image\//.test(f.type)) { var img = $("img", drop) || document.createElement("img"); img.alt = ""; img.src = URL.createObjectURL(f); if (!img.parentNode) drop.insertBefore(img, drop.firstChild); }
    });
  });

  /* desktop nav dot */
  var pnav = $("[data-pnav]");
  if (pnav) {
    var dot = $(".pnav-dot", pnav), on = $("a.on", pnav);
    var place = function (a) { if (a && dot) dot.style.left = (a.offsetLeft + a.offsetWidth / 2) + "px"; };
    place(on);
    $$("a", pnav).forEach(function (a) { a.addEventListener("click", function () { $$("a", pnav).forEach(function (x) { x.classList.toggle("on", x === a); }); place(a); }); });
    window.addEventListener("resize", function () { place($("a.on", pnav)); });
  }

  /* phone tab bar: the line stretches toward the new tab then catches up, the icon flips, a ripple spreads */
  var dock = $("[data-dock]");
  if (dock) {
    var cat = $(".cat", dock), items = $$("a", dock), n = items.length;
    var setCat = function (i) { cat.style.left = (i / n * 100 + 4) + "%"; cat.style.right = ((n - i - 1) / n * 100 + 4) + "%"; };
    var current = items.findIndex(function (a) { return a.classList.contains("on"); });
    if (current < 0) { cat.style.opacity = "0"; current = 0; }
    setCat(current);
    items.forEach(function (a, i) {
      a.addEventListener("click", function (e) {
        var r = a.getBoundingClientRect(), rp = document.createElement("span");
        rp.className = "ripple"; rp.style.left = (e.clientX - r.left - 6) + "px"; rp.style.top = (e.clientY - r.top - 6) + "px";
        a.appendChild(rp); setTimeout(function () { rp.remove(); }, 650);
        if (reduce || i === current) return;
        cat.style.opacity = "1";
        cat.className = "cat " + (i > current ? "lead-r" : "lead-l");
        setCat(i); current = i;
        items.forEach(function (x) { x.classList.toggle("on", x === a); x.classList.remove("flip"); });
        void a.offsetWidth; a.classList.add("flip");
      });
    });
  }

  /* ─── talking to the server ─── */
  var csrf = function () { var m = $("meta[name=csrf-token]"); return m ? m.content : ""; };
  var call = function (url, opts) {
    opts = opts || {};
    var headers = { "X-Requested-With": "fetch", "X-CSRFToken": csrf() };
    return fetch(url, { method: opts.method || "GET", body: opts.body, headers: headers, credentials: "same-origin" }).then(function (r) {
      var type = r.headers.get("Content-Type") || "";
      if (type.indexOf("application/json") === 0) return r.json().then(function (d) { d._status = r.status; return d; });
      return r.text().then(function (t) { return { html: t, _status: r.status, ok: r.ok }; });
    });
  };
  var failed = function () { toast("Something went wrong. Check your connection and try again.", true); };
  var htmlToNode = function (html) { var t = document.createElement("template"); t.innerHTML = html.trim(); return t.content; };
  /* TikTok style threads: replies stay folded under "View 3 replies" until opened */
  var threadOpen = function (t, open) {
    var box = t.parentNode.querySelector(":scope > [data-replies]"), n = +t.dataset.n || 0;
    if (box) box.hidden = !open;
    t.setAttribute("aria-expanded", open ? "true" : "false");
    $("span", t).textContent = open ? "Hide replies" : (n === 1 ? "View 1 reply" : "View " + n + " replies");
  };
  var plural = function (n, word) { return n + " " + word + (n === 1 ? "" : "s"); };

  /* modals: data-open shows data-modal, data-close and Escape hide it */
  var openModal = function (m) {
    if (!m) return;
    m.hidden = false; document.body.style.overflow = "hidden";
    var first = $("textarea, input:not([type=hidden]):not([type=file]), select", m); if (first) setTimeout(function () { first.focus(); }, 60);
  };
  var closeModal = function (m) { if (!m) return; m.hidden = true; document.body.style.overflow = ""; };
  /* the waiting for approval notice opens by itself once per visit; the long wait one is a different notice */
  var autoModal = $("[data-auto]");
  if (autoModal) {
    var seenKey = "ac-seen-" + autoModal.dataset.auto, seen = null;
    try { seen = sessionStorage.getItem(seenKey); } catch (err) { seen = "1"; }
    if (!seen) { openModal(autoModal); try { sessionStorage.setItem(seenKey, "1"); } catch (err) {} }
  }
  document.addEventListener("click", function (e) {
    var o = e.target.closest("[data-open]");
    if (o) { e.preventDefault(); openModal($("[data-modal='" + o.dataset.open + "']")); return; }
    var c = e.target.closest("[data-close]");
    if (c) { closeModal(c.closest(".cmodal")); return; }
    if (e.target.classList && e.target.classList.contains("cmodal")) closeModal(e.target);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    $$(".cmodal:not([hidden])").forEach(closeModal);
    $$("details.pmenu[open]").forEach(function (d) { d.open = false; });
  });
  /* the welcome tour on the first visit, and the update tour once after a change; closing it in any way marks it seen */
  var tour = $("[data-tour]");
  if (tour && !$("[data-auto]:not([hidden])")) {
    var step = 0, steps = $$(".tour-step", tour), dots = $$(".tour-dots i", tour), next = $("[data-tour-next]", tour), finished = false;
    var finish = function () {
      if (finished) return; finished = true; closeModal(tour);
      var f = new FormData(); f.append("which", tour.dataset.which);
      call(tour.dataset.url, { method: "POST", body: f }).catch(function () {});
    };
    var show = function (n) {
      step = n;
      steps.forEach(function (s, i) { s.hidden = i !== n; });
      dots.forEach(function (d, i) { d.classList.toggle("on", i === n); });
      next.textContent = n >= +next.dataset.last ? "Done" : "Next";
    };
    next.addEventListener("click", function () { if (step >= +next.dataset.last) finish(); else show(step + 1); });
    $("[data-tour-skip]", tour).addEventListener("click", finish);
    tour.addEventListener("click", function (e) { if (e.target === tour) finish(); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !tour.hidden) finish(); });
    setTimeout(function () { openModal(tour); next.focus(); }, 500);
  }
  var auto = $("[data-autoopen]"); if (auto) { auto.closest(".mcard").scrollIntoView({ block: "center" }); auto.click(); }
  document.addEventListener("change", function (e) { if (e.target.matches("[data-autosubmit]")) e.target.form.requestSubmit(); });
  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-print]")) window.print();
    $$("details.pmenu[open]").forEach(function (d) { if (!d.contains(e.target)) d.open = false; });
    var s = e.target.closest(".psearch");
    if (s && !s.classList.contains("open") && getComputedStyle($("input", s)).display === "none") { s.classList.add("open"); $("input", s).focus(); }
  });

  /* ─── mentions: type @ and a name, then pick the person. The box shows @Name; the link is added when sending ─── */
  var PEOPLE_URL = "/portal/posts/people/";
  var TOKEN_RE = /@\[([^\[\]\n]{1,80})\]\(([0-9a-fA-F-]{36})\)/g;
  var picks = new WeakMap();
  var untoken = function (field) {
    var list = picks.get(field) || [];
    field.value = field.value.replace(TOKEN_RE, function (_, name, id) { list.push({ name: name, id: id }); return "@" + name; });
    picks.set(field, list);
  };
  var addPick = function (field, name, id) { var list = picks.get(field) || []; list.push({ name: name, id: id }); picks.set(field, list); };
  var withTokens = function (field) {
    var text = field.value;
    (picks.get(field) || []).slice().sort(function (a, b) { return b.name.length - a.name.length; }).forEach(function (p) {
      text = text.split("@" + p.name).join("@[" + p.name + "](" + p.id + ")");
    });
    return text;
  };
  var mbox = null, mfield = null, mstart = -1, mtimer = null, mitems = [], mindex = 0;
  var closeMentions = function () { if (mbox) mbox.hidden = true; mfield = null; mitems = []; };
  var pickMention = function (i) {
    var p = mitems[i]; if (!p || !mfield) return;
    var f = mfield, caret = f.selectionStart, before = f.value.slice(0, mstart), after = f.value.slice(caret);
    var insert = "@" + p.name + " ";
    f.value = before + insert + after; addPick(f, p.name, p.id);
    var pos = before.length + insert.length; f.setSelectionRange(pos, pos); f.focus(); f.dispatchEvent(new Event("input"));
    closeMentions();
  };
  var drawMentions = function () {
    if (!mbox) {
      mbox = document.createElement("div"); mbox.className = "mbox"; mbox.setAttribute("role", "listbox"); document.body.appendChild(mbox);
      mbox.addEventListener("mousedown", function (e) { var b = e.target.closest("[data-i]"); if (b) { e.preventDefault(); pickMention(+b.dataset.i); } });
    }
    mbox.innerHTML = "";
    mitems.forEach(function (p, i) {
      var b = document.createElement("button"); b.type = "button"; b.dataset.i = i; b.className = i === mindex ? "on" : ""; b.setAttribute("role", "option");
      var av = p.photo ? document.createElement("img") : document.createElement("span"); av.className = "av sm";
      if (p.photo) { av.src = p.photo; av.alt = ""; } else { av.textContent = p.initials; }
      var t = document.createElement("span"); t.className = "pi"; var n = document.createElement("b"); n.textContent = p.name; var l = document.createElement("small"); l.textContent = p.line;
      t.appendChild(n); t.appendChild(l); b.appendChild(av); b.appendChild(t); mbox.appendChild(b);
    });
    var r = mfield.getBoundingClientRect();
    mbox.style.left = Math.max(8, Math.min(r.left, innerWidth - 288)) + "px";
    mbox.style.top = (r.bottom + scrollY + 6) + "px";
    mbox.hidden = !mitems.length;
  };
  document.addEventListener("input", function (e) {
    var f = e.target; if (!f.matches || !f.matches("[data-mention]")) return;
    var upto = f.value.slice(0, f.selectionStart), m = upto.match(/(^|\s)@([^\s@]{1,20}(?: [^\s@]{0,20})?)$/);
    if (!m) { closeMentions(); return; }
    mfield = f; mstart = upto.length - m[2].length - 1;
    clearTimeout(mtimer);
    mtimer = setTimeout(function () {
      call(PEOPLE_URL + "?q=" + encodeURIComponent(m[2])).then(function (d) { if (mfield !== f) return; mitems = d.people || []; mindex = 0; drawMentions(); }).catch(function () {});
    }, 180);
  });
  document.addEventListener("keydown", function (e) {
    if (!mbox || mbox.hidden || e.target !== mfield) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); mindex = (mindex + (e.key === "ArrowDown" ? 1 : mitems.length - 1)) % mitems.length; drawMentions(); }
    else if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); e.stopPropagation(); pickMention(mindex); }
    else if (e.key === "Escape") { closeMentions(); }
  }, true);
  document.addEventListener("focusout", function (e) { if (e.target === mfield) setTimeout(closeMentions, 150); });
  document.addEventListener("submit", function (e) {
    $$("[data-mention][name]", e.target).forEach(function (f) {
      var shown = f.value, sent = withTokens(f); if (sent === shown) return;
      f.value = sent; setTimeout(function () { if (f.value === sent) f.value = shown; }, 0);
    });
  }, true);
  document.addEventListener("input", function (e) { if (e.target.matches && e.target.matches("[data-grow]")) { e.target.style.height = "auto"; e.target.style.height = Math.min(e.target.scrollHeight, 140) + "px"; } });

  /* ─── buttons that act in place ─── */
  var share = function (path) {
    var url = location.origin + path;
    if (navigator.share && matchMedia("(max-width:1024px)").matches) { navigator.share({ url: url }).catch(function () {}); return; }
    if (navigator.clipboard) navigator.clipboard.writeText(url).then(function () { toast("Link copied."); }, function () { toast(url); });
    else toast(url);
  };
  var setCount = function (el, n, word) { if (el) el.textContent = plural(n, word); };

  document.addEventListener("submit", function (e) {
    var f = e.target, act = f.dataset.act;
    if (!act || e.defaultPrevented) return;
    e.preventDefault();
    var b = e.submitter || $("button[type=submit]", f);
    if (f.dataset.busy) return;
    f.dataset.busy = "1";
    var post = f.closest("[data-post]");
    var data = new FormData(f);
    if (b && b.name) data.append(b.name, b.value);
    var quick = act === "like" || act === "save" || act === "jobsave" || act === "clike";
    if (quick && b) {
      var on = !b.classList.contains("on"); b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false");
      if (act === "like" && on) { b.classList.remove("pop"); void b.offsetWidth; b.classList.add("pop"); }
    } else if (act === "net" && b) {
      /* show the result straight away; the server's buttons replace it, or the old label comes back on failure */
      var shown = { connect: "Requested", accept: "Connected", withdraw: "Connect", ask: "Asked" }[(f.getAttribute("action") || "").split("/").filter(Boolean).pop()];
      if (shown) { b.dataset.was = b.innerHTML; b.textContent = shown; b.classList.add("done"); } else { b.classList.add("busy"); }
    } else if (b) { b.classList.add("busy"); }
    call(f.getAttribute("action") || location.pathname, { method: "POST", body: data }).then(function (d) {
      delete f.dataset.busy; if (b) b.classList.remove("busy");
      if (!d.ok) {
        if (quick && b) b.classList.toggle("on");
        if (b && b.dataset.was) { b.innerHTML = b.dataset.was; b.classList.remove("done"); delete b.dataset.was; }
        toast(d.error || d.message || "That did not work. Please try again.", true); return;
      }
      if (act === "like") { setCount($("[data-like-n]", post), d.count, "like"); b.classList.toggle("on", d.on); }
      else if (act === "clike") { b.classList.toggle("on", d.on); var cn = $("[data-clike-n]", b); if (cn) cn.textContent = d.count ? d.count : ""; }
      else if (act === "save" || act === "jobsave") { b.classList.toggle("on", d.on); if (d.message) toast(d.message); }
      else if (act === "delete") { post.classList.add("gone"); setTimeout(function () { post.remove(); }, 350); toast(d.message); }
      else if (act === "fewer") { post.classList.add("gone"); setTimeout(function () { post.remove(); }, 350); toast(d.message); }
      else if (act === "publish") { var n = htmlToNode(d.html).firstElementChild; n.classList.add("new"); post.replaceWith(n); toast(d.message); }
      else if (act === "comment") {
        var list = $("[data-cmt-list]", post), none = $("[data-cmt-none]", post); if (none) none.remove();
        var holder = d.parent ? $("#c-" + d.parent + " [data-replies]", post) : null, node = htmlToNode(d.html);
        if (holder) {
          var wrapR = document.createElement("div"); wrapR.appendChild(node); holder.appendChild(wrapR);
          var tg = holder.parentNode.querySelector(":scope > [data-thread-t]");
          if (tg) { tg.dataset.n = +tg.dataset.n + 1; tg.hidden = false; threadOpen(tg, true); }
        } else list.appendChild(node);
        var added = $("#c-" + d.id, post); if (added) { added.classList.add("flash"); added.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" }); }
        f.reset(); clearReply(f); var ta0 = $("textarea", f); if (ta0) ta0.style.height = ""; setCount($("[data-cmt-n]", post), d.count, "comment");
      } else if (act === "uncomment") {
        var c = f.closest("[data-cmt]"); c.style.opacity = "0"; setTimeout(function () { c.remove(); }, 250);
        setCount($("[data-cmt-n]", post), d.count, "comment");
      } else if (act === "net") {
        var box = f.closest("[data-cbtns]"); box.replaceWith(htmlToNode(d.html)); if (d.message) toast(d.message);
        updateNetCount(d);
      } else if (act === "invite") {
        var row = f.closest("[data-invite]"); row.classList.add("gone");
        setTimeout(function () { var card = row.closest("[data-invites]"); row.remove(); if (card && !$("[data-invite]", card)) card.remove(); }, 300);
        if (d.message) toast(d.message); updateNetCount(d);
        var badge = $(".pnav a[data-key=network] em"); if (badge) { if (d.invitations) badge.textContent = d.invitations; else badge.remove(); }
      }
    }).catch(function () {
      delete f.dataset.busy; if (b) b.classList.remove("busy"); if (quick && b) b.classList.toggle("on");
      if (b && b.dataset.was) { b.innerHTML = b.dataset.was; b.classList.remove("done"); delete b.dataset.was; }
      failed();
    });
  });
  var updateNetCount = function (d) {
    var el = $("[data-net-count]"); if (!el || d.connections === undefined) return;
    el.textContent = plural(d.connections, "connection") + (d.invitations ? ". " + plural(d.invitations, "invitation") : "");
  };

  /* post menu: edit in place, report, copy link */
  document.addEventListener("click", function (e) {
    var sh = e.target.closest("[data-share]");
    if (sh) { e.preventDefault(); share(sh.dataset.share); var d0 = sh.closest("details"); if (d0) d0.open = false; return; }
    var ed = e.target.closest("[data-edit]");
    if (ed) {
      var post = ed.closest("[data-post]"), body = $("[data-body]", post); ed.closest("details").open = false;
      if ($(".post-edit", post)) return;
      var pt = $(".post-text", body), text = pt ? (pt.dataset.raw || pt.innerText) : "";
      var wrap = document.createElement("div"); wrap.className = "post-edit";
      wrap.innerHTML = '<label class="sr">Edit post</label><textarea maxlength="3000" data-mention></textarea><div class="acts"><button type="button" class="btn-line sm" data-x>Cancel</button><button type="button" class="btn-main sm" data-ok>Save</button></div>';
      var ta = $("textarea", wrap); ta.value = text; untoken(ta); body.hidden = true; body.after(wrap); ta.focus();
      $("[data-x]", wrap).addEventListener("click", function () { wrap.remove(); body.hidden = false; });
      $("[data-ok]", wrap).addEventListener("click", function () {
        var ok = this; ok.classList.add("busy"); var fd = new FormData(); fd.append("body", withTokens(ta));
        call(ed.dataset.edit, { method: "POST", body: fd }).then(function (d) {
          ok.classList.remove("busy");
          if (!d.ok) { toast(d.error, true); return; }
          body.innerHTML = d.html; wrap.remove(); body.hidden = false; toast(d.message);
        }).catch(function () { ok.classList.remove("busy"); failed(); });
      });
      return;
    }
    var au = e.target.closest("[data-audience]");
    if (au) {
      var dd = au.closest("details"); if (dd) dd.open = false;
      var cardA = au.closest("[data-post]");
      var opts = [["all", "All members"], ["school", "My school"], ["class", "My class"], ["me", "Only me"]];
      var ma = document.createElement("div"); ma.className = "cmodal";
      ma.innerHTML = '<form class="cbox sm-box" role="dialog" aria-modal="true" aria-label="Who can see this post"><div class="cbox-h"><b>Who can see this post</b><button type="button" class="xbtn" data-close aria-label="Close">&#215;</button></div><div class="cbox-b"><div class="aud-opts"></div><p class="muted small">Choose Only me to keep a post for yourself. You can share it later.</p></div><div class="cbox-f"><span class="grow"></span><button type="button" class="btn-line sm" data-close>Cancel</button><button type="submit" class="btn-main sm">Save</button></div></form>';
      var box = $(".aud-opts", ma);
      opts.forEach(function (o) {
        var l = document.createElement("label"); l.className = "aud";
        l.innerHTML = '<input type="radio" name="audience"><span></span>';
        $("input", l).value = o[0]; $("input", l).checked = o[0] === au.dataset.current; $("span", l).textContent = o[1];
        box.appendChild(l);
      });
      document.body.appendChild(ma); openModal(ma);
      var af = $("form", ma);
      af.addEventListener("submit", function (ev) {
        ev.preventDefault(); var sb = $("button[type=submit]", af); sb.classList.add("busy");
        call(au.dataset.audience, { method: "POST", body: new FormData(af) }).then(function (d) {
          closeModal(ma); ma.remove();
          if (!d.ok) { toast(d.error || "Please try again.", true); return; }
          var n = htmlToNode(d.html).firstElementChild; cardA.replaceWith(n); toast(d.message);
        }).catch(function () { sb.classList.remove("busy"); failed(); });
      });
      ma.addEventListener("click", function (ev) { if (ev.target === ma || ev.target.closest("[data-close]")) { closeModal(ma); ma.remove(); } });
      return;
    }
    var rp = e.target.closest("[data-report]");
    if (rp) {
      rp.closest("details").open = false;
      var m = document.createElement("div"); m.className = "cmodal";
      m.innerHTML = '<form class="cbox sm-box" role="dialog" aria-modal="true" aria-label="Report this post"><div class="cbox-h"><b>Report this post</b><button type="button" class="xbtn" data-close aria-label="Close">&#215;</button></div><div class="cbox-b"><label class="fld">Reason<select name="reason"><option value="spam">Spam or selling</option><option value="abuse">Abusive or hateful</option><option value="false">False information</option><option value="private">Shares private details</option><option value="other">Something else</option></select></label><label class="fld">More detail<input type="text" name="note" maxlength="300" placeholder="Optional"></label></div><div class="cbox-f"><span class="grow"></span><button type="button" class="btn-line sm" data-close>Cancel</button><button type="submit" class="btn-main sm">Send report</button></div></form>';
      document.body.appendChild(m); openModal(m);
      var rf = $("form", m);
      rf.addEventListener("submit", function (ev) {
        ev.preventDefault(); var sb = $("button[type=submit]", rf); sb.classList.add("busy");
        call(rp.dataset.report, { method: "POST", body: new FormData(rf) }).then(function (d) {
          closeModal(m); m.remove(); toast(d.ok ? d.message : (d.error || "Please try again."), !d.ok);
        }).catch(function () { sb.classList.remove("busy"); failed(); });
      });
      m.addEventListener("click", function (ev) { if (ev.target === m || ev.target.closest("[data-close]")) { closeModal(m); m.remove(); } });
    }
  });

  /* comments open under the post, with a skeleton while they load */
  document.addEventListener("click", function (e) {
    var c = e.target.closest("[data-comments]"); if (!c) return;
    var post = c.closest("[data-post]"), box = $("[data-cmts]", post);
    if (!box.hidden && box.dataset.loaded) { box.hidden = true; return; }
    box.hidden = false;
    if (box.dataset.loaded) { var i0 = $("[name=body]", box); if (i0) i0.focus(); return; }
    box.innerHTML = '<div class="cmt"><span class="av sm skel"></span><div class="grow"><div class="skel skel-line" style="width:40%"></div><div class="skel skel-line" style="width:80%"></div></div></div>';
    call(c.dataset.comments).then(function (d) {
      box.innerHTML = d.html; box.dataset.loaded = "1";
      var target = /^#c-\d+$/.test(location.hash) ? $(location.hash, box) : null;
      if (target) { var fold = target.closest("[data-replies]"); if (fold && fold.hidden) { var ft = fold.parentNode.querySelector(":scope > [data-thread-t]"); if (ft) threadOpen(ft, true); } target.classList.add("flash"); target.scrollIntoView({ block: "center" }); }
      else { var i = $("[name=body]", box); if (i && !c.dataset.auto) i.focus(); }
    })
      .catch(function () { box.hidden = true; failed(); });
  });

  var openLinked = $("[data-post] [data-comments]");
  if (openLinked && /^#c-\d+$/.test(location.hash) && $$("[data-post]").length === 1) { openLinked.dataset.auto = "1"; openLinked.click(); }

  /* replies, earlier replies, searching and sending a comment on */
  var clearReply = function (f) { var p = $("[data-cmt-parent]", f), to = $("[data-cmt-to]", f); if (p) p.value = ""; if (to) { to.hidden = true; to.textContent = ""; } };
  document.addEventListener("click", function (e) {
    var r = e.target.closest("[data-creply]");
    if (r) {
      var cm = r.closest("[data-cmt]"), box = r.closest("[data-cmts]"), f = $(".cmt-form", box), ta = $("textarea", f);
      $("[data-cmt-parent]", f).value = cm.dataset.cmt;
      var to = $("[data-cmt-to]", f); to.hidden = false; to.textContent = "Replying to " + cm.dataset.name;
      var x = document.createElement("button"); x.type = "button"; x.setAttribute("aria-label", "Stop replying"); x.innerHTML = "&#215;";
      x.addEventListener("click", function () { clearReply(f); }); to.appendChild(x);
      if (ta.value.indexOf("@" + cm.dataset.name) < 0 && cm.dataset.uid) { ta.value = "@" + cm.dataset.name + " " + ta.value; addPick(ta, cm.dataset.name, cm.dataset.uid); }
      ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length);
      f.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
      return;
    }
    var tt = e.target.closest("[data-thread-t]");
    if (tt) { threadOpen(tt, tt.getAttribute("aria-expanded") !== "true"); return; }
    var cs = e.target.closest("[data-cshare]");
    if (cs) { var dd = cs.closest("details"); if (dd) dd.open = false; shareComment(cs.dataset.cshare); }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Enter" || e.shiftKey || !e.target.matches(".cmt-form textarea") || matchMedia("(max-width:1024px)").matches) return;
    if (mbox && !mbox.hidden) return;
    e.preventDefault(); e.target.form.requestSubmit();
  });
  var csTimer = null;
  document.addEventListener("input", function (e) {
    var sf = e.target.closest && e.target.closest("[data-cmt-search]"); if (!sf) return;
    clearTimeout(csTimer);
    csTimer = setTimeout(function () {
      var box = sf.closest("[data-cmts]"), q = $("input", sf).value;
      call(sf.getAttribute("action") + "?q=" + encodeURIComponent(q)).then(function (d) {
        box.innerHTML = d.html; var inp = $("[data-cmt-search] input", box); if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); }
      }).catch(failed);
    }, 300);
  });
  document.addEventListener("submit", function (e) { if (e.target.matches("[data-cmt-search]")) e.preventDefault(); });
  var shareComment = function (url) {
    var m = document.createElement("div"); m.className = "cmodal";
    m.innerHTML = '<form class="cbox sm-box" role="dialog" aria-modal="true" aria-label="Send to a connection"><div class="cbox-h"><b>Send to a connection</b><button type="button" class="xbtn" data-close aria-label="Close">&#215;</button></div><div class="cbox-b"><label class="fld">Find a connection<input type="search" data-find placeholder="Type a name" autocomplete="off"></label><div class="pick-list" data-picks></div><label class="fld">Add a note<input type="text" name="note" maxlength="500" placeholder="Optional"></label></div><div class="cbox-f"><span class="grow"></span><button type="button" class="btn-line sm" data-close>Cancel</button><button type="submit" class="btn-main sm">Send</button></div></form>';
    document.body.appendChild(m); openModal(m);
    var form = $("form", m), find = $("[data-find]", m), list = $("[data-picks]", m), t = null;
    var load = function () {
      call(PEOPLE_URL + "?for=message&q=" + encodeURIComponent(find.value)).then(function (d) {
        list.innerHTML = "";
        (d.people || []).forEach(function (p, i) {
          var l = document.createElement("label"); l.className = "aud";
          l.innerHTML = '<input type="radio" name="to"><span></span><small></small>';
          $("input", l).value = p.id; if (i === 0) $("input", l).checked = true; $("span", l).textContent = p.name; $("small", l).textContent = p.line;
          list.appendChild(l);
        });
        if (!list.children.length) list.innerHTML = '<p class="muted small">No connections match.</p>';
      }).catch(function () {});
    };
    find.addEventListener("input", function () { clearTimeout(t); t = setTimeout(load, 220); }); load();
    form.addEventListener("submit", function (ev) {
      ev.preventDefault(); var sb = $("button[type=submit]", form); sb.classList.add("busy");
      call(url, { method: "POST", body: new FormData(form) }).then(function (d) {
        sb.classList.remove("busy");
        if (!d.ok) { toast(d.error || "Please try again.", true); return; }
        closeModal(m); m.remove(); toast(d.message);
      }).catch(function () { sb.classList.remove("busy"); failed(); });
    });
    m.addEventListener("click", function (ev) { if (ev.target === m || ev.target.closest("[data-close]")) { closeModal(m); m.remove(); } });
  };

  /* photo and video viewer */
  var openViewer = function (t) {
    var gal = t.closest("[data-gallery]"), items = $$("i", $("template", gal).content).map(function (i) { return { kind: i.dataset.kind, src: i.dataset.src }; });
    var at = +t.dataset.view, v = document.createElement("div"); v.className = "viewer"; v.setAttribute("role", "dialog"); v.setAttribute("aria-modal", "true");
    var draw = function () {
      var it = items[at];
      v.innerHTML = (it.kind === "video" ? '<video controls autoplay playsinline></video>' : '<img alt="">') +
        '<button type="button" class="vx" aria-label="Close">&#215;</button>' + (items.length > 1 ? '<button type="button" class="vp" aria-label="Previous">&#8249;</button><button type="button" class="vn" aria-label="Next">&#8250;</button><span class="vc">' + (at + 1) + ' of ' + items.length + '</span>' : '');
      v.firstChild.src = it.src;
    };
    var close = function () { v.remove(); document.body.style.overflow = ""; document.removeEventListener("keydown", keys); };
    var go = function (n) { at = (at + n + items.length) % items.length; draw(); };
    var keys = function (k) { if (k.key === "Escape") close(); if (k.key === "ArrowRight") go(1); if (k.key === "ArrowLeft") go(-1); };
    v.addEventListener("click", function (k) { if (k.target === v || k.target.classList.contains("vx")) close(); if (k.target.classList.contains("vp")) go(-1); if (k.target.classList.contains("vn")) go(1); });
    var sx = 0; v.addEventListener("touchstart", function (k) { sx = k.touches[0].clientX; }, { passive: true });
    v.addEventListener("touchend", function (k) { var dx = k.changedTouches[0].clientX - sx; if (Math.abs(dx) > 50 && items.length > 1) go(dx < 0 ? 1 : -1); });
    document.addEventListener("keydown", keys); draw(); document.body.appendChild(v); document.body.style.overflow = "hidden";
  };
  /* a double tap on a post photo likes it, with a heart; a single tap opens the viewer */
  var heart = function (tile) {
    var h = document.createElement("span"); h.className = "heart-burst"; h.setAttribute("aria-hidden", "true");
    h.innerHTML = '<svg viewBox="0 0 24 24"><path d="M12 20s-7-4.4-9.2-9A5 5 0 0 1 12 6a5 5 0 0 1 9.2 5C19 15.6 12 20 12 20z"/></svg>';
    tile.appendChild(h); setTimeout(function () { h.remove(); }, 900);
  };
  var tapTimer = null, tapOn = null;
  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-view]"); if (!t) return;
    var post = t.closest(".post"), likeBtn = post ? $('form[data-act="like"] button', post) : null;
    if (!likeBtn) { openViewer(t); return; }
    if (tapTimer && tapOn === t) {
      clearTimeout(tapTimer); tapTimer = null; heart(t);
      if (!likeBtn.classList.contains("on")) likeBtn.click();
      return;
    }
    clearTimeout(tapTimer); tapOn = t;
    tapTimer = setTimeout(function () { tapTimer = null; openViewer(t); }, 260);
  });

  /* ─── home feed: filters and load more without leaving the page ─── */
  var feed = $("[data-feed]");
  if (feed) {
    var more = $("[data-load-more]");
    var skel = function () { return '<div class="cd post skelpost"><div class="post-h"><span class="av skel"></span><div class="grow"><div class="skel skel-line" style="width:35%"></div><div class="skel skel-line" style="width:55%"></div></div></div><div class="skel" style="height:140px;margin:14px 0;border-radius:16px"></div></div>'; };
    var setMore = function (has, before) { more.hidden = !has; more.dataset.before = before || ""; };
    more.addEventListener("click", function () {
      more.classList.add("busy"); var holder = document.createElement("div"); holder.className = "feed"; holder.innerHTML = skel() + skel(); feed.appendChild(holder);
      call(feed.dataset.moreUrl + "?f=" + encodeURIComponent(feed.dataset.filter) + "&before=" + encodeURIComponent(more.dataset.before)).then(function (d) {
        holder.remove(); more.classList.remove("busy"); feed.appendChild(htmlToNode(d.html)); setMore(d.more, d.before);
      }).catch(function () { holder.remove(); more.classList.remove("busy"); failed(); });
    });
    var showFilter = function (key) {
      $$("[data-feed-chips] a").forEach(function (a) { var on = a.dataset.f === key; a.classList.toggle("on", on); if (on) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); });
      feed.dataset.filter = key; feed.innerHTML = skel() + skel(); more.hidden = true; startBar();
      call("/portal/home/?f=" + encodeURIComponent(key)).then(function (d) { stopBar(); feed.innerHTML = d.html; setMore(d.more, d.before); history.replaceState(null, "", "?f=" + key); })
        .catch(function () { stopBar(); failed(); });
    };
    $$("[data-feed-chips] a, [data-feed-link]").forEach(function (a) {
      a.addEventListener("click", function (e) { e.preventDefault(); var k = a.dataset.f || a.dataset.feedLink; showFilter(k); if (a.dataset.feedLink) feed.scrollIntoView({ behavior: "smooth", block: "start" }); });
    });
  }

  /* ─── create window ─── */
  var creator = $("[data-composer]");
  if (creator) {
    var cform = $("form", creator), input = $("[data-files]", cform), thumbs = $("[data-thumbs]", cform), drop = $("[data-drop]", cform);
    var kind = $("[data-kind]", cform), qchip = $("[data-qchip]", cform), bodyIn = $("[data-body-in]", cform), upbar = $("[data-upbar]", cform);
    var files = [], LIMIT = { image: 10, video: 60, file: 10 }, sending = false, changed = false;
    var kindOf = function (f) {
      var n = f.name.toLowerCase();
      if (/\.(jpe?g|png|webp|heic|heif)$/.test(n)) return "image";
      if (/\.mp4$/.test(n)) return "video";
      if (/\.pdf$/.test(n)) return "file";
      return "";
    };
    var setAsk = function (on) {
      kind.value = on ? "question" : "post"; qchip.hidden = !on;
      bodyIn.placeholder = on ? "Ask your classmates a question" : "Share news with your classmates";
    };
    var open = function (opts) {
      setAsk(!!(opts && opts.ask)); openModal(creator);
      if (opts && opts.pick) setTimeout(function () { input.click(); }, 120);
    };
    var close = function () {
      if (sending) return;
      var go = function () { closeModal(creator); cform.reset(); files = []; drawThumbs(); setAsk(false); changed = false; };
      if (changed && (bodyIn.value.trim() || files.length)) confirmBox("Discard this post?", go); else go();
    };
    $$("[data-open-create]").forEach(function (b) { b.addEventListener("click", function () { open({ ask: b.hasAttribute("data-ask"), pick: b.hasAttribute("data-pick") }); }); });
    creator.addEventListener("click", function (e) { if (e.target === creator || e.target.closest("[data-close]")) { e.stopPropagation(); close(); } }, true);
    $("[data-unask]", cform).addEventListener("click", function () { setAsk(false); });
    bodyIn.addEventListener("input", function () { changed = true; });
    var drawThumbs = function () {
      thumbs.innerHTML = "";
      files.forEach(function (f, i) {
        var t = document.createElement("div"), k = kindOf(f);
        t.className = "thumb" + (k === "file" ? " file" : "");
        if (k === "image" && !/\.hei[cf]$/i.test(f.name)) { var im = document.createElement("img"); im.alt = ""; im.src = URL.createObjectURL(f); t.appendChild(im); }
        else if (k === "video") { var vd = document.createElement("video"); vd.muted = true; vd.src = URL.createObjectURL(f) + "#t=0.1"; t.appendChild(vd); var em = document.createElement("em"); em.textContent = "Video"; t.appendChild(em); }
        else { t.className = "thumb file"; t.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 3h8l4 4v14H6zM14 3v4h4"/></svg><span></span>'; $("span", t).textContent = f.name; }
        var x = document.createElement("button"); x.type = "button"; x.setAttribute("aria-label", "Remove " + f.name); x.innerHTML = "&#215;";
        x.addEventListener("click", function () { files.splice(i, 1); drawThumbs(); });
        t.appendChild(x); thumbs.appendChild(t);
      });
    };
    var videoLength = function (f) {
      return new Promise(function (resolve) {
        var v = document.createElement("video"); v.preload = "metadata";
        v.onloadedmetadata = function () { URL.revokeObjectURL(v.src); resolve(v.duration); };
        v.onerror = function () { resolve(0); }; v.src = URL.createObjectURL(f);
      });
    };
    var addFiles = function (list) {
      Array.prototype.slice.call(list).reduce(function (chain, f) {
        return chain.then(function () {
          if (files.length >= 10) { toast("Add up to 10 files at a time.", true); return; }
          var k = kindOf(f);
          if (!k) { toast(f.name + " is not a photo, MP4 video or PDF file.", true); return; }
          if (f.size > LIMIT[k] * 1024 * 1024) { toast(f.name + " is larger than " + LIMIT[k] + " MB.", true); return; }
          if (k !== "video") { files.push(f); return; }
          return videoLength(f).then(function (sec) { if (sec > 121) toast(f.name + " is longer than 2 minutes.", true); else files.push(f); });
        });
      }, Promise.resolve()).then(function () { changed = true; drawThumbs(); });
    };
    input.addEventListener("change", function () { addFiles(input.files); input.value = ""; });
    ["dragenter", "dragover"].forEach(function (n) { drop.addEventListener(n, function (e) { e.preventDefault(); drop.classList.add("over"); }); });
    ["dragleave", "drop"].forEach(function (n) { drop.addEventListener(n, function (e) { e.preventDefault(); drop.classList.remove("over"); }); });
    drop.addEventListener("drop", function (e) { if (e.dataTransfer) addFiles(e.dataTransfer.files); });
    creator.addEventListener("dragover", function (e) { e.preventDefault(); });
    cform.addEventListener("submit", function (e) {
      e.preventDefault(); if (sending) return;
      var b = e.submitter || $("button[value=publish]", cform);
      if (!bodyIn.value.trim() && !files.length) { toast("Write something or add a photo, video or file.", true); bodyIn.focus(); return; }
      var data = new FormData(cform); data.delete("files"); files.forEach(function (f) { data.append("files", f); }); data.set("action", b.value);
      sending = true; b.classList.add("busy"); $$("button", cform).forEach(function (x) { x.disabled = true; });
      var xhr = new XMLHttpRequest(); xhr.open("POST", cform.getAttribute("action")); xhr.setRequestHeader("X-Requested-With", "fetch"); xhr.setRequestHeader("X-CSRFToken", csrf());
      if (files.length) {
        upbar.hidden = false;
        xhr.upload.onprogress = function (p) { if (!p.lengthComputable) return; var pc = Math.round(p.loaded / p.total * 100); $("i", upbar).style.width = pc + "%"; $("span", upbar).textContent = pc < 100 ? "Uploading " + pc + "%" : "Getting it ready"; };
      }
      var done = function () { sending = false; b.classList.remove("busy"); $$("button", cform).forEach(function (x) { x.disabled = false; }); upbar.hidden = true; $("i", upbar).style.width = "0"; };
      xhr.onload = function () {
        done(); var d; try { d = JSON.parse(xhr.responseText); } catch (err) { failed(); return; }
        if (!d.ok) { toast(d.error || "Please try again.", true); return; }
        changed = false; files = []; cform.reset(); drawThumbs(); closeModal(creator); setAsk(false); toast(d.message);
        if (feed) {
          var empty = $("[data-feed-empty]", feed); if (empty) empty.remove();
          var n = htmlToNode(d.html).firstElementChild; n.classList.add("new"); feed.insertBefore(n, feed.firstChild);
          n.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      };
      xhr.onerror = function () { done(); failed(); };
      xhr.send(data);
    });
  }

  /* ─── network: filters apply as you type or pick, with the results fading while they load ─── */
  var live = $("form[data-live]");
  if (live) {
    var results = $("[data-results]"), timer = null, ctrl = null;
    var load = function (url) {
      results.classList.add("loading");
      if (ctrl && ctrl.abort) ctrl.abort();
      ctrl = window.AbortController ? new AbortController() : null;
      fetch(url, { headers: { "X-Requested-With": "fetch" }, credentials: "same-origin", signal: ctrl ? ctrl.signal : undefined })
        .then(function (r) { return r.json(); })
        .then(function (d) { results.innerHTML = d.html; results.classList.remove("loading"); history.replaceState(null, "", url.replace(/([?&])partial=1&?/, "$1")); })
        .catch(function (err) { if (err.name !== "AbortError") { results.classList.remove("loading"); failed(); } });
    };
    var query = function () { var p = new URLSearchParams(new FormData(live)); Array.from(p.keys()).forEach(function (k) { if (!p.get(k)) p.delete(k); }); if (p.get("show") === "everyone") p.delete("show"); return p.toString(); };
    live.addEventListener("input", function (e) { if (e.target.type === "search") { clearTimeout(timer); timer = setTimeout(function () { load("?" + query()); }, 350); } });
    live.addEventListener("change", function (e) { if (e.target.type !== "search") load("?" + query()); });
    live.addEventListener("submit", function (e) { e.preventDefault(); load("?" + query()); });
    results.addEventListener("click", function (e) { var a = e.target.closest("a[data-page]"); if (!a) return; e.preventDefault(); load(a.getAttribute("href")); results.scrollIntoView({ behavior: "smooth", block: "start" }); });
  }

  /* ─── messages ─── */
  var thread = $("[data-thread]"), chatForm = $("[data-chat-form]");
  var convSearch = $("[data-conv-search]"), convs = $("[data-convs]"), convMore = $("[data-conv-more]"), convPage = 1, convTimer = null;
  var convUrl = function (page) {
    var p = new URLSearchParams({ page: page });
    if (convSearch && convSearch.value.trim()) p.set("q", convSearch.value.trim());
    if (convs.dataset.active) p.set("active", convs.dataset.active);
    if (convs.dataset.tab) p.set("tab", convs.dataset.tab);
    return convs.dataset.url + "?" + p.toString();
  };
  var loadConvs = function (page) {
    return call(convUrl(page)).then(function (d) {
      if (page === 1) convs.innerHTML = d.html || ""; else convs.appendChild(htmlToNode(d.html || ""));
      convPage = page; if (convMore) convMore.hidden = !d.more;
    });
  };
  if (convs && convSearch) convSearch.addEventListener("input", function () { clearTimeout(convTimer); convTimer = setTimeout(function () { loadConvs(1).catch(function () {}); }, 320); });
  if (convs && convMore) convMore.addEventListener("click", function () {
    convMore.disabled = true; convMore.textContent = "Please wait";
    loadConvs(convPage + 1).catch(function () { toast("Could not load more. Please try again.", true); }).then(function () { convMore.disabled = false; convMore.textContent = "Show more"; });
  });
  if (thread) {
    var bottom = function (smooth) { thread.scrollTo({ top: thread.scrollHeight, behavior: smooth ? "smooth" : "auto" }); };
    var found = thread.dataset.found ? $('.msg[data-id="' + thread.dataset.found + '"]', thread) : null;
    if (found) { found.scrollIntoView({ block: "center" }); found.classList.add("found"); } else bottom(false);
    /* photos load after the page, so stay at the newest message while they arrive */
    var settled = false;
    setTimeout(function () { settled = true; }, 4000);
    thread.addEventListener("load", function (e) {
      if (e.target.tagName !== "IMG") return;
      if (!found && (!settled || thread.scrollHeight - thread.scrollTop - thread.clientHeight < 400)) bottom(false);
    }, true);
    thread.addEventListener("wheel", function () { settled = true; }, { passive: true });
    thread.addEventListener("touchstart", function () { settled = true; }, { passive: true });
    /* earlier messages load as the reader scrolls up, keeping their place */
    var loadingOlder = false;
    var loadOlder = function () {
      if (loadingOlder || !thread.hasAttribute("data-more") || !thread.dataset.first) return;
      loadingOlder = true;
      call(thread.dataset.olderUrl + "?before=" + thread.dataset.first).then(function (d) {
        var row = $("[data-older-row]", thread), height = thread.scrollHeight;
        if (d.html) thread.insertBefore(htmlToNode(d.html), row ? row.nextSibling : thread.firstChild);
        var prev = "";
        $$(".day", thread).forEach(function (day) { var t = day.textContent.trim(); if (t === prev) day.remove(); prev = t; });
        if (d.first) thread.dataset.first = d.first;
        if (!d.more) { thread.removeAttribute("data-more"); if (row) row.remove(); }
        thread.scrollTop += thread.scrollHeight - height;
      }).catch(function () {}).then(function () { loadingOlder = false; });
    };
    thread.addEventListener("scroll", function () { if (thread.scrollTop < 80) loadOlder(); }, { passive: true });
    var lastId = +thread.dataset.last || 0, wait = 3000, poller = null;
    var addMsgs = function (html) {
      var empty = $("[data-chat-empty]", thread); if (empty) empty.remove();
      var near = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 140;
      thread.appendChild(htmlToNode(html)); if (near) bottom(true);
    };
    var swapMsg = function (id, html) {
      var old = document.getElementById("m-" + id); if (!old) return null;
      var n = htmlToNode(html).firstElementChild; if (!n) return null;
      n.style.animation = "none"; old.replaceWith(n); return n;
    };
    /* reactions, delete for me or everyone, and undo */
    var pick = $("[data-react-pick]"), menu = $("[data-msg-menu]"), target = null;
    var urlFor = function (kind, id) { return thread.dataset[kind + "Url"].replace(/\/0\//, "/" + id + "/"); };
    var closePops = function () {
      if (pick) pick.hidden = true; if (menu) menu.hidden = true;
      if (target) target.classList.remove("picked"); target = null;
    };
    var place = function (pop, anchor) {
      pop.hidden = false;
      var r = anchor.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
      var left = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - w - 8));
      var top = r.top - h - 8; if (top < 8) top = r.bottom + 8;
      pop.style.left = left + "px"; pop.style.top = top + "px";
    };
    var post = function (url, fields) {
      var data = new FormData(); Object.keys(fields || {}).forEach(function (k) { data.append(k, fields[k]); });
      return call(url, { method: "POST", body: data });
    };
    var react = function (msg, kind) {
      post(urlFor("react", msg.dataset.id), { kind: kind }).then(function (d) {
        if (!d.ok) { toast(d.error || "Could not react. Please try again.", true); return; }
        var n = swapMsg(msg.dataset.id, d.html); if (n) { var rs = $(".reacts", n); if (rs) rs.classList.add("pop"); }
      }).catch(failed);
    };
    var undo = function (id) {
      post(urlFor("undo", id)).then(function (d) {
        if (!d.ok) { toast(d.error || "Too late to undo.", true); return; }
        var gone = document.getElementById("m-" + id);
        if (gone) swapMsg(id, d.html);
        else {
          var after = null;
          $$(".msg", thread).some(function (m) { if (+m.dataset.id > id) { after = m; return true; } return false; });
          var n = htmlToNode(d.html).firstElementChild; if (after) thread.insertBefore(n, after); else thread.appendChild(n);
        }
        toast("Message restored.");
      }).catch(failed);
    };
    var remove = function (msg, who) {
      var id = +msg.dataset.id;
      post(urlFor("delete", id), { "for": who }).then(function (d) {
        if (!d.ok) { toast(d.error || "Could not delete. Please try again.", true); return; }
        if (d.removed) { msg.classList.add("leaving"); setTimeout(function () { msg.remove(); }, 260); }
        else swapMsg(id, d.html);
        toast(d.message, false, { label: "Undo", run: function () { undo(id); } });
      }).catch(failed);
    };
    thread.addEventListener("click", function (e) {
      var msg = e.target.closest(".msg"); if (!msg || msg.classList.contains("sending")) return;
      var chipBtn = e.target.closest("[data-react]");
      if (chipBtn) { react(msg, chipBtn.dataset.react); return; }
      var open = e.target.closest("[data-react-open]");
      if (open && pick) { closePops(); target = msg; msg.classList.add("picked"); place(pick, open); return; }
      var more = e.target.closest("[data-msg-more]");
      if (more && menu) {
        closePops(); target = msg; msg.classList.add("picked");
        $("[data-del=everyone]", menu).hidden = !msg.hasAttribute("data-unsend"); place(menu, more);
      }
    });
    if (pick) pick.addEventListener("click", function (e) { var b = e.target.closest("[data-pick]"); if (b && target) { var m = target; closePops(); react(m, b.dataset.pick); } });
    if (menu) menu.addEventListener("click", function (e) { var b = e.target.closest("[data-del]"); if (b && target) { var m = target; closePops(); remove(m, b.dataset.del); } });
    document.addEventListener("click", function (e) { if (target && !e.target.closest("[data-react-pick],[data-msg-menu],[data-react-open],[data-msg-more]")) closePops(); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") closePops(); });
    thread.addEventListener("scroll", function () { if (target) closePops(); }, { passive: true });
    /* a double click on a message loves it */
    thread.addEventListener("dblclick", function (e) { var m = e.target.closest(".msg:not(.gone)"); if (m && !e.target.closest("a,button,audio,textarea")) react(m, "love"); });
    var poll = function () {
      clearTimeout(poller);
      if (document.hidden) { poller = setTimeout(poll, 15000); return; }
      call(thread.dataset.poll + "?after=" + lastId + "&since=" + encodeURIComponent(thread.dataset.since || "")).then(function (d) {
        if (d.html) { addMsgs(d.html); wait = 3000; } else { wait = Math.min(wait + 1000, 8000); }
        lastId = Math.max(lastId, d.last || 0);
        if (d.now) thread.dataset.since = d.now;
        (d.changed || []).forEach(function (c) { swapMsg(c.id, c.html); });
        if (statusLine && "status" in d) {
          statusLine.textContent = d.typing ? (typeof d.typing === "string" ? d.typing : "typing") : "";
          if (d.typing) statusLine.appendChild(htmlToNode('<span class="typing-dots"><i></i><i></i><i></i></span>'));
          if (!d.typing) statusLine.textContent = d.status || statusLine.dataset.default || "";
          if (d.typing) wait = 2500;
        }
        if (d.seen) $$(".msg.mine").forEach(function (m) { if (+m.dataset.id <= d.seen) { var t = $(".tick", m); if (t) { t.classList.add("seen"); t.setAttribute("aria-label", "Seen"); } } });
        poller = setTimeout(poll, wait);
      }).catch(function () { poller = setTimeout(poll, 10000); });
    };
    var statusLine = $(".chat-h [data-status]");
    poller = setTimeout(poll, wait);
    /* the other side sees "typing" while this person writes, at most one ping every four seconds */
    var typedAt = 0, typingBox = $("[data-chat-body]");
    if (typingBox && thread.dataset.typingUrl) typingBox.addEventListener("input", function () {
      if (Date.now() - typedAt < 4000 || !typingBox.value.trim()) return;
      typedAt = Date.now();
      call(thread.dataset.typingUrl, { method: "POST", body: new FormData() }).catch(function () {});
    });
    /* pin and mute from the menu in the chat header */
    var moreBtn = $("[data-thread-more]"), threadMenu = $("[data-thread-menu]");
    if (moreBtn && threadMenu) {
      moreBtn.addEventListener("click", function (e) { e.stopPropagation(); threadMenu.hidden = !threadMenu.hidden; });
      document.addEventListener("click", function (e) { if (!threadMenu.hidden && !threadMenu.contains(e.target)) threadMenu.hidden = true; });
      threadMenu.addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b) return;
        var data = new FormData(), url = threadMenu.dataset.muteUrl;
        if (b.dataset.pin) { data.append("pin", b.dataset.pin); url = threadMenu.dataset.pinUrl; } else data.append("for", b.dataset.mute);
        b.disabled = true;
        call(url, { method: "POST", body: data }).then(function (d) {
          if (!d.ok) { b.disabled = false; toast(d.error || "That did not work. Please try again.", true); return; }
          toast(d.message); setTimeout(function () { location.reload(); }, 500);
        }).catch(function () { b.disabled = false; failed(); });
      });
    }
    document.addEventListener("visibilitychange", function () { if (!document.hidden) { wait = 3000; poll(); } });
    if (chatForm) {
      var bodyIn2 = $("[data-chat-body]", chatForm), fileIn = $("[data-chat-file]", chatForm), chip = $("[data-chat-chip]", chatForm);
      var quoteBox = $("[data-quote]", chatForm), replyId = $("[data-reply-id]", chatForm), commentId = $("[data-comment-id]", chatForm);
      var grow = function () { bodyIn2.style.height = "auto"; bodyIn2.style.height = Math.min(bodyIn2.scrollHeight, 140) + "px"; };
      var clearQuote = function () { replyId.value = ""; commentId.value = ""; quoteBox.hidden = true; };
      $("[data-quote-x]", chatForm).addEventListener("click", clearQuote);
      bodyIn2.addEventListener("input", grow);
      bodyIn2.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey && !matchMedia("(max-width:1024px)").matches) { e.preventDefault(); chatForm.requestSubmit(); } });
      fileIn.addEventListener("change", function () {
        var f = fileIn.files[0]; if (!f) { chip.hidden = true; return; }
        if (f.size > 15 * 1024 * 1024) { toast("Choose a file smaller than 15 MB.", true); fileIn.value = ""; return; }
        chip.hidden = false; chip.textContent = f.name;
        var x = document.createElement("button"); x.type = "button"; x.setAttribute("aria-label", "Remove file"); x.innerHTML = "&#215;";
        x.addEventListener("click", function () { fileIn.value = ""; chip.hidden = true; }); chip.appendChild(x);
      });
      /* reply to one message, and jump to the message a reply points to */
      thread.addEventListener("click", function (e) {
        var r = e.target.closest("[data-reply-msg]");
        if (r) {
          var msg = r.closest(".msg"); replyId.value = msg.dataset.id; commentId.value = "";
          $("[data-quote-who]", chatForm).textContent = "Replying to " + msg.dataset.who;
          $("[data-quote-text]", chatForm).textContent = msg.dataset.preview; quoteBox.hidden = false; bodyIn2.focus(); return;
        }
        var g = e.target.closest("[data-goto]");
        if (g) {
          var target = document.getElementById("m-" + g.dataset.goto);
          if (!target) { toast("That message is further up in the conversation."); return; }
          target.scrollIntoView({ block: "center", behavior: reduce ? "auto" : "smooth" });
          target.classList.remove("flash"); void target.offsetWidth; target.classList.add("flash");
        }
      });
      var sendData = function (data, label, restore) {
        var temp = document.createElement("div"); temp.className = "msg mine sending";
        var p = document.createElement("p"); p.textContent = label; temp.appendChild(p);
        var empty = $("[data-chat-empty]", thread); if (empty) empty.remove();
        thread.appendChild(temp); bottom(true);
        call(chatForm.getAttribute("action"), { method: "POST", body: data }).then(function (d) {
          if (!d.ok) { temp.remove(); if (restore) restore(); toast(d.error || "Not sent. Please try again.", true); return; }
          var n = htmlToNode(d.html).firstElementChild; n.style.animation = "none"; temp.replaceWith(n); lastId = Math.max(lastId, d.id);
        }).catch(function () { temp.remove(); if (restore) restore(); failed(); });
      };
      chatForm.addEventListener("submit", function (e) {
        e.preventDefault();
        if (recorder || !rec.hidden) { stopRecording(true); return; }
        var text = bodyIn2.value.trim(), f = fileIn.files[0];
        if (!text && !f && !commentId.value) return;
        var data = new FormData(chatForm);
        bodyIn2.value = ""; grow(); fileIn.value = ""; chip.hidden = true; clearQuote(); bodyIn2.focus();
        sendData(data, text || (f ? f.name : "Comment"), function () { bodyIn2.value = text; });
      });
      /* voice notes: tap the microphone to record, tap Send to send, or Cancel */
      var mic = $("[data-mic]", chatForm), rec = $("[data-rec]", chatForm), recTime = $("[data-rec-time]", chatForm);
      var recorder = null, chunks = [], recStart = 0, recTick = null, recStream = null, keep = false;
      var recType = function () {
        var types = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus", "audio/webm"];
        for (var i = 0; i < types.length; i++) if (window.MediaRecorder && MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(types[i])) return types[i];
        return "";
      };
      if (!navigator.mediaDevices || !window.MediaRecorder) mic.hidden = true;
      var showRec = function (on) { rec.hidden = !on; $(".chat-in", chatForm).hidden = on; $(".attach-b", chatForm).hidden = on; mic.hidden = on; };
      var stopRecording = function (send) {
        keep = send;
        if (recorder && recorder.state !== "inactive") recorder.stop();
        else if (!recorder) { showRec(false); if (recStream) { recStream.getTracks().forEach(function (t) { t.stop(); }); recStream = null; } }
      };
      var recFail = function (text) {
        clearInterval(recTick); if (recStream) recStream.getTracks().forEach(function (t) { t.stop(); });
        recorder = null; recStream = null; showRec(false); rec.classList.remove("live"); toast(text, true);
      };
      mic.addEventListener("click", function () {
        if (recorder) return;
        recTime.textContent = "Starting the microphone"; showRec(true);
        navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
          if (rec.hidden) { stream.getTracks().forEach(function (t) { t.stop(); }); return; }
          recStream = stream; chunks = []; keep = false;
          try {
            var type = recType();
            recorder = type ? new MediaRecorder(stream, { mimeType: type }) : new MediaRecorder(stream);
          } catch (err) { recFail("This browser cannot record voice notes."); return; }
          recorder.ondataavailable = function (ev) { if (ev.data && ev.data.size) chunks.push(ev.data); };
          recorder.onerror = function () { recFail("Recording stopped. Please try again."); };
          recorder.onstop = function () {
            clearInterval(recTick); recStream.getTracks().forEach(function (t) { t.stop(); });
            var seconds = Math.round((Date.now() - recStart) / 1000), mime = ((recorder && recorder.mimeType) || "audio/webm").split(";")[0];
            recorder = null; recStream = null; showRec(false); rec.classList.remove("live");
            if (!keep) return;
            if (seconds < 1) { toast("Record a little longer, then press Send.", true); return; }
            if (!chunks.length) { toast("Nothing was recorded. Check your microphone and try again.", true); return; }
            var ext = mime.indexOf("mp4") >= 0 ? "m4a" : mime.indexOf("ogg") >= 0 ? "ogg" : "webm";
            var data = new FormData(); data.append("csrfmiddlewaretoken", $("[name=csrfmiddlewaretoken]", chatForm).value);
            data.append("file", new File(chunks, "voice-note." + ext, { type: mime })); data.append("voice", "1"); data.append("seconds", seconds);
            if (replyId.value) data.append("reply_to", replyId.value);
            clearQuote(); sendData(data, "Voice note, " + Math.floor(seconds / 60) + ":" + ("0" + (seconds % 60)).slice(-2));
          };
          try { recorder.start(250); } catch (err) { recFail("The microphone could not start. Please try again."); return; }
          recStart = Date.now(); recTime.textContent = "Recording 0:00"; rec.classList.add("live");
          recTick = setInterval(function () {
            var sec = Math.floor((Date.now() - recStart) / 1000); recTime.textContent = "Recording " + Math.floor(sec / 60) + ":" + ("0" + (sec % 60)).slice(-2);
            if (sec >= 300) stopRecording(true);
          }, 250);
        }).catch(function () { showRec(false); toast("Allow the microphone for this site to record a voice note.", true); });
      });
      $("[data-rec-x]", chatForm).addEventListener("click", function () { stopRecording(false); });
    }
  }
  if (convs) setInterval(function () {
    if (document.hidden || convPage > 1) return;
    loadConvs(1).catch(function () {});
  }, 20000);

  /* ─── groups: pick people, with search and paging, keeping what was ticked ─── */
  $$("[data-group-form]").forEach(function (form) {
    var list = $("[data-people-list]", form), more = $("[data-people-more]", form), search = $("[data-people-search]", form);
    var count = $("[data-pick-count]", form), limit = +form.dataset.limit || 20, chosen = {}, page = 1, timer = null;
    var kindOf = function () { var k = $("[data-group-kind]:checked", form); return k ? k.value : ""; };
    var url = function (p) {
      var base = form.dataset.peopleUrl, q = new URLSearchParams({ page: p });
      if (search && search.value.trim()) q.set("q", search.value.trim());
      if (base.indexOf("?group=") < 0) { q.set("kind", kindOf()); var b = $("[data-group-batch]", form); if (b) q.set("batch", b.value); }
      return base + (base.indexOf("?") < 0 ? "?" : "&") + q.toString();
    };
    var show = function () {
      var n = Object.keys(chosen).length;
      count.textContent = n + " chosen";
      $$("[data-pick-person]", list).forEach(function (c) { c.disabled = !c.checked && n >= limit - (form.dataset.peopleUrl.indexOf("?group=") < 0 ? 1 : 0); });
    };
    var load = function (p) {
      return call(url(p)).then(function (d) {
        if (p === 1) list.innerHTML = d.html || ""; else list.appendChild(htmlToNode(d.html || ""));
        page = p; more.hidden = !d.more;
        $$("[data-pick-person]", list).forEach(function (c) { if (chosen[c.value]) c.checked = true; });
        show();
      }).catch(failed);
    };
    list.addEventListener("change", function (e) {
      var c = e.target.closest("[data-pick-person]"); if (!c) return;
      if (c.checked) chosen[c.value] = 1; else delete chosen[c.value];
      show();
    });
    form.addEventListener("submit", function () {
      $$("input[data-kept]", form).forEach(function (i) { i.remove(); });
      Object.keys(chosen).forEach(function (v) {
        if ($('[data-pick-person][value="' + v + '"]', list)) return;
        var i = document.createElement("input"); i.type = "hidden"; i.name = "people"; i.value = v; i.setAttribute("data-kept", ""); form.appendChild(i);
      });
    });
    if (search) search.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(function () { load(1); }, 320); });
    more.addEventListener("click", function () { more.disabled = true; load(page + 1).then(function () { more.disabled = false; }); });
    $$("[data-group-kind]", form).forEach(function (r) { r.addEventListener("change", function () {
      var row = $("[data-batch-row]", form); if (row) row.hidden = kindOf() !== "classmates";
      limit = kindOf() === "classmates" ? 50 : 20; chosen = {}; load(1);
    }); });
    var batch = $("[data-group-batch]", form);
    if (batch) batch.addEventListener("change", function () { chosen = {}; load(1); });
    if (form.dataset.peopleUrl.indexOf("?group=") < 0) limit = kindOf() === "classmates" ? 50 : 20;
    load(1);
  });

  /* ─── send a post, job or mentor into chats and groups ─── */
  $$("[data-share-form]").forEach(function (form) {
    var max = +form.dataset.max || 5, count = $("[data-pick-count]", form), search = $("[data-share-search]", form);
    var show = function () {
      var n = $$("[data-pick-person]:checked", form).length;
      count.textContent = n ? n + " of " + max + " chosen" : "Up to " + max;
      $$("[data-pick-person]", form).forEach(function (c) { c.disabled = !c.checked && n >= max; });
    };
    form.addEventListener("change", show);
    if (search) search.addEventListener("input", function () {
      var q = search.value.trim().toLowerCase();
      $$("[data-share-row]", form).forEach(function (r) { r.hidden = q && r.dataset.shareRow.toLowerCase().indexOf(q) < 0; });
    });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var btn = $("button[type=submit]", form);
      btn.disabled = true; btn.textContent = "Please wait";
      call(form.action || location.href, { method: "POST", body: new FormData(form) }).then(function (d) {
        if (d.ok) { toast(d.message); setTimeout(function () { history.length > 1 ? history.back() : location.assign("/portal/messages/"); }, 900); }
        else toast(d.error || "It could not be sent.", true);
      }).catch(failed).then(function () { btn.disabled = false; btn.textContent = "Send"; });
    });
  });

  $$("[data-select-all]").forEach(function (i) { i.addEventListener("focus", function () { i.select(); }); });

  /* ─── reels: the video on screen plays, the rest wait; more load near the end ─── */
  var reels = $("[data-reels]");
  if (reels) {
    var sound = false, loading = false;
    document.documentElement.style.overflow = "hidden";
    var watch = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        var v = $("video", en.target); if (!v) return;
        if (en.isIntersecting && en.intersectionRatio > 0.6) {
          v.muted = !sound; v.preload = "auto";
          var p = v.play(); if (p && p.catch) p.catch(function () { en.target.classList.add("paused"); });
          var next = en.target.nextElementSibling; if (next) { var nv = $("video", next); if (nv) nv.preload = "auto"; }
          if (!next || !next.nextElementSibling) loadMore();
        } else { v.pause(); }
      });
    }, { root: reels, threshold: [0, 0.6, 1] });
    var hook = function (scope) { $$("[data-reel]", scope).forEach(function (r) { if (!r.dataset.hooked) { r.dataset.hooked = "1"; watch.observe(r); } }); };
    var loadMore = function () {
      if (loading || reels.dataset.more === undefined) return;
      loading = true;
      call(reels.dataset.url + "?before=" + encodeURIComponent(reels.dataset.before)).then(function (d) {
        reels.appendChild(htmlToNode(d.html || "")); reels.dataset.before = d.before || "";
        if (!d.more) delete reels.dataset.more;
        hook(reels);
      }).catch(function () {}).then(function () { loading = false; });
    };
    reels.addEventListener("click", function (e) {
      var s = e.target.closest("[data-reel-sound]");
      if (s) {
        sound = !sound;
        $$("[data-reel-sound]", reels).forEach(function (b) { b.classList.toggle("on", sound); b.setAttribute("aria-label", sound ? "Turn sound off" : "Turn sound on"); });
        $$("video", reels).forEach(function (v) { v.muted = !sound; });
        return;
      }
      var v = e.target.closest(".reel-v");
      if (v) { var r = v.closest(".reel"); if (v.paused) { v.play(); r.classList.remove("paused"); } else { v.pause(); r.classList.add("paused"); } }
    });
    document.addEventListener("keydown", function (e) {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      e.preventDefault(); reels.scrollBy({ top: (e.key === "ArrowDown" ? 1 : -1) * reels.clientHeight, behavior: "smooth" });
    });
    hook(reels);
  }

  /* ─── share outside: the phone's share sheet, or copy the link ─── */
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-share-out]"); if (!b) return;
    e.preventDefault();
    var link = new URL(b.dataset.shareOut, location.origin).toString(), title = b.dataset.shareTitle || document.title;
    if (navigator.share) { navigator.share({ title: title, url: link }).catch(function () {}); return; }
    (navigator.clipboard ? navigator.clipboard.writeText(link) : Promise.reject()).then(function () { toast("Link copied."); }, function () { toast(link); });
  });

  /* ─── bell and badges: checked every half minute, new notes pop up ─── */
  var pollUrl = document.body.dataset.poll;
  if (pollUrl) {
    var lastNote = 0;
    var badge = function (key, n) {
      $$(".pnav a[data-key=" + key + "] .ic, .pdock a[href$='/" + key + "/'] .ic").forEach(function (ic) {
        var em = $("em", ic);
        if (!n) { if (em) em.remove(); return; }
        if (!em) { em = document.createElement("em"); ic.appendChild(em); }
        em.textContent = n;
      });
    };
    var check = function () {
      if (document.hidden) return;
      call(pollUrl + "?after=" + lastNote).then(function (d) {
        var dot = $("[data-bell] .dotb"); if (dot) dot.hidden = !d.notes;
        if (!thread) badge("messages", d.messages);
        if (lastNote) (d.fresh || []).forEach(function (n) {
          toast(n.text);
          var last = $("#toasts .toast:last-child span");
          if (last && n.link) { last.style.cursor = "pointer"; last.addEventListener("click", function () { location.href = n.link; }); }
        });
        lastNote = d.last || lastNote;
      }).catch(function () {});
    };
    check(); setInterval(check, 30000);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) check(); });
  }

  /* ─── event form: payment fields only when there is a fee ─── */
  var evf = $("[data-event-form]");
  if (evf) {
    /* the fee questions show only when the event needs an entry fee; the approval note only for payment before the event */
    var when = $("[name=pay_when]", evf);
    var sync2 = function () {
      var yes = !!$("input[name=has_fee][value=yes]:checked", evf);
      $$("[data-fee]", evf).forEach(function (el) { el.hidden = !yes; });
      var note = $("[data-before-note]", evf); if (note) note.hidden = !yes || !when || when.value !== "before";
    };
    evf.addEventListener("change", sync2); sync2();
  }

  /* ─── payment page waits for the phone approval ─── */
  var payBox = $("[data-payment]");
  if (payBox && payBox.dataset.state === "pending") {
    var tries = 0;
    var ask = function () {
      tries++;
      call(payBox.dataset.payment).then(function (d) { if (d.status !== "pending") location.reload(); else if (tries < 120) setTimeout(ask, 4000); }).catch(function () { setTimeout(ask, 8000); });
    };
    setTimeout(ask, 4000);
  }

  /* taking a test: the clock, saving now and then, sending when time runs out */
  var run = $("[data-test-run]");
  if (run) {
    var left = +run.dataset.seconds, clock = $("[data-clock]", run), timerBox = $("[data-timer]", run), saved = true;
    var show = function () { var m = Math.floor(left / 60), s = left % 60; clock.textContent = m + ":" + (s < 10 ? "0" : "") + s; timerBox.classList.toggle("low", left <= 60); };
    show();
    run.addEventListener("input", function () { saved = false; });
    var tick = setInterval(function () {
      left = Math.max(0, left - 1); show();
      if (left === 0) { clearInterval(tick); var f = document.createElement("input"); f.type = "hidden"; f.name = "finish"; f.value = "1"; run.appendChild(f); run.submit(); }
    }, 1000);
    setInterval(function () {
      if (saved || left === 0) return;
      saved = true;
      fetch(run.getAttribute("action"), { method: "POST", body: new FormData(run), headers: { "X-Requested-With": "fetch", "X-CSRFToken": csrf() }, credentials: "same-origin" }).catch(function () { saved = false; });
    }, 20000);
  }

  /* installable app */
  if ("serviceWorker" in navigator && location.pathname.indexOf("/portal/") === 0) {
    window.addEventListener("load", function () { navigator.serviceWorker.register("/portal/sw.js", { scope: "/portal/" }).catch(function () {}); });
  }

  /* voice notes in chat: play, pause, seek by tap or drag, change speed */
  (function () {
    var current = null;
    var clock = function (t) { t = Math.max(0, Math.round(t || 0)); return Math.floor(t / 60) + ":" + ("0" + (t % 60)).slice(-2); };
    var setup = function (box) {
      if (box._vn) return box._vn;
      var audio = new Audio(), wave = box.querySelector(".vn-wave"), bars = wave.querySelectorAll("i");
      var time = box.querySelector(".vn-time"), speed = box.querySelector(".vn-speed"), frame = 0, dragging = false;
      audio.preload = "metadata"; audio.src = box.dataset.voice;
      var total = function () { var d = audio.duration; return isFinite(d) && d > 0 ? d : (+box.dataset.seconds || 0); };
      var paint = function () {
        var len = total(), p = len ? Math.min(1, audio.currentTime / len) : 0, head = p * bars.length;
        wave.style.setProperty("--p", p); wave.setAttribute("aria-valuenow", Math.round(p * 100));
        for (var i = 0; i < bars.length; i++) { bars[i].classList.toggle("on", i < head); bars[i].classList.toggle("near", Math.abs(i - head) < 2.5); }
        time.textContent = box.classList.contains("started") ? clock(audio.currentTime) + " / " + clock(len) : clock(len);
      };
      var loop = function () { paint(); if (!audio.paused) frame = requestAnimationFrame(loop); };
      audio.addEventListener("play", function () { box.classList.add("playing", "started"); speed.hidden = false; cancelAnimationFrame(frame); loop(); });
      audio.addEventListener("pause", function () { box.classList.remove("playing"); paint(); });
      audio.addEventListener("waiting", function () { box.classList.add("loading"); });
      audio.addEventListener("playing", function () { box.classList.remove("loading"); });
      audio.addEventListener("loadedmetadata", paint);
      audio.addEventListener("ended", function () { box.classList.remove("playing", "started"); audio.currentTime = 0; paint(); });
      audio.addEventListener("error", function () { box.classList.remove("playing", "loading"); toast("The voice note could not be played.", true); });
      var seekTo = function (x) {
        var r = wave.getBoundingClientRect(), len = total();
        if (!len) return;
        audio.currentTime = Math.max(0, Math.min(1, (x - r.left) / r.width)) * len;
        box.classList.add("started"); paint();
      };
      wave.addEventListener("pointerdown", function (e) { dragging = true; wave.setPointerCapture(e.pointerId); seekTo(e.clientX); });
      wave.addEventListener("pointermove", function (e) { if (dragging) seekTo(e.clientX); });
      wave.addEventListener("pointerup", function () { if (!dragging) return; dragging = false; if (audio.paused) play(); });
      wave.addEventListener("keydown", function (e) {
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") { audio.currentTime = Math.max(0, audio.currentTime + (e.key === "ArrowRight" ? 5 : -5)); box.classList.add("started"); paint(); e.preventDefault(); }
      });
      speed.addEventListener("click", function () {
        var next = audio.playbackRate === 1 ? 1.5 : audio.playbackRate === 1.5 ? 2 : 1;
        audio.playbackRate = next; speed.textContent = next + "x";
      });
      var play = function () {
        if (current && current !== audio) current.pause();
        current = audio; box.classList.add("loading");
        audio.play().catch(function () { box.classList.remove("loading"); });
      };
      box._vn = { audio: audio, play: play };
      return box._vn;
    };
    document.addEventListener("click", function (e) {
      var btn = e.target.closest(".vn-play"); if (!btn) return;
      var vn = setup(btn.closest(".vn"));
      if (vn.audio.paused) vn.play(); else vn.audio.pause();
    });
    document.addEventListener("pointerdown", function (e) { var w = e.target.closest(".vn-wave"); if (w) setup(w.closest(".vn")); }, true);
  })();

  /* pick one member by name, used by Add a mentee */
  $$("[data-person-find]").forEach(function (find) {
    var form = find.closest("form"), list = $("[data-person-list]", form), id = $("[data-person-id]", form), timer = 0;
    var draw = function (people) {
      list.innerHTML = "";
      people.forEach(function (p) {
        var b = document.createElement("button"); b.type = "button"; b.className = "pp" + (id.value === p.id ? " on" : "");
        var av = p.photo ? document.createElement("img") : document.createElement("span"); av.className = "av sm";
        if (p.photo) { av.src = p.photo; av.alt = ""; } else { av.textContent = p.initials; }
        var t = document.createElement("span"); t.className = "pi";
        var n = document.createElement("b"); n.textContent = p.name; var l = document.createElement("small"); l.textContent = p.line;
        t.appendChild(n); t.appendChild(l); b.appendChild(av); b.appendChild(t);
        b.addEventListener("click", function () { id.value = p.id; find.value = p.name; draw([p]); });
        list.appendChild(b);
      });
    };
    find.addEventListener("input", function () {
      clearTimeout(timer); id.value = "";
      var q = find.value.trim(); if (q.length < 2) { list.innerHTML = ""; return; }
      timer = setTimeout(function () { call(PEOPLE_URL + "?q=" + encodeURIComponent(q)).then(function (d) { draw(d.people || []); }).catch(function () {}); }, 300);
    });
    form.addEventListener("submit", function (e) { if (!id.value) { e.preventDefault(); toast("Choose a member from the list.", true); } });
  });

  /* when the page buttons come into view, fetch the next page quietly so it opens at once */
  if ("IntersectionObserver" in window) {
    var fetched = {};
    var ahead = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        ahead.unobserve(en.target);
        var href = en.target.href;
        if (!href || fetched[href]) return;
        fetched[href] = true;
        var l = document.createElement("link"); l.rel = "prefetch"; l.href = href; document.head.appendChild(l);
      });
    }, { rootMargin: "300px" });
    var watchPages = function (root) { $$(".pages-nav a", root).forEach(function (a) { if (/next/i.test(a.textContent)) ahead.observe(a); }); };
    watchPages(document);
    new MutationObserver(function (ms) { ms.forEach(function (m) { m.addedNodes.forEach(function (n) { if (n.nodeType === 1) watchPages(n); }); }); })
      .observe(document.body, { childList: true, subtree: true });
  }

  /* posts read for a few seconds help pick what the member sees more of; sent in small batches */
  var seenUrl = document.body.dataset.seenUrl;
  if (seenUrl && "IntersectionObserver" in window) {
    var seenQueue = [], seenDone = {}, seenTimers = {};
    var flushSeen = function () {
      if (!seenQueue.length) return;
      var data = new FormData(); seenQueue.splice(0, 30).forEach(function (id) { data.append("ids", id); });
      data.append("csrfmiddlewaretoken", csrf());
      fetch(seenUrl, { method: "POST", body: data, credentials: "same-origin", keepalive: true, headers: { "X-Requested-With": "fetch" } }).catch(function () {});
    };
    var seenObs = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        var id = en.target.dataset.post; if (!id || seenDone[id]) return;
        if (en.isIntersecting) seenTimers[id] = setTimeout(function () { seenDone[id] = 1; seenQueue.push(id); if (seenQueue.length >= 10) flushSeen(); }, 4000);
        else clearTimeout(seenTimers[id]);
      });
    }, { threshold: 0.6 });
    var watchSeen = function (root) { $$(".post[data-post]:not(.is-draft)", root).forEach(function (p) { seenObs.observe(p); }); };
    watchSeen(document);
    new MutationObserver(function (ms) { ms.forEach(function (m) { m.addedNodes.forEach(function (n) { if (n.nodeType === 1) watchSeen(n); }); }); })
      .observe(document.body, { childList: true, subtree: true });
    setInterval(flushSeen, 15000);
    document.addEventListener("visibilitychange", function () { if (document.hidden) flushSeen(); });
  }

  /* the interests card on home can wait until later */
  var later = $("[data-interests-later]");
  if (later) later.addEventListener("click", function () {
    var card = later.closest("[data-interests-card]");
    call(later.dataset.interestsLater, { method: "POST", body: new FormData() }).catch(function () {});
    if (card) { card.style.opacity = "0"; setTimeout(function () { card.remove(); }, 250); }
  });

  /* paying: the phone and network are only needed for a mobile money prompt */
  $$("[data-pay-by]").forEach(function (box) {
    var form = box.closest("form"), fields = form ? $("[data-mobile-fields]", form) : null;
    var sync = function () { if (fields) fields.hidden = !!$("input[value=selcom]:checked", box); };
    box.addEventListener("change", sync); sync();
  });
})();
