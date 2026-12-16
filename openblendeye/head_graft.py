"""Graft a sheet-built head onto a clay body (build log step 42).

A head traced from a close-up sheet (models/sheet_head.py) has the sheet's outline, its deep snout,
its brow, crown plates, frills and teeth, and a picked palette. A clay body (models/clay_dragon.py)
has one melted skin with muscles and big scales, but its head was blocked from a few dozen pixels of
the turnaround and came out small and plain. A studio would not model the head twice: it would bring
the finished head in, line it up on the body's blueprint and blend the neck.

This tool does that for an agent:

1. place: a similarity transform (scale, nose-down pitch, translation) that puts the head's eye on
   the body sheet's eye. The scale and pitch are fitted to the body sheet's own head outline (side
   view), so the head has the sheet's size against the body, not the close-up sheet's.
2. into the clay: the head's skull and jaw meshes become signed distance fields and are added to the
   body's clay, cut off behind the jaw by a plane, so the body's neck melts into the back of the head
   (one skin, no seam). Signs come from the nearest face's normal, cleaned by filling holes.
3. relief and paint: after the clay is meshed, every head vertex is pulled onto the original head's
   surface (its shingle scales and ridges, finer than the clay voxels) and takes the original paint
   (per-vertex colour), with a weight that fades to nothing across the cut, so the body's own scales
   and paint take over down the neck.
4. parts: horns, crown plates, frills, teeth, eyes, lids and mouth go on as they are, moved by the
   same transform, with their own painted colours.
"""

import math

import numpy as np

SKIN = ("Head_Skull", "Head_Jaw")


