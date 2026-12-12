# prep.py <lua> <map> <spwz>: islands with spawns -> their polygons and the reached polygons around them (prep<map>.json) for bfs.py
import sys, math, collections, json, os
fn, mp, sf = sys.argv[1], int(sys.argv[2]), sys.argv[3]
REACH = 200000; MARGIN = 40
src = open("gaps.py").read().split("def parea")[0]
src = src.replace("fn, mp = sys.argv[1], int(sys.argv[2])", "").replace("GAP = float(sys.argv[3]) if len(sys.argv) > 3 else 1.5","").replace("DZ = float(sys.argv[4]) if len(sys.argv) > 4 else 1.5","")
src = src.split("# join across tile borders")[0] + "# join across tile borders" + src.split("# join across tile borders")[1]
exec(src)
del openE
def sarea(pts): return sum(pts[i][0]*pts[i-1][1]-pts[i-1][0]*pts[i][1] for i in range(len(pts)))/2
NP = len(polys); comp = [f(i) for i in range(NP)]
A = collections.Counter()
for i, p in enumerate(polys): A[comp[i]] += abs(sarea(p[3]))
reached = {c for c in A if A[c] >= REACH}
box = [(min(q[0] for q in p[3]), max(q[0] for q in p[3]), min(q[1] for q in p[3]), max(q[1] for q in p[3]), sum(q[2] for q in p[3]) / len(p[3])) for p in polys]
G = collections.defaultdict(list)
for i, b in enumerate(box):
    for gx in range(int(b[0] // 8), int(b[1] // 8) + 1):
        for gy in range(int(b[2] // 8), int(b[3] // 8) + 1): G[(gx, gy)].append(i)
def inside(pts, x, y):
    c = False
    for i in range(len(pts)):
        x1, y1 = pts[i][:2]; x2, y2 = pts[i-1][:2]
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1)+x1: c = not c
    return c
spw = collections.defaultdict(list)
for l in open(sf):
    k, x, y, z = l.split(); x, y, z = float(x), float(y), float(z)
    for i in G.get((int(x // 8), int(y // 8)), ()):
        b = box[i]
        if b[0] <= x <= b[1] and b[2] <= y <= b[3] and abs(b[4] - z) < 4 and inside(polys[i][3], x, y): spw[comp[i]].append(k); break
byc = collections.defaultdict(list)
for i in range(NP): byc[comp[i]].append(i)
out = []
for c, ks in spw.items():
    if c in reached: continue
    ps = byc[c]
    x0 = min(box[i][0] for i in ps) - MARGIN; x1 = max(box[i][1] for i in ps) + MARGIN
    y0 = min(box[i][2] for i in ps) - MARGIN; y1 = max(box[i][3] for i in ps) + MARGIN
    if (x1 - x0) * (y1 - y0) > 400 * 400: continue   # (big outdoor pieces: not a bridge job)
    z0 = min(box[i][4] for i in ps) - 40; z1 = max(box[i][4] for i in ps) + 40
    tg = set()
    for gx in range(int(x0 // 8), int(x1 // 8) + 1):
        for gy in range(int(y0 // 8), int(y1 // 8) + 1):
            for i in G.get((gx, gy), ()):
                if comp[i] in reached and z0 <= box[i][4] <= z1: tg.add(i)
    if not tg: continue
    tiles = sorted({(int((o - y) // T), int((o - x) // T)) for x in (x0, x1) for y in (y0, y1)})
    out.append(dict(c=c, A=A[c], spw=ks[:5], nspw=len(ks), box=[x0, x1, y0, y1, z0, z1], tiles=tiles,
                    isl=[[list(map(lambda v: round(v, 2), q)) for q in polys[i][3]] for i in ps],
                    tgt=[[list(map(lambda v: round(v, 2), q)) for q in polys[i][3]] for i in tg]))
json.dump(dict(map=mp, out=out), open("prep%d.json" % mp, "w"))
print("map", mp, "spawn islands", sum(1 for c in spw if c not in reached), "to search", len(out), "tiles", len({tuple(t) for o_ in out for t in o_["tiles"]}))
