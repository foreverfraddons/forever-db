// Farming routes changed by testers (requests-sync-app.md R-8, EyeKneed r89, 2026-12-26). A tester's app sends the routes
// the tester "locked in" in EyeKneed's editor (EyeKneedCollect.redits) with a picture; Jeffrey approves or refuses each in his
// app; approved ones go to forever-db's checkup as a source of their own (GET /v1/export/routes) and from there into
// ForeverDB.froute for everyone. Only the server decides who is a tester (Testing.who: dev portal sign-in, or the owner).
//
//   POST /v1/routes/edits      { edits: [ { id, key, i, n, was, item, items, name, zone, area, ui, len, waslen, t, v, shot, old } | { id, gone: true, t, old } ] }
//                              -> { got: { id: "wait" | "gone" | ... }, failed: { id: why } }                     (tester / owner)
//   POST /v1/routes/shot       { id, data: base64 JPEG }   the picture of one of my waiting routes                   (tester / owner)
//   GET  /v1/routes/answers    -> { answers: { id: { ok, x } } }   decisions on my routes, last 60 days               (tester / owner)
//   GET  /v1/owner/routes?v=   -> { same } or { v, list: [waiting], recent: [decided, 30 days] }                    (owner)
//   POST /v1/owner/route       { id, ok: true | false, x }   Approve / Refuse                                         (owner)
//   GET  /v1/owner/rshot?id=   -> { data }   a route's picture                                                     (owner)
//   GET  /v1/export/routes     -> { routes: [ { key, i, n, t, at } ] }   every approved route, for the checkup          (Bearer EXPORT_KEY)
//
// Everything in an edit is a player's data: types, sizes and ranges are checked here, text is plain text.

const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json" } });
const line = (s, n) => String(s == null ? "" : s).replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim().slice(0, n);
const RID = /^[0-9A-Za-z]{12}$/;
const KEY = /^\d{1,7}(\+\d{1,7}){0,15}:\d{1,7}:\d{1,4}$/;      // "<item+item>:<area>:<part>", exactly froute's key
const MAX_SHOT = 1600 * 1024;
const DAY = 86400000;
const MAX_PER_CALL = 50, MAX_WAITING = 200;                     // per tester

const num = (v, lo, hi) => { const x = Number(v); return Number.isFinite(x) && x >= lo && x <= hi ? x : null; };
const ints = (v, max) => (Array.isArray(v) ? v : v && typeof v === "object" ? Object.values(v) : []).map((x) => num(x, 1, 1e7)).filter((x) => x !== null).map(Math.floor).slice(0, max);
// froute's n: x, y, kind per point (kind 0 stop, 1 bend), up to 150 points; the same rules as tools/build.py clean_froute
function points(v) {
  const n = Array.isArray(v) ? v : v && typeof v === "object" ? Object.keys(v).sort((a, b) => Number(a) - Number(b)).map((k) => v[k]) : null;
  if (!n || n.length < 6 || n.length % 3 || n.length > 450) return null;
  const out = [];
  for (let j = 0; j < n.length; j++) {
    const x = Number(n[j]);
    if (!Number.isFinite(x) || Math.abs(x) >= 20000) return null;
    if (j % 3 === 2) { if (x !== 0 && x !== 1) return null; out.push(x); } else out.push(Math.round(x * 10) / 10);
  }
  if (out.filter((x, j) => j % 3 === 2 && x === 0).length < 2) return null;      // at least two stops
  return out;
}

