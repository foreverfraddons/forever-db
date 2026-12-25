# undscan.py (build VM) <wow> <ForeverDB_Nav folder> <map> <seconds>: polygons that lie on the bare terrain with another walkable floor over them -> und<map>/<tile>.txt
#   k cx cy cz area cover   (cover = share of its sample points with another floor 3 - 90 yd above)
import sys,os,re,time,math
sys.path.insert(0,os.path.expanduser("~/work"));sys.path.insert(0,os.path.expanduser("~/work/nav"))
import casc,geom
W,NAV,mp,budget=sys.argv[1],sys.argv[2],int(sys.argv[3]),float(sys.argv[4]);t0=time.time()
MAPS={1:782779,0:775971};T=1600/3;O=32*T
geom.ROADS=set()
w=geom.World(casc.Storage(W,"wowf"),MAPS[mp])
B={c:i for i,c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")}
out=os.path.expanduser("~/work/nav/und%d"%mp);os.makedirs(out,exist_ok=True)
def num(s,p,n):
    v=0
    for k in range(n-1,-1,-1):v=v*64+B[s[p+k]]
    return v
def dec(s,tx,ty):
    X1=O-ty*T;Y1=O-tx*T;nv,np,zb=num(s,0,3),num(s,3,3),num(s,6,3)-2048;iw=3 if nv>4095 else 2;p=9;V=[];P=[]
    for k in range(nv):V.append((X1-num(s,p,2)/2,Y1-num(s,p+2,2)/2,zb+num(s,p+4,3)/2));p+=7
    for k in range(np):
        h=B[s[p]];p+=1;n=(h>>2)+3;P.append((h&3,[V[num(s,p+j*iw,iw)] for j in range(n)]));p+=n*iw
    return X1,Y1,P
def hat(q,x,y):
    a=q[0]
    for k in range(1,len(q)-1):
        b,c=q[k],q[k+1];d=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        if abs(d)<1e-9:continue
        u=((x-a[0])*(c[1]-a[1])-(y-a[1])*(c[0]-a[0]))/d;v=((b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]))/d
        if u>=-.001 and v>=-.001 and u+v<=1.001:return a[2]+u*(b[2]-a[2])+v*(c[2]-a[2])
C=geom.CHUNK;U=geom.U
n=0;left=0
for l in open(NAV+"/ForeverDB_Nav_%s.lua"%["EasternKingdoms","Kalimdor"][mp]):
    m=re.match(r'\["(\d+)_(\d+)"\]="([^"]+)"',l)
    if not m:continue
    tx,ty=int(m[1]),int(m[2]);fn="%s/%d_%d.txt"%(out,tx,ty)
    if os.path.exists(fn):continue
    if time.time()-t0>budget:left+=1;continue
    X1,Y1,P=dec(m[3],tx,ty);G={}
    H={}
    for px,py,pz,h,hole,top,road in w.terrain(tx,ty):H[(round((X1-px)/C),round((Y1-py)/C))]=(px,py,pz,h,hole)
    def ter(x,y):
        c=H.get((min(15,max(0,int((X1-x)/C))),min(15,max(0,int((Y1-y)/C)))))
        if not c:return None
        px,py,pz,h,hole=c;fr=min(7.999,max(0,(px-x)/U));fq=min(7.999,max(0,(py-y)/U));r,q=int(fr),int(fq);fr-=r;fq-=q
        if hole(r,q):return None
        a,b,cc,d,e=h[r*17+q],h[r*17+q+1],h[(r+1)*17+q],h[(r+1)*17+q+1],h[r*17+9+q]
        # four triangles round the middle
        if abs(fr-.5)>=abs(fq-.5):
            if fr<.5:s,z0,z1,t=fr*2,a,b,fq
            else:s,z0,z1,t=(1-fr)*2,cc,d,fq
        else:
            if fq<.5:s,z0,z1,t=fq*2,a,cc,fr
            else:s,z0,z1,t=(1-fq)*2,b,d,fr
        # point on the edge seen from the middle through (t)
        t=.5+(t-.5)/max(1e-6,1-s) if s<1 else .5
        t=min(1,max(0,t));return pz+(z0+(z1-z0)*t)*(1-s)+e*s
    for k,(a,q) in enumerate(P):
        xs=[v[0] for v in q];ys=[v[1] for v in q]
        for i in range(int((X1-max(xs))//8),int((X1-min(xs))//8)+1):
            for j in range(int((Y1-max(ys))//8),int((Y1-min(ys))//8)+1):G.setdefault((i,j),[]).append(k)
    def over(k,x,y,z):
        for o in G.get((int((X1-x)//8),int((Y1-y)//8)),()):
            if o!=k:
                h=hat(P[o][1],x,y)
                if h is not None and 3<h-z<90:return True
        return False
    L=[]
    for k,(a,q) in enumerate(P):
        cx,cy,cz=(sum(v[i] for v in q)/len(q) for i in range(3))
        pts=[(cx,cy,cz)]+[tuple(v[i]*.85+[cx,cy,cz][i]*.15 for i in range(3)) for v in q]+[tuple((v[i]+[cx,cy,cz][i])/2 for i in range(3)) for v in q]
        ok=tot=0
        for x,y,z in pts:
            h=ter(x,y);tot+=1
            if h is not None and abs(h-z)<2.5:ok+=1
        if ok<.6*tot:continue
        # finer points for the cover, by area
        x0,x1,y0,y1=min(v[0] for v in q),max(v[0] for v in q),min(v[1] for v in q),max(v[1] for v in q)
        s=max(1.0,max(x1-x0,y1-y0)/10);S=list(pts);x=x0+s/2
        while x<x1:
            y=y0+s/2
            while y<y1:
                h=hat(q,x,y)
                if h is not None:S.append((x,y,h))
                y+=s
            x+=s
        c=sum(over(k,*p) for p in S)/len(S)
        if c>=.3:
            A=abs(sum(q[i][0]*q[i-1][1]-q[i-1][0]*q[i][1] for i in range(len(q))))/2
            L.append("%d %.3f %.3f %.3f %.1f %.2f %d\n"%(k,cx,cy,cz,A,c,a))
    open(fn+".t","w").write("".join(L));os.replace(fn+".t",fn);n+=1
    w.cache.clear()
print("map",mp,"done",n,"left",left,"%.0fs"%(time.time()-t0))
