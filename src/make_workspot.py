"""Write a "stage" workspot: one looping sequence per clip of one animation set, so a clip
can be played on demand on an NPC (WorkspotGameSystem.PlayInDeviceSimple, then
SendJumpToAnimEnt with the clip's name).

usage: make_workspot.py template.workspot.json out.workspot.json <set depot path> <idle clip> clip [clip ...]
The template is any small game workspot serialized with WolvenKit (convert serialize);
the result goes back through convert deserialize. Male average rig only for now.
"""
import copy, json, sys

def fnv1a64(text):
    h = 0xcbf29ce484222325
    for c in text.encode():
        h = ((h ^ c) * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    return h

def cname(v):
    return {"$type": "CName", "$storage": "string", "$value": v}

def main():
    template, out, set_path, idle = sys.argv[1:5]
    clips = sys.argv[5:]
    js = json.load(open(template, encoding="utf-8"))
    tree = js["Data"]["RootChunk"]["workspotTree"]["Data"]
    ref = {"DepotPath": {"$type": "ResourcePath", "$storage": "string", "$value": set_path}, "Flags": "Default"}
    entry = copy.deepcopy(tree["finalAnimsets"][0])
    one = copy.deepcopy(entry["animations"]["cinematics"][0])
    one["animSet"] = copy.deepcopy(ref)
    entry["animations"]["cinematics"] = [one]
    entry["animations"]["gameplay"] = []
    # the engine keys the setup by this number: give every set path its own
    entry["animations"]["hash"] = str(fnv1a64(set_path))
    entry["loadingHandles"] = [copy.deepcopy(ref)]
    tree["finalAnimsets"] = [entry]

    root = tree["rootEntry"]["Data"]
    seq_template = copy.deepcopy(root["list"][0]["Data"])
    root["idleAnim"] = cname(idle)
    root["loopInfinitely"] = 1
    handle = int(tree["rootEntry"]["HandleId"]) + 1
    next_id = 2
    items = []
    for clip in clips:
        if "+" in clip:
            # a+b+c: one sequence that plays the clips back to back, timed by the game itself, then
            # rests in the idle (a jump to the first clip's name starts it)
            parts = clip.split("+")
            seq = copy.deepcopy(seq_template)
            seq["id"]["id"] = next_id
            seq["idleAnim"] = cname(idle)
            seq["loopInfinitely"] = 0
            seq["list"] = [{"HandleId": str(handle + 1 + i), "Data": {
                # the last slash eases out into the idle (the clips carry no recovery of their own)
                "$type": "workAnimClip", "animName": cname(p), "blendOutTime": 0.1 if i < len(parts) - 1 else 0.45, "flags": 0,
                "id": {"$type": "workWorkEntryId", "id": next_id + 1 + i}}} for i, p in enumerate(parts)]
            items.append({"HandleId": str(handle), "Data": seq})
            handle += 1 + len(parts)
            next_id += 1 + len(parts)
            continue
        seq = copy.deepcopy(seq_template)
        seq["id"]["id"] = next_id
        seq["idleAnim"] = cname(clip)
        seq["loopInfinitely"] = 1
        seq["list"] = [{"HandleId": str(handle + 1), "Data": {
            "$type": "workAnimClip", "animName": cname(clip), "blendOutTime": 0.2, "flags": 0,
            "id": {"$type": "workWorkEntryId", "id": next_id + 1}}}]
        items.append({"HandleId": str(handle), "Data": seq})
        handle += 2
        next_id += 2
    root["list"] = items
    tree["idCounter"] = next_id
    json.dump(js, open(out, "w", encoding="utf-8"), indent=2)
    print("workspot json: %d clips from %s (hash %s)" % (len(clips), set_path, entry["animations"]["hash"]))

if __name__ == "__main__":
    main()
