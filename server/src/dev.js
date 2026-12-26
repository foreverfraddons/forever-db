import { Tries, checkAdminKey } from "./guard.js";
// Dev portal: tester accounts and direct access to the addons' GitHub repositories.
//
// Accounts are made only by the owner, with his admin tool (Bearer ADMIN_KEY, or MOD_KEY when no ADMIN_KEY is set).
// Passwords are stored here as PBKDF2 hashes only. A tester signs in once from the sync app; the server then marks
// that app install as unlocked (users.dev), so the app never keeps a password or token and never asks again.
// Removing an account (or resetting its password) locks every install that used it.
//
//   POST /v1/dev/login     { name, password }                          (X-Install)
//   GET  /v1/dev/me                                                    (X-Install)
//   GET  /v1/dev/repos     repositories with their branches            (X-Install, unlocked)
//   GET  /v1/dev/commits   ?repo=&branch=   newest commits             (X-Install, unlocked)
//   GET  /v1/dev/head      ?repo=&branch=   newest commit id           (X-Install, unlocked)
//   GET  /v1/dev/zip       ?repo=&ref=<commit id>   the files, as zip  (X-Install, unlocked)
//   /v1/admin/devs  GET list, POST {name} add, POST /v1/admin/devs/reset {name}, POST /v1/admin/devs/remove {name}
//   /v1/admin/repos GET list, POST {repo, name} add, POST /v1/admin/repos/remove {repo}
const PBKDF2_ROUNDS = 100000;            // the most Workers allow
const DEFAULT_REPOS = [
  ["foreverfraddons/Questicus", "Questicus"],
  ["foreverfraddons/iNeed", "EyeKneed"],
  ["foreverfraddons/HealAssist", "HealAssist"],
];
// added after the list was seeded: each goes in once, so one the owner removes with his admin tool stays removed
const LATER_REPOS = [
  ["foreverfraddons/BOAB", "B.O.A.B."],
  ["foreverfraddons/Psst-", "Psst!"],
  ["foreverfraddons/AltOrders", "AltOrders"],
  ["foreverfraddons/WelcomeMat", "Welcome Mat"],
  ["foreverfraddons/ItemRightClickMenu", "ItemRightClickMenu"],
];
// changes to repos already in the list, each done once (Jeffrey 2026-12-25: the new addon names, Command Center out of the portal)
const REPO_RENAMES = [
  ["foreverfraddons/CCMessenger", "foreverfraddons/Psst-", "Psst!"],       // CC Messenger is Psst! (the repository was renamed on GitHub)
];
const REPO_NAMES = [
  ["foreverfraddons/Testerfr", "Guinea Pig"],                               // CC Tester is Guinea Pig
];
const REPO_REMOVED = ["foreverfraddons/CommandCenter"];
// what each addon is, shown on its card (Jeffrey 2026-12-26: "Provide a description of what each addon is in the dev portal").
// A repository not listed here shows its GitHub description instead.
const ABOUT = {
  "foreverfraddons/questicus": "A questing guide. It plans the quickest route through your quests for your level, shows one step at a time with waypoints and map info, and points out gear upgrades along the way.",
  "foreverfraddons/ineed": "An \"I need...\" button. Find the nearest repairs, food and water, innkeeper, banker, mailbox, flight master, stable master or your trainers, and get led there. It also has farming routes for herbs, ore and more.",
  "foreverfraddons/healassist": "Healing frames for party and raid: click a member to heal with the right spell and rank, cure buttons, debuffs, heal-over-time timers and a glow when they're in reach.",
  "foreverfraddons/everarrow": "The arrow that leads you to your objective, used by Questicus, EyeKneed and AltOrders. An arrow and a route line that take you around walls and up stairs; it also follows Questie, map pins or the game's own quest tracking.",
  "foreverfraddons/boab": "Bag of All Bags. All your bags in one window, sorted into boxes and tabs, with search, your bank from anywhere, the guild bank, your other characters' bags, currencies and gold.",
  "foreverfraddons/psst-": "Whispers and chats that work like a messenger app: pop-up chat windows or a full Messages tab in the chat box, a profile for each player and your history with them.",
  "foreverfraddons/altorders": "Work orders between your own characters. Send a crafting, farming or mailing order to the right alt, see who already has the materials, get led to farm or buy what's missing, and follow each order's progress.",
  "foreverfraddons/welcomemat": "A login and AFK screen laid over the game. Pick the information panels you want, move and style them, add music, camera turns and your character with an emote; share your layout with others.",
  "foreverfraddons/itemrightclickmenu": "Alt + right-click any item in your bags or in chat for a menu: open all, preview, link it, copy its name, Wowhead link, where it comes from, mark it unwanted, delete several, disenchant or pick a lock.",
  "foreverfraddons/testerfr": "For testers. The list of things to check in game for every addon: say whether each works, leave feedback, earn points. It syncs with ForeverDB Sync by itself.",
};
const about = (repo, gh) => String(ABOUT[String(repo).toLowerCase()] || (gh && gh.description) || "").replace(/\s+/g, " ").trim().slice(0, 400);
const CACHE_MS = 30000;

