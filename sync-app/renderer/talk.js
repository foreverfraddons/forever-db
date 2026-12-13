// 1.0.26: talking about bug reports, messages with the developer, the bell, What's new (user, 2026-12-12).
// Uses app.js's helpers ($, el, ago, chipFor, STATUS, state, go, openTicket).
"use strict";

// ------------------------------------------------------------------ the bell (next to the window buttons)
const NOTE_ICON = { status: "Status", needinfo: "Needs your answer", reply: "Developer answered", dm: "Message", player: "Player answered", thanks: "Thanks" };
const inboxOf = () => (state && state.bugs && state.bugs.inbox) || { notes: [], unread: 0, dm: 0, dmOwner: 0 };
function renderBell() {
  const ib = inboxOf(), isOwner = !!(state && state.owner && state.owner.on);
  const n = ib.unread || 0;
  const c = $("#bellCount"); c.hidden = !n; c.textContent = n > 99 ? "99+" : String(n);
  $("#bellBtn").setAttribute("aria-label", n ? `Notifications, ${n} unread` : "Notifications");
  // numbers in the sidebar: reports with unseen answers, unread messages
  const mine = (state && state.bugs && state.bugs.mine) || [];
  const rep = mine.reduce((s, r) => s + (r.unread || 0), 0);
  const ru = $("#navRepUnread"); ru.hidden = !rep; ru.textContent = String(rep);
  const dm = (ib.dm || 0) + (isOwner ? ib.dmOwner || 0 : 0);
  const mc = $("#navMsgCount"); mc.hidden = !dm; mc.textContent = String(dm);
  if (!$("#bellPanel").hidden) listBell();
}
function listBell() {
  const box = $("#bellList"); box.replaceChildren();
  const notes = inboxOf().notes || [];
  if (!notes.length) box.append(el("div", "empty", "Nothing yet. Answers to your bug reports and messages show up here."));
  for (const x of notes) {
    const b = el("button", (x.read ? "" : "unread ") + "k-" + x.kind);
    b.append(el("i"), el("span", "", x.text), el("small", "", (NOTE_ICON[x.kind] || "Update") + " · " + ago(x.at)));
    b.addEventListener("click", () => {
      closeBell();
      window.api.inboxRead([x.id]).then(after);
      if (x.kind === "dm") { go("messages"); if (x.owner && x.ref) loadMessages(x.ref); }
      else if (x.owner && x.ticket) { go("tickets"); openTicket(x.ticket); }
      else if (x.ticket) { go("reports"); openReport(x.ticket); }
    });
    box.append(b);
  }
}
const after = (ib) => { if (ib && state && state.bugs && ib.notes) state.bugs.inbox = ib; renderBell(); };
function closeBell() { $("#bellPanel").hidden = true; $("#bellBtn").setAttribute("aria-expanded", "false"); }
$("#bellBtn").addEventListener("click", (e) => {
  e.stopPropagation();
  const open = $("#bellPanel").hidden;
  if (!open) { closeBell(); return; }
  $("#bellPanel").hidden = false; $("#bellBtn").setAttribute("aria-expanded", "true"); listBell();
  window.api.inbox().then((ib) => { if (ib && ib.notes) after(ib); });
});
$("#bellAll").addEventListener("click", () => window.api.inboxRead("all").then(after));
document.addEventListener("click", (e) => { if (!$("#bellPanel").hidden && !e.target.closest("#bellPanel")) closeBell(); });
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!$("#bellPanel").hidden) { closeBell(); $("#bellBtn").focus(); }
  if (!$("#wnModal").hidden) closeWhatsNew();
});

// ------------------------------------------------------------------ What's new
let wnData = null;
async function whatsNew(open) {
  wnData = await window.api.whatsNew();
  const fresh = wnData.seen !== wnData.version;
  $("#wnDot").hidden = !fresh;
  if (open) showWhatsNew();
  // after an update, once
  else if (fresh && wnData.seen) showWhatsNew();
  else if (!wnData.seen) window.api.whatsNewSeen();          // first start: nothing to announce
}
function showWhatsNew() {
  const box = $("#wnList"); box.replaceChildren();
  for (const v of (wnData && wnData.list) || []) {
    const sec = el("section"); const h = el("h3", "", "Version " + v.version);
    if (v.date) h.append(el("small", "", v.date));
    if (v.version === wnData.version) h.append(el("span", "now", "YOU HAVE THIS"));
    const ul = el("ul"); for (const line of v.lines || []) ul.append(el("li", "", line));
    sec.append(h, ul); box.append(sec);
  }
  if (!box.children.length) box.append(el("div", "empty", "Nothing listed."));
  $("#wnModal").hidden = false; $("#wnClose").focus();
  window.api.whatsNewSeen(); $("#wnDot").hidden = true;
}
function closeWhatsNew() { $("#wnModal").hidden = true; $("#wnBtn").focus(); }
$("#wnBtn").addEventListener("click", () => whatsNew(true));
$("#wnClose").addEventListener("click", closeWhatsNew);
$("#wnModal").addEventListener("click", (e) => { if (e.target.id === "wnModal") closeWhatsNew(); });

