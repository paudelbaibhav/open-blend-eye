"""Gray preview of the bicycle: Workbench on the CPU, one gray with cavity shading, on a plain background.

    python models/render_bicycle.py --out examples/bicycle/preview.png [--size 1400 900]
"""

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "models"))

import bpy  # noqa: E402
import bicycle  # noqa: E402
from mathutils import Vector  # noqa: E402


def arg(name, default, n=1, cast=str):
    if name not in sys.argv:
        return default
    i = sys.argv.index(name)
    vals = [cast(v) for v in sys.argv[i + 1:i + 1 + n]]
    return vals[0] if n == 1 else vals


def main():
    out = arg("--out", "out/bicycle_preview.png")
    w, h = arg("--size", [1400, 900], n=2, cast=int)
    t0 = time.perf_counter()
    scene = bicycle.build()

    for ob in scene.objects:
        ob.color = (0.6, 0.6, 0.6, 1)

    cam_data = bpy.data.cameras.new("Preview")
    cam_data.lens = 50
    cam = bpy.data.objects.new("Preview", cam_data)
    cam.location = (1.35, -2.75, 1.05)
    cam.rotation_euler = (Vector((0.08, 0, 0.47)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam

    r = scene.render
    r.engine = "BLENDER_WORKBENCH"
    r.resolution_x, r.resolution_y = w, h
    r.filepath = out
    scene.display.render_aa = "16"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.color_type = "OBJECT"
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.background_type = "VIEWPORT"
    sh.background_color = (0.93, 0.93, 0.93)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    bpy.ops.render.render(write_still=True)
    print(f"Wrote {out} in {time.perf_counter() - t0:.1f} s")


if __name__ == "__main__":
    main()
