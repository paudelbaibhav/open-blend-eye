"""A gray human, carved from the 14 views of an A-pose man (a photo scan, shown in a 3D viewer).

    from models import human
    shape = human.load_shape()
    parts = human.build(human.P, shape)          # {name: (V, F)} in his frame, metres
    obs = human.to_blender(parts)                 # one skin "Human" plus the two eyeballs

His frame: x toward his left hand, y toward his back, z up, metres, the ground at z = 0 and the
origin between his feet (models/fit_human.py sets it from the marked soles).

How he is made, like a carving that starts from a block and is cut down to the person:
1. **The block**: the 360 eye carves him from the 14 outlines, at 4 mm, and his head at 1.5 mm and
   his feet and hands at 2 mm (models/fit_human_fine.py).
2. **Slice by slice** (models/human_body.py): each leg, the body, each arm and the head are cut
   into thin slices across their own line. In every slice the carve's edge is found all round,
   pulled in where the inside eye's measured spots say the real surface is, and redrawn as a
   smooth curve; the curves are lofted into the part. Outlines alone make every section a polygon
   and fill the hollows; this keeps the true size and outline and loses the flat cuts.
3. **What the views are too soft for is sculpted**: the face (eye sockets, brow, cheekbones,
   nose, lids, lips, chin) placed from the profile the carve shows; the ears set on the head's
   sides; both hands with five fingers; the cap's brim and button; the sneakers
   (models/human_shoe.py); and what he wears: the hoodie's ribbed hem and cuffs, its pocket and
   drawstrings, the shorts' hem and cargo pockets.
4. **One skin**: everything is joined by a voxel remesh into one closed surface and lightly
   smoothed; the soles stand flat on the ground. The eyeballs stay objects of their own.
Gray only: no textures, hair strands or cloth colours. What he wears is kept as he wears it, as
gray form, not guessed away.
"""

import json
import math
import os

import numpy as np

import human_body as hb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EX = os.environ.get("OBE_HUMAN", os.path.join(ROOT, "examples", "human"))   # one person's folder (models/make_human.py)
FRONT = np.array([0.0, -1.0, 0.0])
UP = np.array([0.0, 0.0, 1.0])

# Knobs. The fix rounds in models/check_human.py change these (examples/human/params.json).
P = {
    # 1 and 2. slices
    "body_step": 0.006,       # m between slices
    "body_ring": 144,          # points round a slice of the body or a leg
    "arm_ring": 64,
    "leg_order": 6,           # sines and cosines kept round a slice
    "torso_order": 8,
    "arm_order": 5,
    "along": 2.0,             # slices of smoothing along a part
    "pull": 0.25,              # share of the inside eye's measured move that is made (only inward)
    "pull_in": 0.012,          # m, the deepest pull
    "calf_z": 0.30,           # m, where the legs are found
    "leg_bottom": 0.09,       # m, legs start inside the shoes
    "shoulder_x": 0.165,      # m, shoulder joint out from his middle
    "shoulder_drop": 0.075,   # m, below the top of the shoulder
    "armpit_below": 0.24,     # m, armpit below the shoulder joint
    "torso_half": 0.215,      # m, the body's half width above the armpits (the arms take the rest)
    "arm_cap": 0.09,         # m, widest a sleeve's slice may be (stops it reaching into his side)
    "neck_below_chin": 0.025, # m, top of the body part (the head part takes over)
    "torso_from": -0.01,      # m, the body part starts this far above the crotch (bare: above it, or its
                              # flat bottom shows between the thighs, which the shorts hid)
    # the head and cap (models/human_head.py)
    "neck_len": 0.11,         # m, the head part starts this far under the chin
    "neck_r": 0.0,            # m, bare bodies: the neck column's radius under the chin (0 = off)
    "trap_slope": 3.5,        # with neck_r: how fast the torso's top widens below the neck (m per m)
    "head_order": 10,
    "head_step": 0.003,
    "head_ring": 160,
    "head_pull": 0.0,
    "crown_dome": 2.2,         # fill the cap's crown out to a dome this round (2 = ellipse); 0 keeps the carve
    "head_grow": 0.003,        # m, the strict carve shaves the head a little where a camera is off
    "head_along": 3.0,
    "brim_span": 80.0,        # degrees either side of his front
    "brim_t": 0.006,
    "brim_rise": 0.012,       # m, the brim's edge is this much higher than its root
    "brim_curve": 0.010,      # m, and its sides come down this much
    "seam": 0.0012,
    "seam_w": 0.0022,
    # face (from the nose tip: u to his left, h up, f to his front)
    "eye_h": 0.036,
    "eye_u": 0.032,
    "eye_r": 0.0118,
    "eye_out": 0.004,          # m, eyeball front past the socket's surface
    "eye_w": 0.0145,           # m the eyeball's half width (the opening is wider than the ball is tall)
    "lid_up": 0.55,            # rad, how far over the ball the upper lid comes (its middle)
    "lid_lo": 0.42,
    "lid_up_r": 0.0024,        # m the lids' thickness in the middle (thinner at the corners)
    "lid_lo_r": 0.0018,
    "lid_span": 1.25,          # rad, the lids' reach round the ball to the corners
    "lid_fold": 0.0015,        # m the fold above the upper lid
    "socket": 0.006,
    "brow": 0.004,
    "cheek": 0.009,
    "face_corner": 14,         # passes rounding the corners where the flat carved face meets the sides
    "corner_top": 0.075,       # m over the nose's tip, the top of the rounded zone (the cap's brim hid its edge)
    "corner_back": -0.10,      # m behind the nose's tip, its back (a bare head: the whole head, or a ridge shows)
    "face_round": 0.0,         # m the cheeks fall back from the nose's line, at 7 cm to the side
    "jaw_round": 0.0,          # m more at the jaw
    "eye_band": 0.0,           # m the band of the eyes set back under the brow
    "nose_w": 0.020,
    "nose_r": 1.25,            # the bridge and tip's thickness (x the sizes in nose_part)
    "nose_len": 0.044,
    "bridge_low": 0.003,       # m the bridge sits this much lower than the carved skin there
    "bridge_wide": 1.5,        # the bridge is this much wider than deep
    "wing_r": (0.0095, 0.0072, 0.0085),   # m the nostril wings' half sizes (across, up, deep)
    "wing_up": 0.002,
    "wing_back": 0.002,
    "nose_out": 0.020,
    "mouth_h": -0.036,
    "mouth_w": 0.024,
    "lips": 0.0035,
    "chin": 0.004,
    # ears
    "ear_len": 0.066,
    "ear_w": 0.036,
    "ear_t": 0.009,
    "ear_out": 22.0,           # deg the ear's back edge flares off the head (8 left only its rim showing)
    "ear_sink": 0.0,           # m the ear's middle sits this far inside the carved skin (7 mm buried the shell)
    "ear_ridge": 0.0026,       # m the ridge inside the rim (antihelix)
    "ear_shift": (0.0, 0.0, 0.0),
    "ear_move_L": (0.0, 0.0, 0.0),   # m, a person's own nudge (Deep Detail Check's move, kept only if it helps)
    "ear_move_R": (0.0, 0.0, 0.0),
    # hands
    "hand_len": 0.188,
    "palm_len": 0.104,
    "palm_w": 0.084,
    "palm_t": 0.033,
    "knuckles": 0.0035,        # m the knuckles stand this much off the back of the hand
    "finger_pads": 0.004,      # m the pads under the fingers' roots, on the palm
    "finger_r": 0.0098,
    "finger_spread": 0.0,
    "finger_curl": 5.0,
    "thumb_out": 5.0,
    "thumb_down": 0.0,
    "palm_turn": 20.0,
    "hand_shift": (0.0, 0.0, 0.0),
    # the hoodie
    "hoodie_hem": 0.74,       # m, bottom of the hoodie
    "hem_band": 0.055,
    "rib": 0.0025,
    "groove": 0.0015,
    "pocket_h": 0.19,
    "pocket_w": 0.30,
    "pocket": 0.003,
    "hood_len": 0.30,          # m from the neck down his back
    "hood_w": 0.30,
    "hood": 0.004,             # m the flap stands proud of the back
    "hood_rim": 0.004,
    "folds": 0.0018,           # m depth of the folds above the hem
    "cord_len": 0.20,
    "cord_gap": 0.035,
    "cord_r": 0.0035,
    "cuff_len": 0.065,
    "arm_grow": 0.003,         # m, the sleeves came out thin against the photos
    # the shorts
    "shorts_hem": 0.43,
    "hem_out": 0.0025,
    "cargo_z": 0.06,
    "cargo_h": 0.15,
    "cargo_deg": 38.0,
    "cargo": 0.006,
    "flap_h": 0.045,
    # shoes (models/human_shoe.py)
    "shoe_w": 0.108,
    "shoe_len_add": 0.0,
    "shoe_move_L": (0.0, 0.0, 0.0),   # m, a person's own nudge (kept only if the check improves)
    "shoe_move_R": (0.0, 0.0, 0.0),
    "collar_roll": False,      # the padded roll floated off the leg; the carved leg already holds the collar
    "sole_t": 0.030,
    "sole_lip": 0.004,
    "toe_spring": 0.010,
    "collar_h": 0.135,
    "shaft_from": 0.022,       # m the high-top's shaft wraps the ankle from here up to the collar
    "shaft_t": 0.007,          # m the shaft stands off the ankle this much at the collar
    "shaft_flare": 1.35,       # the shaft's foot reaches at most this far out (times the ankle's)
    "lace_from": 0.075,        # m the laces carry on up the high-top's shaft from here
    "lace_step": 0.013,
    # 4. one skin
    # what he wears. "hoodie": the first human's hoodie, cargo shorts, cap and high-top sneakers.
    # "bare": a bare base body that clothes are made for later as separate pieces (the stocky man):
    # no cap (the head's top is his own, domed), tight briefs kept as a waistband and a hem on the
    # skin, bare feet with toes (models/human_bare.py).
    "outfit": "hoodie",
    "briefs_top": 0.93,       # m, top of the briefs' waistband
    "briefs_hem": 0.70,       # m, the briefs' leg hem
    "band_h": 0.028,
    "band_out": 0.002,
    "hem_step": 0.0015,
    "ankle_z": 0.07,          # m, bare legs end here; the feet take over below
    "foot_top": 0.095,        # m, the foot's top at the heel end
    "toe_h": 0.022,
    "ball_u": 0.74,           # the ball of the foot, as a share of its length from the heel
    "big_toe_r": 0.0125,
    "brow_above_nose": 0.050, # m, a bare head has no brim: the brow is read this far over the nose's tip
    "beard": 0.0,             # m, a beard's thickness over the jaw, chin and upper lip (0: none)
    "beard_from": 0.026,      # m, it starts this far under the nose's tip at the cheeks
    "voxel": 0.0015,           # m the one-skin join; 2.5 mm smudged the eyes and lids away
    "final_smooth": 4,
}

