"""Beat 1 of the dragon fight, the stare-down (step 21): blocking with key poses, gray only.

    python models/stare_down.py --fire fire_rig.blend --storm storm_rig.blend --out OUT_DIR [--render]

Three shots at 24 fps, 144 frames (0 to 6 s), each with its own camera bound to a timeline marker:
  shot 1, frames 1-48:   a jagged peak above a sea of clouds at dusk, slow push in (nobody there yet)
  shot 2, frames 49-96:  the fire dragon drops onto the peak, wings beating, lands, crouches to take
                         the weight, rises, spreads its wings and roars; low-angle slow dolly
  shot 3, frames 97-144: the storm dragon hovers across the gap, a slow wave running down its body
                         and a gentle bob; held low camera from beside the peak, so it floats against the sky
Key poses only: the in-betweens are Blender's own curves. No effects (embers, lightning, glowing
eyes) and no materials beyond gray; the background is a flat dusk tone.

The checks (what the brief asked, measured on the posed skins, not guessed):
  feet on the peak     each foot's lowest skin point against the plateau, on every frame it stands
  no slide, no pops    the motion eye on every bone, frames 49-144, feet planted on the plateau
  rock and body        the collide eye's triangle test (dragon skin vs rock) on every 4th frame, and
                       skin_check's self-crossing count at each key pose
  wings readable       in shot 2's camera: the wing span across the frame, both tips inside the
                       frame, and how square-on the membranes face the camera
  storm floats         its lowest skin point above the cloud sea and how steady its height is
Writes stare_down.blend, the checks (stare_down_checks.txt/.json), the motion and collide reports,
and with --render the preview frames, stare_down_preview.mp4 and stare_down_contact.png.
"""

import json
import math
import os
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

import pose_dragon as PD  # noqa: E402
from openblendeye import skin_check  # noqa: E402

FPS = 24
PT = 30.0                       # the plateau's height (m)
CLOUD = PT - 16.0               # the cloud sea's mean height
STORM_AT = (-3.0, -26.0, PT - 2.0)  # the storm dragon's origin, across the gap, side-on to the peak
STORM_TURN = 90.0                    # degrees about z: its body lies across the gap, head toward +x
NECK_TURN = 50.0                     # its neck swung toward the peak (degrees, over the first 3.2 m)
SHOTS = [(1, 48), (49, 96), (97, 144)]
FIRE_GRAY, STORM_GRAY, ROCK_GRAY, CLOUD_GRAY = (0.60, 0.60, 0.60), (0.66, 0.67, 0.69), (0.33, 0.32, 0.31), (0.80, 0.80, 0.82)
DUSK = (0.26, 0.23, 0.30)


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


# ----------------------------------------------------------------------------- the set

def plateau_r(theta):
    """The flat top's edge: a long ridge (the fire dragon stands at its front end, its tail along it)."""
    c, s = math.cos(theta), math.sin(theta)
    a = 1.9                                      # half width (x)
    b = 4.6 if s > 0 else 2.0                    # forward (-y) 2.0 m, back (+y) 4.6 m for the tail
    return 1.0 / math.sqrt((c / a) ** 2 + (s / b) ** 2)


def value_noise(rng, nx, ny):
    """Smooth 2D noise on [0,1) x [0,1], wrapping in x (round the peak)."""
    G = rng.uniform(-1, 1, (ny + 1, nx))

    def f(x, y):
        x, y = (x % 1.0) * nx, min(max(y, 0.0), 1.0) * ny
        i, j = int(x), min(int(y), ny - 1)
        fx, fy = x - i, y - j
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        a, b = G[j, i % nx], G[j, (i + 1) % nx]
        c, d = G[j + 1, i % nx], G[j + 1, (i + 1) % nx]
        return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy
    return f


