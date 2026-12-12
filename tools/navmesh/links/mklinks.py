# mklinks.py: bfs<map>.json + bridge<map>.json -> ForeverDB_Nav_Links.lua (ForeverDBNav[map].links)
import json, math
out = ["-- ForeverDB_Nav: hand-made links (2026-12-12) - ways the world's own geometry has but the walking map lost",
       "-- (narrow spiral / tower stairs, bridge ends, seams): each a line of points x, y, z walked through the world's",
       "-- floors (steps <= 0.75 yd, head room 1.7 yd, half a yard clear of walls) by tools/navmesh/links/bfs.py, from a",
       "-- cut-off piece to the reached walking map. Either way along. Readers: tools/navmesh/NavMesh_reference.lua.",
       "ForeverDBNav = ForeverDBNav or {}"]
tot = 0
for mp in (0, 1):
    ways = []
    for fn, two in (("bfs%d.json" % mp, False), ("bridge%d.json" % mp, True)):
        for k, v in json.load(open(fn)).items():
            if not v[0]: continue
            for w in (v[0] if two else [v[0]]):
                if len(w) == 1: w = [w[0], w[0]]
                ways.append(w)
    # the same way found twice (an island with spawns that is also a bridge deck): keep one
    keep = []
    for w in ways:
        if any(math.dist(w[0], q[0]) < 1 and math.dist(w[-1], q[-1]) < 1 for q in keep): continue
        keep.append(w)
    tot += len(keep)
    out.append("if ForeverDBNav[%d] then ForeverDBNav[%d].links = {" % (mp, mp))
    for w in keep:
        out.append("{" + ",".join("%.2f,%.2f,%.2f" % tuple(p) for p in w) + "},")
    out.append("} end")
    print("map", mp, "links", len(keep), "points", sum(len(w) for w in keep), "long (>20 yd)", sum(1 for w in keep if sum(math.dist(w[i], w[i+1]) for i in range(len(w)-1)) > 20))
open("ForeverDB_Nav_Links.lua", "w").write("\n".join(out) + "\n")
print("total", tot)
