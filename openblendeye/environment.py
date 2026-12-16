"""Environment builder: rock peaks, a cloud sea and a sky that turns from dusk to storm, from a plan
file (build log step 45).

The dragons were built from sheets; a set is built from the shots that will see it. The plan file
(plans/env_dragon_peak.json) holds the rocks as rough blocks, the cloud levels, the two moods and the
storyboard shots. The builder follows a studio set artist's order:

1. block: each rock is a pile of tapered prisms and boxes (the big shapes the cameras read),
2. one skin: Blender's voxel remesh fuses the blocks into one rock,
3. carve: per vertex, along the normal, chunky Voronoi facets with cracks between them, horizontal
   strata (the layers of a cliff), a large slow noise, and a flat landing ledge kept clear for the
   fire dragon's feet,
4. paint: rock bands, dark cracks, lit-edge warmth and distance haze in one shader,
5. clouds: displaced cloud-top sheets (cheap cards) for the far sea, real volume only near the peak,
6. sky: the built-in multiple-scattering sky at dusk, blended by one animated value (scene
   ["obe_mood"], 0 = dusk, 1 = storm) into a dark storm sky with a spiral cloud deck, rain and
   lightning. Every shader reads the same value, so one key on the timeline moves the whole set.

Nothing is downloaded: no HDRI, no texture files, only Blender's own nodes.

    python -m openblendeye.environment --plan plans/env_dragon_peak.json --base fight.blend \
        --fire fire.blend --storm storm.blend --out env.blend
"""

import json
import math
import os
import random
import sys

import bpy  # noqa: I001  (bpy first: it makes bmesh importable)
import bmesh
import numpy as np
from mathutils import Matrix, Vector, noise

MOOD = "obe_mood"      # 0 dusk .. 1 storm, keyed on the scene
BOLT = "obe_bolt"      # 0 .. 1, the strike's flash
RAIN = "obe_rain"      # 0 .. 1


def load(path):
    with open(path) as f:
        return json.load(f)


# ---------------------------------------------------------------- nodes

class NT:
    """Small helper for building node trees by script."""

    def __init__(self, tree):
        self.t = tree
        self.n = tree.nodes
        self.l = tree.links

    def new(self, kind, **props):
        node = self.n.new(kind)
        for k, v in props.items():
            if k.startswith("in_"):
                key = k[3:].replace("_", " ")
                node.inputs[key].default_value = v
            else:
                setattr(node, k, v)
        return node

    def link(self, a, b):
        self.l.new(a, b)

    def math(self, op, a, b=None, clamp=False):
        m = self.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                self.link(v, m.inputs[i])
        return m.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        m = self.new("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        for sock, v in ((m.inputs[0], fac), (m.inputs[6], a), (m.inputs[7], b)):
            if isinstance(v, (int, float)):
                sock.default_value = v
            elif isinstance(v, (tuple, list)):
                sock.default_value = tuple(v) + ((1.0,) if len(v) == 3 else ())
            else:
                self.link(v, sock)
        return m.outputs[2]

    def ramp(self, src, stops, interp="LINEAR"):
        r = self.new("ShaderNodeValToRGB")
        r.color_ramp.interpolation = interp
        el = r.color_ramp.elements
        while len(el) > 2:
            el.remove(el[-1])
        for i, (pos, col) in enumerate(stops):
            e = el[i] if i < 2 else el.new(pos)
            e.position = pos
            e.color = tuple(col) + ((1.0,) if len(col) == 3 else ())
        self.link(src, r.inputs[0])
        return r.outputs[0]

    def attr(self, name):
        a = self.new("ShaderNodeAttribute", attribute_type="VIEW_LAYER", attribute_name=name)
        return a.outputs["Fac"]


def material(name):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return m, NT(nt)


def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


# ---------------------------------------------------------------- rock: block

def _prism(bm, b):
    """A tapered prism: n sides, radius r0 at z0 to r1 at z1, optionally tilted and twisted."""
    n = int(b.get("sides", 6))
    cx, cy = b["at"]
    z0, z1 = b["z"]
    r0, r1 = b["r"]
    sx, sy = b.get("squash", [1.0, 1.0])
    rot = math.radians(b.get("turn", 0.0))
    twist = math.radians(b.get("twist", 0.0))
    tilt = [math.radians(t) for t in b.get("tilt", [0.0, 0.0])]
    rng = random.Random(b.get("seed", 1))
    rings = []
    levels = max(2, int(b.get("levels", 2)))
    for li in range(levels):
        t = li / (levels - 1)
        z = z0 + (z1 - z0) * t
        r = r0 + (r1 - r0) * t
        ring = []
        for i in range(n):
            a = rot + twist * t + 2 * math.pi * i / n + rng.uniform(-0.25, 0.25) * (2 * math.pi / n)
            rr = r * rng.uniform(0.82, 1.12)
            x = math.cos(a) * rr * sx
            y = math.sin(a) * rr * sy
            # tilt leans the upper part over: shift by height
            h = z - z0
            x += math.tan(tilt[0]) * h
            y += math.tan(tilt[1]) * h
            ring.append(bm.verts.new((cx + x, cy + y, z)))
        rings.append(ring)
    for a_ring, b_ring in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a_ring[i], a_ring[j], b_ring[j], b_ring[i]))
    bm.faces.new(list(reversed(rings[0])))
    if r1 > 0.05:
        bm.faces.new(rings[-1])
    else:
        # close the tip with a point
        tip = bm.verts.new((sum(v.co.x for v in rings[-1]) / n, sum(v.co.y for v in rings[-1]) / n, z1 + 0.6))
        for i in range(n):
            bm.faces.new((rings[-1][i], rings[-1][(i + 1) % n], tip))


