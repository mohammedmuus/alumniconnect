(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* hero profile slideshow */
  var deck = $("#deck");
  if (deck) {
    var cards = $$(".pcard", deck), dots = $$(".dots button", deck), i = 0, n = cards.length, timer;
    var show = function (k) {
      i = (k + n) % n;
      cards.forEach(function (c, j) {
        var pos = (j - i + n) % n;
        c.className = "pcard p" + Math.min(pos, 3);
        c.setAttribute("aria-hidden", pos === 0 ? "false" : "true");
        c.tabIndex = pos === 0 ? 0 : -1;
      });
      dots.forEach(function (d, j) { d.classList.toggle("on", j === i); });
    };
    var start = function () { if (!reduce && n > 1) { clearInterval(timer); timer = setInterval(function () { show(i + 1); }, 3200); } };
    dots.forEach(function (d) { d.addEventListener("click", function () { show(+d.dataset.go); start(); }); });
    deck.addEventListener("mouseenter", function () { clearInterval(timer); });
    deck.addEventListener("mouseleave", start);
    show(0); start();
  }

  /* search, filter chips and show more */
  $$("[data-filter]").forEach(function (box) {
    var limit = +box.dataset.limit || 6, open = false, cat = "", q = "";
    var items = $$("[data-item]", box), input = $("[data-q]", box), chips = $$(".chip", box);
    var fade = $("[data-fade]", box), empty = $("[data-empty]", box), status = $("[data-status]", box), toggle = $("[data-toggle]", box);
    var render = function () {
      var matches = items.filter(function (el) {
        var cats = el.dataset.cats ? el.dataset.cats.split("|") : [el.dataset.cat];
        return (!cat || cats.indexOf(cat) !== -1) && (!q || (el.dataset.text || "").toLowerCase().indexOf(q) !== -1);
      });
      items.forEach(function (el) { el.hidden = true; });
      matches.forEach(function (el, k) { el.hidden = !open && k >= limit; });
      var shown = open ? matches.length : Math.min(limit, matches.length);
      if (fade) fade.hidden = open || matches.length <= limit;
      if (empty) empty.hidden = matches.length !== 0;
      if (status) status.textContent = matches.length ? "Showing " + shown + " of " + matches.length : "";
      if (toggle) {
        toggle.hidden = matches.length <= limit;
        toggle.classList.toggle("open", open);
        toggle.firstElementChild.textContent = open ? "Show less" : "Show more";
      }
    };
    var typing;
    if (input) input.addEventListener("input", function () {
      box.classList.add("filtering"); clearTimeout(typing);
      typing = setTimeout(function () { q = input.value.toLowerCase().trim(); open = false; render(); box.classList.remove("filtering"); }, 160);
    });
    chips.forEach(function (c) {
      c.addEventListener("click", function () {
        cat = c.dataset.cat; open = false;
        chips.forEach(function (x) { x.classList.toggle("on", x === c); x.setAttribute("aria-pressed", x === c ? "true" : "false"); });
        render();
      });
    });
    if (toggle) toggle.addEventListener("click", function () {
      open = !open; render();
      if (!open) box.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
    });
    render();
  });

  /* progress bars grow when they come into view */
  var bars = $$(".prog i[data-w]");
  var grow = function (el) { el.style.width = Math.max(0, Math.min(100, +el.dataset.w)) + "%"; };
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { grow(e.target); io.unobserve(e.target); } });
    }, { threshold: 0.3 });
    bars.forEach(function (b) { io.observe(b); });
  } else { bars.forEach(grow); }

  /* 3D hub follows the pointer */
  var hub = $("#hub"), capt = $("#capt");
  if (hub && capt) {
    hub.addEventListener("pointermove", function (e) {
      var r = hub.getBoundingClientRect();
      var x = ((e.clientX - r.left) / r.width - 0.5) * 70, y = -((e.clientY - r.top) / r.height - 0.5) * 40;
      capt.style.transform = "rotateX(" + (-18 + y) + "deg) rotateY(" + x + "deg)";
    });
    hub.addEventListener("pointerleave", function () { capt.style.transform = "rotateX(-18deg) rotateY(0deg)"; });
  }

  /* events calendar */
  var cal = $("#calendar"), data = $("#cal-data");
  if (cal && data) {
    var events = []; try { events = JSON.parse(data.textContent); } catch (err) { events = []; }
    var byDay = {};
    events.forEach(function (e) { (byDay[e.d] = byDay[e.d] || []).push(e); });
    var grid = $("[data-cal-grid]", cal), title = $("[data-cal-title]", cal), list = $("[data-cal-list]", cal);
    var today = new Date(), view = new Date(today.getFullYear(), today.getMonth(), 1), picked = null;
    var pad = function (v) { return (v < 10 ? "0" : "") + v; };
    var key = function (y, m, d) { return y + "-" + pad(m + 1) + "-" + pad(d); };
    var months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    var showList = function (items) {
      list.textContent = "";
      items.forEach(function (e) {
        var a = document.createElement("a"); a.href = e.u;
        var t = document.createElement("span"); t.textContent = e.t;
        var s = document.createElement("small"); s.textContent = e.d.split("-").reverse().slice(0, 2).join("/") + " " + e.h;
        a.appendChild(t); a.appendChild(s); list.appendChild(a);
      });
    };
    var draw = function () {
      var y = view.getFullYear(), m = view.getMonth();
      title.textContent = months[m] + " " + y;
      grid.textContent = "";
      ["MO", "TU", "WE", "TH", "FR", "SA", "SU"].forEach(function (w) { var h = document.createElement("span"); h.className = "wd"; h.textContent = w; grid.appendChild(h); });
      var first = (new Date(y, m, 1).getDay() + 6) % 7, days = new Date(y, m + 1, 0).getDate();
      for (var b = 0; b < first; b++) { var o = document.createElement("span"); o.className = "d out"; grid.appendChild(o); }
      var monthItems = [];
      for (var d = 1; d <= days; d++) {
        var k = key(y, m, d), has = byDay[k];
        var el = document.createElement(has ? "button" : "span");
        el.className = "d" + (has ? " has" : "") + (k === key(today.getFullYear(), today.getMonth(), today.getDate()) ? " today" : "") + (picked === k ? " sel" : "");
        el.textContent = d;
        if (has) {
          el.type = "button";
          el.setAttribute("aria-label", d + " " + months[m] + ", " + has.length + (has.length > 1 ? " events" : " event"));
          (function (kk, items) { el.addEventListener("click", function () { picked = kk; draw(); showList(items); }); })(k, has);
          monthItems = monthItems.concat(has);
        }
        grid.appendChild(el);
      }
      if (!picked || picked.slice(0, 7) !== key(y, m, 1).slice(0, 7)) showList(monthItems.slice(0, 4));
    };
    $$("[data-cal]", cal).forEach(function (btn) {
      btn.addEventListener("click", function () { view = new Date(view.getFullYear(), view.getMonth() + +btn.dataset.cal, 1); picked = null; draw(); });
    });
    draw();
  }

  /* giving: the network is only asked for a mobile money prompt */
  var payBy = $("[data-pay-by]");
  if (payBy) {
    var syncPay = function () {
      var selcomOn = !!$("input[name=pay_by][value=selcom]:checked", payBy);
      var net = $("[data-network]"), note = $("[data-pay-note]");
      if (net) net.hidden = selcomOn;
      if (note) note.textContent = selcomOn ? "You will pay on Selcom's secure page, then come back here." : "You will get a prompt on your phone to approve the payment.";
    };
    payBy.addEventListener("change", syncPay); syncPay();
  }

  /* donation amount chips */
  var amounts = $("[data-amounts]");
  if (amounts) {
    var field = amounts.parentNode.querySelector("input[name=amount]");
    var mark = function () { $$("button", amounts).forEach(function (b) { b.classList.toggle("on", b.dataset.v === field.value); }); };
    $$("button", amounts).forEach(function (b) { b.addEventListener("click", function () { field.value = b.dataset.v; mark(); }); });
    field.addEventListener("input", mark); mark();
  }

  /* image skeletons: a shimmer shows until each picture arrives */
  $$("img").forEach(function (img) {
    if (img.complete && img.naturalWidth) return;
    img.classList.add("skel");
    var done = function () { img.classList.remove("skel"); img.classList.add("shown"); };
    img.addEventListener("load", done, { once: true });
    img.addEventListener("error", function () { img.classList.remove("skel"); }, { once: true });
  });

  /* top loading bar for page changes */
  var bar = $("#loadbar");
  var startBar = function () { if (bar) { bar.className = "loadbar"; void bar.offsetWidth; bar.className = "loadbar go"; } };
  var stopBar = function () { if (bar) bar.className = "loadbar done"; };
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || a.target === "_blank" || a.hasAttribute("download")) return;
    var url = new URL(a.href, location.href);
    if (url.origin !== location.origin || (url.pathname === location.pathname && url.hash)) return;
    startBar();
  });

  /* toasts close by themselves after a few seconds */
  $$(".toast").forEach(function (t, k) {
    var close = function () { t.classList.add("out"); setTimeout(function () { t.remove(); }, 350); };
    t.querySelector("button").addEventListener("click", close);
    setTimeout(close, 6000 + k * 800);
  });

  /* busy buttons: a spinner replaces the label until the next page loads */
  $$("form").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      if (f.dataset.sent) { e.preventDefault(); return; }
      var b = e.submitter || f.querySelector("button[type=submit],button:not([type])");
      f.dataset.sent = "1";
      startBar();
      if (!b) return;
      if (b.name) { var h = document.createElement("input"); h.type = "hidden"; h.name = b.name; h.value = b.value; f.appendChild(h); }
      b.classList.add("busy"); b.setAttribute("aria-busy", "true");
      setTimeout(function () { b.disabled = true; }, 0);
    });
  });
  window.addEventListener("pageshow", function () {
    stopBar();
    $$("form[data-sent]").forEach(function (f) { delete f.dataset.sent; });
    $$("button.busy").forEach(function (b) { b.disabled = false; b.classList.remove("busy"); b.removeAttribute("aria-busy"); });
  });

  /* payment status polling */
  var pay = $("[data-payment]");
  if (pay && pay.dataset.state === "pending") {
    var tries = 0;
    var poll = function () {
      tries++;
      fetch(pay.dataset.payment, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (j) {
        if (j.status !== "pending") { window.location.reload(); } else if (tries < 60) { setTimeout(poll, 4000); }
      }).catch(function () { if (tries < 60) setTimeout(poll, 6000); });
    };
    setTimeout(poll, 4000);
  }

  /* numbers count up when they appear */
  var counted = $$(".num b[data-count]");
  var countUp = function (el) {
    var end = +el.dataset.count, t0 = null;
    if (reduce || end < 2) { el.textContent = end.toLocaleString("en-US"); return; }
    var step = function (t) {
      if (!t0) t0 = t;
      var k = Math.min((t - t0) / 1400, 1), eased = 1 - Math.pow(1 - k, 3);
      el.textContent = Math.round(end * eased).toLocaleString("en-US");
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };
  if ("IntersectionObserver" in window) {
    var cio = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { countUp(e.target); cio.unobserve(e.target); } });
    }, { threshold: 0.6 });
    counted.forEach(function (c) { cio.observe(c); });
  }

  /* hero drifts and the events panel opens to full width while scrolling */
  var heroBox = $(".hero-in"), openUp = $$(".open-up"), sections = $$(".rv"), ticking = false;
  var drifting = $$(".post img, .ment > img");
  drifting.forEach(function (img) { img.classList.add("drift"); });
  var progress = document.createElement("div"); progress.className = "scrollbar"; progress.setAttribute("aria-hidden", "true");
  document.body.appendChild(progress);
  var onFrame = function () {
    ticking = false;
    var y = window.scrollY, vh = window.innerHeight;
    if (heroBox && y < vh * 1.2) {
      heroBox.style.setProperty("--hy", (y * 0.22).toFixed(1) + "px");
      heroBox.style.setProperty("--cy", (y * 0.1).toFixed(1) + "px");
      heroBox.style.setProperty("--co", Math.max(0, 1 - Math.max(0, y - vh * 0.35) / (vh * 0.6)).toFixed(3));
    }
    var max = document.documentElement.scrollHeight - vh;
    progress.style.setProperty("--sp", max > 0 ? (y / max).toFixed(4) : "0");
    sections.forEach(function (el) {
      var top = el.getBoundingClientRect().top;
      var k = Math.min(Math.max((vh * 0.92 - top) / (vh * 0.5), 0), 1);
      el.style.setProperty("--fill", (k * 100).toFixed(1) + "%");
    });
    drifting.forEach(function (img) {
      var r = img.parentNode.getBoundingClientRect();
      if (r.bottom < 0 || r.top > vh) return;
      var off = (r.top + r.height / 2 - vh / 2) / vh;
      img.style.setProperty("--dy", (off * -18).toFixed(1) + "px");
    });
    openUp.forEach(function (el) {
      var r = el.getBoundingClientRect();
      var p = Math.min(Math.max((vh - r.top) / (vh * 0.7), 0), 1);
      el.style.setProperty("--p", p.toFixed(3));
    });
  };
  if (!reduce) {
    var queue = function () { if (!ticking) { ticking = true; requestAnimationFrame(onFrame); } };
    window.addEventListener("scroll", queue, { passive: true });
    window.addEventListener("resize", queue);
    onFrame();
  } else { progress.remove(); drifting.forEach(function (img) { img.classList.remove("drift"); }); }

  /* back to top and the phone menu */
  var up = $("#toTop");
  var onScroll = function () { if (up) up.classList.toggle("show", window.scrollY > 600); };
  window.addEventListener("scroll", onScroll, { passive: true }); onScroll();
  if (up) up.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" }); });

  var hdr = $("#top"), mbtn = $("#mbtn"), mnav = $("#mnav");
  if (hdr && mbtn && mnav) {
    var setMenu = function (open) {
      hdr.classList.toggle("open", open);
      mbtn.setAttribute("aria-expanded", open ? "true" : "false");
      mbtn.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    };
    mbtn.addEventListener("click", function () { setMenu(!hdr.classList.contains("open")); });
    $$("#mpanel a", mnav).forEach(function (a) { a.addEventListener("click", function () { setMenu(false); }); });
    document.addEventListener("click", function (e) { if (hdr.classList.contains("open") && !mnav.contains(e.target)) setMenu(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && hdr.classList.contains("open")) { setMenu(false); mbtn.focus(); } });
    window.addEventListener("resize", function () { if (window.innerWidth > 1024) setMenu(false); });
  }
})();
