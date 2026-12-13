"""Check the mesh health check on cubes with planted faults of known count.

Each 1 m cube has one fault (or none) and the check must find exactly that, with nothing else:
  Clean        a closed cube                         healthy
  Holed        one face deleted                      4 open edges
  Flipped      one face wound backwards              4 flipped edges
  InsideOut    every face wound backwards            1 inside-out piece
  Fin          an extra face on one edge             1 non-manifold edge (and 3 open edges of the fin)
  Stretched    scale (2, 1, 1) not applied           unapplied scale
  Mirrored     scale (-1, 1, 1)                      mirrored scale
  Loose        two stray points, one on a corner     2 loose points, 1 doubled point
  Crumb        a 4 mm crumb next to the cube         2 pieces, 1 crumb
  FarOrigin    origin 10 m from the mesh             far origin
  Sheet        one open square (like ground or sky)  4 open edges, with the open-sheet remark

    python tests/test_health.py [--out examples/health]
"""

import os
import sys
import time

T0 = time.perf_counter()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy  # noqa: E402
from openblendeye import health  # noqa: E402

CV = [(-.5, -.5, -.5), (.5, -.5, -.5), (.5, .5, -.5), (-.5, .5, -.5),
      (-.5, -.5, .5), (.5, -.5, .5), (.5, .5, .5), (-.5, .5, .5)]
CF = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def add(scene, name, V, F, at, scale=(1, 1, 1), origin_shift=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(V, [], F)
    me.update()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.location = at
    ob.scale = scale
    if origin_shift is not None:
        me.transform(__import__("mathutils").Matrix.Translation(origin_shift))
    return ob


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    add(s, "Clean", CV, CF, (0, 0, 0))
    add(s, "Holed", CV, CF[:-1], (3, 0, 0))
    add(s, "Flipped", CV, CF[:-1] + [tuple(reversed(CF[-1]))], (6, 0, 0))
    add(s, "InsideOut", CV, [tuple(reversed(f)) for f in CF], (9, 0, 0))
    add(s, "Fin", CV + [(.5, -.5, 1.5), (-.5, -.5, 1.5)], CF + [(4, 5, 8, 9)], (12, 0, 0))
    add(s, "Stretched", CV, CF, (0, 3, 0), scale=(2, 1, 1))
    add(s, "Mirrored", CV, CF, (3, 3, 0), scale=(-1, 1, 1))
    add(s, "Loose", CV + [(0, 0, 2), (.5, .5, .5)], CF, (6, 3, 0))
    crumb = [(x * 0.004 + 0.8, y * 0.004, z * 0.004) for x, y, z in CV]
    add(s, "Crumb", CV + crumb, CF + [tuple(i + 8 for i in f) for f in CF], (9, 3, 0))
    add(s, "FarOrigin", CV, CF, (12, 3, 0), origin_shift=(10, 0, 0))
    add(s, "Sheet", CV[:4], [CF[0]], (0, 6, 0))
    return s


TRUTH = {
    "Clean": {},
    "Holed": {"open_edges": 4},
    "Flipped": {"flipped": 4},
    "InsideOut": {"inside_out": 1},
    "Fin": {"non_manifold_edges": 1, "open_edges": 3},
    "Stretched": {"unapplied_scale": 1},
    "Mirrored": {"mirrored_scale": 1},
    "Loose": {"loose_points": 2, "doubled_points": 1},
    "Crumb": {"crumbs": 1},
    "FarOrigin": {"far_origin": 1},
    "Sheet": {"open_edges": 4},
}


def main():
    out = "examples/health"
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    os.makedirs(out, exist_ok=True)
    scene = build()
    rep = health.check_scene(scene)
    ok_all = True
    rows = []
    for r in rep["objects"]:
        got = {k: v["count"] for k, v in r["faults"].items()}
        true = TRUTH[r["name"]]
        ok = got == true
        if r["name"] == "Crumb":
            ok = ok and r["pieces"] == 2
        if r["name"] == "Sheet":
            ok = ok and "open sheet" in r["faults"]["open_edges"]["say"]
        elif r["name"] == "Holed":
            ok = ok and r["faults"]["open_edges"]["severity"] == "error"
        ok_all &= ok
        rows.append((r["name"], ", ".join(f"{k} {v}" for k, v in true.items()) or "healthy",
                     ", ".join(f"{k} {v}" for k, v in got.items()) or "healthy", "ok" if ok else "WRONG"))
    head = ("cube", "planted", "found", "")
    widths = [max(len(str(x[i])) for x in rows + [head]) for i in range(4)]
    lines = ["Mesh health test: ten 1 m cubes and one open sheet, each with one planted fault or none", ""]
    for x in [head] + rows:
        lines.append("  ".join(str(v).ljust(w) for v, w in zip(x, widths)).rstrip())
    lines += ["", health.words(rep), "", f"Whole run incl. loading Blender: {time.perf_counter() - T0:.2f} s",
              f"Blender {rep['blender']}", "", "RESULT: " + ("PASS" if ok_all else "FAIL")]
    text = "\n".join(lines)
    print(text)
    open(os.path.join(out, "test_result.txt"), "w").write(text + "\n")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
