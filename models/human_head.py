"""The gray human's head: the carved head and cap read slice by slice from the 1.5 mm carve, the
cap's brim and button, and the face sculpted onto it.

What 14 outlines can show of a head is its outline from every side: the profile of the forehead,
nose, lips and chin, the width of the jaw and the crown of the cap. What they can't show is
anything sunk into the front: the eye sockets, the line of the mouth, the wings of the nose. Those
are sculpted, placed from what the profile shows (the nose's tip is where the profile reaches
furthest forward, the eyes sit above it, the mouth and chin below).

His frame: x toward his left, y toward his back (so -y is his front), z up, metres.
"""

import math

import numpy as np

import human_body as hb
from human import catmull, ellipsoid, loft, rot, tube, unit

FRONT = np.array([0.0, -1.0, 0.0])


# ----------------------------------------------------------------------------- measuring

def front_profile(shape, x=None, z0=1.30, z1=1.85, dz=0.002):
    """How far forward the carved head reaches, per height, in a narrow band down his middle."""
    G = hb.guide(shape)
    if x is None:
        x = float(np.mean([shape["landmarks"]["nose"][0]]))
    ys = np.arange(-0.30, 0.10, 0.001)
    out = []
    for z in np.arange(z0, z1, dz):
        pts = np.stack([np.full_like(ys, x), ys, np.full_like(ys, z)], 1)
        best = np.nan
        for dx in (-0.006, 0.0, 0.006):
            q = pts + [dx, 0, 0]
            v = G(q) >= 0.5
            if v.any():
                y = ys[np.argmax(v)]
                best = y if not np.isfinite(best) else min(best, y)
        out.append((z, best))
    return np.array(out)


def head_marks(shape, brow_above_nose=None):
    """Heights and depths of the face, read from the carved profile:
    top     top of the cap
    brim    the brim's height (where the profile juts furthest forward up top), and its reach
    tip     the nose's tip (furthest forward between the chin and the brim)
    chin    the chin's front, where the profile turns back toward the neck
    """
    H = shape.get("height_m", 1.78)
    pr = front_profile(shape, z0=H - 0.48, z1=H + 0.07)
    z, y = pr[:, 0], pr[:, 1]
    ok = np.isfinite(y)
    top = float(z[ok].max())
    if brow_above_nose is None:
        up = ok & (z > top - 0.12)
        ib = np.where(up)[0][np.argmin(y[up])]
        brim_z, brim_y = float(z[ib]), float(y[ib])
        face = ok & (z < brim_z - 0.07) & (z > brim_z - 0.22)
        it = np.where(face)[0][np.argmin(y[face])]
        tip_z, tip_y = float(z[it]), float(y[it])
    else:
        # a bare head has no brim to read: the nose's tip is where the profile reaches furthest
        # forward within 2.5 cm of the marked nose, and the brow (standing in for the brim) a set
        # height above it
        nz = float(shape["landmarks"]["nose"][2])
        face = ok & (np.abs(z - nz) < 0.025)
        it = np.where(face)[0][np.argmin(y[face])]
        tip_z, tip_y = float(z[it]), float(y[it])
        ib = int(np.argmin(np.abs(z - (tip_z + brow_above_nose))))
        brim_z, brim_y = float(z[ib]), float(y[ib]) if np.isfinite(y[ib]) else tip_y + 0.02
    # the chin: going down from the tip, past the mouth, the last height before the profile
    # runs back steeply toward the neck
    below = np.where(ok & (z < tip_z - 0.035) & (z > tip_z - 0.13))[0][::-1]
    chin_z, chin_y = tip_z - 0.075, tip_y + 0.02
    for k in below:
        if y[k] > y[below[0]] + 0.025:
            break
        chin_z, chin_y = float(z[k]), float(y[k])
    return {"top": top, "brim_z": brim_z, "brim_y": brim_y, "tip_z": tip_z, "tip_y": tip_y,
            "chin_z": chin_z, "chin_y": chin_y, "profile": pr}


# ----------------------------------------------------------------------------- the head and cap

