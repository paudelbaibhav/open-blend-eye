"""Clay: sculpt a creature as ONE melted volume, the way a sculptor blocks in clay (build log step 37).

Why: building a creature part by part (a lofted torso, tube legs, ellipsoid muscles, joined and
remeshed) reads as glued boxes, because each part keeps its own hard outline. A sculptor blocks the
big masses first in one lump of clay and lets them flow into each other; definition comes from where
masses meet, not from where pieces are glued.

So this module keeps a signed distance field (SDF) on a voxel grid. Every mass (ball, ellipsoid,
tapered tube, a chain of tubes along a curve) is ADDED with a smooth union whose blend radius `k`
says how much it melts into what is already there: a big k (0.1-0.2 m) for the torso stations that
must read as one body, a small k (0.02-0.05 m) for muscles, so the crease between two muscles stays.
Masses can be CARVED out with a smooth subtraction (eye sockets, the mouth line, a crease between
muscles). Everything is evaluated only inside each mass's own box, so a full creature at 1 cm voxels
takes seconds, not minutes. At the end, marching cubes turns the field into one closed skin, and
every vertex knows which named mass it came from (for colour zones and for the eyes).

A second way in is `hull`: carve the field by the sheet's own outlines (a visual hull: keep only what
every outline allows). That is the base-body tool for any creature with a side, front and top view.

    from openblendeye.clay import Clay
    c = Clay(lo=(-1, -3, 0), hi=(1, 3, 3), voxel=0.01)
    c.ellipsoid("chest", centre, radii, axes=None, k=0.15)
    c.tube("neck", points, radii, k=0.08)
    c.carve("socket", sphere(...), k=0.02)
    V, F, label = c.mesh()

Pure numpy + scikit-image (marching cubes); the Blender side is `to_blender`.
"""

import numpy as np

BIG = 1.0


# ----------------------------------------------------------------------------- distance functions
def _norm(v):
    return np.sqrt(np.einsum("...i,...i->...", v, v))


def sd_round_cone(P, a, b, r1, r2):
    """Exact distance to a cone with round ends (Inigo Quilez): a tapered capsule from a (radius r1)
    to b (radius r2)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    ba = b - a
    l2 = ba @ ba
    if l2 < 1e-12:
        return _norm(P - a) - max(r1, r2)
    rr = r1 - r2
    a2 = l2 - rr * rr
    il2 = 1.0 / l2
    pa = P - a
    y = pa @ ba
    z = y - l2
    xv = pa * l2 - np.outer(y, ba)
    x2 = np.einsum("ij,ij->i", xv, xv)
    y2 = y * y * l2
    z2 = z * z * l2
    k = np.sign(rr) * rr * rr * x2
    out = np.empty(len(P))
    m1 = np.sign(z) * a2 * z2 > k
    m2 = (~m1) & (np.sign(y) * a2 * y2 < k)
    m3 = ~(m1 | m2)
    out[m1] = np.sqrt(x2[m1] + z2[m1]) * il2 - r2
    out[m2] = np.sqrt(x2[m2] + y2[m2]) * il2 - r1
    out[m3] = (np.sqrt(x2[m3] * a2 * il2) + y[m3] * rr) * il2 - r1
    return out


def sd_ellipsoid(P, c, radii, axes=None):
    """Close bound for an ellipsoid (Quilez's k0 * (k0 - 1) / k1); axes are the columns of a 3x3."""
    q = P - np.asarray(c, float)
    if axes is not None:
        q = q @ np.asarray(axes, float)
    r = np.asarray(radii, float)
    k0 = _norm(q / r)
    k1 = _norm(q / (r * r))
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)


def frame(forward, up=(0, 0, 1.0)):
    """Columns (side, forward, up) of a right-handed frame with `forward` as the second axis."""
    f = np.asarray(forward, float)
    f = f / np.linalg.norm(f)
    u = np.asarray(up, float)
    s = np.cross(f, u)
    if np.linalg.norm(s) < 1e-6:
        s = np.cross(f, (1.0, 0, 0))
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    return np.stack([s, f, u], 1)


