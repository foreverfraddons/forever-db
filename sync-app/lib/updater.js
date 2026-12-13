// Built-in updater: looks at this repository's releases for a newer "sync-app-v<version>", downloads its
// installer, checks it against the SHA-256 GitHub lists for the file, and runs it.
// Only ever downloads from this repository's own release downloads.
"use strict";
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

const REPO = "foreverfraddons/forever-db";
const API = `https://api.github.com/repos/${REPO}/releases?per_page=30`;
const ASSET_PREFIX = `https://github.com/${REPO}/releases/download/sync-app-v`;

function parseVersion(v) {
  const m = /^(\d+)\.(\d+)\.(\d+)$/.exec(String(v || ""));
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : null;
}
function newer(a, b) {            // is a newer than b
  const x = parseVersion(a), y = parseVersion(b);
  if (!x || !y) return false;
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i];
  return false;
}
// the newest installer in a releases list that is newer than `current`
function pick(releases, current) {
  let best = null;
  for (const r of Array.isArray(releases) ? releases : []) {
    const m = /^sync-app-v(\d+\.\d+\.\d+)$/.exec(r && r.tag_name);
    if (!m || r.draft || r.prerelease || !newer(m[1], current)) continue;
    const asset = (r.assets || []).find((a) => /^ForeverDB-Sync-Setup-[\d.]+\.exe$/.test(a.name)
      && String(a.browser_download_url).startsWith(ASSET_PREFIX + m[1] + "/"));
    if (!asset) continue;
    if (!best || newer(m[1], best.version)) {
      best = { version: m[1], url: asset.browser_download_url, name: asset.name, size: asset.size,
        sha256: /^sha256:[0-9a-f]{64}$/.test(asset.digest || "") ? asset.digest.slice(7) : "" };
    }
  }
  return best;
}
// The newest version number, cheap enough to ask every 30 seconds: the app's own package.json on main
// (a plain file, not GitHub's rate-limited API; "not changed" when nothing was pushed).
const VERSION_FILE = `https://raw.githubusercontent.com/${REPO}/main/sync-app/package.json`;
async function latestVersion(etag) {
  const r = await fetch(VERSION_FILE, { headers: etag ? { "if-none-match": etag } : {}, signal: AbortSignal.timeout(20000) });
  if (r.status === 304) return { same: true };
  if (!r.ok) throw new Error("GitHub answered " + r.status);
  const version = String(JSON.parse(await r.text()).version || "");
  if (!parseVersion(version)) throw new Error("Couldn't read the newest version.");
  return { version, etag: r.headers.get("etag") || "" };
}
async function check(current) {
  const r = await fetch(API, { headers: { accept: "application/vnd.github+json", "user-agent": "ForeverDB-Sync" }, signal: AbortSignal.timeout(30000) });
  if (!r.ok) throw new Error("GitHub answered " + r.status);
  return pick(await r.json(), current);
}
async function download(update, dir, onProgress) {
  fs.mkdirSync(dir, { recursive: true });
  const dest = path.join(dir, update.name);
  const r = await fetch(update.url, { signal: AbortSignal.timeout(15 * 60000) });
  if (!r.ok || !r.body) throw new Error("Download failed (" + r.status + ")");
  const hash = crypto.createHash("sha256");
  const out = fs.createWriteStream(dest);
  // (audit 2026-12-13) a file that can't be written (locked by antivirus, disk full) is an error here, not an
  // uncaught exception that left the update "downloading" until the app restarted
  let failed = null;
  out.on("error", (e) => { failed = e; out.emit("drain"); });
  let got = 0;
  try {
    for await (const chunk of r.body) {
      if (failed) break;
      hash.update(chunk); got += chunk.length;
      if (!out.write(chunk) && !failed) await new Promise((res) => out.once("drain", res));
      if (onProgress) onProgress(update.size ? got / update.size : 0);
    }
    if (!failed) await new Promise((res, rej) => { out.once("error", rej); out.end(res); });
  } catch (e) { failed = failed || e; }
  if (failed) {
    try { out.destroy(); } catch (e) { /* closed */ }
    try { fs.rmSync(dest, { force: true }); } catch (e) { /* not a file */ }
    throw new Error("The update couldn't be saved: " + (failed.message || failed));
  }
  const sum = hash.digest("hex");
  if (update.size && got !== update.size) { fs.rmSync(dest, { force: true }); throw new Error("The download was cut short."); }
  if (update.sha256 && sum !== update.sha256) { fs.rmSync(dest, { force: true }); throw new Error("The download didn't match the published file - not installing it."); }
  return dest;
}

module.exports = { parseVersion, newer, pick, check, latestVersion, download, ASSET_PREFIX };
