"""Trees made by the free Modular Tree (MTree) add-on, not by hand.

generate(): runs on a machine that has MTree (the Legion). It grows pine trees from
seeds with MTree's own preset, keeps them as plain meshes and saves them as one OBJ
(objects Tree_0..Tree_n, bark and needle material slots), so a machine without the
add-on renders the very same trees.
apply(): swaps the set's tree prototypes (Set_TreeProto_*) for the MTree meshes,
keeping the set's bark and needle materials and the prototype's height.
"""
import math
import os

import bpy

from . import photoreal_v2


def _leaf_faces(ob):
    """Material index 1 for faces that came from leaf cards (small, flat, many)."""
    me = ob.data
    if len(me.materials) < 2:
        while len(me.materials) < 2:
            me.materials.append(None)


def generate(out_obj, seeds=(11, 23, 37, 52), preset="PINE", leaf_keep=1.0, max_tris=60000):
    """Grow one MTree per seed and save them all in out_obj. Returns a report."""
    if not photoreal_v2.addon_on("modular_tree"):
        raise RuntimeError("Modular Tree add-on not available")
    rep = []
    col = bpy.data.collections.new("OBE_MTree_Gen")
    bpy.context.scene.collection.children.link(col)
    lay = bpy.context.view_layer.layer_collection.children[col.name]
    bpy.context.view_layer.active_layer_collection = lay
    made = []
    for k, sd in enumerate(seeds):
        before = set(bpy.data.objects)
        r = bpy.ops.mtree.quick_generate(seed=sd, preset=preset, add_leaves=True)
        new = [o for o in bpy.data.objects if o not in before]
        trunk = [o for o in new if o.name.startswith("Tree_")]
        if not trunk:
            rep.append({"seed": sd, "result": str(r), "error": "no tree object"})
            continue
        tr = trunk[0]
        bark_n = len(tr.data.polygons)
        # make every leaf real geometry on the trunk object (the add-on instances them)
        bpy.ops.object.select_all(action="DESELECT")
        tr.select_set(True)
        bpy.context.view_layer.objects.active = tr
        for m in tr.data.materials:
            pass
        bpy.ops.object.convert(target="MESH")
        tr = bpy.context.view_layer.objects.active
        me = tr.data
        # bark keeps slot 0; everything added after the bark faces is leaves -> slot 1
        while len(me.materials) < 2:
            me.materials.append(None)
        for p in me.polygons:
            p.material_index = 0 if p.index < bark_n else 1
        leaf_n = len(me.polygons) - bark_n
        if len(me.polygons) > max_tris:
            # thin the bark only (leaf cards would tear); the bark has 32 sides per ring
            dm = tr.modifiers.new("thin", "DECIMATE")
            dm.ratio = max(0.08, min(1.0, (max_tris - leaf_n) / max(bark_n, 1)))
            dm.use_symmetry = False
            dm.vertex_group_factor = 1.0
            # decimate only bark: put leaves in no group, bark in a group
            vg = tr.vertex_groups.new(name="bark")
            vg.add([v for p in me.polygons if p.material_index == 0 for v in p.vertices], 1.0, "REPLACE")
            dm.vertex_group = "bark"
            bpy.ops.object.modifier_apply(modifier=dm.name)
        tr.name = f"Tree_{k}"
        tr.data.name = f"Tree_{k}"
        tr.location = (k * 15.0, 0, 0)
        made.append(tr)
        rep.append({"seed": sd, "bark_faces": bark_n, "leaf_faces": leaf_n,
                    "faces": len(tr.data.polygons), "size": [round(d, 2) for d in tr.dimensions]})
        for o in new:
            if o != tr and o.name in bpy.data.objects and o.type == "MESH" and o.users_collection and o.name.startswith("Tree_") is False:
                o.hide_render = True
    # name the two slots so the OBJ keeps them apart
    bark = bpy.data.materials.get("OBE_MTree_Bark") or bpy.data.materials.new("OBE_MTree_Bark")
    leaf = bpy.data.materials.get("OBE_MTree_Needles") or bpy.data.materials.new("OBE_MTree_Needles")
    for tr in made:
        tr.data.materials[0] = bark
        tr.data.materials[1] = leaf
    bpy.ops.object.select_all(action="DESELECT")
    for tr in made:
        tr.select_set(True)
    os.makedirs(os.path.dirname(os.path.abspath(out_obj)), exist_ok=True)
    bpy.ops.wm.obj_export(filepath=out_obj, export_selected_objects=True, export_materials=True,
                          export_uv=True, export_normals=True, apply_modifiers=True,
                          forward_axis="Y", up_axis="Z")
    return rep


def apply(plan, obj_path):
    """Swap the set's tree prototypes for the MTree meshes saved in obj_path."""
    if not obj_path or not os.path.exists(obj_path):
        return {"trees": "MTree file missing, kept the set's own trees"}
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=obj_path, forward_axis="Y", up_axis="Z")
    new = sorted((o for o in bpy.data.objects if o not in before and o.type == "MESH"), key=lambda o: o.name)
    protos = sorted((o for o in bpy.data.objects if o.name.startswith("Set_TreeProto_") and o.type == "MESH"),
                    key=lambda o: o.name)
    if not new or not protos:
        return {"trees": "nothing to swap"}
    bark = bpy.data.materials.get("OBE_Set_Bark")
    needles = bpy.data.materials.get("OBE_Photo_Needles") or bpy.data.materials.get("OBE_Set_Needles")
    rep = []
    for k, pr in enumerate(protos):
        src = new[k % len(new)]
        me = src.data.copy()
        # base at origin, scaled to the prototype's height so the set's spacing still works
        zs = [v.co.z for v in me.vertices]
        xs = [v.co.x for v in me.vertices]
        ys = [v.co.y for v in me.vertices]
        z0, h = min(zs), max(zs) - min(zs)
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        s = pr.dimensions.z / max(h, 1e-3) if pr.dimensions.z > 0 else 1.0
        s *= 1.0 + 0.06 * ((k * 7) % 3 - 1)
        for v in me.vertices:
            v.co.x = (v.co.x - cx) * s
            v.co.y = (v.co.y - cy) * s
            v.co.z = (v.co.z - z0) * s
        me.materials.clear()
        me.materials.append(bark)
        me.materials.append(needles)
        for p in me.polygons:
            name = src.data.materials[p.material_index].name if p.material_index < len(src.data.materials) and src.data.materials[p.material_index] else ""
            p.material_index = 1 if "eedle" in name or "eaf" in name else 0
        for p in me.polygons:
            p.use_smooth = True
        old = pr.data
        pr.data = me
        if old.users == 0:
            bpy.data.meshes.remove(old)
        rep.append({"proto": pr.name, "from": src.name, "faces": len(me.polygons), "height": round(h * s, 1)})
    for o in new:
        bpy.data.objects.remove(o)
    return {"trees": rep}
