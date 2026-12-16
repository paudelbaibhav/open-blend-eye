"""Big scales that follow the body (build log step 41).

The voxel clay gives a smooth body; the old skin was Voronoi cells in object space: an even, fine
speckle that ignored the body's flow (a 2.6 cm cell is four pixels in a whole-body render, so it read
as sand). The sheet's hide is rows of larger scales that run along the body and down the legs, each
one overlapping the next like a roof tile, the free edge toward the tail (or toward the toes).

This file lays those rows on any labelled clay mesh:

1. `subdivide`: one midpoint split (4x the triangles) so a 5 to 6 cm scale has about ten vertices
   across, enough for real relief (the scale is shape, not only paint).
2. Flow coordinates for every vertex: along the spine (u = arc length) and around it (v = angle x
   radius) for the trunk, neck and tail; along each limb's bone chain and around it for the legs and the
   wing arms. Each region's seam (where the angle wraps) is put where it hides: the belly (under the
   plates) for the trunk, the inner side for the legs, the underside for the wing arms.
3. `shingle`: an offset lattice of scales in (u, v). Each scale's rounded free tip lies over the root
   of the scale behind it, so the visible skin is tips over roots, with a small step (a shadow line) at
   every tip edge, a groove between neighbours and a bevel round every scale.

The pass returns the displaced vertices and paint attributes: `sc_seam` (0 in a seam, 1 inside a
scale), `sc_rim` (the free edge, which the painter lights), `sc_tone` (one tone per scale) and
`sc_mask` (1 where the big scales apply; the head and the belly plates keep their own skin).

    V, F, names, extra = subdivide(V, F, names)
    V, attrs = scale_pass(V, F, names, regions, ...)
"""

import numpy as np


# ------------------------------------------------------------------ mesh helpers
def subdivide(V, F, names=None):
    """Midpoint subdivision: every triangle into four. New vertices sit on the edge midpoints and take
    the label of the edge's first vertex. Returns V, F, names."""
    E = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    Es = np.sort(E, axis=1)
    key = Es[:, 0].astype(np.int64) * (len(V) + 1) + Es[:, 1]
    uk, inv = np.unique(key, return_inverse=True)
    a = (uk // (len(V) + 1)).astype(np.int64)
    b = (uk % (len(V) + 1)).astype(np.int64)
    mid = (V[a] + V[b]) / 2
    n0 = len(V)
    V2 = np.vstack([V, mid])
    m = n0 + inv.reshape(3, -1).T          # midpoint index of edge (0-1), (1-2), (2-0) per face
    f0, f1, f2 = F[:, 0], F[:, 1], F[:, 2]
    m01, m12, m20 = m[:, 0], m[:, 1], m[:, 2]
    F2 = np.vstack([np.c_[f0, m01, m20], np.c_[m01, f1, m12], np.c_[m20, m12, f2], np.c_[m01, m12, m20]])
    nm = None
    if names is not None:
        nm = np.concatenate([np.asarray(names), np.asarray(names)[a]])
    return V2, F2, nm


def adjacency(F, n):
    import scipy.sparse as sp
    rows = np.r_[F[:, 0], F[:, 1], F[:, 2], F[:, 1], F[:, 2], F[:, 0]]
    cols = np.r_[F[:, 1], F[:, 2], F[:, 0], F[:, 0], F[:, 1], F[:, 2]]
    A = sp.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n))
    A.data[:] = 1
    deg = np.asarray(A.sum(1)).ravel()
    return sp.diags(1 / np.maximum(deg, 1)) @ A


def normals(V, F):
    n = np.zeros_like(V)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    for k in range(3):
        np.add.at(n, F[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


# ------------------------------------------------------------------ flow coordinates
def trunk_flow(V, S, T, M, smooth=6):
    """Along the spine curve S (tangents T): u = arc length of the nearest sample plus the offset along
    the tangent (smoothed over the skin), v = angle around the spine from the dorsal line x the local
    radius (smoothed). The angle wraps on the belly."""
    from scipy.spatial import cKDTree
    _, j = cKDTree(S).query(V)
    ss = np.r_[0, np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))]
    t = T[j]
    rel = V - S[j]
    u = ss[j] + np.einsum("ij,ij->i", rel, t)
    for _ in range(smooth):
        u = M @ u
    up = np.array((0.0, 0.35, 1.0))
    dors = up[None, :] - t * (t @ up)[:, None]
    dors /= np.maximum(np.linalg.norm(dors, axis=1, keepdims=True), 1e-9)
    side = np.cross(t, dors)
    perp = rel - t * np.einsum("ij,ij->i", rel, t)[:, None]
    r = np.linalg.norm(perp, axis=1)
    th = np.arctan2(np.einsum("ij,ij->i", perp, side), np.einsum("ij,ij->i", perp, dors))
    rs = r.copy()
    for _ in range(smooth * 3):
        rs = M @ rs
    return u, th * rs, th


