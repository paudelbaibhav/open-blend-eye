"""Run the eye on the bicycle and list what is wrong.

    python models/check_bicycle.py --out examples/bicycle/round_1

Checks: parts poking through each other, joints that should touch but don't, clearances
(tyres to frame and fork, chain to frame, cranks, spokes), wheels round, true and in the
frame plane, both tyres on the floor, symmetry, and the sizes and angles against the target.
Writes the gridded layout views, the collision report with images, and checks.txt / checks.json.
Exit code 0 when nothing is flagged.
"""

import json
import math
import os
import sys
import time

T0 = time.perf_counter()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "models"))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402
import bicycle  # noqa: E402
from openblendeye import checks, collide, layout  # noqa: E402

SPOKES_F = ["Spokes_F_L", "Spokes_F_R"]
SPOKES_R = ["Spokes_R_L_out", "Spokes_R_L_in", "Spokes_R_R_out", "Spokes_R_R_in"]

# Joints that must touch: if one of these is apart, the part is loose or not seated.
JOINTS = ([("Tyre_F", "Rim_F"), ("Tyre_R", "Rim_R")]
          + [(s, "Rim_F") for s in SPOKES_F] + [(s, "Hub_F") for s in SPOKES_F]
          + [(s, "Rim_R") for s in SPOKES_R] + [(s, "Hub_R") for s in SPOKES_R]
          + [("Hub_F", "Fork"), ("Hub_R", "Frame"), ("Cog", "Hub_R"), ("Chain", "Cog"), ("Chain", "Chainring"),
             ("Chainring", "Crank_R"), ("Crank_R", "BB"), ("Crank_L", "BB"), ("BB", "Frame"),
             ("Pedal_R", "Crank_R"), ("Pedal_L", "Crank_L"), ("Headset_Lower", "Frame"), ("Headset_Lower", "Fork"),
             ("Headset_Upper", "Frame"), ("Headset_Upper", "Fork"), ("Stem", "Fork"), ("Stem", "Headset_Upper"),
             ("Handlebar", "Stem"), ("Seatpost", "Frame"), ("Saddle", "Seatpost")])

# Pairs that must keep a gap (mm): tyres need room to turn, the chain must not rub the frame.
CLEARANCES = ([("Tyre_F", "Fork", 4), ("Tyre_R", "Frame", 4), ("Tyre_F", "Frame", 10), ("Rim_R", "Frame", 3),
               ("Chain", "Frame", 2), ("Chainring", "Frame", 2), ("Crank_R", "Frame", 3), ("Crank_L", "Frame", 3),
               ("Pedal_R", "Frame", 3), ("Pedal_L", "Frame", 3), ("Pedal_R", "Tyre_F", 5), ("Chain", "Tyre_R", 3),
               ("Chain", "Crank_R", 1), ("Cog", "Frame", 2)]
              + [(s, "Fork", 2) for s in SPOKES_F] + [(s, "Frame", 2) for s in SPOKES_R]
              + [("Chain", s, 2) for s in SPOKES_R[2:]] + [("Cog", s, 2) for s in SPOKES_R[2:]])

SYMMETRIC = ["Frame", "Fork", "Handlebar", "Stem", "Seatpost", "Saddle", "Rim_F", "Rim_R", "Tyre_F", "Tyre_R",
             "Headset_Lower", "Headset_Upper", "BB"]


def mm(v):
    return v * 1000.0


