# build.py <map>: strict ways + verified older links + (creature / object spots only) loose ones -> fl/<map>.json
import json,math,collections,os,sys,gzip
from dn import *
U="/mnt/user-data/uploads/ForeverDB Bug Tickets/_Navmesh/v5/"
i=sys.argv[1];rnd=sys.argv[2] if len(sys.argv)>2 else "1";cont=i in("0","1")
fn="/tmp/nav5/ForeverDB_Nav_%s.lua"%["EasternKingdoms","Kalimdor"][int(i)] if cont else "instC.lua"
base=json.load(open("fl/%s.json"%i)) if rnd=="2" else []
W=json.load(open(U+("strict2.json" if rnd=="2" else "strict.json"))).get(i,{})
J={str(o["c"]):o for o in json.load(open(("/tmp/n6/prepc%s.json"%i if cont else "pd/%s.json"%i) if rnd=="1" else "p2/%s.json"%i))["out"]}
src=open("/home/claude/forever-db/tools/navmesh/links/addways.py").read();a=src.index("    def seat(");b=src.index("    done=set()")
# jobs were made with the links of that round (dungeons: links.json)
jl=base if rnd=="2" else ([] if cont else json.load(open("links.json")).get(i,[]))
m=D(fn,int(i),jl);g=dict(m=m,math=math,inside=inside);exec("\n".join(l[4:] for l in src[a:b].split("\n")),g)
T=collections.Counter();new=[]
for key,v in W.items():
    if not v[0]:continue
    c0=int(key)//1000;w=[list(p) for p in v[0]]
    if len(w)==1:w=[w[0],list(w[0])]
    if key not in J:T["no job"]+=1;continue
    mains={m.f(k) for k in (m.at(*[sum(q[n] for q in p)/len(p) for n in range(3)],1) for p in J[key]["tgt"]) if k is not None}-{c0}
    e0=g["seat"](w[0],J[key]["isl"],lambda c:c==c0);e1=g["seat"](w[-1],J[key]["tgt"],lambda c:c in mains)
    if e0 is None or e1 is None:T["no seat"]+=1;continue
    new.append(e0+w+e1);T["strict"]+=1
bare=D(fn,int(i));out=[]
def add(w,kind):
    a,b=bare.at(*w[0][:3],4),bare.at(*w[-1][:3],4)
    if a is None or b is None or a==b:T["dead "+kind]+=1;return False
    if any(math.dist(w[0][:3],q[0][:3])<.7 and math.dist(w[-1][:3],q[-1][:3])<.7 for q in out):return False
    if bare.f(a)==bare.f(b):
        if kind not in("old","checked","base"):T["same "+kind]+=1;return False
    out.append([[round(c,2) for c in p[:3]] for p in w]);bare.u(a,b);T["kept "+kind]+=1;return True
for w in base:add(w,"base")
for w in new:add(w,"strict")
if rnd=="1":
    ver=json.load(open(U+"verall.json"));loose=[]
    if cont or 1:
        for e in json.load(open("vl.json")):
            if e[0]!=i:continue
            if e[4].startswith("new"):loose.append(e[3])
            elif e[4].startswith("old"):
                if ver.get(e[4],-9)>0:add(e[3],"old")
                else:loose.append(e[3])
            else:
                if ver.get(e[4],-9)>0:add(e[3],"checked")
                else:loose.append(e[3])
    json.dump(loose,open("fl/loose%s.json"%i,"w"))
os.makedirs("fl",exist_ok=True);json.dump(out,open("fl/%s.json"%i,"w"));print(i,dict(T),len(out),flush=True)
