# reach.py <dir> <map> [tiles...]: for every NPC / object spawn with a height (ForeverDB spwz) in the tiles: is the floor it stands on
# part of the open walkable area (reaches the tile edge / the big area)? -> ok / island / off (no floor within 4 yd of its height)
import sys, os, glob, collections
from islands import load, O, TILE
d, mp = sys.argv[1], int(sys.argv[2])
files = ["%s/%s.txt" % (d, t) for t in sys.argv[3:]] or sorted(glob.glob(d + "/*_*.txt"))
spw = collections.defaultdict(list)
for l in open(os.path.expanduser("~/work/nav/spwz%d.txt" % mp)):
    k, x, y, z = l.split(); x, y, z = float(x), float(y), float(z)
    spw[(int((O - y) // TILE), int((O - x) // TILE))].append((k, x, y, z))
def inside(pts, x, y):
    c = False
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[i-1]
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1)+x1: c = not c
    return c
tot = collections.Counter(); bad = []
for fn in files:
    tx, ty = map(int, os.path.basename(fn)[:-4].split("_"))
    S = spw.get((tx, ty))
    if not S: continue
    X1 = O - ty * TILE; X0 = X1 - TILE; Y1 = O - tx * TILE; Y0 = Y1 - TILE
    Vt, P = load(fn)
    if not P: tot["off"] += len(S); continue
    par = list(range(len(P)))
    def f(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for i, (vs, nb) in enumerate(P):
        for x in nb:
            if 0 <= x < len(P): par[f(i)] = f(x)
    size = collections.Counter(f(i) for i in range(len(P)))
    big = max(size, key=size.get); open_ = {big}
    for i, (vs, nb) in enumerate(P):
        if f(i) not in open_ and any(min(abs(Vt[v][0] - X0), abs(Vt[v][0] - X1), abs(Vt[v][1] - Y0), abs(Vt[v][1] - Y1)) < 0.6 for v in vs): open_.add(f(i))
    G = collections.defaultdict(list)
    for i, (vs, nb) in enumerate(P):
        xs = [Vt[v][0] for v in vs]; ys = [Vt[v][1] for v in vs]
        for gx in range(int(min(xs) // 8), int(max(xs) // 8) + 1):
            for gy in range(int(min(ys) // 8), int(max(ys) // 8) + 1): G[(gx, gy)].append(i)
    for k, x, y, z in S:
        best = None
        for i in G.get((int(x // 8), int(y // 8)), ()):
            vs = P[i][0]
            if inside([(Vt[v][0], Vt[v][1]) for v in vs], x, y):
                pz = sum(Vt[v][2] for v in vs) / len(vs)
                if -4 < pz - z < 4 and (best is None or abs(pz - z) < best[0]): best = (abs(pz - z), i)
        r = "off" if best is None else ("ok" if f(best[1]) in open_ else "island")
        tot[r] += 1
        if r == "island": bad.append((k, x, y, z, tx, ty))
print(d, dict(tot), "ok %.1f%%" % (100.0 * tot["ok"] / max(1, sum(tot.values()))))
for b in bad[:int(os.environ.get("TOP", "0"))]: print("   island: %s %.0f %.0f z %.0f tile %d_%d" % b)
