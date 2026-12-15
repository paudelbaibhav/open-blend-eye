"""Dragon skin materials built from our node groups, with presets matched to the close-up sheets.

A preset says which parts of the creature get which material and what the colours and sizes are.
``build(preset)`` makes the materials; ``assign(ob, arm, preset)`` puts them on the faces by the
mesh's own ``part`` labels (a face takes the material of most of its corners).
"""

import bpy
import numpy as np

from . import skin_nodes

FIRE = {
    "name": "Fire",
    "slots": {"skin": ["Body", "Head", "Spikes", "Spade", "Leg_FL", "Leg_FR", "Leg_HL", "Leg_HR", "Wing_L", "Wing_R"],
              "horn": ["Horn_L", "Horn_R"],
              "membrane": ["Membrane_L", "Membrane_R"]},
    "spike_parts": ["Spikes", "Spade"],
    "skin": dict(size=0.075, ref_r=0.32, stretch=1.2, rotation=0.0, randomness=0.95, tilt=0.65, gap=0.1,
                 ramp=[(0.0, (0.75, 0.09, 0.02)), (0.38, (0.55, 0.03, 0.012)), (0.75, (0.36, 0.015, 0.008)),
                       (1.0, (0.22, 0.01, 0.006))],
                 edge=(0.06, 0.006, 0.004), rim=0.15, variation=0.3,
                 crack_width=0.035, crack=(1.0, 0.36, 0.02), glow=2.5, breakup=0.55, veins=0.15, vein_scale=0.4,
                 rough=0.5, coat=0.05,
                 belly=dict(period=0.13, chevron=0.55, gap=0.09, color=(0.70, 0.17, 0.02), edge=(0.35, 0.06, 0.01)),
                 spike=((0.45, 0.05, 0.02), (0.10, 0.03, 0.02)),
                 claw=((0.22, 0.12, 0.06), 0.25, 0.0),
                 eye=dict(iris=(1.0, 0.45, 0.02), outer=(0.75, 0.08, 0.0), pupil=0.1, glow=0.7)),
    "horn": dict(base=(0.10, 0.045, 0.02), tip=(0.36, 0.22, 0.12), rings=11, rough=0.55, metal=0.0),
    "membrane": dict(center=(0.72, 0.13, 0.02), edge=(0.30, 0.02, 0.01), vein=(0.14, 0.01, 0.005), translucency=0.25),
}

STORM = {
    "name": "Storm",
    "slots": {"skin": ["Body", "Head", "Leg_FL", "Leg_FR", "Leg_HL", "Leg_HR"],
              "antler": ["Antler_L", "Antler_R"],
              "whisker": ["Whisker_L", "Whisker_R"],
              "fur": ["Mane", "Beard", "Tuft", "Chest_fur"]},
    "spike_parts": [],
    "fur_parts": {"Mane": 0.6, "Beard": 0.45, "Tuft": 0.7, "Chest_fur": 0.32},
    "skin": dict(size=0.06, ref_r=0.32, stretch=1.05, rotation=0.785398, randomness=0.12, tilt=0.55, gap=0.075,
                 ramp=[(0.0, (0.22, 0.40, 0.80)), (0.35, (0.07, 0.18, 0.58)), (0.75, (0.025, 0.08, 0.38)),
                       (1.0, (0.015, 0.045, 0.25))],
                 edge=(0.01, 0.02, 0.08), rim=0.25, variation=0.22,
                 crack_width=0.02, crack=(0.75, 0.88, 1.0), glow=0.4, breakup=0.72, veins=0.35, vein_scale=1.6,
                 rough=0.35, coat=0.3,
                 belly=dict(period=0.16, chevron=0.0, gap=0.07, color=(0.80, 0.82, 0.86), edge=(0.45, 0.48, 0.55)),
                 spike=((0.06, 0.14, 0.45), (0.8, 0.85, 0.95)),
                 claw=((0.55, 0.56, 0.6), 0.22, 0.85),
                 eye=dict(iris=(0.45, 0.85, 1.0), outer=(0.05, 0.3, 0.85), pupil=0.08, glow=1.5)),
    "antler": dict(base=(0.28, 0.17, 0.06), tip=(0.72, 0.52, 0.22), rings=6, rough=0.42, metal=0.3),
    "whisker": dict(color=(0.55, 0.68, 0.92)),
    "fur": dict(root=(0.42, 0.55, 0.85), tip=(0.90, 0.94, 1.0), lock_root=(0.16, 0.24, 0.48), lock_tip=(0.50, 0.58, 0.76)),
}

PRESETS = {"fire": FIRE, "storm": STORM}


def _groups():
    need = ("OBE Dragon Scales", "OBE Belly Plates", "OBE Creature Eye")
    if not all(n in bpy.data.node_groups for n in need):
        skin_nodes.build_all()
    return [bpy.data.node_groups[n] for n in need]


