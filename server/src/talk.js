// Talking about tickets, direct messages and the notification bell (user, 2026-12-12):
// - a ticket has a conversation: the developer's replies and status changes, the player's answers (text + pictures /
//   video from the app, text + screenshots from the game) and a Thanks on fixed tickets;
// - the owner and any collector can message each other directly (either side starts; player <-> owner only);
// - every player has a notification list (the bell in the app, the number on the blue bug in game).
//
// Player (X-Install):
//   GET  /v1/bugs/thread?ticket=        one of your tickets with its conversation (marks it read)
//   POST /v1/bugs/reply                 { ticket, text, files }  -> { msg }  (files: how many will follow)
//   POST /v1/bugs/file?msg=&n=&name=&type=   raw bytes of one attachment (picture <= 10 MB, video <= 60 MB)
//   GET  /v1/bugs/file?msg=&n=          an attachment of your ticket
//   POST /v1/bugs/thanks                { ticket }  (fixed tickets, once)
//   POST /v1/bugs/seen                  { ticket }  (read in game)
//   GET  /v1/dm, POST /v1/dm { text }   your messages with the developer (anyone may start)
//   GET  /v1/inbox, POST /v1/inbox/read { ids | all }
// Owner (X-Install, owner):
//   POST /v1/owner/bug/msg { id, text } a reply on a ticket (the player is notified)
//   POST /v1/owner/bug/seen { id }      the owner read the player's answers
//   GET  /v1/owner/file?msg=&n=
//   GET  /v1/owner/dms                  conversations;  GET /v1/owner/dm?user=  one (marks read);  POST /v1/owner/dm { to, text }
const OWNER = "*owner";                     // notifications for whoever holds the owner role
const PART = 1536 * 1024;                   // bytes per stored piece of an attachment (a row may hold 2 MB)
const MAX_IMG = 10 * 1024 * 1024, MAX_VID = 60 * 1024 * 1024, MAX_DAY = 250 * 1024 * 1024, MAX_FILES = 5;
const NEW_DAY = 50 * 1024 * 1024, NEW_MS = 7 * 86400000;   // installs younger than a week: 50 MB a day (user, 2026-12-12)
const NEW_TALK_ALL = 150;                   // messages + answers a day from all first-week installs together (user, 2026-12-13: 150)
const MAX_AT_ONCE = 6;                      // uploads running at the same time, all players
const UP_MS = 5 * 60000, IDLE_MS = 30000;   // an upload may take 5 minutes, with no 30-second gaps (user, 2026-12-13)
const DL_EACH = 2, DL_ALL = 8;              // downloads at the same time: per player / everyone (user, 2026-12-13)
const MAX_ALL = 2 * 1024 * 1024 * 1024;     // every attachment together (the one server holds 10 GB for everything)
const MAX_SERVER_DAY = 1024 * 1024 * 1024;  // all players together, per day
const KEEP_MS = 30 * 86400000;              // files go 30 days after their ticket is closed (user, 2026-12-12)
const IMG = { "image/jpeg": 1, "image/png": 1, "image/webp": 1, "image/gif": 1 };
const VID = { "video/mp4": 1, "video/webm": 1, "video/quicktime": 1 };
const STATUS = { new: "New", looking: "Looking into it", fixing: "Being fixed", fixed: "Fixed", wontfix: "Won't fix", duplicate: "Duplicate", "need-info": "Need more info" };

const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json" } });
const block = (s, n) => String(s == null ? "" : s).replace(/\r\n?|[\u0085\u2028\u2029]/g, "\n").replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim().slice(0, n);
const line = (s, n) => String(s == null ? "" : s).replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, n);

