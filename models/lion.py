"""A gray lion standing square, modelled from 15 turntable photos of a bronze statue.

Geometry only, no materials, and no pedestal. The photos are screenshots of one scan:
"Lew, August Gaul - Poznan, Stare Zoo" by Enlil Scan, CC BY 4.0, via Sketchfab (see
examples/lion/REFERENCE.md). It is August Gaul's bronze lion on a stone block at the Old Zoo
in Poznan; the block and the bronze ground plate it stands on are cut away here.

How it is made
- The 360 eye (openblendeye/turnaround.py) solved a camera for 14 of the 15 photos and carved
  the shape they agree on. models/fit_lion.py reads the torso's cross-sections off that carved
  shape (above the belly line, so the legs are left out) into examples/lion/shape.json, with the
  top of the ground plate the paws stand on. The carved shape is only a guide: it is fat wherever
  no photo looks and between the legs, so every part is built on its own and checked against the
  photo outlines (models/check_lion.py).
- Everything is built in the lion's own frame, in the eye's units: origin at the middle of the
  stone block's top, x = the lion's left, y = back, z = up. At the end it is scaled so that nose
  tip to the root of the tail, along the spine, is a big adult male lion's head and body length
  (1.95 m; the source gives no size), and turned to Blender's Z up.

Parts
- Body: the torso, neck, mane mass and the back of the head are the carved shape's own skin
  above the belly line (examples/lion/body_skin.npz), smoothed and pulled in along its normals
  where the photos say (separately at the neck end and the rump end, top, sides and belly). The
  face is built on it: a broad skull, brow, nose bridge, two whisker pads, nose, chin and two
  ears, turned a little to the lion's right as in the photos, with the skin pulled back over the
  face so the built face shows. The mane is carved locks: short tapered tubes along the skin
  wherever the mane reaches, kept off the face. Body, head and the four legs are joined into one
  skin by a voxel remesh and the soles laid flat on the plate.
- Eyes: two small balls set under the brow, separate objects grown into the head.
- Legs (four): each a tube through its joints with an oval section, wider front to back: the
  front legs from the shoulder through the elbow and wrist, the hind legs from the haunch through
  the knee and the hock. Each ends in a paw: a rounded pad whose sole follows the plate, and four
  toes along its front.
- Tail: hangs from the rump behind the hind legs and ends in a tuft that curls back.
"""

import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHAPE = os.path.join(ROOT, "examples", "lion", "shape.json")
LENGTH_M = 1.95          # nose tip to tail root: a big adult male lion (typically 1.84 to 2.08 m)

NANG = 32

P = dict(
    # torso: shrink of the carved sections (belly, side, back), neck and rump end caps
    # (only for the spine line along which the length is measured)
    k_belly=1.0, k_side=1.0, k_back=1.0, k_belly2=1.0, k_side2=1.0, k_back2=1.0, neck_ext=0.020, rump_ext=0.030,
    # head: skull centre, turn (+ to its left), tip down; skull radii (forward, back, side, up, down)
    head_c=(-0.012, -0.290, 0.306), head_yaw=-8.0, head_pitch=6.0,
    skull_f=0.040, skull_b=0.040, skull_w=0.040, skull_t=0.036, skull_d=0.034,
    # muzzle (offset forward and down from the skull centre, radii) and chin
    muz_f=0.034, muz_d=0.018, muz_len=0.028, muz_w=0.026, muz_h=0.024,
    chin_f=0.026, chin_d=0.042, chin_w=0.020, chin_h=0.013,
    nose_w=0.013, brow_h=0.011, ear_r=0.012,
    # the carved skin pulled in along its normals (eye units; + pulls in): on top, at the sides and
    # underneath, at the neck end and at the rump end, eased in between
    pull_top=0.006, pull_side=0.006, pull_bot=0.004, pull_top2=0.006, pull_side2=0.006, pull_bot2=0.004,
    # mane: where it ends going back (y), carved locks on it
    mane_end=-0.135, lock_r=0.0048, lock_len=0.022,
    # the carved skin is blunt over the face (no photo can carve in the eyes or under the brow):
    # there it is pulled back by face_pull, and the face is built (skull, brow, nose bridge, whisker
    # pads, nose, chin, eyes)
    face_pull=0.020,
    eye_r=0.0072,
    # front legs: centre line x, half spacing, paw y; elbow (y, z); wrist (y, z); thickness
    fore_x0=-0.006, fore_dx=0.024, fore_y=-0.140, elbow=(-0.108, 0.165), wrist=(-0.128, 0.088), fore_r=0.022,
    # where the front leg starts inside the shoulder (height), and the hind leg inside the haunch (y, z)
    fore_top=0.250, hind_top=(0.125, 0.235),
    # hind legs: centre line x, half spacing, paw y; knee (y, z); hock (y, z); thickness, haunch
    hind_x0=-0.002, hind_dx=0.026, hind_y=0.152, knee=(0.090, 0.150), hock=(0.188, 0.092), hind_r=0.020,
    haunch=0.050,
    # paws: half length, half width, height
    paw_len=0.024, paw_w=0.018, paw_h=0.016,
    # tail: x, root (y, z), the hanging line (y at 3 heights), tuft (y, z), thickness
    tail_x=-0.006, tail_root=(0.182, 0.240), tail_hang=(0.212, 0.222, 0.226), tuft=(0.246, 0.050),
    tail_r=0.0085, tuft_r=0.012,
    # round=1: the torso is a smooth loft through the carved sections, their outlines kept to the
    # first round_h rounds (2 = an oval), and the carved skin is only the head and mane (for views
    # that see the torso from a few sides only, which carve it as a box of flat cuts)
    round=0.0, round_h=2, round_from=-0.17, mane_fade=0.45,
)


