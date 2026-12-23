---
---
/* TheBizdom UI behaviours: drawer focus trap and scroll lock, reading
   progress bar, search empty state and no-results chips.
   Runs after the theme script and only reacts to its class toggles. */
(function () {
  "use strict";

  var body = document.body;
  var menuBtn = document.getElementById("menu");
  var sidebar = document.getElementById("sidebar");
  var mask = document.getElementById("mask");
  var searchBtn = document.getElementById("search");
  var wrapper = document.querySelector(".search-wrapper");
  var searchForm = document.querySelector(".search-form");
  var searchInput = wrapper ? wrapper.querySelector(".search-field") : null;
  var results = wrapper ? wrapper.querySelector(".search-results") : null;
  var searchClose = wrapper ? wrapper.querySelector(".bd-search-close") : null;
  var progressBar = document.querySelector(".bd-read-progress");
  var article = document.querySelector(".post-content");

  /* ------------------------------------------------------------------ */
  /* Drawer: observe the theme's toggle, add a11y + focus trap          */
  /* ------------------------------------------------------------------ */
  var lastFocused = null;

  function drawerFocusables() {
    if (!sidebar) return [];
    var items = sidebar.querySelectorAll("a[href], button:not([disabled])");
    return Array.prototype.slice.call(items);
  }

  function onDrawerChange(open) {
    body.classList.toggle("bd-drawer-open", open);
    sidebar.setAttribute("aria-hidden", open ? "false" : "true");
    if (menuBtn) menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      lastFocused = document.activeElement;
      var first = drawerFocusables()[0];
      if (first) first.focus();
    } else if (lastFocused && sidebar.contains(document.activeElement)) {
      lastFocused.focus();
      lastFocused = null;
    }
  }

  function closeDrawer() {
    body.classList.remove("push-menu-to-right");
    if (sidebar) sidebar.classList.remove("open");
    var overlay = document.querySelector(".overlay");
    if (overlay) overlay.classList.remove("show");
    if (mask) mask.classList.remove("show");
  }

  if (sidebar) {
    sidebar.setAttribute("aria-hidden", "true");
    new MutationObserver(function () {
      onDrawerChange(sidebar.classList.contains("open"));
    }).observe(sidebar, { attributes: true, attributeFilter: ["class"] });

    var close = sidebar.querySelector(".bd-drawer-close");
    if (close) {
      close.addEventListener("click", function () {
        closeDrawer();
        if (menuBtn) menuBtn.focus();
      });
    }
    if (mask) {
      mask.addEventListener("click", function () {
        if (menuBtn) menuBtn.focus();
      });
    }
  }

  /* New Post labels expire three days after publication, even between builds. */
  Array.prototype.forEach.call(document.querySelectorAll(".new-post-tag[data-post-date]"), function (tag) {
    var published = Date.parse(tag.getAttribute("data-post-date"));
    var age = Date.now() - published;
    tag.hidden = !(age >= 0 && age <= 259200000);
  });

  /* ------------------------------------------------------------------ */
  /* Full-text search: Pagefind loads only when the overlay is opened   */
  /* ------------------------------------------------------------------ */
  var PILLARS = [
    {% for pillar in site.data.pillars %}
    [{{ pillar.short | jsonify }}, {{ '/category/' | append: pillar.slug | append: '/' | jsonify }}]{% unless forloop.last %},{% endunless %}
    {% endfor %}
  ];
  var ERAS = [
    ["Pre-1947", "/era/pre-1947/"],
    ["Licence Raj", "/era/licence-raj/"],
    ["LPG era", "/era/lpg-era/"],
    ["Current era", "/era/current-era/"]
  ];
  var STARTERS = ["Tata", "Licence Raj", "Bombay", "Advertising"];
  var categoryFilter = document.getElementById("bd-search-category");
  var eraFilter = document.getElementById("bd-search-era");
  var pagefindPromise = null;
  var searchSerial = 0;

  function chipsRow() {
    var html = '<div class="bd-search-chips">';
    PILLARS.forEach(function (p) {
      html += '<a href="' + p[1] + '">' + p[0] + "</a>";
    });
    ERAS.forEach(function (e) {
      html += '<a href="' + e[1] + '">' + e[0] + "</a>";
    });
    STARTERS.forEach(function (q) {
      html += '<button type="button" data-bd-query="' + q + '">' + q + "</button>";
    });
    return html + "</div>";
  }

  function wireQueryButtons(host) {
    Array.prototype.forEach.call(host.querySelectorAll("[data-bd-query]"), function (btn) {
      btn.addEventListener("click", function () {
        runQuery(btn.getAttribute("data-bd-query"));
      });
    });
  }

  function runQuery(text) {
    if (!searchInput) return;
    searchInput.value = text;
    searchInput.dispatchEvent(new Event("input", { bubbles: true }));
    searchInput.focus();
  }

  function showEmptyState() {
    if (!results) return;
    results.innerHTML = "";
    var div = document.createElement("div");
    div.className = "bd-search-empty";
    div.innerHTML = "<p>Browse by shelf or era, or try one of these:</p>" + chipsRow();
    results.appendChild(div);
    wireQueryButtons(div);
  }

  function showStatus(text) {
    results.innerHTML = "";
    var status = document.createElement("p");
    status.className = "bd-search-status";
    status.textContent = text;
    results.appendChild(status);
  }

  function showNoResults(query) {
    results.innerHTML = "";
    var div = document.createElement("div");
    div.className = "bd-search-empty";
    div.innerHTML = "<p>No stories match that. Try a company, a city or an era.</p>" + chipsRow();
    var ask = document.createElement("button");
    ask.type = "button";
    ask.className = "bd-search-ask";
    ask.textContent = "Ask the archive";
    ask.addEventListener("click", function () {
      if (searchBtn && wrapper && wrapper.classList.contains("active")) searchBtn.click();
      if (window.BizdomAssistant && window.BizdomAssistant.ask) {
        window.BizdomAssistant.ask(query);
      }
    });
    div.appendChild(ask);
    results.appendChild(div);
    wireQueryButtons(div);
  }

  function loadPagefind() {
    if (!pagefindPromise) {
      pagefindPromise = import("/pagefind/pagefind.js").then(function (pf) {
        return pf.init().then(function () { return pf; });
      }).catch(function (error) {
        pagefindPromise = null;
        throw error;
      });
    }
    return pagefindPromise;
  }

  function activeFilters() {
    var filters = {};
    if (categoryFilter && categoryFilter.value) filters.category = categoryFilter.value;
    if (eraFilter && eraFilter.value) filters.era = eraFilter.value;
    return filters;
  }

  function renderResults(items, total) {
    results.innerHTML = "";
    var summary = document.createElement("p");
    summary.className = "bd-search-summary";
    summary.textContent = total + (total === 1 ? " story found" : " stories found");
    results.appendChild(summary);
    items.forEach(function (data) {
      var card = document.createElement("article");
      card.className = "bd-search-result";
      var link = document.createElement("a");
      link.href = data.url;
      var meta = document.createElement("p");
      meta.className = "bd-search-result-meta";
      meta.textContent = [data.meta.category || "", data.meta.date || ""].filter(Boolean).join(" · ");
      var title = document.createElement("h3");
      title.textContent = data.meta.title || "Untitled story";
      var excerpt = document.createElement("p");
      excerpt.className = "bd-search-excerpt";
      excerpt.innerHTML = data.excerpt;
      link.appendChild(meta);
      link.appendChild(title);
      link.appendChild(excerpt);
      card.appendChild(link);
      results.appendChild(card);
    });
  }

  async function performSearch() {
    if (!results || !searchInput) return;
    var query = searchInput.value.trim();
    if (!query) {
      searchSerial += 1;
      showEmptyState();
      return;
    }
    var serial = ++searchSerial;
    showStatus("Searching the full archive...");
    try {
      var pf = await loadPagefind();
      var response = await pf.debouncedSearch(query, { filters: activeFilters() }, 250);
      if (!response || serial !== searchSerial) return;
      if (!response.results.length) {
        showNoResults(query);
        return;
      }
      var items = await Promise.all(response.results.slice(0, 8).map(function (result) {
        return result.data();
      }));
      if (serial === searchSerial) renderResults(items, response.results.length);
    } catch (error) {
      if (serial === searchSerial) showStatus("Search could not load. Please try again in a moment.");
    }
  }

  function onSearchChange(open) {
    if (searchBtn) searchBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      loadPagefind().catch(function () { /* performSearch displays the error */ });
      if (searchInput && !searchInput.value) showEmptyState();
      if (searchInput) searchInput.focus();
    } else {
      searchSerial += 1;
    }
  }

  if (wrapper) {
    new MutationObserver(function () {
      onSearchChange(wrapper.classList.contains("active"));
    }).observe(wrapper, { attributes: true, attributeFilter: ["class"] });
  }

  if (searchInput) searchInput.addEventListener("input", performSearch);
  if (categoryFilter) categoryFilter.addEventListener("change", performSearch);
  if (eraFilter) eraFilter.addEventListener("change", performSearch);

  if (searchClose && searchBtn) {
    searchClose.addEventListener("click", function () {
      searchBtn.click();
      searchBtn.focus();
    });
  }

  /* ------------------------------------------------------------------ */
  /* Reading progress bar on articles                                    */
  /* ------------------------------------------------------------------ */
  if (progressBar && article) {
    var ticking = false;
    function update() {
      ticking = false;
      var rect = article.getBoundingClientRect();
      var total = rect.height - window.innerHeight + progressBar.offsetTop;
      if (total <= 0) {
        progressBar.style.width = "0";
        return;
      }
      var done = Math.min(Math.max(-rect.top + progressBar.offsetTop, 0), total);
      progressBar.style.width = (done / total) * 100 + "%";
    }
    function onScroll() {
      if (!ticking) {
        ticking = true;
        requestAnimationFrame(update);
      }
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    update();
  }

  /* ------------------------------------------------------------------ */
  /* Escape handling (drawer first, then search)                         */
  /* ------------------------------------------------------------------ */
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    if (sidebar && sidebar.classList.contains("open")) {
      closeDrawer();
      if (menuBtn) menuBtn.focus();
      return;
    }
    if (wrapper && wrapper.classList.contains("active")) {
      if (searchBtn) {
        searchBtn.click();
        searchBtn.focus();
      }
    }
  });

  /* Focus trap for the open drawer */
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Tab" || !sidebar || !sidebar.classList.contains("open")) return;
    var items = drawerFocusables();
    if (!items.length) return;
    var first = items[0];
    var last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  });
})();
