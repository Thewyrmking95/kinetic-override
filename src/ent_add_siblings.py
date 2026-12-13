"""Probe v4: next to every existing set entry whose .anims is in the given list,
add two sibling entries with the SAME switches (variableNames):
  priority-1 -> <low_dir>\\<leaf>   and   priority+1 -> <high_dir>\\<leaf>
Walks every component (root and extension components, components + compiledData).

usage: ent_add_siblings.py in.json out.json list.txt low_dir high_dir
"""
import copy, json, sys

def val(x):
    return x.get("$value") if isinstance(x, dict) else x

src, dst, lst, low_dir, high_dir = sys.argv[1:6]
targets = {l.strip().lower() for l in open(lst, encoding="utf-8") if l.strip()}
d = json.load(open(src, encoding="utf-8"))
added, seen, newpaths = 0, set(), set()

def walk(o):
    global added
    if isinstance(o, dict):
        an = o.get("animations")
        if isinstance(an, dict) and isinstance(an.get("gameplay"), list) and id(an) not in seen:
            seen.add(id(an))
            gp = an["gameplay"]
            for e in list(gp):
                p = val(e["animSet"]["DepotPath"])
                if not isinstance(p, str) or p.lower() not in targets:
                    continue
                leaf = p.replace("/", "\\").split("\\")[-1]
                for dp, folder in ((-1, low_dir), (1, high_dir)):
                    n = copy.deepcopy(e)
                    np_ = folder + "\\" + leaf
                    n["animSet"]["DepotPath"]["$value"] = np_
                    n["animSet"]["DepotPath"]["$storage"] = "string"
                    n["priority"] = max(0, min(255, int(e["priority"]) + dp))
                    gp.append(n)
                    newpaths.add(np_)
                    added += 1
        for v in o.values():
            walk(v)
    elif isinstance(o, list):
        for v in o:
            walk(v)

walk(d)
deps = d["Data"]["RootChunk"].get("resolvedDependencies")
if deps:
    have = {val(x["DepotPath"]) for x in deps}
    for p in sorted(newpaths - have):
        n = copy.deepcopy(deps[0])
        n["DepotPath"]["$value"] = p
        n["DepotPath"]["$storage"] = "string"
        deps.append(n)
print("sibling entries added:", added, "new sets:", len(newpaths))
json.dump(d, open(dst, "w", encoding="utf-8"))
