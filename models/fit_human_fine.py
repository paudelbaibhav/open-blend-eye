"""Finer carves for the gray human: the whole of him at 4 mm and the head, feet and hands at
1.5 to 2 mm, with the tuned cameras (examples/human/shape.json). The guide in guide.npz is 7.5 mm
cubes: too coarse for a nose, a chin or a shoe's toe.

    python models/fit_human_fine.py        (writes examples/human/guide_fine.npz)
"""

import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import fit_human  # noqa: E402
from openblendeye import turnaround as ta  # noqa: E402

EX = os.environ.get("OBE_HUMAN", os.path.join(ROOT, "examples", "human"))   # one person's folder
MISSES = int(fit_human.arg("--misses", "0"))
HEAD_MISSES = int(fit_human.arg("--head-misses", str(MISSES)))  # a cube may fall outside this many outlines

# boxes in his frame (metres) and the cube size for each. The head's box was set for the 1.78 m
# first human; it follows the person's height (the 1.65 m stocky man's head starts lower).
H = fit_human.HEIGHT_M / 1.78
BOXES = [
    ("body", None, 0.004),
    ("head", ((-0.17, -0.24, 1.38 * H), (0.15, 0.17, 1.83 * H)), 0.0015),
    ("feet", ((-0.32, -0.24, -0.03), (0.32, 0.24, 0.20)), 0.002),
]


def world_box(lo, hi, shape):
    o, R, s = np.array(shape["origin"]), np.array(shape["axes"]), shape["scale"]
    C = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    W = fit_human.to_world(C, o, R, s)
    return W.min(0), W.max(0)


def main():
    t0 = time.perf_counter()
    shape = json.load(open(os.path.join(EX, "shape.json")))
    photos = fit_human.arg("--photos", os.environ.get("OBE_HUMAN_PHOTOS", "/mnt/project-files/open-blend-eye/human"))
    views = fit_human.load_views(photos, shape["cams"], shape["lens"])
    names = [v.name for v in views]
    tv = [ta.View(v.name, v.size, v.mask, {}, None, v.rgb) for v in views]
    eye = json.load(open(os.path.join(EX, "cameras.json")))
    sol = ta.Solution(names, np.array([shape["cams"][n] for n in names]), shape["lens"],
                      {k: np.array(p) for k, p in eye["points"].items()}, {}, {}, list(names), pan=True)
    g = np.load(os.path.join(EX, "guide.npz"))
    gl = g["origin"] - g["step"]
    gh = g["origin"] + np.array(g["occ"].shape) * g["step"]
    boxes = list(BOXES)
    for name, side in (("hand_L", 1), ("hand_R", -1)):
        # from the finger tip back toward the body (+x for the left hand, -x for the right): the
        # first build boxed the right hand the wrong way and carved mostly empty air past its tip
        tip = np.array(shape["landmarks"][name])
        a, b = tip - side * np.array([0.17, 0.0, 0.0]), tip + side * np.array([0.08, 0.0, 0.0])
        lo, hi = np.minimum(a, b) - (0, 0.12, 0.14), np.maximum(a, b) + (0, 0.12, 0.16)
        boxes.append((name, (tuple(lo), tuple(hi)), 0.002))
    out = {}
    for name, box, cube in boxes:
        lo, hi = (gl, gh) if box is None else world_box(*box, shape)
        res = int(round((hi - lo).max() / (cube / shape["scale"])))
        misses = HEAD_MISSES if name == "head" else MISSES
        hull = ta.carve(tv, sol, bounds=(lo, hi), res=res, misses=misses, refine=box is None)
        out[name + "_occ"] = hull.occ
        out[name + "_origin"] = hull.origin
        out[name + "_step"] = np.array(hull.step)
        print(f"{name}: {cube * 1000:.1f} mm cubes, {hull.occ.shape}, {int(hull.occ.sum())} kept "
              f"({time.perf_counter() - t0:.0f} s)", flush=True)
    out["names"] = np.array([b[0] for b in boxes])
    np.savez_compressed(os.path.join(EX, "guide_fine.npz"), **out)


if __name__ == "__main__":
    main()
