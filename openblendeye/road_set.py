"""Road set: a mountain switchback at golden hour, from a plan file (build log step 52).

Built the way a set artist would block a location for a car shoot:

1. road line: an approach straight, a 180 degree hairpin, an exit straight running back above the
   approach (a classic alpine switchback), climbing at a steady grade. Everything else is placed from
   this line, and the drift animation drives along the same line (Road.at).
2. terrain: a mountainside rising away from the valley, big slow noise for the ridges, a drop to the
   valley beyond the hairpin; near the road the ground is blended down onto the road (cuts uphill,
   embankments downhill), so the road sits in the hill instead of floating on it.
3. road: asphalt ribbon with camber, gravel shoulders, white edge lines, a dashed centre line, worn
   tyre polish in the racing line; guardrail (W-beam on posts) on the valley side.
4. dressing: conifers and boulders instanced over the slopes (fewer near the road, none on it).
5. far mountains: ridges kilometres away, lost in haze.
6. light: the built-in sky with a low sun, a warm sun lamp, and aerial haze in the ground shaders
   (by distance from the camera), so the far hills fade blue the way they do at that hour.

Nothing is downloaded: no HDRI, no textures, no scanned assets.
"""

import math
import random

import bpy  # noqa: I001
import bmesh
import numpy as np
from mathutils import Vector, kdtree, noise

from .car import NT, srgb


# ------------------------------------------------------------------ the road line

class Road:
    def __init__(self, p):
        self.p = p
        R, la, lb = p["R"], p["leg_a"], p["leg_b"]
        self.R = R
        ds = 0.25
        pts, hd = [], []
        s = np.arange(0, la, ds)
        for v in s:
            pts.append((v - la, 0.0))
            hd.append(0.0)
        arc = math.pi * R
        for v in np.arange(0, arc, ds):
            ph = v / R
            pts.append((R * math.sin(ph), R - R * math.cos(ph)))
            hd.append(ph)
        bend = p.get("exit_bend_deg", 0.0)
        for v in np.arange(0, lb + ds, ds):
            # the exit straight bends gently away (so the two legs are not perfectly parallel)
            k = math.radians(bend) * min(1.0, v / max(1e-6, lb))
            pts.append((0.0, 2 * R))
            hd.append(math.pi + k)
        P = np.array(pts, dtype=float)
        H = np.array(hd)
        # integrate the exit leg from its headings
        n0 = len(s) + len(np.arange(0, arc, ds))
        for i in range(n0, len(P)):
            P[i] = P[i - 1] + ds * np.array([math.cos(H[i]), math.sin(H[i])])
        self.xy = P
        self.h = H
        self.s = np.arange(len(P)) * ds
        self.ds = ds
        self.length = float(self.s[-1])
        self.s_apex = la + arc / 2
        self.s_arc0, self.s_arc1 = la, la + arc
        self.z = p["base_z"] + p["grade"] * (self.s - self.s_apex)
        self.width = p["width"]
        self.kd = kdtree.KDTree(len(P))
        for i, (x, y) in enumerate(P):
            self.kd.insert((x, y, 0.0), i)
        self.kd.balance()

    def at(self, s):
        """Centre point, heading (rad) and height at distance s along the road."""
        s = float(np.clip(s, 0, self.length))
        x = np.interp(s, self.s, self.xy[:, 0])
        y = np.interp(s, self.s, self.xy[:, 1])
        h = np.interp(s, self.s, np.unwrap(self.h))
        z = np.interp(s, self.s, self.z)
        return np.array([x, y, z]), h

    def nearest(self, x, y):
        co, i, d = self.kd.find((x, y, 0.0))
        # signed offset: + to the left of travel
        hx, hy = math.cos(self.h[i]), math.sin(self.h[i])
        dx, dy = x - self.xy[i, 0], y - self.xy[i, 1]
        off = -hy * dx + hx * dy
        return i, d, off

    def height_at(self, x, y):
        """Road surface height at (x, y): the centre height plus the camber."""
        i, d, off = self.nearest(x, y)
        return self.z[i] - self.p.get("camber", 0.02) * abs(off)


# ------------------------------------------------------------------ terrain

