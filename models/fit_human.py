"""Fit step for the gray human: tune the cameras, carve the guide shape, measure real depth.

    python models/fit_human.py [--photos /mnt/project-files/open-blend-eye/human]

Starts from what the 360 eye solved for the 14 human views (examples/human/cameras.json, from
examples/human/run_human.py) and writes into examples/human:
  shape.json         the man's own frame (x his left, y his back, z up, metres, ground at z = 0),
                     the size chosen for him, the tuned cameras and lens, the landmarks in his frame
  guide.npz          the carved shape (cubes), carved again with the tuned cameras and no misses
  depth_points.npz   spots on his surface measured by the inside eye's point matcher (his frame,
                     metres), with their colour and the view they came from
The scan gives no real size: he is set to 1.78 m from the soles to the top of his cap.
"""

import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import bpy  # noqa: E402,F401
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from openblendeye import cam_tune, inside, turnaround as ta  # noqa: E402

EX = os.environ.get("OBE_HUMAN", os.path.join(ROOT, "examples", "human"))   # one person's folder
HEIGHT_M = float(os.environ.get("OBE_HEIGHT_M", "1.78"))   # soles to the top of the cap (a size chosen for him; the scan gives none)
GROUND_PTS = ("toe_L", "toe_R", "heel_L", "heel_R")


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def load_views(photos, cams=None, lens=None):
    """The 14 views as inside.Photo, with the eye's (or the given) cameras."""
    eye = json.load(open(os.path.join(EX, "cameras.json")))
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    out = []
    for p in paths:
        n = os.path.basename(p)[:7]
        rgb = np.asarray(Image.open(p).convert("RGB"))
        mask = ta.cut_out(rgb, thresh=22.0)
        if cams is None:
            v = eye["views"][n]
            cam = np.array([v[k] for k in ta.PARAMS], float)
        else:
            cam = np.array(cams[n], float)
        out.append(inside.Photo(n, rgb, mask, cam, lens or eye["lens_mm"], pan=True, turn=float(cam[0])))
    return out


def frame(points, top_z):
    """His own frame from the solved landmarks: ground through the marked soles, x toward his
    left hand, z up; the origin on the ground between his feet."""
    P = {k: np.array(v, float) for k, v in points.items()}
    g = float(np.mean([P[k][2] for k in GROUND_PTS]))
    left = P["hand_L"] - P["hand_R"]
    left[2] = 0.0
    left /= np.linalg.norm(left)
    up = np.array([0.0, 0.0, 1.0])
    R = np.stack([left, np.cross(up, left), up])
    feet = np.mean([P[k] for k in GROUND_PTS], 0)
    o = np.array([feet[0], feet[1], g])
    scale = HEIGHT_M / (top_z - g)
    return o, R, scale


def retriangulate(views, cams, lens, eye):
    """The marked landmarks (examples/human/landmarks.json) placed again with the tuned cameras:
    the tune moves the cameras by a few pixels, and the soles and nose move with them."""
    lm = json.load(open(os.path.join(EX, "landmarks.json")))
    names = [v.name for v in views]
    sizes = [v.size for v in views]
    out = {}
    for k in eye["points"]:
        obs = [(i, np.array(lm[n][k], float)) for i, n in enumerate(names) if k in lm.get(n, {})]
        out[k] = np.asarray(ta.triangulate(list(cams), lens, sizes, obs, pan=True), float).reshape(3) \
            if len(obs) >= 2 else np.array(eye["points"][k], float)
    return out


def to_local(W, o, R, scale):
    return (np.asarray(W, float) - o) @ R.T * scale


def to_world(L, o, R, scale):
    return (np.asarray(L, float) / scale) @ R + o


