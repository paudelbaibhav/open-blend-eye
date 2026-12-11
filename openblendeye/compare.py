"""Before and after: what changed between two frames (or two versions) seen by the eye.

Both sides must come from one layout run, so the cameras and grid are the same:
    python -m openblendeye.layout --blend scene.blend --frame 1 24 --out out
    python -m openblendeye.compare out/views/0001 out/views/0024 --out out/diff/0001_0024

For every view it writes a difference image (red = only before, green = only after,
dark grey = both, arrow = how the shape's centre moved), plus diff.json and diff_report.txt
with the move in metres from the pixels and, as a check, from the scene data.
"""

import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from openblendeye.grid import draw_grid  # noqa: E402

BEFORE_ONLY = (215, 60, 50, 255)
AFTER_ONLY = (40, 165, 70, 255)
BOTH = (95, 95, 95, 255)
ARROW = (20, 20, 20, 255)
AXES = "XYZ"
# Turning in an image plane, as a turn about a world axis: (axis, sign).
VIEW_TURN_AXIS = {"top": ("Z", +1), "front": ("Y", -1), "side": ("X", +1)}


def load(folder):
    with open(os.path.join(folder, "layout.json")) as fh:
        lay = json.load(fh)
    masks = {}
    for name, v in lay["views"].items():
        m = Image.open(os.path.join(folder, v["mask"]))
        masks[name] = np.asarray(m.convert("L")).astype(np.float64) / 255.0
    return lay, masks


def same_framing(a, b):
    for name, va in a["views"].items():
        vb = b["views"].get(name)
        if vb is None:
            return False
        for key in ("camera_location", "camera_rotation_deg", "resolution"):
            if va.get(key) != vb.get(key):
                return False
        if va.get("ortho_scale") != vb.get("ortho_scale") or va.get("lens_mm") != vb.get("lens_mm"):
            return False
    return True


def centre(mask):
    total = mask.sum()
    ys, xs = np.indices(mask.shape)
    return (mask * (xs + 0.5)).sum() / total, (mask * (ys + 0.5)).sum() / total


def turn_angle(mask):
    """In-image turn of the shape, counter-clockwise, in (-45, 45] degrees.

    Finds the angle whose bounding rectangle is smallest. For a square or rectangle seen
    straight on, that is its turn; it can't tell turns 90 degrees apart.
    """
    ys, xs = np.nonzero(mask > 0.5)
    pts = np.stack([xs + 0.5, -(ys + 0.5)], axis=1)  # y up, so counter-clockwise is positive
    pts -= pts.mean(axis=0)

    def area(deg):
        t = math.radians(deg)
        c, s = math.cos(t), math.sin(t)
        u = pts[:, 0] * c + pts[:, 1] * s
        v = -pts[:, 0] * s + pts[:, 1] * c
        return (u.max() - u.min()) * (v.max() - v.min())

    coarse = min(np.arange(-45, 45, 1.0), key=area)
    fine = min(np.arange(coarse - 1, coarse + 1.001, 0.05), key=area)
    a = ((fine + 45) % 90) - 45
    return 45.0 if a == -45 else float(a)


def diff_image(ma, mb):
    a = ma > 0.5
    b = mb > 0.5
    img = np.zeros(ma.shape + (4,), dtype=np.uint8)
    img[a & ~b] = BEFORE_ONLY
    img[b & ~a] = AFTER_ONLY
    img[a & b] = BOTH
    return Image.fromarray(img, "RGBA")


def draw_arrow(img, p0, p1):
    d = ImageDraw.Draw(img)
    d.line([p0, p1], fill=ARROW, width=2)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    for side in (-1, 1):
        a = ang + math.pi + side * 0.45
        d.line([p1, (p1[0] + 10 * math.cos(a), p1[1] + 10 * math.sin(a))], fill=ARROW, width=2)
    for p in (p0,):
        d.ellipse([p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3], outline=ARROW, width=2)


def fmt(x, nd=3):
    s = f"{x:+.{nd}f}"
    return "0" if float(s) == 0 else s


