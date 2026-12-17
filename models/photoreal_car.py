"""Build the car drift scene and give it the photoreal pass (step 53).

python -m models.photoreal_car plans/car_drift.json --out photo.blend --frames 40 150 --size 960 --samples 32
Runs the same on the cloud (bpy module) and the Acer (blender -b -P ... -- args)."""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import bpy  # noqa: E402
from openblendeye import car as carmod, road_set, drift, photoreal  # noqa: E402


def args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", default="photo.blend")
    ap.add_argument("--frames", nargs="*", type=int, default=[])
    ap.add_argument("--range", nargs=3, type=int, default=None, help="first last step")
    ap.add_argument("--dir", default="frames")
    ap.add_argument("--size", type=int, default=960)
    ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--threshold", type=float, default=0.03)
    ap.add_argument("--depth", default="16", choices=["8", "16"], help="PNG bit depth (8 for frames sent back from the Acer)")
    ap.add_argument("--device", default="CPU", help="CPU, GPU (CUDA) or HYBRID (CUDA + CPU)")
    ap.add_argument("--nograss", action="store_true")
    ap.add_argument("--load", default=None, help="open a saved photo.blend instead of building")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--tile", type=int, default=0, help="Cycles tile size; small tiles and no persistent data keep RAM low (Acer at 1080p)")
    return ap.parse_args(argv)


def gpu(kind):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "CUDA"
    prefs.refresh_devices()
    for d in prefs.devices:
        d.use = d.type == "CUDA" or (kind == "HYBRID" and d.type == "CPU")
    return [d.name for d in prefs.devices if d.use]


def main():
    a = args()
    t0 = time.time()
    if a.load:
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.load))
        cams = [(bpy.data.objects[n], f0, f1) for n, f0, f1 in json.loads(bpy.context.scene["obe_cams"])]
    else:
        plan = json.load(open(a.plan))
        carmod.clean_scene()
        road = road_set.build(plan)
        root, shell, wheels, L = carmod.build(plan)
        run, cams = drift.build(plan, road, root, wheels)
        rep = photoreal.apply(plan, road, cams, grass_on=not a.nograss)
        bpy.context.scene["obe_cams"] = json.dumps([(ob.name, f0, f1) for ob, f0, f1 in cams])
        print("photoreal", rep, "built in", round(time.time() - t0, 1), flush=True)
    photoreal.render(a.size, a.samples, a.threshold, "CPU" if a.device == "CPU" else "GPU")
    sc = bpy.context.scene
    sc.render.image_settings.color_depth = a.depth
    if a.tile:
        sc.cycles.use_auto_tile = True
        sc.cycles.tile_size = a.tile
        sc.render.use_persistent_data = False
    if a.threads:
        sc.render.threads_mode = "FIXED"
        sc.render.threads = a.threads
    if a.device != "CPU":
        print("devices", gpu(a.device), flush=True)
    if not a.load:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))
    os.makedirs(a.dir, exist_ok=True)
    frames = list(a.frames)
    if a.range:
        r0, r1, st = a.range
        frames += list(range(r0, r1 + (1 if st > 0 else -1), st))
    for f in frames:
        path = os.path.join(a.dir, f"f{f:04d}.png")
        if os.path.exists(path):
            continue
        sc.frame_set(f)
        for ob, f0, f1 in cams:
            if f0 <= f <= f1:
                sc.camera = ob
        sc.render.filepath = path
        t1 = time.time()
        bpy.ops.render.render(write_still=True)
        print("frame", f, round(time.time() - t1, 1), flush=True)


if __name__ == "__main__":
    main()