export class Routes {
  constructor(hub) {
    this.hub = hub;
    hub.sql.exec(`
      CREATE TABLE IF NOT EXISTS redits (id TEXT PRIMARY KEY, w TEXT, user TEXT, key TEXT, i INTEGER, n TEXT, was TEXT, item INTEGER, items TEXT,
        name TEXT, zone TEXT, area INTEGER, ui INTEGER, len INTEGER, waslen INTEGER, t INTEGER, v TEXT, status TEXT, x TEXT, recv INTEGER,
        decided INTEGER, pic INTEGER DEFAULT 0);
      CREATE INDEX IF NOT EXISTS redits_status ON redits (status);
      CREATE INDEX IF NOT EXISTS redits_w ON redits (w, key);
      CREATE INDEX IF NOT EXISTS redits_ws ON redits (w, status, decided);
      CREATE TABLE IF NOT EXISTS rshots (id TEXT PRIMARY KEY, data TEXT, at INTEGER, del_after INTEGER);
      CREATE INDEX IF NOT EXISTS rshots_del ON rshots (del_after);
    `);
    this.cache = null;
  }
  ver() { const r = this.hub.one("SELECT v FROM meta WHERE k = 'routes_v'"); return r ? Number(r.v) || 0 : 0; }
  bump() { this.hub.sql.exec("INSERT INTO meta (k, v) VALUES ('routes_v', '1') ON CONFLICT(k) DO UPDATE SET v = CAST(CAST(v AS INTEGER) + 1 AS TEXT)"); this.cache = null; }

  async handle(path, request, url, u) {
    const m = request.method;
    if (path === "export/routes") return this.exportRoutes(request);
    if (path.startsWith("owner/")) {
      if (!u.owner) return json({ error: "locked" }, 403);
      if (path === "owner/routes" && m === "GET") return this.ownerList(url);
      if (path === "owner/rshot" && m === "GET") { const r = this.hub.one("SELECT data FROM rshots WHERE id = ?", String(url.searchParams.get("id") || "")); return r ? json({ data: r.data }) : json({ error: "no picture" }, 404); }
      if (path === "owner/route" && m === "POST") { const b = await request.json().catch(() => null); return b ? this.decide(b) : json({ error: "bad body" }, 400); }
      return json({ error: "not found" }, 404);
    }
    // the role is the server's: checked when anything arrives, never taken from the game's file
    const w = this.hub.testing && this.hub.testing.who(u);
    if (!w) return json({ error: "Only testers can change farming routes - sign in to the dev portal first.", tester: false }, 403);
    if (path === "routes/edits" && m === "POST") {
      const b = await request.json().catch(() => null);
      if (!b || !Array.isArray(b.edits)) return json({ error: "bad body" }, 400);
      return this.edits(b.edits, w, u);
    }
    if (path === "routes/shot" && m === "POST") {
      if (Number(request.headers.get("content-length") || 0) > MAX_SHOT + 4096) return json({ error: "too large" }, 413);
      const b = await request.json().catch(() => null);
      return b ? this.shot(b, w) : json({ error: "bad body" }, 400);
    }
    if (path === "routes/answers" && m === "GET") {
      const rows = this.hub.rows("SELECT id, status, x FROM redits WHERE w = ? AND status IN ('ok', 'refused') AND decided > ?", w.name, Date.now() - 60 * DAY);
      const answers = {};
      for (const r of rows) answers[r.id] = r.status === "ok" ? { ok: true } : { ok: false, x: r.x || "" };
      return json({ answers });
    }
    return json({ error: "not found" }, 404);
  }

