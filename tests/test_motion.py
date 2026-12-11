"""Check the motion eye against a rig with known motion.

Three bones keyed on every frame from formulas (24 fps, frames 1-60):
- Foot: planted, swing, planted with a 1 cm a frame slide on frames 30-34 (5 cm), swing, planted;
- Hand: a smooth wave with an 8 cm pop on frame 45;
- Head: a gentle bob, the clean control.
The eye must give the right speed on every frame, flag the slide frames and the pop frame
with the right amounts, and flag nothing else.

    python tests/test_motion.py [--out examples/motion]
"""

import math
import os
import sys
import time

T0 = time.perf_counter()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openblendeye import motion  # noqa: E402
from openblendeye.scenes import MOTION, build_motion_scene, motion_offsets  # noqa: E402


def main():
    out = "examples/motion"
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    scene = build_motion_scene()
    f0, f1 = MOTION["frames"]
    frames = list(range(f0, f1 + 1))
    res = motion.run(scene, frames, out, plant_height=MOTION["plant_height"], source="generated motion test")
    fps = MOTION["fps"]
    rows, ok = [], True

    def check(bone, what, true, measured, good):
        nonlocal ok
        ok &= good
        rows.append((bone, what, true, measured, "ok" if good else "FAIL"))

    # Speed on every frame, against the speed worked out from the known positions.
    for bone, (head, tail) in MOTION["rest"].items():
        got = res["bones"][f"Rig:{bone}"]["points"]["tail"]["speed_m_per_s"]
        worst = 0.0
        for i, f in enumerate(frames[1:], start=1):
            a, b = motion_offsets(f - 1)[bone], motion_offsets(f)[bone]
            true = math.dist(a, b) * fps
            worst = max(worst, abs(got[i] - true))
        check(bone, f"speed, {len(frames) - 1} frames", "known", f"worst error {worst * 1000:.3f} mm/s",
              worst < 0.001)

    s = res["summary"]
    # The slide.
    sl = MOTION["slide"]
    want_frames = list(range(sl["frames"][0], sl["frames"][1] + 1))
    got = s["Rig:Foot"]["slides"]
    got_frames = [x["frame"] for x in got]
    check("Foot", "slide frames", motion.fmt_ranges(want_frames), motion.fmt_ranges(got_frames) or "none",
          got_frames == want_frames)
    worst = max((abs(x["moved_m"] - sl["per_frame"]) for x in got), default=1)
    check("Foot", "slide per frame", f"{sl['per_frame'] * 100:.1f} cm",
          ", ".join(f"{x['moved_m'] * 100:.1f}" for x in got) + " cm", worst <= 0.0005)
    total = sum(x["moved_m"] for x in got)
    want_total = sl["per_frame"] * len(want_frames)
    check("Foot", "slide total", f"{want_total * 100:.1f} cm", f"{total * 100:.1f} cm", abs(total - want_total) <= 0.001)

    # The pop.
    pop = MOTION["pop"]
    got = s["Rig:Hand"]["pops"]
    want_amount = math.sqrt(sum(v * v for v in pop["offset"]))
    check("Hand", "pop frame", str(pop["frame"]), ", ".join(str(x["frame"]) for x in got) or "none",
          [x["frame"] for x in got] == [pop["frame"]])
    amount = got[0]["off_path_m"] if got else 0
    check("Hand", "pop size", f"{want_amount * 100:.1f} cm", f"{amount * 100:.1f} cm", abs(amount - want_amount) <= 0.005)

    # Nothing else flagged.
    extra = []
    for key, v in s.items():
        for p in v["pops"]:
            if not (key == "Rig:Hand" and p["frame"] == pop["frame"]):
                extra.append(f"{key} pop f{p['frame']}")
        for p in v["slides"]:
            if not (key == "Rig:Foot" and p["frame"] in want_frames):
                extra.append(f"{key} slide f{p['frame']}")
    check("all", "false alarms (clean stretches, Head)", "none", ", ".join(extra) or "none", not extra)
    check("Foot", "planted frames found", "1-12, 25-40, 53-60", s["Rig:Foot"]["planted"],
          s["Rig:Foot"]["planted"] == "1-12, 25-40, 53-60")

    head = ("bone", "check", "true", "measured", "")
    widths = [max(len(str(r[i])) for r in rows + [head]) for i in range(5)]
    lines = ["Motion test: Foot slides 1 cm a frame on frames 30-34 while planted, Hand pops 8 cm on frame 45, "
             "Head is clean", ""]
    for r in [head] + rows:
        lines.append("  ".join(str(v).ljust(w) for v, w in zip(r, widths)).rstrip())
    sec = res["seconds"]
    lines += ["", f"Motion eye: {sec['total']:.2f} s for {len(frames)} frames (record {sec['record']:.2f} s, "
                  f"analysis {sec['analyse'] * 1000:.0f} ms, graph {sec['graph']:.2f} s)",
              f"Whole run incl. loading Blender and building the rig: {time.perf_counter() - T0:.2f} s",
              f"Blender {res['blender']}, CPU only", "", "RESULT: " + ("PASS" if ok else "FAIL")]
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(out, "motion", "test_result.txt"), "w") as fh:
        fh.write(text + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
