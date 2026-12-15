"""Blender scene that plays the same clips on the game's body mesh, side by side, one figure per set.
Run:  blender -b -P blender_preview.py -- <body.glb> <deform_rig.json> <out.blend> <label>=<anims.glb> ... -- <clip> ...
The body is bound straight to each animated skeleton. Helper bones the animation does not move
(twist and muscle helpers, which the game drives itself) are folded into the nearest bone above them,
so wrists and shoulders look a little stiffer here than in game."""
import bpy, json, sys
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
cut = args.index("--")
body, rig_json, out = args[0], args[1], args[2]
sets = [a.split("=", 1) for a in args[3:cut]]
clips = args[cut + 1:]

rig = json.load(open(rig_json))["Data"]["RootChunk"]
bnames = [b["$value"] for b in rig["boneNames"]]
bparent = {bnames[i]: (bnames[p] if p >= 0 else None) for i, p in enumerate(rig["boneParentIndexes"])}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30

def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]

frame_end = 1
for si, (label, path) in enumerate(sets):
    x = (si - (len(sets) - 1) / 2) * 1.3
    objs = import_glb(path)
    arm = next(o for o in objs if o.type == "ARMATURE")
    arm.name = "rig_" + label
    have = set(b.name for b in arm.data.bones)
    mobjs = import_glb(body)
    marm = next((o for o in mobjs if o.type == "ARMATURE"), None)
    if si == 0 and marm:
        off = [(b.name, (marm.matrix_world @ b.head_local - arm.matrix_world @ arm.data.bones[b.name].head_local).length)
               for b in marm.data.bones if b.name in have]
        off.sort(key=lambda t: -t[1])
        print("PREVIEW bind check: body bones vs animation skeleton, largest gaps (m):", [(n, round(d, 3)) for n, d in off[:5]])
    for m in [o for o in mobjs if o.type == "MESH"]:
        for vg in list(m.vertex_groups):
            if vg.name in have:
                continue
            t = bparent.get(vg.name)
            while t is not None and t not in have:
                t = bparent.get(t)
            if t is None:
                continue
            dst = m.vertex_groups.get(t) or m.vertex_groups.new(name=t)
            idx = vg.index
            for v in m.data.vertices:
                for g in v.groups:
                    if g.group == idx and g.weight > 0:
                        dst.add([v.index], g.weight, "ADD")
            m.vertex_groups.remove(vg)
        wm = m.matrix_world.copy()
        for mod in m.modifiers:
            if mod.type == "ARMATURE":
                mod.object = arm
        m.parent = arm
        m.matrix_world = wm
        m.name = "body_%s_%s" % (label, m.name)
    for o in mobjs:
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    # clips back to back on one track
    ad = arm.animation_data or arm.animation_data_create()
    acts = {}
    for a in bpy.data.actions:
        if a.get("ko_used"):
            continue
        for c in clips:
            if a.name == c or a.name.startswith(c + "_") or a.name.startswith(c + "."):
                acts.setdefault(c, a)
    for t in list(ad.nla_tracks):
        ad.nla_tracks.remove(t)
    ad.action = None
    tr = ad.nla_tracks.new(); tr.name = "preview"
    f = 1
    for c in clips:
        a = acts.get(c)
        if a is None:
            print("PREVIEW missing clip", label, c); continue
        a["ko_used"] = 1
        n = max(2, int(round(a.frame_range[1] - a.frame_range[0])))
        st = tr.strips.new(c, f, a)
        if hasattr(st, "action_slot") and st.action_slot is None and len(getattr(a, "slots", [])):
            st.action_slot = a.slots[0]
        if si == 0:
            mk = scene.timeline_markers.new(c.replace("melee_", ""), frame=f)
        f += n + 1
    frame_end = max(frame_end, f)
    # the sword: a stick from the weapon bone to the SwordTip marker (added by glb_trim.py)
    tip_bone = next((b.name for b in arm.data.bones if b.name.startswith("SwordTip")), None)
    tip_obj = next((o for o in objs if o.name.startswith("SwordTip")), None)
    if tip_bone or tip_obj:
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        sw = bpy.context.active_object; sw.name = "sword_" + label
        for v in sw.data.vertices:      # 0.9 m long from its origin along -Y (Damped Track aims -Y), thin
            v.co = (v.co.x * 0.012, (v.co.y - 0.5) * 0.9, v.co.z * 0.04)
        c1 = sw.constraints.new("COPY_LOCATION"); c1.target = arm; c1.subtarget = "WeaponRight"
        c2 = sw.constraints.new("DAMPED_TRACK"); c2.track_axis = "TRACK_NEGATIVE_Y"
        if tip_bone: c2.target = arm; c2.subtarget = tip_bone
        else: c2.target = tip_obj
        mat = bpy.data.materials.get("sword") or bpy.data.materials.new("sword")
        mat.diffuse_color = (0.9, 0.2, 0.1, 1.0); sw.data.materials.append(mat)
    print("PREVIEW sword marker:", "bone" if tip_bone else ("object" if tip_obj else "MISSING"))
    top = next((o for o in objs if o.parent is None), arm)
    top.location.x += x
    cu = bpy.data.curves.new("label_" + label, "FONT"); cu.body = label; cu.size = 0.16; cu.align_x = "CENTER"
    tx = bpy.data.objects.new("label_" + label, cu); scene.collection.objects.link(tx)
    tx.location = (x, 0.0, 2.05); tx.rotation_euler = (1.5708, 0, 0)
    print("PREVIEW", label, "bones", len(have), "clips", len(acts), "top", top.name)

scene.frame_start = 1; scene.frame_end = frame_end; scene.frame_set(1)
cam_d = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cam_d); scene.collection.objects.link(cam)
cam.location = (0.0, -8.0, 1.0); cam.rotation_euler = (1.5708, 0, 0); scene.camera = cam
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); scene.collection.objects.link(sun); sun.rotation_euler = (0.9, 0.2, 0.5)
bpy.ops.wm.save_as_mainfile(filepath=out)
print("PREVIEW saved", out, "frames", frame_end)
