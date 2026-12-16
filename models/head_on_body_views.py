"""Head close-ups of the WHOLE dragon for the head colour eye (build log step 42).

    python models/head_on_body_views.py --blend dragon.blend --out DIR [--size 640] [--samples 24]
        [--eye 134,307]

The close-up sheet (fire_closeup_sheet.png) draws the head and neck from the side, 3/4 and front. The
head's colour eye (models/colour_eye_pairs.py) was written for a head built alone (sheet_eye_views.py).
This file shoots the same three views of the head as it sits on the whole dragon, with the painter's
light the body views use, so a head on the body can be scored before and after a change. The camera
frames a box around the eye (turnaround side-view pixel, default the step 42 head's): one head length
before and behind it, down the neck to about the sheet panels' lower edge. Writes DIR/renders/
fire_head_side.png, fire_head_34.png, fire_head_front.png (the names the look-alike eye reads).
The mouth-open panel is not shot: the whole dragon has no jaw pose.
"""

import os
import sys

import bpy  # noqa: I001
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "addons"))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from obe_dragon_skin import preview as pv  # noqa: E402

SB = 0.016
# azimuth, elevation per close-up panel (sheet_eye_views.py's directions: side from +X, 3/4 38.5 deg)
VIEWS = {"head_side": (90.0, 2.0), "head_34": (38.5, 4.5), "head_front": (0.0, 3.5)}


def arg(name, default=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


def main():
    blend, out = arg("--blend"), arg("--out", "head_views")
    size, samples = int(arg("--size", 640)), int(arg("--samples", 24))
    ex, ey = map(float, arg("--eye", "134,307").split(","))
    eye = np.array([0.0, (ex - 200) * SB, (489 - ey) * SB])
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    sc.render.use_compositing = sc.render.use_sequencer = False
    for o in bpy.data.objects:
        if o.animation_data:
            o.animation_data_clear()
    lo = eye + np.array([-1.0, -0.8, -1.15])
    hi = eye + np.array([1.0, 0.95, 0.8])
    P = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render:
            continue
        me = o.evaluated_get(dg).to_mesh()
        n = len(me.vertices)
        if n:
            co = np.empty(n * 3, np.float32)
            me.vertices.foreach_get("co", co)
            M = np.array(o.matrix_world)
            W = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
            P.append(W[((W > lo) & (W < hi)).all(1)][:: max(1, n // 20000)])
        o.evaluated_get(dg).to_mesh_clear()
    P = np.vstack(P)
    pv.studio(sc)
    pv.cycles(sc, res=(size, size), samples=samples)
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    from openblendeye.lighting import painter_rig
    os.makedirs(os.path.join(out, "renders"), exist_ok=True)
    c = (P.min(0) + P.max(0)) / 2
    for v, (az, el) in VIEWS.items():
        cam = pv.aim_camera(sc, P, az, el, lens=200, margin=1.04, center=c, name="Cam_" + v)
        cam.data.clip_start = 0.05
        sc.camera = cam
        painter_rig(sc, cam, "painter", 1.0)
        pv.render(sc, os.path.join(out, "renders", f"fire_{v}.png"))
    print("head views done", out)


if __name__ == "__main__":
    main()