  // ------------------------------------------------------------------ from testers
  edits(list, w, u) {
    const got = {}, failed = {}, retry = {};
    const now = Date.now();
    let changed = 0;
    for (const e of list.slice(0, MAX_PER_CALL)) {
      if (!e || typeof e !== "object" || !RID.test(String(e.id || ""))) continue;
      const id = String(e.id), t = num(e.t, 1600000000, now / 1000 + DAY / 1000);
      const old = this.hub.one("SELECT w, status FROM redits WHERE id = ?", id);
      if (old && old.w !== w.name) { failed[id] = "That id belongs to someone else."; continue; }
      // the ones this one replaces (or that were taken back): those still waiting go - once this one is checked and kept
      const olds = (Array.isArray(e.old) ? e.old : e.old && typeof e.old === "object" ? Object.values(e.old) : []).map(String).filter((x) => RID.test(x) && x !== id).slice(0, 50);
      const dropOlds = () => {
        for (const o of olds) {
          const r = this.hub.one("SELECT status FROM redits WHERE id = ? AND w = ?", o, w.name);
          if (r && r.status === "wait") { this.hub.sql.exec("UPDATE redits SET status = 'replaced', decided = ? WHERE id = ?", now, o); this.dropShot(o); changed++; }
        }
      };
      if (e.gone === true) {
        dropOlds();
        if (old && old.status === "wait") { this.hub.sql.exec("UPDATE redits SET status = 'gone', decided = ? WHERE id = ?", now, id); this.dropShot(id); changed++; }
        got[id] = old ? (old.status === "wait" ? "gone" : old.status) : "gone";
        continue;
      }
      if (old) { got[id] = old.status; continue; }                 // already here: its answer stands (a changed route has a new id)
      const key = String(e.key || ""), n = points(e.n), was = points(e.was), i = num(e.i, 0, 100000);       // (continents go past 1000: Zephras Isle is 2991)
      if (!KEY.test(key)) { failed[id] = "The route's key isn't right."; continue; }
      if (!n) { failed[id] = "The route's points aren't right."; continue; }
      if (i === null || t === null) { failed[id] = "The route's map or time isn't right."; continue; }
      // a newer route of the same tester for the same key replaces his waiting one (another tester's stays); an older one that
      // arrives late (another account of his) is kept as replaced at once
      const same = this.hub.rows("SELECT id, t FROM redits WHERE w = ? AND key = ? AND status = 'wait'", w.name, key);
      // (a newer one of his already approved counts too: the older one mustn't be approved over it)
      const newer = same.some((r) => r.t > t) || !!this.hub.one("SELECT id FROM redits WHERE w = ? AND key = ? AND status = 'ok' AND t > ? LIMIT 1", w.name, key, t);
      // too many waiting is a "not yet": the app sends it again later, and the game isn't told it was refused
      if (!newer && this.hub.one("SELECT COUNT(*) AS c FROM redits WHERE w = ? AND status = 'wait'", w.name).c - same.length >= MAX_WAITING) { retry[id] = "Too many routes waiting."; continue; }
      if (!newer) { for (const r of same) { this.hub.sql.exec("UPDATE redits SET status = 'replaced', decided = ? WHERE id = ?", now, r.id); this.dropShot(r.id); } dropOlds(); }
      const items = ints(e.items, 16), item = num(e.item, 1, 1e7);
      this.hub.sql.exec(`INSERT INTO redits (id, w, user, key, i, n, was, item, items, name, zone, area, ui, len, waslen, t, v, status, recv)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'wait', ?)`,
      id, w.name, u.id, key, Math.floor(i), JSON.stringify(n), was ? JSON.stringify(was) : null, item === null ? null : Math.floor(item), JSON.stringify(items),
      line(e.name, 60), line(e.zone, 60), Math.floor(num(e.area, 0, 1e7) || 0), Math.floor(num(e.ui, 0, 1e6) || 0),
      Math.round(num(e.len, 0, 1e7) || 0), Math.round(num(e.waslen, 0, 1e7) || 0), Math.floor(t), line(e.v, 20), now);
      if (newer) this.hub.sql.exec("UPDATE redits SET status = 'replaced', decided = ? WHERE id = ?", now, id);
      got[id] = newer ? "replaced" : "wait";
      changed++;
    }
    if (changed) this.bump();
    return json({ ok: true, got, failed, retry });
  }
  shot(b, w) {
    const id = String(b.id || ""), data = String(b.data || "");
    if (!RID.test(id)) return json({ error: "bad id" }, 400);
    if (data.length > MAX_SHOT || !/^\/9j\/[A-Za-z0-9+/=]+$/.test(data)) return json({ error: "not a JPEG, or too large" }, 400);
    const r = this.hub.one("SELECT status FROM redits WHERE id = ? AND w = ?", id, w.name);
    if (!r) return json({ error: "no such route" }, 404);
    if (r.status !== "wait") return json({ error: "already decided" }, 409);
    this.hub.sql.exec("INSERT INTO rshots (id, data, at, del_after) VALUES (?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET data = excluded.data, at = excluded.at, del_after = excluded.del_after",
      id, data, Date.now(), Date.now() + 60 * DAY);        // gone 30 days after the decision, 60 at most
    this.hub.sql.exec("UPDATE redits SET pic = 1 WHERE id = ?", id);
    this.bump();
    return json({ ok: true });
  }
  dropShot(id) { this.hub.sql.exec("DELETE FROM rshots WHERE id = ?", id); this.hub.sql.exec("UPDATE redits SET pic = 0 WHERE id = ?", id); }