def rock_mesh():
    """A jagged gray peak: a flat plateau at PT - 5 mm, then steep broken faces (ridges, gullies and
    ledges from layered noise) down past the cloud sea, with three spires round the rim (none under
    the dragon)."""
    rng = np.random.default_rng(7)
    n1, n2, n3 = value_noise(rng, 7, 4), value_noise(rng, 19, 9), value_noise(rng, 41, 20)
    nt, nr = 96, 44
    th = np.linspace(0, 2 * math.pi, nt, endpoint=False)
    V = []
    for j in range(nr):
        u = j / (nr - 1)                         # 0 at the rim, 1 at the foot
        for t in th:
            r0 = plateau_r(t)
            x = t / (2 * math.pi)
            nz = 1.0 * n1(x, u) + 0.5 * n2(x, u) + 0.25 * n3(x, u)
            rr = r0 + 0.25 + 26.0 * u ** 1.8 + (0.6 + 7.0 * u) * nz
            z = PT - 0.005 - 42.0 * u ** 1.1 + 2.5 * u * n2(x + 0.37, u)
            if j <= 1:
                rr, z = r0 + 0.1 * j, PT - 0.005 - 0.15 * j
            V.append((rr * math.cos(t), rr * math.sin(t), z))
    F = []
    for j in range(nr - 1):
        for i in range(nt):
            a, b = j * nt + i, j * nt + (i + 1) % nt
            F.append((a, b, b + nt, a + nt))
    ci = len(V)                                  # the plateau's top (a fan, flat)
    V.append((0.0, 0.7, PT - 0.005))
    for i in range(nt):
        F.append((ci, (i + 1) % nt, i))
    for (t, h, w) in ((0.95, 4.2, 0.9), (2.35, 3.0, 0.8), (3.9, 2.4, 0.7)):   # spires on the rim
        r0 = plateau_r(t) + 0.6
        cx, cy = r0 * math.cos(t), r0 * math.sin(t)
        base = len(V)
        k = 7
        for q in range(k):
            a = 2 * math.pi * q / k
            rr = w * (0.8 + 0.4 * rng.random())
            V.append((cx + rr * math.cos(a), cy + rr * math.sin(a), PT - 2.0))
        V.append((cx + 0.6 * math.cos(t), cy + 0.6 * math.sin(t), PT + h))
        for q in range(k):
            F.append((base + q, base + (q + 1) % k, base + k))
    me = bpy.data.meshes.new("Peak")
    me.from_pydata(V, [], F)
    me.update()
    ob = bpy.data.objects.new("Peak", me)
    ob.color = (*ROCK_GRAY, 1)
    return ob


def cloud_mesh():
    """The sea of clouds: a wide soft rolling sheet below the peak."""
    n = 260
    x = np.linspace(-260, 260, n)
    X, Y = np.meshgrid(x, x)
    rng = np.random.default_rng(3)
    Z = np.full_like(X, CLOUD)
    for amp, kmin, kmax, n_ in ((0.9, 0.015, 0.04, 5), (0.35, 0.06, 0.15, 10), (0.15, 0.2, 0.45, 12)):
        for _ in range(n_):
            k = rng.uniform(kmin, kmax, 2) * rng.choice([-1, 1], 2)
            Z += amp / math.sqrt(n_) * np.sin(k[0] * X + k[1] * Y + rng.uniform(0, 6.3))
    V = np.c_[X.ravel(), Y.ravel(), Z.ravel()]
    F = []
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            F.append((a, a + 1, a + n + 1, a + n))
    me = bpy.data.meshes.new("Clouds")
    me.from_pydata(V.tolist(), [], F)
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("Clouds", me)
    ob.color = (*CLOUD_GRAY, 1)
    return ob


def append_rig(path, scene):
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = [n for n in src.objects]
    arm = skin = None
    for ob in dst.objects:
        if ob is None:
            continue
        scene.collection.objects.link(ob)
        if ob.type == "ARMATURE":
            arm = ob
        elif ob.type == "MESH" and ob.name.endswith("_Dragon"):
            skin = ob
    return arm, skin


def look(cam, target):
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def camera(scene, name, lens):
    cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    cam.data.lens = lens
    cam.data.clip_end = 1000
    scene.collection.objects.link(cam)
    return cam


def key_cam(cam, frame, loc, target):
    cam.location = Vector(loc)
    look(cam, target)
    cam.keyframe_insert("location", frame=frame)
    cam.keyframe_insert("rotation_euler", frame=frame)


# ----------------------------------------------------------------------------- key poses

def record(arm):
    """Every pose bone's location and rotation right now (the pose a key will hold)."""
    return {pb.name: (tuple(pb.location), tuple(pb.rotation_quaternion)) for pb in arm.pose.bones}


