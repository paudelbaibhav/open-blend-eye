"""The fire dragon sculpted as ONE lump of clay, with anatomy kits (build log step 37).

    python models/clay_dragon.py --out dragon.blend [--knobs '{"voxel": 0.01, ...}'] [--preview DIR]

Baibhav's look at step 36 (Dec 16): wings bolted on instead of arms that become wings, a neck with a
split and no scales, "polio legs" with no muscle (some in the wrong place), a straight body where the
sheet's belly curves, horns that sweep back where the sheet's stand up, rounded spikes, a cartoon face
where the sheet's is angry, claws not attached, a plain body against a muscled, carved one. He liked
the one-block clay feel of an earlier version better than pieces.

All of those come from one cause: the creature was built like a program, part by part. This file
builds it like a sculptor, with the new general tools:

1. openblendeye/clay.py: one signed-distance clay; every mass melts into the rest with its own
   blend radius, carved creases where muscles meet, one closed skin out of marching cubes.
2. openblendeye/anatomy.py: kits that put real-animal bones AND muscles on joint positions: a
   lion-style foreleg, a digitigrade hind leg, the arm a wing grows from (flight muscle on the back,
   upper arm, forearm, wrist), an S-neck with its side muscles, a tail.
3. A reptile head sculpted in the same clay: cranium, snout, angry brow ridges that slope down to the
   nose, sockets, cheekbones, jaw muscle, a lipped mouth line, nostrils.
4. openblendeye/parts.py: the thin parts seated in the clay: horns, blade spikes, hooked claws in the
   toe tips, teeth, eyes, wing fingers from the wrist, the membrane (a fan between the fingers and a
   Coons patch from the arm to the flank), the spade.
5. Paint from the clay itself: crevice darkness from the skin's own curvature, ventral plates along
   the spine's arc length on the throat, belly and tail underside, scales with seams.

Trace frame (the turnaround's side view, turn_02 = the dragon's left side, as in sheet_body.py):
world Y = (x - 200) * SB, Z = (489 - y) * SB, X = lat * SB; snout toward -Y, ground at z 0.
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from openblendeye import anatomy as AN  # noqa: E402
from openblendeye import parts as PT  # noqa: E402
from openblendeye.clay import Clay, catmull, frame  # noqa: E402

SHEET = "/mnt/project-files/open-blend-eye/whole_dragon/sheet/fire_body_sheet.png"
SB = 0.016
# the step 35 head, painted and dumped by models/head_dump.py
HEAD_NPZ = os.environ.get("OBE_HEAD_NPZ", "/mnt/project-files/open-blend-eye/head_pass/s35_head_painted.npz")
S35 = (0.0066, 20.0, 238.0, -1.82, 32.55)   # sheet_head.py's frame: S, NX, NY, Y0, Z0


def W35(x, y, lat=0.0):
    S, NX, NY, Y0, Z0 = S35
    return np.array((lat * S, Y0 + (x - NX) * S, Z0 - (y - NY) * S))


def graft(K):
    """The step 35 head, placed on the body sheet's head: its eye on the trace's eye, scaled and
    pitched to the body sheet's head outline (fitted, build log step 42); cut behind the jaw."""
    from openblendeye.head_graft import Graft
    return Graft(HEAD_NPZ, K["hg_k"], K["hg_pitch"], W35(117, 187), W(K["hg_x"], K["hg_y"]),
                 W35(175, 300), (0.0, 1.0, -1.0))


def W(x, y, lat=0.0):
    return np.array((lat * SB, (x - 200.0) * SB, (489.0 - y) * SB))


def wing_open(p, root, sd, deg):
    """Swing a wing point about the vertical through the wing root: positive opens the wing out to
    the side (the membrane turns to face forward), so it is broad from the front as well as the side."""
    if not deg:
        return p
    a = math.radians(deg)
    c, s_ = math.cos(a), math.sin(a)
    d = p - root
    return root + np.array((d[0] * c + sd * d[1] * s_, -sd * d[0] * s_ + d[1] * c, d[2]))


