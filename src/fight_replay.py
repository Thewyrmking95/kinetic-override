"""Replay a recorded fight three ways: as the game showed it, as the converted clips have it, as Skyrim has it.
usage: fight_replay.py <run folder> set.anims.glb skeleton.hkx map.json out.json [from to]      (seconds of the recording's clock)
       draw it with blender -b -P src/fight_draw.py -- out.json film.mp4
Places and headings come from the run; which attack plays when comes from autotest.log. Where somebody blocks, dodges
or is hit the game plays its own clips: there the other two versions have nothing to show.
A limb is marked where its direction differs: game against file by more than 20 deg, file against Skyrim by more than 30."""
import bisect, collections, json, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hkx_spline
import live_pose as lp
from fp_retarget import Game, Pose, add3, dot, norm, qconj, qmul, qrot, slerp, sub, unit

CLIPS = dict(lp.CLIPS, InfiniteGenericMeleeAttackStartup01="melee_combo_infinite_startup_01", InfiniteGenericMeleeAttackStartup02="melee_combo_infinite_startup_02",
             CloseCombo01MeleeAttackLight03RecoverHit="melee_combo_close_01_p3_recover")
for i in "123": CLIPS["InfiniteGenericMeleeAttackFromAttack0" + i] = "melee_combo_infinite_attack_0" + i
SKY = {"hips": "NPC Pelvis", "neck": "NPC Neck", "head": "NPC Head"}; OUR = {"hips": "Hips", "neck": "Neck", "head": "Head"}
for s, n in (("L", "Left"), ("R", "Right")):
    SKY.update({s + k: v % s for k, v in (("hip", "NPC %s Thigh"), ("knee", "NPC %s Calf"), ("ankle", "NPC %s Foot"), ("toe", "NPC %s Toe0"), ("shoulder", "NPC %s UpperArm"), ("elbow", "NPC %s Forearm"), ("hand", "NPC %s Hand"))})
    OUR.update({s + k: n + v for k, v in (("hip", "UpLeg"), ("knee", "Leg"), ("ankle", "Foot"), ("toe", "ToeBase"), ("shoulder", "Arm"), ("elbow", "ForeArm"), ("hand", "Hand"))})
LIMBS = [("hips", "neck")] + [(s + a, s + b) for s in "LR" for a, b in (("hip", "knee"), ("knee", "ankle"), ("ankle", "toe"), ("shoulder", "elbow"), ("elbow", "hand"))] + [("grip", "tip")]
FPS = 30
EASE = 0.2      # the game eases from the pose he is in to the new clip: measured 0.2 s, not a fault of the file


