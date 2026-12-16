"""First-person clips from a Skyrim SE pack onto V's first-person weapon set.

usage: fp_retarget.py in.anims.glb out.anims.glb skeletonfirst.hkx map.json

map.json: {"idle": ["<cp idle clip>", "<skyrim idle .hkx>"],
           "clips": {"<cp clip>": "<file.hkx>[#t0-t1]", ...}}

How it works. In Skyrim's first person the camera bone stands still and the arms move in front of
it. V's first-person clips keep the body still too, with the camera rig at Torso_fppCamera_Aim_JNT
looking at Torso_fppCamera_Target_JNT. So both hands and the sword are carried over relative to the
camera: Skyrim positions are turned into this game's axes, scaled by the ratio of arm lengths, and
shifted so that the two idle poses coincide; rotations get a fixed offset per bone, also taken from
the two idles. While Skyrim's left hand is on the grip, V's is put on the grip exactly as in the
game's idle. V's arms are then solved to reach the hands (elbow as a hinge; where it points is chosen
over the whole clip: as smooth as possible and as near as possible to arm poses the game uses for V), and the game's IK helper joints (which sit on the hands in
every game clip) are moved with them. Everything else (body, camera, fingers on the grip) stays the game
clip's own.

Timing. The game's melee graph (player_melee.animgraph) does not play V's attack clips at their own
speed: it plays the part under each Phase event (startup, active, recover) in the time the attack's
TweakDB record gives (startupDuration, activeDuration, recoverDuration), and damage comes at
attackEffectDelay, whatever the clip shows. So the phases are placed here such that the blade is
fastest, and at its Skyrim speed, at the moment of damage, and the game clip's own body, camera and
sound are moved along so that they happen at the same real moment as before. The _hit clips take
over at the moment of damage and play at their own speed.
LOCAL TEST TOOL: the clips belong to the pack's authors and never leave the PC.
"""
import json, math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_info import load
from glb_author import qmul, qconj, qrot, cross
import hkx_spline, hkx_notes
from hkx_retarget import unit, qnorm, slerp, frame_to_frame, sub

ID = [0.0, 0.0, 0.0, 1.0]
UNIT_M = 0.0142875          # one Skyrim unit in metres


def add3(a, b): return [a[i] + b[i] for i in range(3)]
def mul3(a, s): return [x * s for x in a]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def norm(a): return math.sqrt(dot(a, a))


def decode(spec):
    path, _, rng = spec.partition("#")
    h = dict(hkx_spline.decode(path)); h["notes"] = hkx_notes.notes(path)
    if rng == "hit":     # from the first HitFrame to the end: what follows a blow that lands
        rng = "%f-%f" % (next(t for t, x in h["notes"] if x == "HitFrame"), h["duration"])
    if rng:
        fd = h["frameDuration"]; t0, t1 = (float(x) for x in rng.split("-"))
        f0 = max(0, int(round(t0 / fd))); f1 = min(h["frames"] - 1, int(round(t1 / fd)))
        h["tracks"] = [tr[f0:f1 + 1] for tr in h["tracks"]]
        h["frames"] = f1 - f0 + 1; h["duration"] = (f1 - f0) * fd
        h["notes"] = [(t - f0 * fd, x) for t, x in h["notes"] if f0 * fd - 1e-4 <= t <= f1 * fd + 1e-4]
    return h


class Sky:
    """World transforms of a Skyrim clip, relative to the first-person camera, in this game's axes."""
    def __init__(self, sk, h):
        self.sk, self.h = sk, h
        self.idx = {b["name"]: i for i, b in enumerate(sk)}
        self.cam = self.idx["Camera1st [Cam1]"]

    def local(self, i, f):
        if i < len(self.h["tracks"]):
            p, q = self.h["tracks"][i][f]
            return list(q), list(p)
        return list(self.sk[i]["rot"]), list(self.sk[i]["pos"])

    def world(self, i, f):
        q, p = self.local(i, f)
        par = self.sk[i]["parent"]
        if par < 0:
            return q, p
        pq, pp = self.world(par, f)
        return qmul(pq, q), add3(pp, qrot(pq, p))

    def at(self, name, f):
        """(rotation, position) of a bone, relative to the camera; Skyrim x right, y forward, z up
        turned into x right, y up, -z forward."""
        # the camera bone stands still and upright in every first-person clip: only its place counts
        cq, cp = self.world(self.cam, f)
        q, p = self.world(self.idx[name], f)
        rel_p = sub(p, cp); rel_q = q
        # axis change: (x, y, z) -> (x, z, -y), as a rotation of -90 deg about x
        C = [-math.sqrt(0.5), 0.0, 0.0, math.sqrt(0.5)]
        return qmul(qmul(C, rel_q), qconj(C)), qrot(C, rel_p)

    def at_time(self, name, t):
        """The same at any time, between two frames."""
        x = min(self.h["frames"] - 1, max(0.0, t / self.h["frameDuration"]))
        f = min(self.h["frames"] - 2, int(x)) if self.h["frames"] > 1 else 0
        q0, p0 = self.at(name, f)
        if x - f < 1e-4 or self.h["frames"] < 2:
            return q0, p0
        q1, p1 = self.at(name, f + 1); u = x - f
        return slerp(q0, q1, u), [p0[i] + (p1[i] - p0[i]) * u for i in range(3)]


