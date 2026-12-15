"""Author motion on top of the clips of a WolvenKit .anims.glb from a small recipe.

Unlike glb_probe_edit.py (one fixed pose for every key), each rotation key gets an
angle that can change over the clip: deg + sway * sin(cycles * 2 pi * t / duration + phase).
Axes are named in character terms and worked out from the skeleton itself:
  pitch = lean forward (+) or back (-), roll = tilt to the side, yaw = turn.
A bone's angles are turns in model space compared with the original clip, whatever
its parents do: unlisted bones follow their parent, and a listed bone with 0 keeps
its original direction (a head that stays level on a leaning torso).
Additive clips are left alone. Only the binary buffer and accessor min/max change.
Add "nosway" after the recipe to apply the pose without the motion over time.
Check the result without the game with glb_pose.py.

usage: glb_author.py in.glb out.glb recipe.json
recipe: { "period": 1.3,                      target seconds per sway cycle
          "hips": [forward_m, up_m],          added to every Hips translation key
          "bones": { "Spine": [ ["pitch", 12], ["roll", 0, 5, 0] ], ... } }
          each term: [axis, deg, sway_deg (optional), phase_deg (optional)]
"""
import json, math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_info import load

def qmul(a, b):  # xyzw
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return [aw*bx + ax*bw + ay*bz - az*by, aw*by - ax*bz + ay*bw + az*bx,
            aw*bz + ax*by - ay*bx + az*bw, aw*bw - ax*bx - ay*by - az*bz]

def qconj(q):
    return [-q[0], -q[1], -q[2], q[3]]

def qrot(q, v):
    r = qmul(qmul(q, [v[0], v[1], v[2], 0.0]), qconj(q))
    return r[:3]

def axis_angle(axis, deg):
    h = math.radians(deg) / 2
    s = math.sin(h)
    return [axis[0]*s, axis[1]*s, axis[2]*s, math.cos(h)]

def cross(a, b):
    return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]

def snap(v):
    i = max(range(3), key=lambda k: abs(v[k]))
    out = [0.0, 0.0, 0.0]
    out[i] = 1.0 if v[i] > 0 else -1.0
    return out

