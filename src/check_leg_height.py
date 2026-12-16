"""Is any ankle higher (or lower) after plant_feet.py than in the clip it was made from, and is a thigh wrung?
usage: check_leg_height.py retargeted.glb planted.glb map.json   (exit code 1: a leg is off by more than 0.15 m in the air)
Feet near the floor are moved on purpose, so only ankles above 0.35 m in either file are compared; also prints
the largest turn of a leg bone per 1/60 s, where flips show.
Thigh roll: the game's own katana clips stay within about 65 deg; past 70 the skin is wrung like a cloth."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, qconj, qmul, unit
from plant_feet import roll_of, turn_deg


def main():
    a, b = Game(sys.argv[1]), Game(sys.argv[2]); bad = 0
    for clip in json.load(open(sys.argv[3], encoding="utf-8"))["clips"]:
        ca, d = a.clip(clip)[1:]; cb = b.clip(clip)[1]; n = int(d * 60); off = (0.0, 0.0, ""); fast = {0: 0.0, 1: 0.0}; last = {}; wrung = 0.0
        for k in range(n + 1):
            P = [Pose(a, ca, k / 60), Pose(b, cb, k / 60)]
            for S in ("Left", "Right"):
                h = [p.world(g.idx[S + "Foot"])[1][1] for p, g in zip(P, (a, b))]
                if max(h) > 0.35 and abs(h[1] - h[0]) > abs(off[0]):
                    off = (h[1] - h[0], k / 60, S)
                i = b.idx[S + "UpLeg"]; rest = qconj(b.nodes[i].get("rotation", [0.0, 0.0, 0.0, 1.0]))
                wrung = max(wrung, abs(roll_of(qmul(rest, P[1].local(i)[0]), unit(b.nodes[b.idx[S + "Leg"]]["translation"]))))
                for x in (0, 1):
                    for bone in ("UpLeg", "Leg"):
                        q = P[x].local((a, b)[x].idx[S + bone])[0]; key = (x, S, bone)
                        if key in last: fast[x] = max(fast[x], turn_deg(q, last[key]))
                        last[key] = q
        wrong = abs(off[0]) > 0.15 or wrung > 70; bad += wrong
        print("%-34s ankle off %+.2f m %-5s @%.2f | fastest turn %3.0f -> %3.0f deg | thigh rolled %3.0f deg%s" % (clip, off[0], off[2], off[1], fast[0], fast[1], wrung, "   <-- WRONG" if wrong else ""))
    print("%d clips with a leg thrown out of place or wrung" % bad)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