class Game:
    def __init__(self, path):
        self.js, self.b = load(path)
        self.bin = bytearray(self.b)
        js = self.js
        self.acc, self.views, self.nodes = js["accessors"], js["bufferViews"], js["nodes"]
        self.parent = {c: i for i, n in enumerate(self.nodes) for c in n.get("children", [])}
        self.idx = {n.get("name"): i for i, n in enumerate(self.nodes)}

    def read(self, ai):
        a = self.acc[ai]; v = self.views[a["bufferView"]]
        w = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0); st = v.get("byteStride", 4 * w)
        return [struct.unpack_from("<%df" % w, self.bin, off + i * st) for i in range(a["count"])]

    def add(self, fmt, rows, kind):
        while len(self.bin) % 4:
            self.bin.append(0)
        off = len(self.bin)
        for r in rows:
            self.bin.extend(struct.pack("<" + fmt, *r))
        self.views.append({"buffer": 0, "byteOffset": off, "byteLength": len(self.bin) - off})
        n = len(rows[0])
        self.acc.append({"bufferView": len(self.views) - 1, "componentType": 5126, "count": len(rows), "type": kind,
                         "min": [min(r[i] for r in rows) for i in range(n)], "max": [max(r[i] for r in rows) for i in range(n)]})
        return len(self.acc) - 1

    def clip(self, name):
        a = next(x for x in self.js["animations"] if x["name"] == name)
        ch = {}
        for c in a["channels"]:
            s = a["samplers"][c["sampler"]]
            ch[(c["target"]["node"], c["target"]["path"])] = ([x[0] for x in self.read(s["input"])], self.read(s["output"]))
        dur = max((self.acc[s["input"]].get("max", [0])[0] for s in a["samplers"]), default=0)
        return a, ch, dur


def samp(ch, t, rot):
    ts, vs = ch
    if t <= ts[0]: return list(vs[0])
    if t >= ts[-1]: return list(vs[-1])
    i = max(j for j in range(len(ts)) if ts[j] <= t)
    u = (t - ts[i]) / ((ts[i + 1] - ts[i]) or 1.0)
    if rot:
        return slerp(list(vs[i]), list(vs[i + 1]), u)
    return [vs[i][j] + (vs[i + 1][j] - vs[i][j]) * u for j in range(3)]


class Pose:
    """The game clip's own pose at one time, with world transforms on demand."""
    def __init__(self, g, ch, t):
        self.g, self.ch, self.t, self.cache = g, ch, t, {}

    def local(self, n):
        node = self.g.nodes[n]
        q = samp(self.ch[(n, "rotation")], self.t, True) if (n, "rotation") in self.ch else list(node.get("rotation", ID))
        p = samp(self.ch[(n, "translation")], self.t, False) if (n, "translation") in self.ch else list(node.get("translation", [0, 0, 0]))
        return q, p

    def world(self, n):
        if n not in self.cache:
            q, p = self.local(n)
            if n in self.g.parent:
                pq, pp = self.world(self.g.parent[n])
                q, p = qmul(pq, q), add3(pp, qrot(pq, p))
            self.cache[n] = (q, p)
        return self.cache[n]

    def set_world(self, n, q, p):
        self.cache[n] = (q, p)
        for c in self.g.nodes[n].get("children", []):
            self.drop(c)

    def drop(self, n):
        self.cache.pop(n, None)
        for c in self.g.nodes[n].get("children", []):
            self.drop(c)

    def local_of(self, n, q, p):
        """Local rotation and translation that give node n the world (q, p) under its parent here."""
        if n not in self.g.parent:
            return q, p
        pq, pp = self.world(self.g.parent[n])
        return qmul(qconj(pq), q), qrot(qconj(pq), sub(p, pp))

    def camera(self):
        """Camera place and a rotation that turns camera axes (x right, y up, -z forward) to world."""
        _, a = self.world(self.g.idx["Torso_fppCamera_Aim_JNT"])
        _, b = self.world(self.g.idx["Torso_fppCamera_Target_JNT"])
        fwd = unit(sub(b, a))
        R = frame_to_frame([0.0, 0.0, -1.0], [0.0, 1.0, 0.0], fwd, [0.0, 1.0, 0.0])
        return R, a


