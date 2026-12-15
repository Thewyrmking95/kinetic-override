"""List the clip names of WolvenKit .anims.json files and compare them with a base set.

usage: anims_clips.py base.anims.json other.anims.json [...]
For each other set: clip count, how many names also exist in the base set,
the names the base set does not have, and durations of a few key clips.
"""
import json, sys, os

def val(x):
    return x.get("$value") if isinstance(x, dict) and "$value" in x else x

def clips(path):
    d = json.load(open(path, encoding="utf-8"))
    rc = d["Data"]["RootChunk"]
    out = {}
    for e in rc.get("animations", []):
        a = e["Data"]["animation"]["Data"]
        buf = a["animBuffer"]["Data"]
        out[val(a["name"])] = (round(buf.get("duration") or a.get("duration") or 0, 2),
                               a.get("animationType"), buf.get("numJoints"))
    return val(rc.get("rig", {}).get("DepotPath")), out

rig0, base = clips(sys.argv[1])
print("BASE", os.path.basename(sys.argv[1]), len(base), "clips, rig", rig0)
print("  names:", " ".join(sorted(base)))
for p in sys.argv[2:]:
    rig, c = clips(p)
    shared = sorted(set(c) & set(base))
    extra = sorted(set(c) - set(base))
    print()
    print(os.path.basename(p), len(c), "clips, shared with base", len(shared), ", not in base", len(extra), ", same rig", rig == rig0)
    print("  shared:", " ".join("%s(%s/%s)" % (n, c[n][0], base[n][0]) for n in shared))
    print("  extra :", " ".join(extra))
