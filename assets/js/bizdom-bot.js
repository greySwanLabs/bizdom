/* Bizdom Assistant — floating AI guide for TheBizdom.
   Talks to /api/chat (Cloudflare Pages Function + Workers AI).
   Knowledge: the site's own full-text archive plus its indexed question bank.
   Suggestions and rotating starter questions come from
   /assets/js/ask-questions.json (built from every story at build time).
   Classes are bdb-* and scoped under #bd-bot so they never collide
   with homepage styles. */
(function () {
  "use strict";

  var DEEP = "#0F2A27", INK = "#163936", LINK = "#0B6F66", PAPER = "#f8fbfb";
  var API = "/api/chat";
  var BANK_URL = "/assets/js/ask-questions.json?v=3";

  /* ---------- inject styles ---------- */
  var css = [
    "#bd-bot{position:fixed;right:16px;bottom:max(16px,env(safe-area-inset-bottom));z-index:9999;font-family:'Titillium Web',-apple-system,'Segoe UI',sans-serif;}",
    "#bd-bot *{box-sizing:border-box;}",
    "#bd-fab{width:56px;height:56px;border-radius:50%;border:none;cursor:pointer;background:" + DEEP + ";color:#fff;display:flex;align-items:center;justify-content:center;box-shadow:0 6px 20px rgba(10,40,38,.35);transition:transform .18s ease,background .18s ease;}",
    "#bd-fab:hover{background:#1d4a45;transform:translateY(-2px);}",
    "#bd-fab:focus-visible{outline:3px solid #2EC4B6;outline-offset:2px;}",
    "#bd-fab svg{width:26px;height:26px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;}",
    "#bd-fab .bdb-x{display:none;}",
    "#bd-bot.open #bd-fab .bdb-chat{display:none;}",
    "#bd-bot.open #bd-fab .bdb-x{display:block;}",
    "#bd-panel{position:absolute;right:0;bottom:72px;width:372px;max-width:calc(100vw - 32px);height:540px;max-height:calc(100dvh - 150px);background:#fff;border-radius:16px;box-shadow:0 20px 60px rgba(10,40,38,.28);display:none;flex-direction:column;overflow:hidden;border:1px solid rgba(15,42,39,.14);}",
    "#bd-bot.open #bd-panel{display:flex;animation:bdbIn .22s ease;}",
    "@keyframes bdbIn{from{opacity:0;transform:translateY(12px) scale(.98);}to{opacity:1;transform:none;}}",
    "#bd-head{background:" + DEEP + ";color:#fff;padding:14px 16px;flex:none;display:flex;align-items:flex-start;justify-content:space-between;gap:12px;}",
    "#bd-head strong{display:block;font-size:15px;letter-spacing:.3px;}" + "#bd-head-l{flex:1;min-width:0;}" + "#bd-fullpage{color:#bfeae4;font-size:11.5px;font-weight:700;white-space:nowrap;text-decoration:none !important;padding:4px 0;min-height:28px;line-height:1.3;}" + "#bd-fullpage:hover{color:#ffffff;}",
    "#bd-head span{display:block;font-size:11.5px;opacity:.78;margin-top:2px;}",
    "#bd-msgs{flex:1;min-height:80px;overflow-y:auto;padding:14px;background:" + PAPER + ";}",
    "#bd-msgs::-webkit-scrollbar{width:6px;}#bd-msgs::-webkit-scrollbar-thumb{background:rgba(15,42,39,.25);border-radius:3px;}",
    ".bdb-msg{max-width:90%;padding:10px 13px;border-radius:14px;margin-bottom:10px;font-size:14px;line-height:1.55;white-space:pre-wrap;word-wrap:break-word;overflow-wrap:anywhere;}",
    ".bdb-msg.user{background:" + LINK + ";color:#fff;margin-left:auto;border-bottom-right-radius:4px;}",
    ".bdb-msg.bot{background:#fff;color:#1c2b2a;border:1px solid rgba(15,42,39,.12);border-bottom-left-radius:4px;}",
    ".bdb-msg.bot a{color:" + LINK + ";text-decoration:none;font-weight:600;}",
    ".bdb-src{display:block;margin-top:8px;font-size:12px;line-height:1.45;border-top:1px solid rgba(15,42,39,.08);padding-top:6px;}",
    ".bdb-src a{display:flex;align-items:center;min-height:44px;color:" + LINK + ";text-decoration:none;font-weight:700;word-break:break-word;}",
    ".bdb-src a:hover{color:" + DEEP + ";}",
    ".bdb-follow{margin:2px 0 12px;max-width:100%;}",
    ".bdb-follow-label{display:block;font-size:11px;font-weight:700;letter-spacing:.3px;color:" + INK + ";opacity:.7;margin-bottom:5px;text-transform:uppercase;}",
    ".bdb-follow-chips{display:flex;flex-direction:column;align-items:flex-start;gap:6px;}",
    ".bdb-follow-btn{min-height:44px;text-align:left;padding:8px 12px;border:1px solid rgba(11,111,102,.32);border-radius:10px;background:#eef7f5;color:" + INK + ";font:500 12.5px/1.35 'Titillium Web',-apple-system,'Segoe UI',sans-serif;cursor:pointer;max-width:100%;}",
    ".bdb-follow-btn:hover{background:" + INK + ";color:#fff;border-color:" + INK + ";}",
    "#bd-suggest{display:none;margin:0 12px 8px;background:#fff;border:1px solid rgba(11,111,102,.28);border-radius:12px;padding:8px;box-shadow:0 8px 24px rgba(10,40,38,.12);max-height:220px;overflow-y:auto;flex:none;}",
    "#bd-suggest.show{display:block;}",
    ".bdb-sug-label{display:block;font-size:10.5px;font-weight:700;letter-spacing:.3px;color:" + LINK + ";text-transform:uppercase;margin:0 4px 6px;}",
    ".bdb-sug-btn{display:block;width:100%;min-height:44px;text-align:left;padding:7px 10px;margin-bottom:4px;border:none;border-radius:8px;background:#f4faf9;color:" + INK + ";font:500 12.5px/1.35 'Titillium Web',-apple-system,'Segoe UI',sans-serif;cursor:pointer;}",
    ".bdb-sug-btn:last-child{margin-bottom:0;}",
    ".bdb-sug-btn:hover{background:" + INK + ";color:#fff;}",
    ".bdb-sug-btn:focus-visible,.bdb-follow-btn:focus-visible,.bdb-more-btn:focus-visible{outline:2px solid " + LINK + ";outline-offset:2px;}",
    "#bd-starters-wrap{padding:0 14px 10px;background:#fff;flex:none;}",
    "#bd-starters{display:flex;flex-wrap:wrap;gap:6px;}",
    "#bd-starters-wrap.hidden{display:none;}",
    ".bdb-chip{border:1px solid rgba(22,57,54,.28);border-radius:12px;padding:8px 12px;min-height:44px;background:#fff;color:" + INK + ";font-size:12.5px;line-height:1.3;text-align:left;cursor:pointer;transition:all .15s;font-family:inherit;max-width:100%;}",
    ".bdb-chip:hover{background:" + INK + ";color:#fff;}",
    ".bdb-chip:focus-visible{outline:2px solid " + LINK + ";outline-offset:2px;}",
    ".bdb-more-btn{min-height:44px;padding:6px 10px;border:none;background:none;color:" + LINK + ";font:700 12px 'Titillium Web',-apple-system,'Segoe UI',sans-serif;cursor:pointer;border-radius:8px;}",
    ".bdb-more-btn:hover{background:#eef7f5;}",
    "#bd-form{display:flex;gap:8px;padding:10px 12px;border-top:1px solid rgba(15,42,39,.12);background:#fff;flex:none;}",
    "#bd-input{flex:1;min-width:0;border:1px solid rgba(15,42,39,.25);border-radius:10px;padding:9px 12px;font-size:16px;font-family:inherit;outline:none;color:#1c2b2a;}",
    "#bd-input:focus{border-color:" + LINK + ";}",
    "#bd-send{width:44px;height:44px;border:none;border-radius:10px;background:" + LINK + ";color:#fff;cursor:pointer;display:flex;align-items:center;justify-content:center;flex:none;}",
    "#bd-send:hover{background:" + DEEP + ";}",
    "#bd-send:focus-visible{outline:2px solid " + DEEP + ";outline-offset:2px;}",
    "#bd-send svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;}",
    "#bd-send:disabled{opacity:.5;cursor:default;}",
    ".bdb-typing span{display:inline-block;width:6px;height:6px;border-radius:50%;background:rgba(15,42,39,.45);margin-right:3px;animation:bdbB 1.1s infinite;}",
    ".bdb-typing span:nth-child(2){animation-delay:.18s;}.bdb-typing span:nth-child(3){animation-delay:.36s;}",
    "@keyframes bdbB{0%,60%,100%{transform:none;opacity:.4;}30%{transform:translateY(-4px);opacity:1;}}",
    "@media(max-width:640px){#bd-panel{position:fixed;right:10px;left:10px;width:auto;bottom:calc(72px + env(safe-area-inset-bottom));max-height:min(78dvh,calc(100dvh - var(--bd-header-h,52px) - 92px));height:auto;}}",
  ].join("\n");

  var style = document.createElement("style");
  style.id = "bd-bot-css";
  style.textContent = css;
  document.head.appendChild(style);

  /* ---------- build DOM ---------- */
  var root = document.createElement("div");
  root.id = "bd-bot";
  root.innerHTML =
    '<button id="bd-fab" aria-label="Ask Bizdom Assistant" title="Ask the archive" aria-expanded="false" aria-controls="bd-panel">' +
    '<svg class="bdb-chat" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/></svg>' +
    '<svg class="bdb-x" viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6L6 18M6 6l12 12"/></svg>' +
    "</button>" +
    '<div id="bd-panel" role="dialog" aria-label="Bizdom Assistant">' +
    '<div id="bd-head"><div id="bd-head-l"><strong>Bizdom Assistant</strong><span>Hundreds of stories on Indian business, then and now</span></div><a id="bd-fullpage" href="https://ask.thebizdom.in/" target="_blank" rel="noopener">Full page &#8599;</a></div>' +
    '<div id="bd-msgs" aria-live="polite"></div>' +
    '<div id="bd-suggest" role="listbox" aria-label="Suggested questions"></div>' +
    '<div id="bd-starters-wrap"><div id="bd-starters"></div><button type="button" class="bdb-more-btn" id="bd-more-chips">More question ideas ↻</button></div>' +
    '<form id="bd-form"><input id="bd-input" type="text" maxlength="1000" placeholder="Ask about a brand, founder, market or era…" autocomplete="off" aria-label="Ask the archive a question"><button id="bd-send" type="submit" aria-label="Send question"><svg viewBox="0 0 24 24"><path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z"/></svg></button></form>' +
    "</div>";
  document.body.appendChild(root);

  var fab = root.querySelector("#bd-fab");
  var msgs = root.querySelector("#bd-msgs");
  var startersWrap = root.querySelector("#bd-starters-wrap");
  var starters = root.querySelector("#bd-starters");
  var moreBtn = root.querySelector("#bd-more-chips");
  var suggestBox = root.querySelector("#bd-suggest");
  var input = root.querySelector("#bd-input");
  var sendBtn = root.querySelector("#bd-send");
  var history = [];
  var greeted = false;
  var startersGone = false;
  var busy = false;

  /* ---------- helpers ---------- */
  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function render(text) {
    var html = esc(text)
      .replace(/\s*[—–]\s*/g, ", ")
      .replace(/\s*Read\s*more\s*:\s*(?:https?:\/\/[^\s<]+|[^\n]+)/gi, "")
      .replace(/\s*https?:\/\/(?:www\.)?thebizdom\.in\/[^\s<)]*/gi, "");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/(https?:\/\/[^\s<>"')]+)/g, '<a href="$1" target="_blank" rel="noopener">Read the story</a>');
    return html;
  }
  function scroll() { msgs.scrollTop = msgs.scrollHeight; }

  function addMsg(role, html, sources, suggestions) {
    var div = document.createElement("div");
    div.className = "bdb-msg " + role;
    div.innerHTML = html;
    if (sources && sources.length) {
      var s = document.createElement("span");
      s.className = "bdb-src";
      s.innerHTML = sources.slice(0, 4).map(function (x) {
        return '<a href="' + esc(x.url) + '" target="_blank" rel="noopener">→ ' + esc(x.title) + "</a>";
      }).join("<br>");
      div.appendChild(s);
    }
    msgs.appendChild(div);

    if (role === "bot" && suggestions && suggestions.length) {
      var wrap = document.createElement("div");
      wrap.className = "bdb-follow";
      var lbl = document.createElement("span");
      lbl.className = "bdb-follow-label";
      lbl.textContent = "Related questions";
      var chips = document.createElement("div");
      chips.className = "bdb-follow-chips";
      suggestions.slice(0, 3).forEach(function (q) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "bdb-follow-btn";
        b.textContent = q;
        b.addEventListener("click", function () { ask(q); });
        chips.appendChild(b);
      });
      wrap.appendChild(lbl);
      wrap.appendChild(chips);
      msgs.appendChild(wrap);
    }

    scroll();
    return div;
  }

  /* ---------- starter chips & question bank ---------- */
  var FALLBACK_CHIPS = [
    "How did Fevicol become iconic?",
    "Who built India's first steel plant?",
    "What caused the 1991 crisis?",
  ];
  var EVERGREEN = [
    "How did Fevicol become iconic?",
    "Who built India's first steel plant?",
    "What caused the 1991 crisis?",
    "How did Nirma beat Surf?",
    "Why did Newton lose money in the South Sea Bubble?",
    "How did Kissan survive Partition?",
    "What is the story behind Dalda and Dada?",
    "Who made India's first computer?",
    "Why was Monkey Brand on a tooth powder tin?",
    "How did Woodland grow after the Soviet collapse?",
    "How did BODVOD turn into JioSaavn?",
    "Why did Ranbaxy fall?",
    "How did Tata Salt take on Captain Cook?",
    "Why did Carona fail against Bata?",
    "What is Rapidex and who endorsed it?",
    "How did Rajkot become an engineering town?",
  ];
  var bank = null;
  var bankLoading = false;
  var dailyChips = FALLBACK_CHIPS.slice();
  var cycleOffset = 0;

  function seedDay() {
    return Math.floor(Date.now() / 864e5);
  }

  function computeDailyChips() {
    if (!bank || !Array.isArray(bank.newest) || !bank.newest.length) return FALLBACK_CHIPS.slice();
    var day = seedDay();
    var picks = [];
    var nw = bank.newest;
    // two rotating specific questions from the newest stories
    for (var i = 0; i < nw.length && picks.length < 2; i++) {
      var item = nw[(day + i * 3) % nw.length];
      if (item && item.q && picks.indexOf(item.q) === -1) picks.push(item.q);
    }
    // one evergreen archive classic, rotating by day
    var ev = EVERGREEN[(day * 7) % EVERGREEN.length];
    if (picks.indexOf(ev) === -1) picks.push(ev);
    return picks.slice(0, 3);
  }

  function renderChips(labels, showMore) {
    starters.innerHTML = "";
    labels.slice(0, 3).forEach(function (label) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "bdb-chip";
      b.textContent = label;
      b.addEventListener("click", function () { ask(label); });
      starters.appendChild(b);
    });
    moreBtn.style.display = showMore ? "inline-block" : "none";
    if (!startersGone && !input.value.trim()) startersWrap.classList.remove("hidden");
  }

  function showDailyStarters() {
    dailyChips = computeDailyChips();
    renderChips(dailyChips, true);
  }

  var bankCbs = [];
  function loadBank(cb) {
    if (bank) { if (cb) cb(); return; }
    if (cb) bankCbs.push(cb);
    if (bankLoading) return;
    bankLoading = true;
    fetch(BANK_URL, { cache: "force-cache" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        bankLoading = false;
        if (data && Array.isArray(data.pool) && data.pool.length) {
          bank = data;
          showDailyStarters();
          var cbs = bankCbs.slice();
          bankCbs = [];
          cbs.forEach(function (fn) { try { fn(); } catch (e) {} });
        }
      })
      .catch(function () { bankLoading = false; bankCbs = []; });
  }

  moreBtn.addEventListener("click", function () {
    if (!bank || !Array.isArray(bank.pool) || !bank.pool.length) {
      showDailyStarters();
      return;
    }
    cycleOffset = (cycleOffset + 11) % bank.pool.length;
    var pool = bank.pool;
    var picks = [];
    var daySeed = seedDay();
    for (var i = 0; i < pool.length && picks.length < 3; i += 7) {
      var idx = (daySeed * 31 + cycleOffset + i) % pool.length;
      var q = pool[idx] && pool[idx].q;
      if (q && picks.indexOf(q) === -1) picks.push(q);
    }
    renderChips(picks.length === 3 ? picks : dailyChips, true);
  });

  /* ---------- type-ahead question suggestions ---------- */
  var SUG_STOP = { the: 1, and: 1, for: 1, with: 1, how: 1, why: 1, what: 1, who: 1, when: 1, did: 1, was: 1, are: 1, of: 1, in: 1, to: 1, a: 1, an: 1, on: 1, by: 1, from: 1, is: 1, it: 1 };

  function hideSuggest() {
    suggestBox.className = "";
    suggestBox.innerHTML = "";
    if (!startersGone) startersWrap.classList.remove("hidden");
  }

  function updateSuggest() {
    var v = input.value.trim().toLowerCase();
    if (v.length < 3) { hideSuggest(); return; }
    if (!bank || !bank.pool) { loadBank(updateSuggest); return; }
    var terms = v.replace(/[^a-z0-9 ]/g, " ").split(/\s+/).filter(function (t) { return t.length >= 2 && !SUG_STOP[t]; });
    if (!terms.length) { hideSuggest(); return; }

    var scored = [];
    var pool = bank.pool;
    for (var i = 0; i < pool.length; i++) {
      var q = pool[i].q;
      var ql = q.toLowerCase();
      if (ql === v) continue;
      var hit = 0, phrase = ql.indexOf(v) !== -1;
      for (var j = 0; j < terms.length; j++) {
        if (ql.indexOf(terms[j]) !== -1) hit++;
      }
      if (hit === 0) continue;
      var ratio = hit / terms.length;
      var score = ratio * 10 + (phrase ? 8 : 0) - (q.length / 200);
      if (ratio >= 0.5 || (terms.length === 1 && hit === 1)) scored.push({ q: q, s: score });
    }
    scored.sort(function (a, b) { return b.s - a.s; });
    var seen = {}, top = [];
    for (var k = 0; k < scored.length && top.length < 4; k++) {
      var key = scored[k].q.toLowerCase();
      if (seen[key]) continue;
      seen[key] = 1;
      top.push(scored[k].q);
    }

    if (!top.length) { hideSuggest(); return; }
    startersWrap.classList.add("hidden");
    suggestBox.innerHTML = '<span class="bdb-sug-label">Matching questions from the archive</span>';
    top.forEach(function (q) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "bdb-sug-btn";
      b.setAttribute("role", "option");
      b.textContent = q;
      b.addEventListener("click", function () { hideSuggest(); ask(q); });
      suggestBox.appendChild(b);
    });
    suggestBox.className = "show";
  }

  var sugTimer = null;
  input.addEventListener("input", function () {
    clearTimeout(sugTimer);
    sugTimer = setTimeout(updateSuggest, 110);
  });

  /* ---------- chat ---------- */
  function dropStarters() {
    if (!startersGone) {
      startersGone = true;
      startersWrap.classList.add("hidden");
    }
    hideSuggest();
    startersWrap.classList.add("hidden");
  }

  async function ask(text) {
    text = String(text || "").trim();
    if (!text || busy) return;
    dropStarters();
    busy = true;
    addMsg("user", esc(text));
    history.push({ role: "user", content: text });
    var fpLink = root.querySelector("#bd-fullpage");
    if (fpLink) fpLink.href = "https://ask.thebizdom.in/?q=" + encodeURIComponent(text);
    input.value = "";
    sendBtn.disabled = true;

    var typing = document.createElement("div");
    typing.className = "bdb-msg bot bdb-typing";
    typing.innerHTML = "<span></span><span></span><span></span>";
    msgs.appendChild(typing);
    scroll();

    var ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, 45000) : null;

    try {
      var res = await fetch(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, history: history.slice(-6) }),
        signal: ctrl ? ctrl.signal : undefined,
      });
      if (timer) clearTimeout(timer);
      var data = await res.json().catch(function () { return null; });
      typing.remove();
      if (data && data.reply) {
        var clean = (data.sources && data.sources.length) ? data.reply.replace(/\n*\s*Read more:\s*https?:\/\/\S+\s*$/i, "").trim() : data.reply;
        addMsg("bot", render(clean), data.sources, data.suggestions);
        history.push({ role: "assistant", content: data.reply });
      } else {
        addMsg("bot", "Hmm, I couldn't reach the archive just now. Please try again.");
      }
    } catch (e) {
      if (timer) clearTimeout(timer);
      typing.remove();
      addMsg("bot", e && e.name === "AbortError" ? "That question took too long to answer. Please try once more." : "Network hiccup. Please try again in a moment.");
    }
    busy = false;
    sendBtn.disabled = false;
    if (window.innerWidth > 640) input.focus();
  }

  /* ---------- init chips ---------- */
  renderChips(FALLBACK_CHIPS, true);
  loadBank();

  /* ---------- open/close wiring ---------- */
  function openPanel() {
    if (root.classList.contains("open")) { if (window.innerWidth > 640) input.focus(); return; }
    root.classList.add("open");
    fab.setAttribute("aria-expanded", "true");
    loadBank();
    if (!greeted) {
      greeted = true;
      addMsg(
        "bot",
        "Hello. Ask me anything from hundreds of stories in TheBizdom archive: brands, founders, rivalries, markets or eras. Try a suggested question below, or type your own to see matching questions as you go."
      );
    }
    if (window.innerWidth > 640) input.focus();
  }
  function closePanel(returnFocus) {
    root.classList.remove("open");
    fab.setAttribute("aria-expanded", "false");
    hideSuggest();
    if (returnFocus) fab.focus();
  }

  window.BizdomAssistant = {
    open: openPanel,
    close: function () { closePanel(false); },
    ask: function (text) {
      openPanel();
      ask(text);
    }
  };

  fab.addEventListener("click", function () {
    if (root.classList.contains("open")) {
      closePanel(false);
    } else {
      openPanel();
    }
  });
  root.querySelector("#bd-form").addEventListener("submit", function (e) {
    e.preventDefault();
    ask(input.value);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    if (suggestBox.classList.contains("show")) { hideSuggest(); return; }
    if (root.classList.contains("open")) closePanel(true);
  });
})();