def bake_keys(arm, keys, interp="BEZIER"):
    """keys: [(frame, pose dict)]. Quaternions are kept on the same side as the key before, so
    Blender never turns a bone the long way round between two keys."""
    prev = {}
    for frame, pose in keys:
        for name, (loc, q) in pose.items():
            pb = arm.pose.bones[name]
            q = np.array(q)
            if name in prev and np.dot(prev[name], q) < 0:
                q = -q
            prev[name] = q
            pb.location = loc
            pb.rotation_quaternion = tuple(q)
            pb.keyframe_insert("location", frame=frame)
            pb.keyframe_insert("rotation_quaternion", frame=frame)
    ad = arm.animation_data
    if ad and ad.action:
        for fc in fcurves(ad.action):
            for kp in fc.keyframe_points:
                kp.interpolation = interp


def fcurves(action):
    """The action's F-curves (Blender 5 keeps them in layers, strips and channel bags)."""
    out = []
    if hasattr(action, "layers") and len(action.layers):
        for lay in action.layers:
            for st in lay.strips:
                for cb in getattr(st, "channelbags", []):
                    out += list(cb.fcurves)
    elif hasattr(action, "fcurves"):
        out = list(action.fcurves)
    return out


def wings(arm, raise_=0.0, sweep=0.0, fan=1.0, fore=(0.85, -0.30, 0.45)):
    """Both wings: raise_ lifts the arm (1 = straight up, -0.5 well down), sweep brings it forward
    (+) or back (-), fan spreads the fingers (1 = wide open, 0 = the rest wing's fingers)."""
    PD.sym(PD.aim, arm, "Wing_Arm.L", (0.80, 0.10 - sweep, raise_))
    PD.sym(PD.aim, arm, "Wing_Fore.L", (fore[0], fore[1] - sweep, fore[2] + 0.6 * raise_))
    dirs = {1: (0.80, 0.15, 0.30), 2: (0.62, 0.65, 0.05), 3: (0.40, 0.85, -0.20), 4: (0.20, 0.90, -0.40)}
    rest_dirs = {1: (0.09, 0.92, -0.38), 2: (0.28, 0.83, -0.48), 3: (0.15, 0.74, -0.66), 4: (0.11, 0.65, -0.75)}
    for i in range(1, 5):
        d = np.array(dirs[i]) * fan + np.array(rest_dirs[i]) * (1 - fan)
        d = d + np.array([0, -sweep, 0.5 * raise_])
        PD.sym(PD.aim, arm, f"Wing_F{i}a.L", tuple(d))
        PD.sym(PD.aim, arm, f"Wing_F{i}b.L", tuple(d))


def foot_masks(arm, skin):
    """Each foot's skin (vertices whose main bone is the foot, the toes or the two bones above: the
    pads and claws of a crouching front foot belong to the forearm), by IK handle."""
    own, names = PD.owners(skin, arm)
    m = {}
    for side in (".L", ".R"):
        for leg, above in (("Front", ("Wrist", "Fore")), ("Hind", ("Hock", "Shin"))):
            ids = [names.index(n) for n in (f"{leg}_Foot{side}", f"{leg}_Toes{side}") + tuple(f"{leg}_{a}{side}" for a in above)
                   if n in names]
            m[f"{leg}_IK{side}"] = np.isin(own, ids)
    return m


def plant(arm, skin, masks, ground=0.0, lift=0.005, rounds=2):
    """Keep standing feet on the ground: where a foot's skin dips below ground + lift (the wrist
    pad sinks as the body crouches), raise its IK handle by the difference. Only up, never down."""
    for _ in range(rounds):
        V, _t, _e = skin_check.arrays(skin, evaluated=True)
        moved = False
        for ik, m in masks.items():
            low = float(V[m, 2].min())
            if low < ground + lift - 1e-4:
                PD.move_by(arm, ik, (0, 0, ground + lift - low))
                moved = True
        if not moved:
            break


