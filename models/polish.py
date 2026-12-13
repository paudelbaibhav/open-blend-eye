"""Motion polish of the whole gray dragon fight (step 26): from blocking to smooth motion, same story.

    python models/polish.py --beats12 dragon_fight_beats_1_2.blend --before dragon_fight.blend \
                            --out OUT_DIR [--render]

Blocking gives key poses; polish makes the motion between them smooth and believable without
changing the story, the beats or the shot list. This pass:

1. Rebuilds beat 3 from beat 2's saved file (models/finish.py), with three changes to its plan:
   the strike reaction spreads over 7 frames instead of 3 (it was a jolt, too fast for the slow
   motion), the storm dragon's last glide carries on until it hovers above the peak (it stopped over
   the near edge of the gap), and the roar shot's camera whips round at its end to catch the fire
   dragon's leap (the leap happened off screen).
2. Opens the fire dragon's wings in flight: every down-stroke that hung the wings straight down
   (they read as folded) now stops level or a little below (raise -0.5 becomes about -0.22), in all
   three beats. On the last clash the wings sweep back, so the heads meet instead of a wing.
3. Puts every frame on ones: beat 2 was on twos and both dragons were keyed every 3 to 4 frames in
   places; every frame from 49 to 480 now gets its own key (openblendeye.curve_polish.bake_to_ones).
4. Smooths every curve with Blender's own Butterworth filter (Graph Editor > Key > Smooth >
   Butterworth, run headless through openblendeye.curve_polish), per group of bones with its own
   cut-off, holding the frames that must stay exact: each hit of the flurry and every frame where
   the fire dragon stands on the peak (its root, centre of gravity and feet).
5. Re-solves the hits that the changes touched (the fire dragon slides along the line of the blow
   until the skins are 2 cm apart, eased over the frames around the hit instead of moved in a block)
   and pushes apart, with the same easing, any frame where the two skins cross.
6. Brings the first impact closer (shot 5 was so wide that the two dragons did not read as face to
   face), and re-aims the last shot so the storm dragon stays big and in frame above the peak.

Then the checks (on every frame now, not every other): the two skins crossing, each skin against
the rock, the hits touching, the feet on the plateau, the storm dragon above the clouds, the fall
clear of the rock, the skins crossing themselves at the key poses, how jerky every bone is per shot
(curve_polish.jolts, before and after), the motion eye's slides and pops, the shot check on every
cut, and a scene diff against the blocked file.
"""

import json
import math
import os
import shutil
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
from scipy.spatial import cKDTree  # noqa: E402

import clash as C  # noqa: E402
import finish as F  # noqa: E402
import pose_dragon as PD  # noqa: E402
import stare_down as SD  # noqa: E402
from openblendeye import curve_polish as CP  # noqa: E402
from openblendeye import skin_check  # noqa: E402

FPS = 24
PT = SD.PT
FIRST, LAST = 1, 480
SHOTS = [(1, 48), (49, 96), (97, 144), (145, 168), (169, 192), (193, 288), (289, 336), (337, 384), (385, 408),
         (409, 480)]
SHOT_NAMES = ["1 the peak", "2 fire lands", "3 storm hovers", "4 launch", "5 first impact", "6 the flurry",
              "7 clash, apart", "8 the roar", "9 the strike", "10 the fall"]
STANDING = [(61, 150), (317, 365)]        # the fire dragon on the peak (touchdown 61, spring 150; lands 317, springs 365)
HITS = {203: "fire_claw_R", 219: "storm_bite", 237: "storm_tail", 251: "fire_tail", 267: "fire_bite",
        283: "storm_claw", 293: "clash"}
GAP = C.GAP
OUT = "."


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


# ----------------------------------------------------------------------------- wings

def soft(w):
    """A wing shape that never hangs straight down: down-strokes stop level or a little below,
    fingers spread (the fold read as wings tucked away in flight)."""
    w = dict(w)
    if w["raise_"] < 0:
        w["raise_"] = max(0.45 * w["raise_"], -0.25)
        w["fan"] = max(w["fan"], 0.95)
    return w


CLASH_WINGS = {290: dict(raise_=0.75, sweep=-0.10, fan=0.95),      # wind-up: wings lift
               293: dict(raise_=0.90, sweep=-0.35, fan=0.75)}      # the clash: wings swept back, heads meet


def wing_jobs():
    """(frame, setup, wing shape) for every fire dragon key whose wings change. setup is how the
    body was posed before the wings in the blocking (the wing's own turn depends on its parent's)."""
    jobs = [(53, dict(root=(0, 2.4, 2.1), tilt=10), soft(dict(raise_=-0.55, sweep=0.1, fan=1.0)))]  # beat 1's down-stroke
    for f, kw, role in C.fire_plan():
        w = kw.get("wing")
        if f in CLASH_WINGS:
            jobs.append((f, {}, CLASH_WINGS[f]))
        elif w and w["raise_"] < 0:
            jobs.append((f, {}, soft(w)))
    return jobs


def wing_bones(arm):
    return [pb.name for pb in arm.pose.bones if pb.name.startswith("Wing_")]


