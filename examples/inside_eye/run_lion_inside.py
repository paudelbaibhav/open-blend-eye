"""Run the inside detail eye and the Deep Detail Check on the gray lion (measure only, no fixes).

    python examples/inside_eye/run_lion_inside.py [--out examples/inside_eye] [--pictures DIR]

Uses the bronze lion's 15 photos and the cameras the 360 eye solved for them (examples/lion), tuned
from automatic matches between neighbouring photos first (openblendeye/cam_tune.py), the
eye's carved shape as the guide for where to search, and the gray lion as it stands (models/lion.py
with examples/lion/params.json), built and smoothed into one skin exactly as models/check_lion.py
builds it. The stone block and the bronze plate are left out of every photo, as in the lion's own
check. Writes:
  inside_report.txt   per region: how much was measured, depth agreement, which way the model is
                      off, shading match, hair (mane) numbers; and the Deep Detail Check per part
  inside_eye.json     the same numbers
  tuned_cameras.json  the cameras after the tune-up from photo matches (cam_tune)
  flow.json           the mane's streak directions lifted onto the measured surface, for hair curves
  inside_eye_depth.png, inside_eye_regions.png, inside_eye_shading.png, deep_detail.png
"""

import copy
import json
import os
import shutil
import sys
import time

T0 = time.perf_counter()
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "models"))

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import check_lion  # noqa: E402
import fit_lion  # noqa: E402
import lion  # noqa: E402
from openblendeye import cam_tune, deep_detail, inside  # noqa: E402

REGIONS = ["face", "mane", "front legs", "hind legs", "belly", "back and flanks", "tail"]
PARTS = ["face", "paw FL", "paw FR", "paw HL", "paw HR"]
SHOW = ["turn_02", "turn_04", "turn_11", "turn_13"]


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def mesh_arrays(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    tri = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tri)
    M = np.array(ob.matrix_world)
    V = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    ev.to_mesh_clear()
    return V, tri.reshape(-1, 3)


def labels(P, shape, objs, scale):
    """Region and part per triangle, from where it sits on the lion (lion frame, eye units)."""
    Vs, Fs, reg, part = [], [], [], []
    n = 0
    for name, (V, F) in objs.items():
        Vl = V / scale
        c = Vl[F].mean(1)
        fn = np.cross(Vl[F[:, 1]] - Vl[F[:, 0]], Vl[F[:, 2]] - Vl[F[:, 0]])
        fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
        r = np.full(len(F), REGIONS.index("back and flanks"))
        p = np.full(len(F), -1)
        if name == "Tail":
            r[:] = REGIONS.index("tail")
        elif name.startswith("Eye"):
            r[:] = REGIONS.index("face")
            p[:] = PARTS.index("face")
        else:
            x, y, z = c[:, 0], c[:, 1], c[:, 2]
            plate = lion.plate_z(shape, y)
            fore = (np.abs(y - P["fore_y"]) < 0.07) & (z < P["elbow"][1] - 0.01) & (y < 0)
            hind = (y > 0.05) & (z < P["knee"][1] - 0.005)
            belly = (z < 0.215) & (fn[:, 2] < -0.35) & ~fore & ~hind
            mane = (y < P["mane_end"]) & ~fore & (z > P["elbow"][1] - 0.01)
            face = lion.face_weight(P, c) > 0.3
            r[mane] = REGIONS.index("mane")
            r[belly] = REGIONS.index("belly")
            r[fore] = REGIONS.index("front legs")
            r[hind] = REGIONS.index("hind legs")
            r[face] = REGIONS.index("face")
            p[face] = PARTS.index("face")
            for leg, (px_, py_) in {"FL": (P["fore_x0"] + P["fore_dx"], P["fore_y"]),
                                    "FR": (P["fore_x0"] - P["fore_dx"], P["fore_y"]),
                                    "HL": (P["hind_x0"] + P["hind_dx"], P["hind_y"]),
                                    "HR": (P["hind_x0"] - P["hind_dx"], P["hind_y"])}.items():
                paw = (np.abs(x - px_) < P["paw_w"] * 1.25) & (np.abs(y - py_) < P["paw_len"] * 1.7) & (z < plate + 0.032)
                p[paw] = PARTS.index("paw " + leg)
        Vs.append(V)
        Fs.append(F + n)
        reg.append(r)
        part.append(p)
        n += len(V)
    return np.concatenate(Vs), np.concatenate(Fs), np.concatenate(reg), np.concatenate(part)


def load_obj(path):
    V, F = [], []
    for ln in open(path):
        if ln.startswith("v "):
            V.append([float(t) for t in ln.split()[1:4]])
        elif ln.startswith("f "):
            q = [int(t.split("/")[0]) - 1 for t in ln.split()[1:]]
            for k in range(1, len(q) - 1):
                F.append((q[0], q[k], q[k + 1]))
    return np.array(V), np.array(F)