// ------------------------------------------------------------------ files in a conversation (pictures, videos)
const blobs = new Map();          // "msg/n/owner" -> blob: URL (kept while the app runs)
// at most 20 kept in memory (videos are big): the oldest that isn't on screen goes (audit 2026-12-13 #18). Leaving a
// conversation lets go of everything no longer shown (review R-1 F4).
const onScreen = () => new Set([...document.querySelectorAll("img[src^='blob:'], video[src^='blob:']")].map((x) => x.src));
function trimBlobs(all, keep) {
  const shown = onScreen();
  for (const [k, u] of [...blobs]) {
    if (!all && blobs.size <= 20) break;
    if (k === keep || shown.has(u) || u === ($("#lightImg") && $("#lightImg").src)) continue;   // (keep = the one just loaded - review R-1 N4)
    blobs.delete(k); URL.revokeObjectURL(u);
  }
}
// two at a time, like the server allows; "busy" is waited out (review-5 #1)
let fetching = 0;
const waiting = [];
const slot = () => new Promise((ok) => { if (fetching < 2) { fetching++; ok(); } else waiting.push(ok); });
const unslot = () => { const next = waiting.shift(); if (next) next(); else fetching--; };
async function fileUrl(msg, n, asOwner) {
  const k = msg + "/" + n + "/" + (asOwner ? 1 : 0);
  if (blobs.has(k)) { const u0 = blobs.get(k); blobs.delete(k); blobs.set(k, u0); return u0; }      // (most recently used last)
  let r;
  await slot();
  try {
    for (let tries = 0; ; tries++) {
      r = await window.api.bugFile(msg, n, asOwner);
      if (r.ok || !/429|busy/i.test(String(r.error)) || tries >= 23) break;     // up to ~35 s (a big video holds a slot a while)
      await new Promise((ok) => setTimeout(ok, 1500));
    }
  } finally { unslot(); }
  if (blobs.has(k)) return blobs.get(k);
  if (!r.ok) throw new Error(r.error);
  const url = URL.createObjectURL(new Blob([r.bytes], { type: r.type }));
  blobs.set(k, url);
  trimBlobs(false, k);
  return url;
}
function filesOf(m, asOwner) {
  const box = el("div", "files");
  for (const f of m.list || []) {
    if (f.gone) { box.append(el("span", "muted", f.name + " - deleted from the server")); continue; }
    if (/^video\//.test(f.type)) {
      const b = el("button", "", "▶ " + f.name + " (" + kb(f.size) + ")"); b.type = "button";
      b.addEventListener("click", async () => {
        b.textContent = "Loading ...";
        try { const v = document.createElement("video"); v.controls = true; v.src = await fileUrl(m.id, f.n, asOwner); v.setAttribute("aria-label", f.name); b.replaceWith(v); v.play().catch(() => {}); }
        catch (e) { b.textContent = "couldn't load"; }
      });
      box.append(b);
    } else {
      const b = el("button"); b.type = "button"; b.setAttribute("aria-label", f.name + ", click to enlarge");
      const im = new Image(); im.alt = f.name; b.append(im); box.append(b);
      const load = () => fileUrl(m.id, f.n, asOwner).then((u) => {
        b.replaceChildren(im); im.src = u;
        b.onclick = () => { $("#lightImg").src = u; $("#lightbox").hidden = false; $("#lightClose").focus(); };
      }).catch(() => { b.replaceChildren(el("span", "", "couldn't load - click to retry")); b.onclick = () => { b.onclick = null; b.replaceChildren(el("span", "", "loading ...")); load(); }; });
      load();
    }
  }
  // files that never arrived: still coming for a while, then said plainly (review-2 #9)
  const missing = (m.files || 0) - (m.list || []).length;
  if (missing > 0) box.append(el("span", "muted", Date.now() - m.at < 3600000 ? missing + " file(s) still uploading ..." : missing + " file(s) didn't arrive"));
  return box;
}
// one conversation: you = "player" (My reports) or "dev" (the owner's ticket view)
function threadView(messages, you, asOwner) {
  const box = el("div", "msgs");
  for (const m of messages || []) {
    if (m.kind === "status") { box.append(el("div", "msg sys", "Status: " + (STATUS[m.text] || m.text) + " · " + ago(m.at))); continue; }
    if (m.kind === "thanks") { box.append(el("div", "msg thanks", "♥ " + (you === "player" ? "You said thanks" : "The player says thanks") + " · " + ago(m.at))); continue; }
    const mine = m.who === you;
    const d = el("div", "msg " + (m.who === "dev" ? "dev" : "") + (mine ? " me" : ""));
    if (m.text) d.append(document.createTextNode(m.text));
    if (m.files) d.append(filesOf(m, asOwner));
    d.append(el("small", "", (m.who === "dev" ? (mine ? "You (developer)" : "The developer") : mine ? "You" : "The player") + (m.src === "game" ? " · from the game" : "") + " · " + ago(m.at)));
    box.append(d);
  }
  if (!box.children.length) box.append(el("div", "empty", "No messages yet."));
  setTimeout(() => { box.scrollTop = 1e9; }, 0);
  return box;
}
// the answer box with "Attach pictures or videos"
function composer({ placeholder, button, attach, send, max, onDone }) {
  const c = el("div", "compose");
  const ta = el("textarea"); ta.placeholder = placeholder; ta.maxLength = max || 3000; ta.setAttribute("aria-label", placeholder);
  const files = el("div", "attach"); let picked = [];
  // one id per draft: Send again after a failed upload finishes the same answer (never posts it twice)
  let cid = "";
  const row = el("div", "row"); const note = el("div", "note");
  const sendBtn = el("button", "btn primary", button);
  const showFiles = () => {
    files.replaceChildren();
    for (const f of picked) {
      const s = el("span", f.error ? "bad" : "", f.name + " · " + kb(f.size) + (f.error ? " · " + f.error : ""));
      const x = el("button", "", "✕"); x.setAttribute("aria-label", "Remove " + f.name); x.addEventListener("click", () => { if (ta.readOnly) return; picked = picked.filter((p) => p !== f); showFiles(); });
      s.append(x); files.append(s);
    }
  };
  if (attach) {
    const at = el("button", "btn ghost", "Attach pictures or videos");
    at.addEventListener("click", async () => { if (ta.readOnly) return; const r = await window.api.pickAttach(); if (r.ok) { picked = picked.concat(r.files).slice(0, 5); showFiles(); } });
    row.append(at);
  }
  row.append(note, sendBtn);
  sendBtn.addEventListener("click", async () => {
    const good = picked.filter((f) => !f.error);
    if (picked.some((f) => f.error)) { note.className = "note bad"; note.textContent = "Remove the files marked red first."; return; }
    if (!ta.value.trim() && !good.length) { note.className = "note bad"; note.textContent = "Write something first."; return; }
    sendBtn.disabled = true; { const d0 = row.querySelector(".dropfiles"); if (d0) d0.disabled = true; } note.className = "note"; note.textContent = good.length ? "Sending (files can take a minute) ..." : "Sending ...";
    if (!cid) cid = Array.from({ length: 12 }, () => "0123456789abcdefghijklmnopqrstuvwxyz"[Math.floor(Math.random() * 36)]).join("");
    const r = await send(ta.value, good.map((f) => f.path), cid);
    sendBtn.disabled = false;
    { const d1 = row.querySelector(".dropfiles"); if (d1) d1.disabled = false; }
    if (!r || !r.ok) {
      note.className = "note bad"; note.textContent = "Couldn't send: " + ((r && r.error) || "no answer") + (good.length ? " - press Send again to finish it." : "");
      // the text is on the server already: text and files stay as they are until the answer is finished (an edit
      // wouldn't be kept). Nothing reached it: free to change everything (review-4 #5)
      if (r && r.posted) {
        ta.readOnly = true; row.classList.add("locked");
        // a way out when the files can't go (deleted from disk, too slow a line): the text stays, the files are dropped
        if (r.msg && !row.querySelector(".dropfiles")) {
          const drop = el("button", "btn ghost dropfiles", "Send without the files");
          drop.addEventListener("click", async () => {
            drop.disabled = true;
            const x = await window.api.bugDropFiles(r.msg);
            if (!x.ok) { drop.disabled = false; note.textContent = "Couldn't: " + x.error; return; }
            if (x.lost === 0) { note.className = "note good"; note.textContent = "All the files had arrived - it's sent."; }
            cid = ""; ta.value = ""; ta.readOnly = false; row.classList.remove("locked"); drop.remove(); picked = []; showFiles();
            if (x.lost !== 0) { note.className = "note good"; note.textContent = "Sent without the files."; }
            if (onDone) onDone();
          });
          row.insertBefore(drop, sendBtn);
        }
      } else if (r && r.answered) cid = "";          // the server said no: nothing of it was kept
      // (no answer at all - a timeout: the text may have arrived, so the same id is kept for the next try)
      return;
    }
    cid = ""; ta.value = ""; ta.readOnly = false; row.classList.remove("locked"); picked = []; showFiles();
    const dropBtn = row.querySelector(".dropfiles"); if (dropBtn) dropBtn.remove();
    note.className = r.refused ? "note bad" : "note good";
    note.textContent = r.refused ? "Your text was sent, but the server couldn't store the files: " + r.refused : "Sent.";
  });
  c.append(ta, files, row);
  return c;
}

