"""Look-alike eye: how much our render LOOKS like the close-up sheet, panel by panel.

The outline eyes (photo_ref, turnaround, outline hints) say whether the shape's edge is in the right
place. A model can pass them at 85-90% and still look nothing like the sheet: smooth blobs where the
sheet has ridges, spikes and raised scales, painted scales instead of plates, a flat disc for an eye.
This eye scores what a person sees.

For every panel of a close-up sheet (head front/side/3-4, mouth open, eye, body scales, front foot,
wing or whiskers and mane, tail tip) it takes our render of the same view and:

1. cuts both out of their backdrops (the sheet with the 360 eye's cut_out, our render from its
   see-through background), paints both on the sheet's own backdrop gray,
   centres the subject in a square and sizes both to the same scale (texture panels like the eye and
   the scales are cropped to their picture, no cut-out); a side view facing the other way is mirrored
2. scores four things, each 0 to 100 (100 = the sheet itself):
   - look: DreamSim, a published image-likeness model trained on thousands of people's "which of
     these two looks more like this one" choices (Fu et al., NeurIPS 2023; MIT licence)
   - detail: DISTS, a published structure-and-texture likeness model that does not mind texture
     being shifted (Ding et al., 2020; via the piq library), blended with our own count of fine,
     middle and coarse detail
   - colour: how much the two colour spreads (in Lab, the colour space made to match human eyes)
     overlap
   - outline: overlap of the two cut-outs (shown, but kept out of the total: the outline eyes
     already score it, and it is exactly what made the old score look too good)
3. writes a contact sheet (sheet | ours, the scores, and a short "most different" note per panel),
   look_alike.json and look_alike_report.txt

The two neural scores need torch; they run where torch is (python -m openblendeye.look_alike_net),
which may be another computer, and the rest runs anywhere numpy and Pillow do. Without them the
total uses detail and colour alone and says so.

Score scale: 100 = the sheet against itself. 0 = no more like the sheet than a blank backdrop of
the sheet's own average colour. Each neural distance d is turned into 100 * (1 - d / d_blank),
where d_blank is the same model's distance from the sheet to that blank, so every panel has its
own fair zero.

    python -m openblendeye.look_alike prepare --layout fire_closeup.json --sheet fire_closeup_sheet.png \\
        --renders RENDER_DIR [--variant gray=gray_] --out OUT
    python -m openblendeye.look_alike_net OUT          # where torch is; writes OUT/net.json
    python -m openblendeye.look_alike score OUT        # contact sheet + report
"""

import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SIZE = 320                    # side of every aligned crop, px
NEUTRAL = (213, 212, 214)     # the backdrop both sides are painted on (a layout's "backdrop" wins)
INSET = 4                     # px trimmed off each panel box, so the sheet's white borders stay out
PAD = 1.08                    # room round the subject in object panels
# how much each score counts in a panel's total (outline is shown but not counted)
WEIGHTS = {"look": 0.55, "detail": 0.25, "colour": 0.20}
LAYOUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sheet_layouts")


# ----------------------------------------------------------------------------- colour

def srgb_to_lab(rgb):
    """(..., 3) uint8 sRGB to CIE Lab (D65)."""
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], -1)


def _lab_hist(lab, bins=(10, 16, 16)):
    rng = [(0, 100), (-80, 80), (-80, 80)]
    h, _ = np.histogramdd(lab.reshape(-1, 3), bins=bins, range=rng)
    # a little blur so a small hue shift is a small loss, not a total miss
    from scipy.ndimage import gaussian_filter
    h = gaussian_filter(h, 0.8)
    return h / max(h.sum(), 1e-9)


def colour_score(a, b, ma=None, mb=None):
    """Overlap (0-100) of the two Lab colour spreads, over the subject pixels only."""
    la, lb = srgb_to_lab(a), srgb_to_lab(b)
    if ma is not None:
        la, lb = la[ma], lb[mb]
    return 100.0 * float(np.minimum(_lab_hist(la), _lab_hist(lb)).sum()), la.reshape(-1, 3), lb.reshape(-1, 3)


