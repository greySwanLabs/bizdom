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

  window.addEventListener("load", function () {
    var box = story.querySelector(".bd-askbox");
    if (!box || !window.BizdomAssistant || !window.BizdomAssistant.ask) return;
    box.hidden = false;
    box.querySelectorAll("[data-bd-ask]").forEach(function (b) {
      b.addEventListener("click", function () { window.BizdomAssistant.ask(b.dataset.bdAsk); });
    });
  });
})();
