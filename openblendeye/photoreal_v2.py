"""Car drift film v2 (step 56): the realism study and the free add-on list applied to the step 53 film.

What changes over photoreal.py (skills/realism-core-rules + docs/ANIMATOR_PIPELINE_COMPARE.md):

- light: Blender's own Multiple Scattering sky lights and reflects everything (no 1K HDRI, so no
  resolution limit on the paint reflections); the sun lamp and sky are placed by the free Sun
  Position add-on from a real place, date and time; a softer sun disc for soft shadow edges
- camera: the free Camera Shakify add-on gives every camera a captured hand-held shake in place of
  our noise; the turn-in pass-by gets a longer lens from further back and a 90 degree shutter
- render: passes saved as a half-float multilayer EXR master (mist, vector, normal, cryptomatte,
  light groups for sun and sky), and the picture rebuilt in Blender's own compositor with the
  built-in Essentials node groups (Bloom, Chromatic Aberration, Vignette, Film Grain) and a
  car-ad grade (car a touch richer than the world, read from the cryptomatte)
- wear: fine swirl marks in the clear coat, dusty tyre shoulders, grime in the panel seams

Trees (free MTree add-on) and tyre smoke (Blender's built-in Mantaflow) live in their own modules,
because they run only where the add-on and the bake are (the Legion), see trees_v2.py, smoke_v2.py.
"""
import json
import math
import os

import bpy
from mathutils import Vector

from .car import NT, srgb
from .photoreal import sun_vec, _find, rnode

ESSENTIALS = ("Bloom", "Chromatic Aberration", "Vignette", "Film Grain")


# ------------------------------------------------------------------ add-ons

def addon_on(module):
    """Enable an installed add-on or extension by module name; True when it is usable."""
    import addon_utils
    for name in (module, "bl_ext.blender_org." + module, "bl_ext.user_default." + module):
        try:
            mod = addon_utils.enable(name, default_set=True, persistent=True)
            if mod:
                return name
        except Exception as e:  # noqa: BLE001
            print("addon", name, "failed:", e, flush=True)
    return None


# ------------------------------------------------------------------ sky and sun