class M:
    def __init__(self, name):
        m = bpy.data.materials.get(name)
        if m is None:
            m = bpy.data.materials.new(name)
        m.use_nodes = True
        self.m = m
        self.nt = m.node_tree
        self.nt.nodes.clear()
        self.out = self.n("ShaderNodeOutputMaterial")
        self.bsdf = self.n("ShaderNodeBsdfPrincipled")
        self.k = 0

    def n(self, typ, **props):
        nd = self.nt.nodes.new(typ)
        for k, v in props.items():
            setattr(nd, k, v)
        nd.location = ((len(self.nt.nodes) % 10) * 240 - 2200, -(len(self.nt.nodes) // 10) * 300)
        return nd

    def L(self, a, b):
        self.nt.links.new(a, b)

    def attr(self, name, kind="GEOMETRY"):
        nd = self.n("ShaderNodeAttribute", attribute_name=name, attribute_type=kind)
        return nd

    def group(self, ng):
        nd = self.n("ShaderNodeGroup")
        nd.node_tree = ng
        return nd

    def math(self, op, a, b=None, c=None, clamp=False):
        nd = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        for k, v in enumerate((a, b, c)):
            if v is not None:
                self._s(nd.inputs[k], v)
        return nd.outputs[0]

    def mix(self, f, a, b, blend="MIX"):
        nd = self.n("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        self._s(nd.inputs[0], f)
        self._s(nd.inputs[6], a)
        self._s(nd.inputs[7], b)
        return nd.outputs[2]

    def mixf(self, f, a, b):
        nd = self.n("ShaderNodeMix", data_type="FLOAT")
        self._s(nd.inputs[0], f)
        self._s(nd.inputs[2], a)
        self._s(nd.inputs[3], b)
        return nd.outputs[0]

    def ramp(self, f, stops):
        nd = self.n("ShaderNodeValToRGB")
        el = nd.color_ramp.elements
        while len(el) > 2:
            el.remove(el[-1])
        for k, (pos, col) in enumerate(stops):
            e = el[k] if k < 2 else el.new(pos)
            e.position = pos
            e.color = (*col, 1)
        self._s(nd.inputs[0], f)
        return nd.outputs[0]

    def _s(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.L(v, sock)
        elif v is not None:
            if isinstance(v, tuple) and len(v) == 3 and sock.type == "RGBA":
                v = (*v, 1)
            sock.default_value = v

    def set(self, nd, **vals):
        for k, v in vals.items():
            self._s(nd.inputs[k], v)

    def finish(self, surface=None):
        self.L(surface or self.bsdf.outputs[0], self.out.inputs["Surface"])
        return self.m


def skin_material(preset):
    S = preset["skin"]
    scales_ng, belly_ng, eye_ng = _groups()
    M_ = M(f"OBE {preset['name']} Skin")
    uv = M_.n("ShaderNodeUVMap", uv_map="ScaleUV")
    dors, belly, lat, rref = (M_.attr(n).outputs["Fac"] for n in ("dorsal", "belly", "lateral", "rref"))
    tip, claw, spike = (M_.attr(n).outputs["Fac"] for n in ("tip", "claw", "m_spike"))
    eye = M_.attr("eye").outputs["Vector"]
    # scale size follows the local body radius: small on the face, toes and neck, big on the back
    size = M_.math("MULTIPLY", M_.math("MINIMUM", M_.math("MAXIMUM", M_.math("DIVIDE", rref, S["ref_r"]), 0.4), 1.3),
                   S["size"])
    col = M_.ramp(M_.math("MULTIPLY_ADD", dors, 0.5, 0.5), S["ramp"])
    sc = M_.group(scales_ng)
    M_.set(sc, Vector=uv.outputs[0], Size=size, Stretch=S["stretch"], Rotation=S["rotation"],
           Randomness=S["randomness"], Tilt=S["tilt"], Gap=S["gap"], Color=col, **{
               "Edge Color": S["edge"], "Rim Light": S["rim"], "Variation": S["variation"],
               "Crack Width": S["crack_width"], "Crack Color": S["crack"], "Crack Glow": S["glow"],
               "Crack Breakup": S["breakup"], "Veins": S["veins"], "Vein Scale": S["vein_scale"]})
    sep = M_.n("ShaderNodeSeparateXYZ")
    M_.L(uv.outputs[0], sep.inputs[0])
    B = S["belly"]
    bp = M_.group(belly_ng)
    M_.set(bp, Along=sep.outputs[0], Across=lat, Period=B["period"], Chevron=B["chevron"], Gap=B["gap"],
           Color=B["color"], **{"Edge Color": B["edge"]})
    color = M_.mix(belly, sc.outputs["Color"], bp.outputs["Color"])
    height = M_.mixf(belly, sc.outputs["Height"], bp.outputs["Height"])
    nb = M_.math("SUBTRACT", 1.0, belly)
    emis = M_.mix(1.0, sc.outputs["Emission"], (0, 0, 0), blend="MIX")
    emis = M_.mix(nb, (0, 0, 0), sc.outputs["Emission"])
    # spikes: darker (or lighter) toward their tips
    sp_col = M_.mix(tip, S["spike"][0], S["spike"][1])
    color = M_.mix(M_.math("MULTIPLY", spike, M_.math("POWER", tip, 0.7)), color, sp_col)
    # claws
    cc, crough, cmetal = S["claw"]
    color = M_.mix(claw, color, cc)
    rough = M_.mixf(claw, sc.outputs["Roughness"], crough)
    metal = M_.mixf(claw, 0.0, cmetal)
    emis = M_.mix(claw, emis, (0, 0, 0))
    height = M_.mixf(claw, height, 0.6)
    # eyes
    E = S["eye"]
    ey = M_.group(eye_ng)
    M_.set(ey, **{"Eye Map": eye, "Iris Color": E["iris"], "Outer Color": E["outer"], "Pupil Width": E["pupil"],
                  "Glow": E["glow"]})
    em = ey.outputs["Mask"]
    color = M_.mix(em, color, ey.outputs["Color"])
    emis = M_.mix(em, emis, ey.outputs["Emission"])
    rough = M_.mixf(em, rough, 0.08)
    height = M_.mixf(em, height, ey.outputs["Height"])
    bump = M_.n("ShaderNodeBump")
    M_.set(bump, Strength=0.75, Distance=0.012, Height=height)
    M_.set(M_.bsdf, **{"Base Color": color, "Roughness": rough, "Metallic": metal, "Normal": bump.outputs[0],
                       "Emission Color": emis, "Emission Strength": 1.0, "Coat Weight": S["coat"],
                       "Coat Roughness": 0.25})
    M_.bsdf.inputs["Coat Normal"].default_value = (0, 0, 0)
    M_.L(bump.outputs[0], M_.bsdf.inputs["Coat Normal"])
    return M_.finish()


def horn_material(preset, key):
    H = preset[key]
    M_ = M(f"OBE {preset['name']} {key.title()}")
    tip = M_.attr("tip").outputs["Fac"]
    gen = M_.n("ShaderNodeTexCoord")
    nz = M_.n("ShaderNodeTexNoise")
    M_.L(gen.outputs["Object"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 18.0
    nz.inputs["Detail"].default_value = 6.0
    col = M_.ramp(tip, [(0.0, H["base"]), (1.0, H["tip"])])
    col = M_.mix(0.25, col, nz.outputs["Color"], blend="OVERLAY")
    # growth rings along the horn
    ring = M_.math("SINE", M_.math("MULTIPLY", tip, 6.2832 * H["rings"]))
    ring = M_.math("MULTIPLY_ADD", ring, 0.5, 0.5)
    col = M_.mix(M_.math("MULTIPLY", ring, 0.25), col, (0.05, 0.03, 0.02), blend="MULTIPLY")
    h = M_.math("ADD", M_.math("MULTIPLY", ring, 0.6), M_.math("MULTIPLY", nz.outputs["Fac"], 0.4))
    bump = M_.n("ShaderNodeBump")
    M_.set(bump, Strength=0.5, Distance=0.006, Height=h)
    M_.set(M_.bsdf, **{"Base Color": col, "Roughness": H["rough"], "Metallic": H["metal"], "Normal": bump.outputs[0],
                       "Coat Weight": 0.2})
    return M_.finish()


def membrane_material(preset):
    W = preset["membrane"]
    M_ = M(f"OBE {preset['name']} Membrane")
    gen = M_.n("ShaderNodeTexCoord")
    nz = M_.n("ShaderNodeTexNoise")
    M_.L(gen.outputs["Object"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 1.2
    vor = M_.n("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
    M_.L(gen.outputs["Object"], vor.inputs["Vector"])
    vor.inputs["Scale"].default_value = 4.0
    vein = M_.n("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    M_.L(vor.outputs["Distance"], vein.inputs[0])
    vein.inputs[1].default_value, vein.inputs[2].default_value = 0.0, 0.025
    vein.inputs[3].default_value, vein.inputs[4].default_value = 1.0, 0.0
    col = M_.ramp(nz.outputs["Fac"], [(0.3, W["edge"]), (0.7, W["center"])])
    col = M_.mix(M_.math("MULTIPLY", vein.outputs[0], 0.6), col, W["vein"])
    bump = M_.n("ShaderNodeBump")
    M_.set(bump, Strength=0.3, Distance=0.004, Height=vein.outputs[0])
    M_.set(M_.bsdf, **{"Base Color": col, "Roughness": 0.55, "Normal": bump.outputs[0]})
    tr = M_.n("ShaderNodeBsdfTranslucent")
    M_.set(tr, Color=col)
    mx = M_.n("ShaderNodeMixShader")
    mx.inputs[0].default_value = W["translucency"]
    M_.L(M_.bsdf.outputs[0], mx.inputs[1])
    M_.L(tr.outputs[0], mx.inputs[2])
    return M_.finish(mx.outputs[0])


def whisker_material(preset):
    W = preset["whisker"]
    M_ = M(f"OBE {preset['name']} Whisker")
    M_.set(M_.bsdf, **{"Base Color": W["color"], "Roughness": 0.35, "Sheen Weight": 0.4, "Coat Weight": 0.3})
    return M_.finish()


def fur_lock_material(preset):
    F = preset["fur"]
    M_ = M(f"OBE {preset['name']} Fur Locks")
    gen = M_.n("ShaderNodeTexCoord")
    # long streaks: a noise stretched hard along the creature (the locks run back along the body)
    mp = M_.n("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (40.0, 4.0, 40.0)
    M_.L(gen.outputs["Object"], mp.inputs["Vector"])
    nz = M_.n("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 8.0
    M_.L(mp.outputs[0], nz.inputs["Vector"])
    col = M_.ramp(nz.outputs["Fac"], [(0.3, F.get("lock_root", F["root"])), (0.65, F.get("lock_tip", F["tip"]))])
    bump = M_.n("ShaderNodeBump")
    M_.set(bump, Strength=0.6, Distance=0.01, Height=nz.outputs["Fac"])
    M_.set(M_.bsdf, **{"Base Color": col, "Roughness": 0.75, "Sheen Weight": 0.8, "Sheen Roughness": 0.4,
                       "Normal": bump.outputs[0], "Subsurface Weight": 0.15, "Subsurface Radius": (0.05, 0.05, 0.08)})
    return M_.finish()


def fur_strand_material(preset):
    F = preset["fur"]
    M_ = M(f"OBE {preset['name']} Fur Strands")
    info = M_.n("ShaderNodeHairInfo")
    col = M_.ramp(info.outputs["Intercept"], [(0.0, F["root"]), (0.55, F["tip"])])
    hb = M_.n("ShaderNodeBsdfHairPrincipled")
    try:
        hb.parametrization = "COLOR"
    except TypeError:
        pass
    M_.L(col, hb.inputs["Color"])
    hb.inputs["Roughness"].default_value = 0.35
    hb.inputs["Radial Roughness"].default_value = 0.6
    # EEVEE draws hair with the Principled BSDF; Cycles uses the hair BSDF
    M_.set(M_.bsdf, **{"Base Color": col, "Roughness": 0.6, "Sheen Weight": 0.5})
    sw = M_.n("ShaderNodeOutputMaterial", target="CYCLES")
    M_.L(hb.outputs[0], sw.inputs["Surface"])
    M_.out.target = "EEVEE"
    return M_.finish()


def build(preset):
    mats = {"skin": skin_material(preset)}
    for key in preset["slots"]:
        if key == "skin":
            continue
        if key in ("horn", "antler"):
            mats[key] = horn_material(preset, key)
        elif key == "membrane":
            mats[key] = membrane_material(preset)
        elif key == "whisker":
            mats[key] = whisker_material(preset)
        elif key == "fur":
            mats[key] = fur_lock_material(preset)
    if "fur_parts" in preset:
        mats["fur_strands"] = fur_strand_material(preset)
    return mats


def assign(ob, arm, preset, mats):
    me = ob.data
    pn = list(arm["part_names"])
    me.materials.clear()
    keys = list(preset["slots"].keys())
    for k in keys:
        me.materials.append(mats[k])
    slot_of_part = np.zeros(len(pn), np.int32)
    for si, k in enumerate(keys):
        for p in preset["slots"][k]:
            if p in pn:
                slot_of_part[pn.index(p)] = si
    n = len(me.vertices)
    pa = np.empty(n, np.int32)
    me.attributes["part"].data.foreach_get("value", pa)
    nl, nf = len(me.loops), len(me.polygons)
    lv = np.empty(nl, np.int64)
    me.loops.foreach_get("vertex_index", lv)
    lt = np.empty(nf, np.int64)
    me.polygons.foreach_get("loop_total", lt)
    fol = np.repeat(np.arange(nf), lt)
    cnt = np.zeros((nf, len(keys)), np.int32)
    np.add.at(cnt, (fol, slot_of_part[pa[lv]]), 1)
    idx = cnt.argmax(1).astype(np.int32)
    me.polygons.foreach_set("material_index", idx)
    return {k: int((idx == i).sum()) for i, k in enumerate(keys)}
