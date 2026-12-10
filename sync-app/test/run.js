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
// auction house: once uploaded, the collector may wipe scans up to the newest one - with or without clearing
const ahb = Object.assign({}, b, { ahUpTo: 1800000050 });
col.writeSent(wow, [ahb], false);
const sentAh = fs.readFileSync(path.join(wow, "Interface", "AddOns", "ForeverDB_Collector", "Sent.lua"), "utf8");
check("auction scans receipt without clear-after-sending", sentAh.includes('["abc123abc123"] = { e = 3, ah = 1800000050 }') && !sentAh.includes("clear"));
col.writeSent(wow, [ahb], true);
check("auction scans receipt with clear-after-sending", fs.readFileSync(path.join(wow, "Interface", "AddOns", "ForeverDB_Collector", "Sent.lua"), "utf8")
  .includes('["abc123abc123"] = { e = 3, s = 1800000100, clear = true, ah = 1800000050 }'));
{
  const txt = 'DBCollectorData = {\n["id"] = "abc123abc123",\n["epoch"] = 3,\n["saved"] = 5,\n["ah"] = { ["RP-PvP||6936|Horde"] = { ["scans"] = { [1800000040] = { ["rows"] = "1:1:1:1:1" }, [1800000020] = { ["rows"] = "1:1:1:1:1" } } } },\n["ahsold"] = { ["RP-PvP||6936"] = { ["x"] = { ["t"] = 1700000000, ["at"] = 1800000045 } } },\n}\n';
  const f = path.join(tmp, "ah.lua"); fs.writeFileSync(f, txt);
  check("newest auction scan / sale found in a batch", col.readBatch(f, "acc").ahUpTo === 1800000045);
}

// updater: picks the newest sync-app release above the running version, only from this repo's downloads
const up = require("../lib/updater");
const rel = (v, extra) => Object.assign({ tag_name: "sync-app-v" + v, assets: [{ name: `ForeverDB-Sync-Setup-${v}.exe`, size: 5,
  browser_download_url: up.ASSET_PREFIX + v + `/ForeverDB-Sync-Setup-${v}.exe`, digest: "sha256:" + "a".repeat(64) }] }, extra);
const list = [{ tag_name: "latest", assets: [{ name: "forever.json.gz" }] }, rel("1.0.0"), rel("1.2.0"), rel("1.10.0"), rel("2.0.0", { prerelease: true }),
  { tag_name: "sync-app-v9.9.9", assets: [{ name: "ForeverDB-Sync-Setup-9.9.9.exe", browser_download_url: "https://example.com/evil.exe" }] }];
check("updater: newest real release wins (1.10.0 over 1.2.0), others ignored", up.pick(list, "1.0.1").version === "1.10.0" && up.pick(list, "1.0.1").sha256.length === 64);
check("updater: has the 30-second version check", typeof up.latestVersion === "function");
check("updater: nothing when already newest", up.pick(list, "1.10.0") === null && up.newer("1.0.1", "1.0.0") && !up.newer("1.0.0", "1.0.0"));