def arg(name, default=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


KNOBS = {"voxel": 0.012,
         "muscle": 1.6,        # every muscle mass
         "leg": 1.18,           # limb size (joints stay on the trace)
         "bone": 1.9,          # limb bone thickness
         "head": 1.35,          # head size
         "head_w": 0.92,        # head width across (front view), the length stays
         "head_pitch": -8.0,  # degrees the snout points below level
         "brow": 1.0,          # brow ridge size (anger)
         "horn_back": 0.85,    # how far the horns lean back (0 = straight up)
         "horn_len": 0.42,
         "snout": 0.74,       # snout length (trace overlay: ours ran 0.25 m past the sheet's nose)
         "neck": 1.0,          # neck thickness
         "neck_base": 1.0,     # extra thickness at the neck root, fading to none at the head (3/4 view)
         "body": 1.0,          # torso depth
         "body_w": 0.72,        # torso width
         "sag": 0.12,          # how far the wing membrane sags between its bones, per metre of span
         "scallop": 0.27,      # how deep the free edge of the wing curves in between finger tips
         "finger_r": 1.5,      # wing finger bone thickness
         "spike_n": 40,        # how many crest spikes from the neck to the tail tip
         "seams": 1.0,         # depth of the creases between muscle masses (0 = off)
         "seam_in": 0,         # 1: muscles of one limb crease against each other too; 0: only limb vs body
         "frill_out": 1.1,    # how far the cheek frills fan out sideways (front view face width)
         "frill_len": 1.2,
         "frill_jag": 1.0,     # >0: cheek frills as a ragged fringe of short spikes (length scale)
         "claw": 1.0,          # foot claw length (1.5 ran through the floor in the overlay; keep 1)
         "hard": 1.0,          # depth of the chisel planes on the head (0 = smooth clay)
         "lip": 0.8,           # width of the lip line groove (0 = none)
         "rump_w": 0.8,        # hips against the shoulders (back view: the sheet's hips are narrower)
         "sculpt": 2.5,        # sculpt pass strength: muscle bellies and fibre grooves (0 = off)
         "fibres": 7,
         "fibre_d": 0.5,       # fibre groove depth (x 6 mm); deep grooves paint as dark slashes
         "p_cav": 0.6,         # crevice darkening in the paint (1.25 painted shallow dents as holes in the closeups)
         "p_relief": 0.006,      # scale and plate relief height in metres (true displacement; 0 = bump only)
         "relief_sub": 1,      # subdivision levels under the relief
         "hip_slim": 0.85,      # hind thigh thickness side to side (back view hip width)
         "hind_in": 1.0,       # hind legs drawn in toward the centre line (1 = on the trace)
         "leg_heavy": 1.0,     # big-cat forearm and thigh: extensor wedge, elbow point, slim wrist
         "leg_taper": 0.3,     # lower legs narrowing to the wrist and hock (the sheet's stay thick: 0.3)
         "melt": 0.5,
         "fill": 1.0,          # Fill brush on the limbs: lift pockets deeper than 6 mm (0 = off)          # how far the on-skin muscle masses melt into the skin (x their smallest radius)
         "leg_knots": 1.0,     # small knotted muscles between the big ones (brachialis, vastus...)
         "tendons": 1.0,       # cords on the back of the lower legs
         "spur": 1.8,          # horn spurs at elbows and hocks (length scale)
         "toe_len": 1.25,       # toe length
         "knuckles": 1,        # 1: knuckled toes (raised joints, pinched between)
         "feet_in": 0.85,       # front wrists and feet drawn in toward the centre line
         "elbow_out": 5.0,     # elbows pushed out from the body (pixels on the trace)
         "plates": 1.0,        # belly plates as shape, a shingle step (x 12 mm); 0 = paint only
         "belly_w": 0.55,      # width of the lower torso row (ribcage floor) against the upper
         "chest_drop": 3,     # px the chest and belly hang lower (front view clearance)
         "belly_tuck": 1.0,    # how much the belly line rises toward the groin
         "spike": 1.6,
         "wing": 1.12,
         "wing_open": 0.0,    # degrees the wing swings out about its root (front view membrane width)
         "wing_in": 0.5,      # 0..1: wrist and finger tips drawn in toward the sheet's front view (WING_IN); 1 = edge-on blades
         "neck_s": 1.0,       # 0..1: the neck centre line toward the sheet's S (NECK_S); 0 = step 40's straight column
         "tail": 1.25,
         "chest": 0.75,
         "scales": 1.5,       # big overlapping scales that follow the body (step 41): relief depth x 4 mm; 0 = old Voronoi skin
         "sc_size": 0.09,     # scale row length on the back and flanks (m)
         "sc_neck": 0.075,    # on the neck
         "sc_tail": 0.04,     # at the tail tip
         "sc_limb": 0.055,    # on the legs
         "sc_wing": 0.045,    # on the wing arms
         "p_sc_seam_dark": 0.8,   # big-scale seams toward the dark red
         "p_sc_tone": 1.0,    # one tone per scale at full strength
         "p_sc_dark": 0.35,   # the scaled hide a step darker (domes catch more light than flat tiles)
         "sc_sub": 1,         # midpoint subdivisions before the scales
         "trim": 0.0,        # outline trim: deepest shave (m) where the clay leaves the sheet's outline
         "trim_k": 0.14,
         # step 42: the head grafted from the step 35 sheet head (openblendeye/head_graft.py); 0 = the clay head
         "head_src": 1,
         "hg_k": 0.60,        # its scale against its own frame (fitted to the body sheet's head outline)
         "hg_pitch": 2.0,     # degrees nose down
         "hg_x": 134.0,       # where its eye goes on the side trace (px)
         "hg_y": 307.0, "hg_frill": 0.65, "hg_relief": 1.0, "hg_relief_snout": 0.35, "hg_eye_emit": 0.8, "neck_mane": 8, "mane_u0": 0.1, "mane_u1": 0.82, "mane_h": 0.38,
         "mane_side": 0.7, "mane_side_ang": 70.0, "mane_splay": 1.8, "mane_gap": 0.15, "back_rows": 0.75, "back_rows_out": 0.03, "back_rows_ang": 18.0, "back_rows_end": 0.65, "hg_spike_g": 0.16}

# ------------------------------------------------------------------ the trace (side view px, lat from front)
# torso stations: x, top y, bottom y, half width
TORSO = [(150, 388, 412, 18), (160, 381, 422, 24), (172, 376, 429, 29), (186, 373, 433, 32),
         (202, 372, 435, 34), (220, 375, 431, 32), (238, 378, 426, 30), (256, 380, 422, 29),
         (272, 381, 420, 29), (286, 381, 420, 30), (298, 383, 420, 29), (310, 388, 419, 23)]
TAILP = [(318, 394, 418, 19), (335, 401, 421, 14), (355, 408, 425, 11.5), (380, 416, 430, 9),
         (405, 424, 435, 7.5), (430, 432, 440, 6), (450, 439, 445, 4.6), (468, 444, 449, 3.2), (482, 446, 451, 2.2)]
NECK = [(158, 313), (160, 336), (164, 357), (172, 373), (188, 382)]
# the sheet's neck from the side: it rises up and BACK from the chest, then the head comes forward (an S).
# The step 37 trace ran straight up-forward from the root to the head, the "straight column" in the 3/4.
NECK_S = [(158, 313), (167, 333), (171, 350), (170, 365), (184, 380)]
NECK_RW = [13, 15, 17, 19, 22]
NECK_RH = [15, 19, 21, 22, 22]
LEGS = {  # shoulder/hip, elbow/knee, wrist/hock, ankle, toe tip: (x, y, lat)
    "FL": [(205, 398, 34), (222, 437, 38), (218, 465, 38), (216, 477, 40), (198, 486, 41)],
    "FR": [(195, 398, -34), (188, 437, -38), (181, 463, -38), (178, 477, -40), (161, 486, -41)],
    "HL": [(300, 400, 24), (300, 436, 25), (332, 460, 22), (328, 479, 21), (314, 487, 21)],
    "HR": [(288, 400, -24), (280, 437, -25), (293, 462, -22), (290, 479, -21), (275, 487, -21)],
}
# the sheet's front view: the wrist sits ~60 px out (not 84) and the outer tips at ~95 px, so the wing
# stands up beside the body instead of spreading flat (the "low, flat wings" in the 3/4 and front)
WING_IN = {"wrist": 62, "tips": [84, 92, 86, 50]}
WING = {"root": (215, 372, 18), "elbow": (272, 338, 46), "wrist": (250, 282, 84),
        "tips": [(353, 293, 96), (440, 378, 104), (372, 382, 92), (308, 386, 52)],
        "attach": (300, 384, 24)}
SPADE = (466, 495, 18)


# ------------------------------------------------------------------ the head (sculpted in clay)
def head_frame(K):
    """Where the head sits: its origin (skull centre) and frame (side, snout, up), and a scale."""
    O = W(152, 303)
    p = math.radians(K["head_pitch"])
    f = np.array((0.0, -math.cos(p), math.sin(p)))
    Fm = frame(f, (0, 0, 1.0))
    s = 1.03 * K["head"]
    return O, Fm, s


def head_clay(clay, K):
    O, Fm, s = head_frame(K)

    sn = K["snout"]

    hw = K["head_w"]

    def L(x, y, z):
        y = y if y < 0.1 else 0.1 + (y - 0.1) * sn
        return O + Fm @ (np.array((x * hw, y, z)) * s)

    def E(name, c, r, k=0.05, mode="add", fwd=(0, 1, 0), up=(0, 0, 1)):
        ax = Fm @ frame(np.asarray(fwd, float), np.asarray(up, float))
        r = np.asarray(r, float).copy()
        if c[1] > 0.1:
            r[1] *= sn
        r[0] *= hw
        clay.ellipsoid(name, L(*c), r * s, ax, k, mode)

    b = K["brow"]
    E("head", (0, -0.02, 0.02), (0.2, 0.2, 0.16), 0.1)
    E("head", (0, -0.14, 0.0), (0.16, 0.11, 0.14), 0.1)
    # a wedge, not a muzzle: it narrows and flattens toward the nose (the round tip read as a dog)
    for c, w, h in (((0, 0.18, -0.03), 0.15, 0.125), ((0, 0.32, -0.055), 0.12, 0.1),
                    ((0, 0.46, -0.075), 0.095, 0.08), ((0, 0.58, -0.085), 0.075, 0.065)):
        f = 0.82 if K["hard"] > 0 else 1.0     # with the wedge on, the round masses stay inside it
        E("snout", c, (w * f, 0.1, h * f), 0.07)
    E("snout", (0, 0.64, -0.075), (0.06, 0.06, 0.055), 0.04)
    E("throat", (0, 0.05, -0.2), (0.11, 0.2, 0.08), 0.1)
    if K["hard"] <= 0:
        E("snout", (0, 0.35, 0.05), (0.04, 0.24, 0.03), 0.05)             # nasal ridge
    for sd in (1, -1):
        x = sd
        E("snout", (0.038 * x, 0.645, -0.035), (0.022, 0.035, 0.018), 0.015)    # nostril rim
        clay.ball("nostril", L(0.042 * x, 0.67, -0.035), 0.013 * s, 0.01, "carve")
        E("snout", (0.075 * x, 0.35, -0.115), (0.06, 0.27, 0.05), 0.05, fwd=(0, 1, -0.08))  # upper lip
        clay.tube("jaw", [L(0.12 * x, -0.04, -0.12), L(0.085 * x, 0.30, -0.19), L(0.03 * x, 0.56, -0.17)],
                  np.array([0.065, 0.05, 0.04]) * s, k=0.06)
        if K["hard"] <= 0:                     # with hard planes on, a keel replaces the round cheek
            E("head", (0.165 * x, 0.08, -0.04), (0.065, 0.16, 0.06), 0.04)   # cheekbone
        E("head", (0.16 * x, -0.03, -0.11), (0.08, 0.12, 0.1), 0.05)      # jaw muscle
        # the angry brow: a hard ridge that overhangs the eye and runs down toward the nose
        if K["hard"] <= 0:                     # with hard planes on, a prism ledge replaces the round cone
            clay.cone("brow", L(0.17 * x, 0.04, 0.10), L(0.085 * x, 0.27, 0.05), 0.06 * s * b, 0.03 * s * b, k=0.025)
        clay.ball("socket", L(0.14 * x, 0.175, -0.01), 0.045 * s, 0.02, "carve")
        E("head", (0.14 * x, 0.175, -0.03), (0.03, 0.07, 0.02), 0.02)       # lower lid
        # the mouth line falls toward the hinge (a scowl); rising, it read as a smile
        E("mouth", (0.095 * x, 0.30, -0.15), (0.02, 0.32, 0.012), 0.015, "carve", fwd=(0, 1, 0.14))
    E("head", (0, 0.56, -0.18), (0.06, 0.06, 0.045), 0.05)                 # chin
    if K["hard"] > 0:
        hard_planes(clay, K, L, Fm, s, sn)


HEAD_LABELS = ("head", "snout", "jaw", "brow", "throat", "mouth", "nostril")


def hard_planes(clay, K, L, Fm, s, sn):
    """The bony planes of the sheet's head, built as convex blocks whose faces meet at real edges:
    a wedge snout (flat bridge, chamfers, flat sides, sloped nose), a brow ledge with a sharp front
    edge over each eye, a cheekbone keel from the eye to the hinge, a flat jaw floor. Smooth unions of
    ellipsoids alone gave a soft vinyl toy; flat cuts on round forms gave rings. Points and normals are
    in the head frame (x side, y toward the nose, z up); hard scales how far the blocks stand out."""
    hd = K["hard"]

    def N(p, n):
        n = np.asarray(n, float).copy()
        if p[1] > 0.1:
            n[1] /= sn                           # the snout is squashed along y: tilt normals to match
        n[0] /= K["head_w"]                      # and squeezed across by head_w
        return Fm @ n

    def B(name, planes, c, r, k=0.012):
        clay.polytope(name, [(L(*p), N(p, n)) for p, n in planes], L(*c), r * s * 1.3, 0.004 * s, k * s)

    o = 0.01 * (hd - 1.0)                       # hard > 1 pushes every face out a little
    # the snout: a wedge that narrows to the nose
    B("snout", [((0, 0.35, 0.05 + o), (0, 0.30, 0.95)),
                ((0.075, 0.35, 0.035 + o), (0.75, 0.12, 0.65)), ((-0.075, 0.35, 0.035 + o), (-0.75, 0.12, 0.65)),
                ((0.125 + o, 0.25, -0.05), (0.985, 0.15, -0.05)), ((-0.125 - o, 0.25, -0.05), (-0.985, 0.15, -0.05)),
                ((0.10, 0.35, -0.11), (0.70, 0.10, -0.70)), ((-0.10, 0.35, -0.11), (-0.70, 0.10, -0.70)),
                ((0, 0.35, -0.13), (0, 0.05, -1.0)),
                ((0, 0.66, -0.05), (0, 0.85, 0.50)),
                ((0, 0.15, 0.0), (0, -1.0, 0.0))], (0, 0.4, -0.04), 0.36)
    for x in (1, -1):
        # the brow ledge: a prism along the ridge from above the outer eye down toward the nose,
        # its sharp front edge overhanging the eye (the angry look comes from this edge, not a frown)
        M = (0.13 * x, 0.15, 0.088 + o)        # a point on the ridge edge, over the eye
        # the top face leans toward the middle, so the ledge runs high over the outer eye and dips to
        # the nose: the angry V of the sheet (leaning outward it read as a flat, calm shelf)
        B("brow", [(M, (-0.35 * x, 0.30, 0.89)),                      # top face, back into the skull
                   (M, (0.15 * x, 0.50, -0.85)),                      # front-under face, over the eye
                   ((0.13 * x, 0.115, 0.05), (0.0, -0.55, -0.83)),    # the back of the prism, in the skull
                   ((0.18 * x, 0.10, 0.10), (0.80 * x, 0.0, 0.60)),   # outer end, chamfered (a square corner read as an ear)
                   ((0.17 * x, 0.03, 0.12), (0.70 * x, -0.70, 0.0)),
                   ((0.085 * x, 0.27, 0.05), (-0.40 * x, 0.90, 0.0)),
                   ((0.07 * x, 0.15, 0.09), (-0.95 * x, 0.0, 0.30))], M, 0.2, 0.015)   # inner end
        # the cheekbone: a keel from under the eye back to the jaw hinge, an edge along its side
        B("head", [((0.17 * x, 0.06, -0.06), (0.60 * x, 0.10, 0.80)),
                   ((0.17 * x, 0.06, -0.085), (0.60 * x, 0.0, -0.80)),
                   ((0.0, 0.19, -0.07), (0.0, 1.0, 0.0)),
                   ((0.0, -0.08, -0.07), (0.0, -1.0, 0.0)),
                   ((0.10 * x, 0.06, -0.07), (-1.0 * x, 0.0, 0.0))], (0.17 * x, 0.06, -0.075), 0.16, 0.015)
    # the mouth: a hard lip line along the wedge's side, falling from the nose toward the hinge
    for x in ((1, -1) if K["lip"] > 0 else ()):
        clay.groove(L(0.082 * x, 0.58, -0.10), L(0.14 * x, 0.10, -0.13), 0.016 * s * K["lip"], 0.006 * s, only=HEAD_LABELS)
    # the nose: a flat top-front facet where the nostrils sit, not a ball
    clay.chisel(L(0, 0.63, -0.03), N((0, 0.63, -0.03), (0, 0.55, 0.83)), 0.14 * s, 0.006 * s, only=HEAD_LABELS)
    # the jaw floor: flat, rising toward the chin
    clay.chisel(L(0, 0.30, -0.205), N((0, 0.3, -0.205), (0, 0.12, -1.0)), 0.40 * s, 0.006 * s, only=HEAD_LABELS)


def head_parts(K):
    """Horns, eyes, teeth, crown and cheek spikes, in world space; name -> (V, F)."""
    O, Fm, s = head_frame(K)

    sn = K["snout"]

    hw = K["head_w"]

    def L(x, y, z):
        y = y if y < 0.1 else 0.1 + (y - 0.1) * sn
        return O + Fm @ (np.array((x * hw, y, z)) * s)
    out = {"Horns": [], "Eyes": [], "Pupils": [], "Teeth": [], "HeadSpikes": [], "Frills": []}
    hb, hl = K["horn_back"], K["horn_len"]
    for x in (1, -1):
        base = L(0.10 * x, -0.07, 0.12)
        # side: back and a little up; front: out, then the tip curls in (a crescent, as the sheet)
        ctrl = [L(0.17 * x, -0.07 - 0.18 * hb, 0.12 + 0.22 * hl),
                L(0.22 * x, -0.07 - 0.36 * hb, 0.12 + 0.42 * hl),
                L(0.15 * x, -0.07 - 0.46 * hb, 0.12 + 0.62 * hl)]
        out["Horns"].append(PT.horn(base, ctrl, 0.068 * s, ring_amp=0.05))
        c = L(0.125 * x, 0.175, -0.008)
        V, F = PT.sphere(np.zeros(3), 1.0, 16)
        A = np.stack([Fm[:, 0], Fm[:, 1], Fm[:, 2]], 1)
        out["Eyes"].append((c + (V * np.array((0.028, 0.037, 0.019)) * s) @ A.T, F))   # almond, not a ball
        # a slit pupil: a thin flattened ball just in front of the eye surface
        ex = Fm @ np.array((x, 0.25, 0.0))
        ex /= np.linalg.norm(ex)
        V, F = PT.sphere(np.zeros(3), 1.0, 16)
        A = np.stack([ex, Fm[:, 1], Fm[:, 2]], 1)
        V = V * np.array((0.004, 0.006, 0.017)) * s
        out["Pupils"].append((c + ex * 0.024 * s + V @ A.T, F))
        # teeth: upper row down, a fang near the front, a few lower teeth up
        for i, y in enumerate(np.linspace(0.12, 0.56, 9)):
            ln = (0.03 + 0.02 * (i % 2)) * s
            if i == 7:
                ln = 0.085 * s
            base = L(0.09 * x * (1 - 0.5 * (y - 0.12)), y, -0.145 - 0.02 * y)
            out["Teeth"].append(PT.claw(base, Fm @ np.array((0, 0.15, -1.0)), 0.012 * s, ln, curl=-0.1))
        for y in (0.3, 0.42, 0.52):
            base = L(0.07 * x, y, -0.19)
            out["Teeth"].append(PT.claw(base, Fm @ np.array((0, 0.1, 1.0)), 0.01 * s, 0.035 * s, curl=-0.1))
        # cheek frills: blades fanning back and out from the jaw hinge and cheek
        rows = ((0.02, 0.24), (-0.06, 0.30), (-0.14, 0.27), (-0.22, 0.2))
        if K["frill_jag"] > 0:
            # the sheet's look: a ragged fringe of short spikes hugging the cheek and the jaw line,
            # pointing out and down (long radial blades read as a lion's mane / a sunburst)
            for j, (y, z, ln) in enumerate(((0.12, -0.08, 0.09), (0.05, -0.05, 0.13), (-0.01, -0.02, 0.15),
                                            (-0.05, -0.09, 0.16), (-0.06, -0.16, 0.14), (0.02, -0.19, 0.12),
                                            (0.1, -0.2, 0.1), (0.18, -0.2, 0.08))):
                base = L(0.165 * x, y, z)
                d = Fm @ np.array((1.0 * x, -0.45, -0.35 - 0.25 * (z < -0.12)))
                out["Frills"].append(PT.spike(base, d, ln * s * K["frill_jag"], 0.045 * s, 0.012 * s,
                                              along=Fm @ np.array((0, 0, 1.0)), curve=0.15))
            rows = ()
        for j, (z, ln) in enumerate(rows):
            base = L(0.16 * x, -0.02 - 0.02 * j, z)
            d = Fm @ np.array((K["frill_out"] * x, -1.0, 0.25 - 0.18 * j))
            out["Frills"].append(PT.spike(base, d, ln * s * K["spike"] * K["frill_len"], 0.06 * s, 0.014 * s,
                                          along=Fm @ np.array((0, 0, 1.0)), curve=0.2))
        # spikes behind the brow, up and back
        for j, (y, z) in enumerate(((-0.02, 0.14), (-0.12, 0.12))):
            base = L(0.12 * x, y, z)
            d = Fm @ np.array((0.3 * x, -0.8, 0.7))
            out["Frills"].append(PT.spike(base, d, (0.2 - 0.04 * j) * s * K["spike"], 0.05 * s, 0.013 * s,
                                          along=Fm @ np.array((0, -1.0, 0)), curve=0.25))
    # crown: a row of blades on the skull's midline, leaning back
    for j, (y, z, h) in enumerate(((0.06, 0.17, 0.12), (-0.05, 0.18, 0.2), (-0.16, 0.14, 0.24))):
        base = L(0, y, z)
        d = Fm @ np.array((0, -0.6, 1.0))
        out["HeadSpikes"].append(PT.spike(base, d, h * s * K["spike"], 0.08 * s, 0.018 * s,
                                          along=Fm @ np.array((0, -1.0, 0)), curve=0.3))
    return out


# ------------------------------------------------------------------ the body
CHAINS = {}   # limb label prefix -> (bone chain points, reference direction), filled by body_clay


def body_clay(clay, K):
    bw, bt = K["body"], K["belly_tuck"]
    C = []
    for x, top, bot, lat in TORSO:
        # the belly line rises toward the groin (behind the chest): tuck lifts the bottom there
        tuck = max(0.0, min(1.0, (x - 215) / 70.0)) * (1 - max(0.0, (x - 290) / 20.0)) * 6 * (bt - 1)
        bot = bot - tuck
        drop = K["chest_drop"] * max(0.0, 1 - abs(x - 190) / 90.0)
        bot = bot + drop
        C.append((x, top, bot, lat))
    # the cross-section is a V (an egg, point down), not a barrel: a wide upper row carries the
    # shoulders and back, a narrower lower row the ribcage floor and breastbone. One row of round
    # stations made the widest point the belly, the pot-belly look in the front view.
    for row, (c0, hh, ww) in enumerate(((0.4, 0.42, 1.0), (0.66, 0.36, K["belly_w"]))):
        cen, hw, hl_ = [], [], []
        for x, top, bot, lat in C:
            w = ww if row == 0 else ww + 0.15 * max(0.0, min(1.0, (x - 230) / 60.0))
            cen.append(W(x, top + c0 * (bot - top)))
            hl_.append(hh * (bot - top) * SB * bw)
            rump = 1 - (1 - K["rump_w"]) * max(0.0, min(1.0, (x - 240) / 40.0))
            hw.append(lat * SB * K["body_w"] * w * 0.95 * rump)
        Lh = [0.12] + [None] * (len(cen) - 1)
        Ls = [max(np.linalg.norm(cen[1] - cen[0]) * 0.9, 0.12)] + [
            max(np.linalg.norm(cen[min(i + 1, len(cen) - 1)] - cen[i - 1]) / 2 * 1.1, min(hw[i], hl_[i]))
            for i in range(1, len(cen))]
        Ls[0] = min(Ls[0], 0.14)
        clay.stations("torso", cen, np.array(hw), np.array(hl_), half_l=np.array(Ls), k=0.16)
    # chest: the deep keel under the neck, and the two pectorals
    cs = K["chest"]
    # a keel, not a ball: upright, narrower front to back (the overlay showed a low forward bulge)
    clay.ellipsoid("chest", W(172, 394), (0.4 * bw * cs, 0.26 * cs, 0.33 * cs), frame((0, -0.55, 1.0)), 0.14)
    pm = min(K["muscle"], 1.3)
    # the breastbone: narrow and deep, it hangs between the front legs (front view clearance)
    clay.stations("chest", [W(168, 410), W(184, 424), W(204, 430), W(226, 428)],
                  np.array((0.16, 0.2, 0.2, 0.16)), np.array((0.2, 0.22, 0.2, 0.17)), k=0.12)
    for sd in (1, -1):
        clay.ellipsoid("keel", W(170, 432, 30 * sd), (0.15, 0.34, 0.13), frame((0, -1, 0.4)), 0.1, "carve")
    for sd in (1, -1):
        clay.ellipsoid("chest", W(180, 410, 14 * sd), (0.16 * pm, 0.18, 0.17 * pm),
                       frame((0.3 * sd, -1, -0.5)), 0.05)
        # the ribcage side and the flank above the belly
        clay.ellipsoid("torso", W(235, 400, 20 * sd), (0.16, 0.5, 0.33), frame((0, 1, 0.08)), 0.1)
        clay.ellipsoid("torso", W(280, 395, 18 * sd * K["rump_w"]), (0.14, 0.3, 0.28), None, 0.1)
    # neck
    pts = [W(x, y) for x, y in neck_line(K)]
    O, Fm, s = head_frame(K)
    pts[0] = O + Fm @ (np.array((0, -0.12, -0.1)) * s)
    nk = K["neck"]
    nb = 1 + (K["neck_base"] - 1) * np.linspace(0, 1, len(pts)) ** 1.5   # root heavy, head end as traced
    AN.neck(clay, "neck", pts, np.array(NECK_RW) * SB * nk * nb, np.array(NECK_RH) * SB * nk * nb, k=0.12)
    # tail
    tp = [W(x, (t + b) / 2) for x, t, b, _ in TAILP]
    trw = [l * SB * K["tail"] for *_, l in TAILP]
    trh = [(b - t) / 2 * SB * K["tail"] for _, t, b, _ in TAILP]
    trh = [max(h, w * 0.9) for h, w in zip(trh, trw)]
    AN.tail(clay, "tail", [W(300, 395)] + tp, [0.4] + trw, [0.3] + trh, k=0.08)
    # legs
    claws = []
    AN.SPURS.clear()
    AN.MELT = K["melt"]
    for nm, J in LEGS.items():
        f = K["hind_in"] if nm.startswith("H") else 1.0
        side = 1 if nm.endswith("L") else -1
        J = [list(j) for j in J]
        J[1][2] += side * K["elbow_out"]          # the elbow or knee out from the body
        if nm.startswith("F"):                    # front feet in under the chest (elbows out, feet in)
            for i in (2, 3, 4):
                J[i][2] *= K["feet_in"]
        P = [W(j[0], j[1], j[2] * f) for j in J]
        CHAINS[nm] = (P, (side, 0.0, 0.0))        # bone chain for the scale flow (seam on the inner side)
        kit = dict(heavy=K["leg_heavy"], knots=K["leg_knots"], tendons=K["tendons"], spur=K["spur"],
                   toe_len=K["toe_len"], knuckles=bool(K["knuckles"]), taper=K["leg_taper"])
        if nm.startswith("F"):
            claws += AN.foreleg(clay, nm, *P, side=side, s=K["leg"], mass=K["muscle"], bone=K["bone"], **kit)
        else:
            claws += AN.hindleg(clay, nm, *P, side=side, s=1.05 * K["leg"], mass=K["muscle"], bone=K["bone"],
                                slim=K["hip_slim"], **kit)
    # wing arms
    wrists = {}
    for sd, nm in ((1, "WL"), (-1, "WR")):
        r, e, w = (W(*q[:2], q[2] * sd) for q in wing_pts(K)[:3])
        e, w = (wing_open(q, r, sd, K["wing_open"]) for q in (e, w))
        wrists[nm] = AN.wing_arm(clay, nm, r, e, w, side=sd, s=K["wing"])
        CHAINS[nm] = ([r, e, w], (0.0, 0.0, 1.0))
    return claws, wrists


def neck_mane(clay, K):
    """The sheet's neck mane: a row of broad dark-tipped plates down the back of the neck, with a smaller
    row either side that stands out past the neck's outline (it is what makes the neck read wide and
    fierce from the front). Placed on the neck's own oval stations (the trace), not by marching from
    the spine, which ran through the withers."""
    pts = [W(x, y) for x, y in neck_line(K)]
    O, Fm, s_ = head_frame(K)
    pts[0] = O + Fm @ (np.array((0, -0.12, -0.1)) * s_)
    C = catmull(pts, 60)
    nk = K["neck"]
    nb = 1 + (K["neck_base"] - 1) * np.linspace(0, 1, len(pts)) ** 1.5
    tp = np.linspace(0, 1, len(pts))
    tc = np.linspace(0, 1, len(C))
    RW = np.interp(tc, tp, np.array(NECK_RW) * SB * nk * nb)
    RH = np.interp(tc, tp, np.array(NECK_RH) * SB * nk * nb)
    out = []
    nm = int(K["neck_mane"])
    for j, u in enumerate(np.linspace(K["mane_u0"], K["mane_u1"], nm)):
        i = min(max(int(round(u * (len(C) - 1))), 1), len(C) - 2)
        t = C[i + 1] - C[i - 1]
        t /= np.linalg.norm(t)
        nrm = np.array((0.0, t[2], -t[1]))
        if nrm @ np.array((0.0, 1.0, 0.6)) < 0:
            nrm = -nrm
        g = j / max(nm - 1, 1)
        h = K["mane_h"] * (0.8 + 0.35 * g)               # growing toward the withers
        sweep = _u3(nrm + np.array((0.0, 0.55, 0.25)))     # back and a little up, as the sheet draws them
        for side, ang, hs in ((0, 0.0, 1.0), (1, K["mane_side_ang"], K["mane_side"]), (-1, K["mane_side_ang"], K["mane_side"])):
            if side and hs <= 0:
                continue
            a = math.radians(ang)
            dirn = nrm * math.cos(a) + np.array((side, 0.0, 0.0)) * math.sin(a)
            r = 1.0 / math.sqrt((math.cos(a) / RH[i]) ** 2 + (math.sin(a) / RW[i]) ** 2)
            base = surface_along(clay, C[i] + dirn * r * 0.5, dirn, max_len=r * 1.5) - dirn * 0.025
            d = _u3(sweep * math.cos(a) + np.array((side, 0.0, 0.0)) * math.sin(a) * K["mane_splay"])
            hh = h * hs * (1.0 - 0.15 * (j % 2) * (side != 0))   # side plates alternate a little
            out.append(PT.spike(base, d, hh, max(0.05, hh * 0.55), 0.018 + 0.035 * hh, along=t, curve=0.35))
    return out


def _u3(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def surface_along(clay, start, direction, max_len=1.5):
    """March from a point inside the clay along a direction until the skin; returns the skin point."""
    d = np.asarray(direction, float)
    d /= np.linalg.norm(d)
    p = np.asarray(start, float)
    step = clay.h * 0.5
    for i in range(int(max_len / step)):
        q = p + d * step * i
        idx = np.round((q - clay.lo) / clay.h).astype(int)
        if np.any(idx < 0) or np.any(idx >= clay.n):
            return q
        if clay.d[tuple(idx)] > 0 and i > 0:
            return q
    return p + d * max_len


def body_parts(clay, K, claws, spine):
    out = {"Claws": [], "Spikes": [], "Fingers": [], "Membrane": [], "Spade": [], "ThumbClaws": []}
    for base, d, ln, r in AN.SPURS:          # leg spurs: blades with the crest's dark tips
        out["Spikes"].append(PT.spike(base, d, ln, r * 1.6, r * 0.6, along=(0, 1.0, 0), curve=0.3))
    for tip, d, r in claws:
        out["Claws"].append(PT.claw(tip, d, r * 1.1 * K["claw"] ** 0.5, r * 3.4 * K["claw"], curl=0.55))
    # dorsal spikes: the neck crest, big plates at the withers, then down the back and the tail
    sp = K["spike"]
    S, T = spine
    n = len(S)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))]
    total = s[-1]
    stations = np.linspace(0.06, 0.985, int(K["spike_n"]))
    # where the neck meets the withers on the spine: the step 41 crest marched from the neck's centre
    # "up and back" through the withers and buried its neck spikes in the shoulders; the neck mane below
    # puts the neck's spikes on the neck itself, so the crest starts behind it
    s_neck = s[int(np.argmin(np.linalg.norm(S - W(*neck_line(K)[-1]), axis=1)))] if K["neck_mane"] > 0 else 0.0
    for f in stations:
        i = int(np.searchsorted(s, f * total))
        i = min(max(i, 1), n - 2)
        if s[i] < s_neck + K["mane_gap"]:
            continue
        t = S[i + 1] - S[i - 1]
        t /= np.linalg.norm(t)
        # dorsal: "up and a little back" made square to the spine. A 90 degree turn of the tangent
        # flips wherever the spine doubles back in the S neck, and grew spikes out of the chest
        up = np.array((0.0, 0.35, 1.0))
        dors = up - t * np.dot(up, t)
        dors /= np.linalg.norm(dors)
        base = surface_along(clay, S[i], dors) - dors * 0.02
        # heights: big on the neck and withers, small under the wing, tapering down the tail
        # the sheet's crest is a saw: tall on the neck and withers, still clear down the back and tail
        if f < 0.18:
            h = 0.42 - 0.6 * (0.18 - f)
        elif f < 0.27:
            h = 0.5
        elif f < 0.45:
            h = 0.38
        else:
            h = 0.65 * (0.34 * (1 - (f - 0.45) / 0.75) + 0.1)   # the tail saw: the overlay put ours above the sheet's
        d = dors * 0.8 + t * 0.6
        out["Spikes"].append(PT.spike(base, d, h * sp, max(0.05, h * 0.45), 0.02 + 0.03 * h,
                                      along=t, curve=0.3))
        # a smaller spike either side of the crest down the back (the sheet's ridge reads broad, not a
        # single saw), from the withers to the tail's root
        if K["back_rows"] > 0 and f < K["back_rows_end"]:
            for sd in (1, -1):
                ds = dors * math.cos(math.radians(K["back_rows_ang"])) + np.array((sd, 0.0, 0.0)) * math.sin(math.radians(K["back_rows_ang"]))
                ds -= t * np.dot(ds, t)
                ds /= np.linalg.norm(ds)
                bs = surface_along(clay, S[i], ds) + ds * K["back_rows_out"]
                hs = h * K["back_rows"]
                out["Spikes"].append(PT.spike(bs, ds * 0.8 + t * 0.6, hs * sp, max(0.04, hs * 0.5),
                                              0.016 + 0.03 * hs, along=t, curve=0.3))
    if K["neck_mane"] > 0:
        out["Spikes"] += neck_mane(clay, K)
    # wings: fingers from the wrist, a fan of membrane panels between them, a Coons patch to the flank
    for sd in (1, -1):
        rt_, el_, wr_, tips_, at_ = wing_pts(K)
        wr = W(*wr_[:2], wr_[2] * sd)
        el = W(*el_[:2], el_[2] * sd)
        rt = W(*rt_[:2], rt_[2] * sd)
        at = W(*at_[:2], at_[2] * sd)
        tips = [W(x, y, l * sd) for x, y, l in tips_]
        wr, el = (wing_open(q, rt, sd, K["wing_open"]) for q in (wr, el))
        tips = [wing_open(t, rt, sd, K["wing_open"]) for t in tips]
        tips = [wr + (t - wr) * K["wing"] for t in tips]
        for i, t in enumerate(tips):
            mid = wr + (t - wr) * 0.5 + np.array((0, 0, 0.04))
            C = catmull([wr, mid, t], 30)
            R = np.linspace((0.035 - 0.004 * i) * K["finger_r"], 0.007 * K["finger_r"], len(C))
            out["Fingers"].append(PT.tube(C, R, 8))
        # the thumb hook on the wrist (the sheet's claw at the top of the wing)
        out["ThumbClaws"].append(PT.claw(wr + np.array((0, -0.02, 0.04)), (0.15 * sd, -0.5, 1.0), 0.03, 0.16,
                                         curl=0.6))
        # panels between fingers: a fan from the wrist to a scalloped free edge
        for a, b in zip(tips[:-1], tips[1:]):
            def fan(u, v, a=a, b=b):
                e = a + (b - a) * u
                e = e + (wr - e) * K["scallop"] * math.sin(math.pi * u)   # the scallop
                p = wr + (e - wr) * v
                nrm = np.cross(a - wr, b - wr)
                nrm /= np.linalg.norm(nrm)
                nrm = nrm if nrm[2] < 0 else -nrm           # skin sags down between its bones
                span = np.linalg.norm(b - a)
                bag = K["sag"] * span * math.sin(math.pi * u) * math.sin(math.pi * v) ** 1.5
                # tension lines: a shallow ripple that runs from the wrist out between the bones
                rip = 0.012 * math.sin(3 * math.pi * u) * v * K["sag"] / 0.12
                return p + nrm * (bag + rip)
            out["Membrane"].append(PT.patch(fan, 18, 18))
        # the last panel: arm (root-elbow-wrist), the last finger, the scalloped edge to the flank,
        # and the flank line back to the root
        arm = PT.polyline([rt, el, wr])
        fin = PT.polyline([wr, tips[-1]])
        flank = PT.polyline([rt, (rt + at) / 2 + np.array((0, 0, 0.03)), at])

        def edge(u, at=at, t=tips[-1]):
            p = at + (t - at) * u
            return p + (wr - p) * K["scallop"] * 0.75 * math.sin(math.pi * u)
        f0 = PT.coons(arm, edge, flank, fin)
        nrm = np.cross(el - rt, tips[-1] - wr)
        nrm /= np.linalg.norm(nrm)
        nrm = nrm if nrm[2] < 0 else -nrm
        span = np.linalg.norm(tips[-1] - at)

        def f(u, v, f0=f0, nrm=nrm, span=span):
            return f0(u, v) + nrm * K["sag"] * 0.7 * span * math.sin(math.pi * u) * math.sin(math.pi * v)
        out["Membrane"].append(PT.patch(f, 24, 18))
    # spade: an arrowhead plate (flat, wide) and a smaller upright fin, both on the tail tip
    x0, x1, hw = SPADE
    tipz = S[-1][2]
    a, bpt = np.array((0, (x0 - 200) * SB, tipz)), np.array((0, (x1 - 200) * SB, tipz - 0.05))
    for plane, w in (((1, 0, 0), hw * SB), ((0, 0, 1), hw * SB * 0.7)):
        pl = np.asarray(plane, float)

        def leaf(u, v, a=a, b=bpt, pl=pl, w=w):
            # u along the spade, v across from -1 to 1
            p = a + (b - a) * u
            half = w * (math.sin(math.pi * min(u / 0.55, 1.0) * 0.5) if u < 0.55 else (1 - u) / 0.45)
            return p + pl * half * (2 * v - 1)
        V, F, _ = PT.patch(leaf, 20, 8)
        out["Spade"].append((V, F))
    return out


