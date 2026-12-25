"""Derived tables for addons (Ivy's suggestions, 2026-12-13), built from the finished database - the WoW Forever
client's tables, the server databases and players' recordings (never a website):

  qflag[quest]      letters: b breadcrumb, x part of an exclusive group, u unobtainable (marked never implemented,
                    a <UNUSED> / <NYI> / <TEST> / <TXT> title, or no title and no giver), n no known way to start yet (no giver, no item - a data gap), e only
                    during a game event, c class-only, A / H one faction's races only, p repeatable
  gaps[key]         what the database still lacks: "q<id>" g giver, e ender, s giver spot, t ender spot, x details,
                    n title; "c<id>" / "o<id>" (quest givers / enders, vendors, trainers) n name, s spot
  recipe[spell]     {s skill line, l learnable at, y / g / r yellow / green / grey, m item made, re {reagent: count},
                    t [trainer npcs], i [recipe items that teach it]}  (profession spells that make an item or use
                    reagents - not the rank / ability spells)
  rmade[item]       [recipe spells that make it]
  gnode[object]     {k "h" herb / "m" ore / "f" fishing pool, sk skill (None = unknown), z {uiMap: spawns}, i [items]}
  rarenpc[npc]      {r rank (2 rare elite, 4 rare), lv [min, max], z {uiMap: spawns}, n sightings, gap respawn hint s,
                    i [items it drops]}
  treasure[object]  {lp lockpicking skill (0 = none), z {uiMap: spawns}, i [items]}
"""
import json, os, re, time

PROFESSIONS = {164, 165, 171, 185, 186, 197, 202, 333, 129, 356, 182, 393, 755}
# race bits; Forever also marks its own faction quests with bit 32 (Alliance) / bit 33 (Horde) (independent review 1)
HORDE, ALLIANCE = 2 | 16 | 32 | 128 | (1 << 33), 1 | 4 | 8 | 64 | (1 << 32)
JUNK_TITLE = re.compile(r"<\s*(unused|nyi|test|txt)\s*>", re.I)     # (not "Test of Faith": only the <...> tags)
ZONE_SAMPLE = 400
TEST_OBJ = re.compile(r"point check|should not be here|\[(unused|ph|dnt)\]|^\s*test\b", re.I)   # developer objects
TOP_ITEMS = 8


def _k(v):
    """int key if it is one"""
    return int(v) if isinstance(v, str) and v.lstrip("-").isdigit() else v


def _get(t, k):
    if not isinstance(t, dict):
        return None
    v = t.get(k)
    if v is None:
        v = t.get(str(k)) if not isinstance(k, str) else t.get(_k(k))
    return v


def _qx(db, q, n):
    """QuestieDB detail field n (1-based, as the README lists them)"""
    row = _get(db.get("qx") or {}, q)
    return row[n - 1] if isinstance(row, list) and len(row) >= n else None


def _name(row):
    return (row[0] if isinstance(row, list) and row else row) if row else None


def _has_spot(db, key):
    return bool(_get(db.get("spw") or {}, key) or _get(db.get("spm") or {}, key))


def _started(db):
    """quests an item starts: start, and the client's own item "starts quest" field (iinfo row[7]) - 131 quests only
    the client names (review of Questicus R-3: Heart of the Obliterator 93163, Stomping Giants 96265)"""
    s = {_k(q) for q in (db.get("start") or {}).values() if q is not None}
    for row in (db.get("iinfo") or {}).values():
        if isinstance(row, list) and len(row) > 7 and isinstance(row[7], int) and row[7] > 0:
            s.add(row[7])
    return s


# ------------------------------------------------------------------ #6 quest flags
def quest_flags(db):
    out = {}
    started = _started(db)
    nevent = db.get("nevent") or {}
    nyi = {int(k[1:]) for k in (db.get("nyi") or {}) if str(k).startswith("q") and str(k)[1:].isdigit()}
    for q in (db.get("quest") or {}):
        qi = _k(q)
        f = ""
        if _qx(db, qi, 6):
            f += "b"
        excl = _qx(db, qi, 5)
        if excl:
            f += "x"
        givers = _get(db.get("qg") or {}, qi) or []
        title = _name(_get(db.get("quest") or {}, qi))
        # (Questicus V2 R-3: qnoclient isn't proof - 751 of its quests have givers / are Forever's own; only what's
        # certain: marked never implemented in fixes.json, a <UNUSED> / <NYI> / <TEST> / <TXT> title, or no title)
        # (no title: certain only when nothing gives it either - 96087, a real Forever weekly, has a giver but no title)
        # (a quest with a known reputation reward - qrep - is real even without a title: 98830)
        if qi in nyi or JUNK_TITLE.search(str(title or "")) or (
                not title and not givers and qi not in started and not _get(db.get("qrep") or {}, qi)):
            f += "u"
        elif not givers and qi not in started:
            f += "n"
        npcs = [g for g in givers if isinstance(g, str) and g.startswith("c") and g[1:].isdigit()]
        if npcs and len(npcs) == len(givers) and all(_get(nevent, int(g[1:])) for g in npcs):
            f += "e"
        cls = _qx(db, qi, 2)
        if isinstance(cls, int) and cls > 0:
            f += "c"
        races = _qx(db, qi, 1)
        if isinstance(races, int) and races > 0:
            a, h = races & ALLIANCE, races & HORDE
            if a and not h:
                f += "A"
            elif h and not a:
                f += "H"
        spec = _qx(db, qi, 13)
        if isinstance(spec, int) and spec & 1:
            f += "p"
        if f:
            out[qi] = f
    return out


