"""A gray lily (Lilium, Turk's cap form) modelled from a real photo, geometry only.

Reference photo: Lily Lilium 'Citronella' Flower, by Derek Ramsey / Chanticleer Garden,
CC BY-SA 3.0 (Wikimedia Commons). See examples/lily/REFERENCE.md.

Parts (millimetres, shared with meshkit; Blender objects end up in metres):
- 6 tepals in two whorls (3 outer, 3 inner), each a thin curled blade: it leaves the base
  pointing forward, bends back hard (recurved) and the tip rolls back toward the stem, with a
  wavy margin, a shallow trough down the middle and a slight twist
- 6 stamens: long filaments that spread from the centre and bend down with gravity, each with a
  long anther hinged near its middle (versatile), hanging
- pistil: ribbed ovary, long style curving up at the end, three-lobed stigma
- receptacle at the base, pedicel arching over so the flower hangs (nodding), a small leaf
  (bract) on the arch, the side stem it comes from, and a closed bud hanging from that stem

The flower is built around its own axis (local +Z = the way the flower faces) under an empty
"FlowerRoot", which tilts it so it hangs facing down and to one side. Stem, pedicel, bud and leaf
are placed in world space; their points were traced on the photo after the camera match and
lifted into 3D (see LOG.md).
"""

import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import meshkit as mk  # noqa: E402

# Default shape. Every number is something the photo match or the eye can push on.
INNER = dict(length=70.0, width=31.0, open=40.0, curl=190.0, power=2.1, twist=0.0, wave=1.6, waves=3.0,
             cup=2.6, r0=4.4, z0=0.8, sep=-2.0)
OUTER = dict(length=72.0, width=27.0, open=48.0, curl=195.0, power=2.1, twist=0.0, wave=1.4, waves=3.2,
             cup=2.2, r0=5.0, z0=-0.6, sep=2.0)

P = dict(
    tilt=40.0,                 # flower axis tilt from straight down, degrees
    spin=0.0,                  # turn of the flower about its own axis, degrees
    tepals=[dict(az=a, outer=(i % 2 == 1), d_az=0.0, d_len=0.0, d_curl=0.0, d_open=0.0, d_width=0.0, twist=0.0)
            for i, a in enumerate(range(0, 360, 60))],
    stamens=[dict(d_az=0.0, spread=24.0) for _ in range(6)],
    filament=60.0, bend=24.0, anther=15.0, anther_tilt=0.5,   # filament length and how much it bends down
    style=52.0, pistil=dict(az=0.0, spread=0.0, bend=6.0, up=30.0),
    stem=None,                 # world-space points (mm) traced from the photo, set after the camera match
    pedicel=None,
    budstalk=None,             # world-space points (mm): from the stem to the top of the bud
    bud=None,                  # (top, bottom) world points (mm)
    leaf=None,                 # (base, tip, normal hint) world points (mm)
)

THICK = 0.55                   # tepal thickness at the base, mm


def root_matrix(p):
    """Local flower frame (Z = facing) to world: hang it face down, tilt it, spin about its axis."""
    return (Matrix.Rotation(math.radians(-p["tilt"]), 4, "Y") @ Matrix.Rotation(math.pi, 4, "X")
            @ Matrix.Rotation(math.radians(p["spin"]), 4, "Z"))


def local_down(p):
    """World down (gravity) expressed in the flower's own frame."""
    return (root_matrix(p).to_3x3().transposed() @ Vector((0, 0, -1))).normalized()


# ----------------------------------------------------------------------------- tepal

def tepal_params(p, t):
    base = dict(OUTER if t["outer"] else INNER)
    base["az"] = t["az"] + t["d_az"]
    base["length"] += t["d_len"]
    base["curl"] += t["d_curl"]
    base["open"] += t["d_open"]
    base["width"] += t["d_width"]
    base["twist"] = t["twist"]
    base["tip_twist"] = t.get("tip_twist", 0.0)
    return base


def tepal_width(u, W):
    """Narrow claw at the base, widest a little before the middle, pointed tip."""
    core = math.sin(math.pi * min(1.0, u ** 0.82)) ** 1.15
    claw = 3.2 * (1 - u) ** 2
    return max(W * core * min(1.0, 0.35 + 2.6 * u), claw) + 0.25


