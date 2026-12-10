"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const fmt = (n) => (Number(n) || 0).toLocaleString("en-US");
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
function ago(t) {
  const s = Math.max(0, (Date.now() - t) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return Math.floor(s / 60) + " min ago";
  if (s < 86400) return Math.floor(s / 3600) + " h ago";
  if (s < 7 * 86400) return Math.floor(s / 86400) + " d ago";
  return new Date(t).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
const clock = (t) => new Date(t).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
const newerVersion = (a, b) => { const x = String(a).split(".").map(Number), y = String(b).split(".").map(Number); for (let i = 0; i < 4; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); return false; };
const kb = (b) => (b >= 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round((b || 0) / 1024)) + " KB");

let state = null, online = null, dbInfo = null, dismissedUpdate = "";
const TITLES = { dashboard: "Dashboard", uploads: "My uploads", database: "Database", chat: "Chat", settings: "Settings", dev: "Dev portal" };

// ------------------------------------------------------------------ navigation
function go(page) {
  $$("#nav button[data-page]").forEach((b) => b.classList.toggle("on", b.dataset.page === page));
  $$(".page").forEach((p) => { p.hidden = p.id !== "page-" + page; });
  $("#title").textContent = TITLES[page];
  if (page === "database") loadDatabase();
  if (page === "chat") $("#chatLog").scrollTop = 1e9;
  if (page === "dev") openDev();
}
// ------------------------------------------------------------------ dev portal: Ctrl+Alt+Shift+D, nowhere else
let lastPage = "dashboard";
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.altKey && e.shiftKey && (e.code === "KeyD" || String(e.key).toLowerCase() === "d")) {
    e.preventDefault();
    const onDev = !$("#page-dev").hidden;
    if (onDev) go(lastPage); else { lastPage = ($$(".page").find((p) => !p.hidden) || { id: "page-dashboard" }).id.slice(5); go("dev"); }
  }
});
let devRepos = [], devInfo = null;
const devCommits = {};            // repo -> { branch, list, pick }
async function openDev() {
  $("#devMsg").textContent = ""; $("#devMsg").className = "muted";
  devInfo = await window.api.devMe();
  showDev();
  if (devInfo.dev) loadDevRepos();
}
function showDev() {
  const open = !!(devInfo && devInfo.dev);
  $("#devLock").hidden = open; $("#devOpen").hidden = !open;
  if (open) { $("#devWho").textContent = devInfo.dev; $("#devApp").textContent = "ForeverDB Sync " + (devInfo.appVersion || ""); } else setTimeout(() => $("#devName").focus(), 50);
}
$("#devForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#devGo").disabled = true; $("#devMsg").className = "muted"; $("#devMsg").textContent = "Checking ...";
  const r = await window.api.devLogin($("#devName").value, $("#devPass").value);
  $("#devGo").disabled = false; $("#devPass").value = "";
  if (!r.ok) { $("#devMsg").className = "bad"; $("#devMsg").textContent = r.error; return; }
  devInfo = r; showDev(); loadDevRepos();
});
$("#devRefresh").addEventListener("click", () => { for (const k of Object.keys(devCommits)) delete devCommits[k]; loadDevRepos(); });
async function loadDevRepos() {
  $("#devStatus").textContent = "Loading ...";
  const r = await window.api.devRepos();
  devInfo = r;
  if (!r.dev) { showDev(); return; }
  if (!r.ok) { $("#devStatus").textContent = r.error; return; }
  devRepos = r.repos; $("#devStatus").textContent = "";
  for (const repo of devRepos) {
    const inst = r.installed[repo.repo];
    const branch = (r.follow[repo.repo]) || (inst && inst.branch) || repo.branch;
    if (!devCommits[repo.repo] || devCommits[repo.repo].branch !== branch) devCommits[repo.repo] = { branch, list: null };
  }
  renderDev();
  for (const repo of devRepos) if (!repo.error) loadCommits(repo.repo);
}
async function loadCommits(repo) {
  const c = devCommits[repo];
  const r = await window.api.devCommits(repo, c.branch);
  c.list = r.ok ? r.commits : []; c.error = r.ok ? "" : r.error;
  if (!c.pick && c.list.length) c.pick = c.list[0].sha;
  renderDev();
}
const short = (sha) => String(sha || "").slice(0, 7);
const when = (iso) => (iso ? ago(Date.parse(iso)) : "");
function renderDev() {
  const box = $("#devRepos"); box.replaceChildren();
  const installed = (devInfo && devInfo.installed) || {}, follow = (devInfo && devInfo.follow) || {};
  const busy = state && state.dev && state.dev.busy;
  for (const repo of devRepos) {
    const card = el("div", "card repo");
    const head = el("div", "card-head"); const h = el("h2", "", repo.name); head.append(h);
    head.append(el("span", "muted", repo.repo + (repo.private ? " · private" : "")));
    card.append(head);
    if (repo.error) { card.append(el("div", "muted", repo.error)); box.append(card); continue; }
    const inst = installed[repo.repo];
    const st = el("div", "state " + (inst ? "test" : "rel"));
    st.append(el("i", "light"));
    const sd = el("div");
    const relName = repo.repo.split("/")[1], relVer = (devInfo.release || {})[relName] || (devInfo.release || {})[repo.name.replace(/\s+/g, "")];
    if (inst) {
      const tag = el("span", "upd", inst.number ? "Update #" + inst.number : "Test build"); sd.append(tag);
      sd.append(el("b", "", " " + (inst.branch || "commit") + " "), el("code", "", short(inst.sha)), document.createTextNode(" " + (inst.message || "")));
      const latest = c0(repo.repo);
      const behind = latest && latest.number && inst.number && latest.number > inst.number ? " · " + (latest.number - inst.number) + " newer on " + (c0b(repo.repo)) + " (latest #" + latest.number + ")" : latest && latest.sha === inst.sha ? " · latest" : "";
      sd.append(el("div", "muted", (inst.version ? "version " + inst.version + " · " : "") + "installed " + ago(inst.at) + behind + (follow[repo.repo] ? " · follows " + follow[repo.repo] + " - new commits install by themselves" : "")));
    } else sd.append(el("b", "", "Release version" + (relVer ? " " + relVer : "")), el("div", "muted", "whatever CurseForge installed - nothing from the repository"));
    st.append(sd);
    if (inst) { const back = el("button", "btn", "Back to release"); back.disabled = !!busy; back.addEventListener("click", () => devRestore(repo.repo)); st.append(back); }
    card.append(st);
    const c = devCommits[repo.repo] || { branch: repo.branch };
    const ctl = el("div", "row-ctl");
    const sel = el("select", "in"); sel.setAttribute("aria-label", "Branch");
    for (const b of repo.branches || []) { const o = el("option", "", b.name); o.value = b.name; if (b.name === c.branch) o.selected = true; sel.append(o); }
    sel.addEventListener("change", () => { devCommits[repo.repo] = { branch: sel.value, list: null }; renderDev(); loadCommits(repo.repo); });
    const go1 = el("button", "btn primary", "Install selected commit");
    go1.disabled = !!busy || !c.pick;
    go1.addEventListener("click", () => {
      const pick = (c.list || []).find((x) => x.sha === c.pick);
      if (pick) devInstall(repo.repo, c.branch, pick.sha, pick.message, pick.number);
    });
    const fl = el("label", "follow"); const cb = el("input"); cb.type = "checkbox"; cb.className = "sw-in";
    cb.checked = follow[repo.repo] === c.branch;
    cb.addEventListener("change", async () => { devInfo = await window.api.devFollow(repo.repo, cb.checked ? c.branch : ""); renderDev(); });
    fl.append(cb, document.createTextNode("Keep up to date with " + c.branch));
    ctl.append(sel, go1, fl);
    card.append(ctl);
    const list = el("div", "commits");
    if (!c.list) list.append(el("div", "muted", "Loading commits ..."));
    else if (c.error) list.append(el("div", "muted", c.error));
    else for (const cm of c.list) {
      const lab = el("label", inst && inst.sha === cm.sha ? "now" : "");
      const rb = el("input"); rb.type = "radio"; rb.name = "pick-" + repo.repo; rb.checked = c.pick === cm.sha;
      rb.addEventListener("change", () => { c.pick = cm.sha; renderDev(); });
      lab.append(rb, el("span", "num", cm.number ? "#" + cm.number : ""), el("code", "", short(cm.sha)), el("span", "msg", cm.message), el("span", "muted", (inst && inst.sha === cm.sha ? "installed · " : "") + when(cm.at)));
      list.append(lab);
    }
    card.append(list);
    box.append(card);
  }
  if (busy || (state && state.dev && state.dev.message)) $("#devStatus").textContent = state.dev.message || "Working ...";
}
// newest commit loaded for a repo's selected branch (for "3 newer")
const c0 = (repo) => (devCommits[repo] && devCommits[repo].list && devCommits[repo].list[0]) || null;
const c0b = (repo) => (devCommits[repo] && devCommits[repo].branch) || "";
async function devInstall(repo, branch, sha, message, number) {
  $("#devStatus").textContent = "Installing ...";
  const r = await window.api.devInstall(repo, branch, sha, message, number);
  devInfo = r;
  $("#devStatus").textContent = r.ok ? "Installed " + (number ? "update #" + number + " - " : "") + r.done.folders.join(", ") + " - type /reload in game." : r.error;
  renderDev();
}
async function devRestore(repo) {
  const r = await window.api.devRestore(repo);
  devInfo = r;
  $("#devStatus").textContent = r.ok ? (r.done.restored.length ? "Release version back: " + r.done.restored.join(", ") : "")
    + (r.done.removed.length ? " Removed (no release copy was kept - reinstall from CurseForge): " + r.done.removed.join(", ") : "") + " - type /reload in game." : r.error;
  renderDev();
}
$("#nav").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.page) go(b.dataset.page); else if (b.dataset.link) window.api.openLink(b.dataset.link);
});
document.addEventListener("click", (e) => {
  const g = e.target.closest("[data-go]"); if (g) go(g.dataset.go);
  const l = e.target.closest(".page [data-link], .credits [data-link]"); if (l) window.api.openLink(l.dataset.link);
  const w = e.target.closest("[data-win]"); if (w) window.api.window(w.dataset.win);
});

