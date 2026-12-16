"""Thin parts that clay cannot hold at 1 cm voxels: horns, spikes, claws, teeth, wing fingers, the
wing membrane, eyes (build log step 37). Each function returns (V, F) as numpy arrays, so the same
code runs with or without Blender; `openblendeye.clay.to_blender` turns them into objects.

Every part is SEATED: its base sits inside the clay skin it grows from (a claw starts inside the
toe, a horn inside the skull), so nothing floats or reads as glued on.
"""

import numpy as np

from .clay import catmull


def _u(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def tube(C, R, n=12, sx=None, side_ref=(1.0, 0, 0), cap_tip=True, cap_base=True):
    """A tube along curve C (m, 3) with radius R (m,), optional flattening sx (m,): the width along
    `side_ref` is R * sx. Rotation-minimising frames so the tube does not twist."""
    C = np.asarray(C, float)
    R = np.asarray(R, float)
    m = len(C)
    sx = np.ones(m) if sx is None else np.asarray(sx, float)
    T = np.gradient(C, axis=0)
    T = _u(T)
    s = np.asarray(side_ref, float)
    s = s - T[0] * (s @ T[0])
    if np.linalg.norm(s) < 1e-6:
        s = np.cross(T[0], (0, 0, 1.0))
    s = _u(s)
    rings = []
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    for i in range(m):
        if i:
            s = s - T[i] * (s @ T[i])
            s = _u(s)
        u = np.cross(T[i], s)
        rings.append(C[i] + np.outer(np.cos(th) * R[i] * sx[i], s) + np.outer(np.sin(th) * R[i], u))
    V = np.vstack(rings)
    F = []
    for i in range(m - 1):
        a, b = i * n, (i + 1) * n
        for k in range(n):
            k2 = (k + 1) % n
            F += [(a + k, a + k2, b + k2), (a + k, b + k2, b + k)]
    if cap_base:
        c0 = len(V)
        V = np.vstack([V, C[0]])
        F += [(c0, (k + 1) % n, k) for k in range(n)]
    if cap_tip:
        c1 = len(V)
        V = np.vstack([V, C[-1]])
        b = (m - 1) * n
        F += [(c1, b + k, b + (k + 1) % n) for k in range(n)]
    return V, np.array(F)


def horn(base, ctrl, r0, n=14, rings=7, ring_amp=0.12, steps=40):
    """A horn through control points from the base, tapering to a point, with growth rings."""
    C = catmull([base] + list(ctrl), steps)
    t = np.linspace(0, 1, len(C))
    R = r0 * (1 - t) ** 0.85 + 0.004
    R = R * (1 + ring_amp * np.clip(np.sin(t * rings * 2 * np.pi), 0, None) * (1 - t))
    V, F = tube(C, R, n)
    # UV: u around, v from base (0) to tip (1), so paint can grade the horn from root to point
    uv = np.c_[np.tile(np.arange(n) / n, len(C)), np.repeat(t, n)]
    uv = np.vstack([uv, (0.5, 0.0), (0.5, 1.0)])
    return V, F, uv


def spike(base, direction, height, base_len, thick, along=(0, 1.0, 0), curve=0.25, steps=10):
    """A blade spike: a flattened cone, long base along the body (`along`), curving back at the tip."""
    base = np.asarray(base, float)
    d = _u(direction)
    a = _u(np.asarray(along, float) - d * (d @ np.asarray(along, float)))
    t = np.linspace(0, 1, steps)
    C = base[None] + np.outer(t * height, d) + np.outer(curve * height * t ** 2, a)
    # radius across (thickness) and the flattening along the body (base length / thickness)
    R = thick * (1 - t) ** 1.1 + 0.002
    sx = (base_len / thick) * (1 - t) ** 0.6 + 1 - (1 - t) ** 0.6
    side_ref = a
    return tube(C, R, 10, sx=sx, side_ref=side_ref)


def claw(base, direction, r, length, curl=0.45, steps=12):
    """A hooked claw: a cone that curls down along its length, base buried in the toe."""
    base = np.asarray(base, float)
    d = _u(direction)
    down = np.array((0, 0, -1.0))
    down = _u(down - d * (down @ d)) if abs(d @ down) < 0.99 else np.array((0, -1.0, 0))
    t = np.linspace(0, 1, steps)
    C = base[None] + np.outer(t * length, d) + np.outer(curl * length * t ** 2, down)
    C = C - d * r * 0.8   # bury the base
    R = r * (1 - t) ** 0.9 + 0.002
    return tube(C, R, 10, sx=np.full(steps, 0.75), side_ref=np.cross(d, down))


def patch(fn, nu, nv):
    """A grid surface P(u, v) for u, v in [0, 1]."""
    u = np.linspace(0, 1, nu)
    v = np.linspace(0, 1, nv)
    V = np.array([fn(a, b) for b in v for a in u])
    F = []
    for j in range(nv - 1):
        for i in range(nu - 1):
            a = j * nu + i
            F += [(a, a + 1, a + nu + 1), (a, a + nu + 1, a + nu)]
    UV = np.array([(a, b) for b in v for a in u])
    return V, np.array(F), UV


def coons(c0, c1, d0, d1):
    """A Coons patch from four boundary curves (functions of a parameter in [0, 1]):
    c0(u) at v=0, c1(u) at v=1, d0(v) at u=0, d1(v) at u=1; corners must match."""
    P00, P10, P01, P11 = c0(0), c0(1), c1(0), c1(1)

    def f(u, v):
        return ((1 - v) * c0(u) + v * c1(u) + (1 - u) * d0(v) + u * d1(v)
                - ((1 - u) * (1 - v) * P00 + u * (1 - v) * P10 + (1 - u) * v * P01 + u * v * P11))
    return f


def polyline(P):
    """A function t -> point along a smooth curve through P (arc-length parameter)."""
    C = catmull(P, 60)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    s /= s[-1]

    def f(t):
        return np.array([np.interp(t, s, C[:, i]) for i in range(3)])
    return f


def merge(parts):
    """Join several (V, F) into one."""
    Vs, Fs, o = [], [], 0
    for V, F in parts:
        Vs.append(V)
        Fs.append(F + o)
        o += len(V)
    return np.vstack(Vs), np.vstack(Fs)


def sphere(c, r, n=24):
    th = np.linspace(0, np.pi, n // 2 + 1)
    ph = np.linspace(0, 2 * np.pi, n, endpoint=False)
    V = [np.asarray(c) + r * np.array((np.sin(t) * np.cos(p), np.sin(t) * np.sin(p), np.cos(t)))
         for t in th for p in ph]
    F = []
    for i in range(len(th) - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            F += [(a, b, b + n), (a, b + n, a + n)]
    return np.array(V), np.array(F)


def antler(base, beam, r0, tines=(), steps=36, n=12):
    """A branching antler (step 44): a main beam through `beam` points from `base`, tapering, and
    tines: (t along the beam 0..1, [ctrl points relative to the branch point], radius share).
    Returns a list of (V, F, uv) like horn(), the uv's v running root (0) to tip (1) on every branch."""
    from .clay import catmull
    C = catmull([np.asarray(base, float)] + [np.asarray(p, float) for p in beam], steps)
    t = np.linspace(0, 1, len(C))
    R = r0 * (1 - 0.72 * t) + 0.003
    out = []
    V, F = tube(C, R, n)
    uv = np.c_[np.tile(np.arange(n) / n, len(C)), np.repeat(t * 0.85, n)]
    out.append((V, F, np.vstack([uv, (0.5, 0.0), (0.5, 1.0)])))
    for tb, ctrl, rs in tines:
        j = int(tb * (len(C) - 1))
        p0 = C[j]
        pts = [p0] + [p0 + np.asarray(q, float) for q in ctrl]
        Ct = catmull(pts, 16)
        tt = np.linspace(0, 1, len(Ct))
        Rt = R[j] * rs * (1 - 0.8 * tt) + 0.003
        V, F = tube(Ct, Rt, n)
        uv = np.c_[np.tile(np.arange(n) / n, len(Ct)), np.repeat(tb * 0.85 + tt * (1 - tb * 0.85), n)]
        out.append((V, F, np.vstack([uv, (0.5, 0.0), (0.5, 1.0)])))
    return out