# Real time of an attack in game, from its TweakDB record (Items.Base_Katana, 2.51, attack speed 1):
# seconds of the three phases, the moment of damage, and how fast to play the Skyrim swing.
# With the test katana's attack speed of 0.85 every phase lasts 1/0.85 as long, so 1.15 here is close to
# the speed the swing has in Skyrim.
TIMING = {"combo": {"phases": (0.1, 0.167, 0.6), "hit": 0.14, "speed": 1.15},
          "final": {"phases": (0.2, 0.367, 0.4), "hit": 0.21, "speed": 1.15},
          "heavy": {"phases": (0.2, 0.367, 0.4), "hit": 0.25, "speed": 1.15},
          "safe_": {"phases": (0.1, 0.3, 0.667), "hit": 0.14, "speed": 1.15},
          # records without phase durations: the clip runs at its own speed from its first frame, so it
          # starts late enough in the wind-up that the blade is there when the damage comes
          "crouc": {"phases": None, "hit": 0.15}, "jump_": {"phases": None, "hit": 0.10},
          "equip": {"phases": None, "hit": 0.15}}


class Warp:
    """Piecewise even map between two clips' times: same phase, same share of it."""
    def __init__(self, a, b):
        self.a, self.b = a, b

    def __call__(self, t, back=False):
        a, b = (self.b, self.a) if back else (self.a, self.b)
        for i in range(len(a) - 1):
            if t <= a[i + 1] or i == len(a) - 2:
                d = a[i + 1] - a[i]
                return b[i] + (b[i + 1] - b[i]) * (min(1.0, max(0.0, (t - a[i]) / d)) if d > 1e-9 else 1.0)


def phases_of(a, dur):
    ph = {e.get("eventName"): e for e in (a.get("extras") or {}).get("animEvents") or []
          if isinstance(e, dict) and e.get("type") == "Phase"}
    if not {"startup", "active", "recover"} <= set(ph):
        return None
    st = ph["active"]["startFrame"] / 30.0
    return [0.0, st, st + ph["active"]["durationInFrames"] / 30.0, dur]


def blade_tip(sky, t, s):
    q, p = sky.at_time("Weapon", t)
    return add3(mul3(p, s), qrot(q, SKY_BLADE))


def swing_peak(sky, s):
    """Time of the fastest blade tip near the Skyrim hit marker."""
    h = sky.h; fd = h["frameDuration"]
    hit = next((t for t, x in h["notes"] if x == "HitFrame"), None)
    pts = [blade_tip(sky, f * fd, s) for f in range(h["frames"])]
    sp = [norm(sub(pts[f + 1], pts[f])) / fd for f in range(len(pts) - 1)]
    ok = [f for f in range(len(sp)) if hit is None or hit - 0.2 <= f * fd <= hit + 0.1]
    f = max(ok, key=lambda i: sp[i])
    # middle of the fast stretch around the peak, finer than one frame
    win = [i for i in ok if abs(i - f) <= 1]
    return sum((i + 0.5) * fd * sp[i] for i in win) / sum(sp[i] for i in win), pts


def settle(pts, fd):
    """Time after which the blade only rests in the idle pose: nothing to see from there on."""
    f = len(pts) - 1
    while f > 1 and norm(sub(pts[f - 1], pts[-1])) < 0.06:
        f -= 1
    return min(len(pts) - 1, f + 2) * fd


SKY_BLADE = [0.0, 0.0, -0.9]   # 0.9 m along Skyrim's Weapon +Y, after the axis change in Sky.at
HINGE = [0.0, -1.0, 0.0]    # the elbow turns about the forearm's local -Y in this game's clips


def axis_angle(h, th):
    s = math.sin(th / 2)
    return [h[0] * s, h[1] * s, h[2] * s, math.cos(th / 2)]


