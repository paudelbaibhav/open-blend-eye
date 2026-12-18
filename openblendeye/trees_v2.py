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


def _grow(sd, preset, radial, smooth):
    """One MTree tree, the way the add-on's Quick Generate grows it, with a lighter mesher."""
    import importlib
    mod = photoreal_v2.addon_on("modular_tree")
    ops = importlib.import_module(mod + ".python_classes.operators")
    m_tree = ops.m_tree
    tree = m_tree.Tree()
    trunk = m_tree.TrunkFunction()
    trunk.seed = sd
    ops.apply_trunk_preset(trunk, preset)
    br = m_tree.BranchFunction()
    br.seed = sd + 1
    ops.apply_preset(br, preset)
    pr = ops.TREE_PRESETS.get(preset)
    if pr and pr.sub_branches:
        sub = m_tree.BranchFunction()
        sub.seed = sd + 2
        ops.apply_sub_branch_preset(sub, preset)
        br.add_child(sub)
    trunk.add_child(br)
    tree.set_trunk_function(trunk)
    tree.execute_functions()
    mesher = m_tree.ManifoldMesher()
    mesher.radial_n_points = radial
    mesher.smooth_iterations = smooth
    cpp = mesher.mesh_tree(tree)
    me = bpy.data.meshes.new(f"MTree_{sd}")
    ob = bpy.data.objects.new(f"MTree_{sd}", me)
    bpy.context.collection.objects.link(ob)
    ops.create_mesh_from_cpp(me, cpp)
    return ob, ops, pr


def generate(out_obj, seeds=(11, 23, 37, 52), preset="PINE", radial=8, smooth=2, density=60.0,
             leaf_scale=None, log=print):
    """Grow one MTree per seed (bark + the add-on's own needle sprays) and save them in out_obj."""
    import time
    if not photoreal_v2.addon_on("modular_tree"):
        raise RuntimeError("Modular Tree add-on not available")
    rep = []
    made = []
    bark = bpy.data.materials.new("OBE_MTree_Bark")
    leafm = bpy.data.materials.new("OBE_MTree_Needles")
    for k, sd in enumerate(seeds):
        t = time.time()
        ob, ops, pr = _grow(sd, preset, radial, smooth)
        bark_n = len(ob.data.polygons)
        log(f"tree {sd} bark faces {bark_n} {time.time() - t:.1f}s")
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)
        leaf = ops.QuickGenerateTree._create_leaf_for_preset(type("S", (), {"preset": preset, "_TREE_TO_LEAF_PRESET": ops.QuickGenerateTree._TREE_TO_LEAF_PRESET})(), sd)
        kw = dict(pr.leaf_params) if pr and pr.leaf_params else {}
        kw["density"] = density
        if leaf_scale:
            kw["scale"] = leaf_scale
        from importlib import import_module
        ng = import_module(ops.__name__.rsplit(".", 1)[0] + ".resources.node_groups")
        ng.distribute_leaves(ob, leaf_object=leaf, **kw)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        inst = sum(1 for _ in dg.object_instances) 
        log(f"tree {sd} leaves on, depsgraph instances {inst} {time.time() - t:.1f}s")
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.convert(target="MESH")
        ob = bpy.context.view_layer.objects.active
        me = ob.data
        me.materials.clear()
        me.materials.append(bark)
        me.materials.append(leafm)
        for p in me.polygons:
            p.material_index = 0 if p.index < bark_n else 1
        ob.name = me.name = f"Tree_{k}"
        ob.location = (k * 15.0, 0, 0)
        made.append(ob)
        r = {"seed": sd, "bark_faces": bark_n, "faces": len(me.polygons),
             "size": [round(d, 2) for d in ob.dimensions], "s": round(time.time() - t, 1)}
        rep.append(r)
        log(f"tree {sd} done {r}")
        if leaf and leaf.name in bpy.data.objects:
            leaf.hide_render = True
    bpy.ops.object.select_all(action="DESELECT")
    for ob in made:
        ob.select_set(True)
    os.makedirs(os.path.dirname(os.path.abspath(out_obj)), exist_ok=True)
    bpy.ops.wm.obj_export(filepath=out_obj, export_selected_objects=True, export_materials=True,
                          export_uv=True, export_normals=True, apply_modifiers=True,
                          forward_axis="Y", up_axis="Z")
    return rep


def load_npz(path):
    """Rebuild the trees saved by tools/legion_sapling.py (vertices, face corners, needle flag)."""
    import numpy as np
    d = np.load(path)
    names = [str(x) for x in d["names"]]
    nd = bpy.data.materials.get("OBE_Sapling_Needles") or bpy.data.materials.new("OBE_Sapling_Needles")
    bk = bpy.data.materials.get("OBE_Sapling_Bark") or bpy.data.materials.new("OBE_Sapling_Bark")
    obs = []
    for k, nm in enumerate(names):
        v = d[f"t{k}_v"] if f"t{k}_v" in d.files else d[f"t{k}_v16"].astype(np.float32)
        ix = d[f"t{k}_i"] if f"t{k}_i" in d.files else np.cumsum(d[f"t{k}_di"]).astype(np.int32)
        n, leaf = d[f"t{k}_n"].astype(np.int32), d[f"t{k}_leaf"]
        me = bpy.data.meshes.new(nm)
        me.vertices.add(len(v))
        me.vertices.foreach_set("co", v.ravel())
        me.loops.add(len(ix))
        me.loops.foreach_set("vertex_index", ix)
        me.polygons.add(len(n))
        st = np.zeros(len(n), np.int32)
        st[1:] = np.cumsum(n)[:-1]
        me.polygons.foreach_set("loop_start", st)
        me.materials.append(bk)
        me.materials.append(nd)
        me.polygons.foreach_set("material_index", leaf.astype(np.int32))
        me.update(calc_edges=True)
        me.validate()
        ob = bpy.data.objects.new(nm, me)
        bpy.context.scene.collection.objects.link(ob)
        obs.append(ob)
    return obs


def apply(plan, obj_path):
    """Swap the set's tree prototypes for the MTree meshes saved in obj_path."""
    if not obj_path or not os.path.exists(obj_path):
        return {"trees": "MTree file missing, kept the set's own trees"}
    before = set(bpy.data.objects)
    if obj_path.endswith(".npz"):
        load_npz(obj_path)
    else:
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
        # read the needle flags first: clearing the slots also wipes the face material indices
        import numpy as np
        mi = np.zeros(len(me.polygons), np.int32)
        me.polygons.foreach_get("material_index", mi)
        leafy = np.array([1 if (m and ("eedle" in m.name or "eaf" in m.name)) else 0
                          for m in src.data.materials] or [0], np.int32)
        flags = leafy[np.clip(mi, 0, len(leafy) - 1)]
        me.materials.clear()
        me.materials.append(bark)
        me.materials.append(needles)
        me.polygons.foreach_set("material_index", flags)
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
