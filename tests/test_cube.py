"""Check the eye on a cube of known size and position.

Renders the four views of the test cube, then compares what the eye measured from the
pixels with the true numbers. Passes when every edge is within one pixel and the grid
cells read from the image match the cells worked out from the scene data.

    python tests/test_cube.py [--out examples/cube]
"""

import os
import sys
import time

T0 = time.perf_counter()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openblendeye import layout  # noqa: E402
from openblendeye.scenes import TEST_CUBE  # noqa: E402


def main():
    out = "examples/cube"
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    args = layout.parse_args(["test", "--test-cube", "--out", out])
    out_dir, lay = layout.run(args)

    size, c = TEST_CUBE["size"], TEST_CUBE["center"]
    true = {ax: (c[i] - size / 2, c[i] + size / 2) for i, ax in enumerate("XYZ")}
    obj = lay["objects"][TEST_CUBE["name"]]
    rows, ok = [], True

    for view in ("front", "side", "top"):
        seen = lay["seen"][view]
        tol = lay["views"][view]["units_per_pixel"]
        for ax in "XYZ":
            if ax not in seen:
                continue
            lo, hi = seen[ax]
            t_lo, t_hi = true[ax]
            checks = [("size", hi - lo, t_hi - t_lo), ("centre", (lo + hi) / 2, (t_lo + t_hi) / 2),
                      ("min", lo, t_lo), ("max", hi, t_hi)]
            for what, m, t in checks:
                good = abs(m - t) <= tol + 1e-9
                ok &= good
                rows.append((view, f"{ax} {what}", f"{t:.3f} m", f"{m:.3f} m", f"{(m - t) * 1000:+.1f} mm",
                             "ok" if good else "FAIL"))
        good = seen["cells"] == obj["cells"][view]
        ok &= good
        rows.append((view, "grid cells", obj["cells"][view], seen["cells"], "", "ok" if good else "FAIL"))

    # Shot camera: silhouette box from pixels vs the cube's corners projected through the camera.
    seen = lay["seen"]["camera"]
    x0, y0, x1, y1 = seen["pixels"]
    px = obj["camera_px"]
    for what, m, t in (("left px", x0, px[0]), ("top px", y0, px[1]),
                       ("right px", x1 + 1, px[2]), ("bottom px", y1 + 1, px[3])):
        good = abs(m - t) <= 1.0
        ok &= good
        rows.append(("camera", what, f"{t:.1f}", f"{m:.1f}", f"{m - t:+.1f} px", "ok" if good else "FAIL"))
    good = seen["cells"] == obj["cells"]["camera"]
    ok &= good
    rows.append(("camera", "grid cells", obj["cells"]["camera"], seen["cells"], "", "ok" if good else "FAIL"))

    head = ("view", "check", "true", "measured", "error", "")
    widths = [max(len(str(r[i])) for r in rows + [head]) for i in range(6)]
    lines = [f"Test cube: size {size} m, centre ({', '.join(str(v) for v in c)})", ""]
    for r in [head] + rows:
        lines.append("  ".join(str(v).ljust(w) for v, w in zip(r, widths)).rstrip())
    times = {k: v["render_seconds"] for k, v in lay["views"].items()}
    lines += ["", "Render times (s): " + ", ".join(f"{k} {v:.2f}" for k, v in times.items()),
              f"Four views incl. scene setup and grids: {lay['total_seconds']:.2f} s",
              f"Whole run incl. loading Blender: {time.perf_counter() - T0:.2f} s",
              f"Blender {lay['blender']}, Workbench, CPU only", "",
              "RESULT: " + ("PASS" if ok else "FAIL")]
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(out_dir, "test_result.txt"), "w") as fh:
        fh.write(text + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
