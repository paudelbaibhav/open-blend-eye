"""Fit the dragon to its turnaround's outlines, and check it (step 19).

    python models/check_dragon.py [--example dragon_fire] [--fit N] [--quick] [--out out/dragon_fire]

Reads examples/<example>/shape.json (models/fit_dragon.py) and params.json (the knobs; dragon.P where
one is missing). Each run:

  1. scores the model's outline against every view with a solved camera (overlap = shared pixels /
     pixels in either), against the guide's own overlap as the bar (drawn views don't quite agree,
     so no one shape can match them all);
  2. with --fit N, runs N rounds of a coordinate search over the knobs in KNOBS on that score and
     saves the knobs back to params.json;
  3. writes views.png (each view: the drawing, the model's outline over it, green both / red drawing
     only / blue model only) and, unless --quick, builds the dragon in Blender as one skin with thin
     wing membranes, checks it (one piece, feet on the ground, left and right mirror images, the
     membranes thin, nothing loose) and renders gray views.
"""

import copy
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import dragon  # noqa: E402
from openblendeye import turnaround as ta  # noqa: E402

# how far a pixel must stand out from the backdrop to count as the subject (22 for the fire dragon;
# a pale, furry subject on a light backdrop needs less: the storm dragon uses 8, the backdrop's noise is about 3)
CUT_THRESH = float(os.environ.get("OBE_CUT_THRESH", "22"))

T0 = time.perf_counter()


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


# knob: (first step, low, high). Tuple knobs are named knob.i.
KNOBS = {}
# section sizes by place along the spine: neck (0-2), chest and belly (3-5), tail (6-9). Without these
# bounds the search swells the neck into a wedge that fills the space between the wings in the front
# and back views (lesson: a free outline fit cheats where parts overlap).
SEC = [(0.12, 0.30), (0.14, 0.34), (0.18, 0.42), (0.30, 0.60), (0.32, 0.62), (0.28, 0.55),
       (0.16, 0.40), (0.09, 0.26), (0.05, 0.16), (0.03, 0.09)]
for i in range(10):
    KNOBS[f"sp_z.{i}"] = (0.08, -0.5, 3.5)
    KNOBS[f"sp_a.{i}"] = (0.04, *SEC[i])
    KNOBS[f"sp_b.{i}"] = (0.04, *SEC[i])
for i in range(1, 9):
    KNOBS[f"sp_y.{i}"] = (0.08, -2.0, 3.6)
KNOBS.update({
    "belly_flat": (0.05, 0.0, 0.4),
    "head_y": (0.05, -1.4, -0.4), "head_z": (0.05, 1.8, 3.2), "head_len": (0.06, 0.8, 1.4),
    "head_pitch": (4.0, -30, 5), "head_w": (0.025, 0.14, 0.30), "head_h": (0.025, 0.14, 0.30),
    "snout_w": (0.02, 0.04, 0.3), "snout_h": (0.02, 0.04, 0.3), "jaw_h": (0.02, 0.03, 0.2),
    "frill": (0.04, 0.0, 0.4),
    "horn_len": (0.06, 0.35, 1.1), "horn_r": (0.012, 0.05, 0.12), "horn_up": (6.0, -10, 60),
    "horn_out": (6.0, -10, 70), "horn_curl": (10.0, 0, 140), "horn_x": (0.03, 0.03, 0.3),
    "spk_neck": (0.04, 0.1, 0.45), "spk_back": (0.05, 0.2, 0.7), "spk_tail": (0.03, 0.08, 0.4),
    "spk_lean": (6.0, 0, 70),
    "fl_mass": (0.03, 0.1, 0.32), "hl_mass": (0.03, 0.1, 0.42),
    "w_sag": (0.04, 0.0, 0.45), "spade_len": (0.05, 0.2, 0.9), "spade_h": (0.05, 0.15, 0.8),
})
for k in ("fl_sh", "fl_el", "fl_wr", "hl_hip", "hl_kn", "hl_ho"):
    for i in range(3):
        KNOBS[f"{k}.{i}"] = (0.05, -2, 4)
