"""The form eye (build log step 31): judges the SHAPE of a head against its sheet, not its colour.

The look-alike eye (step 28) reads a painted render and weighs colour and framing first, so a
sculpted brow or a shorter snout hardly moves it. This eye looks at clay pictures from
models/form_views.py and measures only form:

* landmarks: the sheet's snout tip, eye, chin and mouth corner, marked by hand once per view
  (SHEET below), against the same points projected from the model. A best-fit move, turn and scale
  (Procrustes) lines ours up with the sheet; what is left over is the proportion error.
* outline: both silhouettes in the head's box, after that line-up. "Core" first opens the mask
  (rolls a ball about a fifteenth of the snout's length round it), which takes away thin spikes and
  teeth, so the head's mass is compared; then the overlap (IoU) and how far each outline lies from
  the other (chamfer).
* profile: the side view's top and bottom outline from the snout tip back to the eye (slope,
  hook, brow bump, jaw depth).
* angles: the horns' rise (root to middle, in the image) and, in the mouth view, how wide the
  jaw opens.

No AI models, no colour. Everything is in units of the sheet's eye-to-snout-tip length, so the
picture size does not matter.

    python -m openblendeye.form_eye DIR [--json out.json] [--overlay out.png]

DIR holds side.png, mouth.png, 34.png, front.png and landmarks.json from form_views.py.
"""

import json
import math
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
INPUT = os.path.join(HERE, "..", "examples", "fire_head", "input")

# The fire dragon's close-up sheet, hand-marked once (pixels of examples/fire_head/input/*).
# box: the head's region (x0, y0, x1, y1); horn: the near horn's root and a point 60% along it.
SHEET = {
    "side": {"file": "sheet_head_side.png", "box": (0, 100, 430, 610), "skull_box": (0, 250, 345, 600),
             "pts": {"snout_tip": (42, 440), "eye_L": (238, 350), "chin": (105, 555), "mouth_corner": (315, 468),
                     "brow_L": (232, 322)},
             "horn": ((310, 235), (480, 105)), "teeth_out": 0.10,
             "skull": [(42, 425), (55, 405), (100, 385), (150, 360), (200, 335), (240, 322), (300, 300), (345, 285),
                       (345, 525), (305, 505), (270, 495), (220, 500), (175, 520), (130, 548), (100, 558),
                       (80, 545), (65, 520), (50, 505), (45, 470)]},
    "mouth": {"file": "sheet_head_mouth.png", "box": (0, 80, 440, 720), "skull_box": (0, 150, 380, 690),
              "pts": {"snout_tip": (48, 290), "eye_L": (272, 248), "chin": (138, 612), "mouth_corner": (295, 405),
                      "brow_L": (268, 218)},
              "horn": ((330, 180), (520, 75)),
              "skull": [(45, 240), (60, 222), (100, 213), (150, 205), (200, 205), (240, 212), (280, 215),
                        (320, 195), (380, 185), (380, 520), (330, 555), (300, 575), (270, 605), (240, 640),
                        (205, 665), (170, 660), (145, 640), (133, 615), (140, 560), (150, 510), (155, 460),
                        (150, 410), (140, 365), (125, 335), (90, 330), (60, 330), (47, 300)]},
    "34": {"file": "sheet_head_34.png", "box": (60, 100, 470, 650), "skull_box": (60, 280, 460, 640),
           "pts": {"snout_tip": (110, 455), "eye_L": (298, 363), "chin": (163, 605), "brow_L": (290, 335)},
           "horn": ((350, 200), (500, 100)),
           "skull": [(115, 440), (140, 415), (180, 395), (230, 370), (280, 340), (330, 320), (400, 310),
                     (460, 330), (460, 500), (400, 520), (330, 525), (295, 535), (270, 545), (240, 575),
                     (205, 600), (175, 608), (160, 585), (150, 560), (135, 535), (118, 505), (112, 470)]},
    "front": {"file": "sheet_head_front.png", "box": (120, 100, 650, 660), "skull_box": (180, 260, 590, 660),
              "pts": {"eye_L": (468, 393), "eye_R": (305, 393), "snout_tip": (385, 540), "chin": (385, 625)},
              "horn": None,
              "skull": [(385, 280), (440, 300), (500, 330), (530, 380), (535, 430), (510, 470), (470, 500),
                        (445, 530), (425, 565), (405, 590), (390, 640), (375, 640), (365, 590), (345, 565),
                        (325, 530), (300, 500), (260, 470), (235, 430), (240, 380), (270, 330), (330, 300)]},
}
VIEWS = ("side", "mouth", "34", "front")


