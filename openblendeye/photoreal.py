"""Photoreal pass over a built car drift scene (step 53).

Takes the scene that road_set + car + drift build and replaces what made it read as CG
(target list: car_photoreal/REFERENCE.md):

- world: the physical sky with a cloud layer for what the camera sees, and a real captured
  golden-hour sky (Poly Haven's spruit_sunrise, the 1K copy that ships with Blender, CC0) for
  everything the scene reflects and is lit by, turned so its sun sits where our sun lamp is
- car: orange peel in the clear coat, dust low on the body, rubber and brake tweaks
- road: aggregate, cracks, sealed tar lines, patches, oil in the lanes, dust at the edges
- ground: grass in several scales with dry patches and dirt, real grass blades near the road,
  darker rock with strata, cracks and lichen
- far mountains: more detail in the silhouette, snow on the tops, deeper aerial haze
- smoke: denser cores, brighter sun side
- camera: depth of field on the close shots, focus on the car
- render: 1080p settings, filters and bounces for a clean denoise
"""
import math
import os
import random

import bmesh
import bpy
import numpy as np
from mathutils import Vector, noise

from .car import NT, srgb


# ------------------------------------------------------------------ helpers

def rnode(tree, kind, **kw):
    nd = tree.nodes.new(kind)
    for k, v in kw.items():
        setattr(nd, k, v)
    return nd


def hdri_file(name="sunrise.exr"):
    return os.path.join(bpy.utils.system_resource("DATAFILES"), "studiolights", "world", name)


def hdri_sun_azimuth(img):
    """Azimuth (deg, our world convention: x = cos a, y = sin a) of the brightest spot of an
    equirectangular image, and its height above the horizon (deg)."""
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)[..., :3].sum(axis=2)
    j, i = np.unravel_index(np.argmax(px), px.shape)
    u, v = (i + 0.5) / w, (j + 0.5) / h
    # Blender's environment lookup: u = atan2(dir.y, -dir.x) / 2pi + 0.5, v = atan2(dir.z, hypot) / pi + 0.5
    phi = 2 * math.pi * (u - 0.5)
    az = math.degrees(math.pi - phi) % 360.0
    el = math.degrees(math.pi * (v - 0.5))
    return az, el, float(px.max()), float(np.median(px))


# ------------------------------------------------------------------ world

