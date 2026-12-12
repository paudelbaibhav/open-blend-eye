"""Beat 2 of the dragon fight, the clash (step 23): blocking with key poses, gray only.

    python models/clash.py --fire fire_rig.blend --storm storm_rig.blend --out OUT_DIR [--render]

Builds the stare-down (beat 1, models/stare_down.py) and carries on from its last frame, so the two
beats are one timeline: frames 145 to 336 at 24 fps (6 to 14 s), four shots as the storyboard has
them:
  shot 4, frames 145-168   launch: the fire dragon crouches and leaps off the peak, the storm dragon
                           surges across the gap; the camera whip-pans from one to the other
  shot 5, frames 169-192   first impact: both pull up face to face in the middle of the gap, the fire
                           dragon breathing, the storm dragon's jaw thrown open; both rock back
  shot 6, frames 193-288   the flurry: six hits, each a wind-up cut and a strike cut of 8 frames
                           (claw rake, bite, tail swipe from below, tail swipe back, bite, claw rake)
  shot 7, frames 289-336   break apart: one last clash knocks them back across the gap; the fire
                           dragon lands back on the peak and crouches, breathing hard; the storm
                           dragon is thrown back to its side and heaves
The fight is on twos: each pose is held for two frames, so the preview renders frames 145, 147, ...
and shows each twice. No effects (fire breath, lightning, flashes, smears, shockwave): only the
dragons, the peak, the clouds and the cameras.

How the long dragon moves: its head flies a path and the body follows the same path behind it, the
way a snake or a kite's tail does (a trail), plus a whole-body shift for knock-backs, a neck lunge
for bites, a tail flick for the tail swipe and a slow wave. How a hit is made to touch: at each hit
frame both skins are read, and the fire dragon is moved along the line between the two parts until
the nearest skin points are 2 cm apart, so a claw meets the body instead of passing through it or
missing it. That move is given to the keys from 6 frames before the hit to 3 after, and the keys
between two hits blend the two moves, so the dragon travels from blow to blow. Then every frame shown is checked for the two skins crossing, and any frame where they
do gets the fire dragon pushed apart and keyed again.

The checks: the two skins crossing each other on every frame shown, each skin against the rock, the
fire dragon's feet on the plateau when it stands (take-off and landing), foot sliding and pops (the
motion eye), the skin crossing itself at the key poses, the storm dragon above the clouds, and how
far each hit had to move the fire dragon (the blocking's honesty: a big move means the plan missed).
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
from mathutils import Matrix, Quaternion, Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

import pose_dragon as PD  # noqa: E402
import stare_down as SD  # noqa: E402
from openblendeye import skin_check  # noqa: E402

FPS = 24
PT = SD.PT
A, B = 145, 336                     # beat 2's frames
SHOTS2 = [(145, 168), (169, 192), (193, 288), (289, 336)]
GAP = 0.02                          # the gap a hit closes to (m)
STORM_AT = Vector(SD.STORM_AT)
RZ = Matrix.Rotation(math.radians(SD.STORM_TURN), 3, "Z")
OUT = "."


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


# ----------------------------------------------------------------------------- small tools

def ease(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def keyed(keys, t):
    """A value (number or vector) held at keys [(frame, value)], eased in and out between them."""
    if t <= keys[0][0]:
        return np.array(keys[0][1], float)
    for (f0, v0), (f1, v1) in zip(keys, keys[1:]):
        if t <= f1:
            u = ease((t - f0) / (f1 - f0))
            return np.array(v0, float) * (1 - u) + np.array(v1, float) * u
    return np.array(keys[-1][1], float)


def catmull(P, ts, t):
    """A smooth path through points P passed at times ts (uniform Catmull-Rom on each segment,
    constant speed inside a segment); a repeated point is a hold."""
    P = [np.array(p, float) for p in P]
    if t <= ts[0]:
        return P[0]
    if t >= ts[-1]:
        return P[-1]
    i = max(k for k in range(len(ts) - 1) if ts[k] <= t)
    u = (t - ts[i]) / (ts[i + 1] - ts[i])
    p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)]
    if np.linalg.norm(p2 - p1) < 1e-6:
        return p1
    if np.linalg.norm(p1 - p0) < 1e-6:
        p0 = p1 - (p2 - p1)
    if np.linalg.norm(p3 - p2) < 1e-6:
        p3 = p2 + (p2 - p1)
    u2, u3 = u * u, u * u * u
    return 0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u2 + (-p0 + 3 * p1 - 3 * p2 + p3) * u3)


def rot_about(arm, bone, pivot, R):
    """Turn a bone (and everything under it) by the 3x3 rotation R about a world point."""
    pb = arm.pose.bones[bone]
    M = arm.matrix_world @ pb.matrix
    p = Vector(pivot)
    pb.matrix = arm.matrix_world.inverted() @ (Matrix.Translation(p) @ R.to_4x4() @ Matrix.Translation(-p) @ M)
    PD._upd()


def bone_world(arm, name, end="head"):
    pb = arm.pose.bones[name]
    return np.array(arm.matrix_world @ (pb.head if end == "head" else pb.tail))


# ----------------------------------------------------------------------------- the fire dragon

COG_REST = np.array([0.0, -0.24, 1.36])
FLY_PITCH = 18.0


def fire_fly(arm, cog, yaw=0.0, pitch=0.0, roll=0.0, wing=None, legs="tuck", neck=None, jaw=0.0,
             tail=None, claw=None):
    """The fire dragon in the air: its centre of gravity at a world point (in the rig's own space, the
    rig posed at the origin), turned by yaw (left, about z), pitch (nose up) and roll (left wing up),
    whole: the turn is put on Root, so the feet's IK handles turn with the body."""
    PD.rest(arm)
    if wing:
        SD.wings(arm, **wing)
    if legs == "tuck":                              # front feet drawn up, hind legs trailing
        PD.sym(PD.move_by, arm, "Front_IK.L", (0.0, 0.55, 0.75))
        PD.sym(PD.move_by, arm, "Hind_IK.L", (0.0, 0.95, 0.30))
    elif legs == "reach":
        PD.sym(PD.move_by, arm, "Front_IK.L", (0.0, -0.25, -0.05))
        PD.sym(PD.move_by, arm, "Hind_IK.L", (0.0, -0.35, -0.10))
    if claw:
        for side, d in claw:
            PD.move_by(arm, f"Front_IK{side}", d)
    if neck:
        for name, axis, deg in neck:
            PD.turn(arm, name, axis, deg)
    if tail:
        for name, axis, deg in tail:
            PD.turn(arm, name, axis, deg)
    if jaw:
        PD.jaw_open(arm, jaw)
    pitch = pitch - FLY_PITCH                        # the rest pose stands upright; in the air the body lies flatter
    R = (Matrix.Rotation(math.radians(yaw), 3, "Z") @ Matrix.Rotation(math.radians(-pitch), 3, "X")
         @ Matrix.Rotation(math.radians(roll), 3, "Y"))
    rot_about(arm, "Root", COG_REST, R)
    PD.move_by(arm, "Root", tuple(np.array(cog) - np.array([0, 0, PT]) - COG_REST))


