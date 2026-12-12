"""Run the turnaround eye on the lion turntable (15 screenshots from all round one statue scan).

    python examples/lion/run_lion.py [--photos /mnt/project-files/open-blend-eye/animal/lion] [--out examples/lion]

Needs the photos turn_00_*.png .. turn_14_*.png and examples/lion/landmarks.json. Writes:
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

# A rough turn for each photo: the viewer was dragged the same distance each time and 15 steps
# came back to the start, so about 24 degrees apart. The solve only starts from these.
INIT_AZ = [24 * i for i in range(15)]
BACKDROP = (25, 28, 35)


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
    photos = arg("--photos", "/mnt/project-files/open-blend-eye/animal/lion")
    out = arg("--out", HERE)
    os.makedirs(out, exist_ok=True)
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    names = [os.path.basename(p)[:7] for p in paths]
    lines = []

    def log(s):
        print(s)
        lines.append(s)

    t = time.perf_counter()
    # The viewer's backdrop is one flat colour; the old bronze is nearly as dark, so the cut-out
    # compares with that colour and a low threshold instead of a fitted backdrop.
    views = turnaround.load_views(paths, os.path.join(HERE, "landmarks.json"), names=names,
                                  key=lambda rgb: turnaround.cut_out(rgb, thresh=8.0, open_px=1, close_px=2,
                                                                     backdrop=BACKDROP))
    log(f"{len(views)} photos, {sum(len(v.points) for v in views)} marked points")
    # The viewer never tilts the camera sideways and keeps one height (tight tilt and height priors),
    # frames by panning (pan=True) and was not zoomed in a way the views can pin down against the
    # lens, so the lens is held at 35 mm, about the viewer's usual 45 degree view on this crop.
    # Its masks are clean, so a cube is cut by any view that sees past it (misses=0). The points are
    # marked by hand, good to about 3 px, so a view is flagged when they miss by over 8 px on average.
    sol, hull, scores, tot = turnaround.run(views, INIT_AZ, res=128, misses=0, init_el=12.0, lens=35.0,
                                            fit_lens=False, pan=True, roll_sigma=0.5, el_sigma=0.5, flag_px=8.0,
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
