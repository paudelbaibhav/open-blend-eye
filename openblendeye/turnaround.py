"""Turnaround eye: put photos from all round a subject together into one 3D picture of it.

A photo set taken while going round a subject (a turntable, a walk-around, frames from a turning
video) is never perfect: each shot is turned a little differently, zoomed a little differently,
off centre, sometimes tilted, and sometimes the subject itself moved between shots. This eye
works out where the camera stood for every view so that all views agree on one object, flags
the views that don't agree, and carves the shape that all the outlines allow.

The steps:

1. **Outlines** (`cut_out`): the subject is cut out of each photo. The background is modelled as
   a smooth surface (a plain studio backdrop with its vignette), fitted while ignoring the subject,
   and whatever stands out from it is the subject.
2. **Landmarks** (`landmark_sheet`, `load_landmarks`): the same points are marked in every view
   where they show (beak tip, eye, the ends of a perch...). `landmark_sheet` draws the photo with a
   labelled pixel grid and close-ups so the points can be read off by eye.
3. **Camera finder** (`solve`): one camera per view (turn, height, distance, roll, framing) and
   one 3D position per landmark are found together, so that every landmark lands where it was
   marked in every view (bundle adjustment, Levenberg-Marquardt, numpy only). The lens is shared.
   Where each camera stood is read with `Solution.stations()`, measured from the subject's middle
   (the mean of its landmarks): that is accurate even when a view's framing shift and a small move
   of the whole set trade off against each other in the raw camera numbers.
4. **Fixer**: tilt (roll), zoom (distance) and off-centre framing (shift) are part of every
   view's camera, so imperfect shots are absorbed. The fit is robust (big misses count less), and
   a view whose landmarks still disagree with the rest (the subject moved, a bad frame) is
   flagged, left out, and the rest are solved again without it. Views whose turn comes out of
   order are flagged too.
5. **Shape carving** (`carve`): a block of small cubes (voxels) is projected into every view, and
   every cube that falls outside the subject's outline is cut away (the visual hull). Cubes that
   fall outside a photo's frame are not cut by that photo, and a cube may miss in a set number of
   views to allow for small outline errors.
6. **All-around check** (`check_views`, `contact_sheet`): the carved shape is drawn from every
   solved camera and its outline compared with the photo's (overlap per view and overall), and a
   contact sheet shows every view with its marked and solved landmarks and the carved outline.
   While carving, the eye also counts how much of the shape each view alone would cut away
   (its "lone cut"). A good view cuts a little on its own; a view whose outline disagrees with
   all the others (a part missing from its cut-out, the subject moved) cuts far more, and
   `flag_by_outline` flags it even when its landmarks look fine. `run` does all of this in order:
   solve, carve, flag by outline, carve again without the flagged views, score every view.

Cameras use the same model as `photo_ref.CamParams` (camera orbiting a target at the world
origin, Z up, Blender's perspective maths), so a solved view can be turned into a Blender camera
with `photo_ref.make_camera` and used by the photo reference loop.
"""

import json
import math
import os
from dataclasses import asdict, dataclass, field

import numpy as np
from PIL import Image, ImageDraw

from . import photo_ref as pr

PARAMS = ("azimuth", "elevation", "roll", "distance", "shift_x", "shift_y")


# ----------------------------------------------------------------------------- outlines

def _design(h, w, deg, step):
    yy, xx = np.mgrid[0:h:step, 0:w:step]
    x, y = xx.ravel() / w - 0.5, yy.ravel() / h - 0.5
    return np.stack([x ** i * y ** j for i in range(deg + 1) for j in range(deg + 1 - i)], 1)


def background_model(rgb, deg=4, step=4, iters=6):
    """A smooth backdrop (polynomial per colour channel) fitted to the photo while ignoring the subject."""
    h, w, _ = rgb.shape
    small = rgb[::step, ::step].reshape(-1, 3).astype(float)
    X = _design(h, w, deg, step)
    keep = np.ones(len(small), bool)
    for _ in range(iters):
        coef, *_ = np.linalg.lstsq(X[keep], small[keep], rcond=None)
        res = np.linalg.norm(small - X @ coef, axis=1)
        keep = res < max(3 * np.median(res[keep]), 6.0)
    return (_design(h, w, deg, 1) @ coef).reshape(h, w, 3)


def cut_out(rgb, thresh=22.0, open_px=2, close_px=4, pieces=2, min_px=3000, max_hole=0.001, backdrop=None):
    """Subject mask: pixels that stand out from the fitted backdrop, cleaned, biggest pieces kept.

    Holes smaller than max_hole (a fraction of the photo) are filled; bigger enclosed gaps, such as
    the backdrop seen between a tail and a stand, stay open.
    backdrop: an (r, g, b) colour for a flat backdrop (a 3D viewer's plain background). The fitted
    backdrop can bend towards a large dark subject; a known flat colour lets a low threshold find
    dark parts such as old bronze.
    """
    rgb = np.asarray(rgb).astype(float)
    bg = np.array(backdrop, float) if backdrop is not None else background_model(rgb)
    d = np.linalg.norm(rgb - bg, axis=2)
    fg = pr.close(pr.open_(d > thresh, open_px), close_px)
    big = [m for m in _pieces(fg) if m.sum() >= min_px][:pieces]
    if big:
        fg = np.logical_or.reduce(big)
    holes = pr.fill_holes(fg) & ~fg
    limit = max_hole * fg.size
    for h in _pieces(holes):
        if h.sum() <= limit:
            fg |= h
    return fg


