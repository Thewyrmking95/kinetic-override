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

    def turn(self, p, S, level=0.0, fixed=False):
        """World rotation of the foot, corrected (fixed: the pose has the correction already); level 0..1 also
        lays a nearly flat foot flat."""
        q = p.world(self.g.idx[S + "Foot"])[0]
        if not fixed: q = qmul(q, self.fix[S])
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


def turn_deg(a, b):
    return 2 * math.degrees(math.acos(min(1.0, abs(sum(x * y for x, y in zip(a, b))))))


def roll_of(d, along):
    """Degrees a rotation (seen from the rest pose) turns a bone about its own length, -180..180."""
    r = math.degrees(2 * math.atan2(dot(d[:3], along), d[3]))
    return (r + 180.0) % 360.0 - 180.0


class Ankle:
    """How a foot is turned against its shin, from the rest pose: yaw (toes out +, in -, about the shin),
    pitch (toes up +) and tilt. A real ankle hardly yaws, hip and knee do that; Skyrim clips yaw it up to
    77 deg, the game's own katana clips stay within about 25 nearly all the time. RANGE is their usual range."""
    RANGE = ((-24.0, 22.0), (-27.0, 37.0), (-30.0, 13.0))

    def __init__(self, g, S):
        rest = Pose(g, {}, 0.0); qk, K = rest.world(g.idx[S + "Leg"]); qf, F = rest.world(g.idx[S + "Foot"]); T = rest.world(g.idx[S + "ToeBase"])[1]
        inv = qconj(qk); self.down = unit(qrot(inv, sub(F, K))); t = qrot(inv, [T[0] - F[0], 0.0, T[2] - F[2]]); k = dot(t, self.down)
        self.toe = unit([t[i] - k * self.down[i] for i in range(3)]); self.side = cross3(self.down, self.toe)
        self.rest = qmul(inv, qf); self.m = 1.0 if S == "Left" else -1.0

    def angles(self, local):
        d = qmul(local, qconj(self.rest)); d = d if d[3] >= 0 else [-x for x in d]
        c = dot(d[:3], self.down); l = math.hypot(c, d[3]) or 1.0; tw = [self.down[i] * c / l for i in range(3)] + [d[3] / l]
        sw = qmul(d, qconj(tw)); sw = sw if sw[3] >= 0 else [-x for x in sw]
        a = 2 * math.degrees(math.acos(min(1.0, sw[3]))); n = norm(sw[:3]) or 1.0
        return (2 * math.degrees(math.atan2(c, d[3])) * self.m, a * dot(sw[:3], self.side) / n, a * dot(sw[:3], self.toe) / n * self.m)

    def build(self, yaw, pitch, tilt):
        v = [self.side[i] * pitch + self.toe[i] * tilt * self.m for i in range(3)]; a = math.radians(norm(v)) / 2; u = unit(v) if a > 1e-6 else [1.0, 0.0, 0.0]
        y = math.radians(yaw * self.m) / 2
        return qmul(qmul([x * math.sin(a) for x in u] + [math.cos(a)], [x * math.sin(y) for x in self.down] + [math.cos(y)]), self.rest)

    def eased(self, local):
        """The same turn, brought back into the usual range (a tenth of what is over stays, so nothing stops dead)."""
        y, p, t = [lo + 0.1 * (x - lo) if x < lo else hi + 0.1 * (x - hi) if x > hi else x for x, (lo, hi) in zip(self.angles(local), self.RANGE)]
        return self.build(0.35 * y, p, 0.6 * t)      # nothing holds a foot in the air sideways: it points where the shin does


