// Bug reports made in game with /bug (ForeverDB_Collector\BugReport.lua, saved variable ForeverDBBugs):
// reading them, finding their screenshots, and writing a ticket out for Claude (the bug triage chat).
"use strict";
const fs = require("fs");
const path = require("path");
const lua = require("./lua");
const col = require("./collector");

const SEV = { 1: "Small thing", 2: "Gets in the way", 3: "Broken / can't play" };
const STATUS = { new: "New", looking: "Looking into it", fixing: "Being fixed", fixed: "Fixed", wontfix: "Won't fix", duplicate: "Duplicate", "need-info": "Need more info" };
const arr = (v) => (Array.isArray(v) ? v : v && typeof v === "object" ? Object.keys(v).sort((a, b) => a - b).map((k) => v[k]) : []);

// every report waiting in the game's saved files (all accounts on this PC)
function readReports(wowPath) {
  const out = [];
  for (const a of col.svFiles(wowPath)) {
    let text;
    try { text = fs.readFileSync(a.file, "utf8"); } catch (e) { continue; }
    if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
    const b = lua.block(text, "ForeverDBBugs");
    if (!b) continue;
    let data;
    try { data = lua.parse(b.slice(b.indexOf("{"))); } catch (e) { continue; }
    for (const r of arr(data && data.reports)) {
      if (!r || typeof r !== "object" || !/^[0-9a-z]{12}$/.test(String(r.id || ""))) continue;
      const ctx = r.ctx && typeof r.ctx === "object" ? r.ctx : {};
      ctx.addons = arr(ctx.addons);
      ctx.errors = arr(ctx.errors);
      out.push({ account: a.account, rid: r.id, at: Number(r.at) || 0, addon: String(r.addon || ""), addonTitle: String(r.addonTitle || ""),
        title: String(r.title || ""), text: String(r.text || ""), sev: Number(r.sev) || 2, shots: arr(r.shots), ctx });
    }
  }
  return out;
}

// what the game queued for the app (ForeverDBBugs.out): answers to the developer, thanks, "read it in game"
// { id, k = "reply" | "thanks" | "seen", t = ticket, x = text, shots = { {name, t} }, at = seconds }
function readOut(wowPath) {
  const out = [];
  for (const a of col.svFiles(wowPath)) {
    let text;
    try { text = fs.readFileSync(a.file, "utf8"); } catch (e) { continue; }
    if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
    const b = lua.block(text, "ForeverDBBugs");
    if (!b) continue;
    let data;
    try { data = lua.parse(b.slice(b.indexOf("{"))); } catch (e) { continue; }
    for (const o of arr(data && data.out)) {
      if (!o || typeof o !== "object" || !/^[0-9a-z]{12}$/.test(String(o.id || ""))) continue;
      const k = String(o.k || ""), t = Number(o.t);
      if (!["reply", "thanks", "seen"].includes(k) || !Number.isInteger(t) || t <= 0) continue;
      // at = when it was queued; m = (a read) the time of the newest message the game showed
      out.push({ account: a.account, id: o.id, k, ticket: t, text: String(o.x || "").slice(0, 3000), shots: arr(o.shots).slice(0, 3), at: Number(o.at) || 0, m: Number(o.m) || 0 });
    }
  }
  return out;
}

// WoWScrnShot_MMDDYY_HHMMSS.jpg (local time) -> ms
function shotTime(name) {
  const m = /(\d\d)(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)/.exec(String(name || ""));
  if (!m) return null;
  return new Date(2000 + Number(m[3]), Number(m[1]) - 1, Number(m[2]), Number(m[4]), Number(m[5]), Number(m[6])).getTime();
}
// the screenshot file a report means: same time in its name (a few seconds either way), else written at that moment
function findShot(wowPath, shot, files) {
  const dir = path.join(wowPath, "Screenshots");
  if (!files) { try { files = fs.readdirSync(dir); } catch (e) { return null; } }
  const want = shotTime(shot && shot.name) || (shot && shot.t ? Number(shot.t) * 1000 : null);
  if (!want) return null;
  let best = null, bestGap = 1e9;
  for (const f of files) {
    if (!/^WoWScrnShot_.*\.(jpe?g|png|tga)$/i.test(f)) continue;
    const t = shotTime(f);
    const gap = t === null ? 1e9 : Math.abs(t - want);
    if (gap < bestGap) { best = f; bestGap = gap; }
  }
  if (best && bestGap <= 4000) return path.join(dir, best);
  // the name didn't match (renamed?): a file written within 8 seconds
  for (const f of files) {
    try { const st = fs.statSync(path.join(dir, f)); if (Math.abs(st.mtimeMs - want) <= 8000 && /\.(jpe?g|png)$/i.test(f)) return path.join(dir, f); } catch (e) { /* gone */ }
  }
  return null;
}
// a screenshot as a JPEG small enough to send (about 1 MB at most); nativeImage comes from Electron
function prepareShot(file, nativeImage) {
  let img = nativeImage.createFromPath(file);
  if (img.isEmpty()) return null;
  if (img.getSize().width > 1920) img = img.resize({ width: 1920, quality: "good" });
  for (const q of [85, 75, 65, 55, 45]) {
    const buf = img.toJPEG(q);
    if (buf.length <= 1150 * 1024) return buf.toString("base64");
  }
  img = img.resize({ width: 1280, quality: "good" });
  return img.toJPEG(60).toString("base64");
}