// ------------------------------------------------------------------ state
function what(counts) {
  const labels = (state && state.labels) || {};
  const top = Object.entries(counts || {}).sort((a, b) => b[1] - a[1]).slice(0, 3);
  return top.length ? top.map(([t, n]) => fmt(n) + " " + (labels[t] || t).toLowerCase()).join(", ") : "-";
}
function historyRow(h, wide) {
  const tr = el("tr");
  tr.append(el("td", "", ago(h.at)));
  tr.append(el("td", "", h.ok ? "#" + h.epoch : "-"));
  tr.append(el("td", "num strong", h.ok ? fmt(h.entries) : "-"));
  if (wide) tr.append(el("td", "num", h.ok ? kb(h.bytes) : "-"));
  tr.append(el("td", "", h.ok ? what(h.counts) : ""));
  const td = el("td");
  td.append(el("span", "tag" + (h.ok ? "" : " bad"), h.ok ? (h.entries ? "Sent" : "Nothing new") : h.error || "Failed"));
  tr.append(td);
  return tr;
}
function bars(target, perTable, mine) {
  const labels = (state && state.labels) || {};
  const rows = Object.entries(perTable || {}).sort((a, b) => b[1] - a[1]).slice(0, 8);
  target.replaceChildren();
  if (!rows.length) { target.append(el("div", "empty", "Nothing yet.")); return; }
  const max = rows[0][1] || 1;
  for (const [t, n] of rows) {
    const row = el("div", "bar" + (mine ? " mine" : ""));
    const track = el("div"); const fill = el("i"); fill.style.width = Math.max(2, (n / max) * 100) + "%"; track.append(fill);
    row.append(el("span", "", labels[t] || t), track, el("b", "", fmt(n)));
    target.append(row);
  }
}

