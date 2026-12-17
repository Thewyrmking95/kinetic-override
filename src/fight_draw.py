"""Draw a fight from fight_replay.py: left the game, middle the converted clips, right Skyrim.
usage: blender -b -P src/fight_draw.py -- replay.json frames_folder from to [view angle]        (seconds of the recording's clock)
Red limbs differ from the version they were made from. Grey figures: the game plays a clip of its own there, all three show it."""
import bpy, json, math, os, sys
from mathutils import Matrix, Vector
a = sys.argv[sys.argv.index("--") + 1:]; D = json.load(open(a[0])); out = a[1]; t0, t1 = float(a[2]), float(a[3]); extra = math.radians(float(a[4])) if len(a) > 4 else 0.0
os.makedirs(out, exist_ok=True); LIMBS = D["limbs"]; GAP = 4.4
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.render.engine = "BLENDER_WORKBENCH"; sc.render.resolution_x, sc.render.resolution_y = 1920, 620
sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "OBJECT"; sh.show_cavity = True; sh.show_shadows = True
w = bpy.data.worlds.new("w"); sc.world = w; sh.background_type = "VIEWPORT"; sh.background_color = (0.05, 0.06, 0.08); sc.view_settings.view_transform = "Standard"; w.color = (0.012, 0.015, 0.022); sh.background_type = "WORLD"
col = [(0.85, 0.62, 0.42, 1), (0.45, 0.66, 0.9, 1)]; RED, GREY, STEEL = (0.95, 0.08, 0.05, 1), (0.42, 0.42, 0.44, 1), (0.92, 0.94, 1, 1)
G = lambda p: Vector((p[0], -p[2], p[1]))       # y up -> Blender's z up
R = {"hips": 0.13, "hip": 0.078, "knee": 0.055, "ankle": 0.042, "shoulder": 0.05, "elbow": 0.04, "grip": 0.014}
bpy.ops.mesh.primitive_cylinder_add(radius=1, depth=1, vertices=14); cyl = bpy.context.object.data; bpy.data.objects.remove(bpy.context.object)
bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=18, ring_count=12); ball = bpy.context.object.data; bpy.data.objects.remove(bpy.context.object)
for m in (cyl, ball):
    for p in m.polygons: p.use_smooth = True