const json = (data, status = 200, extra = {}) =>
  new Response(JSON.stringify(data), { status, headers: Object.assign({ "content-type": "application/json" }, extra) });
const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "authorization, content-type",
  "access-control-allow-methods": "GET, POST, OPTIONS",
  "access-control-max-age": "86400",
};
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
function safeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let x = 0;
  for (let i = 0; i < a.length; i++) x |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return x === 0;
}
async function hashPassword(password, saltHex) {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
  const salt = new Uint8Array(saltHex.match(/../g).map((h) => parseInt(h, 16)));
  return hex(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations: PBKDF2_ROUNDS }, key, 256));
}
function newPassword() {
  // 4 groups of 5 from an alphabet without look-alikes: easy to read out to a tester
  const abc = "abcdefghjkmnpqrstuvwxyz23456789";
  const bytes = crypto.getRandomValues(new Uint8Array(20));
  let s = "";
  for (let i = 0; i < 20; i++) s += abc[bytes[i] % abc.length] + (i % 5 === 4 && i < 19 ? "-" : "");
  return s;
}
const cleanName = (s) => String(s || "").trim().replace(/[^\p{L}\p{N} _.\-]/gu, "").replace(/\s+/g, " ").slice(0, 24);
const repoOk = (r) => /^[A-Za-z0-9_.\-]+\/[A-Za-z0-9_.\-]+$/.test(r);
const refOk = (r) => /^[0-9a-f]{40}$/.test(r);
const branchOk = (b) => /^[A-Za-z0-9_.\-/]{1,100}$/.test(b) && !b.includes("..");

export class Dev {
  constructor(hub) {
    this.hub = hub;
    this.cache = new Map();
    this.tries = new Tries();       // sign-in attempts in time windows (old ones dropped - audit 2026-12-13 #3)
    const sql = hub.sql;
    sql.exec(`
      CREATE TABLE IF NOT EXISTS devs (name TEXT PRIMARY KEY, salt TEXT, hash TEXT, created INTEGER, last INTEGER);
      CREATE TABLE IF NOT EXISTS devrepos (repo TEXT PRIMARY KEY, name TEXT, added INTEGER);
    `);
    try { sql.exec("ALTER TABLE users ADD COLUMN dev TEXT"); } catch (e) { /* already there */ }
    if (!hub.one("SELECT COUNT(*) AS n FROM devrepos").n && !hub.one("SELECT 1 AS x FROM devrepos WHERE repo = '-'")) {
      for (const [repo, name] of DEFAULT_REPOS) sql.exec("INSERT OR IGNORE INTO devrepos (repo, name, added) VALUES (?, ?, ?)", repo, name, Date.now());
      sql.exec("INSERT OR IGNORE INTO devrepos (repo, name, added) VALUES ('-', 'seeded', ?)", Date.now());   // seed once only
    }
    const once = (key, fn) => { if (hub.one("SELECT 1 AS x FROM meta WHERE k = ?", key)) return; fn(); sql.exec("INSERT OR IGNORE INTO meta (k, v) VALUES (?, '1')", key); };
    for (const [from, to, name] of REPO_RENAMES) once("devrepo-renamed:" + from, () => {
      sql.exec("INSERT OR IGNORE INTO meta (k, v) VALUES (?, '1')", "devrepo:" + to);     // (one the owner removed stays removed)
      const old = hub.one("SELECT added FROM devrepos WHERE lower(repo) = lower(?)", from);
      if (!old) return;
      sql.exec("DELETE FROM devrepos WHERE lower(repo) = lower(?)", from);
      sql.exec("INSERT INTO devrepos (repo, name, added) VALUES (?, ?, ?) ON CONFLICT (repo) DO UPDATE SET name = excluded.name", to, name, old.added);
      sql.exec("INSERT OR IGNORE INTO meta (k, v) VALUES (?, '1')", "devrepo:" + to);
    });
    for (const [repo, name] of REPO_NAMES) once("devrepo-name:" + repo + ":" + name, () => sql.exec("UPDATE devrepos SET name = ? WHERE lower(repo) = lower(?)", name, repo));
    for (const repo of REPO_REMOVED) once("devrepo-removed:" + repo, () => sql.exec("DELETE FROM devrepos WHERE lower(repo) = lower(?)", repo));
    for (const [repo, name] of LATER_REPOS) {
      const key = "devrepo:" + repo;
      if (hub.one("SELECT 1 AS x FROM meta WHERE k = ?", key)) continue;
      if (!hub.one("SELECT 1 AS x FROM devrepos WHERE lower(repo) = lower(?)", repo)) sql.exec("INSERT INTO devrepos (repo, name, added) VALUES (?, ?, ?)", repo, name, Date.now());
      sql.exec("INSERT OR IGNORE INTO meta (k, v) VALUES (?, '1')", key);
    }
  }

