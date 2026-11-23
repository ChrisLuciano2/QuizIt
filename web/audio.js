// Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"use strict";
/* Offline game audio, made with the Web Audio API. No files, no network.
 *
 *   QIaudio.music("lobby" | "play" | "board" | "podium" | null)   background music
 *   QIaudio.sfx("correct" | "wrong" | "tick" | "join" | "reveal" | "start" | "fanfare")
 *   QIaudio.unlock()          call from a click/tap: browsers only allow sound after one
 *   QIaudio.status()          what a page needs to show a "tap for sound" hint
 *
 * Music: "play" during questions, "board" while the leaderboard is up, "podium" at the end.
 * Volumes and on/off come from QISettings. Nothing starts until a person has clicked,
 * and everything pauses while the tab is hidden.
 */
(function () {
  const AC = window.AudioContext || window.webkitAudioContext;
  const S = () => window.QISettings;
  let ctx = null, musicGain = null, sfxGain = null;
  let wantTrack = null, current = null, unlocked = false;
  const listeners = [];
  const stats = { notes: 0, sfx: 0, track: null, starts: 0 };

  const on = (name) => !!S() && S().get(name) === "on";
  const vol = (name) => (S() ? S().get(name) / 100 : 0);
  const mtof = (m) => 440 * Math.pow(2, (m - 69) / 12);
  const emit = () => listeners.slice().forEach((f) => { try { f(status()); } catch (_) { /* ignore */ } });

  function ensure() {
    if (!AC) return null;
    if (!ctx) {
      ctx = new AC();
      const master = ctx.createGain();
      master.gain.value = 0.9;
      master.connect(ctx.destination);
      musicGain = ctx.createGain(); musicGain.connect(master);
      sfxGain = ctx.createGain(); sfxGain.connect(master);
      volumes();
    }
    return ctx;
  }

  function volumes() {
    if (!ctx) return;
    const t = ctx.currentTime;
    musicGain.gain.setTargetAtTime(on("music") ? vol("musicVol") * 0.32 : 0, t, 0.05);
    sfxGain.gain.setTargetAtTime(on("sfx") ? vol("sfxVol") * 0.55 : 0, t, 0.05);
  }

  /* ---------- building blocks ---------- */
  function tone(dest, t, freq, dur, type, gain, opts) {
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.type = type; o.frequency.setValueAtTime(freq, t);
    if (opts && opts.to) o.frequency.exponentialRampToValueAtTime(opts.to, t + dur);
    const a = (opts && opts.attack) || 0.01;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(gain, t + a);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g); g.connect(dest);
    o.start(t); o.stop(t + dur + 0.05);
    stats.notes++;
  }
  let noiseBuf = null;
  function noise(dest, t, dur, gain, freq, q) {
    if (!noiseBuf) {
      noiseBuf = ctx.createBuffer(1, ctx.sampleRate * 0.5, ctx.sampleRate);
      const d = noiseBuf.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    }
    const src = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
    src.buffer = noiseBuf; f.type = "highpass"; f.frequency.value = freq; f.Q.value = q || 0.7;
    g.gain.setValueAtTime(gain, t); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    src.connect(f); f.connect(g); g.connect(dest);
    src.start(t); src.stop(t + dur + 0.02);
    stats.notes++;
  }
  function kick(dest, t) { tone(dest, t, 140, 0.16, "sine", 0.9, { to: 42, attack: 0.002 }); }

  /* ---------- the tracks: one bar (16 sixteenth-notes) at a time ---------- */
  const CHORDS = [[60, 64, 67], [55, 59, 62], [57, 60, 64], [53, 57, 60]];     // C G Am F
  const ROOTS = [36, 43, 33, 41];
  const BRIGHT = [[60, 64, 67], [65, 69, 72], [67, 71, 74], [60, 64, 67]];      // C F G C
  const BRIGHT_ROOTS = [36, 41, 43, 36];
  const PENTA = [72, 74, 76, 79, 81, 84];
  const pick = (bar, i) => PENTA[(bar * 7 + i * 5 + (bar & 1 ? 2 : 0)) % PENTA.length];

  const TRACKS = {
    lobby: { bpm: 92, bar(bar, t0, sd, cur) {
      const d = cur.gain, ch = CHORDS[bar];
      ch.forEach((m) => tone(d, t0, mtof(m), sd * 15, "triangle", 0.10, { attack: 0.3 }));
      tone(d, t0, mtof(ROOTS[bar] + 12), sd * 7, "sine", 0.22);
      tone(d, t0 + sd * 8, mtof(ROOTS[bar] + 19), sd * 7, "sine", 0.14);
      [0, 6, 10].forEach((s, i) => tone(d, t0 + s * sd, mtof(pick(bar, i)), sd * 3.5, "triangle", 0.16));
      [4, 12].forEach((s) => noise(d, t0 + s * sd, 0.05, 0.05, 7000));
    } },
    play: { bpm: 124, bar(bar, t0, sd, cur) {
      const d = cur.gain, ch = CHORDS[bar];
      [0, 4, 8, 12].forEach((s) => kick(d, t0 + s * sd));
      [4, 12].forEach((s) => noise(d, t0 + s * sd, 0.12, 0.16, 1800));
      for (let s = 2; s < 16; s += 4) noise(d, t0 + s * sd, 0.04, 0.07, 8000);
      [0, 3, 6, 8, 11, 14].forEach((s) => tone(d, t0 + s * sd, mtof(ROOTS[bar]), sd * 1.8, "sawtooth", 0.2));
      const order = [0, 1, 2, 1];
      for (let s = 0; s < 16; s++) {
        tone(d, t0 + s * sd, mtof(ch[order[s % 4] % 3] + 12), sd * 1.4, "triangle", 0.16);
      }
      if (bar === 3) [12, 13, 14, 15].forEach((s, i) => tone(d, t0 + s * sd, mtof(72 + i * 2), sd, "square", 0.05));
    } },
    board: { bpm: 108, bar(bar, t0, sd, cur) {
      const d = cur.gain, ch = BRIGHT[bar];
      [0, 8].forEach((s) => kick(d, t0 + s * sd));
      [4, 12].forEach((s) => noise(d, t0 + s * sd, 0.14, 0.15, 1600));
      for (let s = 0; s < 16; s += 2) noise(d, t0 + s * sd, 0.04, 0.06, 8500);
      tone(d, t0, mtof(BRIGHT_ROOTS[bar]), sd * 7, "sawtooth", 0.2);
      tone(d, t0 + 8 * sd, mtof(BRIGHT_ROOTS[bar]), sd * 7, "sawtooth", 0.18);
      [0, 6, 10].forEach((s) => ch.forEach((m) => tone(d, t0 + s * sd, mtof(m + 12), sd * 3, "sawtooth", 0.05)));
      const lead = [[0, 0], [2, 1], [4, 2], [6, 1], [8, 2], [10, 1], [12, 0], [14, 1]];
      lead.forEach(([s, i]) => tone(d, t0 + s * sd, mtof(ch[i] + 24), sd * 1.6, "square", 0.07));
    } },
  };
  TRACKS.podium = TRACKS.board;

  function pump(cur) {
    if (!ctx || current !== cur) return;
    const spb = 60 / cur.def.bpm / 4;
    while (cur.t < ctx.currentTime + 0.4) {
      cur.def.bar(cur.bar % 4, cur.t, spb, cur);
      cur.t += 16 * spb;
      cur.bar++;
    }
  }

  function stopTrack(fade) {
    if (!current) return;
    const cur = current;
    current = null; stats.track = null;
    clearInterval(cur.timer);
    try { cur.gain.gain.setTargetAtTime(0, ctx.currentTime, (fade || 0.25) / 3); } catch (_) { /* ctx closed */ }
    setTimeout(() => { try { cur.gain.disconnect(); } catch (_) { /* already gone */ } }, ((fade || 0.25) + 0.6) * 1000);
  }

  function startTrack(name) {
    const c = ensure();
    if (!c || c.state !== "running" || !TRACKS[name] || !on("music") || vol("musicVol") === 0) return;
    stopTrack(0.3);
    const gain = c.createGain();
    gain.gain.value = 1;
    gain.connect(musicGain);
    current = { name, def: TRACKS[name], t: c.currentTime + 0.08, bar: 0, gain, timer: null };
    current.timer = setInterval(() => pump(current), 60);
    stats.track = name; stats.starts++;
    pump(current);
  }

  /* ---------- sound effects ---------- */
  const SFX = {
    correct: (d, t) => { tone(d, t, mtof(76), 0.12, "triangle", 0.5); tone(d, t + 0.1, mtof(83), 0.28, "triangle", 0.5); },
    wrong: (d, t) => { tone(d, t, 190, 0.32, "sawtooth", 0.35, { to: 85 }); },
    tick: (d, t) => { tone(d, t, 1500, 0.04, "square", 0.25); },
    join: (d, t) => { tone(d, t, mtof(72), 0.1, "triangle", 0.4); tone(d, t + 0.08, mtof(79), 0.18, "triangle", 0.4); },
    reveal: (d, t) => { noise(d, t, 0.35, 0.25, 900, 2); tone(d, t + 0.05, mtof(67), 0.3, "triangle", 0.3, { to: mtof(79) }); },
    start: (d, t) => { [60, 64, 67, 72].forEach((m, i) => tone(d, t + i * 0.09, mtof(m), 0.2, "square", 0.22)); },
    fanfare: (d, t) => {
      [[60, 0], [60, 0.14], [60, 0.28], [64, 0.42], [67, 0.7], [72, 0.98]].forEach(([m, dt], i) => {
        tone(d, t + dt, mtof(m), i > 3 ? 0.55 : 0.2, "sawtooth", 0.28);
        tone(d, t + dt, mtof(m + 12), i > 3 ? 0.55 : 0.2, "square", 0.12);
      });
    },
  };

  /* ---------- public ---------- */
  function status() {
    return { supported: !!AC, running: !!ctx && ctx.state === "running", wantTrack,
             musicOn: on("music"), sfxOn: on("sfx"),
             needsGesture: !!AC && (on("music") || on("sfx")) && !(ctx && ctx.state === "running") };
  }

  async function unlock() {
    const c = ensure();
    if (!c) return false;
    if (c.state === "suspended") { try { await c.resume(); } catch (_) { /* needs a real gesture */ } }
    unlocked = c.state === "running";
    volumes();
    if (unlocked && wantTrack) startTrack(wantTrack);
    emit();
    return unlocked;
  }

  function music(name) {
    wantTrack = name || null;
    if (!name) { stopTrack(0.4); return; }
    if (current && current.name === name) return;
    if (ctx && ctx.state === "running") startTrack(name);
  }

  function sfx(name) {
    if (!ctx || ctx.state !== "running" || !on("sfx") || !SFX[name]) return;
    SFX[name](sfxGain, ctx.currentTime + 0.02);
    stats.sfx++;
  }

  // browsers only start audio after a click, tap or key press
  const gestures = ["pointerdown", "keydown", "touchend", "click"];
  function onGesture() {
    if (!(on("music") || on("sfx"))) return;
    unlock().then((ok) => { if (ok) gestures.forEach((g) => document.removeEventListener(g, onGesture, true)); });
  }
  gestures.forEach((g) => document.addEventListener(g, onGesture, true));

  document.addEventListener("visibilitychange", () => {
    if (!ctx) return;
    if (document.hidden) ctx.suspend().catch(() => {});
    else if (unlocked) ctx.resume().then(emit).catch(() => {});
  });

  function bindSettings() {
    if (!S()) return;
    S().onChange((name) => {
      volumes();
      if (name === "music" || name === "reset") {
        if (on("music") && wantTrack && ctx && ctx.state === "running") startTrack(wantTrack);
        else if (!on("music")) stopTrack(0.2);
      }
      if (name === "musicVol" && vol("musicVol") > 0 && on("music") && wantTrack && !current
          && ctx && ctx.state === "running") startTrack(wantTrack);
      emit();
    });
  }
  bindSettings();

  window.QIaudio = { music, sfx, unlock, status, stats, onChange: (f) => listeners.push(f) };
})();
