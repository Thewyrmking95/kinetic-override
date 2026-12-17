"""Is an upper arm wrung or an elbow bent the wrong way? usage: check_arms.py set.anims.glb game.anims.glb map.json
Roll of the upper arm about its length: past the range of the game's own clips (all but 1 frame in 1000; 20 deg more inward) the
shoulder and elbow look odd. Exit code 1 if a clip is outside for two frames (1/30 s each) or more."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, dot, qconj, qmul, sub, unit
from plant_feet import roll_of


def arm(g, P, S):
    i = g.idx[S + "Arm"]; roll = roll_of(qmul(qconj(g.nodes[i].get("rotation", [0.0, 0.0, 0.0, 1.0])), P.local(i)[0]), unit(g.nodes[g.idx[S + "ForeArm"]]["translation"]))
    s, e, h = (P.world(g.idx[S + x])[1] for x in ("Arm", "ForeArm", "Hand"))
    return roll, math.degrees(math.acos(max(-1.0, min(1.0, dot(unit(sub(e, s)), unit(sub(h, e)))))))


def main():
    g, o = Game(sys.argv[1]), Game(sys.argv[2]); lim = {}; bad = 0
    for S in ("Left", "Right"):
        v = sorted(arm(o, Pose(o, ch, k / 30), S)[0] for a in o.js["animations"] for _, ch, d in [o.clip(a["name"])] for k in range(int(d * 30) + 1))
        lim[S] = (v[len(v) // 1000] - 20, v[-1 - len(v) // 1000])
    for clip in json.load(open(sys.argv[3], encoding="utf-8"))["clips"]:
        _, ch, d = g.clip(clip)
        for S in lim:
            out = []
            for k in range(int(d * 30) + 1):
                r, b = arm(g, Pose(g, ch, k / 30), S)
                if b > 12 and not lim[S][0] <= r <= lim[S][1]: out.append((abs(r), k / 30, r, b))
            if len(out) >= 2:
                bad += 1; w = max(out); print("%-34s %-5s upper arm rolled %4.0f deg at %.2f s (elbow bent %.0f), %d frames outside %.0f to %.0f   <-- WRONG" % (clip, S, w[2], w[1], w[3], len(out), *lim[S]))
    print("%d arms wrung" % bad); sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
