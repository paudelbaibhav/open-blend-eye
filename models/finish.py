"""Beat 3 of the dragon fight, the finish (step 24): blocking with key poses, gray only.

    python models/finish.py --blend dragon_fight.blend --out OUT_DIR [--render]

Opens the fight as beat 2 left it (models/clash.py's dragon_fight.blend: beats 1 and 2 on one
timeline, frames 1 to 336) and carries on from its last frame: frames 337 to 480 at 24 fps (14 to
20 s), three shots as the storyboard has them, in slow motion and on ones (every frame its own pose):
  shot 8,  frames 337-384  the roar: low angle on the storm dragon; it rears its head up and back and
                           roars. Off screen the fire dragon, still breathing hard on the peak, looks
                           up, crouches and leaps at it one last time
  shot 9,  frames 385-408  the strike: side on across the gap. The fire dragon flies in, jaw open to
                           breathe fire; at frame 392 the bolt (not drawn yet) hits it from straight
                           above: it arches, wings flung up, then hangs there for the beat of silence
  shot 10, frames 409-480  the fall: it goes limp, its wings trail, and it tips nose down and falls,
                           still drifting forward, clear of the peak's faces, into the cloud sea. The
                           storm dragon watches it go, then glides over the gap and hovers above the
                           peak. The camera pulls slowly back to wide
No effects (bolt, flash, smoke, rain, the clouds' spiral): only the dragons, the peak, the clouds and
the cameras.

The checks: the two skins crossing each other on every frame, each skin against the rock (the
falling dragon most of all), the storm dragon above the clouds, the fire dragon's feet on the plateau
while it stands and how they leave it (motion eye: slides and pops), the skins crossing themselves at
the key poses, and whether the fall really ends in the clouds.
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
from scipy.spatial import cKDTree  # noqa: E402

import clash as C  # noqa: E402
import pose_dragon as PD  # noqa: E402
import stare_down as SD  # noqa: E402
from openblendeye import skin_check  # noqa: E402

FPS = 24
PT = SD.PT
A, B = 337, 480                     # beat 3's frames
LAST2 = 336                         # beat 2's last frame
SHOTS3 = [(337, 384), (385, 408), (409, 480)]
STRIKE = 392
STORM_AT = Vector(SD.STORM_AT)


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


# ----------------------------------------------------------------------------- the fire dragon

NECK_UP = [("Neck1", (1, 0, 0), -14), ("Neck2", (1, 0, 0), -10), ("Neck3", (1, 0, 0), -4), ("Head", (1, 0, 0), 10)]
NECK_ARCH = [("Neck1", (1, 0, 0), -22), ("Neck2", (1, 0, 0), -16), ("Neck3", (1, 0, 0), -8), ("Head", (1, 0, 0), 14)]
NECK_LIMP = [("Neck1", (1, 0, 0), 16), ("Neck2", (1, 0, 0), 12), ("Neck3", (1, 0, 0), 8), ("Head", (1, 0, 0), 10)]
TAIL_ARCH = [(f"Tail{i}", (1, 0, 0), -5) for i in range(1, 8)]
TAIL_LIMP = [(f"Tail{i}", (1, 0, 0), 4) for i in range(1, 8)]
WINGS_FLUNG = dict(raise_=0.95, sweep=-0.30, fan=1.0)
WINGS_TRAIL = dict(raise_=0.85, sweep=-0.25, fan=0.65)     # limp wings, blown up by the fall


def fire_ground(arm, skin, masks):
    """On the peak (rig at the origin): breathing hard, looking up at the roar, crouch, spring."""
    K = []

    def at(frame, cog=0.0, tilt=0.0, wing=None, neck=None, jaw=0.0, breathe=0.0):
        PD.rest(arm)
        if tilt:
            PD.turn(arm, "COG", (1, 0, 0), tilt)
        if cog:
            PD.move_by(arm, "COG", (0, 0, cog))
        if breathe:
            PD.turn(arm, "Chest", (1, 0, 0), -breathe)
        if wing:
            SD.wings(arm, **wing)
        PD.turn(arm, "Tail1", (1, 0, 0), 6.0 - tilt + 25.0 * abs(cog))
        if neck:
            for name, axis, deg in neck:
                PD.turn(arm, name, axis, deg)
        if jaw:
            PD.jaw_open(arm, jaw)
        SD.plant(arm, skin, masks)
        K.append((frame, SD.record(arm)))

    # beat 2 keyed frame 337 (low breath); carry the breathing on, slower (slow motion from here)
    at(343, cog=-0.14, tilt=-2, wing=dict(raise_=0.25, sweep=0.0, fan=0.85), jaw=16, breathe=3)
    at(349, cog=-0.18, tilt=-3, wing=dict(raise_=0.20, sweep=0.0, fan=0.85), neck=NECK_UP, jaw=8, breathe=1)
    at(355, cog=-0.12, tilt=2, wing=dict(raise_=0.45, sweep=0.0, fan=0.9), neck=NECK_UP, jaw=4, breathe=2)  # looks up
    at(361, cog=-0.32, tilt=-8, wing=dict(raise_=0.95, sweep=-0.15, fan=0.9), neck=C.NECK_FWD)             # crouch
    at(365, cog=-0.05, tilt=8, wing=dict(raise_=0.40, sweep=0.0, fan=1.0), neck=C.NECK_FWD)                # spring
    return K


def fire_plan():
    """The fire dragon in the air: (frame, kwargs for clash.fire_fly, role). Centre of gravity in world
    metres; the plateau is at z = 30 and spans y = -2 to +4.6 at its top."""
    P = []

    def k(f, cog, role="", **kw):
        P.append((f, dict(cog=cog, **kw), role))
    # the last charge (shot 8, off screen, and into shot 9): slow wing beats, 7 frames a stroke
    k(371, (0.0, -1.6, 32.6), pitch=12, wing=C.wing_beat(0), legs="trail", neck=C.NECK_FWD)
    k(378, (0.08, -3.6, 33.4), pitch=8, wing=C.wing_beat(1, 1.1), neck=C.NECK_FWD)
    k(385, (0.16, -5.7, 34.3), pitch=5, wing=C.wing_beat(0), neck=C.NECK_FWD, jaw=12)
    k(STRIKE - 1, (0.28, -7.6, 35.0), pitch=0, wing=dict(raise_=-0.2, sweep=0.1, fan=1.0), neck=C.NECK_FWD, jaw=30,
      role="strike")
    # struck: the whole body arches, wings flung up, legs out stiff, jaw wide; it hangs (the silence)
    k(STRIKE + 2, (0.3, -7.75, 35.0), pitch=22, wing=WINGS_FLUNG, legs="reach", neck=NECK_ARCH, tail=TAIL_ARCH, jaw=34)
    k(399, (0.3, -8.1, 34.95), pitch=28, wing=WINGS_FLUNG, legs="reach", neck=NECK_ARCH, tail=TAIL_ARCH, jaw=34)
    k(405, (0.32, -8.6, 34.6), pitch=14, wing=dict(raise_=0.9, sweep=-0.28, fan=0.85), legs="reach", neck=NECK_UP, jaw=20)
    # the fall: limp, tipping nose down and rolling, still carried forward (away from the peak)
    k(411, (0.35, -9.1, 33.9), pitch=0, roll=8, wing=WINGS_TRAIL, legs="trail", neck=NECK_LIMP, tail=TAIL_LIMP, jaw=12)
    k(421, (0.4, -10.2, 32.0), pitch=-20, roll=18, wing=WINGS_TRAIL, legs="trail", neck=NECK_LIMP, tail=TAIL_LIMP, jaw=10)
    k(433, (0.5, -12.0, 28.9), pitch=-40, roll=30, wing=WINGS_TRAIL, legs="trail", neck=NECK_LIMP, tail=TAIL_LIMP, jaw=10)
    k(447, (0.6, -14.2, 24.4), pitch=-58, roll=42, wing=WINGS_TRAIL, legs="trail", neck=NECK_LIMP, tail=TAIL_LIMP, jaw=10)
    k(463, (0.7, -16.6, 18.6), pitch=-70, roll=55, wing=WINGS_TRAIL, legs="trail", neck=NECK_LIMP, tail=TAIL_LIMP, jaw=10)
    k(480, (0.8, -18.8, 11.6), pitch=-78, roll=65, wing=WINGS_TRAIL, legs="trail", neck=NECK_LIMP, tail=TAIL_LIMP, jaw=10)
    return P


# ----------------------------------------------------------------------------- the storm dragon

def storm_plan():
    """The storm dragon from where beat 2 left it (neck top at about (-1.5, -22, 31.6), heading +x+y):
    the neck rears up for the roar and holds through the strike, then the head flies over the gap and
    the body follows on the same path to hover above the peak. World metres."""
    head = [
        (LAST2, None),
        (346, (-1.1, -21.4, 32.4)),
        (356, (-0.6, -20.6, 33.6)),       # rears up and forward at about 55 degrees
        (366, (-0.25, -20.0, 34.6)),
        (376, (0.0, -19.6, 35.4)),
        (386, (0.12, -19.35, 35.8)),      # the roar, held through the strike
        (408, (0.25, -19.05, 36.15)),
        (418, (0.4, -18.4, 36.6)),        # starts across the gap, high above the fall
        (432, (0.7, -15.8, 37.5)),
        (446, (0.95, -12.2, 38.2)),
        (460, (1.05, -8.2, 38.6)),
        (472, (1.0, -4.8, 38.6)),
        (480, (0.9, -2.6, 38.5)),          # over the peak's front edge, settling to hover
    ]
    zero = (0, 0, 0)
    # Head turned about its own x axis: negative lifts the snout (head thrown back)
    turn = [(LAST2, 0.0), (346, -10.0), (366, -40.0), (378, -55.0), (404, -50.0), (414, -12.0), (426, 18.0),
            (440, 22.0), (456, 10.0), (480, 4.0)]
    jaw = [(LAST2, 14.0), (344, 8.0), (360, 26.0), (372, 40.0), (396, 40.0), (406, 22.0), (416, 8.0), (480, 6.0)]
    wave = [(LAST2, 0.0), (372, 0.15), (408, 0.15), (430, 0.35), (480, 0.45)]
    return dict(head=head, shift=[(LAST2, zero), (B, zero)], lunge=[(LAST2, zero), (B, zero)],
                flick=[(LAST2, zero), (B, zero)], turn=turn, jaw=jaw, wave=wave,
                claw=[(LAST2, 0.0), (B, 0.0)], hits={})


# ----------------------------------------------------------------------------- build

def detach(ob):
    ad = ob.animation_data
    act = ad.action if ad else None
    slot = getattr(ad, "action_slot", None) if ad else None
    if ad:
        ad.action = None
    return act, slot


def attach(ob, act, slot):
    ob.animation_data.action = act
    if slot is not None and hasattr(ob.animation_data, "action_slot"):
        try:
            ob.animation_data.action_slot = slot
        except Exception:
            pass


def bake(arm, keys, interp="BEZIER"):
    """Key the poses (only the new keys, from frame A on, get the interpolation)."""
    prev = {}
    scene = bpy.context.scene
    scene.frame_set(LAST2)
    for name, (loc, q) in SD.record(arm).items():
        prev[name] = np.array(q)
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
    for fc in SD.fcurves(arm.animation_data.action):
        for kp in fc.keyframe_points:
            if kp.co[0] >= A:
                kp.interpolation = interp


def build(blend):
    bpy.ops.wm.open_mainfile(filepath=blend)
    scene = bpy.context.scene
    scene.frame_end = B
    fire, storm = bpy.data.objects["Fire_Rig"], bpy.data.objects["Storm_Rig"]
    fire_skin, storm_skin = bpy.data.objects["Fire_Dragon"], bpy.data.objects["Storm_Dragon"]
    rock, clouds = bpy.data.objects["Peak"], bpy.data.objects["Clouds"]
    scene.frame_set(LAST2)
    storm_end = SD.record(storm)
    fire_loc = tuple(fire.location)
    storm_loc, storm_rot = tuple(storm.location), tuple(storm.rotation_euler)
    fact, fslot = detach(fire)
    sact, sslot = detach(storm)
    # pose both rigs at the origin (the pose tools speak in world terms)
    fire.location = (0, 0, 0)
    storm.location, storm.rotation_euler = (0, 0, 0), (0, 0, 0)
    bpy.context.view_layer.update()
    masks = SD.foot_masks(fire, fire_skin)
    FK = fire_ground(fire, fire_skin, masks)
    plan = fire_plan()
    for f, kw, role in plan:
        C.fire_fly(fire, **kw)
        FK.append((f, SD.record(fire)))
    FK.sort(key=lambda x: x[0])
    # the storm dragon: its beat-2 end pose, then the trail from there (clash.Storm, run from frame 336)
    for name, (loc, q) in storm_end.items():
        storm.pose.bones[name].location = loc
        storm.pose.bones[name].rotation_quaternion = q
    bpy.context.view_layer.update()
    C.A, C.B = LAST2, B
    st = C.Storm(storm, storm_plan())
    SK = []
    for f in range(A, B + 1):
        st.pose(f)
        SK.append((f, SD.record(storm)))
    PD.rest(storm)
    PD.rest(fire)
    fire.location = fire_loc
    storm.location, storm.rotation_euler = storm_loc, storm_rot
    attach(fire, fact, fslot)
    attach(storm, sact, sslot)
    bake(fire, FK)
    bake(storm, SK, interp="LINEAR")
    # the old markers stop at 297; beat 3's cameras come next
    scene.frame_set(A)
    return scene, fire, fire_skin, storm, storm_skin, rock, clouds, plan, st


# ----------------------------------------------------------------------------- cameras

def make_cameras(scene, fire, storm):
    cams = []

    def cam(name, lens, keys, shake=None, interp="BEZIER"):
        c = SD.camera(scene, name, lens)
        for f, loc, tgt in keys:
            SD.key_cam(c, f, loc, tgt)
        ad = c.animation_data
        for fc in SD.fcurves(ad.action):
            for kp in fc.keyframe_points:
                kp.interpolation = interp
        if shake:
            for f, amp in shake:
                scene.frame_set(f)
                for df, a in ((0, amp), (2, -0.6 * amp), (4, 0.3 * amp), (6, 0.0)):
                    c.rotation_euler = tuple(np.array(c.rotation_euler) + np.radians([a, 0.6 * a, 0]))
                    c.keyframe_insert("rotation_euler", frame=f + df)
        cams.append(c)
        return c

    def sw(f, bone="S00"):
        scene.frame_set(f)
        return np.array(storm.matrix_world @ storm.pose.bones[bone].head)

    def fw(f, bone="Chest"):
        scene.frame_set(f)
        return np.array(fire.matrix_world @ fire.pose.bones[bone].head)

    # shot 8: low angle on the storm dragon from the peak's side of the gap, looking up at the side of its
    # body and the neck rearing against the sky; a slow push in
    h0, h1 = sw(337), sw(384)
    c8 = cam("Cam_Shot8_roar", 24, [(337, (-3.0, -11.0, PT - 3.4), (h0[0] - 2.5, h0[1] - 1.0, h0[2] + 1.0)),
                                    (384, (-2.2, -12.2, PT - 3.0), (h1[0] - 1.6, h1[1] - 0.8, h1[2] - 0.6))],
             interp="LINEAR")
    # shot 9: side on across the gap, both in frame; a little shake on the strike
    m = 0.7 * fw(STRIKE) + 0.3 * sw(STRIKE, "S04")
    c9 = cam("Cam_Shot9_strike", 24, [(385, (m[0] + 16.0, m[1] + 0.5, m[2] + 1.0), m),
                                      (408, (m[0] + 14.5, m[1] + 0.5, m[2] + 0.8), m + np.array([0, 0.2, -0.2]))],
             shake=[(STRIKE + 1, 1.6)], interp="LINEAR")
    # shot 10: starts on the falling dragon, then pulls slowly back to the wide shot of the peak
    c10 = cam("Cam_Shot10_fall", 30, [(409, (15.0, -15.0, 34.0), fw(411)),
                                      (440, (24.0, -17.0, 35.0), (0.4, -10.5, 29.0)),
                                      (480, (34.0, -18.0, 37.5), (0.0, -8.0, 28.5))])
    marks = [(337, c8), (385, c9), (409, c10)]
    for f, c in marks:
        mk = scene.timeline_markers.new(f"cut{f}", frame=f)
        mk.camera = c
    return cams, marks


# ----------------------------------------------------------------------------- checks

def checks(scene, fire, fire_skin, storm, storm_skin, rock, frames, out, log):
    t0 = time.perf_counter()
    rep, lines = {}, []
    rv, rt = SD.world_arrays(rock)
    rock_bvh = BVHTree.FromPolygons(rv.tolist(), rt.tolist())
    rock_kd = cKDTree(rv)
    cross, rockf, rocks, gaps, lows, rock_gap = [], [], [], [], [], []
    for f in frames:
        scene.frame_set(f)
        n, Vf, Vs = C.crossing_pairs(fire_skin, storm_skin)
        cross.append((f, n))
        gaps.append((f, float(cKDTree(Vs[::4]).query(Vf[::4])[0].min())))
        for V, lst, ob in ((Vf, rockf, fire_skin), (Vs, rocks, storm_skin)):
            d = float(rock_kd.query(V[::8])[0].min())
            if ob is fire_skin:
                rock_gap.append((f, d))
            if d < 1.5:
                _, T_ = SD.world_arrays(ob)
                bv = BVHTree.FromPolygons(V.tolist(), T_.tolist())
                lst.append((f, len(bv.overlap(rock_bvh))))
            else:
                lst.append((f, 0))
        lows.append(float(Vs[:, 2].min()))
    rep.update(fire_vs_storm_crossings=cross, fire_rock_crossings=rockf, storm_rock_crossings=rocks,
               nearest_between_m=gaps)
    bad = [f for f, n in cross if n]
    lines.append(f"Beat 3 on ones: {len(frames)} frames ({frames[0]} to {frames[-1]}).")
    lines.append(f"The two skins crossing each other: {sum(n for _, n in cross)} triangle pairs"
                 + (f" (frames {', '.join(map(str, bad))})" if bad else ""))
    g = min(gaps, key=lambda x: x[1])
    lines.append(f"Closest the two dragons come: {g[1]:.2f} m at frame {g[0]}.")
    lines.append(f"Fire dragon through the rock: {sum(n for _, n in rockf)} pairs; storm dragon through the rock: "
                 f"{sum(n for _, n in rocks)} pairs.")
    fall = [(f, d) for f, d in rock_gap if f >= 409]
    fg = min(fall, key=lambda x: x[1])
    lines.append(f"Falling fire dragon's closest pass to the rock faces (frames 409-480): {fg[1]:.1f} m at frame {fg[0]}.")
    rep["fall_rock_gap_m"] = round(fg[1], 2)
    lines.append(f"Storm dragon's lowest point: {min(lows) - SD.CLOUD:.1f} m above the cloud sea.")
    rep["storm_lowest_above_clouds_m"] = round(min(lows) - SD.CLOUD, 2)
    scene.frame_set(B)
    Vf, _ = SD.world_arrays(fire_skin)
    below = float((Vf[:, 2] < SD.CLOUD).mean())
    lines.append(f"At the last frame {below * 100:.0f}% of the fire dragon is below the cloud sea's mean height "
                 f"(its highest point {Vf[:, 2].max() - SD.CLOUD:+.1f} m from it).")
    rep["fire_below_clouds_at_end"] = round(below, 3)
    # feet on the plateau while it stands (337 to the spring at 365)
    masks = {k.replace("_IK", ""): m for k, m in SD.foot_masks(fire, fire_skin).items()}
    feet = {k: [] for k in masks}
    for f in range(A, 366):
        scene.frame_set(f)
        V, _ = SD.world_arrays(fire_skin)
        for k, m in masks.items():
            feet[k].append(float(V[m, 2].min() - (PT - 0.005)))
    rep["feet_gap_m"] = {k: {"min": round(min(v), 4), "max": round(max(v), 4)} for k, v in feet.items()}
    lines.append("Feet on the plateau, frames 337-365 (lowest skin point of each foot above the rock top):")
    for k, v in rep["feet_gap_m"].items():
        lines.append(f"  {k}: {v['min'] * 100:.1f} to {v['max'] * 100:.1f} cm")
    fire_rest = skin_check.rest_crossings(fire_skin)
    storm_rest = skin_check.rest_crossings(storm_skin)
    sc = {}
    for f in (349, 361, 373, 384, STRIKE - 1, STRIKE + 2, 399, 411, 433, 463, 480):
        scene.frame_set(f)
        sc[f] = {"fire": skin_check.posed_crossings(fire_skin, fire_rest),
                 "storm": skin_check.posed_crossings(storm_skin, storm_rest)}
    rep["self_crossings"] = sc
    lines.append("Each skin crossing itself at the key poses (away from joints; at joints in brackets):")
    lines.append("  " + ", ".join(f"{f}: fire {v['fire'][0]} ({v['fire'][1]}), storm {v['storm'][0]} ({v['storm'][1]})"
                                  for f, v in sc.items()))
    rep["seconds"] = round(time.perf_counter() - t0, 1)
    open(os.path.join(out, "finish_checks.txt"), "w").write("\n".join(lines) + "\n")
    json.dump(rep, open(os.path.join(out, "finish_checks.json"), "w"), indent=1)
    log("\n".join(lines))
    return rep


# ----------------------------------------------------------------------------- preview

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
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-start_number", str(A),
                    "-i", os.path.join(fdir, "f%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", path],
                   check=True)


CAPTIONS = {337: "shot 8: the roar", 349: "rearing up", 361: "head thrown back", 372: "roar", 384: "roar held",
            385: "shot 9: the charge", 389: "jaw open", 391: "the strike", 394: "struck: arched",
            399: "the silence", 405: "slackening", 409: "shot 10: the fall", 421: "tipping over",
            433: "falling", 447: "storm crosses", 463: "into the clouds", 480: "end: wide"}


def main():
    out = os.path.abspath(arg("--out", "out/finish"))
    os.makedirs(out, exist_ok=True)
    t0 = time.perf_counter()
    logf = open(os.path.join(out, "finish_log.txt"), "w")

    def log(s):
        print(s, flush=True)
        logf.write(s + "\n")
        logf.flush()
    scene, fire, fire_skin, storm, storm_skin, rock, clouds, plan, st = build(arg("--blend", None))
    log(f"built in {time.perf_counter() - t0:.0f} s")
    make_cameras(scene, fire, storm)
    scene.frame_set(A)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "dragon_fight.blend"), compress=True)
    log(f"saved at {time.perf_counter() - t0:.0f} s")
    frames = list(range(A, B + 1))
    if "--no-checks" not in sys.argv:
        checks(scene, fire, fire_skin, storm, storm_skin, rock, frames, out, log)
        from openblendeye import motion
        feet = [f"{fire.name}:{a}_{b}{s}" for a in ("Front", "Hind") for b in ("Foot", "Toes") for s in (".L", ".R")]
        motion.run(scene, list(range(LAST2 - 16, B + 1)), os.path.join(out, "motion_finish"), floor=PT, plant_height=0.2,
                   feet=feet, source="dragon_fight.blend beat 3 (feet = fire dragon)")
        log(f"checks at {time.perf_counter() - t0:.0f} s")
    if "--render" in sys.argv:
        fr = frames
        if arg("--frames", None):
            fr = [int(x) for x in arg("--frames", None).split(",")]
        res = (320, 180) if "--small" in sys.argv else None
        fdir = render(scene, out, fr, res)
        if fr == frames:
            encode(fdir, os.path.join(out, "finish_preview.mp4"))
            SD.contact(fdir, os.path.join(out, "finish_contact.png"), sorted(CAPTIONS), CAPTIONS)
    log(f"total {time.perf_counter() - t0:.0f} s")


if __name__ == "__main__":
    main()
