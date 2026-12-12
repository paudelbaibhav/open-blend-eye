"""Run the turnaround eye on the 12 views cut from Baibhav's generated lion sheet (an image model's turnaround).

    python examples/lion_gen/run_lion_gen.py [--photos /mnt/project-files/open-blend-eye/animal/lion_generated] [--out examples/lion_gen]

Needs the views turn_00_*.png .. turn_11_*.png (cut from the sheet by split_sheet.py) and
examples/lion_gen/landmarks.json. Writes:
  cameras.json      where every camera stood, the lens, the 3D landmarks, flagged views
  hull.obj          the carved shape
  contact_sheet.png every view: photo, carved outline (cyan), marked points (green), solved points (red)
  cameras_top.png   the cameras seen from above, round the carved shape
  hull_views.png    the carved shape in gray from new angles, top included
  run.txt           the log and the per-view scores
"""

import glob
import json
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import bpy  # noqa: E402
import numpy as np  # noqa: E402

from openblendeye import photo_ref, turnaround  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))

# A rough turn for each view, read by eye, not from the sheet's labels: the labels say 30 degrees
# apart, but the 120 and 150 views are nearly side views, the 210 and 240 views show the lion from
# behind its right side (between the 90 and 180 views), and the 300 and 330 views are nearly alike.
# The solve only starts from these and tries both directions round.
INIT_AZ = [0, 30, 55, 90, 100, 110, 180, 150, 135, 270, 300, 315]
BACKDROP = (254, 254, 254)


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def hull_views(hull, sol, path, size=(420, 420)):
    """The carved shape from new angles: front, side, back, the other side, from above, and below."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    ob = turnaround.hull_mesh(hull, smooth=True)
    c = np.array(ob.matrix_world.translation)
    vs = np.array([v.co[:] for v in ob.data.vertices])
    mid = (vs.min(0) + vs.max(0)) / 2
    span = float(np.linalg.norm(vs.max(0) - vs.min(0)))
    # the solve's front: the direction view 0's camera stood in, seen from the subject's middle
    st = sol.stations()
    C0 = turnaround.camera_pose(sol.cams[0], sol.pan)[0] - sol.centre()
    front = math.degrees(math.atan2(C0[0], -C0[1]))
    panels, labels = [], []
    tmp = os.path.join(os.path.dirname(path), "_hv.png")
    for lab, daz, el in [("front", 0, 12), ("its right", -90, 12), ("back", 180, 12), ("its left", 90, 12),
                         ("from above", 0, 85), ("from below", 0, -60)]:
        p = photo_ref.CamParams(target=tuple(mid + c), azimuth=front + daz, elevation=el,
                                distance=span * 1.25, roll=0.0, lens=50.0)
        cam = photo_ref.make_camera(scene, p, name="View")
        bpy.context.view_layer.update()
        panels.append(photo_ref.render_gray(scene, cam, size, tmp))
        labels.append(lab)
    os.remove(tmp)
    photo_ref.side_by_side(panels, labels, path)
    return st


def main():
    photos = arg("--photos", "/mnt/project-files/open-blend-eye/animal/lion_generated")
    out = arg("--out", HERE)
    os.makedirs(out, exist_ok=True)
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    names = [os.path.basename(p)[:7] for p in paths]
    lines = []

    def log(s):
        print(s)
        lines.append(s)

    t = time.perf_counter()
    # The sheet's backdrop is plain white; a soft shadow under the paws is lighter than the lion.
    views = turnaround.load_views(paths, os.path.join(HERE, "landmarks.json"), names=names,
                                  key=lambda rgb: turnaround.cut_out(rgb, thresh=22.0, backdrop=BACKDROP))
    log(f"{len(views)} views, {sum(len(v.points) for v in views)} marked points")
    # Each view is framed on its lion (pan=True). Only paws, a nose and eyes are marked, nearly all
    # on the ground's plane, so looking from above and from below explain them almost equally: every
    # camera's height is held near 8 degrees itself (el_abs_sigma), not only near the others', and
    # height and tilt may change only a little from view to view. Too few points to read the lens,
    # so it is held at 50 mm, the look of a studio photo (35 mm gives the same answer; 85 and 135 mm
    # fall into a wrong one). The drawn lions disagree a little from view to view, so a cube may
    # fall outside one view's outline and still be kept (misses=1). The model's guide shape is
    # carved again from these cameras in models/fit_lion_gen.py, with the front view added.
    sol, hull, scores, tot = turnaround.run(views, INIT_AZ, res=128, misses=1, init_el=8.0, lens=50.0,
                                            fit_lens=False, pan=True, roll_sigma=0.5, el_sigma=0.5, el_abs_sigma=1.0, flag_px=8.0,
                                            log=log)
    log(f"solve and carve {time.perf_counter() - t:.1f} s")
    st = sol.stations()
    log("\nview     turn  height  tilt  dist   miss px  points  overlap  lone cut  note")
    for i, n in enumerate(sol.names):
        e = sol.errors.get(n, {})
        sc = scores.get(n, {})
        ov = f"{sc['overlap']:.0%}" if sc else "-"
        lc = sc.get("lone_cut")
        lc = f"{lc:.1%}" if lc is not None else "-"
        note = sol.flagged.get(n, "") or sol.notes.get(n, "")
        log(f"{n}  {st[i, 0]:5.0f}  {st[i, 1]:6.1f}  {st[i, 3]:4.1f}  {st[i, 2]:4.2f}  {e.get('rms', 0):7.1f}  "
            f"{e.get('n', 0):6d}  {ov:>7}  {lc:>8}  {note}")
    log(f"\nlens {sol.lens:.1f} mm; outline overlap over the views used: mean {tot['mean_overlap']:.1%}, "
        f"worst {tot['min_overlap']:.1%}")

    with open(os.path.join(out, "cameras.json"), "w") as fh:
        json.dump({**sol.to_json(), "scores": scores, "totals": tot}, fh, indent=1, default=float)
    turnaround.save_obj(hull, os.path.join(out, "hull.obj"))
    turnaround.contact_sheet(views, sol, hull, os.path.join(out, "contact_sheet.png"), cols=4, width=360,
                             scores=scores)
    turnaround.top_down(sol, os.path.join(out, "cameras_top.png"), hull=hull)
    hull_views(hull, sol, os.path.join(out, "hull_views.png"))
    with open(os.path.join(out, "run.txt"), "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
