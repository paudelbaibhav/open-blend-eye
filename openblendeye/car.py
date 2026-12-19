"""Car builder: a whole hard-surface car from a plan file (build log step 52).

The dragons taught the studio order: block to the reference outline first, then detail, from a plan so it
repeats. A car has no turnaround sheet here (we design our own, from the ranges of real coupes in the
plan's 'reference'), so the "sheet" is a set of designer's lines typed into the plan:

  profile_top   the centre line seen from the side (nose, hood, windscreen, roof, fastback, deck, tail)
  shoulder      the body side's top edge (fender peaks over the wheels, the rear haunch)
  bottom        the sill and the underside line
  half_width    the body's widest point at each station, seen from above
  roof_half_width, belt_inset, cabin   the greenhouse

The builder follows a car modeller's order:

1. block: one closed shell lofted through cross sections built from those lines (13 points a half
   section: floor, rocker, body side, the crisp shoulder, then either the hood crown or the greenhouse:
   belt, tumblehome glass, roof edge, roof crown). The cabin weight blends hood into greenhouse over the
   windscreen and back into the deck over the fastback, so one surface carries the whole car.
2. smooth: Catmull-Clark with a crease on the shoulder (the one line a car's surfaces turn on).
3. arches: the wheel wells cut out of the shell (the cutter's faces become the black well liners).
4. graphics in the surface: glass, window trim, lights, grille and the panel seams are not separate
   pieces glued on; they are signed-distance fields stored on the dense mesh and drawn by one body shader,
   so every edge is crisp and follows the surface (the way a real car's panel gaps and glass edges do).
5. parts: wheels (tyre, split-spoke rim, disc, caliper), mirrors, exhausts, splitter, roof fin.
6. paint: metallic flake under a clear coat, tinted glass, gloss black trim, rubber, machined metal.

No brand, no logo, no copy of one car: the proportion eye (openblendeye/car_eye.py) holds the result to
the ranges of real cars instead.

    python -m openblendeye.car plans/car_drift.json --out car.blend
"""

import json
import math
import os
import sys

import bpy  # noqa: I001
import bmesh
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
K = 13          # points in half a cross section, bottom centre to top centre
SHOULDER = 6    # index of the shoulder crease point


def load(path):
    with open(path) as f:
        return json.load(f)


def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in c) + (1.0,)


def curve(pts):
    a = np.array(sorted(pts), dtype=float)
    return lambda x: np.interp(x, a[:, 0], a[:, 1])


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def smin(*ds, k=0.012):
    """Soft minimum of signed distances: an intersection of regions with rounded corners."""
    d = np.stack(ds)
    m = d.min(axis=0)
    return m - k * np.log(np.exp(-(d - m) / k).sum(axis=0))


def smax(*ds, k=0.012):
    return -smin(*[-d for d in ds], k=k)


class Lines:
    """The designer's lines of one car, as functions of x (metres, +x forward, ground at z = 0)."""

    def __init__(self, c):
        self.c = c
        self.top = curve(c["profile_top"])
        self.sh = curve(c["shoulder"])
        self.bot = curve(c["bottom"])
        self.w = curve(c["half_width"])
        rhw = c["roof_half_width"]
        self.rhw = curve(rhw) if isinstance(rhw, list) else (lambda x, v=rhw: np.full_like(np.asarray(x, float), v))
        cab = c["cabin"]
        xs = [cab["rear_end"], cab["rear_full"], cab["front_full"], cab["front_start"]]
        self.cab = lambda x: np.interp(x, xs, [0.0, 1.0, 1.0, 0.0])
        self.x_nose = max(p[0] for p in c["profile_top"])
        self.x_tail = min(p[0] for p in c["profile_top"])

    def belt(self, x):
        return self.sh(x) + 0.015


def section(L, x):
    """Half cross section at x: K (y, z) points from bottom centre (y = 0) round to top centre."""
    zb, zs, zt, w = float(L.bot(x)), float(L.sh(x)), float(L.top(x)), float(L.w(x))
    c = float(L.cab(x))
    c = c * c * (3 - 2 * c)
    rhw = float(L.rhw(x))
    bi = L.c.get("belt_inset", 0.86)
    lower = [(0.0, zb), (0.50 * w, zb), (0.82 * w, zb + 0.004), (0.945 * w, zb + 0.050),
             (w, zb + 0.55 * (zs - zb)), (0.992 * w, zs - 0.07 * (zs - zb)), (0.955 * w, zs)]
    ys = 0.955 * w
    hood = []
    for f in (0.80, 0.63, 0.46, 0.30, 0.15, 0.0):
        y = f * w
        hood.append((y, zt + (zs - zt) * (y / ys) ** 2))
    zr = max(zt, zs + 0.06)
    gb = (bi * w, zs + 0.015)
    rim = (rhw, zr - 0.035)
    mid = (0.5 * (gb[0] + rim[0]) + 0.025, 0.5 * (gb[1] + rim[1]))
    cabin = [gb, mid, rim, (0.62 * rhw, zr - 0.010), (0.30 * rhw, zr - 0.002), (0.0, zr)]
    upper = [((1 - c) * a[0] + c * b[0], (1 - c) * a[1] + c * b[1]) for a, b in zip(hood, cabin)]
    return lower + upper


