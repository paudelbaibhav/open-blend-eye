"""A gray long (Chinese-style, serpentine) dragon: no wings, a long body in a level S-wave, four short
legs, branching antlers, whiskers, a mane from the head down the back, a beard and a tail tuft.

The second dragon (step 20) is Baibhav's blue storm dragon, drawn by an image model as an 8-view
orthographic sheet. models/dragon.py is the winged (western) template; this file is the long body
type, with the same frame, the same small mesh tools and the same Blender and check functions, so
models/check_dragon.py and models/gate_dragon.py fit and gate either one (shape.json says which:
"kind": "long").

Dragon frame (models/fit_dragon.py, frame_long): metres, origin on the ground midway between the front
and hind feet, x = the dragon's left, y = back (toward the tail), z = up.

Parts (each a (V, F) mesh in the frame; build() returns them by name):
  Body     neck, torso and tail as one tube through the spine's control points: the neck rises
           almost straight up to the head, the body runs back in a shallow up-and-down wave
  Head     skull, long snout, heavy jaw and brows (models/dragon.py's head, no cheek spikes)
  Antler_X a branching antler: a main beam that sweeps back and up, with tines forward and up
  Whisker_X  a long thin whisker from the side of the snout, curving out and down
  Beard    a soft mass hanging under the chin
  Mane     soft tufts along the top of the neck and back, the biggest behind the head, and a ruff of
           lobes round the back of the head (fur as big soft shapes, not strands)
  Leg_XY   short legs (shoulder or hip, elbow or knee, wrist or hock) with the clawed feet of
           models/dragon.py
  Tuft     the big fur brush at the tail's end
"""

import math

import numpy as np

from dragon import (catmull, ellipsoid, foot, gray_views, head, join, mirror, rot,  # noqa: F401 (gray_views,
                    to_blender, tube, unit)                                    # to_blender: used by the gate)

KIND = "long"

# ----------------------------------------------------------------------------- knobs

N_SP = 12
P = dict(
    # spine control points from the top of the neck (tied to the head) to the tail's end at the tuft,
    # in the middle plane (x = 0): y, z of the path; a = half width (x), b = half thickness across the
    # path in the y-z plane
    sp_y=[-3.30, -3.25, -3.15, -2.95, -2.45, -1.50, -0.30, 1.00, 2.10, 3.10, 3.90, 4.45],
    sp_z=[3.60, 3.20, 2.45, 1.70, 1.30, 1.45, 1.95, 2.20, 2.05, 1.60, 1.10, 0.80],
    sp_a=[0.28, 0.30, 0.32, 0.36, 0.42, 0.42, 0.42, 0.40, 0.37, 0.30, 0.20, 0.12],
    sp_b=[0.34, 0.36, 0.40, 0.45, 0.52, 0.56, 0.58, 0.55, 0.50, 0.40, 0.27, 0.15],
    belly_flat=0.10,
    # head (models/dragon.py's head: these keys)
    head_y=-3.25, head_z=3.85, head_len=1.40, head_pitch=-13.0,
    head_w=0.30, head_h=0.30, snout_w=0.16, snout_h=0.14,
    brow=0.06, jaw_h=0.12, jaw_drop=0.04, frill=0.0,
    # antlers (the left one; the right is its mirror image)
    ant_t=0.30,             # base: along the head from its back (share of head_len)
    ant_x=0.16,             # base: sideways from the middle
    ant_len=1.55, ant_r=0.07,
    ant_up=40.0,            # degrees above level at the base
    ant_out=55.0,           # degrees out to the side from straight back
    ant_curl=25.0,          # degrees the beam bends up and forward over its length
    tine_len=0.45,          # the tines' length as a share of the beam
    tine_n=3,
    # whiskers: from the side of the snout, out and down
    wh_len=1.9, wh_r=0.03, wh_out=70.0, wh_drop=55.0,
    # beard under the chin: length (down), width (half, sideways), depth (half, front to back)
    beard_len=0.95, beard_w=0.22, beard_d=0.16, beard_t=0.45,
    # mane: tuft heights along the spine (share of its length) at the head ruff, the neck, the back
    # and the tail; width is the tufts' half width sideways; lean back in degrees
    mane_head=0.75, mane_neck=0.55, mane_back=0.30, mane_tail=0.25, mane_w=0.30, mane_lean=35.0,
    mane_n=34,
    ruff=0.55,              # the lobes round the back of the head (radius)
    ruff_out=0.45,          # how far the side lobes stand out from the middle
    # legs (the left ones; the right are mirror images). Feet: where the foot's middle meets the ground.
    fl_foot=(0.55, -2.43), hl_foot=(0.62, 2.43),
    fl_sh=(0.30, -2.45, 1.20), fl_el=(0.50, -2.25, 0.72), fl_wr=(0.55, -2.45, 0.30),
    hl_hip=(0.30, 2.40, 1.75), hl_kn=(0.58, 2.10, 1.05), hl_ho=(0.62, 2.60, 0.40),
    fl_r=(0.24, 0.17, 0.13, 0.11), hl_r=(0.28, 0.19, 0.14, 0.11),
    foot_len=0.40, foot_w=0.17, toe_len=0.26, claw=0.11,
    # fur under the chest, between the front legs (the front view draws it reaching the ground):
    # half width, how far it hangs below the chest's underside, half depth front to back
    chest_w=0.30, chest_drop=0.55, chest_d=0.30,
    # the tail's tuft: half length along the tail, half width, half height, and how far past the
    # spine's end it reaches
    tuft_len=0.60, tuft_w=0.32, tuft_h=0.62, tuft_drop=0.10,
)