def compare(dir_a, dir_b, out_dir):
    a, masks_a = load(dir_a)
    b, masks_b = load(dir_b)
    if not same_framing(a, b):
        raise SystemExit("The two folders use different cameras or grids. Render both frames in one run.")
    os.makedirs(out_dir, exist_ok=True)
    label = f"frame {a['frame']} -> {b['frame']}"
    result = {"before": {"frame": a["frame"], "folder": dir_a}, "after": {"frame": b["frame"], "folder": dir_b},
              "views": {}, "seen_move": {}, "seen_turn_deg": {}, "data_move": {}}

    for name, va in a["views"].items():
        ma, mb = masks_a[name], masks_b[name]
        changed = int(((ma > 0.5) != (mb > 0.5)).sum())
        entry = {"changed_pixels": changed, "changed_percent": round(100.0 * changed / ma.size, 3)}
        img = diff_image(ma, mb)
        if ma.sum() > 0 and mb.sum() > 0:
            (xa, ya), (xb, yb) = centre(ma), centre(mb)
            draw_arrow(img, (xa, ya), (xb, yb))
            entry["centre_px_before"] = [round(xa, 2), round(ya, 2)]
            entry["centre_px_after"] = [round(xb, 2), round(yb, 2)]
            entry["shift_px"] = [round(xb - xa, 2), round(yb - ya, 2)]
            ta, tb = turn_angle(ma), turn_angle(mb)
            entry["turn_in_image_deg"] = round(((tb - ta + 45) % 90) - 45, 2)
            if va["type"] == "ORTHO":
                upp = va["units_per_pixel"]
                h, v = va["image_right"][1], va["image_up"][1]
                entry["move"] = {h: round((xb - xa) * upp, 4), v: round(-(yb - ya) * upp, 4)}
                entry["accuracy_units"] = upp
                for ax, val in entry["move"].items():
                    result["seen_move"].setdefault(ax, {})[name] = val
                axis, sign = VIEW_TURN_AXIS[name]
                result["seen_turn_deg"][axis] = round(sign * entry["turn_in_image_deg"], 2)
        result["views"][name] = entry
        grid = va["grid"]
        cell = grid["cell_px"]
        if va["type"] == "ORTHO":
            step, n = grid["cell_units"], grid["columns"]
            h_ticks = [f"{grid['left'] + i * step:g}" for i in range(n + 1)]
            v_ticks = [f"{grid['top'] - i * step:g}" for i in range(n + 1)]
        else:
            h_ticks = [str(i * cell) for i in range(va["resolution"][0] // cell + 1)]
            v_ticks = [str(i * cell) for i in range(va["resolution"][1] // cell + 1)]
        title = f"DIFF {name.upper()}  {label}  red=before green=after"
        draw_grid(img, cell, title, h_ticks, v_ticks).save(os.path.join(out_dir, f"{name}.png"), optimize=True)

    # Average each axis over the views that see it.
    result["seen_move_average"] = {ax: round(sum(v.values()) / len(v), 4) for ax, v in result["seen_move"].items()}

    # The same move from the scene data, as a check.
    for obj, oa in a["objects"].items():
        ob = b["objects"].get(obj)
        if not ob:
            result["data_move"][obj] = "gone"
            continue
        move = [round(y - x, 6) for x, y in zip(oa["location"], ob["location"])]
        turn = [round(y - x, 4) for x, y in zip(oa["rotation_deg"], ob["rotation_deg"])]
        result["data_move"][obj] = {"move": move, "distance": round(math.dist(oa["location"], ob["location"]), 6),
                                    "turn_deg": turn}
    for obj in b["objects"]:
        if obj not in a["objects"]:
            result["data_move"][obj] = "new"

    with open(os.path.join(out_dir, "diff.json"), "w") as fh:
        json.dump(result, fh, indent=2)

    sm = result["seen_move_average"]
    dist = math.sqrt(sum(v * v for v in sm.values()))
    lines = [f"OpenBlendEye before/after, {label}", "",
             "Seen in the images (from pixels):",
             "  moved " + ", ".join(f"{ax} {fmt(sm[ax])} m" for ax in AXES if ax in sm) + f" (distance {dist:.3f} m)",
             "  turned " + ", ".join(f"about {ax} {fmt(result['seen_turn_deg'][ax], 1)} deg"
                                     for ax in "XYZ" if ax in result["seen_turn_deg"])
             + " (a square shape can't show turns 90 deg apart)"]
    for name, e in result["views"].items():
        if "move" in e:
            mv = ", ".join(f"{k} {fmt(v)}" for k, v in e["move"].items())
            lines.append(f"  {name}: {mv} m, turn in image {fmt(e['turn_in_image_deg'], 1)} deg, "
                         f"{e['changed_percent']}% of pixels changed, +-{e['accuracy_units']:.3f} m per edge")
        elif "shift_px" in e:
            lines.append(f"  {name}: shape centre shifted x {fmt(e['shift_px'][0], 1)} px, "
                         f"y {fmt(e['shift_px'][1], 1)} px, {e['changed_percent']}% of pixels changed")
    lines += ["", "From the scene data (check):"]
    for obj, d in result["data_move"].items():
        if isinstance(d, str):
            lines.append(f"  {obj}: {d}")
        else:
            lines.append(f"  {obj}: moved " + ", ".join(f"{ax} {fmt(v)} m" for ax, v in zip(AXES, d["move"]))
                         + f" (distance {d['distance']:.3f} m), turned "
                         + ", ".join(f"{ax} {fmt(v, 1)}" for ax, v in zip(AXES, d["turn_deg"])) + " deg")
    with open(os.path.join(out_dir, "diff_report.txt"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return result


def main():
    p = argparse.ArgumentParser(description="Compare two eye outputs from the same layout run.")
    p.add_argument("before")
    p.add_argument("after")
    p.add_argument("--out", required=True)
    args = p.parse_args()
    compare(args.before, args.after, args.out)


if __name__ == "__main__":
    main()
