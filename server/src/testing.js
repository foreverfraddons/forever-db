// Testing (CC Tester, requests-sync-app.md R-1, 2026-12-24): the owner's app uploads the chats' test lists, testers'
// apps fetch them (Tests.lua for the CC Tester addon) and send what testers answered; points = how many different
// tests (test id + rev) a tester answered. Only testers (signed in through the dev portal) and the owner may read or answer.
//
//   GET  /v1/testing/state?v=<n>   { same, v } when nothing changed (2 small rows read), else everything below    (X-Install, tester / owner)
//        { v, role, me: { name, points, ok }, list: [entries as in Tests.lua], by: { id: [results] }, board: [...] }
//   POST /v1/testing/results       { results: [{ rid, id, rev, r, u, x, at, av, gv, cl, lv, fa, src }] } -> { got: { rid: at }, failed: { rid: why } }
//   POST /v1/owner/tests           { lists: { <slug>: [entries] } }   the chats' test lists, as the owner's app checked them (owner)
//   POST /v1/owner/test            { id, closed: true | false | null }  Jeffrey closes / reopens a test (null = as the chat's file says)
//   POST /v1/owner/void            { w, id, rev, why } voids a junk result (its points go) / { w, id, rev, lift: true } lifts it
//
// Points are money (addon 1.1.0): a test is worth w points (worked out here from its effort, never taken from a tester), a point is
// CENTS cents. A result keeps the points its test was worth when it first arrived. A voided result earns nothing and every rid
// received for it before the void is refused from then on; a changed answer (a new rid) is taken but earns 0 until the void is lifted.
//
// Testers' feedback (x) is player text: one block of at most 1000 letters, control characters out (line breaks kept).

const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json" } });
const line = (s, n) => String(s == null ? "" : s).replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim().slice(0, n);
const block = (s, n) => [...String(s == null ? "" : s).replace(/\r\n?|[\u0085\u2028\u2029]/g, "\n").replace(/[\u0000-\u0009\u000b-\u001f\u007f]/g, "").trim()].slice(0, n).join("");
const ID = /^[a-z0-9-]{3,60}$/, SLUG = /^[a-z0-9-]{2,30}$/, RID = /^[0-9a-z]{12}$/, FOLDER = /^[A-Za-z0-9_.-]{1,64}$/;
const DAY = 86400;
const MAX_TESTS = 3000, MAX_RESULTS = 300;
export const OWNER_NAME = "Owner";
export const CENTS = 1.27336;                 // what a point is worth, in cents (Jeffrey, 2026-12-24 - ask him before changing it)
const clampInt = (v, lo, hi, d) => { const n = Number(v); return Number.isInteger(n) && n >= lo && n <= hi ? n : d; };
// tests.py points(): minutes / 5 (rounded, halves up) + 2 per difficulty step above 1 + 2 per travel step + 3 per group step, at least 1
export const points = (m, h, g, o) => Math.max(1, Math.floor((m * 2 + 5) / 10) + 2 * (h - 1) + 2 * g + 3 * o);

export class Testing {
  constructor(hub) {
    this.hub = hub;
    hub.sql.exec(`
      CREATE TABLE IF NOT EXISTS tests (id TEXT PRIMARY KEY, slug TEXT, rev INTEGER, data TEXT, fclosed INTEGER DEFAULT 0,
        oclosed INTEGER, gone INTEGER DEFAULT 0, closed_at INTEGER, at INTEGER);
      CREATE INDEX IF NOT EXISTS tests_slug ON tests (slug);
      CREATE TABLE IF NOT EXISTS testrevs (id TEXT, rev INTEGER, PRIMARY KEY (id, rev));
      CREATE TABLE IF NOT EXISTS tresults (w TEXT, id TEXT, rev INTEGER, rid TEXT, r TEXT, u INTEGER, x TEXT, at INTEGER,
        av TEXT, gv TEXT, cl TEXT, lv INTEGER, fa TEXT, src TEXT, recv INTEGER, PRIMARY KEY (w, id, rev));
      CREATE INDEX IF NOT EXISTS tresults_id ON tresults (id, rev);
      -- every rid received for a result (tester, test, rev), with when it first came: a void refuses the ones received before it
      CREATE TABLE IF NOT EXISTS trids (rid TEXT, w TEXT, id TEXT, rev INTEGER, first INTEGER, PRIMARY KEY (w, id, rev, rid));
    `);
    for (const c of ["p INTEGER DEFAULT 1", "void TEXT", "void_at INTEGER"]) {
      try { hub.sql.exec("ALTER TABLE tresults ADD COLUMN " + c); } catch (e) { /* already there */ }
    }
    // the tester addon's repository in the dev portal list (requests-sync-app.md R-1 #6), once
    if (!hub.one("SELECT v FROM meta WHERE k = 'testerfr_repo'")) {
      hub.sql.exec("INSERT OR IGNORE INTO devrepos (repo, name, added) VALUES ('foreverfraddons/Testerfr', 'CC Tester', ?)", Date.now());
      hub.sql.exec("INSERT INTO meta (k, v) VALUES ('testerfr_repo', '1') ON CONFLICT(k) DO UPDATE SET v = '1'");
    }
    this.cache = null;            // { v, value } - the shared part of testing/state, worked out once per change
  }