def repose_wings(scene, fire, jobs, log):
    """Pose the wings again at those keys (with the rig at the origin, as the blocking did) and key
    only the wing bones."""
    names = wing_bones(fire)
    ad = fire.animation_data
    act, slot = ad.action, getattr(ad, "action_slot", None)
    loc = tuple(fire.location)
    ad.action = None
    fire.location = (0, 0, 0)
    bpy.context.view_layer.update()
    poses = []
    for f, setup, w in jobs:
        PD.rest(fire)
        if setup.get("root"):
            PD.move_by(fire, "Root", setup["root"])
        if setup.get("tilt"):
            PD.turn(fire, "COG", (1, 0, 0), setup["tilt"])
        SD.wings(fire, **w)
        poses.append((f, {n: (tuple(fire.pose.bones[n].location), tuple(fire.pose.bones[n].rotation_quaternion))
                          for n in names}))
    PD.rest(fire)
    fire.location = loc
    F.attach(fire, act, slot)
    for f, pose in poses:
        scene.frame_set(f)
        for n, (l, q) in pose.items():
            pb = fire.pose.bones[n]
            q = np.array(q)
            if np.dot(np.array(pb.rotation_quaternion), q) < 0:
                q = -q
            pb.location = l
            pb.rotation_quaternion = tuple(q)
            pb.keyframe_insert("location", frame=f)
            pb.keyframe_insert("rotation_quaternion", frame=f)
    log(f"wings posed again at {len(poses)} keys: {', '.join(str(f) for f, _ in poses)}")


# ----------------------------------------------------------------------------- beat 3, rebuilt

def scaled(turns, k):
    return [(n, ax, d * k) for n, ax, d in turns]


def fire_plan3():
    """finish.fire_plan with the strike reaction spread over 7 frames and soft wings."""
    P = []

    def k(f, cog, role="", **kw):
        if "wing" in kw:
            kw["wing"] = soft(kw["wing"])
        P.append((f, dict(cog=cog, **kw), role))
    k(371, (0.0, -1.6, 32.6), pitch=12, wing=C.wing_beat(0), legs="trail", neck=C.NECK_FWD)
    k(378, (0.08, -3.6, 33.4), pitch=8, wing=C.wing_beat(1, 1.1), neck=C.NECK_FWD)
    k(385, (0.16, -5.7, 34.3), pitch=5, wing=C.wing_beat(0), neck=C.NECK_FWD, jaw=12)
    k(F.STRIKE - 1, (0.28, -7.6, 35.0), pitch=0, wing=dict(raise_=-0.2, sweep=0.1, fan=1.0), neck=C.NECK_FWD, jaw=30,
      role="strike")
    # struck: the arch builds over 7 frames (it was 3), then hangs for the silence
    k(394, (0.29, -7.70, 35.02), pitch=9, wing=dict(raise_=0.40, sweep=-0.10, fan=1.0), legs="reach",
      neck=scaled(F.NECK_ARCH, 0.45), tail=scaled(F.TAIL_ARCH, 0.45), jaw=32)
    k(398, (0.30, -7.85, 35.0), pitch=22, wing=F.WINGS_FLUNG, legs="reach", neck=F.NECK_ARCH, tail=F.TAIL_ARCH, jaw=34)
    k(402, (0.31, -8.15, 34.92), pitch=27, wing=F.WINGS_FLUNG, legs="reach", neck=F.NECK_ARCH, tail=F.TAIL_ARCH, jaw=34)
    k(406, (0.32, -8.6, 34.6), pitch=14, wing=dict(raise_=0.9, sweep=-0.28, fan=0.85), legs="reach", neck=F.NECK_UP,
      jaw=20)
    # the fall, as blocked
    lim = dict(wing=F.WINGS_TRAIL, legs="trail", neck=F.NECK_LIMP, tail=F.TAIL_LIMP)
    k(411, (0.35, -9.1, 33.9), pitch=0, roll=8, jaw=12, **lim)
    k(421, (0.4, -10.2, 32.0), pitch=-20, roll=18, jaw=10, **lim)
    k(433, (0.5, -12.0, 28.9), pitch=-40, roll=30, jaw=10, **lim)
    k(447, (0.6, -14.2, 24.4), pitch=-58, roll=42, jaw=10, **lim)
    k(463, (0.7, -16.6, 18.6), pitch=-70, roll=55, jaw=10, **lim)
    k(480, (0.8, -18.8, 11.6), pitch=-78, roll=65, jaw=10, **lim)
    return P


_storm_plan_blocked = F.storm_plan


def storm_plan3():
    """finish.storm_plan with the glide carried on over the peak, easing into the hover."""
    p = _storm_plan_blocked()
    head = [h for h in p["head"] if h[0] <= 408]
    head += [(418, (0.4, -18.4, 36.6)),
             (430, (0.7, -15.0, 37.4)),
             (442, (1.0, -10.6, 38.1)),
             (454, (1.2, -5.9, 38.4)),
             (466, (1.4, -1.9, 38.3)),
             (474, (1.5, 0.6, 38.1)),
             (480, (1.5, 1.5, 38.0))]           # its neck over the plateau's middle, the body trailing back over the edge
    p["head"] = head
    return p