def head(P, shape, marks, cap=True):
    """Neck, head and the cap's crown as one lofted part, the nose's bump taken out of the
    carving (the sculpted nose replaces it) and the brim cut back to the crown (the brim is a
    plate of its own). Returns (V, F, centre line function)."""
    G = hb.guide(shape)
    nose_x = shape["landmarks"]["nose"][0]
    z0 = marks["chin_z"] - P["neck_len"]
    z1 = marks["top"] + 0.004
    brim_z = marks["brim_z"]
    ref = {}

    def edit(s, th, r):
        z = z0 + s
        r = r.copy()
        # the front is at theta = 0 (first axis = his front)
        a = (th + math.pi) % (2 * math.pi) - math.pi
        # the nose's bump: replace the front +-16 degrees by a straight chord between its sides
        if marks["tip_z"] - 0.035 < z < marks["tip_z"] + 0.045:
            band = np.abs(a) < math.radians(16)
            lo, hi = np.argmin(np.abs(a + math.radians(18))), np.argmin(np.abs(a - math.radians(18)))
            if np.isfinite(r[lo]) and np.isfinite(r[hi]):
                xl, yl = r[lo] * math.cos(th[lo]), r[lo] * math.sin(th[lo])
                xh, yh = r[hi] * math.cos(th[hi]), r[hi] * math.sin(th[hi])
                for k in np.where(band)[0]:
                    c, sn = math.cos(th[k]), math.sin(th[k])
                    # where the ray meets the chord
                    den = c * (yh - yl) - sn * (xh - xl)
                    if abs(den) > 1e-9:
                        t = (xl * (yh - yl) - yl * (xh - xl)) / den
                        r[k] = min(r[k], t) if np.isfinite(r[k]) else t
        # remember the crown just under the brim; above it, the front may reach no further
        if brim_z - 0.026 < z <= brim_z - 0.018:
            ref["r"] = r.copy()
        if cap and brim_z - 0.018 < z < brim_z + 0.016 and "r" in ref:
            front = np.abs(a) < math.radians(95)
            grow = 1.0 + 0.04 * (z - (brim_z - 0.018)) / 0.034      # the crown leans out a little
            r = np.where(front & np.isfinite(ref["r"]), np.minimum(r, ref["r"] * grow), r)
        # the strict carve shaves the crown into a cone (the photos show a round dome, and the
        # outlines miss cap at the top): above the brim the crown is filled out to a dome of the
        # given roundness standing on the crown at the brim, never cut in.
        if brim_z - 0.002 < z <= brim_z + 0.002:
            ref["rb"] = r.copy()
        if z > brim_z + 0.002 and "rb" in ref and P.get("crown_dome", 0) > 0:
            tt = np.clip((z - brim_z) / max(marks["top"] - brim_z, 0.01), 0, 1)
            p = P["crown_dome"]
            dome = (1.0 - tt ** p) ** (1.0 / p)
            ok = np.isfinite(ref["rb"])
            r = np.where(ok & np.isfinite(r), np.maximum(r, ref["rb"] * dome), r)
        return r

    # under the chin the slices run into his shoulders: a stocky man's trapezius rises to his jaw,
    # and a 0.16 m ray cap there left a round plate standing out of the slope. With neck_r set,
    # below the chin the part is only a neck column (the torso carries the slope round it).
    def neck_cap(s, th):
        z = z0 + s
        nr = P.get("neck_r", 0.0)
        if not nr:
            return np.full_like(th, 0.16)
        t = np.clip((z - (marks["chin_z"] - 0.01)) / 0.03, 0, 1)
        return np.full_like(th, nr + (0.16 - nr) * t)

    c = np.array([nose_x, 0.0, z0])
    path = [c, c + [0, 0, z1 - z0]]
    V, F, rings = hb.part(shape, path, FRONT, order=P["head_order"], step=P["head_step"], K=144,
                          M=P["head_ring"], pull=P["head_pull"], most_in=0.01,
                          cap=neck_cap, along=P["head_along"], edit=edit)
    centres = np.array(hb.part.centres)
    zs = centres[:, 2]

    def centre_at(z):
        return np.array([np.interp(z, zs, centres[:, 0]), np.interp(z, zs, centres[:, 1]), z])

    # dome the top: the last rings close over a rounded cap rather than a flat lid
    return V, F, rings, centre_at


def section_at(shape, c, K=144):
    th, r = hb.section(hb.guide(shape), c, FRONT, np.cross([0, 0, 1.0], FRONT), K, rmax=0.30)
    return th, r


