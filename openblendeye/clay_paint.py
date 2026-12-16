"""Paint for a clay creature (build log step 37): the skin shader reads what the clay knows.

The skin's own curvature (`cavity`, from the clay mesher) darkens the creases between muscles and
lights the tops, the way the sheet's painter shades muscles; the spine's arc length (`seg`) and the
angle around it (`around`) lay chevron plates on the throat, belly and tail underside (`belly`);
scales are cells in object space with dark seams and a bump. No image textures, no UV unwrap.
"""

import bpy


class NT:
    def __init__(self, mat):
        mat.use_nodes = True
        self.nt = mat.node_tree
        self.N = self.nt.nodes
        self.L = self.nt.links
        self.bsdf = self.N.get("Principled BSDF")
        self.out = self.N.get("Material Output")

    def node(self, kind, **inputs):
        n = self.N.new(kind)
        for k, v in inputs.items():
            if k.startswith("_"):
                setattr(n, k[1:], v)
            elif hasattr(v, "is_linked") or hasattr(v, "links"):
                self.L.new(v, n.inputs[k])
            else:
                n.inputs[k].default_value = v
        return n

    def attr(self, name):
        n = self.N.new("ShaderNodeAttribute")
        n.attribute_name = name
        return n.outputs["Fac"]

    def rgb(self, c):
        n = self.N.new("ShaderNodeRGB")
        n.outputs[0].default_value = (*c, 1)
        return n.outputs[0]

    def mix(self, a, b, f, kind="MIX"):
        m = self.N.new("ShaderNodeMix")
        m.data_type = "RGBA"
        m.blend_type = kind
        self._in(m.inputs[0], f)
        self._in(m.inputs[6], a)
        self._in(m.inputs[7], b)
        return m.outputs[2]

    def mix_f(self, a, b, f):
        """float lerp a..b by f"""
        return self.math("ADD", a, self.math("MULTIPLY", self.math("SUBTRACT", b, a), f))

    def math(self, op, a, b=0.0, clamp=False):
        m = self.N.new("ShaderNodeMath")
        m.operation = op
        m.use_clamp = clamp
        self._in(m.inputs[0], a)
        self._in(m.inputs[1], b)
        return m.outputs[0]

    def ramp(self, f, a, b, lo=0.0, hi=1.0):
        """map f from lo..hi to 0..1 (clamped, smooth)."""
        m = self.N.new("ShaderNodeMapRange")
        m.interpolation_type = "SMOOTHSTEP"
        self._in(m.inputs["Value"], f)
        m.inputs["From Min"].default_value = lo
        m.inputs["From Max"].default_value = hi
        return m.outputs[0]

    def _in(self, sock, v):
        if hasattr(v, "links") or hasattr(v, "is_linked"):
            self.L.new(v, sock)
        else:
            sock.default_value = v if not isinstance(v, tuple) or len(v) == 4 else (*v, 1)


P = {"scale": 38.0, "seam": 0.06, "cav": 1.25, "lit": 0.9, "plate": 0.19, "chev": 0.22, "bump": 0.3,
     "head_scale": 60.0, "rim": 0.55,
     "under": 0.45, "top": 0.75, "crease_hi": 0.75, "mott": 0.35, "warp": 0.04, "relief": 0.0,
     "sc_tone": 0.55, "sc_seam_dark": 0.55, "sc_dark": 0.0,
     "hp": 1.0, "hp_light": 0.5, "streak": 0.0}


