/* Page changes, Follow buttons and offline reading. */
(function () {
  "use strict";

  /* The tapped cover grows into the story's cover, and shrinks back on return. */
  function cardImage(path) {
    var links = document.querySelectorAll("main a[href]");
    for (var i = 0; i < links.length; i++) {
      var img = links[i].querySelector("img");
      if (img && new URL(links[i].href).pathname === path) {
        var box = img.getBoundingClientRect();
        if (box.width && box.bottom > 0 && box.top < innerHeight) return img;
      }
    }
    return null;
  }
  function name(img, transition) {
    if (!img) return;
    img.style.viewTransitionName = "bd-cover";
    transition.finished.finally(function () { img.style.viewTransitionName = ""; });
  }
  window.addEventListener("pageswap", function (e) {
    if (!e.viewTransition || !e.activation || !e.activation.entry.url) return;
    var to = new URL(e.activation.entry.url).pathname;
    var card = cardImage(to);
    var cover = document.querySelector(".bd-cover img");
    if (card) name(card, e.viewTransition);
    else if (cover && cover.getBoundingClientRect().bottom > 0) name(cover, e.viewTransition);
  });
  window.addEventListener("pagereveal", function (e) {
    if (!e.viewTransition || !window.navigation || !navigation.activation || !navigation.activation.from) return;
    var card = cardImage(new URL(navigation.activation.from.url).pathname);
    name(card || document.querySelector(".bd-cover img"), e.viewTransition);
  });

  document.addEventListener("click", function (e) {
    var el = e.target.closest("[data-follow]");
    if (!el) return;
    if (window.gtag) gtag("event", "follow_click", { method: el.dataset.follow });
    if (!el.dataset.copy) return;
    var say = function (text) { el.textContent = text; setTimeout(function () { el.textContent = "Copy address"; }, 2500); };
    if (!navigator.clipboard) { say("Copy failed"); return; }
    navigator.clipboard.writeText(el.dataset.copy).then(function () { say("Address copied"); }, function () { say("Copy failed"); });
  });

  if ("serviceWorker" in navigator && /^(www\.thebizdom\.in|localhost)$/.test(location.hostname)) {
    window.addEventListener("load", function () { navigator.serviceWorker.register("/sw.js"); });
  }
})();