# ------------------------------------------------------------------ paint attributes from the clay
def paint_attrs(V, F, lab_names, spine):
    """Per-vertex: cavity (concave = 1, convex = 0), belly (ventral plate zone), seg (arc length
    along the spine for the plates), u (around the spine) and part masks."""
    n = len(V)
    # vertex normals
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for i in range(3):
        np.add.at(N, F[:, i], fn)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    # neighbour mean (umbrella) at several scales: concave where the mean lies outside along the normal
    import scipy.sparse as sp
    rows = np.r_[F[:, 0], F[:, 1], F[:, 2], F[:, 1], F[:, 2], F[:, 0]]
    cols = np.r_[F[:, 1], F[:, 2], F[:, 0], F[:, 0], F[:, 1], F[:, 2]]
    A = sp.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n))
    A.data[:] = 1
    deg = np.asarray(A.sum(1)).ravel()
    Dinv = sp.diags(1 / np.maximum(deg, 1))
    M = Dinv @ A
    P = V.copy()
    for _ in range(12 * SUB_F):
        P = M @ P
    cav = np.einsum("ij,ij->i", P - V, N)          # + : the neighbourhood sits outside: a crease
    cav = cav / (np.percentile(np.abs(cav), 95) + 1e-9)
    # spine: nearest sample along the centre curve (neck + torso + tail)
    S, T = spine
    from scipy.spatial import cKDTree
    tr = cKDTree(S)
    dist, j = tr.query(V)
    ss = np.r_[0, np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))]
    t = T[j]
    # continuous arc length: the nearest sample plus the offset along the tangent, then a little
    # smoothing over the skin (a sample index alone left 2.5 cm stairs on the plate edges)
    seg = ss[j] + np.einsum("ij,ij->i", V - S[j], t)
    for _ in range(4 * SUB_F):
        seg = M @ seg
    # ventral: "down and a little forward" made square to the spine (a 90 degree turn of the tangent
    # flips where the S neck doubles back)
    dn = np.array((0.0, -0.35, -1.0))
    ventral = dn[None, :] - t * (t @ dn)[:, None]
    ventral /= np.maximum(np.linalg.norm(ventral, axis=1, keepdims=True), 1e-9)
    side = np.cross(ventral, t)
    rel = V - S[j]
    rel -= t * np.einsum("ij,ij->i", rel, t)[:, None]
    rel /= np.maximum(np.linalg.norm(rel, axis=1, keepdims=True), 1e-9)
    cosv = np.einsum("ij,ij->i", rel, ventral)
    around = np.einsum("ij,ij->i", rel, side)
    trunk = np.isin(lab_names, ["neck", "neck_scm", "torso", "chest", "tail", "throat"])
    belly = np.clip((cosv - 0.8) / 0.1, 0, 1) * trunk
    # on the deep chest and belly the plates are a strip of fixed width, not an angle: seen from a
    # spine point far behind, an angle covers the whole front of the chest (the round orange lamp)
    lat = np.abs(np.einsum("ij,ij->i", V - S[j], side))
    deep = np.isin(lab_names, K_DEEP)
    strip = np.clip((cosv - 0.25) / 0.1, 0, 1) * np.clip((K_BELLY_W - lat) / 0.04, 0, 1)
    belly = np.where(deep, strip, belly)
    # the plates follow the belly's own line, not the spine: on the deep chest every point is nearest
    # the same few neck-root samples, so a spine arc length stayed flat there and the chest was a smooth
    # orange ball. The ventral line runs down the throat, round the chest and along the belly and tail.
    seg = np.where(belly > 0.01, profile_arc(V, F), seg) if K_VENTRAL else seg
    import os
    if os.environ.get("OBE_DEBUG_BELLY"):
        u, c = np.unique(np.asarray(lab_names)[belly > 0.5], return_counts=True)
        print("BELLY", dict(zip(u, c)), "lat p50/p90", np.percentile(lat[belly > 0.5], [50, 90]),
              "x range", np.percentile(V[belly > 0.5, 0], [2, 98]))
    return {"cavity": cav, "belly": belly, "seg": seg, "around": around, "nz": N[:, 2]}


