// Farming routes changed by testers in EyeKneed (requests-sync-app.md R-8, 2026-12-26): read from each account's
// SavedVariables\EyeKneed.lua (EyeKneedCollect.redits). Only that one table is read (the file holds EyeKneed's whole collection).
// Everything in it is a player's data: the server checks it again.
"use strict";
const fs = require("fs");
const path = require("path");
const lua = require("./lua");

const RID = /^[0-9A-Za-z]{12}$/;
// the text of `["<key>"] = { ... }` inside a block, matched by braces outside strings; null when it isn't there
function subTable(text, key) {
  const re = new RegExp('\\[\\s*"' + key + '"\\s*\\]\\s*=\\s*\\{', "g");
  const m = re.exec(text);
  if (!m) return null;
  let i = m.index + m[0].length - 1, depth = 0;
  for (; i < text.length; i++) {
    const c = text[i];
    if (c === '"') { for (i++; i < text.length && text[i] !== '"'; i++) if (text[i] === "\\") i++; continue; }
    if (c === "-" && text[i + 1] === "-") { const nl = text.indexOf("\n", i); if (nl < 0) return null; i = nl; continue; }
    if (c === "{") depth++;
    else if (c === "}" && --depth === 0) return text.slice(m.index + m[0].length - 1, i + 1);
  }
  return null;
}
const files = (wowPath, info) => {
  const root = path.join(wowPath, "WTF", "Account");
  let names = [];
  try { names = fs.readdirSync(root, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name); }
  catch (e) { if (info && fs.existsSync(root)) info.broken = true; return []; }      // (there but unreadable: nothing is forgotten)
  return names.map((n) => path.join(root, n, "SavedVariables", "EyeKneed.lua")).filter((f) => fs.existsSync(f));
};
const list = (v) => (Array.isArray(v) ? v : v && typeof v === "object" ? Object.keys(v).sort((a, b) => Number(a) - Number(b)).map((k) => v[k]) : []);
// every changed route (and every "taken back") on this PC: [{ id, key, i, n, was, ..., t, shot, old } | { id, gone, t, old }]
function readEdits(wowPath, info) {
  const out = new Map();
  if (info) info.broken = false;
  for (const file of files(wowPath, info)) {
    let text;
    try { text = fs.readFileSync(file, "utf8"); } catch (e) { if (info) info.broken = true; continue; }
    const b = lua.block(text.replace(/^\uFEFF/, ""), "EyeKneedCollect");
    if (!b && /EyeKneedCollect\s*=/.test(text)) { if (info) info.broken = true; continue; }     // (half saved: read next time)
    const sub = b && subTable(b, "redits");
    if (!sub) continue;
    let data;
    try { data = lua.parse(sub); } catch (e) { if (info) info.broken = true; continue; }
    if (!data || typeof data !== "object") continue;
    for (const [key, e] of Object.entries(data)) {
      if (!e || typeof e !== "object" || !RID.test(String(e.id || ""))) continue;
      const t = Math.floor(Number(e.t) || 0);
      const old = list(e.old).map(String).filter((x) => RID.test(x)).slice(0, 50);
      const r = e.gone === true ? { id: String(e.id), gone: true, t, old }
        : { id: String(e.id), key: String(key).slice(0, 120), i: Number(e.i), n: list(e.n).slice(0, 450), was: list(e.was).slice(0, 450),
          item: Number(e.item) || null, items: list(e.items).slice(0, 16), name: String(e.name || "").slice(0, 60), zone: String(e.zone || "").slice(0, 60),
          area: Number(e.area) || 0, ui: Number(e.ui) || 0, len: Number(e.len) || 0, waslen: Number(e.waslen) || 0, t, v: String(e.v || "").slice(0, 20),
          shot: Math.floor(Number(e.shot) || 0) || null, old };
      const prev = out.get(r.id);
      if (!prev || r.t > prev.t || (r.gone && !prev.gone)) out.set(r.id, r);
    }
  }
  return [...out.values()];
}
module.exports = { readEdits, subTable };