class Source:
    """The Skyrim pose a converted clip was made from, at any moment of the clip."""
    def __init__(self, skel, scale_to):
        self.sk = hkx_spline.skeleton(skel); self.ix = {b["name"].split(" [")[0]: i for i, b in enumerate(self.sk)}; self.files = {}; self.specs = {}
        self.scale = scale_to / self.world(None, self.ix["NPC Pelvis"], 0, {})[1][2]

    def world(self, h, i, f, memo):
        if i not in memo:
            p, q = h["tracks"][i][f] if h and i < len(h["tracks"]) else (self.sk[i]["pos"], self.sk[i]["rot"]); par = self.sk[i]["parent"]
            if par < 0: memo[i] = ([0.0, 0.0, 0.0, 1.0], [0.0, 0.0, 0.0])
            else:
                Q, P = self.world(h, par, f, memo); memo[i] = (qmul(Q, list(q)), add3(P, qrot(Q, list(p))))
        return memo[i]

    def compose(self, spec):
        """The same joining, cutting, holding and easing hkx_retarget.py does, see there."""
        if spec in self.specs: return self.specs[spec]
        mix = lambda a, b, e: ([a[0][c] + (b[0][c] - a[0][c]) * e for c in range(3)], slerp(a[1], b[1], e)); s3 = lambda e: e * e * (3 - 2 * e)
        a, b, sec = hkx_spline.split_ease(spec)
        if b is not None:
            A, B = self.compose(a), self.compose(b); fd = A["frameDuration"]; whole = sec is not None; n = (max(3, int(round(sec / fd)) + 1) if sec else A["frames"] + 1) if whole else 13
            over = max(0, min(A["frames"] - 2, int(round(hkx_spline.overlap(spec) / fd)))) if whole else 0; m = (A["frames"] if whole else 1) + n - 1; first = (A["frames"] - 1 if whole else 0) - over
            V = []   # poses the ease curves toward ("a+0.8>v.hkx#0.3*0.6>b"), as in hkx_retarget.py
            for v in hkx_spline.vias(spec):
                v, _, w = v.partition("*"); path, _, t0 = v.partition("#"); t0 = float(t0 or 0.0)
                V.append((self.compose("%s#%g-%g" % (path, t0, t0 + 0.1))["tracks"], float(w or 1.0)))
            def curve(i, p, q, e):
                mid = mix(p, q, 0.5); pts = [p] + [mix(mid, tv[i][0], w) for tv, w in V if i < len(tv)] + [q]
                while len(pts) > 1: pts = [mix(x, y, e) for x, y in zip(pts, pts[1:])]
                return pts[0]
            T = [[curve(i, x[min(j, len(x) - 1)] if whole else x[-1], y[0], s3(max(0.0, (j - first) / (m - 1 - first)))) for j in range(m)]
                 for i, (x, y) in enumerate(zip(A["tracks"], B["tracks"]))]
            h = {"tracks": T, "frames": m, "frameDuration": fd}
        elif "~" in spec:
            parts = spec.split("~"); a, b = parts[0], parts[-1]; A, h = self.compose(a), dict(self.compose(b)); m = min(h["frames"] - 1, max(2, int(round(0.2 / h["frameDuration"])))); T = [list(t) for t in h["tracks"]]
            V = []
            for v in parts[1:-1]:
                v, _, w = v.partition("*"); path, _, t0 = v.partition("#"); t0 = float(t0 or 0.0)
                V.append((self.compose("%s#%g-%g" % (path, t0, t0 + 0.1))["tracks"], float(w or 1.0)))
            for i, (x, t) in enumerate(zip(A["tracks"], T)):
                for j in range(m):
                    mid = mix(x[0], t[j], 0.5); pts = [x[0]] + [mix(mid, tv[i][0], w) for tv, w in V if i < len(tv)] + [t[j]]
                    while len(pts) > 1: pts = [mix(p, q, s3(j / m)) for p, q in zip(pts, pts[1:])]
                    t[j] = pts[0]
            h["tracks"] = T
        else:
            body, _, hold = spec.partition("@"); path, _, rng = body.partition("#"); h = dict(self.files.setdefault(path, None) or hkx_spline.decode(path)); self.files[path] = dict(h); fd = h["frameDuration"]
            if rng:
                f0, f1 = (int(round(float(x) / fd)) for x in rng.split("-")); f1 = min(f1, h["frames"] - 1); h["tracks"] = [t[f0:f1 + 1] for t in h["tracks"]]; h["frames"] = f1 - f0 + 1
            if hold:
                k = int(round(float(hold) / fd)); h["tracks"] = [[t[0]] * k + list(t) for t in h["tracks"]]; h["frames"] += k
        self.specs[spec] = h; return h

    def points(self, spec, u):
        h = self.compose(spec); f = max(0, min(h["frames"] - 1, int(round(u * (h["frames"] - 1))))); m = {}; turn = lambda v: [v[0], v[2], -v[1]]
        P = {k: turn([x * self.scale for x in self.world(h, self.ix[n], f, m)[1]]) for k, n in SKY.items() if n in self.ix}
        q, p = self.world(h, self.ix["Weapon"], f, m); d = turn(qrot(q, [0.0, 1.0, 0.0])); w = turn([x * self.scale for x in p]); P["grip"], P["tip"] = w, add3(w, [0.9 * x for x in d])
        return P


def ours(g, clip, t):
    P = Pose(g, g.clip(clip)[1], t); r = {k: list(P.world(g.idx[n])[1]) for k, n in OUR.items()}
    q, p = P.world(g.idx["WeaponRight"]); r["grip"], r["tip"] = list(p), add3(p, qrot(q, [0.0, 0.9, 0.0])); return r


def shown(g, b):
    hq, hp = b["Hips"]; n = lambda x: g.nodes[g.idx[x]]["translation"]; r = {"hips": hp, "head": b["Head"][1]}
    r["neck"] = [(x + y) / 2 * 0.6 + z * 0.4 for x, y, z in zip(b["LeftArm"][1], b["RightArm"][1], b["Head"][1])]
    for s, S in (("L", "Left"), ("R", "Right")):
        r[s + "hip"] = add3(hp, qrot(hq, n(S + "UpLeg"))); kq, kp = b[S + "Leg"]; r[s + "knee"] = kp; r[s + "ankle"] = add3(kp, qrot(kq, n(S + "Foot")))
        r[s + "toe"] = add3(b[S + "Heel"][1], qrot(b[S + "Heel"][0], n(S + "ToeBase")))      # the toes hang from the heel
        r[s + "shoulder"], r[s + "elbow"], r[s + "hand"] = b[S + "Arm"][1], b[S + "ForeArm"][1], b[S + "Hand"][1]
    q, p = b["WeaponRight"]; r["grip"], r["tip"] = p, add3(p, qrot(q, [0.0, 0.9, 0.0])); return {k: list(v) for k, v in r.items()}


