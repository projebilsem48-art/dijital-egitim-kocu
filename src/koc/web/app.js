// Dijital Eğitim Koçu — client script shared by all pages.
// Profile and progress are stored ONLY in this browser's localStorage
// (CLAUDE.md: minors' data stays on the device). Nothing is sent anywhere.
// User-provided text is only ever written with textContent, never innerHTML.
(function () {
  "use strict";

  var KEY_PROFILE = "koc.profile.v1";
  var KEY_PROGRESS = "koc.progress.v1";

  var store = {
    ok: (function () {
      try {
        localStorage.setItem("koc._t", "1");
        localStorage.removeItem("koc._t");
        return true;
      } catch (e) {
        return false;
      }
    })(),
    get: function (key) {
      try { return JSON.parse(localStorage.getItem(key)); } catch (e) { return null; }
    },
    set: function (key, value) { localStorage.setItem(key, JSON.stringify(value)); },
    del: function (key) { localStorage.removeItem(key); }
  };

  var dataEl = document.getElementById("map-data");
  if (!dataEl) return;
  var map = JSON.parse(dataEl.textContent);
  var order = map.order;
  var byId = {};
  map.steps.forEach(function (s) { byId[s.id] = s; });

  function loadProfile() {
    var p = store.ok ? store.get(KEY_PROFILE) : null;
    return p && typeof p === "object" && typeof p.age === "number" ? p : null;
  }

  function loadDone() {
    var g = store.ok ? store.get(KEY_PROGRESS) : null;
    var list = g && Array.isArray(g.completed) ? g.completed : [];
    return list.filter(function (id) { return id in byId; });
  }

  function saveDone(list) {
    var uniq = list.filter(function (id, i) { return list.indexOf(id) === i; });
    uniq.sort(function (a, b) { return a - b; });
    store.set(KEY_PROGRESS, { completed: uniq });
  }

  function nextStep(done) {
    for (var i = 0; i < order.length; i++) {
      if (done.indexOf(order[i]) === -1) return order[i];
    }
    return null;
  }

  function cleanNickname(raw) {
    return String(raw || "").replace(/[\u0000-\u001f\u007f]/g, "").trim().slice(0, 20);
  }

  function setText(root, selector, text) {
    root.querySelectorAll(selector).forEach(function (el) { el.textContent = text; });
  }

  // --- every page: nav ----------------------------------------------------

  var profile = loadProfile();
  document.querySelectorAll("[data-nav-profile]").forEach(function (a) {
    a.textContent = profile ? "Profilim" : "Kaydol";
  });

  var page = document.body.getAttribute("data-page");
  if (page === "home") initHome();
  if (page === "register") initRegister();

  // --- home -----------------------------------------------------------------

  function initHome() {
    var guest = document.querySelector("[data-guest]");
    var member = document.querySelector("[data-member]");
    var bar = document.querySelector("[data-progress-bar]");
    var barWrap = document.querySelector("[data-progress]");
    var label = document.querySelector("[data-progress-label]");
    var nextLink = document.querySelector("[data-next-link]");

    function render() {
      var p = loadProfile();
      var done = p ? loadDone() : [];
      var next = p ? nextStep(done) : null;

      guest.hidden = !!p;
      member.hidden = !p;

      if (p) {
        setText(member, "[data-nickname]", p.nickname || "kaşif");
        var pct = Math.round((done.length / order.length) * 100);
        bar.style.width = pct + "%";
        barWrap.setAttribute("aria-valuenow", String(pct));
        label.textContent = done.length + " / " + order.length + " adım tamamlandı";
        if (next === null) {
          nextLink.textContent = "Tüm adımları tamamladın!";
          nextLink.setAttribute("href", "#adimlar");
        } else {
          nextLink.textContent = "Sıradaki adım: " + byId[next].title;
          nextLink.setAttribute("href", "#adim-" + next);
        }
      }

      document.querySelectorAll("[data-step]").forEach(function (el) {
        var id = Number(el.getAttribute("data-step"));
        el.classList.toggle("is-done", done.indexOf(id) !== -1);
        el.classList.toggle("is-next", id === next);
      });
      document.querySelectorAll("[data-next-chip]").forEach(function (chip) {
        chip.hidden = Number(chip.getAttribute("data-next-chip")) !== next;
      });
      document.querySelectorAll("[data-toggle]").forEach(function (btn) {
        var id = Number(btn.getAttribute("data-toggle"));
        var isDone = done.indexOf(id) !== -1;
        btn.hidden = !p;
        btn.setAttribute("aria-pressed", String(isDone));
        btn.textContent = isDone ? "✓ Tamamlandı" : "Tamamladım";
      });
    }

    document.querySelectorAll("[data-toggle]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var id = Number(btn.getAttribute("data-toggle"));
        var done = loadDone();
        var i = done.indexOf(id);
        if (i === -1) done.push(id); else done.splice(i, 1);
        saveDone(done);
        render();
      });
    });

    // Keep several open tabs in sync.
    window.addEventListener("storage", render);
    render();
  }

  // --- sign-up / profile ------------------------------------------------------

  function initRegister() {
    var form = document.getElementById("register");
    var view = document.querySelector("[data-profile-view]");
    var storageError = document.querySelector("[data-storage-error]");
    var pages = form.querySelectorAll("[data-form-page]");
    var crumbs = document.querySelectorAll(".stepper li");

    if (!store.ok) {
      storageError.hidden = false;
      return;
    }

    function showPage(n) {
      pages.forEach(function (el) { el.hidden = Number(el.getAttribute("data-form-page")) !== n; });
      crumbs.forEach(function (li, i) {
        li.classList.toggle("is-done", i + 1 < n);
        if (i + 1 === n) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
      });
      form.querySelectorAll("[data-error]").forEach(function (e) { e.textContent = ""; });
      var heading = form.querySelector('[data-form-page="' + n + '"] legend, [data-form-page="' + n + '"] h2');
      if (heading) { heading.setAttribute("tabindex", "-1"); heading.focus({ preventScroll: true }); }
      window.scrollTo(0, 0);
    }

    function checked(name) {
      var el = form.querySelector('input[name="' + name + '"]:checked');
      return el ? el.value : null;
    }

    function showForm(prefill) {
      view.hidden = true;
      form.hidden = false;
      form.reset();
      if (prefill) {
        form.nickname.value = prefill.nickname || "";
        var age = form.querySelector('input[name="age"][value="' + prefill.age + '"]');
        var grade = form.querySelector('input[name="grade"][value="' + prefill.grade + '"]');
        if (age) age.checked = true;
        if (grade) grade.checked = true;
      }
      showPage(1);
    }

    function showProfile() {
      var p = loadProfile();
      if (!p) { showForm(null); return; }
      form.hidden = true;
      view.hidden = false;
      setText(view, "[data-p-nickname]", p.nickname || "—");
      setText(view, "[data-p-age]", String(p.age));
      setText(view, "[data-p-grade]", p.grade === "diger" ? "Diğer" : p.grade + ". sınıf");
      setText(view, "[data-p-progress]", loadDone().length + " / " + order.length + " adım");
    }

    form.querySelector("[data-next]").addEventListener("click", function () {
      var err = form.querySelector('[data-form-page="1"] [data-error]');
      if (!checked("age")) { err.textContent = "Lütfen yaşını seç."; return; }
      if (!checked("grade")) { err.textContent = "Lütfen sınıfını seç."; return; }
      showPage(2);
    });

    form.querySelector("[data-back]").addEventListener("click", function () { showPage(1); });

    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var err = form.querySelector('[data-form-page="2"] [data-error]');
      var known = [];
      for (var i = 0; i < map.steps.length; i++) {
        var s = map.steps[i];
        if (!s.placement) continue;
        var v = checked("q-" + s.id);
        if (v === null) {
          err.textContent = "Lütfen tüm soruları yanıtla. Bilmiyorsan “Emin değilim”i seçebilirsin.";
          return;
        }
        if (Number(v) === s.placement.answer) known.push(s.id);
      }

      var p = {
        nickname: cleanNickname(form.nickname.value),
        age: Number(checked("age")),
        grade: checked("grade"),
        createdAt: new Date().toISOString().slice(0, 10)
      };
      store.set(KEY_PROFILE, p);
      // Steps answered correctly count as already completed; the student can undo.
      saveDone(loadDone().concat(known));
      profile = p;
      document.querySelectorAll("[data-nav-profile]").forEach(function (a) { a.textContent = "Profilim"; });

      var done = loadDone();
      var next = nextStep(done);
      var result = form.querySelector('[data-form-page="3"]');
      setText(result, "[data-nickname]", p.nickname || "kaşif");
      var box = result.querySelector("[data-result-step]");
      var go = result.querySelector("[data-go]");
      if (next === null) {
        setText(result, "[data-r-num]", "✓");
        setText(result, "[data-r-title]", "Tüm adımları biliyorsun gibi görünüyor!");
        setText(result, "[data-r-note]", "Haritaya göz atıp tekrar etmek istediğin adımı seçebilirsin.");
        go.setAttribute("href", "index.html#adimlar");
      } else {
        setText(result, "[data-r-num]", String(next));
        setText(result, "[data-r-title]", byId[next].title);
        setText(result, "[data-r-note]", byId[next].level
          ? byId[next].level + " yaş için derinleşme adımı"
          : "Çekirdek yol");
        go.setAttribute("href", "index.html#adim-" + next);
      }
      box.hidden = false;
      setText(result, "[data-known]", known.length
        ? "Yoklamada bildiğin " + known.length + " adımı tamamlandı olarak işaretledik. İstersen haritada geri alabilirsin."
        : "Hiç sorun değil, en baştan birlikte başlıyoruz.");
      showPage(3);
    });

    view.querySelector("[data-retake]").addEventListener("click", function () {
      showForm(loadProfile());
    });

    view.querySelector("[data-delete]").addEventListener("click", function () {
      if (!window.confirm("Profilin ve ilerlemen bu cihazdan silinecek. Emin misin?")) return;
      store.del(KEY_PROFILE);
      store.del(KEY_PROGRESS);
      profile = null;
      document.querySelectorAll("[data-nav-profile]").forEach(function (a) { a.textContent = "Kaydol"; });
      showForm(null);
    });

    if (loadProfile()) showProfile(); else showForm(null);
  }
})();
