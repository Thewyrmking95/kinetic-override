"""Show, per clip of a WolvenKit .anims.glb, how many rotation keys chosen bones have.

usage: glb_keys.py file.glb Bone [Bone ...]     (add -bones to list every node name)
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_info import load

js, _ = load(sys.argv[1])
bones = [a for a in sys.argv[2:] if not a.startswith("-")]
names = {n.get("name"): i for i, n in enumerate(js["nodes"])}
if "-bones" in sys.argv:
    print(" ".join(n.get("name", "?") for n in js["nodes"]))
ids = {names[b]: b for b in bones if b in names}
print("missing:", [b for b in bones if b not in names])
for a in js["animations"]:
    acc = js["accessors"]
    dur = max((acc[s["input"]].get("max", [0])[0] for s in a["samplers"]), default=0)
    got = {}
    for ch in a["channels"]:
        t = ch["target"]
        if t.get("path") == "rotation" and t.get("node") in ids:
            got[ids[t["node"]]] = acc[a["samplers"][ch["sampler"]]["output"]]["count"]
    ex = a.get("extras") or {}
    kind = ex.get("animationType") if isinstance(ex, dict) else ""
    print(f'{a.get("name"):38s} {dur:5.2f}s {str(kind):10s} ' + " ".join(f"{b}={got.get(b, 0)}" for b in bones))
