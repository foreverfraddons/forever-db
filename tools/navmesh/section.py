# section.py <in.bin> <x> <y> <dirx> <diry> <half len> <png> [zlo zhi]: vertical cut through the input triangles along a line (s, z); navmesh polygons from <txt> in blue
import sys, struct, math
from PIL import Image, ImageDraw
binf = sys.argv[1]; cx, cy, dx, dy, L = map(float, sys.argv[2:7]); png = sys.argv[7]
zlo, zhi = (float(sys.argv[8]), float(sys.argv[9])) if len(sys.argv) > 9 else (-80, -20)
txt = sys.argv[10] if len(sys.argv) > 10 else None
n = math.hypot(dx, dy); dx /= n; dy /= n
d = open(binf, "rb").read()
nv, nt = struct.unpack_from("<2i", d, 0); o = 8 + 28
V = [struct.unpack_from("<3f", d, o + 12 * i) for i in range(nv)]; o += 12 * nv
T = [struct.unpack_from("<3i", d, o + 12 * i) for i in range(nt)]
W, H = 1200, 600
img = Image.new("RGB", (W, H)); dr = ImageDraw.Draw(img)
def P(s, z): return ((s + L) / (2 * L) * W, H - (z - zlo) / (zhi - zlo) * H)
for t in T:
    pts = [(V[i][0], V[i][2], V[i][1]) for i in t]   # world x, y, z
    # cut the triangle with the plane through the line (perpendicular distance 0)
    ds = [(p[0] - cx) * -dy + (p[1] - cy) * dx for p in pts]
    seg = []
    for a in range(3):
        b = (a + 1) % 3
        if (ds[a] > 0) != (ds[b] > 0):
            k = ds[a] / (ds[a] - ds[b]); q = [pts[a][j] + k * (pts[b][j] - pts[a][j]) for j in range(3)]
            seg.append(((q[0] - cx) * dx + (q[1] - cy) * dy, q[2]))
    if len(seg) == 2 and all(abs(s) <= L for s, _ in seg):
        dr.line([P(*seg[0]), P(*seg[1])], fill=(230, 230, 230), width=1)
for z in range(int(zlo), int(zhi) + 1, 5):
    dr.text((2, P(0, z)[1] - 6), str(z), fill=(255, 255, 0))
dr.line([P(0, zlo), P(0, zhi)], fill=(255, 255, 0))
img.save(png)
