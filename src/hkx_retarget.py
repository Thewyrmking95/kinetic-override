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
    clip_map = json.load(open(map_path, encoding="utf-8"))["clips"]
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

    for clip, hkx in clip_map.items():
        a = next((x for x in js["animations"] if x.get("name") == clip), None)
        if a is None:
            print("clip not in the glb:", clip); continue
        dur = max((acc[s["input"]].get("max", [0])[0] for s in a["samplers"]), default=0)
        hk = hkx_spline.decode(hkx)
        tracks, F = hk["tracks"], hk["frames"]
        n = max(2, int(round(dur * 30)) + 1)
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
        for k in range(n):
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
                nq_r = qmul(model[RH], g_rot(WR, t))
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
        for node in order:
            put(node, "rotation", add("4f", rows[node], "VEC4"))
        put(hips, "translation", add("3f", hip_rows, "VEC3"))
        if weapon_follow:
            put(WL, "rotation", add("4f", wl_rot, "VEC4"))
            put(WL, "translation", add("3f", wl_pos, "VEC3"))
            report.append("weapon bone of the left hand now sits %.2f to %.2f m from that hand" % (min(gap), max(gap)))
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
