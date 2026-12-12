"""The gray human's high-top sneakers, sculpted from the marked toe and heel of each foot and sized
to the carved feet.

The carve can't make a good shoe: from 14 views round him, a little above, the space between the
feet and under the arch is seen only edge on, so the carved feet come out as wedges. What the views
do give is where each toe and heel is (marked by hand in every view that shows them) and how wide
the shoe is along its length. A shoe is made like a cobbler's: a sole a little wider than the
upper, with the toe turned up; the upper lofted over it from a low toe box to a high collar round
the ankle; a padded roll round the collar, the tongue and the laces across it.

His frame: x toward his left, y toward his back, z up, metres.
"""

import math

import numpy as np

import human_body as hb
from human import loft, tube, unit


def foot_frame(shape, side):
    lm = shape["landmarks"]
    toe = np.array(lm["toe_L" if side > 0 else "toe_R"], float)
    heel = np.array(lm["heel_L" if side > 0 else "heel_R"], float)
    toe[2] = heel[2] = 0.0
    f = unit(toe - heel)
    s = np.cross([0, 0, 1.0], f)                          # toward his left of the foot's line...
    if s @ np.array([side, 0, 0]) < 0:                    # ... turned to point out (away from the other foot)
        s = -s
    return heel, toe, f, s


def measured_width(shape, heel, f, s, L, z=0.035, n=24):
    """Half-widths of the carved shoe along its length (inner and outer side), at a height."""
    G = hb.guide(shape)
    us = np.linspace(0.05, 0.95, n) * L
    vs = np.arange(-0.09, 0.09, 0.001)
    out = []
    for u in us:
        p = heel + f * u + [0, 0, z]
        q = p + np.outer(vs, s)
        v = G(q) >= 0.5
        if not v.any():
            out.append((np.nan, np.nan))
            continue
        # the run that holds the foot's line (v = 0) or the nearest one
        idx = np.where(v)[0]
        mid = np.argmin(np.abs(vs))
        if v[mid]:
            a = mid
            while a > 0 and v[a - 1]:
                a -= 1
            b = mid
            while b < len(vs) - 1 and v[b + 1]:
                b += 1
        else:
            a = b = idx[np.argmin(np.abs(idx - mid))]
        out.append((-vs[a], vs[b]))
    return us, np.array(out)


def half_width(P, u):
    """The sole's half width along its length (u from 0 at the heel to 1 at the toe)."""
    pts_u = [0.0, 0.06, 0.25, 0.45, 0.62, 0.74, 0.86, 0.94, 1.0]
    pts_w = [0.62, 0.80, 0.80, 0.74, 0.92, 1.00, 0.92, 0.70, 0.30]
    return P["shoe_w"] / 2 * np.interp(u, pts_u, pts_w)


def height(P, u):
    """The upper's top along its length: the collar round the ankle, then the tongue and laces
    sloping down to the toe box."""
    pts_u = [0.0, 0.08, 0.22, 0.34, 0.45, 0.60, 0.75, 0.86, 0.95, 1.0]
    pts_h = [P["collar_h"] * 0.92, P["collar_h"], P["collar_h"] * 1.02, P["collar_h"] * 0.98,
             P["collar_h"] * 0.74, 0.090, 0.068, 0.058, 0.046, 0.032]
    return np.interp(u, pts_u, pts_h)


def section(c, f, s, w_in, w_out, z0, h, n_bottom=6.0, n_top=2.4, M=48):
    """A closed section of the shoe: flat underneath, rounded over the top, offset to one side."""
    t = np.linspace(0, 2 * math.pi, M, endpoint=False)
    co, si = np.cos(t), np.sin(t)
    w = np.where(co >= 0, w_out, w_in)
    ex = np.where(si < 0, 2.0 / n_bottom, 2.0 / n_top)
    v = w * np.sign(co) * np.abs(co) ** ex
    zz = z0 + h / 2 + h / 2 * np.sign(si) * np.abs(si) ** ex
    return c + np.outer(v, s) + np.outer(zz, [0, 0, 1.0])


def shoe(P, shape, side):
    heel, toe, f, s = foot_frame(shape, side)
    mv = np.asarray(P.get("shoe_move_" + ("L" if side > 0 else "R"), (0, 0, 0)), float)
    heel, toe = heel + mv, toe + mv
    L = float(np.linalg.norm(toe - heel)) + P["shoe_len_add"]
    start = heel - f * P["shoe_len_add"] / 2
    us, wm = measured_width(shape, start, f, s, L)
    # the carved width, where it's believable, sets the sole's width; the shape along the foot
    # stays a foot's
    ok = np.isfinite(wm).all(1)
    if ok.sum() > 6:
        meas = np.median((wm[ok, 0] + wm[ok, 1]) / 2 / half_width(P, us[ok] / L))
        scale = float(np.clip(meas, 0.85, 1.15))
    else:
        scale = 1.0
    parts = []
    n = 30
    U = np.linspace(0.0, 1.0, n)
    spring = P["toe_spring"] * np.clip((U - 0.78) / 0.22, 0, 1) ** 2
    heel_up = 0.004 * np.clip((0.06 - U) / 0.06, 0, 1)
    # the sole: wider than the upper by a few millimetres, its ends rounded
    rings = []
    for u, sp, hu in zip(U, spring, heel_up):
        w = half_width(P, u) * scale
        c = start + f * (u * L)
        rings.append(section(c, f, s, w * 0.96, w, sp + hu, P["sole_t"], 8.0, 8.0))
    parts.append(loft(rings))
    # the upper, over the sole from heel to toe
    rings = []
    for u, sp in zip(U[1:-1], spring[1:-1]):
        w = half_width(P, u) * scale - P["sole_lip"]
        c = start + f * (u * L)
        z0 = sp + P["sole_t"] * 0.5
        h = height(P, u) - z0 + sp * 0.5
        rings.append(section(c, f, s, w * 0.94, w, z0, h, 6.0, 2.2))
    parts.append(loft(rings))
    # the padded roll round the collar
    ang = np.linspace(0, 2 * math.pi, 40, endpoint=False)
    cc = start + f * (0.16 * L) + [0, 0, P["collar_h"]]
    ring = cc + np.outer(np.cos(ang) * 0.17 * L, f) + np.outer(np.sin(ang) * half_width(P, 0.2) * scale * 0.9, s)
    ring = np.vstack([ring, ring[:1]])
    if P.get("collar_roll", True):
        parts.append(tube(ring, 0.006, [0, 0, 1.0], segs=10))
    # the laces: short bars across the tongue
    for k in range(6):
        u = 0.44 + 0.065 * k
        c = start + f * (u * L)
        h = height(P, u)
        w = half_width(P, u) * scale * 0.38
        a = c + s * w + [0, 0, h - 0.002]
        b = c - s * w + [0, 0, h - 0.002]
        parts.append(tube(np.array([a, (a + b) / 2 + [0, 0, 0.0025], b]), 0.0028, f, segs=8))
    return parts, (start, f, s, L, scale)