def reach_both(pose, want):
    """Bring both hands within reach by the same shift, so the left one stays on the grip. Only what
    is left over after that moves one hand alone."""
    goal = {k: list(x) for k, x in want.items()}
    lim = {}
    for side in want:
        _, S = pose.world(pose.g.idx[side + "Arm"])
        L = norm(pose.local(pose.g.idx[side + "ForeArm"])[1]) + norm(pose.local(pose.g.idx[side + "Hand"])[1])
        lim[side] = (S, L)
    def soft(d, L):         # nearly straight arms ease into full length instead of snapping to it
        k = 0.90 * L; m = 0.085 * L
        return d if d <= k else k + m * (1 - math.exp(-(d - k) / m))
    for _ in range(30):
        for side in want:
            S, L = lim[side]
            d = sub(goal[side], S); dl = norm(d); over = dl - soft(dl, L)
            if over > 1e-5:
                step = mul3(d, -0.5 * over / dl)
                for o in goal:
                    goal[o] = add3(goal[o], step)
    for side in want:
        S, L = lim[side]
        d = sub(goal[side], S); dl = norm(d)
        if dl > 0.985 * L:
            goal[side] = add3(S, mul3(d, 0.985 * L / dl))
    return goal


def carry(w, u0, u1):
    """Turn w along with the shortest turn that takes direction u0 to u1."""
    c = cross(u0, u1); k = 1.0 + dot(u0, u1)
    if k < 1e-6:
        return w
    return qrot(qnorm([c[0], c[1], c[2], k]), w)


def solve_arm(pose, side, T, w):
    """Upper arm and forearm world rotations that put the hand at T, elbow bent as a hinge towards w."""
    g = pose.g
    ua, fa, hd = (g.idx[side + x] for x in ("Arm", "ForeArm", "Hand"))
    _, S = pose.world(ua)
    _, of = pose.local(fa); rf, oh = pose.local(hd)
    rf = pose.local(fa)[0]
    l1, l2 = norm(of), norm(oh)
    d = sub(T, S); dl = norm(d)
    reach = (l1 + l2) * 0.999
    if dl > reach:
        T = add3(S, mul3(d, reach / dl)); d = sub(T, S); dl = reach
    dl = max(dl, abs(l1 - l2) + 1e-3)
    u = unit(d)
    gq_f, _ = pose.world(fa)
    w = sub(w, mul3(u, dot(w, u)))
    if norm(w) < 1e-6:
        w = [0.0, -1.0, 0.0]
    w = unit(w)
    a = (l1 * l1 - l2 * l2 + dl * dl) / (2 * dl)
    hh = math.sqrt(max(0.0, l1 * l1 - a * a))
    E = add3(S, add3(mul3(u, a), mul3(w, hh)))
    n = cross(sub(E, S), sub(T, E))
    if norm(n) < 1e-9:
        n = qrot(gq_f, HINGE)
    n = unit(n)
    # the game's own bend at this moment (forearm against its rest, about the hinge)
    rl = qmul(qconj(rf), pose.local(fa)[0])
    th_g = 2 * math.atan2(dot(rl[:3], HINGE), rl[3])
    th_g = (th_g + math.pi) % (2 * math.pi) - math.pi
    best = None
    for sg in (1.0, -1.0):
        nn = mul3(n, sg)
        Qu = frame_to_frame(unit(of), qrot(rf, HINGE), unit(sub(E, S)), nn)
        Qf0 = qmul(Qu, rf)
        dloc = qrot(qconj(Qf0), sub(T, E))
        p1 = sub(oh, mul3(HINGE, dot(oh, HINGE))); p2 = sub(dloc, mul3(HINGE, dot(dloc, HINGE)))
        th = math.atan2(dot(HINGE, cross(p1, p2)), dot(p1, p2))
        score = abs(th - th_g) + (10.0 if th < math.radians(-45) or th > math.radians(130) else 0.0)
        if best is None or score < best[0]:
            best = (score, Qu, qmul(Qf0, axis_angle(HINGE, th)), th)
    _, Qu, Qf, th = best
    return (ua, Qu, S), (fa, Qf, E), math.degrees(th)


