"""Camera tune-up from the photos themselves, for the inside detail eye.

The turnaround eye solves its cameras from a handful of hand-marked landmarks, which is enough for
outlines (a few pixels off barely moves an outline) but not for depth from matching: between
photos about 25 degrees apart, one pixel of camera error moves a matched depth by about 1/300 of
the camera distance, so the landmark misses (2 to 14 px on the lion) put every matched depth
centimetres off, all the same way.

This module sharpens the cameras with many automatic matches instead:

1. **Corner points** in each photo (strong texture in two directions, spread out over the subject).
2. **Matches between neighbouring photos**: each point is looked for in the neighbour near where
   the guide shape (the carved shape) says it should be, by patch correlation; a match is kept only
   if it is clearly the best in its window and matching back from the neighbour lands where it
   started (within 1.5 px).
3. **Bundle tune-up**: all cameras (and the shared lens, if asked) are moved together so each
   matched pair's two rays meet: the pair is triangulated and its reprojection miss in both photos
   is minimised (Levenberg-Marquardt, robust weights), with a gentle pull back to the solved
   cameras so the whole set can't drift, turn or shrink.

    from openblendeye import cam_tune
    pairs = cam_tune.match_pairs(views, guide)
    cams, lens, rep = cam_tune.tune(views, pairs)

`views` are inside.Photo objects; the result is new 6-number cameras (az, el, roll, dist, sx, sy)
in the same world, and a report with the median miss before and after.
"""

import math
from dataclasses import dataclass, field

import numpy as np

from . import inside


def gray(rgb):
    return inside.luminance(rgb)


def corner_points(view, n=900, spacing=7, half=5):
    """Pixels with strong texture in two directions (Shi-Tomasi), at least `spacing` apart, inside
    the subject and away from its edge and from ignored areas."""
    g = gray(view.rgb)
    gx = np.zeros_like(g)
    gy = np.zeros_like(g)
    gx[:, 1:-1] = (g[:, 2:] - g[:, :-2]) / 2
    gy[1:-1] = (g[2:] - g[:-2]) / 2
    sxx = inside.blur(gx * gx, 1.5)
    syy = inside.blur(gy * gy, 1.5)
    sxy = inside.blur(gx * gy, 1.5)
    tr = sxx + syy
    det = sxx * syy - sxy * sxy
    lam = tr / 2 - np.sqrt(np.maximum(tr * tr / 4 - det, 0))
    ok = view.mask.copy()
    if view.ignore is not None:
        ok &= ~view.ignore
    # keep away from the outline (patches there mix in the backdrop)
    edge = inside.blur(ok.astype(float), 3.0) > 0.98
    m = half + 2
    edge[:m] = edge[-m:] = False
    edge[:, :m] = edge[:, -m:] = False
    score = np.where(edge, lam, 0)
    # strongest in each spacing x spacing cell
    H, W = score.shape
    hh, ww = H // spacing, W // spacing
    cells = score[: hh * spacing, : ww * spacing].reshape(hh, spacing, ww, spacing).transpose(0, 2, 1, 3)
    cells = cells.reshape(hh, ww, -1)
    k = cells.argmax(-1)
    best = cells.max(-1)
    yy, xx = np.mgrid[0:hh, 0:ww]
    py = yy * spacing + k // spacing
    px = xx * spacing + k % spacing
    sel = best > 0
    pts, val = np.stack([px[sel], py[sel]], 1), best[sel]
    if len(val) == 0:
        return pts
    thr = np.percentile(val, 40)
    keep = val > max(thr, 1e-6)
    pts, val = pts[keep], val[keep]
    order = np.argsort(-val)[:n]
    return pts[order]


def _patches(img, pts, half):
    s = 2 * half + 1
    oy, ox = np.mgrid[-half:half + 1, -half:half + 1]
    ys = np.clip(pts[:, 1, None, None] + oy, 0, img.shape[0] - 1)
    xs = np.clip(pts[:, 0, None, None] + ox, 0, img.shape[1] - 1)
    return img[ys, xs].reshape(len(pts), s * s)


