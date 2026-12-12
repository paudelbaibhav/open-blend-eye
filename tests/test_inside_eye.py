"""Check the inside detail eye on a turntable whose true shape we know, with planted mistakes.

A round, textured "statue" (radius 1, covered in small muscle-like bumps and a painted patina) is
rendered from 12 cameras all round it, 30 degrees apart, lit by a fixed key light and a fill. Its
true shape has, besides the muscles: a nose-like bump on the front, folds (fine ridges) on its
left side and a hollow on its right side.

The model under test is the same statue with planted mistakes, one per region:
- front: the bump is missing (the model sinks in, up to 0.2 deep)
- back:  the model bulges out where the statue is plain (sticks out, up to 0.12)
- left:  the folds are missing. They are only 0.012 high, inside the depth tolerance, so depth
         alone can't see them: the shading check must
- right: the hollow is there, as in the statue (clean)
- top:   clean

The eye gets the photos, their cut-outs, the cameras, a loose guide shape (a sphere of radius
1.2 standing in for the carved shape) and the model with its regions. It must:
1. match depth between neighbouring photos: over 50% of the spots kept after the cross-check,
   median miss against the true surface under 0.01 and 90% under 0.03
2. with the depth guess installed, scale it to the matches and fill the gaps between them: the
   scaled guess misses the true surface by under 0.03 (median) and the measured share rises by 5
   points or more (far from any match the guess is not trusted, and those spots stay unmeasured)
3. flag the front as sinking in and the back as sticking out, with the right sign and size
4. pass the left on depth (the folds are shallow) but flag its shading (the folds are missing)
5. pass the right (a real hollow) and the top on both depth and shading
6. read streak direction and blob size on test images: direction within 3 degrees, size within
   one step

    python tests/test_inside_eye.py [--out /tmp/obe_test_inside]
"""

import math
import os
import sys
import time

T0 = time.perf_counter()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bpy  # noqa: E402,F401
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from openblendeye import inside  # noqa: E402

SIZE = 320
LENS = 35.0
DIST = 4.5
NAMES = ["front", "back", "left", "right", "top"]
AXES = np.array([[0, -1, 0], [0, 1, 0], [1, 0, 0], [-1, 0, 0], [0, 0, 1]], float)
TOL = 0.03


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def sphere(nu=150, nv=300):
    th = np.linspace(0, np.pi, nu)
    ph = np.linspace(0, 2 * np.pi, nv, endpoint=False)
    T, Ph = np.meshgrid(th, ph, indexing="ij")
    D = np.stack([np.sin(T) * np.cos(Ph), np.sin(T) * np.sin(Ph), np.cos(T)], -1).reshape(-1, 3)
    F = []
    for i in range(nu - 1):
        for j in range(nv):
            a, b = i * nv + j, i * nv + (j + 1) % nv
            c, d = (i + 1) * nv + j, (i + 1) * nv + (j + 1) % nv
            F += [(a, c, b), (b, c, d)]
    return D, np.array(F)


def ang(D, axis):
    return np.arccos(np.clip(D @ (np.asarray(axis, float) / np.linalg.norm(axis)), -1, 1))


def bump(D, axis, amp, sig):
    return amp * np.exp(-ang(D, axis) ** 2 / (2 * sig * sig))


def muscles(D, seed=3):
    rng = np.random.default_rng(seed)
    out = np.zeros(len(D))
    for _ in range(70):
        a = rng.normal(size=3)
        out += bump(D, a, rng.uniform(0.025, 0.045) * rng.choice([-1, 1]), rng.uniform(0.10, 0.17))
    return out


def window(D, axis, deg):
    t = np.clip((math.radians(deg) - ang(D, axis)) / math.radians(12), 0, 1)
    return t * t * (3 - 2 * t)


def shapes():
    D, F = sphere()
    base = 1.0 + muscles(D)
    hollow = bump(D, AXES[3], -0.10, 0.28)
    nose = bump(D, [0, -1, 0.15], 0.20, 0.30)
    elev = np.arcsin(np.clip(D[:, 2], -1, 1))
    folds = 0.012 * np.sin(2 * np.pi * elev / 0.22) * window(D, AXES[2], 42)
    bulge = bump(D, AXES[1], 0.12, 0.40)
    truth = D * (base + hollow + nose + folds)[:, None]
    model = D * (base + hollow + bulge)[:, None]
    lab_v = np.argmax(D @ AXES.T, 1)
    labels = lab_v[F[:, 0]]
    return truth, model, F, labels, D


