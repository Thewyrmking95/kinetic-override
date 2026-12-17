"""Does the game show the pose that is in the file, and is it a natural one? Reads the bones a scripted run wrote
down in every frame (bones.log) and the attacks of autotest.log.
usage: live_pose.py <run folder> set.anims.glb [game.anims.glb]        every attack, worst moments first
       live_pose.py selftest set.anims.glb                             checks this script with lines made from the set
Per attack: the clip is laid over the recorded frames at the time shift that fits best, then
  off     largest distance between recorded and filed knee, ankle, hand, sword tip and head, seen from the hips
  hip     thigh out to the side / back, roll about its length, ankle turned sideways, as the game shows them"""
import bisect, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, add3, dot, norm, qconj, qmul, qrot, sub, unit
from plant_feet import Ankle, Hip, roll_of

SLOTS = ["Hips", "Spine1", "Spine3", "Head", "LeftArm", "LeftForeArm", "LeftHand", "RightArm", "RightForeArm", "RightHand", "WeaponRight", "LeftLeg", "RightLeg", "LeftHeel", "RightHeel"]
CLIPS = {"SingleMeleeAttackStrong01": "melee_heavy_01_idle_to_attack", "SingleMeleeAttackStrong02": "melee_heavy_02_idle_to_attack",
         "SingleMeleeAttackStrong01RecoverHit": "melee_heavy_01_hit_to_idle", "SingleMeleeAttackStrong02RecoverHit": "melee_heavy_02_hit_to_idle",
         "ParryMeleeAttack01": "parry_front", "SingleMeleeAttackCharge01": "melee_charge_01_sprint_to_attack",
         "SingleMeleeAttackCharge01RecoverHit": "melee_charge_01_hit_to_idle", "SingleMeleeAttackCharge01RecoverMiss": "melee_charge_01_miss_to_idle"}
for a in ("01", "02"):
    for b in "123":
        CLIPS["Combo%sMeleeAttackLight0%s" % (a, b)] = "melee_combo_%s_p%s" % (a, b)
    CLIPS["Combo%sMeleeAttackLight03RecoverHit" % a] = "melee_combo_%s_p3_recover" % a
for b in "123":
    CLIPS["CloseCombo01MeleeAttackLight0" + b] = "melee_combo_close_01_p" + b
TIP = [0.0, 0.9, 0.0]


class Body:
    """Everything wanted about one pose, from the slots alone (the thigh has none: the hip joint is fixed on the
    pelvis and the knee is a hinge, so it follows from the shin)."""
    def __init__(self, g):
        self.g = g; self.ankle = {S: Ankle(g, S) for S in ("Left", "Right")}; self.hip = {S: Hip(g, S) for S in self.ankle}

    def read(self, b):
        g = self.g; hq, hp = b["Hips"]; inv = qconj(hq); r = {"points": {}}
        def seen(p): return qrot(inv, sub(p, hp))
        for n in ("Head", "LeftHand", "RightHand", "LeftLeg", "RightLeg"): r["points"][n] = seen(b[n][1])
        r["points"]["Sword"] = seen(add3(b["WeaponRight"][1], qrot(b["WeaponRight"][0], TIP)))
        for S in ("Left", "Right"):
            u, k, f, h = (g.idx[S + x] for x in ("UpLeg", "Leg", "Foot", "Heel"))
            joint = add3(hp, qrot(hq, g.nodes[u]["translation"])); kq, kp = b[S + "Leg"]
            foot = add3(kp, qrot(kq, g.nodes[f]["translation"])); r["points"][S + "Foot"] = seen(foot)
            # the hinge angle that makes hip joint, knee and shin fit together
            rest = g.nodes[k].get("rotation", [0.0, 0.0, 0.0, 1.0]); along = unit(g.nodes[k]["translation"]); want = unit(sub(kp, joint)); best = None
            for deg in range(-170, 171, 2):
                a = math.radians(deg) / 2; tq = qmul(kq, qconj(qmul(rest, [0.0, math.sin(a), 0.0, math.cos(a)])))
                e = -dot(qrot(tq, along), want)
                if best is None or e < best[0]: best = (e, tq)
            local = qmul(inv, best[1]); out, fwd = self.hip[S].angles(local)
            roll = roll_of(qmul(qconj(g.nodes[u].get("rotation", [0.0, 0.0, 0.0, 1.0])), local), along)
            fq = qmul(b[S + "Heel"][0], qconj(g.nodes[h].get("rotation", [0.0, 0.0, 0.0, 1.0])))
            yaw, pitch, tilt = self.ankle[S].angles(qmul(qconj(kq), fq))
            r[S] = {"out": out, "fwd": fwd, "roll": roll, "yaw": yaw, "tilt": tilt, "bend": math.degrees(math.acos(max(-1.0, min(1.0, dot(want, unit(sub(foot, kp)))))))}
        return r


