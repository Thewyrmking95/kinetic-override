"""Write the root motion of converted NPC clips into an .anims file (as WolvenKit json).
usage: set_root_motion.py in.anims.json out.anims.json clips.anims.glb map.json
       set_root_motion.py check file.anims.json file.anims.glb      (do both copies of the motion agree?)

An .anims clip holds its forward movement twice: as the reference_joint channel, which the glb shows, and as
motionExtraction, which is what the GAME moves the character by. The glb import only changes the first, so a
converted clip keeps the original clip's lunge (and its old length). This writes the second from the first.
Format (read off the game's own clips): keys of 16 bytes, time as 0..65535 of the duration in the first two,
then x, y, z as floats; y is forward. In the glb x is mirrored and forward is +z.

"snap_off" in the map (a list of clips, or "all": every converted clip but the idle) switches the game's foot
snapping off while such a clip plays. The game's melee clips carry it as an additional float track,
footSnapIkEnabled = 1, next to leftFootPhase / rightFootPhase: when each foot stands in the ORIGINAL clip. Left on,
the game pins and turns the feet of a converted clip by the old clip's timing (hips 0.3 m down, ankles twisted
by 100 deg in a spin). The engine acts on 0.95 and more; the skeleton's own value is 0."""
import json, math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, samp


def entries(doc):
    for e in doc["Data"]["RootChunk"]["animations"]:
        a = e["Data"]["animation"]["Data"]; yield a["name"]["$value"], a


def read_keys(raw):
    b = bytes(raw); return [(struct.unpack_from("<H", b, i)[0] / 65535.0,) + struct.unpack_from("<3f", b, i + 4) for i in range(0, len(b), 16)]


def at(keys, u):
    for k, n in zip(keys, keys[1:]):
        if u <= n[0]:
            f = (u - k[0]) / max(n[0] - k[0], 1e-9); return [k[i] + (n[i] - k[i]) * f for i in (1, 2, 3)]
    return list(keys[-1][1:])


def channel(g, name):
    _, ch, dur = g.clip(name); c = ch.get((g.idx["reference_joint"], "translation"))
    if not c:
        return dur, lambda t: [0.0, 0.0, 0.0]
    z = samp(c, 0.0, False)
    return dur, lambda t: [-(samp(c, t, False)[0] - z[0]), samp(c, t, False)[2] - z[2], 0.0]


def snap_off(a):
    n = 0
    for e in (a.get("additionalTracks") or {}).get("entries") or []:
        if e["trackInfo"]["name"]["$value"] == "footSnapIkEnabled":
            for k in e["values"]["Elements"]: k["Value"] = 0
            n += 1
    return n


def main():
    if sys.argv[1] == "check":
        doc = json.load(open(sys.argv[2], encoding="utf-8")); g = Game(sys.argv[3]); bad = 0; n = 0
        have = {a["name"] for a in g.js["animations"]}
        for name, a in entries(doc):
            m = (a.get("motionExtraction") or {}).get("Data")
            if name not in have or not m or "posKeysData" not in m or not m["posKeysData"]:
                continue
            keys = read_keys(m["posKeysData"]); dur, f = channel(g, name); n += 1
            z = keys[0][1:]
            w = max(math.dist([p - q for p, q in zip(at(keys, i / 20), z)], f(dur * i / 20)) for i in range(21))
            if w > 0.03 or abs(m["duration"] - dur) > 0.02:
                bad += 1; print("%-36s differ by %.2f m; length %.2f against %.2f s; game moves %.2f m" % (name, w, m["duration"], dur, keys[-1][2] - z[1]))
        print("%d of %d clips disagree" % (bad, n)); sys.exit(1 if bad else 0)
    src, dst, glb, mp = sys.argv[1:5]
    doc = json.load(open(src, encoding="utf-8")); g = Game(glb); cfg = json.load(open(mp, encoding="utf-8")); todo = set(cfg["clips"]); done = 0
    off = cfg.get("snap_off", []); off = todo - {"idle_combat"} if off == "all" else set(off); free = 0
    for name, a in entries(doc):
        if name in off: free += snap_off(a) > 0
        m = (a.get("motionExtraction") or {}).get("Data")
        if name not in todo or not m or "posKeysData" not in m:
            continue
        dur, f = channel(g, name); n = max(3, int(round(dur * 30)) + 1); raw = b""
        for i in range(n):
            x, y, z = f(dur * i / (n - 1)); raw += struct.pack("<HH3f", int(round(65535 * i / (n - 1))), 0, x, y, z)
        m["posKeysData"] = list(raw); m["duration"] = a["duration"]; done += 1
    json.dump(doc, open(dst, "w", encoding="utf-8")); print("root motion written for %d of %d clips, foot snapping off in %d of %d" % (done, len(todo), free, len(off)))
    if free != len(off): sys.exit("foot snapping: a clip of the map has no such track")


if __name__ == "__main__":
    main()
