# prepc.py <map> <old nav folder> <new nav folder> [prepc<map>.json]: what the new walking map cut off from what the old one reached:
# for every big piece of the old map, the new piece holding most of it; old places that stand on another new piece now -> bfs.py input
import sys,json,collections,math,gc
from dn import D,area
M=lambda fn,mp:D(fn,mp,json.load(open('fl/%d.json'%mp)) if fn==sys.argv[3] else L3.get(mp))
import re
L3={}
if len(sys.argv)>4:
    t=open(sys.argv[4]).read();mp_=int(sys.argv[1]);k=t.index('[%d].links'%mp_);k2=t.find('].links',k+12);L3[mp_]=[[v[a:a+3] for a in range(0,len(v),3)] for v in (list(map(float,l.split(','))) for l in re.findall(r'\{([-\d.,]+)\}',t[k:k2 if k2>0 else len(t)]))]
mp=int(sys.argv[1]);old,new=sys.argv[2],sys.argv[3];MARGIN=40
a=M(old,mp);seen=[]
for i,p in enumerate(a.p):
    c=a.f(i)
    if a.A[c]<1000:continue
    A=area(p[3])
    if A>=1:x=sum(q[0] for q in p[3])/len(p[3]);y=sum(q[1] for q in p[3])/len(p[3]);seen.append((x,y,a.h(i,x,y),A,c))
del a;gc.collect()
b=M(new,mp)
hit=[(b.f(n),A,c,(x,y,z)) if (n:=b.at(x,y,z,2)) is not None else (None,A,c,(x,y,z)) for x,y,z,A,c in seen]
per=collections.defaultdict(collections.Counter)
for n,A,c,_ in hit:
    if n is not None:per[c][n]+=A
main={v.most_common(1)[0][0] for v in per.values()}
homes={c:v.most_common(1)[0][0] for c,v in per.items()}
up=collections.Counter();no=0
for n,A,c,_ in hit:
    if n is None:no+=A
    elif n!=homes[c]:up[n]+=A
tot=sum(q[1] for q in hit)
print("map",mp,"links joined",0,"old reach",round(tot),"no floor now",round(no),"cut off",round(sum(v for k,v in up.items() if k not in main)),"in",sum(k not in main for k in up),"pieces; links",len(b.p),"polys",flush=True)
byc=collections.defaultdict(list)
for i in range(len(b.p)):
    c=b.f(i)
    if c in up and c not in main:byc[c].append(i)
box=lambda i:(min(q[0] for q in b.p[i][3]),max(q[0] for q in b.p[i][3]),min(q[1] for q in b.p[i][3]),max(q[1] for q in b.p[i][3]),b.z(i))
O=17066.6666;T=1600/3;out=[];big=[]
for c,A in up.most_common():
    if c in main or A<30:continue
    ps=byc[c];bx=[box(i) for i in ps]
    X0=min(q[0] for q in bx);X1=max(q[1] for q in bx);Y0=min(q[2] for q in bx);Y1=max(q[3] for q in bx)
    if 0: big.append((round(A),round(b.A[c]),[round(v) for v in b.p[ps[len(ps)//2]][3][0]],round(X1-X0),round(Y1-Y0)))
    # (a big piece: its rim only, in 160-yd windows - each window a job of its own)
    W=[(X0,X1,Y0,Y1)]
    if (X1-X0+80)*(Y1-Y0+80)>400*400:
        nx=int((X1-X0)//160)+1;ny=int((Y1-Y0)//160)+1
        W=[(X0+i*160,min(X1,X0+(i+1)*160),Y0+j*160,min(Y1,Y0+(j+1)*160)) for i in range(nx) for j in range(ny)]
    for wi,(x0,x1,y0,y1) in enumerate(W):
        mine=[i for i,q in zip(ps,bx) if q[1]>=x0 and q[0]<=x1 and q[3]>=y0 and q[2]<=y1]
        if not mine:continue
        x0-=MARGIN;x1+=MARGIN;y0-=MARGIN;y1+=MARGIN
        zz=[b.z(i) for i in mine];z0=min(zz)-40;z1=max(zz)+40
        tg=set()
        for gx in range(int(x0//8),int(x1//8)+1):
            for gy in range(int(y0//8),int(y1//8)+1):
                for i in b.G.get((gx,gy),()):
                    if b.f(i) in main and z0<=b.z(i)<=z1:tg.add(i)
        if not tg:continue
        tiles=sorted({(int((O-y)//T),int((O-x)//T)) for x in(x0,x1) for y in(y0,y1)})
        r=lambda i:[[round(v,2) for v in q] for q in b.p[i][3]]
        out.append(dict(c=c*1000+wi,A=b.A[c],cut=round(A),spw=[],nspw=0,box=[x0,x1,y0,y1,z0,z1],tiles=tiles,isl=[r(i) for i in mine],tgt=[r(i) for i in tg]))
json.dump(dict(map=mp,out=out),open("p2/%d.json"%mp,"w"),separators=(",",":"))
print("jobs",len(out));[print("  big",g) for g in big]
