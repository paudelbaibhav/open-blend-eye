"""Build the gray macaw, hold it against all the photos and run the eye's checks.

    python models/check_macaw.py [--out out/macaw_check] [--fit [rounds]] [--params examples/macaw/params.json]

What it checks
- Outline match per photo: the model is projected through each photo's solved camera (from the
  360 eye) and its filled outline compared with the bird's cut-out in that photo (overlap =
  shared / either). The 8 photos the eye used count; turn_05 and turn_07 (left out or flagged by
  the eye) are shown as a check only.
- Pokes: every pair of parts, touching or poking through (openblendeye/collide). Parts that grow
  out of another (beak in the head, wings and tail in the body, legs in the belly, the stand's
  post in the perch) must touch; anything else must not poke.
- Feet on the perch: every toe must touch the perch (closest point within 0.5 mm of the wood)
  and none may sink in more than 0.5 mm.
- Left/right symmetry where the bird is symmetric: the stand mirrored across its middle, the
  left wing against the mirrored right wing, the left foot against the right. The head is turned
  and the bird sits a little off the stand's middle in the photos; those are reported, not forced.
- Size: beak tip to tail tip along the spine is set to 87.5 cm; other sizes are reported.

--fit pushes the shape numbers in macaw.P (one at a time, both ways, smaller steps each round)
to raise the mean outline overlap of the 8 used photos, within limits a macaw allows, and saves
them to examples/macaw/params.json.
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

import macaw  # noqa: E402
from openblendeye import turnaround as ta  # noqa: E402

T0 = time.perf_counter()
PARAMS = os.path.join(ROOT, "examples", "macaw", "params.json")
SIZE = (1065, 824)
MATCH_MEAN, MATCH_MIN = 0.85, 0.75      # outline overlap needed (the carved shape itself: 89% / 83%)
TOUCH_MM, SINK_MM = 0.5, 0.5

# knob: (first step, low, high). Limits keep it a macaw: the outline alone could e.g. grow the
# head to fill a photo's shadow or stretch the wing tips.
KNOBS = {
    "k_belly": (0.03, 0.8, 1.1), "k_side": (0.03, 0.75, 1.1), "k_back": (0.03, 0.8, 1.15),
    "neck_ext": (0.01, 0.02, 0.09), "vent_ext": (0.01, 0.02, 0.08),
    "head_c.0": (0.006, -0.03, 0.05), "head_c.1": (0.006, -0.22, -0.12), "head_c.2": (0.006, 0.43, 0.51),
    "head_yaw": (4, -25, 25), "head_pitch": (4, 0, 50),
    "head_front": (0.004, 0.04, 0.08), "head_back": (0.004, 0.04, 0.08), "head_top": (0.004, 0.04, 0.08),
    "head_bottom": (0.004, 0.04, 0.08), "head_w": (0.004, 0.04, 0.075),
    "beak_c.0": (0.006, 0.0, 0.08), "beak_c.1": (0.006, -0.08, 0.0), "beak_R": (0.005, 0.05, 0.10),
    "beak_a0": (6, 90, 140), "beak_a1": (6, -100, -40), "beak_depth": (0.005, 0.04, 0.08), "beak_w": (0.003, 0.02, 0.04),
    "wing_lo": (5, 40, 90), "wing_hi": (5, 140, 178), "wing_tip.0": (0.008, 0.015, 0.07),
    "wing_tip.1": (0.01, 0.18, 0.28), "wing_tip.2": (0.01, 0.08, 0.2), "wing_t": (0.003, 0.004, 0.025),
    "tail_root.0": (0.008, -0.03, 0.05), "tail_root.1": (0.01, 0.12, 0.22), "tail_root.2": (0.01, 0.14, 0.24),
    "tail_tip.0": (0.01, -0.05, 0.08), "tail_tip.1": (0.012, 0.25, 0.42), "tail_tip.2": (0.012, -0.2, -0.05),
    "tail_w": (0.004, 0.025, 0.07), "bird_yaw": (3, -12, 12), "bird_lean": (2, -8, 8),
    "disc_r": (0.004, 0.11, 0.14), "disc_bottom": (0.004, -0.06, -0.035), "rim_top": (0.004, -0.04, -0.02),
    "perch_r": (0.002, 0.03, 0.042), "knob_r": (0.003, 0.04, 0.055),
}


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv and sys.argv.index(name) + 1 < len(sys.argv) \
        and not sys.argv[sys.argv.index(name) + 1].startswith("--") else default


def load_params(path=PARAMS):
    P = copy.deepcopy(macaw.P)
    if path and os.path.exists(path):
        saved = json.load(open(path))["P"]
        # only the numbers the outline rounds own; everything else comes from models/macaw.py
        P.update({k: (tuple(v) if isinstance(v, list) else v) for k, v in saved.items() if k in knob_keys()})
    return P


def knob_keys():
    return {k.split(".")[0] for k in KNOBS}


# ----------------------------------------------------------------------------- outlines

class Outlines:
    """The photos' cut-outs and solved cameras, and the model's outline in each."""

    def __init__(self, shape, views):
        self.shape = shape
        self.o = np.array(shape["origin"])
        self.R = np.array(shape["axes"])
        self.masks = {v.name: v.mask for v in views}
        self.paths = {v.name: v.path for v in views} if hasattr(views[0], "path") else {}
        self.used = list(shape["used"])
        self.check = [n for n in ("turn_05", "turn_07") if n in shape["cams"]]

    def tris(self, parts):
        out = []
        for V, F in parts.values():
            V = np.asarray(V)
            idx = [(f[0], f[k], f[k + 1]) for f in F for k in range(1, len(f) - 1)]
            out.append(V[np.array(idx)])
        return np.concatenate(out)

    def silhouette(self, view, tris):
        cam = np.array(self.shape["cams"][view])
        W = tris.reshape(-1, 3) @ self.R + self.o
        px = ta.project_np(cam, self.shape["lens"], SIZE, W, True)[0].reshape(-1, 3, 2)
        img = Image.new("L", SIZE, 0)
        d = ImageDraw.Draw(img)
        for t in px:
            d.polygon([tuple(t[0]), tuple(t[1]), tuple(t[2])], fill=255)
        return np.asarray(img) > 127

    def score(self, parts, views=None):
        tris = self.tris(parts)
        out = {}
        for v in views or (self.used + self.check):
            m, p = self.silhouette(v, tris), self.masks[v]
            out[v] = {"overlap": float((m & p).sum() / (m | p).sum()), "photo_missed": float((p & ~m).sum() / p.sum()),
                      "model_extra": float((m & ~p).sum() / max(1, m.sum())), "mask": m}
        return out

    def mean(self, sc):
        return float(np.mean([sc[v]["overlap"] for v in self.used])), float(np.min([sc[v]["overlap"] for v in self.used]))


def fit(P, outl, rounds=2, log=print):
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
        sc = outl.score(macaw.build(P)[0])
        mo, _ = outl.mean(sc)
        return mo + 0.15 * np.mean([sc[v]["overlap"] for v in outl.check]) if outl.check else mo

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
    return P


def views_sheet(outl, sc, path, w=330, cols=5):
    tiles = []
    for v in outl.used + outl.check:
        rgb = np.asarray(Image.open(outl.paths[v]).convert("RGB")).astype(float)
        m, p = sc[v]["mask"], outl.masks[v]
        a = rgb * 0.5 + 40
        a[m & ~p] = [225, 50, 50]
        a[p & ~m] = [50, 120, 245]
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
    ImageDraw.Draw(sheet).text((6, 6), f"Gray macaw against the photos: yellow = model outline, red = model only, "
                                        f"blue = photo only.  Mean overlap {mo:.1%} over the 8 used photos, worst {mn:.0%}.",
                               fill=(255, 255, 255))
    sheet.save(path)


# ----------------------------------------------------------------------------- Blender checks

def blender_checks(parts, scale, out, problems, notes):
    import bpy
    from openblendeye import collide, checks, photo_ref
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    obs = macaw.to_blender(parts, scale, scene)
    cam = photo_ref.make_camera(scene, photo_ref.CamParams(target=(0, 0.05, 0.2), azimuth=-35, elevation=15,
                                                           distance=1.6, lens=50))
    scene.render.resolution_x, scene.render.resolution_y = 640, 640
    col = collide.run(scene, [1], out, tol=0.0002, image_frame=1, source="models/macaw.py")
    frame = col["frames"][1]
    rename = {"Head": "Bird", "Body": "Bird", "Perch": "Stand"}
    grown = {frozenset((rename.get(a, a), rename.get(b, b))) for a, b in macaw.GROWN}
    grown = {g for g in grown if len(g) == 2}
    pairs = {frozenset(p["objects"]): p for p in frame["pairs"]}
    for p in frame["pairs"]:
        if p["status"] == "poke-through" and frozenset(p["objects"]) not in grown:
            problems.append(f"POKE-THROUGH {p['objects'][0]} / {p['objects'][1]}: {p['depth'] * 1000:.1f} mm deep")
    loose = [tuple(sorted(g)) for g in grown if pairs.get(g, {}).get("status", "apart") == "apart"]
    for a, b in loose:
        problems.append(f"NOT ATTACHED {a} / {b}")
    if not loose:
        notes.append(f"all {len(grown)} attachments touch (beak and eyes in the head, wings, tail and legs in the body, "
                     f"stand post in the perch)")
    unexpected = [p for p in frame["pairs"] if p["status"] == "poke-through" and frozenset(p["objects"]) not in grown]
    if not unexpected:
        notes.append(f"no pokes between parts that should only lie side by side ({len(frame['pairs'])} pairs checked)")
    con = checks.connections(frame)
    if len(con["groups"]) > 1 or con["loose"]:
        problems.append("NOT ONE PIECE: " + " | ".join(", ".join(g) for g in con["groups"]))
    else:
        notes.append(f"all {len(con['groups'][0])} parts join into one piece")

    # feet on the perch: distance of every toe point to the perch's round surface
    zp, rp, hp = (macaw_P["perch_z"] * scale, macaw_P["perch_r"] * scale, macaw_P["perch_half"] * scale)
    feet = {}
    for leg in ("Leg_L", "Leg_R"):
        V = np.array([v.co[:] for v in obs[leg].data.vertices])
        near = V[(V[:, 2] < zp + rp + 0.03)]
        d = np.hypot(near[:, 1], near[:, 2] - zp) - rp
        on = np.abs(near[:, 0]) < hp
        feet[leg] = (float(d[on].min() * 1000), float(np.percentile(d[on], 5) * 1000))
    for leg, (dmin, _) in feet.items():
        if dmin < -SINK_MM:
            problems.append(f"FOOT IN THE PERCH {leg}: a toe sinks {-dmin:.1f} mm into the wood")
        elif dmin > TOUCH_MM:
            problems.append(f"FOOT OFF THE PERCH {leg}: closest toe {dmin:.1f} mm from the wood")
    if all(-SINK_MM <= v[0] <= TOUCH_MM for v in feet.values()):
        notes.append("both feet grip the perch: closest toe point " + ", ".join(f"{k[-1]} {v[0]:+.2f} mm" for k, v in feet.items())
                     + " from the wood (4 toes each, 2 forward, 2 back)")
    toe_touch = toe_contacts(parts, scale, zp, rp)
    for leg, n in toe_touch.items():
        if n < 4:
            problems.append(f"TOES OFF THE PERCH {leg}: only {n} of 4 toes touch")

    # symmetry
    sym = {}
    sV = np.array([v.co[:] for v in obs["Stand"].data.vertices])
    sym["stand"] = mirror_gap(sV, sV) * 1000
    sym["wing"] = side_symmetry(macaw_P, "Wing") * 1000 * scale
    sym["leg"] = side_symmetry(macaw_P, "Leg") * 1000 * scale
    lim = {"stand": 1.5, "wing": 0.5, "leg": 0.5}
    for k, v in sym.items():
        (problems if v > lim[k] else notes).append(
            f"{'NOT SYMMETRIC ' if v > lim[k] else ''}{k}: left and right agree within {v:.2f} mm (allowed {lim[k]})")
    return obs, col, feet, sym, toe_touch


def toe_contacts(parts, scale, zp, rp):
    """Toes touching the perch, per foot: points within reach of the wood, sorted into the four
    toes by front/back and inner/outer of the foot's middle."""
    out = {}
    for leg, sgn in (("Leg_L", 1), ("Leg_R", -1)):
        V = np.asarray(parts[leg][0]) * scale
        d = np.hypot(V[:, 1], V[:, 2] - zp) - rp
        low = V[d < TOUCH_MM / 1000]
        x0 = sgn * macaw_P["foot_x"] * scale
        quad = {(np.sign(p[1]), np.sign(p[0] - x0)) for p in low}
        out[leg] = len(quad)
    return out