def ground_h(x, y, p):
    """The mountainside before the road is cut in."""
    t = p["terrain"]
    h = t["slope_y"] * y
    if y > t.get("face_y", 45.0):
        u = y - t.get("face_y", 45.0)
        h += t.get("face_slope", 0.5) * u * min(1.0, u / 40.0)
        # gullies and spurs down the face, so it is not one smooth plane
        h += min(1.0, u / 60.0) * 14.0 * noise.fractal(Vector((x / 55.0, y / 140.0, 3.3)), 0.55, 2.0, 5)
    h += t["ridge_amp"] * noise.noise(Vector((x / t["ridge_scale"], y / t["ridge_scale"], 0.3)))
    h += t["mid_amp"] * noise.fractal(Vector((x / 40.0, y / 40.0, 1.7)), 0.5, 2.0, 4)
    h += t["small_amp"] * noise.fractal(Vector((x / 7.0, y / 7.0, 5.1)), 0.6, 2.0, 3)
    drop_x = t["drop_x"]
    if x > drop_x:
        h -= t["drop_slope"] * (x - drop_x) * min(1.0, (x - drop_x) / 15.0)
    return h


def terrain_mesh(road, p, name, half, step, centre=(0.0, 0.0), sink_near=None):
    t = p["terrain"]
    cx, cy = centre
    n = int(2 * half / step) + 1
    xs = cx - half + np.arange(n) * step
    ys = cy - half + np.arange(n) * step
    verts = []
    blend_in, blend_out = p["width"] / 2 + p["shoulder"] + 0.2, p["width"] / 2 + p["shoulder"] + t["blend"]
    for y in ys:
        for x in xs:
            g = ground_h(x, y, p) + p["base_z"]
            i, d, off = road.nearest(x, y)
            # past the road's ends the road line no longer holds the ground
            end = road.s[i] <= 0.5 or road.s[i] >= road.length - 0.5
            if not end:
                rz = road.z[i] - p.get("camber", 0.02) * min(abs(off), p["width"] / 2) - 0.06
                tt = np.clip((d - blend_in) / (blend_out - blend_in), 0, 1)
                tt = tt * tt * (3 - 2 * tt)
                g = rz * (1 - tt) + g * tt
                if d < blend_in:
                    g = rz - 0.05
            if sink_near is not None and abs(x - sink_near[0]) < sink_near[2] and abs(y - sink_near[1]) < sink_near[2]:
                g -= 4.0
            verts.append((x, y, g))
    me = bpy.data.meshes.new(name)
    faces = []
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            faces.append((a, a + 1, a + n + 1, a + n))
    me.from_pydata(verts, [], faces)
    me.update()
    for f in me.polygons:
        f.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def haze(t, base_col, p):
    """Aerial perspective: blend toward the haze colour by distance from the camera."""
    cam = t.new("ShaderNodeCameraData")
    d = t.math("MULTIPLY", cam.outputs["View Distance"], -1.0 / p["haze_dist"])
    f = t.math("SUBTRACT", 1.0, t.math("EXPONENT", d))
    f = t.math("MULTIPLY", f, p.get("haze_max", 0.85))
    return t.mixc(f, base_col, srgb(p["haze_colour"])), f


