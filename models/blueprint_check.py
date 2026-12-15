"""Blueprint check (build log step 32): the head's outline drawn over the sheet's own side and front
views, with orthographic cameras that use the same pixel-to-Blender mapping as models/sheet_head.py,
so a traced point lands exactly on the sheet. This is how a modeller checks the model against the
reference images behind it.

    python models/blueprint_check.py --blend head.blend --out overlay.png [--sheet SHEET.png]
"""

import os
import sys

import bpy  # noqa: I001
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clay_views as CV  # noqa: E402
import sheet_head as SH  # noqa: E402

SHEET = "/mnt/project-files/open-blend-eye/dragon_fire/closeup/fire_closeup_sheet.png"
SIDE_BOX = (385, 45, 768, 505)   # sheet pixels of the side head view (crop origin = trace origin)
FRONT_BOX = (0, 45, 383, 505)
FW, FRONT_X, FRONT_EYE, SIDE_EYE = 0.867, 192.0, 205.0, 187.0


def ortho_cam(sc, loc, look, scale, w, h):
    cd = bpy.data.cameras.new("Ortho")
    cd.type = "ORTHO"
    cd.ortho_scale = scale
    cam = bpy.data.objects.new("Ortho", cd)
    sc.collection.objects.link(cam)
    cam.location = loc
    cam.rotation_euler = (look - loc).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = w, h
    return cam


def mask_of(path):
    from PIL import Image

    a = np.asarray(Image.open(path).convert("RGBA"))[..., 3]
    return a > 30


def outline(mask):
    m = mask.astype(np.int8)
    e = np.zeros_like(mask)
    e[1:-1, 1:-1] = (m[1:-1, 1:-1] == 1) & ((m[:-2, 1:-1] == 0) | (m[2:, 1:-1] == 0) | (m[1:-1, :-2] == 0)
                                             | (m[1:-1, 2:] == 0))
    return e


def main():
    from PIL import Image

    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    blend = a[a.index("--blend") + 1]
    out = a[a.index("--out") + 1]
    sheet = a[a.index("--sheet") + 1] if "--sheet" in a else SHEET
    kind = a[a.index("--kind") + 1] if "--kind" in a else "new"
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = CV.setup(kind)
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
    sc.cycles.samples = 1
    sc.cycles.use_denoising = False
    w, h = SIDE_BOX[2] - SIDE_BOX[0], SIDE_BOX[3] - SIDE_BOX[1]
    c = SH.W(w / 2.0, h / 2.0)
    ortho_cam(sc, c + Vector((20, 0, 0)), c, h * SH.S, w, h)
    sc.render.filepath = "/tmp/_bp_side.png"
    bpy.ops.render.render(write_still=True)
    # front: centre lateral 0, side-pixel height of the crop's middle
    mid_y = SIDE_EYE + (h / 2.0 - FRONT_EYE) * FW
    c = SH.W(110, mid_y)
    c.x = 0.0
    ortho_cam(sc, c + Vector((0, -20, 0)), c, h * FW * SH.S, w, h)
    sc.render.filepath = "/tmp/_bp_front.png"
    bpy.ops.render.render(write_still=True)
    sheet_im = Image.open(sheet).convert("RGB")
    tiles = []
    for box, path in ((SIDE_BOX, "/tmp/_bp_side.png"), (FRONT_BOX, "/tmp/_bp_front.png")):
        s = np.asarray(sheet_im.crop(box)).astype(np.float32)
        r = Image.open(path).convert("RGBA")
        rgba = np.asarray(r).astype(np.float32)
        al = rgba[..., 3:4] / 255.0
        ghost = s * (1 - 0.45 * al) + rgba[..., :3] * 0.45 * al
        e = outline(mask_of(path))
        e = e | np.roll(e, 1, 0) | np.roll(e, 1, 1)
        ghost[e] = (0, 255, 255)
        tiles.append(Image.fromarray(ghost.clip(0, 255).astype(np.uint8)).resize((w * 2, h * 2)))
    W = Image.new("RGB", (w * 4 + 10, h * 2), "white")
    W.paste(tiles[0], (0, 0))
    W.paste(tiles[1], (w * 2 + 10, 0))
    W.save(out)
    print("saved", out)


if __name__ == "__main__":
    main()