# ----------------------------------------------------------------------------- small mesh tools

def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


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


def blob(c, axes, radii, nu=14, nv=20, clamp=None):
    """An egg: centre c, axes rows (a, b, c), radii per axis as (+a, -a, b, +c, -c) or (a, b, c).
    clamp(points) may move points afterwards (a paw's sole onto the plate)."""
    c = np.asarray(c, float)
    A = np.asarray(axes, float)
    if len(radii) == 3:
        radii = (radii[0], radii[0], radii[1], radii[2], radii[2])

    ap, an, b, cp, cn = radii
    rings = []
    for i in range(1, nu):
        lat = -math.pi / 2 + math.pi * i / nu
        ring = []
        for j in range(nv):
            lon = 2 * math.pi * j / nv
            d = (math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat))
            ring.append(c + (d[0] * (ap if d[0] > 0 else an)) * A[0] + d[1] * b * A[1]
                        + (d[2] * (cp if d[2] > 0 else cn)) * A[2])
        rings.append(ring)
    V, F = loft(rings)
    if clamp is not None:
        V = clamp(V)
    return V, F


def otube(path, ra, rb, side, segs=16):
    """A capped tube along a path with an oval section: ra along `side` (made square to the
    path), rb across it."""
    p = np.asarray(path, float)
    n = len(p)
    ra = np.broadcast_to(np.asarray(ra, float), (n,))
    rb = np.broadcast_to(np.asarray(rb, float), (n,))
    T = np.gradient(p, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    a = np.linspace(0, 2 * math.pi, segs, endpoint=False)
    rings = []
    for i in range(n):
        s = unit(np.asarray(side, float) - T[i] * (np.asarray(side, float) @ T[i]))
        b = np.cross(T[i], s)
        rings.append(p[i] + np.outer(ra[i] * np.cos(a), s) + np.outer(rb[i] * np.sin(a), b))
    return loft(rings)


# ----------------------------------------------------------------------------- the ground plate

def plate_z(shape, y):
    pl = np.array(shape["plate"])
    return np.interp(y, pl[:, 0], pl[:, 1])


# ----------------------------------------------------------------------------- torso

def body_rings(P, shape, sub=3, nang=NANG, start=None):
    """Rings of the torso loft, each (nang, 3), plus the spine frames, neck end first (from the
    first section at or behind y = start, when given)."""
    secs = [s for s in shape["body"] if start is None or s["p"][1] >= start]
    pts = np.array([s["p"] for s in secs])
    R = np.array([s["r"] for s in secs])
    if P.get("round"):
        pts[:, 0] = np.median(pts[:, 0])            # a straight spine seen from above: no kinks
        Fq = np.fft.rfft(R, axis=1)
        Fq[:, int(P["round_h"]) + 1:] = 0
        R = np.fft.irfft(Fq, n=R.shape[1], axis=1)
    th = np.arange(NANG) * 2 * math.pi / NANG
    c = np.cos(th)
    w = np.linspace(0, 1, len(R))[:, None]           # 0 at the neck, 1 at the rump

    def ease(a, b):
        return P[a] * (1 - w) + P[b] * w
    ks, kb, kk = ease("k_side", "k_side2"), ease("k_belly", "k_belly2"), ease("k_back", "k_back2")
    R = R * (ks + (kb - ks) * np.clip(c, 0, 1) ** 2 + (kk - ks) * np.clip(-c, 0, 1) ** 2)
    t0 = unit(pts[0] - pts[1])
    t1 = unit(pts[-1] - pts[-2])
    ne, re = P["neck_ext"], P["rump_ext"]
    ext0 = [(pts[0] + t0 * ne * f, R[0] * s) for f, s in ((0.5, 0.92), (1.0, 0.6))]
    ext1 = [(pts[-1] + t1 * re * f, R[-1] * s) for f, s in ((0.45, 0.9), (0.8, 0.62), (1.0, 0.25))]
    allp = [e[0] for e in reversed(ext0)] + list(pts) + [e[0] for e in ext1]
    allR = [e[1] for e in reversed(ext0)] + list(R) + [e[1] for e in ext1]
    allp = catmull(allp, sub)
    allR = catmull(allR, sub)
    X = np.array([1.0, 0, 0])
    rings, frames = [], []
    T = np.gradient(allp, axis=0)
    for i, p in enumerate(allp):
        t = unit(T[i])
        n = unit(np.cross(t, X))
        if n[2] > 0:
            n = -n
        u = unit(np.cross(n, t)) if np.cross(n, t)[0] > 0 else -unit(np.cross(n, t))
        tho = np.arange(nang) * 2 * math.pi / nang
        r = np.interp(tho, np.append(th, 2 * math.pi), np.append(allR[i], allR[i][0]))
        rings.append(p + r[:, None] * (np.outer(np.sin(tho), u) + np.outer(np.cos(tho), n)))
        frames.append((p, t, n, u, allR[i]))
    return np.array(rings), frames


# ----------------------------------------------------------------------------- the carved skin

SKIN = os.path.join(ROOT, "examples", "lion", "body_skin.npz")
_skin_cache = {}


def use(example):
    """Build from another example's shape (examples/<example>/shape.json and body_skin.npz), for
    example "lion_gen" (the lion from a generated turnaround sheet). The default is "lion"."""
    global SHAPE, SKIN
    SHAPE = os.path.join(ROOT, "examples", example, "shape.json")
    SKIN = os.path.join(ROOT, "examples", example, "body_skin.npz")


def load_skin(path=None):
    path = path or SKIN
    if path not in _skin_cache:
        d = np.load(path)
        F = [tuple(dict.fromkeys(int(i) for i in f)) for f in d["F"]]
        F = [f for f in F if len(f) >= 3]
        _skin_cache[path] = (taubin(d["V"].astype(float), F), F)
    return _skin_cache[path]


def taubin(V, F, n=30, lam=0.5, mu=-0.53):
    """Smooth away the flat cuts the carving leaves, without shrinking the shape (Taubin)."""
    nb = [set() for _ in range(len(V))]
    for f in F:
        for a, b in zip(f, f[1:] + f[:1]):
            nb[a].add(b)
            nb[b].add(a)
    ii = np.repeat(np.arange(len(V)), [len(x) for x in nb])
    jj = np.fromiter((j for x in nb for j in x), int)
    deg = np.bincount(ii, minlength=len(V)).astype(float)[:, None]
    V = V.copy()
    for _ in range(n):
        for k in (lam, mu):
            avg = np.zeros_like(V)
            np.add.at(avg, ii, V[jj])
            V = V + k * (avg / np.maximum(deg, 1) - V)
    return V


def normals(V, F):
    """Area-weighted vertex normals of a closed mesh."""
    N = np.zeros_like(V)
    for k in (3, 4):
        fs = np.array([f for f in F if len(f) == k])
        if not len(fs):
            continue
        for j in range(1, k - 1):
            a, b, c = V[fs[:, 0]], V[fs[:, j]], V[fs[:, j + 1]]
            n = np.cross(b - a, c - a)
            for col in (0, j, j + 1):
                np.add.at(N, fs[:, col], n)
    return N / np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]