export class Talk {
  constructor(hub) {
    this.hub = hub;
    this.uploading = new Map();               // player -> { bytes, msg, n } of their running upload (one at a time each)
    this.downloading = new Map();             // player -> downloads running or just sent (held a moment)
    this.sending = 0;                         // downloads being sent right now, all players
    hub.sql.exec(`
      CREATE TABLE IF NOT EXISTS bugmsgs (id INTEGER PRIMARY KEY AUTOINCREMENT, bug INTEGER, who TEXT, kind TEXT DEFAULT 'msg', text TEXT, at INTEGER, files INTEGER DEFAULT 0, src TEXT DEFAULT '');
      CREATE INDEX IF NOT EXISTS bugmsgs_bug ON bugmsgs (bug, id);
      CREATE INDEX IF NOT EXISTS bugmsgs_at ON bugmsgs (at);
      CREATE TABLE IF NOT EXISTS bugfiles (msg INTEGER, n INTEGER, name TEXT, type TEXT, size INTEGER, parts INTEGER, user TEXT, at INTEGER, PRIMARY KEY (msg, n));
      CREATE TABLE IF NOT EXISTS bugfileparts (msg INTEGER, n INTEGER, seq INTEGER, data BLOB, PRIMARY KEY (msg, n, seq));
      CREATE INDEX IF NOT EXISTS bugfiles_user ON bugfiles (user, at);
      CREATE INDEX IF NOT EXISTS bugfiles_at ON bugfiles (at);
      CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT, kind TEXT, ticket INTEGER, text TEXT, at INTEGER, read INTEGER DEFAULT 0);
      CREATE INDEX IF NOT EXISTS notes_user ON notes (user, id);
      CREATE INDEX IF NOT EXISTS notes_unread ON notes (user, read);
      -- a number per player that goes up whenever their bell / messages / unread answers change: the app's 90-second
      -- check reads one row when nothing changed (review-1 #3)
      CREATE TABLE IF NOT EXISTS inboxver (user TEXT PRIMARY KEY, v INTEGER DEFAULT 0);
      CREATE TABLE IF NOT EXISTS dms (id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT, owner INTEGER, text TEXT, at INTEGER, read INTEGER DEFAULT 0);
      CREATE INDEX IF NOT EXISTS dms_user ON dms (user, id);
      CREATE INDEX IF NOT EXISTS dms_unread ON dms (owner, read);
      CREATE INDEX IF NOT EXISTS dms_user_unread ON dms (user, owner, read);
      CREATE INDEX IF NOT EXISTS dms_at ON dms (at);
    `);
    for (const c of ["player_seen INTEGER DEFAULT 0", "owner_seen INTEGER DEFAULT 0", "thanked INTEGER DEFAULT 0"]) {
      try { hub.sql.exec("ALTER TABLE bugs ADD COLUMN " + c); } catch (e) { /* already there */ }
    }
    // cid = the sender's own id for an answer, so a resend (app restarted mid-send) never posts it twice
    try { hub.sql.exec("ALTER TABLE bugmsgs ADD COLUMN cid TEXT"); } catch (e) { /* already there */ }
    try { hub.sql.exec("ALTER TABLE notes ADD COLUMN ref TEXT"); } catch (e) { /* already there: who a DM note is about */ }
    // (after the column exists - a fresh database has no notes.ref until the line above)
    hub.sql.exec("CREATE INDEX IF NOT EXISTS notes_ref ON notes (user, ref, id)");
    try { hub.sql.exec("ALTER TABLE bugfiles ADD COLUMN gone INTEGER DEFAULT 0"); } catch (e) { /* already there: deleted after the ticket closed */ }
    this.cleaned = 0;
    hub.sql.exec("CREATE UNIQUE INDEX IF NOT EXISTS bugmsgs_cid ON bugmsgs (bug, cid) WHERE cid IS NOT NULL");
  }

  // ------------------------------------------------------------------ notes (the bell)
  touch(...users) {
    for (const user of users) this.hub.sql.exec("INSERT INTO inboxver (user, v) VALUES (?, 1) ON CONFLICT(user) DO UPDATE SET v = v + 1", user);
  }
  ver(u) {
    const v = (user) => { const r = this.hub.one("SELECT v FROM inboxver WHERE user = ?", user); return r ? r.v : 0; };
    return v(u.id) + (u.owner ? "." + v(OWNER) : "");
  }
  note(user, kind, ticket, text, ref) {
    const now = Date.now();
    this.hub.sql.exec("INSERT INTO notes (user, kind, ticket, text, at, ref) VALUES (?, ?, ?, ?, ?, ?)", user, kind, ticket || null, line(text, 240), now, ref || null);
    this.touch(user);
    // at most 10 kept per sender, so one sender (or a spammer) can't push everyone else's out (audit 2026-12-13 #4)
    if (ref) {
      const mine = this.hub.one("SELECT id FROM notes WHERE user = ? AND ref = ? ORDER BY id DESC LIMIT 1 OFFSET 10", user, ref);
      if (mine) this.hub.sql.exec("DELETE FROM notes WHERE user = ? AND ref = ? AND id <= ?", user, ref, mine.id);
    }
    // keep the newest 150 per player
    const old = this.hub.one("SELECT id FROM notes WHERE user = ? ORDER BY id DESC LIMIT 1 OFFSET 150", user);
    if (old) this.hub.sql.exec("DELETE FROM notes WHERE user = ? AND id <= ?", user, old.id);
  }
  inbox(u, url) {
    const v = this.ver(u);
    if (url && url.searchParams.get("v") === v) return json({ same: true, v });
    const who = u.owner ? [u.id, OWNER] : [u.id];
    const q = who.map(() => "?").join(", ");
    const notes = this.hub.rows(`SELECT id, user, kind, ticket, text, at, read, ref FROM notes WHERE user IN (${q}) ORDER BY id DESC LIMIT 40`, ...who)
      .map((n) => Object.assign(n, { owner: n.user === OWNER, user: undefined, read: !!n.read }));
    const unread = this.hub.one(`SELECT COUNT(*) AS n FROM notes WHERE user IN (${q}) AND read = 0`, ...who).n;
    const dm = this.hub.one("SELECT COUNT(*) AS n FROM dms WHERE user = ? AND owner = 1 AND read = 0", u.id).n;
    const dmOwner = u.owner ? this.hub.one("SELECT COUNT(*) AS n FROM dms WHERE owner = 0 AND read = 0").n : 0;
    return json({ v, notes, unread, dm, dmOwner, tickets: this.unreadTickets(u.id) });
  }
  async readNotes(request, u) {
    const b = await request.json().catch(() => ({}));
    const who = u.owner ? [u.id, OWNER] : [u.id];
    const q = who.map(() => "?").join(", ");
    if (b.all) this.hub.sql.exec(`UPDATE notes SET read = 1 WHERE user IN (${q}) AND read = 0`, ...who);
    else for (const id of (Array.isArray(b.ids) ? b.ids : []).slice(0, 200)) this.hub.sql.exec(`UPDATE notes SET read = 1 WHERE id = ? AND user IN (${q})`, Number(id) || 0, ...who);
    this.touch(...who);
    return json({ ok: true });
  }
  // the newest messages of each of a player's tickets (for My reports in game): { ticket: [ {who, kind, text, at, files} ] }
  lastMessages(user, per = 6) {
    const out = {};
    for (const m of this.hub.rows(`SELECT m.bug, m.who, m.kind, substr(m.text, 1, 400) AS text, m.at, m.files FROM bugmsgs m JOIN bugs b ON b.id = m.bug
        WHERE b.user = ? ORDER BY m.id DESC LIMIT 400`, user)) {
      const l = out[m.bug] || (out[m.bug] = []);
      if (l.length < per) l.unshift({ who: m.who, kind: m.kind, text: m.text, at: m.at, files: m.files });
    }
    return out;
  }
  // the player's tickets with answers they haven't seen: { ticket: count }
  unreadTickets(user) {
    const out = {};
    for (const r of this.hub.rows(`SELECT m.bug AS t, COUNT(*) AS n FROM bugs b JOIN bugmsgs m ON m.bug = b.id
        WHERE b.user = ? AND m.who = 'dev' AND m.at > COALESCE(b.player_seen, 0) GROUP BY m.bug`, user)) out[r.t] = r.n;
    return out;
  }

