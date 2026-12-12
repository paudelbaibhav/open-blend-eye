"""Split Baibhav's 12-view lion sheet into one image per view, each lion alone on white.

    python examples/lion_gen/split_sheet.py lion_turnaround_sheet.png OUT_DIR

The sheet is 3 rows of 4 lions with a degree label under each. Each lion is found as one of the
four largest pieces of non-white in its row (grown by 2 px so loose hair stays joined), copied
onto a white 760 x 480 frame centred on it, and saved as turn_NN_DDDdeg.png with the sheet's own
label. The frame is roomy on purpose: the eye cannot carve outside a frame, so a tight one leaves
the carved shape loose beyond its edges.
"""
import os
import sys
from collections import deque

import numpy as np
from PIL import Image, ImageFilter

ROWS = [(0, 312), (345, 640), (690, 985)]     # the lions' rows (the labels between them left out)
WIN = (760, 480)


def main(src, out):
    im = np.asarray(Image.open(src).convert("RGB")).astype(np.int16)
    H, W, _ = im.shape
    fg = im.min(2) < 240
    grow = np.asarray(Image.fromarray((fg * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
    lab = np.zeros((H, W), np.int32)
    n = 0
    for y0, y1 in ROWS:
        for y in range(y0, y1):
            for x in range(W):
                if grow[y, x] and not lab[y, x]:
                    n += 1
                    q = deque([(y, x)])
                    lab[y, x] = n
                    while q:
                        cy, cx = q.popleft()
                        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                            yy, xx = cy + dy, cx + dx
                            if y0 <= yy < y1 and 0 <= xx < W and grow[yy, xx] and not lab[yy, xx]:
                                lab[yy, xx] = n
                                q.append((yy, xx))
    sizes = np.bincount(lab.ravel())
    os.makedirs(out, exist_ok=True)
    for r, (y0, y1) in enumerate(ROWS):
        big = [k for k in range(1, n + 1) if sizes[k] > 3000 and y0 <= np.nonzero(lab == k)[0].mean() < y1]
        big.sort(key=lambda k: np.nonzero(lab == k)[1].mean())
        assert len(big) == 4, (r, len(big))
        for c, k in enumerate(big):
            ys, xs = np.nonzero(lab == k)
            cx, cy = (xs.min() + xs.max()) // 2, (ys.min() + ys.max()) // 2
            x0, yw = cx - WIN[0] // 2, cy - WIN[1] // 2
            assert xs.min() >= x0 and xs.max() < x0 + WIN[0] and ys.min() >= yw and ys.max() < yw + WIN[1]
            canvas = np.full((WIN[1], WIN[0], 3), 254, np.uint8)
            canvas[ys - yw, xs - x0] = im[ys, xs]
            d = (r * 4 + c) * 30
            Image.fromarray(canvas).save(os.path.join(out, f"turn_{d // 30:02d}_{d:03d}deg.png"))
            print(f"{d:3d} deg: lion {xs.max() - xs.min() + 1} x {ys.max() - ys.min() + 1} px")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