def _box(bm, b):
    (x0, x1), (y0, y1), (z0, z1) = b["x"], b["y"], b["z"]
    v = [bm.verts.new((x, y, z)) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        bm.faces.new([v[i] for i in f])


def block(name, blocks):
    bm = bmesh.new()
    for b in blocks:
        (_box if b.get("type") == "box" else _prism)(bm, b)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# ---------------------------------------------------------------- rock: one skin + carve

def fuse(ob, voxel):
    mod = ob.modifiers.new("fuse", "REMESH")
    mod.mode = "VOXEL"
    mod.voxel_size = voxel
    mod.adaptivity = 0.0
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    ob.modifiers.clear()
    old = ob.data
    ob.data = me
    bpy.data.meshes.remove(old)
    return ob


def _smooth01(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def carve(ob, c, ledge=None):
    """Displace every vertex along its normal: facets, cracks, strata, slow noise; keep the ledge flat.
    Returns per-vertex fields (crack, strata band, ledge weight) stored as colour attributes."""
    me = ob.data
    nv = len(me.vertices)
    co = np.empty(nv * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    me.calc_normals_split() if hasattr(me, "calc_normals_split") else None
    nrm = np.empty(nv * 3)
    me.vertices.foreach_get("normal", nrm)
    nrm = nrm.reshape(-1, 3)

    fs = c.get("facet", 2.6)          # Voronoi cell size, m
    fa = c.get("facet_amp", 0.55)     # cell height variation, m
    ca = c.get("crack_amp", 0.35)     # crack depth, m
    sh = c.get("strata", 1.6)         # layer height, m
    sa = c.get("strata_amp", 0.45)    # layer step, m
    ns = c.get("noise", 11.0)         # slow noise size, m
    na = c.get("noise_amp", 1.3)
    seed = Vector((c.get("seed", 0) * 17.3, c.get("seed", 0) * 5.1, 0.0))

    disp = np.zeros(nv)
    crack = np.zeros(nv)
    band = np.zeros(nv)
    for i in range(nv):
        p = Vector(co[i]) + seed
        # slow shape noise
        disp[i] += na * noise.fractal(p / ns, 0.6, 2.0, 4, noise_basis="PERLIN_ORIGINAL")
        # facets: a random height per Voronoi cell, cracks where two cells meet
        q = Vector((p.x / fs, p.y / fs, p.z / (fs * c.get("facet_tall", 1.6))))
        dist, pts = noise.voronoi(q, distance_metric="DISTANCE", exponent=2.5)
        cell = noise.cell(pts[0])
        edge = dist[1] - dist[0]
        k = 1.0 - float(_smooth01(0.0, 0.22, np.array(edge)))
        crack[i] = k
        disp[i] += fa * (cell - 0.5) - ca * k
        # strata: the layer height wobbles a little, each layer steps out over the one below
        zz = p.z + c.get("dip", 0.0) * p.x + 0.9 * noise.noise(Vector((p.x, p.y, 0.0)) / 9.0)
        f = (zz / sh) % 1.0
        band[i] = (zz / sh) // 1.0
        disp[i] += sa * (f - 0.5) * 2 * (1 - abs(nrm[i, 2]))  # only on the steep sides

    w = np.zeros(nv)
    if ledge:
        (x0, x1), (y0, y1), zt = ledge["x"], ledge["y"], ledge["z"]
        inside = (co[:, 0] > x0) & (co[:, 0] < x1) & (co[:, 1] > y0) & (co[:, 1] < y1)
        near = np.abs(co[:, 2] - zt) < ledge.get("band", 2.5)
        up = nrm[:, 2] > 0.45
        w = (inside & near & up).astype(float)
        # soft border: blur the weight over neighbours a few times
        edges = np.empty(len(me.edges) * 2, dtype=np.int64)
        me.edges.foreach_get("vertices", edges)
        edges = edges.reshape(-1, 2)
        for _ in range(4):
            acc = np.zeros(nv)
            cnt = np.zeros(nv)
            np.add.at(acc, edges[:, 0], w[edges[:, 1]])
            np.add.at(acc, edges[:, 1], w[edges[:, 0]])
            np.add.at(cnt, edges[:, 0], 1)
            np.add.at(cnt, edges[:, 1], 1)
            w = np.maximum(w, acc / np.maximum(cnt, 1))
        disp *= 1.0 - 0.9 * w

    new = co + nrm * disp[:, None]
    if ledge:
        # the walking surface: flat at the ledge height with a little grit
        top = w > 0.6
        grit = np.array([0.06 * noise.noise(Vector(v) / 0.8) for v in co[top]]) if top.any() else 0
        new[top, 2] = ledge["z"] + grit
    me.vertices.foreach_set("co", new.ravel())
    me.update()

    for nm, vals in (("crack", crack), ("ledge", w), ("band", (band % 7) / 7.0)):
        a = me.color_attributes.new(nm, "FLOAT_COLOR", "POINT")
        rgba = np.repeat(vals[:, None], 4, axis=1)
        rgba[:, 3] = 1.0
        a.data.foreach_set("color", rgba.ravel())
    for p in me.polygons:
        p.use_smooth = True
    return ob


def rock(spec, mat):
    ob = block(spec["name"], spec["blocks"])
    fuse(ob, spec.get("voxel", 0.4))
    carve(ob, spec.get("carve", {}), spec.get("ledge"))
    ob.data.materials.append(mat)
    return ob


# ---------------------------------------------------------------- rock paint

def rock_material(p):
    """Dusk basalt: bands of warm grey and rust, dark cracks, lit warmth, distance haze, storm wet."""
    m, t = material("OBE_Env_Rock")
    out = t.new("ShaderNodeOutputMaterial")
    bsdf = t.new("ShaderNodeBsdfPrincipled")
    t.link(bsdf.outputs[0], out.inputs[0])
    tc = t.new("ShaderNodeTexCoord")
    geo = t.new("ShaderNodeNewGeometry")
    crack = t.new("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="crack").outputs["Fac"]
    band = t.new("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="band").outputs["Fac"]
    mood = t.attr(MOOD)

    pal = p["rock_palette"]
    base = t.ramp(band, [(i / (len(pal) - 1), srgb(h)) for i, h in enumerate(pal)], "CONSTANT")
    # small grit
    n = t.new("ShaderNodeTexNoise", in_Scale=0.9, in_Detail=8.0, in_Roughness=0.62)
    t.link(tc.outputs["Object"], n.inputs["Vector"])
    grit = t.math("MULTIPLY", t.math("SUBTRACT", n.outputs["Fac"], 0.5), 0.6)
    col = t.mix(t.math("ADD", grit, 0.5), base, (0.0, 0.0, 0.0), "OVERLAY")
    # cracks and cavities dark
    cav = t.math("MULTIPLY", crack, p.get("crack_dark", 0.75), clamp=True)
    col = t.mix(cav, col, srgb(p.get("crack_colour", "#140d0c")))
    # tops of ledges catch dust: lighter where the surface faces up
    upz = t.new("ShaderNodeSeparateXYZ")
    t.link(geo.outputs["Normal"], upz.inputs[0])
    up = t.math("SMOOTHSTEP" if False else "MULTIPLY", t.math("SUBTRACT", upz.outputs["Z"], 0.55), 2.5, clamp=True)
    col = t.mix(t.math("MULTIPLY", up, 0.45), col, srgb(p.get("dust_colour", "#8a7466")))
    # storm: darker and wet
    col = t.mix(t.math("MULTIPLY", mood, 0.55), col, srgb(p.get("wet_colour", "#1d1f26")))
    t.link(col, bsdf.inputs["Base Color"])
    rough = t.math("ADD", 0.86, t.math("MULTIPLY", mood, -0.45))
    t.link(rough, bsdf.inputs["Roughness"])
    # bump: fine rock grain plus crack edges
    v = t.new("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", in_Scale=1.6)
    t.link(tc.outputs["Object"], v.inputs["Vector"])
    bh = t.math("ADD", t.math("MULTIPLY", n.outputs["Fac"], 0.6), t.math("MULTIPLY", v.outputs["Distance"], 0.8))
    bump = t.new("ShaderNodeBump", in_Strength=0.55, in_Distance=0.15)
    t.link(bh, bump.inputs["Height"])
    t.link(bump.outputs[0], bsdf.inputs["Normal"])

    # aerial haze: far rock fades into the sky colour (cheaper than a world volume)
    cam = t.new("ShaderNodeCameraData")
    hz = t.math("SUBTRACT", 1.0, t.math("EXPONENT", t.math("MULTIPLY", cam.outputs["View Distance"],
                                                         -1.0 / p.get("haze_m", 260.0))))
    hz = t.math("MULTIPLY", hz, p.get("haze_max", 0.85), clamp=True)
    haze_col = t.mix(mood, srgb(p["haze_dusk"]), srgb(p["haze_storm"]))
    em = t.new("ShaderNodeEmission", in_Strength=p.get("haze_glow", 1.0))
    t.link(haze_col, em.inputs["Color"])
    mixs = t.new("ShaderNodeMixShader")
    t.link(hz, mixs.inputs[0])
    t.link(bsdf.outputs[0], mixs.inputs[1])
    t.link(em.outputs[0], mixs.inputs[2])
    t.link(mixs.outputs[0], out.inputs[0])
    return m


# ---------------------------------------------------------------- clouds

def cloud_sheet(name, size, z, res, amp, scale, seed):
    """A cloud-top sheet: a grid displaced into lumps (the cheap 'card' for the far sea)."""
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=res, y_subdivisions=res, size=size, location=(0, 0, z))
    ob = bpy.context.object
    ob.name = name
    me = ob.data
    nv = len(me.vertices)
    co = np.empty(nv * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    off = Vector((seed * 31.0, seed * 7.0, 0.0))
    h = np.array([noise.fractal((Vector((x, y, 0.0)) + off) / scale, 0.55, 2.0, 5) for x, y, _ in co])
    lump = np.clip(h * 0.5 + 0.5, 0, 1) ** 1.7
    co[:, 2] += amp * lump
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    return ob


def cloud_material(p, name="OBE_Env_CloudTop", alpha_scale=60.0, seed=0.0):
    m, t = material(name)
    out = t.new("ShaderNodeOutputMaterial")
    mood = t.attr(MOOD)
    tc = t.new("ShaderNodeTexCoord")
    mp = t.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (seed * 13.0, seed * 4.0, 0.0)
    t.link(tc.outputs["Object"], mp.inputs["Vector"])
    n = t.new("ShaderNodeTexNoise", in_Scale=1.0 / alpha_scale * 60.0 / 60.0, in_Detail=10.0, in_Roughness=0.6)
    n.inputs["Scale"].default_value = 1.0 / alpha_scale
    t.link(mp.outputs[0], n.inputs["Vector"])
    cov = p.get("cloud_cover", 0.42)
    a = t.math("MULTIPLY", t.math("SUBTRACT", n.outputs["Fac"], cov), 6.0, clamp=True)
    col = t.mix(mood, srgb(p["cloud_dusk"]), srgb(p["cloud_storm"]))
    shade = t.mix(mood, srgb(p["cloud_shadow_dusk"]), srgb(p["cloud_shadow_storm"]))
    diff = t.new("ShaderNodeBsdfPrincipled", in_Roughness=1.0)
    diff.inputs["Subsurface Weight"].default_value = 0.0
    t.link(col, diff.inputs["Base Color"])
    tr = t.new("ShaderNodeBsdfTranslucent")
    t.link(shade, tr.inputs["Color"])
    sm = t.new("ShaderNodeMixShader")
    sm.inputs[0].default_value = p.get("cloud_translucent", 0.35)
    t.link(diff.outputs[0], sm.inputs[1])
    t.link(tr.outputs[0], sm.inputs[2])
    transp = t.new("ShaderNodeBsdfTransparent")
    am = t.new("ShaderNodeMixShader")
    t.link(a, am.inputs[0])
    t.link(transp.outputs[0], am.inputs[1])
    t.link(sm.outputs[0], am.inputs[2])
    t.link(am.outputs[0], out.inputs[0])
    return m


def cloud_volume(p, box):
    """Real volume near the peak, where cameras come close. Density = noise x height falloff."""
    (x0, x1), (y0, y1), (z0, z1) = box
    bpy.ops.mesh.primitive_cube_add(location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    ob = bpy.context.object
    ob.name = "Env_CloudVolume"
    ob.scale = ((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2)
    m, t = material("OBE_Env_CloudVolume")
    out = t.new("ShaderNodeOutputMaterial")
    mood = t.attr(MOOD)
    tc = t.new("ShaderNodeTexCoord")
    xyz = t.new("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Object"], xyz.inputs[0])  # object space: -1..1
    zt = t.math("MULTIPLY", t.math("ADD", xyz.outputs["Z"], 1.0), 0.5)  # 0 bottom .. 1 top
    # thick low, thinning to wisps at the top
    hmask = t.math("SUBTRACT", 1.0, t.math("POWER", zt, 2.2))
    gen = t.new("ShaderNodeNewGeometry")
    n = t.new("ShaderNodeTexNoise", in_Scale=1.0 / p.get("vol_noise_m", 22.0), in_Detail=6.0, in_Roughness=0.62)
    t.link(gen.outputs["Position"], n.inputs["Vector"])
    d = t.math("MULTIPLY", t.math("SUBTRACT", t.math("ADD", n.outputs["Fac"], t.math("MULTIPLY", hmask, 0.35)), 0.62), 4.0, clamp=True)
    d = t.math("MULTIPLY", d, p.get("vol_density", 0.18))
    vol = t.new("ShaderNodeVolumePrincipled")
    col = t.mix(mood, srgb(p["cloud_dusk"]), srgb(p["cloud_storm"]))
    t.link(col, vol.inputs["Color"])
    t.link(d, vol.inputs["Density"])
    vol.inputs["Anisotropy"].default_value = 0.45
    t.link(vol.outputs[0], out.inputs["Volume"])
    ob.data.materials.append(m)
    ob.visible_shadow = True
    return ob


# ---------------------------------------------------------------- sky, sun, storm

def sun_dir(az, el):
    a, e = math.radians(az), math.radians(el)
    return Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))


def world(p):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("OBE_Env_Sky")
    sc.world = w
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    t = NT(nt)
    out = t.new("ShaderNodeOutputWorld")
    sky = t.new("ShaderNodeTexSky", sky_type="MULTIPLE_SCATTERING")
    sky.sun_elevation = math.radians(p["sun_elevation"])
    sky.sun_rotation = math.radians(p["sun_azimuth"])
    sky.altitude = p.get("altitude_m", 3000.0)
    sky.air_density = p.get("air", 1.0)
    sky.sun_disc = False
    mood = t.new("ShaderNodeAttribute", attribute_type="VIEW_LAYER", attribute_name=MOOD).outputs["Fac"]
    # dusk sky, tinted toward the storyboard's orange-violet
    dusk = t.mix(p.get("dusk_tint_amount", 0.35), sky.outputs[0], srgb(p["dusk_tint"]), "MULTIPLY")
    dusk = t.mix(1.0, dusk, (p.get("sky_gain", 1.0),) * 3, "MULTIPLY")
    # the painted dusk: deep blue-violet overhead, rose in the middle, a hot band at the horizon,
    # brighter on the sun's side (the physical sky alone is too pale to read as dusk)
    if p.get("dusk_gradient"):
        g = p["dusk_gradient"]
        tcg = t.new("ShaderNodeTexCoord")
        xyzg = t.new("ShaderNodeSeparateXYZ")
        t.link(tcg.outputs["Generated"], xyzg.inputs[0])
        el = t.math("POWER", t.math("MAXIMUM", xyzg.outputs["Z"], 0.0), 0.45)
        grad = t.ramp(el, [(0.0, srgb(g["horizon"])), (0.18, srgb(g["low"])), (0.45, srgb(g["mid"])), (1.0, srgb(g["zenith"]))])
        sd = sun_dir(p["sun_azimuth"], 0.0)
        dot = t.new("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        t.link(tcg.outputs["Generated"], dot.inputs[0])
        dot.inputs[1].default_value = (sd.x, sd.y, 0.0)
        side = t.math("MULTIPLY", t.math("ADD", dot.outputs["Value"], 1.0), 0.5)
        glow = t.math("MULTIPLY", t.math("POWER", side, 3.0), t.math("SUBTRACT", 1.0, el))
        grad = t.mix(t.math("MULTIPLY", glow, g.get("sun_glow", 0.8), clamp=True), grad, srgb(g["sun_side"]))
        below = t.math("LESS_THAN", xyzg.outputs["Z"], 0.0)
        grad = t.mix(below, grad, srgb(g["below"]))
        dusk = t.mix(g.get("amount", 0.7), dusk, t.mix(1.0, grad, (g.get("gain", 1.0),) * 3, "MULTIPLY"))
    # storm sky: dark slate with churning cloud noise, a little lighter at the horizon
    tc = t.new("ShaderNodeTexCoord")
    xyz = t.new("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Generated"], xyz.inputs[0])
    n = t.new("ShaderNodeTexNoise", in_Scale=3.0, in_Detail=6.0, in_Roughness=0.6)
    t.link(tc.outputs["Generated"], n.inputs["Vector"])
    hor = t.math("SUBTRACT", 1.0, t.math("POWER", t.math("ABSOLUTE", xyz.outputs["Z"]), 0.5))
    storm = t.mix(n.outputs["Fac"], srgb(p["storm_sky_dark"]), srgb(p["storm_sky_light"]))
    storm = t.mix(t.math("MULTIPLY", hor, 0.6), storm, srgb(p["storm_horizon"]))
    sky_col = t.mix(mood, dusk, storm)
    bg = t.new("ShaderNodeBackground")
    t.link(sky_col, bg.inputs["Color"])
    bg.inputs["Strength"].default_value = p.get("sky_strength", 1.0)
    t.link(bg.outputs[0], out.inputs["Surface"])
    return w


def sun(p):
    d = sun_dir(p["sun_azimuth"], p["sun_elevation"])
    lamp = bpy.data.lights.new("Env_Sun", "SUN")
    lamp.energy = p["sun_strength"]
    lamp.color = srgb(p["sun_colour"])
    lamp.angle = math.radians(p.get("sun_angle", 1.5))
    ob = bpy.data.objects.new("Env_Sun", lamp)
    bpy.context.scene.collection.objects.link(ob)
    ob.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    return ob


def storm_key(p):
    """A cold key from high up for the storm: the clouds' own light once the sun is gone."""
    d = sun_dir(p.get("storm_key_azimuth", -60), p.get("storm_key_elevation", 55))
    lamp = bpy.data.lights.new("Env_StormKey", "SUN")
    lamp.color = srgb(p.get("storm_key_colour", "#9fb2d6"))
    lamp.angle = math.radians(25)
    ob = bpy.data.objects.new("Env_StormKey", lamp)
    bpy.context.scene.collection.objects.link(ob)
    ob.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    return ob


def spiral_deck(p, centre):
    """The storm's spiral cloud deck: a big disc above the storm dragon, cloud bands wound in a spiral."""
    r = p.get("spiral_radius", 260.0)
    bpy.ops.mesh.primitive_circle_add(vertices=128, radius=r, fill_type="TRIFAN",
                                      location=(centre[0], centre[1], p.get("spiral_z", 85.0)))
    ob = bpy.context.object
    ob.name = "Env_StormSpiral"
    # sag the disc into a shallow bowl so it reads overhead from below
    for v in ob.data.vertices:
        rr = Vector((v.co.x, v.co.y)).length / r
        v.co.z = -p.get("spiral_sag", 25.0) * (1 - rr * rr)
    m, t = material("OBE_Env_Spiral")
    out = t.new("ShaderNodeOutputMaterial")
    mood = t.attr(MOOD)
    tc = t.new("ShaderNodeTexCoord")
    xyz = t.new("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Object"], xyz.inputs[0])
    ang = t.math("ARCTAN2", xyz.outputs["Y"], xyz.outputs["X"])
    rad = t.math("DIVIDE", t.math("LENGTH" if False else "POWER",
                                  t.math("ADD", t.math("MULTIPLY", xyz.outputs["X"], xyz.outputs["X"]),
                                         t.math("MULTIPLY", xyz.outputs["Y"], xyz.outputs["Y"])), 0.5), r)
    # spiral coordinate: angle + k*log(radius)
    sp = t.math("ADD", ang, t.math("MULTIPLY", t.math("LOGARITHM", t.math("ADD", rad, 0.02), 2.718), p.get("spiral_wind", 3.2)))
    bands = t.math("SINE", t.math("MULTIPLY", sp, p.get("spiral_arms", 3.0)))
    # swirl map: rotate each point by the spiral's winding, then read clouds there,
    # so the noise itself is wound into arms instead of drawn as hard stripes
    wind = t.math("SUBTRACT", sp, ang)
    cx = t.math("MULTIPLY", rad, t.math("COSINE", t.math("ADD", ang, wind)))
    cy = t.math("MULTIPLY", rad, t.math("SINE", t.math("ADD", ang, wind)))
    comb = t.new("ShaderNodeCombineXYZ")
    t.link(t.math("MULTIPLY", cx, p.get("spiral_noise", 5.0)), comb.inputs[0])
    t.link(t.math("MULTIPLY", cy, p.get("spiral_noise", 5.0)), comb.inputs[1])
    n = t.new("ShaderNodeTexNoise", in_Scale=1.0, in_Detail=10.0, in_Roughness=0.62, in_Distortion=0.4)
    t.link(comb.outputs[0], n.inputs["Vector"])
    dens = t.math("ADD", t.math("MULTIPLY", bands, p.get("spiral_band", 0.18)), n.outputs["Fac"])
    # the clear eye in the middle, sized in metres so a bigger deck keeps a small eye
    eye = t.math("MULTIPLY", t.math("SUBTRACT", rad, p.get("spiral_eye_m", 10.0) / r),
                 r / p.get("spiral_eye_soft_m", 25.0), clamp=True)   # the clear eye in the middle
    a = t.math("MULTIPLY", t.math("MULTIPLY", t.math("SUBTRACT", dens, p.get("spiral_cut", 0.35)),
                                  p.get("spiral_contrast", 3.0), clamp=True), eye)
    a = t.math("MULTIPLY", a, t.math("MULTIPLY", t.math("SUBTRACT", mood, 0.15), 1.6, clamp=True))
    edge = t.math("POWER", t.math("MULTIPLY", t.math("SUBTRACT", 1.0, rad), 2.5, clamp=True), 1.5)
    a = t.math("MULTIPLY", a, edge)
    col = t.mix(t.math("MULTIPLY", t.math("SUBTRACT", dens, 0.3), 1.6, clamp=True),
                srgb(p["storm_sky_dark"]), srgb(p["spiral_light"]))
    # lightning glow inside the deck during the strike
    em = t.new("ShaderNodeEmission")
    t.link(col, em.inputs["Color"])
    glow = t.math("ADD", p.get("spiral_glow", 0.25), t.math("MULTIPLY", t.attr(BOLT), p.get("spiral_bolt_glow", 1.5)))
    t.link(glow, em.inputs["Strength"])
    diff = t.new("ShaderNodeBsdfDiffuse")
    t.link(col, diff.inputs["Color"])
    sh = t.new("ShaderNodeAddShader")
    t.link(diff.outputs[0], sh.inputs[0])
    t.link(em.outputs[0], sh.inputs[1])
    tr = t.new("ShaderNodeBsdfTransparent")
    mx = t.new("ShaderNodeMixShader")
    t.link(a, mx.inputs[0])
    t.link(tr.outputs[0], mx.inputs[1])
    t.link(sh.outputs[0], mx.inputs[2])
    t.link(mx.outputs[0], out.inputs[0])
    ob.data.materials.append(m)
    ob.visible_shadow = False
    return ob


def rain(p, centre):
    """Rain streaks: thin slanted quads in a cylinder around the storm, faded in by scene['obe_rain']."""
    rng = np.random.default_rng(7)
    n = p.get("rain_count", 14000)
    R = p.get("rain_radius", 70.0)
    z0, z1 = p.get("rain_z", [8.0, 70.0])
    ang = rng.uniform(0, 2 * math.pi, n)
    rad = R * np.sqrt(rng.uniform(0, 1, n))
    xs = centre[0] + rad * np.cos(ang)
    ys = centre[1] + rad * np.sin(ang)
    zs = rng.uniform(z0, z1, n)
    L = p.get("rain_len", 2.2)
    wdt = p.get("rain_width", 0.025)
    slant = Vector(p.get("rain_slant", [0.25, 0.1, -1.0])).normalized()
    side = slant.cross(Vector((0, 0, 1))).normalized() * wdt
    verts, faces = [], []
    for i in range(n):
        a = Vector((xs[i], ys[i], zs[i]))
        b = a + slant * L
        k = len(verts)
        verts += [a - side, a + side, b + side, b - side]
        faces.append((k, k + 1, k + 2, k + 3))
    me = bpy.data.meshes.new("Env_Rain")
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new("Env_Rain", me)
    bpy.context.scene.collection.objects.link(ob)
    m, t = material("OBE_Env_Rain")
    out = t.new("ShaderNodeOutputMaterial")
    em = t.new("ShaderNodeEmission", in_Strength=p.get("rain_glow", 0.6))
    em.inputs["Color"].default_value = srgb(p.get("rain_colour", "#9aa4b8")) + (1.0,)
    tr = t.new("ShaderNodeBsdfTransparent")
    mx = t.new("ShaderNodeMixShader")
    t.link(t.math("MULTIPLY", t.attr(RAIN), p.get("rain_alpha", 0.35)), mx.inputs[0])
    t.link(tr.outputs[0], mx.inputs[1])
    t.link(em.outputs[0], mx.inputs[2])
    t.link(mx.outputs[0], out.inputs[0])
    me.materials.append(m)
    ob.visible_shadow = False
    return ob


def _jag(rng, a, b, levels, amp):
    """Midpoint displacement: each split pushes the middle sideways by a share of the segment."""
    pts = [a, b]
    for _ in range(levels):
        out = [pts[0]]
        for p0, p1 in zip(pts, pts[1:]):
            d = p1 - p0
            side = d.cross(Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))).normalized()
            out += [(p0 + p1) / 2 + side * d.length * amp * rng.uniform(0.3, 1.0), p1]
        pts = out
    return pts


def bolt(p, top, bottom, seed=3):
    """A jagged lightning bolt from the spiral deck down to its target, with forks, lit by scene['obe_bolt']."""
    rng = random.Random(seed)
    top, bottom = Vector(top), Vector(bottom)
    cu = bpy.data.curves.new("Env_Bolt", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = p.get("bolt_width", 0.12)
    cu.bevel_resolution = 2
    cu.use_fill_caps = True

    def add(pts, width):
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for i, (s, q) in enumerate(zip(sp.points, pts)):
            s.co = (q.x, q.y, q.z, 1)
            s.radius = width * (1.0 - 0.6 * i / len(pts))

    main = _jag(rng, top, bottom, p.get("bolt_levels", 6), p.get("bolt_jag", 0.32))
    add(main, 1.0)
    for k in range(p.get("bolt_forks", 4)):
        i = rng.randint(len(main) // 8, len(main) * 3 // 4)
        a = main[i]
        d = (bottom - top).normalized()
        out = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0)).normalized()
        end = a + (d * 0.6 + out * 0.8).normalized() * (top - bottom).length * rng.uniform(0.12, 0.3)
        add(_jag(rng, a, end, 4, 0.35), 0.45)
    ob = bpy.data.objects.new("Env_Bolt", cu)
    bpy.context.scene.collection.objects.link(ob)
    m, t = material("OBE_Env_Bolt")
    out = t.new("ShaderNodeOutputMaterial")
    em = t.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = srgb(p.get("bolt_colour", "#dfe8ff")) + (1.0,)
    t.link(t.math("MULTIPLY", t.attr(BOLT), p.get("bolt_strength", 60.0)), em.inputs["Strength"])
    tr = t.new("ShaderNodeBsdfTransparent")
    mx = t.new("ShaderNodeMixShader")
    t.link(t.math("MULTIPLY", t.attr(BOLT), 1.0, clamp=True), mx.inputs[0])
    t.link(tr.outputs[0], mx.inputs[1])
    t.link(em.outputs[0], mx.inputs[2])
    t.link(mx.outputs[0], out.inputs[0])
    cu.materials.append(m)
    ob.visible_shadow = False
    return ob


def flash_light(name, at, colour, keys, size=20.0):
    """A light inside the clouds whose strength follows (frame, watts) keys: lightning flicker."""
    lamp = bpy.data.lights.new(name, "POINT")
    lamp.color = srgb(colour)
    lamp.shadow_soft_size = size
    ob = bpy.data.objects.new(name, lamp)
    ob.location = at
    bpy.context.scene.collection.objects.link(ob)
    for f, wts in keys:
        lamp.energy = wts
        lamp.keyframe_insert("energy", frame=f)
    return ob


def key_scene(name, keys):
    sc = bpy.context.scene
    for f, v in keys:
        sc[name] = float(v)
        sc.keyframe_insert(f'["{name}"]', frame=int(f))
    ad = sc.animation_data
    if ad and ad.action:
        for fc in _fcurves(ad.action):
            if fc.data_path == f'["{name}"]':
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER" if name == MOOD else "CONSTANT"


def _fcurves(action):
    if hasattr(action, "fcurves"):
        return action.fcurves
    out = []
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                out += list(bag.fcurves)
    return out


# ---------------------------------------------------------------- dragons

def append_objects(path, prefix):
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = list(src.objects)
    root = bpy.data.objects.new(prefix, None)
    bpy.context.scene.collection.objects.link(root)
    for ob in dst.objects:
        if ob is None:
            continue
        bpy.context.scene.collection.objects.link(ob)
        if ob.parent is None:
            ob.parent = root
    return root


def place(root, at, head_local, face_to, pitch=0.0, roll=0.0):
    """Turn a dragon (which faces -Y) toward face_to, then move it so its head point lands at `at`
    (or its origin, when head_local is None)."""
    at = Vector(at)
    d = Vector(face_to) - at
    yaw = math.atan2(d.x, -d.y)
    R = (Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(math.radians(pitch), 4, "X")
         @ Matrix.Rotation(math.radians(roll), 4, "Y"))
    off = R @ Vector(head_local) if head_local else Vector()
    root.matrix_world = Matrix.Translation(at - off) @ R


# ---------------------------------------------------------------- build

def build(plan, base, fire_blend, storm_blend, out_blend, log=print):
    bpy.ops.wm.open_mainfile(filepath=base)
    sc = bpy.context.scene
    env = plan["environment"]
    # the blocked peak and cloud slab from the fight file make way for the real set
    for nm in env.get("remove", []):
        ob = sc.objects.get(nm)
        if ob:
            bpy.data.objects.remove(ob)
    # "hide" keeps an object out of the viewport and renders. Old rigged
    # dragon meshes belong in "remove": Cycles still drew them as white
    # ghosts with hide_render on (lesson 196), and the fight file keeps them
    for nm in env.get("hide", []):
        ob = sc.objects.get(nm)
        if ob:
            ob.hide_render = True
            ob.hide_viewport = True

    pal = env["paint"]
    rmat = rock_material(pal)
    rocks = []
    for spec in env["rocks"]:
        log(f"rock {spec['name']}")
        rocks.append(rock(spec, rmat))
    for spec in env.get("far_rocks", []):
        rocks.append(rock(spec, rmat))

    cl = env["clouds"]
    for i, layer in enumerate(cl["sheets"]):
        ob = cloud_sheet(f"Env_CloudSheet_{i}", layer["size"], layer["z"], layer.get("res", 220),
                         layer.get("amp", 3.0), layer.get("lump_m", 40.0), i + 1)
        ob.data.materials.append(cloud_material(pal, f"OBE_Env_Cloud_{i}", layer.get("gap_m", 70.0), i))
    if cl.get("volume"):
        cloud_volume(pal, cl["volume"])

    sky = env["sky"]
    world(sky | pal)
    sun_ob = sun(sky)
    st = env["storm"]
    spiral_deck(pal | st, st["centre"])
    rain(st, st["centre"])
    bolt(st, st["bolt_top"], st["bolt_bottom"])
    for i, fl in enumerate(st.get("flashes", [])):
        flash_light(f"Env_Flash_{i}", fl["at"], fl.get("colour", "#bcd0ff"), fl["keys"], fl.get("size", 25.0))

    # one timeline for the whole set: mood, the strike flash, rain, and the sun dimming
    key_scene(MOOD, env["timeline"]["mood"])
    key_scene(BOLT, env["timeline"]["bolt"])
    key_scene(RAIN, env["timeline"]["rain"])
    for f, k in env["timeline"]["sun"]:
        sun_ob.data.energy = sky["sun_strength"] * k
        sun_ob.data.keyframe_insert("energy", frame=f)
    sk = storm_key(st)
    for f, k in env["timeline"].get("storm_key", []):
        sk.data.energy = k
        sk.data.keyframe_insert("energy", frame=f)

    fire = append_objects(fire_blend, "Dragon_Fire")
    storm = append_objects(storm_blend, "Dragon_Storm")

    sc.cycles.volume_step_rate = env.get("volume_step_rate", 2.0)
    sc.cycles.volume_max_steps = 256
    bpy.ops.wm.save_as_mainfile(filepath=out_blend, compress=True)
    return fire, storm


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]

    def arg(k, d=None):
        return a[a.index(k) + 1] if k in a else d

    plan = load(arg("--plan"))
    build(plan, arg("--base"), arg("--fire"), arg("--storm"), arg("--out"))


if __name__ == "__main__":
    main()
