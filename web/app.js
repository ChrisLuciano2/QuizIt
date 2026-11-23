// Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"use strict";

const $ = (s) => document.querySelector(s);
const state = { user: null, outfits: {}, cost: 500, mode: "login" };

/* ---------- small helpers ---------- */
function store(key, value) {
  try {
    if (value === undefined) return localStorage.getItem(key);
    localStorage.setItem(key, value);
  } catch (_) { /* storage blocked: settings just won't persist */ }
  return null;
}

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

function el(tag, attrs = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  node.append(...kids);
  return node;
}

let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2800);
}

/* ---------- avatar (SVG built from the outfit catalog) ---------- */
function avatar(outfitId, cls = "") {
  return drawAvatar(outfitId, state.outfits, cls);
}

/* ---------- account area ---------- */
function renderAccount() {
  const box = $("#account");
  box.replaceChildren();
  const u = state.user;
  if (!u) {
    box.append(el("button", { class: "btn primary", type: "button", onclick: () => openAuth("login") }, "Log in"));
  } else {
    box.append(el("div", { class: "chip" },
      avatar(u.outfit),
      el("div", { class: "who" }, el("b", {}, u.name),
        el("span", {}, `${u.points.toLocaleString()} pts`)),
      el("button", { type: "button", onclick: logout }, "Log out")));
  }
  $("#admin-btn").hidden = !(u && u.role === "admin");
  const staff = !!(u && (u.role === "teacher" || u.role === "admin"));
  ["#dash-btn", "#quiz-btn", "#bank-btn", "#scores-btn"].forEach((id) => { $(id).hidden = !staff; });
  const roll = $("#roll-line");
  if (u) {
    const need = state.cost - u.points;
    roll.textContent = need > 0
      ? `Outfit rolls cost ${state.cost}. You need ${need} more points.`
      : `You can afford an outfit roll (${state.cost} points).`;
  } else {
    roll.textContent = `Log in to bank points. Outfit rolls cost ${state.cost}.`;
  }
}

async function logout() {
  await api("/api/logout", {});
  state.user = null;
  renderAccount();
  loadBoard();
}

/* ---------- login / register dialog ---------- */
function openAuth(mode) {
  setMode(mode);
  $("#a-error").textContent = "";
  $("#auth-form").reset();
  $("#auth-dialog").showModal();
  $("#a-name").focus();
}

function setMode(mode) {
  state.mode = mode;
  const reg = mode === "register";
  $("#tab-login").setAttribute("aria-selected", String(!reg));
  $("#tab-register").setAttribute("aria-selected", String(reg));
  $("#auth-title").textContent = reg ? "Create account" : "Log in";
  $("#a-submit").textContent = reg ? "Create account" : "Log in";
  $("#a-pass").autocomplete = reg ? "new-password" : "current-password";
  $("#a-hint").hidden = !reg;
}

$("#tab-login").addEventListener("click", () => setMode("login"));
$("#tab-register").addEventListener("click", () => setMode("register"));

$("#auth-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = $("#a-submit");
  btn.disabled = true;
  $("#a-error").textContent = "";
  try {
    const path = state.mode === "register" ? "/api/register" : "/api/login";
    const { user } = await api(path, { name: $("#a-name").value.trim(), password: $("#a-pass").value });
    state.user = user;
    $("#auth-dialog").close();
    renderAccount();
    loadBoard();
    toast(`Welcome, ${user.name}!`);
  } catch (err) {
    $("#a-error").textContent = err.message;
  } finally {
    btn.disabled = false;
  }
});

/* ---------- leaderboard ---------- */
async function loadBoard() {
  const list = $("#lb-rows");
  try {
    const { rows } = await api("/api/leaderboard");
    list.replaceChildren();
    if (!rows.length) {
      list.append(el("li", { class: "empty" }, "No scores yet. Play a game to take first place."));
    }
    for (const r of rows.slice(0, 8)) {
      const me = state.user && state.user.name.toLowerCase() === r.name.toLowerCase();
      list.append(el("li", { class: me ? "me" : "" },
        el("span", { class: "rk" }, String(r.rank)),
        avatar(r.outfit, "sm"),
        el("span", { class: "nm" }, me ? `${r.name} (you)` : r.name),
        el("span", { class: "pt" }, r.points.toLocaleString())));
    }
    $("#lb-status").textContent = "Updated just now";
  } catch (_) {
    $("#lb-status").textContent = "Offline";
    list.replaceChildren(el("li", { class: "empty" }, "Can't reach the server. Retrying."));
  }
}

/* ---------- join / create / admin ---------- */
$("#join-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = $("#code");
  const code = input.value.trim().toUpperCase();
  const ok = /^[A-Z0-9]{6}$/.test(code);
  input.setAttribute("aria-invalid", String(!ok));
  if (!ok) {
    $("#code-hint").textContent = "Codes are exactly 6 letters or numbers.";
    input.focus();
    return;
  }
  $("#code-hint").textContent = "Ask your host for the 6-character code.";
  location.href = `join.html?code=${encodeURIComponent(code)}`;
});

document.querySelectorAll("[data-go]").forEach((b) => {
  if (b.dataset.go === "host") return;              // real link, not a placeholder
  b.addEventListener("click", () => toast("That screen is coming in the next build."));
});

/* ---------- how to play ---------- */
async function loadHow() {
  try {
    const p = await api("/api/powerups");
    const names = { fifty_fifty: ["50/50", "Removes wrong answers, keeps one"],
      time_freeze: ["Time freeze", "+5 seconds for you"],
      double_points: ["Double points", "Your next right answer scores twice"] };
    const table = $("#price-table");
    table.replaceChildren(el("tr", {}, el("th", {}, "Power-up"), el("th", {}, "Trailing"), el("th", {}, "Leading")));
    const round10 = (n) => Math.floor(n / 10 + 0.5) * 10;
    for (const [k, base] of Object.entries(p.base)) {
      table.append(el("tr", {},
        el("td", {}, `${names[k][0]}: ${names[k][1]}`),
        el("td", {}, String(round10(base * p.min_mult))),
        el("td", {}, String(round10(base * p.max_mult)))));
    }
    $("#price-note").textContent = "Prices scale with rank: the leader pays the most, last place the least. Buying costs points, so it can cost you your lead.";
  } catch (_) { /* the dialog still explains the rules without the table */ }
}
$("#how-btn").addEventListener("click", () => $("#how-dialog").showModal());

/* ---------- display settings: the shared Settings panel (settings.js) owns these ---------- */
function syncQuickButtons() {
  $("#contrast").setAttribute("aria-pressed", String(QISettings.get("contrast") === "high"));
}
$("#text-up").addEventListener("click", () => QISettings.set("scale", Math.min(175, QISettings.get("scale") + 12.5)));
$("#text-down").addEventListener("click", () => QISettings.set("scale", Math.max(87.5, QISettings.get("scale") - 12.5)));
$("#contrast").addEventListener("click", () =>
  QISettings.set("contrast", QISettings.get("contrast") === "high" ? "normal" : "high"));
QISettings.onChange(syncQuickButtons);

/* ---------- boot ---------- */
(async function init() {
  syncQuickButtons();
  try {
    const [o, me] = await Promise.all([api("/api/outfits"), api("/api/me")]);
    state.outfits = o.outfits;
    state.cost = o.cost;
    state.user = me.user;
  } catch (_) { /* server unreachable: page still renders logged-out */ }
  renderAccount();
  loadBoard();
  loadHow();
  setInterval(loadBoard, 30000);
})();