def chain_flow(V, chain, ref, M, smooth=4):
    """Along a bone chain (list of joint points): u = arc length to the nearest point on the chain,
    v = angle around the bone from the ref direction (made square to the bone) x distance."""
    C = [np.asarray(p, float) for p in chain]
    best = np.full(len(V), np.inf)
    u = np.zeros(len(V))
    v = np.zeros(len(V))
    s0 = 0.0
    ref = np.asarray(ref, float)
    nseg = len(C) - 1
    for i, (a, b) in enumerate(zip(C[:-1], C[1:])):
        ab = b - a
        L = np.linalg.norm(ab)
        if L < 1e-6:
            continue
        t = ab / L
        rel = V - a
        # the chain runs on past its ends (a shoulder ball above the joint keeps its rows; clamped,
        # every point above the joint had the same u and the rows fanned out as thin stripes)
        x = np.clip(rel @ t, -1.0 if i == 0 else 0, L + (1.0 if i == nseg - 1 else 0))
        q = a + np.outer(x, t)
        d = np.linalg.norm(V - q, axis=1)
        take = d < best
        rf = ref - t * (ref @ t)
        rf /= np.linalg.norm(rf)
        sd = np.cross(t, rf)
        perp = V - q
        th = np.arctan2(perp @ sd, perp @ rf)
        best = np.where(take, d, best)
        u = np.where(take, s0 + x, u)
        v = np.where(take, th * np.maximum(d, 0.02), v)
        s0 += L
    return u, v, best


def warp_axis(u, sizes):
    """u in metres to lattice units when the row length changes along the body: sizes is a list of
    (u, row length) knots; a = integral of du / L(u)."""
    k = np.array(sizes, float)
    g = np.linspace(min(u.min(), k[0, 0]) - 0.01, max(u.max(), k[-1, 0]) + 0.01, 4000)
    L = np.interp(g, k[:, 0], k[:, 1])
    A = np.r_[0, np.cumsum(np.diff(g) / ((L[1:] + L[:-1]) / 2))]
    return np.interp(u, g, A), np.interp(u, g, L)


# ------------------------------------------------------------------ the shingle pattern
def _hash(a, b, seed=0):
    x = (a.astype(np.int64) * 73856093) ^ (b.astype(np.int64) * 19349663) ^ (seed * 83492791)
    x = (x ^ (x >> 13)) * 1274126177
    return ((x ^ (x >> 16)) & 0xFFFF) / 65535.0


def shingle(a, b, overlap=0.42, bevel=0.14, side_seam=0.06, seed=0, aspect=1.0):
    """The scale lattice in lattice units: a along the flow (rows), b across (columns, alternate rows
    offset by half). Each scale's rounded tip covers the root of the next row (the forward scale is
    on top). Returns height (0..1), seam (0 at an edge, 1 inside), rim (1 at the free edge), tone.
    aspect = column width over row length (scales the side seams into row units)."""
    r = np.floor(a)
    lu = a - r
    o = 0.5 * np.mod(r, 2)
    c = np.floor(b - o)
    lv = b - o - c
    # the scale one row forward, whose tip may lie over this point
    rp = r - 1
    op = 0.5 * np.mod(rp, 2)
    cp = np.floor(b - op)
    lvp = b - op - cp
    tip = overlap * np.sqrt(np.clip(1 - (2 * lvp - 1) ** 2, 0, 1)) ** 0.8
    cov = lu < tip
    # distances to the visible scale's edges, in row units
    d_tip = np.where(cov, tip - lu, np.inf)                       # to the free edge of the tip over us
    # the visible scale's own side edges (a groove between neighbours in a row)
    lvv = np.where(cov, lvp, lv)
    d_side = np.minimum(lvv, 1 - lvv) * aspect
    # where the current scale is visible, the edge it meets is the tip line above it
    d_root = np.where(cov, np.inf, lu - tip)
    seam_d = np.minimum(np.minimum(d_tip, d_root), d_side)
    seam = np.clip(seam_d / side_seam, 0, 1)
    seam = seam * seam * (3 - 2 * seam)
    # height: a scale rises from its root (tucked under the tip in front) to its free tip, domed across
    along = np.where(cov, 1.0 + lu / np.maximum(overlap, 1e-6), lu)      # 0 at the root .. ~1.4 at the tip
    h = np.clip(0.25 + 0.75 * along / (1 + overlap), 0, 1)
    dome = np.sqrt(np.clip(1 - (2 * lvv - 1) ** 2, 0, 1))
    h = h * (0.65 + 0.35 * dome)
    bev = np.clip(seam_d / bevel, 0, 1)
    h = h * (1 - (1 - bev) ** 2)
    rim = np.where(cov, np.clip(1 - d_tip / (overlap * 0.6), 0, 1), 0.0) * dome
    tone = np.where(cov, _hash(rp, cp, seed), _hash(r, c, seed))
    return h, seam, rim, tone


