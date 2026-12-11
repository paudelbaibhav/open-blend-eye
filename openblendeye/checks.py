"""Model checks built on the eye: floor contact, mirror symmetry, part connections, sizes.

These turn "does it look right?" into numbers for a model made of separate parts.
"""

import math

import bpy
from mathutils import Vector


def world_box(ob, depsgraph=None):
    dg = depsgraph or bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    m = ev.matrix_world
    vs = [m @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    lo = Vector([min(v[i] for v in vs) for i in range(3)])
    hi = Vector([max(v[i] for v in vs) for i in range(3)])
    return lo, hi


def parts(scene, prefix=""):
    return [ob for ob in scene.objects if ob.type == "MESH" and not ob.hide_render and ob.name.startswith(prefix)]


def floor_contact(scene, names, floor=0.0, tol=0.001):
    """Lowest point of each named part against the floor, and anything below the floor."""
    out = {"feet": {}, "below_floor": []}
    for ob in parts(scene):
        lo, _ = world_box(ob)
        if ob.name in names:
            out["feet"][ob.name] = round(lo.z - floor, 6)
        if lo.z < floor - tol:
            out["below_floor"].append((ob.name, round(lo.z - floor, 6)))
    out["ok"] = all(abs(v) <= tol for v in out["feet"].values()) and not out["below_floor"]
    return out


def mirror_x(scene, tol=0.001):
    """Each part's box mirrored across X = 0 must match a part's box (itself or its partner)."""
    boxes = {ob.name: world_box(ob) for ob in parts(scene)}
    unmatched = []
    for name, (lo, hi) in boxes.items():
        mlo = Vector((-hi.x, lo.y, lo.z))
        mhi = Vector((-lo.x, hi.y, hi.z))
        best, best_err = None, math.inf
        for other, (olo, ohi) in boxes.items():
            err = max((mlo - olo).length, (mhi - ohi).length)
            if err < best_err:
                best, best_err = other, err
        if best_err > tol:
            unmatched.append((name, best, round(best_err, 4)))
    return {"ok": not unmatched, "unmatched": unmatched}


def connections(collide_frame):
    """Graph of touching parts from a collide frame result: groups and loose parts."""
    names = set()
    links = {}
    for p in collide_frame["pairs"]:
        a, b = p["objects"]
        names.update((a, b))
        if p["status"] in ("touching", "poke-through"):
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)
    groups, seen = [], set()
    for n in sorted(names):
        if n in seen:
            continue
        stack, group = [n], set()
        while stack:
            x = stack.pop()
            if x in group:
                continue
            group.add(x)
            stack.extend(links.get(x, ()))
        seen |= group
        groups.append(sorted(group))
    loose = sorted(n for n in names if n not in links)
    return {"groups": groups, "loose": loose, "links": {k: sorted(v) for k, v in links.items()}}


def overall_size(scene):
    boxes = [world_box(ob) for ob in parts(scene)]
    lo = Vector([min(b[0][i] for b in boxes) for i in range(3)])
    hi = Vector([max(b[1][i] for b in boxes) for i in range(3)])
    return lo, hi


def world_verts(ob, depsgraph=None):
    dg = depsgraph or bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    m = ev.matrix_world
    vs = [m @ v.co for v in me.vertices]
    tris = [tuple(t.vertices) for t in me.loop_triangles]
    ev.to_mesh_clear()
    return vs, tris


def mirror_self(scene, names, axis=1, tol=0.001):
    """Each named part mirrored across its axis = 0 plane must land on its own surface.
    Returns {name: largest distance of a mirrored point from the surface}."""
    from mathutils.bvhtree import BVHTree
    out = {}
    for n in names:
        vs, tris = world_verts(scene.objects[n])
        bvh = BVHTree.FromPolygons(vs, tris, all_triangles=True)
        worst = 0.0
        for v in vs:
            m = v.copy()
            m[axis] = -m[axis]
            hit = bvh.find_nearest(m)
            worst = max(worst, hit[3])
        out[n] = round(worst, 6)
    return {"ok": all(v <= tol for v in out.values()), "parts": out}


def wheel_fit(ob, bins=72):
    """How round and true a wheel part is: plane and centre fitted to its vertices, then the
    outermost radius and its sideways position in every 5 degree slice."""
    import numpy as np
    vs, _ = world_verts(ob)
    a = np.array([tuple(v) for v in vs])
    c = a.mean(axis=0)
    _, _, vt = np.linalg.svd(a - c, full_matrices=False)
    n = vt[2]
    e1 = vt[0]
    e2 = np.cross(n, e1)
    d = a - c
    x, y, h = d @ e1, d @ e2, d @ n
    r = np.hypot(x, y)
    ang = ((np.degrees(np.arctan2(y, x)) + 360) % 360 * bins / 360).astype(int) % bins
    outer, side = np.zeros(bins), np.zeros(bins)
    for b in range(bins):
        sel = ang == b
        if sel.any():
            outer[b] = r[sel].max()
            rim = sel & (r >= outer[b] - 1e-4)
            side[b] = h[rim].mean()   # middle of the outermost edge (a flat rim top has two)
    got = outer > 0
    return {"centre": [round(float(v), 6) for v in c], "normal": [round(float(v), 6) for v in n],
            "radius": round(float(outer[got].mean()), 6),
            "out_of_round": round(float(outer[got].max() - outer[got].min()), 6),
            "wobble": round(float(side[got].max() - side[got].min()), 6)}
