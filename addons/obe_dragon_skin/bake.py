"""Bake the procedural skin to image textures on the paint atlas ("UVMap"), for a weak GPU or for
other programs. Cycles bakes on the CPU too; the result is a plain image material that EEVEE or a
game engine draws cheaply.

``bake(ob, kinds=("DIFFUSE", "EMIT", "ROUGHNESS", "NORMAL"), size=2048, out_dir=...)`` writes one
PNG per kind and returns their paths. It doesn't swap the materials: the procedural look stays the
source, the baked maps are a by-product you can switch to.
"""

import os
import time

import bpy


def bake(ob, out_dir, kinds=("DIFFUSE", "EMIT"), size=2048, samples=4, margin=8, uv="UVMap", log=print):
    sc = bpy.context.scene
    old_engine = sc.render.engine
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    me = ob.data
    me.uv_layers.active = me.uv_layers[uv]
    os.makedirs(out_dir, exist_ok=True)
    paths = {}
    for kind in kinds:
        t = time.time()
        img = bpy.data.images.new(f"{ob.name}_{kind.lower()}", size, size, alpha=False,
                                  float_buffer=(kind == "NORMAL"))
        img.colorspace_settings.name = "sRGB" if kind in ("DIFFUSE", "EMIT") else "Non-Color"
        nodes = []
        for mat in me.materials:
            nt = mat.node_tree
            n = nt.nodes.new("ShaderNodeTexImage")
            n.image = img
            nt.nodes.active = n
            nodes.append((nt, n))
        vl = bpy.context.view_layer
        for o in vl.objects:
            o.select_set(False)
        vl.objects.active = ob
        ob.select_set(True)
        bs = sc.render.bake
        bs.margin = margin
        bs.use_pass_direct = False
        bs.use_pass_indirect = False
        bs.use_pass_color = True
        with bpy.context.temp_override(active_object=ob, object=ob, selected_objects=[ob]):
            bpy.ops.object.bake(type=kind, use_clear=True, margin=margin)
        path = os.path.join(out_dir, f"{ob.name}_{kind.lower()}.png")
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
        for nt, n in nodes:
            nt.nodes.remove(n)
        paths[kind] = path
        log(f"  baked {kind} {size}px in {time.time() - t:.0f}s -> {path}")
    sc.render.engine = old_engine
    return paths