# ------------------------------------------------------------------ #5 coverage
def coverage(db):
    """-> (gaps table, report). The report counts the gaps per zone (QuestieDB's zoneOrSort, area names)."""
    gaps, zones = {}, {}
    area = db.get("area") or {}
    started = _started(db)
    flags = db.get("qflag") or {}

    def add(key, letter):
        if letter not in gaps.get(key, ""):
            gaps[key] = gaps.get(key, "") + letter

    want_spot, want = set(), set()
    for q, row in (db.get("quest") or {}).items():
        qi = _k(q)
        if "u" in str(flags.get(qi, "")):
            continue                                  # never in the game: nothing to collect
        key = "q%d" % qi
        g = _get(db.get("qg") or {}, qi) or []
        e = _get(db.get("qe") or {}, qi) or []
        if not g and qi not in started:
            add(key, "g")
        if not e:
            add(key, "e")
        if g and not any(_has_spot(db, x) for x in g):
            add(key, "s")
        if e and not any(_has_spot(db, x) for x in e):
            add(key, "t")
        if _get(db.get("qx") or {}, qi) is None:
            add(key, "x")
        if not _name(row):
            add(key, "n")
        want.update(x for x in g + e if isinstance(x, str))
        z = _qx(db, qi, 11)
        zname = _name(_get(area, z)) if isinstance(z, int) and z > 0 else None
        zone = zname or ("(quest category %d: class / profession / event)" % -z if isinstance(z, int) and z < 0 else "(no zone)")
        rep = zones.setdefault(zone, {"quests": 0, "g": 0, "e": 0, "s": 0, "t": 0, "x": 0, "n": 0, "ex": []})
        rep["quests"] += 1
        for letter in gaps.get(key, ""):
            rep[letter] += 1
        if gaps.get(key) and len(rep["ex"]) < 5:
            rep["ex"].append([qi, _name(row), gaps[key]])
    for npc in (db.get("vend") or {}).values():
        want.update("c%d" % n for n in (npc or []) if isinstance(n, int))
    want.update("c%s" % n for n in (db.get("trainer") or {}))
    for key in sorted(want):
        if not re.match(r"^[co]\d+$", key):
            continue
        t = "npc" if key[0] == "c" else "obj"
        if not _name(_get(db.get(t) or {}, int(key[1:]))):
            add(key, "n")
        if not _has_spot(db, key):
            add(key, "s")
    report = {"zones": zones,
              "totals": {"quests with a gap": sum(1 for k in gaps if k[0] == "q"),
                         "npcs with a gap": sum(1 for k in gaps if k[0] == "c"),
                         "objects with a gap": sum(1 for k in gaps if k[0] == "o")}}
    return gaps, report