def main():
    src, dst, skel, map_path = sys.argv[1:5]
    cfg = json.load(open(map_path, encoding="utf-8"))
    g = Game(src)
    sk = hkx_spline.skeleton(skel)
    idx_sk = {b["name"]: i for i, b in enumerate(sk)}

    # ---- calibration on the two idles ----
    idle_clip, idle_hkx = cfg["idle"]
    _, ich, _ = g.clip(idle_clip)
    ip = Pose(g, ich, 0.0)
    Rc, cp = ip.camera()
    si = Sky(sk, decode(idle_hkx))
    cp_arm = norm(ip.local(g.idx["RightForeArm"])[1]) + norm(ip.local(g.idx["RightHand"])[1])
    sk_arm = norm(sk[idx_sk["NPC R Forearm [RLar]"]]["pos"]) + norm(sk[idx_sk["NPC R Hand [RHnd]"]]["pos"])
    s = UNIT_M * cp_arm / (sk_arm * UNIT_M)
    s = cp_arm / sk_arm
    print("arm length: game %.3f m, Skyrim %.1f units => %.4f m per unit" % (cp_arm, sk_arm, s))
    def cam_rel(q, p):
        return qmul(qconj(Rc), q), qrot(qconj(Rc), sub(p, cp))
    K = {}
    sq, sp = si.at("NPC R Hand [RHnd]", 0)
    gq, gp = cam_rel(*ip.world(g.idx["RightHand"]))
    off = sub(gp, mul3(sp, s))
    K["Right"] = qmul(qconj(sq), gq)
    sq, sp = si.at("NPC L Hand [LHnd]", 0)
    gq, gpl = cam_rel(*ip.world(g.idx["LeftHand"]))
    K["Left"] = qmul(qconj(sq), gq)
    print("idle left hand lands %.3f m from the game's own idle left hand" % norm(sub(add3(mul3(sp, s), off), gpl)))
    sq, sp = si.at("Weapon", 0)
    gq, _ = cam_rel(*ip.world(g.idx["WeaponRight"]))
    K["Weapon"] = qmul(qconj(sq), gq)
    # the left hand on the grip, as seen from the sword: where Skyrim's idle and this game's have it
    def sky_left(sky, t):
        wq, wp = sky.at_time("Weapon", t); _, lp = sky.at_time("NPC L Hand [LHnd]", t)
        return qrot(qconj(wq), mul3(sub(lp, wp), s))
    sky_grip = sky_left(si, 0.0)
    wq, wp = ip.world(g.idx["WeaponRight"]); lq, lp = ip.world(g.idx["LeftHand"])
    GRIP = (qmul(qconj(wq), lq), qrot(qconj(wq), sub(lp, wp)))
    def holds(sky, t):
        """1 while Skyrim's left hand is on the grip, easing to 0 as it lets go."""
        x = min(1.0, max(0.0, (0.28 - norm(sub(sky_left(sky, t), sky_grip))) / 0.14))
        return x * x * (3 - 2 * x)

    SKY = {"Right": "NPC R Hand [RHnd]", "Left": "NPC L Hand [LHnd]"}
    IKS = {"Right": ["Torso_World_RightArm_Hand_IK_JNT", "Torso_RightArm_Hand_IK_JNT", "arm_right_ik", "arm_right_ik_offset"],
           "Left": ["Torso_World_LeftArm_Hand_IK_JNT", "Torso_LeftArm_Hand_IK_JNT", "arm_left_ik", "arm_left_ik_offset"]}
    POLES = {"Right": ["Torso_World_RightArm_PoleVector_JNT", "Torso_RightArm_PoleVector_JNT"],
             "Left": ["Torso_World_LeftArm_PoleVector_JNT", "Torso_LeftArm_PoleVector_JNT"]}
    def depth(n):
        d = 0
        while n in g.parent:
            n = g.parent[n]; d += 1
        return d

    NATURAL = {side: natural_poses(g, side) for side in SKY}
    for clip, spec in cfg["clips"].items():
        a, ch, dur = g.clip(clip)
        path, _, rng = spec.partition("#")
        h = decode(path if rng == "hit" else spec)
        sky = Sky(sk, h)
        tm = TIMING.get(clip[:5])
        gp = phases_of(a, dur)
        t0, new_dur, rate, info = 0.0, h["duration"], 1.0, ""
        warp = Warp([0.0, dur], [0.0, new_dur])
        if tm and "combo_attack_02" in clip:
            tm = dict(tm, hit=0.15)
        if tm and not tm["phases"]:
            peak, pts = swing_peak(sky, s)
            end = settle(pts, h["frameDuration"]); new_dur = round(dur * 30) / 30.0
            if rng == "hit":
                t0 = peak; rate = (end - t0) / new_dur
            else:
                rate = (end - peak) / (new_dur - tm["hit"]); t0 = max(0.0, peak - tm["hit"] * rate)
            warp = Warp([0.0, dur], [0.0, new_dur]); gp = None
            info = "from %.2f s, speed x%.2f, blade fastest %.2f s in game (damage %.2f)" % (t0, rate, (peak - t0) / rate, 0 if rng == "hit" else tm["hit"])
        elif tm and (gp or rng == "hit"):
            S, A, RC = S_, A_, R_ = tm["phases"]
            peak, pts = swing_peak(sky, s)
            end = settle(pts, h["frameDuration"])
            st = round((peak - (tm["hit"] - S) * tm["speed"]) * 30) / 30.0
            en = st + round(A * tm["speed"] * 30) / 30.0
            if rng == "hit":        # goes on where the attack clip was when the damage came
                t0 = st + (tm["hit"] - S) * (en - st) / A
                new_dur = round(dur * 30) / 30.0
                rate = (end - t0) / new_dur
                warp = Warp([0.0, dur], [0.0, new_dur])
                info = "from %.2f s, speed x%.2f" % (t0, rate)
            else:
                new_dur = round(end * 30) / 30.0
                warp = Warp(gp, [0.0, st, en, new_dur])
                info = "blade fastest %.2f s = %.2f s in game (damage %.2f); speeds x%.1f / x%.1f / x%.1f" % (
                    peak, S + (peak - st) * A / (en - st), tm["hit"], st / S, (en - st) / A, (new_dur - en) / RC)
        elif rng == "hit":
            t0 = next(t for t, x in h["notes"] if x == "HitFrame"); new_dur = h["duration"] - t0
            warp = Warp([0.0, dur], [0.0, new_dur])
        n = max(2, int(round(new_dur * 30)) + 1)
        rows = {}           # (node, path) -> list of keys
        miss, bends, grip = [], [], []
        frames = []
        for k in range(n):      # first where the hands go, for the whole clip
            tn = new_dur * k / (n - 1)
            pose = Pose(g, ch, warp(tn, back=True))
            R, c = pose.camera()
            f = t0 + tn * rate
            want = {side: add3(c, qrot(R, add3(mul3(sky.at_time(SKY[side], f)[1], s), off))) for side in SKY}
            turn = {side: qmul(R, qmul(sky.at_time(SKY[side], f)[0], K[side])) for side in SKY}
            hold = holds(sky, f)
            if hold > 0:
                swq = qmul(R, qmul(sky.at_time("Weapon", f)[0], K["Weapon"]))
                swp = add3(want["Right"], qrot(turn["Right"], pose.local(g.idx["WeaponRight"])[1]))
                gp_ = add3(swp, qrot(swq, GRIP[1]))
                want["Left"] = add3(mul3(want["Left"], 1 - hold), mul3(gp_, hold))
                turn["Left"] = slerp(turn["Left"], qmul(swq, GRIP[0]), hold)
            goal = reach_both(pose, want)
            grip.append(abs(norm(sub(goal["Left"], goal["Right"])) - norm(sub(want["Left"], want["Right"]))))
            real = Warp([0.0, st, en, new_dur], [0.0, S_, S_ + A_, S_ + A_ + R_])(tn) if tm and gp and rng != "hit" else tn
            frames.append((pose, R, f, want, turn, goal, real))
        elbows = {side: elbow_path(g, side, frames, NATURAL[side]) for side in SKY}
        for k, (pose, R, f, want, turn, goal, real) in enumerate(frames):
            # what each moved node looked like in the game's own pose, relative to the hand or forearm
            rel = {}
            for side in ("Right", "Left"):
                hq, hp = pose.world(g.idx[side + "Hand"])
                fq, fp = pose.world(g.idx[side + "ForeArm"])
                for nm in IKS[side] + (["arm_right_ik_weapon"] if side == "Right" else []):
                    q, p = pose.world(g.idx[nm])
                    rel[nm] = ("hand", side, qmul(qconj(hq), q), qrot(qconj(hq), sub(p, hp)))
                for nm in POLES[side]:
                    q, p = pose.world(g.idx[nm])
                    rel[nm] = ("fore", side, qmul(qconj(fq), q), qrot(qconj(fq), sub(p, fp)))
            new = {}
            for side in ("Right", "Left"):
                T, hq = goal[side], turn[side]
                (ua, Qu, S), (fa, Qf, E), th = solve_arm(pose, side, T, elbows[side][k])
                bends.append(th)
                pose.set_world(ua, Qu, S)
                pose.set_world(fa, Qf, E)
                hn = g.idx[side + "Hand"]
                _, hp_new = pose.world(hn)
                miss.append(norm(sub(hp_new, want[side])))
                pose.set_world(hn, hq, hp_new)
                new[ua] = pose.local_of(ua, Qu, S)
                new[fa] = pose.local_of(fa, Qf, E)
                new[hn] = pose.local_of(hn, hq, hp_new)
            # the sword: Skyrim's blade direction, held where the game's own grip holds it
            sq, _ = sky.at_time("Weapon", f)
            wr = g.idx["WeaponRight"]
            hq, _ = pose.world(g.idx["RightHand"])
            new[wr] = (qmul(qconj(hq), qmul(R, qmul(sq, K["Weapon"]))), pose.local(wr)[1])
            # IK helper joints follow the new hands and forearms, parents first
            for nm in sorted(rel, key=lambda x: depth(g.idx[x])):
                kind, side, rq, rp = rel[nm]
                bq, bp = pose.world(g.idx[side + ("Hand" if kind == "hand" else "ForeArm")])
                if nm == "arm_right_ik_weapon":
                    bq, bp = qmul(hq, new[wr][0]), add3(bp, qrot(hq, new[wr][1]))
                    rq, rp = ID, [0.0, 0.0, 0.0]
                wq, wp = qmul(bq, rq), add3(bp, qrot(bq, rp))
                ni = g.idx[nm]
                new[ni] = pose.local_of(ni, wq, wp)
                pose.set_world(ni, wq, wp)
            for ni, (q, p) in new.items():
                rows.setdefault((ni, "rotation"), []).append(tuple(qnorm(q)))
                if ni in [g.idx[x] for x in sum(IKS.values(), []) + sum(POLES.values(), []) + ["arm_right_ik_weapon"]]:
                    rows.setdefault((ni, "translation"), []).append(tuple(p))
        write_clip(g, a, warp, new_dur, n, rows)
        print("%s <- %s: %.2f s (game %.2f s); hands off target at most %.3f m, off each other %.3f m; elbow change %.0f to %.0f deg; %s" % (
            clip, os.path.basename(spec), new_dur, dur, max(miss), max(grip), min(bends), max(bends), info))
    save(g, dst)


