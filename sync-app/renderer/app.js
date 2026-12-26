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
const TITLES = { dashboard: "Dashboard", uploads: "My uploads", database: "Database", chat: "Chat", settings: "Settings", dev: "Dev portal", reports: "Bug reports", tickets: "Bug tickets", collectors: "Collectors", messages: "Messages", testing: "Testing" };

// ------------------------------------------------------------------ navigation
function go(page) {
  $$("#nav button[data-page]").forEach((b) => b.classList.toggle("on", b.dataset.page === page));
  $$(".page").forEach((p) => { p.hidden = p.id !== "page-" + page; });
  $("#title").textContent = TITLES[page];
  if (page === "database") loadDatabase();
  if (page === "chat") $("#chatLog").scrollTop = 1e9;
  if (page === "dev") { openDev(); showOwnerCard(); }
  if (page === "reports") { renderReports(); window.api.bugsMine().then((b) => { if (state) state.bugs = b; renderReports(); }); }
  if (page === "tickets") loadTickets();
  if (page === "collectors") loadCollectors();
  if (page === "messages") loadMessages();
  if (page === "testing") loadTesting(false);
}
// ------------------------------------------------------------------ dev portal
// Opened with Ctrl+Alt+Shift+D. Once this PC is unlocked, a "Dev portal" tab shows in the sidebar too.
// While the page is open it refreshes itself every 30 seconds.
let lastPage = "dashboard";
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.altKey && e.shiftKey && (e.code === "KeyD" || String(e.key).toLowerCase() === "d")) {
    e.preventDefault();
    const onDev = !$("#page-dev").hidden;
    if (onDev) go(lastPage); else { lastPage = ($$(".page").find((p) => !p.hidden) || { id: "page-dashboard" }).id.slice(5); go("dev"); }
  }
});
let devRepos = [], devReposLoaded = false, devInfo = null, devLoading = false;
const devCommits = {};            // repo -> { branch, list, error }
const devOpenLists = new Set();   // repos whose "choose a specific update" list is open
const devNotes = {};              // repo -> { text, kind } shown on the card after an action
const devConfirm = {};            // repo -> time "Back to release" was clicked once
const devPageOpen = () => !$("#page-dev").hidden;
function devTab(on) { $("#navDev").hidden = !on; }
async function openDev() {
  $("#devMsg").textContent = ""; $("#devMsg").className = "muted";
  devInfo = await window.api.devMe();
  devTab(!!devInfo.dev);
  showDev();
  if (devInfo.dev) loadDevRepos();
}
function showDev() {
  const open = !!(devInfo && devInfo.dev);
  $("#devLock").hidden = open; $("#devOpen").hidden = !open;
  if (open) { $("#devWho").textContent = devInfo.dev; $("#devApp").textContent = "ForeverDB Sync " + (devInfo.appVersion || ""); }
  else setTimeout(() => $("#devName").focus(), 50);
}
$("#devForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#devGo").disabled = true; $("#devMsg").className = "muted"; $("#devMsg").textContent = "Checking ...";
  const r = await window.api.devLogin($("#devName").value, $("#devPass").value);
  $("#devGo").disabled = false; $("#devPass").value = "";
  if (!r.ok) { $("#devMsg").className = "bad"; $("#devMsg").textContent = r.error; return; }
  devInfo = r; devTab(true); showDev(); loadDevRepos();
});
$("#devRefresh").addEventListener("click", () => { for (const k of Object.keys(devCommits)) devCommits[k].list = null; loadDevRepos(); });
async function loadDevRepos(quiet) {
  if (devLoading) return;
  devLoading = true;
  if (!quiet) $("#devStatus").textContent = "Loading ...";
  try {
    const r = await window.api.devRepos();
    devInfo = r;
    if (!r.dev) { devTab(false); showDev(); return; }
    if (!r.ok) { $("#devStatus").textContent = "Couldn't reach the server - trying again shortly."; return; }
    devRepos = r.repos; devReposLoaded = true;
    for (const repo of devRepos) {
      const inst = r.installed[repo.repo];
      const branch = (devCommits[repo.repo] && devCommits[repo.repo].branch) || r.follow[repo.repo] || (inst && inst.branch) || repo.branch;
      if (!devCommits[repo.repo]) devCommits[repo.repo] = { branch, list: null };
    }
    await Promise.all(devRepos.filter((x) => !x.error).map((x) => loadCommits(x.repo, true)));
    $("#devStatus").textContent = "Updated " + clock(Date.now());
    renderDev();
  } finally { devLoading = false; }
}
async function loadCommits(repo, noRender) {
  const c = devCommits[repo];
  const r = await window.api.devCommits(repo, c.branch);
  if (r.ok) { c.list = r.commits; c.error = ""; } else if (!c.list) c.error = r.error;
  if (!noRender) renderDev();
}
// every 30 seconds while the page is open: new updates, what's installed, sign-in still valid
setInterval(() => { if (devPageOpen() && devInfo && devInfo.dev) loadDevRepos(true); }, 30000);
// at start: show the tab if this PC was unlocked before
window.api.devMe().then((d) => { devInfo = d; devTab(!!d.dev); }).catch(() => {});