def tepal_mesh(q, ns=56, nv=15):
    """A thin closed blade: top and bottom surfaces plus the rim. Returns (verts, faces)."""
    az = math.radians(q["az"])
    R = np.array([math.cos(az), math.sin(az), 0.0])
    T = np.array([-math.sin(az), math.cos(az), 0.0])
    Z = np.array([0.0, 0.0, 1.0])
    L = q["length"]
    us = np.linspace(0, 1, ns)
    th = np.radians(q["open"] + q["curl"] * us ** q["power"])
    d = np.outer(np.sin(th), R) + np.outer(np.cos(th), Z)          # centreline direction
    ds = L / (ns - 1)
    c = np.zeros((ns, 3))
    c[0] = R * q["r0"] + Z * q["z0"]
    for i in range(1, ns):
        c[i] = c[i - 1] + 0.5 * (d[i - 1] + d[i]) * ds
    top, bot = [], []
    vs = np.linspace(-1, 1, nv)
    for i, u in enumerate(us):
        tw = math.radians(q["twist"] * u + q["tip_twist"] * u ** 4)   # tip_twist: the end turns over
        b = T * math.cos(tw) + np.cross(d[i], T) * math.sin(tw)     # across the blade
        b = b - d[i] * b.dot(d[i])
        b /= np.linalg.norm(b)
        n = np.cross(b, d[i])                                       # back of the blade
        w = tepal_width(u, q["width"]) / 2
        th_i = THICK * (1 - 0.5 * u) / 2
        cup = q["cup"] * math.sin(math.pi * min(1, u * 1.15)) * (1 - 0.6 * u)
        amp = q["wave"] * math.sin(math.pi * u) ** 0.7
        for v in vs:
            off = -cup * v * v                                       # margins rise toward the face: a trough
            off += amp * v * v * math.sin(2 * math.pi * q["waves"] * u + 1.3 * v + q["az"] * 0.05)
            off -= 0.5 * math.exp(-(v / 0.18) ** 2) * (1 - u) * min(1.0, u / 0.1)   # midrib groove
            off += q["sep"] * v * v * max(0.0, 1 - u / 0.6)          # outer whorl margins sit behind the inner
            p0 = c[i] + b * (v * w) + n * off
            top.append(p0 - n * th_i)
            bot.append(p0 + n * th_i)
    verts = top + bot
    off2 = ns * nv
    idx = lambda i, j: i * nv + j
    faces = []
    for i in range(ns - 1):
        for j in range(nv - 1):
            a, b_, c_, d_ = idx(i, j), idx(i, j + 1), idx(i + 1, j + 1), idx(i + 1, j)
            faces.append((a, b_, c_, d_))
            faces.append((a + off2, d_ + off2, c_ + off2, b_ + off2))
    for i in range(ns - 1):                                          # the two long edges
        for j in (0, nv - 1):
            a, b_ = idx(i, j), idx(i + 1, j)
            faces.append((a, b_, b_ + off2, a + off2) if j == 0 else (b_, a, a + off2, b_ + off2))
    for i in (0, ns - 1):                                            # base and tip ends
        for j in range(nv - 1):
            a, b_ = idx(i, j), idx(i, j + 1)
            faces.append((b_, a, a + off2, b_ + off2) if i == 0 else (a, b_, b_ + off2, a + off2))
    return [Vector(v) for v in verts], faces


# ----------------------------------------------------------------------------- small organs

def ellipsoid(centre, axis, side, length, rx, ry, segs=20, rings=16, lobes=0, lobe_amp=0.0, shape=0.6):
    """A spindle along axis (length), cross-section rx along side by ry, optional grooves (lobes)."""
    centre, axis, side = Vector(centre), Vector(axis).normalized(), Vector(side)
    side = (side - axis * side.dot(axis)).normalized()
    up = axis.cross(side)
    verts, faces = [centre - axis * length / 2], []
    for k in range(1, rings):
        t = k / rings
        prof = math.sin(math.pi * t) ** shape
        for j in range(segs):
            a = 2 * math.pi * j / segs
            m = 1 + lobe_amp * math.cos(lobes * a) if lobes else 1
            verts.append(centre + axis * (t - 0.5) * length
                         + side * math.cos(a) * rx * prof * m + up * math.sin(a) * ry * prof * m)
    verts.append(centre + axis * length / 2)
    last = len(verts) - 1
    for j in range(segs):
        j1 = (j + 1) % segs
        faces.append((0, 1 + j1, 1 + j))
        for k in range(rings - 2):
            a = 1 + k * segs
            faces.append((a + j, a + j1, a + segs + j1, a + segs + j))
        a = 1 + (rings - 2) * segs
        faces.append((a + j, a + j1, last))
    return verts, faces