SUB_F = 1     # 4 ** subdivisions: neighbour-average rounds scale with the mesh density (same radius in metres)
K_BELLY_W = 0.2   # half-width of the belly plate strip on chest and belly (m)
K_DEEP = ["torso", "chest"]   # trunk parts whose plates are a strip of fixed width, not an angle
K_VENTRAL = True  # belly plates spaced along the ventral line (False: along the spine, as before step 40)


def profile_arc(V, F, plane_x=0.0):
    """Arc length along the body's centre profile for every vertex. The mesh is cut by the plane
    x = plane_x (the midline, side view); the longest loop of the cut is the profile (back, tail,
    belly, chest, throat). Each vertex, seen from the side, takes the arc length of its nearest point
    on that loop. On a deep chest this runs straight down the front, so plates come out as bands
    across it. Any creature that is symmetric about x = 0 gets it."""
    from scipy.spatial import cKDTree
    s = V[:, 0] - plane_x
    sf = s[F]
    cut = (sf.min(1) < 0) & (sf.max(1) > 0)
    segs, keys = [], []
    for tri in F[cut]:
        pts, ks = [], []
        for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            if (s[a] < 0) != (s[b] < 0):
                t = s[a] / (s[a] - s[b])
                pts.append(V[a] + t * (V[b] - V[a]))
                ks.append((min(a, b), max(a, b)))
        if len(pts) == 2:
            segs.append(pts)
            keys.append(ks)
    # chain the segments into loops through their shared mesh edges
    at = {}
    for i, ks in enumerate(keys):
        for k in ks:
            at.setdefault(k, []).append(i)
    used = np.zeros(len(segs), bool)
    loops = []
    for i0 in range(len(segs)):
        if used[i0]:
            continue
        used[i0] = True
        loop = [segs[i0][0], segs[i0][1]]
        k = keys[i0][1]
        while True:
            nxt = [j for j in at.get(k, []) if not used[j]]
            if not nxt:
                break
            j = nxt[0]
            used[j] = True
            if keys[j][0] == k:
                loop.append(segs[j][1])
                k = keys[j][1]
            else:
                loop.append(segs[j][0])
                k = keys[j][0]
        loops.append(np.array(loop))
    L = max(loops, key=len)[:, 1:]                       # (y, z) of the longest loop
    top = int(np.argmax(L[:, 1]))                        # start on the back, so the belly is mid-loop
    L = np.roll(L, -top, axis=0)
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))]
    _, k = cKDTree(L).query(V[:, 1:])
    return arc[k]