const short = (sha) => String(sha || "").slice(0, 7);
const when = (iso) => (iso ? ago(Date.parse(iso)) : "");
const upd = (n) => (n ? "Update #" + n : "this update");
function renderDev() {
  if (!devPageOpen() || !devInfo || !devInfo.dev) return;
  const box = $("#devRepos");
  const scroll = $("#page-dev").scrollTop;
  box.replaceChildren();
  const installed = devInfo.installed || {}, follow = devInfo.follow || {};
  const busy = state && state.dev && state.dev.busy;
  for (const repo of devRepos) {
    const card = el("div", "card repo");
    const head = el("div", "repo-head");
    head.append(el("h2", "", repo.name));
    // what the addon is (from the server; plain text)
    const aboutLine = repo.about ? el("p", "repo-about", String(repo.about)) : null;
    if (repo.error) {
      head.append(el("span", "chip bad", "Can't reach it right now"));
      card.append(head);
      if (aboutLine) card.append(aboutLine);
      card.append(el("p", "muted", "GitHub didn't answer for " + repo.repo + ". The page tries again by itself."));
      box.append(card); continue;
    }
    const c = devCommits[repo.repo] || { branch: repo.branch };
    const inst = installed[repo.repo];
    const newest = c.list && c.list[0];
    const relName = repo.repo.split("/")[1];
    const relVer = (devInfo.release || {})[relName] || (devInfo.release || {})[repo.name.replace(/\s+/g, "")];
    const onNewest = inst && newest && inst.sha === newest.sha;
    const newer = inst && newest && inst.number && newest.number ? Math.max(0, newest.number - inst.number) : 0;
    const working = busy === repo.repo;

    // status chip
    let chip;
    if (working) chip = el("span", "chip busy", "Installing ...");
    else if (!inst) chip = el("span", "chip rel", "Release version");
    else if (onNewest) chip = el("span", "chip good", "Up to date");
    else chip = el("span", "chip warn", newer ? newer + " new update" + (newer === 1 ? "" : "s") : "New update ready");
    head.append(chip);
    card.append(head);
    if (aboutLine) card.append(aboutLine);

    // what you have, in plain words
    const now = el("div", "now-on");
    if (inst) {
      now.append(el("div", "big", "You're testing " + upd(inst.number)));
      now.append(el("div", "what", inst.message || ""));
      now.append(el("div", "muted", "Installed " + ago(inst.at) + (inst.version ? " · addon version " + inst.version : "") + (c.branch !== repo.branch ? " · from " + c.branch : "")));
    } else {
      now.append(el("div", "big", "You're on the release version" + (relVer ? " " + relVer : "")));
      now.append(el("div", "muted", "The one from CurseForge. Get a test update below to try the newest fixes."));
    }
    card.append(now);

    // the one thing most testers want
    const actions = el("div", "actions");
    if (newest && !onNewest) {
      const b = el("button", "btn primary big", "Get the newest test update" + (newest.number ? " (#" + newest.number + ")" : ""));
      b.disabled = !!busy;
      b.addEventListener("click", () => devInstall(repo.repo, c.branch, newest.sha, newest.message, newest.number));
      actions.append(b);
      if (newest.message) actions.append(el("span", "muted next", "What's in it: " + newest.message));
    } else if (newest && onNewest) {
      actions.append(el("span", "muted", "You have the newest test update. New ones show up here by themselves."));
    } else if (!c.list) actions.append(el("span", "muted", "Looking for test updates ..."));
    else if (c.error) actions.append(el("span", "muted", "Couldn't load the updates - trying again shortly."));
    card.append(actions);

    // automatic + back to release
    const opts = el("div", "opts");
    const fl = el("label", "follow"); const cb = el("input"); cb.type = "checkbox"; cb.className = "sw-in";
    cb.checked = follow[repo.repo] === c.branch;
    cb.addEventListener("change", async () => { devInfo = await window.api.devFollow(repo.repo, cb.checked ? c.branch : ""); renderDev(); });
    fl.append(cb, el("span", "", "Install new test updates automatically"));
    opts.append(fl);
    if (inst) {
      const armed = devConfirm[repo.repo] && Date.now() - devConfirm[repo.repo] < 6000;
      const back = el("button", "btn" + (armed ? " danger" : " ghost"), armed ? "Click again to go back to the release" : "Back to the release version");
      back.disabled = !!busy;
      back.addEventListener("click", () => {
        if (!armed) { devConfirm[repo.repo] = Date.now(); renderDev(); setTimeout(renderDev, 6100); return; }
        delete devConfirm[repo.repo]; devRestore(repo.repo);
      });
      opts.append(back);
    }
    card.append(opts);

    // note after an action
    const note = devNotes[repo.repo];
    if (note) card.append(el("div", "note " + (note.kind || ""), note.text));

    // all updates, for picking an older one or another branch
    const det = el("details", "pick");
    det.open = devOpenLists.has(repo.repo);
    det.addEventListener("toggle", () => { if (det.open) devOpenLists.add(repo.repo); else devOpenLists.delete(repo.repo); });
    det.append(el("summary", "", "Choose a specific update"));
    if ((repo.branches || []).length > 1) {
      const row = el("div", "branchrow");
      row.append(el("span", "muted", "Version line:"));
      const sel = el("select", "in"); sel.setAttribute("aria-label", "Version line");
      for (const b of repo.branches) { const o = el("option", "", b.name === repo.branch ? b.name + " (main line)" : b.name); o.value = b.name; if (b.name === c.branch) o.selected = true; sel.append(o); }
      sel.addEventListener("change", () => { devCommits[repo.repo] = { branch: sel.value, list: null }; renderDev(); loadCommits(repo.repo); });
      row.append(sel);
      det.append(row);
    }
    const list = el("div", "commits");
    if (!c.list) list.append(el("div", "muted", "Loading ..."));
    else for (const cm of c.list) {
      const isNow = inst && inst.sha === cm.sha;
      const r = el("div", "crow" + (isNow ? " now" : ""));
      r.append(el("span", "num", cm.number ? "#" + cm.number : ""), el("span", "msg", cm.message), el("span", "muted", when(cm.at)));
      if (isNow) r.append(el("span", "chip good", "Installed"));
      else {
        const b = el("button", "btn ghost small", "Install");
        b.disabled = !!busy;
        b.title = "Commit " + short(cm.sha);
        b.addEventListener("click", () => devInstall(repo.repo, c.branch, cm.sha, cm.message, cm.number));
        r.append(b);
      }
      list.append(r);
    }
    det.append(list);
    card.append(det);
    box.append(card);
  }
  // a test build of a repository that is no longer in the portal (Command Center, 2026-12-25): only the way back
  for (const [repo, inst] of Object.entries(devReposLoaded ? installed : {})) {
    if (devRepos.some((r) => r.repo.toLowerCase() === repo.toLowerCase())) continue;
    const card = el("div", "card repo");
    const head = el("div", "repo-head"); head.append(el("h2", "", (inst.folders || [repo.split("/")[1]]).join(", ")));
    card.append(head, el("p", "muted", "This test build's repository (" + repo + ") is no longer in the dev portal. Go back to the release version, or keep it as it is."));
    const opts = el("div", "opts");
    const armed = devConfirm[repo] && Date.now() - devConfirm[repo] < 6000;
    const back = el("button", "btn" + (armed ? " danger" : " ghost"), armed ? "Click again to go back to the release" : "Back to the release version");
    back.disabled = !!busy;
    back.addEventListener("click", () => {
      if (!armed) { devConfirm[repo] = Date.now(); renderDev(); setTimeout(renderDev, 6100); return; }
      delete devConfirm[repo]; devRestore(repo);
    });
    opts.append(back); card.append(opts);
    const note = devNotes[repo];
    if (note) card.append(el("div", "note " + (note.kind || ""), note.text));
    box.append(card);
  }
  $("#page-dev").scrollTop = scroll;
}
async function devInstall(repo, branch, sha, message, number) {
  devNotes[repo] = { text: "Installing " + upd(number) + " ...", kind: "" };
  renderDev();
  const r = await window.api.devInstall(repo, branch, sha, message, number);
  devInfo = r;
  devNotes[repo] = r.ok ? { text: "Done - " + upd(number) + " is installed. Type /reload in game to use it.", kind: "good" } : { text: "That didn't work: " + r.error, kind: "bad" };
  renderDev();
}
async function devRestore(repo) {
  const r = await window.api.devRestore(repo);
  devInfo = r;
  if (!r.ok) devNotes[repo] = { text: "That didn't work: " + r.error, kind: "bad" };
  else devNotes[repo] = { kind: "good", text: "Back on the release version. Type /reload in game."
    + (r.done.removed.length ? " (" + r.done.removed.join(", ") + " had no release copy here - reinstall it from CurseForge if you need it.)" : "") };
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

// ------------------------------------------------------------------ bug reports: yours (everyone)
const STATUS = { new: "New", looking: "Looking into it", fixing: "Being fixed", fixed: "Fixed", wontfix: "Won't fix", duplicate: "Duplicate", "need-info": "Need more info" };
const SEV = { 1: "Small thing", 2: "Gets in the way", 3: "Broken / can't play" };
const chipFor = (st) => el("span", "chip st-" + st, STATUS[st] || st);
function renderReports() {
  if (!state || $("#page-reports").hidden) return;
  const b = state.bugs || { waiting: [], mine: [] };
  const w = $("#repWaiting"); w.replaceChildren();
  if (!b.waiting.length) w.append(el("div", "empty", "Nothing waiting. Reports you make with /bug show here until they're sent."));
  for (const r of b.waiting) {
    const row = el("div", "rep");
    row.append(el("span", "tnum", "-"), el("b", "", r.title), el("span", "chip warn", r.refused ? "Refused" : r.retry ? "Trying again" : "Waiting"));
    row.append(el("span", "sub", (r.addon || "Not sure which addon") + " · made " + ago(r.at) + (r.shots ? " · " + r.shots + " screenshot" + (r.shots === 1 ? "" : "s") : "")
      + (r.refused ? " · the server said: " + r.refused.replace(/[.\s]+$/, "") + " (tried again at every sync)" : r.retry ? " · not sent yet: " + r.retry + " (tried again at every sync)" : "")));
    w.append(row);
  }
  $("#repWaitNote").textContent = b.waiting.length ? "goes out at the next sync (a few seconds after /reload)" : "";
  $("#repSendNow").hidden = !b.waiting.length;
  $("#repSendNow").disabled = !!(state.status && state.status.syncing);
  $("#repSendNow").textContent = state.status && state.status.syncing ? "Sending ..." : "Send now";
  const m = $("#repMine"); m.replaceChildren();
  if (!b.mine.length) m.append(el("div", "empty", "No reports sent yet."));
  for (const r of b.mine) {
    // click: the conversation with the developer (answer, attach pictures / videos, Thanks)
    const row = el("div", "rep click" + (r.ticket === repOpen ? " on" : ""));
    row.tabIndex = 0; row.setAttribute("role", "button"); row.setAttribute("aria-label", "Report #" + r.ticket + " " + r.title + (r.unread ? ", " + r.unread + " new" : ""));
    row.addEventListener("click", () => openReport(r.ticket));
    row.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openReport(r.ticket); } });
    const st = el("span"); st.append(chipFor(r.status)); if (r.unread) st.append(el("span", "unread", String(r.unread)));
    row.append(el("span", "tnum", "#" + r.ticket), el("b", "", r.title), st);
    row.append(el("span", "sub", (r.addonTitle || r.addon || "Not sure which addon") + " · sent " + ago(r.created) + (r.updated && r.updated - r.created > 60000 ? " · updated " + ago(r.updated) : "")));
    if (r.reply) { const rp = el("div", "reply"); rp.append(el("b", "", "From the developer: "), document.createTextNode(r.reply)); row.append(rp); }
    m.append(row);
  }
  $("#repMineAt").textContent = b.mineAt ? "checked " + ago(b.mineAt) : "";
}
$("#repRefresh").addEventListener("click", async () => { $("#repRefresh").disabled = true; const b = await window.api.bugsMine(); $("#repRefresh").disabled = false; if (state) state.bugs = b; renderReports(); });

