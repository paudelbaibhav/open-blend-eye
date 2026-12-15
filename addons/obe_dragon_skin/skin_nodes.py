"""Shader node groups for creature skin, built with bpy so they can be rebuilt, versioned and shared.

- ``OBE Dragon Scales``: overlapping scales from a Voronoi pattern laid on a UV map. Each scale is
  a dome that rises toward its tail-side edge (so it reads as lying over the next one), each has its
  own shade, the gaps between them are a separate mask, and the gaps can crack and glow (lava cracks
  on the fire dragon, faint lightning on the storm dragon) with finer veins running across scales.
  Randomness 0 with a 45 degree turn gives the neat diamond rows of a serpent; randomness near 1
  gives the irregular plates of a western dragon.
- ``OBE Belly Plates``: the wide bands down a belly, with an optional chevron.
- ``OBE Creature Eye``: an almond eye with an iris, a slit pupil and a glow, drawn from an eye map.

All sizes are in metres when the UV map is in metres (the spine UV is).
"""

import math

import bpy


class G:
    """A tiny builder for node groups: nodes by type, links by sockets, interface by spec."""

    def __init__(self, name, inputs, outputs):
        ng = bpy.data.node_groups.get(name)
        if ng is not None:
            bpy.data.node_groups.remove(ng)
        self.ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
        it = self.ng.interface
        for nm, typ, dv, *rng in outputs:
            it.new_socket(nm, in_out="OUTPUT", socket_type=typ)
        for nm, typ, dv, *rng in inputs:
            s = it.new_socket(nm, in_out="INPUT", socket_type=typ)
            if dv is not None:
                s.default_value = dv
            if rng:
                s.min_value, s.max_value = rng
        self.gi = self.n("NodeGroupInput")
        self.go = self.n("NodeGroupOutput")
        self.x = 0

    def n(self, typ, **props):
        nd = self.ng.nodes.new(typ)
        for k, v in props.items():
            setattr(nd, k, v)
        return nd

    def link(self, a, b):
        self.ng.links.new(a, b)

    def i(self, name):
        return self.gi.outputs[name]

    def math(self, op, a, b=None, c=None, clamp=False):
        nd = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        for k, v in enumerate((a, b, c)):
            if v is not None:
                self._set(nd.inputs[k], v)
        return nd.outputs[0]

    def vmath(self, op, a, b=None):
        nd = self.n("ShaderNodeVectorMath", operation=op)
        self._set(nd.inputs[0], a)
        if b is not None:
            self._set(nd.inputs[1], b)
        return nd.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs["Vector"]

    def maprange(self, v, a, b, c=0.0, d=1.0, interp="SMOOTHSTEP", clamp=True):
        nd = self.n("ShaderNodeMapRange", interpolation_type=interp, clamp=clamp)
        for k, val in enumerate((v, a, b, c, d)):
            self._set(nd.inputs[k], val)
        return nd.outputs[0]

    def mix(self, f, a, b, blend="MIX", clamp=True):
        nd = self.n("ShaderNodeMix", data_type="RGBA", blend_type=blend, clamp_result=False, clamp_factor=clamp)
        self._set(nd.inputs[0], f)
        self._set(nd.inputs[6], a)
        self._set(nd.inputs[7], b)
        return nd.outputs[2]

    def mixf(self, f, a, b):
        nd = self.n("ShaderNodeMix", data_type="FLOAT")
        self._set(nd.inputs[0], f)
        self._set(nd.inputs[2], a)
        self._set(nd.inputs[3], b)
        return nd.outputs[0]

    def xyz(self, x, y, z):
        nd = self.n("ShaderNodeCombineXYZ")
        for k, v in enumerate((x, y, z)):
            self._set(nd.inputs[k], v)
        return nd.outputs[0]

    def sep(self, v):
        nd = self.n("ShaderNodeSeparateXYZ")
        self._set(nd.inputs[0], v)
        return nd.outputs

    def _set(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.link(v, sock)
        elif v is not None:
            sock.default_value = v

    def out(self, name, sock):
        self.link(sock, self.go.inputs[name])

    def tidy(self):
        # lay nodes out in a loose grid so the group opens readable in the editor
        for k, nd in enumerate(self.ng.nodes):
            nd.location = ((k % 12) * 220, -(k // 12) * 260)
        self.gi.location = (-400, 0)
        self.go.location = (12 * 220 + 200, 0)
        return self.ng


def voronoi(g, vec, feature, randomness, scale=1.0):
    nd = g.n("ShaderNodeTexVoronoi", voronoi_dimensions="2D", feature=feature, distance="EUCLIDEAN")
    g._set(nd.inputs["Vector"], vec)
    nd.inputs["Scale"].default_value = scale
    g._set(nd.inputs["Randomness"], randomness)
    return nd


def noise(g, vec, scale, detail=4.0, rough=0.55):
    nd = g.n("ShaderNodeTexNoise", noise_dimensions="3D")
    g._set(nd.inputs["Vector"], vec)
    g._set(nd.inputs["Scale"], scale)
    nd.inputs["Detail"].default_value = detail
    nd.inputs["Roughness"].default_value = rough
    return nd


def dragon_scales():
    C, F, V = "NodeSocketColor", "NodeSocketFloat", "NodeSocketVector"
    g = G("OBE Dragon Scales",
          inputs=[("Vector", V, None), ("Size", F, 0.06, 0.001, 10.0), ("Stretch", F, 1.25, 0.2, 5.0),
                  ("Rotation", F, 0.0), ("Randomness", F, 0.7, 0.0, 1.0), ("Tilt", F, 0.6, 0.0, 1.0),
                  ("Gap", F, 0.08, 0.0, 0.5), ("Color", C, (0.5, 0.05, 0.03, 1)),
                  ("Edge Color", C, (0.12, 0.02, 0.01, 1)), ("Rim Light", F, 0.25, 0.0, 2.0),
                  ("Variation", F, 0.25, 0.0, 1.0), ("Crack Width", F, 0.06, 0.0, 0.5),
                  ("Crack Color", C, (1.0, 0.35, 0.03, 1)), ("Crack Glow", F, 4.0, 0.0, 100.0),
                  ("Crack Breakup", F, 0.4, 0.0, 1.0), ("Veins", F, 0.3, 0.0, 1.0),
                  ("Vein Scale", F, 0.35, 0.05, 2.0), ("Seed", F, 0.0)],
          outputs=[("Color", C, None), ("Height", F, None), ("Gap", F, None), ("Crack", F, None),
                   ("Emission", C, None), ("Roughness", F, None)])
    # the pattern's space: turned, stretched along the body, one unit per scale
    rot = g.n("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
    g.link(g.i("Vector"), rot.inputs["Vector"])
    g.link(g.i("Rotation"), rot.inputs["Angle"])
    size_u = g.math("MULTIPLY", g.i("Size"), g.i("Stretch"))
    p = g.vmath("DIVIDE", rot.outputs[0], g.xyz(size_u, g.i("Size"), 1.0))
    seed = g.math("MULTIPLY", g.i("Seed"), 17.31)
    p = g.vmath("ADD", p, g.xyz(seed, seed, 0.0))
    cells = voronoi(g, p, "F1", g.i("Randomness"))
    edges = voronoi(g, p, "DISTANCE_TO_EDGE", g.i("Randomness"))
    e = edges.outputs["Distance"]
    # tail-ward direction in pattern space: (cos r / stretch, sin r)
    tx = g.math("DIVIDE", g.math("COSINE", g.i("Rotation")), g.i("Stretch"))
    ty = g.math("SINE", g.i("Rotation"))
    tdir = g.vmath("NORMALIZE", g.xyz(tx, ty, 0.0))
    local = g.vmath("SUBTRACT", p, cells.outputs["Position"])
    along = g.vmath("DOT_PRODUCT", local, tdir)
    slope = g.maprange(along, -0.5, 0.5, 0.0, 1.0, interp="LINEAR")
    # each scale: a dome that rises from its gap and lifts toward the tail-side edge
    gap_w = g.math("MAXIMUM", g.i("Gap"), 0.001)
    rise = g.maprange(e, 0.0, g.math("ADD", gap_w, 0.18), 0.0, 1.0)
    lift = g.mixf(g.i("Tilt"), 1.0, slope)
    height = g.math("MULTIPLY", rise, lift)
    gap = g.maprange(e, 0.0, gap_w, 1.0, 0.0)
    # colour: each scale its own shade, a lighter rim where it lifts, dark in the gaps
    rnd = g.sep(cells.outputs["Color"])[0]
    shade = g.maprange(rnd, 0.0, 1.0, g.math("SUBTRACT", 1.0, g.i("Variation")),
                       g.math("ADD", 1.0, g.i("Variation")), interp="LINEAR")
    col = g.mix(1.0, g.i("Color"), g.xyz(shade, shade, shade), blend="MULTIPLY")
    rim = g.math("MULTIPLY", g.math("MULTIPLY", slope, rise), g.i("Rim Light"))
    col = g.mix(rim, col, (1.0, 1.0, 1.0, 1.0), blend="SCREEN")
    col = g.mix(gap, col, g.i("Edge Color"))
    # cracks: the gaps, broken up by noise so they don't glow everywhere
    crack_w = g.math("MAXIMUM", g.i("Crack Width"), 0.0005)
    crack = g.maprange(e, 0.0, crack_w, 1.0, 0.0)
    nz = noise(g, p, 0.35)
    # noise sits near 0.5, so a threshold from 0.38 (few gaps dark) to 0.63 (most gaps dark)
    thr = g.math("MULTIPLY_ADD", g.i("Crack Breakup"), 0.25, 0.38)
    brk = g.maprange(nz.outputs["Fac"], thr, g.math("ADD", thr, 0.06))
    crack = g.math("MULTIPLY", crack, brk)
    # veins: a finer cell pattern inside the scales, thin, broken by a second noise
    pv = g.vmath("DIVIDE", p, g.xyz(g.i("Vein Scale"), g.i("Vein Scale"), 1.0))
    vein_e = voronoi(g, pv, "DISTANCE_TO_EDGE", 1.0).outputs["Distance"]
    vein = g.maprange(vein_e, 0.0, 0.035, 1.0, 0.0)
    nz2 = noise(g, pv, 0.6, detail=3.0)
    vbrk = g.maprange(nz2.outputs["Fac"], 0.5, 0.6)
    vein = g.math("MULTIPLY", g.math("MULTIPLY", vein, vbrk), g.i("Veins"))
    vein = g.math("MULTIPLY", vein, rise)
    crack_all = g.math("MAXIMUM", crack, vein)
    col = g.mix(g.math("MULTIPLY", crack_all, 0.35), col, g.i("Crack Color"))
    emis = g.mix(1.0, g.i("Crack Color"), g.xyz(crack_all, crack_all, crack_all), blend="MULTIPLY")
    emis = g.mix(1.0, emis, g.xyz(g.i("Crack Glow"), g.i("Crack Glow"), g.i("Crack Glow")), blend="MULTIPLY")
    height = g.math("SUBTRACT", height, g.math("MULTIPLY", crack_all, 0.25))
    rough = g.math("ADD", g.math("ADD", 0.38, g.math("MULTIPLY", gap, 0.35)),
                   g.math("MULTIPLY", g.math("SUBTRACT", 1.0, rise), 0.1))
    g.out("Color", col)
    g.out("Height", height)
    g.out("Gap", gap)
    g.out("Crack", crack_all)
    g.out("Emission", emis)
    g.out("Roughness", rough)
    return g.tidy()


def belly_plates():
    C, F = "NodeSocketColor", "NodeSocketFloat"
    g = G("OBE Belly Plates",
          inputs=[("Along", F, 0.0), ("Across", F, 0.0), ("Period", F, 0.14, 0.01, 5.0),
                  ("Chevron", F, 0.3, -2.0, 2.0), ("Gap", F, 0.1, 0.0, 0.5), ("Color", C, (0.9, 0.5, 0.15, 1)),
                  ("Edge Color", C, (0.5, 0.2, 0.05, 1)), ("Variation", F, 0.1, 0.0, 1.0)],
          outputs=[("Color", C, None), ("Height", F, None), ("Gap", F, None)])
    a = g.math("ADD", g.i("Along"), g.math("MULTIPLY", g.math("ABSOLUTE", g.i("Across")), g.i("Chevron")))
    t = g.math("FRACT", g.math("DIVIDE", a, g.i("Period")))
    idx = g.math("FLOOR", g.math("DIVIDE", a, g.i("Period")))
    edge = g.math("MINIMUM", t, g.math("SUBTRACT", 1.0, t))
    gap = g.maprange(edge, 0.0, g.math("MAXIMUM", g.i("Gap"), 0.001), 1.0, 0.0)
    # each plate lies over the next: higher at its tail-side edge
    height = g.math("MULTIPLY", g.maprange(edge, 0.0, 0.25), g.mixf(0.5, 1.0, t))
    wn = g.n("ShaderNodeTexWhiteNoise", noise_dimensions="1D")
    g.link(idx, wn.inputs["W"])
    shade = g.maprange(wn.outputs["Value"], 0.0, 1.0, g.math("SUBTRACT", 1.0, g.i("Variation")),
                       g.math("ADD", 1.0, g.i("Variation")), interp="LINEAR")
    col = g.mix(1.0, g.i("Color"), g.xyz(shade, shade, shade), blend="MULTIPLY")
    # a slightly darker band just behind each gap (the overlap's shadow)
    shadow = g.maprange(t, 0.0, 0.35, 0.35, 0.0)
    col = g.mix(shadow, col, g.i("Edge Color"))
    col = g.mix(gap, col, g.i("Edge Color"))
    g.out("Color", col)
    g.out("Height", height)
    g.out("Gap", gap)
    return g.tidy()


def creature_eye():
    C, F, V = "NodeSocketColor", "NodeSocketFloat", "NodeSocketVector"
    g = G("OBE Creature Eye",
          inputs=[("Eye Map", V, None), ("Iris Color", C, (1.0, 0.45, 0.02, 1)),
                  ("Outer Color", C, (0.6, 0.1, 0.0, 1)), ("Pupil Width", F, 0.12, 0.0, 1.0),
                  ("Glow", F, 3.0, 0.0, 100.0)],
          outputs=[("Color", C, None), ("Emission", C, None), ("Mask", F, None), ("Height", F, None)])
    s = g.sep(g.i("Eye Map"))
    x, y, inside = s[0], s[1], s[2]
    r = g.math("SQRT", g.math("ADD", g.math("MULTIPLY", x, x), g.math("MULTIPLY", y, y)))
    iris_t = g.maprange(r, 0.0, 0.95, 0.0, 1.0, interp="LINEAR")
    col = g.mix(iris_t, g.i("Iris Color"), g.i("Outer Color"))
    # slit pupil: narrow in the middle, closing to a point top and bottom
    half = g.math("MULTIPLY", g.i("Pupil Width"),
                  g.math("SQRT", g.math("MAXIMUM", g.math("SUBTRACT", 1.0, g.math("MULTIPLY", y, y)), 0.0)))
    pupil = g.maprange(g.math("SUBTRACT", g.math("ABSOLUTE", x), half), 0.0, 0.03, 1.0, 0.0)
    col = g.mix(pupil, col, (0.005, 0.004, 0.003, 1))
    rim = g.maprange(r, 0.82, 0.98, 0.0, 1.0)
    col = g.mix(rim, col, (0.02, 0.01, 0.01, 1))
    glow = g.math("MULTIPLY", g.math("MULTIPLY", g.math("SUBTRACT", 1.0, pupil), g.math("SUBTRACT", 1.0, rim)),
                  g.i("Glow"))
    emis = g.mix(1.0, col, g.xyz(glow, glow, glow), blend="MULTIPLY")
    mask = g.maprange(inside, 0.2, 0.6)
    g.out("Color", col)
    g.out("Emission", emis)
    g.out("Mask", mask)
    g.out("Height", g.math("MULTIPLY", rim, -0.5))
    return g.tidy()


def build_all():
    return dragon_scales(), belly_plates(), creature_eye()
