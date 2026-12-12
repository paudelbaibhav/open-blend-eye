"""Deep Detail Check: zoom in on each small part and score it on its own.

In a full-body photo the small parts (a nose, lips, ears, fingers; a lion's face and paws) are a
few dozen pixels out of tens of thousands, so a nose in the wrong place or an ear half its size
hardly moves the whole outline score. The Deep Detail Check looks at each part by itself:

1. **Find the part**: the model knows which triangles make each part. Through each photo's solved
   camera (the turnaround eye's) the part is cast into the photo, and only the pixels where the part
   is the nearest surface count (a paw behind a leg is not seen). Points marked on the photo for
   that part (landmarks), where there are any, are added to its box. A view where the part is
   too small or hidden is left out.
2. **Zoom in**: a square box round the part (grown so that some of its surroundings show) is cut
   from the photo and enlarged, and the gray model is rendered at that size from the same solved
   camera (one ray per enlarged pixel), lit to match the photo's own light and dark (the same
   fitted light as the inside eye). For comparing, the close-up render is softened to the photo's
   real sharpness, so the model is not punished for detail the photo can't show.
3. **Score the part** in each close-up:
   - shape: the outline in the box (photo cut-out against the model, overlap = both / either),
     weighted round the part;
   - place: how far the part's light and dark pattern must slide to sit on the photo's (the part
     as a template, normalised cross-correlation by FFT), as a share of the part's size. A slide
     counts only when it clearly beats staying put and doesn't spoil the outline (a part whose
     own pattern is wrong can't be placed by it);
   - detail: how well the light and dark patches inside the part match the photo's at the right
     place (correlation of the detail band of both).
   The part's score per view is 100 x shape² x place x (0.5 + 0.5 x detail) (the outline counts
   twice: it is the surest of the three), and the part's score is the median over the views that
   see it. Slides seen in several views are put together into one
   move in 3D ("the nose sits 2 cm too far to its left"), from the camera axes.
4. **Report the worst parts first**, with a sheet of close-ups: photo, gray model, and the two
   outlines over each other.

This is for gray models: shape only, no textures, hair or clothes. It works for any model whose
triangles are labelled by part.

    from openblendeye import inside, deep_detail
    model = inside.Mesh(V, F, labels, names)     # names include the parts, e.g. "nose", "paw_FL"
    parts = [deep_detail.Part("nose", ["nose"]), deep_detail.Part("ears", ["ear_L", "ear_R"]) ...]
    res = deep_detail.check(views, model, parts, scale=m_per_unit)
    print("\\n".join(res.report()))
"""

import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw

from . import inside
from .photo_ref import fill_holes
from . import turnaround as ta


@dataclass
class Part:
    """A part to check: its name, the model regions (names) that make it, and optional landmark
    names marked on the photos for it."""
    name: str
    regions: list
    landmarks: list = field(default_factory=list)


@dataclass
class Bars:
    score: float = 70.0          # a part passes at or above this
    shape: float = 0.90          # local outline overlap
    place: float = 0.15          # largest slide, as a share of the part's size
    detail: float = 0.25         # light and dark match inside the part
    min_px: int = 40             # photo pixels the part must show in a view to count
    zoom: int = 160              # close-up size, pixels


@dataclass
class PartView:
    view: str
    box: tuple
    visible_px: int
    shape: float
    detail: float
    slide_px: tuple             # (dx, dy) in photo pixels, model -> photo
    slide_share: float          # slide length / part size
    place: float
    score: float
    world: np.ndarray = None    # the slide's two image axes in world units (for the 3D move)
    images: dict = None


def dilate(m, r):
    out = m.copy()
    for _ in range(int(r)):
        out = out | np.roll(out, 1, 0) | np.roll(out, -1, 0) | np.roll(out, 1, 1) | np.roll(out, -1, 1)
    return out


def edge(m):
    return m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))


def _band(a, m, fine, coarse):
    return inside.masked_blur(a, m, fine) - inside.masked_blur(a, m, coarse)


