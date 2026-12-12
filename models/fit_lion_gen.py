"""Fit the gen lion's body to the shape the 360 eye carved from Baibhav's generated lion sheet.

The same steps as models/fit_lion.py (the bronze lion), for a lion that stands on plain ground:
the views are cut from one image model's turnaround sheet (examples/lion_gen), the landmarks are
the four paws, the nose and the eyes, and there is no pedestal.

Lion frame: origin on the ground, midway between the four paws; x = the lion's left, y = back
(toward the tail), z = up, from the plane of the paws. The eye's units are rescaled so that the
front and hind paws stand as far apart as the bronze lion's (0.295), so the shape numbers in
models/lion.py mean about the same on both lions; the real size is set later from the length.

The eye leaves the front view (turn_00) out of its own carving: it is the only view that sees the
lion's width, so it cuts a lot on its own, and the eye's outline flag cannot tell that from a view
that is wrong. Without it nothing holds the width (the carved shape is a wide box seen from above).
So the model's guide is carved again from the views the eye used plus the front view, with no
misses allowed; the views the eye flagged for other reasons (turn_06: too few points; turn_07 and
turn_11: outlines that disagree) stay out and are shown as checks only.

Writes examples/lion_gen/shape.json (frame, cameras, landmarks, flat ground, body sections) and
examples/lion_gen/body_skin.npz (the carved head and mane, smoothed; the torso behind it is a
smooth loft through the body sections, see lion.P["round"]).

Run: python models/fit_lion_gen.py [cache.pkl]   (re-runs the eye on the views, about a minute)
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
import fit_lion  # noqa: E402

EX = os.path.join(ROOT, "examples", "lion_gen")
OUT = os.path.join(EX, "shape.json")
PHOTOS = "/mnt/project-files/open-blend-eye/animal/lion_generated"
LANDMARKS = os.path.join(EX, "landmarks.json")
INIT_AZ = [0, 30, 55, 90, 100, 110, 180, 150, 135, 270, 300, 315]   # as examples/lion_gen/run_lion_gen.py
BACKDROP = (254, 254, 254)
PAW_SPAN = 0.295        # the bronze lion's front-to-hind paw distance in its frame

# The front view is added to the views the eye used for the model's guide (see above).
EXTRA = ["turn_00"]

# Torso spine and belly line in the lion frame (y back, z up), read off the carved shape's side
# outline: the belly is where the carved shape turns wider than 0.12 (the torso; below it the two
# legs of a pair), the spine is midway between the belly and the top of the back (the mane in
# front). The haunches below the belly line are the hind legs' work, as on the bronze lion.
SPINE = [(-0.255, 0.350), (-0.210, 0.325), (-0.165, 0.292), (-0.120, 0.279), (-0.075, 0.271), (-0.030, 0.255),
         (0.015, 0.255), (0.060, 0.258), (0.105, 0.259), (0.150, 0.252), (0.185, 0.244)]
BELLY = [(-0.30, 0.340), (-0.26, 0.300), (-0.24, 0.280), (-0.22, 0.240), (-0.20, 0.200), (-0.18, 0.165),
         (-0.14, 0.152), (-0.08, 0.158), (-0.02, 0.162), (0.04, 0.172), (0.10, 0.178), (0.14, 0.175),
         (0.18, 0.172), (0.22, 0.200)]
FRONT_CUT = -0.02       # the carved skin is the head and mane only, up to here; behind it the torso
                        # is a smooth loft through the sections (lion.P["round"])


def frame(points):
    """Origin midway between the paws on the ground; x = the lion's left, y = back, z = up; and the
    factor that brings the eye's units to the bronze lion's."""
    P = {k: np.asarray(v, float) for k, v in points.items()}
    paws = np.array([P[k] for k in ("paw_FL", "paw_FR", "paw_HL", "paw_HR")])
    o = paws.mean(0)
    front = (P["paw_FL"] + P["paw_FR"]) / 2
    hind = (P["paw_HL"] + P["paw_HR"]) / 2
    # the ground: the plane through the paws, facing the nose
    _, _, vt = np.linalg.svd(paws - o)
    up = vt[2] / np.linalg.norm(vt[2])
    if up @ (P["nose"] - o) < 0:
        up = -up
    back = hind - front
    back -= up * (back @ up)
    span = np.linalg.norm(back)
    back /= span
    left = np.cross(back, up)
    return o, np.stack([left, back, up]), PAW_SPAN / span


def load_views(photos=PHOTOS):
    paths = sorted(glob.glob(os.path.join(photos, "turn_[0-9][0-9]_*.png")))
    names = [os.path.basename(p)[:7] for p in paths]
    views = ta.load_views(paths, LANDMARKS, names=names,
                          key=lambda rgb: ta.cut_out(rgb, thresh=22.0, backdrop=BACKDROP))
    for v, p in zip(views, paths):
        v.path = p
    return views


def run_eye(photos=PHOTOS, res=192):
    """The same eye run as examples/lion_gen/run_lion_gen.py, carved finer (192 cubes across)."""
    views = load_views(photos)
    sol, hull, _sc, _tot = ta.run(views, INIT_AZ, res=res, misses=1, init_el=8.0, lens=50.0, fit_lens=False,
                                  pan=True, roll_sigma=0.5, el_sigma=0.5, el_abs_sigma=1.0, flag_px=8.0)
    return sol, hull, views


def body_skin(hull, o, R, k, out):
    """As models/fit_lion.py, for the head and mane only: the carved shape above the belly line and
    in front of FRONT_CUT, a smooth closed skin in the lion frame (scaled by k), saved to `out`."""
    import copy
    import bpy
    idx = np.argwhere(hull.occ)
    c = (hull.origin + idx * hull.step - o) @ R.T * k
    keep = (c[:, 2] > fit_lion.belly_z(c[:, 1])) & (c[:, 1] < FRONT_CUT)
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
    V = (np.array([v.co[:] for v in me.vertices]) - o) @ R.T * k
    F = np.array([list(p.vertices) + [p.vertices[-1]] * (4 - len(p.vertices)) for p in me.polygons])
    np.savez_compressed(out, V=V.astype(np.float32), F=F.astype(np.int32))
    return len(V), len(F)


def guide(views, sol, res=192):
    """The model's guide shape: the views the eye used plus the front view, no misses."""
    use = list(sol.used) + [n for n in EXTRA if n not in sol.used]
    return ta.carve(views, sol, res=res, misses=0, use=use), use


