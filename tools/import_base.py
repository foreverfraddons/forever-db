"""Import a MaNGOS-family world database dump (cMaNGOS classic-db, VMaNGOS, ...) into the
source format (one JSON per source; tools/merge.py combines them).

VMaNGOS keeps one row per patch (column `patch`) or a patch range (`patch_min`/`patch_max`);
only rows valid in the final patch (1.12) are used.

  python tools/import_base.py <folder with .sql/.sql.gz/.zip dumps> data/base.json

Master format (JSON keys are strings; ids are numbers in the values):
  npc   {id: [name, subname, minLv, maxLv, rank]}
  obj   {id: [name]}
  item  {id: [name, quality, reqLevel]}
  quest {id: [title, level, minLevel]}
  qg    {questId: ["c123", "o45"]}       quest givers
  qe    {questId: ["c123"]}              quest enders
  drop  {itemId: [[npc, chance], ...]}   chance per 10000
  odrop {itemId: [[obj, chance], ...]}
  idrop {itemId: [[containerItem, chance], ...]}
  vend  {itemId: [npc, ...]}
  rew   {itemId: [questId, ...]}
  start {itemId: questId}
  world {itemId: minLevel}               world drops (shared loot tables)
  spw   {"c123": [[map, x, y, x, y, ...], ...]}   world coordinates per map
  wpath {"c123": [[map, loop, x, y, z, x, y, z, ...], ...]}   the route a creature patrols, one row per spawn (patrols())
"""
import json, math, sys, os
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))
from sqldump import read_tables, Table, find_dumps

TABLES = ["creature_template", "creature", "gameobject_template", "gameobject", "item_template",
          "creature_loot_template", "gameobject_loot_template", "item_loot_template", "reference_loot_template",
          "disenchant_loot_template",
          "npc_vendor", "npc_vendor_template", "quest_template", "creature_questrelation",
          "creature_involvedrelation", "gameobject_questrelation", "gameobject_involvedrelation",
          "quest_relations", "questgiver_greeting",
          "npc_trainer", "npc_trainer_template", "spell_template", "game_event", "game_event_creature",
          "pet_levelstats", "creature_onkill_reputation",
          "creature_spawn_entry", "gameobject_spawn_entry",   # cMaNGOS: a spawn with id 0 picks one of these entries
          # what mobs cast: cMaNGOS creature_spell_list (+ creature_template.SpellList) and EventAI creature_ai_scripts
          # (action type 11); VMaNGOS creature_spells (+ creature_template.spell_list_id) and creature_ai_events ->
          # creature_ai_scripts (command 15) - the two creature_ai_scripts tables differ, told apart by their columns
          "creature_spell_list", "creature_spells", "creature_ai_events", "creature_ai_scripts",
          # where creatures patrol (cMaNGOS): per spawn, else per creature
          "creature_movement", "creature_movement_template", "dbscripts_on_creature_movement"]

WORLD_DROP_USERS = 40     # a shared loot table used by this many creatures = world drop
SPAWNZ_MAX = 30          # spwz only for things with this many spawns or fewer
SPAWN_CAP = 5000          # spawn points kept per creature/object (was 120: cut common nodes / mobs short)
MIN_CHANCE = 1            # per 10000; smaller drops are dropped


FINAL_PATCH = 10          # VMaNGOS patch index of 1.12


def final_patch(raw):
    """Keep only rows valid in the last patch: newest `patch` row per entry, patch_max >= 1.12."""
    if not raw or not raw.get("cols"):
        return raw
    cols = raw["cols"]
    rows = raw["rows"]
    if "patch_max" in cols:
        k = cols.index("patch_max")
        rows = [r for r in rows if r[k] is None or r[k] >= FINAL_PATCH]
    if "patch" in cols and "entry" in cols:
        kp, ke = cols.index("patch"), cols.index("entry")
        best = {}
        for r in rows:
            p = r[kp] or 0
            if p <= FINAL_PATCH and (r[ke] not in best or p >= (best[r[ke]][kp] or 0)):
                best[r[ke]] = r
        rows = list(best.values())
    return {"cols": cols, "rows": rows}


# EventAI event types (same numbers in cMaNGOS and VMaNGOS) -> when the mob casts:
#   c in a fight (timers, range, its target's health / auras, behind its target ...)
#   o out of a fight / on itself before one (out-of-combat timers, missing buff, on spawn)
#   h at low health of its own   a when it pulls (aggro)   d when it dies   i when its target casts (interrupts)
#   f helps a friend (heals / buffs / cleanses others)   x anything else (scripted, emotes, summons ...)
EVENT_WHEN = {0: "c", 1: "o", 2: "h", 3: "c", 4: "a", 5: "x", 6: "d", 7: "x", 8: "x", 9: "c", 10: "o", 11: "o",
              12: "c", 13: "i", 14: "f", 15: "f", 16: "f", 17: "x", 21: "x", 22: "x", 23: "c", 24: "c", 27: "o",
              28: "c", 29: "c", 31: "c", 32: "c", 33: "c"}
WHEN_ORDER = "caihfodx"


PATROL_MAPS = (0, 1)      # patrols are kept for the open world: inside instances addons get no position
PATROL_MIN = 80           # yards from one end to the other: less isn't a route worth walking
PATROL_SPAWNS = 3         # and only for creatures with this many spawns or fewer (one of many is found at its camp)
PATROL_STEP = 5           # yards a simplified route may be off the real one


