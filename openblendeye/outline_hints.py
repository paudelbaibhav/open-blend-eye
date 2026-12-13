"""Outline hints: where the model's outline differs from the photo's, and by how much, in words.

The outline check gives one number per view ("82% overlap"). That says how far off a model is,
not where. This looks at the two outlines (the photo's cut-out and the model seen from the same
camera) row by row, from the top of the subject to the bottom, joins the rows where an edge is off
the same way into runs, and says:

- each side on its own: "rows 30-40% down: the model sticks out 2.1 cm past the photo on the
  image's right", or "falls 3.4 cm short of it on the left";
- the top and the bottom: "the model's top is 1.2 cm lower than the photo's";
- gaps and holes: "the model fills a 4 cm gap the photo shows" (between legs, under a wing) and
  "the model has a hole where the photo is solid";
- how big each miss is, as an area (cm2 when the pixel size is known), so the list is ranked:
  the biggest fix first.

Idea from blender-ai-mcp (Patryk Ciechanski, Apache-2.0), whose staged reference check measures
the width of the top, middle and bottom bands and the left and right reach of the two outlines
and turns the differences into "action hints". This is our own code and goes further: both
outlines come from the same solved camera, so nothing is stretched to fit a box first (a model
10% too big all round still shows as too big), each edge is measured on its own, the answer is in
centimetres, and misses inside the outline (filled gaps, holes) are told apart from misses at its
edge. No models or downloads: numpy only.

    from openblendeye import outline_hints as oh
    rep = oh.hints(photo_mask, model_mask, px_m=0.004, view="turn_03")
    print(oh.words(rep))
    oh.picture(rep, photo_mask, model_mask, "hints_turn_03.png", rgb=photo_rgb)
"""

import numpy as np

BANDS = 10          # the subject's height is cut into this many bands, top to bottom
MIN_PX = 2.0        # a side must be off by at least this many pixels ...
MIN_SHARE = 0.012   # ... and this share of the subject's height to make a hint
MIN_AREA = 0.002    # a gap or hole must cover this share of the photo's outline to make a hint


def _rows(mask):
    """Per row: first and last filled column (-1 where the row is empty) and the filled count."""
    m = np.asarray(mask, bool)
    any_ = m.any(1)
    left = np.where(any_, m.argmax(1), -1)
    right = np.where(any_, m.shape[1] - 1 - m[:, ::-1].argmax(1), -1)
    return left, right, m.sum(1)


def _span(mask):
    """Inside the row's outer edges: True between the first and last filled pixel of each row."""
    m = np.asarray(mask, bool)
    left, right, _ = _rows(m)
    cols = np.arange(m.shape[1])[None, :]
    return (cols >= left[:, None]) & (cols <= right[:, None]) & (left[:, None] >= 0)


def _size(px, px_m, unit_area=False):
    if px_m is None:
        return f"{px:.0f} px" if not unit_area else f"{px:.0f} px2"
    if unit_area:
        return f"{px * px_m * px_m * 1e4:.0f} cm2"
    cm = px * px_m * 100
    return f"{cm:.1f} cm" if cm < 100 else f"{cm / 100:.2f} m"