def main():
    src, dst, recipe_path = sys.argv[1:4]
    recipe = json.load(open(recipe_path, encoding="utf-8"))
    js, binc = load(src)
    binc = bytearray(binc)
    nodes = js["nodes"]
    names = {n.get("name"): i for i, n in enumerate(nodes)}
    parent = {}
    for i, n in enumerate(nodes):
        for c in n.get("children", []):
            parent[c] = i

    world = {}
    def rest(i):  # world rest rotation and position of a node
        if i in world:
            return world[i]
        q = nodes[i].get("rotation", [0, 0, 0, 1]); t = nodes[i].get("translation", [0, 0, 0])
        if i in parent:
            pq, pt = rest(parent[i])
            r = qrot(pq, t)
            world[i] = (qmul(pq, q), [pt[k] + r[k] for k in range(3)])
        else:
            world[i] = (q, t)
        return world[i]

    hips, head = rest(names["Hips"])[1], rest(names["Head"])[1]
    toe, heel = rest(names["LeftToeBase"])[1], rest(names["LeftHeel"])[1]
    up = snap([head[k] - hips[k] for k in range(3)])
    fwd_raw = [toe[k] - heel[k] for k in range(3)]
    fwd = snap([fwd_raw[k] * (1 - abs(up[k])) for k in range(3)])
    axes = {"pitch": cross(up, fwd), "roll": fwd, "yaw": up}
    print("up", up, "forward", fwd, "pitch axis", axes["pitch"])
    for side in ("Left", "Right"):
        thigh = nodes[names[side + "Leg"]].get("translation", [0, 0, 0])
        shin = nodes[names[side + "Foot"]].get("translation", [0, 0, 0])
        print(side, "thigh %.3f m, shin %.3f m" % (math.sqrt(sum(x*x for x in thigh)), math.sqrt(sum(x*x for x in shin))))

    terms = {}
    for bone, tl in recipe.get("bones", {}).items():
        # A bone's terms say how far it is turned IN MODEL SPACE compared with the
        # original clip. Bones not listed follow their parent; a listed bone with
        # [["pitch", 0]] keeps its original direction (head and arms stay level
        # while the torso leans).
        terms[names[bone]] = [(axes[t[0]], float(t[1]), float(t[2]) if len(t) > 2 else 0.0,
                               math.radians(float(t[3])) if len(t) > 3 else 0.0) for t in tl]
    orig = bytes(binc)

    def slerp(a, b, u):
        dot = sum(a[i] * b[i] for i in range(4))
        if dot < 0:
            b = [-x for x in b]; dot = -dot
        if dot > 0.9995:
            q = [a[i] + (b[i] - a[i]) * u for i in range(4)]
        else:
            th = math.acos(dot); s = math.sin(th)
            wa, wb = math.sin((1 - u) * th) / s, math.sin(u * th) / s
            q = [a[i] * wa + b[i] * wb for i in range(4)]
        l = math.sqrt(sum(x * x for x in q))
        return [x / l for x in q]

    acc = js["accessors"]
    def floats(acc_i, n):
        a = acc[acc_i]
        bv = js["bufferViews"][a["bufferView"]]
        stride = bv.get("byteStride", 4 * n)
        base = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        return a, base, stride

    hip_shift = None
    if "hips" in recipe:
        f, u = recipe["hips"]
        w = [fwd[k] * f + up[k] * u for k in range(3)]
        pq = rest(parent[names["Hips"]])[0]
        hip_shift = qrot(qconj(pq), w)
        print("hips shift in parent space", [round(x, 3) for x in hip_shift])

    done = set(); clips = 0; skipped = []; nrot = 0; ntr = 0
    period = float(recipe.get("period", 1.3))
    if "nosway" in sys.argv[4:]:   # same pose, no motion over time
        terms = {i: [(a, d, 0.0, p) for a, d, s, p in tl] for i, tl in terms.items()}
    for a in js["animations"]:
        ex = a.get("extras") or {}
        kind = ex.get("animationType", "Normal") if isinstance(ex, dict) else "Normal"
        if kind != "Normal":
            skipped.append(a.get("name")); continue
        dur = max((acc[s["input"]].get("max", [0])[0] for s in a["samplers"]), default=0)
        cycles = round(dur / period) if dur > 0 else 0   # whole cycles, so loops stay seamless
        clips += 1
        # the clip's ORIGINAL rotation keys per node, to work out model-space directions
        keys = {}
        for ch in a["channels"]:
            if ch["target"].get("path") != "rotation":
                continue
            smp = a["samplers"][ch["sampler"]]
            ia, ibase, istride = floats(smp["input"], 1)
            oa, obase, ostride = floats(smp["output"], 4)
            keys[ch["target"]["node"]] = (
                [struct.unpack_from("<f", orig, ibase + k * istride)[0] for k in range(ia["count"])],
                [list(struct.unpack_from("<4f", orig, obase + k * ostride)) for k in range(oa["count"])])

        def local(node, t):
            if node not in keys:
                return nodes[node].get("rotation", [0, 0, 0, 1])
            ts, qs = keys[node]
            if t <= ts[0]: return qs[0]
            if t >= ts[-1]: return qs[-1]
            lo, hi = 0, len(ts) - 1
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if ts[mid] <= t: lo = mid
                else: hi = mid
            span = ts[hi] - ts[lo]
            return slerp(qs[lo], qs[hi], (t - ts[lo]) / span if span > 0 else 0.0)

        def model(node, t):   # original model-space rotation
            q = local(node, t)
            return qmul(model(parent[node], t), q) if node in parent else q

        def turn(node, t):    # wanted model-space turn of this bone at time t
            while node not in terms:
                if node not in parent:
                    return [0.0, 0.0, 0.0, 1.0]
                node = parent[node]
            q = [0.0, 0.0, 0.0, 1.0]
            for axis, deg, sway, phase in terms[node]:
                ang = deg
                if sway and cycles and dur > 0:
                    ang += sway * math.sin(cycles * 2 * math.pi * t / dur + phase)
                q = qmul(axis_angle(axis, ang), q)
            return q

        for ch in a["channels"]:
            tgt = ch["target"]; node = tgt.get("node"); smp = a["samplers"][ch["sampler"]]
            out_i = smp["output"]
            if out_i in done:
                continue
            if tgt.get("path") == "rotation" and node in terms:
                done.add(out_i)
                oa, obase, ostride = floats(out_i, 4)
                ia, ibase, istride = floats(smp["input"], 1)
                assert oa["componentType"] == 5126 and oa["type"] == "VEC4" and ia["count"] == oa["count"]
                vals = []
                for k in range(oa["count"]):
                    t = struct.unpack_from("<f", binc, ibase + k * istride)[0]
                    q = list(struct.unpack_from("<4f", binc, obase + k * ostride))
                    # new local = P^-1 (turn_parent^-1 turn_bone) P * key, with P the
                    # parent's original model-space rotation at this time
                    p = parent[node]
                    pw = model(p, t)
                    rel = qmul(qconj(turn(p, t)), turn(node, t))
                    q = qmul(qmul(qmul(qconj(pw), rel), pw), q)
                    struct.pack_into("<4f", binc, obase + k * ostride, *q)
                    vals.append(struct.unpack_from("<4f", binc, obase + k * ostride)); nrot += 1
                if "min" in oa: oa["min"] = [min(v[i] for v in vals) for i in range(4)]
                if "max" in oa: oa["max"] = [max(v[i] for v in vals) for i in range(4)]
            elif tgt.get("path") == "translation" and hip_shift and node == names["Hips"]:
                done.add(out_i)
                oa, obase, ostride = floats(out_i, 3)
                assert oa["componentType"] == 5126 and oa["type"] == "VEC3"
                vals = []
                for k in range(oa["count"]):
                    v = struct.unpack_from("<3f", binc, obase + k * ostride)
                    struct.pack_into("<3f", binc, obase + k * ostride, *[v[i] + hip_shift[i] for i in range(3)])
                    vals.append(struct.unpack_from("<3f", binc, obase + k * ostride)); ntr += 1
                if "min" in oa: oa["min"] = [min(v[i] for v in vals) for i in range(3)]
                if "max" in oa: oa["max"] = [max(v[i] for v in vals) for i in range(3)]
    print("clips edited", clips, "rotation keys", nrot, "hips keys", ntr, "skipped (additive)", skipped)

    # stamp=1.01 stretches every clip's key times by that factor. The clips then have
    # lengths no game set has, so a clip-length lookup can name this set exactly.
    stamp = next((float(x[6:]) for x in sys.argv[4:] if x.startswith("stamp=")), 1.0)
    if stamp != 1.0:
        seen = set()
        for a in js["animations"]:
            for s in a["samplers"]:
                i = s["input"]
                if i in seen:
                    continue
                seen.add(i)
                ia, ibase, istride = floats(i, 1)
                ts = []
                for k in range(ia["count"]):
                    t = struct.unpack_from("<f", binc, ibase + k * istride)[0] * stamp
                    struct.pack_into("<f", binc, ibase + k * istride, t)
                    ts.append(struct.unpack_from("<f", binc, ibase + k * istride)[0])
                if "min" in ia: ia["min"] = [min(ts)]
                if "max" in ia: ia["max"] = [max(ts)]
        print("stamped", len(seen), "time tracks by", stamp)

    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((4 - len(jb) % 4) % 4)
    bb = bytes(binc) + b"\0" * ((4 - len(binc) % 4) % 4)
    with open(dst, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(jb) + 8 + len(bb)))
        f.write(struct.pack("<II", len(jb), 0x4E4F534A)); f.write(jb)
        f.write(struct.pack("<II", len(bb), 0x004E4942)); f.write(bb)

if __name__ == "__main__":
    main()
