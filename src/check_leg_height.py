"""Is any ankle higher (or lower) after plant_feet.py than in the clip it was made from, and is a thigh wrung?
usage: check_leg_height.py retargeted.glb planted.glb map.json   (exit code 1: a leg is off by more than 0.15 m in the air)
Feet near the floor are moved on purpose, so only ankles above 0.35 m in either file are compared; also prints
the largest turn of a leg bone per 1/60 s, where flips show.
Thigh roll: the game's own katana clips stay within about 65 deg; past 70 the skin is wrung like a cloth.
Ankle: turned sideways against the shin past 35 deg, or tipped over past 45 (game at most 42 and 43), looks twisted.
Hip: a leg more than 60 deg out to the side looks broken (game: nearly always under 50). Where the source has one
there, plant_feet.py brings it down, so its height is not compared."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, qconj, qmul, unit
from plant_feet import Ankle, Hip, roll_of, turn_deg


def main():
    a, b = Game(sys.argv[1]), Game(sys.argv[2]); bad = 0; ankle = {S: Ankle(b, S) for S in ("Left", "Right")}; hip = {S: Hip(b, S) for S in ankle}
    for clip in json.load(open(sys.argv[3], encoding="utf-8"))["clips"]:
        ca, d = a.clip(clip)[1:]; cb = b.clip(clip)[1]; n = int(d * 60); off = (0.0, 0.0, ""); fast = {0: 0.0, 1: 0.0}; last = {}; wrung = yaw = tilt = side = 0.0; near = {}
        for k in range(n + 1):
            P = [Pose(a, ca, k / 60), Pose(b, cb, k / 60)]
            for S in ("Left", "Right"):
                h = [p.world(g.idx[S + "Foot"])[1][1] for p, g in zip(P, (a, b))]
                was = hip[S].angles(P[0].local(a.idx[S + "UpLeg"])[0]); side = max(side, hip[S].angles(P[1].local(b.idx[S + "UpLeg"])[0])[0])
                if was[0] > 40 or -120 < was[1] < -34: near[S] = k
                if k - near.get(S, -99) > 6 and max(h) > 0.35 and abs(h[1] - h[0]) > abs(off[0]):
                    off = (h[1] - h[0], k / 60, S)
                i = b.idx[S + "UpLeg"]; rest = qconj(b.nodes[i].get("rotation", [0.0, 0.0, 0.0, 1.0]))
                wrung = max(wrung, abs(roll_of(qmul(rest, P[1].local(i)[0]), unit(b.nodes[b.idx[S + "Leg"]]["translation"]))))
                y, _, z = ankle[S].angles(P[1].local(b.idx[S + "Foot"])[0]); yaw, tilt = max(yaw, abs(y)), max(tilt, abs(z))
                for x in (0, 1):
                    for bone in ("UpLeg", "Leg"):
                        q = P[x].local((a, b)[x].idx[S + bone])[0]; key = (x, S, bone)
                        if key in last: fast[x] = max(fast[x], turn_deg(q, last[key]))
                        last[key] = q
        wrong = abs(off[0]) > 0.15 or wrung > 70 or yaw > 35 or tilt > 45 or side > 60; bad += wrong
        print("%-34s ankle off %+.2f m %-5s @%.2f | fastest turn %3.0f -> %3.0f deg | thigh rolled %3.0f, ankle sideways %3.0f, tipped %3.0f, leg out %3.0f deg%s" % (clip, off[0], off[2], off[1], fast[0], fast[1], wrung, yaw, tilt, side, "   <-- WRONG" if wrong else ""))
    print("%d clips with a leg thrown out of place, wrung, out sideways or a twisted ankle" % bad)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
