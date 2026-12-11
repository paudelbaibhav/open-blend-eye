"""Check that the eye notices a box move, and by how much.

The box starts at a known place on frame 1 and is keyframed to a known new place and a
30 degree turn about Z on frame 24. The eye renders both frames with the same cameras and
grid, the compare step measures the move from the pixels, and this test checks it against
the true move. Every axis must be within one pixel, the turn within one degree.

    python tests/test_moving_box.py [--out examples/moving_box]
"""

import math
import os
import sys
import time

T0 = time.perf_counter()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openblendeye import compare, layout  # noqa: E402
from openblendeye.scenes import MOVING_BOX  # noqa: E402


def main():
    out = "examples/moving_box"
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    f0, f1 = MOVING_BOX["start"]["frame"], MOVING_BOX["end"]["frame"]
    args = layout.parse_args(["test", "--moving-box", "--frame", str(f0), str(f1), "--out", out])
    t = time.perf_counter()
    (dir_a, lay_a), (dir_b, lay_b) = layout.run(args)
    t_layout = time.perf_counter() - t
    t = time.perf_counter()
    diff_dir = os.path.join(out, "diff", f"{f0:04d}_{f1:04d}")
    res = compare.compare(dir_a, dir_b, diff_dir)
    t_compare = time.perf_counter() - t

    true_move = [b - a for a, b in zip(MOVING_BOX["start"]["center"], MOVING_BOX["end"]["center"])]
    true_turn = {"X": 0.0, "Y": 0.0, "Z": MOVING_BOX["end"]["turn_z_deg"] - MOVING_BOX["start"]["turn_z_deg"]}
    rows, ok = [], True

    def check(view, what, true, measured, err, good):
        nonlocal ok
        ok &= good
        rows.append((view, what, true, measured, err, "ok" if good else "FAIL"))

    for view in ("front", "side", "top"):
        e = res["views"][view]
        tol = e["accuracy_units"]
        for ax, m in e["move"].items():
            tv = true_move["XYZ".index(ax)]
            check(view, f"move {ax}", f"{tv:+.3f} m", f"{m:+.3f} m", f"{(m - tv) * 1000:+.1f} mm",
                  abs(m - tv) <= tol + 1e-9)
    for ax in "XYZ":
        m = res["seen_turn_deg"][ax]
        check("all", f"turn about {ax}", f"{true_turn[ax]:+.1f} deg", f"{m:+.1f} deg",
              f"{m - true_turn[ax]:+.2f} deg", abs(m - true_turn[ax]) <= 1.0)
    avg = res["seen_move_average"]
    dist_seen = math.sqrt(sum(v * v for v in avg.values()))
    dist_true = math.sqrt(sum(v * v for v in true_move))
    check("all", "distance", f"{dist_true:.3f} m", f"{dist_seen:.3f} m", f"{(dist_seen - dist_true) * 1000:+.1f} mm",
          abs(dist_seen - dist_true) <= 0.013)

    # Shot camera: the silhouette box from pixels against the box corners projected through the camera.
    name = MOVING_BOX["name"]
    for lay in (lay_a, lay_b):
        x0, y0, x1, y1 = lay["seen"]["camera"]["pixels"]
        px = lay["objects"][name]["camera_px"]
        for what, m, tv in (("left", x0, px[0]), ("top", y0, px[1]), ("right", x1 + 1, px[2]),
                            ("bottom", y1 + 1, px[3])):
            check(f"camera f{lay['frame']}", f"{what} px", f"{tv:.1f}", f"{m:.1f}", f"{m - tv:+.1f} px",
                  abs(m - tv) <= 1.0)

    # Scene data agrees with the scene we built (sanity check of the test itself).
    d = res["data_move"][name]
    check("data", "move", " ".join(f"{v:+.3f}" for v in true_move), " ".join(f"{v:+.3f}" for v in d["move"]), "",
          all(abs(a - b) < 1e-5 for a, b in zip(d["move"], true_move)))

    head = ("view", "check", "true", "measured", "error", "")
    widths = [max(len(str(r[i])) for r in rows + [head]) for i in range(6)]
    s, e = MOVING_BOX["start"], MOVING_BOX["end"]
    lines = [f"Moving box: {MOVING_BOX['size']} m cube, frame {f0} at {s['center']} turned {s['turn_z_deg']} deg, "
             f"frame {f1} at {e['center']} turned {e['turn_z_deg']} deg about Z", ""]
    for r in [head] + rows:
        lines.append("  ".join(str(v).ljust(w) for v, w in zip(r, widths)).rstrip())
    lines += ["", f"Both frames, four views each: {t_layout:.2f} s; compare step: {t_compare:.2f} s",
              f"Whole run incl. loading Blender: {time.perf_counter() - T0:.2f} s",
              f"Blender {lay_a['blender']}, Workbench, CPU only", "", "RESULT: " + ("PASS" if ok else "FAIL")]
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(diff_dir, "test_result.txt"), "w") as fh:
        fh.write(text + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
