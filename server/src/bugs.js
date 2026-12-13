// Bug reports from the game (ForeverDB_Collector's /bug, sent by the sync app) and the owner's ticket inbox.
//
// Anyone with the sync app can send a report; only the owner reads them. The owner unlocks his own app install
// once with the admin key (the same key as the dev admin tool): the server marks that install (users.owner), so
// the app never keeps the key. Removing the owner role: POST /v1/admin/owners/clear with the admin key.
//
//   POST /v1/bugs                 { rid, at, addon, addonTitle, title, text, sev, ctx, shots: [{ name, data }] }   (X-Install)
//   GET  /v1/bugs/mine            your reports, their status and the developer's reply                         (X-Install)
//   POST /v1/owner/login          { key }   unlocks this install as the owner                                  (X-Install)
//   GET  /v1/owner/me             { owner }                                                                    (X-Install)
//   POST /v1/owner/logout         locks this install again                                                     (X-Install, owner)
//   GET  /v1/owner/bugs           ?since=<ticket>&status=  list (newest first) + counts per status            (X-Install, owner)
//   GET  /v1/owner/bug            ?id=<ticket>   everything about one ticket                                  (X-Install, owner)
//   GET  /v1/owner/shot           ?id=<ticket>&n=<1..3>   a screenshot (JPEG)                                 (X-Install, owner)
//   POST /v1/owner/bug            { id, status, note, reply, addon }   change a ticket                        (X-Install, owner)
//   POST /v1/owner/seen           { upTo }   tickets up to this number have been seen (for the badge)        (X-Install, owner)
//   GET  /v1/admin/owners, POST /v1/admin/owners/clear                                                       (Bearer ADMIN_KEY / MOD_KEY)
import { checkAdminKey } from "./guard.js";

const STATUSES = ["new", "looking", "fixing", "fixed", "wontfix", "duplicate", "need-info"];
const REPORTS_PER_DAY = 10;
const REPORTS_NEW = 3;                  // installs in their first week (user, 2026-12-13)
const REPORTS_ALL = 300;                // a day, everyone together (user, 2026-12-13)
const REPORTS_NEW_ALL = 150;            // ... of which first-week installs together use at most 150 (user, 2026-12-13)
const MAX_SHOTS = 3;
const MAX_SHOT = 1600 * 1024;           // base64 characters per screenshot (the app keeps them near 1 MB)
const MAX_CTX = 64 * 1024;

const json = (data, status = 200, extra = {}) =>
  new Response(JSON.stringify(data), { status, headers: Object.assign({ "content-type": "application/json" }, extra) });
const line = (s, n) => String(s == null ? "" : s).replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim().slice(0, n);
const block = (s, n) => String(s == null ? "" : s).replace(/\r\n?|[\u0085\u2028\u2029]/g, "\n").replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim().slice(0, n);
const word = (s, n) => String(s == null ? "" : s).replace(/[^A-Za-z0-9_.\- ]/g, "").slice(0, n);

