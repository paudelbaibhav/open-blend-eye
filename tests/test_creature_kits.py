"""Check the step 44 creature kits on small drawn shapes with known answers (no Blender needed).

  - sheet_trace: a blue bar 40 px tall on a grey backdrop, with a pale belly band 8 px tall under it
    and a white lightning stripe 2 px wide across the blue. Stations along the bar's centre must
    measure the back at ~20 px (the stripe must not stop the ray) and the belly at ~28 px (bar plus
    belly band).
  - fur.lock: a lock 1 m long must end about 1 m from its root along its direction.
  - head_kit.HeadFrame: F(0,0,0) is the back point, F(1,0,0) the nose, and the frame's up is square
    to the head's length.

    python tests/test_creature_kits.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openblendeye import fur as FU          # noqa: E402
from openblendeye import head_kit as HK     # noqa: E402
from openblendeye import sheet_trace as ST  # noqa: E402


def drawn_bar():
    im = np.zeros((200, 300, 3), float)
    im[:] = (203, 202, 202)
    im[80:120, 20:280] = (60, 90, 150)          # blue body, rows 80..119
    im[120:128, 20:280] = (225, 225, 228)       # pale belly band
    im[95:97, 20:280] = (235, 242, 255)         # lightning stripe across the blue
    return im


def main():
    cfg = {"backdrop": [203, 202, 202], "bg_tol": 10,
           "body": {"L_max": 66, "C_min": 12, "hue": [230, 300]}, "dark_L": 25}
    cls = ST.classes(drawn_bar(), cfg)
    st = ST.stations(cls, [[60, 100], [150, 100], [240, 100]], n=7, max_len=60)
    rb = np.median([s["r_back"] for s in st])
    rv = np.median([s["r_belly"] for s in st])
    print("trace back %.1f belly %.1f" % (rb, rv))
    assert abs(rb - 20) <= 2, rb
    assert abs(rv - 28) <= 2, rv

    V = FU.lock(np.zeros(3), np.array((0, 0, 1.0)), 1.0, 0.05, bend=0.0, wave=0.0)[0]
    reach = np.max(V[:, 2])
    print("lock reach %.2f" % reach)
    assert 0.85 <= reach <= 1.1, reach

    F = HK.HeadFrame(np.array((0, 0, 1.0)), np.array((0, -1.0, 1.0)))
    assert np.allclose(F(0, 0, 0), (0, 0, 1.0), atol=1e-6)
    assert np.allclose(F(1, 0, 0), (0, -1.0, 1.0), atol=1e-6)
    assert abs(np.dot(F.up, F.fwd)) < 1e-6 and F.up[2] > 0.9, (F.up, F.fwd)
    print("OK")


if __name__ == "__main__":
    main()
