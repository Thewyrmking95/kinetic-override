"""Start a converted clip with the game's own movement and blend over to the converted one.
usage: keep_start.py converted.glb game.anims.glb out.glb map.json      (between hkx_retarget.py and plant_feet.py)
map.json: "start": { "<clip>": [0.6, 0.3] } = the game's poses for 0.6 s, then 0.3 s of blending. For attacks whose
beginning belongs to the fight: holding the opponent's blade in a parry, running in a charge. Times are the game
clip's own. The root motion of the kept part stays in; plant_feet.py then works out the steps in between."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, dot, qconj, qmul, qnorm, save
from plant_feet import Sole, put

FPS = 60


def mix(a, b, u):
    if dot(a[:3], b[:3]) + a[3] * b[3] < 0: b = [-x for x in b]
    return tuple(qnorm([x + (y - x) * u for x, y in zip(a, b)]))


def main():
    src, gsrc, dst, mp = sys.argv[1:5]; start = json.load(open(mp, encoding="utf-8")).get("start", {})
    g, game = Game(src), Game(gsrc); sole = Sole(g, "idle_combat")
    feet = {}                                # plant_feet levels every foot by the same turn: taken out of the game's poses here
    for S in ("Left", "Right"):
        feet[g.idx[S + "Foot"]] = qconj(sole.fix[S]); feet[g.idx[S + "ToeBase"]] = qconj(sole.toe[S])
    ref = g.idx["reference_joint"]
    for clip, (keep, blend) in start.items():
        a, ch, dur = g.clip(clip); gch, gdur = game.clip(clip)[1:]
        n = max(3, int(round(dur * FPS)) + 1); rows = {}
        nodes = sorted({k for k in ch if k[1] in ("rotation", "translation")} | {k for k in gch if k[1] in ("rotation", "translation")})
        for i in range(n):
            t = dur * i / (n - 1); u = max(0.0, min(1.0, (t - keep) / blend)); u = u * u * (3 - 2 * u)
            P, Q = Pose(g, ch, t), Pose(game, gch, min(t, gdur))
            for node, what in nodes:
                x, y = Q.local(node), P.local(node)
                if what == "rotation":
                    q = list(x[0])
                    if node in feet: q = qmul(q, feet[node])
                    rows.setdefault((node, what), []).append(mix(q, list(y[0]), u))
                elif node != ref:
                    rows.setdefault((node, what), []).append(tuple(p + (r - p) * u for p, r in zip(x[1], y[1])))
        put(g, a, rows, dur, n)
        print("%s: the game's own start for %.2f s, converted from %.2f s on" % (clip, keep, keep + blend))
    save(g, dst)


if __name__ == "__main__":
    main()
