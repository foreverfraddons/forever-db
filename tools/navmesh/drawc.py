# drawc.py <tile txt> <x> <y> <zlo> <zhi> <png> <half> [seed x y z]: polygons in the z band, filled by height; the component of the seed polygon in blue, other components outlined red
import sys, collections
from PIL import Image, ImageDraw
from islands import load
fn, cx, cy, zlo, zhi, png, H = sys.argv[1], *map(float, sys.argv[2:6]), sys.argv[6], float(sys.argv[7])
sx, sy, sz = map(float, sys.argv[8:11])
S = 900 / (2 * H)
def px(x, y): return ((cy - y + H) * S, (cx - x + H) * S)
Vt, P = load(fn)
par = list(range(len(P)))
def f(i):
    while par[i] != i: par[i] = par[par[i]]; i = par[i]
    return i
for i, (vs, nb) in enumerate(P):
    for x in nb:
        if 0 <= x < len(P): par[f(i)] = f(x)
def inside(pts, x, y):
    c = False
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[i-1]
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1)+x1: c = not c
    return c
seed = None
for i, (vs, nb) in enumerate(P):
    pts = [Vt[v] for v in vs]
    if inside([(p[0], p[1]) for p in pts], sx, sy) and abs(sum(p[2] for p in pts)/len(pts) - sz) < 4: seed = f(i)
img = Image.new("RGB", (900, 900)); dr = ImageDraw.Draw(img)
L = []
for i, (vs, nb) in enumerate(P):
    pts = [Vt[v] for v in vs]; z = sum(p[2] for p in pts) / len(pts)
    if zlo <= z <= zhi: L.append((z, i, pts))
for z, i, pts in sorted(L):
    g = int(50 + 180 * (z - zlo) / (zhi - zlo))
    col = (g // 3, g // 2, g) if f(i) == seed else (g, g // 3, g // 3)
    dr.polygon([px(p[0], p[1]) for p in pts], fill=col, outline=(0, 0, 0))
a, b = px(sx, sy); dr.ellipse([a - 5, b - 5, a + 5, b + 5], outline=(255, 255, 0))
img.save(png)
