"""Feet of NPC clips against the floor. usage: check_feet.py map.json label=<glb> ...
slide = metres either foot moves over the ground while its sole is within 1.5 cm of the floor (in a step the
foot is higher); under = deepest the sole gets below the floor; jump = largest turn of a leg bone in 1/60 s."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, qrot, sub
from plant_feet import Sole

mp = json.load(open(sys.argv[1], encoding="utf-8"))["clips"]
sets = [(a.split("=", 1)[0], Game(a.split("=", 1)[1])) for a in sys.argv[2:]]
for c in mp:
    for l, g in sets:
        so = Sole(g, None); _, ch, d = g.clip(c); n = max(2, int(d * 60)); ri = g.idx["reference_joint"]
        slide = 0.0; under = 0.0; jump = (0, ""); prev = None
        for k in range(n + 1):
            p = Pose(g, ch, d * k / n); r = p.local(ri)[1]; cur = {}; q = {}
            for S in ("Left", "Right"):
                fq, f = p.world(g.idx[S + "Foot"]); h = [f[1] + qrot(fq, x)[1] for x in so.pts[S]]
                ball = p.world(g.idx[S + "ToeBase"])[1]
                cur[S] = (min(h), ball[0] - r[0], ball[2] - r[2]); under = min(under, min(h))
                for b in ("UpLeg", "Leg", "Foot"):
                    q[S + b] = p.local(g.idx[S + b])[0]
            if prev:
                for S in cur:
                    if max(cur[S][0], prev[0][S][0]) < 0.015:
                        slide += math.hypot(cur[S][1] - prev[0][S][1], cur[S][2] - prev[0][S][2])
                for b in q:
                    a = 2 * math.degrees(math.acos(min(1.0, abs(sum(x * y for x, y in zip(q[b], prev[1][b]))))))
                    jump = max(jump, (a, "%s@%.2f" % (b, d * k / n)))
            prev = (cur, q)
        print("%-34s %-9s slide %.2f m  under %4.1f cm  jump %3.0f %s" % (c if l == sets[0][0] else "", l, slide, -100 * under, jump[0], jump[1]))