// ------------------------------------------------------------------ My reports: the conversation of one report
let repOpen = 0;
async function openReport(ticket) {
  repOpen = ticket; renderReports();
  const v = $("#repThread");
  v.replaceChildren(el("div", "empty", "Loading report #" + ticket + " ..."));
  const r = await window.api.bugThread(ticket);
  if (repOpen !== ticket) return;
  if (!r.ok) { v.replaceChildren(el("div", "empty", "Couldn't load it: " + r.error)); return; }
  // read now: its number goes away
  const m = ((state && state.bugs && state.bugs.mine) || []).find((x) => x.ticket === ticket);
  if (m) m.unread = 0;
  renderBell(); renderReports();
  drawReport(r.report, r.messages);
}
function drawReport(rep, messages) {
  setTimeout(() => trimBlobs(true), 0);           // (the old conversation is gone from the page now)
  const v = $("#repThread"); v.replaceChildren();
  const head = el("div", "tkhead"); head.append(el("span", "tnum", "#" + rep.ticket), el("h2", "", rep.title)); v.append(head);
  const chips = el("div", "chips"); chips.append(chipFor(rep.status), el("span", "chip", rep.addonTitle || rep.addon || "Not sure which addon")); v.append(chips);
  if (rep.status === "need-info") v.append(el("div", "askbox", "The developer needs more information - answer below. Pictures and videos help."));
  v.append(threadView(messages, "player", false));
  if (rep.status === "fixed") {
    const row = el("div", "row");
    const t = el("button", "btn thanks", rep.thanked ? "♥ Thanks sent" : "♥ Say thanks");
    t.disabled = !!rep.thanked;
    t.addEventListener("click", async () => {
      t.disabled = true;
      const r = await window.api.bugThanks(rep.ticket);
      if (r.ok) openReport(rep.ticket); else { t.disabled = false; t.textContent = "Couldn't send: " + r.error; }
    });
    row.append(t); v.append(row);
  }
  v.append(composer({ placeholder: "Write to the developer about this report ...", button: "Send", attach: true,
    send: async (text, paths, cid) => { const r = await window.api.bugReply(rep.ticket, text, paths, cid); if (r.ok) openReport(rep.ticket); return r; },
    onDone: () => openReport(rep.ticket) }));
}