def colour_note(lab_sheet, lab_ours):
    """A few words on how our colour differs: lighter/darker, duller/stronger, hue."""
    Ls, Lo = np.median(lab_sheet[:, 0]), np.median(lab_ours[:, 0])
    cs = np.median(np.hypot(lab_sheet[:, 1], lab_sheet[:, 2]))
    co = np.median(np.hypot(lab_ours[:, 1], lab_ours[:, 2]))
    hs = math.degrees(math.atan2(np.median(lab_sheet[:, 2]), np.median(lab_sheet[:, 1])))
    ho = math.degrees(math.atan2(np.median(lab_ours[:, 2]), np.median(lab_ours[:, 1])))
    dh = (ho - hs + 180) % 360 - 180
    parts = []
    if abs(Lo - Ls) > 6:
        parts.append(f"{'darker' if Lo < Ls else 'lighter'} ({Lo:.0f} vs {Ls:.0f} lightness)")
    if cs > 8 and abs(co - cs) / cs > 0.2:
        parts.append(f"{'duller' if co < cs else 'stronger'} colour ({100 * co / cs:.0f}% of the sheet's)")
    if cs > 8 and co > 8 and abs(dh) > 10:
        parts.append(f"hue off by {abs(dh):.0f} degrees")
    return ", ".join(parts)


# ----------------------------------------------------------------------------- detail

def _gray(img):
    return np.asarray(img, float) @ np.array([0.299, 0.587, 0.114])


def detail_profile(img, mask=None):
    """Detail energy at fine, middle and coarse scale (mean band-pass strength over the subject),
    plus an 18-bin edge direction histogram weighted by edge strength."""
    from scipy.ndimage import gaussian_filter, sobel
    g = _gray(img)
    m = np.ones(g.shape, bool) if mask is None else mask
    bands = []
    for s in (1.0, 2.5, 6.0):
        dog = gaussian_filter(g, s) - gaussian_filter(g, 2 * s)
        bands.append(float(np.abs(dog)[m].mean()))
    gx, gy = sobel(gaussian_filter(g, 1.0), 1), sobel(gaussian_filter(g, 1.0), 0)
    mag, ang = np.hypot(gx, gy)[m], (np.degrees(np.arctan2(gy, gx))[m] % 180)
    hist, _ = np.histogram(ang, bins=18, range=(0, 180), weights=mag)
    return np.array(bands), hist / max(hist.sum(), 1e-9)


