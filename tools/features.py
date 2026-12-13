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
import re

PROFESSIONS = {164, 165, 171, 185, 186, 197, 202, 333, 129, 356, 182, 393, 755}
# race bits; Forever also marks its own faction quests with bit 32 (Alliance) / bit 33 (Horde) (independent review 1)
HORDE, ALLIANCE = 2 | 16 | 32 | 128 | (1 << 33), 1 | 4 | 8 | 64 | (1 << 32)
JUNK_TITLE = re.compile(r"<\s*(unused|nyi|test|txt)\s*>", re.I)     # (not "Test of Faith": only the <...> tags)
ZONE_SAMPLE = 400            # spawn points looked at per object / npc for its zones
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


def build_all(db, place):
    """every table above into db; -> the coverage report"""
    db["seen"] = {k: v for k, v in (db.get("seen") or {}).items() if v}       # (a corpse with nothing in it: no rows)
    db["qflag"] = quest_flags(db)
    db["gaps"], report = coverage(db)
    db["recipe"], db["rmade"] = recipes(db)
    loot = _loot_index(db)
    db["gnode"] = gather_nodes(db, place, loot)
    db["rarenpc"] = rares(db, place, loot)
    db["treasure"] = treasures(db, place, db["gnode"], loot)
    print("features: quest flags %d, gaps %d, recipes %d (%d items made), gathering nodes %d, rares %d, treasures %d"
          % (len(db["qflag"]), len(db["gaps"]), len(db["recipe"]), len(db["rmade"]), len(db["gnode"]),
             len(db["rarenpc"]), len(db["treasure"])))
    return report
