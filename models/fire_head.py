"""Fire dragon head rebuild (step 29): make the fire dragon's head look like its close-up sheet.

Every step works on the head only (the mesh's "Head" part and new head pieces) and keeps the rig:
the head's own vertices keep their weights, and new pieces (crown spikes, cheek frills, teeth) are
separate objects named Fire_Dragon_* with the same Armature modifier and weights copied from the
nearest head vertex, so they follow the Head and Jaw bones.

    python models/fire_head.py --blend IN.blend --out OUT.blend --steps colour,snout,crown,teeth

Each step was kept only if the look-alike check (openblendeye/look_alike.py) scored the head views
higher with it than without it; see docs/BUILD_LOG.md step 29.
"""

import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "addons"))


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def fval(name, default):
    return float(arg(name, default))


class Head:
    """The fire dragon's head in rest pose: world points, parts, weights and a head frame."""

    def __init__(self, ob, arm):
        import bpy

        self.ob, self.arm = ob, arm
        arm.data.pose_position = "REST"
        bpy.context.view_layer.update()
        me = ob.data
        n = len(me.vertices)
        V = np.empty(n * 3)
        me.vertices.foreach_get("co", V)
        self.V = V.reshape(-1, 3)
        self.M = np.array(ob.matrix_world)
        self.W = self.V @ self.M[:3, :3].T + self.M[:3, 3]
        self.pn = list(arm["part_names"])
        self.part = np.empty(n, np.int32)
        me.attributes["part"].data.foreach_get("value", self.part)
        self.head = self.part == self.pn.index("Head")
        gi = {g.name: g.index for g in ob.vertex_groups}
        self.gnames = {i: nm for nm, i in gi.items()}
        self.w = {nm: np.zeros(n) for nm in ("Head", "Jaw", "Neck4", "Neck3")}
        for v in me.vertices:
            for g in v.groups:
                nm = self.gnames[g.group]
                if nm in self.w:
                    self.w[nm][v.index] = g.weight
        A = np.array(arm.matrix_world)
        b = arm.data.bones["Head"]
        hh = A[:3, :3] @ np.array(b.head_local) + A[:3, 3]
        ht = A[:3, :3] @ np.array(b.tail_local) + A[:3, 3]
        f = ht - hh
        f[2] = 0
        self.f = f / np.linalg.norm(f)          # forward (snout direction)
        self.up = np.array([0, 0, 1.0])
        self.s = np.cross(self.up, self.f)       # the dragon's left
        H = self.W[self.head]
        tip = (H @ self.f).max()
        back = (H @ self.f).min()
        self.tip, self.back, self.L = tip, back, tip - back
        eye = np.empty(n * 3, np.float32)
        me.attributes["eye"].data.foreach_get("vector", eye)
        E = self.W[eye.reshape(-1, 3)[:, 2] > 0.3]
        self.eye_c = E.mean(0)
        self.eye_pts = E
        jaw = self.head & (self.w["Jaw"] > 0.5)
        up_ = self.head & (self.w["Jaw"] < 0.5)
        self.jaw, self.upper = jaw, up_
        self.centre_x = 0.0

    def t(self, P):
        """0 at the back of the skull, 1 at the snout tip."""
        return (P @ self.f - self.back) / self.L

    def write(self, W):
        """Put new world positions (all vertices) back into the mesh."""
        Minv = np.linalg.inv(self.M)
        V = W @ Minv[:3, :3].T + Minv[:3, 3]
        self.ob.data.vertices.foreach_set("co", V.ravel())
        self.ob.data.update()


def open_scene(path):
    import bpy

    bpy.ops.wm.open_mainfile(filepath=path)
    return bpy.data.objects["Fire_Dragon"], bpy.data.objects["Fire_Rig"]