  // who may test: a tester (dev portal name) or the owner's install
  who(u) {
    const dev = this.hub.dev && this.hub.dev.devOf(u);
    if (u.owner) {
      // the owner tests under one fixed name: his nick the first time (so a later nick change doesn't split his points)
      // (always this one name on every one of his PCs, signed into the dev portal or not - review R-1 #4)
      let r = this.hub.one("SELECT v FROM meta WHERE k = 'testing_owner'");
      if (!r) {
        const nick = String(u.nick || "").replace(/[^\p{L}\p{N} _\-]/gu, "").trim().slice(0, 24);
        const name = dev || (nick && !/^Collector-/.test(nick) && !this.hub.one("SELECT 1 AS x FROM devs WHERE lower(name) = lower(?)", nick) ? nick : OWNER_NAME);
        this.hub.sql.exec("INSERT INTO meta (k, v) VALUES ('testing_owner', ?) ON CONFLICT(k) DO NOTHING", name);
        r = { v: name };
      }
      return { role: "owner", name: r.v };
    }
    if (dev) return { role: "tester", name: dev };
    return null;
  }
  ver() { const r = this.hub.one("SELECT v FROM meta WHERE k = 'testing_v'"); return r ? Number(r.v) || 0 : 0; }
  bump() {
    this.hub.sql.exec("INSERT INTO meta (k, v) VALUES ('testing_v', '1') ON CONFLICT(k) DO UPDATE SET v = CAST(CAST(v AS INTEGER) + 1 AS TEXT)");
    this.cache = null;
  }

  async handle(path, request, url, u) {
    const method = request.method;
    if (path === "owner/tests" || path === "owner/test" || path === "owner/void") {
      if (!u.owner) return json({ error: "locked" }, 403);
      const b = await request.json().catch(() => null);
      if (!b || typeof b !== "object") return json({ error: "bad body" }, 400);
      if (method !== "POST") return json({ error: "not found" }, 404);
      return path === "owner/tests" ? this.upload(b) : path === "owner/test" ? this.close(b) : this.voidIt(b);
    }
    const w = this.who(u);
    if (!w) return json({ error: "Only testers can see the tests - sign in to the dev portal first.", tester: false }, 403);
    if (path === "testing/state" && method === "GET") return this.state(url, w);
    if (path === "testing/results" && method === "POST") {
      const b = await request.json().catch(() => null);
      if (!b || !Array.isArray(b.results)) return json({ error: "bad body" }, 400);
      return this.results(b.results, w);
    }
    return json({ error: "not found" }, 404);
  }

