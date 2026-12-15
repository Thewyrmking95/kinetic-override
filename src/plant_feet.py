"""Keep the standing foot on its spot in converted NPC clips.
usage: plant_feet.py in.anims.glb out.anims.glb map.json [game.anims.glb]
map.json may name the clip that follows ("next": {clip: clip}, else the idle): the body then ends over its
root exactly as the next clip starts, so nothing hops at the change. With the game's own set given, a pack
idle that is a single still pose gets the sway of the game's idle.

Skyrim attacks carry the body forward inside the clip, and the game adds the clip's own root motion
(reference_joint) on top. Left as they are, the feet skate and the body jumps back when the next clip
starts. Their toes also point into the floor, see Sole. Here the forward motion is worked out from whichever foot stands, written as the clip's root
motion, and taken out of the hips, as in the game's own clips. What is left of the sliding is removed
by moving the leg (knee stays a hinge, see fp_retarget.solve_arm for the idea).
In the glb a point's place on the ground is its model place MINUS reference_joint (measured on the
game's own clips: their standing feet then hold still)."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, add3, carry, dot, mul3, norm, qconj, qmul, qnorm, qrot, save, sub, unit

FPS = 60
PULL = 0.08          # how strongly the clip's own movement is kept
KNEE = [0.0, 1.0, 0.0]


def smooth(v, passes):
    for _ in range(passes):
        v = [v[0]] + [(v[i - 1] + 2 * v[i] + v[i + 1]) / 4 for i in range(1, len(v) - 1)] + [v[-1]]
    return v


def rot_to(a, b):
    """Shortest turn from direction a to direction b."""
    c = cross3(a, b); k = 1.0 + dot(a, b)
    return qnorm([c[0], c[1], c[2], k]) if k > 1e-6 else [0.0, 1.0, 0.0, 0.0]


def cross3(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def move_foot(p, g, S, target):
    """Bend knee and hip so that the ankle reaches target; foot keeps its direction in the world."""
    u, k, f = (g.idx[S + x] for x in ("UpLeg", "Leg", "Foot"))
    qu, H = p.world(u); qk, K = p.world(k); qf, F = p.world(f)
    l1, l2 = norm(sub(K, H)), norm(sub(F, K))
    d = sub(target, H); dl = min(norm(d), 0.998 * (l1 + l2)); dl = max(dl, abs(l1 - l2) + 0.01)
    # knee: turn about its own hinge until hip and ankle are dl apart
    ax = qrot(qk, KNEE)
    def span(th):
        q = [ax[0] * math.sin(th / 2), ax[1] * math.sin(th / 2), ax[2] * math.sin(th / 2), math.cos(th / 2)]
        return norm(sub(add3(K, qrot(q, sub(F, K))), H)), q
    best = min((i * 0.5 for i in range(-120, 121)), key=lambda a: abs(span(math.radians(a))[0] - dl) + 1e-4 * abs(a))
    step = 0.25
    while step > 0.01:
        best = min((best - step, best, best + step), key=lambda a: abs(span(math.radians(a))[0] - dl)); step /= 2
    q = span(math.radians(best))[1]
    F2 = add3(K, qrot(q, sub(F, K))); qk2 = qmul(q, qk)
    t = rot_to(unit(sub(F2, H)), unit(d))           # then the whole leg swings onto the target
    qu2, qk3 = qmul(t, qu), qmul(t, qk2)
    lu = p.local_of(u, qu2, H)[0]
    lk = qmul(qconj(qu2), qk3); lf = qmul(qconj(qk3), qf)
    return {u: lu, k: lk, f: lf}


UP = [0.0, 1.0, 0.0]


class Sole:
    """Where the sole is, seen from the foot bone: level and on the floor in the rest pose. Skyrim's foot
    bone rests at another angle than this game's, so converted feet point their toes into the floor by the
    same amount all the time; the turn that levels them in the pack's idle is given to every clip."""
    def __init__(self, g, idle):
        rest = Pose(g, {}, 0.0); self.g = g; self.up = {}; self.pts = {}; self.fix = {}; self.toe = {}
        for S in ("Left", "Right"):
            q, f = rest.world(g.idx[S + "Foot"]); t = rest.world(g.idx[S + "ToeBase"])[1]; h = rest.world(g.idx[S + "Heel"])[1]
            fw = unit([t[0] - h[0], 0.0, t[2] - h[2]])
            tip = [t[0] + 0.07 * fw[0], 0.0, t[2] + 0.07 * fw[2]]
            self.up[S] = qrot(qconj(q), UP)
            self.pts[S] = [qrot(qconj(q), sub(x, f)) for x in ([h[0], 0.0, h[2]], [t[0], 0.0, t[2]], tip)]
            self.fix[S] = [0.0, 0.0, 0.0, 1.0]
            self.toe[S] = [0.0, 0.0, 0.0, 1.0]
        if idle:
            p = Pose(g, g.clip(idle)[1], 0.0)
            for S in self.up:
                q = p.world(g.idx[S + "Foot"])[0]; u = qrot(q, self.up[S])
                self.fix[S] = qmul(qconj(q), qmul(rot_to(u, UP), q))
                t = g.idx[S + "ToeBase"]        # the toes likewise: straight in the idle
                self.toe[S] = qmul(qconj(p.local(t)[0]), rest.local(t)[0])
                print("%s foot: %.0f deg off level in the idle, taken out of every clip" % (S, math.degrees(math.acos(min(1.0, u[1])))))

    def turn(self, p, S, level=0.0):
        """World rotation of the foot, corrected; level 0..1 also lays a nearly flat foot flat."""
        q = qmul(p.world(self.g.idx[S + "Foot"])[0], self.fix[S])
        if level > 0:
            u = qrot(q, self.up[S]); off = math.degrees(math.acos(max(-1.0, min(1.0, u[1]))))
            k = level * max(0.0, min(1.0, (35.0 - off) / 15.0))
            r = rot_to(u, UP); h = math.acos(max(-1.0, min(1.0, r[3]))) * k; l = norm(r[:3])
            if l > 1e-6:
                q = qmul([r[0] / l * math.sin(h), r[1] / l * math.sin(h), r[2] / l * math.sin(h), math.cos(h)], q)
        return q

    def lowest(self, S, q, ankle):
        return min(add3(ankle, qrot(q, x))[1] for x in self.pts[S])


