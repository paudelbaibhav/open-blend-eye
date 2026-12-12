"""A gray four-legged winged (western) dragon, built from knobs and fitted to a turnaround's outlines.

The first dragon (step 19) is Baibhav's red fire dragon, drawn by an image model as an 8-view
orthographic sheet. There was no dragon template, so this file is that template: every big shape is
a knob in P, and models/check_dragon.py fits the knobs to the sheet's outlines and gates the result.

Dragon frame (as models/fit_dragon.py writes it): metres, origin on the ground midway between the four
feet, x = the dragon's left, y = back (toward the tail), z = up.

Parts (each a (V, F) mesh in the frame; build() returns them by name):
  Body     neck, torso and tail as one loft through the spine's control points, oval sections
  Head     skull and snout as one loft along the head's axis, a heavy lower jaw, brow ridges,
           cheek frills, and two thick horns that sweep back and curl forward
  Spikes   jagged blades along the neck, back and tail, tallest between the shoulders
  Leg_XY   front legs (shoulder, elbow, wrist) and hind legs (hip, knee, hock), each with a muscle
           mass at the top, a foot pad, three toes forward, a dew claw behind and claws
  Wing_X   arm bones (shoulder, elbow, the knuckle with its thumb claw), four finger bones
  Membrane_X  the thin skin between the fingers and from the last finger to the flank, with
           scalloped trailing edges (a single sheet here; check_dragon gives it its thickness)
  Spade    the arrowhead at the tail's tip, flat and upright
"""

import math

import numpy as np

# ----------------------------------------------------------------------------- knobs

P = dict(
    # spine control points from the top of the neck to the tail, in the middle plane (x = 0):
    # y, z of the path; a = half width (x), b = half thickness across the path in the y-z plane
    sp_y=[-0.92, -1.02, -0.98, -0.72, -0.10, 0.55, 1.10, 1.90, 2.75, 3.30],
    sp_z=[2.40, 2.05, 1.65, 1.28, 1.18, 1.15, 1.02, 0.76, 0.52, 0.38],
    sp_a=[0.17, 0.22, 0.30, 0.42, 0.45, 0.40, 0.26, 0.16, 0.10, 0.05],
    sp_b=[0.19, 0.26, 0.34, 0.45, 0.42, 0.36, 0.27, 0.16, 0.09, 0.05],
    belly_flat=0.15,        # the underside of the torso flattened by this share (0 = round)
    tail_x=0.0,             # the tail's tip sideways (+ = to its left), bent in from the hip (0: straight, as drawn)
    # head
    head_y=-0.86, head_z=2.52,  # back of the skull
    head_len=1.02,          # back of the skull to the snout's tip
    head_pitch=-10.0,       # degrees, nose down when negative
    head_w=0.23, head_h=0.22,   # skull half width and half height
    snout_w=0.11, snout_h=0.10,  # half width and half height near the nose
    brow=0.05,              # brow ridges standing over the eyes
    jaw_h=0.09,             # the lower jaw's half height (a heavy jaw)
    jaw_drop=0.03,          # how far the jaw hangs below the snout's underside
    frill=0.16,             # length of the cheek frills (spikes at the back of the jaw)
    # horns (the left one; the right is its mirror image)
    horn_len=0.62, horn_r=0.075,
    horn_x=0.13, horn_t=0.16,   # base: sideways from the middle; along the head from its back (share)
    horn_up=24.0,           # degrees above level at the base
    horn_out=22.0,          # degrees out to the side from straight back
    horn_curl=38.0,         # degrees it bends forward over its length
    # spikes along the top: heights at the neck, between the shoulders and on the tail
    spk_neck=0.24, spk_back=0.44, spk_tail=0.22, spk_lean=35.0, spk_n=28,
    # legs (the left ones; the right are mirror images). Feet: where the foot's middle meets the ground.
    fl_foot=(0.50, -0.68), hl_foot=(0.50, 0.68),
    fl_sh=(0.40, -0.62, 1.25), fl_el=(0.50, -0.42, 0.74), fl_wr=(0.50, -0.64, 0.28),
    hl_hip=(0.38, 0.60, 1.18), hl_kn=(0.50, 0.30, 0.72), hl_ho=(0.50, 0.86, 0.32),
    fl_r=(0.21, 0.16, 0.13, 0.11),      # front leg radii at shoulder, elbow, wrist, ankle
    hl_r=(0.28, 0.18, 0.13, 0.11),      # hind leg radii at hip, knee, hock, ankle
    fl_mass=0.30, hl_mass=0.40,         # the muscle mass at the top of each leg (radius)
    foot_len=0.36, foot_w=0.15, toe_len=0.22, claw=0.09,
    # wings (the left one): shoulder, elbow, knuckle; four finger tips; the trailing root on the flank
    w_sh=(0.30, -0.45, 1.95), w_el=(0.62, -0.10, 2.35), w_kn=(0.80, -0.30, 3.00),
    w_t1=(1.25, 1.90, 2.30), w_t2=(1.50, 2.60, 1.55), w_t3=(1.35, 1.70, 1.35), w_t4=(1.00, 1.05, 1.40),
    w_root=(0.38, 0.85, 1.55),
    w_sag=0.18,             # how deep the scallops between the finger tips cut in (share of the gap)
    w_bone=0.06, w_finger=0.032,
    thumb=0.14,             # the hooked claw on the knuckle
    # the spade at the tail's tip
    spade_len=0.48, spade_h=0.42, spade_t=0.05,
)

