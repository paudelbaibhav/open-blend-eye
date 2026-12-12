"""The fire dragon's eye run, frame and guide shape (step 19).

    python models/fit_dragon.py [--photos DIR] [--example dragon_fire] [--length 6.0]

Runs the 360 eye on the cut views exactly as examples/dragon_fire/run_dragon.py does (an
orthographic drawn sheet: a long fixed lens, level cameras, every turn held within 3 degrees of its
45 degree step), carves the guide shape strictly (no misses, the views the eye used) and writes
examples/<example>/shape.json:

  the dragon frame: origin on the ground midway between the four feet, x = the dragon's left,
  y = back (toward the tail), z = up, in metres, scaled so the snout tip and the tail's spade tip
  stand --length apart (6 m from the prompt);
  every view's camera, the 3D landmarks in the frame, and the guide's own outline match per view
  (the bar: drawn views don't quite agree, so no single shape can beat the guide by much);

and guide.npz (the guide's cube centres in the frame, and its cube size).
"""

import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from openblendeye import turnaround as ta  # noqa: E402

PHOTOS = os.environ.get("OBE_DRAGON_PHOTOS", "/mnt/project-files/open-blend-eye/dragon_fire/views")
ORTHO_LENS = 400.0


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def load_views(photos, landmarks):
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    names = [os.path.basename(p)[:7] for p in paths]
    views = ta.load_views(paths, landmarks, names=names, key=lambda rgb: ta.cut_out(rgb, thresh=22.0))
    for v, p in zip(views, paths):
        v.path = p
    return views


def run_eye(views, step=45.0, el=5.0, az_sigma=3.0, res=160):
    init_az = [step * i for i in range(len(views))]
    return ta.run(views, init_az, res=res, misses=1, pan=True, roll_sigma=0.5, el_sigma=0.5, flag_px=8.0,
                  init_el=el, lens=ORTHO_LENS, fit_lens=False, init_dist=ORTHO_LENS / 50.0,
                  el_abs_sigma=2.0, az_sigma=az_sigma)


def frame(points, length):
    """Origin midway between the feet on the ground; x = the dragon's left, y = back, z = up; and the
    factor that turns the eye's units into metres (snout tip to spade tip = length)."""
    P = {k: np.asarray(v, float) for k, v in points.items()}
    feet = np.array([P[k] for k in ("foot_FL", "foot_FR", "foot_HL", "foot_HR")])
    o = feet.mean(0)
    _, _, vt = np.linalg.svd(feet - o)
    up = vt[2] / np.linalg.norm(vt[2])
    if up @ (P["horn_L"] - o) < 0:
        up = -up
    back = (P["foot_HL"] + P["foot_HR"]) / 2 - (P["foot_FL"] + P["foot_FR"]) / 2
    back -= up * (back @ up)
    back /= np.linalg.norm(back)
    left = np.cross(back, up)
    if left @ (P["foot_FL"] - P["foot_FR"]) < 0:      # the marks name the dragon's own left
        raise SystemExit("left and right came out mirrored: check the landmark names")
    k = length / np.linalg.norm(P["snout"] - P["tail"])
    return o, np.stack([left, back, up]), k


def main():
    ex = os.path.join(ROOT, "examples", arg("--example", "dragon_fire"))
    photos = arg("--photos", PHOTOS)
    length = float(arg("--length", "6.0"))
    views = load_views(photos, os.path.join(ex, "landmarks.json"))
    sol, _h, _sc, tot = run_eye(views)
    print("eye: used", sol.used, "flagged", list(sol.flagged), f"mean {tot['mean_overlap']:.1%}")
    hull = ta.carve(views, sol, res=int(arg("--res", "192")), misses=0)
    sc, gt = ta.check_views(views, sol, hull)
    gov = {n: round(float(s["overlap"]), 4) for n, s in sc.items()}
    print("guide overlap", gov, f"mean {gt['mean_overlap']:.1%} worst {gt['min_overlap']:.1%}")
    o, R, k = frame(sol.points, length)
    tob = lambda p: (np.asarray(p) - o) @ R.T * k  # noqa: E731
    vox = tob(hull.centres())
    cams = {n: [float(x) for x in sol.cams[i]] for i, n in enumerate(sol.names) if np.isfinite(sol.cams[i]).all()}
    st = sol.stations()
    shape = dict(
        about="Fire dragon frame: origin on the ground midway between the four feet, x = the dragon's left, y = back, "
              "z = up, metres (snout tip to spade tip = length). A model point m is m @ axes + origin in the eye's space.",
        origin=o.tolist(), axes=(R / k).tolist(), scale=float(k), length=length, lens=sol.lens, pan=bool(sol.pan),
        used=list(sol.used), flagged={n: w for n, w in sol.flagged.items()}, cams=cams,
        stations={n: [round(float(x), 2) for x in st[i]] for i, n in enumerate(sol.names)},
        landmarks={kk: [round(float(x), 4) for x in tob(v)] for kk, v in sol.points.items()},
        guide_overlap=gov, guide_mean=round(float(gt["mean_overlap"]), 4), guide_worst=round(float(gt["min_overlap"]), 4),
        hull_step=float(hull.step * k), size=list(views[0].size))
    json.dump(shape, open(os.path.join(ex, "shape.json"), "w"), indent=1)
    np.savez_compressed(os.path.join(ex, "guide.npz"), vox=vox.astype(np.float32), step=float(hull.step * k))
    print("landmarks in the frame (m):")
    for kk, v in sorted(shape["landmarks"].items()):
        print(f"  {kk:8s} {v}")
    print("guide box (m):", vox.min(0).round(2), vox.max(0).round(2), len(vox), "cubes of", round(hull.step * k, 4))


if __name__ == "__main__":
    main()