def hints(photo, model, px_m=None, view="", bands=BANDS, ignore=None, min_px=MIN_PX, min_share=MIN_SHARE,
          min_area=MIN_AREA):
    """Compare two outlines from the same camera. px_m: metres per pixel at the subject (None for
    pixels). ignore: pixels to leave out of both (a stand, a plate the model doesn't have)."""
    P = np.asarray(photo, bool).copy()
    M = np.asarray(model, bool).copy()
    if ignore is not None:
        P &= ~ignore
        M &= ~ignore
    rep = {"view": view, "px_m": px_m, "bands": [], "hints": [], "ok": True}
    if not P.any():
        rep.update(ok=False, note="the photo's outline is empty")
        return rep
    if not M.any():
        rep.update(ok=False, note="the model is not in this view")
        return rep
    pl, pr, pc = _rows(P)
    ml, mr, mc = _rows(M)
    rows_p = np.nonzero(pc)[0]
    rows_m = np.nonzero(mc)[0]
    top, bottom = int(rows_p[0]), int(rows_p[-1])
    height = bottom - top + 1
    rep["height_px"] = height
    tol = max(min_px, min_share * height)
    both = (P & M).sum()
    rep["overlap"] = float(both / max(1, (P | M).sum()))
    span_p, span_m = _span(P), _span(M)
    missing = P & ~M            # the photo has it, the model doesn't
    extra = M & ~P              # the model has it, the photo doesn't
    rep["missing_px"], rep["extra_px"] = int(missing.sum()), int(extra.sum())
    # misses inside the other outline's row span are gaps or holes, not edges
    gap_filled = extra & span_p          # model fills what the photo leaves open between its edges
    hole = missing & span_m              # photo is solid where the model is open between its edges
    found = []

    # top and bottom reach
    d_top = int(rows_m[0]) - top            # + : the model starts lower (falls short at the top)
    d_bot = int(rows_m[-1]) - bottom        # + : the model reaches further down
    if abs(d_top) >= tol:
        found.append({"kind": "top", "rows": [top, top], "px": abs(d_top),
                      "area_px": int(abs(d_top) * max(1, np.median(pc[rows_p]))),
                      "text": (f"the model's top is {_size(abs(d_top), px_m)} "
                               f"{'lower than' if d_top > 0 else 'higher than'} the photo's")})
    if abs(d_bot) >= tol:
        found.append({"kind": "bottom", "rows": [bottom, bottom], "px": abs(d_bot),
                      "area_px": int(abs(d_bot) * max(1, np.median(pc[rows_p]))),
                      "text": (f"the model's bottom is {_size(abs(d_bot), px_m)} "
                               f"{'lower than' if d_bot > 0 else 'higher than'} the photo's")})

    def where(r0, r1):
        a = int(round(100 * (r0 - top) / height))
        b = int(round(100 * (r1 - top + 1) / height))
        return f"rows {max(0, a)}-{min(100, b)}% down"

    def runs(per_row, min_len, max_gap=2):
        """Runs of rows where per_row is non-zero with one sign; short breaks are bridged."""
        out, cur = [], None
        for r in range(len(per_row)):
            v = per_row[r]
            sgn = 0 if v == 0 else (1 if v > 0 else -1)
            if cur and (sgn == cur["sign"] or (sgn == 0 and r - cur["last"] <= max_gap)):
                if sgn:
                    cur["last"] = r
                continue
            if cur:
                out.append(cur)
            cur = {"sign": sgn, "first": r, "last": r} if sgn else None
        if cur:
            out.append(cur)
        return [c for c in out if c["last"] - c["first"] + 1 >= min_len]

    min_len = max(3, int(0.02 * height))
    both_rows = (pc > 0) & (mc > 0)
    sides = {"left": np.where(both_rows, ml - pl, 0).astype(float),
             "right": np.where(both_rows, mr - pr, 0).astype(float)}
    for side, d in sides.items():
        d_off = np.where(np.abs(d) >= tol, d, 0.0)
        for run in runs(d_off, min_len):
            r0, r1 = run["first"], run["last"]
            seg = d[r0:r1 + 1]
            seg = seg[np.abs(seg) >= tol]
            size = float(np.median(np.abs(seg)))
            # + on the left means the model's edge lies inside the photo's (short); + on the right sticks out
            out_ = (run["sign"] < 0) if side == "left" else (run["sign"] > 0)
            verb = f"sticks out {_size(size, px_m)} past" if out_ else f"falls {_size(size, px_m)} short of"
            found.append({"kind": side, "rows": [int(r0), int(r1)], "px": size, "area_px": int(np.abs(seg).sum()),
                          "out": bool(out_), "where": where(r0, r1),
                          "text": f"{where(r0, r1)}: the model {verb} the photo on the image's {side}"})
    for kind, m, say in (("gap", gap_filled, "fills a gap the photo shows"),
                         ("hole", hole, "is open where the photo is solid")):
        per = m.sum(1).astype(float)
        per = np.where(per >= max(tol / 2, 2), per, 0.0)
        for run in runs(per, min_len):
            r0, r1 = run["first"], run["last"]
            area = int(m[r0:r1 + 1].sum())
            if area < min_area * P.sum():
                continue
            w = float(np.median(per[r0:r1 + 1][per[r0:r1 + 1] > 0]))
            found.append({"kind": kind, "rows": [int(r0), int(r1)], "px": w, "area_px": area, "where": where(r0, r1),
                          "text": f"{where(r0, r1)}: the model {say}, about {_size(w, px_m)} wide"})
    for b in range(bands):
        r0 = top + int(round(b * height / bands))
        r1 = top + int(round((b + 1) * height / bands))
        rep["bands"].append({"band": b, "rows": [int(r0), int(r1)], "name": where(r0, r1 - 1),
                             "photo_px": int(P[r0:r1].sum()), "model_px": int(M[r0:r1].sum()),
                             "missing_px": int(missing[r0:r1].sum()), "extra_px": int(extra[r0:r1].sum())})

    found.sort(key=lambda x: -x["area_px"])
    for i, f in enumerate(found):
        f["rank"] = i + 1
        f["area"] = _size(f["area_px"], px_m, unit_area=True)
        f["area_m2"] = None if px_m is None else f["area_px"] * px_m * px_m
    rep["hints"] = found
    cy_p, cx_p = np.argwhere(P).mean(0)
    cy_m, cx_m = np.argwhere(M).mean(0)
    rep["centre_shift_px"] = [float(cx_m - cx_p), float(cy_m - cy_p)]
    rep["centre_shift"] = (f"{_size(abs(cx_m - cx_p), px_m)} {'right' if cx_m > cx_p else 'left'}, "
                           f"{_size(abs(cy_m - cy_p), px_m)} {'down' if cy_m > cy_p else 'up'}")
    return rep


