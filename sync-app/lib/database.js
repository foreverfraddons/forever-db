// The published database, for the "Database" page: every table with its number of entries, and the rows of
// the tables the ForeverDB addon ships (read from the installed addon, or downloaded from GitHub).
"use strict";
const fs = require("fs");
const path = require("path");
const lua = require("./lua");

const RAW = "https://raw.githubusercontent.com/foreverfraddons/forever-db/main/";
const FILES = ["ForeverDB.lua", "ForeverDB_2.lua", "ForeverDB_3.lua", "ForeverDB_4.lua", "ForeverDB_5.lua"];
// the data files a toc names (audit 2026-12-13: the list above missed ForeverDB_5.lua when the build added it)
function tocFiles(text) {
  const out = String(text || "").split(/\r?\n/).map((l) => l.trim()).filter((l) => /^[A-Za-z0-9_]+\.lua$/.test(l));
  return out.length ? out : FILES;
}

// what each table holds, in plain words (the rest are listed with their name only)
const ABOUT = {
  npc: "Creatures: name, title, levels, rank", obj: "World objects", item: "Items", quest: "Quests: title, level, minimum level",
  qg: "Who gives each quest", qe: "Who takes each quest", drop: "Creature drops per item, with chances", odrop: "Object loot per item",
  idrop: "Container loot per item", vend: "Vendors per item", vp: "Vendor prices seen in game", rew: "Quest rewards per item",
  spw: "Spawn points (world coordinates)", spm: "Map spots", nsvc: "What an NPC does (vendor, repairs, trainer ...)",
  gold: "Money per kill", skin: "Skinning loot", taxi: "Flight masters", area: "Zones and areas", spell: "Spells", qtext: "Quest texts",
  trainer: "What trainers teach", nfac: "Creature factions", iprice: "Item buy / sell prices", zbord: "Zone borders",
};
// which table names a row's key belongs to, so a readable name can be shown next to an id
const KEY_NAME = {
  npc: "npc", obj: "obj", item: "item", quest: "quest", qg: "quest", qe: "quest", qtext: "quest", qrw: "quest", qx: "quest",
  drop: "item", odrop: "item", idrop: "item", vend: "item", rew: "item", iprice: "item", start: "item", world: "item",
  vp: "npc", nsvc: "npc", gold: "npc", skin: "npc", nfac: "npc", trainer: "npc", fvend: "npc", ptrn: "npc", nevent: "npc",
};

function show(v) {
  if (v === null || v === undefined) return "";
  if (typeof v !== "object") return String(v);
  if (Array.isArray(v)) return v.map(show).join(", ");
  return Object.entries(v).map(([k, x]) => k + ": " + (typeof x === "object" && x !== null ? "{" + show(x) + "}" : show(x))).join("; ");
}

class Database {
  constructor() { this.tables = new Map(); this.meta = null; this.source = ""; this.loaded = false; }

  parseFile(text) {
    let current = null;
    for (const line of text.split(/\r?\n/)) {
      if (line.startsWith("t[")) {
        if (!current) continue;
        const eq = line.indexOf("]=");
        if (eq < 0) continue;
        try {
          let key = line.slice(2, eq);
          if (key[0] === '"') key = key.slice(1, -1); else key = Number(key);
          current.push([key, lua.parse(line.slice(eq + 2))]);
        } catch (e) { /* a row this reader can't read is left out */ }
      } else if (line.startsWith(";(function() local t = D.")) {
        const name = line.slice(25).trim();
        if (!this.tables.has(name)) this.tables.set(name, []);
        current = this.tables.get(name);
      } else if (line.startsWith("D.meta = ")) {
        try { this.meta = lua.parse(line.slice(9)); } catch (e) { /* counts then come from the rows */ }
      } else if (/^D\.(\w+) = (?!D\.)/.test(line)) {
        // a small table written in one piece
        const m = /^D\.(\w+) = (.*)$/.exec(line);
        try {
          const v = lua.parse(m[2]);
          if (v && typeof v === "object") this.tables.set(m[1], Object.entries(v).map(([k, x]) => [/^-?\d+$/.test(k) ? Number(k) : k, x]));
        } catch (e) { /* skip */ }
      }
    }
  }