class Hip:
    """Where a thigh points, seen from the pelvis: out to the side and forward (+) or back (-), in degrees.
    Skyrim kicks carry it up to 81 deg out; the game's own katana clips nearly always stay under 50, and 39 back."""
    OUT, BACK, FRONT = 46.0, -36.0, 124.0

    def __init__(self, g, S):
        rest = Pose(g, {}, 0.0); inv = qconj(rest.world(g.idx["Hips"])[0]); self.up = qrot(inv, UP); self.fw = qrot(inv, [0.0, 0.0, -1.0])
        w = sub(rest.world(g.idx[S + "UpLeg"])[1], rest.world(g.idx[("Left" if S == "Right" else "Right") + "UpLeg"])[1])
        self.side = unit(qrot(inv, [w[0], 0.0, w[2]])); self.bone = unit(g.nodes[g.idx[S + "Leg"]]["translation"])

    def angles(self, thigh):
        d = unit(qrot(thigh, self.bone))
        return math.degrees(math.asin(max(-1.0, min(1.0, dot(d, self.side))))), math.degrees(math.atan2(dot(d, self.fw), -dot(d, self.up)))

    def point(self, out, fwd):
        o, f = math.radians(out), math.radians(fwd); c = math.cos(o)
        return [self.side[j] * math.sin(o) + c * (self.fw[j] * math.sin(f) - self.up[j] * math.cos(f)) for j in range(3)]

    def ease(self, thighs, free):
        """Bring a leg in the air into that range, in place. Key by key, so clips that meet still meet; a leg held
        high out to the side comes down, as nobody can lift it sideways above the hip."""
        a = [self.angles(q) for q in thighs]; new = []
        if max(x[0] * f for x, f in zip(a, free)) <= self.OUT: return
        for o, f in a:
            u = max(0.0, min(1.0, (o - 30.0) / 30.0)); u = u * u * (3 - 2 * u); top = self.FRONT + (45.0 - self.FRONT) * u
            o2 = o if o < self.OUT else self.OUT + 0.1 * (o - self.OUT)
            f2 = self.BACK + 0.2 * (f - self.BACK) if f < self.BACK else top + 0.1 * (f - top) if f > top else f
            new.append(self.point(o2, f2))
        turn = []
        for q, y, f in zip(thighs, new, free):
            t = rot_to(unit(qrot(q, self.bone)), unit(y)); t = t if t[3] >= 0 else [-x for x in t]; turn.append([x * f for x in t[:3]])
        cols = [smooth([t[j] for t in turn], 2) for j in range(3)]
        for i, q in enumerate(thighs):
            v = [cols[j][i] for j in range(3)]; thighs[i] = qnorm(qmul(v + [math.sqrt(max(0.0, 1.0 - dot(v, v)))], q))