def from_game(v):        # the game: z up; the .glb: y up
    x, y, z, i, j, k, r = v
    return [i, k, -j, r], [x, z, -y]


def to_game(q, p):
    return [p[0], -p[2], p[1], q[0], -q[2], q[1], q[3]]


def load_bones(path):
    out = {}
    for l in open(path, encoding="utf-8", errors="replace"):
        parts = l.strip().split(" | ")
        if len(parts) != len(SLOTS) + 1 or any(p == "-" for p in parts[1:]): continue
        try:
            t, who = parts[0].split()[:2]; v = [[float(x) for x in p.split()] for p in parts[1:]]
        except ValueError: continue
        if all(len(x) == 7 for x in v): out.setdefault(who, []).append((float(t), {n: from_game(x) for n, x in zip(SLOTS, v)}))
    for v in out.values(): v.sort(key=lambda x: x[0])
    return out


def attacks(path):
    """(id, attack, start, end) in the game's time"""
    open_, done = {}, []
    for l in open(path, encoding="utf-8", errors="replace"):
        m = re.search(r"LOG ([\d.]+) MOVE (\S+) (\S+) phase (\d)", l)
        if not m: continue
        t, who, name, ph = float(m[1]), m[2], m[3], int(m[4])
        if who in open_ and (open_[who][0] != name or ph in (0, 1)):
            done.append((who, open_[who][0], open_[who][1], t)); del open_[who]
        if ph == 1 or (ph == 2 and who not in open_ and "Recover" in name): open_[who] = (name, t)
    return done


def lay_over(body, g, clip, frames):
    """Best time shift of the clip under the recorded frames: (shift, [(time in clip, recorded, filed)])"""
    _, ch, dur = g.clip(clip); cache = {}
    def filed(t):
        k = int(round(t * 120))
        if k not in cache:
            P = Pose(g, ch, k / 120.0); cache[k] = body.read({n: P.world(g.idx[n]) for n in SLOTS})
        return cache[k]
    live = [(t, body.read(b)) for t, b in frames]; best = None
    for s in range(-6, 13):
        sh = s / 60.0; e = []
        for t, r in live:
            if 0.0 <= t - sh <= dur:
                f = filed(t - sh); e.append(sum(min(0.5, norm(sub(r["points"][k], f["points"][k]))) for k in f["points"]))
        if len(e) > 0.5 * len(live) and (best is None or sum(e) / len(e) < best[0]): best = (sum(e) / len(e), sh)
    if not best: return None
    return best[1], [(t - best[1], r, filed(t - best[1])) for t, r in live if 0.0 <= t - best[1] <= dur]


def natural(r):
    """What is past the natural range, as text"""
    say = []
    for S in ("Left", "Right"):
        x = r[S]
        if x["out"] > 58: say.append("%s leg %.0f deg out" % (S, x["out"]))
        if -90 < x["fwd"] < -48 and x["out"] < 60: say.append("%s leg %.0f deg back" % (S, -x["fwd"]))
        if abs(x["roll"]) > 72: say.append("%s thigh rolled %.0f" % (S, x["roll"]))
        if abs(x["yaw"]) > 38: say.append("%s ankle sideways %.0f" % (S, x["yaw"]))
        if abs(x["tilt"]) > 48: say.append("%s ankle tipped %.0f" % (S, x["tilt"]))
    return say


