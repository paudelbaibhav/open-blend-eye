"""The stocky man's pictures: the sheet's front, his left, back and his right beside the gray
model seen from the same solved cameras (stocky_compare.png), and a gray preview from a new
angle (stocky_preview.png).

    OBE_ORTHO=1 OBE_HUMAN=examples/stocky OBE_HUMAN_PHOTOS=.../character_stocky/views OBE_HEIGHT_M=1.65 \
        python examples/stocky/pictures.py --out DIR
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "models"))

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import check_human as ch  # noqa: E402
import fit_human  # noqa: E402
import human  # noqa: E402
from openblendeye import photo_ref as pr  # noqa: E402

SHOW = [("turn_00", "front"), ("turn_02", "his left"), ("turn_04", "back"), ("turn_06", "his right")]


def main():
    out = ch.arg("--out", HERE)
    os.makedirs(out, exist_ok=True)
    P = human.load_params(os.path.join(HERE, "params.json"))
    shape = human.load_shape()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    obs = human.to_blender(human.build(P, shape), scene, P)
    tmp = os.path.join(out, "_p.png")
    H = float(shape.get("height_m", 1.65))

    # a preview from a new angle, in his own frame
    cams = [("front left 3/4", 35, 6), ("front right 3/4", -35, 6), ("back left 3/4", 150, 8)]
    panels = []
    for lab, az, el in cams:
        p = pr.CamParams(target=(0.0, 0.0, H * 0.5), azimuth=az, elevation=el, distance=H * 1.6, roll=0.0, lens=50)
        panels.append(pr.render_gray(scene, pr.make_camera(scene, p, name="Look"), (480, 820), tmp))
    pr.side_by_side(panels, [c[0] for c in cams], os.path.join(out, "stocky_preview.png"))

    # the sheet's views beside the model from the solved cameras
    M = ch.world_matrix(shape)
    for o in obs.values():
        o.matrix_world = M
    views = {v.name: v for v in fit_human.load_views(ch.PHOTOS, shape["cams"], shape["lens"])}
    size = tuple(shape["size"])
    tiles = []
    for name, lab in SHOW:
        v = views[name]
        g = pr.render_gray(scene, ch.photo_ref_camera(scene, shape, name), size, tmp,
                           color=(0.62, 0.62, 0.62), background=(0.93, 0.93, 0.93))
        ys, xs = np.nonzero(v.mask)
        box = (max(0, xs.min() - 30), max(0, ys.min() - 30), min(size[0], xs.max() + 31), min(size[1], ys.max() + 31))
        a, b = Image.fromarray(v.rgb).crop(box), Image.fromarray(g).crop(box)
        w, h = a.size
        t = Image.new("RGB", (w * 2 + 6, h + 24), "white")
        t.paste(a, (0, 24))
        t.paste(b, (w + 6, 24))
        ImageDraw.Draw(t).text((4, 4), f"{lab}: sheet | gray model", fill=(0, 0, 0), font=pr._font(15))
        tiles.append(t)
    os.remove(tmp)
    hmax = max(t.size[1] for t in tiles)
    sheet = Image.new("RGB", (sum(t.size[0] for t in tiles) + 12 * (len(tiles) - 1), hmax), "white")
    x = 0
    for t in tiles:
        sheet.paste(t, (x, 0))
        x += t.size[0] + 12
    sheet.save(os.path.join(out, "stocky_compare.png"))
    for o in obs.values():
        o.matrix_world = Matrix.Identity(4)
    print("saved", os.path.join(out, "stocky_compare.png"), os.path.join(out, "stocky_preview.png"))


if __name__ == "__main__":
    main()
