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
//   /v1/dev/*, /v1/admin/* dev portal and the owner's admin tool (dev.js)
//
// A user is the SHA-256 of the random "install key" the app makes on first start: no account, no e-mail,
// no character names. Uploaded files are named by that hash, never by anything the client sends.
import { DurableObject } from "cloudflare:workers";
import { Dev, CORS } from "./dev.js";
import { Bugs } from "./bugs.js";
import { Collectors } from "./collectors.js";

const MAX_UPLOAD = 32 * 1024 * 1024;      // bytes per upload (auction house scans make batches big)
const CHUNK = 900 * 1024;                  // a SQLite row may hold 2 MB
const RESEND_MS = 5 * 60000;            // a fresh copy of the same batch at most every 5 minutes (each /reload saves one)
const CHAT_KEEP = 500;
const CHAT_GAP_MS = 1500;
const TABLES = ["loot", "skinl", "gold", "vend", "svc", "qst", "npc", "obj", "item", "sp", "de", "ftime", "ah", "ahsold", "drun", "kxp", "relay"];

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
    `);
    // syncs.fresh = 1 for a new batch, 0 for a fresh copy of one already sent - only new batches count toward the daily cap
    try { this.sql.exec("ALTER TABLE syncs ADD COLUMN fresh INTEGER DEFAULT 0"); } catch (e) { /* already there */ }
    this.env = env;
    this.dev = new Dev(this);
    this.bugs = new Bugs(this);
    this.collectors = new Collectors(this);
  }

  rows(q, ...args) { return this.sql.exec(q, ...args).toArray(); }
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
    const url = new URL(request.url);
    const path = url.pathname.slice(4);
    try {
      if (path === "stats" && request.method === "GET") return json(this.stats());
      if (path === "export" && request.method === "GET") return this.exportData(request, url);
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
    const before = this.one("SELECT entries, saved, at FROM uploads WHERE user = ? AND cid = ? AND epoch = ?", u.id, cid, epoch);
    if (before && before.saved === saved) return json({ ok: true, same: true, entries: before.entries });
    if (before) {
      // every /reload or logout saves a new copy of the same batch: take one every few minutes, not every one
      const wait = RESEND_MS - (Date.now() - (before.at || 0));
      if (wait > 0) return json({ ok: true, later: true, retryIn: Math.ceil(wait / 1000) });
    }
    // no daily cap (user, 2026-12-12): a player only ever sends what's new
    const body = await request.text();
    if (body.length > MAX_UPLOAD) return fail(413, "too large");
    if (!/^DBCollectorData\s*=\s*\{/.test(body) || !/\}\s*$/.test(body)) return fail(400, "not a DBCollectorData block");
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
      this.sql.exec("INSERT INTO syncs (user, at, entries, fresh) VALUES (?, ?, ?, ?)", u.id, Date.now(), Math.max(0, entries - (before ? before.entries : 0)), before ? 0 : 1);
    });
    this.broadcast({ type: "upload", nick: u.nick, entries: Math.max(0, entries - (before ? before.entries : 0)), at: Date.now() });
    return json({ ok: true, entries });
  }

  totals(where = "", ...args) {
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
  me(u) {
    const mine = this.totals("WHERE user = ?", u.id);
    const all = this.totals();
    const ahead = this.one(`SELECT COUNT(*) AS n FROM (SELECT user, SUM(entries) AS e FROM uploads GROUP BY user) WHERE e > ?`, mine.entries).n;
    return {
      id: u.id, nick: u.nick, muted: !!u.muted, since: u.created,
      syncs: this.one("SELECT COUNT(*) AS n FROM syncs WHERE user = ?", u.id).n,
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
      users: this.one("SELECT COUNT(DISTINCT user) AS n FROM uploads").n,
      syncs: this.one("SELECT COUNT(*) AS n FROM syncs").n,
      entries: all.entries, perTable: all.perTable,
      days: this.perDay(""),
      top: this.rows(`SELECT u.nick AS nick, SUM(p.entries) AS entries, COUNT(*) AS batches FROM uploads p JOIN users u ON u.id = p.user
        GROUP BY p.user ORDER BY entries DESC LIMIT 10`),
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
      if (u) for (const t of ["uploads", "blobs", "syncs"]) this.sql.exec(`DELETE FROM ${t} WHERE user = ?`, u.id);
    }
    return json({ ok: true });
  }
}
