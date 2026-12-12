"""Bones for the gray dragons (step 21): an armature built from the template's own knobs, and skin
weights that know which part each bit of skin came from.

    python models/rig_dragon.py --example dragon_fire  --blend fire_dragon.blend  --out fire_rig.blend
    python models/rig_dragon.py --example dragon_storm --blend storm_dragon.blend --out storm_rig.blend

Why the knobs: the template already knows where every joint is (the spine's control points, the
shoulder, elbow, wrist and ankle, the wing's shoulder, elbow, knuckle and finger tips, the head's
axis and the jaw), so the bones go exactly where the parts were built. Nothing is guessed from the
mesh.

The winged (fire) dragon:
  Root (on the ground) > COG (mid torso) > Chest > Neck1-4 > Head > Jaw
                                          > Hips  > Tail1-7 > Spade
  each front leg: Chest > Front_Upper > Front_Fore > Front_Wrist (an IK chain of three to Front_IK,
  with a pole behind the elbow); Front_IK > Front_Foot > Front_Toes. Hind legs the same from Hips
  (Thigh, Shin, Hock, knee pole in front). The IK handles hang from Root, so planted feet stay put
  while the body moves.
  each wing: Chest > Wing_Arm > Wing_Fore > four fingers of two bones each (Wing_F1a, Wing_F1b ...)
  and the thumb claw; the membrane between two fingers follows both, so it fans open and shut.

The long (storm) dragon:
  28 bones S00 (neck top) to S27 (tail end) along the template's own spine path, each about 0.4 m.
  S00 > Head > Jaw and the whiskers (three bones each); S27 > Tuft. Each short leg hangs from the
  spine bone at its shoulder or hip, with an IK handle and pole that ride with that bone.
  The body is posed by laying the chain along a path (pose_dragon.path_pose): every bone keeps its
  length and the roll is carried from bone to bone, so a wave or a coil never twists the body. A
  Spline IK curve was tried first (lesson 32): Blender rolled the chain as it bent, a sideways wave
  turned the back half belly-up and the hind legs pointed at the sky.

Weights (lessons 29 to 31): measured on the extreme poses, not guessed. Blender's automatic weights
(bone heat) work on these one-piece skins (about 50 s for the fire dragon's 360,000 vertices) and
won on every test pose against two alternatives tried first:
  - part-aware weights: the template's parts rebuilt from the same knobs, each skin vertex labelled
    with the nearest part, each part following only its own bones by inverse distance. The seams
    between parts jumped from one bone set to another inside a few centimetres, so a turned neck
    stretched the skin up to 12x (heat: 3.2x) and a curled tail 8x (heat: 1.6x);
  - heat with part-aware weights pasted over the head and horns, then smoothed and cut to four
    bones per vertex: the cut and the new seams made the wings and neck worse again.
So the default is heat, kept exactly as Blender makes it (--weights heat); --weights parts is the
part-aware method, kept for a mesh where heat fails (it leaves vertices with no weight; any such
vertex gets its part-aware weight). Each vertex's main bone is stored as the "main_bone" attribute.

Writes the rigged .blend: the skin "Dragon" with an Armature modifier, the armature
("<Name>_Rig").
"""

import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import check_dragon as cd  # noqa: E402
import dragon  # noqa: E402

T0 = time.perf_counter()
N_LONG = 28          # bones along the long dragon's spine
SMOOTH_ITERS = 12    # weight smoothing passes along the skin (about 4 cm at 1.2 cm edges)
POWER = 4.0
KEEP = 4             # weights kept per vertex


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def load(example):
    """(template module, knobs, shape) for an example, the way the gate builds it."""
    ex = os.path.join(ROOT, "examples", example)
    shape = json.load(open(os.path.join(ex, "shape.json")))
    cd.use_kind(shape.get("kind", "winged"))
    T = cd.T
    T.use_shape(shape)
    P = cd.load_params(os.path.join(ex, "params.json"))
    return T, P, shape


