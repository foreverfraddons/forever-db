"use strict";
const fs = require("fs"), os = require("os"), path = require("path");
const lua = require("../lib/lua"), col = require("../lib/collector"), { Database } = require("../lib/database");
let fails = 0; const check = (n, c) => { if (!c) fails++; console.log((c ? "ok   " : "FAIL ") + n); };

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "fdbsync-"));
const wow = path.join(tmp, "_forever_");
const sv = path.join(wow, "WTF", "Account", "53470000#1", "SavedVariables");
fs.mkdirSync(sv, { recursive: true });
fs.mkdirSync(path.join(wow, "Interface", "AddOns", "ForeverDB_Collector"), { recursive: true });
fs.writeFileSync(path.join(wow, "Interface", "AddOns", "ForeverDB_Collector", "DBCollector.lua"), "");
fs.writeFileSync(path.join(sv, "ForeverDB_Collector.lua"), "﻿" + fs.readFileSync(path.join(__dirname, "sample.lua"), "utf8").replace(/\r?\n/g, "\r\n"));

check("game folder recognised", col.isWowPath(wow) && col.collectorInstalled(wow));
const [b] = col.readBatches(wow);
check("batch read", b && b.id === "abc123abc123" && b.epoch === 3 && b.saved === 1800000100);
check("entries counted per table (2 loot, 1 npc, 1 service, 1 carried)", b.counts.loot === 2 && b.counts.npc === 1 && b.counts.svc === 1 && b.counts.relay === 1 && b.entries === 5);
check("working lists left on the PC", !/"recent"|"pend"|"rpend"/.test(b.block) && /"loot"/.test(b.block) && !/OtherVar/.test(b.block));
check("block is what the server expects", /^DBCollectorData\s*=\s*\{/.test(b.block) && /\}$/.test(b.block));
check("account hash, not the account name", /^[0-9a-f]{12}$/.test(b.account) && !b.block.includes("53470000"));
const parsed = lua.parse(b.block.slice(b.block.indexOf("{")));
check("strings with escapes", parsed.npc[4242][0] === 'Collector "Crab"');
col.writeSent(wow, [b], true);
const sent = fs.readFileSync(path.join(wow, "Interface", "AddOns", "ForeverDB_Collector", "Sent.lua"), "utf8");
check("receipt written", /DBCollectorSync = \d+/.test(sent) && sent.includes('["abc123abc123"] = { e = 3, s = 1800000100, clear = true }'));
col.writeSent(wow, [b], false);
check("no receipt without clear-after-sending", !fs.readFileSync(path.join(wow, "Interface", "AddOns", "ForeverDB_Collector", "Sent.lua"), "utf8").includes("abc123"));

// updater: picks the newest sync-app release above the running version, only from this repo's downloads
const up = require("../lib/updater");
const rel = (v, extra) => Object.assign({ tag_name: "sync-app-v" + v, assets: [{ name: `ForeverDB-Sync-Setup-${v}.exe`, size: 5,
  browser_download_url: up.ASSET_PREFIX + v + `/ForeverDB-Sync-Setup-${v}.exe`, digest: "sha256:" + "a".repeat(64) }] }, extra);
const list = [{ tag_name: "latest", assets: [{ name: "forever.json.gz" }] }, rel("1.0.0"), rel("1.2.0"), rel("1.10.0"), rel("2.0.0", { prerelease: true }),
  { tag_name: "sync-app-v9.9.9", assets: [{ name: "ForeverDB-Sync-Setup-9.9.9.exe", browser_download_url: "https://example.com/evil.exe" }] }];
check("updater: newest real release wins (1.10.0 over 1.2.0), others ignored", up.pick(list, "1.0.1").version === "1.10.0" && up.pick(list, "1.0.1").sha256.length === 64);
check("updater: nothing when already newest", up.pick(list, "1.10.0") === null && up.newer("1.0.1", "1.0.0") && !up.newer("1.0.0", "1.0.0"));

// the published database (the repo's own ForeverDB folder stands in for an installed addon)
const repoDb = path.join(__dirname, "..", "..", "ForeverDB");
const fake = path.join(tmp, "wow2");
fs.mkdirSync(path.join(fake, "Interface", "AddOns"), { recursive: true });
fs.symlinkSync(repoDb, path.join(fake, "Interface", "AddOns", "ForeverDB"), "junction");
(async () => {
  const db = new Database();
  const t0 = Date.now();
  const ov = await db.load(fake, path.join(tmp, "cache"), async () => { throw new Error("no network in tests"); });
  console.log("     loaded in " + (Date.now() - t0) + " ms, " + ov.tables.length + " tables, " + ov.total + " entries, build " + ov.build);
  check("tables with counts", ov.tables.length > 50 && ov.tables.find((t) => t.name === "npc").entries > 10000 && ov.total > 200000);
  const r = db.rows("npc", { search: "kobold vermin" });
  check("search by name", r.total >= 1 && r.rows[0].key === 6 && r.rows[0].value.includes("Kobold Vermin"));
  const d = db.rows("drop", { min: 117, max: 117 });
  check("id range + readable name for the key", d.total === 1 && d.rows[0].name.length > 0);
  const s = db.rows("spm", { kind: "o", limit: 5 });
  check("creature / object filter", s.hasKinds && s.rows.length === 5 && s.rows.every((x) => String(x.key)[0] === "o") && s.total < s.of);
  const z = db.rows("item", { sort: "name", desc: true, limit: 3 });
  check("sort", z.rows.length === 3 && z.rows[0].name.localeCompare(z.rows[2].name) >= 0);
  console.log(fails ? fails + " FAILED" : "ALL OK"); process.exit(fails ? 1 : 0);
})();
