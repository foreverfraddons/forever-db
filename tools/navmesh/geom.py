# geom.py - the walkable-world triangles of one ADT tile (plus a border) from WoW Forever's CASC storage:
# terrain (MCVT, holes, deep water marked unwalkable), WMO collision (MOPY collision / render faces) and
# M2 collision meshes, placed from the tile's obj0 file (MODF / MDDF). World coords: X north, Y west, Z up.
import struct, math, os, sys
sys.path.insert(0, os.path.expanduser("~/work"))
import casc

TILE = 1600.0 / 3.0
CHUNK = TILE / 16.0
U = CHUNK / 8.0
O = 32 * TILE
SWIM = 1.5
ROADS = set()
_rf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roadfids.txt")
if os.path.exists(_rf):
    ROADS = set(int(l) for l in open(_rf) if l.strip().isdigit())

def _alpha(b, off, flags, big, nxt):
    """one layer's 64 x 64 alpha map from MCAL"""
    if flags & 0x200:                       # compressed (RLE) - always 8 bit
        out = bytearray(); i = off
        while len(out) < 4096 and i < len(b):
            c = b[i]; i += 1
            n = c & 0x7F
            if c & 0x80: out += bytes([b[i]]) * n; i += 1
            else: out += b[i:i + n]; i += n
        return bytes(out[:4096]).ljust(4096, b"\0")
    if big:
        return bytes(b[off:off + 4096]).ljust(4096, b"\0")
    out = bytearray()                       # 4 bit, two pixels a byte
    for c in b[off:off + 2048]:
        out.append((c & 0x0F) * 17); out.append((c >> 4) * 17)
    return bytes(out).ljust(4096, b"\0")