def _pieces(mask):
    """Separate pieces of a mask, biggest first (seeded from a pixel inside each piece, so a piece
    whose centre falls outside it, like a ring or an L, is still found)."""
    work, out = mask.copy(), []
    ys, xs = np.nonzero(work)
    while len(xs):
        piece = pr.component_at(work, [(int(xs[0]), int(ys[0]))])
        out.append(piece)
        work &= ~piece
        ys, xs = np.nonzero(work)
    return sorted(out, key=lambda m: -int(m.sum()))


# ----------------------------------------------------------------------------- views

@dataclass
class View:
    name: str
    size: tuple                                  # (W, H) pixels
    mask: np.ndarray = None                      # H x W bool, the subject
    points: dict = field(default_factory=dict)   # landmark -> (x, y) pixels
    path: str = None
    rgb: np.ndarray = None


def load_views(paths, landmarks=None, names=None, key=None):
    """Load photos, cut out the subject, attach landmarks ({view name: {point: [x, y] or null}})."""
    views = []
    lm = landmarks or {}
    if isinstance(lm, str):
        lm = load_landmarks(lm)
    for i, p in enumerate(paths):
        rgb = np.asarray(Image.open(p).convert("RGB"))
        name = names[i] if names else os.path.splitext(os.path.basename(p))[0]
        mask = key(rgb) if key else cut_out(rgb)
        pts = {k: tuple(v) for k, v in lm.get(name, {}).items() if v is not None}
        views.append(View(name, (rgb.shape[1], rgb.shape[0]), mask, pts, p, rgb))
    return views


def load_landmarks(path):
    with open(path) as f:
        data = json.load(f)
    return {k: v for k, v in data.items() if not k.startswith("_")}


# ----------------------------------------------------------------------------- camera maths

def camera_frame(az, el, roll, dist):
    """Camera centre and axes (columns: right, up, back) for a camera orbiting the origin.

    Same as photo_ref.apply_camera: track -Z to the target with Y up, then roll about the view axis.
    """
    a, e, r = math.radians(az), math.radians(el), math.radians(roll)
    d = np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    z = d
    up = np.array([0.0, 0.0, 1.0]) - d[2] * d
    n = np.linalg.norm(up)
    y = up / n if n > 1e-9 else np.array([0.0, 1.0, 0.0])
    x = np.cross(y, z)
    cr, sr = math.cos(r), math.sin(r)
    x2, y2 = cr * x + sr * y, -sr * x + cr * y
    return d * dist, np.stack([x2, y2, z], 1)


def camera_pose(cam, pan=False):
    """Camera centre, axes and lens shift for cam = (az, el, roll, dist, sx, sy).

    sx, sy say how the subject sits off the middle of the frame, in one of two ways:
    pan=False: lens shift (a photo cropped off centre), as a fraction of the frame's longer side.
    pan=True:  the point the camera orbits and looks at is moved sideways and up by (sx, sy) x the
               distance, with the camera moved with it (a 3D viewer's pan, a camera slid sideways).
    """
    C, R = camera_frame(*cam[:4])
    if pan:
        return C + (cam[4] * R[:, 0] + cam[5] * R[:, 1]) * cam[3], R, 0.0, 0.0
    return C, R, cam[4], cam[5]


def project_np(cam, lens, size, pts, pan=False):
    """World points (n, 3) to pixels (n, 2) and depth, for cam = (az, el, roll, dist, sx, sy)."""
    w, h = size
    big = max(w, h)
    C, R, sx, sy = camera_pose(cam, pan)
    pc = (np.asarray(pts, float) - C) @ R
    z = -pc[:, 2]
    zs = np.where(z > 1e-6, z, 1e-6)
    f = lens / 36.0 * big
    x = w / 2 + f * pc[:, 0] / zs - sx * big
    y = h / 2 - f * pc[:, 1] / zs + sy * big
    return np.stack([x, y], 1), z


def cam_params(cam, lens, pan=False):
    """A solved camera as photo_ref.CamParams, for Blender."""
    t = (0.0, 0.0, 0.0)
    sx, sy = float(cam[4]), float(cam[5])
    if pan:
        _, R = camera_frame(*cam[:4])
        t = tuple(float(v) for v in (cam[4] * R[:, 0] + cam[5] * R[:, 1]) * cam[3])
        sx = sy = 0.0
    return pr.CamParams(target=t, azimuth=float(cam[0]), elevation=float(cam[1]),
                        distance=float(cam[3]), roll=float(cam[2]), lens=float(lens), shift_x=sx, shift_y=sy)


def triangulate(cams, lens, sizes, obs, pan=False):
    """Least-squares 3D point from rays through its marked pixels in two or more views."""
    A, b = [], []
    for vi, (x, y) in obs:
        w, h = sizes[vi]
        big = max(w, h)
        f = lens / 36.0 * big
        C, R, sx, sy = camera_pose(cams[vi], pan)
        xc = (x - w / 2 + sx * big) / f
        yc = -(y - h / 2 - sy * big) / f
        ray = R @ np.array([xc, yc, -1.0])
        ray /= np.linalg.norm(ray)
        P = np.eye(3) - np.outer(ray, ray)
        A.append(P)
        b.append(P @ C)
    return np.linalg.lstsq(np.concatenate(A), np.concatenate(b), rcond=None)[0]


# ----------------------------------------------------------------------------- solving

