// Dev portal, app side: puts an addon straight from its GitHub repository (one exact commit) into the game's
// AddOns folder, so a tester gets a fix without a CurseForge release - and puts the release version back.
//
// - Every folder in the repository that holds "<folder>/<folder>.toc" (top level or one level down, e.g.
//   Locales/Questicus_deDE) is an addon folder; paths listed under "ignore:" in the repository's .pkgmeta are left out.
// - Before the first test build replaces a folder, the installed (release) copy is moved to
//   <game>\_ForeverDB-Sync-backups\<folder>; "Back to release" moves it back.
// - Files under Media\ that the release has and the repository doesn't (e.g. Questicus' map art, which only the
//   release workflow adds) are carried over from the installed copy.
// - Each test folder gets a small marker file, .fdbsync-dev.json: what was installed, from where.
"use strict";
const fs = require("fs");
const path = require("path");
const zlib = require("zlib");

const MARK = ".fdbsync-dev.json";
// repositories renamed on GitHub: a test build installed from the old name belongs to the new one (requests-sync-app R-6)
const RENAMED = { "foreverfraddons/ccmessenger": "foreverfraddons/Psst-" };
// repositories taken out of the portal: no longer followed (their test builds can still go back to the release)
const REMOVED = ["foreverfraddons/commandcenter"];
const repoName = (r) => RENAMED[String(r || "").toLowerCase()] || r;
const TMP = ".fdbsync-new", OLD = ".fdbsync-old";
const NAME_OK = /^[A-Za-z0-9_\-.]+$/;

// ---------------------------------------------------------------- a small zip reader (GitHub's zipballs)
function unzip(buf) {
  let eocd = -1;
  for (let i = buf.length - 22; i >= Math.max(0, buf.length - 66000); i--) if (buf.readUInt32LE(i) === 0x06054b50) { eocd = i; break; }
  if (eocd < 0) throw new Error("Not a zip file.");
  const count = buf.readUInt16LE(eocd + 10);
  let p = buf.readUInt32LE(eocd + 16);
  const files = [];
  for (let n = 0; n < count; n++) {
    if (buf.readUInt32LE(p) !== 0x02014b50) throw new Error("Damaged zip file.");
    const method = buf.readUInt16LE(p + 10), csize = buf.readUInt32LE(p + 20), size = buf.readUInt32LE(p + 24);
    const nlen = buf.readUInt16LE(p + 28), xlen = buf.readUInt16LE(p + 30), clen = buf.readUInt16LE(p + 32);
    const local = buf.readUInt32LE(p + 42);
    const name = buf.toString("utf8", p + 46, p + 46 + nlen);
    p += 46 + nlen + xlen + clen;
    if (name.endsWith("/")) continue;
    const lstart = local + 30 + buf.readUInt16LE(local + 26) + buf.readUInt16LE(local + 28);
    const raw = buf.subarray(lstart, lstart + csize);
    const data = method === 0 ? raw : method === 8 ? zlib.inflateRawSync(raw) : null;
    if (!data) throw new Error("Unsupported zip compression in " + name);
    if (data.length !== size) throw new Error("Damaged file in the zip: " + name);
    files.push({ name, data });
  }
  return files;
}

