# uc.py <wow> <spec...>: Undercity check - walkway polygons (z -52..-38, x 1690..1830, y 270..400) joined to the canal level under (1758.5, 337.2)
import sys, os, subprocess, collections
sys.path.insert(0, os.path.expanduser("~/work")); sys.path.insert(0, os.path.expanduser("~/work/nav"))
import casc, geom
geom.M2MIN = float(os.environ.get("M2X", "4"))
s = casc.Storage(sys.argv[1], "wowf"); w = geom.World(s, 775971)
V, T, A, box = geom.tile_geometry(w, 31, 28, 12.0)
geom.write_input("uc.bin", V, T, A, box, 12.0)
from islands import load
def inside(pts, x, y):
    c = False
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[i-1]
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1)+x1: c = not c
    return c
for spec in sys.argv[2:]:
    subprocess.run(["./navtile", "uc.bin", "uc.txt"] + spec.split(","), stdout=subprocess.DEVNULL)
    Vt, P = load("uc.txt")
    par = list(range(len(P)))
    def f(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for i, (vs, nb) in enumerate(P):
        for x in nb:
            if 0 <= x < len(P): par[f(i)] = f(x)
    canal = None
    for i, (vs, nb) in enumerate(P):
        pts = [Vt[v] for v in vs]
        if inside([(p[0], p[1]) for p in pts], 1758.5, 337.2) and -66 < sum(p[2] for p in pts) / len(pts) < -56: canal = f(i)
    size = collections.Counter(f(i) for i in range(len(P)))
    tot = joined = 0; comps = collections.Counter()
    for i, (vs, nb) in enumerate(P):
        pts = [Vt[v] for v in vs]
        cx = sum(p[0] for p in pts)/len(pts); cy = sum(p[1] for p in pts)/len(pts); cz = sum(p[2] for p in pts)/len(pts)
        if 1690 < cx < 1830 and 270 < cy < 400 and -52 < cz < -38:
            tot += 1; joined += f(i) == canal; comps[f(i)] += 1
    print("M2X", geom.M2MIN, os.environ.get("NO40", ""), os.environ.get("DETAIL", ""), spec, "| canal comp", size.get(canal), "| walkway polys", tot, "joined", joined, "| comps", sorted(comps.values(), reverse=True)[:6], flush=True)