def follow(body, g, clip, frames, memo):
    """Which moment of the clip every recorded frame shows: forward only, free to hold or hurry where the game does."""
    dur = g.clip(clip)[2]; n = int(round(dur * 60)) + 1
    if clip not in memo:
        ch = g.clip(clip)[1]; memo[clip] = [body.read({k: P.world(g.idx[k]) for k in lp.SLOTS})["points"] for i in range(n) for P in [Pose(g, ch, dur * i / (n - 1))]]
    C = memo[clip]; keys = ("Head", "LeftHand", "RightHand", "LeftLeg", "RightLeg", "LeftFoot", "RightFoot", "Sword"); cost, back, last = None, [], None
    for t, b in frames:
        P = body.read(b)["points"]; here = [sum(min(0.4, norm(sub(P[k], c[k]))) for k in keys) for c in C]
        if cost is None: cost = [h + 0.03 * i for i, h in enumerate(here)]; last = t; continue
        step = (t - last) * 60; last = t; new, bk = [], []
        for i in range(n):
            c, j = min((cost[i - q] + 0.06 * abs(q - step), i - q) for q in range(0, min(i, 10) + 1)); new.append(c + here[i]); bk.append(j)
        cost = new; back.append(bk)
    j = min(range(n), key=lambda i: cost[i]); path = [j]
    for bk in reversed(back): j = bk[j]; path.append(j)
    path.reverse(); return [(t, dur * i / (n - 1)) for (t, _), i in zip(frames, path)]


def differ(a, b, limit):
    out = {}
    for i, (x, y) in enumerate(LIMBS):
        if x in a and y in a and x in b and y in b:
            d = math.degrees(math.acos(max(-1.0, min(1.0, dot(unit(sub(a[y], a[x])), unit(sub(b[y], b[x])))))))
            if d > limit: out[i] = round(d)
    return out


