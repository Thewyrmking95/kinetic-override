"""Probe v6: graded edits to the root animated component, to find which kind of
.ent edit the game accepts. usage: ent_grade.py in.json out.json MODE
 A  = change the priority-10 entry to 11 (both copies)
 B  = A + append a duplicate of entry 0 at priority 77
 C  = append entry with a NEW path at priority 78, dependencies untouched
 D  = C at priority 79 + path added to resolvedDependencies
 E1 = priority 10 -> 12 in compiledData only
 E2 = priority 10 -> 13 in components only
"""
import copy, json, sys
NEW = "oar_probe\\anims\\wa_probe_l.anims"

def val(x):
    return x.get("$value") if isinstance(x, dict) else x

def roots(o, path, out):
    if isinstance(o, dict):
        if o.get("$type") == "entAnimatedComponent" and val(o.get("name")) == "root":
            out.append((path, o))
        for k, v in o.items():
            roots(v, path + "/" + k, out)
    elif isinstance(o, list):
        for v in o:
            roots(v, path, out)

src, dst, mode = sys.argv[1:4]
d = json.load(open(src, encoding="utf-8"))
found = []
roots(d, "", found)
for path, comp in found:
    compiled = "compiledData" in path
    gp = comp["animations"]["gameplay"]
    def reprio(new):
        for e in gp:
            if e["priority"] == 10:
                e["priority"] = new
    def add(path_, prio):
        e = copy.deepcopy(gp[0])
        if path_:
            e["animSet"]["DepotPath"]["$value"] = path_
            e["animSet"]["DepotPath"]["$storage"] = "string"
        e["priority"] = prio
        e["variableNames"] = []
        gp.append(e)
    if mode == "A": reprio(11)
    elif mode == "B": reprio(11); add(None, 77)
    elif mode == "C": add(NEW, 78)
    elif mode == "D": add(NEW, 79)
    elif mode == "E1" and compiled: reprio(12)
    elif mode == "E2" and not compiled: reprio(13)
if mode == "D":
    deps = d["Data"]["RootChunk"]["resolvedDependencies"]
    n = copy.deepcopy(deps[0])
    n["DepotPath"]["$value"] = NEW
    n["DepotPath"]["$storage"] = "string"
    deps.append(n)
print(mode, "roots", len(found))
json.dump(d, open(dst, "w", encoding="utf-8"))
