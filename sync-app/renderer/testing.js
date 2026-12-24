// 1.0.31: Testing (CC Tester addon, requests-sync-app.md R-1, 2026-12-24). Testers and the owner only.
// Uses app.js's helpers ($, el, ago, fmt, state, go). Testers' words are shown as text only (textContent).
"use strict";

let tst = null, tstView = "todo", tstOpen = "", tstSig = "", tstDraft = null;
const KIND = { new: "New", change: "Changed", fix: "Fixed" }, PRIO = { 1: "Important", 2: "Normal", 3: "When you can" };
const tstPage = () => !$("#page-testing").hidden;
const isOwner = () => !!(tst && tst.role === "owner");
const curOf = (t) => ((tst.by || {})[t.id] || []).filter((r) => r.rev === t.rev);
const mineOf = (t) => curOf(t).find((r) => r.me);
const failsOf = (t) => curOf(t).filter((r) => r.r !== "ok" && !(r.void && r.hidden));
const tWhen = (sec) => (sec ? ago(sec * 1000) : "");
const money = (pts, places) => "$" + ((Number(pts) || 0) * ((tst && tst.cents) || 1.27336) / 100).toFixed(places || 2);
const ptsText = (n) => fmt(n) + " point" + (n === 1 ? "" : "s");
const sidePage = () => tstView === "board" || tstView === "earn";

// the sidebar tab and its number (testers: tests still to do; the owner: "Not working" answers)
function testingNav() {
  const s = (state && state.testing) || {};
  $("#navTesting").hidden = !s.role;
  const c = $("#navTestCount");
  const n = s.role === "owner" ? s.fails || 0 : s.toTest || 0;
  c.hidden = !n; c.textContent = String(n);
  c.classList.toggle("bad", s.role === "owner" && n > 0);
  if (tstPage() && !s.role) go("dashboard");
}

async function loadTesting(refresh) {
  const r = await window.api.testing(!!refresh);
  tst = r;
  if (!tst.role) {
    $("#tstRows").replaceChildren(el("div", "empty", "This PC isn't signed in as a tester. Sign in to the dev portal (Ctrl+Alt+Shift+D) first."));
    $("#tstView").replaceChildren(el("div", "empty", "Only testers see the tests."));
    return;
  }
  if (isOwner() && tstView === "todo" && !tstSig) tstView = "fails";
  const sig = JSON.stringify([tst.list, tst.by]);
  const changed = sig !== tstSig; tstSig = sig;
  renderTestingList();
  if (tstOpen && changed && !typing()) openTest(tstOpen, true);
  else if (!tstOpen) { const first = rowsFor(tstView)[0]; if (tstView === "board") renderBoard(); else if (tstView === "earn") renderEarnings(); else if (first) openTest(first.id); }
}
const typing = () => { const a = document.activeElement; return !!(a && a.closest && a.closest("#tstView") && (a.tagName === "TEXTAREA" || a.tagName === "INPUT")) || !!(tstDraft && tstDraft.dirty); };

