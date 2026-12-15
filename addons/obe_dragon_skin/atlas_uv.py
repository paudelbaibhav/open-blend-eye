"""A packed UV atlas from Blender's own Minimum Stretch unwrap, cut where the spine UV is cut.

The spine UV (spine_uv.py) gives the scale pattern its direction but its islands are laid out in
metres, not packed into the 0..1 square, so it can't hold a painted or baked texture. This makes a
second map, "UVMap", for that: seams go exactly where the spine UV has its cuts (the belly line, the
back of each limb, where each limb meets the body), Blender unwraps with its Minimum Stretch (SLIM)
method (built in since 4.3) and packs the islands with a margin.
"""

import time

import bpy
import numpy as np


def seams_from_uv(me, uv_name, tol=1e-4):
    """Mark as seams the edges whose two faces disagree on the UV of a shared point."""
    uvl = me.uv_layers[uv_name]
    nl = len(me.loops)
    uv = np.empty(nl * 2, np.float32)
    uvl.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    le = np.empty(nl, np.int64)
    me.loops.foreach_get("edge_index", le)
    nf = len(me.polygons)
    ls = np.empty(nf, np.int64)
    lt = np.empty(nf, np.int64)
    me.polygons.foreach_get("loop_start", ls)
    me.polygons.foreach_get("loop_total", lt)
    # the corner after each corner in its face: a corner's edge runs from its point to the next one's
    nxt = np.arange(nl) + 1
    last = ls + lt - 1
    nxt[last] = ls
    ne = len(me.edges)
    # each edge is seen by two faces; compare the (start, end) UVs, matching ends by direction
    lv = np.empty(nl, np.int64)
    me.loops.foreach_get("vertex_index", lv)
    a_uv, b_uv = uv, uv[nxt]
    a_v = lv
    order = np.argsort(le, kind="stable")
    e_s = le[order]
    first = np.r_[True, e_s[1:] != e_s[:-1]]
    f_idx = order[first]                      # first corner per edge
    ref_v = np.full(ne, -1, np.int64)
    ref_a = np.zeros((ne, 2), np.float32)
    ref_b = np.zeros((ne, 2), np.float32)
    ref_v[le[f_idx]] = a_v[f_idx]
    ref_a[le[f_idx]] = a_uv[f_idx]
    ref_b[le[f_idx]] = b_uv[f_idx]
    same_dir = a_v == ref_v[le]
    exp_a = np.where(same_dir[:, None], ref_a[le], ref_b[le])
    exp_b = np.where(same_dir[:, None], ref_b[le], ref_a[le])
    diff = (np.linalg.norm(a_uv - exp_a, axis=1) > tol) | (np.linalg.norm(b_uv - exp_b, axis=1) > tol)
    seam = np.zeros(ne, bool)
    np.logical_or.at(seam, le, diff)
    me.edges.foreach_set("use_seam", seam)
    return int(seam.sum())


def flat_faces(me, uv_name, eps=1e-12):
    """Faces whose UV triangle fan has no area."""
    nl = len(me.loops)
    uv = np.empty(nl * 2, np.float32)
    me.uv_layers[uv_name].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2).astype(np.float64)
    nf = len(me.polygons)
    ls = np.empty(nf, np.int64)
    lt = np.empty(nf, np.int64)
    me.polygons.foreach_get("loop_start", ls)
    me.polygons.foreach_get("loop_total", lt)
    area = np.zeros(nf)
    for k in range(1, lt.max() - 1):
        m = lt > k + 1
        a, b, c = uv[ls[m]], uv[ls[m] + k], uv[ls[m] + k + 1]
        area[m] += 0.5 * np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
    return area <= eps


def unwrap(ob, uv_name="UVMap", from_uv="ScaleUV", margin=0.002, method="MINIMUM_STRETCH", log=print):
    me = ob.data
    t = time.perf_counter()
    n = seams_from_uv(me, from_uv)
    log(f"  atlas UV: {n} seam edges from {from_uv}")
    uvl = me.uv_layers.get(uv_name) or me.uv_layers.new(name=uv_name)
    me.uv_layers.active = uvl
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    vl.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    try:
        bpy.ops.uv.unwrap(method=method, margin=margin, fill_holes=True, correct_aspect=True)
    except TypeError:
        bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=margin)
        log("  atlas UV: Minimum Stretch not available, used Angle Based")
    bpy.ops.object.mode_set(mode="OBJECT")
    # islands the solver gave up on come back flat (no area): Minimum Stretch needs each island to
    # be one flat-able sheet; an island with slits or loops of seam it can't solve. Those get the
    # conformal (LSCM) unwrap, which copes with them, and anything still flat gets Smart Project.
    stats = {"faces": len(me.polygons)}
    first = flat_faces(me, uv_name)
    stats["minimum_stretch"] = int(len(first) - first.sum())
    for fallback in ("CONFORMAL", "SMART"):
        bad = flat_faces(me, uv_name)
        if not bad.any():
            stats[fallback.lower()] = 0
            continue
        me.polygons.foreach_set("select", bad)
        bpy.ops.object.mode_set(mode="EDIT")
        if fallback == "CONFORMAL":
            bpy.ops.uv.unwrap(method="CONFORMAL", margin=margin, fill_holes=True, correct_aspect=True)
        else:
            bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=margin, correct_aspect=True,
                                     scale_to_bounds=False)
        bpy.ops.object.mode_set(mode="OBJECT")
        stats[fallback.lower()] = int(bad.sum() - flat_faces(me, uv_name).sum())
    stats["still_flat"] = int(flat_faces(me, uv_name).sum())
    log(f"  atlas UV faces by method: {stats}")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(margin=margin, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    # the scale UV stays the one the shader reads by name; the atlas renders by default
    # (fetch the layer again: edit mode rebuilt the mesh's layers, an old reference would crash)
    me.uv_layers[uv_name].active_render = True
    stats["seconds"] = round(time.perf_counter() - t)
    stats["seam_edges"] = n
    log(f"  atlas UV: unwrapped and packed in {stats['seconds']} s")
    return stats
