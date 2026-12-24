# navcmp.py: a whole walking map in memory, joined as the readers join it (tile edges, links): M(folder, map).at(x, y, z, tol) -> polygon,
# .f(polygon) -> its piece, .A[piece] -> yd2. Used by prepc.py, addways.py, lost.py
import sys,os,math,collections,json,gzip,re
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"gaps.py")).read().split("def parea")[0].replace("fn, mp = sys.argv[1], int(sys.argv[2])","").replace("GAP = float(sys.argv[3]) if len(sys.argv) > 3 else 1.5","").replace("DZ = float(sys.argv[4]) if len(sys.argv) > 4 else 1.5","")
def inside(pts,x,y):
    c=False
    for i in range(len(pts)):
        x1,y1=pts[i][:2];x2,y2=pts[i-1][:2]
        if (y1>y)!=(y2>y) and x<(x2-x1)*(y-y1)/(y2-y1)+x1:c=not c
    return c
def area(p):return abs(sum(p[i][0]*p[i-1][1]-p[i-1][0]*p[i][1] for i in range(len(p))))/2
class M:
    def __init__(s,d,mp):
        g={"sys":sys}; g["fn"]="%s/ForeverDB_Nav_%s.lua"%(d,{0:"EasternKingdoms",1:"Kalimdor"}[mp]);g["mp"]=mp
        exec(src,g); s.p=g["polys"];s.f=g["f"];s.u=g["u"]
        s.G=collections.defaultdict(list)
        for i,p in enumerate(s.p):
            xs=[q[0] for q in p[3]];ys=[q[1] for q in p[3]]
            for a in range(int(min(xs)//8),int(max(xs)//8)+1):
                for b in range(int(min(ys)//8),int(max(ys)//8)+1):s.G[(a,b)].append(i)
        # hand links
        t=open(d+"/ForeverDB_Nav_Links.lua").read(); k=t.index("[%d].links"%mp); k2=t.find("].links",k+12); t=t[k:k2 if k2>0 else len(t)]
        s.nl=0
        for l in re.findall(r"\{([-\d.,]+)\}",t):
            v=list(map(float,l.split(",")))
            a=s.at(v[0],v[1],v[2],4);b=s.at(*v[-3:],4)
            if a is not None and b is not None:s.u(a,b);s.nl+=1
        s.A=collections.Counter()
        for i,p in enumerate(s.p):s.A[s.f(i)]+=area(p[3])
    def z(s,i):
        p=s.p[i][3];return sum(q[2] for q in p)/len(p)
    def h(s,i,x,y):
        # the polygon's own height at the spot (as the readers' HeightAt: its triangles from the first corner)
        q=s.p[i][3];a=q[0]
        for k in range(1,len(q)-1):
            b,c=q[k],q[k+1];d=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
            if abs(d)<1e-9:continue
            u=((x-a[0])*(c[1]-a[1])-(y-a[1])*(c[0]-a[0]))/d;v=((b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]))/d
            if u>=-.01 and v>=-.01 and u+v<=1.01:return a[2]+u*(b[2]-a[2])+v*(c[2]-a[2])
        return s.z(i)
    def at(s,x,y,z,tol):
        b=None
        for i in s.G.get((int(x//8),int(y//8)),()):
            if inside(s.p[i][3],x,y):
                d=abs(s.h(i,x,y)-z)
                if d<=tol and (b is None or d<b[0]):b=(d,i)
        return b and b[1]
    def open(s,i):return s.A[s.f(i)]>=200000

class D(M):
    """one map of any nav file (dungeons), with links given as [[x, y, z], ...] lists"""
    def __init__(s,fn,mp,links=None):
        g={"sys":sys,"fn":fn,"mp":mp};exec(src,g);s.p=g["polys"];s.f=g["f"];s.u=g["u"]
        s.G=collections.defaultdict(list)
        for i,p in enumerate(s.p):
            xs=[q[0] for q in p[3]];ys=[q[1] for q in p[3]]
            for a in range(int(min(xs)//8),int(max(xs)//8)+1):
                for b in range(int(min(ys)//8),int(max(ys)//8)+1):s.G[(a,b)].append(i)
        for w in links or []:
            a,b=s.at(*w[0],4),s.at(*w[-1],4)
            if a is not None and b is not None:s.u(a,b)
        s.A=collections.Counter()
        for i,p in enumerate(s.p):s.A[s.f(i)]+=area(p[3])
