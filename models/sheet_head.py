"""Build a dragon head the way a studio modeller does: from the sheet's own outlines (build log step 32).

    python models/sheet_head.py --out head.blend [--voxel 0.006]

The old heads were made from boxes and cones and then nudged a few millimetres at a time, so they
could never become the sheet's head. This file starts over the way a modeller works with blueprints:

1. Trace: the sheet's side and front head views are read on a grid, and the outline is written
   down as numbers (TRACE below), in the sheet's own pixels. Nothing here is guessed from the old
   model.
2. Block the big masses: the skull and upper snout as one lofted shell (cross sections whose top,
   bottom and widths come straight from the trace), the lower jaw as its own shell so the mouth can
   open, and the neck.
3. Add the secondary masses like clay strips: brow ridges over deep-set eyes, the nose bridge,
   nostril bulbs, the cheek ridge, the chin.
4. Fuse and smooth: one voxel remesh joins each shell into a single sculptable surface (the
   "dyntopo/remesh then sculpt" step artists use), then a smoothing pass softens the joins.
5. Carve: eye sockets and nostrils are pressed in, the way a sculpt brush would.
6. Separate pieces: horns (ridged tubes along the traced curve), the crown, cheek and neck frills
   (curved blades), teeth, eyes.

All sizes are in the side view's pixels and turned into Blender units by S, so the new head is the
size of the old one (nose 0.92 units in front of the jaw's back) and sits where the old head sits in
the rig's rest pose (snout towards -Y, up is +Z). The untouched quad loft is kept in the file too
(collection Sheet_Head_Base), for a later retopology and rig.
"""

import math
import sys

import bpy  # noqa: I001  (bpy first: it makes bmesh importable)
import bmesh
import numpy as np
from mathutils import Vector

# ---------------------------------------------------------------- trace (sheet pixels)
# Side view: x to the right (back of the head), y down. Nose tip at (20, 238), eye at (117, 187).
# Front view widths are already turned into side pixels (front pixels x 0.867, matched on eye-to-chin).
S = 0.0066
NX, NY = 20.0, 238.0
Y0, Z0 = -1.82, 32.55
CORNER_X = 140.0
HINGE = (150.0, 247.0)

# x, top y, bottom y, half width at top, middle, bottom
UPPER = [
    (17, 236, 250, 5, 7, 6),
    (22, 222, 258, 12, 18, 16),
    (32, 212, 262, 15, 24, 24),
    (45, 205, 259, 14, 24, 27),
    (60, 198, 256, 14, 22, 27),
    (80, 189, 251, 17, 27, 31),
    (95, 182, 248, 21, 33, 36),
    (110, 175, 245, 27, 41, 41),
    (125, 170, 242, 31, 47, 45),
    (140, 165, 242, 33, 51, 48),
    (155, 160, 246, 34, 52, 48),
    (170, 158, 252, 33, 50, 45),
    (185, 160, 256, 30, 45, 40),
    (198, 166, 258, 26, 40, 36),
    (206, 176, 254, 18, 30, 26),
]
LOWER = [
    (31, 264, 269, 6, 7, 5),
    (36, 262, 276, 14, 15, 10),
    (45, 261, 280, 20, 20, 13),
    (58, 260, 282, 24, 23, 15),
    (75, 255, 280, 28, 27, 18),
    (95, 251, 274, 33, 32, 22),
    (115, 248, 267, 39, 37, 26),
    (135, 246, 260, 44, 41, 29),
    (152, 246, 256, 42, 38, 28),
    (160, 247, 254, 30, 28, 20),
]
# neck: centre x, centre y, half depth (side), half width (front)
NECK = [(180, 212, 45, 38), (205, 245, 60, 40), (225, 290, 72, 42), (240, 340, 82, 44), (248, 400, 88, 46),
        (252, 480, 90, 47)]

EYE = (117, 187, 27, 9.0)  # x, y, lateral, radius (step 33: 7.5 -> 9, the sheet's eye reads bigger)
# clay strips: (x, y, lateral) start, end, radius start, radius end
STRIPS = {
    "brow": ((96, 181, 19), (142, 166, 43), 9.5, 12.5),  # step 33: heavier ridge over the eye
    "brow_out": ((128, 174, 36), (162, 166, 46), 8, 6),
    "bridge": ((30, 212, 0), (104, 180, 0), 5, 6),
    "nose_bulb": ((30, 226, 14), (40, 222, 15), 9, 7),
    "cheek": ((70, 250, 27), (152, 232, 49), 5, 8),
    "cheek_low": ((100, 252, 36), (160, 244, 48), 5, 7),
    "chin": ((36, 272, 0), (60, 278, 0), 9, 6),
    "jaw_ridge": ((60, 274, 20), (140, 258, 40), 4, 6),
}
HORN = [  # lateral, x, y, radius (front view lateral, side view x and y)
    (38, 150, 160, 16), (58, 166, 130, 16.5), (88, 190, 106, 15), (116, 216, 90, 12.5),
    (128, 242, 72, 10), (120, 266, 52, 7), (102, 284, 36, 3.8), (86, 298, 26, 1.1),
]
# spikes: base (x, y, lateral), direction (dx, dy, dlat) in side pixels, length, width
SPIKES = []
CROWN = [(98, 52), (112, 70), (126, 92), (140, 88), (154, 86), (168, 86), (182, 84), (196, 78)]
_jit = np.random.default_rng(7)
for i, (x, ln) in enumerate(CROWN):
    top = np.interp(x, [u[0] for u in UPPER], [u[1] for u in UPPER])
    j = 1.0 + 0.12 * (_jit.random() - 0.5)
    # step 33: the sheet's crown is rows of broad, thick plates that overlap like roof tiles,
    # not one row of thin blades: a centre plate, two side rows, and a short under-plate between
    SPIKES.append(((x, top + 4, 0), (0.42 + 0.005 * (x - 98), -1.0, 0.0), ln * 0.82 * j, ln * 0.55, "plate"))
    for lat, out, lf in ((13, 0.3, 0.74), (26, 0.62, 0.62)):
        if lat > 20 and x < 135:  # step 33: the side row grew out of the eye; it starts behind it
            continue
        SPIKES.append(((x + 5, top + 6 + lat * 0.3, lat), (0.42 + 0.004 * (x - 98), -1.0, out), ln * lf * j,
                       ln * 0.5, "plate"))
    if i < len(CROWN) - 1:
        SPIKES.append(((x + 7, top + 5, 7), (0.9, -1.0, 0.25), ln * 0.45, ln * 0.5, "plate"))
for (x, y, lat, d, ln) in [  # brow, cheek frills, jaw
    (102, 172, 30, (0.7, -1.0, 0.5), 14), (114, 169, 36, (0.8, -1.0, 0.7), 18),
    (140, 188, 44, (0.8, -0.7, 1.0), 56), (150, 202, 47, (0.8, -0.35, 1.0), 72), (156, 216, 48, (0.8, 0.0, 1.0), 78),
    (155, 231, 48, (0.85, 0.3, 0.95), 76), (148, 245, 46, (0.9, 0.6, 0.8), 64),
    (132, 257, 40, (0.85, 0.6, 0.6), 48), (112, 263, 34, (0.8, 0.7, 0.45), 28),
    (88, 268, 28, (0.7, 0.8, 0.4), 16),
]:
    SPIKES.append(((x, y, lat), d, ln, ln * 0.5, "frill"))