def face_weight(P, V, grow=1.0):
    """0 to 1: how much a skin point belongs to the face (in front of the skull's middle, within
    its width and height), eased at the edges."""
    c = np.array(P["head_c"])
    f, l, u = head_frame(P)
    q = V - c

    def ramp(x, a, b):
        return np.clip((x - a) / (b - a), 0, 1)
    g = grow
    wf = ramp(q @ f, -P["skull_b"] * 0.35 * g, P["skull_f"] * 0.1)
    wl = 1 - ramp(np.abs(q @ l), P["skull_w"] * 0.95 * g, P["skull_w"] * 1.45 * g)
    wu = ramp(q @ u, -P["chin_d"] - 0.025 * g, -P["chin_d"] + 0.005) * (1 - ramp(q @ u, P["skull_t"] * 0.8, P["skull_t"] * 1.4 * g))
    return wf * wl * wu


def body_skin(P, skin=None, shape=None):
    """The torso, neck, mane and head mass: the carved skin, pulled in along its normals (more or
    less on top, at the sides and underneath, eased from the neck end to the rump end)."""
    V, F = skin or load_skin()
    N = normals(V, F)
    w = np.clip((V[:, 1] + 0.25) / 0.42, 0, 1)

    def ease(a, b):
        return P[a] * (1 - w) + P[b] * w
    up, dn = np.clip(N[:, 2], 0, 1) ** 2, np.clip(-N[:, 2], 0, 1) ** 2
    side = ease("pull_side", "pull_side2")
    d = side + (ease("pull_top", "pull_top2") - side) * up + (ease("pull_bot", "pull_bot2") - side) * dn
    d = d + P["face_pull"] * face_weight(P, V)
    V = V - N * d[:, None]
    if P.get("round") and shape is not None:
        # the skin is cut off behind the mane: shrink its back edge toward the spine, in under the
        # torso's loft (toward the spine, not along the normals, so thin edges don't fold)
        sp = np.array([s["p"] for s in shape["body"]])
        ye = V[:, 1].max()
        f = 1 - P["mane_fade"] * np.clip((V[:, 1] - (ye - 0.07)) / 0.07, 0, 1) ** 2
        ax = np.stack([np.full(len(V), np.median(sp[:, 0])), V[:, 1], np.interp(V[:, 1], sp[:, 1], sp[:, 2])], 1)
        V = ax + (V - ax) * np.stack([f, np.ones_like(f), f], 1)
    return V, F, N


