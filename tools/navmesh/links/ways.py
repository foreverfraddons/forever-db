# ways.py <wow path> <prepc.json> <budget s> [only c]: bfs.py's search with its inner loop in C++ (way.cpp: about 100 times faster,
# same rules): for each cut-off piece (prepc.py) the way through the world's own geometry to the reached map -> par/way<map>_<PART>.json.
# Resumable. PART=<j><n> (default 01) does every n-th job group from j on, to run side by side. First:
#   g++ -O3 -march=native -shared -fPIC -o way.so way.cpp
import sys, os, json, math, time, heapq
import numpy as np, ctypes
LIB = ctypes.CDLL(os.path.expanduser('~/work/nav/links/way.so'))
ctypes.c_int.in_dll(LIB, "narrow").value = int(os.environ.get("NARROW", "1"))   # 1: a doorway one yard wide will do; 0: half a yard clear on every side
sys.path.insert(0, os.path.expanduser("~/work")); sys.path.insert(0, os.path.expanduser("~/work/nav"))
t0 = time.time()
wow, pf, budget = sys.argv[1], sys.argv[2], float(sys.argv[3]); only = int(sys.argv[4]) if len(sys.argv) > 4 else None
P = json.load(open(pf)); mp = P["map"]
O, TILE = 32 * 533.3333, 533.3333
MAPS = {1: 782779, 0: 775971}
for l in open(os.path.expanduser("~/work/nav/dungeons.txt")): MAPS[int(l.split()[0])] = int(l.split()[1])   # (dungeons too)
here = os.path.expanduser("~/work/nav/links")
PART = os.environ.get("PART", "01"); os.makedirs(here + "/par", exist_ok=True)
of = "%s/par/way%d_%s.json" % (here, mp, PART)
res = json.load(open(of)) if os.path.exists(of) and not only else {}
w = None
GC = {}
def geometry(tx, ty):
    if (tx, ty) not in GC:
        if len(GC) > 2: GC.clear()
        GC[(tx, ty)] = geometry_(tx, ty)
    return GC[(tx, ty)]
def geometry_(tx, ty):
    global w
    if w is None:
        import casc, geom
        geom.M2MIN = 4.0
        w = geom.World(casc.Storage(wow, "wowf"), MAPS[mp])
    import geom
    V, T, A, box = geom.tile_geometry(w, tx, ty, 14.0)
    V = np.array(V, dtype=np.float64).reshape(-1, 3); T = np.array(T, dtype=np.int64).reshape(-1, 3)
    return V, T
CS = 0.5
STEP, HEAD, KNEE = 0.75, 1.7, 0.45
def inside(pts, x, y):
    c = False
    for i in range(len(pts)):
        x1, y1 = pts[i][:2]; x2, y2 = pts[i-1][:2]
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1)+x1: c = not c
    return c
def search(o, avoid=None):
    x0, x1, y0, y1, z0, z1 = o["box"]
    tris = []
    for tx, ty in o["tiles"]:
        V, T = geometry(tx, ty)
        if len(T) == 0: continue
        a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
        mn = np.minimum(np.minimum(a, b), c); mx = np.maximum(np.maximum(a, b), c)
        m = (mx[:, 0] >= x0) & (mn[:, 0] <= x1) & (mx[:, 1] >= y0) & (mn[:, 1] <= y1) & (mx[:, 2] >= z0) & (mn[:, 2] <= z1 + 5)
        tris.append(np.stack([a[m], b[m], c[m]], 1))
    if not tris: return None, "no geometry"
    tri = np.concatenate(tris)
    # (tiles overlap by their borders: drop repeats)
    tri = np.unique(np.round(tri, 3).reshape(len(tri), 9), axis=0).reshape(-1, 3, 3)
    flat = lambda ps: (np.array([v for p in ps for q in p for v in q], dtype=np.float64), np.array([len(p) for p in ps], dtype=np.int32))
    ip, ic = flat(o["isl"]); gp, gc_ = flat(o["tgt"])
    t9 = np.ascontiguousarray(tri.reshape(-1, 9)); buf = np.zeros((20000, 3)); seen = ctypes.c_int()
    P_ = lambda a, t: a.ctypes.data_as(ctypes.POINTER(t)); D_, I_ = ctypes.c_double, ctypes.c_int
    r = LIB.way(P_(t9, D_), len(t9), D_(x0), D_(x1), D_(y0), D_(y1), P_(ip, D_), P_(ic, I_), len(ic), P_(gp, D_), P_(gc_, I_), len(gc_), P_(buf, D_), 20000, ctypes.byref(seen),
                1 if avoid else 0, D_(avoid[0] if avoid else 0), D_(avoid[1] if avoid else 0))
    if r <= 0: return None, {-1: "piece not on geometry", -2: "targets not on geometry", -3: "no way (%d cells)" % seen.value, -4: "too far"}[r]
    pts = [tuple(float(v) for v in q) for q in buf[:r]]
    # simplify (3D, 0.3 yd)
    def dp(a_, b_):
        A_, B_ = np.array(pts[a_]), np.array(pts[b_]); best, bi = 0, -1
        for k in range(a_ + 1, b_):
            P_ = np.array(pts[k]); ab = B_ - A_; t = np.clip(np.dot(P_ - A_, ab) / (np.dot(ab, ab) or 1e-9), 0, 1)
            dd = np.linalg.norm(P_ - (A_ + ab * t))
            if dd > best: best, bi = dd, k
        if best > 0.3: return dp(a_, bi)[:-1] + dp(bi, b_)
        return [a_, b_]
    keep = dp(0, len(pts) - 1)
    return [[round(pts[k][0], 2), round(pts[k][1], 2), round(pts[k][2], 2)] for k in keep], "ok %.0f yd" % (sum(math.dist(pts[k], pts[k + 1]) for k in range(len(pts) - 1)))
done = 0
J, JN = int(PART[0]), int(PART[1])
for o in [q for q in sorted(P['out'],key=lambda q:q['tiles'][0][::-1]) if (q['tiles'][0][0]+q['tiles'][0][1]*7)%JN==J]:
    if only and o["c"] != only: continue
    key = str(o["c"])
    if key in res: continue
    if time.time() - t0 > budget: break
    way, why = search(o)
    res[key] = [way, why, o["spw"], round(o["A"])]
    done += 1
    print(key, why, o["spw"][:2], "%.0fs" % (time.time() - t0), flush=True)
    json.dump(res, open(of + ".tmp", "w")); os.replace(of + ".tmp", of)
print("done", done, "left", sum(1 for o in P['out'] if (o['tiles'][0][0]+o['tiles'][0][1]*7)%JN==J and str(o["c"]) not in res), flush=True)
