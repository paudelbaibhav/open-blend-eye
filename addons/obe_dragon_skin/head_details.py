"""OBE Dragon Skin, head details (build log step 29): make the fire dragon's head look like its
close-up sheet.

Every step works on the head only (the mesh's "Head" part and new head pieces) and keeps the rig:
the head's own vertices keep their weights, and new pieces (crown spikes, cheek frills, teeth) are
separate objects named Fire_Dragon_* with the same Armature modifier and weights copied from the
nearest head vertex, so they follow the Head and Jaw bones.

    python models/fire_head.py --blend IN.blend --out OUT.blend   (KEPT steps)
    python models/fire_head.py --blend IN.blend --out OUT.blend --steps colour,crown --crown-len 1.2

In Blender: Object > OBE Dragon Skin > Fire Head Details runs the KEPT steps on the active creature.
Options are read from the command line (--name value) and fall back to the tuned defaults.

Each step was kept only if the look-alike check (openblendeye/look_alike.py) scored the head views
higher with it than without it; see docs/BUILD_LOG.md step 29.
"""

import math
import os
import sys

import numpy as np

# the steps that raised the look-alike score, in the order they run (the snout reshapes the skin,
# so the pieces that sit on it come after). horn lift, neck frills and the eye were tried and dropped.
REF_L = 1.0890  # the fire dragon's head length (back of skull to snout tip), the unit for all sizes

# the reference sheet (sheet_match.Sheet) the colours come from; None = the fire values found by hand
SHEET = None


def sheet_ramp():
    """Four skin colours light to dark: from the sheet when there is one."""
    if SHEET is not None:
        cols, _ = SHEET.skin_ramp()
        g = fval("--skin-gain", 1.0)
        return [tuple(float(min(v * g, 1.0)) for v in c) for c in cols]
    return [(0.86, 0.10, 0.02), (0.68, 0.035, 0.012), (0.45, 0.018, 0.008), (0.28, 0.012, 0.006)]


def sheet_pick(name, fallback, gain=1.0):
    c = SHEET.pick(name) if SHEET is not None else None
    if c is None:
        return tuple(fallback)
    return tuple(float(min(v * gain, 1.0)) for v in c)


KEPT = ["colour", "horn", "snout", "mouth", "teeth", "crown"]


# a sheet's recipe: tuned settings by name ("--hue": 0.485), set by run() or --recipe; the command line wins
RECIPE = {}


