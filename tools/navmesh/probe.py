# probe.py <wow> <tx> <ty> <x> <y> <spec...>: rebuild a tile with each setting (env M2X) and report the floors under (x, y) and whether they join the biggest area
import sys, os, subprocess
sys.path.insert(0, os.path.expanduser("~/work")); sys.path.insert(0, os.path.expanduser("~/work/nav"))
import casc, geom
geom.M2MIN = float(os.environ.get("M2X", "4"))
s = casc.Storage(sys.argv[1], "wowf"); w = geom.World(s, int(os.environ.get("MAPF", "775971")))
tx, ty, px, py = int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
if os.environ.get("NOTERR"):
    R = float(os.environ["NOTERR"]); orig = w.terrain_tris
    def tt(tx_, ty_, box_, V_, T_, A_):
        n0 = len(T_); orig(tx_, ty_, box_, V_, T_, A_)
        keep = []
        for i in range(n0, len(T_)):
            a, b, c = (V_[j] for j in T_[i])
            if abs((a[0] + b[0] + c[0]) / 3 - px) < R and abs((a[1] + b[1] + c[1]) / 3 - py) < R: continue
            keep.append((T_[i], A_[i]))
        del T_[n0:]; del A_[n0:]
        for t_, a_ in keep: T_.append(t_); A_.append(a_)
    w.terrain_tris = tt
V, T, A, box = geom.tile_geometry(w, tx, ty, 12.0)
geom.write_input("p.bin", V, T, A, box, 12.0)
def load(fn):
    Vt, P = [], []
    for l in open(fn):
        q = l.split()
        if q[0] == "V": Vt.append((float(q[1]), float(q[3]), float(q[2])))
        elif q[0] == "P":
            n = int(q[1]); P.append(([int(x) for x in q[2:2+n]], [int(x) for x in q[2+n:2+2*n]]))
    return Vt, P
def inside(pts, x, y):
    c = False; n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]; x2, y2 = pts[i-1]
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1)+x1: c = not c
    return c
for spec in sys.argv[6:]:
    subprocess.run(["./navtile", "p.bin", "p.txt"] + spec.split(","), stdout=subprocess.DEVNULL)
    Vt, P = load("p.txt")
    par = list(range(len(P)))
    def f(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for i, (vs, nb) in enumerate(P):
        for x in nb:
            if 0 <= x < len(P): par[f(i)] = f(x)
    size = {}
    for i in range(len(P)): size[f(i)] = size.get(f(i), 0) + 1
    big = max(size, key=size.get)
    out = []
    for i, (vs, nb) in enumerate(P):
        if inside([(Vt[v][0], Vt[v][1]) for v in vs], px, py):
            z = sum(Vt[v][2] for v in vs) / len(vs)
            out.append("z%.1f %s(%d)" % (z, "MAIN" if f(i) == big else "island", size[f(i)]))
    print("M2X", geom.M2MIN, spec, "polys", len(P), "|", ", ".join(sorted(out)), flush=True)