// ------------------------------------------------------------------ Messages: you and the developer (the owner: everyone)
let dmOpen = "", dmList = [];
async function loadMessages(user) {
  const isOwner = !!(state && state.owner && state.owner.on);
  $("#msgWrap").classList.toggle("owner", isOwner);
  $("#msgListCard").hidden = !isOwner;
  if (!isOwner) return drawPlayerDm();
  if (user !== undefined) dmOpen = user;
  const r = await window.api.ownerDms();
  if (!r.ok) { $("#msgRows").replaceChildren(el("div", "empty", "Couldn't load: " + r.error)); return; }
  dmList = r.conversations || [];
  listDms();
  if (dmOpen) openDm(dmOpen); else $("#msgView").replaceChildren(el("div", "empty", dmList.length ? "Pick a conversation." : "No messages yet. Start one from a collector on the Collectors page."));
}
function listDms() {
  const box = $("#msgRows"); box.replaceChildren();
  for (const c of dmList) {
    const b = el("button", c.user === dmOpen ? "on" : "");
    const name = el("b", "", c.nick || "Collector"); if (c.unread) name.append(el("span", "unread", String(c.unread)));
    b.append(name, el("span", "muted", ago(c.last)), el("small", "", c.preview || ""));
    b.addEventListener("click", () => openDm(c.user));
    box.append(b);
  }
  if (!box.children.length) box.append(el("div", "empty", "None yet."));
  $("#msgListAt").textContent = dmList.length ? dmList.length + " conversation" + (dmList.length === 1 ? "" : "s") : "";
}
async function openDm(user) {
  dmOpen = user; listDms();
  const v = $("#msgView");
  const r = await window.api.ownerDm(user);
  if (dmOpen !== user) return;
  if (!r.ok) { v.replaceChildren(el("div", "empty", "Couldn't load: " + r.error)); return; }
  const c = dmList.find((x) => x.user === user); if (c) c.unread = 0; listDms();
  v.replaceChildren();
  const head = el("div", "tkhead"); head.append(el("h2", "", r.nick)); v.append(head);
  v.append(threadView((r.messages || []).map((m) => ({ who: m.owner ? "dev" : "player", text: m.text, at: m.at })), "dev", true));
  v.append(composer({ placeholder: "Message " + r.nick + " ...", button: "Send", max: 1500,
    send: async (text) => { const x = await window.api.ownerDmSend(user, text); if (x.ok) loadMessages(user); return x; } }));
}
async function drawPlayerDm() {
  const v = $("#msgView");
  const r = await window.api.dmGet();
  v.replaceChildren();
  const head = el("div", "tkhead"); head.append(el("h2", "", "You and the developer")); v.append(head);
  v.append(el("p", "muted", "Questions, ideas or thanks for Fatedfr. For a bug, /bug in game is best - it sends what the developer needs."));
  if (!r.ok) { v.append(el("div", "empty", "Couldn't load: " + r.error)); return; }
  v.append(threadView((r.messages || []).map((m) => ({ who: m.owner ? "dev" : "player", text: m.text, at: m.at })), "player", false));
  v.append(composer({ placeholder: "Write to the developer ...", button: "Send", max: 1500,
    send: async (text) => { const x = await window.api.dmSend(text); if (x.ok) drawPlayerDm(); return x; } }));
  renderBell();
}

