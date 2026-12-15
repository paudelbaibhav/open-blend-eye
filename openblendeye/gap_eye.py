"""The gap eye (build log step 34): named mistakes, each measured the same way on the sheet and on ours.

The form eye (step 31) says how far the head's shape is off; the look-alike "colour eye" (step 28)
says how far the picture looks off. Neither says WHAT is wrong in words an artist would use, and in
step 33 Claude's own look found gaps that both eyes had no check for: skin browner than the sheet,
horns thin and too long, a thin neck, big cracked tiles where the sheet has small scales, a low crown,
a small yellow eye, a dark mouth. Baibhav's goal (Dec 15): the eyes should find the mistakes Claude
finds, so Blender can loop on its own: find a mistake, fix one step, check again, until none is left.

So each check here is one mistake by name. Each one measures a number on the painted pictures from
models/sheet_eye_views.py (colour_*.png, see-through background) AND on the sheet's own head panels
(examples/fire_head/input), with the same code, in units of that picture's eye-to-snout length (D), so
picture size and framing do not matter. A check FLAGS when ours is further from the sheet than its
tolerance; its fix tells the loop (openblendeye/fix_loop.py) which setting to try.

No AI models; numpy and OpenCV only. On the sheet against itself every check is 0 (tested).

    python -m openblendeye.gap_eye DIR [--json out.json] [--self-test]
"""

import json
import math
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from openblendeye import form_eye as FE  # noqa: E402

INPUT = FE.INPUT


# ---------------------------------------------------------------- colour classes (Lab)
def lab(im):
    """CIE Lab of a BGR(A) picture: L 0-100, chroma C and hue angle h (degrees)."""
    x = cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2LAB).astype(np.float32)
    L, a, b = x[..., 0] * 100 / 255, x[..., 1] - 128, x[..., 2] - 128
    return L, a, b, np.hypot(a, b), np.degrees(np.arctan2(b, a))


def classes(im):
    """Pixel classes the sheet is painted with: brown horn, red skin, orange (belly, lips, lit
    scales), bright eye yellow-orange, pink mouth. Thresholds read off the sheet (step 34)."""
    L, a, b, C, h = lab(im)
    return {
        "brown": (h > 38) & (h < 80) & (C > 8) & (C < 45) & (L > 10) & (L < 80),
        "red": (h > 15) & (h <= 45) & (C >= 30),
        "orange": (h > 45) & (h < 80) & (C >= 45) & (L > 40),
        "eye": (h > 50) & (h < 85) & (C > 55) & (L > 58),
        "pink": (h > 5) & (h < 40) & (C > 18) & (C < 55) & (L > 45),
        "L": L, "C": C, "h": h, "a": a, "b": b,
    }


# ---------------------------------------------------------------- the pictures
def load(view, d=None):
    """(BGR picture, subject mask, landmarks) for a view of the sheet (d None) or ours (folder d)."""
    if d is None:
        S = FE.SHEET[view]
        p = os.path.join(INPUT, S["file"])
        im = cv2.imread(p)
        m, _ = FE.sheet_mask(p)
        return im, m.astype(bool), {k: np.array(v, float) for k, v in S["pts"].items()}, True
    im = cv2.imread(os.path.join(d, f"colour_{view}.png"), cv2.IMREAD_UNCHANGED)
    lm = json.load(open(os.path.join(d, "landmarks.json")))["landmarks"][view]
    pts = {k: np.array(v, float) for k, v in lm.items() if not k.endswith("_u") and not k.startswith("Horn")
           and not k.startswith("_")}
    return im[..., :3].copy(), im[..., 3] > 127, pts, False


def unit(pts, view):
    if view == "front":  # eyes to chin, straight down (eye spacing is itself a check)
        return float(abs(pts["chin"][1] - (pts["eye_L"][1] + pts["eye_R"][1]) / 2))
    return float(np.linalg.norm(pts["eye_L"] - pts["snout_tip"]))


def sheet_frame(view):
    """How far the sheet's panel reaches above and below the eye, in D (ours is clipped the same)."""
    S = FE.SHEET[view]
    p = {k: np.array(v, float) for k, v in S["pts"].items()}
    D = unit(p, view)
    h = cv2.imread(os.path.join(INPUT, S["file"])).shape[0]
    return p["eye_L"][1] / D, (h - p["eye_L"][1]) / D


