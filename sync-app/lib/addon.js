// Keeps the ForeverDB addon in the game's AddOns folder up to date, straight from the repository.
// What is installed is always a published version: the version number comes from ForeverDB/ForeverDB.toc on
// main (stamped only when a build is published) and the files come from that version's git tag (v<version>).
"use strict";
const fs = require("fs");
const path = require("path");

const RAW = "https://raw.githubusercontent.com/foreverfraddons/forever-db/";
const ALWAYS = ["ForeverDB", "ForeverDB_Collector", "ForeverDB_BugButton", "ForeverDB_Nav", "ForeverDB_Nav_Instances"];   // installed for every sync user
// (ForeverDB_BugButton: a player who doesn't want it unticks it in the game's AddOns list - that stays as they set it)
// ForeverDB_Nav (the walking map, ~16 MB) keeps its own version: it only changes when the map is rebuilt, so it is
// downloaded only when the tag's ForeverDB_Nav.toc names a version the player doesn't have
const IF_PRESENT = ["ForeverDB_Full", "ForeverDB_Locales"];    // only updated when the player already has them
const LICENCES = ["LICENSE-DATA.txt", "LICENSE-GPL.txt", "LICENSE-pfQuest.txt", "LICENSE-AllTheThings.txt", "LICENSE-DropTables.txt", "LICENSE-InFlight.txt"];
const TMP = ".fdbsync-new", OLD = ".fdbsync-old";

const versionOf = (toc) => { const m = /^## Version:\s*(\S+)/m.exec(toc || ""); return m ? m[1] : ""; };
const parts = (v) => String(v).split(".").map((n) => Number(n) || 0);
function newer(a, b) {
  const x = parts(a), y = parts(b);
  for (let i = 0; i < Math.max(x.length, y.length); i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0);
  return false;
}
const addonsDir = (wow) => path.join(wow, "Interface", "AddOns");
function installed(wow) {
  const out = {};
  for (const f of [...ALWAYS, ...IF_PRESENT]) {
    try { out[f] = versionOf(fs.readFileSync(path.join(addonsDir(wow), f, f + ".toc"), "utf8")) || "?"; } catch (e) { /* not installed */ }
  }
  return out;
}
// the published version (cheap to ask often: the server answers "not changed" when the tag is the same)
async function published(etag) {
  const r = await fetch(RAW + "main/ForeverDB/ForeverDB.toc", { headers: etag ? { "if-none-match": etag } : {}, signal: AbortSignal.timeout(20000) });
  if (r.status === 304) return { same: true };
  if (!r.ok) throw new Error("GitHub answered " + r.status);
  const version = versionOf(await r.text());
  if (!/^\d{4}\.\d{2}\.\d{2}\.\d+$/.test(version)) throw new Error("Couldn't read the published version.");
  return { version, etag: r.headers.get("etag") || "" };
}
function filesOf(toc) {
  const files = [];
  for (const line of toc.split(/\r?\n/)) {
    const f = line.trim();
    if (!f || f.startsWith("#")) continue;
    if (!/^[A-Za-z0-9_.\-]+\.lua$/.test(f)) throw new Error("Unexpected file name in the addon's list: " + f);
    files.push(f);
  }
  return files;
}
// art and other non-Lua files a folder needs: "## X-Extra-Files: icon.tga Media/bug.tga" in its toc
function extrasOf(toc) {
  const m = /^## X-Extra-Files:(.*)$/m.exec(toc || "");
  const out = [];
  for (const f of (m ? m[1].trim().split(/\s+/) : [])) {
    if (!f) continue;
    if (!/^[A-Za-z0-9_\-]+(\/[A-Za-z0-9_\-]+)*\.(tga|blp|ogg|mp3|ttf)$/.test(f)) throw new Error("Unexpected extra file in the addon's list: " + f);
    out.push(f);
  }
  return out;
}

// download one folder of one version into a new folder next to the AddOns; null when that version has no such folder,
// "same" when the folder's own version there is the one installed (nothing to download)
async function fetchFolder(get, version, folder, dir, haveVersion) {
  const base = RAW + "v" + version + "/" + folder + "/";
  const tocRes = await get(base + folder + ".toc");
  if (tocRes.status === 404) return null;
  if (!tocRes.ok) throw new Error(folder + ": GitHub answered " + tocRes.status);
  const toc = await tocRes.text();
  const own = versionOf(toc);
  if (own && haveVersion && own === haveVersion) return "same";
  const files = filesOf(toc);
  if (!files.length) throw new Error(folder + ": empty file list");
  fs.rmSync(dir, { recursive: true, force: true });
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, folder + ".toc"), toc);
  for (const f of files) {
    const r = await get(base + f);
    if (!r.ok) throw new Error(folder + "/" + f + ": GitHub answered " + r.status);
    const buf = Buffer.from(await r.arrayBuffer());
    if (buf.length < 10) throw new Error(folder + "/" + f + " came back empty");
    fs.writeFileSync(path.join(dir, f), buf);
  }
  for (const f of extrasOf(toc)) {
    const r = await get(base + f);
    if (!r.ok) throw new Error(folder + "/" + f + ": GitHub answered " + r.status);
    const buf = Buffer.from(await r.arrayBuffer());
    fs.mkdirSync(path.dirname(path.join(dir, f)), { recursive: true });
    fs.writeFileSync(path.join(dir, f), buf);
  }
  for (const f of LICENCES) {
    const r = await get(base + f);
    if (r.ok) fs.writeFileSync(path.join(dir, f), Buffer.from(await r.arrayBuffer()));
  }
  return files.length;
}

