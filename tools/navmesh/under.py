# under.py <ForeverDB_Nav folder> <map> <scan folder> <forever.json.gz> <out.lua>: takes the bare terrain under Orgrimmar and Stormwind out of the
# finished walking map (N-6). The game's files have that terrain, joined to the world at the gates, but nobody can stand on it.
# Every other polygon, every corner and the links stay as they are. Run it after encode.py; the scan comes from undscan.py (build VM).
#   1. in the city's box: polygons on the terrain with another floor over at least 60 % of them (30 % when 3+ spawns stand over it: the biggest
#      one lies under half of Stormwind, roofs and walls included), dry, nobody's spawn on them, in a patch of them somebody stands over (a bridge or a dock elsewhere has real ground under it, so only the two cities are done)
#   2. what hangs on the world only through those: gone too, unless it has water or a spawn (Stormwind's moat, Orgrimmar's river bank)
# <out>/under<map>.json next to out.lua: the outlines of what was taken out (tools/navmesh/under.json is both maps): the build leaves out heights
# players' addons learned there (features.heights).
import sys,os,re,gzip,json,glob,collections,builtins
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"links"))
import navcmp
from encode import B64
BOX={1:(1250,2300,-4950,-3900),0:(-9200,-8150,150,1450)}
WALLS={1:1400,0:-9999}      # step 1 only north of this: the towers by the road before Orgrimmar's gate stand on real ground
COVER=.6
def load(folder,mp):
    """navcmp.M with .adj (who is joined to whom) and .key[(tx, ty, k)] -> polygon"""
    src=navcmp.src;builtins._UNDER=[]
    navcmp.src=src.replace("def u(a, b):\n","def u(a, b):\n    _UNDER.append((a,b))\n");m=navcmp.M(folder,mp);navcmp.src=src
    m.adj=collections.defaultdict(list)
    for a,b in builtins._UNDER:m.adj[a].append(b);m.adj[b].append(a)
    m.key={};last=None;k=0
    for i,p in enumerate(m.p):
        k=0 if p[:2]!=last else k+1;last=p[:2];m.key[p[:2]+(k,)]=i
    return m
def groups(ids,adj,ok):
    seen=set()
    for i in ids:
        if i in seen or not ok(i):continue
        q=[i];seen.add(i)
        for a in q:
            for b in adj[a]:
                if b not in seen and ok(b):seen.add(b);q.append(b)
        yield q
def spawns(db,m,mp):
    """polygon -> who stands on it, and how many stand 5+ yd over it. A few objects have a height under the city's floor: objects only count
    where there are more of them on it than spawns over it"""
    on,obj,over=collections.Counter(),collections.Counter(),collections.Counter()
    for key,R in db["spwz"].items():
        for r in R:
            if r[0]!=mp:continue
            for j in range(1,len(r)-2,3):
                x,y,z=r[j:j+3]
                for i in m.G.get((int(x//8),int(y//8)),()):
                    if navcmp.inside(m.p[i][3],x,y):
                        h=m.h(i,x,y)
                        if abs(h-z)<3.5:(on if key[0]=="c" else obj)[i]+=1
                        elif z-h>=5:over[i]+=1
    return on,obj,over
def find(m,mp,scan,db):
    b=BOX[mp];inbox=lambda i:all(b[0]<v[0]<b[1] and b[2]<v[1]<b[3] for v in m.p[i][3])
    S={}
    for f in glob.glob(scan+"/*.txt"):
        tx,ty=map(int,os.path.basename(f)[:-4].split("_"))
        for l in open(f):
            s=l.split();i=m.key[(tx,ty,int(s[0]))]
            q=m.p[i][3];assert abs(sum(v[0] for v in q)/len(q)-float(s[1]))<.1,"the scan is of another build"
            S[i]=float(s[5])
    on,obj,over=spawns(db,m,mp);used=lambda q:any(on[i] for i in q) or sum(obj[i] for i in q)>sum(over[i] for i in q)
    cand={i for i,c in S.items() if (c>=COVER or over[i]>=3) and m.p[i][2]!=2 and not used([i]) and inbox(i)
          and min(v[0] for v in m.p[i][3])>WALLS[mp]}
    core=set()
    for q in groups(cand,m.adj,cand.__contains__):
        if sum(over[i] for i in q):core|=set(q)
    # the world = the biggest piece left of the piece they hang on
    home=collections.Counter(m.f(i) for i in core).most_common(1)[0][0]
    G=sorted(groups((i for i in range(len(m.p)) if m.f(i)==home),m.adj,lambda i:i not in core),key=lambda q:-sum(navcmp.area(m.p[i][3]) for i in q))
    gone=set(core);kept=[]
    for q in G[1:]:
        if any(m.p[i][2]==2 for i in q) or used(q) or not all(inbox(i) for i in q):kept.append(q)
        else:gone|=set(q)
    return core,gone,kept,on,over
def strip(s,dead):
    """a tile's string without the polygons (0-based) in dead; the corners stay"""
    D={c:i for i,c in enumerate(B64)};num=lambda p,n:sum(D[s[p+k]]<<(6*k) for k in range(n))
    nv,np=num(0,3),num(3,3);iw=3 if nv>4095 else 2;p=9+nv*7;out=[]
    for k in range(np):
        n=(D[s[p]]>>2)+3;e=p+1+n*iw
        if k not in dead:out.append(s[p:e])
        p=e
    assert p==len(s);n=len(out)
    return s[:3]+"".join(B64[(n>>(6*k))&63] for k in range(3))+s[6:9+nv*7]+"".join(out) if n else None
if __name__=="__main__":
    folder,mp,scan,fdb,dst=sys.argv[1],int(sys.argv[2]),sys.argv[3],sys.argv[4],sys.argv[5]
    m=load(folder,mp);core,gone,kept,on,over=find(m,mp,scan,json.load(gzip.open(fdb)))
    ar=lambda ids:round(sum(navcmp.area(m.p[i][3]) for i in ids))
    dead=collections.defaultdict(set);back={i:k for k,i in m.key.items()}
    for i in gone:tx,ty,k=back[i];dead["%d_%d"%(tx,ty)].add(k)
    with open(dst,"w") as o:
        for l in open("%s/ForeverDB_Nav_%s.lua"%(folder,{0:"EasternKingdoms",1:"Kalimdor"}[mp])):
            t=re.match(r'\["(\d+_\d+)"\]="([^"]+)",\n$',l)
            if t and t[1] in dead:
                s=strip(t[2],dead[t[1]]);l='["%s"]="%s",\n'%(t[1],s) if s else ""
            o.write(l)
    json.dump([[list(v) for v in m.p[i][3]] for i in sorted(gone)],open(os.path.join(os.path.dirname(dst) or ".","under%d.json"%mp),"w"),separators=(",",":"))
    print("map",mp,"covered",len(core),ar(core),"yd2; taken out",len(gone),ar(gone),"yd2 in",len(dead),"tiles; kept, but cut off:",[(ar(q),[round(v) for v in m.p[q[0]][3][0]]) for q in kept if ar(q)>30])
