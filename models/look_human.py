"""Gray close-up renders of the built human from new angles, for looking at the shape while the
template changes (no checks): front, his left side, back, three-quarter, and close-ups of the head
and a foot.

    python models/look_human.py --params examples/stocky/params.json --out out/look.png [--blend out/x.blend]
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import human  # noqa: E402
from openblendeye import photo_ref as pr  # noqa: E402


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    P = human.load_params(arg("--params", None))
    shape = human.load_shape()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    obs = human.to_blender(human.build(P, shape), scene, P)
    H = float(shape.get("height_m", 1.78))
    out = arg("--out", os.path.join(ROOT, "out", "look.png"))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp = out + "_tmp.png"
    panels, labels = [], []
    lm = shape["landmarks"]
    foot = np.array(lm["toe_L"]) * 0.6 + np.array(lm["heel_L"]) * 0.4
    shots = [("front", (0, H * 0.5, 0), 0, 5, H * 1.55, 50, (420, 760)),
             ("his left", (0, H * 0.5, 0), 90, 5, H * 1.55, 50, (420, 760)),
             ("back", (0, H * 0.5, 0), 180, 5, H * 1.55, 50, (420, 760)),
             ("front right 3/4", (0, H * 0.5, 0), -40, 8, H * 1.55, 50, (420, 760)),
             ("head", (lm["nose"][0], H - 0.13, lm["nose"][1] + 0.08), -30, 5, 0.55, 50, (420, 760)),
             ("left foot", (foot[0], 0.05, foot[1]), 40, 25, 0.5, 50, (420, 760))]
    for lab, (x, z, y), az, el, dist, lens, size in shots:
        p = pr.CamParams(target=(float(x), float(y), float(z)), azimuth=az, elevation=el, distance=dist,
                         roll=0.0, lens=lens)
        cam = pr.make_camera(scene, p, name="Look")
        bpy.context.view_layer.update()
        panels.append(pr.render_gray(scene, cam, size, tmp))
        labels.append(lab)
    os.remove(tmp)
    pr.side_by_side(panels, labels, out)
    if "--blend" in sys.argv:
        bpy.ops.wm.save_as_mainfile(filepath=arg("--blend", ""))
    print("saved", out)


if __name__ == "__main__":
    main()
