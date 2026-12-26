// Finds what the game's collector (ForeverDB_Collector, DBCollectorData) saved, and writes its receipts.
"use strict";
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const lua = require("./lua");

const TABLES = ["loot", "skinl", "gold", "vend", "svc", "qst", "npc", "obj", "item", "sp", "de", "ftime", "ah", "ahsold", "drun", "kxp", "gift"];
const LABELS = {
  loot: "Loot sources", skinl: "Skinning", gold: "Money per kill", vend: "Vendors", svc: "NPC services", qst: "Quests",
  npc: "NPCs", obj: "Objects", item: "Items", sp: "Map spots", de: "Disenchanting", ftime: "Flight times", ah: "Auction house scans",
  ahsold: "Finished auctions", drun: "Dungeon runs", kxp: "XP per kill", gift: "Gossip hand-overs", relay: "Carried for others",
};
const size = (t) => (t && typeof t === "object" ? Object.keys(t).length : 0);
// auction house tables count what's inside each house / rule set (scans, finished auctions), not the houses
const deep = (t, k) => Object.values(t && typeof t === "object" ? t : {}).reduce((n, h) => n + size(k ? h && h[k] : h), 0);
const count = (t, v) => (t === "ah" ? deep(v, "scans") + deep(v, "days") : t === "ahsold" ? deep(v) : size(v));

function guessWowPaths() {
  const out = [];
  for (const d of ["C", "D", "E", "F", "G"]) {
    for (const p of ["Program Files (x86)\\World of Warcraft", "Program Files\\World of Warcraft", "World of Warcraft", "Blizzard\\World of Warcraft", "Games\\World of Warcraft"]) {
      out.push(`${d}:\\${p}\\_forever_`);
    }
  }
  return out;
}
const isWowPath = (p) => !!p && fs.existsSync(path.join(p, "WTF")) && fs.existsSync(path.join(p, "Interface"));
const findWow = () => guessWowPaths().find(isWowPath) || "";

function svFiles(wowPath) {
  const root = path.join(wowPath, "WTF", "Account");
  let accounts = [];
  try { accounts = fs.readdirSync(root, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name); } catch (e) { return []; }
  return accounts
    .map((name) => ({ account: name, file: path.join(root, name, "SavedVariables", "ForeverDB_Collector.lua") }))
    .filter((a) => fs.existsSync(a.file));
}

// auction house scans the game already sent (kept in game, sent = true, as its newest local copy) are left out
// of the next batch, so each new batch doesn't upload every house's newest scan again (independent review,
// 2026-12-13). Works on the game's own layout (ah > house > scans > [time] = { ... }); if the result doesn't
// read back, the block is sent as it was.
function dropSentScans(block) { return dropSent(block).text; }
// -> { text, data }: data = the parsed result when something was dropped (so it isn't parsed twice), else null
function dropSent(block) {
  const lines = block.split(/\r?\n/);
  const out = [];
  let inAh = false, inScans = false, scan = null, sent = false;
  for (const line of lines) {
    if (!inAh) { if (/^\t\["ah"\] = \{$/.test(line)) inAh = true; out.push(line); continue; }
    if (/^\t\},?/.test(line)) { inAh = false; inScans = false; out.push(line); continue; }
    if (!inScans) { if (/^\t\t\t\["scans"\] = \{$/.test(line)) inScans = true; out.push(line); continue; }
    if (scan === null) {
      if (/^\t\t\t\},?/.test(line)) { inScans = false; out.push(line); continue; }
      if (/^\t\t\t\t\[[^\]]+\] = \{$/.test(line)) { scan = [line]; sent = false; continue; }
      out.push(line);
      continue;
    }
    scan.push(line);
    if (/^\t\t\t\t\t\["sent"\] = true,$/.test(line)) sent = true;
    if (/^\t\t\t\t\},?/.test(line)) { if (!sent) out.push(...scan); scan = null; }
  }
  if (scan) out.push(...scan);
  if (out.length === lines.length) return { text: block, data: null };          // nothing was sent: unchanged
  const next = out.join("\n");
  try {
    const data = lua.parse(next.slice(next.indexOf("{")));
    return data ? { text: next, data } : { text: block, data: null };
  } catch (e) { return { text: block, data: null }; }
}

// put tmp in dest's place. On Windows a rename over a file the antivirus / indexer has open fails with
// EPERM / EBUSY for a moment: try again a few times, then copy over it (independent review 2026-12-13)
function replaceFile(tmp, dest) {
  for (let i = 0; i < 5; i++) {
    try { fs.renameSync(tmp, dest); return; } catch (e) {
      if (!["EPERM", "EBUSY", "EACCES"].includes(e.code)) throw e;
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 50 * (i + 1));
    }
  }
  fs.copyFileSync(tmp, dest);
  try { fs.unlinkSync(tmp); } catch (e) { /* left for next time */ }
}

