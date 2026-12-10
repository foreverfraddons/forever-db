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
    if (!e || typeof e !== "object") continue;
    const w = (Number(e.n) || 1) * (e.prev ? 0.5 : 1);
    const origin = folders(e.m)[0] || (e.a ? String(e.a) : "") || folders(e.s)[0];
    const all = new Set(folders(e.s));
    if (origin) { count[origin] = (count[origin] || 0) + 3 * w; all.delete(origin); }
    for (const f of all) count[f] = (count[f] || 0) + w;
  }
  return Object.entries(count).sort((a, b) => b[1] - a[1]).map(([f, n]) => ({ folder: f, weight: Math.round(n * 10) / 10 }));
}
function ticketMarkdown(b, shotFiles = []) {
  const c = b.ctx || {};
  const sus = suspects(c);
  const L = [];
  L.push(`# Bug ticket ${ticketName(b)}: ${b.title}`, "");
  L.push("> For the **bug triage chat** of the Command Center project. Read `claude/bug-triage-notes.md` first: find which addon causes this,",
    "> send the job to that addon's chat (`claude/bug-jobs-<addon>.md`), and log it in `claude/bug-triage-log.md`.", "");
  L.push("## Summary", "");
  L.push(`- **Ticket:** ${ticketName(b)} (status: ${STATUS[b.status] || b.status || "New"})`);
  L.push(`- **Addon the player picked:** ${b.addonTitle || b.addon || "not sure / other"}${b.addon && b.addonTitle && b.addon !== b.addonTitle ? " (folder `" + b.addon + "`)" : ""}`);
  L.push(`- **Suspected from the Lua errors:** ${sus.length ? sus.slice(0, 4).map((s) => "`" + s.folder + "` (" + s.weight + ")").join(", ") : "no errors caught - go by the description"}`);
  if (b.guess && b.guess !== b.addon) L.push(`- **Server's guess / set by the owner:** \`${b.guess}\``);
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
  const errs = arr(c.errors);
  L.push(`## Lua errors (${errs.length})`, "");
  if (!errs.length) L.push(c.errorsHooked === false ? "The error catcher wasn't running." : "None caught in this or the last session.", "");
  errs.forEach((e, i) => {
    if (!e || typeof e !== "object") return;
    L.push(`### ${i + 1}. ${e.k === "blocked" ? "Blocked action" : "Error"}${e.a ? " in `" + e.a + "`" : ""} - ${e.n || 1}x${e.prev ? " (last session)" : ""}${e.k === "buggrabber" ? " (from BugGrabber)" : ""}`, "");
    L.push(fence(String(e.m || "") + (e.s ? "\n\n" + e.s : "")), "");
  });
  const addons = arr(c.addons);
  L.push(`## Addons loaded (${addons.length}; * = Fatedfr's)`, "", addons.length ? addons.map((a) => "- " + a).join("\n") : "(none listed)", "");
  if (b.reply) L.push("## Reply already sent to the player", "", b.reply, "");
  L.push("---", `Exported from ForeverDB Sync ${when(Date.now())}. Ticket data: ${JSON.stringify({ id: b.id, addon: b.addon, guess: b.guess, sev: b.sev, status: b.status })}`);
  return L.join("\n") + "\n";
}

module.exports = { SEV, STATUS, readReports, shotTime, findShot, prepareShot, suspects, ticketMarkdown, ticketName, folderName, safe };
