"""Measure a creature's body off its turnaround sheet (build log step 44).

The fire dragon's trace was typed by hand: twelve torso rows, nine tail rows, five neck rows, each a
top, bottom and width in pixels read off the picture. That worked once; it is not something the eye
can do for the next creature. This tool does the measuring. A person (or Claude) still draws the
centre line of the body as a few points, the way a modeller drops a curve on a reference image, and
places the joints; everything else is read from the picture:

  classes   every pixel of a panel sorted by colour into background, body (the scaled hide), fur or
            pale parts (mane, belly plates, beard), and dark ink (claws), with the hues given in the plan
  stations  along the centre line, for each station a ray goes out to the BACK (the dorsal side) and
            one to the BELLY side; each ray stops where the body ends. The back ray stops at the first
            pixel that is not body (fur sits on top of the hide); the belly ray runs through the hide
            and the pale belly plates and stops at the background, or where the hide starts again after
            the plates (a leg below the belly)
  fur       on the back ray, how far the fur stands above the hide (the mane's height, station by
            station), and on the belly ray how far pale fur hangs below
  overlay   a picture of the panel with the centre line, every station's span and the fur heights,
            so a person can see the measurement and fix the centre line if a ray went wrong

Pixels are the panel's own (x right, y down). The plan's ruler turns them into metres.
"""

import numpy as np
from PIL import Image, ImageDraw