def stations(L, n=72):
    """Station x positions, denser at the nose and tail where the shape turns fastest."""
    t = np.linspace(0, 1, n)
    t = 0.5 - 0.5 * np.cos(np.pi * t)   # cosine spacing
    t = 0.55 * t + 0.45 * np.linspace(0, 1, n)
    return L.x_tail + (L.x_nose - L.x_tail) * t


def body_mesh(L, name="Car_Shell"):
    xs = stations(L)
    rings = []
    for x in xs:
        half = section(L, x)
        ring = [(x, y, z) for y, z in half] + [(x, -y, z) for y, z in half[-2:0:-1]]
        rings.append(ring)
    R = len(rings[0])

    def cap(ring, sign):
        # two inset rings, then a fan centre, so the nose and tail roll round instead of ending flat
        out = []
        cz = np.mean([p[2] for p in ring])
        for s, dx in ((0.80, 0.030), (0.45, 0.046)):
            out.append([(p[0] + sign * dx, p[1] * s, cz + (p[2] - cz) * s) for p in ring])
        return out

    tail_caps = cap(rings[0], -1)[::-1]
    nose_caps = cap(rings[-1], +1)
    allrings = tail_caps + rings + nose_caps
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in r] for r in allrings]
    for a, b in zip(vs[:-1], vs[1:]):
        for i in range(R):
            j = (i + 1) % R
            bm.faces.new((a[i], a[j], b[j], b[i]))
    for ring, flip in ((vs[0], True), (vs[-1], False)):
        f = bm.faces.new(ring[::-1] if flip else ring)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # crease the shoulder line on both sides (base ring index SHOULDER and R - SHOULDER)
    cl = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    first = len(tail_caps)
    for k in (SHOULDER, R - SHOULDER):
        for a, b in zip(vs[first:first + len(rings)][:-1], vs[first:first + len(rings)][1:]):
            e = bm.edges.get((a[k], b[k]))
            if e:
                e[cl] = 0.75
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    return ob


def apply_mods(ob):
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    for m in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)


def subdivide(ob, levels=3):
    m = ob.modifiers.new("smooth", "SUBSURF")
    m.levels = m.render_levels = levels
    m.use_creases = True
    apply_mods(ob)