def guide_mesh(hull):
    """The carved cubes as a smooth triangle mesh (eye units)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ob = ta.hull_mesh(hull, smooth=True)
    me = ob.data
    me.calc_loop_triangles()
    V = np.array([v.co[:] for v in me.vertices]) @ np.array(ob.matrix_world)[:3, :3].T + \
        np.array(ob.matrix_world)[:3, 3]
    F = np.array([t.vertices[:] for t in me.loop_triangles])
    return V, F


def main():
    photos = arg("--photos", os.environ.get("OBE_HUMAN_PHOTOS", "/mnt/project-files/open-blend-eye/human"))
    t0 = time.perf_counter()
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)

    eye = json.load(open(os.path.join(EX, "cameras.json")))
    views = load_views(photos)
    gV, gF = [np.array(a) for a in ta_load_obj(os.path.join(EX, "hull.obj"))]
    guide0 = inside.Mesh(gV, gF)
    # 1. camera tune-up from automatic matches between neighbouring views. Not on an orthographic
    # sheet (OBE_ORTHO=1): its drawn views are smooth and only 45 degrees apart, the matches pulled the
    # cameras' distances 1-2% apart (10 px on the figure) and the strict carve fell from 91.7% to 74.1%.
    if os.environ.get("OBE_ORTHO") == "1":
        cams, lens = [v.cam for v in views], views[0].lens
        rep = None
        log("camera tune-up skipped: orthographic sheet, the 360 eye's cameras kept")
    else:
        pairs = cam_tune.match_pairs(views, guide0, log=None)
        cams, lens, rep = cam_tune.tune(views, pairs, fit_lens=True, log=None)
        for ln in rep.lines():
            log(ln)
    views = [inside.Photo(v.name, v.rgb, v.mask, c, lens, pan=True, turn=float(c[0])) for v, c in zip(views, cams)]
    # 2. carve again with the tuned cameras, finer and with no misses
    names = [v.name for v in views]
    tv = [ta.View(v.name, v.size, v.mask, {}, None, v.rgb) for v in views]
    sol = ta.Solution(names, np.array(cams), lens, {k: np.array(p) for k, p in eye["points"].items()},
                      {}, {}, list(names), pan=True)
    hull = ta.carve(tv, sol, res=256, misses=0)
    sc, tot = ta.check_views(tv, sol, hull)
    log(f"guide carved again with the tuned cameras: {int(hull.occ.sum())} cubes, outline overlap "
        f"{tot['mean_overlap']:.1%} on average, worst {tot['min_overlap']:.1%}")
    top = float((hull.centres()[:, 2]).max() + hull.step / 2)
    points = retriangulate(views, cams, lens, eye)
    o, R, scale = frame(points, top)
    log(f"his frame: {scale:.3f} m per eye unit ({HEIGHT_M} m soles to cap top)")
    np.savez_compressed(os.path.join(EX, "guide.npz"), occ=hull.occ, origin=hull.origin, step=hull.step)
    # 3. real depth inside the outline, matched between neighbouring views, near the guide
    V, F = guide_mesh(hull)
    guide = inside.Mesh(V, F)
    maps = {}
    for i in range(len(views)):
        maps[i] = inside.measure_view(views, i, guide, stride=3, near=0.012, far=0.04, steps=48, log=log)
    kept = inside.cross_check(views, maps, tol=0.004)
    log("kept after the cross-check: " + ", ".join(f"{k} {v:.0%}" for k, v in kept.items()))
    Pw, C, I = inside.triangulated_points(views, maps)
    L = to_local(Pw, o, R, scale)
    np.savez_compressed(os.path.join(EX, "depth_points.npz"), P=L, C=C, I=I)
    save_maps(maps, os.path.join(EX, "depth_maps.npz"))
    log(f"{len(L)} measured spots on his surface ({time.perf_counter() - t0:.0f} s)")
    shape = {"about": "The human's frame, cameras and landmarks (models/fit_human.py).",
             "height_m": HEIGHT_M, "origin": o.tolist(), "axes": R.tolist(), "scale": scale,
             "lens": lens, "cams": {n: [float(x) for x in c] for n, c in zip(names, cams)},
             "names": names, "size": list(views[0].size),
             "landmarks": {k: to_local(p, o, R, scale).tolist() for k, p in points.items()},
             "guide_overlap": {n: s["overlap"] for n, s in sc.items()},
             "guide_mean": tot["mean_overlap"], "guide_worst": tot["min_overlap"],
             "camera_tune": ({"before_px": rep.before_px, "after_px": rep.after_px, "matches": rep.matches}
                             if rep is not None else "skipped (orthographic sheet)"),
             "log": lines}
    json.dump(shape, open(os.path.join(EX, "shape.json"), "w"), indent=1)


def save_maps(maps, path):
    """The inside eye's measured depth per view (so the checks need not match again)."""
    out = {}
    for i, dm in maps.items():
        for k in ("px", "z_match", "score", "margin", "confident", "consistent", "z_guide"):
            out[f"{i}_{k}"] = getattr(dm, k)
    np.savez_compressed(path, **out)


def load_maps(path, n):
    d = np.load(path)
    return {i: inside.DepthMap(d[f"{i}_px"], d[f"{i}_z_match"], d[f"{i}_score"], d[f"{i}_margin"],
                               d[f"{i}_confident"], d[f"{i}_consistent"], z_guide=d[f"{i}_z_guide"], stride=3)
            for i in range(n) if f"{i}_px" in d}


def ta_load_obj(path):
    V, F = [], []
    for ln in open(path):
        if ln.startswith("v "):
            V.append([float(t) for t in ln.split()[1:4]])
        elif ln.startswith("f "):
            q = [int(t.split("/")[0]) - 1 for t in ln.split()[1:]]
            for k in range(1, len(q) - 1):
                F.append((q[0], q[k], q[k + 1]))
    return V, F


if __name__ == "__main__":
    main()