# ------------------------------------------------------------------ the pass
def scale_pass(V, F, names, spine, chains, trunk_names, head_names, belly=None, size=0.055,
               trunk_sizes=None, limb_size=0.038, wing_size=0.032, depth=0.004, aspect=1.1,
               blend_iters=10, overlap=0.42, seed=7):
    """Lay big overlapping scales on the clay mesh. chains: {label prefix: (joint points, ref dir)}.
    trunk_sizes: [(u, row length), ...] along the spine (big on the back, smaller toward the tail tip).
    Returns displaced V and attrs (sc_seam, sc_rim, sc_tone, sc_mask, sc_h)."""
    n = len(V)
    names = np.asarray(names)
    M = adjacency(F, n)
    N = normals(V, F)
    S, T = spine
    H = np.zeros(n)
    SE = np.ones(n)
    RI = np.zeros(n)
    TO = np.zeros(n)
    # trunk
    u, v, _ = trunk_flow(V, S, T, M)
    if trunk_sizes is None:
        trunk_sizes = [(0.0, size), (1.0, size)]
    a, L = warp_axis(u, trunk_sizes)
    b = v / (L * aspect)
    h0, s0, r0, t0 = shingle(a, b, overlap=overlap, aspect=aspect, seed=seed)
    # limbs, each over its own label prefix
    lim_w = np.zeros(n)
    hl, sl, rl, tl = np.zeros(n), np.ones(n), np.zeros(n), np.zeros(n)
    for i, (pref, (chain, ref)) in enumerate(chains.items()):
        m = np.char.startswith(names.astype(str), pref)
        if not m.any():
            continue
        L1 = wing_size if pref.startswith("W") else limb_size
        uu, vv, d = chain_flow(V, chain, ref, M)
        hh, se, rr, tt = shingle(uu / L1, vv / (L1 * aspect), overlap=overlap, aspect=aspect, seed=seed + 1 + i)
        # each vertex near this limb's own masses takes its pattern
        w = m.astype(float)
        hl = np.where(m, hh, hl)
        sl = np.where(m, se, sl)
        rl = np.where(m, rr, rl)
        tl = np.where(m, tt, tl)
        lim_w = np.maximum(lim_w, w)
    # blend the two families over a short band (a hard switch drew a line where the limb meets the body)
    ws = lim_w.copy()
    for _ in range(blend_iters):
        ws = M @ ws
    ws = np.clip((ws - 0.25) / 0.5, 0, 1)
    ws = ws * ws * (3 - 2 * ws)
    H = h0 * (1 - ws) + hl * ws
    SE = np.minimum(s0 * (1 - ws) + ws, sl * ws + (1 - ws))
    RI = r0 * (1 - ws) + rl * ws
    TO = np.where(ws > 0.5, tl, t0)
    # where the big scales apply: not on the head, not on the belly plates
    hd = np.isin(names, list(head_names)).astype(float)
    for _ in range(6):
        hd = M @ hd
    mask = 1 - np.clip(hd * 2, 0, 1)
    tr = np.isin(names, list(trunk_names)) | (lim_w > 0)
    mask = mask * tr
    if belly is not None:
        mask = mask * (1 - np.clip(belly * 1.5, 0, 1))
    for _ in range(2):
        mask = M @ mask
    Vd = V + N * (depth * (H - 0.5) * mask)[:, None]
    return Vd, {"sc_seam": SE, "sc_rim": RI, "sc_tone": TO, "sc_mask": mask, "sc_h": H}