def unwring(g, S, thigh, shin, foot, firm, loose, up, end=None, easy=40.0, most=58.0):
    """Keep the thigh from being wrung. Skyrim rolls a thigh half round in a kick and hides it with twist bones;
    here the skin follows the one thigh bone (the game's own katana clips stay within about 65 deg), so the leg
    looked like a noodle. The whole leg is turned about the line from hip to ankle: the ankle keeps its place
    and the knee its bend. The cheapest path through the clip keeps the roll small, the knee near where it was
    and the turning even. thigh, shin, foot: local rotations per key; a standing foot keeps its direction, and
    the leg above it turns so that the ankle is not wrung either. What is left there the foot pivots on the floor
    (up: the world's up seen from the hips); a foot in the air is brought into the ankle's range. See Ankle.
    end: the turn the following clip starts with, so the leg does not jump where a kick is cut in two."""
    ankle = Ankle(g, S); lo, hi = ankle.RANGE[0]; hip = Hip(g, S)
    n = len(thigh); u, k, f = (g.idx[S + x] for x in ("UpLeg", "Leg", "Foot"))
    o1, o2 = g.nodes[k]["translation"], g.nodes[f]["translation"]; along = unit(o1)
    rest = qconj(g.nodes[u].get("rotation", [0.0, 0.0, 0.0, 1.0])); STEP = 5; N = 360 // STEP
    def spin(w, deg):
        a = math.radians(deg) / 2; return [w[0] * math.sin(a), w[1] * math.sin(a), w[2] * math.sin(a), math.cos(a)]
    lines = [unit(qrot(thigh[i], add3(o1, qrot(shin[i], o2)))) for i in range(n)]
    angle = [(j * STEP + 180) % 360 - 180 for j in range(N)]; reach = 8; cost, back = None, []
    for i in range(n):
        bent = 1.0 - abs(dot(unit(qrot(thigh[i], o1)), lines[i])) ** 2       # how far the knee stands off that line
        here = []; whole = qmul(qmul(thigh[i], shin[i]), foot[i])
        for a in angle:
            turned = qmul(spin(lines[i], a), thigh[i]); roll = abs(roll_of(qmul(rest, turned), along))
            yaw = ankle.angles(qmul(qconj(qmul(turned, shin[i])), whole))[0] if firm[i] > 0.05 else 0.0
            o, f = hip.angles(turned) if firm[i] < 0.95 else (0.0, 0.0)
            here.append((1.0 - firm[i]) * ((max(0.0, o - hip.OUT - 2.0) / 5.0) ** 2 + (max(0.0, hip.BACK - 4.0 - f) / 8.0) ** 2 * (abs(f) < 90.0)) + firm[i] * (max(0.0, yaw - hi + 4.0, lo + 4.0 - yaw) / 8.0) ** 2 + (max(0.0, roll - easy) / 8.0) ** 2 + 6.0 * (max(0.0, roll - most) / 8.0) ** 2
                        + (0.02 + 0.5 * bent + 0.10 * firm[i]) * (a / 10.0) ** 2)
        if cost is None: cost = here; continue
        new, bk = [], []
        for j in range(N):
            c, m = min((cost[(j + q) % N] + 0.12 * q * q, (j + q) % N) for q in range(-reach, reach + 1))
            new.append(c + here[j]); bk.append(m)
        cost = new; back.append(bk)
    if end is not None:
        cost = [c + 5.0 * abs((angle[j] - end + 180) % 360 - 180) for j, c in enumerate(cost)]
    j = min(range(N), key=lambda x: cost[x]); path = [j]
    for bk in reversed(back):
        j = bk[j]; path.append(j)
    turn = [float(angle[j]) for j in reversed(path)]
    for i in range(1, n):                       # no jump of a full turn, then the 5 degree steps smoothed away
        while turn[i] - turn[i - 1] > 180: turn[i] -= 360
        while turn[i] - turn[i - 1] < -180: turn[i] += 360
    turn = smooth(turn, 2)
    kept = []; pivot = []
    for i in range(n):
        whole = qmul(qmul(thigh[i], shin[i]), foot[i]); thigh[i] = qnorm(qmul(spin(lines[i], turn[i]), thigh[i]))
        inv = qconj(qmul(thigh[i], shin[i])); kept.append((inv, whole))      # whole: the direction the foot had
        def over(a):
            y = ankle.angles(qmul(inv, qmul(spin(up[i], a), whole)))[0]; return max(0.0, y - hi, lo - y)
        pivot.append(min(range(-60, 61, 2), key=lambda a: over(a) + 0.02 * abs(a)) if firm[i] > 0.05 else None)
    known = [i for i in range(n) if pivot[i] is not None]
    for i in range(n):                          # in the air: on the way from one standing turn to the next
        if pivot[i] is None: pivot[i] = pivot[min(known, key=lambda k: abs(k - i))] if known else 0.0
    pivot = smooth([float(x) for x in pivot], 8)
    for i in range(n):
        stand = qmul(kept[i][0], qmul(spin(up[i], pivot[i]), kept[i][1])); air = ankle.eased(foot[i])
        if sum(a * b for a, b in zip(stand, air)) < 0: air = [-x for x in air]
        f = qnorm([x + (y - x) * firm[i] for x, y in zip(air, stand)]); e = ankle.eased(f)     # lifting off: no tipping over
        if sum(a * b for a, b in zip(f, e)) < 0: e = [-x for x in e]
        foot[i] = qnorm([x + (y - x) * loose[i] for x, y in zip(f, e)])
    return pivot, turn[0]


def calm(keys, source, limit=32.0):
    """Spread out a bone's flips: where it turns faster than limit degrees per key, average with the neighbours.
    A turn that is as fast in the clip itself (source) is no flip: a high kick, smoothed bone by bone, threw the
    leg 36 cm too high."""
    keys = [list(k) for k in keys]
    top = [limit] + [max([limit] + [1.3 * turn_deg(source[j], source[j - 1]) for j in range(max(1, i - 1), min(len(keys), i + 2))])
                     for i in range(1, len(keys))]
    for _ in range(40):
        hot = set()
        for i in range(1, len(keys)):
            if turn_deg(keys[i], keys[i - 1]) > top[i]:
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


