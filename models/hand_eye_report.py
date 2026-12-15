"""Before and after picture for a hand and eye run: the sheet's head views, ours before, ours after,
each with its likeness, plus the clay viewport pictures the hand saw (form without colour).

    python models/hand_eye_report.py --before WORK/before --after WORK/after --out compare.png
        [--clay-before a.png --clay-after b.png] [--title "..."]

--before / --after are head_score.sh work folders (they hold la/look_alike.json and la/*_ours.png).
"""

import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

VIEWS = (("head_front", "Front"), ("head_side", "Side"), ("head_34", "3/4"), ("mouth_open", "Mouth open"))
C = 300


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def likeness(work):
    d = json.load(open(os.path.join(work, "la", "look_alike.json")))
    out = {p["name"]: p["scores"]["ours"]["likeness"] for p in d["panels"]}
    hv = [out[v] for v, _ in VIEWS]
    return out, sum(hv) / len(hv)


def main():
    b, a = arg("--before"), arg("--after")
    lb, mb = likeness(b)
    la, ma = likeness(a)
    clay = [arg("--clay-before"), arg("--clay-after")]
    left, top = 190, 40
    rows = 3
    H = top + rows * C + (C + 40 if all(clay) else 0) + 20
    W = Image.new("RGB", (left + 4 * C, H), (236, 236, 236))
    d = ImageDraw.Draw(W)
    f, fs, fb = font(22), font(18), font(26)
    for i, (v, label) in enumerate(VIEWS):
        x = left + i * C
        d.text((x + 8, 8), label, fill=(20, 20, 20), font=f)
        for r, (src, kind) in enumerate(((b, "sheet"), (b, "ours"), (a, "ours"))):
            im = Image.open(os.path.join(src, "la", "%s_%s.png" % (v, kind))).convert("RGB").resize((C, C))
            W.paste(im, (x, top + r * C))
            if r:
                val = (lb if r == 1 else la)[v]
                d.rectangle((x + 6, top + r * C + C - 34, x + 150, top + r * C + C - 6), fill=(255, 255, 255))
                d.text((x + 12, top + r * C + C - 32), "%.0f%% alike" % val, fill=(0, 0, 0), font=fs)
    for r, txt in enumerate(("Sheet", "Before\nhead %.0f%%" % mb, "After\nhead %.0f%%" % ma)):
        d.multiline_text((12, top + r * C + C // 2 - 30), txt, fill=(20, 20, 20), font=fb, spacing=8)
    if all(clay):
        y = top + rows * C + 20
        d.text((12, y + 10), "Clay view\n(form only)\nbefore | after", fill=(20, 20, 20), font=fs)
        cw = (4 * C - 10) // 2
        for k, p in enumerate(clay):
            im = Image.open(p).convert("RGB")
            im.thumbnail((cw, C))
            W.paste(im, (left + k * (cw + 10), y))
    title = arg("--title")
    if title:
        d.text((left + 4 * C - 10 - d.textlength(title, font=fs), H - 22), title, fill=(90, 90, 90), font=fs)
    W.save(arg("--out"))
    print("compare", arg("--out"), "before %.1f after %.1f" % (mb, ma))


if __name__ == "__main__":
    main()