def terrain_material(p):
    mat = bpy.data.materials.new("OBE_Set_Terrain")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    geo = t.new("ShaderNodeNewGeometry")
    tc = t.new("ShaderNodeTexCoord")
    sep = t.new("ShaderNodeSeparateXYZ")
    t.link(geo.outputs["Normal"], sep.inputs[0])
    slope = t.math("SUBTRACT", 1.0, sep.outputs["Z"])           # 0 flat .. 1 wall
    n1 = t.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 0.08
    n1.inputs["Detail"].default_value = 6.0
    t.link(tc.outputs["Object"], n1.inputs["Vector"])
    n2 = t.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 1.3
    n2.inputs["Detail"].default_value = 8.0
    t.link(tc.outputs["Object"], n2.inputs["Vector"])
    rockiness = t.step(t.math("ADD", slope, t.math("MULTIPLY", t.math("SUBTRACT", n1.outputs["Fac"], 0.5), 0.35)), 0.22, 0.32)
    grass = t.mixc(n1.outputs["Fac"], srgb(p["grass_a"]), srgb(p["grass_b"]))
    grass = t.mixc(t.math("MULTIPLY", n2.outputs["Fac"], 0.6), grass, srgb(p["grass_dry"]))
    # rock: horizontal strata and cracks
    sepo = t.new("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Object"], sepo.inputs[0])
    strata = t.new("ShaderNodeTexWave")
    strata.wave_type = "BANDS"
    strata.bands_direction = "Z"
    strata.inputs["Scale"].default_value = 0.12
    strata.inputs["Distortion"].default_value = 14.0
    strata.inputs["Detail"].default_value = 6.0
    strata.inputs["Detail Roughness"].default_value = 0.7
    t.link(tc.outputs["Object"], strata.inputs["Vector"])
    crack = t.new("ShaderNodeTexVoronoi")
    crack.feature = "DISTANCE_TO_EDGE"
    crack.inputs["Scale"].default_value = 0.9
    crack.inputs["Randomness"].default_value = 1.0
    warp = t.new("ShaderNodeVectorMath", operation="MULTIPLY_ADD")
    t.link(n1.outputs["Color"], warp.inputs[0])
    warp.inputs[1].default_value = (2.5, 2.5, 2.5)
    t.link(tc.outputs["Object"], warp.inputs[2])
    t.link(warp.outputs[0], crack.inputs["Vector"])
    cracks = t.math("SUBTRACT", 1.0, t.step(crack.outputs["Distance"], 0.0, 0.012))
    cracks = t.math("MULTIPLY", cracks, t.step(n2.outputs["Fac"], 0.45, 0.6))
    rock = t.mixc(t.math("MULTIPLY", strata.outputs["Fac"], 0.5), srgb(p["rock_a"]), srgb(p["rock_b"]))
    rock = t.mixc(t.math("MULTIPLY", n2.outputs["Fac"], 0.6), rock, srgb(p["rock_dark"]))
    rock = t.mixc(t.math("MULTIPLY", cracks, 0.35), rock, srgb(p["rock_dark"]))
    col = t.mixc(rockiness, grass, rock)
    col, hz = haze(t, col, p)
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    t.link(t.math("ADD", n2.outputs["Fac"], t.math("MULTIPLY", t.math("ADD", strata.outputs["Fac"], t.math("MULTIPLY", cracks, -1.5)), rockiness)), bump.inputs["Height"])
    b = t.bsdf(Base_Color=col, Roughness=0.92)
    t.link(bump.outputs["Normal"], b.inputs["Normal"])
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def road_mesh(road, p, step=0.5):
    half = p["width"] / 2
    sh = p["shoulder"]
    offs = [-(half + sh), -half, -half * 0.5, 0.0, half * 0.5, half, half + sh]
    me = bpy.data.meshes.new("Set_Road")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("road")
    rows = []
    ss = np.arange(0, road.length, step)
    for s in ss:
        c, h = road.at(s)
        nx, ny = -math.sin(h), math.cos(h)
        row = []
        for o in offs:
            z = c[2] - p.get("camber", 0.02) * min(abs(o), half) - (0.04 if abs(o) > half else 0.0)
            row.append(bm.verts.new((c[0] + nx * o, c[1] + ny * o, z)))
        rows.append(row)
    for j in range(len(rows) - 1):
        for i in range(len(offs) - 1):
            f = bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
            for lp, (ii, jj) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                lp[uv].uv = (offs[ii], ss[jj])
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    ob = bpy.data.objects.new("Set_Road", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def road_material(p):
    """Asphalt from the road's own coordinates (u across in metres, v along in metres)."""
    mat = bpy.data.materials.new("OBE_Set_Road")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    uvn = t.new("ShaderNodeUVMap")
    uvn.uv_map = "road"
    sep = t.new("ShaderNodeSeparateXYZ")
    t.link(uvn.outputs["UV"], sep.inputs[0])
    u, v = sep.outputs["X"], sep.outputs["Y"]
    tc = t.new("ShaderNodeTexCoord")
    half = p["width"] / 2
    au = t.math("ABSOLUTE", u)
    # aggregate: fine Voronoi stones in a dark binder, blotchy patches and repairs at large scale
    vor = t.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 180.0
    t.link(tc.outputs["Object"], vor.inputs["Vector"])
    blot = t.new("ShaderNodeTexNoise")
    blot.inputs["Scale"].default_value = 0.15
    blot.inputs["Detail"].default_value = 5.0
    t.link(tc.outputs["Object"], blot.inputs["Vector"])
    fine = t.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value = 30.0
    fine.inputs["Detail"].default_value = 4.0
    t.link(tc.outputs["Object"], fine.inputs["Vector"])
    asphalt = t.mixc(vor.outputs["Distance"], srgb(p["asphalt_light"]), srgb(p["asphalt_dark"]))
    asphalt = t.mixc(t.math("MULTIPLY", blot.outputs["Fac"], 0.7), asphalt, srgb(p["asphalt_patch"]))
    # polished wheel tracks: a little darker and smoother where cars run
    track = None
    for c0 in (-half * 0.5 - 0.75, -half * 0.5 + 0.75, half * 0.5 - 0.75, half * 0.5 + 0.75):
        d = t.math("ABSOLUTE", t.math("SUBTRACT", u, c0))
        tr = t.math("SUBTRACT", 1.0, t.step(d, 0.15, 0.45))
        track = tr if track is None else t.math("MAXIMUM", track, tr)
    asphalt = t.mixc(t.math("MULTIPLY", track, 0.35), asphalt, srgb(p["asphalt_dark"]))
    # lines: white edges 12 cm, centre dashes 3 m on 6 m off
    edge = t.math("SUBTRACT", 1.0, t.step(t.math("ABSOLUTE", t.math("SUBTRACT", au, half - 0.25)), 0.055, 0.065))
    dash_on = t.step(t.math("MODULO", v, 9.0), 6.0, 6.05)
    centre = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.step(au, 0.055, 0.065)), dash_on)
    wear = t.step(fine.outputs["Fac"], 0.35, 0.65)
    paint = t.math("MULTIPLY", t.math("MAXIMUM", edge, centre), t.math("ADD", 0.55, t.math("MULTIPLY", wear, 0.45)))
    col = t.mixc(paint, asphalt, srgb(p["line_colour"]))
    shoulder = t.step(au, half + 0.02, half + 0.10)
    gravel = t.mixc(vor.outputs["Distance"], srgb(p["gravel_a"]), srgb(p["gravel_b"]))
    col = t.mixc(shoulder, col, gravel)
    col, hz = haze(t, col, p)
    rough = t.mixf(track, 0.78, 0.62)
    rough = t.mixf(paint, rough, 0.55)
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.004
    t.link(vor.outputs["Distance"], bump.inputs["Height"])
    b = t.bsdf(Base_Color=col, Roughness=rough)
    t.link(bump.outputs["Normal"], b.inputs["Normal"])
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


