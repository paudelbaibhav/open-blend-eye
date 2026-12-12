"""Fit the lion's body sections to the shape the 360 eye carved (step 1 of the lion build).

The eye's carved shape (the visual hull) is a little fatter than the lion everywhere, and it
cannot see between legs that hide each other in most photos. So it is used as a guide only:
the torso's cross-sections along a smooth spine (above a belly line, so the legs are left out,
made left/right symmetric and smoothed) give the spine and its length, and the carved skin above
that belly line becomes the body, pulled in later where the photos say (models/check_lion.py,
the outline rounds). Head details, legs, paws and tail are built on their own in models/lion.py.

The statue stands on a stone block and a bronze ground plate. Both are cut away: the lion frame
puts its origin at the middle of the block's top (from the four marked top corners), x = the
lion's left (the plaque side), y = back (toward the tail), z = up. The plate's top is read off
the carved shape here (it rises under the front paws) so the paws can stand on it and the
outline check can mask the block and plate out of every photo.

Writes examples/lion/shape.json with the frame, the landmarks in that frame, the camera of every
view, the plate, and the body sections; and examples/lion/body_skin.npz, the carved shape above
the belly line (torso, neck, mane, head) as a smooth skin, which models/lion.py pulls in where
the photos say and builds on.

Run: python models/fit_lion.py   (re-runs the eye on the photos, about two minutes)
"""

import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from openblendeye import turnaround as ta  # noqa: E402
from fit_macaw import polar  # noqa: E402

OUT = os.path.join(ROOT, "examples", "lion", "shape.json")
PHOTOS = "/mnt/project-files/open-blend-eye/animal/lion"
LANDMARKS = os.path.join(ROOT, "examples", "lion", "landmarks.json")
INIT_AZ = [24 * i for i in range(15)]      # as examples/lion/run_lion.py
BACKDROP = (25, 28, 35)
NANG = 32

# Torso spine in the lion frame (y back, z up), from behind the head to the rump. Read off the
# carved shape's side outline; each point is re-centred on its section below.
SPINE = [(-0.265, 0.300), (-0.225, 0.290), (-0.180, 0.278), (-0.130, 0.262), (-0.080, 0.250),
         (-0.030, 0.243), (0.020, 0.240), (0.070, 0.237), (0.115, 0.233), (0.155, 0.228), (0.185, 0.222)]
# Belly line: below it the carved shape is legs (and the gap the photos could not carve between
# them), so the sections only take what is above it.
BELLY = [(-0.30, 0.250), (-0.25, 0.215), (-0.20, 0.185), (-0.15, 0.170), (-0.10, 0.160), (-0.04, 0.175),
         (0.02, 0.185), (0.08, 0.190), (0.13, 0.185), (0.17, 0.180), (0.21, 0.190)]


def frame(points):
    """Origin at the middle of the stone block's top; x = the lion's left (plaque side), y = back,
    z = up."""
    P = {k: np.asarray(v, float) for k, v in points.items()}
    o = np.mean([P[k] for k in ("T_HM", "T_HP", "T_TM", "T_TP")], 0)
    left = (P["T_HP"] + P["T_TP"]) / 2 - (P["T_HM"] + P["T_TM"]) / 2
    left /= np.linalg.norm(left)
    back = (P["T_TM"] + P["T_TP"]) / 2 - (P["T_HM"] + P["T_HP"]) / 2
    back -= left * (back @ left)
    back /= np.linalg.norm(back)
    up = np.cross(left, back)
    if up @ (P["nose"] - o) < 0:
        up, left = -up, -left
    return o, np.stack([left, back, up])


def belly_z(y):
    b = np.array(BELLY)
    return np.interp(y, b[:, 0], b[:, 1])


def plate(vox, step):
    """Top of the bronze ground plate along the lion, read beside the legs (|x| 0.06 to 0.08),
    where only the plate is carved: y stations and heights."""
    ys = np.arange(-0.22, 0.225, 0.02)
    tops = []
    for y in ys:
        best = []
        for xs in (-0.07, 0.07):
            s = vox[(np.abs(vox[:, 0] - xs) < 0.008) & (np.abs(vox[:, 1] - y) < 0.006) & (vox[:, 2] > -0.01)
                    & (vox[:, 2] < 0.12)]
            if len(s):
                z = np.sort(np.unique(np.round(s[:, 2] / step))) * step
                top = z[0]
                for a in z[1:]:
                    if a - top < step * 1.5:
                        top = a
                    else:
                        break
                best.append(top)
        tops.append(float(np.median(best)) if best else np.nan)
    tops = np.array(tops)
    ok = np.isfinite(tops)
    tops = np.interp(ys, ys[ok], tops[ok])
    tops = np.convolve(np.pad(tops, 1, mode="edge"), [0.25, 0.5, 0.25], "valid")
    return [[round(float(y), 3), round(float(t + step / 2), 4)] for y, t in zip(ys, tops)]