def world(p, hdri_strength=0.55, clouds=True):
    sc = bpy.context.scene
    old = sc.world
    sky_old = next(n for n in old.node_tree.nodes if n.bl_idname == "ShaderNodeTexSky")
    w = bpy.data.worlds.new("OBE_Photo_World")
    sc.world = w
    t = NT(w)
    out = t.new("ShaderNodeOutputWorld")
    sky = t.new("ShaderNodeTexSky")
    for k in ("sky_type", "sun_elevation", "sun_rotation", "altitude", "air_density", "aerosol_density",
              "ozone_density", "sun_disc", "sun_size", "sun_intensity"):
        if hasattr(sky_old, k):
            try:
                setattr(sky, k, getattr(sky_old, k))
            except (AttributeError, TypeError):
                pass
    sky_k = p.get("sky_strength", 0.55)
    tc = t.new("ShaderNodeTexCoord")
    d = tc.outputs["Generated"]          # view direction in a world shader
    sep = t.new("ShaderNodeSeparateXYZ")
    t.link(d, sep.inputs[0])
    z = sep.outputs["Z"]
    cam_col = sky.outputs[0]
    if clouds:
        # a cloud deck: project the view ray onto a plane overhead, so clouds get smaller and
        # flatter toward the horizon the way real ones do
        zz = t.math("ADD", t.math("MAXIMUM", z, 0.0), 0.06)
        div = t.new("ShaderNodeVectorMath", operation="DIVIDE")
        t.link(d, div.inputs[0])
        cz = t.new("ShaderNodeCombineXYZ")
        t.link(zz, cz.inputs["X"])
        t.link(zz, cz.inputs["Y"])
        cz.inputs["Z"].default_value = 1.0
        t.link(cz.outputs[0], div.inputs[1])
        mp = t.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (0.9, 2.6, 1.0)        # long streaks of altocumulus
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
        # lit undersides: warm toward the sun, grey-violet away from it
        sdir = Vector(sun_vec(p))
        dot = t.new("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        t.link(d, dot.inputs[0])
        dot.inputs[1].default_value = tuple(sdir)
        toward = t.step(dot.outputs["Value"], -0.2, 0.95)
        lit = t.mixc(toward, (0.32, 0.27, 0.30, 1.0), (1.6, 0.85, 0.48, 1.0))
        shade = t.step(fine.outputs["Fac"], 0.35, 0.75)
        cloud = t.mixc(shade, t.mixc(0.5, lit, (0.10, 0.09, 0.11, 1.0)), lit)
        # clouds carry the sky's own brightness, so they never glow brighter than the sky around them
        cloud_col = t.new("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        cloud_col.inputs[0].default_value = 1.0
        t.link(sky.outputs[0], cloud_col.inputs[6])
        t.link(cloud, cloud_col.inputs[7])
        cam_col = t.mixc(cover, sky.outputs[0], cloud_col.outputs[2])
    bg_cam = t.new("ShaderNodeBackground")
    t.link(cam_col, bg_cam.inputs["Color"])
    bg_cam.inputs["Strength"].default_value = sky_k

    # the captured sky for light and reflections
    img = bpy.data.images.load(hdri_file(), check_existing=True)
    az_h, el_h, peak, med = hdri_sun_azimuth(img)
    env = t.new("ShaderNodeTexEnvironment")
    env.image = img
    mp2 = t.new("ShaderNodeMapping")
    mp2.inputs["Rotation"].default_value = (0, 0, math.radians(az_h - p.get("sun_azimuth", 330)))
    t.link(d, mp2.inputs["Vector"])
    t.link(mp2.outputs[0], env.inputs["Vector"])
    # the sun lamp already gives the sun: cut the captured sun down so it is not lit twice
    clamp = t.new("ShaderNodeMix", data_type="RGBA", blend_type="DARKEN")
    clamp.inputs[0].default_value = 1.0
    t.link(env.outputs[0], clamp.inputs[6])
    clamp.inputs[7].default_value = (med * 6.0, med * 6.0, med * 6.0, 1.0)
    bg_env = t.new("ShaderNodeBackground")
    t.link(clamp.outputs[2], bg_env.inputs["Color"])
    bg_env.inputs["Strength"].default_value = hdri_strength
    # what the scene sees: mostly the captured sky, a little of our sky so the colour of the
    # visible sky and the light agree
    lp = t.new("ShaderNodeLightPath")
    sky_light = t.new("ShaderNodeBackground")
    t.link(sky.outputs[0], sky_light.inputs["Color"])
    sky_light.inputs["Strength"].default_value = sky_k
    scene_light = t.mix_shader(t.val(0.35), bg_env.outputs[0], sky_light.outputs[0])
    # reflections: a real place in the paint, a bit brighter than the light it gives
    bg_refl = t.new("ShaderNodeBackground")
    t.link(clamp.outputs[2], bg_refl.inputs["Color"])
    bg_refl.inputs["Strength"].default_value = hdri_strength * 1.8
    scene_light = t.mix_shader(lp.outputs["Is Glossy Ray"], scene_light, t.mix_shader(t.val(0.2), bg_refl.outputs[0], sky_light.outputs[0]))
    t.link(t.mix_shader(lp.outputs["Is Camera Ray"], scene_light, bg_cam.outputs[0]), out.inputs["Surface"])
    w["obe_hdri"] = os.path.basename(hdri_file())
    w["obe_hdri_sun_az"] = az_h
    w["obe_hdri_sun_el"] = el_h
    return w


def sun_vec(p):
    a, e = math.radians(p["sun_azimuth"]), math.radians(p["sun_elevation"])
    return (math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))


# ------------------------------------------------------------------ car

def _find(mat, idname):
    return next(n for n in mat.node_tree.nodes if n.bl_idname == idname)


def car_materials():
    body = bpy.data.materials["OBE_Car_Body"]
    tr = body.node_tree
    b = _find(body, "ShaderNodeBsdfPrincipled")
    tc = rnode(tr, "ShaderNodeTexCoord")
    # orange peel: a faint, wide ripple in the clear coat only
    peel = rnode(tr, "ShaderNodeTexNoise")
    peel.inputs["Scale"].default_value = 140.0
    peel.inputs["Detail"].default_value = 2.0
    tr.links.new(tc.outputs["Object"], peel.inputs["Vector"])
    pb = rnode(tr, "ShaderNodeBump")
    pb.inputs["Strength"].default_value = 0.035
    pb.inputs["Distance"].default_value = 0.0005
    tr.links.new(peel.outputs["Fac"], pb.inputs["Height"])
    tr.links.new(pb.outputs["Normal"], b.inputs["Coat Normal"])
    b.inputs["Coat Roughness"].default_value = 0.035
    # road dust: up from the sills, thicker behind the wheels, broken by noise
    sep = rnode(tr, "ShaderNodeSeparateXYZ")
    tr.links.new(tc.outputs["Object"], sep.inputs[0])
    low = rnode(tr, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    tr.links.new(sep.outputs["Z"], low.inputs["Value"])
    low.inputs["From Min"].default_value = 0.42
    low.inputs["From Max"].default_value = 0.12
    dn = rnode(tr, "ShaderNodeTexNoise")
    dn.inputs["Scale"].default_value = 9.0
    dn.inputs["Detail"].default_value = 8.0
    tr.links.new(tc.outputs["Object"], dn.inputs["Vector"])
    dm = rnode(tr, "ShaderNodeMath", operation="MULTIPLY")
    tr.links.new(low.outputs["Result"], dm.inputs[0])
    tr.links.new(dn.outputs["Fac"], dm.inputs[1])
    dust = rnode(tr, "ShaderNodeMath", operation="MULTIPLY", use_clamp=True)
    tr.links.new(dm.outputs[0], dust.inputs[0])
    dust.inputs[1].default_value = 0.75
    for sock, kind, val in (("Base Color", "RGBA", (0.16, 0.13, 0.10, 1.0)), ("Roughness", "FLOAT", 0.75),
                            ("Coat Weight", "FLOAT", 0.15)):
        inp = b.inputs[sock]
        src = inp.links[0].from_socket if inp.is_linked else None
        mx = rnode(tr, "ShaderNodeMix", data_type=kind)
        tr.links.new(dust.outputs[0], mx.inputs[0])
        ia, ib, o = (6, 7, 2) if kind == "RGBA" else (2, 3, 0)
        if src is not None:
            tr.links.new(src, mx.inputs[ia])
        else:
            mx.inputs[ia].default_value = inp.default_value
        mx.inputs[ib].default_value = val
        tr.links.new(mx.outputs[o], inp)
    for nm in ("OBE_Car_Paint",):
        m = bpy.data.materials.get(nm)
        if m:
            pb2 = _find(m, "ShaderNodeBsdfPrincipled")
            pb2.inputs["Coat Roughness"].default_value = 0.035
    # tyres: rubber is satin, a touch of road dust on the shoulders
    ty = bpy.data.materials.get("OBE_Car_Tyre")
    if ty:
        bt = _find(ty, "ShaderNodeBsdfPrincipled")
        bt.inputs["Specular IOR Level"].default_value = 0.35
    rim = bpy.data.materials.get("OBE_Car_Rim")
    if rim:
        br = _find(rim, "ShaderNodeBsdfPrincipled")
        br.inputs["Roughness"].default_value = 0.18
        br.inputs["Base Color"].default_value = srgb("#b4b8be")
    disc = bpy.data.materials.get("OBE_Car_Disc")
    if disc:
        _find(disc, "ShaderNodeBsdfPrincipled").inputs["Roughness"].default_value = 0.45


# ------------------------------------------------------------------ road

def haze(t, base_col, p, dist=None, amount=None, colour=None):
    cam = t.new("ShaderNodeCameraData")
    d = t.math("MULTIPLY", cam.outputs["View Distance"], -1.0 / (dist or p["haze_dist"]))
    f = t.math("SUBTRACT", 1.0, t.math("EXPONENT", d))
    f = t.math("MULTIPLY", f, amount if amount is not None else p.get("haze_max", 0.85))
    return t.mixc(f, base_col, colour or srgb(p["haze_colour"])), f


def road_material(p):
    mat = bpy.data.materials.new("OBE_Photo_Road")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    uvn = t.new("ShaderNodeUVMap")
    uvn.uv_map = "road"
    sep = t.new("ShaderNodeSeparateXYZ")
    t.link(uvn.outputs["UV"], sep.inputs[0])
    u, v = sep.outputs["X"], sep.outputs["Y"]
    tc = t.new("ShaderNodeTexCoord")
    co = tc.outputs["Object"]
    half = p["width"] / 2
    au = t.math("ABSOLUTE", u)

    def noise(scale, detail=6.0, rough=0.55, dist=0.0, vec=None):
        n = t.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        n.inputs["Distortion"].default_value = dist
        t.link(vec or co, n.inputs["Vector"])
        return n

    # aggregate: stones of two sizes in a dark binder
    agg = t.new("ShaderNodeTexVoronoi")
    agg.inputs["Scale"].default_value = 260.0
    agg.inputs["Randomness"].default_value = 1.0
    t.link(co, agg.inputs["Vector"])
    agg2 = t.new("ShaderNodeTexVoronoi")
    agg2.inputs["Scale"].default_value = 90.0
    t.link(co, agg2.inputs["Vector"])
    stone = t.math("MULTIPLY", t.step(agg.outputs["Distance"], 0.42, 0.05), t.step(agg.outputs["Color"], 0.0, 1.0))
    stone2 = t.step(agg2.outputs["Distance"], 0.30, 0.08)
    speck = noise(900.0, 2.0)
    blot = noise(0.12, 6.0, 0.6)
    patch = noise(0.05, 3.0)
    asphalt = t.mixc(t.math("MULTIPLY", stone, 0.8), srgb("#2c2c2d"), srgb("#5a5956"))
    asphalt = t.mixc(t.math("MULTIPLY", stone2, 0.35), asphalt, srgb("#46443f"))
    asphalt = t.mixc(t.math("MULTIPLY", t.step(speck.outputs["Fac"], 0.55, 0.75), 0.3), asphalt, srgb("#6c6b67"))
    asphalt = t.mixc(t.math("MULTIPLY", blot.outputs["Fac"], 0.55), asphalt, srgb("#232324"))
    # resurfaced patches: darker, smoother, square-ish edges along the lane
    pv = t.new("ShaderNodeTexVoronoi")
    pv.feature = "F1"
    pv.distance = "CHEBYCHEV"
    pv.inputs["Scale"].default_value = 0.11
    t.link(co, pv.inputs["Vector"])
    patched = t.math("MULTIPLY", t.step(pv.outputs["Color"], 0.80, 0.81), t.step(au, half - 0.2, half - 0.5))
    asphalt = t.mixc(t.math("MULTIPLY", patched, 0.8), asphalt, srgb("#1d1d1e"))
    # cracks: warped cell edges, only in tired stretches
    warp = t.new("ShaderNodeVectorMath", operation="MULTIPLY_ADD")
    wn = noise(0.6, 4.0)
    t.link(wn.outputs["Color"], warp.inputs[0])
    warp.inputs[1].default_value = (1.4, 1.4, 1.4)
    t.link(co, warp.inputs[2])
    cr = t.new("ShaderNodeTexVoronoi")
    cr.feature = "DISTANCE_TO_EDGE"
    cr.inputs["Scale"].default_value = 0.55
    t.link(warp.outputs[0], cr.inputs["Vector"])
    tired = t.step(patch.outputs["Fac"], 0.48, 0.62)
    crack = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.step(cr.outputs["Distance"], 0.0, 0.006)), tired)
    # sealed cracks (tar lines): wider, glossy black, on a different net
    tar_v = t.new("ShaderNodeTexVoronoi")
    tar_v.feature = "DISTANCE_TO_EDGE"
    tar_v.inputs["Scale"].default_value = 0.22
    t.link(warp.outputs[0], tar_v.inputs["Vector"])
    tar = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.step(tar_v.outputs["Distance"], 0.008, 0.022)),
                 t.step(patch.outputs["Fac"], 0.40, 0.30))
    asphalt = t.mixc(t.math("MULTIPLY", tar, 0.95), asphalt, srgb("#0d0d0e"))
    asphalt = t.mixc(t.math("MULTIPLY", crack, 0.9), asphalt, srgb("#101010"))
    # wheel tracks polished and a faint oil line in the middle of each lane
    track = None
    for c0 in (-half * 0.5 - 0.78, -half * 0.5 + 0.78, half * 0.5 - 0.78, half * 0.5 + 0.78):
        d = t.math("ABSOLUTE", t.math("SUBTRACT", u, c0))
        tr = t.math("SUBTRACT", 1.0, t.step(d, 0.12, 0.42))
        track = tr if track is None else t.math("MAXIMUM", track, tr)
    oil = None
    for c0 in (-half * 0.5, half * 0.5):
        d = t.math("ABSOLUTE", t.math("SUBTRACT", u, c0))
        o = t.math("SUBTRACT", 1.0, t.step(d, 0.10, 0.45))
        oil = o if oil is None else t.math("MAXIMUM", oil, o)
    oiln = noise(0.4, 5.0)
    oil = t.math("MULTIPLY", oil, t.step(oiln.outputs["Fac"], 0.42, 0.7))
    asphalt = t.mixc(t.math("MULTIPLY", track, 0.25), asphalt, srgb("#252526"))
    asphalt = t.mixc(t.math("MULTIPLY", oil, 0.35), asphalt, srgb("#151413"))
    # dust and grit toward the edges
    edge_dust = t.math("MULTIPLY", t.step(au, half - 0.9, half - 0.05), t.step(noise(1.5, 6.0).outputs["Fac"], 0.35, 0.65))
    asphalt = t.mixc(t.math("MULTIPLY", edge_dust, 0.55), asphalt, srgb("#6f6656"))
    # paint lines: white edges 12 cm, centre dashes 3 m on 6 m off, worn and crazed
    edge = t.math("SUBTRACT", 1.0, t.step(t.math("ABSOLUTE", t.math("SUBTRACT", au, half - 0.25)), 0.055, 0.065))
    dash_on = t.step(t.math("MODULO", v, 9.0), 6.0, 6.05)
    centre = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.step(au, 0.055, 0.065)), dash_on)
    wear = t.step(noise(25.0, 6.0).outputs["Fac"], 0.32, 0.68)
    chips = t.step(agg2.outputs["Distance"], 0.05, 0.12)
    paint = t.math("MULTIPLY", t.math("MAXIMUM", edge, centre),
                   t.math("MULTIPLY", t.math("ADD", 0.45, t.math("MULTIPLY", wear, 0.55)), chips))
    col = t.mixc(paint, asphalt, srgb("#dcd9cf"))
    shoulder = t.step(au, half + 0.02, half + 0.10)
    gravel = t.mixc(t.step(agg2.outputs["Distance"], 0.4, 0.1), srgb("#5d554a"), srgb("#958a78"))
    gravel = t.mixc(t.math("MULTIPLY", blot.outputs["Fac"], 0.6), gravel, srgb("#4a4237"))
    col = t.mixc(shoulder, col, gravel)
    col, hz = haze(t, col, p)
    rough = t.mixf(track, 0.86, 0.66)
    rough = t.mixf(t.math("MULTIPLY", stone, 0.5), rough, 0.6)
    rough = t.mixf(tar, rough, 0.28)
    rough = t.mixf(oil, rough, 0.5)
    rough = t.mixf(paint, rough, 0.55)
    rough = t.mixf(shoulder, rough, 0.95)
    height = t.math("ADD", t.math("MULTIPLY", stone, 0.6), t.math("MULTIPLY", stone2, 0.4))
    height = t.math("SUBTRACT", height, t.math("MULTIPLY", crack, 1.2))
    height = t.math("ADD", height, t.math("MULTIPLY", paint, 0.4))
    height = t.math("ADD", height, t.math("MULTIPLY", t.math("MULTIPLY", shoulder, stone2), 2.0))
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.006
    t.link(height, bump.inputs["Height"])
    b = t.bsdf(Base_Color=col, Roughness=rough)
    t.link(bump.outputs["Normal"], b.inputs["Normal"])
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