export class Bugs {
  constructor(hub) {
    this.hub = hub;
    hub.sql.exec(`
      CREATE TABLE IF NOT EXISTS bugs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT, rid TEXT, nick TEXT, at INTEGER, created INTEGER, updated INTEGER,
        addon TEXT, addon_title TEXT, title TEXT, body TEXT, sev INTEGER, ctx TEXT, shots INTEGER DEFAULT 0, shot_names TEXT,
        status TEXT DEFAULT 'new', note TEXT DEFAULT '', reply TEXT DEFAULT '', guess TEXT DEFAULT '');
      CREATE UNIQUE INDEX IF NOT EXISTS bugs_rid ON bugs (user, rid);
      CREATE TABLE IF NOT EXISTS bugshots (bug INTEGER, n INTEGER, data TEXT, PRIMARY KEY (bug, n));
      CREATE INDEX IF NOT EXISTS bugs_user ON bugs (user, created);
      CREATE INDEX IF NOT EXISTS bugs_created ON bugs (created);
    `);
    // report screenshots count toward the attachment caps and go 30 days after the ticket closes (audit 2026-12-13 #1)
    try { hub.sql.exec("ALTER TABLE bugshots ADD COLUMN size INTEGER"); } catch (e) { /* already there */ }
    try { hub.sql.exec("ALTER TABLE bugs ADD COLUMN shots_gone INTEGER DEFAULT 0"); } catch (e) { /* already there */ }
    hub.sql.exec("UPDATE bugshots SET size = length(data) * 3 / 4 WHERE size IS NULL");
    // the sizes are summed often: from this index, never from the 1 MB rows themselves (review R-1 F3)
    hub.sql.exec("CREATE INDEX IF NOT EXISTS bugshots_size ON bugshots (bug, size)");
    try { hub.sql.exec("ALTER TABLE users ADD COLUMN owner INTEGER DEFAULT 0"); } catch (e) { /* already there */ }
    // a report from a tester / the owner (no limits, user 2026-12-13): marked when it comes in, so it never counts toward
    // players' shared limits - not even after the tester is removed or the owner logs out (review tester-limits L1)
    try { hub.sql.exec("ALTER TABLE bugs ADD COLUMN free INTEGER DEFAULT 0"); } catch (e) { /* already there */ }
    hub.sql.exec("CREATE INDEX IF NOT EXISTS bugs_created_free ON bugs (created, free)");
    try { hub.sql.exec("ALTER TABLE users ADD COLUMN bugseen INTEGER DEFAULT 0"); } catch (e) { /* already there */ }
  }
  // the report's context, made to fit 64 KB by shortening it, never by cutting the JSON (audit #7)
  static fitCtx(raw) {
    const arr = (x) => (Array.isArray(x) ? x : x && typeof x === "object" ? Object.values(x) : []);
    const ctx = raw && typeof raw === "object" && !Array.isArray(raw) ? Object.assign({}, raw) : {};
    if ("errors" in ctx) ctx.errors = arr(ctx.errors).filter((e) => e && typeof e === "object");
    if ("addons" in ctx) ctx.addons = arr(ctx.addons);
    let text = JSON.stringify(ctx);
    if (text.length <= MAX_CTX) return { ctx, text };
    const steps = [
      () => { if (ctx.addons) ctx.addons = ctx.addons.slice(0, 80).map((a) => (typeof a === "string" ? a.slice(0, 80) : a)); },
      () => { if (ctx.errors) ctx.errors = ctx.errors.slice(0, 8).map((e) => Object.assign({}, e, { m: String(e.m || "").slice(0, 1500), s: String(e.s || "").slice(0, 3000) })); },
      () => { if (ctx.errors) ctx.errors = ctx.errors.slice(0, 5).map((e) => Object.assign({}, e, { m: String(e.m || "").slice(0, 500), s: String(e.s || "").slice(0, 800) })); },
      () => { if (ctx.addons) ctx.addons = ctx.addons.slice(0, 40).map((a) => (typeof a === "string" ? a.slice(0, 60) : JSON.stringify(a).slice(0, 60))); },
      () => { for (const k of Object.keys(ctx)) if (typeof ctx[k] === "string") ctx[k] = ctx[k].slice(0, 200); },
      () => { if (ctx.errors) ctx.errors = ctx.errors.slice(0, 2); if (ctx.addons) ctx.addons = ctx.addons.slice(0, 20); },
    ];
    for (const step of steps) {
      step();
      text = JSON.stringify(ctx);
      if (text.length <= MAX_CTX) return { ctx, text };
    }
    const left = { cut: true, game: line(ctx.game, 60), zone: line(ctx.zone, 60) };       // still too big: the basics only
    return { ctx: left, text: JSON.stringify(left) };
  }

  // which addon the errors point at: the file an error happens in counts 3x, other addons in its stack 1x
  // (an older session's errors count half); no errors -> the addon the player picked
  static guess(addon, ctx) {
    const count = {};
    const folders = (t) => [...String(t || "").matchAll(/[Ii]nterface[\\/][Aa]dd[Oo]ns[\\/]([^\\/\s]+)[\\/]/g)].map((m) => m[1]).filter((f) => !/^Blizzard_/.test(f));
    for (const e of (ctx && Array.isArray(ctx.errors) ? ctx.errors : Object.values((ctx && ctx.errors) || {}))) {
      if (!e || typeof e !== "object" || e.old || e.vOld || e.off) continue;   // stale: an earlier session / updated since / addon now off
      const w = (Number(e.n) || 1) * (e.prev ? 0.5 : 1);
      const origin = folders(e.m)[0] || (e.a ? String(e.a) : "") || folders(e.s)[0];
      const all = new Set(folders(e.s));
      if (origin) { count[origin] = (count[origin] || 0) + 3 * w; all.delete(origin); }
      for (const f of all) count[f] = (count[f] || 0) + w;
    }
    const top = Object.entries(count).sort((a, b) => b[1] - a[1])[0];
    return top ? top[0] : addon || "";
  }