def lab(rgb):
    c = rgb / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    x = c @ M.T / np.array([0.9505, 1, 1.089])
    f = np.where(x > 0.008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


BG, BODY, PALE, DARK = 0, 1, 2, 3
GAP = 4      # pixels of other colour a ray may cross and still be on the hide (painted marks)


def panel(sheet, box):
    """The panel's pixels (H, W, 3) as floats."""
    x0, y0, x1, y1 = box
    return np.array(Image.open(sheet).convert("RGB"))[y0:y1, x0:x1].astype(float)


def classes(rgb, cfg):
    """Pixel classes from the plan's colour rules (cfg = plan["trace"]["classes"]):
    backdrop [r,g,b] and bg_tol; body: L_max, C_min, hue [lo, hi] (degrees, Lab hue); dark: L_max."""
    bg = np.asarray(cfg["backdrop"], float)
    L3 = lab(rgb)
    L, a, b = L3[..., 0], L3[..., 1], L3[..., 2]
    C = np.hypot(a, b)
    h = np.degrees(np.arctan2(b, a)) % 360
    fg = np.linalg.norm(rgb - bg, axis=2) > cfg.get("bg_tol", 10)
    bd = cfg["body"]
    lo, hi = bd["hue"]
    inhue = (h >= lo) & (h <= hi) if lo <= hi else (h >= lo) | (h <= hi)
    body = fg & (L < bd["L_max"]) & (C > bd["C_min"]) & inhue
    dark = fg & (L < cfg.get("dark_L", 25))
    out = np.zeros(L.shape, np.uint8)
    out[fg] = PALE
    out[body] = BODY
    out[dark] = DARK
    return out


def _ray(cls, p, d, max_len, mode):
    """Walk from p along d; returns (length to the body's edge, length of fur beyond it)."""
    H, W = cls.shape
    seen_pale, edge, fur_end, run = False, None, None, 0
    for i in range(1, int(max_len) * 3):      # past max_len only to measure the fur beyond the edge
        x, y = p + d * i
        xi, yi = int(round(x)), int(round(y))
        if xi < 0 or yi < 0 or xi >= W or yi >= H:
            break
        c = cls[yi, xi]
        if edge is None and i >= max_len:
            edge = int(max_len)
        if edge is None:
            if mode == "back":
                # the edge is where the hide stops for good: a thin painted mark across the hide (the
                # storm dragon's lightning streaks) is a few pale pixels with hide again behind them
                if c not in (BODY, DARK):
                    ahead = [cls[int(round(y_)), int(round(x_))] for x_, y_ in
                             (p + d * (i + g) for g in range(1, GAP + 1))
                             if 0 <= int(round(x_)) < W and 0 <= int(round(y_)) < H]
                    if not any(a in (BODY, DARK) for a in ahead):
                        edge = i
            else:   # belly: hide, then pale plates; stop at the background or the hide again
                # plates are a long pale run; a streak painted on the hide is a short one
                run = run + 1 if c == PALE else 0
                if run > GAP:
                    seen_pale = True
                if c == BG or (seen_pale and c == BODY):
                    edge = i
        if edge is not None:
            if c == BG:
                fur_end = i
                break
    if edge is None:
        edge = int(max_len)
    if mode == "back" and fur_end is None and edge < max_len:
        fur_end = i                              # fur ran past the walk: count what was seen
    fur = (fur_end - edge) if fur_end is not None else 0
    return edge, fur


def stations(cls, spine, n=60, max_len=60, dorsal=(0.0, -1.0)):
    """Stations along the centre line (spine: list of (x, y) panel pixels, head end first).
    dorsal: one picture direction for the whole body (up, (0,-1), for a body drawn side-on), or one
    per spine point, so a neck that hangs down from the head can say its back faces the tail (+x)
    while the body's back faces up. max_len: one number, or one per spine point (keeps a belly ray
    from running down a leg where the legs join). Each station takes the hint of the nearest point.
    Returns a list of dicts: c (centre px), t (tangent), n_back, r_back, r_belly, fur_back, fur_belly."""
    from .clay import catmull
    P = np.asarray(spine, float)
    D = np.asarray(dorsal, float)
    D = np.repeat(D[None], len(P), 0) if D.ndim == 1 else D
    M = np.broadcast_to(np.asarray(max_len, float), (len(P),))
    P3 = np.c_[P, np.zeros(len(P))]
    C = catmull(list(P3), 400)[:, :2]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    out = []
    for u in np.linspace(0, s[-1], n):
        i = int(np.clip(np.searchsorted(s, u), 1, len(C) - 2))
        t = C[i + 1] - C[i - 1]
        t /= np.linalg.norm(t)
        j = int(np.argmin(np.linalg.norm(P - C[i], axis=1)))
        nb = np.array((t[1], -t[0]))           # one of the two normals: take the one toward the hint
        if nb @ D[j] < 0:
            nb = -nb
        rb, fb = _ray(cls, C[i], nb, M[j], "back")
        rv, fv = _ray(cls, C[i], -nb, M[j], "belly")
        out.append({"c": C[i].tolist(), "t": t.tolist(), "n_back": nb, "r_back": rb, "r_belly": rv,
                    "fur_back": fb, "fur_belly": fv, "s": float(u)})
    return out


def smooth(st, key, k=2, clamp=None):
    """Median then mean filter one measurement along the stations (a ray that slipped through a gap
    in the hide, or ran down a leg, is one station's outlier)."""
    v = np.array([q[key] for q in st], float)
    m = np.array([np.median(v[max(0, i - k):i + k + 1]) for i in range(len(v))])
    m = np.convolve(np.pad(m, 1, mode="edge"), np.ones(3) / 3, mode="valid")
    if clamp is not None:
        m = np.clip(m, *clamp)
    for q, x in zip(st, m):
        q[key + "_s"] = float(x)
    return m


def overlay(rgb, cls, st, path, joints=None, scale=3):
    """The measurement drawn on the panel: centre line, each station's span (hide) and fur."""
    im = Image.fromarray(rgb.astype(np.uint8)).convert("RGB")
    im = im.resize((im.width * scale, im.height * scale), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    S = scale
    for q in st:
        c = np.array(q["c"])
        nb = np.asarray(q["n_back"])
        rb, rv = q.get("r_back_s", q["r_back"]), q.get("r_belly_s", q["r_belly"])
        a, b = c + nb * rb, c - nb * rv
        d.line([tuple(a * S), tuple(b * S)], fill=(255, 40, 40), width=2)
        f = q.get("fur_back_s", q["fur_back"])
        if f > 0:
            d.line([tuple(a * S), tuple((a + nb * f) * S)], fill=(40, 220, 40), width=2)
        d.ellipse([c[0] * S - 2, c[1] * S - 2, c[0] * S + 2, c[1] * S + 2], fill=(255, 255, 0))
    for nm, J in (joints or {}).items():
        J = np.asarray(J, float)
        d.line([tuple(p[:2] * S) for p in J], fill=(255, 0, 255), width=3)
        d.text(tuple(J[0][:2] * S + 4), nm, fill=(255, 0, 255))
    im.save(path)
    return path