REGIONS = ["face", "head", "hoodie", "forearms", "hands", "shorts", "legs", "shoes"]
PARTS = ["face", "ear_L", "ear_R", "hand_L", "hand_R", "shoe_L", "shoe_R"]
BARE_NAMES = {"hoodie": "body", "shorts": "briefs", "shoes": "feet", "shoe_L": "foot_L", "shoe_R": "foot_R"}


def bare(P):
    return P.get("outfit") == "bare"


def region_names(P):
    """The regions' and parts' names as the checks report them (a bare body has no hoodie)."""
    f = (lambda n: BARE_NAMES.get(n, n)) if bare(P) else (lambda n: n)
    return [f(n) for n in REGIONS], [f(n) for n in PARTS]

def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def rot(axis, deg):
    a = unit(axis)
    t = math.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


def load_shape(path=None):
    return json.load(open(path or os.path.join(EX, "shape.json")))


def load_params(path=None):
    path = path or os.path.join(EX, "params.json")
    out = dict(P)
    if os.path.exists(path):
        out.update(json.load(open(path)))
    for k in ("wing_r", "hand_shift", "ear_shift", "ear_move_L", "ear_move_R", "shoe_move_L", "shoe_move_R"):
        out[k] = tuple(out[k])
    return out


def to_world(L, shape):
    """His frame (metres) to the eye's world units."""
    return (np.asarray(L, float) / shape["scale"]) @ np.array(shape["axes"]) + np.array(shape["origin"])


# ----------------------------------------------------------------------------- mesh tools

def loft(rings, caps=(True, True)):
    rings = np.asarray(rings, float)
    n, m, _ = rings.shape
    V = list(rings.reshape(-1, 3))
    F = []
    for i in range(n - 1):
        for k in range(m):
            k1 = (k + 1) % m
            F.append((i * m + k, i * m + k1, (i + 1) * m + k1, (i + 1) * m + k))
    for end, i in ((0, 0), (1, n - 1)):
        if caps[end]:
            c = len(V)
            V.append(rings[i].mean(0))
            for k in range(m):
                k1 = (k + 1) % m
                F.append((c, i * m + k1, i * m + k) if end == 0 else (c, i * m + k, i * m + k1))
    return np.array(V), F


def tube(path, r, side, segs=14, ra=None):
    """A capped tube along a path, round (radius r) or oval (ra along `side`, r across it), with
    rounded ends (each end closes over a short half-dome)."""
    p = np.asarray(path, float)
    n = len(p)
    r = np.broadcast_to(np.asarray(r, float), (n,)).copy()
    ra = r.copy() if ra is None else np.broadcast_to(np.asarray(ra, float), (n,)).copy()
    T = np.gradient(p, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    a = np.linspace(0, 2 * math.pi, segs, endpoint=False)
    rings = []
    for k, t in ((-1, 0.75), (-1, 0.45)):            # the dome before the first ring
        s = unit(side - T[0] * (side @ T[0]))
        b = np.cross(T[0], s)
        q = math.sqrt(1 - t * t)
        rings.append(p[0] - T[0] * r[0] * t + np.outer(ra[0] * q * np.cos(a), s) + np.outer(r[0] * q * np.sin(a), b))
    for i in range(n):
        s = unit(side - T[i] * (side @ T[i]))
        b = np.cross(T[i], s)
        rings.append(p[i] + np.outer(ra[i] * np.cos(a), s) + np.outer(r[i] * np.sin(a), b))
    for t in (0.45, 0.75):                          # and after the last
        s = unit(side - T[-1] * (side @ T[-1]))
        b = np.cross(T[-1], s)
        q = math.sqrt(1 - t * t)
        rings.append(p[-1] + T[-1] * r[-1] * t + np.outer(ra[-1] * q * np.cos(a), s) + np.outer(r[-1] * q * np.sin(a), b))
    return loft(rings)


def ellipsoid(c, axes, radii, nu=14, nv=20):
    c = np.asarray(c, float)
    A = np.asarray(axes, float)
    rings = []
    for i in range(1, nu):
        lat = -math.pi / 2 + math.pi * i / nu
        lon = np.linspace(0, 2 * math.pi, nv, endpoint=False)
        d = np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.full(nv, np.sin(lat))], 1)
        rings.append(c + (d * np.asarray(radii, float)) @ A)
    return loft(rings)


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


def tri_faces(F):
    out = []
    for f in F:
        for k in range(1, len(f) - 1):
            out.append((f[0], f[k], f[k + 1]))
    return np.array(out, int)


def neighbours(V, F):
    T = tri_faces(F) if not isinstance(F, np.ndarray) else F
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    e = np.concatenate([e, e[:, ::-1]])
    e = np.unique(e, axis=0)
    return e[:, 0], e[:, 1], np.bincount(e[:, 0], minlength=len(V)).astype(float)


