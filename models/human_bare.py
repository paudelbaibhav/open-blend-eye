"""The bare base body's own pieces: bare feet with toes, and the tight briefs kept as a waistband and a
leg hem on the skin. Used when human.P["outfit"] is "bare" (models/human.py).

A bare base body is what a character is built on before it is dressed: clothes are made later as
pieces of their own that sit on this skin. So nothing here is cloth that floats: the briefs are a
low band and hem raised on the skin, and their bulk is the carve's own.

The feet, like the sneakers, start from the marked toe and heel of each foot (the carve from a
handful of level views makes the feet wedges, and can't see between the toes). The foot is lofted
from the heel to the ball of the foot from the carved guide, held flat on the ground and under a
foot-shaped top line, and five toes are set across its front, the big toe on the inside.

His frame: x toward his left, y toward his back, z up, metres.
"""

import math

import numpy as np

import human_body as hb
import human_shoe as hs
from human import ellipsoid, tube, unit

UP = np.array([0.0, 0.0, 1.0])


def foot_top(P, u):
    """Highest point of the foot along its length (u = 0 at the heel, 1 at the toe tip)."""
    return np.interp(u, [0.0, 0.25, 0.55, 0.80, 1.0], [P["foot_top"], P["foot_top"], P["foot_top"] * 0.68,
                                                         P["toe_h"] * 1.25, P["toe_h"]])


def foot(P, shape, side):
    """One bare foot: (parts, frame). parts are (V, F) pieces in his frame."""
    heel, toe, f, s = hs.foot_frame(shape, side)
    L = float(np.linalg.norm(toe - heel)) * P.get("foot_len", 1.0)
    toe = heel + f * L
    ball = P["ball_u"]
    zc = P["foot_top"] * 0.35

    def cap(s_, th):
        # rays in the section plane: th = 0 is up (first axis), +pi/2 toward s x ... ; z = zc + r cos th
        u = np.clip(s_ / L, 0, 1)
        top = foot_top(P, u)
        c = np.cos(th)
        lim = np.full_like(th, 9.0)
        up_ = c > 1e-3
        lim[up_] = (top - zc) / c[up_]
        dn = c < -1e-3
        lim[dn] = zc / -c[dn]                                       # the sole: flat on the ground
        return np.minimum(lim, 0.08)

    start = heel - f * 0.004 + UP * zc
    end = heel + f * (L * 0.93) + UP * P["toe_h"] * 0.5
    V, F, rings = hb.part(shape, [start, end], UP, order=6, step=P["body_step"], K=96, M=96,
                          pull=0.0, cap=cap, along=P["along"], recentre_on=False)
    parts = [(V, F)]
    # the ball of the foot's width, for setting the toes across it
    us, w = hs.measured_width(shape, heel, f, s, L, z=0.012, n=24)
    k = int(np.argmin(np.abs(us - ball * L)))
    w_in, w_out = (w[k] if np.all(np.isfinite(w[k])) else (0.045, 0.045))
    w_in, w_out = float(np.clip(w_in, 0.03, 0.06)), float(np.clip(w_out, 0.03, 0.06))
    # five short toes standing out of the foot's front, side by side and touching, big toe on the
    # inside (-s is toward the other foot); the foot's own loft holds their roots
    r = np.array([P["big_toe_r"], 0.0085, 0.0080, 0.0075, 0.0068]) * P.get("toe_scale", 1.0)
    reach = np.array([1.0, 0.99, 0.965, 0.935, 0.90])               # tip, as a share of the foot's length
    across = np.array([-0.70, -0.24, 0.10, 0.40, 0.68])             # share of the half width (in -, out +)
    for i in range(5):
        v = across[i] * (w_in if across[i] < 0 else w_out) * 0.92
        tip = heel + f * (L * reach[i] - r[i]) + s * v
        root = tip - f * (2.2 * r[i] + 0.006) + UP * (r[i] * 0.4)
        tip = tip + UP * (r[i] * 0.85)
        parts.append(tube(np.array([root, tip]), np.array([r[i] * 1.05, r[i]]) * 0.82, s, segs=12,
                          ra=np.array([r[i] * 1.05, r[i]])))
    frame = (heel, f, s, L, 1.0)
    return parts, frame


def briefs(P, rings, centres, top_only=False):
    """Moves (metres, outward +) for the waistband and the leg hem of the briefs on a lofted part."""
    z = rings[:, :, 2]
    t, h, bh = P["briefs_top"], P["briefs_hem"], P["band_h"]
    mv = P["band_out"] * hb_band(z, t - bh, t, 0.003)               # the waistband stands a little proud
    mv -= P["band_out"] * 0.6 * np.exp(-((z - (t - bh)) / 0.0025) ** 2)   # the seam under it
    if not top_only:
        mv += P["hem_step"] * hb_band(z, h, h + 0.015, 0.002)           # the leg hem, a low step
    return mv


def hb_band(z, lo, hi, soft):
    a = np.clip((z - lo) / soft + 0.5, 0, 1)
    b = np.clip((hi - z) / soft + 0.5, 0, 1)
    return a * a * (3 - 2 * a) * b * b * (3 - 2 * b)
