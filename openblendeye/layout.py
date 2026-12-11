"""The empty canvas eye: four gridded views of a frame, layout.json and a text report.

Front, side and top are orthographic cameras whose frame edges sit on grid lines, so one
grid cell is a known number of Blender units. The shot camera gets a pixel grid. All four
are rendered with Workbench at low resolution, which runs on a plain CPU.

Run with the pip ``bpy`` module:
    python -m openblendeye.layout --blend scene.blend --frame 1 --out out/
    python -m openblendeye.layout --test-cube --out out/
or inside Blender:
    blender -b scene.blend -P openblendeye/layout.py -- --out out/
"""

import argparse
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Vector
from PIL import Image

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from openblendeye.grid import col_label, draw_grid, row_label  # noqa: E402

# Each orthographic view: camera rotation, which world axes run right (h) and up (v)
# in the image, the axis the camera looks along, and which side it sits on.
ORTHO_VIEWS = {
    "front": {"rot": (90, 0, 0), "h": 0, "v": 2, "depth": 1, "side": -1, "looks": "+Y"},
    "side": {"rot": (90, 0, 90), "h": 1, "v": 2, "depth": 0, "side": +1, "looks": "-X"},
    "top": {"rot": (0, 0, 0), "h": 0, "v": 1, "depth": 2, "side": +1, "looks": "-Z"},
}
AXES = "XYZ"
NICE_STEPS = [0.01, 0.02, 0.025, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000]
GEOMETRY_TYPES = {"MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD", "VOLUME", "GREASEPENCIL"}


def parse_args(argv):
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser(description="Render gridded front/side/top/camera views of one frame.")
    p.add_argument("--blend", help=".blend file to open (skip when run inside Blender with the file open)")
    p.add_argument("--test-cube", action="store_true", help="build the known test cube scene instead")
    p.add_argument("--frame", type=int, default=None, help="frame to look at (default: current frame)")
    p.add_argument("--out", default="out", help="output folder; views go to <out>/views/<frame>/")
    p.add_argument("--size", type=int, default=480, help="target pixel size of each orthographic view")
    p.add_argument("--cells", type=int, default=12, help="about how many grid cells across a view")
    p.add_argument("--camera-width", type=int, default=640, help="shot camera image width in pixels")
    p.add_argument("--camera-cell", type=int, default=40, help="shot camera grid cell size in pixels")
    return p.parse_args(argv)


def nice_step(span, cells):
    raw = span / max(cells, 1)
    for s in NICE_STEPS:
        if s >= raw:
            return s
    return NICE_STEPS[-1]


def scene_objects(scene):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objs = []
    for ob in scene.objects:
        if ob.type not in GEOMETRY_TYPES or ob.hide_render or not ob.visible_get():
            continue
        ev = ob.evaluated_get(depsgraph)
        corners = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
        lo = Vector([min(c[i] for c in corners) for i in range(3)])
        hi = Vector([max(c[i] for c in corners) for i in range(3)])
        objs.append({"name": ob.name, "min": lo, "max": hi, "corners": corners})
    return objs


def setup_workbench(scene):
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.color_type = "SINGLE"
    sh.single_color = (0.55, 0.55, 0.55)
    sh.show_object_outline = True
    sh.object_outline_color = (0.1, 0.1, 0.1)
    scene.display.render_aa = "8"
    scene.render.film_transparent = True  # alpha = "something is here", used for measuring
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.resolution_percentage = 100
    scene.render.use_compositing = False
    scene.render.use_sequencer = False


def render_to(scene, cam, res_x, res_y, path):
    scene.camera = cam
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.render.filepath = path
    t = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    return time.perf_counter() - t


def mask_extent(rgba):
    """Pixel bounding box of everything drawn (alpha > 0.5): (x0, y0, x1, y1), inclusive, y down."""
    a = np.asarray(rgba)[:, :, 3] > 127
    if not a.any():
        return None
    ys = np.where(a.any(axis=1))[0]
    xs = np.where(a.any(axis=0))[0]
    return int(xs[0]), int(ys[0]), int(xs[-1]), int(ys[-1])


