# gaps.py <lua> <map> [GAP DZ]: walkable pieces left apart by a seam: open edges of different connected pieces facing each other
import sys, math, collections
from dec import load, decode
fn, mp = sys.argv[1], int(sys.argv[2])
GAP = float(sys.argv[3]) if len(sys.argv) > 3 else 1.5
DZ = float(sys.argv[4]) if len(sys.argv) > 4 else 1.5
o, T, tiles = load(fn, mp)
gid = {}; polys = []  # global polygon list: (tile, area, pts)
edges = {}            # per tile: ekey -> (poly, j)
openE = []            # (gpoly, ax, ay, az, bx, by, bz)
par = []
def f(i):
    while par[i] != i: par[i] = par[par[i]]; i = par[i]
    return i
def u(a, b):
    a, b = f(a), f(b)
    if a != b: par[a] = b
border = collections.defaultdict(list)  # line key -> edges on tile borders
for (tx, ty), s in tiles.items():
    X1, Y1, V, P = decode(o, T, tx, ty, s)
    base = len(polys); em = {}
    for k, (a, vs) in enumerate(P):
        polys.append((tx, ty, a, [V[v] for v in vs])); par.append(base + k)
    for k, (a, vs) in enumerate(P):
        n = len(vs)
        for j in range(n):
            x, y = vs[j], vs[(j + 1) % n]
            key = (min(x, y), max(x, y))
            if em.get(key): u(base + k, em[key][0]); em[key] = None
            elif key in em: pass
            else: em[key] = (base + k, j)
    for key, v in em.items():
        if v is None: continue
        k, j = v; pts = polys[k][3]; n = len(pts)
        A, B = pts[j], pts[(j + 1) % n]
        side = None
        for axis, val, line in ((0, X1, ty), (0, X1 - T, ty + 1), (1, Y1, tx), (1, Y1 - T, tx + 1)):
            if abs(A[axis] - val) < 0.6 and abs(B[axis] - val) < 0.6: side = (axis, line)
        if side: border[side].append((k, A, B))
        else: openE.append((k, A, B))
# join across tile borders (reader rule: on the line, overlap > 0.5, z within 3)
bopen = set()
for (axis, val), L in border.items():
    o2 = 1 - axis
    L.sort(key=lambda e: min(e[1][o2], e[2][o2]))
    used = set()
    for i in range(len(L)):
        k, A, B = L[i]; lo, hi = sorted((A[o2], B[o2])); za = (A[2] + B[2]) / 2
        for j in range(i + 1, len(L)):
            k2, A2, B2 = L[j]; lo2, hi2 = sorted((A2[o2], B2[o2]))
            if lo2 > hi: break
            if polys[k2][:2] == polys[k][:2]: continue
            if min(hi, hi2) - max(lo, lo2) > 0.5 and abs((A2[2] + B2[2]) / 2 - za) < 3:
                u(k, k2); used.add(i); used.add(j)
    for i, (k, A, B) in enumerate(L):
        if i not in used: openE.append((k, A, B))
def parea(pts): return abs(sum(pts[i][0]*pts[i-1][1]-pts[i-1][0]*pts[i][1] for i in range(len(pts))))/2
CA = collections.Counter()
for i, p in enumerate(polys): CA[f(i)] += parea(p[3])
# spatial hash of open edges
G = collections.defaultdict(list)
for idx, (k, A, B) in enumerate(openE):
    for gx in range(int(min(A[0], B[0]) // 4) - 1, int(max(A[0], B[0]) // 4) + 2):
        for gy in range(int(min(A[1], B[1]) // 4) - 1, int(max(A[1], B[1]) // 4) + 2):
            G[(gx, gy)].append(idx)
def segpair(A, B, C, D):
    # overlap of CD projected onto AB, with perpendicular distance and z at the overlap
    dx, dy = B[0] - A[0], B[1] - A[1]; L = math.hypot(dx, dy)
    if L < 0.3: return None
    ux, uy = dx / L, dy / L
    ex, ey = D[0] - C[0], D[1] - C[1]; L2 = math.hypot(ex, ey)
    if L2 < 0.3: return None
    if abs(ux * ex / L2 + uy * ey / L2) < 0.85: return None   # roughly parallel
    t = lambda P: (P[0] - A[0]) * ux + (P[1] - A[1]) * uy
    tc, td = t(C), t(D)
    s, e = max(0, min(tc, td)), min(L, max(tc, td))
    if e - s < 0.8: return None
    # distances at the overlap ends
    def at(P0, P1, tt):  # point on segment P0P1 whose projection is tt
        t0, t1 = t(P0), t(P1)
        w = 0 if abs(t1 - t0) < 1e-6 else (tt - t0) / (t1 - t0); w = max(0, min(1, w))
        return (P0[0] + (P1[0]-P0[0])*w, P0[1] + (P1[1]-P0[1])*w, P0[2] + (P1[2]-P0[2])*w)
    res = []
    for tt in (s, e):
        p = (A[0] + ux*tt, A[1] + uy*tt, A[2] + (B[2]-A[2])*tt/L); q = at(C, D, tt)
        res.append((p, q, math.hypot(p[0]-q[0], p[1]-q[1]), abs(p[2]-q[2])))
    return e - s, res
best = {}
for idx, (k, A, B) in enumerate(openE):
    ck = f(k); seen = set()
    for gx in range(int(min(A[0], B[0]) // 4), int(max(A[0], B[0]) // 4) + 1):
        for gy in range(int(min(A[1], B[1]) // 4), int(max(A[1], B[1]) // 4) + 1):
            for j in G[(gx, gy)]:
                if j <= idx or j in seen: continue
                seen.add(j)
                k2, C, D = openE[j]; c2 = f(k2)
                if c2 == ck: continue
                r = segpair(A, B, C, D)
                if not r: continue
                ov, ends = r
                if max(e[2] for e in ends) > GAP or max(e[3] for e in ends) > DZ: continue
                key = (min(ck, c2), max(ck, c2))
                sc = ov - 2 * max(e[2] for e in ends)
                if key not in best or sc > best[key][0]: best[key] = (sc, ov, ends, k, k2)
print("map", mp, "polys", len(polys), "pieces", len(set(f(i) for i in range(len(polys)))), "open edges", len(openE), "seams", len(best))
import json
out = []
for (a, b), (sc, ov, ends, k, k2) in best.items():
    (p1, q1, d1, z1), (p2, q2, d2, z2) = ends
    sm = min(CA[a], CA[b])
    out.append(dict(a=CA[a], b=CA[b], small=sm, ov=ov, gap=max(d1, d2), dz=max(z1, z2),
                    p=[p1, p2], q=[q1, q2], ta=polys[k][:2], tb=polys[k2][:2]))
json.dump(out, open("seams%d.json" % mp, "w"))
out.sort(key=lambda r: -r["small"])
for r in out[:25]:
    print("%8.0f %8.0f yd2  ov %.1f gap %.2f dz %.2f  at %.1f %.1f %.1f" % (r["a"], r["b"], r["ov"], r["gap"], r["dz"], *r["p"][0]))
