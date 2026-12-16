"""Close-up renders of one region of a clay dragon (build log step 37): the face and the chest are
where the eyes at whole-body size see nothing, so every round also looks at them up close.

    python models/clay_closeup.py --blend D.blend --out DIR --center X,Y,Z --radius R [--size 480]
Writes DIR/close_34.png and DIR/close_side.png (az 35 and 101, as the sheet's views)."""
import math
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "addons"))
from obe_dragon_skin import preview as pv  # noqa: E402


def arg(n, d=None):
    return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d


bpy.ops.wm.open_mainfile(filepath=arg("--blend"))
sc = bpy.context.scene
out = arg("--out")
os.makedirs(out, exist_ok=True)
c = np.array([float(v) for v in arg("--center").split(",")])
r = float(arg("--radius", 0.6))
size = int(arg("--size", 480))
pv.studio(sc)
pv.cycles(sc, res=(size, size), samples=int(arg("--samples", 24)))
sc.view_settings.view_transform = "Standard"
box = c + r * np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) * 0.75
for name, az, el in (("34", 35, 6), ("side", 101, 2), ("front", 0, 4)):
    cam = pv.aim_camera(sc, box, az, el, lens=60, margin=1.0, center=c)
    if arg("--light") == "painter":        # the sheet's painted light, re-aimed for each camera
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        from openblendeye import lighting
        lighting.painter_rig(sc, cam or sc.camera)
    pv.render(sc, os.path.join(out, "close_%s.png" % name))