def taubin(V, F, n=20, lam=0.5, mu=-0.53, ij=None, fixed=None):
    ii, jj, deg = ij if ij is not None else neighbours(V, F)
    V = V.copy()
    for _ in range(n):
        for k in (lam, mu):
            avg = np.zeros_like(V)
            np.add.at(avg, ii, V[jj])
            step = k * (avg / np.maximum(deg, 1)[:, None] - V)
            if fixed is not None:
                step[fixed] = 0
            V = V + step
    return V


def vnormals(V, T):
    fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, T[:, k], fn)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)



# ----------------------------------------------------------------------------- hands

def hand(P, wrist, a, t, n):
    """Palm, four fingers and a thumb, as tubes in the hand's frame."""
    parts = []
    L, W, T = P["palm_len"], P["palm_w"], P["palm_t"]
    # palm: oval sections from the wrist (narrow, round) to the knuckles (wide, flat)
    ang = np.linspace(0, 2 * math.pi, 20, endpoint=False)
    rings = []
    for s in np.linspace(-0.025, L, 9):
        f = np.clip(s / L, 0, 1)
        hw = (0.028 + (W / 2 - 0.028) * min(1.0, f * 1.6)) * (0.96 if f > 0.9 else 1.0)
        ht = 0.5 * T * (1.0 - 0.18 * f) * (1.08 if s < 0.01 else 1.0)
        thumbside = 0.006 * math.sin(math.pi * f)          # the thumb's muscle bulges the palm
        c = wrist + a * s + n * 0.002 * f
        rings.append(c + np.outer(hw * np.cos(ang), t) + np.outer(ht * np.sin(ang), n)
                     + np.outer(np.maximum(0, np.cos(ang)) * thumbside, n))
    # past the knuckles the palm rounds off under the fingers' roots (a flat end read as a box)
    for ds, kw, kt in ((0.005, 0.97, 0.88), (0.009, 0.86, 0.66), (0.012, 0.62, 0.38)):
        c = wrist + a * (L + ds) + n * 0.002
        hw = (W / 2) * 0.96 * kw
        ht = 0.5 * T * 0.82 * kt
        rings.append(c + np.outer(hw * np.cos(ang), t) + np.outer(ht * np.sin(ang), n))
    parts.append(loft(rings))
    # fingers: index (thumb side) to little
    off = np.array([0.36, 0.12, -0.12, -0.36]) * W
    base_s = L + np.array([-0.002, 0.003, 0.0, -0.010])
    length = P["hand_len"] - L + np.array([-0.010, 0.0, -0.006, -0.022])
    spread = np.array([1.0, 0.0, -1.0, -2.0]) * P["finger_spread"]
    rad = P["finger_r"] * np.array([1.0, 1.04, 0.97, 0.85])
    for k in range(4):
        d = rot(n, spread[k]) @ a
        p0 = wrist + a * base_s[k] + t * off[k]
        pts = [p0 - d * 0.012]
        seg = length[k] * np.array([0.45, 0.30, 0.25])
        cur = p0.copy()
        dd = d.copy()
        side_ax = np.cross(n, dd)
        for i, sl in enumerate(seg):
            dd = rot(side_ax, -P["finger_curl"] * (0.6 if i == 0 else 1.0)) @ dd
            cur = cur + dd * sl
            pts.append(cur.copy())
        path = catmull(pts, 3)
        rr = np.interp(np.linspace(0, 1, len(path)), [0, 0.25, 0.55, 0.8, 1.0],
                       [rad[k] * 1.1, rad[k], rad[k] * 0.9, rad[k] * 0.84, rad[k] * 0.74])
        parts.append(tube(path, rr * 0.88, t, ra=rr))        # a little flatter front to back
        if P.get("knuckles", 0) > 0:                             # the knuckle on the back of the hand
            parts.append(ellipsoid(p0 + d * 0.002 - n * (0.5 * T * 0.62), np.stack([t, d, n]),
                                   (rad[k] * 1.05, rad[k] * 1.0, P["knuckles"]), 8, 10))
        if P.get("finger_pads", 0) > 0:                          # the pad under each finger's root
            parts.append(ellipsoid(p0 - d * 0.006 + n * (0.5 * T * 0.6), np.stack([t, d, n]),
                                   (rad[k] * 1.15, rad[k] * 1.2, P["finger_pads"]), 8, 10))
    # thumb: from the base of the palm, out toward the front and down toward the palm
    to = math.radians(P["thumb_out"])
    d = unit(a * math.cos(to) + t * math.sin(to) + n * math.tan(math.radians(P["thumb_down"])) * 0.6)
    # its root sits on the palm side of the hand (the ball of the thumb), not off the palm's edge
    p0 = wrist + a * 0.018 + t * (0.5 * W - 0.018) + n * 0.008
    pts = [p0, p0 + d * 0.045]
    cur, dd = pts[-1], d
    for sl in (0.032, 0.027):
        dd = unit(dd + n * math.tan(math.radians(P["finger_curl"] * 0.8)))
        cur = cur + dd * sl
        pts.append(cur.copy())
    path = catmull(pts, 3)
    rr = np.interp(np.linspace(0, 1, len(path)), [0, 0.35, 0.7, 1.0], [0.015, 0.0118, 0.0105, 0.0085])
    parts.append(tube(path, rr, t))
    # the web between the thumb and the index finger, and the ball of the thumb on the palm
    mid = p0 + d * 0.035
    edge = wrist + a * 0.07 + t * (0.5 * W - 0.012)
    parts.append(ellipsoid((mid + edge) / 2, np.stack([unit(edge - mid), t, n]),
                           (np.linalg.norm(edge - mid) / 2 + 0.008, 0.009, 0.008), 10, 14))
    parts.append(ellipsoid(wrist + a * 0.03 + t * (0.5 * W - 0.022) + n * 0.006, np.stack([a, t, n]),
                           (0.026, 0.014, 0.012), 10, 14))
    return parts



# ----------------------------------------------------------------------------- 1. measuring him

def scan_runs(G, z, y, x0=-0.6, x1=0.6, dx=0.002):
    """Runs of the carve along x at one height and depth: [(x start, x end), ...]."""
    xs = np.arange(x0, x1, dx)
    v = G(np.stack([xs, np.full_like(xs, y), np.full_like(xs, z)], 1)) >= 0.5
    runs, st = [], None
    for i, c in enumerate(v):
        if c and st is None:
            st = i
        if not c and st is not None:
            runs.append((xs[st], xs[i - 1]))
            st = None
    if st is not None:
        runs.append((xs[st], xs[-1]))
    return runs


def depth_centre(G, x, z, y0=-0.3, y1=0.3, dy=0.002):
    ys = np.arange(y0, y1, dy)
    v = G(np.stack([np.full_like(ys, x), ys, np.full_like(ys, z)], 1)) >= 0.5
    return float(ys[v].mean()) if v.any() else 0.05


def top_at(G, x, y, z0=1.95, z1=0.9, dz=0.002):
    zs = np.arange(z0, z1, -dz)
    v = G(np.stack([np.full_like(zs, x), np.full_like(zs, y), zs], 1)) >= 0.5
    return float(zs[np.argmax(v)]) if v.any() else 1.4