# ----------------------------------------------------------------------------- along the spine

def arc(p):
    return np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]


def at(p, d, t):
    return np.array([np.interp(t, d, p[:, k]) for k in range(3)])


def dorsal(T_):
    u = unit(np.cross([1.0, 0, 0], T_))
    return u if np.linalg.norm(u) > 0 else np.array([0, 0, 1.0])


def head_bones(T, P, a0, parent):
    """Head (from the neck's top inside the skull to the snout) and Jaw (hinge at the back of the
    lower jaw to the chin), from dragon.head's own formulas."""
    B, d, up = T.head_axes(P)
    L, H, sh = P["head_len"], P["head_h"], P["snout_h"]
    ts = np.linspace(0, 1, 16)
    kt = [0.0, 0.10, 0.30, 0.55, 0.82, 1.0]
    h = np.interp(ts, kt, [0.75 * H, H, 0.95 * H, 0.5 * (H + sh), sh, 0.55 * sh])
    tj = np.array([0.08, 0.92])
    hz = np.interp(tj, ts, h)
    jpath = B + np.outer(tj * L, d) - np.outer(hz * 0.75 + P["jaw_drop"], up)
    return [dict(name="Head", head=a0, tail=B + d * L, parent=parent, up=up),
            dict(name="Jaw", head=jpath[0] - d * 0.04, tail=jpath[1], parent="Head", up=up)]


def leg_joints(T, P, sgn, front):
    """The leg's joints as the template builds it: top, middle, low, ankle, toe root, toe end."""
    if front:
        top, mid, low, (fx, fy) = P["fl_sh"], P["fl_el"], P["fl_wr"], P["fl_foot"]
    else:
        top, mid, low, (fx, fy) = P["hl_hip"], P["hl_kn"], P["hl_ho"], P["hl_foot"]
    top = np.array(top, float)
    if T is dragon:
        sy, sa = np.array(P["sp_y"][2:]), np.array(P["sp_a"][2:])
        a_here = float(np.interp(top[1], sy, sa)) if np.all(np.diff(sy) > 0) else P["sp_a"][4]
        top[0] = min(top[0], 0.70 * a_here)
        ank_z = 0.15
    else:
        ank_z = 0.16
    ankle = np.array([fx, fy + (0.02 if front else 0.06), ank_z])
    fl = P["foot_len"]
    toe0 = np.array([fx, fy - 0.25 * fl, 0.06])
    toe1 = np.array([fx, fy - 0.25 * fl - P["toe_len"], 0.035])
    m = np.array([sgn, 1, 1])
    return [np.asarray(q, float) * m for q in (top, mid, low, ankle, toe0, toe1)]


def leg_bones(T, P, sgn, front, parent, ik_parent):
    side = ".L" if sgn > 0 else ".R"
    pre = "Front" if front else "Hind"
    names = ("Upper", "Fore", "Wrist") if front else ("Thigh", "Shin", "Hock")
    top, mid, low, ankle, toe0, toe1 = leg_joints(T, P, sgn, front)
    out = mid - (top + low) / 2                       # which way the elbow or knee points
    pole = mid + unit(np.array([0, out[1], 0]) if abs(out[1]) > 1e-3 else [0, 1 if front else -1, 0]) * 1.0
    sideax = np.array([1.0, 0, 0])
    B = [dict(name=f"{pre}_{names[0]}{side}", head=top, tail=mid, parent=parent, up=sideax),
         dict(name=f"{pre}_{names[1]}{side}", head=mid, tail=low, parent=f"{pre}_{names[0]}{side}", connect=True,
              up=sideax),
         dict(name=f"{pre}_{names[2]}{side}", head=low, tail=ankle, parent=f"{pre}_{names[1]}{side}", connect=True,
              up=sideax),
         dict(name=f"{pre}_IK{side}", head=ankle, tail=ankle + np.array([0, -0.30, 0]), parent=ik_parent,
              deform=False, up=(0, 0, 1)),
         dict(name=f"{pre}_Pole{side}", head=pole, tail=pole + np.array([0, 0, 0.2]), parent=ik_parent if T is not dragon
              else "COG", deform=False, up=(0, -1, 0)),
         dict(name=f"{pre}_Foot{side}", head=ankle, tail=toe0, parent=f"{pre}_IK{side}", up=(0, 0, 1)),
         dict(name=f"{pre}_Toes{side}", head=toe0, tail=toe1, parent=f"{pre}_Foot{side}", connect=True, up=(0, 0, 1))]
    ik = dict(bone=f"{pre}_{names[2]}{side}", target=f"{pre}_IK{side}", pole=f"{pre}_Pole{side}", chain=3)
    return B, ik


