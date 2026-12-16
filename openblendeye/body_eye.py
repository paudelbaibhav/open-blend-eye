"""Whole-body form and proportion eye (step 36).

Reads the masks the look-alike pairs already hold (VIEW_sheet_mask.png and VIEW_ours_mask.png, the
same frame for both) and measures the same named proportions on the sheet and on our render, with
the same code. A check fails when ours is more than TOL away from the sheet's value. The sheet
against itself fails nothing (run with --self).

The checks are the ones that make a dragon read as a baby or as a powerful adult:
  front/back  belly clearance (long legs read as a foal), torso width, leg thickness, stance width
  side        belly clearance, leg thickness, chest depth (belly line under the chest against the hips)
and the outline overlap (IoU) per view.

    python -m openblendeye.body_eye PAIRS_DIR [--self] [--json OUT]
"""
import json
import sys

import numpy as np
from PIL import Image

TOL = 0.15
VIEWS = ["body_front", "body_34", "body_side", "body_back"]


def load(d, view, who):
    m = np.array(Image.open(f"{d}/{view}_{who}_mask.png").convert("L")) > 127
    return m


def bbox(m):
    ys, xs = np.nonzero(m)
    return ys.min(), ys.max(), xs.min(), xs.max()


def runs(row):
    """Foreground runs in one row: list of (start, end) inclusive."""
    r = np.diff(np.r_[0, row.astype(int), 0])
    s = np.nonzero(r == 1)[0]
    e = np.nonzero(r == -1)[0] - 1
    return list(zip(s, e))


def bottom_gap(m, cols, y1):
    """For each column, how many background pixels from the bottom line up to the first body pixel."""
    g = []
    for c in cols:
        col = m[: y1 + 1, c]
        fg = np.nonzero(col)[0]
        if len(fg) == 0:
            continue
        # the lowest run that starts at the ground is a leg or tail: skip columns that touch the ground
        if col[y1 - 1] or col[y1]:
            continue
        g.append(y1 - fg.max())
    return float(np.median(g)) if g else 0.0


def front_measures(m, back=False):
    y0, y1, x0, x1 = bbox(m)
    H = y1 - y0 + 1
    cx = 0.5 * (x0 + x1)
    out = {}
    # legs: two rows near the ground
    rows = [int(y1 - f * H) for f in (0.05, 0.09, 0.13)]
    lw, st = [], []
    for r in rows:
        R = [s for s in runs(m[r]) if s[1] - s[0] >= 2]
        if len(R) >= 2:
            a, b = R[0], R[-1]
            lw.append(((a[1] - a[0] + 1) + (b[1] - b[0] + 1)) / 2 / H)
            st.append((0.5 * (b[0] + b[1]) - 0.5 * (a[0] + a[1])) / H)
    out["leg_thick"] = float(np.mean(lw)) if lw else 0.0
    out["stance"] = float(np.mean(st)) if st else 0.0
    # torso width a third of the way up: the run that holds the centre
    tw = []
    for f in (0.30, 0.36, 0.42):
        r = int(y1 - f * H)
        for s, e in runs(m[r]):
            if s <= cx <= e:
                tw.append((e - s + 1) / H)
    out["torso_wide"] = float(np.mean(tw)) if tw else 0.0
    if not back:
        # belly clearance under the chest: the centre columns (the tail hangs there in the back view)
        w = x1 - x0
        cols = range(int(cx - 0.06 * w), int(cx + 0.06 * w) + 1)
        out["clearance"] = bottom_gap(m, cols, y1) / H
    return out


def side_measures(m):
    y0, y1, x0, x1 = bbox(m)
    H = y1 - y0 + 1
    W = x1 - x0 + 1
    out = {}
    lw = []
    for f in (0.05, 0.09, 0.13):
        r = int(y1 - f * H)
        R = [s for s in runs(m[r]) if s[1] - s[0] >= 2]
        # the leg runs: the narrow ones (the tail is long and thin, skip runs longer than 10% of W)
        R = [s for s in R if (s[1] - s[0] + 1) < 0.1 * W]
        if R:
            lw.append(np.mean([s[1] - s[0] + 1 for s in R]) / H)
    out["leg_thick"] = float(np.mean(lw)) if lw else 0.0
    # the body is the left 60% (snout at left); clearance under the chest and under the belly
    cols_chest = range(int(x0 + 0.18 * W), int(x0 + 0.30 * W))
    cols_belly = range(int(x0 + 0.30 * W), int(x0 + 0.45 * W))
    out["clear_chest"] = bottom_gap(m, cols_chest, y1) / H
    out["clear_belly"] = bottom_gap(m, cols_belly, y1) / H
    return out


def measures(m, view):
    if view == "body_side":
        return side_measures(m)
    if view == "body_front":
        return front_measures(m)
    if view == "body_back":
        return front_measures(m, back=True)
    return {}


NAMES = {"leg_thick": ("legs too thin (reads young)", "legs too thick"),
         "stance": ("feet too close together", "feet too far apart"),
         "torso_wide": ("chest and hips too narrow (reads young)", "torso too wide"),
         "clearance": ("chest hangs too low", "legs too long under the chest (reads like a foal)"),
         "clear_chest": ("chest hangs too low", "chest too high off the ground (leggy)"),
         "clear_belly": ("belly too low", "belly too high off the ground (leggy)")}


def iou(a, b):
    return float((a & b).sum() / max((a | b).sum(), 1))


def run(d, self_test=False):
    res = {"checks": [], "iou": {}}
    for v in VIEWS:
        s = load(d, v, "sheet")
        o = s if self_test else load(d, v, "ours")
        res["iou"][v] = round(iou(s, o) * 100, 1)
        ms, mo = measures(s, v), measures(o, v)
        for k in ms:
            ref, got = ms[k], mo[k]
            gap = (got - ref) / max(abs(ref), 0.02)
            ok = abs(gap) <= TOL
            res["checks"].append({"view": v, "check": k, "sheet": round(ref, 4), "ours": round(got, 4),
                                  "gap": round(gap, 3), "ok": bool(ok),
                                  "problem": None if ok else NAMES[k][0 if gap < 0 else 1]})
    gaps = [min(abs(c["gap"]), 1.0) for c in res["checks"]]
    res["proportion"] = round(100 * (1 - float(np.mean(gaps))), 1)
    res["outline"] = round(float(np.mean(list(res["iou"].values()))), 1)
    res["problems"] = [f'{c["view"]}: {c["problem"]} ({c["ours"]} vs {c["sheet"]})' for c in res["checks"] if not c["ok"]]
    return res


def main():
    d = sys.argv[1]
    r = run(d, "--self" in sys.argv)
    for c in r["checks"]:
        print(f'{c["view"]:11s} {c["check"]:12s} sheet {c["sheet"]:.3f} ours {c["ours"]:.3f} gap {c["gap"]:+.2f} {"ok" if c["ok"] else "PROBLEM: " + c["problem"]}')
    print("OUTLINE IoU", r["iou"], "mean", r["outline"])
    print("PROPORTION EYE", r["proportion"], "problems", len(r["problems"]))
    if "--json" in sys.argv:
        json.dump(r, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)


if __name__ == "__main__":
    main()
