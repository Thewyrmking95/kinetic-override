"""Carry Skyrim SE clips (.hkx, decoded by hkx_spline.py) onto clips of a WolvenKit .anims.glb.

usage: hkx_retarget.py in.glb out.glb skeleton.hkx map.json [stamp=1.02]
map.json: { "clips": { "melee_combo_01_p1": "D:/path/MCO_Attack1.hkx", ... } }

Each named clip of the glb keeps its length (so the game's attack timing still fits) and
its root motion, fingers and weapon bones. Body bones get the Skyrim motion:
  wanted model rotation = (Skyrim pose compared with Skyrim rest) * (Cyberpunk rest, first
  turned so each bone points the way the Skyrim rest bone points).
The converted clips are another author's work: local testing only, never publish them.
"""
import json, math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_info import load
from glb_author import qmul, qconj, qrot, cross, snap
import hkx_spline
import hkx_notes

ID = [0.0, 0.0, 0.0, 1.0]

def unit(v):
    l = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / l for x in v]

def qnorm(q):
    l = math.sqrt(sum(x * x for x in q)) or 1.0
    return [x / l for x in q]

def slerp(a, b, u):
    dot = sum(a[i] * b[i] for i in range(4))
    if dot < 0:
        b = [-x for x in b]; dot = -dot
    if dot > 0.9995:
        return qnorm([a[i] + (b[i] - a[i]) * u for i in range(4)])
    th = math.acos(dot); s = math.sin(th)
    wa, wb = math.sin((1 - u) * th) / s, math.sin(u * th) / s
    return qnorm([a[i] * wa + b[i] * wb for i in range(4)])

def mat_quat(m):  # m[row][col], proper rotation
    tr = m[0][0] + m[1][1] + m[2][2]
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        q = [(m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s, 0.25 * s]
    elif m[0][0] > m[1][1] and m[0][0] > m[2][2]:
        s = math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2
        q = [0.25 * s, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s, (m[2][1] - m[1][2]) / s]
    elif m[1][1] > m[2][2]:
        s = math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2
        q = [(m[0][1] + m[1][0]) / s, 0.25 * s, (m[1][2] + m[2][1]) / s, (m[0][2] - m[2][0]) / s]
    else:
        s = math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2
        q = [(m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, 0.25 * s, (m[1][0] - m[0][1]) / s]
    return qnorm(q)

def basis(a, b):  # orthonormal columns from a main and a second direction
    x = unit(a)
    d = sum(x[i] * b[i] for i in range(3))
    y = unit([b[i] - d * x[i] for i in range(3)])
    return [x, y, cross(x, y)]

def frame_to_frame(a1, a2, b1, b2):
    """Rotation that takes directions (a1, a2) onto (b1, b2)."""
    A, B = basis(a1, a2), basis(b1, b2)
    m = [[sum(B[k][r] * A[k][c] for k in range(3)) for c in range(3)] for r in range(3)]
    return mat_quat(m)

def arc(a, b):
    """Shortest rotation that takes direction a onto direction b."""
    a, b = unit(a), unit(b)
    d = sum(a[i] * b[i] for i in range(3))
    if d < -0.9999:
        o = unit(cross(a, [1.0, 0.0, 0.0] if abs(a[0]) < 0.9 else [0.0, 1.0, 0.0]))
        return [o[0], o[1], o[2], 0.0]
    c = cross(a, b)
    return qnorm([c[0], c[1], c[2], 1.0 + d])

def sub(a, b):
    return [a[i] - b[i] for i in range(3)]

def angle(a, b):
    a, b = unit(a), unit(b)
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(a[i] * b[i] for i in range(3))))))

# Cyberpunk bone, Skyrim bone, then the bones that give its direction in each rest pose
PAIRS = [("Hips", "NPC Pelvis", None, None),
         ("Spine", "NPC Spine", "Spine1", "NPC Spine1"),
         ("Spine1", "NPC Spine1", "Spine2", "NPC Spine2"),
         ("Spine2", "NPC Spine2", "Neck", "NPC Neck"),
         ("Neck", "NPC Neck", "Head", "NPC Head"),
         ("Head", "NPC Head", None, None)]
for cs, ss in (("Left", "L"), ("Right", "R")):
    PAIRS += [(cs + "Shoulder", "NPC %s Clavicle" % ss, cs + "Arm", "NPC %s UpperArm" % ss),
              (cs + "Arm", "NPC %s UpperArm" % ss, cs + "ForeArm", "NPC %s Forearm" % ss),
              (cs + "ForeArm", "NPC %s Forearm" % ss, cs + "Hand", "NPC %s Hand" % ss),
              (cs + "Hand", "NPC %s Hand" % ss, cs + "HandMiddle1", "NPC %s Finger20" % ss),
              (cs + "UpLeg", "NPC %s Thigh" % ss, cs + "Leg", "NPC %s Calf" % ss),
              (cs + "Leg", "NPC %s Calf" % ss, cs + "Foot", "NPC %s Foot" % ss),
              (cs + "Foot", "NPC %s Foot" % ss, cs + "ToeBase", "NPC %s Toe0" % ss),
              (cs + "ToeBase", "NPC %s Toe0" % ss, None, None)]