// one account's batch, ready to send: the block without its working lists, and what's in it
function readBatch(file, account) {
  let text = fs.readFileSync(file, "utf8");
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  let block = lua.block(text, "DBCollectorData");
  if (!block) return null;
  for (const k of ["recent", "pend", "rpend", "ahseen", "installSaid", "installAt"]) block = lua.dropKey(block, k);   // (installs of collector v8 before DBCollectorLocal)
  const ds = dropSent(block);
  block = ds.text;
  const data = ds.data || lua.parse(block.slice(block.indexOf("{")));
  if (!data || typeof data.id !== "string" || !/^[0-9a-z]{12}$/.test(data.id)) return null;
  const counts = {};
  let entries = 0;
  for (const t of TABLES) { const n = count(t, data[t]); if (n) { counts[t] = n; entries += n; } }
  let carried = 0;
  for (const r of Object.values(data.relay && typeof data.relay === "object" ? data.relay : {})) {
    for (const t of TABLES) carried += size(r && r[t]);
  }
  if (carried) { counts.relay = carried; entries += carried; }
  // newest auction house scan / finished auction in this batch: once uploaded, the collector may wipe up to it
  let ahUpTo = 0;
  for (const h of Object.values(data.ah && typeof data.ah === "object" ? data.ah : {})) {
    for (const t of Object.keys((h && h.scans) || {})) ahUpTo = Math.max(ahUpTo, Number(t) || 0);
    for (const e of Object.values((h && h.days) || {})) ahUpTo = Math.max(ahUpTo, Number(e && e.t) || 0);
  }
  for (const lst of Object.values(data.ahsold && typeof data.ahsold === "object" ? data.ahsold : {})) {
    for (const e of Object.values(lst || {})) ahUpTo = Math.max(ahUpTo, Number(e && (e.at || e.t)) || 0);
  }
  return {
    account: crypto.createHash("sha256").update(account).digest("hex").slice(0, 12),
    id: data.id, epoch: Number(data.epoch) || 1, saved: Number(data.saved) || 0,
    recording: data.on !== false, counts, entries, block, bytes: Buffer.byteLength(block), ahUpTo,
  };
}
// the last read of each SavedVariables file, by its time and size: the app asks for its status often
const batchCache = new Map();
function readBatches(wowPath) {
  const out = [];
  for (const a of svFiles(wowPath)) {
    try {
      const st = fs.statSync(a.file), c = batchCache.get(a.file);
      let b;
      if (c && c.mtime === st.mtimeMs && c.size === st.size) b = c.b;
      else { b = readBatch(a.file, a.account); batchCache.set(a.file, { mtime: st.mtimeMs, size: st.size, b }); }
      if (b) out.push(b);
    } catch (e) { out.push({ error: String(e.message || e), file: a.file }); }
  }
  return out;
}

