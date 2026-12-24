# lost.py <old nav folder> <new nav folder> <forever.json.gz>: creature / object spots (spwz) the old map reached and the new one cut off
import sys,json,gzip,collections
from navcmp import M,area
old,new=sys.argv[1],sys.argv[2];d=json.load(gzip.open(sys.argv[3]))
for mp in(1,0):
    a=M(old,mp);S=[]
    for k,rows in d['spwz'].items():
        for g in rows:
            if g[0]!=mp:continue
            for j in range(1,len(g)-2,3):
                x,y,z=g[j:j+3];i=a.at(x,y,z,4)
                if i is not None and a.A[a.f(i)]>=200000:S.append((k,x,y,z,a.f(i)))
    per=collections.defaultdict(collections.Counter)
    PP=[(sum(q[0] for q in p[3])/len(p[3]),sum(q[1] for q in p[3])/len(p[3]),a.z(i),area(p[3]),a.f(i)) for i,p in enumerate(a.p) if a.A[a.f(i)]>=200000 and area(p[3])>40]
    del a
    b=M(new,mp)
    for x,y,z,A,c in PP:
        n=b.at(x,y,z,2)
        if n is not None:per[c][b.f(n)]+=A
    main={c:v.most_common(1)[0][0] for c,v in per.items()}
    L=collections.defaultdict(list);off=0
    for k,x,y,z,c in S:
        n=b.at(x,y,z,4)
        if n is None:off+=1;continue
        if b.f(n)!=main[c]:L[b.f(n)].append((k,(d['npc' if k[0]=='c' else 'obj'].get(k[1:]) or ['?'])[0],round(x),round(y),round(z)))
    print("map",mp,"spots reached in the old map",len(S),"now off the floor",off,"now on a cut-off piece",sum(map(len,L.values())))
    for c,v in sorted(L.items(),key=lambda t:-len(t[1])):
        n=collections.Counter(q[1] for q in v);print("  %d yd2 %d spots"%(b.A[c],len(v)),v[0][2:],dict(n.most_common(6)))
