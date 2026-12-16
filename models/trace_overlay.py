"""Trace overlay eye (build log step 37): our model drawn INTO the sheet's own side and front frames.

The look-alike pairs fit each cut-out to its own box, so a long tail or a big wing shifts and scales
everything else. Here nothing is fitted: the model is projected flat (the sheet's 400 mm views are
near-orthographic) with the same metres-per-pixel the trace used (SB), so the sheet and the model
share one ruler. Where our outline (cyan) leaves the drawing, that part is too big, too low or in the
wrong place, by exactly that many pixels.

    python models/trace_overlay.py MODEL_mesh.npz OUT.png [--zoom 2]
"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SHEET = "/mnt/project-files/open-blend-eye/whole_dragon/sheet/fire_body_sheet.png"
SB = 0.016


def silhouette(P2, F, shape):
    im = Image.new("L", shape, 0)
    d = ImageDraw.Draw(im)
    T = P2[F]
    for t in T:
        d.polygon([tuple(p) for p in t], fill=255)
    return im


def main():
    a = sys.argv[1:]
    z = float(a[a.index("--zoom") + 1]) if "--zoom" in a else 2.0
    m = np.load(a[0])
    V, F = m["V"], m["F"]
    sh = Image.open(SHEET).convert("RGB")
    panels = []
    for name, x0, proj in (("side", 1200, lambda V: np.c_[V[:, 1] / SB + 200, 489 - V[:, 2] / SB]),
                           ("front", 0, lambda V: np.c_[300 + V[:, 0] / SB, 489 - V[:, 2] / SB])):
        pan = sh.crop((x0, 200, x0 + 600, 500)).resize((int(600 * z), int(300 * z)), Image.LANCZOS)
        P2 = (proj(V) - np.array((0, 200))) * z
        sil = silhouette(P2, F, pan.size)
        edge = sil.filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 40 else 0)
        edge = edge.filter(ImageFilter.MaxFilter(3))
        tint = Image.new("RGB", pan.size, (0, 200, 255))
        out = Image.composite(Image.blend(pan, tint, 0.18), pan, sil)
        out = Image.composite(tint, out, edge)
        # the sheet's own subject edge in yellow for reference
        arr = np.array(pan).astype(int)
        sm = (np.abs(arr - np.array((206, 205, 205))).sum(2) > 40).astype(np.uint8) * 255
        se = Image.fromarray(sm).filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 40 else 0)
        out = Image.composite(Image.new("RGB", pan.size, (255, 230, 0)), out, se)
        ImageDraw.Draw(out).text((8, 8), name + ": cyan = ours, yellow = sheet", fill=(0, 0, 0))
        panels.append(out)
    W = sum(p.width for p in panels)
    c = Image.new("RGB", (W, panels[0].height))
    x = 0
    for p in panels:
        c.paste(p, (x, 0))
        x += p.width
    c.save(a[1])
    print("saved", a[1])


if __name__ == "__main__":
    main()