# the landmarks the build is anchored to (from shape.json); set by use_shape()
TAIL_TIP = np.array([0.0, 3.68, 0.29])


# ----------------------------------------------------------------------------- small mesh tools

def unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def rot(axis, deg):
    a = unit(axis)
    t = math.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


def catmull(points, sub=4):
    p = np.asarray(points, float)
    out = []
    for i in range(len(p) - 1):
        p0 = p[i - 1] if i else 2 * p[0] - p[1]
        p1, p2 = p[i], p[i + 1]
        p3 = p[i + 2] if i + 2 < len(p) else 2 * p[-1] - p[-2]
        for s in range(sub):
            t = s / sub
            out.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(p[-1])
    return np.array(out)


def loft(rings, caps=(True, True)):
    """Closed rings (n, m, 3) joined in order; ends closed with a centre fan."""
    rings = np.asarray(rings, float)
    n, m, _ = rings.shape
    V = list(rings.reshape(-1, 3))
    F = []
    for i in range(n - 1):
        for k in range(m):
            k1 = (k + 1) % m
            F.append((i * m + k, i * m + k1, (i + 1) * m + k1, (i + 1) * m + k))
    for end, i in ((0, 0), (1, n - 1)):
        if not caps[end]:
            continue
        c = len(V)
        V.append(rings[i].mean(0))
        for k in range(m):
            k1 = (k + 1) % m
            F.append((c, i * m + k1, i * m + k) if end == 0 else (c, i * m + k, i * m + k1))
    return np.array(V), F


def join(*parts):
    V, F = [], []
    off = 0
    for v, f in parts:
        V.append(np.asarray(v, float))
        F += [tuple(i + off for i in face) for face in f]
        off += len(v)
    return np.concatenate(V), F


def mirror(part):
    """The same mesh on the other side (x -> -x), faces turned so it still faces out."""
    V, F = part
    V = np.asarray(V, float) * [-1, 1, 1]
    return V, [tuple(reversed(f)) for f in F]


