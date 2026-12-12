"""The fire dragon's final gate (step 19): one skin in Blender, its checks, the outline check from
every view, the inside eye and the Deep Detail Check, gray renders and the .blend.

    python models/gate_dragon.py [--example dragon_fire] [--out out/dragon_fire] [--tag gate]
                                 [--photos DIR] [--no-inside] [--blend]

Reads examples/<example>/shape.json and params.json (models/fit_dragon.py, models/check_dragon.py --fit).
Writes <tag>_checks.txt / .json, <tag>_views.png (drawing, gray model from the same camera, outlines),
<tag>_inside_*.png, <tag>_deep_detail.png, <tag>_preview.png and, with --blend, <tag>.blend.

A drawn sheet has no true depth: the inside eye matches the painted views against each other, and
an AI sheet paints its scales and shading differently in every view, so few spots match. The gate
reports what it could measure and says so; the outline check is the main bar.
"""

import glob
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import check_dragon as cd  # noqa: E402
import dragon  # noqa: E402
from openblendeye import deep_detail, inside, photo_ref as pr, turnaround as ta  # noqa: E402

# how far a pixel must stand out from the backdrop to count as the subject (22 for the fire dragon;
# a pale, furry subject on a light backdrop needs less: the storm dragon uses 8, the backdrop's noise is about 3)
CUT_THRESH = float(os.environ.get("OBE_CUT_THRESH", "22"))

T0 = time.perf_counter()
arg = cd.arg

# the regions the checks score: each skin triangle takes the part nearest to it
REGIONS = ["head", "horn_L", "horn_R", "neck", "chest", "belly", "tail", "spade", "spikes",
           "leg_FL", "leg_FR", "leg_HL", "leg_HR", "wing_L", "wing_R"]


def mesh_arrays(ob):
    me = ob.data
    me.calc_loop_triangles()
    V = np.array([v.co[:] for v in me.vertices])
    F = np.array([t.vertices[:] for t in me.loop_triangles])
    return V, F


def pieces(V, F):
    """Separate pieces of a triangle mesh (union-find on shared vertices)."""
    parent = np.arange(len(V))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for f in F:
        a, b, c = find(f[0]), find(f[1]), find(f[2])
        parent[b] = a
        parent[find(c)] = a
    roots = np.array([find(i) for i in range(len(V))])
    used = np.unique(F)
    return len(np.unique(roots[used]))


