"""Inside detail eye: check the detail inside a model's outline, not just the outline.

The outline eyes (photo_ref, turnaround) only compare silhouettes. Two models with the same
outline can still differ everywhere inside it: a flat face against a deep one, smooth flanks
against muscled ones, a lumpy mane against one with big flowing clumps. This eye looks inside
the outline with four parts:

1. **Point matcher** (`match_view`): for each spot inside the subject in one photo it finds the
   same spot in the neighbouring photos and so its real depth. The cameras are known (from the
   turnaround eye), so each candidate depth along the pixel's ray is projected into the
   neighbours and the small patch round the spot is compared there (normalised cross-correlation
   on colour, a plane sweep). The depth where the patches agree best is the spot's depth.
   Occlusion is handled by averaging the best two of up to four neighbours. Depths that don't
   agree with what the neighbouring photos measured themselves are dropped (`cross_check`). This
   gives real bumps and hollows, in the eye's own units.
2. **Depth guess** (`DepthGuess`): where matching fails (smooth, plain areas with no texture to
   match), a small monocular depth network (MiDaS v2.1 small, ONNX, runs on a CPU in well under a
   second) guesses relative depth from one photo. Its guess has no scale, so it is fitted to the
   matched depths in the same photo, pulled onto the matches nearby, and only then fills the gaps
   between matches (spots with matches all round them; far from any match a one-photo guess is not
   trusted and the spot stays unmeasured). How far it misses the matched depths it was not fitted
   to is reported, so its weight is known. Optional: without onnxruntime or the model file the eye
   runs on matched depth alone.
3. **Shading check** (`shading_check`): the model is lit to match each photo (a soft key light
   and fill, first-order spherical harmonics fitted to the photo's brightness over the model's
   normals) and its light and dark patches inside the outline are compared with the photo's.
   Both are compared as detail only (the log brightness, lightly smoothed, minus its blur), so the bronze's
   patina and the overall light matter little. This catches what depth at this distance can't:
   flat muscles, a face without its folds, ridges missing.
4. **Detail score per region** (`region_scores`): every measured spot is put in a region of the
   model (face, mane, legs, belly...) by which part of the model it lands on, and each region
   gets: how much of it was measured, the share of measured spots within the depth tolerance,
   which way the model is off (sticks out or sinks in), the shading match, and whether the model
   is flatter or bumpier than the photo. A region below the bar is named as weak.

For hair (a mane), not strand by strand: `hair_check` measures the mane's volume (depth against
the model), the size of its big clumps (the scale where light and dark blobs are strongest) and
the direction its streaks run (structure tensor), compares them with the model, and writes the
flow as 3D points with directions (`flow.json`), so Blender hair curves can later follow it.

Matching needs cameras good to about a pixel; the turnaround eye's cameras, solved from a few
hand-marked landmarks, are often a few pixels off, which puts every matched depth off the same way.
Tune them first with `cam_tune` (automatic matches between neighbouring photos).

Only numpy and Pillow, plus Blender's mathutils for ray casting; onnxruntime for the optional
depth guess. Cameras are the turnaround eye's: (azimuth, elevation, roll, distance, shift_x,
shift_y), a shared lens and pan or lens-shift framing.

    from openblendeye import inside
    model = inside.Mesh(V, F, labels, names)          # the model in the eye's world units
    guide = inside.Mesh(hull_V, hull_F)               # the carved shape: where to search
    views = [inside.Photo(name, rgb, mask, cam, lens, pan=True) ...]
    res = inside.run(views, model, guide, scale=m_per_unit, hair=("mane",))
    print("\n".join(res.report()))
"""

import json
import math
import os
import textwrap
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import turnaround as ta


# ----------------------------------------------------------------------------- small image tools

def _box(a, r, axis):
    """Box blur of radius r along one axis (edge values held)."""
    if r < 1:
        return a
    pad = [(0, 0)] * a.ndim
    pad[axis] = (r + 1, r)
    c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis)
    n = a.shape[axis]
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return (hi - lo) / (2 * r + 1)


def blur(a, sigma):
    """Near-Gaussian blur (three box passes per axis)."""
    if sigma <= 0:
        return a
    r = max(1, int(round(math.sqrt(12 * sigma * sigma / 3 + 1) / 2 - 0.5)))
    for _ in range(3):
        a = _box(_box(a, r, 0), r, 1)
    return a


def masked_blur(a, m, sigma):
    """Blur of a counting only pixels in mask m (normalised convolution)."""
    m = m.astype(float)
    return blur(np.where(m > 0, a, 0.0), sigma) / np.maximum(blur(m, sigma), 1e-6)


def luminance(rgb):
    rgb = np.asarray(rgb, float)
    if rgb.max() > 1.5:
        rgb = rgb / 255.0
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def bilinear(img, x, y):
    """Sample img (H, W, C) at float pixel centres x, y (any shape); returns (..., C)."""
    H, W = img.shape[:2]
    x = np.clip(x - 0.5, 0, W - 1.0001)
    y = np.clip(y - 0.5, 0, H - 1.0001)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    a, b = img[y0, x0], img[y0, x0 + 1]
    c, d = img[y0 + 1, x0], img[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def colormap(t):
    """t in [0, 1] to a blue-cyan-green-yellow-red ramp (n, 3) uint8."""
    t = np.clip(np.asarray(t, float), 0, 1)
    stops = np.array([[48, 18, 120], [40, 120, 230], [30, 200, 200], [120, 220, 70], [250, 200, 40], [220, 40, 30]])
    x = t * (len(stops) - 1)
    i = np.minimum(np.floor(x).astype(int), len(stops) - 2)
    f = (x - i)[..., None]
    return (stops[i] * (1 - f) + stops[i + 1] * f).astype(np.uint8)


def diverging(t):
    """t in [-1, 1]: blue (model sinks in) - white - red (model sticks out)."""
    t = np.clip(np.asarray(t, float), -1, 1)[..., None]
    white = np.array([245, 245, 245])
    red, blue = np.array([215, 40, 35]), np.array([35, 90, 220])
    return np.where(t > 0, white * (1 - t) + red * t, white * (1 + t) - blue * t).astype(np.uint8)


def _font(sz):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, sz)
    return ImageFont.load_default()


# ----------------------------------------------------------------------------- cameras and meshes

