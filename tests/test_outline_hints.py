"""Check the outline hints on a figure with four planted mistakes of known size.

The "photo" is a flat figure 620 px tall (head, body, arms out to the sides, two legs with a gap
between them) at 5 mm a pixel, so 3.1 m tall. The "model" is the same figure with:
  1. the right arm 24 px (12 cm) shorter,
  2. the gap between the legs filled in (20 px, 10 cm wide),
  3. the body sticking out 12 px (6 cm) past the photo on the left, from the arms down to the hips,
  4. the head's top 10 px (5 cm) lower (cut flat).
Each must come back as a hint of the right kind, place and size (within 1 px), with nothing else
flagged, and the biggest first. A second model, the true figure 10% larger all round, must show as
too big (an outline scaled to fit a box first, as some tools do, would call it a perfect match).

    python tests/test_outline_hints.py [--out examples/outline_hints]
"""

import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

T0 = time.perf_counter()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openblendeye import outline_hints as oh  # noqa: E402

W, H = 400, 700
PX_M = 0.005


def figure(arm_r=340, gap=True, body_l=140, head_top=40, scale=1.0):
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)

    def s(x, y):
        return 200 + (x - 200) * scale, 350 + (y - 350) * scale

    def rect(x0, y0, x1, y1):
        a, b = s(x0, y0), s(x1, y1)
        d.rectangle([a[0], a[1], b[0] - 1, b[1] - 1], fill=255)

    a, b = s(150, 40), s(250, 140)
    d.ellipse([a[0], a[1], b[0] - 1, b[1] - 1], fill=255)
    if head_top > 40:                   # the planted flat top: the head's first rows cut away
        d.rectangle([0, 0, W, head_top - 1], fill=0)
    rect(140, 135, 260, 420)            # body
    if body_l < 140:
        rect(body_l, 160, 140, 420)     # the planted stick-out on the left (nothing when body_l = 140)
    rect(60, 160, 140, 200)             # left arm (image left)
    rect(260, 160, arm_r, 200)          # right arm
    rect(140, 420, 190, 660)            # legs
    rect(210, 420, 260, 660)
    if not gap:
        rect(190, 420, 210, 660)
    return np.asarray(im) > 127


def main():
    out = "examples/outline_hints"
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    os.makedirs(out, exist_ok=True)
    photo = figure()
    model = figure(arm_r=316, gap=False, body_l=128, head_top=50)
    t = time.perf_counter()
    rep = oh.hints(photo, model, px_m=PX_M, view="planted")
    ms = (time.perf_counter() - t) * 1000
    hs = rep["hints"]

    def find(kind, pred=lambda h: True):
        return [h for h in hs if h["kind"] == kind and pred(h)]

    rows = []
    checks = []

    def expect(label, got, true_px, kind_ok):
        ok = kind_ok and got is not None and abs(got - true_px) <= 1.0
        rows.append((label, f"{true_px * PX_M * 100:.1f} cm", "-" if got is None else f"{got * PX_M * 100:.1f} cm",
                     "ok" if ok else "MISSED"))
        checks.append(ok)

    r = find("right", lambda h: not h["out"])
    expect("right arm short", r[0]["px"] if r else None, 24, len(r) == 1 and 155 <= r[0]["rows"][0] <= 165)
    g = find("gap")
    expect("leg gap filled", g[0]["px"] if g else None, 20, len(g) == 1 and g[0]["rows"][0] >= 415)
    left = find("left", lambda h: h["out"])
    expect("body out on the left", left[0]["px"] if left else None, 12,
           len(left) == 1 and 195 <= left[0]["rows"][0] <= 205 and 415 <= left[0]["rows"][1] <= 422)
    tp = find("top")
    expect("head top lower", tp[0]["px"] if tp else None, 10, len(tp) == 1 and "lower" in tp[0]["text"])
    extra = [h for h in hs if h not in r + g + left + tp]
    rows.append(("anything else flagged", "none", str(len(extra)), "ok" if not extra else "FALSE"))
    checks.append(not extra)
    order_ok = hs[0]["kind"] == "gap"   # 10 cm x 1.2 m is the biggest miss
    rows.append(("biggest first", "leg gap", hs[0]["kind"], "ok" if order_ok else "WRONG"))
    checks.append(order_ok)

    big = oh.hints(photo, figure(scale=1.1), px_m=PX_M, view="10% bigger")
    sides_out = [h for h in big["hints"] if h["kind"] in ("left", "right") and h["out"]]
    tb = [h for h in big["hints"] if h["kind"] in ("top", "bottom")]
    big_ok = len(sides_out) >= 2 and len(tb) == 2 and big["overlap"] < 0.9
    rows.append(("10% bigger seen as too big", "yes", f"{len(sides_out)} sides out, top+bottom {len(tb)}, "
                 f"overlap {big['overlap']:.1%}", "ok" if big_ok else "MISSED"))
    checks.append(big_ok)

    # the same two outlines each cropped to its own box and resized to 128 x 128 first (the way a
    # box-normalised check sees them): the 10% bigger model then looks like a near-perfect match
    def boxed(m):
        ys, xs = np.nonzero(m)
        c = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        return np.asarray(Image.fromarray(c.astype(np.uint8) * 255).resize((128, 128), Image.NEAREST)) > 0
    bp, bb = boxed(photo), boxed(figure(scale=1.1))
    box_iou = (bp & bb).sum() / (bp | bb).sum()
    rows.append(("(box-normalised overlap, for comparison)", "-", f"{box_iou:.1%}", "info"))

    oh.picture(rep, photo, model, os.path.join(out, "planted_hints.png"))
    head = ("check", "true", "measured", "")
    widths = [max(len(str(x[i])) for x in rows + [head]) for i in range(4)]
    lines = ["Outline hints test: a 3.1 m flat figure at 5 mm a pixel with four planted mistakes", ""]
    for x in [head] + rows:
        lines.append("  ".join(str(v).ljust(w) for v, w in zip(x, widths)).rstrip())
    lines += ["", "What the hints say:", oh.words(rep), "", oh.words(big, top=4), "",
              f"Hints: {ms:.1f} ms; whole run {time.perf_counter() - T0:.2f} s (numpy and Pillow only)", "",
              "RESULT: " + ("PASS" if all(checks) else "FAIL")]
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(out, "test_result.txt"), "w") as fh:
        fh.write(text + "\n")
    sys.exit(0 if all(checks) else 1)


if __name__ == "__main__":
    main()