  // ------------------------------------------------------------------ players
  async submit(request, u) {
    const sql = this.hub.sql;
    const day = Date.now() - 86400000;
    let b;
    try { b = await request.json(); } catch (e) { return json({ error: "not a bug report" }, 400); }
    const rid = String(b.rid || "");
    if (!/^[0-9a-z]{12}$/.test(rid)) return json({ error: "bad report id" }, 400);
    const have = this.hub.one("SELECT id FROM bugs WHERE user = ? AND rid = ?", u.id, rid);
    if (have) return json({ ok: true, ticket: have.id, same: true });          // sent before: same ticket
    const isNew = Date.now() - (Number(u.created) || 0) < 7 * 86400000;
    // testers (signed in through the dev portal, still on the list) and the owner's install: no report limits at all
    // (user, 2026-12-13); their reports don't count toward the shared ones either, so tests never use up players' room.
    // (Screenshot space below still applies - it protects the server's storage.)
    const free = !!(u.owner || (this.hub.dev && this.hub.dev.devOf(u)));
    if (!free) {
      // (reports sent while exempt never count: a removed tester / logged-out owner starts with a player's allowance)
      if (this.hub.one("SELECT COUNT(*) AS n FROM bugs WHERE user = ? AND created > ? AND COALESCE(free, 0) = 0", u.id, day).n >= (isNew ? REPORTS_NEW : REPORTS_PER_DAY)) {
        return json({ error: "too many bug reports today - the rest go out tomorrow" }, 429);
      }
      if (this.hub.one("SELECT COUNT(*) AS n FROM bugs WHERE created > ? AND COALESCE(free, 0) = 0", day).n >= REPORTS_ALL) {
        return json({ error: "lots of bug reports came in today - yours goes out tomorrow" }, 429);
      }
      // first-week installs share 150 of them, so established players always have room
      if (isNew && this.hub.one(`SELECT COUNT(*) AS n FROM bugs b JOIN users x ON x.id = b.user WHERE b.created > ? AND x.created > ? AND COALESCE(b.free, 0) = 0`, day, Date.now() - 7 * 86400000).n >= REPORTS_NEW_ALL) {
        return json({ error: "lots of bug reports came in today - yours goes out tomorrow" }, 429);
      }
    }
    const title = line(b.title, 120), body = block(b.text, 4000);
    if (title.length < 2 || body.length < 2) return json({ error: "a report needs a title and a description" }, 400);
    const { ctx, text: ctxText } = Bugs.fitCtx(b.ctx);
    // JPEG only, all of it valid base64 (audit #12)
    let shots = (Array.isArray(b.shots) ? b.shots : []).slice(0, MAX_SHOTS)
      .filter((s) => s && typeof s.data === "string" && s.data.length <= MAX_SHOT && s.data.length % 4 === 0 && /^[A-Za-z0-9+/]+={0,2}$/.test(s.data) && s.data.startsWith("/9j/"));
    // they take the server's space like answer files: when it's full the report goes without them (audit #1)
    const shotBytes = shots.reduce((n, x) => n + Math.floor(x.data.length * 3 / 4), 0);
    let shotsRefused = "";
    let ctxStored = ctxText;
    if (shotBytes && !this.hub.talk.roomForShots(shotBytes)) {
      shotsRefused = "no room on the server today";
      ctxStored = JSON.stringify(Object.assign({}, ctx, { shotsRefused: shots.length }));   // the ticket says so (review R-1 F5)
      shots = [];
    }
    const addon = word(b.addon, 40);
    const now = Date.now();
    let id;
    this.hub.ctx.storage.transactionSync(() => {
      sql.exec(`INSERT INTO bugs (user, rid, nick, at, created, updated, addon, addon_title, title, body, sev, ctx, shots, shot_names, guess, free)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`, u.id, rid, u.nick, Math.floor(Number(b.at) || 0), now, now, addon, line(b.addonTitle, 60),
        title, body, Math.max(1, Math.min(3, Math.floor(Number(b.sev) || 2))), ctxStored, shots.length,
        JSON.stringify(shots.map((s) => line(s.name, 40))), Bugs.guess(addon, ctx), free ? 1 : 0);
      id = this.hub.one("SELECT last_insert_rowid() AS id").id;
      shots.forEach((s, i) => sql.exec("INSERT INTO bugshots (bug, n, data, size) VALUES (?, ?, ?, ?)", id, i + 1, s.data, Math.floor(s.data.length * 3 / 4)));
    });
    if (shots.length) this.hub.talk.total = undefined;
    return json(Object.assign({ ok: true, ticket: id, shots: shots.length }, shotsRefused ? { shotsRefused } : {}));
  }
  mine(u) {
    const unread = this.hub.talk.unreadTickets(u.id);
    const reports = this.hub.rows(`SELECT id AS ticket, rid, title, addon, addon_title AS addonTitle, status, reply, created, updated, thanked
      FROM bugs WHERE user = ? ORDER BY id DESC LIMIT 50`, u.id);
    const last = this.hub.talk.lastMessages(u.id);
    for (const r of reports) { r.unread = unread[r.ticket] || 0; r.thanked = !!r.thanked; r.last = last[r.ticket] || []; }
    return json({ reports });
  }

