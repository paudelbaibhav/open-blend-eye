"""Grey clay pictures of a dragon head from the sheet's four head views (build log step 32).

    python models/clay_views.py --blend head.blend --out DIR [--kind new|old] [--size 512] [--samples 8]
                                [--only side,34,front,roar] [--jaw 45]

kind new: a head built by models/sheet_head.py (jaw turns on the Jaw_Hinge empty).
kind old: a full dragon file (fire_head_form.blend etc.): the rig goes to its rest pose, the jaw opens
with the rig's Jaw bone, and everything behind the head is cut away in this picture's copy only.
Both kinds use the same cameras, aimed at the same point, so the old and new heads line up.
"""

import math
import os
import sys

import bpy  # noqa: I001
import bmesh
import numpy as np
from mathutils import Vector

TARGET = Vector((0.0, -0.98, 32.72))
VIEWS = {  # camera direction from the target, distance, lens
    "side": (Vector((1, 0, 0.02)), 7.4, 85),
    "34": (Vector((0.62, -0.78, 0.06)), 7.4, 85),
    "front": (Vector((0, -1, 0.05)), 7.4, 85),
    "roar": (Vector((1, 0, 0.02)), 7.4, 85),
    # step 33 close-ups for judging detail: the eye from the 3/4 front, the open mouth from the 3/4
    "eye": (Vector((0.85, -0.5, 0.12)), 2.0, 85, Vector((0.18, -1.18, 32.89))),
    "mouth": (Vector((0.55, -0.8, 0.25)), 4.2, 85, Vector((0.0, -1.35, 32.42))),
}


def arg(name, default=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


def clay():
    mat = bpy.data.materials.new("ClayView")
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.5, 0.5, 0.5, 1)
    b.inputs["Roughness"].default_value = 0.55
    return mat


S, NX, NY, Y0, Z0 = 0.0066, 20, 238, -1.82, 32.55  # sheet_head.py's trace frame


