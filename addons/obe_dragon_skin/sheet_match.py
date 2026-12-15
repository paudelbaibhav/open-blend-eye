"""Sheet match (build log step 30): read a character's reference sheet so the head steps take their
colours from it instead of from numbers typed in for one dragon.

A sheet is the painting plus its layout (openblendeye/sheet_layouts/*.json): where each close-up panel
is, the flat backdrop colour, and optional colour picks, small discs on the painting named for the part
they show (horn, mouth, tooth). The layout is the one thing a person (or Claude) writes for a new sheet.

    sheet = Sheet("fire_closeup_sheet.png", "openblendeye/sheet_layouts/fire_closeup.json")
    sheet.skin_ramp()      # four skin colours, light to dark, from the head panels' main hue
    sheet.pick("horn")     # linear RGB of the horn pick, or None when the layout has no such pick

Only numpy and Pillow: runs inside Blender and outside it.
"""

import json


import numpy as np

HEAD_PANELS = ("head_front", "head_side", "head_34", "mouth_open")


def srgb_to_linear(c):
    c = np.asarray(c, float) / 255.0
    return np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)


def srgb_to_lab(rgb):
    c = srgb_to_linear(rgb)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


class Sheet:
    def __init__(self, image_path, layout_path):
        from PIL import Image

        with open(layout_path) as fh:
            self.layout = json.load(fh)
        self.img = np.array(Image.open(image_path).convert("RGB")).astype(float)
        sx = self.img.shape[1] / self.layout["size"][0]
        sy = self.img.shape[0] / self.layout["size"][1]
        self.scale = (sx, sy)
        self.panels = {p["name"]: p for p in self.layout["panels"]}

    def _box(self, b):
        sx, sy = self.scale
        return int(b[0] * sx), int(b[1] * sy), int(b[2] * sx), int(b[3] * sy)

    def subject(self, names=HEAD_PANELS):
        """sRGB pixels of the painted subject in the named panels (backdrop and label pills left out)."""
        bd = np.array(self.layout.get("backdrop", (255, 255, 255)), float)
        th = self.layout.get("sheet_thresh", 22)
        out = []
        for nm in names:
            p = self.panels.get(nm)
            if not p:
                continue
            x0, y0, x1, y1 = self._box(p["box"])
            a = self.img[y0:y1, x0:x1].copy()
            m = np.abs(a - bd).max(-1) > th
            if p.get("pill"):
                px0, py0, px1, py1 = self._box(p["pill"])
                m[max(py0 - y0, 0):py1 - y0, max(px0 - x0, 0):px1 - x0] = False
            out.append(a[m])
        return np.concatenate(out) if out else np.zeros((0, 3))

    def skin_ramp(self, names=HEAD_PANELS, quantiles=(0.92, 0.62, 0.32, 0.06)):
        """The skin's colours, light to dark: the pixels of the most common strong hue (the body
        colour, not the horns or the belly), at four lightness quantiles. Linear RGB."""
        px = self.subject(names)
        lab = srgb_to_lab(px)
        C = np.hypot(lab[:, 1], lab[:, 2])
        h = np.degrees(np.arctan2(lab[:, 2], lab[:, 1])) % 360
        strong = C > 25
        hist, edges = np.histogram(h[strong], bins=36, range=(0, 360))
        k = int(np.argmax(hist))
        centre = (edges[k] + edges[k + 1]) / 2
        near = strong & (np.abs((h - centre + 180) % 360 - 180) < 15)
        L = lab[near, 0]
        sel = px[near]
        order = np.argsort(L)
        cols = []
        for q in quantiles:
            i = order[int(q * (len(order) - 1))]
            # the median of a small lightness band around the quantile, not one pixel
            band = np.abs(L - L[i]) < 2.0
            cols.append(srgb_to_linear(np.median(sel[band], 0)))
        return cols, centre

    def pick(self, name):
        """Linear RGB at the layout's named pick ([x, y, radius] in layout pixels), or None."""
        p = self.layout.get("picks", {}).get(name)
        if not p:
            return None
        sx, sy = self.scale
        x, y, r = int(p[0] * sx), int(p[1] * sy), max(int(p[2] * sx), 0)
        a = self.img[y - r:y + r + 1, x - r:x + r + 1].reshape(-1, 3)
        return srgb_to_linear(np.median(a, 0))


def lighter(c, k):
    """Scale a linear colour's brightness, keeping its hue (k > 1 lighter, k < 1 darker)."""
    return tuple(float(min(v * k, 1.0)) for v in c)


def hue_name(deg):
    names = [(20, "pink-red"), (45, "red"), (70, "orange"), (100, "yellow"), (160, "green"), (250, "blue"), (330, "purple")]
    for lim, nm in names:
        if deg < lim:
            return nm
    return "pink-red"


if __name__ == "__main__":
    import sys

    s = Sheet(sys.argv[1], sys.argv[2])
    cols, hue = s.skin_ramp()
    print("skin hue", round(hue), hue_name(hue))
    for c in cols:
        print(" ", tuple(round(float(v), 3) for v in c))
    for nm in s.layout.get("picks", {}):
        print(nm, tuple(round(float(v), 3) for v in s.pick(nm)))

