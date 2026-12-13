"""Print where animated 'root' components live in an .ent.json and their set lists."""
import json, sys

def val(x):
    return x.get("$value") if isinstance(x, dict) else x

def find(o, path, out):
    if isinstance(o, dict):
        if o.get("$type") == "entAnimatedComponent" and val(o.get("name")) == "root":
            out.append((path, o))
        for k, v in o.items():
            find(v, path + "/" + k, out)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            find(v, path + f"[{i}]", out)

d = json.load(open(sys.argv[1], encoding="utf-8"))
out = []
find(d, "", out)
for p, c in out:
    print("PATH", p)
first = out[0][1]
gp = first["animations"]["gameplay"]
print("gameplay type", type(gp).__name__, "n", len(gp))
print(json.dumps(gp[0], indent=1))
if "--list" in sys.argv:
    for e in gp:
        print(e.get("priority"), val(e["animSet"]["DepotPath"]), [val(v) for v in e.get("variableNames", [])])
print("top keys", list(d.keys()), list(d["Data"].keys()) if "Data" in d else "")
rc = d["Data"]["RootChunk"]
print("root keys", list(rc.keys()))