// ------------------------------------------------------------------ for Claude
const safe = (s) => String(s || "").replace(/[<>:"/\\|?*\u0000-\u001f]/g, " ").replace(/\s+/g, " ").trim().slice(0, 60).replace(/[. ]+$/, "");
const ticketName = (b) => "T-" + String(b.id).padStart(4, "0");
const folderName = (b) => ticketName(b) + " " + safe(b.title);
const when = (ms) => (ms ? new Date(ms).toISOString().replace("T", " ").slice(0, 16) + " UTC" : "?");
function fence(text) {
  const t = String(text || "");
  const ticks = t.includes("```") ? "~~~~" : "```";
  return ticks + "\n" + t.replace(/\s+$/, "") + "\n" + ticks;
}
// which addons the errors point at (same weighing as the server: the file an error happens in counts 3x)
function suspects(ctx) {
  const count = {};
  const folders = (t) => [...String(t || "").matchAll(/[Ii]nterface[\\/][Aa]dd[Oo]ns[\\/]([^\\/\s]+)[\\/]/g)].map((m) => m[1]).filter((f) => !/^Blizzard_/.test(f));
  for (const e of arr(ctx && ctx.errors)) {
    if (!e || typeof e !== "object" || e.old || e.vOld || e.off) continue;   // stale: an earlier session / updated since / addon now off
    const w = (Number(e.n) || 1) * (e.prev ? 0.5 : 1);
    const origin = folders(e.m)[0] || (e.a ? String(e.a) : "") || folders(e.s)[0];
    const all = new Set(folders(e.s));
    if (origin) { count[origin] = (count[origin] || 0) + 3 * w; all.delete(origin); }
    for (const f of all) count[f] = (count[f] || 0) + w;
  }
  return Object.entries(count).sort((a, b) => b[1] - a[1]).map(([f, n]) => ({ folder: f, weight: Math.round(n * 10) / 10 }));
}
const isStale = (e) => !!(e && (e.old || e.vOld || e.off));
function errorTags(e) {
  const t = [];
  if (e.prev) t.push("last session");
  if (e.old) t.push("earlier session" + (e.when ? " " + e.when : ""));
  if (e.vOld) t.push(`${e.a} was ${e.v} then, ${e.vNow} now`);
  else if (e.v) t.push(`${e.a} ${e.v}`);
  if (e.off) t.push(`${e.a} is switched off now`);
  if (e.k === "buggrabber") t.push("from BugGrabber");
  return t.length ? " (" + t.join(", ") + ")" : "";
}
function errorBlock(e, n) {
  return [`### ${n}. ${e.k === "blocked" ? "Blocked action" : "Error"}${e.a ? " in `" + e.a + "`" : ""} - ${e.n || 1}x${errorTags(e)}`, "",
    fence(String(e.m || "") + (e.s ? "\n\n" + e.s : "")), ""];
}

// ------------------------------------------------------------------ which chat fixes it
// Addon folder (and for Command Center the file) -> the chat that owns it; slugs as in the shared _Chat Jobs folder
const CHATS = {
  "command-center": "Command Center hub", unitframes: "Unit Frames", minimap: "Minimap", buffwatcher: "BuffWatcher", itemmenu: "ItemMenu",
  meter: "Damage Meter", summoner: "Summoner", rotational: "Rotational", questicus: "Questicus", eyekneed: "EyeKneed", everarrow: "EverArrow",
  "forever-db": "Forever DB", "bug-reporter": "Bug reporter", ccplates: "CCPlates", boab: "B.O.A.B.", buttonbox: "Button Box",
  photographer: "Photographer", reminders: "Reminders", messenger: "Messenger", healassist: "HealAssist", radialz: "Radialz",
  crawlercompendium: "Crawler Compendium", lexicon: "Lexicon", stinkyfart: "StinkyFart",
};
const CC_FILES = { "unitframes.lua": "unitframes", "minimap.lua": "minimap", "buffwatcher.lua": "buffwatcher", "itemmenu.lua": "itemmenu",
  "meter.lua": "meter", "summoner.lua": "summoner", "rotational.lua": "rotational", "itemdb.lua": "forever-db", "collector.lua": "forever-db" };
const FOLDERS = { commandcenter: "command-center", questicus: "questicus", questicusdev: "questicus", eyekneed: "eyekneed", ineed: "eyekneed",
  everarrow: "everarrow", everarrowdev: "everarrow", ccplates: "ccplates", ccboab: "boab", ccbuttonbox: "buttonbox", ccphotographer: "photographer",
  ccreminders: "reminders", ccmessenger: "messenger", healassist: "healassist", radialz: "radialz", crawlercompendium: "crawlercompendium",
  lexiconchat: "lexicon", stinkyfart: "stinkyfart", foreverdb_bugbutton: "bug-reporter" };
// folder (+ file inside it, when known) -> slug; null when it isn't one of Fatedfr's addons
function chatOf(folder, file) {
  const f = String(folder || "").toLowerCase();
  if (!f) return null;
  if (f === "commandcenter" && file) return CC_FILES[String(file).toLowerCase()] || "command-center";
  if (f === "foreverdb_collector" && /^bugreport\.lua$/i.test(file || "")) return "bug-reporter";
  if (FOLDERS[f]) return FOLDERS[f];
  if (/^questicus_/.test(f)) return "questicus";
  if (/^lexiconchat_/.test(f)) return "lexicon";
  if (/^foreverdb/.test(f)) return "forever-db";
  return null;
}
const SLUG_OK = (s) => Object.prototype.hasOwnProperty.call(CHATS, s);
// every place an error points at: [{ folder, file }] - the first is where it happened
function places(text) {
  return [...String(text || "").matchAll(/[Ii]nterface[\\/][Aa]dd[Oo]ns[\\/]([^\\/\s]+)[\\/]([^:\]"'\s]+?\.lua)/g)]
    .map((m) => ({ folder: m[1], file: m[2].split(/[\\/]/).pop() })).filter((p) => !/^Blizzard_/.test(p.folder));
}
// which chats a ticket should go to: fresh errors weigh in (where it happened 3x, the rest of the stack 1x, last
// session half), then the owner's pick and the player's pick. [{ slug, name, weight, why }], best first.
function chatsFor(b) {
  const c = b.ctx || {}, score = {}, why = {};
  const bump = (slug, w, reason) => { if (!slug) return; score[slug] = (score[slug] || 0) + w; (why[slug] = why[slug] || []).push(reason); };
  for (const e of arr(c.errors)) {
    if (!e || typeof e !== "object" || isStale(e)) continue;
    const w = (Number(e.n) || 1) * (e.prev ? 0.5 : 1);
    const ps = [...places(e.m), ...places(e.s)];
    const origin = ps[0] || (e.a ? { folder: e.a } : null);
    const first = origin && chatOf(origin.folder, origin.file);
    const label = (p) => p.folder + (p.file ? "/" + p.file : "");
    if (first) bump(first, 3 * w, `${e.k === "blocked" ? "blocked action" : "error"} in ${label(origin)} (${e.n || 1}x${e.prev ? ", last session" : ""})`);
    for (const p of ps.slice(1)) { const s = chatOf(p.folder, p.file); if (s && s !== first) bump(s, w, "in the stack: " + label(p)); }
  }
  const out = Object.keys(score).map((slug) => ({ slug, name: CHATS[slug], weight: Math.round(score[slug] * 10) / 10, why: [...new Set(why[slug])].slice(0, 3).join("; ") }))
    .sort((a, b2) => b2.weight - a.weight);
  const pick = (folder, reason) => { const s = chatOf(folder); if (s && !out.some((o) => o.slug === s)) out.push({ slug: s, name: CHATS[s], weight: 0, why: reason }); };
  if (b.guess && b.guess !== b.addon) pick(b.guess, "set as the addon it belongs to");
  pick(b.addon, "the player picked " + (b.addonTitle || b.addon));
  return out;
}

// ------------------------------------------------------------------ the job a chat gets (shared _Chat Jobs folder)
const jobsFile = (slug) => "jobs-" + slug + ".md";
function jobHeader(slug) {
  const name = CHATS[slug] || slug;
  return `# Bug jobs for ${name} (the ${name} chat)\nNewest first. ${name} chat: work on Open jobs (ask Jeffrey before deploying), then set Status to Done with the\nversion / commit and one player-friendly line. Never delete a job; move nothing. (Rules: README.md in this folder.)\n`;
}
function versionsIn(c, slug) {
  return arr(c.addons).filter((a) => { const f = String(a).split(" ")[0]; return chatOf(f) === slug; }).join(", ");
}
function jobText(b, slug, all, folder) {
  const c = b.ctx || {}, route = (all || []).find((x) => x.slug === slug) || {};
  const others = (all || []).filter((x) => x.slug !== slug).map((x) => x.slug);
  const mine = arr(c.errors).filter((e) => e && typeof e === "object" && [...places(e.m), ...places(e.s), ...(e.a ? [{ folder: e.a }] : [])].some((p) => chatOf(p.folder, p.file) === slug));
  const fresh = mine.filter((e) => !isStale(e)), stale = mine.filter(isStale);
  const quote = String(b.text || "").split(/\r?\n/).map((l) => "  > " + l).join("\n");
  const L = [];
  L.push(`## ${ticketName(b)} - ${String(b.title || "").replace(/\s+/g, " ")} - Status: Open`);
  L.push(`- Sent from ForeverDB Sync by Jeffrey ("Send to Claude" = his go-ahead), ${new Date().toISOString().slice(0, 16).replace("T", " ")} UTC. Ticket ${ticketName(b)} (${SEV[b.sev] || b.sev}), reported by ${b.nick || "a player"}, game ${c.game || "?"}, ${[c.zone, c.sub].filter(Boolean).join(" - ") || "?"}${c.map ? ` (uiMap ${c.map}${c.x != null ? `, ${c.x}, ${c.y}` : ""})` : ""}, level ${c.level || "?"} ${c.race || ""} ${c.class || ""}${c.faction ? ", " + c.faction : ""}.`);
  const v = versionsIn(c, slug);
  if (v) L.push(`- Installed: ${v}`);
  L.push(`- Player's words:\n${quote}`);
  L.push(`- Why this chat: ${route.why || "Jeffrey picked it"}.`);
  if (others.length) L.push(`- Also sent to: ${others.map(jobsFile).join(", ")} - fix your part, say in your Done line what the others need to know.`);
  if (b.note) L.push(`- Jeffrey's note: ${b.note}`);
  if (fresh.length) {
    L.push(`- Errors for this addon (${fresh.length}):`);
    for (const e of fresh) L.push("```\n" + (String(e.m || "") + (e.s ? "\n" + e.s : "")).trim() + "\n```" + errorTags(e));
  } else L.push("- No fresh Lua errors point at this addon - go by the player's words and the screenshots.");
  if (stale.length) L.push(`- ${stale.length} older error(s) for this addon are in ticket.md under "Older errors - probably fixed already" (earlier session / updated since / switched off): check the version before working on them.`);
  L.push(`- Full ticket + screenshots: ..\\${folder || bugs_folderName(b)}\\ticket.md${b.shots ? " (" + b.shots + " screenshot" + (b.shots === 1 ? "" : "s") + " next to it)" : ""}`);
  L.push("- What to fix: work it out from the report. Not yours? Set Status to \"Not ours - <which addon>\" and say why.");
  L.push("- Done: (write version / commit, what changed, and a \"Player line:\" for the reply the player sees)");
  return L.join("\n") + "\n";
}
// put a job into a chat's jobs file (newest first, under the header); false when that ticket is already there
function addJob(text, slug, job, ticket) {
  let t = text && text.trim() ? text.replace(/\r\n/g, "\n") : jobHeader(slug);
  if (new RegExp("^## " + ticket + " ", "m").test(t)) return null;
  const at = t.search(/^## /m);
  if (at < 0) return t.replace(/\n*$/, "\n\n") + job;
  return t.slice(0, at) + job + "\n" + t.slice(at);
}
// what each chat wrote back: { slug: { status, done, player } } for one ticket
function jobStatus(text, ticket) {
  const m = new RegExp("^## " + ticket + " - .*? - Status: (.+)$", "m").exec(String(text || "").replace(/\r\n/g, "\n"));
  if (!m) return null;
  const rest = String(text).replace(/\r\n/g, "\n").slice(m.index + m[0].length);
  const body = rest.split(/\n## /)[0];
  const done = /^- Done:\s*(.*(?:\n(?!- )[^\n]*)*)/m.exec(body);
  const doneText = done && !/^\(write version/.test(done[1].trim()) ? done[1].trim() : "";
  const player = /Player line:\s*"?([^"\n]+)"?/i.exec(doneText);
  return { status: m[1].trim(), done: doneText, player: player ? player[1].trim() : "" };
}

function ticketMarkdown(b, shotFiles = []) {
  const c = b.ctx || {};
  const sus = suspects(c);
  const routes = chatsFor(b);
  const L = [];
  L.push(`# Bug ticket ${ticketName(b)}: ${b.title}`, "");
  L.push("> For the **bug triage chat** of the Command Center project. Read `claude/bug-triage-notes.md` first: find which addon causes this,",
    "> send the job to that addon's chat (`claude/bug-jobs-<addon>.md`), and log it in `claude/bug-triage-log.md`.", "");
  L.push("## Summary", "");
  L.push(`- **Ticket:** ${ticketName(b)} (status: ${STATUS[b.status] || b.status || "New"})`);
  L.push(`- **Addon the player picked:** ${b.addonTitle || b.addon || "not sure / other"}${b.addon && b.addonTitle && b.addon !== b.addonTitle ? " (folder `" + b.addon + "`)" : ""}`);
  L.push(`- **Suspected from the Lua errors:** ${sus.length ? sus.slice(0, 4).map((s) => "`" + s.folder + "` (" + s.weight + ")").join(", ") : "no errors caught - go by the description"}`);
  if (b.guess && b.guess !== b.addon) L.push(`- **Server's guess / set by the owner:** \`${b.guess}\``);
  L.push(`- **Chats it goes to:** ${routes.length ? routes.map((r) => r.name + " (" + jobsFile(r.slug) + ")").join(", ") : "none worked out - pick one in the app"}`);
  L.push(`- **How bad:** ${SEV[b.sev] || b.sev}`);
  L.push(`- **Reported:** ${when(b.created)} by ${b.nick || "a player"}${c.character ? " (character " + c.character + ")" : ""}${b.reporterReports > 1 ? ` - ${b.reporterReports} reports from this player so far` : ""}`);
  L.push(`- **Game:** ${c.game || "?"}, ${c.locale || "?"}${c.realm ? ", realm " + c.realm : ""}`);
  L.push(`- **Where:** ${[c.zone, c.sub].filter(Boolean).join(" - ") || "?"}${c.map ? ` (uiMap ${c.map}${c.x != null ? `, ${c.x}, ${c.y}` : ""})` : ""}`);
  L.push(`- **Character:** level ${c.level || "?"} ${c.race || ""} ${c.class || ""} (${c.faction || "?"}), ${c.group || "solo"}${c.combat ? ", in combat when reported" : ""}${c.fps ? `, ${c.fps} fps` : ""}`);
  if (b.note) L.push(`- **Owner's note:** ${b.note}`);
  L.push("", "## What the player wrote", "", fence(b.text), "");
  if (shotFiles.length) {
    L.push("## Screenshots", "", ...shotFiles.map((f, i) => `${i + 1}. \`${f}\` (next to this file)`), "");
  } else if (b.shots) L.push("## Screenshots", "", `${b.shots} screenshot(s) on the ticket - not exported.`, "");
  const errs = arr(c.errors).filter((e) => e && typeof e === "object");
  const fresh = errs.filter((e) => !isStale(e)), stale = errs.filter(isStale);
  L.push(`## Lua errors (${fresh.length})`, "");
  if (!fresh.length) L.push(c.errorsHooked === false ? "The error catcher wasn't running." : "None caught in this or the last session.", "");
  fresh.forEach((e, i) => L.push(...errorBlock(e, i + 1)));
  if (stale.length) {
    L.push(`## Older errors - probably fixed already (${stale.length})`, "", "From an earlier session, an addon updated since, or an addon that's switched off now. Not counted for the suspected addon. Check the version / time before working on one.", "");
    stale.forEach((e, i) => L.push(...errorBlock(e, i + 1)));
  }
  const addons = arr(c.addons);
  L.push(`## Addons loaded (${addons.length}; * = Fatedfr's)`, "", addons.length ? addons.map((a) => "- " + a).join("\n") : "(none listed)", "");
  if (b.reply) L.push("## Reply already sent to the player", "", b.reply, "");
  L.push("---", `Exported from ForeverDB Sync ${when(Date.now())}. Ticket data: ${JSON.stringify({ id: b.id, addon: b.addon, guess: b.guess, sev: b.sev, status: b.status })}`);
  return L.join("\n") + "\n";
}

const bugs_folderName = (b) => folderName(b);
module.exports = { SEV, STATUS, CHATS, readReports, readOut, shotTime, findShot, prepareShot, suspects, ticketMarkdown, ticketName, folderName, safe,
  isStale, chatOf, chatsFor, jobsFile, jobHeader, jobText, addJob, jobStatus, SLUG_OK };