  // ------------------------------------------------------------------ the owner
  async login(request, u) {
    const b = await request.json().catch(() => ({}));
    // the right key always gets in (nobody can lock the owner out); wrong ones are limited (audit #10, #11)
    const k = checkAdminKey(this.hub, String(b.key || "").trim(), u.id);
    if (!k.ok) {
      if (k.short) return json({ error: "the server's admin key is too short (24 characters at least) - set a longer SYNC_ADMIN_KEY" }, 503);
      if (k.limited) return json({ error: "Too many tries - wait a few minutes." }, 429);
      await new Promise((r) => setTimeout(r, 600));
      return json({ error: "That isn't the admin key." }, 403);
    }
    this.hub.sql.exec("UPDATE users SET owner = 1 WHERE id = ?", u.id);
    return json({ ok: true, owner: true });
  }
  list(url) {
    const since = Math.max(0, Number(url.searchParams.get("since")) || 0);
    const status = url.searchParams.get("status") || "";
    const where = ["id > ?"], args = [since];
    if (status === "open") where.push("status NOT IN ('fixed', 'wontfix', 'duplicate')");
    else if (STATUSES.includes(status)) { where.push("status = ?"); args.push(status); }
    const bugs = this.hub.rows(`SELECT id, nick, created, updated, addon, addon_title AS addonTitle, title, sev, shots, status, guess, thanked,
      substr(body, 1, 160) AS preview,
      (SELECT COUNT(*) FROM bugmsgs m WHERE m.bug = bugs.id AND m.who = 'player' AND m.at > COALESCE(bugs.owner_seen, 0)) AS unread
      FROM bugs WHERE ${where.join(" AND ")} ORDER BY id DESC LIMIT 300`, ...args);
    for (const b of bugs) b.thanked = !!b.thanked;
    const counts = {};
    for (const r of this.hub.rows("SELECT status, COUNT(*) AS n FROM bugs GROUP BY status")) counts[r.status] = r.n;
    const newest = this.hub.one("SELECT MAX(id) AS id FROM bugs").id || 0;
    return { bugs, counts, newest };
  }
  one(url) {
    const id = Number(url.searchParams.get("id")) || 0;
    const r = this.hub.one(`SELECT b.*, u.nick AS nowNick FROM bugs b LEFT JOIN users u ON u.id = b.user WHERE b.id = ?`, id);
    if (!r) return json({ error: "no such ticket" }, 404);
    let ctx = {};
    try { ctx = JSON.parse(r.ctx || "{}"); } catch (e) { ctx = {}; }
    let shotNames = [];
    try { shotNames = JSON.parse(r.shot_names || "[]"); } catch (e) { shotNames = []; }
    const same = this.hub.one("SELECT COUNT(*) AS n FROM bugs WHERE user = ?", r.user).n;
    return json({ bug: { id: r.id, nick: r.nowNick || r.nick, reporter: r.user.slice(0, 8), reporterReports: same, at: r.at, created: r.created, updated: r.updated,
      addon: r.addon, addonTitle: r.addon_title, title: r.title, text: r.body, sev: r.sev, ctx, shots: r.shots, shotsGone: !!r.shots_gone, shotNames, status: r.status, note: r.note, reply: r.reply, guess: r.guess,
      thanked: !!r.thanked, reporterId: r.user, messages: this.hub.talk.thread(r.id) } });
  }
  shot(url) {
    const id = Number(url.searchParams.get("id")) || 0;
    const s = this.hub.one("SELECT data FROM bugshots WHERE bug = ? AND n = ?", id, Number(url.searchParams.get("n")) || 0);
    if (!s) {
      const b = this.hub.one("SELECT shots_gone FROM bugs WHERE id = ?", id);
      return b && b.shots_gone ? json({ error: "this screenshot was deleted from the server" }, 410) : json({ error: "no such screenshot" }, 404);
    }
    let bin;
    try { bin = atob(s.data); } catch (e) { return json({ error: "this screenshot is damaged" }, 422); }
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Response(bytes, { headers: { "content-type": "image/jpeg", "cache-control": "private, max-age=86400" } });
  }
  async change(request) {
    const b = await request.json().catch(() => ({}));
    const r = this.hub.one("SELECT id, user, title, status, reply FROM bugs WHERE id = ?", Number(b.id) || 0);
    if (!r) return json({ error: "no such ticket" }, 404);
    const sets = [], args = [];
    if (b.status !== undefined) { if (!STATUSES.includes(b.status)) return json({ error: "unknown status" }, 400); sets.push("status = ?"); args.push(b.status); }
    if (b.note !== undefined) { sets.push("note = ?"); args.push(block(b.note, 4000)); }
    if (b.reply !== undefined) { sets.push("reply = ?"); args.push(block(b.reply, 600)); }
    if (b.addon !== undefined) { sets.push("guess = ?"); args.push(word(b.addon, 40)); }
    if (!sets.length) return json({ ok: true });
    sets.push("updated = ?"); args.push(Date.now());
    this.hub.sql.exec(`UPDATE bugs SET ${sets.join(", ")} WHERE id = ?`, ...args, r.id);
    // the player hears about a new status or a reply (bell, My reports, the number on the bug in game)
    this.hub.talk.ownerChanged(r, r, { status: b.status, reply: b.reply });
    const res = this.one(new URL("https://x/?id=" + r.id));
    // the same words as the last message aren't sent again - the app says so (review-1 #9)
    if (b.reply !== undefined && block(b.reply, 600) && block(b.reply, 600) === block(r.reply, 600)) {
      const data = await res.json();
      return json(Object.assign(data, { sameReply: true }));
    }
    return res;
  }

