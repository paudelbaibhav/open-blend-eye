"""Third moving preview of the fight (build log step 49): the remake with everything learned so far.

    python models/preview_v3.py --base dragon_fight_preview_v2.blend --out dragon_fight_preview_v3.blend

Starts from the step 47 file. The locked models keep their shapes: only bone motion, cameras, cuts,
lights and a few material colours change. What it adds, from docs/FIGHT_STYLE_GUIDE.md and the eyes:

  bodies   the storm dragon's neck and head turn to keep its eyes on the fire dragon (pose eye gaze
           check: 0% before); the fire dragon's feet stay planted until takeoff
  hits     the bodies really meet on the big moves (the impact missed by 3 m), the hit dragon is
           knocked back, the biggest hits get a held beat (slow, then a burst) and a short camera shake
  flurry   cuts of mixed length, every camera on one side of the line (storm left, fire right), less smear
  cameras  a closer opening, a lower apart shot, the roar from the front, an eye close-up before the
           strike, a closer fall
  look     a rim light on the dragons only, a deeper storm blue, a branching bolt that lights the set,
           a softer storm sky and lighter rain

The 2D impact frames and the bolt's glow are added when the frames are put together
(models/assemble_v3.py), because they are a picture effect, not a scene one.
"""

import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import preview_v2 as P2  # noqa: E402
from openblendeye import framer as FR  # noqa: E402
from openblendeye import motion_polish as MP  # noqa: E402
from openblendeye import rig_refit as RR  # noqa: E402

T0 = time.time()
F0, F1 = 1, 480
UP = np.array((0.0, 0.0, 1.0))


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


arg, flag = P2.arg, P2.flag


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def gsmooth(A, sigma):
    if sigma <= 0:
        return A
    r = int(3 * sigma) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    Ap = np.pad(A, [(r, r)] + [(0, 0)] * (A.ndim - 1), mode="edge")
    out = np.zeros_like(A)
    for j, w in enumerate(k):
        out += w * Ap[j:j + len(A)]
    return out


def rot_about(R, p):
    """4x4 that rotates by R (3x3) about point p."""
    M = np.eye(4)
    M[:3, :3] = R
    M[:3, 3] = p - R @ p
    return M


def swing(a, b):
    """Smallest rotation taking unit a to unit b: axis, angle (rad)."""
    ax = np.cross(a, b)
    s = np.linalg.norm(ax)
    c = float(np.clip(a @ b, -1, 1))
    if s < 1e-8:
        return np.array((0, 0, 1.0)), 0.0
    return ax / s, math.atan2(s, c)


def axis_mat(ax, ang):
    return np.array(Matrix.Rotation(ang, 3, Vector(ax)))


def centre(rig, k, names=None):
    return P2.bone_points(rig, k, only=names).mean(0)


# ================================================================ bodies
STORM_S = [f"S{i:02d}" for i in range(28)]
FIRE_WEAPONS = ["Head", "Jaw", "Front_Toes.L", "Front_Toes.R", "Spade", "Tail7"]
# hits: (frame in the step 47 timing, recoil metres). Contact is closed on every one; the knock back
# is big only on the impact shot and the last flurry hit, the two moves the guide calls the biggest.
HITS = [(175, 1.8), (203, 0.4), (217, 0.5), (233, 0.5), (249, 0.5), (265, 0.5), (281, 1.2), (291, 0.6)]
CONTACT_GAP = 0.1


def tips(rig, names):
    out = []
    for n in names:
        b = rig.i[n]
        out.append(rig.W[:, b, :3, 3] + rig.W[:, b, :3, 1] * rig.lengths.get(n, 0.3))
    return np.stack(out, 1)


def contact_offsets(storm, fire):
    """A per-frame shift of the whole storm dragon: it closes the gap to the fire dragon's weapon at each
    hit (eased in over 7 frames), then is knocked back away from the blow and settles."""
    F = len(storm.W)
    off = np.zeros((F, 3))
    weap = tips(fire, [n for n in FIRE_WEAPONS if n in fire.i])
    fbody = fire.W[:, :, :3, 3]
    sbody = np.concatenate([storm.W[:, :, :3, 3], tips(storm, ["Head", "Jaw"])], 1)
    rep = []
    for h, rec in HITS:
        best = None
        for k in range(h - 5 - F0, h + 4 - F0):
            # closest pair between the fire dragon (weapon tips and bones) and the storm dragon
            A = np.concatenate([weap[k], fbody[k]], 0)
            D = np.linalg.norm(A[:, None] - sbody[k][None], axis=2)
            i, j = np.unravel_index(np.argmin(D), D.shape)
            if best is None or D[i, j] < best[0]:
                best = (D[i, j], k, A[i], sbody[k][j])
        d, km, a, b = best
        v = a - b
        n = v / max(np.linalg.norm(v), 1e-6)
        close = v * (1 - CONTACT_GAP / d) if d > CONTACT_GAP else np.zeros(3)
        t = np.arange(F) - km
        bump = np.where(t <= 0, smoothstep((t + 7) / 7.0), smoothstep(1 - t / 6.0))
        knock = np.where(t < 0, 0.0, np.where(t <= 3, 1 - (1 - t / 3.0) ** 2, smoothstep(1 - (t - 3) / 11.0)))
        off += close[None] * bump[:, None] - n[None] * rec * knock[:, None]
        rep.append({"hit": h, "contact_frame": int(km + F0), "gap_before_m": round(float(d), 2),
                    "closed_m": round(float(np.linalg.norm(close)), 2), "knock_back_m": rec})
    return off, rep   # no smoothing: the knock back must start sharp on the contact frame


def shifted(rig, off):
    W = rig.W.copy()
    W[:, :, :3, 3] += off[:, None, :]
    return MP.Rig(rig.names, W, rig.rest, rig.parent, rig.lengths)


