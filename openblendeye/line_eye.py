"""The line eye (build log step 35): the head as a pencil sketch, checked against the sheet's sketch.

Baibhav's idea (Dec 15): "grayscale it and find outlines like a pencil sketch so you find even a
simple inside drawing like all the sketch of the dragon outlines". An artist judges a model's drawing
before its paint: the outline, and the inside lines (the jaw line, the brow, the scale edges, the belly
plates, the edges of the crown plates). The sheet is hand-drawn, so its curves are calm and bend all
along; a model made of boxes and blades has straight runs and hard corners. None of the other eyes
looks at lines.

What it does, the same code on the sheet's head panels and on our painted pictures:

1. ours is turned and scaled onto the sheet's panel (eye and snout tip on top of the sheet's, eyes on
   eyes from the front), so the two drawings lie on one page;
2. grayscale, then a pencil sketch: the picture divided by a blurred copy of itself ("colour dodge"),
   so every line darker than its neighbourhood comes out, whatever the paint's colour; the outline is
   the edge of the head's mask;
3. measures:
   * outline match: how much of our outline lies on the sheet's outline and the other way (F score,
     within 4% of the eye-to-snout length);
   * inside lines: the same for the inside lines, looser (8%), because single scales never land on
     the sheet's single scales; plus how much inside line there is against the sheet (line density);
   * calm curves: along the outline (the panel's frame left out), how much of all the bending happens
     in hard corners (over 30 degrees within 2% of the eye-to-snout length) rather than spread along
     the line: a hand-drawn line bends all along, boxes and blades bend only at their corners;
   * scale pattern: how the inside lines are oriented (a hand-drawn scale is an arc, so its lines run
     every way; tiles and stripes favour a few directions), as a histogram distance.

    python -m openblendeye.line_eye VIEWS_DIR [--draw out.png] [--json out.json]
"""

import json
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from openblendeye import gap_eye as GE  # noqa: E402

VIEWS = ("side", "34", "front", "mouth")


def align(view, d):
    """Our picture, mask turned onto the sheet's panel (2-point similarity)."""
    sim, sm, sp, _ = GE.load(view)
    im, m, p, _ = GE.load(view, d)
    a, b = ("eye_L", "eye_R") if view == "front" else ("eye_L", "snout_tip")
    src = np.float32([p[a], p[b]])
    dst = np.float32([sp[a], sp[b]])
    M, _ = cv2.estimateAffinePartial2D(src.reshape(-1, 1, 2), dst.reshape(-1, 1, 2))
    if M is None:  # two points: solve the similarity directly
        v0, v1 = src[1] - src[0], dst[1] - dst[0]
        s = np.linalg.norm(v1) / np.linalg.norm(v0)
        ang = np.arctan2(v1[1], v1[0]) - np.arctan2(v0[1], v0[0])
        R = s * np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]])
        M = np.c_[R, dst[0] - R @ src[0]]
    h, w = sim.shape[:2]
    bg = np.median(np.r_[sim[:6].reshape(-1, 3), sim[:, :6].reshape(-1, 3)], 0)
    wi = cv2.warpAffine(im, M, (w, h), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT, borderValue=bg.tolist())
    wm = cv2.warpAffine(m.astype(np.uint8), M, (w, h), flags=cv2.INTER_NEAREST) > 0
    wi[~wm] = bg.astype(np.uint8)
    return wi, wm, sp


def sketch(im, m, D):
    """Pencil sketch of a picture: (outline pixels, inside line pixels, sketch picture 0-255)."""
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32) + 4
    sig = max(1.5, 0.025 * D)
    blur = cv2.GaussianBlur(g, (0, 0), sig)
    dodge = np.clip(g / blur, 0, 1.2)
    lines = (dodge < 0.82) & m
    # the outline: the mask's edge, a pixel wide; inside lines keep off it
    k = np.ones((3, 3), np.uint8)
    mm = m.astype(np.uint8)
    outline = (mm - cv2.erode(mm, k)).astype(bool)
    inner_zone = cv2.erode(mm, k, iterations=max(2, int(0.03 * D))).astype(bool)
    lines &= inner_zone
    lines = cv2.morphologyEx(lines.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)).astype(bool)
    try:
        thin = cv2.ximgproc.thinning(lines.astype(np.uint8) * 255) > 0
    except AttributeError:
        thin = GE._thin(lines.astype(np.uint8)) > 0
    pic = (np.clip(dodge, 0, 1) * 255).astype(np.uint8)
    pic[~m] = 255
    return outline, thin, pic


