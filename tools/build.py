"""Merge the open base database with everyone's in-game recordings into the master database.

  python tools/build.py --base data/base.json --collected <folder(s) with *.lua> --out dist/forever.json

RULE (user, 2026-11-21): WoW Forever client data and everything recorded in game is what the release
uses, and it is never overwritten.
  - merge.py: the client tables win every field they have (first FOREVER source).
  - Recordings (CommandCenterCollect from Command Center's Collector, QuesticusCollect from Questicus)
    override the base and Drop Tables: names / levels, Forever-only creatures, items, vendors, quests,
    drops (a recorded chance always replaces the base / Drop Tables chance, from the first loot),
    money, skinning, fishing, map spots. No minimum counts for our own recordings.
  - Recordings are kept for good (--keep): each recording file is merged into recorded/<name>.json with
    a high-water mark (counts never go down, lists and keys are only added), so a reset SavedVariables
    or a deleted file can't take recorded data out of the database.
  - fixes.json (hand-checked in game) still corrects the sources, but recorded spots survive it.
  - slice.py never cuts a recorded drop / skin row with its max_rows caps.
  - Drop Tables (other players' recordings) replaces a base rate after DT_RATE_MIN kills.
Master format = import_base.py format plus:
  spm  {"c123": {uiMap: [x, y, ...]}}       map spots (0-1000) seen in game
  vp   {npc: {item: [price, stack, limited, costs]}}
  seen {"c123": {item: [count, outOf]}}     raw loot counts (for future rate refinement)
  qsp  {quest: {uiMap: [x, y, ...]}}        where players made progress on a quest's objectives (Questicus)
  qsrc {quest: ["o645516", "c123", ...]}    what players looted right before an objective counted up (Questicus)
  ptl  {"c123": {uiMap: [x, y, ...]}}       a patrolling mob's path, in walking order (Questicus /qc patrol)
  qwk  {quest: [seconds, runs]}             how long the quest really takes (active time, Questicus)
Removed spots (QuesticusCollect.removed, players Ctrl-clicked "nothing here") delete the matching
spw / spm points of that npc / object after the recordings are merged.
  meta {build, sources, counts}
"""
import re
import argparse, gzip, glob, json, os, sys, hashlib, datetime

sys.path.insert(0, os.path.dirname(__file__))
from luatable import load_var

DT_RATE_MIN = 20          # Drop Tables kills before its rate replaces a base rate (our recordings: always)
DT_NEW_MIN = 3            # Drop Tables kills before a drop the base doesn't have is added
SPOT_NEAR = 15
SPOT_MAX = 400            # recorded spots per map (deduplicated SPOT_NEAR apart)


DBC_TABLES = ("loot", "skinl", "gold", "vend", "svc", "qst", "npc", "obj", "item", "sp", "de", "gift", "lootw")   # DBCollectorData
SCHEMA = 1              # meta.schema: tables addons read only gain fields within one schema (API.md)
RECENT_WEEKS = 4        # seenr: loot from the current week and the 3 before it (about the last 30 days)


def keyed(d):
    return {int(k) if isinstance(k, str) and k.lstrip("-").isdigit() else k: v for k, v in (d or {}).items()}


def is_num(v):
    """a number (or a number's text) - not None / bool / anything else"""
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return v == v and abs(v) != float("inf")
    return isinstance(v, str) and bool(re.fullmatch(r"-?\d{1,15}(\.\d{1,15})?", v.strip()))


def as_dict(v):
    if isinstance(v, list):
        return {i + 1: x for i, x in enumerate(v)}
    return v or {}


def load_recordings(folders):
    recs = []
    relayed = {}
    for folder in folders:
        for path in sorted(glob.glob(os.path.join(folder, "**", "*.lua"), recursive=True)):
            # utf-8-sig: the PC's sync script (PowerShell) writes a byte-order mark, which hid every
            # recording from the build until 2026-11-21
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
            # a dbc-* file is a DBCollectorData recording (the sync app's uploads, the PC sync's dbc files): only that
            # block is read, so an upload can't slip a "CommandCenterCollect = {...}" past the checkup (audit 2026-12-13)
            wanted = ("DBCollectorData",) if os.path.basename(path).startswith("dbc-") else ("CommandCenterCollect", "QuesticusCollect", "DBCollectorData")
            for var in wanted:
                try:
                    v = load_var(text, var)
                except (ValueError, IndexError, KeyError, TypeError, RecursionError) as e:
                    # one broken upload must not stop the build or the checkup for everyone
                    print("::warning::skipped %s (%s can't be read: %s)" % (os.path.basename(path), var, str(e)[:120]))
                    continue
                if isinstance(v, dict):
                    if var == "DBCollectorData":
                        # ForeverDB's own collector (ForeverDB_Collector/DBCollector.lua): only what the
                        # database didn't have. Its working lists stay out; a hub's relay holds other
                        # players' findings in the same tables.
                        for k in ("recent", "pend"):
                            v.pop(k, None)
                        # EverArrow's pathing (DBCollectorData.nav): its shareable tables in QuesticusCollect's
                        # shapes (walls, fpath, zbord, zcross, zcrossDel, ftime); the comb decides who may add what
                        from comb import lift_nav
                        lift_nav(v)
                    # other players' findings relayed in game (Questicus Relay.lua): each sender is a
                    # recording of its own (kept as <file>-relay-<sender hash>)
                    relay = v.pop("relay", None)
                    v.pop("relayAck", None)
                    v.pop("rpend", None)
                    recs.append((path, var, v))
                    relay = as_dict(relay) if isinstance(relay, (dict, list)) else {}
                    for h, r in sorted(relay.items(), key=lambda kv: str(kv[0])):
                        # a relay key is the first collector's id (or Questicus' sender hash); it becomes part of a
                        # file name and of the sender the checkup trusts or not, so nothing else gets through
                        if not re.fullmatch(r"[0-9a-z]{6,24}", str(h)):
                            continue
                        if isinstance(r, dict):
                            allowed = DBC_TABLES if var == "DBCollectorData" else ("resp", "nspawn", "zcross", "osummon")
                            r = {k: val for k, val in r.items() if k in allowed}
                            if not r:
                                continue
                            if var == "DBCollectorData":
                                # in-game sharing: findings travel under the first collector's id and may
                                # arrive by several players and in several batches. They are whole tallies,
                                # so every copy of one collector is one recording (dbc-relay-<id>), merged
                                # with the high-water mark - never added up.
                                # (merged oldest carrier first - by the carrying upload's "saved" - so the newest
                                # copy is the one that wins rows; audit 2026-12-13)
                                name = os.path.join(os.path.dirname(path), "dbc-relay-%s.lua" % h)
                                saved = v.get("saved") if isinstance(v.get("saved"), (int, float)) else 0
                                relayed.setdefault(name, []).append((saved, path, json_keys(r)))
                            else:
                                recs.append((path[:-4] + "-relay-" + str(h) + ".lua", var, r))
    for name, copies in sorted(relayed.items()):
        copies.sort(key=lambda c: (c[0], c[1]))
        merged = copies[0][2]
        for c in copies[1:]:
            merged = high_water(merged, c[2])
        recs.append((name, "DBCollectorData", merged))
    return recs


def drop_relayed_uploaders(recs):
    """A collector that uploads its own recording (its id is in a dbc-*.lua file) is left out of what other
    players carried for it, or its findings would count twice."""
    ids = {str(v.get("id")) for _, var, v in recs if var == "DBCollectorData" and v.get("id")}
    out = []
    for path, var, v in recs:
        m = re.match(r"dbc-relay-(\w+)", os.path.basename(path))
        if var == "DBCollectorData" and m and m.group(1) in ids:
            continue
        out.append((path, var, v))
    return out


# ------------------------------------------------------------------ recordings kept for good
# tables whose number lists are x, y spots: a new snapshot adds its spots to the old ones. Every other list is a
# row (a vendor's [price, stack], an npc's [name, levels ...], a wall's points, a route): the newest snapshot
# replaces it whole (audit 2026-12-13: the old rule mixed old and new rows into nonsense like [82, 1, 73, 1])
SPOT_TABLES = ("sp", "qsp", "area", "zcross", "zcrossDel", "rare")
# append-only logs the recorder rotates (Questicus' route[char], rotated at 4,000 steps): every step seen is kept
# (ship: each player's last 20 timed rides, EverArrow r92)
LOG_TABLES = ("route", "ship", "npcok")       # (npcok: a sighting counts for good, EverArrow r95)


NOW_TABLES = (("runCur",),)                   # (the dungeon run going on: over = empty)


def _is_map(path):
    """tables of a recording that are {id or level: ...}: its own tables, and what Questicus keeps per character level"""
    return len(path) == 1 or (len(path) == 2 and path[0] == "qrw") or (len(path) == 3 and path[0] == "qinfo" and path[2] == "xl")


def high_water(old, new, path=()):
    """Merge two snapshots of the same recording: numbers never go down, dict keys are only added, spot lists
    gain the new spots, other lists / rows and text take the newest non-empty value."""
    # an empty Lua table is read as [], and {[1] = x, [2] = y} as [x, y]. A recorder that starts afresh has {} for every
    # table: that never takes out what was kept (2026-12-25; only NOW_TABLES go empty). A map (_is_map) is one whichever
    # way it was read; any other filled list can be a whole row, which replaces the old one
    if path[:1] not in NOW_TABLES and type(old) in (dict, list) and type(new) in (dict, list) and old != new:
        if not new:
            return old
        if list in (type(old), type(new)) and _is_map(path):
            old, new = json_keys(as_dict(old)), json_keys(as_dict(new))
    if isinstance(old, dict) and isinstance(new, dict):
        if len(path) == 2 and path[0] == "froute":       # a hand-set loop: one whole entry, the newest (a "del" goes too)
            return new if (new.get("t") or 0) >= (old.get("t") or 0) else old
        out = dict(old)
        for k, v in new.items():
            out[k] = high_water(old[k], v, path + (k,)) if k in old else v
        return out
    if isinstance(old, list) and isinstance(new, list):
        if len(path) == 2 and path[0] in LOG_TABLES:
            out, seen = list(old), {json.dumps(v, sort_keys=True) for v in old}
            for v in new:
                k = json.dumps(v, sort_keys=True)
                if k not in seen:
                    out.append(v)
                    seen.add(k)
            return out
        spots = bool(path) and path[0] in SPOT_TABLES
        nums = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in old + new)
        if not spots:
            if nums or not all(isinstance(v, str) for v in old + new):
                return new if new else old
        if nums:
            if len(old) % 2 == 0 and len(new) % 2 == 0:          # flat x, y spot lists: add new pairs
                out = list(old)
                have = {(old[i], old[i + 1]) for i in range(0, len(old), 2)}
                for i in range(0, len(new), 2):
                    if (new[i], new[i + 1]) not in have:
                        out += [new[i], new[i + 1]]
                        have.add((new[i], new[i + 1]))
                return out
            return new if len(new) >= len(old) else old
        out = list(old)
        seen = {json.dumps(v, sort_keys=True) for v in old}
        for v in new:
            s = json.dumps(v, sort_keys=True)
            if s not in seen:
                out.append(v)
                seen.add(s)
        return out
    if isinstance(old, bool) or isinstance(new, bool):
        return new if new is not None else old
    if isinstance(old, (int, float)) and isinstance(new, (int, float)):
        return max(old, new)
    return new if new not in (None, "") else old


def json_keys(v):
    """JSON can't keep int keys: make every key a string, the way a reload gives them back."""
    if isinstance(v, dict):
        return {str(k): json_keys(x) for k, x in v.items()}
    if isinstance(v, list):
        return [json_keys(x) for x in v]
    return v


def name_code(k):
    """Questicus' number for a character (its Author.lua hash of "name-realm", lower case): "#719441572" """
    h = 5381
    for b in str(k).encode("utf-8").lower():         # (bytes: only A-Z go down, like Lua's lower)
        h = (h * 33 + b) % 4294967296
    return "#%d" % h


def no_names(v):
    """Questicus' route log had the character's name as its key before its repo update #339: the number Questicus writes
    now goes in its place, here and in what older versions still send (this repo is public). No step is lost."""
    r = v.get("route") if isinstance(v, dict) else None
    if not isinstance(r, dict) or all(str(k).startswith("#") for k in r):
        return v
    out = {k: s for k, s in r.items() if str(k).startswith("#")}
    for k, steps in sorted((str(k), s) for k, s in r.items() if not str(k).startswith("#")):
        c = name_code(k)
        # (what is under the number already was logged later)
        out[c] = high_water(steps, out[c], ("route", c)) if c in out else steps
    return dict(v, route=out)


AH_TABLES = ("ah", "ahsold", "ahseen")