def find_part(view, model, ids, landmarks=None, grow=1.4, min_side=16):
    """The part's box in the photo (square, x0, y0, x1, y1 floats) and the photo pixels where the
    part is the nearest surface of the model."""
    tri = np.isin(model.labels, ids)
    if not tri.any():
        return None, 0
    vid = np.unique(model.F[tri])
    xy, z = view.project(model.V[vid])
    ok = z > 0
    if not ok.any():
        return None, 0
    W, H = view.size
    x0, y0 = np.clip(np.floor(xy[ok].min(0)).astype(int) - 1, 0, [W - 1, H - 1])
    x1, y1 = np.clip(np.ceil(xy[ok].max(0)).astype(int) + 2, 1, [W, H])
    if x1 <= x0 or y1 <= y0:
        return None, 0
    gy, gx = np.mgrid[y0:y1, x0:x1]
    px = np.stack([gx.ravel(), gy.ravel()], 1)
    C, d = view.rays(px + 0.5)
    _, _, face, _ = model.cast(C, d)
    vis = (face >= 0) & np.isin(model.labels[np.maximum(face, 0)], ids)
    n = int(vis.sum())
    if n == 0:
        return None, 0
    pts = px[vis].astype(float) + 0.5
    if landmarks:
        pts = np.concatenate([pts, np.asarray(landmarks, float).reshape(-1, 2)])
    lo, hi = pts.min(0), pts.max(0)
    c = (lo + hi) / 2
    side = max(float((hi - lo).max()) * (1 + grow), min_side)
    return (c[0] - side / 2, c[1] - side / 2, c[0] + side / 2, c[1] + side / 2), n


def zoom(view, model, ids, box, Z):
    """Photo and gray model close-ups of the box at Z x Z."""
    x0, y0, x1, y1 = box
    k = Z / (x1 - x0)                               # close-up pixels per photo pixel
    u = x0 + (np.arange(Z) + 0.5) / k
    v = y0 + (np.arange(Z) + 0.5) / k
    U, V = np.meshgrid(u, v)
    rgb = inside.bilinear(view.rgb.astype(float), U, V)
    pm = inside.bilinear(view.mask.astype(float)[..., None], U, V)[..., 0] > 0.5
    if view.ignore is not None:
        ign = inside.bilinear(view.ignore.astype(float)[..., None], U, V)[..., 0] > 0.5
    else:
        ign = np.zeros_like(pm)
    C, d = view.rays(np.stack([U.ravel(), V.ravel()], 1))
    z, nor, face, _ = model.cast(C, d)
    hit = (face >= 0).reshape(Z, Z)
    part = (hit.ravel() & np.isin(model.labels[np.maximum(face, 0)], ids)).reshape(Z, Z)
    _, R, _, _ = ta.camera_pose(view.cam, view.pan)
    ncam = (nor @ R).reshape(Z, Z, 3)
    lum = inside.luminance(rgb)
    both = hit & pm & ~ign
    if both.sum() < 30:
        return None
    c = inside.fit_light(lum[both], ncam[both])
    shade = np.where(hit, np.clip(c[0] + ncam @ c[1:], 1e-3, None), np.nan)
    zz = z.reshape(Z, Z)
    return {"rgb": rgb, "photo_mask": pm, "ignore": ign, "hit": hit, "part": part, "lum": lum, "shade": shade,
            "k": k, "light": c, "depth": float(np.nanmedian(zz[part])) if part.any() else float(np.nanmedian(zz))}


def slide(fp, fm, tm, w, max_shift):
    """Shift (dx, dy) that best lays the model's pattern fm, taken only over the part (mask tm), onto
    the photo's pattern fp (weighted by the window w): normalised cross-correlation of the part as a
    template, over every shift up to max_shift (FFT). Returns the shift and the correlation there."""
    F, Fi = np.fft.fft2, np.fft.ifft2
    t = tm.astype(float)
    n = t.sum()
    if n < 10:
        return (0.0, 0.0), 0.0, 0.0
    T = (fm - (fm * t).sum() / n) * t
    nt = np.sqrt((T * T).sum())
    P = fp * w
    if nt < 1e-9:
        return (0.0, 0.0), 0.0, 0.0
    cc = lambda a, b: np.real(Fi(F(a) * np.conj(F(b))))  # noqa: E731
    num = cc(P, T)
    s1, s2 = cc(P, t), cc(P * P, t)
    var = np.maximum(s2 - s1 * s1 / n, 1e-12)
    X = num / (nt * np.sqrt(var))
    Z = X.shape[0]
    s = np.fft.fftfreq(Z) * Z
    SY, SX = np.meshgrid(s, s, indexing="ij")
    X[(np.abs(SX) > max_shift) | (np.abs(SY) > max_shift)] = -np.inf
    iy, ix = np.unravel_index(np.argmax(X), X.shape)

    def sub(a, b, c):
        den = a - 2 * b + c
        return 0.0 if not np.isfinite(den) or abs(den) < 1e-12 else float(np.clip(0.5 * (a - c) / den, -0.5, 0.5))
    dy = s[iy] + sub(X[(iy - 1) % Z, ix], X[iy, ix], X[(iy + 1) % Z, ix])
    dx = s[ix] + sub(X[iy, (ix - 1) % Z], X[iy, ix], X[iy, (ix + 1) % Z])
    return (float(dx), float(dy)), float(X[iy, ix]), float(X[0, 0])


