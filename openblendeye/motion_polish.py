"""Motion polish for long and winged creatures (build log step 47). Pure numpy: it takes the world
matrices of every bone on every frame (rig at identity, Blender's bone convention: Y along the bone)
and gives back new ones, so the same steps work on any rig whose spine is one chain.

- upright(): a long body rolled belly-up is turned back right side up, bone by bone. For each spine
  bone it measures where the body's own "up" (its rest up, carried by the bone's turn from rest) points,
  and turns the bone about its own length until that up faces the sky as far as it can. Bones that
  point straight up or down cannot tell up from down, so they borrow the turn of their neighbours;
  the turns are smoothed along the body and over time, so there is no snap.
- body_wave(): a travelling S-wave down a long body, so it swims like a ribbon instead of floating
  like a log. The wave starts at zero behind the head, grows toward the tail and runs head to tail;
  it moves the body up and down (its own up) and side to side, a quarter turn apart, so the body
  corkscrews a little. Bone lengths stay the same: the bones are laid again along the waved path.
- flex(): more bend and follow-through on a chain (neck, tail, wing fingers): each bone's own turn
  (its pose rotation) is made bigger by a factor, delayed by a few frames along the chain so the
  tip follows the root, and given a small travelling sway.
- smooth_spikes(): where a chain turns faster than its neighbours in time (a pop), blend that frame
  toward its neighbours.

Children of a changed bone (legs, head, whiskers) keep their pose relative to their parent.
"""

import math

import numpy as np

UP = np.array((0.0, 0.0, 1.0))


