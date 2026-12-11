"""Run the eye on the chair and list what is wrong.

    python models/check_chair.py --out examples/chair/loop_1

Writes the gridded layout views, the collision report with marked images, and
checks.txt / checks.json with every finding. Exit code 0 when nothing is flagged.
"""

import json
import os
import sys
import time

T0 = time.perf_counter()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "models"))

import bpy  # noqa: E402,F401
import chair  # noqa: E402
from openblendeye import checks, collide, layout  # noqa: E402


def main():
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "out/chair_check"
    scene = chair.build()
    T = chair.TARGET
    tol = T["tolerance"]

    # A shot camera for the layout's camera view.
    cam_data = bpy.data.cameras.new("ShotCamera")
    cam_data.lens = 40
    cam = bpy.data.objects.new("ShotCamera", cam_data)
    from mathutils import Vector
    cam.location = (1.35, -1.55, 1.15)
    cam.rotation_euler = (Vector((0, 0, 0.42)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = 1280, 960

    args = layout.parse_args(["x", "--out", out, "--frame", "1", "--cells", "10"])
    (view_dir, lay), = layout.run(args)
    col = collide.run(scene, [1], out, tol=0.0005, image_frame=1, source="models/chair.py")
    frame = col["frames"][1]

    problems, notes = [], []
    # 1. Nothing pokes through anything.
    for p in frame["pairs"]:
        if p["status"] == "poke-through":
            problems.append(f"POKE-THROUGH {p['objects'][0]} / {p['objects'][1]}: {p['depth'] * 1000:.1f} mm deep "
                            f"at {tuple(p['deepest_point'])}")
    # 2. Every part is joined to the rest (one connected piece, no floating parts).
    con = checks.connections(frame)
    if con["loose"]:
        problems.append("FLOATING parts touching nothing: " + ", ".join(con["loose"]))
    if len(con["groups"]) > 1:
        problems.append(f"NOT ONE PIECE: {len(con['groups'])} separate groups: "
                        + " | ".join(", ".join(g) for g in con["groups"]))
    else:
        notes.append(f"all {len(con['groups'][0])} parts join into one piece")
    # Gaps that are close but not touching (a joint that nearly meets).
    for p in frame["pairs"]:
        g = p.get("gap", p.get("gap_at_least", 1))
        if p["status"] == "apart" and g < 0.01:
            problems.append(f"NEAR MISS {p['objects'][0]} / {p['objects'][1]}: {g * 1000:.1f} mm gap")
    # 3. All four legs on the floor, nothing under it.
    legs = [n for n in (ob.name for ob in checks.parts(scene)) if n.startswith("Leg_")]
    fc = checks.floor_contact(scene, legs, tol=0.0005)
    for n, z in fc["feet"].items():
        if abs(z) > 0.0005:
            problems.append(f"LEG OFF FLOOR {n}: bottom at {z * 1000:+.1f} mm")
    for n, z in fc["below_floor"]:
        problems.append(f"BELOW FLOOR {n}: {z * 1000:+.1f} mm")
    if fc["ok"]:
        notes.append("all 4 legs stand on the floor (within 0.5 mm)")
    # 4. Left and right mirror each other.
    mx = checks.mirror_x(scene)
    for n, best, err in mx["unmatched"]:
        problems.append(f"NOT SYMMETRIC {n}: closest mirror match {best} is {err * 1000:.1f} mm off")
    if mx["ok"]:
        notes.append("left and right sides mirror each other (within 1 mm)")
    # 5. Sizes against the target, measured from the eye's images (overall) and the seat part.
    seen = lay["seen"]
    width = seen["front"]["X"][1] - seen["front"]["X"][0]
    height = seen["front"]["Z"][1] - seen["front"]["Z"][0]
    depth = seen["side"]["Y"][1] - seen["side"]["Y"][0]
    seat = lay["objects"]["Seat"]
    measured = {"overall width (from front view)": (width, T["seat_width"]),
                "overall depth (from side view)": (depth, T["seat_depth"]),
                "overall height (from front view)": (height, T["overall_height"]),
                "seat height (seat top)": (seat["max"][2], T["seat_height"]),
                "seat width": (seat["size"][0], T["seat_width"]),
                "seat depth": (seat["size"][1], T["seat_depth"])}
    upp = max(lay["views"][v]["units_per_pixel"] for v in ("front", "side"))
    for name, (m, t) in measured.items():
        allow = tol + (upp if "view" in name else 0)
        line = f"{name}: {m * 100:.1f} cm (target {t * 100:.1f} cm)"
        if abs(m - t) > allow:
            problems.append("SIZE OFF " + line)
        else:
            notes.append(line)

    total = time.perf_counter() - T0
    lines = [f"Chair check: {len(problems)} problem(s)", ""]
    lines += [f"- {p}" for p in problems] or ["- none"]
    lines += ["", "Passed:"] + [f"- {n}" for n in notes]
    lines += ["", f"{len(frame['pairs'])} part pairs checked ({frame['box_skipped']} skipped by box check), "
                  f"eye run {total:.1f} s incl. loading Blender"]
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(out, "checks.txt"), "w") as fh:
        fh.write(text + "\n")
    with open(os.path.join(out, "checks.json"), "w") as fh:
        json.dump({"problems": problems, "passed": notes, "connections": con, "floor": fc, "mirror": mx}, fh, indent=1)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