def foot_track(way, low, dt, far=0.11, step=0.11, lift=0.045):
    """(x, z, height, how firmly it stands 0..1) per frame for one foot. way = where the converted foot
    would be on the ground, low = it is down there."""
    n = len(way); m = max(3, int(round(step / dt))); out = [None] * n
    i = 0; spot = None
    def mean(a, b):
        a, b = max(0, a), min(n, max(a + 1, b))
        return [sum(way[k][j] for k in range(a, b)) / (b - a) for j in (0, 1)]
    while i < n:
        if not low[i]:
            out[i] = (way[i][0], way[i][1], 0.0, 0.0); spot = None; i += 1; continue
        if spot is None:
            spot = way[0] if i == 0 else mean(i, i + m)
        last = i == n - 1 - m and low[-1] and math.hypot(way[-1][0] - spot[0], way[-1][1] - spot[1]) > 0.02
        if last or math.hypot(way[i][0] - spot[0], way[i][1] - spot[1]) > far:     # last: where the next clip has it
            e = min(n - 1, i + m); new = mean(e, e + m) if e < n - 1 - m else way[-1] if low[-1] else way[e]; big = math.hypot(new[0] - spot[0], new[1] - spot[1])
            for k in range(i, e + 1):
                u = (k - i + 1) / (e - i + (1 if e == n - 1 else 2)); q = u * u * (3 - 2 * u)
                out[k] = (spot[0] + (new[0] - spot[0]) * q, spot[1] + (new[1] - spot[1]) * q,
                          min(lift, 0.35 * big) * math.sin(math.pi * u), 1.0 - math.sin(math.pi * u))
            spot = new; i = e + 1; continue
        out[i] = (spot[0], spot[1], 0.0, 1.0); i += 1
    # ease in and out of the free stretches, so a foot lands and leaves without a jerk
    j = 5
    for k in range(n):
        if not low[k]:
            near = min([abs(k - q) for q in range(max(0, k - j), min(n, k + j + 1)) if low[q]] or [99])
            if near <= j:
                q0 = min((q for q in range(max(0, k - j), min(n, k + j + 1)) if low[q]), key=lambda q: abs(k - q))
                f = 1 - near / (j + 1.0); f = f * f * (3 - 2 * f)
                dx, dz = out[q0][0] - way[q0][0], out[q0][1] - way[q0][1]
                out[k] = (way[k][0] + dx * f, way[k][1] + dz * f, 0.0, out[q0][3] * f)
    return out