def front_set(rig, k):
    """Bones that ride on spine segment S0k toward the head: S00..S0k and everything whose nearest spine
    ancestor is one of them (head, jaw, whiskers)."""
    out = []
    for n in rig.names:
        if n.startswith("S") and n[1:].isdigit():
            if int(n[1:]) <= k:
                out.append(n)
            continue
        p = n
        while p and not (p.startswith("S") and p[1:].isdigit()):
            p = rig.parent[rig.i[p]]
        if p and int(p[1:]) <= k:
            out.append(n)
    return out


# neck segments that share the turn toward the foe: (bone, share of what is left, cap degrees)
GAZE_STEPS = [("S02", 0.2, 22.0), ("S01", 0.3, 30.0), ("S00", 0.45, 42.0), ("Head", 1.0, 55.0)]
PITCH_UP_MAX = 18.0      # the head may tip up this far toward the foe, never stare at the sky
PITCH_DOWN_MAX = 55.0


def clamp_pitch(d, up_max, down_max):
    h = d.copy()
    h[2] = 0
    hn = np.linalg.norm(h)
    if hn < 1e-6:
        return d
    h /= hn
    p = math.degrees(math.asin(np.clip(d[2], -1, 1)))
    p = min(max(p, -down_max), up_max)
    return h * math.cos(math.radians(p)) + UP * math.sin(math.radians(p))


def storm_gaze(storm, fire, roar=(337, 384)):
    """Turn the storm dragon's neck and head, joint by joint from the base of the neck, so its muzzle
    (head bone +Y, checked on the mesh) points at the fire dragon's chest. Each joint takes a share of
    the turn that is left, up to its cap. The head is then rolled so its top faces up."""
    W = storm.W.copy()
    F = len(W)
    h = storm.i["Head"]
    tgt = fire.W[:, fire.i["Chest"], :3, 3]
    want = tgt - W[:, h, :3, 3]
    want /= np.linalg.norm(want, axis=1, keepdims=True)
    for k in range(F):
        up_max = 30.0 if roar[0] <= k + F0 <= roar[1] else PITCH_UP_MAX   # a roar lifts the head a little
        want[k] = clamp_pitch(want[k], up_max, PITCH_DOWN_MAX)
    want = gsmooth(want, 3.0)
    want /= np.linalg.norm(want, axis=1, keepdims=True)
    sets = {b: [storm.i[n] for n in front_set(storm, 0 if b == "Head" else int(b[1:]))] for b, _, _ in GAZE_STEPS}
    sets["Head"] = [storm.i[n] for n in storm.names if n == "Head" or n == "Jaw" or n.startswith("Whisker")]
    before = []
    for k in range(F):
        before.append(math.degrees(math.acos(np.clip(W[k, h, :3, 1] @ want[k], -1, 1))))
        for b, share, cap in GAZE_STEPS:
            bi = storm.i[b]
            piv = W[k, bi, :3, 3] if b == "Head" else W[k, bi, :3, 3] + W[k, bi, :3, 1] * storm.lengths[b]
            ax, ang = swing(W[k, h, :3, 1], want[k])
            ang = min(ang * share, math.radians(cap))
            M = rot_about(axis_mat(ax, ang), piv)
            for j in sets[b]:
                W[k, j] = M @ W[k, j]
        # roll the head about its own muzzle so its top (+Z) is as close to world up as it can be
        Y, Z = W[k, h, :3, 1], W[k, h, :3, 2]
        upp = UP - Y * (UP @ Y)
        if np.linalg.norm(upp) > 1e-4:
            upp /= np.linalg.norm(upp)
            roll = math.atan2(np.cross(Z, upp) @ Y, np.clip(Z @ upp, -1, 1))
            roll = max(-math.radians(35), min(math.radians(35), roll))
            M = rot_about(axis_mat(Y, roll), W[k, h, :3, 3])
            for j in sets["Head"]:
                W[k, j] = M @ W[k, j]
    after = [math.degrees(math.acos(np.clip(W[k, h, :3, 1] @ (tgt[k] - W[k, h, :3, 3]) /
                                            np.linalg.norm(tgt[k] - W[k, h, :3, 3]), -1, 1))) for k in range(F)]
    fight = slice(97 - F0, 408 - F0)
    rep = {"muzzle_off_deg_median_before": round(float(np.median(before[fight])), 1),
           "muzzle_off_deg_median_after": round(float(np.median(after[fight])), 1),
           "share_within_60_after": round(float(np.mean(np.array(after[fight]) < 60)), 3)}
    return MP.Rig(storm.names, W, storm.rest, storm.parent, storm.lengths), rep


def key_storm(srig, storm, until=96):
    for k, f in enumerate(range(F0, F1 + 1)):
        RR.key_pose(srig, {n: storm.W[k, storm.i[n]] for n in storm.names}, f)
    # keep step 47's ghost-free entrance: the jump on stage sits at 96.5 with constant keys at 96
    RR.key_pose(srig, {n: storm.W[until + 1 - F0, storm.i[n]] for n in storm.names}, until + 0.5)
    for fc in fcurves_of(srig):
        for kp in fc.keyframe_points:
            if abs(kp.co.x - until) < 1e-3:
                kp.interpolation = "CONSTANT"