def words(rep, top=6):
    """A few lines a person (or Claude) can act on, biggest first."""
    if not rep.get("ok", True):
        return f"{rep['view']}: {rep.get('note', 'no hints')}"
    head = (f"{rep['view']}: outline overlap {rep['overlap']:.1%}; the model's middle sits "
            f"{rep['centre_shift']} of the photo's")
    if not rep["hints"]:
        return head + "; no side is off by more than the tolerance"
    lines = [head]
    for f in rep["hints"][:top]:
        lines.append(f"  {f['rank']}. {f['text']} ({f['area']})")
    more = len(rep["hints"]) - top
    if more > 0:
        lines.append(f"  ... and {more} smaller")
    return "\n".join(lines)


def across(reps, top=8):
    """The biggest hints over all views, so the worst places show first whatever the view."""
    allh = [(r["view"], f) for r in reps if r.get("ok", True) for f in r["hints"]]
    allh.sort(key=lambda t: -(t[1]["area_m2"] if t[1]["area_m2"] is not None else t[1]["area_px"]))
    return [f"{v}: {f['text']} ({f['area']})" for v, f in allh[:top]]


def picture(rep, photo, model, path, rgb=None, width=520, top=6):
    """Photo (faded) with red where only the photo is, blue where only the model is, band lines,
    and the top hints numbered where they are."""
    from PIL import Image, ImageDraw, ImageFont
    P = np.asarray(photo, bool)
    M = np.asarray(model, bool)
    H, W = P.shape
    base = np.full((H, W, 3), 245, np.uint8) if rgb is None else (np.asarray(rgb)[..., :3] * 0.35 + 165).astype(np.uint8)
    img = base.copy()
    img[P & M] = (img[P & M] * 0.5 + np.array([120, 190, 130]) * 0.5).astype(np.uint8)
    img[P & ~M] = (225, 70, 60)
    img[M & ~P] = (70, 110, 230)
    ys, xs = np.nonzero(P | M)
    pad = 20
    box = (max(0, xs.min() - pad), max(0, ys.min() - pad), min(W, xs.max() + pad + 1), min(H, ys.max() + pad + 1))
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", max(11, int(14 * (box[2] - box[0]) / width)))
    except OSError:
        font = ImageFont.load_default()
    for band in rep.get("bands", []):
        y = band["rows"][0]
        d.line([(box[0], y), (box[2], y)], fill=(150, 150, 150), width=1)
    for f in rep.get("hints", [])[:top]:
        y = (f["rows"][0] + f["rows"][1]) // 2
        row = (P | M)[min(max(y, 0), H - 1)]
        cols = np.nonzero(row)[0]
        if f["kind"] == "left" and len(cols):
            x = cols[0] - 18
        elif f["kind"] == "right" and len(cols):
            x = cols[-1] + 6
        else:
            x = (box[0] + box[2]) // 2
        x = int(min(max(x, box[0] + 2), box[2] - 16))
        d.ellipse([x - 2, y - 9, x + 16, y + 9], fill=(255, 255, 255), outline=(0, 0, 0))
        d.text((x + 3, y - 8), str(f["rank"]), fill=(0, 0, 0), font=font)
    im = im.crop(box)
    h = int(width * im.height / im.width)
    im = im.resize((width, h), Image.LANCZOS)
    import textwrap
    lines = []
    for line in words(rep, top).split("\n"):
        ind = " " * (len(line) - len(line.lstrip()) + (3 if line.lstrip()[:1].isdigit() else 0))
        lines += textwrap.wrap(line, width=max(30, width // 7), subsequent_indent=ind) or [""]
    try:
        small = ImageFont.truetype("DejaVuSans.ttf", 12)
    except OSError:
        small = ImageFont.load_default()
    out = Image.new("RGB", (width, h + 16 * len(lines) + 8), "white")
    out.paste(im, (0, 0))
    dd = ImageDraw.Draw(out)
    for i, line in enumerate(lines):
        dd.text((4, h + 4 + 16 * i), line, fill=(0, 0, 0), font=small)
    out.save(path)
    return out