def frames(path, side=(1.0, 0.0, 0.0)):
    """Tangent, a side axis kept square to the path (close to `side`) and the third axis, per point."""
    p = np.asarray(path, float)
    T = np.gradient(p, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    S, B = [], []
    for t in T:
        s = np.asarray(side, float) - t * (np.asarray(side, float) @ t)
        if np.linalg.norm(s) < 1e-6:
            s = np.cross(t, [0, 0, 1.0])
        s = unit(s)
        S.append(s)
        B.append(np.cross(t, s))
    return T, np.array(S), np.array(B)


def tube(path, ra, rb=None, side=(1.0, 0.0, 0.0), segs=14, caps=(True, True), flat=0.0):
    """A tube along a path with an oval section: ra along `side`, rb across. flat squashes the
    lower half (toward -z) by that share, for a belly."""
    p = np.asarray(path, float)
    n = len(p)
    ra = np.broadcast_to(np.asarray(ra, float), (n,))
    rb = np.broadcast_to(np.asarray(rb if rb is not None else ra, float), (n,))
    T, S, B = frames(p, side)
    a = np.linspace(0, 2 * math.pi, segs, endpoint=False)
    rings = []
    # one sign for the whole tube: flipping ring by ring twists the tube into creases where the
    # path stands upright (legs, neck)
    sgn_up = 1.0 if np.mean(B[:, 2]) >= 0 else -1.0
    for i in range(n):
        up = sgn_up * B[i]
        sa = np.sin(a)
        if flat:
            sa = np.where(sa < 0, sa * (1 - flat), sa)
        rings.append(p[i] + np.outer(ra[i] * np.cos(a), S[i]) + np.outer(rb[i] * sa, up))
    return loft(rings, caps)


def ellipsoid(c, axes, radii, nu=10, nv=16):
    c = np.asarray(c, float)
    A = np.asarray(axes, float)
    rings = []
    for i in range(1, nu):
        lat = -math.pi / 2 + math.pi * i / nu
        lon = np.linspace(0, 2 * math.pi, nv, endpoint=False)
        d = np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.full(nv, math.sin(lat))], 1)
        rings.append(c + (d * radii) @ A)
    return loft(rings)


def cone(base, tip, r, side=(1.0, 0.0, 0.0), segs=8, rb=None):
    """A pointed cone (a claw, a spike) from a round or oval base to a tip."""
    base, tip = np.asarray(base, float), np.asarray(tip, float)
    t = unit(tip - base)
    s = unit(np.asarray(side, float) - t * (np.asarray(side, float) @ t))
    b = np.cross(t, s)
    a = np.linspace(0, 2 * math.pi, segs, endpoint=False)
    rb = r if rb is None else rb
    ring = base + np.outer(r * np.cos(a), s) + np.outer(rb * np.sin(a), b)
    V = list(ring) + [tip, base]
    F = [(k, (k + 1) % segs, segs) for k in range(segs)] + [((k + 1) % segs, k, segs + 1) for k in range(segs)]
    return np.array(V), F


def curved_horn(base, d0, bend_axis, length, r0, curl, n=10, segs=12):
    """A horn: starts along d0 and turns by `curl` degrees about bend_axis over its length; tapers to a point."""
    pts, d = [np.asarray(base, float)], unit(d0)
    step = length / n
    R = rot(bend_axis, curl / n)
    for _ in range(n):
        pts.append(pts[-1] + d * step)
        d = R @ d
    pts = np.array(pts)
    r = r0 * np.linspace(1.0, 0.08, n + 1) ** 0.8
    return tube(pts, r, r, side=bend_axis, segs=segs, caps=(True, True))


# ----------------------------------------------------------------------------- spine and body

def spine_path(P, sub=6):
    """The neck-torso-tail path and its section sizes (a across, b in the middle plane), with the
    tail bent sideways toward tail_x and its end meeting the spade."""
    ctrl = np.stack([np.zeros(len(P["sp_y"])), P["sp_y"], P["sp_z"], P["sp_a"], P["sp_b"]], 1)
    # the neck starts inside the skull, under its back, so the head always sits on the neck
    B, d, up = head_axes(P)
    a0 = B + d * (0.15 * P["head_len"]) - up * (0.40 * P["head_h"])
    ctrl[0, 1:3] = a0[1:]          # the neck's top point is tied to the head (its knobs only size it)
    path = catmull(ctrl, sub)
    hip = P["sp_y"][5]
    tip_y = P["sp_y"][-1]
    u = np.clip((path[:, 1] - hip) / max(1e-6, tip_y - hip), 0, 1)
    path[:, 0] = P["tail_x"] * u ** 2
    return path[:, :3], path[:, 3], path[:, 4]


