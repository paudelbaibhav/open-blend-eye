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

# how far a pixel must stand out from the backdrop to count as the subject (22 for the fire dragon;
# a pale, furry subject on a light backdrop needs less: the storm dragon uses 8, the backdrop's noise is about 3)
CUT_THRESH = float(os.environ.get("OBE_CUT_THRESH", "22"))

PHOTOS = os.environ.get("OBE_DRAGON_PHOTOS", "/mnt/project-files/open-blend-eye/dragon_fire/views")
ORTHO_LENS = 400.0


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def load_views(photos, landmarks):
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    names = [os.path.basename(p)[:7] for p in paths]
    views = ta.load_views(paths, landmarks, names=names, key=lambda rgb: ta.cut_out(rgb, thresh=CUT_THRESH))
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
    if "foot_FL" not in P and "foot_F" in P:
        return frame_long(P, length)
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


def frame_long(P, length):
    """The frame for a long (serpent) dragon marked with foot midpoints (foot_F between the front feet,
    foot_H between the hind feet; see examples/dragon_storm/landmarks.json). Two foot points can't give
    the ground's sideways tilt, so that comes from the eye's own up (the axis the cameras turn round, z
    in its space). The middle plane is the upright plane that best holds the points that lie on it
    (snout, between the antlers, between the eyes, both foot midpoints, the tail's end): the foot line
    alone turned the dragon 3 degrees, putting its head 0.25 m to one side. Back then runs along that
    plane, tipped so foot_F and foot_H stand at the same height (the sheet draws the hind feet a little
    higher in both side views); the origin is midway between them, on the ground."""
    z = np.array([0.0, 0.0, 1.0])
    mids = [P["snout"], P["foot_F"], P["foot_H"], P["tail"]]
    for a, b in (("horn_L", "horn_R"), ("eye_L", "eye_R")):
        if a in P and b in P:
            mids.append((P[a] + P[b]) / 2)
    M = np.array(mids)[:, :2]
    _, _, vt = np.linalg.svd(M - M.mean(0))
    d = np.array([vt[0][0], vt[0][1], 0.0])
    if d @ (P["foot_H"] - P["foot_F"]) < 0:
        d = -d
    left = np.cross(d, z)
    left /= np.linalg.norm(left)
    back = P["foot_H"] - P["foot_F"]
    back -= left * (back @ left)
    back /= np.linalg.norm(back)
    up = np.cross(left, back)
    if "horn_L" in P and "horn_R" in P and left @ (P["horn_L"] - P["horn_R"]) < 0:
        raise SystemExit("left and right came out mirrored: check the landmark names")
    # the origin: midway between the feet, slid sideways onto the middle plane
    c = np.array(mids).mean(0)
    o = (P["foot_F"] + P["foot_H"]) / 2
    o = o + left * ((c - o) @ left)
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
    kind = "winged" if "foot_FL" in sol.points else "long"
    shape = dict(
        kind=kind,
        about=("Dragon frame: origin on the ground midway between the feet, x = the dragon's left, y = back, z = up, "
               "metres (snout tip to tail tip = length). A model point m is m @ axes + origin in the eye's space. "
               "kind: winged (models/dragon.py) or long (models/long_dragon.py)."),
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
