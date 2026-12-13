"""Summarise animation components of an .ent.json (WolvenKit serialize output)."""
import json, sys

ALL = "--all" in sys.argv
FILES = [a for a in sys.argv[1:] if not a.startswith("--")]

def walk(o, out):
    if isinstance(o, dict):
        t = o.get("$type")
        if t in ("entAnimatedComponent", "entAnimationSetupExtensionComponent",
                 "entAnimationControllerComponent"):
            out.append(o)
        for v in o.values():
            walk(v, out)
    elif isinstance(o, list):
        for v in o:
            walk(v, out)

def val(x):
    return x.get("$value") if isinstance(x, dict) else x

def path(r):
    if isinstance(r, dict):
        return val(r.get("DepotPath", r))
    return r

def sets(coll):
    res = []
    items = coll if isinstance(coll, list) else (coll or {}).get("animSets", [])
    for e in items:
        res.append((e.get("priority"), path(e.get("animSet")),
                    [val(v) for v in e.get("variableNames", [])]))
    return res

for f in FILES:
    d = json.load(open(f, encoding="utf-8"))
    comps = []
    walk(d, comps)
    print("=====", f, len(comps))
    for c in comps:
        print("--", c["$type"], val(c.get("name")), "override=", c.get("isOverrideContainer"))
        for k in ("rig", "graph"):
            if k in c:
                print("   ", k, path(c[k]))
        a = c.get("animations") or {}
        for k in ("cinematics", "gameplay", "finalAnimSetCollection"):
            s = sets(a.get(k))
            print("   ", k, len(s))
            for x in (s if ALL else s[:6]):
                print("      ", x)