# ------------------------------------------------------------------ guardrail

def guardrail(road, p, mat_rail, mat_post):
    """W-beam rail on posts along the valley side (offset from the road centre, sign per stretch)."""
    me = bpy.data.meshes.new("Set_Guardrail")
    bm = bmesh.new()
    prof = [(0.0, 0.62), (0.05, 0.66), (0.0, 0.70), (0.05, 0.74), (0.0, 0.78), (0.0, 0.76), (0.045, 0.74), (-0.005, 0.70), (0.045, 0.66), (0.0, 0.64)]
    for seg in p["guardrail"]:
        s0, s1, side = seg
        rows = []
        for s in np.arange(s0, s1, 0.5):
            c, h = road.at(s)
            nx, ny = -math.sin(h), math.cos(h)
            off = side * (p["width"] / 2 + p["shoulder"] + 0.35)
            base = Vector((c[0] + nx * off, c[1] + ny * off, road.height_at(c[0] + nx * off * 0.9, c[1] + ny * off * 0.9) - 0.04))
            out = Vector((nx, ny, 0)) * -side
            rows.append([bm.verts.new(base + out * a + Vector((0, 0, b))) for a, b in prof])
        for j in range(len(rows) - 1):
            for i in range(len(prof) - 1):
                bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
    bm.to_mesh(me)
    bm.free()
    rail = bpy.data.objects.new("Set_Guardrail", me)
    bpy.context.scene.collection.objects.link(rail)
    rail.data.materials.append(mat_rail)
    for f in me.polygons:
        f.use_smooth = True
    # posts as one mesh
    me2 = bpy.data.meshes.new("Set_Posts")
    bm = bmesh.new()
    for seg in p["guardrail"]:
        s0, s1, side = seg
        for s in np.arange(s0, s1, 2.0):
            c, h = road.at(s)
            nx, ny = -math.sin(h), math.cos(h)
            off = side * (p["width"] / 2 + p["shoulder"] + 0.42)
            bx, by = c[0] + nx * off, c[1] + ny * off
            bz = road.height_at(c[0] + nx * off * 0.9, c[1] + ny * off * 0.9) - 0.6
            r = bmesh.ops.create_cube(bm, size=1.0)
            for v in r["verts"]:
                v.co = Vector((bx + v.co.x * 0.10, by + v.co.y * 0.10, bz + (v.co.z + 0.5) * 1.35))
    bm.to_mesh(me2)
    bm.free()
    posts = bpy.data.objects.new("Set_Posts", me2)
    bpy.context.scene.collection.objects.link(posts)
    posts.data.materials.append(mat_post)
    return rail, posts