// ------------------------------------------------------------------ bug tickets (the owner only)
let owner = { on: false }, tixList = [], tixOpen = 0, tixBug = null, tixLoading = false;
const tNum = (id) => "#" + id;
function ownerTab() {
  const o = (state && state.owner) || owner;
  $("#navTickets").hidden = !o.on;
  $("#navCollectors").hidden = !o.on;
  const c = $("#navTicketCount");
  c.hidden = !(o.on && o.fresh); c.textContent = String(o.fresh || "");
}
function showOwnerCard() {
  window.api.ownerMe().then((o) => { owner = o; if (state) state.owner = o; $("#ownerLocked").hidden = o.on; $("#ownerOpen").hidden = !o.on; ownerTab(); });
}
$("#ownerForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("#ownerMsg"); msg.className = "muted"; msg.textContent = "Checking ...";
  $("#ownerGo").disabled = true;
  const r = await window.api.ownerLogin($("#ownerKey").value);
  $("#ownerGo").disabled = false; $("#ownerKey").value = "";
  if (!r.ok) { msg.className = "bad"; msg.textContent = r.error; return; }
  msg.className = "good"; msg.textContent = "Unlocked. The \"Bug tickets\" tab is in the sidebar.";
  owner = r; if (state) state.owner = r; $("#ownerLocked").hidden = true; $("#ownerOpen").hidden = false; ownerTab();
});
$("#ownerOut").addEventListener("click", async () => {
  const r = await window.api.ownerLogout();
  owner = { on: false }; if (state) state.owner = owner; $("#ownerLocked").hidden = false; $("#ownerOpen").hidden = true; ownerTab();
  $("#ownerMsg").className = "muted"; $("#ownerMsg").textContent = r.ok ? "Locked. Unlock again with the admin key." : r.error;
});
async function loadTickets(quiet) {
  if (tixLoading) return;
  tixLoading = true;
  if (!quiet) $("#tixRows").replaceChildren(el("div", "empty", "Loading ..."));
  try {
    const r = await window.api.ownerList($("#tixStatus").value);
    if (!r.ok) { $("#tixRows").replaceChildren(el("div", "empty", r.owner === false ? "This PC isn't unlocked for bug tickets." : "Couldn't load the tickets: " + r.error)); return; }
    tixList = r.bugs || [];
    const c = r.counts || {};
    const open = ["new", "looking", "fixing", "need-info"].reduce((n, k) => n + (c[k] || 0), 0);
    $("#tixCounts").textContent = `${fmt(c.new || 0)} new · ${fmt(open)} open · ${fmt(c.fixed || 0)} fixed`;
    listTickets();
    if (r.newest) window.api.ownerSeen(r.newest);
    if (!tixOpen && tixList.length) openTicket(tixList[0].id);
  } finally { tixLoading = false; }
}
function listTickets() {
  const q = $("#tixSearch").value.trim().toLowerCase();
  const box = $("#tixRows"); box.replaceChildren();
  for (const t of tixList) {
    if (q && !`${t.id} ${t.title} ${t.addon} ${t.addonTitle} ${t.guess} ${t.nick} ${t.preview}`.toLowerCase().includes(q)) continue;
    const b = el("button", "tix" + (t.id === tixOpen ? " on" : ""));
    const top = el("b"); const dot = el("i", "dotsev sev" + t.sev); dot.title = SEV[t.sev]; top.append(dot, document.createTextNode(t.title));
    const stc = el("span"); stc.append(chipFor(t.status));
    if (t.unread) stc.append(el("span", "unread chip bad", t.unread + " new"));
    if (t.thanked) stc.append(el("span", "heart", "♥"));
    b.append(top, stc);
    b.append(el("small", "", `${tNum(t.id)} · ${t.addonTitle || t.addon || "not sure"}${t.guess && t.guess !== t.addon ? " → errors: " + t.guess : ""} · ${t.nick} · ${ago(t.created)}${t.shots ? " · " + t.shots + " pic" : ""}`));
    b.addEventListener("click", () => openTicket(t.id));
    box.append(b);
  }
  if (!box.children.length) box.append(el("div", "empty", tixList.length ? "No ticket matches." : "No tickets here. New bug reports show up by themselves."));
}
const fact = (label, value) => { const d = el("div"); d.append(el("span", "", label), el("b", "", value == null || value === "" ? "-" : String(value))); return d; };
async function openTicket(id) {
  tixOpen = id; listTickets();
  const view = $("#tixView");
  view.replaceChildren(el("div", "empty", "Loading ticket " + tNum(id) + " ..."));
  const r = await window.api.ownerTicket(id);
  if (tixOpen !== id) return;
  if (!r.ok) { view.replaceChildren(el("div", "empty", "Couldn't load it: " + r.error)); return; }
  tixBug = r.bug; renderTicket();
}
function renderTicket() {
  const b = tixBug, c = b.ctx || {}, view = $("#tixView");
  view.replaceChildren(); view.classList.add("tkview");
  const head = el("div", "tkhead"); head.append(el("span", "tnum", tNum(b.id)), el("h2", "", b.title)); view.append(head);
  const chips = el("div", "chips");
  chips.append(chipFor(b.status), el("span", "chip " + (b.sev === 3 ? "bad" : b.sev === 2 ? "warn" : ""), SEV[b.sev] || ""));
  chips.append(el("span", "chip", "Picked: " + (b.addonTitle || b.addon || "not sure")));
  if (b.guess) chips.append(el("span", "chip " + (b.guess !== b.addon ? "warn" : "good"), "Errors point at: " + b.guess));
  view.append(chips);
  const facts = el("div", "facts");
  facts.append(fact("Reported", new Date(b.created).toLocaleString() + " (" + ago(b.created) + ")"), fact("By", b.nick + (c.character ? " - character " + c.character : "") + (b.reporterReports > 1 ? " (" + b.reporterReports + " reports)" : "")));
  facts.append(fact("Game", (c.game || "?") + " · " + (c.locale || "")), fact("Where", [c.zone, c.sub].filter(Boolean).join(" - ") + (c.x != null ? ` (${c.x}, ${c.y})` : "")));
  facts.append(fact("Character", `level ${c.level || "?"} ${c.race || ""} ${c.class || ""}`), fact("Group / fight", (c.group || "solo") + (c.combat ? " · in combat" : "") + (c.fps ? " · " + c.fps + " fps" : "")));
  view.append(facts);
  view.append(el("h3", "", "What the player wrote"), el("div", "said", b.text));
  if (b.shots && b.shotsGone) view.append(el("h3", "", "Screenshots"), el("p", "muted", b.shots + " screenshot(s) - deleted from the server (30 days after the ticket closed, or by you)."));
  else if (b.shots) {
    view.append(el("h3", "", "Screenshots"));
    const th = el("div", "thumbs");
    for (let n = 1; n <= b.shots; n++) {
      const btn = el("button"); btn.type = "button"; btn.setAttribute("aria-label", "Screenshot " + n + ", click to enlarge");
      const im = new Image(); im.alt = "Screenshot " + n; btn.append(im); th.append(btn);
      window.api.ownerShot(b.id, n).then((r) => { if (r.ok) { im.src = r.url; btn.addEventListener("click", () => { $("#lightImg").src = r.url; $("#lightbox").hidden = false; $("#lightClose").focus(); }); } else btn.replaceChildren(el("span", "muted", "couldn't load")); });
    }
    view.append(th);
    if (c.missingShots && c.missingShots.length) view.append(el("p", "muted", c.missingShots.length + " screenshot(s) weren't found on the player's PC."));
  }
  if (c.shotsRefused) {
    if (!b.shots) view.append(el("h3", "", "Screenshots"));
    view.append(el("p", "muted", c.shotsRefused + " screenshot(s) couldn't be stored - the server had no room that day."));
  }
  view.append(ticketThread(b));
  const errs = Array.isArray(c.errors) ? c.errors : [];
  view.append(el("h3", "", "Lua errors (" + errs.length + ")"));
  const eb = el("div", "errs");
  if (!errs.length) eb.append(el("p", "muted", c.errorsHooked === false ? "The error catcher wasn't running on that PC." : "None caught this session or the last."));
  for (const e of errs) {
    const d = el("details"); const sm = el("summary");
    sm.append(el("span", "k", (e.k === "blocked" ? "Blocked" : "Error") + (e.a ? " · " + e.a : "") + " · " + (e.n || 1) + "x"));
    if (e.prev) sm.append(el("span", "prev", "(last session) "));
    sm.append(document.createTextNode(String(e.m || "").split("\n")[0]));
    d.append(sm, el("pre", "", String(e.m || "") + (e.s ? "\n\n" + e.s : "")));
    eb.append(d);
  }
  view.append(eb);
  const addons = Array.isArray(c.addons) ? c.addons : [];
  const ad = el("details", "errs"); const as = el("summary", "", "Addons loaded (" + addons.length + ", * = Fatedfr's)"); ad.append(as, el("pre", "addonlist", addons.join("\n") || "(none)"));
  const adw = el("div", "errs"); adw.append(ad); view.append(adw);

  // the owner's side
  const form = el("div", "tkedit");
  const stL = el("label", "", "Status"); const st = el("select", "in"); for (const [k, v] of Object.entries(STATUS)) { const o = el("option", "", v); o.value = k; o.selected = k === b.status; st.append(o); } stL.append(st);
  const adL = el("label", "", "Addon it belongs to (for the triage)"); const adIn = el("input", "in"); adIn.value = b.guess || b.addon || ""; adIn.placeholder = "folder, e.g. Questicus"; adL.append(adIn);
  const rpL = el("label", "wide", "Message to the player, sent with Save (their app, the game and a notification)"); const rp = el("textarea"); rp.maxLength = 600; rp.value = ""; rp.placeholder = "e.g. Thanks! Fixed in the next update."; rpL.append(rp);
  const ntL = el("label", "wide", "Private note (only you see it; goes into the export for Claude)"); const nt = el("textarea"); nt.value = b.note || ""; ntL.append(nt);
  const acts = el("div", "tkactions wide");
  const save = el("button", "btn", "Save");
  const exp = el("button", "btn ghost", "Export only");
  exp.title = "Saves ticket.md + screenshots in Documents\\ForeverDB Bug Tickets and copies the text, without sending it to a chat";
  const note = el("div", "note", "Save keeps the status, message and note - a new status or message reaches the player. Sending to Claude is in the box above.");
  save.addEventListener("click", async () => {
    save.disabled = true;
    const r = await window.api.ownerChange({ id: b.id, status: st.value, reply: rp.value.trim() ? rp.value : undefined, note: nt.value, addon: adIn.value.trim() });
    save.disabled = false;
    if (!r.ok) { note.className = "note bad"; note.textContent = "Couldn't save: " + r.error; return; }
    tixBug = r.bug; renderTicket(); loadTickets(true);
    if (r.sameReply) { const n2 = $("#tixView .tkactions .note"); if (n2) { n2.className = "note warn"; n2.textContent = "Saved - your message is the same as your last one, so it wasn't sent again."; } }
  });
  exp.addEventListener("click", async () => {
    exp.disabled = true; note.className = "note"; note.textContent = "Exporting ...";
    const r = await window.api.ownerExport(b.id, true);
    exp.disabled = false;
    note.className = "note " + (r.ok ? "good" : "bad");
    note.textContent = r.ok ? "Copied for Claude and saved in " + r.dir + " - paste it into the bug triage chat (the folder is open too)." : "Couldn't export: " + r.error;
  });
  acts.append(save, exp, note);
  form.append(stL, adL, rpL, ntL, acts);
  view.append(sendPanel(b, rp, st), form);
}

