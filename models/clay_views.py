"""Grey clay pictures of a dragon head from the sheet's four head views (build log step 32).

    python models/clay_views.py --blend head.blend --out DIR [--kind new|old] [--size 512] [--samples 8]
                                [--only side,34,front,roar] [--jaw 45]

kind new: a head built by models/sheet_head.py (jaw turns on the Jaw_Hinge empty).
kind old: a full dragon file (fire_head_form.blend etc.): the rig goes to its rest pose, the jaw opens
with the rig's Jaw bone, and everything behind the head is cut away in this picture's copy only.
Both kinds use the same cameras, aimed at the same point, so the old and new heads line up.
"""

import math
import os
import sys

import bpy  # noqa: I001
import bmesh
import numpy as np
from mathutils import Vector

TARGET = Vector((0.0, -0.98, 32.72))
VIEWS = {  # camera direction from the target, distance, lens
    "side": (Vector((1, 0, 0.02)), 7.4, 85),
    "34": (Vector((0.62, -0.78, 0.06)), 7.4, 85),
    "front": (Vector((0, -1, 0.05)), 7.4, 85),
    "roar": (Vector((1, 0, 0.02)), 7.4, 85),
}


def arg(name, default=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


def clay():
    mat = bpy.data.materials.new("ClayView")
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.5, 0.5, 0.5, 1)
    b.inputs["Roughness"].default_value = 0.55
    return mat


S, NX, NY, Y0, Z0 = 0.0066, 20, 238, -1.82, 32.55  # sheet_head.py's trace frame