def pack_motion(spec, dur, share):
    """Forward way (m) the pack itself wants at a time of the converted clip. MCO packs lock the character's
    steering during an attack and move him by "animmotion x y z" markers (Skyrim units) instead."""
    import hkx_notes, hkx_spline
    spec, then, ease = hkx_spline.split_ease(spec)
    if then and ease is None:
        return lambda t: 0.0
    whole = then is not None; spec = spec.split("~")[-1]; spec, _, hold = spec.partition("@"); path, _, rng = spec.partition("#"); hold = float(hold or 0.0)
    keys = [(t, float(x.split()[2])) for t, x in hkx_notes.notes(path) if x.startswith("animmotion")]
    t0, t1 = (float(x) for x in rng.split("-")) if rng else (0.0, hkx_spline.decode(path)["duration"])
    if not keys:
        return lambda t: 0.0
    def at(t):
        if t <= keys[0][0]: return keys[0][1]
        for (a, u), (b, v) in zip(keys, keys[1:]):
            if t <= b: return u + (v - u) * (t - a) / max(b - a, 1e-6)
        return keys[-1][1]
    k = (1.0 + (ease / (t1 - t0 + hold) if ease else 1.0) if whole else 1.0) * (t1 - t0 + hold) / dur
    return lambda t: (at(min(t1, max(t0, t0 + t * k - hold))) - at(t0)) * 0.0143 * share


def own_motion(g, clip):
    """The game clip's own way forward ("keep_motion" in the map), for attacks that run at their target."""
    ref = g.idx["reference_joint"]; ch = g.clip(clip)[1]; z0 = Pose(g, ch, 0.0).local(ref)[1][2]
    return lambda t: Pose(g, ch, t).local(ref)[1][2] - z0