def _u(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def axis_angle(axis, ang):
    a = _u(np.asarray(axis, float))
    K = np.array(((0, -a[2], a[1]), (a[2], 0, -a[0]), (-a[1], a[0], 0)))
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K


def _orth(R):
    u, _, vt = np.linalg.svd(R)
    return u @ vt


def swing_to(R, y):
    a = R[:, 1]
    y = _u(y)
    v = np.cross(a, y)
    c = float(np.dot(a, y))
    if np.linalg.norm(v) < 1e-9:
        return R
    vx = np.array(((0, -v[2], v[1]), (v[2], 0, -v[0]), (-v[1], v[0], 0)))
    return (np.eye(3) + vx + vx @ vx * (1 / (1 + c))) @ R


def gauss1d(n, sigma):
    if sigma <= 0:
        return np.array([1.0])
    r = int(math.ceil(3 * sigma))
    x = np.arange(-r, r + 1)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    return k / k.sum()


def _conv_axis(A, k, axis):
    """Convolve along one axis with edge padding."""
    r = len(k) // 2
    A = np.moveaxis(A, axis, 0)
    pad = np.concatenate([np.repeat(A[:1], r, 0), A, np.repeat(A[-1:], r, 0)], 0)
    out = sum(k[i] * pad[i:i + len(A)] for i in range(len(k)))
    return np.moveaxis(out, 0, axis)


class Rig:
    """World poses of one rig over time: W[f, b] 4x4, rest[b] 4x4, parent name per bone."""

    def __init__(self, names, world, rest, parents, lengths=None):
        self.names = [str(n) for n in names]
        self.i = {n: k for k, n in enumerate(self.names)}
        self.W = np.array(world, float)
        self.rest = np.array(rest, float)
        self.parent = [str(p) for p in parents]
        self.lengths = dict(lengths or {})

    def children_of(self, chain):
        """Bones whose parent is in `chain` but are not in it themselves, plus all their descendants,
        in parent-first order."""
        out = []
        inside = set(chain)
        for n in self.names:                       # names come parent-first from Blender
            p = self.parent[self.i[n]]
            if n not in inside and (p in inside or p in out):
                out.append(n)
        return out

    def carry_children(self, Wnew, chain):
        """Recompute the world matrices of everything hanging off `chain` so each keeps its pose
        relative to its parent (Wnew holds the new chain matrices already)."""
        for n in self.children_of(chain):
            b, p = self.i[n], self.i[self.parent[self.i[n]]]
            rel = np.linalg.inv(self.W[:, p]) @ self.W[:, b]
            Wnew[:, b] = Wnew[:, p] @ rel
        return Wnew


def body_up(rig, f, n, up_rest=UP):
    """The body's own up for bone n on frame f: its rest up carried by the bone's turn from rest."""
    b = rig.i[n]
    D = rig.W[f, b, :3, :3] @ rig.rest[b, :3, :3].T
    return D @ up_rest


def upright_angles(rig, chain, up_rest=UP):
    """Per frame and bone: the turn about the bone's length that brings the body's up to the sky,
    and how much that bone can tell (weight)."""
    F, B = len(rig.W), len(chain)
    ang, wt = np.zeros((F, B)), np.zeros((F, B))
    for f in range(F):
        for j, n in enumerate(chain):
            b = rig.i[n]
            Y = _u(rig.W[f, b, :3, 1])
            u = body_up(rig, f, n, up_rest)
            pu = u - np.dot(u, Y) * Y
            t = UP - np.dot(UP, Y) * Y
            nu, nt = np.linalg.norm(pu), np.linalg.norm(t)
            if nu < 1e-6 or nt < 1e-6:
                continue
            pu, t = pu / nu, t / nt
            ang[f, j] = math.atan2(float(np.dot(np.cross(pu, t), Y)), float(np.dot(pu, t)))
            wt[f, j] = (nt ** 2) * (nu ** 2)
    return ang, wt


def belly_up_share(rig, chain, up_rest=UP, min_weight=0.3):
    """Per frame: the share of the spine (bones that lie flat enough to tell) whose body up points
    below the horizon, i.e. the creature is upside down there."""
    ang, wt = upright_angles(rig, chain, up_rest)
    bad = (np.abs(ang) > math.radians(100)) & (wt > min_weight)
    tell = (wt > min_weight).sum(1)
    return np.where(tell > 0, bad.sum(1) / np.maximum(tell, 1), 0.0), ang, wt


def upright(rig, chain, keep=0.0, sigma_time=2.0, up_rest=UP, anchor=0.3, max_step_deg=30.0):
    """New world matrices with the chain turned right side up. keep=0 turns fully upright; keep=0.3
    keeps 30 % of the old roll (a little banking).

    Only bones that lie flat enough to tell up from down (weight over `anchor`) say how far to turn.
    The bones between them take a turn spread evenly between their nearest anchors (so a twist is
    shared along the neck, never piled on one joint), bones past the last anchor take its turn, and
    a frame where nothing can tell keeps the turn of the frame before. Then the turns are smoothed
    over time."""
    ang, wt = upright_angles(rig, chain, up_rest)
    F, B = ang.shape
    turn = np.zeros((F, B))
    prev = np.zeros(B)
    for f in range(F):
        idx = np.nonzero(wt[f] > anchor)[0]
        if len(idx) == 0:
            turn[f] = prev
            continue
        a = ang[f, idx].copy()
        for k in range(1, len(a)):                   # unwrap along the body
            a[k] = a[k - 1] + math.remainder(a[k] - a[k - 1], 2 * math.pi)
        row = np.interp(np.arange(B), idx, a)
        # keep each frame close to the last one (no full spins from the +-180 wrap)
        shift = 2 * math.pi * round(float(np.mean(prev - row)) / (2 * math.pi)) if f else 0.0
        turn[f] = row + shift
        prev = turn[f]
    kt = gauss1d(F, sigma_time)
    c2 = _conv_axis(np.cos(turn), kt, 0)
    s2 = _conv_axis(np.sin(turn), kt, 0)
    turn = np.arctan2(s2, c2) * (1 - keep)
    lim = math.radians(max_step_deg)
    for f in range(F):
        m = int(np.argmax(wt[f]))
        for rng, step in ((range(m + 1, B), -1), (range(m - 1, -1, -1), 1)):
            for j in rng:
                dlt = math.remainder(turn[f, j] - turn[f, j + step], 2 * math.pi)
                turn[f, j] = turn[f, j + step] + max(-lim, min(lim, dlt))
    Wn = rig.W.copy()
    for j, n in enumerate(chain):
        b = rig.i[n]
        for f in range(len(rig.W)):
            Y = rig.W[f, b, :3, 1]
            Wn[f, b, :3, :3] = axis_angle(Y, turn[f, j]) @ rig.W[f, b, :3, :3]
    # a turn about a bone's own length leaves its head where it was; children follow their parents
    out = Rig(rig.names, rig.carry_children(Wn, chain), rig.rest, rig.parent, rig.lengths)
    return out, turn


def _arc(P):
    return np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]


def _at(P, d, s):
    if s >= d[-1]:
        t = _u(P[-1] - P[-2])
        return P[-1] + t * (s - d[-1])
    i = int(np.clip(np.searchsorted(d, s) - 1, 0, len(P) - 2))
    f = (s - d[i]) / max(d[i + 1] - d[i], 1e-12)
    return P[i] + f * (P[i + 1] - P[i])


def _walk(P, d, start, L):
    p0 = _at(P, d, start)
    lo, hi = start, start + 3 * L
    for _ in range(40):
        m = (lo + hi) / 2
        if np.linalg.norm(_at(P, d, m) - p0) < L:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def chain_points(rig, f, chain):
    """Heads of the chain bones plus the last bone's tail (from rest length)."""
    P = [rig.W[f, rig.i[n], :3, 3] for n in chain]
    b = rig.i[chain[-1]]
    L = np.linalg.norm(bone_tail_rest(rig, chain[-1]) - rig.rest[b, :3, 3])
    P.append(rig.W[f, b, :3, 3] + rig.W[f, b, :3, 1] * L)
    return np.array(P)


def bone_tail_rest(rig, n):
    """Rest tail: the head of a child that starts where this bone ends, else head + Y * length guess."""
    b = rig.i[n]
    return rig.rest[b, :3, 3] + rig.rest[b, :3, 1] * rig.lengths[n]


