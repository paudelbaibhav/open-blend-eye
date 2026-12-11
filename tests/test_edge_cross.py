"""Check the edge check: crossings where no corner is inside the other object.

Two thin bars turned 45 degrees about their length cross in an X, the bottom edge of one
2 cm below the top edge of the other, with no corner or sampled point inside the other bar.
A second X is tilted so the edges clear by 5 mm (4.7 mm at the closest), and two boxes
touch face to face. The X must be a poke-through about 2 cm deep, the near miss apart,
the faces touching, and nothing else flagged.

    python tests/test_edge_cross.py [--out examples/edge_cross]
"""

import os
import sys
import time

T0 = time.perf_counter()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy  # noqa: E402,F401
from openblendeye import collide  # noqa: E402
from openblendeye.scenes import build_edge_cross_scene, edge_cross_truth  # noqa: E402


def main():
    out = "examples/edge_cross"
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    scene = build_edge_cross_scene()
    truth = edge_cross_truth()
    tol = 0.001
    res = collide.run(scene, [1], out, tol=tol, source="generated edge crossing test")
    pairs = {frozenset(p["objects"]): p for p in res["frames"][1]["pairs"]}
    rows, ok = [], True

    def check(pair, what, true, measured, good):
        nonlocal ok
        ok &= good
        rows.append((pair, what, true, measured, "ok" if good else "FAIL"))

    p = pairs[frozenset({"CrossA", "CrossB"})]
    check("CrossA vs CrossB", "status", "poke-through", p["status"], p["status"] == "poke-through")
    d = p.get("depth", 0)
    check("CrossA vs CrossB", "depth", f"{truth['cross_depth'] * 1000:.1f} mm", f"{d * 1000:.1f} mm",
          abs(d - truth["cross_depth"]) <= 0.001)
    check("CrossA vs CrossB", "found by", "edges", p.get("found_by", "-"), "edge" in p.get("found_by", ""))
    v = p.get("overlap_volume", 0)
    check("CrossA vs CrossB", "overlap volume", f"{truth['cross_volume'] * 1e6:.2f} cm3", f"{v * 1e6:.2f} cm3",
          abs(v - truth["cross_volume"]) <= 0.03 * truth["cross_volume"])

    # The old point-only check on its own misses this crossing (the blind spot being fixed).
    scene.frame_set(1)
    dg = bpy.context.evaluated_depsgraph_get()
    a = collide.world_mesh(scene.objects["CrossA"], dg)
    b = collide.world_mesh(scene.objects["CrossB"], dg)
    old = max(collide.depth_and_gap(a, b, tol)[0], collide.depth_and_gap(b, a, tol)[0])
    check("CrossA vs CrossB", "points-only depth (old check)", "misses it (0)", f"{old * 1000:.1f} mm", old <= tol)

    p = pairs[frozenset({"MissA", "MissB"})]
    check("MissA vs MissB", "status", "apart", p["status"], p["status"] == "apart")
    g = p.get("gap", p.get("gap_at_least", 0))
    check("MissA vs MissB", "gap", f"{truth['miss_gap'] * 1000:.2f} mm", f"{g * 1000:.2f} mm",
          abs(g - truth["miss_gap"]) <= 0.0005)
    check("MissA vs MissB", "checked", "faces (boxes overlap)", p["checked"], p["checked"] == "faces")

    p = pairs[frozenset({"TouchFaceA", "TouchFaceB"})]
    check("TouchFaceA vs TouchFaceB", "status", "touching", p["status"], p["status"] == "touching")

    known = {frozenset({"CrossA", "CrossB"}), frozenset({"MissA", "MissB"}), frozenset({"TouchFaceA", "TouchFaceB"})}
    extra = [" vs ".join(p["objects"]) for k, p in pairs.items() if k not in known and p["status"] != "apart"]
    check(f"other {len(pairs) - 3} pairs", "false alarms", "none", ", ".join(extra) or "none", not extra)

    head = ("pair", "check", "true", "measured", "")
    widths = [max(len(str(r[i])) for r in rows + [head]) for i in range(5)]
    lines = ["Edge crossing test: thin bars in an X (edges 2 cm into each other, no corner inside), "
             "a near-miss X (4.7 mm clear), two boxes face to face", ""]
    for r in [head] + rows:
        lines.append("  ".join(str(v).ljust(w) for v, w in zip(r, widths)).rstrip())
    sec = res["seconds"]
    lines += ["", f"Check: {sec['check'] * 1000:.1f} ms for all 15 pairs; marked images: {sec['images']:.2f} s",
              f"Whole run incl. loading Blender: {time.perf_counter() - T0:.2f} s",
              f"Blender {res['blender']}, Workbench, CPU only", "", "RESULT: " + ("PASS" if ok else "FAIL")]
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(out, "collide", "test_result.txt"), "w") as fh:
        fh.write(text + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