// Sent.lua belongs to this PC (written by the sync): keep it through an update of the collector
function carryOver(folder, from, to) {
  if (folder !== "ForeverDB_Collector") return;
  // (BugNews.lua too: the player's bug report news, written by this app)
  for (const name of ["Sent.lua", "BugNews.lua"]) {
    const mine = path.join(from, name);
    try { if (fs.existsSync(mine) && /written by/.test(fs.readFileSync(mine, "utf8"))) fs.copyFileSync(mine, path.join(to, name)); } catch (e) { /* the next sync writes it again */ }
  }
}

// bring the game's copy to `version`. Folders are swapped whole, so the game never sees half an addon.
async function update(wow, version, { get = (u) => fetch(u, { signal: AbortSignal.timeout(10 * 60000) }), onStep } = {}) {
  const root = addonsDir(wow);
  if (!fs.existsSync(root)) throw new Error("No AddOns folder in the game folder.");
  const have = installed(wow);
  const want = [...ALWAYS, ...IF_PRESENT.filter((f) => have[f])];
  const ready = [], same = [];
  try {
    for (const folder of want) {
      if (have[folder] === version) continue;
      if (onStep) onStep("Downloading " + folder + " ...");
      const tmp = path.join(root, folder + TMP);
      const got = await fetchFolder(get, version, folder, tmp, have[folder]);
      if (got === "same") { same.push(folder); continue; }
      if (got !== null) ready.push(folder);
    }
    const done = [];
    for (const folder of ready) {
      const live = path.join(root, folder), tmp = path.join(root, folder + TMP), old = path.join(root, folder + OLD);
      fs.rmSync(old, { recursive: true, force: true });
      const had = fs.existsSync(live);
      if (had) { carryOver(folder, live, tmp); fs.renameSync(live, old); }
      try { fs.renameSync(tmp, live); } catch (e) { if (had) fs.renameSync(old, live); throw e; }
      fs.rmSync(old, { recursive: true, force: true });
      done.push(folder);
    }
    return { version, folders: done, same };
  } finally {
    for (const folder of want) fs.rmSync(path.join(root, folder + TMP), { recursive: true, force: true });
  }
}

module.exports = { versionOf, newer, installed, published, filesOf, extrasOf, update, ALWAYS, IF_PRESENT };