def _search(img_a, pa, img_b, pb, half, rad, chunk=64):
    """For each patch at pa in img_a, correlation with every patch within rad of pb in img_b.
    Returns ncc (n, 2rad+1, 2rad+1)."""
    n = len(pa)
    A = _patches(img_a, pa, half)
    A = A - A.mean(1, keepdims=True)
    A /= np.maximum(np.linalg.norm(A, axis=1, keepdims=True), 1e-9)
    s = 2 * rad + 1
    out = np.full((n, s, s), -1.0)
    oy, ox = np.mgrid[-rad:rad + 1, -rad:rad + 1]
    for a in range(0, n, chunk):
        b = min(n, a + chunk)
        cy = pb[a:b, 1, None, None] + oy                      # (c, s, s) centres
        cx = pb[a:b, 0, None, None] + ox
        ky, kx = np.mgrid[-half:half + 1, -half:half + 1]
        Y = np.clip(cy[..., None, None] + ky, 0, img_b.shape[0] - 1)
        X = np.clip(cx[..., None, None] + kx, 0, img_b.shape[1] - 1)
        B = img_b[Y, X].reshape(b - a, s, s, -1)
        B = B - B.mean(-1, keepdims=True)
        B /= np.maximum(np.linalg.norm(B, axis=-1, keepdims=True), 1e-9)
        out[a:b] = np.einsum("nk,nijk->nij", A[a:b], B)
    return out


def _peak(ncc, excl=3):
    """Best position, its value, the best value outside excl of it, and a sub-pixel offset."""
    n, s, _ = ncc.shape
    flat = ncc.reshape(n, -1)
    k = flat.argmax(1)
    iy, ix = k // s, k % s
    best = flat[np.arange(n), k]
    yy, xx = np.mgrid[0:s, 0:s]
    far = (np.abs(yy[None] - iy[:, None, None]) > excl) | (np.abs(xx[None] - ix[:, None, None]) > excl)
    second = np.where(far, ncc, -1).reshape(n, -1).max(1)

    def sub(c, l, r):
        den = l - 2 * c + r
        return np.where(np.abs(den) > 1e-9, 0.5 * (l - r) / den, 0.0).clip(-0.5, 0.5)
    iyc, ixc = iy.clip(1, s - 2), ix.clip(1, s - 2)
    c = ncc[np.arange(n), iyc, ixc]
    dx = sub(c, ncc[np.arange(n), iyc, ixc - 1], ncc[np.arange(n), iyc, ixc + 1])
    dy = sub(c, ncc[np.arange(n), iyc - 1, ixc], ncc[np.arange(n), iyc + 1, ixc])
    dx = np.where((ix > 0) & (ix < s - 1), dx, 0.0)
    dy = np.where((iy > 0) & (iy < s - 1), dy, 0.0)
    return iy, ix, best, second, dx, dy


@dataclass
class Pairs:
    """Matched pixels between photo pairs: list of (i, j, px_i (n, 2), px_j (n, 2))."""
    items: list = field(default_factory=list)

    @property
    def count(self):
        return sum(len(a) for _, _, a, _ in self.items)


