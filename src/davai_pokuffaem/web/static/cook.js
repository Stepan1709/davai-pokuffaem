// Cooking mode: one step at a time, timers, ingredient marks. Without scripts the page
// is the plain list of steps and ingredients.
(function () {
  "use strict";

  // Timers keep the moment they end, so a locked screen or a reload does not slow them.
  function empty() {
    return { step: 0, checked: [], timers: [] };
  }

  function restore(raw) {
    try {
      var state = JSON.parse(raw);
      if (state && Array.isArray(state.checked) && Array.isArray(state.timers)) {
        return state;
      }
    } catch (error) {
      // Damaged or written by something else.
    }
    return empty();
  }

  function stop(state, step) {
    state.timers = state.timers.filter(function (timer) { return timer.step !== step; });
    return state;
  }

  function start(state, step, minutes, now) {
    stop(state, step).timers.push({ step: step, end: now + minutes * 60000 });
    return state;
  }

  function left(timer, now) {
    return Math.max(0, timer.end - now);
  }

  function due(state, now) {
    return state.timers.filter(function (timer) { return left(timer, now) === 0; });
  }

  function clock(milliseconds) {
    var seconds = Math.ceil(milliseconds / 1000);
    var rest = seconds % 60;
    return Math.floor(seconds / 60) + ":" + (rest < 10 ? "0" : "") + rest;
  }

  if (typeof module !== "undefined") {
    module.exports = {
      empty: empty, restore: restore, start: start, stop: stop, left: left, due: due, clock: clock
    };
    return;
  }

  var body = document.body;
  var key = body.dataset.key;
  var steps = document.querySelectorAll(".cook-step");
  var list = document.getElementById("timers");
  var ingredients = document.getElementById("ingredients");
  var audio = null;
  var worker = null;
  var lock = null;
  var lastSignal = 0;
  var announced = {};

  // Storage may be forbidden (private mode): then the state lives until the page is closed.
  function load() {
    try { return restore(localStorage.getItem(key)); } catch (error) { return empty(); }
  }

  var state = load();

  function save() {
    try { localStorage.setItem(key, JSON.stringify(state)); } catch (error) { /* not kept */ }
  }

  function show(number) {
    state.step = Math.min(Math.max(number, 0), steps.length - 1);
    steps.forEach(function (item, i) { item.hidden = i !== state.step; });
    document.getElementById("back").disabled = state.step === 0;
    document.getElementById("next").disabled = state.step === steps.length - 1;
    save();
  }

  function draw() {
    var now = Date.now();
    list.replaceChildren.apply(list, state.timers.map(function (timer) {
      var item = document.createElement("li");
      var rest = left(timer, now);
      var open = document.createElement("button");
      var drop = document.createElement("button");
      open.type = drop.type = "button";
      open.textContent = "Шаг " + (timer.step + 1) + ": " + (rest ? clock(rest) : "готово!");
      open.onclick = function () { show(timer.step); };
      drop.textContent = rest ? "Отменить" : "Выключить сигнал";
      drop.onclick = function () {
        stop(state, timer.step);
        save();
        draw();
      };
      item.className = rest ? "" : "done";
      item.append(open, drop);
      return item;
    }));
  }

  // Browsers allow sound only after a touch, so the context is made or woken on any of them.
  function wakeAudio() {
    var Context = window.AudioContext || window.webkitAudioContext;
    if (!Context) { return; }
    audio = audio || new Context();
    if (audio.state === "suspended") { audio.resume(); }
  }

  function beep() {
    if (!audio || audio.state !== "running") { return; }
    [0, 0.3, 0.6].forEach(function (after) {
      var tone = audio.createOscillator();
      tone.frequency.value = 880;
      tone.connect(audio.destination);
      tone.start(audio.currentTime + after);
      tone.stop(audio.currentTime + after + 0.2);
    });
  }

  function notify(timer) {
    if (!("Notification" in window) || Notification.permission !== "granted") { return; }
    var title = "Таймер: шаг " + (timer.step + 1);
    var options = { body: body.dataset.title, tag: key + ":" + timer.step };
    // Android shows notifications only through a service worker.
    if (worker) {
      worker.showNotification(title, options).catch(function () {});
      return;
    }
    try { new Notification(title, options); } catch (error) { /* not supported */ }
  }

  function tick() {
    var now = Date.now();
    var ringing = due(state, now);
    draw();
    if (!ringing.length) { return; }
    ringing.forEach(function (timer) {
      if (announced[timer.step] !== timer.end) {
        announced[timer.step] = timer.end;
        notify(timer);
      }
    });
    // The signal repeats until it is switched off, so one missed while away is heard on return.
    if (now - lastSignal >= 3000) {
      lastSignal = now;
      beep();
      if (navigator.vibrate) { navigator.vibrate([400, 200, 400]); }
    }
  }

  function keepAwake() {
    if (!navigator.wakeLock || document.visibilityState !== "visible") { return; }
    navigator.wakeLock.request("screen").then(function (granted) { lock = granted; }).catch(function () {});
  }

  function openIngredients(open) {
    ingredients.classList.toggle("open", open);
  }

  body.classList.add("scripted");
  document.querySelector(".cook-nav").hidden = false;
  document.getElementById("close-ingredients").hidden = false;
  document.getElementById("back").onclick = function () { show(state.step - 1); };
  document.getElementById("next").onclick = function () { show(state.step + 1); };
  document.getElementById("open-ingredients").onclick = function () { openIngredients(true); };
  document.getElementById("close-ingredients").onclick = function () { openIngredients(false); };
  document.addEventListener("keydown", function (event) {
    if (event.target.tagName === "INPUT") { return; }
    if (event.key === "ArrowRight") { show(state.step + 1); }
    if (event.key === "ArrowLeft") { show(state.step - 1); }
    if (event.key === "Escape") { openIngredients(false); }
  });
  document.addEventListener("pointerdown", wakeAudio);

  steps.forEach(function (item, i) {
    var button = item.querySelector(".start-timer");
    if (!button) { return; }
    button.onclick = function () {
      wakeAudio();
      start(state, i, Number(button.dataset.minutes), Date.now());
      save();
      draw();
    };
  });

  document.querySelectorAll("[data-line]").forEach(function (box) {
    var line = Number(box.dataset.line);
    box.checked = state.checked.indexOf(line) !== -1;
    box.onchange = function () {
      state.checked = state.checked.filter(function (other) { return other !== line; });
      if (box.checked) { state.checked.push(line); }
      save();
    };
  });

  var full = document.getElementById("fullscreen");
  if (document.documentElement.requestFullscreen) {
    full.hidden = false;
    full.onclick = function () {
      var done = document.fullscreenElement
        ? document.exitFullscreen()
        : document.documentElement.requestFullscreen();
      done.catch(function () {});
    };
  }

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/static/cook_sw.js")
      .then(function (registration) { worker = registration; })
      .catch(function () {});
  }
  var ask = document.getElementById("notify");
  if ("Notification" in window && Notification.permission === "default") {
    ask.hidden = false;
    ask.onclick = function () {
      Notification.requestPermission().then(function () { ask.hidden = true; });
    };
  }

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") {
      keepAwake();
      lastSignal = 0;
      tick();
    }
  });

  show(state.step);
  keepAwake();
  tick();
  setInterval(tick, 500);
})();