def principled(name, rgb, rough=0.5, attr=None, cavity=True, emit=0.0):
    """A simple paint: base colour (or a colour attribute) with crevices darkened by pointiness."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Roughness"].default_value = rough
    col = nt.nodes.new("ShaderNodeRGB")
    col.outputs[0].default_value = (*rgb, 1)
    src = col.outputs[0]
    if attr:
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = attr
        src = at.outputs["Color"]
    if cavity:
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.46
        ramp.color_ramp.elements[0].color = (0.35, 0.35, 0.35, 1)
        ramp.color_ramp.elements[1].position = 0.53
        nt.links.new(geo.outputs["Pointiness"], ramp.inputs[0])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(src, mix.inputs[6])
        nt.links.new(ramp.outputs[0], mix.inputs[7])
        src = mix.outputs[2]
    nt.links.new(src, b.inputs["Base Color"])
    if emit:
        nt.links.new(src, b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emit
    return mat


def skin_material():
    """Step 33: skin paint from per-vertex attributes: 'paint' is the colour, 'glow' lights the hot
    seams between some scales (the sheet's orange cracks), crevices darkened by pointiness."""
    mat = principled("Skin", (1, 1, 1), 0.42, attr="paint")
    nt = mat.node_tree
    b = nt.nodes.get("Principled BSDF")
    g = nt.nodes.new("ShaderNodeAttribute")
    g.attribute_name = "glow"
    nt.links.new(g.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 2.5
    return mat


def _attr(me, name, default):
    a = me.attributes.get(name)
    out = np.full(len(me.vertices), default, float)
    if a is not None and a.domain == "POINT":
        a.data.foreach_get("value", out)
    return out


# the paint colours (linear RGB); sheet_eye_views.py --paint and the find-fix-check loop override them
PAINT = {"orange": (0.85, 0.34, 0.04), "crimson": (0.26, 0.014, 0.008), "bright": (0.62, 0.05, 0.015),
         "mouth": (0.66, 0.16, 0.13), "throat": (0.12, 0.02, 0.02), "gum": (0.62, 0.20, 0.16),
         "horn": (0.24, 0.12, 0.05), "eye": (0.95, 0.55, 0.04)}


def _lin(hexs):
    c = np.array([int(hexs[i:i + 2], 16) / 255.0 for i in (1, 3, 5)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


# step 35: the sheet's own colours, picked zone by zone (openblendeye/colour_picker.py, palette.json),
# as linear paint. The paint loop (models/colour_match.py) scales each one until the rendered zone
# matches the picked colour.
PAINT35 = {"red_shadow": "#7d221d", "red_mid": "#a72e26", "red_light": "#d84638", "orange_band": "#e06f2e",
           "orange_lit": "#e66130", "dark": "#521311", "horn": "#6f4230", "teeth": "#e4d6bc", "mouth": "#c26359",
           "eye": "#f48911"}
GAIN35 = {k: 1.0 for k in PAINT35}  # per-zone multipliers from the paint loop
GLOW35 = 0.6  # how hard the hot seams glow
# the dark lines between scales (the sheet's ink: 14% of its head is near-black red, ours had 5%):
# how far in from the free edge the overlap shadow starts (width), how dark it gets (strength),
# the dark at each scale's root, and the dark outline on the belly plates and the spikes
SEAM35 = {"width": 0.25, "strength": 0.75, "root": 0.6, "band": 0.35, "spike": 0.0}


def p35(k):
    return np.clip(_lin(PAINT35[k]) * GAIN35.get(k, 1.0), 0, 1)


def _smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def paint_skin35(o, me, co, nr):
    """Step 35 skin paint, on the shingle scales: zones with clean edges like the sheet's.
    Each scale: its own shade between shadow red and mid red, lighter toward its tip, a hot orange
    rim along its free edge and a dark line just inside the rim (the overlap's shadow). The belly and
    lip bands are cut sharp (two pixels) instead of a soft ramp."""
    x = (co[:, 1] - Y0) / S + NX
    y = NY - (co[:, 2] - Z0) / S
    lat = np.abs(co[:, 0]) / S
    cell = _attr(me, "scale_cell", 0.5)
    edge = _attr(me, "scale_edge", 0.0)
    u = _attr(me, "scale_u", 0.5)
    sh, md, lt = p35("red_shadow"), p35("red_mid"), p35("red_light")
    band, hot, dark = p35("orange_band"), p35("orange_lit"), p35("dark")
    base = sh[None] * (1 - cell[:, None]) + md[None] * cell[:, None]
    tip = _smooth((u - 0.45) / 0.45) * (0.35 + 0.5 * cell)
    base = base * (1 - tip[:, None]) + lt[None] * tip[:, None]
    root = _smooth((0.22 - u) / 0.22) * SEAM35["root"]
    base = base * (1 - root[:, None]) + dark[None] * root[:, None]
    rim = _smooth((edge - 0.55) / 0.25)
    w0 = 0.5 - SEAM35["width"]
    shade = _smooth((edge - w0) / max(SEAM35["width"], 0.05)) * (1 - rim)
    sk = min(SEAM35["strength"], 1.0)
    c = base * (1 - shade[:, None] * sk) + dark[None] * (shade[:, None] * sk)
    hotk = rim * (0.55 + 0.45 * (cell > 0.5))
    c = c * (1 - hotk[:, None]) + hot[None] * hotk[:, None]
    glow = hot[None] * (GLOW35 * rim * (cell > 0.72))[:, None]
    if o.name.startswith("Head_Jaw"):
        t = _smooth((y - 263) / 2.5)
        ltop = np.interp(x, [31, 45, 75, 115, 152, 160], [264, 261, 255, 248, 246, 247])
        inside = (nr[:, 2] > 0.45) & (y < ltop + 6) & (lat < 30)
    else:
        bw = 46
        belly = _smooth((bw - lat) / 2.5) * _smooth((y - 258) / 3.0) * (x < 205)
        # the neck's front (step 35: the neck leans forward, so the band follows the front edge)
        nb = (nr[:, 1] < -0.35) & (y > 262) & (lat < 44)
        belly = np.maximum(belly, nb * _smooth((44 - lat) / 2.5))
        lip = _smooth((y - 247) / 2.0) * (x < 150) * _smooth((lat - 6) / 2.0)
        t = np.maximum(belly, lip)
        bot = np.interp(x, [16, 60, 110, 150, 210], [250, 256, 245, 246, 258])
        inside = (nr[:, 2] < -0.55) & (y > bot - 10) & (x > 26) & (x < 165) & (lat < 40)
    # the band: orange, lighter in each plate's middle, the groove between plates darker
    bandc = band[None] * (1.0 + 0.10 * (1 - edge))[:, None]
    bandc = bandc * (1 - SEAM35["band"] * edge[:, None]) + p35("dark")[None] * (SEAM35["band"] * 0.5 * _smooth((edge - 0.7) / 0.3))[:, None]
    c = c * (1 - t[:, None]) + bandc * t[:, None]
    glow = glow * (1 - t[:, None])
    mouth, throat = p35("mouth"), p35("dark") * 0.35
    mt = np.clip((x - 50) / 110.0, 0, 1)[:, None]
    mcol = mouth[None] * (1 - mt) + throat[None] * mt
    c[inside] = mcol[inside]
    glow[inside] = 0
    return c, glow


def _set_col(me, nm, arr):
    a = me.color_attributes.get(nm) or me.color_attributes.new(nm, "FLOAT_COLOR", "POINT")
    a.data.foreach_set("color", np.hstack([arr, np.ones((len(arr), 1))]).ravel())


def _world(o):
    me = o.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    mw = np.array(o.matrix_world)
    return co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]


def paint_part35(o, n, me):
    """Step 35 paint for the pieces (spikes, horns, teeth, mouth), from the picked palette."""
    if n.startswith("Head_Spikes"):
        tl, tr = _attr(me, "t_len", 0.5), _attr(me, "t_rim", 0.5)
        P = _world(o)
        # one shade per plate (from where it sits), crimson body, orange lit edge low on the plate,
        # the tip burnt to the dark zone's colour over its last third (the sheet's dark tips)
        hsh = np.sin(np.round(P[:, 1] / 0.05) * 12.9898 + np.round(P[:, 2] / 0.05) * 78.233) * 43758.5
        cell = hsh - np.floor(hsh)
        body = p35("red_shadow")[None] * (1 - cell[:, None]) + p35("red_mid")[None] * cell[:, None]
        lit = _smooth((tr - 0.6) / 0.3) * _smooth((0.75 - tl) / 0.35)
        c = body * (1 - lit[:, None]) + p35("orange_lit")[None] * lit[:, None]
        mid = _smooth((tl - 0.15) / 0.3) * (1 - lit) * 0.45
        c = c * (1 - mid[:, None]) + p35("red_light")[None] * mid[:, None]
        # step 35: a dark ink line along both edges of each plate (the sheet outlines every spike)
        ink = SEAM35["spike"] * _smooth((tr - 0.85) / 0.12) * (1 - lit)
        c = c * (1 - ink[:, None]) + p35("dark")[None] * ink[:, None]
        tip = _smooth((tl - 0.62) / 0.3)
        c = c * (1 - tip[:, None]) + (p35("dark") * 0.55)[None] * tip[:, None]
        _set_col(me, "paint", c)
        m = principled("Spike35", (1, 1, 1), 0.45, attr="paint")
    elif n.startswith("Horn"):
        P = _world(o)
        root = P[np.argsort(np.abs(P[:, 0]))[:30]].mean(0)
        d = np.linalg.norm(P - root, axis=1)
        u = (d - d.min()) / max(np.ptp(d), 1e-6)
        hn = p35("horn")
        c = hn[None] * (0.75 + 0.5 * _smooth(u / 0.6))[:, None]
        c = c * (1 - _smooth((u - 0.8) / 0.2) * 0.55)[:, None]
        _set_col(me, "paint", c)
        m = principled("Horn35", (1, 1, 1), 0.5, attr="paint")
    elif n.startswith("Head_Teeth"):
        P = _world(o)
        c = np.tile(p35("teeth"), (len(P), 1))
        _set_col(me, "paint", c)
        m = principled("Tooth35", (1, 1, 1), 0.3, attr="paint", cavity=False)
    elif n.startswith("Head_Gums"):
        m = principled("Gum35", tuple(p35("mouth") * 0.85), 0.4, cavity=False)
    elif n == "Tongue":
        m = principled("Tongue35", tuple(p35("mouth") * np.array((1.0, 0.8, 0.8))), 0.35, cavity=False)
    elif n.startswith("Head_Mouth_Walls"):
        P = _world(o)
        x = (P[:, 1] - Y0) / S + NX
        # the sheet's roar is pink-red deep into the mouth, only the throat goes dark
        mt = _smooth((x - 85) / 90.0)[:, None]
        c = (p35("mouth") * 0.9)[None] * (1 - mt) + (p35("dark") * 0.4)[None] * mt
        _set_col(me, "paint", c)
        m = principled("MouthInside35", (1, 1, 1), 0.5, attr="paint", cavity=False)
    else:
        return False
    me.materials.clear()
    me.materials.append(m)
    return True


def paint_new():
    """Colour by part, from the sheet: red scales, orange belly and lips, brown horns, ivory teeth, amber eyes.
    Step 33: every scale gets its own shade, seams go dark (a few glow orange), the mouth inside is
    pink-red with a dark throat, the belly band is as wide as the sheet's."""
    P = {k: np.array(v) for k, v in PAINT.items()}
    orange, crimson, bright = P["orange"], P["crimson"], P["bright"]
    mouth, throat, gum = P["mouth"], P["throat"], P["gum"]
    skin = skin_material()
    sk = bpy.data.objects.get("Head_Skull")
    s35 = bool(sk and sk.data.attributes.get("scale_u") is not None)
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.data.vertices:
            continue
        n = o.name
        me = o.data
        if s35 and paint_part35(o, n, me):
            continue
        if n.startswith(("Head_Skull", "Head_Jaw")) and not n.endswith("_Base"):
            mw = np.array(o.matrix_world)
            co = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
            nr = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("normal", nr)
            nr = nr.reshape(-1, 3) @ mw[:3, :3].T
            x = (co[:, 1] - Y0) / S + NX
            y = NY - (co[:, 2] - Z0) / S
            lat = np.abs(co[:, 0]) / S
            if me.attributes.get("scale_u") is not None:
                c, glow = paint_skin35(o, me, co, nr)
                for nm, arr in (("paint", c), ("glow", glow)):
                    a = me.color_attributes.get(nm) or me.color_attributes.new(nm, "FLOAT_COLOR", "POINT")
                    a.data.foreach_set("color", np.hstack([arr, np.ones((len(arr), 1))]).ravel())
                me.materials.clear()
                me.materials.append(skin)
                continue
            cell = _attr(me, "scale_cell", 0.5)
            edge = _attr(me, "scale_edge", 0.0)
            # one shade per scale, between crimson and bright red, lighter in the middle of the plate
            base = crimson[None] * (1 - cell[:, None]) + bright[None] * cell[:, None]
            base = base * (1.0 + 0.12 * (1 - edge))[:, None]
            if n.startswith("Head_Jaw"):
                t = np.clip((y - 262) / 8.0, 0, 1)
                ltop = np.interp(x, [31, 45, 75, 115, 152, 160], [264, 261, 255, 248, 246, 247])
                inside = (nr[:, 2] > 0.45) & (y < ltop + 6) & (lat < 30)  # top of the jaw: inside the mouth
            else:
                belly = np.clip((46 - lat) / 10.0, 0, 1) * np.clip((y - 256) / 12.0, 0, 1) * (x < 205)
                lip = np.clip((y - 246) / 6.0, 0, 1) * (x < 150) * np.clip((lat - 6) / 6, 0, 1)
                t = np.maximum(belly, lip)
                bot = np.interp(x, [16, 60, 110, 150, 210], [250, 256, 245, 246, 258])
                inside = (nr[:, 2] < -0.55) & (y > bot - 10) & (x > 26) & (x < 165) & (lat < 40)
            c = base * (1 - t[:, None]) + orange[None] * t[:, None]
            # seams dark, and every fourth or so seam glows orange like the sheet's hot cracks
            hot = (cell > 0.93) & (t < 0.5)
            c = c * (1 - 0.5 * edge[:, None] * (~hot)[:, None])
            glow = np.zeros_like(c)
            glow[hot] = np.array((1.0, 0.32, 0.02))[None] * (edge[hot] ** 2)[:, None] * 0.35
            mt = np.clip((x - 50) / 110.0, 0, 1)[:, None]
            mcol = mouth[None] * (1 - mt) + throat[None] * mt
            c[inside] = mcol[inside]
            glow[inside] = 0
            for nm, arr in (("paint", c), ("glow", glow)):
                a = me.color_attributes.get(nm) or me.color_attributes.new(nm, "FLOAT_COLOR", "POINT")
                a.data.foreach_set("color", np.hstack([arr, np.ones((len(arr), 1))]).ravel())
            m = skin
        elif n.startswith("Horn"):
            m = principled("Horn", tuple(PAINT["horn"]), 0.5)
        elif n.startswith("Head_Spikes"):
            m = principled("Spike", (1, 1, 1), 0.45, attr="paint" if me.color_attributes.get("paint") else None)
        elif n.startswith("Head_Teeth"):
            m = principled("Tooth", (0.80, 0.74, 0.58), 0.35, cavity=False)
        elif n.startswith("Head_Gums"):
            m = principled("Gum", tuple(gum), 0.4, cavity=False)
        elif n.startswith("Eye"):
            if me.color_attributes.get("paint"):
                m = principled("Eye", (1, 1, 1), 0.15, attr="paint", cavity=False, emit=0.35)
            else:
                m = principled("Eye", (0.95, 0.55, 0.04), 0.2, cavity=False, emit=0.6)
        elif n.startswith("Head_Mouth_Walls"):  # step 34: the mouth's inside, mouth red to dark throat
            mw = np.array(o.matrix_world)
            co = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            x = ((co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3])[:, 1] - Y0) / S + NX
            mt = np.clip((x - 50) / 110.0, 0, 1)[:, None]
            c = (mouth * 0.7)[None] * (1 - mt) + throat[None] * mt
            a = me.color_attributes.get("paint") or me.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
            a.data.foreach_set("color", np.hstack([c, np.ones((len(c), 1))]).ravel())
            m = principled("MouthInside", (1, 1, 1), 0.5, attr="paint", cavity=False)
        elif n == "Tongue":
            m = principled("Tongue", (0.62, 0.18, 0.18), 0.35, cavity=False)
        else:
            continue
        me.materials.clear()
        me.materials.append(m)


def setup(kind, jaw=0.0, colour=False):
    sc = bpy.context.scene
    mat = clay()
    for o in bpy.data.objects:  # animated visibility (shots) would hide parts in a still
        if o.type in ("MESH", "CURVES") and o.animation_data:
            o.animation_data_clear()
        if o.type == "CURVES":
            o.hide_render = True
    if kind == "old":
        for o in bpy.data.objects:
            if o.type == "ARMATURE":
                o.data.pose_position = "POSE"
                for pb in o.pose.bones:
                    pb.location = (0, 0, 0)
                    pb.rotation_quaternion = (1, 0, 0, 0)
                    pb.rotation_euler = (0, 0, 0)
                    pb.scale = (1, 1, 1)
                if o.animation_data:
                    o.animation_data.action = None
        bpy.context.view_layer.update()
        if jaw:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import pose_dragon as PD

            PD.jaw_open([o for o in bpy.data.objects if o.type == "ARMATURE"][0], jaw)
            bpy.context.view_layer.update()
        for o in list(bpy.data.objects):
            if o.type == "MESH" and o.visible_get():
                cut_behind(o)
    for o in bpy.data.objects:
        if o.type == "MESH" and colour:
            o.visible_shadow = o.visible_camera = True
            o.hide_render = bool(o.users_collection and o.users_collection[0].name == "Sheet_Head_Base")
            continue
        if o.type == "MESH":
            o.data.materials.clear()
            o.data.materials.append(mat)
            if o.data.polygons:
                o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons))
                o.data.update()
            for slot in o.material_slots:  # object-linked slots would hide the clay
                slot.link = "OBJECT"
                slot.material = mat
            o.visible_shadow = o.visible_camera = True
            o.hide_render = bool(o.users_collection and o.users_collection[0].name == "Sheet_Head_Base")
    if colour and kind == "new":
        paint_new()
    sc.render.engine = "CYCLES"
    sc.timeline_markers.clear()  # shot markers bound to cameras would switch away from ours
    sc.render.use_border = False
    sc.render.resolution_percentage = 100
    sc.render.use_compositing = False
    sc.render.use_sequencer = False
    sc.view_settings.view_transform = "Standard"
    sc.cycles.device = "CPU"
    sc.render.film_transparent = False
    world = bpy.data.worlds.new("W") if not sc.world else sc.world
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.8, 0.8, 0.82, 1)
    bg.inputs[1].default_value = 0.45
    # key light from upper front left, like the sheet
    ld = bpy.data.lights.new("Key", "SUN")
    ld.energy = 2.6
    ld.angle = math.radians(8)
    key = bpy.data.objects.new("Key", ld)
    sc.collection.objects.link(key)
    key.rotation_euler = (math.radians(50), 0, math.radians(-120))
    return sc