def fire_keys(arm, skin):
    """The fire dragon's key poses for shot 2 (and held through shot 3), posed with the rig at the
    origin (its own frame: head toward -y)."""
    K = []
    masks = foot_masks(arm, skin)

    def at(frame, root=(0, 0, 0), cog=0.0, tilt=0.0, wing=None, legs=None, neck=None, jaw=0.0):
        PD.rest(arm)
        PD.move_by(arm, "Root", root)
        if tilt:
            PD.turn(arm, "COG", (1, 0, 0), tilt)
        if cog:
            PD.move_by(arm, "COG", (0, 0, cog))
        if legs:
            legs()
        if wing:
            wings(arm, **wing)
        if root == (0, 0, 0):                      # standing: lift the tail off the rock as the body tips and sinks
            PD.turn(arm, "Tail1", (1, 0, 0), 6.0 - tilt + 25.0 * abs(cog))
        if neck:
            neck()
        if jaw:
            PD.jaw_open(arm, jaw)
        if root == (0, 0, 0):
            plant(arm, skin, masks)
        K.append((frame, record(arm)))

    def reach():                                   # legs reaching down and forward for the landing
        PD.sym(PD.move_by, arm, "Front_IK.L", (0.0, -0.25, -0.05))
        PD.sym(PD.move_by, arm, "Hind_IK.L", (0.0, -0.35, -0.10))

    def neck_back():                               # head pulled up and back, winding up the roar
        for n in ("Neck1", "Neck2"):
            PD.turn(arm, n, (1, 0, 0), 8)
        PD.turn(arm, "Head", (1, 0, 0), 10)

    def roar():                                    # neck thrust forward and down, snout level at the gap
        PD.turn(arm, "Neck1", (1, 0, 0), 10)
        PD.turn(arm, "Neck2", (1, 0, 0), 6)
        PD.turn(arm, "Neck3", (1, 0, 0), -6)
        PD.turn(arm, "Head", (1, 0, 0), -6)

    at(49, root=(0, 3.8, 3.4), tilt=12, wing=dict(raise_=0.95, sweep=-0.1, fan=0.9), legs=reach)        # up-stroke, dropping in
    at(53, root=(0, 2.4, 2.1), tilt=10, wing=dict(raise_=-0.55, sweep=0.1, fan=1.0), legs=reach)        # down-stroke
    at(57, root=(0, 1.0, 0.9), tilt=14, wing=dict(raise_=0.75, sweep=0.25, fan=1.0), legs=reach)        # flare to brake
    at(61, root=(0, 0, 0), cog=-0.08, tilt=6, wing=dict(raise_=0.45, sweep=0.15, fan=1.0))             # touchdown
    at(65, cog=-0.20, tilt=-4, wing=dict(raise_=0.10, sweep=0.0, fan=0.8))                            # takes the weight
    at(71, cog=0.0, tilt=3, wing=dict(raise_=0.55, sweep=-0.05, fan=1.0), neck=neck_back)              # rises, wings up
    at(78, cog=-0.05, tilt=-5, wing=dict(raise_=0.65, sweep=0.05, fan=1.0), neck=roar, jaw=28)         # roar
    at(90, cog=-0.05, tilt=-5, wing=dict(raise_=0.62, sweep=0.05, fan=1.0), neck=roar, jaw=30)         # roar held
    at(104, cog=0.0, tilt=-2, wing=dict(raise_=0.50, sweep=0.0, fan=1.0), neck=roar, jaw=12)           # jaw closing, still staring
    at(144, cog=0.0, tilt=-2, wing=dict(raise_=0.48, sweep=0.0, fan=1.0), neck=roar, jaw=8)
    PD.rest(arm)
    return K


def storm_keys(arm, first=97, last=145, step=4):
    """The storm dragon hovering: a slow wave runs from the shoulders to the tail (2 s a cycle),
    the neck swung toward the peak and held steady, legs drawn up a little."""
    K = []
    fr = PD.rest_spine_fn(arm)
    pivot = 3.2

    def fn0(s):
        q = fr(s).copy()
        if s < pivot:
            c = fr(pivot)
            a = math.radians(NECK_TURN) * (pivot - s) / pivot
            d = q - c
            q = c + np.array([d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a), d[2]])
        return q
    for f in range(first, last + 1, step):
        ph = 2 * math.pi * (f - first) / 48.0
        PD.rest(arm)

        def fn(s, ph=ph):
            ramp = min(1.0, max(0.0, (s - pivot) / 3.0))
            w = 2 * math.pi * s / 6.5 - ph
            q = fn0(s).copy()
            q[0] += 0.32 * ramp * math.sin(w)
            q[2] += 0.18 * ramp * math.sin(w + 0.8)
            return q
        PD.path_pose(arm, fn)
        for side in (".L", ".R"):
            sg = 1 if side == ".L" else -1
            PD.move_by(arm, f"Front_IK{side}", (0.0, 0.15, 0.20))
            PD.move_by(arm, f"Hind_IK{side}", (0.0, 0.15, 0.15))
        PD.turn(arm, "Head", (0, 0, 1), 12)
        K.append((f, record(arm)))
    PD.rest(arm)
    return K