  // ------------------------------------------------------------------ ticket conversations
  thread(bugId) {
    const msgs = this.hub.rows("SELECT id, who, kind, text, at, files, src FROM bugmsgs WHERE bug = ? ORDER BY id", bugId);
    if (msgs.some((m) => m.files)) {
      const files = this.hub.rows(`SELECT f.msg, f.n, f.name, f.type, f.size, f.parts, f.gone FROM bugfiles f JOIN bugmsgs m ON m.id = f.msg WHERE m.bug = ? ORDER BY f.msg, f.n`, bugId);
      for (const m of msgs) m.list = files.filter((f) => f.msg === m.id).map(({ msg, gone, ...f }) => Object.assign(f, gone ? { gone: true } : {}));
    }
    return msgs;
  }
  // owner changed a ticket: the player hears about it (called from bugs.js change())
  ownerChanged(bug, before, after) {
    const now = Date.now();
    if (after.status !== undefined && after.status !== before.status) {
      this.hub.sql.exec("INSERT INTO bugmsgs (bug, who, kind, text, at) VALUES (?, 'dev', 'status', ?, ?)", bug.id, after.status, now);
      const t = `#${bug.id} "${line(bug.title, 60)}"`;
      if (after.status === "need-info") this.note(bug.user, "needinfo", bug.id, `The developer needs more info on ${t} - answer in My reports`);
      else this.note(bug.user, "status", bug.id, `${t} is now: ${STATUS[after.status] || after.status}`);
    }
    if (after.reply !== undefined && block(after.reply, 600) && block(after.reply, 600) !== block(before.reply, 600)) this.devMsg(bug, after.reply);
  }
  devMsg(bug, text) {
    text = block(text, 2000);
    if (!text) return null;
    const now = Date.now();
    this.hub.sql.exec("INSERT INTO bugmsgs (bug, who, kind, text, at) VALUES (?, 'dev', 'msg', ?, ?)", bug.id, text, now);
    const id = this.hub.one("SELECT last_insert_rowid() AS id").id;
    this.hub.sql.exec("UPDATE bugs SET reply = ?, updated = ? WHERE id = ?", text.slice(0, 600), now, bug.id);
    this.note(bug.user, "reply", bug.id, `The developer answered on #${bug.id} "${line(bug.title, 60)}": ${text.slice(0, 120)}`);
    return id;
  }
  async playerReply(request, u) {
    const b = await request.json().catch(() => ({}));
    const bug = this.hub.one("SELECT id, user, title, status FROM bugs WHERE id = ? AND user = ?", Number(b.ticket) || 0, u.id);
    if (!bug) return json({ error: "no such report" }, 404);
    const text = block(b.text, 3000), files = Math.max(0, Math.min(MAX_FILES, Math.floor(Number(b.files) || 0)));
    if (!text && !files) return json({ error: "write something or attach a file" }, 400);
    const cid = /^[0-9a-z]{8,24}$/.test(String(b.cid || "")) ? String(b.cid) : null;
    if (cid) {
      const had = this.hub.one("SELECT id FROM bugmsgs WHERE bug = ? AND cid = ?", bug.id, cid);
      if (had) return json({ ok: true, msg: had.id, same: true });
    }
    const now = Date.now();
    // like messages: 6 a minute, 40 a day (review-1 #2)
    const sent = (since) => this.hub.one(`SELECT COUNT(*) AS n FROM bugmsgs m JOIN bugs b ON b.id = m.bug
      WHERE b.user = ? AND m.who = 'player' AND m.kind = 'msg' AND m.at > ?`, u.id, since).n;
    if (sent(now - 60000) >= 6) return json({ error: "slow down a little" }, 429);
    if (sent(now - 86400000) >= 40) return json({ error: "that's a lot of answers today - try again tomorrow" }, 429);
    if (this.newFlood(u)) return json({ error: "lots of messages from new installs today - try again tomorrow" }, 429);
    // the files must fit today's allowance before the text goes in (review-1 #7)
    const bytes = Math.max(0, Number(b.bytes) || 0);
    if (files && bytes) {
      const no = this.roomFor(u, bytes);
      if (no) return json({ error: no[1] }, no[0]);
    }
    this.hub.sql.exec("INSERT INTO bugmsgs (bug, who, kind, text, at, files, src, cid) VALUES (?, 'player', 'msg', ?, ?, ?, ?, ?)", bug.id, text, now, files, line(b.src, 10), cid);
    const id = this.hub.one("SELECT last_insert_rowid() AS id").id;
    // an answer to "need more info" puts the ticket back on the developer's desk
    this.hub.sql.exec("UPDATE bugs SET updated = ?, player_seen = ?, status = CASE WHEN status = 'need-info' THEN 'looking' ELSE status END WHERE id = ?", now, now, bug.id);
    // on a closed ticket the status stays; the owner's note says so (user, 2026-12-12)
    const closed = ["fixed", "wontfix", "duplicate"].includes(bug.status) ? ` [ticket is ${STATUS[bug.status]}]` : "";
    this.note(OWNER, "player", bug.id, `${u.nick} answered on #${bug.id} "${line(bug.title, 60)}"${closed}${text ? ": " + text.slice(0, 100) : ""}${files ? ` (+${files} file${files === 1 ? "" : "s"})` : ""}`, u.id);
    this.touch(u.id);
    return json({ ok: true, msg: id });
  }
  async upload(request, url, u) {
    // one upload at a time per player: the daily allowance is booked before the bytes are read (review-1 #2, #10)
    if (this.uploading.has(u.id)) { await this.drop(request); return json({ error: "one file at a time - try again in a moment" }, 429); }
    if (this.uploading.size >= MAX_AT_ONCE) { await this.drop(request); return json({ error: "the server is busy with other files - try again in a moment" }, 429); }
    this.uploading.set(u.id, { bytes: 0 });
    try {
      const res = await this.uploadInner(request, url, u);
      if (res.status !== 200) await this.drop(request);
      return res;
    } finally { this.uploading.delete(u.id); }
  }
  async drop(request) { if (request.body && !request.bodyUsed) { try { await request.body.cancel(); } catch (e) { /* gone */ } } }   // refuse without reading it all
  allowance(u) { return Date.now() - (Number(u.created) || 0) < NEW_MS ? NEW_DAY : MAX_DAY; }
  isNew(u) { return Date.now() - (Number(u.created) || 0) < NEW_MS; }
  // installs in their first week, all together: 150 messages + answers a day (user, 2026-12-13 - free install keys, audit #4)
  newFlood(u) {
    if (!this.isNew(u)) return false;
    const now = Date.now(), since = now - 86400000, young = now - NEW_MS;
    const d = this.hub.one("SELECT COUNT(*) AS n FROM dms d JOIN users x ON x.id = d.user WHERE d.at > ? AND d.owner = 0 AND x.created > ?", since, young).n;
    const a = this.hub.one(`SELECT COUNT(*) AS n FROM bugmsgs m JOIN bugs b ON b.id = m.bug JOIN users x ON x.id = b.user
      WHERE m.at > ? AND m.who = 'player' AND m.kind = 'msg' AND x.created > ?`, since, young).n;
    return d + a >= NEW_TALK_ALL;
  }
  // report screenshots (audit #1): the same total space and day for everyone as answer files
  shotsToday(since) { return this.hub.one("SELECT COALESCE(SUM(s.size), 0) AS s FROM bugshots s JOIN bugs b ON b.id = s.bug WHERE b.created > ?", since).s; }
  roomForShots(bytes) {
    this.clean();
    const now = Date.now(), coming = this.pending();
    if (this.totalSize() + coming + bytes > MAX_ALL) return false;
    const all = this.hub.one("SELECT COALESCE(SUM(size), 0) AS s FROM bugfiles WHERE at > ?", now - 86400000).s + this.shotsToday(now - 86400000);
    return all + coming + bytes <= MAX_SERVER_DAY;
  }
  // everything a set of files must fit, checked before an answer's text goes in and again per file (review-4 #3)
  roomFor(u, bytes) {
    const now = Date.now();
    const day = this.hub.one("SELECT COALESCE(SUM(size), 0) AS s FROM bugfiles WHERE user = ? AND at > ?", u.id, now - 86400000).s;
    if (day + bytes > this.allowance(u)) return [429, this.isNew(u) ? "too much uploaded today - new installs can send 50 MB a day in their first week" : "too much uploaded today - try again tomorrow (or send fewer files)"];
    this.clean();
    const coming = this.pending();
    if (this.totalSize() + coming + bytes > MAX_ALL) return [507, "the server's file space is full - tell the developer"];
    const all = this.hub.one("SELECT COALESCE(SUM(size), 0) AS s FROM bugfiles WHERE at > ?", now - 86400000).s + this.shotsToday(now - 86400000);
    if (all + coming + bytes > MAX_SERVER_DAY) return [429, "lots of files came in today - try again tomorrow"];
    return null;
  }
  pending() { let n = 0; for (const b of this.uploading.values()) n += b.bytes; return n; }      // uploads still coming in count too (review-3 #1)
  totalSize() {
    if (this.total === undefined) this.total = this.hub.one("SELECT COALESCE(SUM(size), 0) AS s FROM bugfiles WHERE gone = 0").s
      + this.hub.one("SELECT COALESCE(SUM(size), 0) AS s FROM bugshots").s;                 // + report screenshots (audit #1)
    return this.total;
  }
  // a ticket's files, deleted now (the owner's button) - the conversation keeps them listed as deleted
  dropFiles(bugId) {
    const fs = this.hub.rows(`SELECT f.msg, f.n FROM bugfiles f JOIN bugmsgs m ON m.id = f.msg WHERE m.bug = ? AND f.gone = 0`, bugId);
    for (const f of fs) {
      this.hub.sql.exec("DELETE FROM bugfileparts WHERE msg = ? AND n = ?", f.msg, f.n);
      this.hub.sql.exec("UPDATE bugfiles SET gone = 1, parts = 0 WHERE msg = ? AND n = ?", f.msg, f.n);
    }
    // the report's own screenshots too (audit #1)
    const shots = this.hub.one("SELECT COUNT(*) AS n FROM bugshots WHERE bug = ?", bugId).n;
    if (shots) { this.hub.sql.exec("DELETE FROM bugshots WHERE bug = ?", bugId); this.hub.sql.exec("UPDATE bugs SET shots_gone = 1 WHERE id = ?", bugId); }
    if (fs.length || shots) this.total = undefined;
    return fs.length + shots;
  }
  // the server wouldn't take an answer's files (space / daily caps): the text counts as sent, the files are given up and
  // the answer says so (user, 2026-12-12) - nothing is retried
  async filesRefused(request, u) {
    const b = await request.json().catch(() => ({}));
    const m = this.hub.one("SELECT m.id, m.files, m.text, b.user FROM bugmsgs m JOIN bugs b ON b.id = m.bug WHERE m.id = ? AND m.who = 'player'", Number(b.msg) || 0);
    if (!m || m.user !== u.id) return json({ error: "no such message" }, 404);
    const kept = this.hub.one("SELECT COUNT(*) AS n FROM bugfiles WHERE msg = ?", m.id).n;
    const lost = m.files - kept;
    if (lost <= 0) return json({ ok: true, same: true });
    const why = line(b.reason, 120) || "the server couldn't store them";
    this.hub.sql.exec("UPDATE bugmsgs SET files = ?, text = ? WHERE id = ?", kept,
      block((m.text ? m.text + "\n\n" : "") + `(${lost} file${lost === 1 ? "" : "s"} couldn't be stored: ${why})`, 3200), m.id);
    this.touch(u.id);
    return json({ ok: true, lost });
  }
  // files of tickets closed more than 30 days ago are deleted (the ticket and its messages stay). At most every 6 hours.
  clean(force) {
    const now = Date.now();
    if (!force && now - this.cleaned < (Number(this.hub.env.TALK_CLEAN_MS) || 6 * 3600000)) return 0;   // (env: local tests only)
    this.cleaned = now;
    const old = this.hub.rows(`SELECT f.msg, f.n FROM bugfiles f JOIN bugmsgs m ON m.id = f.msg JOIN bugs b ON b.id = m.bug
      WHERE f.gone = 0 AND b.status IN ('fixed', 'wontfix', 'duplicate') AND b.updated < ? LIMIT 500`, now - (Number(this.hub.env.TALK_KEEP_MS) || KEEP_MS));
    for (const f of old) {
      this.hub.sql.exec("DELETE FROM bugfileparts WHERE msg = ? AND n = ?", f.msg, f.n);
      this.hub.sql.exec("UPDATE bugfiles SET gone = 1, parts = 0 WHERE msg = ? AND n = ?", f.msg, f.n);
    }
    // report screenshots of tickets closed more than 30 days ago (audit #1)
    const oldShots = this.hub.rows(`SELECT DISTINCT s.bug FROM bugshots s JOIN bugs b ON b.id = s.bug
      WHERE b.status IN ('fixed', 'wontfix', 'duplicate') AND b.updated < ? LIMIT 500`, now - (Number(this.hub.env.TALK_KEEP_MS) || KEEP_MS));
    for (const r of oldShots) { this.hub.sql.exec("DELETE FROM bugshots WHERE bug = ?", r.bug); this.hub.sql.exec("UPDATE bugs SET shots_gone = 1 WHERE id = ?", r.bug); }
    if (old.length || oldShots.length) this.total = undefined;
    // pieces of uploads cut off by a restart (a deploy) - not stored, not running (review-4)
    const running = new Set([...this.uploading.values()].map((x) => x.msg + "/" + x.n));
    for (const p of this.hub.rows(`SELECT DISTINCT p.msg, p.n FROM bugfileparts p WHERE NOT EXISTS (SELECT 1 FROM bugfiles f WHERE f.msg = p.msg AND f.n = p.n) LIMIT 200`)) {
      if (!running.has(p.msg + "/" + p.n)) this.hub.sql.exec("DELETE FROM bugfileparts WHERE msg = ? AND n = ?", p.msg, p.n);
    }
    return old.length;
  }
  async uploadInner(request, url, u) {
    const msgId = Number(url.searchParams.get("msg")) || 0, n = Math.floor(Number(url.searchParams.get("n")) || 0);
    const m = this.hub.one("SELECT m.id, m.files, b.user FROM bugmsgs m JOIN bugs b ON b.id = m.bug WHERE m.id = ? AND m.who = 'player'", msgId);
    if (!m || m.user !== u.id) return json({ error: "no such message" }, 404);
    if (n < 1) return json({ error: "bad file number" }, 400);
    if (n > m.files) return json({ ok: true, same: true, refused: true });   // its files were given up (files-refused): nothing to do
    if (this.hub.one("SELECT 1 AS x FROM bugfiles WHERE msg = ? AND n = ?", msgId, n)) return json({ ok: true, same: true });
    const type = String(url.searchParams.get("type") || "").toLowerCase();
    if (!IMG[type] && !VID[type]) return json({ error: "only pictures (jpg, png, webp, gif) and videos (mp4, webm, mov)" }, 415);
    // the size must be said up front (no streamed uploads of unknown length): that's what the allowance books
    const len = Number(request.headers.get("content-length"));
    if (!Number.isInteger(len) || len <= 0) return json({ error: "the file's size is missing" }, 411);
    // new installs: videos up to their 50 MB day (user, 2026-12-13)
    const max = VID[type] ? Math.min(MAX_VID, this.allowance(u)) : MAX_IMG;
    if (len > max) return json({ error: `too large (max ${max / 1048576} MB${VID[type] && this.isNew(u) ? " for new installs in their first week" : ""})` }, 413);
    const no = this.roomFor(u, len);
    if (no) return json({ error: no[1] }, no[0]);
    this.uploading.set(u.id, { bytes: len, msg: msgId, n });     // booked until it's stored or refused
    if (!request.body) return json({ error: "empty file" }, 400);
    // stored piece by piece as it arrives: never more than one piece (1.5 MB) in memory (review-1 #1)
    const reader = request.body.getReader();
    let buf = new Uint8Array(PART), fill = 0, seq = 0, got = 0;
    // a time limit: 5 minutes in all, never 30 seconds without bytes (slow uploads must not hold the slots - review-4 #2)
    const until = Date.now() + UP_MS;
    const read = () => {
      const wait = Math.min(Number(this.hub.env.TALK_IDLE_MS) || IDLE_MS, until - Date.now());   // (env: local tests only)
      if (wait <= 0) return Promise.reject(new Error("the upload was too slow (5 minutes at most) - try a smaller file"));
      let timer;
      return Promise.race([reader.read(), new Promise((_, no) => { timer = setTimeout(() => no(new Error(Date.now() >= until ? "the upload was too slow (5 minutes at most) - try a smaller file" : "the upload stalled (nothing arrived for 30 seconds)")), wait); })])
        .finally(() => clearTimeout(timer));
    };
    const flush = () => {
      if (!fill) return;
      this.hub.sql.exec("INSERT OR REPLACE INTO bugfileparts (msg, n, seq, data) VALUES (?, ?, ?, ?)", msgId, n, seq++, buf.slice(0, fill).buffer);
      fill = 0;
    };
    try {
      for (;;) {
        const { done, value } = await read();
        if (done) break;
        got += value.length;
        if (got > len) throw new Error("bigger than its size");
        let at = 0;
        while (at < value.length) {
          const take = Math.min(PART - fill, value.length - at);
          buf.set(value.subarray(at, at + take), fill);
          fill += take; at += take;
          if (fill === PART) flush();
        }
      }
      flush();
      if (got !== len) throw new Error("the upload was cut short");
    } catch (e) {
      try { reader.cancel(); } catch (x) { /* gone */ }
      this.hub.sql.exec("DELETE FROM bugfileparts WHERE msg = ? AND n = ?", msgId, n);
      return json({ error: String(e.message || e) }, /too slow|stalled/.test(String(e.message)) ? 408 : 400);
    }
    buf = null;
    this.hub.sql.exec("INSERT INTO bugfiles (msg, n, name, type, size, parts, user, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
      msgId, n, line(url.searchParams.get("name"), 80) || "file", type, got, seq, u.id, Date.now());
    this.total = this.totalSize() + got;
    return json({ ok: true, size: got });
  }
  // sent back one piece at a time (review-1 #1)
  file(url, u, owner) {
    const msgId = Number(url.searchParams.get("msg")) || 0, n = Number(url.searchParams.get("n")) || 0;
    const f = this.hub.one("SELECT f.type, f.name, f.size, f.parts, f.gone, b.user FROM bugfiles f JOIN bugmsgs m ON m.id = f.msg JOIN bugs b ON b.id = m.bug WHERE f.msg = ? AND f.n = ?", msgId, n);
    if (!f || (!owner && f.user !== u.id)) return json({ error: "no such file" }, 404);
    if (f.gone) return json({ error: "this file was deleted from the server" }, 410);
    // a few at a time: each one being sent holds a piece in memory (review-4 #1)
    // per player: 2, each held at least size / 2 MB/s from the request (even when the bytes leave at once (they may sit
    // in buffers on the way to a downloader that doesn't read them - review-4 #1). For everyone: 8 being sent right now -
    // the hold doesn't count there, so a few free installs can't keep everyone's pictures from loading (review-5 #4)
    const key = u.id, mine = this.downloading.get(key) || 0;
    if (mine >= DL_EACH || this.sending >= DL_ALL) return json({ error: "the server is busy with other files - try again in a moment" }, 429);
    this.downloading.set(key, mine + 1);
    this.sending++;
    let seq = 0, ended = false, done = false;
    const hub = this.hub, dl = this.downloading, me = this;
    const free = () => { if (done) return; done = true; clearTimeout(cap); const c = (dl.get(key) || 1) - 1; if (c > 0) dl.set(key, c); else dl.delete(key); };
    const minUntil = Date.now() + Math.min(5 * 60000, Math.round(f.size / (2 * 1024 * 1024) * 1000));   // (no 1 s minimum - review-5 #1)
    const release = () => {
      if (!ended) { ended = true; me.sending = Math.max(0, me.sending - 1); }
      const wait = minUntil - Date.now(); if (wait > 0) setTimeout(free, wait); else free();
    };
    const cap = setTimeout(() => { if (!ended) { ended = true; me.sending = Math.max(0, me.sending - 1); } free(); }, 10 * 60000);   // a reader that never finishes
    // a reader that asks for no piece (1.5 MB) for 2 minutes is cut off - slow lines (~13 KB/s) still get through (review-6/7)
    let lastPull = Date.now(), ctl = null;
    const idle = setInterval(() => {
      if (ended) { clearInterval(idle); return; }
      if (Date.now() - lastPull > (Number(this.hub.env.TALK_IDLE_MS) || 4 * IDLE_MS)) { clearInterval(idle); try { ctl && ctl.error(new Error("stalled")); } catch (e) { /* closed */ } release(); }
    }, 5000);
    const body = new ReadableStream({
      start(ctrl) { ctl = ctrl; },
      pull(ctrl) {
        lastPull = Date.now();
        if (seq >= f.parts) { clearInterval(idle); release(); ctrl.close(); return; }
        const p = hub.one("SELECT data FROM bugfileparts WHERE msg = ? AND n = ? AND seq = ?", msgId, n, seq++);
        if (!p) { release(); ctrl.error(new Error("missing piece")); return; }
        ctrl.enqueue(new Uint8Array(p.data));
      },
      cancel() { clearInterval(idle); release(); },
    }, { highWaterMark: 0 });                                    // a piece is read only when the reader asks for it
    return new Response(body, { headers: { "content-type": f.type, "content-length": String(f.size), "cache-control": "private, max-age=86400" } });
  }
  async thanks(request, u) {
    const b = await request.json().catch(() => ({}));
    const bug = this.hub.one("SELECT id, title, status, thanked FROM bugs WHERE id = ? AND user = ?", Number(b.ticket) || 0, u.id);
    if (!bug) return json({ error: "no such report" }, 404);
    if (bug.status !== "fixed") return json({ error: "thanks are for fixed reports" }, 400);
    if (bug.thanked) return json({ ok: true, same: true });
    const now = Date.now();
    this.hub.sql.exec("UPDATE bugs SET thanked = 1 WHERE id = ?", bug.id);
    this.hub.sql.exec("INSERT INTO bugmsgs (bug, who, kind, text, at) VALUES (?, 'player', 'thanks', '', ?)", bug.id, now);
    this.note(OWNER, "thanks", bug.id, `${u.nick} says thanks for fixing #${bug.id} "${line(bug.title, 60)}"`, u.id);
    return json({ ok: true });
  }
  async seen(request, u) {
    const b = await request.json().catch(() => ({}));
    const t = Number(b.ticket) || 0;
    // the game knows times to the second: the whole second counts as read (review-2 #2)
    const at = Math.min(Date.now(), Math.floor((Number(b.at) || Date.now()) / 1000) * 1000 + 999);
    this.hub.sql.exec("UPDATE bugs SET player_seen = MAX(COALESCE(player_seen, 0), ?) WHERE id = ? AND user = ?", at, t, u.id);
    this.hub.sql.exec("UPDATE notes SET read = 1 WHERE user = ? AND ticket = ? AND at <= ?", u.id, t, at);
    this.touch(u.id);
    return json({ ok: true });
  }
  playerThread(url, u) {
    const bug = this.hub.one("SELECT id, title, status, created, updated, thanked, addon, addon_title FROM bugs WHERE id = ? AND user = ?", Number(url.searchParams.get("ticket")) || 0, u.id);
    if (!bug) return json({ error: "no such report" }, 404);
    const now = Date.now();
    this.hub.sql.exec("UPDATE bugs SET player_seen = ? WHERE id = ?", now, bug.id);
    this.hub.sql.exec("UPDATE notes SET read = 1 WHERE user = ? AND ticket = ?", u.id, bug.id);
    this.touch(u.id);
    return json({ report: { ticket: bug.id, title: bug.title, status: bug.status, created: bug.created, updated: bug.updated, thanked: !!bug.thanked,
      addon: bug.addon, addonTitle: bug.addon_title }, messages: this.thread(bug.id) });
  }

