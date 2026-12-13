"""Check the scene diff on two versions of a small scene with known changes.

Before: cubes A, B, C and an armature with two bones and a 2-key action.
After, planted:
  A         moved 30 cm                                         A moved 30.0 cm
  B         its top four points raised 5 cm                     4 of 8 points moved, most 5.0 cm
  C         removed; D added                                    C removed, D added
  Rig       bone "tip" rest pose moved 10 cm; one key moved      1 bone moved 10.0 cm; 1 curve changed
Anything else reported is wrong.

    python tests/test_scene_diff.py [--out examples/scene_diff]
"""

import os
import sys
import tempfile
import time

T0 = time.perf_counter()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import bpy  # noqa: E402
from openblendeye import scene_diff  # noqa: E402

CV = [(-.5, -.5, -.5), (.5, -.5, -.5), (.5, .5, -.5), (-.5, .5, -.5),
      (-.5, -.5, .5), (.5, -.5, .5), (.5, .5, .5), (-.5, .5, .5)]
CF = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def cube(s, name, at, V=CV):
    me = bpy.data.meshes.new(name)
    me.from_pydata(V, [], CF)
    ob = bpy.data.objects.new(name, me)
    ob.location = at
    s.collection.objects.link(ob)
    return ob


def build(after):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    cube(s, "A", (0.3, 0, 0) if after else (0, 0, 0))
    cube(s, "B", (3, 0, 0), [(x, y, z + (0.05 if after and z > 0 else 0)) for x, y, z in CV])
    cube(s, "D" if after else "C", (6, 0, 0))
    arm = bpy.data.armatures.new("Rig")
    rig = bpy.data.objects.new("Rig", arm)
    s.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    b1 = arm.edit_bones.new("root")
    b1.head, b1.tail = (0, 0, 0), (0, 0, 1)
    b2 = arm.edit_bones.new("tip")
    b2.head, b2.tail = (0, 0, 1), (0, 0, 2.1 if after else 2.0)
    b2.parent = b1
    bpy.ops.object.mode_set(mode="OBJECT")
    pb = rig.pose.bones["tip"]
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = (0, 0, 0)
    pb.keyframe_insert("rotation_euler", index=0, frame=1)
    pb.rotation_euler = (0.5 if after else 0.4, 0, 0)
    pb.keyframe_insert("rotation_euler", index=0, frame=10)
    path = os.path.join(tempfile.gettempdir(), f"scene_diff_{'after' if after else 'before'}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    return path


def main():
    out = "examples/scene_diff"
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    os.makedirs(out, exist_ok=True)
    before, after = build(False), build(True)
    ch = scene_diff.compare(before, after)
    says = [c["say"] for c in ch]
    want = [
        ("C removed", lambda t: t.startswith("C (mesh) was removed")),
        ("D added", lambda t: t.startswith("D (mesh) was added")),
        ("A moved 30.0 cm", lambda t: t == "A moved 30.0 cm"),
        ("B: 4 of 8 points moved, most 5.0 cm", lambda t: t.startswith("B: 4 of 8 points moved") and "most 5.0 cm" in t),
        ("Rig: tip bone moved 10.0 cm", lambda t: t.startswith("Rig: 1 bone(s) moved") and "tip by 10.0 cm" in t),
        ("one animation curve changed, bone tip", lambda t: "1 animation curve(s) changed" in t and "bones: tip" in t),
    ]
    lines = ["Scene diff test: two versions of a small scene with six planted changes", ""]
    ok_all = True
    used = set()
    for name, test in want:
        hit = [i for i, t in enumerate(says) if test(t)]
        ok = len(hit) == 1
        used.update(hit)
        ok_all &= ok
        lines.append(f"  {'ok   ' if ok else 'WRONG'}  {name}")
    extra = [t for i, t in enumerate(says) if i not in used]
    ok_all &= not extra
    lines.append(f"  {'ok   ' if not extra else 'WRONG'}  nothing else reported" + (f": {extra}" if extra else ""))
    lines += ["", scene_diff.words(ch), "", f"Whole run incl. loading Blender: {time.perf_counter() - T0:.2f} s",
              "", "RESULT: " + ("PASS" if ok_all else "FAIL")]
    text = "\n".join(lines)
    print(text)
    open(os.path.join(out, "test_result.txt"), "w").write(text + "\n")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