# ----------------------------------------------------------------------------- head

def head_frame(P):
    """Forward, left, up of the head: forward is -y turned by head_yaw (+ to its left) and tipped
    down by head_pitch."""
    F0, L0, U0 = np.array([0, -1.0, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0])
    M = rot(U0, P["head_yaw"]) @ rot(L0, P["head_pitch"])
    return M @ F0, M @ L0, M @ U0


def head_parts(P, fine=True):
    c = np.array(P["head_c"])
    f, l, u = head_frame(P)
    nu, nv = (16, 24) if fine else (10, 14)
    A = (f, l, u)
    out = [blob(c, A, (P["skull_f"], P["skull_b"], P["skull_w"], P["skull_t"], P["skull_d"]), nu, nv)]
    mz = c + f * P["muz_f"] - u * P["muz_d"]
    # the muzzle: two whisker pads side by side, and the long nose bridge from the brow down to the nose
    for sd in (1, -1):
        out.append(blob(mz + l * sd * P["muz_w"] * 0.42, A, (P["muz_len"], P["muz_len"] * 0.8, P["muz_w"] * 0.62,
                                                             P["muz_h"], P["muz_h"] * 0.9), nu, nv))
    nb = c + f * (P["skull_f"] * 0.55 + P["muz_f"] * 0.35) + u * (P["skull_t"] * 0.15)
    out.append(blob(nb, A, (P["muz_len"] * 1.25, P["muz_len"] * 0.9, P["muz_w"] * 0.55, P["muz_h"] * 0.75, P["muz_h"] * 0.6),
                    nu, nv))
    # nose pad on the front top of the muzzle
    nz = mz + f * (P["muz_len"] * 0.86) + u * (P["muz_h"] * 0.32)
    out.append(blob(nz, A, (P["nose_w"] * 0.6, P["nose_w"] * 0.6, P["nose_w"], P["nose_w"] * 0.55, P["nose_w"] * 0.6), 8, 12))
    # chin and lower jaw
    out.append(blob(c + f * P["chin_f"] - u * P["chin_d"], A, (P["chin_w"] * 1.2, P["chin_w"], P["chin_w"], P["chin_h"], P["chin_h"]), nu // 2 + 2, nv // 2 + 2))
    # brow ridge across the top of the face
    out.append(blob(c + f * (P["skull_f"] * 0.62) + u * (P["skull_t"] * 0.42), A,
                    (P["brow_h"] * 1.1, P["brow_h"], P["skull_w"] * 0.82, P["brow_h"], P["brow_h"]), 8, 14))
    # ears: low rounded shells at the top back of the skull, half in the mane
    for s in (1, -1):
        e = c - f * (P["skull_b"] * 0.25) + u * (P["skull_t"] * 0.86) + l * s * (P["skull_w"] * 0.72)
        out.append(blob(e, (f, l, u), (P["ear_r"] * 0.55, P["ear_r"] * 0.45, P["ear_r"] * 0.9, P["ear_r"], P["ear_r"] * 0.6), 8, 12))
    return join(*out)


def mane_parts(P, skin_vn, fine=True):
    """Carved locks over the mane: the skin from behind the face back to mane_end, strands
    flowing back and down, laid on the pulled-in skin."""
    V, N = skin_vn
    c = np.array(P["head_c"])
    f, l, u = head_frame(P)
    pick = (V[:, 1] < P["mane_end"]) & (face_weight(P, V, grow=1.3) == 0)     # none on or at the edge of the face
    if P.get("round"):
        pick &= V[:, 1] < V[:, 1].max() - 0.075        # none on the skin's back edge, drawn in under the torso
    idx = np.flatnonzero(pick)
    rng = np.random.default_rng(7)
    idx = idx[rng.permutation(len(idx))]
    gap = P["lock_len"] * (0.55 if fine else 0.9)
    chosen = []
    for i in idx:
        if all(np.linalg.norm(V[i] - V[j]) > gap for j in chosen[-400:]):
            chosen.append(i)
    out = []
    L, r0 = P["lock_len"], P["lock_r"]
    ts = np.linspace(0, 1, 6 if fine else 4)
    for k, i in enumerate(chosen):
        p, nr = V[i], N[i]
        g = np.array([0, 1.0, -0.6])
        g = unit(g - nr * (g @ nr) + 1e-6)
        g = unit(g + np.cross(nr, g) * 0.25 * math.sin(k * 2.39))
        drop = (L * ts) ** 2 / (2 * 0.06)
        path = [p - nr * r0 * 0.5 + g * L * t + nr * (r0 * 0.35 + 0.002 * math.sin(math.pi * t) - dr) for t, dr in zip(ts, drop)]
        rad = r0 * (1 - 0.8 * ts)
        out.append(otube(path, rad, rad * 0.8, nr, segs=7 if fine else 5))
    return join(*out)


def eyes(P):
    c = np.array(P["head_c"])
    f, l, u = head_frame(P)
    out = {}
    for name, s in (("Eye_L", 1), ("Eye_R", -1)):
        e = c + f * (P["skull_f"] * 0.86) + u * (P["skull_t"] * 0.18) + l * s * (P["skull_w"] * 0.5)
        out[name] = blob(e, (f, l, u), (P["eye_r"], P["eye_r"] * 0.9, P["eye_r"] * 0.75), 8, 12)
    return out


def nose_tip(P):
    c = np.array(P["head_c"])
    f, l, u = head_frame(P)
    mz = c + f * P["muz_f"] - u * P["muz_d"]
    nz = mz + f * (P["muz_len"] * 0.86) + u * (P["muz_h"] * 0.32)
    return nz + f * P["nose_w"] * 0.6


# ----------------------------------------------------------------------------- legs and paws

def paw(P, shape, x, y, x0, fine=True):
    """A paw at (x, y): a pad whose sole lies on the plate, and four toes along its front. It
    stays on its own side of the pair's middle line x0."""
    g = float(plate_z(shape, y))
    L, H = P["paw_len"], P["paw_h"]
    W = min(P["paw_w"], (abs(x - x0) - 0.003) / 1.08)
    F, Lx, U = np.array([0, -1.0, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0])

    def sole(V):
        V = np.array(V)
        V[:, 2] = np.maximum(V[:, 2], plate_z(shape, V[:, 1]))
        return V

    nu, nv = (12, 18) if fine else (8, 12)
    c = np.array([x, y, g + H * 0.45])
    parts = [blob(c, (F, Lx, U), (L, L * 0.9, W, H * 0.62, H * 0.6), nu, nv, clamp=sole)]
    tr = W * 0.34
    for k in range(4):
        dx = (-1.5 + k) * W * 0.5
        front = L * (0.78 - 0.1 * abs(-1.5 + k))
        tc = np.array([x + dx, y - front, g + tr * 0.85])
        parts.append(blob(tc, (F, Lx, U), (tr * 1.25, tr, tr * 0.95, tr * 0.85, tr), 8, 10, clamp=sole))
    return join(*parts), g


def _no_cross(path, rb, x0, gap=0.003):
    """Keep a leg's side radius inside its own half: the pair stands close together, and left
    and right must not run into each other."""
    return np.minimum(rb, np.maximum(np.abs(path[:, 0] - x0) - gap, 0.004))


def fore_path(P, shape, s, fine=True):
    """Front leg (side s = +1 left, -1 right): path, radius front to back, radius side to side."""
    x = P["fore_x0"] + s * P["fore_dx"]
    xs = P["fore_x0"] + s * (P["fore_dx"] + 0.014)
    g = float(plate_z(shape, P["fore_y"]))
    ey, ez = P["elbow"]
    wy, wz = P["wrist"]
    r = P["fore_r"]
    # starts high inside the shoulder, rounded off, so no end shows through the skin
    x0 = P["fore_x0"]
    ft = P["fore_top"]
    pts = [(xs * 0.6 + x0 * 0.4, ey + 0.045, ft + 0.032), (xs, ey + 0.035, ft), (xs * 0.6 + x * 0.4, ey + 0.004, ez + 0.035),
           (x, ey - 0.006, ez), (x, (ey + wy) / 2 - 0.006, (ez + wz) / 2), (x, wy, wz),
           (x, P["fore_y"] + 0.004, g + P["paw_h"] * 0.7)]
    ra = [r * 0.9, r * 1.9, r * 1.55, r * 1.25, r * 1.0, r * 0.78, r * 0.82]       # front to back
    rb = [r * 0.7, r * 1.5, r * 1.2, r * 0.95, r * 0.82, r * 0.68, r * 0.72]       # side to side
    path = catmull(pts, 4 if fine else 2)
    q = np.linspace(0, 1, len(path))
    t = np.linspace(0, 1, len(pts))
    return path, np.interp(q, t, ra), _no_cross(path, np.interp(q, t, rb), P["fore_x0"])


def hind_path(P, shape, s, fine=True):
    """Hind leg (side s): path from the haunch through knee and hock to the paw, and its radii."""
    x = P["hind_x0"] + s * P["hind_dx"]
    xs = P["hind_x0"] + s * (P["hind_dx"] + 0.016)
    g = float(plate_z(shape, P["hind_y"]))
    ky, kz = P["knee"]
    hy, hz = P["hock"]
    r = P["hind_r"]
    x0 = P["hind_x0"]
    ty, tz = P["hind_top"]
    pts = [(xs * 0.6 + x0 * 0.4, ty - 0.013, tz + 0.027), (xs, ty, tz), (xs * 0.5 + x * 0.5, (ty + ky) / 2 + 0.01, (tz + kz) / 2 + 0.005), (x, ky, kz),
           (x, (ky + hy) / 2 + 0.008, (kz + hz) / 2 + 0.004), (x, hy, hz),
           (x, (hy + P["hind_y"]) / 2 + 0.004, (hz + g) / 2 + 0.006), (x, P["hind_y"] + 0.006, g + P["paw_h"] * 0.7)]
    ra = [P["haunch"] * 0.5, P["haunch"] * 1.05, P["haunch"] * 0.9, r * 1.35, r * 1.15, r * 0.78, r * 0.68, r * 0.74]
    rb = [P["haunch"] * 0.35, P["haunch"] * 0.62, P["haunch"] * 0.55, r * 0.95, r * 0.78, r * 0.62, r * 0.62, r * 0.7]
    path = catmull(pts, 4 if fine else 2)
    q = np.linspace(0, 1, len(path))
    t = np.linspace(0, 1, len(pts))
    rb = _no_cross(path, np.interp(q, t, rb), P["hind_x0"])
    # the tail's root runs down between the haunches: leave it room
    hi = path[:, 2] > P["tail_root"][1] - 0.06
    room = np.maximum(np.abs(path[:, 0] - P["tail_x"] * 0.45) - P["tail_r"] * 1.25 - 0.003, 0.004)
    rb[hi] = np.minimum(rb[hi], room[hi])
    return path, np.interp(q, t, ra), rb


def fore_leg(P, shape, s, fine=True):
    path, ra, rb = fore_path(P, shape, s, fine)
    pw, _ = paw(P, shape, path[-1][0], P["fore_y"], P["fore_x0"], fine)
    return join(otube(path, ra, rb, (0, 1, 0), segs=18 if fine else 10), pw)


def hind_leg(P, shape, s, fine=True):
    path, ra, rb = hind_path(P, shape, s, fine)
    pw, _ = paw(P, shape, path[-1][0], P["hind_y"], P["hind_x0"], fine)
    return join(otube(path, ra, rb, (0, 1, 0), segs=18 if fine else 10), pw)


# ----------------------------------------------------------------------------- tail

def tail_path(P, shape=None):
    """The tail's line: from the rump down behind the hind legs to the tuft. With the shape, the
    hanging part is kept behind the hind legs and paws (it may lie close, never in them)."""
    x = P["tail_x"]
    ry, rz = P["tail_root"]
    h0, h1, h2 = P["tail_hang"]
    ty, tz = P["tuft"]
    pts = [(x * 0.3, ry - 0.012, rz + 0.006), (x * 0.6, ry + 0.012, rz - 0.012), (x, h0, rz - 0.06),
           (x, h1, 0.5 * (rz - 0.06) + 0.5 * (tz + 0.03)), (x, h2, tz + 0.03), (x, ty - 0.006, tz + 0.004)]
    path = catmull(pts, 5)
    if shape is None:
        return path
    n = len(path)
    rt = P["tail_r"] * np.linspace(1.15, 0.72, n)
    need = np.full(n, -np.inf)
    for s in (1, -1):
        lp, ra, rb = hind_path(P, shape, s)
        for i in range(n):
            if path[i, 2] > rz - 0.02:
                continue
            near = (np.abs(lp[:, 2] - path[i, 2]) < 0.012) & (np.abs(lp[:, 0] - path[i, 0]) < rb + rt[i] + 0.004)
            if near.any():
                need[i] = max(need[i], float((lp[near, 1] + ra[near]).max()) + rt[i] + 0.004)
        # the paw's heel, and the tuft beside it
        g = float(plate_z(shape, P["hind_y"]))
        heel = P["hind_y"] + P["paw_len"] * 0.95
        for i in range(n):
            if path[i, 2] < g + P["paw_h"] + P["tuft_r"] * 2 and abs(path[i, 0] - lp[-1, 0]) < P["paw_w"] + P["tuft_r"] + 0.004:
                need[i] = max(need[i], heel + P["tuft_r"] * 0.9 + 0.004)
    # push back where needed, eased in from above so the line stays smooth
    push = np.maximum(need - path[:, 1], 0)
    for _ in range(3):
        push = np.maximum(push, 0.5 * np.maximum(np.roll(push, 1), np.roll(push, -1)) * np.r_[0, np.ones(n - 2), 0])
    path[:, 1] += push
    return path


def tail(P, shape, fine=True):
    path = tail_path(P, shape)
    n = len(path)
    r = P["tail_r"] * np.linspace(1.15, 0.72, n)
    t = otube(path, r, r, (1, 0, 0), segs=12 if fine else 8)
    ty, tz = P["tuft"]
    end = path[-1]
    d = unit(np.array([0.0, 1.0, -0.4]))
    tc = end + d * P["tuft_r"] * 0.7
    side = np.array([1.0, 0, 0])

    def above(V):
        V = np.array(V)
        V[:, 2] = np.maximum(V[:, 2], plate_z(shape, V[:, 1]) + 0.001)
        return V
    tu = blob(tc, (d, side, np.cross(d, side)), (P["tuft_r"] * 1.6, P["tuft_r"], P["tuft_r"] * 0.85, P["tuft_r"] * 0.9,
                                                  P["tuft_r"] * 0.9), 10, 14 if fine else 10, clamp=above)
    return join(t, tu)


# ----------------------------------------------------------------------------- the whole lion

def load_shape(path=None):
    return json.load(open(path or SHAPE))


def build(P=P, shape=None, fine=True):
    """All parts as {name: (verts (n, 3), faces)} in the lion frame, eye units, and the torso's
    spine frames."""
    shape = shape or load_shape()
    _, frames = body_rings(P, shape)
    V, F, N = body_skin(P, shape=shape)
    parts = {"Body": (V, F), "Head": join(head_parts(P, fine), mane_parts(P, (V, N), fine))}
    if P.get("round"):
        # the carved skin is only the head and mane here; the torso is the smooth loft
        rings, _ = body_rings(P, shape, sub=3 if fine else 2, start=P["round_from"])
        parts["Body"] = join((V, F), loft(rings))
    parts.update(eyes(P))
    parts["Leg_FL"] = fore_leg(P, shape, 1, fine)
    parts["Leg_FR"] = fore_leg(P, shape, -1, fine)
    parts["Leg_HL"] = hind_leg(P, shape, 1, fine)
    parts["Leg_HR"] = hind_leg(P, shape, -1, fine)
    parts["Tail"] = tail(P, shape, fine)
    return parts, frames


def spine_length(P, frames):
    """Nose tip to the root of the tail along the spine, eye units."""
    body = np.array([f[0] for f in frames])
    root = tail_path(P)[0]
    keep = body[(body[:, 1] > P["head_c"][1]) & (body[:, 1] < root[1])]
    path = [nose_tip(P), np.array(P["head_c"])] + list(keep) + [root]
    return float(sum(np.linalg.norm(np.diff(np.array(path), axis=0), axis=1))), path


# ----------------------------------------------------------------------------- into Blender

GROWN = [("Eye_L", "Lion"), ("Eye_R", "Lion"), ("Tail", "Lion")]
LEGS = ("Leg_FL", "Leg_FR", "Leg_HL", "Leg_HR")


def to_blender(parts, scale, shape=None, scene=None, remesh=True):
    """Make Blender objects in metres, Z up: lion x -> X, y -> Y (back), z -> Z. Torso, head,
    mane and the four legs become one smooth skin ('Lion') by a voxel remesh, as a cast bronze is
    one piece, and the soles are then laid back onto the plate (the smoothing lifts them a
    little). The tail and the eyes stay objects of their own."""
    import bmesh
    import bpy
    scene = scene or bpy.context.scene
    obs = {}
    for name, (V, F) in parts.items():
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in np.asarray(V) * scale], [], [tuple(f) for f in F])
        me.validate()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        obs[name] = ob
        for p in me.polygons:
            p.use_smooth = True
    if remesh:
        obs["Lion"] = _merge_remesh(scene, [obs.pop(k) for k in ("Head", "Body") + LEGS], "Lion", voxel=0.005,
                                    smooth=12, decimate=0.4)
        if shape is not None:
            lay_soles(obs["Lion"], shape, scale)
    return obs