for k in ("fl_foot", "hl_foot"):
    for i in range(2):
        KNOBS[f"{k}.{i}"] = (0.05, -2, 2)
for k in ("fl_r", "hl_r"):
    for i in range(4):
        KNOBS[f"{k}.{i}"] = (0.02, 0.03, 0.5)
for k in ("w_sh", "w_el", "w_kn", "w_t1", "w_t2", "w_t3", "w_t4", "w_root"):
    for i in range(3):
        KNOBS[f"{k}.{i}"] = (0.08, -1, 4)


def get(P, k):
    n, *i = k.split(".")
    return P[n][int(i[0])] if i else P[n]


def put(P, k, v):
    n, *i = k.split(".")
    if not i:
        P[n] = v
    else:
        lst = list(P[n])
        lst[int(i[0])] = v
        P[n] = type(P[n])(lst) if isinstance(P[n], tuple) else lst


FIRE = os.path.join(ROOT, "examples", "dragon_fire", "params.json")
STORM = os.path.join(ROOT, "examples", "dragon_storm", "params.json")


def load_params(path):
    """The knobs: the example's own params.json, or for a new dragon the first dragon of its kind's
    fitted knobs as the start (the fire dragon's for a winged one, the storm dragon's for a long one),
    so a second dragon begins from the first one's fixed state, over the template's P."""
    P = copy.deepcopy(T.P)
    first = FIRE if T is dragon else STORM
    if not os.path.exists(path) and os.path.exists(first):
        path = first
    if os.path.exists(path):
        for k, v in json.load(open(path)).items():
            if k in P:
                P[k] = tuple(v) if isinstance(P[k], tuple) else v
    return P


def save_params(P, path):
    json.dump({k: (list(v) if isinstance(v, tuple) else v) for k, v in P.items()}, open(path, "w"), indent=1)


# ----------------------------------------------------------------------------- outlines

class Outlines:
    """The drawings' cut-outs and solved cameras, and the model's outline in each.
    scale < 1 compares at a smaller size (faster, for the fit)."""

    def __init__(self, shape, views, scale=1.0, check=()):
        self.shape = shape
        self.o = np.array(shape["origin"])
        self.R = np.array(shape["axes"])
        self.k = scale
        W, H = shape["size"]
        self.full = (W, H)
        self.size = (int(round(W * scale)), int(round(H * scale)))
        self.used = list(shape["used"])
        self.check = [n for n in check if n in shape["cams"] and n not in self.used]
        self.rgb = {v.name: v.rgb for v in views}
        self.masks = {}
        for v in views:
            m = v.mask
            if scale != 1.0:
                m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize(self.size, Image.BILINEAR)) > 127
            self.masks[v.name] = m

    def px(self, view, pts):
        cam = np.array(self.shape["cams"][view])
        W = np.asarray(pts, float) @ self.R + self.o
        return ta.project_np(cam, self.shape["lens"], self.full, W, True)[0] * self.k

    # parts the cut-outs can't see: the storm dragon's whiskers are a few pixels thin and stand apart
    # from the body, so the cut keeps them out of every drawing; scoring them would only count against them
    UNSEEN = ("Whisker",)

    @classmethod
    def tris(cls, parts):
        out = []
        for name, (V, F) in parts.items():
            if name.startswith(cls.UNSEEN):
                continue
            V = np.asarray(V)
            idx = [(f[0], f[k], f[k + 1]) for f in F for k in range(1, len(f) - 1)]
            out.append(V[np.array(idx)])
        return np.concatenate(out)

    def silhouette(self, view, tris):
        px = self.px(view, tris.reshape(-1, 3)).reshape(-1, 3, 2)
        img = Image.new("L", self.size, 0)
        d = ImageDraw.Draw(img)
        for t in px.tolist():
            d.polygon([tuple(t[0]), tuple(t[1]), tuple(t[2])], fill=255)
        return np.asarray(img) > 127

    def focus(self, names, pad=0.5):
        """Score only inside a box round these landmarks in every view (a close-up fit of one part:
        the head and horns are a few hundred pixels of a view, too few to steer the whole fit)."""
        self.boxes = {}
        lm = self.shape["landmarks"]
        for v in self.used + self.check:
            pts = [lm[n] for n in names if n in lm]
            xy = self.px(v, np.array(pts))
            lo, hi = xy.min(0), xy.max(0)
            r = (hi - lo).max() * pad + 12 * self.k
            self.boxes[v] = (int(max(0, lo[0] - r)), int(max(0, lo[1] - r)),
                             int(min(self.size[0], hi[0] + r)), int(min(self.size[1], hi[1] + r)))

    def score(self, parts, views=None):
        tris = self.tris(parts)
        out = {}
        boxes = getattr(self, "boxes", None)
        for v in views or (self.used + self.check):
            m, p = self.silhouette(v, tris), self.masks[v]
            if boxes:
                x0, y0, x1, y1 = boxes[v]
                m, p = m[y0:y1, x0:x1], p[y0:y1, x0:x1]
            out[v] = {"overlap": float((m & p).sum() / max(1, (m | p).sum())),
                      "photo_missed": float((p & ~m).sum() / max(1, p.sum())),
                      "model_extra": float((m & ~p).sum() / max(1, m.sum())), "mask": m}
        return out

    def mean(self, sc):
        o = [sc[v]["overlap"] for v in self.used]
        return float(np.mean(o)), float(np.min(o))


