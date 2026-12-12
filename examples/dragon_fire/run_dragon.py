"""Run the turnaround eye on the 8 views cut from Baibhav's fire dragon sheet (an image model's turnaround).

    python examples/dragon_fire/run_dragon.py [--photos DIR] [--out examples/dragon_fire] [--el 5]

The sheet is drawn orthographic, 8 views 45 degrees apart, so the eye runs as for the stocky man's
sheet (examples/human/run_human.py --ortho --az-sigma 3): a long fixed lens stands in for no
perspective, every turn is held near its 45 degree step and every camera's height near --el.
Needs the views turn_00_*.png .. turn_07_*.png (split_sheet.py) and landmarks.json in --out. Writes
cameras.json, hull.obj, contact_sheet.png, cameras_top.png, hull_views.png and run.txt.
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

# how far a pixel must stand out from the backdrop to count as the subject (22 for the fire dragon;
# a pale, furry subject on a light backdrop needs less: the storm dragon uses 8, the backdrop's noise is about 3)
CUT_THRESH = float(os.environ.get("OBE_CUT_THRESH", "22"))

HERE = os.path.dirname(os.path.abspath(__file__))
PHOTOS = os.environ.get("OBE_DRAGON_PHOTOS", "/mnt/project-files/open-blend-eye/dragon_fire/views")

ORTHO_LENS = 400.0     # mm; a long lens stands in for an orthographic sheet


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
    photos = arg("--photos", PHOTOS)
    out = arg("--out", HERE)
    os.makedirs(out, exist_ok=True)
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    names = [os.path.basename(p)[:7] for p in paths]
    lines = []

    def log(s):
        print(s)
        lines.append(s)

    t = time.perf_counter()
    init_az = [45.0 * i for i in range(len(paths))]
    views = turnaround.load_views(paths, os.path.join(out, "landmarks.json"), names=names,
                                  key=lambda rgb: turnaround.cut_out(rgb, thresh=CUT_THRESH))
    log(f"{len(views)} views, {sum(len(v.points) for v in views)} marked points")
    el = float(arg("--el", "5"))
    kw = dict(init_el=el, lens=ORTHO_LENS, fit_lens=False, init_dist=ORTHO_LENS / 50.0,
              el_abs_sigma=float(arg("--el-sigma", "2")), az_sigma=float(arg("--az-sigma", "3")))
    sol, hull, scores, tot = turnaround.run(views, init_az, res=int(arg("--res", "160")), misses=1, pan=True, roll_sigma=0.5,
                                            el_sigma=0.5, flag_px=8.0, log=log, **kw)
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
