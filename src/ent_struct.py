"""Show how an .ent.json is assembled: includes, component names, compiled chunk names."""
import json, sys

def val(x):
    return x.get("$value") if isinstance(x, dict) else x

for f in sys.argv[1:]:
    d = json.load(open(f, encoding="utf-8"))
    rc = d["Data"]["RootChunk"]
    print("=====", f)
    print("entity:", (rc.get("entity") or {}).get("Data", {}).get("$type") if isinstance(rc.get("entity"), dict) else rc.get("entity"))
    print("includes:")
    for inc in rc.get("includes", []):
        print("   ", val(inc.get("includedResource", {}).get("DepotPath")), val(inc.get("name")))
    comps = rc.get("components", [])
    print("components:", len(comps), [(c.get("$type"), val(c.get("name"))) for c in comps][:12])
    cd = rc.get("compiledData") or {}
    chunks = (cd.get("Data") or {}).get("Chunks", []) if isinstance(cd, dict) else []
    print("compiled chunks:", len(chunks))
    for c in chunks:
        if "Anim" in c.get("$type", ""):
            a = c.get("animations") or {}
            gp = a.get("gameplay") or []
            print("   ", c.get("$type"), val(c.get("name")), "gameplay sets", len(gp))
    print("resolvedDependencies:", len(rc.get("resolvedDependencies", [])))
    print("appearances:", len(rc.get("appearances", [])))