function render() {
  if (!state) return;
  const s = state;
  const okHist = s.history.filter((h) => h.ok);
  const waiting = s.batches.filter((b) => !b.sent).reduce((n, b) => n + b.entries, 0);
  const me = online && online.ok ? online.me : null, all = online && online.ok ? online.all : null;

  applyLook();
  // status
  const pill = $("#statusPill");
  pill.className = "pill " + (s.status.syncing ? "busy" : s.status.last ? (s.status.last.ok ? "ok" : "bad") : "");
  $("#statusText").textContent = s.status.syncing ? s.status.message : s.status.last ? s.status.message + " · " + ago(s.status.last.at) : "Ready";
  fitStatus();
  $("#syncBtn").disabled = s.status.syncing;
  $("#syncBtn").textContent = s.status.syncing ? "Syncing ..." : "Sync now";

  // setup notice
  const notice = $("#setupNotice");
  let msg = "";
  if (!s.wowOk) msg = "<b>Choose your game folder.</b> ForeverDB Sync couldn't find WoW: Forever on this PC - pick the _forever_ folder in Settings.";
  else if (!s.collectorInstalled) msg = "<b>The collector addon isn't installed.</b> It comes with the ForeverDB addon - install or update ForeverDB, then play and log out once.";
  else if (!s.serverReady) msg = "<b>The sync server isn't online yet.</b> Your data stays safely on this PC and is sent as soon as it is. Chat and all-players numbers start then too.";
  notice.hidden = !msg; notice.innerHTML = msg;

  // tiles
  const sentLocal = okHist.reduce((n, h) => n + h.entries, 0);
  $("#tEntries").textContent = fmt(me ? Math.max(me.entries, 0) : sentLocal);
  const last = okHist.find((h) => h.entries);
  $("#tEntriesSub").textContent = last ? "+" + fmt(last.entries) + " in your last upload" : "nothing sent yet";
  $("#tSyncs").textContent = fmt(me ? me.syncs : okHist.length);
  $("#tSyncsSub").textContent = "every " + (s.settings.everyMinutes >= 60 ? s.settings.everyMinutes / 60 + " h" : s.settings.everyMinutes + " min") + " and after each logout";
  $("#tShare").textContent = me && all && all.entries ? (me.share * 100).toFixed(me.share < 0.1 ? 1 : 0) + "%" : "-";
  $("#tShareSub").textContent = me && me.rank ? "#" + me.rank + " of " + fmt(all.users) + " collectors" : all ? "send your first batch to get on the board" : "needs the sync server";
  $("#tWaiting").textContent = fmt(waiting);
  $("#tWaitingSub").textContent = waiting ? "goes out at the next sync" : "all caught up";

  // recent uploads + history
  const recent = $("#recentTbl tbody"); recent.replaceChildren(...s.history.slice(0, 5).map((h) => historyRow(h, false)));
  if (!s.history.length) { const tr = el("tr"); const td = el("td", "empty", "No uploads yet - play with the ForeverDB addon, log out, and the first one goes out by itself."); td.colSpan = 5; tr.append(td); recent.append(tr); }
  $("#histTbl tbody").replaceChildren(...s.history.map((h) => historyRow(h, true)));
  $("#histCount").textContent = fmt(okHist.length) + " uploads, " + fmt(sentLocal) + " entries from this PC";

  // batches on this PC
  const bt = $("#batches"); bt.replaceChildren();
  if (!s.batches.length) bt.append(el("div", "empty", s.wowOk ? "The collector hasn't saved anything yet." : "Choose your game folder in Settings."));
  for (const b of s.batches) {
    const box = el("div", "batch");
    box.append(el("b", "", "Batch #" + b.epoch + " · " + fmt(b.entries) + " entries"));
    box.append(el("span", "tag" + (b.sent ? "" : " wait"), b.sent ? "Sent" : "Waiting to send"));
    box.append(el("p", "", what(b.counts) + (b.recording ? "" : " · recording is switched off in game (/dbc on)")));
    bt.append(box);
  }
  const mineLocal = {};
  for (const h of okHist) for (const [t, n] of Object.entries(h.counts || {})) mineLocal[t] = Math.max(mineLocal[t] || 0, n);
  bars($("#myBars"), me ? me.perTable : mineLocal, true);

  // all time
  $("#lPlayers").textContent = all ? fmt(all.entries) : "-";
  $("#lUsers").textContent = all ? fmt(all.users) : "-";
  const board = $("#board"); board.replaceChildren();
  if (all && all.top.length) for (const t of all.top.slice(0, 7)) { const li = el("li", me && t.nick === me.nick ? "me" : ""); li.append(el("span", "", t.nick), el("b", "", fmt(t.entries))); board.append(li); }
  else board.append(el("div", "empty", all ? "Nobody has sent anything yet - be the first." : "Shows once the sync server is online."));
  drawChart(all ? all.days : [], me ? me.days : []);

  // who
  const nick = me ? me.nick : "Collector";
  $("#whoName").textContent = nick; $("#avatar").textContent = nick[0].toUpperCase();
  $("#whoSub").textContent = me ? (me.rank ? "#" + me.rank + " collector" : "new collector") : s.serverReady ? "connecting ..." : "offline";
  if (me && document.activeElement !== $("#sNick")) $("#sNick").value = me.nick;

  // settings
  $("#sPath").textContent = s.wowOk ? s.settings.wowPath : "Not found - choose it";
  $("#sCollector").textContent = s.collectorInstalled ? "Installed (ForeverDB_Collector)" : "Not found - it comes with the ForeverDB addon";
  $("#sEvery").value = String(s.settings.everyMinutes); $("#sClear").checked = !!s.settings.clearAfterSend;
  $("#sStart").checked = !!s.settings.startWithWindows; $("#sTray").checked = !!s.settings.closeToTray;
  const a = s.addon || { installed: {} };
  const av = a.installed && a.installed.ForeverDB;
  let at = av ? "Installed: " + av : s.wowOk ? "Not installed yet" : "Choose your game folder first";
  if (a.state === "updating") at = a.message || "Updating ...";
  else if (a.state === "error") at += " · couldn't update: " + a.error + " (trying again in a few minutes)";
  else if (a.published) at += av === a.published ? " · up to date" : " · published: " + a.published;
  if (a.updatedAt && a.state !== "updating") at += " · updated " + ago(a.updatedAt) + " - type /reload in game";
  $("#sAddon").textContent = at;
  $("#sAddonAuto").checked = s.settings.autoAddon !== false;
  $("#addonBtn").disabled = a.state === "updating" || !s.wowOk;
  // dashboard: green = latest version, yellow = update available, red = not installed
  const bar = $("#addonBar"), act = $("#addonAct");
  let cls = "", title = "ForeverDB addon", text = "Checking ...", btn = "";
  if (!s.wowOk) { cls = "bad"; title = "ForeverDB addon: game folder not found"; text = "Choose your WoW: Forever folder so the addon can be checked and installed."; btn = "Open Settings"; }
  else if (a.state === "updating") { cls = "busy"; title = "ForeverDB addon: " + (av ? "updating" : "installing"); text = a.message || "Working ..."; }
  else if (!av) { cls = "bad"; title = "ForeverDB addon: not installed"; text = a.published ? "Version " + a.published + " is ready to install into your AddOns folder." : "It can be installed into your AddOns folder from here."; btn = "Install"; }
  else if (a.state === "error") { cls = "warn"; title = "ForeverDB addon " + av; text = "Couldn't update: " + a.error; btn = "Try again"; }
  else if (a.published && av !== a.published && !newerVersion(av, a.published)) { cls = "warn"; title = "ForeverDB addon " + av + ": update available"; text = "Version " + a.published + " is out." + (s.settings.autoAddon !== false ? " It installs by itself in a moment." : ""); btn = "Update"; }
  else if (a.published) { cls = "good"; title = "ForeverDB addon " + av + ": latest version"; text = (a.updatedAt ? "Updated " + ago(a.updatedAt) + " - type /reload in game to use it. " : "") + (a.installed.ForeverDB_Collector ? "Collector included." : "The collector comes with the next published version."); }
  else { title = "ForeverDB addon " + av; text = "Checking for the latest version ..."; }
  bar.className = "addonbar " + cls; $("#addonTitle").textContent = title; $("#addonText").textContent = text;
  act.hidden = !btn; act.textContent = btn; act.dataset.what = btn;
  const u = s.update || { state: "idle" };
  const uText = { checking: "Checking for updates ...", none: "You have the newest version.", available: "Version " + u.version + " is available.",
    downloading: "Downloading version " + u.version + " ... " + Math.round((u.progress || 0) * 100) + "%", ready: "Version " + u.version + " is ready - restart to update.",
    error: "Couldn't check for updates: " + u.error }[u.state] || "";
  $("#sVersion").textContent = "ForeverDB Sync " + s.version + (uText ? " · " + uText : "");
  $("#sAuto").checked = s.settings.autoUpdate !== false;
  const ready = u.state === "ready";
  $("#updBar").hidden = !ready || dismissedUpdate === u.version;
  $("#updTitle").textContent = "Version " + (u.version || "") + " is ready";
  $("#navUpd").hidden = !ready;
  $("#updateBtn").classList.toggle("glow", ready);
  const ub = $("#updateBtn");
  ub.hidden = !(u.state === "ready" || u.state === "downloading" || u.state === "available");
  ub.disabled = u.state === "downloading";
  ub.textContent = u.state === "ready" ? "Restart to update to " + u.version : u.state === "downloading" ? "Downloading update " + Math.round((u.progress || 0) * 100) + "%" : "Update to " + u.version;
  const uc = $("#updCheck"); uc.disabled = u.state === "checking" || u.state === "downloading";
  uc.textContent = u.state === "ready" ? "Restart to update" : u.state === "available" ? "Download it" : "Check for updates";
}

