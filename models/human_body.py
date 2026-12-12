"""The gray human's body, sculpted slice by slice from the carved guide.

The 360 eye carves a guide from 14 outlines. Its sections are polygons (each outline cuts a flat
side), so a mesh made straight from it looks hacked out of wood. Here every part of him (each leg,
the body, each arm, the neck and head, each sneaker) is cut into thin slices across its own line.
In each slice, rays from the part's centre find where the guide ends, the measured spots of the
inside eye pull the section in where they say the real surface is (gently, and only inward), and
the section is drawn as a smooth closed curve (a few sines and cosines round the centre). The
curves are smoothed along the part and lofted into a skin. The parts overlap where they meet and
one voxel remesh later joins them into one surface.

All in his frame: x toward his left hand, y toward his back, z up, metres, ground at z = 0.
"""

import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EX = os.environ.get("OBE_HUMAN", os.path.join(ROOT, "examples", "human"))   # one person's folder (models/make_human.py)

_cache = {}


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


# ----------------------------------------------------------------------------- the guide

class Grid:
    """One block of carved cubes (eye units), read with soft (trilinear) edges."""

    def __init__(self, occ, origin, step):
        self.occ = occ.astype(np.float32)
        self.orig, self.step = np.asarray(origin, float), float(step)
        self.n = np.array(self.occ.shape)

    def inside(self, W, margin=2):
        x = (W - self.orig) / self.step
        return np.all((x >= margin) & (x < self.n - 1 - margin), 1)

    def __call__(self, W):
        x = (W - self.orig) / self.step - 0.5
        i0 = np.floor(np.nan_to_num(x, nan=-9)).astype(int)
        f = x - i0
        out = np.zeros(len(W))
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    idx = i0 + (dx, dy, dz)
                    ok = np.all((idx >= 0) & (idx < self.n), 1)
                    w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * \
                        (f[:, 2] if dz else 1 - f[:, 2])
                    v = np.zeros(len(W))
                    v[ok] = self.occ[idx[ok, 0], idx[ok, 1], idx[ok, 2]]
                    out += w * v
        return out


class Guide:
    """The carved shape read in his frame: the finest carve that holds each point (head at
    1.5 mm, feet and hands at 2 mm, the rest at 4 mm; examples/human/guide_fine.npz), else the
    7.5 mm guide."""

    def __init__(self, shape):
        self.R, self.o, self.s = np.array(shape["axes"]), np.array(shape["origin"]), shape["scale"]
        g = np.load(os.path.join(EX, "guide.npz"))
        self.grids = []
        fine = os.path.join(EX, "guide_fine.npz")
        if os.path.exists(fine):
            d = np.load(fine)
            names = [str(n) for n in d["names"]]
            for n in sorted(names, key=lambda n: float(d[n + "_step"])):
                self.grids.append(Grid(d[n + "_occ"], d[n + "_origin"], d[n + "_step"]))
        self.grids.append(Grid(g["occ"], g["origin"], g["step"]))

    def __call__(self, L):
        L = np.asarray(L, float)
        sh = L.shape[:-1]
        W = (L.reshape(-1, 3) / self.s) @ self.R + self.o
        out = np.zeros(len(W))
        todo = np.ones(len(W), bool)
        for k, g in enumerate(self.grids):
            sel = todo & (g.inside(W) if k < len(self.grids) - 1 else True)
            if sel.any():
                out[sel] = g(W[sel])
                todo &= ~sel
        return out.reshape(sh)


def guide(shape):
    if "guide" not in _cache:
        _cache["guide"] = Guide(shape)
    return _cache["guide"]


def depth_points():
    if "pts" not in _cache:
        _cache["pts"] = np.load(os.path.join(EX, "depth_points.npz"))["P"]
    return _cache["pts"]


# ----------------------------------------------------------------------------- one slice

def section(G, c, e1, e2, K=96, rmax=0.30, cap=None, dr=0.002):
    """Radius of the guide's section round c in the plane (e1, e2), at K angles: the first place
    along each ray where the guide ends (linear between samples). cap(theta) limits a ray."""
    th = np.linspace(0, 2 * math.pi, K, endpoint=False)
    d = np.outer(np.cos(th), e1) + np.outer(np.sin(th), e2)
    r = np.arange(0, rmax, dr)
    pts = c + d[:, None, :] * r[None, :, None]
    v = G(pts)
    inside = v >= 0.5
    out = np.full(K, np.nan)
    for k in range(K):
        if not inside[k, 0]:
            continue
        j = np.argmax(~inside[k]) if (~inside[k]).any() else len(r) - 1
        if j == 0:
            continue
        a, b = v[k, j - 1], v[k, j]
        t = (a - 0.5) / max(a - b, 1e-6)
        out[k] = r[j - 1] + t * dr
    if cap is not None:
        out = np.minimum(out, cap(th))
    return th, out