def ventral_arc(V, S, T, dn, M, radius=0.05):
    """Arc length along the ventral line for every vertex. For each spine sample a ray goes out
    "down and a little forward" (square to the spine); the farthest skin point near that ray is
    where the belly line crosses it. Those points, smoothed, make the line; each vertex takes the
    arc length of its nearest point on it, plus its offset along the line. Works for any creature
    with a spine curve."""
    from scipy.spatial import cKDTree
    Q = []
    for s0, t0 in zip(S, T):
        v = dn - t0 * (t0 @ dn)
        nv = np.linalg.norm(v)
        if nv < 1e-6:
            continue
        v /= nv
        r = V - s0
        along = r @ v
        perp = np.linalg.norm(r - np.outer(along, v), axis=1)
        ok = (perp < radius) & (along > 0)
        if ok.sum() == 0:
            continue
        Q.append(s0 + v * along[ok].max())
    Q = np.array(Q)
    for _ in range(10):                    # smooth the line (ends kept): a raw line wobbled the plate edges
        Q[1:-1] = (Q[:-2] + 2 * Q[1:-1] + Q[2:]) / 4
    # drop back-steps: a point closer to the previous one than to the next went the wrong way
    keep = [0]
    for i in range(1, len(Q)):
        if np.linalg.norm(Q[i] - Q[keep[-1]]) > 0.01:
            keep.append(i)
    Q = Q[keep]
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
    tq = np.gradient(Q, axis=0)
    tq /= np.maximum(np.linalg.norm(tq, axis=1, keepdims=True), 1e-9)
    _, k = cKDTree(Q).query(V)
    sv = arc[k] + np.einsum("ij,ij->i", V - Q[k], tq[k])
    for _ in range(12):
        sv = M @ sv
    return sv


