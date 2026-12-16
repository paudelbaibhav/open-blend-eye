"""Outline difference eye (build log step 37): where our outline and the sheet's disagree, drawn.

The outline eye gives one overlap number per view; a number does not say WHERE. This eye paints the
two aligned cut-outs over each other: gray where both agree, blue where the sheet has body and we
don't (we are missing mass there), red where we have body and the sheet doesn't (we have too much),
and lists the biggest disagreeing regions by where they sit (top, bottom, front, back, middle of the
subject's box), so a fix can be aimed.

    python -m openblendeye.outline_diff PAIRS_DIR OUT.png
"""
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

VIEWS = ["body_front", "body_34", "body_side", "body_back"]


def where(cy, cx, box):
    y0, y1, x0, x1 = box
    v = "top" if cy < y0 + (y1 - y0) / 3 else ("bottom" if cy > y0 + 2 * (y1 - y0) / 3 else "middle")
    h = "left" if cx < x0 + (x1 - x0) / 3 else ("right" if cx > x0 + 2 * (x1 - x0) / 3 else "centre")
    return f"{v}-{h}"


def diff(d, view, top=4):
    s = np.array(Image.open(f"{d}/{view}_sheet_mask.png").convert("L")) > 127
    o = np.array(Image.open(f"{d}/{view}_ours_mask.png").convert("L")) > 127
    img = np.full(s.shape + (3,), 235, np.uint8)
    img[s & o] = (150, 150, 150)
    img[s & ~o] = (40, 90, 230)
    img[~s & o] = (230, 50, 40)
    ys, xs = np.nonzero(s | o)
    box = (ys.min(), ys.max(), xs.min(), xs.max())
    notes = []
    for kind, m in (("missing", s & ~o), ("extra", ~s & o)):
        m = ndimage.binary_opening(m, iterations=2)
        lab, n = ndimage.label(m)
        if n == 0:
            continue
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        for i in np.argsort(sizes)[::-1][:top]:
            if sizes[i] < 0.004 * s.sum():
                break
            cy, cx = ndimage.center_of_mass(m, lab, i + 1)
            notes.append((kind, round(100 * sizes[i] / s.sum(), 1), where(cy, cx, box)))
    iou = (s & o).sum() / max((s | o).sum(), 1)
    return img, notes, iou


def main():
    d, out = sys.argv[1], sys.argv[2]
    tiles = []
    for v in VIEWS:
        img, notes, iou = diff(d, v)
        im = Image.fromarray(img)
        dr = ImageDraw.Draw(im)
        dr.text((6, 6), f"{v} IoU {100 * iou:.1f}", fill=(0, 0, 0))
        for j, (k, a, w) in enumerate(notes):
            dr.text((6, 20 + 12 * j), f"{k} {a}% {w}", fill=(0, 0, 0))
        tiles.append(im)
        print(v, f"IoU {100 * iou:.1f}", notes)
    W = sum(t.width for t in tiles)
    c = Image.new("RGB", (W, max(t.height for t in tiles)), (255, 255, 255))
    x = 0
    for t in tiles:
        c.paste(t, (x, 0))
        x += t.width
    c.save(out)


if __name__ == "__main__":
    main()