def body_sections(vox, spine, nang=NANG):
    sp = np.array([[0.0, y, z] for y, z in spine])
    X = np.array([1.0, 0, 0])
    body = vox[vox[:, 2] > belly_z(vox[:, 1])]
    secs = []
    for i in range(len(sp)):
        a, b = sp[max(i - 1, 0)], sp[min(i + 1, len(sp) - 1)]
        t = (b - a) / np.linalg.norm(b - a)
        n = np.cross(t, X)
        n /= np.linalg.norm(n)
        if n[2] > 0:
            n = -n
        d = (body - sp[i]) @ t
        q = body[np.abs(d) < 0.008] - sp[i]
        q = q[np.linalg.norm(q, axis=1) < 0.16]
        uu, vv = q[:, 0], q @ n
        sp[i] = sp[i] + X * (uu.min() + uu.max()) / 2 + n * np.clip((vv.min() + vv.max()) / 4, -0.015, 0.015)
        d = (body - sp[i]) @ t
        q = body[np.abs(d) < 0.008] - sp[i]
        r = polar(np.stack([q[:, 0], q @ n], 1), nang, rmax=0.16)
        secs.append(dict(p=sp[i].tolist(), t=t.tolist(), n=n.tolist(), r=r.tolist()))
    R = np.array([s["r"] for s in secs])
    R = 0.5 * (R + R[:, (-np.arange(nang)) % nang])
    for _ in range(2):
        R = 0.25 * np.roll(R, 1, 1) + 0.5 * R + 0.25 * np.roll(R, -1, 1)
    R[1:-1] = 0.25 * R[:-2] + 0.5 * R[1:-1] + 0.25 * R[2:]
    for s, r in zip(secs, R):
        s["r"] = [round(float(x), 5) for x in r]
        s["p"] = [round(float(x), 5) for x in s["p"]]
    return secs


def body_skin(hull, o, R, out):
    """The carved shape above the belly line (torso, neck, mane and head; no legs, no plate, no
    tail), as a smooth closed skin in the lion frame: the cubes' outer faces, remeshed, smoothed
    and thinned in Blender. Saved to `out` (.npz: V, F with triangles padded to four)."""
    import copy
    import bpy
    idx = np.argwhere(hull.occ)
    c = (hull.origin + idx * hull.step - o) @ R.T
    keep = (c[:, 2] > belly_z(c[:, 1])) & (c[:, 1] < 0.20) & (c[:, 2] > 0.06)
    h2 = copy.copy(hull)
    h2.occ = np.zeros_like(hull.occ)
    h2.occ[tuple(idx[keep].T)] = True
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ob = ta.hull_mesh(h2, smooth=True)
    sm = ob.modifiers.new("smooth", "SMOOTH")
    sm.factor, sm.iterations = 0.7, 12
    dm = ob.modifiers.new("thin", "DECIMATE")
    dm.ratio = 0.25
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    V = (np.array([v.co[:] for v in me.vertices]) - o) @ R.T
    F = np.array([list(p.vertices) + [p.vertices[-1]] * (4 - len(p.vertices)) for p in me.polygons])
    np.savez_compressed(out, V=V.astype(np.float32), F=F.astype(np.int32))
    return len(V), len(F)


def load_views(photos=PHOTOS):
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    names = [os.path.basename(p)[:7] for p in paths]
    views = ta.load_views(paths, LANDMARKS, names=names,
                          key=lambda rgb: ta.cut_out(rgb, thresh=8.0, open_px=1, close_px=2, backdrop=BACKDROP))
    for v, p in zip(views, paths):
        v.path = p
    return views


def run_eye(photos=PHOTOS, res=192):
    """The same eye run as examples/lion/run_lion.py, carved finer (192 voxels across)."""
    views = load_views(photos)
    sol, hull, _sc, _tot = ta.run(views, INIT_AZ, res=res, misses=0, init_el=12.0, lens=35.0, fit_lens=False,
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
    vox = tob(hull.centres())
    secs = body_sections(vox, SPINE)
    cams = {n: [float(x) for x in sol.cams[i]] for i, n in enumerate(sol.names) if np.isfinite(sol.cams[i]).all()}
    lm = {k: [round(float(x), 5) for x in tob(v)] for k, v in sol.points.items()}
    shape = dict(
        about="Lion torso fitted to the 360 eye's carved shape. Lion frame: origin at the middle of the stone "
              "block's top, x = the lion's left (plaque side), y = back, z = up. Units are the eye's own "
              "(the lion is about 0.55 long nose to rump).",
        origin=o.tolist(), axes=R.tolist(), lens=sol.lens, pan=bool(sol.pan), used=list(sol.used),
        cams=cams, landmarks=lm, hull_step=float(hull.step), plate=plate(vox, hull.step),
        block=dict(top=[[lm[k][0], lm[k][1]] for k in ("T_HM", "T_HP", "T_TP", "T_TM")],
                   bottom=[[lm[k][0], lm[k][1]] for k in ("B_HM", "B_HP", "B_TP", "B_TM")],
                   bottom_z=float(np.mean([lm[k][2] for k in ("B_HM", "B_HP", "B_TP", "B_TM")]))),
        body=secs)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(shape, open(OUT, "w"), indent=1)
    nv, nf = body_skin(hull, o, R, os.path.join(os.path.dirname(OUT), "body_skin.npz"))
    print("body skin", nv, "points", nf, "faces")
    if os.path.isdir(os.path.join(ROOT, "out")):
        np.save(os.path.join(ROOT, "out", "lion_vox.npy"), vox.astype(np.float32))
    print("wrote", OUT, len(secs), "sections; plate", shape["plate"][0], "..", shape["plate"][-1])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