def measure(P, shape):
    """Where his legs, body and shoulders are, read from the carve."""
    G = hb.guide(shape)
    m = {}
    knee = P["calf_z"]
    yl = depth_centre(G, 0.12, knee)
    runs = [r for r in scan_runs(G, knee, yl) if r[1] - r[0] > 0.04]
    runs = sorted(runs, key=lambda r: r[1] - r[0])[-2:]
    runs = sorted(runs)
    m["leg_x"] = [0.5 * (runs[0][0] + runs[0][1]), 0.5 * (runs[1][0] + runs[1][1])]   # right, left
    m["leg_y"] = yl
    x0 = 0.5 * sum(m["leg_x"])
    m["x0"] = x0
    crotch = None
    for z in np.arange(knee, 1.0, 0.004):
        rs = [r for r in scan_runs(G, z, depth_centre(G, x0, z), x0 - 0.35, x0 + 0.35) if r[1] - r[0] > 0.02]
        if len(rs) == 1 and rs[0][0] < x0 < rs[0][1]:
            crotch = float(z)
            break
    m["crotch_z"] = crotch or 0.5
    m["chest_y"] = depth_centre(G, x0, m["crotch_z"] + 0.55)
    for side, k in ((1, "L"), (-1, "R")):
        xs = x0 + side * P["shoulder_x"]
        zt = top_at(G, xs, m["chest_y"])
        m["shoulder_" + k] = np.array([xs, m["chest_y"], zt - P["shoulder_drop"]])
    m["armpit_z"] = float(min(m["shoulder_L"][2], m["shoulder_R"][2]) - P["armpit_below"])
    return m


# ----------------------------------------------------------------------------- 2. the body

def side_cap(x0, sx, c_x):
    """A ray limit that keeps a leg's section on its own side of the middle line x = x0."""
    def cap(s, th):
        dx = np.sin(th)                                   # second axis is +x for upright parts
        gap = max(abs(c_x - x0), 0.01)
        return np.where(dx * sx < 0, gap / np.maximum(np.abs(dx), 1e-3), 9.0)
    return cap


def legs(P, shape, m):
    out = {}
    for name, k, sx in (("Leg_R", 0, -1), ("Leg_L", 1, 1)):
        c = np.array([m["leg_x"][k], m["leg_y"], 0.0])
        bottom = P["ankle_z"] if bare(P) else P["leg_bottom"]
        V, F, rings = hb.part(shape, [c + [0, 0, bottom], c + [0, 0, m["crotch_z"] + 0.07]], FRONT,
                              order=P["leg_order"], step=P["body_step"], M=P["body_ring"], pull=P["pull"],
                              most_in=P["pull_in"], cap=side_cap(m["x0"], sx, c[0]), along=P["along"])
        out[name] = (rings, np.array(hb.part.centres), hb.part.S + 0.0, bottom)
    return out


def torso(P, shape, m, neck_top):
    x0 = m["x0"]
    half = P["torso_half"]
    az = m["armpit_z"]

    nr, k = P.get("neck_r", 0.0), P.get("trap_slope", 3.5)

    def cap(s, th):
        z = m["crotch_z"] + P["torso_from"] + s
        if z < az:
            return np.full_like(th, 9.0)
        out = half / np.maximum(np.abs(np.sin(th)), 1e-3)
        if nr:
            # a bare neck: the torso's top closes onto the neck column as a shallow cone (his
            # trapezius) instead of ending in a flat lid round it
            out = np.minimum(out, nr + k * max(neck_top - z, 0.0))
        return out

    c = np.array([x0, m["chest_y"], m["crotch_z"] + P["torso_from"]])
    V, F, rings = hb.part(shape, [c, c + [0, 0, neck_top - c[2]]], FRONT, order=P["torso_order"],
                          step=P["body_step"], M=P["body_ring"], pull=P["pull"], most_in=P["pull_in"],
                          cap=cap, along=P["along"])
    return rings, np.array(hb.part.centres), c[2]


def arm(P, shape, m, side):
    """An arm from the shoulder to the wrist, and the hand's frame there."""
    k = "L" if side > 0 else "R"
    sh = m["shoulder_" + k]
    tip = np.array(shape["landmarks"]["hand_" + k])
    cap = lambda s, th: np.full_like(th, P["arm_cap"])  # noqa: E731
    hb.part(shape, [sh, tip], UP, order=5, step=0.01, M=32, pull=0.0, cap=cap, along=0)
    C = np.array(hb.part.centres)
    d = np.linalg.norm(C - tip, axis=1)
    fore = C[(d > P["hand_len"] + 0.03) & (d < P["hand_len"] + 0.22)]
    cf = fore.mean(0)
    _, _, vt = np.linalg.svd(fore - cf)
    a = vt[0] if (tip - cf) @ vt[0] > 0 else -vt[0]
    # the wrist: on the forearm's line, a hand's length from the marked finger tip (so a hand that
    # bends down at the wrist, as his do, reaches the tip it was marked at)
    q = cf - tip
    b = q @ a
    disc = b * b - (q @ q - P["hand_len"] ** 2)
    s_w = -b - math.sqrt(disc) if disc > 0 else -b - P["hand_len"]
    wrist = cf + a * s_w
    arm_dir = a
    a = unit(tip - wrist)
    sh2 = P["hand_shift"]
    V, F, rings = hb.part(shape, [sh, wrist + arm_dir * 0.012], UP, order=P["arm_order"], step=P["body_step"],
                          M=P["arm_ring"], pull=P["pull"], most_in=P["pull_in"], cap=cap, along=P["along"])
    centres = np.array(hb.part.centres)
    # the hand's axes: a along it, n out of the palm (toward his thigh, then turned a little to
    # the front), t toward the thumb (his front)
    inward = np.array([-side, 0.0, 0.0])
    n = unit(inward - a * (inward @ a))
    t = unit(np.cross(a, n))
    if t @ FRONT < 0:
        t = -t
    Rt = rot(a, P["palm_turn"] * (1 if (np.cross(n, t) @ a) > 0 else -1))
    n, t = Rt @ n, Rt @ t
    if t @ FRONT < 0:
        t = -t
    wrist = wrist + a * sh2[0] + t * sh2[1] + n * sh2[2]
    return rings, centres, (wrist, a, t, n)


def ring_normals(rings, centres):
    """Outward directions of a lofted part's points (from its centre line, across the part)."""
    d = rings - centres[:, None, :]
    T = np.gradient(centres, axis=0)
    T = unit(T)
    d = d - np.einsum("ijk,ik->ij", d, T)[:, :, None] * T[:, None, :]
    return unit(d)


def bump(rings, centres, moves):
    """Move a part's points out (+) or in (-) by `moves` metres, across the part."""
    return rings + ring_normals(rings, centres) * moves[:, :, None]


