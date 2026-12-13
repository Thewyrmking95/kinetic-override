"""Print first rotation key of a bone in a clip: glb_key.py file.glb clip bone"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_info import load

js, binc = load(sys.argv[1])
clip, bone = sys.argv[2], sys.argv[3]
node = next(i for i, n in enumerate(js["nodes"]) if n.get("name") == bone)
a = next(x for x in js["animations"] if x.get("name") == clip)
for ch in a["channels"]:
    if ch["target"].get("node") == node and ch["target"]["path"] == "rotation":
        acc = js["accessors"][a["samplers"][ch["sampler"]]["output"]]
        bv = js["bufferViews"][acc["bufferView"]]
        off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        q = struct.unpack_from("<4f", binc, off)
        print(os.path.basename(sys.argv[1]), clip, bone, "keys", acc["count"], [round(x, 3) for x in q])
