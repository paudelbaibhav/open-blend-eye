"""Environment eye: judges a set the way the storyboard will use it (build log step 45).

A dragon is judged against its sheet; a set has no sheet. It is judged against the shots. For each
storyboard still it measures, from the camera and the render:

- framing: each dragon the shot is about is on screen, not cut off, and its height on screen fits the
  kind of shot (a wide shot keeps them small so the peak reads huge; a medium shot fills a third to
  three quarters of the frame);
- scale: in wide shots the peak stands several dragons tall on screen (the storyboard's 'make two big
  dragons look big' problem);
- skyline: the peak's outline against the sky is jagged, not a smooth cone (top edge of the projected
  rock, measured column by column: how far it climbs and falls compared with its height);
- palette: dusk shots have a warm horizon and cool upper sky at a mid brightness; storm shots are dark
  and grey; the turning shot sits between;
- readability: each dragon stands apart from what is behind it (brightness and colour difference
  between the dragon and a ring around it), so the set never swallows the characters.

Scores are 0-100 per check; a shot's score is their mean, and the set's score the mean of the shots.

    from openblendeye.env_eye import judge_shot
    report = judge_shot(scene, camera, image_path, dragons={"fire": [obs]}, rocks=[peak], shot=..., eye=...)
"""

import colorsys
import math

import numpy as np
from PIL import Image


def _band(v, lo, hi, soft=None):
    """100 inside [lo, hi], falling to 0 over `soft` outside."""
    soft = soft or max(1e-6, (hi - lo) * 0.75)
    if lo <= v <= hi:
        return 100.0
    d = lo - v if v < lo else v - hi
    return max(0.0, 100.0 * (1 - d / soft))


def points(obs, depsgraph, n=6000, seed=0):
    """World positions of up to n vertices sampled over the objects (evaluated)."""
    rng = np.random.default_rng(seed)
    out = []
    for ob in obs:
        if ob.type != "MESH":
            continue
        ev = ob.evaluated_get(depsgraph)
        me = ev.to_mesh()
        k = len(me.vertices)
        if k:
            co = np.empty(k * 3)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            if k > n:
                co = co[rng.choice(k, n, replace=False)]
            M = np.array(ev.matrix_world)
            out.append(co @ M[:3, :3].T + M[:3, 3])
        ev.to_mesh_clear()
    return np.concatenate(out) if out else np.zeros((0, 3))


def project(scene, cam, P):
    """Normalised screen coords (x right, y up, 0..1) and a mask of points in front of the camera."""
    M = np.array(cam.matrix_world.inverted())
    c = P @ M[:3, :3].T + M[:3, 3]
    z = -c[:, 2]
    front = z > 0.05
    cd = cam.data
    rx, ry = scene.render.resolution_x, scene.render.resolution_y
    aspect = rx / ry
    if cd.sensor_fit == "VERTICAL":
        sh = cd.sensor_height
        sw = sh * aspect
    else:
        sw = cd.sensor_width
        sh = sw / aspect
    f = cd.lens
    with np.errstate(divide="ignore", invalid="ignore"):
        x = 0.5 + (c[:, 0] / z) * f / sw + cd.shift_x
        y = 0.5 + (c[:, 1] / z) * f / sh + cd.shift_y * aspect
    return np.stack([x, y], 1), front


def framing(scr, front, kind, ranges):
    ok = front & np.isfinite(scr).all(1)
    if ok.sum() < 20:
        return {"on_screen": 0.0, "height": 0.0, "cut": ["all"], "score": 0.0}
    s = scr[ok]
    inside = (s[:, 0] >= 0) & (s[:, 0] <= 1) & (s[:, 1] >= 0) & (s[:, 1] <= 1)
    share = float(inside.mean())
    si = s[inside] if inside.any() else s
    h = float(np.clip(si[:, 1].max(), 0, 1) - np.clip(si[:, 1].min(), 0, 1)) if inside.any() else 0.0
    cut = []
    for nm, m in (("left", s[:, 0] < 0), ("right", s[:, 0] > 1), ("bottom", s[:, 1] < 0), ("top", s[:, 1] > 1)):
        if m.mean() > 0.02:
            cut.append(nm)
    lo, hi = ranges.get(kind, [0.05, 0.9])
    hs = _band(h, lo, hi)
    # close shots may crop on purpose: only penalise missing dragons there
    vis = 100.0 * min(1.0, share / (0.35 if kind == "close" else 0.92))
    return {"on_screen": round(share, 3), "height": round(h, 3), "cut": cut,
            "score": round(0.5 * hs + 0.5 * vis, 1), "centre": [round(float(v), 3) for v in si.mean(0)]}


