"""The sculpt pass: brush work on the finished clay mesh, the way a sculptor goes over a blocked-in
body with a muscle brush (build log step 39).

Blocked masses are smooth eggs. On the sheet each muscle is full in its belly, pinched where it meets
its tendon, and its surface runs in fibre bundles along its length. These strokes do that on any labelled
mesh (dragon, horse, human), from the labels alone:

    V = muscle_pass(V, F, names, ["FL_bic", ...], fibres=7, depth=0.006, bulge=0.012)

Every stroke moves vertices along their normal and is smooth by construction (no noise, no crumbs).
"""

import numpy as np


def vertex_normals(V, F):
    n = np.zeros_like(V)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    for k in range(3):
        np.add.at(n, F[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def _frame(a):
    a = a / np.linalg.norm(a)
    h = np.array((1.0, 0, 0)) if abs(a[0]) < 0.9 else np.array((0, 1.0, 0))
    u = np.cross(a, h)
    u /= np.linalg.norm(u)
    return a, u, np.cross(a, u)


def smooth_field(f, F, iters=3):
    """Average a per-vertex value over its neighbours (softens a stroke's edge where labels meet)."""
    n = len(f)
    for _ in range(iters):
        acc = np.zeros(n)
        cnt = np.zeros(n)
        for i, j in ((0, 1), (1, 2), (2, 0)):
            np.add.at(acc, F[:, i], f[F[:, j]])
            np.add.at(cnt, F[:, i], 1)
        f = 0.5 * f + 0.5 * acc / np.maximum(cnt, 1)
    return f


def muscle_pass(V, F, names, muscles, fibres=7, depth=0.006, bulge=0.012, seed=0):
    """For each muscle label: its long axis from the vertices it owns (principal component), then
    a bulge brush (full belly, pinched at both ends) and fibre grooves running along that axis, both
    faded toward the muscle's ends. names: per-vertex label name. Returns the new vertices."""
    N = vertex_normals(V, F)
    names = np.asarray(names)
    disp = np.zeros(len(V))
    rng = np.random.default_rng(seed)
    for m in muscles:
        idx = np.where(names == m)[0]
        if len(idx) < 30:
            continue
        P = V[idx]
        c = P.mean(0)
        _, _, vt = np.linalg.svd(P - c, full_matrices=False)
        a, u, w = _frame(vt[0])
        t = (P - c) @ a
        lo, hi = np.percentile(t, 3), np.percentile(t, 97)
        s = np.clip((t - lo) / max(hi - lo, 1e-6), 0, 1)          # 0..1 along the muscle
        belly = np.sin(np.pi * s) ** 1.5                           # full in the middle, pinched at the ends
        th = np.arctan2((P - c) @ w, (P - c) @ u)
        ph = rng.uniform(0, 2 * np.pi)
        # fibre bundles: shallow grooves that run along the axis and drift a little around it
        g = np.cos(fibres * th + ph + 1.3 * np.sin(2.5 * np.pi * s))
        groove = np.clip(g, 0, 1) ** 3
        disp[idx] += bulge * belly - depth * groove * np.sin(np.pi * s)
    disp = smooth_field(disp, F, 2)
    return V + N * disp[:, None]


def plate_pass(V, F, mask, phase, depth=0.018, across=None, smooth=1):
    """Belly plates as real shape, not only paint: on vertices where `mask` > 0, each plate (one unit
    of `phase`) rises from a low front seam to a proud rear edge, then steps down to the next plate,
    the way shingles overlap; `across` (0 at the plate's middle, 1 at its side edge) rounds each plate
    across. Painted plates alone shade flat under a real light; the step is what catches it."""
    N = vertex_normals(V, F)
    fr = np.mod(phase, 1.0)
    prof = fr ** 0.8 - 0.55                                  # low at the front seam, proud at the rear
    prof -= 0.35 * np.exp(-(fr / 0.06) ** 2)                 # and a groove in the seam itself
    if across is not None:
        prof += 0.35 * (1 - np.clip(np.abs(across), 0, 1) ** 2)
    disp = depth * np.clip(mask, 0, 1) * prof
    disp = smooth_field(disp, F, smooth)
    return V + N * disp[:, None]


def fill_pass(V, F, mask, scale=25, keep=0.008, strength=1.0, radius=None):
    """The Fill brush: lift small pockets on the skin up toward the surface around them.

    The smoothed surface (`scale` rounds of neighbour averaging) stands for the skin a sculptor sees
    past a dent; where it lies more than `keep` metres outside a vertex, the vertex rises by the excess.
    Dents shallower than `keep` (scale seams, fibre grooves) stay; holes left where three blocked
    masses meet over a thinner bone (the hind thigh at step 40) fill in. `mask` (0..1 per vertex)
    limits the brush, e.g. to the limbs away from their creases with the body. `radius` (metres), when
    given, sets the rounds from the mesh's edge length, so a finer mesh sees the same size of dent."""
    import scipy.sparse as sp
    n = len(V)
    r = np.r_[F[:, 0], F[:, 1], F[:, 2], F[:, 1], F[:, 2], F[:, 0]]
    c = np.r_[F[:, 1], F[:, 2], F[:, 0], F[:, 0], F[:, 1], F[:, 2]]
    A = sp.csr_matrix((np.ones(len(r)), (r, c)), shape=(n, n))
    A.data[:] = 1
    M = sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    N = vertex_normals(V, F)
    if radius:
        edge = np.linalg.norm(V[F[:, 0]] - V[F[:, 1]], axis=1).mean()
        scale = int(min(400, (radius / edge) ** 2))
    P = V.copy()
    for _ in range(scale):
        P = M @ P
    d = np.einsum("ij,ij->i", P - V, N)
    lift = np.clip(d - keep, 0, None) * mask * strength
    for _ in range(2):                    # soft edges on the stroke
        lift = M @ lift
    return V + N * lift[:, None]
