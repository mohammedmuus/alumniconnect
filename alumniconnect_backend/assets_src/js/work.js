/* Shared by the member portal and management: choosing many people at once,
   time slots, online or in person fields, and the test question builder. */
(function () {
  "use strict";
  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  /* choose people, then act on them together */
  var bulk = $("[data-bulk]");
  if (bulk) {
    var bar = $("[data-bulkbar]", bulk), count = $("[data-bulk-n]", bulk), all = $("[data-bulk-all]", bulk);
    var ones = $$("[data-bulk-one]", bulk);
    var syncBulk = function () {
      var n = ones.filter(function (c) { return c.checked; }).length;
      count.textContent = n; bar.hidden = !n;
      if (all) { all.checked = n && n === ones.length; all.indeterminate = n > 0 && n < ones.length; }
    };
    ones.forEach(function (c) { c.addEventListener("change", syncBulk); });
    if (all) all.addEventListener("change", function () { ones.forEach(function (c) { c.checked = all.checked; }); syncBulk(); });
    syncBulk();
  }

  /* interview times: add and remove rows; online or in person fields */
  var slotBox = $("[data-slots]");
  if (slotBox) {
    var addSlot = $("[data-slot-add]", slotBox);
    addSlot.addEventListener("click", function () {
      var rows = $$("[data-slot]", slotBox), last = rows[rows.length - 1], copy = last.cloneNode(true);
      $$("input", copy).forEach(function (i) { if (i.type !== "number" && i.type !== "date") i.value = ""; });
      if ($("input[type=date]", last).value) {
        var d = new Date($("input[type=date]", last).value); d.setDate(d.getDate() + 1);
        $("input[type=date]", copy).value = d.toISOString().slice(0, 10);
      }
      $("[name=slot_start]", copy).value = $("[name=slot_start]", last).value;
      $("[name=slot_end]", copy).value = $("[name=slot_end]", last).value;
      addSlot.before(copy);
    });
    slotBox.addEventListener("click", function (e) {
      var x = e.target.closest("[data-slot-x]"); if (!x) return;
      var rows = $$("[data-slot]", slotBox);
      if (rows.length > 1) x.closest("[data-slot]").remove(); else $$("input", rows[0]).forEach(function (i) { if (i.type !== "number") i.value = ""; });
    });
  }
  var sessionForm = $("[data-session-form]");
  if (sessionForm) {
    var syncMode = function () {
      var picked = $("input[name=mode]:checked", sessionForm), online = !picked || picked.value === "online";
      $$("[data-online]", sessionForm).forEach(function (el) { el.hidden = !online; });
      $$("[data-physical]", sessionForm).forEach(function (el) { el.hidden = online; });
    };
    $$("input[name=mode]", sessionForm).forEach(function (r) { r.addEventListener("change", syncMode); });
    syncMode();
  }

  /* test builder: questions kept as a list and sent as JSON */
  var testForm = $("[data-test-form]");
  if (testForm) {
    var qlist = $("[data-qlist]", testForm), store = $("input[name=questions_json]", testForm);
    var seed = []; try { seed = JSON.parse($("#q-existing").textContent) || []; } catch (err) { seed = []; }
    if (store.value) { try { seed = JSON.parse(store.value); } catch (err) {} }
    var esc = function (t) { var d = document.createElement("div"); d.textContent = t == null ? "" : String(t); return d.innerHTML; };
    var number = function () { $$(".qcard", qlist).forEach(function (c, i) { $(".qcard-h b", c).textContent = "Question " + (i + 1) + (c.dataset.kind === "short" ? ", short answer" : ", multiple choice"); }); };
    var choiceRow = function (card, text, right) {
      var name = card.dataset.name, row = document.createElement("div"); row.className = "qchoice";
      row.innerHTML = '<input type="radio" aria-label="Right answer" name="' + name + '"' + (right ? " checked" : "") + '><input type="text" maxlength="300" placeholder="Choice" value="' + esc(text) + '"><button type="button" class="sq" aria-label="Remove choice">&#215;</button>';
      $("button", row).addEventListener("click", function () { if ($$(".qchoice", card).length > 2) row.remove(); });
      $("[data-choices]", card).appendChild(row);
    };
    var addQuestion = function (q) {
      var card = document.createElement("div"); card.className = "qcard"; card.dataset.kind = q.kind; card.dataset.name = "right" + Math.random().toString(36).slice(2);
      card.innerHTML = '<div class="qcard-h"><b></b><button type="button" class="sq" aria-label="Remove question">&#215;</button></div><textarea rows="2" maxlength="1000" placeholder="Write the question"></textarea>' +
        (q.kind === "choice" ? '<div data-choices class="stack s8"></div><button type="button" class="btn-line xs" data-more>Add a choice</button><small class="muted">Tick the right answer.</small>' : "") +
        '<label class="qpts">Points<input type="number" min="1" max="20" value="' + (q.points || 1) + '"></label>';
      $("textarea", card).value = q.text || "";
      $(".qcard-h button", card).addEventListener("click", function () { card.remove(); number(); });
      if (q.kind === "choice") {
        var choices = q.choices && q.choices.length ? q.choices : ["", ""];
        choices.forEach(function (c, i) { choiceRow(card, c, q.answer === i); });
        $("[data-more]", card).addEventListener("click", function () { if ($$(".qchoice", card).length < 8) choiceRow(card, "", false); });
      }
      qlist.appendChild(card); number();
      return card;
    };
    seed.forEach(addQuestion);
    if (!seed.length) addQuestion({ kind: "choice" });
    $$("[data-qadd]", testForm).forEach(function (b) { b.addEventListener("click", function () { var c = addQuestion({ kind: b.dataset.qadd }); $("textarea", c).focus(); }); });
    testForm.addEventListener("submit", function () {
      var out = $$(".qcard", qlist).map(function (c) {
        var q = { kind: c.dataset.kind, text: $("textarea", c).value, points: $(".qpts input", c).value, choices: [], answer: null };
        if (q.kind === "choice") $$(".qchoice", c).forEach(function (row, i) { q.choices.push($("input[type=text]", row).value); if ($("input[type=radio]", row).checked) q.answer = i; });
        return q;
      });
      store.value = JSON.stringify(out);
    }, true);
  }
})();
