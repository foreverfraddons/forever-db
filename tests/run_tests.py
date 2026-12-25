"""End-to-end check of the pipeline on the tiny sample dump + sample recording."""
import datetime, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(*a):
    if a and a[0] == "tools/build.py" and "--kovarel" not in a:
        a = a + ("--kovarel", "")        # tests never read the repo's kovarel/kovarel.json
    subprocess.run([sys.executable, *a], check=True, cwd=ROOT)


def comb_checks(tmp, check):
    """tools/comb.py on hand-made DBCollector data: junk removed, unusual entries held until a 2nd player sends them"""
    d = os.path.join(tmp, "comb")
    inc, out = os.path.join(d, "incoming"), os.path.join(d, "combed")
    os.makedirs(inc)
    db = {"meta": {"hash": "x"}, "nyi": {"i9999": 1}, "umap": {"1411": ["Durotar", 0, 3, 0]},
          "npc": {"100": ["Bristleback", None, 9, 10, 0], "200": ["Old Vendor", None, 20, 20, 0]},
          "item": {"5523": ["Clam", 1, 0, 10], "8000": ["Doomblade", 4, 60, 70], "10940": ["Strange Dust", 1, 0, 10]},
          "obj": {"300": ["Chest"]}, "quest": {"50": ["Real Title", 5, 1]}, "iprice": {"5523": [100, 25]}, "drop": {}}
    json.dump(db, open(os.path.join(d, "db.json"), "w"))
    a = {"v": 1, "id": "aaaa", "epoch": 1,
         "npc": {"100": ["Bristleback", 9, 10, 0, 7], "101": ["WTS gold cheap www.gold4u.com", 5, 5, 0, 7],
                 "102": ["Odd Crab", 5, 99, 0, 7], "200": ["Fake Vendor Name", 20, 20, 0, 7], "103": ["Test Dummy", 1, 1, 0, 7]},
         "loot": {"c:100": {"n": 4, "i": {"5523": 2, "9999": 1, "8000": 1}}, "c:101": {"n": 2, "i": {"5523": 900}}},
         "gold": {"100": {"n": 2, "c": 90000000}},
         "vend": {"200": {"t": 5, "5523": [120, 1], "7777": [-5, 1]}},
         "sp": {"c:100": {"1411": [100, 200, 5000, 10], "99999": [1, 1]}},
         "qst": {"50": {"n": "Real Title", "lv": 5, "g": ["c:100", "<b>"]}},
         "svc": {"200": "vr<"}, "obj": {"301": ["Bristleback"]}, "bogus": {"1": 2},
         "de": {"5523": {"n": 2, "i": {"10940": 2, "9999": 1}, "q": {"10940": 3, "9999": 1}}}}
    a["sp"].update({"o:%d" % (500 + i): {"1411": [i, i]} for i in range(60)})     # plenty of good data too
    a["nav"] = {"by": "EverArrow", "walls": {"0": {"w1": {"n": [1, 2, 3, 4], "t": 5}}}, "trail": {"0": {"1": 1}},
                "ftime": {"23>40": {"s": 417, "at": 1}, "1>2": {"s": 2}}, "zcross": {"0": {"10-40": [-10865, 634]}},
                "floors": {"0": {"1519": {"name": "Stormwind", "t": 5, "f": {"2": {"name": "Walls"}}}}},
                "links": {"0": {"l1": {"a": 1519, "lo": 1, "hi": 2, "n": [1, 2, 3, 4], "t": 5}}},
                "resp": {"c100": {"s": 900, "n": 3, "t": 5}, "c101": {"s": 60, "n": 1}, "c102": {"s": 2, "n": 1}}}
    a["nav"]["walls"]["0"]["w2"] = {"n": [5, 6, 7, 8], "t": 5, "f": "1519:2"}
    a["nav"]["froute"] = {"2770:85:1": {"i": 0, "n": [10, 20.26, 0, 30, 40, 1, 50, 60, 0], "t": 9},
                          "765+2770:85:1": {"del": True, "t": 8}, "x": {"i": 0, "n": [1, 2, 0, 3, 4, 0], "t": 9},
                          "1:2:3": {"i": 0, "n": [1, 2, 0, 3, 4, 1], "t": 9}, "1:2:4": {"i": 0, "n": [1, 2, 0, 3, 4], "t": 9},
                          "1:2:5": {"i": 0, "n": [1, 99999, 0, 3, 4, 0], "t": 9}}
    b = {"v": 1, "id": "bbbb", "npc": {"200": ["Fake Vendor Name", 20, 20, 0, 7]}}
    bad = {"npc": {str(1000 + i): ["http://spam%d.com" % i, 1, 1, 0, 0] for i in range(12)}}
    for n, v in (("dbc-aaaa-e1", a), ("dbc-bbbb-e1", b), ("dbc-aaaa-e1-relay-evil", bad)):
        json.dump(v, open(os.path.join(inc, n + ".DBCollectorData.json"), "w"))
    json.dump({"combtrust": []}, open(os.path.join(d, "fixes.json"), "w"))

    def comb():
        run("tools/comb.py", "--incoming", inc, "--db", os.path.join(d, "db.json"), "--fixes", os.path.join(d, "fixes.json"),
            "--out", out, "--report", os.path.join(d, "COMB.md"), "--json", os.path.join(d, "comb.json"))
        return json.load(open(os.path.join(out, "dbc-aaaa-e1.DBCollectorData.json")))
    c = comb()
    r = json.load(open(os.path.join(d, "comb.json")))
    check("comb: spam / test names and impossible levels removed", "101" not in c["npc"] and "102" not in c["npc"]
          and "103" not in c["npc"] and c["npc"]["100"][0] == "Bristleback")
    check("comb: never-in-game item and impossible counts removed", "9999" not in c["loot"]["c:100"]["i"]
          and c["loot"]["c:101"]["i"] == {} and not c.get("gold"))
    check("comb: high item level from a low creature held", "8000" not in c["loot"]["c:100"]["i"]
          and c["loot"]["c:100"]["i"]["5523"] == 2)
    check("comb: bad vendor row, spots off the map, bad givers, bad letters, unknown tables",
          c["vend"]["200"].get("5523") == [120, 1] and "7777" not in c["vend"]["200"] and c["sp"]["c:100"] == {"1411": [100, 200]} and len(c["sp"]) == 61
          and c["qst"]["50"]["g"] == ["c:100"] and c["svc"]["200"] == "vr" and "bogus" not in c)
    check("comb: object named like a creature held", "301" not in c.get("obj", {}))
    check("comb: EverArrow's nav lifted; a stranger's walls held, crossings and plausible flight times kept, bad times removed",
          "walls" not in c and "nav" not in c and "trail" not in c and c["zcross"] == {"0": {"10-40": [-10865, 634]}}
          and "1>2" not in c.get("ftime", {}))
    check("comb: a stranger's new flight time waits for a second player", "23>40" not in c.get("ftime", {}))
    check("comb: EverArrow's floors / links only from the user's accounts; respawns from 3 timings kept, 1 timing held, impossible removed",
          "floors" not in c and "links" not in c and "froute" not in c and "c100" in c.get("resp", {}) and "c101" not in c.get("resp", {})
          and "c102" not in c.get("resp", {}))
    check("comb: disenchanting checked like loot, amounts kept for what passed",
          c["de"]["5523"]["i"] == {"10940": 2} and c["de"]["5523"]["q"] == {"10940": 3})
    # (audit 2026-12-13) renames only from the owner's own recordings: two German clients made Silk Cloth "Seidenstoff"
    check("comb: a rename by 2 other players is still held (another language's client)", "200" not in c["npc"])
    check("comb: a sender sending mostly junk is blocked whole", "relay-evil" in r["blocked"]
          and not os.path.exists(os.path.join(out, "dbc-aaaa-e1-relay-evil.DBCollectorData.json")))
    os.remove(os.path.join(inc, "dbc-bbbb-e1.DBCollectorData.json"))
    check("comb: a rename by one player waits", "200" not in comb()["npc"])
    json.dump({"combtrust": ["aaaa"]}, open(os.path.join(d, "fixes.json"), "w"))
    c = comb()
    check("comb: the user's own walls (with their floor), floors, links and flight times go in",
          c.get("walls", {}).get("0", {}).get("w1") == {"n": [1, 2, 3, 4], "t": 5} and c["walls"]["0"]["w2"]["f"] == "1519:2"
          and c["floors"]["0"]["1519"]["name"] == "Stormwind" and c["links"]["0"]["l1"]["hi"] == 2
          and c["ftime"]["23>40"]["s"] == 417 and "c101" in c["resp"])
    # the build keeps the wall's floor, the floors and the links
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build as _bb
    agg = _bb.merge_recordings([("dbc-aaaa-e1", "DBCollectorData", c)])
    x = _bb.merge_extra([("dbc-aaaa-e1", "DBCollectorData", c)], agg)
    db = {"zbord": {}, "npc": {}, "spw": {}, "spm": {}}
    try:
        _bb.apply_extra(db, x)
    except Exception as e:                       # (apply_extra needs more of a real database; only the parts below count)
        print("  apply_extra:", type(e).__name__, e)
    check("build: walls keep their floor, floors and links are shipped, EverArrow's respawns in resp",
          db.get("walls", {}).get("0", {}).get("w2", {}).get("f") == "1519:2" and db.get("floors", {}).get("0", {}).get("1519", {}).get("name") == "Stormwind"
          and db.get("links", {}).get("0", {}).get("l1", {}).get("lo") == 1 and db.get("resp", {}).get("c100") == 300)
    check("build: farming loops set by hand (froute) from the user's accounts ship, a removed one as removed, broken ones not",
          db.get("froute") == {"2770:85:1": {"i": 0, "n": [10.0, 20.3, 0, 30.0, 40.0, 1, 50.0, 60.0, 0], "t": 9},
                               "765+2770:85:1": {"del": True, "t": 8}})
    agg2 = dict(c, froute={"2770:85:1": {"i": 0, "n": [1, 1, 0, 2, 2, 0], "t": 3}})
    x2 = _bb.merge_extra([("dbc-aaaa-e1", "DBCollectorData", c), ("dbc-aaaa-e2", "DBCollectorData", agg2)], agg)
    check("build: the newest hand-set loop wins, whatever order the recordings come in", x2["froute"]["2770:85:1"]["t"] == 9)
    check("comb: trusted sender's held entries pass, junk still removed", c["npc"].get("200") and "8000" in c["loot"]["c:100"]["i"]
          and "101" not in c["npc"])
    check("comb: report written", "Weekly checkup" in open(os.path.join(d, "COMB.md")).read())


