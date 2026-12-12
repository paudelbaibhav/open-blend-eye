"""Test of the camera tune-up (openblendeye/cam_tune.py) with planted camera errors.

The same textured muscle sphere as the inside eye's test is photographed from 12 cameras going
round it, framed by panning (as in a 3D viewer's screenshots). Every camera is then knocked off by
a planted error like a landmark solve leaves (up to 1.5 degrees of turn, 1 degree of height,
0.5 degrees of roll, 2% of distance and a little framing). The tune-up must:
1. find over 100 matches between neighbouring photos, and at least halve their median miss, to
   under 0.5 px
2. keep every camera near where it started (under 2 degrees and 3% of distance), so the world the
   model was fitted in doesn't drift
3. make depth from matching usable again: on one photo, the median depth miss against the true
   surface drops by more than half and ends under 0.01

    python tests/test_cam_tune.py [--out /tmp/obe_test_cam_tune]
"""

import os
import sys
import time

T0 = time.perf_counter()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import bpy  # noqa: E402,F401
import numpy as np  # noqa: E402

import test_inside_eye as T  # noqa: E402
from openblendeye import cam_tune, inside  # noqa: E402


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def render(mesh, cam):
    """Like the inside test's photos, framed by panning."""
    S = T.SIZE
    v = inside.Photo("tmp", np.zeros((S, S, 3), np.uint8), np.ones((S, S), bool), cam, T.LENS, pan=True)
    gy, gx = np.mgrid[0:S, 0:S]
    C, d = v.rays(np.stack([gx.ravel(), gy.ravel()], 1) + 0.5)
    z, nor, face, loc = mesh.cast(C, d)
    hit = face >= 0
    key = np.array([-0.5, -0.6, 0.62])
    key /= np.linalg.norm(key)
    fill = np.array([0.7, 0.3, 0.2])
    fill /= np.linalg.norm(fill)
    sh = 0.18 + 0.75 * np.clip(nor[hit] @ key, 0, None) + 0.25 * np.clip(nor[hit] @ fill, 0, None)
    img = np.zeros((S * S, 3)) + np.array([0.10, 0.11, 0.14])
    img[hit] = T.texture(loc[hit]) * sh[:, None]
    return (np.clip(img, 0, 1) * 255).astype(np.uint8).reshape(S, S, 3), hit.reshape(S, S), z.reshape(S, S)


def main():
    out = arg("--out", "/tmp/obe_test_cam_tune")
    os.makedirs(out, exist_ok=True)
    truth_V, _, F, _, _ = T.shapes()
    truth = inside.Mesh(truth_V, F)
    gV, gF = T.sphere(60, 120)
    guide = inside.Mesh(gV * 1.2, gF)
    rng = np.random.default_rng(11)
    true_cams, views, true_z = [], [], {}
    for k in range(12):
        cam = np.array([30.0 * k, 12.0, 0.0, T.DIST, rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03)])
        rgb, mask, z = render(truth, cam)
        planted = cam + np.array([rng.uniform(-1.5, 1.5), rng.uniform(-1, 1), rng.uniform(-0.5, 0.5),
                                  T.DIST * rng.uniform(-0.02, 0.02), rng.uniform(-0.004, 0.004),
                                  rng.uniform(-0.004, 0.004)])
        views.append(inside.Photo(f"v{k:02d}", rgb, mask, planted, T.LENS, pan=True, turn=30.0 * k))
        true_cams.append(cam)
        true_z[k] = z
    true_cams = np.array(true_cams)
    print(f"rendered 12 photos in {time.perf_counter() - T0:.1f} s")

    pairs = cam_tune.match_pairs(views, guide)
    cams, lens, rep = cam_tune.tune(views, pairs)
    for ln in rep.lines():
        print(ln)
    rows, ok = [], True

    def check(good, what):
        nonlocal ok
        ok &= bool(good)
        rows.append(f"  {'ok  ' if good else 'FAIL'} {what}")

    check(rep.matches > 100 and rep.after_px < min(0.5, rep.before_px / 2),
          f"{rep.matches} matches; median miss {rep.before_px:.2f} px with the planted errors, {rep.after_px:.2f} px "
          f"after the tune-up (needs over 100 matches, and halving to under 0.5 px)")
    # the gentle pull back keeps the set where it was: no camera wanders far from where it started
    wander = max(float(np.linalg.norm(c[:3] - v.cam[:3])) for c, v in zip(cams, views))
    wd = max(abs(c[3] - v.cam[3]) / v.cam[3] for c, v in zip(cams, views))
    check(wander < 2.0 and wd < 0.03, f"cameras stay near where they started (the outlines the model was fitted to "
                                      f"still hold): at most {wander:.2f} deg and {wd:.1%} of distance (needs under "
                                      f"2 deg and 3%)")

    # depth from matching on one photo, planted cameras against tuned ones
    tuned = cam_tune.apply(views, cams, lens)
    miss = []
    true0 = inside.Photo("true", views[0].rgb, views[0].mask, true_cams[0], T.LENS, pan=True)
    S = T.SIZE
    for vs in (views, tuned):
        dm = inside.measure_view(vs, 0, guide, stride=2, near=0.05, far=0.45, steps=96)
        sel = dm.confident
        C, d = vs[0].rays(dm.px[sel] + 0.5)
        X = C + d * dm.z_match[sel, None]
        # judged from the true camera: where the matched point lands and how deep it is there
        xy, zc = true0.project(X)
        ix, iy = np.clip(xy[:, 0].astype(int), 0, S - 1), np.clip(xy[:, 1].astype(int), 0, S - 1)
        zt = true_z[0][iy, ix]
        good = np.isfinite(zt)
        ax = np.linalg.norm(true0.rays(xy[good])[1], axis=1)
        miss.append(float(np.median(np.abs(zc[good] - zt[good]) * ax)))
    check(miss[1] < miss[0] / 2 and miss[1] < 0.01,
          f"depth from matching on v00: median miss {miss[0]:.4f} with the planted errors, {miss[1]:.4f} after "
          f"(needs halving and under 0.01)")

    rows.append("")
    rows.append(f"whole test {time.perf_counter() - T0:.0f} s")
    rows.append("PASS" if ok else "FAIL")
    print("\n".join(rows))
    open(os.path.join(out, "test_result.txt"), "w").write("\n".join(rep.lines() + rows) + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
