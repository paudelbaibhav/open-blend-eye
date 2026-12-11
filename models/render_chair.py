"""A nicer preview of the chair: Cycles on the CPU, wood material, soft light, floor.

    python models/render_chair.py --out examples/chair/preview.png [--samples 64] [--size 1200 900]
"""

import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "models"))

import bpy  # noqa: E402
import chair  # noqa: E402
from mathutils import Vector  # noqa: E402


def arg(name, default, n=1, cast=str):
    if name not in sys.argv:
        return default
    i = sys.argv.index(name)
    vals = [cast(v) for v in sys.argv[i + 1:i + 1 + n]]
    return vals[0] if n == 1 else vals


def look_at(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def main():
    out = arg("--out", "out/chair_preview.png")
    samples = arg("--samples", 64, cast=int)
    w, h = arg("--size", [1200, 900], n=2, cast=int)
    t0 = time.perf_counter()
    scene = chair.build()

    # Floor: a large plane with a pale, slightly rough finish.
    bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 0, 0))
    floor = bpy.context.object
    floor.name = "Floor"
    fm = bpy.data.materials.new("Floor")
    fm.use_nodes = True
    fb = fm.node_tree.nodes["Principled BSDF"]
    fb.inputs["Base Color"].default_value = (0.62, 0.58, 0.53, 1)
    fb.inputs["Roughness"].default_value = 0.8
    floor.data.materials.append(fm)

    # Back wall so the light has something to fall off against.
    bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 1.6, 4), rotation=(math.radians(90), 0, 0))
    wall = bpy.context.object
    wall.name = "Wall"
    wall.data.materials.append(fm)

    # Soft key light from the front left, a weaker fill from the right, and a dim sky.
    key = bpy.data.lights.new("Key", "AREA")
    key.energy, key.size = 160, 1.6
    key_ob = bpy.data.objects.new("Key", key)
    key_ob.location = (-1.6, -1.8, 2.2)
    look_at(key_ob, (0, 0, 0.45))
    scene.collection.objects.link(key_ob)
    fill = bpy.data.lights.new("Fill", "AREA")
    fill.energy, fill.size = 60, 2.0
    fill_ob = bpy.data.objects.new("Fill", fill)
    fill_ob.location = (2.0, -1.2, 1.4)
    look_at(fill_ob, (0, 0, 0.45))
    scene.collection.objects.link(fill_ob)
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.6, 0.68, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
    scene.world = world

    cam_data = bpy.data.cameras.new("Camera")
    cam_data.lens = 50
    cam = bpy.data.objects.new("Camera", cam_data)
    cam.location = (1.55, -1.9, 1.15)
    look_at(cam, (0, 0.02, 0.42))
    scene.collection.objects.link(cam)
    scene.camera = cam

    r = scene.render
    r.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except TypeError:
        pass
    scene.cycles.max_bounces = 6
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in
                                                           scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    r.filepath = os.path.abspath(out)
    os.makedirs(os.path.dirname(r.filepath), exist_ok=True)
    bpy.ops.render.render(write_still=True)
    print(f"preview {out}: {w}x{h}, {samples} samples, CPU, {time.perf_counter() - t0:.1f} s")


if __name__ == "__main__":
    main()