def main():
    out = arg("--out", HERE)
    pics = arg("--pictures", "/mnt/project-files/open-blend-eye/animal/inside_eye")
    os.makedirs(out, exist_ok=True)
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)

    # the gray lion as it stands, built as its own check builds it
    P = check_lion.load_params()
    shape = lion.load_shape()
    parts, frames = lion.build(P, shape)
    length_u, _ = lion.spine_length(P, frames)
    scale = lion.LENGTH_M / length_u
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obs = lion.to_blender(parts, scale, shape, bpy.context.scene)
    objs = {k: mesh_arrays(o) for k, o in obs.items()}
    V, F, reg, part = labels(P, shape, objs, scale)
    o, R = np.array(shape["origin"]), np.array(shape["axes"])
    W = (V / scale) @ R + o                                   # into the eye's world units
    model = inside.Mesh(W, F, reg, REGIONS)
    pmodel = inside.Mesh(W, F, np.where(part >= 0, part, len(PARTS)), PARTS + ["other"])
    gV, gF = load_obj(os.path.join(ROOT, "examples", "lion", "hull.obj"))
    guide = inside.Mesh(gV, gF)
    log(f"gray lion: {len(F)} triangles, {scale:.3f} m per eye unit; carved guide {len(gF)} triangles "
        f"({time.perf_counter() - T0:.0f} s)")

    vs = fit_lion.load_views()
    outl0 = check_lion.Outlines(shape, vs)
    solved_mean, solved_min = outl0.mean(outl0.score(parts))
    views = []
    for v in vs:
        if v.name not in shape["used"]:
            continue
        cam = np.array(shape["cams"][v.name], float)
        views.append(inside.Photo(v.name, v.rgb, v.mask, cam, shape["lens"], pan=True, ignore=outl0.ped[v.name],
                                  turn=float(cam[0])))
    log(f"{len(views)} photos (turn_07 left out, as the 360 eye flagged it); outline match with the solved "
        f"cameras {solved_mean:.1%} (worst {solved_min:.1%})")

    # the landmark cameras are a few pixels off, too much for depth from matching: tune them first
    pairs = cam_tune.match_pairs(views, guide, log=None)
    cams, lens, rep = cam_tune.tune(views, pairs, log=None)
    for ln in rep.lines():
        log(ln)
    tuned = copy.deepcopy(shape)
    for v, c in zip(views, cams):
        tuned["cams"][v.name] = [float(x) for x in c]
    json.dump({"lens": lens, "cams": {v.name: tuned["cams"][v.name] for v in views}, "about": rep.lines()[0]},
              open(os.path.join(out, "tuned_cameras.json"), "w"), indent=1)
    outl = check_lion.Outlines(tuned, vs)
    whole_mean, whole_min = outl.mean(outl.score(parts))
    views = [inside.Photo(v.name, v.rgb, v.mask, c, lens, pan=True, ignore=outl.ped[v.name], turn=float(c[0]))
             for v, c in zip(views, cams)]
    log(f"outline match with the tuned cameras {whole_mean:.1%} (worst {whole_min:.1%})")

    bars = inside.Bars(depth_tol=0.02 / scale, within=0.70, shade_corr=0.30, flat_ratio=0.55, min_spots=60)
    res = inside.run(views, model, guide, scale=scale, stride=2, near=0.015, far=0.10, steps=64, bars=bars,
                     hair=("mane",), log=log)
    log("")
    for ln in res.report():
        log(ln)
    names = [v.name for v in views]
    show = [names.index(n) for n in SHOW if n in names]
    inside.depth_sheet(res, os.path.join(out, "inside_eye_depth.png"), show, width=300)
    inside.regions_sheet(res, os.path.join(out, "inside_eye_regions.png"), show[:3], width=420)
    inside.shading_sheet(res, os.path.join(out, "inside_eye_shading.png"), show, width=260)
    inside.save_flow(res, os.path.join(out, "flow.json"))

    # Deep Detail Check: the face and the four paws, each zoomed in
    log("")
    lm = json.load(open(os.path.join(ROOT, "examples", "lion", "landmarks.json")))
    dparts = [deep_detail.Part("face", ["face"], ["nose"])] + [deep_detail.Part(p, [p]) for p in PARTS[1:]]
    deep = deep_detail.check(views, pmodel, dparts, scale=scale, landmarks=lm,
                             whole={"overlap": whole_mean}, log=log)
    words = (("to its left", "to its right"), ("back", "forward"), ("up", "down"))
    # the 3D move in the lion's own axes (left, back, up)
    for p in deep.parts:
        if p.move is not None:
            p.move = R @ p.move
    log("")
    for ln in deep.report(words):
        log(ln)
    deep_detail.sheet(deep, os.path.join(out, "deep_detail.png"))

    log("")
    log(f"whole run {time.perf_counter() - T0:.0f} s")
    open(os.path.join(out, "inside_report.txt"), "w").write("\n".join(lines) + "\n")
    js = res.to_json()
    js["deep_detail"] = {p.part.name: {"score": p.score, "views": len(p.views), "shape": p.shape, "slide": p.slide_share,
                                       "detail": p.detail, "verdict": p.verdict,
                                       "move_m": None if p.move is None else [float(c * scale) for c in p.move]}
                         for p in deep.parts}
    js["whole_outline"] = {"mean": whole_mean, "worst": whole_min, "solved_cameras_mean": solved_mean}
    js["camera_tune"] = {"before_px": rep.before_px, "after_px": rep.after_px, "matches": rep.matches}
    json.dump(js, open(os.path.join(out, "inside_eye.json"), "w"), indent=1, default=float)
    if pics:
        os.makedirs(pics, exist_ok=True)
        for f in ("inside_eye_depth.png", "inside_eye_regions.png", "inside_eye_shading.png", "deep_detail.png",
                  "inside_report.txt"):
            shutil.copy(os.path.join(out, f), os.path.join(pics, f))


if __name__ == "__main__":
    main()
