// ForeverDB Sync server (Cloudflare Worker + one SQLite Durable Object).
//
//   POST /v1/upload        a DBCollectorData block from the sync app            (X-Install)
//   GET  /v1/me            your own totals and recent uploads                    (X-Install)
//   POST /v1/nick          choose the name shown in chat and on the board        (X-Install)
//   GET  /v1/stats         all-users totals, per table, per day, top contributors, recent uploads
//   GET  /v1/chat          WebSocket: the chatroom                               (?install=)
//   GET  /v1/export        list of uploads / one upload's text - for the build   (Bearer EXPORT_KEY)
//   POST /v1/mod           remove a chat message, mute / unmute a user           (Bearer MOD_KEY)
//   /v1/bugs, /v1/owner/*  bug reports from the game and the owner's ticket inbox (bugs.js)
//   /v1/inbox, /v1/dm, /v1/bugs/thread|reply|file|thanks|seen  ticket conversations, messages, the bell (talk.js)
//   /v1/dev/*, /v1/admin/* dev portal and the owner's admin tool (dev.js)
//   /v1/routes/*, /v1/owner/routes|route|rshot, /v1/export/routes  farming routes changed by testers (routes.js)
//
// A user is the SHA-256 of the random "install key" the app makes on first start: no account, no e-mail,
// no character names. Uploaded files are named by that hash, never by anything the client sends.
import { DurableObject } from "cloudflare:workers";
import { Dev, CORS } from "./dev.js";
import { Bugs } from "./bugs.js";
import { Collectors } from "./collectors.js";
import { Talk } from "./talk.js";
import { Testing } from "./testing.js";
import { Routes } from "./routes.js";

// the body as text, or null once it passes max bytes (read piece by piece, so a body sent without a
// content-length can't be bigger than max in memory either; audit 2026-12-13)
async function readCapped(request, max) {
  if (!request.body) return "";
  const reader = request.body.getReader();
  const dec = new TextDecoder();
  const parts = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > max) { try { await reader.cancel(); } catch (e) { /* closed */ } return null; }
    parts.push(dec.decode(value, { stream: true }));     // text as it comes: the bytes aren't kept (memory)
  }
  parts.push(dec.decode());
  return parts.join("");
}
const MAX_UPLOAD = 32 * 1024 * 1024;      // bytes per upload (auction house scans make batches big)
const NEW_BATCHES_PER_DAY = 200;     // new (collector id, batch) pairs one user may start in 24 h
const CHUNK = 900 * 1024;                  // a SQLite row may hold 2 MB
const RESEND_MS = 5 * 60000;            // a fresh copy of the same batch at most every 5 minutes (each /reload saves one)
const CHAT_KEEP = 500;
const CHAT_GAP_MS = 1500;
const TABLES = ["loot", "skinl", "gold", "vend", "svc", "qst", "npc", "obj", "item", "sp", "de", "ftime", "ah", "ahsold", "drun", "kxp", "gift", "relay"];

const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json" } });
const fail = (status, error) => json({ error }, status);

async function sha(text) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
function safeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let x = 0;
  for (let i = 0; i < a.length; i++) x |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return x === 0;
}
const cleanNick = (s) => String(s || "").replace(/[^\p{L}\p{N} _\-]/gu, "").replace(/\s+/g, " ").trim().slice(0, 16);
const cleanText = (s) => String(s || "").replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim().slice(0, 300);

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/" || url.pathname === "/v1") return json({ name: "ForeverDB Sync", ok: true });
    if (!url.pathname.startsWith("/v1/")) return fail(404, "not found");
    if (request.method === "OPTIONS" && url.pathname.startsWith("/v1/admin/")) return new Response(null, { status: 204, headers: CORS });
    return env.HUB.get(env.HUB.idFromName("main")).fetch(request);
  },
};