def wing_beat(k, hard=1.0):
    """Wing shapes in a beat cycle (k = 0 up, 1 down)."""
    if k % 2 == 0:
        return dict(raise_=0.90, sweep=-0.10, fan=0.9)
    return dict(raise_=-0.50 * hard, sweep=0.12, fan=1.0)


NECK_FWD = [("Neck1", (1, 0, 0), 14), ("Neck2", (1, 0, 0), 8), ("Neck3", (1, 0, 0), -4), ("Head", (1, 0, 0), -10)]
NECK_BACK = [("Neck1", (1, 0, 0), -10), ("Neck2", (1, 0, 0), -8), ("Head", (1, 0, 0), 8)]


def tail_swing(deg_side, deg_up=0.0):
    out = [(f"Tail{i}", (0, 0, 1), deg_side) for i in range(1, 8)]
    if deg_up:
        out += [(f"Tail{i}", (1, 0, 0), deg_up) for i in (2, 4, 6)]
    return out


def neck_turn(deg):
    return [(n, (0, 0, 1), deg) for n in ("Neck1", "Neck2", "Neck3", "Neck4")] + [("Head", (0, 0, 1), deg * 0.6)]


def fire_plan():
    """The fire dragon's flying keys: (frame, kwargs for fire_fly, role). Positions are the centre of
    gravity in world metres. The peak's plateau is at z = 30, the storm dragon starts 26 m out at -y."""
    P = []

    def k(f, cog, role="", **kw):
        P.append((f, dict(cog=cog, **kw), role))
    # shot 4: launch (frames 145-150 are on the peak, posed by fire_ground)
    k(152, (0.0, -1.8, 32.2), pitch=10, wing=wing_beat(1, 1.2), legs="trail")
    k(156, (0.1, -4.0, 32.9), pitch=4, wing=wing_beat(0), neck=NECK_FWD)
    k(160, (0.2, -6.2, 32.8), pitch=0, wing=wing_beat(1), neck=NECK_FWD)
    k(164, (0.3, -7.8, 32.7), pitch=-4, wing=wing_beat(0), neck=NECK_FWD)
    # shot 5: first impact, pulling up face to face, breathing fire (jaw open)
    k(168, (0.4, -8.8, 32.6), pitch=12, wing=wing_beat(1, 1.1), neck=NECK_FWD, jaw=10)
    k(172, (0.4, -9.2, 32.6), pitch=6, wing=dict(raise_=0.6, sweep=0.15, fan=1.0), neck=NECK_FWD, jaw=30)
    k(176, (0.4, -9.3, 32.6), pitch=4, wing=dict(raise_=0.55, sweep=0.15, fan=1.0), neck=NECK_FWD, jaw=32, role="breath")
    k(180, (0.4, -8.4, 32.9), pitch=16, wing=dict(raise_=0.95, sweep=-0.2, fan=0.9), neck=NECK_BACK, jaw=12)   # rocked back
    k(184, (0.4, -8.0, 32.8), pitch=12, wing=wing_beat(1), jaw=6)
    k(188, (0.4, -8.6, 32.6), pitch=4, wing=wing_beat(0))
    k(192, (0.4, -9.6, 32.4), pitch=0, wing=wing_beat(1))
    # shot 6, hit 1 (193-208): fire claw rake across the storm dragon's neck
    k(196, (0.5, -9.6, 32.6), pitch=22, wing=dict(raise_=0.95, sweep=-0.1, fan=0.9),
      claw=[(".R", (0.10, -0.30, 1.10))], neck=NECK_BACK)                                                  # rears, claw up
    k(200, (0.5, -10.6, 32.2), pitch=-6, wing=wing_beat(1, 1.2), claw=[(".R", (0.30, -1.10, 0.45))], neck=NECK_BACK)
    k(203, (0.5, -10.9, 32.0), pitch=-10, wing=wing_beat(1, 1.2), claw=[(".R", (0.55, -1.25, 0.05))],
      neck=NECK_BACK + neck_turn(18), role="hit:fire_claw_R")
    k(206, (0.6, -10.4, 32.3), pitch=0, wing=wing_beat(0), claw=[(".R", (0.35, -0.5, 0.1))])
    # hit 2 (209-224): the storm dragon bites the fire dragon's left shoulder; it rolls away
    k(210, (0.5, -10.2, 32.4), pitch=4, wing=wing_beat(1), neck=neck_turn(-10))
    k(214, (0.5, -10.2, 32.5), pitch=6, wing=wing_beat(0), neck=neck_turn(-14))
    k(219, (0.5, -10.2, 32.5), pitch=4, wing=dict(raise_=0.6, sweep=0.0, fan=1.0), neck=neck_turn(-18), role="hit:storm_bite")
    k(222, (-0.3, -9.4, 32.7), pitch=10, roll=-30, wing=dict(raise_=0.3, sweep=0.1, fan=0.8), neck=neck_turn(-25), jaw=14)
    # hit 3 (225-240): the storm dragon dives under it; its tail flicks up into the fire dragon's belly
    k(226, (-0.2, -9.6, 32.8), pitch=6, roll=-12, wing=wing_beat(1))
    k(230, (0.0, -10.0, 32.9), pitch=0, wing=wing_beat(0), neck=NECK_BACK)          # rears its head back from the dive
    k(234, (0.0, -10.1, 33.0), pitch=-2, wing=wing_beat(1), neck=NECK_BACK)
    k(237, (0.0, -10.1, 33.0), pitch=-4, wing=dict(raise_=0.7, sweep=0.0, fan=1.0), role="hit:storm_tail")
    k(240, (0.3, -9.9, 33.7), pitch=18, roll=14, wing=dict(raise_=0.95, sweep=-0.2, fan=0.8), jaw=16)    # knocked up
    # hit 4 (241-256): the fire dragon whips round and its tail slams the storm dragon's body
    k(244, (0.2, -10.0, 33.3), pitch=6, yaw=-25, wing=wing_beat(1), tail=tail_swing(-12), neck=neck_turn(20))
    k(248, (0.1, -10.1, 33.1), pitch=4, yaw=40, wing=wing_beat(0), tail=tail_swing(12, 6), neck=neck_turn(-15))
    k(251, (0.0, -10.2, 33.0), pitch=0, yaw=85, wing=wing_beat(1, 1.2), tail=tail_swing(22, 10), neck=neck_turn(-25),
      role="hit:fire_tail")
    k(254, (0.0, -10.2, 33.0), pitch=0, yaw=100, wing=wing_beat(0), tail=tail_swing(10, 4), neck=neck_turn(-30))
    # hit 5 (257-272): it turns on the storm dragon's neck and bites
    k(258, (-0.2, -10.6, 32.9), pitch=8, yaw=20, wing=wing_beat(1), neck=NECK_BACK, jaw=20)
    k(262, (-0.5, -11.2, 32.8), pitch=2, yaw=-15, wing=wing_beat(0), neck=NECK_BACK, jaw=34)
    k(267, (-1.2, -12.6, 32.6), pitch=-8, yaw=-25, wing=wing_beat(1, 1.2), neck=NECK_FWD, jaw=24, role="hit:fire_bite")
    k(270, (-0.6, -11.6, 32.7), pitch=2, yaw=-20, wing=wing_beat(0), neck=NECK_FWD, jaw=6)
    # hit 6 (273-288): the storm dragon rears and rakes the fire dragon's chest
    k(274, (-0.4, -11.2, 32.8), pitch=6, yaw=-10, wing=wing_beat(1), jaw=4)
    k(278, (-0.3, -11.0, 32.9), pitch=8, yaw=-5, wing=wing_beat(0))
    k(283, (-0.2, -11.0, 32.8), pitch=10, yaw=0, wing=dict(raise_=0.7, sweep=0.0, fan=1.0), role="hit:storm_claw")
    k(286, (0.0, -10.3, 33.1), pitch=24, yaw=0, wing=dict(raise_=0.95, sweep=-0.2, fan=0.85), neck=NECK_BACK, jaw=18)
    # shot 7: one last clash, then knocked back to the peak
    k(290, (0.0, -10.8, 32.8), pitch=-4, wing=wing_beat(1, 1.3), neck=NECK_FWD)
    k(293, (0.0, -11.3, 32.7), pitch=-10, wing=wing_beat(1, 1.3), neck=NECK_FWD, role="hit:clash")
    k(297, (0.0, -8.6, 33.6), pitch=35, roll=10, wing=dict(raise_=0.95, sweep=-0.3, fan=0.7), neck=NECK_BACK, jaw=20)
    k(301, (0.0, -6.2, 34.0), pitch=45, roll=4, wing=dict(raise_=-0.4, sweep=0.2, fan=1.0), neck=NECK_BACK, jaw=10)
    k(305, (0.0, -4.4, 33.9), pitch=30, wing=wing_beat(0), legs="reach")
    k(309, (0.0, -2.8, 33.4), pitch=22, wing=wing_beat(1, 1.1), legs="reach")
    k(313, (0.0, -1.3, 32.6), pitch=18, wing=dict(raise_=0.75, sweep=0.25, fan=1.0), legs="reach")
    return P