// a status message longer than its pill slides back and forth so all of it can be read (and shows whole on hover)
function fitStatus() {
  const pill = $("#statusPill"), text = $("#statusText"), clip = text.parentElement;
  pill.title = text.textContent;
  pill.classList.remove("long");
  const over = text.scrollWidth - clip.clientWidth;
  if (over > 4) {
    pill.style.setProperty("--shift", -over + "px");
    pill.style.setProperty("--dur", Math.max(5, over / 28 + 3) + "s");
    pill.classList.add("long");
  }
}
window.addEventListener("resize", () => state && fitStatus());

// ------------------------------------------------------------------ look: theme, animated background, picture
const THEMES = [["riverglades", "Riverglades", "#7ef0cf", "#17332e"], ["zephras", "Zephras Isle", "#6fd3f5", "#123a52"], ["hyjal", "Mount Hyjal", "#b79cff", "#2c2052"],
  ["azshara", "Azshara Crater", "#ffb35c", "#4a2a10"], ["warsong", "Winter Warsong", "#a9d8ff", "#24384d"]];
let lookKey = "", bgLoaded = "";
async function applyLook() {
  const st = state.settings, root = document.documentElement;
  const theme = THEMES.some((t) => t[0] === st.theme) ? st.theme : "riverglades";
  if (theme === "riverglades") root.removeAttribute("data-theme"); else root.dataset.theme = theme;
  const fx = st.fx || "none";
  window.FX.set(fx); root.classList.toggle("has-fx", fx !== "none");
  const img = $("#bgImg");
  if (st.bgImage) {
    if (bgLoaded !== st.bgImage) {
      const r = await window.api.bgImage();
      bgLoaded = st.bgImage;
      if (r && r.ok) img.style.backgroundImage = `url("${r.url}")`; else { img.style.backgroundImage = ""; bgLoaded = ""; }
    }
    img.hidden = !img.style.backgroundImage;
  } else { img.hidden = true; img.style.backgroundImage = ""; bgLoaded = ""; }
  img.style.setProperty("--dim", String((st.bgDim || 70) / 100));
  root.classList.toggle("has-bg", !img.hidden);
  // settings controls
  const box = $("#themes");
  if (!box.children.length) for (const [id, name, a, b] of THEMES) {
    const btn = el("button"); btn.type = "button"; btn.dataset.theme = id;
    const sw = el("i"); sw.style.background = `linear-gradient(135deg, ${b} 50%, ${a} 50%)`;
    btn.append(sw, document.createTextNode(name));
    btn.addEventListener("click", () => save({ theme: id }));
    box.append(btn);
  }
  $$("button", box).forEach((b) => { b.classList.toggle("on", b.dataset.theme === theme); b.setAttribute("aria-pressed", b.dataset.theme === theme); });
  $("#sFx").value = fx; $("#sDim").value = String(st.bgDim || 70); $("#dimRow").hidden = !st.bgImage;
  $("#bgName").textContent = st.bgImage ? "Showing: " + st.bgImage.split(/[\\/]/).pop() : "Use one of your own in-game screenshots, or any picture on this PC.";
  if (state.status && lookKey !== theme) { lookKey = theme; if (online) render(); }
}