def ang2(a, b):
    """Squared angle between two rotations (small-angle true, cheap)."""
    d = abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3])
    return 8.0 * (1.0 - min(1.0, d))


def in_view(to_cam, cam, S, E, H):
    """How much the arm (not the hand) blocks the first-person view, roughly its share of it."""
    out = 0.0
    for a, b, t in ((S, E, 0.5), (S, E, 0.8), (E, H, 0.0), (E, H, 0.25), (E, H, 0.5)):
        x, y, z = qrot(to_cam, sub([a[i] + (b[i] - a[i]) * t for i in range(3)], cam))
        d = math.sqrt(x * x + y * y + z * z); z = max(-z, 0.25 * d, 1e-3)
        off = max(abs(x) / (0.84 * z), abs(y) / (0.53 * z))         # 1 = edge of the picture
        out += min(1.0, (0.12 / max(d, 0.05)) ** 2) * min(1.0, max(0.0, 1.8 - off))
    return out


def natural_poses(g, side, limit=90):
    """Upper arm and hand rotations (each under its parent) from the game's own clips of this set,
    thinned to a spread-out selection."""
    out = []
    for a in g.js["animations"]:
        if a["name"].startswith("add_"):
            continue
        _, ch, dur = g.clip(a["name"])
        for k in range(7):
            p = Pose(g, ch, dur * k / 6)
            out.append((p.local(g.idx[side + "Arm"])[0], p.local(g.idx[side + "Hand"])[0]))
    d = lambda x, y: ang2(x[0], y[0]) + ang2(x[1], y[1])
    pick = [out[0]]; near = [d(x, out[0]) for x in out]
    while len(pick) < limit and max(near) > 0.03:
        i = max(range(len(out)), key=lambda j: near[j]); pick.append(out[i])
        near = [min(near[j], d(out[j], out[i])) for j in range(len(out))]
    return pick


