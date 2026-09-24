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
  const o = state.outfits[outfitId] || { shirt: "#522498", hat: null };
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 40 40");
  svg.setAttribute("class", `avatar ${cls}`);
  svg.setAttribute("aria-hidden", "true");
  const hats = {
    cap: '<path d="M10 14a10 8 0 0 1 20 0z" fill="#522498" stroke="#fff" stroke-width="1"/><rect x="18" y="13" width="17" height="3" rx="1.5" fill="#522498" stroke="#fff" stroke-width="1"/>',
    grad: '<path d="M4 11l16-6 16 6-16 6z" fill="#111" stroke="#fff" stroke-width="1"/><path d="M12 15v4c0 2 16 2 16 0v-4" fill="#111" stroke="#fff" stroke-width="1"/>',
    crown: '<path d="M10 15l2-9 5 5 3-7 3 7 5-5 2 9z" fill="#f5c542" stroke="#8a6a00" stroke-width="1"/>',
  };
  svg.innerHTML =
    `<path d="M4 40c0-9 7-13 16-13s16 4 16 13z" fill="${o.shirt}" stroke="#fff" stroke-width="1"/>` +
    '<circle cx="20" cy="17" r="8" fill="#f1c9a5"/>' +
    '<circle cx="17" cy="17" r="1.2" fill="#111"/><circle cx="23" cy="17" r="1.2" fill="#111"/>' +
    '<path d="M16.5 21c2 2 5 2 7 0" stroke="#111" stroke-width="1.2" fill="none" stroke-linecap="round"/>' +
    (o.hat ? hats[o.hat] : "");
  return svg;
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
  toast(`Lobby screen isn't built yet. Code ${code} noted.`);
});

document.querySelectorAll("[data-go]").forEach((b) =>
  b.addEventListener("click", () => toast("That screen is coming in the next build.")));

/* ---------- how to play ---------- */
async function loadHow() {
  try {
    const p = await api("/api/powerups");
    const names = { fifty_fifty: ["50/50", "Removes two wrong answers"],
      time_freeze: ["Time freeze", "+5 seconds on the timer"],
      double_points: ["Double points", "2x on your next correct answer"] };
    const table = $("#price-table");
    table.replaceChildren(el("tr", {}, el("th", {}, "Power-up"), el("th", {}, "Trailing"), el("th", {}, "Leading")));
    const round10 = (n) => Math.floor(n / 10 + 0.5) * 10;
    for (const [k, base] of Object.entries(p.base)) {
      table.append(el("tr", {},
        el("td", {}, `${names[k][0]}: ${names[k][1]}`),
        el("td", {}, String(round10(base * p.min_mult))),
        el("td", {}, String(round10(base * p.max_mult)))));
    }
    $("#price-note").textContent = "Prices scale with rank: the leader pays the most, last place the least.";
  } catch (_) { /* dialog still explains the rules without the table */ }
}
$("#how-btn").addEventListener("click", () => $("#how-dialog").showModal());

/* ---------- display settings ---------- */
let scale = Number(store("qi-scale")) || 100;
function applyDisplay() {
  document.documentElement.style.fontSize = scale + "%";
  const hi = store("qi-contrast") === "high";
  document.documentElement.dataset.contrast = hi ? "high" : "";
  $("#contrast").setAttribute("aria-pressed", String(hi));
}
$("#text-up").addEventListener("click", () => { scale = Math.min(150, scale + 12.5); store("qi-scale", scale); applyDisplay(); });
$("#text-down").addEventListener("click", () => { scale = Math.max(87.5, scale - 12.5); store("qi-scale", scale); applyDisplay(); });
$("#contrast").addEventListener("click", () => {
  store("qi-contrast", store("qi-contrast") === "high" ? "normal" : "high");
  applyDisplay();
});

/* ---------- boot ---------- */
(async function init() {
  applyDisplay();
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