def smoothstep(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def band(z, lo, hi, soft):
    return smoothstep(z, lo - soft, lo + soft) * (1 - smoothstep(z, hi - soft, hi + soft))


# ----------------------------------------------------------------------------- 3. what he wears

def hoodie(P, rings, centres, m):
    """On the body: the ribbed hem band and the kangaroo pocket."""
    z = rings[:, :, 2]
    th = np.linspace(0, 2 * math.pi, rings.shape[1], endpoint=False)[None, :] + 0 * z
    a = (th + math.pi) % (2 * math.pi) - math.pi                # 0 = his front
    x = rings[:, :, 0] - m["x0"]
    hem = P["hoodie_hem"]
    mv = np.zeros_like(z)
    mv += P["rib"] * band(z, hem, hem + P["hem_band"], 0.004)
    mv -= P["groove"] * np.exp(-((z - hem - P["hem_band"]) / 0.003) ** 2)
    # the pocket: a raised panel on the front, wider at the bottom, open on its slanted sides
    p0, p1 = hem + P["hem_band"] + 0.01, hem + P["hem_band"] + P["pocket_h"]
    f = np.clip((z - p0) / (p1 - p0), 0, 1)
    halfw = P["pocket_w"] / 2 * (1 - 0.32 * f)
    inside = band(z, p0, p1, 0.004) * (1 - smoothstep(np.abs(x), halfw - 0.004, halfw + 0.004)) * (np.abs(a) < 1.2)
    mv += P["pocket"] * inside
    edge = np.exp(-((np.abs(x) - halfw) / 0.0025) ** 2) * band(z, p0, p1, 0.004) * (np.abs(a) < 1.2)
    mv -= 0.0015 * edge
    # the hood, lying down his back from the neck: a raised flap with a rolled rim and a fold
    # down its middle (the carve holds its bulk; this gives it its edges)
    neck_z = m["marks"]["chin_z"] - P["neck_below_chin"]
    back = np.abs(a) > math.radians(110)
    zt, zb, hw = neck_z + 0.01, neck_z - P["hood_len"], P["hood_w"] / 2
    q = np.clip((zt - z) / (zt - zb), 0, 1)                    # 0 at the neck, 1 at the hood's tip
    wq = hw * np.sqrt(np.clip(1 - q ** 2, 0, 1))              # its half width, round at the tip
    inside_h = (z < zt) * (z > zb) * (np.abs(x) < wq)
    dist = np.where(z > zb, wq - np.abs(x), 0) + 0 * z
    rim = np.exp(-((dist - 0.012) / 0.012) ** 2) * (z < zt) * (z > zb - 0.01)
    tipd = 0 * z
    mv += back * (P["hood"] * smoothstep(dist, 0.0, 0.012) * inside_h + P["hood_rim"] * (rim + tipd * 0.6))
    mv -= back * 0.0025 * np.exp(-((dist + 0.001) / 0.0025) ** 2) * (z < zt) * (z > zb - 0.01)
    mv -= back * 0.0015 * np.exp(-(x / 0.012) ** 2) * band(z, zb + 0.04, zt - 0.05, 0.03)
    # folds: the hoodie bunches above its hem band and across the small of the back
    zf = hem + P["hem_band"]
    for k, (z0, tilt, amp) in enumerate(((zf + 0.035, 0.25, 1.0), (zf + 0.075, -0.2, 0.8),
                                         (zf + 0.12, 0.3, 0.6), (zf + 0.17, -0.25, 0.5))):
        zz = z0 + tilt * x
        side = smoothstep(np.abs(x), 0.07, 0.13) * (np.abs(a) < 2.0)
        mv -= P["folds"] * amp * np.clip(side, 0, 1) * np.exp(-((z - zz) / 0.006) ** 2)
        mv += P["folds"] * 0.6 * amp * np.clip(side, 0, 1) * np.exp(-((z - zz - 0.014) / 0.008) ** 2)
    return mv


def drawstrings(P, rings, cen, m, neck_z):
    """The two cords hanging from the hood's opening down his chest."""
    out = []
    zs = cen[:, 2]
    for sx in (-1, 1):
        pts = []
        for z in np.linspace(neck_z, neck_z - P["cord_len"], 12):
            i = int(np.clip(np.searchsorted(zs, z), 0, len(zs) - 1))
            ring = rings[i]
            x = m["x0"] + sx * (P["cord_gap"] + 0.006 * (neck_z - z) / P["cord_len"])
            cand = ring[ring[:, 1] < cen[i, 1]]
            k = np.argmin(np.abs(cand[:, 0] - x))
            pts.append([x, cand[k, 1] - 0.004, z])
        path = catmull(np.array(pts), 2)
        r = np.interp(np.linspace(0, 1, len(path)), [0, 0.9, 1], [P["cord_r"], P["cord_r"], P["cord_r"] * 1.5])
        out.append(tube(path, r, [1.0, 0, 0], segs=8))
    return out


def sleeve(P, rings, centres, wrist):
    """The ribbed cuff at the end of a sleeve."""
    s = np.linalg.norm(rings - wrist, axis=2)
    mv = P["rib"] * (s < P["cuff_len"]) * smoothstep(s, 0.012, 0.02)
    mv -= P["groove"] * np.exp(-((s - P["cuff_len"]) / 0.003) ** 2)
    return mv + P["arm_grow"]


def shorts(P, rings, side, m):
    """On a leg: the shorts' hem and the cargo pocket on the outside of the thigh."""
    z = rings[:, :, 2]
    th = np.linspace(0, 2 * math.pi, rings.shape[1], endpoint=False)[None, :] + 0 * z
    a = (th + math.pi) % (2 * math.pi) - math.pi                # 0 = his front, +pi/2 = his left
    hem = P["shorts_hem"]
    mv = np.zeros_like(z)
    mv += P["hem_out"] * band(z, hem, hem + 0.028, 0.003)
    mv -= P["groove"] * np.exp(-((z - hem - 0.028) / 0.0025) ** 2)
    out_a = side * math.pi / 2                                  # the outside of the thigh
    da = np.abs((a - out_a + math.pi) % (2 * math.pi) - math.pi)
    p0, p1 = hem + P["cargo_z"], hem + P["cargo_z"] + P["cargo_h"]
    w = math.radians(P["cargo_deg"])
    box = band(z, p0, p1, 0.004) * (1 - smoothstep(da, w - 0.06, w + 0.06))
    mv += P["cargo"] * box
    flap = band(z, p1 - P["flap_h"], p1 + 0.006, 0.003) * (1 - smoothstep(da, w, w + 0.1))
    mv += 0.003 * flap
    mv -= 0.0015 * np.exp(-((z - (p1 - P["flap_h"])) / 0.002) ** 2) * (da < w + 0.05)
    # below the hem: bare leg
    return mv


# ----------------------------------------------------------------------------- 4. face and ears

def head_frame(marks, nose_x):
    nose = np.array([nose_x, marks["tip_y"], marks["tip_z"]])
    return nose, np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), FRONT.copy()


def face_relief(P, frame, V, N):
    """Carve the face into the head: eye sockets, brow, cheekbones, lips and chin, as moves along
    the skin's normals (in metres; + out)."""
    nose, u, h, f = frame
    d = V - nose
    U, H, Wd = d @ u, d @ h, d @ f
    # a soft mask (a hard one left a ridge round the face) over the front of the head
    front = (smoothstep(N @ f, 0.0, 0.35) * (1 - smoothstep(np.abs(U), 0.075, 0.10))
             * smoothstep(H, -0.15, -0.115) * (1 - smoothstep(H, 0.06, 0.09)) * (Wd > -0.09))
    g = lambda cu, ch, su, sh: np.exp(-((U - cu) / su) ** 2 - ((H - ch) / sh) ** 2)  # noqa: E731
    m = np.zeros(len(V))
    eh, eu = P["eye_h"], P["eye_u"]
    # the front views all agree on the face's outline, so the carve leaves its front flat: round it,
    # the cheeks and jaw falling back from the nose's line, more toward the chin
    lat = np.clip(np.abs(U) / 0.07, 0, 1.3) ** 2
    m -= P["face_round"] * lat * (1 - 0.5 * smoothstep(H, 0.02, 0.07))
    m -= P["jaw_round"] * lat * smoothstep(-H, 0.02, 0.07)
    # the eyes sit under the brow: the whole band of the eyes is set back a little
    m -= P["eye_band"] * np.exp(-((H - eh) / 0.016) ** 2) * (1 - smoothstep(np.abs(U), 0.05, 0.07))
    for sgn in (-1, 1):
        m -= P["socket"] * g(sgn * eu, eh, 0.018, 0.012)
        m += P["brow"] * g(sgn * (eu + 0.002), eh + 0.018, 0.026, 0.007)
        m += P["cheek"] * g(sgn * (eu + 0.016), eh - 0.034, 0.024, 0.020)          # full cheeks
        m -= 0.0018 * g(sgn * 0.024, P["mouth_h"] + 0.018, 0.006, 0.016)     # the folds beside the mouth
        m -= 0.0015 * g(sgn * (eu + 0.04), eh - 0.005, 0.01, 0.025)           # the temples
        m -= P.get("lid_fold", 0.0) * g(sgn * eu, eh + 0.011, 0.014, 0.0025)  # the fold above the upper lid
    mh, mw = P["mouth_h"], P["mouth_w"]
    lipband = np.exp(-(U / mw) ** 4)
    m += P["lips"] * lipband * np.exp(-((H - (mh + 0.008)) / 0.005) ** 2)      # upper lip
    m += P["lips"] * 1.15 * lipband * np.exp(-((H - (mh - 0.009)) / 0.0055) ** 2)  # lower lip
    m -= 0.0028 * np.exp(-(U / (mw * 0.95)) ** 4) * np.exp(-((H - mh) / 0.0018) ** 2)  # the mouth's line
    m -= 0.0025 * g(0.0, mh - 0.022, 0.020, 0.005)                             # under the lower lip
    m += P["chin"] * g(0.0, mh - 0.040, 0.022, 0.012)
    m -= 0.0015 * g(0.0, -0.018, 0.005, 0.008)                                # the groove under the nose
    return V + N * (m * front)[:, None]