def bent_path(start, d0, length, pull, bend, n=24):
    """A path of fixed length that starts along d0 and turns toward pull by bend degrees per 10 mm."""
    pts, d = [Vector(start)], Vector(d0).normalized()
    pull = Vector(pull).normalized()
    step = length / n
    for _ in range(n):
        side = pull - d * pull.dot(d)
        if side.length > 1e-6:
            ang = math.radians(bend) * step / 10.0
            ang = min(ang, d.angle(pull) if d.angle(pull) > 0 else 0)
            d = (d * math.cos(ang) + side.normalized() * math.sin(ang)).normalized()
        pts.append(pts[-1] + d * step)
    return pts


def stamen_dirs(p, i):
    st = p["stamens"][i]
    az0 = math.radians(p["tepals"][i]["az"])
    az = math.radians(p["tepals"][i]["az"] + st["d_az"])
    R0 = Vector((math.cos(az0), math.sin(az0), 0))
    R = Vector((math.cos(az), math.sin(az), 0))
    sp = math.radians(st["spread"])
    return R0, (Vector((0, 0, 1)) * math.cos(sp) + R * math.sin(sp)).normalized()


STRAIGHT = 6.0      # filaments and style rise straight out of the cup of tepal bases before they spread


def stamens(p):
    down = local_down(p)
    parts_f, parts_a = [], []
    for i in range(6):
        R0, d0 = stamen_dirs(p, i)
        start = R0 * 2.85 + Vector((0, 0, 1.4))
        n = 24
        pts = [start + Vector((0, 0, STRAIGHT * k / 3)) for k in range(3)]
        pts += bent_path(start + Vector((0, 0, STRAIGHT)), d0, p["filament"] - STRAIGHT, down, p["bend"], n - 3)
        radii = [0.65 - 0.2 * k / n for k in range(n + 1)]
        parts_f.append(mk.sweep(pts, radii, 10))
        tip = pts[-1]
        tdir = (pts[-1] - pts[-2]).normalized()
        ax = (tdir * p["anther_tilt"] + down * 1.0).normalized()  # versatile anther: hinged, hangs
        side = R0.cross(ax) if R0.cross(ax).length > 1e-3 else Vector((1, 0, 0))
        centre = tip + ax * (p["anther"] * 0.12)                  # hinge a little above its middle
        parts_a.append(ellipsoid(centre, ax, side, p["anther"], 2.3, 1.7, segs=16, rings=14, shape=0.5))
    return parts_f, parts_a


def pistil(p):
    down = local_down(p)
    q = p["pistil"]
    ovary = ellipsoid((0, 0, 7.2), (0, 0, 1), (1, 0, 0), 14.0, 2.0, 2.0, segs=24, rings=14, lobes=6,
                      lobe_amp=0.06, shape=0.45)
    az, sp = math.radians(q["az"]), math.radians(q["spread"])
    d0 = Vector((math.sin(sp) * math.cos(az), math.sin(sp) * math.sin(az), math.cos(sp)))
    sag = bent_path(Vector((0, 0, 12.5)), d0, p["style"] * 0.75, down, q["bend"], 18)
    up = bent_path(sag[-1], sag[-1] - sag[-2], p["style"] * 0.25, -down, q["up"], 6)   # turns up at the end
    pts = sag + up[1:]
    m = len(pts) - 1
    style = mk.sweep(pts, [1.0 + 0.35 * (k / m) ** 2 for k in range(m + 1)], 12)
    tdir = (pts[-1] - pts[-2]).normalized()
    stig = ellipsoid(pts[-1] + tdir * 1.4, tdir, Vector((1, 0, 0)), 4.6, 2.4, 2.4, segs=24, rings=10, lobes=3,
                     lobe_amp=0.28, shape=0.55)
    return ovary, style, stig


def receptacle():
    prof = [(0.0, -7.0), (2.4, -7.0), (3.4, -4.0), (5.2, -1.5), (6.0, 0.4), (5.0, 1.6), (0.0, 1.6)]
    return mk.revolve([(max(r, 0.01), h) for r, h in prof], 32, origin=(0, 0, 0), axis=(0, 0, 1),
                      e1=(1, 0, 0), e2=(0, 1, 0))


# ----------------------------------------------------------------------------- build

def link_root(scene, p):
    root = bpy.data.objects.new("FlowerRoot", None)
    scene.collection.objects.link(root)
    root.matrix_world = root_matrix(p)
    return root