def plant(g, clip, sole, travel=True, end_at=None, motion=None, carry_in=0.0, after=None):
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
    elif motion:        # the pack's own way instead of the one read off the feet; forward is -z here
        D = list(zip([0.0] * n, smooth([-motion(dt * i) for i in range(n)], 3)))
    way = [[hp[i][0] + D[i][0] - hp[0][0], hp[i][2] + D[i][1] - hp[0][2]] for i in range(n)]
    R = list(zip(smooth([x[0] for x in way], 12), smooth([x[1] for x in way], 12)))
    if end_at:      # the body must stand over its root at the end as it does when the next clip starts
        e = [way[-1][j] - R[-1][j] + (hp[0][0], hp[0][2])[j] - end_at[j] for j in (0, 1)]
        u = [i / (n - 1) for i in range(n)]
        R = [(r[0] + e[0] * x * x * (3 - 2 * x), r[1] + e[1] * x * x * (3 - 2 * x)) for r, x in zip(R, u)]
    rows = {}
    legs_ = [g.idx[S + b] for S in toe for b in ("UpLeg", "Leg", "Foot")]
    own = {ni: [list(p.local(ni)[0]) for p in poses] for ni in legs_}      # the legs as the clip has them
    # Every foot either stands on one spot or is on its way to the next. A standing foot whose spot has
    # drifted out from under the leg takes a quick step instead of sliding along.
    # carry_in: metres the game still moves the character in the wind-up of an attack begun at a run. The clip
    # does not add to it (it is not in the root motion); the feet step along with it.
    ph = {e.get("eventName"): e for e in (a.get("extras") or {}).get("animEvents") or [] if isinstance(e, dict) and e.get("type") == "Phase"}
    up = max(1e-3, (ph["startup"]["durationInFrames"] if "startup" in ph else 0) / 30.0)
    C = [-carry_in * min(1.0, dt * i / up) for i in range(n)]
    track = {S: foot_track([(ank[S][k][0] + D[k][0], ank[S][k][2] + D[k][1] + C[k]) for k in range(n)],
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
    base = {S: [(p.world(g.idx[S + "Foot"])[1], sole.turn(p, S, track[S][i][3], True)) for i, p in enumerate(poses)] for S in toe}
    ti = {S: g.idx[S + "ToeBase"] for S in toe}
    for S in toe:
        rows[(ti[S], "rotation")] = [tuple(qnorm(qmul(p.local(ti[S])[0], sole.toe[S]))) for p in poses]
    def legs_for(S, pivot):
        """Thigh, shin and foot per key with the foot on its track. pivot: degrees a standing foot turns on its ball."""
        out = ([], [], [])
        for i, p in enumerate(poses):
            F, fq = base[S][i]; x, z, up, firm = track[S][i]
            t = [x - R[i][0], F[1], z - R[i][1] - C[i]]
            a = math.radians(pivot[i] * min(1.0, 3.0 * firm)) / 2
            if abs(a) > 1e-4:
                q = [0.0, math.sin(a), 0.0, math.cos(a)]; ball = qrot(fq, sole.pts[S][1])
                new = qrot(q, ball); t = [t[0] + ball[0] - new[0], t[1], t[2] + ball[2] - new[2]]; fq = qmul(q, fq)
            under_ = sole.lowest(S, fq, t)
            if under_ < up:                 # never below the floor, and over it while stepping
                t[1] += up - under_
            else:                           # a standing foot rests on the floor, it does not hover
                t[1] -= min(under_ - up, 0.05) * firm
            p.set_world(g.idx[S + "Foot"], fq, F); legs = move_foot(p, g, S, t)
            for keys, b in zip(out, ("UpLeg", "Leg", "Foot")):
                ni = g.idx[S + b]; keys.append(list(qnorm(legs.get(ni) or p.local(ni)[0])))
        return out
    ups = [unit(qrot(qconj(p.world(hips)[0]), UP)) for p in poses]
    began = {}
    for S in toe:
        pivot = [0.0] * n; stand = [min(1.0, 3.0 * x[3]) for x in track[S]]
        for _ in range(3):          # what the ankle cannot take the foot turns on the floor, around its ball
            leg = legs_for(S, pivot); Hip(g, S).ease(leg[0], [1.0 - x for x in stand]); more, began[S] = unwring(g, S, *leg, stand, [min(1.0, max(0.0, u - 0.03) / 0.06 + max(0.0, f[1] - 0.17) / 0.08) for u, f in zip(under[S], ank[S])], ups, (after or {}).get(S))
            if max(abs(x) for x in more) < 1.0: break
            pivot = [a + b for a, b in zip(pivot, more)]
        for b, keys in zip(("UpLeg", "Leg", "Foot"), leg): rows[(g.idx[S + b], "rotation")] = [tuple(q) for q in keys]
    for ni in legs_:
        rows[(ni, "rotation")] = calm(rows[(ni, "rotation")], own[ni])
    put(g, a, rows, dur, n)
    return math.hypot(*R[-1]), -R[-1][1], began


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
    began = {}; order = []          # the following clip first: its first pose is what the one before must end in
    def line_up(clip, path=()):
        if clip in order or clip in path: return
        if nxt.get(clip) in clips: line_up(nxt[clip], path + (clip,))
        order.append(clip)
    for clip in clips: line_up(clip)
    for clip in order:
        share = cfg.get("motion")       # share of the pack's own forward movement, e.g. 1.0; without it: off the feet
        dur = g.clip(clip)[2]
        far, fwd, began[clip] = plant(g, clip, sole, travel=clip != idle, end_at=None if clip == idle else start[nxt.get(clip, idle)],
                         motion=own_motion(g, clip) if clip in cfg.get("keep_motion", []) else None if share is None or clip == idle else pack_motion(clips[clip], dur, share),
                         carry_in=cfg.get("carry", {}).get(clip, 0.0),
                         after=began.get(nxt.get(clip)))
        print("%s: root moves %.2f m, forward %.2f m" % (clip, far, fwd))
    if len(sys.argv) > 4 and idle in clips:
        breathe(g, idle, Game(sys.argv[4]))
    save(g, dst)


if __name__ == "__main__":
    main()
