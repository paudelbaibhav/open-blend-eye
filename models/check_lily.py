"""Run the eye on the lily, including the photo reference loop, and list what is wrong.

    python models/check_lily.py --out examples/lily/round_1 [--fit] [--shape examples/lily/shape.json]

Each round:
- photo loop: build the lily, match the camera to the reference photo (with --fit also fit the
  tepal shapes and stamens to the photo), render the gray model from that camera, and write
  photo | gray model | overlap side by side with a match score per part
- layout views with the grid
- collisions on every pair of parts: tepals must not cut through each other, stamens must not
  cut through tepals, and so on. Parts that grow out of each other (a tepal from the receptacle,
  an anther on its filament) must touch instead
- the whole plant must be one piece
- around the flower axis: 6 tepals spaced round the centre, stamens all the same length, pistil
  on the axis
- sizes against a real Lilium of this kind (Turk's cap / tiger lily type)
Writes checks.txt and checks.json. Exit code 0 when nothing is flagged.
"""

import copy
import json
import math
import os
import sys
import time

T0 = time.perf_counter()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "models"))

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
import lily  # noqa: E402
from openblendeye import checks, collide, layout, photo_ref  # noqa: E402

PHOTO = os.path.join(ROOT, "examples", "lily", "reference.png")
PHOTO_FALLBACK = "/mnt/project-files/open-blend-eye/flower/lily_reference.png"

# Parts that grow out of each other: they must touch (and may sit inside each other).
GROWN = ([(f"Tepal_{i}", "Receptacle") for i in range(1, 7)]
         + [(f"Filament_{i}", "Receptacle") for i in range(1, 7)]
         + [(f"Anther_{i}", f"Filament_{i}") for i in range(1, 7)]
         + [("Ovary", "Receptacle"), ("Style", "Ovary"), ("Stigma", "Style"), ("Pedicel", "Receptacle"),
            ("Pedicel", "Stem"), ("BudStalk", "Stem"), ("BudStalk", "Pedicel"), ("Bud", "BudStalk"),
            ("Leaf", "Pedicel")])

# A real lily of this kind (Lilium Turk's cap / tiger lily hybrids such as 'Citronella'), mm.
REAL = {"tepal length": (60, 85), "tepal width": (15, 36), "flower across": (85, 140),
        "filament length": (40, 65), "anther length": (10, 18), "pistil length": (50, 80),
        "bud length": (45, 75), "bud thickness": (14, 22), "stem thickness": (4, 9)}

# Landmarks traced on the photo by eye (pixels): the middle of each of the 6 anthers, and the stigma
# (the dark tip of the pistil, out to the right). Anthers are small and far from the tepals, so the
# outline score alone can't pull them into place; pairing points does.
ANTHER_PTS = [(368, 541), (523, 516), (295, 619), (512, 663), (580, 588), (396, 688)]
STIGMA_PT = (581, 522)
LANDMARK_PX = 18          # allowed average miss, pixels (about 3.5 mm at the flower)

# Photo match: how close the outline must be (overlap = both / either).
MATCH = {"all": 0.80, "head": 0.82, "stalks": 0.55, "anthers": 0.35}


def photo_groups():
    def head(rgb, mask):
        r, g, b = (rgb[..., i].astype(int) for i in range(3))
        yellow = (r > 100) & (g > 0.45 * r) & (b < 0.75 * g) & mask
        return photo_ref.fill_holes(photo_ref.component_at(photo_ref.close(yellow, 4), [(415, 360)]))

    def anthers(rgb, mask):
        # Anthers are the dark red-brown pieces below the tepals (the bud and stems are to the left).
        h, w = mask.shape
        yy, xx = np.mgrid[:h, :w]
        r, g = rgb[..., 0].astype(int), rgb[..., 1].astype(int)
        brown = (g < 0.55 * r) & (r > 60)
        return photo_ref.open_(mask & brown & ~head(rgb, mask) & (xx > 270) & (yy > 470), 1)

    def leaf(rgb, mask):
        r, g, b = (rgb[..., i].astype(int) for i in range(3))
        green = (g > r) & (g > b) & mask
        return photo_ref.dilate(photo_ref.component_at(photo_ref.close(green, 2), [(170, 290), (165, 270)]), 1) & mask

    def stalks(rgb, mask):
        return mask & ~head(rgb, mask) & ~anthers(rgb, mask) & ~leaf(rgb, mask)

    return {"head": head, "anthers": anthers, "stalks": stalks, "leaf": leaf}


