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
// money: totals only, in dollars and cents (Jeffrey 2026-12-24: no rates on screen, round to the nearest cent)
const money = (pts) => "$" + (Math.round((Number(pts) || 0) * ((tst && tst.cents) || 0.0528374)) / 100).toFixed(2);
const ptsText = (n) => fmt(n) + " point" + (n === 1 ? "" : "s");
const sidePage = () => tstView === "board" || tstView === "earn";
const waitKey = (x) => x.w + "|" + x.id + "|" + x.rev;
let tstWaitOpen = "";

// the sidebar tab and its number (testers: tests still to do; the owner: "Not working" answers)
function testingNav() {
  const s = (state && state.testing) || {};
  $("#navTesting").hidden = !s.role;
  const c = $("#navTestCount");
  const n = s.role === "owner" ? (s.fails || 0) + (s.waitN || 0) : s.toTest || 0;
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
  if (isOwner() && tstView === "todo" && !tstSig) tstView = (tst.waiting || []).length ? "waitok" : "fails";
  const sig = JSON.stringify([tst.list, tst.by, tst.waiting, tst.routes]);
  const changed = sig !== tstSig; tstSig = sig;
  renderTestingList();
  if (tstOpen && changed && !typing()) openTest(tstOpen, true);
  else if (tstView === "routes") { if (changed && !typing()) { const l = (tst.routes || {}).list || []; const k = l.some((e) => e.id === tstRouteOpen) ? tstRouteOpen : l[0] && l[0].id; if (k) openRoute(k); else $("#tstView").replaceChildren(el("div", "empty", "No changed farming routes waiting.")); } }
  else if (tstView === "waitok") { if (changed && !typing()) { const k = (tst.waiting || []).some((e) => waitKey(e) === tstWaitOpen) ? tstWaitOpen : (tst.waiting || [])[0] && waitKey(tst.waiting[0]); if (k) openWaiting(k); } }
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
  $("#tstWaitTab").hidden = !isOwner();
  $("#tstRoutesTab").hidden = !isOwner();
  $("#tstRoutesN").textContent = String(((tst.routes || {}).list || []).length || "");
  if (!isOwner() && tstView === "routes") tstView = "todo";
  $("#tstWaitN").textContent = String((tst.waiting || []).length || "");
  if (!isOwner() && tstView === "waitok") tstView = "todo";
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
  $("#tstAt").textContent = tst.error ? tst.error : tst.checked ? "Checked " + ago(tst.checked) + (tst.toSend ? ` · ${tst.toSend} answer${tst.toSend === 1 ? "" : "s"} waiting to send` : "") : "";
  $("#tstAt").className = tst.error ? "muted bad" : "muted";
  $("#tstOpenDir").hidden = !isOwner();
  const warn = $("#tstWarn"); warn.replaceChildren();
  if (isOwner() && (tst.problems || []).length) {
    warn.append(el("b", "", (tst.problems.length === 1 ? "A test list has" : tst.problems.length + " test lists have") + " a problem - testers keep the last good copy:"));
    for (const p of tst.problems) warn.append(el("p", "", p.error + (p.kept ? "" : " (no good copy yet: its tests aren't sent)")));
  } else if (isOwner() && tst.missingDir) warn.append(el("p", "", "No _Testing folder yet in Documents\\ForeverDB Bug Tickets - the chats put their tests-<slug>.json there."));
  if (!tst.installed) warn.append(el("p", "", "The Guinea Pig addon (formerly CC Tester) isn't in this PC's game folder, so nothing is written into the game. You can still answer here."));
  warn.hidden = !warn.children.length;

  const box = $("#tstRows"); box.replaceChildren();
  if (sidePage()) { box.append(el("div", "empty", tstView === "earn" ? "Your earnings are on the right." : "The board is on the right.")); return; }
  if (tstView === "routes") {
    const q = $("#tstSearch").value.trim().toLowerCase();
    const rs = ((tst.routes || {}).list || []).filter((x) => !q || `${x.name} ${x.zone} ${x.w}`.toLowerCase().includes(q));
    for (const x of rs) {
      const b = el("button", "tix" + (x.id === tstRouteOpen ? " on" : ""));
      b.append(el("b", "", (x.name || "Farming route") + (x.zone ? " - " + x.zone : "")), el("span", "chip warn", "Waiting"));
      b.append(el("small", "", `${x.w} · ${x.stops} stops, ${fmt(x.len)} yards (was ${x.wasstops} stops, ${fmt(x.waslen)} yards) · ${tWhen(Math.floor(x.recv / 1000))}`));
      b.addEventListener("click", () => openRoute(x.id));
      box.append(b);
    }
    if (!rs.length) box.append(el("div", "empty", ((tst.routes || {}).list || []).length ? "Nothing matches." : "No changed farming routes waiting."));
    return;
  }
  if (tstView === "waitok") {
    const q = $("#tstSearch").value.trim().toLowerCase(), addon = $("#tstAddon").value;
    const ws = (tst.waiting || []).filter((x) => (!addon || String(x.id).startsWith(addon + "-")) && (!q || `${x.t} ${x.n} ${x.w} ${x.x}`.toLowerCase().includes(q)));
    for (const x of ws) {
      const b = el("button", "tix" + (waitKey(x) === tstWaitOpen ? " on" : ""));
      b.append(el("b", "", x.t), el("span", "chip " + (x.r === "ok" ? "good" : "bad"), x.r === "ok" ? "Working" : "Not working"));
      b.append(el("small", "", `${x.w} · ${x.n} · ${ptsText(x.p)} · ${tWhen(x.at)} · ${String(x.why).split("; ")[0]}`));
      b.addEventListener("click", () => openWaiting(waitKey(x)));
      box.append(b);
    }
    if (!ws.length) box.append(el("div", "empty", (tst.waiting || []).length ? "Nothing matches." : "Nothing is waiting for your OK."));
    return;
  }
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
  chips.append(el("span", "chip good", ptsText(t.w || 1)), el("span", "chip", t.n + (t.v ? " " + t.v : "")), el("span", "chip warn", KIND[t.k] || t.k), el("span", "chip " + (t.p === 1 ? "bad" : ""), PRIO[t.p]));
  if (t.closed) chips.append(el("span", "chip", t.byOwner ? "Closed by you" : "Closed"));
  if (t.rev > 1) chips.append(el("span", "chip", "Try " + t.rev + " (changed since the last try)"));
  v.append(chips);
  const DIFF = ["", "just look", "a few steps", "a dungeon or some know-how", "hard to set up", "a raid or very hard"], TRAV = ["anywhere", "a town or nearby", "another zone or a dungeon", "far away"], GRP = ["alone", "needs others", "needs a raid"];
  v.append(el("p", "muted", `About ${t.m || 5} minutes · ${DIFF[t.h || 1] || ""} · ${TRAV[t.g || 0] || ""} · ${GRP[t.o || 0] || ""}`));
  if (t.needs) v.append(el("h3", "", "You need"), el("p", "", t.needs));
  if (t.q) v.append(el("h3", "", "Question"), el("p", "", t.q + " (answer it in your feedback)"));
  if ((t.pr || []).length) v.append(el("p", "muted", "Proof the game watches for: " + t.pr.map((x) => String(x).split("=").pop()).join(", ") + ". Press Start test in Guinea Pig first."));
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
  if (typeof r.p === "number" && !r.void) who.append(el("span", "pts", r.c === "wait" ? ptsText(r.p) + " waiting for an OK" : "+" + ptsText(r.p)));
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
    lift.addEventListener("click", async () => { lift.disabled = true; const x = await window.api.testingVoid(r.w, t.id, r.rev, null); if (!x.ok) { lift.disabled = false; say.textContent = "Didn't work: " + x.error; return; } tst = x; tstSig = JSON.stringify([tst.list, tst.by, tst.waiting, tst.routes]); renderTestingList(); openTest(t.id); });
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
      tst = x; tstSig = JSON.stringify([tst.list, tst.by, tst.waiting, tst.routes]); renderTestingList(); openTest(t.id);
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
    tst = r; tstSig = JSON.stringify([tst.list, tst.by, tst.waiting, tst.routes]); tstDraft = null;
    const waiting = r.toSend > 0;
    renderTestingList(); openTest(t.id);
    const m2 = $("#tstView .answerbox .note"); if (m2) { m2.hidden = false; m2.className = "note"; m2.textContent = waiting ? "Saved here - it goes out when the server can be reached." : "Sent. It shows in the game after a /reload."; }
  });
  row.append(save, msg);
  if (t.closed) box.append(el("p", "muted", "This test is closed, but your answer still counts."));
  box.append(el("p", "muted", "Answering in Guinea Pig with the test running counts best: while a test runs it watches the time played, the place, fights, bosses, casts, open windows and proof pictures. No names, chat or list of your addons are sent. An answer from here, or one missing something, waits for the developer's OK."));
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
    tst = r; tstSig = JSON.stringify([tst.list, tst.by, tst.waiting, tst.routes]); renderTestingList(); openTest(t.id);
  });
  row.append(close);
  if (t.byOwner) {
    const follow = el("button", "btn ghost", "Follow the chat's file");
    follow.title = "Open or closed as " + "tests-" + t.a + ".json says";
    follow.addEventListener("click", async () => { const r = await window.api.testingClose(t.id, null); if (!r.ok) return say("Didn't work: " + r.error, true); tst = r; tstSig = JSON.stringify([tst.list, tst.by, tst.waiting, tst.routes]); renderTestingList(); openTest(t.id); });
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
  v.append(el("p", "muted", "What your answers have earned. Answers waiting for the developer's OK count once he approves them; voided ones earn nothing."));
  const facts = el("div", "facts");
  if (!isOwner() || me.points || me.wait) facts.append(fact("You", `${money(me.points || 0)} · ${ptsText(me.points || 0)}${me.wait ? " (+" + ptsText(me.wait) + " waiting)" : ""}`));
  facts.append(fact("Every tester together", money(all)));
  v.append(facts);
  const list = (rows, title) => {
    v.append(el("h3", "", title));
    if (!rows.length) { v.append(el("p", "muted", "Nothing yet.")); return; }
    const tbl = el("table", "tboard"), hr = el("tr");
    for (const [h, n] of [["Test", 0], ["Addon", 0], ["Answered", 0], ["Points", 1], ["", 0]]) hr.append(el("th", n ? "n" : "", h));
    const th = el("thead"); th.append(hr); tbl.append(th);
    const tb = el("tbody");
    for (const e of rows) {
      const tr = el("tr"); tr.append(el("td", "", e.t + (e.rev > 1 ? " (try " + e.rev + ")" : "")), el("td", "", e.n || ""), el("td", "", tWhen(e.at)), el("td", "n", fmt(e.p)), el("td", "", e.c === "wait" ? "waiting for an OK" : ""));
      tb.append(tr);
    }
    tbl.append(tb); v.append(tbl);
  };
  if (isOwner()) {
    for (const b of board) list(earned[b.w] || [], `${b.w}${b.me ? " (you)" : ""} - ${money(b.p)}${b.wait ? " (+" + ptsText(b.wait) + " waiting)" : ""}`);
  } else list(earned[me.name] || [], "Your tests");
}
// testers' changed farming routes (EyeKneed, R-8): the picture large (or the two ways drawn from the numbers), Approve / Refuse
let tstRouteOpen = "";
function routeDrawing(x) {
  // old way red, new way gold, stops as dots - a stand-in when there's no picture
  const NS = "http://www.w3.org/2000/svg", ways = [[x.was || [], "#ff8f8f"], [x.n || [], "#f2c66d"]];
  const pts = ways.flatMap(([n]) => { const o = []; for (let j = 0; j + 2 < n.length; j += 3) o.push([n[j], n[j + 1]]); return o; });
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 400 260"); svg.setAttribute("class", "routepic"); svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "The old way in red and the new way in gold, drawn from the route's points");
  if (pts.length < 2) return svg;
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const k = Math.min(380 / Math.max(1, x1 - x0), 240 / Math.max(1, y1 - y0));
  const P = (px, py) => [10 + (px - x0) * k, 10 + (py - y0) * k];
  for (const [n, color] of ways) {
    if (n.length < 6) continue;
    const pl = document.createElementNS(NS, "polyline"), dots = [];
    const coords = [];
    for (let j = 0; j + 2 < n.length; j += 3) { const [a, b] = P(n[j], n[j + 1]); coords.push(a.toFixed(1) + "," + b.toFixed(1)); if (n[j + 2] === 0) dots.push([a, b]); }
    pl.setAttribute("points", coords.join(" ")); pl.setAttribute("fill", "none"); pl.setAttribute("stroke", color); pl.setAttribute("stroke-width", "2.5"); pl.setAttribute("stroke-linejoin", "round");
    svg.append(pl);
    for (const [a, b] of dots) { const c = document.createElementNS(NS, "circle"); c.setAttribute("cx", a); c.setAttribute("cy", b); c.setAttribute("r", "4"); c.setAttribute("fill", color); svg.append(c); }
  }
  return svg;
}
function openRoute(id) {
  const x = ((tst.routes || {}).list || []).find((e) => e.id === id);
  const v = $("#tstView"); v.replaceChildren(); v.scrollTop = 0;
  if (!x) { tstRouteOpen = ""; v.append(el("div", "empty", "Pick a route on the left.")); return; }
  tstRouteOpen = id; renderTestingList();
  const head = el("div", "tkhead"); head.append(el("h2", "", (x.name || "Farming route") + (x.zone ? " - " + x.zone : ""))); v.append(head);
  const chips = el("div", "chips"); chips.append(el("span", "chip", x.w), el("span", "chip warn", "Waiting for you"), el("span", "chip", "EyeKneed " + (x.v ? "r" + x.v : "")));
  v.append(chips);
  const facts = el("div", "facts");
  facts.append(fact("Stops", `${x.wasstops} -> ${x.stops}`), fact("Yards", `${fmt(x.waslen)} -> ${fmt(x.len)}`), fact("Changed", x.t ? new Date(x.t * 1000).toLocaleString() : "-"));
  v.append(facts);
  const pic = el("div", "routebox"), ph = el("h3", "", x.pic ? "The tester's picture (only you see it)" : "No picture came with it - a rough sketch from the route's points");
  v.append(ph, pic);
  if (x.pic) {
    pic.append(el("span", "muted", "loading ..."));
    window.api.routesShot(x.id).then((r) => {
      if (!r.ok) { ph.textContent = "The picture couldn't be loaded - a rough sketch from the route's points"; pic.replaceChildren(routeDrawing(x)); return; }
      const btn = el("button", "routeshot"); btn.setAttribute("aria-label", "The route's picture, full size");
      const im = el("img"); im.src = r.url; im.alt = "The changed route on the map"; btn.append(im);
      btn.addEventListener("click", () => { $("#lightImg").src = r.url; $("#lightbox").hidden = false; $("#lightClose").focus(); });
      pic.replaceChildren(btn);
    });
  } else pic.append(routeDrawing(x));
  v.append(el("p", "muted", "Red: the way everyone has now. Gold: the tester's way. Approved, it reaches everyone with the next ForeverDB build."));
  const row = el("div", "tkactions"), msg = el("p", "note"); msg.hidden = true;
  const say = (text, bad) => { msg.hidden = false; msg.className = "note" + (bad ? " bad" : ""); msg.textContent = text; };
  const after = (r) => {
    if (!r.ok) return say("Didn't work: " + r.error, true);
    tst.routes = r.routes; tstSig = JSON.stringify([tst.list, tst.by, tst.waiting, tst.routes]);
    const next = ((tst.routes || {}).list || [])[0];
    renderTestingList(); if (next) openRoute(next.id); else { tstRouteOpen = ""; v.replaceChildren(el("div", "empty", "No changed farming routes waiting.")); }
  };
  const ok = el("button", "btn primary", "Approve");
  ok.addEventListener("click", async () => { ok.disabled = true; after(await window.api.routesDecide(x.id, true, "")); });
  const why = el("input", "in grow"); why.placeholder = "Why not (optional - the tester sees it)"; why.maxLength = 200; why.setAttribute("aria-label", "Why this route is refused");
  const no = el("button", "btn", "Refuse");
  no.addEventListener("click", async () => { no.disabled = true; after(await window.api.routesDecide(x.id, false, why.value.trim())); });
  row.append(ok); const row2 = el("div", "tkactions"); row2.append(why, no);
  v.append(row, row2, msg);
}
// Jeffrey's list of answers waiting for his OK: what was seen and what wasn't, the reasons, the pictures; Approve / Void
function openWaiting(key) {
  const x = (tst.waiting || []).find((e) => waitKey(e) === key);
  const v = $("#tstView"); v.replaceChildren(); v.scrollTop = 0;
  if (!x) { tstWaitOpen = ""; v.append(el("div", "empty", "Pick an answer on the left.")); return; }
  tstWaitOpen = key; renderTestingList();
  const t = (tst.list || []).find((e) => e.id === x.id) || { t: x.t, n: x.n, pr: [], m: 5 };
  const head = el("div", "tkhead"); head.append(el("h2", "", x.t)); v.append(head);
  const chips = el("div", "chips");
  chips.append(el("span", "chip " + (x.r === "ok" ? "good" : "bad"), x.r === "ok" ? "Working" : "Not working"), el("span", "chip", x.w), el("span", "chip", x.n + (x.av ? " " + x.av : "")), el("span", "chip warn", ptsText(x.p) + " waiting"));
  if (x.u === 1) chips.append(el("span", "chip", "👍")); else if (x.u === -1) chips.append(el("span", "chip", "👎"));
  v.append(chips);
  v.append(el("h3", "", "Why it waits"));
  const ul = el("ul", "steps"); for (const r of String(x.why || "").split("; ").filter(Boolean)) ul.append(el("li", "", r)); v.append(ul);
  if ((x.same || []).length) v.append(el("p", "note good", "Same answer with full proof from: " + x.same.join(", ") + " (a hint, not an OK by itself)."));
  if (t.q) v.append(el("h3", "", "Question: " + t.q));
  v.append(el("h3", "", "What the tester wrote"), el("div", "said", x.x || "(nothing)"));
  const ev = x.ev;
  v.append(el("h3", "", "What the game saw"));
  if (!ev) v.append(el("p", "muted", "Nothing: answered without the test running (or from the app)."));
  else {
    const facts = el("div", "facts");
    const mins = (s) => (s >= 60 ? Math.floor(s / 60) + " min " : "") + (s % 60) + " s";
    facts.append(fact("Time played", ev.need === 0 ? `${mins(ev.t)}, all steps done` : `${mins(ev.t)} of ${mins(ev.need || 0)}`), fact("Started", ev.st ? new Date(ev.st * 1000).toLocaleString() : "-"), fact("Answered", new Date(x.at * 1000).toLocaleString()));
    v.append(facts);
    const signs = el("ul", "steps");
    for (const sg of t.pr || []) { const have = (ev.n || {})[sg] || 0; signs.append(el("li", "", ((ev.ok || []).includes(sg) ? "✓ " : "✗ ") + String(sg).split("=").pop() + " (" + have + ")")); }
    if ((t.pr || []).length) v.append(signs);
  }
  if (x.pics) {
    v.append(el("h3", "", "Proof pictures (only you see them)"));
    const th = el("div", "thumbs");
    for (let n = 1; n <= Math.min(2, x.pics); n++) {
      const btn = el("button"); btn.setAttribute("aria-label", "Picture " + n + ", full size"); btn.append(el("span", "muted", "loading ..."));
      th.append(btn);
      window.api.testingShot(x.w, x.id, x.rev, n).then((r) => {
        if (!r.ok) { btn.replaceChildren(el("span", "muted", "couldn't load")); return; }
        const im = el("img"); im.src = r.url; im.alt = "Proof picture " + n; btn.replaceChildren(im);
        btn.addEventListener("click", () => { $("#lightImg").src = r.url; $("#lightbox").hidden = false; $("#lightClose").focus(); });
      });
    }
    v.append(th);
  }
  const row = el("div", "tkactions"), msg = el("p", "note"); msg.hidden = true;
  const say = (text, bad) => { msg.hidden = false; msg.className = "note" + (bad ? " bad" : ""); msg.textContent = text; };
  const after = (r) => { if (!r.ok) return say("Didn't work: " + r.error, true); tst = r; tstSig = JSON.stringify([tst.list, tst.by, tst.waiting, tst.routes]); const next = (tst.waiting || [])[0]; renderTestingList(); if (next) openWaiting(waitKey(next)); else { tstWaitOpen = ""; v.replaceChildren(el("div", "empty", "Nothing is waiting for your OK.")); } };
  const ok = el("button", "btn primary", "Approve"), all = el("button", "btn", "Approve all of " + x.w);
  ok.addEventListener("click", async () => { ok.disabled = true; after(await window.api.testingApprove(x.w, x.id, x.rev)); });
  all.addEventListener("click", async () => { all.disabled = true; after(await window.api.testingApprove(x.w, null, null)); });
  const why = el("input", "in grow"); why.placeholder = "Why void it (the tester sees this)"; why.maxLength = 120; why.setAttribute("aria-label", "Why this answer is voided");
  const vd = el("button", "btn", "Void");
  vd.addEventListener("click", async () => { if (!why.value.trim()) { why.focus(); return say("Write a reason first.", true); } vd.disabled = true; after(await window.api.testingVoid(x.w, x.id, x.rev, why.value.trim())); });
  row.append(ok, all);
  const row2 = el("div", "tkactions"); row2.append(why, vd);
  v.append(row, row2, msg);
}
$$("#tstViews button").forEach((b) => b.addEventListener("click", () => {
  tstView = b.dataset.view; tstOpen = ""; tstDraft = null;
  renderTestingList();
  if (tstView === "board") renderBoard();
  else if (tstView === "earn") renderEarnings();
  else if (tstView === "routes") { tstRouteOpen = ""; const f = ((tst.routes || {}).list || [])[0]; if (f) openRoute(f.id); else $("#tstView").replaceChildren(el("div", "empty", "No changed farming routes waiting.")); }
  else if (tstView === "waitok") { tstWaitOpen = ""; const f = (tst.waiting || [])[0]; if (f) openWaiting(waitKey(f)); else $("#tstView").replaceChildren(el("div", "empty", "Nothing is waiting for your OK.")); }
  else { const first = rowsFor(tstView)[0]; if (first) openTest(first.id); else $("#tstView").replaceChildren(el("div", "empty", "Pick a test on the left.")); }
}));
$("#tstAddon").addEventListener("change", () => renderTestingList());
$("#tstSearch").addEventListener("input", () => renderTestingList());
$("#tstRefresh").addEventListener("click", async () => { $("#tstAt").textContent = "Checking ..."; await loadTesting(true); });
$("#tstOpenDir").addEventListener("click", () => window.api.testingOpenDir());
// while the page is open it keeps itself up to date (the app checks every 30 seconds)
setInterval(() => { if (tstPage()) loadTesting(false); }, 30000);