def world_v2(p, clouds=True):
    """One procedural sky for everything: the camera sees it with the cloud deck, the scene is lit
    and reflected by the same sky (with the clouds, at a lower weight for light)."""
    sc = bpy.context.scene
    src = bpy.data.worlds.get("OBE_Set_Sky")
    sky_old = next(n for n in src.node_tree.nodes if n.bl_idname == "ShaderNodeTexSky")
    w = bpy.data.worlds.new("OBE_V2_World")
    sc.world = w
    t = NT(w)
    out = t.new("ShaderNodeOutputWorld")
    sky = t.new("ShaderNodeTexSky")
    sky.name = "OBE_Sky"
    for k in ("sky_type", "sun_elevation", "sun_rotation", "altitude", "air_density", "aerosol_density",
              "ozone_density", "sun_disc", "sun_size", "sun_intensity"):
        if hasattr(sky_old, k):
            try:
                setattr(sky, k, getattr(sky_old, k))
            except (AttributeError, TypeError):
                pass
    sky.sky_type = "MULTIPLE_SCATTERING"
    # the sun lamp gives the direct sun; the disc in the sky is only seen (camera, reflections)
    sky_k = p.get("sky_strength", 0.55)
    tc = t.new("ShaderNodeTexCoord")
    d = tc.outputs["Generated"]
    sep = t.new("ShaderNodeSeparateXYZ")
    t.link(d, sep.inputs[0])
    z = sep.outputs["Z"]
    col = sky.outputs[0]
    if clouds:
        zz = t.math("ADD", t.math("MAXIMUM", z, 0.0), 0.06)
        div = t.new("ShaderNodeVectorMath", operation="DIVIDE")
        t.link(d, div.inputs[0])
        cz = t.new("ShaderNodeCombineXYZ")
        t.link(zz, cz.inputs["X"])
        t.link(zz, cz.inputs["Y"])
        cz.inputs["Z"].default_value = 1.0
        t.link(cz.outputs[0], div.inputs[1])
        mp = t.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (0.9, 2.6, 1.0)
        mp.inputs["Rotation"].default_value = (0, 0, math.radians(p.get("sun_azimuth", 330) + 70))
        t.link(div.outputs[0], mp.inputs["Vector"])
        big = t.new("ShaderNodeTexNoise")
        big.inputs["Scale"].default_value = 0.55
        big.inputs["Detail"].default_value = 3.0
        t.link(mp.outputs[0], big.inputs["Vector"])
        fine = t.new("ShaderNodeTexNoise")
        fine.inputs["Scale"].default_value = 4.0
        fine.inputs["Detail"].default_value = 10.0
        fine.inputs["Roughness"].default_value = 0.62
        fine.inputs["Distortion"].default_value = 0.4
        t.link(mp.outputs[0], fine.inputs["Vector"])
        shape = t.math("ADD", t.math("MULTIPLY", big.outputs["Fac"], 0.7), t.math("MULTIPLY", fine.outputs["Fac"], 0.45))
        cover = t.step(shape, 0.56, 0.82)
        horizon = t.step(z, 0.015, 0.16)
        cover = t.math("MULTIPLY", t.math("MULTIPLY", cover, horizon), 0.9)
        sdir = Vector(sun_vec(p))
        dot = t.new("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        t.link(d, dot.inputs[0])
        dot.inputs[1].default_value = tuple(sdir)
        toward = t.step(dot.outputs["Value"], -0.2, 0.95)
        lit = t.mixc(toward, (0.32, 0.27, 0.30, 1.0), (1.6, 0.85, 0.48, 1.0))
        shade = t.step(fine.outputs["Fac"], 0.35, 0.75)
        cloud = t.mixc(shade, t.mixc(0.5, lit, (0.10, 0.09, 0.11, 1.0)), lit)
        cloud_col = t.new("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        cloud_col.inputs[0].default_value = 1.0
        t.link(sky.outputs[0], cloud_col.inputs[6])
        t.link(cloud, cloud_col.inputs[7])
        col = t.mixc(cover, sky.outputs[0], cloud_col.outputs[2])
    bg_cam = t.new("ShaderNodeBackground")
    t.link(col, bg_cam.inputs["Color"])
    bg_cam.inputs["Strength"].default_value = sky_k
    # light from the open sky: the same sky, clouds half as strong, so the light keeps its blue fill
    light_col = t.mixc(0.5, sky.outputs[0], col)
    bg_light = t.new("ShaderNodeBackground")
    t.link(light_col, bg_light.inputs["Color"])
    bg_light.inputs["Strength"].default_value = sky_k * p.get("v2_sky_light", 1.25)
    lp = t.new("ShaderNodeLightPath")
    cam_or_glossy = t.math("MAXIMUM", lp.outputs["Is Camera Ray"], lp.outputs["Is Glossy Ray"])
    t.link(t.mix_shader(cam_or_glossy, bg_light.outputs[0], bg_cam.outputs[0]), out.inputs["Surface"])
    if hasattr(w, "lightgroup"):
        w.lightgroup = "sky"
    return w


def sun_from_place(p, v2):
    """Place the sun with the free Sun Position add-on: a real latitude, date and local time that
    give our golden-hour elevation, turned (north offset) so it comes from the plan's azimuth.
    Falls back to the plan's numbers when the add-on is missing. Returns what was used."""
    sun = bpy.data.objects.get("Set_Sun")
    sun.data.angle = math.radians(v2.get("sun_angle_deg", 1.6))
    if hasattr(sun, "lightgroup"):
        sun.lightgroup = "sun"
    mod = addon_on("sun_position")
    if not mod:
        return {"sun": "plan numbers (Sun Position add-on not found)"}
    sc = bpy.context.scene
    sp = sc.sun_pos_properties
    place = v2["sun_place"]
    sp.usage_mode = "NORMAL"
    sp.use_daylight_savings = False
    sp.latitude = place["lat"]
    sp.longitude = place["lon"]
    sp.UTC_zone = place["utc"]
    sp.year, sp.month, sp.day = place["date"]
    sp.time = place["time"]
    sp.sun_object = sun
    sp.sun_distance = 200.0
    if hasattr(sp, "sky_texture"):
        sp.sky_texture = "OBE_Sky"
    if hasattr(sp, "world"):
        sp.world = bpy.context.scene.world
    # first pass to read where the add-on puts the sun, then turn north so the azimuth matches
    sp.north_offset = 0.0
    bpy.context.view_layer.update()
    try:
        from sun_position import sun_calc  # legacy name
    except ImportError:
        import importlib
        sun_calc = importlib.import_module(mod + ".sun_calc")
    loc = sun_calc.get_sun_coordinates(sp.time, sp.latitude, sp.longitude, sp.UTC_zone,
                                       sp.month, sp.day, sp.year)
    if hasattr(loc, "azimuth"):
        az_add, el_add = math.degrees(loc.azimuth), math.degrees(loc.elevation)
    elif isinstance(loc, (tuple, list)) and len(loc) >= 2:
        az_add, el_add = math.degrees(loc[0]), math.degrees(loc[1])
    else:
        az_add = el_add = None
    # Sun Position puts azimuth 0 at north = +Y and turns clockwise; our plan has x = cos a, y = sin a
    if az_add is not None:
        want = p["sun_azimuth"]
        compass_want = (90.0 - want) % 360.0
        sp.north_offset = math.radians(((az_add - compass_want + 180.0) % 360.0) - 180.0)
    sun_calc_update = getattr(sun_calc, "update_time", None)
    if sun_calc_update:
        try:
            sun_calc_update(bpy.context)
        except Exception as e:  # noqa: BLE001
            print("sun update", e, flush=True)
    bpy.context.view_layer.update()
    d = sun.matrix_world.to_quaternion() @ Vector((0, 0, -1))
    d = -d
    got_az = math.degrees(math.atan2(d.y, d.x)) % 360
    got_el = math.degrees(math.asin(max(-1, min(1, d.z))))
    return {"sun": f"Sun Position add-on: {place['name']} {place['date']} {place['time']:.2f} h",
            "addon_az": az_add, "addon_el": el_add, "lamp_az": round(got_az, 1), "lamp_el": round(got_el, 1)}


# ------------------------------------------------------------------ camera

def shakify(cams, v2):
    """Hand-held shake from the free Camera Shakify add-on (captured real camera motion)."""
    mod = addon_on("camera_shakify")
    if not mod:
        return "Camera Shakify not found"
    used = []
    for ob, f0, f1 in cams:
        name = next((k for k in v2["shakify"] if k in ob.name), None)
        if not name:
            continue
        kind, scale, speed = v2["shakify"][name]
        bpy.context.view_layer.objects.active = ob
        sh = ob.camera_shakes.add()
        sh.shake_type = kind
        sh.influence = scale
        sh.scale = speed
        used.append((ob.name, kind))
    try:
        bpy.ops.object.camera_shakes_fix_global()
    except Exception:  # noqa: BLE001
        pass
    return used


def shutter_keys(cams, v2):
    """180 degree shutter everywhere (core rule 13), narrower on the shots the plan names."""
    sc = bpy.context.scene
    r = sc.render
    for ob, f0, f1 in cams:
        name = next((k for k in v2.get("shutter", {}) if k in ob.name), None)
        r.motion_blur_shutter = v2["shutter"][name] if name else 0.5
        r.keyframe_insert("motion_blur_shutter", frame=f0)
    act = sc.animation_data.action if sc.animation_data else None
    if act:
        for ly in getattr(act, "layers", []):
            for st in ly.strips:
                for cb in getattr(st, "channelbags", []):
                    for fc in cb.fcurves:
                        if "motion_blur_shutter" in fc.data_path:
                            for kp in fc.keyframe_points:
                                kp.interpolation = "CONSTANT"


# ------------------------------------------------------------------ wear

def car_wear():
    """Wear a real car carries: fine swirls in the clear coat seen in the sun, grime in seams."""
    body = bpy.data.materials.get("OBE_Car_Body")
    if not body:
        return
    tr = body.node_tree
    b = _find(body, "ShaderNodeBsdfPrincipled")
    tc = rnode(tr, "ShaderNodeTexCoord")
    sw = rnode(tr, "ShaderNodeTexWave", wave_type="RINGS", rings_direction="SPHERICAL")
    sw.inputs["Scale"].default_value = 60.0
    sw.inputs["Distortion"].default_value = 18.0
    sw.inputs["Detail"].default_value = 3.0
    tr.links.new(tc.outputs["Object"], sw.inputs["Vector"])
    patch = rnode(tr, "ShaderNodeTexNoise")
    patch.inputs["Scale"].default_value = 3.0
    tr.links.new(tc.outputs["Object"], patch.inputs["Vector"])
    m1 = rnode(tr, "ShaderNodeMath", operation="MULTIPLY")
    tr.links.new(sw.outputs["Fac"], m1.inputs[0])
    tr.links.new(patch.outputs["Fac"], m1.inputs[1])
    rough = rnode(tr, "ShaderNodeMapRange")
    tr.links.new(m1.outputs[0], rough.inputs["Value"])
    rough.inputs["From Min"].default_value = 0.15
    rough.inputs["From Max"].default_value = 0.6
    rough.inputs["To Min"].default_value = 0.03
    rough.inputs["To Max"].default_value = 0.075
    inp = b.inputs["Coat Roughness"]
    if not inp.is_linked:
        tr.links.new(rough.outputs["Result"], inp)
    ty = bpy.data.materials.get("OBE_Car_Tyre")
    if ty:
        bt = _find(ty, "ShaderNodeBsdfPrincipled")
        if not bt.inputs["Base Color"].is_linked:
            bt.inputs["Base Color"].default_value = (0.035, 0.033, 0.031, 1.0)
        bt.inputs["Roughness"].default_value = max(0.62, bt.inputs["Roughness"].default_value)


# ------------------------------------------------------------------ passes and compositor

def load_essentials():
    f = os.path.join(bpy.utils.system_resource("DATAFILES"), "assets", "nodes", "compositing_nodes_essentials.blend")
    have = [n for n in ESSENTIALS if n in bpy.data.node_groups]
    need = [n for n in ESSENTIALS if n not in have]
    if need:
        with bpy.data.libraries.load(f, link=False) as (src, dst):
            dst.node_groups = [n for n in need if n in src.node_groups]
    return {n: bpy.data.node_groups.get(n) for n in ESSENTIALS}


def passes(sc):
    vl = sc.view_layers[0]
    vl.use_pass_mist = True
    vl.use_pass_vector = False      # Cycles refuses Vector with motion blur on; blur is in the render
    vl.use_pass_normal = True
    vl.use_pass_z = True
    vl.use_pass_cryptomatte_object = True
    vl.pass_cryptomatte_depth = 4
    vl.cycles.denoising_store_passes = True
    for nm in ("sun", "sky"):
        if nm not in vl.lightgroups:
            vl.lightgroups.add(name=nm)
    sc.world.mist_settings.start = 20.0
    sc.world.mist_settings.depth = 900.0
    sc.world.mist_settings.falloff = "QUADRATIC"


def car_objects():
    return [ob.name for ob in bpy.data.objects if ob.type == "MESH" and ob.name.startswith("Car") and not ob.hide_render]


def compositor(sc, v2, exr_dir=None):
    """The picture rebuilt from the render in Blender's own compositor (scene-linear, before AgX).
    exr_dir: also save every pass as a half-float multilayer EXR master there."""
    g = load_essentials()
    passes(sc)
    if hasattr(sc.render, "compositor_device"):
        sc.render.compositor_device = "CPU"   # GPU compositor needs EGL; the farm machines differ
    nt = bpy.data.node_groups.new("OBE_V2_Comp", "CompositorNodeTree")
    sc.compositing_node_group = nt
    N = nt.nodes
    L = nt.links
    rl = N.new("CompositorNodeRLayers")
    rl.scene = sc
    img = rl.outputs["Image"]
    gv = v2["grade"]
    # car-ad grade: the car a little richer than the world around it (Mixing Light's rule)
    try:
        cm = N.new("CompositorNodeCryptomatteV2")
        cm.scene = sc
        cm.matte_id = ",".join(car_objects())
        L.new(img, cm.inputs["Image"])
        hs = N.new("CompositorNodeHueSat")
        L.new(img, hs.inputs["Image"])
        hs.inputs["Saturation"].default_value = gv["car_saturation"]
        hs.inputs["Value"].default_value = gv["car_value"]
        mix = N.new("CompositorNodeMixRGB") if hasattr(bpy.types, "CompositorNodeMixRGB") else N.new("ShaderNodeMix")
        if mix.bl_idname == "ShaderNodeMix":
            mix.data_type = "RGBA"
            L.new(cm.outputs["Matte"], mix.inputs[0])
            L.new(img, mix.inputs[6])
            L.new(hs.outputs[0], mix.inputs[7])
            img = mix.outputs[2]
        else:
            L.new(cm.outputs["Matte"], mix.inputs[0])
            L.new(img, mix.inputs[1])
            L.new(hs.outputs[0], mix.inputs[2])
            img = mix.outputs[0]
    except Exception as e:  # noqa: BLE001
        print("cryptomatte grade skipped:", e, flush=True)

    def grp(name, src, **vals):
        nd = N.new("CompositorNodeGroup")
        nd.node_tree = g[name]
        L.new(src, nd.inputs[0])
        for k, v in vals.items():
            nd.inputs[k].default_value = v
        return nd

    bl = grp("Bloom", img, Threshold=gv["bloom_threshold"], Strength=gv["bloom_strength"], Size=gv["bloom_size"])
    ca = grp("Chromatic Aberration", bl.outputs["Image"], Factor=gv["ca"])
    vg = grp("Vignette", ca.outputs[0], Factor=gv["vignette"], Feather=0.55)
    fg = grp("Film Grain", vg.outputs[0], Factor=gv["grain"], Animated=True)
    out = N.new("NodeGroupOutput")
    if not nt.interface.items_tree:
        nt.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    L.new(fg.outputs[0], out.inputs[0])
    if exr_dir:
        fo = N.new("CompositorNodeOutputFile")
        fo.directory = exr_dir
        fo.file_name = "m"
        fo.format.file_format = "OPEN_EXR_MULTILAYER"
        fo.format.color_depth = "16"
        fo.format.exr_codec = "DWAA"
        fo.file_output_items.clear()
        for o in rl.outputs:
            if o.enabled and o.name not in ("Alpha",):
                it = fo.file_output_items.new("FLOAT" if o.type == "VALUE" else ("VECTOR" if o.type == "VECTOR" else "RGBA"), o.name)
                L.new(o, fo.inputs[it.name])
    return nt


# ------------------------------------------------------------------ apply

def apply(plan, cams):
    p = plan["road"]
    v2 = plan["v2"]
    rep = {}
    world_v2(p)
    rep.update(sun_from_place(p, v2))
    car_wear()
    shutter_keys(cams, v2)
    rep["shakify"] = shakify(cams, v2)
    return rep


# ------------------------------------------------------------------ farm hand-off

def bake_cams(cams, path):
    """Write every shot camera's world matrix and lens for every frame of its shot, so machines
    without Camera Shakify render the very same hand-held moves."""
    sc = bpy.context.scene
    data = {}
    for ob, f0, f1 in cams:
        rows = []
        for f in range(f0, f1 + 1):
            sc.frame_set(f)
            m = ob.matrix_world
            rows.append([f, [round(v, 6) for r in m for v in r], round(ob.data.lens, 4),
                         round(ob.data.dof.focus_distance, 4)])
        data[ob.name] = rows
    with open(path, "w") as fh:
        json.dump(data, fh)
    return len(data)


def load_cams(cams, path):
    """Put the baked camera moves back as plain keyframes (no add-on needed)."""
    from mathutils import Matrix
    data = json.load(open(path))
    n = 0
    for ob, f0, f1 in cams:
        rows = data.get(ob.name)
        if not rows:
            continue
        if hasattr(ob, "camera_shakes"):
            ob.camera_shakes.clear()
        ob.animation_data_clear()
        ob.parent = None
        ob.constraints.clear()
        ob.delta_location = (0, 0, 0)
        ob.delta_rotation_euler = (0, 0, 0)
        ob.rotation_mode = "XYZ"
        prev = None
        for f, m, lens, fd in rows:
            M = Matrix([m[0:4], m[4:8], m[8:12], m[12:16]])
            loc, rot, _ = M.decompose()
            ob.location = loc
            e = rot.to_euler("XYZ", prev) if prev is not None else rot.to_euler("XYZ")
            ob.rotation_euler = e
            prev = e
            ob.keyframe_insert("location", frame=f)
            ob.keyframe_insert("rotation_euler", frame=f)
            ob.data.lens = lens
            ob.data.keyframe_insert("lens", frame=f)
            ob.data.dof.focus_distance = fd
            ob.data.dof.keyframe_insert("focus_distance", frame=f)
        n += 1
    return n