def measured(c, e1, e2, n, half, th, r_guide, pull, most_in):
    """Pull a section in toward the inside eye's measured spots that lie within `half` metres of
    its plane: per angle, the median radius of nearby spots, where it is inside the guide."""
    if pull <= 0:
        return r_guide
    P = depth_points()
    d = P - c
    near = np.abs(d @ n) < half
    if near.sum() < 8:
        return r_guide
    q = d[near]
    a = np.arctan2(q @ e2, q @ e1) % (2 * math.pi)
    rr = np.hypot(q @ e1, q @ e2)
    K = len(th)
    k = np.round(a / (2 * math.pi) * K).astype(int) % K
    out = r_guide.copy()
    for i in range(K):
        sel = (np.abs(((k - i + K // 2) % K) - K // 2) <= 1)
        if sel.sum() < 3 or not np.isfinite(r_guide[i]):
            continue
        m = float(np.median(rr[sel]))
        if r_guide[i] - 0.06 < m < r_guide[i]:            # far inside is a stray spot (other part)
            out[i] = r_guide[i] - pull * min(most_in, r_guide[i] - m)
    return out


def fourier_fit(th, r, order):
    """A smooth closed curve through the section's radii (least squares on sines and cosines)."""
    ok = np.isfinite(r)
    cols = [np.ones_like(th)]
    for m in range(1, order + 1):
        cols += [np.cos(m * th), np.sin(m * th)]
    A = np.stack(cols, 1)
    w = np.where(ok, 1.0, 0.0)
    rr = np.where(ok, r, 0.0)
    lam = 1e-4 * np.arange(len(cols)) ** 2                 # keep the high orders quiet
    coef = np.linalg.solve(A.T @ (A * w[:, None]) + np.diag(lam), A.T @ (w * rr))
    return coef


def curve(coef, th):
    out = np.full_like(th, coef[0])
    for m in range(1, (len(coef) - 1) // 2 + 1):
        out += coef[2 * m - 1] * np.cos(m * th) + coef[2 * m] * np.sin(m * th)
    return out


def recentre(G, c, e1, e2, cap, K=48):
    """Move a slice's centre to the middle of its section (twice)."""
    for _ in range(2):
        th, r = section(G, c, e1, e2, K, cap=cap)
        if np.isfinite(r).sum() < 0.6 * K:
            break
        if not np.isfinite(r).all():
            r = np.where(np.isfinite(r), r, np.nanmedian(r))
        x, y = r * np.cos(th), r * np.sin(th)
        a = x * np.roll(y, -1) - np.roll(x, -1) * y
        A = a.sum() / 2
        if abs(A) < 1e-9:
            break
        cx = ((x + np.roll(x, -1)) * a).sum() / (6 * A)
        cy = ((y + np.roll(y, -1)) * a).sum() / (6 * A)
        if math.hypot(cx, cy) > 0.08:
            break
        c = c + cx * e1 + cy * e2
    return c


def smooth_along(X, sigma):
    """Gaussian smoothing of a stack of values along the part (first axis), ends held."""
    if sigma <= 0 or len(X) < 3:
        return X
    rad = max(1, int(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-rad, rad + 1) / sigma) ** 2)
    k /= k.sum()
    pad = np.concatenate([np.repeat(X[:1], rad, 0), X, np.repeat(X[-1:], rad, 0)])
    out = np.zeros_like(X)
    for i, w in enumerate(k):
        out += w * pad[i:i + len(X)]
    return out


# ----------------------------------------------------------------------------- one part

def part(shape, path, up, order=6, step=0.01, K=96, M=64, pull=0.6, most_in=0.03, cap=None,
         along=1.5, recentre_on=True, closed=(True, True), edit=None):
    """A part of him lofted from slices across its line `path` (two or more points). `up` is a
    direction kept as the sections' first axis. cap(s, theta) limits the guide's radius.
    edit(s, th, r) may change a section's radii before it is fitted. Returns (V, F, rings)."""
    from human import loft, catmull
    G = guide(shape)
    path = np.asarray(path, float)
    if len(path) > 2:
        path = catmull(path, 6)
    seg = np.linalg.norm(np.diff(path, axis=0), axis=1)
    sl = np.concatenate([[0], np.cumsum(seg)])
    S = np.arange(0.0, sl[-1] + 1e-9, step)
    if S[-1] < sl[-1] - 1e-6:
        S = np.append(S, sl[-1])
    C = np.stack([np.interp(S, sl, path[:, i]) for i in range(3)], 1)
    T = np.gradient(C, axis=0)
    T = unit(T)
    centres, coefs, frames = [], [], []
    drift = np.zeros(3)
    for s, c, t in zip(S, C, T):
        c0 = c
        c = c + drift - t * (drift @ t)
        e1 = unit(up - t * (up @ t))
        e2 = np.cross(t, e1)
        cp = (lambda th, s=s: cap(s, th)) if cap else None
        if recentre_on:
            c = recentre(G, c, e1, e2, cp)
            drift = c - c0
        th, r = section(G, c, e1, e2, K, cap=cp)
        r = measured(c, e1, e2, t, step * 0.75 + 0.004, th, r, pull, most_in)
        if edit is not None:
            r = edit(s, th, r)
        if np.isfinite(r).sum() < 0.5 * K:                  # the slice missed him: keep the last
            if not coefs:
                continue
            coefs.append(coefs[-1])
        else:
            coefs.append(fourier_fit(th, r, order))
        centres.append(c)
        frames.append((e1, e2))
    coefs = smooth_along(np.array(coefs), along)
    centres = smooth_along(np.array(centres), along)
    th = np.linspace(0, 2 * math.pi, M, endpoint=False)
    rings = []
    for c, (e1, e2), co in zip(centres, frames, coefs):
        r = np.maximum(curve(co, th), 0.003)
        rings.append(c + np.outer(r * np.cos(th), e1) + np.outer(r * np.sin(th), e2))
    rings = np.array(rings)
    V, F = loft(rings, caps=closed)
    part.centres = centres
    part.S = S[-len(centres):]
    return V, F, rings
