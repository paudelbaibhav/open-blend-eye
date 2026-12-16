"""Side-by-side: the sheet's four whole-body views over our renders (one or more rows).

    python models/clay_compare.py OUT.png "label:RENDER_DIR" ["label:RENDER_DIR" ...] [--size 300]

Each render is cut out (alpha), scaled to the sheet subject's height in that panel and painted on the
sheet's gray, so the two read at the same size.
"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SHEET = "/mnt/project-files/open-blend-eye/whole_dragon/sheet/fire_body_sheet.png"
VIEWS = ["body_front", "body_34", "body_side", "body_back"]
BG = (206, 205, 205)


def bbox(m):
    ys, xs = np.nonzero(m)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def font(sz):
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", sz)
    except OSError:
        return ImageFont.load_default()


def main():
    a = sys.argv[1:]
    size = int(a[a.index("--size") + 1]) if "--size" in a else 320
    a = [x for i, x in enumerate(a) if x != "--size" and (i == 0 or a[i - 1] != "--size")]
    out, rows = a[0], [r.split(":", 1) for r in a[1:]]
    sh = np.array(Image.open(SHEET).convert("RGB")).astype(int)
    cells = []
    hs = []
    for i, v in enumerate(VIEWS):
        p = sh[:, i * 600:(i + 1) * 600]
        m = np.abs(p - np.array(BG)).sum(2) > 40
        x0, y0, x1, y1 = bbox(m)
        pad = 12
        crop = Image.fromarray(p[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad].astype(np.uint8))
        cells.append(crop)
        hs.append((y1 - y0, x1 - x0))
    lw = 150
    W = lw + 4 * (size + 8)
    H = (len(rows) + 1) * (size + 34) + 10
    canvas = Image.new("RGB", (W, H), (245, 244, 242))
    d = ImageDraw.Draw(canvas)
    f = font(16)

    def put(im, r, c):
        im = im.copy()
        im.thumbnail((size, size))
        tile = Image.new("RGB", (size, size), BG)
        tile.paste(im, ((size - im.width) // 2, (size - im.height) // 2))
        canvas.paste(tile, (lw + c * (size + 8), 30 + r * (size + 34)))
    d.text((10, 40), "Sheet", fill=(20, 20, 20), font=f)
    for c, v in enumerate(VIEWS):
        put(cells[c], 0, c)
        d.text((lw + c * (size + 8) + 4, 8), v.replace("body_", ""), fill=(20, 20, 20), font=f)
    for r, (label, rd) in enumerate(rows, start=1):
        d.text((10, 40 + r * (size + 34)), label.replace("|", "\n"), fill=(20, 20, 20), font=font(14))
        for c, v in enumerate(VIEWS):
            im = Image.open(f"{rd}/fire_{v}.png").convert("RGBA")
            A = np.array(im)[..., 3] > 20
            x0, y0, x1, y1 = bbox(A)
            im = im.crop((x0, y0, x1, y1))
            # same subject scale as the sheet: match the larger of height/width ratio
            sy, sx = hs[c]
            k = min(sy / im.height, sx / im.width) if c in (0, 3) else sy / im.height
            im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
            tile = Image.new("RGB", (im.width + 24, im.height + 24), BG)
            tile.paste(im, (12, 12), im)
            put(tile, r, c)
    canvas.save(out)
    print("saved", out)


if __name__ == "__main__":
    main()