  // ------------------------------------------------------------------ tester side
  devOf(u) {
    if (!u || !u.dev) return null;
    return this.hub.one("SELECT name FROM devs WHERE name = ?", u.dev) ? u.dev : null;
  }
  limited(key, max, windowMs) { return this.tries.hit(key, max, windowMs); }
  async login(request, u) {
    const b = await request.json().catch(() => ({}));
    const name = cleanName(b.name);
    const password = String(b.password || "");
    if (this.limited("u:" + u.id, 8, 15 * 60000)) return json({ error: "Too many tries - wait a few minutes." }, 429);
    const d = name && this.hub.one("SELECT * FROM devs WHERE lower(name) = lower(?)", name);
    // a name that doesn't exist: no hashing, just a short wait (the server's time matters more than the timing hint)
    if (!d) { await new Promise((r) => setTimeout(r, 25)); return json({ error: "That name and password don't match." }, 403); }
    // per name first: tries at one tester's name stop at 20 an hour and never reach the shared count, so nobody can
    // lock every tester out (review R-1 N3); the shared 120 a minute only caps the hashing for real names (audit #2)
    if (this.limited("n:" + d.name.toLowerCase(), 20, 60 * 60000)) return json({ error: "Too many tries - wait a few minutes." }, 429);
    if (this.limited("all", 120, 60000)) return json({ error: "Too many tries - wait a few minutes." }, 429);
    const hash = await hashPassword(password, d.salt);
    if (!safeEqual(hash, d.hash)) return json({ error: "That name and password don't match." }, 403);
    this.hub.sql.exec("UPDATE users SET dev = ? WHERE id = ?", d.name, u.id);
    this.hub.sql.exec("UPDATE devs SET last = ? WHERE name = ?", Date.now(), d.name);
    return json({ ok: true, dev: d.name });
  }

