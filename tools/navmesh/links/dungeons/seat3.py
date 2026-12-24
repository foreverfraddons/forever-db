import json,math,re,collections,os
from dn import *
W=json.load(open("waysd.json"));L0=json.load(open("links.json"));NW=json.load(open("narrow.json"))["ways"];
for i,x in NW.items():
    for k,v in x.items():
        if v[0]:W.setdefault(i,{})[k]=v
out={};tot=collections.Counter()
src=open("../addways.py").read()
i=src.index("    def seat(");j=src.index("    done=set()");body="\n".join(l[4:] for l in src[i:j].split("\n"))
TXT=open("instC.lua").read()
for i in [l.split()[0] for l in open("../../dungeons.txt")]:
    if "ForeverDBNav[%s] ="%i not in TXT:continue
    m=D("instC.lua",int(i),L0.get(i));keep=list(L0.get(i,[]));bare=D("instC.lua",int(i))
    X=W.get(i,{});J={str(o["c"]):o for o in json.load(open("pd/%s.json"%i))["out"]};g=dict(m=m,math=math,inside=inside);exec(body,g)
    for key,v in X.items():
        if not v[0]:continue
        c0=int(key)//1000;w=[list(p) for p in v[0]]
        if len(w)==1:w=[w[0],list(w[0])]
        T=J[key]["tgt"];mains={m.f(k) for k in (m.at(*[sum(q[n] for q in p)/len(p) for n in range(3)],1) for p in T) if k is not None}-{c0}
        e0=g["seat"](w[0],J[key]["isl"],lambda c:c==c0);e1=g["seat"](w[-1],T,lambda c:c in mains)
        if e0 is None or e1 is None:tot["no seat"]+=1;continue
        keep.append(e0+w+e1);tot["way"]+=1
    # every link must join two pieces of the bare map; none twice
    ok=[]
    for w in keep:
        a,b=bare.at(*w[0],4),bare.at(*w[-1],4)
        if a is None or b is None or a==b:tot["dead"]+=1;continue
        if any(math.dist(w[0],q[0])<.5 and math.dist(w[-1],q[-1])<.5 for q in ok):continue
        ok.append(w)
    if ok:out[i]=ok
json.dump(out,open("cand.json","w"));print(tot,sum(map(len,out.values())),{i:len(o) for i,o in out.items()})
st=[(round(abs(a[2]-b[2]),2),round(math.dist(a[:2],b[:2]),2),i,a) for i,o in out.items() for w in o for a,b in zip(w,w[1:]) if abs(a[2]-b[2])>max(.8,1.25*math.dist(a[:2],b[:2]))]
print("steep",len(st),sorted(st,reverse=True)[:8])
with open("instX.lua","w") as f:
    f.write(TXT.rstrip("\n")+"\n-- links: ways the world's own geometry has but the walking map lost (tools/navmesh/links; as in ForeverDB_Nav_Links.lua)\n")
    for i,o in out.items():
        f.write("ForeverDBNav[%s].links = {\n"%i+"".join("{"+",".join("%.2f,%.2f,%.2f"%tuple(p[:3]) for p in w)+"},\n" for w in o)+"}\n")
