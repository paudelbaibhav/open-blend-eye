"""Check the turnaround eye on a turntable whose cameras we know, with one bad frame.

A small bird-like figure on a perch and stand (body, head, beak, tail, perch, post, base) is
rendered in colour on a gray backdrop from 12 cameras going round it about 30 degrees apart.
Like a real photo set, no two shots are alike: every turn is a few degrees off, the height
wobbles, one shot is tilted 6 degrees, the zoom changes by up to 25% and the subject drifts off
centre. In frame 7 the bird has moved: its head is turned 50 degrees and its tail swung, while the
perch and stand stay put. In frame 10 the cut-out has lost the tail (as a dark tail on a dark
backdrop can), while its landmarks are right. Landmarks are 14 true points spread round the figure
(not all on its middle line, which would leave the turn badly fixed) with 1 pixel of noise, and
about one in six is hidden, as happens when a part faces away.

The eye must:
1. give the same pixels as Blender's own camera for a solved camera, with framing by lens shift
   or by pan
2. cut the figure out of each render (outline overlap over 97%)
3. flag frame 7 by its landmarks and frame 10 by its outline, and no other frame
4. find where every other camera stood, seen from the subject's middle: turn within 2 degrees,
   height within 2 degrees, tilt within 1.5, distance within 3%; and the lens within 1.5 mm
5. carve a shape whose outline covers each good view (overlap over 85%, under 2% of a photo's
   outline left out) and holds the true figure (99% of its surface within one cube)
6. get real size from the perch length within 2%

The carved shape is always a little bigger than the true one: carving can only cut what some
camera sees past, so hollows and the underside (every camera is above the base) stay filled.

    python tests/test_turnaround.py [--out /tmp/obe_test_turnaround]
"""

import json
import math
import os
import sys
import time

T0 = time.perf_counter()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

from openblendeye import photo_ref, turnaround  # noqa: E402

SIZE = (640, 520)
LENS = 35.0
BAD = 7        # the bird moved in this frame
CUT = 10       # this frame's cut-out lost the tail
PERCH = 0.24   # perch length in metres
DROP = 0.24    # the figure is lowered so its middle sits where the cameras look


def add(kind, name, **kw):
    getattr(bpy.ops.mesh, f"primitive_{kind}_add")(**kw)
    ob = bpy.context.object
    ob.name = name
    return ob


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    add("cylinder", "Base", radius=0.09, depth=0.02, location=(0, 0, 0.01), vertices=48)
    add("cylinder", "Post", radius=0.015, depth=0.16, location=(0, 0, 0.1), vertices=24)
    add("cylinder", "Perch", radius=0.025, depth=PERCH, location=(0, 0, 0.19),
        rotation=(0, math.radians(90), 0), vertices=32)
    body = add("uv_sphere", "Body", radius=0.07, location=(0.0, 0.02, 0.29), segments=32, ring_count=16)
    body.scale = (0.8, 0.9, 1.35)
    head = add("uv_sphere", "Head", radius=0.045, location=(0.0, -0.01, 0.42), segments=32, ring_count=16)
    beak = add("cone", "Beak", radius1=0.02, depth=0.06, location=(0.0, -0.07, 0.41),
               rotation=(math.radians(90), 0, 0), vertices=24)
    tail = add("cube", "Tail", size=1.0, location=(0.0, 0.1, 0.12), rotation=(math.radians(-25), 0, 0))
    tail.scale = (0.05, 0.02, 0.26)
    for ob in scene.objects:  # centre the figure on the point the cameras turn round
        ob.location.z -= DROP
    bpy.context.view_layer.update()
    pts = {
        "beak_tip": Vector((0.0, -0.10, 0.41)),
        "head_top": Vector((0.0, -0.01, 0.465)),
        "tail_tip": tail.matrix_world @ Vector((0, 0, -0.5)),
        "perch_left": Vector((-PERCH / 2, 0, 0.19)),
        "perch_right": Vector((PERCH / 2, 0, 0.19)),
        "post_top": Vector((0, 0, 0.165)),
        "base_front": Vector((0, -0.09, 0.02)),
        "base_back": Vector((0, 0.09, 0.02)),
        "base_left": Vector((-0.09, 0, 0.02)),
        "base_right": Vector((0.09, 0, 0.02)),
        "eye_left": Vector((-0.04, -0.03, 0.43)),
        "eye_right": Vector((0.04, -0.03, 0.43)),
        "wing_left": Vector((-0.056, 0.02, 0.30)),
        "wing_right": Vector((0.056, 0.02, 0.30)),
    }
    pts = {k: v - Vector((0, 0, DROP)) if k != "tail_tip" else v for k, v in pts.items()}
    return scene, pts, {"Head": head, "Beak": beak, "Tail": tail}