def calm(keys, limit=32.0):
    """Spread out a bone's flips: where it turns faster than limit degrees per key, average with the neighbours."""
    keys = [list(k) for k in keys]
    for _ in range(40):
        hot = set()
        for i in range(1, len(keys)):
            a = 2 * math.degrees(math.acos(min(1.0, abs(sum(x * y for x, y in zip(keys[i], keys[i - 1]))))))
            if a > limit:
                hot |= {i - 2, i - 1, i, i + 1}
        hot = [i for i in hot if 0 < i < len(keys) - 1]
        if not hot:
            break
        old = [list(k) for k in keys]
        for i in hot:
            q = [0.0] * 4
            for k, wgt in ((i - 1, 1.0), (i, 2.0), (i + 1, 1.0)):
                sg = 1.0 if sum(x * y for x, y in zip(old[k], old[i])) >= 0 else -1.0
                q = [q[c] + sg * wgt * old[k][c] for c in range(4)]
            keys[i] = qnorm(q)
    return [tuple(k) for k in keys]


def breathe(g, clip, game, share=0.7):
    """Life for a pack idle that is one still pose: the sway of the game's own idle around its mean pose,
    on spine, neck, head and arms. The game's idle loops, so this does too."""
    a, ch, dur = g.clip(clip); _, gch, gdur = game.clip(clip)
    n = max(3, int(round(dur * 30)) + 1); rows = {}
    for b in ("Spine", "Spine1", "Spine2", "Spine3", "Neck", "Neck1", "Head", "LeftShoulder", "RightShoulder",
              "LeftArm", "RightArm", "LeftForeArm", "RightForeArm"):
        seq = [Pose(game, gch, gdur * i / (n - 1)).local(game.idx[b])[0] for i in range(n)]
        mean = [0.0] * 4
        for q in seq:
            sg = 1.0 if sum(x * y for x, y in zip(q, seq[0])) >= 0 else -1.0
            mean = [m + sg * x for m, x in zip(mean, q)]
        mean = qnorm(mean); own = Pose(g, ch, 0.0).local(g.idx[b])[0]; keys = []
        for q in seq:
            d = qmul(qconj(mean), q)
            if d[3] < 0: d = [-x for x in d]
            d = qnorm([x * share for x in d[:3]] + [d[3]])
            keys.append(tuple(qnorm(qmul(own, d))))
        rows[(g.idx[b], "rotation")] = keys
    put(g, a, rows, dur, n)


def put(g, a, rows, dur, n):
    for keys in (v for k, v in rows.items() if k[1] == "rotation"):     # no sign flips between neighbours
        for i in range(1, len(keys)):
            if sum(x * y for x, y in zip(keys[i], keys[i - 1])) < 0:
                keys[i] = tuple(-x for x in keys[i])
    t_acc = g.add("f", [[dur * i / (n - 1)] for i in range(n)], "SCALAR")
    for (node, path), keys in rows.items():
        out = g.add("4f" if path == "rotation" else "3f", keys, "VEC4" if path == "rotation" else "VEC3")
        a["samplers"].append({"input": t_acc, "output": out, "interpolation": "LINEAR"})
        si = len(a["samplers"]) - 1
        for c in a["channels"]:
            if c["target"].get("node") == node and c["target"].get("path") == path:
                c["sampler"] = si; break
        else:
            a["channels"].append({"sampler": si, "target": {"node": node, "path": path}})