def beard(P, frame, V, N):
    """A short beard as a soft layer over the jaw, the chin, under the jaw and the upper lip, the lips
    left showing (the views show its outline; the strict carve keeps little of it)."""
    nose, u, h, f = frame
    d = V - nose
    U, H, Wd = d @ u, d @ h, d @ f
    t = P["beard"]
    # down from the cheeks (a line from under the nose's wings back to the ear's foot), round the
    # jaw and under it, fading out on the neck
    top = -P["beard_from"] + 0.012 * np.clip(np.abs(U) / 0.07, 0, 1)
    cover = (1 - smoothstep(H, top - 0.012, top + 0.008)) * smoothstep(H, -0.17, -0.12)
    cover *= (1 - smoothstep(np.abs(U), 0.075, 0.095)) * (Wd > -0.11)
    # the moustache over the upper lip, and the lips themselves left bare
    mh, mw = P["mouth_h"], P["mouth_w"]
    lips = np.exp(-(U / (mw * 1.05)) ** 4) * np.exp(-((H - mh) / 0.011) ** 2)
    m = t * cover * (1 - 0.85 * lips)
    m += 0.6 * t * np.exp(-(U / (mw * 1.3)) ** 4) * np.exp(-((H - (mh + 0.017)) / 0.006) ** 2) * (Wd > -0.03)
    m *= np.clip(0.4 + 0.6 * smoothstep(N @ f, -0.6, 0.3), 0, 1)        # thinner toward the ears
    return V + N * m[:, None]


def round_face(P, frame, V, F):
    """Round the corners where the carve's flat face meets the sides of the head: relax the skin
    there (a plain average, which shrinks corners) for a few passes, the rest held still."""
    if P["face_corner"] <= 0:
        return V
    nose, u, h, f = frame
    d = V - nose
    U, H, Wd = d @ u, d @ h, d @ f
    zone = ((np.abs(U) > 0.03) & (np.abs(U) < 0.11) & (H > -0.16) & (H < P["corner_top"]) & (Wd > P["corner_back"]))
    return taubin(V, F, n=int(P["face_corner"]), lam=0.5, mu=0.0, fixed=~zone)


def face_surface(frame, V, N, U0, H0):
    """How far forward the head's surface is at a spot on the face (the furthest skin point near it)."""
    nose, u, h, f = frame
    d = V - nose
    U, H, Wd = d @ u, d @ h, d @ f
    sel = (np.abs(U - U0) < 0.004) & (np.abs(H - H0) < 0.004) & (N @ f > 0.2)
    return float(Wd[sel].max()) if sel.any() else -0.02


def nose_part(P, frame, V, N):
    """The nose: bridge, tip and the two wings, set on the face's surface."""
    nose, u, h, f = frame
    face_w = face_surface(frame, V, N, 0.024, 0.0)
    tip = nose + f * min(0.0, P["nose_out"] + face_w)          # the tip, no further out than seen
    tip = nose if P["nose_out"] + face_w > 0 else tip
    top = nose + h * P["nose_len"] * 0.9 + f * (face_surface(frame, V, N, 0.0, P["nose_len"] * 0.9) - 0.002)
    top = top - f * P.get("bridge_low", 0.0)                   # a low, soft bridge
    path = catmull([top, top * 0.45 + tip * 0.55 + f * 0.002, tip - h * 0.004 - f * 0.004], 4)
    tq = np.linspace(0, 1, len(path))
    rr = np.interp(tq, [0, 0.5, 0.85, 1.0], [0.0055, 0.007, 0.0100, 0.0085]) * P["nose_r"]
    wide = np.interp(tq, [0, 0.5, 1.0], [P.get("bridge_wide", 1.05), P.get("bridge_wide", 1.05), 1.05])
    parts = [tube(path, rr, u, ra=rr * wide)]
    wr = P.get("wing_r", (0.0072, 0.0062, 0.0075))
    for sgn in (-1, 1):
        c = (tip + u * sgn * (P["nose_w"] - 0.007) - h * 0.010 - f * 0.010
             + h * P.get("wing_up", 0.0) - f * P.get("wing_back", 0.0))
        parts.append(ellipsoid(c, np.stack([u, h, f]), tuple(wr), 10, 14))
    return parts


def eyes(P, frame, V, N):
    """Eyeballs set in the sockets, and the upper and lower lids round them."""
    nose, u, h, f = frame
    balls, lids = [], []
    for sgn in (-1, 1):
        cu, ch = sgn * P["eye_u"], P["eye_h"]
        front = face_surface(frame, V, N, cu, ch)
        rw, rh = P.get("eye_w", P["eye_r"]), P["eye_r"]               # the ball, a little wider than tall
        c = nose + u * cu + h * ch + f * (front - rh + P["eye_out"])
        balls.append(ellipsoid(c, np.stack([u, h, f]), (rw, rh, rh), 12, 16))
        # lids: arcs over the front of the eyeball, thick in the middle and thin at the corners,
        # meeting at the corners so the opening is an almond
        for up, r0 in ((1, P.get("lid_up_r", 0.0028)), (-1, P.get("lid_lo_r", 0.002))):
            span = P.get("lid_span", 1.0)
            ang = np.linspace(-span, span, 15)
            el = P.get("lid_up", 0.58) if up > 0 else P.get("lid_lo", 0.25)   # how far over the ball each lid comes
            pts = []
            for a in ang:
                e_ = el * (0.35 + 0.65 * math.cos(a / span * math.pi / 2))   # lower toward the corners
                pts.append(c + u * (rw + 0.0008) * math.sin(a) * math.cos(e_)
                           + h * up * (rh + 0.0008) * math.sin(e_)
                           + f * (rh + 0.0008) * math.cos(a) * math.cos(e_))
            rr = r0 * np.interp(ang, [-span, 0, span], [0.65, 1.0, 0.65])
            lids.append(tube(np.array(pts), rr, f, segs=8))
    return balls, lids