  // how many commits a branch has up to its newest one: the "update number" testers see (#123); it only grows
  async count(repo, sha) {
    const key = "count:" + repo + "@" + sha;
    const hit = this.cache.get(key);
    if (hit) return hit.data;
    const token = this.hub.env.GITHUB_TOKEN;
    const go = (auth) => fetch(`https://api.github.com/repos/${repo}/commits?sha=${sha}&per_page=1`, {
      headers: Object.assign({ accept: "application/vnd.github+json", "user-agent": "ForeverDB-Sync-server" }, auth ? { authorization: "Bearer " + auth } : {}),
    });
    let r = await go(token);
    if (token && (r.status === 401 || r.status === 403)) r = await go("");
    if (!r.ok) return null;
    const m = /[?&]page=(\d+)>;\s*rel="last"/.exec(r.headers.get("link") || "");
    const n = m ? Number(m[1]) : 1;
    this.cache.set(key, { at: Date.now(), data: n });           // a commit's number never changes
    return n;
  }
  async gh(path, ttl = CACHE_MS) {
    const hit = this.cache.get(path);
    if (hit && Date.now() - hit.at < ttl) return hit.data;
    const token = this.hub.env.GITHUB_TOKEN;
    const go = (auth) => fetch("https://api.github.com/" + path, {
      headers: Object.assign({ accept: "application/vnd.github+json", "user-agent": "ForeverDB-Sync-server" }, auth ? { authorization: "Bearer " + auth } : {}),
    });
    let r = await go(token);
    if (token && (r.status === 401 || r.status === 403)) r = await go("");
    if (!r.ok) {
      if (hit) return hit.data;                    // GitHub busy: the last answer is better than none
      throw new Error("GitHub answered " + r.status + " for " + path.split("?")[0]);
    }
    const data = await r.json();
    this.cache.set(path, { at: Date.now(), data });
    if (this.cache.size > 300) this.cache.delete(this.cache.keys().next().value);
    return data;
  }
  repoList() { return this.hub.rows("SELECT repo, name FROM devrepos WHERE repo <> '-' ORDER BY added"); }
  known(repo) { return repoOk(repo) && !!this.hub.one("SELECT 1 AS x FROM devrepos WHERE repo = ?", repo); }

  async repos() {
    const out = [];
    for (const { repo, name } of this.repoList()) {
      try {
        const info = await this.gh("repos/" + repo, 5 * 60000);
        const branches = await this.gh("repos/" + repo + "/branches?per_page=30");
        out.push({ repo, name, about: about(repo, info), branch: info.default_branch, private: !!info.private, url: info.html_url, pushed: info.pushed_at,
          branches: branches.map((b) => ({ name: b.name, sha: b.commit && b.commit.sha })) });
      } catch (e) {
        out.push({ repo, name, about: about(repo), error: String(e.message || e) });
      }
    }
    return out;
  }
  async commits(url) {
    const repo = url.searchParams.get("repo") || "", branch = url.searchParams.get("branch") || "";
    if (!this.known(repo) || !branchOk(branch)) return json({ error: "unknown repository or branch" }, 400);
    const list = await this.gh(`repos/${repo}/commits?sha=${encodeURIComponent(branch)}&per_page=15`);
    const top = list.length ? await this.count(repo, list[0].sha) : null;
    return json({ commits: list.map((c, i) => ({ sha: c.sha, number: top ? top - i : null, message: String(c.commit.message || "").split("\n")[0].slice(0, 160),
      author: (c.commit.author && c.commit.author.name) || "", at: c.commit.author && c.commit.author.date })) });
  }
  async head(url) {
    const repo = url.searchParams.get("repo") || "", branch = url.searchParams.get("branch") || "";
    if (!this.known(repo) || !branchOk(branch)) return json({ error: "unknown repository or branch" }, 400);
    const c = await this.gh(`repos/${repo}/commits/${encodeURIComponent(branch)}`);
    return json({ sha: c.sha, number: await this.count(repo, c.sha), message: String(c.commit.message || "").split("\n")[0].slice(0, 160), at: c.commit.author && c.commit.author.date });
  }
  async zip(url) {
    const repo = url.searchParams.get("repo") || "", ref = url.searchParams.get("ref") || "";
    if (!this.known(repo) || !refOk(ref)) return json({ error: "unknown repository or commit" }, 400);
    const token = this.hub.env.GITHUB_TOKEN;
    const go = (auth) => fetch(`https://api.github.com/repos/${repo}/zipball/${ref}`, {
      headers: Object.assign({ "user-agent": "ForeverDB-Sync-server" }, auth ? { authorization: "Bearer " + auth } : {}), redirect: "follow",
    });
    let r = await go(token);
    if (token && (r.status === 401 || r.status === 403 || r.status === 404)) r = await go("");
    if (!r.ok) return json({ error: "GitHub answered " + r.status }, 502);
    return new Response(r.body, { headers: { "content-type": "application/zip" } });
  }

