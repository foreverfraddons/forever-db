// Only used when the page is opened outside the app (a design preview): made-up sample data.
"use strict";
if (!window.api) {
  window.DEMO = true;
  const now = Date.now(), day = 86400000;
  const labels = { loot: "Loot sources", skinl: "Skinning", gold: "Money per kill", vend: "Vendors", svc: "NPC services", qst: "Quests", npc: "NPCs", obj: "Objects", item: "Items", sp: "Map spots", relay: "Carried for others" };
  const hist = [[0.02, 4, 184, { loot: 96, sp: 41, gold: 30, npc: 17 }], [0.9, 4, 77, { loot: 40, vend: 22, sp: 15 }], [1.8, 3, 312, { loot: 150, sp: 88, item: 44, qst: 30 }],
    [2.7, 3, 0, {}], [3.9, 2, 241, { loot: 120, gold: 61, npc: 60 }], [5.2, 1, 428, { loot: 201, sp: 120, vend: 57, relay: 50 }]]
    .map(([d, epoch, entries, counts]) => ({ at: now - d * day, ok: true, id: "k3v9x0q2m7ab", epoch, saved: 1, total: entries, entries, counts, bytes: 9000 + entries * 310 }));
  hist.splice(3, 0, { at: now - 2.2 * day, ok: false, error: "Couldn't reach the server - will try again." });
  const state = {
    version: "1.0.0", labels, wowOk: true, collectorInstalled: true, serverReady: true, downloads: "",
    settings: { wowPath: "D:\\Blizzard\\World of Warcraft\\_forever_", everyMinutes: 30, clearAfterSend: true, startWithWindows: true, closeToTray: true, watchGame: true, theme: new URLSearchParams(location.search).get("theme") || "riverglades", fx: new URLSearchParams(location.search).get("fx") || "fireflies", bgImage: "", bgDim: 70 },
    batches: [{ account: "0de876f5e912", id: "k3v9x0q2m7ab", epoch: 5, saved: 2, recording: true, counts: { loot: 31, sp: 12, npc: 4 }, entries: 47, bytes: 15800, sent: false }],
    addon: ({ old: { state: "ok", installed: { ForeverDB: "2026.12.05.70" }, published: "2026.12.06.83" }, none: { state: "ok", installed: {}, published: "2026.12.06.83" } })[new URLSearchParams(location.search).get("addon")]
      || { state: "ok", installed: { ForeverDB: "2026.12.06.83", ForeverDB_Collector: "2026.12.06.83" }, published: "2026.12.06.83", updatedAt: now - 40 * 60000 },
    history: hist, status: { syncing: false, last: { at: now - 0.02 * day, ok: true, sent: 1, entries: 184 }, message: "Sent 184 new entries.", server: "demo" },
  };
  const days = (scale) => Array.from({ length: 30 }, (_, i) => ({ day: Math.floor(now / day) - 29 + i, entries: Math.round(scale * (40 + 30 * Math.sin(i / 2.3) + (i * 37 % 23) + i * 1.6)), syncs: 3 }));
  const me = { nick: "Fatedfr", syncs: 23, entries: 4812, share: 0.184, rank: 2, perTable: { loot: 2210, sp: 1034, gold: 640, npc: 388, vend: 301, item: 139, qst: 100 }, days: days(1).map((d, i) => Object.assign(d, { entries: i % 4 === 3 ? 0 : Math.round(d.entries * 0.9) })) };
  const all = { users: 41, syncs: 512, entries: 26140, online: 7, perTable: { loot: 11020, sp: 6120, gold: 3310, npc: 2140, vend: 1620, item: 900, qst: 610, svc: 420 }, days: days(5.2),
    top: [["Morrowgar", 6120], ["Fatedfr", 4812], ["Tinkwick", 3990], ["Ossa", 2204], ["Brakk", 1876], ["Lune", 1410]].map(([nick, entries]) => ({ nick, entries })), recent: [] };
  const tables = [["spell", 32514, "Spells"], ["item", 32280, "Items"], ["spz", 16539, ""], ["spw", 15876, "Spawn points (world coordinates)"], ["npc", 15013, "Creatures: name, title, levels, rank"], ["iprice", 13978, "Item buy / sell prices"], ["obj", 12126, "World objects"], ["drop", 10981, "Creature drops per item, with chances"], ["quest", 6369, "Quests: title, level, minimum level"], ["vend", 3603, "Vendors per item"]]
    .map(([name, entries, about]) => ({ name, entries, about, viewable: name !== "spz" }));
  if (new URLSearchParams(location.search).get("upd")) state.update = { state: "ready", version: "1.0.5" };
  if (new URLSearchParams(location.search).get("long")) Object.assign(state.status, { last: { at: now, ok: false }, message: "The ForeverDB collector isn't installed. It comes with the ForeverDB addon." });
  const npc = [[3, "Flesh Eater", "Flesh Eater, 24, 25, 0"], [6, "Kobold Vermin", "Kobold Vermin, 1, 2, 0"], [30, "Forest Spider", "Forest Spider, 5, 6, 0"], [36, "Harvest Golem", "Harvest Golem, 11, 12, 0"], [38, "Defias Thug", "Defias Thug, 3, 4, 0"], [40, "Kobold Miner", "Kobold Miner, 6, 7, 0"], [43, "Mine Spider", "Mine Spider, 8, 9, 0"], [46, "Murloc Forager", "Murloc Forager, 9, 10, 0"]];
  const ok = (v) => Promise.resolve(v);
  window.api = {
    state: () => ok(state), syncNow: () => ok(state), setSettings: (p) => ok(Object.assign(state, { settings: Object.assign(state.settings, p) })), pickFolder: () => ok({ ok: false }),
    online: () => ok({ ok: true, me, all }), setNick: (nick) => ok({ ok: true, nick }), chatInfo: () => ok({ url: "", demo: true }),
    dbOverview: () => ok({ ok: true, build: "2026-12-06", source: "sample", total: 270931, tables }),
    dbRows: (t, q) => { const rows = npc.filter((r) => !q.search || r.join(" ").toLowerCase().includes(q.search.toLowerCase())).map(([key, name, value]) => ({ key, name, value })); return ok({ total: rows.length, of: 15013, rows }); },
    updateCheck: () => ok(state), addonCheck: () => ok(state),
    devMe: () => ok(window.DEMO_DEV), devLogin: (n, p) => ok(p === "demo" ? Object.assign(window.DEMO_DEV, { ok: true, dev: n || "Tester" }) : { ok: false, error: "That name and password don't match." }),
    devRepos: () => ok(Object.assign({ ok: true, repos: [
      { repo: "foreverfraddons/Questicus", name: "Questicus", branch: "main", branches: [{ name: "main" }, { name: "arrow-fix" }] },
      { repo: "foreverfraddons/iNeed", name: "EyeKneed", branch: "main", branches: [{ name: "main" }] }] }, window.DEMO_DEV)),
    devCommits: (repo) => ok({ ok: true, commits: (repo.includes("Questicus") ? ["Arrow: don't point through walls in Ragefire", "Escort steps keep their pin after /reload", "Guide: Zephras Isle chain order", "Locales: 12 new German phrases"] : ["Repairs: closest vendor across zones", "Food list by level"])
      .map((m, i) => ({ sha: (i + 7).toString(16).repeat(40).slice(0, 40), number: 312 - i, message: m, at: new Date(Date.now() - (i * 5 + 1) * 3600000).toISOString() })) }),
    devInstall: () => ok(Object.assign({ ok: true, done: { folders: ["Questicus"] } }, window.DEMO_DEV)), devRestore: () => ok(Object.assign({ ok: true, done: { restored: [], removed: [] } }, window.DEMO_DEV)),
    devFollow: () => ok(window.DEMO_DEV), shots: () => ok({ files: [] }), setBg: () => ok(state), pickImage: () => ok({ ok: false }), bgImage: () => ok({ ok: false }), updateInstall: () => ok(false), openLink: () => {}, window: () => {}, onState: () => {},
  };
  window.DEMO_DEV = new URLSearchParams(location.search).get("dev") === "open"
    ? { dev: "Kovarel", installed: { "foreverfraddons/Questicus": { repo: "foreverfraddons/Questicus", branch: "main", sha: "8".repeat(40), number: 311, version: "0.9.041", message: "Escort steps keep their pin after /reload", at: Date.now() - 600000 } }, release: { iNeed: "1.4.2" }, appVersion: "1.0.14", follow: { "foreverfraddons/Questicus": "main" } }
    : { dev: null, installed: {}, follow: {} };
  window.DEMO_CHAT = [["Morrowgar", "anyone else mapping Zephras Isle today?", 14], ["Tinkwick", "yes - vendors on the north dock are all new", 12], ["Fatedfr", "nice, the rates for the crabs there just went live", 9], ["Ossa", "my sync shows 300+ entries from one evening, love it", 4]];
}