function rowsFor(view) {
  if (!tst) return [];
  const addon = $("#tstAddon").value, q = $("#tstSearch").value.trim().toLowerCase();
  let list = (tst.list || []).filter((t) => (!addon || t.a === addon) && (!q || `${t.t} ${t.n} ${t.id} ${t.needs} ${t.x}`.toLowerCase().includes(q)));
  if (view === "fails") list = list.filter((t) => !t.closed && failsOf(t).length).sort((a, b) => Math.max(...failsOf(b).map((r) => r.at)) - Math.max(...failsOf(a).map((r) => r.at)));
  else if (view === "todo") list = list.filter((t) => !t.closed && !mineOf(t)).sort((a, b) => a.p - b.p || b.d - a.d);
  else if (view === "done") list = list.filter((t) => mineOf(t) || t.closed).sort((a, b) => ((mineOf(b) || {}).at || 0) - ((mineOf(a) || {}).at || 0) || a.closed - b.closed);
  return list;
}
function renderTestingList() {
  // counts on the tabs, the addon filter, the owner's problems
  const all = tst.list || [];
  $("#tstFailsTab").hidden = !isOwner();
  if (!isOwner() && tstView === "fails") tstView = "todo";
  const keep = { addon: $("#tstAddon").value, q: $("#tstSearch").value };
  $("#tstFailsN").textContent = String(all.filter((t) => !t.closed && failsOf(t).length).length || "");
  $("#tstTodoN").textContent = String(all.filter((t) => !t.closed && !mineOf(t)).length || "");
  $("#tstDoneN").textContent = String(all.filter((t) => mineOf(t)).length || "");
  $$("#tstViews button").forEach((b) => { const on = b.dataset.view === tstView; b.classList.toggle("on", on); b.setAttribute("aria-selected", on ? "true" : "false"); });
  const addons = [...new Map(all.map((t) => [t.a, t.n])).entries()].sort((a, b) => String(a[1]).localeCompare(String(b[1])));
  const sel = $("#tstAddon");
  if (sel.options.length - 1 !== addons.length || addons.some(([a], i) => sel.options[i + 1].value !== a)) {
    sel.replaceChildren(el("option", "", "Every addon")); sel.options[0].value = "";
    for (const [a, n] of addons) { const o = el("option", "", n); o.value = a; sel.append(o); }
    sel.value = addons.some(([a]) => a === keep.addon) ? keep.addon : "";
  }
  const me = tst.me || {};
  $("#tstMe").textContent = me.name ? `${me.name} · ${fmt(me.points || 0)} point${me.points === 1 ? "" : "s"}` : "";
  $("#tstAt").textContent = tst.error ? tst.error : tst.checked ? "Checked " + ago(tst.checked) + (tst.waiting ? ` · ${tst.waiting} answer${tst.waiting === 1 ? "" : "s"} waiting to send` : "") : "";
  $("#tstAt").className = tst.error ? "muted bad" : "muted";
  $("#tstOpenDir").hidden = !isOwner();
  const warn = $("#tstWarn"); warn.replaceChildren();
  if (isOwner() && (tst.problems || []).length) {
    warn.append(el("b", "", (tst.problems.length === 1 ? "A test list has" : tst.problems.length + " test lists have") + " a problem - testers keep the last good copy:"));
    for (const p of tst.problems) warn.append(el("p", "", p.error + (p.kept ? "" : " (no good copy yet: its tests aren't sent)")));
  } else if (isOwner() && tst.missingDir) warn.append(el("p", "", "No _Testing folder yet in Documents\\ForeverDB Bug Tickets - the chats put their tests-<slug>.json there."));
  if (!tst.installed) warn.append(el("p", "", "The CC Tester addon isn't in this PC's game folder, so nothing is written into the game. You can still answer here."));
  warn.hidden = !warn.children.length;

  const box = $("#tstRows"); box.replaceChildren();
  if (sidePage()) { box.append(el("div", "empty", tstView === "earn" ? "Your earnings are on the right." : "The board is on the right.")); return; }
  const rows = rowsFor(tstView);
  for (const t of rows) {
    const b = el("button", "tix" + (t.id === tstOpen ? " on" : "") + (t.closed ? " closed" : ""));
    const top = el("b"); const dot = el("i", "dotsev sev" + (4 - t.p)); dot.title = PRIO[t.p]; top.append(dot, document.createTextNode(t.t));
    const right = el("span");
    const mine = mineOf(t), fails = failsOf(t).length;
    if (tstView === "fails") right.append(el("span", "chip bad", fails + " not working"));
    else if (t.closed) right.append(el("span", "chip", "Closed"));
    else if (mine) right.append(el("span", "chip " + (mine.r === "ok" ? "good" : "bad"), mine.r === "ok" ? "Working" : "Not working"));
    else right.append(el("span", "chip warn", ptsText(t.w || 1)));
    b.append(top, right);
    const n = curOf(t).length;
    b.append(el("small", "", `${t.n}${t.v ? " " + t.v : ""} · ${KIND[t.k] || ""} · about ${t.m || 5} min${t.needs ? " · needs: " + t.needs : ""}${n ? ` · ${n} answer${n === 1 ? "" : "s"}` : ""}`));
    b.addEventListener("click", () => openTest(t.id));
    box.append(b);
  }
  if (!rows.length) {
    const msg = { fails: "Nothing is marked Not working. Nice.", todo: "Nothing left to test. New tests show up here by themselves.", done: "You haven't answered a test yet." }[tstView];
    box.append(el("div", "empty", (tst.list || []).length ? ($("#tstSearch").value || $("#tstAddon").value ? "No test matches." : msg) : "No tests yet."));
  }
}