  async handle(path, request, url, u) {
    const method = request.method;
    if (path === "dev/login" && method === "POST") return this.login(request, u);
    const dev = this.devOf(u);
    if (path === "dev/me") return json({ dev });
    if (!dev) return json({ error: "locked" }, 403);
    if (path === "dev/repos") return json({ dev, repos: await this.repos() });
    if (path === "dev/commits") return this.commits(url);
    if (path === "dev/head") return this.head(url);
    if (path === "dev/zip") return this.zip(url);
    return json({ error: "not found" }, 404);
  }

  // ------------------------------------------------------------------ the owner's admin tool
  async admin(path, request) {
    const auth = (request.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
    // shared with owner/login: wrong keys limited for everyone, the right one always gets in (audit #10, #11)
    const k = checkAdminKey(this.hub, auth);
    if (!k.ok) {
      if (k.short) return json({ error: "the server's admin key is too short (24 characters at least) - set a longer SYNC_ADMIN_KEY" }, 503, CORS);
      if (k.limited) return json({ error: "too many wrong keys - wait a minute" }, 429, CORS);
      await new Promise((r) => setTimeout(r, 400));
      return json({ error: "wrong admin key" }, 403, CORS);
    }
    const b = request.method === "POST" ? await request.json().catch(() => ({})) : {};
    const sql = this.hub.sql;
    const devs = () => this.hub.rows(`SELECT d.name AS name, d.created AS created, d.last AS last,
      (SELECT COUNT(*) FROM users u WHERE u.dev = d.name) AS devices FROM devs d ORDER BY d.created`);
    const out = (data, status) => json(data, status, CORS);
    if (path === "admin/devs" && request.method === "GET") return out({ devs: devs(), repos: this.repoList() });
    if (path === "admin/devs" && request.method === "POST") {
      const name = cleanName(b.name);
      if (name.length < 2) return out({ error: "A name needs 2 to 24 letters or numbers." }, 400);
      if (this.hub.one("SELECT 1 AS x FROM devs WHERE lower(name) = lower(?)", name)) return out({ error: "That name is taken." }, 409);
      const password = newPassword(), salt = hex(crypto.getRandomValues(new Uint8Array(16)));
      sql.exec("INSERT INTO devs (name, salt, hash, created) VALUES (?, ?, ?, ?)", name, salt, await hashPassword(password, salt), Date.now());
      return out({ ok: true, name, password, devs: devs() });
    }
    if (path === "admin/devs/reset" && request.method === "POST") {
      const d = this.hub.one("SELECT name FROM devs WHERE name = ?", String(b.name || ""));
      if (!d) return out({ error: "No such tester." }, 404);
      const password = newPassword(), salt = hex(crypto.getRandomValues(new Uint8Array(16)));
      sql.exec("UPDATE devs SET salt = ?, hash = ? WHERE name = ?", salt, await hashPassword(password, salt), d.name);
      sql.exec("UPDATE users SET dev = NULL WHERE dev = ?", d.name);               // signed-in apps must sign in again
      return out({ ok: true, name: d.name, password, devs: devs() });
    }
    if (path === "admin/devs/remove" && request.method === "POST") {
      const name = String(b.name || "");
      sql.exec("DELETE FROM devs WHERE name = ?", name);
      sql.exec("UPDATE users SET dev = NULL WHERE dev = ?", name);
      return out({ ok: true, devs: devs() });
    }
    if (path === "admin/repos" && request.method === "POST") {
      const repo = String(b.repo || "").trim().replace(/^https:\/\/github\.com\//, "").replace(/\.git$/, "").replace(/\/+$/, "");
      if (!repoOk(repo)) return out({ error: "Write it as owner/repository, e.g. foreverfraddons/Questicus." }, 400);
      const name = cleanName(b.name) || repo.split("/")[1];
      sql.exec("INSERT INTO devrepos (repo, name, added) VALUES (?, ?, ?) ON CONFLICT (repo) DO UPDATE SET name = excluded.name", repo, name, Date.now());
      return out({ ok: true, repos: this.repoList() });
    }
    if (path === "admin/repos/remove" && request.method === "POST") {
      sql.exec("DELETE FROM devrepos WHERE repo = ? AND repo <> '-'", String(b.repo || ""));
      return out({ ok: true, repos: this.repoList() });
    }
    return out({ error: "not found" }, 404);
  }
}
export { CORS };
