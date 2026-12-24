# dgjoin.py <folder with <prefix><map id>/ tiles> <prefix> <out.lua> [<old .lua whose links stay>]: every map of dungeons.txt -> one ForeverDB_Nav_Instances.lua
import sys,os,re
from encode import tile_string,TILE,O
D,P,out=sys.argv[1:4];n=0;links=None;B=set()
if len(sys.argv)>4:
    # (read before the output is opened: it may be the same file)
    t=open(sys.argv[4]).read();k=t.find("\n-- links:")
    if k<0:sys.exit("no links in "+sys.argv[4])
    links=t[k+1:].splitlines(True)
with open(out,"w") as f:
    f.write("-- ForeverDB_Nav_Instances: dungeons, raids, battlegrounds and WoW Forever's own instances (one entry per map id)\nForeverDBNav = ForeverDBNav or {}\n")
    for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"dungeons.txt")):
        i,fid,name=l.rstrip("\n").split(" ",2);d="%s/%s%s"%(D,P,i);T={}
        if not os.path.isdir(d):continue
        for q in os.listdir(d):
            k=q[:-4]
            if q.endswith(".txt") and k.replace("_","").isdigit():
                s=tile_string(d+"/"+q,*map(int,k.split("_")))
                if s:T[k]=s
        if not T:continue
        n+=1;B.add(i);f.write("-- %s %s\nForeverDBNav[%s] = { v = 2, o = %.2f, tile = %.3f, tiles = {\n"%(i,name,i,O,TILE)+"".join('["%s"]="%s",\n'%(k,T[k]) for k in sorted(T))+"}}\n")
print(out,n,"maps",os.path.getsize(out))
if links:
    # (after a rebuild look at them again - links/README.md; links of a map that isn't built stay out: the file wouldn't load)
    keep=True;L=[]
    for l in links:
        m=re.match(r"ForeverDBNav\[(\d+)\]",l)
        if m:
            keep=m.group(1) in B
            if not keep:print("links of map",m.group(1),"left out: not built")
        if keep:L.append(l)
    open(out,"a").write("".join(L))
else:print("NO LINKS in it: give the old file as the 4th argument")
