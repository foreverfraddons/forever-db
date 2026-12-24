# creature / object spots the reference map reaches and the new one (strict links) doesn't: a loose link for those pieces only
import json,collections,gzip,os,re
from dn import *
d=json.load(gzip.open('/tmp/rel/new.json.gz'));S=collections.defaultdict(list)
for k,rows in d['spwz'].items():
    for g in rows:
        for j in range(1,len(g)-2,3):S[str(g[0])].append((k,*g[j:j+3]))
def lk(p,mp):
    t=open(p).read();k=t.index('[%s].links'%mp);k2=t.find('].links',k+12);return [[v[a:a+3] for a in range(0,len(v),3)] for v in (list(map(float,l.split(','))) for l in re.findall(r'\{([-\d.,]+)\}',t[k:k2 if k2>0 else len(t)]))]
tot=collections.Counter()
for i in ["0","1"]+open("maps.txt").read().split():
    cont=i in("0","1");n=["EasternKingdoms","Kalimdor"][int(i)] if cont else ""
    a=D("/tmp/nav5/ForeverDB_Nav_%s.lua"%n if cont else "instB.lua",int(i),lk("/tmp/nav5/ForeverDB_Nav_Links.lua",i) if cont else None)
    o=json.load(open("fl/%s.json"%i));b=D("/tmp/nav5/ForeverDB_Nav_%s.lua"%n if cont else "instC.lua",int(i),o)
    P=[]
    for k,x,y,z in S.get(i,[]):
        u,v=a.at(x,y,z,4),b.at(x,y,z,4)
        if u is not None and v is not None:P.append((k,x,y,z,a.f(u),b.f(v)))
    per=collections.defaultdict(collections.Counter)
    for q,p in enumerate(b.p):
        A=area(p[3])
        if A<3:continue
        x=sum(c[0] for c in p[3])/len(p[3]);y=sum(c[1] for c in p[3])/len(p[3]);u=a.at(x,y,b.h(q,x,y),1.5)
        if u is not None:per[a.f(u)][b.f(q)]+=A
    home={u:c.most_common(1)[0][0] for u,c in per.items()}
    cut=collections.defaultdict(list)
    for k,x,y,z,u,v in P:
        if a.A[u]>=(200000 if cont else 1000) and v!=home.get(u):cut[v].append((k,round(x),round(y),round(z)))
    add=0;left=[];L=json.load(open("fl/loose%s.json"%i))
    if cut:
        for v,q in sorted(cut.items(),key=lambda t:-len(t[1])):
            ok=None
            for w in L:
                s,e=b.at(*w[0][:3],4),b.at(*w[-1][:3],4)
                if s is None or e is None:continue
                fs,fe=b.f(s),b.f(e)
                if fs!=fe and b.f(v) in(fs,fe):ok=w;b.u(s,e);break
            if ok:o.append([[round(c,2) for c in p[:3]] for p in ok]);add+=1;tot["loose"]+=1;tot["spots kept"]+=len(q)
            else:left.append((len(q),q[0]));tot["spots cut"]+=len(q)
    json.dump(o,open("fl/%s.json"%i,"w"));tot["spots"]+=len(P)
    if cut:print(i,"cut pieces with spots",len(cut),"loose links",add,"left",left[:5],flush=True)
print(tot)