def clip_like_sheet(m, pts, view):
    up, down = sheet_frame(view)
    D = unit(pts, view)
    y0, y1 = int(pts["eye_L"][1] - up * D), int(pts["eye_L"][1] + down * D)
    out = m.copy()
    out[:max(y0, 0)] = False
    out[max(y1, 0):] = False
    return out


def horn_mask(cl, m, pts, view):
    """Brown pixels above the eyes (the belly and lips can read brown at their edges, never above)."""
    D = unit(pts, view)
    hm = cl["brown"] & m
    ey = min(pts["eye_L"][1], pts.get("eye_R", pts["eye_L"])[1])
    hm[int(ey - 0.15 * D):] = False
    hm = cv2.morphologyEx(hm.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab_, st, _ = cv2.connectedComponentsWithStats(hm)
    keep = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] > (0.02 * D) ** 2 * 20]
    hm = np.isin(lab_, keep).astype(np.uint8)
    # the sheet's horns are painted in ridged segments with dark seams: close the seams, fill holes
    r = max(2, int(D / 40))
    hm = cv2.morphologyEx(hm, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2))
    cs, _ = cv2.findContours(hm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros_like(hm)
    cv2.drawContours(out, cs, -1, 1, -1)
    out = out.astype(bool) & m
    # horn tips burn dark (L under 30, too dark to read brown): grow the horn into dark pixels it
    # touches, a short way, so a dark tip is not taken for a crown spike
    dark = (cl["L"] < 30) & m
    k = np.ones((3, 3), np.uint8)
    for _ in range(max(2, int(D / 12))):
        out = out | (cv2.dilate(out.astype(np.uint8), k).astype(bool) & dark)
    return out


def skeleton_len(mask):
    """Length of a blob's middle line (thinning), pixels."""
    if not mask.any():
        return 0.0
    try:
        sk = cv2.ximgproc.thinning(mask.astype(np.uint8) * 255)
    except AttributeError:
        sk = _thin(mask.astype(np.uint8))
    return float((sk > 0).sum())


def _thin(m):
    """Morphological skeleton (no opencv-contrib)."""
    sk = np.zeros_like(m)
    el = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    img = m.copy()
    while img.any():
        er = cv2.erode(img, el)
        sk |= img & ~cv2.dilate(er, el)
        img = er
    return sk


def core(m, D, frac=8.0):
    r = max(2, int(D / frac))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, k).astype(bool)


def period(gray, mask):
    """Typical spacing of the scale pattern (pixels): high-pass the patch, then the mean distance
    between sign changes along rows and columns gives half a period."""
    g = gray.astype(np.float32)
    hp = g - cv2.GaussianBlur(g, (0, 0), 6)
    hp = cv2.GaussianBlur(hp, (0, 0), 1.2)
    runs = []
    for arr, mm in ((hp, mask), (hp.T, mask.T)):
        for row, mr in zip(arr, mm):
            idx = np.where(mr)[0]
            if len(idx) < 12:
                continue
            s = np.sign(row[idx])
            z = np.where(np.diff(s) != 0)[0]
            if len(z) > 1:
                runs.append(np.diff(z).mean())
    return 2.0 * float(np.median(runs)) if runs else 0.0


# ---------------------------------------------------------------- measures, one per mistake