// ------------------------------------------------------------------ Send to Claude: straight to the chats that fix it
// The app writes the job into the shared _Chat Jobs folder (jobs-<chat>.md); every chat reads it when it starts.
// Pressing "Send to Claude" is the approval. What the chats write back (Status / Done / Player line) shows here.
function sendPanel(b, replyBox, statusBox) {
  const box = el("div", "sendbox");
  const head = el("div", "sendhead");
  head.append(el("h3", "", "Send to Claude"), el("span", "muted", "goes straight into the chat's job list - you only open the chat and say \"check jobs\""));
  box.append(head);
  const list = el("div", "sendlist"); list.append(el("div", "muted", "Working out which chat fixes it ..."));
  const jobs = el("div", "jobsback");
  const row = el("div", "sendrow");
  const add = el("select", "in"); add.setAttribute("aria-label", "Add another chat");
  const go = el("button", "btn primary", "Send to Claude");
  const folder = el("button", "btn ghost", "Open the jobs folder");
  const msg = el("div", "note", "");
  msg.hidden = true;
  row.append(add, go, folder);
  box.append(list, row, msg, jobs);
  const picked = new Map();          // slug -> checkbox
  let info = null;
  const addRow = (slug, name, why, on) => {
    if (picked.has(slug)) { picked.get(slug).checked = true; return; }
    const lab = el("label", "sendchat");
    const cb = el("input"); cb.type = "checkbox"; cb.checked = !!on; cb.addEventListener("change", count);
    const txt = el("span"); txt.append(el("b", "", name), el("small", "", why || ""));
    lab.append(cb, txt); list.append(lab); picked.set(slug, cb);
  };
  function count() {
    const n = [...picked.values()].filter((c) => c.checked).length;
    go.disabled = !n; go.textContent = n > 1 ? `Send to Claude (${n} chats)` : "Send to Claude";
  }
  function showJobs(list2) {
    jobs.replaceChildren();
    if (!list2 || !list2.length) return;
    jobs.append(el("h3", "", "What the chats say"));
    for (const j of list2) {
      const r = el("div", "jobrow");
      const done = /^done/i.test(j.status), notOurs = /^not ours/i.test(j.status);
      r.append(el("b", "", j.name), el("span", "chip " + (done ? "good" : notOurs ? "bad" : "warn"), j.status));
      if (j.done) r.append(el("p", "", j.done));
      jobs.append(r);
    }
    const lines = list2.map((j) => j.player).filter(Boolean);
    const allDone = list2.every((j) => /^done|^not ours/i.test(j.status));
    if (lines.length) {
      const use = el("button", "btn small", allDone ? "Use their player lines as the reply + mark Fixed" : "Use their player lines as the reply");
      use.addEventListener("click", () => { replyBox.value = lines.join(" "); if (allDone) statusBox.value = "fixed"; replyBox.focus(); msg.hidden = false; msg.className = "note"; msg.textContent = "Filled in below - press Save to send the reply to the player."; });
      jobs.append(use);
    }
  }
  (async () => {
    const r = await window.api.ownerRoutes(b.id);
    list.replaceChildren();
    if (!r.ok) { list.append(el("div", "muted", "Couldn't work out the chats: " + r.error)); return; }
    info = r;
    const already = new Set((r.jobs || []).map((j) => j.slug));
    r.routes.forEach((x, i) => addRow(x.slug, x.name, x.why + (already.has(x.slug) ? " - already sent" : ""), i === 0 && !already.has(x.slug)));
    if (!r.routes.length) list.append(el("div", "muted", "No errors point anywhere and no addon was picked - choose the chat below."));
    const first = el("option", "", "Add another chat ..."); first.value = "";
    add.replaceChildren(first);
    for (const [slug, name] of Object.entries(r.chats)) { const o = el("option", "", name); o.value = slug; add.append(o); }
    add.value = "";
    showJobs(r.jobs);
    count();
  })();
  add.addEventListener("change", () => { if (add.value && info) { addRow(add.value, info.chats[add.value], "picked by you", true); add.value = ""; count(); } });
  go.addEventListener("click", async () => {
    const slugs = [...picked].filter(([, cb]) => cb.checked).map(([slug]) => slug);
    go.disabled = true; msg.hidden = false; msg.className = "note"; msg.textContent = "Sending ...";
    const r = await window.api.ownerSend(b.id, slugs);
    go.disabled = false;
    if (!r.ok) { msg.className = "note bad"; msg.textContent = "Couldn't send it: " + r.error; return; }
    const names = (l) => l.map((s2) => (info && info.chats[s2]) || s2).join(", ");
    msg.className = "note good";
    msg.textContent = (r.sent.length ? `Sent to ${names(r.sent)}. Open ${r.sent.length > 1 ? "those chats" : "that chat"} and say "check jobs".` : "")
      + (r.already.length ? ` Already in ${names(r.already)}'s jobs - not sent twice.` : "");
    const j = await window.api.ownerJobs(b.id); showJobs(j.jobs);
    loadTickets(true);
  });
  folder.addEventListener("click", () => window.api.ownerOpenJobs());
  return box;
}
$("#tixStatus").addEventListener("change", () => { tixOpen = 0; loadTickets(); });
$("#tixSearch").addEventListener("input", listTickets);
$("#tixExportAll").addEventListener("click", async () => {
  const b = $("#tixExportAll"); b.disabled = true; $("#tixMsg").textContent = "Exporting ...";
  const r = await window.api.ownerExportOpen();
  b.disabled = false;
  $("#tixMsg").textContent = r.ok ? `${r.count} ticket${r.count === 1 ? "" : "s"} exported; the list is copied.` : "Couldn't export: " + r.error;
});
$("#lightClose").addEventListener("click", () => { $("#lightbox").hidden = true; });
$("#lightbox").addEventListener("click", (e) => { if (e.target.id === "lightbox") $("#lightbox").hidden = true; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#lightbox").hidden) $("#lightbox").hidden = true; });
setInterval(() => { if (!$("#page-tickets").hidden) loadTickets(true); }, 30000);

// ------------------------------------------------------------------ collectors (the owner only)
// Who has the app open, who is playing, when they last played, their versions, addons and stats. Players never see it.
let colData = null, colOpen = "", colLoading = false;
const dur = (ms) => { const m = Math.round(ms / 60000); return m < 60 ? m + " min" : m < 1440 ? Math.floor(m / 60) + " h " + (m % 60) + " min" : Math.floor(m / 1440) + " d"; };
function colState(c) {
  if (c.playing) return { cls: "play", text: "Playing" + (c.playingSince ? " for " + dur(Date.now() - c.playingSince) : "") };
  if (c.online) return { cls: "on", text: "App open" + (c.inChat ? " · in chat" : "") };
  const last = Math.max(c.seen || 0, c.lastSync || 0);
  return { cls: "off", text: last ? "Last seen " + ago(last) : "Not seen with this version yet" };
}
async function loadCollectors(quiet) {
  if (colLoading) return;
  colLoading = true;
  if (!quiet && !colData) $("#colRows").replaceChildren(el("div", "empty", "Loading ..."));
  try {
    const r = await window.api.ownerCollectors();
    if (!r.ok) { $("#colRows").replaceChildren(el("div", "empty", r.owner === false ? "This PC isn't unlocked (dev portal -> Bug tickets card)." : "Couldn't load: " + r.error)); return; }
    colData = r;
    $("#colAt").textContent = "updated " + new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    $("#navCollectorsOn").textContent = r.totals.online ? String(r.totals.online) : "";
    renderColTiles(); listCollectors();
    if (colOpen) openCollector(colOpen, true); else colOverview();
  } finally { colLoading = false; }
}
function renderColTiles() {
  const t = colData.totals, box = $("#colTiles"); box.replaceChildren();
  const tile = (label, value, sub) => { const d = el("div", "card coltile"); d.append(el("span", "", label), el("b", "", fmt(value)), el("small", "", sub || "")); box.append(d); };
  tile("Playing now", t.playing, "game running");
  tile("App open", t.online, t.inChat + " in chat");
  tile("Active today", t.activeToday, t.activeWeek + " this week");
  tile("Collectors", t.collectors, "all time");
  tile("Entries today", t.entriesToday, fmt(t.entries) + " all time");
}
function listCollectors() {
  const f = $("#colFilter").value, q = $("#colSearch").value.trim().toLowerCase(), box = $("#colRows");
  box.replaceChildren();
  const day = Date.now() - 86400000, week = Date.now() - 7 * 86400000;
  for (const c of colData.collectors) {
    const last = Math.max(c.seen || 0, c.lastSync || 0);
    if (f === "online" && !c.online) continue;
    if (f === "playing" && !c.playing) continue;
    if (f === "today" && last < day) continue;
    if (f === "week" && last < week) continue;
    if (q && !`${c.nick} ${c.app} ${c.game} ${c.id}`.toLowerCase().includes(q)) continue;
    const st = colState(c);
    const b = el("button", "colrow" + (c.id === colOpen ? " on" : ""));
    const top = el("b"); top.append(el("i", "dot " + st.cls), document.createTextNode(c.nick));
    b.append(top, el("span", "num", fmt(c.entries)));
    b.append(el("small", "", st.text + (c.lastPlayed && !c.playing ? " · played " + ago(c.lastPlayed) : "") + (c.app ? " · app " + c.app : "")));
    b.addEventListener("click", () => openCollector(c.id));
    box.append(b);
  }
  if (!box.children.length) box.append(el("div", "empty", colData.collectors.length ? "Nobody matches." : "No collectors yet."));
}
function colOverview() {
  colOpen = ""; if (colData) listCollectors();
  const v = $("#colView"); v.replaceChildren();
  if (!colData) return;
  v.append(el("h2", "", "Overview"));
  const grid = el("div", "colgrid");
  const top = el("div"); top.append(el("h3", "", "Most used addons (switched on)"));
  const tl = el("div", "addonuse");
  const max = Math.max(1, ...colData.addons.map((a) => a.players));
  for (const a of colData.addons) {
    const r = el("div", "aurow"); const bar = el("i"); bar.style.width = (100 * a.players / max) + "%";
    r.append(el("span", "", (a.mine ? "★ " : "") + (a.t || a.n)), el("b", "", String(a.players)), bar);
    tl.append(r);
  }
  if (!colData.addons.length) tl.append(el("div", "muted", "No addon lists yet - they come in as collectors open ForeverDB Sync 1.0.22."));
  top.append(tl);
  const vers = el("div");
  const list = (title, obj) => { vers.append(el("h3", "", title)); const ul = el("div", "verlist"); for (const [k, n] of Object.entries(obj).sort((a, b) => b[1] - a[1])) { const r = el("div"); r.append(el("span", "", k), el("b", "", String(n))); ul.append(r); } if (!ul.children.length) ul.append(el("div", "muted", "-")); vers.append(ul); };
  list("App versions", colData.apps); list("Game versions", colData.games);
  grid.append(top, vers); v.append(grid);
}
const cfact = (label, value) => { const d = el("div"); d.append(el("span", "", label), el("b", "", value == null || value === "" ? "-" : String(value))); return d; };
async function openCollector(id, quiet) {
  colOpen = id; listCollectors();
  const v = $("#colView");
  if (!quiet) v.replaceChildren(el("div", "empty", "Loading ..."));
  const r = await window.api.ownerCollector(id);
  if (colOpen !== id) return;
  if (!r.ok) { v.replaceChildren(el("div", "empty", "Couldn't load: " + r.error)); return; }
  const c = r.collector, st = colState(c);
  const keepScroll = v.scrollTop;
  v.replaceChildren();
  const head = el("div", "tkhead"); head.append(el("h2", "", c.nick));
  const dmb = el("button", "btn", "Message"); dmb.addEventListener("click", () => { go("messages"); loadMessages(c.id); });
  head.append(dmb); v.append(head);
  const chips = el("div", "chips");
  chips.append(el("span", "chip " + (st.cls === "play" ? "good" : st.cls === "on" ? "warn" : ""), st.text));
  if (c.tester) chips.append(el("span", "chip", "Tester"));
  if (c.owner) chips.append(el("span", "chip", "Owner"));
  if (c.muted) chips.append(el("span", "chip bad", "Muted in chat"));
  v.append(chips);
  const facts = el("div", "facts");
  const when = (t) => (t ? new Date(t).toLocaleString() + " (" + ago(t) + ")" : "-");
  facts.append(cfact("Last played", c.playing ? "now" : when(c.lastPlayed)), cfact("App last open", c.online ? "now" : when(c.seen)),
    cfact("Joined", when(c.joined)), cfact("App version", c.app), cfact("Game version", c.game), cfact("System", c.os + (c.wowFound ? "" : " · game folder not set")),
    cfact("Entries sent", fmt(c.entries) + " (" + (100 * c.share).toFixed(1) + "% of all)"), cfact("Syncs", fmt(c.syncs) + " (" + c.syncsToday + " today)"),
    cfact("Entries today", fmt(c.entriesToday)), cfact("Last sync", when(c.lastSync)), cfact("Bug reports", c.bugs), cfact("Chat messages", c.chats));
  v.append(facts);
  // what they sent, table by table
  const tables = Object.entries(c.perTable || {}).sort((a, b) => b[1] - a[1]);
  v.append(el("h3", "", "What they sent (" + tables.length + " tables)"));
  const tb = el("div", "tblchips");
  for (const [t, n] of tables.slice(0, 40)) { const x = el("span", "chip"); x.append(el("b", "", t), document.createTextNode(" " + fmt(n))); tb.append(x); }
  if (!tables.length) tb.append(el("span", "muted", "Nothing yet."));
  v.append(tb);
  // addons
  const ads = (c.addons || []).slice().sort((a, b) => (b.mine - a.mine) || (b.on - a.on) || a.n.localeCompare(b.n));
  v.append(el("h3", "", `Addons (${c.addonsOn} on, ${ads.length} installed)` + (c.addonsAt ? " · list from " + ago(c.addonsAt) : "")));
  const al = el("div", "addonlist2");
  for (const a of ads) { const r = el("div", "ad" + (a.on ? "" : " off")); r.append(el("span", "", (a.mine ? "★ " : "") + (a.t || a.n)), el("small", "", (a.v || "") + (a.on ? "" : " · off"))); al.append(r); }
  if (!ads.length) al.append(el("div", "muted", "No addon list yet (comes with ForeverDB Sync 1.0.22)."));
  v.append(al);
  // recent syncs + their tickets
  v.append(el("h3", "", "Recent syncs"));
  const rs = el("div", "verlist");
  for (const x of c.recent || []) { const r = el("div"); r.append(el("span", "", new Date(x.at).toLocaleString()), el("b", "", "+" + fmt(x.entries))); rs.append(r); }
  if (!(c.recent || []).length) rs.append(el("div", "muted", "None."));
  v.append(rs);
  if ((c.tickets || []).length) {
    v.append(el("h3", "", "Their bug reports"));
    const tk = el("div", "verlist");
    for (const t of c.tickets) { const r = el("div"); const a = el("button", "linkbtn", "#" + t.id + " " + t.title); a.addEventListener("click", () => { go("tickets"); openTicket(t.id); }); r.append(a, chipFor(t.status)); tk.append(r); }
    v.append(tk);
  }
  v.scrollTop = quiet ? keepScroll : 0;
}
$("#colFilter").addEventListener("change", () => colData && listCollectors());
$("#colSearch").addEventListener("input", () => colData && listCollectors());
$("#colOverview").addEventListener("click", colOverview);
setInterval(() => { if (!$("#page-collectors").hidden) loadCollectors(true); }, 120000);   // the server works it out once a minute anyway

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
  // bug reports: waiting count for everyone, the owner's ticket tab + count
  const waitingBugs = ((s.bugs && s.bugs.waiting) || []).length;
  $("#navReports").textContent = waitingBugs ? String(waitingBugs) : "";
  // "Send now" on the dashboard while bug reports wait (user, 2026-12-13)
  $("#bugBar").hidden = !waitingBugs;
  if (waitingBugs) {
    const refused = s.bugs.waiting.filter((r) => r.refused).length, retry = s.bugs.waiting.filter((r) => r.retry).length;
    const why = [refused ? `${refused} refused by the server` : "", retry ? `${retry} not sent yet, trying again` : ""].filter(Boolean).join(", ");
    $("#bugBarText").textContent = `${waitingBugs} bug report${waitingBugs === 1 ? " is" : "s are"} waiting to be sent` + (why ? ` (${why}; see Bug reports)` : "") + ".";
    $("#bugBarSend").disabled = s.status.syncing;
    $("#bugBarSend").textContent = s.status.syncing ? "Sending ..." : "Send now";
  }
  ownerTab();
  renderReports();
  renderBell();
  if (typeof testingNav === "function") testingNav();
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
// how many are online isn't shown to players any more (privacy, 2026-12-12); the owner's stats page has it
function setOnline() { $("#chatOnline").textContent = ""; $("#chatOnline2").textContent = ""; $("#navOnline").textContent = ""; }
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
// "Send now" for waiting bug reports: the same sync (reports go first in every sync)
for (const id of ["#bugBarSend", "#repSendNow"]) $(id).addEventListener("click", async () => { state = await window.api.syncNow(); render(); refreshOnline(); });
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

// after every script of the page has run (talk.js comes after this file)
document.addEventListener("DOMContentLoaded", async function start() {
  $("#demo").hidden = !window.DEMO;
  state = await window.api.state();
  render();
  window.api.onState((s) => {
    const was = state && state.dev && state.dev.busy, before = JSON.stringify(state && state.dev);
    state = s; render();
    // redraw the portal only when its own state changed (redrawing on every app update would eat clicks)
    if (devPageOpen() && was && !(s.dev && s.dev.busy)) loadDevRepos(true);
    else if (devPageOpen() && before !== JSON.stringify(s.dev)) renderDev();
  });
  if (window.api.onGo) window.api.onGo((page, id) => { if (TITLES[page]) { go(page); if (page === "tickets" && id) openTicket(id); if (page === "reports" && id) openReport(id); if (page === "messages" && id) loadMessages(id); if (page === "testing" && id) setTimeout(() => { tstView = id === "routes" ? "routes" : "fails"; loadTesting(false).then(() => { if (id === "routes") { tstRouteOpen = ""; const f = ((tst && tst.routes) || {}).list; if (f && f[0]) openRoute(f[0].id); renderTestingList(); } else openTest(id); }); }, 50); } });
  refreshOnline(); setInterval(refreshOnline, 5 * 60000);
  setInterval(render, 60000);
  connectChat();
  window.api.dbOverview().then((d) => { if (d.ok) { dbInfo = null; loadDatabase(); } });
  const want = new URLSearchParams(location.search).get("page"); if (want && TITLES[want]) go(want);
});
