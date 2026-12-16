"""Fur as locks (build log step 44): the storm dragon's mane, ruff, beard and tail tuft.

A painted mane is not a smooth pale shell (the look dev's storm mane read as one) and not millions of
hairs (no hair renders as a painter's flowing locks at this size). It is locks: each one a flat, tapered
flame of fur that leaves the skin, swells, and narrows to a point while it bends with the flow. Laid in
rows with a little randomness in length, angle and tint, a few hundred of them read as a mane in every
view and are real shape, so the outline eye and the clay views see them too.

    lock(root, direction, length, width, flow, ...)   -> V, F, t   (t: 0 at the root, 1 at the tip)
    Locks().add(...) ... .mesh()                      -> V, F, colour per vertex (root -> tip ramp)

Layouts that take a creature's body, all from points the plan already knows:
    row_along(...)   a mane along the dorsal line, heights per station (the sheet trace's fur heights)
    ring(...)        a ruff of locks round a ring of skin points (the back of the head)
    hang(...)        a beard or a chest tuft: locks hanging from skin points
    fan(...)         a tail tuft: a flame of locks round the last stretch of a tail
"""

import numpy as np

from .parts import tube


def _u(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def lock(root, direction, length, width, flow=None, bend=0.35, flat=2.2, wave=0.0, steps=8, ring=6,
         side_ref=None, seed=0):
    """One flame-shaped lock. direction: the way it leaves the skin; flow: the way its tip is swept
    (bend: how far, as a share of the length). flat: its width across over its thickness."""
    root = np.asarray(root, float)
    d = _u(direction)
    t = np.linspace(0, 1, steps)
    C = root[None] + np.outer(t * length, d)
    if flow is not None:
        f = _u(np.asarray(flow, float) - d * (d @ np.asarray(flow, float)))
        C = C + np.outer(bend * length * t ** 2, f)
    if wave:
        rng = np.random.default_rng(seed)
        w = _u(np.cross(d, rng.normal(size=3)))
        C = C + np.outer(np.sin(t * np.pi * 1.5) * wave * length * t, w)
    R = width * (0.45 + 1.6 * t * (1 - t)) * (1 - t) ** 0.75 + 0.0015
    sr = side_ref if side_ref is not None else np.cross(d, (0.0, 0.0, 1.0)) if abs(d[2]) < 0.95 else (1.0, 0, 0)
    V, F = tube(C, R, ring, sx=np.full(steps, flat), side_ref=sr, cap_base=False, cap_tip=True)
    tt = np.r_[np.repeat(t, ring), 1.0]
    return V, F, tt


class Locks:
    """A bundle of locks with one colour ramp from root to tip and a little tint per lock."""

    def __init__(self, root_col, tip_col, seed=1, tint=0.06):
        self.parts = []
        self.root, self.tip = np.asarray(root_col, float), np.asarray(tip_col, float)
        self.rng = np.random.default_rng(seed)
        self.tint = tint

    def add(self, root, direction, length, width, flow=None, **kw):
        if length <= 0.01:
            return
        V, F, t = lock(root, direction, length, width, flow, seed=len(self.parts), **kw)
        k = 1 + self.rng.normal() * self.tint
        self.parts.append((V, F, t, k))

    def mesh(self):
        Vs, Fs, Cs, o = [], [], [], 0
        for V, F, t, k in self.parts:
            Vs.append(V)
            Fs.append(F + o)
            c = self.root[None] * (1 - t[:, None] ** 0.7) + self.tip[None] * t[:, None] ** 0.7
            Cs.append(np.clip(c * k, 0, 1))
            o += len(V)
        if not Vs:
            return np.zeros((0, 3)), np.zeros((0, 3), int), np.zeros((0, 3))
        return np.vstack(Vs), np.vstack(Fs), np.vstack(Cs)


def row_along(L, skin, C, T, nback, heights, sweep, spread=45.0, per=3, width=0.05, step=0.07, flat=2.0,
              rng=None, bend=0.4, lateral=None):
    """A mane along a body line. C, T, nback: points on the centre line, their tangents (toward the
    tail) and the dorsal direction at each; heights: fur height at each point (m). skin(p, d) gives
    the skin point from inside along d. sweep: degrees the locks lean back toward the tail; spread:
    the half-angle round the dorsal line the row covers; per: locks across at each step."""
    rng = rng or np.random.default_rng(3)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    for u in np.arange(0, s[-1], step):
        i = int(np.clip(np.searchsorted(s, u), 0, len(C) - 1))
        h = heights[i]
        if h <= 0.02:
            continue
        t, nb = _u(T[i]), _u(nback[i])
        side = _u(np.cross(t, nb))
        for j in range(per):
            a = np.radians(np.interp(j + rng.uniform(-0.3, 0.3), [0, per - 1], [-spread, spread]) if per > 1 else 0.0)
            d = nb * np.cos(a) + side * np.sin(a)
            base = skin(C[i], d) - d * 0.01
            sw = np.radians(sweep + rng.uniform(-8, 8))
            dirn = _u(d * np.cos(sw) + t * np.sin(sw))
            k = 1 - 0.35 * abs(np.sin(a)) / max(np.sin(np.radians(spread)), 1e-6) * (lateral if lateral is not None else 1)
            hh = h * k * rng.uniform(0.8, 1.15)
            L.add(base, dirn, hh, width * rng.uniform(0.8, 1.2), flow=t, bend=bend, flat=flat,
                  side_ref=side)


def ring(L, roots, dirs, flow, lengths, width, flat=2.0, bend=0.45, rng=None):
    rng = rng or np.random.default_rng(5)
    for p, d, ln in zip(roots, dirs, lengths):
        L.add(p, d, ln * rng.uniform(0.8, 1.15), width * rng.uniform(0.8, 1.2), flow=flow, bend=bend, flat=flat)


def hang(L, roots, down, flow, lengths, width, flat=1.6, bend=0.25, rng=None):
    rng = rng or np.random.default_rng(7)
    for p, ln in zip(roots, lengths):
        d = _u(np.asarray(down, float) + rng.normal(size=3) * 0.15)
        L.add(p, d, ln * rng.uniform(0.8, 1.15), width * rng.uniform(0.8, 1.2), flow=flow, bend=bend, flat=flat)


def fan(L, C, T, radii, length, width, n=60, spread=70.0, rng=None, flat=2.0):
    """A tail tuft: locks from the last stretch of a tail (C, T toward the tip, radii), fanning round
    it and sweeping back past the tip, longest at the tip."""
    rng = rng or np.random.default_rng(9)
    for k in range(n):
        f = rng.uniform(0.0, 1.0) ** 0.7
        i = int(f * (len(C) - 1))
        t = _u(T[i])
        a = rng.uniform(0, 2 * np.pi)
        up = _u(np.cross(np.cross(t, (0, 0, 1.0)), t)) if abs(t[2]) < 0.95 else np.array((0, 1.0, 0))
        side = np.cross(t, up)
        rad = up * np.cos(a) + side * np.sin(a)
        root = C[i] + rad * radii[i] * 0.7
        sp = np.radians(spread * (1 - f) * rng.uniform(0.5, 1.0))
        d = _u(t * np.cos(sp) + rad * np.sin(sp))
        L.add(root, d, length * (0.55 + 0.45 * f) * rng.uniform(0.8, 1.1), width * rng.uniform(0.8, 1.3),
              flow=rad, bend=0.25, flat=flat)
