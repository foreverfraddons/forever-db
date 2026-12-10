# islands.py <dir> [tiles...]: upper-floor islands per tile = walkable pieces that don't reach the tile edge or the big connected area,
# with a reachable floor (one that does) under them. These are places no planner can lead anyone up to.
import sys, os, glob, collections
O, TILE = 32 * 533.3333, 533.3333
def load(fn):
    Vt, P = [], []
    for l in open(fn):
        q = l.split()
        if q[0] == "V": Vt.append((float(q[1]), float(q[3]), float(q[2])))
        elif q[0] == "P":
            n = int(q[1]); P.append(([int(x) for x in q[2:2+n]], [int(x) for x in q[2+n:2+2*n]]))
    return Vt, P
def area(pts):
    return abs(sum(pts[i][0] * pts[i-1][1] - pts[i-1][0] * pts[i][1] for i in range(len(pts)))) / 2
def check(fn):
    tx, ty = map(int, os.path.basename(fn)[:-4].split("_"))
    X1 = O - ty * TILE; X0 = X1 - TILE; Y1 = O - tx * TILE; Y0 = Y1 - TILE
    Vt, P = load(fn)
    if not P: return tx, ty, []
    par = list(range(len(P)))
    def f(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for i, (vs, nb) in enumerate(P):
        for x in nb:
            if 0 <= x < len(P): par[f(i)] = f(x)
    comp = collections.defaultdict(list)
    for i in range(len(P)): comp[f(i)].append(i)
    big = max(comp, key=lambda c: len(comp[c]))
    open_ = set([big])
    for c, ps in comp.items():
        for i in ps:
            if any(min(abs(Vt[v][0] - X0), abs(Vt[v][0] - X1), abs(Vt[v][1] - Y0), abs(Vt[v][1] - Y1)) < 0.6 for v in P[i][0]): open_.add(c); break
    # grid of reachable polygons (by 4 yd cells) to look under islands
    G = collections.defaultdict(list)
    info = []
    for i, (vs, nb) in enumerate(P):
        pts = [Vt[v] for v in vs]
        cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts); cz = sum(p[2] for p in pts) / len(pts)
        info.append((cx, cy, cz, area(pts), min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)))
        if f(i) in open_:
            for gx in range(int((info[i][4]) // 4), int(info[i][5] // 4) + 1):
                for gy in range(int(info[i][6] // 4), int(info[i][7] // 4) + 1): G[(gx, gy)].append(i)
    out = []
    for c, ps in comp.items():
        if c in open_: continue
        under = 0
        for i in ps:
            cx, cy, cz = info[i][:3]
            for j in G.get((int(cx // 4), int(cy // 4)), ()):
                a = info[j]
                if a[4] <= cx <= a[5] and a[6] <= cy <= a[7] and a[2] < cz - 2.5: under += 1; break
        if under:
            A = sum(info[i][3] for i in ps) or 1e-6
            cx = sum(info[i][0] * info[i][3] for i in ps) / A; cy = sum(info[i][1] * info[i][3] for i in ps) / A; cz = sum(info[i][2] * info[i][3] for i in ps) / A
            out.append((A, len(ps), cx, cy, cz))
    return tx, ty, sorted(out, reverse=True)
if __name__ == "__main__":
    d = sys.argv[1]
    files = ["%s/%s.txt" % (d, t) for t in sys.argv[2:]] or sorted(glob.glob(d + "/*_*.txt"))
    tot = 0; totA = 0; rows = []
    for fn in files:
        tx, ty, out = check(fn)
        tot += len(out); totA += sum(o[0] for o in out)
        for o in out: rows.append((o[0], tx, ty) + o[1:])
    small = [r for r in rows if r[0] < 1500]
    print("tiles", len(files), "islands", tot, "area %.0f" % totA, "| small (<1500 yd2):", len(small), "area %.0f" % sum(r[0] for r in small))
    if os.environ.get("SMALL"): rows = small
    if os.environ.get("PER"):
        c = collections.Counter((r[1], r[2]) for r in small)
        print(" ".join("%d_%d:%d" % (k[0], k[1], v) for k, v in c.most_common(int(os.environ["PER"]))))
    for r in sorted(rows, reverse=True)[:int(os.environ.get("TOP", "15"))]:
        print("  %6.0f yd2 %3d polys  tile %d_%d  at %.0f %.0f z %.1f" % (r[0], r[3], r[1], r[2], r[4], r[5], r[6]))