# ------------------------------------------------------------------ ground

def ground_palette(t, p, co):
    """Grass and rock colours shared by the ground shader and the grass blades."""
    def noise(scale, detail=6.0, rough=0.55):
        n = t.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        t.link(co, n.inputs["Vector"])
        return n
    n_big, n_mid, n_small = noise(0.035, 4.0), noise(0.22, 6.0), noise(2.2, 8.0, 0.65)
    grass = t.mixc(n_big.outputs["Fac"], srgb("#4c5a24"), srgb("#6f7232"))
    grass = t.mixc(t.step(n_mid.outputs["Fac"], 0.5, 0.72), grass, srgb("#8f7c45"))     # dry patches
    grass = t.mixc(t.math("MULTIPLY", t.step(n_small.outputs["Fac"], 0.35, 0.7), 0.5), grass, srgb("#3a4a1c"))
    return grass, n_big, n_mid, n_small


def terrain_material(p, name="OBE_Photo_Ground", ridge=False):
    mat = bpy.data.materials.new(name)
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    geo = t.new("ShaderNodeNewGeometry")
    tc = t.new("ShaderNodeTexCoord")
    co = tc.outputs["Object"]
    sep = t.new("ShaderNodeSeparateXYZ")
    t.link(geo.outputs["Normal"], sep.inputs[0])
    slope = t.math("SUBTRACT", 1.0, sep.outputs["Z"])
    grass, n_big, n_mid, n_small = ground_palette(t, p, co)

    def noise(scale, detail=6.0, rough=0.55, dist=0.0):
        n = t.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        n.inputs["Distortion"].default_value = dist
        t.link(co, n.inputs["Vector"])
        return n
    n_rock = noise(0.08, 6.0)
    rockiness = t.step(t.math("ADD", slope, t.math("MULTIPLY", t.math("SUBTRACT", n_rock.outputs["Fac"], 0.5), 0.4)), 0.20, 0.30)
    # bare earth between grass and rock, and in the trampled strip beside the road
    dirt = t.step(t.math("ADD", slope, t.math("MULTIPLY", n_mid.outputs["Fac"], 0.25)), 0.22, 0.30)
    soil = t.mixc(n_small.outputs["Fac"], srgb("#5b4a35"), srgb("#7a6548"))
    # bare banks: rain rills running down the slope and loose stones
    rm = t.new("ShaderNodeMapping")
    rm.inputs["Scale"].default_value = (1.0, 1.0, 0.22)
    t.link(co, rm.inputs["Vector"])
    rill_n = noise(1.6, 5.0, 0.6)
    t.link(rm.outputs[0], rill_n.inputs["Vector"])
    rill = t.step(t.math("ABSOLUTE", t.math("SUBTRACT", rill_n.outputs["Fac"], 0.5)), 0.05, 0.0)
    soil = t.mixc(t.math("MULTIPLY", rill, 0.45), soil, srgb("#45382a"))
    stones = t.new("ShaderNodeTexVoronoi")
    stones.inputs["Scale"].default_value = 7.0
    t.link(co, stones.inputs["Vector"])
    stone = t.math("MULTIPLY", t.step(stones.outputs["Distance"], 0.16, 0.10), t.step(n_mid.outputs["Fac"], 0.4, 0.6))
    soil = t.mixc(t.math("MULTIPLY", stone, 0.8), soil, t.mixc(stones.outputs["Color"], srgb("#6b655e"), srgb("#8f877c")))
    ground = t.mixc(t.math("MULTIPLY", dirt, 0.7), grass, soil)
    # rock: dark granite with strata, cracks and lichen
    strata = t.new("ShaderNodeTexWave")
    strata.wave_type = "BANDS"
    strata.bands_direction = "Z"
    strata.inputs["Scale"].default_value = 0.16
    strata.inputs["Distortion"].default_value = 10.0
    strata.inputs["Detail"].default_value = 8.0
    strata.inputs["Detail Roughness"].default_value = 0.75
    t.link(co, strata.inputs["Vector"])
    # fissures: the zero line of a stretched noise gives long, wandering joints that run
    # mostly down the face, the way rock splits; only some of them open
    jm = t.new("ShaderNodeMapping")
    jm.inputs["Scale"].default_value = (1.0, 1.0, 0.3)
    t.link(co, jm.inputs["Vector"])
    jn = t.new("ShaderNodeTexNoise")
    jn.inputs["Scale"].default_value = 0.9
    jn.inputs["Detail"].default_value = 3.0
    jn.inputs["Distortion"].default_value = 0.6
    t.link(jm.outputs[0], jn.inputs["Vector"])
    line = t.math("ABSOLUTE", t.math("SUBTRACT", jn.outputs["Fac"], 0.5))
    open_ = t.step(n_rock.outputs["Fac"], 0.42, 0.58)
    cracks = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.step(line, 0.0, 0.012)), open_)
    grain = noise(6.0, 10.0, 0.7)
    rock = t.mixc(t.math("MULTIPLY", strata.outputs["Fac"], 0.85), srgb("#57514a"), srgb("#38332e"))
    rock = t.mixc(t.math("MULTIPLY", grain.outputs["Fac"], 0.4), rock, srgb("#6c655c"))
    rock = t.mixc(t.math("MULTIPLY", cracks, 0.55), rock, srgb("#2a2622"))
    lich = t.new("ShaderNodeTexVoronoi")
    lich.inputs["Scale"].default_value = 3.0
    t.link(co, lich.inputs["Vector"])
    lichen = t.math("MULTIPLY", t.step(lich.outputs["Distance"], 0.22, 0.12), t.step(n_mid.outputs["Fac"], 0.45, 0.6))
    rock = t.mixc(t.math("MULTIPLY", lichen, 0.6), rock, srgb("#8f8a5a"))
    snow = None
    if ridge:
        # snow on the high, flatter faces of the far range
        wz = t.new("ShaderNodeSeparateXYZ")
        t.link(geo.outputs["Position"], wz.inputs[0])
        hi = t.step(t.math("ADD", wz.outputs["Z"], t.math("MULTIPLY", n_big.outputs["Fac"], 260.0)), 560.0, 700.0)
        snow = t.math("MULTIPLY", hi, t.step(slope, 0.55, 0.30))
    col = t.mixc(rockiness, ground, rock)
    if snow is not None:
        col = t.mixc(snow, col, srgb("#e9e6e2"))
    if ridge:
        col, hz = haze(t, col, p, dist=p["haze_dist"] * 2.2, amount=0.78, colour=srgb("#a9a6ad"))
    else:
        col, hz = haze(t, col, p)
    # bumps: grass fuzz on the grass, strata and cracks on the rock
    fuzz = noise(45.0, 4.0)
    h_grass = t.math("ADD", t.math("MULTIPLY", fuzz.outputs["Fac"], 0.6), t.math("MULTIPLY", n_small.outputs["Fac"], 1.2))
    h_rock = t.math("SUBTRACT", t.math("ADD", t.math("MULTIPLY", strata.outputs["Fac"], 1.6), grain.outputs["Fac"]), t.math("MULTIPLY", cracks, 0.8))
    h_dirt = t.math("ADD", t.math("MULTIPLY", stone, 1.2), t.math("MULTIPLY", rill, -0.8))
    height = t.mixf(rockiness, t.mixf(t.math("MULTIPLY", dirt, 0.7), h_grass, h_dirt), h_rock)
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.03
    t.link(height, bump.inputs["Height"])
    rough = t.mixf(rockiness, 0.95, 0.78)
    b = t.bsdf(Base_Color=col, Roughness=rough, Specular_IOR_Level=0.3)
    # grass sheen: soft forward glow at grazing light
    b.inputs["Sheen Weight"].default_value = 0.0 if ridge else 0.35
    b.inputs["Sheen Tint"].default_value = srgb("#c8c28a")
    t.link(bump.outputs["Normal"], b.inputs["Normal"])
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def blade_tuft(seed, n=14):
    """One tuft of grass: tapered, bent blades from a small patch."""
    rnd = random.Random(seed)
    bm = bmesh.new()
    for k in range(n):
        a = rnd.uniform(0, 2 * math.pi)
        r0 = rnd.uniform(0.0, 0.07)
        x0, y0 = r0 * math.cos(a), r0 * math.sin(a)
        hgt = rnd.uniform(0.10, 0.34)
        lean = rnd.uniform(0.15, 0.6)
        da = a + rnd.uniform(-0.6, 0.6)
        w0 = rnd.uniform(0.004, 0.008)
        face = rnd.uniform(0, math.pi)
        segs = 3
        prev = None
        for s in range(segs + 1):
            f = s / segs
            off = lean * hgt * f * f
            cx, cy, cz = x0 + off * math.cos(da), y0 + off * math.sin(da), hgt * f * (1 - 0.25 * lean * f)
            w = w0 * (1 - f) + 0.0004
            px, py = -math.sin(face) * w, math.cos(face) * w
            row = (bm.verts.new((cx - px, cy - py, cz)), bm.verts.new((cx + px, cy + py, cz)))
            if prev:
                bm.faces.new((prev[0], prev[1], row[1], row[0]))
            prev = row
    me = bpy.data.meshes.new(f"Photo_Tuft_{seed}")
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    ob = bpy.data.objects.new(f"Photo_Tuft_{seed}", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.hide_render = True
    ob.hide_viewport = True
    return ob


def blade_material(p):
    mat = bpy.data.materials.new("OBE_Photo_Blade")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    geo = t.new("ShaderNodeNewGeometry")
    # the ground's colours, read in world space so a tuft matches the ground under it
    grass, *_ = ground_palette(t, p, geo.outputs["Position"])
    oi = t.new("ShaderNodeObjectInfo")
    col = t.mixc(t.math("MULTIPLY", oi.outputs["Random"], 0.45), grass, srgb("#a39159"))
    tc = t.new("ShaderNodeTexCoord")
    sz = t.new("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Object"], sz.inputs[0])
    tipdry = t.step(sz.outputs["Z"], 0.12, 0.32)
    col = t.mixc(t.math("MULTIPLY", tipdry, 0.45), col, srgb("#b59f63"))
    base_dark = t.step(sz.outputs["Z"], 0.05, 0.0)
    col = t.mixc(t.math("MULTIPLY", base_dark, 0.6), col, srgb("#26301a"))
    col, hz = haze(t, col, p)
    b = t.bsdf(Base_Color=col, Roughness=0.6, Specular_IOR_Level=0.4)
    tr = t.new("ShaderNodeBsdfTranslucent")
    t.link(col, tr.inputs["Color"])
    t.link(t.mix_shader(t.val(0.3), b.outputs[0], tr.outputs[0]), out.inputs["Surface"])
    return mat


