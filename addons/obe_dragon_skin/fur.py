"""Fur strands that follow the rig, built with Geometry Nodes and Blender's own hair node groups.

The strands live on their own object. Its node tree reads the creature's deformed mesh, puts the
mesh back in its rest pose (``rest_position``) to scatter the roots, so the roots never jump as the
body bends, then carries each root back to where its face is now. Strands grow along the body's
flow (the spine UV's ``spine_dir``) lifted a little off the skin, then Blender's Essentials hair
groups (Hair Curves Noise, Frizz, Clump) shape them. Lengths come from the ``fur_len`` attribute.
"""

import bpy
import numpy as np

HAIR_ASSETS = "procedural_hair_node_assets.blend"
HAIR_GROUPS = ("Hair Curves Noise", "Frizz Hair Curves", "Clump Hair Curves")


def load_hair_groups():
    import os

    have = [bpy.data.node_groups.get(n) for n in HAIR_GROUPS]
    if all(have):
        return have
    path = os.path.join(bpy.utils.system_resource("DATAFILES"), "assets", "nodes", HAIR_ASSETS)
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.node_groups = [n for n in HAIR_GROUPS if n not in bpy.data.node_groups]
    return [bpy.data.node_groups[n] for n in HAIR_GROUPS]


def store_fur_lengths(ob, arm, lengths):
    """Per-point fur length (metres) on the creature mesh, 0 where there is no fur."""
    me = ob.data
    pn = list(arm["part_names"])
    pa = np.empty(len(me.vertices), np.int32)
    me.attributes["part"].data.foreach_get("value", pa)
    L = np.zeros(len(pa), np.float32)
    for p, ln in lengths.items():
        if p in pn:
            L[pa == pn.index(p)] = ln
    a = me.attributes.get("fur_len") or me.attributes.new("fur_len", "FLOAT", "POINT")
    a.data.foreach_set("value", L)
    return L


