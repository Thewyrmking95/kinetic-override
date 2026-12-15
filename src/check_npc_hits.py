"""NPC clips: when is the blade fastest (relative to the hips), counted from the start of the loop phase?"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import *
def run(p,lab):
    g=Game(p); wr=g.idx["WeaponRight"]; hp=g.idx["Hips"]
    for a in g.js["animations"]:
        ph={e["eventName"]:(e["startFrame"]/30,e["durationInFrames"]/30) for e in (a.get("extras") or {}).get("animEvents") or [] if e.get("type")=="Phase"}
        n=a["name"]
        if "loop" not in ph or not n.startswith("melee_"): continue
        _,ch,d=g.clip(n); N=int(d*60); pts=[]
        for k in range(N+1):
            P=Pose(g,ch,k/60); q,w=P.world(wr); pts.append(sub(add3(w,qrot(q,[0,.9,0])),P.world(hp)[1]))
        sp=[norm(sub(pts[i+1],pts[i]))*60 for i in range(N)]
        L,D=ph["loop"]
        near=[i for i in range(N) if L-0.15<=i/60]
        i=max(near,key=lambda i:sp[i]); m=sp[i]; fast=[j for j in near if sp[j]>m*.5]
        print("%-5s %-32s len %.2f loop %.2f-%.2f (%.2f s) peak %4.1f m/s at loop%+.2f, fast loop%+.2f..%+.2f"%(lab,n,d,L,L+D,D,m,(i+.5)/60-L,fast[0]/60-L,(fast[-1]+1)/60-L))
for a in sys.argv[1:]: l,p=a.split("=",1); run(p,l)