def ears(P, frame, shape, centre_at):
    """Each ear: a shell standing out from the side of the head, with its rim and lobe, set on the
    head's surface at the marked height."""
    nose, u, h, f = frame
    G = hb.guide(shape)
    out = []
    for name, sgn in (("ear_L", 1), ("ear_R", -1)):
        lm = np.array(shape["landmarks"][name])
        z = lm[2] + P["ear_shift"][1]
        c0 = centre_at(z)
        start = np.array([c0[0], lm[1] + P["ear_shift"][2], z])
        xs = np.arange(0.0, 0.16, 0.001)
        pts = start + np.outer(xs * sgn, [1.0, 0, 0])
        v = G(pts) >= 0.5
        surf = pts[np.argmax(~v)] if (~v).any() and v[0] else start + [sgn * 0.075, 0, 0]
        sh = P["ear_shift"]
        out_dir = u * sgn
        n = rot(h, sgn * -P["ear_out"]) @ out_dir                 # its outer face's normal (turned forward)
        upv = rot(n, sgn * 15) @ h
        upv = unit(upv - n * (upv @ n))
        bk = np.cross(upv, n) * sgn
        c = surf + out_dir * (sh[0] - P["ear_sink"]) + np.asarray(P["ear_move_" + name[-1]], float)
        hh, ww, tt = P["ear_len"] / 2, P["ear_w"] / 2, P["ear_t"] / 2
        shell = ellipsoid(c + n * tt * 0.2, np.stack([bk, upv, n]), (ww, hh, tt), 12, 18)
        th = np.linspace(-0.35 * math.pi, 1.15 * math.pi, 24)
        rim = c + np.outer(np.sin(th) * ww * 0.88, bk) + np.outer(np.cos(th) * hh * 0.88, upv) + n * tt * 0.9
        r = np.interp(np.linspace(0, 1, len(rim)), [0, 0.5, 1], [0.0032, 0.0042, 0.0032])
        lobe = ellipsoid(c - upv * hh * 0.72 + bk * ww * 0.1 + n * tt * 0.3, np.stack([bk, upv, n]),
                         (ww * 0.55, hh * 0.3, tt * 0.9), 8, 12)
        bits = [shell, tube(rim, r, n), lobe]
        if P.get("ear_ridge", 0) > 0:
            # the ridge inside the rim (antihelix), running up from the lobe parallel to the rim,
            # and the small flap in front of the ear hole (tragus)
            ta = np.array([0.88, 0.68, 0.45, 0.22, 0.02]) * math.pi
            ra = np.array([0.50, 0.52, 0.48, 0.50, 0.52])
            ridge = (c + np.outer(np.sin(ta) * ww * ra, bk) + np.outer(np.cos(ta) * hh * ra, upv)
                     + n * tt * 0.7)
            bits.append(tube(catmull(list(ridge), 3), P["ear_ridge"], n))
            bits.append(ellipsoid(c - bk * ww * 0.72 - upv * hh * 0.12 + n * tt * 0.5, np.stack([bk, upv, n]),
                                  (0.0045, 0.0065, 0.004), 8, 10))
        out.append((name, bits, (c, n, upv, bk)))
    return out


# ----------------------------------------------------------------------------- build

def build(P=P, shape=None):
    """All parts in his frame (metres): {"Torso": (V, F), "Leg_L": ..., "Head": ..., ...}."""
    import human_head as hh
    import human_shoe as hs
    shape = shape or load_shape()
    m = measure(P, shape)
    import human_bare as hbare
    naked = bare(P)
    marks = hh.head_marks(shape, brow_above_nose=P["brow_above_nose"] if naked else None)
    m["marks"] = marks
    nose_x = float(shape["landmarks"]["nose"][0])
    parts, frames = {}, {}
    # the head and cap
    V, F, hrings, centre_at = hh.head(P, shape, marks, cap=not naked)
    T = tri_faces(F)
    N = vnormals(V, T)
    V = V + N * P["head_grow"]
    frame = head_frame(marks, nose_x)
    V = round_face(P, frame, V, F)
    V = face_relief(P, frame, V, vnormals(V, T))
    if P["beard"] > 0:
        V = beard(P, frame, V, vnormals(V, T))
    if not naked:
        V = hh.cap_details(P, marks, centre_at, V, N)
    N = vnormals(V, T)
    parts["Head"] = (V, F)
    if not naked:
        parts["Brim"] = hh.brim(P, shape, marks, centre_at)
        parts["Button"] = hh.button(P, marks, centre_at)
    parts["Nose"] = join(*nose_part(P, frame, V, N))
    balls, lids = eyes(P, frame, V, N)
    parts["Eye_R"], parts["Eye_L"] = balls
    parts["Lids"] = join(*lids)
    for name, ps, ef in ears(P, frame, shape, centre_at):
        parts[name.replace("ear", "Ear")] = join(*ps)
        frames[name] = ef
    # the body and what he wears on it
    neck_z = marks["chin_z"] - P["neck_below_chin"]
    rings, cen, z0 = torso(P, shape, m, neck_z)
    if naked:
        rings = bump(rings, cen, hbare.briefs(P, rings, cen, top_only=True))
        parts["Torso"] = loft(rings)
    else:
        rings = bump(rings, cen, hoodie(P, rings, cen, m))
        parts["Torso"] = loft(rings)
        parts["Cords"] = join(*drawstrings(P, rings, cen, m, neck_z - 0.01))
    for side, k in ((1, "L"), (-1, "R")):
        rings, cen, fr = arm(P, shape, m, side)
        if not naked:
            rings = bump(rings, cen, sleeve(P, rings, cen, fr[0]))
        else:
            # bare arms: the same few millimetres the outlines ask for, with no cuff
            # tapered to nothing over the last 4 cm so the hand meets the forearm with no step
            s_w = np.linalg.norm(rings - fr[0], axis=2)
            rings = bump(rings, cen, P["arm_grow"] * smoothstep(s_w, 0.0, 0.04))
        parts["Arm_" + k] = loft(rings)
        frames["Hand_" + k] = fr
        parts["Hand_" + k] = join(*hand(P, *fr))
    leg_rings = {}
    for name, (rings, cen, S, zb) in legs(P, shape, m).items():
        side = 1 if name.endswith("L") else -1
        if naked:
            rings = bump(rings, cen, hbare.briefs(P, rings, cen))
        else:
            rings = bump(rings, cen, shorts(P, rings, side, m))
        parts[name] = loft(rings)
        leg_rings[name[-1]] = (rings, cen)
    if naked:
        for side, k in ((1, "L"), (-1, "R")):
            fp, fr = hbare.foot(P, shape, side)
            parts["Foot_" + k] = join(*fp)
            frames["shoe_" + k] = fr
        build.frames = frames
        build.measures = m
        return parts
    for side, k in ((1, "L"), (-1, "R")):
        sp, fr = hs.shoe(P, shape, side)
        # the high-top's padded collar: a roll round the ankle on the leg's own surface (the carved
        # leg there is the shoe's shaft), and a seam a little below it
        rings, cen = leg_rings[k]
        nrm = ring_normals(rings, cen)
        # the shaft: a shell standing off the ankle, thickest at the padded collar, so the sock
        # shows above a clear ledge as in the photos
        zs_all = rings[:, :, 2].mean(1)
        idx = [i for i in range(len(rings)) if P["shaft_from"] <= zs_all[i] <= P["collar_h"]]
        if len(idx) >= 3:
            shell = []
            # below the leg's first ring the shaft carries on down into the shoe, as that ring
            # below the leg's first ring the shaft flares down to the sole's outline (a little inside
            # its lip), so the heel counter and the sides meet the sole as a shoe's do
            r0, c0, z_0 = rings[idx[0]], cen[idx[0]], zs_all[idx[0]]
            st, ff, ss, LL, sc = fr
            top_r = r0 + nrm[idx[0]] * P["shaft_t"] * 0.8
            dirs = top_r - c0
            dirs[:, 2] = 0
            rad0 = np.linalg.norm(dirs, axis=1)
            dirs /= np.maximum(rad0, 1e-9)[:, None]
            tt = np.arange(0.0, 0.25, 0.001)
            bot = np.empty_like(top_r)
            for j in range(len(dirs)):
                p = c0[None, :] + np.outer(tt, dirs[j])
                u = (p - st) @ ff / LL
                v = (p - st) @ ss
                w = hs.half_width(P, np.clip(u, 0, 1)) * sc - P["sole_lip"] * 0.5
                inside = (u >= 0) & (u <= 1) & (v <= w) & (v >= -0.96 * w)
                n_in = int(np.argmin(inside)) if not inside.all() else len(tt)
                d = min(tt[max(n_in - 1, 0)], rad0[j] * P["shaft_flare"])
                bot[j] = c0 + dirs[j] * d
            bot[:, 2] = P["shaft_from"]
            zb_ = P["shaft_from"]
            for zd in np.arange(zb_, z_0 - 0.004, 0.006):
                t_ = (z_0 - zd) / max(z_0 - zb_, 1e-6)
                e_ = t_ * t_ * (3 - 2 * t_)
                ring_ = top_r * (1 - e_) + bot * e_
                ring_[:, 2] = zd
                shell.append(ring_)
            for i in idx:
                q = (zs_all[i] - P["shaft_from"]) / max(P["collar_h"] - P["shaft_from"], 1e-6)
                shell.append(rings[i] + nrm[i] * (P["shaft_t"] * (0.8 + 0.2 * q)))
            sp.append(loft(shell))
        out_c = P["shaft_t"] + 0.001
        for zc, r, out in ((P["collar_h"], 0.0045, out_c), (P["collar_h"] - 0.035, 0.0015, out_c * 0.8)):
            i = int(np.argmin(np.abs(rings[:, :, 2].mean(1) - zc)))
            ring = rings[i] + nrm[i] * out
            sp.append(tube(np.vstack([ring, ring[:1]]), r, [0, 0, 1.0], segs=10))
        # laces climbing the front of the shaft to the collar, and the tongue standing above it
        f_dir = fr[1]
        zs_r = rings[:, :, 2].mean(1)
        M_r = rings.shape[1]
        off = max(2, int(M_r * 0.055))
        for zc in np.arange(P["lace_from"], P["collar_h"] - 0.012, P["lace_step"]):
            i = int(np.argmin(np.abs(zs_r - zc)))
            j = int(np.argmax((rings[i] - cen[i]) @ f_dir))
            a_, b_ = rings[i][(j - off) % M_r], rings[i][(j + off) % M_r]
            o_ = P["shaft_t"]
            mid = rings[i][j] + nrm[i][j] * (o_ + 0.003)
            sp.append(tube(np.array([a_ + nrm[i][(j - off) % M_r] * (o_ + 0.0015), mid,
                                     b_ + nrm[i][(j + off) % M_r] * (o_ + 0.0015)]), 0.0024, [0, 0, 1.0], segs=8))
        i = int(np.argmin(np.abs(zs_r - P["collar_h"])))
        j = int(np.argmax((rings[i] - cen[i]) @ f_dir))
        top = rings[i][j] + nrm[i][j] * (P["shaft_t"] + 0.002) + np.array([0, 0, 0.006])
        sp.append(ellipsoid(top, np.stack([unit(np.cross([0, 0, 1.0], f_dir)), [0, 0, 1.0], f_dir]),
                            (0.017, 0.016, 0.0035), 10, 14))
        parts["Shoe_" + k] = join(*sp)
        frames["shoe_" + k] = fr
    build.frames = frames
    build.measures = m
    return parts