// ---------------------------------------------------------------- which folders are addons
function ignoredPaths(pkgmeta) {
  const out = [];
  let inIgnore = false;
  for (const line of String(pkgmeta || "").split(/\r?\n/)) {
    if (/^ignore:\s*$/.test(line)) { inIgnore = true; continue; }
    if (inIgnore) {
      const m = /^\s+-\s+(.+?)\s*$/.exec(line);
      if (m) out.push(m[1].replace(/^["']|["']$/g, "").replace(/\\/g, "/").replace(/\/+$/, ""));
      else if (/^\S/.test(line)) inIgnore = false;
    }
  }
  return out;
}
// files of the zip grouped into addon folders: { Questicus: [{ rel, data }], Questicus_deDE: [...] }
function addonFolders(files) {
  const root = files.length ? files[0].name.split("/")[0] + "/" : "";
  const inRepo = files.filter((f) => f.name.startsWith(root)).map((f) => ({ path: f.name.slice(root.length), data: f.data }));
  const pkg = inRepo.find((f) => f.path === ".pkgmeta");
  const ignore = ignoredPaths(pkg && pkg.data.toString("utf8"));
  const isIgnored = (p) => ignore.some((i) => p === i || p.startsWith(i + "/"));
  const tocs = new Set(inRepo.map((f) => f.path));
  const dirs = [];
  for (const f of inRepo) {
    const parts = f.path.split("/");
    if (parts.length < 2 || parts.length > 3) continue;
    const dir = parts.slice(0, -1).join("/"), base = parts[parts.length - 2];
    if (parts[parts.length - 1] === base + ".toc" && NAME_OK.test(base) && !isIgnored(dir) && !dir.startsWith(".")) dirs.push({ dir, base });
  }
  const out = {};
  for (const { dir, base } of dirs) {
    if (out[base]) continue;                                       // first one wins
    out[base] = inRepo.filter((f) => f.path.startsWith(dir + "/") && !isIgnored(f.path))
      .map((f) => ({ rel: f.path.slice(dir.length + 1), data: f.data }))
      // (audit 2026-12-13) "\\" is a folder separator on Windows: "..\\..\\x.lua" got past the ".." check; ":" makes a drive
      .filter((f) => f.rel && !/[\\:]/.test(f.rel) && !f.rel.startsWith("/") && !f.rel.split("/").some((s) => s === ".." || s === "." || s === ""));
  }
  void tocs;
  return out;
}

// ---------------------------------------------------------------- the game's folders
const addonsDir = (wow) => path.join(wow, "Interface", "AddOns");
const backupDir = (wow) => path.join(wow, "_ForeverDB-Sync-backups");
function markerOf(dir) {
  try { return JSON.parse(fs.readFileSync(path.join(dir, MARK), "utf8")); } catch (e) { return null; }
}
function tocVersion(file) {
  try { const m = /^## Version:\s*(.+?)\s*$/m.exec(fs.readFileSync(file, "utf8")); return m ? m[1] : ""; } catch (e) { return ""; }
}
// the version the game has of each folder a repository makes (for "Release version 0.9.040")
function versions(wow, names) {
  const out = {};
  for (const n of names) { const v = tocVersion(path.join(addonsDir(wow), n, n + ".toc")); if (v) out[n] = v; }
  return out;
}
function listFiles(dir, prefix = "") {
  let out = [];
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const rel = prefix ? prefix + "/" + e.name : e.name;
    if (e.isDirectory()) out = out.concat(listFiles(path.join(dir, e.name), rel)); else out.push(rel);
  }
  return out;
}
// what is installed from test builds: { Questicus: { repo, branch, sha, message, at, folders }, ... } keyed by repo
function status(wow) {
  const out = {};
  let names = [];
  try { names = fs.readdirSync(addonsDir(wow)); } catch (e) { return out; }
  for (const n of names) {
    const m = markerOf(path.join(addonsDir(wow), n));
    if (!m || !m.repo) continue;
    m.repo = repoName(m.repo);
    delete m.media;                                        // (only restore() needs it; it reads the marker itself)
    const s = out[m.repo] || (out[m.repo] = Object.assign({}, m, { folders: [], version: tocVersion(path.join(addonsDir(wow), n, n + ".toc")) }));
    s.folders.push(n);
    s.backups = (s.backups || 0) + (fs.existsSync(path.join(backupDir(wow), n)) ? 1 : 0);
  }
  return out;
}

const APP_MARK = "-- written by ForeverDB Sync";
function install(wow, repo, info, zipBuf) {
  const root = addonsDir(wow);
  if (!fs.existsSync(root)) throw new Error("No AddOns folder in the game folder.");
  const folders = addonFolders(unzip(zipBuf));
  const names = Object.keys(folders);
  if (!names.length) throw new Error("No addon folder found in " + repo + ".");
  const mark = { repo, branch: info.branch || "", sha: info.sha, number: info.number || null, message: info.message || "", at: Date.now(), media: {} };
  // the repository's own Media files, so "back to release" carries over only what the player added (not the test build's art)
  for (const n of names) mark.media[n] = folders[n].map((f) => f.rel).filter((r) => /^media\//i.test(r)).slice(0, 5000);
  fs.mkdirSync(backupDir(wow), { recursive: true });
  try {
    for (const n of names) {
      const tmp = path.join(root, n + TMP), live = path.join(root, n);
      fs.rmSync(tmp, { recursive: true, force: true });
      for (const f of folders[n]) {
        const dest = path.join(tmp, ...f.rel.split("/"));
        if (!path.resolve(dest).startsWith(path.resolve(tmp) + path.sep)) throw new Error("A file in " + repo + " points outside its folder - not installed.");
        fs.mkdirSync(path.dirname(dest), { recursive: true });
        fs.writeFileSync(dest, f.data);
      }
      // art the release adds (Media\...) and the repository doesn't have: keep the installed copy's
      if (fs.existsSync(live)) {
        const have = new Set(folders[n].map((f) => f.rel.toLowerCase()));
        for (const rel of listFiles(live)) {
          if (!/^media\//i.test(rel) || have.has(rel.toLowerCase())) continue;
          const dest = path.join(tmp, ...rel.split("/"));
          fs.mkdirSync(path.dirname(dest), { recursive: true });
          fs.copyFileSync(path.join(live, ...rel.split("/")), dest);
        }
      }
      // files ForeverDB Sync writes into the addon's folder (CC Tester's Tests.lua / Results.lua, ...): the app's copy
      // stays in place of the repository's empty one (requests-sync-app.md R-1), so a test build never loses them
      if (fs.existsSync(live)) {
        for (const e of fs.readdirSync(live, { withFileTypes: true })) {
          if (!e.isFile() || !/\.lua$/i.test(e.name)) continue;
          const src = path.join(live, e.name);
          let head = "";
          try { const fd = fs.openSync(src, "r"); const b = Buffer.alloc(40); const n = fs.readSync(fd, b, 0, 40, 0); fs.closeSync(fd); head = b.slice(0, n).toString("latin1"); } catch (err) { continue; }
          if (head.startsWith(APP_MARK)) fs.copyFileSync(src, path.join(tmp, e.name));
        }
      }
      fs.writeFileSync(path.join(tmp, MARK), JSON.stringify(Object.assign({}, mark, { media: mark.media[n] }), null, 1));
    }
    for (const n of names) {
      const tmp = path.join(root, n + TMP), live = path.join(root, n), old = path.join(root, n + OLD), bak = path.join(backupDir(wow), n);
      fs.rmSync(old, { recursive: true, force: true });
      if (fs.existsSync(live)) {
        // the first test build keeps the release copy; later ones replace the previous test build
        if (!markerOf(live) && !fs.existsSync(bak)) fs.renameSync(live, bak); else fs.renameSync(live, old);
      }
      try { fs.renameSync(tmp, live); } catch (e) { if (fs.existsSync(old)) fs.renameSync(old, live); throw e; }
      fs.rmSync(old, { recursive: true, force: true });
    }
  } finally {
    for (const n of names) fs.rmSync(path.join(root, n + TMP), { recursive: true, force: true });
  }
  return Object.assign(mark, { folders: names, media: undefined });
}

// back to the release copy that was kept; a folder with no kept copy is removed (reinstall it from CurseForge)
function restore(wow, repo) {
  const root = addonsDir(wow);
  const s = status(wow)[repo];
  if (!s) return { restored: [], removed: [] };
  const restored = [], removed = [];
  for (const n of s.folders) {
    const live = path.join(root, n), bak = path.join(backupDir(wow), n), old = path.join(root, n + OLD);
    // the player's own files under Media\ added since (Welcome Mat's pictures and music, R-7) go back with the release copy
    if (fs.existsSync(bak)) {
      const m = markerOf(live) || {};
      const have = new Set(listFiles(bak).concat(Array.isArray(m.media) ? m.media : []).map((r) => r.toLowerCase()));
      for (const rel of listFiles(live)) {
        if (!/^media\//i.test(rel) || have.has(rel.toLowerCase())) continue;
        const dest = path.join(bak, ...rel.split("/"));
        fs.mkdirSync(path.dirname(dest), { recursive: true });
        fs.copyFileSync(path.join(live, ...rel.split("/")), dest);
      }
    }
    fs.rmSync(old, { recursive: true, force: true });
    fs.renameSync(live, old);
    if (fs.existsSync(bak)) { fs.renameSync(bak, live); restored.push(n); } else removed.push(n);
    fs.rmSync(old, { recursive: true, force: true });
  }
  return { restored, removed };
}

module.exports = { repoName, RENAMED, REMOVED, unzip, ignoredPaths, addonFolders, status, install, restore, versions, tocVersion, MARK };