def build(p=None, scene=None):
    p = p or P
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    scene = scene or bpy.context.scene
    root = link_root(scene, p)
    made = []

    def put(name, part, parent=root):
        ob = mk.obj(name, part, scene=scene)
        smooth(ob)
        if parent is not None:
            ob.parent = parent
        made.append(ob)
        return ob

    for i, t in enumerate(p["tepals"]):
        q = tepal_params(p, t)
        put(f"Tepal_{i + 1}", tepal_mesh(q))
    fils, anths = stamens(p)
    for i in range(6):
        put(f"Filament_{i + 1}", fils[i])
        put(f"Anther_{i + 1}", anths[i])
    ovary, style, stig = pistil(p)
    put("Ovary", ovary)
    put("Style", style)
    put("Stigma", stig)
    put("Receptacle", receptacle())
    build_stalks(p, put)
    bpy.context.view_layer.update()
    scene["parts"] = len(made)
    return scene


def smooth(ob):
    """Smooth shading: petals and stems are soft curves, not facets (looks only, the shape is the same)."""
    ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))


def replace_mesh(ob, part):
    """Swap an object's mesh for a rebuilt one (same name, same parent)."""
    tmp = mk.obj(ob.name + "_tmp", part)
    smooth(tmp)
    old = ob.data
    ob.data = tmp.data
    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.meshes.remove(old)


def rebuild_tepal(scene, p, i):
    replace_mesh(scene.objects[f"Tepal_{i + 1}"], tepal_mesh(tepal_params(p, p["tepals"][i])))


def tepal_clashes(scene):
    """Pairs of tepals whose surfaces cross each other (a quick triangle overlap test)."""
    from mathutils.bvhtree import BVHTree
    trees = []
    for i in range(1, 7):
        ob = scene.objects[f"Tepal_{i}"]
        M = ob.matrix_world
        trees.append(BVHTree.FromPolygons([M @ v.co for v in ob.data.vertices], [f.vertices for f in ob.data.polygons]))
    return [(i + 1, j + 1) for i in range(6) for j in range(i + 1, 6) if trees[i].overlap(trees[j])]


def rebuild_pistil(scene, p):
    ovary, style, stig = pistil(p)
    replace_mesh(scene.objects["Style"], style)
    replace_mesh(scene.objects["Stigma"], stig)


def pistil_knobs(scene, p):
    knobs = {}
    for k, lk, step in (("az", "p_az", 20.0), ("spread", "p_spread", 5.0), ("bend", "p_bend", 4.0),
                        ("up", "p_up", 10.0)):
        def get(k=k):
            return p["pistil"][k]

        def set_(v, k=k, lk=lk):
            lo, hi = LIMITS[lk]
            p["pistil"][k] = max(lo, min(hi, v))
            rebuild_pistil(scene, p)
        knobs[f"pistil.{k}"] = (get, set_, step, ["Style", "Stigma"])

    def gs():
        return p["style"]

    def ss(v):
        p["style"] = max(LIMITS["style"][0], min(LIMITS["style"][1], v))
        rebuild_pistil(scene, p)
    knobs["style"] = (gs, ss, 4.0, ["Style", "Stigma"])
    return knobs


def rebuild_stamens(scene, p):
    fils, anths = stamens(p)
    for i in range(6):
        replace_mesh(scene.objects[f"Filament_{i + 1}"], fils[i])
        replace_mesh(scene.objects[f"Anther_{i + 1}"], anths[i])


LIMITS = dict(d_az=(-15, 15), d_len=(-8, 8), d_open=(-25, 25), d_curl=(-60, 50), d_width=(-6, 4),
              twist=(-25, 25), tip_twist=(-90, 90), st_az=(-40, 40), spread=(10, 45), filament=(42, 65), anther=(11, 17),
              bend=(0.0, 40.0), anther_tilt=(0.0, 1.5),
              style=(45, 65), p_az=(-180, 180), p_spread=(0, 30), p_bend=(0, 30), p_up=(0, 60))


def shape_knobs(scene, p, which=("d_az", "d_len", "d_open", "d_curl", "d_width", "twist", "tip_twist"),
                stamen_knobs=True):
    """Knobs for the photo fit: per tepal shape changes and the stamens, each kept to a real range."""
    knobs = {}
    for i in range(6 if which else 0):
        for k in which:
            def get(i=i, k=k):
                return p["tepals"][i].get(k, 0.0)

            def set_(v, i=i, k=k):
                lo, hi = LIMITS[k]
                p["tepals"][i][k] = max(lo, min(hi, v))
                rebuild_tepal(scene, p, i)
            step = {"d_az": 6.0, "d_len": 4.0, "d_open": 8.0, "d_curl": 15.0, "d_width": 3.0, "twist": 10.0, "tip_twist": 20.0}[k]
            knobs[f"tepal{i + 1}.{k}"] = (get, set_, step, [f"Tepal_{i + 1}"])
    st_names = [f"Filament_{i + 1}" for i in range(6)] + [f"Anther_{i + 1}" for i in range(6)]
    if stamen_knobs:
        for i in range(6):
            for k, lk, step in (("d_az", "st_az", 6.0), ("spread", "spread", 4.0)):
                def get(i=i, k=k):
                    return p["stamens"][i][k]

                def set_(v, i=i, k=k, lk=lk):
                    lo, hi = LIMITS[lk]
                    p["stamens"][i][k] = max(lo, min(hi, v))
                    rebuild_stamens(scene, p)
                knobs[f"stamen{i + 1}.{k}"] = (get, set_, step, st_names)
        for k, step in (("filament", 3.0), ("anther", 1.0), ("bend", 2.0), ("anther_tilt", 0.25)):
            def get(k=k):
                return p[k]

            def set_(v, k=k):
                lo, hi = LIMITS[k]
                p[k] = max(lo, min(hi, v))
                rebuild_stamens(scene, p)
            knobs[k] = (get, set_, step, st_names)
    return knobs


