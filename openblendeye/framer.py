"""Auto framer: aims a shot's camera so the dragons the shot is about stay in frame (build log step 47).

Given each frame's points of the dragons a shot needs (bone heads and tails are enough), it keeps
the camera where it is (or pulls it back along its view when the lens would have to go too wide),
turns it so the dragons sit where the shot wants them, and picks the lens so they fill the share of
the frame the shot asks for. Then it smooths aim, lens and position over time, so the camera moves
like an operator following the action, not a snap per frame.

Composition is given per shot: `fill` (how much of the frame height, or width if that is tighter,
the dragons' box takes), `centre` (where the box's middle sits, 0..1 from the left and from the top)
and lens limits. A shot can also follow a different set of dragons over time (`weights`: per frame,
per dragon, 0 = may leave the frame, 1 = must stay in).

    from openblendeye.framer import frame_shot
    keys = frame_shot(cam_mats, lens, pts_per_frame, fill=0.55, centre=(0.5, 0.45))
"""

import math

import numpy as np

SENSOR = 36.0
ASPECT = 16 / 9


def look_rot(fwd, up=(0, 0, 1)):
    """Camera rotation (Blender camera: looks down -Z, Y up) facing fwd with no roll."""
    f = np.asarray(fwd, float)
    f = f / np.linalg.norm(f)
    r = np.cross(f, up)
    if np.linalg.norm(r) < 1e-6:
        r = np.array((1.0, 0, 0))
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return np.stack([r, u, -f], 1)


def project(Mcam, lens, P):
    Ci = np.linalg.inv(Mcam)
    Q = (Ci[:3, :3] @ np.asarray(P).T).T + Ci[:3, 3]
    z = -Q[:, 2]
    fx = lens / SENSOR
    x = 0.5 + fx * Q[:, 0] / np.maximum(z, 1e-6)
    y = 0.5 - fx * ASPECT * Q[:, 1] / np.maximum(z, 1e-6)
    return np.c_[x, y, z]


def _angles(C, R, P):
    """Points as tangent-plane coordinates of the camera (x right, y up) at unit focal length."""
    Q = (R.T @ (np.asarray(P) - C).T).T
    z = -Q[:, 2]
    return Q[:, 0] / np.maximum(z, 1e-6), Q[:, 1] / np.maximum(z, 1e-6), z


def aim_one(C, fwd0, P, fill, centre, lens_lo, lens_hi):
    """Aim and lens for one frame from camera position C; returns (R, lens, need_back) where
    need_back > 1 means the camera has to move back by that factor to keep lens_lo."""
    fwd = np.asarray(fwd0, float)
    lens = lens_hi
    for _ in range(4):
        R = look_rot(fwd)
        x, y, z = _angles(C, R, P)
        if (z <= 0.2).any():
            fwd = np.mean(P, 0) - C
            continue
        cx, cy = (x.min() + x.max()) / 2, (y.min() + y.max()) / 2
        w, h = x.max() - x.min(), y.max() - y.min()
        # lens so the box fills `fill` of the frame (height or width, whichever is tighter)
        fx_h = fill / max(h * ASPECT, 1e-6)
        fx_w = fill / max(w, 1e-6)
        fx = min(fx_h, fx_w)
        lens = fx * SENSOR
        # where the box's middle should sit on screen, in the same tangent units
        tx = (centre[0] - 0.5) / fx
        ty = (0.5 - centre[1]) / (fx * ASPECT)
        d = R @ np.array((cx - tx, cy - ty, -1.0))
        fwd = d / np.linalg.norm(d)
    R = look_rot(fwd)
    back = 1.0
    if lens < lens_lo:
        back = lens_lo / lens
        lens = lens_lo
    return R, float(np.clip(lens, lens_lo, lens_hi)), back