@dataclass
class Solution:
    names: list                 # view names
    cams: np.ndarray            # (V, 6): azimuth, elevation, roll, distance, shift_x, shift_y
    lens: float
    points: dict                # landmark -> (x, y, z)
    errors: dict                # view -> {"rms": px, "max": px, "n": landmarks used, "per_point": {...}}
    flagged: dict               # view -> reason
    used: list                  # views in the final solve
    scale: float = 1.0          # metres per solve unit, if a real length was given
    log: list = field(default_factory=list)
    pan: bool = False
    notes: dict = field(default_factory=dict)  # view -> something to know that is not a fault           # framing modelled as a pan (moved look-at point), not lens shift

    def camera(self, name):
        return cam_params(self.cams[self.names.index(name)], self.lens, self.pan)

    def centre(self):
        """Middle of the subject: the mean of its landmarks' 3D points."""
        return np.array(list(self.points.values())).mean(0)

    def stations(self):
        """Where each camera stood, measured from the subject's middle: turn round it (degrees, 0 =
        in front of view 0's side), height (degrees above), distance (solve units), plus tilt.

        These are the numbers to read. The camera parameters themselves are measured round the
        point the cameras were modelled as looking at, and that point can sit a little off the
        subject, because a view's framing shift and a small move of the whole set look alike.
        """
        c0 = self.centre()
        out = []
        for c in self.cams:
            C = camera_pose(c, self.pan)[0]
            v = C - c0
            out.append([math.degrees(math.atan2(v[0], -v[1])),
                        math.degrees(math.asin(v[2] / np.linalg.norm(v))), float(np.linalg.norm(v)), c[2]])
        out = np.array(out)
        ok = np.where(np.isfinite(out[:, 0]))[0]
        ref = out[ok[0], 0] if len(ok) else 0.0
        out[:, 0] = (out[:, 0] - ref) % 360
        return out

    def to_json(self):
        return {
            "lens_mm": self.lens, "scale_m_per_unit": self.scale,
            "framing": "pan" if self.pan else "lens shift",
            "views": {n: {**{k: float(v) for k, v in zip(PARAMS, self.cams[i])},
                          "error_px": self.errors.get(n), "flagged": self.flagged.get(n),
                          "note": self.notes.get(n),
                          "used": n in self.used}
                      for i, n in enumerate(self.names)},
            "stations": {n: dict(zip(("turn_deg", "height_deg", "distance", "tilt_deg"),
                                     [float(x) for x in st]))
                         for n, st in zip(self.names, self.stations())},
            "points": {k: [float(c) for c in v] for k, v in self.points.items()},
            "log": self.log,
        }


def _lm(fun, x0, iters=60, lam=1e-2, eps=1e-6, tol=1e-9):
    """Levenberg-Marquardt on a residual function, numeric Jacobian."""
    x = np.asarray(x0, float).copy()
    r = fun(x)
    cost = r @ r
    for _ in range(iters):
        J = np.empty((len(r), len(x)))
        for j in range(len(x)):
            dx = eps * max(1.0, abs(x[j]))
            xp = x.copy()
            xp[j] += dx
            J[:, j] = (fun(xp) - r) / dx
        g = J.T @ r
        H = J.T @ J
        improved = False
        for _ in range(10):
            step = np.linalg.solve(H + lam * np.diag(np.diag(H) + 1e-9), -g)
            xn = x + step
            rn = fun(xn)
            cn = rn @ rn
            if cn < cost:
                x, r, improved = xn, rn, True
                rel = (cost - cn) / max(cost, 1e-12)
                cost = cn
                lam = max(lam / 3, 1e-9)
                break
            lam *= 4
        if not improved or rel < tol:
            break
    return x, cost