// addon updater: installs a published version's folders from the repo (here: served from this checkout)
const addon = require("../lib/addon");
const repoRoot = path.join(__dirname, "..", "..");
const served = [];
const fakeGet = async (url) => {
  const m = /\/forever-db\/v9999\.01\.01\.1\/(.+)$/.exec(url);
  const file = m && path.join(repoRoot, m[1]);
  served.push(m && m[1]);
  if (!file || !fs.existsSync(file)) return { status: 404, ok: false };
  const buf = fs.readFileSync(file);
  return { status: 200, ok: true, text: async () => buf.toString("utf8").replace(/^## Version:.*$/m, "## Version: 9999.01.01.1"), arrayBuffer: async () => buf };
};
const addonTests = (async () => {
  const w = path.join(tmp, "wow3"), ao = path.join(w, "Interface", "AddOns");
  fs.mkdirSync(path.join(ao, "ForeverDB"), { recursive: true });
  fs.writeFileSync(path.join(ao, "ForeverDB", "ForeverDB.toc"), "## Version: 2026.12.06.83\n\nForeverDB.lua\n");
  fs.writeFileSync(path.join(ao, "ForeverDB", "ForeverDB.lua"), "-- old\n");
  fs.mkdirSync(path.join(ao, "ForeverDB_Collector"));
  fs.writeFileSync(path.join(ao, "ForeverDB_Collector", "ForeverDB_Collector.toc"), "## Version: 1\n\nSent.lua\nDBCollector.lua\n");
  fs.writeFileSync(path.join(ao, "ForeverDB_Collector", "Sent.lua"), "-- written by ForeverDB Sync\nDBCollectorSync = 5\n");
  check("addon: installed versions read", addon.installed(w).ForeverDB === "2026.12.06.83" && !addon.installed(w).ForeverDB_Full);
  check("addon: version order", addon.newer("2026.12.07.1", "2026.12.06.83") && addon.newer("2026.12.06.100", "2026.12.06.83") && !addon.newer("2026.12.06.83", "2026.12.06.83"));
  const r = await addon.update(w, "9999.01.01.1", { get: fakeGet });
  const now = addon.installed(w);
  check("addon: ForeverDB, the collector and the walking map (ForeverDB_Nav) installed, extras left alone", r.folders.join() === "ForeverDB,ForeverDB_Collector,ForeverDB_Nav" && now.ForeverDB === "9999.01.01.1" && !now.ForeverDB_Full
    && now.ForeverDB_Nav === "9999.01.01.1" && fs.statSync(path.join(ao, "ForeverDB_Nav", "ForeverDB_Nav_Kalimdor.lua")).size > 1000000
    && !served.some((s) => s && s.startsWith("ForeverDB_Full")));
  check("addon: real files in place, licences too, nothing left behind", fs.statSync(path.join(ao, "ForeverDB", "ForeverDB_4.lua")).size > 1000000
    && fs.existsSync(path.join(ao, "ForeverDB", "LICENSE-GPL.txt")) && fs.readdirSync(ao).sort().join() === "ForeverDB,ForeverDB_Collector,ForeverDB_Nav");
  check("addon: this PC's Sent.lua kept", fs.readFileSync(path.join(ao, "ForeverDB_Collector", "Sent.lua"), "utf8").includes("DBCollectorSync = 5"));
  let threw = false;
  try { await addon.update(w, "9999.01.01.1", { get: fakeGet }); } catch (e) { threw = true; }
  check("addon: already up to date does nothing", !threw);
  // a broken download changes nothing
  fs.writeFileSync(path.join(ao, "ForeverDB", "ForeverDB.toc"), "## Version: 1.0\n\nForeverDB.lua\n");
  const badGet = async (url) => (url.endsWith("ForeverDB_3.lua") ? { status: 500, ok: false } : fakeGet(url));
  threw = false;
  try { await addon.update(w, "9999.01.01.1", { get: badGet }); } catch (e) { threw = true; }
  check("addon: a failed download leaves the installed copy untouched", threw && addon.installed(w).ForeverDB === "1.0" && fs.readdirSync(ao).length === 3);
  // ForeverDB_Nav keeps its own version: a new database version whose map is the one installed downloads no map
  const navServed = [];
  const navGet = async (url) => {
    navServed.push(url);
    if (url.endsWith("/ForeverDB_Nav/ForeverDB_Nav.toc")) return { status: 200, ok: true, text: async () => "## Version: 9999.01.01.1\n\nForeverDB_Nav_Kalimdor.lua\n" };
    return fakeGet(url.replace("/v9999.01.01.2/", "/v9999.01.01.1/"));
  };
  const r2 = await addon.update(w, "9999.01.01.2", { get: navGet });
  check("addon: the walking map isn't downloaded again when its own version is unchanged",
    r2.same.includes("ForeverDB_Nav") && !r2.folders.includes("ForeverDB_Nav") && !navServed.some((u) => u.endsWith("ForeverDB_Nav_Kalimdor.lua")));
  let bad = false; try { addon.filesOf("..\\evil.lua\n"); } catch (e) { bad = true; }
  check("addon: odd file names refused", bad);
})();

// dev portal: test builds straight from a repository, and back to the release
const devrepos = require("../lib/devrepos");
const devTests = (async () => {
  const zipBuf = fs.readFileSync(path.join(__dirname, "fixtures", "repo.zip"));
  const files = devrepos.unzip(zipBuf);
  check("dev: zip read", files.some((f) => f.name.endsWith("Questicus/Core.lua") && f.data.toString().startsWith("-- new core")));
  const folders = devrepos.addonFolders(files);
  check("dev: addon folders found, ignored paths left out", Object.keys(folders).sort().join() === "Questicus,Questicus_deDE"
    && !folders.Questicus.some((f) => f.rel.startsWith("dev/")) && folders.Questicus.some((f) => f.rel === "Media/icon.tga"));
  const w = path.join(tmp, "wowdev"), ao = path.join(w, "Interface", "AddOns");
  fs.mkdirSync(path.join(ao, "Questicus", "Media", "Textures"), { recursive: true });
  fs.writeFileSync(path.join(ao, "Questicus", "Questicus.toc"), "## Version: 0.9.50\n\nCore.lua\n");
  fs.writeFileSync(path.join(ao, "Questicus", "Core.lua"), "-- release core");
  fs.writeFileSync(path.join(ao, "Questicus", "Media", "Textures", "map.blp"), "MAPART");
  const info = { branch: "main", sha: "a".repeat(40), number: 311, message: "Fix the arrow" };
  const r = devrepos.install(w, "foreverfraddons/Questicus", info, zipBuf);
  check("dev: installed both folders", r.folders.sort().join() === "Questicus,Questicus_deDE" && fs.readFileSync(path.join(ao, "Questicus", "Core.lua"), "utf8").startsWith("-- new core"));
  check("dev: release copy kept as a backup", fs.readFileSync(path.join(w, "_ForeverDB-Sync-backups", "Questicus", "Core.lua"), "utf8") === "-- release core");
  check("dev: map art the release added is carried over", fs.readFileSync(path.join(ao, "Questicus", "Media", "Textures", "map.blp"), "utf8") === "MAPART");
  const st = devrepos.status(w)["foreverfraddons/Questicus"];
  check("dev: status shows the test build with its update number and version", st && st.sha === info.sha && st.folders.length === 2 && st.message === "Fix the arrow"
    && st.number === 311 && st.version === "0.9.99");
  check("dev: release version read from the toc", devrepos.versions(w, ["Questicus", "Nope"]).Questicus === "0.9.99");
  devrepos.install(w, "foreverfraddons/Questicus", Object.assign({}, info, { sha: "b".repeat(40) }), zipBuf);
  check("dev: a second test build doesn't overwrite the release backup", fs.readFileSync(path.join(w, "_ForeverDB-Sync-backups", "Questicus", "Core.lua"), "utf8") === "-- release core"
    && devrepos.status(w)["foreverfraddons/Questicus"].sha === "b".repeat(40));
  check("dev: nothing left behind in AddOns", fs.readdirSync(ao).sort().join() === "Questicus,Questicus_deDE");
  const back = devrepos.restore(w, "foreverfraddons/Questicus");
  check("dev: back to release (language pack had no release copy, so it goes)", back.restored.join() === "Questicus" && back.removed.join() === "Questicus_deDE"
    && fs.readFileSync(path.join(ao, "Questicus", "Core.lua"), "utf8") === "-- release core" && !fs.existsSync(path.join(ao, "Questicus_deDE"))
    && !devrepos.status(w)["foreverfraddons/Questicus"]);
  let bad = false; try { devrepos.install(w, "x/y", info, Buffer.from("not a zip at all, sorry")); } catch (e) { bad = true; }
  check("dev: a broken download changes nothing", bad && fs.readFileSync(path.join(ao, "Questicus", "Core.lua"), "utf8") === "-- release core");
})();

// the published database (the repo's own ForeverDB folder stands in for an installed addon)
const repoDb = path.join(__dirname, "..", "..", "ForeverDB");
const fake = path.join(tmp, "wow2");
fs.mkdirSync(path.join(fake, "Interface", "AddOns"), { recursive: true });
fs.symlinkSync(repoDb, path.join(fake, "Interface", "AddOns", "ForeverDB"), "junction");
(async () => {
  await addonTests;
  await devTests;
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