TAIL_TIP = np.array([0.0, 4.97, 0.64])


# ----------------------------------------------------------------------------- spine and body

def head_axes(P):
    pt = math.radians(P["head_pitch"])
    d = np.array([0.0, -math.cos(pt), math.sin(pt)])
    up = np.array([0.0, math.sin(pt), math.cos(pt)])
    if up[2] < 0:
        up = -up
    return np.array([0.0, P["head_y"], P["head_z"]]), d, up


def spine_path(P, sub=6):
    ctrl = np.stack([np.zeros(N_SP), P["sp_y"], P["sp_z"], P["sp_a"], P["sp_b"]], 1)
    B, d, up = head_axes(P)
    # the neck's top point sits inside the skull's back half, under it (lesson 7 of the fire dragon)
    a0 = B + d * (0.20 * P["head_len"]) - up * (0.30 * P["head_h"])
    ctrl[0, 1:3] = a0[1:]
    path = catmull(ctrl, sub)
    return path[:, :3], path[:, 3], path[:, 4]


def body(P, fine=True):
    p, a, b = spine_path(P, sub=6 if fine else 3)
    return tube(p, a, b, side=(1.0, 0.0, 0.0), segs=28 if fine else 16, flat=P["belly_flat"])


def spine_samples(P, s):
    """Points on the spine path at shares s of its length: point, tangent, the dorsal direction (the
    back's side of the tube: up on the body, backward on the rising neck) and the half sizes."""
    p, a, b = spine_path(P, sub=6)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    out = []
    for si in np.atleast_1d(s):
        t = si * d[-1]
        i = int(np.clip(np.searchsorted(d, t) - 1, 0, len(p) - 2))
        w = (t - d[i]) / max(1e-9, d[i + 1] - d[i])
        q = p[i] * (1 - w) + p[i + 1] * w
        T = unit(p[i + 1] - p[i])
        dors = unit(np.cross([1.0, 0, 0], T))
        out.append((q, T, dors, a[i] * (1 - w) + a[i + 1] * w, b[i] * (1 - w) + b[i + 1] * w))
    return out


def spine_length(P):
    p, _, _ = spine_path(P, sub=6)
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())


# ----------------------------------------------------------------------------- head parts