# ----------------------------------------------------------------------------- the two layouts

def winged_bones(T, P):
    p, _, _ = T.spine_path(P, sub=6)
    d = arc(p)
    L = d[-1]
    s_sh = d[int(np.argmin(np.abs(p[:, 1] - P["fl_sh"][1])))]
    s_hip = d[int(np.argmin(np.abs(p[:, 1] - P["hl_hip"][1])))]
    s_mid = 0.5 * (s_sh + s_hip)
    up = np.array([0, 0, 1.0])
    B = [dict(name="Root", head=np.zeros(3), tail=np.array([0, -1.0, 0]), parent=None, deform=False, up=up),
         dict(name="COG", head=at(p, d, s_mid), tail=at(p, d, s_mid) + np.array([0, 0, 0.6]), parent="Root",
              deform=False, up=(0, -1, 0)),
         dict(name="Chest", head=at(p, d, s_mid), tail=at(p, d, s_sh), parent="COG", up=up),
         dict(name="Hips", head=at(p, d, s_mid), tail=at(p, d, s_hip), parent="COG", up=up)]
    prev = "Chest"
    ks = np.linspace(s_sh, 0.0, 5)
    for i in range(4):
        q0, q1 = at(p, d, ks[i]), at(p, d, ks[i + 1])
        B.append(dict(name=f"Neck{i + 1}", head=q0, tail=q1, parent=prev, connect=i > 0, up=dorsal(q0 - q1)))
        prev = f"Neck{i + 1}"
    B += head_bones(T, P, at(p, d, 0.0), prev)
    prev = "Hips"
    ks = np.linspace(s_hip, L, 8)
    for i in range(7):
        q0, q1 = at(p, d, ks[i]), at(p, d, ks[i + 1])
        B.append(dict(name=f"Tail{i + 1}", head=q0, tail=q1, parent=prev, connect=i > 0, up=dorsal(q1 - q0)))
        prev = f"Tail{i + 1}"
    B.append(dict(name="Spade", head=p[-1], tail=np.array(T.TAIL_TIP, float), parent=prev, connect=True, up=up))
    iks = []
    for sgn in (1, -1):
        for front in (True, False):
            lb, ik = leg_bones(T, P, sgn, front, "Chest" if front else "Hips", "Root")
            B += lb
            iks.append(ik)
        B += wing_bones(P, sgn)
    return B, iks


def wing_bones(P, sgn):
    m = np.array([sgn, 1, 1])
    side = ".L" if sgn > 0 else ".R"
    S, E, K = (np.array(P[k], float) * m for k in ("w_sh", "w_el", "w_kn"))
    tips = [np.array(P[f"w_t{i}"], float) * m for i in range(1, 5)]
    n = unit(np.cross(tips[0] - K, tips[3] - K))
    if n[2] < 0:
        n = -n
    B = [dict(name=f"Wing_Arm{side}", head=S, tail=E, parent="Chest", up=n),
         dict(name=f"Wing_Fore{side}", head=E, tail=K, parent=f"Wing_Arm{side}", connect=True, up=n)]
    for i, Tp in enumerate(tips, 1):
        mid = K + (Tp - K) * 0.5
        B.append(dict(name=f"Wing_F{i}a{side}", head=K, tail=mid, parent=f"Wing_Fore{side}", up=n))
        B.append(dict(name=f"Wing_F{i}b{side}", head=mid, tail=Tp, parent=f"Wing_F{i}a{side}", connect=True, up=n))
    fwd = unit(np.array([0, -1.0, 0.4]))
    B.append(dict(name=f"Wing_Thumb{side}", head=K, tail=K + fwd * P["thumb"] + np.array([0, 0, 0.03]),
                  parent=f"Wing_Fore{side}", up=n))
    return B


