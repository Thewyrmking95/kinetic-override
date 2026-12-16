"""One check for a converted NPC melee set, to run before any game test. Judged against the game's own set.
usage: check_npc_set.py map.json game.anims.glb ours.anims.glb      (exit code 1 = something to fix)
Looks at: hops between clips that follow each other, sliding and sunken feet, sudden turns of leg bones,
a still idle, and whether an attack can deal its damage (see README, Timing of melee attack clips)."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, norm, qrot, sub
from plant_feet import Sole

BODY = ("Hips", "Head", "LeftLeg", "RightLeg", "LeftFoot", "RightFoot", "RightHand")
LEGS = [s + b for s in ("Left", "Right") for b in ("UpLeg", "Leg", "Foot")]


def ang(a, b):
    return 2 * math.degrees(math.acos(min(1.0, abs(sum(x * y for x, y in zip(a, b))))))


def look(g, so, c):
    _, ch, d = g.clip(c); n = max(2, int(d * 60)); ri = g.idx["reference_joint"]
    r = {"slide": 0.0, "under": 0.0, "turn": 0.0, "sway": 0.0}; prev = None
    for k in range(n + 1):
        p = Pose(g, ch, d * k / n); o = p.local(ri)[1]; feet = {}
        for S in ("Left", "Right"):
            q, f = p.world(g.idx[S + "Foot"]); low = min(f[1] + qrot(q, x)[1] for x in so.pts[S])
            t = p.world(g.idx[S + "ToeBase"])[1]; feet[S] = (low, t[0] - o[0], t[2] - o[2]); r["under"] = max(r["under"], -low)
        legs = {b: p.local(g.idx[b])[0] for b in LEGS}; at = {b: p.world(g.idx[b])[1] for b in BODY}
        if prev:
            for S in feet:
                if max(feet[S][0], prev[0][S][0]) < 0.015:
                    r["slide"] += math.hypot(feet[S][1] - prev[0][S][1], feet[S][2] - prev[0][S][2])
            r["turn"] = max([r["turn"]] + [ang(legs[b], prev[1][b]) for b in LEGS])
            r["sway"] = max(r["sway"], norm(sub(at["Head"], r["start"]["Head"])))
        else:
            r["start"] = at
        prev = (feet, legs)
    r["end"] = at
    return r


def main():
    cfg = json.load(open(sys.argv[1], encoding="utf-8")); clips = list(cfg["clips"]); nxt = cfg.get("next", {}); idle = "idle_combat"
    G, O = Game(sys.argv[2]), Game(sys.argv[3]); sg, so = Sole(G, None), Sole(O, None)
    ours = {c: look(O, so, c) for c in clips}; bad = 0
    for c in clips:
        a, b = look(G, sg, c), ours[c]; say = []
        if b["slide"] > max(0.6, 1.3 * a["slide"]): say.append("feet slide %.2f m (game %.2f)" % (b["slide"], a["slide"]))
        if b["under"] > max(0.03, a["under"] + 0.01): say.append("feet %.0f cm under the floor (game %.0f)" % (100 * b["under"], 100 * a["under"]))
        if b["turn"] > 40: say.append("a leg bone turns %.0f deg in 1/60 s" % b["turn"])
        if c == idle and b["sway"] < 0.003: say.append("the idle stands completely still")
        n = nxt.get(c, idle)
        if c != idle and n in ours:
            w, hop = max((norm(sub(b["end"][k], ours[n]["start"][k])), k) for k in BODY)
            if w > 0.06: say.append("%s hops %.0f cm when %s follows" % (hop, 100 * w, n))
        an = next(x for x in O.js["animations"] if x["name"] == c)
        lo = next((e for e in (an.get("extras") or {}).get("animEvents") or [] if e.get("type") == "Phase" and e.get("eventName") == "loop"), None)
        if lo and lo["durationInFrames"] < 6: say.append("loop phase of %d frames: some attackers deal no damage" % lo["durationInFrames"])
        if say:
            bad += 1; print("%s: %s" % (c, "; ".join(say)))
    print("%d of %d clips need a look" % (bad, len(clips)) if bad else "all %d clips pass" % len(clips))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
