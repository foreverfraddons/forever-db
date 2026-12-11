# wmoflags.py <tx> <ty> <wmo fid> <x0> <x1> <y0> <y1> <z0> <z1>: MOPY flag / material counts of a WMO's faces in a world box (upward faces only)
import sys, os, struct, collections
sys.path.insert(0, os.path.expanduser("~/work")); sys.path.insert(0, os.path.expanduser("~/work/nav"))
import casc, geom
s = casc.Storage(os.path.expanduser("~/mnt/World of Warcraft"), "wowf"); w = geom.World(s, int(os.environ.get("MAPF", "775971")))
tx, ty, wf = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]); x0, x1, y0, y1, z0, z1 = map(float, sys.argv[4:10])
pl = [p for p in w.placements(tx, ty) if p[1] == wf][0]
kind, fid, uid, pos, rot, sc, ext = pl
R = geom.rot_matrix(rot); P = (geom.O - pos[2], geom.O - pos[0], pos[1])
def tw(v): return (P[0] + R[0][0]*v[0] + R[0][1]*v[1] + R[0][2]*v[2], P[1] + R[1][0]*v[0] + R[1][1]*v[1] + R[1][2]*v[2], P[2] + R[2][0]*v[0] + R[2][1]*v[1] + R[2][2]*v[2])
root = w.read(fid)
for tag, body in geom.chunks(root):
    if tag == "MOHD": ng = struct.unpack_from("<I", body, 4)[0]
    elif tag == "GFID": groups = list(struct.unpack_from("<%dI" % (len(body)//4), body))[:ng]
hist = collections.Counter()
for gi, gfid in enumerate(groups):
    g = w.read(gfid)
    if not g: continue
    for tag, body in geom.chunks(g):
        if tag != "MOGP": continue
        mopy = movi = movt = None; step = 2
        for t2, b2 in geom.chunks(body[0x44:]):
            if t2 == "MOPY": mopy = b2
            elif t2 == "MPY2": mopy = b2; step = 4
            elif t2 == "MOVI": movi = struct.unpack_from("<%dH" % (len(b2)//2), b2)
            elif t2 == "MOVX": movi = struct.unpack_from("<%dI" % (len(b2)//4), b2)
            elif t2 == "MOVT": movt = struct.unpack_from("<%df" % (len(b2)//4), b2)
        if not (mopy and movi and movt): continue
        for i in range(min(len(mopy)//step, len(movi)//3)):
            pts = [tw(movt[movi[i*3+j]*3:movi[i*3+j]*3+3]) for j in range(3)]
            cx = sum(p[0] for p in pts)/3; cy = sum(p[1] for p in pts)/3; cz = sum(p[2] for p in pts)/3
            if not (x0 < cx < x1 and y0 < cy < y1 and z0 < cz < z1): continue
            ux, uy, uz = [pts[1][k]-pts[0][k] for k in range(3)]; vx, vy, vz = [pts[2][k]-pts[0][k] for k in range(3)]
            nz = ux*vy - uy*vx; L = ((uy*vz-uz*vy)**2 + (uz*vx-ux*vz)**2 + nz**2) ** 0.5 or 1
            if abs(nz) / L < 0.6: continue
            f = mopy[i*step]
            hist[(gi, hex(f), "up" if nz > 0 else "down")] += 1
for k, v in sorted(hist.items(), key=lambda kv: -kv[1])[:25]: print(k, v)