def body(P, fine=True):
    p, a, b = spine_path(P, sub=6 if fine else 3)
    return tube(p, a, b, side=(1.0, 0.0, 0.0), segs=28 if fine else 16, flat=P["belly_flat"])


def spine_at(P, s):
    """A point on the spine path at a share s of its length, with its top's height and tangent."""
    p, a, b = spine_path(P, sub=6)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = s * d[-1]
    i = min(len(p) - 2, int(np.searchsorted(d, t)) - 1)
    i = max(0, i)
    w = (t - d[i]) / max(1e-9, d[i + 1] - d[i])
    q = p[i] * (1 - w) + p[i + 1] * w
    T = unit(p[i + 1] - p[i])
    bb = b[i] * (1 - w) + b[i + 1] * w
    up = unit(np.cross(T, [1.0, 0, 0]))
    if up[2] < 0:
        up = -up
    return q, T, up, bb


def spikes(P, fine=True):
    """Blades along the top: from just behind the head to near the spade, tallest between the
    shoulders, leaning back."""
    n = int(P["spk_n"])
    parts = []
    for k in range(n):
        s = 0.03 + 0.90 * k / (n - 1)
        q, T, up, bb = spine_at(P, s)
        # height: neck spikes, then the tall back ones, then shrinking down the tail
        if s < 0.18:
            h = P["spk_neck"] * (0.7 + 0.3 * math.sin(math.pi * s / 0.18))
        elif s < 0.38:
            h = P["spk_back"] * (0.75 + 0.25 * math.sin(math.pi * (s - 0.18) / 0.20))
        else:
            h = P["spk_tail"] * (1.0 - 0.75 * (s - 0.38) / 0.55)
        h *= 1.0 if k % 2 == 0 else 0.78      # jagged: every other one shorter
        base = q + up * (bb * 0.92)
        lean = rot(np.cross(T, up), -P["spk_lean"]) @ up
        tip = base + lean * h
        L = max(0.06, 0.70 * h)
        parts.append(cone(base - T * 0.15 * L, tip, L * 0.5, side=T, segs=8 if fine else 4, rb=0.03 + 0.05 * h))
    return join(*parts)


# ----------------------------------------------------------------------------- head and horns

def head_axes(P):
    pt = math.radians(P["head_pitch"])
    d = np.array([0.0, -math.cos(pt), math.sin(pt)])      # forward along the head
    up = np.array([0.0, math.sin(pt), math.cos(pt)])
    if up[2] < 0:
        up = -up
    return np.array([0.0, P["head_y"], P["head_z"]]), d, up


