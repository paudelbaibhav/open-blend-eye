"""The colour picker eye (build log step 35): the sheet's colours, picked region by region.

Baibhav's idea (Dec 15): "go deeply on searching like color picker to get the color of the dragons".
The colour eye (look-alike nets) and the gap eye's "skin colour" check each give one number for the
whole head. A painter does not work like that: they pick the colour of each zone from the reference
(the lit top of a scale, its shadow, the hot orange seam, the belly band, the horn, the dark spike tip,
the fang, the gum, the tongue, the iris) and mix each one. This eye does the same, on the sheet's four
head panels and on our painted pictures, with the same code:

* every pixel of the head is put in a zone by its Lab colour (zones() below, thresholds read off the
  sheet), the zones that share a hue are split by lightness into shadow / mid / light;
* each zone's colour is its median (the colour picker), plus how much of the head it covers;
* ours against the sheet: the colour distance (CIEDE2000) per zone and the share per zone.

`palette()` is the sheet's palette (palette.json + a swatch picture). `match()` gives the per-zone
distances; the paint loop (models/colour_match.py) turns them into paint changes, so the head's paint
moves toward the picked colours on its own.

    python -m openblendeye.colour_picker --sheet OUT_DIR            # the sheet's palette
    python -m openblendeye.colour_picker VIEWS_DIR [--json out.json] # ours against the sheet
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


def zones(im, m, pts, view):
    """Zone masks of one picture (BGR, subject mask, landmarks)."""
    cl = GE.classes(im)
    L, C, h = cl["L"], cl["C"], cl["h"]
    D = GE.unit(pts, view)
    horn = GE.horn_mask(cl, m, pts, view)
    eye = cl["eye"] & m & ~horn
    # the eye zone is only the iris near the eye landmark (lit scale tips can be as bright)
    yy, xx = np.mgrid[:im.shape[0], :im.shape[1]]
    near = np.zeros_like(m)
    for k in ("eye_L", "eye_R"):
        if k in pts:
            near |= np.hypot(xx - pts[k][0], yy - pts[k][1]) < 0.12 * D
    eye &= near
    body = m & ~horn & ~eye
    dark = body & (L < 22)
    teeth = body & (L > 62) & (C >= 5) & (C < 32) & (h > 35) & (h < 110)
    pink = body & cl["pink"] & ~teeth
    if view != "mouth":
        pink[:] = False
    orange = body & ~dark & ~teeth & (h > 42) & (h < 85) & (C >= 40) & (L >= 38)
    red = body & ~dark & ~teeth & ~pink & ~orange & (C >= 25) & (h > 5) & (h <= 50)
    # orange: the big bands (belly, lips) against the small lit bits (scale rims, hot seams)
    n, lab_, st, _ = cv2.connectedComponentsWithStats(orange.astype(np.uint8))
    big = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] > (0.18 * D) ** 2]
    band = np.isin(lab_, big)
    z = {"horn": horn, "eye": eye, "dark": dark, "teeth": teeth, "mouth": pink,
         "orange_band": band, "orange_lit": orange & ~band}
    # red skin split by lightness on the sheet's own cut points (fixed, so ours is cut the same way)
    for nm, lo, hi in (("red_shadow", 0, 34), ("red_mid", 34, 46), ("red_light", 46, 101)):
        z[nm] = red & (L >= lo) & (L < hi)
    return z, cl


def _lab_median(im, mask):
    if mask.sum() < 20:
        return None
    x = cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2LAB).astype(np.float32)[mask]
    L, a, b = np.median(x[:, 0]) * 100 / 255, np.median(x[:, 1]) - 128, np.median(x[:, 2]) - 128
    return [round(float(L), 1), round(float(a), 1), round(float(b), 1)]


def lab_to_hex(lab):
    px = np.array([[[lab[0] * 255 / 100, lab[1] + 128, lab[2] + 128]]], np.float32).clip(0, 255).astype(np.uint8)
    b, g, r = cv2.cvtColor(px, cv2.COLOR_LAB2BGR)[0, 0]
    return "#%02x%02x%02x" % (r, g, b)


def de2000(l1, l2):
    """CIEDE2000 colour distance."""
    L1, a1, b1 = l1
    L2, a2, b2 = l2
    C1, C2 = np.hypot(a1, b1), np.hypot(a2, b2)
    Cb = (C1 + C2) / 2
    G = 0.5 * (1 - np.sqrt(Cb ** 7 / (Cb ** 7 + 25 ** 7)))
    a1p, a2p = a1 * (1 + G), a2 * (1 + G)
    C1p, C2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p, h2p = np.degrees(np.arctan2(b1, a1p)) % 360, np.degrees(np.arctan2(b2, a2p)) % 360
    dL, dC = L2 - L1, C2p - C1p
    dh = h2p - h1p
    if C1p * C2p == 0:
        dh = 0
    elif dh > 180:
        dh -= 360
    elif dh < -180:
        dh += 360
    dH = 2 * np.sqrt(C1p * C2p) * np.sin(np.radians(dh / 2))
    Lb, Cbp = (L1 + L2) / 2, (C1p + C2p) / 2
    hb = (h1p + h2p) / 2 if abs(h1p - h2p) <= 180 else (h1p + h2p + 360) / 2
    if C1p * C2p == 0:
        hb = h1p + h2p
    T = (1 - 0.17 * np.cos(np.radians(hb - 30)) + 0.24 * np.cos(np.radians(2 * hb))
         + 0.32 * np.cos(np.radians(3 * hb + 6)) - 0.20 * np.cos(np.radians(4 * hb - 63)))
    dth = 30 * np.exp(-(((hb - 275) / 25) ** 2))
    Rc = 2 * np.sqrt(Cbp ** 7 / (Cbp ** 7 + 25 ** 7))
    Sl = 1 + 0.015 * (Lb - 50) ** 2 / np.sqrt(20 + (Lb - 50) ** 2)
    Sc, Sh = 1 + 0.045 * Cbp, 1 + 0.015 * Cbp * T
    Rt = -np.sin(np.radians(2 * dth)) * Rc
    return float(np.sqrt((dL / Sl) ** 2 + (dC / Sc) ** 2 + (dH / Sh) ** 2 + Rt * (dC / Sc) * (dH / Sh)))


def pick(view, d=None):
    """Per zone: median Lab and share of the head, for the sheet (d None) or ours (views folder d)."""
    im, m, pts, _ = GE.load(view, d)
    m = GE.clip_like_sheet(m, pts, view)
    z, _ = zones(im, m, pts, view)
    tot = max(m.sum(), 1)
    return {k: {"lab": _lab_median(im, v), "share": round(float(v.sum() / tot), 4)} for k, v in z.items()}


def palette(out=None):
    """The sheet's palette over the four head panels (each zone pooled over the views it shows in)."""
    per = {v: pick(v) for v in VIEWS}
    pal = {}
    for k in per["side"]:
        labs = [per[v][k]["lab"] for v in VIEWS if per[v][k]["lab"]]
        shares = [per[v][k]["share"] for v in VIEWS if per[v][k]["lab"]]
        if not labs:
            continue
        lab = [round(float(np.median([x[i] for x in labs])), 1) for i in range(3)]
        pal[k] = {"lab": lab, "hex": lab_to_hex(lab), "share": round(float(np.mean(shares)), 4)}
    res = {"palette": pal, "views": per}
    if out:
        os.makedirs(out, exist_ok=True)
        json.dump(res, open(os.path.join(out, "palette.json"), "w"), indent=1)
        swatch(pal, os.path.join(out, "palette.png"))
    return res


