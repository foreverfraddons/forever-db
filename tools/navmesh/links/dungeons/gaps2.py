import collections,math,json,sys
from dn import *
B=[l.rstrip("\n").split("\t") for l in open("rtB.txt")];C=[l.rstrip("\n").split("\t") for l in open("rtC.txt")]
num=lambda s:float(s) if s.replace(".","").isdigit() else None
J=collections.defaultdict(list)
for x,y in zip(B,C):
    p,q=num(x[2]),num(y[2])
    if p and (q is None or q>p*1.05+5):J[x[0]].append(x[3])
out=[]
for i,R in J.items():
    b,c=D("instB.lua",int(i)),D("instC.lua",int(i));seen=[]
    for s in R:
        P=[tuple(map(float,t.replace("?","nan").split(","))) for t in s.split(";")];last=None;gap=False;z=P[0][2]
        for u,v in zip(P,P[1:]):
            n=max(1,int(math.dist(u[:2],v[:2])/.4))
            for k in range(n+1):
                x=u[0]+(v[0]-u[0])*k/n;y=u[1]+(v[1]-u[1])*k/n
                j=b.at(x,y,z,3)
                if j is None:j=b.at(x,y,u[2]+(v[2]-u[2])*k/n,4)
                if j is not None:z=b.h(j,x,y)
                e=c.at(x,y,z,2)
                if e is None:gap=True;continue
                now=(x,y,c.h(e,x,y),c.f(e))
                if last and gap and math.dist(last[:3],now[:3])<40:
                    if not any(math.dist(last[:3],a[:3])<2 and math.dist(now[:3],d[:3])<2 or math.dist(last[:3],d[:3])<2 and math.dist(now[:3],a[:3])<2 for a,d in seen):seen.append((last,now))
                last=now;gap=False
    for a,d in seen:out.append((i,a,d))
json.dump(out,open("cross.json","w"));print(len(out),collections.Counter(o[0] for o in out))
with open("cr.txt","w") as f:
    for i,a,d in out:f.write("%s %.2f %.2f %.2f %.2f %.2f %.2f\n"%(i,*a[:3],*d[:3]))
