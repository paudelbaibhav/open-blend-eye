"""Car drift film v2 (step 56): build the step 53 scene, then the realism study and the free add-ons.

blender -b --python models/realism_v2_car.py -- plans/car_realism_v2.json --out v2.blend --frames 150 --size 960 --samples 32 --device OPTIX
Also runs under the cloud bpy module (python -m models.realism_v2_car ...). Parts that need an
add-on or a smoke bake skip themselves cleanly where those are missing and say so.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import bpy  # noqa: E402
from openblendeye import car as carmod, road_set, drift, photoreal, photoreal_v2  # noqa: E402


def args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", default="v2.blend")
    ap.add_argument("--frames", nargs="*", type=int, default=[])
    ap.add_argument("--range", nargs=3, type=int, default=None, help="first last step")
    ap.add_argument("--dir", default="frames")
    ap.add_argument("--exr", default=None, help="also save the multilayer EXR master here")
    ap.add_argument("--size", type=int, default=960)
    ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--threshold", type=float, default=0.03)
    ap.add_argument("--depth", default="8", choices=["8", "16"])
    ap.add_argument("--device", default="CPU", help="CPU, CUDA, OPTIX or HYBRID")
    ap.add_argument("--nograss", action="store_true")
    ap.add_argument("--notrees", action="store_true")
    ap.add_argument("--nosmoke", action="store_true", help="keep the step 53 volume smoke, no Mantaflow")
    ap.add_argument("--smoke_res", type=int, default=0, help="override the smoke domain resolution (quick tests)")
    ap.add_argument("--bake", action="store_true", help="bake the Mantaflow smoke (cache next to --out)")
    ap.add_argument("--trees_obj", default=None, help="load generated tree protos from this folder instead of the add-on")
    ap.add_argument("--load", default=None, help="open a saved v2.blend instead of building")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--tile", type=int, default=0)
    ap.add_argument("--cams_out", default=None, help="write the baked camera moves (with Shakify) here")
    ap.add_argument("--cams_in", default=None, help="use baked camera moves from this file")
    ap.add_argument("--report", default=None, help="write the build report JSON here")
    ap.add_argument("--jpeg", type=int, default=0, help="save frames as JPEG at this quality (snapshots)")
    ap.add_argument("--detail", action="store_true", help="step 60: the car made of real parts (openblendeye/car_detail.py)")
    return ap.parse_args(argv)


def devices(kind):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    want = "OPTIX" if kind in ("OPTIX",) else "CUDA"
    prefs.compute_device_type = want
    prefs.refresh_devices()
    for d in prefs.devices:
        d.use = d.type == want or (kind == "HYBRID" and d.type == "CPU")
    return [(d.name, d.type) for d in prefs.devices if d.use]


def build(a, plan):
    carmod.clean_scene()
    v2 = plan.get("v2", {})
    got = photoreal_v2.addon_sun(v2)
    if got:
        plan["road"]["sun_elevation"] = got[0]
        v2["sun_place"]["time"] = got[1]
        sun_note = {"sun_from": "Sun Position add-on", "elevation": got[0], "local_time": got[1]}
    elif "sun_addon_el" in v2:
        plan["road"]["sun_elevation"] = v2["sun_addon_el"]
        sun_note = {"sun_from": "Sun Position numbers saved in the plan", "elevation": v2["sun_addon_el"]}
    else:
        sun_note = {"sun_from": "plan numbers"}
    road = road_set.build(plan)
    root, shell, wheels, L = carmod.build(plan)
    detail_rep = None
    if a.detail:
        from openblendeye import car_detail
        detail_rep = car_detail.apply(plan, root, shell, wheels, L)
    run, cams = drift.build(plan, road, root, wheels)
    rep = {"v1": photoreal.apply(plan, road, cams, grass_on=not a.nograss)}
    rep["v2"] = photoreal_v2.apply(plan, cams)
    rep["sun_note"] = sun_note
    if detail_rep:
        rep["car_detail"] = detail_rep
    if not a.notrees:
        from openblendeye import trees_v2
        rep["trees"] = trees_v2.apply(plan, a.trees_obj)
    if not a.nosmoke:
        from openblendeye import smoke_v2
        if a.smoke_res:
            plan["v2"]["smoke"]["resolution"] = a.smoke_res
        rep["smoke"] = smoke_v2.apply(plan, run, os.path.join(os.path.dirname(os.path.abspath(a.out)), "smoke_cache"), bake=a.bake)
    sc = bpy.context.scene
    sc["obe_cams"] = json.dumps([(ob.name, f0, f1) for ob, f0, f1 in cams])
    sc["obe_v2_report"] = json.dumps(rep, default=str)
    return cams, rep


def main():
    a = args()
    t0 = time.time()
    plan = json.load(open(a.plan))
    if a.load:
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.load))
        sc = bpy.context.scene
        cams = [(bpy.data.objects[n], f0, f1) for n, f0, f1 in json.loads(sc["obe_cams"])]
        photoreal_v2.addon_on("camera_shakify")
        photoreal_v2.addon_on("sun_position")
    else:
        cams, rep = build(a, plan)
        print("v2 built", json.dumps(rep, default=str), round(time.time() - t0, 1), "s", flush=True)
    sc = bpy.context.scene
    if a.cams_in:
        print("cams loaded", photoreal_v2.load_cams(cams, a.cams_in), flush=True)
    if a.cams_out:
        print("cams baked", photoreal_v2.bake_cams(cams, a.cams_out), flush=True)
    if a.report and not a.load:
        open(a.report, "w").write(json.dumps(rep, default=str, indent=1))
    photoreal.render(a.size, a.samples, a.threshold, "CPU" if a.device == "CPU" else "GPU")
    photoreal_v2.compositor(sc, plan["v2"], os.path.abspath(a.exr) + os.sep if a.exr else None)
    st = sc.render.image_settings
    if a.jpeg:
        st.file_format = "JPEG"
        st.quality = a.jpeg
    else:
        st.file_format = "PNG"
        st.color_depth = a.depth
    if a.tile:
        sc.cycles.use_auto_tile = True
        sc.cycles.tile_size = a.tile
        sc.render.use_persistent_data = False
    if a.threads:
        sc.render.threads_mode = "FIXED"
        sc.render.threads = a.threads
    if a.device != "CPU":
        print("devices", devices(a.device), flush=True)
    if not a.load:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))
    os.makedirs(a.dir, exist_ok=True)
    frames = list(a.frames)
    if a.range:
        r0, r1, s = a.range
        frames += list(range(r0, r1 + (1 if s > 0 else -1), s))
    ext = "jpg" if a.jpeg else "png"
    for f in frames:
        path = os.path.join(a.dir, f"f{f:04d}.{ext}")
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
