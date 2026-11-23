// Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"use strict";
/* Pieces the host screen, the player screen and the saved-scores page all draw:
 * answer cards, the podium, awards and the leaderboard. Built from DOM nodes; text
 * from the server is only ever set with textContent. Needs avatar.js. */
(function () {
  const SHAPES = [
    '<path d="M12 3l10 17H2z"/>',                       // triangle
    '<path d="M12 2l10 10-10 10L2 12z"/>',              // diamond
    '<circle cx="12" cy="12" r="10"/>',                 // circle
    '<rect x="3" y="3" width="18" height="18" rx="2"/>' // square
  ];
  const LETTERS = ["A", "B", "C", "D"];
  const TITLES = { mvp: "MVP", sharpshooter: "Sharpshooter", speedster: "Speedster", streak: "Streak master" };
  const WHAT = { mvp: "Top score", sharpshooter: "Most accurate", speedster: "Quickest",
                 streak: "Longest streak" };

  function h(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "class") n.className = v; else if (k === "text") n.textContent = v; else n.setAttribute(k, v);
    }
    kids.forEach((c) => n.append(c));
    return n;
  }

  function badge(i) {
    const b = h("span", { class: "badge", "aria-hidden": "true" }, document.createTextNode(LETTERS[i] || "?"));
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.innerHTML = SHAPES[i] || "";      // fixed shapes from this file, never server data
    b.append(svg);
    return b;
  }

  /** One answer. `tag` is "button" (players tap it) or "div" (the host screen shows it). */
  function choiceCard(i, text, tag) {
    const c = h(tag || "div", { class: "choice-card", "data-i": String(i) });
    if (tag === "button") c.type = "button";
    c.append(badge(i), h("span", { class: "txt", text }), h("span", { class: "mark", "aria-hidden": "true" }));
    return c;
  }

  const ordinal = (n) => {
    const v = n % 100;
    if (v >= 11 && v <= 13) return n + "th";
    return n + (["th", "st", "nd", "rd"][n % 10] || "th");
  };

  /** Top three on steps. rows are ranked results; ties just keep their order. */
  function podium(box, rows, outfits) {
    box.replaceChildren();
    const top = rows.slice(0, 3);
    if (!top.length) return;
    const wrap = h("div", { class: "podium3", role: "list", "aria-label": "Podium" });
    top.forEach((r, i) => {
      const slot = h("div", { class: `slot p${i + 1}`, role: "listitem" });
      slot.append(drawAvatar(r.outfit, outfits),
        h("span", { class: "who", text: r.name }),
        h("span", { class: "pts", text: r.score.toLocaleString() }),
        h("div", { class: "step", text: String(r.rank) }));
      slot.setAttribute("aria-label", `${ordinal(r.rank)} place: ${r.name}, ${r.score} points`);
      wrap.append(slot);
    });
    box.append(wrap);
  }

  /** Award cards. `mine` highlights the viewer's own awards. */
  function awards(box, list, mine) {
    box.replaceChildren();
    if (!list || !list.length) return;
    const wrap = h("div", { class: "awards" });
    list.forEach((a) => {
      const card = h("div", { class: "award" + (mine && a.name === mine ? " mine" : "") });
      card.append(h("div", { class: "t", text: a.title || TITLES[a.key] || a.key }),
        h("div", { class: "an", text: a.name }),
        h("div", { class: "d", text: `${WHAT[a.key] || ""}: ${a.detail}` }));
      wrap.append(card);
    });
    box.append(wrap);
  }

  /** Compact ranked list (top N). rows: {rank,name,outfit,score,delta?} */
  function board(box, rows, outfits, opts) {
    opts = opts || {};
    box.replaceChildren();
    const ul = h("ul", { class: "mini-board" });
    rows.slice(0, opts.limit || rows.length).forEach((r) => {
      const li = h("li", opts.me && r.name === opts.me ? { class: "me" } : {});
      li.append(h("span", { class: "rk", text: String(r.rank) }), drawAvatar(r.outfit, outfits, "sm"),
        h("span", { class: "nm", text: r.name }), h("span", { class: "pt", text: r.score.toLocaleString() }));
      const mv = h("span", { class: "mv" });
      if (typeof r.delta === "number" && r.delta !== 0) {
        mv.classList.add(r.delta > 0 ? "up" : "down");
        mv.textContent = (r.delta > 0 ? "▲ " : "▼ ") + Math.abs(r.delta);
        mv.setAttribute("aria-label", r.delta > 0 ? `up ${r.delta}` : `down ${-r.delta}`);
      }
      li.append(mv);
      ul.append(li);
    });
    box.append(ul);
  }

  /** Full results table with accuracy and streak. */
  function resultsTable(box, rows, me) {
    box.replaceChildren();
    const t = h("table", { class: "data-table stack" });
    t.append(h("caption", { class: "sr-only", text: "Final results" }));
    const head = h("tr", {});
    ["Rank", "Player", "Score", "Correct", "Best streak"].forEach((c) => head.append(h("th", { scope: "col", text: c })));
    t.append(h("thead", {}, head));
    const tb = h("tbody", {});
    rows.forEach((r) => {
      const tr = h("tr", me && r.name === me ? { style: "outline:3px solid var(--accent)" } : {});
      tr.append(h("th", { scope: "row", text: r.name }),
        h("td", { "data-label": "Score", text: r.score.toLocaleString() }),
        h("td", { "data-label": "Correct", text: r.answered ? `${r.correct}/${r.answered}` : "0" }),
        h("td", { "data-label": "Best streak", text: String(r.best_streak) }));
      tr.insertBefore(h("td", { "data-label": "Rank", text: String(r.rank) }), tr.firstChild);
      tb.append(tr);
    });
    t.append(tb);
    box.append(h("div", { class: "table-wrap" }, t));
  }

  window.QIui = { h, badge, choiceCard, podium, awards, board, resultsTable, ordinal, TITLES, WHAT };
})();