def antler(P, sgn, fine=True):
    """A branching antler: the main beam from the top of the head, back and up, bending up toward its
    tip; tines from the beam's top side, forward and up."""
    B, d, up = head_axes(P)
    base = B + d * (P["ant_t"] * P["head_len"]) + up * (0.80 * P["head_h"]) + np.array([sgn * P["ant_x"], 0, 0])
    back = -d
    out = math.radians(P["ant_out"])
    hor = unit(back * math.cos(out) + np.array([sgn, 0, 0]) * math.sin(out))
    el = math.radians(P["ant_up"])
    d0 = unit(hor * math.cos(el) + np.array([0, 0, 1.0]) * math.sin(el))
    side = unit(np.cross(d0, [0, 0, 1.0]))
    if (rot(side, 10) @ d0)[2] < d0[2]:      # bend so the tip turns up
        side = -side
    n = 12 if fine else 6
    pts, dd = [base], d0
    R = rot(side, P["ant_curl"] / n)
    for _ in range(n):
        pts.append(pts[-1] + dd * P["ant_len"] / n)
        dd = R @ dd
    pts = np.array(pts)
    r = P["ant_r"] * np.linspace(1.0, 0.25, n + 1)
    parts = [tube(pts, r, r, side=side, segs=10 if fine else 6)]
    # tines: from 30% to 80% of the beam, pointing up and forward (toward the snout)
    k = int(P["tine_n"])
    for j in range(k):
        u = 0.30 + 0.50 * j / max(1, k - 1)
        i = int(round(u * n))
        q = pts[i]
        tdir = unit(np.array([0, 0, 1.0]) * 1.0 + d * 0.55 + np.array([sgn * 0.15, 0, 0]))
        L = P["tine_len"] * P["ant_len"] * (1.0 - 0.35 * j / max(1, k - 1))
        rr = r[i] * 0.75
        mid = q + tdir * L * 0.5 + d * 0.04 * L
        parts.append(tube(catmull([q, mid, q + tdir * L], 2 if fine else 1), np.linspace(rr, rr * 0.25, 5 if fine else 3),
                          None, side=side, segs=8 if fine else 5))
    return join(*parts)


def whisker(P, sgn, fine=True):
    """A whisker: from the side of the snout, out to the side and then hanging down."""
    B, d, up = head_axes(P)
    base = B + d * (0.88 * P["head_len"]) + np.array([sgn * 0.8 * P["snout_w"], 0, 0]) + up * 0.02
    o = math.radians(P["wh_out"])
    d0 = unit(d * math.cos(o) + np.array([sgn * math.sin(o), 0, 0]))
    n = 10 if fine else 5
    pts, dd = [base], d0
    L = P["wh_len"]
    for i in range(n):
        pts.append(pts[-1] + dd * L / n)
        # turn down over its length
        ax = unit(np.cross(dd, [0, 0, 1.0]))
        dd = rot(ax, -P["wh_drop"] / n) @ dd
        if dd[2] > 0:
            dd = rot(ax, P["wh_drop"] / n) @ dd
    r = P["wh_r"] * np.linspace(1.0, 0.4, n + 1)
    return tube(np.array(pts), r, r, side=(0, 0, 1.0), segs=6 if fine else 4)


def beard(P, fine=True):
    """The beard: a soft tapering mass hanging under the chin."""
    B, d, up = head_axes(P)
    top = B + d * (P["beard_t"] * P["head_len"]) - up * (P["head_h"] * 0.9 + P["jaw_h"])
    L = P["beard_len"]
    pts = [top + np.array([0, 0, 0.1]), top - np.array([0, 0, 0.35 * L]) - d * 0.05,
           top - np.array([0, 0, 0.75 * L]) - d * 0.10, top - np.array([0, 0, L]) - d * 0.12]
    pts = catmull(pts, 3 if fine else 2)
    t = np.linspace(0, 1, len(pts))
    w = P["beard_w"] * (0.85 + 0.6 * t - 1.2 * t ** 2.2).clip(0.15)
    dep = P["beard_d"] * (1.0 - 0.6 * t)
    return tube(pts, w, dep, side=(1.0, 0, 0), segs=14 if fine else 8)


# ----------------------------------------------------------------------------- fur

def lock(root, d, back, length, width, thick, curl=25.0, fine=True):
    """One lock of fur: a tapered blade from a root buried in the body, out along d and bending
    toward `back` by `curl` degrees, widest a quarter of the way out and pointed at its tip.
    Round lumps read as beads or bubbles in a gray model (storm lesson); pointed locks read as fur."""
    d = unit(np.asarray(d, float))
    back = np.asarray(back, float)
    axis = np.cross(d, back)
    axis = unit(axis) if np.linalg.norm(axis) > 1e-6 else np.array([1.0, 0, 0])
    n = 7 if fine else 4
    R = rot(axis, curl / n)
    pts, dd = [np.asarray(root, float)], d
    for _ in range(n):
        dd = R @ dd
        pts.append(pts[-1] + dd * length / n)
    t = np.linspace(0.0, 1.0, n + 1)
    prof = np.clip(np.minimum(0.55 + 1.8 * t, 1.25 * (1.0 - t) ** 0.85), 0.04, None)
    side = unit(np.cross(d, unit(back - d * (back @ d)))) if np.linalg.norm(back - d * (back @ d)) > 1e-6 \
        else np.array([1.0, 0, 0])
    return tube(pts, width * prof, thick * prof, side=side, segs=10 if fine else 6)