def texture(P):
    """Painted patina: a fine 3D pattern of sines (3 to 8 pixels across), albedo 0.35 to 0.85 per channel."""
    rng = np.random.default_rng(7)
    out = np.zeros((len(P), 3))
    for c in range(3):
        s = np.zeros(len(P))
        for _ in range(7):
            k = rng.normal(size=3)
            k = k / np.linalg.norm(k) * rng.uniform(60, 140)
            s += np.sin(P @ k + rng.uniform(0, 6.3))
        out[:, c] = 0.6 + 0.25 * np.tanh(0.6 * s)
    return out


def render(mesh, cam):
    """A colour photo of the mesh: albedo x (ambient + key + fill), dark backdrop."""
    v = inside.Photo("tmp", np.zeros((SIZE, SIZE, 3), np.uint8), np.ones((SIZE, SIZE), bool), cam, LENS, pan=False)
    gy, gx = np.mgrid[0:SIZE, 0:SIZE]
    px = np.stack([gx.ravel(), gy.ravel()], 1) + 0.5
    C, d = v.rays(px)
    z, nor, face, loc = mesh.cast(C, d)
    hit = face >= 0
    key = np.array([-0.5, -0.6, 0.62])
    key /= np.linalg.norm(key)
    fill = np.array([0.7, 0.3, 0.2])
    fill /= np.linalg.norm(fill)
    sh = 0.18 + 0.75 * np.clip(nor[hit] @ key, 0, None) + 0.25 * np.clip(nor[hit] @ fill, 0, None)
    img = np.zeros((SIZE * SIZE, 3)) + np.array([0.10, 0.11, 0.14])
    img[hit] = texture(loc[hit]) * sh[:, None]
    rgb = (np.clip(img, 0, 1) * 255).astype(np.uint8).reshape(SIZE, SIZE, 3)
    return rgb, hit.reshape(SIZE, SIZE), z.reshape(SIZE, SIZE)


def flow_checks():
    """Streak direction and blob size on images whose answer is known."""
    rows, ok = [], True
    yy, xx = np.mgrid[0:120, 0:120].astype(float)
    m = np.ones((120, 120), bool)
    for deg in (0, 30, 75, 120):
        t = math.radians(deg)
        # stripes running along direction t (image x right, y down)
        img = np.sin((-xx * math.sin(t) + yy * math.cos(t)) * 2 * np.pi / 9)
        th, coh = inside.structure(img, m)
        got = math.degrees(np.angle(np.exp(2j * th[20:100, 20:100]).mean()) / 2) % 180
        err = abs((got - deg + 90) % 180 - 90)
        good = err < 3
        ok &= good
        rows.append(f"  {'ok  ' if good else 'FAIL'} streaks at {deg} deg read as {got:.1f} deg (coherence "
                    f"{coh[20:100, 20:100].mean():.2f})")
    for s_true in (2, 4):
        img = np.zeros((120, 120))
        for cy in range(10, 120, int(6 * s_true)):
            for cx in range(10, 120, int(6 * s_true)):
                img += np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * s_true ** 2))
        got, _ = inside.blob_scale(img, m, sigmas=(1, 1.5, 2, 3, 4, 6, 8))
        good = 0.7 * s_true <= got <= 1.5 * s_true
        ok &= good
        rows.append(f"  {'ok  ' if good else 'FAIL'} blobs of size {s_true} px read as {got} px")
    return ok, rows