def main(cache=None):
    if cache:
        import pickle
        d = pickle.load(open(cache, "rb"))
        sol = d["sol"]
        views = load_views()
    else:
        sol, _, views = run_eye()
    hull, use = guide(views, sol)
    o, R, k = frame(sol.points)
    tob = lambda p: (np.asarray(p) - o) @ R.T * k  # noqa: E731
    vox = tob(hull.centres())
    fit_lion.BELLY = BELLY          # body_sections and belly_z read it
    secs = fit_lion.body_sections(vox, SPINE)
    cams = {n: [float(x) for x in sol.cams[i]] for i, n in enumerate(sol.names) if np.isfinite(sol.cams[i]).all()}
    lm = {kk: [round(float(x), 5) for x in tob(v)] for kk, v in sol.points.items()}
    # how well the guide itself fits each view: the most any one shape can agree with these views
    # here, since they do not quite agree with each other (models/check_lion.py sets its bar by it)
    old = sol.used
    sol.used = use
    sc, tot = ta.check_views(views, sol, hull)
    sol.used = old
    gov = {n: round(float(s["overlap"]), 4) for n, s in sc.items()}
    print("guide overlap", gov)
    shape = dict(
        about="Gen lion torso fitted to the guide shape carved from the generated sheet's views. Lion frame: origin "
              "on the ground midway between the four paws, x = the lion's left, y = back, z = up. Units: the eye's, "
              "scaled so the front and hind paws stand 0.295 apart as on the bronze lion (axes holds that scale: "
              "a model point m is m @ axes + origin in the eye's space).",
        origin=o.tolist(), axes=(R / k).tolist(), scale=float(k), lens=sol.lens, pan=bool(sol.pan), used=use,
        eye_used=list(sol.used), eye_flagged=list(sol.flagged), cams=cams, landmarks=lm,
        guide_overlap=gov, guide_mean=round(float(np.mean([gov[n] for n in use])), 4),
        guide_worst=round(float(min(gov[n] for n in use)), 4),
        hull_step=float(hull.step * k), plate=[[round(float(y), 3), 0.0] for y in np.arange(-0.45, 0.451, 0.05)],
        block=None, body=secs)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(shape, open(OUT, "w"), indent=1)
    nv, nf = body_skin(hull, o, R, k, os.path.join(EX, "body_skin.npz"))
    print("body skin", nv, "points", nf, "faces")
    if os.path.isdir(os.path.join(ROOT, "out")):
        np.save(os.path.join(ROOT, "out", "lion_gen_vox.npy"), vox.astype(np.float32))
    print("wrote", OUT, len(secs), "sections; guide from", use, "scale", round(k, 4))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
