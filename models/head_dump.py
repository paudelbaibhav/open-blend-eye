"""Dump a painted sheet-built head (models/sheet_head.py, step 35) for grafting onto a body (step 42).

    python models/head_dump.py --head fire_head_s35.blend --paint paint_s35.json --out head.npz

The head is painted in its own frame with the step 35 paint (clay_views.paint_new, the picked palette),
then every mesh is written as world-space vertices, triangles and its per-vertex paint (linear RGB) and
glow, with the jaw closed. openblendeye/head_graft.py reads this file: the skull and jaw become clay,
the thin parts (horns, crown plates, frills, teeth, eyes, lids, mouth) go on as they are.
"""

import os
import sys

import bpy  # noqa: I001
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def arg(name, default=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


def dump(head, paint, out):
    import sheet_body as SBD          # palette(): the same paint loading step 36 used
    bpy.ops.wm.open_mainfile(filepath=head)
    for o in list(bpy.data.objects):
        if o.users_collection and o.users_collection[0].name == "Sheet_Head_Base":
            bpy.data.objects.remove(o)
    CV = SBD.palette(paint)
    CV.paint_new()
    dg = bpy.context.evaluated_depsgraph_get()
    res = {}
    for ob in bpy.data.objects:
        if ob.type != "MESH":
            continue
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        n = len(me.vertices)
        V = np.empty(n * 3)
        me.vertices.foreach_get("co", V)
        M = np.array(ob.matrix_world)
        V = V.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
        me.calc_loop_triangles()
        T = np.empty(len(me.loop_triangles) * 3, np.int64)
        me.loop_triangles.foreach_get("vertices", T)
        for nm in ("paint", "glow"):
            a = me.color_attributes.get(nm)
            c = np.zeros((n, 4))
            if a is not None and a.domain == "POINT":
                a.data.foreach_get("color", c.ravel())
            elif a is not None:            # corner colours: average onto the vertices
                cc = np.empty(len(me.loops) * 4)
                a.data.foreach_get("color", cc)
                vi = np.empty(len(me.loops), np.int64)
                me.loops.foreach_get("vertex_index", vi)
                cnt = np.bincount(vi, minlength=n)[:, None]
                c = np.stack([np.bincount(vi, cc.reshape(-1, 4)[:, j], minlength=n) for j in range(4)], 1) / np.maximum(cnt, 1)
            res[f"{ob.name}__{nm}"] = c[:, :3].astype(np.float32)
        mat = ob.material_slots[0].material if ob.material_slots else None
        base = (0.5, 0.5, 0.5)
        if mat is not None and mat.use_nodes and mat.node_tree.nodes.get("Principled BSDF"):
            for nd in mat.node_tree.nodes:
                if nd.type == "RGB":
                    base = tuple(nd.outputs[0].default_value[:3])
        res[f"{ob.name}__base"] = np.array(base, np.float32)
        res[f"{ob.name}__V"] = V.astype(np.float32)
        res[f"{ob.name}__F"] = T.reshape(-1, 3)
        ev.to_mesh_clear()
        print("DUMP", ob.name, n, "has paint", bool(np.abs(res[f"{ob.name}__paint"]).sum() > 0))
    np.savez_compressed(out, **res)


if __name__ == "__main__":
    dump(arg("--head"), arg("--paint"), arg("--out", "head.npz"))