def main():
    tmp = tempfile.mkdtemp()
    dump, col, out = os.path.join(tmp, "dump"), os.path.join(tmp, "collected"), os.path.join(tmp, "addon")
    os.makedirs(dump); os.makedirs(col); os.makedirs(out)
    shutil.copy(os.path.join(HERE, "mini.sql"), dump)
    shutil.copy(os.path.join(HERE, "rec1.lua"), col)
    shutil.copy(os.path.join(HERE, "rec2.lua"), col)
    with open(os.path.join(out, "Test_DB.toc"), "w") as f:
        f.write("## Interface: 16001\n## Version: 0\n\nold.lua\n")
    run("tools/import_base.py", dump, os.path.join(tmp, "base.json"))
    run("tools/build.py", "--base", os.path.join(tmp, "base.json"), "--collected", col, "--out", os.path.join(tmp, "forever.json"),
        "--droptables", os.path.join(HERE, "fixtures", "droptables.json"))
    spec = json.load(open(os.path.join(ROOT, "slices", "forever.json")))
    spec["toc"] = "Test_DB.toc"
    sp = os.path.join(tmp, "spec.json"); json.dump(spec, open(sp, "w"))
    run("tools/slice.py", sp, os.path.join(tmp, "forever.json"), out)
    db = json.load(open(os.path.join(tmp, "forever.json")))
    ok = True

    def check(name, cond):
        nonlocal ok
        print(("ok   " if cond else "FAIL ") + name)
        ok = ok and cond
    check("forever rate replaces base after 20 loots", [100, 2000] in db["drop"]["5523"])
    check("forever-only creature drop added", [777, 7500] in db["drop"]["5523"])
    check("group equal share", db["drop"]["7000"] == [[101, 2500]])
    check("reference chance multiplied", db["drop"]["8001"] == [[101, 500]])
    check("vendor template", 200 in db["vend"]["5523"])
    check("recorded quest reward", 50001 in db["rew"]["5523"])
    # Questicus' Record.lua tables
    check("recorded money per kill", db["gold"]["5523"][3] >= 4)
    check("recorded skinning", any(p[0] == 5523 for p in db["skin"].get("4232", [])))
    check("fishing by zone", db["fish"]["1429"] == [[6303, 10000]])
    check("flight costs", db["fcost"]["352"]["nodes"]["Sentinel Hill"][0] == 80)
    check("quest details + offered-by giver", db["qinfo"]["50001"]["xb"] == 420 and "c888" in db["qg"]["50001"])
    check("game rewards replace the base ones", db["qrw"]["50001"][0] == 0 and db["qrw"]["50001"][1] == 420
          and db["qrw"]["50001"][3] == [2318] and db["quest"]["50001"][1] == 4)
    check("class training costs per ability", db["train"]["HUNTER"]["Serpent Sting (Rank 2)"] == [200, 10]
          and db["train"]["HUNTER"]["Arcane Shot"] == [100, 6])
    check("vendors: prices, limits, costs, requirements", db["vendx"]["5523"]["200"]["p"] == 450
          and db["vendx"]["5523"]["200"]["r"] == ["Requires Level 5"] and db["vendx"]["5523"]["9999"]["c"] == [[20558, 20]]
          and 5523 in db["vend"]["9999"])
    check("objects that appear on a kill have no respawn time", db["osummon"].get("o4444") == 1)
    check("respawn between 'not back after' and 'back by'", db["resp"].get("c5555") == 150)
    # auction house history (tools/economy.py): per rule set, every scan archived with its time, junk out
    eco = os.path.join(tmp, "eco")
    os.makedirs(os.path.join(eco, "rec"), exist_ok=True)
    import time as _time
    t0 = int(_time.time()) // 86400 * 86400 - 86400 + 43200      # yesterday noon UTC
    row = lambda i, lo, med: "%s:%d:%d:20:4:%d:%d:%d:%d:%d:0:1:3:0.1.1.2" % (i, lo, med, med, med * 2, lo, med, lo // 2)
    with open(os.path.join(eco, "rec", "dbc-abc123def456-e3.lua"), "w") as f:
        f.write('DBCollectorData = { ["id"] = "abc123def456", ["epoch"] = 3, ["ah"] = {'
                ' ["RP-PvP|Forever|6936|Neutral"] = { ["rules"] = { ["ruleset"] = "RP-PvP", ["realmId"] = 6936 }, ["scans"] = {'
                ' [%d] = { ["by"] = "DBCollector", ["v"] = 2, ["rows"] = "%s,%s" },'
                ' [%d] = { ["v"] = 2, ["rows"] = "%s" } } },'
                ' ["Normal+S0|Forever|6933|Neutral"] = { ["rules"] = { ["ruleset"] = "Normal+S0" }, ["scans"] = { [%d] = { ["rows"] = "%s" } } },'
                ' ["Normal|Forever|6933|Horde"] = { ["rules"] = { ["ruleset"] = "PvP" }, ["scans"] = { [%d] = { ["rows"] = "2589:5:5:1:1" } } },'
                ' ["Forever|Horde"] = { ["days"] = { [%d] = { ["t"] = %d, ["rows"] = "2589:300:310:5:2" } } } },'
                ' ["ahsold"] = { ["RP-PvP|Forever|6936"] = { ["s1"] = { ["t"] = %d, ["k"] = "seller", ["name"] = "x", ["c"] = 10, ["p"] = 300 } } } }'
                % (t0, row(2589, 100, 120), row("15210.1017", 5000, 9000), t0 - 4 * 3600, row(2589, 90, 125),
                   t0, row(2589, 1000, 1200), t0, t0 // 86400, t0, t0))
    run("tools/economy.py", "--recordings", os.path.join(eco, "rec"), "--store", os.path.join(eco, "store"))
    idx = json.load(open(os.path.join(eco, "store", "economy", "index.json")))
    check("economy: houses per rule set, never mixed (RP-PvP, Normal, pre-ruleset scans apart)",
          set(idx["houses"]) == {"RP-PvP|Forever|6936|Neutral", "Normal|Forever|6933|Neutral", "?|Forever|?|Horde"})
    check("economy: a house that doesn't match its recorded rules is dropped", "Normal|Forever|6933|Horde" not in idx["houses"])
    import gzip as _gz
    hist = json.loads(_gz.decompress(open(os.path.join(eco, "store", "economy", "history-RP-PvP_Forever_6936_Neutral.json.gz"), "rb").read()))
    day = datetime.datetime.fromtimestamp(t0, datetime.timezone.utc).strftime("%Y-%m-%d")
    check("economy: daily history = min / median ... over the day's scans, with scan times",
          hist["2589"][day][0] == 90 and hist["2589"][day][12] == 2 and hist["2589"][day][13] == t0 - 4 * 3600 and "15210.1017" in hist)
    raw = _gz.decompress(open(os.path.join(eco, "store", "economy-" + day[:7], "ah-%s.jsonl.gz" % day), "rb").read()).decode()
    check("economy: every scan archived raw with its time and sender", raw.count('"type":"scan"') == 4 and '"t":%d' % t0 in raw and "abc123def456" in raw)
    run("tools/economy.py", "--recordings", os.path.join(eco, "rec"), "--store", os.path.join(eco, "store"))
    raw2 = _gz.decompress(open(os.path.join(eco, "store", "economy-" + day[:7], "ah-%s.jsonl.gz" % day), "rb").read()).decode()
    check("economy: a second run adds nothing twice", raw2.count('"type":"scan"') == 4)
    ing = json.loads(_gz.decompress(open(os.path.join(eco, "store", "economy", "ingame.json.gz"), "rb").read()))
    check("economy: ingame ahprice / ahhouse / ahsales", ing["ahprice"]["RP-PvP|Forever|6936|Neutral"]["2589"][2] == 90
          and ing["ahhouse"]["RP-PvP|Forever|6936|Neutral"]["ruleset"] == "RP-PvP" and "RP-PvP|Forever|6936" in ing["ahsales"])
    # auction house tables never go into incoming/ (git)
    kept_dir = os.path.join(tmp, "eco-incoming")
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build as _b
    _b.keep_recordings([(os.path.join(eco, "rec", "dbc-abc123def456-e3.lua"), "DBCollectorData", {"id": "x", "ah": {"a": 1}, "ahsold": {}, "loot": {}})], kept_dir)
    kj2 = json.load(open(os.path.join(kept_dir, "dbc-abc123def456-e3.DBCollectorData.json")))
    check("economy: auction house tables are not kept in incoming/", "ah" not in kj2 and "ahsold" not in kj2 and "loot" in kj2)
    # Kovarel's reputation reference (used with permission): parsed from saved pages, fills gaps only
    kv = os.path.join(tmp, "kovarel.json")
    run("tools/import_kovarel.py", kv, "--files", os.path.join(HERE, "fixtures", "kovarel"))
    kj = json.load(open(kv))
    f = kj["factions"]["2799"]
    check("kovarel: rewards, quartermaster, side, quests parsed",
          f["rewards"] == [[4, 272055, 263569], [5, 271908, 263569]] and f["qm"] == [263569] and f["side"] == "a"
          and f["quests"] == [[98895, 150]])
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build as B
    kdb = {"vend": {271908: [11111]}, "qrep": {98895: {"2799": 75}}, "npc": {}, "rfaci": {"2799": [None, 0]}}
    B.kovarel_fill(kdb, kj)
    B.kovarel_after(kdb)
    check("kovarel: fills vend / repitem / repnpc / side, never replaces qrep",
          263569 in kdb["vend"][272055] and kdb["vend"][271908] == [11111, 263569] and kdb["qrep"][98895]["2799"] == 75
          and 272055 in kdb["repitem"]["2799"]["4"] and kdb["repnpc"]["2799"]["q"] == [263569]
          and kdb["rfaci"]["2799"][0] == "a" and kdb["kovrep"]["2799"]["5"] == [271908])
    check("spwz: spawn heights for things with few spawns (x, y, z per point)",
          any(g[0] == 1 and g[1:4] == [100, 201, 0] for g in db.get("spwz", {}).get("o300", [])))
    check("cMaNGOS random node spawn (id 0 + gameobject_spawn_entry) given to every listed object",
          any(500 in g[1::2] for g in db["spw"].get("o300", [])) and any(500 in g[1::2] for g in db["spw"].get("o301", [])))
    # what mobs cast (nspell): cMaNGOS spell lists + EventAI, VMaNGOS creature_spells + AI events / scripts
    sys.path.insert(0, os.path.join(HERE, "..", "tools"))
    import import_base
    from sqldump import Table
    # patrol routes (wpath): there and back folded to one way, a round kept as a round, short / instance / many-spawn ones left out
    there = [(k * 20, 3 * (k % 2), 5) for k in range(11)]
    ends = there + there[-2:0:-1]
    lp, r = import_base.patrol_route(ends)
    check("wpath: there and back -> one way, both ends kept", lp == 0 and {r[0][0], r[-1][0]} == {0, 200} and len(r) == 2)
    lp, r = import_base.patrol_route(ends[7:] + ends[:7])
    check("wpath: ... also when the list starts in the middle", lp == 0 and {r[0][0], r[-1][0]} == {0, 200})
    lp, r = import_base.patrol_route([(0, 0, 0), (100, 0, 0), (100, 100, 0), (0, 100, 0)])
    check("wpath: a round stays a round", lp == 1 and len(r) == 4)
    line = [(k * 35, 0, 5) for k in range(12)]
    ring = line + line[-2:0:-1]
    got = [import_base.patrol_route(ring[k:] + ring[:k]) for k in range(len(ring))]
    check("review: both ends of a there-and-back route are kept wherever the list starts (points 35 yd apart)",
          all(lo == 0 and {q[0][0], q[-1][0]} == {0, 385} for lo, q in got))
    check("wpath: too short to be a route", import_base.patrol_route([(0, 0, 0), (50, 0, 0)]) is None)
    none = Table({"cols": [], "rows": []})
    pt = {"dbscripts_on_creature_movement": none, "creature": Table({"cols": ["guid", "id", "map", "movementtype"], "rows": [(1, 7, 1, 2), (2, 8, 1, 2), (3, 9, 33, 2), (4, 7, 1, 0)]
                             + [(10 + k, 6, 1, 2) for k in range(4)]}),
          "creature_movement": Table({"cols": ["id", "point", "positionx", "positiony", "positionz"],
                                      "rows": [(g, n, x, 0, 1) for g in (1, 3, 10, 11, 12, 13) for n, x in ((2, 200), (1, 0))]}),
          "creature_movement_template": Table({"cols": ["entry", "pathid", "point", "positionx", "positiony", "positionz"],
                                               "rows": [(8, 0, 1, 0, 0, 1), (8, 0, 2, 150.4, 0, 1), (8, 1, 1, 9, 9, 9)]})}
    po = {"wpath": {}}
    import_base.patrols(pt, po)
    check("wpath: per spawn, else per creature; open world, few spawns only",
          po["wpath"] == {"c7": [[1, 0, 0, 0, 1, 200, 0, 1]], "c8": [[1, 0, 0, 0, 1, 150, 0, 1]]})
    def walk(script):
        t = dict(pt, creature=Table({"cols": ["guid", "id", "map", "movementtype"], "rows": [(1, 7, 1, 2)]}),
                 creature_movement=Table({"cols": ["id", "point", "positionx", "positiony", "positionz", "scriptid"],
                                          "rows": [(1, 1, 0, 0, 1, 0), (1, 2, 200, 0, 1, 55)]}),
                 dbscripts_on_creature_movement=Table({"cols": ["id", "delay", "command", "datalong", "datalong3"], "rows": script}))
        o7 = {"wpath": {}}
        import_base.patrols(t, o7)
        return len(o7["wpath"])
    check("review: a walk that ends in wandering for good isn't a patrol; a timed wander or one that walks on is",
          [walk([(55, 0, 20, 1, 0)]), walk([(55, 0, 20, 1, 30)]), walk([(55, 0, 20, 1, 0), (55, 9, 20, 2, 0)]), walk([(55, 0, 1, 1, 0)])]
          == [0, 1, 1, 1])
    pt["creature_movement"] = Table({"cols": ["id", "point", "position_x", "position_y", "position_z"], "rows": []})
    po = {"wpath": {}}
    import_base.patrols(pt, po)
    check("wpath: another database's layout isn't read", po["wpath"] == {})
    import build as B0
    gone = {"npc": {5: ["Dropped One"], 6: ["Kept One"]}, "wpath": {"c5": [[1, 0, 0, 0, 1, 200, 0, 1]], "c6": [[1, 0, 0, 0, 1, 200, 0, 1]]},
            "spwz": {"c5": [[1, 0, 0, 1]], "c6": [[1, 0, 0, 1]]}}
    B0.drop_test_npcs(gone, set(), {5})
    check("wpath: a creature taken out of the database takes its route and spawn heights along",
          list(gone["npc"]) == [6] and list(gone["wpath"]) == ["c6"] and list(gone["spwz"]) == ["c6"])

    def tbl(cols, rows):
        return Table({"cols": cols, "rows": rows})
    cm = {"creature_template": tbl(["entry", "SpellList"], [[10, 7], [11, 0]]),
          "creature_spell_list": tbl(["Id", "Position", "SpellId", "RepeatMin", "RepeatMax"], [[7, 0, 9672, 3500, 4800]]),
          "creature_spells": tbl([], []), "creature_ai_events": tbl([], []),
          "creature_ai_scripts": tbl(["id", "creature_id", "event_type", "event_param3", "event_param4",
                                      "action1_type", "action1_param1", "action2_type", "action2_param1", "action3_type", "action3_param1"],
                                     [[1, 10, 6, 0, 0, 11, 9144, 0, 0, 0, 0], [2, 11, 2, 0, 0, 25, 0, 0, 0, 0, 0],
                                      [3, 10, 0, 11000, 21000, 11, 9672, 0, 0, 0, 0], [4, 11, 13, 8000, 9000, 11, 15610, 1, 5, 0, 0]])}
    o1 = {}
    import_base.mob_spells(cm, o1)
    vm = {"creature_template": tbl(["entry", "spell_list_id"], [[20, 300]]),
          "creature_spell_list": tbl([], []),
          "creature_spells": tbl(["entry"] + [c % n for n in range(1, 9) for c in ("spellId_%d", "delayRepeatMin_%d", "delayRepeatMax_%d")],
                                 [[300, 20743, 20, 20] + [0] * 21]),
          "creature_ai_events": tbl(["id", "creature_id", "event_type", "event_param3", "event_param4", "action1_script", "action2_script", "action3_script"],
                                    [[5, 20, 2, 15000, 20000, 55, 0, 0], [6, 20, 4, 0, 0, 56, 0, 0]]),
          "creature_ai_scripts": tbl(["id", "command", "datalong"], [[55, 15, 8362], [56, 0, 0], [56, 15, 0]])}
    o2 = {}
    import_base.mob_spells(vm, o2)
    check("nspell: cMaNGOS spell list + EventAI casts with when / repeat (fight 4-21 s, on death, interrupt), no-cast events skipped",
          o1.get(10) == {9672: ["c", 4, 21], 9144: ["d", 0, 0]} and o1.get(11) == {15610: ["i", 8, 9]})
    check("nspell: VMaNGOS creature_spells + AI events -> scripts (command 15)",
          o2.get(20) == {20743: ["c", 20, 20], 8362: ["h", 15, 20]})
    check("nspell: in the base json from the dump", isinstance(json.load(open(os.path.join(tmp, "base.json"))).get("nspell"), dict))
    # dungeon runs (DBCollector v6 drun / kxp) -> dstat / kxp
    import build as _b
    def mkrun(t0, act, xp, cp, b, lv=20, it=None):
        return {"m": 43, "n": "Wailing Caverns", "d": 1, "t0": t0, "act": act, "xp": xp, "cp": cp, "k": 60, "lv0": lv,
                "g": 5, "b": b, "it": it or {}, "last": max(b, key=b.get) if b else None}
    full = {"585": 600, "586": 1200, "588": 2400}
    rr = [("a.lua", "DBCollectorData", {"id": "aaa", "drun": {"1-43": mkrun(1, 3000, 9000, 2000, full, it={"6446": 1}),
                                                               "2-43": mkrun(2, 1200, 3000, 500, {"585": 600})},
                                         "kxp": {"3840": {"20:1": {"n": 2, "s": 240, "r": 40}, "20:5": {"n": 5, "s": 500}}}}),
          ("b.lua", "DBCollectorData", {"id": "bbb", "drun": {"9-43": mkrun(9, 3600, 12000, 3000, full, lv=21)}}),
          ("b2.lua", "DBCollectorData", {"id": "bbb", "drun": {"9-43": mkrun(9, 3600, 12000, 3000, full, lv=21)}})]
    ddb = {"iprice": {"6446": [3000, 750]}}
    _b.dungeon_tables(ddb, rr)
    ds = ddb["dstat"].get("43") or {}
    check("dstat: runs per dungeon (same run of one collector counted once), cleared = all bosses seen, clear time, medians",
          ds.get("runs") == 3 and ds.get("clr") == 2 and ds.get("most") == 3 and ds.get("t") == 40 and ds.get("xp") == 9000
          and ds.get("boss", {}).get("588") == [2, 40] and ds.get("last") == "588" and ds.get("vv") == 0 and 20 in ds.get("bylv", {}))
    check("kxp: solo kills win (rested bonus taken out)", ddb["kxp"].get(3840) == {20: 100})
    import comb as _c
    cb = _c.Comb.__new__(_c.Comb)
    cb.note = lambda *a, **k: None
    cr = cb.t_drun({"1-43": {"m": 43, "t0": 1, "act": 3000, "xp": 9000, "it": {"6446": 1, "x": 2}, "b": {"585": 600, "bad": 1}},
                    "2-43": {"m": 43, "t0": 2, "act": 10}, "3-43": {"m": 43, "t0": 3, "act": 600, "xp": -5}}, "s", {})
    ck = cb.t_kxp({"3840": {"20:1": {"n": 2, "s": 240, "r": 40}, "20:99": {"n": 1, "s": 5}}, "abc": {}}, "s", {})
    check("comb: drun keeps sane runs (bad items / bosses dropped), removes impossible ones; kxp bounded",
          list(cr) == ["1-43"] and cr["1-43"]["it"] == {"6446": 1} and cr["1-43"]["b"] == {"585": 600} and ck == {"3840": {"20:1": {"n": 2, "s": 240, "r": 40}}})
    # breadcrumbs are never prerequisites; fixes classes / qeDrop / ind
    bdb = {"qx": {33: [1, None, [5261], None, None, None, None] + [None] * 12 + [[5261]], 5261: [1, None, None, None, None, 33],
                  40: [1, None, [39, 5261]], 39: [1, None, None, None, None, 41]},
           "qe": {3505: ["o151286", "c247449"]}}
    nb = _b.drop_breadcrumb_prereqs(bdb)
    fxp = os.path.join(tmp, "fx-test.json")
    json.dump({"classes": {"91858": 2}, "qeDrop": {"3505": ["o151286"]}, "ind": {"c12876": [719]}}, open(fxp, "w"))
    bdb["qx"][91858] = [8589934770, 0]
    _b.apply_fixes(bdb, fxp)
    check("breadcrumbs out of prerequisites (own breadcrumb list or breadcrumbFor), others kept; fixes classes / qeDrop / ind",
          nb == 1 and bdb["qx"][33][2] is None and bdb["qx"][40][2] == [39, 5261] and bdb["qx"][91858][1] == 2
          and bdb["qe"][3505] == ["c247449"] and bdb["ind"]["c12876"] == [719])
    # mailboxes: height + in-game map; Undercity (under Tirisfal's ruins) only when the mailbox is underground
    import build as _b
    mdb = {"obj": {"177044": ["Mailbox"]}, "spwz": {"o177044": [[0, 1633, 219, -43]]},
           "umaa": {"1": [1420, 0, 85, 0, 0, 1, 1, 825.0, -1485.42, -1e6, 3837.5, 3033.33, 1e6],
                    "2": [1458, 0, 1497, 0, 0, 1, 1, 1237.84, -86.18, -1e6, 1877.95, 873.19, 1e6]},
           "spf": {"Mailboxes": {"1": {"id": 1, "map": 0, "x": 1633.02, "y": 219.28}, "2": {"id": 2, "map": 0, "x": 1600, "y": 240}}}}
    _b.mailbox_places(mdb)
    m1, m2 = mdb["spf"]["Mailboxes"]["1"], mdb["spf"]["Mailboxes"]["2"]
    check("mailboxes: Undercity's (z -43) goes on the Undercity map, a point in the ruins above (no height) on Tirisfal",
          m1.get("z") == -43 and m1.get("ui") == 1458 and abs(m1["ux"] - 68.2) < 0.2 and abs(m1["uy"] - 38.3) < 0.2 and m2.get("ui") == 1420)
    sp6 = [g for g in db["spw"].get("c6", []) if g[0] == 0]
    check("new spawn points merged, near ones once", sp6 and sum(1 for g in sp6 for k in range(1, len(g) - 1, 2) if abs(g[k] - 10000) < 30) == 1)
    check("hand-set route paths kept", db["fpath"].get("complete:5", {}).get("n") == [1, 2, 3, 4, 5, 6])
    check("findings relayed from another player wait for the comb", db["resp"].get("c7777") is None)
    # other players' data: kept in incoming/, combed, then used (tools/comb.py)
    inc, cmb = os.path.join(tmp, "incoming"), os.path.join(tmp, "combed")
    run("tools/build.py", "--base", os.path.join(tmp, "base.json"), "--collected", col, "--out", os.path.join(tmp, "f2.json"),
        "--incoming", inc, "--droptables", os.path.join(HERE, "fixtures", "droptables.json"))
    check("relayed sender kept in incoming/, not used yet", any("-relay-" in f for f in os.listdir(inc))
          and json.load(open(os.path.join(tmp, "f2.json")))["meta"]["waitingForComb"] >= 1)
    run("tools/comb.py", "--incoming", inc, "--db", os.path.join(tmp, "f2.json"), "--fixes", os.path.join(tmp, "nofixes.json"),
        "--out", cmb, "--report", os.path.join(tmp, "COMB.md"), "--json", os.path.join(tmp, "comb.json"))
    run("tools/build.py", "--base", os.path.join(tmp, "base.json"), "--collected", col, "--out", os.path.join(tmp, "f3.json"),
        "--incoming", inc, "--combed", cmb, "--droptables", os.path.join(HERE, "fixtures", "droptables.json"))
    check("findings relayed from another player used once combed", json.load(open(os.path.join(tmp, "f3.json")))["resp"].get("c7777") == 300)
    comb_checks(tmp, check)
    check("zone border crossings: near points merged, removed ones gone", db["zcross"]["1"]["14-17"] == [305, -3768])
    check("walls drawn by hand kept, removed ones gone", db["walls"].get("1", {}).get("wa", {}).get("n") == [0, 0, 50, 50] and "wb" not in db["walls"].get("1", {}))
    check("zone outline redrawn by hand", db["zbord"].get("9001", {}).get("w") == [[0, 0, 100, 0, 100, 100]] and db["zbordEd"].get("1"))
    check("respawn times measured in game", db["resp"]["c5523"] == 300 and db["resp"]["o1731"] == 250)
    check("game XP at a grey-ish level worked back to full", db["qrw"]["50002"][1] == 500)
    check("rares, subzones, skills, types", db["rare"]["99"]["gap"] == 8000 and "Northshire Abbey" in db["zsub"]["1429"]
          and db["oskill"]["1731"] == ["Mining", 1] and db["ctype"]["5523"] == ["Beast", "Wolf"])
    check("renamed npc", db["npc"]["100"][0] == "Murloc Raider (Forever)")
    check("map spots", db["spm"]["c777"]["1429"] == [500, 600])
    # Drop Tables: 40 kills, 36 lootable / 36 opened, 12 drops -> 12 / 40 = 30% (replaces the base rate: 20+ kills)
    check("drop tables: chance per kill", [4444, 3000] in db["drop"]["5523"])
    check("drop tables: new npc from its name and levels", db["npc"]["4444"][0] == "Forever Crab" and db["npc"]["4444"][2:4] == [5, 6])
    check("drop tables: gold per kill, smallest / largest, kills", db["gold"]["4444"] == [7, 5, 15, 40])
    check("drop tables: skinning chance", db["skin"]["2318"] == [[4444, 8000]])
    check("drop tables: kill spots on the map (50 x 50 grid cell centres)", db["spm"]["c4444"]["1429"][:2] == [510, 510])
    check("Questicus objective spots (near ones merged)", db["qsp"]["50001"]["1429"] == [400, 500, 700, 700])
    check("Questicus objective sources (every one recorded, most seen first)", db["qsrc"]["50001"][0] == "o645516")
    check("Questicus patrol path kept in walking order", db["ptl"]["c263380"]["2548"] == [100, 100, 120, 110, 140, 130, 160, 150])
    check("Questicus real quest time (active seconds, runs)", db["qwk"]["50001"] == [300, 2])
    check("spot a player removed in game is gone, the other stays", db["spm"]["c888"]["1429"] == [300, 300])
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build as _b
    t = {"qx": {1: [0, 0, None, None, None, None, 3], 2: [0, 0, None, None, None, None, 3], 3: [0], 4: [0, 0, [9], None, None, None, 5], 5: [0, 0, [7]]}}
    check("chain prerequisites from 'next' links (only where none exist)",
          _b.chain_prereqs(t) == 1 and t["qx"][3][2] == [1, 2] and t["qx"][5][2] == [7])
    check("quest rewards: money, XP from RewMoneyMaxLevel (/0.6 up to level 60), choice items",
          db["qrw"]["400"][:3] == [350, 2400, [5523]] and "401" not in db["qrw"])
    check("fixes.json applied (Old Rot-Chum spot + note, extra quest giver)",
          db["spm"]["c257001"]["2548"] == [771, 728] and "murloc hut" in db["note"]["c257001"]
          and "c259961" in db["qg"]["95120"])
    toc = open(os.path.join(out, "Test_DB.toc")).read()
    check("toc lists data file", "ForeverDB.lua" in toc and "old.lua" not in toc)
    lua = open(os.path.join(out, "ForeverDB.lua")).read()
    check("lua written", "ForeverDB = ForeverDB or {}" in lua and ";(function()" in lua)
    exe = shutil.which("lua5.1") or shutil.which("lua") or shutil.which("texlua")
    if exe:
        chk = os.path.join(tmp, "check.lua")
        with open(chk, "w") as f:
            f.write('dofile([[%s]]) assert(ForeverDB.drop[5523][1]) print("lua loads")' % os.path.join(out, "ForeverDB.lua"))
        r = subprocess.run([exe, chk], capture_output=True, text=True)
        if r.returncode:
            print(r.stdout, r.stderr)
        check("lua file loads", r.returncode == 0)

    # ---- RULE: client data and recordings are what the release uses, never overwritten
    kt = os.path.join(tmp, "keeptest"); kcol = os.path.join(kt, "collected"); keep = os.path.join(kt, "recorded")
    os.makedirs(kcol)
    rec = os.path.join(kcol, "rec-pc.lua")
    with open(rec, "w", encoding="utf-8-sig") as f:      # byte-order mark, like the PC's sync script writes
        f.write('CommandCenterCollect = { ["loot"] = { ["c:101"] = { ["n"] = 2, ["i"] = { [7000] = 1, [7002] = 2 } } },'
                ' ["sp"] = { ["c:257001"] = { [2548] = { 100, 900 } } } }\n')
    kfx = os.path.join(kt, "fixes.json")
    json.dump({"spm": {"c257001": {"2548": [771, 728]}}}, open(kfx, "w"))
    def kbuild(name):
        run("tools/build.py", "--base", os.path.join(tmp, "base.json"), "--collected", kcol, "--keep", keep,
            "--fixes", kfx, "--droptables", os.path.join(HERE, "fixtures", "droptables.json"),
            "--out", os.path.join(kt, name))
        return json.load(open(os.path.join(kt, name)))
    k1 = kbuild("k1.json")
    check("recordings with a byte-order mark are read", k1["meta"]["recordings"] == 1)
    check("a recorded chance replaces the base one from the first loot (2 kills)",
          [101, 5000] in k1["drop"]["7000"] and [101, 10000] in k1["drop"]["7002"])
    check("fixes.json corrects the spot but the recorded spot stays",
          k1["spm"]["c257001"]["2548"] == [771, 728, 100, 900])
    # the PC's SavedVariables were reset: the new snapshot has fewer loots and no spots
    with open(rec, "w", encoding="utf-8-sig") as f:
        f.write('CommandCenterCollect = { ["loot"] = { ["c:101"] = { ["n"] = 1, ["i"] = { [7000] = 1 } } } }\n')
    k2 = kbuild("k2.json")
    check("kept recordings: counts never go down after a reset", [101, 5000] in k2["drop"]["7000"] and [101, 10000] in k2["drop"]["7002"])
    check("kept recordings: recorded spots survive a reset", k2["spm"]["c257001"]["2548"] == [771, 728, 100, 900])
    os.remove(rec)
    k3 = kbuild("k3.json")
    check("kept recordings: a deleted recording file still counts", [101, 5000] in k3["drop"]["7000"] and k3["meta"]["recordings"] == 1)
    import slice as _s
    capdb = {"seen": {"c9": {"7000": [1, 1]}}, "drop": {"7000": [[1, 9000], [2, 8000], [9, 100]]}}
    check("slice caps never cut a recorded drop row", _s.capped(capdb, "drop", "7000", capdb["drop"]["7000"], 2) == [[1, 9000], [2, 8000], [9, 100]]
          and _s.capped({"seen": {}}, "drop", "7000", capdb["drop"]["7000"], 2) == [[1, 9000], [2, 8000]])

    # ---- quest dialog: Forever sources first field by field, recordings win
    import merge as _m
    mq, _ = _m.merge([("questie", {"qtext": {"1": {"o": "Forever objectives"}}}),
                      ("vmangos", {"qtext": {"1": {"o": "1.12 objectives", "d": "1.12 details", "c": "done"}}})])
    check("quest dialog: Forever objective text wins, the rest filled from MaNGOS",
          mq["qtext"]["1"] == {"o": "Forever objectives", "d": "1.12 details", "c": "done"})
    qcol = os.path.join(tmp, "qtextcol"); os.makedirs(qcol)
    with open(os.path.join(qcol, "qrec-pc.lua"), "w", encoding="utf-8-sig") as f:
        f.write('QuesticusCollect = { ["qtext"] = { [5001] = { ["d"] = "Forever words, $N.", ["p"] = "Got them?", ["t"] = 5 } },'
                ' ["qgreet"] = { ["c777"] = { ["x"] = "Hello $C.", ["t"] = 5 } } }\n')
    base_q = json.load(open(os.path.join(tmp, "base.json")))
    base_q["qtext"] = {"5001": {"d": "old words", "o": "kill things", "c": "thanks"}}
    json.dump(base_q, open(os.path.join(tmp, "base_q.json"), "w"))
    run("tools/build.py", "--base", os.path.join(tmp, "base_q.json"), "--collected", qcol, "--out", os.path.join(tmp, "q.json"))
    qdb = json.load(open(os.path.join(tmp, "q.json")))
    check("quest dialog: recorded text replaces the sources', the rest stays",
          qdb["qtext"]["5001"] == {"d": "Forever words, $N.", "o": "kill things", "p": "Got them?", "c": "thanks", "rec": 1})
    check("quest dialog: recorded greeting", qdb["qgreet"]["c777"] == "Hello $C.")

    # ---- never implemented (AllTheThings): no source rows, but a live recording still counts
    nb = json.load(open(os.path.join(tmp, "base.json")))
    nb["nyi"] = {"i288900": 1}
    nb["drop"] = dict(nb.get("drop") or {}, **{"288900": [[113, 0], [3098, 43]]})
    json.dump(nb, open(os.path.join(tmp, "base_nyi.json"), "w"))
    ncol = os.path.join(tmp, "nyicol"); os.makedirs(ncol)
    run("tools/build.py", "--base", os.path.join(tmp, "base_nyi.json"), "--collected", ncol, "--out", os.path.join(tmp, "nyi1.json"),
        "--droptables", os.path.join(HERE, "fixtures", "droptables.json"))
    n1 = json.load(open(os.path.join(tmp, "nyi1.json")))
    check("never implemented: the beta event item has no drop rows", "288900" not in n1["drop"])
    with open(os.path.join(ncol, "rec.lua"), "w") as f:
        f.write('CommandCenterCollect = { ["loot"] = { ["c:500"] = { ["n"] = 4, ["i"] = { [288900] = 1 } } } }\n')
    run("tools/build.py", "--base", os.path.join(tmp, "base_nyi.json"), "--collected", ncol, "--out", os.path.join(tmp, "nyi2.json"))
    n2 = json.load(open(os.path.join(tmp, "nyi2.json")))
    check("never implemented: looted on the live servers (our recording) still counts", n2["drop"].get("288900") == [[500, 2500]])

    # ---- trainers (profession ranks) and vendors' limited stock
    tb = json.load(open(os.path.join(tmp, "base.json")))
    tb["trainer"] = {"2836": {"t": 2, "s": {"3539": [5000, 164, 125, 20], "2743": [50, 164, 1, 0]}}}
    tb["tspell"] = {"3539": {"n": "Expert Blacksmith", "learn": 3538, "skill": 164, "step": 3}}
    tb["vlim"] = {"167": {"4765": [2, 9000]}}
    json.dump(tb, open(os.path.join(tmp, "base_tr.json"), "w"))
    tcol = os.path.join(tmp, "trcol"); os.makedirs(tcol)
    with open(os.path.join(tcol, "qrec.lua"), "w") as f:
        f.write('QuesticusCollect = { ["vendx"] = { [167] = { ["t"] = 9, ["i"] = { [4765] = { ["p"] = 100, ["n"] = 5 } } } },'
                ' ["trn"] = { [9999] = { ["t"] = 9, ["s"] = { ["Expert Blacksmith"] = { 5000, 20 } } } } }\n')
    run("tools/build.py", "--base", os.path.join(tmp, "base_tr.json"), "--collected", tcol, "--out", os.path.join(tmp, "tr.json"))
    tr = json.load(open(os.path.join(tmp, "tr.json")))
    check("trainers: who teaches Expert Blacksmithing (server data + a trainer opened in game)", tr["prank"]["164"]["3"] == [2836, 9999])
    check("vendors: limited stock seen in game wins, restock time kept", tr["vlim"]["167"]["4765"] == [5, 9000])

    # ---- test creatures from the server databases are left out (unless met in game)
    xb = json.load(open(os.path.join(tmp, "base.json")))
    xb["npc"] = dict(xb.get("npc") or {}, **{"90001": ["World Blacksmithing Trainer", None, 60, 60, 0],
                                             "90002": ["[UNUSED] Marlon Darnik", None, 1, 1, 0],
                                             "90003": ["Unkillable Test Dummy", None, 60, 60, 0],
                                             "90004": ["Testament Keeper", None, 1, 1, 0],
                                             "90005": ["Test Banker", None, 1, 1, 0]})
    xb["spw"] = dict(xb.get("spw") or {}, **{"c90001": [[0, 1, 2]]})
    xb["prank"] = {}
    xb["trainer"] = {"90001": {"t": 2, "s": {"3539": [1, 164, 125, 20]}}}
    xb["tspell"] = {"3539": {"n": "Expert Blacksmith", "skill": 164, "step": 3}}
    json.dump(xb, open(os.path.join(tmp, "base_x.json"), "w"))
    xcol = os.path.join(tmp, "xcol"); os.makedirs(xcol)
    with open(os.path.join(xcol, "rec.lua"), "w") as f:   # Test Banker met in game: stays
        f.write('CommandCenterCollect = { ["sp"] = { ["c:90005"] = { [1429] = { 500, 500 } } } }\n')
    run("tools/build.py", "--base", os.path.join(tmp, "base_x.json"), "--collected", xcol, "--out", os.path.join(tmp, "x.json"))
    xd = json.load(open(os.path.join(tmp, "x.json")))
    check("test creatures: World X Trainer / [UNUSED] / Test Dummy gone with their spots and trainer ranks",
          not any(k in xd["npc"] for k in ("90001", "90002", "90003")) and "c90001" not in xd["spw"]
          and 90001 not in (xd["prank"].get("164") or {}).get("3", []))
    check("test creatures: real names and creatures met in game stay", "90004" in xd["npc"] and "90005" in xd["npc"])

    # ---- tables other addons asked for (claude/forever-db-requests.md)
    mb = json.load(open(os.path.join(tmp, "base.json")))
    mb["trainer"] = {"2836": {"t": 2, "s": {"3539": [4500, 164, 125, 20]}}}
    mb["tspell"] = {"3539": {"n": "Expert Blacksmith", "skill": 164, "step": 3}}
    mb["spf"] = {"Food": {"1": 117}, "Drink": {"1": 159},
                 "Mailboxes": {"1": {"id": 516, "map": 0, "x": -10546, "y": -1157}},
                 "TaxiPaths": {"1": {"from": 2, "to": 4, "seconds": 78, "points": {}}, "2": {"from": 4, "to": 6, "seconds": 50},
                               "3": {"from": 6, "to": 8, "seconds": 40}, "4": {"from": 6, "to": 10, "seconds": 5}},
                 "TaxiNodes": {"2": {"faction": "Alliance"}, "4": {"faction": "Alliance"}, "6": {}, "8": {"faction": "Alliance"},
                               "10": {"faction": "Horde"}}}
    mb["iflight"] = {"Alliance": {"2>4": 70, "2>6": 140}, "Horde": {"6>10": 6}}
    mb["vend"] = dict(mb.get("vend") or {}, **{"117": [66, 152], "159": [152]})
    mb["agrid"] = {"0": {"o": 17066.67, "c": 33.333, "z": {"826": "10*1024"}}}
    mb["area"] = dict(mb.get("area") or {}, **{"10": ["Duskwood", 0, 0, 0, 0, 64]})
    mb["nsvc"] = {"6790": "viq"}
    mb["nfac"] = dict(mb.get("nfac") or {}, **{"6790": "A"})
    mb["spw"] = dict(mb.get("spw") or {}, **{"c6790": [[0, -10516, -1161]]})
    mb["bpet"] = {"39": [2671, 4055, 132761, 4, 2, -1]}
    mb["ieff"] = {"4401": [[4055, 0, -1, 0, -1]]}
    mb["quest"] = dict(mb.get("quest") or {}, **{"6221": ["Deadwood of the North", 50, 48], "8461": ["Deadwood of the North", 50, 48]})
    mb["qx"] = dict(mb.get("qx") or {}, **{"8461": {}})
    mb["qg"] = dict(mb.get("qg") or {}, **{"6221": ["c11554"]})
    json.dump(mb, open(os.path.join(tmp, "base_m.json"), "w"))
    mcol = os.path.join(tmp, "mcol"); os.makedirs(mcol)
    with open(os.path.join(mcol, "qrec.lua"), "w") as f:
        f.write('QuesticusCollect = { ["ftime"] = { ["2>4"] = { ["s"] = 81, ["at"] = 5 } } }\n')
    run("tools/build.py", "--base", os.path.join(tmp, "base_m.json"), "--collected", mcol, "--out", os.path.join(tmp, "m.json"))
    md = json.load(open(os.path.join(tmp, "m.json")))
    check("requests: ptrn (profession rank cost, skill, level)", md["ptrn"]["2836"] == {"3": [4500, 125, 20]})
    check("requests: fvend (food / drink sellers, every vendor)", md["fvend"] == {"66": "f", "152": "fd"})
    check("requests: mside (contested zone: the friendly innkeeper nearby decides)", md["mside"] == {"516": "a"})
    check("requests: recorded flight time replaces TaxiPaths seconds", md["spf"]["TaxiPaths"]["1"]["seconds"] == 81 and md["ftime"]["2>4"] == 81)
    check("flight times: InFlight's times, both factions", md["ftime"] == {"2>4": 81, "2>6": 140, "6>10": 6})
    check("flight times: the rest estimated from the legs + the measured extra per stop, own faction's nodes only",
          md["ftimeEst"]["2>8"] == 81 + 50 + 40 + 2 * 9 and md["ftimeEst"]["4>8"] == 90 + 9 and "2>10" not in md["ftimeEst"]
          and "2>4" not in md["ftimeEst"] and "4>10" not in md["ftimeEst"] and md["ftimeEst"]["6>8"] == 40)
    check("requests: bpitem (the item that teaches a companion)", md["bpitem"] == {"39": [4401]})
    check("requests: a quest the game replaced is left out", "6221" not in md["quest"] and "6221" not in md["qg"] and md["qreplaced"] == {"6221": 8461})

    # ---- spells, talents, item sets (the client's), spell focus objects (moonwells), hand-checked nyi / dropnpc
    run("tools/import_spells.py", "1.0", os.path.join(tmp, "scache"), os.path.join(tmp, "sp.json"),
        "--files", os.path.join(HERE, "fixtures", "spells"))
    sp = json.load(open(os.path.join(tmp, "sp.json")))
    check("spells: cast time, range, cost, global cooldown, level from the client's tables",
          sp["spell"]["686"] == {"n": "Shadow Bolt", "r": "Rank 1", "d": "Sends a shadowy bolt.", "cast": 1700, "rng": [0, 30],
                                 "school": 32, "cost": 25, "gcd": 1500, "lvl": 1, "base": 1})
    check("spells: reagents and the spell focus a transmute needs", sp["spell"]["17007"]["reag"] == {"7076": 1} and sp["spell"]["17007"]["focus"] == 883)
    check("talents and item set bonuses", sp["talent"]["1003"] == {"tab": 301, "tier": 0, "col": 1, "ranks": [1120]}
          and sp["iset"]["203"]["bonus"] == [[3, 23046]] and sp["ttab"]["301"]["n"] == "Affliction")
    check("what a spell makes, lockpicking per lock, flight costs (client)", sp["smake"] == {"3275": 1251, "1229737": 279981}
          and sp["lockpick"] == {"5": 70, "7": 175} and sp["tcost"] == {"2>4": 120, "4>2": 120})
    fb = json.load(open(os.path.join(tmp, "base.json")))
    # requests 13-17 (Ineed): recipe items, chest lockpicking, flight costs, ammo vendors, full item rows, vendor prices
    check("newest client: skill line spells, removed recipes listed", sp["sla"].get("1244433") == [[129, 1, 135, 175, 0, 0, 1, 0]]
          and "2330" not in sp["sla"] and sp["slagone"] == {"2330": 1})
    check("campfire: description filled in ($s1, $d), objects the spell places, newest client's items",
          sp["spell"]["1307227"]["d"] == "Builds a basic campfire that allows cooking and the placement of up to 3 additional camp features for 15 min."
          and sp["sobj"] == {"1307227": [529161, 573022]} and sp["isparse"]["279981"][1] == 1)
    fb["isparse"], fb["sobj"] = sp["isparse"], sp["sobj"]
    fb["spell"] = dict(fb.get("spell") or {}, **{k: sp["spell"][k] for k in ("1307227",)},
                       **{"818": {"n": "Basic Campfire"}, "1229737": {"n": "Basic Campfire"}, "1283400": {"n": "Journeyman Campfire"}})
    fb["ieff"] = {"279981": [[1307227, 0, -1, 0, 300000]], "273087": [[402265, 0, -1, -1, -1], [1283400, 6, 0, -1, -1]]}
    fb["sfocus"] = {"4": "Cooking Fire"}
    fb["item"] = dict(fb.get("item") or {}, **{"279981": [None, None, None, None, 0, 8, 0, 7808148, None, None, None, None, None, None],
                                                 "273087": ["Blueprint: Journeyman Campfire", None, None, None, 9, 5, 0, 1, None, None, None, None, None, None]})
    fb["smake"], fb["lockpick"], fb["tcost"] = dict(sp["smake"], **{"2330": 118}), sp["lockpick"], sp["tcost"]
    fb["sla"], fb["slagone"] = dict(sp["sla"], **{"2330": [[171, 1, 55, 95, 3, 0, 1, 0]], "1283400": [[185, 1, 95, 95, 0, 0, 1, 0]]}), sp["slagone"]
    fb["spell"] = dict(fb.get("spell") or {}, **{"1244433": {"n": "Healing Potion"}})
    fb["item"] = dict(fb.get("item") or {}, **{"929": ["Healing Potion", 1, 22, 32, 0, 0]})
    fb["golock"] = {"178244": 7, "300": 6}
    fb["tspell"] = dict(fb.get("tspell") or {}, **{"3279": {"n": "First Aid", "learn": 3275}})
    fb["spf"] = {"TaxiPaths": {"1": {"from": 2, "to": 4, "seconds": 78}, "2": {"from": 9, "to": 10}}}
    fb["item"] = dict(fb.get("item") or {}, **{"2512": ["Rough Arrow", 1, 1, 5, 6, 2, 24], "2516": ["Light Shot", 1, 1, 5, 6, 3, 24]})
    fb["vend"] = dict(fb.get("vend") or {}, **{"2512": [1000, 1001], "2516": [1000]})
    fb["iprice"] = {"2512": [10, 0], "2516": [10, 0], "99999": [5, 1]}
    check("newest client: item rows (ItemSparse + Item), prices, details, quests it knows, its creatures",
          sp["item"]["279981"][:8] == ["Basic Campfire Kit", 1, 0, 4, 0, 8, None, 7808148] and sp["iprice"]["279981"] == [5000, 0]
          and sp["qclient"] == {"1": 1, "50": 1} and sp["npc"]["7380"] == ["Siamese", None, None, None, 0] and "279981" in sp["iinfo"])
    fb["qclient"] = sp["qclient"]
    fb["quest"] = dict(fb.get("quest") or {}, **{"60": ["Old Classic Quest", 10, 5], "61": ["Forever Repeatable", 10, 5],
                                                   "62": ["Met In Game", 10, 5]})
    fb["qg"] = dict(fb.get("qg") or {}, **{"60": ["c100"]})
    fb["start"] = dict(fb.get("start") or {}, **{"7777": 60})
    fb["src"] = {"_names": {"0": "questie", "1": "cmangos"},
                 "quest": dict({q: 2 for q in fb["quest"]}, **{"61": 1, "60": 2, "62": 2})}

    check("disenchanting rules from the client", sp["drule"] == {"rules": [[2, -1, 2, 5, 15, 3, 0], [4, -1, 2, 5, 15, 4, 0]]})
    fb["drule"], fb["idis"], fb["dloot"] = sp["drule"], {"7000": 9, "7003": 9}, {"9": [[10940, 7500, 1, 2], [10938, 2500, 1, 1]]}
    fb["item"] = dict(fb["item"], **{"7001": ["Forever Sword", 2, 5, 12, 2, 7, 13], "7002": ["Grey Rag", 0, 1, 3, 4, 1, 5],
                                     "7000": ["Old Ring", 2, 10, 15, 4, 0, 11],
                                     "7003": ["Old Axe", 2, 5, 10, 2, 0, 13], "7004": ["Forever Cloak", 2, 5, 14, 4, 1, 16]})
    check("reputation factions from the client", sp["rfac"] == {"76": "Orgrimmar"} and sp["ftrep"] == {"68": 76})
    check("reputation: side, parent and description of a faction", sp["rfaci"]["76"][1:] == [1174, "Orgrimmar city."])
    fb["rfac"], fb["ftrep"], fb["nftmpl"] = sp["rfac"], sp["ftrep"], {"1000": 68, "1001": 35}
    fb["item"]["2516"] = ["Light Shot", 1, 1, 5, 6, 3, 24, None, None, None, None, None, 76, 5]
    fb["qrepb"], fb["krep"] = {"50": {"76": 250}}, {"100": [[76, 5, 4]]}
    fb["npc"] = dict(fb.get("npc") or {}, **{"263569": ["Bryanna Embreeze", "Orgrimmar Quartermaster", 55, 55, 1]})
    fb["rfaci"] = dict(sp["rfaci"], **{"76": ["b", 1174, "Orgrimmar city."], "1174": ["b", 67, None], "67": ["b", None, None]})
    fb["nsvc"] = dict(fb.get("nsvc") or {}, **{"1000": "vr", "1001": "v"})
    fb["sfocus"] = {"883": "Moonwell"}
    fb["gofocus"] = {"177272": 883}
    fb["obj"] = dict(fb.get("obj") or {}, **{"177272": ["Moonwell"], "400010": ["Moonwell"], "176184": ["Corrupt Jaedenar Moonwell"]})
    fb["npc"] = dict(fb.get("npc") or {}, **{"17078": ["Jimmy McWeaksauce", "Cool Guy", 1, 1, 0]})
    fb["vend"] = dict(fb.get("vend") or {}, **{"6265": [17078], "3134": [5520]})
    json.dump(fb, open(os.path.join(tmp, "base_f.json"), "w"))
    ffx = os.path.join(tmp, "fx.json"); json.dump({"nyi": [3134], "dropnpc": [17078]}, open(ffx, "w"))
    fcol = os.path.join(tmp, "fcol"); os.makedirs(fcol)
    open(os.path.join(fcol, "rec-x.lua"), "w").write('CommandCenterCollect = {["item"] = {[2512] = {"Rough Arrow", 1}}}\n')
    open(os.path.join(fcol, "qrec-x.lua"), "w").write('QuesticusCollect = {["qinfo"] = {[62] = {["lv"] = 10}}, ["de"] = {[7000] = {["n"] = 4, ["i"] = {[10940] = 3, [10938] = 1}, ["q"] = {[10940] = 5}}}}\n')
    run("tools/build.py", "--base", os.path.join(tmp, "base_f.json"), "--collected", fcol, "--fixes", ffx, "--out", os.path.join(tmp, "f.json"))
    fd = json.load(open(os.path.join(tmp, "f.json")))
    check("request 14: a recipe trainers teach knows the item it makes", fd["tspell"]["3279"].get("item") == 1251)
    check("professions: a recipe the newest client removed (old Alchemy healing potion) is gone, First Aid's is there",
          "2330" not in fd["sla"] and "2330" not in fd["smake"] and fd["sla"]["1244433"][0][0] == 129)
    check("professions: the item a recipe makes found by its unique name", fd["smake"].get("1244433") == 929)
    check("professions: skill thresholds (skill, learn, yellow, green, grey)", fd["skt"]["1244433"] == [129, 1, 135, 155, 175])
    check("campfire: the old Basic Campfire (818) replaced by Forever's (1229737), which makes the kit",
          fd["slaold"] == {"818": 1229737} and "818" not in fd["sla"] and "818" not in fd["skt"] and fd["smake"]["1229737"] == 279981)
    check("campfire: kit and blueprint completed from ItemSparse (quality, skill rank, price)", fd["item"]["279981"][:4] == ["Basic Campfire Kit", 1, 0, 4]
          and fd["item"]["279981"][9:11] == [185, 1] and fd["iprice"]["279981"] == [5000, 0] and fd["item"]["273087"][1] == 2)
    check("campfire: a blueprint's skill rank is when its recipe can be learned", fd["skt"]["1283400"] == [185, 90, 95, 95, 95])
    check("campfire: campfire kits put down a Cooking Fire", fd["sfitem"] == {"4": [279981]})
    check("reputation: Orgrimmar's vendor gives a discount, a factionless one doesn't", fd["nrep"] == {"1000": 76}
          and fd["rdisc"] == {"4": 0, "5": 10, "6": 10, "7": 10})
    check("reputation: prices at Friendly / Honored / Revered / Exalted for what rep vendors sell (rounded down)",
          fd["rprice"]["2512"] == [10, 10, 9, 9, 9] and fd["rprice"]["2516"] == [10, 10, 9, 9, 9] and "nftmpl" not in fd)
    check("reputation: items needing a standing, quartermasters, discount NPCs, quests and kills that give it",
          fd["repitem"] == {"76": {"5": [2516]}} and fd["repnpc"]["76"] == {"q": [1000, 263569], "d": [1000]}
          and fd["repquest"] == {"76": [50]} and fd["repkill"] == {"76": [100]} and fd["qrep"]["50"] == {"76": 250})
    check("reputation: side from the parent chain (Orgrimmar -> Horde)", fd["rfaci"]["76"][0] == "h")
    check("disenchanting: the server's loot id first, else the client's rule translated to the server's id (Forever items), not grey items",
          fd["idis"] == {"7000": 9, "7003": 9, "7001": 9, "7004": 9} and fd["dloot"]["9"][0] == [10940, 7500, 1, 2])
    check("disenchanting recorded in game: chance and average amount", fd["dis"]["7000"] == {"n": 4, "r": [[10940, 7500, 167], [10938, 2500, 100]]})
    check("disenchanting: enchanting skill by item level", fd["deskill"]["20"] == 1 and fd["deskill"]["60"] == 200 and fd["drule"]["1"][5] == 3)
    check("quests deleted from Forever (client doesn't know, only Classic servers list it, never met in game) removed",
          "60" in fd["qgone"] and "60" not in fd["quest"] and "60" not in fd["qg"] and "7777" not in fd["start"])
    check("quests a Forever source still has, or met in game, are kept (only listed)", "61" in fd["quest"] and "61" in fd["qnoclient"]
          and "62" in fd["quest"] and "62" not in fd["qgone"] and "50" not in fd["qnoclient"])
    check("request 16: lockpicking a chest needs (golock -> Lock), other locks left out", fd["oskill"] == {"178244": 175})
    check("lockpicking tables under clear names (old names kept)", fd["lockpicking"] == {"178244": 175}
          and fd["lockpickingByLock"] == {"5": 70, "7": 175} and fd["chestLock"] == {"178244": 7, "300": 6})
    check("request 15: flight cost on every TaxiPath the client prices", fd["spf"]["TaxiPaths"]["1"]["cost"] == 120
          and "cost" not in fd["spf"]["TaxiPaths"]["2"])
    check("request 17: an item seen in game keeps class / sub class; ammo vendors", fd["item"]["2512"][4:6] == [6, 2]
          and fd["avend"] == {"1000": "ab", "1001": "a"})
    fdir = os.path.join(tmp, "fslice"); os.makedirs(fdir); shutil.copy(os.path.join(HERE, "..", "slices", "forever.toc"), os.path.join(fdir, "ForeverDB.toc"))
    run("tools/slice.py", os.path.join(HERE, "..", "slices", "forever.json"), os.path.join(tmp, "f.json"), fdir)
    lua_txt = "".join(open(os.path.join(fdir, f)).read() for f in os.listdir(fdir) if f.endswith(".lua"))
    check("request 13: vendor prices in the base addon, only for items vendors sell",
          "iprice" in lua_txt and "[2512]={10,0}" in lua_txt and "[99999]=" not in lua_txt)
    check("moonwells for transmutes: the focus' objects, Forever's own moonwell too, not the corrupted one",
          fd["sfobj"] == {"883": [177272, 400010]})
    check("fixes.json: hand-checked never-in-game items and a joke vendor are left out",
          "3134" not in fd["vend"] and "17078" not in fd["npc"] and fd["vend"].get("6265", []) == [] and fd["nyi"].get("i3134") == 1)

    # ---- every client language
    lsp = os.path.join(tmp, "lsp.json"); json.dump({"ieff": {"25": [[1, 0, 0, 0, 0]]}}, open(lsp, "w"))
    run("tools/import_locales.py", "1.0", os.path.join(tmp, "lcache"), os.path.join(tmp, "lo.json"),
        "--files", os.path.join(HERE, "fixtures", "locales"), "--spells", lsp)
    lo = json.load(open(os.path.join(tmp, "lo.json")))["loc"]
    check("languages: the client's own item names and texts", lo["deDE"]["item"] == {"25": "Abgenutztes Kurzschwert", "35": "Gebogener Stab"}
          and lo["deDE"]["itemdesc"] == {"35": "Ein alter Stab"})
    check("languages: a language the client doesn't have (still English) is left out", "itIT" not in lo)
    check("languages: holiday names by holiday, spell names only for listed spells",
          lo["deDE"]["holname"] == {"141": "Winterhauchfest"} and lo["deDE"]["spell"] == {"1": "Feuerball"})
    ml, _ = _m.merge([("clientloc", {"loc": {"deDE": {"item": {"25": "Client-Name"}}}}),
                      ("questie", {"loc": {"deDE": {"item": {"25": "Questie-Name", "26": "Nur Questie"}, "qtext": {"5": {"o": "Ziele"}}}}}),
                      ("pfquest", {"loc": {"deDE": {"qtext": {"5": {"d": "Beschreibung", "o": "alt"}}}}})])
    check("languages: client texts win, then QuestieDB, quest dialog filled field by field",
          ml["loc"]["deDE"]["item"] == {"25": "Client-Name", "26": "Nur Questie"} and ml["loc"]["deDE"]["qtext"]["5"] == {"o": "Ziele", "d": "Beschreibung"})
    import slice as _s2
    ldir = os.path.join(tmp, "locslice"); os.makedirs(ldir)
    open(os.path.join(ldir, "ForeverDB_Locales.toc"), "w").write("## Interface: 1\nForeverDB_Locales.lua\n")
    _s2.write_lua({"meta": {}, "loc": {"deDE": {"npc": {"1": "Hund"}}, "esES": {"npc": {"1": "Perro"}}}},
                  {"global": "ForeverDBLocale", "files": "ForeverDB_Locales", "toc": "ForeverDB_Locales.toc", "per_locale": True}, ldir)
    lt = open(os.path.join(ldir, "ForeverDB_Locales.lua"), encoding="utf-8").read()
    check("languages: each language only loads in its own game (esMX also loads esES)",
          'if not W["deDE"] then return end' in lt and 'esMX="esES"' in lt and 't[1]="Hund"' in lt)

    # ---- zone borders from the terrain (tools/import_terrain.py)
    tdir = os.path.join(tmp, "terrain"); os.makedirs(tdir)
    run("tests/fixtures/terrain/make.py", tdir)
    run("tools/import_terrain.py", os.path.join(tdir, "csv"), os.path.join(tdir, "cache"), os.path.join(tdir, "t.json"),
        "--files", os.path.join(tdir, "files"))
    tj = json.load(open(os.path.join(tdir, "t.json")))
    z, s = tj["zbord"].get("1", {}), tj["abord"].get("2", {})
    check("terrain: zone border (world yards) and on its map (0..1000)",
          z.get("ui") == 1429 and z.get("n") == 512 and z.get("w") == [[16533, 16000, 17067, 16000, 17067, 17067, 16533, 17067]]
          and z.get("m") == [[1000, 500, 1000, 0, 0, 0, 0, 500]])
    check("terrain: sub-zone border, with its zone", s.get("z") == 1 and s.get("n") == 16
          and s.get("w") == [[16933, 16933, 16800, 16933, 16800, 16800, 16933, 16800]])
    check("terrain: zone grid for point lookups (sub-zone rolled up to its zone)", tj["agrid"]["0"]["z"]["5"] == "1*32,0*992")
    check("terrain: instances left out", "33" not in tj["agrid"])
    check("terrain: steep ground and deep water grid (tgrid: half-chunk cells, 1 steep, 2 water)",
          tj.get("tgrid", {}).get("0", {}).get("t", {}).get("0") == "1*2,0*2,2*2" and tj["tgrid"]["0"]["t"].get("1") == "1*2,0*2,2*2"
          and abs(tj["tgrid"]["0"]["c"] - 16.667) < 0.01)

    # ---- VMaNGOS: final-patch rows only, several creatures per spawn point
    vdump = os.path.join(tmp, "vdump"); os.makedirs(vdump)
    shutil.copy(os.path.join(HERE, "vm_mini.sql"), vdump)
    run("tools/import_base.py", vdump, os.path.join(tmp, "src-vmangos.json"))
    vm = json.load(open(os.path.join(tmp, "src-vmangos.json")))
    check("vmangos newest patch row", vm["npc"]["300"][0] == "New Name" and vm["npc"]["300"][2] == 3)
    check("vmangos drop valid in 1.12 kept", [300, 5000] in vm["drop"].get("9000", []))
    check("vmangos drop removed before 1.12 skipped", "9001" not in vm["drop"])
    check("vmangos spawn shared by id2", "c301" in vm["spw"] and "c300" in vm["spw"])
    check("vmangos spawn ended before 1.12 skipped", vm["spw"]["c301"] == [[0, 100, 201]])

    if exe:
        fx = os.path.join(HERE, "fixtures")
        conv = os.path.join(fx, "questiedb", "data", "Forever", "conversion.json")
        qj, pj = os.path.join(tmp, "questie.json"), os.path.join(tmp, "pfquest.json")
        subprocess.run([exe, "tools/lua/export.lua", "questie", os.path.join(fx, "questiedb"), "Forever", qj], check=True, cwd=ROOT)
        subprocess.run([exe, "tools/lua/export.lua", "pfquest", os.path.join(fx, "pfquest"), pj], check=True, cwd=ROOT)
        dng = os.path.join(fx, "questiedb", "support", "Forever", "Zones", "dungeons.lua")
        run("tools/import_addons.py", "questie", qj, os.path.join(tmp, "src-questie.json"), "--conversion", conv, "--dungeons", dng)
        run("tools/import_addons.py", "pfquest", pj, os.path.join(tmp, "src-pfquest.json"), "--zones", qj, "--conversion", conv)
        qs = json.load(open(os.path.join(tmp, "src-questie.json")))
        pf = json.load(open(os.path.join(tmp, "src-pfquest.json")))
        check("questie correction adds a Forever-only npc", qs["npc"].get("99999", [None])[0] == "Skyborne Scout")
        check("questie _add operation", "c100" in qs["qg"].get("50002", []))
        check("questie replacement", qs["npc"]["100"][2] == 12)
        check("questie quest details (qx) for every quest", set(qs["qx"]) == set(qs["quest"]))
        check("dungeon entrances (dng) incl. alternative area ids",
              qs["dng"].get("1581", [None])[0] == "The Deadmines" and qs["dng"].get("10029", [None])[0] == "The Deadmines"
              and qs["dng"]["717"][2][1:] == [524, 700])
        check("questie authored fix", qs["npc"]["101"][0] == "Kobold Tunneler")
        check("questie dynamic (per character) fixes skipped", qs["npc"]["101"][0] != "SHOULD NOT APPLY")
        check("questie spawn on Forever map", qs["spz"]["c99999"] == {"1429": [255, 402]})
        check("questie drop without rate", qs["drop"]["5523"] == [[100, 0]])
        check("pfquest rate per 10000", [100, 3000] in pf["drop"]["5523"])
        check("pfquest Classic map moved onto Forever map", pf["spz"]["c100"] == {"1412": [300, 400]})
        check("pfquest translations", pf["loc"]["deDE"]["npc"]["100"] == "Murlocräuber")
        # ---- merge: Forever source wins, vote for the rest, union of relations, median rates
        base_src = os.path.join(tmp, "base.json")
        run("tools/merge.py", "--out", os.path.join(tmp, "merged.json"), "--report", os.path.join(tmp, "report.json"),
            "questie=" + os.path.join(tmp, "src-questie.json"), "vmangos=" + os.path.join(tmp, "src-vmangos.json"),
            "cmangos=" + base_src, "pfquest=" + os.path.join(tmp, "src-pfquest.json"))
        m = json.load(open(os.path.join(tmp, "merged.json")))
        rep = json.load(open(os.path.join(tmp, "report.json")))
        check("merge keeps entries every source has", all(k in m["npc"] for k in ("100", "300", "99999", "777") if k != "777" or "777" in json.load(open(base_src))["npc"]))
        check("merge: Forever level wins", m["npc"]["100"][2] == 12)
        check("merge: Forever-only npc kept", m["npc"]["99999"][0] == "Skyborne Scout")
        check("merge: drop rate from sources with a rate", next(c for s, c in m["drop"]["5523"] if s == 100) > 0)
        check("merge: drop only pfQuest knows", any(s == 101 for s, _ in m["drop"]["5523"]))
        check("merge: source mask", m["src"]["npc"]["100"] & 1 == 1)
        check("merge report", rep["forever_only"]["npc"] >= 1 and "npc.minLv" in rep["conflicts"])
        check("report markdown", os.path.exists(os.path.join(tmp, "report.md")))
    # ---- AllTheThings preprocessor (Forever build: classic tags on, later expansions off)
    sys.path.insert(0, os.path.join(ROOT, "tools", "att"))
    from preprocess import preprocess, evaluate
    check("att: #if FOREVER on, AFTER TBC off", evaluate("FOREVER") and not evaluate("AFTER TBC") and evaluate("BEFORE 7.3.0"))
    check("att: NOT ANYCLASSIC off", not evaluate("NOT ANYCLASSIC"))
    pp = preprocess("a\n-- #if AFTER WRATH\nb\n-- #else\nc\n-- #endif\nd").split("\n")
    check("att: preprocess keeps the active branch and line numbers", pp == ["a", "", "", "", "c", "", "d"])
    run("tools/import_att.py", os.path.join(HERE, "fixtures", "att.json"), os.path.join(tmp, "src-att.json"))
    at = json.load(open(os.path.join(tmp, "src-att.json")))
    check("att: quest giver + level + reward + drop", at["qg"]["794"] == ["c3145"] and at["quest"]["794"][2] == 5
          and at["rew"]["4921"] == [794] and at["drop"]["4859"] == [[3183, 0]] and at["spz"]["c3145"] == {"1411": [428, 690]})
    # ---- Forever client tables
    run("tools/import_client.py", os.path.join(HERE, "fixtures", "client"), os.path.join(tmp, "src-client.json"))
    cl = json.load(open(os.path.join(tmp, "src-client.json")))
    check("client: item row (name, quality, reqLevel, ilvl, class)", cl["item"]["5523"][:5] == ["Small Barnacled Clam", 1, 7, 10, 0])
    check("client: item without a search name keeps class/icon", cl["item"]["9000"][4] == 7 and cl["item"]["9000"][7] == 134000)
    check("client: reputation needed for an item (faction, standing)", cl["item"]["99001"][12:14] == [609, 5])
    check("client: flight master", cl["taxi"]["1"][0] == "Northshire Abbey" and cl["taxi"]["1"][1] == 0)
    if exe:
        lj, sj = os.path.join(tmp, "legacy.json"), os.path.join(tmp, "spf.json")
        subprocess.run([exe, "tools/lua/export.lua", "ns", lj, os.path.join(HERE, "fixtures", "extra", "legacy.lua")], check=True, cwd=ROOT)
        subprocess.run([exe, "tools/lua/export.lua", "ns", sj, os.path.join(HERE, "fixtures", "extra", "spf.lua")], check=True, cwd=ROOT)
        run("tools/import_extra.py", "legacy", lj, os.path.join(tmp, "src-legacy.json"))
        run("tools/import_extra.py", "spf", sj, os.path.join(tmp, "src-spf.json"))
        lg = json.load(open(os.path.join(tmp, "src-legacy.json")))
        sp = json.load(open(os.path.join(tmp, "src-spf.json")))
        check("legacy: rewards + exploration outlines", lg["legacy"]["rewards"]["684"] is True and "1411" in lg["explore"])
        check("spf: travel tables", sp["spf"]["TaxiNodes"]["2"]["name"] == "Stormwind" and "Portals" in sp["spf"])
        # client item fields win the vote (Forever source first)
        run("tools/merge.py", "--out", os.path.join(tmp, "m2.json"), "client=" + os.path.join(tmp, "src-client.json"),
            "questie=" + os.path.join(tmp, "src-questie.json"), "att=" + os.path.join(tmp, "src-att.json"),
            "legacy=" + os.path.join(tmp, "src-legacy.json"), "spf=" + os.path.join(tmp, "src-spf.json"))
        m2 = json.load(open(os.path.join(tmp, "m2.json")))
        check("merge: client item row wins and is 14 columns", m2["item"]["5523"][2] == 7 and len(m2["item"]["5523"]) == 14)
        check("merge: pass-through tables", "1" in m2["taxi"] and "rewards" in m2["legacy"] and "TaxiNodes" in m2["spf"])
    # ForeverDB's own collector (DBCollectorData): batches add up, a hub's relayed senders count as recordings
    # of their own, vendor rows from several recordings make one list, services add to nsvc
    dcol = os.path.join(tmp, "dbc"); os.makedirs(dcol)
    shutil.copy(os.path.join(HERE, "rec1.lua"), dcol)
    shutil.copy(os.path.join(HERE, "dbc1.lua"), os.path.join(dcol, "dbc-0de876f5e912-e1.lua"))
    shutil.copy(os.path.join(HERE, "dbc2.lua"), os.path.join(dcol, "dbc-0de876f5e912-e2.lua"))
    dkeep, dinc, dcmb = os.path.join(tmp, "dbc-keep"), os.path.join(tmp, "dbc-incoming"), os.path.join(tmp, "dbc-combed")
    run("tools/build.py", "--base", os.path.join(tmp, "base.json"), "--collected", dcol, "--keep", dkeep, "--incoming", dinc,
        "--out", os.path.join(tmp, "dbc0.json"))
    check("collector: nothing from DBCollector before the comb", "4242" not in json.load(open(os.path.join(tmp, "dbc0.json")))["npc"])
    run("tools/comb.py", "--incoming", dinc, "--db", os.path.join(tmp, "dbc0.json"), "--out", dcmb,
        "--report", os.path.join(tmp, "dbc-COMB.md"), "--json", os.path.join(tmp, "dbc-comb.json"))
    for _ in range(2):          # twice: a kept batch read again doesn't count twice
        run("tools/build.py", "--base", os.path.join(tmp, "base.json"), "--collected", dcol, "--keep", dkeep, "--incoming", dinc,
            "--combed", dcmb, "--out", os.path.join(tmp, "dbc.json"))
    dj = json.load(open(os.path.join(tmp, "dbc.json")))
    check("collector: creature added", dj["npc"]["4242"][0] == "Collector Crab")
    check("collector: batches add up, a carried collector counts once, an uploader's carried copy is left out (4 + 10 + 6 kills, 10 drops)",
          [4242, 5000] in dj["drop"]["5523"])
    check("collector: vendor rows from every recording", dj["vp"]["200"]["7000"][:2] == [55, 1] and dj["vp"]["200"]["8001"][:2] == [9, 1]
          and dj["vp"]["200"]["5523"][:2] == [125, 5])
    check("collector: gossip hand-over kept for a known npc + item, unknown npc / bad key left out",
          dj.get("gift", {}).get("c200") == [5523] and "c999999" not in dj.get("gift", {}) and "x1" not in dj.get("gift", {}))
    check("collector: services added", "r" in dj["nsvc"].get("200", dj["nsvc"].get(200, "")) and "v" in dj["nsvc"]["4242"])
    check("collector: working lists and unknown relay tables left out",
          all("pend" not in json.load(open(os.path.join(dinc, f))) and "rpend" not in json.load(open(os.path.join(dinc, f))) and "junk" not in json.load(open(os.path.join(dinc, f)))
              for f in os.listdir(dinc)))
    audit_checks(tmp, check)
    feature_checks(tmp, check)
    sys.exit(0 if ok else 1)


def audit_checks(tmp, check):
    """fixes from the audit of 2026-12-13 (each test failed before its fix)"""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build as B, comb as CB, fetch_uploads as FU, economy as EC, import_locales as IL
    d = os.path.join(tmp, "audit"); os.makedirs(d)
    # 1. an upload (dbc-*) is read as DBCollectorData only - a second block can't skip the checkup
    up = os.path.join(d, "up"); os.makedirs(up)
    open(os.path.join(up, "dbc-uaaaaaaaaaaaaxbbbbbb-e1.lua"), "w").write(
        'DBCollectorData = {\n\t["id"] = "bbbbbbbbbbbb",\n\t["npc"] = { [5] = {"A", 1, 1, 0, 0} },\n}\n'
        'CommandCenterCollect = {\n\t["npc"] = { [6] = {"Sneaky", 1, 1, 0, 0} },\n}\n')
    recs = B.load_recordings([up])
    check("audit: an upload's second block (CommandCenterCollect) is not read", [r[1] for r in recs] == ["DBCollectorData"])
    check("audit: fetch_uploads / the server refuse a second top-level block",
          FU.other_blocks('DBCollectorData = {\n}\nQuesticusCollect = {}\n') and not FU.other_blocks('DBCollectorData = {\n\t["a"] = 1,\n}\n'))
    # 2. relay keys must be a collector id; a broken relay or a broken file doesn't stop anything
    open(os.path.join(up, "dbc-uaaaaaaaaaaaaxcccccc-e1.lua"), "w").write(
        'DBCollectorData = {\n\t["id"] = "cccccccccccc",\n\t["relay"] = {\n\t\t["x/dbc-16d32a1151c7-e9"] = { ["npc"] = { [7] = {"T", 1, 1, 0, 0} } },'
        '\n\t\t["dddddddddddd"] = { ["npc"] = { [8] = {"R", 1, 1, 0, 0} } },\n\t},\n}\n')
    open(os.path.join(up, "dbc-uaaaaaaaaaaaaxeeeeee-e1.lua"), "w").write('DBCollectorData = {\n\t["relay"] = "oops",\n\t["id"] = "eeeeeeeeeeee",\n}\n')
    open(os.path.join(up, "dbc-uaaaaaaaaaaaaxffffff-e1.lua"), "w").write('DBCollectorData = {\n\t["a"] = ,\n}\n')
    recs = B.load_recordings([up])
    names = sorted(os.path.basename(r[0]) for r in recs)
    check("audit: a relay key that isn't a collector id is dropped, a good one kept",
          "dbc-relay-dddddddddddd.lua" in names and not any("16d32a1151c7" in n for n in names))
    check("audit: a relay that isn't a table and a file that can't be read are skipped, not fatal",
          any("eeeeee" in n for n in names) and not any("ffffff" in n for n in names))
    # 3. high_water: rows are replaced by the newest snapshot, spots still add up, string sets still add up
    hw = B.high_water({"vend": {"2116": {"1200": [82, 1]}}, "npc": {"5": ["Kaltunk", 20, 20, 0, 5]},
                       "sp": {"c:5": {"1411": [1, 2]}}, "walls": {"0": {"w": {"n": [1, 2, 3, 4], "t": 1}}}, "q": {"1": ["a"]}},
                      {"vend": {"2116": {"1200": [73, 1]}}, "npc": {"5": ["Kaltunk the Elder", 20, 22, 0, 5]},
                       "sp": {"c:5": {"1411": [3, 4]}}, "walls": {"0": {"w": {"n": [5, 6, 7, 8], "t": 2}}}, "q": {"1": ["b"]}})
    check("audit: high_water replaces a vendor row and an npc row with the newest",
          hw["vend"]["2116"]["1200"] == [73, 1] and hw["npc"]["5"] == ["Kaltunk the Elder", 20, 22, 0, 5])
    check("audit: high_water still adds spots, replaces a redrawn wall, keeps a string set",
          hw["sp"]["c:5"]["1411"] == [1, 2, 3, 4] and hw["walls"]["0"]["w"] == {"n": [5, 6, 7, 8], "t": 2} and hw["q"]["1"] == ["a", "b"])
    f1, f2 = {"froute": {"1:2:1": {"i": 0, "del": True, "t": 2}}}, {"froute": {"1:2:1": {"i": 0, "n": [1, 2, 0, 3, 4, 0], "t": 3}}}
    check("review: a hand-set loop saved again after it was removed isn't removed any more, in either order",
          B.high_water(f1, f2) == f2 and B.high_water(f2, f1) == f2)
    # 4. comb: one sync-app user is one sender; relayed copies count as one between them and are never trusted
    check("audit: sender of a sync-app upload is its user, whatever the collector id",
          CB.sender_of("dbc-u93a104862ccex45yfhg-e1.DBCollectorData") == CB.sender_of("dbc-u93a104862ccexzzzzzz-e3.DBCollectorData") == "u93a104862cce"
          and CB.sender_of("dbc-relay-kzlo9t3xyoef.DBCollectorData") == "relay-kzlo9t3xyoef")
    c = CB.Comb({"npc": {}}, {"combtrust": ["relay-kzlo9t3xyoef", "u93a104862cce"]})
    k = c.unusual("ftime", "1>2", 60, "relay-aaaaaaaaaaaa"); c.unusual("ftime", "1>2", 60, "relay-bbbbbbbbbbbb")
    check("audit: two relay ids from one upload don't confirm an entry; a direct sender + a relay do",
          not c.ok_vote(k, "relay-aaaaaaaaaaaa") and (c.unusual("ftime", "1>2", 60, "u111111111111") and c.ok_vote(k, "u111111111111")))
    check("audit: a relayed copy is never trusted, even with a trusted id", not c.trusted("relay-kzlo9t3xyoef") and c.trusted("u93a104862cce"))
    # 5. a collector's relayed copy is left out when its own upload is there (comb and build)
    combed = [("x/dbc-relay-kzlo9t3xyoef.DBCollectorData.json", "DBCollectorData", {"loot": {}}),
              ("x/dbc-u526e7d695fadxkzlo9t-e1.DBCollectorData.json", "DBCollectorData", {"id": "kzlo9t3xyoef", "loot": {}})]
    check("audit: build drops a combed relayed copy of a collector that uploads itself",
          [os.path.basename(r[0]) for r in B.drop_relayed_uploaders(combed)] == ["dbc-u526e7d695fadxkzlo9t-e1.DBCollectorData.json"])
    out, _, _ = CB.Comb({"npc": {}}, {}).run([(os.path.basename(n), v, dd) for n, v, dd in combed])
    check("audit: the checkup drops it too", out.get("dbc-relay-kzlo9t3xyoef.DBCollectorData.json") is None
          and "dbc-u526e7d695fadxkzlo9t-e1.DBCollectorData.json" in out)
    # 6. trust needs the full id once combtrustFull is filled in
    check("audit: fetch_uploads trust tag - full id listed: u, only the first 12 characters: v, list empty: u (and noted)",
          FU.trust_tag("93a104862cce" + "0" * 8, ["u93a104862cce"], {"u93a104862cce" + "0" * 8}) == "u"
          and FU.trust_tag("93a104862cce" + "1" * 8, ["u93a104862cce"], {"u93a104862cce" + "0" * 8}) == "v"
          and FU.trust_tag("93a104862cce" + "1" * 8, ["u93a104862cce"], set()) == "u"
          and FU.trust_tag("111111111111" + "1" * 8, ["u93a104862cce"], set()) == "u"
          and not c.trusted(CB.sender_of("dbc-v93a104862ccexabcdef-e1")))
    # 7. Drop Tables: nyi items and duplicate rows stay out of skinning; one kill isn't a new 100% drop
    db = {"npc": {}, "nyi": {"i9999": 1}, "skin": {2318: [[4444, 5000]]}}
    B.droptables_tables(db, {"mobs": {"4444": {"name": "Crab", "skins": {"skinned": 30, "items": {"2318": {"drops": 24}, "9999": {"drops": 3}}}}}})
    check("audit: Drop Tables skinning - one row per npc (enough corpses replace the rate), never-in-game items left out",
          db["skin"][2318] == [[4444, 8000]] and 9999 not in db["skin"])
    # 8. apply_fixes doesn't put back a recorded spot that a player removed
    fx = os.path.join(d, "fixes.json"); json.dump({"spm": {"c5": {"1411": [500, 500]}}}, open(fx, "w"))
    db = {"spm": {}, "spw": {}}
    B.apply_fixes(db, fx, {"c:5": {"1411": [100, 100, 700, 700]}}, {"c5": [{"m": 1411, "mx": 102, "my": 99}]})
    check("audit: apply_fixes keeps recorded spots except ones players removed", db["spm"]["c5"][1411] == [500, 500, 700, 700])
    # 9. economy: a failed download stops the run; only "not there" starts empty
    st = EC.Store(repo="x/y")
    class R:
        def __init__(self, code, err): self.returncode, self.stderr, self.stdout = code, err, ""
    st._gh = lambda *a, **k: R(1, "release not found")
    miss = st.get("economy", "seen.json")
    st._gh = lambda *a, **k: R(1, "HTTP 502: Bad Gateway")
    try:
        st.get("economy", "seen.json"); failed = False
    except RuntimeError:
        failed = True
    check("audit: economy - a missing file is empty, a failed download stops the run", miss is None and failed)
    # 10. import_locales: a failed fetch is remembered (the importers then exit without writing)
    src = IL.Source("1.0.0.1", os.path.join(d, "cache"))
    import urllib.request as UR
    real = UR.urlopen
    def boom(*a, **k):
        raise OSError("down")
    UR.urlopen = boom
    import time as T
    sleep = T.sleep; T.sleep = lambda s: None
    try:
        got = src.rows("ItemSparse", "enUS")
    finally:
        UR.urlopen = real; T.sleep = sleep
    check("audit: a table that can't be fetched is noted as failed (not 'not in this client')", got is None and src.failed == ["ItemSparse.enUS"])

    # --- independent review, round 1 ---
    # R1-1: other players' names only fill a missing name (a German client's "Seidenstoff" never replaces "Silk Cloth")
    own = ("recorded/rec-16d32a1151c7.json", "CommandCenterCollect", {"item": {"4306": ["Silk Cloth", 1]}})
    de = ("combed/dbc-u9d49447a6009x6dbsmk-e1.json", "DBCollectorData", {"item": {"4306": ["Seidenstoff", 1], "4338": ["Magiestoff", 1], "9": ["Neu", 1]},
                                                                      "npc": {"15684": ["Auktionator Tricket", 1, 1, 0, 0]}})
    agg = B.merge_recordings([own, de], {de[0]})
    base = {"item": {"4306": ["Silk Cloth", 1, 1], "4338": ["Mageweave Cloth", 1, 1]}, "npc": {"15684": ["Auctioneer Tricket", None, 1, 1, 0]}}
    db = B.build(base, agg)
    check("audit R1: other players' names never replace a name (own or the sources')",
          db["item"][4306][0] == "Silk Cloth" and db["item"][4338][0] == "Mageweave Cloth" and db["npc"][15684][0] == "Auctioneer Tricket")
    check("audit R1: other players' names still fill a name nobody had", db["item"][9][0] == "Neu")
    agg = B.merge_recordings([de, own], {de[0]})          # order doesn't matter: own still wins
    check("audit R1: our own recorded name wins whatever the order", agg["item"][4306][0] == "Silk Cloth")
    # R2-A: a source's placeholder name is filled by other players; a real rename needs two players (and isn't a translation)
    def oth(name, recs):
        return ("combed/%s.json" % name, "DBCollectorData", recs)
    p1 = oth("dbc-u111111111111xaaaaaa-e1", {"npc": {"271867": ["Pachimari", 1, 1, 0, 0], "3571": ["Dolanaar Sentinel", 1, 1, 0, 0]},
                                              "item": {"4306": ["Seidenstoff", 1], "90": ["Raider's Cloak of Spirit", 2]}})
    p2 = oth("dbc-u222222222222xbbbbbb-e1", {"npc": {"3571": ["Dolanaar Sentinel", 1, 1, 0, 0]},
                                              "item": {"4306": ["Seidenstoff", 1], "90": ["Raider's Cloak of Spirit", 2]}})
    p3 = oth("dbc-u333333333333xcccccc-e1", {"npc": {"6046": ["Gozwin Halfsprocket", 1, 1, 0, 0], "8479": ["Velarok Windblade", 1, 1, 0, 0]}})
    base2 = {"npc": {"271867": ["Unknown", None, 1, 1, 0], "3571": ["Teldrassil Sentinel", None, 1, 1, 0],
                     "6046": ["[UNUSED] Gozwin Vilesprocket", None, 1, 1, 0], "8479": ["Kalaran Windblade", None, 1, 1, 0]},
             "item": {"4306": ["Silk Cloth", 1, 1], "90": ["Raider's Cloak", 2, 1]},
             "loc": {"deDE": {"item": {"4306": "Seidenstoff"}}}}
    db = B.build(base2, B.merge_recordings([p1, p2, p3], {p1[0], p2[0], p3[0]}))
    check("audit R2: a placeholder name ('Unknown', '[UNUSED] ...') is filled by another player's name",
          db["npc"][271867][0] == "Pachimari" and db["npc"][6046][0] == "Gozwin Halfsprocket")
    check("audit R2: a real rename needs two players", db["npc"][3571][0] == "Dolanaar Sentinel" and db["npc"][8479][0] == "Kalaran Windblade")
    check("audit R2: never a translation or a random-suffix copy, even from two players",
          db["item"][4306][0] == "Silk Cloth" and db["item"][90][0] == "Raider's Cloak")
    # R3: a placeholder is filled with the name most players gave, never another language's
    r1 = oth("dbc-relay-fmh2tcimhii3", {"npc": {"500": ["Pandababy", 1, 1, 0, 0]}})
    d1 = oth("dbc-u444444444444xdddddd-e1", {"npc": {"500": ["Panda Cub", 1, 1, 0, 0]}})
    d2 = oth("dbc-u555555555555xeeeeee-e1", {"npc": {"500": ["Panda Cub", 1, 1, 0, 0]}})
    db = B.build({"npc": {"500": ["Unknown", None, 1, 1, 0]}, "loc": {"deDE": {"npc": {"500": "Pandababy"}}}},
                 B.merge_recordings([d1, d2, r1], {d1[0], d2[0], r1[0]}))
    check("audit R3: a placeholder takes the most players' name, not a relayed translation", db["npc"][500][0] == "Panda Cub")
    # R1-7: a quest marked nyi (q7741) is left out with its giver / ender
    db = B.build({"quest": {"7741": ["Praise <NYI>"], "5": ["Real"]}, "qg": {"7741": ["c10920"]}, "qe": {"7741": ["c10920"]}, "nyi": {"q7741": 1},
                  "rew": {"19065": [7741], "6": [5, 7741]}, "start": {"5555": 7741}}, B.merge_recordings([]))
    check("audit R1: nyi quests are left out (quest, giver, ender)", 7741 not in db["quest"] and 7741 not in db["qg"] and 7741 not in db["qe"] and 5 in db["quest"])
    check("audit R2: ... and no item names them as a reward or a quest it starts",
          19065 not in db["rew"] and db["rew"][6] == [5] and 5555 not in db["start"])
    # R1-5: two players carry the same collector: the newer carrier's copy wins, whatever the file names
    rd = os.path.join(d, "relay2"); os.makedirs(rd)
    open(os.path.join(rd, "dbc-uzzzzzzzzzzzzxaaaaaa-e1.lua"), "w").write(
        'DBCollectorData = {\n\t["id"] = "aaaaaaaaaaaa",\n\t["saved"] = 100,\n\t["relay"] = { ["kzlo9t3xyoef"] = { ["vend"] = { [54] = { [7] = {82, 1}, ["t"] = 100 } } } },\n}\n')
    open(os.path.join(rd, "dbc-uaaaaaaaaaaaaxbbbbbb-e1.lua"), "w").write(
        'DBCollectorData = {\n\t["id"] = "bbbbbbbbbbbb",\n\t["saved"] = 900,\n\t["relay"] = { ["kzlo9t3xyoef"] = { ["vend"] = { [54] = { [7] = {73, 1}, ["t"] = 900 } } } },\n}\n')
    rel = [v for p, var, v in B.load_recordings([rd]) if "relay-kzlo9t3xyoef" in p]
    check("audit R1: a relayed collector's newest carrier wins rows", len(rel) == 1 and rel[0]["vend"]["54"]["7"] == [73, 1])
    # R1-6: an append-only log (Questicus' route, rotated at 4,000) keeps every step
    old = {"route": {"Kay": [[1, 1], [2, 2], [3, 3]]}}
    new = {"route": {"Kay": [[2, 2], [3, 3], [4, 4]]}}
    check("audit R1: route logs keep every step across rotations", B.high_water(old, new)["route"]["Kay"] == [[1, 1], [2, 2], [3, 3], [4, 4]])
    # R1-8: the server reads a body piece by piece and stops past its limit (also without a content-length)
    import shutil, subprocess
    if shutil.which("node"):
        js = os.path.join(d, "rc.mjs")
        open(js, "w").write(
            'import fs from "fs";\nconst src = fs.readFileSync(process.argv[2], "utf8");\n'
            'const m = src.match(/async function readCapped[\\s\\S]*?\\n}\\n/)[0];\n'
            'const readCapped = eval("(" + m.replace("async function readCapped", "async function") + ")");\n'
            'const mk = (c) => new Request("http://x", { method: "POST", duplex: "half", body: new ReadableStream({ start(k) { for (const x of c) k.enqueue(new TextEncoder().encode(x)); k.close(); } }) });\n'
            'const a = await readCapped(mk(["DBCollectorData = {", "}"]), 100), b = await readCapped(mk(["a".repeat(60), "b".repeat(60)]), 100);\n'
            'console.log(a === "DBCollectorData = {}" && b === null ? "OK" : "BAD");\n')
        out = subprocess.run(["node", js, os.path.join(ROOT, "server", "src", "index.js")], capture_output=True, text=True).stdout.strip()
        check("audit R1: the server stops reading an upload past its limit (chunked too)", out == "OK")


def feature_checks(tmp, check):
    """Ivy's suggestions (2026-12-13): quest flags, gaps, recipes, gathering nodes, rares, treasures, recent drop rates,
    secrets"""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build as B, features as F, comb as CB
    place = lambda db, m, x, y, z=None: (1429, 50.0, 50.0) if m == 0 else None
    db = {
        "quest": {1: ["Breadcrumb"], 2: ["Exclusive"], 3: ["Gone"], 4: ["No giver"], 5: ["Winter Veil"], 6: ["Mage only"],
                  7: ["Horde only"], 8: ["Repeatable"], 9: ["Item starts it"]},
        "qg": {1: ["c10"], 2: ["c10"], 3: ["c10"], 5: ["c20"], 6: ["c10"], 7: ["c10"], 8: ["c10"]},
        "qe": {1: ["c10"], 2: ["c10"], 5: ["c20"], 6: ["c10"], 7: ["c10"], 8: ["c10"], 9: ["c10"]},
        "qx": {1: [None, None, None, None, None, 2], 2: [None, None, None, None, [2, 6]], 6: [None, 128], 7: [2 | 16, None],
               8: [None, None, None, None, None, None, None, None, None, None, None, None, 1], 9: [None]},
        "nyi": {"q3": 1}, "start": {500: 9}, "nevent": {20: [2]},
        "npc": {10: ["Giver", None, 5, 5, 0], 20: ["Greatfather Winter", None, 30, 30, 0], 30: ["Thuros", None, 11, 11, 4],
                40: [None, None, 1, 1, 0]},
        "spw": {"c10": [[0, 1, 1]], "c30": [[0, 5, 5, 6, 6]], "o100": [[0, 1, 1, 2, 2, 3, 3]], "o200": [[0, 9, 9]], "o400": [[0, 4, 4]]},
        "obj": {100: ["Copper Vein"], 200: ["Battered Chest"], 300: ["Quest Crate"], 400: ["Peacebloom"]},
        "item": {2770: ["Copper Ore", 1, 0, 10, 7, 7], 2447: ["Peacebloom", 1, 0, 5, 7, 9], 118: ["Minor Healing Potion", 1, 0, 5, 0, 0],
                 900: ["Quest Thing", 1, 0, 1, 12, 0], 2302: ["Boots", 1, 0, 8, 4, 2], 5083: ["Pattern: Boots", 2, 0, 11, 9, 1]},
        "odrop": {2770: [[100, 10000]], 118: [[200, 5000]], 900: [[300, 10000]], 2447: [[400, 10000]]},
        "drop": {6202: [[30, 9000]]},
        "golock": {100: 7}, "glock": {7: ["m", 1]}, "gofocus": {}, "gofish": {},
        "vend": {2302: [40]},
        "sla": {2149: [[165, 1, 40, 70, 0, 0, 1, 0]], 133: [[8, 1, 0, 0, 0, 128, 0, 0]]},
        "skt": {2149: [165, 1, 40, 55, 70]}, "smake": {2149: 2302}, "spell": {2149: {"n": "Boots", "reag": {"2318": 2}}},
        "trainer": {223: {"s": {"2149": [50, 165, 1, 0]}}}, "tspell": {}, "ieff": {5083: [[2149, 6, 0, -1, -1]]},
        "rare": {30: {"n": 3, "gap": 900}}, "area": {12: ["Elwynn Forest"]},
    }
    db["qx"][4] = [None] * 10 + [12]
    rep = F.build_all(db, place)
    qf = db["qflag"]
    check("features: quest flags (breadcrumb, exclusive, never in game, no start, event, class, faction, repeatable)",
          qf.get(1) == "b" and "x" in qf.get(2, "") and qf.get(3) == "u" and qf.get(4) == "n" and qf.get(5) == "e" and qf.get(6) == "c"
          and qf.get(7) == "H" and qf.get(8) == "p" and 9 not in qf)
    g = db["gaps"]
    check("features: gaps - no giver / ender / details / spot, never-in-game quests skipped, unnamed npcs",
          "g" in g["q4"] and "e" in g["q4"] and "x" in g["q5"] and "s" in g["q5"] and "q3" not in g and "q9" not in g or False)
    check("features: coverage report per zone", rep["zones"]["Elwynn Forest"]["quests"] == 1 and rep["totals"]["quests with a gap"] >= 2
          and "Elwynn Forest" in F.coverage_md(rep, "test"))
    r = db["recipe"].get(2149)
    check("features: recipes (skill, colours, item, reagents, trainer, recipe item); class spells left out",
          r and r["s"] == 165 and r["y"] == 40 and r["g"] == 55 and r["r"] == 70 and r["m"] == 2302 and r["re"] == {2318: 2}
          and r["t"] == [223] and r["i"] == [5083] and 133 not in db["recipe"] and db["rmade"] == {2302: [2149]})
    gn = db["gnode"]
    check("features: gathering nodes from the lock (skill) and from what they give (herb, skill unknown)",
          gn.get(100, {}).get("k") == "m" and gn[100]["sk"] == 1 and gn[100]["z"] == {1429: 3} and gn.get(400, {}).get("k") == "h"
          and gn[400]["sk"] is None)
    check("features: rares (rank 4) with sightings and drops", db["rarenpc"].get(30, {}).get("r") == 4 and db["rarenpc"][30]["n"] == 3
          and db["rarenpc"][30]["i"] == [6202] and 10 not in db["rarenpc"])
    t = db["treasure"]
    check("features: treasures - a chest yes; ore veins, herbs and quest-item crates no", 200 in t and 100 not in t and 400 not in t and 300 not in t)
    # recent drop rates: weekly tallies -> seenr (the last 4 weeks), older weeks left out
    now = 1797200000
    wk = now // 604800
    recs = [("combed/dbc-u111111111111xaaaaaa-e1.json", "DBCollectorData",
             {"lootw": {str(wk): {"c:6": {"n": 4, "i": {"2589": 2}}}, str(wk - 10): {"c:6": {"n": 9, "i": {"2589": 9}}}},
              "loot": {"c:6": {"n": 13, "i": {"2589": 11}}}})]
    agg = B.merge_recordings(recs)
    agg["_now"] = now
    out = B.build({"npc": {6: ["Kobold Vermin", None, 1, 2, 0]}, "item": {2589: ["Linen Cloth", 1]}}, agg)
    check("recent drop rates: seenr has the last 4 weeks only, seen everything", out["seenr"] == {"c6": {2589: [2, 4]}}
          and out["seen"]["c6"][2589] == [11, 13])
    # the checkup keeps recent weeks of lootw and drops old / future ones
    import time as T
    cur = int(T.time() // 604800)
    up = {"id": "aaaaaaaaaaaa", "lootw": {str(cur): {"c:6": {"n": 3, "i": {"2589": 1}}, "c:x": {"n": 1, "i": {}}},
                                          str(cur - 20): {"c:6": {"n": 3, "i": {"2589": 1}}}, str(cur + 9): {"c:6": {"n": 1, "i": {}}}}}
    cmb = CB.Comb({"npc": {"6": ["Kobold Vermin", None, 1, 2, 0]}, "item": {"2589": ["Linen Cloth", 1]}}, {})
    cmb.files = []
    out, _, _ = cmb.run([("dbc-u111111111111xaaaaaa-e1", "DBCollectorData", up)])
    lw = (list(out.values())[0] or {}).get("lootw") or {}
    check("comb: lootw keeps recent weeks (checked like loot), drops old / future weeks and bad keys",
          list(map(int, lw)) == [cur] and list(lw[cur if cur in lw else str(cur)]) == ["c:6"])
    # review round 1: Forever's faction bits, junk titles, rank spells, crates with locks, quest containers, old weeks
    d3 = {"quest": {93963: ["Exploring the Alliance"], 93739: ["Exploring the Horde"], 50: ["<UNUSED> Old"], 51: [None]},
          "qg": {93963: ["c10"], 93739: ["c10"]}, "qx": {93963: [1 << 32], 93739: [1 << 33]},
          "sla": {2018: [[164, 1, 0, 0, 0, 0, 0, 0]]}, "item": {2770: ["Copper Ore", 1, 0, 10, 7, 7], 3000: ["Key", 1, 0, 1, 13, 0],
                                                               118: ["Potion", 1, 0, 5, 0, 0]},
          "golock": {3689: 57}, "glock": {7: ["m", 1]}, "odrop": {2770: [[3689, 6000]], 3000: [[2689, 9000]], 118: [[2689, 200]]},
          "spw": {"o2689": [[0, 1, 1]], "o3689": [[0, 1, 1]]}, "obj": {3689: ["Weapon Crate"], 2689: ["Stone of Binding"]}}
    F.build_all(d3, place)
    check("review 1: Forever's own faction bits (32 Alliance, 33 Horde)", d3["qflag"].get(93963) == "A" and d3["qflag"].get(93739) == "H")
    check("review 1: <UNUSED> titles and blank rows are unobtainable, not gaps", "u" in d3["qflag"][50] and "u" in d3["qflag"][51]
          and "q50" not in d3["gaps"] and "q51" not in d3["gaps"])
    check("review 1: a profession rank spell isn't a recipe", 2018 not in d3["recipe"])
    d4 = {"quest": {1149: ["Test of Faith"], 52: ["<TEST> Thing"]}, "qg": {1149: ["c10"], 52: ["c10"]},
          "npc": {5: ["Brontus", None, 27, 27, 4], 6: ["Peacekeeper", None, 60, 60, 2]}, "nfac": {5: "AH", 6: "A"}}
    F.build_all(d4, place)
    check("review 2: 'Test of Faith' is a real quest, '<TEST> Thing' isn't", "u" not in d4["qflag"].get(1149, "") and "u" in d4["qflag"][52])
    d5 = {"quest": {308: ["Distracting Jarven"], 96087: [None], 92454: [None]}, "qg": {308: ["c1"], 96087: ["c227853"]},
          "qnoclient": {308: 1, 96087: 1}, "iinfo": {257126: [1, 1, 1, 0, 0, None, None, 93163]}, "qrep": {98830: {"59": 250}}}
    d5["quest"].update({93163: [None], 98830: [None]})
    F.build_all(d5, place)
    check("Questicus R-3: qnoclient isn't 'never in the game'; a giver without a title isn't either; no title + no giver is",
          "u" not in d5["qflag"].get(308, "") and "u" not in d5["qflag"].get(96087, "") and "u" in d5["qflag"].get(92454, ""))
    check("review of R-3: a quest the client says an item starts, or with a reputation reward, isn't 'never in the game'",
          "u" not in d5["qflag"].get(93163, "") and "n" not in d5["qflag"].get(93163, "") and "u" not in d5["qflag"].get(98830, ""))
    check("review 2: a rare friendly to both lists (killable) stays, a one-side guard goes", 5 in d4["rarenpc"] and 6 not in d4["rarenpc"])
    check("review 1: a crate with a (non-gathering) lock isn't ore; a container of a key isn't a treasure",
          3689 not in d3["gnode"] and 2689 not in d3["treasure"] and 3689 in d3["treasure"])
    old = {"id": "aaaaaaaaaaaa", "lootw": {str(cur - 30): {"c:6": {"n": 3, "i": {"2589": 1}}}}}
    cmb2 = CB.Comb({"npc": {"6": ["Kobold Vermin", None, 1, 2, 0]}, "item": {"2589": ["Linen Cloth", 1]}}, {})
    cmb2.files = []
    _, stats2, blocked2 = cmb2.run([("dbc-u222222222222xbbbbbb-e%d" % i, "DBCollectorData", old) for i in range(1, 13)])
    check("review 1: weeks that aged out aren't junk (an honest sender isn't blocked)",
          not blocked2 and all(v.get("removed", 0) == 0 for v in stats2.values()))
    # R-5 gnode clean-up: test objects, skill-0 quest objects, no spawns; skill from same-name twins
    d6 = {"obj": {1: ["Black Lotus"], 2: ["Black Lotus"], 3: ["Black Lotus"], 4: ["Tin Vein"], 5: ["Tin Vein"], 6: ["Tin Vein"],
                  7: ["Herb Node Point Check"], 8: ["Serpentbloom"], 9: ["Arcanite Lode"]},
          "golock": {1: 10, 2: 10, 4: 20, 5: 20, 6: 21, 7: 22, 8: 23, 9: 20}, "glock": {10: ["h", 300], 20: ["m", 65], 21: ["m", 1],
                                                                                         22: ["h", 1], 23: ["h", 0]},
          "odrop": {13468: [[3, 10000]]}, "item": {13468: ["Black Lotus", 1, 0, 60, 7, 9]},
          "spw": {"o%d" % i: [[0, i, i]] for i in range(1, 9)}}
    g6 = F.gather_nodes(d6, place)
    check("R-5: test objects, skill-0 quest objects and nodes with no spawn are out",
          7 not in g6 and 8 not in g6 and 9 not in g6)
    d7 = {"obj": {180166: ["Mountain Silversage"]}, "golock": {180166: 30}, "glock": {30: ["h", 280]}, "spw": {"o180166": [[309, 5, 5]]}}
    check("R-5 review: a node whose spawns are all in an instance (Zul'Gurub, no zone map) stays",
          F.gather_nodes(d7, place).get(180166, {}).get("sk") == 280)
    check("R-5: a missing skill or a stray 1 comes from the same-name nodes (marked sks)",
          g6[3]["sk"] == 300 and g6[3].get("sks") == 1 and g6[1]["sk"] == 300 and "sks" not in g6[1] and g6[6]["sk"] == 65 and g6[6].get("sks") == 1)
    # R-4 heights: merged across players, most players first; checked against the known spawns
    hz = {"c61": [(0, 100.0, 100.0, 50.0, 2, "u1"), (0, 101.0, 100.5, 50.8, 1, "u2"), (0, 300.0, 300.0, 10.0, 1, "u1")]}
    ih = F.heights(hz)
    check("R-4: ihz merges spots within 3 yd / 2 yd of height, n = players, most first",
          len(ih["c61"]) == 2 and ih["c61"][0][4] == 2 and ih["c61"][0][1] == round((100 * 2 + 101) / 3, 1) and ih["c61"][1][4] == 1)
    hc = F.height_check({"ihz": ih, "spwz": {"c61": [[0, 99, 99, 60.0]]}, "npc": {61: ["Thuros"]}})
    check("R-4: the height check finds a far spot and a spot a floor off", hc["checked"] == 2 and hc["far"] == 1 and hc["height"] == 1)
    up = {"id": "aaaaaaaaaaaa", "nav": {"hz": {"c6": [{"i": 0, "x": 10.0, "y": 10.0, "z": 5.0, "s": "floor", "n": 2, "m": 1429, "sub": "Goldshire"}],
                                            "o9": [{"i": 0, "x": 99999, "y": 0, "z": 0}], "x7": [{"i": 0, "x": 1, "y": 1, "z": 1}],
                                            "c7": [{"i": 0, "x": 900.0, "y": 900.0, "z": 5.0}]}}}
    cmb3 = CB.Comb({"npc": {"6": ["Kobold Vermin", None, 1, 2, 0], "7": ["Far One", None, 1, 2, 0]},
                    "spw": {"c6": [[0, 12, 12]], "c7": [[0, 0, 0]]}}, {})
    cmb3.files = []
    out3, _, _ = cmb3.run([("dbc-u333333333333xcccccc-e1", "DBCollectorData", CB.lift_nav(json.loads(json.dumps(up))))])
    hz3 = (list(out3.values())[0] or {}).get("hz") or {}
    check("R-4: comb keeps a good spot (with its floor details), drops impossible ones and bad keys, holds a far one",
          list(hz3) == ["c6"] and hz3["c6"][0]["sub"] == "Goldshire" and hz3["c6"][0]["n"] == 2)
    # R-7 dungeon rooms (nav.dg): checked by the comb, one sender's copies high-water, senders added, shipped at 2+ players / 3+
    dgup = {"id": "bbbbbbbbbbbb", "nav": {"dg": {
        "36": {"at": {"Mast Room": {"c657": 2, "n:Rhahk'Zor": 1, "n:Bob": 4, "o1": 0, "x9": 1, "q:Defias Pirate slain": 3},
                      "bad|cHroom": {"c1": 1}, "": {"c1": 1}},
               "go": {"Mast Room>Goblin Foundry": 2, "Mast Room": 1, "A>A": 1, "A>B>C": 1},
               "door": {"Mast Room": 1, "Mast Room\n": 1}},
        "0x": {"at": {}}, "-5": {}}}}
    cmb4 = CB.Comb({}, {})
    cmb4.files = []
    out4, _, _ = cmb4.run([("dbc-u444444444444xdddddd-e1", "DBCollectorData", CB.lift_nav(json.loads(json.dumps(dgup))))])
    dg4 = (list(out4.values())[0] or {}).get("dg") or {}
    check("R-7: comb keeps real rooms / landmarks / joins, drops escapes, empty names, bad keys, zero counts and bad map ids",
          list(dg4) == ["36"] and dg4["36"]["at"] == {"Mast Room": {"c657": 2, "n:Rhahk'Zor": 1, "n:Bob": 4, "q:Defias Pirate slain": 3}}
          and dg4["36"]["go"] == {"Mast Room>Goblin Foundry": 2} and dg4["36"]["door"] == {"Mast Room": 1})
    recs7 = [("combed/dbc-u555555555555xeeeeee-e1.DBCollectorData.json", "DBCollectorData",
              {"dg": {"36": {"at": {"Mast Room": {"c657": 2, "n:Bob": 4, "n:Rhahk'Zor": 1}}, "go": {"A>B": 1}, "door": {"Mast Room": 1}}}}),
             ("combed/dbc-u555555555555xffffff-e2.DBCollectorData.json", "DBCollectorData",
              {"dg": {"36": {"at": {"Mast Room": {"c657": 3}}, "go": {"A>B": 2}}}}),
             ("combed/dbc-u666666666666xgggggg-e1.DBCollectorData.json", "DBCollectorData",
              {"dg": {"36": {"at": {"Mast Room": {"n:Rhahk'Zor": 1, "o5": 1}}, "go": {"A>B": 1}}}})]
    agg7 = {}
    B.merge_extra(recs7, agg7)
    xdg = agg7["x"]["dg"]
    check("R-7: one sender's copies are merged with the highest count, not added up",
          xdg["36"]["at"]["Mast Room"]["c657"] == {"u555555555555": 3} and xdg["36"]["go"]["A>B"] == {"u555555555555": 2, "u666666666666": 1})
    idg = F.dungeon_learn(xdg, {"Rhahk'Zor", "Mast Room"})
    check("R-7: idg ships 3+ times or 2+ players; a name that isn't an NPC's needs 2 players; singles stay out",
          idg == {"36": {"at": {"Mast Room": {"c657": 3, "n:Rhahk'Zor": 2}}, "go": {"A>B": 3}}})
    one = {"36": {"at": {"Bobthemage was here": {"c657": {"u1": 5}, "q:Bobthemage": {"u1": 3}},
                         "Mast Room": {"q:Defias Pirate slain": {"u1": 4}, "c1": {"u1": 3}}},
                  "go": {"Mast Room>join discord.gg/x": {"u1": 5}, "Mast Room>Goblin Foundry": {"u1": 3}},
                  "door": {"Bobthemage": {"u1": 3}, "Mast Room": {"u1": 3}}}}
    idg1 = F.dungeon_learn(one, {"Mast Room", "Goblin Foundry"})
    check("review: one player's texts (rooms, joins, objectives) ship only when they're names the game has",
          idg1 == {"36": {"at": {"Mast Room": {"c1": 3}}, "go": {"Mast Room>Goblin Foundry": 3}, "door": {"Mast Room": 3}}})
    two = {"36": {"at": {"Lost Room": {"q:Some objective": {"u1": 1, "u2": 1}}}, "go": {"Lost Room>Mast Room": {"u1": 1, "u2": 1}}}}
    check("review: what 2 players sent ships whatever the text",
          F.dungeon_learn(two, set()) == {"36": {"at": {"Lost Room": {"q:Some objective": 2}}, "go": {"Lost Room>Mast Room": 2}}})
    kn = F.known_names({"npc": {1: ["Hogger"]}, "obj": {2: ["Mailbox"]}, "area": {3: ["The Deadmines", 0]},
                        "loc": {"deDE": {"area": {"3": "Die Todesminen"}, "obj": {"2": "Briefkasten"}}}})
    check("review: known names: NPCs, objects, areas in every locale", kn == {"Hogger", "Mailbox", "The Deadmines", "Die Todesminen", "Briefkasten"})
    cmb5 = CB.Comb({}, {})
    cmb5.files = []
    bad5 = {"id": "cccccccccccc", "nav": {"dg": {"36": {"at": {"Mast Room": {"c657": float("inf"), "c1": float("nan"), "c2": 1}},
                                                     "go": {"A>B": float("inf")}}}}}
    try:
        out5, _, _ = cmb5.run([("dbc-u777777777777xhhhhhh-e1", "DBCollectorData", CB.lift_nav(bad5))])
        ok5 = (list(out5.values())[0] or {}).get("dg") == {"36": {"at": {"Mast Room": {"c2": 1}}}}
    except Exception as e:
        ok5 = "comb stopped: %r" % e
    check("review: an infinite / NaN count is dropped, the checkup goes on", ok5 is True)
    class Boom(CB.Comb):
        def t_dg(self, tbl, s, st):
            raise ValueError("boom")
    cmb6 = Boom({}, {})
    cmb6.files = []
    try:
        out6, _, _ = cmb6.run([("dbc-u888888888888xiiiiii-e1", "DBCollectorData",
                                CB.lift_nav({"id": "dddddddddddd", "loot": {}, "nav": {"dg": {"36": {}}}}))])
        ok6 = True
    except Exception as e:
        ok6 = "comb stopped: %r" % e
    check("review: a table that can't be checked is left out without stopping the checkup", ok6 is True)
    check("R-7: npc names come from every locale",
          F.npc_names({"npc": {1: ["Hogger"]}, "loc": {"deDE": {"npc": {"2": "Behüter Blomberg"}}}}) == {"Hogger", "Behüter Blomberg"})
    # build crash 2026-12-15..19: a recording's XP-per-level list starting at level 7 (holes = null) stopped every build
    agg8 = {}
    try:
        B.merge_extra([("collected/qrec-16d32a1151c7.lua", "QuesticusCollect",
                        {"qinfo": {"97957": {"xl": [None, None, 270, 220], "rw": [5, None, 6]}}})], agg8)
        ok8 = agg8["x"]["qinfo"][97957]["xl"] == {3: 270, 4: 220} and agg8["x"]["qinfo"][97957]["rw"] == [5, 6]
    except Exception as e:
        ok8 = "merge_extra failed: %r" % e
    check("build: XP-per-level lists with holes (null) don't stop the build; the holes are skipped", ok8 is True)
    # R-8 (EyeKneed): a Shortest Path Forever row fixed by hand (sourced, existing keys only) + the entrance check
    fx8 = os.path.join(tmp, "fx-spf.json")
    json.dump({"spf": {"Entrances": {"3001": {"map": 1, "name": "The Shaper's Terrace", "x": -6114.7, "y": -1242.7},
                                     "36": {"map": 0, "name": "Deadmines", "x": 1, "y": 1},
                                     "999": {"map": 1, "name": "Nowhere", "x": 1, "y": 1}}, "Portals": {"1": {"x": 1}}},
               "_about_spf_Entrances_3001": "R-8", "_about_spf_Entrances_999": "x", "_about_spf_Portals_1": "x"}, open(fx8, "w"))
    d13 = {"spf": {"Entrances": {"3001": {"map": 1, "name": "The Shaper's Terrace", "x": -2108.45, "y": -437.26},
                                 "36": {"map": 0, "name": "Deadmines", "x": -11208, "y": 1681}}}}
    B.apply_fixes(d13, fx8, {}, {})
    check("R-8: fixes.json spf replaces a sourced row spf has; not without a source line, not a new key or table",
          d13["spf"]["Entrances"]["3001"]["x"] == -6114.7 and d13["spf"]["Entrances"]["36"]["x"] == -11208
          and "999" not in d13["spf"]["Entrances"] and "Portals" not in d13["spf"])
    d14 = {"umaa": {"1": [1449, 1, 490, 0, 0, 1, 1, -8433.33, -3166.67, -1000000, -5966.67, 533.33, 1000000],
                    "2": [1436, 0, 40, 0, 0, 1, 1, -12000, 0, -1e6, -10000, 2000, 1e6]},
           "dng": {"16667": ["The Shaper's Terrace", 490, [1449, 480, 60]], "1581": ["The Deadmines", 40, [1436, 425, 717]]},
           "spf": {"Entrances": {"3001": {"map": 1, "name": "The Shaper's Terrace", "x": -2108.45, "y": -437.26},
                                 "36": {"map": 0, "name": "Deadmines", "x": -10000 - 0.717 * 2000, "y": 2000 - 0.425 * 2000},
                                 "34": {"map": 0, "name": "Stormwind Stockade", "x": -10000, "y": 2000}}}}
    d14["dng"]["717"] = ["The Stockade", 34, [1436, 0, 0, [1], None, 5]]
    ec = F.entrance_check(d14)
    check("R-8: entrance check lists an entrance 1000+ yd from QuestieDB's spot (names matched without 'The', aliases)",
          ec == {"checked": 3, "far": [["3001", "The Shaper's Terrace", 4086]]})
    d14["umaa"]["3"] = [1437, 0, 1, 0, 0, 1, 1, None, 0, 0, 1, 1, 1]
    d14["dng"]["9"] = ["Odd", 1, [[1], {}, None]]
    check("review: odd umaa / dng rows don't stop the entrance check", F.entrance_check(d14)["checked"] == 3)
    dd = F.entrance_check({"umaa": d14["umaa"], "dng": d14["dng"],
                           "spf": {"Entrances": {"36": dict(d14["spf"]["Entrances"]["36"], x=-10000 - 0.717 * 2000 + 1.5)}}}, far=1)
    check("review: the inverse map conversion is exact (1.5 yd off reads 2 yd rounded)", dd == {"checked": 1, "far": [["36", "Deadmines", 2]]})
    check("R-8: the entrance check goes in COVERAGE.md", "Dungeon entrances far from QuestieDB" in F.coverage_md({"totals": {}, "zones": {}, "entrances": ec}, "t"))
    import import_base
    # R-11: XP from VMaNGOS' own column, the formula only without one; hand rewards fill holes only
    qcols = ["entry", "title", "questlevel", "minlevel", "reworreqmoney", "rewmoneymaxlevel"]
    vq = import_base.build({"quest_template": {"cols": qcols + ["rewxp"], "rows": [(8376, "Armaments of War", 60, 58, 0, 39600, 6600), (5, "No XP", 60, 58, 0, 39600, 0)]}})["qrw"]
    cq = import_base.build({"quest_template": {"cols": qcols, "rows": [(8376, "Armaments of War", 60, 58, 0, 3960)]}})["qrw"]
    check("R-11: VMaNGOS' RewXP is the XP, not its level-60 gold; cMaNGOS keeps the formula",
          vq[8376][1] == 6600 and 5 not in vq and cq[8376][1] == 6600)
    fxq = os.path.join(tmp, "fx-qrw.json")
    json.dump({"qrw": {"1": [350, 440, None, None], "2": [1, 1, None, None], "3": [1, 1], "4": [9, 9, None, None]}, "_about_qrw": "x"}, open(fxq, "w"))
    dq = {"quest": {1: ["a", 1, 1], 2: ["b", 1, 1], 3: ["c", 1, 1]}, "qrw": {2: [7, 70, None, None]}}
    B.apply_fixes(dq, fxq, {}, {})
    check("R-11: hand rewards fill a missing row, never replace one, bad rows and unknown quests are left out",
          dq["qrw"] == {1: [350, 440, None, None], 2: [7, 70, None, None]})
    dq = {"quest": {1: ["a", 1, 1], 2: ["b", 1, 1]}, "qinfo": {2: {"xb": 0}}, "qrw": {1: [77, 0, None, [5]], 2: [7, 70, None, None]}}
    B.apply_fixes(dq, fxq, {}, {})
    check("review: a quest recorded without its XP gets only the XP by hand", dq["qrw"] == {1: [77, 440, None, [5]], 2: [7, 70, None, None]})
    for rec, want in (({"m": 1, "xb": 0}, 0), ({"m": 1, "lv": 25, "xl": {"25": 0}}, 0), ({"m": 1, "lv": 25, "xl": {"40": 0}}, 440), ({"m": 1}, 440), ({"m": 1, "xb": 900}, 900), ({"xb": 0}, 0),
                      ({"m": 1, "lv": 25, "xl": {"24": 0, "25": 900}}, 900)):
        ag, dq = {}, {"quest": {1: ["a", 25, 1]}, "spw": {}}
        B.merge_extra([("collected/a.lua", "QuesticusCollect", {"qinfo": {"1": rec}})], ag)
        B.apply_extra(dq, ag["x"])
        B.apply_fixes(dq, fxq, {}, {})
        ds = {"quest": {1: ["a", 25, 1]}, "spw": {}, "qrw": {1: [5, 540, None, None]}}
        ag = {}
        B.merge_extra([("collected/a.lua", "QuesticusCollect", {"qinfo": {"1": rec}})], ag)
        B.apply_extra(ds, ag["x"])
        B.apply_fixes(ds, os.path.join(tmp, "no-such-file"), {}, {})
        check("review: ... over a source's 540 -> %d" % ({440: 540}.get(want, want)), ds["qrw"][1][1] == {440: 540}.get(want, want) and "_xp0" not in ds)
        check("review: recorded %s -> %d XP" % (json.dumps(rec), want), dq["qrw"][1][1] == want and "_xp0" not in dq and "xb0" not in dq["qinfo"][1])
    json.dump({"qrw": {"1": [350, 440, None, None]}}, open(fxq, "w"))
    dq = {"quest": {1: ["a", 1, 1]}}
    B.apply_fixes(dq, fxq, {}, {})
    check("R-11: ... and need a source line", not dq.get("qrw"))
    # R-12: timed boat rides: checked by the comb, every ride kept once over uploads and players
    T0 = 1798000000
    RC = CB.realm_code
    check("review: a realm ships as a code, never as a player's text", re.fullmatch(r"#[0-9a-f]{8}", RC("www.gold.com")) is not None and RC(RC("x")) == RC("x") != RC("y"))
    ride = lambda k, realm="Realm": {"s": (T0 + k * 1000) * 1000, "w": 1200, "m": 3, "realm": realm, "at": T0 + k * 1000 + 200}
    shipup = {"id": "eeeeeeeeeeee", "nav": {"ship": {"302": [ride(1), ride(2), dict(ride(3), s=5), dict(ride(3), w=float("inf")), dict(ride(3), m=1),
                                                         dict(ride(3), realm="a|cb"), dict(ride(3), at=T0 * 100), dict(ride(3), s=float("nan")), 7],
                                                 "999": [ride(1)], "x": [ride(1)]}}}
    real_time, CB.time.time = CB.time.time, lambda: T0 + 90000
    try:
        cmb7 = CB.Comb({"spf": {"Routes": {"302": {}}}}, {})
        cmb7.files = []
        out7, _, _ = cmb7.run([("dbc-u999999999999xjjjjjj-e1", "DBCollectorData", CB.lift_nav(shipup))])
        got7 = (list(out7.values())[0] or {}).get("ship")
        check("R-12: comb keeps real rides on known routes, drops impossible times / realms / routes", got7 == {"302": [dict(ride(1), realm=RC("Realm")), dict(ride(2), realm=RC("Realm"))]})
        agg12 = {}
        B.merge_extra([("combed/dbc-u555555555555xeeeeee-e1.DBCollectorData.json", "DBCollectorData", {"ship": {"302": [ride(2), ride(1)]}}),
                       ("combed/dbc-u555555555555xffffff-e2.DBCollectorData.json", "DBCollectorData", {"ship": {"302": [ride(2), ride(5)]}}),
                       ("combed/dbc-u666666666666xgggggg-e1.DBCollectorData.json", "DBCollectorData", {"ship": {"302": {"1": ride(2, "Other")}, "bad": 3}})], agg12)
        d12s = {"spw": {}}
        B.apply_extra(d12s, agg12["x"])
        check("R-12: rides of every upload and player add up, each once, oldest first",
              [(r[3], r[0] // 1000 - T0) for r in d12s["shipobs"]["302"]] == [(RC("Realm"), 1000)] + sorted([(RC("Other"), 2000), (RC("Realm"), 2000)], key=lambda v: v[0]) + [(RC("Realm"), 5000)]
              or d12s["shipobs"]["302"][0][0] == ride(1)["s"] and len(d12s["shipobs"]["302"]) == 4)
        many = {"ship": {"302": [dict(ride(1), s=(T0 + k) * 1000) for k in range(120)] * 2}}
        cmb8 = CB.Comb({"spf": {"Routes": {"302": {}}}}, {})
        cmb8.files = []
        out8, _, _ = cmb8.run([("dbc-u999999999999xjjjjjj-e1", "DBCollectorData", many)])
        check("review: every ride of a player's added-up uploads is kept, each once", len(list(out8.values())[0]["ship"]["302"]) == 120)
    finally:
        CB.time.time = real_time
    check("R-12: a newer snapshot (the player's last 20) adds its rides to the older ones",
          B.high_water({"ship": {"302": [ride(1), ride(2)]}}, {"ship": {"302": [ride(2), ride(3)]}}) == {"ship": {"302": [ride(1), ride(2), ride(3)]}})
    check("R-12: COVERAGE.md counts the rides", "| 302 | 4 | 2 |" in F.coverage_md({"totals": {}, "zones": {}, "ships": {"302": [4, 2]}}, "t"))
    check("review: a new ride alone isn't a new database", B.digest({"a": 1, "shipobs": {"302": [1]}}) == B.digest({"a": 1, "shipobs": {}}) != B.digest({"a": 2}))
    # R-13: a wrong side off wild creatures, only while the source still says it
    json.dump({"nfacDrop": {"5": "H", "6": "A", "7": "A"}, "_about_nfacDrop": "x"}, open(fxq, "w"))
    dn = {"nfac": {5: "H", 6: "AH"}}
    B.apply_fixes(dn, fxq, {}, {})
    check("R-13: nfacDrop takes that side off, another value stays", dn["nfac"] == {6: "AH"})
    # R-14: who is really there
    ch = lambda n: "%010x" % n
    navup = {"id": "abababababab", "nav": {
        "npcok": {"c5": [[0, 100, 200, 1], [0, 1, 2], [0, float("inf"), 2], "x"], "c999": [[0, 1, 1]], "bad": [[0, 1, 1]]},
        "npcmiss": {"c5": {"0:100:200": {ch(1): T0, "Bobthemage": T0, ch(2): 5, ch(3): float("nan")}, "junk": {ch(1): T0}}, "f7": {"0:5:5": {ch(1): T0}},
                    "f8": {"0:5:5": {ch(1): T0}}, "c999": {"0:1:1": {ch(1): T0}}},
        "nspawn": {"c5": [{"i": 0, "x": 140, "y": 200, "t": T0, "m": 1, "mx": 800, "my": 860}, {"i": 0, "x": 5000, "y": 5000, "m": 1, "mx": 13, "my": 13}, {"i": 0, "x": None, "y": 1}],
                   "o5": [{"i": 0, "x": 1, "y": 1}]}}}
    navup2 = {"id": "cdcdcdcdcdcd", "nav": {"nspawn": {"c5": [{"i": 0, "x": 5022, "y": 4985}]}}}
    dbn = {"npc": {"5": ["A"]}, "taxi": {"7": ["F", 0, 5, 5]}, "spw": {"c5": [[0, 100, 200, 5000, 5000]]}, "spwz": {"c5": [[0, 100, 200, 9]]},
           "umaa": {"1": [1, 0, 1, 0, 0, 1, 1, 0, 0, -9, 1000, 1000, 9]}}
    real_time, CB.time.time = CB.time.time, lambda: T0 + 90000
    try:
        def combed(*ups):
            c = CB.Comb(dbn, {})
            c.files = []
            return list(c.run([("dbc-u%012dxjjjjjj-e1" % n, "DBCollectorData", CB.lift_nav(json.loads(json.dumps(u)))) for n, u in enumerate(ups)])[0].values())
        one = combed(navup)[0]
        check("R-14: comb keeps known NPCs / flight points, real spots, character codes (no names) and possible times",
              one["npcok"] == {"c5": [[0, 100, 200, 1], [0, 1, 2]]} and one["npcmiss"] == {"c5": {"0:100:200": {ch(1): T0}}, "f7": {"0:5:5": {ch(1): T0}}})
        check("R-14: a new spot near a known one passes; a far one waits for a second player",
              [p["x"] for p in one["nspawn"]["c5"]] == [140] and [p["x"] for p in combed(navup, navup2)[0]["nspawn"]["c5"]] == [140, 5000])
        two = combed(navup, navup2)[0]["nspawn"]["c5"]
        check("review: a map spot that isn't where x / y is, is left out", two[0]["mx"] == 800 and "mx" not in two[1])
        far2 = lambda x, y: {"id": "e%011d" % x, "nav": {"nspawn": {"c5": [{"i": 0, "x": x, "y": y}]}}}
        check("review: two finds count together only within 30 yd, across any grid line, negative too",
              combed(far2(3001, 3001), far2(3059, 3059)) == [None, None] or not any((c or {}).get("nspawn") for c in combed(far2(3001, 3001), far2(3059, 3059)))
              and all((c or {}).get("nspawn") for c in combed(far2(2999, -3010), far2(3015, -2990))))
        newer = {"id": "f00000000000", "nav": {"npcok": dict({"c%d" % (900 + n): [[0, 1, 1]] for n in range(40)}, c5=[[0, 100, 200, 1]])}}
        c14 = CB.Comb(dbn, {})
        c14.files = []
        o14, _, bl14 = c14.run([("dbc-u%012dxjjjjjj-e1" % 5, "DBCollectorData", CB.lift_nav(newer))])
        check("review: NPCs newer than the database are no junk: the sender isn't blocked", not bl14 and list(o14.values())[0]["npcok"] == {"c5": [[0, 100, 200, 1]]})
        # the whole way: three characters of two players found nobody, a third player saw him
        ups = [{"id": "a%011d" % n, "nav": {"npcmiss": {"c5": {"0:100:200": {ch(n * 10 + k): T0 for k in range(2)}}}}} for n in (1, 2)]
        saw = {"id": "a%011d" % 3, "nav": {"npcok": {"c5": [[0, 103, 201, 1]]}}}
        def whole(*u):
            a = {}
            B.merge_extra([("combed/dbc-u%012dxjjjjjj-e1.DBCollectorData.json" % n, "DBCollectorData", d) for n, d in enumerate(combed(*u))], a)
            return F.presence(json.loads(json.dumps(dbn)), a["x"], None, T0 + 86400)
        check("review: from the upload to the table: marks alone take him out, one sighting keeps and confirms him",
              whole(*ups) == ({"c5": [[0, 100, 200]]}, {}) and whole(*ups, saw) == ({}, {"c5": [[0, 100, 200]]}))
    finally:
        CB.time.time = real_time
    um = {"1": [77, 0, 1, 0, 0, 1, 1, 0, 0, -9, 1000, 1000, 9]}
    base14 = {"spw": {"c1": [[0, 100, 100, 900, 900]], "c4": [[0, 100, 100]], "c6": [[0, 100, 100]]}, "spm": {"c2": {"77": [500, 500]}}, "umaa": um,
              "nevent": {4: [1]}, "taxi": {"7": ["F", 0, 300, 300]}, "nsvc": {9: "f"}, "ihz": {}}
    marks = lambda spot, *who: {spot: {ch(c): [t, {s}] for c, t, s in who}}
    full = ((1, T0, "a"), (2, T0, "a"), (3, T0, "b"))
    def pres(miss, **kw):
        return F.presence(base14, dict({"npcmiss": miss}, **{k: v for k, v in kw.items() if k != "sp"}), kw.get("sp"), T0 + 86400)
    check("R-14: gone = 3 characters of 2 players at a spot of the database (world or map), only that spot",
          pres({"c1": marks((0, 105, 95), *full), "c2": marks((0, 500, 500), *full)})[0] == {"c1": [[0, 100, 100]], "c2": [[0, 500, 500]]})
    check("R-14: ... not with 2 characters, one player, marks over 60 days old, relayed copies only, an event NPC or an unknown spot",
          pres({"c1": marks((0, 100, 100), *full[:2]), "c4": marks((0, 100, 100), *full), "c6": marks((0, 400, 100), *full)})[0] == {}
          and pres({"c1": marks((0, 100, 100), *[(c, t, "a") for c, t, _ in full])})[0] == {}
          and pres({"c1": marks((0, 100, 100), *full[:2], (3, T0 - 61 * 86400, "b"))})[0] == {}
          and pres({"c1": marks((0, 100, 100), (1, T0, "relay-1"), (2, T0, "relay-2"), (3, T0, "relay"))})[0] == {})
    m1 = {"c1": marks((0, 100, 100), *full)}
    check("R-14: one sighting beats every mark: npcok near / far, where players stood, a new spawn, a map spot",
          all(pres(m1, **k)[0] == {} for k in ({"npcok": {"c1": [(0, 130, 100, True, "z")]}}, {"npcok": {"c1": [(0, 170, 100, False, "z")]}},
                                               {"hz": {"c1": [(0, 110, 100, 5, 1, "z")]}}, {"nspawn": {"c1": [{"i": 0, "x": 110, "y": 100}]}},
                                               {"sp": {"c:1": {77: [900, 900]}}}))
          and pres(m1, npcok={"c1": [(0, 170, 100, True, "z")]})[0] == {"c1": [[0, 100, 100]]} and pres(m1, npcok={"c1": [(1, 100, 100, True, "z")]})[0] != {})
    check("R-14: a flight point goes the same way; any flight master seen there keeps it",
          pres({"f7": marks((0, 300, 300), *full)})[0] == {"f7": [[0, 300, 300]]} and pres({"f7": marks((0, 300, 300), *full)}, npcok={"c9": [(0, 310, 300, True, "z")]})[0] == {})
    base14["ihz"] = {"c6": [[0, 100, 100, 5, 1]]}
    check("R-14: npcok ships the database's spots somebody saw him at, not those ihz has",
          pres({}, npcok={"c1": [(0, 160, 100, False, "z")], "c6": [(0, 100, 100, True, "z")], "c2": [(0, 510, 500, True, "z")]})[1] == {"c1": [[0, 100, 100]], "c2": [[0, 500, 500]]})
    ag = {}
    B.merge_extra([("combed/dbc-u111111111111xaaaaaa-e%d.DBCollectorData.json" % n, "DBCollectorData",
                    {"npcmiss": {"c1": {"0:100:100": {ch(1): T0 + n}}}, "npcok": {"c1": [[0, 1, 2], {"1": 0, "2": 3, "3": 4, "4": 1}]}}) for n in (1, 2)], ag)
    check("R-14: build reads marks (newest time, one sender) and sightings, list or dict",
          ag["x"]["npcmiss"] == {"c1": {(0, 100, 100): {ch(1): [T0 + 2, {"u111111111111"}]}}} and [e[:4] for e in ag["x"]["npcok"]["c1"]] == [(0, 1.0, 2.0, False), (0, 3.0, 4.0, True)] * 2)
    base14["ihz"] = {}
    check("review: what confirms a spot also ships as confirmed: where players stood, new spawns, map spots, a shop with one spot",
          pres({}, hz={"c1": [(0, 110, 100, 5, 1, "z")]}, nspawn={"c1": [{"i": 0, "x": 890, "y": 900}]}, sp={"c:2": {77: [500, 500]}}, vendx={6: {}, 1: {}})[1]
          == {"c1": [[0, 100, 100], [0, 900, 900]], "c2": [[0, 500, 500]], "c6": [[0, 100, 100]]}
          and pres({"c6": marks((0, 100, 100), *full)}, vendx={6: {}})[0] == {})
    check("review: somebody seen right on a flight point keeps it", pres({"f7": marks((0, 300, 300), *full)}, npcok={"c1": [(0, 305, 300, True, "z")]})[0] == {}
          and pres({"f7": marks((0, 300, 300), *full)}, npcok={"c1": [(0, 302, 300, False, "z")]})[0] != {})
    check("review: a shop recorded somewhere else doesn't vouch for the old spot",
          pres({"c6": marks((0, 100, 100), *full)}, vendx={6: {}}, hz={"c6": [(0, 600, 100, 5, 1, "z")]}) == ({"c6": [[0, 100, 100]]}, {}))
    check("R-14: a sighting stays when the player's list lets go of it", len(B.high_water({"npcok": {"c1": [[0, 1, 2]]}}, {"npcok": {"c1": [[0, 5, 5, 1]]}})["npcok"]["c1"]) == 2)
    check("R-14: COVERAGE.md lists the NPCs nobody found", "| c1 | Bob | 0: 1, 2 |" in F.coverage_md({"totals": {}, "zones": {}, "npcgone": [["c1", "Bob", "0: 1, 2"]]}, "t"))
    # R-10: Questicus' daily feed
    import import_feed as IF
    day = IF.datetime.date(2026, 12, 23)
    ok_feed = {"date": "2026-12-23", "blue": [{"id": "b1", "date": "2026-12-22", "title": "T", "url": "https://a.b/c", "kind": "raid", "lines": [{"s": "World", "t": "x"}]}], "eco": []}
    alter = lambda **kw: dict(ok_feed, blue=[dict(ok_feed["blue"][0], **kw)])
    check("R-10: a sound feed passes", IF.problem(ok_feed, day) is None and IF.problem(dict(ok_feed, date="2026-12-25"), day) is None)
    check("R-10: codes in a text, other links, odd fields, a date ahead, missing parts, too long texts don't",
          all(IF.problem(f, day) for f in (alter(title="|cffff0000x"), alter(title="a\nb"), alter(url="http://a.b"), alter(url="https://a.b/\"x"), alter(x={"Bad-Key": 1}), alter(lines=[{"end": 1}]), alter(date="20261222"), dict(ok_feed, date="20261223"),
                                           dict(ok_feed, date="2026-12-26"), dict(ok_feed, date=5), {"date": "2026-12-23", "blue": []}, dict(ok_feed, eco={}),
                                           alter(title="x" * 500), alter(lines=[{"t": "x"}] * 100), dict(ok_feed, blue=[5]), [], None)))
    fa, fb = os.path.join(tmp, "feed-a.json"), os.path.join(tmp, "feed-b.json")
    def take(f, raw=None):
        open(fa, "w").write(raw if raw is not None else json.dumps(f))
        sys.argv, keep = ["x", fa, fb], sys.argv
        try:
            IF.main()
        finally:
            sys.argv = keep
        return IF.load(fb)
    old_feed = dict(ok_feed, date="2026-12-22")
    check("R-10: a newer feed is taken over; an older, broken or unreadable one keeps the last good one",
          take(old_feed)["date"] == "2026-12-22" and take(dict(ok_feed, date="2026-12-23"))["date"] == "2026-12-23" and take(old_feed)["date"] == "2026-12-23"
          and take(alter(title="|x"))["date"] == "2026-12-23" and take(None, "{not json")["date"] == "2026-12-23")
    check("R-10: the feed in the repository is sound", IF.load(os.path.join(HERE, "..", "feed", "feed.json")) is not None)
    # R-6 spawn points: hand drops (sourced; players' recordings stay), far points flagged
    fx6 = os.path.join(tmp, "fx-spdel.json")
    json.dump({"spdel": {"c436": [{"i": 0, "x": -8719, "y": -2342}, {"i": 0, "x": -8696, "y": -2349}],
                         "c255009": [{"m": 2482, "mx": 198, "my": 620}], "c9": [{"i": 0, "x": 1, "y": 1}],
                         "c10": [{"i": 0, "x": 5, "y": 5}], "c11": [{"m": 1, "mx": 100, "my": 100}]},
               "_about_spdel_c436": "T-0032", "_about_spdel_c255009": "T-0025", "_about_spdel_c10": "x", "_about_spdel_c11": "x"},
              open(fx6, "w"))
    sz = {"2482": [204, 593, 198, 620]}
    d8 = {"spw": {"c436": [[0, -9358, -3085, -8719, -2342, -8690, -2352]], "c9": [[0, 1, 1]], "c10": [[0, 5, 5], [1, 5, 5]]},
          "spm": {"c255009": sz, "c11": {"1": [100, 100]}}, "spz": {"c255009": sz, "c11": {"1": [100, 100]}},
          "_nspawn": {("w", "c10", 0, 25, 5)}}
    B.apply_fixes(d8, fx6, {"c:11": {"1": [104, 98]}}, {})
    check("R-6: spdel drops the checked points (12 yd), not the others",
          d8["spw"]["c436"] == [[0, -9358, -3085]] and d8["spm"]["c255009"] == {"2482": [204, 593]} and d8["spz"]["c255009"] == {"2482": [204, 593]})
    check("R-6: spdel needs its source line; a spot a player recorded stays (new spawn / map spot)",
          d8["spw"]["c9"] == [[0, 1, 1]] and d8["spw"]["c10"] == [[0, 5, 5], [1, 5, 5]] and d8["spm"]["c11"] == {"1": [100, 100]})
    d9 = {"spw": {"c436": [[0] + [p for k in range(18) for p in (-9380 + k, -3050)] + [-8719, -2342, -8696, -2349, -8708, -2368]],
                  "c5": [[0, 0, 0, 1000, 1000]], "c6": [[0] + [p for k in range(6) for p in (5000 + 300 * k, 0)]],
                  "c7": [[0, 0, 0, 900, 900]]},
          "spwz": {"c436": [[0] + [p for k in range(18) for p in (-9380 + k, -3050, 140)]], "c5": [[0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2]],
                   "c6": [[0] + [p for k in range(5) for p in (k, 0, 1)]], "c7": [[0] + [p for k in range(5) for p in (k, 0, 1)]]},
          "npc": {436: ["Blackrock Shadowcaster"]}}
    sf, sfx = F.far_spawns(d9, {("w", "c7", 0, 920, 900)})
    check("R-6: spfar flags a few points far from 5+ server spawns; not with fewer server spawns, a big far group or a player's point",
          sf == {"c436": [[0, -8719, -2342, -8696, -2349, -8708, -2368]]} and sfx[0][0] == "c436" and sfx[0][5] == 18)
    fx7 = os.path.join(tmp, "fx-spdel2.json")
    json.dump({"spdel": {"c12": [{"m": 1, "mx": 300, "my": 300}], "c13": [{"i": 0, "x": 100, "y": 100}]},
               "_about_spdel_c12": "x", "_about_spdel_c13": "x"}, open(fx7, "w"))
    d11 = {"spw": {"c13": [[0, 100, 100, 5000, 5000]]}, "spm": {"c12": {"1": [100, 100]}}}
    B.apply_extra(d11, {k: {} for k in ("gold", "skinl", "fishl", "fcost", "trn", "qinfo", "qoff", "qmiss", "qrep", "zsub", "enc", "rare",
                                         "oskill", "itemx", "ctype", "resp", "vendx", "osummon", "zcross", "fpath", "zcrossDel", "zbord",
                                         "walls", "qtext", "qgreet", "de", "floors", "links", "hz", "dg")} |
                  {"nspawn": {"c12": [{"i": 0, "x": 1, "y": 1, "m": 1, "mx": 300, "my": 300}], "c13": [{"i": 0, "x": 120, "y": 100}]}})
    B.apply_fixes(d11, fx7, {}, {})
    d12 = {"npc": {990001: ["Bobthemage", 10, 10]}, "area": {1: ["Ironclad Cove", 36]}, "spw": {}}
    x12 = {k: {} for k in ("gold", "skinl", "fishl", "fcost", "trn", "qinfo", "qoff", "qmiss", "qrep", "zsub", "enc", "rare", "oskill",
                           "itemx", "ctype", "resp", "vendx", "osummon", "zcross", "fpath", "zcrossDel", "zbord", "walls", "qtext",
                           "qgreet", "de", "floors", "links", "hz", "nspawn")}
    x12["dg"] = {"36": {"at": {"Ironclad Cove": {"n:Bobthemage": {"u1": 3}, "c5": {"u1": 3}}}}}
    B.apply_extra(d12, x12, F.known_names({"area": {1: ["Ironclad Cove", 36]}}))
    check("review 2: a name only a recording gave (a stranger's made-up NPC) doesn't vouch for idg text",
          d12["idg"] == {"36": {"at": {"Ironclad Cove": {"c5": 3}}}})
    check("review: a map spot a player added and a server spawn a player saw near by stay through spdel",
          d11["spm"]["c12"]["1"] == [100, 100, 300, 300] and d11["spw"]["c13"] == [[0, 100, 100, 5000, 5000]])
    d10 = dict(d9, _nspawn={("w", "c7", 0, 900, 900)})
    for k in ("qx", "qg", "qe", "quest", "obj", "item"):
        d10.setdefault(k, {})
    try:
        rep10 = F.build_all(d10, place)
        ok10 = "_nspawn" not in d10 and d10["spfar"].keys() == {"c436"} and rep10["farSpawns"]["points"] == 3 \
            and "spfar" in F.coverage_md(rep10, "t")
    except Exception as e:      # (a build_all that can't run on a tiny db is a test problem, said so)
        ok10 = "build_all failed: %r" % e
    check("R-6: build_all ships spfar, reports it in COVERAGE.md and drops the build's own player-spawn list", ok10 is True)
    # the walking map's links (N-4): whole points, on the map, and the ways that must never be lost again
    lk = {}
    for ln in open(os.path.join(ROOT, "ForeverDB_Nav", "ForeverDB_Nav_Links.lua"), encoding="utf-8"):
        m = re.match(r"if ForeverDBNav\[(\d)\] then", ln)
        if m: cur = lk.setdefault(int(m.group(1)), [])
        elif ln.startswith("{"): cur.append([float(v) for v in ln.strip().strip("{},").split(",")])
    check("walking map links: both continents, whole points on the map", set(lk) == {0, 1} and all(
        len(v) >= 6 and len(v) % 3 == 0 and all(abs(c) < 17100 for c in v) for L in lk.values() for v in L))
    near = lambda mp, x, y, r: any(abs(v[i] - x) < r and abs(v[i + 1] - y) < r for v in lk[mp] for i in range(0, len(v), 3))
    check("walking map links: Theramore's tower, Nethergarde's tower", near(1, -3751, -4452, 5) and near(0, -10993, -3492, 5))
    # R-15: crafted gear in chance-less loot lists isn't a drop
    gear = lambda n: [n, 3, 25, 30, 4, 2, 1]
    dc = {"item": {1: gear("Made Helm"), 2: gear("Made and dropped"), 3: gear("Only dropped"), 4: ["Made Potion", 1, 0, 5, 0, 1, 0], 5: gear("Chest too"),
                   6: gear("Recorded one"), 7: gear("Looted twice"), 8: gear("Odd")},
          "rmade": {1: [11], 2: [12], 4: [14], 5: [15], 6: [16], 7: [17], 8: [18]}, "seen": {"c8": {"7": [2, 8]}},
          "drop": {1: [[4829, 0], [1716, 0]], 2: [[4829, 0], [5, 120]], 3: [[4829, 0]], 4: [[7, 0]], 5: [[7, 0]], 6: [[8, 0]], 7: [[8, 0]], 8: None},
          "odrop": {5: [[9, 0]], 6: [[10, 35]]}, "idrop": {}}
    gone = F.crafted_drops(dc)
    check("R-15: crafted gear with no chance anywhere leaves the drops, everything else stays",
          gone == [[1, "Made Helm", 2], [5, "Chest too", 2]] and set(dc["drop"]) == {2, 3, 4, 6, 7, 8} and set(dc["odrop"]) == {6})
    # R-16: heights on the terrain under a city aren't given out; the recording and the sighting stay
    left = []
    zs = {"c1": [[1, 100, 100, 20.0, 500, 500, 90.0]], "c2": [[1, 100, 100, 20.0, 104, 100, 0.0]], "c3": [[0, 100, 100, 20.0]], "c5": [[1, 100, 100, 6.0]]}
    row = lambda x, y, z, u="u1", n=1: (1, x, y, z, n, u)
    hw = {"c1": [row(102, 100, -4), row(102, 100, -4, "u2"), row(101, 101, 19), row(300, 300, -4)], "c2": [row(102, 100, -4)],
          "c3": [row(102, 100, -4)], "c4": [row(102, 100, -4)], "c5": [row(100, 100, 0.0), row(100, 100, 12.1)], "c6": [row(1, 1, 1)]}
    iw = F.heights(hw, zs, left)
    check("R-16: a height off every spawn within 10 yd goes, any other stays (another spawn's floor, another map, no spawn near, 6 yd)",
          [p[1:4] for p in iw["c1"]] == [[101, 101, 19], [300, 300, -4]] and all(k in iw for k in ("c2", "c3", "c4", "c6"))
          and [p[3] for p in iw["c5"]] == [0.0] and [p[0] for p in left] == ["c1", "c5"])
    low = F.heights({"c1": [row(100 + 4 * i, 100, -4, "u%d" % j) for i in range(-2, 3) for j in range(3)] + [row(100, 100, 20)]}, zs)
    check("R-16: wrong heights don't push the right one off the list", low == {"c1": [[1, 100, 100, 20, 1]]})
    sp16 = {"spw": {"c1": [[1, 100, 100]]}, "spwz": {"c1": [[1, 100, 100, 20.0]]}}
    x16 = {"hz": {"c1": [row(102, 100, -4)]}, "npcmiss": {"c1": {(1, 100, 100): {"a": (T0, {"s1"}), "b": (T0, {"s2"}), "c": (T0, {"s3"})}}}}
    sp16["ihz"] = F.heights(x16["hz"], sp16["spwz"])
    check("R-16: somebody who stood there still confirms the NPC (npcok), marks don't take him out",
          sp16["ihz"] == {} and F.presence(sp16, x16, None, T0 + 60) == ({}, {"c1": [[1, 100, 100]]}))
    # R-17: the addon has every seller, quest and chest of an item
    import slice as SL
    spec = json.load(open(os.path.join(ROOT, "slices", "forever.json"), encoding="utf-8"))
    d17 = {"vend": {2320: list(range(1, 131))}, "rew": {5: list(range(1, 60))}, "odrop": {6: [[i, 100 - i] for i in range(60)]},
           "drop": {7: [[i, 900 - i] for i in range(100)]}, "seen": {"c90": {"7": [1, 2]}}}
    s17 = SL.make_slice(d17, spec)
    check("R-17: no limit on vend, rew and odrop; drop keeps its best 40 and what was recorded",
          len(s17["vend"][2320]) == 130 and len(s17["rew"][5]) == 59 and len(s17["odrop"][6]) == 120 and len(s17["drop"][7]) == 82)
    # Questicus V2 2026-12-24: no character names in recorded/ (a public repo)
    rd = os.path.join(tmp, "names"); os.makedirs(rd)
    st = lambda *n: [["t", i] for i in n]
    code = B.name_code("Testchar-Some Realm")
    json.dump({"route": {"Testchar-Some Realm": st(1, 2), code: st(2, 3), "Other-": st(9)}, "gold": {"1": 2}}, open(os.path.join(rd, "qrec-a.QuesticusCollect.json"), "w"))
    got = B.keep_recordings([("x/qrec-a.lua", "QuesticusCollect", {"route": {"Testchar-Some Realm": st(3, 4)}}),
                             ("x/qrec-b.lua", "QuesticusCollect", {"route": {"New One-R": st(5)}})], rd)
    text = "".join(open(os.path.join(rd, f)).read() for f in os.listdir(rd))
    check("names: the route log goes under Questicus' number, in kept files and new ones, no step lost, the rest as it was",
          got[0][2] == {"route": {code: st(1, 2, 3, 4), B.name_code("other-"): st(9)}, "gold": {"1": 2}}
          and got[1][2] == {"route": {B.name_code("new one-r"): st(5)}} and not re.search("Testchar|Other|New One", text)
          and B.name_code("ab") == "#%d" % ((5381 * 33 + 97) * 33 + 98))
    hw_ = lambda o, n: B.high_water(json.loads(json.dumps(o)), n)
    full = {"route": {"#1": [["t", 1]]}, "npc": {"6": ["Kobold"]}, "loot": {"c:6": {"n": 3, "i": {"2589": 1}}}, "runCur": {"m": 36}, "recent": ["a"]}
    check("recordings: an empty table of a fresh recorder takes nothing out; a run that is over does go",
          hw_(full, {"route": [], "npc": [], "loot": {"c:6": {"n": 4, "i": []}}, "runCur": [], "recent": []})
          == {"route": {"#1": [["t", 1]]}, "npc": {"6": ["Kobold"]}, "loot": {"c:6": {"n": 4, "i": {"2589": 1}}}, "runCur": [], "recent": ["a"]})
    check("recordings: a table with only the first entries (read as a list) adds to the kept one; a full row still replaces",
          hw_({"npc": {"6": ["K", 1], "1": ["W", 1]}}, {"npc": [["Wolf", 5]]}) == {"npc": {"6": ["K", 1], "1": ["Wolf", 5]}}
          and hw_({"npc": [["Wolf", 5]]}, {"npc": {"6": ["K", 1]}}) == {"npc": {"1": ["Wolf", 5], "6": ["K", 1]}}
          and hw_({"npc": [["A", 1], ["B", 2]]}, {"npc": [["A", 3]]}) == {"npc": {"1": ["A", 3], "2": ["B", 2]}}
          and hw_({"vend": {"9": {"5": {"1": 82, "3": 7}}}}, {"vend": {"9": {"5": [73, 1, 7]}}}) == {"vend": {"9": {"5": [73, 1, 7]}}})
    lv = lambda *n: {str(i): [i, 10 * i] for i in n}
    check("recordings: rewards and XP kept per level survive a fresh recorder that has only level 1",
          hw_({"qrw": {"783": lv(1, 3, 5)}, "qinfo": {"7": {"xl": {"1": 80, "6": 60}}}}, {"qrw": {"783": [[1, 10]]}, "qinfo": {"7": {"xl": [80]}}})
          == {"qrw": {"783": lv(1, 3, 5)}, "qinfo": {"7": {"xl": {"1": 80, "6": 60}}}}
          and hw_({"qrw": {"783": [[1, 10], [2, 20]]}}, {"qrw": {"783": lv(5)}}) == {"qrw": {"783": lv(1, 2, 5)}})
    # every folder has its picture for the game's AddOns list, and the sync app is told to fetch it
    tocs = [("slices/%s.toc" % f, "slices/icon.tga", n) for f, n in (("forever", "ForeverDB"), ("forever_full", "ForeverDB_Full"), ("forever_locales", "ForeverDB_Locales"))]
    tocs += [("%s/%s.toc" % (n, n), n + "/icon.tga", n) for n in sorted(os.listdir(ROOT)) if os.path.exists(os.path.join(ROOT, n, n + ".toc"))]
    noicon = [t for t, pic, n in tocs if "## IconTexture: Interface\\AddOns\\%s\\icon\n" % n not in open(os.path.join(ROOT, t)).read().replace("\r", "")
              or not re.search(r"(?m)^## X-Extra-Files:.*\bicon\.tga\b", open(os.path.join(ROOT, t)).read())
              or open(os.path.join(ROOT, pic), "rb").read(18)[2:3] != b"\x02" or os.path.getsize(os.path.join(ROOT, pic)) < 18 + 64 * 64 * 4]
    check("AddOns list: every folder has an icon (%d folders)" % len(tocs), len(tocs) == 10 and noicon == [])
    # N-6: the terrain under Orgrimmar and Stormwind isn't in the walking map, and heights learned there aren't given out
    sys.path.insert(0, os.path.join(ROOT, "tools", "navmesh"))
    import under as UN
    und = F.load_under()
    check("N-6: a height on the terrain under a city goes, the city's own floor and the same height elsewhere stay",
          F.heights({"c1": [(1, 1610.8, -4262.1, -1.3, 1, "u"), (1, 1610.8, -4262.1, 28.0, 1, "u"), (1, 900.0, -4262.1, -1.3, 1, "u")]}, {}, None, und)
          == {"c1": [[1, 1610.8, -4262.1, 28.0, 1], [1, 900.0, -4262.1, -1.3, 1]]})
    dig = {c: i for i, c in enumerate(UN.B64)}
    def middles(t):
        n = lambda q, k: sum(dig[t[q + j]] << (6 * j) for j in range(k))
        nv, np_ = n(0, 3), n(3, 3); iw, q, out = 3 if nv > 4095 else 2, 9 + nv * 7, []
        V = [(n(9 + 7 * k, 2), n(11 + 7 * k, 2), n(13 + 7 * k, 3) / 2 + n(6, 3) - 2048) for k in range(nv)]
        for _ in range(np_):
            c = (dig[t[q]] >> 2) + 3; vs = [V[n(q + 1 + j * iw, iw)] for j in range(c)]; q += 1 + c * iw
            out.append(tuple(round(sum(v[a] for v in vs) / c, 1) for a in range(3)))
        assert q == len(t)
        return out
    left6 = 0
    for m, f, tl in (("1", "Kalimdor", "39_28 39_29 40_27 40_28 40_29 41_27 41_28"), ("0", "EasternKingdoms", "29_48 30_47 30_48 30_49 31_47 31_48 31_49")):
        nav = open(os.path.join(ROOT, "ForeverDB_Nav", "ForeverDB_Nav_%s.lua" % f)).read(); have = set()
        for k in tl.split():
            tx, ty = map(int, k.split("_"))
            for x, y, z in middles(re.search(r'\["%s"\]="([^"]+)"' % k, nav).group(1)):
                have.add((round(17066.67 - ty * 533.333 - x / 2), round(17066.67 - tx * 533.333 - y / 2), round(z)))
        for q in json.load(open(os.path.join(ROOT, "tools", "navmesh", "under.json")))[m]:
            left6 += tuple(round(sum(v[a] for v in q) / len(q)) for a in range(3)) in have
    check("N-6: what under.json lists is out of the walking map (a rebuilt map needs undscan.py + under.py again): %d" % left6, left6 < 20)
    t3 = UN.B64[4] + "AA" + "BAA" + "AAA" + "A" * 28 + "BAABACA"
    two = UN.B64[4] + "AA" + "CAA" + "AAA" + "A" * 28 + "BAABACA" + "BAACADA"
    check("N-6: taking a polygon out of a tile leaves the others and the corners", UN.strip(two, {0})[9 + 28:] == "BAACADA" and UN.strip(two, {1}) == t3
          and UN.strip(two, set()) == two and UN.strip(two, {0, 1}) is None)
    # secrets: only with a source line
    fx = os.path.join(tmp, "fx-secret.json")
    json.dump({"secret": {"o200": "Behind the falls", "o300": "No source"}, "_about_secret_o200": "warcraft.wiki.gg/wiki/X"}, open(fx, "w"))
    d2 = {"obj": {200: ["Battered Chest"], 300: ["Crate"]}}
    B.apply_fixes(d2, fx, {}, {})
    check("secrets: kept only with their source line", d2["secret"] == {"o200": "Behind the falls"})


if __name__ == "__main__":
    main()
