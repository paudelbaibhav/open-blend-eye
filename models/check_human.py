"""Check the gray human against the 14 views: outlines, the inside eye and the Deep Detail Check.

    python models/check_human.py [--params examples/human/params.json] [--out out/human] [--tag round0]
                                 [--pictures DIR] [--sheets]

Builds the gray human (models/human.py) and looks at him through the 14 tuned cameras
(examples/human/shape.json, from models/fit_human.py):
  1. outlines: the model rendered from each view's camera against the photo's cut-out
     (overlap = both / either), mean and worst over the 14 views
  2. the inside eye: the depth the point matcher measured inside the outline (examples/human/
     depth_maps.npz) against the model's depth, and the photo's light and dark against the model
     lit to match, per region (face, head, hoodie, forearms, hands, shorts, legs, shoes)
  3. the Deep Detail Check: the face, both ears, both hands and both sneakers, each zoomed in
  4. plain checks in Blender: soles on the ground, no part floating, his size
Writes <tag>_checks.txt and <tag>_checks.json into --out, and with --sheets the pictures:
<tag>_views.png (every view: photo, gray model from the same camera, outlines), the inside eye's
depth, regions and shading sheets and the Deep Detail sheet.
"""

import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import fit_human  # noqa: E402
import human  # noqa: E402
from openblendeye import deep_detail, inside, photo_ref as pr, turnaround as ta  # noqa: E402

T0 = time.perf_counter()
PHOTOS = os.environ.get("OBE_HUMAN_PHOTOS", "/mnt/project-files/open-blend-eye/human")
SHOW = ["turn_00", "turn_03", "turn_07", "turn_11"]   # for 14 views; other sets show four spread round