def skin(pal, name="OBE_Clay_Skin"):
    mat = bpy.data.materials.new(name)
    t = NT(mat)
    b = t.bsdf
    b.inputs["Roughness"].default_value = 0.62
    co = t.node("ShaderNodeTexCoord").outputs["Object"]
    is_head = t.attr("is_head")
    # scales: smaller on the head
    sc = t.math("ADD", t.math("MULTIPLY", is_head, P["head_scale"] - P["scale"]), P["scale"])
    # break the even tiling: warp the scale grid a little with low noise, so rows bend and sizes vary
    wn = t.node("ShaderNodeTexNoise", Vector=co, Scale=1.6, Detail=2.0)
    wv = t.node("ShaderNodeVectorMath", _operation="SUBTRACT")
    t.L.new(wn.outputs["Color"], wv.inputs[0])
    wv.inputs[1].default_value = (0.5, 0.5, 0.5)
    ws = t.node("ShaderNodeVectorMath", _operation="SCALE")
    t.L.new(wv.outputs[0], ws.inputs[0])
    ws.inputs["Scale"].default_value = P["warp"] * 10
    wco = t.node("ShaderNodeVectorMath", _operation="ADD")
    t.L.new(co, wco.inputs[0])
    t.L.new(ws.outputs[0], wco.inputs[1])
    co_raw, co = co, wco.outputs[0]
    vor = t.node("ShaderNodeTexVoronoi", Vector=co, Scale=sc)
    edge = t.node("ShaderNodeTexVoronoi", Vector=co, Scale=sc, _feature="DISTANCE_TO_EDGE")
    seam = t.math("LESS_THAN", edge.outputs["Distance"], P["seam"])
    seam_soft = t.ramp(edge.outputs["Distance"], 0, 0, 0.0, P["seam"] * 1.6)
    cell = vor.outputs["Color"]
    cell_v = t.node("ShaderNodeSeparateColor", Color=cell).outputs[0]
    # big scales that follow the body (scales.py, step 41): where sc_mask is on, the scale tone, seam
    # and free-edge rim come from the mesh, and the Voronoi cells fade out (no attribute: mask reads 0)
    scm = t.attr("sc_mask")
    cell_v = t.mix_f(cell_v, t.math("MULTIPLY", t.attr("sc_tone"), P["sc_tone"]), scm)
    seam_soft = t.mix_f(seam_soft, t.attr("sc_seam"), scm)
    # base: each cell between shadow and mid
    base = t.mix(t.rgb(pal["mid"]), t.rgb(pal["shadow"]), t.math("MULTIPLY", cell_v, 0.7))
    # each scale is a domed plate: lighter toward its upper edge (the sheet's painted rim light)
    vor3 = t.node("ShaderNodeTexVoronoi", Vector=co, Scale=sc)
    rel = t.node("ShaderNodeVectorMath", _operation="SUBTRACT")
    t.L.new(co, rel.inputs[0])
    scl = t.node("ShaderNodeVectorMath", _operation="DIVIDE")
    t.L.new(vor3.outputs["Position"], rel.inputs[1])
    up_in_cell = t.node("ShaderNodeSeparateXYZ")
    t.L.new(rel.outputs[0], up_in_cell.inputs[0])
    rimf = t.ramp(t.math("MULTIPLY", up_in_cell.outputs["Z"], sc), 0, 0, 0.05, 0.45)
    rimf = t.mix_f(rimf, t.attr("sc_rim"), scm)
    base = t.mix(base, t.rgb(pal["lit"]), t.math("MULTIPLY", rimf, P["rim"]))
    # convex tops toward the lit orange-red, creases toward the dark
    cav = t.attr("cavity")
    convex = t.ramp(t.math("MULTIPLY", cav, -1.0), 0, 0, 0.15, 1.0)
    crease = t.ramp(cav, 0, 0, 0.05, P["crease_hi"])
    # big painted patches (darker saddles, warmer flanks) so the hide is not one even tile sheet
    mott = t.node("ShaderNodeTexNoise", Vector=co_raw, Scale=2.2, Detail=3.0, Roughness=0.55).outputs["Fac"]
    base = t.mix(base, t.rgb(pal["shadow"]), t.math("MULTIPLY", t.ramp(mott, 0, 0, 0.5, 0.72), P["mott"]))
    base = t.mix(base, t.rgb(pal["lit"]), t.math("MULTIPLY", t.ramp(mott, 0, 0, 0.42, 0.25), P["mott"] * 0.7))
    # seams between scales
    seam_k = t.mix_f(0.75, P["sc_seam_dark"], scm)     # big-scale seams are a darker red, not black
    col = t.mix(base, t.rgb(pal["dark"]), t.math("MULTIPLY", t.math("SUBTRACT", 1.0, seam_soft), seam_k))
    # the big scales' domes catch more of the form light than the flat Voronoi tiles did (the side view
    # came out 14% brighter than the sheet), so the scaled hide starts a step darker
    col = t.mix(col, t.rgb(pal["shadow"]), t.math("MULTIPLY", scm, P["sc_dark"]))
    # belly plates: chevrons along the spine; each plate is lit at its front and shaded where the next
    # one overlaps it, with a thin dark seam (flat orange read as plastic, not plates)
    seg = t.attr("seg")
    around = t.math("ABSOLUTE", t.attr("around"))
    ph = t.math("DIVIDE", t.math("ADD", seg, t.math("MULTIPLY", around, P["chev"])), P["plate"])
    fr = t.math("FRACT", ph)
    plate_seam = t.ramp(fr, 0, 0, 0.0, 0.08)
    shade = t.ramp(fr, 0, 0, 0.45, 1.0)
    bcol = t.mix(t.rgb(pal["belly"]), t.rgb(pal["belly_dark"]), t.math("MULTIPLY", shade, 0.65))
    bcol = t.mix(t.rgb(pal["dark"]), bcol, t.math("ADD", t.math("MULTIPLY", plate_seam, 0.8), 0.2))
    edge_band = t.ramp(around, 0, 0, 0.15, 0.32)    # the plates' side edges
    bcol = t.mix(bcol, t.rgb(pal["belly_dark"]), t.math("MULTIPLY", edge_band, 0.6))
    belly = t.attr("belly")
    col = t.mix(col, bcol, belly)
    # a grafted head (head_graft.py, step 42) brings its own paint: hp_r/g/b, weight hp_w (0 elsewhere)
    hpw = t.math("MULTIPLY", t.attr("hp_w"), P["hp"], clamp=True)
    hcc = t.node("ShaderNodeCombineColor", Red=t.attr("hp_r"), Green=t.attr("hp_g"), Blue=t.attr("hp_b"))
    col = t.mix(col, hcc.outputs[0], hpw)
    # its paint already holds its scale rims and seams: the form light below is turned down there
    keep = t.math("SUBTRACT", 1.0, t.math("MULTIPLY", hpw, 1.0 - P["hp_light"]))
    # form light last, on scales and plates alike: convex tops lit, creases dark (soft, capped,
    # so a thin crease between two muscles stays a shadow and not a black slit)
    col = t.mix(col, t.rgb(pal["lit"]), t.math("MULTIPLY", t.math("MULTIPLY", convex, P["lit"]), keep))
    col = t.mix(col, t.rgb(pal["dark"]), t.math("MULTIPLY", crease, P["cav"], clamp=True))
    # the painter's key light from above: undersides (belly sides, inner legs, under the jaw) sink
    # toward the dark, up-facing tops (back, shoulders, thighs) catch the light
    nz = t.attr("nz")
    under = t.ramp(t.math("MULTIPLY", nz, -1.0), 0, 0, 0.1, 0.8)
    top = t.ramp(nz, 0, 0, 0.35, 0.95)
    col = t.mix(col, t.rgb(pal["dark"]), t.math("MULTIPLY", t.math("MULTIPLY", under, t.math("SUBTRACT", 1.0, t.math("MULTIPLY", belly, 0.6))), P["under"], clamp=True))
    col = t.mix(col, t.rgb(pal["lit"]), t.math("MULTIPLY", t.math("MULTIPLY", top, P["top"], clamp=True), keep))
    # painted marks laid on the hide (step 44: the storm dragon's lightning streaks, attribute "streak";
    # no attribute reads 0, and P["streak"] is 0 unless a creature's plan turns it on)
    col = t.mix(col, t.rgb(pal.get("streak", (1.0, 1.0, 1.0))),
                t.math("MULTIPLY", t.attr("streak"), P["streak"], clamp=True))
    t.L.new(col, b.inputs["Base Color"])
    # bump: scale seams (off the belly) and plate seams (on it)
    h1 = t.math("MULTIPLY", t.math("MULTIPLY", seam_soft, t.math("SUBTRACT", 1.0, belly)), t.math("SUBTRACT", 1.0, hpw))
    h2 = t.math("MULTIPLY", plate_seam, belly)
    bump = t.node("ShaderNodeBump", Height=t.math("ADD", h1, h2), Strength=P["bump"], Distance=0.01)
    t.L.new(bump.outputs[0], b.inputs["Normal"])
    b.inputs["Specular IOR Level"].default_value = 0.3
    if P["relief"] > 0:
        # real relief, not only bump: each scale a dome that rises from its seam, each belly plate a
        # shingle thick at its front edge and tucked under the next at its back (true displacement on
        # a subdivided mesh, so the scales catch light and cast their own small shadows)
        dome = t.ramp(edge.outputs["Distance"], 0, 0, 0.0, P["seam"] * 2.2)
        dome = t.math("MULTIPLY", dome, t.math("SUBTRACT", 1.0, t.math("MULTIPLY", is_head, 0.5)))
        dome = t.math("MULTIPLY", dome, t.math("SUBTRACT", 1.0, scm))     # the big scales are real shape already
        dome = t.math("MULTIPLY", dome, t.math("SUBTRACT", 1.0, hpw))     # a grafted head brings its own relief
        shingle = t.math("MULTIPLY", plate_seam, t.math("SUBTRACT", 1.0, t.math("MULTIPLY", fr, 0.7)))
        h = t.mix_f(dome, shingle, belly)
        disp = t.node("ShaderNodeDisplacement", Height=h, Midlevel=0.0, Scale=P["relief"])
        t.L.new(disp.outputs[0], t.out.inputs["Displacement"])
        for holder in (mat, getattr(mat, "cycles", None)):
            if holder is not None and hasattr(holder, "displacement_method"):
                holder.displacement_method = "BOTH"
    return mat