def head(P, fine=True):
    B, d, up = head_axes(P)
    L = P["head_len"]
    W, H, sw, sh = P["head_w"], P["head_h"], P["snout_w"], P["snout_h"]
    ts = np.linspace(0, 1, 16 if fine else 8)
    kt = [0.0, 0.10, 0.30, 0.55, 0.82, 1.0]
    w = np.interp(ts, kt, [0.70 * W, W, 0.92 * W, 0.5 * (W + sw), sw, 0.55 * sw])
    h = np.interp(ts, kt, [0.75 * H, H, 0.95 * H, 0.5 * (H + sh), sh, 0.55 * sh])
    # the top line rises over the brow and drops to the nose; the centre follows
    lift = np.interp(ts, kt, [0.0, 0.02, P["brow"], 0.0, 0.0, -0.01])
    path = B + np.outer(ts * L, d) + np.outer(lift, up)
    skull = tube(path, w, h, side=(1.0, 0.0, 0.0), segs=20 if fine else 12)
    # lower jaw: from under the skull's back to just short of the nose, hanging a little
    tj = np.linspace(0.08, 0.92, 10 if fine else 6)
    jw = np.interp(tj, kt, [0.65 * W, 0.9 * W, 0.8 * W, 0.5 * (W + sw) * 0.85, sw * 0.85, sw * 0.6])
    jh = np.full(len(tj), P["jaw_h"]) * np.interp(tj, [0, 0.5, 1], [1.4, 1.0, 0.7])
    hz = np.interp(tj, ts, h)
    jpath = B + np.outer(tj * L, d) - np.outer(hz * 0.75 + P["jaw_drop"], up)
    jaw = tube(jpath, jw, jh, side=(1.0, 0.0, 0.0), segs=16 if fine else 10)
    parts = [skull, jaw]
    # brow ridges over the eyes, and cheek frills at the back of the jaw pointing back
    for sgn in (1, -1):
        e = B + d * (0.33 * L) + up * (0.82 * H + P["brow"]) + np.array([sgn * 0.62 * W, 0, 0])
        parts.append(ellipsoid(e, [unit(d), [1, 0, 0], up], [0.16 * L, 0.07, 0.045], nu=6 if fine else 4,
                               nv=10 if fine else 6))
        if P["frill"] > 0:
            for j, (t, zz, ln) in enumerate([(0.12, -0.3, 1.0), (0.05, 0.1, 0.8), (0.20, -0.75, 0.7)]):
                base = B + d * (t * L) + up * (zz * H) + np.array([sgn * 0.85 * W, 0, 0])
                dirn = unit(-d * 1.0 + np.array([sgn * 0.6, 0, 0]) + up * 0.15)
                parts.append(cone(base, base + dirn * P["frill"] * ln, 0.035, side=up, segs=6 if fine else 4,
                                  rb=0.022))
    return join(*parts)


def horn(P, sgn, fine=True):
    B, d, up = head_axes(P)
    base = B + d * (P["horn_t"] * P["head_len"]) + up * (0.85 * P["head_h"]) + np.array([sgn * P["horn_x"], 0, 0])
    back = -d
    out = math.radians(P["horn_out"])
    hor = unit(back * math.cos(out) + np.array([sgn, 0, 0]) * math.sin(out))
    el = math.radians(P["horn_up"])
    d0 = unit(hor * math.cos(el) + np.array([0, 0, 1.0]) * math.sin(el))
    side = unit(np.cross(d0, [0, 0, 1.0]))
    # curl forward: turn about `side` in the sense that brings the tip toward the snout
    t1 = rot(side, 10) @ d0
    if t1 @ d < d0 @ d:
        side = -side
    return curved_horn(base, d0, side, P["horn_len"], P["horn_r"], P["horn_curl"], n=12 if fine else 6,
                       segs=12 if fine else 8)


# ----------------------------------------------------------------------------- legs and feet

def foot(P, x, y, toes_dir=(0, -1, 0), fine=True):
    """A foot standing at (x, y) on the ground: a pad, three toes forward, a dew claw behind, claws."""
    f = unit(toes_dir)
    s = unit(np.cross(f, [0, 0, 1.0]))
    c = np.array([x, y, 0.0])
    L, W = P["foot_len"], P["foot_w"]
    parts = [ellipsoid(c + np.array([0, 0, 0.07]), [f, s, [0, 0, 1]], [L * 0.5, W, 0.075], nu=6 if fine else 4,
                       nv=12 if fine else 8)]
    for k, ang in enumerate((-24, 0, 24)):
        dirn = rot([0, 0, 1], ang) @ f
        root = c + f * (L * 0.25) + np.array([0, 0, 0.06])
        mid = root + dirn * P["toe_len"] * 0.6 + np.array([0, 0, -0.01])
        end = root + dirn * P["toe_len"] + np.array([0, 0, -0.025])
        parts.append(tube([root, mid, end], [0.065, 0.055, 0.045], side=s, segs=8 if fine else 6))
        parts.append(cone(end - dirn * 0.01, end + dirn * P["claw"] + np.array([0, 0, -0.03]), 0.032,
                          side=s, segs=6 if fine else 4))
    dew = c - f * (L * 0.45) + np.array([0, 0, 0.10])
    parts.append(cone(dew, dew - f * P["claw"] * 0.9 + np.array([0, 0, -0.06]), 0.03, side=s, segs=6 if fine else 4))
    return join(*parts)


