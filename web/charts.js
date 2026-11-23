// Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
/* Dependency-free inline SVG charts for the class dashboard.
 *
 * Every chart is built from real DOM nodes (no innerHTML with data), carries
 * direct value labels, never uses colour as the only signal (each state also has
 * words), and ships with a "View as table" toggle that shows the same numbers.
 * Colours come from the CSS variables in style.css so high-contrast mode works.
 *
 * Geometry is computed when a chart is drawn: the viewBox matches the space on
 * screen (so a phone gets 14px text, not a shrunken 640px drawing) and sizes
 * follow the page's text-size setting. Call the draw functions again to re-fit.
 */
"use strict";
(function () {
  const NS = "http://www.w3.org/2000/svg";

  function metrics() {
    const root = document.documentElement;
    const k = (parseFloat(getComputedStyle(root).fontSize) || 16) / 16;   // text-size scale
    const avail = root.clientWidth - 64;                                  // page + panel padding
    return { k, W: Math.round(Math.max(280, Math.min(720, avail))) };
  }

  function s(tag, attrs, text) {
    const n = document.createElementNS(NS, tag);
    for (const [key, v] of Object.entries(attrs || {})) n.setAttribute(key, v);
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function h(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [key, v] of Object.entries(attrs || {})) {
      if (key === "class") n.className = v; else n.setAttribute(key, v);
    }
    kids.forEach((c) => n.append(c));
    return n;
  }
  const pct = (x) => (x === null || x === undefined ? "n/a" : Math.round(x * 100) + "%");

  /* Wrap a label onto at most two lines of `max` characters. */
  function wrap(text, max) {
    if (text.length <= max) return [text];
    const words = text.split(" ");
    let first = "";
    while (words.length && (first + " " + words[0]).trim().length <= max) {
      first = (first + " " + words.shift()).trim();
    }
    if (!first) { first = text.slice(0, max); words.splice(0, words.length, text.slice(max)); }
    let rest = words.join(" ");
    if (rest.length > max) rest = rest.slice(0, max - 1) + "…";
    return rest ? [first, rest] : [first];
  }

  /* A figure: caption, the chart, and a table the toggle swaps in. */
  function figure(title, chartNode, tableNode, summary) {
    const id = "fig" + Math.random().toString(36).slice(2, 8);
    const btn = h("button", { type: "button", class: "btn ghost chart-toggle",
                              "aria-pressed": "false", "aria-controls": id }, "View as table");
    const body = h("div", { id }, chartNode);
    chartNode.setAttribute("role", "img");
    chartNode.setAttribute("aria-label", summary || title);
    let asTable = false;
    btn.addEventListener("click", () => {
      asTable = !asTable;
      body.replaceChildren(asTable ? tableNode : chartNode);
      btn.textContent = asTable ? "View as chart" : "View as table";
      btn.setAttribute("aria-pressed", String(asTable));
    });
    return h("figure", { class: "chart-fig" },
      h("div", { class: "chart-head" }, h("figcaption", {}, title), btn), body);
  }

  function table(caption, cols, rows) {
    const t = h("table", { class: "data-table stack" });
    t.append(h("caption", { class: "sr-only" }, caption));
    const head = h("tr", {});
    cols.forEach((c) => head.append(h("th", { scope: "col" }, c)));
    t.append(h("thead", {}, head));
    const tb = h("tbody", {});
    rows.forEach((r) => {
      const tr = h("tr", {});
      r.forEach((c, i) => tr.append(h(i === 0 ? "th" : "td",
        i === 0 ? { scope: "row" } : { "data-label": cols[i] }, String(c))));
      tb.append(tr);
    });
    t.append(tb);
    return h("div", { class: "table-wrap" }, t);
  }

  /* Horizontal bars, one row per item: label, value text, bar, note, flag.
   * item: {label, value 0..1|null, valueText, note, kind, flag, onSelect, selected, emph}
   * kind: "miss" | "ok" | "none"  (none = not enough data, an empty dashed track) */
  function barList(items) {
    const { k, W } = metrics();
    const fs = { lbl: 14 * k, note: 12.5 * k };
    const narrow = W < 520;
    const lineH = 17 * k;
    const charW = 7.4 * k;
    let y = 6;
    const parts = [];
    items.forEach((it) => {
      const valW = it.valueText.length * 8.2 * k + 16;
      const maxChars = Math.max(10, Math.floor((W - 20 - valW) / charW));
      const lines = wrap(it.label, narrow ? maxChars : Math.max(maxChars, 40));
      const trackH = 18 * k;
      const hasNote = Boolean(it.note);
      const flagBelow = it.flag && (narrow || it.flag.length * 7 * k + (it.note || "").length * 6.4 * k > W - 30);
      const rowH = 8 * k + lines.length * lineH + 6 * k + trackH
        + (hasNote ? lineH : 0) + (flagBelow ? lineH : 0) + 8 * k;
      parts.push({ it, y, rowH, lines, trackH, flagBelow });
      y += rowH + 4;
    });
    const svg = s("svg", { viewBox: `0 0 ${W} ${Math.ceil(y + 2)}`, width: "100%",
                           class: "chart", preserveAspectRatio: "xMinYMin meet" });
    parts.forEach(({ it, y: y0, rowH, lines, trackH, flagBelow }) => {
      const g = s("g", { class: "bar-row" + (it.selected ? " selected" : "") });
      if (it.onSelect) {
        g.setAttribute("tabindex", "0");
        g.setAttribute("role", "button");
        g.setAttribute("aria-label", `${it.label}. ${it.valueText}. ${it.note || ""} Show details.`);
        g.addEventListener("click", () => it.onSelect());
        g.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") { e.preventDefault(); it.onSelect(); }
        });
      }
      g.append(s("rect", { x: 0, y: y0, width: W, height: rowH, rx: 8, class: "row-bg" }));
      g.append(s("title", {}, it.label));
      let ly = y0 + 8 * k + 13 * k;
      lines.forEach((ln, i) => {
        g.append(s("text", { x: 10, y: ly, class: "lbl", "font-size": fs.lbl }, ln));
        if (i === 0) g.append(s("text", { x: W - 10, y: ly, class: "val", "text-anchor": "end",
                                          "font-size": fs.lbl }, it.valueText));
        ly += lineH;
      });
      const ty = y0 + 8 * k + lines.length * lineH + 4 * k;
      const tx = 10, tw = W - 20;
      g.append(s("rect", { x: tx, y: ty, width: tw, height: trackH, rx: 4,
                           class: "track" + (it.kind === "none" ? " dashed" : "") }));
      if (it.kind !== "none" && it.value !== null) {
        const w = Math.max(it.value > 0 ? 3 : 0, Math.round(tw * it.value));
        g.append(s("rect", { x: tx, y: ty, width: w, height: trackH, rx: 4,
                             class: "fill-" + it.kind + (it.emph ? " emph" : "") }));
      }
      let ny = ty + trackH + 4 * k + 12 * k;
      if (it.note) {
        g.append(s("text", { x: 10, y: ny, class: "note", "font-size": fs.note }, it.note));
        if (it.flag && !flagBelow) g.append(s("text", { x: W - 10, y: ny, class: "flag",
          "text-anchor": "end", "font-size": fs.note }, it.flag));
        ny += lineH;
      }
      if (it.flag && (flagBelow || !it.note)) {
        g.append(s("text", { x: 10, y: ny, class: "flag", "font-size": fs.note }, it.flag));
      }
      svg.append(g);
    });
    return svg;
  }

  /* Line chart of values 0..1 over ordered points. Direct value label on each point. */
  function lineChart(points) {
    const { k, W } = metrics();
    const H = Math.round(300 * k), L = 46 * k, R = 14, T = 26 * k, B = 56 * k;
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", width: "100%",
                           preserveAspectRatio: "xMinYMin meet" });
    const iw = W - L - R, ih = H - T - B;
    const y = (v) => T + ih * (1 - v);
    const fs = 12.5 * k;
    [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
      svg.append(s("line", { x1: L, x2: W - R, y1: y(v), y2: y(v),
                             class: v === 0.5 ? "grid half" : "grid" }));
      svg.append(s("text", { x: L - 6, y: y(v) + 4, class: "axis", "text-anchor": "end",
                             "font-size": fs }, Math.round(v * 100) + "%"));
    });
    svg.append(s("text", { x: L + 6, y: y(0.5) - 6, class: "axis", "font-size": fs }, "50% line"));
    const n = points.length;
    const x = (i) => L + (n === 1 ? iw / 2 : (iw * i) / (n - 1));
    const room = Math.max(2, Math.floor(iw / (46 * k)));       // labels that fit across
    const step = Math.max(1, Math.ceil(n / room));
    let d = "";
    points.forEach((p, i) => { d += (i ? "L" : "M") + x(i) + " " + y(p.y) + " "; });
    if (n > 1) svg.append(s("path", { d: d.trim(), class: "line" }));
    points.forEach((p, i) => {
      svg.append(s("circle", { cx: x(i), cy: y(p.y), r: 5.5, class: "pt" }));
      const show = i === n - 1 || (i % step === 0 && n - 1 - i >= step);
      if (show) {
        svg.append(s("text", { x: x(i), y: y(p.y) - 11, class: "ptlbl", "text-anchor": "middle",
                               "font-size": 13 * k }, pct(p.y)));
        svg.append(s("text", { x: x(i), y: H - 34 * k, class: "axis", "text-anchor": "middle",
                               "font-size": fs }, p.x));
        if (p.sub) svg.append(s("text", { x: x(i), y: H - 16 * k, class: "axis",
                                          "text-anchor": "middle", "font-size": fs }, p.sub));
      }
    });
    return svg;
  }

  /* Tiny line for a student's accuracy per game. */
  function sparkline(values, label) {
    const w = 120, hgt = 36;
    const svg = s("svg", { viewBox: `0 0 ${w} ${hgt}`, width: w, height: hgt,
                           class: "spark", role: "img", "aria-label": label });
    const n = values.length;
    if (n < 2) return svg;
    const x = (i) => 4 + ((w - 8) * i) / (n - 1);
    const y = (v) => 4 + (hgt - 8) * (1 - v);
    svg.append(s("path", { d: values.map((v, i) => (i ? "L" : "M") + x(i) + " " + y(v)).join(" "),
                           class: "line" }));
    svg.append(s("circle", { cx: x(n - 1), cy: y(values[n - 1]), r: 3.5, class: "pt" }));
    return svg;
  }

  window.QIcharts = { figure, table, barList, lineChart, sparkline, pct };
})();
