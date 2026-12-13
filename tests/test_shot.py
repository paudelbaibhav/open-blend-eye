"""Check the shot check on a scene with planted framing faults of known size.

One camera looks down -Y at a row of 1 m cubes (lens 50 mm, 36 mm sensor, 16:9). Seen from 10 m,
the frame is 7.2 m wide and 4.05 m tall at the cubes. Planted:
  Edge     a cube half past the right edge          about 50% cut off at the right
  Behind   a cube right behind a 2 m wall            fully hidden, by Wall
  Far      a cube 80 m away                          small (about 3% of the frame's height)
  Clear    a cube in the middle, nothing in front     fine
A second camera, cut to at frame 3 by a marker, sees only Clear; the others must then be off screen.

    python tests/test_shot.py [--out examples/shot]
"""

import os
import sys
import time

T0 = time.perf_counter()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import bpy  # noqa: E402
from openblendeye import shot  # noqa: E402

CV = [(-.5, -.5, -.5), (.5, -.5, -.5), (.5, .5, -.5), (-.5, .5, -.5),
      (-.5, -.5, .5), (.5, -.5, .5), (.5, .5, .5), (-.5, .5, .5)]
CF = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def cube(s, name, at, size=(1, 1, 1)):
    V = [(x * size[0], y * size[1], z * size[2]) for x, y, z in CV]
    me = bpy.data.meshes.new(name)
    me.from_pydata(V, [], CF)
    me.update()
    ob = bpy.data.objects.new(name, me)
    ob.location = at
    s.collection.objects.link(ob)
    # many points per face so a cube samples like a real body
    s.view_layers[0].objects.active = ob
    mod = ob.modifiers.new("sub", "SUBSURF")
    mod.subdivision_type = "SIMPLE"
    mod.levels = mod.render_levels = 4
    return ob


def camera(s, name, at, rot):
    cd = bpy.data.cameras.new(name)
    cd.lens, cd.sensor_width, cd.sensor_fit = 50, 36, "HORIZONTAL"
    ob = bpy.data.objects.new(name, cd)
    ob.location, ob.rotation_euler = at, rot
    s.collection.objects.link(ob)
    return ob


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 1280, 720, 100
    s.frame_start, s.frame_end = 1, 4
    c1 = camera(s, "CamWide", (0, -10, 0), (1.5707963, 0, 0))
    c2 = camera(s, "CamClose", (0, -5, 0), (1.5707963, 0, 0))
    s.camera = c1
    cube(s, "Edge", (3.6, 0, 0))            # frame's right edge is at x = 3.6 m: half sticks out
    cube(s, "Behind", (-2.0, 1.5, 0))
    cube(s, "Wall", (-2.0, 0, 0), (2, 0.2, 2))
    cube(s, "Far", (6.0, 70, 0))
    cube(s, "Clear", (0, 0, 0))
    m = s.timeline_markers.new("close", frame=3)
    m.camera = c2
    m = s.timeline_markers.new("wide", frame=1)
    m.camera = c1
    return s


def main():
    out = "examples/shot"
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    os.makedirs(out, exist_ok=True)
    s = build()
    names = ["Edge", "Behind", "Far", "Clear"]
    rep = shot.run(s, 1, 4, 1, names, log=None)
    f1, f3 = rep["frames"]["1"], rep["frames"]["3"]
    checks = [
        ("two shots, cut at frame 3", [(x["shot"], x["first"], x["last"]) for x in rep["shots"]]
         == [("wide", 1, 2), ("close", 3, 4)]),
        ("Edge about 50% cut off", abs(f1["Edge"]["cut"] - 0.5) < 0.08),
        ("Edge cut at the right only", list(f1["Edge"]["cut_edges"]) == ["right"]),
        ("Edge flagged cut off", any(x.startswith("cut off") for x in f1["Edge"]["flags"])),
        ("Behind fully hidden", f1["Behind"]["hidden"] > 0.95),
        ("Behind hidden by Wall", list(f1["Behind"]["hidden_by"]) == ["Wall"]),
        ("Far small, about 3% tall", 0.02 < f1["Far"]["height"] < 0.05 and "small" in f1["Far"]["flags"]),
        ("Clear fine in shot 1", f1["Clear"]["flags"] == [] and f1["Clear"]["hidden"] == 0),
        ("Clear about 25% tall", abs(f1["Clear"]["height"] - 1 / 4.05) < 0.02),
        ("after the cut, Clear is fine and fills more", f3["Clear"]["flags"] == []
         and f3["Clear"]["height"] > 0.5),
        ("after the cut, Edge is off screen", "off screen" in f3["Edge"]["flags"]),
    ]
    lines = ["Shot check test: four 1 m cubes with planted framing faults, two cameras", ""]
    for name, ok in checks:
        lines.append(f"  {'ok   ' if ok else 'WRONG'}  {name}")
    lines += ["", "Measured in frame 1:"]
    for n in names:
        r = f1[n]
        lines.append(f"  {n}: {r['on_screen']:.1%} on screen, {r['cut']:.1%} cut off {r.get('cut_edges', {})}, "
                     f"{r.get('hidden', 0):.1%} hidden {r.get('hidden_by', {})}, {r.get('height', 0):.1%} of the "
                     f"frame's height: {', '.join(r['flags']) or 'fine'}")
    lines += ["", shot.words(rep), "", f"Whole run incl. loading Blender: {time.perf_counter() - T0:.2f} s"]
    ok_all = all(ok for _, ok in checks)
    lines += ["", "RESULT: " + ("PASS" if ok_all else "FAIL")]
    text = "\n".join(lines)
    print(text)
    open(os.path.join(out, "test_result.txt"), "w").write(text + "\n")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