def main():
    src, dst, skel_path, map_path = sys.argv[1:5]
    # stamp=1.02 stretches the converted clips a little, so their lengths name this set in the animation log
    stamp = next((float(x[6:]) for x in sys.argv[5:] if x.startswith("stamp=")), 1.0)
    # keep=arms leaves both arms as the game animated them (test: is a fault in the arms?)
    keep_arms = "keep=arms" in sys.argv[5:]
    # weapon=follow moves the WeaponLeft bone (the left hand's idea of where the weapon is) so that it
    # stays on the weapon in the right hand, as far from it as in the game's clip. Without it the two
    # weapon bones end up half a metre apart, because the Skyrim swing is one-handed.
    weapon_follow = "weapon=follow" in sys.argv[5:] and not keep_arms
    # arms=copy carries the arm bones over one to one, roll included (the first, faulty way; kept to compare)
    fix_arms = not keep_arms and "arms=copy" not in sys.argv[5:]
    # hands=two puts the left hand on the sword, as the game's own clip has it (needs the fixed arms)
    two_hands = "hands=two" in sys.argv[5:] and fix_arms
    hinge_knees = "knees=copy" not in sys.argv[5:]   # knees=copy = the old one-to-one knee
    # where the sword is out of the left arm's reach, the weapon bone of the left hand covers the rest
    weapon_follow = weapon_follow or two_hands
    clip_map = json.load(open(map_path, encoding="utf-8"))["clips"]
    # lengths=on: clips named under "lengths" in the map get that length instead of the game clip's own
    lengths = json.load(open(map_path, encoding="utf-8")).get("lengths", {}) if "lengths=on" in sys.argv[5:] else {}
    blows = json.load(open(map_path, encoding="utf-8")).get("blows", {})
    js, binc = load(src)
    binc = bytearray(binc)
    nodes = js["nodes"]
    names = {n.get("name"): i for i, n in enumerate(nodes)}
    parent = {}
    for i, n in enumerate(nodes):
        for c in n.get("children", []):
            parent[c] = i
    world = {}
    def rest(i):
        if i in world:
            return world[i]
        q = nodes[i].get("rotation", ID); t = nodes[i].get("translation", [0, 0, 0])
        if i in parent:
            pq, pt = rest(parent[i])
            r = qrot(pq, t)
            world[i] = (qmul(pq, q), [pt[k] + r[k] for k in range(3)])
        else:
            world[i] = (q, t)
        return world[i]
    cpos = lambda name: rest(names[name])[1]
    up = snap(sub(cpos("Head"), cpos("Hips")))
    f = sub(cpos("LeftToeBase"), cpos("LeftHeel"))
    fwd = snap([f[k] * (1 - abs(up[k])) for k in range(3)])
    right = cross(fwd, up)
    conv = frame_to_frame([0, 1, 0], [0, 0, 1], fwd, up)   # Skyrim: X right, Y forward, Z up
    side = sum(sub(cpos("RightArm"), cpos("LeftArm"))[k] * right[k] for k in range(3))
    print("cyberpunk up", up, "forward", fwd, "right", right, "| right arm is on the right:", side > 0)

    sk = hkx_spline.skeleton(skel_path)
    sidx = {b["name"].split(" [")[0]: i for i, b in enumerate(sk)}
    def sk_model(loc):   # loc[i] = (pos, rot) local; returns model rotations and positions
        rot, pos = [None] * len(sk), [None] * len(sk)
        for i, b in enumerate(sk):
            p = b["parent"]
            if p < 0:
                rot[i], pos[i] = loc[i][1], list(loc[i][0])
            else:
                r = qrot(rot[p], loc[i][0])
                rot[i], pos[i] = qmul(rot[p], loc[i][1]), [pos[p][k] + r[k] for k in range(3)]
        return rot, pos
    rest_loc = [(b["pos"], b["rot"]) for b in sk]
    srot, spos = sk_model(rest_loc)
    pelvis = sidx["NPC Pelvis"]
    hips = names["Hips"]
    hp = parent[hips]
    hp_rot, hp_pos = rest(hp)
    hips_h = sum(sub(cpos("Hips"), hp_pos)[k] * up[k] for k in range(3))
    scale = hips_h / spos[pelvis][2]
    print("scale Skyrim units to metres %.5f (hips %.3f m, pelvis %.1f units)" % (scale, hips_h, spos[pelvis][2]))

    mapped = {}
    arm_words = ("Shoulder", "Arm", "ForeArm", "Hand")
    for cb, sb, cdir, sdir in PAIRS:
        if keep_arms and cb.startswith(("Left", "Right")) and cb.endswith(arm_words):
            continue
        node, si = names[cb], sidx[sb]
        a = ID
        if cdir:
            dc = sub(cpos(cdir), cpos(cb))
            ds = qrot(conv, sub(spos[sidx[sdir]], spos[si]))
            if cb.endswith("Hand"):
                s = cb[:-4]; ss = "L" if s == "Left" else "R"
                dc2 = sub(cpos(s + "HandIndex1"), cpos(s + "HandPinky1"))
                ds2 = qrot(conv, sub(spos[sidx["NPC %s Finger10" % ss]], spos[sidx["NPC %s Finger40" % ss]]))
                a = frame_to_frame(dc, dc2, ds, ds2)
            else:
                a = arc(dc, ds)
            print("  %-14s rest direction differs by %5.1f deg" % (cb, angle(dc, ds)))
        mapped[node] = (si, qmul(a, rest(node)[0]), qconj(srot[si]))
    # bones between mapped ones (Spine3, Neck1 ...) hold their rest pose under their parent
    chain = set(mapped)
    for node in list(mapped):
        p = parent.get(node)
        while p is not None and p != hp and p not in chain:
            chain.add(p); p = parent.get(p)
    def depth(n):
        d = 0
        while n in parent:
            n = parent[n]; d += 1
        return d
    order = sorted(chain, key=depth)
    print("bones written:", " ".join(nodes[n]["name"] for n in order))

    acc, views = js["accessors"], js["bufferViews"]
    def add(fmt, rows, kind):
        while len(binc) % 4:
            binc.append(0)
        off = len(binc)
        for r in rows:
            binc.extend(struct.pack("<" + fmt, *r))
        views.append({"buffer": 0, "byteOffset": off, "byteLength": len(binc) - off})
        n = len(rows[0])
        acc.append({"bufferView": len(views) - 1, "componentType": 5126, "count": len(rows), "type": kind,
                    "min": [min(r[i] for r in rows) for i in range(n)], "max": [max(r[i] for r in rows) for i in range(n)]})
        return len(acc) - 1

    def read(ai):
        a = acc[ai]; v = views[a["bufferView"]]
        w = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        st = v.get("byteStride", 4 * w)
        return [struct.unpack_from("<%df" % w, binc, off + i * st) for i in range(a["count"])]

    def samp(ch, t, is_rot):
        ts, vs = ch
        if t <= ts[0]: return list(vs[0])
        if t >= ts[-1]: return list(vs[-1])
        i = max(j for j in range(len(ts)) if ts[j] <= t)
        u = (t - ts[i]) / ((ts[i + 1] - ts[i]) or 1.0)
        if is_rot:
            return slerp(list(vs[i]), list(vs[i + 1]), u)
        return [vs[i][j] + (vs[i + 1][j] - vs[i][j]) * u for j in range(3)]

    WL, WR, LH, RH = (names[x] for x in ("WeaponLeft", "WeaponRight", "LeftHand", "RightHand"))

    # ---- arms the way this game builds them -------------------------------------------------------
    # Skyrim animators roll the upper arm and collar bone freely (120 degrees in one frame was seen):
    # Skyrim's twist bones hide it. Here the skin follows the arm bones directly, so a copied roll
    # wrings the shoulder and sleeve. The game's own clips bend the elbow as a pure hinge and keep the
    # collar bone free of roll; forearm turn (palm up or down) lives in the hand bone. So: take from
    # Skyrim only where the collar bone, upper arm and forearm POINT and how the hand is turned, and
    # work the roll out from the elbow hinge.
    def axis_angle(h, th):
        s = math.sin(th / 2)
        return [h[0] * s, h[1] * s, h[2] * s, math.cos(th / 2)]

    def hinge_of(node):
        """Axis the game turns this bone about (in the bone's rest frame) and the angles it uses."""
        rest_l = nodes[node].get("rotation", ID)
        ref, acc_ax, lo, hi, agree, cnt = None, [0.0, 0.0, 0.0], 0.0, 0.0, 0.0, 0
        for an in js["animations"]:
            for c in an["channels"]:
                if c["target"].get("node") != node or c["target"].get("path") != "rotation":
                    continue
                for q in read(an["samplers"][c["sampler"]]["output"]):
                    d = qmul(qconj(rest_l), list(q))
                    if d[3] < 0:
                        d = [-x for x in d]
                    s = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
                    ang = 2 * math.atan2(s, d[3])
                    if ang < 0.35:
                        continue
                    ax = [d[0] / s, d[1] / s, d[2] / s]
                    if ref is None:
                        ref = ax
                    dt = sum(ax[i] * ref[i] for i in range(3))
                    if dt < 0:
                        ax = [-x for x in ax]; ang = -ang; dt = -dt
                    acc_ax = [acc_ax[i] + ax[i] for i in range(3)]
                    lo, hi = min(lo, ang), max(hi, ang); agree += dt; cnt += 1
        h = unit(acc_ax)
        if -lo > hi:            # make bending the positive way
            h, lo, hi = [-x for x in h], -hi, -lo
        return h, lo, hi, (agree / cnt if cnt else 0.0), cnt

    arms = []
    for cs, ss in (("Left", "L"), ("Right", "R")):
        sh, ar, fo, ha = (names[cs + x] for x in ("Shoulder", "Arm", "ForeArm", "Hand"))
        h, lo, hi, agree, cnt = hinge_of(fo)
        print("  %s elbow hinge axis (%.2f %.2f %.2f), game bends it %.0f to %.0f deg, axis agreement %.3f over %d keys" % (
            cs, h[0], h[1], h[2], math.degrees(lo), math.degrees(hi), agree, cnt))
        a_ = unit(nodes[fo].get("translation", [1, 0, 0])); b_ = unit(nodes[ha].get("translation", [1, 0, 0]))
        rf = nodes[fo].get("rotation", ID)
        th0 = max((sum(a_[j] * qrot(qmul(rf, axis_angle(h, -1.5 + 0.005 * i)), b_)[j] for j in range(3)), -1.5 + 0.005 * i)
                  for i in range(601))[1]
        print("  %s arm is straight at %.0f deg on that hinge" % (cs, math.degrees(th0)))
        arms.append({"sh": sh, "ar": ar, "fo": fo, "ha": ha, "h": h, "lo": lo, "hi": hi, "th0": th0,
                     "a": unit(nodes[fo].get("translation", [1, 0, 0])), "b": unit(nodes[ha].get("translation", [1, 0, 0])),
                     "to_arm": unit(nodes[ar].get("translation", [1, 0, 0])),
                     "cl": sidx["NPC %s Clavicle" % ss], "ua": sidx["NPC %s UpperArm" % ss],
                     "fa": sidx["NPC %s Forearm" % ss], "hd": sidx["NPC %s Hand" % ss]})

    def roll_plan(seq):
        """Roll per key from the keys where the elbow shows it: no jumps of a full turn, straight
        moments bridged, a light smoothing; returns the plan and the largest step between keys."""
        n = len(seq); good = [i for i in range(n) if seq[i] is not None]
        if not good:
            return [0.0] * n, 0.0
        out = [0.0] * n; last = None; kept = []
        for i in good:
            p = seq[i]
            if last is not None:
                while p - out[last] > math.pi: p -= 2 * math.pi
                while p - out[last] < -math.pi: p += 2 * math.pi
                # no shoulder rolls 90 degrees in 1/30 s or winds past half a turn: a misread key
                if abs(p - out[last]) > 1.6 * (i - last) or abs(p) > 2.8:
                    seq[i] = None
                    continue
            out[i] = p; last = i; kept.append(i)
        good = kept
        for i in range(n):
            if seq[i] is None:
                lo = max((j for j in good if j < i), default=None); hi = min((j for j in good if j > i), default=None)
                if lo is None: out[i] = out[hi]
                elif hi is None: out[i] = out[lo]
                else: out[i] = out[lo] + (out[hi] - out[lo]) * (i - lo) / (hi - lo)
        for _ in range(2):
            out = [out[i] if i in (0, n - 1) else 0.25 * out[i - 1] + 0.5 * out[i] + 0.25 * out[i + 1] for i in range(n)]
        return out, max((abs(out[i] - out[i - 1]) for i in range(1, n)), default=0.0)

    def fix_arm(A, model, rot, pos, dir_s, plan, k):
        cl, ua, fa, hd = A["cl"], A["ua"], A["fa"], A["hd"]
        # collar bone: only its swing away from where it rests on the chest, no roll
        par = sk[cl]["parent"]
        rest_dir = qrot(rot[par], qrot(sk[cl]["rot"], sk[ua]["pos"][:3]))
        swing = arc(dir_s(rest_dir), dir_s(sub(pos[ua], pos[cl])))
        model[A["sh"]] = qmul(swing, qmul(model[parent[A["sh"]]], nodes[A["sh"]].get("rotation", ID)))
        # upper arm and forearm: directions from Skyrim, elbow as a hinge
        u = dir_s(sub(pos[fa], pos[ua])); f = dir_s(sub(pos[hd], pos[fa]))
        want = max(-1.0, min(1.0, sum(u[i] * f[i] for i in range(3))))
        rest_fo = nodes[A["fo"]].get("rotation", ID)
        # the same bend angle can be reached on both sides of the straight arm; only the side the
        # elbow really bends to is allowed, the other one would turn the upper arm half round
        best = None
        steps = 300
        for i in range(steps + 1):
            th = A["th0"] + 2.8 * i / steps
            g = qrot(qmul(rest_fo, axis_angle(A["h"], th)), A["b"])
            e = abs(sum(A["a"][j] * g[j] for j in range(3)) - want)
            if best is None or e < best[0] - 1e-9:
                best = (e, th, g)
        th, g = best[1], best[2]
        sn = math.sqrt(max(0.0, 1.0 - want * want))
        # m0 = upper arm aimed with the least roll under the collar bone. The elbow adds a roll about
        # the arm's own length (phi). A straight arm gives no roll at all, so the roll is first
        # collected for the whole clip (plan is None), bridged over the straight moments and evened
        # out, and only then used: otherwise the upper arm can spin half a turn between two keys.
        par_m = qmul(model[A["sh"]], nodes[A["ar"]].get("rotation", ID))
        m0 = qmul(arc(qrot(par_m, A["a"]), u), par_m)
        if plan is None:
            phi = None
            if sn > 0.26:
                d = qmul(frame_to_frame(A["a"], g, u, f), qconj(m0))
                phi = 2 * math.atan2(d[0] * u[0] + d[1] * u[1] + d[2] * u[2], d[3])
                phi = (phi + math.pi) % (2 * math.pi) - math.pi
            A["seq"].append(phi)
            return
        m = qmul(axis_angle(u, plan[k]), m0)
        model[A["ar"]] = m
        model[A["fo"]] = qmul(m, qmul(rest_fo, axis_angle(A["h"], th)))

    def dec(spec):
        # "file.hkx#0.2-0.9" = only that stretch of the clip, in seconds; the markers come along
        # "a.hkx~b.hkx" = b, eased out of the first pose of a (or of its stretch "a.hkx#0.8-1") over the first 0.2 s
        # "a.hkx~v.hkx#0.3*0.6~b.hkx" = the same, the ease curving toward the pose of v (as with ">", see below)
        if "~" in spec:
            parts = spec.split("~"); first, spec = parts[0], parts[-1]
            ha = dec(first); h = dec(spec); vp = []
            for v in parts[1:-1]:
                v, _, w = v.partition("*"); path, _, t0 = v.partition("#"); t0 = float(t0 or 0.0)
                vp.append((dec("%s#%g-%g" % (path, t0, t0 + 0.1))["tracks"], float(w or 1.0)))
            m = min(h["frames"] - 1, max(2, int(round(0.2 / h["frameDuration"]))))
            h["tracks"] = [list(t) for t in h["tracks"]]
            for i in range(min(len(ha["tracks"]), len(h["tracks"]))):
                p0, q0 = ha["tracks"][i][0]
                for j in range(m):
                    e = j / m; e = e * e * (3 - 2 * e); p1, q1 = h["tracks"][i][j]
                    mid = ([(p0[c] + p1[c]) / 2 for c in range(3)], slerp(q0, q1, 0.5))
                    pts = [(p0, q0)] + [([mid[0][c] + (tv[i][0][0][c] - mid[0][c]) * w for c in range(3)], slerp(mid[1], tv[i][0][1], w))
                                        for tv, w in vp if i < len(tv)] + [(p1, q1)]
                    while len(pts) > 1:
                        pts = [([x[0][c] + (y[0][c] - x[0][c]) * e for c in range(3)], slerp(x[1], y[1], e)) for x, y in zip(pts, pts[1:])]
                    h["tracks"][i][j] = pts[0]
            return h
        # "a.hkx#0-1.3@0.5" = its first pose stands still for 0.5 s before it plays (room for keep_start.py)
        spec, _, hold = spec.partition("@")
        path, _, rng = spec.partition("#")
        h = dict(hkx_spline.decode(path)); h["notes"] = hkx_notes.notes(path)
        if rng:
            fd = h["frameDuration"]; t0, t1 = (float(x) for x in rng.split("-"))
            f0 = max(0, int(round(t0 / fd))); f1 = min(h["frames"] - 1, int(round(t1 / fd)))
            h["tracks"] = [tr[f0:f1 + 1] for tr in h["tracks"]]
            h["frames"] = f1 - f0 + 1; h["duration"] = (f1 - f0) * fd
            h["notes"] = [(t - f0 * fd, x) for t, x in h["notes"] if f0 * fd - 1e-4 <= t <= f1 * fd + 1e-4]
        if hold:
            m = int(round(float(hold) / h["frameDuration"])); w = m * h["frameDuration"]
            h["tracks"] = [[tr[0]] * m + list(tr) for tr in h["tracks"]]
            h["frames"] += m; h["duration"] += w; h["notes"] = [(t + w, x) for t, x in h["notes"]]
        return h

    for clip, hkx in clip_map.items():
        a = next((x for x in js["animations"] if x.get("name") == clip), None)
        if a is None:
            print("clip not in the glb:", clip); continue
        dur = max((acc[s["input"]].get("max", [0])[0] for s in a["samplers"]), default=0)
        if ">" in hkx:
            # "a.hkx>b.hkx": a made-up clip that eases from the last pose of a into the first pose of b
            # (a recovery for packs that ship none: last slash back to the pack's idle)
            # "a.hkx+>b.hkx": all of a first, then the same ease, as long as a itself (a missed swing:
            # the slash followed by its recovery)
            # "a.hkx+0.6>b.hkx": the same with an ease of 0.6 s of the source's time
            # "a.hkx+0.6^0.2>b.hkx": the ease begins while the last 0.2 s of a still play (no standstill in between)
            # "a.hkx+0.8>v.hkx#0.3>b.hkx": the ease curves toward the pose of v at 0.3 s on its way, without
            # stopping there (a smooth curve with that pose as its pull point), e.g. to keep a blade outside the body
            sa, sb, sec = hkx_spline.split_ease(hkx); whole = sec is not None
            ha, hb = dec(sa), dec(sb)
            # "v.hkx#0.3*0.5": pull only half as hard (the pull point halfway between the straight path's middle and v)
            vp = []
            for v in hkx_spline.vias(hkx):
                v, _, w = v.partition("*")
                vp.append((dec(v if "-" in v.partition("#")[2] or "#" not in v else v + "-" + str(float(v.partition("#")[2]) + 0.1))["tracks"],
                           float(w or 1.0)))
            def ease(i, p0, q0, p1, q1, e):
                mid = ([(p0[c] + p1[c]) / 2 for c in range(3)], slerp(q0, q1, 0.5))
                pts = [(p0, q0)] + [([mid[0][c] + (tv[i][0][0][c] - mid[0][c]) * w for c in range(3)], slerp(mid[1], tv[i][0][1], w))
                                    for tv, w in vp if i < len(tv)] + [(p1, q1)]
                while len(pts) > 1:    # de Casteljau: through the first and last pose, pulled toward the ones between
                    pts = [([x[0][c] + (y[0][c] - x[0][c]) * e for c in range(3)], slerp(x[1], y[1], e)) for x, y in zip(pts, pts[1:])]
                return pts[0]
            F = (max(3, int(round(sec / ha["frameDuration"])) + 1) if sec else ha["frames"] + 1) if whole else 13
            tracks = []
            for i in range(min(len(ha["tracks"]), len(hb["tracks"]))):
                (p0, q0), (p1, q1) = ha["tracks"][i][-1], hb["tracks"][i][0]
                row = []
                for j in range(F):
                    e = j / (F - 1); e = e * e * (3 - 2 * e)
                    row.append(ease(i, p0, q0, p1, q1, e))
                tracks.append(list(ha["tracks"][i]) + row[1:] if whole else row)
            over = min(ha["frames"] - 2, int(round(hkx_spline.overlap(hkx) / ha["frameDuration"])))
            if whole and over > 0:
                A = ha["frames"]; total = A + F - 1; first = A - 1 - over; tracks = []
                for i in range(min(len(ha["tracks"]), len(hb["tracks"]))):
                    p1, q1 = hb["tracks"][i][0]; row = []
                    for j in range(total):
                        p0, q0 = ha["tracks"][i][min(j, A - 1)]; e = max(0.0, (j - first) / (total - 1 - first)); e = e * e * (3 - 2 * e)
                        row.append(ease(i, p0, q0, p1, q1, e))
                    tracks.append(row)
            if whole:
                F = len(tracks[0])
            hk = {"tracks": tracks, "frames": F, "duration": dur}
        else:
            hk = dec(hkx)
        tracks, F = hk["tracks"], hk["frames"]
        # "lengths" in the map: a clip may get a new length ("source" = the Skyrim clip's own). The whole
        # clip is retimed evenly at the end: every key of every bone, the constant tracks and the events.
        want = lengths.get(clip)
        if want is None and ">" not in hkx and F > 2:   # "*" names the length of every plain clip not listed
            want = lengths.get("*")
        new_dur = hk["duration"] if want == "source" else float(want) if want else dur
        if want == "source":    # MCO packs say how fast an attack should play ("...MCO_AttackSpeed|0.8")
            speed = next((float(x.rsplit("|", 1)[1]) for t, x in hk.get("notes", []) if "MCO_AttackSpeed|" in x), 1.0)
            new_dur /= speed
        n = max(2, int(round(new_dur * 60)) + 1)      # 30 a second lost the fastest part of a swing (blade up to 61 deg off)
        rows = {node: [] for node in order}
        hip_rows = []; report = []
        # the game's own keys of this clip, read before any channel is replaced
        orig = {}
        for c in a["channels"]:
            s = a["samplers"][c["sampler"]]
            orig[(c["target"]["node"], c["target"]["path"])] = ([x[0] for x in read(s["input"])], read(s["output"]))
        def g_rot(i, t):
            return samp(orig[(i, "rotation")], t, True) if (i, "rotation") in orig else nodes[i].get("rotation", ID)
        def g_pos(i, t):
            return samp(orig[(i, "translation")], t, False) if (i, "translation") in orig else nodes[i].get("translation", [0, 0, 0])
        def g_world(i, t):   # the game's pose of this clip, from the top of the skeleton
            if i in parent:
                pq, pp = g_world(parent[i], t)
                r = qrot(pq, g_pos(i, t))
                return qmul(pq, g_rot(i, t)), [pp[j] + r[j] for j in range(3)]
            return g_rot(i, t), g_pos(i, t)
        wl_rot, wl_pos, gap = [], [], []
        reach_gap = []; wr_rows = []; edge_sign = [0]
        for A in arms:
            A["seq"] = []; A["plan"] = None
        for pas, k in [(0, k) for k in range(n if fix_arms else 0)] + [(1, k) for k in range(n)]:
            if pas == 1 and k == 0 and fix_arms:
                for A in arms:
                    A["plan"], step = roll_plan(A["seq"])
                    report.append("%s upper arm roll %.0f to %.0f deg, at most %.0f deg between keys (elbow readable in %d of %d keys)" % (
                        nodes[A["ar"]]["name"], math.degrees(min(A["plan"])), math.degrees(max(A["plan"])), math.degrees(step),
                        sum(1 for x in A["seq"] if x is not None), n))
            u = k / (n - 1) * (F - 1)
            lo = min(int(u), F - 2) if F > 1 else 0
            fr = u - lo
            loc = []
            for i in range(len(sk)):
                if i < len(tracks):
                    p0, q0 = tracks[i][lo]; p1, q1 = tracks[i][min(lo + 1, F - 1)]
                    loc.append(([p0[j] + (p1[j] - p0[j]) * fr for j in range(3)], slerp(q0, q1, fr)))
                else:
                    loc.append(rest_loc[i])
            rot, pos = sk_model(loc)
            inv_root = qconj(rot[0])
            model = {}; mpos = {}
            for node in order:
                p = parent[node]
                if node in mapped:
                    si, rc, srest_inv = mapped[node]
                    d = qmul(qmul(inv_root, rot[si]), srest_inv)
                    model[node] = qmul(qmul(qmul(conv, d), qconj(conv)), rc)
                else:
                    model[node] = qmul(model[p], nodes[node].get("rotation", ID))
            if fix_arms:
                dir_s = lambda v: unit(qrot(conv, qrot(inv_root, v)))
                for arm in arms:
                    fix_arm(arm, model, rot, pos, dir_s, arm["plan"] if pas else None, k)
                if pas == 0:
                    continue
                # The sword. Skyrim's Weapon bone and this game's WeaponRight both have the blade along
                # their +Y; the cutting edge is Skyrim's -X or +X (its swords are two-edged, the clips
                # flip freely) and -Z here. Take the blade's direction from Skyrim and turn the edge to
                # the knuckle side of the hand, as a katana is held.
                t = dur * k / (n - 1)
                s_w, s_h = sidx["Weapon"], arms[1]["hd"]
                blade = dir_s(qrot(rot[s_w], [0.0, 1.0, 0.0]))
                edge = dir_s(qrot(rot[s_w], [-1.0, 0.0, 0.0]))
                knuck = dir_s(qrot(rot[s_h], sk[sidx["NPC R Finger20"]]["pos"][:3]))
                dk = sum(edge[j] * knuck[j] for j in range(3))
                if edge_sign[0] == 0 or dk * edge_sign[0] < -0.5:
                    edge_sign[0] = 1 if dk >= 0 else -1
                edge = [x * edge_sign[0] for x in edge]
                wr_q = frame_to_frame([0.0, 1.0, 0.0], [0.0, 0.0, -1.0], blade, edge)
                q = qnorm(qmul(qconj(model[RH]), wr_q))
                if wr_rows and sum(wr_rows[-1][j] * q[j] for j in range(4)) < 0:
                    q = [-x for x in q]
                wr_rows.append(q)
                if two_hands:
                    # The game holds a katana in both hands and, between attacks, pulls the left hand
                    # to the sword whatever the clip says (seen in game: the whole left arm yanked a
                    # metre to a sword that the one-handed Skyrim swing held far away). So the left
                    # hand goes where the game's own clip has it relative to the right hand, and the
                    # left arm is solved to reach it (elbow as a hinge, elbow side as converted).
                    A = arms[0]
                    def npos(node):
                        if node == hips:
                            return [0.0, 0.0, 0.0]
                        pp = npos(parent[node]); r = qrot(model[parent[node]], g_pos(node, t))
                        return [pp[j] + r[j] for j in range(3)]
                    # the left hand keeps its place on the hilt: as in the game's clip, seen from the sword
                    gq_r, gp_r = g_world(WR, t); gq_l, gp_l = g_world(LH, t)
                    tq = qmul(wr_q, qmul(qconj(gq_r), gq_l))
                    r = qrot(wr_q, qrot(qconj(gq_r), sub(gp_l, gp_r)))
                    rhp = npos(RH); S = npos(A["ar"]); hint = sub(npos(A["fo"]), S)
                    r2 = qrot(model[RH], g_pos(WR, t))
                    tp = [rhp[j] + r2[j] + r[j] for j in range(3)]
                    L1 = math.sqrt(sum(x * x for x in nodes[A["fo"]].get("translation", [1, 0, 0])))
                    L2 = math.sqrt(sum(x * x for x in nodes[A["ha"]].get("translation", [1, 0, 0])))
                    v = sub(tp, S); dist = math.sqrt(sum(x * x for x in v))
                    reach_gap.append(max(0.0, dist - (L1 + L2) * 0.995))
                    d = min(dist, (L1 + L2) * 0.995)
                    nrm = unit(v)
                    rest_fo = nodes[A["fo"]].get("rotation", ID)
                    best = None
                    for i in range(301):
                        th = A["th0"] + 2.8 * i / 300
                        g = qrot(qmul(rest_fo, axis_angle(A["h"], th)), A["b"])
                        c = [A["a"][j] * L1 + g[j] * L2 for j in range(3)]
                        e = abs(math.sqrt(sum(x * x for x in c)) - d)
                        if best is None or e < best[0] - 1e-9:
                            best = (e, th, c)
                    th, c = best[1], unit(best[2])
                    bend = math.sqrt(max(0.0, 1.0 - sum(c[j] * A["a"][j] for j in range(3)) ** 2))
                    side = sub(hint, [nrm[j] * sum(hint[i] * nrm[i] for i in range(3)) for j in range(3)])
                    if bend > 0.03 and math.sqrt(sum(x * x for x in side)) > 0.01:
                        m = frame_to_frame(c, A["a"], nrm, hint)
                    else:
                        m = qmul(arc(qrot(model[A["ar"]], c), nrm), model[A["ar"]])
                    model[A["ar"]] = m
                    model[A["fo"]] = qmul(m, qmul(rest_fo, axis_angle(A["h"], th)))
                    model[LH] = tq
                for node in order:      # bones that only hold their rest pose follow the corrected arms
                    if node not in mapped:
                        model[node] = qmul(model[parent[node]], nodes[node].get("rotation", ID))
            for node in order:
                p = parent[node]
                pm = model[p] if p in model else hp_rot
                q = qnorm(qmul(qconj(pm), model[node]))
                prev = rows[node][-1] if rows[node] else None
                if prev and sum(prev[i] * q[i] for i in range(4)) < 0:
                    q = [-x for x in q]
                rows[node].append(q)
            w = qrot(conv, qrot(inv_root, sub(pos[pelvis], pos[0])))
            w = [x * scale for x in w]
            hip_rows.append(qrot(qconj(hp_rot), w))
            if weapon_follow:
                t = dur * k / (n - 1)
                at = {hips: [0.0, 0.0, 0.0]}
                for node in order:
                    if node != hips:
                        r = qrot(model[parent[node]], g_pos(node, t))
                        at[node] = [at[parent[node]][j] + r[j] for j in range(3)]
                gq_r, gp_r = g_world(WR, t); gq_l, gp_l = g_world(WL, t)
                rel_q = qmul(qconj(gq_r), gq_l)                      # weapon bone of the left hand, seen from
                rel_p = qrot(qconj(gq_r), sub(gp_l, gp_r))          # the weapon bone of the right hand (game)
                nq_r = wr_q if fix_arms else qmul(model[RH], g_rot(WR, t))
                r = qrot(model[RH], g_pos(WR, t))
                np_r = [at[RH][j] + r[j] for j in range(3)]
                tq = qmul(nq_r, rel_q)
                r = qrot(nq_r, rel_p)
                tp = [np_r[j] + r[j] for j in range(3)]
                q = qnorm(qmul(qconj(model[LH]), tq))
                if wl_rot and sum(wl_rot[-1][j] * q[j] for j in range(4)) < 0:
                    q = [-x for x in q]
                wl_rot.append(q)
                wl_pos.append(qrot(qconj(model[LH]), sub(tp, at[LH])))
                gap.append(math.sqrt(sum(x * x for x in wl_pos[-1])))
            if k in (0, (n - 1) // 2, n - 1) and RH in model:   # where is the right hand compared with the hips?
                at = {hips: [0.0, 0.0, 0.0]}
                for node in order:
                    if node != hips:
                        r = qrot(model[parent[node]], nodes[node].get("translation", [0, 0, 0]))
                        at[node] = [at[parent[node]][j] + r[j] for j in range(3)]
                h = at[names["RightHand"]]
                sh = qrot(conv, qrot(inv_root, sub(pos[sidx["NPC R Hand"]], pos[pelvis])))
                report.append("t%d hand right/fwd/up cp (%.2f %.2f %.2f) skyrim (%.2f %.2f %.2f)" % (
                    k, sum(h[j] * right[j] for j in range(3)), sum(h[j] * fwd[j] for j in range(3)), sum(h[j] * up[j] for j in range(3)),
                    scale * sum(sh[j] * right[j] for j in range(3)), scale * sum(sh[j] * fwd[j] for j in range(3)), scale * sum(sh[j] * up[j] for j in range(3))))
        t_acc = add("f", [[dur * stamp * k / (n - 1)] for k in range(n)], "SCALAR")
        def put(node, path, out_acc):
            a["samplers"].append({"input": t_acc, "output": out_acc, "interpolation": "LINEAR"})
            si = len(a["samplers"]) - 1
            for ch in a["channels"]:
                if ch["target"].get("node") == node and ch["target"].get("path") == path:
                    ch["sampler"] = si; return
            a["channels"].append({"sampler": si, "target": {"node": node, "path": path}})
        # knees: in the game's own clips the lower leg only ever turns about its local Y axis (a hinge).
        # Keep that part of the converted rotation and hand the small rest to the foot, which so keeps
        # its direction in the world.
        if hinge_knees:
            worst = 0.0
            for side in ("Left", "Right"):
                kn, ft = names.get(side + "Leg"), names.get(side + "Foot")
                if kn not in rows or ft not in rows:
                    continue
                rest_k = nodes[kn].get("rotation", ID)
                for i, q in enumerate(rows[kn]):
                    r = qmul(qconj(rest_k), list(q))
                    l = math.sqrt(r[1] * r[1] + r[3] * r[3])
                    if l < 1e-6:
                        continue
                    worst = max(worst, math.degrees(2 * math.asin(min(1.0, math.sqrt(r[0] * r[0] + r[2] * r[2])))))
                    q2 = qmul(rest_k, [0.0, r[1] / l, 0.0, r[3] / l])
                    rows[ft][i] = tuple(qmul(qconj(q2), qmul(list(q), list(rows[ft][i]))))
                    rows[kn][i] = tuple(q2)
            report.append("knees made hinges (the most taken off a knee: %.1f deg)" % worst)
        for node in order:
            put(node, "rotation", add("4f", rows[node], "VEC4"))
        put(hips, "translation", add("3f", hip_rows, "VEC3"))
        if wr_rows:
            put(WR, "rotation", add("4f", wr_rows, "VEC4"))
        if weapon_follow:
            put(WL, "rotation", add("4f", wl_rot, "VEC4"))
            put(WL, "translation", add("3f", wl_pos, "VEC3"))
            report.append("weapon bone of the left hand now sits %.2f to %.2f m from that hand" % (min(gap), max(gap)))
        if reach_gap:
            report.append("left hand on the sword: out of the arm's reach in %d of %d keys, by at most %.2f m" % (
                sum(1 for x in reach_gap if x > 0.005), len(reach_gap), max(reach_gap)))
        if dur > 0 and abs(new_dur - dur) > 1e-4:
            kt = new_dur / dur
            for ai in {s["input"] for s in a["samplers"]}:
                A_ = acc[ai]; v = views[A_["bufferView"]]
                off = v.get("byteOffset", 0) + A_.get("byteOffset", 0)
                st = v.get("byteStride", 4)
                ts = [struct.unpack_from("<f", binc, off + i * st)[0] * kt for i in range(A_["count"])]
                for i, t in enumerate(ts):
                    struct.pack_into("<f", binc, off + i * st, t)
                A_["min"], A_["max"] = [min(ts)], [max(ts)]
            ex = a.get("extras") or {}
            for key in ("constTrackKeys", "trackKeys"):
                for e in ex.get(key) or []:
                    if isinstance(e, dict) and "time" in e:
                        e["time"] *= kt
            for e in ex.get("animEvents") or []:
                if isinstance(e, dict):
                    s0 = e.get("startFrame") or 0; d0 = e.get("durationInFrames") or 0
                    e["startFrame"] = int(round(s0 * kt))
                    e["durationInFrames"] = int(round((s0 + d0) * kt)) - e["startFrame"]
            report.append("retimed from %.2f s to %.2f s (keys, constant tracks and events alike)" % (dur, new_dur))
        # the Skyrim clip's own markers say when the blade lands (HitFrame) and when it whooshes
        # (weaponSwing): the game's attack window (Phase startup / loop) and whoosh sounds move there
        sa, sb, sec = hkx_spline.split_ease(hkx); src_hkx = sa if sb is None or sec is not None else None
        ex = a.get("extras") or {}
        if src_hkx and isinstance(ex.get("animEvents"), list):
            sn = dec(src_hkx)["notes"]
            sdur = dec(src_hkx)["duration"] if sb else hk["duration"]
            part = (dec(src_hkx)["frames"] - 1) / float(F - 1) if sb else 1.0
            total = int(round(new_dur * 30))
            def fr(t):
                return max(0, min(total, int(round(t / sdur * part * new_dur * 30)))) if sdur > 0 else 0
            first = blows.get(clip, 0)      # "blows": {clip: 1} = the damage belongs to the second blade swing
            hits = [fr(t) for t, x in sn if x == "HitFrame"][first:]
            swings = [fr(t) for t, x in sn if x == "weaponSwing"]
            evs = ex["animEvents"]
            ph = {e.get("eventName"): e for e in evs if isinstance(e, dict) and e.get("type") == "Phase"}
            if hits and "startup" in ph and "loop" in ph:
                # How a fight uses the phases (2.51 scripts and TweakDB, logged in a fight 12-15): an NPC
                # attack lasts as long as the clip's startup and loop phases (useDurationFromAnimSlot), and its
                # one damage comes attackTime into the loop: 0.05 s for the Tyger Claws katana man, 0.16 s for
                # other attackers. A loop shorter than attackTime ends without any damage, and what comes after
                # the loop is cut off. So: loop from 0.10 s before the blow (between the two) to the clip's end.
                lo = ph["loop"]
                blow = fr([t for t, x in sn if x == "HitFrame"][first] + 0.045)    # the blade is fastest just after Skyrim's marker
                st = max(2, min(blow - 3, total - 6))
                en = total if "recover" not in ph else min(total, max(st + 6, hits[-1] + 4))
                ph["startup"]["startFrame"] = 0; ph["startup"]["durationInFrames"] = st
                lo["startFrame"] = st; lo["durationInFrames"] = en - st
                if "recover" in ph:
                    ph["recover"]["startFrame"] = en; ph["recover"]["durationInFrames"] = total - en
                report.append("attack window set for the blow at frame %d of %d: loop from %d, %d frames long%s" % (
                    blow, total, st, en - st, "" if en - st >= 6 else "  <-- TOO SHORT, no damage"))
            wh = [e for e in evs if isinstance(e, dict) and e.get("type") == "Sound" and "whoosh" in str(e.get("eventName"))]
            if swings and wh:
                for e in wh[len(swings):]:
                    evs.remove(e)
                for i, s_ in enumerate(swings):
                    if i < len(wh):
                        wh[i]["startFrame"] = s_
                    else:
                        e = dict(wh[-1]); e["startFrame"] = s_; evs.append(e)
                report.append("whoosh sound at frame " + ", ".join(str(s_) for s_ in swings))
        print("%s <- %s: %.2fs, %d keys from %d Skyrim frames (%.2fs)" % (clip, os.path.basename(hkx), dur, n, F, hk["duration"]))
        for r in report:
            print("   " + r)

    js["buffers"][0]["byteLength"] = len(binc)
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((4 - len(jb) % 4) % 4)
    bb = bytes(binc) + b"\0" * ((4 - len(binc) % 4) % 4)
    js_len = len(jb)
    with open(dst, "wb") as fo:
        fo.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + js_len + 8 + len(bb)))
        fo.write(struct.pack("<II", js_len, 0x4E4F534A)); fo.write(jb)
        fo.write(struct.pack("<II", len(bb), 0x004E4942)); fo.write(bb)

if __name__ == "__main__":
    main()