def main():
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "out/bicycle_check"
    scene = bicycle.build()
    T = bicycle.TARGET
    t_build = time.perf_counter() - T0

    cam_data = bpy.data.cameras.new("ShotCamera")
    cam_data.lens = 35
    cam = bpy.data.objects.new("ShotCamera", cam_data)
    cam.location = (1.9, -2.6, 1.45)
    cam.rotation_euler = (Vector((0.1, 0, 0.48)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = 1280, 900

    args = layout.parse_args(["x", "--out", out, "--frame", "1", "--cells", "12"])
    (view_dir, lay), = layout.run(args)
    col = collide.run(scene, [1], out, tol=0.0005, image_frame=1, source="models/bicycle.py")
    frame = col["frames"][1]
    pairs = {frozenset(p["objects"]): p for p in frame["pairs"]}
    problems, notes = [], []

    # 1. Nothing pokes through anything.
    for p in frame["pairs"]:
        if p["status"] == "poke-through":
            problems.append(f"POKE-THROUGH {p['objects'][0]} / {p['objects'][1]}: {mm(p['depth']):.1f} mm deep "
                            f"at {tuple(round(mm(v)) for v in p['deepest_point'])} mm")
    # 2. Joints touch, and every part is joined to the rest.
    loose_joints = 0
    for a, b in JOINTS:
        p = pairs.get(frozenset((a, b)))
        if p is None or p["status"] == "apart":
            g = p.get("gap", p.get("gap_at_least")) if p else None
            problems.append(f"LOOSE JOINT {a} / {b}: they don't touch" + (f" ({mm(g):.1f} mm gap)" if g else ""))
            loose_joints += 1
    if not loose_joints:
        notes.append(f"all {len(JOINTS)} joints touch (tyres on rims, spokes in hubs and rims, chain on both "
                     f"sprockets, cranks, pedals, headset, stem, bar, seatpost, saddle)")
    con = checks.connections(frame)
    if con["loose"]:
        problems.append("FLOATING parts touching nothing: " + ", ".join(con["loose"]))
    if len(con["groups"]) > 1:
        problems.append(f"NOT ONE PIECE: {len(con['groups'])} groups: " + " | ".join(", ".join(g) for g in con["groups"]))
    else:
        notes.append(f"all {len(con['groups'][0])} parts join into one piece")
    # 3. Clearances.
    dg = bpy.context.evaluated_depsgraph_get()
    meshes = {}

    def wm(n):
        if n not in meshes:
            meshes[n] = collide.world_mesh(scene.objects[n], dg)
        return meshes[n]
    tight = 0
    clear_rows = []
    for a, b, need in CLEARANCES:
        p = pairs.get(frozenset((a, b)))
        if p and p["status"] == "poke-through":
            tight += 1
            continue          # already listed above
        r = collide.check_pair(wm(a), wm(b), need / 1000.0)
        g = r.get("gap", r.get("gap_at_least"))
        if r["status"] == "poke-through":
            g = 0.0
        clear_rows.append((a, b, need, mm(g)))
        if mm(g) < need:
            tight += 1
            problems.append(f"TOO CLOSE {a} / {b}: {mm(g):.1f} mm gap, needs at least {need} mm")
    if not tight:
        notes.append(f"all {len(CLEARANCES)} clearances kept (tyres to frame and fork, chain, cranks, pedals, spokes)")
    # 4. Floor: both tyres stand on it, nothing below it.
    fc = checks.floor_contact(scene, ["Tyre_F", "Tyre_R"], tol=0.0005)
    for n, z in fc["feet"].items():
        if abs(z) > 0.0005:
            problems.append(f"OFF THE FLOOR {n}: lowest point at {mm(z):+.1f} mm")
    for n, z in fc["below_floor"]:
        problems.append(f"BELOW FLOOR {n}: {mm(z):+.1f} mm")
    if fc["ok"]:
        notes.append("both tyres stand on the floor (within 0.5 mm), nothing below it")
    # 5. Wheels round, true, upright and in line with the frame.
    fits = {}
    for n in ("Rim_F", "Rim_R", "Tyre_F", "Tyre_R"):
        f = checks.wheel_fit(scene.objects[n])
        fits[n] = f
        tilt = math.degrees(math.acos(min(1.0, abs(f["normal"][1]))))
        if tilt > 0.1:
            problems.append(f"WHEEL TILTED {n}: {tilt:.2f} deg out of the frame plane")
        if abs(mm(f["centre"][1])) > 0.5:
            problems.append(f"WHEEL OFF CENTRE {n}: {mm(f['centre'][1]):+.1f} mm sideways")
        if mm(f["out_of_round"]) > 0.2:
            problems.append(f"NOT ROUND {n}: radius varies by {mm(f['out_of_round']):.2f} mm")
        if mm(f["wobble"]) > 0.2:
            problems.append(f"NOT TRUE {n}: wobbles {mm(f['wobble']):.2f} mm sideways")
    inline = abs(mm(fits["Tyre_F"]["centre"][1] - fits["Tyre_R"]["centre"][1]))
    if inline > 0.5:
        problems.append(f"WHEELS NOT IN LINE: {inline:.1f} mm apart sideways")
    notes.append("wheels: " + ", ".join(f"{n} round within {mm(f['out_of_round']):.2f} mm, true within "
                                        f"{mm(f['wobble']):.2f} mm" for n, f in fits.items() if n.startswith("Tyre")))
    # 6. Symmetry about the frame's centre plane.
    ms = checks.mirror_self(scene, SYMMETRIC, axis=1, tol=0.0005)
    for n, d in ms["parts"].items():
        if d > 0.0005:
            problems.append(f"NOT SYMMETRIC {n}: mirrored surface is {mm(d):.1f} mm off")
    if ms["ok"]:
        notes.append(f"{len(SYMMETRIC)} centre parts mirror left to right within 0.5 mm")
    # 7. Sizes and angles, measured from the built parts.
    def centre(n):
        lo, hi = checks.world_box(scene.objects[n])
        return (lo + hi) / 2
    bb, hf, hr = centre("BB"), centre("Hub_F"), centre("Hub_R")
    def vmean(n):     # mean of a revolved part's vertices lies on its axis (its box centre need not)
        vs, _ = checks.world_verts(scene.objects[n])
        return sum(vs, Vector()) / len(vs)
    a, b = vmean("Headset_Lower"), vmean("Headset_Upper")
    u = (b - a).normalized()
    rel = hf - a
    rake = (rel - u * rel.dot(u)).length
    ground_x = a.x + (-a.z / u.z) * u.x
    post_vs, _ = checks.world_verts(scene.objects["Seatpost"])
    ztop = max(v.z for v in post_vs)
    tube = [v for v in post_vs if v.z < ztop - 0.035]
    import numpy as np
    arr = np.array([tuple(v) for v in tube])
    c = arr.mean(axis=0)
    axis = np.linalg.svd(arr - c)[2][0]
    if axis[2] < 0:
        axis = -axis
    sa = Vector(tuple(axis))
    svs, stris = checks.world_verts(scene.objects["Saddle"])
    sbvh = BVHTree.FromPolygons(svs, stris, all_triangles=True)
    o, last = bb.copy(), None
    for _ in range(20):
        loc, _n, _i, dist = sbvh.ray_cast(o, sa, 2.0)
        if loc is None:
            break
        last = loc
        o = loc + sa * 1e-6
    lo_p, hi_p = checks.world_box(scene.objects["Pedal_R"])
    pc = (lo_p + hi_p) / 2
    crank = math.hypot(pc.x - bb.x, pc.z - bb.z)
    lo_t, hi_t = checks.world_box(scene.objects["Tyre_F"])
    lo_h, hi_h = checks.world_box(scene.objects["Handlebar"])
    seen = lay["seen"]
    measured = {
        "wheel diameter, front tyre": (mm(hi_t.x - lo_t.x), T["wheel_diameter"]),
        "wheelbase": (mm(hf.x - hr.x), T["wheelbase"]),
        "chainstay": (mm(math.hypot(hr.x - bb.x, hr.z - bb.z)), T["chainstay"]),
        "bottom bracket drop": (mm(hr.z - bb.z), T["bb_drop"]),
        "bottom bracket height": (mm(bb.z), T["bb_height"]),
        "head angle": (math.degrees(math.atan2(u.z, -u.x)), T["head_angle"]),
        "seat angle": (math.degrees(math.atan2(sa.z, -sa.x)), T["seat_angle"]),
        "fork rake": (mm(rake), T["fork_rake"]),
        "trail": (mm(ground_x - hf.x), T["trail"]),
        "saddle height": (mm((last - bb).length) if last else 0.0, T["saddle_height"]),
        "bar width, centre to centre": (mm(hi_h.y - lo_h.y) - 2 * 11.9, T["bar_width"]),
        "crank length": (mm(crank), T["crank_length"]),
        "chainline, chainring": (-mm(centre("Chainring").y), T["chainline"]),
        "chainline, cog": (-mm(centre("Cog").y), T["chainline"]),
        "pedal clearance at the bottom of the stroke": (mm(bb.z) - mm(crank) - mm(pc.z - lo_p.z),
                                                         T["pedal_clearance_min"]),
    }
    for name, (m, t) in measured.items():
        unit = "deg" if "angle" in name else "mm"
        if "clearance" in name:
            ok, want = m >= t, f"at least {t:g}"
        elif isinstance(t, tuple):
            ok, want = t[0] <= m <= t[1], f"{t[0]:g} to {t[1]:g}"
        else:
            tol = T["angle_tol"] if unit == "deg" else T["saddle_tol"] if "saddle" in name else T["len_tol"]
            ok, want = abs(m - t) <= tol, f"{t:g}"
        line = f"{name}: {m:.1f} {unit} (target {want})"
        (notes if ok else problems).append(line if ok else "SIZE OFF " + line)
    notes.append(f"overall from the front view: {mm(seen['front']['X'][1] - seen['front']['X'][0]):.0f} mm long, "
                 f"{mm(seen['front']['Z'][1] - seen['front']['Z'][0]):.0f} mm tall; "
                 f"chain {scene['chain_links']} links ({'even' if scene['chain_links'] % 2 == 0 else 'ODD'})")
    if scene["chain_links"] % 2:
        problems.append(f"CHAIN has an odd number of links ({scene['chain_links']})")

    total = time.perf_counter() - T0
    lines = [f"Bicycle check: {len(problems)} problem(s)", ""]
    lines += [f"- {p}" for p in problems] or ["- none"]
    lines += ["", "Passed:"] + [f"- {n}" for n in notes]
    lines += ["", f"{len(scene.objects) - 1} parts, {len(frame['pairs'])} part pairs checked "
                  f"({frame['box_skipped']} skipped by box check). Build {t_build:.1f} s, eye run "
                  f"{total - t_build:.1f} s."]
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(out, "checks.txt"), "w") as fh:
        fh.write(text + "\n")
    with open(os.path.join(out, "checks.json"), "w") as fh:
        json.dump({"problems": problems, "passed": notes, "clearances_mm": clear_rows, "wheels": fits,
                   "symmetry_m": ms["parts"], "measured": {k: v[0] for k, v in measured.items()}}, fh, indent=1)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
