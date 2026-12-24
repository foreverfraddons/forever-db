# addways.py <base links.lua> <nav folder> <ways.json> <out.lua>: add the ways found (ways.py) to the links; each end is seated on
# its own piece - where the first / last spot falls on another floor just over or under it, one more point further
# in on the piece's own polygon (convex: a straight walk inside it)
import json,re,math,os,sys,collections,shutil
from navcmp import M,inside
BASE,NAV,WAYS,OUT=sys.argv[1:5]
# (<nav folder>'s own links file is overwritten with the base links; prepc<map>.json in the current folder: the run ways.json came from)
W=json.load(open(WAYS));old=open(BASE).read();L=NAV+"/ForeverDB_Nav_Links.lua"
if os.path.abspath(BASE)!=os.path.abspath(L):shutil.copy(BASE,L)
out=[old.split("if ForeverDBNav[0]")[0].rstrip("\n")]
for mp in(0,1):
    k=old.index("[%d].links"%mp);k2=old.find("].links",k+12);t=old[k:k2 if k2>0 else len(old)]
    m=M(NAV,mp);keep=[];drop=0
    for l in re.findall(r"\{([-\d.,]+)\}",t):
        v=list(map(float,l.split(",")))
        if m.at(v[0],v[1],v[2],4) is None or m.at(*v[-3:],4) is None:drop+=1;continue
        keep.append([v[i:i+3] for i in range(0,len(v),3)])
    n0=len(keep);J={str(o["c"]):o for o in json.load(open("prepc%d.json"%mp))["out"]};why=collections.Counter();ext=0
    if any(k not in J for k in W[str(mp)]):sys.exit("ways.json and prepc%d.json aren't from the same run"%mp)
    def seat(p,polys,ok):
        i=m.at(*p,4)
        if i is not None and ok(m.f(i)):return []
        best=None
        for q in polys:
            if not inside(q,p[0],p[1]):continue
            for a in q+[[sum(v[k] for v in q)/len(q) for k in range(3)]]:
                for b in q:
                    for s in(0,.33,.66):
                        g=[a[k]+(b[k]-a[k])*s for k in range(2)]
                        for t in(.1,.2,.35,.5,.7,.85,.95):
                            x,y=p[0]+(g[0]-p[0])*t,p[1]+(g[1]-p[1])*t;d=math.dist((x,y),p[:2])
                            if d>8 or(best and d>=best[0]):continue
                            z=p[2]
                            n=m.at(x,y,z+ (0),4)
                            if n is not None and ok(m.f(n)) and abs(m.h(n,x,y)-z)<=3.5:
                                Z=round(p[2],2) if d<3 else round(m.h(n,x,y),2);   # (the real floor's height, not the map's own, 1-3 yd off there)
                                r=m.at(round(x,2),round(y,2),Z,4)
                                if r is not None and ok(m.f(r)):best=(d,[round(x,2),round(y,2),Z])
        return best and [best[1]]
    done=set()
    for key,v in W[str(mp)].items():
        if not v[0]:continue
        c0=int(key)//1000;w=[list(p) for p in v[0]]
        if len(w)==1:w=[w[0],list(w[0])]
        e0=seat(w[0],J[key]["isl"],lambda c:c==c0);e1=seat(w[-1],J[key]["tgt"],lambda c:c!=c0 and m.A[c]>=200000)
        if e0 is None or e1 is None:why["start" if e0 is None else "end"]+=1;print("  no seat",mp,key,J[key]["cut"],"start" if e0 is None else "end",w[0],w[-1]);continue
        ext+=bool(e0)+bool(e1);w=e0+w+e1
        # (a base link with the same ends is a dead one - else this piece wouldn't be cut off: replaced)
        keep[:n0]=[None if q and math.dist(v[0][0],q[0])<1.2 and math.dist(v[0][-1],q[-1])<1.2 else q for q in keep[:n0]]
        if any(q and math.dist(w[0],q[0])<.5 and math.dist(w[-1],q[-1])<.5 for q in keep[n0:]):continue
        keep.append(w)
    nn=len(keep)-n0;dead=sum(q is None for q in keep);keep=[q for q in keep if q]
    print("map",mp,"replaced",dead,"kept",n0,"dropped",drop,"new",nn,"ends moved in",ext,"no seat",dict(why))
    out.append("if ForeverDBNav[%d] then ForeverDBNav[%d].links = {"%(mp,mp))
    out+=["{"+",".join("%.2f,%.2f,%.2f"%tuple(p) for p in w)+"}," for w in keep]
    out.append("} end")
open(OUT,"w").write("\n".join(out)+"\n")