def fscore(a, b, tol):
    """F score of two line sets (pixels) within tol pixels."""
    if a.sum() == 0 or b.sum() == 0:
        return 0.0
    da = cv2.distanceTransform((~a).astype(np.uint8), cv2.DIST_L2, 3)
    db = cv2.distanceTransform((~b).astype(np.uint8), cv2.DIST_L2, 3)
    p = float((db[a] <= tol).mean())
    r = float((da[b] <= tol).mean())
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def straight_share(m, D):
    """Share of the outline that runs dead straight over 0.12 D (no bend over 4 degrees per step), and
    how much of all the bending happens in hard corners (over 30 degrees in one step of 0.02 D).
    The picture's frame (where the panel cuts the neck) is not outline and is left out."""
    cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cs:
        return 0.0, 0.0
    c = max(cs, key=cv2.contourArea)[:, 0, :].astype(np.float32)
    rows = np.flatnonzero(m.any(1))
    y0, y1 = rows.min(), rows.max()
    h, w = m.shape
    on_frame = (c[:, 0] <= 2) | (c[:, 0] >= w - 3) | (c[:, 1] <= y0 + 2) | (c[:, 1] >= y1 - 2)
    # resample every 0.02 D
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    step = 0.02 * D
    t = np.arange(0, seg[-1], step)
    pts = np.c_[np.interp(t, seg, c[:, 0]), np.interp(t, seg, c[:, 1])]
    d = np.diff(pts, axis=0)
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
    turn = np.abs((np.diff(ang) + 180) % 360 - 180)
    # samples on the frame: drop them (and the turns next to them)
    near = np.interp(t, seg, on_frame.astype(np.float32)) > 0.01
    keep = ~(near[1:-1] | near[:-2] | near[2:])
    if keep.sum() < 10:
        return 0.0, 0.0
    corner = float(turn[keep & (turn > 30)].sum() / max(turn[keep].sum(), 1e-6))
    calm = (turn < 4.0) & keep
    run = int(round(0.12 / 0.02))
    straight = np.zeros_like(calm)
    i = 0
    while i < len(calm):
        j = i
        while j < len(calm) and calm[j]:
            j += 1
        if j - i >= run:
            straight[i:j] = True
        i = max(j, i + 1)
    return float(straight[keep].mean()), corner


def orient_hist(lines, im):
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
    a = (np.degrees(np.arctan2(gy[lines], gx[lines])) % 180)
    h, _ = np.histogram(a, bins=12, range=(0, 180))
    return h / max(h.sum(), 1)


def measure_pair(view, d):
    sim, sm, sp, _ = GE.load(view)
    sm = GE.clip_like_sheet(sm, sp, view)
    oim, om, _ = align(view, d)
    om = GE.clip_like_sheet(om, sp, view)
    D = GE.unit(sp, view)
    so, si, spic = sketch(sim, sm, D)
    oo, oi, opic = sketch(oim, om, D)
    st_s, kink_s = straight_share(sm, D)
    st_o, kink_o = straight_share(om, D)
    hs, ho = orient_hist(si, sim), orient_hist(oi, oim)
    dens_s = si.sum() / max(sm.sum(), 1)
    dens_o = oi.sum() / max(om.sum(), 1)
    return {"outline": round(fscore(oo, so, 0.04 * D), 3), "inside": round(fscore(oi, si, 0.08 * D), 3),
            "density": round(float(dens_o / max(dens_s, 1e-6)), 3),
            "straight": round(st_o, 3), "straight_sheet": round(st_s, 3),
            "corners": round(kink_o, 3), "corners_sheet": round(kink_s, 3),
            "pattern": round(float(0.5 * np.abs(hs - ho).sum()), 3)}, (spic, opic, so, si, oo, oi)


