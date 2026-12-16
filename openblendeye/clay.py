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

    # -- hard edges: the bony planes a smooth union can't make
    def chisel(self, p, normal, radius, k=0.006, only=None):
        """Slice the clay flat: remove everything beyond the plane through p (normal points out of the
        new facet), inside a disc of radius around p (a facet with its own edge all round: use it to skim tops,
        and prefer polytope() where planes must meet each other). A small k leaves a crisp edge where the facet
        meets the round form, the way a sculptor planes a skull, a snout or a brow with a flat tool.
        Skim the plane over the tops of a form and the facet's outline is the cut itself, not the ball.
        only: label names the cut may touch (others keep their clay)."""
        p = np.asarray(p, float)
        n = np.asarray(normal, float)
        n = n / np.linalg.norm(n)
        pad = k + 3 * self.h
        sl = self._box(p - radius - pad, p + radius + pad)
        if any(s.stop <= s.start for s in sl):
            return 0
        P, shape = self._points(sl)
        # flat in the middle, then the cut bends away from the skin toward the rim (a paraboloid),
        # so it fades out instead of leaving a step where the ball ends
        dn = (P - p) @ n
        rho = _norm((P - p) - dn[:, None] * n)
        R = np.maximum(-dn, rho - radius).reshape(shape).astype(np.float32)
        a = self.d[sl]
        hh = np.clip(k - np.abs(-R - a), 0, None) / max(k, 1e-9)
        new = np.maximum(a, -R) + hh * hh * k * 0.25
        if only is not None:
            ids = [self.names.index(o) for o in only if o in self.names]
            new = np.where(np.isin(self.lab[sl], ids), new, a)
        moved = int((new > a + 1e-6).sum())
        self.d[sl] = new
        self.log.append(("chisel", tuple(np.round(p, 2))))
        return moved

    def polytope(self, name, planes, centre, radius, round_=0.0, k=0.01, mode="add"):
        """A convex block bounded by planes [(point, outward normal), ...]: a wedge snout, a brow
        ledge, a cheekbone keel. Planes meet at real edges (round_ softens them a touch), which is
        what a skull's bony planes are; ellipsoids only ever give a blob. centre and radius bound it."""
        pts = np.array([np.asarray(q, float) for q, _ in planes])
        nrm = np.array([np.asarray(m, float) / np.linalg.norm(m) for _, m in planes])
        c = np.asarray(centre, float)

        def fn(P):
            return (np.einsum("pk,nk->pn", P, nrm) - np.einsum("nk,nk->n", pts, nrm)).max(1) - round_
        self.apply(name, fn, c - radius, c + radius, k, mode)

    def groove(self, a, b, width, k=0.004, only=None):
        """A crisp cut along a to b (a crease between bony plates, a lip line, a muscle separation):
        a thin capsule of radius width/2 carved with a small blend, so its shoulders stay sharp."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        r = width * 0.5
        sl = self._box(np.minimum(a, b) - r - k - 3 * self.h, np.maximum(a, b) + r + k + 3 * self.h)
        if any(s_.stop <= s_.start for s_ in sl):
            return
        P, shape = self._points(sl)
        ab = b - a
        t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
        G = (_norm(P - (a + t[:, None] * ab)) - r).reshape(shape).astype(np.float32)
        a0 = self.d[sl]
        hh = np.clip(k - np.abs(-G - a0), 0, None) / max(k, 1e-9)
        new = np.maximum(a0, -G) + hh * hh * k * 0.25
        if only is not None:
            ids = [self.names.index(o) for o in only if o in self.names]
            new = np.where(np.isin(self.lab[sl], ids), new, a0)
        self.d[sl] = new
        self.log.append(("groove", tuple(np.round(a, 2))))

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

    def seams(self, names, depth=0.015, width=0.03, band=0.06, pairs=None):
        """Crease the skin where two masses meet: deltoid and triceps, quad and hamstring, neck and
        chest. The smooth union melted them into one soft lump; a painter's anatomy shows each mass
        as its own form with a groove between. names: labels that take part (a boundary counts when
        both sides are in the set and differ). The groove is deepest on the boundary line and fades
        over width; only the skin band (|d| < band) moves. Returns voxels moved."""
        from scipy.ndimage import distance_transform_edt
        ids = np.array([i for i, nm in enumerate(self.names) if nm in set(names)])
        pair_ok = None
        if pairs is not None:                   # pairs(name_a, name_b) -> bool: which meetings crease
            m = len(self.names)
            pair_ok = np.zeros((m, m), bool)
            for i in range(m):
                for j in range(m):
                    pair_ok[i, j] = i != j and pairs(self.names[i], self.names[j])
        part = np.isin(self.lab, ids)
        edge = np.zeros(self.lab.shape, bool)
        for ax in range(3):
            a = np.swapaxes(self.lab, 0, ax)
            pa = np.swapaxes(part, 0, ax)
            diff = (a[1:] != a[:-1]) & pa[1:] & pa[:-1]
            if pair_ok is not None:
                diff &= pair_ok[a[1:], a[:-1]]
            e = np.swapaxes(edge, 0, ax)
            e[1:] |= diff
            e[:-1] |= diff
        near = np.abs(self.d) < band
        edge &= near
        if not edge.any():
            return 0
        dist = distance_transform_edt(~edge) * self.h
        u = np.clip(1 - dist / width, 0, None)
        f = u * u * (3 - 2 * u)                 # smoothstep: a soft valley, not a drawn line
        f[~near] = 0
        self.d += (depth * f).astype(np.float32)
        self.log.append(("seams", len(ids)))
        return int((f > 0).sum())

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