def long_bones(T, P):
    p, _, _ = T.spine_path(P, sub=6)
    d = arc(p)
    L = d[-1]
    ks = np.linspace(0.0, L, N_LONG + 1)
    B = []
    prev = None
    for i in range(N_LONG):
        q0, q1 = at(p, d, ks[i]), at(p, d, ks[i + 1])
        B.append(dict(name=f"S{i:02d}", head=q0, tail=q1, parent=prev, connect=prev is not None, up=dorsal(q1 - q0)))
        prev = f"S{i:02d}"
    B.append(dict(name="Tuft", head=p[-1], tail=np.array(T.TAIL_TIP, float), parent=prev, connect=True,
                  up=(0, 0, 1)))
    B += head_bones(T, P, p[0], "S00")
    # whiskers: three bones each along the template's whisker
    for sgn in (1, -1):
        side = ".L" if sgn > 0 else ".R"
        V, _ = T.whisker(P, sgn, fine=True)
        segs = 6
        V = np.asarray(V)[: len(V) // segs * segs].reshape(-1, segs, 3).mean(1)       # ring centres along the whisker
        idx = [0, 3, 7, len(V) - 1]
        for j in range(3):
            B.append(dict(name=f"Whisker{j + 1}{side}", head=V[idx[j]], tail=V[idx[j + 1]],
                          parent="Head" if j == 0 else f"Whisker{j}{side}", connect=j > 0, up=(0, 0, 1)))
    iks = []
    segs = [(b["name"], b["head"], b["tail"]) for b in B[:N_LONG]]
    for sgn in (1, -1):
        for front in (True, False):
            top = leg_joints(T, P, sgn, front)[0]
            host = min(segs, key=lambda s: seg_dist(top[None], s[1], s[2])[0])[0]
            lb, ik = leg_bones(T, P, sgn, front, host, host)
            B += lb
            iks.append(ik)
    return B, iks, p


# ----------------------------------------------------------------------------- weights

def seg_dist(X, a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ab = b - a
    t = np.clip(((X - a) @ ab) / max(1e-12, ab @ ab), 0, 1)
    return np.linalg.norm(X - (a + t[:, None] * ab), axis=1)


def sample_part(V, F, per_m2=6000, rng=None):
    """Points on a part's surface: its vertices plus random points spread by area."""
    V = np.asarray(V, float)
    tris = []
    for f in F:
        for k in range(1, len(f) - 1):
            tris.append((f[0], f[k], f[k + 1]))
    tris = np.array(tris)
    A, Bv, C = V[tris[:, 0]], V[tris[:, 1]], V[tris[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(Bv - A, C - A), axis=1)
    n = int(area.sum() * per_m2)
    if n == 0 or area.sum() == 0:
        return V
    rng = rng or np.random.default_rng(0)
    pick = rng.choice(len(tris), n, p=area / area.sum())
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    pts = A[pick] + (Bv[pick] - A[pick]) * u[:, None] + (C[pick] - A[pick]) * v[:, None]
    return np.vstack([V, pts])


def allowed_bones(kind, part, names):
    """Which bones may move each part's skin."""
    if part.startswith("Leg_"):
        s = ".L" if part.endswith("L") else ".R"
        pre = "Front" if part[4] == "F" else "Hind"
        own = [n for n in names if n.startswith(pre) and n.endswith(s) and "_IK" not in n and "_Pole" not in n]
        if kind == "winged":
            return own + ["Chest" if pre == "Front" else "Hips"]
        return own + [n for n in names if n.startswith("S") and n[1:].isdigit()]
    if kind == "winged":
        body = ["Chest", "Hips"] + [n for n in names if n.startswith(("Neck", "Tail"))]
        if part == "Body" or part == "Spikes":
            return body + ["Spade"]
        if part in ("Head", "Horn_L", "Horn_R"):
            return ["Head", "Jaw"] if part == "Head" else ["Head"]
        if part == "Spade":
            return ["Spade", "Tail7"]
        if part.startswith(("Wing_", "Membrane_")):
            s = ".L" if part.endswith("_L") else ".R"
            wing = [n for n in names if n.startswith("Wing_") and n.endswith(s)]
            if part.startswith("Wing_"):
                return wing
            return [n for n in wing if "Thumb" not in n] + ["Chest", "Hips"]
    else:
        chain = [n for n in names if n.startswith("S") and n[1:].isdigit()]
        if part in ("Body", "Mane", "Chest_fur"):
            return chain + (["Head"] if part == "Mane" else [])
        if part == "Tuft":
            return chain[-4:] + ["Tuft"]
        if part in ("Head", "Beard"):
            return ["Head", "Jaw"]
        if part.startswith("Antler"):
            return ["Head"]
        if part.startswith("Whisker"):
            s = ".L" if part.endswith("_L") else ".R"
            return [n for n in names if n.startswith("Whisker") and n.endswith(s)] + ["Head"]
    raise SystemExit(f"no bones for part {part}")


def compute_weights(Vskin, edges, parts, bones, kind, log=print):
    """(n, nbones) weights for the skin's vertices."""
    from scipy.spatial import cKDTree
    import scipy.sparse as sp
    names = [b["name"] for b in bones]
    deform = [i for i, b in enumerate(bones) if b.get("deform", True)]
    pnames = list(parts)
    pts, lab = [], []
    for k, n in enumerate(pnames):
        V, F = parts[n]
        s = sample_part(V, F)
        pts.append(s)
        lab.append(np.full(len(s), k))
    pts, lab = np.vstack(pts), np.concatenate(lab)
    dist, idx = cKDTree(pts).query(Vskin, k=1)
    label = lab[idx]
    log(f"  labelled {len(Vskin)} skin vertices by nearest part from {len(pts)} part points "
        f"(median {np.median(dist) * 100:.1f} cm, 99% within {np.percentile(dist, 99) * 100:.1f} cm)")
    W = np.zeros((len(Vskin), len(bones)), np.float32)
    for k, n in enumerate(pnames):
        sel = np.where(label == k)[0]
        if not len(sel):
            continue
        ok = allowed_bones(kind, n, names)
        cols = [names.index(b) for b in ok if names.index(b) in deform]
        X = Vskin[sel]
        D = np.stack([seg_dist(X, bones[c]["head"], bones[c]["tail"]) for c in cols], 1)
        w = 1.0 / (D + 0.01) ** POWER
        W[np.ix_(sel, cols)] = (w / w.sum(1, keepdims=True)).astype(np.float32)
    # smooth along the skin
    e = np.asarray(edges)
    n = len(Vskin)
    A = sp.coo_matrix((np.ones(2 * len(e), np.float32), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])),
                      shape=(n, n)).tocsr()
    deg = np.asarray(A.sum(1)).ravel()
    M = sp.diags(1.0 / np.maximum(deg, 1)) @ A
    for _ in range(SMOOTH_ITERS):
        W = 0.5 * W + 0.5 * (M @ W)
    # keep the top KEEP per vertex
    if W.shape[1] > KEEP:
        cut = np.partition(W, -KEEP, axis=1)[:, -KEEP][:, None]
        W[W < cut] = 0
    W[W < 0.01] = 0
    W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    return W, label, pnames


# ----------------------------------------------------------------------------- into Blender

def make_armature(scene, name, bones):
    import bpy
    from mathutils import Vector
    arm = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(arm)
    arm.data.display_type = "STICK"
    arm.show_in_front = True
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    ebs = {}
    for b in bones:
        eb = arm.data.edit_bones.new(b["name"])
        eb.head, eb.tail = Vector(b["head"]), Vector(b["tail"])
        upv = Vector(unit(b.get("up", (0, 0, 1))))
        if abs((eb.tail - eb.head).normalized().dot(upv)) > 0.98:
            upv = Vector((0, -1, 0)) if abs((eb.tail - eb.head).normalized().y) < 0.9 else Vector((0, 0, 1))
        eb.align_roll(upv)
        eb.use_deform = b.get("deform", True)
        ebs[b["name"]] = eb
    for b in bones:
        if b.get("parent"):
            eb = ebs[b["name"]]
            eb.parent = ebs[b["parent"]]
            eb.use_connect = bool(b.get("connect")) and (eb.parent.tail - eb.head).length < 1e-4
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return arm


def heat_weights(skin, arm, bones):
    """Blender's automatic weights (bone heat), read back as a (n, nbones) table."""
    import bpy
    for o in bpy.context.scene.objects:
        o.select_set(False)
    skin.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    names = [b["name"] for b in bones]
    col = {g.index: names.index(g.name) for g in skin.vertex_groups if g.name in names}
    W = np.zeros((len(skin.data.vertices), len(bones)), np.float32)
    for v in skin.data.vertices:
        for g in v.groups:
            if g.group in col:
                W[v.index, col[g.group]] = g.weight
    return W


def write_groups(ob, W, bones):
    """Vertex groups from the weight table, quantised to 1/250 so each group is a few calls."""
    for j, b in enumerate(bones):
        if not b.get("deform", True):
            continue
        vg = ob.vertex_groups.new(name=b["name"])
        col = W[:, j]
        nz = np.where(col > 0)[0]
        if not len(nz):
            continue
        q = np.clip(np.round(col[nz] * 250), 1, 250).astype(int)
        for u in np.unique(q):
            vg.add(nz[q == u].tolist(), float(u) / 250.0, "REPLACE")


def add_ik(arm, iks, rest_check=True):
    """IK on each leg (three bones to the IK handle, with a pole); the pole angle is the one that
    leaves the rest pose where it was."""
    import bpy
    for ik in iks:
        pb = arm.pose.bones[ik["bone"]]
        c = pb.constraints.new("IK")
        c.target, c.subtarget = arm, ik["target"]
        c.pole_target, c.pole_subtarget = arm, ik["pole"]
        c.chain_count = ik["chain"]
        chain = [pb, pb.parent, pb.parent.parent]
        rest = [arm.data.bones[b.name].tail_local.copy() for b in chain]
        best = None
        for ang in np.arange(-180, 181, 2.0):
            c.pole_angle = math.radians(ang)
            bpy.context.view_layer.update()
            err = sum((b.tail - r).length for b, r in zip(chain, rest))
            if best is None or err < best[0]:
                best = (err, ang)
        for ang in np.arange(best[1] - 2, best[1] + 2.01, 0.25):
            c.pole_angle = math.radians(ang)
            bpy.context.view_layer.update()
            err = sum((b.tail - r).length for b, r in zip(chain, rest))
            if err < best[0]:
                best = (err, ang)
        c.pole_angle = math.radians(best[1])
        ik["pole_angle"], ik["rest_error_m"] = best[1], best[0]


def mesh_arrays(ob, evaluated=False):
    import bpy
    if evaluated:
        dg = bpy.context.evaluated_depsgraph_get()
        me = ob.evaluated_get(dg).to_mesh()
    else:
        me = ob.data
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    V = V.reshape(-1, 3)
    E = np.empty(len(me.edges) * 2, int)
    me.edges.foreach_get("vertices", E)
    if evaluated:
        ob.evaluated_get(dg).to_mesh_clear()
    return V, E.reshape(-1, 2)


def rig(example, blend_in, blend_out, log=print):
    import bpy
    T, P, shape = load(example)
    kind = "long" if T is not dragon else "winged"
    title = "Storm" if kind == "long" else "Fire"
    bpy.ops.wm.open_mainfile(filepath=blend_in)
    scene = bpy.context.scene
    skin = bpy.data.objects["Dragon"]
    skin.name = f"{title}_Dragon"
    for ob in [o for o in bpy.data.objects if o.type == "CAMERA"]:
        bpy.data.objects.remove(ob)
    Vs, Es = mesh_arrays(skin)
    log(f"{title.lower()} dragon skin: {len(Vs)} vertices")
    if kind == "winged":
        bones, iks = winged_bones(T, P)
    else:
        bones, iks, _ = long_bones(T, P)
    parts = T.build(P, fine=True)
    t = time.perf_counter()
    W, label, pnames = compute_weights(Vs, Es, parts, bones, kind, log)
    log(f"  weights for {sum(b.get('deform', True) for b in bones)} deforming bones of {len(bones)} "
        f"({time.perf_counter() - t:.0f} s)")
    arm = make_armature(scene, f"{title}_Rig", bones)
    mode = arg("--weights", "heat")
    keep_heat = False
    if mode == "heat":
        t = time.perf_counter()
        Wh = heat_weights(skin, arm, bones)
        empty = Wh.sum(1) == 0
        log(f"  bone heat weights ({time.perf_counter() - t:.0f} s), {int(empty.sum())} vertices left without a weight")
        if empty.any():
            Wh[empty] = W[empty]
            Wh = Wh / np.maximum(Wh.sum(1, keepdims=True), 1e-9)
        else:
            keep_heat = True
        W = Wh
    if not keep_heat:
        skin.vertex_groups.clear()
        for m in [m for m in skin.modifiers if m.type == "ARMATURE"]:
            skin.modifiers.remove(m)
        write_groups(skin, W, bones)
        mod = skin.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        mod.use_vertex_groups = True
    if skin.parent is None:
        skin.parent = arm
    add_ik(arm, iks)
    for ik in iks:
        log(f"  IK {ik['bone']}: pole angle {ik['pole_angle']:.0f} deg, rest error {ik['rest_error_m'] * 1000:.1f} mm")
    bpy.context.view_layer.update()
    V1, _ = mesh_arrays(skin, evaluated=True)
    err = np.linalg.norm(V1 - Vs, axis=1)
    log(f"  rest pose vs the built skin: largest move {err.max() * 1000:.1f} mm, mean {err.mean() * 1000:.2f} mm")
    # each vertex's main bone, as an attribute (the bone ownership the design asks for)
    names = [b["name"] for b in bones]
    dom = W.argmax(1)
    at_ = skin.data.attributes.new("main_bone", "INT", "POINT")
    at_.data.foreach_set("value", dom.astype(np.int32))
    skin.data.attributes.new("part", "INT", "POINT").data.foreach_set("value", label.astype(np.int32))
    arm["bone_names"] = names
    arm["part_names"] = pnames
    arm["kind"] = kind
    for b in bones:
        if not b.get("deform", True):
            arm.data.bones[b["name"]].hide = False
    bpy.ops.wm.save_as_mainfile(filepath=blend_out, compress=True)
    log(f"saved {blend_out} ({time.perf_counter() - T0:.0f} s)")
    return dict(bones=len(bones), deform=sum(b.get("deform", True) for b in bones), rest_err_mm=float(err.max() * 1000),
                iks=[{k: ik[k] for k in ("bone", "pole_angle", "rest_error_m")} for ik in iks])


if __name__ == "__main__":
    ex = arg("--example", "dragon_fire")
    out = rig(ex, arg("--blend", None), arg("--out", None))
    print(json.dumps(out))
