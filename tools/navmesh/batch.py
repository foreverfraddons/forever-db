# batch.py <wow path> <mapID> <seconds>: builds the next tiles of a continent that aren't done yet, within the time given
import sys, os, time, subprocess
sys.path.insert(0, os.path.expanduser("~/work")); sys.path.insert(0, os.path.expanduser("~/work/nav"))
import casc, geom
MAPS = {1: 782779, 0: 775971}
SET = os.environ.get("SET", "0.5,0.25,6,12,0,1.6,1.6,0.5").split(",")   # cs, ch, simplification (cells), island, edge, head room, step, radius (v2: cell 0.5 joins narrow stairs)
geom.M2MIN = 4.0
t0 = time.time()
mid, budget = int(sys.argv[2]), float(sys.argv[3])
s = casc.Storage(sys.argv[1], "wowf")
w = geom.World(s, MAPS[mid])
outdir = os.path.expanduser(os.environ.get("OUT", "~/work/nav/out%d" % mid)); os.makedirs(outdir, exist_ok=True)
only = os.environ.get("TILES")
keys = [tuple(map(int, t.split("_"))) for t in only.split(",")] if only else list(w.maid)
todo = [k for k in sorted(keys, key=lambda k: (k[1], k[0])) if k in w.maid and not os.path.exists("%s/%d_%d.txt" % (outdir, k[0], k[1]))]
n = 0
for tx, ty in todo:
    if time.time() - t0 > budget: break
    V, T, A, box = geom.tile_geometry(w, tx, ty, 12.0)
    inp = "%s/in.bin" % outdir; out = "%s/%d_%d.txt" % (outdir, tx, ty)
    if not T:
        open(out, "w").write("N 0 0\n"); n += 1; continue
    geom.write_input(inp, V, T, A, box, 12.0)
    r = subprocess.run([os.path.expanduser("~/work/nav/navtile"), inp, out + ".tmp"] + SET)
    if r.returncode == 0: os.replace(out + ".tmp", out)
    else: open(out, "w").write("E %d\n" % r.returncode)
    n += 1
    # (keep the cache from growing without end: drop terrain / placements of rows already passed)
    for k in [k for k in w.cache if k[2] < ty - 1]: del w.cache[k]
    if len(w.wmo) > 400: w.wmo.clear()
    if len(w.m2) > 3000: w.m2.clear()
left = len(todo) - n
print("map", mid, "built", n, "left", left, "of", len(w.maid), "%.0fs" % (time.time() - t0), flush=True)
