"""Build the WHOLE fire dragon from the 8-view turnaround sheet, studio style (build log step 36).

    python models/sheet_body.py --head fire_head_s35.blend --paint paint_s35.json --out dragon.blend
                                [--knobs '{"head_scale": 1.0, ...}']

Baibhav (Dec 16): our dragon "look like child of a main dragon because it's small looking cute". That
is a proportions problem. On the sheet the head is about 14% of the snout-to-tail length, the chest is
deeper than the head is long, the neck is thick, the legs are short pillars of muscle and the wings
spread wider than the body is tall. The old model (step 13) had a big head on a thin neck and long thin
legs: the proportions of a young animal.

So this file does not nudge the old body. It traces the sheet like the head walkthrough does
(docs/HEAD_WALKTHROUGH.md), for the whole animal:

1. Trace frame: the turnaround's side view (turn_02, the dragon's left side) gives x along the body
   and y down; the front and back views (same scale, same ground line) give the half widths
   (`lat`). Every number below is a pixel of that 600 x 724 frame. World: Y = (x - 200) * SB,
   Z = (489 - y) * SB, X = lat * SB; snout toward -Y, the dragon's left side toward +X, ground at z 0.
2. Stations along the spine (top, bottom, half width) loft the torso and tail; legs are tubes through
   traced joints (shoulder, elbow, wrist, ankle; hip, knee, hock, ankle) in the sheet's walking stance;
   muscle masses (shoulder, forearm, thigh, calf, chest) are clay strips on top.
3. All of it is joined and voxel remeshed into one skin, then smoothed.
4. The step 35 head (its own neck and mane included) is painted in its own frame, then scaled and
   placed on the sheet's head (snout and eye points), and a neck root joins it to the chest.
5. Wings: arm bones (root, elbow, wrist), four fingers fanning from the wrist, a membrane fanned from
   the wrist with scalloped free edges, a thumb claw. Back spikes, tail spade, claws.
6. Paint: the step 35 picked palette (red shadow, mid, lit tops, ink seams, hot rims, orange belly),
   scales as shader cells with ink seams and a bump, chevron belly plates along the whole underside.

Every proportion is a knob (KNOBS below), so the gap eye's proportion checks can fix one at a time.
"""

import json
import math
import os
import sys

import bpy  # noqa: I001
import bmesh
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

SB, GX, GY = 0.016, 200.0, 489.0  # metres per sheet pixel, the x and ground line of the trace frame