def label(V, F, parts, P):
    """A region for every triangle of the skin, from the nearest of the build's own parts."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    long_kind = cd.T is not dragon
    regions = cd.T.REGIONS if long_kind else REGIONS
    names = cd.T.PART_REGION if long_kind else {"Head": "head", "Horn_L": "horn_L", "Horn_R": "horn_R", "Spade": "spade", "Spikes": "spikes",
             "Leg_FL": "leg_FL", "Leg_FR": "leg_FR", "Leg_HL": "leg_HL", "Leg_HR": "leg_HR",
             "Wing_L": "wing_L", "Membrane_L": "wing_L", "Wing_R": "wing_R", "Membrane_R": "wing_R", "Body": "body"}
    trees = {}
    for n, (pv, pf) in parts.items():
        tri = [(f[0], f[k], f[k + 1]) for f in pf for k in range(1, len(f) - 1)]
        trees[n] = BVHTree.FromPolygons([tuple(v) for v in np.asarray(pv)], tri, all_triangles=True)
    C = V[F].mean(1)
    best = np.full(len(C), np.inf)
    lab = np.empty(len(C), object)
    for n, t in trees.items():
        for i, c in enumerate(C):
            hit = t.find_nearest(Vector(c))
            if hit[0] is not None and hit[3] < best[i]:
                best[i] = hit[3]
                lab[i] = names[n]
    if long_kind:
        out = np.zeros(len(C), int)
        for i, (n, c) in enumerate(zip(lab, C)):
            out[i] = regions.index(cd.T.body_region(P, c) if n == "body" else n)
        return out
    # the body splits by where it lies along the spine: neck (up to the shoulders), chest, belly, tail
    sh = 0.5 * (P["fl_sh"][1] + P["w_sh"][1])
    hip = P["hl_hip"][1]
    out = np.zeros(len(C), int)
    for i, (n, c) in enumerate(zip(lab, C)):
        if n == "body":
            if c[1] < sh and c[2] > P["fl_sh"][2] + 0.15:
                n = "neck"
            elif c[1] < 0.5 * (sh + hip):
                n = "chest"
            elif c[1] < hip + 0.35:
                n = "belly"
            else:
                n = "tail"
        out[i] = REGIONS.index(n)
    return out


def blender_checks(V, F, P):
    out = {}
    out["length_m"] = float(V[:, 1].max() - V[:, 1].min())
    out["height_m"] = float(V[:, 2].max())
    out["wingspan_m"] = float(V[:, 0].max() - V[:, 0].min())
    out["lowest_m"] = float(V[:, 2].min())
    out["skin_pieces"] = pieces(V, F)
    feet = {}
    for nm, (x, y) in (("FL", P["fl_foot"]), ("FR", (-P["fl_foot"][0], P["fl_foot"][1])),
                       ("HL", P["hl_foot"]), ("HR", (-P["hl_foot"][0], P["hl_foot"][1]))):  # same keys in both kinds
        near = (np.hypot(V[:, 0] - x, V[:, 1] - y) < 0.45) & (V[:, 2] < 0.02)
        feet[nm] = int(near.sum())
    out["foot_points_on_ground"] = feet
    # left and right mirror images: occupancy on a 4 cm grid against its mirror
    g = 0.04
    occ = {tuple(t) for t in np.round(V / g).astype(int)}
    mir = {(-a, b, c) for a, b, c in occ}
    out["mirror_match"] = len(occ & mir) / max(1, len(occ | mir))
    problems = []
    if out["lowest_m"] < -0.01:
        problems.append(f"goes {-out['lowest_m'] * 100:.1f} cm under the ground")
    for nm, n in feet.items():
        if n < 20:
            problems.append(f"foot {nm} doesn't stand on the ground")
    if out["skin_pieces"] > 1:
        problems.append(f"the skin is in {out['skin_pieces']} pieces (something floats)")
    if out["mirror_match"] < 0.85:
        problems.append(f"left and right differ ({out['mirror_match']:.0%} mirror match)")
    return out, problems


def photos(shape, folder):
    paths = sorted(glob.glob(os.path.join(folder, "turn_[0-9][0-9]_*.png")))
    names = [os.path.basename(p)[:7] for p in paths]
    tv = ta.load_views(paths, None, names=names, key=lambda rgb: ta.cut_out(rgb, thresh=CUT_THRESH))
    out = []
    for v in tv:
        if v.name not in shape["cams"]:
            continue
        cam = np.array(shape["cams"][v.name])
        out.append(inside.Photo(v.name, v.rgb, v.mask, cam, shape["lens"], pan=True, turn=float(cam[0])))
    return out


def main():
    ex = os.path.join(ROOT, "examples", arg("--example", "dragon_fire"))
    out = arg("--out", os.path.join(ROOT, "out", "dragon_fire"))
    tag = arg("--tag", "gate")
    os.makedirs(out, exist_ok=True)
    lines = []

    def log(s=""):
        print(s, flush=True)
        lines.append(s)

    shape = json.load(open(os.path.join(ex, "shape.json")))
    cd.use_kind(shape.get("kind", "winged"))
    long_kind = cd.T is not dragon
    T = cd.T
    T.use_shape(shape)
    what = "storm dragon" if long_kind else "fire dragon"
    P = cd.load_params(os.path.join(ex, "params.json"))
    k = shape["scale"]
    A, o = np.array(shape["axes"]), np.array(shape["origin"])
    folder = arg("--photos", os.environ.get("OBE_DRAGON_PHOTOS", "/mnt/project-files/open-blend-eye/dragon_fire/views"))

    # 1. one skin in Blender
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    parts = T.build(P, fine=True)
    ob = T.to_blender(parts, scene, join_skin=True)["Dragon"]
    V, F = mesh_arrays(ob)
    log(f"gray {what}: one skin of {len(F)} triangles ({time.perf_counter() - T0:.0f} s)")
    checks, problems = blender_checks(V, F, P)
    if long_kind:
        checks["along_spine_m"] = T.spine_length(P)
        log(f"snout to tail tip {checks['length_m']:.2f} m along the ground ({checks['along_spine_m']:.2f} m of spine from "
            f"the head to the tuft), {checks['height_m']:.2f} m tall to the antler tips, {checks['wingspan_m']:.2f} m across "
            f"(antlers and whiskers), skin in {checks['skin_pieces']} piece(s), left/right mirror match {checks['mirror_match']:.0%}")
    else:
        log(f"snout to spade {checks['length_m']:.2f} m, {checks['height_m']:.2f} m tall, wings {checks['wingspan_m']:.2f} m "
        f"across, skin in {checks['skin_pieces']} piece(s), left/right mirror match {checks['mirror_match']:.0%}")

    # 2. outlines from every view (the same score the fit uses, on the joined skin)
    views = photos(shape, folder)
    outl = cd.Outlines(shape, ta.load_views(sorted(glob.glob(os.path.join(folder, "turn_[0-9][0-9]_*.png"))), None,
                                            names=[os.path.basename(p)[:7] for p in
                                                   sorted(glob.glob(os.path.join(folder, "turn_[0-9][0-9]_*.png")))],
                                            key=lambda rgb: ta.cut_out(rgb, thresh=CUT_THRESH)),
                       scale=1.0, check=[n for n in shape["cams"] if n not in shape["used"]])
    labels = label(V, F, parts, P)
    regions = T.REGIONS if long_kind else REGIONS
    seen = F
    if long_kind:
        # the whiskers are a few pixels thin and the cut keeps them out of every drawing (check_dragon's
        # UNSEEN): the outline is scored without them
        seen = F[labels != regions.index("whiskers")]
    sc = outl.score({"Dragon": (V, seen)})
    mean, worst = outl.mean(sc)
    log(f"outline match over {len(outl.used)} views: {mean:.1%} (worst {worst:.1%}); "
        f"the carved guide {shape['guide_mean']:.1%} (worst {shape['guide_worst']:.1%})")
    log("  " + ", ".join(f"{n} {sc[n]['overlap']:.1%}" for n in outl.used) +
        "; check only: " + ", ".join(f"{n} {sc[n]['overlap']:.1%}" for n in outl.check))

    # 3. the inside eye, measured near the model's own surface (the carved guide is a blob where the
    # wings fill the views, so it can't steer the depth search)
    W = V @ A + o
    model = inside.Mesh(W, F, labels, regions)
    used = [i for i, v in enumerate(views) if v.name in shape["used"]]
    region_scores, res = {}, None
    if "--no-inside" not in sys.argv:
        bars = inside.Bars(depth_tol=0.05 / k, within=0.70, shade_corr=0.30, flat_ratio=0.55, min_spots=60)
        span = 0.35 / k
        res = inside.Result(views, model.names, k, bars=bars)
        for i in used:
            res.maps[i] = inside.measure_view(views, i, model, stride=3, near=span, far=span, steps=48, log=log)
        res.kept = inside.cross_check(views, res.maps, tol=bars.depth_tol * 0.6)
        log("kept after the cross-check: " + ", ".join(f"{kk} {vv:.0%}" for kk, vv in res.kept.items()))
        for i in used:
            dm = res.maps[i]
            dm.z_model, dm.n_model, dm.region = inside.model_at(views[i], model, dm.px)
            res.shades[i] = inside.shading_check(views[i], model)
        res.rows = inside.region_scores(views, res.maps, res.shades, model.names, k, bars)
        log()
        for ln in res.report():
            log(ln)
        region_scores = {n: inside.region_score(r, bars) for n, r in res.rows.items()}

    # 4. the Deep Detail Check on the parts the brief names
    log()
    lm = json.load(open(os.path.join(ex, "landmarks.json")))
    lm = {kk: v for kk, v in lm.items() if not kk.startswith("_")}
    if long_kind:
        dparts = [deep_detail.Part("head", ["head"], ["snout", "eye_L", "eye_R"]),
                  deep_detail.Part("antler_L", ["antler_L"], ["horn_L"]),
                  deep_detail.Part("antler_R", ["antler_R"], ["horn_R"]),
                  deep_detail.Part("beard", ["beard"], ["snout"]),
                  deep_detail.Part("front_feet", ["leg_FL", "leg_FR"], ["foot_F"]),
                  deep_detail.Part("hind_feet", ["leg_HL", "leg_HR"], ["foot_H"]),
                  deep_detail.Part("tail_and_tuft", ["tail", "tuft"], ["tail"])]
    else:
        dparts = [deep_detail.Part("head", ["head"], ["snout", "eye_L", "eye_R"]),
                  deep_detail.Part("horn_L", ["horn_L"], ["horn_L"]), deep_detail.Part("horn_R", ["horn_R"], ["horn_R"]),
                  deep_detail.Part("wing_L", ["wing_L"], ["wing_L"]), deep_detail.Part("wing_R", ["wing_R"], ["wing_R"]),
                  deep_detail.Part("front_foot_L", ["leg_FL"], ["foot_FL"]),
                  deep_detail.Part("front_foot_R", ["leg_FR"], ["foot_FR"]),
                  deep_detail.Part("hind_foot_L", ["leg_HL"], ["foot_HL"]),
                  deep_detail.Part("hind_foot_R", ["leg_HR"], ["foot_HR"]),
                  deep_detail.Part("tail_and_spade", ["tail", "spade"], ["tail"])]
    dviews = [views[i] for i in used]
    deep = deep_detail.check(dviews, model, dparts, scale=k, landmarks=lm, whole={"overlap": mean}, log=log)
    for p in deep.parts:
        if p.move is not None:
            p.move = p.move @ np.linalg.pinv(A) / k   # into the dragon's frame (x its left, y back, z up)
    log()
    for ln in deep.report((("to its left", "to its right"), ("back", "forward"), ("up", "down"))):
        log(ln)
    log()
    log("Blender checks: " + ("; ".join(problems) if problems else
                              "no problems (one skin, four feet on the ground, left and right mirror images)"))

    # 5. pictures: drawing, gray model from the same camera, outlines; a preview; the .blend
    tmp = os.path.join(out, "_g.png")
    try:
        sheet_views(scene, ob, shape, views, sc, os.path.join(out, f"{tag}_views.png"), tmp,
                    f"Gray {what} against the sheet: drawing, gray model from the same camera, outlines (green both, "
                    f"red drawing only, blue model only). Outline match {mean:.1%}, worst {worst:.1%}; "
                    f"the sheet's own best {shape['guide_mean']:.1%}.")
    except Exception as e:  # pictures must not stop the checks
        log(f"(views sheet failed: {e})")
    if long_kind:
        T.gray_views(scene, os.path.join(out, f"{tag}_preview.png"),
                     angles=((0, 8), (45, 10), (90, 6), (135, 10), (180, 8), (270, 6), (35, 45), (210, 35)),
                     size=(480, 380), target=(0.0, 0.2, 2.2), distance=17.0)
    else:
        dragon.gray_views(scene, os.path.join(out, f"{tag}_preview.png"),
                          angles=((0, 8), (45, 10), (90, 6), (135, 10), (180, 8), (270, 6), (35, 45), (210, 35)),
                          size=(480, 380), target=(0.0, 0.9, 1.5), distance=11.0)
    if res is not None:
        names = [v.name for v in views]
        show = [names.index(n) for n in ("turn_01", "turn_02", "turn_07") if n in names]
        try:
            inside.depth_sheet(res, os.path.join(out, f"{tag}_inside_depth.png"), show, width=300)
            inside.regions_sheet(res, os.path.join(out, f"{tag}_inside_regions.png"), show[:3], width=380)
        except Exception as e:
            log(f"(inside sheets failed: {e})")
    try:
        deep_detail.sheet(deep, os.path.join(out, f"{tag}_deep_detail.png"))
    except Exception as e:
        log(f"(deep detail sheet failed: {e})")
    log(f"whole gate {time.perf_counter() - T0:.0f} s")
    open(os.path.join(out, f"{tag}_checks.txt"), "w").write("\n".join(lines) + "\n")
    js = {"outline": {"mean": mean, "worst": worst, "per_view": {n: sc[n]["overlap"] for n in sc},
                      "guide_mean": shape["guide_mean"], "guide_worst": shape["guide_worst"]},
          "regions": ({n: {**r, "score": region_scores.get(n)} for n, r in res.rows.items()} if res else {}),
          "deep_detail": {p.part.name: {"score": p.score, "views": len(p.views), "shape": p.shape,
                                        "slide": p.slide_share, "detail": p.detail, "verdict": p.verdict}
                          for p in deep.parts},
          "blender": checks, "problems": problems}
    json.dump(js, open(os.path.join(out, f"{tag}_checks.json"), "w"), indent=1, default=float)
    if "--blend" in sys.argv:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, f"{tag}.blend"))


def sheet_views(scene, ob, shape, views, sc, path, tmp, title, w=300):
    """Each view: the drawing, the gray skin from that view's camera, and the outlines."""
    from mathutils import Matrix
    A = np.array(shape["axes"])
    M = np.eye(4)
    M[:3, :3] = A.T
    M[:3, 3] = shape["origin"]
    ob.matrix_world = Matrix(M.tolist())
    tiles = []
    for v in views:
        cam = ortho_camera(scene, v, shape)
        g = pr.render_gray(scene, cam, v.size, tmp, color=(0.62, 0.62, 0.62), background=(0.93, 0.93, 0.93))
        a, b = v.mask, sc[v.name]["mask"]
        ov = np.full(a.shape + (3,), 235, np.uint8)
        ov[a & b] = (120, 190, 130)
        ov[a & ~b] = (225, 70, 60)
        ov[~a & b] = (70, 110, 230)
        ys, xs = np.nonzero(a | b)
        box = (max(0, xs.min() - 15), max(0, ys.min() - 15), min(a.shape[1], xs.max() + 16), min(a.shape[0], ys.max() + 16))
        h = int(w * (box[3] - box[1]) / (box[2] - box[0]))
        t = Image.new("RGB", (w * 3, h + 20), "white")
        for kk, im in enumerate((Image.fromarray(v.rgb), Image.fromarray(np.asarray(g)), Image.fromarray(ov))):
            t.paste(im.crop(box).resize((w, h), Image.LANCZOS), (kk * w, 20))
        used = v.name in shape["used"]
        ImageDraw.Draw(t).text((4, 3), f"{v.name}   outline {sc[v.name]['overlap']:.1%}   (sheet's own "
                               f"{shape['guide_overlap'][v.name]:.1%}){'' if used else '   check only'}",
                               fill=(0, 0, 0), font=pr._font(13))
        tiles.append(t)
        bpy.data.objects.remove(cam)
    ob.matrix_world = Matrix.Identity(4)
    tw = max(t.size[0] for t in tiles)
    cols = 2
    rows = -(-len(tiles) // cols)
    th = max(t.size[1] for t in tiles)
    sheet = Image.new("RGB", (tw * cols, 34 + th * rows), "white")
    ImageDraw.Draw(sheet).text((8, 8), title, fill=(0, 0, 0), font=pr._font(14))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * tw, 34 + (i // cols) * th))
    sheet.save(path)


def ortho_camera(scene, v, shape):
    """A Blender camera matching the 360 eye's camera for this view."""
    return pr.make_camera(scene, ta.cam_params(np.array(v.cam), shape["lens"], True), name="gate_cam")


if __name__ == "__main__":
    main()
