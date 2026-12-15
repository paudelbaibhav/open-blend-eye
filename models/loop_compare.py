"""Step 34 compare picture: the sheet, the head before the loop, the head after it, per view, with
both eyes' scores on each row.

    python models/loop_compare.py BEFORE_VIEWS AFTER_VIEWS OUT.png SCORES.json
SCORES.json: {"before": "text", "after": "text"} (one line under each row's name)."""
import json
import sys

from PIL import Image, ImageDraw, ImageFont

VIEWS = ("side", "34", "front", "mouth")
CW, CH = 330, 360
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def fit(im, bg=(40, 40, 40)):
    im = im.convert("RGBA")
    box = im.getchannel("A").getbbox() or (0, 0) + im.size
    im = im.crop(box)
    im.thumbnail((CW - 16, CH - 16))
    cell = Image.new("RGB", (CW, CH), bg)
    cell.paste(im, ((CW - im.width) // 2, (CH - im.height) // 2), im)
    return cell


def main():
    before, after, out, scores = sys.argv[1:5]
    sc = json.load(open(scores))
    rows = [("Sheet", "the target", [Image.open(f"examples/fire_head/input/sheet_head_{v}.png") for v in VIEWS]),
            ("Before (step 33)", sc["before"], [Image.open(f"{before}/colour_{v}.png") for v in VIEWS]),
            ("After the loop", sc["after"], [Image.open(f"{after}/colour_{v}.png") for v in VIEWS])]
    lw, top = 250, 40
    W, H = lw + CW * 4, top + CH * len(rows)
    pic = Image.new("RGB", (W, H), (24, 24, 24))
    d = ImageDraw.Draw(pic)
    f, fb = ImageFont.truetype(FONT, 17), ImageFont.truetype(BOLD, 20)
    for i, v in enumerate(("side", "3/4", "front", "roar")):
        d.text((lw + i * CW + CW // 2 - 20, 10), v, fill=(230, 230, 230), font=fb)
    for r, (name, line, ims) in enumerate(rows):
        y = top + r * CH
        d.text((12, y + 20), name, fill=(255, 255, 255), font=fb)
        yy = y + 56
        for part in line.split("\n"):
            d.text((12, yy), part, fill=(255, 200, 120), font=f)
            yy += 24
        for i, im in enumerate(ims):
            pic.paste(fit(im), (lw + i * CW, y))
    pic.save(out)


if __name__ == "__main__":
    main()
