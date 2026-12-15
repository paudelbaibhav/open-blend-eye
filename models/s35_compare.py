"""Step 35 compare picture: the sheet, the step 34 head and the step 35 head, four views, with the scores.

    python models/s35_compare.py BEFORE_VIEWS AFTER_VIEWS OUT.png "before line" "after line"
"""
import sys

from PIL import Image, ImageDraw, ImageFont

SHEET = "/mnt/project-files/open-blend-eye/dragon_fire/closeup/fire_closeup_sheet.png"
BOXES = {"front": (0, 45, 383, 505), "side": (385, 45, 768, 505), "34": (770, 45, 1152, 505),
         "mouth": (1154, 45, 1536, 505)}


def ours(d, v, h):
    o = Image.open(f"{d}/colour_{v}.png").convert("RGBA")
    bg = Image.new("RGBA", o.size, (222, 222, 222, 255))
    bg.alpha_composite(o)
    o = bg.convert("RGB")
    return o.resize((int(o.width * h / o.height), h))


def main():
    before, after, out, lb, la = sys.argv[1:6]
    sheet = Image.open(SHEET).convert("RGB")
    h, pad, top = 330, 6, 44
    try:
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
        fs = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 17)
    except OSError:
        f = fs = ImageFont.load_default()
    rows = []
    for v in ("side", "34", "front", "mouth"):
        s = sheet.crop(BOXES[v])
        s = s.resize((int(s.width * h / s.height), h))
        rows.append([s, ours(before, v, h), ours(after, v, h)])
    cw = [max(r[i].width for r in rows) for i in range(3)]
    W = sum(cw) + pad * 4
    H = top + len(rows) * (h + pad) + 70
    g = Image.new("RGB", (W, H), (36, 36, 36))
    dr = ImageDraw.Draw(g)
    x = pad
    for i, t in enumerate(("the sheet", "before (step 34)", "after (step 35)")):
        dr.text((x + 8, 12), t, fill=(240, 240, 240), font=f)
        x += cw[i] + pad
    for j, r in enumerate(rows):
        x = pad
        for i, im in enumerate(r):
            g.paste(im, (x + (cw[i] - im.width) // 2, top + j * (h + pad)))
            x += cw[i] + pad
    y = top + len(rows) * (h + pad) + 8
    dr.text((pad + 8, y), "before: " + lb, fill=(200, 200, 200), font=fs)
    dr.text((pad + 8, y + 28), "after:  " + la, fill=(255, 210, 160), font=fs)
    g.save(out)


if __name__ == "__main__":
    main()