def cut_behind(o):
    """Bake the posed mesh and keep only the head (this picture's copy, the file is not saved)."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=False, depsgraph=dg)
    me.transform(o.matrix_world)
    for m in list(o.modifiers):
        o.modifiers.remove(m)
    o.parent = None
    o.matrix_world = o.matrix_world.Identity(4)
    o.data = me
    bm = bmesh.new()
    bm.from_mesh(me)
    kill = [v for v in bm.verts if v.co.y > -0.30 or v.co.z < 31.75]
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    bm.to_mesh(me)
    bm.free()


def open_mouth(kind, deg):
    if kind == "new":
        h = bpy.data.objects.get("Jaw_Hinge")
        if h:
            h.rotation_euler = (math.radians(deg), 0, 0)
    else:
        return "old-jaw"


def render(sc, view, path, size, samples):
    d, dist, lens = VIEWS[view][:3]
    target = VIEWS[view][3] if len(VIEWS[view]) > 3 else TARGET
    cam_d = bpy.data.cameras.new("C")
    cam_d.lens = lens
    cam = bpy.data.objects.new("C", cam_d)
    sc.collection.objects.link(cam)
    cam.location = target + d.normalized() * dist
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    sc.render.resolution_x = sc.render.resolution_y = size
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    blend, out = arg("--blend"), arg("--out")
    kind = arg("--kind", "new")
    size, samples = int(arg("--size", 512)), int(arg("--samples", 8))
    only = arg("--only", "side,34,front,roar").split(",")
    jaw = float(arg("--jaw", 45))
    colour = "--colour" in sys.argv
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=blend)
    if kind == "old":
        # the old dragon's jaw is a rig bone: the mesh is baked per pose, so the roar is its own run
        views = [v for v in only if v != "roar"]
        if "roar" in only and views:
            raise SystemExit("old kind: render roar in its own run (--only roar)")
        sc = setup(kind, jaw if only == ["roar"] else 0.0, colour)
    else:
        sc = setup(kind, colour=colour)
    for v in only:
        if v in ("roar", "mouth") and kind == "new":
            open_mouth(kind, jaw)
        render(sc, v, os.path.join(out, v + ".png"), size, samples)


if __name__ == "__main__":
    main()
