"""Small mesh builders for the models: tubes along paths, revolved profiles, plates, lofts.

All builders take millimetres and return (verts, faces) parts; obj() joins parts into one
Blender object in metres with outward normals. boolean() applies an exact Boolean.
"""

import math

import bpy
import bmesh
from mathutils import Vector

MM = 0.001


def join(*parts):
    verts, faces = [], []
    for v, f in parts:
        off = len(verts)
        verts += [Vector(p) for p in v]
        faces += [tuple(i + off for i in face) for face in f]
    return verts, faces


def obj(name, *parts, scene=None):
    verts, faces = join(*parts)
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v * MM) for v in verts], [], faces)
    me.validate()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (scene or bpy.context.scene).collection.objects.link(ob)
    return ob


def boolean(target, operand_parts, op):
    """Exact Boolean of target with all operand parts (joined, overlaps resolved), applied."""
    operand = obj(target.name + "_op", *operand_parts)
    mod = target.modifiers.new("bool", "BOOLEAN")
    mod.operation = op
    mod.solver = "EXACT"
    mod.object = operand
    mod.use_self = op == "UNION"
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(target.evaluated_get(dg))
    target.modifiers.remove(mod)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-7, edges=bm.edges)
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose + [e for e in bm.edges if not e.link_faces], context="VERTS")
    bm.to_mesh(me)
    bm.free()
    old = target.data
    target.data = me
    me.name = target.name
    bpy.data.meshes.remove(old)
    bpy.data.objects.remove(operand)
    return target


def centre_origin(ob):
    """Move the object's origin to the centre of its bounding box (geometry stays put)."""
    vs = [v.co for v in ob.data.vertices]
    c = Vector([(min(v[i] for v in vs) + max(v[i] for v in vs)) / 2 for i in range(3)])
    for v in ob.data.vertices:
        v.co -= c
    ob.location = c
    return ob


def sweep(pts, radii, segs=16, up=None, caps=True):
    """A tube along a polyline (parallel-transported rings), closed with end caps."""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    if isinstance(radii, (int, float)):
        radii = [radii] * n
    tang = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = (pts[i + 1] - pts[i]).normalized() + (pts[i] - pts[i - 1]).normalized()
        tang.append(t.normalized())
    t0 = tang[0]
    ref = Vector(up) if up else (Vector((0, 0, 1)) if abs(t0.z) < 0.9 else Vector((1, 0, 0)))
    N = (ref - t0 * ref.dot(t0)).normalized()
    verts, faces = [], []
    for i in range(n):
        if i:
            N = (N - tang[i] * N.dot(tang[i])).normalized()
        B = tang[i].cross(N)
        for k in range(segs):
            a = 2 * math.pi * k / segs
            verts.append(pts[i] + (N * math.cos(a) + B * math.sin(a)) * radii[i])
    for i in range(n - 1):
        for k in range(segs):
            k1 = (k + 1) % segs
            faces.append((i * segs + k, i * segs + k1, (i + 1) * segs + k1, (i + 1) * segs + k))
    if caps:
        c0 = len(verts)
        verts.append(pts[0].copy())
        c1 = len(verts)
        verts.append(pts[-1].copy())
        last = (n - 1) * segs
        for k in range(segs):
            k1 = (k + 1) % segs
            faces.append((c0, k1, k))
            faces.append((c1, last + k, last + k1))
    return verts, faces


def smooth_path(pts, sub=4):
    """Catmull-Rom curve through the points, sub points per span."""
    pts = [Vector(p) for p in pts]
    out = []
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i else pts[0] * 2 - pts[1]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else pts[-1] * 2 - pts[-2]
        for s in range(sub):
            t = s / sub
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1].copy())
    return out


def revolve(profile, segs=64, origin=(0, 0, 0), axis=(0, 1, 0), e1=(1, 0, 0), e2=(0, 0, 1)):
    """Revolve a closed (r, h) profile around an axis. Ring 0 points along -e2 (down for Y axis)."""
    o, ax, e1, e2 = Vector(origin), Vector(axis), Vector(e1), Vector(e2)
    m = len(profile)
    verts, faces = [], []
    for j in range(segs):
        a = -math.pi / 2 + 2 * math.pi * j / segs
        d = e1 * math.cos(a) + e2 * math.sin(a)
        for r, h in profile:
            verts.append(o + ax * h + d * r)
    for j in range(segs):
        j1 = (j + 1) % segs
        for i in range(m):
            i1 = (i + 1) % m
            faces.append((j * m + i, j * m + i1, j1 * m + i1, j1 * m + i))
    return verts, faces


def _frame(origin, ea, eb, ew):
    o, ea, eb, ew = Vector(origin), Vector(ea), Vector(eb), Vector(ew)
    return lambda a, b, w: o + ea * a + eb * b + ew * w


def prism(outline, w0, w1, origin=(0, 0, 0), ea=(1, 0, 0), eb=(0, 0, 1), ew=(0, 1, 0)):
    """A flat part: 2D outline (a, b) extruded from w0 to w1. Default plane is XZ, thickness along Y."""
    f = _frame(origin, ea, eb, ew)
    n = len(outline)
    verts = [f(a, b, w0) for a, b in outline] + [f(a, b, w1) for a, b in outline]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    for i in range(n):
        i1 = (i + 1) % n
        faces.append((i, i1, n + i1, n + i))
    return verts, faces


def ring_prism(outline, inner_r, w0, w1, origin=(0, 0, 0), ea=(1, 0, 0), eb=(0, 0, 1), ew=(0, 1, 0)):
    """Like prism, with a round hole: outline must be star-shaped around (0, 0)."""
    f = _frame(origin, ea, eb, ew)
    n = len(outline)
    inner = []
    for a, b in outline:
        ang = math.atan2(b, a)
        inner.append((inner_r * math.cos(ang), inner_r * math.sin(ang)))
    verts = ([f(a, b, w0) for a, b in outline] + [f(a, b, w1) for a, b in outline]
             + [f(a, b, w0) for a, b in inner] + [f(a, b, w1) for a, b in inner])
    o0, o1, i0, i1 = 0, n, 2 * n, 3 * n
    faces = []
    for k in range(n):
        k1 = (k + 1) % n
        faces += [(o0 + k, o0 + k1, i0 + k1, i0 + k), (o1 + k, i1 + k, i1 + k1, o1 + k1),
                  (o0 + k, o1 + k, o1 + k1, o0 + k1), (i0 + k, i0 + k1, i1 + k1, i1 + k)]
    return verts, faces


def box(lo, hi):
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    verts = [Vector(v) for v in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                 (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return verts, faces


def loft(sections):
    """Closed loops of equal length joined in order, ends capped with fans."""
    m = len(sections[0])
    verts = [Vector(p) for s in sections for p in s]
    faces = []
    for i in range(len(sections) - 1):
        for k in range(m):
            k1 = (k + 1) % m
            faces.append((i * m + k, i * m + k1, (i + 1) * m + k1, (i + 1) * m + k))
    for idx in (0, len(sections) - 1):
        c = Vector([sum(p[j] for p in sections[idx]) / m for j in range(3)])
        ci = len(verts)
        verts.append(c)
        for k in range(m):
            faces.append((ci, idx * m + k, idx * m + (k + 1) % m))
    return verts, faces


def arc(cx, cy, r, a0, a1, n):
    """Points on a circle from angle a0 to a1 (degrees), n points."""
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / (n - 1))),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / (n - 1)))) for i in range(n)]