def elbow_path(g, side, frames, natural, steps=36):
    """The elbow direction for every frame: cheapest path through all possible ones."""
    ua = g.idx[side + "Arm"]; par = g.parent[ua]
    ref, u0, refs, opts = None, None, [], []
    for pose, R, f, want, turn, goal, real in frames:
        u = unit(sub(goal[side], pose.world(ua)[1]))
        if ref is None:
            ref = [0.0, -1.0, 0.0] if abs(u[1]) < 0.9 else [0.0, 0.0, 1.0]
        else:
            ref = carry(ref, u0, u)
        ref = unit(sub(ref, mul3(u, dot(ref, u)))); u0 = u
        refs.append((ref, u))
        pq = qconj(pose.world(par)[0]); row = []
        for i in range(steps):
            h = math.pi * i / steps
            (_, Qu, _), (_, Qf, E), _ = solve_arm(pose, side, goal[side], qrot([x * math.sin(h) for x in u] + [math.cos(h)], ref))
            la, lh = qmul(pq, Qu), qmul(qconj(Qf), turn[side])
            face = 1.5 * in_view(qconj(R), pose.camera()[1], pose.world(ua)[1], E, goal[side])
            row.append((face + min(ang2(la, a) + 0.7 * ang2(lh, b) for a, b in natural), Qu))
        opts.append(row)
    cost = [c for c, _ in opts[0]]; back = []
    for k in range(1, len(opts)):
        dt = max(0.004, frames[k][6] - frames[k - 1][6]); w = 0.6 * (1 / 30.0) / dt
        new, bk = [], []
        for c, Q in opts[k]:
            j = min(range(steps), key=lambda j: cost[j] + w * ang2(Q, opts[k - 1][j][1]))
            new.append(c + cost[j] + w * ang2(Q, opts[k - 1][j][1])); bk.append(j)
        cost = new; back.append(bk)
    i = min(range(steps), key=lambda j: cost[j]); path = [i]
    for bk in reversed(back):
        path.append(bk[path[-1]])
    path.reverse()
    phi = [2 * math.pi * path[0] / steps]
    for i in path[1:]:          # the steps are coarse: join them up and round them off
        x = 2 * math.pi * i / steps
        phi.append(phi[-1] + (x - phi[-1] + math.pi) % (2 * math.pi) - math.pi)
    for _ in range(3):
        phi = [phi[0]] + [(phi[k - 1] + 2 * phi[k] + phi[k + 1]) / 4 for k in range(1, len(phi) - 1)] + [phi[-1]]
    return [qrot([x * math.sin(p / 2) for x in u] + [math.cos(p / 2)], r) for p, (r, u) in zip(phi, refs)]