def report(folder, g):
    body = Body(g); bones = load_bones(os.path.join(folder, "bones.log")); rows = []; strange = {}
    print("%d characters, %s frames" % (len(bones), "+".join(str(len(v)) for v in bones.values())))
    every = attacks(os.path.join(folder, "autotest.log"))
    for who, name, a, b in every:
        if who not in bones or name not in CLIPS or b - a < 0.1: continue
        # a heavy attack 2 that comes right after another one is the game's sprint variant, logged under the same name
        clip = "melee_heavy_02_sprint_to_attack" if name == "SingleMeleeAttackStrong02" and any(w == who and n == name and abs(e - a) < 0.05 and e - s > 0.6 for w, n, s, e in every) else CLIPS[name]
        ts = [x[0] for x in bones[who]]; fr = [(t - a, x) for t, x in bones[who][bisect.bisect_left(ts, a):bisect.bisect_right(ts, b)]]
        got = lay_over(body, g, clip, fr) if len(fr) > 4 else None
        if not got: continue
        sh, pairs = got; worst = max(((norm(sub(r["points"][k], f["points"][k])), k, t) for t, r, f in pairs for k in f["points"]), key=lambda x: x[0])
        # the first tenth of a second is the game's blend out of what came before
        later = [((norm(sub(r["points"][k], f["points"][k])), k, t)) for t, r, f in pairs if t > pairs[0][0] + 0.15 for k in f["points"]]
        rows.append((name, a, len(pairs), sh, worst, max(later, key=lambda x: x[0]) if later else worst))
        for t, r, f in pairs:
            for s in natural(r): strange.setdefault((name, " ".join(w for w in s.split() if not w.lstrip("-").isdigit())), []).append((a, round(t, 2), s, natural(f)))
    by = {}
    for r in rows: by.setdefault(r[0], []).append(r)
    print("attack (times seen): mean shift, largest distance file to game, and the same after the first 0.15 s")
    for n, v in sorted(by.items(), key=lambda x: -max(r[5][0] for r in x[1])):
        w, l = max(v, key=lambda r: r[4][0]), max(v, key=lambda r: r[5][0])
        print("  %-38s x%-2d %+.3f s | %.2f m %s at %.2f | later %.2f m %s at %.2f (game time %.1f)" % (n, len(v), sum(r[3] for r in v) / len(v), *w[4], *l[5], l[1]))
    print("past the natural range on screen:")
    for (n, what), v in sorted(strange.items(), key=lambda x: -len(x[1])):
        print("  %-38s %-26s %3d frames, e.g. %s at %.2f s (game time %.1f); in the file: %s" % (n, what, len(v), v[0][2], v[0][1], v[0][0], ", ".join(v[0][3]) or "fine"))
    if not rows: sys.exit("NO RESULT: no attack could be matched")
    if not strange: print("  nothing, in %d attacks" % len(rows))


def selftest(g):
    body = Body(g); worst = 0.0
    for clip in ("melee_heavy_02_idle_to_attack", "melee_combo_01_p1", "parry_front"):
        _, ch, d = g.clip(clip)
        for k in range(0, int(d * 60), 7):
            P = Pose(g, ch, k / 60.0); turn = [0.0, math.sin(0.6), 0.0, math.cos(0.6)]      # somewhere else, turned
            b = {}
            for n in SLOTS:
                q, p = P.world(g.idx[n]); b[n] = from_game(to_game(qmul(turn, q), add3(qrot(turn, p), [3.0, 0.2, -7.0])))
            r = body.read(b)
            for S in ("Left", "Right"):
                u = P.local(g.idx[S + "UpLeg"])[0]; out, fwd = body.hip[S].angles(u)
                roll = roll_of(qmul(qconj(g.nodes[g.idx[S + "UpLeg"]].get("rotation")), u), unit(g.nodes[g.idx[S + "Leg"]]["translation"]))
                yaw = body.ankle[S].angles(P.local(g.idx[S + "Foot"])[0])[0]
                e = max(abs(r[S]["out"] - out), abs(r[S]["roll"] - roll) % 359, abs(r[S]["yaw"] - yaw)); worst = max(worst, e)
    print("selftest: hip, roll and ankle read back within %.1f deg" % worst); sys.exit(0 if worst < 3 else 1)


if __name__ == "__main__":
    selftest(Game(sys.argv[2])) if sys.argv[1] == "selftest" else report(sys.argv[1], Game(sys.argv[2]))