for (x, y, d, ln) in [(48, 280, (0.25, 1.0, 0.0), 22), (70, 280, (0.35, 1.0, 0.1), 14), (93, 274, (0.4, 1.0, 0.15), 11)]:
    SPIKES.append(((x, y, 0 if x == 48 else 12), d, ln, ln * 0.4))
    if x != 48:
        SPIKES.append(((x, y, -12), (d[0], d[1], -d[2]), ln, ln * 0.4))
SPIKES.append(((27, 215, 0), (0.45, -1.0, 0.0), 13, 6))
for (x, y, ln) in [(208, 175, 80), (222, 205, 100), (236, 240, 110), (250, 280, 112), (262, 320, 108), (270, 365, 100), (276, 410, 92)]:
    SPIKES.append(((x, y, 0), (1.0, -0.55, 0.0), ln, ln * 0.42))
    SPIKES.append(((x - 4, y + 12, 24), (1.0, -0.35, 0.5), ln * 0.8, ln * 0.4))
# teeth: x, upper length; lower teeth are shorter
TEETH_UP = [(29, 9), (37, 18), (46, 9), (55, 8), (65, 13), (75, 8), (85, 7), (95, 6), (105, 5), (115, 4)]
TEETH_LO = [(38, 9), (48, 15), (58, 8), (68, 8), (78, 11), (88, 7), (98, 6), (108, 5)]


def W(x, y, lat=0.0):
    """Sheet side pixels (and lateral pixels) to Blender world coordinates."""
    return Vector((lat * S, Y0 + (x - NX) * S, Z0 - (y - NY) * S))


HEAD_CENTRE = None


def interp_station(table, x):
    xs = [t[0] for t in table]
    return [float(np.interp(x, xs, [t[i] for t in table])) for i in range(1, 6)]


# ---------------------------------------------------------------- mesh helpers
def new_obj(name, bm, coll):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def section_ring(x, top, bot, hwt, hwm, hwb, m=32, n=2.6):
    """One cross section: a rounded box (superellipse) whose width changes from top to bottom."""
    zc, hh = (top + bot) / 2.0, (bot - top) / 2.0
    pts = []
    for k in range(m):
        t = 2 * math.pi * k / m
        u, v = math.cos(t), math.sin(t)
        su = math.copysign(abs(u) ** (2.0 / n), u)
        sv = math.copysign(abs(v) ** (2.0 / n), v)
        hw = hwm + (hwt - hwm) * sv if sv > 0 else hwm + (hwb - hwm) * (-sv)
        pts.append(W(x, zc - hh * sv, hw * su))
    return pts


def loft(name, rings, coll):
    """Quads between consecutive rings, with fan caps at both ends."""
    bm = bmesh.new()
    vr = [[bm.verts.new(p) for p in r] for r in rings]
    m = len(rings[0])
    for a, b in zip(vr, vr[1:]):
        for k in range(m):
            bm.faces.new((a[k], a[(k + 1) % m], b[(k + 1) % m], b[k]))
    for r, rev in ((vr[0], True), (vr[-1], False)):
        c = bm.verts.new(sum((v.co for v in r), Vector()) / m)
        for k in range(m):
            f = (r[(k + 1) % m], r[k], c) if rev else (r[k], r[(k + 1) % m], c)
            bm.faces.new(f)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return new_obj(name, bm, coll)


def shell(name, table, coll, step=4.0, m=32):
    xs = np.arange(table[0][0], table[-1][0] + 0.01, step)
    rings = [section_ring(x, *interp_station(table, x), m=m) for x in xs]
    return loft(name, rings, coll)


def tube(name, spine, radii, coll, m=16, ridges=0.0, flat=1.0, thin=None, ring_k=0.0, sub=6):
    """A tube along a path of points; radius per point; optional ridge bands (horns) and flattening (blades)."""
    spine = [Vector(p) for p in spine]
    # Catmull-Rom resample
    pts, rad = [], []
    ext = [spine[0] * 2 - spine[1]] + spine + [spine[-1] * 2 - spine[-2]]
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for j in range(sub):
            t = j / float(sub)
            pts.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
            rad.append(radii[i - 1] + (radii[i] - radii[i - 1]) * t)
    pts.append(spine[-1])
    rad.append(radii[-1])
    bm = bmesh.new()
    rings = []
    up = Vector((0, 0, 1))
    for i, p in enumerate(pts):
        tdir = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if thin is not None:
            nrm = (thin - tdir * thin.dot(tdir)).normalized()
            side = tdir.cross(nrm).normalized()
        else:
            side = tdir.cross(up)
            if side.length < 1e-4:
                side = tdir.cross(Vector((0, 1, 0)))
            side.normalize()
            nrm = side.cross(tdir).normalized()
        r = rad[i]
        if ridges:
            r *= 1.0 + ridges * (0.5 + 0.5 * math.cos(i * 2 * math.pi / 3.0))
        if ring_k:
            # step 35: the sheet's horn is a stack of rings, each one flaring at its root end and
            # tucking under the next, so every ring is a ledge (a sawtooth along the horn)
            f = (i / 5.0) % 1.0
            r *= 1.0 + ring_k * (0.16 * (1 - f) ** 2 - 0.05)
        ring = []
        for k in range(m):
            a = 2 * math.pi * k / m
            ring.append(bm.verts.new(p + side * math.cos(a) * r + nrm * math.sin(a) * r * flat))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(m):
            bm.faces.new((a[k], a[(k + 1) % m], b[(k + 1) % m], b[k]))
    c0 = bm.verts.new(pts[0])
    for k in range(m):
        bm.faces.new((rings[0][(k + 1) % m], rings[0][k], c0))
    c1 = bm.verts.new(pts[-1] + (pts[-1] - pts[-2]).normalized() * rad[-1])
    for k in range(m):
        bm.faces.new((rings[-1][k], rings[-1][(k + 1) % m], c1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return new_obj(name, bm, coll)


def neck_loft(coll, m=40):
    """Step 35: the leaning neck as level slices (a tube along a bent spine folds into itself where the
    spine turns). Each slice: front and back edge from the NECK table, width from the front view, a
    rounded section a little fuller at the back."""
    ys = np.arange(200.0, 492.0, 5.0)
    ny = [n[1] for n in NECK]
    fr = np.interp(ys, ny, [n[0] - n[2] for n in NECK])
    bk = np.interp(ys, ny, [n[0] + n[2] for n in NECK])
    hw = np.interp(ys, ny, [n[3] for n in NECK])
    rings = []
    for y, f, b, w in zip(ys, fr, bk, hw):
        xc, hd = (f + b) / 2, (b - f) / 2
        ring = []
        for k in range(m):
            t = 2 * math.pi * k / m
            u, v = math.cos(t), math.sin(t)
            su = math.copysign(abs(u) ** (2 / 2.3), u)
            sv = math.copysign(abs(v) ** (2 / 2.3), v)
            ww = w * (1.0 + 0.08 * su)  # fuller toward the back (muscle), the throat a little narrower
            ring.append(W(xc + hd * su, y, ww * sv))
        rings.append(ring)
    return loft("Neck", rings, coll)


def capsule(name, a, b, ra, rb, coll):
    pa, pb = W(*a), W(*b)
    spine = [pa + (pb - pa) * t for t in (0.0, 0.33, 0.66, 1.0)]
    radii = [S * (ra + (rb - ra) * t) for t in (0.0, 0.33, 0.66, 1.0)]
    ob = tube(name, spine, radii, coll, m=16)
    # round ends: add spheres
    for p, r in ((pa, radii[0]), (pb, radii[-1])):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=r)
        bmesh.ops.translate(bm, verts=bm.verts, vec=p)
        s = new_obj(name + "_end", bm, coll)
        join(ob, [s])
    return ob


def sphere(name, c, r, coll, scale=(1, 1, 1), turn=0.0):
    from mathutils import Matrix

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=r)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    if turn:
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(turn, 3, "Z"))
    bmesh.ops.translate(bm, verts=bm.verts, vec=c)
    return new_obj(name, bm, coll)