def main():
    out = arg("--out", "/tmp/obe_test_inside")
    os.makedirs(out, exist_ok=True)
    truth_V, model_V, F, labels, D = shapes()
    truth = inside.Mesh(truth_V, F)
    model = inside.Mesh(model_V, F, labels, NAMES)
    gV, gF = sphere(60, 120)
    guide = inside.Mesh(gV * 1.2, gF)
    views, true_z = [], {}
    for k in range(12):
        cam = np.array([30.0 * k, 12.0, 0.0, DIST, 0.0, 0.0])
        rgb, mask, z = render(truth, cam)
        views.append(inside.Photo(f"v{k:02d}", rgb, mask, cam, LENS, pan=False, turn=30.0 * k))
        true_z[k] = z
        if k in (0, 3, 6, 9):
            Image.fromarray(rgb).save(os.path.join(out, f"photo_v{k:02d}.png"))
    t_render = time.perf_counter() - T0
    print(f"rendered 12 photos in {t_render:.1f} s")

    bars = inside.Bars(depth_tol=TOL, within=0.70, shade_corr=0.30, flat_ratio=0.55, min_spots=60)
    res = inside.run(views, model, guide, scale=1.0, stride=2, near=0.05, far=0.45, steps=96, bars=bars,
                     unit="u", hair=())
    rows, ok = [], True

    def check(good, what):
        nonlocal ok
        ok &= bool(good)
        rows.append(f"  {'ok  ' if good else 'FAIL'} {what}")

    # 1. matched depth against the truth
    errs, kept, spots = [], 0, 0
    for i, dm in res.maps.items():
        zt = true_z[i][dm.px[:, 1], dm.px[:, 0]]
        sel = dm.consistent & np.isfinite(zt)
        ax = np.linalg.norm(views[i].rays(dm.px[sel] + 0.5)[1], axis=1)
        errs.append(np.abs(dm.z_match[sel] - zt[sel]) * ax)
        kept += int(dm.consistent.sum())
        spots += len(dm.px)
    e = np.concatenate(errs)
    share = kept / spots
    check(share > 0.5, f"matched depth kept after the cross-check for {share:.0%} of the spots (needs 50%)")
    check(np.median(e) < 0.01 and np.percentile(e, 90) < 0.03,
          f"matched depth against the true surface: median miss {np.median(e):.4f}, 90% within "
          f"{np.percentile(e, 90):.4f} (needs 0.01 and 0.03; one pixel here is about 0.013)")

    # 2. depth guess
    if res.guess:
        gerr = []
        meas = []
        for i, dm in res.maps.items():
            zt = true_z[i][dm.px[:, 1], dm.px[:, 0]]
            sel = (dm.source == 2) & np.isfinite(zt)
            ax = np.linalg.norm(views[i].rays(dm.px[sel] + 0.5)[1], axis=1)
            gerr.append(np.abs(dm.z_guess[sel] - zt[sel]) * ax)
            meas.append(np.isfinite(dm.z).mean())
        g = np.concatenate(gerr) if gerr else np.zeros(0)
        check(len(g) > 0 and np.median(g) < 0.03,
              f"depth guess, scaled to the matches, fills {len(g)} spots in the gaps between matches; its median "
              f"miss against the true surface {np.median(g) if len(g) else 0:.3f} (needs under 0.03)")
        check(np.mean(meas) > share + 0.05, f"with the guess, {np.mean(meas):.0%} of spots have a depth, up from "
                                            f"{share:.0%} matched (needs 5 points more)")
    else:
        rows.append("  --   depth guess not installed (onnxruntime and the model file), not checked")

    # 3-5. regions
    R = res.rows
    fr, bk, lf, rt, tp = (R[n] for n in NAMES)
    check("model sinks in (missing volume or bumps)" in fr["verdict"] and -0.2 < fr["signed_m"] < -0.04,
          f"front: flagged '{'; '.join(fr['verdict'])}', model {abs(fr['signed_m']):.3f} in (bump of 0.2 missing)")
    check("model sticks out (too big)" in bk["verdict"] and 0.03 < bk["signed_m"] < 0.13,
          f"back: flagged '{'; '.join(bk['verdict'])}', model {bk['signed_m']:.3f} out (bulge of 0.12 planted)")
    check(lf["within"] >= bars.within and any(v.startswith("shading:") for v in lf["verdict"]),
          f"left: depth passes ({lf['within']:.0%} within {TOL}), shading flagged '{'; '.join(lf['verdict'])}' "
          f"(match {lf['shade_corr']:.2f}, detail ratio {lf['detail_ratio']:.2f})")
    for name, r in (("right", rt), ("top", tp)):
        check(not r["verdict"], f"{name}: clean, {r['within']:.0%} within {TOL}, shading match {r['shade_corr']:.2f}, "
                                f"detail ratio {r['detail_ratio']:.2f}, verdict '{'; '.join(r['verdict']) or 'ok'}'")
    # 6. streaks and blobs
    good, fl = flow_checks()
    ok &= good
    rows += fl

    show = [0, 3, 6, 9]
    inside.depth_sheet(res, os.path.join(out, "inside_test_depth.png"), show, width=260)
    inside.regions_sheet(res, os.path.join(out, "inside_test_regions.png"), show, width=300)
    inside.shading_sheet(res, os.path.join(out, "inside_test_shading.png"), show, width=240)
    lines = res.report() + ["", "Checks:"] + rows + ["", f"whole test {time.perf_counter() - T0:.0f} s",
                                                     "PASS" if ok else "FAIL"]
    txt = "\n".join(lines)
    print(txt)
    open(os.path.join(out, "test_result.txt"), "w").write(txt + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