def solve(views, init_az, init_el=10.0, init_dist=1.0, lens=35.0, fit_lens=True, huber_px=3.0,
          flag_px=6.0, flag_ratio=3.0, roll_sigma=3.0, el_sigma=2.0, shift_sigma=0.15,
          scale_by=None, pan=False, min_points=3, el_abs_sigma=None, az_sigma=None, log=None):
    """Find every view's camera and every landmark's 3D position together.

    init_az: a rough turn per view in degrees (from the order the photos were taken in). Both
             directions of travel are tried.
    roll_sigma, el_sigma, shift_sigma: how strongly tilt, a change of height between views and
             off-centre framing are discouraged (degrees, degrees, fraction of the frame). They fix
             which way is up and keep a shot that is only partly explained from drifting.
    scale_by: optional (point_a, point_b, metres) to give the result real size.
    pan:     model off-centre framing as a pan of the look-at point (screenshots of a 3D viewer,
             a camera slid sideways) instead of lens shift (a photo cropped off centre).
    el_abs_sigma: optional, degrees: also hold every camera's height near init_el itself, not only
             near the others' (for landmarks that lie nearly on one plane, such as four paws on the
             ground, where looking from above and from below can explain the points almost equally).
    az_sigma: optional, degrees: hold every view's turn near its init_az step from the first used
             view (a drawn sheet that promises exact steps, such as 45 degrees between views).
    min_points: a view with fewer marked landmarks is left out of the solve (and the carve); if it
             has two, it still gets a camera from the solved points and the priors, so its outline
             can be checked against the shape the other views carved.
    Views whose landmarks miss by more than max(flag_px, flag_ratio x the median view) are flagged
    and solved again without them.
    """
    say = (log or (lambda s: None))
    msgs = []

    def note(s):
        msgs.append(s)
        say(s)

    few = {i for i, v in enumerate(views) if len(v.points) < min_points}
    for i in sorted(few):
        note(f"left out {views[i].name}: only {len(views[i].points)} marked point(s)")
    start_used = [i for i in range(len(views)) if i not in few]
    best = None
    for sign in (1, -1):
        az0 = [sign * a for a in init_az]
        sol = _solve_once(views, az0, init_el, init_dist, lens, fit_lens, huber_px, roll_sigma,
                          el_sigma, shift_sigma, list(start_used), pan=pan, el_abs=(init_el, el_abs_sigma), az_prior=(az0, az_sigma))
        note(f"direction {'+' if sign > 0 else '-'}: median view error {sol[3]:.2f} px")
        if best is None or sol[3] < best[3]:
            best = sol + (az0,)
    cams, lens_f, pts, med, az0 = best
    used = list(start_used)
    flagged = {}
    for _ in range(3):
        errs = view_errors(views, cams, lens_f, pts, used, pan)
        rms = {i: errs[views[i].name]["rms"] for i in used}
        medr = float(np.median(list(rms.values())))
        lim = max(flag_px, flag_ratio * medr)
        bad = [i for i in used if rms[i] > lim]
        if not bad:
            break
        worst = max(bad, key=lambda i: rms[i])
        flagged[views[worst].name] = (f"landmarks miss by {rms[worst]:.1f} px on average after the fit "
                                      f"(the others {medr:.1f} px): the subject moved or the frame is bad")
        note(f"flagged {views[worst].name}: {rms[worst]:.1f} px against a median of {medr:.1f} px")
        used.remove(worst)
        cams, lens_f, pts, _m = _solve_once(views, az0, init_el, init_dist, lens, fit_lens, huber_px,
                                            roll_sigma, el_sigma, shift_sigma, used, start=(cams, lens_f),
                                            pan=pan, el_abs=(init_el, el_abs_sigma), az_prior=(az0, az_sigma))
    # a flagged view still gets a camera (fitted to the solved points alone), for drawing
    for name in flagged:
        i = [v.name for v in views].index(name)
        cams[i] = _resect(views[i], cams[i], lens_f, pts, huber_px, pan)
    # a view with too few points: placed from the solved points with the priors, or not at all
    el_ref = float(np.mean(cams[used, 1]))
    for i in sorted(few):
        n = len([p for p in views[i].points if p in pts])
        if n >= 2:
            c0 = cams[i].copy()
            c0[1], c0[2], c0[3], c0[4:] = el_ref, 0.0, float(np.median(cams[used, 3])), 0.0
            cams[i] = _resect(views[i], c0, lens_f, pts, huber_px, pan, el_ref,
                              (roll_sigma, el_sigma, shift_sigma))
            flagged[views[i].name] = (f"only {n} marked points: left out of the solve and the carve; its camera "
                                      f"comes from those points with the height and tilt of the others")
        else:
            cams[i] = np.nan
            flagged[views[i].name] = f"only {n} marked point(s): too few to place its camera"
    # order check: turns should go round in the order the photos were taken
    tmp = Solution([v.name for v in views], cams, lens_f, pts, {}, {}, [], pan=pan)
    order = turn_order(tmp.stations()[:, 0], used)
    for i in order:
        if views[i].name not in flagged:
            flagged[views[i].name] = "its turn is out of order with the views before and after it"
            note(f"flagged {views[i].name}: turn out of order")
    errs = view_errors(views, cams, lens_f, pts, range(len(views)), pan)
    scale = 1.0
    if scale_by and scale_by[0] in pts and scale_by[1] in pts:
        d = np.linalg.norm(np.array(pts[scale_by[0]]) - np.array(pts[scale_by[1]]))
        scale = scale_by[2] / d if d > 0 else 1.0
    note(f"lens {lens_f:.1f} mm, {len(used)} of {len(views)} views used")
    return Solution([v.name for v in views], cams, float(lens_f), pts, errs, flagged,
                    [views[i].name for i in used], scale, msgs, pan)


def turn_order(az, used):
    """Views (indices) whose turn is not between the turns of the views before and after them,
    while those two still go round in the usual direction."""
    u = sorted(used)
    if len(u) < 4:
        return []
    a = np.unwrap(np.radians([az[i] for i in u]))
    direction = np.sign(np.median(np.diff(a)))
    out = []
    for k in range(1, len(u) - 1):
        prev, here, nxt = a[k - 1] * direction, a[k] * direction, a[k + 1] * direction
        if nxt > prev and not (prev < here < nxt):
            out.append(u[k])
    return out


def _obs(views, idx):
    names = sorted({p for i in idx for p in views[i].points})
    return names, [(i, names.index(p), np.array(xy, float)) for i in idx for p, xy in views[i].points.items()]


def _unpack(x, nv, npt, fit_lens, lens):
    cams = x[: nv * 6].reshape(nv, 6)
    k = nv * 6
    lf = x[k] if fit_lens else lens
    k += 1 if fit_lens else 0
    return cams, lf, x[k:].reshape(npt, 3)


def _resect(view, cam, lens, pts, huber_px, pan=False, el_ref=None, sigmas=None):
    """Fit one view's camera to already solved 3D points. With el_ref and sigmas (roll, height,
    framing), the same priors as the joint solve hold it, so two points are enough."""
    names = [p for p in view.points if p in pts]
    if len(names) < (2 if el_ref is not None else 3):
        return cam
    P = np.array([pts[p] for p in names])
    X = np.array([view.points[p] for p in names], float)

    def fun(c):
        px, _ = project_np(c, lens, view.size, P, pan)
        r = (px - X).ravel()
        if el_ref is None:
            return np.concatenate([_huber(r, huber_px), [c[2] / 30.0]])
        rs, es, ss = sigmas
        return np.concatenate([_huber(r, huber_px), [c[2] / rs, (c[1] - el_ref) / es], c[4:6] / ss])

    c, _ = _lm(fun, cam, iters=80)
    return c