def moved(pts, parts):
    """Frame 7: the bird turns its head 50 degrees and swings its tail; perch and stand stay."""
    neck = Vector((0.0, 0.0, 0.40 - DROP))
    R = Matrix.Rotation(math.radians(50), 4, "Z")
    hinge = Vector((0.0, 0.05, 0.24 - DROP))
    T = Matrix.Rotation(math.radians(20), 4, "Y")
    for n in ("Head", "Beak"):
        ob = parts[n]
        ob.matrix_world = Matrix.Translation(neck) @ R @ Matrix.Translation(-neck) @ ob.matrix_world
    tl = parts["Tail"]
    tl.matrix_world = Matrix.Translation(hinge) @ T @ Matrix.Translation(-hinge) @ tl.matrix_world
    out = dict(pts)
    for k in ("beak_tip", "head_top", "eye_left", "eye_right"):
        out[k] = (Matrix.Translation(neck) @ R @ Matrix.Translation(-neck)) @ pts[k]
    out["tail_tip"] = (Matrix.Translation(hinge) @ T @ Matrix.Translation(-hinge)) @ pts["tail_tip"]
    return out


def umeyama(src, dst):
    """Best scale, turn and move taking points src onto dst (least squares)."""
    ms, md = src.mean(0), dst.mean(0)
    a, b = src - ms, dst - md
    U, S, Vt = np.linalg.svd(b.T @ a)
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt
    c = (S * np.diag(D)).sum() / (a ** 2).sum()
    return c, R, md - c * R @ ms


