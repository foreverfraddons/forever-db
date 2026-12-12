// What the app tells the server every few minutes for the owner's Collectors page: is the game running, when was it
// last played, which game version, and which addons are installed (with versions and whether they're switched on).
"use strict";
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const { execFile } = require("child_process");

// is WoW running? (Windows: tasklist; any Wow*.exe counts)
function gameRunning() {
  return new Promise((resolve) => {
    if (process.platform !== "win32") return resolve(false);
    execFile("tasklist", ["/fo", "csv", "/nh"], { windowsHide: true, timeout: 15000, maxBuffer: 8 * 1024 * 1024 }, (err, out) => {
      if (err) return resolve(false);
      resolve(/^"wow[^"]*\.exe"/im.test(String(out)));
    });
  });
}

// the game writes its saved files on every logout / reload: the newest one is when it was last played
function lastPlayed(wowPath) {
  let newest = 0;
  const root = path.join(wowPath, "WTF", "Account");
  let accounts = [];
  try { accounts = fs.readdirSync(root, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name); } catch (e) { return 0; }
  for (const a of accounts) {
    const dir = path.join(root, a, "SavedVariables");
    let files = [];
    try { files = fs.readdirSync(dir); } catch (e) { continue; }
    for (const f of files) {
      if (!/\.lua$/i.test(f)) continue;
      try { newest = Math.max(newest, fs.statSync(path.join(dir, f)).mtimeMs); } catch (e) { /* gone */ }
    }
  }
  return Math.round(newest);
}

// game version from the launcher's .build.info (next to the _forever_ folder): the row whose product / folder fits
function gameVersion(wowPath) {
  let text;
  try { text = fs.readFileSync(path.join(path.dirname(wowPath), ".build.info"), "utf8"); } catch (e) { return ""; }
  const lines = text.split(/\r?\n/).filter(Boolean);
  if (lines.length < 2) return "";
  const head = lines[0].split("|").map((h) => h.split("!")[0].toLowerCase());
  const vi = head.indexOf("version"), pi = head.indexOf("product");
  if (vi < 0) return "";
  const rows = lines.slice(1).map((l) => l.split("|"));
  const folder = path.basename(wowPath).replace(/_/g, "").toLowerCase();       // "_forever_" -> "forever"
  const row = rows.find((r) => pi >= 0 && String(r[pi] || "").toLowerCase().includes(folder)) || rows.find((r) => pi >= 0 && /forever/i.test(r[pi] || "")) || rows[0];
  return String(row[vi] || "").slice(0, 40);
}

function tocOf(dir, name) {
  let text = "";
  for (const f of [name + ".toc", name + "_Vanilla.toc", name + "-Classic.toc"]) {
    try { text = fs.readFileSync(path.join(dir, f), "utf8"); break; } catch (e) { /* next */ }
  }
  if (!text) return null;
  const field = (k) => { const m = new RegExp("^## " + k + ":\\s*(.*)$", "mi").exec(text); return m ? m[1].trim() : ""; };
  return { title: field("Title").replace(/\|c[0-9a-f]{8}|\|r|\|T.*?\|t/gi, "").slice(0, 80), version: field("Version").slice(0, 40),
    author: field("Author"), site: field("X-Website"), module: !!field("X-CommandCenter-Module") };
}

// which addons are switched on: the newest AddOns.txt of any character (WTF\Account\<acc>\<realm>\<char>\AddOns.txt)
function enabledMap(wowPath) {
  const root = path.join(wowPath, "WTF", "Account");
  let best = null, bestAt = 0;
  const walk = (dir, depth) => {
    let items = [];
    try { items = fs.readdirSync(dir, { withFileTypes: true }); } catch (e) { return; }
    for (const it of items) {
      const p = path.join(dir, it.name);
      if (it.isDirectory() && depth < 3 && it.name !== "SavedVariables") walk(p, depth + 1);
      else if (it.isFile() && it.name.toLowerCase() === "addons.txt") {
        try { const st = fs.statSync(p); if (st.mtimeMs > bestAt) { bestAt = st.mtimeMs; best = p; } } catch (e) { /* gone */ }
      }
    }
  };
  walk(root, 0);
  const map = {};
  if (!best) return map;
  try {
    for (const l of fs.readFileSync(best, "utf8").split(/\r?\n/)) {
      const m = /^([^:]+):\s*(enabled|disabled)/i.exec(l.trim());
      if (m) map[m[1].trim().toLowerCase()] = /enabled/i.test(m[2]);
    }
  } catch (e) { /* none */ }
  return map;
}

// every addon folder with a toc: { n: folder, t: title, v: version, on, mine }
function addons(wowPath) {
  const dir = path.join(wowPath, "Interface", "AddOns");
  let folders = [];
  try { folders = fs.readdirSync(dir, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name); } catch (e) { return []; }
  const on = enabledMap(wowPath);
  const out = [];
  for (const n of folders.sort((a, b) => a.localeCompare(b))) {
    if (n.startsWith("_") || n.startsWith(".")) continue;
    const toc = tocOf(path.join(dir, n), n);
    if (!toc) continue;
    const mine = /fatedfr/i.test(toc.author) || /foreverfraddons/i.test(toc.site) || toc.module;
    // not listed in AddOns.txt = the game's default (switched on)
    out.push({ n, t: toc.title || n, v: toc.version, on: on[n.toLowerCase()] !== false, mine });
    if (out.length >= 400) break;
  }
  return out;
}
const hashOf = (list) => crypto.createHash("sha256").update(JSON.stringify(list)).digest("hex").slice(0, 24);

async function report(wowPath, appVersion) {
  const ok = !!wowPath && fs.existsSync(path.join(wowPath, "Interface", "AddOns"));
  const list = ok ? addons(wowPath) : [];
  return {
    app: appVersion, os: process.platform + " " + (process.getSystemVersion ? process.getSystemVersion() : ""),
    wow: ok, running: await gameRunning(), lastPlayed: ok ? lastPlayed(wowPath) : 0, game: ok ? gameVersion(wowPath) : "",
    addonsHash: list.length ? hashOf(list) : "", list,
  };
}

module.exports = { report, addons, gameVersion, lastPlayed, enabledMap, gameRunning, hashOf };