// Sent.lua tells the collector that this PC uploads, which auction scans arrived, (with "clear after sending") which batches,
// and which bug reports reached the server (bugs = { report id: ticket number }). extra (2026-12-13, "Send now"):
// every = the app's sync interval in minutes (the game tells from it that the app is running), failed = { report id: why
// the server refused it }, retry = { report id: why it isn't sent yet } (no answer / a server error - tried again). From
// the reload after a try, the game shows these instead of "Sent" (the reload that saved a report can't know yet).
function writeSent(wowPath, receipts, clear, bugs, extra = {}) {
  const dir = path.join(wowPath, "Interface", "AddOns", "ForeverDB_Collector");
  if (!fs.existsSync(dir)) return false;
  const lines = ["-- written by ForeverDB Sync", "DBCollectorSync = " + Math.floor(Date.now() / 1000)];
  const every = Math.floor(Number(extra.every));
  if (every > 0) lines.push("DBCollectorSyncEvery = " + Math.min(every, 1440));
  lines.push("DBCollectorSent = {");
  // clear = the whole batch may go ("clear after sending"); ah = auction scans up to this time reached the server
  // (always - they only wait on the player's PC to be delivered)
  for (const r of receipts) {
    const parts = [];
    // (audit 2026-12-13) auction scans may only be dropped in game together with "clear": that starts a new batch, so the
    // server keeps the copy that holds them. Without clear the same batch's next copy (without the scans) replaced the
    // server's copy before the checkup had read it, and the scans were gone from both. Without clear they stay a week.
    if (clear && r.saved) {
      parts.push(`e = ${r.epoch}`, `s = ${r.saved}`, "clear = true");
      if (r.ahUpTo) parts.push(`ah = ${r.ahUpTo}`);
    }
    if (parts.length) lines.push(`  ["${r.id}"] = { ${parts.join(", ")} },`);
  }
  lines.push("}");
  lines.push("DBCollectorBugsSent = {");
  for (const [rid, ticket] of Object.entries(bugs || {})) if (/^[0-9a-z]{12}$/.test(rid) && Number.isInteger(Number(ticket))) lines.push(`  ["${rid}"] = ${Number(ticket)},`);
  lines.push("}");
  lines.push("DBCollectorBugsFailed = {");
  for (const [rid, why] of Object.entries(extra.failed || {})) if (/^[0-9a-z]{12}$/.test(rid)) lines.push(`  ["${rid}"] = ${luaStr(String(why || "refused").slice(0, 120))},`);
  lines.push("}");
  lines.push("DBCollectorBugsRetry = {");
  for (const [rid, why] of Object.entries(extra.retry || {})) if (/^[0-9a-z]{12}$/.test(rid)) lines.push(`  ["${rid}"] = ${luaStr(String(why || "not sent yet").slice(0, 120))},`);
  lines.push("}");
  // (R-8) the server's role for this PC: who may change farming routes in EyeKneed; left out while unknown
  if (["tester", "owner", "none"].includes(extra.role)) lines.push(`DBCollectorRole = "${extra.role}"`);
  // the answers on this PC's changed farming routes (EyeKneed tells the tester once)
  lines.push("DBCollectorRoutes = {");
  for (const [id, a] of Object.entries(extra.routes || {})) {
    if (!/^[0-9A-Za-z]{12}$/.test(id) || !a) continue;
    lines.push(a.ok ? `  ["${id}"] = { ok = true },` : `  ["${id}"] = { ok = false, x = ${luaStr(String(a.x || "").slice(0, 200).replace(/\|/g, "||"))} },`);
  }
  lines.push("}");
  // written whole or not at all (a cut-off Sent.lua is a Lua error in game)
  const tmp = path.join(dir, "Sent.lua.tmp");
  fs.writeFileSync(tmp, lines.join("\r\n") + "\r\n", "ascii");
  replaceFile(tmp, path.join(dir, "Sent.lua"));
  return true;
}
// a Lua string literal that stays plain ASCII: every byte outside printable ASCII (UTF-8 included) as \ddd
function luaStr(v) {
  let out = '"';
  for (const b of Buffer.from(String(v == null ? "" : v), "utf8")) {
    if (b === 34 || b === 92) out += "\\" + String.fromCharCode(b);
    else if (b >= 32 && b < 127) out += String.fromCharCode(b);
    else out += "\\" + String(b).padStart(3, "0");
  }
  return out + '"';
}
// BugNews.lua: the player's bug reports as the server has them (status, unread answers, the last messages) and which of
// the game's queued answers / thanks the app has sent (outDone). Its own file so writing it never touches Sent.lua.
function writeNews(wowPath, reports, outDone) {
  const dir = path.join(wowPath, "Interface", "AddOns", "ForeverDB_Collector");
  if (!fs.existsSync(dir)) return false;
  const sec = (ms) => Math.floor((Number(ms) || 0) / 1000);
  const L = ["-- written by ForeverDB Sync", "DBCollectorBugNewsAt = " + sec(Date.now()), "DBCollectorBugNews = {"];
  for (const r of (reports || []).slice(0, 50)) {
    const t = Number(r.ticket);
    if (!Number.isInteger(t) || t <= 0) continue;
    const msgs = (r.last || []).slice(-6).map((m) => `{ w = ${luaStr(m.who === "dev" ? "d" : "p")}, k = ${luaStr(m.kind || "msg")}, x = ${luaStr(String(m.text || "").slice(0, 400))}, at = ${sec(m.at)}, f = ${Math.max(0, Number(m.files) || 0)} }`);
    L.push(`  [${t}] = { s = ${luaStr(r.status || "new")}, u = ${Math.max(0, Number(r.unread) || 0)}, t = ${luaStr(String(r.title || "").slice(0, 120))}, r = ${luaStr(/^[0-9a-z]{12}$/.test(String(r.rid || "")) ? r.rid : "")}, th = ${r.thanked ? "true" : "false"}, up = ${sec(r.updated)}, m = { ${msgs.join(", ")} } },`);
  }
  L.push("}");
  L.push("DBCollectorBugsOutDone = {");
  for (const id of Object.keys(outDone || {})) if (/^[0-9a-z]{12}$/.test(id)) L.push(`  [${luaStr(id)}] = true,`);
  L.push("}");
  const file = path.join(dir, "BugNews.lua"), tmp = file + ".tmp";
  fs.writeFileSync(tmp, L.join("\r\n") + "\r\n", "ascii");
  fs.renameSync(tmp, file);
  return true;
}
const collectorInstalled = (wowPath) => fs.existsSync(path.join(wowPath, "Interface", "AddOns", "ForeverDB_Collector", "DBCollector.lua"));

// does a Sent.lua hold receipts? (lines end in \r\n)
const sentHasReceipts = (text) => /DBCollectorSent = \{\s*\[/.test(String(text || ""));

module.exports = { sentHasReceipts, TABLES, LABELS, dropSentScans, replaceFile, findWow, isWowPath, svFiles, readBatch, readBatches, writeSent, writeNews, luaStr, collectorInstalled };
