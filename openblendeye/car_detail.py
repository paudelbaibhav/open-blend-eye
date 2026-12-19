"""Car detail pass (build log step 60): turn the one-shell car into a car made of real parts.

openblendeye/car.py builds the body as one lofted shell and *draws* the glass, panel seams and lights with
signed-distance fields in one shader. That reads well from far away but not close up: no real door gaps,
flat black glass with nothing behind it, a headlight that is a painted strip. This pass keeps the shell
(its lines are the design) and cuts it into the parts a real car has, using the same fields:

1. panels: thin cutters along the door, bonnet and boot seams split the shell; each door, the bonnet and
   the boot become their own objects with a real gap between them and the body.
2. thickness: every panel gets a sheet-metal thickness; the inside face is the cabin trim, the cut edges
   are the dark door jambs, so a gap reads as a gap and the cabin is closed.
3. glass: the window openings are cut out and real glass (4 mm, slight tint, black ceramic border) is set
   into them, so the cabin can be seen through it.
4. lights: the lamp regions are pressed in to make a housing (chrome reflector, a projector lens, an LED
   ring that still answers OBE_drl / OBE_brake) under a thick clear or red lens.
5. small parts: flush door handles, wipers, a cabin (two bucket seats, dashboard, steering wheel,
   console), and his marker line: one rough hand-drawn line flowing all round the body.

    python -m openblendeye.car_detail plans/car_v3.json --out car.blend   (builds car.py's car, then this)

Every step is checked with car_look (contact sheet) and car_eye; see skills/car-realism/SKILL.md.
"""

import json
import math
import os
import random
import sys

import bpy  # noqa: I001
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from openblendeye.car import NT, srgb, simple_mat, apply_mods  # noqa: E402

GAP = 0.0045        # panel gap, metres (real cars: 3.5 to 5 mm)
SHEET = 0.009       # panel thickness as seen in the gap (sheet plus the inner skin)


# ------------------------------------------------------------------ helpers