def _huber(r, delta):
    a = np.abs(r)
    return np.where(a <= delta, r, np.sign(r) * np.sqrt(2 * delta * a - delta * delta))


def _solve_once(views, az0, el0, d0, lens, fit_lens, huber_px, roll_sigma, el_sigma, shift_sigma, used,
                start=None, pan=False, el_abs=(0.0, None), az_prior=(None, None)):
    nv = len(views)
    names, obs = _obs(views, used)
    sizes = [v.size for v in views]
    if start is None:
        cams = np.array([[az0[i], el0, 0.0, d0, 0.0, 0.0] for i in range(nv)], float)
        lf = lens
    else:
        cams, lf = start[0].copy(), start[1]
    # start: rough cameras -> triangulate -> resect each camera -> triangulate, a few times
    pts = {}
    for it in range(4):
        pts = {}
        for pi, p in enumerate(names):
            o = [(i, views[i].points[p]) for i in used if p in views[i].points]
            if len(o) >= 2:
                pts[p] = triangulate(cams, lf, sizes, o, pan)
        for i in used:
            cams[i] = _resect(views[i], cams[i], lf, pts, huber_px * 3, pan)
    names = [p for p in names if p in pts]
    obs = [(i, names.index(p), np.array(xy, float)) for i in used for p, xy in views[i].points.items()
           if p in names]
    ref = min(used)
    fixed_az = cams[ref, 0]
    fixed_d = cams[ref, 3]
    vi = np.array([o[0] for o in obs])
    pi = np.array([o[1] for o in obs])
    xy = np.array([o[2] for o in obs])

    def fun(x):
        cs, lfx, P = _unpack(x, nv, len(names), fit_lens, lf)
        cs = cs.copy()
        cs[ref, 0], cs[ref, 3] = fixed_az, fixed_d
        res = np.empty((len(obs), 2))
        for i in used:
            sel = vi == i
            if sel.any():
                res[sel] = project_np(cs[i], lfx, sizes[i], P[pi[sel]], pan)[0] - xy[sel]
        r = _huber(res.ravel(), huber_px)
        els = cs[used, 1]
        prior = np.concatenate([cs[used, 2] / roll_sigma,
                                (els - els.mean()) / el_sigma,
                                cs[used, 4:6].ravel() / shift_sigma])
        if el_abs[1]:
            prior = np.concatenate([prior, (els - el_abs[0]) / el_abs[1]])
        if az_prior[1]:
            want = np.array([az_prior[0][i] - az_prior[0][ref] for i in used])
            got = cs[used, 0] - cs[ref, 0]
            prior = np.concatenate([prior, ((got - want + 180.0) % 360.0 - 180.0) / az_prior[1]])
        return np.concatenate([r, prior])

    x0 = np.concatenate([cams.ravel(), [lf] if fit_lens else [], np.array([pts[p] for p in names]).ravel()])
    x, _ = _lm(fun, x0, iters=100)
    cs, lfx, P = _unpack(x, nv, len(names), fit_lens, lf)
    cs = cs.copy()
    cs[ref, 0], cs[ref, 3] = fixed_az, fixed_d
    pts = {p: P[k] for k, p in enumerate(names)}
    errs = view_errors(views, cs, lfx, pts, used, pan)
    med = float(np.median([errs[views[i].name]["rms"] for i in used]))
    return cs, float(lfx), pts, med


def view_errors(views, cams, lens, pts, idx, pan=False):
    out = {}
    for i in idx:
        v = views[i]
        names = [p for p in v.points if p in pts]
        if not names or not np.isfinite(cams[i]).all():
            out[v.name] = {"rms": 0.0, "max": 0.0, "n": 0, "per_point": {}}
            continue
        px, _ = project_np(cams[i], lens, v.size, np.array([pts[p] for p in names]), pan)
        d = np.linalg.norm(px - np.array([v.points[p] for p in names], float), axis=1)
        out[v.name] = {"rms": float(np.sqrt((d ** 2).mean())), "max": float(d.max()), "n": len(names),
                       "per_point": {p: float(e) for p, e in zip(names, d)}}
    return out


# ----------------------------------------------------------------------------- carving

@dataclass
class Hull:
    occ: np.ndarray        # (nx, ny, nz) bool, kept cubes
    origin: np.ndarray     # world position of cube (0, 0, 0)'s centre
    step: float            # cube size
    lone: dict = field(default_factory=dict)   # view -> what it alone would cut, as a share of the shape

    def centres(self):
        idx = np.argwhere(self.occ)
        return self.origin + idx * self.step

    @property
    def volume(self):
        return float(self.occ.sum()) * self.step ** 3


def edges_touched(mask, px=2):
    """Which edges of the frame the subject's outline reaches: left, right, top, bottom."""
    return (bool(mask[:, :px].any()), bool(mask[:, -px:].any()), bool(mask[:px].any()), bool(mask[-px:].any()))