# --------------------------------------------------------------------------------------------- colour
def step_colour(hd):
    """A head-only copy of the fire skin, retuned toward the sheet's colours: a cleaner, more
    saturated red, warm orange highlights instead of a gray sheen, thinner crack lines."""
    import bpy

    src = bpy.data.materials["OBE Fire Skin"]
    mat = src.copy()
    mat.name = "OBE Fire Head Skin"
    nt = mat.node_tree
    for n in nt.nodes:
        if n.type == "VALTORGB" and n.name == "Color Ramp":
            cols = [(0.0, (0.86, 0.10, 0.02)), (0.38, (0.68, 0.035, 0.012)), (0.75, (0.45, 0.018, 0.008)),
                    (1.0, (0.28, 0.012, 0.006))]
            for e, (p, c) in zip(n.color_ramp.elements, cols):
                e.position = p
                e.color = (*c, 1)
        if n.type == "GROUP" and n.node_tree.name == "OBE Dragon Scales":
            n.inputs["Crack Width"].default_value = fval("--crack", 0.02)
            n.inputs["Crack Glow"].default_value = 1.6
            n.inputs["Rim Light"].default_value = fval("--rim", 0.0)
            n.inputs["Edge Color"].default_value = (0.12, 0.01, 0.005, 1)
        if n.type == "GROUP" and n.node_tree.name == "OBE Belly Plates":
            n.inputs["Color"].default_value = (0.95, 0.30, 0.04, 1)
            n.inputs["Edge Color"].default_value = (0.55, 0.10, 0.02, 1)
        if n.type == "GROUP" and n.node_tree.name == "OBE Dragon Scales":
            n.inputs["Variation"].default_value = fval("--var", 0.15)
        if n.type == "BSDF_PRINCIPLED":
            n.inputs["Specular IOR Level"].default_value = fval("--spec", 0.25)
            n.inputs["Coat Weight"].default_value = 0.0
            bsdf = n
    # a saturation and brightness lift on the final colour, like the sheet's clean, bright reds
    link = bsdf.inputs["Base Color"].links[0]
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = fval("--sat", 1.35)
    hsv.inputs["Value"].default_value = fval("--val", 1.15)
    nt.links.new(link.from_socket, hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    me = hd.ob.data
    me.materials.append(mat)
    k = len(me.materials) - 1
    # faces whose corners are mostly Head take the head skin
    nf = len(me.polygons)
    mi = np.empty(nf, np.int32)
    me.polygons.foreach_get("material_index", mi)
    loop_v = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", loop_v)
    start = np.empty(nf, np.int32)
    me.polygons.foreach_get("loop_start", start)
    tot = np.empty(nf, np.int32)
    me.polygons.foreach_get("loop_total", tot)
    hv = hd.head[loop_v].astype(float)
    frac = np.add.reduceat(hv, start) / tot
    mi[(frac > 0.5) & (mi == 0)] = k
    me.polygons.foreach_set("material_index", mi)
    me.update()
    return mat


# ---------------------------------------------------------------------------------------------- pieces
def vertex_normals(ob):
    me = ob.data
    N = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("normal", N)
    return N.reshape(-1, 3)


def poisson(P, r, rng, prio=None):
    """Pick points at least r apart (greedy, in random or priority order)."""
    order = rng.permutation(len(P)) if prio is None else np.argsort(-prio)
    keep = []
    for i in order:
        if all(np.sum((P[i] - P[j]) ** 2) > r * r for j in keep[-400:]):
            keep.append(i)
    return np.array(keep, int)


def spike_mesh(bases, dirs, lens, rads, sides_vec, bend, flat=0.45, segs=5, nsides=6):
    """Curved, slightly flattened cones. Returns verts, faces and a 0 (base) to 1 (tip) value per vertex."""
    V, F, T = [], [], []
    for b, d, L, r, sv, bd in zip(bases, dirs, lens, rads, sides_vec, bend):
        d = d / np.linalg.norm(d)
        a = sv - d * (sv @ d)
        a /= np.linalg.norm(a)
        c = np.cross(d, a)
        start = len(V)
        for k in range(segs + 1):
            u = k / segs
            # the spine curves toward bd (back and out) as it goes
            spine = b + d * L * u + bd * L * 0.35 * u * u
            rr = r * (1 - u) ** 1.15
            if k == segs:
                V.append(spine)
                T.append(1.0)
                break
            for j in range(nsides):
                ang = 2 * math.pi * j / nsides
                V.append(spine + rr * (math.cos(ang) * a + flat * math.sin(ang) * c))
                T.append(u)
        for k in range(segs - 1):
            for j in range(nsides):
                i0 = start + k * nsides + j
                i1 = start + k * nsides + (j + 1) % nsides
                F.append((i0, i1, i1 + nsides, i0 + nsides))
        tip = start + segs * nsides
        for j in range(nsides):
            i0 = start + (segs - 1) * nsides + j
            i1 = start + (segs - 1) * nsides + (j + 1) % nsides
            F.append((i0, i1, tip))
        # base cap (sunk into the skin)
        F.append(tuple(start + j for j in reversed(range(nsides))))
    return np.array(V), F, np.array(T)


def spike_material(name="OBE Fire Spike"):
    """Red at the root like the head skin, darkening to a brown-red tip, a fine grain along the length."""
    import bpy

    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "spike_t"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (0.80, 0.06, 0.015, 1)
    el[1].position, el[1].color = 1.0, (0.16, 0.02, 0.01, 1)
    mid = el.new(0.55)
    mid.color = (0.55, 0.035, 0.012, 1)
    nt.links.new(at.outputs["Fac"], ramp.inputs["Fac"])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.inputs["Scale"].default_value = 30
    wave.inputs["Distortion"].default_value = 4
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 0.25
    nt.links.new(ramp.outputs["Color"], mix.inputs["A"])
    nt.links.new(wave.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Specular IOR Level"].default_value = 0.3
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.4
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def add_piece(hd, name, V, F, T, src_idx, mat):
    """A new head piece that follows the rig: Armature modifier plus the weights of the nearest head
    vertex (src_idx gives that vertex for every new vertex)."""
    import bpy

    old = bpy.data.objects.get(name)
    if old:
        bpy.data.objects.remove(old)
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in V], [], F)
    me.update()
    at = me.attributes.new("spike_t", "FLOAT", "POINT")
    at.data.foreach_set("value", T.astype(np.float32))
    ob = bpy.data.objects.new(name, me)
    hd.ob.users_collection[0].objects.link(ob)
    ob.data.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    src = hd.ob.data
    groups = {}
    for i, si in enumerate(src_idx):
        for g in src.vertices[int(si)].groups:
            nm = hd.gnames[g.group]
            if nm not in groups:
                groups[nm] = ob.vertex_groups.new(name=nm)
            groups[nm].add([i], g.weight, "REPLACE")
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = hd.arm
    return ob