def grass(road, p, terrain, density_near=26.0, density_mid=5.0, near=10.0, far=34.0, seed=21):
    """Real blades near the road: a density per terrain vertex (by distance to the road and slope),
    tufts instanced by geometry nodes."""
    me = terrain.data
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(n, 3)
    nrm = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("normal", nrm)
    nz = nrm.reshape(n, 3)[:, 2]
    M = terrain.matrix_world
    half = p["width"] / 2 + p["shoulder"]
    dens = np.zeros(n, dtype=np.float32)
    for i in range(n):
        x, y, _ = M @ Vector(co[i])
        _, d, _ = road.nearest(x, y)
        if d < half + 0.35:
            continue
        if d < near:
            dd = density_near
        elif d < far:
            k = (d - near) / (far - near)
            dd = density_near * (1 - k) + density_mid * k
        elif d < far + 12:
            dd = density_mid * (1 - (d - far) / 12)
        else:
            dd = 0.0
        flat = np.clip((nz[i] - 0.80) / 0.08, 0, 1)
        dens[i] = dd * flat
    a = me.attributes.get("obe_grass") or me.attributes.new("obe_grass", "FLOAT", "POINT")
    a.data.foreach_set("value", dens)
    protos = [blade_tuft(seed + k) for k in range(4)]
    bm_mat = blade_material(p)
    coll = bpy.data.collections.new("Photo_Tufts")
    for pr in protos:
        pr.data.materials.append(bm_mat)
        coll.objects.link(pr)
    ob = bpy.data.objects.new("Photo_Grass", terrain.data)
    bpy.context.scene.collection.objects.link(ob)
    ob.matrix_world = terrain.matrix_world
    ng = bpy.data.node_groups.new("Photo_Grass_GN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    dist.distribute_method = "RANDOM"
    att = N.new("GeometryNodeInputNamedAttribute")
    att.data_type = "FLOAT"
    att.inputs["Name"].default_value = "obe_grass"
    L.new(gi.outputs[0], dist.inputs["Mesh"])
    L.new(att.outputs["Attribute"], dist.inputs["Density"])
    dist.inputs["Seed"].default_value = seed
    inst = N.new("GeometryNodeInstanceOnPoints")
    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    inst.inputs["Pick Instance"].default_value = True

    def rnd(kind, lo, hi, s):
        r = N.new("FunctionNodeRandomValue")
        r.data_type = kind
        ins = [i for i in r.inputs if i.enabled]
        ins[0].default_value = lo
        ins[1].default_value = hi
        sd = [i for i in r.inputs if i.name == "Seed"]
        if sd:
            sd[0].default_value = s
        return [o for o in r.outputs if o.enabled][0]
    pick = rnd("INT", 0, len(protos) - 1, 3)
    rz = rnd("FLOAT", 0.0, 2 * math.pi, 4)
    sc = rnd("FLOAT", 0.7, 1.45, 5)
    cxyz = N.new("ShaderNodeCombineXYZ")
    L.new(rz, cxyz.inputs["Z"])
    L.new(dist.outputs["Points"], inst.inputs["Points"])
    L.new(ci.outputs[0], inst.inputs["Instance"])
    L.new(pick, inst.inputs["Instance Index"])
    L.new(cxyz.outputs[0], inst.inputs["Rotation"])
    L.new(sc, inst.inputs["Scale"])
    L.new(inst.outputs[0], go.inputs[0])
    mod = ob.modifiers.new("grass", "NODES")
    mod.node_group = ng
    return ob, float(dens.max())


# ------------------------------------------------------------------ far mountains, trees, rocks

def ridge_material(p):
    """The far range as it reads in a photo: gullies running down the faces, rock on the steep,
    dark forest on the low gentle slopes, snow on the high ones, all sunk in blue air."""
    mat = bpy.data.materials.new("OBE_Photo_Ridges")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    geo = t.new("ShaderNodeNewGeometry")
    tc = t.new("ShaderNodeTexCoord")
    co = tc.outputs["Object"]
    nz = t.new("ShaderNodeSeparateXYZ")
    t.link(geo.outputs["Normal"], nz.inputs[0])
    slope = t.math("SUBTRACT", 1.0, nz.outputs["Z"])
    pz = t.new("ShaderNodeSeparateXYZ")
    t.link(geo.outputs["Position"], pz.inputs[0])
    z = pz.outputs["Z"]

    def noise(scale, vec, detail=6.0, rough=0.55, dist=0.0):
        n = t.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        n.inputs["Distortion"].default_value = dist
        t.link(vec, n.inputs["Vector"])
        return n.outputs["Fac"]
    # gullies: noise squeezed along Z gives streaks that run down the slope
    gm = t.new("ShaderNodeMapping")
    gm.inputs["Scale"].default_value = (1.0, 1.0, 0.28)
    t.link(co, gm.inputs["Vector"])
    g = noise(0.018, gm.outputs[0], 8.0, 0.6, 0.3)
    ridged = t.math("SUBTRACT", 1.0, t.math("MULTIPLY", t.math("ABSOLUTE", t.math("SUBTRACT", g, 0.5)), 2.0))
    fine = noise(0.11, gm.outputs[0], 6.0, 0.6)
    macro = noise(0.0016, co, 3.0)
    rock = t.mixc(t.math("MULTIPLY", fine, 1.0), srgb("#5a534c"), srgb("#8a8075"))
    rock = t.mixc(t.math("MULTIPLY", t.step(ridged, 0.6, 1.0), 0.7), rock, srgb("#2e2a27"))
    forest_amt = t.math("MULTIPLY", t.step(slope, 0.32, 0.18),
                        t.step(t.math("ADD", z, t.math("MULTIPLY", macro, 260.0)), 470.0, 330.0))
    forest = t.mixc(fine, srgb("#1d2619"), srgb("#2f3a24"))
    col = t.mixc(forest_amt, rock, forest)
    line = t.math("ADD", z, t.math("MULTIPLY", t.math("SUBTRACT", macro, 0.5), 380.0))
    snow_hi = t.step(t.math("ADD", line, t.math("MULTIPLY", ridged, -90.0)), 560.0, 640.0)
    snow = t.math("MULTIPLY", snow_hi, t.step(t.math("ADD", slope, t.math("MULTIPLY", fine, 0.25)), 0.70, 0.50))
    col = t.mixc(snow, col, srgb("#eceae6"))
    col, hz = haze(t, col, p, dist=p["haze_dist"] * 3.0, amount=0.72, colour=srgb("#a3abba"))
    h = t.math("ADD", t.math("MULTIPLY", ridged, 1.0), t.math("MULTIPLY", fine, 0.35))
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.9
    bump.inputs["Distance"].default_value = 14.0
    t.link(h, bump.inputs["Height"])
    b = t.bsdf(Base_Color=col, Roughness=t.mixf(snow, 0.9, 0.55), Specular_IOR_Level=0.3)
    t.link(bump.outputs["Normal"], b.inputs["Normal"])
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def far_ridges(p):
    ob = bpy.data.objects.get("Set_FarRidges")
    if not ob:
        return
    ob.data.materials.clear()
    ob.data.materials.append(ridge_material(p))
    # round off the faceted base before any detail goes on, else the facets show through
    sub = ob.modifiers.new("smooth", "SUBSURF")
    sub.subdivision_type = "CATMULL_CLARK"
    sub.levels = sub.render_levels = 2
    tex = bpy.data.textures.new("Photo_RidgeNoise", "CLOUDS")
    tex.noise_scale = 180.0
    tex.noise_depth = 6
    tex.noise_basis = "VORONOI_F2_F1"
    disp = ob.modifiers.new("ridges", "DISPLACE")
    disp.texture = tex
    disp.texture_coords = "GLOBAL"
    disp.direction = "Z"
    disp.strength = 90.0
    disp.mid_level = 0.3


def needle_material(p):
    """Spruce foliage: dark inside the clumps, needle tufts on the outside, light through the tips."""
    mat = bpy.data.materials.new("OBE_Photo_Needles")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    tc = t.new("ShaderNodeTexCoord")
    co = tc.outputs["Object"]
    oi = t.new("ShaderNodeObjectInfo")
    n = t.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 2.2
    n.inputs["Detail"].default_value = 6.0
    t.link(co, n.inputs["Vector"])
    tuft = t.new("ShaderNodeTexVoronoi")
    tuft.inputs["Scale"].default_value = 14.0
    tuft.inputs["Randomness"].default_value = 1.0
    t.link(co, tuft.inputs["Vector"])
    needles = t.new("ShaderNodeTexNoise")
    needles.inputs["Scale"].default_value = 90.0
    needles.inputs["Detail"].default_value = 2.0
    t.link(co, needles.inputs["Vector"])
    col = t.mixc(n.outputs["Fac"], srgb(p["needle_a"]), srgb(p["needle_b"]))
    col = t.mixc(t.math("MULTIPLY", oi.outputs["Random"], 0.5), col, srgb(p["needle_c"]))
    # the outer tips of each tuft are fresher and lighter than its base
    tip = t.step(tuft.outputs["Distance"], 0.45, 0.1)
    col = t.mixc(t.math("MULTIPLY", tip, 0.35), col, srgb("#4f6136"))
    ao = t.new("ShaderNodeAmbientOcclusion")
    ao.only_local = True
    ao.samples = 6
    ao.inputs["Distance"].default_value = 0.9
    dark = t.new("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    dark.inputs[0].default_value = 0.85
    t.link(col, dark.inputs[6])
    t.link(t.step(ao.outputs["AO"], 0.15, 0.9), dark.inputs[7])
    col = t.mixc(t.math("MULTIPLY", t.math("SUBTRACT", 1.0, gaps), 0.6), dark.outputs[2], srgb("#0c100a"))
    col, hz = haze(t, col, p)
    b = t.bsdf(Base_Color=col, Roughness=0.72, Specular_IOR_Level=0.35)
    tr = t.new("ShaderNodeBsdfTranslucent")
    t.link(col, tr.inputs["Color"])
    sub = t.new("ShaderNodeTexVoronoi")
    sub.feature = "DISTANCE_TO_EDGE"
    sub.inputs["Scale"].default_value = 3.2
    t.link(co, sub.inputs["Vector"])
    gaps = t.step(sub.outputs["Distance"], 0.0, 0.08)
    h = t.math("ADD", t.math("ADD", t.math("MULTIPLY", tuft.outputs["Distance"], -1.0), t.math("MULTIPLY", needles.outputs["Fac"], 0.6)),
               t.math("MULTIPLY", gaps, 1.4))
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.9
    bump.inputs["Distance"].default_value = 0.08
    t.link(h, bump.inputs["Height"])
    t.link(bump.outputs["Normal"], b.inputs["Normal"])
    t.link(t.mix_shader(t.val(0.22), b.outputs[0], tr.outputs[0]), out.inputs["Surface"])
    return mat


def spruce_mesh(me, seed):
    """Rebuild one spruce in place: close whorls of thick, drooping, ragged branch clumps, so
    from a few metres off it reads as a dense dark cone with a torn edge, the way real ones do,
    with only small gaps of sky near the top."""
    rnd = random.Random(seed * 31 + 7)
    zs = [v.co.z for v in me.vertices]
    height = max(zs) if zs else 13.0
    bm = bmesh.new()
    r = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.24, radius2=0.03, depth=height)
    for v in r["verts"]:
        v.co.z += height / 2
    bark_n = len(bm.faces)
    off = Vector((seed * 13.1, seed * 7.7, seed * 3.3))
    tiers = int(height / 0.42)
    for i in range(tiers):
        f = i / (tiers - 1)
        z = 1.4 + f * (height - 1.6)
        reach = (0.3 + 2.7 * (1 - f) ** 1.1) * rnd.uniform(0.8, 1.2)
        n = max(4, int(6 + 7 * (1 - f)))
        a0 = rnd.uniform(0, 2 * math.pi)
        for k in range(n):
            a = a0 + 2 * math.pi * k / n + rnd.uniform(-0.35, 0.35)
            L = reach * rnd.uniform(0.65, 1.1)
            droop = rnd.uniform(0.35, 0.75)
            ico = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
            ca, sa = math.cos(a), math.sin(a)
            for v in ico["verts"]:
                p = v.co.copy()
                p.x = (p.x * 0.5 + 0.55) * L
                p.y *= 0.34 + 0.3 * (1 - f)
                p.z *= 0.30 + 0.22 * (1 - f)
                p.z -= droop * (max(p.x, 0.0) / max(L, 0.1)) ** 1.6 * L * 0.5
                w = Vector((ca * p.x - sa * p.y, sa * p.x + ca * p.y, z + p.z))
                k1 = noise.noise(w * 2.2 + off) * 0.28 + noise.noise(w * 7.0 + off) * 0.12
                p *= 1.0 + k1
                v.co = Vector((ca * p.x - sa * p.y, sa * p.x + ca * p.y, z + p.z))
    me.clear_geometry()
    bm.to_mesh(me)
    bm.free()
    for i, poly in enumerate(me.polygons):
        poly.material_index = 0 if i < bark_n else 1
        poly.use_smooth = True


def lumpy_trees():
    for k, ob in enumerate(sorted((o for o in bpy.data.objects if o.name.startswith("Set_TreeProto_") and o.type == "MESH"),
                                  key=lambda o: o.name)):
        spruce_mesh(ob.data, k)


def trees_and_rocks(p):
    m = bpy.data.materials.get("OBE_Set_Needles")
    if m:
        nm = needle_material(p)
        for ob in bpy.data.objects:
            if ob.type == "MESH" and ob.name.startswith("Set_TreeProto_"):
                for i, slot in enumerate(ob.data.materials):
                    if slot == m:
                        ob.data.materials[i] = nm
        lumpy_trees()
    rock = terrain_material(p, "OBE_Photo_Boulder")
    # the boulder shader is the ground shader with every face counted as rock
    for nd in rock.node_tree.nodes:
        if nd.bl_idname == "ShaderNodeSeparateXYZ" and nd.inputs[0].is_linked and nd.inputs[0].links[0].from_node.bl_idname == "ShaderNodeNewGeometry" \
                and nd.inputs[0].links[0].from_socket.name == "Normal":
            for lk in list(nd.outputs["Z"].links):
                rock.node_tree.links.remove(lk)
            break
    for ob in bpy.data.objects:
        if ob.name.startswith("Set_Boulder_") and ob.type == "MESH":
            ob.data.materials.clear()
            ob.data.materials.append(rock)


def smoke():
    m = bpy.data.materials.get("OBE_FX_Smoke")
    if not m:
        return
    for nd in m.node_tree.nodes:
        if nd.bl_idname == "ShaderNodeVolumePrincipled":
            nd.inputs["Color"].default_value = (0.93, 0.92, 0.90, 1.0)
            nd.inputs["Anisotropy"].default_value = 0.55       # bright toward the sun, as real smoke
        if nd.bl_idname == "ShaderNodeMapRange":
            nd.inputs["From Min"].default_value = 0.40      # more of each puff's edge eaten away: wisps, not balls
            nd.inputs["From Max"].default_value = 0.70
        if nd.bl_idname == "ShaderNodeTexNoise":
            nd.inputs["Detail"].default_value = 5.0       # each octave costs Cycles time building its volume octree every frame
            nd.inputs["Roughness"].default_value = 0.66


# ------------------------------------------------------------------ camera and render

CLOSE = {"chase": 2.8, "turn_in": 2.8, "inside_track": 2.8, "exit_chase": 3.5, "drone_chase": 8.0, "high_wide": 11.0}


def cameras(cams):
    focus = bpy.data.objects.get("Car_Body") or bpy.data.objects.get("Car")
    for ob, f0, f1 in cams:
        d = ob.data
        name = next((k for k in CLOSE if k in ob.name), None)
        d.dof.use_dof = True
        d.dof.focus_object = focus
        d.dof.aperture_fstop = CLOSE.get(name, 5.6)
        d.dof.aperture_blades = 7
        d.sensor_width = 36.0


EV = {"drone_chase": 0.55, "chase": 0.3, "turn_in": 0.45, "inside_track": 1.25, "high_wide": 0.5, "exit_chase": 0.5}


WB = {"inside_track": 7400.0}


def exposure(cams):
    sc = bpy.context.scene
    vs = sc.view_settings
    wb = hasattr(vs, "white_balance_temperature")
    if wb:
        vs.use_white_balance = True
    for ob, f0, f1 in cams:
        name = next((k for k in EV if k in ob.name), None)
        vs.exposure = EV.get(name, 0.4)
        vs.keyframe_insert("exposure", frame=f0)
        if wb:
            vs.white_balance_temperature = WB.get(name, 6500.0)
            vs.keyframe_insert("white_balance_temperature", frame=f0)
    act = sc.animation_data.action if sc.animation_data else None
    if act:
        curves = list(getattr(act, "fcurves", []) or [])
        for ly in getattr(act, "layers", []):
            for st in ly.strips:
                for cb in getattr(st, "channelbags", []):
                    curves += list(cb.fcurves)
        for fc in curves:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def render(size=1920, samples=64, threshold=0.03, device="CPU"):
    sc = bpy.context.scene
    c = sc.cycles
    sc.render.engine = "CYCLES"
    c.device = device
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = threshold
    c.adaptive_min_samples = 0
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(c, "denoising_prefilter"):
        c.denoising_prefilter = "ACCURATE"
    c.max_bounces = 8
    c.diffuse_bounces = 3
    c.glossy_bounces = 4
    c.transmission_bounces = 6
    c.volume_bounces = 1
    c.transparent_max_bounces = 8
    c.sample_clamp_indirect = 8.0
    c.blur_glossy = 0.8
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.volume_step_rate = 1.5
    c.use_light_tree = True
    sc.render.resolution_x = size
    sc.render.resolution_y = int(round(size * 9 / 16 / 2) * 2)
    sc.render.resolution_percentage = 100
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    sc.render.use_persistent_data = True
    sc.render.film_transparent = False
    sc.render.filter_size = 1.2
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "16"


def apply(plan, road, cams, grass_on=True):
    p = plan["road"]
    report = {}
    w = world(p)
    report["hdri_sun_az"] = w["obe_hdri_sun_az"]
    car_materials()
    rd = bpy.data.objects["Set_Road"]
    rd.data.materials.clear()
    rd.data.materials.append(road_material(p))
    g = terrain_material(p)
    for nm in ("Set_TerrainNear", "Set_TerrainFar"):
        ob = bpy.data.objects[nm]
        ob.data.materials.clear()
        ob.data.materials.append(g)
    far_ridges(p)
    trees_and_rocks(p)
    smoke()
    if grass_on:
        gob, dmax = grass(road, p, bpy.data.objects["Set_TerrainNear"])
        report["grass_density_max"] = dmax
    cameras(cams)
    exposure(cams)
    return report
