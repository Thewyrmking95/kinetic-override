"""Make an unmistakable probe edit of a WolvenKit .anims.glb.

For each named bone, post-multiplies every rotation key in every animation by a
fixed swing about an axis perpendicular to the bone (taken from the child's rest
offset), so the limb visibly sticks out whatever the local axis convention is.
Only the binary buffer changes; JSON (names, extras) stays byte-identical.

An argument of the form Bone@dx,dy,dz instead adds that offset (metres, in the
bone's parent space) to every translation key of the bone; children:Bone@dx,dy,dz
does that for every direct child of Bone (moves a whole rig, controls included).

usage: glb_probe_edit.py in.glb out.glb [degrees] [Bone:Child | Bone@dx,dy,dz ...]
"""
import json, math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_info import load

def norm(v):
    l = math.sqrt(sum(x * x for x in v))
    return [x / l for x in v]

def cross(a, b):
    return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]

def qmul(a, b):  # xyzw
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return [aw*bx + ax*bw + ay*bz - az*by,
            aw*by - ax*bz + ay*bw + az*bx,
            aw*bz + ax*by - ay*bx + az*bw,
            aw*bw - ax*bx - ay*by - az*bz]

def main():
    src, dst = sys.argv[1], sys.argv[2]
    deg = float(sys.argv[3]) if len(sys.argv) > 3 else 80.0
    args = sys.argv[4:] or ["LeftArm:LeftForeArm", "RightArm:RightForeArm"]
    pairs = [a for a in args if "@" not in a]
    shifts = [a for a in args if "@" in a]
    js, binc = load(src)
    binc = bytearray(binc)
    names = {n.get("name"): i for i, n in enumerate(js["nodes"])}
    deltas = {}
    for p in pairs:
        bone, child = p.split(":")
        t = js["nodes"][names[child]].get("translation", [0, 1, 0])
        axis = norm(t)
        ref = [0, 0, 1] if abs(axis[2]) < 0.9 else [1, 0, 0]
        perp = norm(cross(axis, ref))
        h = math.radians(deg) / 2
        deltas[names[bone]] = [perp[0]*math.sin(h), perp[1]*math.sin(h), perp[2]*math.sin(h), math.cos(h)]
        print(bone, "child offset", [round(x, 3) for x in t], "swing axis", [round(x, 3) for x in perp])
    done = set()
    nkeys = 0
    for a in js["animations"]:
        for ch in a["channels"]:
            tgt = ch["target"]
            if tgt.get("path") != "rotation" or tgt.get("node") not in deltas:
                continue
            acc_i = a["samplers"][ch["sampler"]]["output"]
            if acc_i in done:
                continue
            done.add(acc_i)
            acc = js["accessors"][acc_i]
            assert acc["componentType"] == 5126 and acc["type"] == "VEC4", acc
            bv = js["bufferViews"][acc["bufferView"]]
            stride = bv.get("byteStride", 16)
            base = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
            d = deltas[tgt["node"]]
            vals = []
            for k in range(acc["count"]):
                o = base + k * stride
                q = list(struct.unpack_from("<4f", binc, o))
                struct.pack_into("<4f", binc, o, *qmul(q, d))
                vals.append(struct.unpack_from("<4f", binc, o))  # float32-rounded
                nkeys += 1
            if "min" in acc:
                acc["min"] = [min(v[i] for v in vals) for i in range(4)]
            if "max" in acc:
                acc["max"] = [max(v[i] for v in vals) for i in range(4)]
    print("edited accessors", len(done), "keys", nkeys)
    offsets = {}
    for s in shifts:
        bone, vec = s.split("@")
        d = [float(x) for x in vec.split(",")]
        if bone.startswith("children:"):
            for c in js["nodes"][names[bone[9:]]].get("children", []):
                offsets[c] = d
        else:
            offsets[names[bone]] = d
    tdone = set()
    tkeys = 0
    for a in js["animations"]:
        for ch in a["channels"]:
            tgt = ch["target"]
            if tgt.get("path") != "translation" or tgt.get("node") not in offsets:
                continue
            acc_i = a["samplers"][ch["sampler"]]["output"]
            if acc_i in tdone:
                continue
            tdone.add(acc_i)
            acc = js["accessors"][acc_i]
            assert acc["componentType"] == 5126 and acc["type"] == "VEC3", acc
            bv = js["bufferViews"][acc["bufferView"]]
            stride = bv.get("byteStride", 12)
            base = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
            d = offsets[tgt["node"]]
            vals = []
            for k in range(acc["count"]):
                o = base + k * stride
                v = struct.unpack_from("<3f", binc, o)
                struct.pack_into("<3f", binc, o, v[0] + d[0], v[1] + d[1], v[2] + d[2])
                vals.append(struct.unpack_from("<3f", binc, o))
                tkeys += 1
            if "min" in acc:
                acc["min"] = [min(v[i] for v in vals) for i in range(3)]
            if "max" in acc:
                acc["max"] = [max(v[i] for v in vals) for i in range(3)]
    if shifts:
        print("edited translation accessors", len(tdone), "keys", tkeys)
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((4 - len(jb) % 4) % 4)
    bb = bytes(binc) + b"\0" * ((4 - len(binc) % 4) % 4)
    total = 12 + 8 + len(jb) + 8 + len(bb)
    with open(dst, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(jb), 0x4E4F534A)); f.write(jb)
        f.write(struct.pack("<II", len(bb), 0x004E4942)); f.write(bb)

main()