def check_view(view, model, part_ids, landmarks, bars, px_world):
    box, n = find_part(view, model, part_ids, landmarks)
    if box is None or n < bars.min_px:
        return None
    Z = bars.zoom
    zm = zoom(view, model, part_ids, box, Z)
    if zm is None or zm["part"].sum() < 30:
        return None
    k = zm["k"]
    part = zm["part"]
    size = math.sqrt(part.sum())                         # part size, close-up pixels
    # weights: round the part, fading out over about half its size
    keep = ~zm["ignore"]
    pm, hm = zm["photo_mask"] & keep, zm["hit"] & keep
    # 1. shape: local outline, weighted close round the part
    ws = inside.blur(dilate(part, max(2, int(0.2 * size))).astype(float), max(1.0, 0.1 * size))
    shape = float((ws * (pm & hm)).sum() / max((ws * (pm | hm)).sum(), 1e-9))
    # a wider window for finding how far the part must slide
    w = inside.blur(dilate(part, max(2, int(0.8 * size))).astype(float), max(1.0, 0.25 * size))
    # 2 and 3. place and detail: the light and dark band at the photo's own sharpness
    soft = 0.5 * k                                        # one photo pixel, in close-up pixels
    both = pm & hm
    lp = np.log(np.clip(zm["lum"], 1e-3, None))
    lm = np.log(np.where(zm["hit"], zm["shade"], 1e-3))
    coarse = max(3 * soft, 0.35 * size)
    fp = _band(lp, both, soft, coarse) + 0.6 * inside.blur(edge(pm).astype(float), soft)
    fm = _band(lm, both, soft, coarse) + 0.6 * inside.blur(edge(hm).astype(float), soft)
    tm = dilate(part, max(1, int(0.15 * size))) & hm
    (dx, dy), peak, at0 = slide(fp, fm, tm, w, max_shift=max(3.0, 0.9 * size))
    det_m = dilate(part, 2) & both
    a, b = fp[det_m], fm[det_m]
    detail = float(np.corrcoef(a, b)[0, 1]) if det_m.sum() > 20 and a.std() > 0 and b.std() > 0 else 0.0
    sure = True                        # is the place (slid or not) known?
    if peak < 0.4 or peak - at0 < 0.08:
        dx = dy = 0.0                  # no clearly better place
        sure = peak >= 0.6             # ... and the part's pattern sits well where it is
    elif dx or dy:
        # a slide must not spoil the outline: move the part alone and look again
        sh = (int(round(dy)), int(round(dx)))
        moved = fill_holes((hm & ~part) | (np.roll(part, sh, (0, 1)) & keep))
        w2 = np.maximum(ws, np.roll(ws, sh, (0, 1)))
        s0 = float((w2 * (pm & hm)).sum() / max((w2 * (pm | hm)).sum(), 1e-9))
        s1 = float((w2 * (pm & moved)).sum() / max((w2 * (pm | moved)).sum(), 1e-9))
        gain = peak - at0
        if s1 < s0 - (0.08 if gain >= 0.4 else 0.02):
            dx = dy = 0.0              # the part's own pattern is wrong, so it can't be placed by it
            sure = False
    share = math.hypot(dx, dy) / size
    place = max(0.0, 1.0 - share)
    score = 100.0 * shape * shape * place * (0.5 + 0.5 * max(0.0, detail))
    _, R, _, _ = ta.camera_pose(view.cam, view.pan)
    pw = px_world(view, zm["depth"]) / k                  # world units per close-up pixel
    world = np.stack([R[:, 0] * pw, -R[:, 1] * pw])       # rows: what one close-up pixel right / down is in 3D
    return PartView(view.name, box, n, shape, detail, (dx / k, dy / k), share, place, score, world,
                    {"rgb": zm["rgb"], "photo_mask": zm["photo_mask"], "hit": zm["hit"], "part": part,
                     "shade": zm["shade"], "slide_zoom": (dx, dy), "peak": peak, "at0": at0, "sure": sure})


