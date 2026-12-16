"""Whole-dragon pictures for the eyes, from the turnaround sheet's own view angles (build log step 36).

    python models/body_views.py --blend dragon.blend --out DIR [--show Body_,Wing_] [--size 720]
           [--samples 16] [--only body_front,body_side] [--rest Fire_Rig] [--clay] [--light painter]
           [--prefix storm_] [--cam "body_34=50,1;body_side=90,1"] [--rot 180]

The four views are the 8-view sheet's front (turn_00), 3/4 (turn_01), side (turn_02) and back (turn_04),
at the azimuth and elevation the 360 eye fitted to each drawing (examples/dragon_fire/cameras.json).
A long lens (400 mm, as fitted) keeps the picture near the sheet's flat drawing. Writes
DIR/renders/fire_body_*.png (painted, see-through background: the look-alike colour eye and the
colour picker read these) and, with --clay, DIR/clay/fire_body_*.png (grey clay: the outline and line eyes).
Any creature (step 44): --prefix names the files (storm_body_*.png), --cam sets each view's azimuth and
elevation, --rot turns the whole model about Z first (a model built facing another way).
"""

import json
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "addons"))

from obe_dragon_skin import preview as pv  # noqa: E402

CAMS = json.load(open(os.path.join(ROOT, "examples", "dragon_fire", "cameras.json")))["views"]
VIEWS = {"body_front": "turn_00", "body_34": "turn_01", "body_side": "turn_02", "body_back": "turn_04"}


def arg(name, default=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


def world(ob, step=1):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    ev.to_mesh_clear()
    M = np.array(ob.matrix_world)
    return (V.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])[::step]


def main():
    blend, out = arg("--blend"), arg("--out", "body_views")
    size, samples = int(arg("--size", 720)), int(arg("--samples", 16))
    only = arg("--only", ",".join(VIEWS)).split(",")
    show = arg("--show")
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    sc.timeline_markers.clear()
    sc.render.use_compositing = sc.render.use_sequencer = False
    rest = arg("--rest")
    if rest:
        for r in rest.split(","):
            if r in bpy.data.objects:
                bpy.data.objects[r].data.pose_position = "REST"
    for o in bpy.data.objects:
        if o.animation_data:
            o.animation_data_clear()
    keep = []
    for o in bpy.data.objects:
        if o.type not in ("MESH", "CURVES"):
            continue
        hidden = o.hide_render or o.hide_get() or any(c.hide_render for c in o.users_collection)
        if show:
            hidden = not o.name.startswith(tuple(show.split(",")))
        o.hide_render = hidden
        if not hidden and o.type == "MESH":
            keep.append(o)
    rot = arg("--rot")
    if rot:
        bpy.context.view_layer.update()
        R = np.array(__import__("mathutils").Matrix.Rotation(math.radians(float(rot)), 4, "Z"))
        for o in bpy.data.objects:
            if o.parent is None and o.type in ("MESH", "CURVES", "ARMATURE", "EMPTY"):
                o.matrix_world = __import__("mathutils").Matrix(R.tolist()) @ o.matrix_world
        bpy.context.view_layer.update()
    prefix = arg("--prefix", "fire_")
    pv.studio(sc)
    pv.cycles(sc, res=(size, size), samples=samples)
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    P = np.vstack([world(o, max(1, len(o.data.vertices) // 4000)) for o in keep])
    c = (P.min(0) + P.max(0)) / 2
    os.makedirs(os.path.join(out, "renders"), exist_ok=True)
    cams = {}
    for v in only:
        cv = CAMS[VIEWS[v]]
        # the sheet's front and back drawings are symmetric (both wings spread alike): straight on, not the
        # 12 and 185 degrees the 360 eye fitted to the old model's landmarks
        az = {"body_front": 0.0, "body_back": 180.0}.get(v, cv["azimuth"])
        el = cv["elevation"]
        if v == "body_34":
            # the 360 eye's 53.6 degrees was fitted to the old model's landmarks; on the rebuilt body the
            # outline eye's camera sweep fits the sheet's 3/4 drawing best at 35 degrees, eye level
            # (outline overlap 57 at 53.6, 71 at 35)
            az, el = 35.0, 1.0
        # --cam body_34=40,5 : a view's azimuth and elevation set by hand (the camera fit for the 3/4)
        for spec in (arg("--cam") or "").split(";"):
            if spec.startswith(v + "="):
                az, el = map(float, spec.split("=")[1].split(","))
        cams[v] = pv.aim_camera(sc, P, az, el, lens=400, margin=1.06, center=c,
                                name="Cam_" + v)
    light = arg("--light")          # "painter": the sheet's light, placed around each camera
    if light:
        sys.path.insert(0, ROOT)
        from openblendeye.lighting import painter_rig
    for v in only:
        sc.camera = cams[v]
        if light:
            painter_rig(sc, cams[v], light, float(arg("--light_scale") or 1.0))
        pv.render(sc, os.path.join(out, "renders", f"{prefix}{v}.png"))
    if light:   # the clay views keep the plain studio, so the shape eyes see what they always saw
        for o in bpy.data.objects:
            if o.name.startswith("OBE_Painter_"):
                o.hide_render = True
        pv.studio(sc)
        for nm in ("OBE_Key", "OBE_Rim"):
            bpy.data.objects[nm].hide_render = False
    if "--clay" in sys.argv:
        os.makedirs(os.path.join(out, "clay"), exist_ok=True)
        mat = bpy.data.materials.new("OBE_Body_Clay")
        mat.use_nodes = True
        b = mat.node_tree.nodes.get("Principled BSDF")
        b.inputs["Base Color"].default_value = (0.55, 0.55, 0.56, 1)
        b.inputs["Roughness"].default_value = 0.65
        sc.view_layers[0].material_override = mat
        sc.cycles.samples = max(4, samples // 2)
        for o in bpy.data.objects:
            if o.type == "CURVES":
                o.hide_render = True
        for v in only:
            sc.camera = cams[v]
            pv.render(sc, os.path.join(out, "clay", f"{prefix}{v}.png"))
    print("body views done", out)


if __name__ == "__main__":
    main()