def fire_ground(arm, skin, masks, frame_list):
    """Standing poses on the peak (rig at the origin): the crouch before the leap, and the landing."""
    K = []

    def at(frame, root=(0, 0, 0), cog=0.0, tilt=0.0, wing=None, legs=None, neck=None, jaw=0.0, breathe=0.0):
        PD.rest(arm)
        PD.move_by(arm, "Root", root)
        if tilt:
            PD.turn(arm, "COG", (1, 0, 0), tilt)
        if cog:
            PD.move_by(arm, "COG", (0, 0, cog))
        if breathe:
            PD.turn(arm, "Chest", (1, 0, 0), -breathe)
        if legs:
            legs()
        if wing:
            SD.wings(arm, **wing)
        if root == (0, 0, 0):
            PD.turn(arm, "Tail1", (1, 0, 0), 6.0 - tilt + 25.0 * abs(cog))
        if neck:
            for name, axis, deg in neck:
                PD.turn(arm, name, axis, deg)
        if jaw:
            PD.jaw_open(arm, jaw)
        if root == (0, 0, 0):
            SD.plant(arm, skin, masks)
        K.append((frame, SD.record(arm)))

    # take-off: crouch low, wings high, then spring
    at(148, cog=-0.32, tilt=-8, wing=dict(raise_=0.95, sweep=-0.15, fan=0.9), neck=NECK_FWD)
    at(150, cog=-0.05, tilt=8, wing=dict(raise_=0.40, sweep=0.0, fan=1.0), neck=NECK_FWD)
    # landing: touchdown, take the weight, breathing hard (chest rising and falling every 8 frames)
    at(317, cog=-0.06, tilt=6, wing=dict(raise_=0.50, sweep=0.15, fan=1.0), neck=NECK_BACK, jaw=8)
    at(321, cog=-0.28, tilt=-6, wing=dict(raise_=0.05, sweep=0.0, fan=0.8), jaw=14)
    for i, f in enumerate(range(325, 338, 4)):
        up = i % 2 == 0
        at(f, cog=-0.14 if up else -0.20, tilt=-2 if up else -4, wing=dict(raise_=0.25 if up else 0.15, sweep=0.0, fan=0.85),
           jaw=16 if up else 10, breathe=3 if up else 0)
    return K


# ----------------------------------------------------------------------------- the storm dragon

