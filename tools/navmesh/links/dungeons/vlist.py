# a deep point on each side of every link: vl.json [map, A, B, link, id]
import json,math,sys,re
from dn import *
def deep(m,p,avoid=None):
    # the roomiest polygon of the piece near the link's end: its middle
    i=m.at(*p,4)
    if i is None:return None
    c=m.f(i);best=None
    for gx in range(int((p[0]-14)//8),int((p[0]+14)//8)+1):
        for gy in range(int((p[1]-14)//8),int((p[1]+14)//8)+1):
            for k in m.G.get((gx,gy),()):
                if m.f(k)!=c:continue
                q=m.p[k][3];n=len(q);x=sum(v[0] for v in q)/n;y=sum(v[1] for v in q)/n
                d=math.dist((x,y),p[:2])
                if d>16:continue
                r=min(abs((q[a][0]-q[a-1][0])*(q[a-1][1]-y)-(q[a-1][0]-x)*(q[a][1]-q[a-1][1]))/(math.dist(q[a][:2],q[a-1][:2]) or 1e-9) for a in range(n))
                z=m.h(k,x,y)
                if abs(z-p[2])>8:continue
                s=min(r,2.5)*4-d*.35+(3 if r>1 else 0)
                if best is None or s>best[0]:best=(s,(round(x,2),round(y,2),round(z,2)),round(r,2))
    return best and best[1:]
out=[]
C=json.load(open("cand.json"))
for i,o in C.items():
    m=D("instC.lua",int(i))
    for n,w in enumerate(o):out.append([i,deep(m,w[0]),deep(m,w[-1]),w,"%s:%d"%(i,n)])
old=set(open("/tmp/nav4/ForeverDB_Nav_Links.lua").read().split("\n"));s=open("/tmp/nav5/ForeverDB_Nav_Links.lua").read()
for mp in(0,1):
    m=D("/tmp/nav5/ForeverDB_Nav_%s.lua"%["EasternKingdoms","Kalimdor"][mp],mp);k=s.index("[%d].links"%mp);k2=s.find("].links",k+12)
    for n,l in enumerate([l for l in s[k:k2 if k2>0 else len(s)].split("\n") if l.startswith("{")]):
        v=list(map(float,l.strip("{},").split(",")));w=[v[a:a+3] for a in range(0,len(v),3)]
        out.append([str(mp),deep(m,w[0]),deep(m,w[-1]),w,"%s%d:%d"%("new" if l not in old else "old",mp,n)])
json.dump(out,open("vl.json","w"));print(len(out),"no deep point",sum(1 for o in out if not(o[1] and o[2])))