def vcol(name, rough=0.5, emit=0.0, attr="paint"):
    """Base colour from a per-vertex colour attribute (a grafted head's painted parts)."""
    mat = bpy.data.materials.new(name)
    t = NT(mat)
    c = t.N.new("ShaderNodeAttribute")
    c.attribute_name = attr
    t.L.new(c.outputs["Color"], t.bsdf.inputs["Base Color"])
    t.bsdf.inputs["Roughness"].default_value = rough
    if emit > 0:
        t.L.new(c.outputs["Color"], t.bsdf.inputs["Emission Color"])
        t.bsdf.inputs["Emission Strength"].default_value = emit
    return mat


def flat(c, name, rough=0.5):
    mat = bpy.data.materials.new(name)
    t = NT(mat)
    t.bsdf.inputs["Base Color"].default_value = (*c, 1)
    t.bsdf.inputs["Roughness"].default_value = rough
    return mat


def horn(pal):
    """Dark root to pale point along the horn (UV v), faint growth bands: the sheet's horns are
    smooth and graded, the earlier spherical rings read as a ram's horn."""
    mat = bpy.data.materials.new("OBE_Clay_Horn")
    t = NT(mat)
    uv = t.node("ShaderNodeUVMap", _uv_map="UVMap").outputs["UV"]
    sep = t.node("ShaderNodeSeparateXYZ", Vector=uv)
    v = sep.outputs["Y"]
    grad = t.ramp(v, 0, 0, 0.15, 0.95)
    col = t.mix(t.rgb(pal["dark"]), t.rgb(pal["horn"]), t.ramp(v, 0, 0, 0.0, 0.35))
    col = t.mix(col, t.rgb(pal["horn_tip"]), grad)
    band = t.node("ShaderNodeTexWave", Vector=uv, Scale=2.0, Distortion=1.0, _wave_type="BANDS",
                  _bands_direction="Y")
    nz = t.node("ShaderNodeTexNoise", Vector=t.node("ShaderNodeTexCoord").outputs["Object"], Scale=40.0)
    col = t.mix(col, t.rgb(pal["dark"]), t.math("MULTIPLY", nz.outputs["Fac"], 0.15))
    t.L.new(col, t.bsdf.inputs["Base Color"])
    bump = t.node("ShaderNodeBump", Height=band.outputs["Fac"], Strength=0.12, Distance=0.01)
    t.L.new(bump.outputs[0], t.bsdf.inputs["Normal"])
    t.bsdf.inputs["Roughness"].default_value = 0.45
    return mat