def make_cameras3(scene, fire, storm):
    """finish.make_cameras with two changes: shot 8 whips round at its end to the fire dragon's leap,
    shot 10 ends on the storm dragon hovering above the peak."""
    cams = []

    def cam(name, lens, keys, shake=None, interp="BEZIER"):
        c = SD.camera(scene, name, lens)
        for f, loc, tgt in keys:
            SD.key_cam(c, f, loc, tgt)
        for fc in SD.fcurves(c.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = interp
        unwrap(c)
        if shake:
            add_shake(scene, c, shake)
        cams.append(c)
        return c

    def sw(f, bone="S00"):
        scene.frame_set(f)
        return np.array(storm.matrix_world @ storm.pose.bones[bone].head)

    def fw(f, bone="Chest"):
        scene.frame_set(f)
        return np.array(fire.matrix_world @ fire.pose.bones[bone].head)

    h0, h1 = sw(337), sw(364)
    p8a, p8b = (-3.0, -11.0, PT - 3.4), (-2.4, -12.0, PT - 3.1)
    c8 = cam("Cam_Shot8_roar", 24, [(337, p8a, (h0[0] - 2.5, h0[1] - 1.0, h0[2] + 1.0)),
                                    (364, p8b, (h1[0] - 1.6, h1[1] - 0.8, h1[2] - 0.4)),     # the roar building
                                    (371, (-2.3, -12.3, PT - 3.0), fw(371)),                  # whip round: the leap
                                    (377, (-2.25, -12.45, PT - 2.95), fw(377)),
                                    (384, (-2.2, -12.6, PT - 2.9), fw(384))], interp="LINEAR")
    m = 0.7 * fw(F.STRIKE) + 0.3 * sw(F.STRIKE, "S04")
    c9 = cam("Cam_Shot9_strike", 24, [(385, (m[0] + 16.0, m[1] + 0.5, m[2] + 1.0), m),
                                      (408, (m[0] + 14.5, m[1] + 0.5, m[2] + 0.8), m + np.array([0, 0.2, -0.2]))],
             shake=[(F.STRIKE + 1, 1.6)], interp="LINEAR")
    c10 = cam("Cam_Shot10_fall", 30, [(409, (15.0, -15.0, 34.0), fw(411)),
                                      (440, (22.5, -15.5, 36.0), (0.6, -11.5, 31.5)),
                                      (480, (26.0, -9.5, 36.0), (0.9, -3.2, 33.2))])
    for f, c in ((337, c8), (385, c9), (409, c10)):
        mk = scene.timeline_markers.new(f"cut{f}", frame=f)
        mk.camera = c
    return cams


def unwrap(c):
    """Keep each camera turn on the short way round: look() gives angles in -180..180, and a key
    at -170 after one at 170 would make the camera spin the long way between them."""
    for fc in SD.fcurves(c.animation_data.action):
        if fc.data_path != "rotation_euler":
            continue
        prev = None
        for kp in sorted(fc.keyframe_points, key=lambda k: k.co[0]):
            v = kp.co[1]
            if prev is not None:
                while v - prev > math.pi:
                    v -= 2 * math.pi
                while v - prev < -math.pi:
                    v += 2 * math.pi
            d = v - kp.co[1]
            kp.co[1] += d
            kp.handle_left[1] += d
            kp.handle_right[1] += d
            prev = v
        fc.update()


def add_shake(scene, c, shake):
    for f, amp in shake:
        scene.frame_set(f)
        for df, a in ((0, amp), (2, -0.6 * amp), (4, 0.3 * amp), (6, 0.0)):
            c.rotation_euler = tuple(np.array(c.rotation_euler) + np.radians([a, 0.6 * a, 0]))
            c.keyframe_insert("rotation_euler", frame=f + df)


def recam_shot5(scene, fire, storm, log):
    """Shot 5, the first impact: closer and square on to the line between the two heads."""
    c = bpy.data.objects["Cam_Shot5"]
    c.animation_data_clear()

    def mid(f):
        scene.frame_set(f)
        return (C.bone_world(fire, "Head") + C.bone_world(storm, "S00")) / 2
    m5, m184 = mid(176), mid(184)
    c.data.lens = 32
    SD.key_cam(c, 169, (m5[0] + 12.0, m5[1] - 0.3, m5[2] + 0.9), m5)
    SD.key_cam(c, 192, (m5[0] + 11.0, m5[1] - 0.3, m5[2] + 1.1), m184)
    for fc in SD.fcurves(c.animation_data.action):
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
    unwrap(c)
    add_shake(scene, c, [(177, 1.2)])
    log("shot 5's camera: 12 m from the two heads on a 32 mm lens (was 14.5 m on 30 mm)")


# ----------------------------------------------------------------------------- smoothing

def groups(arm):
    fc = CP.fcurves(arm)

    def bone(c):
        p = c.data_path
        return p.split('"')[1] if p.startswith("pose.bones") else ""
    out = {}
    for c in fc:
        b = bone(c)
        if arm.name == "Fire_Rig":
            g = ("body" if b in ("Root", "COG") else "feet" if "_IK" in b else "wing" if b.startswith("Wing_")
                 else "rest")
        else:
            g = ("legs" if ("_IK" in b or "_Pole" in b or b.startswith(("Front_", "Hind_"))) else
                 "fine" if b.startswith(("Whisker", "Jaw", "Tuft", "Beard", "Head")) else "spine")
        out.setdefault(g, []).append(c)
    return out


def storm_world_smooth(scene, storm, skins, spans, cutoff=2.5, roll_cutoff=1.5, log=print):
    """Smooth the storm dragon's body where it is, not bone by bone: record where each joint of its
    spine is in the world on every frame, low-pass those paths over time (Butterworth, both ways so
    nothing lags), then lay the spine back along the smoothed joints, keeping each bone's length and
    its twist close to what it was. Its legs, head and whiskers ride on the spine, so they come out
    smooth too. spans: (first, last) frame ranges filtered on their own (a cut between them)."""
    from scipy.signal import butter, filtfilt
    from mathutils import Matrix
    chain = PD.chain_names(storm)
    hid = [(o, o.hide_viewport) for o in skins]
    for o, _ in hid:
        o.hide_viewport = True                      # nothing deforms while we record and re-pose
    mw = storm.matrix_world.copy()
    b, a = butter(4, cutoff / (FPS / 2))
    total = 0.0
    for f0, f1 in spans:
        frames = list(range(f0, f1 + 1))
        J = np.zeros((len(frames), len(chain) + 1, 3))
        X = np.zeros((len(frames), len(chain), 3))
        for i, f in enumerate(frames):
            scene.frame_set(f)
            for j, n in enumerate(chain):
                pb = storm.pose.bones[n]
                M = mw @ pb.matrix
                J[i, j] = M.translation
                X[i, j] = np.array(M.to_3x3().col[0])
            J[i, -1] = np.array(mw @ storm.pose.bones[chain[-1]].tail)
        pad = min(3 * max(len(a), len(b)), len(frames) - 1)
        Js = filtfilt(b, a, J, axis=0, padlen=pad)
        # the roll of each bone about its own length, as an angle from a frame carried along in time
        # without turning (so a fast roll is a fast-changing angle, not a vector passing through
        # zero), unwrapped, low-passed harder than the joints, and put back
        Y = Js[:, 1:] - Js[:, :-1]
        Y /= np.linalg.norm(Y, axis=2, keepdims=True) + 1e-12
        ref = np.zeros_like(X)
        th = np.zeros(X.shape[:2])
        for i in range(len(frames)):
            r = X[0] if i == 0 else ref[i - 1]
            r = r - np.sum(r * Y[i], axis=1, keepdims=True) * Y[i]
            r /= np.linalg.norm(r, axis=1, keepdims=True) + 1e-12
            ref[i] = r
            xo = X[i] - np.sum(X[i] * Y[i], axis=1, keepdims=True) * Y[i]
            xo /= np.linalg.norm(xo, axis=1, keepdims=True) + 1e-12
            th[i] = np.arctan2(np.sum(np.cross(r, xo) * Y[i], axis=1), np.sum(r * xo, axis=1))
        th = np.unwrap(th, axis=0)
        rb, ra = butter(2, roll_cutoff / (FPS / 2))
        ths = filtfilt(rb, ra, th, axis=0, padlen=min(3 * max(len(ra), len(rb)), len(frames) - 1))
        c, s_ = np.cos(ths)[..., None], np.sin(ths)[..., None]
        Xs = ref * c + np.cross(Y, ref) * s_          # ref turned by the smoothed roll about Y
        total = max(total, float(np.linalg.norm(Js - J, axis=2).max()))
        for i, f in enumerate(frames):
            scene.frame_set(f)
            for j, n in enumerate(chain):
                pb = storm.pose.bones[n]
                y = Js[i, j + 1] - Js[i, j]
                y /= np.linalg.norm(y) + 1e-12
                x = Xs[i, j] - np.dot(Xs[i, j], y) * y
                x /= np.linalg.norm(x) + 1e-12
                z = np.cross(x, y)
                R = Matrix(np.stack([x, y, z], axis=1).tolist())
                head = Js[i, 0] if j == 0 else np.array(mw @ storm.pose.bones[chain[j - 1]].tail)
                W = Matrix.Translation(Vector(head)) @ R.to_4x4()
                pb.matrix = mw.inverted() @ W
                bpy.context.view_layer.update()
            for n in chain:
                pb = storm.pose.bones[n]
                pb.keyframe_insert("location", frame=f)
                pb.keyframe_insert("rotation_quaternion", frame=f)
    for o, h in hid:
        o.hide_viewport = h
    CP.quat_fix(storm, spans[0][0], spans[-1][1])
    log(f"  storm spine smoothed in the world below {cutoff:g} Hz over {', '.join(f'{x}-{y}' for x, y in spans)}: "
        f"joints moved {total * 100:.0f} cm at most")


def standing_frames():
    return [f for a, b in STANDING for f in range(a, b + 1)]


def smooth_all(scene, fire, storm, log):
    """Butterworth on the curves, per group. The hits are not held (a frame pinned between smoothed
    neighbours becomes a kink of its own); contact is fitted again afterwards. Where the fire dragon
    stands (61-150, 317-365), its root, centre of gravity and feet are held, so the feet stay planted
    and the spring stays sharp."""
    stand = standing_frames()
    plan = {  # group: (cut-off Hz, held frames); None: left as it is
        "Fire_Rig": {"body": (3.0, stand), "feet": (3.0, stand), "wing": (5.0, []), "rest": (4.0, [])},
        # the storm dragon's spine is fitted to a path every frame: each bone's own turn jumps about
        # while the chain as a whole moves smoothly (the jumps cancel along it), so smoothing the
        # bones one by one breaks the cancelling and the body wobbles by metres. Its path is smooth
        # already; only its legs, whiskers, jaw and tuft get the filter.
        "Storm_Rig": {"spine": None, "legs": (2.0, []), "fine": (4.0, [])},
    }
    CP.quat_fix(storm, 97, LAST)
    storm_world_smooth(scene, storm, [bpy.data.objects["Fire_Dragon"], bpy.data.objects["Storm_Dragon"]],
                       [(145, LAST)], cutoff=2.5, log=log)
    for arm, a in ((fire, 49), (storm, 97)):
        CP.quat_fix(arm, a, LAST)            # one hemisphere first: a sign flip between frames smooths into a spin
        g = groups(arm)
        for name, curves in g.items():
            if plan[arm.name][name] is None:
                log(f"  {arm.name} {name}: {len(curves)} curves left as they are")
                continue
            cut, hold = plan[arm.name][name]
            n = CP.butterworth(arm, a, LAST, hold=hold, cutoff=cut, order=4, blend_in_out=3, curves=curves)
            log(f"  {arm.name} {name}: {n} curves smoothed below {cut:g} Hz, {len(set(hold))} frames held")
        CP.quat_fix(arm, a, LAST)
    # the storm dragon's own bob in beat 1 is an object key, smooth too
    CP.butterworth(storm, 97, 145, cutoff=2.0, curves=[c for c in CP.fcurves(storm) if c.data_path == "location"])


# ----------------------------------------------------------------------------- contact

def hit_gap(scene, fire, fire_skin, storm, storm_skin, frame, name):
    who, sb, tb = C.STRIKERS[name]
    scene.frame_set(frame)
    Vf, _ = C.world_skin(fire_skin)
    Vs, _ = C.world_skin(storm_skin)
    if who == "fire":
        att, tgt = Vf[C.part_mask(fire_skin, fire, sb)], (Vs if tb is None else Vs[C.part_mask(storm_skin, storm, tb)])
    else:
        att, tgt = Vs[C.part_mask(storm_skin, storm, sb)], (Vf if tb is None else Vf[C.part_mask(fire_skin, fire, tb)])
    d, i = cKDTree(tgt).query(att)
    j = int(np.argmin(d))
    a, b = att[j], tgt[i[j]]
    dd = cKDTree(Vs).query(Vf)[0]
    own, names = PD.owners(fire_skin, fire)
    k = int(np.argmin(dd))
    return dict(part_gap=float(d[j]), a=a, b=b, who=who, gap=float(dd.min()), fire_part=names[own[k]], Vf=Vf, Vs=Vs)


def bump(f, c, half):
    """Raised cosine weight: 1 at frame c, 0 at c +- (half + 1)."""
    u = abs(f - c) / (half + 1)
    return 0.5 * (1 + math.cos(math.pi * u)) if u < 1 else 0.0


def shift_eased(scene, fire, centre, delta, half, lo=None, hi=None):
    for f in range(centre - half, centre + half + 1):
        if (lo is not None and f < lo) or (hi is not None and f > hi):
            continue
        w = bump(f, centre, half)
        if w > 1e-4:
            scene.frame_set(f)
            C.fire_root_shift(fire, f, np.array(delta) * w)


def solve_hit(scene, fire, fire_skin, storm, storm_skin, frame, name, log, half=5, apply=True):
    """Slide the fire dragon along the line of the blow until the skins are GAP apart at the hit, eased
    over the frames around it. With apply=False only return the move (a vector in metres)."""
    h = hit_gap(scene, fire, fire_skin, storm, storm_skin, frame, name)
    a, b = h["a"], h["b"]
    w = (b - a) if h["who"] == "fire" else (a - b)
    dist0 = float(np.linalg.norm(w))
    w = w / (dist0 + 1e-9)
    Vf, Vs = h["Vf"], h["Vs"]
    c = (a + b) / 2
    fsub = Vf[np.linalg.norm(Vf - c, axis=1) < dist0 + 3.0]
    rng = np.random.default_rng(frame)
    if len(fsub) > 25000:
        fsub = fsub[rng.choice(len(fsub), 25000, replace=False)]
    kd = cKDTree(Vs[np.linalg.norm(Vs - c, axis=1) < dist0 + 4.0])

    def mind(t):
        return float(kd.query(fsub + t * w)[0].min())
    t = -0.1
    while mind(t) < GAP and t > -6.0:
        t -= 0.1
    lo, hi, x = t, None, t
    while x < dist0 + 1.0:
        x += 0.05
        if mind(x) < GAP:
            hi = x
            break
        lo = x
    lam = dist0 if hi is None else lo
    if hi is not None:
        a_, b_ = lo, hi
        for _ in range(8):
            m = 0.5 * (a_ + b_)
            a_, b_ = (a_, m) if mind(m) < GAP else (m, b_)
        lam = a_
    if not apply:
        return lam * w
    shift_eased(scene, fire, frame, lam * w, half)
    h2 = hit_gap(scene, fire, fire_skin, storm, storm_skin, frame, name)
    log(f"  hit {name} at {frame}: gap was {h['gap'] * 100:.1f} cm, moved the fire dragon {lam:.2f} m eased over "
        f"{2 * half + 1} frames, gap now {h2['gap'] * 100:.1f} cm at {h2['fire_part']}")
    return lam


def separate_eased(scene, fire, fire_skin, storm, storm_skin, frames, log, half=4, rounds=3):
    """Where the two skins cross, push the fire dragon out (as clash.separate) but ease the push over
    the frames around, so a separation never makes a one-frame jump."""
    fixed = []
    for f in frames:
        for _ in range(rounds):
            scene.frame_set(f)
            n, Vf, Vs = C.crossing_pairs(fire_skin, storm_skin)
            if n == 0:
                break
            kd = cKDTree(Vs)
            d, i = kd.query(Vf)
            close = d < 0.15
            u = (Vf[close] - Vs[i[close]]).mean(0) if close.any() else (Vf.mean(0) - Vs.mean(0))
            u /= np.linalg.norm(u) + 1e-9
            lam = 0.0
            for _ in range(60):
                lam += 0.03
                if kd.query(Vf[close] + lam * u)[0].min() > GAP:
                    break
            lo = 151 if f < 317 else 366          # never move it where it stands on the peak
            hi = 316 if f < 317 else LAST
            shift_eased(scene, fire, f, lam * u, half, lo=lo, hi=hi)
            fixed.append((f, n, round(lam, 2)))
            log(f"  frame {f}: {n} crossing pairs, pushed the fire dragon {lam:.2f} m apart, eased over {2 * half + 1} frames")
    return fixed


def shot2_entry(scene, fire, log, first=49):
    """Shot 2 opens on the fire dragon already gliding in, but its first key eased out of rest, so the
    body crept for one frame and then jumped to full speed (the 'jolt' on the shot's second frame).
    Put the first frame on the line of the next two, so the shot opens at full speed."""
    pts = []
    for f in (first, first + 1, first + 2):
        scene.frame_set(f)
        pts.append(np.array(fire.matrix_world @ fire.pose.bones["Root"].head))
    want = 2 * pts[1] - pts[2]
    scene.frame_set(first)
    C.fire_root_shift(fire, first, want - pts[0])
    log(f"  shot 2's first frame moved {np.linalg.norm(want - pts[0]) * 100:.0f} cm onto the glide line")


def finish_hits(scene, fire, fire_skin, storm, storm_skin, log, limit=0.04):
    """Last word on the hits. Separation pushes can pull a blow off its target again (they work along the
    skins' normal, the hit fit along the line of the blow). Here each hit that misses by more than LIMIT is
    moved toward its target by the largest share of the full fit that leaves no crossing anywhere in the
    eased window, trying a few window widths, so contact never costs a pass-through."""
    out = {}
    for f, name in sorted(HITS.items()):
        h = hit_gap(scene, fire, fire_skin, storm, storm_skin, f, name)
        if h["gap"] <= limit:
            continue
        delta = np.array(solve_hit(scene, fire, fire_skin, storm, storm_skin, f, name, log, apply=False))
        best = (h["gap"], 0.0, None)

        def clean(half):
            for g in range(f - half, f + half + 1):
                scene.frame_set(g)
                if C.crossing_pairs(fire_skin, storm_skin)[0]:
                    return False
            return True
        for half in (3, 5, 7):
            lo_s, hi_s = 0.0, 1.0
            shift_eased(scene, fire, f, delta, half)
            if clean(half):
                lo_s = 1.0
            shift_eased(scene, fire, f, -delta, half)
            if lo_s < 1.0:
                for _ in range(6):
                    m = 0.5 * (lo_s + hi_s)
                    shift_eased(scene, fire, f, m * delta, half)
                    ok = clean(half)
                    shift_eased(scene, fire, f, -m * delta, half)
                    lo_s, hi_s = (m, hi_s) if ok else (lo_s, m)
            if lo_s > 0:
                shift_eased(scene, fire, f, lo_s * delta, half)
                g = hit_gap(scene, fire, fire_skin, storm, storm_skin, f, name)["gap"]
                shift_eased(scene, fire, f, -lo_s * delta, half)
                if g < best[0]:
                    best = (g, lo_s, half)
        if best[2] is not None:
            shift_eased(scene, fire, f, best[1] * delta, best[2])
        log(f"  finish {name} at {f}: gap {h['gap'] * 100:.1f} -> {best[0] * 100:.1f} cm "
            f"({best[1] * 100:.0f}% of the full move, window {0 if best[2] is None else 2 * best[2] + 1} frames, no crossings)")
        out[name] = (h["gap"], best[0])
    return out


# ----------------------------------------------------------------------------- checks

def checks(scene, fire, fire_skin, storm, storm_skin, rock, out, log):
    t0 = time.perf_counter()
    rep, lines = {}, []
    rv, rt = SD.world_arrays(rock)
    rock_bvh = BVHTree.FromPolygons(rv.tolist(), rt.tolist())
    rock_kd = cKDTree(rv)
    cross, rockf, rocks, lows, rock_gap = [], [], [], [], []
    for f in range(145, LAST + 1):
        scene.frame_set(f)
        n, Vf, Vs = C.crossing_pairs(fire_skin, storm_skin)
        cross.append((f, n))
        for V, lst, ob in ((Vf, rockf, fire_skin), (Vs, rocks, storm_skin)):
            d = float(rock_kd.query(V[::8])[0].min())
            if ob is fire_skin:
                rock_gap.append((f, d))
            if d < 1.5:
                _, T_ = SD.world_arrays(ob)
                lst.append((f, len(BVHTree.FromPolygons(V.tolist(), T_.tolist()).overlap(rock_bvh))))
            else:
                lst.append((f, 0))
        lows.append(float(Vs[:, 2].min()))
    bad = [f for f, n in cross if n]
    lines.append(f"Checked on ones: every frame from 145 to {LAST} ({LAST - 144} frames); beat 1 (1-144) for the feet.")
    lines.append(f"The two skins crossing each other: {sum(n for _, n in cross)} triangle pairs"
                 + (f" (frames {', '.join(map(str, bad))})" if bad else ""))
    rf = [f for f, n in rockf if n]
    lines.append(f"Fire dragon through the rock: {sum(n for _, n in rockf)} pairs"
                 + (f" (frames {rf[0]}-{rf[-1]}, {len(rf)} frames)" if rf else "")
                 + f"; storm dragon through the rock: {sum(n for _, n in rocks)} pairs.")
    fg = min([(f, d) for f, d in rock_gap if f >= 409], key=lambda x: x[1])
    lines.append(f"Falling fire dragon's closest pass to the rock faces (frames 409-480): {fg[1]:.1f} m at frame {fg[0]}.")
    lines.append(f"Storm dragon's lowest point: {min(lows) - SD.CLOUD:.1f} m above the cloud sea.")
    rep.update(crossings=cross, fire_rock=rockf, storm_rock=rocks, fall_rock_gap_m=round(fg[1], 2),
               storm_lowest_above_clouds_m=round(min(lows) - SD.CLOUD, 2))
    # hits
    rep["hits"] = {}
    lines.append("Hits (gap between the two skins at the hit frame):")
    for f, name in sorted(HITS.items()):
        h = hit_gap(scene, fire, fire_skin, storm, storm_skin, f, name)
        rep["hits"][f] = dict(hit=name, gap_m=round(h["gap"], 4), part_gap_m=round(h["part_gap"], 4), fire_part=h["fire_part"])
        lines.append(f"  frame {f} {name}: {h['gap'] * 100:.1f} cm, fire dragon's {h['fire_part']} nearest; "
                     f"striker to target {h['part_gap'] * 100:.1f} cm")
    # feet on the plateau
    masks = {k.replace("_IK", ""): m for k, m in SD.foot_masks(fire, fire_skin).items()}
    feet = {k: [] for k in masks}
    slide = {k: 0.0 for k in masks}
    slide_at = {k: 0 for k in masks}
    prev = None
    for f in standing_frames():
        scene.frame_set(f)
        V, _ = SD.world_arrays(fire_skin)
        cur = {}
        for k, m in masks.items():
            feet[k].append(float(V[m, 2].min() - (PT - 0.005)))
            lowpt = V[m][np.argsort(V[m, 2])[:20]].mean(0)
            cur[k] = lowpt
            planted = prev and prev[0] == f - 1 and lowpt[2] < PT + 0.03 and prev[1][k][2] < PT + 0.03
            if planted:
                mv = float(np.linalg.norm((lowpt - prev[1][k])[:2]))
                if mv > slide[k]:
                    slide[k], slide_at[k] = mv, f
        prev = (f, cur)
    rep["feet_gap_m"] = {k: {"min": round(min(v), 4), "max": round(max(v), 4)} for k, v in feet.items()}
    rep["feet_slide_per_frame_m"] = {k: round(v, 4) for k, v in slide.items()}
    lines.append(f"Feet on the plateau while it stands ({', '.join(f'{a}-{b}' for a, b in STANDING)}), lowest skin point "
                 "above the rock top, and the most a planted sole (within 3 cm of the rock) moves sideways in one frame:")
    for k, v in rep["feet_gap_m"].items():
        lines.append(f"  {k}: {v['min'] * 100:.1f} to {v['max'] * 100:.1f} cm, sideways at most "
                     f"{slide[k] * 1000:.1f} mm a frame (frame {slide_at[k]})")
    scene.frame_set(LAST)
    Vf, _ = SD.world_arrays(fire_skin)
    below = float((Vf[:, 2] < SD.CLOUD).mean())
    lines.append(f"At the last frame {below * 100:.0f}% of the fire dragon is below the cloud sea.")
    rep["fire_below_clouds_at_end"] = round(below, 3)
    fire_rest = skin_check.rest_crossings(fire_skin)
    storm_rest = skin_check.rest_crossings(storm_skin)
    sc = {}
    for f in (53, 161, 177, 203, 219, 237, 251, 267, 283, 293, 301, 378, 391, 398, 411, 433):
        scene.frame_set(f)
        sc[f] = {"fire": skin_check.posed_crossings(fire_skin, fire_rest),
                 "storm": skin_check.posed_crossings(storm_skin, storm_rest)}
    rep["self_crossings"] = sc
    lines.append("Each skin crossing itself (away from joints; at joints in brackets):")
    lines.append("  " + ", ".join(f"{f}: fire {v['fire'][0]} ({v['fire'][1]}), storm {v['storm'][0]} ({v['storm'][1]})"
                                  for f, v in sc.items()))
    rep["seconds"] = round(time.perf_counter() - t0, 1)
    open(os.path.join(out, "polish_checks.txt"), "w").write("\n".join(lines) + "\n")
    json.dump(rep, open(os.path.join(out, "polish_checks.json"), "w"), indent=1, default=str)
    log("\n".join(lines))
    return rep


def jolt_table(scene, out, log, name="polish_jolts"):
    res = CP.jolts(scene, list(range(FIRST, LAST + 1)), ["Fire_Rig", "Storm_Rig"], spans=SHOTS)
    json.dump(res, open(os.path.join(out, name + ".json"), "w"), indent=1)
    return res


# ----------------------------------------------------------------------------- render

def render(scene, out, frames, res=None):
    fdir = os.path.join(out, "frames")
    os.makedirs(fdir, exist_ok=True)
    if res:
        scene.render.resolution_x, scene.render.resolution_y = res
    t0 = time.perf_counter()
    for f in frames:
        scene.frame_set(f)
        scene.camera = C.cam_at(scene, f)
        scene.render.filepath = os.path.join(fdir, f"f{f:04d}.png")
        bpy.ops.render.render(write_still=True)
    print(f"rendered {len(frames)} frames in {time.perf_counter() - t0:.0f} s", flush=True)
    return fdir


def encode(fdir, path):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-start_number", str(FIRST),
                    "-i", os.path.join(fdir, "f%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", path],
                   check=True)