def pin_fire_feet(sc, a=145, b=150):
    """The fire dragon's IK foot targets creep a few centimetres a frame across the rock before takeoff
    (first frame review, step 47). Hold them where they stood until the frame they leave the ground."""
    rep = {}
    for o in sc.objects:
        if not o.name.startswith("IK_"):
            continue
        fcs = {(fc.data_path, fc.array_index): fc for fc in fcurves_of(o)}
        if ("location", 0) not in fcs:
            continue
        moved = 0.0
        for i in (0, 1):
            fc = fcs[("location", i)]
            hold = fc.evaluate(a - 1)
            for f in range(a, b + 1):
                moved = max(moved, abs(fc.evaluate(f) - hold))
                fc.keyframe_points.insert(f, hold, options={"FAST"})
            mid = 0.5 * (hold + fc.evaluate(b + 2))
            fc.keyframe_points.insert(b + 1, mid, options={"FAST"})
            fc.update()
        rep[o.name] = round(moved, 3)
    return rep


# ================================================================ timing: held beats
# a held beat (ma) before the biggest moves: the 12 frames before the hit cover only 3 frames of motion
# at first (slow, coiled), then burst through the rest. Frames outside each window are untouched.
MA_HITS = [175, 281, 389]
MA_PRE, MA_POST, MA_POW = 12, 2, 2.6


def ma_warp():
    src = np.arange(F0, F1 + 1, dtype=float)
    for h in MA_HITS:
        a, b = h - MA_PRE, h + MA_POST
        L = b - a
        sh = MA_PRE / L
        for f in range(a, b + 1):
            s = (f - a) / L
            w = sh * (s / sh) ** MA_POW if s <= sh else s
            src[f - F0] = a + L * w
    return src


def fcurves_of(idb):
    ad = getattr(idb, "animation_data", None)
    if not ad or not ad.action:
        return []
    from bpy_extras import anim_utils
    cb = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return list(cb.fcurves) if cb else []


def animated_ids(sc):
    ids = [sc, sc.world.node_tree] if sc.world and sc.world.node_tree else [sc]
    for o in sc.objects:
        ids.append(o)
        if o.data is not None and o.type in ("LIGHT", "CAMERA", "CURVE"):
            ids.append(o.data)
    for m in bpy.data.materials:
        if m.node_tree:
            ids.append(m.node_tree)
    return ids


def apply_warp(sc, src, skip=()):
    frames = [f for f in range(F0, F1 + 1) if abs(src[f - F0] - f) > 1e-6]
    n = 0
    for idb in animated_ids(sc):
        if getattr(idb, "name", "") in skip:
            continue
        for fc in fcurves_of(idb):
            vals = [fc.evaluate(src[f - F0]) for f in frames]
            for f, v in zip(frames, vals):
                kp = fc.keyframe_points.insert(f, v, options={"FAST"})
                kp.interpolation = "LINEAR"
            fc.update()
            n += 1
    return {"warped_curves": n, "frames": len(frames)}


# ================================================================ cameras
STORM_LEFT = True        # the line of action: storm on the left of frame, fire on the right (shots 4, 5, 9)


