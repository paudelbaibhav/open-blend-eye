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