// ------------------------------------------------------------------ chart: entries per day, one axis, two series
function drawChart(allDays, myDays) {
  const box = $("#chart");
  const today = Math.floor(Date.now() / 86400000);
  const days = Array.from({ length: 30 }, (_, i) => today - 29 + i);
  const pick = (list) => { const m = new Map((list || []).map((d) => [d.day, d.entries])); return days.map((d) => m.get(d) || 0); };
  const A = pick(allDays), Y = pick(myDays);
  if (!A.some(Boolean) && !Y.some(Boolean)) { box.replaceChildren(el("div", "empty", "Uploads will show here, day by day.")); return; }
  const W = 640, H = 216, L = 44, R = 14, T = 12, B = 26;
  const rawMax = Math.max(...A, ...Y, 1);
  const step = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000].find((v) => rawMax / v <= 4) || 100000;
  const max = Math.ceil(rawMax / step) * step;
  const x = (i) => L + (i / 29) * (W - L - R), y = (v) => T + (1 - v / max) * (H - T - B);
  const line = (S) => S.map((v, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1)).join(" ");
  const label = (d) => new Date(d * 86400000).toLocaleDateString(undefined, { month: "short", day: "numeric", timeZone: "UTC" });
  let g = "";
  for (let v = 0; v <= max; v += step) g += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="axis" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v >= 1000 ? v / 1000 + "k" : v}</text>`;
  for (const i of [0, 7, 14, 21, 29]) g += `<text class="axis" x="${x(i)}" y="${H - 6}" text-anchor="${i === 0 ? "start" : i === 29 ? "end" : "middle"}">${label(days[i])}</text>`;
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Entries sent per day over the last 30 days, all collectors and you">
    ${g}<path class="a-all" d="${line(A)} L${x(29)} ${y(0)} L${x(0)} ${y(0)} Z"/><path class="l-all" d="${line(A)}"/><path class="l-you" d="${line(Y)}"/>
    <g id="hover" visibility="hidden"><line class="cross" y1="${T}" y2="${H - B}"/><circle class="dot" r="5" fill="var(--all)"/><circle class="dot" r="5" fill="var(--you)"/></g>
    <rect id="hit" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent"/></svg>`;
  const svg = $("svg", box), hover = $("#hover", box), tip = $("#tip");
  const [cross, d1, d2] = hover.children;
  $("#hit", box).addEventListener("mousemove", (e) => {
    const r = svg.getBoundingClientRect();
    const i = Math.max(0, Math.min(29, Math.round((((e.clientX - r.left) / r.width) * W - L) / ((W - L - R) / 29))));
    hover.setAttribute("visibility", "visible");
    cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i));
    d1.setAttribute("cx", x(i)); d1.setAttribute("cy", y(A[i])); d2.setAttribute("cx", x(i)); d2.setAttribute("cy", y(Y[i]));
    tip.hidden = false;
    tip.replaceChildren(el("b", "", label(days[i])));
    for (const [cls, name, v] of [["s-all", "All collectors", A[i]], ["s-you", "You", Y[i]]]) { const sp = el("span"); sp.append(el("i", "sw " + cls), document.createTextNode(name + ": " + fmt(v))); tip.append(sp); }
    tip.style.left = Math.min(window.innerWidth - 190, e.clientX + 14) + "px"; tip.style.top = e.clientY - 10 + "px";
  });
  $("#hit", box).addEventListener("mouseleave", () => { hover.setAttribute("visibility", "hidden"); tip.hidden = true; });
}