def cells_text(c0, r0, c1, r1):
    a = f"{col_label(c0)}{row_label(r0)}"
    b = f"{col_label(c1)}{row_label(r1)}"
    return a if a == b else f"{a} to {b}"


def fmt(x):
    return f"{x:.3f}".rstrip("0").rstrip(".") if abs(x) >= 1e-9 else "0"


def run(args):
    t_start = time.perf_counter()
    if args.test_cube:
        from openblendeye.scenes import build_test_cube
        scene = build_test_cube()
        source = "generated test cube"
    else:
        if args.blend:
            bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.blend))
        scene = bpy.context.scene
        source = bpy.data.filepath or "(unsaved scene)"
    frame = args.frame if args.frame is not None else scene.frame_current
    scene.frame_set(frame)
    shot_cam = scene.camera
    r = scene.render
    shot_aspect = (r.resolution_x * r.pixel_aspect_x) / (r.resolution_y * r.pixel_aspect_y)
    shot_res = [r.resolution_x, r.resolution_y]
    objs = scene_objects(scene)
    if not objs:
        raise SystemExit("No visible geometry in the scene.")

    lo = Vector([min(o["min"][i] for o in objs) for i in range(3)])
    hi = Vector([max(o["max"][i] for o in objs) for i in range(3)])
    # Frame the objects and the world origin, so positions read against a fixed point.
    lo = Vector([min(lo[i], 0.0) for i in range(3)])
    hi = Vector([max(hi[i], 0.0) for i in range(3)])
    span = max(hi - lo)
    step = nice_step(span * 1.2, args.cells)

    out_dir = os.path.join(os.path.abspath(args.out), "views", f"{frame:04d}")
    os.makedirs(out_dir, exist_ok=True)
    setup_workbench(scene)

    cam_data = bpy.data.cameras.new("OBE_Ortho")
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "AUTO"
    eye_cam = bpy.data.objects.new("OBE_Ortho", cam_data)
    scene.collection.objects.link(eye_cam)

    layout = {
        "tool": "OpenBlendEye layout", "blender": bpy.app.version_string, "engine": "BLENDER_WORKBENCH",
        "source": source, "frame": frame, "units": "Blender units (metres)", "views": {},
    }
    report_views, seen = [], {}

    for name, v in ORTHO_VIEWS.items():
        hi_ax, vi_ax, di_ax = v["h"], v["v"], v["depth"]
        # Grid-aligned frame: edges on multiples of the step, with one spare cell around the objects.
        left = math.floor(lo[hi_ax] / step) * step - step
        right = math.ceil(hi[hi_ax] / step) * step + step
        bottom = math.floor(lo[vi_ax] / step) * step - step
        top = math.ceil(hi[vi_ax] / step) * step + step
        ncols = round((right - left) / step)
        nrows = round((top - bottom) / step)
        n = max(ncols, nrows)  # square view: grow the short side by whole cells, keep it centred
        left -= math.floor((n - ncols) / 2) * step
        right = left + n * step
        bottom -= math.floor((n - nrows) / 2) * step
        top = bottom + n * step
        cell_px = max(8, round(args.size / n))
        res = n * cell_px
        scale = n * step
        dist = span * 2 + 10
        loc = Vector((0, 0, 0))
        loc[hi_ax] = (left + right) / 2
        loc[vi_ax] = (bottom + top) / 2
        loc[di_ax] = (hi[di_ax] + dist) if v["side"] > 0 else (lo[di_ax] - dist)
        eye_cam.location = loc
        eye_cam.rotation_euler = Euler([math.radians(a) for a in v["rot"]])
        cam_data.ortho_scale = scale
        cam_data.clip_start = 0.01
        cam_data.clip_end = dist * 2 + span * 2
        raw = os.path.join(out_dir, f"_{name}_raw.png")
        secs = render_to(scene, eye_cam, res, res, raw)
        img = Image.open(raw).convert("RGBA")
        os.remove(raw)

        upp = scale / res  # Blender units per pixel
        h_ticks = [fmt(left + i * step) for i in range(n + 1)]
        v_ticks = [fmt(top - i * step) for i in range(n + 1)]
        title = (f"{name.upper()}  looks {v['looks']}  right=+{AXES[hi_ax]} up=+{AXES[vi_ax]}  "
                 f"cell {fmt(step)} m  frame {frame}")
        draw_grid(img, cell_px, title, h_ticks, v_ticks).save(os.path.join(out_dir, f"{name}.png"), optimize=True)

        layout["views"][name] = {
            "type": "ORTHO", "image": f"{name}.png", "camera_location": [round(x, 6) for x in loc],
            "camera_rotation_deg": list(v["rot"]), "looks_along": v["looks"],
            "image_right": "+" + AXES[hi_ax], "image_up": "+" + AXES[vi_ax],
            "ortho_scale": scale, "resolution": [res, res], "units_per_pixel": upp,
            "grid": {"cell_units": step, "cell_px": cell_px, "columns": n, "rows": n,
                     "columns_labels": f"A..{col_label(n - 1)} left to right",
                     "rows_labels": f"1..{n} top to bottom",
                     "left": left, "right": right, "top": top, "bottom": bottom},
            "pixel_to_world": f"{AXES[hi_ax]} = {fmt(left)} + (px + 0.5) * {upp:g}; "
                              f"{AXES[vi_ax]} = {fmt(top)} - (py + 0.5) * {upp:g}",
            "render_seconds": round(secs, 3),
        }

        ext = mask_extent(img)
        if ext:
            x0, y0, x1, y1 = ext
            # Pixel edges -> world: left edge of first pixel, right edge of last pixel.
            w_h0, w_h1 = left + x0 * upp, left + (x1 + 1) * upp
            w_v1, w_v0 = top - y0 * upp, top - (y1 + 1) * upp
            seen[name] = {
                "pixels": [x0, y0, x1, y1],
                AXES[hi_ax]: [w_h0, w_h1], AXES[vi_ax]: [w_v0, w_v1],
                "cells": cells_text(x0 // cell_px, y0 // cell_px, x1 // cell_px, y1 // cell_px),
                "accuracy_units": upp,
            }
        for o in objs:
            eps = 1e-6
            c0 = math.floor((o["min"][hi_ax] - left) / step)
            c1 = math.floor((o["max"][hi_ax] - left - eps) / step)
            r0 = math.floor((top - o["max"][vi_ax]) / step)
            r1 = math.floor((top - o["min"][vi_ax] - eps) / step)
            o.setdefault("cells", {})[name] = cells_text(c0, r0, c1, r1)
        report_views.append(
            f"  {name:6s} ortho, looks {v['looks']}, right=+{AXES[hi_ax]} up=+{AXES[vi_ax]}, {res}x{res} px, "
            f"{fmt(scale)} m across, cell {fmt(step)} m = {cell_px} px ({n}x{n}), A1 top-left corner at "
            f"{AXES[hi_ax]}={fmt(left)} {AXES[vi_ax]}={fmt(top)}, render {secs:.2f} s")

    bpy.data.objects.remove(eye_cam)
    bpy.data.cameras.remove(cam_data)

    # Shot camera with a pixel grid.
    if shot_cam is not None and shot_cam.type == "CAMERA":
        cw = args.camera_width
        ch = max(1, round(cw / shot_aspect))
        raw = os.path.join(out_dir, "_camera_raw.png")
        secs = render_to(scene, shot_cam, cw, ch, raw)
        img = Image.open(raw).convert("RGBA")
        os.remove(raw)
        cell = args.camera_cell
        cd = shot_cam.data
        title = f"CAMERA {shot_cam.name}  {cd.lens:g} mm  {cw}x{ch} px  cell {cell} px  frame {frame}"
        ticks_h = [str(i * cell) for i in range(cw // cell + 1)]
        ticks_v = [str(i * cell) for i in range(ch // cell + 1)]
        draw_grid(img, cell, title, ticks_h, ticks_v).save(os.path.join(out_dir, "camera.png"), optimize=True)
        layout["views"]["camera"] = {
            "type": cd.type, "image": "camera.png", "camera": shot_cam.name,
            "camera_location": [round(x, 6) for x in shot_cam.matrix_world.translation],
            "camera_rotation_deg": [round(math.degrees(a), 4) for a in shot_cam.matrix_world.to_euler()],
            "lens_mm": cd.lens, "sensor_width_mm": cd.sensor_width, "sensor_fit": cd.sensor_fit,
            "resolution": [cw, ch], "scene_resolution": shot_res,
            "grid": {"cell_px": cell, "columns": -(-cw // cell), "rows": -(-ch // cell),
                     "columns_labels": "A.. left to right", "rows_labels": "1.. top to bottom"},
            "render_seconds": round(secs, 3),
        }
        ext = mask_extent(img)
        if ext:
            x0, y0, x1, y1 = ext
            seen["camera"] = {"pixels": [x0, y0, x1, y1],
                              "cells": cells_text(x0 // cell, y0 // cell, x1 // cell, y1 // cell)}
        for o in objs:
            pts = [world_to_camera_view(scene, shot_cam, c) for c in o["corners"]]
            if any(p.z <= 0 for p in pts):
                o["camera_px"] = None
                continue
            xs = [p.x * cw for p in pts]
            ys = [(1 - p.y) * ch for p in pts]
            o["camera_px"] = [min(xs), min(ys), max(xs), max(ys)]
            o.setdefault("cells", {})["camera"] = cells_text(
                int(min(xs) // cell), int(min(ys) // cell), int(max(xs) // cell), int(max(ys) // cell))
        report_views.append(
            f"  camera {shot_cam.name}, {cd.lens:g} mm, {cw}x{ch} px, cell {cell} px, render {secs:.2f} s")

    layout["objects"] = {
        o["name"]: {"min": [round(x, 6) for x in o["min"]], "max": [round(x, 6) for x in o["max"]],
                    "center": [round((a + b) / 2, 6) for a, b in zip(o["min"], o["max"])],
                    "size": [round(b - a, 6) for a, b in zip(o["min"], o["max"])],
                    "cells": o.get("cells", {}),
                    "camera_px": [round(x, 2) for x in o["camera_px"]] if o.get("camera_px") else None}
        for o in objs}
    layout["seen"] = seen
    total = time.perf_counter() - t_start
    layout["total_seconds"] = round(total, 3)
    with open(os.path.join(out_dir, "layout.json"), "w") as fh:
        json.dump(layout, fh, indent=2)

    lines = [f"OpenBlendEye layout report, frame {frame}",
             f"Blender {bpy.app.version_string}, Workbench, source: {source}", "", "Views:"] + report_views
    lines += ["", "Objects (from scene data):"]
    for name, o in layout["objects"].items():
        lines.append(f"  {name}: centre ({', '.join(fmt(x) for x in o['center'])}), "
                     f"size {' x '.join(fmt(x) for x in o['size'])}")
        lines.append("    cells: " + "; ".join(f"{k} {v}" for k, v in o["cells"].items()))
        if o["camera_px"]:
            lines.append("    camera pixels: x {:.1f} to {:.1f}, y {:.1f} to {:.1f}".format(
                o["camera_px"][0], o["camera_px"][2], o["camera_px"][1], o["camera_px"][3]))
    lines += ["", "Seen in the images (from pixels, everything drawn):"]
    for name, s in seen.items():
        if name == "camera":
            x0, y0, x1, y1 = s["pixels"]
            lines.append(f"  camera: pixels x {x0} to {x1}, y {y0} to {y1}, cells {s['cells']}")
        else:
            axes = [k for k in s if k in AXES]
            parts = [f"{a} {fmt(s[a][0])} to {fmt(s[a][1])} (size {fmt(s[a][1] - s[a][0])})" for a in axes]
            lines.append(f"  {name}: " + ", ".join(parts) + f", cells {s['cells']}, +-{fmt(s['accuracy_units'])}")
    lines += ["", f"Total time {total:.2f} s"]
    with open(os.path.join(out_dir, "report.txt"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return out_dir, layout


def main():
    run(parse_args(sys.argv))


if __name__ == "__main__":
    main()