def eye(pal):
    mat = bpy.data.materials.new("OBE_Clay_Eye")
    t = NT(mat)
    t.bsdf.inputs["Base Color"].default_value = (*pal["eye"], 1)
    t.bsdf.inputs["Emission Color"].default_value = (*pal["eye"], 1)
    t.bsdf.inputs["Emission Strength"].default_value = 0.5
    t.bsdf.inputs["Roughness"].default_value = 0.1
    return mat


def spike(pal, hot=False):
    mat = bpy.data.materials.new("OBE_Clay_Spike" + ("_hot" if hot else ""))
    t = NT(mat)
    lw = t.node("ShaderNodeLayerWeight", Blend=0.4)
    base = t.rgb(pal["lit"] if hot else pal["mid"])
    col = t.mix(base, t.rgb(pal["spike_tip"] if not hot else pal["belly"]), lw.outputs["Facing"])
    t.L.new(col, t.bsdf.inputs["Base Color"])
    t.bsdf.inputs["Roughness"].default_value = 0.45
    return mat


def membrane(pal):
    """The wing skin: darker and redder by the bones and the body, glowing orange toward the free edge,
    thin dark veins running out along the fan (u across a panel, v from the wrist to the edge)."""
    mat = bpy.data.materials.new("OBE_Clay_Membrane")
    t = NT(mat)
    uv = t.node("ShaderNodeUVMap", _uv_map="UVMap")
    sep = t.node("ShaderNodeSeparateXYZ")
    t.L.new(uv.outputs[0], sep.inputs[0])
    u, v = sep.outputs["X"], sep.outputs["Y"]
    near_bone = t.math("MULTIPLY", t.ramp(u, 0, 0, 0.12, 0.0), 1.0)
    near_bone2 = t.ramp(u, 0, 0, 0.88, 1.0)
    bone = t.math("MAXIMUM", near_bone, near_bone2)
    co = t.node("ShaderNodeTexCoord").outputs["Object"]
    nz = t.node("ShaderNodeTexNoise", Vector=co, Scale=2.5, Detail=4.0)
    # veins: thin lines at a few u values, wobbling
    wob = t.math("ADD", u, t.math("MULTIPLY", t.math("SUBTRACT", nz.outputs["Fac"], 0.5), 0.08))
    vein = t.ramp(t.math("ABSOLUTE", t.math("SUBTRACT", t.math("FRACT", t.math("MULTIPLY", wob, 3.0)), 0.5)),
                  0, 0, 0.47, 0.5)
    vein = t.math("MULTIPLY", vein, t.ramp(v, 0, 0, 0.1, 0.5))
    col = t.mix(t.rgb(pal["mid"]), t.rgb(pal["membrane"]), t.ramp(v, 0, 0, 0.0, 0.55))
    col = t.mix(col, t.rgb(pal["membrane_edge"]), t.ramp(v, 0, 0, 0.55, 1.0))
    col = t.mix(col, t.rgb(pal["shadow"]), t.math("MULTIPLY", bone, 0.6))
    col = t.mix(col, t.rgb(pal["shadow"]), t.math("MULTIPLY", vein, 0.55))
    t.L.new(col, t.bsdf.inputs["Base Color"])
    t.bsdf.inputs["Roughness"].default_value = 0.65
    t.bsdf.inputs["Specular IOR Level"].default_value = 0.25
    tr = t.N.new("ShaderNodeBsdfTranslucent")
    t.L.new(col, tr.inputs["Color"])
    mx = t.N.new("ShaderNodeMixShader")
    mx.inputs[0].default_value = 0.3
    t.L.new(t.bsdf.outputs[0], mx.inputs[1])
    t.L.new(tr.outputs[0], mx.inputs[2])
    t.L.new(mx.outputs[0], t.out.inputs["Surface"])
    return mat