def shape_penalty(P):
    if T is not dragon:
        return T.penalty(P, get)
    return _winged_penalty(P)


def _winged_penalty(P):
    """Keeps the fit a dragon: the spine's height and sections change smoothly (no kinks or bulges
    made only to fill an outline), the tail tapers, and no knob strays far from the template unless the
    outlines clearly ask for it."""
    pen = 0.0
    for k in ("sp_z", "sp_a", "sp_b", "sp_y"):
        v = np.asarray(P[k], float)
        pen += 0.6 * float(np.sum(np.diff(v, 2) ** 2))
    for k in ("sp_a", "sp_b"):
        v = np.asarray(P[k], float)[4:]
        pen += 2.0 * float(np.sum(np.clip(np.diff(v), 0, None) ** 2))   # tail grows thinner
    for k, (st, lo, hi) in KNOBS.items():
        d = (get(P, k) - get(dragon.P, k)) / (3 * st)
        pen += 0.0004 * d * d
    return pen


def fit(P, outl, rounds=1, keys=None, log=print, fine=False):
    keys = keys or list(KNOBS)

    def obj():
        sc = outl.score(T.build(P, fine=fine))
        mo, mn = outl.mean(sc)
        return mo + 0.25 * mn - shape_penalty(P)

    best = obj()
    log(f"fit start {best:.4f}")
    for rnd in range(rounds):
        for k in keys:
            st, lo, hi = KNOBS[k]
            st = st * 0.6 ** rnd
            for sgn in (1, -1):
                v0 = get(P, k)
                v = min(hi, max(lo, v0 + sgn * st))
                if v == v0:
                    continue
                put(P, k, v)
                s = obj()
                if s > best + 1e-4:
                    best = s
                    while True:
                        v2 = min(hi, max(lo, v + sgn * st))
                        if v2 == v:
                            break
                        put(P, k, v2)
                        s = obj()
                        if s > best + 1e-4:
                            best, v = s, v2
                        else:
                            put(P, k, v)
                            break
                    log(f"  round {rnd + 1}: {k} {v0:.4g} -> {v:.4g}, score {best:.4f}")
                    break
                put(P, k, v0)
        log(f"fit round {rnd + 1} done, score {best:.4f}, {time.perf_counter() - T0:.0f} s")
    return P