def leg(P, sgn, front=True, fine=True):
    if front:
        top, mid, low, (fx, fy), r, mass = P["fl_sh"], P["fl_el"], P["fl_wr"], P["fl_foot"], P["fl_r"], P["fl_mass"]
    else:
        top, mid, low, (fx, fy), r, mass = P["hl_hip"], P["hl_kn"], P["hl_ho"], P["hl_foot"], P["hl_r"], P["hl_mass"]
    m = np.array([sgn, 1, 1])
    # the shoulder or hip sits inside the body: at most 70% of the body's half width there (a leg
    # hung outside the body read as a crutch, with its muscle as a lump on the side)
    a_here = float(np.interp(top[1], P["sp_y"][2:], P["sp_a"][2:])) if np.all(np.diff(P["sp_y"][2:]) > 0) else P["sp_a"][4]
    top = (min(top[0], 0.70 * a_here), top[1], top[2])
    ankle = np.array([fx, fy + (0.02 if front else 0.06), 0.15])
    # the muscle at the top of the leg is part of the leg's own tube: it starts inside the body, above
    # and inward of the shoulder or hip, as thick as `mass`, and narrows into the upper leg. (A separate
    # muscle ball read as an egg or a disc stuck on the chest.)
    # It starts small, deep in the body, so its end cap never shows.
    deep = np.array([0.0, top[1], top[2] + 0.02])
    inner = np.array([0.45 * top[0], top[1], top[2] + 0.12])
    joints = np.array([deep, inner, top, mid, low, ankle]) * m
    path = catmull(joints, sub=5 if fine else 3)
    rr = np.interp(np.linspace(0, 5, len(path)), [0, 1, 2, 3, 4, 5],
                   [0.45 * mass, mass, max(r[0], 0.9 * mass), r[1], r[2], r[3]])
    parts = [tube(path, rr * (0.85 if front else 0.9), rr * 1.1, side=(1, 0, 0), segs=18 if fine else 10)]
    parts.append(foot(P, sgn * fx, fy, fine=fine))
    return join(*parts)


# ----------------------------------------------------------------------------- wings

def _bone_chain(points, r0, r1, fine):
    pts = catmull(points, sub=4 if fine else 2) if len(points) > 2 else np.linspace(points[0], points[1], 6 if fine else 3)
    return tube(pts, np.linspace(r0, r1, len(pts)), None, side=(0, 0, 1), segs=10 if fine else 6)


def _sample(points, n):
    """n points spread evenly along a polyline."""
    p = np.asarray(points, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, p[:, k]) for k in range(3)], 1)


def panel(A, Bc, sag, K, n=10, m=8):
    """Membrane between two edges A(u) and B(u) that start together (or close) and end at their tips;
    the trailing edge between the tips is scalloped in toward K by sag."""
    A, Bc = _sample(A, n), _sample(Bc, n)
    gap = np.linalg.norm(A[-1] - Bc[-1])
    V = []
    for i in range(n):
        u = i / (n - 1)
        for j in range(m):
            v = j / (m - 1)
            q = A[i] * (1 - v) + Bc[i] * v
            q = q + unit(K - q) * sag * gap * math.sin(math.pi * v) * u ** 3
            V.append(q)
    F = []
    for i in range(n - 1):
        for j in range(m - 1):
            F.append((i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j))
    return np.array(V), F