def keep_recordings(recs, folder):
    """Merge every recording into folder/<file>.<var>.json and return the kept copies (all of them, also the
    ones whose recording file is gone)."""
    if not folder:
        return recs
    os.makedirs(folder, exist_ok=True)
    kept = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        with open(path, encoding="utf-8") as f:
            kept[os.path.basename(path)[:-5]] = json.load(f)
    changed = 0

    def write(name):
        with open(os.path.join(folder, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(kept[name], f, separators=(",", ":"), ensure_ascii=False, sort_keys=True)

    for name, v in kept.items():
        clean = no_names(v)
        if clean is not v:
            kept[name] = clean
            write(name)
            changed += 1
    for path, var, v in recs:
        name = "%s.%s" % (os.path.splitext(os.path.basename(path))[0], var)
        v = no_names(json_keys(v))
        if isinstance(v, dict) and any(k in v for k in AH_TABLES):
            # auction house scans are archived by tools/economy.py (GitHub releases), never kept in git
            v = {k: x for k, x in v.items() if k not in AH_TABLES}
        merged = high_water(kept[name], v) if name in kept else v
        if kept.get(name) != merged:
            kept[name] = merged
            write(name)
            changed += 1
    print("recordings kept: %d (%d updated) in %s" % (len(kept), changed, folder))
    return [(os.path.join(folder, n + ".json"), n.rsplit(".", 1)[-1], v) for n, v in sorted(kept.items())]


# ------------------------------------------------------------------ other players' data waits for the comb
def from_others(path, var):
    """DBCollector recordings and relayed senders: kept in incoming/ and only used once tools/comb.py has
    checked them (combed/). Our own Command Center / Questicus recordings go straight in."""
    return var == "DBCollectorData" or "-relay-" in os.path.basename(str(path))


def load_combed(folder):
    recs = []
    if not folder or not os.path.isdir(folder):
        return recs
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        with open(path, encoding="utf-8") as f:
            recs.append((path, os.path.basename(path)[:-5].rsplit(".", 1)[-1], json.load(f)))
    return recs


def merge_recordings(recs, others=()):
    """others = paths of other players' (combed) recordings: their names only fill a name nobody else gave
    (audit 2026-12-13: a German client's "Seidenstoff" must never replace "Silk Cloth")."""
    agg = {"loot": {}, "vend": {}, "qst": {}, "npc": {}, "obj": {}, "sp": {}, "item": {}, "qsp": {}, "qsrc": {},
           "ptl": {}, "qwk": {}, "removed": {}, "svc": {}, "gift": {}, "_oname": set(), "_ovote": {}, "lootw": {}}
    others = set(others)
    for path, _, r in recs:
        other = path in others
        for key, e in as_dict(r.get("loot")).items():
            e = as_dict(e)
            a = agg["loot"].setdefault(key, {"n": 0, "i": {}})
            a["n"] += int(e.get("n") or 0)
            for it, c in as_dict(e.get("i")).items():
                a["i"][int(it)] = a["i"].get(int(it), 0) + int(c)
        for wk, t in as_dict(r.get("lootw")).items():             # (v8) weekly tallies: recent drop rates
            if not str(wk).isdigit():
                continue
            for key, e in as_dict(t).items():
                e = as_dict(e)
                a = agg["lootw"].setdefault(int(wk), {}).setdefault(key, {"n": 0, "i": {}})
                a["n"] += int(e.get("n") or 0)
                for it, c in as_dict(e.get("i")).items():
                    if str(it).isdigit():
                        a["i"][int(it)] = a["i"].get(int(it), 0) + int(c or 0)
        for npc, lst in as_dict(r.get("vend")).items():
            # per item, the newest recording wins (DBCollector only sends the rows that are new or changed,
            # so a vendor's list is put together from every recording, not taken whole from the newest)
            lst = as_dict(lst)
            t = lst.get("t") or 0
            cur = agg["vend"].setdefault(int(npc), {"t": 0})
            seen_at = agg.setdefault("_vend_t", {}).setdefault(int(npc), {})
            for it, row in lst.items():
                if it == "t":
                    continue
                if t >= seen_at.get(str(it), -1):
                    for k in [k for k in cur if k != "t" and str(k) == str(it)]:
                        del cur[k]
                    cur[it] = row
                    seen_at[str(it)] = t
            cur["t"] = max(cur["t"], t)
        for key, e in as_dict(r.get("gift")).items():          # gossip hand-overs (DBCollector v7)
            if re.match(r"^[co]\d+$", str(key)):
                g = agg["gift"].setdefault(str(key), {})
                for it, n in as_dict(e).items():
                    if str(it).isdigit():
                        g[int(it)] = g.get(int(it), 0) + int(n or 0)
        for npc, s in as_dict(r.get("svc")).items():          # services seen in game (DBCollector)
            if isinstance(s, str) and str(npc).isdigit():
                agg["svc"][int(npc)] = "".join(sorted(set(agg["svc"].get(int(npc), "")) | {c for c in s if c in "vritbasf"}))
        for qid, e in as_dict(r.get("qst")).items():
            e = as_dict(e)
            a = agg["qst"].setdefault(int(qid), {})
            for k in ("n", "lv"):
                if e.get(k):
                    a[k] = e[k]
            for k in ("g", "e", "r", "c"):
                for v in (e.get(k) or []):
                    a.setdefault(k, [])
                    if v not in a[k]:
                        a[k].append(v)
        for npc, e in as_dict(r.get("npc")).items():
            e = e if isinstance(e, list) else [as_dict(e).get(k) for k in range(1, 6)]
            e = (e + [None] * 5)[:5]
            a = agg["npc"].get(int(npc))
            if a is None:
                agg["npc"][int(npc)] = list(e)
                if other:
                    agg["_oname"].add(("npc", int(npc)))
            else:
                if e[0] and (not other or not a[0] or ("npc", int(npc)) in agg["_oname"]):
                    a[0] = e[0]
                    if other:
                        agg["_oname"].add(("npc", int(npc)))
                    else:
                        agg["_oname"].discard(("npc", int(npc)))
                if isinstance(e[1], int) and e[1] > 0:
                    a[1] = min(a[1], e[1]) if isinstance(a[1], int) and a[1] > 0 else e[1]
                if isinstance(e[2], int) and e[2] > 0:
                    a[2] = max(a[2] or 0, e[2])
                a[3] = e[3] if e[3] is not None else a[3]
                a[4] = e[4] if e[4] is not None else a[4]
        for oid, e in as_dict(r.get("obj")).items():
            e = e if isinstance(e, list) else [as_dict(e).get(1)]
            if e and e[0] and (not other or int(oid) not in agg["obj"] or ("obj", int(oid)) in agg["_oname"]):
                agg["obj"][int(oid)] = [e[0]]
                if other:
                    agg["_oname"].add(("obj", int(oid)))
                else:
                    agg["_oname"].discard(("obj", int(oid)))
        for key, maps in as_dict(r.get("sp")).items():
            a = agg["sp"].setdefault(key, {})
            for m, pts in as_dict(maps).items():
                lst = a.setdefault(int(m), [])
                for k in range(0, len(pts) - 1, 2):
                    x, y = int(pts[k]), int(pts[k + 1])
                    if len(lst) >= SPOT_MAX * 2:
                        break
                    if not any(abs(lst[j] - x) <= SPOT_NEAR and abs(lst[j + 1] - y) <= SPOT_NEAR for j in range(0, len(lst), 2)):
                        lst += [x, y]
        for qid, maps in as_dict(r.get("qsp")).items():
            a = agg["qsp"].setdefault(int(qid), {})
            for m, pts in as_dict(maps).items():
                lst = a.setdefault(int(m), [])
                for k in range(0, len(pts) - 1, 2):
                    x, y = int(pts[k]), int(pts[k + 1])
                    if len(lst) >= SPOT_MAX * 2:
                        break
                    if not any(abs(lst[j] - x) <= SPOT_NEAR and abs(lst[j + 1] - y) <= SPOT_NEAR for j in range(0, len(lst), 2)):
                        lst += [x, y]
        for qid, srcs in as_dict(r.get("qsrc")).items():
            a = agg["qsrc"].setdefault(int(qid), {})
            for key, c in as_dict(srcs).items():
                key = str(key).replace(":", "")
                a[key] = a.get(key, 0) + int(c or 0)
        # patrol paths: the longest recording of each mob wins (they're walked in order, not merged)
        for key, maps in as_dict(r.get("patrol")).items():
            key = str(key).replace(":", "")
            for m, pts in as_dict(maps).items():
                pts = [int(v) for v in (pts if isinstance(pts, list) else list(as_dict(pts).values()))]
                cur = agg["ptl"].setdefault(key, {})
                if len(pts) >= 6 and len(pts) > len(cur.get(int(m), [])):
                    cur[int(m)] = pts[:400]
        # spots players removed in game ("nothing here")
        for key, lst in as_dict(r.get("removed")).items():
            key = str(key).replace(":", "")
            items = lst if isinstance(lst, list) else list(as_dict(lst).values())
            for e in items:
                e = as_dict(e)
                agg["removed"].setdefault(key, []).append(e)
        # active work time per quest: averaged over every run
        for qid, w in as_dict(r.get("qwork")).items():
            w = as_dict(w)
            s, n = float(w.get("s") or 0), int(w.get("n") or 0)
            if s > 5 and n > 0:
                a = agg["qwk"].setdefault(int(qid), [0.0, 0])
                a[0] += s * n
                a[1] += n
        for it, e in as_dict(r.get("item")).items():
            e = e if isinstance(e, list) else [as_dict(e).get(1), as_dict(e).get(2)]
            if e and e[0] and (not other or int(it) not in agg["item"] or ("item", int(it)) in agg["_oname"]):
                agg["item"][int(it)] = [e[0], e[1] if len(e) > 1 else None]
                if other:
                    agg["_oname"].add(("item", int(it)))
                else:
                    agg["_oname"].discard(("item", int(it)))
    # which other players (directly, not relayed) gave which name: a real rename needs two of them (build)
    from comb import sender_of
    for path, _, r in recs:
        if path not in others:
            continue
        who_ = sender_of(path)
        if who_.startswith("relay-"):
            continue
        for kind in ("npc", "obj", "item"):
            for k, e in as_dict(r.get(kind)).items():
                name = (e[0] if isinstance(e, list) and e else as_dict(e).get(1)) if e else None
                if isinstance(name, str) and name and str(k).isdigit():
                    agg["_ovote"].setdefault((kind, int(k)), {}).setdefault(name, set()).add(who_)
    return agg


PLACEHOLDER = re.compile(r"^\s*(unknown|\[unused\]|<nyi>|\[ph\]|\[dnt\])", re.I)


def placeholder(name):
    """a source's stand-in, not a real name ("Unknown", "[UNUSED] Gozwin Vilesprocket", "<NYI> ...")"""
    return not isinstance(name, str) or not name.strip() or bool(PLACEHOLDER.match(name))


def others_name(db, agg, kind, key, current):
    """the name other players' recordings may set, or None. Fills a missing / placeholder name; replaces a real
    one only when two players agree and it isn't the client's own name in another language (independent review
    round 2: Forever renames like Dolanaar Sentinel, never Seidenstoff for Silk Cloth)."""
    rec = (agg.get(kind) or {}).get(key)
    if not rec or not rec[0]:
        return None

    def foreign(name):                    # the client's own name for it in another language
        for lc, t in (db.get("loc") or {}).items():
            if lc != "enUS" and isinstance(t, dict):
                names = t.get(kind) or {}
                v = names.get(str(key), names.get(key)) if isinstance(names, dict) else None
                if v == name or (isinstance(v, list) and name in v):
                    return True
        return False
    votes = (agg.get("_ovote") or {}).get((kind, key)) or {}
    ranked = sorted(votes.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    if placeholder(current):
        # the name most players gave (directly), else the one recorded (a relayed copy), never another language's
        for name in [n for n, _ in ranked] + [rec[0]]:
            if not placeholder(name) and not foreign(name):
                return name
        return None
    if not ranked:
        return None
    best = ranked[0]
    if len(best[1]) < 2 or best[0] == current or placeholder(best[0]) or foreign(best[0]):
        return None
    if kind == "item" and best[0].startswith(str(current) + " of "):      # a random-suffix copy ("... of Spirit")
        return None
    return best[0]


# ------------------------------------------------------------------ Questicus recorder, part 2 (Record.lua)
FISH_MIN = 1           # catches in a zone before its fishing chances are kept
SKIN_MIN = 1           # skinned corpses before a recorded skinning chance is kept
GOLD_MIN = 1           # looted corpses before a recorded money average is kept
QMISS_MIN = 1          # times an NPC didn't offer a quest before it's flagged


def xp_penalty(qlvl, plvl):
    """The game's grey-quest XP penalty (Questicus Quests.lua / Record.lua use the same)."""
    d = plvl - (qlvl or plvl)
    if d >= 10:
        return 0.1
    if d > 5:
        return 1 - 0.2 * (d - 5)
    return 1


def clean_froute(k, e):
    """one farming loop set by hand -> {i, n, t} or {del, t}, None when it isn't a usable one"""
    e = as_dict(e)
    if not re.fullmatch(r"\d+(\+\d+)*:\d+:\d+", str(k)) or not isinstance(e.get("t"), (int, float)):
        return None
    if e.get("del"):
        return {"del": True, "t": int(e["t"])}
    n = e.get("n")
    n = n if isinstance(n, list) else [v for _, v in sorted(as_dict(n).items(), key=lambda kv: int(kv[0]))]
    if not isinstance(e.get("i"), (int, float)) or len(n) < 6 or len(n) % 3 or len(n) > 3000:
        return None
    if not all(isinstance(v, (int, float)) and abs(v) < 20000 for v in n):
        return None
    if sum(1 for j in range(2, len(n), 3) if n[j] == 0) < 2:
        return None
    return {"i": int(e["i"]), "n": [round(float(v), 1) if j % 3 != 2 else int(v) for j, v in enumerate(n)], "t": int(e["t"])}


def merge_extra(recs, agg):
    """The tables only Questicus' Record.lua fills: money, skinning, fishing, flight costs, trainers,
    quest details, offers, reputation, subzones, encounters, rares, gathering skills, items, creature types."""
    x = {k: {} for k in ("gold", "skinl", "fishl", "fcost", "trn", "qinfo", "qoff", "qmiss", "qrep", "zsub", "enc",
                         "rare", "oskill", "itemx", "ctype", "resp", "vendx", "osummon", "zcross", "nspawn", "fpath", "froute", "zcrossDel", "zbord", "walls",
                         "qtext", "qgreet", "de", "floors", "links", "hz", "dg", "ship", "npcok", "npcmiss")}
    from comb import sender_of, ship_ride
    for path_, _, r in recs:
        # where players stood to interact (EverArrow r62 via DBCollectorData.nav.hz): every spot, with who saw it
        who_ = sender_of(path_)
        # dungeon rooms (EverArrow r83 via DBCollectorData.nav.dg, R-7): a nav block is EverArrow's live tally, sent
        # whole each time, so one sender's copies are merged with the highest count (never added up); the build adds
        # senders together. x["dg"][inst][part][key] = {sender: count}
        for inst, e in as_dict(r.get("dg")).items():
            if not (str(inst).isdigit() and isinstance(e, dict)):
                continue
            for part in ("at", "go", "door"):
                for k, v in as_dict(e.get(part)).items():
                    if part == "at":
                        for lk, n in as_dict(v).items():
                            if isinstance(n, (int, float)) and not isinstance(n, bool) and n >= 1:
                                c = x["dg"].setdefault(str(int(inst)), {}).setdefault("at", {}).setdefault(str(k), {}).setdefault(str(lk), {})
                                c[who_] = max(c.get(who_, 0), int(n))
                    elif isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 1:
                        c = x["dg"].setdefault(str(int(inst)), {}).setdefault(part, {}).setdefault(str(k), {})
                        c[who_] = max(c.get(who_, 0), int(v))
        # who is really there (EverArrow r95, R-14; its new spots come in as nspawn below): npcok[key] = [(i, x, y, near,
        # sender)], npcmiss[key][(i, x, y)][character code] = [newest time, senders]
        for key, lst in as_dict(r.get("npcok")).items():
            for e in (lst if isinstance(lst, list) else list(as_dict(lst).values())):
                if isinstance(e, dict):
                    e = [e.get(c, e.get(int(c))) for c in "1234"]
                if isinstance(e, list) and len(e) >= 3 and all(is_num(v) for v in e[:3]):
                    x["npcok"].setdefault(str(key), []).append((int(float(e[0])), float(e[1]), float(e[2]), bool(e[3:4] and e[3]), who_))
        for key, spots in as_dict(r.get("npcmiss")).items():
            for sp, marks in as_dict(spots).items():
                m = re.fullmatch(r"(\d+):(-?\d+):(-?\d+)", str(sp))
                for c, t in as_dict(marks).items() if m else ():
                    if is_num(t):
                        g = x["npcmiss"].setdefault(str(key), {}).setdefault(tuple(map(int, m.groups())), {}).setdefault(str(c), [0, set()])
                        g[0] = max(g[0], int(float(t)))
                        g[1].add(who_)
        # boat / zeppelin rides timed by players (EverArrow r92, R-12): every one kept once, to work out from many whether
        # ships keep the same time on every realm and through restarts
        for k, lst in as_dict(r.get("ship")).items():
            if str(k).isdigit():
                for e in (lst if isinstance(lst, list) else list(as_dict(lst).values())):
                    e = ship_ride(e)
                    if e:
                        x["ship"].setdefault(str(int(k)), {})[(e[3], e[0])] = e
        for key, lst in as_dict(r.get("hz")).items():
            if not re.fullmatch(r"[co]\d+", str(key)):
                continue
            for e in (lst if isinstance(lst, list) else list(as_dict(lst).values())):
                e = as_dict(e)
                if all(isinstance(e.get(a), (int, float)) for a in ("i", "x", "y", "z")):
                    x["hz"].setdefault(str(key), []).append((int(e["i"]), float(e["x"]), float(e["y"]), float(e["z"]),
                                                            int(e.get("n") or 1), who_))
        for npc, e in as_dict(r.get("gold")).items():
            e = as_dict(e)
            a = x["gold"].setdefault(int(npc), {"n": 0, "c": 0, "lo": None, "hi": None})
            a["n"] += int(e.get("n") or 0)
            a["c"] += int(e.get("c") or 0)
            for k, f in (("lo", min), ("hi", max)):
                if e.get(k) is not None:
                    a[k] = e[k] if a[k] is None else f(a[k], e[k])
        for src, dst in (("skinl", "skinl"), ("fishl", "fishl")):
            for key, e in as_dict(r.get(src)).items():
                e = as_dict(e)
                a = x[dst].setdefault(int(key), {"n": 0, "i": {}})
                a["n"] += int(e.get("n") or 0)
                for it, c in as_dict(e.get("i")).items():
                    a["i"][int(it)] = a["i"].get(int(it), 0) + int(c or 0)
        for key, e in as_dict(r.get("de")).items():       # disenchanted items: { n, i = {result: times}, q = {result: amount} }
            e = as_dict(e)
            a = x["de"].setdefault(int(key), {"n": 0, "i": {}, "q": {}})
            a["n"] += int(e.get("n") or 0)
            for f in ("i", "q"):
                for it, c in as_dict(e.get(f)).items():
                    a[f][int(it)] = a[f].get(int(it), 0) + int(c or 0)
        for npc, e in as_dict(r.get("taxi")).items():
            e = as_dict(e)
            cur = x["fcost"].get(int(npc))
            if cur is None or (e.get("t") or 0) >= (cur.get("t") or 0):
                x["fcost"][int(npc)] = e
        for npc, e in as_dict(r.get("trn")).items():
            e = as_dict(e)
            cur = x["trn"].get(int(npc))
            if cur is None or (e.get("t") or 0) >= (cur.get("t") or 0):
                x["trn"][int(npc)] = e
        # quest dialog as the game showed it (Questicus Record.lua): newest text per quest and field
        for qid, e in as_dict(r.get("qtext")).items():
            e = as_dict(e)
            a = x["qtext"].setdefault(int(qid), {})
            for k in ("d", "o", "p", "c"):
                if isinstance(e.get(k), str) and e[k].strip() and (e.get("t") or 0) >= a.get("t_" + k, -1):
                    a[k], a["t_" + k] = e[k], e.get("t") or 0
        for key, e in as_dict(r.get("qgreet")).items():
            e = as_dict(e)
            cur = x["qgreet"].get(str(key))
            if isinstance(e.get("x"), str) and e["x"].strip() and (cur is None or (e.get("t") or 0) >= cur[1]):
                x["qgreet"][str(key)] = (e["x"], e.get("t") or 0)
        for qid, e in as_dict(r.get("qinfo")).items():
            e = as_dict(e)
            a = x["qinfo"].setdefault(int(qid), {})
            for k in ("o", "grp", "item", "lv"):
                if e.get(k):
                    a[k] = e[k]
            # rewards as the game showed them (0 money and empty item lists count: the game said so)
            if e.get("m") is not None:
                a["m"] = int(e["m"])
            for k in ("ch", "rw"):
                if e.get(k) is not None:
                    v = e[k] if isinstance(e[k], list) else list(as_dict(e[k]).values())
                    a[k] = [int(float(i)) for i in v if is_num(i)]
            if e.get("xb"):
                a["xb"] = int(e["xb"])
            elif e.get("xb") == 0:
                a["xb0"] = 1                        # (recorded: no XP at all; taken out again in apply_extra)
            # XP per player level: a list that starts at level 1 has holes (null) for levels not seen - skipped
            # (two of the user's recordings stopped every build from 2026-12-15 to 12-19; R-6/R-7 session)
            for lv, xp in as_dict(e.get("xl")).items():
                if is_num(xp) and is_num(lv):
                    a.setdefault("xl", {})[int(float(lv))] = int(float(xp))
            if e.get("minlv"):
                a["minlv"] = min(a.get("minlv") or 999, int(e["minlv"]))
        # XP / money really received at a turn-in (Details.lua): fills what the windows didn't
        for qid, e in as_dict(r.get("qact")).items():
            e = as_dict(e)
            a = x["qinfo"].setdefault(int(qid), {})
            if e.get("xp") and e.get("lv"):
                a.setdefault("act", {})[int(e["lv"])] = int(e["xp"])
            if e.get("money") is not None and "m" not in a:
                a["mact"] = int(e["money"])
        for npc, qs in as_dict(r.get("qoff")).items():
            for qid, lv in as_dict(qs).items():
                a = x["qoff"].setdefault(int(qid), {})
                lv = int(lv or 0)
                a[int(npc)] = min(a[int(npc)], lv) if a.get(int(npc)) and lv else (lv or a.get(int(npc)) or 0)
        for qid, npcs in as_dict(r.get("qmiss")).items():
            for npc, lv in as_dict(npcs).items():
                a = x["qmiss"].setdefault(int(qid), {}).setdefault(int(npc), [0, 0])
                a[0] += 1
                a[1] = max(a[1], int(lv or 0))
        for qid, facs in as_dict(r.get("qrep")).items():
            x["qrep"].setdefault(int(qid), {}).update({str(f): int(v) for f, v in as_dict(facs).items()})
        for m, subs in as_dict(r.get("area")).items():
            for name, pts in as_dict(subs).items():
                lst = x["zsub"].setdefault(int(m), {}).setdefault(str(name), [])
                pts = pts if isinstance(pts, list) else list(as_dict(pts).values())
                for k in range(0, len(pts) - 1, 2):
                    px, py = int(pts[k]), int(pts[k + 1])
                    if len(lst) < 120 and not any(abs(lst[j] - px) <= SPOT_NEAR and abs(lst[j + 1] - py) <= SPOT_NEAR
                                                  for j in range(0, len(lst), 2)):
                        lst += [px, py]
        for eid, e in as_dict(r.get("enc")).items():
            e = e if isinstance(e, list) else [as_dict(e).get(k) for k in range(1, 4)]
            x["enc"][int(eid)] = e
        for npc, l in as_dict(r.get("rare")).items():
            l = l if isinstance(l, list) else list(as_dict(l).values())
            a = x["rare"].setdefault(int(npc), [])
            for s in l:
                s = s if isinstance(s, list) else [as_dict(s).get(k) for k in range(1, 5)]
                if s and s[0] and s not in a:
                    a.append(s)
        for oid, e in as_dict(r.get("oskill")).items():
            e = e if isinstance(e, list) else [as_dict(e).get(1), as_dict(e).get(2)]
            if e and e[0]:
                x["oskill"][int(oid)] = e
        for it, e in as_dict(r.get("itemx")).items():
            e = e if isinstance(e, list) else [as_dict(e).get(k) for k in range(1, 10)]
            if e and e[0]:
                x["itemx"][int(it)] = e
        # vendors as players saw them (Record.lua): the newest visit of each vendor wins
        for npc, e in as_dict(r.get("vendx")).items():
            e = as_dict(e)
            cur = x["vendx"].get(int(npc))
            if cur is None or (e.get("t") or 0) >= (cur.get("t") or 0):
                x["vendx"][int(npc)] = e
        # objects that only appear when you do something (use an item on a mob, kill it): no timer
        for key, n in as_dict(r.get("osummon")).items():
            x["osummon"][str(key).replace(":", "")] = x["osummon"].get(str(key).replace(":", ""), 0) + int(n or 0)
        # walls drawn by hand (Questicus dev tools): the newest per wall wins, removed ones go
        for cont, ws in as_dict(r.get("walls")).items():
            for wid, e in as_dict(ws).items():
                e = as_dict(e)
                k = (int(cont), str(wid))
                cur = x["walls"].get(k)
                if cur is not None and float(e.get("t") or 0) < cur["t"]:
                    continue
                n = e.get("n")
                n = n if isinstance(n, list) else list(as_dict(n).values())
                x["walls"][k] = {"t": float(e.get("t") or 0), "del": bool(e.get("del")),
                                 "n": [int(round(float(v))) for v in n] if not e.get("del") else [],
                                 "f": str(e["f"]) if isinstance(e.get("f"), (str, int)) and e.get("f") != "" else None}
        # EverArrow's floors (levels drawn for multi-level places) and the ways between them (stairs / ramps /
        # ladders / lifts): newest per place / way wins, removed ones go
        for t in ("floors", "links"):
            for cont, es in as_dict(r.get(t)).items():
                for eid, e in as_dict(es).items():
                    e = as_dict(e)
                    k = (str(cont), str(eid))
                    cur = x[t].get(k)
                    if cur is not None and float(e.get("t") or 0) < float(cur.get("t") or 0):
                        continue
                    x[t][k] = e
        # crossings the author removed and zone outlines redrawn by hand (Questicus dev tools)
        for cont, prs in as_dict(r.get("zcrossDel")).items():
            for pk, pts in as_dict(prs).items():
                pts = pts if isinstance(pts, list) else list(as_dict(pts).values())
                lst = x["zcrossDel"].setdefault((int(cont), str(pk)), [])
                for j in range(0, len(pts) - 1, 2):
                    if isinstance(pts[j], (int, float)) and isinstance(pts[j + 1], (int, float)):
                        lst.append((float(pts[j]), float(pts[j + 1])))
        for zone, e in as_dict(r.get("zbord")).items():
            e = as_dict(e)
            w = e.get("w")
            w = w if isinstance(w, list) else list(as_dict(w).values())
            loops = []
            for loop in w:
                loop = loop if isinstance(loop, list) else list(as_dict(loop).values())
                if len(loop) >= 6:
                    loops.append([int(round(float(v))) for v in loop])
            if e.get("c") is None or not loops:
                continue
            cur = x["zbord"].get(str(zone))
            if cur is None or float(e.get("t") or 0) >= cur["t"]:
                x["zbord"][str(zone)] = {"c": int(float(e["c"])), "w": loops, "t": float(e.get("t") or 0)}
        # route paths the author set by hand (Questicus dev tools): the newest per step wins
        for k, e in as_dict(r.get("fpath")).items():
            e = as_dict(e)
            n = e.get("n")
            n = n if isinstance(n, list) else list(as_dict(n).values())
            if e.get("i") is None or len(n) < 4:
                continue
            cur = x["fpath"].get(str(k))
            if cur is None or float(e.get("t") or 0) >= cur["t"]:
                x["fpath"][str(k)] = {"i": int(float(e["i"])), "n": [round(float(v), 1) for v in n], "t": float(e.get("t") or 0)}
        # farming loops set by hand (EyeKneed): "<items>:<area>:<part>" -> x, y, kind (0 stop, 1 bend) ...; the newest
        # wins, a removed one goes back to the loop EyeKneed works out
        for k, e in as_dict(r.get("froute")).items():
            f = clean_froute(k, e)
            if f:
                cur = x["froute"].get(str(k))
                if cur is None or f["t"] >= cur["t"]:
                    x["froute"][str(k)] = f
        # spawn points of quest mobs the database didn't have (Questicus: seen standing out of combat)
        for key, pts in as_dict(r.get("nspawn")).items():
            pts = pts if isinstance(pts, list) else list(as_dict(pts).values())
            for e in pts:
                e = as_dict(e)
                if e.get("i") is not None and e.get("x") is not None and e.get("y") is not None:
                    x["nspawn"].setdefault(str(key), []).append(e)
        # zone border crossings players walked (Questicus Nav.lua): [continent]["zoneA-zoneB"] = {x, y, ...}
        for cont, prs in as_dict(r.get("zcross")).items():
            for pk, pts in as_dict(prs).items():
                pts = pts if isinstance(pts, list) else list(as_dict(pts).values())
                lst = x["zcross"].setdefault((int(cont), str(pk)), [])
                for j in range(0, len(pts) - 1, 2):
                    if isinstance(pts[j], (int, float)) and isinstance(pts[j + 1], (int, float)):
                        lst.append((float(pts[j]), float(pts[j + 1])))
        # respawn times measured at quest spots (Spots.lua): sum / count, shortest, "not back after"
        for key, e in as_dict(r.get("resp")).items():
            e = as_dict(e)
            key = str(key).replace(":", "")
            a = x["resp"].setdefault(key, {"n": 0, "s": 0.0, "lo": 0})
            a["n"] += int(e.get("n") or 0)
            a["s"] += float(e.get("s") or 0)
            a["lo"] = max(a["lo"], float(e.get("lo") or 0))
            if e.get("hi"):        # "found back by then": the respawn is at most this
                a["hi"] = min(a.get("hi") or 1e9, float(e.get("hi")))
        for npc, e in as_dict(r.get("ctype")).items():
            e = e if isinstance(e, list) else [as_dict(e).get(1), as_dict(e).get(2)]
            if e and e[0]:
                x["ctype"][int(npc)] = e
    # an NPC really offering a quest makes it a giver (fixes missing / wrong givers)
    for qid, npcs in x["qoff"].items():
        a = agg["qst"].setdefault(qid, {})
        for npc in npcs:
            a.setdefault("g", [])
            if "c:%d" % npc not in a["g"]:
                a["g"].append("c:%d" % npc)
    agg["x"] = x
    return x


def apply_extra(db, x, names=frozenset()):
    """Put Record.lua's tables in the master database (after Drop Tables, so recordings add to theirs). names: the
    NPC / object / area names of the sources and the client only (taken before recordings are merged - a stranger's
    recorded NPC name must not vouch for their own idg text; review round 2, R-7)."""
    if not x:
        return {}
    import features
    wrong = []
    db["ihz"] = features.heights(x.get("hz") or {}, db.get("spwz"), wrong, features.load_under())
    print("heights: %d keys, %d spots on the wrong floor left out" % (len(db["ihz"]), len(wrong)))
    # (master only, for working out timetables: {route: [[s, w, m, realm, at], ...]}, oldest first)
    db["shipobs"] = {k: [v[q] for q in sorted(v, key=lambda q: (q[1], q[0]))] for k, v in sorted((x.get("ship") or {}).items())}
    db["idg"] = features.dungeon_learn(x.get("dg") or {}, names)
    gold, skin = db.setdefault("gold", {}), db.setdefault("skin", {})
    for npc, g in x["gold"].items():
        if g["n"] < GOLD_MIN:
            continue
        gold[npc] = [int(round(g["c"] / g["n"])), g["lo"], g["hi"], g["n"]]   # ours replace Drop Tables
    for npc, e in x["skinl"].items():
        if e["n"] < SKIN_MIN:
            continue
        for it, c in e["i"].items():
            lst = skin.setdefault(it, [])
            ch = int(round(min(1.0, c / e["n"]) * 10000))
            for p in lst:
                if p[0] == npc:
                    p[1] = ch                    # ours replace Drop Tables
                    break
            else:
                lst.append([npc, ch])
            lst.sort(key=lambda p: -p[1])
    # fishing: [[item, chance x 10000], ...] per uiMap
    db["fish"] = {m: sorted([[it, int(round(min(1.0, c / e["n"]) * 10000))] for it, c in e["i"].items()],
                            key=lambda p: -p[1])
                  for m, e in x["fishl"].items() if e["n"] >= FISH_MIN}
    # flight masters: { at = node, nodes = { name = [cost, x, y] } }
    db["fcost"] = {npc: {"at": e.get("at"), "nodes": {str(n): (v if isinstance(v, list) else list(as_dict(v).values()))[:3]
                                                       for n, v in as_dict(e.get("nodes")).items()}}
                   for npc, e in x["fcost"].items()}
    db["trn"] = {npc: {str(n): (v if isinstance(v, list) else [as_dict(v).get(k) for k in range(1, 5)])
                       for n, v in as_dict(e.get("s")).items()} for npc, e in x["trn"].items()}
    # class training: every ability's cost and level per class, from class trainers players opened
    # ("Name (Rank 2)" -> [cost copper, level]); older recordings keep the state in the name: dropped
    import re
    train = {}
    for npc, e in x["trn"].items():
        cls = e.get("cls")
        if not cls:
            continue
        t = train.setdefault(str(cls), {})
        for n, v in as_dict(e.get("s")).items():
            v = v if isinstance(v, list) else [as_dict(v).get(k) for k in range(1, 5)]
            name = re.sub(r" \((available|unavailable|used)\)$", "", str(n))
            if v and v[0] is not None and len(v) > 1 and v[1] is not None:
                cur = t.get(name)
                if cur is None or (e.get("t") or 0) >= cur[2]:
                    t[name] = [int(v[0]), int(v[1]), e.get("t") or 0]
    db["train"] = {c: {n: v[:2] for n, v in t.items()} for c, t in train.items()}
    # quest rewards: WoW Forever's own numbers replace the base table (qrw: money, full XP, choices, fixed)
    db.setdefault("qrw", {})
    qfix = 0
    for qid, e in x["qinfo"].items():
        q = db["quest"].get(qid)
        if e.get("lv") and q:
            q[1] = e["lv"]                          # the level the game gives the quest
        ql = e.get("lv") or (q[1] if q else None)
        full = e.get("xb")
        if not full:                                # work back from a level with a penalty (not grey)
            for lv, xp in sorted(list((e.get("xl") or {}).items()) + list((e.get("act") or {}).items())):
                p = xp_penalty(ql, lv)
                if p > 0.1 and xp:
                    full = int(round(xp / p))
                    break
        if full:
            e["xb"] = full
        # recorded as giving no XP: that wins over the sources and the hand rows too
        lv0 = any(xp == 0 and xp_penalty(ql, p) == 1 for t in ("xl", "act") for p, xp in (e.get(t) or {}).items())
        none = bool(e.pop("xb0", None) or lv0) and not full
        if none:
            db.setdefault("_xp0", set()).add(int(qid))
        money = e.get("m", e.get("mact"))
        if full or money is not None or "ch" in e or "rw" in e or (none and db["qrw"].get(qid)):
            b = list(db["qrw"].get(qid) or [0, 0, None, None])
            b += [None] * (4 - len(b))
            new = [money if money is not None else b[0], 0 if none else full or b[1],
                   (e["ch"] or None) if "ch" in e else b[2], (e["rw"] or None) if "rw" in e else b[3]]
            if new != b:
                qfix += 1
            db["qrw"][qid] = new
        for k in ("xl", "act", "mact"):
            e.pop(k, None)
    # recorded quest dialog replaces the sources' (WoW Forever's own words, never overwritten)
    db.setdefault("qtext", {})
    for qid, e in x["qtext"].items():
        cur = dict(db["qtext"].get(qid) or {})
        for k in ("d", "o", "p", "c"):
            if k in e:
                cur[k] = e[k]
        cur["rec"] = 1                              # (recorded in game)
        db["qtext"][qid] = cur
    db.setdefault("qgreet", {})
    for key, (text, _) in x["qgreet"].items():
        db["qgreet"][key] = text
    db["qinfo"] = x["qinfo"]
    for qid, e in x["qinfo"].items():
        q = db["quest"].get(qid)
        if q and len(q) > 2 and not q[2] and e.get("minlv"):
            q[2] = e["minlv"]                       # the lowest level it was offered at, when nothing else says
        if e.get("item"):
            db["start"].setdefault(int(e["item"]), qid)   # item -> the quest it starts
    db["qmiss"] = {qid: {npc: v[1] for npc, v in npcs.items() if v[0] >= QMISS_MIN}
                   for qid, npcs in x["qmiss"].items()}
    db["qmiss"] = {q: v for q, v in db["qmiss"].items() if v}
    # reputation a quest gives: the server databases, then what Questicus saw in game (wins per quest)
    qrep = {int(k) if str(k).isdigit() else k: {str(f): v for f, v in (fs or {}).items()} for k, fs in (db.pop("qrepb", None) or {}).items()}
    qrep.update(x["qrep"])
    db["qrep"] = qrep
    db["zsub"] = x["zsub"]
    db["enc"] = x["enc"]
    # rares: where they're seen, and the shortest gap between two sightings (a respawn hint, seconds)
    rare = {}
    for npc, l in x["rare"].items():
        l = sorted(l, key=lambda s: s[0])
        gaps = [b[0] - a[0] for a, b in zip(l, l[1:]) if b[0] - a[0] > 600]
        rare[npc] = {"n": len(l), "gap": min(gaps) if gaps else None,
                     "at": [[s[1], s[2], s[3]] for s in l[-10:] if len(s) >= 4]}
    db["rare"] = rare
    # respawn seconds per creature / object ("c123" / "o456"): the measured average, never less than
    # the longest time it was seen still gone
    resp = {}
    for key, a in x["resp"].items():
        # (timings under 20 s are another mob of the kind wandering past; "not back after" far beyond the
        # timed respawn means it came back at another spawn point, not later)
        if a["n"] > 0 and a["s"] / a["n"] < 20:
            a["n"], a["s"] = 0, 0.0
        if a.get("hi") and a["hi"] < 20:
            a["hi"] = None
        if a["n"] > 0:
            t = a["s"] / a["n"]
            if t < a["lo"] <= t * 2.5:
                t = a["lo"] * 1.05
        elif a.get("hi") and a["lo"] > 0 and a["hi"] > a["lo"]:
            t = (a["lo"] + a["hi"]) / 2
        elif a.get("hi"):
            t = min(60, a["hi"])
        elif 0 < a["lo"] <= 900:
            t = a["lo"] * 1.25
        else:
            continue
        resp[key] = int(round(min(3600, max(10, t))))
    db["fpath"] = {k: {"i": v["i"], "n": v["n"]} for k, v in x["fpath"].items()}
    # (with its time: a player's own newer edit wins over it; a removed one ships as removed for the same reason)
    db["froute"] = {k: ({"del": True, "t": v["t"]} if v.get("del") else {"i": v["i"], "n": v["n"], "t": v["t"]})
                    for k, v in sorted((x.get("froute") or {}).items())}
    # new spawn points: more than 30 yards from every known one (and from each other) -> added to spw,
    # or to spm (map spots) for things the database only has map spots for
    added = 0
    for key, pts in sorted(x["nspawn"].items()):
        if not key[:1] in ("c", "o"):
            continue
        groups = db["spw"].get(key)
        if groups is not None or key not in db.get("spm", {}):
            groups = db["spw"].setdefault(key, [])
            for e in pts:
                i, px, py = int(float(e["i"])), float(e["x"]), float(e["y"])
                # every spot a player saw it at (also the ones near a known spawn): never dropped by hand, never
                # flagged as far (R-6; review: before the near check)
                db.setdefault("_nspawn", set()).add(("w", key, i, int(round(px)), int(round(py))))
                near = any(g[0] == i and any((g[k] - px) ** 2 + (g[k + 1] - py) ** 2 <= 900 for k in range(1, len(g) - 1, 2)) for g in groups)
                if near:
                    continue
                g = next((g for g in groups if g[0] == i), None)
                if g is None:
                    g = [i]
                    groups.append(g)
                g += [int(round(px)), int(round(py))]
                added += 1
        else:
            cur = db["spm"][key]
            for e in pts:
                if e.get("m") in (None, False) or e.get("mx") is None:
                    continue
                m, mx, my = str(int(float(e["m"]))), int(float(e["mx"])), int(float(e["my"]))
                db.setdefault("_nspawn", set()).add(("m", key, m, mx, my))
                lst = cur.setdefault(m, [])
                if any(abs(lst[j] - mx) <= 25 and abs(lst[j + 1] - my) <= 25 for j in range(0, len(lst) - 1, 2)):
                    continue
                lst += [mx, my]
                added += 1
    nspawn_added = added
    # border crossings: points within 40 yards are one crossing (their average), most walked first, 12 per pair
    zc = {}
    for (cont, pk), pts in sorted(x["zcross"].items()):
        cl = []
        for px, py in pts:
            for c in cl:
                if (c[0] / c[2] - px) ** 2 + (c[1] / c[2] - py) ** 2 < 40 * 40:
                    c[0] += px; c[1] += py; c[2] += 1
                    break
            else:
                cl.append([px, py, 1])
        cl.sort(key=lambda c: -c[2])
        flat = []
        for c in cl[:12]:
            flat += [int(round(c[0] / c[2])), int(round(c[1] / c[2]))]
        zc.setdefault(str(cont), {})[pk] = flat
    # removed by hand: crossings within 40 yards of a removed one go (and the list ships, so players' own
    # recordings near it are ignored too)
    zd = {}
    for (cont, pk), pts in sorted(x["zcrossDel"].items()):
        flat = zc.get(str(cont), {}).get(pk)
        if flat:
            keep = []
            for j in range(0, len(flat) - 1, 2):
                if not any((flat[j] - px) ** 2 + (flat[j + 1] - py) ** 2 <= 1600 for px, py in pts):
                    keep += [flat[j], flat[j + 1]]
            if keep:
                zc[str(cont)][pk] = keep
            else:
                del zc[str(cont)][pk]
        out = []
        for px, py in pts:
            out += [int(round(px)), int(round(py))]
        zd.setdefault(str(cont), {})[pk] = out
    db["zcross"] = zc
    db["zcrossDel"] = zd
    # zone outlines redrawn by hand replace ForeverDB's; their map loops m are worked out again from the
    # zone's UiMapAssignment placement (umaa), as import_terrain does (before 2026-12-07 m was just dropped:
    # Alterac, Arathi, Western Plaguelands, Hillsbrad and the Hinterlands had no m)
    def place_of(ui, mid, zone):
        best = None
        for row in (db.get("umaa") or {}).values():
            if not isinstance(row, list) or len(row) < 13 or row[0] != ui or row[1] != mid:
                continue
            score = (row[2] == zone, (row[3], row[4], row[5], row[6]) == (0, 0, 1, 1))
            if best is None or score > best[0]:
                best = (score, row)
        return best and best[1]

    def map_loops(row, loops):
        x0, y0, x1, y1 = float(row[7]), float(row[8]), float(row[10]), float(row[11])
        if x1 == x0 or y1 == y0:
            return None
        out = []
        for lp in loops:
            ml = []
            for j in range(0, len(lp) - 1, 2):
                x, y = lp[j], lp[j + 1]
                u = row[3] + (y1 - y) / (y1 - y0) * (row[5] - row[3])
                v = row[4] + (x1 - x) / (x1 - x0) * (row[6] - row[4])
                ml += [int(round(u * 1000)), int(round(v * 1000))]
            out.append(ml)
        return out

    ed = {}
    for zone, e in x["zbord"].items():
        # (the base's tables have int keys - a str key here made zbord mixed and json.dumps(sort_keys) failed:
        # builds of 2026-11-23 23:41 and 11-24 08:35)
        zone = int(zone) if str(zone).lstrip("-").isdigit() else zone
        if zone in db.get("zbord", {}):
            zb = db["zbord"][zone]
            zb["w"] = e["w"]
            zb.pop("m", None)
            row = zb.get("ui") and place_of(zb["ui"], zb.get("c", e["c"]), zone)
            m = row and map_loops(row, e["w"])
            if m:
                zb["m"] = m
        else:
            db.setdefault("zbord", {})[zone] = {"c": e["c"], "w": e["w"]}
        ed[str(e["c"])] = True
    db["zbordEd"] = ed
    walls = {}
    for (cont, wid), e in sorted(x["walls"].items()):
        if not e["del"] and len(e["n"]) >= 4:
            w = walls.setdefault(str(cont), {})[wid] = {"n": e["n"]}
            if e.get("f"):
                w["f"] = e["f"]          # "*" = a wall on every floor, "<area>:<n>" = that floor's (EverArrow)
    db["walls"] = walls
    # EverArrow: floors[cont][area] = {name, f = {[n] = {name, o = outline}}}, links[cont][id] = {a, lo, hi, n}
    def plain(v):
        if isinstance(v, dict):
            return {str(k): plain(e) for k, e in v.items() if k != "t"}
        return [plain(e) for e in v] if isinstance(v, list) else v
    for t in ("floors", "links"):
        out = {}
        for (cont, eid), e in sorted(x[t].items()):
            if not e.get("del"):
                out.setdefault(cont, {})[eid] = plain(e)
        db[t] = out
    # an object reported as "appears on a kill / item use" never gets a respawn time
    db["osummon"] = {k: 1 for k, n in x["osummon"].items() if n >= 2}
    for k in db["osummon"]:
        resp.pop(k, None)
    db["resp"] = resp
    # vendors: { item: {p price, s stack, n limited, c other costs, r requirements, u usable} }, and
    # the plain item -> vendors list gets every item seen for sale
    vendx = {}
    for npc, e in x["vendx"].items():
        rows = {}
        for it, row in as_dict(e.get("i")).items():
            row = as_dict(row)
            out = {"p": int(row.get("p") or 0), "s": int(row.get("s") or 1)}
            if row.get("n"):
                out["n"] = int(row["n"])
            if row.get("c"):
                out["c"] = [list(c) if isinstance(c, list) else list(as_dict(c).values()) for c in
                            (row["c"] if isinstance(row["c"], list) else list(as_dict(row["c"]).values()))]
            if row.get("r"):
                out["r"] = [str(t) for t in (row["r"] if isinstance(row["r"], list) else list(as_dict(row["r"]).values()))]
            if row.get("u") is False:
                out["u"] = False
            rows[int(it)] = out
            lst = db["vend"].setdefault(int(it), [])
            if isinstance(lst, list) and npc not in lst:
                lst.append(npc)
        if rows:
            vendx[npc] = rows
    db["vendx"] = vendx
    # limited stock: the vendor's count seen in game wins, the restock time stays from the server databases
    vlim = {npc: {int(it) if str(it).isdigit() else it: v for it, v in rows.items()}
            for npc, rows in (db.get("vlim") or {}).items()}
    db["vlim"] = vlim
    for npc, rows in vendx.items():
        for it, row in rows.items():
            if row.get("n"):
                cur = vlim.setdefault(npc, {}).get(it)
                vlim[npc][it] = [row["n"], cur[1] if cur and len(cur) > 1 else None]
    # profession ranks: which trainers teach each rank of each profession
    #   prank = {skill line: {step: [npc, ...]}}   step 1 Apprentice, 2 Journeyman, 3 Expert, 4 Artisan
    ts = db.get("tspell") or {}
    by_name = {v["n"]: (v["skill"], v["step"]) for v in ts.values() if isinstance(v, dict) and v.get("n") and v.get("step")}
    prank = {}
    def add_rank(skill, step, npc):
        lst = prank.setdefault(int(skill), {}).setdefault(int(step), [])
        if npc not in lst:
            lst.append(npc)
    for npc, tr in (db.get("trainer") or {}).items():
        for sp in (tr.get("s") or {}):
            v = ts.get(int(sp)) if str(sp).isdigit() else None
            v = v or ts.get(sp) or ts.get(str(sp)) or {}
            if isinstance(v, dict) and v.get("skill") and v.get("step"):
                add_rank(v["skill"], v["step"], npc)
    for npc, rows in (db.get("trn") or {}).items():        # trainers players opened in WoW Forever
        for name, row in rows.items():
            base = re.sub(r" \((available|unavailable|used)\)$", "", str(name))
            sub = row[4] if isinstance(row, list) and len(row) > 4 else None
            hit = by_name.get(base) or (by_name.get("%s %s" % (sub, base)) if sub else None)
            if hit:
                add_rank(hit[0], hit[1], npc)
    for s in prank.values():
        for lst in s.values():
            lst.sort()
    db["prank"] = prank
    db["oskill"] = x["oskill"]
    db["ctype"] = x["ctype"]
    for it, e in x["itemx"].items():
        if it not in db["item"]:
            db["item"][it] = [e[0], e[1]]
    db["itemx"] = x["itemx"]
    return {"questRewardsFromGame": qfix, "newSpawns": nspawn_added}


# ------------------------------------------------------------------ Drop Tables
# github.com/valcheffnet/DropTables data/shared.json (CC BY-SA 4.0): loot counts players record on WoW
# Forever (their own shares + Blackthornes Farmer (MIT), EG Link (CC BY 4.0) and Everloot (CC BY-SA 4.0)).
# Its rates replace a base rate after DT_RATE_MIN kills; our own recordings always win over it.
DT_CELLS = 50          # shared.json spots: a 50 x 50 grid per uiMap
DT_SKIN_MIN = 3        # skinned corpses before a skinning chance is kept


def load_droptables(path):
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def merge_droptables(agg, dt):
    """Add Drop Tables' counts to the recordings: loot per kill, kill spots, names and levels."""
    stats = {"mobs": 0, "kills": 0}
    if not dt:
        return stats
    for sid, m in (dt.get("mobs") or {}).items():
        if not str(sid).isdigit():
            continue
        npc = int(sid)
        kills = lootable = opened = 0
        items = {}
        for b in (m.get("buckets") or {}).values():
            kills += int(b.get("kills") or 0)
            lootable += int(b.get("lootable") or 0)
            opened += int(b.get("opened") or 0)
            for it, e in (b.get("items") or {}).items():
                items[int(it)] = items.get(int(it), 0) + int(e.get("drops") or 0)
        if kills > 0 and opened > 0:
            # chance per kill = lootable / kills * drops / opened (Drop Tables' own formula)
            share = min(1.0, lootable / kills) / opened
            a = agg.setdefault("dtloot", {}).setdefault("c:%d" % npc, {"n": 0, "i": {}})
            a["n"] += kills
            for it, d in items.items():
                a["i"][it] = a["i"].get(it, 0) + d * share * kills
            stats["mobs"] += 1
            stats["kills"] += kills
        sp = agg.setdefault("dtsp", {}).setdefault("c:%d" % npc, {})
        for mp, cells in (m.get("spots") or {}).items():
            lst = sp.setdefault(int(mp), [])
            for c, _ in sorted(cells.items(), key=lambda kv: -kv[1]):
                c = int(c)
                x = int(((c // DT_CELLS) + 0.5) / DT_CELLS * 1000)
                y = int(((c % DT_CELLS) + 0.5) / DT_CELLS * 1000)
                if len(lst) >= SPOT_MAX * 2:
                    break
                if not any(abs(lst[j] - x) <= SPOT_NEAR and abs(lst[j + 1] - y) <= SPOT_NEAR for j in range(0, len(lst), 2)):
                    lst += [x, y]
        if not sp:
            del agg["dtsp"]["c:%d" % npc]
    return stats


def droptables_tables(db, dt):
    """Tables only Drop Tables has: skinning (skin), money (gold), and npcs no other source knows."""
    if not dt:
        return
    skin, gold = db.setdefault("skin", {}), db.setdefault("gold", {})
    nyi = db.get("nyi") or {}
    for sid, m in (dt.get("mobs") or {}).items():
        if not str(sid).isdigit():
            continue
        npc = int(sid)
        if npc not in db["npc"] and m.get("name"):
            db["npc"][npc] = [m["name"], None, m.get("minLevel"), m.get("maxLevel"), 0]
        s = m.get("skins") or {}
        n = int(s.get("skinned") or 0)
        if n >= DT_SKIN_MIN:
            for it, e in (s.get("items") or {}).items():
                if not str(it).isdigit() or "i%s" % int(it) in nyi:      # never-in-game items stay out
                    continue
                lst = skin.setdefault(int(it), [])
                ch = int(round(min(1.0, int(e.get("drops") or 0) / n) * 10000))
                cur = next((p for p in lst if p[0] == npc), None)
                if cur is None:
                    lst.append([npc, ch])
                elif n >= DT_RATE_MIN:             # one row per npc; enough corpses replace the other rate
                    cur[1] = ch
                lst.sort(key=lambda p: -p[1])
        kills = lootable = opened = copper = 0
        lo = hi = None
        for b in (m.get("buckets") or {}).values():
            kills += int(b.get("kills") or 0)
            lootable += int(b.get("lootable") or 0)
            opened += int(b.get("opened") or 0)
            mo = b.get("money") or {}
            copper += int(mo.get("copper") or 0)
            if mo.get("min") is not None:
                lo = mo["min"] if lo is None else min(lo, mo["min"])
            if mo.get("max") is not None:
                hi = mo["max"] if hi is None else max(hi, mo["max"])
        if kills > 0 and opened > 0 and copper > 0:
            # average copper per kill, smallest and largest pile, kills counted
            gold[npc] = [int(round(min(1.0, lootable / kills) * copper / opened)), lo, hi, kills]


def who(key):
    """'c:123' -> ('c', 123)"""
    k, _, i = str(key).partition(":")
    return k, int(i)


# Undercity (uiMap 1458) lies under Tirisfal's Ruins of Lordaeron: same x / y, only the height tells them apart
UNDERGROUND = {1458: 25}     # uiMap -> highest z that is still inside it


def ui_place(db, mapid, x, y, z=None):
    """the smallest UiMap of the continent that holds the point -> (uiMap, x %, y %), or None. umaa rows:
    [uiMap, map, area, fx0, fy0, fx1, fy1, x0, y0, z0, x1, y1, z1] (world x = north, y = west)"""
    best = None
    for r in (db.get("umaa") or {}).values():
        if not isinstance(r, list) or len(r) < 12 or r[1] != mapid:
            continue
        x0, y0, x1, y1 = r[7], r[8], r[10], r[11]
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        top = UNDERGROUND.get(r[0])
        if top is not None and (z is None or z > top):
            continue
        area = (x1 - x0) * (y1 - y0)
        if best is None or area < best[0]:
            fx0, fy0, fx1, fy1 = r[3], r[4], r[5], r[6]
            ux = fx0 + (y1 - y) / (y1 - y0) * (fx1 - fx0)
            uy = fy0 + (x1 - x) / (x1 - x0) * (fy1 - fy0)
            best = (area, r[0], round(ux * 100, 1), round(uy * 100, 1))
    return best and best[1:]


def mailbox_places(db):
    """spf.Mailboxes rows get z (the server databases' spawn height, spwz) and ui / ux / uy = the in-game map the
    mailbox is on and its position there in percent - Undercity's mailbox is under Tirisfal's ruins, so x / y alone
    put its icon in the ruins (CurseForge comment, 2026-12-10)"""
    mb = (db.get("spf") or {}).get("Mailboxes") or {}
    if not mb:
        return
    names = {str(k) for k, v in (db.get("obj") or {}).items() if (v[0] if isinstance(v, list) and v else v) == "Mailbox"}
    pts = []
    for k in names:
        for g in (db.get("spwz") or {}).get("o" + k) or []:
            for i in range(1, len(g) - 2, 3):
                pts.append((g[0], g[i], g[i + 1], g[i + 2]))
    n = 0
    for m in mb.values():
        if not isinstance(m, dict) or m.get("x") is None:
            continue
        z = None
        near = [(abs(px - m["x"]) + abs(py - m["y"]), pz) for mp, px, py, pz in pts if mp == m.get("map")]
        near = [t for t in near if t[0] <= 4]
        if near:
            z = min(near)[1]
            m["z"] = z
        place = ui_place(db, m.get("map"), m["x"], m["y"], z)
        if place:
            m["ui"], m["ux"], m["uy"] = place
            n += 1
    print("mailboxes: %d of %d placed on their in-game map (ui / ux / uy)" % (n, len(mb)))


def build(base, agg):
    db = {k: keyed(v) for k, v in base.items() if k != "meta"}
    for k in ["npc", "obj", "item", "quest", "qg", "qe", "drop", "odrop", "idrop", "vend", "rew", "start", "world", "spw"]:
        db.setdefault(k, {})
    # map positions from the addon databases (Forever maps) for anything without world coordinates
    db["spm"] = {k: v for k, v in (db.get("spz") or {}).items() if k not in db["spw"]}
    db["vp"], db["seen"] = {}, {}
    # never implemented in WoW Forever (AllTheThings), e.g. the beta event's Molten Core look-alikes that low-level
    # creatures dropped on the beta's last day: no source's drop / vendor / container rows for them (recorded on the
    # live servers by our own recorders still counts - those come in below)
    nyi = {int(k[1:]) for k in (db.get("nyi") or {}) if str(k).startswith("i") and str(k)[1:].isdigit()}
    removed = 0
    for t in ("drop", "odrop", "idrop", "vend", "world", "start", "skin"):
        for it in list((db.get(t) or {}).keys()):
            if it in nyi:
                del db[t][it]
                removed += 1
    for key in list((agg.get("dtloot") or {}).keys()):
        e = agg["dtloot"][key]
        for it in [i for i in e["i"] if i in nyi]:
            del e["i"][it]
            removed += 1
    print("never implemented: %d items, %d source rows left out" % (len(nyi), removed))
    # quests never in the game (fixes.json "q<id>", e.g. 7741 "<NYI> <TXT>"): no quest row, giver, ender or chain
    nyq = {int(k[1:]) for k in (db.get("nyi") or {}) if str(k).startswith("q") and str(k)[1:].isdigit()}
    for q in nyq:
        for t in ("quest", "qg", "qe", "qx", "qsp", "qtxt"):
            if isinstance(db.get(t), dict):
                db[t].pop(q, None)
                db[t].pop(str(q), None)
    # ... and items don't point at them as a reward (rew = {item: [quests]}) or a quest they start (start = {item: quest})
    # (removed before the recordings go in: a quest our own recordings saw in game is real - THE RULE)
    for it, qs in list((db.get("rew") or {}).items()):
        if isinstance(qs, list) and any(int(x) in nyq for x in qs if str(x).isdigit()):
            left = [x for x in qs if not (str(x).isdigit() and int(x) in nyq)]
            if left:
                db["rew"][it] = left
            else:
                del db["rew"][it]
    for it, q in list((db.get("start") or {}).items()):
        if str(q).isdigit() and int(q) in nyq:
            del db["start"][it]
    print("never implemented: %d quests left out" % len(nyq))
    # names / levels
    oname = agg.get("_oname") or set()       # names only other players gave: fill a missing name, never replace one
    for npc, e in agg["npc"].items():
        b = db["npc"].get(npc)
        if b is None:
            db["npc"][npc] = [e[0], None, e[1], e[2], e[3] or 0]
        else:
            if ("npc", npc) in oname:
                n = others_name(db, agg, "npc", npc, b[0])
                if n:
                    b[0] = n
            elif e[0]:
                b[0] = e[0]
            if isinstance(e[1], int) and e[1] != 0:
                b[2], b[3] = e[1], e[2]
            if e[3] is not None:
                b[4] = e[3]
    for oid, e in agg["obj"].items():
        if ("obj", oid) in oname and oid in db["obj"]:
            n = others_name(db, agg, "obj", oid, (db["obj"].get(oid) or [None])[0])
            if n:
                db["obj"][oid] = [n] + list(db["obj"][oid] or [])[1:]
            continue
        db["obj"][oid] = [e[0]]
    for it, e in agg["item"].items():
        b = db["item"].get(it)
        if ("item", it) in oname and b:
            n = others_name(db, agg, "item", it, b[0])
            if n:
                b[0] = n
            continue
        # what we saw in game wins name and quality; every other field (level, class, slot ...) stays
        row = list(b) if b else [None, None, None]
        row[0] = e[0]
        if e[1] is not None:
            row[1] = e[1]
        db["item"][it] = row
    # loot: Drop Tables first (other players' counts), then our own recordings on top
    field = {"c": "drop", "o": "odrop", "i": "idrop"}
    for key, e in agg.get("dtloot", {}).items():
        kind, sid = who(key)
        f = field.get(kind)
        if not f or e["n"] <= 0:
            continue
        db["seen"].setdefault(kind + str(sid), {it: [int(round(c)), e["n"]] for it, c in e["i"].items()})
        for it, c in e["i"].items():
            ch = int(round(min(1.0, c / e["n"]) * 10000))
            lst = db[f].setdefault(it, [])
            cur = next((p for p in lst if p[0] == sid), None)
            if cur is None:
                if e["n"] >= DT_NEW_MIN:          # also when no source lists the item (one kill isn't a 100% drop)
                    lst.append([sid, ch])
            elif e["n"] >= DT_RATE_MIN:
                cur[1] = ch
            lst.sort(key=lambda p: -p[1])
    for key, e in agg["loot"].items():
        kind, sid = who(key)
        f = field.get(kind)
        if not f or e["n"] <= 0:
            continue
        db["seen"][kind + str(sid)] = {it: [int(round(c)), e["n"]] for it, c in e["i"].items()}
        for it, c in e["i"].items():
            ch = int(round(min(1.0, c / e["n"]) * 10000))
            lst = db[f].setdefault(it, [])
            cur = next((p for p in lst if p[0] == sid), None)
            if cur is None:
                lst.append([sid, ch])            # recorded in WoW Forever: always kept
            else:
                cur[1] = ch                      # and its chance always replaces the base / Drop Tables one
            lst.sort(key=lambda p: -p[1])
    # (v8) recent drop rates: the same as seen, from the last RECENT_WEEKS weeks of players' weekly tallies
    cur = int((agg.get("_now") or datetime.datetime.now(datetime.timezone.utc).timestamp()) // 604800)
    recent = {}
    for wk, t in (agg.get("lootw") or {}).items():
        if cur - RECENT_WEEKS < wk <= cur + 1:
            for key, e in t.items():
                kind, sid = who(key)
                if kind not in field or e["n"] <= 0:
                    continue
                r = recent.setdefault(kind + str(sid), {"n": 0, "i": {}})
                r["n"] += e["n"]
                for it, c in e["i"].items():
                    r["i"][it] = r["i"].get(it, 0) + c
    db["seenr"] = {k: {it: [int(c), r["n"]] for it, c in r["i"].items()} for k, r in recent.items() if r["i"]}
    # vendors
    for npc, lst in agg["vend"].items():
        for it, v in lst.items():
            if it == "t":
                continue
            it = int(it)
            vl = db["vend"].setdefault(it, [])
            if npc not in vl:
                vl.append(npc)
            v = v if isinstance(v, list) else [as_dict(v).get(k) for k in range(1, 5)]
            db["vp"].setdefault(npc, {})[it] = (v + [None] * 4)[:4]
    # gossip hand-overs: gift[key] = [items] (creature "c123" / object "o456"), only for known npcs / objects / items
    for key, items in (agg.get("gift") or {}).items():
        tbl = "npc" if key[0] == "c" else "obj"
        if key[1:] not in (db.get(tbl) or {}) and int(key[1:]) not in (db.get(tbl) or {}):
            continue
        keep = sorted(it for it in items if str(it) in (db.get("item") or {}) or it in (db.get("item") or {}))
        if keep:
            gl = db.setdefault("gift", {}).setdefault(key, [])
            gl.extend(it for it in keep if it not in gl)
    # services seen in game add to the server databases' npcflag letters
    order = "vritbasfq"
    for npc, s in (agg.get("svc") or {}).items():
        nsvc = db.setdefault("nsvc", {})
        key = npc if npc in nsvc or str(npc) not in nsvc else str(npc)
        have = nsvc.get(key, "")
        nsvc[key] = "".join(sorted(set(have) | set(s), key=lambda c: order.index(c) if c in order else 99))
    # quests
    for qid, e in agg["qst"].items():
        b = db["quest"].get(qid)
        db["quest"][qid] = [e.get("n") or (b[0] if b else None), e.get("lv") or (b[1] if b else None), b[2] if b else None]
        for src, dst in (("g", "qg"), ("e", "qe")):
            for w in e.get(src, []):
                w = str(w).replace(":", "")
                lst = db[dst].setdefault(qid, [])
                if w not in lst:
                    lst.append(w)
        for it in e.get("r", []) + e.get("c", []):
            lst = db["rew"].setdefault(int(it), [])
            if qid not in lst:
                lst.append(qid)
    # quest objective areas / sources seen in game (Questicus)
    db["qsp"] = {q: {m: p for m, p in maps.items() if p} for q, maps in agg["qsp"].items()}
    db["qsrc"] = {}
    for q, srcs in agg["qsrc"].items():
        # a source needs two credits at least (one kill just before some progress is chance), and
        # once an object is a source, creatures with far fewer credits are left out
        top_o = max([c for k, c in srcs.items() if str(k).startswith("o")] or [0])
        keep = [k for k, c in sorted(srcs.items(), key=lambda kv: -kv[1])
                if c >= 2 and not (str(k).startswith("c") and top_o >= 3 * c)]
        if keep:
            db["qsrc"][q] = keep
    db["ptl"] = {k: v for k, v in agg["ptl"].items() if v}
    db["qwk"] = {q: [round(a[0] / a[1]), a[1]] for q, a in agg["qwk"].items() if a[1] > 0}
    # map spots (Drop Tables' kill spots, then ours)
    for key, maps in list(agg.get("dtsp", {}).items()) + list(agg["sp"].items()):
        kind, sid = who(key)
        cur = db["spm"].setdefault(kind + str(sid), {})
        for m, pts in maps.items():
            lst = cur.setdefault(str(m), [])
            for k in range(0, len(pts) - 1, 2):
                if not any(abs(lst[j] - pts[k]) <= SPOT_NEAR and abs(lst[j + 1] - pts[k + 1]) <= SPOT_NEAR for j in range(0, len(lst) - 1, 2)):
                    lst += [pts[k], pts[k + 1]]
    remove_spots(db, agg["removed"])      # last: also catches spots players recorded themselves
    return db


REMOVE_WORLD = 12       # yards
REMOVE_MAP = 15         # 0-1000 map units
OWN_NEAR, OWN_NEAR_MAP = 30, 25   # a spot a player saw protects the spawn points this near (the new-spawn radius)


def remove_spots(db, removed):
    """Delete spw / spm points near the spots players removed in game."""
    n = 0
    for key, spots in removed.items():
        world = [(int(float(e.get("i") or -1)), float(e.get("x") or 0), float(e.get("y") or 0)) for e in spots if e.get("i") is not None]
        maps = [(int(float(e.get("m"))), int(float(e.get("mx"))), int(float(e.get("my")))) for e in spots
                if e.get("m") not in (None, False) and e.get("mx") is not None and e.get("my") is not None]
        groups = db.get("spw", {}).get(key)
        if groups:
            keep = []
            for g in groups:
                inst, pts = g[0], g[1:]
                out = [inst]
                for k in range(0, len(pts) - 1, 2):
                    x, y = pts[k], pts[k + 1]
                    if any(i == inst and abs(x - rx) <= REMOVE_WORLD and abs(y - ry) <= REMOVE_WORLD for i, rx, ry in world):
                        n += 1
                        continue
                    out += [x, y]
                if len(out) > 1:
                    keep.append(out)
            db["spw"][key] = keep
        cur = db.get("spm", {}).get(key)
        if cur:
            for m in list(cur.keys()):
                pts = cur[m]
                out = []
                for k in range(0, len(pts) - 1, 2):
                    x, y = pts[k], pts[k + 1]
                    if any(str(mm) == str(m) and abs(x - rx) <= REMOVE_MAP and abs(y - ry) <= REMOVE_MAP for mm, rx, ry in maps):
                        n += 1
                        continue
                    out += [x, y]
                cur[m] = out
    db.setdefault("meta", {})["removedSpots"] = n
    return n


def digest(db):
    # (shipobs is in no addon folder: a new ride alone is no reason for a release - it goes out with the next change)
    db = {k: v for k, v in db.items() if k != "shipobs"}
    return hashlib.sha256(json.dumps(db, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def chain_prereqs(db):
    """A quest that another quest names as its next one (qx 7) but has no prerequisite of its own
    (qx 3 / 4) needs one of those quests first. QuestieDB often has only the forward link, e.g.
    The Goblin Trader -> Smuggler's Paradise. Returns how many quests got a prerequisite."""
    qx = db.get("qx") or {}
    prev = {}
    for q, row in qx.items():
        if len(row) > 6 and row[6]:
            prev.setdefault(int(row[6]), set()).add(int(q))
    n = 0
    for q, prevs in prev.items():
        row = qx.get(q) if q in qx else qx.get(str(q))
        if row is None:
            continue
        has = (len(row) > 2 and row[2]) or (len(row) > 3 and row[3])
        if has:
            continue
        while len(row) < 3:
            row.append(None)
        row[2] = sorted(prevs)
        n += 1
    return n


# test / placeholder creatures from the server databases (GM test NPCs, "World X Trainer", [UNUSED], [PH],
# Placeholder, TEST, Debug, Only GM can see it, DNT): never in the release unless players met them in WoW Forever
TEST_NPC = re.compile(r"(^World .*Trainer$)|\[(UNUSED|PH)\]|\bUNUSED\b|Placeholder|\btest\b|\bDEBUG\b|\bDebug\b"
                      r"|Only GM can see it|\bDNT\b", re.I)


def side_at(db, mp, x, y):
    """'a' / 'h' / '' for a world point: its zone (agrid) and that zone's AreaTable faction group (2 / 4)"""
    g = (db.get("agrid") or {}).get(mp) or (db.get("agrid") or {}).get(str(mp))
    if not g:
        return ""
    o, c = g.get("o"), g.get("c")
    row, col = int((o - x) / c), int((o - y) / c)
    line = (g.get("z") or {}).get(row) or (g.get("z") or {}).get(str(row))
    if not line:
        return ""
    at, zone = 0, 0
    for run in line.split(","):
        z, n = run.split("*")
        if at + int(n) > col:
            zone = int(z)
            break
        at += int(n)
    def side_of(aid):
        a = (db.get("area") or {}).get(aid) or (db.get("area") or {}).get(str(aid))
        return a[4] if isinstance(a, list) and len(a) > 4 else 0
    side = side_of(zone)
    if side not in (2, 4):
        # a contested zone: the town (sub-zone) the point stands in decides (abord outlines, even-odd)
        for aid, e in (db.get("abord") or {}).items():
            if not isinstance(e, dict) or str(e.get("z")) != str(zone) or side_of(aid) not in (2, 4):
                continue
            inside = False
            for lp in e.get("w") or []:
                pts = list(zip(lp[0::2], lp[1::2]))
                for i in range(len(pts)):
                    (x1, y1), (x2, y2) = pts[i - 1], pts[i]
                    if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-9) + x1:
                        inside = not inside
            if inside:
                side = side_of(aid)
                break
    return "a" if side == 2 else "h" if side == 4 else ""


PROF_SKILLS = {164: "Blacksmithing", 165: "Leatherworking", 171: "Alchemy", 182: "Herbalism", 185: "Cooking", 186: "Mining",
               197: "Tailoring", 202: "Engineering", 333: "Enchanting", 356: "Fishing", 393: "Skinning", 129: "First Aid",
               142: "Survival", 633: "Lockpicking", 755: "Jewelcrafting", 773: "Inscription"}


def profession_spells(db):
    """the newest client decides which profession a recipe belongs to and when it turns yellow / green / grey:
    - recipes the client removed (slagone, e.g. the old Alchemy healing potions now made with First Aid) leave
      sla / smake
    - smake for a profession spell with no CREATE_ITEM effect: the item with exactly the spell's name (unique)
    - skt[spell] = [skill line, learnable at, yellow at, green at, grey at] (SkillLineAbility: MinSkillLineRank or the
      trainer's / recipe's requirement, TrivialSkillLineRankLow, (low + high) / 2, TrivialSkillLineRankHigh)"""
    # items: fill what the older tables miss from the newest client's ItemSparse (never overwrites a known value)
    items, iprice, filled = db.setdefault("item", {}), db.setdefault("iprice", {}), 0
    for i, sp_ in (db.pop("isparse", None) or {}).items():
        row = items.get(i) if i in items else items.get(int(i)) if str(i).isdigit() else None
        key = i if i in items else int(i) if str(i).isdigit() and int(i) in items else i
        if row is None:
            if not sp_[0]:
                continue
            row = items[key] = [None] * 14
        while len(row) < 14:
            row.append(None)
        changed = False
        for slot, v in zip((0, 1, 2, 3, 8, 9, 10, 12, 13), sp_[:7] + list(sp_[9:11])):
            if row[slot] is None and v not in (None, ""):
                row[slot], changed = v, True
        filled += changed
        if (sp_[7] or sp_[8]) and key not in iprice and str(key) not in iprice:
            iprice[key] = [sp_[7] or 0, sp_[8] or 0]
    gone = {str(k) for k in (db.get("slagone") or {})}
    sla, smake = db.get("sla") or {}, db.get("smake") or {}
    # an old recipe Forever replaced with its own (same name, same profession; the old one can't be learned any more,
    # AcquireMethod 3) - e.g. the classic Basic Campfire 818 -> Forever's Basic Campfire 1229737 (makes a Campfire Kit)
    spells = db.get("spell") or {}
    sname = lambda k: ((spells.get(str(k)) or spells.get(k) or {}) if isinstance(spells, dict) else {}).get("n")
    live = {}
    for k, rows in sla.items():
        r = (rows or [[None] * 5])[0]
        if isinstance(r, list) and len(r) > 4 and r[4] != 3 and sname(k):
            live.setdefault((r[0], sname(k)), k)
    slaold = {}
    for k, rows in list(sla.items()):
        r = (rows or [[None] * 5])[0]
        if isinstance(r, list) and len(r) > 4 and r[4] == 3 and r[0] in PROF_SKILLS and (r[0], sname(k)) in live \
                and str(live[(r[0], sname(k))]) != str(k):          # professions only: class ranks share names on purpose
            slaold[k] = int(live[(r[0], sname(k))])
            gone.add(str(k))
    db["slaold"] = slaold
    for k in list(sla):
        if str(k) in gone:
            del sla[k]
    for k in list(smake):
        if str(k) in gone:
            del smake[k]
    names = {}
    for i, r in (db.get("item") or {}).items():
        if isinstance(r, list) and r and r[0]:
            names.setdefault(r[0], []).append(i)
    spells = db.get("spell") or {}
    learn = {}
    for tr in (db.get("trainer") or {}).values():
        for sp, row in ((tr.get("s") or {}).items() if isinstance(tr, dict) else ()):
            if isinstance(row, list) and len(row) > 2 and row[2]:
                learn[str(sp)] = max(learn.get(str(sp), 0), row[2])
    for i, effs in (db.get("ieff") or {}).items():  # a recipe / blueprint teaches its spell (trigger 6): its skill rank
        row = items.get(i) if i in items else items.get(int(i)) if str(i).isdigit() else None
        rank = row[10] if isinstance(row, list) and len(row) > 10 else None
        for e in effs or []:
            if isinstance(e, list) and len(e) > 1 and e[1] == 6 and e[0] and rank:
                learn[str(e[0])] = max(learn.get(str(e[0]), 0), rank)
    ts = db.get("tspell") or {}
    for sp, v in ts.items():                       # a trainer spell teaches another: the learned one needs the rank too
        if isinstance(v, dict) and v.get("learn") and str(sp) in learn:
            learn.setdefault(str(v["learn"]), learn[str(sp)])
    skt, named = {}, 0
    for sp, rows in sla.items():
        for row in rows or []:
            if not isinstance(row, list) or len(row) < 4 or row[0] not in PROF_SKILLS:
                continue
            lo, hi = row[2] or 0, row[3] or 0
            if hi:
                skt[str(sp)] = [row[0], max(row[1] or 1, learn.get(str(sp), 0)) or 1, lo, (lo + hi) // 2, hi]
            if str(sp) not in smake and int(sp) not in smake:
                n = (spells.get(str(sp)) or spells.get(int(sp)) or {}).get("n") if isinstance(spells, dict) else None
                if n and len(names.get(n, [])) == 1:
                    smake[sp] = int(names[n][0])
                    named += 1
            break
    db["skt"] = skt
    db["smake"] = smake
    # sfitem[focus] = items that put one down: an item whose use spell places objects (sobj) and is named like the
    # focus ("Iron Oven"), or a campfire kit (the spell "allows cooking") for the Cooking Fire focus (4)
    sobj, sf, sfitem = db.get("sobj") or {}, db.get("sfocus") or {}, {}
    byname = {v: k for k, v in sf.items()}
    for i, effs in (db.get("ieff") or {}).items():
        row = items.get(i) if i in items else items.get(int(i)) if str(i).isdigit() else None
        for e in effs or []:
            if not (isinstance(e, list) and e and e[0] and e[1] == 0 and (str(e[0]) in sobj or e[0] in sobj)):
                continue
            desc = ((spells.get(str(e[0])) or spells.get(e[0]) or {}) if isinstance(spells, dict) else {}).get("d") or ""
            f = byname.get(row[0]) if isinstance(row, list) and row else None
            if f is None and "allows cooking" in desc.lower():
                f = 4
            if f is not None:
                lst = sfitem.setdefault(str(f), [])
                if int(i) not in lst:
                    lst.append(int(i))
    db["sfitem"] = sfitem
    return len(gone), named, len(skt), filled, len(slaold), sum(len(v) for v in sfitem.values())


# reputation discount at a faction's vendors and trainers, by standing (0 Hated, 1 Hostile, 2 Unfriendly, 3 Neutral,
# 4 Friendly, 5 Honored, 6 Revered, 7 Exalted - as in the item rows' required standing): WoW Forever follows Classic Era -
# 10% from Honored on, nothing more at Revered / Exalted (what players confirm; later expansions had 5/10/15/20).
# fixes.json "repdisc" can replace it, e.g. {"4": 5, "5": 10, "6": 15, "7": 20}
REP_DISCOUNT = {"4": 0, "5": 10, "6": 10, "7": 10}


def kovarel_fill(db, k):
    """Kovarel's reputation reference (https://kovarel.com/wow-forever/factions, used with permission) fills what
    the other sources miss - it never replaces them (THE RULE: the Forever client + our recordings win):
    - a reward item a quartermaster sells that no vendor list has -> vend[item] gets that npc (e.g. Bryanna
      Embreeze's Theramore Expeditionary Force rewards), so rprice / repnpc pick it up;
    - a quest's reputation with a faction that qrep doesn't have -> qrep[quest][faction];
    - kvrep[faction] = {standing: [items]} kept for kovarel_after (repitem gaps), kvqm = quartermasters, kvside."""
    if not k or not isinstance(k.get("factions"), dict):
        return None
    vend, qrep, npcs = db.setdefault("vend", {}), db.setdefault("qrep", {}), db.get("npc") or {}
    known = lambda t, key: key if key in t else str(key) if str(key) in t else int(key) if str(key).isdigit() and int(key) in t else None
    items, vrows, qadd, qms = 0, 0, 0, 0
    kvrep, kvqm, kvside = {}, {}, {}
    for f, e in k["factions"].items():
        f = str(f)
        if e.get("side"):
            kvside[f] = e["side"]
        for st, item, npc in e.get("rewards") or []:
            items += 1
            kvrep.setdefault(f, {}).setdefault(str(st), []).append(int(item))
            if npc:
                kvqm.setdefault(f, set()).add(int(npc))
                key = known(vend, item)
                lst = vend.setdefault(key if key is not None else int(item), [])
                if not any((n[0] if isinstance(n, list) else n) == npc for n in lst):
                    lst.append(int(npc))
                    vrows += 1
        for npc in e.get("qm") or []:
            kvqm.setdefault(f, set()).add(int(npc))
        for q, rep in e.get("quests") or []:
            key = known(qrep, q)
            cur = qrep.setdefault(key if key is not None else int(q), {})
            if f not in cur and (int(f) if f.isdigit() else f) not in cur:
                cur[f] = int(rep)
                qadd += 1
    for f, ns in kvqm.items():
        qms += len(ns)
    db["_kv"] = {"rep": kvrep, "qm": {f: sorted(n) for f, n in kvqm.items()}, "side": kvside}
    return items, vrows, qadd, qms


def kovarel_after(db):
    """after reputation_prices: Kovarel's reward items / quartermasters / sides fill repitem / repnpc / rfaci gaps;
    kovrep = {faction: {standing: [items]}} as Kovarel lists them (rewards by standing, incl. ones without an
    ItemSparse reputation requirement)"""
    kv = db.pop("_kv", None) or {}
    repitem, repnpc, rfaci = db.setdefault("repitem", {}), db.setdefault("repnpc", {}), db.get("rfaci") or {}
    for f, by in kv.get("rep", {}).items():
        have = {int(i) for lst in (repitem.get(f) or {}).values() for i in lst}
        for st, lst in by.items():
            add = [i for i in lst if i not in have]
            if add:
                repitem.setdefault(f, {}).setdefault(st, []).extend(add)
    for f, ns in kv.get("qm", {}).items():
        q = repnpc.setdefault(f, {}).setdefault("q", [])
        q.extend(n for n in ns if n not in q)
    for f, side in kv.get("side", {}).items():
        info = rfaci.get(f) if f in rfaci else rfaci.get(int(f)) if f.isdigit() else None
        if isinstance(info, list) and info and not info[0]:
            info[0] = side
    db["kovrep"] = kv.get("rep", {})


def reputation_prices(db, fixes):
    """nrep[npc] = reputation faction of a vendor / trainer (its faction template -> FactionTemplate -> Faction);
    rdisc = {standing: % off}; rprice[item] = [base, Friendly, Honored, Revered, Exalted] buy price in copper for every
    item a reputation vendor sells (the game rounds down)"""
    disc = dict(REP_DISCOUNT)
    disc.update({str(k): v for k, v in ((fixes or {}).get("repdisc") or {}).items()})
    ftrep, tmpl = db.get("ftrep") or {}, db.get("nftmpl") or {}
    svc = db.get("nsvc") or {}
    get = lambda t, k: t.get(k) if k in t else t.get(str(k)) if str(k) in t else t.get(int(k)) if str(k).isdigit() else None
    nrep = {}
    for npc, ft in tmpl.items():
        f = get(ftrep, ft)
        s = get(svc, npc) or ""
        if f and ("v" in s or "t" in s or "f" in s or "r" in s):
            nrep[npc] = f
    rprice, iprice = {}, db.get("iprice") or {}
    for item, npcs in (db.get("vend") or {}).items():
        if not any(get(nrep, n[0] if isinstance(n, list) else n) for n in npcs or []):
            continue
        p = get(iprice, item)
        base = p[0] if isinstance(p, list) and p and p[0] else None
        if base:
            rprice[item] = [base] + [base * (100 - disc.get(st, 0)) // 100 for st in ("4", "5", "6", "7")]
    # each reputation's world: repitem[faction] = {standing: [items it needs that standing for]} (ItemSparse
    # MinFactionID / MinReputation), repnpc[faction] = {"q": quartermasters (sell those items), "d": vendors / trainers
    # whose prices follow it}, repquest[faction] = quests that give it, repkill[faction] = creatures that give it
    items = db.get("item") or {}
    repitem, sellers = {}, {}
    for i, row in items.items():
        if isinstance(row, list) and len(row) > 13 and row[12] and row[13] is not None:
            repitem.setdefault(str(row[12]), {}).setdefault(str(row[13]), []).append(int(i))
            for n in get(db.get("vend") or {}, i) or []:
                sellers.setdefault(str(row[12]), set()).add(int(n[0] if isinstance(n, list) else n))
    # quartermasters by their in-game title too: "<faction> Quartermaster" (finds ones no vendor list has yet,
    # e.g. Bryanna Embreeze <Theramore Expeditionary Force Quartermaster>)
    byname = {str(v).lower(): str(k) for k, v in (db.get("rfac") or {}).items()}
    for n, row in (db.get("npc") or {}).items():
        sub = row[1] if isinstance(row, list) and len(row) > 1 else None
        if isinstance(sub, str) and sub.lower().endswith(" quartermaster") and sub[:-len(" quartermaster")].lower() in byname:
            sellers.setdefault(byname[sub[:-len(" quartermaster")].lower()], set()).add(int(n))
    repnpc = {}
    for f, ns in sellers.items():
        repnpc.setdefault(f, {})["q"] = sorted(ns)
    for n, f in nrep.items():
        repnpc.setdefault(str(f), {}).setdefault("d", []).append(int(n))
    repquest, repkill = {}, {}
    for q, fs in (db.get("qrep") or {}).items():
        for f, v in (fs or {}).items():
            if v and v > 0:
                repquest.setdefault(str(f), []).append(int(q))
    for n, rows in (db.get("krep") or {}).items():
        for r in rows or []:
            if r[0] and r[1] and r[1] > 0:
                repkill.setdefault(str(r[0]), []).append(int(n))
    # side: up the parent chain to Horde (67) / Alliance (469), else from its quartermasters' sides (nfac "A" / "H")
    rfaci, nfac = db.get("rfaci") or {}, db.get("nfac") or {}
    for f, info in rfaci.items():
        if not isinstance(info, list) or not info:
            continue
        p, seen, side = f, set(), None
        while p and str(p) not in seen:
            seen.add(str(p))
            if str(p) in ("67", "469"):
                side = "h" if str(p) == "67" else "a"
                break
            p = (get(rfaci, p) or [None, None])[1]
        if side is None:
            sides = {get(nfac, n) for n in (repnpc.get(str(f)) or {}).get("q", [])} - {None}
            side = "a" if sides == {"A"} else "h" if sides == {"H"} else None
        if side:
            info[0] = side
    db["repitem"], db["repnpc"], db["repquest"], db["repkill"] = repitem, repnpc, repquest, repkill
    db["nrep"], db["rdisc"], db["rprice"] = nrep, disc, rprice
    db.pop("nftmpl", None), db.pop("ftrep", None)
    return len(nrep), len(rprice)


# Classic Era: the enchanting skill an item needs to be disenchanted, by item level (green / blue / purple
# weapons and armour): [[up to item level, skill], ...]
DE_SKILL = [[20, 1], [25, 25], [30, 50], [35, 75], [40, 100], [45, 125], [50, 150], [55, 175], [60, 200], [65, 225],
            [70, 250], [80, 275], [999, 300]]


def disenchanting(db, x):
    """idis[item] = disenchant loot id: the server's DisenchantID, else the newest client's ItemDisenchantLoot rule
    (class / sub class / quality / item level - covers Forever's new items); dloot[id] = [[result, chance x100, min, max]]
    from the server; dis[item] = what disenchanting it gave in game ({n, r = [[result, chance x10000, avg amount x100]]},
    wins over dloot); drule = {n: [class, sub class, quality, min ilvl, max ilvl, loot id, skill]} the client rules;
    deskill = {up to item level: enchanting skill} (Classic Era rule)."""
    items = db.get("item") or {}
    idis = {str(k): v for k, v in (db.get("idis") or {}).items()}
    rules = ((db.get("drule") or {}).get("rules") if isinstance(db.get("drule"), dict) else db.get("drule")) or []
    # the client numbers its rules its own way; the server's loot ids differ: give each rule the loot id most server
    # items it covers have (rules no server item backs up are not used - no loot to show for them)
    def rule_of(row):
        q, ilvl, cls, sub = row[1], row[3], row[4], row[5]
        if cls not in (2, 4) or q not in (2, 3, 4) or not ilvl:
            return None
        for r in rules:
            if r[0] == cls and r[1] in (-1, sub) and r[2] == q and r[3] <= ilvl <= r[4]:
                return r
    votes = {}
    for i, lid in idis.items():
        row = items.get(i) if i in items else items.get(int(i)) if str(i).isdigit() else None
        r = rule_of(row) if isinstance(row, list) and len(row) >= 6 else None
        if r:
            votes.setdefault(r[5], {}).setdefault(lid, 0)
            votes[r[5]][lid] += 1
    to_server = {rid: max(v.items(), key=lambda kv: kv[1])[0] for rid, v in votes.items()}
    dl = db.get("dloot") or {}
    by_rule = 0
    for i, row in items.items():
        if str(i) in idis or not isinstance(row, list) or len(row) < 6:
            continue
        q, ilvl, cls, sub = row[1], row[3], row[4], row[5]
        if cls not in (2, 4) or q not in (2, 3, 4) or not ilvl:
            continue
        r = rule_of(row)
        lid = to_server.get(r[5]) if r else None
        if lid is not None and (str(lid) in dl or lid in dl):
            idis[str(i)] = lid
            by_rule += 1
    dis = {}
    for item, e in ((x or {}).get("de") or {}).items():
        if e["n"] >= 1:
            dis[item] = {"n": e["n"], "r": sorted([[it, int(round(min(1.0, c / e["n"]) * 10000)),
                                                     int(round(100.0 * e["q"].get(it, c) / max(1, c)))] for it, c in e["i"].items()],
                                                   key=lambda p: -p[1])}
    db["idis"], db["dis"] = idis, dis
    db["drule"] = {str(n + 1): r for n, r in enumerate(rules)}             # tables are maps: {1 = rule, 2 = ...}
    db["deskill"] = {str(lv): sk for lv, sk in DE_SKILL}                   # {up to item level: skill}
    db.setdefault("dloot", {})
    return len(idis), by_rule, len(db["dloot"]), len(dis)


def flight_times(db, recorded):
    """every flight path travel time: ftime = measured whole trips ("from>to" = seconds; ours recorded in game win,
    then InFlight's Forever / Classic Era times, faction tables merged), ftimeEst = trips nobody timed yet, summed
    from the direct legs (spf.TaxiPaths seconds) along the quickest chain of the faction's flight masters, plus the
    usual extra time per stop measured from trips we know both ways"""
    ftime = {}
    for fac in ("Horde", "Alliance"):
        for k, v in (((db.get("iflight") or {}).get(fac)) or {}).items():
            if isinstance(v, (int, float)) and v > 0:
                ftime[str(k)] = min(int(v), ftime.get(str(k), 10 ** 9))
    ftime.update({str(k): int(v) for k, v in recorded.items()})
    spf = db.get("spf") or {}
    nodes = {str(k): v for k, v in (spf.get("TaxiNodes") or {}).items() if isinstance(v, dict)}
    legs = {}
    for p in (spf.get("TaxiPaths") or {}).values():
        if isinstance(p, dict) and p.get("from") and p.get("to") and p.get("seconds"):
            legs.setdefault(str(p["from"]), {})[str(p["to"])] = int(p["seconds"])
    import heapq

    def chains(src, fac):
        ok = lambda n: (nodes.get(n) or {}).get("faction") in (None, "", "Neutral", "Both", fac)
        best, prev, q = {src: 0}, {}, [(0, src)]
        while q:
            d, n = heapq.heappop(q)
            if d > best.get(n, 1e18):
                continue
            for m, s in legs.get(n, {}).items():
                if ok(m) and d + s < best.get(m, 1e18):
                    best[m], prev[m] = d + s, n
                    heapq.heappush(q, (d + s, m))
        hops = {}
        for m in best:
            h, x = 0, m
            while x != src:
                x, h = prev[x], h + 1
            hops[m] = h
        return best, hops

    paths = {}
    for fac in ("Horde", "Alliance"):
        for n in legs:
            if (nodes.get(n) or {}).get("faction") in (None, "", "Neutral", "Both", fac):
                best, hops = chains(n, fac)
                for m, d in best.items():
                    if m != n:
                        k = "%s>%s" % (n, m)
                        if k not in paths or d < paths[k][0]:
                            paths[k] = (d, hops[m])
    # extra seconds a stop adds (landing / take-off), from the trips we know: median of (measured - legs) / (stops)
    extra = sorted((ftime[k] - d) / (h - 1) for k, (d, h) in paths.items() if h > 1 and k in ftime and ftime[k] > d)
    per_stop = extra[len(extra) // 2] if extra else 0
    fest = {k: int(round(d + per_stop * (h - 1))) for k, (d, h) in paths.items() if k not in ftime}
    return ftime, fest


# group XP in classic: everyone in range shares base XP x this, split by level (same levels: evenly)
GROUP_XP = {1: 1.0, 2: 1.0, 3: 1.166, 4: 1.3, 5: 1.4}


def _median(xs):
    xs = sorted(x for x in xs if isinstance(x, (int, float)))
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def dungeon_tables(db, recs):
    """DBCollector v6 runs (drun) and XP per kill (kxp) from every player -> ForeverDB tables:
    dstat["<map>"] (or "<map>:<difficulty>" for difficulties other than 0 / 1) = statistics per dungeon / raid,
    kxp[npc] = {player level: XP a kill gives solo, rested bonus left out}. Medians, so one odd run moves nothing."""
    runs, seen = {}, set()
    kx = {}
    for path, var, r in recs:
        if var != "DBCollectorData" or not isinstance(r, dict):
            continue
        who = str(r.get("id") or path)
        for k, run in as_dict(r.get("drun")).items():
            if not isinstance(run, dict) or (who, str(k)) in seen or not isinstance(run.get("m"), (int, float)):
                continue
            seen.add((who, str(k)))
            d = run.get("d") or 0
            key = str(int(run["m"])) if d in (0, 1) else "%d:%d" % (run["m"], d)
            runs.setdefault(key, []).append(run)
        for npc, e in as_dict(r.get("kxp")).items():
            for lg, o in as_dict(e).items():
                try:
                    lvl, g = (int(x) for x in str(lg).split(":"))
                    n, xp, rb = float(o.get("n")), float(o.get("s")), float(o.get("r") or 0)
                except (TypeError, ValueError, AttributeError):
                    continue
                if n <= 0 or g not in GROUP_XP:
                    continue
                solo = (xp - rb) / n * g / GROUP_XP[g]
                kx.setdefault(str(npc), {}).setdefault(lvl, []).append((solo, n, g == 1))
    kxp = {}
    for npc, by in kx.items():
        out = {}
        for lvl, obs in by.items():
            solo = [o for o in obs if o[2]] or obs          # solo kills say it best; groups only when there are none
            tot = sum(o[1] for o in solo)
            out[lvl] = int(round(sum(o[0] * o[1] for o in solo) / tot)) if tot else None
        out = {l: v for l, v in out.items() if v}
        if out:
            kxp[int(npc) if npc.isdigit() else npc] = out
    sell = {}
    for item, p in (db.get("iprice") or {}).items():
        if isinstance(p, list) and len(p) > 1 and isinstance(p[1], (int, float)):
            sell[str(item)] = p[1]
    dstat = {}
    for key, rs in runs.items():
        most = max(len(r.get("b") or {}) for r in rs)
        cleared = [r for r in rs if most and len(r.get("b") or {}) >= most]

        def minutes(r):
            b = [t for t in (r.get("b") or {}).values() if isinstance(t, (int, float))]
            return max(b) / 60 if b else None

        def value(r):
            return sum(sell.get(str(i), 0) * c for i, c in as_dict(r.get("it")).items() if isinstance(c, (int, float)))

        def stats(sub):
            o = {"runs": len(sub),
                 "xp": _median([r.get("xp") for r in sub]), "qxp": _median([r.get("qxp") or 0 for r in sub]),
                 "cp": _median([r.get("cp") or 0 for r in sub]), "vv": _median([value(r) for r in sub]),
                 "qc": _median([r.get("qc") or 0 for r in sub]), "k": _median([r.get("k") for r in sub]),
                 "ta": _median([(r.get("act") or 0) / 60 for r in sub]), "t": _median([minutes(r) for r in sub if r in cleared])}
            return {k2: (round(v, 1) if isinstance(v, float) else v) for k2, v in o.items() if v is not None}
        e = stats(rs)
        e.update({"n": next((r["n"] for r in rs if isinstance(r.get("n"), str)), None), "clr": len(cleared), "most": most,
                  "dd": round(sum(r.get("dd") or 0 for r in rs) / len(rs), 2),
                  "lv": _median([r.get("lv0") for r in rs]), "g": _median([r.get("g") for r in rs])})
        bosses = {}
        for r in rs:
            for b, t in (r.get("b") or {}).items():
                bosses.setdefault(str(b), []).append(t / 60)
        e["boss"] = {b: [len(ts), round(_median(ts), 1)] for b, ts in bosses.items()}
        lasts = [str(r.get("last")) for r in cleared if r.get("last") is not None]
        if lasts:
            e["last"] = max(sorted(set(lasts)), key=lasts.count)
        bylv = {}
        for r in rs:
            if isinstance(r.get("lv0"), (int, float)):
                bylv.setdefault(int(r["lv0"]), []).append(r)
        e["bylv"] = {lv: stats(sub) for lv, sub in bylv.items()}
        dstat[key] = {k2: v for k2, v in e.items() if v is not None}
    db["dstat"], db["kxp"] = dstat, kxp
    print("dungeon runs: %d runs in %d dungeons / raids; XP per kill for %d creatures"
          % (sum(len(v) for v in runs.values()), len(dstat), len(kxp)))


def more_tables(db, agg, recs=()):
    """tables other addons asked for (claude/forever-db-requests.md)"""
    ts = db.get("tspell") or {}
    # ptrn[npc] = {rank: [copper, skill needed, level needed]} for profession trainers, rank 1..4
    ptrn = {}
    for npc, tr in (db.get("trainer") or {}).items():
        for sp, row in (tr.get("s") or {}).items():
            v = ts.get(int(sp)) if str(sp).isdigit() else None
            if isinstance(v, dict) and v.get("step") and isinstance(row, list):
                ptrn.setdefault(npc, {})[int(v["step"])] = [row[0], row[2], row[3]]
    by_name = {v["n"]: (v["skill"], v["step"]) for v in ts.values() if isinstance(v, dict) and v.get("n") and v.get("step")}
    for npc, rows in (db.get("trn") or {}).items():       # opened in WoW Forever: wins
        for name, row in rows.items():
            base = re.sub(r" \((available|unavailable|used)\)$", "", str(name))
            sub = row[4] if isinstance(row, list) and len(row) > 4 else None
            hit = by_name.get(base) or (by_name.get("%s %s" % (sub, base)) if sub else None)
            if hit and isinstance(row, list):
                old = ptrn.get(npc, {}).get(int(hit[1])) or [None, None, None]
                ptrn.setdefault(npc, {})[int(hit[1])] = [row[0] if row[0] is not None else old[0], old[1],
                                                         row[1] if len(row) > 1 and row[1] else old[2]]
    db["ptrn"] = ptrn

    # fvend[npc] = "f" / "d" / "fd": sells food / drink
    food = {int(v) for v in ((db.get("spf") or {}).get("Food") or {}).values() if str(v).isdigit()}
    drink = {int(v) for v in ((db.get("spf") or {}).get("Drink") or {}).values() if str(v).isdigit()}
    fvend = {}
    for it, lst in (db.get("vend") or {}).items():
        letter = "f" if it in food else "d" if it in drink else None
        if letter and isinstance(lst, list):
            for npc in lst:
                if letter not in fvend.get(npc, ""):
                    fvend[npc] = "".join(sorted(fvend.get(npc, "") + letter, key="fd".index))
    for npc, rows in (db.get("vendx") or {}).items():
        for it in rows:
            it = int(it) if str(it).isdigit() else it
            letter = "f" if it in food else "d" if it in drink else None
            if letter and letter not in fvend.get(npc, ""):
                fvend[npc] = "".join(sorted(fvend.get(npc, "") + letter, key="fd".index))
    db["fvend"] = fvend

    # mside[mailbox] = "a" / "h" / "": whose ground the mailbox stands on (zone border + the zone's faction)
    # (contested zones: the side of the innkeepers / bankers / flight masters within 300 yd decides)
    hosts = []
    for npc, s in (db.get("nsvc") or {}).items():
        f = (db.get("nfac") or {}).get(npc) or (db.get("nfac") or {}).get(str(npc))
        if f in ("A", "H") and any(ch in s for ch in "ibf"):
            for pt in (db.get("spw") or {}).get("c%s" % npc) or []:
                if isinstance(pt, list) and len(pt) >= 3:
                    for i in range(1, len(pt) - 1, 2):
                        hosts.append((pt[0], pt[i], pt[i + 1], f.lower()))
    mside = {}
    for k, m in ((db.get("spf") or {}).get("Mailboxes") or {}).items():
        if isinstance(m, dict) and m.get("x") is not None:
            s = side_at(db, m.get("map"), m["x"], m["y"])
            if not s:
                near = [(((hx - m["x"]) ** 2 + (hy - m["y"]) ** 2) ** 0.5, f) for mp, hx, hy, f in hosts if mp == m.get("map")]
                near = sorted(n for n in near if n[0] <= 300)
                if near and all(f == near[0][1] for _, f in near):
                    s = near[0][1]
            mside[m.get("id", k)] = s
    db["mside"] = mside
    mailbox_places(db)

    # flight times players took (QuesticusCollect.ftime "from>to" = {s}) replace TaxiPaths' seconds; ftime keeps all
    ftime, fat = {}, {}
    for _, _, r in recs:
        for key, e in (r.get("ftime") or {}).items() if isinstance(r, dict) and isinstance(r.get("ftime"), dict) else ():
            if isinstance(e, dict) and e.get("s") and (e.get("at") or 0) >= fat.get(str(key), -1):
                ftime[str(key)], fat[str(key)] = int(e["s"]), e.get("at") or 0
    for p in ((db.get("spf") or {}).get("TaxiPaths") or {}).values():
        if isinstance(p, dict):
            s = ftime.get("%s>%s" % (p.get("from"), p.get("to")))
            if s:
                p["seconds"], p["rec"] = s, 1
    nrec = len(ftime)
    ftime, fest = flight_times(db, ftime)
    db["ftime"], db["ftimeEst"] = ftime, fest
    print("flight times: %d measured (%d recorded in game, %d from InFlight), %d estimated from the legs"
          % (len(ftime), nrec, len(ftime) - nrec, len(fest)))

    # bpitem[species] = {items that teach the companion} (an item whose use spell is the pet's summon spell)
    summon = {}
    for sid, row in (db.get("bpet") or {}).items():
        if isinstance(row, list) and len(row) > 1 and row[1]:
            summon.setdefault(row[1], []).append(sid)
    bpitem = {}
    for it, effs in (db.get("ieff") or {}).items():
        for e in effs or []:
            if isinstance(e, list) and e and e[0] in summon:
                for sid in summon[e[0]]:
                    bpitem.setdefault(sid, []).append(it)
    db["bpitem"] = bpitem

    # sfobj[focus] = {objects}: where a spell that needs a spell focus can be cast (spell[id].focus), e.g. the
    # moonwells for transmutes. Server data (gameobject type 8), plus objects named after a "...Moonwell" focus
    # (WoW Forever's own moonwells, e.g. 400010) unless corrupted / a hidden helper
    sfobj = {}
    for obj, focus in (db.get("gofocus") or {}).items():
        sfobj.setdefault(int(focus), []).append(obj)
    for fid, name in (db.get("sfocus") or {}).items():
        if isinstance(name, str) and name.strip() == "Moonwell":                 # the generic moonwell focus
            for obj, row in (db.get("obj") or {}).items():
                n = row[0] if isinstance(row, list) and row else None
                if isinstance(n, str) and "Moonwell" in n and not re.search(r"Corrupt|Spell Focus|DND", n):
                    lst = sfobj.setdefault(int(fid), [])
                    if obj not in lst:
                        lst.append(obj)
    for lst in sfobj.values():
        lst.sort(key=lambda o: (0, o) if isinstance(o, int) else (1, str(o)))
    db["sfobj"] = sfobj

    # quests the game replaced with a newer version: no quest details (qx) while a quest with the same title has
    # them, and nobody met them in game. Left out; qreplaced[old] = new.
    recorded = set((db.get("qinfo") or {}).keys()) | {q for q, e in (db.get("qtext") or {}).items() if isinstance(e, dict) and e.get("rec")}
    titles = {}
    for q, row in (db.get("quest") or {}).items():
        if isinstance(row, list) and row and isinstance(row[0], str):
            titles.setdefault(row[0], []).append(q)
    qx = db.get("qx") or {}
    replaced = {}
    for name, qs in titles.items():
        new = [q for q in qs if q in qx]
        for q in qs:
            if q not in qx and new and q not in recorded:
                replaced[q] = min(new, key=lambda n: (abs((db["quest"][n][1] or 0) - (db["quest"][q][1] or 0)), -n))
    for q in replaced:
        for t in ("quest", "qg", "qe", "qtext", "qrw", "qwk"):
            (db.get(t) or {}).pop(q, None)
        for lang in (db.get("loc") or {}).values():
            for t in ("quest", "qtext"):
                (lang.get(t) or {}).pop(q, None)
                (lang.get(t) or {}).pop(str(q), None)
    for it, q in list((db.get("start") or {}).items()):
        if q in replaced:
            db["start"][it] = replaced[q]
    db["qreplaced"] = replaced
    # quests the newest client doesn't know (QuestV2): kept, but listed - most are Classic quests Forever removed
    qc = db.pop("qclient", None) or {}
    if qc:
        known = {str(k) for k in qc}
        db["qnoclient"] = {q: 1 for q in (db.get("quest") or {}) if str(q) not in known}
        print("quests the client doesn't know: %d of %d" % (len(db["qnoclient"]), len(db.get("quest") or {})))
        # deleted from WoW Forever, confirmed: the client doesn't know it AND no Forever source has it (QuestieDB's
        # Forever database, AllTheThings' Forever database, the client tables) AND nobody met it in game - only the
        # Classic servers (VMaNGOS / cMaNGOS / pfQuest) still list it. Removed; qgone lists them. (Not knowing it is not
        # enough on its own: the client leaves out repeatable quests and content that isn't out yet, and quests the
        # user recorded in game are missing from it too.)
        src = db.get("src") or {}
        names = src.get("_names") or {}
        fbits = 0
        for i, n in names.items():
            if n in ("questie", "att", "client", "spells", "clientloc", "legacy", "spf"):
                fbits |= 1 << int(i)
        qsrcm = src.get("quest") or {}
        gone = sorted(q for q in db["qnoclient"]
                      if names and not ((qsrcm.get(q) if q in qsrcm else qsrcm.get(str(q), 0)) or 0) & fbits and q not in recorded)
        # fixes.json "qgone": quests checked by hand as gone from WoW Forever (e.g. a classic follow-up Forever replaced)
        hand = {str(q) for q in ((db.get("_fixes") or {}).get("qgone") or [])}
        if hand:
            have = {str(q): q for q in (db.get("quest") or {})}
            gone = sorted(set(gone) | {have[q] for q in hand if q in have}, key=lambda q: int(q))
        for q in gone:
            for t in ("quest", "qg", "qe", "qtext", "qrw", "qwk", "qx", "qsp", "qsrc", "qrep", "qnoclient"):
                (db.get(t) or {}).pop(q, None)
                (db.get(t) or {}).pop(str(q), None)
            for lang in (db.get("loc") or {}).values():
                for t in ("quest", "qtext"):
                    (lang.get(t) or {}).pop(q, None)
                    (lang.get(t) or {}).pop(str(q), None)
        gs = {str(q) for q in gone}
        for it, q in list((db.get("start") or {}).items()):
            if str(q) in gs:
                db["start"].pop(it)
        db["qgone"] = {q: 1 for q in gone}
        print("quests deleted from WoW Forever (only Classic servers list them, never seen in game): %d removed" % len(gone))
    gone, named, nskt, ifill, old, nsfi = profession_spells(db)
    kv = kovarel_fill(db, db.pop("_kovarel", None))
    if kv:
        print("Kovarel reputation reference: %d reward items, %d vendor rows added, %d quest reputations added, "
              "%d quartermasters" % kv)
    nr, rp = reputation_prices(db, db.pop("_fixes", None))
    if kv:
        kovarel_after(db)
    print("reputation: %d vendors / trainers give a discount, %d items with their discounted prices" % (nr, rp))
    print("professions: %d recipes the client removed (%d old ones Forever replaced), %d made items found by name, %d skill "
          "thresholds, %d items completed from ItemSparse, %d items that put down a crafting spot" % (gone, old, named, nskt, ifill, nsfi))
    # tspell[spell].item = the item a recipe makes (smake: the client's CREATE_ITEM effects)
    smake = db.get("smake") or {}
    made = 0
    for sid, v in ts.items():
        if isinstance(v, dict):
            it = smake.get(v.get("learn")) or smake.get(str(v.get("learn"))) or smake.get(sid) or smake.get(str(sid))
            if it:
                v["item"] = it
                made += 1
    # oskill[object] = lockpicking skill a chest needs: chest lock (golock) -> Lock.db2 (lockpick); opened in game wins
    lp, osk = db.get("lockpick") or {}, {}
    for oid, lock in (db.get("golock") or {}).items():
        sk = lp.get(lock) if lock in lp else lp.get(str(lock))
        if sk is not None:
            osk[oid] = sk
    for oid, v in (db.get("oskill") or {}).items():
        osk[oid] = v
    db["oskill"] = osk
    # clearer names for the Lockpicking tables (user, 2026-12-07); the old names stay as copies so addons that
    # read them keep working: lockpicking = oskill, lockpickingByLock = lockpick, chestLock = golock
    db["lockpicking"] = dict(osk)
    db["lockpickingByLock"] = dict(db.get("lockpick") or {})
    db["chestLock"] = dict(db.get("golock") or {})
    # spf.TaxiPaths[n].cost = copper (TaxiPath.db2)
    tc, costs = db.get("tcost") or {}, 0
    for p_ in ((db.get("spf") or {}).get("TaxiPaths") or {}).values():
        if isinstance(p_, dict) and p_.get("from") and p_.get("to"):
            c = tc.get("%s>%s" % (p_["from"], p_["to"]))
            if c is not None:
                p_["cost"] = c
                costs += 1
    # avend[npc] = "a" / "b" / "ab": sells arrows / bullets
    item, avend = db.get("item") or {}, {}
    def ammo(i):
        r = item.get(i) if i in item else item.get(int(i)) if str(i).isdigit() else None
        if isinstance(r, list) and len(r) > 5 and r[4] == 6:
            return {2: "a", 3: "b"}.get(r[5])
    for i, npcs in (db.get("vend") or {}).items():            # vend[item] = {npc, ...}
        letter = ammo(i)
        for npc in npcs or [] if letter else []:
            npc = npc[0] if isinstance(npc, list) else npc
            if letter not in avend.get(npc, ""):
                avend[npc] = "".join(sorted(avend.get(npc, "") + letter))
    for npc, rows in (db.get("vendx") or {}).items():
        for i in rows or {}:
            letter = ammo(i)
            if letter and letter not in avend.get(npc, ""):
                avend[npc] = "".join(sorted(avend.get(npc, "") + letter))
    db["avend"] = avend
    print("more tables: ptrn %d, fvend %d, mside %d, ftime %d, bpitem %d, quests replaced %d, recipes with their item %d, "
          "lockpicking chests %d, flight costs %d, ammo vendors %d"
          % (len(ptrn), len(fvend), len(mside), len(ftime), len(bpitem), len(replaced), made, len(osk), costs, len(avend)))


def drop_breadcrumb_prereqs(db):
    """A breadcrumb (qx[6] = the quest it leads to, or listed in that quest's qx[20]) only points the way: the target is
    takeable without it. QuestieDB lists some as the target's preQuestSingle (qx[3]) too - e.g. Wolves Across the Border
    33 had Eagan Peltskinner 5261 - so planners thought the target needed it (Questicus audit, R-1)."""
    qx = db.get("qx") or {}
    look = {str(k): v for k, v in qx.items()}
    n = 0
    for q, x in qx.items():
        if not (isinstance(x, list) and len(x) > 2 and isinstance(x[2], list) and x[2]):
            continue
        own = set(x[19]) if len(x) > 19 and isinstance(x[19], list) else set()
        keep = []
        for p in x[2]:
            px = look.get(str(abs(p))) if isinstance(p, int) else None
            if p in own or (isinstance(px, list) and len(px) > 5 and px[5] == int(q)):
                continue
            keep.append(p)
        if len(keep) != len(x[2]):
            x[2] = keep or None
            n += 1
    return n


def drop_test_npcs(db, recorded, force=()):
    """remove test creatures and every reference to them (recorded creatures stay; fixes.json dropnpc always goes)"""
    gone = {k for k, v in (db.get("npc") or {}).items()
            if isinstance(v, list) and v and isinstance(v[0], str) and TEST_NPC.search(v[0]) and k not in recorded}
    gone |= {k for k in (db.get("npc") or {}) if k in set(force)}
    if not gone:
        return 0
    keys = {"c%d" % k for k in gone} | {"c:%d" % k for k in gone}
    for t in ("npc", "trainer", "vlim", "gold", "nfac", "vendx", "trn", "resp", "ctype", "rare", "fcost", "vp"):
        for k in gone:
            (db.get(t) or {}).pop(k, None)
    for t in ("spw", "spm", "spz", "spwz", "wpath", "ptl", "seen", "qgreet", "zbordEd"):
        for k in keys:
            (db.get(t) or {}).pop(k, None)
    for t in ("qg", "qe"):
        for q, lst in list((db.get(t) or {}).items()):
            if isinstance(lst, list):
                db[t][q] = [x for x in lst if x not in keys and x not in gone]
    for item, lst in list((db.get("vend") or {}).items()):
        if isinstance(lst, list):
            db["vend"][item] = [x for x in lst if x not in gone]
    for t in ("drop", "skin"):
        for item, rows in list((db.get(t) or {}).items()):
            if isinstance(rows, list):
                db[t][item] = [r for r in rows if not (isinstance(r, list) and r and r[0] in gone)]
    for s in (db.get("prank") or {}).values():
        for step, lst in s.items():
            s[step] = [x for x in lst if x not in gone]
    for lang in (db.get("loc") or {}).values():
        for t in ("npc", "npcsub"):
            for k in gone:
                (lang.get(t) or {}).pop(k, None)
                (lang.get(t) or {}).pop(str(k), None)
    for k in gone:
        ((db.get("src") or {}).get("npc") or {}).pop(k, None)
    return len(gone)


def removed_near(removed, key, m, x, y):
    """True when players removed a map spot here ("nothing here"), so it must not come back"""
    for e in (removed or {}).get(key) or []:
        try:
            if str(int(float(e.get("m")))) == str(m) and abs(x - int(float(e.get("mx")))) <= REMOVE_MAP \
                    and abs(y - int(float(e.get("my")))) <= REMOVE_MAP:
                return True
        except (TypeError, ValueError):
            continue
    return False


def drop_spots(db, fx, recorded_sp=None):
    """fixes.json "spdel": spawn points checked as wrong (event / summoned spawns, old positions), each key with its
    own "_about_spdel_<key>" source line - an entry without one is left out. {key: [{"i", "x", "y"} (world yards) |
    {"m", "mx", "my"} (uiMap, 0-1000)]}: spw / spm / spz points within REMOVE_WORLD yd / REMOVE_MAP units go, unless a
    player recorded the spot themselves (a new spawn this build added, or a map spot recorded in game) - players'
    recordings win (R-6, 2026-12-19). -> points dropped"""
    mine = db.get("_nspawn") or set()        # ("w", key, continent, x, y) / ("m", key, uiMap, mx, my) players saw
    n = 0
    for key, spots in (fx.get("spdel") or {}).items():
        if not (re.fullmatch(r"[co]\d+", str(key)) and fx.get("_about_spdel_" + str(key)) and isinstance(spots, list)):
            continue
        world, maps = [], []
        for e in spots:
            e = e if isinstance(e, dict) else {}
            try:
                if e.get("i") is not None:
                    world.append((int(e["i"]), float(e["x"]), float(e["y"])))
                elif e.get("m") is not None:
                    maps.append((str(int(e["m"])), float(e["mx"]), float(e["my"])))
            except (KeyError, TypeError, ValueError):
                continue
        own = [(i, x, y) for t, k, i, x, y in mine if t == "w" and k == key]
        own_m = [(str(m), x, y) for t, k, m, x, y in mine if t == "m" and k == key]
        groups = (db.get("spw") or {}).get(key)
        if groups and world:
            keep = []
            for g in groups:
                out = [g[0]]
                for j in range(1, len(g) - 1, 2):
                    x, y = g[j], g[j + 1]
                    hit = any(i == g[0] and abs(x - rx) <= REMOVE_WORLD and abs(y - ry) <= REMOVE_WORLD for i, rx, ry in world)
                    ours = any(i == g[0] and (x - ox) ** 2 + (y - oy) ** 2 <= OWN_NEAR ** 2 for i, ox, oy in own)
                    if hit and not ours:
                        n += 1
                        continue
                    out += [x, y]
                if len(out) > 1:
                    keep.append(out)
            if keep:
                db["spw"][key] = keep
            else:
                del db["spw"][key]
        rec = (recorded_sp or {}).get(key[0] + ":" + key[1:]) or {}
        for t in ("spm", "spz"):
            cur = (db.get(t) or {}).get(key)
            if not (cur and maps):
                continue
            for m in list(cur.keys()):
                pts, out = cur[m], []
                mine_m = rec.get(str(m)) or rec.get(int(m) if str(m).isdigit() else m) or []
                for j in range(0, len(pts) - 1, 2):
                    x, y = pts[j], pts[j + 1]
                    hit = any(mm == str(m) and abs(x - rx) <= REMOVE_MAP and abs(y - ry) <= REMOVE_MAP for mm, rx, ry in maps)
                    ours = any(abs(x - mine_m[k]) <= OWN_NEAR_MAP and abs(y - mine_m[k + 1]) <= OWN_NEAR_MAP
                               for k in range(0, len(mine_m) - 1, 2)) \
                        or any(mm == str(m) and abs(x - ox) <= OWN_NEAR_MAP and abs(y - oy) <= OWN_NEAR_MAP for mm, ox, oy in own_m)
                    if hit and not ours:
                        n += 1
                        continue
                    out += [x, y]
                if out:
                    cur[m] = out
                else:
                    del cur[m]
            if not cur:
                del db[t][key]
    return n


def fix_spf(db, fx):
    """fixes.json "spf": {table: {key: row}} - a Shortest Path Forever row checked as wrong is replaced whole (e.g.
    Entrances 3001 The Shaper's Terrace sat in Mulgore; R-8, 2026-12-22). Each row needs its own
    "_about_spf_<table>_<key>" source line, and only a table / key spf already has is replaced. -> rows replaced"""
    n = 0
    spf = db.get("spf") or {}
    fs = fx.get("spf")
    for t, rows in (fs.items() if isinstance(fs, dict) else ()):
        if not (isinstance(rows, dict) and isinstance(spf.get(t), dict)):
            continue
        for k, row in rows.items():
            if isinstance(row, dict) and str(k) in spf[t] and fx.get("_about_spf_%s_%s" % (t, k)):
                spf[t][str(k)] = row
                n += 1
    return n


def apply_fixes(db, path, recorded_sp=None, removed=None):
    """fixes.json: hand-checked corrections that win over the sources. Spots recorded in game stay (unless a player
    removed them in game)."""
    xp0 = db.pop("_xp0", None) or ()               # quests players recorded as giving no XP
    if not path or not os.path.exists(path):
        return 0
    fx = json.load(open(path, encoding="utf-8"))
    n = 0
    spm = db.setdefault("spm", {})
    for key, maps in (fx.get("spm") or {}).items():
        spm[key] = {int(m): list(p) for m, p in maps.items()}
        for m, pts in ((recorded_sp or {}).get(key[0] + ":" + key[1:]) or {}).items():
            lst = spm[key].setdefault(int(m), [])
            for k in range(0, len(pts) - 1, 2):
                if removed_near(removed, key, m, pts[k], pts[k + 1]):
                    continue
                if not any(abs(lst[j] - pts[k]) <= SPOT_NEAR and abs(lst[j + 1] - pts[k + 1]) <= SPOT_NEAR
                           for j in range(0, len(lst) - 1, 2)):
                    lst += [pts[k], pts[k + 1]]
        if key in db.get("spw", {}):
            del db["spw"][key]           # the corrected map spots replace the world spawns too
        n += 1
    n += drop_spots(db, fx, recorded_sp)
    n += fix_spf(db, fx)
    for t in ("qg", "qe"):
        tbl = db.setdefault(t, {})
        for q, keys in (fx.get(t) or {}).items():
            cur = tbl.setdefault(int(q), [])
            for k in keys:
                if k not in cur:
                    cur.append(k)
                    n += 1
    for q, pre in (fx.get("pre") or {}).items():     # prerequisite quests (any one of them)
        row = db.setdefault("qx", {}).setdefault(int(q), [])
        while len(row) < 3:
            row.append(None)
        row[2] = list(pre)
        n += 1
    for q, mask in (fx.get("classes") or {}).items():  # class quests: class mask (1 warrior 2 paladin 4 hunter 8 rogue
        row = db.setdefault("qx", {}).setdefault(int(q), [])   # 16 priest 64 shaman 128 mage 256 warlock 1024 druid)
        while len(row) < 2:
            row.append(None)
        row[1] = int(mask)
        n += 1
    for t in ("qg", "qe"):                             # qgDrop / qeDrop: givers / enders that are wrong (Forever moved it)
        tbl = db.get(t) or {}
        for q, keys in (fx.get(t + "Drop") or {}).items():
            for key in (int(q), str(q)):
                if isinstance(tbl.get(key), list):
                    tbl[key] = [k for k in tbl[key] if k not in keys]
                    n += 1
    ind = db.setdefault("ind", {})
    for key, areas in (fx.get("ind") or {}).items():  # creatures / objects inside a dungeon: {key: [dungeon area id]}
        ind[key] = [int(a) for a in areas]
        n += 1
    for q, mask in (fx.get("races") or {}).items():  # who can take the quest (race mask, 0 = everyone)
        row = db.setdefault("qx", {}).setdefault(int(q), [])
        while len(row) < 1:
            row.append(None)
        row[0] = int(mask)
        n += 1
    note = db.setdefault("note", {})
    for key, text in (fx.get("note") or {}).items():
        note[key] = text
        n += 1
    for k, side in (fx.get("nfacDrop") or {}).items():  # wild creatures a source calls one player side's (R-13): {npc: that side}
        nf = db.get("nfac") or {}
        k = int(k) if str(k).isdigit() else k
        if fx.get("_about_nfacDrop") and nf.get(k) == side:
            del nf[k]
            n += 1
    # secrets (Ivy #12): hidden objects / chains, entered by hand only, each with its source in "_about_secret_<key>"
    # (single facts from public guides, never a website's data): {"o676838": "text"}
    sec = db.setdefault("secret", {})
    # quest rewards nobody has recorded and no source has: [money in copper, XP, choices, fixed items]; a row that is there
    # (a recording's above all) stays (R-11). Each needs "_about_qrw_<quest>" or the shared "_about_qrw"
    for q, row in (fx.get("qrw") or {}).items():
        if (str(q).isdigit() and isinstance(row, list) and len(row) == 4 and all(isinstance(v, int) and v >= 0 for v in row[:2])
                and (fx.get("_about_qrw_" + str(q)) or fx.get("_about_qrw"))):
            cur = db.setdefault("qrw", {}).get(int(q))
            if int(q) in (db.get("quest") or {}) and not cur:
                db["qrw"][int(q)] = [row[0], 0 if int(q) in xp0 else row[1]] + row[2:]
                n += 1
            elif cur and not cur[1] and row[1] and int(q) not in xp0 and not as_dict((db.get("qinfo") or {}).get(int(q))).get("xb"):
                db["qrw"][int(q)] = [cur[0], row[1]] + list(cur[2:])    # recorded without its XP: only that is filled
                n += 1
        else:
            print("::warning::fixes.json qrw %s left out: needs [money, XP, choices, items] and an _about_qrw line" % q)
    for key, text in (fx.get("secret") or {}).items():
        if re.match(r"^[coqi]\d+$", str(key)) and isinstance(text, str) and fx.get("_about_secret_" + str(key)):
            sec[key] = text
            n += 1
        else:
            print("::warning::fixes.json secret %s left out: needs a c/o/q/i key and an _about_secret_%s source line" % (key, key))
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--collected", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    ap.add_argument("--source-note", default="cMaNGOS classic-db (GPL-3.0) + WoW Forever in-game recordings")
    ap.add_argument("--keep", help="folder that keeps every recording for good (recorded/ in the repo)")
    ap.add_argument("--incoming", help="folder that keeps other players' data (DBCollector, relays) until it's combed")
    ap.add_argument("--combed", help="other players' data that passed the weekly checkup (tools/comb.py)")
    ap.add_argument("--droptables", help="Drop Tables data/shared.json (CC BY-SA 4.0)")
    ap.add_argument("--sources-json", help="JSON list of {name, repo, ref, licence} for meta.sourceList")
    ap.add_argument("--fixes", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fixes.json"),
                    help="hand-checked corrections (default: fixes.json in the repo)")
    ap.add_argument("--feed", help="feed/feed.json: Questicus' Economy posts and Blue notes (tools/import_feed.py)")
    ap.add_argument("--economy", help="tools/economy.py's ingame.json.gz (auction house prices per rule set)")
    ap.add_argument("--kovarel", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kovarel", "kovarel.json"),
                    help="Kovarel's reputation reference (tools/import_kovarel.py, used with permission)")
    a = ap.parse_args()
    with open(a.base, encoding="utf-8") as f:
        base = json.load(f)
    # fixes.json "nyi": items / quests checked by hand as never in the game; "dropnpc": creatures that aren't real
    fx = json.load(open(a.fixes, encoding="utf-8")) if a.fixes and os.path.exists(a.fixes) else {}
    for k in fx.get("nyi") or []:
        base.setdefault("nyi", {})[str(k) if str(k)[:1] in "iq" else "i%s" % k] = 1
    # other players' data (DBCollector, relays) never goes in uncombed: it's kept in incoming/ and the weekly
    # checkup (tools/comb.py, comb.yml) writes what passed to combed/, which is what the build uses
    raw = drop_relayed_uploaders(load_recordings(a.collected))
    waiting = keep_recordings([r for r in raw if from_others(r[0], r[1])], a.incoming) if a.incoming else []
    recs = [r for r in keep_recordings([r for r in raw if not from_others(r[0], r[1])], a.keep) if not from_others(r[0], r[1])]
    combed = drop_relayed_uploaders(load_combed(a.combed))     # a relayed copy of a collector that uploads itself: once
    recs += combed
    agg = merge_recordings(recs, {p for p, _, _ in combed})
    merge_extra(recs, agg)
    dt = load_droptables(a.droptables)
    dts = merge_droptables(agg, dt)
    import features
    # before build() merges players' names into npc / obj - build() renames base's rows in place, so this must stay
    # above it (review round 3, R-7)
    names = features.known_names(base)
    db = build(base, agg)
    droptables_tables(db, dt)
    extra = apply_extra(db, agg.get("x"), names)
    nd, ndr, ndl, nds = disenchanting(db, agg.get("x"))
    print("disenchanting: %d items (%d by the client's rules), %d loot tables, %d recorded in game" % (nd, ndr, ndl, nds))
    chained = chain_prereqs(db)
    print("breadcrumbs taken out of their target's prerequisites:", drop_breadcrumb_prereqs(db))
    recorded_npcs = {int(k.split(":")[1]) for k in list(agg["loot"]) + list(agg["sp"]) if str(k).startswith("c:") and str(k).split(":")[1].isdigit()}
    recorded_npcs |= {k for k in agg.get("npc", {}) if isinstance(k, int)}
    recorded_npcs |= {int(k[1:]) for k in agg.get("ptl") or {} if re.fullmatch(r"c\d+", str(k))}    # a patrol recorded in game
    recorded_npcs |= {k for t in ("trn", "vendx") for k in (db.get(t) or {}) if isinstance(k, int)}
    print("test creatures left out:", drop_test_npcs(db, recorded_npcs, [int(n) for n in fx.get("dropnpc") or []]))
    if a.feed and os.path.exists(a.feed):
        import import_feed
        feed = import_feed.load(a.feed)
        if feed:
            db["feed"] = feed
    db["_fixes"] = fx
    db["_kovarel"] = json.load(open(a.kovarel, encoding="utf-8")) if a.kovarel and os.path.exists(a.kovarel) else None
    if a.economy and os.path.exists(a.economy):
        # auction house: ahhouse (every house = rule set | realm | realm id | side), ahprice (latest prices per
        # house), ahsales (finished auctions per rule set) - from tools/economy.py's archive, never mixed
        op = gzip.open if a.economy.endswith(".gz") else open
        with op(a.economy, "rt", encoding="utf-8") as f:
            eco = json.load(f)
        for k in ("ahhouse", "ahprice", "ahsales"):
            if isinstance(eco.get(k), dict):
                db[k] = eco[k]
        print("auction house history: %d houses, %d prices" % (len(db.get("ahhouse") or {}),
              sum(len(v) for v in (db.get("ahprice") or {}).values())))
    more_tables(db, agg, recs)
    dungeon_tables(db, recs)
    fixed = apply_fixes(db, a.fixes, agg["sp"], agg.get("removed"))
    # tables for addons built from the finished data (tools/features.py): quest flags, what's still missing,
    # recipes, gathering nodes, rares, treasures; the missing-data report goes next to the master file
    import features
    db["npcgone"], db["npcok"] = features.presence(db, agg.get("x") or {}, agg["sp"], met=agg.get("svc") or ())
    print("NPCs: %d not at a spot of theirs, %d confirmed" % (len(db["npcgone"]), len(db["npcok"])))
    report = features.build_all(db, ui_place)
    out_dir = os.path.dirname(a.out) or "."
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "coverage.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, sort_keys=True, indent=0)
    h = digest(db)
    db["meta"] = {
        "build": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
        "hash": h[:16],
        "sources": a.source_note,
        "recordings": len(recs),
        "combed": len(combed),
        "waitingForComb": len(waiting),
        "dropTables": dict(dts, built=(dt or {}).get("built"), submissions=(dt or {}).get("submissions")),
        "fixes": fixed,
        "chainPrereqs": chained,
        "recorded": extra,
        "sourceList": json.load(open(a.sources_json)) if a.sources_json and os.path.exists(a.sources_json) else [],
        "counts": {k: len(v) for k, v in db.items() if isinstance(v, dict) and k not in ("loc", "src")},
        "schema": SCHEMA,
        "gaps": report["totals"],
    }
    with open(os.path.join(out_dir, "COVERAGE.md"), "w", encoding="utf-8") as f:
        f.write(features.coverage_md(report, "ForeverDB " + db["meta"]["build"]))
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(db, f, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
    print("master:", a.out, db["meta"])


if __name__ == "__main__":
    main()