def crown_top(cl, m, pts, view):
    """Top of the crown in side view: red spike bodies (horns and a margin round them left out),
    only the parts joined to the head at eye height, between the eye and 2 D behind it."""
    D = unit(pts, view)
    E = pts["eye_L"]
    hm = horn_mask(cl, m, pts, view)
    near = cv2.dilate(hm.astype(np.uint8), np.ones((int(0.12 * D) | 1,) * 2, np.uint8)).astype(bool)
    crown = cv2.morphologyEx((cl["red"] & m & ~near).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    x0, x1 = max(int(E[0] - 0.2 * D), 0), int(E[0] + 2.0 * D)
    band = np.zeros_like(crown)
    band[:, x0:x1] = crown[:, x0:x1]
    n, lab = cv2.connectedComponents(band)
    keep = np.zeros(band.shape, bool)
    head_row = int(E[1] - 0.1 * D)
    for i in range(1, n):
        c = lab == i
        if c[head_row:].any():  # reaches down to the head
            keep |= c
    ys = np.where(keep.any(1))[0]
    return (float(ys.min()) if len(ys) else None), (x0, x1)

def measure(view, d=None):
    im, m, pts, is_sheet = load(view, d)
    cl = classes(im)
    D = unit(pts, view)
    m = clip_like_sheet(m, pts, view)
    out = {}
    E = pts["eye_L"]
    if view in ("side", "34", "front", "mouth"):
        # skin colour: the median of the red skin below the horns, around the head (not the belly)
        hm = horn_mask(cl, m, pts, view)
        box = np.zeros_like(m)
        y0, y1 = int(E[1] - 0.4 * D), int(E[1] + 1.0 * D)
        box[max(y0, 0):max(y1, 0)] = True
        skin = m & box & cl["red"] & ~hm
        if skin.sum() > 50:
            out["skin_L"] = float(np.median(cl["L"][skin]))
            out["skin_C"] = float(np.median(cl["C"][skin]))
            out["skin_h"] = float(np.median(cl["h"][skin]))
        head = m & box
        out["orange_share"] = float((cl["orange"] & head).sum() / max(head.sum(), 1))
    if view in ("side", "front"):
        hm = horn_mask(cl, m, pts, view)
        out["horn_area"] = float(hm.sum() / D ** 2)
        # thickness: twice the median distance from the horn's middle line to its edge
        # thickness at the root: twice the largest distance from inside the horn to its edge
        # (95th percentile, so one stray pixel cannot set it)
        dist = cv2.distanceTransform(hm.astype(np.uint8), cv2.DIST_L2, 5)
        out["horn_thick"] = float(2 * np.percentile(dist[hm], 95) / D) if hm.any() else 0.0
        if view == "front" and hm.any():
            xs = np.where(hm.any(0))[0]
            out["horn_spread"] = float((xs.max() - xs.min()) / D)
    if view == "side":
        # crown: the highest skin or spike point above the eye, horns left out, between the eye and
        # 2 D behind it (the sheet's spikes fan up and back)
        # (red spike bodies only: horns and their burnt tips are brown or dark, never red)
        top, _ = crown_top(cl, m, pts, view)
        out["crown_height"] = float((E[1] - top) / D) if top is not None else 0.0
        # neck: how deep the neck's mass is (spikes opened away) at 1 D below the eye and the chin
        c = core(m, D)
        rows = [int(pts["chin"][1] + k * D) for k in (0.6, 0.9)]
        w = []
        for r in rows:
            if 0 <= r < c.shape[0]:
                xs = np.where(c[r])[0]
                xs = xs[xs > pts["snout_tip"][0]]
                if len(xs):
                    w.append((xs.max() - xs.min()) / D)
        out["neck_depth"] = float(np.mean(w)) if w else 0.0
        # scale size: the pattern's spacing on the neck's side, below and behind the mouth corner
        mc = pts["mouth_corner"]
        cx, cy, r = int(mc[0] + 0.45 * D), int(pts["chin"][1] + 0.55 * D), int(0.28 * D)
        patch = np.zeros_like(m)
        patch[max(cy - r, 0):cy + r, max(cx - r, 0):cx + r] = True
        patch &= core(m, D) & ~cl["orange"]
        if patch.sum() > 100:
            out["scale_size"] = float(period(cl["L"], patch) / D)
        # lips: how much of the band under the lip line, snout to mouth corner, is orange
        st, mc = pts["snout_tip"], pts["mouth_corner"]
        band = np.zeros(m.shape, np.uint8)
        off = np.array([0, 0.06 * D])
        poly = np.array([st + off, mc + off, mc + off * 3, st + off * 3], np.int32)
        cv2.fillPoly(band, [poly], 1)
        band = band.astype(bool) & m
        out["lip_orange"] = float((cl["orange"] & band).sum() / max(band.sum(), 1))
    if view in ("side", "34"):
        # the eye: its bright blob nearest the eye mark, size and hue
        em = cl["eye"] & m
        n, lb, stt, cen = cv2.connectedComponentsWithStats(em.astype(np.uint8))
        best, bd = None, 0.3 * D
        for i in range(1, n):
            dd = np.linalg.norm(cen[i] - E)
            if dd < bd:
                best, bd = i, dd
        if best is not None:
            blob = lb == best
            out["eye_size"] = float(math.sqrt(blob.sum()) / D)
            out["eye_hue"] = float(np.median(cl["h"][blob]))
        else:
            out["eye_size"], out["eye_hue"] = 0.0, 0.0
    if view == "front":
        out["eye_spacing"] = float(np.linalg.norm(pts["eye_L"] - pts["eye_R"]) / D)
        # face width: how wide the head reads from the front, cheek frills and all, across the middle
        # of the face (a check added in step 34: my look saw a narrow face that no check measured)
        ym = int((pts["eye_L"][1] + pts["eye_R"][1]) / 2 + 0.35 * D)
        ws = []
        for r in (ym - int(0.1 * D), ym, ym + int(0.1 * D)):
            if 0 <= r < m.shape[0]:
                xs = np.where(m[r])[0]
                if len(xs):
                    ws.append((xs.max() - xs.min()) / D)
        out["face_width"] = float(np.mean(ws)) if ws else 0.0
        # belly band: the orange run's width across the throat, a little below the chin
        r = int(pts["chin"][1] + 0.5 * D)
        if 0 <= r < m.shape[0]:
            row = (cl["orange"] | cl["brown"])[r] & m[r]
            xs = np.where(row)[0]
            mid = pts["chin"][0]
            if len(xs):
                # the run that holds the middle line
                xs = np.sort(xs)
                gaps = np.where(np.diff(xs) > 0.06 * D)[0]
                runs = np.split(xs, gaps + 1)
                run = min(runs, key=lambda u: 0 if u.min() <= mid <= u.max() else min(abs(u - mid)))
                out["belly_width"] = float((run.max() - run.min()) / D)
            else:
                out["belly_width"] = 0.0
    if view == "mouth":
        # inside the mouth: how light and how pink, in the triangle snout tip, mouth corner, chin
        tri = np.array([pts["snout_tip"], pts["mouth_corner"], pts["chin"]])
        c = tri.mean(0)
        tri = (c + 0.7 * (tri - c)).astype(np.int32)
        t = np.zeros(m.shape, np.uint8)
        cv2.fillPoly(t, [tri], 1)
        t = t.astype(bool)
        # how much of the open mouth is filled (palate, tongue, cheek, throat) and not see-through
        out["mouth_fill"] = float((t & m).sum() / max(t.sum(), 1))
        teeth = (cl["L"] > 65) & (cl["C"] < 35)
        t = t & m & ~teeth
        out["mouth_L"] = float(np.median(cl["L"][t])) if t.any() else 0.0
        out["mouth_pink"] = float((cl["pink"] & t).sum() / max(t.sum(), 1))
    return out


# what each mistake is called, how it is compared, its tolerance and the setting that fixes it
CHECKS = [
    # name, view, key, kind, tolerance, words, fix
    ("skin colour", ("side", "34", "front"), "skin", "lab", 6.0, "skin is {how} than the sheet's red", "paint_skin"),
    ("orange share", ("side", "34", "front"), "orange_share", "abs", 0.06, "{less_more} orange (belly, lips, lit scales)", "paint_orange"),
    ("horn mass", ("side", "front"), "horn_area", "log", 0.30, "horns have {less_more} mass than the sheet's", "horn_size"),
    ("horn thickness", ("side", "front"), "horn_thick", "log", 0.25, "horns are {thin_thick} than the sheet's", "horn_radius"),
    ("horn spread", ("front",), "horn_spread", "log", 0.15, "horns spread {narrow_wide} from the front", "horn_spread"),
    ("crown height", ("side",), "crown_height", "log", 0.15, "the crown is {low_high} (spikes over the head)", "crown_len"),
    ("neck depth", ("side",), "neck_depth", "log", 0.20, "the neck is {thin_thick} for the head", "neck_scale"),
    ("scale size", ("side",), "scale_size", "log", 0.30, "scales are {small_big} for the sheet", "plate_size"),
    ("lip orange", ("side",), "lip_orange", "abs", 0.15, "{less_more} orange along the lips", "paint_orange"),
    ("eye size", ("side", "34"), "eye_size", "log", 0.25, "the eye is {small_big}", "eye_radius"),
    ("eye colour", ("side", "34"), "eye_hue", "abs", 6.0, "the eye is {yellow_red} than the sheet's", "paint_eye"),
    ("eye spacing", ("front",), "eye_spacing", "log", 0.15, "the eyes sit {narrow_wide} apart", "eye_spacing"),
    ("face width", ("front",), "face_width", "log", 0.12, "the face is {narrow_wide} from the front (cheek frills)", "frill_len"),
    ("belly width", ("front",), "belly_width", "log", 0.25, "the belly band is {narrow_wide}", "belly_width"),
    ("mouth filled", ("mouth",), "mouth_fill", "abs", 0.15, "the open mouth shows {less_more} inside (see-through gaps)", "mouth_walls"),
    ("mouth inside", ("mouth",), "mouth_L", "abs", 10.0, "the inside of the mouth is {dark_light}", "paint_mouth"),
    ("mouth pink", ("mouth",), "mouth_pink", "abs", 0.15, "{less_more} pink inside the mouth", "paint_mouth"),
]
WORDS = {"less_more": ("less", "more"), "thin_thick": ("thinner", "thicker"), "narrow_wide": ("too narrow", "too wide"),
         "low_high": ("too low", "too high"), "small_big": ("too small", "too big"), "yellow_red": ("redder", "yellower"),
         "dark_light": ("too dark", "too light")}


def compare(ours, sheet):
    """Every check: ours, the sheet, the error in tolerances (1 = at the line), flagged or not."""
    rows = []
    for name, views, key, kind, tol, words, fix in CHECKS:
        errs, detail = [], []
        sign = 0.0
        for v in views:
            o, s = ours.get(v, {}), sheet.get(v, {})
            if kind == "lab":
                if "skin_L" not in o or "skin_L" not in s:
                    continue
                dL, dC = o["skin_L"] - s["skin_L"], o["skin_C"] - s["skin_C"]
                dh = (o["skin_h"] - s["skin_h"] + 180) % 360 - 180
                hab = 2 * math.sqrt(o["skin_C"] * s["skin_C"]) * math.sin(math.radians(dh) / 2)
                e = math.sqrt(dL ** 2 + dC ** 2 + hab ** 2)
                errs.append(e / tol)
                detail.append({"view": v, "dL": round(dL, 1), "dC": round(dC, 1), "dh": round(dh, 1)})
                continue
            if key not in o or key not in s:
                continue
            a, b = o[key], s[key]
            if kind == "log":
                e = abs(math.log(max(a, 1e-4) / max(b, 1e-4)))
                sign += math.copysign(1, a - b)
            else:
                e = abs(a - b)
                sign += math.copysign(1, a - b)
            errs.append(e / tol)
            detail.append({"view": v, "ours": round(a, 3), "sheet": round(b, 3)})
        if not errs:
            continue
        err = float(np.mean(errs))
        if kind == "lab":
            dd = detail[0]
            parts = []
            if dd["dL"] < -4:
                parts.append("darker")
            if dd["dL"] > 4:
                parts.append("lighter")
            if dd["dC"] < -6:
                parts.append("duller")
            if dd["dC"] > 6:
                parts.append("more saturated")
            if dd["dh"] > 4:
                parts.append("browner")
            if dd["dh"] < -4:
                parts.append("pinker")
            text = words.format(how=" and ".join(parts) or "off")
        else:
            key_w = [k for k in WORDS if "{" + k + "}" in words][0]
            text = words.format(**{key_w: WORDS[key_w][1 if sign > 0 else 0]})
        rows.append({"check": name, "err": round(err, 2), "flag": err > 1.0, "says": text, "fix": fix,
                     "sign": 1 if sign > 0 else -1, "detail": detail})
    return rows


_SHEET_CACHE = None


def sheet_measures():
    global _SHEET_CACHE
    if _SHEET_CACHE is None:
        _SHEET_CACHE = {v: measure(v) for v in ("side", "34", "front", "mouth")}
    return _SHEET_CACHE


def judge(d):
    ours = {v: measure(v, d) for v in ("side", "34", "front", "mouth")}
    rows = compare(ours, sheet_measures())
    score = 100 * float(np.mean([max(0.0, 1 - r["err"] / 3.0) for r in rows]))
    return {"gap": round(score, 1), "flags": sum(r["flag"] for r in rows), "checks": rows, "ours": ours,
            "sheet": sheet_measures()}


def main():
    if "--self-test" in sys.argv:
        s = sheet_measures()
        rows = compare(s, s)
        assert all(r["err"] == 0 for r in rows), rows
        print("self test: the sheet against itself flags nothing,", len(rows), "checks at 0")
        return
    d = sys.argv[1]
    r = judge(d)
    a = lambda n: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else None
    if a("--json"):
        json.dump(r, open(a("--json"), "w"), indent=1)
    for c in r["checks"]:
        print(f"{'FLAG' if c['flag'] else ' ok '} {c['check']:15s} err {c['err']:5.2f}  {c['says']}")
    print("GAP", r["gap"], "flags", r["flags"])


if __name__ == "__main__":
    main()


def draw(d, path):
    """What the gap eye looks at, sheet over ours per view: horns yellow, crown top cyan, neck rows
    green, scale patch blue, lip band orange, mouth triangle magenta, eye blob white, belly row."""
    tiles = []
    for v in ("side", "front", "mouth"):
        row = []
        for src in (None, d):
            im, m, pts, _ = load(v, src)
            cl = classes(im)
            D = unit(pts, v)
            m = clip_like_sheet(m, pts, v)
            vis = im.copy()
            vis[~m] = (vis[~m] * 0.3).astype(np.uint8)
            hm = horn_mask(cl, m, pts, v)
            vis[hm] = (0.4 * vis[hm] + (0, 150, 150)).clip(0, 255)
            E = pts["eye_L"]
            if v == "side":
                for k in (0.6, 0.9):
                    r = int(pts["chin"][1] + k * D)
                    cv2.line(vis, (0, r), (vis.shape[1], r), (0, 220, 0), 2)
                top, (x0, x1) = crown_top(cl, m, pts, v)
                if top is not None:
                    cv2.line(vis, (x0, int(top)), (x1, int(top)), (255, 255, 0), 2)
                mc = pts["mouth_corner"]
                cx, cy, r = int(mc[0] + 0.45 * D), int(pts["chin"][1] + 0.55 * D), int(0.28 * D)
                cv2.rectangle(vis, (cx - r, cy - r), (cx + r, cy + r), (255, 80, 0), 2)
                st = pts["snout_tip"]
                off = np.array([0, 0.06 * D])
                cv2.polylines(vis, [np.array([st + off, mc + off, mc + off * 3, st + off * 3], np.int32)], True, (0, 140, 255), 2)
            if v == "mouth":
                tri = np.array([pts["snout_tip"], pts["mouth_corner"], pts["chin"]])
                c = tri.mean(0)
                cv2.polylines(vis, [(c + 0.7 * (tri - c)).astype(np.int32)], True, (255, 0, 255), 2)
            if v == "front":
                r = int(pts["chin"][1] + 0.5 * D)
                cv2.line(vis, (0, r), (vis.shape[1], r), (0, 220, 0), 2)
            for k, p in pts.items():
                cv2.circle(vis, tuple(int(x) for x in p), max(3, int(D / 40)), (255, 255, 255), 2)
            sc = 330 / D
            vis = cv2.resize(vis, (int(vis.shape[1] * sc * 0.75), int(vis.shape[0] * sc * 0.75)))
            row.append(vis)
        hh = max(t.shape[0] for t in row)
        row = [cv2.copyMakeBorder(t, 0, hh - t.shape[0], 0, 6, cv2.BORDER_CONSTANT, value=(230, 230, 230)) for t in row]
        tiles.append(np.hstack(row))
    ww = max(t.shape[1] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, 6, 0, ww - t.shape[1], cv2.BORDER_CONSTANT, value=(230, 230, 230)) for t in tiles]
    cv2.imwrite(path, np.vstack(tiles))
