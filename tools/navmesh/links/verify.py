# verify.py <list.json> <margin yd> <out.json> <seconds> <k> <n>: is there really a way? For every [map, [A, room], [B, room], link, name] of the list
# (A, B: spots well inside the floor on either side of a link): walks the game's own geometry from A to B round about there (W = the game's folder; name = "<group>:<number>") -> name: [> 0 = yes,
# length, way]. k of n: that share of the list. Calibrated 2026-12-23: 94% yes on open floor, 31% on the loose links of the first v5
import sys,os,json,math,ctypes,collections,time
sys.path.insert(0,os.path.expanduser("~/work"));sys.path.insert(0,os.path.expanduser("~/work/nav"))
import numpy as np,casc,geom
geom.M2MIN=4.0;LIB=ctypes.CDLL(os.path.expanduser("~/work/nav/links/way.so"));ctypes.c_int.in_dll(LIB,"narrow").value=int(os.environ.get("NARROW","0"))
s=casc.Storage(os.environ.get("W") or os.path.expanduser("~/wow"),"wowf");F={'0':775971,'1':782779};F.update({l.split()[0]:int(l.split()[1]) for l in open(os.path.expanduser("~/work/nav/dungeons.txt"))})
O=17066.6666;T=1600/3;K=json.load(open(sys.argv[1]));mg=float(sys.argv[2]);t0=time.time()
dp=lambda a:a.ctypes.data_as(ctypes.POINTER(ctypes.c_double));ip=lambda a:a.ctypes.data_as(ctypes.POINTER(ctypes.c_int))
G={};W={};R=json.load(open(sys.argv[3])) if os.path.exists(sys.argv[3]) else {}
for n,i,P,Q,w0 in sorted(((e[4],e[0],e[1] and e[1][0],e[2] and e[2][0],e[3]) for e in K if e[1] and e[2]),key=lambda k:(k[1],int((O-k[2][1])//T),int((O-k[2][0])//T))):
    if sum(map(ord,i+n[:n.index(':')]))%int(sys.argv[6])!=int(sys.argv[5]):continue
    if str(n) in R:continue
    if time.time()-t0>float(sys.argv[4]):break
    if i not in W:W.clear();G.clear();W[i]=geom.World(s,F[i])
    X=[P,Q]+w0;x0,x1=min(q[0] for q in X)-mg,max(q[0] for q in X)+mg;y0,y1=min(q[1] for q in X)-mg,max(q[1] for q in X)+mg;z0,z1=min(q[2] for q in X)-8,max(q[2] for q in X)+8
    tr=[]
    for t in {(int((O-y)//T),int((O-x)//T)) for x in(x0,x1) for y in(y0,y1)}:
        if t not in G:
            if len(G)>1:G.clear()
            V,TT,A,b=geom.tile_geometry(W[i],t[0],t[1],14.0);G[t]=np.array(V,dtype=float).reshape(-1,3)[np.array(TT,dtype=int).reshape(-1,3)] if len(TT) else np.zeros((0,3,3))
        a=G[t]
        if len(a):
            mn,mx=a.min(1),a.max(1);tr.append(a[(mx[:,0]>=x0)&(mn[:,0]<=x1)&(mx[:,1]>=y0)&(mn[:,1]<=y1)&(mx[:,2]>=z0)&(mn[:,2]<=z1+5)])
    a=np.concatenate(tr) if tr else np.zeros((0,3,3))
    if len(a):a=np.unique(np.round(a,3).reshape(len(a),9),axis=0)
    r=0;buf=np.zeros((20000,3));sn=ctypes.c_int();sq=lambda p,h:np.array([[p[0]-h,p[1]-h,p[2]],[p[0]+h,p[1]-h,p[2]],[p[0]+h,p[1]+h,p[2]],[p[0]-h,p[1]+h,p[2]]],dtype=float).ravel()
    for h in(.3,.6):
        if not len(a):break
        a=np.ascontiguousarray(a);D=ctypes.c_double;c4=np.array([4],dtype=np.int32);A1,B1=sq(P,h),sq(Q,h)
        r=LIB.way(dp(a),len(a),D(x0),D(x1),D(y0),D(y1),dp(A1),ip(c4),1,dp(B1),ip(c4),1,dp(buf),20000,ctypes.byref(sn),0,D(0),D(0))
        if r not in(-1,-2):break
    w=[[round(float(v),2) for v in q] for q in buf[:r]] if r>0 else None
    R[str(n)]=[r,round(sum(math.dist(p,q) for p,q in zip(w,w[1:])),1) if w else None,w]
json.dump(R,open(sys.argv[3],"w"));print(len(R),"of",len(K),collections.Counter("way" if v[0]>0 else v[0] for v in R.values()))