  // ------------------------------------------------------------------ direct messages (owner <-> one player)
  dmThread(user) { return this.hub.rows("SELECT id, owner, text, at, read FROM dms WHERE user = ? ORDER BY id DESC LIMIT 200", user).reverse(); }
  async playerDm(request, u) {
    if (request.method === "GET") {
      this.hub.sql.exec("UPDATE dms SET read = 1 WHERE user = ? AND owner = 1 AND read = 0", u.id);
      this.hub.sql.exec("UPDATE notes SET read = 1 WHERE user = ? AND kind = 'dm'", u.id);
      this.touch(u.id);
      return json({ messages: this.dmThread(u.id) });
    }
    const b = await request.json().catch(() => ({}));
    const text = block(b.text, 1500);
    if (!text) return json({ error: "empty message" }, 400);
    // anyone can message the developer (user, 2026-12-12); a spam guard: 6 a minute, 40 a day
    const now = Date.now();
    const recent = this.hub.one("SELECT COUNT(*) AS n FROM dms WHERE user = ? AND owner = 0 AND at > ?", u.id, now - 60000).n;
    if (recent >= 6) return json({ error: "slow down a little" }, 429);
    const day = this.hub.one("SELECT COUNT(*) AS n FROM dms WHERE user = ? AND owner = 0 AND at > ?", u.id, now - 86400000).n;
    if (day >= 40) return json({ error: "that's a lot of messages today - try again tomorrow" }, 429);
    if (this.newFlood(u)) return json({ error: "lots of messages from new installs today - try again tomorrow" }, 429);
    this.hub.sql.exec("INSERT INTO dms (user, owner, text, at) VALUES (?, 0, ?, ?)", u.id, text, Date.now());
    this.note(OWNER, "dm", null, `${u.nick}: ${text.slice(0, 140)}`, u.id);
    this.touch(u.id);                         // (their own "has messages" changes too)
    return json({ ok: true, messages: this.dmThread(u.id) });
  }
  ownerDms() {
    return json({ conversations: this.hub.rows(`SELECT d.user, u.nick, MAX(d.at) AS last, SUM(CASE WHEN d.owner = 0 AND d.read = 0 THEN 1 ELSE 0 END) AS unread,
        (SELECT text FROM dms WHERE user = d.user ORDER BY id DESC LIMIT 1) AS preview
      FROM dms d LEFT JOIN users u ON u.id = d.user GROUP BY d.user ORDER BY last DESC LIMIT 200`) });
  }
  ownerDm(url) {
    const user = String(url.searchParams.get("user") || "");
    const who = this.hub.one("SELECT id, nick FROM users WHERE id = ?", user);
    if (!who) return json({ error: "no such collector" }, 404);
    this.hub.sql.exec("UPDATE dms SET read = 1 WHERE user = ? AND owner = 0 AND read = 0", user);
    // their bell notes too (review-1 #8)
    this.hub.sql.exec("UPDATE notes SET read = 1 WHERE user = ? AND kind = 'dm' AND ref = ?", OWNER, user);
    this.touch(OWNER);
    return json({ user: who.id, nick: who.nick, messages: this.dmThread(user) });
  }
  async ownerSendDm(request) {
    const b = await request.json().catch(() => ({}));
    const who = this.hub.one("SELECT id, nick FROM users WHERE id = ?", String(b.to || ""));
    if (!who) return json({ error: "no such collector" }, 404);
    const text = block(b.text, 1500);
    if (!text) return json({ error: "empty message" }, 400);
    this.hub.sql.exec("INSERT INTO dms (user, owner, text, at) VALUES (?, 1, ?, ?)", who.id, text, Date.now());
    this.note(who.id, "dm", null, `Message from the developer: ${text.slice(0, 140)}`);
    return json({ ok: true, user: who.id, nick: who.nick, messages: this.dmThread(who.id) });
  }

