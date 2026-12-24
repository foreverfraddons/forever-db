# the open doorways -> links seated on C's own pieces
import json,math,collections
from dn import *
K=json.load(open("open.json"));L=collections.defaultdict(list)
for i,P,Q,l,ln,w in K:L[i].append((P,Q,w))
out={}
for i,X in L.items():
    c=D("instC.lua",int(i));o=[]
    for P,Q,w in X:
        a,b=c.at(*P[:3],4),c.at(*Q[:3],4)
        W=[[round(v,2) for v in P[:3]]]+[p for p in w if math.dist(p,P[:3])>.6 and math.dist(p,Q[:3])>.6]+[[round(v,2) for v in Q[:3]]]
        # simplify
        S=[W[0]]
        for k in range(1,len(W)-1):
            u,v=S[-1],W[k+1];t=W[k];n=math.dist(u,v) or 1e-9
            q=max(0,min(1,sum((t[j]-u[j])*(v[j]-u[j]) for j in range(3))/n/n));
            if math.dist(t,[u[j]+(v[j]-u[j])*q for j in range(3)])>.3:S.append(t)
        S.append(W[-1]);o.append(S)
        if a is None or b is None:print("off",i,S)
    out[i]=o
json.dump(out,open("links.json","w"));print({i:len(o) for i,o in out.items()})
# still cut off with these: pieces of C holding creatures
for l in open("../../dungeons.txt"):
    i,f,n=l.rstrip("\n").split(" ",2)
    import os
    if "ForeverDBNav[%s] ="%i not in open("instC.lua").read():continue
    b,c=D("instB.lua",int(i)),D("instC.lua",int(i),out.get(i));mb=b.A.most_common(1)[0][0]
    per=collections.Counter()
    PP=[]
    for k,p in enumerate(b.p):
        A=area(p[3])
        if A<1:continue
        x=sum(q[0] for q in p[3])/len(p[3]);y=sum(q[1] for q in p[3])/len(p[3]);z=b.h(k,x,y);j=c.at(x,y,z,2);PP.append((b.f(k),j if j is None else c.f(j),A,(round(x),round(y),round(z))))
        if j is not None:per[(b.f(k),c.f(j))]+=A
    home={}
    for (u,v),A in per.most_common():home.setdefault(u,v)
    cut=collections.defaultdict(lambda:[0,None])
    for u,v,A,x in PP:
        if v is not None and v!=home[u] and b.A[u]>400:cut[v][0]+=A;cut[v][1]=cut[v][1] or x
    sp=collections.Counter();ex={}
    if os.path.exists("sp/spwz%s.txt"%i):
        for k,x,y,z in spots(i):
            j=b.at(x,y,z,4);v=c.at(x,y,z,4)
            if j is not None and v is not None and b.A[b.f(j)]>400 and c.f(v)!=home.get(b.f(j)):sp[c.f(v)]+=1;ex[c.f(v)]=k
    big=sorted(((round(q[0]),q[1],sp[v],ex.get(v)) for v,q in cut.items() if q[0]>60 or sp[v]),reverse=True)
    if big:print(i,n,"cut pieces",len(cut),"yd2",round(sum(q[0] for q in cut.values())),"of",round(b.A[mb]),big[:6])