def cut_arches(ob, spec, liner_mat):
    """Wheel wells: a cylinder per wheel, its faces left as the black liner."""
    r = spec["tyre_d"] / 2
    gap = spec.get("arch_gap", 0.035)
    cutters = []
    for ax, tr in ((spec["WB"] / 2, spec["track_f"]), (-spec["WB"] / 2, spec["track_r"])):
        for side in (1, -1):
            bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=r + gap, depth=0.62,
                                                location=(ax, side * (tr / 2 + 0.24), r),
                                                rotation=(math.pi / 2, 0, 0))
            cu = bpy.context.active_object
            cu.data.materials.append(liner_mat)
            cutters.append(cu)
    bpy.ops.object.select_all(action="DESELECT")
    for cu in cutters[1:]:
        cu.select_set(True)
    cutters[0].select_set(True)
    bpy.context.view_layer.objects.active = cutters[0]
    bpy.ops.object.join()
    cutter = cutters[0]
    m = ob.modifiers.new("arches", "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.solver = "EXACT"
    m.object = cutter
    m.material_mode = "TRANSFER"
    apply_mods(ob)
    bpy.data.objects.remove(cutter, do_unlink=True)


# ------------------------------------------------------------------ fields drawn by the body shader

def fields(ob, L):
    c = L.c
    me = ob.data
    n = len(me.vertices)
    P = np.empty(n * 3)
    me.vertices.foreach_get("co", P)
    P = P.reshape(n, 3)
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    ay = np.abs(y)
    zs, zt, zb, w, rhw = L.sh(x), L.top(x), L.bot(x), L.w(x), L.rhw(x)
    belt = L.belt(x)
    win = c["windows"]
    zr = np.maximum(zt, zs + 0.06)

    def line_d(p0, p1, toward):
        """Signed distance to the side-view line p0-p1, positive on the side of point `toward`."""
        p0, p1 = np.array(p0), np.array(p1)
        d = p1 - p0
        nrm = np.array([-d[1], d[0]]) / np.linalg.norm(d)
        if np.dot(np.array(toward) - p0, nrm) < 0:
            nrm = -nrm
        return (x - p0[0]) * nrm[0] + (z - p0[1]) * nrm[1]

    def zr_at(xx):
        return max(float(L.top(xx)), float(L.sh(xx)) + 0.06)

    a0 = (win["a_base"], float(L.belt(win["a_base"])) + win["belt_margin"])
    a1 = (win["a_top"], zr_at(win["a_top"]) - 0.035 - win["roof_margin"])
    c0 = (win["c_base"], float(L.belt(win["c_base"])) + win["belt_margin"])
    c1 = (win["c_top"], zr_at(win["c_top"]) - 0.035 - win["roof_margin"])
    mid = (0.5 * (win["a_top"] + win["c_top"]), 0.5 * (a0[1] + a1[1]))
    side = smin(z - (belt + win["belt_margin"]),
                (zr - 0.035 - win["roof_margin"]) - z,
                line_d(a0, a1, mid), line_d(c0, c1, mid),
                ay - (rhw + 0.035), k=0.014)
    ws = c["windscreen"]
    wsd = smin(ws["base"] - x, x - ws["top"], (rhw - ws["side_margin"]) - ay, z - (belt + 0.04), k=0.03)
    bl = c["backlight"]
    bld = smin(bl["top"] - x, x - bl["base"], (rhw - bl["side_margin"]) - ay, k=0.03)
    glass = smax(side, wsd, bld, k=0.004)

    hl = c["headlight"]
    head = smin(x - hl["x0"], ay - hl["y_in"], z - (zs - hl["z_lo"]), (zs - hl["z_hi"]) - z,
                2.0 * (x - (hl["x0"] + 0.02)) + (ay - hl["y_in"]) * 0.0 + 0.0 * z, k=0.018)
    tl = c["taillight"]
    tail = smin(tl["x0"] - x, z - (zs - tl["z_lo"]), (zs - tl["z_hi"]) - z, k=0.012)

    # black plastic: front intake, corner intakes, rear diffuser, door handle slot
    grille = smin(x - 2.02, z - (zb + 0.05), (zb + 0.215) - z, 0.50 - ay, k=0.02)
    corner = smin(x - 2.00, z - (zb + 0.06), (zb + 0.19) - z, ay - 0.56, 0.76 - ay, k=0.02)
    diff = smin(-2.06 - x, (zb + 0.17) - z, 0.74 - ay, k=0.02)
    dr = c["doors"]
    handle = smin(x - (dr["rear"] + 0.07), (dr["rear"] + 0.23) - x, z - (belt - 0.095), (belt - 0.072) - z,
                  ay - 0.6 * w, k=0.008)
    rocker = smin(z - (zb + 0.012), (zb + 0.075) - z, x - (-1.28 + 0.42), (1.28 - 0.42) - x, ay - 0.6 * w, k=0.02)
    gill = smin(x - 0.86, 1.00 - x, z - (zb + 0.20), (zb + 0.34) - z, ay - 0.6 * w,
                0.02 - np.abs(np.mod(x - 0.86, 0.045) - 0.0225) * 0.0 + (0.016 - np.abs(np.mod(x - 0.86, 0.045) - 0.0225)), k=0.004)
    black = smax(grille, corner, diff, handle, rocker, gill, k=0.004)

    sidew = smoothstep(0.55, 0.70, ay / np.maximum(w, 1e-3))
    topw = 1.0 - smoothstep(0.70, 0.80, ay / np.maximum(w, 1e-3))
    bm_ = dr.get("bottom_margin", 0.06)
    in_door_z = smoothstep(zb + bm_ - 0.01, zb + bm_ + 0.005, z) * (1 - smoothstep(belt - 0.005, belt + 0.01, z))
    in_door_x = smoothstep(dr["rear"] - 0.02, dr["rear"], x) * (1 - smoothstep(dr["front"], dr["front"] + 0.02, x))
    seams = {
        "seam_df": (x - (dr["front"] + 0.05 * (z - 0.5)), sidew * in_door_z),
        "seam_dr": (x - (dr["rear"] - 0.06 * (z - 0.5)), sidew * in_door_z),
        "seam_db": (z - (zb + bm_), sidew * in_door_x),
        "seam_hf": (x - 1.98, topw * smoothstep(zs - 0.05, zs - 0.02, z)),
        "seam_hs": (ay - 0.72 * w, smoothstep(c["hood_seam"], c["hood_seam"] + 0.02, x) * (1 - smoothstep(1.97, 1.99, x)) * smoothstep(zs - 0.04, zs - 0.01, z)),
        "seam_tf": (x - c["trunk_seam"], topw * smoothstep(zs - 0.03, zs - 0.0, z)),
        "seam_ts": (ay - 0.76 * w, (1 - smoothstep(c["trunk_seam"] - 0.02, c["trunk_seam"], x)) * smoothstep(-2.12, -2.10, x) * smoothstep(zs - 0.03, zs, z)),
        "seam_fuel": (np.sqrt((x + 1.50) ** 2 + (z - (zs - 0.10)) ** 2) - 0.065, (y < 0) * sidew),
    }
    out = {"glass": glass, "head": head, "tail": tail, "black": black}
    for k_, (f, reg) in seams.items():
        out[k_] = f
        out[k_ + "_w"] = reg
    for name, v in out.items():
        a = me.attributes.get(name) or me.attributes.new(name, "FLOAT", "POINT")
        a.data.foreach_set("value", np.asarray(v, dtype=np.float32))
    return out


# ------------------------------------------------------------------ shaders

class NT:
    def __init__(self, mat):
        mat.use_nodes = True
        self.t = mat.node_tree
        self.n = self.t.nodes
        self.l = self.t.links
        for nd in list(self.n):
            self.n.remove(nd)

    def new(self, kind, **kw):
        nd = self.n.new(kind)
        for k, v in kw.items():
            if hasattr(nd, k):
                setattr(nd, k, v)
        return nd

    def link(self, a, b):
        self.l.new(a, b)

    def val(self, v):
        nd = self.new("ShaderNodeValue")
        nd.outputs[0].default_value = v
        return nd.outputs[0]

    def math(self, op, a, b=None, clamp=False):
        nd = self.new("ShaderNodeMath", operation=op)
        nd.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                nd.inputs[i].default_value = v
            else:
                self.link(v, nd.inputs[i])
        return nd.outputs[0]

    def attr(self, name):
        return self.new("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name).outputs["Fac"]

    def step(self, v, lo, hi):
        nd = self.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        self.link(v, nd.inputs["Value"])
        nd.inputs["From Min"].default_value = lo
        nd.inputs["From Max"].default_value = hi
        return nd.outputs["Result"]

    def mix_shader(self, fac, a, b):
        nd = self.new("ShaderNodeMixShader")
        self.link(fac, nd.inputs[0])
        self.link(a, nd.inputs[1])
        self.link(b, nd.inputs[2])
        return nd.outputs[0]

    def mixc(self, fac, a, b):
        nd = self.new("ShaderNodeMix", data_type="RGBA")
        for i, v in ((0, fac), (6, a), (7, b)):
            if isinstance(v, tuple):
                nd.inputs[i].default_value = v
            elif isinstance(v, (int, float)):
                nd.inputs[i].default_value = v
            else:
                self.link(v, nd.inputs[i])
        return nd.outputs[2]

    def mixf(self, fac, a, b):
        nd = self.new("ShaderNodeMix", data_type="FLOAT")
        for i, v in ((0, fac), (2, a), (3, b)):
            if isinstance(v, (int, float)):
                nd.inputs[i].default_value = v
            else:
                self.link(v, nd.inputs[i])
        return nd.outputs[0]

    def bsdf(self, **kw):
        nd = self.new("ShaderNodeBsdfPrincipled")
        for k, v in kw.items():
            key = k.replace("_", " ")
            if isinstance(v, (int, float, tuple)):
                nd.inputs[key].default_value = v
            else:
                self.link(v, nd.inputs[key])
        return nd


def body_material(spec):
    """One Principled BSDF for the whole shell; the regions only change its inputs.

    (Mixing a separate BSDF per region went past Cycles' 64-closure limit: parts of the shader were
    silently dropped. Driving one BSDF's inputs by the masks keeps it to a handful of closures.)"""
    mat = bpy.data.materials.new("OBE_Car_Body")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    tc = t.new("ShaderNodeTexCoord")
    m = {}
    m["black"] = t.step(t.attr("black"), -0.0015, 0.0015)
    gl = t.attr("glass")
    m["trim"] = t.step(gl, -0.020, -0.017)
    m["glass"] = t.step(gl, -0.0015, 0.0015)
    hd = t.attr("head")
    m["head"] = t.step(hd, -0.0015, 0.0015)
    td = t.attr("tail")
    m["tail"] = t.step(td, -0.0015, 0.0015)
    other = None
    for k in ("black", "trim", "glass", "head", "tail"):
        other = m[k] if other is None else t.math("MAXIMUM", other, m[k])
    paintness = t.math("SUBTRACT", 1.0, other)

    # metallic flake: tiny Voronoi cells tilt the base normal (the clear coat's normal stays smooth)
    vor = t.new("ShaderNodeTexVoronoi", feature="F1")
    vor.inputs["Scale"].default_value = 2600.0
    t.link(tc.outputs["Object"], vor.inputs["Vector"])
    flake_n = t.new("ShaderNodeBump")
    t.link(t.math("MULTIPLY", paintness, 0.08), flake_n.inputs["Strength"])
    t.link(vor.outputs["Distance"], flake_n.inputs["Height"])
    flake_col = t.mixc(vor.outputs["Distance"], srgb(spec["paint"]), srgb(spec.get("paint_flake", spec["paint"])))
    flake_col = t.mixc(0.80, flake_col, srgb(spec["paint"]))

    # panel seams: grooves where a seam field crosses zero inside its region
    groove = None
    for nm in ("seam_df", "seam_dr", "seam_db", "seam_hf", "seam_hs", "seam_tf", "seam_ts", "seam_fuel"):
        ab = t.math("ABSOLUTE", t.attr(nm))
        g = t.math("SUBTRACT", 1.0, t.step(ab, 0.0005, 0.0016))
        g = t.math("MULTIPLY", g, t.attr(nm + "_w"))
        groove = g if groove is None else t.math("MAXIMUM", groove, g)
    groove = t.math("MULTIPLY", groove, paintness)
    groove_bump = t.new("ShaderNodeBump")
    groove_bump.inputs["Strength"].default_value = 0.6
    groove_bump.inputs["Distance"].default_value = 0.002
    t.link(t.math("SUBTRACT", 1.0, groove), groove_bump.inputs["Height"])
    t.link(flake_n.outputs["Normal"], groove_bump.inputs["Normal"])

    # black plastic: honeycomb in the intakes
    hc = t.new("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
    hc.inputs["Scale"].default_value = 70.0
    t.link(tc.outputs["Object"], hc.inputs["Vector"])
    holes = t.step(hc.outputs["Distance"], 0.03, 0.06)
    plastic_col = t.mixc(holes, (0.0005, 0.0005, 0.0005, 1), (0.012, 0.012, 0.013, 1))

    col = t.mixc(groove, flake_col, (0.004, 0.004, 0.005, 1))
    bright = spec.get("dlo_trim") == "bright"   # step 60: polished window surrounds so the windows read
    trim_col = (0.62, 0.63, 0.65, 1) if bright else (0.006, 0.006, 0.007, 1)
    for k, c in (("black", plastic_col), ("trim", trim_col), ("glass", (0.004, 0.006, 0.008, 1)),
                 ("head", (0.55, 0.56, 0.58, 1)), ("tail", (0.10, 0.0, 0.002, 1))):
        col = t.mixc(m[k], col, c)
    met, rough, coat = t.val(0.55), t.val(spec.get("paint_roughness", 0.34)), t.math("SUBTRACT", 1.0, t.math("MULTIPLY", groove, 0.9))
    for k, (mv, rv, cv) in (("black", (0.0, 0.45, 0.0)), ("trim", (1.0, 0.16, 0.0) if bright else (0.0, 0.12, 0.6)), ("glass", (0.0, 0.015, 0.0)),
                            ("head", (1.0, 0.12, 1.0)), ("tail", (0.0, 0.08, 1.0))):
        met = t.mixf(m[k], met, mv)
        rough = t.mixf(m[k], rough, rv)
        coat = t.mixf(m[k], coat, cv)

    # lights: a thin LED ring just inside the headlight edge (OBE_drl), a bright bar along the middle of
    # the tail lights (OBE_brake lifts it under braking)
    ring = t.math("MULTIPLY", t.step(hd, 0.006, 0.008), t.math("SUBTRACT", 1.0, t.step(hd, 0.011, 0.013)))
    drl = t.new("ShaderNodeValue")
    drl.name = drl.label = "OBE_drl"
    drl.outputs[0].default_value = 6.0
    brake = t.new("ShaderNodeValue")
    brake.name = brake.label = "OBE_brake"
    brake.outputs[0].default_value = 1.0
    bar = t.step(td, 0.008, 0.012)
    e_head = t.math("MULTIPLY", t.math("MULTIPLY", ring, drl.outputs[0]), m["head"])
    e_tail = t.math("MULTIPLY", t.math("MULTIPLY", t.math("ADD", t.math("MULTIPLY", bar, 3.0), 0.25), brake.outputs[0]), m["tail"])
    e_col = t.mixc(m["tail"], (1.0, 0.95, 0.88, 1), (1.0, 0.02, 0.01, 1))
    b = t.bsdf(Base_Color=col, Metallic=met, Roughness=rough, Coat_Weight=coat,
               Coat_Roughness=spec.get("coat_roughness", 0.025), Coat_IOR=1.5,
               Emission_Color=e_col, Emission_Strength=t.math("ADD", e_head, e_tail))
    t.link(groove_bump.outputs["Normal"], b.inputs["Normal"])
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def paint_material(spec):
    """The body colour for separate parts (mirror housings, fin) that carry no region fields."""
    mat = bpy.data.materials.new("OBE_Car_Paint")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    b = t.bsdf(Base_Color=srgb(spec["paint"]), Metallic=0.55, Roughness=spec.get("paint_roughness", 0.34), Coat_Weight=1.0,
               Coat_Roughness=spec.get("coat_roughness", 0.025))
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def simple_mat(name, col, rough, metal=0.0, coat=0.0, emit=None):
    mat = bpy.data.materials.new(name)
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    b = t.bsdf(Base_Color=col, Roughness=rough, Metallic=metal, Coat_Weight=coat)
    if emit:
        b.inputs["Emission Color"].default_value = emit[0]
        b.inputs["Emission Strength"].default_value = emit[1]
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def tyre_material():
    """Rubber: a satin sidewall, a rougher tread with three grooves and angled sipes (object space,
    the tyre's axle on local y)."""
    mat = bpy.data.materials.new("OBE_Car_Tyre")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    tc = t.new("ShaderNodeTexCoord")
    sep = t.new("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Object"], sep.inputs[0])
    r = t.math("SQRT", t.math("ADD", t.math("MULTIPLY", sep.outputs["X"], sep.outputs["X"]),
                                t.math("MULTIPLY", sep.outputs["Z"], sep.outputs["Z"])))
    tread = t.step(r, 0.305, 0.318)
    yy = t.math("ABSOLUTE", sep.outputs["Y"])
    grooves = None
    for g in (0.0, 0.055):
        d = t.math("ABSOLUTE", t.math("SUBTRACT", yy, g))
        gg = t.math("SUBTRACT", 1.0, t.step(d, 0.006, 0.009))
        grooves = gg if grooves is None else t.math("MAXIMUM", grooves, gg)
    ang = t.math("ARCTAN2", sep.outputs["Z"], sep.outputs["X"])
    sipe = t.math("SINE", t.math("ADD", t.math("MULTIPLY", ang, 90.0), t.math("MULTIPLY", sep.outputs["Y"], 40.0)))
    sipe = t.math("MULTIPLY", t.step(sipe, 0.93, 0.99), t.step(yy, 0.065, 0.075))
    pattern = t.math("MULTIPLY", t.math("MAXIMUM", grooves, sipe), tread)
    col = t.mixc(tread, (0.024, 0.024, 0.025, 1), (0.017, 0.017, 0.017, 1))
    col = t.mixc(pattern, col, (0.004, 0.004, 0.004, 1))
    rough = t.math("ADD", t.math("MULTIPLY", tread, 0.25), 0.55)
    b = t.bsdf(Base_Color=col, Roughness=rough)
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.5
    t.link(t.math("SUBTRACT", 1.0, pattern), bump.inputs["Height"])
    t.link(bump.outputs["Normal"], b.inputs["Normal"])
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def disc_material():
    mat = bpy.data.materials.new("OBE_Car_Disc")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    tc = t.new("ShaderNodeTexCoord")
    sep = t.new("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Object"], sep.inputs[0])
    r = t.math("SQRT", t.math("ADD", t.math("MULTIPLY", sep.outputs["X"], sep.outputs["X"]),
                                t.math("MULTIPLY", sep.outputs["Z"], sep.outputs["Z"])))
    ang = t.math("ARCTAN2", sep.outputs["Z"], sep.outputs["X"])
    hat = t.math("SUBTRACT", 1.0, t.step(r, 0.105, 0.11))
    slots = t.math("SINE", t.math("ADD", t.math("MULTIPLY", ang, 24.0), t.math("MULTIPLY", r, 60.0)))
    slots = t.math("MULTIPLY", t.step(slots, 0.96, 0.99), t.step(r, 0.12, 0.125))
    col = t.mixc(hat, (0.22, 0.22, 0.23, 1), (0.03, 0.03, 0.03, 1))
    col = t.mixc(slots, col, (0.01, 0.01, 0.01, 1))
    b = t.bsdf(Base_Color=col, Metallic=0.9, Roughness=0.35)
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


# ------------------------------------------------------------------ wheels

def lathe(name, profile, segs=96):
    """Spin a (r, y) profile round the local y axis."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rings = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        rings.append([bm.verts.new((r * ca, y, r * sa)) for r, y in profile])
    for i in range(segs):
        a, b = rings[i], rings[(i + 1) % segs]
        for k in range(len(profile) - 1):
            bm.faces.new((a[k], a[k + 1], b[k + 1], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def box_mesh(name, verts8):
    me = bpy.data.meshes.new(name)
    faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    me.from_pydata(verts8, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def wheel(spec, tag, front, mats):
    R = spec["tyre_d"] / 2
    tw = spec["tyre_w_f"] if front else spec["tyre_w_r"]
    rr = spec["rim_d"] / 2
    h = tw / 2
    # tyre: bead, sidewall bulge, shoulder, flat tread (outer face at +y)
    prof = [(rr + 0.008, -h * 0.86), (rr + 0.035, -h * 0.97), (R - 0.050, -h * 1.0), (R - 0.016, -h * 0.94),
            (R - 0.002, -h * 0.80), (R, -h * 0.55), (R, 0.0), (R, h * 0.55), (R - 0.002, h * 0.80),
            (R - 0.016, h * 0.94), (R - 0.050, h * 1.0), (rr + 0.035, h * 0.97), (rr + 0.008, h * 0.86)]
    tyre = lathe(f"Car_Tyre_{tag}", prof)
    tyre.data.materials.append(mats["tyre"])
    # rim barrel with a polished lip on the outer face
    barrel = lathe(f"Car_Rim_{tag}", [(rr - 0.03, -h * 0.80), (rr + 0.004, -h * 0.84), (rr + 0.004, -h * 0.60),
                                      (rr - 0.012, -h * 0.40), (rr - 0.012, h * 0.55), (rr + 0.006, h * 0.78),
                                      (rr + 0.012, h * 0.88), (rr - 0.006, h * 0.90), (rr - 0.020, h * 0.80)])
    barrel.data.materials.append(mats["rim"])
    parts = [tyre, barrel]
    # split spokes: concave, from the hub (dished in) to the lip
    n = spec.get("spokes", 5)
    for i in range(n):
        base = 2 * math.pi * i / n
        for off in (-0.10, 0.10):
            a = base + off
            ca, sa = math.cos(a), math.sin(a)
            px, pz = -sa, ca          # across the spoke
            r0, r1 = 0.075, rr - 0.016
            w0, w1 = 0.017, 0.011
            y0o, y1o = h * 0.30, h * 0.80   # outer face: hub dished in, lip flush
            y0i, y1i = y0o - 0.045, y1o - 0.03
            v = []
            for (r_, w_, yo, yi) in ((r0, w0, y0o, y0i), (r1, w1, y1o, y1i)):
                cx, cz = r_ * ca, r_ * sa
                v.append([(cx - px * w_, yi, cz - pz * w_), (cx + px * w_, yi, cz + pz * w_),
                          (cx + px * w_, yo, cz + pz * w_), (cx - px * w_, yo, cz - pz * w_)])
            verts = v[0] + v[1]
            ob = box_mesh(f"Car_Spoke_{tag}_{i}_{off:+.1f}", [verts[0], verts[1], verts[2], verts[3],
                                                               verts[4], verts[5], verts[6], verts[7]])
            ob.data.materials.append(mats["rim"])
            bev = ob.modifiers.new("bevel", "BEVEL")
            bev.width = 0.004
            bev.segments = 2
            parts.append(ob)
    hub = lathe(f"Car_Hub_{tag}", [(0.0, h * 0.36), (0.032, h * 0.36), (0.036, h * 0.33), (0.082, h * 0.28),
                                   (0.086, h * 0.10), (0.06, -h * 0.2)], segs=48)
    hub.data.materials.append(mats["rim"])
    parts.append(hub)
    cap = lathe(f"Car_Cap_{tag}", [(0.0, h * 0.375), (0.030, h * 0.372), (0.031, h * 0.35)], segs=48)
    cap.data.materials.append(mats["chrome"])
    parts.append(cap)
    for i in range(5):
        a = 2 * math.pi * (i + 0.5) / 5
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.009, depth=0.02,
                                            location=(0.055 * math.cos(a), h * 0.33, 0.055 * math.sin(a)),
                                            rotation=(math.pi / 2, 0, 0))
        nut = bpy.context.active_object
        nut.name = f"Car_Nut_{tag}_{i}"
        nut.data.materials.append(mats["chrome"])
        parts.append(nut)
    disc = lathe(f"Car_Disc_{tag}", [(0.06, -h * 0.05), (0.178, -h * 0.05), (0.178, -h * 0.30), (0.06, -h * 0.30)])
    disc.data.materials.append(mats["disc"])
    parts.append(disc)
    # caliper: a curved block over the disc's rim, behind the axle top (does not spin)
    cal = lathe(f"Car_Caliper_{tag}", [(0.135, -h * 0.40), (0.195, -h * 0.40), (0.198, h * 0.06), (0.135, h * 0.06)], segs=12)
    me = cal.data
    for v in me.vertices:   # keep a 70 degree arc: squeeze the lathe's angles into 100..170 deg
        a = math.atan2(v.co.z, v.co.x)
        rr_ = math.hypot(v.co.x, v.co.z)
        a2 = math.radians(100) + (a + math.pi) / (2 * math.pi) * math.radians(70)
        v.co.x, v.co.z = rr_ * math.cos(a2), rr_ * math.sin(a2)
    cal.data.materials.append(mats["caliper"])
    if not front:   # rear calipers sit ahead of the axle
        for v in me.vertices:
            v.co.x = -v.co.x
    return parts, cal


# ------------------------------------------------------------------ assembly

def empty(name, parent=None, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.3
    bpy.context.scene.collection.objects.link(e)
    e.location = loc
    if parent:
        e.parent = parent
    return e


def join(objs, name):
    for o in objs:
        for m in list(o.modifiers):
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = name
    return ob


def ellipsoid(name, loc, size, segs=32):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=segs // 2, radius=1.0, location=loc)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.ops.object.shade_smooth()
    return ob


def build(plan):
    spec = plan["car"]
    L = Lines(spec)
    mats = {
        "body": body_material(spec),
        "paint": paint_material(spec),
        "liner": simple_mat("OBE_Car_Liner", (0.008, 0.008, 0.008, 1), 0.8),
        "tyre": tyre_material(),
        "rim": simple_mat("OBE_Car_Rim", srgb(spec.get("rim", "#2e3034")), 0.22, metal=1.0, coat=0.4),
        "chrome": simple_mat("OBE_Car_Chrome", (0.85, 0.85, 0.86, 1), 0.06, metal=1.0),
        "disc": disc_material(),
        "caliper": simple_mat("OBE_Car_Caliper", srgb(spec.get("caliper", "#c8a018")), 0.3, coat=0.8),
        "trim": simple_mat("OBE_Car_Trim", (0.006, 0.006, 0.007, 1), 0.3),
        "mirror": simple_mat("OBE_Car_MirrorGlass", (0.9, 0.9, 0.9, 1), 0.02, metal=1.0),
    }
    root = empty("Car")
    body = empty("Car_Body", root, (0, 0, 0))   # roll and pitch pivot (the animator moves it up to the CG)
    shell = body_mesh(L)
    shell.data.materials.append(mats["body"])
    subdivide(shell, plan.get("subdiv", 3))
    cut_arches(shell, spec, mats["liner"])
    fields(shell, L)
    shell.parent = body

    # mirrors on the door, ahead of the side glass
    w = float(L.w(spec["windows"]["a_base"] - 0.08))
    zbelt = float(L.belt(spec["windows"]["a_base"]))
    extras = []
    for s in (1, -1):
        hous = ellipsoid(f"Car_Mirror_{s}", (spec["windows"]["a_base"] - 0.10, s * (w + 0.055), zbelt + 0.075), (0.07, 0.085, 0.048))
        hous.data.materials.append(mats["paint"])
        glassm = ellipsoid(f"Car_MirrorGlass_{s}", (spec["windows"]["a_base"] - 0.14, s * (w + 0.06), zbelt + 0.075), (0.035, 0.075, 0.038))
        glassm.data.materials.append(mats["mirror"])
        bpy.ops.mesh.primitive_cube_add(size=1, location=(spec["windows"]["a_base"] - 0.08, s * (w - 0.01), zbelt + 0.035))
        stalk = bpy.context.active_object
        stalk.scale = (0.05, 0.05, 0.016)
        stalk.data.materials.append(mats["trim"])
        extras += [hous, glassm, stalk]
    # exhausts in the diffuser
    zb_tail = float(L.bot(L.x_tail + 0.05))
    for s in (1, -1):
        tip = lathe(f"Car_Exhaust_{s}", [(0.040, -0.12), (0.046, -0.12), (0.046, 0.0), (0.041, 0.004), (0.036, -0.03)], segs=40)
        tip.rotation_euler = (0, 0, math.pi / 2)
        tip.location = (L.x_tail + 0.06, s * 0.36, zb_tail + 0.07)
        tip.data.materials.append(mats["chrome"])
        extras.append(tip)
    # front splitter and a small roof fin
    x0 = L.x_nose
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x0 - 0.18, 0, float(L.bot(x0 - 0.15)) - 0.012))
    spl = bpy.context.active_object
    spl.scale = (0.40, 1.42, 0.012)
    spl.data.materials.append(mats["trim"])
    bev = spl.modifiers.new("bevel", "BEVEL")
    bev.width = 0.01
    extras.append(spl)
    fin = ellipsoid("Car_RoofFin", (-0.62, 0, float(L.top(-0.62)) + 0.01), (0.085, 0.022, 0.035))
    fin.data.materials.append(mats["paint"])
    extras.append(fin)
    for e in extras:
        e.parent = body

    # wheels: hub (suspension) > steer (front only) > spin
    R = spec["tyre_d"] / 2
    wheels = {}
    for tag, ax, tr, front in (("FL", spec["WB"] / 2, spec["track_f"], True), ("FR", spec["WB"] / 2, spec["track_f"], True),
                               ("RL", -spec["WB"] / 2, spec["track_r"], False), ("RR", -spec["WB"] / 2, spec["track_r"], False)):
        side = 1 if tag.endswith("L") else -1
        hub = empty(f"Wheel_{tag}", root, (ax, side * tr / 2, R))
        steer = empty(f"Wheel_{tag}_Steer", hub)
        spin = empty(f"Wheel_{tag}_Spin", steer)
        parts, cal = wheel(spec, tag, front, mats)
        spinning = join(parts, f"Car_Wheel_{tag}")
        for ob in (spinning, cal):
            if side < 0:   # mirror so the face looks outward
                ob.scale = (1, -1, 1)
                bpy.context.view_layer.objects.active = ob
                bpy.ops.object.select_all(action="DESELECT")
                ob.select_set(True)
                bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        spinning.parent = spin
        cal.parent = steer
        wheels[tag] = {"hub": hub, "steer": steer, "spin": spin}
    for ob in bpy.data.objects:
        if ob.type == "MESH" and ob.name.startswith("Car"):
            ob["obe_car"] = 1
    return root, shell, wheels, L


def clean_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    plan = load(argv[0])
    out = argv[argv.index("--out") + 1] if "--out" in argv else "car.blend"
    clean_scene()
    build(plan)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out))
    print("saved", out)


if __name__ == "__main__":
    main()