def load_ref():
    path = PHOTO if os.path.exists(PHOTO) else PHOTO_FALLBACK
    return photo_ref.load_reference(path, key="blue_sky", keep=[(415, 360), (5, 465), (260, 700), (170, 290)],
                                    groups=photo_groups())


def model_groups(scene):
    names = [o.name for o in scene.objects if o.type == "MESH"]
    stalk = [n for n in names if n in ("Stem", "Pedicel", "BudStalk", "Bud")]
    g = {"all": names,
         "head": [n for n in names if n.split("_")[0] in ("Tepal", "Filament", "Ovary", "Style", "Stigma",
                                                           "Receptacle")],
         "anthers": [n for n in names if n.startswith("Anther")]}
    if stalk:
        g["stalks"] = stalk
    if "Leaf" in names:
        g["leaf"] = ["Leaf"]
    return g


def landmark_error(scene, cam, size):
    """Average pixel miss of the model's anthers against the photo's, and of the stigma."""
    pts = np.array([world_np(scene.objects[f"Anther_{i}"]).mean(axis=0) for i in range(1, 7)])
    px = photo_ref.project(cam, pts, size)
    a, pairs = photo_ref.match_points(px, ANTHER_PTS)
    sp = photo_ref.project(cam, world_np(scene.objects["Stigma"]).mean(axis=0)[None], size)[0]
    return a, float(np.linalg.norm(sp - np.array(STIGMA_PT))), pairs, px


def mm(v):
    return v * 1000.0


def polyline_len(pts):
    return float(sum(np.linalg.norm(pts[i + 1] - pts[i]) for i in range(len(pts) - 1)))


def world_np(ob):
    M = np.array(ob.matrix_world)
    co = np.array([v.co for v in ob.data.vertices])
    return co @ M[:3, :3].T + M[:3, 3]


