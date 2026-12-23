"""Weekly checkup / cleanup of the data that comes in from other players (DBCollector and in-game relays).

  python tools/comb.py --incoming incoming --db forever.json.gz --fixes fixes.json --out combed --report COMB.md

How it fits in (user, 2026-12-06): nothing DBCollector sends goes into a release before it has been combed.
  - build.py keeps every DBCollectorData recording and every relayed sender in incoming/ (never in recorded/)
    and leaves them out of the database.
  - Once a week this tool checks everything in incoming/ against the published database and writes what
    survived to combed/. Only combed/ goes into the build.
  - incoming/ is never edited, so nothing is lost: an entry that's held this week is checked again next week
    (with everything that came in since), and a wrongly removed entry comes back once fixes.json says so.

Three outcomes per entry:
  ok       goes to combed/ (and from there into the next release)
  held     looks unusual - waits until CONFIRM different senders report the same thing (or a trusted sender)
  removed  impossible / fake (bad numbers, links or spam in names, never-in-game items, out-of-map spots ...)
A sender with JUNK_MIN or more removed entries making up JUNK_SHARE of everything it sent is blocked whole.
fixes.json: "combtrust" = senders whose held entries pass (the user's own accounts), "combblock" = senders
always blocked. A sender is the account hash of a dbc-<hash>-e<n> file, or the relay hash of a relayed player.
"""
import argparse, gzip, hashlib, json, os, re, sys, glob, datetime, time
from collections import defaultdict

CONFIRM = 2            # different senders that must report an unusual entry before it's kept
JUNK_MIN = 10          # removed entries before a sender can be blocked whole ...
JUNK_SHARE = 0.3       # ... when they're at least this share of what it sent
MAX_ID = 9999999
MAX_LEVEL = 63
MAX_KILLS = 50000      # corpses in one recording
LOOTW_WEEKS = 5        # (v8) weekly loot tallies kept (the collector keeps 5)
MAX_PER_CORPSE = 20    # one item per corpse (stacks included)
MAX_PRICE = 100000000  # 10,000 gold
MAX_STACK = 1000
MAX_GOLD_AVG = 500000  # 50 gold per kill
PRICE_GAP = 100       # vendor price this many times above / below the item's own price is unusual
ILVL_GAP = 15          # item level this far above the creature's level is unusual for a drop
SPOT_MAX = 400
HZ_FAR = 60            # yd: a player standing this far from every known spawn of what they talked to is unusual
DG_INST, DG_ROOMS, DG_KEYS, DG_GO = 200, 120, 200, 400   # dungeon rooms (nav.dg): instances, rooms, landmarks a room, joins
TABLES = ("loot", "skinl", "gold", "vend", "svc", "qst", "npc", "obj", "item", "sp", "de",
          "ftime", "zcross", "walls", "fpath", "zbord", "zcrossDel", "floors", "links", "resp",   # EverArrow's ("nav")
          "drun", "kxp",                                                                          # dungeon runs, XP per kill
          "gift",                                                                                 # gossip hand-overs (v7)
          "lootw",                                                                                # weekly loot tallies (v8)
          "hz",                                                                                   # where players stood to interact (EverArrow r62)
          "dg",                                                                                   # dungeon rooms: landmarks, doors, joins (EverArrow r83)
          "froute",                                                                               # farming loops set by hand (EyeKneed r70)
          "ship",                                                                                 # boat / zeppelin rides timed (EverArrow r92)
          "npcok", "npcmiss", "nspawn")                                                           # NPCs seen / not there / at a new spot (EverArrow r95)
NAV = ("walls", "fpath", "zbord", "zcross", "zcrossDel", "ftime", "floors", "links", "resp", "hz", "dg", "froute", "ship",
       "npcok", "npcmiss", "nspawn")   # what EverArrow's nav
                                                                       # shares (avoid / pathk / trail are personal)
OWN_ONLY = ("walls", "fpath", "zbord", "zcrossDel", "floors", "links", "froute")   # bend roads: only from the user's accounts
RELAY_Q = ("resp", "nspawn", "zcross", "osummon")       # Questicus relays

TEST_NPC = re.compile(r"(^World .*Trainer$)|\[(UNUSED|PH)\]|\bUNUSED\b|Placeholder|\btest\b|\bDEBUG\b|\bDebug\b"
                      r"|Only GM can see it|\bDNT\b", re.I)
SPAM = re.compile(r"https?:|www\.|\.(com|net|org|gg|io|ru|cn|xyz)\b|discord|twitch\.tv|\|[cHTKrA]|[<>{}\\]|"
                  r"\b(gold|wts|wtb|buy|sell|cheap|boost)\b.*\b(gold|www|com|site|cheap|fast)\b", re.I)


def load_db(path):
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def as_dict(v):
    if isinstance(v, list):
        return {str(i + 1): x for i, x in enumerate(v)}
    return v if isinstance(v, dict) else {}


def as_list(v):
    if isinstance(v, dict):
        return [v[k] for k in sorted(v, key=lambda k: int(k) if str(k).isdigit() else 0)]
    return v if isinstance(v, list) else []


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


DG_TEXT = re.compile(r"[^\x00-\x1f\x7f|]{1,64}")


def dg_text(v):
    """a room name / landmark name the game could show (nav.dg): 1-64 characters, no control characters or "|" escapes"""
    return isinstance(v, str) and v == v.strip() and bool(DG_TEXT.fullmatch(v))


def dg_key(k):
    """a nav.dg landmark: c<npc id> / o<object id> (looted), n:<name> (boss fight / NPC talked to), q:<objective>"""
    k = str(k)
    if re.fullmatch(r"[co][1-9]\d{0,6}", k):
        return True
    return k[:2] in ("n:", "q:") and dg_text(k[2:])


def dg_n(n):
    return num(n) and 1 <= n <= 100000 and n == int(n)      # (range first: inf / NaN never reach int())


SHIP_ROUTES, SHIP_RIDES = 60, 2000     # nav.ship: routes, rides a route of one player (incoming/ adds up their last 20s)
SHIP_FROM, SHIP_WEEK = 1793000000, 7 * 86400     # a ride: from shortly before Forever's launch on; "at" to "s" at most a week


NPC_SPOTS, MISS_CODES = 400, 60        # npcok / npcmiss / nspawn: spots an NPC (added up over uploads); characters of one sender


def world_spot(i, x, y):
    return num(i) and 0 <= i < 100000 and i == int(i) and num(x) and num(y) and abs(x) < 40000 and abs(y) < 40000


def realm_code(v):
    """a realm in nav.ship -> "#" + 8 hex digits: only "the same realm or not" is needed, so no text of a player's ships"""
    v = str(v)
    return v if re.fullmatch(r"#[0-9a-f]{8}", v) else "#" + hashlib.sha256(v.encode("utf-8", "replace")).hexdigest()[:8]