def main():
    run, glb, skel, mp, out = sys.argv[1:6]; g = Game(glb); cfg = json.load(open(mp, encoding="utf-8")); body = lp.Body(g)
    src = Source(skel, Pose(g, {}, 0.0).world(g.idx["Hips"])[1][1]); bones = lp.load_bones(os.path.join(run, "bones.log")); yaw, place = {}, collections.defaultdict(list)
    for l in open(os.path.join(run, "bones.log"), encoding="utf-8", errors="replace"):
        p = l.split(" | ")[0].split()
        if len(p) > 6:
            yaw.setdefault(p[1], {})[float(p[0])] = math.radians(float(p[6]))
            if abs(float(p[4])) > 0.01: place[p[1]].append((float(p[0]), float(p[4]), float(p[5])))
    log = os.path.join(run, "autotest.log")
    for l in open(log, encoding="utf-8", errors="replace"):      # runs without places in bones.log: the steps of the attacks have them
        m = re.search(r"LOG ([\d.]+) MOVE (\d+) \S+ phase \d at (\S+) (\S+)", l)
        if m and not (place[m[2]] and len(place[m[2]]) > 2000): place[m[2]].append((float(m[1]), float(m[3]), float(m[4])))
    for v in place.values(): v.sort()
    def at(w, t):
        v = place[w]; i = bisect.bisect([x[0] for x in v], t); a, b = v[max(0, i - 1)], v[min(len(v) - 1, i)]; u = 0.0 if b[0] <= a[0] else max(0.0, min(1.0, (t - a[0]) / (b[0] - a[0])))
        return [a[1] + (b[1] - a[1]) * u, 0.0, -(a[2] + (b[2] - a[2]) * u)]
    switched = [(m[2], float(m[1])) for m in re.finditer(r"LOG ([\d.]+) VARIANT (\d+)", open(log, encoding="utf-8", errors="replace").read())]
    memo, pace = {}, {}; plays = collections.defaultdict(list); every = lp.attacks(log)
    for who, name, s, e in every:
        if who not in bones or name not in CLIPS or e - s < 0.08: continue
        if any(w == who and s - 0.3 < t < e for w, t in switched): continue      # the test changed sets just then: the game blends two files
        clip = CLIPS[name]
        if name == "SingleMeleeAttackStrong02" and any(w == who and n == name and abs(b - s) < 0.05 and b - a > 0.6 for w, n, a, b in every): clip = "melee_heavy_02_sprint_to_attack"
        d = g.clip(clip)[2]; ts = [x[0] for x in bones[who]]; fr = [(t - s, x) for t, x in bones[who][bisect.bisect_left(ts, s):bisect.bisect_right(ts, e)]]
        if len(fr) < 5: continue
        way = follow(body, g, clip, fr, memo); f = (lambda s, way: lambda t: min(way, key=lambda x: abs(x[0] - (t - s)))[1])(s, way)
        runs = [(way[k + 6][1] - way[k][1]) / max(1e-3, way[k + 6][0] - way[k][0]) for k in range(0, len(way) - 6, 3)]; held = sum(way[k + 1][0] - way[k][0] for k in range(len(way) - 1) if way[k + 1][1] == way[k][1] and 0.05 < way[k][1] < d - 0.05)
        pace.setdefault(clip, []).append((sorted(runs)[len(runs) // 2] if runs else 1.0, held))
        plays[who].append((s, e, name, clip, f))
    # the one angle between the game's heading and the way a clip faces
    z = [0.0, 0.0]; flat = lambda P: math.atan2(P["Lhip"][0] - P["Rhip"][0], P["Lhip"][2] - P["Rhip"][2])
    for who, v in plays.items():
        for s, e, name, clip, f in v:
            for t, b in bones[who]:
                if s + 0.15 < t < e and t in yaw.get(who, {}): a = flat(shown(g, b)) - flat(ours(g, clip, f(t))) - yaw[who][t]; z[0] += math.sin(a); z[1] += math.cos(a)
    off = math.atan2(*z); t0, t1 = (float(x) for x in sys.argv[6:8]) if len(sys.argv) > 7 else (min(b[0][0] for b in bones.values()), max(b[-1][0] for b in bones.values()))
    frames, bugs = [], {}
    for k in range(int((t1 - t0) * FPS)):
        t = t0 + k / FPS; F = {"t": round(t, 3), "who": []}
        for who, v in bones.items():
            i = bisect.bisect([x[0] for x in v], t)
            if not 0 < i < len(v) or abs(v[i][0] - t) > 0.1: continue
            tt, b = v[i]; pl = at(who, tt); put = lambda P: {n: [round(x, 3) for x in add3(p, pl)] for n, p in P.items()}; A = shown(g, b); one = {"id": who, "game": put(A), "name": ""}
            now = next(((s, n, c, f) for s, e, n, c, f in plays[who] if s <= tt <= e), None)
            if now:
                s, n, c, f = now; u = f(tt); h = yaw[who].get(tt, 0.0) + off; q = [0.0, math.sin(h / 2), 0.0, math.cos(h / 2)]; rot = lambda P: {x: qrot(q, p) for x, p in P.items()}
                B = rot(ours(g, c, u)); C = rot(src.points(cfg["clips"][c], u / max(1e-6, g.clip(c)[2]))) if c in cfg["clips"] and u > sum(cfg.get("start", {}).get(c, [0.0])) else None; one.update(name=c, file=put(B)); bad = differ(A, B, 20.0)
                one["bad_game"] = sorted(bad)
                if C: one["sky"] = put(C); wrong = differ(B, C, 30.0); one["bad_file"] = sorted(wrong)
                for kind, D in (("game differs from the file", bad if tt - s > EASE else {}), ("file differs from Skyrim", wrong if C else {})):
                    for j, d in D.items(): x = bugs.setdefault((kind, c, "%s to %s" % LIMBS[j]), [0, 0, 0.0]); x[0] += 1; x[1], x[2] = max((x[1], x[2]), (d, round(u, 2)))
            F["who"].append(one)
        frames.append(F)
    json.dump({"fps": FPS, "limbs": LIMBS, "frames": frames}, open(out, "w")); print("%d frames, heading offset %.0f deg" % (len(frames), math.degrees(off)))
    print("pace: times as fast as filed, longest the game held a pose (s)")
    for c, v in sorted(pace.items()):
        a, h = sorted(x[0] for x in v)[len(v) // 2], max(x[1] for x in v)
        if not 0.85 < a < 1.2 or h > 0.15: print("  %-34s x%.1f, held %.2f" % (c, a, h))
    for kind in ("game differs from the file", "file differs from Skyrim"):
        print(kind + " (frames, most, at which moment of the clip):")
        for (k, c, l), v in sorted(bugs.items(), key=lambda x: -x[1][0]):
            if k == kind and v[0] >= 3: print("  %-34s %-18s %4d frames, up to %3d deg at %.2f s" % (c, l, *v))


if __name__ == "__main__":
    main()
