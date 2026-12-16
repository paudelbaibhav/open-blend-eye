"""The whole-dragon compare picture: sheet, before, after, four views each, the eye scores on each row.

    python models/body_compare.py OUT.png PAIRS_BEFORE PAIRS_AFTER "before label" "after label"

Uses the look-alike pairs (each view's sheet and ours, cut and framed the same way), so the picture
shows exactly what the eyes compared.
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

VIEWS = ["body_front", "body_34", "body_side", "body_back"]
NAMES = {"body_front": "front", "body_34": "3/4", "body_side": "side", "body_back": "back"}
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def font(n):
    try:
        return ImageFont.truetype(FONT, n)
    except OSError:
        return ImageFont.load_default()


def tile(path, size):
    im = Image.open(path).convert("RGB")
    return im.resize((size, size), Image.LANCZOS)


def main():
    out, before, after, lb, la = sys.argv[1:6]
    S, pad, head, left = 360, 8, 44, 230
    rows = [("Sheet", before, "sheet", None), (lb, before, "ours", "before"), (la, after, "ours", "after")]
    W = left + len(VIEWS) * (S + pad)
    H = head + len(rows) * (S + pad + 26)
    im = Image.new("RGB", (W, H), (245, 244, 242))
    d = ImageDraw.Draw(im)
    for j, v in enumerate(VIEWS):
        d.text((left + j * (S + pad) + S // 2 - 20, 12), NAMES[v], fill=(40, 40, 40), font=font(22))
    for i, (label, pairs, who, key) in enumerate(rows):
        y = head + i * (S + pad + 26)
        sc = None
        if key:
            p = os.path.join(pairs, "colour_eye.json")
            sc = json.load(open(p)) if os.path.exists(p) else None
        for line, txt in enumerate(label.split("\n")):
            d.text((10, y + 10 + line * 26), txt, fill=(30, 30, 30), font=font(20 if line == 0 else 17))
        for j, v in enumerate(VIEWS):
            x = left + j * (S + pad)
            im.paste(tile(os.path.join(pairs, f"{v}_{who}.png"), S), (x, y))
            if sc and sc.get(v, {}).get("likeness") is not None:
                d.text((x + 4, y + S + 3), f'colour eye {sc[v]["likeness"]:.1f}', fill=(60, 60, 60), font=font(16))
    im.save(out)
    print("compare", out)


if __name__ == "__main__":
    main()