def step_crown(hd, seed=3):
    """The sheet's crown: blade spikes round the back of the skull and the brow, cheek frills
    sweeping back along the jaw, all leaning back like the sheet's."""
    rng = np.random.default_rng(seed)
    N = vertex_normals(hd.ob)
    idx = np.where(hd.head)[0]
    P, Nn = hd.W[idx], N[idx]
    t = hd.t(P)
    side = P @ hd.s
    rel = P - hd.eye_c
    hgt = rel @ hd.up
    k = float(arg("--crown-len", 1.0))
    sel = []
    # crown and brow: upper back of the head, normals up, out or back
    crown = (t < 0.62) & (hgt > -0.06) & ((Nn @ hd.up) > -0.1) & ((Nn @ hd.f) < 0.35)
    # cheek frills: lower back of the head on the sides, upper jaw part
    cheek = (t < 0.55) & (hgt < -0.02) & (hgt > -0.32) & (np.abs(Nn @ hd.s) > 0.45) & hd.upper[idx]
    # keep clear of the eyes and the horn roots
    eye_d = np.min(np.linalg.norm(P[:, None] - hd.eye_pts[None, ::8], axis=2), axis=1)
    ok = eye_d > 0.07
    groups = [("crown", crown & ok, 0.085, 0.20 * k, 0.034), ("cheek", cheek & ok, 0.075, 0.17 * k, 0.030)]
    bases, dirs, lens, rads, svs, bends, src = [], [], [], [], [], [], []
    for gname, m, spacing, L, r in groups:
        cand = np.where(m)[0]
        pick = cand[poisson(P[cand], spacing, rng)]
        for i in pick:
            n = Nn[i]
            back = -hd.f
            sgn = 1.0 if side[i] >= 0 else -1.0
            if gname == "crown":
                d = 0.55 * n + 0.9 * back + 0.35 * hd.up
            else:
                d = 0.6 * n + 1.0 * back - 0.25 * hd.up
            d /= np.linalg.norm(d)
            # longer toward the back and the top, shorter near the brow
            grow = 0.55 + 0.9 * (1 - t[i] / 0.62) if gname == "crown" else 0.7 + 0.6 * (1 - t[i] / 0.55)
            ll = L * grow * rng.uniform(0.75, 1.2)
            bases.append(P[i] - n * 0.012)
            dirs.append(d)
            lens.append(ll)
            rads.append(r * rng.uniform(0.8, 1.2) * (0.8 + 0.4 * grow))
            svs.append(hd.s * sgn)
            bends.append(back * 0.6 + n * 0.2 + (hd.up * 0.3 if gname == "crown" else -hd.up * 0.2))
            src.append(idx[i])
    V, F, T = spike_mesh(np.array(bases), np.array(dirs), lens, rads, np.array(svs), np.array(bends))
    nv = 6 * 5 + 1
    src_v = np.repeat(np.array(src), nv)
    print(f"crown: {len(bases)} spikes")
    return add_piece(hd, "Fire_Dragon_Crown", V, F, T, src_v, spike_material())


STEPS = {"colour": step_colour, "crown": step_crown}


def main():
    import bpy

    ob, arm = open_scene(arg("--blend"))
    hd = Head(ob, arm)
    for st in [s for s in arg("--steps", "").split(",") if s]:
        print("step", st)
        STEPS[st](hd)
        hd = Head(ob, arm)
    bpy.ops.wm.save_as_mainfile(filepath=arg("--out"), compress=False)


if __name__ == "__main__":
    main()
