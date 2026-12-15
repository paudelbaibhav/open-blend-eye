"""Look-alike eye, no Blender and no torch needed: known answers for the colour and detail scores
and the whole prepare -> score run on a made-up "sheet" with one object panel and one texture panel.

    python tests/test_look_alike.py
"""

import json
import os
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from openblendeye import look_alike as la  # noqa: E402

BG = (213, 212, 214)


def scaly(w, h, colour, cell=14, seed=0):
    """A fake scaly texture: coloured cells with dark gaps and a light spot each."""
    rng = np.random.default_rng(seed)
    im = Image.new("RGB", (w, h), tuple(int(c * 0.4) for c in colour))
    dr = ImageDraw.Draw(im)
    for y in range(0, h, cell):
        for x in range(-cell, w, cell):
            ox = (y // cell % 2) * cell // 2
            j = rng.integers(-25, 25)
            c = tuple(int(min(255, max(0, v + j))) for v in colour)
            dr.ellipse((x + ox + 1, y + 1, x + ox + cell - 1, y + cell - 1), fill=c)
            dr.ellipse((x + ox + 4, y + 3, x + ox + 7, y + 6), fill=tuple(min(255, v + 60) for v in c))
    return im


def make_sheet(path):
    sheet = Image.new("RGB", (800, 400), BG)
    tex = scaly(380, 380, (200, 50, 30))
    # object panel: a scaly "head" (an ellipse with a horn) on the backdrop
    m = Image.new("L", (380, 380), 0)
    d = ImageDraw.Draw(m)
    d.ellipse((60, 110, 320, 330), fill=255)
    d.polygon([(220, 130), (300, 20), (260, 150)], fill=255)
    sheet.paste(tex, (10, 10), m)
    # texture panel
    sheet.paste(scaly(370, 370, (200, 50, 30), seed=1), (415, 15))
    ImageDraw.Draw(sheet).rounded_rectangle((120, 14, 270, 40), 8, fill=(70, 70, 72))  # a label pill
    sheet.save(path)
    return m


def layout(path):
    lay = {"name": "test", "backdrop": list(BG), "render_prefix": "t_", "sheet_thresh": 22,
           "panels": [{"name": "head", "label": "Head", "kind": "object", "box": [0, 0, 400, 400],
                       "pill": [114, 9, 276, 45], "render": "head"},
                      {"name": "skin", "label": "Skin", "kind": "texture", "box": [405, 0, 800, 400],
                       "render": "skin"}]}
    with open(path, "w") as fh:
        json.dump(lay, fh)


def renders(folder, mask):
    """Our 'renders': same shape smooth and dull (like an unsculpted model), and a gray clay one,
    both with see-through backgrounds like lookdev_preview.py --transparent."""
    os.makedirs(folder, exist_ok=True)
    big = mask.resize((512, 512))
    smooth = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    smooth.paste(Image.new("RGB", (512, 512), (150, 70, 60)), (0, 0), big)
    smooth.save(os.path.join(folder, "t_head.png"))
    gray = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    gray.paste(Image.new("RGB", (512, 512), (128, 128, 128)), (0, 0), big)
    gray.save(os.path.join(folder, "gray_t_head.png"))
    scaly(512, 512, (190, 60, 40), cell=40, seed=3).filter(ImageFilter.GaussianBlur(3)).save(os.path.join(folder, "t_skin.png"))
    Image.new("RGB", (512, 512), (128, 128, 128)).save(os.path.join(folder, "gray_t_skin.png"))


def test_colour_and_detail_known_answers():
    a = np.asarray(scaly(200, 200, (200, 50, 30)))
    assert abs(la.colour_score(a, a)[0] - 100) < 1e-6
    assert abs(la.detail_own(a, a)[0] - 100) < 1e-6
    blue = np.asarray(scaly(200, 200, (40, 70, 200)))
    assert la.colour_score(a, blue)[0] < 20, "red vs blue must share little colour"
    flat = np.full_like(a, a.reshape(-1, 3).mean(0).astype(np.uint8))
    assert la.detail_own(a, flat)[0] < 20, "a flat image has no detail"
    blur = np.asarray(Image.fromarray(a).filter(ImageFilter.GaussianBlur(4)))
    assert la.detail_own(a, flat)[0] < la.detail_own(a, blur)[0] < 90
    # the notes say which way colour and detail are off
    _, ls, lo = la.colour_score(a, (a * 0.5).astype(np.uint8))
    assert "darker" in la.colour_note(ls, lo)
    ba, _ = la.detail_profile(a)
    bb, _ = la.detail_profile(blur)
    assert "fine detail" in la.detail_note(ba, bb)


def test_prepare_and_score():
    with tempfile.TemporaryDirectory() as tmp:
        mask = make_sheet(os.path.join(tmp, "sheet.png"))
        layout(os.path.join(tmp, "layout.json"))
        renders(os.path.join(tmp, "r"), mask)
        out = os.path.join(tmp, "out")
        la.prepare(os.path.join(tmp, "layout.json"), os.path.join(tmp, "sheet.png"), os.path.join(tmp, "r"), out,
                   {"gray": "gray_"})
        res = la.score(out)
        by = {p["name"]: p["scores"] for p in res["panels"]}
        for name, s in by.items():
            assert s["sheet"]["total"] > 99.9, (name, s["sheet"])
            assert s["sheet"]["total"] > s["ours"]["total"] > s["gray"]["total"], (name, s)
        # the outline of the smooth head is right (it was cut from the same mask), the look is not
        assert by["head"]["ours"]["outline"] > 85
        assert by["head"]["ours"]["total"] < 70
        # the label pill is painted out, so it is not part of the cut-out
        sm = np.asarray(Image.open(os.path.join(out, "head_sheet_mask.png"))) > 127
        assert sm[:40].mean() < 0.05
        assert os.path.exists(os.path.join(out, "look_alike_sheet.png"))
        assert not res["neural"]


if __name__ == "__main__":
    test_colour_and_detail_known_answers()
    test_prepare_and_score()
    print("look-alike tests pass")