def px_world(view, depth):
    w, h = view.size
    f = view.lens / 36.0 * max(w, h)
    return depth / f


@dataclass
class PartResult:
    part: Part
    views: list
    score: float = float("nan")
    shape: float = float("nan")
    detail: float = float("nan")
    slide_share: float = float("nan")
    move: np.ndarray = None     # 3D move that lays the model part onto the photos (world units)
    verdict: list = field(default_factory=list)


@dataclass
class DeepResult:
    parts: list
    scale: float
    bars: Bars
    whole: dict = field(default_factory=dict)
    unit: str = "m"

    def worst(self):
        return sorted(self.parts, key=lambda p: (np.isnan(p.score), p.score))

    def _len(self, x):
        if self.unit == "m":
            return f"{x * 100:.1f} cm" if abs(x) >= 0.01 else f"{x * 1000:.0f} mm"
        return f"{x:.3f}"

    def report(self, axes_words=None):
        L = ["Deep Detail Check (each small part zoomed in and scored on its own)", ""]
        if self.whole:
            L.append(f"whole outline for comparison: {self.whole.get('overlap', float('nan')):.1%} overlap")
            L.append("")
        L.append(f"{'part':<14}{'score':>6}{'views':>6}{'shape':>7}{'slide':>7}{'detail':>8}  verdict (worst first)")
        for p in self.worst():
            if not p.views:
                L.append(f"{p.part.name:<14}{'-':>6}{0:>6}  not seen closely enough in any photo")
                continue
            L.append(f"{p.part.name:<14}{p.score:6.0f}{len(p.views):6d}{p.shape:7.0%}{p.slide_share:7.0%}{p.detail:8.2f}  "
                     f"{'; '.join(p.verdict) or 'ok'}")
        L.append("")
        L.append(f"score = 100 x shape² x place x (0.5 + 0.5 x detail), median over the views that see the part; passes at "
                 f"{self.bars.score:.0f}. shape = local outline overlap round the part; slide = how far the part must "
                 f"move to sit on the photo, as a share of its size; detail = light and dark match inside it.")
        moves = [p for p in self.parts if p.move is not None and p.views]
        if moves:
            L.append("")
            for p in moves:
                L.append(f"{p.part.name}: to sit on the photos it would move {self._len(float(np.linalg.norm(p.move)) * self.scale)} "
                         f"({_words(p.move, axes_words)})")
        return L


def _words(m, axes_words=None):
    """A 3D move in plain words, e.g. 'mostly to its left, a little up'."""
    names = axes_words or (("+x", "-x"), ("+y", "-y"), ("+z", "-z"))
    n = float(np.linalg.norm(m))
    if n < 1e-12:
        return "none"
    out = []
    for a in np.argsort(-np.abs(m)):
        f = abs(m[a]) / n
        if f < 0.3:
            continue
        out.append(("mostly " if f > 0.75 else "") + names[a][0 if m[a] > 0 else 1])
    return ", ".join(out)


