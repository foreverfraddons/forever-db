# bridges.py <lua> <map>: cut-off pieces that look like a bridge deck: over another floor, with a reached floor near
# (<= 12 yd, within 6 yd of height) at two or more places 15+ yd apart -> prepb<map>.json (same shape as prep.py's)
import sys, math, collections, json, os
fn, mp = sys.argv[1], int(sys.argv[2])
REACH = 200000; MARGIN = 30
exec(open("prep.py").read().split("spw = collections.defaultdict(list)")[0].replace("fn, mp, sf = sys.argv[1], int(sys.argv[2]), sys.argv[3]", ""))
byc = collections.defaultdict(list)
for i in range(NP): byc[comp[i]].append(i)
# reached polygons' rims: open edges sampled
src2 = open("gaps.py").read().split("def parea")[0]
rimR = collections.defaultdict(list)
out = []
cnt = 0
for c, ps in byc.items():
    if c in reached or A[c] < 60: continue
    # over a floor?
    under = False
    for i in ps[:50]:
        b = box[i]; x, y = (b[0] + b[1]) / 2, (b[2] + b[3]) / 2
        for j in G.get((int(x // 8), int(y // 8)), ()):
            if comp[j] != c and box[j][4] < b[4] - 2.5 and inside(polys[j][3], x, y): under = True; break
        if under: break
    if not under: continue
    # reached floors near the deck's polygons at about its height
    near = []
    for i in ps:
        b = box[i]
        for gx in range(int((b[0] - 12) // 8), int((b[1] + 12) // 8) + 1):
            for gy in range(int((b[2] - 12) // 8), int((b[3] + 12) // 8) + 1):
                for j in G.get((gx, gy), ()):
                    if comp[j] in reached and abs(box[j][4] - b[4]) < 3:
                        bj = box[j]
                        dx = max(0, bj[0] - b[1], b[0] - bj[1]); dy = max(0, bj[2] - b[3], b[2] - bj[3])
                        if math.hypot(dx, dy) <= 8: near.append(((bj[0] + bj[1]) / 2, (bj[2] + bj[3]) / 2))
    if len(near) < 2: continue
    # on opposite sides of the deck: two near floors 15+ yd apart with the deck between them
    cx = sum((box[i][0] + box[i][1]) / 2 for i in ps) / len(ps); cy = sum((box[i][2] + box[i][3]) / 2 for i in ps) / len(ps)
    nn = near[::max(1, len(near) // 150)]
    opp = False
    for a in nn:
        for b in nn:
            if math.dist(a, b) < 15: continue
            ux, uy = a[0] - cx, a[1] - cy; vx, vy = b[0] - cx, b[1] - cy
            la, lb = math.hypot(ux, uy), math.hypot(vx, vy)
            if la > 1 and lb > 1 and (ux * vx + uy * vy) / la / lb < -0.5: opp = True; break
        if opp: break
    if not opp: continue
    cnt += 1
    x0 = min(box[i][0] for i in ps) - MARGIN; x1 = max(box[i][1] for i in ps) + MARGIN
    y0 = min(box[i][2] for i in ps) - MARGIN; y1 = max(box[i][3] for i in ps) + MARGIN
    if (x1 - x0) * (y1 - y0) > 300 * 300: continue
    z0 = min(box[i][4] for i in ps) - 15; z1 = max(box[i][4] for i in ps) + 15
    tg = set()
    for gx in range(int(x0 // 8), int(x1 // 8) + 1):
        for gy in range(int(y0 // 8), int(y1 // 8) + 1):
            for i in G.get((gx, gy), ()):
                if comp[i] in reached and z0 <= box[i][4] <= z1: tg.add(i)
    tiles = sorted({(int((o - y) // T), int((o - x) // T)) for x in (x0, x1) for y in (y0, y1)})
    out.append(dict(c=c, A=A[c], spw=[], nspw=0, box=[x0, x1, y0, y1, z0, z1], tiles=tiles,
                    isl=[[list(map(lambda v: round(v, 2), q)) for q in polys[i][3]] for i in ps],
                    tgt=[[list(map(lambda v: round(v, 2), q)) for q in polys[i][3]] for i in tg]))
json.dump(dict(map=mp, out=out), open("prepb%d.json" % mp, "w"))
print("map", mp, "deck-like pieces", cnt, "to search", len(out), "tiles", len({tuple(t) for o_ in out for t in o_["tiles"]}))
