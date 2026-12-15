"""First-person clips from a Skyrim SE pack onto V's first-person weapon set.

usage: fp_retarget.py in.anims.glb out.anims.glb skeletonfirst.hkx map.json

map.json: {"idle": ["<cp idle clip>", "<skyrim idle .hkx>"],
           "clips": {"<cp clip>": "<file.hkx>[#t0-t1]", ...}}

How it works. In Skyrim's first person the camera bone stands still and the arms move in front of
it. V's first-person clips keep the body still too, with the camera rig at Torso_fppCamera_Aim_JNT
looking at Torso_fppCamera_Target_JNT. So both hands and the sword are carried over relative to the
camera: Skyrim positions are turned into this game's axes, scaled by the ratio of arm lengths, and
shifted so that the two idle poses coincide; rotations get a fixed offset per bone, also taken from
the two idles. V's arms are then solved to reach the hands (elbow as a hinge, bent the way the
game's own clip bends it at that moment), and the game's IK helper joints (which sit on the hands in
every game clip) are moved with them. Everything else (body, fingers on the grip) stays the game
clip's own, retimed evenly to the Skyrim clip's length. Skyrim markers place the attack phases.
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

    def frame_at(self, u):
        return min(self.h["frames"] - 1, max(0, int(round(u * (self.h["frames"] - 1)))))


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


HINGE = [0.0, -1.0, 0.0]    # the elbow turns about the forearm's local -Y in this game's clips


def axis_angle(h, th):
    s = math.sin(th / 2)
    return [h[0] * s, h[1] * s, h[2] * s, math.cos(th / 2)]


def solve_arm(pose, side, T):
    """Upper arm and forearm world rotations that put the hand at T, elbow bent as a hinge on the
    side where the game's own clip bends it at this moment."""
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
    gq_f, gE = pose.world(fa)
    w = sub(gE, S); w = sub(w, mul3(u, dot(w, u)))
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

    for clip, spec in cfg["clips"].items():
        a, ch, dur = g.clip(clip)
        h = decode(spec)
        sky = Sky(sk, h)
        new_dur = h["duration"]
        n = max(2, int(round(new_dur * 30)) + 1)
        rows = {}           # (node, path) -> list of keys
        miss, bends = [], []
        for k in range(n):
            u = k / (n - 1)
            pose = Pose(g, ch, u * dur)
            R, c = pose.camera()
            f = sky.frame_at(u)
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
                sq, sp = sky.at(SKY[side], f)
                T = add3(c, qrot(R, add3(mul3(sp, s), off)))
                hq = qmul(R, qmul(sq, K[side]))
                (ua, Qu, S), (fa, Qf, E), th = solve_arm(pose, side, T)
                bends.append(th)
                pose.set_world(ua, Qu, S)
                pose.set_world(fa, Qf, E)
                hn = g.idx[side + "Hand"]
                _, hp_new = pose.world(hn)
                miss.append(norm(sub(hp_new, T)))
                pose.set_world(hn, hq, hp_new)
                new[ua] = pose.local_of(ua, Qu, S)
                new[fa] = pose.local_of(fa, Qf, E)
                new[hn] = pose.local_of(hn, hq, hp_new)
            # the sword: Skyrim's blade direction, held where the game's own grip holds it
            sq, _ = sky.at("Weapon", f)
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
        write_clip(g, a, ch, dur, new_dur, n, rows, h)
        print("%s <- %s: %.2f s (game %.2f s); hands off target at most %.3f m; elbow bend %.0f to %.0f deg" % (
            clip, os.path.basename(spec), new_dur, dur, max(miss), min(bends), max(bends)))
    save(g, dst)


def write_clip(g, a, ch, dur, new_dur, n, rows, h):
    # 1. the whole game clip retimed evenly to the new length: every key, constant track and event
    kt = new_dur / dur if dur > 0 else 1.0
    for ai in {s["input"] for s in a["samplers"]}:
        A = g.acc[ai]; v = g.views[A["bufferView"]]
        off = v.get("byteOffset", 0) + A.get("byteOffset", 0); st = v.get("byteStride", 4)
        ts = [struct.unpack_from("<f", g.bin, off + i * st)[0] * kt for i in range(A["count"])]
        for i, t in enumerate(ts):
            struct.pack_into("<f", g.bin, off + i * st, t)
        A["min"], A["max"] = [min(ts)], [max(ts)]
    ex = a.get("extras") or {}
    for key in ("constTrackKeys", "trackKeys"):
        for e in ex.get(key) or []:
            if isinstance(e, dict) and "time" in e:
                e["time"] *= kt
    evs = ex.get("animEvents") if isinstance(ex.get("animEvents"), list) else []
    for e in evs:
        if isinstance(e, dict):
            s0 = e.get("startFrame") or 0; d0 = e.get("durationInFrames") or 0
            e["startFrame"] = int(round(s0 * kt))
            e["durationInFrames"] = int(round((s0 + d0) * kt)) - e["startFrame"]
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
    # 3. attack phases and the whoosh from the Skyrim markers
    total = int(round(new_dur * 30))
    fr = lambda t: max(0, min(total, int(round(t * 30))))
    notes = h["notes"]
    swing = [fr(t) for t, x in notes if x.lower() == "weaponswing"]
    hit = [fr(t) for t, x in notes if x == "HitFrame"]
    ends = [fr(t) for t, x in notes if x.startswith("Collision_Remove") and hit and t * 30 >= hit[0] - 0.5]
    ph = {e.get("eventName"): e for e in evs if isinstance(e, dict) and e.get("type") == "Phase"}
    if swing and "active" in ph:
        st = swing[0]; en = max(ends[0] if ends else (hit[-1] + 3 if hit else st + 6), st + 1)
        if "startup" in ph:
            ph["startup"]["startFrame"] = 0; ph["startup"]["durationInFrames"] = st
        ph["active"]["startFrame"] = st; ph["active"]["durationInFrames"] = en - st
        if "recover" in ph:
            ph["recover"]["startFrame"] = en; ph["recover"]["durationInFrames"] = max(0, total - en)
        for e in evs:
            if isinstance(e, dict) and e.get("type") == "Sound" and "whoosh" in str(e.get("eventName")):
                e["startFrame"] = st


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
