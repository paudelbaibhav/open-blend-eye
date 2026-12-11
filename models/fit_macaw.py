"""Fit the macaw's body sections to the shape the 360 eye carved (step 1 of the macaw build).

The eye's carved shape (the visual hull) is always a bit fatter than the bird: it is what is left
after every photo's outline has cut, and where no photo looks (the back) nothing cuts. So it is
used as a guide: the body is lofted along a smooth spine, each cross-section is the hull's
outline at that point read as a radius per direction, made left/right symmetric about the spine,
smoothed, and later shrunk where the photos say so (models/macaw.py, the outline rounds).

Writes examples/macaw/shape.json with the bird frame (origin at the stand's foot ring, x = the
bird's left, y = back, z = up along the stand), the landmarks in that frame, the camera of every
view, and the body sections.

Run: python models/fit_macaw.py   (re-runs the eye on the photos, about a minute)
"""

import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "examples", "bird"))

from openblendeye import turnaround as ta  # noqa: E402

OUT = os.path.join(ROOT, "examples", "macaw", "shape.json")
NANG = 32          # directions per cross-section
# Body spine in the bird frame (y back, z up), from the base of the neck to the vent. Read off the
# carved shape's side outline; each point is re-centred on its section below.
SPINE = [(-0.13, 0.445), (-0.10, 0.42), (-0.065, 0.39), (-0.03, 0.36), (0.01, 0.325), (0.05, 0.29),
         (0.085, 0.255), (0.12, 0.22), (0.15, 0.19), (0.175, 0.165)]


def frame(points):
    o = np.array(points["stand_foot"])
    up = np.array(points["knob"]) - o
    up /= np.linalg.norm(up)
    left = np.array(points["perch_L"]) - np.array(points["perch_R"])
    left -= up * (left @ up)
    left /= np.linalg.norm(left)
    back = np.cross(up, left)
    return o, np.stack([left, back, up])


def stand_region(c):
    """The stand and perch, and the feet on the perch (built on their own)."""
    x, y, z = c.T
    return (((np.hypot(x, y) < 0.14) & (z < 0.105)) | ((abs(x) < 0.16) & (abs(y) < 0.05) & (z >= 0.1) & (z < 0.19))
            | ((abs(x) < 0.16) & (abs(y) < 0.07) & (z < 0.205)))


def polar(q, nang=NANG, pct=92, rmax=0.2):
    """Radius per direction of a cloud of 2D points (u, v) around (0, 0). Direction 0 is +v."""
    r = np.hypot(q[:, 0], q[:, 1])
    a = np.arctan2(q[:, 0], q[:, 1]) % (2 * np.pi)
    q, r, a = q[r < rmax], r[r < rmax], a[r < rmax]
    out = np.full(nang, np.nan)
    w = 2 * np.pi / nang
    for k in range(nang):
        d = np.abs((a - k * w + np.pi) % (2 * np.pi) - np.pi)
        m = d < w * 0.75
        if m.sum() >= 3:
            out[k] = np.percentile(r[m], pct)
    ok = np.isfinite(out)
    if not ok.all():
        idx = np.arange(nang)
        out = np.interp(idx, idx[ok], out[ok], period=nang)
    return out


def body_sections(vox, spine, nang=NANG):
    sp = np.array([[0.0, y, z] for y, z in spine])
    X = np.array([1.0, 0, 0])
    secs = []
    for i in range(len(sp)):
        a, b = sp[max(i - 1, 0)], sp[min(i + 1, len(sp) - 1)]
        t = (b - a) / np.linalg.norm(b - a)
        n = np.cross(t, X)                      # in the side plane, toward the belly
        n /= np.linalg.norm(n)
        if n[2] > 0:
            n = -n
        # re-centre the spine point on its section: fully side to side, half way (at most 15 mm)
        # front to back, so the hand-read spine stays smooth
        d = (vox - sp[i]) @ t
        q = vox[np.abs(d) < 0.008] - sp[i]
        q = q[np.linalg.norm(q, axis=1) < 0.13]
        uu, vv = q[:, 0], q @ n
        sp[i] = sp[i] + X * (uu.min() + uu.max()) / 2 + n * np.clip((vv.min() + vv.max()) / 4, -0.015, 0.015)
        d = (vox - sp[i]) @ t
        q = vox[np.abs(d) < 0.008] - sp[i]
        r = polar(np.stack([q[:, 0], q @ n], 1), nang, rmax=0.15)
        secs.append(dict(p=sp[i].tolist(), t=t.tolist(), n=n.tolist(), r=r.tolist()))
    # left/right symmetric about the spine: direction k mirrors to -k
    R = np.array([s["r"] for s in secs])
    R = 0.5 * (R + R[:, (-np.arange(nang)) % nang])
    # smooth round each section and along the spine
    for _ in range(2):
        R = 0.25 * np.roll(R, 1, 1) + 0.5 * R + 0.25 * np.roll(R, -1, 1)
    R[1:-1] = 0.25 * R[:-2] + 0.5 * R[1:-1] + 0.25 * R[2:]
    for s, r in zip(secs, R):
        s["r"] = [round(float(x), 5) for x in r]
        s["p"] = [round(float(x), 5) for x in s["p"]]
    return secs


PHOTOS = "/mnt/project-files/open-blend-eye/bird"
INIT_AZ = [0, 90, 125, 147, 165, 180, 200, 218, 294, 320, 340]   # as examples/bird/run_bird.py


def load_views(photos=PHOTOS):
    import glob
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    names = [os.path.basename(p)[:7] for p in paths]
    return ta.load_views(paths, os.path.join(ROOT, "examples", "bird", "landmarks.json"), names=names)


def run_eye(photos=PHOTOS):
    """The same eye run as examples/bird/run_bird.py: lens 35 mm, framing by panning."""
    views = load_views(photos)
    sol, hull, _sc, _tot = ta.run(views, INIT_AZ, res=128, misses=0, init_el=12.0, lens=35.0, fit_lens=False,
                                  pan=True, roll_sigma=0.5, el_sigma=0.5, flag_px=8.0)
    return sol, hull, views


def main(cache=None):
    if cache:
        import pickle
        d = pickle.load(open(cache, "rb"))
        sol, hull = d["sol"], d["hull"]
    else:
        sol, hull, _ = run_eye()
    o, R = frame(sol.points)
    tob = lambda p: (np.asarray(p) - o) @ R.T  # noqa: E731
    c = tob(hull.centres())
    vox = c[~stand_region(c)]
    secs = body_sections(vox, SPINE)
    cams = {}
    for i, n in enumerate(sol.names):
        if np.isfinite(sol.cams[i]).all():
            cams[n] = [float(x) for x in sol.cams[i]]
    shape = dict(
        about="Macaw body fitted to the 360 eye's carved shape. Bird frame: origin at the stand's foot "
              "ring, x = bird's left, y = back, z = up. Units are the eye's own (about 1 m).",
        origin=o.tolist(), axes=R.tolist(), lens=sol.lens, pan=bool(sol.pan), used=list(sol.used),
        cams=cams, landmarks={k: [round(float(x), 5) for x in tob(v)] for k, v in sol.points.items()},
        hull_step=float(hull.step), body=secs)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(shape, open(OUT, "w"), indent=1)
    np.save(os.path.join(ROOT, "out", "macaw_vox.npy"), vox.astype(np.float32)) if os.path.isdir(os.path.join(ROOT, "out")) else None
    print("wrote", OUT, len(secs), "sections")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
