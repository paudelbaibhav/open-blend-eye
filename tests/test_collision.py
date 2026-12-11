"""Check the contact and collision eye against a known setup.

Three pairs of boxes: ApartA/ApartB 0.5 m apart, TouchA/TouchB face to face, and the
Poker sliding into the Wall (0.2 m gap on frame 1, touching on frame 12, 0.3 m inside on
frame 24). The eye must find the poke-through on the right frames with the right depth,
call the touching pair touching (not a poke-through), and raise no false alarms.

    python tests/test_collision.py [--out examples/collision]
"""

import os
import sys
import time

T0 = time.perf_counter()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openblendeye import collide  # noqa: E402
from openblendeye.scenes import COLLISION, build_collision_scene, poke_truth  # noqa: E402

TOL_MM = 1.0


def main():
    out = "examples/collision"
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    scene = build_collision_scene()
    f0, f1 = COLLISION["frames"]
    frames = list(range(f0, f1 + 1))
    res = collide.run(scene, frames, out, source="generated collision test")

    rows, ok = [], True
    false_alarms = 0

    def check(frame, pair, what, true, measured, good):
        nonlocal ok
        ok &= good
        rows.append((str(frame), pair, what, true, measured, "ok" if good else "FAIL"))

    def gap_of(p):
        return p.get("gap", p.get("gap_at_least"))

    for f in frames:
        for p in res["frames"][f]["pairs"]:
            names = set(p["objects"])
            key = " vs ".join(p["objects"])
            if names == {"ApartA", "ApartB"}:
                if f in (f0, f1):
                    check(f, key, "status, gap", "apart, 0.500 m", f"{p['status']}, {gap_of(p):.3f} m",
                          p["status"] == "apart" and abs(gap_of(p) - COLLISION["apart"]["gap"]) * 1000 <= TOL_MM)
                elif p["status"] != "apart":
                    check(f, key, "status", "apart", p["status"], False)
            elif names == {"TouchA", "TouchB"}:
                if f in (f0, f1):
                    check(f, key, "status, gap", "touching, 0.000 m", f"{p['status']}, {gap_of(p):.3f} m",
                          p["status"] == "touching")
                elif p["status"] != "touching":
                    check(f, key, "status", "touching", p["status"], False)
            elif names == {"Wall", "Poker"}:
                t = poke_truth(f)
                if t > 1e-9:
                    want, m = "apart", gap_of(p)
                    good = p["status"] == "apart" and abs(m - t) * 1000 <= TOL_MM
                    text = (f"apart, gap {t:.3f} m", f"{p['status']}, gap {m:.3f} m")
                elif t > -1e-9:
                    want = "touching"
                    good = p["status"] == "touching"
                    text = ("touching", f"{p['status']}, gap {gap_of(p):.3f} m")
                else:
                    m = p.get("depth", 0.0)
                    good = p["status"] == "poke-through" and abs(m - (-t)) * 1000 <= TOL_MM
                    text = (f"poke-through, {-t:.3f} m deep", f"{p['status']}, {m:.3f} m deep")
                check(f, key, "status", *text, good)
            else:
                if p["status"] != "apart":
                    false_alarms += 1
                    check(f, key, "status", "apart", p["status"], False)

    # The overlap volume and box on the image frame.
    p = next(p for p in res["frames"][f1]["pairs"] if set(p["objects"]) == {"Wall", "Poker"})
    vol = p.get("overlap_volume", 0.0)
    check(f1, "Wall vs Poker", "overlap volume", "0.300 m3", f"{vol:.4f} m3", abs(vol - 0.3) <= 0.003)
    box = p.get("overlap_box") or {"min": [0, 0, 0], "max": [0, 0, 0]}
    want_box = ([0.0, 2.5, 0.5], [0.3, 3.5, 1.5])
    good = all(abs(a - b) <= 0.001 for a, b in zip(box["min"] + box["max"], want_box[0] + want_box[1]))
    check(f1, "Wall vs Poker", "overlap box", f"{tuple(want_box[0])} to {tuple(want_box[1])}",
          f"{tuple(box['min'])} to {tuple(box['max'])}", good)
    others = len(res["frames"][f0]["pairs"]) - 3
    check("all", f"other {others} pairs", "false alarms", "0", str(false_alarms), false_alarms == 0)

    head = ("frame", "pair", "check", "true", "measured", "")
    widths = [max(len(str(r[i])) for r in rows + [head]) for i in range(6)]
    lines = ["Collision test: apart pair 0.5 m, touching pair face to face, Poker into Wall "
             "(0.2 m gap on frame 1, touching on 12, 0.3 m deep on 24)", ""]
    for r in [head] + rows:
        lines.append("  ".join(str(v).ljust(w) for v, w in zip(r, widths)).rstrip())
    sec = res["seconds"]
    lines += ["", f"Check: {sec['check']:.3f} s for {len(frames)} frames ({sec['check_per_frame'] * 1000:.1f} ms per frame); "
              f"marked images: {sec['images']:.2f} s",
              f"Whole run incl. loading Blender: {time.perf_counter() - T0:.2f} s",
              f"Blender {res['blender']}, Workbench, CPU only", "", "RESULT: " + ("PASS" if ok else "FAIL")]
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(out, "collide", "test_result.txt"), "w") as fh:
        fh.write(text + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