def rock_fill(bvh, mats, lenses, n=(8, 5), reach=60.0):
    """Share of the frame that is near rock (rays from a coarse grid that hit rock within 60 m), on the
    first, middle and last frame: a big dark pillar filling half the shot (snapshot two, the fall)."""
    from mathutils import Vector as V_
    hits, tot = 0, 0
    for k in (0, len(mats) // 2, len(mats) - 1):
        M = mats[k]
        fx = lenses[k] / FR.SENSOR
        for i in range(n[0]):
            for j in range(n[1]):
                x = (i + 0.5) / n[0] - 0.5
                y = (j + 0.5) / n[1] - 0.5
                d = M[:3, :3] @ np.array((x / fx, -y / (fx * FR.ASPECT), -1.0))
                d /= np.linalg.norm(d)
                loc, _, _, dist = bvh.ray_cast(V_(M[:3, 3].tolist()), V_(d.tolist()), reach)
                hits += loc is not None
                tot += 1
    return hits / tot


def pts_for(rigs, f, dragons, focus=None, r=0.6):
    P = [P2.bulk(P2.bone_points(rigs[d], f - F0, only=(focus or {}).get(d)), r) for d in dragons]
    return np.vstack(P)


def side_ok(mats, lenses, rigs, a):
    """Share of frames where the storm dragon sits left of the fire dragon on screen."""
    ok = []
    for k in range(0, len(mats), 3):
        xs = FR.project(mats[k], lenses[k], P2.bone_points(rigs["storm"], a + k - F0))[:, 0].mean()
        xf = FR.project(mats[k], lenses[k], P2.bone_points(rigs["fire"], a + k - F0))[:, 0].mean()
        ok.append((xs < xf) == STORM_LEFT)
    return float(np.mean(ok))


def line_side_path(rigs, a, b, dist, up, along=0.0, side=1.0):
    """Per frame camera spots on one side of the line between the dragons: storm left, fire right.
    The line is smoothed over time and held while the dragons stack above each other (snapshot two:
    a flurry camera swung round and flew 40 m off into the cloud when the line flipped mid spin)."""
    Ls, Ms = [], []
    prev = None
    for f in range(a, b + 1):
        ps, pf = centre(rigs["storm"], f - F0), centre(rigs["fire"], f - F0)
        L = pf - ps
        L[2] = 0
        if np.linalg.norm(L) < 2.0 and prev is not None:
            L = prev
        L = L / max(np.linalg.norm(L), 1e-6)
        prev = L
        Ls.append(L)
        Ms.append(0.5 * (ps + pf))
    Ls = gsmooth(np.array(Ls), 4.0)
    Ls /= np.linalg.norm(Ls, axis=1, keepdims=True)
    Cs = []
    for L, m in zip(Ls, Ms):
        # looking from C at the pair with storm left of fire: the camera sits on cross(L, up) side
        n = np.cross(UP, L) * -1.0 * side
        Cs.append(m + n * dist + L * along + UP * up)
    return gsmooth(np.array(Cs), 4.0)


CLOUD_TOP = 17.0 + 2.0     # the cloud volume and sheets end at 17 m; a camera below sees only murk


def cam_sane(mats, pts, dist):
    """Penalty for a camera that sinks into the cloud or wanders far from what it films."""
    z = mats[:, 2, 3].min()
    far = max(np.linalg.norm(mats[k][:3, 3] - pts[k].mean(0)) for k in range(len(mats)))
    return (1.0 if z < CLOUD_TOP else 0.0) + (1.0 if far > 4 * dist else 0.0)


def front_path(rigs, a, b, ahead, side, up, names=("Head",)):
    """Spots in front of the storm dragon's face (along its muzzle), a little to one side and below."""
    s = rigs["storm"]
    h = s.i["Head"]
    Cs = []
    for f in range(a, b + 1):
        k = f - F0
        p = s.W[k, h, :3, 3]
        Y = s.W[k, h, :3, 1].copy()
        Y[2] *= 0.3
        Y /= np.linalg.norm(Y)
        sd = np.cross(Y, UP)
        Cs.append(p + Y * ahead + sd * side + UP * up)
    return gsmooth(np.array(Cs), 5.0)


def fit(cam, rigs, a, b, dragons, C0, fill, centre_, lens, sigma, focus=None, r=0.6, fwd0=None, pull=None):
    pts = [pts_for(rigs, f, dragons, focus, r) for f in range(a, b + 1)]
    C0 = np.asarray(C0, float)
    if fwd0 is None:
        fwd0 = pts[0].mean(0) - (C0[0] if C0.ndim == 2 else C0)
    F = b - a + 1
    fill = np.linspace(fill[0], fill[1], F) if np.ndim(fill) else fill
    mats, lenses = FR.frame_shot(C0, fwd0, pts, fill=fill, centre=centre_, lens_lo=lens[0], lens_hi=lens[1],
                                 sigma=sigma, pull=pull)
    return mats, lenses


# the flurry, recut: 11 shots of mixed length (the step 47 cut was 12 equal 8 frame shots: a metronome)
FLURRY_CUTS = [193, 203, 209, 221, 226, 235, 249, 255, 263, 274, 281]   # each runs to the next, last to 288
# snapshot three: an extreme close at 221 framed only the fire dragon's flank (the meeting point sat at the
# frame edge), so 221 is a close and 226 a medium; the extreme close stays on the last hit, 281
FLURRY_SIZE = ["medium", "close", "medium", "close", "medium", "close", "close", "medium", "close", "medium", "extreme"]
FLURRY_CAMS = ["Cam_fire_claw_R_wind", "Cam_fire_claw_R_hit", "Cam_storm_bite_wind", "Cam_storm_bite_hit",
               "Cam_storm_tail_wind", "Cam_storm_tail_hit", "Cam_fire_tail_wind", "Cam_fire_tail_hit",
               "Cam_fire_bite_wind", "Cam_fire_bite_hit", "Cam_storm_claw_wind"]


def contact_focus(rigs, f):
    """Bones around the meeting point of the two bodies at frame f (for close and extreme shots)."""
    s, fr = rigs["storm"], rigs["fire"]
    Ps = P2.bone_points(s, f - F0)
    Pf = P2.bone_points(fr, f - F0)
    D = np.linalg.norm(Ps[:, None] - Pf[None], axis=2)
    i, j = np.unravel_index(np.argmin(D), D.shape)
    return 0.5 * (Ps[i] + Pf[j])


def cameras(sc, rigs):
    rep = {}
    bvh = FR.rock_bvh(FR.rock_objects(sc))
    jobs = []

    def setcam(name, a, b, mats, lenses, dragons):
        cam = sc.objects[name]
        P2.key_camera(cam, mats, lenses, (a, b))
        hide = P2.rock_hides(bvh, mats, lenses, rigs, dragons, a)
        r = {"frames": [a, b], "lens": [round(float(lenses[0]), 1), round(float(lenses[-1]), 1)],
             "rock_hides_max": round(hide[1], 3)}
        if len(dragons) == 2:
            r["storm_left_share"] = round(side_ok(mats, lenses, rigs, a), 2)
        rep[name] = r
        log("camera", name, r)

    def two_shot(name, a, b, dist, up, fill, lens, sigma=3, along=0.0, centre_=(0.5, 0.5)):
        best = None
        for side in (1.0, -1.0):
            for d_ in (dist, dist * 1.4, dist * 0.8):
                C = line_side_path(rigs, a, b, d_, up, along, side)
                m, l = fit(None, rigs, a, b, ["fire", "storm"], C, fill, centre_, lens, sigma)
                ok = side_ok(m, l, rigs, a)
                hide = P2.rock_hides(bvh, m, l, rigs, ["fire", "storm"], a)[1]
                pts = [pts_for(rigs, f, ["fire", "storm"]) for f in range(a, b + 1)]
                score = ok - hide - cam_sane(m, pts, d_) - 0.3 * rock_fill(bvh, m, l)
                if best is None or score > best[0]:
                    best = (score, m, l)
        setcam(name, a, b, best[1], best[2], ["fire", "storm"])

    # 1 the opening: the fire dragon twice as big in frame, the camera easing in toward it
    spec = P2.CAM_SHOTS["Cam_Shot1"]
    cam = sc.objects["Cam_Shot1"]
    sc.frame_set(1)
    M0 = np.array(cam.matrix_world)
    m, l = fit(None, rigs, 1, 48, ["fire"], M0[:3, 3], (0.3, 0.36), (0.38, 0.4), (24, 90), 8,
               fwd0=-M0[:3, 2], pull=np.linspace(1.0, 0.85, 48))
    setcam("Cam_Shot1", 1, 48, m, l, ["fire"])
    # 4 launch and 5 impact: both dragons, storm left, fire right
    two_shot("Cam_Shot4", 145, 168, 18.0, 3.0, (0.6, 0.62), (18, 45))
    two_shot("Cam_Shot5", 169, 192, 9.0, 1.5, (0.7, 0.72), (18, 50), sigma=2)
    # the flurry: one side of the line, sizes mixed
    cuts = FLURRY_CUTS + [289]
    for i, (a, nm, size) in enumerate(zip(FLURRY_CUTS, FLURRY_CAMS, FLURRY_SIZE)):
        b = cuts[i + 1] - 1
        if size == "medium":
            two_shot(nm, a, b, 7.0, 1.0, (0.72, 0.74), (20, 55), sigma=2, along=(-1.5 if i % 2 else 1.5))
            continue
        # close and extreme close: frame the meeting point of the bodies, still from the storm-left side
        r = 2.2 if size == "close" else 1.1
        Cs, pts = [], []
        for f in range(a, b + 1):
            c = contact_focus(rigs, f)
            P = np.vstack([P2.bone_points(rigs[d], f - F0) for d in ("fire", "storm")])
            P = P[np.linalg.norm(P - c, axis=1) < r * 1.6]
            pts.append(P2.bulk(P, 0.3) if len(P) else c[None])
        # snapshot three: a close at 235 had a dark rock wall behind both bodies (brown on brown), so each
        # side and height is tried and the one with storm left and the least rock behind wins
        best = None
        for side in (1.0, -1.0):
            # snapshot five: higher or level still saw the peak's dark wall; from below, the sky is behind
            for up in (0.6, 2.0, -1.5, -3.0):
                C = line_side_path(rigs, a, b, 5.0 if size == "close" else 3.2, up, 0.0, side)
                mm, ll = FR.frame_shot(C, pts[0].mean(0) - C[0], pts, fill=0.95, centre=(0.5, 0.5),
                                       lens_lo=28, lens_hi=95, sigma=2)
                sc_ = side_ok(mm, ll, rigs, a) - rock_fill(bvh, mm, ll, reach=150.0)
                if best is None or sc_ > best[0]:
                    best = (sc_, mm, ll)
        setcam(nm, a, b, best[1], best[2], ["fire", "storm"])
    # 7 clash
    two_shot("Cam_Shot7_clash", 289, 296, 7.0, 0.5, (0.75, 0.75), (20, 50), sigma=2)
    # 7 apart: over the fire dragon's shoulder, lower than step 47 (that one looked steeply down),
    # fire on the right of frame
    best = None
    for side in (2.5, -2.5, 4.0, -4.0):
        for up in (0.5, 1.5):
            C = P2.behind_path(rigs, 297, 336, "fire", "storm", 7.0, side, up)
            m, l = fit(None, rigs, 297, 336, ["fire", "storm"], C, (0.75, 0.75), (0.5, 0.55), (18, 40), 6)
            sc_ = side_ok(m, l, rigs, 297) - 2 * P2.rock_hides(bvh, m, l, rigs, ["fire", "storm"], 297)[1]
            if best is None or sc_ > best[0]:
                best = (sc_, m, l, side, up)
    setcam("Cam_Shot7_apart", 297, 336, best[1], best[2], ["fire", "storm"])
    rep["Cam_Shot7_apart"]["spot"] = [best[3], best[4]]
    # 8 roar from the front: the camera in front of the storm dragon's face, a little low and to the side
    head = {"storm": ["Head", "Jaw"] + [f"S{i:02d}" for i in range(10)]}
    C = front_path(rigs, 337, 372, 9.0, 3.0, -1.5)
    m, l = fit(None, rigs, 337, 372, ["storm"], C, (0.62, 0.66), (0.5, 0.55), (20, 60), 5, focus=head)
    setcam("Cam_Shot8_roar", 337, 372, m, l, ["storm"])
    # 8b the eye: an extreme close-up on the storm dragon's head, eyes on its foe, before the strike
    ecu = sc.objects.get("Cam_Shot8b_eye")
    if ecu is None:
        src = sc.objects["Cam_Shot8_roar"]
        ecu = src.copy()
        ecu.data = src.data.copy()
        ecu.animation_data_clear()
        ecu.data.animation_data_clear()
        ecu.name = "Cam_Shot8b_eye"
        for c in src.users_collection:
            c.objects.link(ecu)
    # first snapshot: lens 100 from the front filled the frame with the nose; from the side the eye
    # and the brow read, with the head pointing across the frame at its foe
    C = front_path(rigs, 373, 384, 1.2, 2.6, 0.35)
    m, l = fit(None, rigs, 373, 384, ["storm"], C, (0.72, 0.82), (0.5, 0.5), (35, 85), 3,
               focus={"storm": ["Head", "Jaw"]}, r=0.3)
    setcam("Cam_Shot8b_eye", 373, 384, m, l, ["storm"])
    # 9 strike: both dragons, storm left
    two_shot("Cam_Shot9_strike", 385, 408, 8.0, 1.5, (0.72, 0.72), (18, 55), sigma=4)
    # 10 fall: the storyboard's slow pull back to wide. The dragons drift 26 m apart, so the growing gap
    # is itself the pull back; the box is held at 0.75 to 0.8 of frame (step 47's 0.58 plus a rock
    # filling the frame left two specks), from the storm-left side.
    # snapshot three: the line search still put a rock over half the frame with the dragons as specks.
    # The dragons split vertically here (storm stays at 38 m, fire falls to the cloud top), so the
    # camera goes level with them, out to the side, at the azimuth with the least rock, backing away
    # (the storyboard's pull back) as the gap grows.
    best = None
    fall_log = []
    # snapshot five: with rock seen properly, every level spot still had the peak over a fifth of the frame,
    # so the camera may also rise above the storm dragon and look down at the fire dragon falling into
    # the cloud sea: a crane up, which is a pull back too
    for az, R0, H in [(a_, r_, h_) for a_ in np.radians(np.arange(0, 360, 20))
                      for r_ in (14.0, 24.0) for h_ in (2.0, 12.0, 22.0)]:
        if True:
            C = []
            for k, f in enumerate(range(409, 481)):
                mid = 0.5 * (P2.bone_points(rigs["storm"], f - F0).mean(0) + P2.bone_points(rigs["fire"], f - F0).mean(0))
                Rk = R0 * (1.0 + 0.45 * k / 71)
                c = mid + Rk * np.array((np.cos(az), np.sin(az), 0.0))
                c[2] = max(c[2] + H, CLOUD_TOP + 2.0)
                C.append(c)
            C = gsmooth(np.array(C), 6)
            m, l = fit(None, rigs, 409, 480, ["fire", "storm"], C, (0.7, 0.75), (0.5, 0.5), (18, 60), 7)
            pts = [pts_for(rigs, f, ["fire", "storm"]) for f in range(409, 481)]
            # snapshot four: rays to 60 m missed the far rock that still filled the left of frame, and a
            # 0.54 storm-left share flipped the sides against the strike shot before it
            score = (2 * side_ok(m, l, rigs, 409) - 2 * P2.rock_hides(bvh, m, l, rigs, ["fire", "storm"], 409)[1]
                     - cam_sane(m, pts, R0 * 1.5) - 2.0 * rock_fill(bvh, m, l, reach=250.0))
            fall_log.append([round(float(np.degrees(az))), R0, H, round(side_ok(m, l, rigs, 409), 2),
                             round(rock_fill(bvh, m, l, reach=250.0), 2), round(score, 2)])
            if best is None or score > best[0]:
                best = (score, m, l, float(np.degrees(az)), R0, H)
    setcam("Cam_Shot10_fall", 409, 480, best[1], best[2], ["fire", "storm"])
    rep["Cam_Shot10_fall"]["spot"] = [best[3], best[4], best[5], round(best[0], 2)]
    rep["Cam_Shot10_fall"]["search"] = fall_log
    return rep, ecu


def set_markers(sc, ecu):
    keep = {m.frame: m for m in sc.timeline_markers}
    for m in list(sc.timeline_markers):
        if 193 <= m.frame <= 288:
            sc.timeline_markers.remove(m)
    for f, nm in zip(FLURRY_CUTS, FLURRY_CAMS):
        mk = sc.timeline_markers.new(f"F{f:03d}", frame=f)
        mk.camera = sc.objects[nm]
    mk = sc.timeline_markers.new("F373", frame=373)
    mk.camera = ecu
    return sorted((m.frame, m.camera.name) for m in sc.timeline_markers)


def live_camera(sc, f):
    live = [m for m in sorted(sc.timeline_markers, key=lambda m: m.frame) if m.frame <= f]
    return live[-1].camera if live else sc.camera


SHAKE_DEG = [1.1, -0.75, 0.45, -0.25, 0.1]     # about 0.2 s, decaying: never a camera bolted to a bone


def shakes(sc, hits):
    rep = []
    for h in hits:
        cam = live_camera(sc, h)
        fcs = {(fc.data_path, fc.array_index): fc for fc in fcurves_of(cam)}
        if ("rotation_quaternion", 0) not in fcs:
            continue
        for i, amp in enumerate(SHAKE_DEG):
            f = h + i
            if live_camera(sc, f) != cam:
                break
            q = Quaternion([fcs[("rotation_quaternion", j)].evaluate(f) for j in range(4)])
            jolt = Quaternion((1, 0, 0), math.radians(amp)) @ Quaternion((0, 1, 0), math.radians(-0.6 * amp))
            q2 = q @ jolt
            for j in range(4):
                kp = fcs[("rotation_quaternion", j)].keyframe_points.insert(f, q2[j], options={"FAST"})
                kp.interpolation = "LINEAR"
        for fc in fcs.values():
            fc.update()
        rep.append({"hit": h, "camera": cam.name})
    return rep


# ================================================================ look
def dragon_collection(sc):
    col = bpy.data.collections.get("OBE_Dragons_Lit")
    if col is None:
        col = bpy.data.collections.new("OBE_Dragons_Lit")
    for o in sc.objects:
        if o.type == "MESH" and o.parent and o.parent.type == "ARMATURE" and o.name not in col.objects:
            col.objects.link(o)
    return col


def rim_light(sc, col):
    """A sun from behind the dragons toward the camera, linked to the dragons only (it lights no rock or
    cloud), re-aimed every frame from the live camera: warm at dusk, cold in the storm."""
    li = bpy.data.objects.get("OBE_Rim")
    if li is None:
        ld = bpy.data.lights.new("OBE_Rim", "SUN")
        li = bpy.data.objects.new("OBE_Rim", ld)
        sc.collection.objects.link(li)
    ld = li.data
    ld.angle = math.radians(3.0)
    li.light_linking.receiver_collection = col
    li.rotation_mode = "QUATERNION"
    li.animation_data_clear()
    ld.animation_data_clear()
    prevq = None
    for f in range(F0, F1 + 1):
        sc.frame_set(f)
        cam = live_camera(sc, f)
        fwd = -np.array(cam.matrix_world)[:3, 2]
        right = np.array(cam.matrix_world)[:3, 0]
        travel = -fwd * 0.75 + right * 0.35 - UP * 0.55     # from behind-above-left of the subject, toward camera
        travel /= np.linalg.norm(travel)
        R = FR.look_rot(travel)            # -Z along travel: a sun shines along its -Z
        q = Matrix(R.tolist()).to_quaternion()
        if prevq is not None and prevq.dot(q) < 0:
            q.negate()
        prevq = q
        li.rotation_quaternion = q
        li.keyframe_insert("rotation_quaternion", frame=f)
    mood = lambda f: 0.0 if f < 330 else min(1.0, (f - 330) / 50.0)   # same ramp as the scene's obe_mood
    for f in (1, 330, 380, 480):
        m = mood(f)
        ld.color = (1.0 * (1 - m) + 0.75 * m, 0.72 * (1 - m) + 0.85 * m, 0.48 * (1 - m) + 1.0 * m)
        ld.energy = 6.0 * (1 - m) + 3.5 * m   # first snapshot: 7.5 washed the storm dragon white in the storm
        ld.keyframe_insert("color", frame=f)
        ld.keyframe_insert("energy", frame=f)
    # cuts must not blend the light between two cameras
    for fc in fcurves_of(li):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    return {"light": li.name, "receivers": len(col.objects)}


def deeper_storm_blue():
    """Step 47 frames showed the storm dragon pale and washed (hover, strike). Deepen its body blue a
    little, the way the colour picker read the storm sheet (a saturated cobalt), and tint the mane."""
    rep = {}
    m = bpy.data.materials.get("OBE_Clay_Skin.001")
    if m:
        for nd in m.node_tree.nodes:
            if nd.type == "RGB":
                c = list(nd.outputs[0].default_value)
                h, s, v = Vector(c[:3]).to_tuple(), None, None
                import colorsys
                hh, ss, vv = colorsys.rgb_to_hsv(*c[:3])
                if 0.5 < hh < 0.75 and ss > 0.25:          # the blue body tones only, not the cream belly
                    r, g, b = colorsys.hsv_to_rgb(hh, min(1.0, ss * 1.15), vv * 0.82)
                    nd.outputs[0].default_value = (r, g, b, 1.0)
                    rep[nd.name] = [round(x, 3) for x in c[:3]] + ["->", round(r, 3), round(g, 3), round(b, 3)]
    f = bpy.data.materials.get("OBE_Fur")
    if f:
        for nd in f.node_tree.nodes:
            if nd.type == "BSDF_PRINCIPLED" and not nd.inputs["Base Color"].links:
                c = list(nd.inputs["Base Color"].default_value)
                nd.inputs["Base Color"].default_value = (c[0] * 0.8, c[1] * 0.88, c[2] * 1.0, 1.0)
                rep["fur"] = [round(x, 3) for x in c[:3]]
            if nd.type == "RGB":
                c = list(nd.outputs[0].default_value)
                nd.outputs[0].default_value = (c[0] * 0.8, c[1] * 0.88, c[2], 1.0)
                rep["fur_" + nd.name] = [round(x, 3) for x in c[:3]]
    return rep


def soften(mat_name, factor):
    """Scale a see-through effect material's strength: its Mix Shader factor is fed by a Math node, so a
    multiply goes in front of the factor."""
    m = bpy.data.materials.get(mat_name)
    if not m:
        return None
    nt = m.node_tree
    for nd in nt.nodes:
        if nd.type == "MIX_SHADER" and nd.inputs[0].links:
            link = nd.inputs[0].links[0]
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            mul.inputs[1].default_value = factor
            nt.links.new(link.from_socket, mul.inputs[0])
            nt.links.new(mul.outputs[0], nd.inputs[0])
            # which side is the transparent one? factor 0 must mean "see through"
            first = nd.inputs[1].links[0].from_node.type if nd.inputs[1].links else ""
            return {"mix": nd.name, "factor": factor, "slot1": first}
    return None


def build_bolt(sc, rigs, f_strike=390, seed=7):
    """Replace the flat zigzag (step 47 strike) with a fractal bolt: midpoint displacement with
    smaller kinks at every level, three side branches, thick at the top and thin at the tip, ending
    on the fire dragon's back at the strike."""
    rng = np.random.default_rng(seed)
    bolt = sc.objects["Env_Bolt"]
    cu = bolt.data
    end = centre(rigs["fire"], f_strike - F0, ["Chest", "Hips"]) + UP * 0.6
    start = end + np.array((-6.0, 4.0, 46.0))

    def fractal(a, b, depth, rough):
        pts = [a, b]
        for d in range(depth):
            out = [pts[0]]
            for p, q in zip(pts[:-1], pts[1:]):
                L = np.linalg.norm(q - p)
                mid = 0.5 * (p + q)
                n = rng.normal(size=3)
                n -= (n @ (q - p)) / (L * L) * (q - p)
                n /= max(np.linalg.norm(n), 1e-6)
                out += [mid + n * L * rough * rng.uniform(0.3, 1.0), q]
            pts = out
        return np.array(pts)

    main = fractal(start, end, 7, 0.22)
    cu.splines.clear()
    cu.dimensions = "3D"
    cu.bevel_depth = 0.22
    cu.bevel_resolution = 2
    sp = cu.splines.new("POLY")
    sp.points.add(len(main) - 1)
    for i, p in enumerate(main):
        sp.points[i].co = (*p, 1.0)
        sp.points[i].radius = 1.0 - 0.65 * i / len(main)
    for k in (0.2, 0.38, 0.55):
        i0 = int(k * len(main))
        p0 = main[i0]
        dirn = (main[i0 + 4] - p0)
        side = np.cross(dirn, UP)
        side /= max(np.linalg.norm(side), 1e-6)
        q = p0 + dirn * 2.2 + side * rng.uniform(-6, 6) + UP * rng.uniform(-6, -2)
        br = fractal(p0, q, 5, 0.25)
        s2 = cu.splines.new("POLY")
        s2.points.add(len(br) - 1)
        for i, p in enumerate(br):
            s2.points[i].co = (*p, 1.0)
            s2.points[i].radius = 0.45 * (1 - 0.8 * i / len(br))
    # brighter core
    m = bolt.data.materials[0] if bolt.data.materials else None
    if m:
        for nd in m.node_tree.nodes:
            if nd.type == "EMISSION":
                nd.inputs[0].default_value = (0.82, 0.88, 1.0, 1.0)
    # a light at the strike point so the bolt lights both dragons and the rock around them
    li = bpy.data.objects.get("OBE_BoltLight")
    if li is None:
        ld = bpy.data.lights.new("OBE_BoltLight", "POINT")
        li = bpy.data.objects.new("OBE_BoltLight", ld)
        sc.collection.objects.link(li)
    li.location = tuple(end + UP * 4.0)
    ld = li.data
    ld.color = (0.75, 0.85, 1.0)
    ld.shadow_soft_size = 1.5
    ld.animation_data_clear()
    # snapshot two: 250 kW washed both dragons and the rock white for six frames; a pulse that peaks
    # on the strike and falls away keeps the dragons' colour
    for f, e in ((F0, 0.0), (388, 0.0), (389, 80000.0), (390, 30000.0), (391, 60000.0), (393, 15000.0),
                 (395, 4000.0), (398, 0.0)):
        ld.energy = e
        ld.keyframe_insert("energy", frame=f)
    return {"bolt_points": len(main), "end": end.round(2).tolist()}


# snapshot three, frame 390 rendered with each light off in turn: Env_Flash_2 (1 MW after a 1.3 boost) alone
# washed both dragons pale; the bolt's own point light kept their colour. So the set flash is lowered.
FLASH_GAIN = 0.45


def flash_boost(sc):
    """The set's own flash lights: stronger and later so the whole set lights when the bolt hits."""
    rep = {}
    for n in ("Env_Flash_0", "Env_Flash_1", "Env_Flash_2"):
        o = sc.objects.get(n)
        if not o:
            continue
        for fc in fcurves_of(o.data):
            for kp in fc.keyframe_points:
                if 385 <= kp.co.x <= 400:
                    kp.co.y *= FLASH_GAIN
                    kp.handle_left.y *= FLASH_GAIN
                    kp.handle_right.y *= FLASH_GAIN
            fc.update()
        rep[n] = True
    # exposure: the strike should flash bright, not dip (step 47 keyed -0.3 at 385)
    for fc in fcurves_of(sc):
        if fc.data_path == "view_settings.exposure":
            for kp in fc.keyframe_points:
                if kp.co.x == 385:
                    kp.co.y = 0.0
            fc.update()
    return rep


def shutter_keys(sc):
    """Less smear in the flurry (the storm dragon's spin read as a blue smudge): a shorter shutter there."""
    r = sc.render
    for f, v in ((1, 0.5), (190, 0.5), (193, 0.25), (296, 0.25), (297, 0.5), (480, 0.5)):
        r.motion_blur_shutter = v
        sc.keyframe_insert('render.motion_blur_shutter', frame=f)


# ================================================================ main
def resample(sc, srig, frig):
    P2.meshes_hidden(True)
    s = P2.sample(srig)
    f = P2.sample(frig)
    P2.meshes_hidden(False)
    return {"storm": s, "fire": f}


def main():
    base, out = arg("--base"), arg("--out")
    bpy.ops.wm.open_mainfile(filepath=base)
    sc = bpy.context.scene
    frig, srig = bpy.data.objects["Fire_Rig"], bpy.data.objects["Storm_Rig"]
    rep = {}
    rigs = resample(sc, srig, frig)
    log("sampled")
    # bodies: contact and knock back, then the gaze on the moved body
    # gaze first (it moves the neck and head, the parts that meet the foe), then close the contact on
    # the turned body, then a second gaze pass for the small change the shift makes
    storm, g1 = storm_gaze(rigs["storm"], rigs["fire"])
    off, rep["hits"] = contact_offsets(storm, rigs["fire"])
    storm, rep["gaze"] = storm_gaze(shifted(storm, off), rigs["fire"])
    rep["gaze"]["first_pass"] = g1
    log("gaze", rep["gaze"])
    P2.meshes_hidden(True)
    key_storm(srig, storm)
    P2.meshes_hidden(False)
    rep["fire_feet_pinned_m"] = pin_fire_feet(sc)
    log("bodies keyed", rep["hits"], rep["fire_feet_pinned_m"])
    # timing: held beats before the biggest moves, applied to every animated thing in the scene
    rep["ma"] = apply_warp(sc, ma_warp())
    log("held beats", rep["ma"])
    rigs = resample(sc, srig, frig)
    # cameras on the final motion
    rep["cameras"], ecu = cameras(sc, rigs)
    rep["markers"] = set_markers(sc, ecu)
    rep["shakes"] = shakes(sc, [175, 281, 291, 390])
    # look
    col = dragon_collection(sc)
    rep["rim"] = rim_light(sc, col)
    rep["storm_blue"] = deeper_storm_blue()
    rep["sky_rings"] = soften("OBE_Env_Spiral", 0.45)
    rep["rain"] = soften("OBE_Env_Rain", 0.5)
    rep["bolt"] = build_bolt(sc, rigs)
    rep["flash"] = flash_boost(sc)
    shutter_keys(sc)
    np.savez_compressed(out.replace(".blend", "_bones.npz"),
                        **{k + "_world": v.W.astype(np.float32) for k, v in rigs.items()})
    sc.frame_set(F0)
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    json.dump(rep, open(out.replace(".blend", "_report.json"), "w"), indent=1, default=str)
    log("saved", out)


if __name__ == "__main__":
    main()