def write_clip(g, a, warp, new_dur, n, rows):
    # 1. the whole game clip moved to the new times: every key, constant track and event alike
    for ai in {s["input"] for s in a["samplers"]}:
        A = g.acc[ai]; v = g.views[A["bufferView"]]
        off = v.get("byteOffset", 0) + A.get("byteOffset", 0); st = v.get("byteStride", 4)
        ts = [warp(struct.unpack_from("<f", g.bin, off + i * st)[0]) for i in range(A["count"])]
        for i, t in enumerate(ts):
            struct.pack_into("<f", g.bin, off + i * st, t)
        A["min"], A["max"] = [min(ts)], [max(ts)]
    ex = a.get("extras") or {}
    for key in ("constTrackKeys", "trackKeys"):
        for e in ex.get(key) or []:
            if isinstance(e, dict) and "time" in e:
                e["time"] = warp(e["time"])
    fr = lambda f: int(round(warp(f / 30.0) * 30))
    for e in ex.get("animEvents") or []:
        if isinstance(e, dict):
            s0 = e.get("startFrame") or 0; d0 = e.get("durationInFrames") or 0
            e["startFrame"] = 0 if e.get("type") == "Phase" and e.get("eventName") == "startup" else fr(s0)
            e["durationInFrames"] = fr(s0 + d0) - e["startFrame"] if d0 else 0
    # 2. the new channels
    t_acc = g.add("f", [[new_dur * k / (n - 1)] for k in range(n)], "SCALAR")
    for (node, path), keys in rows.items():
        out = g.add("4f" if path == "rotation" else "3f", keys, "VEC4" if path == "rotation" else "VEC3")
        a["samplers"].append({"input": t_acc, "output": out, "interpolation": "LINEAR"})
        si = len(a["samplers"]) - 1
        for c in a["channels"]:
            if c["target"].get("node") == node and c["target"].get("path") == path:
                c["sampler"] = si; break
        else:
            a["channels"].append({"sampler": si, "target": {"node": node, "path": path}})


def save(g, dst):
    js = g.js
    js["buffers"][0]["byteLength"] = len(g.bin)
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((4 - len(jb) % 4) % 4)
    bb = bytes(g.bin) + b"\0" * ((4 - len(g.bin) % 4) % 4)
    with open(dst, "wb") as fo:
        fo.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(jb) + 8 + len(bb)))
        fo.write(struct.pack("<II", len(jb), 0x4E4F534A)); fo.write(jb)
        fo.write(struct.pack("<II", len(bb), 0x004E4942)); fo.write(bb)


if __name__ == "__main__":
    main()