class T:
    def __init__(self, name):
        ng = bpy.data.node_groups.get(name)
        if ng is not None:
            bpy.data.node_groups.remove(ng)
        ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
        ng.is_modifier = True
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.ng = ng
        self.gi = ng.nodes.new("NodeGroupInput")
        self.go = ng.nodes.new("NodeGroupOutput")

    def n(self, typ, **props):
        nd = self.ng.nodes.new(typ)
        for k, v in props.items():
            setattr(nd, k, v)
        nd.location = ((len(self.ng.nodes) % 8) * 230, -(len(self.ng.nodes) // 8) * 260)
        return nd

    def L(self, a, b):
        self.ng.links.new(a, b)

    def s(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.L(v, sock)
        elif v is not None:
            sock.default_value = v

    def set(self, nd, **vals):
        for k, v in vals.items():
            self.s(nd.inputs[k.replace("_", " ")], v)
        return nd

    def attr(self, name, dtype="FLOAT"):
        nd = self.n("GeometryNodeInputNamedAttribute", data_type=dtype)
        nd.inputs["Name"].default_value = name
        return nd.outputs["Attribute"]

    def store(self, geo, name, value, dtype="FLOAT_VECTOR", domain="POINT"):
        nd = self.n("GeometryNodeStoreNamedAttribute", data_type=dtype, domain=domain)
        self.L(geo, nd.inputs["Geometry"])
        nd.inputs["Name"].default_value = name
        self.s(nd.inputs["Value"], value)
        return nd.outputs["Geometry"]

    def math(self, op, a, b=None, c=None):
        nd = self.n("ShaderNodeMath", operation=op)
        for k, v in enumerate((a, b, c)):
            if v is not None:
                self.s(nd.inputs[k], v)
        return nd.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        nd = self.n("ShaderNodeVectorMath", operation=op)
        self.s(nd.inputs[0], a)
        if b is not None:
            self.s(nd.inputs[1], b)
        if scale is not None:
            self.s(nd.inputs["Scale"], scale)
        return nd.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH") else nd.outputs["Vector"]


def build_fur_tree(body, material, density=4500.0, lift=0.35, segments=10, root_radius=0.004,
                   tip_radius=0.0005, clump=0.5, noise=0.03, frizz=0.006, seed=0, name="OBE Fur"):
    noise_ng, frizz_ng, clump_ng = load_hair_groups()
    t = T(name)
    oi = t.n("GeometryNodeObjectInfo", transform_space="RELATIVE")
    oi.inputs["Object"].default_value = body
    geo = oi.outputs["Geometry"]
    # keep where it is now (deformed) and its normal, then go back to the rest pose to scatter
    geo = t.store(geo, "def_pos", t.n("GeometryNodeInputPosition").outputs[0])
    geo = t.store(geo, "def_nrm", t.n("GeometryNodeInputNormal").outputs[0])
    fur_len = t.attr("fur_len")
    has_fur = t.math("GREATER_THAN", fur_len, 0.001)
    sep = t.n("GeometryNodeSeparateGeometry", domain="FACE")
    t.L(geo, sep.inputs["Geometry"])
    t.L(has_fur, sep.inputs["Selection"])
    rest = t.n("GeometryNodeSetPosition")
    t.L(sep.outputs["Selection"], rest.inputs["Geometry"])
    t.L(t.attr("rest_position", "FLOAT_VECTOR"), rest.inputs["Position"])
    rest_mesh = rest.outputs["Geometry"]
    dist = t.n("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM")
    t.L(rest_mesh, dist.inputs["Mesh"])
    dist.inputs["Density"].default_value = density
    dist.inputs["Seed"].default_value = seed
    pts = dist.outputs["Points"]
    # each root: where its spot on the skin is now, and the body's flow there now
    rest_p = t.n("GeometryNodeInputPosition").outputs[0]
    ahead = t.vmath("ADD", rest_p, t.vmath("SCALE", t.attr("spine_dir", "FLOAT_VECTOR"), scale=0.02))
    sn = t.n("GeometryNodeSampleNearestSurface", data_type="FLOAT_VECTOR")
    t.L(rest_mesh, sn.inputs["Mesh"])
    t.L(t.attr("def_pos", "FLOAT_VECTOR"), sn.inputs["Value"])
    t.L(ahead, sn.inputs["Sample Position"])
    def_p = t.attr("def_pos", "FLOAT_VECTOR")
    nrm = t.vmath("NORMALIZE", t.attr("def_nrm", "FLOAT_VECTOR"))
    flow = t.vmath("SUBTRACT", sn.outputs["Value"], def_p)
    flow = t.vmath("SUBTRACT", flow, t.vmath("SCALE", nrm, t.vmath("DOT_PRODUCT", flow, nrm)))
    flow = t.vmath("NORMALIZE", flow)
    rnd = t.n("FunctionNodeRandomValue", data_type="FLOAT_VECTOR")
    rnd.inputs["Min"].default_value = (-0.25, -0.25, -0.25)
    rnd.inputs["Max"].default_value = (0.25, 0.25, 0.25)
    rnd.inputs["Seed"].default_value = seed + 3
    d = t.vmath("ADD", t.vmath("ADD", flow, t.vmath("SCALE", nrm, scale=lift)), rnd.outputs["Value"])
    d = t.vmath("NORMALIZE", d)
    put = t.n("GeometryNodeSetPosition")
    t.L(pts, put.inputs["Geometry"])
    t.L(def_p, put.inputs["Position"])
    al = t.n("FunctionNodeAlignRotationToVector", axis="X")
    t.L(d, al.inputs["Vector"])
    rl = t.n("FunctionNodeRandomValue", data_type="FLOAT")
    rl.inputs["Min"].default_value = 0.7
    rl.inputs["Max"].default_value = 1.05
    rl.inputs["Seed"].default_value = seed + 7
    length = t.math("MULTIPLY", fur_len, rl.outputs[0])
    line = t.n("GeometryNodeCurvePrimitiveLine")
    line.inputs["End"].default_value = (1.0, 0.0, 0.0)
    rs = t.n("GeometryNodeResampleCurve")
    t.L(line.outputs[0], rs.inputs["Curve"])
    rs.inputs["Count"].default_value = segments
    inst = t.n("GeometryNodeInstanceOnPoints")
    t.L(put.outputs[0], inst.inputs["Points"])
    t.L(rs.outputs[0], inst.inputs["Instance"])
    t.L(al.outputs[0], inst.inputs["Rotation"])
    t.L(length, inst.inputs["Scale"])
    real = t.n("GeometryNodeRealizeInstances")
    t.L(inst.outputs[0], real.inputs[0])
    # the roots carried every body attribute along; the strands need none of them
    keep = t.n("GeometryNodeRemoveAttribute")
    t.L(real.outputs[0], keep.inputs["Geometry"])
    keep.inputs["Pattern Mode"].default_value = "Wildcard"
    keep.inputs["Name"].default_value = "*"
    cur = keep.outputs[0]
    # Blender's own hair groups shape the strands
    g = t.n("GeometryNodeGroup")
    g.node_tree = noise_ng
    t.L(cur, g.inputs["Geometry"])
    t.set(g, Distance=noise, Scale=2.5, Shape=0.6, Seed=seed)
    cur = g.outputs[0]
    g = t.n("GeometryNodeGroup")
    g.node_tree = clump_ng
    t.L(cur, g.inputs["Geometry"])
    t.set(g, Factor=clump, Shape=0.4, Tip_Spread=0.01)
    g.inputs["Guide Distance"].default_value = 0.04
    cur = g.outputs[0]
    g = t.n("GeometryNodeGroup")
    g.node_tree = frizz_ng
    t.L(cur, g.inputs["Geometry"])
    t.set(g, Distance=frizz, Shape=0.7, Seed=seed + 1)
    cur = g.outputs[0]
    sp = t.n("GeometryNodeSplineParameter")
    mr = t.n("ShaderNodeMapRange")
    t.L(sp.outputs["Factor"], mr.inputs[0])
    mr.inputs[3].default_value = root_radius
    mr.inputs[4].default_value = tip_radius
    rad = t.n("GeometryNodeSetCurveRadius")
    t.L(cur, rad.inputs["Curve"])
    t.L(mr.outputs[0], rad.inputs["Radius"])
    sm = t.n("GeometryNodeSetMaterial")
    t.L(rad.outputs[0], sm.inputs["Geometry"])
    sm.inputs["Material"].default_value = material
    t.L(sm.outputs[0], t.go.inputs[0])
    return t.ng


def add_fur(body, arm, lengths, material, name=None, **kw):
    """Make (or remake) the fur object for a creature. Returns the object."""
    store_fur_lengths(body, arm, lengths)
    body.add_rest_position_attribute = True
    name = name or f"{body.name}_Fur"
    ob = bpy.data.objects.get(name)
    if ob is not None and ob.type != "CURVES":
        bpy.data.objects.remove(ob)
        ob = None
    if ob is None:
        # a hair (Curves) object, so Cycles and EEVEE draw the strands as hair
        ob = bpy.data.objects.new(name, bpy.data.hair_curves.new(name))
        for c in body.users_collection:
            c.objects.link(ob)
    ob.modifiers.clear()
    ng = build_fur_tree(body, material, name=f"OBE Fur {body.name}", **kw)
    md = ob.modifiers.new("OBE Fur", "NODES")
    md.node_group = ng
    ob.matrix_world = body.matrix_world.copy()
    return ob
