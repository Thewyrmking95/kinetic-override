"""List animations in a WolvenKit .anims.glb: name, duration, channel count."""
import json, struct, sys

def load(path):
    with open(path, "rb") as f:
        data = f.read()
    magic, ver, length = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67
    off = 12
    js = None
    binc = None
    while off < length:
        clen, ctype = struct.unpack_from("<II", data, off)
        chunk = data[off + 8: off + 8 + clen]
        if ctype == 0x4E4F534A:
            js = json.loads(chunk)
        elif ctype == 0x004E4942:
            binc = chunk
        off += 8 + clen
    return js, binc

if __name__ == "__main__":
    js, _ = load(sys.argv[1])
    print("nodes", len(js.get("nodes", [])), "anims", len(js.get("animations", [])))
    for a in js.get("animations", []):
        ex = a.get("extras") or {}
        acc = js["accessors"]
        dur = max((acc[s["input"]].get("max", [0])[0] for s in a["samplers"]), default=0)
        keys = sorted(ex.keys()) if isinstance(ex, dict) else type(ex).__name__
        print(f'{a.get("name"):60s} dur={dur:6.2f} ch={len(a["channels"]):4d} extras={keys if "-x" in sys.argv else len(keys)}')
