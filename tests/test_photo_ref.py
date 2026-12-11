"""Check the photo reference loop on a photo whose camera we know.

Builds a small lopsided scene (a box, a tilted cylinder and a cone), renders it gray from a
known camera and uses that render as the "photo". Then:

1. the photo is cut out from its plain background (the mask covers the scene, not the sky)
2. starting from a camera that is clearly wrong (turned 14 degrees, raised 10 degrees, 20% too
   far, rolled 8 degrees and shifted), the camera search must get the outline overlap back
   above 95% and the camera close to the true one
3. lifting photo pixels to 3D and projecting them back must land on the same pixels
4. the landmark tools must find the three pieces of a mask and pair points correctly

    python tests/test_photo_ref.py [--out /tmp/obe_test_photo_ref]
"""

import math
import os
import sys
import time

T0 = time.perf_counter()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from dataclasses import replace  # noqa: E402

from openblendeye import photo_ref  # noqa: E402

SIZE = (480, 360)
TRUE = photo_ref.CamParams(target=(0.0, 0.0, 0.25), azimuth=30.0, elevation=18.0, distance=3.0,
                           roll=4.0, lens=50.0, shift_x=0.02, shift_y=-0.01)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_cube_add(size=0.6, location=(-0.35, 0.0, 0.3))
    bpy.context.object.name = "Box"
    bpy.ops.mesh.primitive_cylinder_add(radius=0.12, depth=0.9, location=(0.3, 0.1, 0.45),
                                        rotation=(0.0, math.radians(25), 0.0))
    bpy.context.object.name = "Post"
    bpy.ops.mesh.primitive_cone_add(radius1=0.25, depth=0.4, location=(0.1, -0.45, 0.2))
    bpy.context.object.name = "Cone"
    return scene, ["Box", "Post", "Cone"]


def main():
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "/tmp/obe_test_photo_ref"
    os.makedirs(out, exist_ok=True)
    rows, ok = [], True

    def check(what, good):
        nonlocal ok
        ok &= bool(good)
        rows.append(f"  {'ok  ' if good else 'FAIL'} {what}")

    scene, names = build()
    cam = photo_ref.make_camera(scene, TRUE)
    photo = os.path.join(out, "photo.png")
    photo_ref.render_gray(scene, cam, SIZE, photo, background=(0.2, 0.4, 0.9))  # a sky-blue backdrop
    ref = photo_ref.load_reference(photo, key="border")
    truth = photo_ref.model_masks(scene, cam, {"all": names}, SIZE)["all"]
    cut = photo_ref.score(ref.mask, truth)["overlap"]
    check(f"photo cut-out matches the true outline: {cut:.1%} (needs 97%)", cut >= 0.97)

    start = replace(TRUE, azimuth=TRUE.azimuth + 14, elevation=TRUE.elevation + 10,
                    distance=TRUE.distance * 1.2, roll=TRUE.roll - 8, shift_x=0.08, shift_y=0.05)
    photo_ref.apply_camera(cam, start)
    bpy.context.view_layer.update()
    s0 = photo_ref.score(ref.mask, photo_ref.model_masks(scene, cam, {"all": names}, SIZE)["all"])["overlap"]
    t = time.perf_counter()
    p, _ = photo_ref.fit_camera(scene, cam, start, ref, {"all": names}, rounds=10, scale=0.5)
    t_fit = time.perf_counter() - t
    scores = photo_ref.write_round(scene, cam, ref, {"all": names}, os.path.join(out, "round"), params=p)
    s1 = scores["all"]["overlap"]
    check(f"camera search: overlap {s0:.1%} at the start, {s1:.1%} after (needs 95%)", s1 >= 0.95)
    d_az, d_el = abs(p.azimuth - TRUE.azimuth), abs(p.elevation - TRUE.elevation)
    d_dist = abs(p.distance - TRUE.distance) / TRUE.distance
    check(f"camera found: turn off by {d_az:.1f} deg, height by {d_el:.1f} deg (needs 3), "
          f"distance by {d_dist:.1%} (needs 5%)", d_az <= 3 and d_el <= 3 and d_dist <= 0.05)

    pix = [(60.0, 40.0), (240.0, 180.0), (400.0, 300.0)]
    world = photo_ref.lift(cam, SIZE, pix, 2.5)
    back = photo_ref.project(cam, np.array(world), SIZE)
    err = float(np.abs(back - np.array(pix)).max())
    depth = max(abs(photo_ref.depth_of(cam, w) - 2.5) for w in world)
    check(f"lift then project lands on the same pixels: off by {err:.4f} px, depth by {depth:.5f} m",
          err < 0.01 and depth < 1e-4)

    mask = np.zeros((100, 160), bool)
    mask[10:30, 10:30] = True     # 400 px
    mask[50:80, 60:90] = True     # 900 px
    mask[20:35, 120:140] = True   # 300 px
    mask[90, 5] = True            # a speck, dropped
    b = photo_ref.blobs(mask, min_px=30)
    check(f"blobs: found {len(b)} pieces, biggest first", len(b) == 3 and [x[2] for x in b] == [900, 400, 300])
    mean, pairs = photo_ref.match_points([(130, 27), (19.5, 19.5), (75, 65)], [(x, y) for x, y, _ in b])
    check(f"match points: pairs {sorted(pairs)}, mean {mean:.2f} px",
          sorted(pairs) == [(0, 2), (1, 1), (2, 0)] and mean < 1.0)

    print("Photo reference loop test")
    print("\n".join(rows))
    print(f"camera search {t_fit:.1f} s, whole test {time.perf_counter() - T0:.1f} s")
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