function openTest(id, keepDraft) {
  const t = (tst.list || []).find((x) => x.id === id);
  if (!t) { tstOpen = ""; $("#tstView").replaceChildren(el("div", "empty", "Pick a test on the left.")); return; }
  if (tstOpen !== id || !keepDraft) tstDraft = null;
  tstOpen = id;
  $$("#tstRows .tix").forEach((b, i) => b.classList.toggle("on", rowsFor(tstView)[i] && rowsFor(tstView)[i].id === id));
  const v = $("#tstView"); v.replaceChildren(); v.scrollTop = 0;
  const head = el("div", "tkhead"); head.append(el("h2", "", t.t)); v.append(head);
  const chips = el("div", "chips");
  chips.append(el("span", "chip good", ptsText(t.w || 1) + " (" + money(t.w || 1, 3) + ")"), el("span", "chip", t.n + (t.v ? " " + t.v : "")), el("span", "chip warn", KIND[t.k] || t.k), el("span", "chip " + (t.p === 1 ? "bad" : ""), PRIO[t.p]));
  if (t.closed) chips.append(el("span", "chip", t.byOwner ? "Closed by you" : "Closed"));
  if (t.rev > 1) chips.append(el("span", "chip", "Try " + t.rev + " (changed since the last try)"));
  v.append(chips);
  const DIFF = ["", "just look", "a few steps", "a dungeon or some know-how", "hard to set up", "a raid or very hard"], TRAV = ["anywhere", "a town or nearby", "another zone or a dungeon", "far away"], GRP = ["alone", "needs others", "needs a raid"];
  v.append(el("p", "muted", `About ${t.m || 5} minutes · ${DIFF[t.h || 1] || ""} · ${TRAV[t.g || 0] || ""} · ${GRP[t.o || 0] || ""}`));
  if (t.needs) v.append(el("h3", "", "You need"), el("p", "", t.needs));
  v.append(el("h3", "", "Steps"));
  const ol = el("ol", "steps"); for (const s of t.s || []) ol.append(el("li", "", s)); v.append(ol);
  v.append(el("h3", "", "What should happen"), el("div", "said", t.x));

  const cur = curOf(t).slice().sort((a, b) => (a.r === "ok") - (b.r === "ok") || b.at - a.at);
  v.append(el("h3", "", cur.length ? `Answers (${cur.filter((r) => r.r === "ok").length} working, ${cur.filter((r) => r.r !== "ok").length} not working)` : "Answers"));
  const ans = el("div", "answers");
  for (const r of cur) ans.append(answerCard(r));
  if (!cur.length) ans.append(el("p", "muted", "Nobody has tried this yet."));
  v.append(ans);
  if (isOwner()) {
    const older = ((tst.by || {})[t.id] || []).filter((r) => r.rev !== t.rev);
    if (older.length) {
      const d = el("details", "errs"); d.append(el("summary", "", `${older.length} answer${older.length === 1 ? "" : "s"} to earlier tries`));
      const box = el("div", "answers"); box.style.padding = "10px"; for (const r of older) box.append(answerCard(r)); d.append(box); v.append(d);
    }
  }
  v.append(answerBox(t));
  if (isOwner()) v.append(ownerBox(t));
}
function answerCard(r) {
  const c = el("div", "answer" + (r.r === "ok" ? "" : " fail") + (r.me ? " me" : ""));
  const who = el("div", "who");
  who.append(el("b", "", r.w + (r.me ? " (you)" : "")), el("span", "chip " + (r.r === "ok" ? "good" : "bad"), r.r === "ok" ? "Working" : "Not working"));
  if (r.u === 1) who.append(el("span", "", "👍")); else if (r.u === -1) who.append(el("span", "", "👎"));
  const bits = [tWhen(r.at), r.av ? "addon " + r.av : "", r.cl ? (r.lv ? "level " + r.lv + " " : "") + r.cl.charAt(0) + r.cl.slice(1).toLowerCase() : "", r.src === "app" ? "answered in the app" : "", r.rev && tst && (tst.list || []).find((t) => t.id === tstOpen && t.rev !== r.rev) ? "try " + r.rev : ""].filter(Boolean);
  who.append(el("span", "", bits.join(" · ")));
  if (typeof r.p === "number" && !r.void) who.append(el("span", "pts", "+" + ptsText(r.p)));
  c.append(who);
  if (r.x) c.append(el("div", "words", r.x));
  if (isOwner()) c.append(voidControls(r));
  return c;
}
// the owner: void a junk answer (its points go, the game shows it refused) or lift the void
function voidControls(r) {
  const row = el("div", "voidrow");
  const t = (tst.list || []).find((x) => x.id === tstOpen);
  if (!t) return row;
  const say = el("span", "muted");
  if (r.void) {
    row.append(el("span", "chip bad", "Voided: " + r.void + (r.hidden ? "" : " (a changed answer since - earns 0)") + " · was " + ptsText(r.pts || 0)));
    const lift = el("button", "btn ghost", "Lift the void");
    lift.addEventListener("click", async () => { lift.disabled = true; const x = await window.api.testingVoid(r.w, t.id, r.rev, null); if (!x.ok) { lift.disabled = false; say.textContent = "Didn't work: " + x.error; return; } tst = x; tstSig = JSON.stringify([tst.list, tst.by]); renderTestingList(); openTest(t.id); });
    row.append(lift, say);
    return row;
  }
  const btn = el("button", "btn ghost", "Void");
  btn.title = "A junk answer: its points go and the tester sees it refused";
  btn.addEventListener("click", () => {
    btn.hidden = true;
    const why = el("input", "in grow"); why.placeholder = "Why (the tester sees this)"; why.maxLength = 120; why.setAttribute("aria-label", "Why this answer is voided");
    const go2 = el("button", "btn", "Void it"), no = el("button", "btn ghost", "Cancel");
    no.addEventListener("click", () => { why.remove(); go2.remove(); no.remove(); btn.hidden = false; });
    go2.addEventListener("click", async () => {
      if (!why.value.trim()) { why.focus(); say.textContent = "Write a reason first."; return; }
      go2.disabled = true;
      const x = await window.api.testingVoid(r.w, t.id, r.rev, why.value.trim());
      if (!x.ok) { go2.disabled = false; say.textContent = "Didn't work: " + x.error; return; }
      tst = x; tstSig = JSON.stringify([tst.list, tst.by]); renderTestingList(); openTest(t.id);
    });
    row.prepend(why); row.append(go2, no); why.focus();
  });
  row.append(btn, say);
  return row;
}
function answerBox(t) {
  const mine = mineOf(t);
  if (!tstDraft) tstDraft = { r: mine ? mine.r : "", u: mine ? mine.u || 0 : 0, x: mine ? mine.x || "" : "", dirty: false };
  const d = tstDraft;
  const box = el("div", "answerbox");
  box.append(el("h3", "", mine ? "Your answer (change it any time - the points stay the same)" : "Your answer"));
  const pick = el("div", "pick");
  const bOk = el("button", "btn good", "Working"), bFail = el("button", "btn bad", "Not working"), bUp = el("button", "btn thumb", "👍"), bDown = el("button", "btn thumb", "👎");
  bUp.setAttribute("aria-label", "Thumbs up"); bDown.setAttribute("aria-label", "Thumbs down");
  const paint = () => {
    bOk.classList.toggle("on", d.r === "ok"); bFail.classList.toggle("on", d.r === "fail"); bUp.classList.toggle("on", d.u === 1); bDown.classList.toggle("on", d.u === -1);
    for (const [b, on] of [[bOk, d.r === "ok"], [bFail, d.r === "fail"], [bUp, d.u === 1], [bDown, d.u === -1]]) b.setAttribute("aria-pressed", on ? "true" : "false");
  };
  bOk.addEventListener("click", () => { d.r = "ok"; d.dirty = true; paint(); });
  bFail.addEventListener("click", () => { d.r = "fail"; d.dirty = true; paint(); });
  bUp.addEventListener("click", () => { d.u = d.u === 1 ? 0 : 1; d.dirty = true; paint(); });
  bDown.addEventListener("click", () => { d.u = d.u === -1 ? 0 : -1; d.dirty = true; paint(); });
  pick.append(bOk, bFail, bUp, bDown); paint();
  const ta = el("textarea"); ta.maxLength = 1000; ta.placeholder = "What happened? (optional, up to 1000 letters)"; ta.value = d.x; ta.setAttribute("aria-label", "Your feedback");
  ta.addEventListener("input", () => { d.x = ta.value; d.dirty = true; });
  const row = el("div", "tkactions");
  const save = el("button", "btn primary", mine ? "Save my answer" : "Send my answer"), msg = el("p", "note");
  msg.hidden = true;
  save.addEventListener("click", async () => {
    if (!d.r) { msg.hidden = false; msg.className = "note bad"; msg.textContent = "Choose Working or Not working first."; return; }
    save.disabled = true; msg.hidden = false; msg.className = "note"; msg.textContent = "Sending ...";
    const r = await window.api.testingAnswer(t.id, t.rev, d.r, d.u, d.x);
    save.disabled = false;
    if (!r.ok) { msg.className = "note bad"; msg.textContent = "Not sent: " + r.error; return; }
    tst = r; tstSig = JSON.stringify([tst.list, tst.by]); tstDraft = null;
    const waiting = r.waiting > 0;
    renderTestingList(); openTest(t.id);
    const m2 = $("#tstView .answerbox .note"); if (m2) { m2.hidden = false; m2.className = "note"; m2.textContent = waiting ? "Saved here - it goes out when the server can be reached." : "Sent. It shows in the game after a /reload."; }
  });
  row.append(save, msg);
  if (t.closed) box.append(el("p", "muted", "This test is closed, but your answer still counts."));
  box.append(pick, ta, row);
  return box;
}
function ownerBox(t) {
  const box = el("div", "answerbox");
  box.append(el("h3", "", "For you"));
  const row = el("div", "tkactions");
  const msg = el("p", "note"); msg.hidden = true;
  const say = (text, bad) => { msg.hidden = false; msg.className = "note" + (bad ? " bad" : ""); msg.textContent = text; };
  const close = el("button", "btn", t.closed ? "Reopen" : "Close test");
  close.title = t.closed ? "Testers see it again" : "Testers stop seeing it as to test (answers and points stay)";
  close.addEventListener("click", async () => {
    close.disabled = true; say(t.closed ? "Reopening ..." : "Closing ...");
    const r = await window.api.testingClose(t.id, !t.closed);
    close.disabled = false;
    if (!r.ok) return say("Didn't work: " + r.error, true);
    tst = r; tstSig = JSON.stringify([tst.list, tst.by]); renderTestingList(); openTest(t.id);
  });
  row.append(close);
  if (t.byOwner) {
    const follow = el("button", "btn ghost", "Follow the chat's file");
    follow.title = "Open or closed as " + "tests-" + t.a + ".json says";
    follow.addEventListener("click", async () => { const r = await window.api.testingClose(t.id, null); if (!r.ok) return say("Didn't work: " + r.error, true); tst = r; tstSig = JSON.stringify([tst.list, tst.by]); renderTestingList(); openTest(t.id); });
    row.append(follow);
  }
  if (failsOf(t).length) {
    const send = el("button", "btn primary", "Send to Claude");
    send.title = "Writes a job into _Chat Jobs\\jobs-" + t.a + ".md with what the testers said";
    send.addEventListener("click", async () => {
      send.disabled = true; say("Writing the job ...");
      const r = await window.api.testingSend(t.id);
      send.disabled = false;
      if (!r.ok) return say("Not sent: " + r.error, true);
      say(r.already ? "Already in " + r.file + " - the chat has it." : "Sent: a new job in " + r.file + ". Tell that chat to check its jobs.");
    });
    row.append(send);
  }
  row.append(msg);
  box.append(row);
  box.append(el("p", "muted", `From tests-${t.a}.json (id ${t.id}). Every answer is in _Testing\\results-${t.a}.json for that chat.`));
  return box;
}
function renderBoard() {
  const v = $("#tstView"); v.replaceChildren(); tstOpen = "";
  v.append(el("div", "tkhead")); v.firstChild.append(el("h2", "", "Testers"));
  v.append(el("p", "muted", "Every test you answer earns what it is worth (harder, longer or farther tests are worth more). Changing an answer keeps the same points; when a test changes (a new try), answering it again earns again."));
  const board = (tst && tst.board) || [];
  if (!board.length) { v.append(el("div", "empty", "Nobody has answered a test yet.")); return; }
  const tbl = el("table", "tboard");
  const hr = el("tr"); for (const [h, n] of [["#", 1], ["Tester", 0], ["Points", 1], ["Earned", 1], ["Working", 1], ["Not working", 1], ["Last test", 0]]) { const th = el("th", n ? "n" : "", h); hr.append(th); }
  const thead = el("thead"); thead.append(hr); tbl.append(thead);
  const tb = el("tbody");
  board.forEach((b, i) => {
    const tr = el("tr", b.me ? "me" : "");
    const name = el("td"); name.append(el("b", "", b.w + (b.me ? " (you)" : "")));
    tr.append(el("td", "n", String(i + 1)), name, el("td", "n", fmt(b.p)), el("td", "n", money(b.p)), el("td", "n", fmt(b.ok)), el("td", "n", fmt(b.fail)), el("td", "", tWhen(b.at)));
    tb.append(tr);
  });
  tbl.append(tb); v.append(tbl);
}