def _tile_energy(img, mask, sigma, n=4):
    """Band-pass detail strength in each of n x n tiles (where the detail is, not only how much)."""
    from scipy.ndimage import gaussian_filter
    g = _gray(img)
    e = np.abs(gaussian_filter(g, sigma) - gaussian_filter(g, 2 * sigma))
    if mask is not None:
        e = np.where(mask, e, 0.0)
    h, w = e.shape
    return np.array([[e[i * h // n:(i + 1) * h // n, j * w // n:(j + 1) * w // n].mean() for j in range(n)]
                     for i in range(n)])


def detail_own(a, b, ma=None, mb=None):
    """Our own detail likeness (0-100): in a 4 x 4 grid of tiles, how close the fine and middle
    detail strengths are tile by tile (smaller over bigger, so smooth where the sheet is spiky
    costs), how close the totals are at fine, middle and coarse scale, and how much the edge
    directions overlap."""
    ba, ha = detail_profile(a, ma)
    bb, hb = detail_profile(b, mb)
    ratio = np.minimum(ba, bb) / np.maximum(np.maximum(ba, bb), 1e-9)
    tiles = []
    for sig in (1.0, 2.5):
        ta, tb = _tile_energy(a, ma, sig), _tile_energy(b, mb, sig)
        floor = 0.05 * max(ta.max(), tb.max(), 1e-9)  # tiles empty on both sides count as a match
        tiles.append(((np.minimum(ta, tb) + floor) / (np.maximum(ta, tb) + floor)).mean())
    score = 100.0 * (0.45 * np.mean(tiles) + 0.30 * ratio.mean() + 0.25 * np.minimum(ha, hb).sum())
    return float(score), ba, bb


def detail_note(bands_sheet, bands_ours):
    names = ("fine", "middle", "coarse")
    r = bands_ours / np.maximum(bands_sheet, 1e-9)
    k = int(np.argmax(np.abs(np.log(np.maximum(r, 1e-3)))))  # the scale that is most off
    if abs(math.log(max(r[k], 1e-3))) < math.log(1.25):
        return ""
    return f"{names[k]} detail {100 * r[k]:.0f}% of the sheet's"


# ----------------------------------------------------------------------------- outline

def iou(ma, mb):
    u = (ma | mb).sum()
    return float((ma & mb).sum() / u) if u else 1.0


# ----------------------------------------------------------------------------- crops

def load_layout(path):
    if not os.path.exists(path):
        path = os.path.join(LAYOUT_DIR, path)
    with open(path) as fh:
        return json.load(fh)


def _paint_pill(rgb, box, colour):
    x0, y0, x1, y1 = box
    rgb[y0:y1, x0:x1] = colour


def sheet_panel(sheet, panel, layout):
    """The panel cut from the sheet, with its label pill painted over in the backdrop colour."""
    x0, y0, x1, y1 = panel["box"]
    x0, y0, x1, y1 = x0 + INSET, y0 + INSET, x1 - INSET, y1 - INSET
    rgb = np.array(sheet)[y0:y1, x0:x1].copy()
    if panel.get("pill"):
        px0, py0, px1, py1 = panel["pill"]
        _paint_pill(rgb, (px0 - x0, py0 - y0, px1 - x0, py1 - y0), layout.get("backdrop", NEUTRAL))
    return rgb


def picture_box(rgb, backdrop, thresh=18, need=0.85):
    """For a texture panel: the box of rows and columns that are almost all picture (not the
    sheet's backdrop or white border)."""
    d = np.linalg.norm(rgb.astype(float) - np.array(backdrop, float), axis=2)
    white = (rgb.min(2) > 236)
    pic = (d > thresh) & ~white
    rows = np.nonzero(pic.mean(1) > need)[0]
    cols = np.nonzero(pic.mean(0) > need)[0]
    if len(rows) < 10 or len(cols) < 10:
        return 0, 0, rgb.shape[1], rgb.shape[0]
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1


def square_centre_crop(rgb, box=None):
    if box is not None:
        x0, y0, x1, y1 = box
        rgb = rgb[y0:y1, x0:x1]
    h, w, _ = rgb.shape
    s = min(h, w)
    y, x = (h - s) // 2, (w - s) // 2
    return Image.fromarray(np.ascontiguousarray(rgb[y:y + s, x:x + s])).resize((SIZE, SIZE), Image.LANCZOS)


def cut(rgb, thresh, pieces=4, backdrop=None):
    """Subject mask (the 360 eye's cut_out). A sheet's backdrop is one flat colour, given by the layout:
    a fitted backdrop bends toward a big subject and cuts lumps out of the corners. Gaps up to 1% of
    the panel (light glints inside the subject) are filled."""
    from openblendeye import turnaround
    return turnaround.cut_out(rgb, thresh=thresh, pieces=pieces, min_px=max(200, rgb.shape[0] * rgb.shape[1] // 400),
                              max_hole=0.01, backdrop=backdrop)


def align_object(rgb, mask, flip=False, neutral=NEUTRAL):
    """Subject on the neutral backdrop, centred in a square PAD times its bigger side, SIZE px."""
    out = np.empty_like(rgb)
    out[:] = neutral
    out[mask] = rgb[mask]
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return Image.fromarray(out).resize((SIZE, SIZE)), np.zeros((SIZE, SIZE), bool)
    cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
    side = PAD * max(xs.max() - xs.min() + 1, ys.max() - ys.min() + 1)
    box = (int(round(cx - side / 2)), int(round(cy - side / 2)), int(round(cx + side / 2)), int(round(cy + side / 2)))
    im = Image.fromarray(out)
    canvas = Image.new("RGB", (box[2] - box[0], box[3] - box[1]), tuple(int(v) for v in neutral))
    canvas.paste(im, (-box[0], -box[1]))
    mcanvas = Image.new("L", canvas.size, 0)
    mcanvas.paste(Image.fromarray((mask * 255).astype(np.uint8)), (-box[0], -box[1]))
    canvas, mcanvas = canvas.resize((SIZE, SIZE), Image.LANCZOS), mcanvas.resize((SIZE, SIZE), Image.NEAREST)
    if flip:
        canvas, mcanvas = canvas.transpose(Image.FLIP_LEFT_RIGHT), mcanvas.transpose(Image.FLIP_LEFT_RIGHT)
    return canvas, np.asarray(mcanvas) > 127


def render_and_mask(src, panel, layout):
    """Our render and its subject mask: from the alpha channel when the render has a see-through
    background (lookdev_preview.py --transparent), else cut out against the fitted backdrop."""
    im = Image.open(src)
    if im.mode == "RGBA":
        a = np.asarray(im)[..., 3]
        if (a < 250).mean() > 0.01:
            neutral = np.array(layout.get("backdrop", NEUTRAL), float)
            rgba = np.asarray(im).astype(float)
            al = rgba[..., 3:4] / 255.0
            rgb = (rgba[..., :3] * al + neutral * (1 - al)).round().astype(np.uint8)
            return rgb, a > 127
    rgb = np.asarray(im.convert("RGB"))
    return rgb, cut(rgb, panel.get("render_thresh", layout.get("render_thresh", 14)))


def prepare(layout_path, sheet_path, renders, out, variants=None):
    """Cut and align every panel: sheet, ours (and each extra variant, e.g. the gray worse render),
    plus two test images: a blurred sheet (detail gone, shape and colour kept) and the blank zero."""
    layout = load_layout(layout_path)
    sheet = np.asarray(Image.open(sheet_path).convert("RGB"))
    variants = dict(variants or {})
    neutral = tuple(layout.get("backdrop", NEUTRAL))
    os.makedirs(out, exist_ok=True)
    manifest = {"layout": os.path.basename(layout_path), "sheet": os.path.basename(sheet_path),
                "dragon": layout["name"], "size": SIZE, "panels": []}
    for p in layout["panels"]:
        rgb = sheet_panel(sheet, p, layout)
        entry = {"name": p["name"], "label": p["label"], "kind": p["kind"], "files": {}, "flip": False}
        tag = p["name"]
        if p["kind"] == "texture":
            sq = square_centre_crop(rgb, picture_box(rgb, layout.get("backdrop", NEUTRAL)))
            sm = np.ones((SIZE, SIZE), bool)
        else:
            m = cut(rgb, p.get("sheet_thresh", layout.get("sheet_thresh", 18)), backdrop=neutral)
            sq, sm = align_object(rgb, m, neutral=neutral)
        sq.save(os.path.join(out, f"{tag}_sheet.png"))
        Image.fromarray((sm * 255).astype(np.uint8)).save(os.path.join(out, f"{tag}_sheet_mask.png"))
        entry["files"]["sheet"] = f"{tag}_sheet.png"
        # test images: the sheet with its detail blurred away, and the blank zero
        sq.filter(ImageFilter.GaussianBlur(SIZE / 80)).save(os.path.join(out, f"{tag}_blur.png"))
        entry["files"]["blur"] = f"{tag}_blur.png"
        arr = np.asarray(sq)
        mean = arr[sm].mean(0) if sm.any() else arr.reshape(-1, 3).mean(0)
        Image.new("RGB", (SIZE, SIZE), tuple(int(v) for v in mean)).save(os.path.join(out, f"{tag}_blank.png"))
        entry["files"]["blank"] = f"{tag}_blank.png"
        Image.fromarray((sm * 255).astype(np.uint8)).save(os.path.join(out, f"{tag}_blur_mask.png"))

        for vname, prefix in [("ours", "")] + list(variants.items()):
            src = os.path.join(renders, f"{prefix}{layout['render_prefix']}{p['render']}.png")
            if not os.path.exists(src):
                entry.setdefault("missing", []).append(vname)
                continue
            r, rm = render_and_mask(src, p, layout)
            if p["kind"] == "texture":
                oq, om = square_centre_crop(r), np.ones((SIZE, SIZE), bool)
            else:
                if vname == "ours":
                    # mirror our view if the sheet's subject faces the other way (outline decides)
                    a, am = align_object(r, rm, neutral=neutral)
                    b, bm = align_object(r, rm, flip=True, neutral=neutral)
                    entry["flip"] = iou(bm, sm) > iou(am, sm) + 0.02
                oq, om = align_object(r, rm, flip=entry["flip"], neutral=neutral)
            oq.save(os.path.join(out, f"{tag}_{vname}.png"))
            Image.fromarray((om * 255).astype(np.uint8)).save(os.path.join(out, f"{tag}_{vname}_mask.png"))
            entry["files"][vname] = f"{tag}_{vname}.png"
        manifest["panels"].append(entry)
    with open(os.path.join(out, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    return manifest


# ----------------------------------------------------------------------------- scoring

def _open(folder, f):
    return np.asarray(Image.open(os.path.join(folder, f)).convert("RGB"))


def add_other(folder, other_folder):
    """Add a 'different subject' yardstick: the other sheet's panel for the same part
    (e.g. the storm dragon's head scored against the fire dragon's sheet). It shows where
    'a whole other character in the same art style' lands on the 0-100 scale."""
    import shutil
    with open(os.path.join(folder, "manifest.json")) as fh:
        man = json.load(fh)
    with open(os.path.join(other_folder, "manifest.json")) as fh:
        oth = {e["name"]: e for e in json.load(fh)["panels"]}
    n = 0
    for e in man["panels"]:
        o = oth.get(e["name"])
        if not o or e["kind"] != o["kind"]:
            continue
        tag = e["files"]["sheet"].rsplit("_sheet", 1)[0]
        for suf in (".png", "_mask.png"):
            src = os.path.join(other_folder, o["files"]["sheet"].replace(".png", suf))
            if os.path.exists(src):
                shutil.copy(src, os.path.join(folder, f"{tag}_other{suf}"))
        e["files"]["other"] = f"{tag}_other.png"
        n += 1
    with open(os.path.join(folder, "manifest.json"), "w") as fh:
        json.dump(man, fh, indent=1)
    return n


def _mask(folder, f):
    p = os.path.join(folder, f.replace(".png", "_mask.png"))
    return np.asarray(Image.open(p)) > 127 if os.path.exists(p) else np.ones((SIZE, SIZE), bool)


def rel(v, v_blank):
    """A 0-100 likeness re-scaled so the blank scores 0 and the sheet itself 100."""
    return float(100.0 * min(max((v - v_blank) / max(100.0 - v_blank, 1e-9), 0.0), 1.0))


def net_score(d, d_blank):
    """A neural distance as 0-100: 100 = the sheet itself, 0 = as far as the blank backdrop."""
    if d is None or d_blank is None or d_blank <= 0:
        return None
    return float(100.0 * min(max(1.0 - d / d_blank, 0.0), 1.0))


def score_pair(folder, entry, vname, net):
    """All scores for one panel and one of our images (or a test image) against the sheet."""
    sf, of = entry["files"]["sheet"], entry["files"][vname]
    s, o = _open(folder, sf), _open(folder, of)
    obj = entry["kind"] == "object"
    sm, om = (_mask(folder, sf), _mask(folder, of)) if obj else (None, None)
    if obj and not om.any():
        om = np.ones_like(sm)
    col, lab_s, lab_o = colour_score(s, o, sm, om)
    own, bs, bo = detail_own(s, o, sm, om)
    # the same zero as the neural scores: a blank of the sheet's average colour scores 0
    blank = _open(folder, entry["files"]["blank"])
    col_blank = colour_score(s, blank, sm, sm if obj else None)[0]
    own_blank = detail_own(s, blank, sm, sm if obj else None)[0]
    col = rel(col, col_blank)
    own = rel(own, own_blank)
    n = (net or {}).get(entry["name"], {})
    look = net_score(n.get(vname, {}).get("dreamsim"), n.get("blank", {}).get("dreamsim"))
    dists = net_score(n.get(vname, {}).get("dists"), n.get("blank", {}).get("dists"))
    detail = own if dists is None else 0.6 * dists + 0.4 * own
    parts = {"look": look, "detail": detail, "colour": col}
    w = {k: v for k, v in WEIGHTS.items() if parts[k] is not None}
    total = sum(parts[k] * w[k] for k in w) / sum(w.values())
    res = {"total": round(total, 1), "look": None if look is None else round(look, 1),
           "detail": round(detail, 1), "detail_own": round(own, 1),
           "dists": None if dists is None else round(dists, 1), "colour": round(col, 1),
           "outline": round(100 * iou(sm, om), 1) if obj else None,
           "neural": look is not None}
    full = np.ones((SIZE, SIZE), bool)
    res["note"] = most_different(res, s, o, sm if obj else full, om if obj else full, lab_s, lab_o, bs, bo, entry)
    return res


def where(weight):
    """Where in the square most of a weight map is: 'top left' ... 'bottom right', 'middle'."""
    h, w = weight.shape
    cells = np.array([[weight[i * h // 3:(i + 1) * h // 3, j * w // 3:(j + 1) * w // 3].sum() for j in range(3)]
                      for i in range(3)])
    i, j = np.unravel_index(int(np.argmax(cells)), cells.shape)
    rows, cols = ("top", "middle", "bottom"), ("left", "middle", "right")
    if (i, j) == (1, 1):
        return "middle"
    return (rows[i] + " " + cols[j]) if i != 1 and j != 1 else (rows[i] if j == 1 else cols[j])


def shape_note(sm, om):
    """What the outline misses and adds, and where most of the missing part is."""
    miss = sm & ~om
    extra = om & ~sm
    ms, ex = miss.sum() / max(sm.sum(), 1), extra.sum() / max(sm.sum(), 1)
    if ms < 0.15 and ex < 0.15:
        return ""
    t = f"misses {100 * ms:.0f}% of the sheet's shape"
    if ms >= 0.15:
        t += f" (most at {where(miss)})"
    if ex >= 0.15:
        t += f", adds {100 * ex:.0f}%"
    return t


def flat_note(s, o, sm, om):
    """Where ours is smoothest compared with the sheet (fine and middle detail, tile by tile)."""
    ts = _tile_energy(s, sm, 1.0) + _tile_energy(s, sm, 2.5)
    to = _tile_energy(o, om, 1.0) + _tile_energy(o, om, 2.5)
    gap = np.maximum(ts - to, 0)
    if gap.sum() < 0.15 * ts.sum():
        return ""
    big = np.kron(gap, np.ones((3, 3)))  # 4 x 4 tiles on a 12 x 12 grid for where()
    return f"flatter than the sheet, most at {where(big)}"


def most_different(res, s, o, sm, om, lab_s, lab_o, bs, bo, entry):
    """A short note on what is most different: the lowest score's reason first, then the others."""
    scores = {k: res[k] for k in ("look", "detail", "colour") if res[k] is not None}
    if not scores or min(scores.values()) > 90:
        return "very close"
    notes = {"colour": colour_note(lab_s, lab_o) or ("different colour mix" if res["colour"] < 60 else ""),
             "detail": "; ".join(x for x in (flat_note(s, o, sm, om), detail_note(bs, bo)) if x),
             "look": shape_note(sm, om) if entry["kind"] == "object" else ""}
    names = {"look": "shape", "detail": "surface", "colour": "colour"}
    order = sorted(scores, key=scores.get)
    parts = [f"{names[k]}: {notes[k]}" for k in order if notes[k]]
    if not parts:
        return f"overall look (lowest: {order[0]} {scores[order[0]]:.0f})"
    return "; ".join(parts[:3])


def score(folder):
    with open(os.path.join(folder, "manifest.json")) as fh:
        man = json.load(fh)
    net = None
    if os.path.exists(os.path.join(folder, "net.json")):
        with open(os.path.join(folder, "net.json")) as fh:
            net = json.load(fh)
    out = {"dragon": man["dragon"], "sheet": man["sheet"], "neural": net is not None, "weights": WEIGHTS, "panels": []}
    for e in man["panels"]:
        row = {"name": e["name"], "label": e["label"], "kind": e["kind"], "flip": e["flip"], "scores": {}}
        for vname in e["files"]:
            if vname == "blank":
                continue
            row["scores"][vname] = score_pair(folder, e, vname, net)
        out["panels"].append(row)
    for vname in ("sheet", "blur", "ours", "gray", "other"):
        vals = [p["scores"][vname]["total"] for p in out["panels"] if vname in p["scores"]]
        if vals:
            out.setdefault("overall", {})[vname] = round(float(np.mean(vals)), 1)
    # the human-sized number: how far ours has come from "a different character" toward the sheet
    ov = out.get("overall", {})
    if "other" in ov and "ours" in ov:
        yard = ov["other"]
        for p in out["panels"]:
            if "ours" not in p["scores"]:
                continue
            o = p["scores"]["other"]["total"] if "other" in p["scores"] else yard
            p["scores"]["ours"]["likeness"] = round(100.0 * (p["scores"]["ours"]["total"] - o) / max(100.0 - o, 1e-9), 1)
        vals = [p["scores"]["ours"]["likeness"] for p in out["panels"] if "likeness" in p["scores"].get("ours", {})]
        out["likeness"] = round(float(np.mean(vals)), 1)
        # the same yardstick for the test images, from the overall scores
        out["likeness_overall"] = {k: round(100.0 * (v - yard) / max(100.0 - yard, 1e-9), 1)
                                   for k, v in ov.items() if k != "other"}
    with open(os.path.join(folder, "look_alike.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    write_report(folder, out)
    contact_sheet(folder, man, out)
    return out


def write_report(folder, out):
    L = [f"Look-alike check: {out['dragon']} against {out['sheet']}",
         "100 = the sheet itself, 0 = no more like it than a blank backdrop of its average colour.",
         "total = " + " + ".join(f"{v:.2f} x {k}" for k, v in out["weights"].items()) + "; outline shown, not counted.",
         "" if out["neural"] else "NOTE: no net.json, so look and DISTS are missing; totals use detail and colour only.",
         ""]
    L.append("overall: " + ", ".join(f"{k} {v}" for k, v in out.get("overall", {}).items()))
    if "likeness" in out:
        L.append(f"likeness: {out['likeness']:.0f}%  (0% = no closer than a different character in the same style, "
                 "100% = the sheet; a negative part is less like the sheet than the other character is)")
        L.append("likeness from overall scores: " + ", ".join(f"{k} {v:.0f}%" for k, v in out["likeness_overall"].items()))
    L.append("")
    for p in out["panels"]:
        s = p["scores"].get("ours")
        if not s:
            L.append(f"{p['label']}: no render of ours")
            continue
        g = p["scores"].get("gray")
        L.append(f"{p['label']}: {s['total']:.0f}" + (f" = likeness {s['likeness']:.0f}%" if "likeness" in s else "")
                 + f"  (look {s['look']}, detail {s['detail']}, colour {s['colour']}"
                 + (f", outline {s['outline']}" if s['outline'] is not None else "") + ")"
                 + (f"  gray {g['total']:.0f}" if g else "")
                 + (f"  other character {p['scores']['other']['total']:.0f}" if "other" in p["scores"] else "")
                 + f"  blurred sheet {p['scores']['blur']['total']:.0f}"
                 + ("  [ours mirrored]" if p["flip"] else ""))
        L.append(f"    most different: {s['note']}")
    with open(os.path.join(folder, "look_alike_report.txt"), "w") as fh:
        fh.write("\n".join(L) + "\n")


def _font(n):
    for f in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(f, n)
        except OSError:
            pass
    return ImageFont.load_default()


def _wrap(dr, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if dr.textlength(t, font=font) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def _tone(v):
    return (40, 150, 70) if v >= 70 else (210, 140, 20) if v >= 40 else (205, 50, 45)


def contact_sheet(folder, man, out, variant="ours", name="look_alike_sheet.png"):
    """One row per panel: sheet | ours, the total big, the parts small, the note under it."""
    t = SIZE // 2 + 40
    W, H = 2 * t + 470, t + 26
    rows = [p for p in out["panels"] if variant in p["scores"]]
    big, mid, small = _font(30), _font(17), _font(15)
    img = Image.new("RGB", (W, 70 + H * len(rows)), (238, 238, 240))
    dr = ImageDraw.Draw(img)
    ov = out.get("overall", {})
    head = f"{out['dragon']} dragon: looks like the sheet {ov.get(variant, 0):.0f} / 100"
    sub = "left: close-up sheet   right: ours, same view   (100 = the sheet itself, 0 = a blank)"
    if variant == "ours" and "likeness" in out:
        head = f"{out['dragon']} dragon: likeness {out['likeness']:.0f}%  (score {ov.get('ours', 0):.0f}, another dragon {ov['other']:.0f})"
        sub = "left: sheet, right: ours.  Likeness 0% = no closer than another dragon, 100% = the sheet"
    dr.text((14, 12), head, fill=(20, 20, 20), font=_font(24))
    dr.text((14, 44), sub, fill=(70, 70, 70), font=small)
    ents = {e["name"]: e for e in man["panels"]}
    for k, p in enumerate(rows):
        y = 70 + k * H
        e, s = ents[p["name"]], p["scores"][variant]
        a = Image.open(os.path.join(folder, e["files"]["sheet"])).resize((t - 10, t - 10))
        b = Image.open(os.path.join(folder, e["files"][variant])).resize((t - 10, t - 10))
        img.paste(a, (8, y + 8))
        img.paste(b, (8 + t, y + 8))
        x = 2 * t + 18
        dr.text((x, y + 10), p["label"], fill=(20, 20, 20), font=mid)
        dr.text((x, y + 34), f"{s['total']:.0f}", fill=_tone(s["total"]), font=big)
        parts = [f"look {s['look']:.0f}" if s["look"] is not None else "look n/a",
                 f"detail {s['detail']:.0f}", f"colour {s['colour']:.0f}"]
        if s["outline"] is not None:
            parts.append(f"outline {s['outline']:.0f} (not counted)")
        if "likeness" in s:
            dr.text((x + 70, y + 30), f"likeness {s['likeness']:.0f}%", fill=_tone(max(s["likeness"], 0) * 0.7 + 30), font=mid)
        dr.text((x + 70, y + 52), "   ".join(parts[:3]), fill=(60, 60, 60), font=small)
        if len(parts) > 3:
            dr.text((x + 70, y + 72), parts[3], fill=(110, 110, 110), font=small)
        yy = y + 96
        for line in _wrap(dr, "Most different: " + s["note"], small, W - x - 14)[:5]:
            dr.text((x, yy), line, fill=(40, 40, 40), font=small)
            yy += 19
        dr.line((0, y + H - 2, W, y + H - 2), fill=(205, 205, 208), width=1)
    img.save(os.path.join(folder, name))
    return img


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--layout", required=True)
    p.add_argument("--sheet", required=True)
    p.add_argument("--renders", required=True)
    p.add_argument("--variant", action="append", default=[], help="name=file prefix, e.g. gray=gray_")
    p.add_argument("--out", required=True)
    o = sub.add_parser("other", help="add the other sheet's panels as a 'different character' yardstick")
    o.add_argument("folder")
    o.add_argument("--from", dest="other", required=True)
    s = sub.add_parser("score")
    s.add_argument("folder")
    a = ap.parse_args(argv)
    if a.cmd == "other":
        print(f"added {add_other(a.folder, a.other)} 'other character' panels")
    elif a.cmd == "prepare":
        prepare(a.layout, a.sheet, a.renders, a.out, dict(v.split("=", 1) for v in a.variant))
    else:
        out = score(a.folder)
        print(open(os.path.join(a.folder, "look_alike_report.txt")).read())
        return out


if __name__ == "__main__":
    main()