  // ------------------------------------------------------------------ the owner
  // one entry of a list, as the owner's app checked it (tests.py's rules): cleaned again, never trusted blindly
  entry(t, slug) {
    if (!t || typeof t !== "object") return null;
    const id = String(t.id || ""), rev = Number(t.rev);
    if (!ID.test(id) || !id.startsWith(slug + "-") || !Number.isInteger(rev) || rev < 1 || rev > 100000) return null;
    const title = line(t.t, 90), expect = block(t.x, 500);
    const steps = (Array.isArray(t.s) ? t.s : []).slice(0, 8).map((s) => line(s, 300)).filter(Boolean);
    if (!title || !expect || !steps.length) return null;
    return {
      id, rev, a: slug, n: line(t.n, 60) || slug, f: FOLDER.test(String(t.f || "")) ? String(t.f) : "", v: line(t.v, 30),
      k: ["new", "change", "fix"].includes(t.k) ? t.k : "change", p: [1, 2, 3].includes(Number(t.p)) ? Number(t.p) : 2,
      d: Math.max(0, Math.floor(Number(t.d) || 0)), needs: line(t.needs, 200), closed: t.closed === true, t: title, x: expect, s: steps,
      why: line(t.why, 200),
      ...(() => { const m = clampInt(t.m, 1, 240, 5), h = clampInt(t.h, 1, 5, 1), g = clampInt(t.g, 0, 3, 0), o = clampInt(t.o, 0, 2, 0); return { m, h, g, o, w: points(m, h, g, o) }; })(),
    };
  }
  upload(b) {
    const lists = b.lists && typeof b.lists === "object" ? b.lists : null;
    if (!lists) return json({ error: "no lists" }, 400);
    const now = Date.now();
    let changed = 0, count = 0;
    const slugs = Object.keys(lists).filter((s) => SLUG.test(s) && Array.isArray(lists[s]));
    const total = this.hub.one("SELECT COUNT(*) AS n FROM tests").n;
    for (const slug of slugs) {
      const keep = new Set();
      for (const raw of lists[slug].slice(0, 400)) {
        const t = this.entry(raw, slug);
        if (!t || keep.has(t.id)) continue;
        keep.add(t.id); count++;
        const old = this.hub.one("SELECT * FROM tests WHERE id = ?", t.id);
        if (!old && total + changed >= MAX_TESTS) continue;
        const data = JSON.stringify(t);
        if (old && old.data === data && old.slug === slug && !old.gone) continue;
        const was = old ? (old.oclosed === null || old.oclosed === undefined ? !!old.fclosed : !!old.oclosed) : false;
        const oclosed = old ? old.oclosed : null;
        const now2 = oclosed === null || oclosed === undefined ? t.closed : !!oclosed;
        const closedAt = now2 ? (was && old.closed_at ? old.closed_at : now) : null;
        this.hub.sql.exec(`INSERT INTO tests (id, slug, rev, data, fclosed, oclosed, gone, closed_at, at) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
          ON CONFLICT(id) DO UPDATE SET slug = excluded.slug, rev = excluded.rev, data = excluded.data, fclosed = excluded.fclosed, gone = 0,
          closed_at = excluded.closed_at, at = excluded.at`, t.id, slug, t.rev, data, t.closed ? 1 : 0, oclosed === undefined ? null : oclosed, closedAt, now);
        // only revs that were really published count (review R-1 #1: filling the gaps let testers earn for revs nobody saw)
        this.hub.sql.exec("INSERT OR IGNORE INTO testrevs (id, rev) VALUES (?, ?)", t.id, t.rev);
        changed++;
      }
      // tests no longer in the chat's file: kept (their results and points stay), just not listed
      for (const r of this.hub.rows("SELECT id FROM tests WHERE slug = ? AND gone = 0", slug)) {
        if (!keep.has(r.id)) { this.hub.sql.exec("UPDATE tests SET gone = 1 WHERE id = ?", r.id); changed++; }
      }
    }
    if (changed) this.bump();
    return json({ ok: true, changed, tests: count, v: this.ver() });
  }
  close(b) {
    const id = String(b.id || "");
    const t = ID.test(id) && this.hub.one("SELECT * FROM tests WHERE id = ?", id);
    if (!t) return json({ error: "no such test" }, 404);
    const oc = b.closed === true ? 1 : b.closed === false ? 0 : null;
    const eff = oc === null ? !!t.fclosed : !!oc;
    const was = t.oclosed === null ? !!t.fclosed : !!t.oclosed;
    this.hub.sql.exec("UPDATE tests SET oclosed = ?, closed_at = ? WHERE id = ?", oc, eff ? (was && t.closed_at ? t.closed_at : Date.now()) : null, id);
    this.bump();
    return json({ ok: true, closed: eff, v: this.ver() });
  }