def join(target, others):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in others + [target]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.join()
    return target


def mirror_copy(ob):
    """Mirror across X (the dragon's left/right) and join, like a Mirror modifier applied."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    ret = bmesh.ops.duplicate(bm, geom=geom)
    dv = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.scale(bm, vec=(-1, 1, 1), verts=dv)
    df = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMFace)]
    bmesh.ops.reverse_faces(bm, faces=df)
    bm.to_mesh(me)
    bm.free()


def remesh(ob, voxel):
    m = ob.modifiers.new("Remesh", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = voxel
    m.adaptivity = 0.0
    m.use_smooth_shade = True
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=m.name)


def smooth(ob, iters=6, factor=0.5):
    """Laplacian smooth like a light Smooth brush over everything (keeps the volume roughly)."""
    m = ob.modifiers.new("Smooth", "CORRECTIVE_SMOOTH")
    m.iterations = iters
    m.factor = factor
    m.smooth_type = "SIMPLE"
    m.use_only_smooth = True
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=m.name)


def press(ob, centre, radius, depth, normal_only=True):
    """A sculpt stroke: push vertices inside a ball along their normals (negative depth carves)."""
    me = ob.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    nr = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("normal", nr)
    nr = nr.reshape(-1, 3)
    c = np.array(centre)
    d = np.linalg.norm(co - c, axis=1) / radius
    w = np.clip(1 - d, 0, 1)
    w = w * w * (3 - 2 * w)
    co += nr * (w * depth)[:, None]
    me.vertices.foreach_set("co", co.ravel())
    me.update()


def vert_arrays(ob):
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    nr = np.empty(n * 3)
    me.vertices.foreach_get("normal", nr)
    return co.reshape(-1, 3), nr.reshape(-1, 3)


def set_co(ob, co):
    ob.data.vertices.foreach_set("co", co.ravel())
    ob.data.update()


def to_px(co):
    """World back to sheet side pixels: (x, y, lateral)."""
    return np.c_[NX + (co[:, 1] - Y0) / S, NY - (co[:, 2] - Z0) / S, co[:, 0] / S]


def plates(ob, size_px, depth_px, seed=1, mask=None, shingle=0.7):
    """Scale plates like a sculptor's stamp: Voronoi cells over the surface, a groove along every
    cell edge and a slight dome in each cell. size_px may vary over the head (a function of pixels).
    Step 33: each plate also rises toward its back edge (shingle) so they overlap like roof tiles,
    and every vertex keeps its plate's id (scale_cell) and how close it is to a seam (scale_edge)
    for the paint."""
    from mathutils import kdtree

    co, nr = vert_arrays(ob)
    px = to_px(co)
    rng = np.random.default_rng(seed)
    if mask is None:
        mask = np.ones(len(co), bool)
    idx = np.flatnonzero(mask)
    sz = size_px(px[idx])
    # step 33: one seed per plate's area (the old 6x made plates a third of the size the sheet shows)
    keep = rng.random(len(idx)) < (1.0 / np.maximum(sz, 1.0) ** 2) * 1.1
    seeds = co[idx[keep]]
    cell_rand = rng.random(len(seeds))
    kd = kdtree.KDTree(len(seeds))
    for i, p in enumerate(seeds):
        kd.insert(p, i)
    kd.balance()
    disp = np.zeros(len(co))
    edge = np.zeros(len(co))
    cell = np.full(len(co), 0.5)
    for j, i in enumerate(idx):
        (p1, i1, d1), (p2, _, d2) = kd.find_n(co[i], 2)
        sep = max((p2 - p1).length, 1e-9)
        e = (d2 * d2 - d1 * d1) / (2 * sep) / S  # true distance to the cell edge, pixels
        w = sz[j] * 0.05
        g = math.exp(-(e / w) ** 2)
        # "back" is toward the neck on the head, down the neck on the neck
        back = Vector((0, 1.0, -0.2)) if px[i, 0] < 190 else Vector((0, 0.35, -1.0))
        rel = (Vector(co[i]) - p1).dot(back.normalized()) / (S * sz[j] * 0.5)
        sh = min(max(0.5 + 0.5 * rel, 0.0), 1.0)
        disp[i] = (-depth_px * g + depth_px * 0.35 * min(e / (sz[j] * 0.5), 1.0)
                   + depth_px * shingle * sh * (1 - g))
        edge[i] = g
        cell[i] = cell_rand[i1]
    co += nr * (disp * S)[:, None]
    set_co(ob, co)
    old_e = ob.data.attributes.get("scale_edge")
    if old_e is not None:  # a second pass (belly) keeps the first pass's values where it did not touch
        prev = np.empty(len(co))
        old_e.data.foreach_get("value", prev)
        edge = np.where(mask, edge, prev)
        prevc = np.empty(len(co))
        ob.data.attributes["scale_cell"].data.foreach_get("value", prevc)
        cell = np.where(mask, cell, prevc)
    set_float(ob, "scale_edge", edge)
    set_float(ob, "scale_cell", cell)


def shingle_scales(ob, size_px, depth_px, seed=1, mask=None):
    """Step 35: the sheet's scales: pointed plates in staggered rows that overlap like roof tiles, the
    tip of each row lying over the root of the next (where the step 33 stamp gave Voronoi cells, which
    read as cracked tiles). Scales point back along the head and down the neck.

    Each vertex is mapped to a flat (a, b) page by the way its surface faces (side, top/bottom,
    back), b running the way the tips point. Rows sit every 0.55 scale along b, scales every 0.9 across,
    every other row shifted by half. A scale is a pointed arch from its root (u 0) to its tip (u 1);
    where scales overlap, the one from the row nearer the root lies on top. The plate rises toward its
    tip (it lifts off the skin like a real scale), a groove runs around its free edge, a low keel runs
    down its middle. Kept per vertex for the paint: scale_cell (a shade per scale), scale_edge (near
    the free edge), scale_u (root to tip)."""
    co, nr = vert_arrays(ob)
    px = to_px(co)
    if mask is None:
        mask = np.ones(len(co), bool)
    sz = size_px(px)
    neck = (px[:, 0] > 185) & (px[:, 1] > 205)
    ax = np.abs(nr)
    side = ax[:, 0] >= np.maximum(ax[:, 1], ax[:, 2]) * 0.9
    topbot = (ax[:, 2] > ax[:, 1]) & ~side
    # pages: (a across, b along the tips)
    a = np.where(side, px[:, 1], px[:, 2])
    b = px[:, 0].copy()
    a = np.where(neck & side, px[:, 0], a)
    b = np.where(neck & side, px[:, 1], b)
    a = np.where(neck & ~side, px[:, 2], a)
    b = np.where(neck & ~side, px[:, 1] + 0.3 * px[:, 0], b)
    a = np.where(~neck & topbot, px[:, 2], a)
    # a different page per facing: shift so the seams between pages do not line up rows
    page = np.where(side, 0, np.where(topbot, 1, 2)) + np.where(neck, 3, 0)
    a = a + page * 7.31
    w = sz * 0.9
    h = sz * 0.55
    Lh = sz * 1.0
    rng = np.random.default_rng(seed)
    best_j = np.full(len(co), np.inf)
    u_out = np.zeros(len(co))
    v_out = np.zeros(len(co))
    e_out = np.full(len(co), 9.0)
    cell = np.full(len(co), 0.5)
    jn = np.floor(b / h)
    for dj in range(0, 3):
        j = jn - dj
        b0 = j * h
        off = (j % 2) * 0.5
        i = np.round(a / w - off)
        a0 = (i + off) * w
        u = (b - b0) / Lh
        hw = w * 0.62 * np.interp(u, [0, 0.15, 0.45, 0.75, 1.0], [0.55, 0.9, 1.0, 0.62, 0.0])
        d = np.abs(a - a0)
        inside = (u >= 0) & (u <= 1) & (d < hw)
        take = inside & (j < best_j)
        best_j[take] = j[take]
        u_out[take] = u[take]
        v_out[take] = (d / np.maximum(hw, 1e-6))[take]
        # distance (pixels) to the free edge: across to the side edge, or down to the tip
        e = np.minimum(hw - d, (1 - u) * Lh * 0.6)
        e_out[take] = e[take]
        hsh = np.sin(i * 12.9898 + j * 78.233 + page * 3.7) * 43758.5453
        cell[take] = (hsh - np.floor(hsh))[take]
    got = np.isfinite(best_j)
    wgt = np.clip(e_out / (sz * 0.09), 0, 1)
    groove = 1 - wgt ** 0.6
    lift = np.clip(u_out, 0, 1) ** 1.3
    keel = np.exp(-(v_out / 0.25) ** 2) * np.clip(u_out * 1.4, 0, 1)
    disp = depth_px * (0.85 * lift + 0.25 * keel - 1.0 * groove)
    disp[~got] = -depth_px * 0.6
    disp[~mask] = 0.0
    co += nr * (disp * S)[:, None]
    set_co(ob, co)
    edge = np.where(mask, groove * got, 0.0)
    old_e = ob.data.attributes.get("scale_edge")
    if old_e is not None:
        prev = np.empty(len(co))
        old_e.data.foreach_get("value", prev)
        edge = np.where(mask, edge, prev)
    set_float(ob, "scale_edge", edge)
    set_float(ob, "scale_cell", np.where(mask, cell, 0.5))
    set_float(ob, "scale_u", np.where(mask & got, u_out, 0.5))


def belly_scutes(ob, depth_px=2.2, period=30.0):
    """The neck's front: wide chevron plates, one groove every period pixels (the sheet's belly)."""
    co, nr = vert_arrays(ob)
    px = to_px(co)
    front = (px[:, 1] > 262) & (nr[:, 1] < -0.25) & (np.abs(px[:, 2]) < 40)
    t = (px[:, 1] - np.abs(px[:, 2]) * 0.55) / period
    f = t - np.floor(t)
    groove = np.exp(-((f - 0.0) / 0.08) ** 2) + np.exp(-((f - 1.0) / 0.08) ** 2)
    edge = np.clip((40 - np.abs(px[:, 2])) / 10.0, 0, 1)
    disp = (-depth_px * groove + depth_px * 0.4 * f) * edge
    co[front] += nr[front] * (disp[front] * S)[:, None]
    set_co(ob, co)


def set_paint(ob, rgb):
    """Store a per-vertex colour as the 'paint' attribute (the colour views read it)."""
    a = ob.data.color_attributes.get("paint") or ob.data.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
    a.data.foreach_set("color", np.hstack([rgb, np.ones((len(rgb), 1))]).ravel())


def set_float(ob, name, vals):
    a = ob.data.attributes.get(name) or ob.data.attributes.new(name, "FLOAT", "POINT")
    a.data.foreach_set("value", np.asarray(vals, dtype=float))


def plate_blade(name, base, d, ln, wd, coll, thin, curl=0.18, thick=0.42, m=12, sweep=0.0, droop=1.0):
    """Step 33: a chunky horn-plate (the sheet's crown and frills), not a thin blade.
    Leaf outline (widest a quarter of the way up, then a long point), a diamond cross section with a
    ridge down the middle, the tip curling back. Each vertex keeps how far up the plate it is (t_len)
    and how near the rim (t_rim), so the paint can darken the tip and light the edges like the sheet."""
    bend = Vector((0, 1, 0)) * curl
    nseg = 9
    ts = np.linspace(0.0, 1.0, nseg)
    prof = np.interp(ts, [0, 0.22, 0.45, 0.7, 0.88, 1.0], [0.8, 1.0, 0.82, 0.48, 0.2, 0.02])
    if sweep:
        # step 35: a hand-drawn plate is a flame or a claw, not a leaf: the spine bends back along its
        # whole length (more toward the tip), the leading edge bulges and the trailing edge hollows
        nseg = 17
        ts = np.linspace(0.0, 1.0, nseg)
        prof = np.interp(ts, [0, 0.15, 0.4, 0.65, 0.85, 1.0], [0.85, 1.0, 0.8, 0.5, 0.22, 0.02])
        back = Vector((0, 1.0, -0.35 * droop)).normalized()
        bend = (back - d * back.dot(d)) * (0.9 * sweep) + Vector((0, 0, -1)) * 0.25 * sweep * droop
    bm = bmesh.new()
    tl = bm.verts.layers.float.new("t_len")
    tr = bm.verts.layers.float.new("t_rim")
    rings = []
    if sweep:
        # integrate the bent spine so the plate keeps its length
        pts, p, step = [], base - d * (S * wd * 0.35), S * ln / (nseg - 1)
        for t in ts:
            pts.append(p.copy())
            p = p + (d + bend * (t ** 1.6) * 1.6).normalized() * step
    else:
        pts = [base - d * (S * wd * 0.35) + (d + bend * t * t).normalized() * (S * ln * t) for t in ts]
    last = nseg - 1
    for i, (t, p) in enumerate(zip(ts, pts)):
        tdir = (pts[min(i + 1, last)] - pts[max(i - 1, 0)]).normalized()
        nrm = (thin - tdir * thin.dot(tdir)).normalized()
        side = tdir.cross(nrm).normalized()
        r = S * wd * 0.5 * prof[i]
        ring = []
        for k in range(m):
            a = 2 * math.pi * k / m
            u, v = math.cos(a), math.sin(a)
            su = math.copysign(abs(u) ** 0.8, u)
            if sweep:  # leading edge (toward the head) full, trailing edge hollowed
                su = su * (1.12 if u < 0 else 0.86 - 0.25 * math.sin(math.pi * t))
            sv = math.copysign(abs(v) ** 1.25, v)  # diamond: thick ridge in the middle, thin edges
            q = bm.verts.new(p + side * su * r + nrm * sv * r * thick)
            q[tl] = t
            q[tr] = abs(u)
            ring.append(q)
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(m):
            bm.faces.new((a[k], a[(k + 1) % m], b[(k + 1) % m], b[k]))
    c0 = bm.verts.new(pts[0])
    c0[tl] = 0.0
    for k in range(m):
        bm.faces.new((rings[0][(k + 1) % m], rings[0][k], c0))
    c1 = bm.verts.new(pts[-1] + (pts[-1] - pts[-2]).normalized() * S * 1.0)
    c1[tr] = 0.0
    c1[tl] = 1.0
    for k in range(m):
        bm.faces.new((rings[-1][k], rings[-1][(k + 1) % m], c1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return new_obj(name, bm, coll)



# ---------------------------------------------------------------- knobs (step 34)
# The fix loop turns these, one at a time, from what the gap eye flags. All are multipliers on the
# traced numbers above (1.0 = the tuned head of step 33), except eye_orange (0 = the step 33 iris,
# 1 = fully the sheet's deep orange). Given as JSON with --knobs.
KNOBS = {"crown_len": 1.0, "horn_size": 1.0, "horn_radius": 1.0, "horn_spread": 1.0, "neck_scale": 1.0,
         "eye_radius": 1.0, "eye_spacing": 1.0, "plate_size": 1.0, "belly_width": 1.0, "eye_orange": 0.0,
         "jaw_depth": 1.0, "horn_tilt": 0.0, "mouth_walls": 0.0,
         "frill_len": 1.0,
         # step 35 (0 = the step 34 head): the big upgrade toward the sheet's hand-drawn look
         "shingle": 0.0,      # 1: overlapping pointed scales (roof tiles) instead of Voronoi cracked tiles
         "spike_curve": 0.0,  # how far plates and spikes sweep back and hook (0 straight, 1 the sheet's)
         "neck_lean": 0.0,    # 1: the neck's front leans forward and widens toward the chest, an S curve
         "fangs": 0.0,        # 1: the sheet's full rows of long hooked teeth with fang pairs
         "horn_rings": 0.0,   # ring segments on the horns (0 smooth ridges, 1 the sheet's stacked rings)
         "mouth_cavity": 0.0, # 1: the inside of the mouth is a hollow (cheek walls and a throat), not a sheet
         "mane": 0.0,         # 1: the sheet's mane: long layered curved plates down the back of the neck
         "crown_rows": 0.0,   # 1: the crown as many jagged plates of mixed length, not a few long fins
         "crown_sweep": 0.45,  # how far the crown plates bend back (with spike_curve)
         "crown_droop": 1.0,   # 0: crown plates bend back only, not down (they stand up like the sheet's)
         "crown_up": 0.0,      # tilt of the crown plates toward straight up (0 as drawn, 1 upright)
         "neck_wide": 0.0,     # the neck widens toward the chest in the front view (the sheet's broad chest)
         "frill_wd": 1.0}      # width of the cheek frill plates (below 1: narrower, pointier, like the sheet's)


def apply_knobs(k):
    """Turn the knobs into the trace tables before build() reads them."""
    global EYE, HORN, NECK, SPIKES, LOWER
    KNOBS.update(k)
    k = KNOBS
    ex, ey, el, er = EYE
    EYE = (ex, ey, el * k["eye_spacing"], er * k["eye_radius"])
    # horns: grow from the root (first point), thicker, and spread out sideways
    lat0, x0, y0, _ = HORN[0]
    HORN = [(lat0 + (lat - lat0) * k["horn_size"] * k["horn_spread"], x0 + (x - x0) * k["horn_size"],
             y0 + (y - y0) * k["horn_size"], r * k["horn_radius"]) for lat, x, y, r in HORN]
    # horn_tilt (degrees): turn the horn back about its root, tips sweep back like the sheet's
    a = math.radians(k["horn_tilt"])
    ca, sa = math.cos(a), math.sin(a)
    HORN = [(lat, x0 + (x - x0) * ca - (y - y0) * sa, y0 + (x - x0) * sa + (y - y0) * ca, r) for lat, x, y, r in HORN]
    # jaw_depth: a deeper lower jaw (the sheet's snout is deep at the chin), bottom line pushed down
    LOWER = [(x, top, top + (bot - top) * k["jaw_depth"], a1, a2, a3) for x, top, bot, a1, a2, a3 in LOWER]
    NECK = [(x, y, d * k["neck_scale"], w * k["neck_scale"]) for x, y, d, w in NECK]
    if k["neck_lean"]:
        # step 35: on the sheet the neck's front edge runs from the throat down and FORWARD (x 160 at the
        # throat to x 112 at the panel's bottom) while the back edge stays; the neck gets deeper and a
        # little wider toward the chest. Front and back edges read off the sheet's side panel.
        L = k["neck_lean"]
        new = []
        for x, y, d, w in NECK:
            front, back = x - d, x + d
            t = min(max((y - 250.0) / 230.0, 0.0), 1.0)
            front_s = front - L * t * 52.0
            back_s = back + L * t * 6.0
            new.append(((front_s + back_s) / 2, y, (back_s - front_s) / 2, w * (1 + 0.18 * L * t + k["neck_wide"] * t)))
        NECK = new
    if k["fangs"]:
        global TEETH_UP, TEETH_LO
        # step 35: the sheet's roar shows a full row: a long fang near the front of each jaw, then
        # teeth that shorten toward the corner with every second one a little longer
        TEETH_UP = [(26, 12), (33, 27), (41, 12), (48, 15), (56, 11), (64, 15), (72, 10), (81, 13), (90, 9),
                    (99, 11), (108, 8), (117, 8), (126, 6), (134, 5)]
        TEETH_LO = [(37, 12), (44, 24), (52, 11), (60, 13), (69, 10), (78, 12), (87, 9), (96, 10), (105, 8),
                    (114, 7), (123, 6), (131, 5)]
    if k["crown_rows"] or k["mane"]:
        SPIKES = [sp for sp in SPIKES if not (len(sp) > 4 and sp[4] == "plate" and k["crown_rows"])
                  and not (len(sp) == 4 and sp[0][0] >= 200 and k["mane"])]
        rng = np.random.default_rng(35)
    if k["crown_rows"]:
        # many plates of mixed length over the skull, standing up and back, three rows each side,
        # longest at the back of the skull, a jagged edge (lengths jitter 0.65 to 1.15)
        for x in np.arange(96, 206, 9.0):
            top = float(np.interp(x, [u[0] for u in UPPER], [u[1] for u in UPPER]))
            base_len = float(np.interp(x, [96, 120, 150, 180, 205], [26, 44, 58, 62, 54])) * k["crown_rows"]
            j = 0.65 + 0.5 * rng.random()
            fwd = (0.55 + 0.004 * (x - 96)) * (1 - 0.6 * k["crown_up"])
            SPIKES.append(((x, top + 3, 0), (fwd, -1.0, 0.0), base_len * j, base_len * 0.42, "crown"))
            for lat, out, lf in ((10, 0.25, 0.85), (21, 0.55, 0.7), (31, 0.9, 0.55)):
                if x < 120 + lat * 0.8:  # side rows start behind the eye
                    continue
                j = 0.6 + 0.55 * rng.random()
                SPIKES.append(((x + 3 * rng.random(), top + 4 + lat * 0.35, lat),
                               ((0.6 + 0.004 * (x - 96)) * (1 - 0.6 * k["crown_up"]), -1.0, out),
                               base_len * lf * j, base_len * 0.4, "crown"))
    if k["mane"]:
        # the mane down the back of the neck: long plates that sweep back and droop at the tip, in
        # three layers (middle, and two side rows a little shorter), lengths read off the side panel
        ys_m = [172, 196, 222, 250, 280, 310, 340, 370, 400, 430, 458]
        ny, bx = [n[1] for n in NECK], [n[0] + n[2] for n in NECK]
        top_b = [(u[0], u[1]) for u in UPPER]
        backs = []
        for y in ys_m:
            if y < NECK[0][1]:  # above the neck: the back of the skull
                xb = 196 + (NECK[0][1] - y) * 0.2
            else:
                xb = float(np.interp(y, ny, bx)) - 6
            backs.append((xb, y))
        for i, (x, y) in enumerate(backs):
            ln = float(np.interp(y, [172, 230, 300, 380, 450], [70, 104, 112, 98, 84])) * k["mane"]
            j = 0.8 + 0.35 * rng.random()
            SPIKES.append(((x, y, 0), (1.0, -0.45 + 0.004 * (y - 172), 0.0), ln * j, ln * 0.36, "mane"))
            j = 0.75 + 0.35 * rng.random()
            SPIKES.append(((x - 6, y + 10, 20), (1.0, -0.30 + 0.004 * (y - 172), 0.45), ln * 0.78 * j, ln * 0.34, "mane"))
            if i % 2 == 0:
                SPIKES.append(((x - 14, y + 16, 34), (1.0, -0.15 + 0.003 * (y - 172), 0.9), ln * 0.55, ln * 0.3, "mane"))
    # crown plates (tagged "plate"): longer and a little broader
    SPIKES = [(b, d, ln * k["crown_len"], wd * k["crown_len"] ** 0.5) + tuple(rest) if rest and rest[0] == "plate"
              else (b, d, ln * k["frill_len"], wd * k["frill_len"] ** 0.5 * k["frill_wd"]) + tuple(rest) if rest and rest[0] == "frill"
              else (b, d, ln, wd) + tuple(rest) for (b, d, ln, wd, *rest) in SPIKES]


def paint_spikes(ob):
    """Sheet colours on a plate: crimson body, orange-lit rim near the base, the tip burnt dark."""
    n = len(ob.data.vertices)
    tl = np.empty(n)
    tr = np.empty(n)
    ob.data.attributes["t_len"].data.foreach_get("value", tl)
    ob.data.attributes["t_rim"].data.foreach_get("value", tr)
    body = np.array((0.38, 0.022, 0.008))
    rim = np.array((0.90, 0.22, 0.02))
    tip = np.array((0.07, 0.018, 0.01))
    rimw = np.clip((tr - 0.75) / 0.25, 0, 1) * np.clip(1 - tl * 1.3, 0, 1) * 0.8
    tipw = np.clip((tl - 0.55) / 0.4, 0, 1) ** 1.3
    c = body[None] * (1 - rimw[:, None]) + rim[None] * rimw[:, None]
    c = c * (1 - tipw[:, None]) + tip[None] * tipw[:, None]
    set_paint(ob, c)


def eye_ball(name, c, r, side, coll):
    """Step 33: a bigger almond eye with the sheet's look: amber iris that glows, a black slit pupil,
    a dark rim. Colour is per vertex, so the ball is dense."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=40, radius=r)
    bmesh.ops.scale(bm, vec=(0.78, 1.3, 0.82), verts=bm.verts)
    bmesh.ops.translate(bm, verts=bm.verts, vec=c)
    ob = new_obj(name, bm, coll)
    co, _ = vert_arrays(ob)
    gaze = np.array((0.85 * side, -0.5, 0.12))
    gaze /= np.linalg.norm(gaze)
    v = co - np.array(c)
    v /= np.linalg.norm(v, axis=1)[:, None]
    cosang = v @ gaze
    up = np.array((0, 0, 1.0))
    horiz = np.cross(gaze, up)
    horiz /= np.linalg.norm(horiz)
    h = v @ horiz
    iris = np.array((0.95, 0.22, 0.01))
    iris_c = np.array((1.0, 0.55, 0.04))  # the sheet's iris is deep orange, yellow only at the pupil
    iris_c = iris_c * (1 - KNOBS["eye_orange"]) + np.array((1.0, 0.30, 0.02)) * KNOBS["eye_orange"]
    dark = np.array((0.02, 0.01, 0.005))
    white = np.array((0.35, 0.08, 0.02))
    k = np.clip((cosang - 0.55) / 0.45, 0, 1)
    col = white[None] * (1 - (cosang > 0.55)[:, None]) + (iris[None] * (1 - k[:, None]) + iris_c[None] * k[:, None]) * (cosang > 0.55)[:, None]
    ring = np.exp(-((cosang - 0.57) / 0.03) ** 2)
    col = col * (1 - ring[:, None]) + dark[None] * ring[:, None]
    slit = (np.abs(h) < 0.11 * np.clip((cosang - 0.6) / 0.4, 0.3, 1.0)) & (cosang > 0.6)
    col[slit] = dark
    set_paint(ob, col)
    return ob


def palate_ridges(ob, x_from=40, x_to=135, period=9.0, depth_px=0.9):
    """Ridges across the roof of the mouth (down-facing skin inside the lip line)."""
    co, nr = vert_arrays(ob)
    px = to_px(co)
    bot = np.interp(px[:, 0], [u[0] for u in UPPER], [u[2] for u in UPPER])
    hwb = np.interp(px[:, 0], [u[0] for u in UPPER], [u[5] for u in UPPER])
    roof = (nr[:, 2] < -0.6) & (px[:, 0] > x_from) & (px[:, 0] < x_to) & (np.abs(px[:, 2]) < hwb - 6) & (px[:, 1] > bot - 8)
    t = (px[:, 0] + np.abs(px[:, 2]) * 0.6) / period
    disp = depth_px * np.cos(2 * math.pi * t)
    co[roof] += nr[roof] * (disp[roof] * S)[:, None]
    set_co(ob, co)


def clay_material():
    mat = bpy.data.materials.get("Clay") or bpy.data.materials.new("Clay")
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.62, 0.62, 0.62, 1)
    b.inputs["Roughness"].default_value = 0.6
    return mat