  async load(wowPath, cacheDir, fetchText) {
    this.tables = new Map(); this.meta = null;
    const local = wowPath ? path.join(wowPath, "Interface", "AddOns", "ForeverDB") : "";
    let files = FILES;
    try { if (local) files = tocFiles(fs.readFileSync(path.join(local, "ForeverDB.toc"), "utf8")); } catch (e) { /* not installed */ }
    if (local && files.every((f) => fs.existsSync(path.join(local, f)))) {
      for (const f of files) this.parseFile(fs.readFileSync(path.join(local, f), "utf8"));
      this.source = "the ForeverDB addon installed on this PC";
    } else {
      fs.mkdirSync(cacheDir, { recursive: true });
      try { files = tocFiles(await fetchText(RAW + "ForeverDB/ForeverDB.toc")); } catch (e) { files = FILES; }
      for (const f of files) {
        const cached = path.join(cacheDir, f);
        let text;
        try { text = await fetchText(RAW + "ForeverDB/" + f); fs.writeFileSync(cached, text); }
        catch (e) { if (fs.existsSync(cached)) text = fs.readFileSync(cached, "utf8"); else throw e; }
        this.parseFile(text);
      }
      this.source = "the latest ForeverDB on GitHub";
    }
    this.names = {};
    for (const t of ["npc", "obj", "item", "quest"]) {
      const m = new Map();
      for (const [k, v] of this.tables.get(t) || []) m.set(k, Array.isArray(v) ? v[0] : v && v[1]);
      this.names[t] = m;
    }
    this.loaded = true;
    return this.overview();
  }

  overview() {
    const counts = (this.meta && this.meta.counts) || {};
    const names = new Set([...Object.keys(counts), ...this.tables.keys()]);
    names.delete("meta");
    const tables = [...names].map((name) => ({
      name, about: ABOUT[name] || "", viewable: this.tables.has(name),
      entries: this.tables.has(name) ? Math.max(this.tables.get(name).length, Number(counts[name]) || 0) : Number(counts[name]) || 0,
    })).sort((a, b) => b.entries - a.entries);
    return {
      build: this.meta && this.meta.build, hash: this.meta && this.meta.hash, source: this.source, tables,
      total: tables.reduce((s, t) => s + t.entries, 0),
    };
  }

  nameOf(table, key) {
    let kind = KEY_NAME[table];
    let id = key;
    if (typeof key === "string" && /^[co]\d+$/.test(key)) { kind = key[0] === "c" ? "npc" : "obj"; id = Number(key.slice(1)); }
    const m = kind && this.names[kind];
    return (m && m.get(id)) || "";
  }

  // rows of one table: search (id, name or any text in the row), kind (creature / object keys), id range, sort
  rows(table, { search = "", kind = "", min = null, max = null, sort = "key", desc = false, offset = 0, limit = 100 } = {}) {
    const all = this.tables.get(table);
    if (!all) return { total: 0, rows: [] };
    const q = String(search).trim().toLowerCase();
    const hits = [];
    for (const [key, value] of all) {
      if (kind && !(typeof key === "string" && key[0] === kind)) continue;
      const idNum = typeof key === "number" ? key : Number(String(key).replace(/^[co]/, ""));
      if (min !== null && min !== "" && !(idNum >= Number(min))) continue;
      if (max !== null && max !== "" && !(idNum <= Number(max))) continue;
      const name = this.nameOf(table, key);
      if (q) {
        const text = (key + " " + name + " " + show(value)).toLowerCase();
        if (!text.includes(q)) continue;
      }
      hits.push([key, name, value]);
    }
    const num = (k) => (typeof k === "number" ? k : Number(String(k).replace(/^[co]/, "")) || 0);
    if (sort === "name") hits.sort((a, b) => String(a[1]).localeCompare(String(b[1])));
    else hits.sort((a, b) => num(a[0]) - num(b[0]) || String(a[0]).localeCompare(String(b[0])));
    if (desc) hits.reverse();
    return {
      total: hits.length, of: all.length,
      hasKinds: all.length > 0 && typeof all[0][0] === "string" && /^[co]\d+$/.test(all[0][0]),
      rows: hits.slice(offset, offset + limit).map(([key, name, value]) => ({ key, name, value: show(value).slice(0, 600) })),
    };
  }
}

module.exports = { Database, show };
