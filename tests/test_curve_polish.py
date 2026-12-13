"""Check curve_polish on a planted jolt of known size.

A one-bone rig flies its bone along x at 0.10 m a frame for frames 1-49, keyed only every 8 frames,
with one planted fault: on frame 25 the bone jumps 0.60 m sideways in y and back (a one-frame pop).
Expected:
  bake_to_ones        a key on every frame 1-49 (49 keys per curve), values unchanged
  jolts (before)      the biggest jolt is on frame 25, about 120 cm (0.60 out and back: 2 x 60)
  butterworth 3 Hz    the jolt drops below 25 cm, the steady glide is untouched (x at frame 40 within 1 cm)
  hold=[25]           with frame 25 held, its value stays exactly 0.60 m
  other objects       a camera keyed with a hard shake in the same frames keeps every key exactly
                      (the Graph Editor smooths every selected key it can see; only the rig's may move)

    python tests/test_curve_polish.py
"""

import os
import sys
import time

T0 = time.perf_counter()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import bpy  # noqa: E402
from openblendeye import curve_polish as CP  # noqa: E402


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.fps = 24
    arm = bpy.data.armatures.new("A")
    ob = bpy.data.objects.new("Rig", arm)
    s.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    b = arm.edit_bones.new("bone")
    b.head, b.tail = (0, 0, 0), (0, 0, 1)
    bpy.ops.object.mode_set(mode="OBJECT")
    pb = ob.pose.bones["bone"]
    for f in list(range(1, 50, 8)) + [24, 25, 26]:
        pb.location = (0.1 * (f - 1), 0.6 if f == 25 else 0.0, 0.0)
        pb.keyframe_insert("location", frame=f)
    for fc in CP.fcurves(ob):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    s.collection.objects.link(cam)
    for f in range(1, 50):
        cam.rotation_euler = (1.4 + (0.2 if f % 2 else -0.2), 0.0, 0.0)
        cam.keyframe_insert("rotation_euler", frame=f)
    return s, ob


def worst(s):
    res = CP.jolts(s, list(range(1, 50)), ["Rig"], spans=[(1, 49)])
    return res["Rig"][0]


def main():
    ok = True
    s, ob = build()
    CP.bake_to_ones(ob, 1, 49)
    n = [len(fc.keyframe_points) for fc in CP.fcurves(ob)]
    print(f"keys per curve after bake_to_ones: {n} (expected 49 each)")
    ok &= all(k == 49 for k in n)
    w0 = worst(s)
    print(f"before: biggest jolt {w0['max_jolt_cm']:.1f} cm on frame {w0['frame']} (expected about 120 on 25)")
    ok &= w0["frame"] in (24, 25, 26) and 100 < w0["max_jolt_cm"] < 140
    y = [fc for fc in CP.fcurves(ob) if fc.array_index == 1][0]
    x = [fc for fc in CP.fcurves(ob) if fc.array_index == 0][0]
    CP.butterworth(ob, 1, 49, hold=[25], cutoff=3.0)
    print(f"held frame 25: y = {y.evaluate(25):.3f} m (expected 0.600)")
    ok &= abs(y.evaluate(25) - 0.6) < 1e-4
    s, ob = build()
    CP.bake_to_ones(ob, 1, 49)
    CP.butterworth(ob, 1, 49, cutoff=3.0)
    w1 = worst(s)
    x = [fc for fc in CP.fcurves(ob) if fc.array_index == 0][0]
    print(f"after 3 Hz: biggest jolt {w1['max_jolt_cm']:.1f} cm (expected under 25); "
          f"x at frame 40 = {x.evaluate(40):.3f} m (expected 3.900)")
    ok &= w1["max_jolt_cm"] < 25 and abs(x.evaluate(40) - 3.9) < 0.01
    cam = bpy.data.objects["Cam"]
    moved = max(abs(fc.evaluate(f) - (1.4 + (0.2 if f % 2 else -0.2))) for fc in CP.fcurves(cam)
                if fc.array_index == 0 for f in range(1, 50))
    print(f"camera's shake after smoothing the rig: off by at most {moved:.5f} rad (expected 0)")
    ok &= moved < 1e-6
    print(("PASS" if ok else "FAIL") + f" in {time.perf_counter() - T0:.1f} s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
