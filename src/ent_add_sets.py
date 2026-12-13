"""Add animation set entries to the 'root' entAnimatedComponent of an .ent.json.

Patches both the components array and the compiledData chunk (the game reads
the compiled one). PROBE USE ONLY: the real framework must not ship edited
game entities; ArchiveXL's `animations:` does the same job without this.

usage: ent_add_sets.py in.json out.json  prio|depot\\path.anims|var1,var2  ...
"""
import copy, json, sys

def val(x):
    return x.get("$value") if isinstance(x, dict) else x

def roots(o, out):
    if isinstance(o, dict):
        if o.get("$type") == "entAnimatedComponent" and val(o.get("name")) == "root":
            out.append(o)
        for v in o.values():
            roots(v, out)
    elif isinstance(o, list):
        for v in o:
            roots(v, out)

src, dst, specs = sys.argv[1], sys.argv[2], sys.argv[3:]
d = json.load(open(src, encoding="utf-8"))
found = []
roots(d, found)
assert found, "no root animated component"
for comp in found:
    gp = comp["animations"]["gameplay"]
    template = gp[0]
    for s in specs:
        prio, path, vars_ = s.split("|")
        e = copy.deepcopy(template)
        e["animSet"]["DepotPath"]["$value"] = path
        e["animSet"]["DepotPath"]["$storage"] = "string"
        e["priority"] = int(prio)
        if vars_:
            # reuse the CName shape of an existing entry that has variables
            shape = next((x["variableNames"][0] for x in gp if x.get("variableNames")), None)
            names = []
            for v in vars_.split(","):
                if isinstance(shape, dict):
                    n = copy.deepcopy(shape); n["$value"] = v
                else:
                    n = v
                names.append(n)
            e["variableNames"] = names
        else:
            e["variableNames"] = []
        gp.append(e)
    print("patched root component, gameplay sets now", len(gp))
# list the new sets as dependencies too, as the game does for its own sets
deps = d["Data"]["RootChunk"].get("resolvedDependencies")
if deps:
    have = {val(x["DepotPath"]) for x in deps}
    for s in specs:
        path = s.split("|")[1]
        if path not in have:
            n = copy.deepcopy(deps[0])
            n["DepotPath"]["$value"] = path
            n["DepotPath"]["$storage"] = "string"
            deps.append(n)
            have.add(path)
    print("resolvedDependencies now", len(deps))
json.dump(d, open(dst, "w", encoding="utf-8"))