function renderEarnings() {
  const v = $("#tstView"); v.replaceChildren(); tstOpen = "";
  const board = (tst && tst.board) || [], earned = (tst && tst.earned) || {}, me = (tst && tst.me) || {};
  const all = board.reduce((n, b) => n + (b.p || 0), 0);
  const head = el("div", "tkhead"); head.append(el("h2", "", "Earnings")); v.append(head);
  v.append(el("p", "muted", `A point is worth ${((tst && tst.cents) || 1.27336)} cents. Voided answers earn nothing.`));
  const facts = el("div", "facts");
  if (!isOwner() || me.points) facts.append(fact("You", `${money(me.points || 0)} · ${ptsText(me.points || 0)}`));
  facts.append(fact("Every tester together", `${money(all)} · ${ptsText(all)}`));
  v.append(facts);
  const list = (rows, title) => {
    v.append(el("h3", "", title));
    if (!rows.length) { v.append(el("p", "muted", "Nothing yet.")); return; }
    const tbl = el("table", "tboard"), hr = el("tr");
    for (const [h, n] of [["Test", 0], ["Addon", 0], ["Answered", 0], ["Points", 1], ["Earned", 1]]) hr.append(el("th", n ? "n" : "", h));
    const th = el("thead"); th.append(hr); tbl.append(th);
    const tb = el("tbody");
    for (const e of rows) {
      const tr = el("tr"); tr.append(el("td", "", e.t + (e.rev > 1 ? " (try " + e.rev + ")" : "")), el("td", "", e.n || ""), el("td", "", tWhen(e.at)), el("td", "n", fmt(e.p)), el("td", "n", money(e.p, 3)));
      tb.append(tr);
    }
    tbl.append(tb); v.append(tbl);
  };
  if (isOwner()) {
    for (const b of board) list(earned[b.w] || [], `${b.w}${b.me ? " (you)" : ""} - ${money(b.p)} (${ptsText(b.p)})`);
  } else list(earned[me.name] || [], "Your tests");
}
$$("#tstViews button").forEach((b) => b.addEventListener("click", () => {
  tstView = b.dataset.view; tstOpen = ""; tstDraft = null;
  renderTestingList();
  if (tstView === "board") renderBoard();
  else if (tstView === "earn") renderEarnings();
  else { const first = rowsFor(tstView)[0]; if (first) openTest(first.id); else $("#tstView").replaceChildren(el("div", "empty", "Pick a test on the left.")); }
}));
$("#tstAddon").addEventListener("change", () => renderTestingList());
$("#tstSearch").addEventListener("input", () => renderTestingList());
$("#tstRefresh").addEventListener("click", async () => { $("#tstAt").textContent = "Checking ..."; await loadTesting(true); });
$("#tstOpenDir").addEventListener("click", () => window.api.testingOpenDir());
// while the page is open it keeps itself up to date (the app checks every 30 seconds)
setInterval(() => { if (tstPage()) loadTesting(false); }, 30000);
