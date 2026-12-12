# decode ForeverDB_Nav lua -> per tile polygons (same as NavMesh.lua)
import re, math
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
DEC = {c: i for i, c in enumerate(B64)}
def num(s, p, n):
    v, m = 0, 1
    for k in range(n): v += DEC[s[p + k]] * m; m *= 64
    return v
def load(fn, mp):
    txt = open(fn).read()
    i = txt.index("ForeverDBNav[%d]" % mp)
    head = txt[i:i+200]
    o = float(re.search(r"o = ([\d.]+)", head).group(1)); T = float(re.search(r"tile = ([\d.]+)", head).group(1))
    end = txt.find("ForeverDBNav[", i + 10)
    body = txt[i: end if end > 0 else len(txt)]
    tiles = {}
    for m in re.finditer(r'\["(\d+)_(\d+)"\]="([^"]*)"', body):
        tiles[(int(m.group(1)), int(m.group(2)))] = m.group(3)
    return o, T, tiles
def decode(o, T, tx, ty, s):
    X1, Y1 = o - ty * T, o - tx * T
    nv, np_, zb = num(s, 0, 3), num(s, 3, 3), num(s, 6, 3) - 2048
    iw = 3 if nv > 4095 else 2
    p = 9; V = []
    for k in range(nv):
        V.append((X1 - num(s, p, 2) / 2, Y1 - num(s, p + 2, 2) / 2, zb + num(s, p + 4, 3) / 2)); p += 7
    P = []
    for k in range(np_):
        h = DEC[s[p]]; p += 1
        area, n = h % 4, h // 4 + 3
        vs = []
        for j in range(n): vs.append(num(s, p, iw)); p += iw
        P.append((area, vs))
    return X1, Y1, V, P
