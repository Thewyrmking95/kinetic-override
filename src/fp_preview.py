"""First-person preview of V's katana clips: V's arm meshes and a katana, seen from the clip's own
camera, at the moments the game would show (phases stretched to the attack's TweakDB durations).
LOCAL ONLY (game meshes and converted clips never leave the PC).
usage: blender -b -P src/fp_preview.py -- <mesh dir> <deform rig.json> <out dir> <label>=<anims.glb> ... -- <clip>[@t,t,...] ...
Writes one png per clip: a row per set, a column per real time in seconds."""
import bpy, glob, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fp_retarget import Game, Pose, TIMING, Warp, phases_of
from mathutils import Matrix

args = sys.argv[sys.argv.index("--") + 1:]
cut = args.index("--")
mesh_dir, rig_json, out = (os.path.abspath(p) for p in args[:3])
sets = [a.split("=", 1) for a in args[3:cut]]
clips = args[cut + 1:]
rig = json.load(open(rig_json, encoding="utf-8"))["Data"]["RootChunk"]
bn = [b["$value"] for b in rig["boneNames"]]
bpar = {bn[i]: (bn[p] if p >= 0 else None) for i, p in enumerate(rig["boneParentIndexes"])}
W, H = 480, 300
TYPES = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
DIM = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def mat(q, p):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), p[0]],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), p[1]],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), p[2]], [0, 0, 0, 1.0]])


def acc(g, i):
    a = g.acc[i]; v = g.views[a["bufferView"]]; d = DIM[a["type"]]; t = TYPES[a["componentType"]]
    off = v.get("byteOffset", 0) + a.get("byteOffset", 0); w = d * np.dtype(t).itemsize; st = v.get("byteStride", w)
    raw = np.frombuffer(bytes(g.bin[off:off + st * (a["count"] - 1) + w]), np.uint8)
    idx = np.arange(a["count"])[:, None] * st + np.arange(w)[None]
    x = raw[idx].copy().view(t).reshape(a["count"], d)
    return x / np.iinfo(t).max if a.get("normalized") else x


class Skin:
    def __init__(self, path):
        g = Game(path); self.parts = []; self.sword = "katana" in path
        sk = (g.js.get("skins") or [None])[0]
        self.names = [g.nodes[j]["name"] for j in sk["joints"]] if sk else []
        self.ibm = acc(g, sk["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1) if sk else None
        for n in g.nodes:
            if "mesh" not in n or "lod" in n.get("name", "").lower() and "lod_1" not in n["name"].lower() and "lod1" not in n["name"].lower():
                continue
            for pr in g.js["meshes"][n["mesh"]]["primitives"]:
                at = pr["attributes"]; js, ws = [], []
                for k in range(2):
                    if "JOINTS_%d" % k in at:
                        js.append(acc(g, at["JOINTS_%d" % k])); ws.append(acc(g, at["WEIGHTS_%d" % k]))
                self.parts.append((acc(g, at["POSITION"]).astype(float), acc(g, pr["indices"]).reshape(-1, 3).astype(int),
                                   np.hstack(js).astype(int) if js else None, np.hstack(ws) if ws else None))
        print("PREVIEW mesh", os.path.basename(path), len(self.parts), "parts,", len(self.names), "joints", self.names[:4])

    def place(self, g, pose):
        """World vertices: helper joints the clips or the mesh's bind pose do not know follow the nearest known joint above."""
        if self.sword:
            M = mat(*pose.world(g.idx["WeaponRight"]))
            return [(p @ M[:3, :3].T + M[:3, 3], f) for p, f, _, _ in self.parts]
        M = []
        for i, nm in enumerate(self.names):
            t = nm
            while t is not None and (t not in g.idx or t not in self.names):
                t = bpar.get(t)
            if t is None:
                M.append(np.eye(4)); continue
            M.append(mat(*pose.world(g.idx[t])) @ self.ibm[self.names.index(t)])
        M = np.array(M); r = []
        for p, f, j, w in self.parts:
            h = np.hstack([p, np.ones((len(p), 1))]); w = w / np.maximum(w.sum(1, keepdims=True), 1e-9)
            r.append((np.einsum("vk,vkab,vb->va", w, M[j], h)[:, :3], f))
        return r


def clip_time(a, clip, dur, t):
    """Where the clip is after t seconds of real play."""
    tm = TIMING.get(clip[:5]); ph = phases_of(a, dur)
    if tm and tm["phases"] and ph and not clip.endswith("_hit"):
        S, A, R = tm["phases"]
        return Warp([0, S, S + A, S + A + R], ph)(t)
    return min(t, dur)


skins = [Skin(p) for p in glob.glob(mesh_dir + "/**/*.glb", recursive=True)]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"; sc.render.resolution_x, sc.render.resolution_y = W, H
sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "MATERIAL"; sc.display.shading.show_cavity = True
sc.display.shading.background_type = "VIEWPORT"; sc.display.shading.background_color = (0.25, 0.28, 0.33)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.angle = np.radians(80); cam.data.clip_start = 0.02
mats = {}
for nm, c in (("arm", (0.8, 0.55, 0.42, 1)), ("sword", (0.85, 0.87, 0.9, 1))):
    mats[nm] = bpy.data.materials.new(nm); mats[nm].diffuse_color = c
os.makedirs(out, exist_ok=True)
games = [(lab, Game(p)) for lab, p in sets]
for spec in clips:
    clip, _, ts = spec.partition("@")
    ts = [float(x) for x in ts.split(",")] if ts else [0, .05, .1, .14, .2, .3, .45, .6, .8]
    sheet = np.zeros((H * len(games), W * len(ts), 4), np.float32)
    for r, (lab, g) in enumerate(games):
        a, ch, dur = g.clip(clip)
        for k, t in enumerate(ts):
            pose = Pose(g, ch, clip_time(a, clip, dur, t))
            obs = []
            for s in skins:
                for v, f in s.place(g, pose):
                    me = bpy.data.meshes.new("m"); me.from_pydata(v.tolist(), [], f.tolist())
                    me.materials.append(mats["sword" if s.sword else "arm"])
                    o = bpy.data.objects.new("o", me); sc.collection.objects.link(o); obs.append(o)
            q, p = pose.camera()
            cam.matrix_world = Matrix(mat(q, p).tolist())
            sc.render.filepath = os.path.join(out, "_f.png")
            bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(sc.render.filepath); px = np.empty(W * H * 4, np.float32); im.pixels.foreach_get(px)
            sheet[(len(games) - 1 - r) * H:(len(games) - r) * H, k * W:(k + 1) * W] = px.reshape(H, W, 4)
            bpy.data.images.remove(im)
            for o in obs:
                m = o.data; bpy.data.objects.remove(o); bpy.data.meshes.remove(m)
    sheet[::H, :, :] = 1; sheet[:, ::W, :] = 1
    im = bpy.data.images.new("s", sheet.shape[1], sheet.shape[0]); im.pixels.foreach_set(sheet.ravel())
    im.filepath_raw = os.path.join(out, clip + ".png"); im.file_format = "PNG"; im.save(); bpy.data.images.remove(im)
    print("PREVIEW", clip, "rows", [l for l, _ in games], "columns", ts)