def views_sheet(outl, sc, path, shape, title, w=300, cols=4):
    """Each view: the drawing, the model's outline (green both, red drawing only, blue model only)."""
    names = outl.used + outl.check
    tiles = []
    for n in names:
        p, m = outl.masks[n], sc[n]["mask"]
        ys, xs = np.nonzero(p | m)
        y0, y1 = max(0, ys.min() - 10), min(p.shape[0], ys.max() + 10)
        x0, x1 = max(0, xs.min() - 10), min(p.shape[1], xs.max() + 10)
        col = np.full(p.shape + (3,), 235, np.uint8)
        col[p & m] = (90, 180, 90)
        col[p & ~m] = (220, 60, 60)
        col[m & ~p] = (70, 110, 230)
        rgb = outl.rgb[n]
        if rgb.shape[:2] != p.shape:
            rgb = np.asarray(Image.fromarray(rgb).resize(outl.size))
        pair = np.concatenate([rgb[y0:y1, x0:x1], col[y0:y1, x0:x1]], 0)
        im = Image.fromarray(pair)
        im = im.resize((w, int(im.height * w / im.width)))
        canvas = Image.new("RGB", (w, im.height + 30), (255, 255, 255))
        canvas.paste(im, (0, 30))
        d = ImageDraw.Draw(canvas)
        bar = shape["guide_overlap"].get(n)
        tag = " (check only)" if n in outl.check else ""
        d.text((4, 2), f"{n}{tag}  overlap {sc[n]['overlap']:.1%}", fill=(0, 0, 0))
        d.text((4, 15), f"guide {bar:.1%}" if bar else "", fill=(90, 90, 90))
        tiles.append(canvas)
    rows = [tiles[i:i + cols] for i in range(0, len(tiles), cols)]
    H = sum(max(t.height for t in r) for r in rows) + 30
    sheet = Image.new("RGB", (w * cols, H), (255, 255, 255))
    ImageDraw.Draw(sheet).text((6, 8), title, fill=(0, 0, 0))
    y = 30
    for r in rows:
        for j, t in enumerate(r):
            sheet.paste(t, (j * w, y))
        y += max(t.height for t in r)
    sheet.save(path)


# groups of knobs moved together: a coordinate search can't move a whole wing or leg at once, and the
# outline score has many shallow local tops (one knob alone makes a part worse before the group helps)
WING_PTS = ("w_sh", "w_el", "w_kn", "w_t1", "w_t2", "w_t3", "w_t4", "w_root")
GROUPS = {
    "wing_y": ([f"{k}.1" for k in WING_PTS], 0.15), "wing_z": ([f"{k}.2" for k in WING_PTS], 0.12),
    "wing_x": ([f"{k}.0" for k in WING_PTS], 0.10),
    "wing_tips_y": ([f"{k}.1" for k in ("w_t1", "w_t2", "w_t3", "w_t4")], 0.2),
    "wing_tips_z": ([f"{k}.2" for k in ("w_t1", "w_t2", "w_t3", "w_t4")], 0.2),
    "wing_tips_x": ([f"{k}.0" for k in ("w_t1", "w_t2", "w_t3", "w_t4")], 0.15),
    "front_leg_y": (["fl_sh.1", "fl_el.1", "fl_wr.1", "fl_foot.1"], 0.10),
    "hind_leg_y": (["hl_hip.1", "hl_kn.1", "hl_ho.1", "hl_foot.1"], 0.10),
    "front_leg_x": (["fl_sh.0", "fl_el.0", "fl_wr.0", "fl_foot.0"], 0.06),
    "hind_leg_x": (["hl_hip.0", "hl_kn.0", "hl_ho.0", "hl_foot.0"], 0.06),
    "neck_y": ([f"sp_y.{i}" for i in (1, 2, 3)], 0.10), "chest_y": ([f"sp_y.{i}" for i in (2, 3, 4)], 0.10),
    "head_yz": (["head_y", "head_z"], 0.08),
    "torso_z": ([f"sp_z.{i}" for i in (3, 4, 5)], 0.08), "tail_z": ([f"sp_z.{i}" for i in (6, 7, 8, 9)], 0.06),
    "torso_ab": ([f"sp_{c}.{i}" for c in "ab" for i in (3, 4, 5)], 0.04),
    "neck_ab": ([f"sp_{c}.{i}" for c in "ab" for i in (0, 1, 2)], 0.03),
}


# the template in use: models/dragon.py (winged) by default; use_kind("long") switches the build, the
# knobs, the groups and the shape penalty to models/long_dragon.py (shape.json's "kind" says which)
T = dragon