def plant(g, clip, sole, travel=True, end_at=None):
    a, ch, dur = g.clip(clip)
    n = max(3, int(round(dur * FPS)) + 1); dt = dur / (n - 1)
    hips, ref = g.idx["Hips"], g.idx["reference_joint"]
    poses = [Pose(g, ch, dt * i) for i in range(n)]
    for p in poses:
        for S in ("Left", "Right"):
            p.set_world(g.idx[S + "Foot"], sole.turn(p, S), p.world(g.idx[S + "Foot"])[1])
    under = {S: [sole.lowest(S, *p.world(g.idx[S + "Foot"])) for p in poses] for S in ("Left", "Right")}
    toe = {S: [p.world(g.idx[S + "ToeBase"])[1] for p in poses] for S in ("Left", "Right")}
    ank = {S: [p.world(g.idx[S + "Foot"])[1] for p in poses] for S in toe}
    # how firmly each foot stands: low, and not the higher one of the two
    w = {S: [] for S in toe}
    for i in range(n):
        h = {S: max(0.0, under[S][i]) for S in toe}
        for S in toe:
            o = h["Right" if S == "Left" else "Left"]
            w[S].append(math.exp(-(h[S] / 0.035) ** 2) * (1.0 if h[S] <= o + 0.005 else math.exp(-((h[S] - o) / 0.025) ** 2)) + 1e-6)
    # Speed of the ground under the body. In every frame either the left foot holds still, or the right
    # one, or the clip's own movement is right as it is; the cheapest path through the whole clip
    # decides. Cost: sliding of the feet that stand, leaving the clip's own movement, and jerks.
    vs = {S: [[0.0, 0.0]] + [[(toe[S][i][j] + ank[S][i][j] - toe[S][i - 1][j] - ank[S][i - 1][j]) / 2 / dt for j in (0, 2)]
                             for i in range(1, n)] for S in toe}
    vs = {S: list(zip(smooth([x[0] for x in vs[S]], 2), smooth([x[1] for x in vs[S]], 2))) for S in toe}
    def options(i):
        return [(-vs["Left"][i][0], -vs["Left"][i][1]), (-vs["Right"][i][0], -vs["Right"][i][1]), (0.0, 0.0)]
    def cost_at(i, v):
        ww = {S: (w[S][i] + w[S][i - 1]) / 2 for S in toe}
        slip = sum(ww[S] * min(6.0, math.hypot(vs[S][i][0] + v[0], vs[S][i][1] + v[1])) for S in toe)
        return (slip + PULL * math.hypot(*v) + 2.0 * max(0.0, math.hypot(*v) - 4.0)) * dt
    opts = [options(i) for i in range(n)]
    cost = [cost_at(1, v) for v in opts[1]]; back = []
    for i in range(2, n):
        new, bk = [], []
        for v in opts[i]:
            t = [cost[j] + 0.03 * math.hypot(v[0] - q[0], v[1] - q[1]) for j, q in enumerate(opts[i - 1])]
            j = min(range(3), key=lambda x: t[x]); new.append(t[j] + cost_at(i, v)); bk.append(j)
        cost = new; back.append(bk)
    path = [min(range(3), key=lambda x: cost[x])]
    for bk in reversed(back):
        path.append(bk[path[-1]])
    path.reverse()
    D = [[0.0, 0.0]]
    for i in range(1, n):
        v = opts[i][path[i - 1]]
        D.append([D[-1][0] + v[0] * dt, D[-1][1] + v[1] * dt])
    D = list(zip(smooth([x[0] for x in D], 3), smooth([x[1] for x in D], 3)))
    # the body's way over the ground goes into the root, the quick sway around it stays in the hips
    hp = [p.world(hips)[1] for p in poses]
    if not travel:
        D = [(0.0, 0.0)] * n
    way = [[hp[i][0] + D[i][0] - hp[0][0], hp[i][2] + D[i][1] - hp[0][2]] for i in range(n)]
    R = list(zip(smooth([x[0] for x in way], 12), smooth([x[1] for x in way], 12)))
    if end_at:      # the body must stand over its root at the end as it does when the next clip starts
        e = [way[-1][j] - R[-1][j] + (hp[0][0], hp[0][2])[j] - end_at[j] for j in (0, 1)]
        u = [i / (n - 1) for i in range(n)]
        R = [(r[0] + e[0] * x * x * (3 - 2 * x), r[1] + e[1] * x * x * (3 - 2 * x)) for r, x in zip(R, u)]
    rows = {}
    # Every foot either stands on one spot or is on its way to the next. A standing foot whose spot has
    # drifted out from under the leg takes a quick step instead of sliding along.
    track = {S: foot_track([(ank[S][k][0] + D[k][0], ank[S][k][2] + D[k][1]) for k in range(n)],
                           [w[S][k] > 0.35 and under[S][k] < 0.045 for k in range(n)], dt) for S in toe}
    # both feet under the floor: the whole body comes up; the rest is done by the legs one by one
    rise = smooth([max(0.0, -max(under[S][i] for S in toe)) for i in range(n)], 4)
    for i, p in enumerate(poses):
        shift = [D[i][0] - R[i][0], rise[i], D[i][1] - R[i][1]]
        hq, hw = p.world(hips)
        p.set_world(hips, hq, add3(hw, shift))
        rows.setdefault((hips, "translation"), []).append(tuple(p.local_of(hips, hq, add3(hw, shift))[1]))
        old = first_ref(ch, ref)
        rows.setdefault((ref, "translation"), []).append((old[0] - R[i][0], old[1], old[2] - R[i][1]))
        for S in toe:
            F = p.world(g.idx[S + "Foot"])[1]
            x, z, up, firm = track[S][i]
            t = [x - R[i][0], F[1], z - R[i][1]]
            fq = sole.turn(p, S, firm)
            under_ = sole.lowest(S, fq, t)
            if under_ < up:                 # never below the floor, and over it while stepping
                t[1] += up - under_
            else:                           # a standing foot rests on the floor, it does not hover
                t[1] -= min(under_ - up, 0.05) * firm
            p.set_world(g.idx[S + "Foot"], fq, F)
            legs = move_foot(p, g, S, t)
            ti = g.idx[S + "ToeBase"]
            rows.setdefault((ti, "rotation"), []).append(tuple(qnorm(qmul(p.local(ti)[0], sole.toe[S]))))
            for b in ("UpLeg", "Leg", "Foot"):
                ni = g.idx[S + b]
                rows.setdefault((ni, "rotation"), []).append(tuple(qnorm(legs.get(ni) or p.local(ni)[0])))
    for S in toe:
        for b in ("UpLeg", "Leg", "Foot"):
            ni = g.idx[S + b]; rows[(ni, "rotation")] = calm(rows[(ni, "rotation")])
    put(g, a, rows, dur, n)
    return math.hypot(*R[-1]), -R[-1][1]


def first_ref(ch, ref):
    return list(ch[(ref, "translation")][1][0]) if (ref, "translation") in ch else [0.0, 0.0, 0.0]


def main():
    src, dst, mp = sys.argv[1:4]
    cfg = json.load(open(mp, encoding="utf-8")); clips, nxt = cfg["clips"], cfg.get("next", {})
    g = Game(src); idle = "idle_combat"
    sole = Sole(g, idle)
    start = {}
    for clip in clips:
        h = Pose(g, g.clip(clip)[1], 0.0).world(g.idx["Hips"])[1]; start[clip] = (h[0], h[2])
    for clip in clips:
        far, fwd = plant(g, clip, sole, travel=clip != idle, end_at=None if clip == idle else start[nxt.get(clip, idle)])
        print("%s: root moves %.2f m, forward %.2f m" % (clip, far, fwd))
    if len(sys.argv) > 4 and idle in clips:
        breathe(g, idle, Game(sys.argv[4]))
    save(g, dst)


if __name__ == "__main__":
    main()