// ------------------------------------------------------------------ database
let dbTable = null, dbPage = 0, dbTimer = null;
const PAGE = 100;
async function loadDatabase() {
  if (dbInfo) return;
  $("#tlist").replaceChildren(el("div", "empty", "Loading the database ..."));
  dbInfo = await window.api.dbOverview();
  if (!dbInfo.ok) { $("#tlist").replaceChildren(el("div", "empty", dbInfo.error)); dbInfo = null; return; }
  $("#dbBuild").textContent = "build " + (dbInfo.build || "?");
  $("#lTotal").textContent = fmt(dbInfo.total); $("#lTables").textContent = fmt(dbInfo.tables.length);
  const per = {}; for (const t of dbInfo.tables.slice(0, 8)) per[t.name] = t.entries;
  const keep = state.labels; state.labels = Object.fromEntries(dbInfo.tables.map((t) => [t.name, t.name])); bars($("#tableBars"), per, false); state.labels = keep;
  listTables();
}
function listTables() {
  const q = $("#tableSearch").value.trim().toLowerCase();
  const list = $("#tlist"); list.replaceChildren();
  for (const t of dbInfo.tables) {
    if (q && !(t.name + " " + t.about).toLowerCase().includes(q)) continue;
    const b = el("button", (t.viewable ? "" : "count-only") + (t.name === dbTable ? " on" : ""));
    b.append(el("b", "", t.name), el("i", "", fmt(t.entries)));
    b.append(el("small", "", t.viewable ? t.about : (t.about ? t.about + " · " : "") + "count only (in the full database)"));
    b.disabled = !t.viewable;
    b.addEventListener("click", () => { dbTable = t.name; dbPage = 0; $("#rowSearch").value = ""; $("#rowMin").value = ""; $("#rowMax").value = ""; $("#rowKind").value = ""; listTables(); loadRows(); });
    list.append(b);
  }
  if (!list.children.length) list.append(el("div", "empty", "No table matches."));
}
async function loadRows() {
  if (!dbTable) return;
  const t = dbInfo.tables.find((x) => x.name === dbTable);
  $("#dbTitle").textContent = dbTable; $("#dbAbout").textContent = t ? t.about : "";
  const [sort, d] = $("#rowSort").value.split("-");
  const r = await window.api.dbRows(dbTable, { search: $("#rowSearch").value, kind: $("#rowKind").value, min: $("#rowMin").value, max: $("#rowMax").value, sort, desc: d === "d", offset: dbPage * PAGE, limit: PAGE });
  $("#rowKind").hidden = !r.hasKinds;
  const body = $("#rowsTbl tbody"); body.replaceChildren();
  for (const row of r.rows) { const tr = el("tr"); tr.append(el("td", "", String(row.key)), el("td", "", row.name || ""), el("td", "", row.value)); body.append(tr); }
  if (!r.rows.length) { const tr = el("tr"); const td = el("td", "empty", "Nothing matches - try a shorter search."); td.colSpan = 3; tr.append(td); body.append(tr); }
  const from = r.total ? dbPage * PAGE + 1 : 0, to = Math.min(r.total, (dbPage + 1) * PAGE);
  $("#rowCount").textContent = `${fmt(from)}-${fmt(to)} of ${fmt(r.total)}` + (r.of !== undefined && r.of !== r.total ? ` (filtered from ${fmt(r.of)})` : "");
  $("#prevPage").disabled = dbPage === 0; $("#nextPage").disabled = to >= r.total;
  $(".tscroll").scrollTop = 0;
}
const rowsSoon = () => { clearTimeout(dbTimer); dbTimer = setTimeout(() => { dbPage = 0; loadRows(); }, 220); };
$("#tableSearch").addEventListener("input", () => dbInfo && listTables());
for (const id of ["rowSearch", "rowMin", "rowMax"]) $("#" + id).addEventListener("input", rowsSoon);
for (const id of ["rowKind", "rowSort"]) $("#" + id).addEventListener("change", rowsSoon);
$("#prevPage").addEventListener("click", () => { dbPage = Math.max(0, dbPage - 1); loadRows(); });
$("#nextPage").addEventListener("click", () => { dbPage++; loadRows(); });