def carve(views, sol, bounds=None, res=96, misses=1, min_seen=3, use=None, refine=True):
    """Visual hull: cubes that fall inside the outline in every view that sees them.

    bounds: (min xyz, max xyz) of the block to carve; default from the landmarks, grown 80%.
    misses: a cube may fall outside the outline in this many views and still be kept.
    min_seen: a cube must fall inside the frame of at least this many views.
    A view cuts away cubes that fall past an edge of its frame only where its subject does not
    reach that edge (a tail running off the bottom of a photo says nothing about what is below it).
    use: view names to carve with (default: the views the solve used).
    refine: carve once coarse, shrink the block to what is left, carve again at full resolution.
    """
    use = use or sol.used
    idx = [sol.names.index(n) for n in use]
    if bounds is None:
        P = np.array(list(sol.points.values()))
        lo, hi = P.min(0), P.max(0)
        c, s = (lo + hi) / 2, (hi - lo).max() * 0.9 + 1e-6
        bounds = (c - s, c + s)
    lo, hi = np.asarray(bounds[0], float), np.asarray(bounds[1], float)
    for rnd in (0, 1) if refine else (1,):
        r = res // 2 if rnd == 0 else res
        step = float((hi - lo).max() / r)
        n = np.maximum(1, np.ceil((hi - lo) / step).astype(int))
        g = np.stack(np.meshgrid(*[np.arange(k) for k in n], indexing="ij"), -1).reshape(-1, 3)
        pts = lo + (g + 0.5) * step
        miss = np.zeros(len(pts), int)
        seen = np.zeros(len(pts), int)
        who = np.full(len(pts), -1)
        for i in idx:
            v = views[i]
            px, z = project_np(sol.cams[i], sol.lens, v.size, pts, sol.pan)
            x, y = np.round(px[:, 0]).astype(int), np.round(px[:, 1]).astype(int)
            inside = (x >= 0) & (y >= 0) & (x < v.size[0]) & (y < v.size[1]) & (z > 0)
            seen += inside
            m = np.zeros(len(pts), bool)
            m[inside] = ~v.mask[y[inside], x[inside]]
            # past an edge of the frame that the subject does not reach there is only background
            tl, tr, tt, tb = edges_touched(v.mask)
            m |= (z > 0) & (((x < 0) & (not tl)) | ((x >= v.size[0]) & (not tr)) | ((y < 0) & (not tt)) |
                            ((y >= v.size[1]) & (not tb)))
            miss += m
            who[m] = i
        keep = (miss <= misses) & (seen >= min_seen)
        occ = keep.reshape(tuple(n))
        hull = Hull(occ, lo + 0.5 * step, step)
        # cubes that every view but one keeps: how much each view would cut on its own
        alone = (miss == 1) & (seen >= min_seen)
        base = max(1, int(((miss == 0) & (seen >= min_seen)).sum()))
        hull.lone = {views[i].name: float((alone & (who == i)).sum() / base) for i in idx}
        if rnd == 0 and occ.any():
            c = hull.centres()
            lo, hi = c.min(0) - 2 * step, c.max(0) + 2 * step
    return hull


_QUADS = {(1, 0, 0): [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)],
          (-1, 0, 0): [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)],
          (0, 1, 0): [(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)],
          (0, -1, 0): [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)],
          (0, 0, 1): [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)],
          (0, 0, -1): [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)]}


def hull_quads(hull):
    """Outer faces of the carved cubes: corner indices (n, 4, 3) on the cube-corner lattice."""
    occ = np.pad(hull.occ, 1)
    out = []
    for d, q in _QUADS.items():
        nb = np.roll(occ, shift=tuple(-k for k in d), axis=(0, 1, 2))
        c = np.argwhere(occ & ~nb)
        if len(c):
            out.append(c[:, None, :] + np.array(q)[None, :, :])
    return np.concatenate(out) if out else np.zeros((0, 4, 3), int)


def lattice_to_world(hull, idx):
    return (np.asarray(idx, float) - 1.5) * hull.step + hull.origin


def hull_mask(hull, cam, lens, size, pan=False):
    """Outline of the carved shape seen from a camera (its outer faces filled)."""
    w, h = size
    q = hull_quads(hull)
    img = Image.new("L", (w, h), 0)
    if len(q):
        P = lattice_to_world(hull, q.reshape(-1, 3))
        px, z = project_np(cam, lens, size, P, pan)
        px = px.reshape(-1, 4, 2)
        ok = (z.reshape(-1, 4) > 0).all(1)
        d = ImageDraw.Draw(img)
        for poly in px[ok]:
            d.polygon([tuple(p) for p in poly], fill=255)
    return np.asarray(img) > 127


def hull_mesh(hull, name="Hull", smooth=True):
    """The carved cubes as a Blender mesh (outer faces only), optionally remeshed smooth."""
    import bpy
    q = hull_quads(hull)
    keys, inv = np.unique(q.reshape(-1, 3), axis=0, return_inverse=True)
    V = lattice_to_world(hull, keys)
    faces = inv.reshape(-1, 4).tolist()
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if smooth:
        rm = ob.modifiers.new("Remesh", "REMESH")
        rm.mode = "VOXEL"
        rm.voxel_size = hull.step * 0.75
        sm = ob.modifiers.new("Smooth", "SMOOTH")
        sm.factor, sm.iterations = 0.8, 6
        bpy.context.view_layer.objects.active = ob
        for m in list(ob.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)
        for p in ob.data.polygons:
            p.use_smooth = True
    return ob


# ----------------------------------------------------------------------------- checks and pictures

def check_views(views, sol, hull):
    """Outline overlap of the carved shape with every photo, how much of the photo's outline the
    shape misses and how much it adds, and how much each view alone would cut (from the carve)."""
    out = {}
    for i, v in enumerate(views):
        if not np.isfinite(sol.cams[i]).all():
            continue
        hm = hull_mask(hull, sol.cams[i], sol.lens, v.size, sol.pan)
        s = pr.score(v.mask, hm)
        out[v.name] = {"overlap": s["overlap"], "photo_missed": s["photo_missed"],
                       "model_extra": s["model_extra"], "lone_cut": hull.lone.get(v.name)}
    used = [out[n]["overlap"] for n in sol.used]
    tot = {"mean_overlap": float(np.mean(used)), "min_overlap": float(np.min(used))}
    return out, tot