def brim(P, shape, marks, centre_at):
    """The cap's brim: a plate from the crown out to the carved brim's edge, its outline read from
    the 1.5 mm carve at the brim's height, curved down a little toward its edge."""
    zb = marks["brim_z"]
    c = centre_at(zb - P["brim_rise"])
    e1, e2 = FRONT, np.cross([0, 0, 1.0], FRONT)
    th, r_out = section_at(shape, c)
    th2, r_in = section_at(shape, centre_at(zb - 0.022))
    a = (th + math.pi) % (2 * math.pi) - math.pi
    span = math.radians(P["brim_span"])
    sel = np.abs(a) <= span
    order = np.argsort(a[sel])
    A = a[sel][order]
    ro = r_out[sel][order]
    ri = r_in[sel][order]
    ri = np.where(np.isfinite(ri), ri, np.nanmedian(ri))
    ro = np.where(np.isfinite(ro), ro, ri)
    # the brim's outline is smooth: fit a low curve to its reach past the crown
    reach = np.maximum(ro - ri, 0.0)
    coef = np.polyfit(A, reach, 4)
    reach = np.maximum(np.polyval(coef, A), 0.0)
    # taper the sides to nothing where the brim meets the crown
    reach *= np.clip((span - np.abs(A)) / math.radians(25), 0, 1) ** 0.7
    reach = np.maximum(reach, 0.004)
    n_rad = 10
    T = P["brim_t"]
    top, bot = [], []
    for k in range(n_rad + 1):
        f = k / n_rad
        rr = ri - 0.012 + (reach + 0.012) * f
        # a straight brim tilted up toward its edge (the carved brim's height is its edge), its
        # sides bent down
        rise = P["brim_rise"] * (1 - f) + P["brim_curve"] * (np.abs(A) / span) ** 2 * f
        pts = c + np.outer(rr * np.cos(A), e1) + np.outer(rr * np.sin(A), e2)
        pts[:, 2] -= rise
        top.append(pts + [0, 0, T / 2])
        bot.append(pts - [0, 0, T / 2])
    return slab(np.array(top), np.array(bot))


def slab(top, bot):
    """A closed solid between two grids of points (rows x cols) lying one above the other."""
    n, m, _ = top.shape
    V = np.concatenate([top.reshape(-1, 3), bot.reshape(-1, 3)])
    off = n * m
    F = []
    idx = lambda i, j: i * m + j  # noqa: E731
    for i in range(n - 1):
        for j in range(m - 1):
            F.append((idx(i, j), idx(i + 1, j), idx(i + 1, j + 1), idx(i, j + 1)))
            F.append((off + idx(i, j), off + idx(i, j + 1), off + idx(i + 1, j + 1), off + idx(i + 1, j)))
    for i in range(n - 1):                                  # the two ends
        for j in (0, m - 1):
            a, b = idx(i, j), idx(i + 1, j)
            F.append((a, off + a, off + b, b) if j == 0 else (a, b, off + b, off + a))
    for j in range(m - 1):                                  # the inner and outer edges
        for i in (0, n - 1):
            a, b = idx(i, j), idx(i, j + 1)
            F.append((a, b, off + b, off + a) if i == 0 else (a, off + a, off + b, b))
    return V, F


def cap_details(P, marks, centre_at, V, N):
    """Six seams down the crown from the button (shallow grooves) and the band just above the
    brim, as moves along the skin's normals."""
    c = centre_at(marks["top"] - 0.03)
    d = V - c
    above = V[:, 2] > marks["brim_z"] + 0.004
    ang = np.arctan2(d @ np.array([1.0, 0, 0]), d @ FRONT)
    m = np.zeros(len(V))
    w = P["seam_w"]
    for k in range(6):
        a0 = math.radians(30 + 60 * k)
        da = np.abs((ang - a0 + math.pi) % (2 * math.pi) - math.pi)
        rad = np.hypot(d[:, 0], d[:, 1])
        dist = da * np.maximum(rad, 0.01)
        m -= P["seam"] * np.exp(-(dist / w) ** 2)
    m = np.where(above, m, 0.0)
    return V + N * m[:, None]


def button(P, marks, centre_at):
    c = centre_at(marks["top"]) - [0, 0, 0.002]
    return ellipsoid(c, np.eye(3), (0.008, 0.008, 0.004), 8, 14)
