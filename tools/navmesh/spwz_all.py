# spwz_dump.py <ForeverDB addon folder> [out dir]: ForeverDB spwz -> spwz0.txt / spwz1.txt (key x y z lines) for reach.py
import re, os, sys
src = sys.argv[1]; dst = os.path.expanduser(sys.argv[2] if len(sys.argv) > 2 else "~/work/nav")
import collections; out = collections.defaultdict(list)
for fn in sorted(os.listdir(src)):
    if not fn.endswith(".lua"): continue
    on = False
    for l in open(os.path.join(src, fn), encoding="utf-8", errors="replace"):
        if "local t = D.spwz" in l: on = True; continue
        if on and l.startswith("end)()"): on = False; continue
        if on:
            m = re.match(r't\["([co]\d+)"\]=\{(.*)\}\s*$', l.strip())
            if not m: continue
            for g in re.findall(r"\{([-\d.,]+)\}", m.group(2)):
                v = [float(x) for x in g.split(",")]
                mp = int(v[0])
                for i in range(1, len(v) - 2, 3):
                    out[mp].append((m.group(1), v[i], v[i + 1], v[i + 2]))
for mp, L in out.items():
    open(os.path.join(dst, "spwz%d.txt" % mp), "w").write("".join("%s %.1f %.1f %.1f\n" % t for t in L))
    print(mp, len(L))