def _smooth(A, sigma):
    if sigma <= 0 or len(A) < 3:
        return A
    r = int(math.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    pad = np.concatenate([np.repeat(A[:1], r, 0), A, np.repeat(A[-1:], r, 0)], 0)
    return sum(k[i] * pad[i:i + len(A)] for i in range(len(k)))


def frame_shot(C0, fwd0, pts, fill=0.55, centre=(0.5, 0.5), lens_lo=18.0, lens_hi=80.0, sigma=6.0,
               pull=None):
    """C0: camera position (3,) or per frame (F, 3); fwd0: its view direction; pts: list (per frame)
    of point arrays the camera must hold. fill/centre may be per frame lists. pull: optional
    per-frame extra pull-back factor (1 = none) for a pull back to wide.
    Returns per-frame camera 4x4 matrices and lenses."""
    F = len(pts)
    C0 = np.asarray(C0, float)
    Cs = np.repeat(C0[None], F, 0) if C0.ndim == 1 else C0.copy()
    fill = np.full(F, fill) if np.ndim(fill) == 0 else np.asarray(fill, float)
    centre = np.repeat(np.asarray(centre, float)[None], F, 0) if np.ndim(centre) == 1 else np.asarray(centre, float)
    fwds, lenses, backs = [], [], []
    fwd = np.asarray(fwd0, float)
    for f in range(F):
        R, L, back = aim_one(Cs[f], fwd, pts[f], fill[f], centre[f], lens_lo, lens_hi)
        fwds.append(-R[:, 2])
        lenses.append(L)
        backs.append(back)
        fwd = -R[:, 2]
    fwds = _smooth(np.array(fwds), sigma)
    backs = _smooth(np.array(backs), sigma * 1.5)
    if pull is not None:
        backs = backs * np.asarray(pull, float)
    # pull the camera back along its view where the lens hit its widest
    tgt = np.array([np.mean(p, 0) for p in pts])
    dist = np.linalg.norm(tgt - Cs, axis=1)
    Cs = tgt - fwds / np.linalg.norm(fwds, axis=1, keepdims=True) * (dist * backs)[:, None]
    Cs = _smooth(Cs, sigma)
    # second pass from the moved camera so the aim fits it exactly, then smooth again
    fwds2, lenses2 = [], []
    for f in range(F):
        R, L, _ = aim_one(Cs[f], fwds[f], pts[f], fill[f], centre[f], lens_lo, lens_hi)
        fwds2.append(-R[:, 2])
        lenses2.append(L)
    fwds2 = _smooth(np.array(fwds2), sigma)
    lenses2 = _smooth(np.array(lenses2), sigma)
    mats = []
    for f in range(F):
        M = np.eye(4)
        M[:3, :3] = look_rot(fwds2[f])
        M[:3, 3] = Cs[f]
        mats.append(M)
    return np.array(mats), lenses2


def coverage(Mcam, lens, P, margin=0.0):
    """Share of points inside the frame (and in front of the camera)."""
    S = project(Mcam, lens, P)
    ok = (S[:, 2] > 0) & (S[:, 0] >= -margin) & (S[:, 0] <= 1 + margin) & (S[:, 1] >= -margin) & (S[:, 1] <= 1 + margin)
    return float(ok.mean())


# ------------------------------------------------------------------ line of sight (step 47)
def rock_bvh(objects):
    """One BVH tree over the set's solid rock (world space), for line-of-sight checks. The set does
    not move, so it is built once. Needs Blender's mathutils."""
    import bpy
    from mathutils.bvhtree import BVHTree
    # the evaluated mesh, not ob.data: the peak's displace and sculpt modifiers make it far bigger than
    # its base mesh, so a base-mesh tree missed rock that filled half the frame (preview v3, the fall)
    dg = bpy.context.evaluated_depsgraph_get()
    V, P = [], []
    for ob in objects:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        M = np.array(ev.matrix_world)
        v = np.array([x.co for x in me.vertices])
        v = v @ M[:3, :3].T + M[:3, 3]
        base = sum(len(x) for x in V)
        V.append(v)
        P.extend([[base + i for i in p.vertices] for p in me.polygons])
        ev.to_mesh_clear()
    return BVHTree.FromPolygons(np.vstack(V).tolist(), P)


def rock_objects(scene):
    """The set's solid rock: the peak, the sister spire and the far peaks (not clouds, rain or sky)."""
    return [o for o in scene.objects if o.type == "MESH" and o.name.startswith("Env_")
            and not any(k in o.name for k in ("Cloud", "Rain", "Spiral"))]


def blocked(bvh, Mcam, lens, P):
    """Share of the in-frame points P that rock hides from the camera."""
    S = project(Mcam, lens, P)
    ok = (S[:, 2] > 0) & (S[:, 0] >= 0) & (S[:, 0] <= 1) & (S[:, 1] >= 0) & (S[:, 1] <= 1)
    if not ok.any():
        return 0.0
    from mathutils import Vector
    C = Vector(Mcam[:3, 3].tolist())
    hid = 0
    for p in np.asarray(P)[ok]:
        d = Vector(p.tolist()) - C
        L = d.length
        hit = bvh.ray_cast(C, d.normalized(), L - 0.3)
        hid += hit[0] is not None
    return hid / int(ok.sum())