def mane(P, fine=True):
    """Soft fur along the back as pointed locks rooted in the body, leaning back toward the tail,
    tallest behind the head, and a ruff of locks round the back of the head, sweeping back and down."""
    n = int(P["mane_n"]) if fine else max(10, int(P["mane_n"]) // 2)
    parts = []
    ss = np.linspace(0.02, 0.93, n)
    step = spine_length(P) / n
    for k, (q, T, dors, a, b) in enumerate(spine_samples(P, ss)):
        s = ss[k]
        h = float(np.interp(s, [0.0, 0.08, 0.22, 0.40, 0.80, 0.93],
                            [P["mane_head"], P["mane_head"], P["mane_neck"], P["mane_back"], P["mane_tail"],
                             0.6 * P["mane_tail"]]))
        h *= 1.0 if k % 2 == 0 else 0.8
        ln = math.radians(P["mane_lean"])
        lean = unit(dors * math.cos(ln) + T * math.sin(ln))
        w = P["mane_w"] * float(np.interp(s, [0, 0.2, 0.5, 1.0], [1.3, 1.1, 0.9, 0.7]))
        root = q + dors * (b * 0.55)
        parts.append(lock(root, lean, T, h + 0.2 * b, w, max(0.12, 1.2 * step), curl=20.0, fine=fine))
    # the ruff: locks round the back of the head, on both sides and above the neck, sweeping back
    B, d, up = head_axes(P)
    back = B - d * 0.05
    R = P["ruff"]
    tail = -d
    for sx, sz, sy, rr in ((0, 0.35, 0.35, 1.0), (1, 0.05, 0.25, 0.85), (-1, 0.05, 0.25, 0.85),
                           (1, -0.45, 0.35, 0.75), (-1, -0.45, 0.35, 0.75), (0, -0.30, 0.55, 0.8),
                           (0.6, 0.30, 0.30, 0.8), (-0.6, 0.30, 0.30, 0.8)):
        c = back + np.array([sx * P["ruff_out"], sy, sz])
        out = c - back
        root = back + out * 0.25
        dirn = unit(out + tail * 0.35 * R + np.array([0, 0, -0.15 * R]))
        L = np.linalg.norm(c - root) + R * rr * 0.9
        parts.append(lock(root, dirn, tail, L, R * rr * 0.62, R * rr * 0.55, curl=30.0, fine=fine))
    return join(*parts)


def chest_fur(P, fine=True):
    """Soft fur hanging under the chest between the front legs."""
    y = P["fl_sh"][1] - 0.05
    z = float(np.interp(y, P["sp_y"][3:], P["sp_z"][3:])) if np.all(np.diff(P["sp_y"][3:]) > 0) else P["sp_z"][4]
    b = float(np.interp(y, P["sp_y"][3:], P["sp_b"][3:])) if np.all(np.diff(P["sp_y"][3:]) > 0) else P["sp_b"][4]
    top = np.array([0.0, y, z - 0.3 * b])
    H = 0.7 * b + P["chest_drop"]
    # hanging locks, not a ball (a round chest-fur ball read as a ball between the front legs)
    parts = []
    for sx, s in ((0.0, 1.0), (0.55, 0.85), (-0.55, 0.85)):
        root = top + np.array([sx * P["chest_w"] * 0.6, 0.0, 0.0])
        d = np.array([sx * 0.15, 0.25, -1.0])
        parts.append(lock(root, d, np.array([0, 1.0, 0]), H * 1.05 * s, P["chest_w"] * 0.7 * s,
                          P["chest_d"] * 1.1 * s, curl=15.0, fine=fine))
    return join(*parts)


def tuft(P, fine=True):
    """The tail's brush: a big soft mass round the tail's end, its far end at the marked tail point,
    with a few lobes so it reads as fur and not as a ball."""
    p, a, b = spine_path(P, sub=6)
    end = p[-1]
    d = unit(TAIL_TIP - end) if np.linalg.norm(TAIL_TIP - end) > 0.1 else unit(p[-1] - p[-2])
    L, W, H = P["tuft_len"], P["tuft_w"], P["tuft_h"]
    c = TAIL_TIP - d * L
    up = unit(np.array([0, 0, 1.0]) - d * d[2])
    side = np.cross(d, up)
    cd_ = c - up * P["tuft_drop"]
    # a core and a brush of locks fanning back from the tail's end, the middle ones reaching the tip
    parts = [ellipsoid(cd_ - d * (0.25 * L), [d, side, up], [0.65 * L, 0.75 * W, 0.75 * H],
                       nu=8 if fine else 5, nv=14 if fine else 8)]
    root = cd_ - d * (0.75 * L)
    for (v, u, s) in ((0.0, 0.0, 1.0), (0.6, 0.0, 0.9), (-0.6, 0.0, 0.9), (0.0, 0.65, 0.9), (0.0, -0.65, 0.9),
                      (0.45, 0.45, 0.8), (-0.45, 0.45, 0.8), (0.45, -0.45, 0.8), (-0.45, -0.45, 0.8)):
        tip = cd_ + d * (L * (0.95 - 0.25 * (abs(u) + abs(v)))) + up * (v * H) + side * (u * W)
        parts.append(lock(root, tip - root, d, np.linalg.norm(tip - root), W * 0.45 * s, H * 0.45 * s,
                          curl=0.0, fine=fine))
    # the tail's last stretch into the brush
    parts.append(tube([end, c], [a[-1], 0.6 * a[-1]], [b[-1], 0.6 * b[-1]], side=side, segs=12 if fine else 8))
    return join(*parts)


# ----------------------------------------------------------------------------- legs

def leg(P, sgn, front=True, fine=True):
    if front:
        top, mid, low, (fx, fy), r = P["fl_sh"], P["fl_el"], P["fl_wr"], P["fl_foot"], P["fl_r"]
    else:
        top, mid, low, (fx, fy), r = P["hl_hip"], P["hl_kn"], P["hl_ho"], P["hl_foot"], P["hl_r"]
    m = np.array([sgn, 1, 1])
    ankle = np.array([fx, fy + (0.02 if front else 0.06), 0.16])
    # the leg starts deep inside the body (lesson 12 of the fire dragon: grow the shoulder out of the body)
    deep = np.array([0.0, top[1], top[2] + 0.10])
    joints = np.array([deep, top, mid, low, ankle]) * m
    path = catmull(joints, sub=5 if fine else 3)
    rr = np.interp(np.linspace(0, 4, len(path)), [0, 1, 2, 3, 4], [0.9 * r[0], r[0], r[1], r[2], r[3]])
    parts = [tube(path, rr * 0.9, rr * 1.05, side=(1, 0, 0), segs=16 if fine else 10)]
    parts.append(foot(P, sgn * fx, fy, fine=fine))
    return join(*parts)


# ----------------------------------------------------------------------------- the whole dragon

def build(P=P, fine=True):
    parts = {"Body": body(P, fine), "Head": head(P, fine), "Beard": beard(P, fine), "Mane": mane(P, fine),
             "Tuft": tuft(P, fine), "Chest_fur": chest_fur(P, fine)}
    parts["Antler_L"] = antler(P, 1, fine)
    parts["Antler_R"] = mirror(parts["Antler_L"])
    parts["Whisker_L"] = whisker(P, 1, fine)
    parts["Whisker_R"] = mirror(parts["Whisker_L"])
    for name, front in (("F", True), ("H", False)):
        L = leg(P, 1, front, fine)
        parts[f"Leg_{name}L"] = L
        parts[f"Leg_{name}R"] = mirror(L)
    for n, (V, F) in parts.items():
        V = np.asarray(V, float)
        if V[:, 2].min() < 0:
            V = V.copy()
            V[:, 2] = np.maximum(V[:, 2], 0.0)
            parts[n] = (V, F)
    return parts


def use_shape(shape):
    global TAIL_TIP
    lm = shape["landmarks"]
    TAIL_TIP = np.array([0.0, lm["tail"][1], lm["tail"][2]])


# ----------------------------------------------------------------------------- fitting: knobs, groups, penalty

# section bounds by place along the spine: neck (0-3), chest and body (4-8), tail (9-11)
SEC_A = [(0.18, 0.40), (0.20, 0.42), (0.22, 0.45), (0.25, 0.50), (0.28, 0.55), (0.28, 0.55), (0.28, 0.55),
         (0.26, 0.52), (0.24, 0.50), (0.18, 0.42), (0.10, 0.30), (0.05, 0.20)]
SEC_B = [(0.22, 0.48), (0.24, 0.50), (0.26, 0.55), (0.30, 0.60), (0.35, 0.70), (0.38, 0.75), (0.38, 0.75),
         (0.36, 0.72), (0.32, 0.68), (0.24, 0.55), (0.14, 0.40), (0.06, 0.25)]
KNOBS = {}
for i in range(N_SP):
    KNOBS[f"sp_z.{i}"] = (0.10, 0.3, 4.5)
    KNOBS[f"sp_a.{i}"] = (0.04, *SEC_A[i])
    KNOBS[f"sp_b.{i}"] = (0.04, *SEC_B[i])
for i in range(1, N_SP):
    KNOBS[f"sp_y.{i}"] = (0.10, -4.0, 4.9)
KNOBS.update({
    "belly_flat": (0.05, 0.0, 0.4),
    "head_y": (0.06, -4.0, -2.4), "head_z": (0.06, 2.8, 4.6), "head_len": (0.06, 1.0, 1.9),
    "head_pitch": (4.0, -35, 10), "head_w": (0.025, 0.18, 0.42), "head_h": (0.025, 0.18, 0.42),
    "snout_w": (0.02, 0.08, 0.30), "snout_h": (0.02, 0.08, 0.30), "jaw_h": (0.02, 0.05, 0.25),
    "ant_len": (0.08, 0.9, 2.3), "ant_r": (0.012, 0.04, 0.12), "ant_up": (6.0, 15, 85),
    "ant_out": (6.0, 0, 60), "ant_curl": (8.0, -20, 70), "ant_x": (0.03, 0.05, 0.35), "ant_t": (0.05, 0.1, 0.6),
    "tine_len": (0.05, 0.15, 0.7),
    "beard_len": (0.08, 0.3, 1.5), "beard_w": (0.03, 0.08, 0.4), "beard_d": (0.03, 0.06, 0.35),
    "mane_head": (0.06, 0.2, 1.3), "mane_neck": (0.06, 0.1, 1.0), "mane_back": (0.04, 0.05, 0.7),
    "mane_tail": (0.04, 0.05, 0.7), "mane_w": (0.03, 0.10, 0.60), "mane_lean": (6.0, 0, 70),
    "ruff": (0.05, 0.2, 1.4), "ruff_out": (0.05, 0.1, 0.9),
    "chest_w": (0.04, 0.05, 0.6), "chest_drop": (0.06, 0.0, 1.2), "chest_d": (0.04, 0.08, 0.6),
    "tuft_len": (0.06, 0.25, 1.2), "tuft_w": (0.04, 0.12, 0.7), "tuft_h": (0.06, 0.25, 1.2), "tuft_drop": (0.05, -0.4, 0.6),
})
for k in ("fl_sh", "fl_el", "fl_wr", "hl_hip", "hl_kn", "hl_ho"):
    for i in range(3):
        KNOBS[f"{k}.{i}"] = (0.06, -3, 4.5)
for k in ("fl_foot", "hl_foot"):
    for i in range(2):
        KNOBS[f"{k}.{i}"] = (0.05, -3, 3)
for k in ("fl_r", "hl_r"):
    for i in range(4):
        KNOBS[f"{k}.{i}"] = (0.02, 0.05, 0.45)

GROUPS = {
    "front_leg_y": (["fl_sh.1", "fl_el.1", "fl_wr.1", "fl_foot.1"], 0.12),
    "hind_leg_y": (["hl_hip.1", "hl_kn.1", "hl_ho.1", "hl_foot.1"], 0.12),
    "front_leg_x": (["fl_sh.0", "fl_el.0", "fl_wr.0", "fl_foot.0"], 0.06),
    "hind_leg_x": (["hl_hip.0", "hl_kn.0", "hl_ho.0", "hl_foot.0"], 0.06),
    "neck_y": ([f"sp_y.{i}" for i in (1, 2, 3)], 0.10), "head_yz": (["head_y", "head_z"], 0.08),
    "head_y_neck": (["head_y", "sp_y.1", "sp_y.2"], 0.08),
    "body_z": ([f"sp_z.{i}" for i in (5, 6, 7, 8)], 0.08), "tail_z": ([f"sp_z.{i}" for i in (9, 10, 11)], 0.08),
    "body_y": ([f"sp_y.{i}" for i in (5, 6, 7, 8)], 0.10), "tail_y": ([f"sp_y.{i}" for i in (9, 10, 11)], 0.10),
    "body_ab": ([f"sp_{c}.{i}" for c in "ab" for i in (4, 5, 6, 7, 8)], 0.04),
    "body_a": ([f"sp_a.{i}" for i in range(3, 10)], 0.04),
    "neck_ab": ([f"sp_{c}.{i}" for c in "ab" for i in (0, 1, 2, 3)], 0.03),
    "mane_all": (["mane_head", "mane_neck", "mane_back", "mane_tail"], 0.05),
    "antlers": (["ant_len", "tine_len"], 0.06),
    "tuft_size": (["tuft_len", "tuft_w", "tuft_h"], 0.05),
}


def penalty(P, get):
    """Keeps the fit a long dragon: the spine's height and sections change smoothly, the tail tapers,
    the spine's points stay in order from head to tail (the neck may stand straight up, but the body
    may not fold back on itself), and knobs stay near the template unless the outlines ask."""
    pen = 0.0
    # the neck turns a corner into the chest (it stands almost upright, the body runs back), so the
    # height's smoothness is held only along the body and tail, where a bend is a kink made to fill an
    # outline; on the neck, its points must stay in order going down
    z = np.asarray(P["sp_z"], float)
    pen += 0.08 * float(np.sum(np.diff(z[4:], 2) ** 2))     # the S-wave itself bends about 0.3 m per point
    pen += 5.0 * float(np.sum(np.clip(np.diff(z[:5]) + 0.15, 0, None) ** 2))
    for k in ("sp_a", "sp_b"):
        v = np.asarray(P[k], float)
        pen += 0.6 * float(np.sum(np.diff(v, 2) ** 2))
    y = np.asarray(P["sp_y"], float)
    pen += 0.05 * float(np.sum(np.diff(y[3:], 2) ** 2))
    pen += 5.0 * float(np.sum(np.clip(0.25 - np.diff(y[3:]), 0, None) ** 2))     # body goes back
    for k in ("sp_a", "sp_b"):
        v = np.asarray(P[k], float)[7:]
        pen += 2.0 * float(np.sum(np.clip(np.diff(v), 0, None) ** 2))
    for k, (st, lo, hi) in KNOBS.items():
        d = (get(P, k) - get(DEFAULTS, k)) / (3 * st)
        pen += 0.0004 * d * d
    return pen


DEFAULTS = {k: (tuple(v) if isinstance(v, tuple) else list(v) if isinstance(v, list) else v) for k, v in P.items()}


# ----------------------------------------------------------------------------- the gate's regions

REGIONS = ["head", "antler_L", "antler_R", "whiskers", "beard", "neck", "body", "tail", "tuft", "mane",
           "leg_FL", "leg_FR", "leg_HL", "leg_HR"]
PART_REGION = {"Head": "head", "Antler_L": "antler_L", "Antler_R": "antler_R", "Whisker_L": "whiskers",
               "Whisker_R": "whiskers", "Beard": "beard", "Mane": "mane", "Tuft": "tuft", "Chest_fur": "body",
               "Leg_FL": "leg_FL", "Leg_FR": "leg_FR", "Leg_HL": "leg_HL", "Leg_HR": "leg_HR", "Body": "body"}


def body_region(P, c):
    """Where a body triangle lies along the spine: neck (above the chest, ahead of the front legs),
    body (to the hind legs) or tail."""
    if c[1] < P["fl_sh"][1] + 0.3 and c[2] > P["fl_sh"][2] + 0.35:
        return "neck"
    if c[1] < P["hl_hip"][1] + 0.4:
        return "body"
    return "tail"


FEET = lambda P: (("FL", P["fl_foot"]), ("FR", (-P["fl_foot"][0], P["fl_foot"][1])),  # noqa: E731
                  ("HL", P["hl_foot"]), ("HR", (-P["hl_foot"][0], P["hl_foot"][1])))