def swatch(pal, path, ours=None):
    from PIL import Image, ImageDraw, ImageFont

    names = list(pal)
    w, rowh = 560 if ours else 360, 44
    img = Image.new("RGB", (w, rowh * len(names) + 30), (30, 30, 30))
    dr = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15)
    except OSError:
        f = ImageFont.load_default()
    dr.text((10, 6), "sheet" + ("                       ours" if ours else ""), fill=(230, 230, 230), font=f)
    for i, k in enumerate(names):
        y = 30 + i * rowh
        dr.rectangle((10, y, 90, y + rowh - 6), fill=pal[k]["hex"])
        dr.text((100, y + 4), "%s %s" % (k, pal[k]["hex"]), fill=(230, 230, 230), font=f)
        dr.text((100, y + 22), "%.0f%% of the head" % (100 * pal[k]["share"]), fill=(170, 170, 170), font=f)
        if ours and ours.get(k, {}).get("lab"):
            o = ours[k]
            dr.rectangle((300, y, 380, y + rowh - 6), fill=lab_to_hex(o["lab"]))
            dr.text((390, y + 4), "dE %.1f" % o["de"], fill=(230, 230, 230), font=f)
            dr.text((390, y + 22), "%.0f%% of the head" % (100 * o["share"]), fill=(170, 170, 170), font=f)
    img.save(path)


