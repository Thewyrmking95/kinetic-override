"""Write a "stage device": a bare game object carrying one workspot component, to be
spawned on an NPC's spot so the NPC can be played in the workspot (PlayInDevice).

usage: make_stage_ent.py template.ent.json out.ent.json <workspot depot path>
The template is the game's base\\gameplay\\devices\\doors\\base\\workspot_single_hinged_door.ent
serialized with WolvenKit (a template holding only workspot components).
"""
import json, sys

def main():
    template, out, workspot = sys.argv[1:4]
    js = json.load(open(template, encoding="utf-8"))
    root = js["Data"]["RootChunk"]
    data = root["compiledData"]["Data"]
    def fit(comp):
        comp["name"] = {"$type": "CName", "$storage": "string", "$value": "ko_stage"}
        comp["workspotResource"]["DepotPath"] = {"$type": "ResourcePath", "$storage": "string", "$value": workspot}
        return comp
    # the workspot system only takes game objects as a device
    data["Chunks"] = [data["Chunks"][0], fit(data["Chunks"][1])]
    data["Chunks"][0]["$type"] = "gameObject"
    data["CruidDict"] = {"0": data["CruidDict"]["0"], "1": data["CruidDict"]["1"]}
    root["components"] = [fit(root["components"][0])]
    root["entity"]["Data"]["$type"] = "gameObject"
    json.dump(js, open(out, "w", encoding="utf-8"), indent=2)
    print("stage device json for", workspot)

if __name__ == "__main__":
    main()