def sheet_mask(path):
    im = cv2.imread(path).astype(np.float32)
    h, w = im.shape[:2]
    border = np.r_[im[:6].reshape(-1, 3), im[:, :6].reshape(-1, 3)]
    bg = np.median(border, 0)
    d = np.abs(im - bg).sum(2)
    m = (d > 30).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    return fill_holes(m), (w, h)


def fill_holes(m):
    """Background is what connects to the picture's top, left or right edge (the sheet crops the
    neck at the bottom); every other gap inside the creature is filled."""
    n, lab = cv2.connectedComponents((1 - m).astype(np.uint8), connectivity=4)
    edge = np.unique(np.r_[lab[0], lab[:, 0], lab[:, -1]])
    bg = np.isin(lab, edge[edge > 0]) | ((lab == 0) & (m == 0))
    return (~bg).astype(np.uint8)


def procrustes(A, B):
    """Similarity (scale, turn, move, no mirror) taking points A onto B by least squares."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    ca, cb = A.mean(0), B.mean(0)
    A0, B0 = A - ca, B - cb
    U, S, Vt = np.linalg.svd(A0.T @ B0)
    D = np.eye(2)
    if np.linalg.det(U @ Vt) < 0:
        D[1, 1] = -1
    R = (U @ D @ Vt).T
    s = (S * np.diag(D)).sum() / (A0 ** 2).sum()
    t = cb - s * R @ ca
    M = np.c_[s * R, t]
    return M


def apply(M, P):
    P = np.asarray(P, float)
    return P @ M[:, :2].T + M[:, 2]


def outline(m):
    e = cv2.morphologyEx(m, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    return e > 0


def chamfer(a, b):
    """Mean distance from each outline to the other (pixels), both ways averaged."""
    oa, ob = outline(a), outline(b)
    if not oa.any() or not ob.any():
        return 1e3
    da = cv2.distanceTransform((~oa).astype(np.uint8), cv2.DIST_L2, 3)
    db = cv2.distanceTransform((~ob).astype(np.uint8), cv2.DIST_L2, 3)
    return 0.5 * (db[oa].mean() + da[ob].mean())


def iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 0.0


def angle(p, q):
    """Rise of the line p->q above the image's horizontal, degrees (image y points down)."""
    return math.degrees(math.atan2(-(q[1] - p[1]), abs(q[0] - p[0]) + 1e-9))


def jaw_angle(pts):
    c = np.array(pts["mouth_corner"])
    a, b = np.array(pts["snout_tip"]) - c, np.array(pts["chin"]) - c
    return math.degrees(math.acos(np.clip(a @ b / np.linalg.norm(a) / np.linalg.norm(b), -1, 1)))


def horn_line(lm, side="Horn_L"):
    P, u = np.array(lm[side]), np.array(lm[side + "_u"])
    if len(P) != len(u):
        return None
    root, mid = P[u < 0.1].mean(0), P[(u > 0.5) & (u < 0.7)].mean(0)
    return root, mid


