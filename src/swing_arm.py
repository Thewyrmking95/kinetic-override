"""Swing the whole right arm a little from the shoulder where the blade would pass through the body and a turn of the sword cannot help.
usage: swing_arm.py set.anims.glb out.glb map.json      (before turn_sword.py)
map.json: "arm_swing": { "<clip>": [[from, to, ease in, ease out, [arm], [wrist]], ...] }
Seconds of the clip. arm = turn about the shoulder as axis times degrees, in the axes of Spine3; wrist = turn of the hand with
the sword, axis times degrees in the sword's own axes. Full between from and to, eased to nothing around it. Elbow untouched."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, qconj, qmul, qnorm, save, unit
from plant_feet import put
from turn_sword import weight

FPS = 60


def turn(v, w):
    d = math.sqrt(sum(x * x for x in v)); r = math.radians(d * w) / 2
    return [0.0, 0.0, 0.0, 1.0] if abs(r) < 1e-7 else [x * math.sin(r) for x in unit(v)] + [math.cos(r)]


def main():
    src, dst, mp = sys.argv[1:4]; todo = json.load(open(mp, encoding="utf-8")).get("arm_swing", {}); g = Game(src)
    chest, arm, hand, sword = (g.idx[n] for n in ("Spine3", "RightArm", "RightHand", "WeaponRight"))
    for clip, swings in todo.items():
        a, ch, dur = g.clip(clip); n = max(3, int(round(dur * FPS)) + 1); rows = {(arm, "rotation"): [], (hand, "rotation"): []}
        for i in range(n):
            t = dur * i / (n - 1); P = Pose(g, ch, t); u, h, s = list(P.local(arm)[0]), list(P.local(hand)[0]), list(P.local(sword)[0])
            c = P.world(chest)[0]; up = qmul(P.world(arm)[0], qconj(u))      # the collar bone, from which the arm hangs
            for t0, t1, ein, eout, va, vw in swings:
                w = weight(t, t0, t1, ein, eout)
                if w < 1e-6: continue
                r = qmul(qmul(c, turn(va, w)), qconj(c)); u = qmul(qmul(qmul(qconj(up), r), up), u)
                h = qmul(h, qmul(qmul(s, turn(vw, w)), qconj(s)))
            for k, q in ((arm, u), (hand, h)):
                R = rows[(k, "rotation")]
                if R and sum(x * y for x, y in zip(R[-1], q)) < 0: q = [-x for x in q]
                R.append(tuple(qnorm(q)))
        put(g, a, rows, dur, n)
    save(g, dst); print("arm swung in %d clips" % len(todo))


if __name__ == "__main__":
    main()