def arg(name, default=None):
    if name in sys.argv:
        return sys.argv[sys.argv.index(name) + 1]
    return RECIPE.get(name, default)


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
        # work in fire-head units: scale about the eye so every head is as long as the fire dragon's,
        # then the lengths in the steps (spike size, spacing, bands) fit any creature's head
        self.U = self.L / REF_L
        if abs(self.U - 1) > 1e-9:
            self.W = self.unit(self.W)
            self.eye_pts = self.unit(E)
            H = self.W[self.head]
            self.tip, self.back = (H @ self.f).max(), (H @ self.f).min()
            self.L = self.tip - self.back
        jaw = self.head & (self.w["Jaw"] > 0.5)
        up_ = self.head & (self.w["Jaw"] < 0.5)
        self.jaw, self.upper = jaw, up_
        self.centre_x = 0.0

    def t(self, P):
        """0 at the back of the skull, 1 at the snout tip."""
        return (P @ self.f - self.back) / self.L

    def unit(self, P):
        """World points to fire-head units (about the eye)."""
        return self.eye_c + (np.asarray(P) - self.eye_c) / self.U

    def real(self, P):
        """Fire-head units back to world points."""
        return self.eye_c + (np.asarray(P) - self.eye_c) * self.U

    def write(self, W):
        """Put new world positions (all vertices) back into the mesh."""
        W = self.real(W)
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
            cols = list(zip((0.0, 0.38, 0.75, 1.0), sheet_ramp()))
            _unused = [(0.0, (0.86, 0.10, 0.02)), (0.38, (0.68, 0.035, 0.012)), (0.75, (0.45, 0.018, 0.008)),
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
    hsv.inputs["Hue"].default_value = fval("--hue", 0.485)  # 0.5 = no shift; lower = redder (0.47 went pink)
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
    flat = float(arg("--flat", flat))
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
    if SHEET is not None:
        r = sheet_ramp()
        c0, c1, c2 = r[0], r[1], tuple(v * 2.0 for v in r[3])
    else:
        c0, c1, c2 = (0.80, 0.06, 0.015), (0.55, 0.035, 0.012), (0.16, 0.02, 0.01)
    el[0].position, el[0].color = 0.0, (*c0, 1)
    el[1].position, el[1].color = 1.0, (*c2, 1)
    mid = el.new(0.55)
    mid.color = (*c1, 1)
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
    V = hd.real(V)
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
    k = float(arg("--crown-len", 1.5))
    sel = []
    # crown and brow: upper back of the head, normals up, out or back
    crown = (t < 0.62) & (hgt > -0.06) & ((Nn @ hd.up) > -0.1) & ((Nn @ hd.f) < 0.35)
    # cheek frills: lower back of the head on the sides, upper jaw part
    cheek = (t < 0.55) & (hgt < -0.02) & (hgt > -0.32) & (np.abs(Nn @ hd.s) > 0.45) & hd.upper[idx]
    # keep clear of the eyes and the horn roots
    eye_d = np.min(np.linalg.norm(P[:, None] - hd.eye_pts[None, ::8], axis=2), axis=1)
    ok = eye_d > 0.07
    sp, rk = float(arg("--crown-space", 0.11)), float(arg("--crown-rad", 1.8))
    groups = [("crown", crown & ok, sp, 0.20 * k, 0.034 * rk), ("cheek", cheek & ok, sp * 0.9, 0.17 * k, 0.030 * rk)]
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
                d = float(arg("--cheek-out", 0.6)) * n + 1.0 * back - 0.25 * hd.up
            d /= np.linalg.norm(d)
            # longer toward the back and the top, shorter near the brow
            grow = 0.55 + 0.9 * (1 - t[i] / 0.62) if gname == "crown" else 0.7 + 0.6 * (1 - t[i] / 0.55)
            ll = L * grow * rng.uniform(0.75, 1.2)
            bases.append(P[i] - n * 0.012)
            dirs.append(d)
            lens.append(ll)
            rads.append(r * rng.uniform(0.8, 1.2) * (0.8 + 0.4 * grow))
            svs.append(hd.s * sgn if "--no-blade" in sys.argv else np.cross(n, d))
            bends.append(back * 0.6 + n * 0.2 + (hd.up * 0.3 if gname == "crown" else -hd.up * 0.2))
            src.append(idx[i])
    V, F, T = spike_mesh(np.array(bases), np.array(dirs), lens, rads, np.array(svs), np.array(bends), flat=0.35)
    nv = 6 * 5 + 1
    src_v = np.repeat(np.array(src), nv)
    print(f"crown: {len(bases)} spikes")
    return add_piece(hd, "Fire_Dragon_Crown", V, F, T, src_v, spike_material())


def step_frills(hd):
    """The sheet's crest in neat rows (build log step 31): the crown spikes and cheek frills set out
    along rows that run back over the skull and down the cheeks, every spike in a row leaning the
    same way and growing toward the back, so they fan out like the sheet's and don't cluster.
    A row is an angle round the head's cross-section (0 = the top midline, 90 = the side)."""
    N = vertex_normals(hd.ob)
    idx = np.where(hd.head & (hd.part == hd.pn.index("Head")))[0]
    P, Nn = hd.W[idx], N[idx]
    t = hd.t(P)
    side = P @ hd.s
    cx = float(np.median(side))
    hgt = (P - hd.eye_c) @ hd.up
    eye_d = np.min(np.linalg.norm(P[:, None] - hd.eye_pts[None, ::8], axis=2), axis=1)
    horn = np.isin(hd.part, [hd.pn.index("Horn_L"), hd.pn.index("Horn_R")])
    hp = hd.W[horn][::16]
    horn_d = np.min(np.linalg.norm(P[:, None] - hp[None], axis=2), axis=1)
    ok = (eye_d > float(arg("--frill-eye", 0.08))) & (horn_d > 0.05)
    k = fval("--crown-len", 1.5)
    rk = fval("--crown-rad", 1.8)
    back = -hd.f
    # rows: (angle round the head in degrees, t from, t to, spikes per row, length, lean: how much
    # the spike follows the skin normal against lying back)
    rows = [(0, 0.48, 0.0, 7, 0.28, 0.4), (24, 0.46, 0.0, 7, 0.26, 0.45), (50, 0.44, 0.02, 6, 0.22, 0.55),
            (80, 0.40, 0.02, 6, 0.19, 0.75), (108, 0.36, 0.04, 5, 0.16, 0.8)]
    bases, dirs, lens, rads, svs, bends, src = [], [], [], [], [], [], []
    for ang, t0, t1, n, L, lean in rows:
        for sgn in ((1.0,) if ang == 0 else (1.0, -1.0)):
            for j, tt in enumerate(np.linspace(t0, t1, n)):
                band = ok & (np.abs(t - tt) < 0.025)
                if band.sum() < 8:
                    continue
                bi = np.where(band)[0]
                ch = float(np.median(hgt[bi]))
                th = np.degrees(np.arctan2((side[bi] - cx) * sgn, hgt[bi] - ch))
                rr = np.hypot(side[bi] - cx, hgt[bi] - ch)
                near = np.abs(th - ang) < 8
                if not near.any():
                    continue
                c = bi[near][np.argmax(rr[near])]
                nrm = Nn[c]
                g = j / max(n - 1, 1)                    # 0 at the front of the row, 1 at the back
                d = lean * nrm + (1.0 - 0.3 * lean) * back + (0.25 if ang < 60 else -0.15) * hd.up
                d /= np.linalg.norm(d)
                bases.append(P[c] - nrm * 0.012)
                dirs.append(d)
                lens.append(L * k * (0.55 + 0.75 * g))
                rads.append(0.03 * rk * (0.7 + 0.5 * g))
                svs.append(np.cross(nrm, d))
                bends.append(back * 0.6 + (hd.up * 0.3 if ang < 60 else -hd.up * 0.2))
                src.append(idx[c])
    V, F, T = spike_mesh(np.array(bases), np.array(dirs), lens, rads, np.array(svs), np.array(bends), flat=0.35)
    nv = 6 * 5 + 1
    print(f"frills: {len(bases)} spikes in rows")
    return add_piece(hd, "Fire_Dragon_Crown", V, F, T, np.repeat(np.array(src), nv), spike_material())


def rot(v, axis, ang):
    """Rodrigues rotation of rows of v about a unit axis by per-row angles."""
    ang = np.asarray(ang)[:, None]
    k = axis / np.linalg.norm(axis)
    return v * np.cos(ang) + np.cross(k, v) * np.sin(ang) + np.outer(v @ k, k) * (1 - np.cos(ang))


def step_horn(hd):
    """The sheet's horns: dark brown, rising from the skull then sweeping back with the tips
    curling up. Lift each horn about its root and bend it more toward the tip."""
    import bpy

    me = hd.ob.data
    tipa = np.empty(len(me.vertices))
    me.attributes["tip"].data.foreach_get("value", tipa)
    lift, bend = fval("--horn-lift", 0.0), fval("--horn-bend", 0.0)  # lifting scored lower (framing), see lessons
    W = hd.W.copy()
    for nm in ("Horn_L", "Horn_R"):
        m = hd.part == hd.pn.index(nm)
        u = tipa[m]
        u = (u - u.min()) / max(u.max() - u.min(), 1e-6)
        P = W[m]
        root = P[u < 0.05].mean(0)
        # lift: turn "back" toward "up" about the side axis (same sense both sides)
        ang = lift * np.ones(len(P)) + bend * u ** 1.5
        W[m] = root + rot(P - root, hd.s, ang)
    hd.write(W)
    mat = bpy.data.materials["OBE Fire Horn"]
    nt = mat.node_tree
    r = nt.nodes["Color Ramp"].color_ramp.elements
    r[0].color = (*sheet_pick("horn", (0.05, 0.022, 0.01), 0.8), 1)
    r[1].color = (*sheet_pick("horn", (0.30, 0.15, 0.06), fval("--horn-light", 4.5)), 1)
    mix = nt.nodes["Mix.001"]
    for i in mix.inputs:
        if i.name == "B" and i.type == "RGBA" and not i.is_linked:
            i.default_value = (*sheet_pick("horn", (0.42, 0.24, 0.11), 6.0), 1)
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = 0.4
    bs.inputs["Coat Weight"].default_value = 0.0
    bs.inputs["Specular IOR Level"].default_value = 0.3


def face_data(hd):
    me = hd.ob.data
    nf = len(me.polygons)
    loop_start = np.empty(nf, np.int32); me.polygons.foreach_get("loop_start", loop_start)
    loop_tot = np.empty(nf, np.int32); me.polygons.foreach_get("loop_total", loop_tot)
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", lv)
    face_of_loop = np.repeat(np.arange(nf), loop_tot)
    cnt = np.bincount(face_of_loop, minlength=nf)
    C = np.zeros((nf, 3))
    for k in range(3):
        C[:, k] = np.bincount(face_of_loop, hd.W[lv, k], nf) / cnt
    jw = np.bincount(face_of_loop, hd.w["Jaw"][lv], nf) / cnt
    hp = np.bincount(face_of_loop, hd.head[lv].astype(float), nf) / cnt
    # world normals from the rest-pose points (first three corners)
    a, b, c = hd.W[lv[loop_start]], hd.W[lv[loop_start + 1]], hd.W[lv[loop_start + 2]]
    Nf = np.cross(b - a, c - a)
    Nf /= np.linalg.norm(Nf, axis=1, keepdims=True) + 1e-12
    return C, Nf, jw, hp, lv, loop_start, loop_tot


def mouth_faces(hd):
    """The plate inside the mouth (palate/tongue sheet between the jaws). The rest of the inside is
    the back of the skin (the jaw is an open cup, the upper head an open tube), coloured in the shader."""
    C, Nf, jw, hp, lv, ls, lt = face_data(hd)
    t = hd.t(C)
    hgt = (C - hd.eye_c) @ hd.up
    side = C @ hd.s
    m = (hp > 0.99) & (t > 0.3) & (hgt < -0.2) & (jw < 0.5) & (np.abs(Nf @ hd.up) > 0.7) & (np.abs(side) < 0.15)
    return m, C, Nf, jw, t


def mouth_material():
    import bpy

    mat = bpy.data.materials.get("OBE Fire Mouth") or bpy.data.materials.new("OBE Fire Mouth")
    mat.use_nodes = True
    nt = mat.node_tree
    bs = nt.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*sheet_pick("mouth", (0.42, 0.05, 0.05), fval("--mouth-gain", 2.5)), 1)
    bs.inputs["Roughness"].default_value = 0.28
    bs.inputs["Subsurface Weight"].default_value = 0.25
    bs.inputs["Subsurface Radius"].default_value = (0.4, 0.08, 0.05)
    bs.inputs["Subsurface Scale"].default_value = 0.02
    return mat