def skyline(scr, front, cols=160):
    ok = front & np.isfinite(scr).all(1)
    s = scr[ok]
    s = s[(s[:, 0] >= 0) & (s[:, 0] <= 1)]
    if len(s) < 50:
        return None
    idx = np.clip((s[:, 0] * cols).astype(int), 0, cols - 1)
    top = np.full(cols, np.nan)
    for i in range(cols):
        m = idx == i
        if m.any():
            top[i] = s[m, 1].max()
    v = top[~np.isnan(top)]
    if len(v) < 10:
        return None
    rng_ = float(v.max() - np.percentile(v, 5))
    tv = float(np.abs(np.diff(v)).sum())
    ratio = tv / max(2 * rng_, 1e-3)
    # count clear tips: local maxima standing 1.5% of the frame above both neighbours' valleys
    tips = 0
    for i in range(2, len(v) - 2):
        if v[i] >= v[i - 2:i + 3].max() and v[i] - min(v[max(0, i - 8):i].min(), v[i + 1:i + 9].min()) > 0.015:
            tips += 1
    return {"ratio": round(ratio, 2), "tips": tips, "height": round(float(min(1.0, v.max()) - max(0.0, np.percentile(v, 5))), 3)}


def image_stats(path):
    im = np.asarray(Image.open(path).convert("RGB"), float) / 255.0
    luma = 0.2126 * im[..., 0] + 0.7152 * im[..., 1] + 0.0722 * im[..., 2]
    mx = im.max(-1)
    mn = im.min(-1)
    sat = np.where(mx > 1e-4, (mx - mn) / np.maximum(mx, 1e-4), 0)
    # hue in degrees
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    d = np.maximum(mx - mn, 1e-6)
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    return im, luma, sat, h