// ------------------------------------------------------------------ chat
let ws = null, wsRetry = 2000, myNick = "";
function chatLine(m) {
  const d = el("div", "msg" + (m.sys ? " sys" : m.nick === myNick ? " me" : ""));
  if (m.id) d.dataset.id = m.id;
  if (m.sys) d.textContent = m.text; else { d.append(el("b", "", m.nick), el("span", "", m.text)); const t = el("time", "", clock(m.at)); d.append(t); }
  for (const log of [$("#chatLog"), $("#chatLogMini")]) {
    const near = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
    log.append(d.cloneNode(true));
    while (log.children.length > 300) log.firstChild.remove();
    if (near) log.scrollTop = 1e9;
  }
}
const clearChat = () => { $("#chatLog").replaceChildren(); $("#chatLogMini").replaceChildren(); };
function setOnline(n) { const t = n ? n + " online" : ""; $("#chatOnline").textContent = t; $("#chatOnline2").textContent = t; $("#navOnline").textContent = n ? String(n) : ""; }
async function connectChat() {
  const info = await window.api.chatInfo();
  if (info.demo) { myNick = "Fatedfr"; setOnline(7); for (const [nick, text, min] of window.DEMO_CHAT) chatLine({ nick, text, at: Date.now() - min * 60000 }); return; }
  if (!info.url) { clearChat(); chatLine({ sys: true, text: "The chatroom opens when the sync server is online." }); setTimeout(connectChat, 600000); return; }
  ws = new WebSocket(info.url);
  ws.onopen = () => { wsRetry = 2000; };
  ws.onmessage = (e) => {
    let m; try { m = JSON.parse(e.data); } catch (err) { return; }
    if (m.type === "hello") { myNick = m.you; clearChat(); m.history.forEach(chatLine); if (!m.history.length) chatLine({ sys: true, text: "It's quiet in here. Say hello." }); setOnline(m.online); }
    else if (m.type === "msg") chatLine(m);
    else if (m.type === "online") setOnline(m.online);
    else if (m.type === "notice") chatLine({ sys: true, text: m.text });
    else if (m.type === "removed") $$(`.msg[data-id="${Number(m.id)}"]`).forEach((x) => x.remove());
    else if (m.type === "upload" && m.entries) chatLine({ sys: true, text: `${m.nick} just sent ${fmt(m.entries)} new entries.` });
  };
  ws.onclose = () => { ws = null; setOnline(0); setTimeout(connectChat, wsRetry); wsRetry = Math.min(60000, wsRetry * 2); };
  ws.onerror = () => { try { ws.close(); } catch (e) { /* closing anyway */ } };
}
setInterval(() => { if (ws && ws.readyState === 1) ws.send('{"type":"ping"}'); }, 45000);
$$("form[data-chat]").forEach((f) => f.addEventListener("submit", (e) => {
  e.preventDefault();
  const input = $("input", f), text = input.value.trim();
  if (!text) return;
  if (ws && ws.readyState === 1) { ws.send(JSON.stringify({ type: "say", text })); input.value = ""; }
  else if (!window.DEMO) chatLine({ sys: true, text: "Not connected to the chatroom right now." });
}));