@dataclass
class Photo:
    """One photo with its solved camera. rgb (H, W, 3) uint8; mask (H, W) bool = the subject;
    ignore (H, W) bool = pixels to leave out (a pedestal); cam = the turnaround eye's 6 numbers."""
    name: str
    rgb: np.ndarray
    mask: np.ndarray
    cam: np.ndarray
    lens: float
    pan: bool = True
    ignore: np.ndarray = None
    turn: float = None          # where the camera stood round the subject (degrees), for neighbours

    @property
    def size(self):
        return (self.rgb.shape[1], self.rgb.shape[0])

    def rays(self, px):
        """Camera centre and, per pixel, a direction d such that C + d * z is the point at
        camera depth z (distance along the view axis)."""
        w, h = self.size
        big = max(w, h)
        f = self.lens / 36.0 * big
        C, R, sx, sy = ta.camera_pose(self.cam, self.pan)
        px = np.asarray(px, float)
        xc = (px[..., 0] - w / 2 + sx * big) / f
        yc = -(px[..., 1] - h / 2 - sy * big) / f
        d = np.stack([xc, yc, -np.ones_like(xc)], -1) @ R.T
        return C, d

    def project(self, X):
        xy, z = ta.project_np(self.cam, self.lens, self.size, np.asarray(X, float).reshape(-1, 3), self.pan)
        return xy.reshape(np.shape(X)[:-1] + (2,)), z.reshape(np.shape(X)[:-1])

    def depth_of(self, X):
        """Camera depth of world points."""
        return self.project(X)[1]


class Mesh:
    """A triangle mesh in the eye's world units, for ray casting. labels: region index per
    triangle, names: region names."""

    def __init__(self, V, F, labels=None, names=None):
        import bpy  # noqa: F401  (makes mathutils importable)
        from mathutils.bvhtree import BVHTree
        V = np.asarray(V, float)
        F = np.asarray(F, int)
        if F.shape[1] != 3:
            raise ValueError("triangles only")
        self.V, self.F = V, F
        self.bvh = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(f) for f in F], all_triangles=True)
        self.labels = np.zeros(len(F), int) if labels is None else np.asarray(labels, int)
        self.names = list(names) if names else ["all"]
        fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        vn = np.zeros_like(V)
        for k in range(3):
            np.add.at(vn, F[:, k], fn)
        self.vn = vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)

    def cast(self, C, D):
        """Cast rays C + t * D. Returns camera depth z (nan where missed), smooth normal facing
        the camera, the triangle hit (-1), and the hit point."""
        from mathutils import Vector
        D = np.asarray(D, float).reshape(-1, 3)
        L = np.linalg.norm(D, axis=1)
        Dn = D / L[:, None]
        n = len(D)
        loc = np.full((n, 3), np.nan)
        face = np.full(n, -1)
        o = Vector(tuple(C))
        cast = self.bvh.ray_cast
        for i in range(n):
            hit, _no, idx, _d = cast(o, Vector(Dn[i]))
            if hit is not None:
                loc[i] = hit
                face[i] = idx
        ok = face >= 0
        z = np.full(n, np.nan)
        z[ok] = np.einsum("ij,ij->i", loc[ok] - C, Dn[ok]) / L[ok]
        nor = np.zeros((n, 3))
        if ok.any():
            tri = self.V[self.F[face[ok]]]
            w = barycentric(loc[ok], tri)
            nv = np.einsum("ij,ijk->ik", w, self.vn[self.F[face[ok]]])
            nv /= np.maximum(np.linalg.norm(nv, axis=1, keepdims=True), 1e-12)
            flip = np.einsum("ij,ij->i", nv, Dn[ok]) > 0
            nv[flip] *= -1
            nor[ok] = nv
        return z, nor, face, loc

    def nearest(self, X):
        """Signed distance of points to the surface (+ outside, along the face normal)."""
        from mathutils import Vector
        out = np.full(len(X), np.nan)
        for i, x in enumerate(np.asarray(X, float)):
            co, no, idx, d = self.bvh.find_nearest(Vector(tuple(x)))
            if co is not None:
                out[i] = d if np.dot(np.asarray(x) - np.asarray(co), np.asarray(no)) >= 0 else -d
        return out


def barycentric(p, tri):
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-30)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    return np.stack([1 - v - w, v, w], 1)


