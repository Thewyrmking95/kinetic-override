"""Compare two WolvenKit .anims.json files: rig, clip names and per-clip buffer layout.

usage: anims_compare.py original.anims.json edited.anims.json
Reports clips whose buffer type, joint count, track count, frame count or
duration differ. Used to check that an imported set still matches the original.
"""
import json, sys
from collections import Counter

def val(x):
    return x.get("$value") if isinstance(x, dict) and "$value" in x else x

def clips(path):
    d = json.load(open(path, encoding="utf-8"))
    rc = d["Data"]["RootChunk"]
    rig = val(rc.get("rig", {}).get("DepotPath"))
    out = {}
    for e in rc.get("animations", []):
        a = e["Data"]["animation"]["Data"]
        buf = a["animBuffer"]["Data"]
        out[val(a["name"])] = {
            "type": buf.get("$type"),
            "joints": buf.get("numJoints"),
            "tracks": buf.get("numTracks"),
            "extraJoints": buf.get("numExtraJoints"),
            "extraTracks": buf.get("numExtraTracks"),
            "frames": buf.get("numFrames"),
            "duration": round(buf.get("duration") or a.get("duration") or 0, 4),
            "animType": a.get("animationType"),
            "motion": (a.get("motionExtraction") or {}).get("Data", {}).get("$type") if a.get("motionExtraction") else None,
        }
    return rig, out, list(rc.keys())

ra, a, ka = clips(sys.argv[1])
rb, b, kb = clips(sys.argv[2])
print("rig A", ra); print("rig B", rb)
print("root keys differ", set(ka) ^ set(kb))
print("clips A", len(a), "B", len(b), "only A", sorted(set(a) - set(b))[:10], "only B", sorted(set(b) - set(a))[:10])
print("types A", Counter(c["type"] for c in a.values())); print("types B", Counter(c["type"] for c in b.values()))
diff = Counter(); shown = 0
for n in a:
    if n in b:
        for k in a[n]:
            if a[n][k] != b[n][k]:
                diff[k] += 1
                if shown < 12:
                    shown += 1; print("DIFF", n, k, a[n][k], "->", b[n][k])
print("field diffs", dict(diff))