def build(voxel=0.006):
    global HEAD_CENTRE
    HEAD_CENTRE = W(150, 215, 0)
    scene = bpy.context.scene
    base = bpy.data.collections.new("Sheet_Head_Base")
    scene.collection.children.link(base)
    coll = bpy.data.collections.new("Sheet_Head")
    scene.collection.children.link(coll)
    work = bpy.data.collections.new("_work")
    scene.collection.children.link(work)

    # 1-2: big masses, from the trace
    upper = shell("Head_Upper", UPPER, work)
    lower = shell("Head_Jaw", LOWER, work)
    if KNOBS["neck_lean"]:
        neck = neck_loft(work)
    else:
        neck_spine = [W(x, y) for x, y, _, _ in NECK]
        neck = tube("Neck", neck_spine, [S * d for _, _, d, _ in NECK], work, m=24,
                    flat=1.0)
        # the neck is deeper than wide: squash it in X
        neck.scale.x = float(np.mean([w / d for _, _, d, w in NECK]))
    bpy.context.view_layer.objects.active = neck
    for o in bpy.context.selected_objects:
        o.select_set(False)
    neck.select_set(True)
    bpy.ops.object.transform_apply(scale=True)
    # keep a clean quad copy of the loft for retopo / rig later
    for src in (upper, lower):
        cp = src.copy()
        cp.data = src.data.copy()
        cp.name = src.name + "_Base"
        base.objects.link(cp)
    base.hide_render = True

    # 3: clay strips (secondary masses), mirrored
    strips = [capsule(k, a, b, ra, rb, work) for k, (a, b, ra, rb) in STRIPS.items()]
    upper_parts = [s for s in strips if s.name not in ("chin", "jaw_ridge")]
    jaw_parts = [s for s in strips if s.name in ("chin", "jaw_ridge")]
    for s in strips:
        if abs(s.location.x) < 1e-6:
            mirror_copy(s)
    join(upper, upper_parts + [neck])
    join(lower, jaw_parts)

    # 4: fuse and smooth
    for ob in (upper, lower):
        remesh(ob, voxel)
        smooth(ob, iters=8, factor=0.5)

    # 5: carve: eye sockets, nostrils, mouth corner
    ex, ey, el, er = EYE
    for side in (1, -1):
        c = W(ex, ey, el * side)
        press(upper, c, S * er * 2.2, -S * 4.5)
        press(upper, W(31, 231, 16 * side), S * 7, -S * 5.0)  # nostril
        press(upper, W(CORNER_X + 4, 243, 47 * side), S * 9, -S * 3.0)
    for side in (1, -1):
        press(upper, W(ex - 2, ey - 13, (el + 6) * side), S * 11, S * 4.0)  # brow overhang (step 33: heavier)

    # 5b: tertiary detail, the sculptor's stamp pass: plates small on the snout, bigger on the skull
    # and neck sides; chevron belly plates down the front of the neck
    def plate_size(px):
        return np.clip(6.0 + (px[:, 0] - 20.0) * 0.07, 6.0, 18.0) * KNOBS["plate_size"]  # step 33 sizes; step 34 knob

    co, nr = vert_arrays(upper)
    px = to_px(co)
    belly = (px[:, 1] > 262) & (nr[:, 1] < -0.25) & (np.abs(px[:, 2]) < 40 * KNOBS["belly_width"])
    if KNOBS["shingle"]:
        shingle_scales(upper, plate_size, 1.9, seed=3, mask=~belly)
    else:
        plates(upper, plate_size, 1.7, seed=3, mask=~belly)  # step 33: 1.1 -> 1.7 and shingled
    belly_scutes(upper)
    co, nr = vert_arrays(lower)
    px = to_px(co)
    ltop = np.interp(px[:, 0], [u[0] for u in LOWER], [u[1] for u in LOWER])
    lhw = np.interp(px[:, 0], [u[0] for u in LOWER], [u[3] for u in LOWER])
    in_mouth = (nr[:, 2] > 0.45) & (px[:, 1] < ltop + 6) & (np.abs(px[:, 2]) < lhw - 3)
    if KNOBS["shingle"]:
        shingle_scales(lower, plate_size, 1.5, seed=5, mask=~in_mouth)
    else:
        plates(lower, plate_size, 1.4, seed=5, mask=~in_mouth)
    palate_ridges(upper)

    # 6: pieces
    eyes, lids = [], []
    for side in (1, -1):
        e = eye_ball("Eye_" + ("L" if side > 0 else "R"), W(ex - 1, ey + 0.5, (el - 0.5) * side), S * er, side, coll)
        eyes.append(e)
        # lids: a heavy upper lid under the brow and a thin lower lid, like the sheet's hooded eye
        # (on the eye's surface, so the opening reads as an almond, not a round hole)
        lids.append(capsule("Lid_U", (ex - 12, ey - 4, (el + 1) * side), (ex + 10, ey - 7, (el + 4) * side), 3.0, 3.8, coll))
        lids.append(capsule("Lid_D", (ex - 11, ey + 5, (el + 1) * side), (ex + 9, ey + 7, (el + 3) * side), 2.0, 2.5, coll))
    join(lids[0], lids[1:]).name = "Head_Skull_Lids"
    horns = []
    for side in (1, -1):
        h = tube("Horn_" + ("L" if side > 0 else "R"), [W(x, y, lat * side) for lat, x, y, _ in HORN],
                 [S * r for *_, r in HORN], coll, m=24 if KNOBS["horn_rings"] else 16,
                 ridges=0.0 if KNOBS["horn_rings"] else 0.12, ring_k=KNOBS["horn_rings"],
                 sub=14 if KNOBS["horn_rings"] else 6)
        horns.append(h)
    spikes = []
    for i, sp_def in enumerate(SPIKES):
        (x, y, lat), (dx, dy, dl), ln, wd = sp_def[:4]
        for side in ((1,) if lat == 0 and dl == 0 else (1, -1)):
            b = W(x, y, lat * side)
            d = Vector((dl * side * S, dx * S, -dy * S)).normalized()
            if abs(d.x) > 0.4:  # frills that fan out sideways: broad face to the front, like the sheet
                thin = Vector((0, 1, 0))
            else:  # crest and spine plates: broad face to the side
                thin = d.cross(b - HEAD_CENTRE)
                if thin.length < 1e-6:
                    thin = Vector((1, 0, 0))
            tag = sp_def[4] if len(sp_def) > 4 else ""
            # step 33: every spike is a thick layered plate (the sheet has no thin blades)
            sp = plate_blade("Spike_%02d" % i, b, d, ln, wd * 1.15, coll, thin.normalized(),
                             sweep=KNOBS["spike_curve"] * {"frill": 0.6, "crown": KNOBS["crown_sweep"]}.get(tag, 1.0),
                             droop=KNOBS["crown_droop"] if tag == "crown" else 1.0)
            sp["on_jaw"] = bool(y >= 256 and x < 150)
            spikes.append(sp)
    teeth_up, teeth_lo = [], []
    back = Vector((0, 1, 0))
    for side in (1, -1):
        for x, ln in TEETH_UP:
            _, _, bot, _, _, hwb = [x] + interp_station(UPPER, x)
            lat = max(hwb - 4, 3)
            p = W(x, bot - 4, lat * side)
            down = Vector((0, 0, -1))
            # step 33: longer teeth that hook back a little, roots buried in the gum
            teeth_up.append(tube("ToothU", [p, p + (down * 0.55 + back * 0.06) * S * ln, p + (down + back * 0.18) * S * ln],
                                 [S * (1.6 + ln * 0.09), S * (1.2 + ln * 0.06), S * 0.25], coll, m=8))
        for x, ln in TEETH_LO:
            _, top, _, hwt, _, _ = [x] + interp_station(LOWER, x)
            lat = max(hwt - 6, 3)
            p = W(x, top + 3, lat * side)
            upv = Vector((0, 0, 1))
            teeth_lo.append(tube("ToothL", [p, p + (upv * 0.55 + back * 0.05) * S * ln, p + (upv + back * 0.15) * S * ln],
                                 [S * (1.5 + ln * 0.08), S * (1.1 + ln * 0.05), S * 0.25], coll, m=8))
    # step 33: a real tongue: long, flat, rounded tip, lying in the jaw (was a squashed ball)
    tongue = tube("Tongue", [W(140, 246, 0), W(110, 248, 0), W(80, 253, 0), W(55, 258, 0), W(42, 259, 0)],
                  [S * 15, S * 15, S * 13, S * 10, S * 6], coll, m=20, flat=0.32)
    gums = []
    for side in (1, -1):  # gum rolls along both jaws, where the teeth come out
        xs = [t[0] for t in TEETH_UP]
        gums.append(tube("GumU", [W(x, interp_station(UPPER, x)[1] - 3, (max(interp_station(UPPER, x)[4] - 4, 3)) * side) for x in xs[::3]],
                         [S * 3.2] * len(xs[::3]), coll, m=10))
    join(gums[0], gums[1:]).name = "Head_Gums_Upper"
    gl = []
    for side in (1, -1):
        xs = [t[0] for t in TEETH_LO]
        gl.append(tube("GumL", [W(x, interp_station(LOWER, x)[0] + 2, (max(interp_station(LOWER, x)[2] - 6, 3)) * side) for x in xs[::2]],
                       [S * 3.0] * len(xs[::2]), coll, m=10))
    join(gl[0], gl[1:]).name = "Head_Gums_Lower"
    jaw_sp = [o for o in spikes if o["on_jaw"]]
    spikes = [o for o in spikes if not o["on_jaw"]]
    join(spikes[0], spikes[1:]).name = "Head_Spikes"
    join(jaw_sp[0], jaw_sp[1:]).name = "Head_Spikes_Jaw"  # step 33: these open with the jaw
    for nm in ("Head_Spikes", "Head_Spikes_Jaw"):
        paint_spikes(bpy.data.objects[nm])
    join(teeth_up[0], teeth_up[1:]).name = "Head_Teeth_Upper"
    join(teeth_lo[0], teeth_lo[1:]).name = "Head_Teeth_Lower"
    for ob in (upper, lower):
        work.objects.unlink(ob)
        coll.objects.link(ob)
    bpy.data.collections.remove(work)
    upper.name, lower.name = "Head_Skull", "Head_Jaw"

    # jaw hinge: an empty the jaw and lower teeth and tongue can turn on (X axis)
    hinge = bpy.data.objects.new("Jaw_Hinge", None)
    hinge.location = W(*HINGE)
    coll.objects.link(hinge)
    bpy.context.view_layer.update()
    for ob in (lower, tongue, bpy.data.objects["Head_Teeth_Lower"], bpy.data.objects["Head_Gums_Lower"],
               bpy.data.objects["Head_Spikes_Jaw"]):
        ob.parent = hinge
        ob.matrix_parent_inverse = hinge.matrix_world.inverted()
    if KNOBS["mouth_walls"] > 0:
        mouth_curtain(coll, hinge, KNOBS["mouth_walls"], cavity=KNOBS["mouth_cavity"])
    mat = clay_material()
    for ob in coll.objects:
        if ob.type == "MESH":
            ob.data.materials.clear()
            ob.data.materials.append(mat)
            for p in ob.data.polygons:
                p.use_smooth = True
    return coll