def catmull(P, n):
    """A smooth curve through the points, about n samples."""
    P = np.asarray(P, float)
    if len(P) < 3:
        t = np.linspace(0, 1, max(n, 2))[:, None]
        return P[0] * (1 - t) + P[-1] * t
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    seg = len(P) - 1
    m = max(2, n // seg)
    for i in range(seg):
        p0, p1, p2, p3 = Q[i], Q[i + 1], Q[i + 2], Q[i + 3]
        for t in np.linspace(0, 1, m, endpoint=(i == seg - 1)):
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    return np.array(out)


# ----------------------------------------------------------------------------- the clay
class Clay:
    def __init__(self, lo, hi, voxel=0.01):
        self.lo = np.asarray(lo, float)
        self.h = float(voxel)
        self.n = np.ceil((np.asarray(hi, float) - self.lo) / self.h).astype(int) + 1
        self.d = np.full(self.n, BIG, np.float32)
        self.lab = np.zeros(self.n, np.int16)
        self.names = ["none"]
        self.log = []

    # -- bookkeeping
    def _label(self, name):
        if name not in self.names:
            self.names.append(name)
        return self.names.index(name)

    def _box(self, lo, hi):
        i0 = np.clip(np.floor((np.asarray(lo) - self.lo) / self.h).astype(int), 0, self.n - 1)
        i1 = np.clip(np.ceil((np.asarray(hi) - self.lo) / self.h).astype(int) + 1, 0, self.n)
        return tuple(slice(a, b) for a, b in zip(i0, i1))

    def _points(self, sl):
        ax = [self.lo[i] + self.h * np.arange(s.start, s.stop) for i, s in enumerate(sl)]
        g = np.meshgrid(*ax, indexing="ij")
        return np.stack([x.ravel() for x in g], 1), g[0].shape

    def apply(self, name, fn, lo, hi, k=0.05, mode="add"):
        """Add (smooth union) or carve (smooth subtraction) the field fn(P) inside the box lo..hi."""
        pad = k + 3 * self.h
        sl = self._box(np.asarray(lo) - pad, np.asarray(hi) + pad)
        if any(s.stop <= s.start for s in sl):
            return
        P, shape = self._points(sl)
        b = fn(P).reshape(shape).astype(np.float32)
        a = self.d[sl]
        if mode == "add":
            hh = np.clip(k - np.abs(a - b), 0, None) / max(k, 1e-9)
            new = np.minimum(a, b) - hh * hh * k * 0.25
            win = b < a
            self.lab[sl][win] = self._label(name)
        else:  # carve: max(a, -b) smoothed
            hh = np.clip(k - np.abs(-b - a), 0, None) / max(k, 1e-9)
            new = np.maximum(a, -b) + hh * hh * k * 0.25
        self.d[sl] = np.minimum(new, BIG)
        self.log.append((mode, name))

    # -- masses
    def ball(self, name, c, r, k=0.05, mode="add"):
        c = np.asarray(c, float)
        self.apply(name, lambda P: _norm(P - c) - r, c - r, c + r, k, mode)

    def ellipsoid(self, name, c, radii, axes=None, k=0.05, mode="add"):
        c = np.asarray(c, float)
        R = max(radii)
        self.apply(name, lambda P: sd_ellipsoid(P, c, radii, axes), c - R, c + R, k, mode)

    def cone(self, name, a, b, r1, r2, k=0.05, mode="add"):
        a, b = np.asarray(a, float), np.asarray(b, float)
        R = max(r1, r2)
        lo, hi = np.minimum(a, b) - R, np.maximum(a, b) + R
        self.apply(name, lambda P: sd_round_cone(P, a, b, r1, r2), lo, hi, k, mode)

    def tube(self, name, pts, radii, k=0.05, n=None, mode="add", inner_k=0.0):
        """A tapered tube along a smooth curve through pts (radius per point, interpolated).
        The segments are joined exactly (inner_k 0) and the whole tube is blended with k."""
        pts = np.asarray(pts, float)
        radii = np.asarray(radii, float)
        n = n or max(8, 4 * len(pts))
        C = catmull(pts, n)
        s = np.r_[0, np.cumsum(_norm(np.diff(pts, axis=0)))]
        sc = np.r_[0, np.cumsum(_norm(np.diff(C, axis=0)))]
        R = np.interp(sc / sc[-1] * s[-1], s, radii)
        Rm = R.max()
        lo, hi = C.min(0) - Rm, C.max(0) + Rm

        def fn(P):
            d = np.full(len(P), BIG)
            for i in range(len(C) - 1):
                di = sd_round_cone(P, C[i], C[i + 1], R[i], R[i + 1])
                if inner_k > 0:
                    hh = np.clip(inner_k - np.abs(d - di), 0, None) / inner_k
                    d = np.minimum(d, di) - hh * hh * inner_k * 0.25
                else:
                    d = np.minimum(d, di)
            return d
        self.apply(name, fn, lo, hi, k, mode)
        return C, R

    def stations(self, name, centres, half_w, half_h, half_l=None, k=0.15, up=(0, 0, 1.0)):
        """A body as overlapping ellipsoids along a spine (like metaballs): the torso, a tail, a neck
        whose cross-section is not round. Each station is an ellipsoid oriented along the spine."""
        C = np.asarray(centres, float)
        for i in range(len(C)):
            fwd = C[min(i + 1, len(C) - 1)] - C[max(i - 1, 0)]
            gap = _norm(fwd) / (2 if 0 < i < len(C) - 1 else 1)
            L = half_l[i] if half_l is not None else max(gap * 1.1, min(half_w[i], half_h[i]))
            self.ellipsoid(name, C[i], (half_w[i], L, half_h[i]), frame(fwd, up), k)

    # -- base body from outlines (visual hull)
    def hull(self, masks, project):
        """Carve the field by outlines: masks is a list of 2D bool arrays, project(i, P) gives the
        pixel (row, col) float coordinates of world points P in mask i. A voxel outside any outline
        becomes empty. Use it to clip a blocked-in body to the sheet, or alone (fill first) as the
        sheet's visual hull."""
        idx = np.argwhere(self.d < 0.1)
        P = self.lo + idx * self.h
        keep = np.ones(len(P), bool)
        for i, m in enumerate(masks):
            rc = project(i, P)
            r = np.clip(np.round(rc[:, 0]).astype(int), 0, m.shape[0] - 1)
            c = np.clip(np.round(rc[:, 1]).astype(int), 0, m.shape[1] - 1)
            keep &= m[r, c]
        out = idx[~keep]
        self.d[tuple(out.T)] = np.maximum(self.d[tuple(out.T)], self.h)

    def outline_trim(self, sdfs, project, k=0.05, margin=0.0, depth=None):
        """Soft version of hull(): shave the clay wherever it pokes outside the sheet's outlines.

        sdfs: list of 2D signed distance images in metres (negative inside the drawing).
        project(i, P) -> (row, col) float pixel coords of world points P in image i.
        Each outline is extruded along its view axis and carved with a smooth max (k), so the cut
        edge stays rounded. depth (metres) limits how deep a cut may go: clay further outside than
        that is left alone, because that is a trace error, not a bulge (a cut that deep would leave
        a flat wall). Returns how many voxels moved."""
        from scipy.ndimage import map_coordinates
        idx = np.argwhere(self.d < k + self.h)
        P = self.lo + idx * self.h
        out = np.full(len(P), -BIG, np.float32)
        for i, sd in enumerate(sdfs):
            rc = project(i, P)
            v = map_coordinates(sd, [rc[:, 0], rc[:, 1]], order=1, mode="nearest") - margin
            if depth is not None:
                v = np.where(v > depth, -BIG, v)
            out = np.maximum(out, v)
        a = self.d[tuple(idx.T)]
        hh = np.clip(k - np.abs(out - a), 0, None) / max(k, 1e-9)
        new = np.maximum(a, out) + hh * hh * k * 0.25
        moved = int((new > a + 1e-6).sum())
        self.d[tuple(idx.T)] = new
        self.log.append(("trim", "outline"))
        return moved

    def fill(self, name="hull"):
        self.d[:] = -BIG
        self.lab[:] = self._label(name)

    # -- the skin
    def mesh(self, step=1, min_part=400):
        from skimage import measure
        d = self.d[::step, ::step, ::step]
        V, F, N, _ = measure.marching_cubes(d, 0.0, spacing=(self.h * step,) * 3, allow_degenerate=False)
        idx = np.clip(np.round(V / (self.h * step)).astype(int), 0, np.array(d.shape) - 1)
        lab = self.lab[::step, ::step, ::step][tuple(idx.T)]
        V = V + self.lo
        # drop crumbs: islands a carve or trim left floating (keep pieces of at least min_part verts)
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        n = len(V)
        e = np.r_[F[:, 0], F[:, 1], F[:, 2]], np.r_[F[:, 1], F[:, 2], F[:, 0]]
        _, comp = connected_components(coo_matrix((np.ones(len(e[0])), e), shape=(n, n)), directed=False)
        size = np.bincount(comp)
        keepv = size[comp] >= min_part
        if not keepv.all():
            remap = np.cumsum(keepv) - 1
            F = remap[F[keepv[F].all(1)]]
            V, lab = V[keepv], lab[keepv]
        # inside is negative, so marching cubes' winding already faces outward (checked by volume sign)
        return V, F, lab

    def names_of(self, lab):
        return [self.names[i] for i in lab]


def to_blender(name, V, F, coll=None, smooth=True, uv=None):
    """One Blender mesh object from vertices and triangles."""
    import bpy
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", np.asarray(V, np.float32).ravel())
    me.loops.add(F.size)
    me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    if smooth:
        me.shade_smooth()
    if uv is not None:
        lay = me.uv_layers.new(name="UVMap")
        lay.data.foreach_set("uv", np.asarray(uv, np.float32)[F.ravel()].ravel())
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    return ob