def match_pair(vi, vj, guide, n=900, half=5, rad=20, min_ncc=0.85, min_gap=0.04, back=1.5):
    """Matches from photo vi to vj, predicted by the guide shape and found by patch correlation."""
    gi, gj = gray(vi.rgb), gray(vj.rgb)
    pts = corner_points(vi, n=n, half=half)
    if len(pts) == 0:
        return np.zeros((0, 2)), np.zeros((0, 2))
    C, d = vi.rays(pts + 0.5)
    z, _, _, _ = guide.cast(C, d)
    ok = np.isfinite(z)
    pts, z, d = pts[ok], z[ok], d[ok]
    xy, zc = vj.project(C + d * z[:, None])
    pj = np.round(xy - 0.5).astype(int)
    H, W = gj.shape
    ok = (pj[:, 0] > rad + half) & (pj[:, 1] > rad + half) & (pj[:, 0] < W - rad - half - 1) & \
         (pj[:, 1] < H - rad - half - 1) & (zc > 0)
    pts, pj = pts[ok], pj[ok]
    if len(pts) == 0:
        return np.zeros((0, 2)), np.zeros((0, 2))
    ncc = _search(gi, pts, gj, pj, half, rad)
    iy, ix, best, second, dx, dy = _peak(ncc)
    hit = pj + np.stack([ix - rad, iy - rad], 1)
    good = (best >= min_ncc) & (best - second >= min_gap) & (ix > 0) & (iy > 0) & (ix < 2 * rad) & (iy < 2 * rad)
    hj = hit[good]
    if len(hj) == 0:
        return np.zeros((0, 2)), np.zeros((0, 2))
    inside_j = vj.mask[hj[:, 1], hj[:, 0]]
    if vj.ignore is not None:
        inside_j &= ~vj.ignore[hj[:, 1], hj[:, 0]]
    # match back from j: must land where it started
    r2 = 3
    ncc2 = _search(gj, hj, gi, pts[good], half, r2)
    by, bx, b2, _, bdx, bdy = _peak(ncc2, excl=1)
    backx = bx - r2 + bdx
    backy = by - r2 + bdy
    ret = (np.hypot(backx, backy) <= back) & inside_j
    a = pts[good][ret].astype(float) + 0.5
    b = hit[good][ret].astype(float) + 0.5 + np.stack([dx[good][ret], dy[good][ret]], 1)
    return a, b


def match_pairs(views, guide, k=2, log=print, **kw):
    """Matches between each photo and its k nearest neighbours round the turn (each pair once)."""
    out = Pairs()
    done = set()
    for i in range(len(views)):
        for j in inside.neighbours(views, i, k=k):
            key = (min(i, j), max(i, j))
            if key in done:
                continue
            done.add(key)
            a, b = match_pair(views[key[0]], views[key[1]], guide, **kw)
            out.items.append((key[0], key[1], a, b))
            if log:
                log(f"  {views[key[0]].name} - {views[key[1]].name}: {len(a)} matches")
    return out


def _cam_view(v, cam, lens):
    return inside.Photo(v.name, v.rgb, v.mask, np.asarray(cam, float), lens, v.pan, v.ignore, v.turn)


def _midpoint(C1, d1, C2, d2):
    """Closest point between two rays (per row), and its depth along each."""
    w = C1 - C2
    a = (d1 * d1).sum(-1)
    b = (d1 * d2).sum(-1)
    c = (d2 * d2).sum(-1)
    d = (d1 * w).sum(-1)
    e = (d2 * w).sum(-1)
    den = np.maximum(a * c - b * b, 1e-12)
    t1 = (b * e - c * d) / den
    t2 = (a * e - b * d) / den
    return 0.5 * (C1 + d1 * t1[:, None] + C2 + d2 * t2[:, None]), t1, t2


def residuals(views, pairs, cams, lens):
    """Reprojection misses (px) of every triangulated pair in both photos, (n, 4)."""
    out = []
    for i, j, a, b in pairs.items:
        if len(a) == 0:
            continue
        vi, vj = _cam_view(views[i], cams[i], lens), _cam_view(views[j], cams[j], lens)
        Ci, di = vi.rays(a)
        Cj, dj = vj.rays(b)
        X, t1, t2 = _midpoint(np.broadcast_to(Ci, di.shape), di, np.broadcast_to(Cj, dj.shape), dj)
        xi, _ = vi.project(X)
        xj, _ = vj.project(X)
        r = np.concatenate([xi - a, xj - b], 1)
        r[(t1 <= 0) | (t2 <= 0)] = 50.0
        out.append(r)
    return np.concatenate(out) if out else np.zeros((0, 4))


@dataclass
class TuneReport:
    before_px: float
    after_px: float
    before_p90: float
    after_p90: float
    matches: int
    lens_before: float
    lens_after: float
    moves: dict

    def lines(self):
        out = [f"camera tune-up: {self.matches} matches between neighbouring photos; median miss "
               f"{self.before_px:.2f} px before, {self.after_px:.2f} px after (90% within {self.before_p90:.1f} px "
               f"before, {self.after_p90:.1f} px after); lens {self.lens_before:.1f} mm -> {self.lens_after:.1f} mm"]
        for k, (dang, ddist, dshift) in self.moves.items():
            out.append(f"  {k}: turned {dang:.2f} deg, distance {ddist:+.2%}, framing {dshift:.4f}")
        return out


