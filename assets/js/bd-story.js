/* Story page: copy link, one-question quiz, ask buttons. */
(function () {
  "use strict";
  var story = document.querySelector(".bd-story");
  if (!story) return;

  story.querySelectorAll("[data-bd-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      var done = function (t) { b.textContent = t; setTimeout(function () { b.textContent = "Copy link"; }, 2500); };
      if (!navigator.clipboard) { done("Copy failed"); return; }
      navigator.clipboard.writeText(b.dataset.bdCopy).then(function () { done("Link copied"); }, function () { done("Copy failed"); });
    });
  });

  var quiz = story.querySelector(".bd-quiz[data-answer]");
  if (quiz) {
    var options = quiz.querySelectorAll(".bd-options button");
    options.forEach(function (b) {
      b.addEventListener("click", function () {
        var right = b.value === quiz.dataset.answer;
        options.forEach(function (o) {
          o.disabled = true;
          if (o.value === quiz.dataset.answer) o.classList.add("is-right");
        });
        if (!right) b.classList.add("is-wrong");
        quiz.querySelector(".bd-note").textContent =
          (right ? "Right. " : "Not that one. The answer is " + quiz.dataset.answer + ". ") + quiz.dataset.why;
      });
    });
  }

  /* Reader memories and story suggestions. */
  var tsLoadPromise = null;

  function trackForm(name, formType) {
    try {
      if (typeof window.gtag === "function") {
        window.gtag("event", name, { form_type: formType });
      }
    } catch (e) {}
  }

  function loadTurnstile() {
    if (window.turnstile && window.turnstile.render) return Promise.resolve(window.turnstile);
    if (tsLoadPromise) return tsLoadPromise;
    tsLoadPromise = new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
      s.async = true;
      s.defer = true;
      s.onload = function () {
        var tries = 0;
        (function waitReady() {
          if (window.turnstile && window.turnstile.render) {
            resolve(window.turnstile);
          } else if (tries < 60) {
            tries++;
            setTimeout(waitReady, 100);
          } else {
            tsLoadPromise = null;
            reject(new Error("turnstile-not-ready"));
          }
        })();
      };
      s.onerror = function () {
        tsLoadPromise = null;
        reject(new Error("turnstile-load-failed"));
      };
      document.head.appendChild(s);
    });
    return tsLoadPromise;
  }

  function initForm(section, cfg) {
    var form = section.querySelector(cfg.formSel);
    if (!form) return;
    var openBtn = section.querySelector(cfg.openSel);
    var msgBox = section.querySelector(cfg.msgSel);
    var tsBox = form.querySelector("[data-ts-box]");
    var sitekey = (tsBox && tsBox.getAttribute("data-sitekey")) || "";
    var origin = section.getAttribute("data-mem-origin") || "https://readers.thebizdom.in";
    var slug = section.getAttribute("data-story") || "";
    var kind = cfg.kind;
    var defaultThanks = kind === "memory" ? "Thank you. We will read it before it appears here." : "Thank you. The editor will read this.";
    var tsWidgetId = null;
    var tsToken = "";

    function setMsg(text, isErr) {
      if (!msgBox) return;
      msgBox.textContent = text || "";
      msgBox.classList.toggle("is-err", !!isErr);
      msgBox.classList.toggle("is-ok", !isErr && !!text);
    }

    function resetTs() {
      tsToken = "";
      try {
        if (window.turnstile && tsWidgetId !== null) window.turnstile.reset(tsWidgetId);
      } catch (e) {}
    }

    function ensureTs() {
      if (!sitekey || tsWidgetId !== null) return Promise.resolve();
      return loadTurnstile().then(function (ts) {
        if (tsWidgetId !== null || !tsBox) return;
        tsWidgetId = ts.render(tsBox, {
          sitekey: sitekey,
          action: "reader-form",
          size: window.innerWidth < 400 ? "compact" : "flexible",
          callback: function (t) { tsToken = t; },
          "expired-callback": function () { resetTs(); },
          "timeout-callback": function () { resetTs(); },
          "error-callback": function () { tsToken = ""; }
        });
      }).catch(function () {
        setMsg("The security check could not load. Please check your connection and try again.", true);
      });
    }

    if (openBtn) {
      openBtn.addEventListener("click", function () {
        if (form.classList.contains("bd-closed-form")) {
          form.classList.remove("bd-closed-form");
          openBtn.setAttribute("aria-expanded", "true");
          setMsg("", false);
          trackForm("reader_form_open", kind);
          ensureTs();
          if (cfg.focusOnOpen) {
            var first = form.querySelector("textarea");
            if (first) first.focus();
          }
        } else {
          form.classList.add("bd-closed-form");
          openBtn.setAttribute("aria-expanded", "false");
        }
      });
    }

    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      if (!form.checkValidity()) {
        form.reportValidity();
        return;
      }
      var val = function (name) {
        var el = form.querySelector('[name="' + name + '"]');
        return el ? el.value : "";
      };
      var linkVal = kind === "improve" ? val("link").trim() : "";
      if (linkVal && !/^https?:\/\//i.test(linkVal)) {
        setMsg("Please start the link with http:// or https://", true);
        var linkInput = form.querySelector('[name="link"]');
        if (linkInput) linkInput.focus();
        return;
      }

      var token = tsToken;
      if (!token && window.turnstile && tsWidgetId !== null) {
        try { token = window.turnstile.getResponse(tsWidgetId) || ""; } catch (e) {}
      }
      if (!token) {
        ensureTs();
        setMsg("Please complete the quick security check, then press the button again.", true);
        return;
      }

      var reason = null;
      if (kind === "improve") {
        var r = form.querySelector('input[name="reason"]:checked');
        reason = r ? r.value : "wrong";
      }
      var payload = {
        kind: kind,
        story: slug,
        message: val("message"),
        name: val("name"),
        place: kind === "memory" ? val("place") : "",
        email: val("email"),
        link: linkVal,
        reason: reason,
        website: val("website"),
        token: token
      };

      var submitBtn = form.querySelector('button[type="submit"]');
      if (submitBtn) submitBtn.disabled = true;
      setMsg("", false);

      fetch(origin + "/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      }).then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (data) {
          return { okHttp: res.ok, data: data };
        });
      }).then(function (out) {
        var d = out.data || {};
        if (out.okHttp && d.ok === true) {
          form.reset();
          setMsg(d.message || defaultThanks, false);
          trackForm("reader_form_sent", kind);
          resetTs();
        } else {
          setMsg(d.error || "We could not send this just now. Please try again. Your text is still in the boxes.", true);
          resetTs();
        }
      }).catch(function () {
        setMsg("We could not reach the form service just now. Please try again. Your text is still in the boxes.", true);
        resetTs();
      }).finally(function () {
        if (submitBtn) submitBtn.disabled = false;
      });
    });
  }

  var memSection = document.querySelector("[data-mem-section]");
  if (memSection) {
    initForm(memSection, { kind: "memory", formSel: "[data-mem-form]", openSel: "[data-mem-open]", msgSel: "[data-mem-msg]", focusOnOpen: true });

    var wrapBox = memSection.querySelector("[data-mem-wrap]");
    var listBox = memSection.querySelector("[data-mem-list]");
    var showAllBtn = memSection.querySelector("[data-mem-showall]");
    var memItems = [];
    var expanded = false;

    function renderMemItems() {
      if (!listBox) return;
      while (listBox.firstChild) listBox.removeChild(listBox.firstChild);
      var show = expanded ? memItems : memItems.slice(0, 3);
      show.forEach(function (it) {
        var art = document.createElement("article");
        art.className = "bd-mem-item";
        var p1 = document.createElement("p");
        p1.className = "bd-mem-text";
        p1.textContent = it.text || "";
        var p2 = document.createElement("p");
        p2.className = "bd-mem-by";
        var byParts = [it.name, it.place, it.month].filter(function (x) { return x && String(x).trim(); });
        p2.textContent = byParts.join(", ");
        art.appendChild(p1);
        art.appendChild(p2);
        listBox.appendChild(art);
      });
      if (showAllBtn) {
        showAllBtn.classList.toggle("bd-saw-gone", memItems.length <= 3);
        showAllBtn.textContent = expanded ? "Show fewer" : "Show all";
        showAllBtn.setAttribute("aria-expanded", expanded ? "true" : "false");
      }
    }

    if (showAllBtn) {
      showAllBtn.addEventListener("click", function () {
        expanded = !expanded;
        renderMemItems();
      });
    }

    function loadMemories() {
      if (!listBox) return;
      fetch((memSection.getAttribute("data-mem-origin") || "https://readers.thebizdom.in") + "/memories?story=" + encodeURIComponent(memSection.getAttribute("data-story") || ""), {
        headers: { "Accept": "application/json" }
      }).then(function (r) {
        if (!r.ok) throw new Error("bad status");
        return r.json();
      }).then(function (arr) {
        if (!Array.isArray(arr) || arr.length === 0) {
          if (wrapBox) wrapBox.classList.add("bd-closed-form");
          return;
        }
        memItems = arr;
        renderMemItems();
        if (wrapBox) wrapBox.classList.remove("bd-closed-form");
      }).catch(function () {
        if (wrapBox) wrapBox.classList.add("bd-closed-form");
      });
    }

    if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) {
            io.disconnect();
            loadMemories();
          }
        });
      }, { rootMargin: "300px 0px" });
      io.observe(memSection);
    } else {
      loadMemories();
    }
  }

  var impSection = document.querySelector("[data-improve-section]");
  if (impSection) {
    initForm(impSection, { kind: "improve", formSel: "[data-imp-form]", openSel: "[data-imp-open]", msgSel: "[data-imp-msg]", focusOnOpen: false });
  }

  window.addEventListener("load", function () {
    var box = story.querySelector(".bd-askbox");
    if (!box || !window.BizdomAssistant || !window.BizdomAssistant.ask) return;
    box.hidden = false;
    box.querySelectorAll("[data-bd-ask]").forEach(function (b) {
      b.addEventListener("click", function () { window.BizdomAssistant.ask(b.dataset.bdAsk); });
    });
  });
})();