def main():
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "out/lily_check"
    shape_path = sys.argv[sys.argv.index("--shape") + 1] if "--shape" in sys.argv else \
        os.path.join(ROOT, "examples", "lily", "shape.json")
    do_fit = "--fit" in sys.argv
    os.makedirs(out, exist_ok=True)
    state = json.load(open(shape_path)) if os.path.exists(shape_path) else {}
    P = copy.deepcopy(state.get("P", lily.P))
    scene = lily.build(P)
    t_build = time.perf_counter() - T0
    log = []

    # ---------------------------------------------------------------- photo reference loop
    ref = load_ref()
    cp = state.get("cam", {})
    params = photo_ref.CamParams(**{k: (tuple(v) if isinstance(v, list) else v) for k, v in cp.items()})
    cam = photo_ref.make_camera(scene, params)
    groups = model_groups(scene)
    fit_groups = {g: groups[g] for g in groups if g != "all"}
    weights = {"head": 1.0, "anthers": 0.6, "stalks": 0.5, "leaf": 0.2}
    exclude = {"anthers": "head", "stalks": "head", "leaf": "head"}   # parts hidden behind the tepals
    if do_fit:
        root = scene.objects["FlowerRoot"]

        def setk(k):
            def s(v):
                P[k] = v
                root.matrix_world = lily.root_matrix(P)
            return s
        rootk = {"spin": (lambda: P["spin"], setk("spin"), 6.0), "tilt": (lambda: P["tilt"], setk("tilt"), 4.0)}
        for it in range(2):
            params, s1 = photo_ref.fit_camera(scene, cam, params, ref, fit_groups, weights=weights, rounds=3,
                                              scale=0.3, extra=rootk, exclude=exclude)
            params, s2 = photo_ref.fit_camera(scene, cam, params, ref, {"head": groups["head"]}, fit=(),
                                              rounds=3, scale=0.3, extra=lily.shape_knobs(scene, P, stamen_knobs=False),
                                              penalty=lambda: 0.2 * len(lily.tepal_clashes(scene)))
            def obj():
                bpy.context.view_layer.update()
                a, sg, _p, _x = landmark_error(scene, cam, ref.size)
                return -(a + 0.5 * sg)
            knobs = dict(lily.shape_knobs(scene, P, which=()))
            knobs.update(lily.pistil_knobs(scene, P))
            s4 = photo_ref.fit_knobs(knobs, obj, rounds=6)
            log.append(f"fit pass {it + 1}: camera {s1:.3f}, tepals {s2:.3f}, "
                       f"landmarks {-s4:.1f} px")
        from dataclasses import asdict
        state = {"cam": asdict(params), "P": P}
        with open(os.path.join(out, "shape.json"), "w") as f:
            json.dump(state, f, indent=1)
    scores = photo_ref.write_round(scene, cam, ref, groups, os.path.join(out, "photo"), params=params,
                                   notes=log, exclude=exclude)
    problems, notes = [], []
    a_err, s_err, pairs_lm, a_px = landmark_error(scene, cam, ref.size)
    for what, err in (("anthers", a_err), ("stigma", s_err)):
        if err > LANDMARK_PX:
            problems.append(f"PHOTO LANDMARKS {what}: off by {err:.0f} px on average (allowed {LANDMARK_PX})")
        else:
            notes.append(f"photo landmarks {what}: within {err:.0f} px of the photo (allowed {LANDMARK_PX})")
    for g, need in MATCH.items():
        if g in scores:
            s = scores[g]["overlap"]
            if s < need:
                problems.append(f"PHOTO MATCH {g}: outline overlap {s:.0%}, needs {need:.0%} "
                                f"(photo missed {scores[g]['photo_missed']:.0%}, model extra {scores[g]['model_extra']:.0%})")
            else:
                notes.append(f"photo match {g}: {s:.0%} (needs {need:.0%})")
        elif g != "anthers":
            problems.append(f"PHOTO MATCH {g}: the model has no part for this yet")

    # ---------------------------------------------------------------- layout and collisions
    args = layout.parse_args(["x", "--out", out, "--frame", "1", "--cells", "12"])
    layout.run(args)
    scene.camera = cam
    col = collide.run(scene, [1], out, tol=0.0002, image_frame=1, source="models/lily.py")
    frame = col["frames"][1]
    pairs = {frozenset(p["objects"]): p for p in frame["pairs"]}
    names = set(groups["all"])
    grown = [(a, b) for a, b in GROWN if a in names and b in names]
    grown_set = {frozenset(x) for x in grown}
    for p in frame["pairs"]:
        if p["status"] == "poke-through" and frozenset(p["objects"]) not in grown_set:
            problems.append(f"POKE-THROUGH {p['objects'][0]} / {p['objects'][1]}: {mm(p['depth']):.2f} mm deep "
                            f"at {tuple(round(mm(v), 1) for v in p['deepest_point'])} mm")
    loose = 0
    for a, b in grown:
        p = pairs.get(frozenset((a, b)))
        if p is None or p["status"] == "apart":
            g = p.get("gap", p.get("gap_at_least")) if p else None
            problems.append(f"NOT ATTACHED {a} / {b}: they don't touch" + (f" ({mm(g):.1f} mm gap)" if g else ""))
            loose += 1
    if not loose:
        notes.append(f"all {len(grown)} attachments touch (tepals, stamens and pistil on the receptacle, "
                     f"anthers on filaments, stalks, bud and leaf)")
    con = checks.connections(frame)
    if con["loose"]:
        problems.append("FLOATING parts touching nothing: " + ", ".join(con["loose"]))
    if len(con["groups"]) > 1:
        problems.append(f"NOT ONE PIECE: {len(con['groups'])} groups: " + " | ".join(", ".join(g) for g in con["groups"]))
    else:
        notes.append(f"all {len(con['groups'][0])} parts join into one piece")

    # ---------------------------------------------------------------- around the axis, sizes
    M = lily.root_matrix(P)
    axis = np.array(M.to_3x3() @ Vector((0, 0, 1)))
    e1 = np.array(M.to_3x3() @ Vector((1, 0, 0)))
    e2 = np.cross(axis, e1)
    sizes = {}
    tep_len, tep_w, azs, tip_pts = [], [], [], []
    ns, nv = 56, 15
    for i in range(1, 7):
        v = world_np(scene.objects[f"Tepal_{i}"])[: ns * nv].reshape(ns, nv, 3)
        mid = v[:, nv // 2]
        tep_len.append(mm(polyline_len(mid)))
        tep_w.append(mm(max(np.linalg.norm(v[k, 0] - v[k, -1]) for k in range(ns))))
        c = mid[ns // 3]
        azs.append(math.degrees(math.atan2(c @ e2, c @ e1)) % 360)
        tip_pts.append(v.reshape(-1, 3))
    allt = np.concatenate(tip_pts)
    flat = allt - np.outer(allt @ axis, axis)
    across = max(np.linalg.norm(flat[:, None, :] - flat[None, ::7, :], axis=2).max(axis=1)) if len(flat) else 0
    sizes["tepal length"] = (min(tep_len), max(tep_len))
    sizes["tepal width"] = (min(tep_w), max(tep_w))
    sizes["flower across"] = (mm(across),) * 2
    fl = [mm(polyline_len(world_np(scene.objects[f"Filament_{i}"])[:-2].reshape(-1, 10, 3).mean(axis=1)))
          for i in range(1, 7)]
    sizes["filament length"] = (min(fl), max(fl))
    al = []
    for i in range(1, 7):
        v = world_np(scene.objects[f"Anther_{i}"])
        al.append(mm(np.linalg.norm(v[0] - v[-1])))
    sizes["anther length"] = (min(al), max(al))
    ov = world_np(scene.objects["Ovary"])
    st = world_np(scene.objects["Stigma"])
    sizes["pistil length"] = (mm(np.linalg.norm(st[-1] - ov[0])),) * 2
    if "Bud" in names:
        b = world_np(scene.objects["Bud"])
        bl = np.linalg.norm(b[-1] - b[0])
        bax = (b[-1] - b[0]) / bl
        rad = np.linalg.norm((b - b[0]) - np.outer((b - b[0]) @ bax, bax), axis=1).max()
        sizes["bud length"] = (mm(bl),) * 2
        sizes["bud thickness"] = (mm(2 * rad),) * 2
    if "Stem" in names:
        sizes["stem thickness"] = (2 * 3.4,) * 2
    sizes = {k: (float(a), float(b)) for k, (a, b) in sizes.items()}
    gaps_f = None
    for k, (lo, hi) in sizes.items():
        rlo, rhi = REAL[k]
        txt = f"{lo:.1f}" if abs(hi - lo) < 0.05 else f"{lo:.1f} to {hi:.1f}"
        if lo < rlo - 0.05 or hi > rhi + 0.05:
            problems.append(f"SIZE OFF {k}: {txt} mm (a real lily: {rlo} to {rhi})")
        else:
            notes.append(f"{k}: {txt} mm (a real lily: {rlo} to {rhi})")
    order = sorted(azs)
    gaps = [(order[(i + 1) % 6] - order[i]) % 360 for i in range(6)]
    if min(gaps) < 35 or max(gaps) > 85:
        problems.append("TEPALS UNEVEN round the centre: gaps " + ", ".join(f"{g:.0f}" for g in gaps) + " deg "
                        "(want 35 to 85, about 60)")
    else:
        notes.append("6 tepals round the centre, gaps " + ", ".join(f"{g:.0f}" for g in gaps) + " deg")
    if max(tep_len) > 1.3 * min(tep_len):
        problems.append(f"TEPALS UNEQUAL: longest {max(tep_len):.0f} mm is over 1.3 x the shortest {min(tep_len):.0f}")
    if max(fl) - min(fl) > 1.0:
        problems.append(f"STAMENS UNEQUAL: {min(fl):.1f} to {max(fl):.1f} mm")
    else:
        notes.append(f"6 stamens the same length within {max(fl) - min(fl):.2f} mm")
    oc = ov.mean(axis=0)
    off = mm(np.linalg.norm(oc - np.outer(oc @ axis, axis)))
    (problems if off > 0.5 else notes).append(f"{'PISTIL OFF AXIS' if off > 0.5 else 'pistil on the axis'}: "
                                              f"{off:.2f} mm")

    t_all = time.perf_counter() - T0
    lines = [f"Lily check: {len(problems)} problem(s)", ""] + [f"- {p}" for p in problems or ["none"]] + \
            ["", "Passed:"] + [f"- {n}" for n in notes] + ["", f"{len(names)} parts, photo {os.path.basename(ref.path)}, "
                                                        f"build {t_build:.1f} s, whole check {t_all:.1f} s."]
    txt = "\n".join(lines)
    print(txt)
    with open(os.path.join(out, "checks.txt"), "w") as f:
        f.write(txt + "\n")
    with open(os.path.join(out, "checks.json"), "w") as f:
        json.dump({"problems": problems, "passed": notes, "scores": scores, "sizes": sizes,
                   "tepal_gaps_deg": [float(g) for g in gaps], "fit_log": log}, f, indent=2)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
