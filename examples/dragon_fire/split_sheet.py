"""Split Baibhav's 8-view fire dragon sheet into one image per view, each figure alone on the backdrop.

    python examples/dragon_fire/split_sheet.py fire_dragon_turnaround_sheet.png OUT_DIR

The sheet is one row of 8 views of one four-legged winged dragon on a plain gray backdrop, feet on one ground
line. Each figure is cut out against the fitted backdrop (the 360 eye's own cut_out), copied onto a
backdrop-coloured frame of the sheet's full height and WIN px wide, centred on the figure, and saved as
turn_00_000deg_front.png ... turn_07_315deg_front_right.png in the sheet's left-to-right order (the
recipe looks for turn_NN_*.png). The height is kept as it is on the sheet, so every view keeps the
same ground line and scale (the sheet is meant to be orthographic).
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from openblendeye import turnaround  # noqa: E402

# how far a pixel must stand out from the backdrop to count as the subject (22 for the fire dragon;
# a pale, furry subject on a light backdrop needs less: the storm dragon uses 8, the backdrop's noise is about 3)
CUT_THRESH = float(os.environ.get("OBE_CUT_THRESH", "22"))

WIN = 600
NAMES = ["front", "front_left", "left", "back_left", "back", "back_right", "right", "front_right"]


def main(src, out):
    rgb = np.asarray(Image.open(src).convert("RGB"))
    H, W, _ = rgb.shape
    bg = turnaround.background_model(rgb)
    fg = turnaround.cut_out(rgb, thresh=CUT_THRESH, pieces=8, min_px=3000, backdrop=None)
    pieces = [m for m in turnaround._pieces(fg) if m.sum() > 3000][:8]
    assert len(pieces) == 8, len(pieces)
    pieces.sort(key=lambda m: np.nonzero(m)[1].mean())
    os.makedirs(out, exist_ok=True)
    flat = np.median(bg.reshape(-1, 3), 0)
    for i, m in enumerate(pieces):
        ys, xs = np.nonzero(m)
        cx = (xs.min() + xs.max()) // 2
        x0 = cx - WIN // 2
        canvas = np.empty((H, WIN, 3), np.uint8)
        canvas[:] = flat.astype(np.uint8)
        # the backdrop as it is on the sheet where the frame overlaps it, the figure itself on top
        lo, hi = max(x0, 0), min(x0 + WIN, W)
        canvas[:, lo - x0:hi - x0] = np.clip(bg[:, lo:hi], 0, 255).astype(np.uint8)
        grow = turnaround.pr.close(m, 3) if hasattr(turnaround, "pr") else m
        yy, xx = np.nonzero(grow)
        ok = (xx >= x0) & (xx < x0 + WIN)
        canvas[yy[ok], xx[ok] - x0] = rgb[yy[ok], xx[ok]]
        Image.fromarray(canvas).save(os.path.join(out, f"turn_{i:02d}_{45 * i:03d}deg_{NAMES[i]}.png"))
        print(f"view {i}: figure x {xs.min()}-{xs.max()} ({xs.max() - xs.min() + 1} px), "
              f"y {ys.min()}-{ys.max()} ({ys.max() - ys.min() + 1} px), frame x0 {x0}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