def judge(d):
    per = {}
    for v in VIEWS:
        per[v], _ = measure_pair(v, d)
    mean = lambda k: float(np.mean([per[v][k] for v in VIEWS]))
    rows = []
    o = mean("outline")
    rows.append({"check": "outline lines", "err": round((0.85 - o) / 0.15, 2), "flag": o < 0.70, "sign": -1, "fix": None,
                 "says": "the outline leaves the sheet's pencil outline (F %.2f)" % o, "detail": {v: per[v]["outline"] for v in VIEWS}})
    i = mean("inside")
    rows.append({"check": "inside lines", "err": round((0.80 - i) / 0.15, 2), "flag": i < 0.65, "sign": -1, "fix": None,
                 "says": "the inside drawing (jaw, brow, scales, plates) misses the sheet's (F %.2f)" % i,
                 "detail": {v: per[v]["inside"] for v in VIEWS}})
    dn = mean("density")
    e = abs(np.log(max(dn, 1e-3))) / np.log(1.5)
    rows.append({"check": "line density", "err": round(float(e), 2), "flag": bool(e > 1), "sign": 1 if dn > 1 else -1,
                 "fix": "plate_size", "says": "%s inside lines than the sheet (x%.2f)" % ("more" if dn > 1 else "fewer", dn),
                 "detail": {v: per[v]["density"] for v in VIEWS}})
    so, ss = mean("corners"), mean("corners_sheet")
    e = max(0.0, so - ss) / 0.04
    rows.append({"check": "calm curves", "err": round(e, 2), "flag": e > 1, "sign": 1, "fix": "curve_calm",
                 "says": "%.0f%% of the outline's bending is in hard corners (sheet %.0f%%): too geometric" % (100 * so, 100 * ss),
                 "detail": {v: (per[v]["corners"], per[v]["corners_sheet"], per[v]["straight"]) for v in VIEWS}})
    pt = mean("pattern")
    rows.append({"check": "scale pattern", "err": round(pt / 0.10, 2), "flag": pt > 0.10, "sign": 0, "fix": None,
                 "says": "the inside lines run in other directions than the sheet's scale arcs (%.2f)" % pt,
                 "detail": {v: per[v]["pattern"] for v in VIEWS}})
    # score from the curves term uses the calm-curves error, not the density one
    score = 100 * (0.35 * o + 0.30 * i + 0.15 * max(0.0, 1 - max(0.0, so - ss) / 0.20)
                   + 0.10 * max(0.0, 1 - abs(np.log(max(dn, 1e-3))) / np.log(3)) + 0.10 * max(0.0, 1 - pt / 0.3))
    return {"LINE": round(float(score), 1), "checks": rows, "views": per}


def draw(d, path):
    """Pencil sketches side by side (sheet, ours) and the two outlines on one page per view."""
    tiles = []
    for v in ("side", "34", "front", "mouth"):
        _, (spic, opic, so, si, oo, oi) = measure_pair(v, d)
        over = np.full(spic.shape + (3,), 255, np.uint8)
        over[si] = (150, 150, 150)
        over[oi] = (90, 160, 255)
        over[si & oi] = (60, 60, 60)
        k = np.ones((3, 3), np.uint8)
        over[cv2.dilate(so.astype(np.uint8), k) > 0] = (0, 0, 0)
        over[cv2.dilate(oo.astype(np.uint8), k) > 0] = (0, 110, 255)
        row = [cv2.cvtColor(spic, cv2.COLOR_GRAY2BGR), cv2.cvtColor(opic, cv2.COLOR_GRAY2BGR), over]
        h = 380
        row = [cv2.resize(t, (int(t.shape[1] * h / t.shape[0]), h)) for t in row]
        tiles.append(np.hstack([cv2.copyMakeBorder(t, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=(40, 40, 40)) for t in row]))
    ww = max(t.shape[1] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, 0, 0, ww - t.shape[1], cv2.BORDER_CONSTANT, value=(40, 40, 40)) for t in tiles]
    cv2.imwrite(path, np.vstack(tiles))


def main():
    d = sys.argv[1]
    r = judge(d)
    a = lambda n: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else None
    for c in r["checks"]:
        print(f"{'FLAG' if c['flag'] else ' ok '} {c['check']:14s} err {c['err']:5.2f}  {c['says']}")
    for v, x in r["views"].items():
        print(v, x)
    print("LINE", r["LINE"])
    if a("--json"):
        json.dump(r, open(a("--json"), "w"), indent=1)
    if a("--draw"):
        draw(d, a("--draw"))


if __name__ == "__main__":
    main()
