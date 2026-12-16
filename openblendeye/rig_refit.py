"""Rig refit: the bones and the fight animation of an old rig moved onto a new model (build log step 46).

The Dec 13 fight was animated on rigs that belong to the old gray dragons. The locked dragons are new
models with new proportions, so their bones are placed again from what their own builders know:

  skeleton   bone heads and tails from the model's build data (the fire dragon's trace in
             models/clay_dragon.py, the storm dragon's plan file), with the OLD rig's bone names and
             parents, so every channel of the old animation has a bone to land on
  skin       Blender's bone heat on a voxel proxy of the clay body (the full skin is a million points,
             too many for heat), copied to the skin and the small parts by nearest surface; the wing
             membrane and fingers get weights between their finger bones; rigid parts (teeth, horns,
             eyes) go whole to their bone
  retarget   per frame, each new bone takes the old bone's turn away from its rest in WORLD space
             (old pose x old rest^-1 x new rest), so bone rolls and rest angles of the two rigs never
             have to agree; positions follow the new bone lengths down the hierarchy. The body root
             keeps the old choreography: the fire dragon's feet stay centred where the old feet were,
             and the storm dragon's spine is laid along the old spine's path, bone by bone, with the
             roll carried from the old bone at the same place on the path
  ground     on frames where the old fire dragon stands, its body is lifted or lowered so the lowest
             toe sits where the old lowest toe sat

    python -m openblendeye.rig_refit --old old_motion.npz --env env.blend --fire fire.blend
        --storm storm.blend --plan plans/storm.json --out preview.blend

The old motion is dumped once from the fight file by models/dump_motion.py (world matrices of every
bone on every frame, IK solved).
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)


def _u(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def resample(P, n):
    """n+1 points evenly spaced by arc length along the polyline P."""
    P = np.asarray(P, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    s = np.linspace(0, d[-1], n + 1)
    return np.array([np.interp(s, d, P[:, i]) for i in range(3)]).T


def cut(C, a, b):
    """The part of the dense curve C between the points nearest to a and b, a and b included."""
    i, j = (int(np.argmin(np.linalg.norm(C - np.asarray(p), axis=1))) for p in (a, b))
    lo, hi = sorted((i, j))
    seg = list(C[lo:hi + 1])
    if i > j:
        seg = seg[::-1]
    return np.array([a] + seg[1:-1] + [b])


# ---------------------------------------------------------------- skeletons (pure numpy)
# a skeleton is {bone: (head, tail, parent, deform)} in the model's own space (faces -Y, ground z 0)

def fire_skeleton():
    sys.path.insert(0, os.path.join(ROOT, "models"))
    import clay_dragon as CD
    K = dict(CD.KNOBS)
    W = CD.W
    sk = {}

    def b(n, h, t, p, d=True):
        sk[n] = (np.asarray(h, float), np.asarray(t, float), p, d)

    C, _ = CD.spine_curve(K)
    nl = [W(*p) for p in CD.neck_line(K)][::-1]          # neck root -> head base
    head_base = nl[-1]
    neck_root = nl[0]
    tail_root = W(318, (394 + 418) / 2)
    cog = np.array((0.0, 0.85, 1.41))
    b("Root", (0, 0, 0), (0, -1, 0), None, False)
    b("COG", cog, cog + (0, 0, 0.6), "Root", False)
    b("Chest", cog, neck_root, "COG")
    for i in range(4):
        b(f"Neck{i + 1}", nl[i], nl[i + 1], "Chest" if i == 0 else f"Neck{i}")
    b("Head", head_base, (0, -1.45, 2.70), "Neck4")
    b("Jaw", (0, -0.82, 2.63), (0, -1.38, 2.55), "Head")
    b("Hips", cog, tail_root, "COG")
    tail = cut(C, tail_root, C[-1])
    tail = np.vstack([tail, C[-1] + _u(C[-1] - C[-12]) * 0.1])
    T = resample(tail, 8)
    for i in range(7):
        b(f"Tail{i + 1}", T[i], T[i + 1], "Hips" if i == 0 else f"Tail{i}")
    b("Spade", T[7], T[8], "Tail7")
    # legs, with the same changes body_clay makes to the trace (elbows out, front feet in)
    for nm, J in CD.LEGS.items():
        side = 1 if nm.endswith("L") else -1
        sfx = ".L" if side > 0 else ".R"
        f = K["hind_in"] if nm.startswith("H") else 1.0
        J = [list(j) for j in J]
        J[1][2] += side * K["elbow_out"]
        if nm.startswith("F"):
            for i in (2, 3, 4):
                J[i][2] *= K["feet_in"]
        P = [W(j[0], j[1], j[2] * f) for j in J]
        mid = (P[3] + P[4]) / 2
        if nm.startswith("F"):
            names, par = ("Front_Upper", "Front_Fore", "Front_Wrist", "Front_Foot", "Front_Toes"), "Chest"
        else:
            names, par = ("Hind_Thigh", "Hind_Shin", "Hind_Hock", "Hind_Foot", "Hind_Toes"), "Hips"
        pts = [P[0], P[1], P[2], P[3], mid, P[4]]
        for i, n in enumerate(names):
            b(n + sfx, pts[i], pts[i + 1], par if i == 0 else names[i - 1] + sfx)
    # wings
    rt, el, wr, tips, _ = CD.wing_pts(K)
    for sd, sfx in ((1, ".L"), (-1, ".R")):
        r, e, w = (W(q[0], q[1], q[2] * sd) for q in (rt, el, wr))
        e, w = (CD.wing_open(q, r, sd, K["wing_open"]) for q in (e, w))
        tp = [CD.wing_open(W(t[0], t[1], t[2] * sd), r, sd, K["wing_open"]) for t in tips]
        tp = [w + (t - w) * K["wing"] for t in tp]
        b("Wing_Arm" + sfx, r, e, "Chest")
        b("Wing_Fore" + sfx, e, w, "Wing_Arm" + sfx)
        for i, t in enumerate(tp):
            m = w + (t - w) * 0.5
            b(f"Wing_F{i + 1}a" + sfx, w, m, "Wing_Fore" + sfx)
            b(f"Wing_F{i + 1}b" + sfx, m, t, f"Wing_F{i + 1}a" + sfx)
        b("Wing_Thumb" + sfx, w, w + np.array((0.04 * sd, -0.12, 0.1)), "Wing_Fore" + sfx)
    return sk


def storm_skeleton(plan):
    from openblendeye.clay import catmull
    from openblendeye.creature import Ruler
    R = Ruler(plan["ruler"])
    sk = {}

    def b(n, h, t, p, d=True):
        sk[n] = (np.asarray(h, float), np.asarray(t, float), p, d)

    sp = [R(x, y) for x, y in plan["trace"]["spine"]]
    C = np.array(catmull(sp, 600))
    J = plan["legs"]["joints"]
    front = (R(*J["FL"][0][:2]) + R(*J["FR"][0][:2])) / 2
    hind = (R(*J["HL"][0][:2]) + R(*J["HR"][0][:2])) / 2
    fi = int(np.argmin(np.abs(C[:, 1] - front[1])))
    hi = int(np.argmin(np.abs(C[:, 1] - hind[1])))
    end = C[-1] + _u(C[-1] - C[-20]) * 0.45            # into the tail tuft
    neck = resample(C[:fi + 1], 9)
    torso = resample(C[fi:hi + 1], 12)
    tail = resample(np.vstack([C[hi:], end]), 8)
    joints = list(neck) + list(torso[1:]) + list(tail[1:])
    for i in range(28):
        b(f"S{i:02d}", joints[i], joints[i + 1], None if i == 0 else f"S{i - 1:02d}")
    b("Tuft", joints[28], joints[29], "S27")
    for nm, Jn in J.items():
        sfx = ".L" if nm.endswith("L") else ".R"
        P = [R(*j) for j in Jn]
        mid = (P[3] + P[4]) / 2
        if nm.startswith("F"):
            names, par = ("Front_Upper", "Front_Fore", "Front_Wrist", "Front_Foot", "Front_Toes"), "S09"
        else:
            names, par = ("Hind_Thigh", "Hind_Shin", "Hind_Hock", "Hind_Foot", "Hind_Toes"), "S21"
        pts = [P[0], P[1], P[2], P[3], mid, P[4]]
        for i, n in enumerate(names):
            b(n + sfx, pts[i], pts[i + 1], par if i == 0 else names[i - 1] + sfx)
    h = plan["head"]
    back, nose = R(*h["back"]), R(*h["nose"])
    b("Head", joints[0], nose + (0, 0, 0.02), "S00")
    hinge = back + (nose - back) * 0.38 + np.array((0, 0, -0.16))
    b("Jaw", hinge, nose + np.array((0, 0.06, -0.12)), "Head")
    for sd, sfx in ((1, ".L"), (-1, ".R")):
        w = [np.array((0.12 * sd, -3.22, 2.74)), np.array((0.5 * sd, -3.05, 2.55)),
             np.array((0.78 * sd, -2.65, 2.2)), np.array((0.95 * sd, -2.2, 1.85))]
        for i in range(3):
            b(f"Whisker{i + 1}" + sfx, w[i], w[i + 1], "Head" if i == 0 else f"Whisker{i}" + sfx)
    return sk


def order(sk):
    """Bone names, parents before children."""
    out, seen = [], set()

    def add(n):
        if n in seen:
            return
        p = sk[n][2]
        if p:
            add(p)
        seen.add(n)
        out.append(n)
    for n in sk:
        add(n)
    return out


def rest_matrices(sk, roll_up=(0, 0, 1)):
    """4x4 rest matrices (Blender's bone matrix_local convention: Y along the bone) with the bone's Z
    turned toward roll_up (toward -Y for bones that point straight up)."""
    M = {}
    for n, (h, t, p, d) in sk.items():
        y = _u(t - h)
        up = np.array(roll_up, float)
        if abs(np.dot(up, y)) > 0.95:
            up = np.array((0, -1.0, 0))
        x = _u(np.cross(y, up))
        z = np.cross(x, y)
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, z, h
        M[n] = m
    return M


# ---------------------------------------------------------------- Blender: armature and skin
def build_armature(name, sk, coll=None):
    import bpy
    from mathutils import Matrix
    arm = bpy.data.armatures.new(name)
    ob = bpy.data.objects.new(name, arm)
    (coll or bpy.context.scene.collection).objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.ops.object.mode_set(mode="EDIT")
    RM = rest_matrices(sk)
    for n in order(sk):
        h, t, p, d = sk[n]
        e = arm.edit_bones.new(n)
        e.head, e.tail = h, t
        z = RM[n][:3, 2]
        e.align_roll(z)
        e.use_deform = d
        if p:
            e.parent = arm.edit_bones[p]
            e.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in ob.pose.bones:
        pb.rotation_mode = "QUATERNION"
    arm.display_type = "STICK"
    return ob


def _vgroups(ob, names):
    for n in names:
        if n not in ob.vertex_groups:
            ob.vertex_groups.new(name=n)


def proxy_heat(rig, body, voxel=0.03, log=print):
    """Bone heat on a voxel proxy of `body`, returned as a new object with the weights."""
    import bpy
    me = body.data.copy()
    px = bpy.data.objects.new(body.name + "_HeatProxy", me)
    bpy.context.scene.collection.objects.link(px)
    for a in list(me.attributes):
        if not a.name.startswith(".") and a.name != "position" and a.domain == "POINT":
            try:
                me.attributes.remove(a)
            except Exception:
                pass
    m = px.modifiers.new("vox", "REMESH")
    m.mode, m.voxel_size = "VOXEL", voxel
    bpy.context.view_layer.objects.active = px
    for o in bpy.context.view_layer.objects:
        o.select_set(o == px)
    bpy.ops.object.modifier_apply(modifier="vox")
    log(f"heat proxy {len(px.data.vertices)} points")
    for o in bpy.context.view_layer.objects:
        o.select_set(o in (px, rig))
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    px.parent = None
    for md in list(px.modifiers):
        px.modifiers.remove(md)
    px.matrix_world = body.matrix_world
    return px


def transfer(src, dst, log=print):
    """Copy every vertex group of src onto dst by the nearest face (interpolated), then apply."""
    import bpy
    _vgroups(dst, [g.name for g in src.vertex_groups])
    m = dst.modifiers.new("wt", "DATA_TRANSFER")
    m.object = src
    m.use_vert_data = True
    m.data_types_verts = {"VGROUP_WEIGHTS"}
    m.vert_mapping = "POLYINTERP_NEAREST"
    m.layers_vgroup_select_src = "ALL"
    m.layers_vgroup_select_dst = "NAME"
    bpy.context.view_layer.objects.active = dst
    for o in bpy.context.view_layer.objects:
        o.select_set(o == dst)
    bpy.ops.object.modifier_apply(modifier="wt")


def set_weights(ob, W, names):
    """W: (n_verts, n_bones) array, rows summing to 1; zero weights are not written."""
    _vgroups(ob, names)
    for j, n in enumerate(names):
        g = ob.vertex_groups[n]
        col = W[:, j]
        idx = np.nonzero(col > 1e-3)[0]
        for w in np.unique(np.round(col[idx], 3)):
            sel = idx[np.round(col[idx], 3) == w]
            g.add(sel.tolist(), float(w), "REPLACE")


def verts(ob):
    co = np.empty(len(ob.data.vertices) * 3)
    ob.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def seg_dist(P, a, b):
    ab = b - a
    t = np.clip(((P - a) @ ab) / max(ab @ ab, 1e-12), 0, 1)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1)


def segment_weights(ob, sk, bones, power=4.0, keep=2):
    """Weights from distance to a set of bone segments: each point between its `keep` nearest bones."""
    P = verts(ob)
    D = np.stack([seg_dist(P, sk[n][0], sk[n][1]) for n in bones], 1) + 1e-3
    W = 1.0 / D ** power
    if keep < len(bones):
        cut_ = -np.sort(-W, axis=1)[:, keep - 1:keep]
        W[W < cut_] = 0
    W /= W.sum(1, keepdims=True)
    set_weights(ob, W, bones)


def _attr(ob, name, default=0.0):
    a = ob.data.attributes.get(name)
    n = len(ob.data.vertices)
    if a is None or a.domain != "POINT":
        return np.full(n, default)
    arr = np.zeros(n)
    a.data.foreach_get("value", arr)
    return arr


def fire_envelope(body, sk, power=4.0, keep=4, chunk=200000, samples=60000, smooth_iters=40, k=10):
    """Skin weights for the fire dragon's clay body without bone heat (the clay body is an open
    shell, so a voxel proxy breaks into hundreds of pieces and heat finds no solution).
    Each point is weighted by inverse distance to the bones it is allowed to follow, from the
    body's own region marks: legs follow their own leg, wing arms their own wing, the head splits
    on the mouth line into Head and Jaw, the rest follows the spine, neck and tail."""
    full = verts(body)
    leg_f, wing_f, head_f = _attr(body, "is_leg"), _attr(body, "is_wing"), _attr(body, "is_head")
    # work on an even sample of the skin, smooth the weights across neighbouring samples (so no seam
    # where one region's bone choice meets the next), then hand each skin point its samples' weights
    from scipy.spatial import cKDTree
    from scipy import sparse
    rng = np.random.default_rng(0)
    pick_s = rng.choice(len(full), min(samples, len(full)), replace=False)
    P = full[pick_s]
    leg, wing, head = leg_f[pick_s], wing_f[pick_s], head_f[pick_s]
    spine = [n for n in ("Chest", "Neck1", "Neck2", "Neck3", "Neck4", "Hips", "Tail1", "Tail2", "Tail3",
                         "Tail4", "Tail5", "Tail6", "Tail7", "Spade") if n in sk]
    limbs = {}
    for sd in (".L", ".R"):
        limbs["F" + sd] = [n + sd for n in ("Front_Upper", "Front_Fore", "Front_Wrist", "Front_Foot", "Front_Toes")]
        limbs["H" + sd] = [n + sd for n in ("Hind_Thigh", "Hind_Shin", "Hind_Hock", "Hind_Foot", "Hind_Toes")]
        limbs["W" + sd] = [n + sd for n in ("Wing_Arm", "Wing_Fore", "Wing_Thumb")] + \
            [f"Wing_F{i}{ab}{sd}" for i in range(1, 5) for ab in "ab"]
    names = spine + [n for v in limbs.values() for n in v] + ["Head", "Jaw"]
    col = {n: j for j, n in enumerate(names)}
    W = np.zeros((len(P), len(names)), np.float32)
    body_ok = spine + [lb[0] for lb in limbs.values()]          # roots of legs and wings blend in
    for s0 in range(0, len(P), chunk):
        Q = P[s0:s0 + chunk]
        D = np.stack([seg_dist(Q, sk[n][0], sk[n][1]) for n in names], 1) + 0.02
        A = np.zeros_like(D, dtype=bool)
        isleg, iswing, ishead = leg[s0:s0 + chunk] > 0.5, wing[s0:s0 + chunk] > 0.5, head[s0:s0 + chunk] > 0.5
        rest = ~(isleg | iswing | ishead)
        A[np.ix_(rest, [col[n] for n in body_ok])] = True
        # legs and wings: the nearest limb of that kind only, plus its body anchor
        for kind, mask, anchor in (("FH", isleg, None), ("W", iswing, "Chest")):
            ks = [k for k in limbs if k[0] in kind]
            dk = np.stack([D[:, [col[n] for n in limbs[k]]].min(1) for k in ks], 1)
            pick = np.argmin(dk, 1)
            for ki, lk in enumerate(ks):
                m = mask & (pick == ki)
                cols = [col[n] for n in limbs[lk]]
                anc = anchor or ("Chest" if lk[0] == "F" else "Hips")
                A[np.ix_(m, cols + [col[anc]])] = True
        A[np.ix_(ishead, [col["Head"], col["Neck4"], col["Neck3"]])] = True
        Wc = np.where(A, 1.0 / D ** power, 0.0)
        if keep < Wc.shape[1]:
            cut_ = -np.sort(-Wc, axis=1)[:, keep - 1:keep]
            Wc[Wc < cut_] = 0
        Wc /= np.maximum(Wc.sum(1, keepdims=True), 1e-12)
        W[s0:s0 + chunk] = Wc
    tree = cKDTree(P)
    _, nn = tree.query(P, k + 1)
    rows = np.repeat(np.arange(len(P)), k)
    A = sparse.csr_matrix((np.full(len(rows), 1.0 / k), (rows, nn[:, 1:].ravel())), shape=(len(P), len(P)))
    A = (A + A.T) * 0.5
    A = sparse.diags(1.0 / np.asarray(A.sum(1)).ravel()) @ A
    for _ in range(smooth_iters):
        W = 0.5 * W + 0.5 * (A @ W)
    d, nn = tree.query(full, 4)
    iw = 1.0 / (d + 1e-3) ** 2
    iw /= iw.sum(1, keepdims=True)
    WF = np.zeros((len(full), len(names)), np.float32)
    for j in range(4):
        WF += W[nn[:, j]] * iw[:, j:j + 1]
    # the mouth: head points below the line from the jaw hinge to the jaw tip go with the jaw
    hj, tj = sk["Jaw"][0], sk["Jaw"][1]
    y, z = full[:, 1], full[:, 2]
    t = np.clip((y - hj[1]) / (tj[1] - hj[1]), -0.3, 1.5)
    line = hj[2] + t * (tj[2] - hj[2])
    jw = np.clip((line - z) / 0.05 + 0.5, 0, 1) * np.clip((hj[1] + 0.05 - y) / 0.1, 0, 1)
    hcol = col["Head"]
    hw = WF[:, hcol].copy()
    WF[:, col["Jaw"]] = hw * jw
    WF[:, hcol] = hw * (1 - jw)
    cut_ = -np.sort(-WF, axis=1)[:, keep - 1:keep]
    WF[WF < np.maximum(cut_, 0.01)] = 0
    WF /= np.maximum(WF.sum(1, keepdims=True), 1e-12)
    set_weights(body, WF, names)
    return names


def rigid(ob, bone):
    _vgroups(ob, [bone])
    ob.vertex_groups[bone].add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")


def bind(rig, ob):
    ob.parent = rig
    ob.matrix_parent_inverse = rig.matrix_world.inverted()
    m = ob.modifiers.new("Armature", "ARMATURE")
    m.object = rig
    # the armature first: a solidify or other stack works on the posed skin
    while ob.modifiers.find("Armature") > 0:
        import bpy
        with bpy.context.temp_override(object=ob):
            bpy.ops.object.modifier_move_up(modifier="Armature")


# ---------------------------------------------------------------- retarget (pure numpy)
def _rot(M):
    return M[:3, :3]


def _orth(R):
    u, _, vt = np.linalg.svd(R)
    return u @ vt


def swing_to(R, y):
    """Turn rotation R by the smallest rotation that takes its Y axis onto y."""
    a = R[:, 1]
    y = _u(y)
    v = np.cross(a, y)
    c = float(np.dot(a, y))
    if np.linalg.norm(v) < 1e-9:
        return R
    vx = np.array(((0, -v[2], v[1]), (v[2], 0, -v[0]), (-v[1], v[0], 0)))
    S = np.eye(3) + vx + vx @ vx * (1 / (1 + c))
    return S @ R


def path_point(P, s):
    """Point at arc length s along polyline P (clamped / extended past the end) and the segment index."""
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    if s >= d[-1]:
        t = _u(P[-1] - P[-2])
        return P[-1] + t * (s - d[-1]), len(P) - 2
    i = int(np.clip(np.searchsorted(d, s) - 1, 0, len(P) - 2))
    f = (s - d[i]) / max(d[i + 1] - d[i], 1e-12)
    return P[i] + f * (P[i + 1] - P[i]), i


def walk(P, start, L):
    """From arc length `start`, the next point on P at straight distance L (the bone stays rigid)."""
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    p0, _ = path_point(P, start)
    lo, hi = start, start + 3 * L
    for _ in range(40):
        m = (lo + hi) / 2
        if np.linalg.norm(path_point(P, m)[0] - p0) < L:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


class Old:
    def __init__(self, npz, key):
        d = np.load(npz)
        self.names = [str(n) for n in d[key + "_names"]]
        self.idx = {n: i for i, n in enumerate(self.names)}
        self.rest = d[key + "_rest"]
        self.world = d[key + "_world"]
        self.obj = d[key + "_obj"]
        self.frames = d["frames"]

    def delta(self, f, n):
        """World-space turn of bone n away from its rest at frame index f."""
        j = self.idx[n]
        Rw = _rot(self.world[f, j])
        Rr = _rot(self.obj[f]) @ _rot(self.rest[j])
        return _orth(Rw @ Rr.T)

    def head(self, f, n):
        return self.world[f, self.idx[n], :3, 3]



def pose_fire(old, sk, RM, f, feet_shift, jaw_k=0.5, lift=0.0):
    """World 4x4 for each new fire bone at frame index f (RM: the new rig's rest matrices)."""
    out = {}
    for n in order(sk):
        h, t, p, d = sk[n]
        D = old.delta(f, n)
        if n == "Jaw" and jaw_k != 1.0:
            # a partial jaw: the fused clay mouth stretches when opened fully
            Dh = old.delta(f, "Head")
            rel = Dh.T @ D
            ang = math.acos(np.clip((np.trace(rel) - 1) / 2, -1, 1))
            if ang > 1e-6:
                ax = np.array((rel[2, 1] - rel[1, 2], rel[0, 2] - rel[2, 0], rel[1, 0] - rel[0, 1])) / (2 * math.sin(ang))
                a = ang * jaw_k
                K_ = np.array(((0, -ax[2], ax[1]), (ax[2], 0, -ax[0]), (-ax[1], ax[0], 0)))
                rel = np.eye(3) + math.sin(a) * K_ + (1 - math.cos(a)) * K_ @ K_
            D = Dh @ rel
        R = D @ RM[n][:3, :3]
        if n == "Root":
            pos = old.head(f, "Root")
        elif n == "COG":
            off = sk["COG"][0] - old.rest[old.idx["COG"], :3, 3] - feet_shift
            pos = old.head(f, "COG") + D @ off + np.array((0, 0, lift))
        else:
            P = out[p]
            rel = np.linalg.inv(RM[p]) @ RM[n]
            pos = (P @ rel)[:3, 3]
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = R, pos
        out[n] = M
    return out


def pose_storm(old, sk, RM, f, jaw_k=0.6):
    out = {}
    # the old spine as a path: S00 head ... S27 head, Tuft head, Tuft tail
    spine_old = [f"S{i:02d}" for i in range(28)] + ["Tuft"]
    P = [old.head(f, n) for n in spine_old]
    j = old.idx["Tuft"]
    lt = np.linalg.norm(old.rest[j, :3, 3] - old.rest[old.idx["S27"], :3, 3])
    P.append(old.world[f, j, :3, 3] + old.world[f, j, :3, 1] * lt)
    P = np.array(P)
    dP = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    spine_new = [f"S{i:02d}" for i in range(28)] + ["Tuft"]
    s = 0.0
    for n in order(sk):
        h, t, p, d = sk[n]
        if n in spine_new:
            L = np.linalg.norm(t - h)
            pos, _ = path_point(P, s)
            s2 = walk(P, s, L)
            tip, _ = path_point(P, s2)
            # the roll from the old bone at this place on the path
            k = int(np.clip(np.searchsorted(dP, s) - 1, 0, len(spine_old) - 1))
            R = old.delta(f, spine_old[k]) @ RM[n][:3, :3]
            R = swing_to(R, tip - pos)
            s = s2
        else:
            src = n if n in old.idx else p
            D = old.delta(f, src)
            if n == "Jaw" and jaw_k != 1.0:
                Dh = old.delta(f, "Head")
                rel = Dh.T @ D
                ang = math.acos(np.clip((np.trace(rel) - 1) / 2, -1, 1))
                if ang > 1e-6:
                    ax = np.array((rel[2, 1] - rel[1, 2], rel[0, 2] - rel[2, 0], rel[1, 0] - rel[0, 1])) / (2 * math.sin(ang))
                    a = ang * jaw_k
                    K_ = np.array(((0, -ax[2], ax[1]), (ax[2], 0, -ax[0]), (-ax[1], ax[0], 0)))
                    rel = np.eye(3) + math.sin(a) * K_ + (1 - math.cos(a)) * K_ @ K_
                D = Dh @ rel
            R = D @ RM[n][:3, :3]
            Pm = out[p]
            pos = (Pm @ (np.linalg.inv(RM[p]) @ RM[n]))[:3, 3]
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = _orth(R), pos
        out[n] = M
    return out


def key_pose(rig, poses, frame):
    """Key a dict of world matrices (rig at identity) as pose-bone rotations and locations."""
    from mathutils import Matrix
    arm = rig.data
    for pb in rig.pose.bones:
        M = poses.get(pb.name)
        if M is None:
            continue
        b = arm.bones[pb.name]
        rest = np.array(b.matrix_local)
        if b.parent:
            prest = np.array(b.parent.matrix_local)
            ppose = poses[b.parent.name]
            basis = np.linalg.inv(np.linalg.inv(prest) @ rest) @ np.linalg.inv(ppose) @ M
        else:
            basis = np.linalg.inv(rest) @ M
        mb = Matrix(basis.tolist())
        loc, q, _ = mb.decompose()
        pb.rotation_quaternion = q
        pb.location = loc
        pb.keyframe_insert("rotation_quaternion", frame=frame)
        if b.parent is None or pb.name == "COG" or loc.length > 1e-4:
            pb.keyframe_insert("location", frame=frame)


def rig_rest(rig):
    return {b.name: np.array(b.matrix_local) for b in rig.data.bones}


def toe_low(poses, sk, names):
    """Lowest toe tip height of a posed skeleton."""
    return min((poses[n] @ np.array((0, np.linalg.norm(sk[n][1] - sk[n][0]), 0, 1.0)))[2] for n in names)