def coverage_md(report, build):
    lines = ["# What ForeverDB still lacks (%s)" % build, "",
             "Quests, quest givers / enders, vendors and trainers the database has no giver, ender, spot, details or "
             "name for yet. ForeverDB_Collector fills these in as players meet them (the gaps are also in the "
             "database itself: `gaps`). Letters: g no giver, e no ender, s giver without a spot, t ender without a "
             "spot, x no quest details, n no title / name.", "",
             "| | count |", "| --- | --- |"]
    for k, v in report["totals"].items():
        lines.append("| %s | %d |" % (k, v))
    h = report.get("heights")
    if h and h.get("checked"):
        lines += ["", "## Where players stood vs the database (ihz)", "",
                  "%d spots checked against the known spawns: %d more than 40 yd from every known spawn of what they "
                  "talked to / looted (a moved or missing spawn), %d more than a floor (6 yd) off the known spawn height."
                  % (h["checked"], h["far"], h["height"]), ""]
        if h["far_ex"]:
            lines += ["| Key | Name | Continent | x | y | yd off | players |", "| --- | --- | --- | --- | --- | --- | --- |"]
            lines += ["| %s | %s | %s | %s | %s | %s | %s |" % tuple(str(v).replace("|", "/") for v in r) for r in h["far_ex"]]
        if h["height_ex"]:
            lines += ["", "| Key | Name | Continent | x | y | height | known height | players |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
            lines += ["| %s | %s | %s | %s | %s | %s | %s | %s |" % tuple(str(v).replace("|", "/") for v in r) for r in h["height_ex"]]
    if report.get("npcgone"):
        lines += ["", "## NPCs players didn't find", "",
                  "Marked by %d+ characters of %d+ players in the last %d days, never seen there (`npcgone`; the spot stays in "
                  "the database)." % (MISS_CHARS, MISS_SENDERS, MISS_DAYS), "", "| Key | Name | Spots |", "| --- | --- | --- |"]
        lines += ["| %s | %s | %s |" % tuple(str(v).replace("|", "/") for v in r) for r in report["npcgone"]]
    if report.get("ships"):
        lines += ["", "## Boats and zeppelins timed by players", "",
                  "Rides that tell when a ship was where in its round (`shipobs` in forever.json). Enough of them from "
                  "several realms and weeks show whether timetables can ship (R-12).", "",
                  "| Route | Rides | Realms |", "| --- | --- | --- |"]
        lines += ["| %s | %d | %d |" % (k, n, r) for k, (n, r) in report["ships"].items()]
    en = report.get("entrances")
    if en and en.get("far"):
        lines += ["", "## Dungeon entrances far from QuestieDB's spot", "",
                  "%d of %d Shortest Path Forever entrances are %d+ yd from every spot QuestieDB has for that dungeon - "
                  "check them, fix by hand (fixes.json `spf`)." % (len(en["far"]), en["checked"], int(ENT_FAR)), "",
                  "| Key | Dungeon | yd off |", "| --- | --- | --- |"]
        lines += ["| %s | %s | %s |" % tuple(str(v).replace("|", "/") for v in r) for r in en["far"]]
    fs = report.get("farSpawns")
    if fs and fs.get("keys"):
        lines += ["", "## Spawn points far from the servers' spawns (spfar)", "",
                  "%d NPCs / objects have %d spawn points %d+ yd from every spawn the server databases have on that map "
                  "(an event's spawns - an escort's ambushers, a summon - or an old position). They're flagged, not "
                  "dropped; checked ones go in fixes.json spdel." % (fs["keys"], fs["points"], int(FAR_YD)), "",
                  "| Key | Name | Map | Points | yd off | server spawns |", "| --- | --- | --- | --- | --- | --- |"]
        lines += ["| %s | %s | %s | %s | %s | %s |" % tuple(str(v).replace("|", "/") for v in r) for r in fs["ex"]]
    lines += ["", "| Zone | Quests | g | e | s | t | x | n | Examples |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for zone, r in sorted(report["zones"].items(), key=lambda kv: -sum(kv[1][c] for c in "gestxn")):
        if not any(r[c] for c in "gestxn"):
            continue
        ex = ", ".join("%s %s (%s)" % (q, (n or "?").replace("|", "/"), f) for q, n, f in r["ex"][:3])
        lines.append("| %s | %d | %d | %d | %d | %d | %d | %d | %s |" % (zone.replace("|", "/"), r["quests"], r["g"], r["e"],
                                                                     r["s"], r["t"], r["x"], r["n"], ex))
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ #14 recipes
def recipes(db):
    sla, skt, smake = db.get("sla") or {}, db.get("skt") or {}, db.get("smake") or {}
    spell, tspell = db.get("spell") or {}, db.get("tspell") or {}
    rec = {}
    for sp, rows in sla.items():
        rows = rows if isinstance(rows, list) else []
        prof = next((r for r in rows if isinstance(r, list) and r and r[0] in PROFESSIONS), None)
        if not prof:
            continue
        si = _k(sp)
        th = _get(skt, si) or [prof[0], prof[1], prof[2], None, prof[3]]
        e = {"s": prof[0]}
        for k, v in (("l", th[1] if len(th) > 1 else None), ("y", th[2] if len(th) > 2 else None),
                     ("g", th[3] if len(th) > 3 else None), ("r", th[4] if len(th) > 4 else None)):
            if v is not None:
                e[k] = v
        made = _get(smake, si)
        if made:
            e["m"] = made
        reag = (_get(spell, si) or {}).get("reag") if isinstance(_get(spell, si), dict) else None
        if reag:
            e["re"] = {_k(k): v for k, v in reag.items()}
        if not made and not reag:
            continue                          # a profession rank / ability spell (Apprentice Blacksmithing, Find Herbs)
        if made and not _name(_get(db.get("item") or {}, made)):
            continue                          # makes an item the database has no name for (not in WoW Forever)
        rec[si] = e
    for npc, tr in (db.get("trainer") or {}).items():
        for k in ((tr or {}).get("s") or {}):
            learned = ((_get(tspell, _k(k)) or {}).get("learn") if isinstance(_get(tspell, _k(k)), dict) else None) or _k(k)
            for sp in {_k(k), learned}:
                if sp in rec:
                    t = rec[sp].setdefault("t", [])
                    if _k(npc) not in t:
                        t.append(_k(npc))
    for item, effs in (db.get("ieff") or {}).items():
        for e in effs or []:
            if isinstance(e, list) and len(e) > 1 and e[1] == 6 and e[0] in rec:      # trigger 6 = teaches the spell
                lst = rec[e[0]].setdefault("i", [])
                if _k(item) not in lst:
                    lst.append(_k(item))
    for e in rec.values():
        for k in ("t", "i"):
            if k in e:
                e[k].sort()
    made = {}
    for sp, e in rec.items():
        if e.get("m"):
            made.setdefault(e["m"], []).append(sp)
    return rec, {k: sorted(v) for k, v in made.items()}


# ------------------------------------------------------------------ zones of a key
def zones(db, key, place):
    """{uiMap: spawn count} from world spawns (sampled) and map spots"""
    z = {}
    for row in _get(db.get("spw") or {}, key) or []:
        if not isinstance(row, list) or len(row) < 3:
            continue
        m, pts = row[0], row[1:]
        step = max(1, (len(pts) // 2) // ZONE_SAMPLE)
        scale = (len(pts) // 2) / max(1, len(range(0, len(pts) - 1, 2 * step)))
        for i in range(0, len(pts) - 1, 2 * step):
            p = place(db, m, pts[i], pts[i + 1])
            if p:
                z[p[0]] = z.get(p[0], 0) + scale
    for ui, pts in (_get(db.get("spm") or {}, key) or {}).items():
        if isinstance(pts, list):
            z[_k(ui)] = z.get(_k(ui), 0) + len(pts) // 2
    return {k: max(1, int(round(v))) for k, v in z.items()}


def _loot_index(db):
    """object / npc key -> [(chance, item), ...] from drop / odrop"""
    idx = {}
    for t, pre in (("drop", "c"), ("odrop", "o")):
        for item, rows in (db.get(t) or {}).items():
            for r in rows or []:
                if isinstance(r, list) and len(r) >= 2:
                    idx.setdefault(pre + str(r[0]), []).append((r[1] or 0, _k(item)))
    return idx


def _top(idx, key):
    return [it for _, it in sorted(idx.get(key, []), key=lambda p: -p[0])[:TOP_ITEMS]]


# ------------------------------------------------------------------ #13 gathering nodes
def gather_nodes(db, place, loot=None):
    loot = loot if loot is not None else _loot_index(db)
    glock, golock = db.get("glock") or {}, db.get("golock") or {}
    items = db.get("item") or {}
    out = {}
    for obj, lock in golock.items():
        g = _get(glock, lock)
        if isinstance(g, list) and len(g) >= 2 and g[0] in ("h", "m"):
            out[_k(obj)] = {"k": g[0], "sk": g[1]}
    for obj in (db.get("gofish") or {}):
        out.setdefault(_k(obj), {"k": "f", "sk": None})
    # no lock at all (chests and crates have one): what it gives - the most likely item is a herb (trade goods / herb
    # 7.9) or ore (metal & stone 7.7) at 50%+, or every item is a herb / every item is ore when the rates aren't known
    # (Forever's own herb nodes)
    def kind(it):
        r = _get(items, it)
        return ("h" if r[5] == 9 else "m" if r[5] == 7 else None) if isinstance(r, list) and len(r) > 5 and r[4] == 7 else None
    for key, rows in loot.items():
        oid = _k(key[1:])
        if key[0] != "o" or oid in out or not rows or (glock and _get(golock, oid) is not None):     # (no lock table: all)
            continue
        best = max(rows, key=lambda p: p[0])
        kinds = {kind(it) for _, it in rows}
        if best[0] >= 5000 and kind(best[1]):
            out[oid] = {"k": kind(best[1]), "sk": None}
        elif all(c == 0 for c, _ in rows) and len(kinds) == 1 and None not in kinds:
            out[oid] = {"k": kinds.pop(), "sk": None}
    for obj, e in out.items():
        z = zones(db, "o%s" % obj, place)
        if z:
            e["z"] = z
        it = _top(loot, "o%s" % obj)
        if it:
            e["i"] = it
    # clean-up (Questicus V2 R-5): developer test objects, quest objects on a gathering lock (skill 0), nodes nobody
    # knows a spawn of; a missing skill (or a stray 1 among twins that need more) from the same-name nodes
    objs = db.get("obj") or {}
    qobj = set()
    for row in (db.get("qx") or {}).values():
        for o in (row[8] if isinstance(row, list) and len(row) > 8 and row[8] else []):
            oid = o[0] if isinstance(o, list) and o else o
            if isinstance(oid, int):
                qobj.add(oid)
    for obj in list(out):
        e, name = out[obj], _name(_get(objs, obj)) or ""
        # (no spawn at all: not in spw nor spm - a node inside an instance has spawns but no zone map, so not "z")
        if (TEST_OBJ.search(name) or e.get("sk") == 0 or not _has_spot(db, "o%s" % obj)
                or (e.get("sk") is None and e["k"] != "f" and obj in qobj)):
            del out[obj]
    by_name = {}
    for obj, e in out.items():
        by_name.setdefault((e["k"], _name(_get(objs, obj)) or ""), []).append(e)
    for (k, name), es in by_name.items():
        votes = {}
        for e in es:
            if isinstance(e.get("sk"), int) and e["sk"] > 0:
                votes[e["sk"]] = votes.get(e["sk"], 0) + 1
        if not votes or not name:
            continue
        best, nb = max(votes.items(), key=lambda kv: (kv[1], kv[0]))
        for e in es:
            if e.get("sk") is None or (e["sk"] <= 1 < best and nb >= 2):
                e["sk"] = best
                e["sks"] = 1                 # the skill comes from other nodes of the same name
    return out


# ------------------------------------------------------------------ #12 rares and treasures
def rares(db, place, loot=None):
    loot = loot if loot is not None else _loot_index(db)
    seen = db.get("rare") or {}
    out = {}
    for npc, row in (db.get("npc") or {}).items():
        if not isinstance(row, list) or len(row) < 5 or row[4] not in (2, 4):
            continue
        n = _k(npc)
        if _get(db.get("nfac") or {}, n) in ("A", "H"):
            continue                          # friendly to one side: a guard / officer the client ranks rare elite
        e = {"r": row[4], "lv": [row[2], row[3]]}
        z = zones(db, "c%s" % n, place)
        if z:
            e["z"] = z
        s = _get(seen, n)
        if isinstance(s, dict):
            e["n"] = s.get("n") or 0
            if s.get("gap"):
                e["gap"] = s["gap"]
        it = _top(loot, "c%s" % n)
        if it:
            e["i"] = it
        out[n] = e
    return out


def treasures(db, place, gnodes, loot=None):
    loot = loot if loot is not None else _loot_index(db)
    items = db.get("item") or {}
    quest_objs = set()
    for t in ("qg", "qe"):
        for lst in (db.get(t) or {}).values():
            quest_objs.update(x for x in (lst or []) if isinstance(x, str) and x.startswith("o"))
    for row in (db.get("qx") or {}).values():
        objs = row[8] if isinstance(row, list) and len(row) > 8 else None
        for o in objs or []:
            oid = o[0] if isinstance(o, list) and o else o
            if isinstance(oid, int):
                quest_objs.add("o%d" % oid)
    skip = set(map(_k, (db.get("gofocus") or {}))) | set(gnodes)
    qsrc_objs = {x for lst in (db.get("qsrc") or {}).values() for x in (lst or []) if isinstance(x, str)}
    lp = db.get("oskill") or db.get("lockpicking") or {}
    out = {}
    for key, rows in loot.items():
        if key[0] != "o":
            continue
        oid = _k(key[1:])
        if oid in skip or key in quest_objs:
            continue
        # judged by what it most likely gives: a quest item / key at 50%+ makes it the quest's container
        best = max(rows, key=lambda p: p[0])
        br = _get(items, best[1])
        if not isinstance(br, list) or len(br) < 5 or (br[4] in (12, 13) and best[0] >= 5000):
            continue
        if all(isinstance(_get(items, it), list) and len(_get(items, it)) > 4 and _get(items, it)[4] in (12, 13) for _, it in rows):
            continue
        if key in qsrc_objs:
            continue                          # players saw a quest objective count up after looting it
        z = zones(db, key, place)
        if not z:
            continue                          # nobody knows where it stands: no use as a treasure
        e = {"lp": _get(lp, oid) or 0, "z": z}
        e["i"] = _top(loot, key)
        out[oid] = e
    return out


# ------------------------------------------------------------------ R-4 heights where players interact
HZ_XY, HZ_Z, HZ_KEEP = 3.0, 2.0, 4
HZ_SPAWN, HZ_FLOOR = 10.0, 6.0


def _wrong_floor(rows, i, x, y, z):
    """True when the key has spawns with a known height within HZ_SPAWN yd and every one of them is more than HZ_FLOOR
    yd higher or lower. The game tells no addon how high you stand: EverArrow reads it from the walking map, whose bare
    terrain under Orgrimmar and Stormwind it took for the floor (R-16)."""
    near = [r[j + 2] for r in rows or () if isinstance(r, list) and len(r) >= 4 and r[0] == i for j in range(1, len(r) - 2, 3)
            if _nums(*r[j:j + 3]) and (r[j] - x) ** 2 + (r[j + 1] - y) ** 2 <= HZ_SPAWN ** 2]
    return bool(near) and all(abs(h - z) > HZ_FLOOR for h in near)


def load_under(path=None):
    """tools/navmesh/under.json: {map: [[[x, y, z], ...], ...]}, the bare terrain under Orgrimmar and Stormwind that was taken out
    of the walking map (N-6) -> {(map, x // 32, y // 32): [outline, ...]}"""
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "navmesh", "under.json")
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for m, polys in json.load(f).items():
                for q in polys:
                    xs, ys = [v[0] for v in q], [v[1] for v in q]
                    for a in range(int(min(xs) // 32), int(max(xs) // 32) + 1):
                        for b in range(int(min(ys) // 32), int(max(ys) // 32) + 1):
                            out.setdefault((int(m), a, b), []).append(q)
    return out


def _on_under(under, i, x, y, z):
    """is this height on that terrain (within 3 yd)?"""
    for q in under.get((i, int(x // 32), int(y // 32)), ()):
        a = q[0]
        for b, c in zip(q[1:], q[2:]):
            d = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if abs(d) < 1e-9:
                continue
            u = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / d
            v = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / d
            if u >= -0.001 and v >= -0.001 and u + v <= 1.001 and abs(a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2]) - z) < 3:
                return True
    return False


def heights(hz, spwz=None, left=None, under=None):
    """players' spots -> ihz[key] = [[i, x, y, z, n], ...]: spots within HZ_XY yd and HZ_Z yd of height merged
    (weighted by visits), n = how many players saw it there; the HZ_KEEP spots most players saw, most first. A spot on
    the wrong floor (_wrong_floor) or on the terrain under a city (under: load_under()) isn't given out (-> left): the recording stays, and still counts as a sighting (presence)"""
    out = {}
    for key, rows in hz.items():
        groups = []                              # [i, sx, sy, sz, w, players]
        for i, x, y, z, n, who in rows:
            n = max(1, int(n))
            for g in groups:
                gx, gy, gz = g[1] / g[4], g[2] / g[4], g[3] / g[4]
                if g[0] == i and abs(gz - z) <= HZ_Z and (gx - x) ** 2 + (gy - y) ** 2 <= HZ_XY ** 2:
                    g[1] += x * n; g[2] += y * n; g[3] += z * n; g[4] += n; g[5].add(who)
                    break
            else:
                groups.append([i, x * n, y * n, z * n, n, {who}])
        groups.sort(key=lambda g: (-len(g[5]), -g[4]))
        spots = [[g[0], round(g[1] / g[4], 1), round(g[2] / g[4], 1), round(g[3] / g[4], 1), len(g[5])] for g in groups]
        known = _get(spwz or {}, key)
        good = [p for p in spots if not _wrong_floor(known, *p[:4]) and not (under and _on_under(under, *p[:4]))]
        if left is not None:
            left += [[key] + p for p in spots if p not in good]
        if good:
            out[key] = good[:HZ_KEEP]
    return out


# ------------------------------------------------------------------ R-14 who is really there (EverArrow r95)
OK_SPOTS = 30
MISS_CHARS, MISS_SENDERS, MISS_DAYS = 3, 2, 60     # marks from this many different characters / senders, not older than
SEEN_BY, SEEN_FAR, MISS_NEAR = 40.0, 80.0, 15.0    # yd: a sighting confirms spots (stood by him / from further off); a mark's spot


def map_rows(db):
    """uiMap -> its whole-map umaa row, to turn map spots (0-1000) into world yards (the inverse of build.ui_place)"""
    um = {}
    for r in (db.get("umaa") or {}).values():
        if isinstance(r, list) and len(r) >= 12 and r[3:7] == [0, 0, 1, 1] and isinstance(r[0], int) and _nums(*r[7:12]):
            um.setdefault(r[0], r)
    return um


def map_world(um, m, mx, my):
    r = um.get(_k(m))
    if not r or not _nums(mx, my):
        return None
    return r[1], r[10] - my / 1000.0 * (r[10] - r[7]), r[11] - mx / 1000.0 * (r[11] - r[8])


def presence(db, x, sp=None, now=None, met=()):
    """R-14 (user 2026-12-23: an NPC only goes when several characters found nobody, never where somebody saw him):
    -> npcgone["c123" / "f<flight node>"] = [[i, x, y], ...]: spots of the database marked by MISS_CHARS+ characters of
    MISS_SENDERS+ senders in the last MISS_DAYS days, with no sighting ever near (ihz recordings, npcok, new spawns, players'
    map spots, or a shop / lesson / service recorded with one who has a single spot (met: npc ids)); event NPCs never. The
    spot stays in spw / spm.
    -> npcok["c123"] = [[i, x, y], ...]: every spot of the database somebody saw him at that ihz doesn't have within SEEN_BY
    yd (EverArrow takes no marks there), for NPCs with up to OK_SPOTS spots - a mob's camp is nobody's place."""
    now = time.time() if now is None else now
    um, spw, spm = map_rows(db), db.get("spw") or {}, db.get("spm") or {}
    near = lambda a, b, r: a[0] == b[0] and (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2 <= r * r

    def spots(key):
        out = [(g[0], g[j], g[j + 1]) for g in _get(spw, key) or [] if isinstance(g, list) for j in range(1, len(g) - 1, 2)]
        for m, pts in (_get(spm, key) or {}).items():
            for j in range(0, len(pts) - 1, 2):
                w = map_world(um, m, pts[j], pts[j + 1])
                if w and not any(near(w, s, 25) for s in out):
                    out.append(w)
        return out

    met = {_k(n) for t in (met, x.get("vendx") or (), x.get("trn") or ()) for n in t}

    def seen(key):
        out = [(e[0], e[1], e[2], SEEN_BY) for e in (x.get("hz") or {}).get(key, ())]
        out += [(e[0], e[1], e[2], SEEN_BY if e[3] else SEEN_FAR) for e in (x.get("npcok") or {}).get(key, ())]
        for e in (x.get("nspawn") or {}).get(key, ()):
            try:
                out.append((int(float(e["i"])), float(e["x"]), float(e["y"]), SEEN_BY))
            except (KeyError, TypeError, ValueError):
                continue
        for m, pts in ((sp or {}).get(key[0] + ":" + key[1:]) or {}).items():
            for j in range(0, len(pts) - 1, 2):
                w = map_world(um, m, pts[j], pts[j + 1])
                if w:
                    out.append(w + (SEEN_BY,))
        if not out and _k(key[1:]) in met:          # (dealt with, nobody wrote down where: his only spot)
            known = spots(key)
            out = [p + (SEEN_BY,) for p in known] if len(known) == 1 else []
        return out

    nevent, pilots = db.get("nevent") or {}, None
    gone = {}
    for key, marks in sorted((x.get("npcmiss") or {}).items()):
        if key[0] == "c":
            if _get(nevent, _k(key[1:])):
                continue
            known, saw = spots(key), seen(key)
        else:
            t = _get(db.get("taxi") or {}, _k(key[1:]))
            if not (isinstance(t, list) and len(t) >= 4 and _nums(*t[1:4])):
                continue
            if pilots is None:                   # (nobody knows who stands there: any flight master seen there counts,
                pilots = [s for n, w in (db.get("nsvc") or {}).items() if "f" in str(w) for s in seen("c%s" % n)]
                stood = [s for k in set(x.get("npcok") or {}) | set(x.get("hz") or {}) if k[0] == "c" for s in seen(k)]
            known = [(t[1], t[2], t[3])]         # and whoever was seen right on the spot)
            saw = pilots + [s for s in stood if s[3] == SEEN_BY and near(known[0], s, 12)]
        rows = []
        for p in known:
            if any(near(p, s, s[3]) for s in saw):
                continue
            who, senders = set(), set()
            for sp_, codes in marks.items():
                if near(p, sp_, MISS_NEAR):
                    for c, (t, by) in codes.items():
                        if now - t <= MISS_DAYS * 86400:
                            who.add(c)
                            senders |= by
            if len(who) >= MISS_CHARS and len({"relay" if str(b).startswith("relay-") else b for b in senders}) >= MISS_SENDERS:
                rows.append([p[0], int(round(p[1])), int(round(p[2]))])
        if rows:
            gone[key] = rows
    ok = {}
    keys = {k for t in ("npcok", "hz", "nspawn") for k in x.get(t) or {}} | {k.replace(":", "") for k in sp or {}} | {"c%s" % n for n in met}
    for key in sorted(k for k in keys if re.fullmatch(r"c\d+", k)):
        known = spots(key)
        if not known or len(known) > OK_SPOTS:
            continue
        ihz, saw = (db.get("ihz") or {}).get(key) or [], seen(key)
        rows = [[p[0], int(round(p[1])), int(round(p[2]))] for p in known
                if any(near(p, s, s[3]) for s in saw) and not any(near(p, z, SEEN_BY) for z in ihz)]
        if rows:
            ok[key] = rows
    return gone, ok


ENT_FAR = 1000.0


def entrance_check(db, far=ENT_FAR):
    """spf.Entrances against QuestieDB's dungeon spots (dng, same name): an entrance farther than `far` yd from every
    spot dng has for that dungeon on its continent is listed (R-8: The Shaper's Terrace sat 4,086 yd off, in Mulgore;
    100-330 yd is normal - a cave mouth vs a zone marker). -> {"checked", "far": [[key, name, yd], ...]}"""
    um = {}
    for r in (db.get("umaa") or {}).values():
        if isinstance(r, list) and len(r) >= 12 and r[3:7] == [0, 0, 1, 1] and isinstance(r[0], int) and _nums(*r[7:12]):
            um.setdefault(r[0], r)
    spots = {}
    for v in (db.get("dng") or {}).values():
        if not (isinstance(v, list) and len(v) >= 3 and isinstance(v[0], str) and isinstance(v[2], list)):
            continue
        p = v[2]
        for j in range(0, len(p) - 2, 3):
            r = um.get(p[j]) if isinstance(p[j], int) else None
            if r and _nums(p[j + 1], p[j + 2]):
                x = r[10] - p[j + 2] / 1000.0 * (r[10] - r[7])
                y = r[11] - p[j + 1] / 1000.0 * (r[11] - r[8])
                spots.setdefault(_ent_name(v[0]), []).append((r[1], x, y))
    out, checked = [], 0
    for k, e in (((db.get("spf") or {}).get("Entrances")) or {}).items():
        if not isinstance(e, dict):
            continue
        pts = [(x, y) for m, x, y in spots.get(_ent_name(e.get("name")), ()) if m == e.get("map")]
        if not pts or not _nums(e.get("x"), e.get("y")):
            continue
        checked += 1
        d = min(((x - e["x"]) ** 2 + (y - e["y"]) ** 2) ** 0.5 for x, y in pts)
        if d > far:
            out.append([k, e.get("name"), round(d)])
    return {"checked": checked, "far": out}


ENT_ALIAS = {"stormwind stockade": "stockade", "sunken temple": "temple of atalhakkar", "ahnqiraj temple": "temple of ahnqiraj"}


def _ent_name(n):
    n = str(n or "").lower().replace("'", "").replace("\u2019", "")
    n = n[4:] if n.startswith("the ") else n
    return ENT_ALIAS.get(n, n)


def _nums(*v):
    return all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)


def height_check(db, far=40.0, floor=6.0):
    """players' spots (ihz) against the database: far from every known spawn of the key on that continent, or a
    known spawn height (spwz) more than a floor off. -> report dict (counts + examples)"""
    far_l, z_l, checked = [], [], 0
    for key, spots in (db.get("ihz") or {}).items():
        rows = _get(db.get("spw") or {}, key) or []
        rowz = _get(db.get("spwz") or {}, key) or []       # [[map, x, y, z, x, y, z, ...]] (30 spawns or fewer)
        for i, x, y, z, n in spots:
            # every spawn (spw) for the distance; the heights where spwz has them (it can hold fewer spawns)
            pts = []
            for r in rowz:
                if isinstance(r, list) and len(r) >= 4 and r[0] == i:
                    pts += [(r[j], r[j + 1], r[j + 2]) for j in range(1, len(r) - 2, 3)]
            for r in rows:
                if isinstance(r, list) and len(r) >= 3 and r[0] == i:
                    pts += [(r[j], r[j + 1], None) for j in range(1, len(r) - 1, 2)]
            if not pts:
                continue
            checked += 1
            d = min(((x - a) ** 2 + (y - b) ** 2) ** 0.5 for a, b, c in pts)
            near = [(((x - a) ** 2 + (y - b) ** 2) ** 0.5, c) for a, b, c in pts if c is not None]
            near = [t for t in near if t[0] <= 15]
            pz = min(near, key=lambda t: t[0])[1] if near else None
            name = _name(_get(db.get("npc" if key[0] == "c" else "obj") or {}, int(key[1:])))
            if d > far:
                far_l.append([key, name, i, x, y, round(d), n])
            elif isinstance(pz, (int, float)) and abs(pz - z) > floor:
                z_l.append([key, name, i, x, y, z, pz, n])
    far_l.sort(key=lambda r: -r[5])
    return {"checked": checked, "far": len(far_l), "height": len(z_l), "far_ex": far_l[:25], "height_ex": z_l[:25]}


# ------------------------------------------------------------------ R-6 spawn points far from the servers' spawns
FAR_YD, FAR_MIN_SERVER, FAR_MAX_GROUP, FAR_OWN = 250.0, 5, 3, 30.0


def far_spawns(db, players=()):
    """spfar[key] = [[map, x, y, ...]]: spw points FAR_YD+ yd from every spawn the server databases have (spwz) on
    that map, when they have FAR_MIN_SERVER+ there and no more than FAR_MAX_GROUP such points - most likely spawns of
    an event (an escort's ambushers, a summon) or an old position (R-6, 2026-12-19). Flagged, not dropped: the
    sources keep their say; addons lead to the other spawns first. A point a player recorded (players) is never
    flagged (nor one within FAR_OWN yd of a spot a player saw it at). -> (spfar, examples for the report)"""
    out, ex = {}, []
    spwz = db.get("spwz") or {}
    mine = {}
    for t, k, i, x, y in players:            # ("w", key, continent, x, y): spots players saw it at
        if t == "w":
            mine.setdefault((k, i), []).append((x, y))
    for key, groups in (db.get("spw") or {}).items():
        zrows = _get(spwz, key)
        if not (zrows and isinstance(groups, list)):
            continue
        for g in groups:
            if not (isinstance(g, list) and len(g) >= 3):
                continue
            zp = [(r[j], r[j + 1]) for r in zrows if isinstance(r, list) and len(r) >= 4 and r[0] == g[0]
                  for j in range(1, len(r) - 2, 3)]
            if len(zp) < FAR_MIN_SERVER:
                continue
            far = []
            for j in range(1, len(g) - 1, 2):
                x, y = g[j], g[j + 1]
                if any((x - a) ** 2 + (y - b) ** 2 <= FAR_OWN ** 2 for a, b in mine.get((key, g[0]), ())):
                    continue
                d = min(((x - a) ** 2 + (y - b) ** 2) ** 0.5 for a, b in zp)
                if d >= FAR_YD:
                    far.append((x, y, d))
            if far and len(far) <= FAR_MAX_GROUP:
                row = [g[0]]
                for x, y, d in far:
                    row += [x, y]
                out.setdefault(key, []).append(row)
                name = _name(_get(db.get("npc" if key[0] == "c" else "obj") or {}, int(key[1:])))
                ex.append([key, name, g[0], " / ".join("%d,%d" % (x, y) for x, y, d in far), round(min(d for x, y, d in far)), len(zp)])
    ex.sort(key=lambda r: -r[4])
    return out, ex


# ------------------------------------------------------------------ R-7 dungeon rooms players learned (nav.dg)
DG_PLAYERS, DG_TIMES = 2, 3


def npc_names(db):
    """every NPC name the database knows, in every locale (a "n:" landmark must be one, or 2+ players saw it)"""
    names = set()
    for row in (db.get("npc") or {}).values():
        n = _name(row)
        if isinstance(n, str):
            names.add(n)
    for lc in (db.get("loc") or {}).values():
        for n in ((lc or {}).get("npc") or {}).values():
            if isinstance(n, str):
                names.add(n)
            elif isinstance(n, list) and n and isinstance(n[0], str):
                names.add(n[0])
    return names


def known_names(db):
    """names the game itself has, in every locale: NPCs, objects and areas - the texts a single player may add to idg"""
    names = npc_names(db)
    for t in ("obj", "area"):
        for row in (db.get(t) or {}).values():
            n = _name(row)
            if isinstance(n, str):
                names.add(n)
    for lc in (db.get("loc") or {}).values():
        for t in ("obj", "area"):
            for n in ((lc or {}).get(t) or {}).values():
                n = n[0] if isinstance(n, list) and n else n
                if isinstance(n, str):
                    names.add(n)
    return names


def dungeon_learn(dg, names=frozenset()):
    """players' dungeon rooms (x["dg"][inst][part][key] = {sender: count}, one sender's copies already merged with the
    highest count) -> idg[inst] = {at = {[room] = {[landmark] = n}}, go = {["A>B"] = n}, door = {[room] = n}}, n = the
    senders' counts added up. An entry ships when DG_PLAYERS+ players saw it or n >= DG_TIMES - but every text in it
    (the room names, a "n:<name>" / "q:<objective>" landmark) must be a name the game has (names: NPCs, objects, areas
    in any locale) or DG_PLAYERS+ players must have sent it, so one player can't put a name or a message in the
    release (review, R-7)."""
    def ok(c, *texts):
        players, n = len(c), sum(c.values())
        if players >= DG_PLAYERS:
            return True
        return n >= DG_TIMES and all(t in names for t in texts)

    def lm_text(k):
        k = str(k)
        return (k[2:],) if k[:2] in ("n:", "q:") else ()

    out = {}
    for inst, e in dg.items():
        row = {}
        at = {}
        for room, keys in (e.get("at") or {}).items():
            ks = {k: sum(c.values()) for k, c in keys.items() if ok(c, room, *lm_text(k))}
            if ks:
                at[room] = ks
        if at:
            row["at"] = at
        for part in ("go", "door"):
            v = {k: sum(c.values()) for k, c in (e.get(part) or {}).items()
                 if ok(c, *(str(k).split(">", 1) if part == "go" else (k,)))}
            if v:
                row[part] = v
        if row:
            out[inst] = row
    return out


def crafted_drops(db):
    """R-15 (Questicus, ticket T-0036): loot lists without a chance (rate 0) name what a pattern makes beside the pattern itself
    (five leather helms on bosses of Razorfen Kraul, the Stockade, Blackfathom Deeps ...). Armour or a weapon a recipe makes, with no chance from any source: made, not dropped - its
    drop rows go. One source with a chance, or anybody who looted it
    (seen: too few kills for a chance yet), and nothing is touched. -> [[item, name, rows]]"""
    out = []
    looted = {str(k) for v in (db.get("seen") or {}).values() if isinstance(v, dict) for k, n in v.items() if (n[0] if isinstance(n, (list, tuple)) and n else n)}
    for i in list(db.get("rmade") or {}):
        it = _get(db.get("item") or {}, i)
        if str(i) in looted or not (isinstance(it, list) and len(it) > 4 and it[4] in (2, 4)):
            continue
        rows = [(t, k, db[t][k]) for t in ("drop", "odrop", "idrop") for k in (_k(i), str(i)) if (db.get(t) or {}).get(k)]
        if not rows or any(not isinstance(r, (list, tuple)) or len(r) < 2 or r[1] for _, _, v in rows for r in v):
            continue
        for t, k, _ in rows:
            db[t].pop(k, None)
        out.append([_k(i), _name(it), sum(len(v) for _, _, v in rows)])
    return sorted(out)


def build_all(db, place):
    """every table above into db; -> the coverage report"""
    db["seen"] = {k: v for k, v in (db.get("seen") or {}).items() if v}       # (a corpse with nothing in it: no rows)
    db["qflag"] = quest_flags(db)
    db["gaps"], report = coverage(db)
    db["recipe"], db["rmade"] = recipes(db)
    report["craftedDrops"] = crafted_drops(db)
    loot = _loot_index(db)
    db["gnode"] = gather_nodes(db, place, loot)
    db["rarenpc"] = rares(db, place, loot)
    db["treasure"] = treasures(db, place, db["gnode"], loot)
    report["heights"] = height_check(db)
    report["entrances"] = entrance_check(db)
    report["npcgone"] = [[k, _name(_get(db.get("npc" if k[0] == "c" else "taxi") or {}, _k(k[1:]))),
                          " / ".join("%d: %d, %d" % tuple(p) for p in v)] for k, v in sorted((db.get("npcgone") or {}).items())]
    so = db.get("shipobs") or {}
    report["ships"] = {k: [len(v), len({r[3] for r in v})] for k, v in so.items()}
    db["spfar"], fx = far_spawns(db, db.pop("_nspawn", None) or ())
    report["farSpawns"] = {"keys": len(db["spfar"]), "points": sum(len(g) - 1 for v in db["spfar"].values() for g in v) // 2,
                           "ex": fx[:30]}
    print("features: quest flags %d, gaps %d, recipes %d (%d items made), gathering nodes %d, rares %d, treasures %d"
          % (len(db["qflag"]), len(db["gaps"]), len(db["recipe"]), len(db["rmade"]), len(db["gnode"]),
             len(db["rarenpc"]), len(db["treasure"])))
    if report["craftedDrops"]:
        print("crafted, not dropped: %d items' drop rows without a chance left out (%s)"
              % (len(report["craftedDrops"]), ", ".join("%s %s" % (r[0], r[1]) for r in report["craftedDrops"][:12])))
    return report
