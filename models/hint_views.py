"""Outline hints on a finished model: where, in cm, its outline differs from the photos.

Loads the model's saved .blend, places it in the eye's space from the model's shape.json (as its
gate did), renders its silhouette from every view's camera, and runs openblendeye.outline_hints
against that view's photo outline. Before this, the checks gave one number per view (% overlap);
now each view also gets ranked, sized hints ("rows 40-55% down: the model sticks out 6 cm past the
photo on the image's right").

    python models/hint_views.py --model human|stocky|fire|storm [--out out/hints]
"""

import json
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from openblendeye import outline_hints as oh, photo_ref as pr, turnaround as ta  # noqa: E402

FILES = "/mnt/project-files/open-blend-eye"
MODELS = {
    # name: (blend, objects to show, shape.json, photo folder, cut threshold, how the frame maps into the eye's space)
    "human": (f"{FILES}/human/human.blend", ["Human", "Eye_L", "Eye_R"], "examples/human/shape.json",
              f"{FILES}/human", 22.0, "scaled"),
    "stocky": (f"{FILES}/character_stocky/stocky.blend", ["Human", "Eye_L", "Eye_R"], "examples/stocky/shape.json",
               f"{FILES}/character_stocky/views", 22.0, "scaled"),
    "fire": (f"{FILES}/dragon_fire/fire_dragon.blend", ["Dragon"], "examples/dragon_fire/shape.json",
             f"{FILES}/dragon_fire/views", 22.0, "axes"),
    "storm": (f"{FILES}/dragon_storm/storm_dragon.blend", ["Dragon"], "examples/dragon_storm/shape.json",
              f"{FILES}/dragon_storm/views", 8.0, "axes"),
}


def frame_matrix(shape, how):
    A, o = np.array(shape["axes"]), np.array(shape["origin"])
    M = np.eye(4)
    M[:3, :3] = A.T / shape["scale"] if how == "scaled" else A.T
    M[:3, 3] = o
    return M


def px_metres(cam_ob, M, centre_m, size):
    """Metres per pixel at the model's middle: the frame's width at that depth over the image width."""
    c = M[:3, :3] @ centre_m + M[:3, 3]
    view = np.array(cam_ob.matrix_world.inverted())
    depth = -(view[:3, :3] @ c + view[:3, 3])[2]
    d = cam_ob.data
    big = max(size)
    if d.type == "ORTHO":
        width = d.ortho_scale
    else:
        width = depth * d.sensor_width / d.lens
    per_px_eye = width / big
    unit = abs(np.linalg.det(M[:3, :3])) ** (1 / 3)      # eye units per metre
    return per_px_eye / unit


def main():
    def arg(n, d=None):
        return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d
    name = arg("--model", "human")
    out = arg("--out", os.path.join(ROOT, "out", "hints", name))
    os.makedirs(out, exist_ok=True)
    blend, names, shape_path, photos, thresh, how = MODELS[name]
    shape = json.load(open(os.path.join(ROOT, shape_path)))
    t0 = time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=blend)
    scene = bpy.context.scene
    for ob in list(scene.objects):
        if ob.type == "MESH" and ob.name not in names:
            ob.hide_render = True
    M = frame_matrix(shape, how)
    for n in names:
        scene.objects[n].matrix_world = Matrix(M.tolist())
    body = scene.objects[names[0]]
    V = np.empty(len(body.data.vertices) * 3)
    body.data.vertices.foreach_get("co", V)
    V = V.reshape(-1, 3)
    centre = (V.min(0) + V.max(0)) / 2
    import glob
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    tmp = os.path.join(out, "_sil.png")
    reps, rows = [], []
    keep = os.path.join(out, "model_masks.npz")      # the renders, kept so a rerun of the hints is quick
    cache = dict(np.load(keep)) if os.path.exists(keep) and "--fresh" not in sys.argv else {}
    for p in paths:
        v = os.path.basename(p)[:7]
        if v not in shape["cams"]:
            continue
        rgb = np.asarray(Image.open(p).convert("RGB"))
        photo = ta.cut_out(rgb, thresh=thresh)
        size = (rgb.shape[1], rgb.shape[0])
        cam = pr.make_camera(scene, ta.cam_params(np.array(shape["cams"][v]), shape["lens"], True), name="HintCam")
        if v in cache:
            model = cache[v]
        else:
            sil = pr.render_gray(scene, cam, size, tmp, color=(1.0, 1.0, 1.0), background=(0.0, 0.0, 0.0))
            model = cache[v] = np.asarray(sil).mean(2) > 12
        pxm = px_metres(cam, M, centre, size)
        rep = oh.hints(photo, model, px_m=pxm, view=v)
        reps.append(rep)
        oh.picture(rep, photo, model, os.path.join(out, f"{v}_hints.png"), rgb=rgb)
        rows.append(f"{v}: overlap {rep['overlap']:.1%}, {len(rep['hints'])} hint(s), {pxm * 100:.2f} cm per pixel")
    if os.path.exists(tmp):
        os.remove(tmp)
    np.savez_compressed(keep, **cache)
    lines = [f"Outline hints for the {name} ({len(reps)} views, {time.perf_counter() - t0:.0f} s)", ""]
    lines += rows + ["", "Biggest differences across all views:"] + ["  " + x for x in oh.across(reps, top=10)] + [""]
    for r in reps:
        lines += [oh.words(r, top=5), ""]
    text = "\n".join(lines)
    open(os.path.join(out, "hints.txt"), "w").write(text + "\n")
    json.dump(reps, open(os.path.join(out, "hints.json"), "w"), indent=1, default=float)
    print(text)
    # one sheet of all the views' pictures
    ims = [Image.open(os.path.join(out, f"{r['view']}_hints.png")) for r in reps]
    if ims:
        w = max(i.size[0] for i in ims)
        h = max(i.size[1] for i in ims)
        cols = 4
        sheet = Image.new("RGB", (w * cols, h * (-(-len(ims) // cols))), "white")
        for k, im in enumerate(ims):
            sheet.paste(im, ((k % cols) * w, (k // cols) * h))
        sheet.save(os.path.join(out, f"{name}_hints_sheet.png"))


if __name__ == "__main__":
    main()