def mouth_curtain(coll, hinge, k, cavity=0.0):
    """Step 34: the inside of the mouth. A curtain of dark flesh down the middle of the mouth, from
    the palate to the floor of the jaw, from the throat forward (k = how far: 1 reaches the front
    fangs). Its lower edge is hooked to the jaw hinge, so it stretches as the jaw opens; closed, it
    folds flat. Without it an open mouth is see-through from the side; the sheet's mouth is filled."""
    xb, xf = 158.0, 158.0 - 118.0 * k
    xs = np.linspace(xf, xb, 24)
    rows = 8
    bm = bmesh.new()
    sheets = (0,) if not cavity else (1, -1)
    for side in sheets:
        vs = []
        for i, x in enumerate(xs):
            top = interp_station(UPPER, x)[1] - 2  # the palate
            bot = interp_station(LOWER, min(x, 158))[0] + 3  # the floor of the jaw (under the tongue)
            hw = interp_station(UPPER, x)[4] - 7  # step 35: inside the lips, the cheek's own width
            col = []
            for j in range(rows):
                v = j / (rows - 1)
                # step 35: a cheek wall bows out sideways in the middle (a hollow, not a flat sheet),
                # deeper toward the throat
                lat = side * cavity * max(hw, 4) * math.sin(math.pi * v) * (0.55 + 0.45 * (x - xf) / max(xb - xf, 1))
                col.append(bm.verts.new(W(x, top + (bot - top) * v, lat)))
            vs.append(col)
        for i in range(len(xs) - 1):
            for j in range(rows - 1):
                bm.faces.new((vs[i][j], vs[i + 1][j], vs[i + 1][j + 1], vs[i][j + 1]))
    ob = new_obj("Head_Mouth_Walls", bm, coll)
    vg = ob.vertex_groups.new(name="jaw")
    for si in range(len(sheets)):
        for i in range(len(xs)):
            for j in range(rows):
                vg.add([si * len(xs) * rows + i * rows + j], j / (rows - 1), "REPLACE")
    # colour: the mouth's red at the front, dark throat behind
    co, _ = vert_arrays(ob)
    px = to_px(co)
    t = np.clip((px[:, 0] - 50) / 110.0, 0, 1)[:, None]
    set_paint(ob, np.array((0.45, 0.07, 0.06))[None] * (1 - t) + np.array((0.10, 0.015, 0.012))[None] * t)
    sol = ob.modifiers.new("thick", "SOLIDIFY")
    sol.thickness = S * 4
    hk = ob.modifiers.new("jaw", "HOOK")
    hk.object = hinge
    hk.vertex_group = "jaw"
    hk.matrix_inverse = hinge.matrix_world.inverted()
    ob.modifiers.move(1, 0)  # hook first, then thickness
    return ob


def open_jaw(deg):
    h = bpy.data.objects["Jaw_Hinge"]
    h.rotation_euler = (math.radians(deg), 0, 0)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    out = argv[argv.index("--out") + 1] if "--out" in argv else "sheet_head.blend"
    voxel = float(argv[argv.index("--voxel") + 1]) if "--voxel" in argv else 0.006
    if "--knobs" in argv:
        import json
        apply_knobs(json.loads(argv[argv.index("--knobs") + 1]))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build(voxel)
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("saved", out, {o.name: len(o.data.vertices) for o in bpy.data.objects if o.type == "MESH"})