def principled(name, rgb, rough=0.5, attr=None, cavity=True, emit=0.0):
    """A simple paint: base colour (or a colour attribute) with crevices darkened by pointiness."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Roughness"].default_value = rough
    col = nt.nodes.new("ShaderNodeRGB")
    col.outputs[0].default_value = (*rgb, 1)
    src = col.outputs[0]
    if attr:
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = attr
        src = at.outputs["Color"]
    if cavity:
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.46
        ramp.color_ramp.elements[0].color = (0.35, 0.35, 0.35, 1)
        ramp.color_ramp.elements[1].position = 0.53
        nt.links.new(geo.outputs["Pointiness"], ramp.inputs[0])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(src, mix.inputs[6])
        nt.links.new(ramp.outputs[0], mix.inputs[7])
        src = mix.outputs[2]
    nt.links.new(src, b.inputs["Base Color"])
    if emit:
        nt.links.new(src, b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emit
    return mat


def paint_new():
    """Colour by part, from the sheet: red scales, orange belly and lips, brown horns, ivory teeth, amber eyes."""
    red, orange = np.array((0.55, 0.03, 0.012)), np.array((0.85, 0.34, 0.04))
    skin = principled("Skin", (1, 1, 1), 0.45, attr="paint")
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.data.vertices:
            continue
        n = o.name
        if n.startswith(("Head_Skull", "Head_Jaw")) and not n.endswith("_Base"):
            me = o.data
            co = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3) @ np.array(o.matrix_world)[:3, :3].T + np.array(o.matrix_world)[:3, 3]
            x = (co[:, 1] - Y0) / S + NX
            y = NY - (co[:, 2] - Z0) / S
            lat = np.abs(co[:, 0]) / S
            if n.startswith("Head_Jaw"):
                t = np.clip((y - 262) / 8.0, 0, 1)  # lower lip and chin underside orange
            else:
                belly = np.clip((40 - lat) / 12.0, 0, 1) * np.clip((y - 262) / 12.0, 0, 1) * (x < 205)
                lip = np.clip((y - 246) / 6.0, 0, 1) * (x < 150) * np.clip((lat - 6) / 6, 0, 1)
                t = np.maximum(belly, lip)
            c = red[None] * (1 - t[:, None]) + orange[None] * t[:, None]
            a = me.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
            a.data.foreach_set("color", np.hstack([c, np.ones((len(c), 1))]).ravel())
            m = skin
        elif n.startswith("Horn"):
            m = principled("Horn", (0.24, 0.12, 0.05), 0.5)
        elif n.startswith("Head_Spikes"):
            m = principled("Spike", (0.50, 0.035, 0.012), 0.45)
        elif n.startswith("Head_Teeth"):
            m = principled("Tooth", (0.80, 0.74, 0.58), 0.35, cavity=False)
        elif n.startswith("Eye"):
            m = principled("Eye", (0.95, 0.55, 0.04), 0.2, cavity=False, emit=0.6)
        elif n == "Tongue":
            m = principled("Tongue", (0.45, 0.12, 0.12), 0.4, cavity=False)
        else:
            continue
        o.data.materials.clear()
        o.data.materials.append(m)


def setup(kind, jaw=0.0, colour=False):
    sc = bpy.context.scene
    mat = clay()
    for o in bpy.data.objects:  # animated visibility (shots) would hide parts in a still
        if o.type in ("MESH", "CURVES") and o.animation_data:
            o.animation_data_clear()
        if o.type == "CURVES":
            o.hide_render = True
    if kind == "old":
        for o in bpy.data.objects:
            if o.type == "ARMATURE":
                o.data.pose_position = "POSE"
                for pb in o.pose.bones:
                    pb.location = (0, 0, 0)
                    pb.rotation_quaternion = (1, 0, 0, 0)
                    pb.rotation_euler = (0, 0, 0)
                    pb.scale = (1, 1, 1)
                if o.animation_data:
                    o.animation_data.action = None
        bpy.context.view_layer.update()
        if jaw:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import pose_dragon as PD

            PD.jaw_open([o for o in bpy.data.objects if o.type == "ARMATURE"][0], jaw)
            bpy.context.view_layer.update()
        for o in list(bpy.data.objects):
            if o.type == "MESH" and o.visible_get():
                cut_behind(o)
    for o in bpy.data.objects:
        if o.type == "MESH" and colour:
            o.visible_shadow = o.visible_camera = True
            o.hide_render = bool(o.users_collection and o.users_collection[0].name == "Sheet_Head_Base")
            continue
        if o.type == "MESH":
            o.data.materials.clear()
            o.data.materials.append(mat)
            if o.data.polygons:
                o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons))
                o.data.update()
            for slot in o.material_slots:  # object-linked slots would hide the clay
                slot.link = "OBJECT"
                slot.material = mat
            o.visible_shadow = o.visible_camera = True
            o.hide_render = bool(o.users_collection and o.users_collection[0].name == "Sheet_Head_Base")
    if colour and kind == "new":
        paint_new()
    sc.render.engine = "CYCLES"
    sc.timeline_markers.clear()  # shot markers bound to cameras would switch away from ours
    sc.render.use_border = False
    sc.render.resolution_percentage = 100
    sc.render.use_compositing = False
    sc.render.use_sequencer = False
    sc.view_settings.view_transform = "Standard"
    sc.cycles.device = "CPU"
    sc.render.film_transparent = False
    world = bpy.data.worlds.new("W") if not sc.world else sc.world
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.8, 0.8, 0.82, 1)
    bg.inputs[1].default_value = 0.45
    # key light from upper front left, like the sheet
    ld = bpy.data.lights.new("Key", "SUN")
    ld.energy = 2.6
    ld.angle = math.radians(8)
    key = bpy.data.objects.new("Key", ld)
    sc.collection.objects.link(key)
    key.rotation_euler = (math.radians(50), 0, math.radians(-120))
    return sc


def cut_behind(o):
    """Bake the posed mesh and keep only the head (this picture's copy, the file is not saved)."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=False, depsgraph=dg)
    me.transform(o.matrix_world)
    for m in list(o.modifiers):
        o.modifiers.remove(m)
    o.parent = None
    o.matrix_world = o.matrix_world.Identity(4)
    o.data = me
    bm = bmesh.new()
    bm.from_mesh(me)
    kill = [v for v in bm.verts if v.co.y > -0.30 or v.co.z < 31.75]
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    bm.to_mesh(me)
    bm.free()


def open_mouth(kind, deg):
    if kind == "new":
        h = bpy.data.objects.get("Jaw_Hinge")
        if h:
            h.rotation_euler = (math.radians(deg), 0, 0)
    else:
        return "old-jaw"


def render(sc, view, path, size, samples):
    d, dist, lens = VIEWS[view]
    cam_d = bpy.data.cameras.new("C")
    cam_d.lens = lens
    cam = bpy.data.objects.new("C", cam_d)
    sc.collection.objects.link(cam)
    cam.location = TARGET + d.normalized() * dist
    cam.rotation_euler = (TARGET - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    sc.render.resolution_x = sc.render.resolution_y = size
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    blend, out = arg("--blend"), arg("--out")
    kind = arg("--kind", "new")
    size, samples = int(arg("--size", 512)), int(arg("--samples", 8))
    only = arg("--only", "side,34,front,roar").split(",")
    jaw = float(arg("--jaw", 45))
    colour = "--colour" in sys.argv
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=blend)
    if kind == "old":
        # the old dragon's jaw is a rig bone: the mesh is baked per pose, so the roar is its own run
        views = [v for v in only if v != "roar"]
        if "roar" in only and views:
            raise SystemExit("old kind: render roar in its own run (--only roar)")
        sc = setup(kind, jaw if only == ["roar"] else 0.0, colour)
    else:
        sc = setup(kind, colour=colour)
    for v in only:
        if v == "roar" and kind == "new":
            open_mouth(kind, jaw)
        render(sc, v, os.path.join(out, v + ".png"), size, samples)


if __name__ == "__main__":
    main()
