"""Print where chosen joints sit (model space, metres) at a time of one clip of an .anims.glb.

A quick check of an authored set without the game: feet still on the floor, head and
hands where expected. Uses the nearest key at or before the time for every channel.

usage: glb_pose.py file.glb clip time Joint [Joint ...]
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_info import load
from glb_author import qmul, qrot

js, binc = load(sys.argv[1])
clip, when, joints = sys.argv[2], float(sys.argv[3]), sys.argv[4:]
nodes = js["nodes"]; acc = js["accessors"]
names = {n.get("name"): i for i, n in enumerate(nodes)}
parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
rot = {i: n.get("rotation", [0, 0, 0, 1]) for i, n in enumerate(nodes)}
tr = {i: n.get("translation", [0, 0, 0]) for i, n in enumerate(nodes)}

def read(acc_i, n, k):
    a = acc[acc_i]; bv = js["bufferViews"][a["bufferView"]]
    base = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    return list(struct.unpack_from("<%df" % n, binc, base + k * bv.get("byteStride", 4 * n)))

anim = next(a for a in js["animations"] if a.get("name") == clip)
for ch in anim["channels"]:
    s = anim["samplers"][ch["sampler"]]
    count = acc[s["input"]]["count"]
    k = 0
    while k + 1 < count and read(s["input"], 1, k + 1)[0] <= when:
        k += 1
    path, node = ch["target"].get("path"), ch["target"].get("node")
    if path == "rotation": rot[node] = read(s["output"], 4, k)
    elif path == "translation": tr[node] = read(s["output"], 3, k)

def world(i):
    if i not in parent:
        return rot[i], tr[i]
    pq, pt = world(parent[i])
    r = qrot(pq, tr[i])
    return qmul(pq, rot[i]), [pt[k] + r[k] for k in range(3)]

print(clip, "t=%.2f" % when, "  ".join("%s(%.2f %.2f %.2f)" % ((j,) + tuple(world(names[j])[1])) for j in joints))