def ship_ride(e, now=None):
    """one timed ride (nav.ship, R-12) -> [s, w, m, realm, at], None when it can't be one. s = server time in ms a round
    started, w = give or take ms, m = marks passed, at = when it was written down (s)"""
    e = as_dict(e)
    s, w, m, at, realm = e.get("s"), e.get("w"), e.get("m"), e.get("at"), e.get("realm")
    now = time.time() if now is None else now
    if not (num(s) and SHIP_FROM * 1000 <= s <= (now + 2 * 86400) * 1000 and num(w) and 0 <= w <= 60000
            and num(m) and 2 <= m <= 1000 and num(at) and SHIP_FROM <= at <= now + 2 * 86400 and abs(at - s / 1000) <= SHIP_WEEK):
        return None
    if not (dg_text(realm) and ";" not in realm):
        return None
    return [int(s), int(w), int(m), realm_code(realm), int(at)]


def good_id(v):
    try:
        v = int(str(v))
    except ValueError:
        return None
    return v if 0 < v <= MAX_ID else None


def good_key(k):
    """c:123 / o:123 / c123 -> ('c', 123)"""
    m = re.fullmatch(r"([cogi]):?(\d+)", str(k))
    return (m.group(1), int(m.group(2))) if m and 0 < int(m.group(2)) <= MAX_ID else None


def good_text(s, n=80):
    return isinstance(s, str) and 0 < len(s.strip()) <= n and not any(ord(c) < 32 for c in s) and not SPAM.search(s)


def sender_of(name):
    """file stem -> sender: relay hash, else the account hash of dbc-<hash>-e<n> / rec-<hash> / qrec-<hash>.
    A sync-app upload dbc-u<user>x<collector>-e<n> is its user: one person is one sender, however many
    collector ids (accounts, PCs) they upload from (audit 2026-12-13)."""
    stem = os.path.basename(name).rsplit(".", 1)[0]
    if "-relay-" in stem:
        return "relay-" + stem.split("-relay-", 1)[1].split(".", 1)[0]
    m = re.match(r"dbc-([uv][0-9a-f]{12,20})x[0-9a-z]+-e\d+", stem)
    if m:
        return m.group(1)
    m = re.match(r"(?:dbc|q?rec)-([0-9a-zA-Z]+)", stem)
    return m.group(1) if m else stem