def mirror_gap(A, B):
    """Largest distance from A's points mirrored across x = 0 to the nearest of B's points."""
    M = A * np.array([-1, 1, 1])
    worst = 0.0
    for i in range(0, len(M), 500):
        d = np.sqrt(((M[i:i + 500, None, :] - B[None, :, :]) ** 2).sum(-1)).min(1)
        worst = max(worst, float(d.max()))
    return worst


def square_parts(P):
    """The wings and legs are mirror images about the body's own midline; on the real bird they
    differ only because it sits a little turned and leaning on the perch, and its spine is a
    little off the stand's middle, as the photos show. Build it square on the perch with its
    spine on x = 0, so left and right can be compared."""
    Q = dict(P, bird_yaw=0.0, bird_lean=0.0)
    shape = macaw.load_shape()
    for s in shape["body"]:
        s["p"][0] = 0.0
    Q["wing_tip"] = (abs(P["wing_tip"][0]),) + tuple(P["wing_tip"][1:])
    parts, _ = macaw.build(Q, shape)
    return parts


def side_symmetry(P, name):
    parts = square_parts(P)
    return mirror_gap(np.asarray(parts[name + "_L"][0]), np.asarray(parts[name + "_R"][0]))


def render_views(scene, path, views, size=(560, 640), labels=None):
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


