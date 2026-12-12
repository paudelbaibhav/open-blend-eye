"""Build the gray lion, hold it against all the photos and run the eye's checks.

    python models/check_lion.py [--example lion|lion_gen] [--out out/lion_check] [--fit [rounds]] [--params ...]

--example lion_gen checks the lion built from Baibhav's generated turnaround sheet instead
(examples/lion_gen, models/fit_lion_gen.py): the same checks on plain ground (no stone block, no
plate to leave out), against the 9 views of its guide shape, with turn_06, turn_07 and turn_11
(flagged by the eye) as checks only, and its own knob limits (a taller lion with longer legs).

What it checks
- Outline match per photo: the model is projected through each photo's solved camera (from the
  360 eye) and its filled outline compared with the lion's cut-out in that photo (overlap =
  shared / either). The stone block and the bronze ground plate are not part of the lion, so in
  every photo the area they cover (the block from its marked corners, the plate from its height
  read off the carved shape) is left out of both outlines before they are compared. The 14 photos
  the eye used count; turn_07 (flagged by the eye) is shown as a check only.
- Pokes: every pair of parts, touching or poking through (openblendeye/collide). The legs, the
  tail and the eyes grow out of the body and must touch it; the legs must not poke each other
  (the front pair stands close together) and the tail must not poke a hind leg.
- Paws on the plate: every paw's sole must touch the plate's top (closest point within 0.5 mm)
  and none may sink into it more than 0.5 mm.
- Left/right symmetry of the legs, built square on the lion's midline. The head is turned to the
  lion's right and the tail hangs a little off the middle in the photos; those are reported.
- Size: nose tip to the root of the tail along the spine is set to 1.95 m (a big adult male
  lion; the source gives no size); the other sizes, and the pedestal's at that scale, are
  reported.

--fit pushes the shape numbers in lion.P (one at a time, both ways, smaller steps each round)
to raise the mean outline overlap of the 14 used photos, within limits a lion allows, and saves
them to examples/lion/params.json.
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

import lion  # noqa: E402
from openblendeye import turnaround as ta  # noqa: E402

T0 = time.perf_counter()
EXAMPLE = "lion"
PARAMS = os.path.join(ROOT, "examples", "lion", "params.json")
SIZE = (705, 699)
CHECK = ("turn_07",)
LOADER = "fit_lion"
PREFIX = "lion"
WORD = "photos"
TITLE = "Gray lion"
MATCH_MEAN, MATCH_MIN = 0.85, 0.75
TOUCH_MM, SINK_MM = 0.5, 0.5

# knob: (first step, low, high). Limits keep it a lion.
KNOBS = {
    "pull_top": (0.003, -0.01, 0.03), "pull_side": (0.003, -0.01, 0.03), "pull_bot": (0.003, -0.01, 0.03),
    "pull_top2": (0.003, -0.01, 0.03), "pull_side2": (0.003, -0.01, 0.03), "pull_bot2": (0.003, -0.01, 0.03),
    "head_c.0": (0.005, -0.04, 0.02), "head_c.1": (0.005, -0.32, -0.26), "head_c.2": (0.005, 0.29, 0.34),
    "head_yaw": (4, -35, 15), "head_pitch": (4, -10, 25),
    "skull_f": (0.004, 0.03, 0.058), "skull_b": (0.004, 0.03, 0.055), "skull_w": (0.004, 0.03, 0.055),
    "skull_t": (0.004, 0.028, 0.05), "skull_d": (0.004, 0.025, 0.05),
    "muz_f": (0.004, 0.02, 0.05), "muz_d": (0.004, 0.005, 0.03), "muz_len": (0.004, 0.018, 0.038),
    "muz_w": (0.003, 0.018, 0.034), "muz_h": (0.003, 0.016, 0.032),
    "chin_d": (0.004, 0.03, 0.055), "chin_w": (0.003, 0.012, 0.028), "face_pull": (0.004, 0.0, 0.04),
    "fore_x0": (0.004, -0.03, 0.02), "fore_dx": (0.003, 0.016, 0.04), "fore_y": (0.005, -0.17, -0.11),
    "elbow.0": (0.005, -0.15, -0.08), "elbow.1": (0.006, 0.12, 0.20), "wrist.0": (0.005, -0.15, -0.10),
    "wrist.1": (0.006, 0.065, 0.11), "fore_r": (0.002, 0.014, 0.03),
    "hind_x0": (0.004, -0.03, 0.02), "hind_dx": (0.003, 0.016, 0.04), "hind_y": (0.005, 0.12, 0.19),
    "knee.0": (0.006, 0.05, 0.15), "knee.1": (0.006, 0.12, 0.19), "hock.0": (0.005, 0.16, 0.22),
    "hock.1": (0.006, 0.07, 0.12), "hind_r": (0.002, 0.013, 0.028), "haunch": (0.004, 0.035, 0.065),
    "paw_len": (0.003, 0.016, 0.034), "paw_w": (0.002, 0.012, 0.026), "paw_h": (0.002, 0.010, 0.022),
    "tail_x": (0.005, -0.04, 0.03), "tail_root.0": (0.006, 0.16, 0.21), "tail_root.1": (0.006, 0.21, 0.27),
    "tail_hang.0": (0.006, 0.19, 0.26), "tail_hang.1": (0.006, 0.20, 0.27), "tail_hang.2": (0.006, 0.20, 0.27),
    "tuft.0": (0.006, 0.23, 0.29), "tuft.1": (0.005, 0.035, 0.07), "tail_r": (0.001, 0.005, 0.012),
    "tuft_r": (0.002, 0.007, 0.018),
}


# the lion from the generated sheet: a taller lion on longer legs, the paws further apart, a bigger
# head; the same knobs with limits around its own numbers, and the leg tops as knobs too
KNOBS_GEN = dict(KNOBS)
KNOBS_GEN.update({
    "pull_top": (0.003, -0.01, 0.05), "pull_side": (0.003, -0.01, 0.05), "pull_bot": (0.003, -0.01, 0.05),
    "pull_top2": (0.003, -0.01, 0.05), "pull_side2": (0.003, -0.01, 0.05), "pull_bot2": (0.003, -0.01, 0.05),
    "head_c.0": (0.005, -0.06, 0.01), "head_c.1": (0.005, -0.29, -0.21), "head_c.2": (0.005, 0.31, 0.40),
    "head_yaw": (4, -30, 20), "head_pitch": (4, -10, 30),
    "skull_f": (0.004, 0.035, 0.075), "skull_b": (0.004, 0.035, 0.075), "skull_w": (0.004, 0.035, 0.075),
    "skull_t": (0.004, 0.032, 0.068), "skull_d": (0.004, 0.03, 0.065),
    "muz_f": (0.004, 0.025, 0.065), "muz_d": (0.004, 0.006, 0.04), "muz_len": (0.004, 0.022, 0.05),
    "muz_w": (0.003, 0.022, 0.045), "muz_h": (0.003, 0.02, 0.042),
    "chin_d": (0.004, 0.035, 0.07), "chin_w": (0.003, 0.016, 0.036), "face_pull": (0.004, 0.0, 0.05),
    "fore_x0": (0.004, -0.03, 0.03), "fore_dx": (0.003, 0.040, 0.060), "fore_y": (0.005, -0.18, -0.11),
    "elbow.0": (0.005, -0.16, -0.08), "elbow.1": (0.006, 0.12, 0.23), "wrist.0": (0.005, -0.17, -0.10),
    "wrist.1": (0.006, 0.04, 0.11), "fore_r": (0.002, 0.016, 0.030), "fore_top": (0.006, 0.24, 0.33),
    "hind_x0": (0.004, -0.03, 0.03), "hind_dx": (0.003, 0.060, 0.080), "hind_y": (0.005, 0.12, 0.19),
    "knee.0": (0.006, 0.05, 0.15), "knee.1": (0.006, 0.13, 0.23), "hock.0": (0.005, 0.15, 0.23),
    "hock.1": (0.006, 0.05, 0.13), "hind_r": (0.002, 0.016, 0.034), "haunch": (0.004, 0.04, 0.08),
    "hind_top.0": (0.006, 0.09, 0.16), "hind_top.1": (0.006, 0.22, 0.27),
    "paw_len": (0.003, 0.02, 0.04), "paw_w": (0.002, 0.014, 0.03), "paw_h": (0.002, 0.012, 0.026),
    "tail_x": (0.005, -0.04, 0.04), "tail_root.0": (0.006, 0.17, 0.23), "tail_root.1": (0.006, 0.24, 0.32),
    "tail_hang.0": (0.006, 0.19, 0.27), "tail_hang.1": (0.006, 0.2, 0.29), "tail_hang.2": (0.006, 0.2, 0.30),
    "tuft.0": (0.006, 0.23, 0.33), "tuft.1": (0.005, 0.04, 0.12), "tail_r": (0.001, 0.006, 0.014),
    "tuft_r": (0.002, 0.008, 0.022),
    "k_side": (0.03, 0.6, 1.15), "k_back": (0.03, 0.6, 1.15), "k_belly": (0.03, 0.6, 1.15),
    "k_side2": (0.03, 0.6, 1.15), "k_back2": (0.03, 0.6, 1.15), "k_belly2": (0.03, 0.6, 1.15),
    "rump_ext": (0.005, 0.01, 0.06),
})


def configure(example):
    """Switch every setting to one example: "lion" (the bronze, the default) or "lion_gen"."""
    global EXAMPLE, PARAMS, SIZE, CHECK, LOADER, PREFIX, WORD, TITLE, KNOBS
    EXAMPLE = example
    lion.use(example)
    PARAMS = os.path.join(ROOT, "examples", example, "params.json")
    if example == "lion_gen":
        SIZE, CHECK, LOADER, PREFIX, WORD = (760, 480), ("turn_06", "turn_07", "turn_11"), "fit_lion_gen", "lion_gen", "views"
        TITLE, KNOBS = "Gray lion from the generated sheet", KNOBS_GEN


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv and sys.argv.index(name) + 1 < len(sys.argv) \
        and not sys.argv[sys.argv.index(name) + 1].startswith("--") else default


def knob_keys():
    return {k.split(".")[0] for k in KNOBS}


def load_params(path=None):
    """lion.P with the saved numbers on top: the knobs, and (for an example that keeps its own
    starting numbers, like lion_gen) any other number of lion.P it saved."""
    path = path or PARAMS
    P = copy.deepcopy(lion.P)
    if path and os.path.exists(path):
        saved = json.load(open(path))["P"]
        keep = knob_keys() if EXAMPLE == "lion" else set(lion.P)
        P.update({k: (tuple(v) if isinstance(v, list) else v) for k, v in saved.items() if k in keep})
    return P


# ----------------------------------------------------------------------------- outlines

def hull2d(pts):
    """Convex hull of 2D points, counter-clockwise."""
    p = sorted(map(tuple, np.asarray(pts, float)))
    if len(p) < 3:
        return p

    def half(seq):
        h = []
        for q in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(q)
        return h
    lo, up = half(p), half(reversed(p))
    return lo[:-1] + up[:-1]


class Outlines:
    """The photos' cut-outs and solved cameras, the pedestal's area in each, and the model's
    outline in each. scale < 1 compares at a smaller size (faster, for the fit)."""

    def __init__(self, shape, views, scale=1.0):
        self.shape = shape
        self.o = np.array(shape["origin"])
        self.R = np.array(shape["axes"])
        self.k = scale
        self.size = (int(round(SIZE[0] * scale)), int(round(SIZE[1] * scale)))
        self.paths = {v.name: v.path for v in views}
        self.used = list(shape["used"])
        self.check = [n for n in CHECK if n in shape["cams"]]
        self.full_masks = {v.name: v.mask for v in views}
        self.ped = {n: self.pedestal(n) for n in self.used + self.check}
        self.masks = {}
        for v in views:
            m = v.mask
            if scale != 1.0:
                m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize(self.size, Image.BILINEAR)) > 127
            self.masks[v.name] = m

    def px(self, view, pts):
        cam = np.array(self.shape["cams"][view])
        W = np.asarray(pts, float) @ self.R + self.o
        return ta.project_np(cam, self.shape["lens"], SIZE, W, True)[0] * self.k

    def pedestal(self, view):
        """Area of the stone block and the bronze plate in a photo, as a mask (empty on plain
        ground)."""
        sh = self.shape
        img = Image.new("L", self.size, 0)
        if sh.get("block") is None:
            return np.asarray(img) > 127
        d = ImageDraw.Draw(img)
        # the block from its marked corners, a little larger all round and carried on below its
        # foot (the marked bottom corners sit up to 30 px off in some photos; nothing of the lion
        # is down there)
        grow = lambda x, y: (x + math.copysign(0.015, x), y + math.copysign(0.015, y))  # noqa: E731
        top = [grow(x, y) + (0.0,) for x, y in sh["block"]["top"]]
        bot = [grow(x, y) + (sh["block"]["bottom_z"] - 0.08,) for x, y in sh["block"]["bottom"]]
        d.polygon([tuple(p) for p in hull2d(self.px(view, top + bot))], fill=255)
        pl = np.array(sh["plate"])
        xs = max(abs(p[0]) for p in sh["block"]["top"]) + 0.012
        for (y0, z0), (y1, z1) in zip(pl[:-1], pl[1:]):
            zt = max(z0, z1) + 0.002
            corners = [(x, y, z) for x in (-xs, xs) for y in (y0 - 0.001, y1 + 0.001) for z in (-0.002, zt)]
            d.polygon([tuple(p) for p in hull2d(self.px(view, corners))], fill=255)
        return np.asarray(img) > 127

    def tris(self, parts):
        out = []
        for V, F in parts.values():
            V = np.asarray(V)
            idx = [(f[0], f[k], f[k + 1]) for f in F for k in range(1, len(f) - 1)]
            out.append(V[np.array(idx)])
        return np.concatenate(out)

    def silhouette(self, view, tris):
        px = self.px(view, tris.reshape(-1, 3)).reshape(-1, 3, 2)
        img = Image.new("L", self.size, 0)
        d = ImageDraw.Draw(img)
        for t in px:
            d.polygon([tuple(t[0]), tuple(t[1]), tuple(t[2])], fill=255)
        return np.asarray(img) > 127

    def score(self, parts, views=None):
        tris = self.tris(parts)
        out = {}
        for v in views or (self.used + self.check):
            keep = ~self.ped[v]
            m, p = self.silhouette(v, tris) & keep, self.masks[v] & keep
            out[v] = {"overlap": float((m & p).sum() / (m | p).sum()), "photo_missed": float((p & ~m).sum() / p.sum()),
                      "model_extra": float((m & ~p).sum() / max(1, m.sum())), "mask": m}
        return out

    def mean(self, sc):
        return float(np.mean([sc[v]["overlap"] for v in self.used])), float(np.min([sc[v]["overlap"] for v in self.used]))


def fit(P, outl, shape, rounds=2, log=print):
    def get(k):
        n, i = (k.split(".") + [None])[:2]
        return P[n][int(i)] if i is not None else P[n]

    def put(k, v):
        n, i = (k.split(".") + [None])[:2]
        if i is None:
            P[n] = v
        else:
            lst = list(P[n])
            lst[int(i)] = v
            P[n] = tuple(lst)

    def obj():
        sc = outl.score(lion.build(P, shape, fine=False)[0])
        mo, mn = outl.mean(sc)
        s = mo + 0.25 * mn
        if outl.check:
            s += 0.1 * np.mean([sc[v]["overlap"] for v in outl.check])
        return s

    best = obj()
    log(f"fit start {best:.4f}")
    for rnd in range(rounds):
        for k, (st, lo, hi) in KNOBS.items():
            st = st * 0.6 ** rnd
            for sgn in (1, -1):
                v0 = get(k)
                v = min(hi, max(lo, v0 + sgn * st))
                if v == v0:
                    continue
                put(k, v)
                s = obj()
                if s > best + 1e-4:
                    best = s
                    while True:
                        v2 = min(hi, max(lo, v + sgn * st))
                        if v2 == v:
                            break
                        put(k, v2)
                        s = obj()
                        if s > best + 1e-4:
                            best, v = s, v2
                        else:
                            put(k, v)
                            break
                    log(f"  round {rnd + 1}: {k} {v0:.4g} -> {v:.4g}, score {best:.4f}")
                    break
                put(k, v0)
        log(f"fit round {rnd + 1} done, score {best:.4f}, {time.perf_counter() - T0:.0f} s")
    return P


def views_sheet(outl, sc, path, w=300, cols=5, title=None):
    title = title or TITLE
    tiles = []
    for v in outl.used + outl.check:
        rgb = np.asarray(Image.open(outl.paths[v]).convert("RGB")).astype(float)
        m, p, ped = sc[v]["mask"], outl.masks[v], outl.ped[v]
        a = rgb * 0.5 + 40
        a[ped] = a[ped] * 0.45
        a[m & ~p] = [225, 50, 50]
        a[p & ~m & ~ped] = [50, 120, 245]
        edge = (m ^ np.roll(m, 1, 0)) | (m ^ np.roll(m, 1, 1))
        a[edge | np.roll(edge, 1, 0) | np.roll(edge, 1, 1)] = [255, 235, 60]
        im = Image.fromarray(a.clip(0, 255).astype(np.uint8)).resize((w, int(w * SIZE[1] / SIZE[0])), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        tag = "" if v in outl.used else " (check only)"
        d.rectangle((0, 0, w, 18), fill=(20, 20, 20))
        d.text((5, 3), f"{v}  overlap {sc[v]['overlap']:.0%}{tag}", fill=(255, 255, 255))
        tiles.append(im)
    rows = (len(tiles) + cols - 1) // cols
    th = tiles[0].size[1]
    sheet = Image.new("RGB", (cols * w, rows * th + 26), (20, 20, 20))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * w, (i // cols) * th + 26))
    mo, mn = outl.mean(sc)
    ped = ", darkened = pedestal (left out)" if outl.shape.get("block") is not None else ""
    one = WORD[:-1]
    ImageDraw.Draw(sheet).text((6, 6), f"{title} against the {WORD}: yellow = model outline, red = model only, blue = "
                                        f"{one} only{ped}.  Mean overlap {mo:.1%} over the "
                                        f"{len(outl.used)} used {WORD}, worst {mn:.0%}.", fill=(255, 255, 255))
    sheet.save(path)


# ----------------------------------------------------------------------------- Blender checks

def blender_checks(P, shape, parts, scale, out, problems, notes):
    import bpy
    from openblendeye import collide, checks, photo_ref
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    obs = lion.to_blender(parts, scale, shape, scene)
    photo_ref.make_camera(scene, photo_ref.CamParams(target=(0, 0, 0.7), azimuth=-35, elevation=15,
                                                     distance=5.0, lens=50))
    scene.render.resolution_x, scene.render.resolution_y = 640, 640
    col = collide.run(scene, [1], out, tol=0.0005, image_frame=1, source="models/lion.py")
    frame = col["frames"][1]
    grown = {frozenset(g) for g in lion.GROWN}
    pairs = {frozenset(p["objects"]): p for p in frame["pairs"]}
    for p in frame["pairs"]:
        if p["status"] == "poke-through" and frozenset(p["objects"]) not in grown:
            problems.append(f"POKE-THROUGH {p['objects'][0]} / {p['objects'][1]}: {p['depth'] * 1000:.1f} mm deep")
    loose = [tuple(sorted(g)) for g in grown if pairs.get(g, {}).get("status", "apart") == "apart"]
    for a, b in loose:
        problems.append(f"NOT ATTACHED {a} / {b}")
    if not loose:
        notes.append(f"all {len(grown)} attachments touch (the tail and both eyes in the body)")
    if not [p for p in frame["pairs"] if p["status"] == "poke-through" and frozenset(p["objects"]) not in grown]:
        notes.append(f"no pokes between parts that should only lie side by side ({len(frame['pairs'])} pairs checked)")
    con = checks.connections(frame)
    if len(con["groups"]) > 1 or con["loose"]:
        problems.append("NOT ONE PIECE: " + " | ".join(", ".join(g) for g in con["groups"]))
    else:
        notes.append(f"all {len(con['groups'][0])} parts join into one piece")

    V = np.array([v.co[:] for v in obs["Lion"].data.vertices])
    plate = lion.plate_z(shape, V[:, 1] / scale) * scale
    # the legs of each pair stand close together and must stay two legs: no skin point in a
    # narrow band on the pair's middle line, from the sole up to the belly (2 cm below the elbow or
    # the knee, or just under the chest where it hangs lower than that: the chest is not a leg)
    trunk = np.concatenate([np.asarray(parts[k][0]) for k in ("Body", "Head")])
    gaps = {}
    for pair, (x0, y, top) in {"front": (P["fore_x0"], P["fore_y"], P["elbow"][1]),
                               "hind": (P["hind_x0"], P["hind_y"], P["knee"][1])}.items():
        under = trunk[(np.abs(trunk[:, 1] - y) < 0.06) & (np.abs(trunk[:, 0] - x0) < 0.015)]
        top = min(top - 0.02, float(under[:, 2].min()) - 0.005) if len(under) else top - 0.02
        x0, y = x0 * scale, y * scale
        low = (np.abs(V[:, 1] - y) < 0.06 * scale) & (V[:, 2] < top * scale) & (V[:, 2] > plate - 1e-6)
        q = V[low]
        gaps[pair] = float(np.abs(q[:, 0] - x0).min() * 2000) if len(q) else 0.0
    for pair, g in gaps.items():
        if g < 2.0:
            problems.append(f"LEGS FUSED {pair}: the two legs run into each other (gap {g:.1f} mm)")
        else:
            notes.append(f"the {pair} legs stand apart all the way down: at least {g:.0f} mm between them")
    # paws on the plate: skin points lying on the plate under each paw
    paws = {}
    for leg, (x, y) in {"FL": (P["fore_x0"] + P["fore_dx"], P["fore_y"]), "FR": (P["fore_x0"] - P["fore_dx"], P["fore_y"]),
                        "HL": (P["hind_x0"] + P["hind_dx"], P["hind_y"]), "HR": (P["hind_x0"] - P["hind_dx"], P["hind_y"])}.items():
        near = (np.abs(V[:, 0] - x * scale) < P["paw_w"] * scale) & (np.abs(V[:, 1] - y * scale) < P["paw_len"] * 1.3 * scale)
        d = (V[near, 2] - plate[near]) * 1000
        paws[leg] = (float(d.min()) if len(d) else 999.0, int((np.abs(d) < TOUCH_MM).sum()))
    sink = float(((V[:, 2] - plate) * 1000).min())
    for leg, (dmin, n) in paws.items():
        if dmin > TOUCH_MM or n < 10:
            problems.append(f"PAW OFF THE PLATE {leg}: closest point {dmin:.1f} mm above it, {n} sole points on it")
    if sink < -SINK_MM:
        problems.append(f"SINKS INTO THE PLATE: {-sink:.1f} mm")
    if all(v[0] <= TOUCH_MM and v[1] >= 10 for v in paws.values()) and sink >= -SINK_MM:
        notes.append("all four paws stand on the plate, none sinks in: sole points lying on it " +
                     ", ".join(f"{k} {v[1]}" for k, v in paws.items()))
    # the tail hangs clear of the hind legs, below the rump
    T = np.array([v.co[:] for v in obs["Tail"].data.vertices])
    T = T[T[:, 2] < (P["tail_root"][1] - 0.05) * scale]
    W = V[(V[:, 2] < (P["tail_root"][1] - 0.03) * scale) & (V[:, 1] > 0.05 * scale)]
    clear = min(float(np.sqrt(((T[i:i + 400, None] - W[None]) ** 2).sum(-1)).min()) for i in range(0, len(T), 400))
    (notes if clear * 1000 >= 1.0 else problems).append(
        f"{'TAIL TOUCHES A LEG: ' if clear * 1000 < 1.0 else ''}the tail hangs clear of the hind legs and paws: closest {clear * 1000:.0f} mm")

    # leg symmetry, built square on the lion's midline
    Q = dict(P, fore_x0=0.0, hind_x0=0.0, tail_x=0.0)
    sq, _ = lion.build(Q, shape)
    sym = {}
    for a, b in (("fore", "Leg_F"), ("hind", "Leg_H")):
        sym[a] = mirror_gap(np.asarray(sq[b + "L"][0]), np.asarray(sq[b + "R"][0])) * 1000 * scale
    for k, v in sym.items():
        (problems if v > 0.5 else notes).append(
            f"{'NOT SYMMETRIC ' if v > 0.5 else ''}{k} legs: left and right agree within {v:.2f} mm (allowed 0.5), "
            f"built square on the midline" + (" with the tail in the middle (it hangs a little to one side in the photos, and the "
                                              "haunches leave it room)" if k == "hind" else ""))
    return obs, col, paws, sym


def mirror_gap(A, B):
    M = A * np.array([-1, 1, 1])
    worst = 0.0
    for i in range(0, len(M), 500):
        d = np.sqrt(((M[i:i + 500, None, :] - B[None, :, :]) ** 2).sum(-1)).min(1)
        worst = max(worst, float(d.max()))
    return worst


def render_views(scene, path, views, size=(600, 600), labels=None):
    from openblendeye import photo_ref
    tiles = []
    tmp = path + "_tmp.png"
    for az, el, dist, tgt in views:
        cam = photo_ref.make_camera(scene, photo_ref.CamParams(target=tgt, azimuth=az, elevation=el, distance=dist, lens=50),
                                    name="Preview")
        photo_ref.render_gray(scene, cam, size, tmp)
        tiles.append(Image.open(tmp).convert("RGB").copy())
    os.remove(tmp)
    sheet = Image.new("RGB", (size[0] * len(tiles), size[1] + (24 if labels else 0)), (237, 237, 237))
    for i, t in enumerate(tiles):
        sheet.paste(t, (i * size[0], 24 if labels else 0))
        if labels:
            ImageDraw.Draw(sheet).text((i * size[0] + 8, 6), labels[i], fill=(40, 40, 40))
    sheet.save(path)
    return sheet


def main():
    configure(arg("--example", "lion"))
    out = arg("--out", os.path.join(ROOT, "out", f"{PREFIX}_check"))
    os.makedirs(out, exist_ok=True)
    P = load_params(arg("--params", PARAMS))
    shape = lion.load_shape()
    import importlib
    views = importlib.import_module(LOADER).load_views()
    log = []

    def say(s):
        print(s, flush=True)
        log.append(s)

    if "--fit" in sys.argv:
        rounds = int(arg("--fit", 2))
        P = fit(P, Outlines(shape, views, scale=0.5), shape, rounds, say)
        keep = knob_keys() if EXAMPLE == "lion" else set(lion.P)
        json.dump({"about": "lion shape numbers after the outline rounds (models/check_lion.py --fit)",
                   "P": {k: (list(v) if isinstance(v, tuple) else v) for k, v in P.items() if k in keep}},
                  open(PARAMS, "w"), indent=1)
    outl = Outlines(shape, views)
    parts, frames = lion.build(P, shape)
    length_u, _ = lion.spine_length(P, frames)
    scale = lion.LENGTH_M / length_u
    sc = outl.score(parts)
    problems, notes = [], []
    mo, mn = outl.mean(sc)
    for v in outl.used + outl.check:
        s = sc[v]
        tag = "" if v in outl.used else f" (check only: the eye flagged this {WORD[:-1]})"
        notes.append(f"{v}: outline overlap {s['overlap']:.1%} (photo missed {s['photo_missed']:.0%}, "
                     f"model extra {s['model_extra']:.0%}){tag}")
    bar_mean, bar_min, fmt = MATCH_MEAN, MATCH_MIN, ".0%"
    if shape.get("guide_mean") is not None:
        # views that do not agree with each other (a generated sheet): no one shape can match them
        # better than the shape carved from all of them does, so that is the bar
        bar_mean, bar_min, fmt = shape["guide_mean"], shape["guide_worst"], ".1%"
        notes.append(f"the bar is the guide shape's own match (the most these {WORD} agree with each other): "
                     f"mean {bar_mean:.1%}, worst {bar_min:.1%}; the bronze lion's photo bar would be "
                     f"{MATCH_MEAN:.0%} / {MATCH_MIN:.0%}")
    if mo < bar_mean or mn < bar_min:
        problems.append(f"{WORD[:-1].upper()} MATCH: mean {mo:.1%} (needs {bar_mean:{fmt}}), worst {mn:.1%} "
                        f"(needs {bar_min:{fmt}})")
    else:
        notes.append(f"{WORD[:-1]} match over the {len(outl.used)} used {WORD}: mean {mo:.1%}, worst {mn:.1%} "
                     f"(needs {bar_mean:{fmt}} / {bar_min:{fmt}})")
    views_sheet(outl, sc, os.path.join(out, f"{PREFIX}_views.png"))

    obs, col, paws, sym = blender_checks(P, shape, parts, scale, out, problems, notes)
    import bpy
    scene = bpy.context.scene
    allv = np.concatenate([np.array([v.co[:] for v in ob.data.vertices]) for ob in scene.objects if ob.type == "MESH"])
    body = obs["Lion"]
    bv = np.array([v.co[:] for v in body.data.vertices])
    g0 = float(lion.plate_z(shape, np.array([P["hind_y"]]))[0]) * scale
    withers = bv[(bv[:, 1] > -0.18 * scale) & (bv[:, 1] < -0.10 * scale)][:, 2].max()
    back = bv[(np.abs(bv[:, 1]) < 0.02 * scale)][:, 2].max()
    blk = shape["block"]
    sizes = {"nose tip to tail root along the spine": lion.LENGTH_M * 100,
             "nose tip to the end of the tail tuft (straight)": float(allv[:, 1].max() - allv[:, 1].min()) * 100,
             "height at the shoulder (top of the mane)": float(withers - g0) * 100,
             "height at the middle of the back": float(back - g0) * 100,
             f"head top above the {'plate' if blk is not None else 'ground'}": float(allv[:, 2].max() - g0) * 100,
             "widest across": float(allv[:, 0].max() - allv[:, 0].min()) * 100,
             "front paw length": 2 * P["paw_len"] * scale * 100}
    if blk is not None:
        sizes.update({"stone block, top to bottom, at this scale": -blk["bottom_z"] * scale * 100,
                      "stone block top, length at this scale": float(np.ptp([p[1] for p in blk["top"]])) * scale * 100})
    for k, v in sizes.items():
        notes.append(f"{k}: {v:.1f} cm")
    notes.append(f"head turned {abs(P['head_yaw']):.0f} deg to its {'right' if P['head_yaw'] < 0 else 'left'} as the {WORD} "
                 f"show, so the head is not mirrored")
    tgt = (0.0, 0.0, 0.20 * scale)
    d = 1.25 * scale
    render_views(scene, os.path.join(out, f"{PREFIX}_preview.png"),
                 [(-40, 12, d, tgt), (-90, 5, d, tgt), (140, 14, d, tgt)], size=(640, 600),
                 labels=["front, from its right", "right side", "back, from its left"])
    t_all = time.perf_counter() - T0
    lines = [f"{'Lion' if EXAMPLE == 'lion' else TITLE} check: {len(problems)} problem(s)", ""] + [f"- {p}" for p in problems or ["none"]] + \
            ["", "Passed and measured:"] + [f"- {n}" for n in notes] + \
            ["", f"{len(obs)} parts, scale {scale:.4f} m per eye unit, whole check {t_all:.0f} s."]
    txt = "\n".join(lines)
    print(txt)
    open(os.path.join(out, "checks.txt"), "w").write(txt + "\n")
    json.dump({"problems": problems, "notes": notes, "scale_m_per_unit": scale, "fit_log": log,
               "scores": {v: {k: s[k] for k in ("overlap", "photo_missed", "model_extra")} for v, s in sc.items()},
               "paws_mm": paws, "symmetry_mm": sym, "sizes_cm": sizes},
              open(os.path.join(out, "checks.json"), "w"), indent=2)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, f"{PREFIX}.blend"))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