  async handle(path, request, url, u) {
    const method = request.method;
    if (path === "bugs" && method === "POST") return this.submit(request, u);
    if (path === "bugs/mine" && method === "GET") return this.mine(u);
    if (path === "owner/login" && method === "POST") return this.login(request, u);
    const owner = !!(u && u.owner);
    if (path === "owner/me") return json({ owner, seen: owner ? u.bugseen || 0 : 0 });
    if (!owner) return json({ error: "locked" }, 403);
    if (path === "owner/logout" && method === "POST") { this.hub.sql.exec("UPDATE users SET owner = 0 WHERE id = ?", u.id); return json({ ok: true, owner: false }); }
    if (path === "owner/bugs" && method === "GET") return json(Object.assign(this.list(url), { seen: u.bugseen || 0 }));
    if (path === "owner/bug" && method === "GET") return this.one(url);
    if (path === "owner/bug" && method === "POST") return this.change(request);
    if (path === "owner/shot" && method === "GET") return this.shot(url);
    if (path === "owner/seen" && method === "POST") {
      const b = await request.json().catch(() => ({}));
      this.hub.sql.exec("UPDATE users SET bugseen = MAX(COALESCE(bugseen, 0), ?) WHERE id = ?", Math.floor(Number(b.upTo) || 0), u.id);
      return json({ ok: true });
    }
    return json({ error: "not found" }, 404);
  }

  // the owner's admin tool / emergency: see and clear who holds the owner role
  async admin(path, request, cors) {
    const auth = (request.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
    const k = checkAdminKey(this.hub, auth);
    if (!k.ok) {
      if (k.short) return json({ error: "the server's admin key is too short (24 characters at least) - set a longer SYNC_ADMIN_KEY" }, 503, cors);
      if (k.limited) return json({ error: "too many wrong keys - wait a minute" }, 429, cors);
      await new Promise((r) => setTimeout(r, 400));
      return json({ error: "wrong admin key" }, 403, cors);
    }
    if (path === "admin/owners" && request.method === "GET") {
      return json({ owners: this.hub.one("SELECT COUNT(*) AS n FROM users WHERE owner = 1").n, tickets: this.hub.one("SELECT COUNT(*) AS n FROM bugs").n }, 200, cors);
    }
    if (path === "admin/owners/clear" && request.method === "POST") {
      this.hub.sql.exec("UPDATE users SET owner = 0 WHERE owner = 1");
      return json({ ok: true, owners: 0 }, 200, cors);
    }
    return json({ error: "not found" }, 404, cors);
  }
}