def wing(P, fine=True):
    """The left wing: bones and membrane (as two parts)."""
    S, E, K = (np.array(P[k], float) for k in ("w_sh", "w_el", "w_kn"))
    tips = [np.array(P[f"w_t{i}"], float) for i in range(1, 5)]
    root = np.array(P["w_root"], float)
    bones = [_bone_chain([S, E, K], P["w_bone"] * 1.3, P["w_bone"], fine)]
    fingers = []
    for i, T in enumerate(tips):
        # each finger bows a little toward the trailing side, like a bat's
        mid = K + (T - K) * 0.5 + unit(np.cross(T - K, [0, 0, 1.0])) * 0.0
        fingers.append([K, mid, T])
        bones.append(_bone_chain([K, mid, T], P["w_finger"], P["w_finger"] * 0.35, fine))
    # the thumb claw on the knuckle, hooked forward and up
    fwd = unit(np.array([0, -1.0, 0.4]))
    bones.append(cone(K, K + fwd * P["thumb"] + np.array([0, 0, 0.03]), 0.04, segs=8 if fine else 4))
    n, m = (14, 10) if fine else (7, 5)
    mem = [panel(fingers[i], fingers[i + 1], P["w_sag"], K, n, m) for i in range(3)]
    # last panel: from the last finger to the flank: the arm back down to the shoulder, then along the body
    body_edge = [K, E, S, root]
    mem.append(panel(fingers[3], body_edge, P["w_sag"] * 0.8, K, n, m))
    return join(*bones), join(*mem)


# ----------------------------------------------------------------------------- spade

def spade(P, fine=True):
    """The arrowhead at the tail's tip, flat and upright, its point at the marked tail tip."""
    p, a, b = spine_path(P, sub=6)
    end = p[-1]
    d = unit(TAIL_TIP - end) if np.linalg.norm(TAIL_TIP - end) > 0.05 else unit(p[-1] - p[-2])
    L, H, t = P["spade_len"], P["spade_h"], P["spade_t"]
    base = TAIL_TIP - d * L
    up = unit(np.array([0, 0, 1.0]) - d * d[2])
    side = np.cross(d, up)
    outline = [(-0.10 * L, 0.05 * H), (-0.06 * L, 0.50 * H), (0.30 * L, 0.30 * H), (L, 0.0),
               (0.30 * L, -0.30 * H), (-0.06 * L, -0.50 * H), (-0.10 * L, -0.05 * H)]
    top = [base + d * u + up * v + side * (t / 2) for u, v in outline]
    bot = [base + d * u + up * v - side * (t / 2) for u, v in outline]
    nn = len(outline)
    V = top + bot + [base + d * (0.3 * L) + side * (t / 2), base + d * (0.3 * L) - side * (t / 2)]
    ct, cb = 2 * nn, 2 * nn + 1
    F = [(ct, k, (k + 1) % nn) for k in range(nn)]
    F += [(cb, nn + (k + 1) % nn, nn + k) for k in range(nn)]
    F += [(k, nn + k, nn + (k + 1) % nn, (k + 1) % nn) for k in range(nn)]
    # the tail's last stretch into the spade
    neck = tube([end, base + d * 0.02], [a[-1], 0.035], [b[-1], 0.035], side=side, segs=10 if fine else 6)
    return join((np.array(V), F), neck)


# ----------------------------------------------------------------------------- the whole dragon

def build(P=P, fine=True):
    parts = {"Body": body(P, fine), "Head": head(P, fine), "Spikes": spikes(P, fine), "Spade": spade(P, fine)}
    parts["Horn_L"] = horn(P, 1, fine)
    parts["Horn_R"] = horn(P, -1, fine)
    for name, front in (("F", True), ("H", False)):
        L = leg(P, 1, front, fine)
        parts[f"Leg_{name}L"] = L
        parts[f"Leg_{name}R"] = mirror(L)
    bones, mem = wing(P, fine)
    parts["Wing_L"], parts["Membrane_L"] = bones, mem
    parts["Wing_R"], parts["Membrane_R"] = mirror(bones), mirror(mem)
    # nothing goes under the ground: claws and toes that reach below it are flattened onto it (a
    # flat sole where the foot meets the ground)
    for n, (V, F) in parts.items():
        V = np.asarray(V, float)
        if V[:, 2].min() < 0:
            V = V.copy()
            V[:, 2] = np.maximum(V[:, 2], 0.0)
            parts[n] = (V, F)
    return parts