def arg(name, default=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


def Wb(x, y, lat=0.0):
    return np.array((lat * SB, (x - GX) * SB, (GY - y) * SB))


KNOBS = {"head_scale": 1.0,    # the head's size against the sheet fit (below 1: smaller, more adult)
         "head_pitch": 0.0,    # degrees, nose up
         "chest_depth": 1.0,   # torso depth (top to belly) in front of the hips
         "body_wide": 1.0,     # torso half width
         "neck_thick": 1.0,    # the neck root's thickness
         "leg_thick": 1.0,     # leg and muscle radii
         "wing_size": 1.0,     # wing span about the wrist and root
         "tail_len": 1.0,      # tail length behind the hips
         "spike_size": 1.0,    # back and tail spikes
         "spike_base": 0.9,    # spike base length against its height (1.5 = broad plates, the sheet's)
         "torso_round": 2.3,   # torso cross-section power (2 = round, higher = boxier)
         "leg_splay": 0.0,     # px the knees and feet step out sideways (adult stance, front view)
         "muscle": 1.0,        # shoulder, thigh and chest muscle masses
         "shin_thick": 1.0,    # the lower legs and feet (the sheet's feet are big and chunky)
         "hind_lat": 1.0,      # how far out the hind knees, feet and thighs sit (back view stance)
         "chest_fwd": 0.0,     # px the chest mass bulges forward under the neck (the sheet's 3/4 view)
         "spade_size": 1.0,    # the tail spade
         "chest_drop": 0.0,    # px the chest keel hangs lower (the front view's chest between the arms)
         "voxel": 0.02}        # remesh size, metres

# ------------------------------------------------------------------ the trace (turnaround side view)
# x, top y, bottom y, half width (front and back views)
TORSO = [(147, 393, 412, 15), (155, 382, 424, 24), (165, 376, 431, 30), (180, 373, 434, 33),
         (200, 373, 433, 33), (220, 376, 430, 31), (240, 379, 425, 29), (260, 381, 423, 29),
         (280, 381, 423, 31), (295, 383, 421, 30), (310, 389, 419, 23), (325, 396, 419, 16),
         (345, 403, 422, 12), (370, 411, 427, 10), (400, 419, 432, 8), (430, 429, 439, 6.5),
         (455, 438, 445, 5), (470, 443, 448, 3.5), (481, 446, 450, 2)]
# legs: joints (x, y, lat, radius px); the sheet's stance: left fore and right hind step forward
LEGS = {
    "FL": [(190, 397, 26, 15), (177, 431, 33, 10), (181, 462, 34, 7.0), (178, 478, 34, 6.5)],
    "FR": [(194, 397, -26, 15), (201, 431, -33, 10), (214, 462, -34, 7.0), (219, 478, -34, 6.5)],
    "HL": [(290, 396, 22, 20), (299, 433, 30, 12), (335, 458, 31, 7.5), (332, 478, 31, 6.5)],
    "HR": [(290, 396, -22, 20), (279, 433, -30, 12), (301, 458, -31, 7.5), (298, 478, -31, 6.5)],
}
# muscle masses: centre (x, y, lat), radii (along, up, out) px; mirrored by the leg they sit on
MUSCLES = {"FL": [((193, 405, 31), (14, 15, 10)), ((180, 445, 34), (8, 12, 8))],
           "FR": [((196, 405, -31), (14, 15, 10)), ((206, 445, -34), (8, 12, 8))],
           "HL": [((289, 405, 28), (19, 19, 12)), ((312, 445, 31), (8, 11, 7))],
           "HR": [((287, 405, -28), (19, 19, 12)), ((288, 445, -31), (8, 11, 7))]}
CHEST = [((168, 418, 14), (14, 13, 12)), ((168, 418, -14), (14, 13, 12))]  # the two pectoral masses
# wing (left; right is mirrored): root, elbow, wrist; finger tips A-D; trailing edge on the body
WING = {"root": (213, 377, 20), "elbow": (272, 338, 34), "wrist": (250, 282, 55), "thumb": (240, 273, 57),
        "tips": [(345, 300, 80), (400, 345, 98), (430, 385, 105), (330, 385, 70)], "trail": (305, 382, 25)}
# back and tail spikes: x, height px (they ride the top line, lean back)
SPIKES = [(222, 16), (236, 12), (252, 9), (268, 8), (284, 9), (298, 10), (312, 10), (327, 9), (342, 8),
          (357, 7.5), (372, 7), (387, 6.5), (402, 6), (417, 5.5), (432, 5), (446, 4.5), (459, 4)]
SPADE = (466, 492, 433, 462, 18)  # tail spade: x0, x1 (tip), y top, y bottom, half width

# the head trace frame (models/sheet_head.py) and the two points the head is placed by
HS, HNX, HNY, HY0, HZ0 = 0.0066, 20, 238, -1.82, 32.55
HEAD_SNOUT, HEAD_EYE = (20, 238), (117, 187)   # close-up sheet px
BODY_SNOUT, BODY_EYE = (110, 313), (135, 304)  # turnaround px


def hW(x, y):
    return np.array((0.0, HY0 + (x - HNX) * HS, HZ0 - (y - HNY) * HS))


# ------------------------------------------------------------------ mesh helpers
def catmull(P, n):
    P = np.asarray(P, float)
    if len(P) < 3:
        t = np.linspace(0, 1, n)[:, None]
        return P[0] * (1 - t) + P[-1] * t
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    seg = len(P) - 1
    for i in range(seg):
        p0, p1, p2, p3 = Q[i], Q[i + 1], Q[i + 2], Q[i + 3]
        m = max(2, n // seg)
        for t in np.linspace(0, 1, m, endpoint=(i == seg - 1)):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    return np.array(out)


def ring(C, T, side_ref, rw, rh, n=24, power=2.4):
    T = T / np.linalg.norm(T)
    side = side_ref - T * (side_ref @ T)
    if np.linalg.norm(side) < 1e-6:
        side = np.cross(T, (0, 1.0, 0))
    side /= np.linalg.norm(side)
    up = np.cross(side, T)
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    c, s = np.cos(th), np.sin(th)
    cx = np.sign(c) * np.abs(c) ** (2 / power)
    cy = np.sign(s) * np.abs(s) ** (2 / power)
    return C + np.outer(cx * rw, side) + np.outer(cy * rh, up)


def loft(bm, centres, rws, rhs, side_ref=(1.0, 0, 0), n=24, power=2.4, caps=True):
    C = np.asarray(centres, float)
    rings = []
    for i in range(len(C)):
        T = C[min(i + 1, len(C) - 1)] - C[max(i - 1, 0)]
        rings.append([bm.verts.new(p) for p in ring(C[i], T, np.array(side_ref, float), rws[i], rhs[i], n, power)])
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    if caps:
        for rg, C0, flip in ((rings[0], C[0], True), (rings[-1], C[-1], False)):
            c = bm.verts.new(C0)
            for k in range(n):
                f = (rg[k], rg[(k + 1) % n], c)
                bm.faces.new(f[::-1] if flip else f)
    return rings


def ellipsoid(bm, centre, radii, axes=None, seg=16):
    th = np.linspace(0, np.pi, seg // 2 + 1)[1:-1]
    ph = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    A = np.eye(3) if axes is None else np.asarray(axes)
    top = bm.verts.new(centre + A[2] * radii[2])
    bot = bm.verts.new(centre - A[2] * radii[2])
    rows = []
    for t in th:
        rows.append([bm.verts.new(centre + A[0] * radii[0] * math.sin(t) * math.cos(p)
                                  + A[1] * radii[1] * math.sin(t) * math.sin(p) + A[2] * radii[2] * math.cos(t))
                     for p in ph])
    for k in range(seg):
        bm.faces.new((top, rows[0][k], rows[0][(k + 1) % seg]))
        bm.faces.new((bot, rows[-1][(k + 1) % seg], rows[-1][k]))
    for a, b in zip(rows[:-1], rows[1:]):
        for k in range(seg):
            bm.faces.new((a[k], b[k], b[(k + 1) % seg], a[(k + 1) % seg]))


def obj_from_bm(bm, name, coll):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def apply_mod(ob, mod):
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    with bpy.context.temp_override(object=ob, active_object=ob):
        bpy.ops.object.modifier_apply(modifier=mod.name)


def world_co(ob):
    me = ob.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    M = np.array(ob.matrix_world)
    return co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]


def set_attr(me, name, arr, kind="FLOAT"):
    a = me.attributes.get(name) or me.attributes.new(name, kind, "POINT")
    a.data.foreach_set("value", np.asarray(arr, float).ravel())


def set_col(me, nm, arr):
    a = me.color_attributes.get(nm) or me.color_attributes.new(nm, "FLOAT_COLOR", "POINT")
    a.data.foreach_set("color", np.hstack([arr, np.ones((len(arr), 1))]).ravel())


def sm(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


# ------------------------------------------------------------------ the head
def place_head(K, coll):
    """Paint the step 35 head in its own frame, then scale, turn and move it onto the sheet's head."""
    hs, he = hW(*HEAD_SNOUT), hW(*HEAD_EYE)
    bs, be = Wb(*BODY_SNOUT), Wb(*BODY_EYE)
    k = np.linalg.norm(be - bs) / np.linalg.norm(he - hs)
    a_h = math.atan2(he[2] - hs[2], he[1] - hs[1])
    a_b = math.atan2(be[2] - bs[2], be[1] - bs[1])
    rot = a_b - a_h + math.radians(K["head_pitch"])
    k *= K["head_scale"]
    # pivot at the eye: a smaller head keeps its eye where the sheet's is (the neck root follows)
    root = bpy.data.objects.new("Head_Root", None)
    coll.objects.link(root)
    M = (Matrix.Translation(Vector(be)) @ Matrix.Rotation(rot, 4, "X") @ Matrix.Scale(k, 4)
         @ Matrix.Translation(Vector(-he)))
    for o in list(bpy.data.objects):
        if o.parent is None and o is not root and o.type in ("MESH", "EMPTY"):
            o.parent = root
    root.matrix_world = M
    bpy.context.view_layer.update()
    return k


# ------------------------------------------------------------------ body
def stations(K):
    T = np.array(TORSO, float)
    x, top, bot, w = T.T
    mid = (top + bot) / 2
    half = (bot - top) / 2
    hip = 295.0
    front = x < hip
    half = np.where(front, half * K["chest_depth"], half)
    # the chest keel: the underside between the front legs hangs lower (front view)
    drop = K["chest_drop"] * np.clip(1 - np.abs(x - 180) / 45, 0, 1)
    mid = mid + drop / 2
    half = half + drop / 2
    w = w * K["body_wide"]
    # the tail stretches behind the hips
    x = np.where(x > hip, hip + (x - hip) * K["tail_len"], x)
    return x, mid, half, w


def build_body(K, coll, neck):
    bm = bmesh.new()
    x, mid, half, w = stations(K)
    xs = np.linspace(x[0], x[-1], 90)
    C = np.c_[np.zeros_like(xs), (xs - GX) * SB, (GY - np.interp(xs, x, mid)) * SB]
    C = catmull(C[::3], 90)
    xr = C[:, 1] / SB + GX
    loft(bm, C, np.interp(xr, x, w) * SB, np.interp(xr, x, half) * SB, n=28, power=K["torso_round"])
    # the neck root: from inside the head's neck, down and back into the chest
    nb, nr = neck
    chest = Wb(172, 398)
    P = catmull([nb + np.array((0, 0, 0.18)), nb, 0.5 * (nb + chest) + np.array((0, 0.04, 0.0)), chest], 24)
    t = np.linspace(0, 1, len(P))
    rw = (nr[0] * (1 - t) + 30 * SB * t) * K["neck_thick"]
    rh = (nr[1] * (1 - t) + 28 * SB * t) * K["neck_thick"]
    loft(bm, P, rw, rh, side_ref=(1.0, 0, 0), n=24, power=2.2)
    LT = K["leg_thick"]

    def leg_pt(x0, y0, lat):
        return Wb(x0, y0, lat)

    feet = {}
    for nm, J in LEGS.items():
        sg = 1 if nm.endswith("L") else -1
        hl = K["hind_lat"] if nm[0] == "H" else 1.0
        fs = K["leg_splay"] if nm[0] == "F" else 0.0
        P = np.array([leg_pt(a, b, (c * (hl if i else 1.0)) + sg * fs * f)
                      for i, ((a, b, c, r), f) in enumerate(zip(J, (0.0, 0.6, 1.0, 1.0)))])
        R = np.array([r * (K["shin_thick"] if i >= 2 else 1.0) for i, (*_, r) in enumerate(J)]) * SB * LT
        S = catmull(P, 28)
        t = np.linspace(0, 1, len(S))
        tk = np.linspace(0, 1, len(R))
        rr = np.interp(t, tk, R)
        loft(bm, S, rr * 1.05, rr, side_ref=(0, 1.0, 0), n=20, power=2.2)
        feet[nm] = P[-1]
        # toes: three forward, splayed, and a dew toe behind
        for ang, ln, rad in ((-22, 15, 3.2), (0, 17, 3.5), (22, 15, 3.2), (180, 7, 2.6)):
            a = math.radians(ang)
            d = np.array((math.sin(a) * (1 if nm.endswith("L") else -1) * 0.8, -math.cos(a), 0.0))
            p0 = P[-1] + np.array((0, 0, -2.5 * SB))
            p1 = p0 + d * ln * SB * 0.55 + np.array((0, 0, -2.0 * SB))
            p2 = p0 + d * ln * SB + np.array((0, 0, -3.0 * SB))
            p2[2] = max(p2[2], 2.4 * SB)
            p1[2] = max(p1[2], 3.0 * SB)
            loft(bm, catmull([p0, p1, p2], 8), np.linspace(rad, rad * 0.7, 8) * SB * LT,
                 np.linspace(rad, rad * 0.6, 8) * SB * LT, side_ref=(0, 0, 1.0), n=12)
        for (c, r) in MUSCLES[nm]:
            sg = 1 if nm.endswith("L") else -1
            hl = K["hind_lat"] if nm[0] == "H" else 1.0
            fs = K["leg_splay"] if nm[0] == "F" else 0.0
            cc = leg_pt(c[0], c[1], c[2] * hl + sg * fs * (0.3 if c[1] < 420 else 0.8))
            cc[2] = max(cc[2], 0.05)
            ellipsoid(bm, cc, np.array((r[2], r[0], r[1])) * SB * LT * K["muscle"])
    for c, r in CHEST:
        ellipsoid(bm, Wb(c[0] - K["chest_fwd"], c[1] + K["chest_drop"] * 0.8, c[2]), np.array((r[2], r[0], r[1])) * SB * K["chest_depth"] * K["muscle"])
    ob = obj_from_bm(bm, "Body_Skin", coll)
    mod = ob.modifiers.new("Remesh", "REMESH")
    mod.mode = "VOXEL"
    mod.voxel_size = K["voxel"]
    mod.adaptivity = 0.0
    apply_mod(ob, mod)
    mod = ob.modifiers.new("Smooth", "CORRECTIVE_SMOOTH")
    mod.iterations = 12
    mod.smooth_type = "LENGTH_WEIGHTED"
    mod.use_only_smooth = True
    apply_mod(ob, mod)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob, feet


def claws(K, coll, feet):
    bm = bmesh.new()
    for nm, P in feet.items():
        for ang in (-22, 0, 22):
            a = math.radians(ang)
            d = np.array((math.sin(a) * (1 if nm.endswith("L") else -1) * 0.8, -math.cos(a), 0.0))
            base = P + d * 16.5 * SB * K["leg_thick"] + np.array((0, 0, -3.0 * SB))
            base[2] = max(base[2], 2.6 * SB)
            tip = base + d * 6 * SB + np.array((0, 0, -base[2] + 0.002))
            mid = 0.5 * (base + tip) + d * 1.5 * SB + np.array((0, 0, 1.0 * SB))
            S = catmull([base, mid, tip], 8)
            r = np.linspace(2.4, 0.25, 8) * SB * K["leg_thick"]
            loft(bm, S, r, r, side_ref=(0, 0, 1.0), n=10)
    ob = obj_from_bm(bm, "Body_Claws", coll)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def blade(bm, base, height, length, lean, width, curve=0.35, n=8):
    """A back spike: a curved plate standing on the top line, leaning back (+Y), dark at the tip."""
    out = []
    lean = math.radians(lean)
    for i in range(n + 1):
        t = i / n
        h = height * t
        y = length * (0.5 - 0.5 * t) + h * math.tan(lean) + curve * height * t * t
        hw = width * (1 - t) ** 0.8
        cy = base[1] + y - length * 0.5 * (1 - t)
        row = [bm.verts.new((base[0] + s * hw, cy + dy, base[2] + h))
               for s, dy in ((-1, 0), (0, -length * 0.5 * (1 - t)), (1, 0), (0, length * 0.5 * (1 - t)))]
        out.append(row)
    for a, b in zip(out[:-1], out[1:]):
        for k in range(4):
            bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
    bm.faces.new(out[0][::-1])
    return out


def spikes(K, coll):
    x, mid, half, w = stations(K)
    bm = bmesh.new()
    tl = []
    for sx, h in SPIKES:
        xx = sx if sx < 295 else 295 + (sx - 295) * K["tail_len"]
        top = np.interp(xx, x, mid - half)
        b = Wb(xx, top + 2.5)
        hh = h * K["spike_size"]
        before = len(bm.verts)
        blade(bm, b, hh * SB, hh * K["spike_base"] * SB, 38, max(hh * 0.12, 0.8) * SB)
        n_new = len(bm.verts) - before
        tl += list(np.repeat(np.linspace(0, 1, 9), 4))[:n_new]
    # tail spade: a vertical and a flat arrowhead at the tail's end
    x0, x1, yt, yb, hw = SPADE
    ss = K["spade_size"]
    yc0 = (yt + yb) / 2
    yt, yb, hw = yc0 + (yt - yc0) * ss, yc0 + (yb - yc0) * ss, hw * ss
    x1 = x0 + (x1 - x0) * ss
    x0 = 295 + (x0 - 295) * K["tail_len"]
    x1 = 295 + (x1 - 295) * K["tail_len"]
    yc = (yt + yb) / 2 + 1
    th = 1.2 * SB
    for flat in (False, True):
        pts = [(x0 - 4, 0), (x0 + 6, (yb - yt) / 2), (x1, 0), (x0 + 6, -(yb - yt) / 2)]
        if flat:
            pts = [(x0 - 4, 0), (x0 + 6, hw), (x1, 0), (x0 + 6, -hw)]
        top = [bm.verts.new(Wb(px, yc - (0 if flat else q), q if flat else 0) + (np.array((0, 0, th)) if flat else np.array((th, 0, 0))))
               for px, q in pts]
        bot = [bm.verts.new(Wb(px, yc - (0 if flat else q), q if flat else 0) - (np.array((0, 0, th)) if flat else np.array((th, 0, 0))))
               for px, q in pts]
        bm.faces.new(top)
        bm.faces.new(bot[::-1])
        for k in range(4):
            bm.faces.new((top[k], bot[k], bot[(k + 1) % 4], top[(k + 1) % 4]))
        tl += [0.6, 0.3, 1.0, 0.3] * 2
    ob = obj_from_bm(bm, "Body_Spikes", coll)
    set_attr(ob.data, "t_len", np.array(tl[:len(ob.data.vertices)] + [0.5] * max(0, len(ob.data.vertices) - len(tl))))
    return ob


def wings(K, coll):
    obs = []
    for side, sgn in (("L", 1), ("R", -1)):
        g = {k: (np.array(Wb(*v[:2], sgn * v[2])) if k != "tips" else None) for k, v in WING.items()}
        tips = [Wb(a, b, sgn * c) for a, b, c in WING["tips"]]
        wr, ro = g["wrist"], g["root"]
        ws = K["wing_size"]
        tips = [wr + (t - wr) * ws for t in tips]
        el = ro + (g["elbow"] - ro) * ws
        wr2 = ro + (wr - ro) * ws
        shift = wr2 - wr
        tips = [t + shift for t in tips]
        wr, th = wr2, g["thumb"] + shift
        trail = ro + (g["trail"] - ro) * (0.5 + 0.5 * ws)
        # membrane: a fan from the wrist over the outline tip A, B, C, D, trailing edge, root, elbow;
        # the free edges (between tips, and D to the trailing point) bow in toward the wrist
        outline, free = [], []
        corners = tips + [trail, ro, el]
        for i in range(len(corners) - 1):
            a, b = corners[i], corners[i + 1]
            isfree = i <= 3
            m = 22
            for j in range(m):
                t = j / m
                p = a * (1 - t) + b * t
                if isfree:
                    p = p + (wr - p) * (0.16 * math.sin(math.pi * t))
                outline.append(p)
                free.append(1.0 if (isfree and 0 < j) else 0.0)
        outline.append(corners[-1])
        free.append(0.0)
        O = np.array(outline)
        rows = 26
        bm = bmesh.new()
        grid = []
        uu, ff, vv = [], [], []
        nrm = np.cross(tips[1] - wr, tips[3] - wr)
        nrm /= np.linalg.norm(nrm)
        for r in range(1, rows + 1):
            u = r / rows
            row = []
            for j, p in enumerate(O):
                q = wr + (p - wr) * u
                q = q + nrm * (-0.06 * math.sin(math.pi * u) * sgn)  # a little billow
                row.append(bm.verts.new(q))
                uu.append(u)
                ff.append(free[j] * u)
                vv.append(j / (len(O) - 1))
            grid.append(row)
        cw = bm.verts.new(wr)
        uu.append(0.0)
        ff.append(0.0)
        vv.append(0.0)
        for j in range(len(O) - 1):
            bm.faces.new((cw, grid[0][j], grid[0][j + 1]))
        for a, b in zip(grid[:-1], grid[1:]):
            for j in range(len(O) - 1):
                bm.faces.new((a[j], b[j], b[j + 1], a[j + 1]))
        mem = obj_from_bm(bm, f"Wing_Membrane_{side}", coll)
        set_attr(mem.data, "u", uu)
        set_attr(mem.data, "free", ff)
        sol = mem.modifiers.new("Solid", "SOLIDIFY")
        sol.thickness = 0.012
        sol.offset = 0
        apply_mod(mem, sol)
        for p in mem.data.polygons:
            p.use_smooth = True
        obs.append(mem)
        # bones: arm (root, elbow, wrist), four fingers, thumb claw
        bm = bmesh.new()
        arm = catmull([ro, el, wr], 20)
        loft(bm, arm, np.linspace(9, 4.5, 20) * SB * ws ** 0.5, np.linspace(9, 4.5, 20) * SB * ws ** 0.5,
             side_ref=(0, 0, 1.0), n=14)
        for t in tips:
            S = catmull([wr, wr + (t - wr) * 0.5 + nrm * (-0.03 * sgn), t], 16)
            r = np.linspace(3.2, 0.9, 16) * SB
            loft(bm, S, r, r, side_ref=(0, 0, 1.0), n=10)
        ellipsoid(bm, wr, np.array((5.5, 5.5, 5.5)) * SB)
        ellipsoid(bm, el, np.array((5.5, 5.5, 5.5)) * SB)
        bones = obj_from_bm(bm, f"Wing_Bones_{side}", coll)
        for p in bones.data.polygons:
            p.use_smooth = True
        obs.append(bones)
        # the thumb claw at the wrist, and a small claw at each finger tip
        bm = bmesh.new()
        cl = catmull([wr, wr + (th - wr) * 0.6 + np.array((0, 0, 0.02)), th], 8)
        r = np.linspace(3.0, 0.3, 8) * SB
        loft(bm, cl, r, r, side_ref=(0, 0, 1.0), n=10)
        for t in tips[:3]:
            d = (t - wr) / np.linalg.norm(t - wr)
            cl = catmull([t - d * 0.02, t + d * 0.05 + np.array((0, 0, -0.03)), t + d * 0.07 + np.array((0, 0, -0.09))], 8)
            r = np.linspace(1.8, 0.2, 8) * SB
            loft(bm, cl, r, r, side_ref=(0, 0, 1.0), n=8)
        obs.append(obj_from_bm(bm, f"Wing_Claws_{side}", coll))
    return obs


# ------------------------------------------------------------------ paint
def palette(paint_json):
    import clay_views as CV
    if paint_json:
        pj = json.load(open(paint_json))
        CV.PAINT35.update(pj.pop("_p35", {}))
        CV.SEAM35.update(pj.pop("_seam35", {}))
        CV.GLOW35 = pj.pop("_glow35", CV.GLOW35)
        CV.PAINT.update(pj)
    return CV


BODYPAINT = {"scale": 24.0,     # scale cells per metre (the sheet's body scales are about 2.6 px)
             "seam": 0.10,      # ink seam width (share of a cell)
             "ink": 1.0,        # how dark the seams go (1 = the dark zone's colour)
             "lit": 0.55,       # lit tops toward the light red
             "glow": 0.5,       # the hot orange seams
             "hot_cut": 0.9,
             "ao": 0.0,         # crevice darkening between muscles (0 = off)
             "ao_dist": 0.25,   # metres the crevice darkening reaches
             "cell_mix": 1.0,   # how far each scale cell swings from red shadow to red mid    # cells above this value get hot orange seams (0.97 = only a few)
             "belly": 1.0,      # belly band width (1 = the sheet's)
             "bump": 0.45,      # scale relief
             "membrane_hot": 0.6,
             "membrane_red": 1.0,  # the membrane's red base (below 1: deeper red)
             "bone": "red_shadow",  # wing bone colour zone
             "spike_hot": 0.0}  # back spikes toward orange (the sheet's are orange-red)  # wing bone colour zone  # wing membrane toward orange (0 = all red)


def node_skin(CV, name, attr_base=True):
    """The body's skin shader: a cell per scale (Voronoi in object space), each cell its own shade from
    red shadow to red mid, lit tops lighter, ink seams with a bump, a few hot orange seams; the belly
    plates (vertex 'belly' and 'groove') are the orange band with dark grooves."""
    P = BODYPAINT
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    N = nt.nodes
    L = nt.links
    bsdf = N.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.45

    def rgb(c):
        n = N.new("ShaderNodeRGB")
        n.outputs[0].default_value = (*[float(v) for v in c], 1)
        return n.outputs[0]

    def mix(a, b, f, kind="MIX"):
        m = N.new("ShaderNodeMix")
        m.data_type = "RGBA"
        m.blend_type = kind
        if isinstance(f, float):
            m.inputs["Factor"].default_value = f
        else:
            L.new(f, m.inputs["Factor"])
        L.new(a, m.inputs[6])
        L.new(b, m.inputs[7])
        return m.outputs[2]

    def math_(op, a, b=None, v=None):
        m = N.new("ShaderNodeMath")
        m.operation = op
        L.new(a, m.inputs[0])
        if b is not None:
            L.new(b, m.inputs[1])
        elif v is not None:
            m.inputs[1].default_value = v
        return m.outputs[0]

    def ramp(src, a, b, ca=(0, 0, 0), cb=(1, 1, 1)):
        r = N.new("ShaderNodeValToRGB")
        r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = a, b
        r.color_ramp.elements[0].color = (*ca, 1)
        r.color_ramp.elements[1].color = (*cb, 1)
        L.new(src, r.inputs[0])
        return r.outputs[0]

    tc = N.new("ShaderNodeTexCoord")
    vor = N.new("ShaderNodeTexVoronoi")
    vor.voronoi_dimensions = "3D"
    vor.inputs["Scale"].default_value = P["scale"]
    vor.inputs["Randomness"].default_value = 0.85
    L.new(tc.outputs["Object"], vor.inputs["Vector"])
    edge = N.new("ShaderNodeTexVoronoi")
    edge.voronoi_dimensions = "3D"
    edge.feature = "DISTANCE_TO_EDGE"
    edge.inputs["Scale"].default_value = P["scale"]
    edge.inputs["Randomness"].default_value = 0.85
    L.new(tc.outputs["Object"], edge.inputs["Vector"])
    sep = N.new("ShaderNodeSeparateColor")
    L.new(vor.outputs["Color"], sep.inputs[0])
    cell = sep.outputs[0]
    cellm = math_("ADD", math_("MULTIPLY", cell, v=P["cell_mix"]), v=(1 - P["cell_mix"]) * 0.6)
    shade = mix(rgb(CV.p35("red_shadow")), rgb(CV.p35("red_mid")), cellm)
    geo = N.new("ShaderNodeNewGeometry")
    sepn = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Normal"], sepn.inputs[0])
    lit = ramp(sepn.outputs["Z"], 0.25, 0.9)
    s2 = N.new("ShaderNodeSeparateColor")
    L.new(lit, s2.inputs[0])
    litv = math_("MULTIPLY", s2.outputs[0], cell)
    litv = math_("MULTIPLY", litv, v=P["lit"])
    shade = mix(shade, rgb(CV.p35("red_light")), litv)
    seam = ramp(edge.outputs["Distance"], 0.0, P["seam"], (1, 1, 1), (0, 0, 0))
    s3 = N.new("ShaderNodeSeparateColor")
    L.new(seam, s3.inputs[0])
    seamv = math_("MULTIPLY", s3.outputs[0], v=P["ink"])
    hot = ramp(cell, P["hot_cut"], min(P["hot_cut"] + 0.03, 1.0))
    s4 = N.new("ShaderNodeSeparateColor")
    L.new(hot, s4.inputs[0])
    hotv = s4.outputs[0]
    ink = mix(rgb(CV.p35("dark")), rgb(CV.p35("orange_lit")), hotv)
    skin = mix(shade, ink, seamv)
    # belly plates (vertex attributes)
    ab = N.new("ShaderNodeAttribute")
    ab.attribute_name = "belly"
    ag = N.new("ShaderNodeAttribute")
    ag.attribute_name = "groove"
    band = mix(rgb(CV.p35("orange_band")), rgb(CV.p35("dark") * 1.4 + CV.p35("orange_band") * 0.3), ag.outputs["Fac"])
    band = mix(band, rgb(CV.p35("orange_lit")), math_("MULTIPLY", s2.outputs[0], v=0.3))
    skin = mix(skin, band, ab.outputs["Fac"])
    # crevices darker (pointiness), as the head's paint
    cav = ramp(geo.outputs["Pointiness"], 0.45, 0.53, (0.4, 0.4, 0.4), (1, 1, 1))
    skin = mix(skin, cav, 1.0, "MULTIPLY")
    # muscle definition: darken where the body folds (ambient occlusion over a hand's width), the
    # sheet's dark crevices between shoulder, arm, chest and thigh
    if P["ao"] > 0:
        ao = N.new("ShaderNodeAmbientOcclusion")
        ao.samples = 8
        ao.inputs["Distance"].default_value = P["ao_dist"]
        aor = ramp(ao.outputs["AO"], 0.25, 1.0, tuple([1 - P["ao"]] * 3), (1, 1, 1))
        skin = mix(skin, aor, 1.0, "MULTIPLY")
    L.new(skin, bsdf.inputs["Base Color"])
    # hot seams glow a little
    em = math_("MULTIPLY", math_("MULTIPLY", hotv, s3.outputs[0]), v=P["glow"])
    em = math_("MULTIPLY", em, math_("SUBTRACT", math_("MULTIPLY", ab.outputs["Fac"], v=-1.0), v=-1.0))
    L.new(rgb(CV.p35("orange_lit")), bsdf.inputs["Emission Color"])
    L.new(em, bsdf.inputs["Emission Strength"])
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = P["bump"]
    bump.inputs["Distance"].default_value = 0.01
    L.new(edge.outputs["Distance"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def paint_body(CV, ob, K):
    me = ob.data
    P = world_co(ob)
    nr = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("normal", nr)
    nr = nr.reshape(-1, 3)
    x = P[:, 1] / SB + GX
    y = GY - P[:, 2] / SB
    lat = np.abs(P[:, 0]) / SB
    # the belly band: the underside of the chest, belly and tail, and the front of the neck root;
    # half width read off the front view (chest plates about 20 px) narrowing down the tail
    hw = np.interp(x, [140, 170, 230, 300, 360, 480], [17, 20, 18, 13, 7, 3]) * BODYPAINT["belly"]
    torso = y < 438
    front = sm((-nr[:, 1] - 0.3) / 0.4) * (x < 185) * (y < 420)
    face = np.maximum(sm((-nr[:, 2] - 0.05) / 0.3), front)
    belly = face * sm((hw - lat) / 3.0) * torso * (x > 138)
    # chevrons: a groove every 7 px along the body, bent back toward the sides
    ph = (x + 0.45 * lat) / 7.0
    ph_n = (y - 0.45 * lat) / 6.0  # on the neck root's front the plates stack downward
    use = np.where(x < 175, ph_n, ph)
    groove = sm((0.16 - np.abs(use - np.round(use))) / 0.08)
    # dark outline where the band meets the red scales
    rim = sm((lat - (hw - 2.0)) / 1.5) * belly
    groove = np.maximum(groove, rim)
    set_attr(me, "belly", belly)
    set_attr(me, "groove", groove)
    me.materials.clear()
    me.materials.append(node_skin(CV, "BodySkin36"))


def paint_wings(CV, obs):
    for o in obs:
        me = o.data
        if o.name.startswith("Wing_Membrane"):
            u = np.empty(len(me.vertices))
            me.attributes["u"].data.foreach_get("value", u)
            f = np.empty(len(me.vertices))
            me.attributes["free"].data.foreach_get("value", f)
            # the sheet's membrane: deep red near the arm and fingers, hot orange toward the middle
            # and the lower edge, the free edge darker again
            hot = BODYPAINT["membrane_hot"] * sm((u - 0.15) / 0.6)
            base = CV.p35("red_mid") * BODYPAINT["membrane_red"]
            c = base[None] * (1 - hot[:, None]) + CV.p35("orange_band")[None] * hot[:, None]
            edge = sm((f - 0.9) / 0.1)
            c = c * (1 - 0.45 * edge[:, None]) + CV.p35("dark")[None] * 0.45 * edge[:, None]
            set_col(me, "paint", c)
            m = CV.principled("Membrane36", (1, 1, 1), 0.55, attr="paint", cavity=False)
            m.node_tree.nodes.get("Principled BSDF").inputs["Subsurface Weight"].default_value = 0.0
        elif o.name.startswith("Wing_Bones"):
            m = CV.principled("WingBone36", tuple(CV.p35(BODYPAINT["bone"]) * 0.9), 0.45)
        else:
            m = CV.principled("Claw36", tuple(CV.p35("horn")), 0.4)
        me.materials.clear()
        me.materials.append(m)


def paint_spikes(CV, ob):
    me = ob.data
    t = np.empty(len(me.vertices))
    me.attributes["t_len"].data.foreach_get("value", t)
    base = CV.p35("red_mid") * (1 - BODYPAINT["spike_hot"]) + CV.p35("orange_band") * BODYPAINT["spike_hot"]
    c = base[None] * (1 - t[:, None] ** 1.5) + (CV.p35("dark") * 0.7)[None] * t[:, None] ** 1.5
    lit = sm((0.55 - np.abs(t - 0.3)) / 0.3) * 0.35
    c = c * (1 - lit[:, None]) + CV.p35("orange_lit")[None] * lit[:, None]
    set_col(me, "paint", c)
    me.materials.clear()
    me.materials.append(CV.principled("BackSpike36", (1, 1, 1), 0.45, attr="paint"))


# ------------------------------------------------------------------ main
def main():
    head, out = arg("--head"), arg("--out", "dragon.blend")
    K = dict(KNOBS)
    if arg("--knobs"):
        K.update(json.loads(arg("--knobs")))
    if arg("--bodypaint"):
        BODYPAINT.update(json.loads(arg("--bodypaint")))
    bpy.ops.wm.open_mainfile(filepath=head)
    for o in list(bpy.data.objects):
        if o.users_collection and o.users_collection[0].name == "Sheet_Head_Base":
            bpy.data.objects.remove(o)
    CV = palette(arg("--paint"))
    CV.paint_new()  # the head, painted in its own frame (the paint reads world positions)
    coll = bpy.data.collections.new("Fire_Body")
    bpy.context.scene.collection.children.link(coll)
    k = place_head(K, coll)
    # the neck root starts inside the head's neck bottom
    sk = bpy.data.objects["Head_Skull"]
    Ps = world_co(sk)
    lo = Ps[:, 2] < Ps[:, 2].min() + 0.08
    nb = Ps[lo].mean(0)
    nr = (np.ptp(Ps[lo][:, 0]) / 2 * 0.92, np.ptp(Ps[lo][:, 1]) / 2 * 0.92)
    body, feet = build_body(K, coll, (nb, nr))
    paint_body(CV, body, K)
    cl = claws(K, coll, feet)
    cl.data.materials.append(CV.principled("Claw36", tuple(CV.p35("horn")), 0.4))
    sp = spikes(K, coll)
    paint_spikes(CV, sp)
    paint_wings(CV, wings(K, coll))
    info = {"knobs": K, "bodypaint": BODYPAINT, "head_scale_m": k,
            "verts": {o.name: len(o.data.vertices) for o in bpy.data.objects if o.type == "MESH"}}
    bpy.context.scene["obe_body36"] = json.dumps(info)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out))
    print("BODY36", json.dumps({"head_scale_m": round(k, 4), "body_verts": len(body.data.vertices)}))


if __name__ == "__main__":
    main()
