"use strict";
/* The embedded trademark briefly animates in the header without blocking the page. */
(function () {
  var root = document.documentElement;
  var current = null;
  var template = null;
  var wasHidden = document.hidden;
  var hold = 180;
  var fade = 220;
  root.classList.add("intro-pending");

  function start(screen) {
    if (current) return;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      root.classList.remove("intro-pending");
      screen.remove();
      return;
    }
    if (!template) template = screen.cloneNode(true);
    var timers = [];
    var finished = false;
    var launched = false;
    var revealing = false;
    var visibleAt = 0;
    var mark = screen.querySelector("img");
    var state = { finish: finish, resume: launch, pause: pause };
    current = state;
    root.classList.add("intro-pending");
    root.classList.remove("intro-revealing");

    function later(callback, delay) {
      var id = setTimeout(callback, delay);
      timers.push(id);
    }
    function clearTimers() {
      timers.forEach(clearTimeout);
      timers = [];
    }
    function finish() {
      if (finished) return;
      finished = true;
      clearTimers();
      root.classList.remove("intro-pending", "intro-revealing");
      screen.remove();
      document.removeEventListener("keydown", skipOnKey);
      current = null;
    }
    function skipOnKey(event) {
      if (
        [
          "Escape",
          "Tab",
          "ArrowDown",
          "ArrowUp",
          "PageDown",
          "PageUp",
          "Home",
          "End",
          " ",
        ].indexOf(event.key) >= 0
      )
        finish();
    }
    function siteReady() {
      var css = document.getElementById("site-styles");
      return !css || Boolean(css.sheet);
    }
    function leave() {
      if (finished || document.hidden || revealing) return;
      // Keep the letterhead until its normal stylesheet is available.
      if (!siteReady() && Date.now() - visibleAt < 1500) {
        later(leave, 80);
        return;
      }
      revealing = true;
      root.classList.add("intro-revealing");
      screen.classList.add("is-leaving");
      later(finish, fade + 80);
    }
    function launch() {
      if (finished || launched || document.hidden) return;
      launched = true;
      visibleAt = Date.now();
      var raf =
        window.requestAnimationFrame ||
        function (callback) {
          setTimeout(callback, 16);
        };
      // Two frames preserve the fade even with a fully cached, embedded logo.
      raf(function () {
        raf(function () {
          if (finished || document.hidden) {
            launched = false;
            return;
          }
          screen.classList.add("is-ready");
          later(leave, hold);
          later(finish, 2200);
        });
      });
    }
    function pause() {
      if (finished) return;
      clearTimers();
      launched = false;
      revealing = false;
      root.classList.remove("intro-revealing");
      screen.classList.remove("is-ready", "is-leaving");
    }
    document.addEventListener("keydown", skipOnKey);
    // The trademark is embedded in the document: no image or JS fetch can skip it.
    mark.addEventListener("load", launch, { once: true });
    mark.addEventListener("error", launch, { once: true });
    if (mark.complete) launch();
    else later(launch, 300);
  }

  function replay() {
    if (current) {
      current.pause();
      current.resume();
      return;
    }
    if (!template || !document.body) return;
    var screen = template.cloneNode(true);
    document.body.insertBefore(screen, document.body.firstChild);
    start(screen);
  }
  var boot = new MutationObserver(function () {
    var screen = document.querySelector(".intro-screen");
    if (screen && screen.querySelector(".intro-caption")) {
      boot.disconnect();
      start(screen);
    }
  });
  boot.observe(document.documentElement, { childList: true, subtree: true });
  window.addEventListener("pageshow", function (event) {
    if (event.persisted) replay();
  });
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      wasHidden = true;
      if (current) current.pause();
    } else if (wasHidden) {
      wasHidden = false;
      replay();
    }
  });
})();
