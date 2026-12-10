# encode.py <raw dir> <mapID> <out.lua|out.json>: the navmesh tiles -> ForeverDB_Nav strings
#
# Per tile one string, base-64 (A-Z a-z 0-9 + /, 6 bits a char), little numbers first:
#   header: nv (3 chars), np (3 chars), zbase (3 chars, yards + 2048)
#   verts : nv x [ x (2 chars, half yards from the tile's north edge, 0 - 1090), y (2 chars, the same from its
#           east edge), z (3 chars, half yards above zbase) ]
#   polys : np x [ area + (n - 3) * 4 (1 char: area 1 ground, 2 deep water, 3 road; n = 3 - 6 corners),
#           n vertex indices (2 chars each; 3 when the tile has more than 4,095 vertices) ]
# Neighbours aren't stored: polygons that share an edge (two vertices) are neighbours, and across tile edges
# those whose edges lie on the same line overlap. World X = north edge - x / 2, Y = east edge - y / 2.
import sys, os, glob, json
TILE = 1600.0 / 3.0
O = 32 * TILE
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
def enc(v, n):
    s = ""
    for _ in range(n):
        s += B64[v & 63]; v >>= 6
    return s
def tile_string(path, tx, ty):
    V, P = [], []
    for l in open(path):
        s = l.split()
        if s[0] == "V": V.append((float(s[1]), float(s[2]), float(s[3])))     # X, Z, Y
        elif s[0] == "P":
            n = int(s[1]); P.append(([int(x) for x in s[2:2 + n]], int(s[-1])))
    if not P: return None
    X1 = O - ty * TILE; Y1 = O - tx * TILE
    zb = int(min(v[1] for v in V)) - 1
    out = [enc(len(V), 3), enc(len(P), 3), enc(zb + 2048, 3)]
    for x, z, y in V:
        qx = max(0, min(4095, int(round((X1 - x) * 2))))
        qy = max(0, min(4095, int(round((Y1 - y) * 2))))
        qz = max(0, min(262143, int(round((z - zb) * 2))))
        out.append(enc(qx, 2) + enc(qy, 2) + enc(qz, 3))
    iw = 3 if len(V) > 4095 else 2      # vertex index width
    for vs, a in P:
        a = a if a in (1, 2, 3) else 1
        out.append(B64[a + (len(vs) - 3) * 4] + "".join(enc(i, iw) for i in vs))
    return "".join(out)
if __name__ == "__main__":
    raw, mid, dst = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    tiles = {}
    for f in glob.glob(os.path.join(raw, "*.txt")):
        tx, ty = map(int, os.path.basename(f)[:-4].split("_"))
        s = tile_string(f, tx, ty)
        if s: tiles["%d_%d" % (tx, ty)] = s
    if dst.endswith(".json"):
        json.dump({"tile": round(TILE, 3), "o": round(O, 2), "tiles": tiles}, open(dst, "w"), sort_keys=True)
    else:
        with open(dst, "w") as f:
            f.write("ForeverDBNav = ForeverDBNav or {}\nForeverDBNav[%d] = { v = 2, o = %.2f, tile = %.3f, tiles = {\n" % (mid, O, TILE))
            for k in sorted(tiles): f.write('["%s"]="%s",\n' % (k, tiles[k]))
            f.write("}}\n")
    print(mid, len(tiles), "tiles", sum(len(v) for v in tiles.values()), "chars")
