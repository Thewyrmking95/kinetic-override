"""Keep only the named clips of an .anims.glb (so Blender opens it quickly).
usage: glb_trim.py <in.glb> <out.glb> <clip> [<clip> ...]"""
import json, struct, sys
from glb_info import load

def main():
    src, dst, keep = sys.argv[1], sys.argv[2], sys.argv[3:]
    js, binc = load(src)
    by = {a.get("name"): a for a in js["animations"]}
    js["animations"] = [by[k] for k in keep if k in by]
    print("%d of %d clips kept, missing: %s" % (len(js["animations"]), len(by), [k for k in keep if k not in by]))
    # a marker 0.9 m along the blade (+Y of the weapon bone), so a preview can draw the sword
    for n in js["nodes"]:
        if n.get("name") == "WeaponRight":
            js["nodes"].append({"name": "SwordTip", "translation": [0.0, 0.9, 0.0]})
            n.setdefault("children", []).append(len(js["nodes"]) - 1)
            break
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((4 - len(jb) % 4) % 4)
    bb = bytes(binc) + b"\0" * ((4 - len(binc) % 4) % 4)
    with open(dst, "wb") as fo:
        fo.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(jb) + 8 + len(bb)))
        fo.write(struct.pack("<II", len(jb), 0x4E4F534A)); fo.write(jb)
        fo.write(struct.pack("<II", len(bb), 0x004E4942)); fo.write(bb)

if __name__ == "__main__":
    main()
