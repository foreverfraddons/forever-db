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
  {
    const role = new URLSearchParams(location.search).get("testing");
    const S = Math.floor(now / 1000), H = 3600;
    const T = (id, n, a, t, k, p, extra) => Object.assign({ id, rev: 1, a, n, f: n, v: "0.6.79", k, p, d: S - 2 * 86400, needs: "", closed: false, w: 4, m: 10, h: 2, g: 1, o: 0, t, x: "It does what the title says, every time.", s: ["Do the first thing.", "Then the second.", "Look at the result."] }, extra);
    const d = window.DEMO_TSTD = {
      role, me: { name: role === "owner" ? "Owner" : "Tinkwick", points: 7, wait: role === "owner" ? 0 : 4, ok: true },
      list: [T("everarrow-loot-moves-you", "EverArrow", "everarrow", "Dungeon map follows you when you loot", "fix", 1, { w: 16, m: 20, h: 3, g: 2, needs: "A dungeon. Ragefire Chasm is best", x: "After most kills or loots your place moves on to about where you really are (within 30 to 50 yards). It never jumps far ahead for long." }),
        T("everarrow-group-kills", "EverArrow", "everarrow", "Dungeon map in a group: kills by others", "change", 3, { needs: "A dungeon group", pr: ["dungeon", "group"], q: "How many kills did the others get?" }),
        T("questicus-route-order", "Questicus", "questicus", "Route order in Durotar", "new", 2, { rev: 2 }),
        T("boab-bank-tab", "B.O.A.B.", "boab", "Bank tab sorts like the bags", "change", 2),
        T("sync-app-window", "Guinea Pig", "sync-app", "The tester itself", "new", 1, { v: "1.0.0" }),
        T("lexicon-autocorrect", "Lexicon", "lexicon", "Autocorrect leaves names alone", "fix", 2, { closed: true })],
      by: {
        "everarrow-loot-moves-you": [{ w: "Morrowgar", rev: 1, r: "fail", u: -1, x: "In Ragefire it jumped me to the last boss after the first pull.\nAfter /reload it was fine again.", at: S - 2 * H, av: "0.6.79", cl: "WARRIOR", lv: 15, p: 16 },
          { w: "Ossa", rev: 1, r: "ok", u: 1, x: "Worked every time for me.", at: S - 5 * H, av: "0.6.79", cl: "PRIEST", lv: 16, p: 0, void: role === "owner" ? "Answered in 10 seconds from Orgrimmar" : undefined, pts: 16 }],
        "sync-app-window": [{ me: role !== "owner", w: "Tinkwick", rev: 1, r: "ok", u: 1, x: "Kept my answer after /reload.", at: S - 26 * H, av: "1.0.0", cl: "SHAMAN", lv: 60, p: 4 }],
        "questicus-route-order": [{ w: "Brakk", rev: 1, r: "fail", u: 0, x: "Old try.", at: S - 80 * H, av: "1.0.2" }],
      },
      cents: 0.0528374, waiting: role === "owner" ? [
        { w: "Brakk", id: "everarrow-group-kills", rev: 1, r: "ok", u: 1, x: "Worked fine in the group.", at: S - 3 * H, av: "0.6.79", p: 20, pics: 0, t: "Dungeon map in a group: kills by others", n: "EverArrow", same: ["Ossa"],
          why: "Not seen: dungeon (12 of 60); Played 95 s of 240 s; One of his first 10 answers", ev: { t: 95, need: 240, st: S - 3 * H - 400, ok: ["group"], miss: ["dungeon"], n: { group: 80, dungeon: 12 }, shots: [] } },
        { w: "Morrowgar", id: "boab-bank-tab", rev: 1, r: "fail", u: -1, x: "The bank tab didn't sort at all.", at: S - 1 * H, av: "0.6.79", p: 4, pics: 0, t: "Bank tab sorts like the bags", n: "B.O.A.B.", same: [],
          why: "Picked at random for a look", ev: { t: 300, need: 120, st: S - 2 * H, ok: ["bank"], miss: [], n: { bank: 2 }, shots: [] } }] : [],
      earned: { Tinkwick: [{ id: "sync-app-window", rev: 1, n: "Guinea Pig", t: "The tester itself", p: 4, at: S - 26 * H }, { id: "boab-old", rev: 2, n: "B.O.A.B.", t: "Bank search", p: 3, at: S - 90 * H }], Morrowgar: [{ id: "everarrow-loot-moves-you", rev: 1, n: "EverArrow", t: "Dungeon map follows you when you loot", p: 16, at: S - 2 * H }] },
      board: [{ w: "Morrowgar", p: 12, ok: 9, fail: 3, at: S - 2 * H }, { me: true, w: "Tinkwick", p: 7, ok: 7, fail: 0, at: S - 26 * H }, { w: "Ossa", p: 5, ok: 4, fail: 1, at: S - 5 * H }, { w: "Brakk", p: 2, ok: 1, fail: 1, at: S - 80 * H }],
    };
    d.routes = role === "owner" ? { list: [
      { id: "R0utE0000001", w: "Tinkwick", key: "2770+2771:14:1", i: 1, name: "Copper Ore", zone: "Durotar", n: [100, 200, 0, 150, 260, 1, 220, 300, 0, 260, 240, 0, 180, 170, 1], was: [90, 190, 0, 230, 310, 0, 280, 220, 0], stops: 3, wasstops: 3, len: 820, waslen: 1040, t: S - 2 * H, v: "89", recv: (S - 2 * H) * 1000, pic: false },
      { id: "R0utE0000002", w: "Morrowgar", key: "2589:215:1", i: 1, name: "Linen Cloth", zone: "Mulgore", n: [10, 20, 0, 40, 60, 0], was: [12, 18, 0, 50, 70, 0], stops: 2, wasstops: 2, len: 300, waslen: 340, t: S - H, v: "89", recv: (S - H) * 1000, pic: true }], recent: [] } : null;
    window.DEMO_TST = () => ({ role: d.role, waiting: d.waiting, routes: d.routes, me: d.me, list: d.list, by: d.by, board: d.board, earned: d.earned, cents: d.cents, checked: now - 20000, installed: true, toSend: 0, owner: role === "owner",
      problems: role === "owner" ? [{ file: "tests-meter.json", error: "tests-meter.json: meter-dps-reset: steps must be 1 to 8 lines of up to 300 letters", kept: now - 86400000 }] : [] });
    state.testing = role ? { role, toTest: 4, fails: role === "owner" ? 1 : 0 } : { role: null };
  }
  const ok = (v) => Promise.resolve(v);
  window.api = {
    state: () => ok(state), syncNow: () => ok(state), setSettings: (p) => ok(Object.assign(state, { settings: Object.assign(state.settings, p) })), pickFolder: () => ok({ ok: false }),
    online: () => ok({ ok: true, me, all }), setNick: (nick) => ok({ ok: true, nick }), chatInfo: () => ok({ url: "", demo: true }),
    dbOverview: () => ok({ ok: true, build: "2026-12-06", source: "sample", total: 270931, tables }),
    dbRows: (t, q) => { const rows = npc.filter((r) => !q.search || r.join(" ").toLowerCase().includes(q.search.toLowerCase())).map(([key, name, value]) => ({ key, name, value })); return ok({ total: rows.length, of: 15013, rows }); },
    updateCheck: () => ok(state), addonCheck: () => ok(state),
    devMe: () => ok(window.DEMO_DEV), devLogin: (n, p) => ok(p === "demo" ? Object.assign(window.DEMO_DEV, { ok: true, dev: n || "Tester" }) : { ok: false, error: "That name and password don't match." }),
    devRepos: () => ok(Object.assign({ ok: true, repos: [
      { repo: "foreverfraddons/Questicus", name: "Questicus", about: "A questing guide. It plans the quickest route through your quests for your level, shows one step at a time with waypoints and map info, and points out gear upgrades along the way.", branch: "main", branches: [{ name: "main" }, { name: "arrow-fix" }] },
      { repo: "foreverfraddons/iNeed", name: "EyeKneed", about: "An \"I need...\" button. Find the nearest repairs, food and water, innkeeper, banker, mailbox, flight master, stable master or your trainers, and get led there. It also has farming routes for herbs, ore and more.", branch: "main", branches: [{ name: "main" }] }] }, window.DEMO_DEV)),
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
    // Testing (?testing=owner or ?testing=tester): made-up tests and testers
    testing: () => ok(window.DEMO_TST()), testingOpenDir: () => ok({ ok: true }),
    testingAnswer: (id, rev, r, u, x) => { const d = window.DEMO_TSTD; (d.by[id] = (d.by[id] || []).filter((e) => !e.me)).unshift({ me: true, w: d.me.name, rev, r, u, x, at: Math.floor(Date.now() / 1000), src: "app", p: (d.list.find((t) => t.id === id) || {}).w }); return ok(Object.assign({ ok: true }, window.DEMO_TST())); },
    testingClose: (id, c) => { const t = window.DEMO_TSTD.list.find((e) => e.id === id); t.closed = !!c; t.byOwner = c !== null; return ok(Object.assign({ ok: true }, window.DEMO_TST())); },
    testingSend: () => ok({ ok: true, sent: true, file: "jobs-everarrow.md" }),
    testingApprove: (w, id) => { const d2 = window.DEMO_TSTD; d2.waiting = d2.waiting.filter((x) => !(x.w === w && (id === null || x.id === id))); return ok(Object.assign({ ok: true }, window.DEMO_TST())); },
    testingShot: () => ok({ ok: false, error: "demo" }),
    routesShot: () => ok({ ok: false, error: "demo" }),
    routesDecide: (id) => { window.DEMO_TSTD.routes.list = window.DEMO_TSTD.routes.list.filter((x) => x.id !== id); return ok({ ok: true, routes: window.DEMO_TSTD.routes }); },
    testingVoid: (w, id, rev, why) => { const r = (window.DEMO_TSTD.by[id] || []).find((e) => e.w === w); if (r) { r.void = why || undefined; r.pts = r.pts || r.p; r.p = why ? 0 : r.pts; r.hidden = !!why; } return ok(Object.assign({ ok: true }, window.DEMO_TST())); },
    whatsNew: () => ok({ list: window.DEMO_WN || [], version: "1.0.26", seen: new URLSearchParams(location.search).get("wn") ? "1.0.23" : "1.0.26" }), whatsNewSeen: () => ok({ ok: true }),
    devFollow: () => ok(window.DEMO_DEV), shots: () => ok({ files: [] }), setBg: () => ok(state), pickImage: () => ok({ ok: false }), bgImage: () => ok({ ok: false }), updateInstall: () => ok(false), openLink: () => {}, window: () => {}, onState: () => {},
  };
  window.DEMO_DEV = new URLSearchParams(location.search).get("dev") === "open"
    ? { dev: "Kovarel", installed: { "foreverfraddons/Questicus": { repo: "foreverfraddons/Questicus", branch: "main", sha: "8".repeat(40), number: 311, version: "0.9.041", message: "Escort steps keep their pin after /reload", at: Date.now() - 600000 },
      "foreverfraddons/CommandCenter": { repo: "foreverfraddons/CommandCenter", branch: "main", sha: "9".repeat(40), number: 54, folders: ["CommandCenter"], at: Date.now() - 86400000 } }, release: { iNeed: "1.4.2" }, appVersion: "1.0.14", follow: { "foreverfraddons/Questicus": "main" } }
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