def _link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _mesh_obj(name, verts, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    return _link(bpy.data.objects.new(name, me))


def _slab(path, zlo, zhi, thick):
    """A thin wall standing on a side-view-free path of (x, y) points, from zlo(i) to zhi(i)."""
    vs, fs = [], []
    n = len(path)
    pts = [Vector((x, y, 0)) for x, y in path]
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        nrm = Vector((-t.y, t.x, 0)) * (thick / 2)
        for s in (-1, 1):
            for z in (zlo[i], zhi[i]):
                vs.append(p + nrm * s + Vector((0, 0, z)))
    for i in range(n - 1):
        a, b = 4 * i, 4 * (i + 1)
        # verts per station: (-lo, -hi, +lo, +hi)
        fs += [(a + 0, a + 1, b + 1, b + 0), (a + 2, b + 2, b + 3, a + 3),
               (a + 1, a + 3, b + 3, b + 1), (a + 0, b + 0, b + 2, a + 2)]
    fs += [(0, 2, 3, 1), (4 * (n - 1), 4 * (n - 1) + 1, 4 * (n - 1) + 3, 4 * (n - 1) + 2)]
    return vs, fs


def _box(c, half):
    cx, cy, cz = c
    hx, hy, hz = half
    vs = [(cx + sx * hx, cy + sy * hy, cz + sz * hz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    fs = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return vs, fs


def _mat_index(ob, mat):
    for i, s in enumerate(ob.data.materials):
        if s == mat:
            return i
    ob.data.materials.append(mat)
    return len(ob.data.materials) - 1


def _attr(me, name):
    a = me.attributes.get(name)
    if a is None:
        return None
    v = np.empty(len(me.vertices), np.float32)
    a.data.foreach_get("value", v)
    return v


def _select_only(obs, active=None):
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or obs[0]


# ------------------------------------------------------------------ materials

def materials(spec):
    m = {}
    # glass: clear with a faint green-grey tint, black ceramic frit near its edge (from the glass field)
    g = bpy.data.materials.new("OBE_Car_Glass")
    t = NT(g)
    out = t.new("ShaderNodeOutputMaterial")
    frit = t.math("SUBTRACT", 1.0, t.step(t.attr("glass"), -0.0115, -0.0085))
    dots = t.new("ShaderNodeTexVoronoi", feature="F1")
    dots.inputs["Scale"].default_value = 260.0
    tc = t.new("ShaderNodeTexCoord")
    t.link(tc.outputs["Object"], dots.inputs["Vector"])
    fade = t.math("MULTIPLY", t.step(t.attr("glass"), -0.0085, -0.0045),
                  t.math("SUBTRACT", 1.0, t.step(dots.outputs["Distance"], 0.18, 0.22)))
    frit = t.math("MAXIMUM", t.math("SUBTRACT", frit, 0.0), t.math("MULTIPLY", fade, 0.0))
    tint = spec.get("glass_tint", (0.42, 0.47, 0.48, 1))
    col = t.mixc(frit, tint, (0.004, 0.004, 0.004, 1))
    b = t.bsdf(Base_Color=col, Roughness=0.0, IOR=1.52,
               Transmission_Weight=t.math("SUBTRACT", 1.0, frit), Coat_Weight=0.0)
    t.link(b.outputs[0], out.inputs["Surface"])
    m["glass"] = g
    m["interior"] = simple_mat("OBE_Car_Interior", (0.012, 0.012, 0.013, 1), 0.75)
    m["jamb"] = simple_mat("OBE_Car_Jamb", srgb(spec["paint"])[:3] + (1,), 0.45, metal=0.3)
    m["jamb"].diffuse_color = (0.05, 0.05, 0.05, 1)
    # jambs are painted body colour but in shadow; keep the paint but darker so the gap reads as depth
    jt = m["jamb"].node_tree.nodes["Principled BSDF"]
    c = srgb(spec["paint"])
    jt.inputs["Base Color"].default_value = (c[0] * 0.35, c[1] * 0.35, c[2] * 0.35, 1)
    m["seal"] = simple_mat("OBE_Car_Seal", (0.006, 0.006, 0.006, 1), 0.85)
    m["leather"] = leather_mat(spec)
    m["dash"] = simple_mat("OBE_Car_Dash", (0.010, 0.010, 0.011, 1), 0.55)
    m["alcantara"] = simple_mat("OBE_Car_Alcantara", (0.018, 0.018, 0.019, 1), 0.95)
    m["handle"] = simple_mat("OBE_Car_Handle", (0.75, 0.76, 0.78, 1), 0.18, metal=1.0)
    m["wiper"] = simple_mat("OBE_Car_Wiper", (0.008, 0.008, 0.008, 1), 0.5)
    m["reflector"] = simple_mat("OBE_Car_Reflector", (0.9, 0.9, 0.92, 1), 0.08, metal=1.0)
    m["lamp_dark"] = simple_mat("OBE_Car_LampDark", (0.02, 0.02, 0.022, 1), 0.25, metal=0.6)
    m["lens"] = lens_mat("OBE_Car_Lens", (0.96, 0.97, 0.98, 1), 0.0)
    m["lens_red"] = lens_mat("OBE_Car_LensRed", (0.75, 0.02, 0.015, 1), 0.02)
    m["led"] = led_mat("OBE_Car_LED", (1.0, 0.97, 0.92, 1), "OBE_drl", 6.0)
    m["led_red"] = led_mat("OBE_Car_LEDRed", (1.0, 0.03, 0.01, 1), "OBE_brake", 1.0, base=0.6)
    m["marker"] = marker_mat(spec)
    return m


def lens_mat(name, col, rough):
    mat = bpy.data.materials.new(name)
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    b = t.bsdf(Base_Color=col, Roughness=rough, IOR=1.49, Transmission_Weight=1.0, Coat_Weight=0.0)
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def lens_cut(lens_m, field):
    """The lens copy is a little bigger than the lamp; outside the lamp's field it is invisible, so its
    outline is the field's smooth edge, not the mesh's stair-stepped one."""
    mat = lens_m.copy()
    mat.name = lens_m.name + "_" + field
    t = NT.__new__(NT)
    t.t, t.n, t.l = mat.node_tree, mat.node_tree.nodes, mat.node_tree.links
    out = next(n for n in t.n if n.type == "OUTPUT_MATERIAL")
    bsdf = next(n for n in t.n if n.type == "BSDF_PRINCIPLED")
    tr = t.new("ShaderNodeBsdfTransparent")
    inside = t.step(t.attr(field), -0.0012, -0.0002)
    t.link(t.mix_shader(inside, tr.outputs[0], bsdf.outputs[0]), out.inputs["Surface"])
    return mat


def led_mat(name, col, value_name, value, base=0.0):
    """Emissive strip; its strength comes from a value node named like car.py's (drift.py keys OBE_brake)."""
    mat = bpy.data.materials.new(name)
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    v = t.new("ShaderNodeValue")
    v.name = v.label = value_name
    v.outputs[0].default_value = value
    strength = t.math("MULTIPLY", t.math("ADD", v.outputs[0], base), 4.0 if value_name == "OBE_brake" else 1.0)
    b = t.bsdf(Base_Color=(0.8, 0.8, 0.8, 1), Roughness=0.3, Emission_Color=col, Emission_Strength=strength)
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def leather_mat(spec):
    """Cognac leather: warm, low sheen, fine grain."""
    mat = bpy.data.materials.new("OBE_Car_Leather")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    tc = t.new("ShaderNodeTexCoord")
    nz = t.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 900.0
    t.link(tc.outputs["Object"], nz.inputs["Vector"])
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    t.link(nz.outputs["Fac"], bump.inputs["Height"])
    b = t.bsdf(Base_Color=srgb(spec.get("leather", "#7a3e1d")), Roughness=0.5, Sheen_Weight=0.15)
    t.link(bump.outputs["Normal"], b.inputs["Normal"])
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


def marker_mat(spec):
    """Paint-marker ink on top of the clear coat: opaque, a little less glossy than the paint, uneven."""
    mat = bpy.data.materials.new("OBE_Car_Marker")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    tc = t.new("ShaderNodeTexCoord")
    nz = t.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 140.0
    nz.inputs["Detail"].default_value = 6.0
    t.link(tc.outputs["Object"], nz.inputs["Vector"])
    ink = t.step(nz.outputs["Fac"], 0.30, 0.62)          # thinner ink in streaks, like a drying marker
    col = t.mixc(ink, srgb(spec.get("marker_thin", "#c9cdd2")), srgb(spec.get("marker", "#f3f1ec")))
    b = t.bsdf(Base_Color=col, Roughness=t.mixf(ink, 0.42, 0.28), Coat_Weight=0.0)
    t.link(b.outputs[0], out.inputs["Surface"])
    return mat


# ------------------------------------------------------------------ 1. panels

def seam_planes(L, spec):
    """The panel seams as planes (point, normal) with the region each one bounds.

    Real seams are near-straight lines; a plane per seam gives crisp, even gaps. Each entry:
    (name, point, normal, extent) where extent(c) says whether a face centre c lies on that seam's run."""
    dr = spec["doors"]
    w = lambda x: float(L.w(x))  # noqa: E731
    zs = lambda x: float(L.sh(x))  # noqa: E731
    belt = lambda x: float(L.belt(x))  # noqa: E731
    bm_ = dr.get("bottom_margin", 0.06)
    xf, xr = dr["front"], dr["rear"]
    zlo = float(L.bot(0.0)) + bm_
    ztop_f, ztop_r = belt(xf) + 0.010, belt(xr) + 0.010
    hs = spec.get("hood_seam", 0.88) + 0.02
    ts = spec["trunk_seam"]
    xt = L.x_tail
    P = {}
    # door: front (leans forward at the top), rear (leans back), bottom (flat), top (along the belt)
    P["door_front"] = (Vector((xf, 0, 0.5)), Vector((1, 0, -0.05)).normalized())
    P["door_rear"] = (Vector((xr, 0, 0.5)), Vector((1, 0, 0.06)).normalized())
    P["door_bottom"] = (Vector((0, 0, zlo)), Vector((0, 0, 1)))
    dz = (ztop_f - ztop_r) / (xf - xr)
    P["door_top"] = (Vector((xr, 0, ztop_r)), Vector((-dz, 0, 1)).normalized())
    # bonnet: rear (cowl), front, two sides along 0.72 w
    P["bonnet_rear"] = (Vector((hs, 0, 0)), Vector((1, 0, 0)))
    P["bonnet_front"] = (Vector((1.98, 0, 0)), Vector((1, 0, 0)))
    for s, nm in ((1, "L"), (-1, "R")):
        a, b = Vector((hs, s * 0.72 * w(hs), 0)), Vector((1.98, s * 0.72 * w(1.98), 0))
        d = (b - a).normalized()
        P["bonnet_side_" + nm] = (a, Vector((-d.y, d.x, 0)) * s)
        a, b = Vector((ts, s * 0.76 * w(ts), 0)), Vector((xt + 0.05, s * 0.76 * w(xt + 0.05), 0))
        d = (b - a).normalized()
        P["boot_side_" + nm] = (a, Vector((-d.y, d.x, 0)) * -s)
    P["boot_front"] = (Vector((ts, 0, 0)), Vector((1, 0, 0)))
    P["boot_rear"] = (Vector((0, 0, zs(xt + 0.12) - 0.035)), Vector((0, 0, 1)))
    return P


def split_panels(shell, L, spec):
    """Cut crisp seams into the shell and split it into body, doors, bonnet and boot.

    Each seam plane is bisected into the mesh twice, GAP apart, so every seam has clean straight edges;
    the faces between the pair (only along that seam's run) are removed: that is the gap. Faces are then
    sorted into parts by which side of the seam planes their centre lies."""
    P = seam_planes(L, spec)
    dr = spec["doors"]
    zt = lambda x: max(float(L.top(x)), float(L.sh(x)) + 0.06)  # noqa: E731
    me = shell.data
    bm = bmesh.new()
    bm.from_mesh(me)
    for name, (co, no) in P.items():
        for off in (-GAP / 2, GAP / 2):
            geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co + no * off, plane_no=no, dist=1e-6)
    bm.faces.ensure_lookup_table()

    def d(name, c):
        co, no = P[name]
        return (c - co).dot(no)

    def side_ok(c, s):
        return c.y * s > 0.40

    def in_door(c, s, pad=0.0):
        return (side_ok(c, s) and d("door_front", c) < pad and d("door_rear", c) > -pad
                and d("door_bottom", c) > -pad and d("door_top", c) < pad)

    def in_bonnet(c, pad=0.0):
        return (d("bonnet_rear", c) > -pad and d("bonnet_front", c) < pad and d("bonnet_side_L", c) < pad
                and d("bonnet_side_R", c) < pad and c.z > float(L.sh(c.x)) - 0.045)

    def in_boot(c, pad=0.0):
        return (d("boot_front", c) < pad and d("boot_side_L", c) < pad and d("boot_side_R", c) < pad
                and d("boot_rear", c) > -pad and c.z > float(L.sh(c.x)) - 0.06)

    part = {}
    gap = []
    h = GAP / 2 - 1e-5
    for f in bm.faces:
        c = f.calc_center_median()
        tag = "body"
        for s, nm in ((1, "door_L"), (-1, "door_R")):
            if in_door(c, s, pad=GAP):
                tag = nm if in_door(c, s, pad=-h) else "gap"
        if tag == "body" and in_bonnet(c, pad=GAP):
            tag = "bonnet" if in_bonnet(c, pad=-h) else "gap"
        if tag == "body" and in_boot(c, pad=GAP):
            tag = "boot" if in_boot(c, pad=-h) else "gap"
        if tag == "gap":
            gap.append(f)
        else:
            part[f.index] = tag
    bm.to_mesh(me)
    tags = part
    bm.free()
    out = {}
    for key in ("body", "door_L", "door_R", "bonnet", "boot"):
        idx = {i for i, t in tags.items() if t == key}
        if not idx:
            continue
        if key == "body":
            ob = shell
        else:
            ob = shell.copy()
            ob.data = me.copy()
            _link(ob)
        nm = {"body": "Car_Shell", "door_L": "Car_Door_L", "door_R": "Car_Door_R",
              "bonnet": "Car_Bonnet", "boot": "Car_Boot"}[key]
        ob.name = ob.data.name = nm
        out[key] = (ob, idx)
    for key, (ob, idx) in out.items():
        b2 = bmesh.new()
        b2.from_mesh(ob.data)
        b2.faces.ensure_lookup_table()
        bmesh.ops.delete(b2, geom=[f for f in b2.faces if f.index not in idx], context="FACES")
        b2.to_mesh(ob.data)
        b2.free()
    return {k: ob for k, (ob, _) in out.items()}


# ------------------------------------------------------------------ 2-4. glass, lights, thickness

def _faces_where(me, field, lo):
    v = _attr(me, field)
    if v is None:
        return []
    keep = []
    for p in me.polygons:
        if min(v[i] for i in p.vertices) > lo:
            keep.append(p.index)
    return keep


def glass_from(shell, mats):
    """Real glass: a copy of the window region set 3.5 mm in, 4 mm thick; then the openings are cut."""
    me = shell.data
    inside = set(_faces_where(me, "glass", -0.0165))
    g = shell.copy()
    g.data = me.copy()
    g.name = g.data.name = "Car_Glass"
    _link(g)
    bm = bmesh.new()
    bm.from_mesh(g.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in inside], context="FACES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for v in bm.verts:
        v.co -= v.normal * 0.0035
    bm.to_mesh(g.data)
    bm.free()
    g.data.materials.clear()
    g.data.materials.append(mats["glass"])
    for p in g.data.polygons:
        p.material_index = 0
        p.use_smooth = True
    so = g.modifiers.new("thick", "SOLIDIFY")
    so.thickness = 0.004
    so.offset = -1
    # the opening: the body and its inner skin turn invisible inside the trim ring, by the smooth field
    # (cutting faces out left a stair-stepped edge at this mesh density)
    for mat in (bpy.data.materials.get("OBE_Car_Body"), mats["interior"]):
        see_through(mat, "glass", -0.0108, -0.0098)
    return g


def see_through(mat, field, lo, hi):
    t = NT.__new__(NT)
    t.t, t.n, t.l = mat.node_tree, mat.node_tree.nodes, mat.node_tree.links
    out = next(n for n in t.n if n.type == "OUTPUT_MATERIAL")
    src = out.inputs["Surface"].links[0].from_socket
    tr = t.new("ShaderNodeBsdfTransparent")
    t.link(t.mix_shader(t.step(t.attr(field), lo, hi), src, tr.outputs[0]), out.inputs["Surface"])


def b_pillar(shell, spec, L, width=0.075):
    """Split the side glass into door glass and quarter glass with a B pillar just behind the door seam,
    by editing the glass field (so the trim ring, the frit and the cut all follow it)."""
    me = shell.data
    g = _attr(me, "glass")
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    xb = spec["doors"]["rear"] + 0.015 - 0.20 * (z - float(L.belt(spec["doors"]["rear"])))   # leans back like the C line
    side = np.abs(y) > 0.40
    pillar = np.abs(x - xb) - width / 2
    g2 = np.where(side, np.minimum(g, pillar), g).astype(np.float32)
    me.attributes["glass"].data.foreach_set("value", g2)
    return {"b_pillar_x_at_belt": round(float(spec["doors"]["rear"] + 0.015), 3)}


def edge_shading(objs):
    """Distance from each vertex to its panel's open edge, stored as 'edge_d', then used by the body
    shader: the last centimetre of every panel rolls over (bump) and falls into shadow, the way a real
    panel's folded edge does. That is what makes a 4 mm shut line readable from across the road."""
    from mathutils import kdtree
    for ob in objs:
        me = ob.data
        bm = bmesh.new()
        bm.from_mesh(me)
        edge_vs = [v.co.copy() for v in bm.verts if any(e.is_boundary for e in v.link_edges)]
        bm.free()
        d = np.full(len(me.vertices), 1.0, np.float32)
        if edge_vs:
            kd = kdtree.KDTree(len(edge_vs))
            for i, c in enumerate(edge_vs):
                kd.insert(c, i)
            kd.balance()
            for v in me.vertices:
                d[v.index] = kd.find(v.co)[2]
        a = me.attributes.get("edge_d") or me.attributes.new("edge_d", "FLOAT", "POINT")
        a.data.foreach_set("value", d)
    body = bpy.data.materials.get("OBE_Car_Body")
    if not body:
        return
    t = NT.__new__(NT)
    t.t, t.n, t.l = body.node_tree, body.node_tree.nodes, body.node_tree.links
    bsdf = next(n for n in t.n if n.type == "BSDF_PRINCIPLED")
    ed = t.attr("edge_d")
    fall = t.step(ed, 0.0008, 0.011)
    shade = t.math("ADD", t.math("MULTIPLY", fall, 0.80), 0.20)
    src = bsdf.inputs["Base Color"].links[0].from_socket
    mul = t.new("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    mul.inputs[0].default_value = 1.0
    t.link(src, mul.inputs[6])
    t.link(t.mixc(shade, (0, 0, 0, 1), (1, 1, 1, 1)), mul.inputs[7])
    t.link(mul.outputs[2], bsdf.inputs["Base Color"])
    nsrc = bsdf.inputs["Normal"].links[0].from_socket if bsdf.inputs["Normal"].links else None
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 0.004
    t.link(t.step(ed, 0.0, 0.007), bump.inputs["Height"])
    if nsrc:
        t.link(nsrc, bump.inputs["Normal"])
    t.link(bump.outputs["Normal"], bsdf.inputs["Normal"])


def lamp_pockets(shell, mats, depth=0.045):
    """Press the head and tail lamp regions in to make housings, then lay a thick lens over each."""
    me = shell.data
    rep = {}
    lenses = []
    for field, lens_m, refl_m, led_m in (("head", mats["lens"], mats["reflector"], mats["led"]),
                                          ("tail", mats["lens_red"], mats["lamp_dark"], mats["led_red"])):
        v = _attr(me, field)
        if v is None:
            continue
        region = [p.index for p in me.polygons if max(v[i] for i in p.vertices) > -0.0005]
        if not region:
            continue
        # lens: the untouched lamp surface, a hair proud of the body, 5 mm thick
        lens = shell.copy()
        lens.data = me.copy()
        lens.name = lens.data.name = f"Car_Lens_{field}"
        _link(lens)
        keep = set(p.index for p in me.polygons if max(v[i] for i in p.vertices) > -0.006)
        bm = bmesh.new()
        bm.from_mesh(lens.data)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context="FACES")
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for vv in bm.verts:
            vv.co += vv.normal * 0.0012
        bm.to_mesh(lens.data)
        bm.free()
        lens.data.materials.clear()
        lens.data.materials.append(lens_cut(lens_m, field))
        so = lens.modifiers.new("thick", "SOLIDIFY")
        so.thickness = 0.005
        so.offset = -1
        lenses.append(lens)
        # pocket: push the region in along its normal, deepest at the middle
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        bm.normal_update()
        moved = 0
        for vv in bm.verts:
            f = float(v[vv.index])
            if f > -0.0035:
                k = 0.5 + 0.5 * math.tanh((f + 0.0005) / 0.0025)
                vv.co -= vv.normal * depth * k
                moved += 1
        bm.to_mesh(me)
        bm.free()
        # the body shader already draws the reflector and the LED ring from the same smooth field
        rep[field] = {"faces": len(region), "verts_pressed": moved}
    return lenses, rep


def thickness(ob, mats, liner_index=None):
    """Sheet thickness inward: inner face = cabin trim, cut edges = dark jambs."""
    base = len(ob.data.materials)
    for _ in range(base):
        ob.data.materials.append(mats["interior"])
    ob.data.materials.append(mats["jamb"])
    so = ob.modifiers.new("sheet", "SOLIDIFY")
    so.thickness = SHEET
    so.offset = -1
    so.use_rim = True
    so.use_even_offset = True
    so.material_offset = base
    so.material_offset_rim = base * 2 - (base - 1) if base > 1 else base  # last slot: the jamb
    so.material_offset_rim = len(ob.data.materials) - 1
    return so


# ------------------------------------------------------------------ 5. small parts

def _surface(bvh_obs):
    """One BVH over the given objects (world space) for placing small parts on the body."""
    verts, polys = [], []
    for o in bvh_obs:
        mw = o.matrix_world
        off = len(verts)
        verts += [mw @ v.co for v in o.data.vertices]
        polys += [[off + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys)


def door_handles(doors, spec, L, mats, bvh):
    dr = spec["doors"]
    obs = []
    for name, door in doors.items():
        s = 1 if name.endswith("L") else -1
        x0 = dr["rear"] + 0.15
        z0 = float(L.belt(x0)) - 0.085
        hit = bvh.ray_cast(Vector((x0, s * 2.0, z0)), Vector((0, -s, 0)))   # straight in: lands on the slot
        if hit[0] is None:
            continue
        p, n = hit[0], hit[1]
        if n.y * s < 0:
            n = -n
        # a flush pull: a rounded bar 16 cm long, 2 cm tall, standing 5 mm off the skin
        bpy.ops.mesh.primitive_cube_add(size=1)
        h = bpy.context.active_object
        h.name = f"Car_Handle_{name[-1]}"
        h.scale = (0.095, 0.007, 0.0135)
        h.location = p + n * 0.006
        h.rotation_euler = (0, 0, math.atan2(n.y, n.x) - s * math.pi / 2)
        bv = h.modifiers.new("bev", "BEVEL")
        bv.width = 0.004
        bv.segments = 4
        bv.affect = "EDGES"
        h.data.materials.append(mats["handle"])
        bpy.ops.object.shade_smooth()
        obs.append(h)
    return obs


def wipers(spec, L, mats, bvh):
    ws = spec["windscreen"]
    obs = []
    # parked wipers lie along the bottom of the windscreen, pointing to the passenger side
    for k, (y0, ang) in enumerate(((-0.50, 1.66), (0.02, 1.70))):
        x0 = ws["base"] - 0.035
        hit = bvh.find_nearest(Vector((x0, y0, float(L.top(x0)) + 0.3)))
        if hit[0] is None:
            continue
        p0 = hit[0]
        pts = []
        for i in range(12):
            t = i / 11
            d = Vector((math.cos(ang), math.sin(ang), 0)) * (0.50 * t)
            q = bvh.find_nearest(p0 + d + Vector((0, 0, 0.25)))[0] or (p0 + d)
            pts.append(q + Vector((0, 0, 0.010)))
        cu = bpy.data.curves.new(f"Car_Wiper_{k}", "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = 0.006
        cu.bevel_resolution = 2
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for pt, q in zip(sp.points, pts):
            pt.co = (q.x, q.y, q.z, 1)
        ob = _link(bpy.data.objects.new(f"Car_Wiper_{k}", cu))
        ob.data.materials.append(mats["wiper"])
        obs.append(ob)
    return obs


def mirrors():
    """car.py's mirrors are plain ellipsoids; taper them into a wing: full at the glass, thin at the nose."""
    for ob in bpy.data.objects:
        if ob.name.startswith("Car_Mirror_") and ob.type == "MESH":
            xs = [v.co.x for v in ob.data.vertices]
            x0, x1 = min(xs), max(xs)
            for v in ob.data.vertices:
                t = (v.co.x - x0) / max(x1 - x0, 1e-6)      # 0 at the glass (rear), 1 at the nose
                k = 1.0 - 0.45 * t * t
                v.co.z *= k
                v.co.y *= 0.85 + 0.15 * (1 - t)
            ob.scale = (1.25, 1.0, 1.0)


def _rounded_box(name, c, half, mat, bevel=0.03, rot=(0, 0, 0)):
    vs, fs = _box((0, 0, 0), half)
    ob = _mesh_obj(name, vs, fs)
    ob.location = c
    ob.rotation_euler = rot
    bv = ob.modifiers.new("bev", "BEVEL")
    bv.width = bevel
    bv.segments = 5
    bv.limit_method = "NONE"
    ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def cabin(spec, L, mats):
    """Two bucket seats, dashboard, console, steering wheel (left-hand drive)."""
    floor = float(L.bot(0.0)) + 0.13
    obs = []
    for s in (1, -1):
        y = s * 0.37
        obs.append(_rounded_box(f"Car_SeatBase_{s}", (-0.30, y, floor + 0.12), (0.26, 0.24, 0.06), mats["leather"], 0.035))
        obs.append(_rounded_box(f"Car_SeatBack_{s}", (-0.60, y, floor + 0.42), (0.06, 0.24, 0.30), mats["leather"], 0.04,
                                rot=(0, math.radians(-14), 0)))
        obs.append(_rounded_box(f"Car_SeatBolster_{s}", (-0.58, y, floor + 0.44), (0.07, 0.26, 0.24), mats["alcantara"], 0.04,
                                rot=(0, math.radians(-14), 0)))
        obs.append(_rounded_box(f"Car_Headrest_{s}", (-0.69, y, floor + 0.80), (0.05, 0.13, 0.08), mats["leather"], 0.035,
                                rot=(0, math.radians(-12), 0)))
    zd = float(L.sh(0.5)) - 0.02
    obs.append(_rounded_box("Car_Dash", (0.52, 0, zd), (0.16, 0.74, 0.09), mats["dash"], 0.05))
    obs.append(_rounded_box("Car_DashTop", (0.50, 0, zd + 0.10), (0.18, 0.72, 0.02), mats["alcantara"], 0.015))
    obs.append(_rounded_box("Car_Console", (0.05, 0, floor + 0.13), (0.40, 0.09, 0.10), mats["dash"], 0.03))
    # steering wheel: a torus on a column, facing the driver
    bpy.ops.mesh.primitive_torus_add(major_radius=0.18, minor_radius=0.017, major_segments=48, minor_segments=12)
    wh = bpy.context.active_object
    wh.name = "Car_SteeringWheel"
    wh.location = (0.24, 0.37, zd + 0.02)
    wh.rotation_euler = (0, math.radians(90 - 22), 0)
    wh.data.materials.append(mats["leather"])
    bpy.ops.object.shade_smooth()
    obs.append(wh)
    hub = _rounded_box("Car_SteeringHub", (0.25, 0.37, zd + 0.02), (0.03, 0.07, 0.05), mats["dash"], 0.02,
                       rot=(0, math.radians(-22), 0))
    obs.append(hub)
    return obs


def marker_line(spec, L, mats, bvh, seed=7):
    """His marker line: one continuous rough stroke round the whole body, like a kid ran a marker on it.

    The path goes nose to tail along the left flank (wandering, looping once over the rear haunch), over
    the boot, back along the right flank and over the bonnet to meet its start. Each point is pulled onto
    the paint, the stroke is a thin ribbon lying on the surface, its width wobbles like a felt tip and it
    skips in two places where the marker dried."""
    rng = random.Random(seed)
    xn, xt = L.x_nose - 0.22, L.x_tail + 0.22
    pts = []
    # left flank, front to rear: a wandering line between sill and shoulder
    n = 140
    for i in range(n):
        t = i / (n - 1)
        x = xn + (xt - xn) * t
        zb, zs = float(L.bot(x)), float(L.sh(x))
        f = 0.55 + 0.20 * math.sin(t * 5.3 + 0.4) + 0.08 * math.sin(t * 17.0) + 0.03 * rng.uniform(-1, 1)
        # one loop over the rear haunch
        if 0.70 < t < 0.82:
            u = (t - 0.70) / 0.12
            x += 0.18 * math.sin(u * 2 * math.pi)
            f += 0.22 * (1 - math.cos(u * 2 * math.pi)) / 2
        pts.append(("side", x, 1, zb + f * (zs - zb)))
    # over the boot lid
    for i in range(30):
        t = i / 29
        y = 0.55 - 1.10 * t
        pts.append(("top", xt + 0.10 + 0.10 * math.sin(t * 3.1), y, 0))
    # right flank, rear to front
    for i in range(n):
        t = i / (n - 1)
        x = xt + (xn - xt) * t
        zb, zs = float(L.bot(x)), float(L.sh(x))
        f = 0.45 + 0.25 * math.sin(t * 4.1 + 1.3) + 0.07 * math.sin(t * 13.0 + 2) + 0.03 * rng.uniform(-1, 1)
        pts.append(("side", x, -1, zb + f * (zs - zb)))
    # over the bonnet, back to the start
    for i in range(34):
        t = i / 33
        y = -0.55 + 1.15 * t
        pts.append(("top", xn - 0.05 - 0.25 * math.sin(t * math.pi) + 0.04 * math.sin(t * 9), y, 0))
    surf = []
    for kind, a, b, c in pts:
        if kind == "side":
            x, s, z = a, b, c
            guess = Vector((x, s * (float(L.w(x)) + 0.25), z))
        else:
            x, y = a, b
            guess = Vector((x, y, float(L.top(x)) + 0.25))
        hit = bvh.find_nearest(guess)
        if hit[0] is not None:
            nrm = hit[1]
            surf.append((hit[0], nrm))
    # resample, smooth a little (a hand is smooth at this scale) and build the ribbon
    P = np.array([p for p, _ in surf])
    N = np.array([n_ for _, n_ in surf])
    for _ in range(2):
        P[1:-1] = 0.25 * P[:-2] + 0.5 * P[1:-1] + 0.25 * P[2:]
    verts, faces = [], []
    skips = [(0.31, 0.318), (0.77, 0.776)]
    m = len(P)
    for i in range(m):
        t_ = P[min(i + 1, m - 1)] - P[max(i - 1, 0)]
        t_ = Vector(t_).normalized()
        nn = Vector(N[i]).normalized()
        side = t_.cross(nn).normalized()
        wdt = 0.0042 * (1.0 + 0.30 * math.sin(i * 0.37) + 0.15 * rng.uniform(-1, 1))
        base = Vector(P[i]) + nn * 0.0009
        verts += [base + side * wdt, base - side * wdt]
    for i in range(m - 1):
        u = i / (m - 1)
        if any(a <= u <= b for a, b in skips):
            continue
        faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    ob = _mesh_obj("Car_MarkerLine", verts, faces)
    ob.data.materials.append(mats["marker"])
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


# ------------------------------------------------------------------ the pass

def apply(plan, root, shell, wheels, L):
    spec = plan["car"]
    body = bpy.data.objects["Car_Body"]
    mats = materials(spec)
    rep = {}
    shell.parent = None
    rep["b_pillar"] = b_pillar(shell, spec, L)
    lenses, rep["lamps"] = lamp_pockets(shell, mats)
    glass = glass_from(shell, mats)
    panels = split_panels(shell, L, spec)
    rep["panels"] = {k: len(o.data.polygons) for k, o in panels.items()}
    edge_shading(list(panels.values()))
    for ob in panels.values():
        thickness(ob, mats)
    bvh = _surface([o for o in panels.values()])
    extras = [glass] + lenses
    doors = {k: o for k, o in panels.items() if k.startswith("door")}
    extras += door_handles(doors, spec, L, mats, bvh)
    extras += wipers(spec, L, mats, bvh)
    mirrors()
    # car.py's splitter is sized for the old, taller nose; under the lower v3 nose it stuck out as a plate
    for ob in bpy.data.objects:
        if ob.type == "MESH" and ob.parent == body and ob.name.startswith("Cube") and ob.scale.y > 1.0:
            ob.name = "Car_Splitter"
            ob.scale = (0.24, 1.18, 0.010)
            ob.location.x -= 0.10
    extras += cabin(spec, L, mats)
    if spec.get("marker_line", True):
        extras.append(marker_line(spec, L, mats, bvh))
    for ob in list(panels.values()) + extras:
        ob.parent = body
        ob.matrix_parent_inverse = body.matrix_world.inverted()
        if ob.type == "MESH":
            ob["obe_car"] = 1
    rep["parts"] = len(extras)
    body["obe_parts_lines"] = json.dumps(part_lines(spec, L, bvh))
    return rep


def part_lines(spec, L, bvh):
    """Lines a viewer must be able to see on this car (for car_look --parts): the door shut lines and the
    B pillars, as 3D points on the body (car space)."""
    P = seam_planes(L, spec)
    dr = spec["doors"]
    out = {}
    for s, nm in ((1, "L"), (-1, "R")):
        for key, x0, lean in (("door_front", dr["front"], 0.05), ("door_rear", dr["rear"], -0.06)):
            pts = []
            for z in np.linspace(float(L.bot(0)) + dr.get("bottom_margin", 0.06) + 0.05, float(L.belt(x0)) - 0.03, 9):
                x = x0 + lean * (z - 0.5)
                hit = bvh.find_nearest(Vector((x, s * (float(L.w(x)) + 0.3), z)))
                if hit[0] is not None:
                    pts.append(list(hit[0]))
            out[f"{key}_{nm}"] = pts
        pts = []
        xb = dr["rear"] + 0.015
        zb0 = float(L.belt(xb)) + 0.06
        for z in np.linspace(zb0, zb0 + 0.22, 7):
            x = xb - 0.20 * (z - float(L.belt(dr["rear"])))
            hit = bvh.find_nearest(Vector((x, s * 0.9, z)))
            if hit[0] is not None:
                pts.append(list(hit[0]))
        out[f"b_pillar_{nm}"] = pts
    return out


def main():
    import json
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    plan = json.load(open(argv[0]))
    out = argv[argv.index("--out") + 1] if "--out" in argv else "car_detail.blend"
    from openblendeye import car as carmod
    carmod.clean_scene()
    root, shell, wheels, L = carmod.build(plan)
    print(apply(plan, root, shell, wheels, L))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out))
    print("saved", out)


if __name__ == "__main__":
    main()
