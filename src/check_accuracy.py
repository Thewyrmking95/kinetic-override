"""How true is a converted set to the Skyrim clips it was made from?
usage: check_accuracy.py skeleton.hkx map.json converted.anims.glb
Every source frame is compared with the converted clip at the same moment: height of head, hands, knees and
ankles (metres, Skyrim scaled to this body) and the direction of every limb and of the blade (degrees).
Eased stretches that exist in no Skyrim clip ("a~b" first 0.2 s, "a>b", second half of "a+>b") are left out."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hkx_spline
from fp_retarget import Game, Pose, add3, dot, qconj, qmul, qrot, sub, unit

PTS = {"head": ("NPC Head", "Head")}
for s, n in (("L", "Left"), ("R", "Right")):
    PTS.update({s + " hand": ("NPC %s Hand" % s, n + "Hand"), s + " knee": ("NPC %s Calf" % s, n + "Leg"), s + " ankle": ("NPC %s Foot" % s, n + "Foot"),
                s + "_hip": ("NPC %s Thigh" % s, n + "UpLeg"), s + "_arm": ("NPC %s UpperArm" % s, n + "Arm"), s + "_elbow": ("NPC %s Forearm" % s, n + "ForeArm")})
PTS.update({"_neck": ("NPC Neck", "Neck"), "_pelvis": ("NPC Pelvis", "Hips")})
LIMBS = {"spine": ("_pelvis", "_neck")}
for s in "LR":
    LIMBS.update({s + " thigh": (s + "_hip", s + " knee"), s + " shin": (s + " knee", s + " ankle"), s + " upper arm": (s + "_arm", s + "_elbow"), s + " forearm": (s + "_elbow", s + " hand")})
SHOWN = [k for k in PTS if "_" not in k]


def parts(spec, dur):
    """(file, its first second, its last, start and end in the converted clip 0..1) of the part that is pure Skyrim."""
    a, then, sec = hkx_spline.split_ease(spec)
    if then and sec is None:
        return None
    whole = then is not None; ease = 0.2 if "~" in a else 0.0
    a, _, hold = a.partition("@")
    if hold:
        return None
    path, _, rng = a.split("~")[-1].partition("#"); h = hkx_spline.decode(path); fd = h["frameDuration"]
    t0, t1 = (float(x) for x in rng.split("-")) if rng else (0.0, (h["frames"] - 1) * fd)
    f0, f1 = round(t0 / fd), min(h["frames"] - 1, round(t1 / fd)); end = (f1 - f0) / (f1 - f0 + (round(sec / fd) if sec else f1 - f0 + 1)) if whole else 1.0
    return h, f0, f1, end, ease / fd


def main():
    sk = hkx_spline.skeleton(sys.argv[1]); ix = {b["name"].split(" [")[0]: i for i, b in enumerate(sk)}; g = Game(sys.argv[3])
    def world(h, i, f, memo):
        if i not in memo:
            p, q = h["tracks"][i][f] if h and i < len(h["tracks"]) else (sk[i]["pos"], sk[i]["rot"]); par = sk[i]["parent"]
            if par < 0: memo[i] = ([0.0, 0.0, 0.0, 1.0], [0.0, 0.0, 0.0])      # the root: the retarget takes it out as well
            else:
                Q, P = world(h, par, f, memo); memo[i] = (qmul(Q, list(q)), add3(P, qrot(Q, list(p))))
        return memo[i]
    turn = lambda v: [v[0], v[2], -v[1]]                  # Skyrim: x right, y forward, z up; glb: y up, -z forward
    rest = Pose(g, {}, 0.0); scale = rest.world(g.idx["Hips"])[1][1] / world(None, ix["NPC Pelvis"], 0, {})[1][2]; allh, alla = {}, {}
    for clip, spec in json.load(open(sys.argv[2], encoding="utf-8"))["clips"].items():
        _, ch, d = g.clip(clip); got = parts(spec, d)
        if not got:
            print("%-32s eased, or started as in the game: nothing to compare" % clip); continue
        h, f0, f1, end, ease = got; hd, an = {}, {}
        for f in range(f0, f1 + 1):
            if f - f0 < ease: continue
            t = d * end * (f - f0) / max(1, f1 - f0); p = Pose(g, ch, t); m = {}
            A = {k: turn([x * scale for x in world(h, ix[a], f, m)[1]]) for k, (a, b) in PTS.items()}
            B = {k: p.world(g.idx[b])[1] for k, (a, b) in PTS.items()}
            for k in SHOWN: hd.setdefault(k, []).append((B[k][1] - A[k][1], t, A[k][1], B[k][1]))
            dirs = {k: (unit(sub(A[b], A[a])), unit(sub(B[b], B[a]))) for k, (a, b) in LIMBS.items()}
            dirs["blade"] = (unit(turn(qrot(world(h, ix["Weapon"], f, m)[0], [0, 1, 0]))), unit(qrot(p.world(g.idx["WeaponRight"])[0], [0, 1, 0])))
            for k, (a, b) in dirs.items(): an.setdefault(k, []).append((math.degrees(math.acos(max(-1, min(1, dot(a, b))))), t))
        print("%s (%.2f s)" % (clip, d))
        print("   height m:  " + "  ".join("%s %+.2f@%.2f" % (k, *max(v, key=lambda x: abs(x[0]))[:2]) for k, v in hd.items()))
        print("   highest point, Skyrim/ours:  " + "  ".join("%s %.2f/%.2f" % (k, max(x[2] for x in v), max(x[3] for x in v)) for k, v in hd.items()))
        print("   angle deg: " + "  ".join("%s %.0f@%.2f" % (k, *max(v)) for k, v in an.items()))
        for k, v in hd.items(): allh.setdefault(k, []).extend(x[0] for x in v)
        for k, v in an.items(): alla.setdefault(k, []).extend(x[0] for x in v)
    print("ALL height: " + "  ".join("%s mean %+.3f worst %+.2f" % (k, sum(v) / len(v), max(v, key=abs)) for k, v in allh.items()))
    print("ALL angle:  " + "  ".join("%s mean %.1f worst %.0f" % (k, sum(v) / len(v), max(v)) for k, v in alla.items()))


if __name__ == "__main__":
    main()