def body_wave(rig, chain, fps=24, wavelength=3.2, period=1.1, amp_up=0.30, amp_side=0.20,
              ramp=1.2, tail_gain=1.25, calm=None):
    """New world matrices with a travelling wave down `chain` (head end first). calm: optional per
    frame factor 0..1 that turns the wave down (hits, holds)."""
    F = len(rig.W)
    Wn = rig.W.copy()
    lens = []
    rest_pts = []
    for n in chain:
        rest_pts.append(rig.rest[rig.i[n], :3, 3])
    rest_pts.append(bone_tail_rest(rig, chain[-1]))
    rest_pts = np.array(rest_pts)
    lens = np.linalg.norm(np.diff(rest_pts, axis=0), axis=1)
    total = lens.sum()
    calm = np.ones(F) if calm is None else np.asarray(calm, float)
    for f in range(F):
        t = f / fps
        P = chain_points(rig, f, chain)
        d = _arc(P)
        Q = P.copy()
        for j in range(len(P)):
            s = d[j]
            k = min(1.0, s / ramp) if ramp > 0 else 1.0
            k = k * k * (3 - 2 * k)                                  # smooth start behind the head
            k *= 1.0 + (tail_gain - 1.0) * (s / max(total, 1e-6))   # grows toward the tail
            bj = rig.i[chain[min(j, len(chain) - 1)]]
            Y = _u(rig.W[f, bj, :3, 1])
            u = body_up(rig, f, chain[min(j, len(chain) - 1)])
            up = _u(u - np.dot(u, Y) * Y)
            side = _u(np.cross(Y, up))
            ph = 2 * math.pi * (s / wavelength - t / period)
            Q[j] = P[j] + calm[f] * k * (amp_up * math.sin(ph) * up + amp_side * math.sin(ph + math.pi / 2) * side)
        # lay the bones again along the waved path, each at its own length, from the head end
        dq = _arc(Q)
        s0 = 0.0
        pos = Q[0]
        for j, n in enumerate(chain):
            b = rig.i[n]
            s1 = _walk(Q, dq, s0, lens[j])
            tip = _at(Q, dq, s1)
            R = swing_to(rig.W[f, b, :3, :3], tip - pos)
            Wn[f, b, :3, :3] = _orth(R)
            Wn[f, b, :3, 3] = pos
            pos, s0 = tip, s1
    return Rig(rig.names, rig.carry_children(Wn, chain), rig.rest, rig.parent, rig.lengths)


def smooth_chain(rig, chain, sigma=1.0):
    """Gentle smoothing over time of the chain's heads and rotations (bone lengths are kept by
    re-laying the chain after)."""
    k = gauss1d(len(rig.W), sigma)
    Wn = rig.W.copy()
    for n in chain:
        b = rig.i[n]
        R = _conv_axis(rig.W[:, b, :3, :3], k, 0)
        for f in range(len(rig.W)):
            Wn[f, b, :3, :3] = _orth(R[f])
        Wn[:, b, :3, 3] = _conv_axis(rig.W[:, b, :3, 3], k, 0)
    return Rig(rig.names, rig.carry_children(Wn, chain), rig.rest, rig.parent, rig.lengths)


# ---------------------------------------------------------------- pose-rotation (local) tools
def q_mul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return np.array((w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2))


def q_pow(q, k):
    q = np.asarray(q, float)
    q = q / np.linalg.norm(q)
    if q[0] < 0:
        q = -q
    ang = 2 * math.acos(min(1.0, q[0]))
    if ang < 1e-8:
        return np.array((1.0, 0, 0, 0))
    ax = q[1:] / math.sin(ang / 2)
    a2 = ang * k
    return np.r_[math.cos(a2 / 2), ax * math.sin(a2 / 2)]


def q_axis(ax, ang):
    ax = _u(np.asarray(ax, float))
    return np.r_[math.cos(ang / 2), ax * math.sin(ang / 2)]


def flex_track(Q, gain=1.5, lag=0, sway_deg=0.0, sway_axis=(0, 0, 1), sway_period=36, phase=0.0,
               max_deg=75.0):
    """Q: (F, 4) pose quaternions of one bone. Bigger turn (gain), delayed by `lag` frames (the tip
    follows the root), plus a small sway about the bone's own axis. A turn is never pushed past
    max_deg so a joint cannot fold through itself."""
    F = len(Q)
    out = np.zeros_like(Q)
    for f in range(F):
        q = Q[max(0, f - lag)]
        q = q / np.linalg.norm(q)
        if q[0] < 0:
            q = -q
        ang = math.degrees(2 * math.acos(min(1.0, q[0])))
        g = gain if ang * gain <= max_deg else max(1.0, max_deg / max(ang, 1e-6))
        qq = q_pow(q, g)
        if sway_deg:
            qq = q_mul(qq, q_axis(sway_axis, math.radians(sway_deg) * math.sin(2 * math.pi * f / sway_period + phase)))
        out[f] = qq
    return out