def storm_plan():
    """The storm dragon: where its head flies (world points at frames, the body follows on the same
    path), whole-body shifts, a neck lunge, a tail flick, its head turn and jaw. World metres."""
    head = [  # (frame, world point of the neck's top): the advance path
        (145, None),                       # where beat 1 left it
        (150, (0.6, -24.6, 32.3)),
        (158, (0.8, -21.5, 32.6)),
        (168, (0.6, -18.0, 32.7)),
        (174, (0.6, -16.8, 32.7)),
        (190, (0.6, -16.3, 32.7)),         # hover through the first impact
        (196, (0.6, -14.0, 32.5)),         # closes in for the flurry
        (224, (0.7, -13.8, 32.5)),
        (228, (3.4, -12.6, 31.0)),          # hit 3: the dive under the fire dragon, heading -x
        (232, (2.2, -10.8, 27.2)),
        (236, (-3.0, -9.6, 28.6)),
        (241, (-8.0, -11.0, 31.0)),
        (247, (-9.6, -14.6, 32.2)),
        (253, (-6.8, -17.8, 32.6)),         # round in front again
        (259, (-2.6, -16.8, 32.8)),
        (265, (-0.6, -15.4, 32.9)),
        (288, (-0.3, -15.0, 33.0)),
        (300, (-0.2, -14.9, 33.0)),
        (336, (-0.1, -14.8, 33.0)),
    ]
    shift = [(145, (0, 0, 0)), (200, (0, 0, 0)), (204, (-1.2, -0.4, -0.2)), (212, (-0.4, 0, 0)),
             (224, (0, 0, 0)), (288, (0, 0, 0)), (291, (0, 0.5, 0)), (293, (0, 0.4, 0)), (299, (-0.8, -4.5, -0.8)),
             (310, (-1.2, -6.8, -1.6)), (322, (-1.4, -7.3, -1.8)), (336, (-1.4, -7.2, -1.6))]
    lunge = [(145, (0, 0, 0)), (168, (0, 0, 0)), (172, (0, 1.0, 0.2)), (178, (0, 1.1, 0.3)), (182, (0, -0.4, 0.4)),
             (190, (0, 0, 0)),
             (200, (0, 0, 0)), (203, (-0.9, -0.5, 0.2)), (206, (-0.5, -0.3, 0.1)),          # hit 1: knocked aside
             (212, (0, -0.6, 0.5)), (216, (0, -0.8, 0.6)), (219, (0.7, 2.6, 0.4)),         # hit 2: rear, then dart
             (221, (0.6, 2.3, 0.3)), (224, (0, 0, 0)),
             (262, (0, 0, 0)), (266, (0.2, 0.0, -0.3)), (268, (-0.6, -0.4, -0.5)), (272, (0, 0, 0)),  # hit 5: bitten
             (276, (0, -0.2, 0.8)), (280, (0, 0.4, 1.3)), (283, (0, 0.9, 1.1)), (286, (0, 0.2, 0.6)),  # hit 6: rears up
             (289, (0, -0.4, 0.8)), (293, (0, 1.6, 0.3)), (298, (0, -0.6, 0.6)), (306, (0, 0, 0.3)),
             (336, (0, 0, 0.2))]
    flick = [(145, (0, 0, 0)), (230, (0, 0, 0)), (234, (0.4, 0.6, -0.8)), (237, (1.2, -0.3, 2.2)),
             (240, (0.3, 0.1, 0.6)), (244, (0, 0, 0))]
    turn = [(145, 0.0), (168, 0.0), (172, -10.0), (182, 0.0), (214, 6.0), (218, -12.0), (224, 0.0), (280, 0.0),
            (282, -18.0), (288, 0.0), (293, -12.0), (300, 10.0), (336, 0.0)]
    jaw = [(145, 0.0), (166, 0.0), (172, 32.0), (178, 34.0), (184, 10.0), (190, 0.0), (214, 14.0), (217, 34.0),
           (219, 4.0), (224, 0.0), (266, 0.0), (268, 26.0), (272, 8.0), (280, 22.0), (284, 8.0), (300, 24.0),
           (310, 10.0), (318, 18.0), (326, 8.0), (334, 16.0), (336, 14.0)]
    wave = [(145, 0.0), (160, 0.55), (190, 0.25), (224, 0.25), (228, 0.0), (250, 0.0), (262, 0.25),
            (288, 0.3), (300, 0.7), (336, 0.4)]
    claw = [(145, 0.0), (276, 0.0), (280, 1.0), (283, 1.0), (286, 0.2), (290, 0.0)]
    hits = {203: "fire_claw_R", 219: "storm_bite", 237: "storm_tail", 251: "fire_tail", 267: "fire_bite",
            283: "storm_claw", 293: "clash"}
    return dict(head=head, shift=shift, lunge=lunge, flick=flick, turn=turn, jaw=jaw, wave=wave, claw=claw, hits=hits)