  // ------------------------------------------------------------------ the owner
  view(r) {
    let n = [], was = null, items = [];
    try { n = JSON.parse(r.n); was = r.was ? JSON.parse(r.was) : null; items = JSON.parse(r.items || "[]"); } catch (e) { /* shown without */ }
    const stops = (a) => (a ? a.filter((x, j) => j % 3 === 2 && x === 0).length : 0);
    return { id: r.id, w: r.w, key: r.key, i: r.i, n, was, item: r.item, items, name: r.name, zone: r.zone, area: r.area, ui: r.ui,
      len: r.len, waslen: r.waslen, stops: stops(n), wasstops: stops(was), t: r.t, v: r.v, status: r.status, x: r.x || "", recv: r.recv, decided: r.decided, pic: !!r.pic };
  }
  ownerList(url) {
    if (Date.now() - (this.swept || 0) > 3600000) {
      this.swept = Date.now();
      this.hub.sql.exec("DELETE FROM rshots WHERE del_after < ?", Date.now());
      // what no one needs any more: replaced / taken back / refused ones 60 days after (approved ones stay: the checkup's list)
      const old = this.hub.rows("SELECT id FROM redits WHERE status IN ('replaced', 'gone', 'refused') AND decided < ? LIMIT 500", Date.now() - 60 * DAY);
      for (const r of old) { this.hub.sql.exec("DELETE FROM redits WHERE id = ?", r.id); this.hub.sql.exec("DELETE FROM rshots WHERE id = ?", r.id); }
    }
    const v = String(this.ver());
    if (url.searchParams.get("v") === v) return json({ same: true, v });
    if (!this.cache || this.cache.v !== v) {
      const list = this.hub.rows("SELECT * FROM redits WHERE status = 'wait' ORDER BY recv").map((r) => this.view(r));
      const recent = this.hub.rows("SELECT * FROM redits WHERE status IN ('ok', 'refused') AND decided > ? ORDER BY decided DESC LIMIT 50", Date.now() - 30 * DAY).map((r) => this.view(r));
      this.cache = { v, value: { v, list, recent } };
    }
    return json(this.cache.value);
  }
  decide(b) {
    const id = String(b.id || "");
    const r = RID.test(id) && this.hub.one("SELECT status FROM redits WHERE id = ?", id);
    if (!r) return json({ error: "no such route" }, 404);
    if (r.status !== "wait") return json({ error: "That route isn't waiting any more (" + r.status + ")." }, 409);
    const ok = b.ok === true, now = Date.now();
    this.hub.sql.exec("UPDATE redits SET status = ?, x = ?, decided = ? WHERE id = ?", ok ? "ok" : "refused", ok ? null : line(b.x, 200), now, id);
    this.hub.sql.exec("UPDATE rshots SET del_after = ? WHERE id = ?", now + 30 * DAY, id);
    this.bump();
    return json({ ok: true });
  }

  // ------------------------------------------------------------------ for the checkup (forever-db comb.yml)
  exportRoutes(request) {
    const auth = (request.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
    const key = this.hub.env.EXPORT_KEY;
    if (!key || auth.length !== key.length || !timingSafe(auth, key)) return json({ error: "forbidden" }, 403);
    const rows = this.hub.rows("SELECT key, i, n, t, decided FROM redits WHERE status = 'ok' ORDER BY decided");
    return json({ routes: rows.map((r) => { let n = []; try { n = JSON.parse(r.n); } catch (e) { n = []; } return { key: r.key, i: r.i, n, t: r.t, at: Math.floor(r.decided / 1000) }; }) });
  }
}
function timingSafe(a, b) { let d = 0; for (let k = 0; k < a.length; k++) d |= a.charCodeAt(k) ^ b.charCodeAt(k); return d === 0; }