def new(mesh): o = bpy.data.objects.new("o", mesh); sc.collection.objects.link(o); return o
class Man:
    def __init__(self):
        self.bones = [new(cyl) for _ in LIMBS]; self.balls = {k: new(ball) for k in ["head"] + [s + j for s in "LR" for j in ("hip", "knee", "ankle", "shoulder", "elbow", "hand")]}; self.label = None
    def hide(self, h):
        for o in self.bones + list(self.balls.values()): o.hide_render = h
    def put(self, P, base, bad, shift):
        self.hide(False)
        for i, (o, (x, y)) in enumerate(zip(self.bones, LIMBS)):
            if x not in P or y not in P: o.hide_render = True; continue
            p, q = G(P[x]) + shift, G(P[y]) + shift; d = q - p; r = R.get(x if x in R else x[1:], 0.04); wide = 1.45 if x == "hips" else 1.0
            o.matrix_world = Matrix.Translation((p + q) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4() @ Matrix.Diagonal((r * wide, r, d.length, 1)); o.color = RED if i in bad else STEEL if x == "grip" else base
        for k, o in self.balls.items():
            if k not in P: o.hide_render = True; continue
            r = 0.105 if k == "head" else {"hip": 0.078, "knee": 0.06, "ankle": 0.045, "shoulder": 0.062, "elbow": 0.045, "hand": 0.045}[k[1:]]
            p = G(P[k]) + (Vector((0, 0, 0.07)) if k == "head" else Vector((0, 0, 0))) + shift; o.matrix_world = Matrix.Translation(p) @ Matrix.Diagonal((r, r, r * (1.2 if k == "head" else 1), 1)); o.color = base
F = [f for f in D["frames"] if t0 <= f["t"] <= t1 and f["who"]]; apart = [math.dist(f["who"][0]["game"]["hips"], f["who"][1]["game"]["hips"]) for f in F if len(f["who"]) > 1]; GAP = max(4.4, max(apart) + 2.4) if apart else 2.7       # room for both and a sword on each side
ids = sorted({x["id"] for f in F for x in f["who"]}); men = {(i, v): Man() for i in ids for v in range(3)}
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = "ORTHO"; cam.data.ortho_scale = 3 * GAP
hips = lambda f: [G(x["game"]["hips"]) for x in f["who"]]; mid, ang = [], []
for f in F:
    h = hips(f); c = sum(h, Vector()) / len(h); mid.append(Vector((c.x, c.y, 0))); d = h[1] - h[0] if len(h) > 1 else Vector((1, 0, 0)); ang.append(math.atan2(d.y, d.x))
for i in range(1, len(ang)):        # side view of the two; never flip round when they change sides
    while ang[i] - ang[i - 1] > math.pi / 2: ang[i] -= math.pi
    while ang[i] - ang[i - 1] < -math.pi / 2: ang[i] += math.pi
def soft(v, n): return [sum(v[max(0, i - n):i + n + 1], v[0] * 0) / len(v[max(0, i - n):i + n + 1]) for i in range(len(v))]
mid, ang = soft(mid, 20), soft(ang, 25); lines = []
for k in range(-2, 3):
    for ax in (0, 1):
        for v in range(3): o = new(cyl); o.color = (0.2, 0.22, 0.26, 1); lines.append((o, k, ax, v))
texts = []
for v in range(3):
    c = bpy.data.curves.new("t", "FONT"); c.size = 0.038 * GAP; c.align_x = "CENTER"; o = bpy.data.objects.new("t", c); sc.collection.objects.link(o); o.color = (1, 1, 1, 1); texts.append(o)
for n, f in enumerate(F):
    an = ang[n] + extra; right = Vector((math.cos(an), math.sin(an), 0)); back = Vector((math.sin(an), -math.cos(an), 0)); c = mid[n]; tilt = math.radians(10)
    cam.rotation_euler = (math.pi / 2 - tilt, 0, an); cam.location = c + Vector((0, 0, 0.98)) + back * 20 * math.cos(tilt) + Vector((0, 0, 20 * math.sin(tilt))); seen = set(); names = [[], [], []]
    for o, k, ax, v in lines:
        s = right * (v - 1) * GAP; base = Vector((round(c.x), round(c.y), 0)); p = base + s + (Vector((k * 0.8, 0, 0)) if ax else Vector((0, k * 0.8, 0))); o.matrix_world = Matrix.Translation(p) @ (Matrix.Rotation(math.pi / 2, 4, "X") if ax else Matrix.Rotation(math.pi / 2, 4, "Y")) @ Matrix.Diagonal((0.006, 0.006, 3.2, 1))
    for x in f["who"]:
        who = ids.index(x["id"])
        for v, kind in enumerate(("game", "file", "sky")):
            P = x.get(kind) or x["game"]; own = kind in x and (v > 0 or x["name"]); men[(x["id"], v)].put(P, col[who % 2] if own else GREY, x.get("bad_game", []) if v == 0 else x.get("bad_file", []) if v == 1 else [], right * (v - 1) * GAP); seen.add((x["id"], v))
        names[0].append(x["name"].replace("melee_", "").replace("_", " ") if x["name"] else "own move of the game")
    for k, m in men.items():
        if k not in seen: m.hide(True)
    for v, o in enumerate(texts):
        o.data.body = "   |   ".join(names[0]) if v == 0 else ""; o.location = c + right * (v - 1) * GAP + Vector((0, 0, -0.42)) + back * 2; o.rotation_euler = cam.rotation_euler
    sc.render.filepath = os.path.join(os.path.abspath(out), "%04d.png" % n); bpy.ops.render.render(write_still=True)
print("DRAWN", len(F))