def grid_pixels(mask, stride, ignore=None):
    """Pixel centres on a grid of the given stride, inside mask (and outside ignore)."""
    H, W = mask.shape
    ys, xs = np.mgrid[stride // 2:H:stride, stride // 2:W:stride]
    keep = mask[ys, xs]
    if ignore is not None:
        keep &= ~ignore[ys, xs]
    return np.stack([xs[keep], ys[keep]], 1)


def neighbours(views, i, k=4, max_deg=60.0):
    """Up to k views nearest in turn to view i (within max_deg), nearest first."""
    t0 = views[i].turn
    d = []
    for j, v in enumerate(views):
        if j == i or v.turn is None or t0 is None:
            continue
        dt = abs((v.turn - t0 + 180) % 360 - 180)
        if 3.0 < dt <= max_deg:
            d.append((dt, j))
    return [j for _, j in sorted(d)[:k]]


# ----------------------------------------------------------------------------- 1. point matcher

def match_view(views, i, px, z0, z1, steps=64, half=3, nbrs=None, chunk=192, min_std=0.012):
    """Plane-sweep matching for pixels px (n, 2) of view i, searching camera depths z0..z1 per pixel.

    Returns a dict of arrays (n,): z (best depth, nan if none), score (mean of the best two
    neighbours' patch correlation at that depth), margin (how far the best stands above the best
    depth more than 3 steps away), n_valid (neighbours that saw the spot), texture (patch contrast).
    """
    ref = views[i]
    nbrs = neighbours(views, i) if nbrs is None else nbrs
    img = ref.rgb.astype(float) / 255.0
    nimgs = [views[j].rgb.astype(float) / 255.0 for j in nbrs]
    H, W = ref.mask.shape
    oy, ox = np.mgrid[-half:half + 1, -half:half + 1]
    off = np.stack([ox.ravel(), oy.ravel()], 1)                      # (K, 2)
    K = len(off)
    n = len(px)
    out = {k: np.full(n, np.nan) for k in ("z", "score", "margin", "texture")}
    out["n_valid"] = np.zeros(n, int)
    t = np.linspace(0.0, 1.0, steps)
    for s in range(0, n, chunk):
        p = px[s:s + chunk].astype(int)
        m = len(p)
        q = p[:, None, :] + off[None]                                  # (m, K, 2)
        qx, qy = np.clip(q[..., 0], 0, W - 1), np.clip(q[..., 1], 0, H - 1)
        a = img[qy, qx].reshape(m, -1)                                 # (m, K*3)
        a = a - a.mean(1, keepdims=True)
        sd = np.sqrt((a * a).mean(1))
        out["texture"][s:s + m] = sd
        a = a / np.maximum(sd, 1e-6)[:, None]
        C, d = ref.rays(q + 0.5)                                       # (m, K, 3)
        z = z0[s:s + m, None] + (z1 - z0)[s:s + m, None] * t[None]     # (m, D)
        X = C + d[:, :, None, :] * z[:, None, :, None]                 # (m, K, D, 3)
        scores = []
        for nv, nimg in zip((views[j] for j in nbrs), nimgs):
            xy, zc = nv.project(X)
            b = bilinear(nimg, xy[..., 0], xy[..., 1])                 # (m, K, D, 3)
            b = np.transpose(b, (0, 2, 1, 3)).reshape(m, steps, -1)
            b = b - b.mean(2, keepdims=True)
            b = b / np.maximum(np.sqrt((b * b).mean(2, keepdims=True)), 1e-6)
            ncc = np.einsum("mk,mdk->md", a, b) / b.shape[2]
            cx = xy[:, K // 2, :, :]                                   # the patch centre
            ix, iy = np.floor(cx[..., 0]).astype(int), np.floor(cx[..., 1]).astype(int)
            inside = (ix >= 0) & (iy >= 0) & (ix < nv.size[0]) & (iy < nv.size[1])
            seen = np.zeros_like(inside)
            seen[inside] = nv.mask[iy[inside], ix[inside]]
            ncc[~seen | (zc[:, K // 2, :] <= 0)] = np.nan
            scores.append(ncc)
        S = np.stack(scores, -1)                                       # (m, D, M)
        nval = np.isfinite(S).sum(-1)
        Ss = np.sort(np.where(np.isfinite(S), S, -np.inf), -1)[..., ::-1]
        top2 = np.where(nval >= 2, (Ss[..., 0] + Ss[..., 1] if S.shape[-1] > 1 else Ss[..., 0]) / 2,
                        np.where(nval == 1, Ss[..., 0] - 0.15, -1.0))
        best = np.argmax(top2, 1)
        r = np.arange(m)
        sc = top2[r, best]
        far = np.abs(np.arange(steps)[None] - best[:, None]) > 3
        margin = sc - np.where(far, top2, -1.0).max(1)
        # sub-step refinement: parabola through the peak and its neighbours
        b0 = np.clip(best, 1, steps - 2)
        y0, y1, y2 = top2[r, b0 - 1], top2[r, b0], top2[r, b0 + 1]
        den = y0 - 2 * y1 + y2
        dlt = np.where(np.abs(den) > 1e-9, 0.5 * (y0 - y2) / np.where(np.abs(den) > 1e-9, den, 1), 0.0)
        dlt = np.clip(dlt, -0.5, 0.5)
        tb = np.where((best > 0) & (best < steps - 1), (b0 + dlt) / (steps - 1), best / (steps - 1))
        zz = z0[s:s + m] + (z1 - z0)[s:s + m] * tb
        good = (sd > min_std) & (nval[r, best] >= 1)
        out["z"][s:s + m] = np.where(good, zz, np.nan)
        out["score"][s:s + m] = sc
        out["margin"][s:s + m] = margin
        out["n_valid"][s:s + m] = nval[r, best]
    return out


@dataclass
class DepthMap:
    """Measured depth for one view, on a pixel grid of the given stride."""
    px: np.ndarray              # (n, 2) pixel centres (integer)
    z_match: np.ndarray         # matched depth (nan where none)
    score: np.ndarray
    margin: np.ndarray
    confident: np.ndarray = None    # bool: good match
    consistent: np.ndarray = None   # bool: agrees with a neighbour's own measurement
    z_guess: np.ndarray = None      # depth guess scaled to the matches (nan if none)
    guess_err: float = None         # median miss of the guess on matched spots it was not fitted to
    z_model: np.ndarray = None      # the model's depth at the same pixels (nan if it misses)
    n_model: np.ndarray = None      # the model's normal there
    region: np.ndarray = None       # region index (-1 none)
    z_guide: np.ndarray = None
    stride: int = 2

    @property
    def z(self):
        """Best depth: matched where consistent, else the guess."""
        out = np.where(self.consistent, self.z_match, np.nan)
        if self.z_guess is not None:
            out = np.where(np.isfinite(out), out, self.z_guess)
        return out

    @property
    def source(self):
        """0 none, 1 matched, 2 guessed."""
        s = np.where(self.consistent, 1, 0)
        if self.z_guess is not None:
            s = np.where((s == 0) & np.isfinite(self.z_guess), 2, s)
        return s

    def grid(self, values, shape, fill=np.nan):
        """Spread per-sample values onto a full image (each sample fills its stride cell)."""
        out = np.full(shape, fill, float)
        s, h = self.stride, self.stride // 2
        for dy in range(s):
            for dx in range(s):
                y = np.clip(self.px[:, 1] - h + dy, 0, shape[0] - 1)
                x = np.clip(self.px[:, 0] - h + dx, 0, shape[1] - 1)
                out[y, x] = values
        return out


def measure_view(views, i, guide, stride=2, near=0.015, far=0.10, steps=64, half=3, min_score=0.55,
                 min_margin=0.03, log=None):
    """Match every grid pixel of view i inside its mask; the search runs from `near` in front of
    the guide surface (the carved shape) to `far` behind it."""
    v = views[i]
    px = grid_pixels(v.mask, stride, v.ignore)
    C, d = v.rays(px + 0.5)
    zg, _, _, _ = guide.cast(C, d)
    ok = np.isfinite(zg)
    px, zg = px[ok], zg[ok]
    m = match_view(views, i, px, zg - near, zg + far, steps=steps, half=half)
    conf = np.isfinite(m["z"]) & (m["score"] >= min_score) & (m["margin"] >= min_margin)
    if log:
        log(f"  {v.name}: {len(px)} spots, {conf.mean():.0%} matched with confidence")
    return DepthMap(px, m["z"], m["score"], m["margin"], conf, conf.copy(), z_guide=zg, stride=stride)


def cross_check(views, maps, tol, k=4):
    """Keep a matched depth only if a neighbouring view's own matched depth at the same spot agrees
    within tol (world units). Returns the share kept per view."""
    shapes = {i: v.mask.shape for i, v in enumerate(views)}
    zimg = {}
    for i, dm in maps.items():
        zimg[i] = dm.grid(np.where(dm.confident, dm.z_match, np.nan), shapes[i])
    kept = {}
    for i, dm in maps.items():
        v = views[i]
        sel = np.where(dm.confident)[0]
        C, d = v.rays(dm.px[sel] + 0.5)
        X = C + d * dm.z_match[sel, None]
        agree = np.zeros(len(sel), bool)
        checked = np.zeros(len(sel), bool)
        for j in neighbours(views, i, k=k):
            if j not in maps:
                continue
            xy, zc = views[j].project(X)
            ix, iy = np.floor(xy[:, 0]).astype(int), np.floor(xy[:, 1]).astype(int)
            H, W = shapes[j]
            ins = (ix >= 0) & (iy >= 0) & (ix < W) & (iy < H)
            zj = np.full(len(sel), np.nan)
            zj[ins] = zimg[j][iy[ins], ix[ins]]
            has = np.isfinite(zj)
            checked |= has
            # depth along j's view axis: compare in world distance using j's ray scale
            agree |= has & (np.abs(zj - zc) * _axis_scale(views[j], xy) < tol)
        cons = np.zeros(len(dm.z_match), bool)
        cons[sel] = agree
        dm.consistent = cons
        kept[v.name] = float(agree.mean()) if len(sel) else 0.0
    return kept


def _axis_scale(view, xy):
    """Length of the ray direction per unit camera depth (converts depth to distance)."""
    _, d = view.rays(xy)
    return np.linalg.norm(d, axis=-1)


def triangulated_points(views, maps):
    """All consistent matched spots as world points (n, 3), with colours and view index."""
    P, Cc, I = [], [], []
    for i, dm in maps.items():
        sel = dm.consistent
        if not sel.any():
            continue
        C, d = views[i].rays(dm.px[sel] + 0.5)
        P.append(C + d * dm.z_match[sel, None])
        Cc.append(views[i].rgb[dm.px[sel, 1], dm.px[sel, 0]])
        I.append(np.full(sel.sum(), i))
    if not P:
        return np.zeros((0, 3)), np.zeros((0, 3), np.uint8), np.zeros(0, int)
    return np.concatenate(P), np.concatenate(Cc), np.concatenate(I)


# ----------------------------------------------------------------------------- 2. depth guess

DEFAULT_DEPTH_MODEL = os.environ.get("OBE_DEPTH_MODEL", os.path.expanduser("~/.cache/openblendeye/midas_v21_small.onnx"))


class DepthGuess:
    """Relative depth from one photo with MiDaS v2.1 small (ONNX, 256 x 256, MIT licence:
    github.com/isl-org/MiDaS, release v2_1, model-small.onnx). Raises if onnxruntime or the
    model file is missing; `available()` says whether it can run."""

    MEAN = np.array([0.485, 0.456, 0.406])
    STD = np.array([0.229, 0.224, 0.225])

    def __init__(self, path=None):
        import onnxruntime as ort
        self.path = path or DEFAULT_DEPTH_MODEL
        so = ort.SessionOptions()
        so.log_severity_level = 3
        self.sess = ort.InferenceSession(self.path, so, providers=["CPUExecutionProvider"])
        self.inp = self.sess.get_inputs()[0].name
        self.side = int(self.sess.get_inputs()[0].shape[-1])

    @staticmethod
    def available(path=None):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            return False
        return os.path.exists(path or DEFAULT_DEPTH_MODEL)

    def predict(self, rgb, mask, pad=0.15):
        """Relative inverse depth (bigger = nearer) over a square crop round the mask; nan outside it."""
        H, W = mask.shape
        ys, xs = np.where(mask)
        cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
        r = max(xs.max() - xs.min(), ys.max() - ys.min()) * (0.5 + pad)
        box = [int(round(cx - r)), int(round(cy - r)), int(round(cx + r)), int(round(cy + r))]
        im = Image.fromarray(np.asarray(rgb, np.uint8)).crop(box).resize((self.side, self.side), Image.BICUBIC)
        x = (np.asarray(im, float) / 255.0 - self.MEAN) / self.STD
        x = x.transpose(2, 0, 1)[None].astype(np.float32)
        y = self.sess.run(None, {self.inp: x})[0][0]
        side = box[2] - box[0]
        y = np.asarray(Image.fromarray(y.astype(np.float32), "F").resize((side, side), Image.BILINEAR))
        out = np.full((H, W), np.nan)
        x0, y0 = box[0], box[1]
        sx0, sy0 = max(0, -x0), max(0, -y0)
        dx0, dy0 = max(0, x0), max(0, y0)
        w = min(W - dx0, side - sx0)
        h = min(H - dy0, side - sy0)
        out[dy0:dy0 + h, dx0:dx0 + w] = y[sy0:sy0 + h, sx0:sx0 + w]
        return out


def _robust_line(x, y, iters=8, k=1.5):
    """y = a x + b, Huber weights."""
    A = np.stack([x, np.ones_like(x)], 1)
    w = np.ones_like(x)
    sol = np.array([1.0, 0.0])
    for _ in range(iters):
        sol = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
        r = y - A @ sol
        s = 1.4826 * np.median(np.abs(r)) + 1e-12
        w = np.sqrt(np.minimum(1.0, k * s / np.maximum(np.abs(r), 1e-12)))
    return sol


def _anchor(dm, zg, anchors, shape, sigma):
    """Pull the scaled guess onto the matched depths nearby: the guess's miss at the anchor spots,
    smoothed, is added back, so the guess only supplies the shape between matches."""
    r = np.where(anchors & np.isfinite(zg), dm.z_match - zg, np.nan)
    img = dm.grid(r, shape)
    m = np.isfinite(img)
    if m.sum() < 10:
        return zg
    rs = masked_blur(np.nan_to_num(img), m, sigma)
    return zg + rs[dm.px[:, 1], dm.px[:, 0]]


def _near_share(dm, anchors, shape, sigma):
    """Per spot: the share of spots within about sigma pixels that are matched (anchors)."""
    a = dm.grid(np.where(anchors, 1.0, np.nan), shape)
    every = dm.grid(np.ones(len(dm.px)), shape)
    share = blur(np.nan_to_num(a), sigma) / np.maximum(blur(np.nan_to_num(every), sigma), 1e-6)
    return share[dm.px[:, 1], dm.px[:, 0]]


def fit_guess(dm, rel, shape, seed=0, anchor_sigma=6.0, min_near=0.4):
    """Scale the relative guess to this view's matched depths (1/z = a * rel + b), then anchor it to
    the matches nearby. Done once on half the matched spots and scored on the other half (median
    miss, world depth units), then again on all of them. The guess only fills gaps that have
    matches around them (at least min_near of the spots within about anchor_sigma pixels): far
    from any match a one-photo depth model is not trustworthy, so those spots stay unmeasured."""
    g = rel[dm.px[:, 1], dm.px[:, 0]]
    sel = np.where(dm.consistent & np.isfinite(g))[0]
    if len(sel) < 30:
        return None, None
    rng = np.random.default_rng(seed)
    perm = rng.permutation(sel)
    half_a, half_b = perm[: len(perm) // 2], perm[len(perm) // 2:]

    def scaled(idx):
        a, b = _robust_line(g[idx], 1.0 / dm.z_match[idx])
        inv = a * g + b
        return np.where(inv > 1e-6, 1.0 / np.maximum(inv, 1e-6), np.nan)

    ma = np.zeros(len(g), bool)
    ma[half_a] = True
    za = _anchor(dm, scaled(half_a), ma, shape, anchor_sigma)
    err = float(np.nanmedian(np.abs(za[half_b] - dm.z_match[half_b])))
    mall = np.zeros(len(g), bool)
    mall[sel] = True
    z = _anchor(dm, scaled(sel), mall, shape, anchor_sigma)
    # keep the guess within the searched range
    lo = dm.z_guide - 0.05 * np.nanmedian(dm.z_guide)
    hi = dm.z_guide + 0.25 * np.nanmedian(dm.z_guide)
    z = np.where((z > lo) & (z < hi), z, np.nan)
    z = np.where(_near_share(dm, mall, shape, anchor_sigma) >= min_near, z, np.nan)
    return z, err


# ----------------------------------------------------------------------------- model at the same pixels

def model_at(view, model, px):
    C, d = view.rays(np.asarray(px) + 0.5)
    z, nor, face, _ = model.cast(C, d)
    reg = np.where(face >= 0, model.labels[np.maximum(face, 0)], -1)
    return z, nor, reg


# ----------------------------------------------------------------------------- 3. shading check

def fit_light(lum, normals_cam, iters=6):
    """Brightness ~ c0 + c1 nx + c2 ny + c3 nz (first-order spherical harmonics), robust fit."""
    A = np.concatenate([np.ones((len(lum), 1)), normals_cam], 1)
    w = np.ones(len(lum))
    c = np.zeros(4)
    for _ in range(iters):
        c = np.linalg.lstsq(A * w[:, None], lum * w, rcond=None)[0]
        r = lum - A @ c
        s = 1.4826 * np.median(np.abs(r)) + 1e-9
        w = np.sqrt(np.minimum(1.0, 1.5 * s / np.maximum(np.abs(r), 1e-12)))
    return c


@dataclass
class Shading:
    """Shading check for one view, over a crop (box = x0, y0, x1, y1)."""
    box: tuple
    lum: np.ndarray          # photo brightness (crop)
    shade: np.ndarray        # the model lit to match (crop, nan off the model)
    region: np.ndarray       # region per pixel (-1 none)
    valid: np.ndarray        # compared pixels
    d_photo: np.ndarray      # fine detail (log brightness minus its blur)
    d_model: np.ndarray
    light: np.ndarray        # fitted c0..c3
    corr: float = None


def shading_check(view, model, sigma=10.0, fine=2.0, pad=6):
    """Light the model to match the photo and compare light and dark patches inside the outline."""
    m = view.mask & ~(view.ignore if view.ignore is not None else np.zeros_like(view.mask))
    ys, xs = np.where(view.mask)
    H, W = view.mask.shape
    x0, y0 = max(0, xs.min() - pad), max(0, ys.min() - pad)
    x1, y1 = min(W, xs.max() + pad + 1), min(H, ys.max() + pad + 1)
    gy, gx = np.mgrid[y0:y1, x0:x1]
    px = np.stack([gx.ravel(), gy.ravel()], 1)
    C, d = view.rays(px + 0.5)
    z, nor, face, _ = model.cast(C, d)
    hit = (face >= 0).reshape(gy.shape)
    reg = np.where(face >= 0, model.labels[np.maximum(face, 0)], -1).reshape(gy.shape)
    _, R, _, _ = ta.camera_pose(view.cam, view.pan)
    ncam = (nor @ R).reshape(gy.shape + (3,))       # normals in camera axes (x right, y up, z back)
    lum = luminance(view.rgb[y0:y1, x0:x1])
    mm = m[y0:y1, x0:x1]
    # leave out a thin band along both outlines: an edge there is the outline, not detail
    core = mm & hit
    for _ in range(2):
        core = core & np.roll(core, 1, 0) & np.roll(core, -1, 0) & np.roll(core, 1, 1) & np.roll(core, -1, 1)
    c = fit_light(lum[core], ncam[core])
    shade = c[0] + ncam @ c[1:]
    shade = np.where(hit, np.clip(shade, 1e-3, None), np.nan)
    lp = np.log(np.clip(lum, 1e-3, None))
    lm = np.log(np.where(hit, shade, 1e-3))
    dp = masked_blur(lp, core, fine) - masked_blur(lp, core, sigma)
    dmod = masked_blur(lm, core, fine) - masked_blur(lm, core, sigma)
    a, b = dp[core], dmod[core]
    corr = float(np.corrcoef(a, b)[0, 1]) if core.sum() > 50 else float("nan")
    return Shading((x0, y0, x1, y1), lum, shade, reg, core, dp, dmod, c, corr)


# ----------------------------------------------------------------------------- hair

def structure(img, mask, s_grad=1.0, s_int=3.0):
    """Streak direction (radians, image axes, along the streak) and coherence per pixel."""
    a = blur(img, s_grad)
    gx = np.zeros_like(a)
    gy = np.zeros_like(a)
    gx[:, 1:-1] = (a[:, 2:] - a[:, :-2]) / 2
    gy[1:-1] = (a[2:] - a[:-2]) / 2
    jxx = masked_blur(gx * gx, mask, s_int)
    jyy = masked_blur(gy * gy, mask, s_int)
    jxy = masked_blur(gx * gy, mask, s_int)
    theta = 0.5 * np.arctan2(2 * jxy, jxx - jyy) + np.pi / 2     # across the strongest gradient
    tr = jxx + jyy
    coh = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / np.maximum(tr, 1e-12)
    return theta, coh


def blob_scale(img, mask, sigmas=(1, 1.5, 2, 3, 4, 6, 8)):
    """The blob size (Laplacian of Gaussian scale, pixels) whose response is strongest in mask."""
    best, energies = None, []
    for s in sigmas:
        g = blur(img, s)
        lap = np.zeros_like(g)
        lap[1:-1, 1:-1] = g[2:, 1:-1] + g[:-2, 1:-1] + g[1:-1, 2:] + g[1:-1, :-2] - 4 * g[1:-1, 1:-1]
        e = float(np.mean((s * s * lap[mask]) ** 2)) if mask.any() else 0.0
        energies.append(e)
    i = int(np.argmax(energies))
    return sigmas[i], energies


def hair_check(views, shades, maps, region_id, scale, px_size):
    """Mane volume, clump size and streak direction, photo against model, plus the flow in 3D."""
    agree_w, agree_s = 0.0, 0.0
    clump_p, clump_m, flow = [], [], []
    for i, sh in shades.items():
        v = views[i]
        reg = sh.region == region_id
        mm = reg & sh.valid
        if mm.sum() < 200:
            continue
        lp = np.log(np.clip(sh.lum, 1e-3, None))
        lm = np.log(np.where(np.isfinite(sh.shade), sh.shade, 1e-3))
        tp, cp = structure(lp, mm)
        tm, cm = structure(lm, mm)
        w = cp[mm]
        agree_w += float((w * np.cos(2 * (tp[mm] - tm[mm]))).sum())
        agree_s += float(w.sum())
        sp, _ = blob_scale(sh.d_photo, mm)
        smd, _ = blob_scale(sh.d_model, mm)
        clump_p.append(sp * 2.8 * px_size[i] * scale)
        clump_m.append(smd * 2.8 * px_size[i] * scale)
        # flow in 3D: streak directions lifted onto the measured surface
        dm = maps.get(i)
        if dm is None:
            continue
        x0, y0 = sh.box[:2]
        zfull = dm.grid(dm.z, v.mask.shape)
        ys, xs = np.where(mm & (cp > 0.35))
        pick = np.arange(0, len(xs), max(1, len(xs) // 400))
        for yy, xx in zip(ys[pick], xs[pick]):
            X0 = (yy + y0, xx + x0)
            th = tp[yy, xx]
            ddx, ddy = 3 * math.cos(th), 3 * math.sin(th)
            X1 = (int(round(X0[0] + ddy)), int(round(X0[1] + ddx)))
            if not (0 <= X1[0] < v.mask.shape[0] and 0 <= X1[1] < v.mask.shape[1]):
                continue
            za, zb = zfull[X0], zfull[X1]
            if not (np.isfinite(za) and np.isfinite(zb)) or abs(za - zb) > 4 * px_size[i]:
                continue
            Ca, da = v.rays(np.array([[X0[1] + 0.5, X0[0] + 0.5]]))
            Cb, db = v.rays(np.array([[X1[1] + 0.5, X1[0] + 0.5]]))
            pa, pb = Ca + da[0] * za, Cb + db[0] * zb
            t = pb - pa
            t /= max(np.linalg.norm(t), 1e-12)
            flow.append({"view": v.name, "point": [float(c) for c in pa], "direction": [float(c) for c in t],
                         "coherence": float(cp[yy, xx])})
    return {"flow_agreement": agree_w / agree_s if agree_s else float("nan"),
            "clump_photo_m": float(np.median(clump_p)) if clump_p else float("nan"),
            "clump_model_m": float(np.median(clump_m)) if clump_m else float("nan"),
            "flow": flow}


# ----------------------------------------------------------------------------- 4. per region

@dataclass
class Bars:
    """What a region must reach to pass."""
    depth_tol: float = 0.006        # world units
    within: float = 0.70            # share of measured spots within depth_tol
    shade_corr: float = 0.30        # fine-detail correlation of photo and model shading
    flat_ratio: float = 0.55        # model detail / photo detail below this = flatter than the photo
    min_spots: int = 60


def region_scores(views, maps, shades, names, scale, bars=Bars(), detail_sigma=3.0):
    """Per region: coverage, depth agreement, signed error, shading match, detail amplitude."""
    rows = {}
    for r, name in enumerate(names):
        e_all, src_all = [], []
        n_total = 0
        for i, dm in maps.items():
            sel = dm.region == r
            n_total += int(sel.sum())
            z = dm.z
            ok = sel & np.isfinite(z) & np.isfinite(dm.z_model)
            if not ok.any():
                continue
            ax = _axis_scale(views[i], dm.px[ok] + 0.5)
            e = (z[ok] - dm.z_model[ok]) * ax          # + : the photo's surface is behind the model's
            e_all.append(e)
            src_all.append(dm.source[ok])
        row = {"spots": n_total}
        if e_all:
            e = np.concatenate(e_all)
            src = np.concatenate(src_all)
            mt = src == 1
            row["measured"] = float(len(e) / max(1, n_total))
            row["matched_share"] = float(mt.mean())
            em = e[mt] if mt.sum() >= bars.min_spots else e
            row["within"] = float((np.abs(em) < bars.depth_tol).mean())
            row["median_err_m"] = float(np.median(np.abs(em)) * scale)
            row["signed_m"] = float(np.median(em) * scale)
            row["out_share"] = float((em > bars.depth_tol).mean())     # model sticks out
            row["in_share"] = float((em < -bars.depth_tol).mean())     # model sinks in
            row["based_on"] = "matched" if mt.sum() >= bars.min_spots else "guessed"
            row["n_used"] = int(len(em))
        cov = va_p = va_m = 0.0
        npx = 0
        for i, sh in shades.items():
            mm = sh.valid & (sh.region == r)
            if mm.sum() < 30:
                continue
            a = sh.d_photo[mm] - sh.d_photo[mm].mean()
            b = sh.d_model[mm] - sh.d_model[mm].mean()
            cov += float((a * b).sum())
            va_p += float((a * a).sum())
            va_m += float((b * b).sum())
            npx += int(mm.sum())
        if npx:
            row["shade_corr"] = cov / math.sqrt(max(va_p * va_m, 1e-18))
            row["detail_ratio"] = math.sqrt(va_m / max(va_p, 1e-18))
            row["shade_px"] = npx
        rows[name] = row
        row["verdict"] = verdict(row, bars)
    return rows


def verdict(row, bars):
    """Plain words for what is wrong in a region (empty list = passes)."""
    out = []
    if "within" in row and row.get("n_used", 0) >= bars.min_spots:
        if row["within"] < bars.within:
            if row["out_share"] > row["in_share"] * 1.5:
                out.append("model sticks out (too big)")
            elif row["in_share"] > row["out_share"] * 1.5:
                out.append("model sinks in (missing volume or bumps)")
            else:
                out.append("wrong bumps and hollows")
    elif "within" not in row or row.get("n_used", 0) < bars.min_spots:
        out.append("too little measured")
    if "shade_corr" in row:
        if row["shade_corr"] < bars.shade_corr:
            if row["detail_ratio"] < bars.flat_ratio:
                out.append("shading: flatter than the photo")
            else:
                out.append("shading: folds and muscles don't match the photo")
    return out


def region_score(row, bars=Bars()):
    """One number per region, 0 to 100: the share of measured spots within the depth tolerance,
    times how well the shading matches (correlation over the bar counts in full)."""
    if "within" not in row:
        return float("nan")
    s = row["within"]
    if "shade_corr" in row:
        s *= min(1.0, max(0.0, row["shade_corr"]) / bars.shade_corr) ** 0.5
    return 100.0 * s


# ----------------------------------------------------------------------------- whole run

@dataclass
class Result:
    views: list
    names: list
    scale: float
    maps: dict = field(default_factory=dict)
    shades: dict = field(default_factory=dict)
    rows: dict = field(default_factory=dict)
    hair: dict = field(default_factory=dict)
    kept: dict = field(default_factory=dict)
    guess: dict = field(default_factory=dict)
    bars: Bars = field(default_factory=Bars)
    log: list = field(default_factory=list)
    unit: str = "m"

    def weak(self):
        return [n for n, r in self.rows.items() if r.get("verdict")]

    def _len(self, x):
        if self.unit == "m":
            return f"{x * 100:.1f} cm" if abs(x) >= 0.01 else f"{x * 1000:.0f} mm"
        return f"{x:.3f}"

    def report(self):
        L = ["Inside detail eye", ""]
        L.append(f"depth tolerance {self._len(self.bars.depth_tol * self.scale)}, a region passes with "
                 f"{self.bars.within:.0%} of its measured spots inside it and a shading match of at least "
                 f"{self.bars.shade_corr:.2f}")
        L.append("")
        L.append(f"{'region':<16}{'score':>6}{'measured':>10}{'matched':>9}{'within':>8}{'median':>10}{'model':>13}"
                 f"{'shading':>9}{'detail':>8}  verdict")
        for n, r in self.rows.items():
            if "within" not in r:
                L.append(f"{n:<16}{'-':>6}  not seen in any photo")
                continue
            sgn = "out" if r["signed_m"] > 0 else "in"
            L.append(f"{n:<16}{region_score(r, self.bars):6.0f}{r['measured']:10.0%}{r['matched_share']:9.0%}"
                     f"{r['within']:8.0%}{self._len(r['median_err_m']):>10}"
                     f"{self._len(abs(r['signed_m'])) + ' ' + sgn:>13}"
                     f"{r.get('shade_corr', float('nan')):9.2f}{r.get('detail_ratio', float('nan')):8.2f}  "
                     f"{'; '.join(r['verdict']) or 'ok'}")
        L.append("")
        L.append("measured = share of the region's spots with a depth; matched = share of those from photo "
                 "matching (the rest from the depth guess); within = share inside the depth tolerance; median = "
                 "median depth miss; model = median signed miss (out: the model sticks out past the photo's "
                 "surface, in: it sinks in); shading = fine-detail correlation of photo and lit model; detail = "
                 "model detail strength / photo detail strength (under 1: flatter than the photo)")
        if self.hair:
            for n, h in self.hair.items():
                L.append("")
                L.append(f"hair ({n}): streak direction agreement {h['flow_agreement']:.2f} (1 = same, 0 = unrelated, "
                         f"-1 = crossways); clumps in the photo about {self._len(h['clump_photo_m'])}, "
                         f"on the model about {self._len(h['clump_model_m'])}; {len(h['flow'])} flow arrows in 3D")
        return L

    def to_json(self):
        return {"scale_m_per_unit": self.scale, "bars": self.bars.__dict__,
                "regions": {n: {**r, "score": region_score(r, self.bars)} for n, r in self.rows.items()},
                "kept_after_cross_check": self.kept, "depth_guess_miss": self.guess,
                "hair": {n: {k: v for k, v in h.items() if k != "flow"} for n, h in self.hair.items()},
                "log": self.log}


def run(views, model, guide, scale=1.0, use=None, stride=2, near=0.015, far=0.10, steps=64, half=3,
        bars=Bars(), depth_guess=True, depth_model=None, hair=(), shading_views=None, log=print, unit="m"):
    """Match, guess, check shading and score regions. views: Photo list (with .turn set); use: the
    indices to measure (default all)."""
    res = Result(views, model.names, scale, bars=bars, unit=unit)

    def say(s):
        res.log.append(s)
        if log:
            log(s)

    use = list(range(len(views))) if use is None else use
    say(f"matching {len(use)} views")
    for i in use:
        res.maps[i] = measure_view(views, i, guide, stride=stride, near=near, far=far, steps=steps, half=half, log=say)
    res.kept = cross_check(views, res.maps, tol=bars.depth_tol * 0.6)
    say("kept after the cross-check: " + ", ".join(f"{k} {v:.0%}" for k, v in res.kept.items()))
    guesser = None
    if depth_guess and DepthGuess.available(depth_model):
        guesser = DepthGuess(depth_model)
        say(f"depth guess: {os.path.basename(guesser.path)}")
    elif depth_guess:
        say("depth guess: not available (needs onnxruntime and the model file), matched depth only")
    for i in use:
        dm = res.maps[i]
        z, nor, reg = model_at(views[i], model, dm.px)
        dm.z_model, dm.n_model, dm.region = z, nor, reg
        if guesser is not None:
            rel = guesser.predict(views[i].rgb, views[i].mask)
            zg, err = fit_guess(dm, rel, views[i].mask.shape)
            if zg is not None:
                dm.z_guess, dm.guess_err = zg, err
                res.guess[views[i].name] = err * scale
    if res.guess:
        say("depth guess miss on matched spots it was not fitted to (median): " +
            ", ".join(f"{k} {res._len(v)}" for k, v in res.guess.items()))
    for i in (use if shading_views is None else shading_views):
        res.shades[i] = shading_check(views[i], model)
    say("shading match per view: " + ", ".join(f"{views[i].name} {s.corr:.2f}" for i, s in res.shades.items()))
    res.rows = region_scores(views, res.maps, res.shades, model.names, scale, bars)
    px_size = {i: _px_size(views[i], res.maps.get(i)) for i in res.shades}
    for h in hair:
        if h in model.names:
            res.hair[h] = hair_check(views, res.shades, res.maps, model.names.index(h), scale, px_size)
    return res


def _px_size(view, dm):
    """World size of one pixel at the subject (median depth / focal length in pixels)."""
    w, h = view.size
    f = view.lens / 36.0 * max(w, h)
    z = np.nanmedian(dm.z_guide) if dm is not None else view.cam[3]
    return float(z / f)


# ----------------------------------------------------------------------------- pictures

def _label(im, text, size=15, bg=(20, 20, 20), fg=(255, 255, 255)):
    d = ImageDraw.Draw(im)
    f = _font(size)
    d.rectangle((0, 0, im.size[0], size + 8), fill=bg)
    d.text((5, 3), text, fill=fg, font=f)
    return im


def _crop_box(view, pad=10):
    ys, xs = np.where(view.mask)
    H, W = view.mask.shape
    return (max(0, xs.min() - pad), max(0, ys.min() - pad), min(W, xs.max() + pad + 1), min(H, ys.max() + pad + 1))


def depth_sheet(res, path, show, width=330, err_range=None):
    """Per view: the photo, the measured depth (matched bright, guessed faded, nothing gray) and the
    model against it (red: the model sticks out past the photo's surface, blue: it sinks in)."""
    er = err_range or res.bars.depth_tol * 3
    rows = []
    for i in show:
        v, dm = res.views[i], res.maps[i]
        box = _crop_box(v)
        shape = v.mask.shape
        z = dm.z
        src = dm.grid(dm.source.astype(float), shape, fill=0)
        zi = dm.grid(z, shape)
        lo, hi = np.nanpercentile(z, 2), np.nanpercentile(z, 98)
        col = colormap(1 - (np.nan_to_num(zi, nan=hi) - lo) / max(hi - lo, 1e-9)).astype(float)
        base = np.full(shape + (3,), 30.0)
        base[v.mask] = 110
        a = np.where((src == 1)[..., None], col, np.where((src == 2)[..., None], col * 0.45 + 70, base))
        ax = _axis_scale(v, dm.px + 0.5)
        e = dm.grid((z - dm.z_model) * ax, shape)
        b = base.copy()
        okm = np.isfinite(e)
        b[okm] = diverging(e[okm] / er)
        b[(src == 2) & okm] = b[(src == 2) & okm] * 0.55 + 60
        p = Image.fromarray(v.rgb).crop(box)
        h = int(width * (box[3] - box[1]) / (box[2] - box[0]))
        tiles = [p, Image.fromarray(a.astype(np.uint8)).crop(box), Image.fromarray(b.astype(np.uint8)).crop(box)]
        tiles = [t.resize((width, h), Image.LANCZOS) for t in tiles]
        matched = float((dm.source == 1).mean())
        guessed = float((dm.source == 2).mean())
        _label(tiles[0], f"{v.name} photo", 13)
        _label(tiles[1], f"depth: {matched:.0%} matched, {guessed:.0%} guessed", 13)
        _label(tiles[2], "model vs photo depth", 13)
        row = Image.new("RGB", (width * 3, h), (20, 20, 20))
        for k, t in enumerate(tiles):
            row.paste(t, (k * width, 0))
        rows.append(row)
    W = width * 3
    title = ("Inside eye, depth. Middle: depth found by matching spots between neighbouring photos (near = warm, far "
             "= cool; faded = filled by the depth guess, gray = none). Right: the model against it. Red = the model "
             f"sticks out past the photo's surface, blue = it sinks in, full colour at {res._len(er * res.scale)}.")
    tl = textwrap.wrap(title, max(60, W // 8))
    head = 10 + 20 * len(tl)
    sheet = Image.new("RGB", (W, head + sum(r.size[1] for r in rows)), (20, 20, 20))
    d = ImageDraw.Draw(sheet)
    f = _font(14)
    for k, ln in enumerate(tl):
        d.text((8, 6 + 20 * k), ln, fill=(255, 255, 255), font=f)
    y = head
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.size[1]
    sheet.save(path)
    return sheet


REGION_COLOURS = [(230, 90, 60), (240, 190, 60), (90, 170, 230), (110, 200, 120), (180, 120, 220), (230, 130, 190),
                  (150, 150, 150), (60, 200, 200), (200, 200, 90)]


def regions_sheet(res, path, show, width=420):
    """The model's regions drawn over the photos, coloured by verdict strength, plus the score table."""
    tiles = []
    for i in show:
        v, sh = res.views[i], res.shades[i]
        x0, y0, x1, y1 = sh.box
        rgb = v.rgb[y0:y1, x0:x1].astype(float)
        out = rgb * 0.35 + 20
        for r, name in enumerate(res.names):
            m = sh.region == r
            if not m.any():
                continue
            col = np.array(REGION_COLOURS[r % len(REGION_COLOURS)], float)
            out[m] = rgb[m] * 0.45 + col * 0.55
        reg = sh.region
        edge = (reg != np.roll(reg, 1, 0)) | (reg != np.roll(reg, 1, 1))
        out[edge & (reg >= 0)] = 255
        im = Image.fromarray(out.clip(0, 255).astype(np.uint8))
        h = int(width * im.size[1] / im.size[0])
        im = im.resize((width, h), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        f = _font(14)
        for r, name in enumerate(res.names):
            ys, xs = np.where(sh.region == r)
            if len(xs) < 80:
                continue
            cx, cy = np.median(xs) * width / (x1 - x0), np.median(ys) * h / (y1 - y0)
            sc = region_score(res.rows.get(name, {}), res.bars)
            t = f"{name} {sc:.0f}" if np.isfinite(sc) else name
            d.text((cx - 3 * len(t) + 1, cy - 7 + 1), t, fill=(0, 0, 0), font=f)
            d.text((cx - 3 * len(t), cy - 7), t, fill=(255, 255, 255), font=f)
        _label(im, v.name, 13)
        tiles.append(im)
    th = max(t.size[1] for t in tiles)
    W = width * len(tiles)
    lines = res.report()
    table = [ln for ln in lines if ln and not ln.startswith(("measured =", "depth tolerance"))]
    f = _font(14)
    fm = _font(13)
    try:
        fm = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 13)
    except OSError:
        pass
    tab_h = 18 * (len(table) + 2) + 20
    sheet = Image.new("RGB", (max(W, 1200), th + tab_h + 30), (20, 20, 20))
    d = ImageDraw.Draw(sheet)
    d.text((8, 6), "Inside eye, regions: each region of the model with its detail score (0-100: share of measured spots "
                   "within the depth tolerance, scaled down when the shading doesn't match).", fill=(255, 255, 255), font=f)
    x = 0
    for t in tiles:
        sheet.paste(t, (x, 30))
        x += t.size[0]
    y = 30 + th + 10
    wrap = []
    for ln in table:
        wrap += textwrap.wrap(ln, max(80, sheet.size[0] // 8), subsequent_indent="    ") or [""]
    table = wrap
    if 18 * len(table) + y + 10 > sheet.size[1]:
        sheet = _grow(sheet, 18 * len(table) + y + 10)
    d = ImageDraw.Draw(sheet)
    for ln in table:
        bad = ("too big" in ln or "sinks in" in ln or "flatter" in ln or "wrong" in ln or "too little" in ln)
        d.text((10, y), ln, fill=(255, 150, 130) if bad else (230, 230, 230), font=fm)
        y += 18
    sheet.save(path)
    return sheet


def _grow(img, h):
    out = Image.new("RGB", (img.size[0], h), (20, 20, 20))
    out.paste(img, (0, 0))
    return out


def shading_sheet(res, path, show, width=300):
    """Per view: the photo's brightness, the model lit to match, and both as fine detail."""
    rows = []
    for i in show:
        v, sh = res.views[i], res.shades[i]
        x0, y0, x1, y1 = sh.box
        lum = sh.lum
        lo, hi = np.percentile(lum[sh.valid], 1), np.percentile(lum[sh.valid], 99)
        bg = np.full(lum.shape, 0.12)

        def to8(a, lo, hi, m):
            g = np.where(m, (a - lo) / max(hi - lo, 1e-9), bg)
            return Image.fromarray((np.clip(g, 0, 1) * 255).astype(np.uint8)).convert("RGB")
        hitm = np.isfinite(sh.shade)
        s_lo, s_hi = np.nanpercentile(sh.shade[sh.valid], 1), np.nanpercentile(sh.shade[sh.valid], 99)
        dp_s = np.percentile(np.abs(sh.d_photo[sh.valid]), 95)
        dm_s = np.percentile(np.abs(sh.d_model[sh.valid]), 95)
        tiles = [to8(lum, lo, hi, v.mask[y0:y1, x0:x1]), to8(sh.shade, s_lo, s_hi, hitm),
                 to8(sh.d_photo, -dp_s, dp_s, sh.valid), to8(sh.d_model, -dp_s, dp_s, sh.valid)]
        h = int(width * (y1 - y0) / (x1 - x0))
        tiles = [t.resize((width, h), Image.LANCZOS) for t in tiles]
        _label(tiles[0], f"{v.name} photo brightness", 13)
        _label(tiles[1], "model, lit to match", 13)
        _label(tiles[2], "photo fine detail", 13)
        _label(tiles[3], f"model fine detail (match {sh.corr:.2f})", 13)
        row = Image.new("RGB", (width * 4, h), (20, 20, 20))
        for k, t in enumerate(tiles):
            row.paste(t, (k * width, 0))
        rows.append(row)
        del dm_s
    head = 54
    sheet = Image.new("RGB", (width * 4, head + sum(r.size[1] for r in rows)), (20, 20, 20))
    d = ImageDraw.Draw(sheet)
    f = _font(14)
    d.text((8, 6), "Inside eye, shading. The model is lit to match each photo, then light and dark patches are compared as "
                   "fine detail (brightness minus its blur),", fill=(255, 255, 255), font=f)
    d.text((8, 28), "both drawn on the photo's contrast scale: where the photo shows folds and muscles and the model is "
                    "smooth, the model's panel stays flat gray.", fill=(255, 255, 255), font=f)
    y = head
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.size[1]
    sheet.save(path)
    return sheet


def save_flow(res, path):
    json.dump({"about": "Hair streak directions lifted onto the measured surface (world units of the eye; "
                        "multiply by scale_m_per_unit for metres). For guiding hair curves.",
               "scale_m_per_unit": res.scale,
               "regions": {n: h["flow"] for n, h in res.hair.items()}}, open(path, "w"))