// ------------------------------------------------------------------ the owner's ticket view: the conversation
function ticketThread(b) {
  setTimeout(() => trimBlobs(true), 0);           // (the old conversation is gone from the page now)
  const wrap = el("div");
  wrap.append(el("h3", "", "Conversation with the player"));
  wrap.append(threadView(b.messages || [], "dev", true));
  if (b.thanked) wrap.append(el("p", "muted", "♥ The player said thanks."));
  // free the server's space now instead of 30 days after the ticket closes (user, 2026-12-12)
  // (the report's own screenshots count too)
  const live = (b.messages || []).reduce((n, m) => n + (m.list || []).filter((f) => !f.gone).length, 0) + (b.shots && !b.shotsGone ? b.shots : 0);
  if (live) {
    const del = el("button", "btn ghost", `Delete this ticket's ${live} file${live === 1 ? "" : "s"} now`);
    del.title = "Pictures and videos the player attached - the messages stay. Otherwise they go 30 days after the ticket is closed.";
    let armed = 0;
    del.addEventListener("click", async () => {
      if (Date.now() - armed > 4000) { armed = Date.now(); del.textContent = "Click again to delete them for good"; return; }
      del.disabled = true;
      const r = await window.api.ownerFilesDelete(b.id);
      if (r.ok) openTicket(b.id); else { del.disabled = false; del.textContent = "Couldn't delete: " + r.error; }
    });
    wrap.append(del);
  }
  wrap.append(composer({ placeholder: "Write to the player (they see it in the app, in game and get a notification) ...", button: "Send to player", max: 2000,
    send: async (text) => { const r = await window.api.ownerMsg(b.id, text); if (r.ok) openTicket(b.id); return r; } }));
  window.api.ownerBugSeen(b.id);
  return wrap;
}

setTimeout(() => whatsNew(false), 1500);