def lay_soles(ob, shape, scale, reach=0.012):
    """Put every skin point that the smoothing left just above the plate (within `reach` metres,
    low down) back onto the plate."""
    me = ob.data
    for v in me.vertices:
        g = float(plate_z(shape, v.co[1] / scale)) * scale
        if v.co[2] - g < reach and v.co[2] < g + 0.05:
            v.co[2] = g
    me.update()


def _merge_remesh(scene, objs, name, voxel, smooth, factor=0.5, decimate=None):
    """Join objects into one; with voxel, remesh them into one closed skin, smooth and thin it."""
    import bmesh
    import bpy
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    bm = bmesh.new()
    for o in objs:
        bm.from_mesh(o.data)
    bm.to_mesh(me)
    bm.free()
    for o in objs:
        bpy.data.objects.remove(o)
    m = ob.modifiers.new("remesh", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = voxel
    m.adaptivity = 0.0
    m.use_smooth_shade = True
    if smooth:
        s = ob.modifiers.new("smooth", "SMOOTH")
        s.factor = factor
        s.iterations = smooth
    if decimate:
        d = ob.modifiers.new("thin", "DECIMATE")
        d.ratio = decimate
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    old = ob.data
    ob.data = new
    new.name = name
    bpy.data.meshes.remove(old)
    for p in new.polygons:
        p.use_smooth = True
    return ob
