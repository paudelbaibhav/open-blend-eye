"""Poses for the rigged dragons, and the extreme-pose test (step 21).

    python models/pose_dragon.py --blend fire_rig.blend  --out OUT_DIR [--pictures]
    python models/pose_dragon.py --blend storm_rig.blend --out OUT_DIR [--pictures]

The pose tools are written in world terms, so a pose reads like an animator's note:
  aim(arm, "Wing_Arm.L", (0.3, 0.6, -0.4))   point a bone this way (it turns about its own head)
  turn(arm, "Neck1", (0, 0, 1), 20)          turn a bone about a world axis
  sym(...)                                   the same on the .R side, mirrored
  move_to(arm, "Front_IK.L", (x, y, z))      put an IK handle (a foot) at a world point
  path_pose(arm, fn)                         lay the long dragon's spine along a path fn(s)

The test poses each rig to its limits (wings spread and folded, neck turned, jaw open, a deep
crouch with planted feet, the tail curled; the long dragon coiled, in a tight S-wave, neck turned,
legs tucked) and measures each with openblendeye.skin_check: stretch, squash, collapsed triangles
and the skin crossing itself, with the bones that own each problem.
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from openblendeye import skin_check  # noqa: E402


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


# ----------------------------------------------------------------------------- pose tools

def _upd():
    import bpy
    bpy.context.view_layer.update()


def mirror_name(n):
    return n[:-2] + ".R" if n.endswith(".L") else n[:-2] + ".L" if n.endswith(".R") else n


def mirror_vec(v):
    return (-v[0], v[1], v[2])


def mirror_axis(a):
    # a rotation about axis a, seen in the mirror (x -> -x), is a rotation by the same angle about (a.x, -a.y, -a.z)
    return (a[0], -a[1], -a[2])


def turn(arm, bone, axis, deg):
    """Turn a bone (and everything under it) about a world axis through its head."""
    from mathutils import Matrix, Vector
    pb = arm.pose.bones[bone]
    M = arm.matrix_world @ pb.matrix
    h = M.translation.copy()
    R = Matrix.Rotation(math.radians(deg), 4, Vector(axis).normalized())
    pb.matrix = arm.matrix_world.inverted() @ (Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ M)
    _upd()


def aim(arm, bone, direction):
    """Point a bone along a world direction, turning it the shortest way about its head."""
    from mathutils import Matrix, Vector
    pb = arm.pose.bones[bone]
    M = arm.matrix_world @ pb.matrix
    v = (arm.matrix_world.to_3x3() @ (pb.tail - pb.head)).normalized()
    q = v.rotation_difference(Vector(direction).normalized())
    h = M.translation.copy()
    pb.matrix = arm.matrix_world.inverted() @ (Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ M)
    _upd()


def move_to(arm, bone, point):
    from mathutils import Vector
    pb = arm.pose.bones[bone]
    M = pb.matrix.copy()
    M.translation = arm.matrix_world.inverted() @ Vector(point)
    pb.matrix = M
    _upd()


def move_by(arm, bone, delta):
    from mathutils import Vector
    pb = arm.pose.bones[bone]
    M = pb.matrix.copy()
    M.translation = M.translation + arm.matrix_world.inverted().to_3x3() @ Vector(delta)
    pb.matrix = M
    _upd()


def sym(fn, arm, bone, *a):
    """Do fn on a .L bone, then the mirror image on its .R twin."""
    fn(arm, bone, *a)
    if fn is turn:
        turn(arm, mirror_name(bone), mirror_axis(a[0]), a[1])
    elif fn is aim:
        aim(arm, mirror_name(bone), mirror_vec(a[0]))
    elif fn in (move_to, move_by):
        fn(arm, mirror_name(bone), mirror_vec(a[0]))


def rest(arm):
    """Every bone back to rest."""
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.scale = (1, 1, 1)
    _upd()


def chain_names(arm):
    return sorted([b.name for b in arm.data.bones if len(b.name) == 3 and b.name[0] == "S" and b.name[1:].isdigit()])


def rest_joints(arm):
    """The long dragon's spine joints at rest (armature space): each S bone's head, then the last tail."""
    names = chain_names(arm)
    J = [np.array(arm.data.bones[n].head_local) for n in names] + [np.array(arm.data.bones[names[-1]].tail_local)]
    return np.array(J), names


def rest_spine_fn(arm):
    """fn(s) for the rest spine: the polyline through the rest joints, s = arc length from the neck's top
    (straight on past either end)."""
    J, _ = rest_joints(arm)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(J, axis=0), axis=1))]

    def fn(t):
        if t < 0:
            u = (J[0] - J[1]) / np.linalg.norm(J[0] - J[1])
            return J[0] + u * (-t)
        if t > s[-1]:
            u = (J[-1] - J[-2]) / np.linalg.norm(J[-1] - J[-2])
            return J[-1] + u * (t - s[-1])
        return np.array([np.interp(t, s, J[:, k]) for k in range(3)])
    return fn


def path_joints(fn, lengths, s0=0.0, step=0.01, span=None):
    """Walk the bone chain along a path: each joint is where a sphere of the bone's length round the
    joint before first meets the path, so every bone keeps its length exactly. fn is any
    parametrisation of the path (it need not be arc length)."""
    span = span or 3.0 * sum(lengths) + 2.0
    ts = np.arange(s0, s0 + span, step)
    P = np.array([fn(t) for t in ts])
    J = [P[0]]
    k = 0
    for L in lengths:
        c = J[-1]
        while k + 1 < len(P) and np.linalg.norm(P[k + 1] - c) < L:
            k += 1
        if k + 1 >= len(P):
            raise ValueError("path too short for the chain")
        a, b = P[k], P[k + 1]                      # |a-c| < L <= |b-c|: solve |a + u(b-a) - c| = L
        d, f = b - a, a - c
        A, B_, C = d @ d, 2 * f @ d, f @ f - L * L
        u = (-B_ + math.sqrt(max(B_ * B_ - 4 * A * C, 0.0))) / (2 * A)
        J.append(a + u * d)
    return np.array(J)


def path_pose(arm, fn, s0=0.0):
    """Lay the long dragon's spine along a path fn(s) in the armature's own space (s from the neck's top
    toward the tail). Bones keep their lengths; each bone turns from its rest direction to its new one,
    and the roll is carried from bone to bone (each bone turns the shortest way from where its parent's
    turn left it), so a curve in one plane never twists the body about itself."""
    from mathutils import Matrix, Quaternion, Vector
    J0, names = rest_joints(arm)
    lengths = np.linalg.norm(np.diff(J0, axis=0), axis=1)
    J1 = path_joints(fn, lengths, s0)
    Q = Quaternion()
    pose = {}
    for i, n in enumerate(names):
        t0 = Vector(J0[i + 1] - J0[i]).normalized()
        t1 = Vector(J1[i + 1] - J1[i]).normalized()
        Q = (Q @ t0).rotation_difference(t1) @ Q
        R = arm.data.bones[n].matrix_local
        M = Q.to_matrix().to_4x4() @ R.to_3x3().to_4x4()
        M.translation = Vector(J1[i])
        pose[n] = M
    for i, n in enumerate(names):
        b = arm.data.bones[n]
        pb = arm.pose.bones[n]
        if b.parent is None or b.parent.name not in pose:
            parent_pose = pb.parent.matrix if pb.parent else Matrix.Identity(4)
            parent_rest = b.parent.matrix_local if b.parent else Matrix.Identity(4)
        else:
            parent_pose, parent_rest = pose[b.parent.name], b.parent.matrix_local
        rel = parent_rest.inverted() @ b.matrix_local
        basis = rel.inverted() @ parent_pose.inverted() @ pose[n]
        pb.matrix_basis = basis
    _upd()
    return J1


# ----------------------------------------------------------------------------- the fire dragon's poses

def fire_wings_spread(arm, lift=0.55, fan=1.0):
    """Wings out wide to the sides (the rest wing is half raised and swept back): arm and forearm
    out and up, the four fingers fanned from out-and-up (the leading edge) to back-and-down."""
    sym(aim, arm, "Wing_Arm.L", (0.80, 0.10, lift))
    sym(aim, arm, "Wing_Fore.L", (0.85, -0.30, 0.45))
    dirs = {1: (0.80, 0.15, 0.30), 2: (0.62, 0.65, 0.05), 3: (0.40, 0.85, -0.20), 4: (0.20, 0.90, -0.40)}
    rest_dirs = {1: (0.09, 0.92, -0.38), 2: (0.28, 0.83, -0.48), 3: (0.15, 0.74, -0.66), 4: (0.11, 0.65, -0.75)}
    for i in range(1, 5):
        d = np.array(dirs[i]) * fan + np.array(rest_dirs[i]) * (1 - fan)
        sym(aim, arm, f"Wing_F{i}a.L", tuple(d))
        sym(aim, arm, f"Wing_F{i}b.L", tuple(d))


def fire_wings_folded(arm):
    sym(aim, arm, "Wing_Arm.L", (0.45, 0.45, -0.25))     # upper arm back and down along the flank
    sym(aim, arm, "Wing_Fore.L", (0.25, -0.9, 0.30))     # forearm folds forward, knuckle at the shoulder
    for i, z in ((1, 0.10), (2, -0.02), (3, -0.14), (4, -0.26)):
        sym(aim, arm, f"Wing_F{i}a.L", (0.22 + 0.03 * i, 0.96, z))   # fingers fold back along the body, fanned a little
        sym(aim, arm, f"Wing_F{i}b.L", (0.20 + 0.03 * i, 0.97, z - 0.05))


def fire_neck_turned(arm):
    for n in ("Neck1", "Neck2", "Neck3", "Neck4"):
        turn(arm, n, (0, 0, 1), 20)
    turn(arm, "Head", (0, 0, 1), 15)


def fire_roar(arm):
    for n in ("Neck1", "Neck2"):
        turn(arm, n, (1, 0, 0), -10)
    turn(arm, "Neck3", (1, 0, 0), 8)
    turn(arm, "Head", (1, 0, 0), -12)
    jaw_open(arm, 28)


def jaw_open(arm, deg):
    """Open the jaw by deg about its own side axis (the chin goes down)."""
    pb = arm.pose.bones["Jaw"]
    side = (arm.matrix_world.to_3x3() @ pb.matrix.to_3x3()).col[0]
    # pick the sense that lowers the chin
    import bpy  # noqa: F401
    before = (arm.matrix_world @ pb.tail).z
    turn(arm, "Jaw", side, deg)
    if (arm.matrix_world @ arm.pose.bones["Jaw"].tail).z > before:
        turn(arm, "Jaw", side, -2 * deg)


def fire_crouch(arm):
    move_by(arm, "COG", (0, 0, -0.30))
    turn(arm, "COG", (1, 0, 0), -6)                     # chest a little lower than hips (leaning in)


def fire_tail_curl(arm):
    for i in range(1, 8):
        turn(arm, f"Tail{i}", (0, 0, 1), 16)
    turn(arm, "Tail3", (1, 0, 0), 12)


def fire_step(arm):
    move_by(arm, "Front_IK.L", (0, -0.35, 0.45))
    move_by(arm, "Hind_IK.R", (0, -0.30, 0.35))


FIRE_POSES = [("wings spread", fire_wings_spread), ("wings folded", fire_wings_folded),
              ("neck turned", fire_neck_turned), ("roar", fire_roar), ("crouch", fire_crouch),
              ("tail curled", fire_tail_curl), ("walking step", fire_step)]


# ----------------------------------------------------------------------------- the storm dragon's poses

def chain_length(arm):
    J, _ = rest_joints(arm)
    return float(np.linalg.norm(np.diff(J, axis=0), axis=1).sum())


def storm_coil(arm, radius=1.9, pitch=1.6):
    """The body wound into a rising coil round a vertical axis, the neck and head coming out on top."""
    Ltot = chain_length(arm)
    neck = 2.2                                   # the first metres stay as a neck rising off the coil
    a1 = (Ltot - neck) / radius
    p1 = np.array([radius * math.cos(a1), radius * math.sin(a1), 0.9 + pitch * a1 / (2 * math.pi)])

    def fn(s):
        if s >= neck:
            ang = (Ltot - s) / radius            # coil from the tail end upward
            return np.array([radius * math.cos(ang), radius * math.sin(ang), 0.9 + pitch * ang / (2 * math.pi)])
        k = (neck - s)
        return p1 + np.array([-math.cos(a1) * 0.4 * k, -math.sin(a1) * 0.4 * k, 0.9 * k])
    path_pose(arm, fn)


def storm_s_wave(arm, amp=1.0, wave=5.0):
    """A tight sideways S-wave down the whole body (about 50 degrees at the steepest)."""
    fn0 = rest_spine_fn(arm)

    def fn(s):
        q = fn0(s).copy()
        q[0] += amp * math.sin(2 * math.pi * s / wave) * min(1.0, s / 2.0)
        return q
    path_pose(arm, fn)


def storm_neck_turned(arm):
    """The neck swung 80 degrees to one side over its first 3.2 m, the head turned 20 more."""
    fn0 = rest_spine_fn(arm)
    pivot_s = 3.2

    def fn(s):
        q = fn0(s).copy()
        if s < pivot_s:
            c = fn0(pivot_s)
            a = math.radians(80) * (pivot_s - s) / pivot_s
            d = q - c
            q = c + np.array([d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a), d[2]])
        return q
    path_pose(arm, fn)
    turn(arm, "Head", (0, 0, 1), 20)


def storm_legs_tucked(arm):
    for side in (".L", ".R"):
        sg = 1 if side == ".L" else -1
        move_by(arm, f"Front_IK{side}", (-0.1 * sg, 0.55, 0.55))
        move_by(arm, f"Hind_IK{side}", (-0.1 * sg, 0.60, 0.60))


def storm_jaw(arm):
    jaw_open(arm, 30)
    for w in ("Whisker1.L", "Whisker1.R"):
        turn(arm, w, (0, 1, 0) if w.endswith(".L") else (0, -1, 0), 15)


STORM_POSES = [("coiled", storm_coil), ("tight S-wave", storm_s_wave), ("neck turned", storm_neck_turned),
               ("legs tucked", storm_legs_tucked), ("jaw open, whiskers up", storm_jaw)]


# ----------------------------------------------------------------------------- the test

def owners(skin, arm):
    import bpy  # noqa: F401
    a = skin.data.attributes["main_bone"]
    o = np.empty(len(a.data), np.int32)
    a.data.foreach_get("value", o)
    return o, list(arm["bone_names"])


def gray_shot(path, skin, arm, size=(560, 420), view=(35, 20), dist_k=1.25, color_attr=None, focus=None):
    """A gray (or heatmap) Workbench picture of the posed skin from an angle round its middle."""
    import bpy
    from mathutils import Vector
    scene = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    eo = skin.evaluated_get(dg)
    me = eo.to_mesh()
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    eo.to_mesh_clear()
    V = (np.array(skin.matrix_world) @ np.c_[V.reshape(-1, 3), np.ones(len(V) // 3)].T).T[:, :3]
    lo, hi = V.min(0), V.max(0)
    c = (lo + hi) / 2 if focus is None else np.asarray(focus)
    r = np.linalg.norm(hi - lo) / 2
    cam = bpy.data.objects.get("_shot_cam")
    if cam is None:
        cam = bpy.data.objects.new("_shot_cam", bpy.data.cameras.new("_shot_cam"))
        scene.collection.objects.link(cam)
    cam.data.lens = 50
    az, el = math.radians(view[0]), math.radians(view[1])
    d = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    cam.location = Vector(c + d * r * 2.8 * dist_k)
    cam.rotation_euler = (Vector(c) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.color_type = "VERTEX" if color_attr else "SINGLE"
    sh.single_color = (0.62, 0.62, 0.62)
    sh.show_shadows = True
    sh.show_cavity = True
    sh.cavity_type = "WORLD"
    scene.display.shading.background_type = "VIEWPORT"
    scene.display.shading.background_color = (0.86, 0.87, 0.88)
    if color_attr:
        skin.data.color_attributes.active_color = skin.data.color_attributes[color_attr]
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.film_transparent = False
    scene.render.filepath = path
    vis = {o.name: o.hide_render for o in scene.objects}
    for o in scene.objects:
        if o.type == "MESH" and o != skin:
            o.hide_render = True
    bpy.ops.render.render(write_still=True)
    for o in scene.objects:
        if o.name in vis:
            o.hide_render = vis[o.name]


def label(path, text):
    from PIL import Image, ImageDraw
    sys.path.insert(0, ROOT)
    from openblendeye.grid import _font
    im = Image.open(path).convert("RGB")
    dr = ImageDraw.Draw(im)
    f = _font(18)
    for i, ln in enumerate(text.split("\n")):
        dr.text((10, 8 + 22 * i), ln, fill=(20, 20, 20), font=f)
    im.save(path)


def sheet(paths, out, cols=4):
    from PIL import Image
    ims = [Image.open(p) for p in paths]
    w, h = ims[0].size
    rows = (len(ims) + cols - 1) // cols
    S = Image.new("RGB", (w * cols, h * rows), (255, 255, 255))
    for i, im in enumerate(ims):
        S.paste(im, ((i % cols) * w, (i // cols) * h))
    S.save(out)


def test(blend, out, pictures=True, views=None):
    import bpy
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=blend)
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    skin = [o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_Dragon")][0]
    kind = arm["kind"]
    poses = FIRE_POSES if kind == "winged" else STORM_POSES
    own, names = owners(skin, arm)
    rest(arm)
    base = skin_check.snapshot(skin)
    rep0 = skin_check.measure(skin, base, own, names)
    lines = [skin_check.summary("rest", rep0)]
    print(lines[-1], flush=True)
    results = {"rest": rep0}
    pics = []
    views = views or {}
    for name, fn in poses:
        rest(arm)
        fn(arm)
        rep = skin_check.measure(skin, base, own, names, paint=pictures)
        results[name] = rep
        lines.append(skin_check.summary(name, rep))
        print(lines[-1], flush=True)
        if pictures:
            p = os.path.join(out, f"pose_{name.replace(' ', '_').replace(',', '')}.png")
            gray_shot(p, skin, arm, view=views.get(name, (35, 20)), color_attr="stretch")
            label(p, f"{name}\nstretch {rep['stretch_max']:.2f}x  crossing {rep['crossing_pairs']}")
            pics.append(p)
    rest(arm)
    if pictures:
        sheet(pics, os.path.join(out, "poses_sheet.png"))
    open(os.path.join(out, "pose_test.txt"), "w").write("\n".join(lines) + "\n")
    json.dump(results, open(os.path.join(out, "pose_test.json"), "w"), indent=1)
    return results


if __name__ == "__main__":
    test(arg("--blend", None), arg("--out", "out/poses"), pictures="--pictures" in sys.argv)
