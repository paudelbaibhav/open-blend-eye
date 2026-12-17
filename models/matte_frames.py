"""Clean pictures for painted impact frames: a sharp render and an exact dragon matte.

The final render showed that the colour keys (assemble_v3.subject_mask) fail on a frame with heavy
motion blur and fire breath: the dusk impact frames at 176 and 177 came out as paper and mush, with
no dragon shape. Anime impact frames are crisp anyway, so for each hit frame this renders

- f_XXXX.png: the frame with no motion blur (the base for the three-tone background)
- m_XXXX.png: the matte, every mesh driven by a dragon rig in black on white, nothing else

Run:  python models/matte_frames.py -- <film.blend> <out_dir> <frames, comma separated> [W H]
"""
import os
import sys

import bpy

a = sys.argv[sys.argv.index("--") + 1:]
blend, out, frames = a[0], a[1], [int(x) for x in a[2].split(",")]
W, H = (int(a[3]), int(a[4])) if len(a) > 4 else (960, 540)
os.makedirs(out, exist_ok=True)


def dragon_meshes(sc):
    rigs = {o for o in sc.objects if o.type == "ARMATURE" and o.name in ("Fire_Rig", "Storm_Rig")}
    keep = []
    for o in sc.objects:
        if o.type not in ("MESH", "CURVE"):
            continue
        p, hit = o.parent, False
        while p is not None:
            if p in rigs:
                hit = True
            p = p.parent
        if any(m.type == "ARMATURE" and m.object in rigs for m in getattr(o, "modifiers", [])):
            hit = True
        if hit:
            keep.append(o)
    return keep


def setup(blur):
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, 100
    r.use_motion_blur = blur
    r.image_settings.file_format = "PNG"
    sc.cycles.device = "CPU"
    return sc


# 1. the sharp frames
sc = setup(False)
sc.cycles.samples, sc.cycles.use_denoising = 16, True
for f in frames:
    sc.frame_set(f)
    sc.render.filepath = os.path.join(out, f"f_{f:04d}.png")
    bpy.ops.render.render(write_still=True)

# 2. the mattes: dragons black, everything else gone, white world, flat view
sc = setup(False)
keep = set(dragon_meshes(sc))
black = bpy.data.materials.new("OBE_Matte_Black")
black.use_nodes = True
nt = black.node_tree
for n in list(nt.nodes):
    nt.nodes.remove(n)
em = nt.nodes.new("ShaderNodeEmission")
em.inputs["Color"].default_value = (0, 0, 0, 1)
mo = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(em.outputs[0], mo.inputs[0])
for o in sc.objects:
    if o.type in ("MESH", "CURVE", "LIGHT", "VOLUME", "POINTCLOUD", "CURVES") and o not in keep:
        o.hide_render = True
        if o.animation_data:
            o.animation_data_clear()      # hide keys would bring effects back
        o.hide_render = True
    elif o in keep:
        o.data.materials.clear() if hasattr(o.data, "materials") else None
        if hasattr(o.data, "materials"):
            o.data.materials.append(black)
        for slot in o.material_slots:
            slot.link = "DATA"
w = sc.world
w.use_nodes = True
wn = w.node_tree
for n in list(wn.nodes):
    wn.nodes.remove(n)
bg = wn.nodes.new("ShaderNodeBackground")
bg.inputs["Color"].default_value = (1, 1, 1, 1)
wo = wn.nodes.new("ShaderNodeOutputWorld")
wn.links.new(bg.outputs[0], wo.inputs[0])
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.view_settings.exposure = 0
sc.cycles.samples, sc.cycles.use_denoising = 4, False
sc.render.film_transparent = False
for f in frames:
    sc.frame_set(f)
    sc.render.filepath = os.path.join(out, f"m_{f:04d}.png")
    bpy.ops.render.render(write_still=True)
print("MATTES", frames, "dragon meshes", len(keep))