  async handle(path, request, url, u) {
    const m = request.method;
    this.clean();
    if (path === "inbox" && m === "GET") return this.inbox(u, url);
    if (path === "inbox/read" && m === "POST") return this.readNotes(request, u);
    if (path === "bugs/thread" && m === "GET") return this.playerThread(url, u);
    if (path === "bugs/reply" && m === "POST") return this.playerReply(request, u);
    if (path === "bugs/file" && m === "POST") return this.upload(request, url, u);
    if (path === "bugs/file" && m === "GET") return this.file(url, u, false);
    if (path === "bugs/thanks" && m === "POST") return this.thanks(request, u);
    if (path === "bugs/seen" && m === "POST") return this.seen(request, u);
    if (path === "bugs/files-refused" && m === "POST") return this.filesRefused(request, u);
    if (path === "dm") return this.playerDm(request, u);
    if (!(u && u.owner)) return json({ error: "locked" }, 403);
    if (path === "owner/file" && m === "GET") return this.file(url, u, true);
    if (path === "owner/dms" && m === "GET") return this.ownerDms();
    if (path === "owner/dm" && m === "GET") return this.ownerDm(url);
    if (path === "owner/dm" && m === "POST") return this.ownerSendDm(request);
    if (path === "owner/bug/msg" && m === "POST") {
      const b = await request.json().catch(() => ({}));
      const bug = this.hub.one("SELECT id, user, title FROM bugs WHERE id = ?", Number(b.id) || 0);
      if (!bug) return json({ error: "no such ticket" }, 404);
      const id = this.devMsg(bug, b.text);
      if (!id) return json({ error: "empty message" }, 400);
      return json({ ok: true, msg: id, messages: this.thread(bug.id) });
    }
    if (path === "owner/bug/files" && m === "DELETE") {
      const b = await request.json().catch(() => ({}));
      return json({ ok: true, deleted: this.dropFiles(Number(b.id) || 0), messages: this.thread(Number(b.id) || 0) });
    }
    if (path === "owner/bug/seen" && m === "POST") {
      const b = await request.json().catch(() => ({}));
      this.hub.sql.exec("UPDATE bugs SET owner_seen = ? WHERE id = ?", Date.now(), Number(b.id) || 0);
      this.hub.sql.exec("UPDATE notes SET read = 1 WHERE user = ? AND ticket = ?", OWNER, Number(b.id) || 0);
      this.touch(OWNER);
      return json({ ok: true });
    }
    return json({ error: "not found" }, 404);
  }
}
Talk.ROUTES = new Set(["inbox", "inbox/read", "bugs/thread", "bugs/reply", "bugs/file", "bugs/thanks", "bugs/seen", "bugs/files-refused", "owner/bug/files", "dm",
  "owner/file", "owner/dms", "owner/dm", "owner/bug/msg", "owner/bug/seen"]);
