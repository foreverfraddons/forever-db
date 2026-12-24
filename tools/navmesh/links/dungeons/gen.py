import random,os
from dn import *
random.seed(11);TXT=open("instB.lua").read()
for l in open("/home/claude/forever-db/tools/navmesh/dungeons.txt"):
    i=l.split()[0]
    if "ForeverDBNav[%s] ="%i not in TXT:continue
    p="sp/spwz%s.txt"%i;m=D("instB.lua",int(i))if not os.path.exists(p) or len(open(p).readlines())<20 else None
    if m:
        c=m.A.most_common(1)[0][0];Q=[k for k in range(len(m.p)) if m.f(k)==c and area(m.p[k][3])>1]
        W=[area(m.p[k][3])**.5 for k in Q]
        S=[]
        for k in random.choices(Q,W,k=240):
            q=m.p[k][3];x=sum(v[0] for v in q)/len(q);y=sum(v[1] for v in q)/len(q);S.append(("p%d"%k,"%.1f"%x,"%.1f"%y,"%.1f"%m.h(k,x,y)))
    else:S=[q.split() for q in open(p)]
    with open("sp/r%s.txt"%i,"w") as f:
        n=0
        while n<100:
            a,b=random.sample(S,2)
            if m and not 40<((float(a[1])-float(b[1]))**2+(float(a[2])-float(b[2]))**2)**.5<700 and random.random()<.95:continue
            f.write("%s-%s|%s\n"%(a[0],b[0]," ".join(list(a[1:])+list(b[1:]))));n+=1