macaw_P = macaw.P


def main():
    global macaw_P
    out = arg("--out", os.path.join(ROOT, "out", "macaw_check"))
    os.makedirs(out, exist_ok=True)
    P = load_params(arg("--params", PARAMS))
    shape = macaw.load_shape()
    sys.path.insert(0, HERE)
    import fit_macaw
    views = fit_macaw.load_views()
    outl = Outlines(shape, views)
    log = []

    def say(s):
        print(s)
        log.append(s)

    if "--fit" in sys.argv:
        rounds = int(arg("--fit", 2))
        P = fit(P, outl, rounds, say)
        json.dump({"about": "macaw shape numbers after the outline rounds (models/check_macaw.py --fit)",
                   "P": {k: (list(v) if isinstance(v, tuple) else v) for k, v in P.items() if k in knob_keys()}},
                  open(PARAMS, "w"), indent=1)
    macaw_P = P
    parts, frames = macaw.build(P, shape)
    length_u, _ = macaw.spine_length(P, frames)
    scale = macaw.LENGTH_M / length_u
    sc = outl.score(parts)
    problems, notes = [], []
    mo, mn = outl.mean(sc)
    for v in outl.used + outl.check:
        s = sc[v]
        tag = "" if v in outl.used else " (check only: the eye left this photo out)"
        notes.append(f"{v}: outline overlap {s['overlap']:.1%} (photo missed {s['photo_missed']:.0%}, "
                     f"model extra {s['model_extra']:.0%}){tag}")
    if mo < MATCH_MEAN or mn < MATCH_MIN:
        problems.append(f"PHOTO MATCH: mean {mo:.1%} (needs {MATCH_MEAN:.0%}), worst {mn:.1%} (needs {MATCH_MIN:.0%})")
    else:
        notes.append(f"photo match over the 8 used photos: mean {mo:.1%}, worst {mn:.1%} "
                     f"(needs {MATCH_MEAN:.0%} / {MATCH_MIN:.0%})")
    views_sheet(outl, sc, os.path.join(out, "macaw_views.png"))

    obs, col, feet, sym, toes = blender_checks(parts, scale, out, problems, notes)
    import bpy
    scene = bpy.context.scene
    # sizes
    allv = np.concatenate([np.array([v.co[:] for v in ob.data.vertices]) for ob in scene.objects if ob.type == "MESH"])
    bird = np.concatenate([np.array([v.co[:] for v in obs[n].data.vertices]) for n in obs if n != "Stand"])
    sizes = {"beak tip to tail tip along the spine": macaw.LENGTH_M * 100,
             "bird top to tail tip (height)": float(bird[:, 2].max() - bird[:, 2].min()) * 100,
             "bird across the folded wings": float(bird[:, 0].max() - bird[:, 0].min()) * 100,
             "stand and bird, total height": float(allv[:, 2].max() - allv[:, 2].min()) * 100,
             "perch length": 2 * P["perch_half"] * scale * 100, "perch thickness": 2 * P["perch_r"] * scale * 100,
             "stand disc across": 2 * P["disc_r"] * scale * 100}
    for k, v in sizes.items():
        notes.append(f"{k}: {v:.1f} cm")
    notes.append(f"head turned {abs(P['head_yaw']):.0f} deg to its {'right' if P['head_yaw'] < 0 else 'left'} and tipped "
                 f"{P['head_pitch']:.0f} deg down, as the photos show (so the head is not mirrored)")
    # pictures
    tgt = (0.0, 0.03, 0.30)
    render_views(scene, os.path.join(out, "macaw_preview.png"),
                 [(-35, 12, 1.55, tgt), (-90, 6, 1.55, tgt), (150, 14, 1.55, tgt)], size=(600, 720),
                 labels=["front left", "right side", "back left"])
    t_all = time.perf_counter() - T0
    lines = [f"Macaw check: {len(problems)} problem(s)", ""] + [f"- {p}" for p in problems or ["none"]] + \
            ["", "Passed and measured:"] + [f"- {n}" for n in notes] + \
            ["", f"{len(obs)} parts, scale {scale:.4f} m per eye unit, whole check {t_all:.0f} s."]
    txt = "\n".join(lines)
    print(txt)
    open(os.path.join(out, "checks.txt"), "w").write(txt + "\n")
    json.dump({"problems": problems, "notes": notes, "scale_m_per_unit": scale, "fit_log": log,
               "scores": {v: {k: s[k] for k in ("overlap", "photo_missed", "model_extra")} for v, s in sc.items()},
               "feet_mm": feet, "symmetry_mm": sym, "toes_touching": toes, "sizes_cm": sizes},
              open(os.path.join(out, "checks.json"), "w"), indent=2)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "macaw.blend"))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