def build_stalks(p, put):
    """Pedicel, side stem, bud and leaf, in world space (mm). Skipped until traced from the photo."""
    M = root_matrix(p)
    back = (M.to_3x3() @ Vector((0, 0, -1))).normalized()          # out of the back of the flower
    if p.get("pedicel"):
        start = M @ Vector((0, 0, -4.0))
        pts = [start, start + back * 9.0] + [Vector(v) for v in p["pedicel"]]
        path = mk.smooth_path(pts, 6)
        put("Pedicel", mk.sweep(path, [2.3 + 0.6 * k / (len(path) - 1) for k in range(len(path))], 14), parent=None)
    if p.get("stem"):
        path = mk.smooth_path([Vector(v) for v in p["stem"]], 6)
        put("Stem", mk.sweep(path, [3.4] * len(path), 16), parent=None)
    if p.get("budstalk"):
        path = mk.smooth_path([Vector(v) for v in p["budstalk"]], 6)
        put("BudStalk", mk.sweep(path, [2.6 - 0.4 * k / (len(path) - 1) for k in range(len(path))], 14),
            parent=None)
    if p.get("bud"):
        top, bottom = Vector(p["bud"][0]), Vector(p["bud"][1])
        if p.get("budstalk"):                                      # hang the bud from the end of its stalk
            shift = Vector(p["budstalk"][-1]) - top
            top, bottom = top + shift, bottom + shift
            d = (bottom - top).normalized()
            top, bottom = top - d * 3.0, bottom - d * 3.0
        ax = bottom - top
        L = ax.length
        put("Bud", ellipsoid(top + ax / 2, ax, Vector((1, 0, 0)), L, 10.0, 10.0, segs=36, rings=24, lobes=3,
                             lobe_amp=0.06, shape=0.42), parent=None)
    if p.get("leaf"):
        base, tip, hint = (Vector(v) for v in p["leaf"])
        put("Leaf", leaf_mesh(base, tip, hint), parent=None)


def leaf_mesh(base, tip, hint, width=7.0, ns=30, nv=7, thick=0.45):
    """A narrow lance-shaped leaf from base to tip, bowed, thin solid."""
    ax = tip - base
    L = ax.length
    d = ax.normalized()
    side = (Vector(hint) - d * Vector(hint).dot(d)).normalized()
    n = d.cross(side)
    top, bot = [], []
    for i in range(ns):
        u = i / (ns - 1)
        w = width / 2 * math.sin(math.pi * min(1, u ** 0.7)) ** 0.9 + 0.2
        c = base + d * (u * L) + n * (6.0 * math.sin(math.pi * u))
        for j in range(nv):
            v = -1 + 2 * j / (nv - 1)
            p0 = c + side * (v * w) + n * (-0.8 * v * v)
            top.append(p0 + n * thick / 2)
            bot.append(p0 - n * thick / 2)
    verts = top + bot
    off = ns * nv
    idx = lambda i, j: i * nv + j
    faces = []
    for i in range(ns - 1):
        for j in range(nv - 1):
            a, b, c, e = idx(i, j), idx(i, j + 1), idx(i + 1, j + 1), idx(i + 1, j)
            faces.append((a, b, c, e))
            faces.append((a + off, e + off, c + off, b + off))
        for j in (0, nv - 1):
            a, b = idx(i, j), idx(i + 1, j)
            faces.append((a, b, b + off, a + off))
    for i in (0, ns - 1):
        for j in range(nv - 1):
            a, b = idx(i, j), idx(i, j + 1)
            faces.append((a, b, b + off, a + off))
    return verts, faces


if __name__ == "__main__":
    build()
    print(sorted(o.name for o in bpy.data.objects))