export class Hub extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.lastChat = new Map();
    this.sql.exec(`
      CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, nick TEXT, created INTEGER, muted INTEGER DEFAULT 0);
      CREATE TABLE IF NOT EXISTS uploads (
        user TEXT, cid TEXT, epoch INTEGER, saved INTEGER, entries INTEGER, counts TEXT, bytes INTEGER, at INTEGER,
        PRIMARY KEY (user, cid, epoch));
      CREATE TABLE IF NOT EXISTS blobs (user TEXT, cid TEXT, epoch INTEGER, seq INTEGER, chunk TEXT, PRIMARY KEY (user, cid, epoch, seq));
      CREATE TABLE IF NOT EXISTS syncs (user TEXT, at INTEGER, entries INTEGER);
      CREATE INDEX IF NOT EXISTS syncs_at ON syncs (at);
      CREATE TABLE IF NOT EXISTS chat (id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT, nick TEXT, text TEXT, at INTEGER);
      -- one player's rows without reading everyone's (the free plan allows 5 million rows read a day - 2026-12-12 it ran out)
      CREATE INDEX IF NOT EXISTS syncs_user ON syncs (user, at);
      CREATE INDEX IF NOT EXISTS chat_user ON chat (user);
      -- running totals, kept up to date by upload(): stats / ranks / the Collectors page read these small tables
      -- instead of adding up every upload and sync again each time
      CREATE TABLE IF NOT EXISTS sum_days (day INTEGER PRIMARY KEY, entries INTEGER DEFAULT 0, syncs INTEGER DEFAULT 0);
      CREATE TABLE IF NOT EXISTS sum_tables (t TEXT PRIMARY KEY, n INTEGER DEFAULT 0);
      CREATE TABLE IF NOT EXISTS sum_users (user TEXT PRIMARY KEY, entries INTEGER DEFAULT 0, batches INTEGER DEFAULT 0, syncs INTEGER DEFAULT 0, last_sync INTEGER);
      CREATE INDEX IF NOT EXISTS sum_users_entries ON sum_users (entries);
      CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
    `);
    this.cache = new Map();       // answers about everyone, worked out at most once a minute (shared by every app)
    this.reads = 0;               // rows read by this request (x-rows-read header)
    const m = this.sql.exec("SELECT v FROM meta WHERE k = 'sums'").toArray()[0];
    if (!m || m.v !== "1") this.rebuildSums();
    // syncs.fresh = 1 for a new batch, 0 for a fresh copy of one already sent - only new batches count toward the daily cap
    try { this.sql.exec("ALTER TABLE syncs ADD COLUMN fresh INTEGER DEFAULT 0"); } catch (e) { /* already there */ }
    this.env = env;
    this.dev = new Dev(this);
    this.bugs = new Bugs(this);
    this.collectors = new Collectors(this);
    this.talk = new Talk(this);
    this.testing = new Testing(this);
    this.routes = new Routes(this);
  }

  rows(q, ...args) { const c = this.sql.exec(q, ...args); const out = c.toArray(); this.reads += c.rowsRead || 0; return out; }
  // the same answer for everyone for a minute: worked out once, not once per app
  cached(key, ms, fn) {
    const hit = this.cache.get(key);
    if (hit && Date.now() - hit.at < ms) return hit.value;
    const value = fn();
    this.cache.set(key, { at: Date.now(), value });
    return value;
  }
  one(q, ...args) { return this.rows(q, ...args)[0] || null; }

  async user(request, url) {
    const key = request.headers.get("x-install") || (url && url.searchParams.get("install")) || "";
    if (!/^[0-9a-f]{32,64}$/.test(key)) return null;
    const id = (await sha("fdb-sync:" + key)).slice(0, 20);
    let u = this.one("SELECT * FROM users WHERE id = ?", id);
    if (!u) {
      const nick = "Collector-" + id.slice(0, 4);
      this.sql.exec("INSERT INTO users (id, nick, created) VALUES (?, ?, ?)", id, nick, Date.now());
      u = { id, nick, created: Date.now(), muted: 0 };
    }
    return u;
  }

  async fetch(request) {
    this.reads = 0;
    const res = await this.route(request);
    try { res.headers.set("x-rows-read", String(this.reads)); } catch (e) { /* websocket / immutable */ }
    return res;
  }
  async route(request) {
    const url = new URL(request.url);
    const path = url.pathname.slice(4);
    try {
      if (path === "stats" && request.method === "GET") return json(this.cached("stats", 60000, () => this.stats()));
      if (path === "export" && request.method === "GET") return this.exportData(request, url);
      if (path === "export/routes" && request.method === "GET") return this.routes.exportRoutes(request);
      if (path === "mod" && request.method === "POST") return this.mod(request);
      if (path.startsWith("admin/owners")) return this.bugs.admin(path, request, CORS);
      if (path.startsWith("admin/")) return this.dev.admin(path, request);
      const u = await this.user(request, url);
      if (!u) return fail(401, "missing or bad install key");
      if (path === "chat") return this.chat(request, u);
      if (path === "me" && request.method === "GET") return json(this.me(u));
      if (path === "nick" && request.method === "POST") return this.nick(request, u);
      if (path === "upload" && request.method === "POST") return this.upload(request, url, u);
      if (path.startsWith("dev/")) return this.dev.handle(path, request, url, u);
      if (path === "presence" || path === "owner/collectors" || path === "owner/collector") return this.collectors.handle(path, request, url, u);
      if (path.startsWith("routes/") || path === "owner/routes" || path === "owner/route" || path === "owner/rshot") return this.routes.handle(path, request, url, u);
      if (path.startsWith("testing/") || path === "owner/tests" || path === "owner/test" || path === "owner/void" || path === "owner/approve" || path === "owner/tshot") return this.testing.handle(path, request, url, u);
      if (Talk.ROUTES.has(path)) return this.talk.handle(path, request, url, u);
      if (path === "bugs" || path.startsWith("bugs/") || path.startsWith("owner/")) return this.bugs.handle(path, request, url, u);
      return fail(404, "not found");
    } catch (e) {
      return fail(500, String((e && e.message) || e));
    }
  }

  // ------------------------------------------------------------------ uploads
  async upload(request, url, u) {
    const cid = url.searchParams.get("id") || "";
    const epoch = Number(url.searchParams.get("epoch"));
    const saved = Number(url.searchParams.get("saved")) || 0;
    if (!/^[0-9a-z]{12}$/.test(cid) || !Number.isInteger(epoch) || epoch < 1 || epoch > 100000) return fail(400, "bad id or batch number");
    const before = this.one("SELECT entries, saved, at, counts FROM uploads WHERE user = ? AND cid = ? AND epoch = ?", u.id, cid, epoch);
    if (before && before.saved === saved) return json({ ok: true, same: true, entries: before.entries });
    if (before) {
      // every /reload or logout saves a new copy of the same batch: take one every few minutes, not every one
      const wait = RESEND_MS - (Date.now() - (before.at || 0));
      if (wait > 0) return json({ ok: true, later: true, retryIn: Math.ceil(wait / 1000) });
    }
    // no daily cap on entries (user, 2026-12-12): a player only ever sends what's new. But a body is checked for size
    // before it is read, and one user can't start more than NEW_BATCHES_PER_DAY new batches a day (audit 2026-12-13:
    // a huge body ran the server out of memory; endless new batches would fill its storage)
    const declared = Number(request.headers.get("content-length") || 0);
    if (declared > MAX_UPLOAD) return fail(413, "too large");
    if (!before) {
      const fresh = this.one("SELECT COUNT(*) AS n FROM uploads WHERE user = ? AND at > ?", u.id, Date.now() - 86400000);
      if (fresh && fresh.n >= NEW_BATCHES_PER_DAY) return fail(429, "too many new batches today");
    }
    const body = await readCapped(request, MAX_UPLOAD);     // also a chunked body (no content-length)
    if (body === null || body.length > MAX_UPLOAD) return fail(413, "too large");
    if (!/^DBCollectorData\s*=\s*\{/.test(body) || !/\}\s*$/.test(body)) return fail(400, "not a DBCollectorData block");
    // one block only: anything else at the top level (CommandCenterCollect = {...}) is refused
    if (/^(?!DBCollectorData\b)[A-Za-z_][A-Za-z0-9_]*\s*=/m.test(body)) return fail(400, "only a DBCollectorData block");
    let counts = {};
    try { counts = JSON.parse(request.headers.get("x-counts") || "{}"); } catch (e) { counts = {}; }
    const kept = {};
    let entries = 0;
    for (const t of TABLES) {
      const n = Math.max(0, Math.min(1000000, Math.floor(Number(counts[t]) || 0)));
      if (n) { kept[t] = n; entries += n; }
    }
    this.ctx.storage.transactionSync(() => {
      this.sql.exec("DELETE FROM blobs WHERE user = ? AND cid = ? AND epoch = ?", u.id, cid, epoch);
      for (let i = 0, seq = 0; i < body.length; i += CHUNK, seq++) {
        this.sql.exec("INSERT INTO blobs (user, cid, epoch, seq, chunk) VALUES (?, ?, ?, ?, ?)", u.id, cid, epoch, seq, body.slice(i, i + CHUNK));
      }
      this.sql.exec(`INSERT INTO uploads (user, cid, epoch, saved, entries, counts, bytes, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (user, cid, epoch) DO UPDATE SET saved = excluded.saved, entries = excluded.entries, counts = excluded.counts,
        bytes = excluded.bytes, at = excluded.at`, u.id, cid, epoch, saved, entries, JSON.stringify(kept), body.length, Date.now());
      // a sync counts what is new since the last copy of the same batch
      const now = Date.now(), added = Math.max(0, entries - (before ? before.entries : 0));
      this.sql.exec("INSERT INTO syncs (user, at, entries, fresh) VALUES (?, ?, ?, ?)", u.id, now, added, before ? 0 : 1);
      // running totals
      let old = {};
      try { old = JSON.parse((before && before.counts) || "{}"); } catch (e) { old = {}; }
      for (const t of new Set([...Object.keys(kept), ...Object.keys(old)])) {
        const d = (kept[t] || 0) - (old[t] || 0);
        if (d) this.sql.exec("INSERT INTO sum_tables (t, n) VALUES (?, ?) ON CONFLICT (t) DO UPDATE SET n = n + excluded.n", t, d);
      }
      this.sql.exec(`INSERT INTO sum_days (day, entries, syncs) VALUES (?, ?, 1)
        ON CONFLICT (day) DO UPDATE SET entries = entries + excluded.entries, syncs = syncs + 1`, Math.floor(now / 86400000), added);
      this.sql.exec(`INSERT INTO sum_users (user, entries, batches, syncs, last_sync) VALUES (?, ?, ?, 1, ?)
        ON CONFLICT (user) DO UPDATE SET entries = entries + excluded.entries, batches = batches + excluded.batches, syncs = syncs + 1, last_sync = excluded.last_sync`,
        u.id, entries - (before ? before.entries : 0), before ? 0 : 1, now);
    });
    this.broadcast({ type: "upload", nick: u.nick, entries: Math.max(0, entries - (before ? before.entries : 0)), at: Date.now() });
    return json({ ok: true, entries });
  }

  // the running totals from scratch (once, and after uploads are deleted)
  rebuildSums() {
    this.ctx.storage.transactionSync(() => {
      for (const t of ["sum_days", "sum_tables", "sum_users"]) this.sql.exec(`DELETE FROM ${t}`);
      this.sql.exec(`INSERT INTO sum_days (day, entries, syncs) SELECT CAST(at / 86400000 AS INTEGER), COALESCE(SUM(entries), 0), COUNT(*) FROM syncs GROUP BY 1`);
      const all = this.totals("", "full");
      for (const [t, n] of Object.entries(all.perTable)) this.sql.exec("INSERT INTO sum_tables (t, n) VALUES (?, ?)", t, n);
      this.sql.exec(`INSERT INTO sum_users (user, entries, batches) SELECT user, COALESCE(SUM(entries), 0), COUNT(*) FROM uploads GROUP BY user`);
      for (const r of this.sql.exec("SELECT user, COUNT(*) AS n, MAX(at) AS last FROM syncs GROUP BY user").toArray()) {
        this.sql.exec(`INSERT INTO sum_users (user, syncs, last_sync) VALUES (?, ?, ?) ON CONFLICT (user) DO UPDATE SET syncs = excluded.syncs, last_sync = excluded.last_sync`, r.user, r.n, r.last);
      }
      this.sql.exec("INSERT INTO meta (k, v) VALUES ('sums', '1') ON CONFLICT (k) DO UPDATE SET v = '1'");
    });
    this.cache.clear();
  }
  totals(where = "", ...args) {
    if (!where && args[0] !== "full") {
      // everyone: from the running totals
      const perTable = {};
      let entries = 0;
      for (const r of this.rows("SELECT t, n FROM sum_tables")) if (r.n) { perTable[r.t] = r.n; entries += r.n; }
      return { entries, perTable };
    }
    if (args[0] === "full") args = [];
    const perTable = {};
    let entries = 0;
    for (const r of this.rows("SELECT counts FROM uploads " + where, ...args)) {
      let c = {};
      try { c = JSON.parse(r.counts || "{}"); } catch (e) { c = {}; }
      for (const [t, n] of Object.entries(c)) { perTable[t] = (perTable[t] || 0) + n; entries += n; }
    }
    return { entries, perTable };
  }
  perDay(where, ...args) {
    const since = Date.now() - 30 * 86400000;
    return this.rows(`SELECT CAST(at / 86400000 AS INTEGER) AS day, SUM(entries) AS entries, COUNT(*) AS syncs FROM syncs
      WHERE at > ? ${where} GROUP BY day ORDER BY day`, since, ...args);
  }
  // everyone's totals + each player's total (for the rank), once a minute
  everyone() {
    return this.cached("everyone", 60000, () => ({ all: this.totals() }));
  }
  me(u) {
    const mine = this.totals("WHERE user = ?", u.id);
    const all = this.everyone().all;
    const ahead = this.one("SELECT COUNT(*) AS n FROM sum_users WHERE entries > ?", mine.entries).n;
    const su = this.one("SELECT syncs FROM sum_users WHERE user = ?", u.id);
    return {
      id: u.id, nick: u.nick, muted: !!u.muted, since: u.created,
      syncs: su ? su.syncs : 0,
      entries: mine.entries, perTable: mine.perTable,
      share: all.entries ? mine.entries / all.entries : 0,
      rank: mine.entries ? ahead + 1 : null,
      days: this.perDay("AND user = ?", u.id),
      recent: this.rows("SELECT at, entries FROM syncs WHERE user = ? ORDER BY at DESC LIMIT 20", u.id),
    };
  }
  stats() {
    const all = this.totals();
    return {
      users: this.one("SELECT COUNT(*) AS n FROM sum_users WHERE batches > 0").n,
      syncs: this.one("SELECT COALESCE(SUM(syncs), 0) AS n FROM sum_days").n,
      entries: all.entries, perTable: all.perTable,
      days: this.rows("SELECT day, entries, syncs FROM sum_days WHERE day > ? ORDER BY day", Math.floor((Date.now() - 30 * 86400000) / 86400000)),
      top: this.rows(`SELECT u.nick AS nick, s.entries AS entries, s.batches AS batches FROM sum_users s JOIN users u ON u.id = s.user
        WHERE s.batches > 0 ORDER BY s.entries DESC LIMIT 10`),
      recent: this.rows(`SELECT u.nick AS nick, s.entries AS entries, s.at AS at FROM syncs s JOIN users u ON u.id = s.user ORDER BY s.at DESC LIMIT 12`),
      // no "online" count in public answers (user, 2026-12-12: privacy) - the owner's stats page has it
    };
  }
  async nick(request, u) {
    const nick = cleanNick((await request.json().catch(() => ({}))).nick);
    if (nick.length < 3) return fail(400, "a name needs 3 to 16 letters or numbers");
    if (this.one("SELECT id FROM users WHERE lower(nick) = lower(?) AND id <> ?", nick, u.id)) return fail(409, "that name is taken");
    this.sql.exec("UPDATE users SET nick = ? WHERE id = ?", nick, u.id);
    return json({ ok: true, nick });
  }

  // ------------------------------------------------------------------ for forever-db's build
  exportData(request, url) {
    const auth = (request.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
    if (!this.env.EXPORT_KEY || !safeEqual(auth, this.env.EXPORT_KEY)) return fail(403, "forbidden");
    const user = url.searchParams.get("user");
    if (!user) {
      const since = Number(url.searchParams.get("since")) || 0;
      return json({ uploads: this.rows("SELECT user, cid, epoch, saved, entries, bytes, at FROM uploads WHERE at > ? ORDER BY at", since) });
    }
    const chunks = this.rows("SELECT chunk FROM blobs WHERE user = ? AND cid = ? AND epoch = ? ORDER BY seq", user,
      url.searchParams.get("id") || "", Number(url.searchParams.get("epoch")) || 0);
    if (!chunks.length) return fail(404, "not found");
    return new Response(chunks.map((c) => c.chunk).join(""), { headers: { "content-type": "text/plain; charset=utf-8" } });
  }

  // ------------------------------------------------------------------ chatroom
  chat(request, u) {
    if (request.headers.get("upgrade") !== "websocket") return fail(426, "websocket only");
    const pair = new WebSocketPair();
    this.ctx.acceptWebSocket(pair[1]);
    pair[1].serializeAttachment({ id: u.id });
    const history = this.rows("SELECT id, nick, text, at FROM chat ORDER BY id DESC LIMIT 60").reverse();
    pair[1].send(JSON.stringify({ type: "hello", you: u.nick, history }));
    return new Response(null, { status: 101, webSocket: pair[0] });
  }
  broadcast(msg) {
    const text = JSON.stringify(msg);
    for (const ws of this.ctx.getWebSockets()) { try { ws.send(text); } catch (e) { /* closing */ } }
  }
  async webSocketMessage(ws, raw) {
    if (typeof raw !== "string" || raw.length > 2000) return;
    let msg;
    try { msg = JSON.parse(raw); } catch (e) { return; }
    if (msg.type === "ping") { ws.send('{"type":"pong"}'); return; }
    if (msg.type !== "say") return;
    const att = ws.deserializeAttachment() || {};
    const u = this.one("SELECT * FROM users WHERE id = ?", att.id || "");
    if (!u) return;
    if (u.muted) { ws.send(JSON.stringify({ type: "notice", text: "You can't post in the chat right now." })); return; }
    const now = Date.now();
    if (now - (this.lastChat.get(u.id) || 0) < CHAT_GAP_MS) { ws.send(JSON.stringify({ type: "notice", text: "Slow down a little." })); return; }
    const text = cleanText(msg.text);
    if (!text) return;
    this.lastChat.set(u.id, now);
    this.sql.exec("INSERT INTO chat (user, nick, text, at) VALUES (?, ?, ?, ?)", u.id, u.nick, text, now);
    const id = this.one("SELECT last_insert_rowid() AS id").id;
    this.sql.exec("DELETE FROM chat WHERE id <= ?", id - CHAT_KEEP);
    this.broadcast({ type: "msg", id, nick: u.nick, text, at: now });
  }
  webSocketClose() { /* nobody is told who comes and goes (privacy) */ }
  webSocketError() { /* the close handler does the rest */ }

  async mod(request) {
    const auth = (request.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
    if (!this.env.MOD_KEY || !safeEqual(auth, this.env.MOD_KEY)) return fail(403, "forbidden");
    const b = await request.json().catch(() => ({}));
    if (b.remove) {
      const m = this.one("SELECT user FROM chat WHERE id = ?", Number(b.remove));
      this.sql.exec("DELETE FROM chat WHERE id = ?", Number(b.remove));
      this.broadcast({ type: "removed", id: Number(b.remove) });
      if (b.mute && m) this.sql.exec("UPDATE users SET muted = 1 WHERE id = ?", m.user);
    }
    if (b.muteNick) this.sql.exec("UPDATE users SET muted = 1 WHERE lower(nick) = lower(?)", String(b.muteNick));
    if (b.unmuteNick) this.sql.exec("UPDATE users SET muted = 0 WHERE lower(nick) = lower(?)", String(b.unmuteNick));
    if (b.dropUploadsOfNick) {
      const u = this.one("SELECT id FROM users WHERE lower(nick) = lower(?)", String(b.dropUploadsOfNick));
      if (u) { for (const t of ["uploads", "blobs", "syncs"]) this.sql.exec(`DELETE FROM ${t} WHERE user = ?`, u.id); this.rebuildSums(); }
    }
    return json({ ok: true });
  }
}