_PAL = None


def sheet_palette():
    global _PAL
    if _PAL is None:
        _PAL = palette()
    return _PAL


def match(d):
    """Ours (views folder d) against the sheet, zone by zone and view by view."""
    sp = sheet_palette()
    zones_out, per = {}, {}
    for v in VIEWS:
        o, s = pick(v, d), sp["views"][v]
        per[v] = {}
        for k in s:
            if s[k]["lab"] is None or s[k]["share"] < 0.004:
                continue
            de = de2000(s[k]["lab"], o[k]["lab"]) if o[k]["lab"] else 40.0
            per[v][k] = {"sheet": s[k]["lab"], "ours": o[k]["lab"], "de": round(de, 1),
                         "share_sheet": s[k]["share"], "share_ours": o[k]["share"]}
    for k in sp["palette"]:
        rows = [per[v][k] for v in VIEWS if k in per[v]]
        if not rows:
            continue
        labs = [r["ours"] for r in rows if r["ours"]]
        lab = [round(float(np.median([x[i] for x in labs])), 1) for i in range(3)] if labs else None
        zones_out[k] = {"de": round(float(np.mean([r["de"] for r in rows])), 1), "lab": lab,
                        "share": round(float(np.mean([r["share_ours"] for r in rows])), 4),
                        "share_sheet": sp["palette"][k]["share"]}
    # one number: 100 = every zone's colour and share as the sheet's (dE 0 -> 100, dE 25 -> 0)
    w = {k: max(sp["palette"][k]["share"], 0.01) for k in zones_out}
    tw = sum(w.values())
    col = sum(w[k] * max(0.0, 1 - zones_out[k]["de"] / 25.0) for k in zones_out) / tw
    shr = 1 - 0.5 * sum(abs(zones_out[k]["share"] - zones_out[k]["share_sheet"]) for k in zones_out)
    score = round(100 * (0.7 * col + 0.3 * max(shr, 0.0)), 1)
    return {"PICKER": score, "zones": zones_out, "views": per}


def checks(d, res=None):
    """Named problems for the loop: a zone's colour off (dE over 8) or its share off by half."""
    r = res or match(d)
    rows = []
    words = {"red_light": "lit tops of the scales", "red_mid": "red skin", "red_shadow": "scale shadows",
             "orange_band": "belly and lip band", "orange_lit": "hot orange rims and seams", "dark": "dark seams and tips",
             "horn": "horns", "eye": "iris", "teeth": "fangs", "mouth": "mouth inside"}
    for k, z in r["zones"].items():
        e = z["de"] / 8.0
        rows.append({"check": "colour " + k, "err": round(e, 2), "flag": e > 1, "sign": 0, "fix": "paint_" + k,
                     "says": "the %s are off the sheet's colour (dE %.1f)" % (words.get(k, k), z["de"]),
                     "detail": z})
        s, o = z["share_sheet"], z["share"]
        if s > 0.02:
            e = abs(np.log((o + 0.005) / (s + 0.005))) / np.log(1.6)
            rows.append({"check": "share " + k, "err": round(float(e), 2), "flag": bool(e > 1), "sign": 1 if o > s else -1,
                         "fix": "share_" + k, "says": "%s cover %s of the head than on the sheet" % (
                             words.get(k, k), "more" if o > s else "less"), "detail": {"ours": o, "sheet": s}})
    return rows


def main():
    a = sys.argv[1:]
    if a[0] == "--sheet":
        r = palette(a[1])
        for k, v in r["palette"].items():
            print("%-12s %s Lab %s  %4.1f%%" % (k, v["hex"], v["lab"], 100 * v["share"]))
        return
    r = match(a[0])
    for k, z in r["zones"].items():
        print("%-12s dE %5.1f  share %4.1f%% (sheet %4.1f%%)" % (k, z["de"], 100 * z["share"], 100 * z["share_sheet"]))
    print("PICKER", r["PICKER"])
    if "--json" in a:
        json.dump(r, open(a[a.index("--json") + 1], "w"), indent=1)
    if "--swatch" in a:
        swatch(sheet_palette()["palette"], a[a.index("--swatch") + 1], r["zones"])


if __name__ == "__main__":
    main()
