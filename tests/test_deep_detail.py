"""Check the Deep Detail Check on a figure with small parts, with mistakes too small for the outline.

A gray, textured figure (a body, a head, a nose, two ears and two front paws with three toes each)
is rendered from 12 cameras all round it, 30 degrees apart, lit by a key light and a fill. In the
photos the nose is about 14 pixels across, an ear about 12 and a toe about 10.

The model under test is the same figure with three small mistakes:
- the nose sits 0.07 to the figure's left and 0.05 low (half the nose's size)
- the left ear is 55% of its true size
- the left paw has no toes (a smooth paw)
The head, the right ear and the right paw are right.

These mistakes are lost in the whole outline: the model's outline still overlaps the photos'
by over 97%. The Deep Detail Check must:
1. flag the nose as in the wrong place, and put its 3D move within 0.035 of the planted one
   (to the figure's right and up, about 0.086 long)
2. flag the left ear (outline off) and the left paw
3. pass the head, the right ear and the right paw, each scoring at least 10 above the worst of the
   three flagged parts
4. list the flagged parts first (worst first)

    python tests/test_deep_detail.py [--out /tmp/obe_test_deep_detail]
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

from openblendeye import deep_detail, inside  # noqa: E402

SIZE = 400
LENS = 35.0
DIST = 5.0
NAMES = ["body", "head", "nose", "ear_L", "ear_R", "paw_L", "paw_R"]
NOSE = np.array([0.0, -1.33, 0.45])
NOSE_MOVE = np.array([0.07, 0.0, -0.05])       # model nose = true nose + this (x = the figure's left)


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def ellipsoid(c, r, nu=40, nv=80):
    th = np.linspace(0, np.pi, nu)
    ph = np.linspace(0, 2 * np.pi, nv, endpoint=False)
    T, Ph = np.meshgrid(th, ph, indexing="ij")
    D = np.stack([np.sin(T) * np.cos(Ph), np.sin(T) * np.sin(Ph), np.cos(T)], -1).reshape(-1, 3)
    F = []
    for i in range(nu - 1):
        for j in range(nv):
            a, b = i * nv + j, i * nv + (j + 1) % nv
            cc, d = (i + 1) * nv + j, (i + 1) * nv + (j + 1) % nv
            F += [(a, cc, b), (b, cc, d)]
    return D * np.asarray(r, float) + np.asarray(c, float), np.array(F)


def figure(wrong):
    """(V, F, labels) of the figure; wrong=True plants the three mistakes."""
    pieces = [("body", [0, 0, 0], [0.75, 1.0, 0.6]),
              ("head", [0, -0.95, 0.45], [0.42, 0.42, 0.42]),
              ("nose", NOSE + (NOSE_MOVE if wrong else 0), [0.10, 0.10, 0.09]),
              ("ear_L", [0.26, -0.88, 0.84], np.array([0.11, 0.06, 0.17]) * (0.55 if wrong else 1.0)),
              ("ear_R", [-0.26, -0.88, 0.84], [0.11, 0.06, 0.17]),
              ("paw_L", [0.36, -0.75, -0.62], [0.16, 0.22, 0.10]),
              ("paw_R", [-0.36, -0.75, -0.62], [0.16, 0.22, 0.10])]
    for side, x in (("paw_L", 0.36), ("paw_R", -0.36)):
        if wrong and side == "paw_L":
            continue
        for dx in (-0.09, 0.0, 0.09):
            pieces.append((side, [x + dx, -0.95, -0.63], [0.055, 0.07, 0.06]))
    Vs, Fs, L = [], [], []
    n = 0
    for name, c, r in pieces:
        V, F = ellipsoid(c, r)
        Vs.append(V)
        Fs.append(F + n)
        L.append(np.full(len(F), NAMES.index(name)))
        n += len(V)
    return np.concatenate(Vs), np.concatenate(Fs), np.concatenate(L)


def texture(P):
    rng = np.random.default_rng(7)
    out = np.zeros((len(P), 3))
    for c in range(3):
        s = np.zeros(len(P))
        for _ in range(7):
            k = rng.normal(size=3)
            k = k / np.linalg.norm(k) * rng.uniform(60, 140)
            s += np.sin(P @ k + rng.uniform(0, 6.3))
        out[:, c] = 0.6 + 0.2 * np.tanh(0.6 * s)
    return out


def render(mesh, cam):
    v = inside.Photo("tmp", np.zeros((SIZE, SIZE, 3), np.uint8), np.ones((SIZE, SIZE), bool), cam, LENS, pan=False)
    gy, gx = np.mgrid[0:SIZE, 0:SIZE]
    C, d = v.rays(np.stack([gx.ravel(), gy.ravel()], 1) + 0.5)
    _, nor, face, loc = mesh.cast(C, d)
    hit = face >= 0
    key = np.array([-0.5, -0.6, 0.62])
    key /= np.linalg.norm(key)
    fill = np.array([0.7, 0.3, 0.2])
    fill /= np.linalg.norm(fill)
    sh = 0.18 + 0.75 * np.clip(nor[hit] @ key, 0, None) + 0.25 * np.clip(nor[hit] @ fill, 0, None)
    img = np.zeros((SIZE * SIZE, 3)) + np.array([0.10, 0.11, 0.14])
    img[hit] = texture(loc[hit]) * sh[:, None]
    return (np.clip(img, 0, 1) * 255).astype(np.uint8).reshape(SIZE, SIZE, 3), hit.reshape(SIZE, SIZE)


def main():
    out = arg("--out", "/tmp/obe_test_deep_detail")
    os.makedirs(out, exist_ok=True)
    truth = inside.Mesh(*figure(False)[:2])
    V, F, L = figure(True)
    model = inside.Mesh(V, F, L, NAMES)
    views, ious = [], []
    for k in range(12):
        cam = np.array([30.0 * k, 15.0, 0.0, DIST, 0.0, 0.0])
        rgb, mask = render(truth, cam)
        _, mm = render(model, cam)
        ious.append((mask & mm).sum() / (mask | mm).sum())
        views.append(inside.Photo(f"v{k:02d}", rgb, mask, cam, LENS, pan=False, turn=30.0 * k))
        if k in (0, 1, 11):
            Image.fromarray(rgb).save(os.path.join(out, f"photo_v{k:02d}.png"))
    whole = float(np.mean(ious))
    print(f"rendered 12 photos in {time.perf_counter() - T0:.1f} s; whole outline overlap {whole:.1%}")

    parts = [deep_detail.Part(n, [n]) for n in ("head", "nose", "ear_L", "ear_R", "paw_L", "paw_R")]
    res = deep_detail.check(views, model, parts, scale=1.0, whole={"overlap": whole}, unit="u")
    if "--debug" in sys.argv:
        for p in res.parts:
            for q in p.views:
                print(f"    {p.part.name} {q.view} pk {q.images['peak']:.2f}/{q.images['at0']:.2f} px {q.visible_px} shape {q.shape:.2f} slide {q.slide_px[0]:+.1f},{q.slide_px[1]:+.1f} "
                      f"({q.slide_share:.0%}) detail {q.detail:.2f} score {q.score:.0f}")
    P = {p.part.name: p for p in res.parts}
    rows, ok = [], True

    def check(good, what):
        nonlocal ok
        ok &= bool(good)
        rows.append(f"  {'ok  ' if good else 'FAIL'} {what}")

    check(whole > 0.97, f"the mistakes are lost in the whole outline: {whole:.1%} overlap (over 97%)")
    nose = P["nose"]
    want = -NOSE_MOVE
    miss = float(np.linalg.norm(nose.move - want)) if nose.move is not None else 9.0
    check("in the wrong place" in nose.verdict and miss < 0.035,
          f"nose: '{'; '.join(nose.verdict)}', score {nose.score:.0f}, its 3D move "
          f"({', '.join(f'{c:+.3f}' for c in nose.move)}) is {miss:.3f} from the planted "
          f"({', '.join(f'{c:+.3f}' for c in want)})")
    for n, why in (("ear_L", "outline off"), ("paw_L", None)):
        p = P[n]
        check(p.verdict and (why is None or why in p.verdict), f"{n}: flagged '{'; '.join(p.verdict)}', score {p.score:.0f}, "
                                                               f"shape {p.shape:.0%}, detail {p.detail:.2f}, {len(p.views)} views")
    worst_bad = max(P[n].score for n in ("nose", "ear_L", "paw_L"))
    for n in ("head", "ear_R", "paw_R"):
        p = P[n]
        check(not p.verdict and p.score >= worst_bad + 10,
              f"{n}: passes with score {p.score:.0f} (flagged parts at most {worst_bad:.0f}), shape {p.shape:.0%}, "
              f"slide {p.slide_share:.0%}, detail {p.detail:.2f}, {len(p.views)} views")
    order = [p.part.name for p in res.worst()]
    check(set(order[:3]) == {"nose", "ear_L", "paw_L"}, f"worst first: {', '.join(order)}")
    deep_detail.sheet(res, os.path.join(out, "deep_detail_test.png"))
    lines = res.report((("to its left", "to its right"), ("back", "forward"), ("up", "down"))) + \
        ["", "Checks:"] + rows + ["", f"whole test {time.perf_counter() - T0:.0f} s", "PASS" if ok else "FAIL"]
    txt = "\n".join(lines)
    print(txt)
    open(os.path.join(out, "test_result.txt"), "w").write(txt + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