def road_mask(tex_mcnk, mdid, big):
    """-> 64 flags (sub-square r * 8 + q) where road textures cover over half, or None"""
    mcly = mcal = None
    for t2, b2 in chunks(tex_mcnk):
        if t2 == "MCLY": mcly = b2
        elif t2 == "MCAL": mcal = b2
    if not mcly: return None
    layers = []
    for k in range(len(mcly) // 16):
        tid, fl, off, eff = struct.unpack_from("<4I", mcly, k * 16)
        layers.append((mdid[tid] if tid < len(mdid) else 0, fl, off))
    if not any(f in ROADS for f, _, _ in layers): return None
    maps = [None] * len(layers)
    for k in range(1, len(layers)):
        if mcal is not None: maps[k] = _alpha(mcal, layers[k][2], layers[k][1], big, None)
    out = [False] * 64
    for r in range(8):
        for q in range(8):
            tot = [0.0] * len(layers)
            for k in range(1, len(layers)):
                m = maps[k]
                if m is None: continue
                acc = 0
                for yy in range(r * 8, r * 8 + 8, 2):
                    row = yy * 64
                    for xx in range(q * 8, q * 8 + 8, 2): acc += m[row + xx]
                tot[k] = acc / 16.0
            tot[0] = max(0.0, 255.0 - sum(tot[1:]))
            road = sum(tot[k] for k in range(len(layers)) if layers[k][0] in ROADS)
            out[r * 8 + q] = road >= 128
    return out
M2MIN = float(os.environ.get("M2MIN", "0"))
DETAIL = os.environ.get("DETAIL") == "1"
DOODADS = os.environ.get("DOODADS", "0") == "1"   # v3: WMOs' own doodads (bridges, stairs) - 0 = v2 behaviour
NO40 = os.environ.get("NO40", "1") == "1"
PHYS = os.environ.get("PHYS", "0") == "1"
WALL40 = os.environ.get("WALL40", "1") == "1"
WALL40_H = float(os.environ.get("WALL40_H", "2.0"))
WALL40_W = float(os.environ.get("WALL40_W", "1.5"))      # v4 (2026-12-15, N-3): 0x40 is the "wall surface" flag - steep 0x40 render faces are walls (Thunder Bluff's tents and longhouses); flat ones stay left out
COL40 = os.environ.get("COL40", "0") == "1"         # v3: keep 0x40 faces that are also collision (0x08)  # (v1-v3 took 0x40 for walk-through; v4: it is the wall-surface flag - flat 0x40 faces still left out, steep tall ones kept by WALL40)   # count "detail" render faces as solid too   # objects smaller than this across (yd) are left out; < 0 = no objects

def chunks(d):
    return casc.chunks(d)

class World:
    def __init__(self, storage, wdt_fid):
        self.s = storage
        self.maid = {}
        self.mphd = 0
        self.gwmo = []          # the WDT's own WMO placements (a map made of one model)
        self.dset = {}
        self.cache = {}
        self.wmo = {}
        self.m2 = {}
        for tag, body in chunks(storage.read(wdt_fid)):
            if tag == "MPHD": self.mphd = struct.unpack_from("<I", body, 0)[0]
            if tag == "MAID":
                for i in range(4096):
                    e = struct.unpack_from("<8I", body, i * 32)
                    if e[0]:
                        self.maid[(i % 64, i // 64)] = e      # (tx, ty) -> root, obj0, obj1, tex0, lod, ...
            # (v3) a map made of one WMO only (most dungeons: Deadmines, Scholomance ...): the WDT places it itself
            # (MODF); every tile its box touches gets built, with that WMO as its only geometry
            if tag == "MODF":
                for i in range(len(body) // 64):
                    nid, uid = struct.unpack_from("<2I", body, i * 64)
                    pos = struct.unpack_from("<3f", body, i * 64 + 8)
                    rot = struct.unpack_from("<3f", body, i * 64 + 20)
                    lo = struct.unpack_from("<3f", body, i * 64 + 32)
                    hi = struct.unpack_from("<3f", body, i * 64 + 44)
                    fl, dset, nset, sc = struct.unpack_from("<4H", body, i * 64 + 56)
                    if not nid: continue
                    self.dset[uid] = dset
                    bx = sorted([O - lo[2], O - hi[2]]); by = sorted([O - lo[0], O - hi[0]])
                    # (its own coordinates are the map's: world x, y, z = the model's x, y, z - checked against
                    # the dungeons' spawns; the box is then the model's own bounds)
                    self.gwmo.append(("gwmo", nid, uid, pos, rot, (sc / 1024.0) if (fl & 0x4) else 1.0, None))
        for i, p in enumerate(self.gwmo):
            mv, mt = self.wmo_tris(p[1], self.dset.get(p[2], 0))
            if not mv: continue
            # (checked against the dungeons' spawns - Blackrock Depths, Blackrock Spire, Wailing Caverns, Ragefire
            # Chasm: world x, y = minus the model's x, y - its placement at the map's middle, turned like any WMO)
            xs = [v[0] for v in mv]; ys = [v[1] for v in mv]
            x0, x1, y0, y1 = -max(xs), -min(xs), -max(ys), -min(ys)
            self.gwmo[i] = ("wmo", p[1], p[2], (O + p[3][0], p[3][1], O + p[3][2]), p[4], p[5], (x0, x1, y0, y1))
            for tx in range(int((O - y1) // TILE), int((O - y0) // TILE) + 1):
                for ty in range(int((O - x1) // TILE), int((O - x0) // TILE) + 1):
                    if 0 <= tx < 64 and 0 <= ty < 64 and (tx, ty) not in self.maid:
                        self.maid[(tx, ty)] = (0, 0, 0, 0, 0, 0, 0, 0)

    def read(self, fid):
        return self.s.read(fid) if fid else None

    # ---------- terrain ----------
    def terrain(self, tx, ty):
        key = ("t", tx, ty)
        if key in self.cache: return self.cache[key]
        e = self.maid.get((tx, ty))
        out = []
        d = self.read(e[0]) if e else None
        if d:
            mh2o = None
            mc = []
            for tag, body in chunks(d):
                if tag == "MCNK": mc.append(body)
                elif tag == "MH2O": mh2o = body
            tex = []; mdid = []
            td = self.read(e[3]) if (ROADS and len(e) > 3) else None
            if td:
                for tag, body in chunks(td):
                    if tag == "MDID": mdid = list(struct.unpack_from("<%dI" % (len(body) // 4), body, 0))
                    elif tag == "MCNK": tex.append(body)
            big = bool(self.mphd & 0x84)
            for idx, body in enumerate(mc):
                road = road_mask(tex[idx], mdid, big) if idx < len(tex) else None
                flags, ix, iy = struct.unpack_from("<3I", body, 0)
                px, py, pz = struct.unpack_from("<3f", body, 0x68)
                h = None
                for t2, b2 in chunks(body[128:]):
                    if t2 == "MCVT" and len(b2) >= 580: h = struct.unpack_from("<145f", b2, 0)
                if not h: continue
                if flags & 0x10000:
                    hires = struct.unpack_from("<Q", body, 0x14)[0]
                    hole = lambda r, q, hires=hires: (hires >> (r * 8 + q)) & 1   # (bound now: a bare closure would read the last chunk's holes)
                else:
                    lo = struct.unpack_from("<H", body, 0x3C)[0]
                    hole = lambda r, q, lo=lo: (lo >> ((r // 2) * 4 + q // 2)) & 1
                top = None
                if mh2o is not None:
                    off, layers, _ = struct.unpack_from("<3I", mh2o, (iy * 16 + ix) * 12)
                    for l in range(layers if off else 0):
                        hi = struct.unpack_from("<f", mh2o, off + l * 24 + 8)[0]
                        top = hi if top is None else max(top, hi)
                out.append((px, py, pz, h, hole, top, road))
        self.cache[key] = out
        return out

    def terrain_tris(self, tx, ty, box, V, T, A):
        x0, x1, y0, y1 = box
        for px, py, pz, h, hole, top, road in self.terrain(tx, ty):
            if px < x0 or px - CHUNK > x1 or py < y0 or py - CHUNK > y1: continue
            def ov(r, q): return (px - r * U, py - q * U, pz + h[r * 17 + q])
            def iv(r, q): return (px - (r + 0.5) * U, py - (q + 0.5) * U, pz + h[r * 17 + 9 + q])
            for r in range(8):
                for q in range(8):
                    if hole(r, q): continue
                    m = iv(r, q)
                    if m[0] + U < x0 or m[0] - U > x1 or m[1] + U < y0 or m[1] - U > y1: continue
                    # (2 = deep water: you swim; 3 = road; 1 = other ground)
                    a = 2 if (top is not None and top - m[2] > SWIM) else (3 if road and road[r * 8 + q] else 1)
                    c = [ov(r, q), ov(r, q + 1), ov(r + 1, q + 1), ov(r + 1, q)]
                    for k in range(4):
                        add_tri(V, T, A, c[k], c[(k + 1) % 4], m, a)

    # ---------- placements ----------
    def placements(self, tx, ty):
        key = ("p", tx, ty)
        if key in self.cache: return self.cache[key]
        e = self.maid.get((tx, ty))
        out = []
        d = self.read(e[1]) if e else None
        if d:
            for tag, body in chunks(d):
                if tag == "MODF":
                    for i in range(len(body) // 64):
                        nid, uid = struct.unpack_from("<2I", body, i * 64)
                        pos = struct.unpack_from("<3f", body, i * 64 + 8)
                        rot = struct.unpack_from("<3f", body, i * 64 + 20)
                        lo = struct.unpack_from("<3f", body, i * 64 + 32)
                        hi = struct.unpack_from("<3f", body, i * 64 + 44)
                        fl, dset, nset, sc = struct.unpack_from("<4H", body, i * 64 + 56)
                        if fl & 0x8:
                            self.dset[uid] = dset
                            bx = sorted([O - lo[2], O - hi[2]]); by = sorted([O - lo[0], O - hi[0]])
                            out.append(("wmo", nid, uid, pos, rot, (sc / 1024.0) if (fl & 0x4) else 1.0, (bx[0], bx[1], by[0], by[1])))
                elif tag == "MDDF":
                    for i in range(len(body) // 36):
                        nid, uid = struct.unpack_from("<2I", body, i * 36)
                        pos = struct.unpack_from("<3f", body, i * 36 + 8)
                        rot = struct.unpack_from("<3f", body, i * 36 + 20)
                        sc, fl = struct.unpack_from("<2H", body, i * 36 + 32)
                        if fl & 0x40:
                            out.append(("m2", nid, uid, pos, rot, sc / 1024.0, None))
        self.cache[key] = out
        return out

    def wmo_tris(self, fid, dset=0):
        if (fid, dset) in self.wmo: return self.wmo[(fid, dset)]
        V, T = [], []
        root = self.read(fid)
        groups = []
        mods = modi = modd = None
        if root:
            ng = 0
            for tag, body in chunks(root):
                if tag == "MOHD": ng = struct.unpack_from("<I", body, 4)[0]
                elif tag == "GFID": groups = list(struct.unpack_from("<%dI" % (len(body) // 4), body, 0))
                elif tag == "MODS": mods = body
                elif tag == "MODI": modi = struct.unpack_from("<%dI" % (len(body) // 4), body, 0)
                elif tag == "MODD": modd = body
            groups = groups[:ng] if ng else groups
        # the model's own doodads (v3, 2026-12-11: the Undercity's bridges are doodads of its WMO): set 0 (always) and
        # the placement's set; each M2's collision, turned by its quaternion, scaled, moved - in the WMO's own space
        if DOODADS and mods and modi and modd:
            sets = [0] + ([dset] if dset and dset * 32 + 32 <= len(mods) else [])
            for si in sets:
                start, count = struct.unpack_from("<2I", mods, si * 32 + 20)
                for k in range(start, min(start + count, len(modd) // 40)):
                    ni = struct.unpack_from("<I", modd, k * 40)[0] & 0xFFFFFF
                    if ni >= len(modi) or not modi[ni]: continue
                    px, py, pz, qx, qy, qz, qw, sc = struct.unpack_from("<8f", modd, k * 40 + 4)
                    mv, mt = self.m2_tris(modi[ni])
                    if not mt: continue
                    if M2MIN > 0:
                        xs = [v[0] for v in mv]; ys = [v[1] for v in mv]
                        if max(max(xs) - min(xs), max(ys) - min(ys)) * sc < M2MIN: continue
                    R = ((1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)),
                         (2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)),
                         (2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)))
                    base = len(V)
                    for v in mv:
                        V.append((px + sc * (R[0][0] * v[0] + R[0][1] * v[1] + R[0][2] * v[2]),
                                  py + sc * (R[1][0] * v[0] + R[1][1] * v[1] + R[1][2] * v[2]),
                                  pz + sc * (R[2][0] * v[0] + R[2][1] * v[1] + R[2][2] * v[2])))
                    for t in mt: T.append((base + t[0], base + t[1], base + t[2]))
        for gfid in groups:
            g = self.read(gfid)
            if not g: continue
            for tag, body in chunks(g):
                if tag != "MOGP": continue
                # (v5: antiportal groups only tell the game what not to draw - never solid. Their sheets shut Lordaeron's archways)
                if struct.unpack_from("<I", body, 8)[0] & 0x04000000: continue
                mopy = movi = movt = None
                step = 2
                for t2, b2 in chunks(body[0x44:]):
                    if t2 == "MOPY": mopy = b2
                    elif t2 == "MPY2": mopy = b2; step = 4         # (newer models: uint16 flags, uint16 material)
                    elif t2 == "MOVI": movi = struct.unpack_from("<%dH" % (len(b2) // 2), b2, 0)
                    elif t2 == "MOVX": movi = struct.unpack_from("<%dI" % (len(b2) // 4), b2, 0)
                    elif t2 == "MOVT": movt = struct.unpack_from("<%df" % (len(b2) // 4), b2, 0)
                if not (mopy and movi and movt): continue
                base = len(V)
                for k in range(len(movt) // 3): V.append((movt[k * 3], movt[k * 3 + 1], movt[k * 3 + 2]))
                for i in range(min(len(mopy) // step, len(movi) // 3)):
                    f = mopy[i * step]
                    render = (f & 0x20) and (DETAIL or not (f & 0x04))
                    # 0x40 marks faces you can walk through - but only render faces; a 0x08 collision face is solid
                    # whatever else it has (v3: the Undercity's bridge decks are 0x48 collision-only faces)
                    # (PHYS=1, tried 2026-12-24, not used: the rule servers use - solid = collision (0x08), or drawn (0x20) and not detail
                    # (0x04), whatever 0x40 says. Opens Jandice's door in Scholomance, but cuts Dire Maul in two and has fewer creatures on a floor)
                    if PHYS:
                        if (f & 0x08) or ((f & 0x20) and not (f & 0x04)):
                            T.append((base + movi[i * 3], base + movi[i * 3 + 1], base + movi[i * 3 + 2]))
                        continue
                    if NO40 and (f & 0x40) and not (COL40 and (f & 0x08)):
                        # (detail or not: Thunder Bluff's longhouse walls are 0x64 - render, detail, wall)
                        if not (WALL40 and (f & 0x20)): continue
                        # (a wall: steep in the model's own space - WMOs stand upright)
                        pa = movt[movi[i*3]*3:movi[i*3]*3+3]; pb = movt[movi[i*3+1]*3:movi[i*3+1]*3+3]; pc = movt[movi[i*3+2]*3:movi[i*3+2]*3+3]
                        ux, uy, uz = pb[0]-pa[0], pb[1]-pa[1], pb[2]-pa[2]; vx, vy, vz = pc[0]-pa[0], pc[1]-pa[1], pc[2]-pa[2]
                        nx, ny, nz = uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx
                        L = (nx*nx + ny*ny + nz*nz) ** 0.5
                        if L <= 0 or abs(nz) / L > 0.64: continue      # (too steep to walk on: 50 degrees, the walking limit)
                        # (and tall - a wall, not a banister / step / trim: Ironforge's narrow stairs lost their way with
                        # every 0x40 rail in)
                        if max(pa[2], pb[2], pc[2]) - min(pa[2], pb[2], pc[2]) < WALL40_H: continue
                        # (and wide - a pillar's thin facets stay out: Ironforge's stairway pillar)
                        hw = max(((pa[0]-pb[0])**2 + (pa[1]-pb[1])**2) ** 0.5, ((pb[0]-pc[0])**2 + (pb[1]-pc[1])**2) ** 0.5,
                                 ((pa[0]-pc[0])**2 + (pa[1]-pc[1])**2) ** 0.5)
                        if hw < WALL40_W: continue
                        # (kept as a wall whatever "render" says - a detail wall (0x64) would fail the test below)
                        T.append((base + movi[i * 3], base + movi[i * 3 + 1], base + movi[i * 3 + 2]))
                        continue
                    if (f & 0x08) or render:
                        T.append((base + movi[i * 3], base + movi[i * 3 + 1], base + movi[i * 3 + 2]))
        self.wmo[(fid, dset)] = (V, T)
        return self.wmo[(fid, dset)]

    def m2_tris(self, fid):
        if fid in self.m2: return self.m2[fid]
        V, T = [], []
        d = self.read(fid)
        md = None
        if d:
            if d[:4] == b"MD21":
                for tag, body in chunks(d):
                    if tag in ("MD21", "12DM"): md = body; break      # (M2 chunk ids aren't stored reversed)
            elif d[:4] == b"MD20":
                md = d
        if md and len(md) > 0xE8:
            ni, oi = struct.unpack_from("<2I", md, 0xD8)
            nv, ov = struct.unpack_from("<2I", md, 0xE0)
            if ni and nv and oi + ni * 2 <= len(md) and ov + nv * 12 <= len(md):
                idx = struct.unpack_from("<%dH" % ni, md, oi)
                pts = struct.unpack_from("<%df" % (nv * 3), md, ov)
                V = [(pts[k * 3], pts[k * 3 + 1], pts[k * 3 + 2]) for k in range(nv)]
                T = [(idx[k * 3], idx[k * 3 + 1], idx[k * 3 + 2]) for k in range(ni // 3)]
        self.m2[fid] = (V, T)
        return self.m2[fid]

def rot_matrix(rot):
    # yaw = rot.y + 180 degrees (checked: Orgrimmar's model puts 57 of 58 vendors on its floors this way, at most 35
    # any other way), then pitch rot.x, roll rot.z
    z, y, x = math.radians(rot[1] + 180.0), math.radians(rot[0]), math.radians(rot[2])
    cz, sz, cy, sy, cx, sx = math.cos(z), math.sin(z), math.cos(y), math.sin(y), math.cos(x), math.sin(x)
    return ((cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
            (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
            (-sy, cy * sx, cy * cx))

def place(V, T, pos, rot, sc, box, Vout, Tout, Aout):
    R = rot_matrix(rot)
    P = (O - pos[2], O - pos[0], pos[1])
    W = []
    for v in V:
        x, y, z = v[0] * sc, v[1] * sc, v[2] * sc
        W.append((P[0] + R[0][0] * x + R[0][1] * y + R[0][2] * z,
                  P[1] + R[1][0] * x + R[1][1] * y + R[1][2] * z,
                  P[2] + R[2][0] * x + R[2][1] * y + R[2][2] * z))
    x0, x1, y0, y1 = box
    n = 0
    for a, b, c in T:
        if a >= len(W) or b >= len(W) or c >= len(W): continue
        pa, pb, pc = W[a], W[b], W[c]
        if max(pa[0], pb[0], pc[0]) < x0 or min(pa[0], pb[0], pc[0]) > x1: continue
        if max(pa[1], pb[1], pc[1]) < y0 or min(pa[1], pb[1], pc[1]) > y1: continue
        add_tri(Vout, Tout, Aout, pa, pb, pc, 1)
        n += 1
    return n

def place_local(V, T, box, Vout, Tout, Aout):
    """a map's own WMO (a dungeon): its coordinates are the world's"""
    x0, x1, y0, y1 = box
    for a, b, c in T:
        if a >= len(V) or b >= len(V) or c >= len(V): continue
        pa, pb, pc = V[a], V[b], V[c]
        if max(pa[0], pb[0], pc[0]) < x0 or min(pa[0], pb[0], pc[0]) > x1: continue
        if max(pa[1], pb[1], pc[1]) < y0 or min(pa[1], pb[1], pc[1]) > y1: continue
        add_tri(Vout, Tout, Aout, pa, pb, pc, 1)

def add_tri(V, T, A, a, b, c, area):
    n = len(V)
    V.extend((a, b, c))
    T.append((n, n + 1, n + 2))
    A.append(area)

LAST_WMO = 0
def tile_geometry(w, tx, ty, border):
    """-> V (world xyz), T, A, box (x0, x1, y0, y1) of the tile itself"""
    X1 = O - ty * TILE; X0 = X1 - TILE
    Y1 = O - tx * TILE; Y0 = Y1 - TILE
    box = (X0 - border, X1 + border, Y0 - border, Y1 + border)
    V, T, A = [], [], []
    seen = set()
    global LAST_WMO
    LAST_WMO = 0            # (v3) WMO faces in this tile: buildings, cities, dungeons get the finer outline
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if (tx + dx, ty + dy) not in w.maid: continue
            w.terrain_tris(tx + dx, ty + dy, box, V, T, A)
            for kind, fid, uid, pos, rot, sc, ext in w.placements(tx + dx, ty + dy) + w.gwmo:
                if uid in seen: continue
                if ext and (ext[1] < box[0] or ext[0] > box[1] or ext[3] < box[2] or ext[2] > box[3]): continue
                seen.add(uid)
                if kind == "wmo":
                    mv, mt = w.wmo_tris(fid, w.dset.get(uid, 0))
                else:
                    P = (O - pos[2], O - pos[0])
                    if P[0] < box[0] - 60 or P[0] > box[1] + 60 or P[1] < box[2] - 60 or P[1] > box[3] + 60: continue
                    mv, mt = w.m2_tris(fid)
                    if mt and M2MIN > 0:
                        xs = [v[0] for v in mv]; ys = [v[1] for v in mv]
                        if max(max(xs) - min(xs), max(ys) - min(ys)) * sc < M2MIN: continue
                    if M2MIN < 0: continue
                if mt:
                    k = place(mv, mt, pos, rot, sc, box, V, T, A)
                    if kind == "wmo": LAST_WMO += k
    return V, T, A, (X0, X1, Y0, Y1)

def write_input(path, V, T, A, tilebox, border):
    # Recast space: x = world X, y = Z (up), z = world Y
    X0, X1, Y0, Y1 = tilebox
    zs = [v[2] for v in V] or [0.0]
    bmin = (X0, min(zs) - 1, Y0); bmax = (X1, max(zs) + 3, Y1)
    with open(path, "wb") as f:
        f.write(struct.pack("<2i", len(V), len(T)))
        f.write(struct.pack("<3f", *bmin)); f.write(struct.pack("<3f", *bmax)); f.write(struct.pack("<f", border))
        f.write(b"".join(struct.pack("<3f", v[0], v[2], v[1]) for v in V))
        f.write(b"".join(struct.pack("<3i", *t) for t in T))
        f.write(bytes(A))
