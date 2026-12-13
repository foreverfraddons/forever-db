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
    ownerMe: () => ok(window.DEMO_OWNER), ownerLogin: (k) => ok(k === "demo" ? Object.assign(window.DEMO_OWNER, { ok: true, on: true }) : { ok: false, error: "That isn't the admin key." }),
    ownerLogout: () => ok({ ok: true, on: false }), ownerSeen: () => ok({ ok: true }),
    ownerList: () => ok({ ok: true, bugs: window.DEMO_TICKETS.map(({ text, ctx, ...t }) => t), counts: { new: 2, looking: 1, fixed: 4 }, newest: 43 }),
    ownerTicket: (id) => ok({ ok: true, bug: window.DEMO_TICKETS.find((t) => t.id === id) }),
    ownerChange: (p) => ok({ ok: true, bug: Object.assign(window.DEMO_TICKETS.find((t) => t.id === p.id), p) }),
    ownerShot: () => ok({ ok: true, url: "data:image/svg+xml;base64," + btoa('<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#21414a"/><stop offset="1" stop-color="#0d1b19"/></linearGradient></defs><rect width="320" height="180" fill="url(#g)"/><circle cx="250" cy="40" r="18" fill="#f2c66d" opacity=".7"/><path d="M0 150 L80 100 L140 130 L220 80 L320 140 V180 H0Z" fill="#17332e"/></svg>') }),
    ownerExport: () => ok({ ok: true, dir: "C:\\Users\\you\\Documents\\ForeverDB Bug Tickets\\T-0043 Arrow points through the wall" }), ownerExportOpen: () => ok({ ok: true, count: 3 }),
    bugsMine: () => ok(state.bugs), onGo: () => {},
    ownerCollectors: () => ok(Object.assign({ ok: true }, window.DEMO_COLS)),
    ownerCollector: (id) => ok({ ok: true, collector: Object.assign({}, window.DEMO_COLS.collectors.find((c) => c.id === id), window.DEMO_COLDETAIL) }),
    ownerRoutes: (id) => ok({ ok: true, chats: { everarrow: "EverArrow", questicus: "Questicus", "command-center": "Command Center hub", ccplates: "CCPlates", boab: "B.O.A.B." },
      routes: id === 43 ? [{ slug: "everarrow", name: "EverArrow", weight: 42, why: "error in EverArrow/Nav.lua (14x)" }, { slug: "questicus", name: "Questicus", weight: 14, why: "in the stack: Questicus/Arrow.lua; the player picked Questicus" }] : [{ slug: "boab", name: "B.O.A.B.", weight: 0, why: "set as the addon it belongs to" }],
      jobs: id === 40 ? [{ slug: "command-center", name: "Command Center hub", status: "Done", done: "Command Center 3.0.9, commit 1a2b3c: the dock keeps clear of the minimap at any size. Player line: \"The dock no longer covers the minimap.\"", player: "The dock no longer covers the minimap." }] : [] }),
    ownerSend: (id, slugs) => ok({ ok: true, sent: slugs, already: [], dir: "C:\\Users\\you\\Documents\\ForeverDB Bug Tickets\\_Chat Jobs" }),
    ownerJobs: () => ok({ ok: true, jobs: [{ slug: "everarrow", name: "EverArrow", status: "Open", done: "", player: "" }] }), ownerOpenJobs: () => ok({ ok: true }),
    inbox: () => ok(state.bugs.inbox), inboxRead: () => ok(Object.assign(state.bugs.inbox, { unread: 0, notes: state.bugs.inbox.notes.map((n) => Object.assign(n, { read: true })) })),
    bugThread: (t) => ok({ ok: true, report: Object.assign({}, state.bugs.mine.find((m) => m.ticket === t), { ticket: t }), messages: window.DEMO_THREAD[t] || [] }),
    pickAttach: () => ok({ ok: true, files: [{ path: "C:\\clip.mp4", name: "ragefire-arrow.mp4", type: "video/mp4", size: 18400000, error: "" }, { path: "C:\\big.mp4", name: "whole-run.mp4", type: "video/mp4", size: 91000000, error: "too large (max 60 MB)" }] }),
    bugReply: () => ok({ ok: true }), bugThanks: () => ok({ ok: true }), bugDropFiles: () => ok({ ok: true }),
    bugFile: () => ok({ ok: true, type: "image/svg+xml", bytes: new TextEncoder().encode('<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180"><rect width="320" height="180" fill="#21414a"/><path d="M0 150 L80 100 L140 130 L220 80 L320 140 V180 H0Z" fill="#17332e"/></svg>') }),
    dmGet: () => ok({ ok: true, messages: [{ owner: 0, text: "Hey! Love Questicus. Any chance of a dark theme for the tracker?", at: now - 3 * 3600000 }, { owner: 1, text: "Thanks! A darker tracker is on the list for the next update.", at: now - 2 * 3600000 }] }),
    dmSend: () => ok({ ok: true }),
    ownerDms: () => ok({ ok: true, conversations: [{ user: "a2", nick: "Thistlewick", last: now - 20 * 60000, unread: 2, preview: "Could the arrow ignore flight paths?" }, { user: "a3", nick: "Collector-0a0a", last: now - 5 * 3600000, unread: 0, preview: "Thanks, works now!" }] }),
    ownerDm: (u) => ok({ ok: true, user: u, nick: u === "a2" ? "Thistlewick" : "Collector-0a0a", messages: [{ owner: 0, text: "Hi Fatedfr, quick one", at: now - 25 * 60000 }, { owner: 0, text: "Could the arrow ignore flight paths?", at: now - 20 * 60000 }] }),
    ownerDmSend: () => ok({ ok: true }), ownerMsg: () => ok({ ok: true }), ownerBugSeen: () => ok({ ok: true }), ownerFilesDelete: () => ok({ ok: true, deleted: 2 }),
    whatsNew: () => ok({ list: window.DEMO_WN || [], version: "1.0.26", seen: new URLSearchParams(location.search).get("wn") ? "1.0.23" : "1.0.26" }), whatsNewSeen: () => ok({ ok: true }),
    devFollow: () => ok(window.DEMO_DEV), shots: () => ok({ files: [] }), setBg: () => ok(state), pickImage: () => ok({ ok: false }), bgImage: () => ok({ ok: false }), updateInstall: () => ok(false), openLink: () => {}, window: () => {}, onState: () => {},
  };
  window.DEMO_DEV = new URLSearchParams(location.search).get("dev") === "open"
    ? { dev: "Kovarel", installed: { "foreverfraddons/Questicus": { repo: "foreverfraddons/Questicus", branch: "main", sha: "8".repeat(40), number: 311, version: "0.9.041", message: "Escort steps keep their pin after /reload", at: Date.now() - 600000 } }, release: { iNeed: "1.4.2" }, appVersion: "1.0.14", follow: { "foreverfraddons/Questicus": "main" } }
    : { dev: null, installed: {}, follow: {} };
  state.bugs = { waiting: [{ rid: "k2", title: "Bags don't open after /reload", addon: "B.O.A.B.", at: now - 3 * 60000, shots: 1 }, { rid: "k3", title: "Map pins vanish", addon: "Questicus", at: now - 40 * 60000, shots: 0, refused: "Too many reports from this PC today - try again tomorrow." }],
    mine: [{ ticket: 43, title: "Arrow points through the wall in Ragefire", addonTitle: "Questicus", status: "need-info", unread: 2, reply: "Which floor were you on when it happened?", created: now - 2 * day, updated: now - 0.3 * day },
      { ticket: 31, title: "Quest log tooltip flickers", addonTitle: "Questicus", status: "fixed", unread: 0, thanked: false, reply: "", created: now - 6 * day, updated: now - 4 * day }], mineAt: now - 60000,
    inbox: { unread: 3, dm: 1, dmOwner: 2, notes: [
      { id: 9, kind: "needinfo", ticket: 43, text: "The developer needs more info on #43 \"Arrow points through the wall in Ragefire\" - answer in My reports", at: now - 18 * 60000, read: false },
      { id: 8, kind: "reply", ticket: 43, text: "The developer answered on #43: Which floor were you on when it happened?", at: now - 18 * 60000, read: false },
      { id: 7, kind: "dm", text: "Message from the developer: Thanks! A darker tracker is on the list.", at: now - 2 * 3600000, read: false },
      { id: 5, kind: "status", ticket: 31, text: "#31 \"Quest log tooltip flickers\" is now: Fixed", at: now - 4 * day, read: true }] } };
  window.DEMO_THREAD = {
    43: [{ id: 1, who: "dev", kind: "status", text: "looking", at: now - 1.5 * day }, { id: 2, who: "dev", kind: "status", text: "need-info", at: now - 0.3 * day },
      { id: 3, who: "dev", kind: "msg", text: "Which floor were you on when it happened? A short video would help a lot.", at: now - 0.3 * day }],
    31: [{ id: 4, who: "dev", kind: "status", text: "fixed", at: now - 4 * day }, { id: 5, who: "dev", kind: "msg", text: "Fixed in Questicus 0.9.040 - thanks for the report!", at: now - 4 * day }] };
  state.owner = { on: new URLSearchParams(location.search).get("owner") === "1", fresh: 2, counts: { new: 2 } };
  window.DEMO_OWNER = { on: state.owner.on, fresh: 2 };
  const ctx = { game: "1.60.1 (71309, 11507)", locale: "enUS", realm: "Forever", class: "WARRIOR", race: "Orc", level: 23, faction: "Horde", zone: "Orgrimmar", sub: "Ragefire Chasm", map: 1454, x: 52.1, y: 30, group: "party", fps: 58, combat: false,
    addons: ["Questicus 0.9.41 *", "EverArrow 0.4.2 *", "ForeverDB 2026.12.10.172 *", "CommandCenter 3.4.0 *", "Details 1.2"],
    errors: [{ m: "Interface/AddOns/EverArrow/Nav.lua:412: attempt to index field 'floor' (a nil value)", s: "[string \"@Interface/AddOns/EverArrow/Nav.lua\"]:412: in function 'Route'\n[string \"@Interface/AddOns/Questicus/Arrow.lua\"]:88: in function <Interface/AddOns/Questicus/Arrow.lua:80>", n: 14, a: "EverArrow", k: "error" },
      { m: "Blocked: CCPlates tried to call SetAttribute()", n: 1, a: "CCPlates", k: "blocked", prev: true }] };
  window.DEMO_TICKETS = [
    { id: 43, nick: "Ossa", created: now - 25 * 60000, updated: now - 25 * 60000, addon: "Questicus", addonTitle: "Questicus", title: "Arrow points through the wall in Ragefire", sev: 3, shots: 2, status: "new", guess: "EverArrow", reporterReports: 2,
      preview: "In Ragefire the arrow points into the rock wall", text: "In Ragefire the arrow points into the rock wall instead of down the tunnel. Happens every time after the first boss.\nExpected: it follows the tunnel.", ctx, note: "", reply: "", unread: 1,
      messages: [{ id: 2, who: "dev", kind: "status", text: "need-info", at: now - 20 * 60000 }, { id: 3, who: "dev", kind: "msg", text: "Which floor were you on? A short video would help.", at: now - 20 * 60000 },
        { id: 6, who: "player", kind: "msg", text: "The bottom one, right after the lift. Clip attached.", at: now - 4 * 60000, files: 2, src: "app", list: [{ n: 1, name: "arrow.jpg", type: "image/jpeg", size: 480000 }, { n: 2, name: "ragefire.mp4", type: "video/mp4", size: 18400000 }] }] },
    { id: 42, nick: "Tinkwick", created: now - 3 * 3600000, updated: now - 3 * 3600000, addon: "", addonTitle: "", title: "Bags don't open after /reload", sev: 2, shots: 0, status: "new", guess: "BOAB", preview: "Pressing B does nothing", text: "Pressing B does nothing after a /reload.", ctx: Object.assign({}, ctx, { errors: [] }), note: "", reply: "" },
    { id: 40, nick: "Brakk", created: now - 2 * day, updated: now - day, addon: "CommandCenter", addonTitle: "Command Center", title: "Dock icons overlap the minimap", sev: 1, shots: 1, status: "looking", guess: "CommandCenter", preview: "At 1440p the dock", text: "At 1440p the dock icons sit on top of the minimap border.", ctx, note: "Sent to the hub chat", reply: "" }];
  const ads = [{ n: "Questicus", t: "Questicus", v: "0.9.046", on: true, mine: true }, { n: "EverArrow", t: "EverArrow", v: "0.6.10", on: true, mine: true },
    { n: "ForeverDB", t: "ForeverDB", v: "2026.12.12.204", on: true, mine: true }, { n: "CommandCenter", t: "Command Center", v: "3.0.8", on: false, mine: true },
    { n: "Details", t: "Details! Damage Meter", v: "1.2", on: true, mine: false }, { n: "BugSack", t: "BugSack", v: "10.2", on: true, mine: false }];
  window.DEMO_COLS = { totals: { collectors: 14, online: 4, playing: 2, inChat: 3, activeToday: 7, activeWeek: 11, entries: 1840211, entriesToday: 12844 },
    apps: { "1.0.22": 5, "1.0.21": 6, "1.0.19": 3 }, games: { "1.60.1.71346": 9, "1.60.1.71309": 2 },
    addons: [{ n: "ForeverDB", t: "ForeverDB", mine: true, players: 11 }, { n: "Questicus", t: "Questicus", mine: true, players: 9 }, { n: "Details", t: "Details! Damage Meter", players: 7 },
      { n: "EverArrow", t: "EverArrow", mine: true, players: 6 }, { n: "BugSack", t: "BugSack", players: 4 }, { n: "CommandCenter", t: "Command Center", mine: true, players: 3 }],
    collectors: [
      { id: "a1", nick: "Fatedfr", online: true, playing: true, inChat: true, playingSince: now - 85 * 60000, seen: now - 60000, lastPlayed: now, entries: 942110, syncs: 412, app: "1.0.22", game: "1.60.1.71346", lastSync: now - 4 * 60000, joined: now - 6 * day },
      { id: "a2", nick: "Thistlewick", online: true, playing: true, inChat: false, playingSince: now - 20 * 60000, seen: now - 120000, lastPlayed: now, entries: 210445, syncs: 88, app: "1.0.21", game: "1.60.1.71346", lastSync: now - 30 * 60000, joined: now - 4 * day },
      { id: "a3", nick: "Collector-0a0a", online: true, playing: false, inChat: true, seen: now - 3 * 60000, lastPlayed: now - 5 * 3600000, entries: 51200, syncs: 30, app: "1.0.22", game: "1.60.1.71346", lastSync: now - 6 * 3600000, joined: now - 3 * day },
      { id: "a4", nick: "Ember Quill", online: false, playing: false, seen: now - 26 * 3600000, lastPlayed: now - 27 * 3600000, entries: 118003, syncs: 51, app: "1.0.19", game: "1.60.1.71309", lastSync: now - 26 * 3600000, joined: now - 5 * day }] };
  window.DEMO_COLDETAIL = { joined: now - 6 * day, os: "win32 10.0.26100", wowFound: true, share: 0.51, syncsToday: 31, entriesToday: 4410, bugs: 2, chats: 14, tester: false, owner: true,
    perTable: { loot: 412004, spot: 220112, npc: 88120, vend: 41200, qst: 9120, ah: 140000, ftime: 210, de: 1120 }, addons: ads, addonsOn: 5, addonsAt: now - 2 * 3600000,
    recent: [{ at: now - 4 * 60000, entries: 182 }, { at: now - 34 * 60000, entries: 611 }, { at: now - 2 * 3600000, entries: 1204 }],
    tickets: [{ id: 2, title: "Bags don't open after /reload", status: "looking" }, { id: 1, title: "Showing strickly rep quests", status: "fixing" }] };
  window.DEMO_CHAT = [["Morrowgar", "anyone else mapping Zephras Isle today?", 14], ["Tinkwick", "yes - vendors on the north dock are all new", 12], ["Fatedfr", "nice, the rates for the crabs there just went live", 9], ["Ossa", "my sync shows 300+ entries from one evening, love it", 4]];
}