def palette(path, mood, eye):
    im, luma, sat, hue = image_stats(path)
    H = luma.shape[0]
    top = slice(0, H // 3)
    warm = ((hue < 50) | (hue > 340)) & (sat > 0.22) & (luma > 0.25)
    cool = (hue > 185) & (hue < 300) & (sat > 0.12)
    res = {"luma": round(float(luma.mean()), 3), "sat": round(float(sat.mean()), 3),
           "warm_share": round(float(warm.mean()), 3), "cool_top": round(float(cool[top].mean()), 3),
           "contrast": round(float(np.percentile(luma, 95) - np.percentile(luma, 5)), 3)}
    t = eye.get(mood, {})
    parts = []
    if "luma" in t:
        parts.append(_band(res["luma"], *t["luma"]))
    if mood == "dusk":
        parts.append(min(100.0, 100 * res["warm_share"] / t.get("warm_horizon_min", 0.08)))
        parts.append(min(100.0, 100 * res["cool_top"] / t.get("cool_top_min", 0.05)) if res["cool_top"] < t.get("cool_top_min", 0.05) else 100.0)
    if mood == "storm":
        parts.append(_band(res["sat"], 0.0, t.get("sat_max", 0.28)))
    parts.append(_band(res["contrast"], 0.35, 0.95))
    res["score"] = round(float(np.mean(parts)), 1)
    return res


def readability(path, scr, front):
    """Brightness/colour difference between a dragon's pixels and a ring around them."""
    im, luma, sat, hue = image_stats(path)
    H, W = luma.shape
    ok = front & np.isfinite(scr).all(1)
    s = scr[ok]
    s = s[(s[:, 0] >= 0) & (s[:, 0] < 1) & (s[:, 1] >= 0) & (s[:, 1] < 1)]
    if len(s) < 50:
        return None
    xs = (s[:, 0] * W).astype(int)
    ys = ((1 - s[:, 1]) * H).astype(int)
    m = np.zeros((H, W), bool)
    m[np.clip(ys, 0, H - 1), np.clip(xs, 0, W - 1)] = True
    ndimage = _ndimage()
    core = ndimage.binary_closing(ndimage.binary_dilation(m, iterations=2), iterations=3)
    core = ndimage.binary_erosion(core, iterations=1)
    ring = ndimage.binary_dilation(core, iterations=max(4, W // 60)) & ~ndimage.binary_dilation(core, iterations=3)
    if core.sum() < 30 or ring.sum() < 30:
        return None
    dl = abs(float(luma[core].mean() - luma[ring].mean()))
    dc = float(np.linalg.norm(im[core].mean(0) - im[ring].mean(0)))
    return {"d_luma": round(dl, 3), "d_colour": round(dc, 3), "value": round(dl + 0.5 * dc, 3)}


class _NumpyMorph:
    """The three scipy.ndimage calls this eye uses, in numpy (cross-shaped step, outside counts as
    empty), for machines without scipy (step 47's cloud machine had none, and nothing new is
    installed)."""

    @staticmethod
    def _step(m, grow):
        p = np.pad(m, 1, constant_values=False)
        c, u, d, l, r = p[1:-1, 1:-1], p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]
        return (c | u | d | l | r) if grow else (c & u & d & l & r)

    def binary_dilation(self, m, iterations=1):
        for _ in range(iterations):
            m = self._step(m, True)
        return m

    def binary_erosion(self, m, iterations=1):
        for _ in range(iterations):
            m = self._step(m, False)
        return m

    def binary_closing(self, m, iterations=1):
        return self.binary_erosion(self.binary_dilation(m, iterations), iterations)


def _ndimage():
    try:
        from scipy import ndimage
        return ndimage
    except ImportError:
        return _NumpyMorph()


def judge_shot(scene, depsgraph, cam, image, dragons, rocks, shot, eye):
    rep = {"shot": shot["name"], "mood": shot["mood"], "kind": shot["kind"], "checks": {}}
    scores = []
    ranges = eye["dragon_height"]
    heights = {}
    for name, obs in dragons.items():
        if name not in shot["dragons"]:
            continue
        P = points(obs, depsgraph, 8000, seed=len(name))
        scr, fr = project(scene, cam, P)
        fm = framing(scr, fr, shot["kind"], ranges)
        heights[name] = fm["height"]
        rd = readability(image, scr, fr)
        if rd is not None:
            fm["readability"] = rd
            fm["read_score"] = round(min(100.0, 100 * rd["value"] / eye.get("readability_min", 0.12)), 1)
            scores.append(fm["read_score"])
        rep["checks"][f"frame_{name}"] = fm
        scores.append(fm["score"])
    if rocks:
        P = points(rocks, depsgraph, 40000, seed=3)
        scr, fr = project(scene, cam, P)
        sk = skyline(scr, fr)
        if sk and shot["kind"] in ("wide",):
            sk["score"] = round(min(100.0, max(0.0, (sk["ratio"] - 1.0) / max(eye["skyline_jag_min"], 1e-3) * 100)), 1)
            rep["checks"]["skyline"] = sk
            scores.append(sk["score"])
            need = eye.get("scale_ratio_min", {}).get(shot["kind"])
            if need and heights.get("fire"):
                ratio = sk["height"] / max(heights["fire"], 1e-3)
                rep["checks"]["scale"] = {"peak_over_dragon": round(ratio, 2),
                                          "score": round(min(100.0, 100 * ratio / need), 1)}
                scores.append(rep["checks"]["scale"]["score"])
    pal = palette(image, shot["mood"], eye)
    rep["checks"]["palette"] = pal
    scores.append(pal["score"])
    rep["score"] = round(float(np.mean(scores)), 1) if scores else 0.0
    return rep


def notes(rep):
    """Plain-language problems for one shot report, worst first."""
    out = []
    for k, c in rep["checks"].items():
        if k.startswith("frame_"):
            nm = k[6:]
            if c["on_screen"] < 0.9 and rep["kind"] != "close":
                out.append((c["score"], f"{nm} dragon {int(100 * (1 - c['on_screen']))}% off screen ({', '.join(c['cut'])})"))
            if c.get("read_score", 100) < 100:
                out.append((c["read_score"], f"{nm} dragon blends into the background (difference {c['readability']['value']})"))
            if c["score"] < 75:
                out.append((c["score"], f"{nm} dragon height on screen {c['height']}"))
        elif k == "skyline" and c["score"] < 75:
            out.append((c["score"], f"peak outline too smooth (ratio {c['ratio']}, tips {c['tips']})"))
        elif k == "scale" and c["score"] < 75:
            out.append((c["score"], f"peak only {c['peak_over_dragon']} dragons tall on screen"))
        elif k == "palette" and c["score"] < 75:
            out.append((c["score"], f"palette off for {rep['mood']}: luma {c['luma']}, sat {c['sat']}, warm {c['warm_share']}, cool top {c['cool_top']}, contrast {c['contrast']}"))
    return [t for _, t in sorted(out)]