CAPTIONS = {53: "down-stroke", 61: "touchdown", 151: "leap", 160: "climbing", 176: "first impact",
            203: "1 claw rake", 219: "2 bite", 237: "3 tail flick", 251: "4 tail slam", 267: "5 bite",
            283: "6 claw rake", 293: "clash", 301: "thrown back", 321: "lands", 376: "the leap",
            384: "charging", 391: "the strike", 394: "struck", 398: "arched", 402: "the silence",
            421: "tipping over", 447: "storm crosses", 466: "settling", 480: "end: wide"}


def main():
    global OUT
    out = os.path.abspath(arg("--out", "out/polish"))
    os.makedirs(out, exist_ok=True)
    OUT = C.OUT = out
    t0 = time.perf_counter()
    logf = open(os.path.join(out, "polish_log.txt"), "w")

    def log(s):
        print(s, flush=True)
        logf.write(s + "\n")
        logf.flush()
    if arg("--recam", None):
        bpy.ops.wm.open_mainfile(filepath=arg("--recam", None))
        scene = bpy.context.scene
        ob = bpy.data.objects
        for m in [m for m in scene.timeline_markers if m.name in ("cut337", "cut385", "cut409")]:
            scene.timeline_markers.remove(m)
        for n in ("Cam_Shot8_roar", "Cam_Shot9_strike", "Cam_Shot10_fall"):
            if n in ob:
                bpy.data.objects.remove(ob[n], do_unlink=True)
        recam_shot5(scene, ob["Fire_Rig"], ob["Storm_Rig"], log)
        make_cameras3(scene, ob["Fire_Rig"], ob["Storm_Rig"])
        scene.frame_set(1)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "dragon_fight_polished.blend"), compress=True)
        return
    if arg("--render-only", None):
        bpy.ops.wm.open_mainfile(filepath=arg("--render-only", None))
        scene = bpy.context.scene
        fr = list(range(FIRST, LAST + 1))
        fdir = render(scene, out, fr, (320, 180) if "--small" in sys.argv else None)
        encode(fdir, os.path.join(out, "fight_full_polished.mp4"))
        SD.contact(fdir, os.path.join(out, "polish_contact.png"), sorted(CAPTIONS), CAPTIONS)
        return
    if arg("--finish-hits", None):
        bpy.ops.wm.open_mainfile(filepath=arg("--finish-hits", None))
        scene = bpy.context.scene
        ob = bpy.data.objects
        fire, fire_skin, storm, storm_skin = ob["Fire_Rig"], ob["Fire_Dragon"], ob["Storm_Rig"], ob["Storm_Dragon"]
        shot2_entry(scene, fire, log)
        if "--skip-hits" not in sys.argv:
            finish_hits(scene, fire, fire_skin, storm, storm_skin, log)
        CP.quat_fix(fire, 49, LAST)
        scene.frame_set(1)
        blend = os.path.join(out, "dragon_fight_polished.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
        log(f"saved at {time.perf_counter() - t0:.0f} s")
        checks(scene, fire, fire_skin, storm, storm_skin, ob["Peak"], out, log)
        jolt_table(scene, out, log)
        return
    if arg("--check-only", None):
        bpy.ops.wm.open_mainfile(filepath=arg("--check-only", None))
        scene = bpy.context.scene
        ob = bpy.data.objects
        checks(scene, ob["Fire_Rig"], ob["Fire_Dragon"], ob["Storm_Rig"], ob["Storm_Dragon"], ob["Peak"], out, log)
        jolt_table(scene, out, log)
        return
    # 1. beat 3 again, from beat 2's file, with the polished plan
    F.fire_plan, F.storm_plan = fire_plan3, storm_plan3
    scene, fire, fire_skin, storm, storm_skin, rock, clouds, plan, st = F.build(arg("--beats12", None))
    log(f"beat 3 rebuilt at {time.perf_counter() - t0:.0f} s")
    # 2. wings
    repose_wings(scene, fire, wing_jobs(), log)
    # 3. on ones
    CP.bake_to_ones(fire, 49, LAST)
    CP.bake_to_ones(storm, 97, LAST)
    log(f"on ones at {time.perf_counter() - t0:.0f} s")
    # 4. smooth
    smooth_all(scene, fire, storm, log)
    log(f"smoothed at {time.perf_counter() - t0:.0f} s")
    if "--stop-smoothed" in sys.argv:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "smoothed.blend"), compress=True)
        return
    # 5. contact: the clash (its wings changed), and any hit that no longer touches
    solve_hit(scene, fire, fire_skin, storm, storm_skin, 293, "clash", log, half=6)
    fixed = []
    frames = list(range(151, 409))
    for rnd in range(3):
        for f, name in sorted(HITS.items()):
            h = hit_gap(scene, fire, fire_skin, storm, storm_skin, f, name)
            n, _, _ = C.crossing_pairs(fire_skin, storm_skin)
            if h["gap"] > 0.04 or n:
                solve_hit(scene, fire, fire_skin, storm, storm_skin, f, name, log, half=5 if rnd == 0 else 3)
        if "--no-separate" in sys.argv:
            break
        new = separate_eased(scene, fire, fire_skin, storm, storm_skin, frames, log)
        fixed += new
        log(f"round {rnd + 1} at {time.perf_counter() - t0:.0f} s: {len(new)} pushes")
        if not new:
            break
        # next round: only the frames around the pushes and the hits
        near = set()
        for f, _, _ in new:
            near.update(range(f - 6, f + 7))
        for f in HITS:
            near.update(range(f - 4, f + 5))
        frames = sorted(x for x in near if 151 <= x <= 408)
    finish_hits(scene, fire, fire_skin, storm, storm_skin, log)
    shot2_entry(scene, fire, log)
    CP.quat_fix(fire, 49, LAST)
    # 6. cameras
    recam_shot5(scene, fire, storm, log)
    make_cameras3(scene, fire, storm)
    scene.frame_set(1)
    blend = os.path.join(out, "dragon_fight_polished.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
    log(f"saved at {time.perf_counter() - t0:.0f} s")
    if "--no-checks" not in sys.argv:
        checks(scene, fire, fire_skin, storm, storm_skin, rock, out, log)
        jolt_table(scene, out, log)
        from openblendeye import motion
        feet = [f"{fire.name}:{a}_{b}{s}" for a in ("Front", "Hind") for b in ("Foot", "Toes") for s in (".L", ".R")]
        motion.run(scene, list(range(49, LAST + 1)), os.path.join(out, "motion_polish"), floor=PT, plant_height=0.2,
                   feet=feet, source="dragon_fight_polished.blend (feet = fire dragon)")
        log(f"checks at {time.perf_counter() - t0:.0f} s")
    if "--render" in sys.argv:
        fr = list(range(FIRST, LAST + 1))
        if arg("--frames", None):
            fr = [int(x) for x in arg("--frames", None).split(",")]
        res = (320, 180) if "--small" in sys.argv else None
        fdir = render(scene, out, fr, res)
        if len(fr) == LAST:
            encode(fdir, os.path.join(out, "fight_full_polished.mp4"))
            SD.contact(fdir, os.path.join(out, "polish_contact.png"), sorted(CAPTIONS), CAPTIONS)
    log(f"total {time.perf_counter() - t0:.0f} s")


if __name__ == "__main__":
    main()
