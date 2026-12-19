"""Blender startup script: render Cycles on every NVIDIA GPU the machine has.

Run it before the scene or the build script, in the same Blender call:

    blender -b scene.blend -P tools/kaggle/use_gpu.py -f 1
    blender -b --factory-startup -P tools/kaggle/use_gpu.py -P models/x.py -- args

It turns on OptiX (or CUDA if OptiX is missing) for every matching device, and
keeps every scene on GPU: now, after any .blend loads, and just before any
render starts, so scenes a script builds later are covered too. With no GPU it
prints a warning and leaves Cycles on the CPU.

Set OBE_GPU_REPORT=/path/file.json to have it write what it found there.
"""

import json
import os

import bpy
from bpy.app.handlers import persistent

_STATE = {"kind": None, "devices": []}


def enable_devices():
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.refresh_devices()
        matching = [d for d in prefs.devices if d.type == kind]
        if not matching:
            continue
        for d in prefs.devices:
            d.use = d.type == kind
        return kind, [d.name for d in matching]
    return None, []


def _all_scenes_to_gpu():
    if not _STATE["kind"]:
        return
    for scene in bpy.data.scenes:
        if hasattr(scene, "cycles"):
            scene.cycles.device = "GPU"


@persistent
def _on_load(_dummy=None):
    _all_scenes_to_gpu()


@persistent
def _on_render_pre(_scene=None, _depsgraph=None):
    _all_scenes_to_gpu()


def main():
    kind, names = enable_devices()
    _STATE["kind"], _STATE["devices"] = kind, names
    if kind:
        print(f"[use_gpu] Cycles on {kind}: {', '.join(names)}")
    else:
        print("[use_gpu] WARNING: no OptiX or CUDA device found, Cycles stays on the CPU")
    _all_scenes_to_gpu()
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    if _on_render_pre not in bpy.app.handlers.render_pre:
        bpy.app.handlers.render_pre.append(_on_render_pre)
    report = os.environ.get("OBE_GPU_REPORT")
    if report:
        with open(report, "w") as f:
            json.dump({"kind": kind, "devices": names, "blender": bpy.app.version_string}, f, indent=2)


main()
