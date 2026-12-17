"""Photo eye: does a frame read like a photograph? Checks taken from car_photoreal/REFERENCE.md.

Each check gives 0-100. They are measured, not judged, so they catch the plain giveaways
(flat plastic patches, dead blacks, no grain, no warm/cool split) and leave taste to the look.

checks
- exposure:   mid-tones where a photographer would put them (mean 0.25-0.55 in display values)
- clipping:   few blown highlights and few crushed shadows
- range:      a real tonal range from deep shade to bright highlight
- texture:    fine detail across the ground and hills (high-frequency energy outside the sky)
- flat:       few large patches with no texture at all, the clearest sign of CG (facets, plastic)
- grain:      a faint noise floor even in smooth areas, as every real sensor has
- warmth:     golden hour: highlights warmer than shadows
- vignette:   corners a little darker than the centre
- flicker:    (over a sequence) brightness steady from frame to frame inside a shot
"""
import json
import sys

import cv2
import numpy as np


def _ramp(v, lo, hi):
    return float(np.clip((v - lo) / (hi - lo), 0, 1)) * 100


def _band(v, lo0, lo1, hi1, hi0):
    if v < lo1:
        return _ramp(v, lo0, lo1)
    if v > hi1:
        return 100 - _ramp(v, hi1, hi0)
    return 100.0


def load(path, width=960):
    im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    im = im[..., :3].astype(np.float32) / (65535.0 if im.dtype == np.uint16 else 255.0)
    h, w = im.shape[:2]
    if w != width:
        im = cv2.resize(im, (width, int(h * width / w)), interpolation=cv2.INTER_AREA)
    return im


def sky_mask(im):
    """Bright, smooth, bluish/white regions touching the top: the sky."""
    b, g, r = im[..., 0], im[..., 1], im[..., 2]
    lum = im.mean(axis=2)
    lap = np.abs(cv2.Laplacian(lum, cv2.CV_32F, ksize=3))
    cand = ((lum > 0.55) & (b >= r - 0.05) & (cv2.GaussianBlur(lap, (0, 0), 3) < 0.02)).astype(np.uint8)
    n, lab = cv2.connectedComponents(cand)
    top = set(np.unique(lab[0, :])) - {0}
    return np.isin(lab, list(top))


def check(path):
    im = load(path)
    lum = im @ np.array([0.0722, 0.7152, 0.2126], np.float32)
    sky = sky_mask(im)
    land = ~sky
    out = {}
    out["exposure"] = _band(float(lum.mean()), 0.12, 0.25, 0.55, 0.75)
    blown = float((lum > 0.985).mean())
    crushed = float((lum < 0.015).mean())
    out["clipping"] = 100 - _ramp(blown + crushed, 0.01, 0.08)
    p2, p98 = np.percentile(lum[land] if land.any() else lum, (2, 98))
    out["range"] = _ramp(float(p98 - p2), 0.35, 0.75)
    hf = np.abs(lum - cv2.GaussianBlur(lum, (0, 0), 1.2))
    tex = float(hf[land].mean()) if land.any() else float(hf.mean())
    out["texture"] = _ramp(tex, 0.004, 0.016)
    # flat: 24 px tiles (on a 960-wide frame) with almost no local detail, sky left out
    t = 24
    h, w = lum.shape
    flat, tiles = 0, 0
    for y in range(0, h - t + 1, t):
        for x in range(0, w - t + 1, t):
            if sky[y:y + t, x:x + t].mean() > 0.3:
                continue
            tiles += 1
            if hf[y:y + t, x:x + t].mean() < 0.0025:
                flat += 1
    flat_share = flat / max(tiles, 1)
    out["flat"] = 100 - _ramp(flat_share, 0.05, 0.40)
    # grain: noise floor in the smoothest 10% of land tiles
    smooth = cv2.GaussianBlur(hf, (0, 0), 6)
    floor = float(np.percentile(hf[land], 10)) if land.any() else 0.0
    out["grain"] = _ramp(floor, 0.0006, 0.003)
    warm = im[..., 2] - im[..., 0]
    hi, lo = lum > np.percentile(lum, 80), lum < np.percentile(lum, 20)
    split = float(warm[hi & land].mean() - warm[lo & land].mean()) if (hi & land).any() and (lo & land).any() else 0.0
    out["warmth"] = _ramp(split, 0.0, 0.10)
    c = lum[h // 3:2 * h // 3, w // 3:2 * w // 3].mean()
    k = h // 6
    corners = np.mean([lum[:k, :k].mean(), lum[:k, -k:].mean(), lum[-k:, :k].mean(), lum[-k:, -k:].mean()])
    fall = float(1 - corners / max(c, 1e-6))
    out["vignette"] = _band(fall, -0.3, 0.03, 0.45, 0.8)
    out["_raw"] = {"mean": round(float(lum.mean()), 3), "blown": round(blown, 4), "crushed": round(crushed, 4),
                   "range": round(float(p98 - p2), 3), "texture": round(tex, 4), "flat_share": round(flat_share, 3),
                   "grain_floor": round(floor, 5), "warm_split": round(split, 3), "corner_falloff": round(fall, 3),
                   "sky_share": round(float(sky.mean()), 3)}
    return out


def flicker(paths, shots=None):
    """Brightness jumps between neighbouring frames inside one shot (0-100, 100 = steady)."""
    m = [float(load(p, 320).mean()) for p in paths]
    jumps = [abs(b - a) for a, b in zip(m, m[1:])]
    if shots:
        jumps = [j for j, cut in zip(jumps, shots) if not cut]
    worst = max(jumps) if jumps else 0.0
    return 100 - _ramp(worst, 0.01, 0.05), worst


def score(res):
    keys = [k for k in res if not k.startswith("_")]
    return round(sum(res[k] for k in keys) / len(keys), 1)


if __name__ == "__main__":
    tot = []
    for p in sys.argv[1:]:
        r = check(p)
        s = score(r)
        tot.append(s)
        print(p.split("/")[-1], s, json.dumps({k: round(v, 1) for k, v in r.items() if not k.startswith("_")}), r["_raw"])
    print("photo eye mean", round(sum(tot) / max(len(tot), 1), 1))
