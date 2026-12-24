# batch.py <wow path> <mapID> <seconds>: builds the next tiles of a continent that aren't done yet, within the time given
import sys, os, re, time, subprocess
sys.path.insert(0, os.path.expanduser("~/work")); sys.path.insert(0, os.path.expanduser("~/work/nav"))
import casc, geom
MAPS = {1: 782779, 0: 775971}
if os.environ.get("MAPF"): MAPS[int(sys.argv[2])] = int(os.environ["MAPF"])
SET = os.environ.get("SET", "0.5,0.25,6,12,0,1.6,1.6,0.5").split(",")   # cs, ch, simplification (cells), island, edge, head room, step, radius (v2: cell 0.5 joins narrow stairs)
# (v3) tiles with buildings / caves (WMO faces): outline error 2 cells instead of 6 - with 6 (3 yd) narrow spiral and
# tower stairs lost their outline and the floors above them became islands (Stormwind 30_48: tower floor 102 joined)
SETW = os.environ.get("SETW", "0.5,0.25,2,12,0,1.6,1.6,0.5").split(",")
MIN_WMO = int(os.environ.get("MIN_WMO", "200"))   # WMO faces in a tile for the finer outline
# (v3) MAPF=<WDT file id> builds any other map (dungeons: tools/navmesh/dungeons.txt)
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
    r = subprocess.run([os.path.expanduser("~/work/nav/navtile"), inp, out + ".tmp"] + (SETW if geom.LAST_WMO >= MIN_WMO else SET), stderr=subprocess.PIPE, text=True)
    # (v5: navtile says how many floors it couldn't cut into polygons at first, and how many are still left out)
    fl = [l for l in (r.stderr or "").splitlines() if l.startswith("FLOORS ")] or ["FLOORS 0 0 0 0"]
    open("%s/floors.log" % outdir, "a").write("%d_%d %s\n" % (tx, ty, fl[-1]))
    if r.returncode == 0: os.replace(out + ".tmp", out)
    else: open(out, "w").write("E %d\n" % r.returncode)
    n += 1
    # (keep the cache from growing without end: drop terrain / placements of rows already passed)
    for k in [k for k in w.cache if k[2] < ty - 1]: del w.cache[k]
    if len(w.wmo) > 400: w.wmo.clear()
    if len(w.m2) > 3000: w.m2.clear()
left = len(todo) - n
if left == 0 and os.path.exists("%s/floors.log" % outdir):
    # (each tile's last line counts: a tile built again writes a new one)
    last = {l.split()[0]: l.split() for l in open("%s/floors.log" % outdir)}
    bad = sorted(k for k, q in last.items() if q[4] != "0" or q[5] != "0")
    failed = sorted(k[:-4] for k in os.listdir(outdir) if re.fullmatch(r"\d+_\d+\.txt", k) and open("%s/%s" % (outdir, k)).read(1) == "E")
    if bad: print("FLOORS LEFT OUT in", bad, "- see floors.log")
    if failed: print("TILES THAT FAILED:", failed)
    if not bad and not failed: print("no floor left out (%d tiles had one cut again)" % sum(q[2] != "0" for q in last.values()))
print("map", mid, "built", n, "left", left, "of", len(w.maid), "%.0fs" % (time.time() - t0), flush=True)