def sheet_cols(n):
    """Tiles per row in the views sheet: 7 for the first human's 14 views, two rows for up to 8."""
    return 7 if n > 8 else max(1, -(-n // 2))


def show_names(names):
    if all(n in names for n in SHOW):
        return SHOW
    k = len(names)
    return [names[int(round(i * k / 4)) % k] for i in range(4)]
WORDS = (("to his left", "to his right"), ("back", "forward"), ("up", "down"))


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def world_matrix(shape):
    """His frame (metres) into the eye's world units, as a Blender matrix."""
    R, o, s = np.array(shape["axes"]), np.array(shape["origin"]), shape["scale"]
    M = np.eye(4)
    M[:3, :3] = R.T / s
    M[:3, 3] = o
    return Matrix(M.tolist())


def silhouettes(scene, shape, names, size):
    """The model's outline from every view's camera (a flat white render on black)."""
    out, gray = {}, {}
    tmp = os.path.join(arg("--out", os.path.join(ROOT, "out", "human")), "_sil.png")
    for n in names:
        cam = photo_ref_camera(scene, shape, n)
        a = pr.render_gray(scene, cam, size, tmp, color=(1.0, 1.0, 1.0), background=(0.0, 0.0, 0.0))
        out[n] = a.mean(2) > 12
    os.remove(tmp)
    return out, gray


def photo_ref_camera(scene, shape, n):
    return pr.make_camera(scene, ta.cam_params(np.array(shape["cams"][n]), shape["lens"], True), name="ViewCam")


def overlap(a, b):
    both, either = (a & b).sum(), (a | b).sum()
    return float(both / max(either, 1)), float((a & ~b).sum() / max(a.sum(), 1)), float((b & ~a).sum() / max(a.sum(), 1))


def blender_checks(obs, P):
    """Soles on the ground, nothing floating, his size (his frame, metres)."""
    V, F = human.mesh_arrays(obs["Human"])
    out = {}
    out["height_m"] = float(V[:, 2].max())
    out["lowest_m"] = float(V[:, 2].min())
    sole = V[:, 2] < 0.002
    out["sole_points"] = int(sole.sum())
    out["span_m"] = float(V[:, 0].max() - V[:, 0].min())
    # one piece? count the skin's separate pieces
    me = obs["Human"].data
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    seen, pieces = set(), 0
    for v in bm.verts:
        if v.index in seen:
            continue
        pieces += 1
        stack = [v]
        seen.add(v.index)
        while stack:
            x = stack.pop()
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index)
                    stack.append(y)
    bm.free()
    out["skin_pieces"] = pieces
    problems = []
    if out["lowest_m"] < -0.001:
        problems.append(f"goes {-out['lowest_m'] * 100:.1f} cm under the ground")
    if out["sole_points"] < 200:
        problems.append("the soles don't stand on the ground")
    if pieces > 1:
        problems.append(f"the skin is in {pieces} pieces (something floats)")
    return out, problems


def views_sheet(views, gray, sil, scores, path, w=230, cols=7, title=""):
    """Each view: the photo, the gray model from the same camera, and the outlines over each other."""
    tiles = []
    # one frame for every tile: round what any photo or model outline covers (the first human's
    # 784 x 950 views gave (60, 0, 724, 950))
    ys, xs = np.nonzero(np.logical_or.reduce([v.mask | sil[v.name] for v in views]))
    H0, W0 = views[0].mask.shape
    box = (max(0, xs.min() - 20), max(0, ys.min() - 20), min(W0, xs.max() + 21), min(H0, ys.max() + 21))
    for v in views:
        ph = Image.fromarray(v.rgb).crop(box)
        gm = Image.fromarray(gray[v.name]).crop(box)
        a, b = v.mask, sil[v.name]
        ov = np.full(a.shape + (3,), 235, np.uint8)
        ov[a & b] = (120, 190, 130)
        ov[a & ~b] = (225, 70, 60)
        ov[~a & b] = (70, 110, 230)
        ov = Image.fromarray(ov).crop(box)
        h = int(w * (box[3] - box[1]) / (box[2] - box[0]))
        t = Image.new("RGB", (w * 3, h + 18), "white")
        for k, im in enumerate((ph, gm, ov)):
            t.paste(im.resize((w, h), Image.LANCZOS), (k * w, 18))
        ImageDraw.Draw(t).text((4, 2), f"{v.name}   outline {scores[v.name]:.1%}", fill=(0, 0, 0), font=pr._font(13))
        tiles.append(t)
    cols = min(cols, len(tiles))
    rows = (len(tiles) + 1) // 2 if cols == 2 else -(-len(tiles) // cols)
    tw, th = tiles[0].size
    head = 30
    out = Image.new("RGB", (tw * 2, head + th * rows) if cols == 2 else (tw * cols, head + th * rows), "white")
    ImageDraw.Draw(out).text((8, 7), title, fill=(0, 0, 0), font=pr._font(15))
    for i, t in enumerate(tiles):
        c = 2 if cols == 2 else cols
        out.paste(t, ((i % c) * tw, head + (i // c) * th))
    out.save(path)


def main():
    out = arg("--out", os.path.join(ROOT, "out", "human"))
    tag = arg("--tag", "check")
    os.makedirs(out, exist_ok=True)
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)

    P = human.load_params(arg("--params", None))
    shape = human.load_shape()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    parts = human.build(P, shape)
    obs = human.to_blender(parts, scene, P)
    frames = human.build.frames
    objs = {k: human.mesh_arrays(o) for k, o in obs.items()}
    V, F, reg, part = human.labels(P, shape, objs, frames, human.build.measures)
    log(f"gray human: {len(F)} triangles ({time.perf_counter() - T0:.0f} s)")
    checks, problems = blender_checks(obs, P)
    log(f"height {checks['height_m']:.3f} m (soles to cap top), hands {checks['span_m']:.2f} m apart, "
        f"skin in {checks['skin_pieces']} piece(s)")

    # 1. outlines, rendered from every view's camera
    M = world_matrix(shape)
    for o in obs.values():
        o.matrix_world = M
    views = fit_human.load_views(PHOTOS, shape["cams"], shape["lens"])
    size = tuple(shape["size"])
    sil, _ = silhouettes(scene, shape, [v.name for v in views], size)
    scores = {}
    for v in views:
        scores[v.name], miss, extra = overlap(v.mask, sil[v.name])
    mean, worst = float(np.mean(list(scores.values()))), float(np.min(list(scores.values())))
    log(f"outline match over {len(views)} views: {mean:.1%} (worst {worst:.1%}, {min(scores, key=scores.get)}); "
        f"the carved guide itself {shape['guide_mean']:.1%} (worst {shape['guide_worst']:.1%})")
    log("  " + ", ".join(f"{n[-2:]} {s:.1%}" for n, s in scores.items()))

    if "--quick" in sys.argv:
        # a quick look while changing the template: outlines and the gray views only
        gray = {}
        tmp = os.path.join(out, "_g.png")
        for v in views:
            gray[v.name] = pr.render_gray(scene, photo_ref_camera(scene, shape, v.name), size, tmp,
                                          color=(0.62, 0.62, 0.62), background=(0.93, 0.93, 0.93))
        os.remove(tmp)
        views_sheet(views, gray, sil, scores, os.path.join(out, f"{tag}_views.png"), cols=sheet_cols(len(views)),
                    title=f"Outline match {mean:.1%}, worst {worst:.1%} (green both, red photo only, blue model only)")
        open(os.path.join(out, f"{tag}_checks.txt"), "w").write("\n".join(lines) + "\n")
        return

    # 2. the inside eye, on the depth measured once by models/fit_human.py
    W = human.to_world(V, shape)
    rnames, pnames = human.region_names(P)
    model = inside.Mesh(W, F, reg, rnames)
    pmodel = inside.Mesh(W, F, np.where(part >= 0, part, len(pnames)), pnames + ["other"])
    scale = shape["scale"]
    maps = fit_human.load_maps(os.path.join(human.EX, "depth_maps.npz"), len(views))
    bars = inside.Bars(depth_tol=0.02 / scale, within=0.70, shade_corr=0.30, flat_ratio=0.55, min_spots=60)
    res = inside.Result(views, model.names, scale, bars=bars)
    res.maps = maps
    for i, dm in maps.items():
        dm.z_model, dm.n_model, dm.region = inside.model_at(views[i], model, dm.px)
    for i in range(len(views)):
        res.shades[i] = inside.shading_check(views[i], model)
    res.rows = inside.region_scores(views, maps, res.shades, model.names, scale, bars)
    log("")
    for ln in res.report():
        log(ln)
    region_scores = {n: inside.region_score(r, bars) for n, r in res.rows.items()}

    # 3. the Deep Detail Check
    log("")
    lm = json.load(open(os.path.join(human.EX, "landmarks.json")))
    lm = {k: v for k, v in lm.items() if not k.startswith("_")}
    dparts = [deep_detail.Part("face", ["face"], ["nose"]),
              deep_detail.Part("ear_L", ["ear_L"], ["ear_L"]), deep_detail.Part("ear_R", ["ear_R"], ["ear_R"]),
              deep_detail.Part("hand_L", ["hand_L"], ["hand_L"]), deep_detail.Part("hand_R", ["hand_R"], ["hand_R"]),
              deep_detail.Part(pnames[5], [pnames[5]], ["toe_L", "heel_L"]),
              deep_detail.Part(pnames[6], [pnames[6]], ["toe_R", "heel_R"])]
    deep = deep_detail.check(views, pmodel, dparts, scale=scale, landmarks=lm, whole={"overlap": mean}, log=log)
    R = np.array(shape["axes"])
    for p in deep.parts:
        if p.move is not None:
            p.move = R @ p.move
    log("")
    for ln in deep.report(WORDS):
        log(ln)
    log("")
    log("Blender checks: " + ("; ".join(problems) if problems else "no problems (soles on the ground, one skin)"))
    log(f"whole check {time.perf_counter() - T0:.0f} s")
    open(os.path.join(out, f"{tag}_checks.txt"), "w").write("\n".join(lines) + "\n")
    js = {"outline": {"mean": mean, "worst": worst, "per_view": scores},
          "regions": {n: {**r, "score": region_scores[n]} for n, r in res.rows.items()},
          "deep_detail": {p.part.name: {"score": p.score, "views": len(p.views), "shape": p.shape,
                                        "slide": p.slide_share, "detail": p.detail, "verdict": p.verdict,
                                        "move_m": None if p.move is None else [float(c * scale) for c in p.move]}
                          for p in deep.parts},
          "blender": checks, "problems": problems, "params": {k: v for k, v in P.items()}}
    json.dump(js, open(os.path.join(out, f"{tag}_checks.json"), "w"), indent=1, default=float)

    if "--sheets" in sys.argv:
        gray = {}
        tmp = os.path.join(out, "_g.png")
        for v in views:
            gray[v.name] = pr.render_gray(scene, photo_ref_camera(scene, shape, v.name), size, tmp,
                                          color=(0.62, 0.62, 0.62), background=(0.93, 0.93, 0.93))
        os.remove(tmp)
        views_sheet(views, gray, sil, scores, os.path.join(out, f"{tag}_views.png"), cols=sheet_cols(len(views)),
                    title=f"Gray human against the {len(views)} views: photo, gray model from the same camera, outlines "
                          f"(green both, red photo only, blue model only). Outline match {mean:.1%}, worst {worst:.1%}.")
        names = [v.name for v in views]
        show = [names.index(n) for n in show_names(names)]
        inside.depth_sheet(res, os.path.join(out, f"{tag}_inside_depth.png"), show, width=260)
        inside.regions_sheet(res, os.path.join(out, f"{tag}_inside_regions.png"), show[:3], width=360)
        inside.shading_sheet(res, os.path.join(out, f"{tag}_inside_shading.png"), show, width=240)
        deep_detail.sheet(deep, os.path.join(out, f"{tag}_deep_detail.png"))
    if "--blend" in sys.argv:
        for o in obs.values():
            o.matrix_world = Matrix.Identity(4)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, f"{tag}.blend"))


if __name__ == "__main__":
    main()