class Comb:
    def __init__(self, db, fixes):
        self.db = db
        self.trust = set(map(str, fixes.get("combtrust") or []))
        self.block = set(map(str, fixes.get("combblock") or []))
        self.nyi = set((db.get("nyi") or {}).keys())
        self.umap = set((db.get("umap") or {}).keys())
        self.npc_names = {(r[0] or "").lower() for r in (db.get("npc") or {}).values() if isinstance(r, list) and r}
        self.votes = defaultdict(set)     # what each unusual entry is: senders that reported it
        self.maps, self.found = None, defaultdict(set)      # nspawn: map rows; (npc, continent) -> {(x, y, sender)}
        self.inc_items, self.inc_npcs = set(), set()
        self.log = []                     # (outcome, sender, table, key, reason)

    def trusted(self, s):
        """a combtrust entry is a sender id or the start of one (a sync-app user "u<user hash>" covers every
        collector id that user's PC uploads). Relayed copies are never trusted: a relay key comes from whoever
        carried it (audit 2026-12-13)."""
        if s.startswith("relay-"):
            return False
        return any(s == t or (len(t) >= 8 and s.startswith(t)) for t in self.trust)

    # ---- what the database says
    def dbrow(self, t, k):
        return (self.db.get(t) or {}).get(str(k))

    def npc_level(self, nid, files):
        r = self.dbrow("npc", nid)
        if isinstance(r, list) and len(r) > 3 and num(r[3]):
            return r[3]
        for _, _, data in files:
            r = as_dict(data.get("npc")).get(str(nid))
            r = as_list(r)
            if len(r) > 2 and num(r[2]):
                return r[2]
        return None

    # ---- pass 1: who reports which unusual entry (votes), pass 2: decide
    def unusual(self, t, k, sig, sender):
        """an entry that needs CONFIRM senders; returns True while it's still waiting"""
        key = (t, str(k), json.dumps(sig, sort_keys=True))
        self.votes[key].add(sender)
        return key

    def ok_vote(self, key, sender):
        """trusted, or CONFIRM different senders. Relayed copies count as one sender between them: one upload can
        carry any number of made-up relay ids (audit 2026-12-13)."""
        if self.trusted(sender):
            return True
        v = self.votes[key]
        direct = {x for x in v if not x.startswith("relay-")}
        return len(direct) + (1 if len(v) > len(direct) else 0) >= CONFIRM

    def ok_rename(self, key, sender):
        """a name / title that differs from the database's: only the owner's own recordings change it. Others'
        clients may run in another language (2026-12-13: two German collectors made Silk Cloth "Seidenstoff")"""
        return self.trusted(sender)

    def run(self, files):
        """files: [(name, var, data)] -> {name: combed data}, per-sender stats"""
        for _, _, data in files:
            self.inc_items |= {str(k) for k in as_dict(data.get("item"))}
            self.inc_npcs |= {str(k) for k in as_dict(data.get("npc"))}
        # a collector's relayed copy (dbc-relay-<id>) is left out when that collector's own upload is here: the
        # same findings would count twice (audit 2026-12-13)
        own = {str(d.get("id")) for n, v, d in files if v == "DBCollectorData" and isinstance(d, dict) and d.get("id")}
        dup = {n for n, v, d in files if re.match(r"dbc-relay-(\w+)", os.path.basename(n))
               and re.match(r"dbc-relay-(\w+)", os.path.basename(n)).group(1) in own}
        files = [f for f in files if f[0] not in dup]
        out, stats = {}, defaultdict(lambda: {"ok": 0, "held": 0, "removed": 0})
        for n in dup:
            out[n] = None
        for vote_pass in (True, False):
            self.log = []
            stats.clear()
            for name, var, data in files:
                s = sender_of(name)
                self.vote_pass = vote_pass
                out[name] = self.file(name, var, data, s, stats[s])
        # blocked senders: everything they sent goes, and their held / removed lines say why
        blocked = set()
        for s, st in stats.items():
            total = st["ok"] + st["held"] + st["removed"]
            if s in self.block or (st["removed"] >= JUNK_MIN and st["removed"] >= JUNK_SHARE * total):
                blocked.add(s)
        for name in list(out):
            if sender_of(name) in blocked:
                out[name] = None
        return out, stats, blocked

    def note(self, outcome, s, t, k, why, st):
        st[outcome] += 1
        if outcome != "ok" and not self.vote_pass:
            self.log.append((outcome, s, t, str(k), why))

    def file(self, name, var, data, s, st):
        keep = {}
        relay_q = var == "QuesticusCollect"
        for t, v in data.items():
            if t in ("recent", "pend", "rpend", "relay", "relayAck", "sink", "ahseen", "runCur", "cleared", "peers",
                     "installSaid", "installAt"):   # the collector's own state
                continue
            if t in ("ah", "ahsold", "ahscan"):         # auction house: checked and archived by tools/economy.py
                continue
            if t in ("v", "id", "epoch", "saved", "build", "t", "on", "asked", "hub"):
                keep[t] = v
                continue
            if relay_q:
                if t in RELAY_Q:
                    keep[t] = self.relay_table(t, v, s, st)
                continue
            fn = getattr(self, "t_" + t, None)
            if t not in TABLES or fn is None:
                self.note("removed", s, t, "*", "not a DBCollector table", st)
                continue
            try:
                res = fn(as_dict(v), s, st)
            except Exception as e:        # one odd table never stops the checkup for everyone (review, R-7)
                self.note("removed", s, t, "*", "couldn't be checked (%s)" % type(e).__name__, st)
                continue
            if res is not None:
                keep[t] = res
        return keep

    # ---- EverArrow's pathing (nav)
    def own(self, t, tbl, s, st):
        """walls, flight paths, zone borders, removed crossings: only from the user's own accounts (combtrust) -
        a stranger's wall could close a road for everyone. Others' wait (held) and are never used."""
        if self.trusted(s):
            self.note("ok", s, t, "*", "", st)
            return tbl
        self.note("held", s, t, "*", "%d entries - %s only from your own accounts (fixes.json combtrust)" % (len(tbl), t), st)
        return None

    def t_walls(self, tbl, s, st):
        return self.own("walls", tbl, s, st)

    def t_fpath(self, tbl, s, st):
        return self.own("fpath", tbl, s, st)

    def t_froute(self, tbl, s, st):
        return self.own("froute", tbl, s, st)

    def t_zbord(self, tbl, s, st):
        return self.own("zbord", tbl, s, st)

    def t_zcrossDel(self, tbl, s, st):
        return self.own("zcrossDel", tbl, s, st)

    def t_floors(self, tbl, s, st):
        return self.own("floors", tbl, s, st)

    def t_links(self, tbl, s, st):
        return self.own("links", tbl, s, st)

    def t_hz(self, tbl, s, st):
        """where the player stood (and how high) to talk to / loot / use an NPC or object (EverArrow r62, R-4):
        {"c123" / "o45": [{i, x, y, z, s, m, sub, ind, n, t}, ...]} - from anyone, checked: real keys, world yards in
        range, heights a world can have, at most 16 spots a key. A spot far from every known spawn of an NPC / object
        the database places on that continent is held until a second player reports it (a moved or new spawn)."""
        out = {}
        spw = self.db.get("spw") or {}
        for k, lst in tbl.items():
            k = str(k)
            if not re.fullmatch(r"[co]\d+", k):
                self.note("removed", s, "hz", k, "not an npc / object key", st)
                continue
            keep = []
            for e in as_list(lst)[:16]:
                e = as_dict(e)
                i, x, y, z = e.get("i"), e.get("x"), e.get("y"), e.get("z")
                n = e.get("n") if num(e.get("n")) else 1
                if not (num(i) and 0 <= i < 100000 and num(x) and num(y) and num(z) and abs(x) < 40000 and abs(y) < 40000
                        and -3000 < z < 3000 and 1 <= n <= 100000):
                    self.note("removed", s, "hz", k, "impossible spot %r" % ({a: e.get(a) for a in "ixyz"},), st)
                    continue
                spots = [r for r in as_list(spw.get(k)) if isinstance(r, list) and len(r) >= 3 and r[0] == int(i)]
                if spots:
                    far = min(((x - r[j]) ** 2 + (y - r[j + 1]) ** 2) ** 0.5
                              for r in spots for j in range(1, len(r) - 1, 2)) > HZ_FAR
                    if far and not self.trusted(s):
                        vk = self.unusual("hz", "%s@%d,%d,%d" % (k, i, round(x / 10), round(y / 10)), 1, s)
                        if not self.ok_vote(vk, s):
                            self.note("held", s, "hz", k, "stood %d yd from every known spawn (needs %d players)" % (HZ_FAR, CONFIRM), st)
                            continue
                row = {"i": int(i), "x": round(float(x), 1), "y": round(float(y), 1), "z": round(float(z), 1), "n": int(n)}
                for a, ok in (("s", lambda v: v in ("floor", "lift")), ("m", lambda v: num(v) and 0 < v < 100000),
                              ("ind", lambda v: v is True), ("t", num)):
                    if ok(e.get(a)):
                        row[a] = e[a]
                if isinstance(e.get("sub"), str) and 0 < len(e["sub"]) <= 64:
                    row["sub"] = e["sub"]
                keep.append(row)
            if keep:
                out[k] = keep
                self.note("ok", s, "hz", k, "", st)
        return out or None

    # ---- who is really there (EverArrow r95, R-14)
    def npc_known(self, k, t, s, st):
        """is it an NPC of the database? One it doesn't have (yet) is left out quietly: that's no junk of the sender's"""
        k = str(k)
        npcs = self.db.get("npc") or {}
        if not re.fullmatch(r"c[1-9]\d{0,6}", k):
            self.note("removed", s, t, k, "not an NPC", st)
            return False
        return not npcs or k[1:] in npcs or int(k[1:]) in npcs

    def t_npcok(self, tbl, s, st):
        """NPCs a player saw: {"c123": [[i, x, y, near], ...]} (near: stood by him, else seen from up to ~80 yd) - from
        anyone: it only ever keeps a spot (npcgone), it never makes one."""
        out = {}
        for k, lst in tbl.items():
            if not self.npc_known(k, "npcok", s, st):
                continue
            rows = []
            for e in as_list(lst)[:NPC_SPOTS]:
                e = as_dict(e)
                i, x, y = e.get("1"), e.get("2"), e.get("3")
                if world_spot(i, x, y):
                    rows.append([int(i), int(round(x)), int(round(y))] + ([1] if e.get("4") else []))
            if rows:
                out[str(k)] = rows
                self.note("ok", s, "npcok", k, "", st)
            else:
                self.note("removed", s, "npcok", k, "no real spot", st)
        return out or None

    def t_npcmiss(self, tbl, s, st):
        """NPCs a player didn't find: {"c123" / "f<flight node>": {"i:x:y": {character code: time}}} - from anyone, checked.
        The build only believes MISS_CHARS different characters of MISS_SENDERS senders, and any sighting beats them."""
        out, codes = {}, set()
        nodes = self.db.get("taxi") or {}
        now = time.time()
        for k, spots in tbl.items():
            k = str(k)
            if re.fullmatch(r"f[1-9]\d{0,4}", k):
                if nodes and k[1:] not in nodes:
                    continue
            elif not self.npc_known(k, "npcmiss", s, st):
                continue
            row = {}
            for sp, marks in list(as_dict(spots).items())[:NPC_SPOTS]:
                m = re.fullmatch(r"(\d{1,5}):(-?\d{1,5}):(-?\d{1,5})", str(sp))
                if not (m and world_spot(*map(int, m.groups()))):
                    continue
                keep = {}
                for c, t in as_dict(marks).items():
                    if re.fullmatch(r"[0-9a-f]{6,16}", str(c)) and num(t) and SHIP_FROM <= t <= now + 2 * 86400 \
                            and (c in codes or len(codes) < MISS_CODES):
                        codes.add(c)
                        keep[str(c)] = int(t)
                if keep:
                    row[str(sp)] = keep
            if row:
                out[k] = row
                self.note("ok", s, "npcmiss", k, "", st)
            else:
                self.note("removed", s, "npcmiss", k, "no real spot / mark", st)
        return out or None

    def t_nspawn(self, tbl, s, st):
        """NPCs talked to more than 30 yd from every known spot: {"c123": [{i, x, y, t, m, mx, my}, ...]}. One that isn't
        near a spot of the server databases (spwz, HZ_FAR - not spw, which has players' earlier spots in it: one player
        could walk an NPC anywhere) waits for a second player who found it within 30 yd, unless the sender is trusted."""
        from features import map_rows, map_world
        out = {}
        spwz = self.db.get("spwz") or {}
        if self.maps is None:
            self.maps = map_rows(self.db)
        for k, lst in tbl.items():
            if not self.npc_known(k, "nspawn", s, st):
                continue
            keep = []
            for e in as_list(lst)[:NPC_SPOTS]:
                e = as_dict(e)
                i, x, y = e.get("i"), e.get("x"), e.get("y")
                if not world_spot(i, x, y):
                    self.note("removed", s, "nspawn", k, "impossible spot", st)
                    continue
                known = any((x - r[j]) ** 2 + (y - r[j + 1]) ** 2 <= HZ_FAR ** 2 for r in as_list(spwz.get(str(k)))
                            if isinstance(r, list) and r and r[0] == int(i) for j in range(1, len(r) - 2, 3))
                if not known and not self.trusted(s):
                    found = self.found[(str(k), int(i))]
                    found.add((x, y, s))
                    if len({p[2] for p in found if (p[0] - x) ** 2 + (p[1] - y) ** 2 <= 900}) < CONFIRM:
                        self.note("held", s, "nspawn", k, "stood %d yd from every known spawn (needs %d players)" % (HZ_FAR, CONFIRM), st)
                        continue
                row = {"i": int(i), "x": int(round(x)), "y": int(round(y))}
                if num(e.get("t")) and 0 < e["t"] < 1e11:
                    row["t"] = int(e["t"])
                if num(e.get("m")) and 0 < e["m"] < 100000 and (not self.umap or str(int(e["m"])) in self.umap) \
                        and all(num(e.get(c)) and 0 <= e[c] <= 1000 for c in ("mx", "my")):
                    w = map_world(self.maps, int(e["m"]), e["mx"], e["my"])       # (the same spot, or it's left out)
                    if w and w[0] == int(i) and (w[1] - x) ** 2 + (w[2] - y) ** 2 <= 20 ** 2:
                        row.update(m=int(e["m"]), mx=int(e["mx"]), my=int(e["my"]))
                keep.append(row)
            if keep:
                out[str(k)] = keep
                self.note("ok", s, "nspawn", k, "", st)
        return out or None

    def t_ship(self, tbl, s, st):
        """boat / zeppelin rides timed by EverArrow (r92, R-12): {"<spf.Routes id>": [{s, w, m, realm, at}, ...]} - from
        anyone, checked: a route the database has, times since launch and not ahead, at most SHIP_RIDES a route."""
        routes = ((self.db.get("spf") or {}).get("Routes")) or {}
        out = {}
        for k, lst in list(tbl.items())[:SHIP_ROUTES]:
            if not re.fullmatch(r"\d{1,6}", str(k)) or (routes and str(k) not in routes):
                self.note("removed", s, "ship", k, "not a boat / zeppelin route", st)
                continue
            rides = [ship_ride(e) for e in as_list(lst)]
            if not all(rides):
                self.note("removed", s, "ship", k, "%d rides with impossible times" % rides.count(None), st)
            keep = sorted({(r[3], r[0]): r for r in rides if r}.values(), key=lambda r: (r[0], r[3]))[-SHIP_RIDES:]
            if keep:
                out[str(k)] = [dict(zip(("s", "w", "m", "realm", "at"), r)) for r in keep]
                self.note("ok", s, "ship", k, "", st)
        return out or None

    def t_dg(self, tbl, s, st):
        """dungeon rooms (EverArrow r83, R-7): {"<instance map id>": {at = {[room] = {[landmark] = n}}, go = {["A>B"] = n},
        door = {[room] = n}}} - from anyone, checked: a real map id, room names the game could show (1-64 characters,
        no control characters or "|" escapes), landmark keys c<npc> / o<object> / n:<name> / q:<objective>, counts
        1-100000, at most DG_INST instances, DG_ROOMS rooms, DG_KEYS landmarks a room, DG_GO joins. What ships is
        decided by the build (2+ players, or 3+ times when every text in it is a name the game has)."""
        out = {}
        for inst, e in list(tbl.items())[:DG_INST]:
            if not (re.fullmatch(r"\d{1,5}", str(inst)) and 0 < int(inst) < 100000):
                self.note("removed", s, "dg", inst, "not a map id", st)
                continue
            e = as_dict(e)
            row, bad = {}, 0
            at = {}
            for room, keys in list(as_dict(e.get("at")).items())[:DG_ROOMS]:
                if not dg_text(room):
                    bad += 1
                    continue
                ks = {}
                for k, n in list(as_dict(keys).items())[:DG_KEYS]:
                    if dg_key(k) and dg_n(n):
                        ks[str(k)] = int(n)
                    else:
                        bad += 1
                if ks:
                    at[str(room)] = ks
            go = {}
            for k, n in list(as_dict(e.get("go")).items())[:DG_GO]:
                a, sep, b = str(k).partition(">")
                if sep and dg_text(a) and dg_text(b) and a != b and ">" not in b and dg_n(n):
                    go[str(k)] = int(n)
                else:
                    bad += 1
            door = {}
            for room, n in list(as_dict(e.get("door")).items())[:DG_ROOMS]:
                if dg_text(room) and dg_n(n):
                    door[str(room)] = int(n)
                else:
                    bad += 1
            for t, v in (("at", at), ("go", go), ("door", door)):
                if v:
                    row[t] = v
            if bad:
                self.note("removed", s, "dg", inst, "%d entries that aren't room names / landmarks / counts" % bad, st)
            if row:
                out[str(int(inst))] = row
                self.note("ok", s, "dg", inst, "", st)
        return out or None

    def t_resp(self, tbl, s, st):
        """respawn times {"c123" / "o456": {s = sum of seconds, n = measurements, t}} - from anyone: 10-3600 s on
        average; a stranger's needs 3+ measurements, or to be within 50% of the database's, or a second player"""
        out = {}
        known = self.db.get("resp") or {}
        for k, e in tbl.items():
            e = as_dict(e)
            n, tot = e.get("n"), e.get("s")
            if not re.fullmatch(r"[co]\d+", str(k)) or not num(n) or not num(tot) or not 1 <= n <= 1000 \
                    or not 10 <= tot / n <= 3600:
                self.note("removed", s, "resp", k, "impossible respawn %r" % (e,), st)
                continue
            avg = tot / n
            ref = known.get(str(k))
            if not self.trusted(s) and n < 3 and not (num(ref) and abs(avg - ref) <= 0.5 * ref):
                vk = self.unusual("resp", k, int(round(avg / 30.0)), s)          # ~30 s buckets
                if not self.ok_vote(vk, s):
                    self.note("held", s, "resp", k, "%d s from %d timing(s) (needs 3, or %d players)" % (avg, n, CONFIRM), st)
                    continue
            out[str(k)] = {"s": float(tot), "n": int(n)}
            self.note("ok", s, "resp", k, "", st)
        return out

    def t_zcross(self, tbl, s, st):
        """zone crossings {continent: {"lo-hi": [x, y, ...]}} - world yards, from anyone"""
        out = {}
        for cont, prs in tbl.items():
            keep = {}
            for pk, pts in as_dict(prs).items():
                pts = as_list(pts)
                if not pts:                              # an emptied crossing: nothing to add
                    continue
                if not re.fullmatch(r"\d+-\d+", str(pk)) or len(pts) % 2 or \
                        not all(num(v) and abs(v) <= 20000 for v in pts):
                    self.note("removed", s, "zcross", "%s/%s" % (cont, pk), "impossible crossing", st)
                    continue
                keep[str(pk)] = pts
                self.note("ok", s, "zcross", pk, "", st)
            if keep and (str(cont) == "0" or good_id(cont) is not None):
                out[str(cont)] = keep
        return out

    def t_ftime(self, tbl, s, st):
        """flight times {"from>to": {s, at}} - from anyone: 5-1800 s; a stranger's time must be within 25% of what
        the database has for the trip (ftime / ftimeEst) or be confirmed by a second player within 10%"""
        out = {}
        known = dict(self.db.get("ftimeEst") or {})
        known.update(self.db.get("ftime") or {})
        for k, e in tbl.items():
            e = as_dict(e)
            sec = e.get("s")
            if not re.fullmatch(r"\d+>\d+", str(k)) or not num(sec) or not 5 <= sec <= 1800:
                self.note("removed", s, "ftime", k, "impossible flight time %r" % (sec,), st)
                continue
            ref = known.get(str(k))
            if not self.trusted(s):
                if ref:
                    if abs(sec - ref) > 0.25 * ref:
                        self.note("held", s, "ftime", k, "%d s, the database says %d s" % (sec, ref), st)
                        continue
                else:
                    vk = self.unusual("ftime", k, int(round(sec / 10.0)), s)      # ~10 s buckets
                    if not self.ok_vote(vk, s):
                        self.note("held", s, "ftime", k, "%d s, a new trip (needs %d players)" % (sec, CONFIRM), st)
                        continue
            out[str(k)] = {"s": int(sec), "at": e.get("at") if num(e.get("at")) else None}
            self.note("ok", s, "ftime", k, "", st)
        return out

    # ---- the tables
    def t_lootw(self, tbl, s, st):
        """(v8) {week: loot table}: the same checks as loot, per week; only weeks from the last LOOTW_WEEKS (+1 for
        clocks a little ahead) are kept"""
        out = {}
        cur = int(time.time() // 604800)
        for wk, t in tbl.items():
            w = good_id(wk) if not isinstance(wk, int) else wk
            if not w:
                self.note("removed", s, "lootw", wk, "not a week number", st)
                continue
            if not cur - LOOTW_WEEKS <= w <= cur + 1:
                continue        # an old (or clock-ahead) week: left out quietly - its age isn't the sender's fault
            res = self.t_loot(as_dict(t), s, st, what="lootw")
            if res:
                out[w] = res
        return out or None

    def t_loot(self, tbl, s, st, skin=False, what=None):
        out = {}
        what = what or ("skinl" if skin else "loot")
        for k, e in tbl.items():
            e = as_dict(e)
            src = good_key(k) if not skin else (("c", good_id(k)) if good_id(k) else None)
            n = e.get("n")
            if not src or not num(n) or not 0 < n <= MAX_KILLS:
                self.note("removed", s, what, k, "bad creature/object or corpse count %r" % (n,), st)
                continue
            lvl = self.npc_level(src[1], self.files) if src[0] == "c" and not skin else None
            have = {str(p[0]) for p in (self.dbrow("drop", src[1]) or []) if isinstance(p, list)} if src[0] == "c" else set()
            items = {}
            for it, c in as_dict(e.get("i")).items():
                iid = good_id(it)
                if not iid or not num(c) or not 0 < c <= n * MAX_PER_CORPSE:
                    self.note("removed", s, what, "%s/%s" % (k, it), "bad item or count %r of %r corpses" % (c, n), st)
                    continue
                if "i%d" % iid in self.nyi:
                    self.note("removed", s, what, "%s/%s" % (k, it), "item was never in the game", st)
                    continue
                row = self.dbrow("item", iid)
                if row is None and str(iid) not in self.inc_items:
                    vk = self.unusual(what, "%s/%s" % (k, iid), 1, s)
                    if not self.ok_vote(vk, s):
                        self.note("held", s, what, "%s/%s" % (k, it), "item unknown to the database", st)
                        continue
                ilvl = row[3] if isinstance(row, list) and len(row) > 3 and num(row[3]) else None
                if lvl and ilvl and ilvl > lvl + ILVL_GAP and str(iid) not in have:
                    vk = self.unusual(what, "%s/%s" % (k, iid), 2, s)
                    if not self.ok_vote(vk, s):
                        self.note("held", s, what, "%s/%s" % (k, it),
                                  "item level %d from a level %d creature (needs %d players)" % (ilvl, lvl, CONFIRM), st)
                        continue
                items[str(iid)] = int(c)
                self.note("ok", s, what, k, "", st)
            out[str(k)] = {"n": int(n), "i": items}
        return out

    def t_skinl(self, tbl, s, st):
        return self.t_loot(tbl, s, st, skin=True)

    def t_de(self, tbl, s, st):
        """disenchanting: { [item] = { n, i = {result: times}, q = {result: amount} } } - keyed by the item, checked
        like skinning loot; the amounts (q) stay with the results that passed, at most 10 per disenchant"""
        out = self.t_loot({k: {"n": as_dict(v).get("n"), "i": as_dict(v).get("i")} for k, v in tbl.items()}, s, st, skin=True, what="de")
        for k, e in out.items():
            q = as_dict(as_dict(tbl.get(k, tbl.get(str(k)))).get("q"))
            e["q"] = {i: int(c) for i, c in q.items() if str(i) in e["i"] and num(c) and 0 < c <= e["n"] * 10}
        return out

    # ---- dungeon / raid runs and XP per kill (collector v6)
    def t_drun(self, tbl, s, st):
        """one run each: bounded numbers only (who ran it is never sent); the build takes medians, so one odd run
        can't move the published figures"""
        out = {}
        for k, r in tbl.items():
            r = as_dict(r)
            m, act, t0 = r.get("m"), r.get("act"), r.get("t0")
            bad = None
            if not (num(m) and 0 <= m < 100000) or not num(t0):
                bad = "no instance / start"
            elif not num(act) or not 60 <= act <= 12 * 3600:
                bad = "time inside %r" % (act,)
            else:
                for f, hi in (("k", 5000), ("xp", 5000000), ("rb", 5000000), ("qxp", 1000000), ("qc", 10000000),
                              ("cp", 20000000), ("dd", 500), ("g", 40), ("lv0", 100), ("lv1", 100), ("d", 1000)):
                    v = r.get(f)
                    if v is not None and not (num(v) and 0 <= v <= hi):
                        bad = "%s = %r" % (f, v)
                        break
            if not bad and num(r.get("lv0")) and num(r.get("lv1")) and r["lv1"] < r["lv0"]:
                bad = "level went down"
            if bad:
                self.note("removed", s, "drun", k, "impossible run: " + bad, st)
                continue
            keep = {f: r[f] for f in ("m", "n", "d", "t0", "t1", "act", "lv0", "lv1", "g", "rk", "k", "xp", "rb",
                                      "qxp", "qc", "cp", "dd", "last") if r.get(f) is not None}
            if isinstance(keep.get("n"), str) and (len(keep["n"]) > 80 or SPAM.search(keep["n"])):
                keep.pop("n")
            items = {}
            for it, c in as_dict(r.get("it")).items():
                if good_id(it) and num(c) and 0 < c <= 1000:
                    items[str(good_id(it))] = c
            if items:
                keep["it"] = items
            bosses = {}
            for b, t in as_dict(r.get("b")).items():
                if num(t) and 0 <= t <= 12 * 3600 and (good_id(b) or (isinstance(b, str) and b.startswith("n:") and len(b) < 80)):
                    bosses[str(b)] = t
            if bosses:
                keep["b"] = bosses
            qs = [q for q in as_list(r.get("q")) if good_id(q)]
            if qs:
                keep["q"] = qs[:50]
            out[str(k)] = keep
            self.note("ok", s, "drun", k, "", st)
        return out

    def t_gift(self, tbl, s, st):
        # gift["c123" / "o456"] = {item: times}: an item handed over right after a gossip pick
        out = {}
        for k, e in tbl.items():
            m = re.match(r"^([co])(\d+)$", str(k))
            if not m or not good_id(m.group(2)):
                self.note("removed", s, "gift", k, "not a creature / object key", st)
                continue
            keep = {}
            for it, n in as_dict(e).items():
                if good_id(it) and num(n) and 0 < n <= 1000:
                    keep[str(good_id(it))] = int(n)
                else:
                    self.note("removed", s, "gift", k, "bad item %r = %r" % (it, n), st)
            if keep and len(keep) <= 20:
                out[m.group(1) + str(good_id(m.group(2)))] = keep
                self.note("ok", s, "gift", k, "", st)
            elif keep:
                self.note("removed", s, "gift", k, "too many items for one hand-over (%d)" % len(keep), st)
        return out

    def t_kxp(self, tbl, s, st):
        out = {}
        for k, e in tbl.items():
            nid = good_id(k)
            if not nid:
                self.note("removed", s, "kxp", k, "not a creature", st)
                continue
            keep = {}
            for lg, o in as_dict(e).items():
                o = as_dict(o)
                try:
                    lvl, g = (int(x) for x in str(lg).split(":"))
                except ValueError:
                    continue
                n, xp, r = o.get("n"), o.get("s"), o.get("r", 0)
                if not (1 <= lvl <= 100 and 1 <= g <= 40 and num(n) and 0 < n <= MAX_KILLS and num(xp) and 0 < xp
                        and xp / n <= 20000 and num(r) and 0 <= r <= xp):
                    self.note("removed", s, "kxp", k, "impossible XP %r = %r" % (lg, o), st)
                    continue
                keep[str(lg)] = {"n": n, "s": xp, **({"r": r} if r else {})}
            if keep:
                out[str(nid)] = keep
                self.note("ok", s, "kxp", k, "", st)
        return out

    def t_gold(self, tbl, s, st):
        out = {}
        for k, e in tbl.items():
            e = as_dict(e)
            nid, n, c = good_id(k), e.get("n"), e.get("c")
            lo, hi = e.get("lo"), e.get("hi")
            if not nid or not num(n) or not 0 < n <= MAX_KILLS or not num(c) or c < 0 or c / n > MAX_GOLD_AVG \
                    or (num(lo) and num(hi) and lo > hi) or any(num(x) and not 0 <= x <= MAX_GOLD_AVG for x in (lo, hi)):
                self.note("removed", s, "gold", k, "impossible money %r" % (e,), st)
                continue
            lvl = self.npc_level(nid, self.files)
            if lvl and c / n > 200 * lvl * lvl + 5000:
                vk = self.unusual("gold", nid, round(c / n, -2), s)
                if not self.ok_vote(vk, s):
                    self.note("held", s, "gold", k, "%d copper a kill from a level %d creature" % (c / n, lvl), st)
                    continue
            out[str(nid)] = e
            self.note("ok", s, "gold", k, "", st)
        return out

    def t_vend(self, tbl, s, st):
        out = {}
        for k, lst in tbl.items():
            nid = good_id(k)
            lst = as_dict(lst)
            if not nid:
                self.note("removed", s, "vend", k, "bad vendor id", st)
                continue
            if self.dbrow("npc", nid) is None and str(nid) not in self.inc_npcs:
                vk = self.unusual("vend", nid, 1, s)
                if not self.ok_vote(vk, s):
                    self.note("held", s, "vend", k, "vendor unknown to the database", st)
                    continue
            rows = {"t": lst.get("t")} if num(lst.get("t")) else {}
            for it, row in lst.items():
                if it == "t":
                    continue
                iid, row = good_id(it), as_list(row)
                price = row[0] if row else None
                stack = row[1] if len(row) > 1 else 1
                if not iid or not num(price) or not 0 <= price <= MAX_PRICE or not num(stack) or not 1 <= stack <= MAX_STACK:
                    self.note("removed", s, "vend", "%s/%s" % (k, it), "bad item, price or stack %r" % (row,), st)
                    continue
                if "i%d" % iid in self.nyi:
                    self.note("removed", s, "vend", "%s/%s" % (k, it), "item was never in the game", st)
                    continue
                buy = (self.dbrow("iprice", iid) or [None])[0]
                if num(buy) and buy > 0 and price > 0 and not buy / PRICE_GAP <= price <= buy * PRICE_GAP:
                    vk = self.unusual("vend", "%s/%s" % (nid, iid), price, s)
                    if not self.ok_vote(vk, s):
                        self.note("held", s, "vend", "%s/%s" % (k, it), "price %d, the item's own price is %d" % (price, buy), st)
                        continue
                rows[str(iid)] = row
                self.note("ok", s, "vend", k, "", st)
            if len(rows) > ("t" in rows):
                out[str(nid)] = rows
        return out

    def t_svc(self, tbl, s, st):
        out = {}
        for k, v in tbl.items():
            nid = good_id(k)
            letters = "".join(c for c in v if c in "vritbasf") if isinstance(v, str) else ""
            if not nid or not letters or len(v) > 8:
                self.note("removed", s, "svc", k, "bad services %r" % (v,), st)
                continue
            out[str(nid)] = letters
            self.note("ok", s, "svc", k, "", st)
        return out

    def t_qst(self, tbl, s, st):
        out = {}
        for k, e in tbl.items():
            qid, e = good_id(k), as_dict(e)
            if not qid or "q%d" % qid in self.nyi:
                self.note("removed", s, "qst", k, "bad or never-in-game quest", st)
                continue
            q = {}
            if "n" in e:
                if not good_text(e["n"], 120):
                    self.note("removed", s, "qst", k, "bad quest title %r" % (e["n"],), st)
                    continue
                row = self.dbrow("quest", qid)
                if isinstance(row, list) and row and row[0] and row[0] != e["n"]:
                    vk = self.unusual("qst", qid, e["n"], s)
                    if not self.ok_rename(vk, s):
                        self.note("held", s, "qst", k, "title %r, the database says %r" % (e["n"], row[0]), st)
                    else:
                        q["n"] = e["n"]
                else:
                    q["n"] = e["n"]
            if "lv" in e:
                if num(e["lv"]) and -1 <= e["lv"] <= MAX_LEVEL:
                    q["lv"] = e["lv"]
                else:
                    self.note("removed", s, "qst", k, "bad quest level %r" % (e["lv"],), st)
            for f in ("g", "e"):
                good = [x for x in as_list(e.get(f)) if good_key(x) and good_key(x)[0] in "co"]
                if len(good) < len(as_list(e.get(f))):
                    self.note("removed", s, "qst", k, "bad quest giver / ender", st)
                if good:
                    q[f] = good
            for f in ("r", "c"):
                good = [x for x in as_list(e.get(f)) if good_id(x) and "i%s" % x not in self.nyi]
                if len(good) < len(as_list(e.get(f))):
                    self.note("removed", s, "qst", k, "bad or never-in-game reward", st)
                if good:
                    q[f] = good
            if q:
                out[str(qid)] = q
                self.note("ok", s, "qst", k, "", st)
        return out

    def named(self, t, k, name, s, st, n=80):
        """a name for an npc / object / item: removed when it's spam or a test name, held when the
        database has another name for the same id"""
        if not good_text(name, n) or TEST_NPC.search(name):
            self.note("removed", s, t, k, "bad or test name %r" % (name,), st)
            return False
        row = self.dbrow(t, k)
        if isinstance(row, list) and row and row[0] and row[0] not in ("Unknown", "UNKNOWN") and row[0] != name:
            vk = self.unusual(t, k, name, s)
            if not self.ok_rename(vk, s):
                self.note("held", s, t, k, "name %r, the database says %r" % (name, row[0]), st)
                return False
        return True

    def t_npc(self, tbl, s, st):
        out = {}
        for k, r in tbl.items():
            nid, r = good_id(k), as_list(r)
            if not nid or not r:
                self.note("removed", s, "npc", k, "bad creature id", st)
                continue
            lo, hi = (r + [None] * 5)[1:3]
            rank = (r + [None] * 5)[3]
            if not all(x is None or (num(x) and -1 <= x <= MAX_LEVEL) for x in (lo, hi)) \
                    or (num(lo) and num(hi) and lo > 0 and hi > 0 and lo > hi) or not (rank is None or (num(rank) and 0 <= rank <= 6)):
                self.note("removed", s, "npc", k, "impossible level / rank %r" % (r,), st)
                continue
            if self.named("npc", nid, r[0], s, st):
                out[str(nid)] = r
                self.note("ok", s, "npc", k, "", st)
        return out

    def t_obj(self, tbl, s, st):
        out = {}
        for k, r in tbl.items():
            oid, r = good_id(k), as_list(r)
            if not oid or not r:
                self.note("removed", s, "obj", k, "bad object id", st)
                continue
            if not self.named("obj", oid, r[0], s, st):
                continue
            if self.dbrow("obj", oid) is None and str(r[0]).lower() in self.npc_names:
                vk = self.unusual("obj", oid, r[0], s)
                if not self.ok_vote(vk, s):
                    self.note("held", s, "obj", k, "object named like a creature (%r)" % (r[0],), st)
                    continue
            out[str(oid)] = r
            self.note("ok", s, "obj", k, "", st)
        return out

    def t_item(self, tbl, s, st):
        out = {}
        for k, r in tbl.items():
            iid, r = good_id(k), as_list(r)
            if not iid or not r or "i%d" % iid in self.nyi:
                self.note("removed", s, "item", k, "bad or never-in-game item", st)
                continue
            q = r[1] if len(r) > 1 else None
            if not (q is None or (num(q) and 0 <= q <= 7)):
                self.note("removed", s, "item", k, "bad quality %r" % (q,), st)
                continue
            if self.named("item", iid, r[0], s, st, 120):
                out[str(iid)] = r
                self.note("ok", s, "item", k, "", st)
        return out

    def t_sp(self, tbl, s, st):
        out = {}
        for k, maps in tbl.items():
            if not good_key(k):
                self.note("removed", s, "sp", k, "bad creature / object", st)
                continue
            keep = {}
            for m, pts in as_dict(maps).items():
                pts = as_list(pts)
                if self.umap and str(m) not in self.umap:
                    self.note("removed", s, "sp", "%s/%s" % (k, m), "no such map", st)
                    continue
                good = []
                for i in range(0, len(pts) - 1, 2):
                    x, y = pts[i], pts[i + 1]
                    if num(x) and num(y) and 0 <= x <= 1000 and 0 <= y <= 1000:
                        good += [int(x), int(y)]
                if len(good) < len(pts) - len(pts) % 2 or len(pts) % 2:
                    self.note("removed", s, "sp", "%s/%s" % (k, m), "spot off the map", st)
                if good:
                    keep[str(m)] = good[:SPOT_MAX * 2]
                    self.note("ok", s, "sp", k, "", st)
            if keep:
                out[str(k)] = keep
        return out

    def relay_table(self, t, v, s, st):
        """Questicus relays: respawn times, new spawns, zone crossings, summoned objects - plain sanity checks"""
        out = {}
        for k, e in as_dict(v).items():
            bad = False
            if t == "resp":
                bad = not good_key(k) or not all(num(x) and 0 <= x <= 604800 for x in as_dict(e).values())
            elif t == "osummon":
                bad = not good_key(k) or e not in (0, 1, True, False)
            elif t == "nspawn":
                bad = not good_key(k) or not all(
                    (not self.umap or str(as_dict(p).get("m")) in self.umap)
                    and all(num(as_dict(p).get(c)) and 0 <= as_dict(p).get(c) <= 1000 for c in ("mx", "my"))
                    for p in as_list(e))
            elif t == "zcross":
                bad = not isinstance(e, dict) or not all(
                    all(num(x) and abs(x) <= 20000 for x in as_list(p)) for p in e.values())
            if bad:
                self.note("removed", s, t, k, "impossible value", st)
            else:
                out[str(k)] = e
                self.note("ok", s, t, k, "", st)
        return out


def lift_nav(data):
    """DBCollectorData.nav (EverArrow) -> its shareable tables at the top, like QuesticusCollect's; a top-level table
    of the same name (DBCollector:Flight's ftime) keeps its entries and gets nav's missing ones."""
    nav = data.pop("nav", None) if isinstance(data, dict) else None
    if isinstance(nav, dict):
        for t in NAV:
            v = nav.get(t)
            if isinstance(v, dict) and v:
                cur = data.get(t)
                if isinstance(cur, dict):
                    for k, e in v.items():
                        cur.setdefault(k, e)
                else:
                    data[t] = v
    return data


def load_incoming(folder):
    files = []
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        name = os.path.basename(path)[:-5]
        var = name.rsplit(".", 1)[-1]
        with open(path, encoding="utf-8") as f:
            files.append((name, var, lift_nav(json.load(f)) if var == "DBCollectorData" else json.load(f)))
    return files


def report(path, files, stats, blocked, log, db_meta):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    tot = {o: sum(st[o] for st in stats.values()) for o in ("ok", "held", "removed")}
    L = ["# Weekly checkup of other players' data (DBCollector + relays)", "",
         "Checked %s against the published database (%s). Only what passed goes into the next release; "
         "held entries are checked again next week, nothing in incoming/ is ever deleted." % (now, db_meta), "",
         "| | entries |", "|---|---|",
         "| kept | %d |" % tot["ok"], "| held (waiting for %d players) | %d |" % (CONFIRM, tot["held"]),
         "| removed (junk / fake) | %d |" % tot["removed"], "| recordings checked | %d |" % len(files), "",
         "## Senders", "", "| sender | kept | held | removed | |", "|---|---|---|---|---|"]
    for s, st in sorted(stats.items()):
        L.append("| %s | %d | %d | %d | %s |" % (s, st["ok"], st["held"], st["removed"], "**blocked**" if s in blocked else ""))
    for outcome, title in (("removed", "Removed"), ("held", "Held")):
        rows = [r for r in log if r[0] == outcome]
        L += ["", "## %s (%d)" % (title, len(rows)), ""]
        L += ["- `%s` %s %s - %s" % (r[1], r[2], r[3], r[4]) for r in rows[:300]]
        if len(rows) > 300:
            L.append("- ... and %d more (comb.json has them all)" % (len(rows) - 300))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--incoming", required=True)
    ap.add_argument("--db", required=True, help="the published master database (forever.json or .json.gz)")
    ap.add_argument("--fixes", default="fixes.json")
    ap.add_argument("--out", required=True, help="combed/ folder (rewritten)")
    ap.add_argument("--report", default="COMB.md")
    ap.add_argument("--json", default="comb.json")
    a = ap.parse_args()
    db = load_db(a.db)
    fixes = json.load(open(a.fixes, encoding="utf-8")) if os.path.exists(a.fixes) else {}
    files = load_incoming(a.incoming) if os.path.isdir(a.incoming) else []
    c = Comb(db, fixes)
    c.files = files
    out, stats, blocked = c.run(files)
    os.makedirs(a.out, exist_ok=True)
    for old in glob.glob(os.path.join(a.out, "*.json")):
        os.remove(old)
    kept = 0
    for name, data in sorted(out.items()):
        if data and any(k not in ("v", "id", "epoch", "saved", "build", "t", "on", "asked", "hub") and v for k, v in data.items()):
            with open(os.path.join(a.out, name + ".json"), "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
            kept += 1
    meta = (db.get("meta") or {}).get("hash", "?")
    report(a.report, files, stats, blocked, c.log, "data %s" % meta)
    with open(a.json, "w", encoding="utf-8") as f:
        json.dump({"checked": len(files), "combed": kept, "blocked": sorted(blocked), "stats": stats,
                   "log": [list(r) for r in c.log]}, f, indent=1, sort_keys=True)
    print("combed: %d of %d recordings kept, %d senders blocked, %d held, %d removed" % (
        kept, len(files), len(blocked), sum(1 for r in c.log if r[0] == "held"), sum(1 for r in c.log if r[0] == "removed")))


if __name__ == "__main__":
    main()
