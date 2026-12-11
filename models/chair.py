"""A simple wooden chair, built from separate parts in bpy.

Front of the chair faces -Y. Units are metres. Run on its own to save chair.blend:
    python models/chair.py --save out/chair.blend
"""

import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector

# What the chair should measure (the eye checks these).
TARGET = {
    "seat_height": 0.45,      # top of the seat above the floor
    "seat_width": 0.44,
    "seat_depth": 0.42,
    "overall_height": 0.88,
    "tolerance": 0.005,
}

P = {
    "seat_t": 0.025, "leg": 0.04,
    "apron_t": 0.02, "apron_h": 0.07,
    "stretcher": 0.022, "stretcher_z": 0.15,
    "rail_t": 0.022, "top_rail_h": 0.07, "low_rail_h": 0.04, "low_rail_gap": 0.10,
    "slats": 3, "slat_w": 0.05, "slat_t": 0.015,
    "bevel": 0.003,
}


def wood_material():
    mat = bpy.data.materials.get("Wood") or bpy.data.materials.new("Wood")
    mat.diffuse_color = (0.42, 0.25, 0.12, 1.0)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf and not any(n.type == "TEX_WAVE" for n in nt.nodes):
        coord = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = (1.0, 1.0, 0.15)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 2.0
        noise.inputs["Detail"].default_value = 8.0
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.inputs["Scale"].default_value = 6.0
        wave.inputs["Distortion"].default_value = 2.5
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (0.13, 0.06, 0.025, 1)
        ramp.color_ramp.elements[1].color = (0.34, 0.18, 0.08, 1)
        nt.links.new(coord.outputs["Object"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Color"], wave.inputs["Vector"])
        nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.45
    return mat


def block(name, lo, hi, mat):
    """A box part from its min and max corners, with a small bevel."""
    lo, hi = Vector(lo), Vector(hi)
    size = hi - lo
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = (lo + hi) / 2
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mat)
    bev = ob.modifiers.new("bevel", "BEVEL")
    bev.width = P["bevel"]
    bev.segments = 2
    bev.limit_method = "ANGLE"
    return ob


def prism(name, outline, z0, z1, mat):
    """A flat part from an outline in XY (counter-clockwise), from height z0 to z1, bevelled."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    verts = [bm.verts.new((x, y, z0)) for x, y in outline]
    face = bm.faces.new(verts)
    ext = bmesh.ops.extrude_face_region(bm, geom=[face])
    top = [v for v in ext["geom"] if isinstance(v, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=(0, 0, z1 - z0), verts=top)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Loop 3 fix: round only the outside (convex) edges. Rounding the inside corners
    # of the seat's notches added a fillet that pushed 0.6 mm into the back post.
    weight = bm.edges.layers.float.new("bevel_weight_edge")
    for e in bm.edges:
        e[weight] = 1.0 if e.is_convex else 0.0
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mat)
    bev = ob.modifiers.new("bevel", "BEVEL")
    bev.width = P["bevel"]
    bev.segments = 2
    bev.limit_method = "WEIGHT"
    return ob


def build(scene=None):
    """Build the chair in a fresh scene. Returns the scene."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    mat = wood_material()
    T, p = TARGET, P
    w, d, sh = T["seat_width"], T["seat_depth"], T["seat_height"]
    L = p["leg"]
    seat_bottom = sh - p["seat_t"]
    hx, hy = w / 2, d / 2
    fx, fy = hx - L / 2, -hy + L / 2   # front leg centre
    by = hy - L / 2                    # back leg centre y

    # Legs. Back legs run up past the seat as the back posts.
    for side, sx in (("L", -1), ("R", 1)):
        x = sx * fx
        block(f"Leg_Front_{side}", (x - L / 2, fy - L / 2, 0), (x + L / 2, fy + L / 2, seat_bottom), mat)
        block(f"Leg_Back_{side}", (x - L / 2, by - L / 2, 0), (x + L / 2, by + L / 2, T["overall_height"]), mat)

    # Seat: a board with the back corners cut out around the posts.
    # Loop 2 fix: the eye found the back posts 12.5 mm inside a plain rectangle seat,
    # so the seat outline now steps in around each post.
    nb = hy - L  # front face of the back posts
    prism("Seat", [(-hx, -hy), (hx, -hy), (hx, nb), (hx - L, nb), (hx - L, hy),
                   (-hx + L, hy), (-hx + L, nb), (-hx, nb)], seat_bottom, sh, mat)

    # Aprons under the seat, between the legs, centred on the legs.
    a_lo = seat_bottom - p["apron_h"]
    at = p["apron_t"]
    block("Apron_Front", (-fx + L / 2, fy - at / 2, a_lo), (fx - L / 2, fy + at / 2, seat_bottom), mat)
    block("Apron_Back", (-fx + L / 2, by - at / 2, a_lo), (fx - L / 2, by + at / 2, seat_bottom), mat)
    for side, sx in (("L", -1), ("R", 1)):
        x = sx * fx
        block(f"Apron_{side}", (x - at / 2, fy + L / 2, a_lo), (x + at / 2, by - L / 2, seat_bottom), mat)

    # Side stretchers low between front and back legs, and a middle stretcher between them.
    s, sz = p["stretcher"], p["stretcher_z"]
    for side, sx in (("L", -1), ("R", 1)):
        x = sx * fx
        block(f"Stretcher_{side}", (x - s / 2, fy + L / 2, sz - s / 2), (x + s / 2, by - L / 2, sz + s / 2), mat)
    block("Stretcher_Mid", (-fx + s / 2, -s / 2, sz - s / 2), (fx - s / 2, s / 2, sz + s / 2), mat)

    # Backrest: top rail and low rail between the posts, slats between the rails.
    rt = p["rail_t"]
    top_hi = T["overall_height"] - 0.02
    top_lo = top_hi - p["top_rail_h"]
    low_lo = sh + p["low_rail_gap"]
    low_hi = low_lo + p["low_rail_h"]
    block("Rail_Top", (-fx + L / 2, by - rt / 2, top_lo), (fx - L / 2, by + rt / 2, top_hi), mat)
    block("Rail_Low", (-fx + L / 2, by - rt / 2, low_lo), (fx - L / 2, by + rt / 2, low_hi), mat)
    inner = 2 * (fx - L / 2)
    n, sw, st = p["slats"], p["slat_w"], p["slat_t"]
    gap = (inner - n * sw) / (n + 1)
    for i in range(n):
        x0 = -inner / 2 + gap * (i + 1) + sw * i
        block(f"Slat_{i + 1}", (x0, by - st / 2, low_hi), (x0 + sw, by + st / 2, top_lo), mat)
    scene.frame_set(1)
    return scene


if __name__ == "__main__":
    build()
    if "--save" in sys.argv:
        path = os.path.abspath(sys.argv[sys.argv.index("--save") + 1])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=path)
        print("saved", path)
