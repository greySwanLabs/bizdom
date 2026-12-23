/* Bizdom Assistant — floating AI guide for TheBizdom.
   Talks to /api/chat (Cloudflare Pages Function + Workers AI).
   Knowledge: the site's own article archive. No dependencies.
   Classes are bdb-* and scoped under #bd-bot so they never collide
   with homepage styles. Starter prompts come from /bizdom-starters.json
   (build-time, a few KB) instead of the full knowledge file. */
(function () {
  "use strict";

  var DEEP = "#0F2A27", INK = "#163936", LINK = "#0B6F66", PAPER = "#f8fbfb";
  var API = "/api/chat";

  /* ---------- inject styles ---------- */
  var css = [
    "#bd-bot{position:fixed;right:16px;bottom:max(16px,env(safe-area-inset-bottom));z-index:9999;font-family:'Titillium Web',-apple-system,'Segoe UI',sans-serif;}",
    "#bd-bot *{box-sizing:border-box;margin:0;padding:0;}",
    "#bd-fab{width:56px;height:56px;border-radius:50%;border:none;cursor:pointer;background:" + DEEP + ";color:#fff;display:flex;align-items:center;justify-content:center;box-shadow:0 6px 20px rgba(10,40,38,.35);transition:transform .18s ease,background .18s ease;}",
    "#bd-fab:hover{background:#1d4a45;transform:translateY(-2px);}",
    "#bd-fab:focus-visible{outline:3px solid #2EC4B6;outline-offset:2px;}",
    "#bd-fab svg{width:26px;height:26px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;}",
    "#bd-fab .bdb-x{display:none;}",
    "#bd-bot.open #bd-fab .bdb-chat{display:none;}",
    "#bd-bot.open #bd-fab .bdb-x{display:block;}",
    "#bd-panel{position:absolute;right:0;bottom:72px;width:360px;max-width:calc(100vw - 32px);height:520px;max-height:calc(100dvh - 150px);background:#fff;border-radius:16px;box-shadow:0 20px 60px rgba(10,40,38,.28);display:none;flex-direction:column;overflow:hidden;border:1px solid rgba(15,42,39,.14);}",
    "#bd-bot.open #bd-panel{display:flex;animation:bdbIn .22s ease;}",
    "@keyframes bdbIn{from{opacity:0;transform:translateY(12px) scale(.98);}to{opacity:1;transform:none;}}",
    "#bd-head{background:" + DEEP + ";color:#fff;padding:14px 16px;}",
    "#bd-head strong{display:block;font-size:15px;letter-spacing:.3px;}",
    "#bd-head span{display:block;font-size:11.5px;opacity:.75;margin-top:2px;}",
    "#bd-msgs{flex:1;overflow-y:auto;padding:14px;background:" + PAPER + ";}",
    "#bd-msgs::-webkit-scrollbar{width:6px;}#bd-msgs::-webkit-scrollbar-thumb{background:rgba(15,42,39,.25);border-radius:3px;}",
    ".bdb-msg{max-width:88%;padding:9px 13px;border-radius:14px;margin-bottom:10px;font-size:14px;line-height:1.55;white-space:pre-wrap;word-wrap:break-word;}",
    ".bdb-msg.user{background:" + LINK + ";color:#fff;margin-left:auto;border-bottom-right-radius:4px;}",
    ".bdb-msg.bot{background:#fff;color:#1c2b2a;border:1px solid rgba(15,42,39,.12);border-bottom-left-radius:4px;}",
    ".bdb-msg.bot a{color:" + LINK + ";}",
    ".bdb-src{display:block;margin-top:8px;font-size:11.5px;}",
    ".bdb-src a{color:" + LINK + ";text-decoration:none;font-weight:700;}",
    "#bd-starters{display:flex;flex-wrap:wrap;gap:6px;margin:0 14px 12px;}",
    ".bdb-chip{border:1px solid rgba(22,57,54,.28);border-radius:999px;padding:8px 14px;min-height:36px;background:#fff;color:" + INK + ";font-size:12px;cursor:pointer;transition:all .15s;font-family:inherit;}",
    ".bdb-chip:hover{background:" + INK + ";color:#fff;}",
    ".bdb-chip:focus-visible{outline:2px solid " + LINK + ";outline-offset:2px;}",
    "#bd-form{display:flex;gap:8px;padding:12px;border-top:1px solid rgba(15,42,39,.12);background:#fff;}",
    "#bd-input{flex:1;border:1px solid rgba(15,42,39,.25);border-radius:10px;padding:9px 12px;font-size:16px;font-family:inherit;outline:none;color:#1c2b2a;}",
    "#bd-input:focus{border-color:" + LINK + ";}",
    "#bd-send{width:40px;height:40px;border:none;border-radius:10px;background:" + LINK + ";color:#fff;cursor:pointer;display:flex;align-items:center;justify-content:center;flex:none;}",
    "#bd-send:hover{background:" + DEEP + ";}",
    "#bd-send:focus-visible{outline:2px solid " + LINK + ";outline-offset:2px;}",
    "#bd-send svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;}",
    "#bd-send:disabled{opacity:.5;cursor:default;}",
    ".bdb-typing span{display:inline-block;width:6px;height:6px;border-radius:50%;background:rgba(15,42,39,.45);margin-right:3px;animation:bdbB 1.1s infinite;}",
    ".bdb-typing span:nth-child(2){animation-delay:.18s;}.bdb-typing span:nth-child(3){animation-delay:.36s;}",
    "@keyframes bdbB{0%,60%,100%{transform:none;opacity:.4;}30%{transform:translateY(-4px);opacity:1;}}",
    "@media(max-width:640px){#bd-panel{position:fixed;right:12px;left:12px;width:auto;bottom:calc(72px + env(safe-area-inset-bottom));max-height:min(75dvh,calc(100dvh - var(--bd-header-h,52px) - 96px));height:auto;}}",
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
    '<div id="bd-head"><strong>Bizdom Assistant</strong><span>Ask the Indian business history archive</span></div>' +
    '<div id="bd-msgs"></div>' +
    '<div id="bd-starters"></div>' +
    '<form id="bd-form"><input id="bd-input" type="text" maxlength="1000" placeholder="Ask about Indian business history…" autocomplete="off"><button id="bd-send" type="submit" aria-label="Send"><svg viewBox="0 0 24 24"><path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z"/></svg></button></form>' +
    "</div>";
  document.body.appendChild(root);

  var fab = root.querySelector("#bd-fab");
  var msgs = root.querySelector("#bd-msgs");
  var starters = root.querySelector("#bd-starters");
  var input = root.querySelector("#bd-input");
  var sendBtn = root.querySelector("#bd-send");
  var history = [];
  var greeted = false;
  var startersGone = false;

  /* ---------- helpers ---------- */
  function esc(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function render(text) {
    var html = esc(text);
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/(https?:\/\/[^\s<>"')]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
    return html;
  }
  function scroll() { msgs.scrollTop = msgs.scrollHeight; }

  function addMsg(role, html, sources) {
    var div = document.createElement("div");
    div.className = "bdb-msg " + role;
    div.innerHTML = html;
    if (sources && sources.length) {
      var s = document.createElement("span");
      s.className = "bdb-src";
      s.innerHTML = sources.map(function (x) {
        return '<a href="' + x.url + '" target="_blank" rel="noopener">→ ' + esc(x.title) + "</a>";
      }).join("<br>");
      div.appendChild(s);
    }
    msgs.appendChild(div);
    scroll();
    return div;
  }

  function dropStarters() {
    if (!startersGone) {
      startersGone = true;
      starters.innerHTML = "";
    }
  }

  /* ---------- chat ---------- */
  async function ask(text) {
    text = String(text || "").trim();
    if (!text) return;
    dropStarters();
    addMsg("user", esc(text));
    history.push({ role: "user", content: text });
    input.value = "";
    sendBtn.disabled = true;

    var typing = document.createElement("div");
    typing.className = "bdb-msg bot bdb-typing";
    typing.innerHTML = "<span></span><span></span><span></span>";
    msgs.appendChild(typing);
    scroll();

    try {
      var res = await fetch(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, history: history.slice(-6) }),
      });
      var data = await res.json();
      typing.remove();
      if (data && data.reply) {
        addMsg("bot", render(data.reply), data.sources);
        history.push({ role: "assistant", content: data.reply });
      } else {
        addMsg("bot", "Hmm, I couldn't reach the archive just now. Please try again.");
      }
    } catch (e) {
      typing.remove();
      addMsg("bot", "Network hiccup. Please try again in a moment.");
    }
    sendBtn.disabled = false;
    input.focus();
  }

  /* ---------- starter prompts from the newest posts (small file) ---------- */
  var FALLBACK_CHIPS = [
    "How did Fevicol become iconic?",
    "Story of the Bombay Stock Exchange",
    "How did Essar begin?",
  ];

  function fillStarters(labels) {
    starters.innerHTML = "";
    labels.slice(0, 3).forEach(function (label) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "bdb-chip";
      b.textContent = label;
      b.addEventListener("click", function () { ask(label); });
      starters.appendChild(b);
    });
  }

  function buildChips() {
    fillStarters(FALLBACK_CHIPS);
    fetch("/bizdom-starters.json", { cache: "force-cache" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (posts) {
        if (!Array.isArray(posts) || !posts.length) return;
        var pool = posts.slice(0, 12).map(function (p) {
          var title = String(p.title || "").trim();
          var head = title.split(":")[0].trim();
          return head.length >= 12 ? head : title;
        }).filter(function (t) { return t.length > 3 && t.length < 60; });
        if (pool.length < 3) return;
        var day = Math.floor(Date.now() / 864e5);
        var start = day % Math.max(pool.length - 2, 1);
        var picks = pool.slice(start, start + 3);
        while (picks.length < 3) picks.push(pool[picks.length % pool.length]);
        fillStarters(picks.map(function (t) { return "Tell me about " + t; }));
      })
      .catch(function () { /* fallback chips already in place */ });
  }
  buildChips();

  /* ---------- open/close wiring ---------- */
  function openPanel() {
    if (root.classList.contains("open")) { input.focus(); return; }
    root.classList.add("open");
    fab.setAttribute("aria-expanded", "true");
    if (!greeted) {
      greeted = true;
      addMsg(
        "bot",
        "Hello! I'm the Bizdom Assistant, trained on every story in TheBizdom archive. Ask me about Indian brands, business houses, markets or trade history."
      );
    }
    input.focus();
  }
  function closePanel(returnFocus) {
    root.classList.remove("open");
    fab.setAttribute("aria-expanded", "false");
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
    if (e.key === "Escape" && root.classList.contains("open")) closePanel(true);
  });
})();