  voidIt(b) {
    const w = line(b.w, 40), id = String(b.id || ""), rev = Number(b.rev);
    const row = w && ID.test(id) && Number.isInteger(rev) && this.hub.one("SELECT void FROM tresults WHERE w = ? AND id = ? AND rev = ?", w, id, rev);
    if (!row) return json({ error: "no such result" }, 404);
    if (b.lift === true) this.hub.sql.exec("UPDATE tresults SET void = NULL, void_at = NULL WHERE w = ? AND id = ? AND rev = ?", w, id, rev);
    else {
      const why = line(b.why, 120) || "Voided by the developer.";
      this.hub.sql.exec("UPDATE tresults SET void = ?, void_at = ? WHERE w = ? AND id = ? AND rev = ?", why, Date.now(), w, id, rev);
    }
    this.bump();
    return json({ ok: true, v: this.ver() });
  }

  // ------------------------------------------------------------------ testers
  shared(v) {
    if (this.cache && this.cache.v === v) return this.cache.value;
    const now = Date.now();
    const tests = this.hub.rows("SELECT * FROM tests");
    const list = [], info = new Map();
    for (const t of tests) {
      let d;
      try { d = JSON.parse(t.data); } catch (e) { continue; }
      const closed = t.oclosed === null ? !!t.fclosed : !!t.oclosed;
      d.closed = closed;
      d.byOwner = t.oclosed !== null;
      if (t.closed_at) d.closedAt = Math.floor(t.closed_at / 1000);
      info.set(t.id, { rev: t.rev, closed, gone: !!t.gone, recent: !closed || (t.closed_at && now - t.closed_at < 30 * DAY * 1000), n: d.n, t: d.t });
      if (!t.gone) list.push(d);
    }
    const all = this.hub.rows("SELECT r.w, r.id, r.rev, r.rid, r.r, r.u, r.x, r.at, r.av, r.gv, r.cl, r.lv, r.src, r.p, r.void, r.void_at, t.first AS first FROM tresults r LEFT JOIN trids t ON t.w = r.w AND t.id = r.id AND t.rev = r.rev AND t.rid = r.rid");
    // voided rids per tester (received before the void): refused, never in got / by / points
    const voids = this.hub.rows("SELECT r.w, t.rid, r.void FROM tresults r JOIN trids t ON t.w = r.w AND t.id = r.id AND t.rev = r.rev WHERE r.void IS NOT NULL AND t.first <= r.void_at");
    const voided = {};
    for (const x of voids) (voided[x.w] || (voided[x.w] = {}))[x.rid] = x.void;
    const by = {}, owner = {}, board = new Map(), earned = {};
    for (const r of all) {
      const hidden = r.void !== null && (r.first || 0) <= (r.void_at || 0);        // the voided answer itself
      const p = r.void !== null ? 0 : r.p || 0;
      const e = { w: r.w, rev: r.rev, r: r.r, u: r.u, x: r.x, at: r.at, av: r.av, gv: r.gv, cl: r.cl, lv: r.lv, src: r.src, p };
      (owner[r.id] || (owner[r.id] = [])).push(Object.assign({}, e, r.void !== null ? { void: r.void, pts: r.p || 0, hidden } : {}));
      if (hidden) continue;
      const b = board.get(r.w) || { w: r.w, p: 0, ok: 0, fail: 0, at: 0 };
      b.p += p; if (r.r === "ok") b.ok++; else b.fail++; b.at = Math.max(b.at, r.at || 0);
      board.set(r.w, b);
      const t = info.get(r.id);
      (earned[r.w] || (earned[r.w] = [])).push({ id: r.id, rev: r.rev, n: t ? t.n : "", t: t ? t.t : r.id, p, at: r.at });
      if (t && !t.gone && t.rev === r.rev && t.recent) (by[r.id] || (by[r.id] = [])).push(e);
    }
    for (const k of Object.keys(by)) by[k].sort((a, b) => b.at - a.at);
    for (const k of Object.keys(owner)) owner[k].sort((a, b) => b.at - a.at);
    for (const k of Object.keys(earned)) earned[k].sort((a, b) => b.at - a.at);
    const value = { list, by, owner, voided, earned, board: [...board.values()].sort((a, b) => b.p - a.p || b.at - a.at) };
    this.cache = { v, value };
    return value;
  }
  state(url, w) {
    const v = this.ver();
    const asked = url.searchParams.get("v");
    // the app's own check: the version and who it is (a tester removed or added changes the answer)
    const sig = v + ":" + w.role + ":" + w.name;
    if (asked && asked === sig) return json({ same: true, v: sig });
    const s = this.shared(v);
    const mark = (arr) => arr.map((e) => (e.w === w.name ? Object.assign({ me: true }, e) : e));
    const by = {};
    const src = w.role === "owner" ? s.owner : s.by;
    for (const [id, arr] of Object.entries(src)) by[id] = mark(arr);
    const mine = s.board.find((b) => b.w === w.name);
    return json({
      v: sig, role: w.role, cents: CENTS, me: { name: w.name, points: mine ? mine.p : 0, ok: true },
      list: s.list, by, board: s.board.map((b) => (b.w === w.name ? Object.assign({ me: true }, b) : b)),
      voided: s.voided[w.name] || {},
      // Earnings: a tester sees his own list, the owner everybody's
      earned: w.role === "owner" ? s.earned : { [w.name]: s.earned[w.name] || [] },
    });
  }
  results(list, w) {
    const got = {}, failed = {};
    const now = Date.now(), nowS = Math.floor(now / 1000);
    let changed = 0;
    for (const x of list.slice(0, MAX_RESULTS)) {
      if (!x || typeof x !== "object" || !RID.test(String(x.rid || ""))) continue;
      const rid = String(x.rid), id = String(x.id || ""), rev = Number(x.rev), at = Math.floor(Number(x.at));
      const t = ID.test(id) && this.hub.one("SELECT rev, data FROM tests WHERE id = ?", id);
      if (!t) { failed[rid] = "There's no such test (any more)."; continue; }
      if (!Number.isInteger(rev) || !this.hub.one("SELECT 1 AS x FROM testrevs WHERE id = ? AND rev = ?", id, rev)) { failed[rid] = "That version of the test never existed."; continue; }
      if (x.r !== "ok" && x.r !== "fail") { failed[rid] = "The answer has to be working or not working."; continue; }
      if (!Number.isFinite(at) || at < 1600000000 || at > nowS + DAY) { failed[rid] = "The time on the answer is wrong."; continue; }
      const u = [1, -1, 0].includes(Number(x.u)) ? Number(x.u) : 0;
      const lv = Math.max(0, Math.min(100, Math.floor(Number(x.lv) || 0)));
      const row = this.hub.one("SELECT at, rid, void, void_at FROM tresults WHERE w = ? AND id = ? AND rev = ?", w.name, id, rev);
      const seen = this.hub.one("SELECT first FROM trids WHERE w = ? AND id = ? AND rev = ? AND rid = ?", w.name, id, rev, rid);
      // a voided result: every rid received before the void stays refused, however often it comes
      if (row && row.void !== null && seen && seen.first <= row.void_at) { failed[rid] = row.void; continue; }
      if (!seen) this.hub.sql.exec("INSERT OR IGNORE INTO trids (rid, w, id, rev, first) VALUES (?, ?, ?, ?, ?)", rid, w.name, id, rev, now);
      if (row && row.at >= at) { got[rid] = at; continue; }      // older or the same: confirmed as it is, newest stays
      // the points: what the test is worth now, fixed when the result first arrives (a changed answer keeps them)
      let p = 1;
      if (!row) { try { p = Math.max(1, Math.floor(Number(JSON.parse(t.data).w) || 1)); } catch (e) { p = 1; } }
      this.hub.sql.exec(`INSERT INTO tresults (w, id, rev, rid, r, u, x, at, av, gv, cl, lv, fa, src, recv, p) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(w, id, rev) DO UPDATE SET rid = excluded.rid, r = excluded.r, u = excluded.u, x = excluded.x, at = excluded.at, av = excluded.av,
        gv = excluded.gv, cl = excluded.cl, lv = excluded.lv, fa = excluded.fa, src = excluded.src, recv = excluded.recv`,
      w.name, id, rev, rid, x.r, u, block(x.x, 1000), at, line(x.av, 30), line(x.gv, 30), line(x.cl, 20).toUpperCase().replace(/[^A-Z]/g, ""), lv,
      ["Horde", "Alliance"].includes(x.fa) ? x.fa : "", x.src === "app" ? "app" : "game", now, p);
      got[rid] = at;
      changed++;
    }
    if (changed) this.bump();
    return json({ ok: true, got, failed, v: this.ver() });
  }
}
