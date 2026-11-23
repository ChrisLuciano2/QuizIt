// Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"use strict";
/* Accessibility and sound settings shared by every page.
 *
 *   Theme            dark (default), light, or colour-blind safe
 *   High contrast    on top of any theme
 *   Text size        87.5% to 175%
 *   Reduce motion    stops animations (follows the system setting until chosen)
 *   Sound            music and sound effects, each with a volume
 *
 * Choices live in this browser (localStorage). Pages that play sound set
 * <html data-audio-default="host"> to start with sound on; every other page, including
 * players' phones, starts muted so thirty phones don't all make noise at once.
 */
(function () {
  const KEY = { contrast: "qi-contrast", theme: "qi-theme", scale: "qi-scale", motion: "qi-motion",
                music: "qi-music", musicVol: "qi-music-vol", sfx: "qi-sfx", sfxVol: "qi-sfx-vol" };
  const root = document.documentElement;
  const listeners = [];

  function ls(k, v) {
    try {
      if (v === undefined) return localStorage.getItem(k);
      localStorage.setItem(k, v);
    } catch (_) { /* storage blocked: settings just won't stick */ }
    return null;
  }
  const hostDefault = () => root.dataset.audioDefault === "host";
  const reduced = () => { try { return matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (_) { return false; } };
  const DEFAULTS = {
    contrast: () => "normal", theme: () => "dark", scale: () => 100,
    motion: () => (reduced() ? "reduce" : "full"),
    music: () => (hostDefault() ? "on" : "off"), musicVol: () => 60,
    sfx: () => (hostDefault() ? "on" : "off"), sfxVol: () => 70,
  };
  const NUMERIC = new Set(["scale", "musicVol", "sfxVol"]);

  function get(name) {
    const raw = ls(KEY[name]);
    if (raw === null || raw === "") return DEFAULTS[name]();
    if (NUMERIC.has(name)) {
      const n = Number(raw);
      return Number.isFinite(n) ? n : DEFAULTS[name]();
    }
    return raw;
  }

  function apply() {
    root.style.fontSize = Math.max(87.5, Math.min(175, get("scale"))) + "%";
    root.dataset.contrast = get("contrast") === "high" ? "high" : "";
    const theme = get("theme");
    root.dataset.theme = theme === "light" || theme === "cbsafe" ? theme : "";
    root.dataset.motion = get("motion") === "reduce" ? "reduce" : "";
  }

  function set(name, value) {
    ls(KEY[name], String(value));
    apply();
    listeners.slice().forEach((f) => { try { f(name, value); } catch (_) { /* a listener must not break settings */ } });
  }

  const api = { get, set, apply, onChange: (f) => listeners.push(f), KEY };
  window.QISettings = api;
  apply();

  /* ---------- the dialog ---------- */
  function h(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "class") n.className = v; else if (k === "text") n.textContent = v; else n.setAttribute(k, v);
    }
    kids.forEach((c) => n.append(c));
    return n;
  }

  let dlg = null;
  const syncers = [];

  function radioGroup(legend, name, options) {
    const fs = h("fieldset", {}, h("legend", { text: legend }));
    options.forEach(([value, label]) => {
      const id = `qi-${name}-${value}`;
      const input = h("input", { type: "radio", name: "qi-" + name, id, value });
      input.addEventListener("change", () => set(name, value));
      fs.append(h("label", { class: "opt", for: id }, input, h("span", { text: label })));
      syncers.push(() => { input.checked = get(name) === value; });
    });
    return fs;
  }

  function checkbox(name, label, onValue, offValue, hint) {
    const id = "qi-cb-" + name;
    const input = h("input", { type: "checkbox", id });
    input.addEventListener("change", () => set(name, input.checked ? onValue : offValue));
    syncers.push(() => { input.checked = get(name) === onValue; });
    const wrap = h("label", { class: "opt", for: id }, input, h("span", { text: label }));
    if (hint) wrap.append(h("small", { class: "hint", text: hint }));
    return wrap;
  }

  function slider(label, name, min, max, step, fmt) {
    const id = "qi-rg-" + name;
    const val = h("output", { class: "val", for: id });
    const input = h("input", { type: "range", id, min, max, step });
    input.addEventListener("input", () => { set(name, input.value); val.textContent = fmt(Number(input.value)); });
    syncers.push(() => { input.value = get(name); val.textContent = fmt(get(name)); });
    return h("div", {}, h("div", { class: "row" }, h("label", { for: id, text: label }), val), input);
  }

  function build() {
    const close = h("button", { type: "button", "aria-label": "Close settings", text: "×" });
    const x = h("form", { method: "dialog", class: "dlg-x" }, close);
    const test = h("button", { type: "button", class: "btn", text: "Play a test sound" });
    test.addEventListener("click", async () => {
      if (window.QIaudio) { await QIaudio.unlock(); QIaudio.sfx("correct"); }
    });
    const reset = h("button", { type: "button", class: "btn ghost", text: "Reset to defaults" });
    reset.addEventListener("click", () => {
      Object.values(KEY).forEach((k) => ls(k, ""));
      apply(); listeners.slice().forEach((f) => f("reset")); syncers.forEach((f) => f());
    });
    dlg = h("dialog", { id: "qi-settings", "aria-labelledby": "qi-settings-title" },
      x, h("h2", { id: "qi-settings-title", text: "Settings" }),
      radioGroup("Colours", "theme", [["dark", "Dark purple (default)"], ["light", "Light"],
                                      ["cbsafe", "Colour-blind safe (blue and orange)"]]),
      h("fieldset", {}, h("legend", { text: "Contrast and text" }),
        checkbox("contrast", "High contrast", "high", "normal"),
        slider("Text size", "scale", 87.5, 175, 12.5, (n) => Math.round(n) + "%"),
        checkbox("motion", "Reduce motion (no animations)", "reduce", "full")),
      h("fieldset", {}, h("legend", { text: "Sound" }),
        checkbox("music", "Music", "on", "off"),
        slider("Music volume", "musicVol", 0, 100, 5, (n) => n + "%"),
        checkbox("sfx", "Sound effects", "on", "off"),
        slider("Effects volume", "sfxVol", 0, 100, 5, (n) => n + "%"),
        test),
      h("p", { class: "hint", text: "Your choices are saved on this device only." }),
      h("div", { class: "actions" }, reset));
    document.body.append(dlg);
  }

  function open() {
    if (!dlg) build();
    syncers.forEach((f) => f());
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
  }

  function addButton() {
    if (document.getElementById("qi-settings-btn")) return;
    const bar = document.querySelector(".bar-right") || document.querySelector(".bar");
    if (!bar) return;
    const b = h("button", { type: "button", id: "qi-settings-btn", class: "settings-btn",
                            "aria-haspopup": "dialog", text: "Settings" });
    b.addEventListener("click", open);
    bar.append(b);
  }

  /* A quick mute/unmute for sound, placed by a page next to its controls. */
  api.soundButton = function (into) {
    const b = h("button", { type: "button", class: "sound-btn", "aria-pressed": "false" });
    const paint = () => {
      const on = get("music") === "on" || get("sfx") === "on";
      b.setAttribute("aria-pressed", String(on));
      b.setAttribute("aria-label", on ? "Sound is on. Press to mute" : "Sound is off. Press to turn on");
      b.title = on ? "Mute sound" : "Turn sound on";
      b.textContent = on ? "🔊" : "🔇";
    };
    b.addEventListener("click", async () => {
      const on = get("music") === "on" || get("sfx") === "on";
      set("music", on ? "off" : "on");
      set("sfx", on ? "off" : "on");
      if (!on && window.QIaudio) await QIaudio.unlock();
    });
    api.onChange(paint);
    paint();
    if (into) into.append(b);
    return b;
  };

  document.addEventListener("DOMContentLoaded", addButton);
  if (document.readyState !== "loading") addButton();
})();