def rot_x(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    # positive: the nose (-Y) turns down
    return np.array(((1.0, 0, 0), (0, c, -s), (0, s, c)))


class Graft:
    def __init__(self, npz, k, pitch, src_eye, dst_eye, cut_point, cut_normal):
        """cut_point / cut_normal: a plane in the SOURCE frame; skin beyond it (along the normal) is
        dropped (the head's own neck), so the body's neck takes over there."""
        self.d = np.load(npz)
        self.k = float(k)
        self.R = rot_x(pitch)
        self.src = np.asarray(src_eye, float)
        self.dst = np.asarray(dst_eye, float)
        n = self.R @ np.asarray(cut_normal, float)
        self.cn = n / np.linalg.norm(n)
        self.cp = self.T(np.asarray(cut_point, float)[None])[0]
        self._trees = {}

    def T(self, P):
        return self.dst + self.k * (np.asarray(P, float) - self.src) @ self.R.T

    def mesh(self, name):
        return self.T(self.d[name + "__V"]), self.d[name + "__F"]

    def names(self):
        return sorted({k.split("__")[0] for k in self.d.files})

    def beyond(self, P):
        """signed distance past the cut plane (positive: the head's own neck, dropped)"""
        return (np.asarray(P) - self.cp) @ self.cn

    # -- distance to the head's skin
    def tree(self, name):
        if name not in self._trees:
            from mathutils.bvhtree import BVHTree
            V, F = self.mesh(name)
            self._trees[name] = (BVHTree.FromPolygons(V.tolist(), F.tolist(), epsilon=0.0), V, F)
        return self._trees[name]

    def nearest(self, name, P, limit=None):
        """nearest point, face index, distance and face normal for each point (dist inf past limit)"""
        from mathutils import Vector
        tr = self.tree(name)[0]
        n = len(P)
        loc = np.zeros((n, 3))
        nrm = np.zeros((n, 3))
        idx = np.full(n, -1, np.int64)
        dist = np.full(n, np.inf)
        for i, p in enumerate(P):
            r = tr.find_nearest(Vector(p)) if limit is None else tr.find_nearest(Vector(p), limit)
            if r[0] is None:
                continue
            loc[i] = r[0]
            nrm[i] = r[1]
            idx[i] = r[2]
            dist[i] = r[3]
        return loc, idx, dist, nrm

    def sdf(self, name, P):
        loc, idx, dist, nrm = self.nearest(name, P)
        s = np.sign(np.einsum("ij,ij->i", P - loc, nrm))
        s[s == 0] = 1
        return dist * s

    def add_to_clay(self, clay, name, label, k=0.01):
        """Add one skin mesh as clay (inside the cut). Signs are cleaned on the voxel grid: holes
        inside the head filled, specks outside it dropped."""
        from scipy import ndimage
        V, F = self.mesh(name)
        V = V[self.beyond(V) < 0.05]
        lo, hi = V.min(0), V.max(0)
        pad = k + 3 * clay.h                 # the same box clay.apply() will ask for
        sl = clay._box(lo - pad, hi + pad)
        P, shape = clay._points(sl)
        d = self.sdf(name, P).reshape(shape)
        inside = d < 0
        inside = ndimage.binary_fill_holes(inside)
        lab, nlab = ndimage.label(inside)
        if nlab > 1:
            sizes = ndimage.sum(inside, lab, range(1, nlab + 1))
            inside = lab == (1 + int(np.argmax(sizes)))
        d = np.where(inside, -np.abs(d), np.abs(d))
        d = np.maximum(d, self.beyond(P).reshape(shape))     # drop the head's own neck
        D = d.ravel()
        cache = {"P": P, "D": D}

        def fn(Q):
            if Q.shape == cache["P"].shape and np.allclose(Q[:: 997], cache["P"][:: 997]):
                return cache["D"]
            return np.maximum(self.sdf(name, Q), self.beyond(Q))
        clay.apply(label, fn, lo, hi, k, "add")
        return int(inside.sum())

    # -- after meshing
    def relief_and_paint(self, V, near_labels, band=0.035, fade=0.08, relief=None):
        """Pull vertices onto the head's skin and take its paint. near_labels: bool per vertex (the
        head's clay and the neck next to it). relief: optional fn(points) -> 0..1, how far each vertex
        is pulled (1 = the source head's full shingle relief, 0 = the clay's smooth voxel surface); the
        paint is taken in full either way. Returns new V, colour (n, 3) and weight (n,)."""
        n = len(V)
        w = np.zeros(n)
        col = np.zeros((n, 3))
        Vn = V.copy()
        cand = np.where(near_labels & (self.beyond(V) < 0.02))[0]
        best = np.full(len(cand), np.inf)
        for name in SKIN:
            loc, idx, dist, _ = self.nearest(name, V[cand], limit=band)
            ok = dist < best
            if not ok.any():
                continue
            Vs, Fs = self.mesh(name)
            pc = self.d[name + "__paint"]
            tri = Fs[np.maximum(idx, 0)]
            # barycentric paint at the nearest point
            a, b, c = Vs[tri[:, 0]], Vs[tri[:, 1]], Vs[tri[:, 2]]
            v0, v1, v2 = b - a, c - a, loc - a
            d00 = (v0 * v0).sum(1)
            d01 = (v0 * v1).sum(1)
            d11 = (v1 * v1).sum(1)
            d20 = (v2 * v0).sum(1)
            d21 = (v2 * v1).sum(1)
            den = np.maximum(d00 * d11 - d01 * d01, 1e-12)
            bv = (d11 * d20 - d01 * d21) / den
            bw = (d00 * d21 - d01 * d20) / den
            bu = 1 - bv - bw
            pcol = pc[tri[:, 0]] * bu[:, None] + pc[tri[:, 1]] * bv[:, None] + pc[tri[:, 2]] * bw[:, None]
            sel = cand[ok]
            Vn[sel] = loc[ok]
            col[sel] = np.clip(pcol[ok], 0, 1)
            best[ok] = dist[ok]
        got = np.isfinite(best)
        # weight: full on the head, fading across the cut and with distance from the head's skin
        t = np.clip(-self.beyond(V[cand]) / fade, 0, 1)
        t = t * t * (3 - 2 * t)
        dd = np.clip(1 - (best - band * 0.4) / (band * 0.6), 0, 1)
        w[cand] = np.where(got, t * dd, 0)
        pull = w.copy()
        if relief is not None and len(cand):
            pull[cand] *= np.clip(relief(V[cand]), 0, 1)
        Vout = V + (Vn - V) * pull[:, None]
        return Vout, col, w

    def parts(self, skip=SKIN, drop_beyond=0.0, frill_scale=1.0, frill_x=0.4, frill_of=("Head_Spikes",)):
        """name -> (V, F, paint (n,3) or None, base colour) for every other mesh, placed. Pieces
        (connected parts) whose root lies past the cut by more than drop_beyond are left out: the
        head's own neck spikes, which would stand off the body's differently curved neck."""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        out = {}
        for nm in self.names():
            if nm in skip:
                continue
            V, F = self.mesh(nm)
            p = self.d[nm + "__paint"]
            if len(F):
                n = len(V)
                e = np.r_[F[:, 0], F[:, 1], F[:, 2]], np.r_[F[:, 1], F[:, 2], F[:, 0]]
                nc, lab = connected_components(coo_matrix((np.ones(len(e[0])), e), shape=(n, n)), directed=False)
                b = self.beyond(V)
                keep_c = np.array([b[lab == c].min() <= drop_beyond for c in range(nc)])
                kv = keep_c[lab]
                if not kv.all():
                    remap = np.cumsum(kv) - 1
                    F = remap[F[kv[F].all(1)]]
                    V, p = V[kv].copy(), p[kv]
                if not len(V):
                    continue
                if frill_scale != 1.0 and nm in frill_of:
                    # cheek frills (pieces whose middle sits far out to the side in the source head)
                    # shrink toward their root, the end that touches the skull
                    raw = self.d[nm + "__V"][kv] if not kv.all() else self.d[nm + "__V"]
                    lab2 = lab[kv] if not kv.all() else lab
                    _, _, dsk, _ = self.nearest("Head_Skull", V)
                    for c in np.unique(lab2):
                        m = lab2 == c
                        if abs(raw[m, 0].mean()) < frill_x:
                            continue
                        root = V[m][dsk[m] <= np.percentile(dsk[m], 8)].mean(0)
                        V[m] = root + (V[m] - root) * frill_scale
            out[nm] = (V, F, p if np.abs(p).sum() > 0 else None, tuple(self.d[nm + "__base"]))
        return out