def use_shape(shape):
    """Anchor the build to a fitted frame's landmarks (the spade's tip on the marked tail tip)."""
    global TAIL_TIP
    lm = shape["landmarks"]
    TAIL_TIP = np.array([0.0, lm["tail"][1], lm["tail"][2]])


# ----------------------------------------------------------------------------- into Blender

MEMBRANE_T = 0.03       # metres: the wing membranes' thickness (thin shells)


def to_blender(parts, scene=None, join_skin=False, voxel=0.012, smooth=6):
    """Blender objects in metres (the frame is already metres, Z up). Membranes get their
    thickness (MEMBRANE_T) by a solidify. With join_skin, every part becomes one closed skin
    ('Dragon') by a voxel remesh, then smoothed; voxel must stay well under MEMBRANE_T or the
    membranes break up."""
    import bmesh
    import bpy
    scene = scene or bpy.context.scene
    obs = {}
    for name, (V, F) in parts.items():
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in np.asarray(V)], [], [tuple(f) for f in F])
        me.validate()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        if not name.startswith("Membrane"):
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        for p in me.polygons:
            p.use_smooth = True
        if name.startswith("Membrane"):
            s = ob.modifiers.new("thick", "SOLIDIFY")
            s.thickness = MEMBRANE_T
            s.offset = 0.0
            s.use_even_offset = True
        obs[name] = ob
    if join_skin:
        obs = {"Dragon": _merge_remesh(scene, list(obs.values()), "Dragon", voxel, smooth)}
    return obs


def _merge_remesh(scene, objs, name, voxel, smooth):
    import bmesh
    import bpy
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    bm = bmesh.new()
    for o in objs:
        tmp = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    bm.to_mesh(me)
    bm.free()
    for o in objs:
        bpy.data.objects.remove(o)
    m = ob.modifiers.new("remesh", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = voxel
    m.adaptivity = 0.0
    if smooth:
        s = ob.modifiers.new("smooth", "CORRECTIVE_SMOOTH")
        s.factor = 0.5
        s.iterations = smooth
        s.smooth_type = "SIMPLE"
        s.use_only_smooth = True
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    old = ob.data
    ob.data = new
    new.name = name
    bpy.data.meshes.remove(old)
    # the remesh leaves crumbs where a tip is thinner than a voxel (claw, frill and spike points):
    # keep only pieces of at least 1% of the largest one
    bm = bmesh.new()
    bm.from_mesh(new)
    bm.verts.ensure_lookup_table()
    seen, islands = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        isl, stack = [v], [v]
        seen.add(v.index)
        while stack:
            x = stack.pop()
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index)
                    isl.append(y)
                    stack.append(y)
        islands.append(isl)
    big = max(len(i) for i in islands)
    crumbs = [v for i in islands if len(i) < 0.01 * big for v in i]
    if crumbs:
        bmesh.ops.delete(bm, geom=crumbs, context="VERTS")
    bm.to_mesh(new)
    bm.free()
    for p in new.polygons:
        p.use_smooth = True
    return ob


def gray_views(scene, path, angles=((0, 8), (45, 8), (90, 8), (180, 8), (270, 15), (35, 55)), size=(520, 440),
               labels=None, target=(0.0, 0.9, 1.5), distance=11.0):
    """Gray renders of the scene from around the dragon. Azimuth 0 looks at its face (from -Y)."""
    import os
    from openblendeye import photo_ref
    panels = []
    tmp = os.path.join(os.path.dirname(path), "_gv.png")
    for az, el in angles:
        p = photo_ref.CamParams(target=target, azimuth=az, elevation=el, distance=distance, lens=50.0)
        cam = photo_ref.make_camera(scene, p, name="Look")
        panels.append(photo_ref.render_gray(scene, cam, size, tmp))
    os.remove(tmp)
    photo_ref.side_by_side(panels, labels or [f"{a} deg, {e} up" for a, e in angles], path)