def step_mouth(hd):
    """The sheet's open mouth: a dark wet red inside (not the belly's orange)."""
    me = hd.ob.data
    m, *_ = mouth_faces(hd)
    mat = mouth_material()
    if mat.name not in [s.material.name for s in hd.ob.material_slots if s.material]:
        me.materials.append(mat)
    k = [s.material.name for s in hd.ob.material_slots].index(mat.name)
    mi = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("material_index", mi)
    mi[m] = k
    me.polygons.foreach_set("material_index", mi)
    me.update()
    print("mouth faces", int(m.sum()))
    # inside of the skin (seen through the open mouth): the mouth's red, not the belly's orange
    import bpy

    nt = bpy.data.materials["OBE Fire Head Skin"].node_tree
    if "OBE Backface" not in nt.nodes:
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        geo.name = "OBE Backface"
        bs = nt.nodes["Principled BSDF"]
        src = bs.inputs["Base Color"].links[0].from_socket
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.name = "OBE Mouth Mix"
        nt.links.new(geo.outputs["Backfacing"], mix.inputs["Factor"])
        nt.links.new(src, mix.inputs[6])
        mix.inputs[7].default_value = mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value
        nt.links.new(mix.outputs[2], bs.inputs["Base Color"])
        # no glowing cracks inside the mouth
        if bs.inputs["Emission Color"].links:
            esrc = bs.inputs["Emission Color"].links[0].from_socket
            em = nt.nodes.new("ShaderNodeMix")
            em.data_type = "RGBA"
            nt.links.new(geo.outputs["Backfacing"], em.inputs["Factor"])
            nt.links.new(esrc, em.inputs[6])
            em.inputs[7].default_value = (0, 0, 0, 1)
            nt.links.new(em.outputs[2], bs.inputs["Emission Color"])


