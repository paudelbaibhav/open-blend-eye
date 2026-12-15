"""Per-point masks that tell the skin shader where special parts are, as attributes on the mesh
(rest pose, so they ride along with the rig):

- ``tip``: 0 at the root of a horn, antler, spike or claw, 1 at its tip (for darker or lighter tips);
- ``claw``: 1 on the claws at the tips of the toes;
- ``eye``: the eye's own little map, (across, up, inside): across and up run -1..1 over the eye's
  almond, inside is 1 in the eye and fades to 0 just outside it.

The eye sits under the brow; where on the head is given in the head bone's frame (forward share
of the head and height above the bone), so the same numbers work after the head is re-fitted.
"""

import numpy as np


def part_index(arm, names):
    pn = list(arm["part_names"])
    return [pn.index(n) for n in names if n in pn]


def head_frame(arm):
    hb = arm.data.bones["Head"]
    h = np.array(hb.head_local)
    t = np.array(hb.tail_local)
    f = (t - h) / np.linalg.norm(t - h)
    up = np.array(hb.z_axis)
    up = up - f * (up @ f)
    up /= np.linalg.norm(up)
    if up[2] < 0:
        up = -up
    side = np.cross(f, up)
    return h, f, up, side


def eye_map(V, part, arm, head_parts, at_f, at_up, radii, soft=0.25):
    """Eye map per point: (across, up, inside). at_f/at_up in metres in the head bone's frame;
    radii (along, up) of the almond in metres."""
    h, f, up, side = head_frame(arm)
    H = V - h
    F, U, X = H @ f, H @ up, H @ side
    on_head = np.isin(part, head_parts)
    out = np.zeros((len(V), 3), np.float32)
    for sgn in (1, -1):
        # the eye centre: the outermost head point near (at_f, at_up) on this side
        near = on_head & (np.abs(F - at_f) < 0.03) & (np.abs(U - at_up) < 0.03) & (X * sgn > 0)
        if not near.any():
            continue
        xc = np.abs(X[near]).max() * sgn
        c = h + f * at_f + up * at_up + side * xc
        d = V - c
        a = (d @ f) / radii[0]
        b = (d @ up) / radii[1]
        depth = np.abs(d @ side)
        r = np.sqrt(a * a + b * b)
        m = on_head & (X * sgn > 0) & (depth < 0.6 * radii[0] + 0.02)
        inside = np.clip((1 + soft - r) / soft, 0, 1)
        take = m & (inside > out[:, 2])
        out[take, 0] = a[take] * sgn      # across: + toward the nose on both sides
        out[take, 1] = b[take]
        out[take, 2] = inside[take]
    return out


def tip_from_root(V, part, idx, root_pts):
    """0..1 from a part's root to its far end, per point of the parts in idx. root_pts: (k,3) points
    the part grows from (the bone line it sits on)."""
    tip = np.zeros(len(V), np.float32)
    for k in idx:
        m = part == k
        if m.sum() < 4:
            continue
        P = V[m]
        d = np.min(np.linalg.norm(P[:, None, :] - root_pts[None, :, :], axis=2), axis=1)
        lo, hi = np.percentile(d, 2), d.max()
        tip[m] = np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)
    return tip


def bone_line(arm, name, n=24):
    b = arm.data.bones[name]
    h, t = np.array(b.head_local), np.array(b.tail_local)
    return h + np.outer(np.linspace(0, 1, n), t - h)


def claws(V, part, leg_idx, arm, height=0.12, share=(0.80, 0.93)):
    """Claw mask: on each foot (leg points low down), the points farthest out from the ankle."""
    cl = np.zeros(len(V), np.float32)
    feet = [b for b in arm.data.bones if b.name.split(".")[0].endswith("_Foot")]
    low = np.isin(part, leg_idx) & (V[:, 2] < height)
    for b in feet:
        a = np.array(b.head_local)
        m = low & (np.linalg.norm(V[:, :2] - a[:2], axis=1) < 0.5)
        if m.sum() < 10:
            continue
        d = np.linalg.norm(V[m, :2] - a[:2], axis=1) + 0.5 * np.clip(0.05 - V[m, 2], 0, None)
        dmax = np.percentile(d, 99.5)
        val = np.clip((d - share[0] * dmax) / ((share[1] - share[0]) * dmax), 0, 1)
        cl[m] = np.maximum(cl[m], val)
    return cl


def store(me, name, values):
    values = np.asarray(values, np.float32)
    if values.ndim == 1:
        a = me.attributes.get(name) or me.attributes.new(name, "FLOAT", "POINT")
        a.data.foreach_set("value", values)
    else:
        a = me.attributes.get(name) or me.attributes.new(name, "FLOAT_VECTOR", "POINT")
        a.data.foreach_set("vector", values.ravel())