// ------------------------------------------------------------------ actions
async function refreshOnline() { online = await window.api.online(); render(); }
$("#syncBtn").addEventListener("click", async () => { state = await window.api.syncNow(); render(); refreshOnline(); });
$("#pickBtn").addEventListener("click", async () => { const r = await window.api.pickFolder(); if (r.ok) { state = r.state; dbInfo = null; render(); } else if (r.error) $("#sPath").textContent = r.error; });
const save = async (patch) => { state = await window.api.setSettings(patch); render(); };
$("#sEvery").addEventListener("change", (e) => save({ everyMinutes: Number(e.target.value) }));
$("#sClear").addEventListener("change", (e) => save({ clearAfterSend: e.target.checked }));
$("#sStart").addEventListener("change", (e) => save({ startWithWindows: e.target.checked }));
$("#sTray").addEventListener("change", (e) => save({ closeToTray: e.target.checked }));
$("#sFx").addEventListener("change", (e) => save({ fx: e.target.value }));
$("#sDim").addEventListener("input", (e) => { $("#bgImg").style.setProperty("--dim", String(e.target.value / 100)); });
$("#sDim").addEventListener("change", (e) => save({ bgDim: Number(e.target.value) }));
$("#bgNone").addEventListener("click", async () => { $("#shots").hidden = true; state = await window.api.setBg(""); render(); });
$("#bgFile").addEventListener("click", async () => { const r = await window.api.pickImage(); if (r.ok) { state = r.state; render(); } });
$("#bgShots").addEventListener("click", async () => {
  const box = $("#shots");
  if (!box.hidden) { box.hidden = true; return; }
  box.hidden = false; box.replaceChildren(el("div", "empty", "Looking in your Screenshots folder ..."));
  const r = await window.api.shots();
  box.replaceChildren();
  if (!r.files.length) { box.append(el("div", "empty", r.error || "No screenshots found. Press Print Screen in game to take one - they land in the game's Screenshots folder.")); return; }
  for (const f of r.files) {
    const b = el("button"); b.type = "button"; b.title = f.name;
    const im = new Image(); im.src = f.thumb; im.alt = "Screenshot " + f.name; b.append(im);
    b.addEventListener("click", async () => { state = await window.api.setBg(f.path); box.hidden = true; render(); });
    box.append(b);
  }
});
$("#addonAct").addEventListener("click", async () => {
  if ($("#addonAct").dataset.what === "Open Settings") { go("settings"); return; }
  $("#addonAct").hidden = true; state = await window.api.addonCheck(); render();
});
$("#sAddonAuto").addEventListener("change", (e) => save({ autoAddon: e.target.checked }));
$("#addonBtn").addEventListener("click", async () => { $("#addonBtn").disabled = true; state = await window.api.addonCheck(); render(); });
$("#updNow").addEventListener("click", () => window.api.updateInstall());
$("#updLater").addEventListener("click", () => { dismissedUpdate = (state.update && state.update.version) || "x"; render(); });
$("#sAuto").addEventListener("change", (e) => save({ autoUpdate: e.target.checked }));
$("#updateBtn").addEventListener("click", async () => {
  if (state.update && state.update.state === "ready") window.api.updateInstall(); else { state = await window.api.updateCheck(); render(); }
});
$("#updCheck").addEventListener("click", async () => {
  if (state.update && state.update.state === "ready") { window.api.updateInstall(); return; }
  state = await window.api.updateCheck(); render();
});
$("#nickForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const r = await window.api.setNick($("#sNick").value);
  $("#nickMsg").textContent = r.ok ? "Saved. Chat shows the new name after it reconnects." : r.error;
  if (r.ok) { refreshOnline(); if (ws) ws.close(); }
});

(async function start() {
  $("#demo").hidden = !window.DEMO;
  state = await window.api.state();
  render();
  window.api.onState((s) => { state = s; render(); });
  refreshOnline(); setInterval(refreshOnline, 5 * 60000);
  setInterval(render, 60000);
  connectChat();
  window.api.dbOverview().then((d) => { if (d.ok) { dbInfo = null; loadDatabase(); } });
  const want = new URLSearchParams(location.search).get("page"); if (want && TITLES[want]) go(want);
})();