def flag_by_outline(sol, hull, ratio=3.0, floor=0.04, near=45.0):
    """Views whose outline disagrees with all the others: on its own it would cut away a part of
    the shape that every other view keeps (a moved subject, a part missing from the cut-out).
    A good view cuts a little on its own too (it sees round a corner the others don't), so a view
    is flagged only when it cuts far more than the typical view. And a view that is the only one
    looking from its side (no other used view within `near` degrees of turn) cuts a lot on its own
    simply because nobody else looks from there, so it is not flagged; it is noted instead."""
    lone = {n: hull.lone[n] for n in sol.used if n in hull.lone}
    if not lone:
        return {}, {}
    med = float(np.median(list(lone.values())))
    st = sol.stations()
    turn = {n: st[sol.names.index(n), 0] for n in sol.used}
    out, alone = {}, {}
    for n, e in lone.items():
        if e > max(floor, ratio * med) and n not in sol.flagged:
            gap = min((abs((turn[n] - turn[m] + 180) % 360 - 180) for m in sol.used if m != n), default=360)
            if gap > near:
                alone[n] = (f"the only view from its side (the nearest other view is {gap:.0f} degrees away), so "
                            f"its outline can't be checked against another; it alone shapes {e:.0%} of the carve")
                continue
            out[n] = (f"on its own its outline would cut away {e:.0%} of the shape that all the other views "
                      f"keep (a typical view {med:.1%}): the subject moved or its outline is wrong")
    return out, alone


def run(views, init_az, res=128, misses=1, log=None, **solve_kw):
    """The whole eye: solve the cameras, carve, flag views whose outline disagrees, carve again
    without them, and score every view."""
    say = log or (lambda s: None)
    sol = solve(views, init_az, log=log, **solve_kw)
    hull = carve(views, sol, res=res, misses=misses)
    more, alone = flag_by_outline(sol, hull)
    sol.notes = dict(alone)
    for n, why in alone.items():
        msg = f"note {n}: {why}"
        sol.log.append(msg)
        say(msg)
    if more:
        for n, why in more.items():
            sol.flagged[n] = why
            sol.used.remove(n)
            msg = f"flagged {n}: {why}"
            sol.log.append(msg)
            say(msg)
        lone = hull.lone
        hull = carve(views, sol, res=res, misses=misses)
        hull.lone.update({n: lone[n] for n in more})
    scores, tot = check_views(views, sol, hull)
    size = (f"{hull.step * sol.scale * 1000:.1f} mm" if solve_kw.get("scale_by")
            else f"{hull.step:.4f} (no real size given)")
    msg = f"carved shape: {hull.occ.sum()} cubes of {size}, outline overlap " \
          f"{tot['mean_overlap']:.1%} on average, worst {tot['min_overlap']:.1%}"
    sol.log.append(msg)
    say(msg)
    return sol, hull, scores, tot


def _font(sz):
    return pr._font(sz)


def view_panel(view, sol, hull=None, width=420, label=None):
    """One view: the photo, the carved outline (cyan), marked landmarks (green) and where the solved
    3D landmarks land (red), joined by a line."""
    i = sol.names.index(view.name)
    img = Image.fromarray(view.rgb if view.rgb is not None else (view.mask * 255).astype(np.uint8)).convert("RGB")
    placed = bool(np.isfinite(sol.cams[i]).all())
    if hull is not None and placed:
        hm = hull_mask(hull, sol.cams[i], sol.lens, view.size, sol.pan)
        edge = hm & ~pr.erode(hm, 2)
        a = np.asarray(img).copy()
        a[edge] = (0, 230, 255)
        img = Image.fromarray(a)
    d = ImageDraw.Draw(img)
    names = [p for p in view.points if p in sol.points]
    if not placed:
        for p, (mx, my) in view.points.items():
            d.ellipse([mx - 6, my - 6, mx + 6, my + 6], outline=(40, 230, 60), width=3)
    elif names:
        px, _ = project_np(sol.cams[i], sol.lens, view.size, np.array([sol.points[p] for p in names]), sol.pan)
        for p, (sx, sy) in zip(names, px):
            mx, my = view.points[p]
            d.line([mx, my, sx, sy], fill=(255, 255, 0), width=2)
            d.ellipse([mx - 6, my - 6, mx + 6, my + 6], outline=(40, 230, 60), width=3)
            d.line([sx - 6, sy - 6, sx + 6, sy + 6], fill=(255, 40, 40), width=3)
            d.line([sx - 6, sy + 6, sx + 6, sy - 6], fill=(255, 40, 40), width=3)
    s = width / view.size[0]
    img = img.resize((width, round(view.size[1] * s)), Image.LANCZOS)
    head = Image.new("RGB", (width, 40), (255, 255, 255))
    hd = ImageDraw.Draw(head)
    bad = view.name in sol.flagged
    hd.text((4, 2), (label or view.name) + ("   FLAGGED" if bad else ""), fill=(200, 0, 0) if bad else (0, 0, 0),
            font=_font(15))
    e = sol.errors.get(view.name, {})
    st = sol.stations()[i]
    line = (f"turn {st[0]:.0f}  height {st[1]:.0f}  tilt {st[3]:.1f}  miss {e.get('rms', 0):.1f} px" if placed
            else "no camera: too few marked points")
    hd.text((4, 21), line,
            fill=(200, 0, 0) if bad else (60, 60, 60), font=_font(13))
    out = Image.new("RGB", (width, img.height + 40), (255, 255, 255))
    out.paste(head, (0, 0))
    out.paste(img, (0, 40))
    return out