def judge_view(view, ours_png, lm, keep=None):
    S = SHEET[view]
    sm, (w, h) = sheet_mask(os.path.join(INPUT, S["file"]))
    rgba = cv2.imread(ours_png, cv2.IMREAD_UNCHANGED)
    om = (rgba[:, :, 3] > 127).astype(np.uint8)
    om = cv2.morphologyEx(om, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    keys = [k for k in S["pts"] if k in lm]
    A = np.array([lm[k] for k in keys])
    B = np.array([S["pts"][k] for k in keys])
    M = procrustes(A, B)
    D = np.linalg.norm(np.subtract(S["pts"]["snout_tip"], S["pts"].get("eye_L", S["pts"]["snout_tip"]))) or 200
    lm_rms = float(np.sqrt(((apply(M, A) - B) ** 2).sum(1).mean()) / D)
    wm = cv2.warpAffine(om, M, (w, h), flags=cv2.INTER_NEAREST)
    x0, y0, x1, y1 = S["box"]
    box = np.zeros((h, w), bool)
    box[y0:y1, x0:x1] = True
    r = max(3, int(round(D / 15)))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    sc_ = cv2.morphologyEx(sm, cv2.MORPH_OPEN, ker).astype(bool) & box
    oc_ = cv2.morphologyEx(wm, cv2.MORPH_OPEN, ker).astype(bool) & box
    res = {"lm_rms": round(lm_rms, 4), "core_iou": round(iou(sc_, oc_), 4),
           "raw_iou": round(iou(sm.astype(bool) & box, wm.astype(bool) & box), 4),
           "chamfer": round(float(chamfer(sc_.astype(np.uint8), oc_.astype(np.uint8)) / D), 4),
           "scale": round(float(np.linalg.norm(M[:, 0])), 4)}
    # the skull alone: our skin with horns and spikes cut away, the sheet's traced outline
    sk = os.path.join(os.path.dirname(ours_png), "skull_" + os.path.basename(ours_png))
    if os.path.exists(sk):
        x0, y0, x1, y1 = S["skull_box"]
        sbox = np.zeros((h, w), bool)
        sbox[y0:y1, x0:x1] = True
        ss = np.zeros((h, w), np.uint8)
        cv2.fillPoly(ss, [np.array(S["skull"], np.int32)], 1)
        a = cv2.imread(sk, cv2.IMREAD_UNCHANGED)[:, :, 3] > 127
        om_s = cv2.morphologyEx(a.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        om_s = fill_holes(om_s)
        ws = cv2.warpAffine(om_s, M, (w, h), flags=cv2.INTER_NEAREST)
        ws = cv2.morphologyEx(ws, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r // 2 + 1,) * 2))
        ss_b, ws_b = ss.astype(bool) & sbox, ws.astype(bool) & sbox
        res["skull_iou"] = round(iou(ss_b, ws_b), 4)
        res["skull_chamfer"] = round(float(chamfer(ss_b.astype(np.uint8), ws_b.astype(np.uint8)) / D), 4)
        sc_, oc_ = ss_b, ws_b          # the profile below reads the skull, not the spikes
        if keep is not None:
            keep[view + "_skull"] = (ss_b, ws_b)
        tp = os.path.join(os.path.dirname(ours_png), "teeth_" + os.path.basename(ours_png))
        if "teeth_out" in S and os.path.exists(tp):
            t = cv2.imread(tp, cv2.IMREAD_UNCHANGED)[:, :, 3] > 100
            dist = cv2.distanceTransform((~a).astype(np.uint8), cv2.DIST_L2, 3)
            out = dist[t & ~a]
            sc = float(np.linalg.norm(M[:, 0]))
            res["teeth_out"] = round(float(np.percentile(out, 95)) * sc / D if len(out) else 0.0, 4)
            res["teeth_out_sheet"] = S["teeth_out"]
    if view in ("side", "34"):
        # proportions: snout length against the mouth's depth, the snout's depth at the front, how
        # close the brow sits over the eye (all as ratios, so no line-up is needed)
        P, Q = lm, S["pts"]
        dd = lambda X, a, b: float(np.linalg.norm(np.subtract(X[a], X[b])))
        rat = {}
        for nm, (a1, b1, a2, b2) in {"snout_len": ("eye_L", "snout_tip", "eye_L", "mouth_corner"),
                                     "snout_depth": ("chin", "snout_tip", "eye_L", "snout_tip"),
                                     "brow_drop": ("brow_L", "eye_L", "eye_L", "snout_tip")}.items():
            if all(k in P and k in Q for k in (a1, b1, a2, b2)):
                ours_r, sheet_r = dd(P, a1, b1) / dd(P, a2, b2), dd(Q, a1, b1) / dd(Q, a2, b2)
                rat[nm] = [round(ours_r, 3), round(sheet_r, 3)]
        res["ratios"] = rat
    if view == "side":
        # top and bottom outline from the snout tip back to the eye, in the sheet's frame
        xa, xb = int(S["pts"]["snout_tip"][0]), int(S["pts"]["eye_L"][0])
        errs = []
        for x in range(xa + 2, xb):
            cs, co = np.where(sc_[:, x])[0], np.where(oc_[:, x])[0]
            if len(cs) and len(co):
                errs.append((abs(cs.min() - co.min()) + abs(cs.max() - co.max())) / 2)
            else:
                errs.append(D * 0.3)
        res["profile"] = round(float(np.mean(errs)) / D, 4)
    if S["horn"] is not None and "Horn_L" in lm:
        hl = horn_line(lm)
        if hl is not None:
            root, mid = apply(M, np.array(hl))
            res["horn_deg"] = round(angle(root, mid), 1)
            res["horn_sheet_deg"] = round(angle(*S["horn"]), 1)
    if view == "mouth" and "mouth_corner" in lm:
        res["jaw_deg"] = round(jaw_angle(lm), 1)
        res["jaw_sheet_deg"] = round(jaw_angle(S["pts"]), 1)
    if keep is not None:
        keep[view] = (sm, wm, sc_, oc_, M, A, B)
    return res


def total(views):
    """One form score, 0 to 100: the skull's overlap and outline with the landmarks (60%), the whole
    silhouette with spikes and horns (15%), then profile, horn rise, jaw opening and teeth (25%)."""
    vs, crest, extra = [], [], []
    for v, r in views.items():
        vs.append(0.5 * r.get("skull_iou", r["core_iou"]) + 0.25 * (1 - min(1, r.get("skull_chamfer", r["chamfer"]) / 0.12))
                  + 0.25 * (1 - min(1, r["lm_rms"] / 0.25)))
        crest.append(r["core_iou"])
        for nm, (o, sh) in r.get("ratios", {}).items():
            extra.append(1 - min(1, abs(math.log(max(o, 1e-3) / sh)) / math.log(2.5)))
        if "teeth_out" in r:
            extra.append(1 - min(1, abs(r["teeth_out"] - r["teeth_out_sheet"]) / 0.3))
        if "profile" in r:
            extra.append(1 - min(1, r["profile"] / 0.2))
        if "horn_deg" in r:
            extra.append(1 - min(1, abs(r["horn_deg"] - r["horn_sheet_deg"]) / 60))
        if "jaw_deg" in r:
            extra.append(1 - min(1, abs(r["jaw_deg"] - r["jaw_sheet_deg"]) / 60))
    return round(100 * (0.6 * np.mean(vs) + 0.15 * np.mean(crest) + 0.25 * (np.mean(extra) if extra else 0)), 2)


def judge(d, overlay=None):
    lm = json.load(open(os.path.join(d, "landmarks.json")))["landmarks"]
    keep = {} if overlay else None
    views = {v: judge_view(v, os.path.join(d, f"{v}.png"), lm[v], keep) for v in VIEWS if v in lm}
    out = {"form": total(views), "views": views}
    if overlay:
        draw(keep, overlay)
    return out


def draw(keep, path):
    """Sheet outline green, ours red (after the line-up), core masks tinted; landmarks as dots."""
    tiles = []
    for v in VIEWS:
        if v not in keep or v.endswith("_skull"):
            continue
        sm, wm, sc_, oc_, M, A, B = keep[v]
        im = cv2.imread(os.path.join(INPUT, SHEET[v]["file"]))
        im = (im * 0.45 + 140 * 0.55).astype(np.uint8)
        im[sc_ & ~oc_] = (0.5 * im[sc_ & ~oc_] + (40, 150, 40)).clip(0, 255)
        im[oc_ & ~sc_] = (0.5 * im[oc_ & ~sc_] + (40, 40, 160)).clip(0, 255)
        im[outline(sc_.astype(np.uint8))] = (0, 200, 0)
        im[outline(oc_.astype(np.uint8))] = (0, 0, 230)
        for p in B:
            cv2.circle(im, tuple(int(x) for x in p), 6, (0, 160, 0), 2)
        for p in apply(M, A):
            cv2.circle(im, tuple(int(x) for x in p), 6, (0, 0, 230), 2)
        if v + "_skull" in keep:
            ss_b, ws_b = keep[v + "_skull"]
            im[outline(ss_b.astype(np.uint8))] = (0, 255, 255)
            im[outline(ws_b.astype(np.uint8))] = (255, 0, 255)
        x0, y0, x1, y1 = SHEET[v]["box"]
        cv2.rectangle(im, (x0, y0), (x1 - 1, y1 - 1), (90, 90, 90), 1)
        tiles.append(cv2.resize(im, (380, int(380 * im.shape[0] / im.shape[1]))))
    hh = max(t.shape[0] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, hh - t.shape[0], 0, 4, cv2.BORDER_CONSTANT, value=(230, 230, 230)) for t in tiles]
    cv2.imwrite(path, np.hstack(tiles))


def main():
    d = sys.argv[1]
    a = lambda n: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else None
    r = judge(d, a("--overlay"))
    if a("--json"):
        json.dump(r, open(a("--json"), "w"), indent=1)
    for v, x in r["views"].items():
        print(f"{v:6s} " + " ".join(f"{k} {val}" for k, val in x.items()))
    print("FORM", r["form"])


if __name__ == "__main__":
    main()
