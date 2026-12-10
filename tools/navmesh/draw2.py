# draw2.py <in.bin> <out.txt> <x> <y> <zlo> <zhi> <png> [half size yd]: top view: input triangles in the z band (grey = walkable slope, red = steep), navmesh polygons outlined (blue = big area, green = islands)
import sys, struct, math, collections
from PIL import Image, ImageDraw
binf, txt, cx, cy, zlo, zhi, png = sys.argv[1], sys.argv[2], *map(float, sys.argv[3:7]), sys.argv[7]
H = float(sys.argv[8]) if len(sys.argv) > 8 else 40; S = 800 / (2 * H)
def px(x, y): return ((cy - y + H) * S, (cx - x + H) * S)   # north (+X) up, west (+Y) left
d = open(binf, "rb").read()
nv, nt = struct.unpack_from("<2i", d, 0); o = 8 + 12 + 12 + 4
V = [struct.unpack_from("<3f", d, o + 12 * i) for i in range(nv)]; o += 12 * nv
T = [struct.unpack_from("<3i", d, o + 12 * i) for i in range(nt)]
img = Image.new("RGB", (800, 800), (0, 0, 0)); dr = ImageDraw.Draw(img)
tris = []
for t in T:
    p = [V[i] for i in t]   # recast space x, y(up), z
    if not all(abs(q[0] - cx) < H + 5 and abs(q[2] - cy) < H + 5 for q in p): continue
    zm = sum(q[1] for q in p) / 3
    if not (zlo <= zm <= zhi): continue
    ux, uy, uz = p[1][0] - p[0][0], p[1][1] - p[0][1], p[1][2] - p[0][2]
    vx, vy, vz = p[2][0] - p[0][0], p[2][1] - p[0][1], p[2][2] - p[0][2]
    n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx); L = math.sqrt(sum(c * c for c in n)) or 1
    tris.append((zm, p, abs(n[1]) / L))
for zm, p, ny in sorted(tris):
    g = int(60 + 180 * (zm - zlo) / max(1, zhi - zlo))
    col = (g, g, g) if ny > math.cos(math.radians(50)) else (g, 30, 30)
    dr.polygon([px(q[0], q[2]) for q in p], fill=col)
Vt, P = [], []
for l in open(txt):
    q = l.split()
    if q[0] == "V": Vt.append((float(q[1]), float(q[3]), float(q[2])))
    elif q[0] == "P":
        n = int(q[1]); P.append(([int(x) for x in q[2:2+n]], [int(x) for x in q[2+n:2+2*n]]))
par = list(range(len(P)))
def f(i):
    while par[i] != i: par[i] = par[par[i]]; i = par[i]
    return i
for i, (vs, nb) in enumerate(P):
    for x in nb:
        if 0 <= x < len(P): par[f(i)] = f(x)
size = collections.Counter(f(i) for i in range(len(P))); big = max(size, key=size.get)
for i, (vs, nb) in enumerate(P):
    pts = [Vt[v] for v in vs]
    zm = sum(p[2] for p in pts) / len(pts)
    if not (zlo <= zm <= zhi): continue
    dr.polygon([px(p[0], p[1]) for p in pts], outline=(60, 120, 255) if f(i) == big else (0, 255, 0))
dr.ellipse([px(cx, cy)[0] - 4, px(cx, cy)[1] - 4, px(cx, cy)[0] + 4, px(cx, cy)[1] + 4], outline=(255, 255, 0))
import os
for l in open(os.path.expanduser("~/work/nav/spwz0.txt")):
    k, x, y, z = l.split(); x, y, z = float(x), float(y), float(z)
    if abs(x - cx) < H and abs(y - cy) < H and zlo <= z <= zhi:
        a, b = px(x, y); dr.ellipse([a - 3, b - 3, a + 3, b + 3], fill=(255, 0, 255))
img.save(png)