def _seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    u = 0 if l2 == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
    return math.hypot(p[0] - a[0] - u * dx, p[1] - a[1] - u * dy)


def _simplify(pts, tol):
    """Douglas-Peucker, both ends kept."""
    keep, todo = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while todo:
        a, b = todo.pop()
        best, bd = None, tol
        for k in range(a + 1, b):
            d = _seg_dist(pts[k], pts[a], pts[b])
            if d > bd:
                best, bd = k, d
        if best is not None:
            keep.add(best)
            todo += [(a, best), (best, b)]
    return [pts[k] for k in sorted(keep)]


def _tip(q, line):
    """q lies beyond the end of the line: more than PATROL_STEP off it, and no part of it is nearer than its end."""
    d = min(_seg_dist(q, line[k], line[k + 1]) for k in range(len(line) - 1))
    return d > PATROL_STEP and d >= math.dist(q[:2], line[-1][:2]) - 0.01


def patrol_route(pts, linear=False):
    """The points a creature walks, over and over -> (loop, points): loop 0 = there and back between two ends (the way
    there is kept), loop 1 = a round (first point not repeated). None when it isn't a route worth walking."""
    p = [pts[0]]
    for q in pts[1:]:
        if math.dist(q[:2], p[-1][:2]) >= 1:
            p.append(q)
    if len(p) < 2:
        return None
    # (every pair, thinned out on long routes)
    st = max(1, len(p) // 150)
    if max(math.dist(p[a][:2], p[b][:2]) for a in range(0, len(p), st) for b in range(a, len(p), st)) < PATROL_MIN:
        return None
    if linear:
        return 0, _simplify(p, PATROL_STEP)
    gap = math.dist(p[0][:2], p[-1][:2])
    if gap > PATROL_MIN and gap > 0.35 * sum(math.dist(a[:2], b[:2]) for a, b in zip(p, p[1:])):
        # a one-way list whose ends are far apart: nobody drew the way back, so the way there is all that is known
        return 0, _simplify(p, PATROL_STEP)

    def off(a, b):            # how far the line a lies off the line b, looked at every 10 yd (all but the odd tenth)
        a = [(u[0] + (v[0] - u[0]) * n / m, u[1] + (v[1] - u[1]) * n / m) for u, v in zip(a, a[1:])
             for m in (int(math.dist(u[:2], v[:2]) // 10) + 1,) for n in range(m + 1)]
        d = sorted(min(_seg_dist(q, b[k], b[k + 1]) for k in range(len(b) - 1)) for q in a)
        return d[int(0.9 * (len(d) - 1))]
    # walked round and round. There and back = the round folds in two at a turning point: 120 marks at even steps,
    # the mark where the way before it and the way after it match best, then both halves must be the same ground
    ring = p + [p[0]]
    at = [0]
    for a, b in zip(ring, ring[1:]):
        at.append(at[-1] + math.dist(a[:2], b[:2]))
    N, marks, k = 120, [], 0
    for n in range(N):
        d = at[-1] * n / N
        while at[k + 1] < d:
            k += 1
        u = (d - at[k]) / max(1e-9, at[k + 1] - at[k])
        marks.append(tuple(ring[k][q] + (ring[k + 1][q] - ring[k][q]) * u for q in (0, 1)))
    turn = min(range(N // 2), key=lambda a: sum(math.dist(marks[(a + k) % N], marks[(a - k) % N]) for k in range(1, N // 2)))
    s = at[-1] * turn / N
    # (the list's own points from one turning point to the other, and back)
    first = [k for k in range(len(p)) if s - 1 <= at[k] <= s + at[-1] / 2 + 1]
    if first:
        out = p[first[0]:first[-1] + 1]
        back = p[first[-1]:] + p[:first[0] + 1]
        if len(out) >= 2 and len(back) >= 2 and off(out, back) <= 15 and off(back, out) <= 15:
            # (the turning point is only known to 1/120 of the round: the real ends may be the next points of the list)
            for step in (1, -1):
                k = first[-1] if step == 1 else first[0]
                for n in range(1, 4):
                    q = p[(k + step * n) % len(p)]
                    if not _tip(q, out[::step]):
                        break
                    out = out + [q] if step == 1 else [q] + out
            return 0, _simplify(out, PATROL_STEP)
    r = _simplify(p + [p[0]], PATROL_STEP)[:-1]
    return (1, r) if len(r) >= 3 else (0, r)


def patrols(T, out):
    """wpath: the routes creatures patrol (cMaNGOS creature_movement per spawn, else creature_movement_template). A walk
    whose last point turns the creature to wandering there for good (a colossus marching to its place) isn't one."""
    c, m, mt = T["creature"], T["creature_movement"], T["creature_movement_template"]
    gc, mc = c.col("guid"), c.col("movementtype")
    if gc is None or mc is None or m.col("positionx") is None:
        return                      # (another database's layout: not read)
    # movement scripts that end the walk: SET_MOVEMENT (20) to random (1) without a timer (datalong3), and no later
    # command back to waypoints (2)
    ds, moves = T["dbscripts_on_creature_movement"], defaultdict(list)
    sc = [ds.col(q) for q in ("id", "delay", "command", "datalong", "datalong3")]
    if None not in sc:
        for r in ds:
            if r[sc[2]] == 20:
                moves[r[sc[0]]].append((r[sc[1]], r[sc[3]], r[sc[4]]))
    stops = {k for k, v in moves.items() if any(m == 1 and not timer and not any(b[1] == 2 and b[0] >= at for b in v)
                                                for at, m, timer in v)}

    def points(t, key, only=None):
        d, end = defaultdict(list), {}
        sid = t.col("scriptid")
        k, n, x, y, z = (t.col(q) for q in (key, "point", "positionx", "positiony", "positionz"))
        if None in (k, n, x, y, z):
            return d
        for r in t:
            if only is None or r[only] == 0:
                d[r[k]].append((r[n], r[x], r[y], r[z]))
                if sid is not None and r[n] >= end.get(r[k], (0, 0))[0]:
                    end[r[k]] = (r[n], r[sid])
        return {a: [] if a in end and end[a][1] in stops else [q[1:] for q in sorted(v)] for a, v in d.items()}
    own, common = points(m, "id"), points(mt, "entry", mt.col("pathid"))
    count, rows = defaultdict(int), defaultdict(list)
    i, mp = c.col("id"), c.col("map")
    for r in c:
        if r[i]:
            count[r[i]] += 1
            if r[mc] in (2, 4) and r[mp] in PATROL_MAPS:
                pts = own[r[gc]] if r[gc] in own else common.get(r[i])
                route = pts and patrol_route(pts, r[mc] == 4)
                if route:
                    row = [r[mp], route[0]] + [int(round(v)) for q in route[1] for v in q]
                    if row not in rows[r[i]]:
                        rows[r[i]].append(row)
    for e, v in rows.items():
        if count[e] <= PATROL_SPAWNS:
            out["wpath"]["c%d" % e] = v


def mob_spells(T, out):
    """nspell[npc] = {spell: [when letters, repeat min s, repeat max s]} - every spell the server databases make a
    creature cast. 0 / 0 = once (or no timer). A spell met in several places keeps every letter and the shortest /
    longest repeat."""
    found = defaultdict(dict)

    def add(npc, spell, when, lo=0, hi=0):
        if not npc or not spell or spell <= 0:
            return
        lo, hi = max(0, int(round(lo or 0))), max(0, int(round(hi or 0)))
        if hi < lo:
            hi = lo
        cur = found[npc].get(spell)
        if not cur:
            found[npc][spell] = [when, lo, hi]
            return
        if when not in cur[0]:
            cur[0] = "".join(ch for ch in WHEN_ORDER if ch in cur[0] + when)
        if lo and (not cur[1] or lo < cur[1]):
            cur[1] = lo
        cur[2] = max(cur[2], hi)

    ct = T["creature_template"]
    c_entry = ct.col("entry")
    c_list = ct.col("spelllist", "spell_list_id")
    lists = defaultdict(list)
    for r in ct:
        if c_list is not None and r[c_list]:
            lists[r[c_list]].append(r[c_entry])

    # cMaNGOS: creature_spell_list rows (Id, SpellId, RepeatMin / RepeatMax ms) - the creature's fight rotation
    sl = T["creature_spell_list"]
    if sl.col("spellid") is not None:
        i, s, a, b = sl.col("id"), sl.col("spellid"), sl.col("repeatmin"), sl.col("repeatmax")
        for r in sl:
            for npc in lists.get(r[i], ()):
                add(npc, r[s], "c", (r[a] or 0) / 1000, (r[b] or 0) / 1000)
    # VMaNGOS: creature_spells (entry, spellId_1..8, delayRepeatMin_n / delayRepeatMax_n seconds)
    cs = T["creature_spells"]
    if cs.col("entry") is not None:
        for r in cs:
            for n in range(1, 9):
                s = cs.col("spellid_%d" % n)
                if s is None:
                    break
                a, b = cs.col("delayrepeatmin_%d" % n), cs.col("delayrepeatmax_%d" % n)
                for npc in lists.get(r[cs.col("entry")], ()):
                    add(npc, r[s], "c", r[a] if a is not None else 0, r[b] if b is not None else 0)

    def timer(etype, r, t):
        # in-fight / out-of-fight timers: params 3 / 4 = repeat min / max in ms; other events repeat on params 3 / 4 too
        p3, p4 = t.col("event_param3"), t.col("event_param4")
        if etype in (0, 1, 2, 9, 12, 13, 14, 23, 24, 27, 28, 29, 33) and p3 is not None:
            return (r[p3] or 0) / 1000, (r[p4] or 0) / 1000
        return 0, 0

    ai = T["creature_ai_scripts"]
    if ai.col("action1_type") is not None:          # cMaNGOS EventAI: action type 11 = cast, param1 = spell
        cid, et = ai.col("creature_id"), ai.col("event_type")
        for r in ai:
            when = EVENT_WHEN.get(r[et], "x")
            lo, hi = timer(r[et], r, ai)
            for n in (1, 2, 3):
                if r[ai.col("action%d_type" % n)] == 11:
                    add(r[cid], r[ai.col("action%d_param1" % n)], when, lo, hi)
    elif ai.col("command") is not None:              # VMaNGOS: creature_ai_events -> scripts, command 15 = cast spell
        casts = defaultdict(list)
        for r in ai:
            if r[ai.col("command")] == 15 and r[ai.col("datalong")]:
                casts[r[ai.col("id")]].append(r[ai.col("datalong")])
        ev = T["creature_ai_events"]
        if ev.col("creature_id") is not None:
            cid, et = ev.col("creature_id"), ev.col("event_type")
            for r in ev:
                when = EVENT_WHEN.get(r[et], "x")
                lo, hi = timer(r[et], r, ev)
                for n in (1, 2, 3):
                    for sp in casts.get(r[ev.col("action%d_script" % n)], ()):
                        add(r[cid], sp, when, lo, hi)
    for npc, spells in found.items():
        out[npc] = spells


def build(tables):
    T = {k: Table(final_patch(tables.get(k))) for k in TABLES}
    out = {k: {} for k in ["npc", "obj", "item", "quest", "qg", "qe", "drop", "odrop", "idrop", "vend", "rew", "start", "world", "spw", "spwz", "wpath", "qrw",
                           "qtext", "qgreet",
                           "trainer", "tspell", "vlim", "nsvc", "nevent", "gevent", "gofocus", "petstats", "iprice", "golock", "gofish", "smake", "nftmpl", "qrepb", "krep", "idis", "dloot", "nspell"]}

    # --- creatures
    ct = T["creature_template"]
    c_entry, c_name, c_sub = ct.col("entry"), ct.col("name"), ct.col("subname")
    c_min, c_max, c_rank = ct.col("minlevel", "level_min"), ct.col("maxlevel", "level_max"), ct.col("rank")
    c_loot, c_vtpl = ct.col("lootid", "loot_id"), ct.col("vendortemplateid", "vendor_id")
    npc_loot, npc_vtpl, npc_level = {}, {}, {}
    for r in ct:
        e = r[c_entry]
        out["npc"][e] = [r[c_name], r[c_sub] or None if c_sub is not None else None,
                         r[c_min] if c_min is not None else None, r[c_max] if c_max is not None else None,
                         r[c_rank] if c_rank is not None else 0]
        npc_level[e] = r[c_min] if c_min is not None else 0
        if c_loot is not None and r[c_loot]:
            npc_loot[e] = r[c_loot]
        elif c_loot is None:
            npc_loot[e] = e
        if c_vtpl is not None and r[c_vtpl]:
            npc_vtpl[e] = r[c_vtpl]
    # its faction template (FactionTemplate.db2): whose reputation gives a discount at this vendor / trainer
    c_fac = ct.col("faction", "factionalliance", "faction_a", "factiontemplate")
    if c_fac is not None:
        for r in ct:
            if r[c_fac]:
                out["nftmpl"][r[c_entry]] = r[c_fac]
    # what an NPC does, from npcflag: v vendor, r repairs, i innkeeper, t trainer, b banker, a auctioneer,
    # s stable master, f flight master, q quest giver
    c_nf = ct.col("npcflags", "npcflag", "npc_flags")
    if c_nf is not None:
        bits = ((4, "v"), (16384, "r"), (128, "i"), (16, "t"), (256, "b"), (4096, "a"), (8192, "s"), (8, "f"), (2, "q"))
        for r in ct:
            f = r[c_nf] or 0
            s = "".join(ch for bit, ch in bits if f & bit)
            if s:
                out["nsvc"][r[c_entry]] = s
    # trainers: type (0 class, 1 mounts, 2 professions, 3 pets), class, the spell you must know, template
    c_flags = ct.col("npcflags", "npcflag", "npc_flags")
    c_ttype, c_tcls = ct.col("trainertype", "trainer_type"), ct.col("trainerclass", "trainer_class")
    c_tspell, c_ttpl = ct.col("trainerspell", "trainer_spell"), ct.col("trainertemplateid", "trainer_id")
    npc_ttpl = {}
    for r in ct:
        e = r[c_entry]
        is_trainer = c_flags is not None and (r[c_flags] or 0) & 16          # UNIT_NPC_FLAG_TRAINER
        if c_ttpl is not None and r[c_ttpl]:
            npc_ttpl[e] = r[c_ttpl]
            is_trainer = True
        if is_trainer:
            tr = {"t": r[c_ttype] if c_ttype is not None else None}
            if c_tcls is not None and r[c_tcls]:
                tr["cl"] = r[c_tcls]
            if c_tspell is not None and r[c_tspell]:
                tr["need"] = r[c_tspell]
            tr["s"] = {}
            out["trainer"][e] = tr

    # --- objects
    gt = T["gameobject_template"]
    g_entry, g_name, g_type, g_d1 = gt.col("entry"), gt.col("name"), gt.col("type"), gt.col("data1")
    obj_loot = {}
    for r in gt:
        out["obj"][r[g_entry]] = [r[g_name]]
        if g_type is not None and r[g_type] == 8 and gt.col("data0") is not None and r[gt.col("data0")]:
            out["gofocus"][r[g_entry]] = r[gt.col("data0")]          # a spell focus (moonwell, anvil, forge ...)
        if g_type is not None and r[g_type] == 3 and gt.col("data0") is not None and r[gt.col("data0")]:
            out["golock"][r[g_entry]] = r[gt.col("data0")]          # a chest's lock (Lock.db2: what opening it needs)
        if g_type is not None and r[g_type] == 25:
            out["gofish"][r[g_entry]] = 1                               # a fishing pool (Ivy #13: gnode "f")
        if g_type is not None and r[g_type] in (3, 25) and g_d1 is not None and r[g_d1]:   # chest / fishing hole
            obj_loot[r[g_entry]] = r[g_d1]

    # --- items
    it = T["item_template"]
    i_entry, i_name, i_q, i_req, i_sq = it.col("entry"), it.col("name"), it.col("quality"), it.col("requiredlevel", "required_level"), it.col("startquest", "start_quest")
    # the same fields as the client's 14-field rows (tools/merge.py FIELDS["item"]); icon / faction / rep stay None
    i_cols = [it.col("itemlevel", "item_level"), it.col("class"), it.col("subclass"), it.col("inventorytype", "inventory_type")]
    i_cls, i_sk, i_skr, i_race = it.col("allowableclass", "allowable_class"), it.col("requiredskill", "required_skill"), \
        it.col("requiredskillrank", "required_skill_rank"), it.col("allowablerace", "allowable_race")
    def iv(r, c):
        return r[c] if c is not None else None
    i_buy, i_sell = it.col("buyprice", "buy_price"), it.col("sellprice", "sell_price")
    for r in it:
        if i_buy is not None and (r[i_buy] or (i_sell is not None and r[i_sell])):
            out["iprice"][r[i_entry]] = [r[i_buy], iv(r, i_sell)]          # copper: buy from a vendor, sell to one
    for r in it:
        out["item"][r[i_entry]] = [r[i_name], iv(r, i_q), iv(r, i_req)] + [iv(r, c) for c in i_cols] + \
            [None, iv(r, i_cls), iv(r, i_sk), iv(r, i_skr), iv(r, i_race), None, None]
        if i_sq is not None and r[i_sq]:
            out["start"][r[i_entry]] = r[i_sq]

    # --- loot tables
    def loot_map(t):
        m = defaultdict(list)
        e, item, ch, grp, mc = t.col("entry"), t.col("item"), t.col("chanceorquestchance", "chance"), t.col("groupid"), t.col("mincountorref", "mincount")
        ref = t.col("reference")
        for r in t:
            m[r[e]].append((r[item], float(r[ch] or 0), r[grp] or 0 if grp is not None else 0,
                            (r[mc] if mc is not None else 1), (r[ref] if ref is not None else 0)))
        return m

    refs = loot_map(T["reference_loot_template"])
    # how many creatures use each reference table (directly)
    ref_users = defaultdict(set)
    cl = loot_map(T["creature_loot_template"])
    for npc, lid in npc_loot.items():
        for (_, _, _, mc, ref) in cl.get(lid, []):
            rid = -mc if mc and mc < 0 else ref
            if rid:
                ref_users[rid].add(npc)
    world_refs = {rid for rid, users in ref_users.items() if len(users) >= WORLD_DROP_USERS}

    def expand(rows, mult, depth, sink, world_level=None):
        if depth > 6:
            return
        # equal-share chances inside groups
        groups = defaultdict(lambda: [0.0, 0])
        for (_, ch, grp, mc, ref) in rows:
            if grp and ch == 0 and not (mc and mc < 0):
                groups[grp][1] += 1
            elif grp:
                groups[grp][0] += abs(ch)
        for (item, ch, grp, mc, ref) in rows:
            rid = -mc if mc and mc < 0 else ref
            c = abs(ch)
            if grp and c == 0:
                left, n = groups[grp]
                c = max(0.0, 100.0 - left) / max(1, n)
            if rid:
                if rid in world_refs and world_level is not None:
                    for (it2, *_r) in refs.get(rid, []):
                        if it2:
                            old = out["world"].get(it2)
                            out["world"][it2] = world_level if old is None else min(old, world_level)
                    continue
                expand(refs.get(rid, []), mult * (c or 100.0) / 100.0, depth + 1, sink, world_level)
            elif item:
                sink[item] = sink.get(item, 0.0) + mult * c

    def add_drops(field, src, rows, world_level=None):
        sink = {}
        expand(rows, 1.0, 0, sink, world_level)
        for item, c in sink.items():
            ch = int(round(min(100.0, c) * 100))
            if ch >= MIN_CHANCE:
                out[field].setdefault(item, []).append([src, ch])

    for npc, lid in npc_loot.items():
        if lid in cl:
            add_drops("drop", npc, cl[lid], npc_level.get(npc) or 0)
    gl = loot_map(T["gameobject_loot_template"])
    for obj, lid in obj_loot.items():
        if lid in gl:
            add_drops("odrop", obj, gl[lid])
    il = loot_map(T["item_loot_template"])
    for item, rows in il.items():
        add_drops("idrop", item, rows)
    for f in ("drop", "odrop", "idrop"):
        for item in out[f]:
            out[f][item].sort(key=lambda p: -p[1])

    # --- disenchanting: idis[item] = disenchant loot id (item_template DisenchantID),
    # dloot[id] = [[result item, chance x100 (percent), min, max], ...] (disenchant_loot_template)
    i_dis = it.col("disenchantid", "disenchant_id")
    if i_dis is not None:
        for r in it:
            if r[i_dis]:
                out["idis"][r[i_entry]] = r[i_dis]
    dt = T["disenchant_loot_template"]
    if dt.col("entry") is not None:
        d_e, d_item, d_mc, d_mx = dt.col("entry"), dt.col("item"), dt.col("mincountorref", "mincount"), dt.col("maxcount")
        counts = {}
        for r in dt:
            if r[d_item] and not (d_mc is not None and r[d_mc] is not None and r[d_mc] < 0):
                counts[(r[d_e], r[d_item])] = (r[d_mc] if d_mc is not None else 1) or 1, (r[d_mx] if d_mx is not None else 1) or 1
        for lid, rows in loot_map(dt).items():
            sink = {}
            expand(rows, 1.0, 0, sink)
            out["dloot"][lid] = sorted([[item, int(round(min(100.0, c) * 100)), *counts.get((lid, item), (1, 1))]
                                        for item, c in sink.items() if c > 0], key=lambda p: -p[1])

    # --- vendors
    def vend(t, owner_map=None):
        e, item = t.col("entry"), t.col("item")
        for r in t:
            owners = owner_map.get(r[e], []) if owner_map is not None else [r[e]]
            for npc in owners:
                lst = out["vend"].setdefault(r[item], [])
                if npc not in lst:
                    lst.append(npc)
    vend(T["npc_vendor"])
    tpl_users = defaultdict(list)
    for npc, tpl in npc_vtpl.items():
        tpl_users[tpl].append(npc)
    vend(T["npc_vendor_template"], tpl_users)

    # --- limited stock: {npc: {item: [how many the vendor has, seconds until one more comes back]}}
    def vlim(t, owner_map=None):
        e, item, mc, it = t.col("entry"), t.col("item"), t.col("maxcount"), t.col("incrtime")
        if mc is None:
            return
        for r in t:
            if not r[mc]:
                continue
            for npc in (owner_map.get(r[e], []) if owner_map is not None else [r[e]]):
                out["vlim"].setdefault(npc, {})[r[item]] = [r[mc], r[it] if it is not None else None]
    vlim(T["npc_vendor"])
    vlim(T["npc_vendor_template"], tpl_users)

    # --- what trainers teach: trainer["s"][spell] = [cost copper, needed skill, needed skill value, needed level]
    def teach(t, owner_map=None):
        e, sp, cost = t.col("entry"), t.col("spell"), t.col("spellcost")
        rs, rv, rl = t.col("reqskill"), t.col("reqskillvalue"), t.col("reqlevel")
        if e is None or sp is None:
            return
        for r in t:
            for npc in (owner_map.get(r[e], []) if owner_map is not None else [r[e]]):
                tr = out["trainer"].setdefault(npc, {"t": None, "s": {}})
                tr["s"][r[sp]] = [r[cost] if cost is not None else None, r[rs] if rs is not None else 0,
                                  r[rv] if rv is not None else 0, r[rl] if rl is not None else 0]
    teach(T["npc_trainer"])
    ttpl_users = defaultdict(list)
    for npc, tpl in npc_ttpl.items():
        ttpl_users[tpl].append(npc)
    teach(T["npc_trainer_template"], ttpl_users)
    out["trainer"] = {k: v for k, v in out["trainer"].items() if v["s"]}

    # --- the spells trainers teach (VMaNGOS spell_template): name, the spell it teaches, and the profession
    # rank it gives: {"n": name, "learn": spell, "skill": skill line, "step": 1 Apprentice .. 4 Artisan}
    st = T["spell_template"]
    s_e, s_name = st.col("entry", "id"), st.col("name", "spellname")
    s_build = st.col("build")
    if s_e is not None:
        want = {s for tr in out["trainer"].values() for s in tr["s"]}
        rows = {}
        for r in st:
            if s_build is not None and (r[s_build] or 0) > 5875:
                continue
            cur = rows.get(r[s_e])
            if cur is None or (s_build is not None and (r[s_build] or 0) >= (cur[s_build] or 0)):
                rows[r[s_e]] = r
        def info(sid):
            r = rows.get(sid)
            if r is None:
                return None
            d = {}
            if s_name is not None and r[s_name]:
                d["n"] = r[s_name]
            for k in (1, 2, 3):
                ef, tr_ = st.col("effect%d" % k), st.col("effecttriggerspell%d" % k)
                mv, bp = st.col("effectmiscvalue%d" % k), st.col("effectbasepoints%d" % k)
                if ef is None:
                    continue
                if r[ef] == 36 and tr_ is not None and r[tr_]:              # SPELL_EFFECT_LEARN_SPELL
                    d["learn"] = r[tr_]
                if r[ef] == 44 and mv is not None:                          # SPELL_EFFECT_SKILL_STEP
                    d["skill"], d["step"] = r[mv], (r[bp] or 0) + 1 if bp is not None else None
            return d
        # what a spell makes (SPELL_EFFECT_CREATE_ITEM 24): smake[spell] = item - recipes the client has no effect rows for
        for sid, r in rows.items():
            for k in (1, 2, 3):
                ef, ity = st.col("effect%d" % k), st.col("effectitemtype%d" % k)
                if ef is not None and ity is not None and r[ef] == 24 and r[ity]:
                    out["smake"][sid] = r[ity]
                    break
        for sid in want:
            d = info(sid)
            if d is None:
                continue
            if d.get("learn") and "step" not in d:
                d2 = info(d["learn"]) or {}
                if "step" in d2:
                    d["skill"], d["step"] = d2["skill"], d2["step"]
                if "n" not in d and d2.get("n"):
                    d["n"] = d2["n"]
            if d:
                out["tspell"][sid] = d

    # --- quests
    qt = T["quest_template"]
    q_e, q_t, q_lv, q_min = qt.col("entry"), qt.col("title"), qt.col("questlevel"), qt.col("minlevel")
    # reputation a quest gives: qrepb[quest] = {faction: value} (RewRepFaction1-5 / RewRepValue1-5)
    rep_cols = [(qt.col("rewrepfaction%d" % k), qt.col("rewrepvalue%d" % k)) for k in range(1, 6)]
    for r in qt:
        for fc, vc in rep_cols:
            if fc is not None and vc is not None and r[fc] and r[vc]:
                out["qrepb"].setdefault(r[q_e], {})[str(r[fc])] = r[vc]
    # reputation for a kill: krep[npc] = [[faction, value, up to standing], ...] (creature_onkill_reputation)
    kr = T["creature_onkill_reputation"]
    k_id = kr.col("creature_id", "creature_entry", "entry")
    if k_id is not None:
        for r in kr:
            for k in (1, 2):
                f, v, m = kr.col("rewonkillrepfaction%d" % k), kr.col("rewonkillrepvalue%d" % k), kr.col("maxstanding%d" % k)
                if f is not None and v is not None and r[f] and r[v]:
                    out["krep"].setdefault(r[k_id], []).append([r[f], r[v], r[m] if m is not None else None])
    rew_cols = [qt.col("rewchoiceitemid%d" % k) for k in range(1, 7)] + [qt.col("rewitemid%d" % k) for k in range(1, 5)]
    rew_cols = [c for c in rew_cols if c is not None]
    # rewards: money, full XP, choice items, fixed items. VMaNGOS has the XP itself (RewXP); its RewMoneyMaxLevel is the
    # gold patch 1.10 gives at level 60 instead (up to 10 x the XP formula's at 55+; R-11). cMaNGOS: the classic formula
    q_money, q_maxmoney, q_xp = qt.col("reworreqmoney"), qt.col("rewmoneymaxlevel"), qt.col("rewxp")
    ch_cols = [(qt.col("rewchoiceitemid%d" % k), qt.col("rewchoiceitemcount%d" % k)) for k in range(1, 7)]
    fx_cols = [(qt.col("rewitemid%d" % k), qt.col("rewitemcount%d" % k)) for k in range(1, 5)]

    q_det, q_obj, q_req = qt.col("details"), qt.col("objectives"), qt.col("requestitemstext")
    q_off, q_end = qt.col("offerrewardtext"), qt.col("endtext")
    q_ot = [qt.col("objectivetext%d" % k) for k in range(1, 5)]

    # questgiver greetings (the text above an NPC's / object's quest list): {"c234": text, "o123": text}
    gt = T["questgiver_greeting"]
    g_e, g_t, g_x = gt.col("entry"), gt.col("type"), gt.col("text")
    if g_e is not None and g_x is not None:
        for r in gt:
            if isinstance(r[g_x], str) and r[g_x].strip():
                out["qgreet"][("o" if g_t is not None and r[g_t] == 1 else "c") + str(r[g_e])] = r[g_x]

    def full_xp(qlvl, maxmoney):
        """XP at full value (no grey penalty), cMaNGOS classic Quest::XPValue."""
        if not maxmoney:
            return 0
        qlvl = qlvl or 1          # quests up to level 60 give RewMoneyMaxLevel / 0.6 (higher levels scale down)
        div = 6.0 if qlvl >= 65 else {64: 4.8, 63: 3.6, 62: 2.4, 61: 1.2}.get(qlvl, 0.6)
        return int(round(maxmoney / div))

    for r in qt:
        out["quest"][r[q_e]] = [r[q_t], r[q_lv] if q_lv is not None else None, r[q_min] if q_min is not None else None]
        money = r[q_money] if q_money is not None else 0
        maxm = r[q_maxmoney] if q_maxmoney is not None else 0
        ch = [r[a] for a, _ in ch_cols if a is not None and r[a]]
        fixed = [r[a] for a, _ in fx_cols if a is not None and r[a]]
        xp = max(0, int(r[q_xp] or 0)) if q_xp is not None else full_xp(r[q_lv] if q_lv is not None else None, maxm)
        if money > 0 or xp or ch or fixed:
            out["qrw"][r[q_e]] = [max(0, money or 0), xp, ch or None, fixed or None]
        # quest dialog: d = details (the NPC's offer), o = objectives, p = progress ("have you got them?"),
        # c = completion (the turn-in text), e = end text, ot = the objectives' own lines
        tx = {}
        for key, col in (("d", q_det), ("o", q_obj), ("p", q_req), ("c", q_off), ("e", q_end)):
            if col is not None and isinstance(r[col], str) and r[col].strip():
                tx[key] = r[col]
        ot = [r[c] if isinstance(r[c], str) else "" for c in q_ot if c is not None]
        if any(s.strip() for s in ot):
            while ot and not ot[-1].strip():
                ot.pop()
            tx["ot"] = ot
        if tx:
            out["qtext"][r[q_e]] = tx
        for c in rew_cols:
            if r[c]:
                lst = out["rew"].setdefault(r[c], [])
                if r[q_e] not in lst:
                    lst.append(r[q_e])

    def rel(t, field, kind):
        a, q = t.col("id", "entry"), t.col("quest")
        for r in t:
            w = "%s%d" % (kind, r[a])
            lst = out[field].setdefault(r[q], [])
            if w not in lst:
                lst.append(w)
    rel(T["creature_questrelation"], "qg", "c")
    rel(T["gameobject_questrelation"], "qg", "o")
    rel(T["creature_involvedrelation"], "qe", "c")
    rel(T["gameobject_involvedrelation"], "qe", "o")
    qr = T["quest_relations"]     # newer cMaNGOS: actor 0/1 creature/object, role 0 start / 1 end
    if len(qr):
        a, e, q, role = qr.col("actor"), qr.col("entry"), qr.col("quest"), qr.col("role")
        for r in qr:
            w = ("c" if r[a] == 0 else "o") + str(r[e])
            lst = out["qg" if r[role] == 0 else "qe"].setdefault(r[q], [])
            if w not in lst:
                lst.append(w)

    # --- spawns
    def spawns(t, kind, entry_t=None):
        m, x, y = t.col("map"), t.col("position_x"), t.col("position_y")
        z = t.col("position_z")
        ids = [c for c in (t.col("id"), t.col("id2"), t.col("id3"), t.col("id4"), t.col("id5")) if c is not None]
        heights = defaultdict(lambda: defaultdict(list))   # spwz: the spawn's height (which floor it stands on)
        # cMaNGOS: a spawn row with id 0 takes one of the entries listed for its guid in *_spawn_entry
        # (random mining / herb nodes, mixed mob camps) - those points belong to every listed entry
        alt = defaultdict(list)
        if entry_t is not None and entry_t.col("guid") is not None:
            for r in entry_t:
                alt[r[entry_t.col("guid")]].append(r[entry_t.col("entry")])
        g = t.col("guid")
        grouped = defaultdict(lambda: defaultdict(list))
        for r in t:
            pt = (int(round(r[x])), int(round(r[y])))
            hz = int(round(r[z])) if z is not None and isinstance(r[z], (int, float)) else None
            found = False
            for i in ids:                    # VMaNGOS: a spawn point can hold one of several creatures
                if r[i]:
                    grouped[r[i]][r[m]].append(pt)
                    if hz is not None:
                        heights[r[i]][r[m]].append(pt + (hz,))
                    found = True
            if not found and g is not None:
                for e in alt.get(r[g], ()):
                    grouped[e][r[m]].append(pt)
                    if hz is not None:
                        heights[e][r[m]].append(pt + (hz,))
        for ent, maps in grouped.items():
            res, total = [], 0
            for mp, pts in sorted(maps.items(), key=lambda kv: -len(kv[1])):
                flat = [mp]
                for (px, py) in pts:
                    if total >= SPAWN_CAP:
                        break
                    flat += [px, py]
                    total += 1
                if len(flat) > 1:
                    res.append(flat)
            if res:
                out["spw"]["%s%d" % (kind, ent)] = res
        # spwz[key] = [[map, x, y, z, x, y, z, ...], ...] - where the server puts it, height included, for things
        # with few spawns (quest givers, vendors, trainers, quest objects - often indoors, on a floor of a
        # building); a path planner matches spw's point to the nearest one and picks the navmesh floor at z
        for ent, maps in heights.items():
            if sum(len(v) for v in maps.values()) > SPAWNZ_MAX:
                continue
            res = []
            for mp, pts in sorted(maps.items()):
                flat = [mp]
                for p3 in pts:
                    flat += list(p3)
                res.append(flat)
            out["spwz"]["%s%d" % (kind, ent)] = res
    spawns(T["creature"], "c", T["creature_spawn_entry"])
    patrols(T, out)

    # --- pet stats by level (warlock demons, hunter pets): {creature: {level: [hp, mana, armor, str, agi, sta, int, spi]}}
    pl = T["pet_levelstats"]
    if pl.col("creature_entry") is not None:
        cols = [pl.col(c) for c in ("hp", "mana", "armor", "str", "agi", "sta", "inte", "spi")]
        for r in pl:
            out["petstats"].setdefault(r[pl.col("creature_entry")], {})[r[pl.col("level")]] = [r[c] if c is not None else None for c in cols]

    mob_spells(T, out["nspell"])

    # --- event-only creatures (Winter Veil, Hallow's End, Darkmoon Faire ... vendors): every spawn is in
    # game_event_creature with a positive event. nevent = {npc: [event, ...]}, gevent = {event: description}
    ge, gec, cr = T["game_event"], T["game_event_creature"], T["creature"]
    if ge.col("entry") is not None:
        for r in ge:
            if r[ge.col("description")]:
                out["gevent"][r[ge.col("entry")]] = r[ge.col("description")]
    if gec.col("guid") is not None and cr.col("guid") is not None:
        ev = defaultdict(set)
        for r in gec:
            ev[r[gec.col("guid")]].add(r[gec.col("event")])
        by_npc = defaultdict(list)
        for r in cr:
            by_npc[r[cr.col("id")]].append(r[cr.col("guid")])
        for npc, guids in by_npc.items():
            evs = [ev.get(g) for g in guids]
            if guids and all(e and all(x > 0 for x in e) for e in evs):
                out["nevent"][npc] = sorted(set().union(*evs))
    spawns(T["gameobject"], "o", T["gameobject_spawn_entry"])
    return out


def main():
    src, dst = sys.argv[1], sys.argv[2]
    dumps = find_dumps(src)
    if not dumps:
        sys.exit("no .sql dumps found in " + src)
    tables = read_tables(dumps, TABLES)
    print("tables:", {k: len(v["rows"]) for k, v in tables.items()})
    out = build(tables)
    print("built:", {k: len(v) for k, v in out.items()})
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"), ensure_ascii=False, sort_keys=True)


if __name__ == "__main__":
    main()