def check(views, model, parts, scale=1.0, bars=Bars(), landmarks=None, whole=None, unit="m", log=print):
    """Run the check for every part over every view. landmarks: {view name: {landmark: (x, y)}}."""
    res = DeepResult([], scale, bars, whole or {}, unit)
    for part in parts:
        ids = [model.names.index(r) for r in part.regions if r in model.names]
        pr = PartResult(part, [])
        for v in views:
            lm = [(landmarks or {}).get(v.name, {}).get(n) for n in part.landmarks]
            lm = [p for p in lm if p is not None]
            pv = check_view(v, model, ids, lm, bars, px_world)
            if pv is not None:
                pr.views.append(pv)
        if pr.views:
            pr.score = float(np.median([p.score for p in pr.views]))
            pr.shape = float(np.median([p.shape for p in pr.views]))
            pr.detail = float(np.median([p.detail for p in pr.views]))
            placed = [p for p in pr.views if p.images["sure"]]
            pr.slide_share = float(np.median([p.slide_share for p in placed])) if placed else 0.0
            # the 3D move: each view's slide is the move seen on its image plane
            # (only views where the part's place is known: slid clearly, or clearly in place)
            if len(placed) >= 2:
                b = np.concatenate([np.array(p.images["slide_zoom"]) for p in placed])
                A_ = np.concatenate([p.world / np.linalg.norm(p.world, axis=1, keepdims=True) for p in placed])
                b_ = b * np.concatenate([np.linalg.norm(p.world, axis=1) for p in placed])
                pr.move = np.linalg.lstsq(A_, b_, rcond=None)[0]
            if pr.score < bars.score:
                if pr.shape < bars.shape:
                    pr.verdict.append("outline off")
                if pr.slide_share > bars.place:
                    pr.verdict.append("in the wrong place")
                if pr.detail < bars.detail:
                    pr.verdict.append("detail doesn't match")
                if not pr.verdict:
                    pr.verdict.append("weak overall")
        if log:
            log(f"  {part.name}: {len(pr.views)} views, score {pr.score:.0f}")
        res.parts.append(pr)
    return res


def sheet(res, path, per_part=3, tile=150):
    """Close-ups, worst parts first: per view the photo, the gray model, and the outlines (green both,
    red photo only, blue model only, the part outlined in yellow)."""
    rows = []
    font = inside._font(13)
    for p in res.worst():
        if not p.views:
            continue
        pv = sorted(p.views, key=lambda q: q.score)[:per_part]
        row = Image.new("RGB", (tile * 3 * per_part + 170, tile + 22), (20, 20, 20))
        d = ImageDraw.Draw(row)
        d.text((6, 4), p.part.name, fill=(255, 255, 255), font=inside._font(15))
        d.text((6, 26), f"score {p.score:.0f}", fill=(255, 150, 130) if p.verdict else (150, 230, 150), font=font)
        y = 46
        for vtxt in (p.verdict or ["ok"]):
            d.text((6, y), vtxt, fill=(220, 220, 220), font=font)
            y += 17
        x = 170
        for q in pv:
            im = q.images
            rgb = Image.fromarray(np.clip(im["rgb"], 0, 255).astype(np.uint8))
            s = im["shade"]
            g = np.where(np.isfinite(s), s, np.nan)
            lo, hi = np.nanpercentile(g, 2), np.nanpercentile(g, 98)
            gray = np.where(np.isfinite(g), np.clip((g - lo) / max(hi - lo, 1e-9), 0, 1) * 200 + 35, 238)
            gimg = Image.fromarray(gray.astype(np.uint8)).convert("RGB")
            pm, hm = im["photo_mask"], im["hit"]
            ov = np.zeros(pm.shape + (3,), np.uint8) + 25
            ov[pm & hm] = (40, 160, 70)
            ov[pm & ~hm] = (220, 50, 40)
            ov[~pm & hm] = (50, 100, 230)
            ov[edge(im["part"])] = (255, 230, 60)
            for t, lab in ((rgb, f"{q.view} photo"), (gimg, f"gray model {q.score:.0f}"), (Image.fromarray(ov), "outlines")):
                t = t.resize((tile, tile), Image.LANCZOS)
                row.paste(t, (x, 22))
                d.text((x + 3, 4), lab, fill=(230, 230, 230), font=font)
                x += tile
        rows.append(row)
    W = max(r.size[0] for r in rows) if rows else 600
    head = 30
    out = Image.new("RGB", (W, head + sum(r.size[1] for r in rows)), (20, 20, 20))
    ImageDraw.Draw(out).text((8, 7), "Deep Detail Check: each part zoomed in, worst first. Outlines: green both, red photo only, "
                                     "blue model only, yellow = the part.", fill=(255, 255, 255), font=inside._font(14))
    y = head
    for r in rows:
        out.paste(r, (0, y))
        y += r.size[1]
    out.save(path)
    return out