# ------------------------------------------------------------------ dressing

def tree_proto(mat_leaf, mat_bark, seed=0):
    """A spruce built like the real thing: a thin trunk, then whorls of drooping branch clumps,
    long at the bottom and short at the top, each clump a lumpy squashed blob pointing outward
    and down, so the outline is ragged and light gets between the tiers."""
    rnd = random.Random(seed)
    bm = bmesh.new()
    height = rnd.uniform(11.0, 16.0)
    r = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.22, radius2=0.03, depth=height)
    for v in r["verts"]:
        v.co.z += height / 2
    bark_n = len(bm.faces)
    tiers = int(height * 1.3)
    for i in range(tiers):
        f = i / (tiers - 1)
        z = 1.6 + f * (height - 1.9)
        reach = (0.35 + 2.6 * (1 - f) ** 1.05) * rnd.uniform(0.85, 1.15)
        n = max(3, int(5 + 5 * (1 - f)))
        a0 = rnd.uniform(0, 2 * math.pi)
        for k in range(n):
            a = a0 + 2 * math.pi * k / n + rnd.uniform(-0.3, 0.3)
            L = reach * rnd.uniform(0.7, 1.1)
            droop = rnd.uniform(0.25, 0.55)
            r = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
            for v in r["verts"]:
                p = v.co.copy()
                # blob: long along the branch, flat vertically, a little wide
                p.x = (p.x * 0.5 + 0.5) * L
                p.y *= 0.28 + 0.22 * (1 - f)
                p.z *= 0.16 + 0.12 * (1 - f)
                p.z -= droop * (p.x / max(L, 0.1)) ** 1.5 * L * 0.45
                p *= 1.0 + 0.18 * noise.noise(p * 1.7 + Vector((seed, i, k)))
                ca, sa = math.cos(a), math.sin(a)
                v.co = Vector((ca * p.x - sa * p.y, sa * p.x + ca * p.y, z + p.z))
    me = bpy.data.meshes.new(f"Set_TreeProto_{seed}")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_bark)
    me.materials.append(mat_leaf)
    for i, f in enumerate(me.polygons):
        f.material_index = 0 if i < bark_n else 1
        f.use_smooth = True
    ob = bpy.data.objects.new(f"Set_TreeProto_{seed}", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.hide_render = True
    ob.hide_viewport = True
    return ob


def foliage_material(p):
    mat = bpy.data.materials.new("OBE_Set_Needles")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    tc = t.new("ShaderNodeTexCoord")
    n = t.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 3.0
    n.inputs["Detail"].default_value = 8.0
    t.link(tc.outputs["Object"], n.inputs["Vector"])
    oi = t.new("ShaderNodeObjectInfo")
    col = t.mixc(n.outputs["Fac"], srgb(p["needle_a"]), srgb(p["needle_b"]))
    col = t.mixc(t.math("MULTIPLY", oi.outputs["Random"], 0.5), col, srgb(p["needle_c"]))
    col, hz = haze(t, col, p)
    b = t.bsdf(Base_Color=col, Roughness=0.85)
    tr = t.new("ShaderNodeBsdfTranslucent")
    t.link(col, tr.inputs["Color"])
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.8
    t.link(n.outputs["Fac"], bump.inputs["Height"])
    t.link(bump.outputs["Normal"], b.inputs["Normal"])
    t.link(t.mix_shader(t.val(0.25), b.outputs[0], tr.outputs[0]), out.inputs["Surface"])
    return mat


def scatter(road, p, terrain_ob, protos, count, half, centre, min_road, seed, name, scale=(0.7, 1.3), max_slope=0.80):
    """Points on the terrain (by ray down), thinned near the road and on cliffs; instanced by
    geometry nodes so thousands of trees cost one object."""
    rnd = random.Random(seed)
    dg = bpy.context.evaluated_depsgraph_get()
    pts, scl, rot, idx = [], [], [], []
    tries = 0
    while len(pts) < count and tries < count * 6:
        tries += 1
        x = centre[0] + rnd.uniform(-half, half)
        y = centre[1] + rnd.uniform(-half, half)
        if any(b[0] < x < b[2] and b[1] < y < b[3] for b in p.get("clear_boxes", [])):
            continue
        i, d, off = road.nearest(x, y)
        # valley side of the road (right of travel on the legs, outside of the hairpin) is cleared
        # wider: a real mountain road keeps its view, and a low sun needs a way in
        valley = off < 0 if road.h[i] < math.pi * 0.5 else (off < 0 if road.h[i] < math.pi + 0.01 and road.s[i] < road.s_arc1 else off > 0)
        if d < min_road * (2.2 if valley else 1.0):
            continue
        dens = noise.noise(Vector((x / 35.0, y / 35.0, seed))) * 0.5 + 0.5
        if rnd.random() > dens * 1.4:
            continue
        hit, loc, nrm, fi, ob, M = bpy.context.scene.ray_cast(dg, Vector((x, y, 2000)), Vector((0, 0, -1)))
        if not hit or nrm.z < max_slope:
            continue
        pts.append((loc.x, loc.y, loc.z - 0.2))
        scl.append(rnd.uniform(*scale))
        rot.append(rnd.uniform(0, 2 * math.pi))
        idx.append(rnd.randrange(len(protos)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(pts, [], [])
    me.update()
    for nm, vals in (("obe_scale", scl), ("obe_rot", rot)):
        a = me.attributes.new(nm, "FLOAT", "POINT")
        a.data.foreach_set("value", np.array(vals, dtype=np.float32))
    a = me.attributes.new("obe_pick", "INT", "POINT")
    a.data.foreach_set("value", np.array(idx, dtype=np.int32))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    coll = bpy.data.collections.new(name + "_protos")
    for pr in protos:
        coll.objects.link(pr)
    # geometry nodes: instance on points, pick from the collection, random rotation and scale
    ng = bpy.data.node_groups.new(name + "_GN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    inst = N.new("GeometryNodeInstanceOnPoints")
    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    pick = N.new("GeometryNodeInputNamedAttribute")
    pick.data_type = "INT"
    pick.inputs["Name"].default_value = "obe_pick"
    sca = N.new("GeometryNodeInputNamedAttribute")
    sca.data_type = "FLOAT"
    sca.inputs["Name"].default_value = "obe_scale"
    ro = N.new("GeometryNodeInputNamedAttribute")
    ro.data_type = "FLOAT"
    ro.inputs["Name"].default_value = "obe_rot"
    cxyz = N.new("ShaderNodeCombineXYZ")
    ng.links.new(ro.outputs["Attribute"], cxyz.inputs["Z"])
    real = N.new("GeometryNodeRealizeInstances")
    L = ng.links
    L.new(gi.outputs[0], inst.inputs["Points"])
    L.new(ci.outputs[0], inst.inputs["Instance"])
    inst.inputs["Pick Instance"].default_value = True
    L.new(pick.outputs["Attribute"], inst.inputs["Instance Index"])
    L.new(sca.outputs["Attribute"], inst.inputs["Scale"])
    L.new(cxyz.outputs[0], inst.inputs["Rotation"])
    L.new(inst.outputs[0], go.inputs[0])
    mod = ob.modifiers.new("scatter", "NODES")
    mod.node_group = ng
    return ob


def boulder_proto(mat, seed):
    rnd = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    for v in bm.verts:
        n = noise.fractal(v.co * 1.3 + Vector((seed, 0, 0)), 0.6, 2.0, 4)
        v.co *= 1.0 + 0.35 * n
        v.co.z *= 0.6
        v.co.x *= rnd.uniform(0.8, 1.3)
    me = bpy.data.meshes.new(f"Set_Boulder_{seed}")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(f"Set_Boulder_{seed}", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.hide_render = True
    ob.hide_viewport = True
    return ob


# ------------------------------------------------------------------ sky and sun

def sun_dir(az, el):
    a, e = math.radians(az), math.radians(el)
    return Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))


def sky(p):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("OBE_Set_Sky")
    sc.world = w
    t = NT(w)
    out = t.new("ShaderNodeOutputWorld")
    s = t.new("ShaderNodeTexSky")
    s.sky_type = "MULTIPLE_SCATTERING"
    s.sun_elevation = math.radians(p["sun_elevation"])
    s.sun_rotation = math.radians(p["sun_azimuth"])
    for k, v in (("altitude", p.get("altitude_m", 1800.0)), ("air_density", p.get("air", 1.5)),
                 ("aerosol_density", p.get("aerosol", 2.0)), ("sun_disc", True), ("sun_size", math.radians(1.2))):
        if hasattr(s, k):
            setattr(s, k, v)
    bg = t.new("ShaderNodeBackground")
    t.link(s.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = p.get("sky_strength", 0.6)
    t.link(bg.outputs[0], out.inputs["Surface"])
    lamp = bpy.data.lights.new("Set_Sun", "SUN")
    lamp.energy = p["sun_strength"]
    lamp.color = srgb(p["sun_colour"])[:3]
    lamp.angle = math.radians(0.8)
    ob = bpy.data.objects.new("Set_Sun", lamp)
    sc.collection.objects.link(ob)
    d = sun_dir(p["sun_azimuth"], p["sun_elevation"])
    ob.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    return w, ob


def far_ridges(p, mat):
    # (the range opens toward the sun: a low sun behind a high ridge would light nothing)
    """Mountain ranges far off: a ring of ridges between 1.5 and 6 km, mostly lost in haze."""
    me = bpy.data.meshes.new("Set_FarRidges")
    bm = bmesh.new()
    nr, na = 40, 360
    rings = []
    for j in range(nr):
        r = 900 + (j / (nr - 1)) ** 1.5 * 5200
        row = []
        for i in range(na):
            a = 2 * math.pi * i / na
            x, y = r * math.cos(a), r * math.sin(a)
            h = p["far_amp"] * (0.5 + 0.5 * noise.fractal(Vector((x / 1800, y / 1800, 9.0)), 0.55, 2.0, 6))
            h *= min(1.0, (r - 900) / 900)
            da = math.atan2(math.sin(a - math.radians(p["sun_azimuth"])), math.cos(a - math.radians(p["sun_azimuth"])))
            h *= 0.12 + 0.88 * min(1.0, abs(da) / math.radians(70)) ** 2
            row.append(bm.verts.new((x, y, h - 60)))
        rings.append(row)
    for j in range(nr - 1):
        for i in range(na):
            a, b = rings[j], rings[j + 1]
            ii = (i + 1) % na
            bm.faces.new((a[i], a[ii], b[ii], b[i]))
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    ob = bpy.data.objects.new("Set_FarRidges", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)
    return ob


def simple(name, col, rough, metal=0.0, haze_p=None):
    mat = bpy.data.materials.new(name)
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    c = srgb(col) if isinstance(col, str) else col
    if haze_p:
        c, _ = haze(t, c, haze_p)
    b = t.bsdf(Base_Color=c, Roughness=rough, Metallic=metal)
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def build(plan):
    p = plan["road"]
    road = Road(p)
    cx = 0.0
    centre = (cx - 30.0, p["R"])
    near = terrain_mesh(road, p, "Set_TerrainNear", p["near_half"], p["near_step"], centre=centre)
    far = terrain_mesh(road, p, "Set_TerrainFar", 700, 8.0, centre=(0, 0),
                       sink_near=(centre[0], centre[1], p["near_half"] - 4))
    tm = terrain_material(p)
    near.data.materials.append(tm)
    far.data.materials.append(tm)
    rd = road_mesh(road, p)
    rd.data.materials.append(road_material(p))
    rail_m = simple("OBE_Set_Rail", "#b9bcc0", 0.35, metal=0.9)
    post_m = simple("OBE_Set_Post", "#7d7f82", 0.6, metal=0.6)
    guardrail(road, p, rail_m, post_m)
    leaf = foliage_material(p)
    bark = simple("OBE_Set_Bark", "#3b2c22", 0.9, haze_p=p)
    protos = [tree_proto(leaf, bark, seed=s) for s in range(4)]
    rockm = simple("OBE_Set_Boulder", "#7b736a", 0.85, haze_p=p)
    rocks = [boulder_proto(rockm, s) for s in range(3)]
    scatter(road, p, near, protos, p["trees_near"], p["near_half"] - 2, centre, p["width"] / 2 + 6, 3, "Set_Trees")
    scatter(road, p, far, protos, p["trees_far"], 330, (0, 40), 40, 5, "Set_TreesFar", scale=(0.8, 1.6), max_slope=0.62)
    scatter(road, p, near, rocks, p["boulders"], p["near_half"] - 2, centre, p["width"] / 2 + 2.5, 7, "Set_Boulders", scale=(0.3, 1.2))
    ridge_m = terrain_material(p)
    ridge_m.name = "OBE_Set_Ridges"
    far_ridges(p, ridge_m)
    sky(p)
    return road


# ------------------------------------------------------------------ quick looks

def place_car(car_root, road, s, lateral=0.0, yaw_off=0.0):
    c, h = road.at(s)
    nx, ny = -math.sin(h), math.cos(h)
    x, y = c[0] + nx * lateral, c[1] + ny * lateral
    car_root.location = (x, y, road.height_at(x, y))
    car_root.rotation_euler = (0, 0, h + yaw_off)


def look_cam(name, loc, target, lens=35.0):
    cam = bpy.data.cameras.new(name)
    cam.lens = lens
    cam.clip_end = 8000
    ob = bpy.data.objects.new(name, cam)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob


def look_views(road, car_root):
    """Stills that match the planned shots: aerial wide, low chase, front 3/4 at the apex, high wide."""
    v = {}
    c, h = road.at(road.s_apex)
    cx, cy, cz = road.at(road.s_arc0)[0]
    car = car_root.matrix_world.translation
    hd = car_root.rotation_euler.z
    fwd = Vector((math.cos(hd), math.sin(hd), 0))
    left = Vector((-math.sin(hd), math.cos(hd), 0))
    v["aerial"] = look_cam("Look_aerial", (cx - 55, cy - 60, cz + 55), (cx + 5, cy + road.R, cz), 30)
    v["chase"] = look_cam("Look_chase", car - fwd * 7.5 + left * 0.8 + Vector((0, 0, 1.0)), car + fwd * 8 + Vector((0, 0, 0.6)), 32)
    v["front34"] = look_cam("Look_front34", car + fwd * 6.0 - left * 3.5 + Vector((0, 0, 0.55)), car + Vector((0, 0, 0.6)), 35)
    v["highwide"] = look_cam("Look_highwide", (c[0] + 45, c[1] - 30, c[2] + 28), (c[0] - 5, c[1], c[2]), 28)
    return v


def main():
    import argparse
    import json as _json
    import os
    from . import car as carmod
    from .car_look import setup_render
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", default="set.blend")
    ap.add_argument("--look", default=None)
    ap.add_argument("--size", type=int, default=480)
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--views", nargs="*", default=None)
    ap.add_argument("--car_s", type=float, default=None)
    a = ap.parse_args()
    plan = _json.load(open(a.plan))
    carmod.clean_scene()
    road = build(plan)
    root = carmod.build(plan)[0]
    s_car = a.car_s if a.car_s is not None else road.s_arc0 - 6
    place_car(root, road, s_car)
    bpy.context.view_layer.update()
    views = look_views(road, root)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))
    if a.look:
        os.makedirs(a.look, exist_ok=True)
        sc = bpy.context.scene
        setup_render(a.size, a.samples)
        for k, cam in views.items():
            if a.views and k not in a.views:
                continue
            sc.camera = cam
            sc.render.filepath = os.path.join(a.look, f"{k}.png")
            bpy.ops.render.render(write_still=True)
            print("shot", k, flush=True)


if __name__ == "__main__":
    main()