def join(*parts):
    V, F = [], []
    off = 0
    for v, f in parts:
        V.append(np.asarray(v, float))
        F += [tuple(int(i) + off for i in face) for face in f]
        off += len(v)
    return np.concatenate(V), F


def to_blender(parts, scene=None, P=P):
    """Blender objects in metres: one skin "Human" (a voxel remesh of the skin, hands, nose and
    ears, lightly smoothed, soles back on the ground) and the two eyeballs."""
    import bmesh
    import bpy
    scene = scene or bpy.context.scene
    obs = {}
    for name, (V, F) in parts.items():
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in np.asarray(V)], [], [tuple(int(i) for i in f) for f in F])
        me.validate()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        for p in me.polygons:
            p.use_smooth = True
        obs[name] = ob
    merge = [obs.pop(k) for k in list(obs) if not k.startswith("Eye")]
    me = bpy.data.meshes.new("Human")
    ob = bpy.data.objects.new("Human", me)
    scene.collection.objects.link(ob)
    bm = bmesh.new()
    for o in merge:
        bm.from_mesh(o.data)
    bm.to_mesh(me)
    bm.free()
    for o in merge:
        bpy.data.objects.remove(o)
    m = ob.modifiers.new("remesh", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = P["voxel"]
    m.adaptivity = 0.0
    if P["final_smooth"]:
        s = ob.modifiers.new("smooth", "SMOOTH")
        s.factor = 0.5
        s.iterations = P["final_smooth"]
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    old = ob.data
    ob.data = new
    new.name = "Human"
    bpy.data.meshes.remove(old)
    drop_specks(new)
    for v in new.vertices:                                   # soles flat on the ground
        if v.co[2] < 0.006:
            v.co[2] = max(0.0, v.co[2]) if v.co[2] > 0.0015 else 0.0
    for p in new.polygons:
        p.use_smooth = True
    obs["Human"] = ob
    return obs


def drop_specks(me, share=0.001):
    """Remove the few loose bits a voxel remesh leaves (a handful of points each)."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    seen, pieces = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack, piece = [v], []
        seen.add(v.index)
        while stack:
            x = stack.pop()
            piece.append(x)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index)
                    stack.append(y)
        pieces.append(piece)
    small = [v for p in pieces if len(p) < share * len(bm.verts) for v in p]
    if small:
        bmesh.ops.delete(bm, geom=small, context="VERTS")
    bm.to_mesh(me)
    bm.free()


def mesh_arrays(ob):
    import bpy
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    tri = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tri)
    M = np.array(ob.matrix_world)
    V = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    ev.to_mesh_clear()
    return V, tri.reshape(-1, 3)



def labels(P, shape, objs, frames, m):
    """Region and part per triangle of the finished objects (his frame)."""
    marks = m["marks"]
    nose = np.array([float(shape["landmarks"]["nose"][0]), marks["tip_y"], marks["tip_z"]])
    u, h, f = np.array([1.0, 0, 0]), UP, FRONT
    shoe_top = P["foot_top"] + 0.01 if bare(P) else P["collar_h"] + 0.01
    # a bare body: "hoodie" stands for the body above the briefs, "shorts" for the briefs, "shoes" for the feet
    top_hem, low_hem = (P["briefs_top"], P["briefs_hem"]) if bare(P) else (P["hoodie_hem"], P["shorts_hem"])
    Vs, Fs, reg, part = [], [], [], []
    off = 0
    for name, (V, F) in objs.items():
        c = V[F].mean(1)
        fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
        r = np.full(len(F), REGIONS.index("hoodie"))
        p = np.full(len(F), -1)
        if name.startswith("Eye"):
            r[:] = REGIONS.index("face")
            p[:] = PARTS.index("face")
        else:
            z = c[:, 2]
            d = c - nose
            U, H, Wd = d @ u, d @ h, d @ f
            r[z > marks["chin_z"] - 0.03] = REGIONS.index("head")
            face = (fn @ f > 0.15) & (Wd > -0.075) & (np.abs(U) < 0.07) & (H > marks["chin_z"] - nose[2] - 0.01) & (H < P["eye_h"] + 0.03)
            r[face] = REGIONS.index("face")
            p[face] = PARTS.index("face")
            for en in ("ear_L", "ear_R"):
                e = frames[en][0]
                near = (np.linalg.norm(c - e, axis=1) < 0.045) & (np.abs(U) > 0.05)
                r[near] = REGIONS.index("head")
                p[near] = PARTS.index(en)
            r[(z >= low_hem) & (z < top_hem)] = REGIONS.index("shorts")
            r[(z >= shoe_top) & (z < low_hem)] = REGIONS.index("legs")
            shoe = z < shoe_top
            r[shoe] = REGIONS.index("shoes")
            p[shoe & (c[:, 0] > m["x0"])] = PARTS.index("shoe_L")
            p[shoe & (c[:, 0] <= m["x0"])] = PARTS.index("shoe_R")
            for hn in ("Hand_L", "Hand_R"):
                wrist, a, t, n = frames[hn]
                s = (c - wrist) @ a
                rad = np.linalg.norm(c - wrist - np.outer(s, a), axis=1)
                arm = (rad < 0.11) & (s > -0.20) & (s < P["hand_len"] + 0.03)
                r[arm & (s <= 0)] = REGIONS.index("forearms")
                hnd = arm & (s > 0)
                r[hnd] = REGIONS.index("hands")
                p[hnd] = PARTS.index("hand_L" if hn.endswith("L") else "hand_R")
        Vs.append(V)
        Fs.append(F + off)
        reg.append(r)
        part.append(p)
        off += len(V)
    return np.concatenate(Vs), np.concatenate(Fs), np.concatenate(reg), np.concatenate(part)