class Storm:
    """The long dragon's spine as a trail: the head's path sampled every quarter frame, behind the
    body as beat 1 left it. The body at frame t lies along the trail back from where the head is."""

    def __init__(self, arm, plan):
        self.arm, self.plan = arm, plan
        J0, names = PD.rest_joints(arm)
        self.lengths = np.linalg.norm(np.diff(J0, axis=0), axis=1)
        self.L = float(self.lengths.sum())
        # the spine at frame 145, in the rig's own space and in the world
        J = np.array([np.array(arm.pose.bones[n].head) for n in names] + [np.array(arm.pose.bones[names[-1]].tail)])
        self.J145 = J
        Jw = np.array([self.to_world(p) for p in J])
        body = Jw[::-1]                                       # tail end first, the neck's top last
        ext = body[0] + (body[0] - body[1]) / np.linalg.norm(body[0] - body[1]) * np.linspace(25, 0.02, 60)[:, None]
        pts = list(ext) + list(body)
        head = plan["head"]
        P = [Jw[0]] + [np.array(p) for _, p in head[1:]]
        ts = [f for f, _ in head]
        tan = Jw[0] - Jw[1]
        pre = Jw[0] - tan / np.linalg.norm(tan) * 1.0           # makes the path leave along the neck
        Pc = [pre] + P
        tc = [ts[0] - 4] + ts
        self.t_samples = np.arange(A, B + 1.001, 0.25)
        hp = [catmull(Pc, tc, t) for t in self.t_samples]
        self.n_body = len(pts)
        pts = np.array(pts + hp[1:])
        # resample the trail evenly (2 cm) and smooth it a little, keeping where the head was each time
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        cum = np.r_[0, np.cumsum(seg)]
        self.head_arc = cum[self.n_body - 1:]                    # arc length of the head at each sample time
        grid = np.arange(0, cum[-1], 0.02)
        G = np.array([np.interp(grid, cum, pts[:, k]) for k in range(3)]).T
        w = 9
        ker = np.ones(w) / w
        Gs = G.copy()
        for k in range(3):
            Gs[w // 2:-(w // 2), k] = np.convolve(G[:, k], ker, mode="valid")
        self.grid, self.G = grid, Gs

    def to_world(self, p):
        return np.array(RZ @ Vector(p)) + np.array(STORM_AT)

    def to_rig(self, w):
        return np.array(RZ.transposed() @ Vector(np.array(w) - np.array(STORM_AT)))

    def head_arc_at(self, t):
        return float(np.interp(t, self.t_samples, self.head_arc))

    def spine_world(self, t, s):
        """World points of the spine at arc lengths s (array) back from the neck's top, at frame t."""
        pl = self.plan
        sig = self.head_arc_at(t) - s
        P = np.array([np.interp(sig, self.grid, self.G[:, k]) for k in range(3)]).T
        ahead = sig > self.grid[-1]
        if ahead.any():
            d = self.G[-1] - self.G[-5]
            P[ahead] = self.G[-1] + d / np.linalg.norm(d) * (sig[ahead] - self.grid[-1])[:, None]
        # a slow sideways wave down the body (not the neck), across the path
        amp = float(keyed(pl["wave"], t))
        if amp > 0:
            T_ = np.gradient(P, axis=0)
            side = np.cross(T_, [0, 0, 1])
            side /= np.linalg.norm(side, axis=1)[:, None] + 1e-9
            ramp = np.clip((s - 2.0) / 3.0, 0, 1)
            P = P + side * (amp * ramp * np.sin(2 * math.pi * (s / 6.5 - (t - A) / 20.0)))[:, None]
        P = P + keyed(pl["shift"], t)
        wn = np.clip(1 - s / 3.2, 0, 1) ** 2
        P = P + np.outer(wn, keyed(pl["lunge"], t))
        wt = np.clip((s - (self.L - 3.5)) / 3.5, 0, 1) ** 2
        P = P + np.outer(wt, keyed(pl["flick"], t))
        return P

    def pose(self, t):
        arm = self.arm
        PD.rest(arm)
        if t <= A:
            return
        span = 3.0 * self.L + 2.0
        s = np.arange(0.0, span + 0.02, 0.01)
        Pw = self.spine_world(t, s)
        R = np.array(RZ.transposed())
        Pr = (R @ (Pw - np.array(STORM_AT)).T).T

        def fn(x):
            i = min(int(x / 0.01), len(s) - 2)
            u = x / 0.01 - i
            return Pr[i] * (1 - u) + Pr[i + 1] * u
        PD.path_pose(arm, fn)
        # legs drawn up against the body, in the body's own frame; the front claws rake on hit 6
        claw = float(keyed(self.plan["claw"], t))
        for leg, parent, tuck in (("Front", "S09", (0.0, 0.20, 0.25)), ("Hind", "S21", (0.0, 0.25, 0.20))):
            pb = arm.pose.bones[parent]
            Rb = pb.matrix.to_3x3() @ arm.data.bones[parent].matrix_local.to_3x3().inverted()
            for side in (".L", ".R"):
                v = Vector(tuck)
                if leg == "Front" and claw:
                    v = Vector((0.0, -0.9 * claw, 0.9 * claw)) * 1.0 + v * (1 - claw)
                PD.move_by(arm, f"{leg}_IK{side}", tuple(Rb @ v))
        deg = float(keyed(self.plan["turn"], t))
        if deg:
            PD.turn(arm, "Head", (1, 0, 0), deg)
        j = float(keyed(self.plan["jaw"], t))
        if j > 0.5:
            PD.jaw_open(arm, j)


# ----------------------------------------------------------------------------- build

def identity(ob):
    ob.animation_data_clear() if False else None
    ob.location = (0, 0, 0)
    ob.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()


def build(fire_path, storm_path):
    scene, fire, fire_skin, storm, storm_skin, rock, clouds, cams, fk, sk = SD.build(fire_path, storm_path)
    scene.name = "Dragon_Fight"
    scene.frame_end = B
    # where beat 1 leaves each dragon
    scene.frame_set(144)
    fire_end = SD.record(fire)
    scene.frame_set(145)
    storm_end = SD.record(storm)
    storm_spine = Storm.__new__(Storm)
    # pose with both rigs at the origin (the pose tools work in world terms)
    fire_loc = tuple(fire.location)
    identity(fire)
    storm.location = (0, 0, 0)
    storm.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()
    masks = SD.foot_masks(fire, fire_skin)
    FK = [(A, fire_end)] + fire_ground(fire, fire_skin, masks, None)
    plan = fire_plan()
    for f, kw, role in plan:
        fire_fly(fire, **kw)
        FK.append((f, SD.record(fire)))
    FK.sort(key=lambda x: x[0])
    # storm: set the frame-145 pose, then the trail
    for name, (loc, q) in storm_end.items():
        storm.pose.bones[name].location = loc
        storm.pose.bones[name].rotation_quaternion = q
    bpy.context.view_layer.update()
    st = Storm(storm, storm_plan())
    SK = [(A, storm_end)]
    for f in range(A + 1, B + 1):        # every frame: a long chain keyed every other frame bows off its path in between
        st.pose(f)
        SK.append((f, SD.record(storm)))
    PD.rest(storm)
    PD.rest(fire)
    fire.location = fire_loc
    storm.location = tuple(STORM_AT)
    storm.rotation_euler = (0, 0, math.radians(SD.STORM_TURN))
    bake(fire, FK)
    bake(storm, SK, interp="LINEAR")
    scene.frame_set(A)
    return scene, fire, fire_skin, storm, storm_skin, rock, clouds, plan, st


def bake(arm, keys, interp="BEZIER"):
    """Like stare_down.bake_keys, but only the new keys get the interpolation (beat 1's stay)."""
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
    for fc in SD.fcurves(arm.animation_data.action):
        for kp in fc.keyframe_points:
            if kp.co[0] >= A:
                kp.interpolation = interp


# ----------------------------------------------------------------------------- contact

def world_skin(ob):
    V, T = SD.world_arrays(ob)
    return V, T


def fire_root_shift(fire, frame, delta):
    """Move the fire dragon by a world vector at one key (Root's location key)."""
    pb = fire.pose.bones["Root"]
    M = (fire.matrix_world.to_3x3() @ fire.data.bones["Root"].matrix_local.to_3x3()).inverted()
    pb.location = Vector(pb.location) + M @ Vector(delta)
    pb.keyframe_insert("location", frame=frame)


def root_loc_at(fire, frame):
    scene = bpy.context.scene
    scene.frame_set(frame)
    return Vector(fire.pose.bones["Root"].location)


STRIKERS = {  # (who strikes, its bones, the target's bones)
    "fire_claw_R": ("fire", ("Front_Foot.R", "Front_Toes.R", "Front_Wrist.R"), ("S00", "S01", "S02", "S03", "S04", "S05", "Head")),
    "storm_bite": ("storm", ("Head", "Jaw"), ("Chest", "Wing_Arm.L", "Neck1", "Front_Upper.L")),
    "storm_tail": ("storm", ("S25", "S26", "S27", "Tuft"), None),
    "fire_tail": ("fire", ("Tail4", "Tail5", "Tail6", "Tail7", "Spade"), None),
    "fire_bite": ("fire", ("Head", "Jaw"), ("S01", "S02", "S03", "S04", "S05")),
    "storm_claw": ("storm", ("Front_Foot.L", "Front_Toes.L", "Front_Foot.R", "Front_Toes.R", "Front_Wrist.L", "Front_Wrist.R"), None),
    "clash": ("fire", ("Head", "Jaw", "Neck4"), ("Head", "Jaw", "S00", "S01")),
}


def part_mask(skin, arm, bones):
    own, names = PD.owners(skin, arm)
    ids = [names.index(b) for b in bones if b in names]
    return np.isin(own, ids)


def solve_contacts(scene, fire, fire_skin, storm, storm_skin, hits, log, key_frames=()):
    """At each hit frame, slide the fire dragon along the line between the striking part and its
    target until the nearest points of the two skins are GAP apart, and key it there."""
    out = []
    last_hit = -1
    shifted = {}
    for frame, name in sorted(hits.items()):
        who, sb, tb = STRIKERS[name]
        scene.frame_set(frame)
        Vf, _ = world_skin(fire_skin)
        Vs, _ = world_skin(storm_skin)
        if who == "fire":
            att, tgt = Vf[part_mask(fire_skin, fire, sb)], (Vs if tb is None else Vs[part_mask(storm_skin, storm, tb)])
        else:
            att, tgt = Vs[part_mask(storm_skin, storm, sb)], (Vf if tb is None else Vf[part_mask(fire_skin, fire, tb)])
        # the line of the blow: the striker's nearest point straight to the target's; the fire dragon
        # moves along it (toward the target when it strikes, toward the striker when it is struck)
        kd_t = cKDTree(tgt)
        d0, i0 = kd_t.query(att)
        j = int(np.argmin(d0))
        a, b = att[j], tgt[i0[j]]
        w = (b - a) if who == "fire" else (a - b)
        dist0 = float(np.linalg.norm(w))
        w = w / (dist0 + 1e-9)
        # the whole skins near the blow (so any part that meets first counts)
        c = (a + b) / 2
        rng = np.random.default_rng(frame)
        fsub = Vf[np.linalg.norm(Vf - c, axis=1) < dist0 + 3.0]
        if len(fsub) > 25000:
            fsub = fsub[rng.choice(len(fsub), 25000, replace=False)]
        ssub = Vs[np.linalg.norm(Vs - c, axis=1) < dist0 + 4.0]
        kd_s = cKDTree(ssub if len(ssub) else Vs)

        def mind(t):
            return float(kd_s.query(fsub + t * w)[0].min())
        t = -1.0
        while mind(t) < GAP and t > -6.0:
            t -= 1.0
        lo = t
        hi = None
        x = t
        while x < dist0 + 1.0:
            x += 0.10
            if mind(x) < GAP:
                hi = x
                break
            lo = x
        if hi is None:
            lam_c = dist0                                   # never met: put the two nearest points together
        else:
            a_, b_ = lo, hi                                  # mind(a_) >= GAP > mind(b_)
            for _ in range(9):
                m = 0.5 * (a_ + b_)
                if mind(m) < GAP:
                    b_ = m
                else:
                    a_ = m
            lam_c = a_
        u = w
        delta = lam_c * u
        # the whole hit moves with it (its wind-up and its reaction), so the blow lands where planned
        # without the fire dragon jumping for one frame
        for kf in key_frames:
            if max(frame - 6, last_hit + 1) <= kf <= frame + 3 and kf != frame and kf not in shifted:
                scene.frame_set(kf)
                fire_root_shift(fire, kf, delta)
                shifted[kf] = np.array(delta)
        scene.frame_set(frame)
        fire_root_shift(fire, frame, delta)
        shifted[frame] = np.array(delta)
        scene.frame_set(frame)
        Vf2, _ = world_skin(fire_skin)
        dd = cKDTree(Vs).query(Vf2)[0]
        dmin = float(dd.min())
        own, names = PD.owners(fire_skin, fire)
        k = int(np.argmin(dd))
        rec = dict(frame=frame, hit=name, planned_gap_m=round(dist0, 3), moved_m=round(float(np.linalg.norm(delta)), 3),
                   move=[round(float(c), 3) for c in delta], gap_m=round(dmin, 4), fire_part=names[own[k]],
                   contact=[round(float(c), 3) for c in Vf2[k]])
        out.append(rec)
        last_hit = frame
        log(f"  hit {name} at {frame}: planned gap {dist0:.2f} m, fire dragon moved {rec['moved_m']:.2f} m {rec['move']}, gap {dmin * 100:.1f} cm, touching at {names[own[k]]}")
    # keys between two hits take a share of both moves (and ease in from the first impact and out
    # into the knock-back), so the fire dragon travels between blows instead of jumping
    anchors = dict(shifted)
    anchors[184], anchors[301] = np.zeros(3), np.zeros(3)
    fr = sorted(anchors)
    for kf in key_frames:
        if 184 < kf < 301 and kf not in shifted:
            a_ = max(f for f in fr if f < kf)
            b_ = min(f for f in fr if f > kf)
            u = (kf - a_) / (b_ - a_)
            d = anchors[a_] * (1 - u) + anchors[b_] * u
            scene.frame_set(kf)
            fire_root_shift(fire, kf, d)
            log(f"  key {kf} between hits: moved {np.linalg.norm(d):.2f} m")
    json.dump(out, open(os.path.join(OUT, "contacts.json"), "w"), indent=1)
    return out


def crossing_pairs(fire_skin, storm_skin):
    Vf, Tf = world_skin(fire_skin)
    Vs, Ts = world_skin(storm_skin)
    lo = np.maximum(Vf.min(0), Vs.min(0)) - 0.05
    hi = np.minimum(Vf.max(0), Vs.max(0)) + 0.05
    if (lo > hi).any():
        return 0, Vf, Vs
    kf = ((Vf[Tf] >= lo) & (Vf[Tf] <= hi)).all(2).any(1)
    ks = ((Vs[Ts] >= lo) & (Vs[Ts] <= hi)).all(2).any(1)
    if not kf.any() or not ks.any():
        return 0, Vf, Vs
    bf = BVHTree.FromPolygons(Vf.tolist(), Tf[kf].tolist())
    bs = BVHTree.FromPolygons(Vs.tolist(), Ts[ks].tolist())
    return len(bf.overlap(bs)), Vf, Vs


def separate(scene, fire, fire_skin, storm, storm_skin, frames, log, rounds=3):
    """Every frame shown: if the two skins cross, push the fire dragon straight out of the storm
    dragon (from the storm skin's points nearest it) until they don't, and key it there."""
    fixed = []
    for f in frames:
        for r in range(rounds):
            scene.frame_set(f)
            n, Vf, Vs = crossing_pairs(fire_skin, storm_skin)
            if n == 0:
                break
            kd = cKDTree(Vs)
            d, i = kd.query(Vf)
            close = d < 0.15
            u = (Vf[close] - Vs[i[close]]).mean(0) if close.any() else (Vf.mean(0) - Vs.mean(0))
            u /= np.linalg.norm(u) + 1e-9
            lam = 0.0
            for _ in range(40):
                lam += 0.05
                dd = cKDTree(Vs).query(Vf[close] + lam * u)[0] if close.any() else np.array([1.0])
                if dd.min() > GAP:
                    break
            fire_root_shift(fire, f, lam * u)
            fixed.append((f, n, round(lam, 2)))
            log(f"  frame {f}: {n} crossing pairs, pushed the fire dragon {lam:.2f} m apart")
    return fixed


# ----------------------------------------------------------------------------- cameras

def make_cameras(scene, fire, storm, contacts):
    """One camera per cut, each bound to a timeline marker."""
    cams = []

    def cam(name, lens, keys, shake=None):
        c = SD.camera(scene, name, lens)
        for f, loc, tgt in keys:
            SD.key_cam(c, f, loc, tgt)
        if shake:
            for f, amp in shake:
                scene.frame_set(f)
                for df, a in ((0, amp), (2, -0.6 * amp), (4, 0.3 * amp), (6, 0.0)):
                    c.rotation_euler = tuple(np.array(c.rotation_euler) + np.radians([a, 0.6 * a, 0]))
                    c.keyframe_insert("rotation_euler", frame=f + df)
        cams.append(c)
        return c

    def mid(f, a="Head", b="S00"):
        scene.frame_set(f)
        return (bone_world(fire, a) + bone_world(storm, b)) / 2

    def fpt(f, bone="Chest"):
        scene.frame_set(f)
        return bone_world(fire, bone)

    def spt(f, bone="S04"):
        scene.frame_set(f)
        return bone_world(storm, bone)

    # shot 4: launch with a whip-pan (one camera, side on to the gap)
    c4p = (6.5, -6.0, PT + 2.0)
    c4 = cam("Cam_Shot4", 26, [(145, c4p, fpt(145)), (153, c4p, fpt(153)), (157, c4p, spt(157, "S08")),
                               (168, c4p, spt(168, "S04"))])
    for f, lens in ((153, 26), (158, 52), (168, 40)):            # the whip ends on a longer lens, on the storm dragon
        c4.data.lens = lens
        c4.data.keyframe_insert("lens", frame=f)
    # shot 5: first impact, wide and square on, both heads in frame
    m5 = mid(176)
    c5 = cam("Cam_Shot5", 30, [(169, (m5[0] + 14.5, m5[1] - 0.5, m5[2] + 0.8), m5), (192, (m5[0] + 13.0, m5[1] - 0.5, m5[2] + 1.1), mid(184))],
             shake=[(177, 1.2)])
    marks = [(145, c4), (169, c5)]
    # shot 6: the flurry, two cuts a hit (wind-up from wide, strike close), angles changing each time
    angles = {"fire_claw_R": (15, 8), "storm_bite": (165, 12), "storm_tail": (0, -10), "fire_tail": (20, 15),
              "fire_bite": (-20, 15), "storm_claw": (150, 5)}
    for c in contacts:
        f = c["frame"]
        if c["hit"] not in angles:
            continue
        p = np.array(c["contact"])
        az, el = angles[c["hit"]]
        start = 193 + 16 * list(angles).index(c["hit"])
        def at(dist, az_, el_, p_):
            return p_ + dist * np.array([math.cos(math.radians(el_)) * math.cos(math.radians(az_)),
                                         math.cos(math.radians(el_)) * math.sin(math.radians(az_)), math.sin(math.radians(el_))])
        w0 = (fpt(start + 4) + p) / 2
        ca = cam(f"Cam_{c['hit']}_wind", 30, [(start, at(13.0, az + 30, el + 6, w0), w0), (start + 7, at(12.0, az + 25, el + 6, w0), w0)])
        cb = cam(f"Cam_{c['hit']}_hit", 28, [(start + 8, at(9.0, az, el, p), p), (start + 15, at(8.5, az - 8, el, p), p)],
                 shake=[(f, 2.0)])
        marks += [(start, ca), (start + 8, cb)]
    # shot 7: the last clash close, then wide as they fly apart and the fire dragon lands
    clash = [c for c in contacts if c["hit"] == "clash"]
    p = np.array(clash[0]["contact"]) if clash else mid(293)
    c7a = cam("Cam_Shot7_clash", 28, [(289, (p[0] + 13.0, p[1] + 1.0, p[2] + 1.5), p), (296, (p[0] + 12.0, p[1] + 1.0, p[2] + 1.8), p)],
              shake=[(293, 2.5)])
    c7b = cam("Cam_Shot7_apart", 24, [(297, (17.0, -12.0, PT + 3.5), (0.0, -10.0, PT + 2.5)),
                                      (336, (15.5, -11.0, PT + 3.0), (0.0, -8.5, PT + 1.5))])
    marks += [(289, c7a), (297, c7b)]
    for f, c in marks:
        m = scene.timeline_markers.new(f"cut{f}", frame=f)
        m.camera = c
    for c in cams:
        ad = c.animation_data
        if ad and ad.action:
            for fc in SD.fcurves(ad.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
    return cams, marks


def cam_at(scene, frame):
    best = None
    for m in scene.timeline_markers:
        if m.frame <= frame and (best is None or m.frame > best.frame):
            best = m
    return best.camera


# ----------------------------------------------------------------------------- checks

def checks(scene, fire, fire_skin, storm, storm_skin, rock, contacts, fixed, shown, out, log):
    t0 = time.perf_counter()
    rep = {"contacts": contacts, "separated": fixed}
    lines = []
    rv, rt = SD.world_arrays(rock)
    rock_bvh = BVHTree.FromPolygons(rv.tolist(), rt.tolist())
    rock_kd = cKDTree(rv)
    cross, rockf, rocks, gaps = [], [], [], []
    lows = []
    for f in shown:
        scene.frame_set(f)
        n, Vf, Vs = crossing_pairs(fire_skin, storm_skin)
        cross.append((f, n))
        gaps.append((f, float(cKDTree(Vs[::4]).query(Vf[::4])[0].min())))
        for V, T, lst, ob in ((Vf, None, rockf, fire_skin), (Vs, None, rocks, storm_skin)):
            d = rock_kd.query(V[::8])[0].min()
            if d < 1.5:
                _, T_ = SD.world_arrays(ob)
                bv = BVHTree.FromPolygons(V.tolist(), T_.tolist())
                lst.append((f, len(bv.overlap(rock_bvh))))
            else:
                lst.append((f, 0))
        lows.append(float(Vs[:, 2].min()))
    rep["fire_vs_storm_crossings"] = cross
    rep["fire_rock_crossings"] = rockf
    rep["storm_rock_crossings"] = rocks
    bad = [(f, n) for f, n in cross if n]
    lines.append(f"Beat 2 on twos: {len(shown)} frames shown ({shown[0]} to {shown[-1]}).")
    lines.append(f"The two skins crossing each other: {sum(n for _, n in cross)} triangle pairs over {len(shown)} frames"
                 + (f" (frames {', '.join(str(f) for f, _ in bad)})" if bad else ""))
    lines.append(f"Fire dragon through the rock: {sum(n for _, n in rockf)} pairs; storm dragon through the rock: "
                 f"{sum(n for _, n in rocks)} pairs.")
    lines.append(f"Storm dragon's lowest point: {min(lows) - SD.CLOUD:.1f} m above the cloud sea at its lowest.")
    rep["storm_lowest_above_clouds_m"] = round(min(lows) - SD.CLOUD, 2)
    lines.append("Hits (the fire dragon is slid along the line of the blow until the skins are 2 cm apart):")
    for c in contacts:
        lines.append(f"  frame {c['frame']} {c['hit']}: moved {c['moved_m']:.2f} m, gap {c['gap_m'] * 100:.1f} cm, "
                     f"fire dragon's {c['fire_part']} touching")
    if fixed:
        lines.append(f"Frames where the skins crossed and the fire dragon was pushed apart: {len(fixed)} "
                     f"({', '.join(f'{f} by {d:.2f} m' for f, _, d in fixed)})")
    # feet on the plateau: take-off (145-150) and after the landing (317-336)
    masks = {k.replace("_IK", ""): m for k, m in SD.foot_masks(fire, fire_skin).items()}
    feet = {k: [] for k in masks}
    stand = list(range(145, 151)) + list(range(317, 337))
    for f in stand:
        scene.frame_set(f)
        V, _ = SD.world_arrays(fire_skin)
        for k, m in masks.items():
            feet[k].append(float(V[m, 2].min() - (PT - 0.005)))
    rep["feet_gap_m"] = {k: {"min": round(min(v), 4), "max": round(max(v), 4)} for k, v in feet.items()}
    lines.append("Feet on the plateau, take-off frames 145-150 and landing frames 317-336 (lowest skin point "
                 "of each foot above the rock top):")
    for k, v in rep["feet_gap_m"].items():
        lines.append(f"  {k}: {v['min'] * 100:.1f} to {v['max'] * 100:.1f} cm")
    # self crossings at key poses
    fire_rest = skin_check.rest_crossings(fire_skin)
    storm_rest = skin_check.rest_crossings(storm_skin)
    sc = {}
    for f in (149, 161, 177, 203, 219, 237, 251, 267, 283, 293, 301, 321, 335):
        scene.frame_set(f)
        a = skin_check.posed_crossings(fire_skin, fire_rest)
        b = skin_check.posed_crossings(storm_skin, storm_rest)
        sc[f] = {"fire": a, "storm": b}
    rep["self_crossings"] = sc
    lines.append("Each skin crossing itself at the key poses (away from joints; at joints in brackets):")
    lines.append("  " + ", ".join(f"{f}: fire {v['fire'][0]} ({v['fire'][1]}), storm {v['storm'][0]} ({v['storm'][1]})"
                                  for f, v in sc.items()))
    rep["seconds"] = round(time.perf_counter() - t0, 1)
    open(os.path.join(out, "clash_checks.txt"), "w").write("\n".join(lines) + "\n")
    json.dump(rep, open(os.path.join(out, "clash_checks.json"), "w"), indent=1)
    log("\n".join(lines))
    return rep


# ----------------------------------------------------------------------------- preview

def render(scene, out, shown, res=None):
    fdir = os.path.join(out, "frames")
    os.makedirs(fdir, exist_ok=True)
    if res:
        scene.render.resolution_x, scene.render.resolution_y = res
    t0 = time.perf_counter()
    for f in shown:
        scene.frame_set(f)
        scene.camera = cam_at(scene, f)
        scene.render.filepath = os.path.join(fdir, f"f{f:04d}.png")
        bpy.ops.render.render(write_still=True)
    print(f"rendered {len(shown)} frames in {time.perf_counter() - t0:.0f} s", flush=True)
    return fdir


def encode_twos(fdir, path):
    """Each shown frame held for two (the fight is on twos)."""
    tmp = os.path.join(fdir, "_seq")
    os.makedirs(tmp, exist_ok=True)
    k = 0
    for f in range(A, B + 1):
        src = os.path.join(fdir, f"f{f - ((f - A) % 2):04d}.png")
        shutil.copy(src, os.path.join(tmp, f"s{k:04d}.png"))
        k += 1
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(tmp, "s%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", path], check=True)
    shutil.rmtree(tmp)


CAPTIONS = {145: "shot 4: launch", 149: "crouch", 153: "leap", 159: "whip-pan", 165: "storm surging",
            169: "shot 5: impact", 177: "breath meets jaw", 183: "rocked back",
            199: "1 wind-up", 203: "1 claw rake", 217: "2 storm darts", 219: "2 bite", 233: "3 dive", 237: "3 tail flick",
            247: "4 whip round", 251: "4 tail slam", 263: "5 lunge", 267: "5 bite", 279: "6 rears", 283: "6 claw rake",
            293: "shot 7: clash", 301: "thrown back", 313: "flaring", 321: "lands", 335: "breathing hard"}


def main():
    global OUT
    out = os.path.abspath(arg("--out", "out/clash"))
    os.makedirs(out, exist_ok=True)
    OUT = out
    t0 = time.perf_counter()
    logf = open(os.path.join(out, "clash_log.txt"), "w")

    def log(s):
        print(s, flush=True)
        logf.write(s + "\n")
        logf.flush()
    scene, fire, fire_skin, storm, storm_skin, rock, clouds, plan, st = build(arg("--fire", None), arg("--storm", None))
    log(f"built in {time.perf_counter() - t0:.0f} s")
    shown = list(range(A, B + 1, 2))
    contacts = [] if "--no-contacts" in sys.argv else solve_contacts(scene, fire, fire_skin, storm, storm_skin, storm_plan()["hits"], log,
                                                                          [f for f, _, _ in plan])
    log(f"contacts solved at {time.perf_counter() - t0:.0f} s")
    fixed = []
    if "--no-separate" not in sys.argv:
        fixed = separate(scene, fire, fire_skin, storm, storm_skin, [f for f in shown if f < 317], log)
        log(f"separation pass at {time.perf_counter() - t0:.0f} s")
    make_cameras(scene, fire, storm, contacts)
    scene.frame_set(A)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "dragon_fight.blend"), compress=True)
    log(f"saved at {time.perf_counter() - t0:.0f} s")
    if "--no-checks" not in sys.argv:
        checks(scene, fire, fire_skin, storm, storm_skin, rock, contacts, fixed, shown, out, log)
        from openblendeye import motion
        feet = [f"{fire.name}:{a}_{b}{s}" for a in ("Front", "Hind") for b in ("Foot", "Toes") for s in (".L", ".R")]
        motion.run(scene, list(range(A, B + 1)), os.path.join(out, "motion_clash"), floor=PT, plant_height=0.2, feet=feet,
                   source="dragon_fight.blend beat 2 (feet = fire dragon)")
    if "--render" in sys.argv:
        frames = shown
        if arg("--frames", None):
            frames = [int(x) for x in arg("--frames", None).split(",")]
        res = (320, 180) if "--small" in sys.argv else None
        fdir = render(scene, out, frames, res)
        if frames == shown:
            encode_twos(fdir, os.path.join(out, "clash_preview.mp4"))
            SD.contact(fdir, os.path.join(out, "clash_contact.png"), sorted(CAPTIONS), CAPTIONS)
    log(f"total {time.perf_counter() - t0:.0f} s")


if __name__ == "__main__":
    main()
