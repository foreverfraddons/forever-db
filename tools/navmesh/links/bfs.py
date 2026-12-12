# bfs.py <wow path> <prep.json> <budget s> [only c]: for each cut-off piece, walk the world's own geometry (0.5 yd
# cells: floors, ceilings, walls) from the piece to the reached walking map around it - steps up to 0.75 yd, head
# room 1.7 yd, half a yard clear of walls -> the way as a short line of points (bfs<map>.json). Resumable.
import sys, os, json, math, time, heapq
import numpy as np
sys.path.insert(0, os.path.expanduser("~/work")); sys.path.insert(0, os.path.expanduser("~/work/nav"))
t0 = time.time()
wow, pf, budget = sys.argv[1], sys.argv[2], float(sys.argv[3]); only = int(sys.argv[4]) if len(sys.argv) > 4 else None
P = json.load(open(pf)); mp = P["map"]
O, TILE = 32 * 533.3333, 533.3333
MAPS = {1: 782779, 0: 775971}
here = os.path.expanduser("~/work/nav/links")
of = "%s/%s%d.json" % (here, "bridge" if os.environ.get("BRIDGE") else "bfs", mp)
res = json.load(open(of)) if os.path.exists(of) and not only else {}
gdir = "%s/geo%d" % (here, mp); os.makedirs(gdir, exist_ok=True)
w = None
def geometry(tx, ty):
    global w
    fn = "%s/%d_%d.npz" % (gdir, tx, ty)
    if os.path.exists(fn):
        d = np.load(fn); return d["V"], d["T"]
    if w is None:
        import casc, geom
        geom.M2MIN = 4.0
        w = geom.World(casc.Storage(wow, "wowf"), MAPS[mp])
    import geom
    V, T, A, box = geom.tile_geometry(w, tx, ty, 14.0)
    V = np.array(V, dtype=np.float64).reshape(-1, 3); T = np.array(T, dtype=np.int64).reshape(-1, 3)
    np.savez(fn, V=V, T=T)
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
    NX, NY = int((x1 - x0) / CS) + 1, int((y1 - y0) / CS) + 1
    floors = [[] for _ in range(NX * NY)]   # flat tops (z)
    roofs = [[] for _ in range(NX * NY)]    # any non-vertical surface (z) - for head room
    walls = [[] for _ in range(NX * NY)]    # steep faces (zlo, zhi)
    e1 = tri[:, 1] - tri[:, 0]; e2 = tri[:, 2] - tri[:, 0]
    nrm = np.cross(e1, e2); nz = np.abs(nrm[:, 2]) / (np.linalg.norm(nrm, axis=1) + 1e-12)
    for k in range(len(tri)):
        A_, B_, C_ = tri[k]
        if nz[k] < 0.2 or nz[k] < 0.64:
            # steep: mark the cells along its footprint (edges sampled every 0.2 yd) with its height span
            zl, zh = min(A_[2], B_[2], C_[2]), max(A_[2], B_[2], C_[2])
            cells = set()
            for P0, P1 in ((A_, B_), (B_, C_), (C_, A_)):
                L = math.hypot(P1[0]-P0[0], P1[1]-P0[1]); n = int(L / 0.2) + 1
                for s in range(n + 1):
                    x = P0[0] + (P1[0]-P0[0]) * s / n; y = P0[1] + (P1[1]-P0[1]) * s / n
                    i, j = int((x - x0) / CS), int((y - y0) / CS)
                    if 0 <= i < NX and 0 <= j < NY: cells.add(i * NY + j)
            for cc in cells: walls[cc].append((zl, zh))
            if nz[k] < 0.2: continue
        # surface: heights at cell centres inside it
        xs = (A_[0], B_[0], C_[0]); ys = (A_[1], B_[1], C_[1])
        i0, i1 = max(0, int((min(xs) - x0) / CS)), min(NX - 1, int((max(xs) - x0) / CS))
        j0, j1 = max(0, int((min(ys) - y0) / CS)), min(NY - 1, int((max(ys) - y0) / CS))
        d = e1[k, 0] * e2[k, 1] - e1[k, 1] * e2[k, 0]
        if abs(d) < 1e-9: continue
        for i in range(i0, i1 + 1):
            px = x0 + (i + 0.5) * CS - A_[0]
            for j in range(j0, j1 + 1):
                py = y0 + (j + 0.5) * CS - A_[1]
                u = (px * e2[k, 1] - py * e2[k, 0]) / d; v = (e1[k, 0] * py - e1[k, 1] * px) / d
                if u < -0.02 or v < -0.02 or u + v > 1.02: continue
                z = A_[2] + u * e1[k, 2] + v * e2[k, 2]
                roofs[i * NY + j].append(z)
                if nz[k] >= 0.64: floors[i * NY + j].append(z)
    # standable heights per cell: head room and nothing steep at knee..head height
    stand = [None] * (NX * NY)
    for cc in range(NX * NY):
        fl = sorted(set(round(z, 2) for z in floors[cc]))
        if not fl: continue
        rf = sorted(roofs[cc]); good = []
        for z in fl:
            if any(z + 0.15 < r < z + HEAD for r in rf): continue
            if any(zl < z + HEAD and zh > z + KNEE for zl, zh in walls[cc]): continue
            good.append(z)
        if good: stand[cc] = good
    def at(cc, z, tol):
        s = stand[cc]
        if not s: return None
        best = min(s, key=lambda q: abs(q - z))
        return best if abs(best - z) <= tol else None
    # clear of walls by half a yard: all 4 neighbours standable within a step
    def ok(i, j, z):
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a_, b_ = i + di, j + dj
            if not (0 <= a_ < NX and 0 <= b_ < NY) or at(a_ * NY + b_, z, STEP) is None: return False
        return True
    # seeds: cells inside the piece's polygons, on a floor near the polygon's height; goals likewise
    def mark(polys):
        out = {}
        for pts in polys:
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]; zc = sum(q[2] for q in pts) / len(pts)
            for i in range(max(0, int((min(xs) - x0) / CS)), min(NX - 1, int((max(xs) - x0) / CS)) + 1):
                for j in range(max(0, int((min(ys) - y0) / CS)), min(NY - 1, int((max(ys) - y0) / CS)) + 1):
                    x, y = x0 + (i + 0.5) * CS, y0 + (j + 0.5) * CS
                    if not inside(pts, x, y): continue
                    z = at(i * NY + j, zc, 1.5)
                    if z is not None: out[(i, j, z)] = 1
        return out
    seeds = mark(o["isl"]); goals = mark(o["tgt"])
    if not seeds: return None, "piece not on geometry"
    if not goals: return None, "targets not on geometry"
    gset = {(i, j): z for (i, j, z) in goals if not avoid or math.hypot(x0 + (i + 0.5) * CS - avoid[0], y0 + (j + 0.5) * CS - avoid[1]) > 20}
    if not gset: return None, "no other targets"
    dist = {}; came = {}; h = []
    for s in seeds:
        dist[s] = 0; heapq.heappush(h, (0, s))
    found = None; n = 0
    while h:
        dcur, cur = heapq.heappop(h)
        if dcur > dist.get(cur, 1e18): continue
        n += 1
        if n > 400000: return None, "too far"
        i, j, z = cur
        gz = gset.get((i, j))
        if gz is not None and abs(gz - z) < 0.6 and cur not in seeds: found = cur; break
        for di, dj, cst in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)):
            a_, b_ = i + di, j + dj
            if not (0 <= a_ < NX and 0 <= b_ < NY): continue
            z2 = at(a_ * NY + b_, z, STEP * (1.3 if cst > 1 else 1))
            if z2 is None or not ok(a_, b_, z2): continue
            if cst > 1 and (at((i + di) * NY + j, z, STEP) is None or at(i * NY + j + dj, z, STEP) is None): continue
            nb = (a_, b_, z2); nd = dcur + cst * CS + abs(z2 - z) * 0.5
            if nd < dist.get(nb, 1e18):
                dist[nb] = nd; came[nb] = cur; heapq.heappush(h, (nd, nb))
    if not found: return None, "no way (%d cells)" % n
    path = [found]
    while path[-1] in came: path.append(came[path[-1]])
    path.reverse()
    pts = [(x0 + (i + 0.5) * CS, y0 + (j + 0.5) * CS, z) for i, j, z in path]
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
for o in P["out"]:
    if only and o["c"] != only: continue
    key = str(o["c"])
    if key in res: continue
    if time.time() - t0 > budget: break
    way, why = search(o)
    if os.environ.get("BRIDGE"):
        # a bridge: a way off at both ends (20+ yd apart), else nothing
        if way:
            way2, why2 = search(o, way[-1])
            if way2: res[key] = [[way, way2], why + " / " + why2, [], round(o["A"])]
            else: res[key] = [None, "one end only (" + why2 + ")", [], round(o["A"])]
        else: res[key] = [None, why, [], round(o["A"])]
    else: res[key] = [way, why, o["spw"], round(o["A"])]
    done += 1
    print(key, why, o["spw"][:2], "%.0fs" % (time.time() - t0), flush=True)
    json.dump(res, open(of + ".tmp", "w")); os.replace(of + ".tmp", of)
print("done", done, "left", sum(1 for o in P["out"] if str(o["c"]) not in res), flush=True)
