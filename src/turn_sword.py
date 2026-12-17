"""Turn the sword a little where the blade would pass through the body.
usage: turn_sword.py set.anims.glb out.glb map.json
map.json: "sword_turn": { "<clip>": [[from, to, degrees, [x, y, z], ease in, ease out, "sword" or "hand"], ...] }
Seconds of the clip; axis in the sword's own axes (blade = +y); full between from and to, eased to nothing around it.
"hand": the wrist makes the turn and takes the sword along, for turns too large to slip through the grip."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, qconj, qmul, qnorm, save, unit
from plant_feet import put

FPS = 60


def weight(t, a, b, ein, eout):
    x = 1.0 if a <= t <= b else 1.0 - (a - t) / max(ein, 1e-6) if t < a else 1.0 - (t - b) / max(eout, 1e-6)
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)


def main():
    src, dst, mp = sys.argv[1:4]; todo = json.load(open(mp, encoding="utf-8")).get("sword_turn", {}); g = Game(src)
    hand, sword = g.idx["RightHand"], g.idx["WeaponRight"]
    for clip, turns in todo.items():
        a, ch, dur = g.clip(clip); n = max(3, int(round(dur * FPS)) + 1); rows = {(hand, "rotation"): [], (sword, "rotation"): []}
        for i in range(n):
            t = dur * i / (n - 1); P = Pose(g, ch, t); h, w = list(P.local(hand)[0]), list(P.local(sword)[0])
            for t0, t1, deg, axis, ein, eout, what in turns:
                r = math.radians(deg * weight(t, t0, t1, ein, eout)) / 2
                if abs(r) < 1e-6: continue
                q = [x * math.sin(r) for x in unit(axis)] + [math.cos(r)]
                if what == "hand": h = qmul(h, qmul(qmul(w, q), qconj(w)))
                else: w = qmul(w, q)
            for k, q in ((hand, h), (sword, w)):
                R = rows[(k, "rotation")]
                if R and sum(x * y for x, y in zip(R[-1], q)) < 0: q = [-x for x in q]
                R.append(tuple(qnorm(q)))
        if all(x[6] != "hand" for x in turns): del rows[(hand, "rotation")]
        if all(x[6] == "hand" for x in turns): del rows[(sword, "rotation")]
        put(g, a, rows, dur, n)
    save(g, dst); print("sword turned in %d clips" % len(todo))


if __name__ == "__main__":
    main()