def key_hidden(ob, shown_from):
    ob.hide_render = True
    ob.keyframe_insert("hide_render", frame=1)
    ob.hide_render = False
    ob.keyframe_insert("hide_render", frame=shown_from)
    ob.hide_viewport = False


# ----------------------------------------------------------------------------- build

def build(fire_path, storm_path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "Stare_Down"
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 1, 144
    fire, fire_skin = append_rig(fire_path, scene)
    storm, storm_skin = append_rig(storm_path, scene)
    fire_skin.color = (*FIRE_GRAY, 1)
    storm_skin.color = (*STORM_GRAY, 1)
    # poses with each rig at the origin (the pose tools speak in world terms), then place them
    fk = fire_keys(fire, fire_skin)
    sk = storm_keys(storm)
    bake_keys(fire, fk)
    bake_keys(storm, sk)
    fire.location = (0, 0, PT)
    storm.location = STORM_AT
    storm.rotation_euler = (0, 0, math.radians(STORM_TURN))
    for f in range(97, 146, 4):                  # a gentle bob, 2 s a cycle
        storm.location = (STORM_AT[0], STORM_AT[1], STORM_AT[2] + 0.14 * math.sin(2 * math.pi * (f - 97) / 48.0))
        storm.keyframe_insert("location", frame=f)
    key_hidden(fire_skin, 49)
    key_hidden(storm_skin, 97)

    rock = rock_mesh()
    clouds = cloud_mesh()
    scene.collection.objects.link(rock)
    scene.collection.objects.link(clouds)

    world = bpy.data.worlds.new("Dusk")
    world.color = DUSK
    scene.world = world

    c1 = camera(scene, "Cam_Shot1", 32)
    key_cam(c1, 1, (26.0, -40.0, PT + 4.0), (0.0, 0.0, PT - 6.0))
    key_cam(c1, 48, (19.0, -29.5, PT + 2.8), (0.0, 0.0, PT - 4.5))
    c2 = camera(scene, "Cam_Shot2", 22)
    key_cam(c2, 49, (1.4, -7.4, PT + 0.45), (0.0, 0.0, PT + 2.6))
    key_cam(c2, 96, (1.0, -6.3, PT + 0.65), (0.0, -0.2, PT + 2.0))
    c3 = camera(scene, "Cam_Shot3", 50)
    key_cam(c3, 97, (-6.0, -4.0, PT - 2.5), (-1.0, STORM_AT[1], STORM_AT[2] + 2.6))
    for cam in (c1, c2, c3):
        ad = cam.animation_data
        if ad and ad.action:
            for fc in fcurves(ad.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"     # slow even push-ins, no ease
    for (a, _), cam, n in zip(SHOTS, (c1, c2, c3), ("shot1", "shot2", "shot3")):
        m = scene.timeline_markers.new(n, frame=a)
        m.camera = cam
    scene.camera = c1

    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.color_type = "OBJECT"
    sh.show_shadows = True
    sh.shadow_intensity = 0.35
    sh.show_cavity = True
    sh.cavity_type = "WORLD"
    sh.background_type = "WORLD"
    scene.display.render_aa = "5"
    scene.render.resolution_x, scene.render.resolution_y = 640, 360
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    return scene, fire, fire_skin, storm, storm_skin, rock, clouds, (c1, c2, c3), fk, sk


# ----------------------------------------------------------------------------- checks

def world_arrays(ob):
    V, T, _ = skin_check.arrays(ob, evaluated=True)
    M = np.array(ob.matrix_world)
    return (M[:3, :3] @ V.T).T + M[:3, 3], T


def crop(V, T, keep, name):
    """A temporary mesh object of the triangles whose three corners pass keep (world points)."""
    k = keep(V)
    tk = T[k[T].all(1)]
    used = np.unique(tk)
    remap = -np.ones(len(V), int)
    remap[used] = np.arange(len(used))
    me = bpy.data.meshes.new(name)
    me.from_pydata(V[used].tolist(), [], remap[tk].tolist())
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def cam_for(scene, frame):
    for (a, b), m in zip(SHOTS, sorted(scene.timeline_markers, key=lambda m: m.frame)):
        if a <= frame <= b:
            return m.camera
    return scene.camera


def project(scene, cam, P):
    from bpy_extras.object_utils import world_to_camera_view
    return np.array([tuple(world_to_camera_view(scene, cam, Vector(p))) for p in P])


def checks(scene, fire, fire_skin, storm, storm_skin, rock, fk, sk, out):
    t0 = time.perf_counter()
    rep = {}
    lines = []
    foot_sets = {k.replace("_IK", ""): m for k, m in foot_masks(fire, fire_skin).items()}
    rv, rt = world_arrays(rock)
    rock_bvh = BVHTree.FromPolygons(rv.tolist(), rt.tolist())

    # feet and rock, every frame the fire dragon stands (and every 4th for the rock test)
    feet = {k: [] for k in foot_sets}
    rock_hits = []
    for f in range(61, 145):
        scene.frame_set(f)
        V, T = world_arrays(fire_skin)
        for k, m in foot_sets.items():
            feet[k].append(float(V[m, 2].min() - (PT - 0.005)))
        if f % 4 == 1 or f in (61, 65, 78, 90):
            bv = BVHTree.FromPolygons(V.tolist(), T.tolist())
            n = len(bv.overlap(rock_bvh))
            rock_hits.append((f, n))
    rep["feet_gap_m"] = {k: {"min": round(min(v), 4), "max": round(max(v), 4)} for k, v in feet.items()}
    rep["fire_rock_crossings"] = rock_hits
    lines.append("Feet on the plateau, frames 61-144 (lowest skin point of each foot above the rock top):")
    for k, v in rep["feet_gap_m"].items():
        lines.append(f"  {k}: {v['min'] * 100:.1f} to {v['max'] * 100:.1f} cm")
    worst = max(rock_hits, key=lambda x: x[1])
    lines.append(f"Fire dragon skin crossing the rock: {sum(n for _, n in rock_hits)} triangle pairs over "
                 f"{len(rock_hits)} frames checked (worst frame {worst[0]}: {worst[1]})")

    print("checks: the collide eye's own pair test ({:.0f} s)".format(time.perf_counter() - t0), flush=True)
    # the collide eye's own pair test (inside depth and gap) at the standing key poses
    from openblendeye import collide
    ce = []
    # (on the part of each mesh within 0.6 m of the plateau: the eye samples every edge, and the
    # whole skins, a million edges, run it out of memory)
    rock_part = crop(rv, rt, lambda P: (P[:, 2] > PT - 1.0) & (np.hypot(P[:, 0], P[:, 1] - 0.7) < 6.0), "Peak_top")
    rock_m = collide.world_mesh(rock_part, bpy.context.evaluated_depsgraph_get())
    for f in (61, 65, 78, 90, 120):
        scene.frame_set(f)
        V, T = world_arrays(fire_skin)
        part = crop(V, T, lambda P: P[:, 2] < PT + 0.6, "Fire_low")
        res = collide.check_pair(collide.world_mesh(part, bpy.context.evaluated_depsgraph_get()), rock_m, 0.01)
        bpy.data.objects.remove(part)
        ce.append({"frame": f, "status": res["status"], "depth_m": round(res.get("depth", 0.0), 4),
                   "deepest_point": res.get("deepest_point"),
                   "gap_m": None if res.get("gap") is None else round(res["gap"], 4)})
    bpy.data.objects.remove(rock_part)
    rep["collide_fire_rock"] = ce
    lines.append("Collide eye, fire dragon vs the peak (1 cm tolerance): " + ", ".join(
        f"frame {c['frame']} {c['status']}" + (f" {c['depth_m'] * 100:.1f} cm deep" if c["status"] == "poke-through" else "")
        for c in ce))

    print("checks: self crossings at the key poses ({:.0f} s)".format(time.perf_counter() - t0), flush=True)
    # self crossings at the key poses
    lines.append("Skin crossing itself at the key poses (new triangle pairs since rest, away from joints; at joints in brackets):")
    sc, scj = {}, {}
    fire_rest = skin_check.rest_crossings(fire_skin)
    storm_rest = skin_check.rest_crossings(storm_skin)
    for f, _ in fk:
        scene.frame_set(min(f, 144))
        sc[f"fire {f}"], scj[f"fire {f}"] = skin_check.posed_crossings(fire_skin, fire_rest)
    for f in (97, 109, 121, 133, 144):
        scene.frame_set(f)
        sc[f"storm {f}"], scj[f"storm {f}"] = skin_check.posed_crossings(storm_skin, storm_rest)
    rep["self_crossings_joint_pairs"] = scj
    rep["self_crossings"] = sc
    lines.append("  " + ", ".join(f"{k}: {v} ({scj[k]})" for k, v in sc.items()))

    print("checks: wings in shot 2's camera ({:.0f} s)".format(time.perf_counter() - t0), flush=True)
    # wings in shot 2's camera
    cam2 = [m.camera for m in scene.timeline_markers if m.name == "shot2"][0]
    wl = []
    for f in (49, 53, 57, 61, 65, 71, 78, 90, 96):
        scene.frame_set(f)
        pts, normals = [], []
        for side in (".L", ".R"):
            tips = [fire.matrix_world @ fire.pose.bones[f"Wing_F{i}b{side}"].tail for i in (1, 2, 3, 4)]
            sh = fire.matrix_world @ fire.pose.bones[f"Wing_Arm{side}"].head
            pts += [np.array(t) for t in tips]
            n = np.cross(np.array(tips[0] - sh), np.array(tips[3] - sh))
            normals.append(n / (np.linalg.norm(n) + 1e-9))
        uv = project(scene, cam2, pts)
        inside = bool(((uv[:, 0] > 0) & (uv[:, 0] < 1) & (uv[:, 1] > 0) & (uv[:, 1] < 1) & (uv[:, 2] > 0)).all())
        span = float(uv[:, 0].max() - uv[:, 0].min())
        view = np.array(fire.matrix_world @ fire.pose.bones["Chest"].head) - np.array(cam2.matrix_world.translation)
        view /= np.linalg.norm(view)
        face = [round(abs(float(n @ view)), 2) for n in normals]
        wl.append({"frame": f, "span_of_frame": round(span, 2), "tips_in_frame": inside, "face_on": face})
    rep["wings_shot2"] = wl
    lines.append("Wings in shot 2's camera (span = share of the frame's width; face-on 1 = membrane square to the "
                 "camera, 0 = edge-on):")
    for w in wl:
        lines.append(f"  frame {w['frame']}: span {w['span_of_frame']:.2f}, tips in frame {w['tips_in_frame']}, "
                     f"face-on L {w['face_on'][0]:.2f} R {w['face_on'][1]:.2f}")

    print("checks: storm floats ({:.0f} s)".format(time.perf_counter() - t0), flush=True)
    # storm floats
    lows, heads = [], []
    for f in range(97, 145):
        scene.frame_set(f)
        V, _ = world_arrays(storm_skin)
        lows.append(float(V[:, 2].min()))
        heads.append(np.array(storm.matrix_world @ storm.pose.bones["Head"].tail))
    H = np.array(heads)
    rep["storm"] = {"lowest_above_clouds_m": round(min(lows) - CLOUD, 2), "lowest_range_m": [round(min(lows), 3), round(max(lows), 3)],
                    "head_height_range_m": round(float(H[:, 2].max() - H[:, 2].min()), 3),
                    "head_drift_m": round(float(np.linalg.norm(H.max(0) - H.min(0))), 3),
                    "gap_to_fire_head_m": None}
    scene.frame_set(120)
    fh = np.array(fire.matrix_world @ fire.pose.bones["Head"].tail)
    sh_ = np.array(storm.matrix_world @ storm.pose.bones["Head"].tail)
    rep["storm"]["gap_to_fire_head_m"] = round(float(np.linalg.norm(fh - sh_)), 2)
    s = rep["storm"]
    lines.append(f"Storm dragon, frames 97-144: lowest point {s['lowest_above_clouds_m']:.1f} m above the cloud sea "
                 f"(between {s['lowest_range_m'][0] - CLOUD:.2f} and {s['lowest_range_m'][1] - CLOUD:.2f}), head height moves "
                 f"{s['head_height_range_m'] * 100:.0f} cm, head drifts {s['head_drift_m'] * 100:.0f} cm in all, "
                 f"{s['gap_to_fire_head_m']:.1f} m from the fire dragon's snout")
    rep["seconds"] = round(time.perf_counter() - t0, 1)
    open(os.path.join(out, "stare_down_checks.txt"), "w").write("\n".join(lines) + "\n")
    json.dump(rep, open(os.path.join(out, "stare_down_checks.json"), "w"), indent=1)
    print("\n".join(lines), flush=True)
    return rep


# ----------------------------------------------------------------------------- preview

def render(scene, out, frames=None):
    fdir = os.path.join(out, "frames")
    os.makedirs(fdir, exist_ok=True)
    frames = frames or range(scene.frame_start, scene.frame_end + 1)
    t0 = time.perf_counter()
    for f in frames:
        scene.frame_set(f)
        scene.camera = cam_for(scene, f)
        scene.render.filepath = os.path.join(fdir, f"f{f:04d}.png")
        bpy.ops.render.render(write_still=True)
    print(f"rendered {len(list(frames))} frames in {time.perf_counter() - t0:.0f} s", flush=True)
    return fdir


def encode(fdir, path):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(fdir, "f%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", path], check=True)


def contact(fdir, path, frames, captions):
    from PIL import Image, ImageDraw
    from openblendeye.grid import _font
    ims = [Image.open(os.path.join(fdir, f"f{f:04d}.png")).convert("RGB") for f in frames]
    w, h = ims[0].size
    cols = 4
    rows = (len(ims) + cols - 1) // cols
    S = Image.new("RGB", (w * cols, (h + 26) * rows), (255, 255, 255))
    dr = ImageDraw.Draw(S)
    ft = _font(16)
    for i, (im, f) in enumerate(zip(ims, frames)):
        x, y = (i % cols) * w, (i // cols) * (h + 26)
        S.paste(im, (x, y + 26))
        dr.text((x + 6, y + 4), f"frame {f} ({(f - 1) / FPS:.1f} s)  {captions.get(f, '')}", fill=(20, 20, 20), font=ft)
    S.save(path)


CAPTIONS = {1: "shot 1: the peak", 24: "push in", 48: "end of shot 1", 49: "shot 2: dropping in", 53: "down-stroke",
            57: "flare", 61: "touchdown", 65: "takes the weight", 71: "rises", 78: "roar", 90: "roar held",
            97: "shot 3: storm dragon", 112: "hover", 128: "hover", 144: "end of beat 1"}


def main():
    out = os.path.abspath(arg("--out", "out/stare_down"))
    os.makedirs(out, exist_ok=True)
    t0 = time.perf_counter()
    scene, fire, fire_skin, storm, storm_skin, rock, clouds, cams, fk, sk = build(arg("--fire", None), arg("--storm", None))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "stare_down.blend"), compress=True)
    print(f"built and saved in {time.perf_counter() - t0:.0f} s", flush=True)
    if "--no-checks" not in sys.argv:
        checks(scene, fire, fire_skin, storm, storm_skin, rock, fk, sk, out)
        from openblendeye import motion
        # the fire rig's feet are the ones on the plateau (the storm rig's own feet never touch it)
        feet = [f"{fire.name}:{a}_{b}{s}" for a in ("Front", "Hind") for b in ("Foot", "Toes") for s in (".L", ".R")]
        motion.run(scene, list(range(49, 145)), os.path.join(out, "motion_fire"), floor=PT, plant_height=0.2, feet=feet,
                   source="stare_down.blend (both rigs; feet = fire dragon)")
    if "--render" in sys.argv:
        frames = None
        if arg("--frames", None):
            a, b = map(int, arg("--frames", None).split(","))
            frames = range(a, b + 1)
        fdir = render(scene, out, frames)
        if frames is None:
            encode(fdir, os.path.join(out, "stare_down_preview.mp4"))
            contact(fdir, os.path.join(out, "stare_down_contact.png"), sorted(CAPTIONS), CAPTIONS)
    print(f"total {time.perf_counter() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
