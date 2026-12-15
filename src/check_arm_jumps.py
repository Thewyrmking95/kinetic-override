"""Largest turn per real 1/60 s of arm bones and camera-relative hand travel, as the game plays the clip."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import *
sets=[("game",r"work/fpk/export/base/animations/weapon/katana/pwa_katana.anims.glb"),("new",sys.argv[1])]
G={l:Game(p) for l,p in sets}
import json
B=["RightShoulder","RightArm","RightForeArm","RightHand","LeftArm","LeftForeArm","LeftHand"]
for c in json.load(open("work/skyrim/fp/map.json",encoding="utf-8"))["clips"]:
    for l,g in G.items():
        a,ch,d=g.clip(c); tm=TIMING.get(c[:5]); ph=phases_of(a,d)
        if tm and tm["phases"] and ph and not c.endswith("_hit"):
            S,A,R=tm["phases"]; T=S+A+R; f=Warp([0,S,S+A,T],ph)
        else: T=d; f=lambda t:t
        n=int(T*60); prev=None; mx={b:(0,0) for b in B}
        for k in range(n+1):
            P=Pose(g,ch,f(k/60)); cur={b:P.local(g.idx[b])[0] for b in B}
            if prev:
                for b in B:
                    ang=math.degrees(2*math.acos(min(1,abs(sum(x*y for x,y in zip(cur[b],prev[b]))))))
                    if ang>mx[b][0]: mx[b]=(ang,k/60)
            prev=cur
        print("%-20s %-5s"%(c if l=="game" else "",l)," ".join("%s %.0f@%.2f"%(b.replace("Right","R").replace("Left","L"),*mx[b]) for b in B))