def contact_sheet(views, sol, hull, path, cols=4, width=420, scores=None):
    panels = []
    for v in views:
        lab = v.name
        if scores and v.name in scores:
            lab = f"{v.name}   overlap {scores[v.name]['overlap']:.0%}"
        panels.append(view_panel(v, sol, hull, width, lab))
    rows = math.ceil(len(panels) / cols)
    h = max(p.height for p in panels)
    sheet = Image.new("RGB", (cols * width + (cols - 1) * 6, rows * h + (rows - 1) * 6), (255, 255, 255))
    for k, p in enumerate(panels):
        sheet.paste(p, ((k % cols) * (width + 6), (k // cols) * (h + 6)))
    sheet.save(path, optimize=True)
    return path


def top_down(sol, path, size=520, hull=None):
    """Map from above: the solved camera positions round the subject, numbered in photo order."""
    img = Image.new("RGB", (size, size), (250, 250, 250))
    d = ImageDraw.Draw(img)
    c0 = sol.centre()
    C = np.array([camera_pose(c, sol.pan)[0] for c in sol.cams]) - c0
    r = np.nanmax(np.abs(C[:, :2])) * 1.15 + 1e-9
    to = lambda p: (size / 2 + p[0] / r * size / 2, size / 2 - p[1] / r * size / 2)
    if hull is not None and hull.occ.any():
        fp = hull.occ.any(axis=2)
        for ix, iy in np.argwhere(fp):
            x, y = to(hull.origin[:2] + np.array([ix, iy]) * hull.step - c0[:2])
            hs = max(1, hull.step / r * size / 4)
            d.rectangle([x - hs, y - hs, x + hs, y + hs], fill=(150, 150, 150))
    for p in sol.points.values():
        x, y = to(np.asarray(p) - c0)
        d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(40, 170, 70))
    for k, (c, n) in enumerate(zip(C, sol.names)):
        if not np.isfinite(c).all():
            continue
        x, y = to(c)
        x0, y0 = to(c * 0.85)
        col = (200, 0, 0) if n in sol.flagged else (40, 90, 200)
        d.line([x, y, x0, y0], fill=col, width=2)
        d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=col)
        d.text((x + 9, y - 8), str(k), fill=col, font=_font(14))
    d.text((6, 4), "Cameras seen from above (numbers = photo order, red = flagged)", fill=(0, 0, 0), font=_font(13))
    img.save(path)
    return path


def landmark_sheet(path, out, step=50, zooms=(), zoom=3):
    """The photo with a labelled pixel grid (every `step` pixels), for reading landmark positions by
    eye, plus close-ups of given boxes (x0, y0, x1, y1) with a finer grid."""
    os.makedirs(out, exist_ok=True)
    im = Image.open(path).convert("RGB")
    w, h = im.size
    g = im.copy()
    d = ImageDraw.Draw(g)
    for x in range(0, w, step):
        d.line([x, 0, x, h], fill=(255, 255, 0) if x % (step * 2) == 0 else (255, 200, 0), width=1)
        d.text((x + 2, 2), str(x), fill=(255, 255, 0), font=_font(11))
    for y in range(0, h, step):
        d.line([0, y, w, y], fill=(255, 255, 0) if y % (step * 2) == 0 else (255, 200, 0), width=1)
        d.text((2, y + 2), str(y), fill=(255, 255, 0), font=_font(11))
    base = os.path.splitext(os.path.basename(path))[0]
    files = [os.path.join(out, f"{base}_grid.png")]
    g.save(files[0])
    for k, (x0, y0, x1, y1) in enumerate(zooms):
        c = im.crop((x0, y0, x1, y1)).resize(((x1 - x0) * zoom, (y1 - y0) * zoom), Image.LANCZOS)
        d = ImageDraw.Draw(c)
        fine = max(5, step // 5)
        for x in range((x0 // fine + 1) * fine, x1, fine):
            X = (x - x0) * zoom
            d.line([X, 0, X, c.height], fill=(255, 255, 0) if x % step == 0 else (120, 120, 0), width=1)
            if x % (fine * 2) == 0:
                d.text((X + 2, 2), str(x), fill=(255, 255, 0), font=_font(11))
        for y in range((y0 // fine + 1) * fine, y1, fine):
            Y = (y - y0) * zoom
            d.line([0, Y, c.width, Y], fill=(255, 255, 0) if y % step == 0 else (120, 120, 0), width=1)
            if y % (fine * 2) == 0:
                d.text((2, Y + 2), str(y), fill=(255, 255, 0), font=_font(11))
        f = os.path.join(out, f"{base}_zoom{k}.png")
        c.save(f)
        files.append(f)
    return files


def save_obj(hull, path):
    """The carved cubes' outer faces as an OBJ file (no Blender needed)."""
    q = hull_quads(hull)
    keys, inv = np.unique(q.reshape(-1, 3), axis=0, return_inverse=True)
    V = lattice_to_world(hull, keys)
    faces = (inv.reshape(-1, 4) + 1).tolist()
    with open(path, "w") as fh:
        fh.write("# visual hull carved by openblendeye.turnaround\n")
        for v in V:
            fh.write(f"v {v[0]:.5f} {v[1]:.5f} {v[2]:.5f}\n")
        for f in faces:
            fh.write("f " + " ".join(map(str, f)) + "\n")
    return path