def lip_lines(hd):
    """The rims of the mouth: in thin slices along the head, the lowest point of the upper head and
    the highest point of the jaw on each side."""
    idx = np.where(hd.head)[0]
    P = hd.W[idx]
    t = hd.t(P)
    hgt = (P - hd.eye_c) @ hd.up
    side = P @ hd.s
    jaw = hd.w["Jaw"][idx] > 0.5
    ups, los = [], []
    tb = np.floor(t / 0.012).astype(int)
    for b in np.unique(tb[t > 0.3]):
        for sg in (-1, 1):
            k = (tb == b) & (side * sg > 0.03) & (hgt < -0.1)
            ku, kl = k & ~jaw, k & jaw
            if ku.any():
                ups.append(idx[ku][np.argmin(hgt[ku])])
            if kl.any():
                los.append(idx[kl][np.argmax(hgt[kl])])
    return np.array(ups), np.array(los)


def tooth_material():
    import bpy

    mat = bpy.data.materials.get("OBE Fire Tooth") or bpy.data.materials.new("OBE Fire Tooth")
    mat.use_nodes = True
    nt = mat.node_tree
    bs = nt.nodes["Principled BSDF"]
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "spike_t"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*sheet_pick("tooth", (0.55, 0.42, 0.25), 0.6), 1)
    ramp.color_ramp.elements[1].position = 0.35
    ramp.color_ramp.elements[1].color = (*sheet_pick("tooth", (0.92, 0.86, 0.70)), 1)
    nt.links.new(at.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.3
    return mat


def step_teeth(hd, seed=5):
    """The sheet's teeth: a row of sharp ivory teeth on both rims, long fangs near the front."""
    rng = np.random.default_rng(seed)
    up_v, lo_v = lip_lines(hd)
    k = fval("--tooth-len", 1.7)
    cx_mid = float(np.median(hd.W[hd.head] @ hd.s))
    bases, dirs, lens, rads, svs, bends, src = [], [], [], [], [], [], []
    for vs, sgn in ((up_v, -1.0), (lo_v, 1.0)):
        P = hd.W[vs]
        t = hd.t(P)
        m = t > 0.42
        if sgn < 0:
            # at the very front the upper rim climbs the nose pad (the lowest skin of a thin slice
            # there is the snout's front face): no teeth up there, only along the real lip
            h = (P - hd.eye_c) @ hd.up
            m &= h < np.median(h[m & (t > 0.7)]) + fval("--lip-climb", 0.03)
        if sgn > 0:
            # lower teeth only where the upper jaw is over them: past the upper lip's front they
            # would stand up in front of the nose like tusks
            m &= t < hd.t(hd.W[up_v]).max() - fval("--tooth-front", 0.03)
        vs, P, t = vs[m], P[m], t[m]
        pick = poisson(P, fval("--tooth-space", 0.045), rng)
        for i in pick:
            side = np.sign(P[i] @ hd.s + 1e-9)
            inward = -side * hd.s
            fang = np.exp(-((t[i] - 0.86) / 0.04) ** 2)
            L = k * (0.045 + 0.02 * (t[i] - 0.42) / 0.5 + (fval("--fang", 0.075) if sgn < 0 else fval("--lower-fang", fval("--fang", 0.075))) * fang) * rng.uniform(0.85, 1.15)
            d = sgn * hd.up + 0.15 * hd.f + 0.1 * inward
            # --tooth-in sets the teeth further inside the lips, so they sit in the mouth, not like tusks
            base = P[i] + inward * fval("--tooth-in", 0.012) - sgn * hd.up * 0.01
            if sgn > 0:
                # a lower tooth stands inside the upper lip's line: where the chin is wider than the
                # snout it would rise in front of the upper jaw, so pull it in to the upper rim's width
                U = hd.W[up_v]
                same = (U @ hd.s) * side > 0
                j = np.argmin(np.abs(hd.t(U[same]) - t[i]))
                w_up = abs(float(U[same][j] @ hd.s) - cx_mid) - fval("--tooth-in", 0.012) - 0.01
                w_lo = abs(float(base @ hd.s) - cx_mid)
                if w_lo > w_up:
                    base = base - side * (w_lo - w_up) * hd.s
            bases.append(base)
            dirs.append(d / np.linalg.norm(d))
            lens.append(L)
            rads.append(fval("--tooth-rad", 1.4) * (0.011 + 0.008 * fang))
            svs.append(hd.f)
            bends.append(-hd.f * 0.3)
            src.append(vs[i])
    V, F, T = spike_mesh(np.array(bases), np.array(dirs), lens, rads, np.array(svs), np.array(bends), flat=0.75)
    nv = 6 * 5 + 1
    print(f"teeth: {len(bases)}")
    return add_piece(hd, "Fire_Dragon_Teeth", V, F, T, np.repeat(np.array(src), nv), tooth_material())


def smooth01(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def step_snout(hd):
    """The sheet's snout is shorter and much deeper than ours (depth about the tip-to-eye length,
    ours about half). Ahead of the eye: pull the snout back toward the eye and stretch it up and
    down from the lip line, more toward the tip. The eye and everything behind it stay put."""
    W = hd.W.copy()
    m = hd.head
    P = W[m]
    e = (P - hd.eye_c) @ hd.f                     # ahead of the eye (>0)
    hgt = (P - hd.eye_c) @ hd.up
    E = ((hd.W[hd.head] - hd.eye_c) @ hd.f).max()  # eye to snout tip
    u = smooth01(e / E)                            # 0 at the eye, 1 at the tip
    w0 = smooth01((e + 0.06) / 0.06)               # fade in just behind the eye
    up_v, lo_v = lip_lines(hd)
    lip = np.median(np.r_[(hd.W[up_v] - hd.eye_c) @ hd.up, (hd.W[lo_v] - hd.eye_c) @ hd.up])
    short, du, dj = fval("--snout-short", 0.85), fval("--snout-deep", 1.2), fval("--jaw-deep", 1.0)
    jaw = hd.w["Jaw"][m]
    rel = hgt - lip
    fu = 1 + (du - 1) * u * w0
    fj = 1 + (dj - 1) * u * w0
    new_rel = np.where(rel > 0, rel * fu, rel * fj)
    # the jaw's own rim sits a little above the lip line: keep jaw points on the jaw side
    new_e = np.where(e > 0, e * (1 + (short - 1) * w0), e)
    P2 = P + np.outer(new_e - e, hd.f) + np.outer(new_rel - rel, hd.up)
    W[m] = P2
    hd.write(W)
    print(f"snout: lip {lip:.3f}, eye-tip {E:.3f} -> {E * short:.3f}")


def step_neck(hd, seed=11):
    """The sheet's neck frills: a row of big blade spikes down the back of the neck (with a
    smaller row each side), longest next to the skull. New pieces only: the neck's skin is not
    touched."""
    import bpy

    rng = np.random.default_rng(seed)
    me = hd.ob.data
    dors = np.empty(len(me.vertices)); me.attributes["dorsal"].data.foreach_get("value", dors)
    su = np.empty(len(me.vertices)); me.attributes["spine_u"].data.foreach_get("value", su)
    N = vertex_normals(hd.ob)
    A = np.array(hd.arm.matrix_world)
    root = hd.unit(A[:3, :3] @ np.array(hd.arm.data.bones["Head"].head_local) + A[:3, 3])
    body = hd.part == hd.pn.index("Body")
    reach = fval("--neck-reach", 1.6)
    near = body & (np.linalg.norm(hd.W - root, axis=1) < reach) & ((hd.W - root) @ hd.f < 0.05)
    k = fval("--neck-len", 1.0)
    bases, dirs, lens, rads, svs, bends, src = [], [], [], [], [], [], []
    for row, lo, hi, L0, r0, sp in (("mid", 0.88, 1.01, 0.34, 0.05, 0.1), ("side", 0.45, 0.6, 0.16, 0.028, 0.09)):
        cand = np.where(near & (dors > lo) & (dors <= hi))[0]
        if not len(cand):
            continue
        su_c = su[cand]
        # head end = the su closest to the skull
        d_root = np.linalg.norm(hd.W[cand] - root, axis=1)
        head_su = su_c[np.argmin(d_root)]
        sgn = 1.0 if su_c.mean() > head_su else -1.0
        pick = cand[poisson(hd.W[cand], sp, rng, prio=-np.abs(su_c - head_su) + rng.uniform(0, 0.02, len(cand)))]
        span = np.abs(su[cand] - head_su).max()
        for i in pick:
            a = abs(su[i] - head_su) / max(span, 1e-6)  # 0 at the skull, 1 far down the neck
            # along the neck, away from the head: nearest point a bit further down
            far = cand[(sgn * (su[cand] - su[i]) > 0.02) & (sgn * (su[cand] - su[i]) < 0.08)]
            tang = (hd.W[far].mean(0) - hd.W[i]) if len(far) else -hd.f
            tang /= np.linalg.norm(tang) + 1e-9
            n = N[i]
            d = 0.7 * n + 0.8 * tang
            d /= np.linalg.norm(d)
            bases.append(hd.W[i] - n * 0.015)
            dirs.append(d)
            lens.append(k * L0 * (1.0 - 0.5 * a) * rng.uniform(0.85, 1.15))
            rads.append(r0 * (1.0 - 0.35 * a) * rng.uniform(0.85, 1.15))
            svs.append(np.cross(n, d))
            bends.append(tang * 0.6)
            src.append(i)
    V, F, T = spike_mesh(np.array(bases), np.array(dirs), lens, rads, np.array(svs), np.array(bends), flat=0.35)
    print(f"neck: {len(bases)} spikes")
    return add_piece(hd, "Fire_Dragon_Neck_Frills", V, F, T, np.repeat(np.array(src), 6 * 5 + 1), spike_material())


def step_eye(hd):
    """The sheet's eye: a bright gold-orange iris that glows, a thin black slit."""
    import bpy

    nt = bpy.data.materials["OBE Fire Head Skin"].node_tree
    for n in nt.nodes:
        if n.type == "GROUP" and n.node_tree and n.node_tree.name == "OBE Creature Eye":
            n.inputs["Iris Color"].default_value = (1.0, 0.62, 0.05, 1)
            n.inputs["Outer Color"].default_value = (0.9, 0.22, 0.0, 1)
            n.inputs["Pupil Width"].default_value = fval("--pupil", 0.07)
            n.inputs["Glow"].default_value = fval("--eye-glow", 1.6)


STEPS = {"colour": step_colour, "crown": step_crown, "horn": step_horn, "mouth": step_mouth, "teeth": step_teeth, "snout": step_snout, "neck": step_neck, "eye": step_eye}


def run(ob, arm, steps, sheet=None, recipe=None):
    """Run head steps on a rigged creature. sheet: a sheet_match.Sheet to take colours from (None =
    the fire values found by hand). The rig is left in its rest pose state as it was found."""
    global SHEET, RECIPE
    SHEET = sheet
    RECIPE = dict(recipe or {})
    pose = arm.data.pose_position
    hd = Head(ob, arm)
    for st in steps:
        print("step", st)
        STEPS[st](hd)
        hd = Head(ob, arm)
    arm.data.pose_position = pose


def main():
    import bpy

    ob, arm = open_scene(arg("--blend"))
    sheet = None
    if arg("--sheet"):
        try:
            from . import sheet_match
        except ImportError:
            import sheet_match
        sheet = sheet_match.Sheet(arg("--sheet"), arg("--layout"))
    recipe = {}
    if arg("--recipe"):
        import json

        with open(arg("--recipe")) as fh:
            recipe = json.load(fh).get("settings", {})
    global RECIPE
    RECIPE = recipe
    run(ob, arm, [s for s in arg("--steps", ",".join(KEPT)).split(",") if s], sheet, recipe)
    bpy.ops.wm.save_as_mainfile(filepath=arg("--out"), compress=False)


if __name__ == "__main__":
    main()