def tune(views, pairs, iters=12, fit_lens=False, prior=(0.5, 0.5, 0.5, 0.01, 0.004, 0.004), prior_lens=0.05,
         huber=1.5, pull=3.0, log=print):
    """Move all cameras (and the lens) together so matched pairs meet. prior: how far each of the
    6 camera numbers may wander before the pull back counts as much as 3 px of miss (with pull=3) (degrees,
    degrees, degrees, share of distance, shift, shift). Returns (cams, lens, report)."""
    n = len(views)
    cam0 = np.array([v.cam for v in views], float)
    lens0 = float(views[0].lens)
    sig = np.array(prior, float)
    npar = n * 6 + (1 if fit_lens else 0)

    def unpack(p):
        cams = cam0 + p[: n * 6].reshape(n, 6) * sig * np.array([1, 1, 1, cam0[:, 3].mean(), 1, 1])
        lens = lens0 * (1 + p[-1] * prior_lens) if fit_lens else lens0
        return cams, lens

    def res(p, w=None):
        cams, lens = unpack(p)
        r = residuals(views, pairs, cams, lens).ravel()
        if w is not None:
            r = r * w
        # the pull back: one unit of each scaled number costs as much as 3 px of one match. Matches
        # between two photos fix how those two sit relative to each other but not how far apart they
        # are, so on a ring of photos the pull is what holds the size and place of the whole set
        # (and so the outlines the model was fitted to); too weak a pull lets the set drift
        return np.concatenate([r, p * pull])

    p = np.zeros(npar)
    r0 = residuals(views, pairs, cam0, lens0)
    e0 = np.linalg.norm(r0.reshape(-1, 2), axis=1)
    lam = 1e-2
    for it in range(iters):
        rr = residuals(views, pairs, *unpack(p)).reshape(-1, 2)
        e = np.linalg.norm(rr, axis=1)
        s = max(huber, 1.4826 * np.median(e))
        wpt = np.sqrt(np.minimum(1.0, s / np.maximum(e, 1e-9)))
        w = np.repeat(wpt, 2)
        f0 = res(p, w)
        J = np.empty((len(f0), npar))
        h = 1e-3
        for k in range(npar):
            q = p.copy()
            q[k] += h
            J[:, k] = (res(q, w) - f0) / h
        A = J.T @ J
        g = J.T @ f0
        cost = f0 @ f0
        improved = False
        for _ in range(8):
            step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), -g)
            f1 = res(p + step, w)
            if f1 @ f1 < cost:
                p = p + step
                lam = max(lam / 3, 1e-6)
                improved = True
                break
            lam *= 4
        if log:
            rr = residuals(views, pairs, *unpack(p)).reshape(-1, 2)
            log(f"  round {it + 1}: median miss {np.median(np.linalg.norm(rr, axis=1)):.2f} px")
        if not improved or np.abs(step).max() < 1e-4:
            break
    cams, lens = unpack(p)
    r1 = residuals(views, pairs, cams, lens)
    e1 = np.linalg.norm(r1.reshape(-1, 2), axis=1)
    moves = {}
    for i, v in enumerate(views):
        d = cams[i] - cam0[i]
        moves[v.name] = (float(np.linalg.norm(d[:3])), float(d[3] / cam0[i, 3]), float(np.hypot(d[4], d[5])))
    rep = TuneReport(float(np.median(e0)), float(np.median(e1)), float(np.percentile(e0, 90)),
                     float(np.percentile(e1, 90)), pairs.count, lens0, float(lens), moves)
    return cams, lens, rep


def apply(views, cams, lens):
    """Copies of the photos with the tuned cameras."""
    return [_cam_view(v, c, lens) for v, c in zip(views, cams)]