def main():
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "/tmp/obe_test_turnaround"
    os.makedirs(out, exist_ok=True)
    rows, ok = [], True

    def check(what, good):
        nonlocal ok
        ok &= bool(good)
        rows.append(f"  {'ok  ' if good else 'FAIL'} {what}")

    rng = np.random.default_rng(7)
    scene, pts, parts = build()
    n = 12
    truth = []
    for i in range(n):
        truth.append([i * 30 + rng.uniform(-5, 5), 14 + rng.uniform(-2, 2), 6.0 if i == 4 else rng.uniform(-1, 1),
                      0.95 * rng.uniform(0.8, 1.25), rng.uniform(-0.05, 0.05), rng.uniform(-0.04, 0.04)])
    truth = np.array(truth)

    # 1. numpy camera = Blender camera
    cam = photo_ref.make_camera(scene, turnaround.cam_params(truth[4], LENS))
    bpy.context.view_layer.update()
    P = np.array([list(v) for v in pts.values()])
    a = photo_ref.project(cam, P, SIZE)
    b, _ = turnaround.project_np(truth[4], LENS, SIZE, P)
    err = float(np.abs(a - b).max())
    check(f"solved camera gives the same pixels as Blender's camera: off by {err:.5f} px", err < 1e-3)
    cam = photo_ref.make_camera(scene, turnaround.cam_params(truth[4], LENS, pan=True), name="PanCamera")
    bpy.context.view_layer.update()
    a = photo_ref.project(cam, P, SIZE)
    b, _ = turnaround.project_np(truth[4], LENS, SIZE, P, pan=True)
    err = float(np.abs(a - b).max())
    check(f"the same for framing by pan (a moved look-at point, as in a 3D viewer): off by {err:.5f} px",
          err < 1e-3)

    true_pts = {k: np.array(list(v)) for k, v in pts.items()}
    surface = np.concatenate([photo_ref.world_tris(ob).reshape(-1, 3) for ob in scene.objects if ob.type == "MESH"])
    views, true_masks = [], []
    for i in range(n):
        p = pts
        if i == BAD:
            p = moved(pts, parts)
        if i == CUT:  # the cut-out of this frame loses the tail; its landmarks are still right
            parts["Tail"].hide_render = True
        cam = photo_ref.make_camera(scene, turnaround.cam_params(truth[i], LENS))
        bpy.context.view_layer.update()
        f = os.path.join(out, f"turn_{i:02d}.png")
        photo_ref.render_gray(scene, cam, SIZE, f, color=(0.85, 0.45, 0.15), background=(0.32, 0.32, 0.34))
        names = list(pts)
        tri = [photo_ref.world_tris(ob) for ob in scene.objects if ob.type == "MESH" and not ob.hide_render]
        true_masks.append(photo_ref.silhouette(cam, tri, SIZE))
        px, _ = turnaround.project_np(truth[i], LENS, SIZE, np.array([list(p[k]) for k in names]))
        lm = {}
        for k, xy in zip(names, px):
            if rng.random() < 0.17 and k not in ("perch_left", "perch_right"):
                continue
            lm[k] = (xy + rng.normal(0, 1.0, 2)).tolist()
        views.append((f, lm))
        if i in (BAD, CUT):  # put the bird back as it was for the other frames
            scene, pts, parts = build()

    lms = {os.path.splitext(os.path.basename(f))[0]: lm for f, lm in views}
    with open(os.path.join(out, "landmarks.json"), "w") as fh:
        json.dump(lms, fh, indent=1)
    vs = turnaround.load_views([f for f, _ in views], lms)
    cut = [photo_ref.score(v.mask, m)["overlap"] for v, m in zip(vs, true_masks)]
    check(f"cut-outs match the true outlines: worst {min(cut):.1%} (needs 97%)", min(cut) >= 0.97)

    t = time.perf_counter()
    init = [30.0 * i for i in range(n)]
    sol, hull, scores, tot = turnaround.run(vs, init, res=128, misses=1, init_el=10.0, lens=40.0,
                                            scale_by=("perch_left", "perch_right", PERCH))
    t_run = time.perf_counter() - t
    flagged = sorted(sol.flagged)
    want = sorted([f"turn_{BAD:02d}", f"turn_{CUT:02d}"])
    check(f"flagged views: {', '.join(flagged) or 'none'} (must be {want[0]}, whose subject moved, and "
          f"{want[1]}, whose outline lost the tail)", flagged == want)
    check(f"{want[0]} flagged by its landmarks, {want[1]} by its outline (cuts {scores[want[1]]['lone_cut']:.0%} "
          f"of the shape on its own, a good view at most "
          f"{max(scores[f'turn_{i:02d}']['lone_cut'] for i in range(n) if f'turn_{i:02d}' not in want):.1%})",
          "landmarks" in sol.flagged.get(want[0], "") and "outline" in sol.flagged.get(want[1], ""))

    good = [i for i in range(n) if f"turn_{i:02d}" not in want]
    # where each camera stood, seen from the middle of the subject, against the truth
    names = list(sol.points)
    centre = np.array([true_pts[k] for k in names]).mean(0)
    true_st = []
    for c in truth:
        C, _ = turnaround.camera_frame(*c[:4])
        v = C - centre
        true_st.append([math.degrees(math.atan2(v[0], -v[1])), math.degrees(math.asin(v[2] / np.linalg.norm(v))),
                        np.linalg.norm(v), c[2]])
    true_st = np.array(true_st)
    st = sol.stations()
    d = np.array([((st[i, 0] - true_st[i, 0]) + 180) % 360 - 180 for i in good])
    d_az = np.abs(d - d.mean()).max()          # the solve is free to start its turns anywhere
    d_el = np.abs(st[good, 1] - true_st[good, 1]).max()
    d_roll = np.abs(st[good, 3] - true_st[good, 3]).max()
    z = np.log(st[good, 2] / true_st[good, 2])
    zoom = np.abs(z - z.mean()).max()           # and its unit of length is free too
    check(f"cameras found: turn off by at most {d_az:.2f} deg, height {d_el:.2f} deg, tilt {d_roll:.2f} deg "
          f"(the 6 deg tilted shot read {st[4, 3]:.1f}), distance {zoom:.1%}",
          d_az <= 2 and d_el <= 2 and d_roll <= 1.5 and zoom <= 0.03)
    check(f"lens found: {sol.lens:.1f} mm (true {LENS:.0f}, started at 40)", abs(sol.lens - LENS) < 1.5)

    worst = min(scores[f"turn_{i:02d}"]["overlap"] for i in good)
    missed = max(scores[f"turn_{i:02d}"]["photo_missed"] for i in good)
    check(f"carved shape matches every good view: overlap {tot['mean_overlap']:.1%} on average, worst {worst:.1%} "
          f"(needs 85%); it leaves out at most {missed:.1%} of a photo's outline (needs under 2%)",
          worst >= 0.85 and missed < 0.02)
    # the true figure, moved into the solve's frame by its landmarks, must sit inside the carved shape
    c, R, tr = umeyama(np.array([true_pts[k] for k in names]), np.array([sol.points[k] for k in names]))
    sp = (c * surface @ R.T) + tr
    ijk = np.round((sp - hull.origin) / hull.step).astype(int)
    okb = ((ijk >= 0) & (ijk < np.array(hull.occ.shape))).all(1)
    inside = np.zeros(len(sp), bool)
    inside[okb] = hull.occ[ijk[okb, 0], ijk[okb, 1], ijk[okb, 2]]
    near = np.zeros(len(sp), bool)  # within one cube of the shape counts, the cubes have a size
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                q = ijk + (dx, dy, dz)
                k = ((q >= 0) & (q < np.array(hull.occ.shape))).all(1)
                near[k] |= hull.occ[q[k, 0], q[k, 1], q[k, 2]]
    check(f"the true figure sits inside the carved shape: {inside.mean():.1%} of its surface points inside, "
          f"{near.mean():.1%} within one cube (needs 99%)", near.mean() >= 0.99)
    scale_err = sol.scale * c - 1   # solve units -> metres, against the true size from the landmarks
    check(f"real size from the perch length: off by {scale_err:+.1%} (needs within 2%)", abs(scale_err) <= 0.02)

    turnaround.contact_sheet(vs, sol, hull, os.path.join(out, "contact_sheet.png"), cols=4, width=300,
                             scores=scores)
    turnaround.top_down(sol, os.path.join(out, "cameras_top.png"), hull=hull)
    print("Turnaround eye test")
    print("\n".join(rows))
    print(f"solve, carve and checks {t_run:.1f} s, whole test {time.perf_counter() - T0:.1f} s")
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