def neck_line(K):
    a = K["neck_s"]
    return [((1 - a) * x0 + a * x1, (1 - a) * y0 + a * y1) for (x0, y0), (x1, y1) in zip(NECK, NECK_S)]


def wing_pts(K):
    """The wing's trace with wing_in applied: (root, elbow, wrist, tips, attach) as (x, y, lat)."""
    a = K["wing_in"]
    wr = WING["wrist"]
    wr = (wr[0], wr[1], (1 - a) * wr[2] + a * WING_IN["wrist"])
    tips = [(x, y, (1 - a) * l + a * li) for (x, y, l), li in zip(WING["tips"], WING_IN["tips"])]
    return WING["root"], WING["elbow"], wr, tips, WING["attach"]


def spine_curve(K):
    O, Fm, s = head_frame(K)
    pts = [O + Fm @ (np.array((0, -0.12, -0.1)) * s)] + [W(x, y) for x, y in neck_line(K)[1:]]
    # the torso stations that lie behind the neck root (the front ones sit under the neck, and taking
    # them made the curve double back toward the head: crest spikes grew out of the chest)
    pts += [W(x, (t + b) / 2) for x, t, b, _ in TORSO if x > NECK[-1][0] + 8]
    pts += [W(x, (t + b) / 2) for x, t, b, _ in TAILP]
    C = catmull(pts, 400)
    T = np.gradient(C, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    return C, T


# ------------------------------------------------------------------ Blender
def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


PAL = {"shadow": srgb("#5a0603"), "mid": srgb("#b41a0c"), "lit": srgb("#e8461a"), "dark": srgb("#2a0201"),
       "belly": srgb("#f28a3c"), "belly_dark": srgb("#b0461c"), "horn": srgb("#6e4a32"),
       "horn_tip": srgb("#cdb59a"), "claw": srgb("#2a201c"), "teeth": srgb("#eee0cc"),
       "eye": srgb("#ffb020"), "membrane": srgb("#d63c1c"), "membrane_edge": srgb("#f07a34"),
       "spike_tip": srgb("#3a0a05")}


def build_blender(K, out_blend):
    import bpy
    from openblendeye.clay import to_blender
    from openblendeye import clay_paint as CP
    for _k in list(CP.P):          # any shader setting as a p_ knob (p_scale, p_mott, ...)
        if "p_" + _k in K: CP.P[_k] = K["p_" + _k]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    coll = sc.collection
    clay = Clay(lo=(-1.9, -1.9, -0.05), hi=(1.9, 4.95, 3.3), voxel=K["voxel"])
    G = None
    if K["head_src"]:
        G = graft(K)
        print("GRAFT skull voxels", G.add_to_clay(clay, "Head_Skull", "head", k=0.012))
        print("GRAFT jaw voxels", G.add_to_clay(clay, "Head_Jaw", "jaw", k=0.008))
    else:
        head_clay(clay, K)
    claws, wrists = body_clay(clay, K)
    if K["trim"] > 0:
        from openblendeye import sheet_outline as SO
        m = SO.mask(SHEET)
        sds = [SO.sdf(m, 1200, 1800, SB), SO.sdf(m, 0, 600, SB)]

        def proj(i, P):
            col = P[:, 1] / SB + 200 if i == 0 else 300 + P[:, 0] / SB
            return np.c_[489 - P[:, 2] / SB, col]
        print("TRIM moved", clay.outline_trim(sds, proj, k=K["trim_k"], margin=0.02, depth=K["trim"]))
    if K["seams"] > 0:
        # the creases between muscle masses (legs, shoulders, wing arm, neck to chest)
        musc = [nm for nm in clay.names if nm[:2] in ("FL", "FR", "HL", "HR", "WL", "WR")
                and not nm.endswith(("toe", "wrist", "hock", "shin", "elbow", "spur", "tend"))
                and "_knot" not in nm] + ["torso", "chest", "neck", "neck_scm"]
        # knots stay out of the creases: a crease ring around a small knot read as a hole in the thigh
        # joints and lower legs stay smooth: creases there read as the segments of a toy
        def limb(nm):
            return nm[:2] if nm[:2] in ("FL", "FR", "HL", "HR", "WL", "WR") else None

        def pairs(a, b):
            # muscles of one limb crease against each other and against the body; the body's own
            # masses (torso, chest, neck) stay melted, or a line ran across the chest
            la, lb = limb(a), limb(b)
            return (K["seam_in"] > 0 and la is not None and la == lb) or (la is None) != (lb is None)
        print("SEAMS moved", clay.seams(musc, depth=0.016 * K["seams"], width=0.07, pairs=pairs))
    V, F, lab = clay.mesh()
    names = np.array(clay.names)[lab]
    if K["sculpt"] > 0:
        # the sculpt pass: each limb muscle full in its belly, pinched at its ends, fibre grooves along it
        from openblendeye.sculpt import muscle_pass
        musc = [nm for nm in clay.names if nm[:2] in ("FL", "FR", "HL", "HR", "WL", "WR")
                and nm.endswith(("_bic", "_tri", "_delt", "_fore", "_flex", "_quad", "_ham", "_glute",
                                 "_calf", "_scap", "_flight", "_ext", "_quad2"))]
        # knots stay out: their fibre grooves met at the ends of so small a mass and dug pits
        V = muscle_pass(V, F, names, musc, fibres=int(K["fibres"]), depth=0.006 * K["fibre_d"],
                        bulge=0.012 * K["sculpt"])
    if K["fill"] > 0:
        # the Fill brush on the limbs, kept off their creases with the body: pockets where blocked
        # masses meet over a thinner bone (holes in the hind thigh) rise to the skin around them
        from openblendeye.sculpt import fill_pass, smooth_field
        lim = np.array([nm[:2] in ("FL", "FR", "HL", "HR") and not nm.endswith(("toe", "claw"))
                        for nm in names], float)
        # only the torso crease is kept: the hip pockets against the tail root were holes too
        trunk = np.isin(names, ["torso", "chest"]).astype(float)
        body_near = smooth_field(trunk, F, iters=12) > 0.02
        lim = np.maximum(lim, np.isin(names, ["tail"]) * (smooth_field(lim, F, iters=12) > 0.05))
        V = fill_pass(V, F, lim * ~body_near, radius=0.1, keep=0.004, strength=K["fill"])
    if K["scales"] > 0:
        from openblendeye import scales as SC
        global SUB_F
        for _ in range(int(K["sc_sub"])):
            V, F, names = SC.subdivide(V, F, names)
            SUB_F *= 4
    hp = None
    if G is not None:
        near = np.isin(names, list(HEAD_LABELS) + ["neck", "neck_scm"])
        eye_w, nose_w = W(K["hg_x"], K["hg_y"]), W(K["hg_x"] - 24, K["hg_y"] + 11)
        ax = nose_w - eye_w
        def relief(P):
            # the sheet's snout is smooth plates, not the source head's fine shingles: less pull toward the nose
            s_ = np.clip((P - eye_w) @ ax / (ax @ ax) / 0.7, 0, 1)
            s_ = s_ * s_ * (3 - 2 * s_)
            return K["hg_relief"] * (1 - (1 - K["hg_relief_snout"]) * s_)
        V, hcol, hw = G.relief_and_paint(V, near, relief=relief)
        hp = {"hp_r": hcol[:, 0], "hp_g": hcol[:, 1], "hp_b": hcol[:, 2], "hp_w": hw}
        print("GRAFT relief on", int((hw > 0.5).sum()), "verts")
    spine = spine_curve(K)
    attrs = paint_attrs(V, F, names, spine)
    if hp is not None:
        attrs.update(hp)
    if K["plates"] > 0:
        # the belly plates as shape: the same phase the paint uses, so the shape and the paint agree
        from openblendeye.sculpt import plate_pass
        ph = (attrs["seg"] + np.abs(attrs["around"]) * CP.P["chev"]) / CP.P["plate"]
        V = plate_pass(V, F, attrs["belly"], ph, depth=0.012 * K["plates"],
                       across=attrs["around"] / 0.3)
    if K["scales"] > 0:
        S_, T_ = spine
        ss_ = np.r_[0, np.cumsum(np.linalg.norm(np.diff(S_, axis=0), axis=1))]
        tot = ss_[-1]
        neck_end = ss_[int(np.argmin(np.linalg.norm(S_ - W(*NECK[-1]), axis=1)))]
        sizes = [(0.0, K["sc_neck"] * 0.8), (neck_end * 0.6, K["sc_neck"]), (neck_end + 0.3, K["sc_size"]),
                 (neck_end + 2.0, K["sc_size"]), (tot, K["sc_tail"])]
        V, sattrs = SC.scale_pass(V, F, names, spine, CHAINS, ["torso", "chest", "neck", "neck_scm", "tail", "throat"],
                                  HEAD_LABELS + ("socket",), belly=attrs["belly"], trunk_sizes=sizes,
                                  limb_size=K["sc_limb"], wing_size=K["sc_wing"], depth=0.004 * K["scales"])
        attrs.update(sattrs)
    import os
    if os.environ.get("OBE_DUMP"):        # debug: the mesh, its labels and paint attributes
        np.savez(os.environ["OBE_DUMP"], V=V, F=F, names=names, **attrs)
    body = to_blender("Body_Clay", V, F, coll)
    me = body.data
    for k, a in attrs.items():
        at = me.attributes.new(k, "FLOAT", "POINT")
        at.data.foreach_set("value", np.asarray(a, np.float32))
    for zone, keys in (("is_head", ("head", "snout", "jaw", "brow", "throat", "socket", "mouth", "nostril")),
                       ("is_leg", ("FL", "FR", "HL", "HR")), ("is_wing", ("WL", "WR"))):
        m = np.array([any(nm.startswith(k) for k in keys) for nm in names], np.float32)
        at = me.attributes.new(zone, "FLOAT", "POINT")
        at.data.foreach_set("value", m)
    body.data.materials.append(CP.skin(PAL, "OBE_Clay_Skin"))
    if K["p_relief"] > 0 and K["relief_sub"] > 0 and K["scales"] <= 0:   # the big scales are dense real shape already
        sub = body.modifiers.new("relief_sub", "SUBSURF")
        sub.subdivision_type = "SIMPLE"
        sub.levels = sub.render_levels = int(K["relief_sub"])
    if G is not None:
        for nm, (Vp, Fp, pc, base) in G.parts(drop_beyond=0.0, frill_scale=K["hg_frill"]).items():
            if pc is not None and nm.startswith("Head_Spikes") and K["hg_spike_g"] > 0:
                # the sheet's crown plates and frills are deep red: cap the yellow-orange of the old paint
                pc = pc.copy()
                pc[:, 0] = np.minimum(pc[:, 0], 0.8)
                pc[:, 1] = np.minimum(pc[:, 1], K["hg_spike_g"] * pc[:, 0] + 0.01)
                pc[:, 2] = np.minimum(pc[:, 2], 0.02)
            ob = to_blender("Head_" + nm if not nm.startswith("Head_") else nm, Vp, Fp, coll)
            if pc is not None:
                a = ob.data.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
                a.data.foreach_set("color", np.hstack([pc, np.ones((len(pc), 1))]).ravel())
                ob.data.materials.append(CP.vcol("OBE_" + nm, 0.15 if nm.startswith("Eye") else 0.45,
                                                 emit=K["hg_eye_emit"] if nm.startswith("Eye") else 0.0))
            else:
                ob.data.materials.append(CP.flat(base, "OBE_" + nm, 0.4))
        parts = {}
    else:
        parts = head_parts(K)
    parts.update(body_parts(clay, K, claws, spine))
    mats = {"Horns": CP.horn(PAL), "Eyes": CP.eye(PAL), "Pupils": CP.flat((0.0, 0.0, 0.0), "OBE_Pupil"),
            "Teeth": CP.flat(PAL["teeth"], "OBE_Teeth", 0.35), "HeadSpikes": CP.spike(PAL),
            "Frills": CP.spike(PAL), "Claws": CP.flat(PAL["claw"], "OBE_Claw", 0.3),
            "ThumbClaws": CP.flat(PAL["claw"], "OBE_Claw2", 0.3), "Spikes": CP.spike(PAL),
            "Fingers": CP.flat(PAL["shadow"], "OBE_Finger", 0.5), "Membrane": CP.membrane(PAL),
            "Spade": CP.spike(PAL)}
    for nm, lst in parts.items():
        if not lst:
            continue
        uvs = [p[2] for p in lst] if all(len(p) == 3 for p in lst) else None
        Vp, Fp = PT.merge([p[:2] for p in lst])
        ob = to_blender("Part_" + nm, Vp, Fp, coll, smooth=nm not in ("Spade",),
                        uv=np.vstack(uvs) if uvs is not None else None)
        ob.data.materials.append(mats[nm])
        if nm in ("Membrane", "Spade"):
            mod = ob.modifiers.new("thick", "SOLIDIFY")
            mod.thickness = 0.012 if nm == "Membrane" else 0.025
            mod.offset = 0
    # every mesh in world space, for the trace overlay eye (models/trace_overlay.py)
    allv, allf, o = [], [], 0
    for ob in coll.objects:
        if ob.type != "MESH":
            continue
        co = np.empty(len(ob.data.vertices) * 3)
        ob.data.vertices.foreach_get("co", co)
        tri = np.array([p.vertices[:3] for p in ob.data.polygons])
        allv.append(co.reshape(-1, 3))
        allf.append(tri + o)
        o += len(co) // 3
    np.savez_compressed(out_blend.replace(".blend", "_mesh.npz"), V=np.vstack(allv), F=np.vstack(allf))
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    print("CLAY", len(V), "verts", len(F), "tris; labels", len(clay.names))
    return out_blend


def main():
    K = dict(KNOBS)
    K.update(json.loads(arg("--knobs", "{}")))
    out = arg("--out", "clay_dragon.blend")
    build_blender(K, os.path.abspath(out))


if __name__ == "__main__":
    main()