def use_kind(kind):
    global T, KNOBS, GROUPS
    if kind == "long":
        import long_dragon
        T, KNOBS, GROUPS = long_dragon, long_dragon.KNOBS, long_dragon.GROUPS
    elif kind != "winged":
        raise SystemExit(f"unknown dragon kind {kind!r} (winged or long)")


def clampk(k, v):
    st, lo, hi = KNOBS[k]
    return min(hi, max(lo, v))


def fit_groups(P, outl, n=200, seed=1, log=print, fine=False):
    """Random group moves (a whole wing, a leg, the neck...), each kept only if the score rises."""
    rng = np.random.default_rng(seed)

    def obj():
        sc = outl.score(T.build(P, fine=fine))
        mo, mn = outl.mean(sc)
        return mo + 0.25 * mn - shape_penalty(P)

    best = obj()
    names = list(GROUPS)
    log(f"group search start {best:.4f}")
    for it in range(n):
        g = names[rng.integers(len(names))]
        keys, st = GROUPS[g]
        d = rng.normal() * st * (0.5 + rng.random())
        old = {k: get(P, k) for k in keys}
        for k in keys:
            put(P, k, clampk(k, old[k] + d))
        s = obj()
        if s > best + 1e-4:
            best = s
            log(f"  {it}: {g} {d:+.3f}, score {best:.4f}")
        else:
            for k in keys:
                put(P, k, old[k])
    log(f"group search done, score {best:.4f}, {time.perf_counter() - T0:.0f} s")
    return P


def main():
    ex = os.path.join(ROOT, "examples", arg("--example", "dragon_fire"))
    out = arg("--out", os.path.join(ROOT, "out", "dragon_fire"))
    os.makedirs(out, exist_ok=True)
    shape = json.load(open(os.path.join(ex, "shape.json")))
    use_kind(shape.get("kind", "winged"))
    T.use_shape(shape)
    params = os.path.join(ex, "params.json")
    P = load_params(params)
    import glob
    photos = arg("--photos", os.environ.get("OBE_DRAGON_PHOTOS", "/mnt/project-files/open-blend-eye/dragon_fire/views"))
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    names = [os.path.basename(p)[:7] for p in paths]
    views = ta.load_views(paths, None, names=names, key=lambda rgb: ta.cut_out(rgb, thresh=CUT_THRESH))
    check = [n for n in shape["cams"] if n not in shape["used"]]
    nfit = int(arg("--fit", "0"))
    if nfit:
        full = "--full" in sys.argv     # fit on the full-size outlines and the fine build (slower, no proxy)
        small = Outlines(shape, views, scale=1.0 if full else 0.5, check=check)
        keys = arg("--keys", "")
        keys = [k for k in KNOBS if any(k.startswith(p) for p in keys.split(","))] if keys else None
        if arg("--focus", ""):
            small.focus(arg("--focus", "").split(","))
        fit(P, small, rounds=nfit, keys=keys, fine=full)
        save_params(P, params)
    ngroup = int(arg("--groups", "0"))
    if ngroup:
        full = "--full" in sys.argv
        small = Outlines(shape, views, scale=1.0 if full else 0.5, check=check)
        fit_groups(P, small, n=ngroup, seed=int(arg("--seed", "1")), fine=full)
        save_params(P, params)
    outl = Outlines(shape, views, scale=1.0, check=check)
    sc = outl.score(T.build(P, fine=True))
    mo, mn = outl.mean(sc)
    gm, gw = shape["guide_mean"], shape["guide_worst"]
    line = (f"outline match {mo:.1%} over {len(outl.used)} views (worst {mn:.1%}); "
            f"guide {gm:.1%} (worst {gw:.1%})")
    print(line)
    for n in outl.used + outl.check:
        print(f"  {n}: {sc[n]['overlap']:.1%} (guide {shape['guide_overlap'][n]:.1%})"
              f"{'  check only' if n in outl.check else ''}")
    views_sheet(outl, sc, os.path.join(out, "views.png"), shape, ("Gray fire dragon: " if T is dragon else "Gray storm dragon: ") + line)
    json.dump({"mean": mo, "worst": mn, "per_view": {n: sc[n]["overlap"] for n in sc}},
              open(os.path.join(out, "outline.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
