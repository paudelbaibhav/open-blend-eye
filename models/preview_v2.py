"""Second moving preview of the fight (build log step 47): the storm dragon right side up and swimming,
the fire dragon looser, and four cameras that keep their dragons in frame.

    python models/preview_v2.py --base dragon_fight_preview.blend --out dragon_fight_preview_v2.blend
        [--plan plans/env_dragon_peak.json] [--no-wave] [--no-flex] [--no-cams]

Starts from the step 46 preview file. The locked models are not touched: only bone motion, cameras,
the shot plan and render settings change.
"""

import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from openblendeye import framer as FR  # noqa: E402
from openblendeye import motion_polish as MP  # noqa: E402
from openblendeye import rig_refit as RR  # noqa: E402

T0 = time.time()
F0, F1 = 1, 480


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


def arg(k, d=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(k) + 1] if k in a else d


def flag(k):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return k in a


def sample(rig):
    """World matrices of every bone on every frame (rig at identity)."""
    W = []
    sc = bpy.context.scene
    for f in range(F0, F1 + 1):
        sc.frame_set(f)
        W.append([np.array(pb.matrix) for pb in rig.pose.bones])
    names = [pb.name for pb in rig.pose.bones]
    rest = [np.array(rig.data.bones[n].matrix_local) for n in names]
    par = [rig.data.bones[n].parent.name if rig.data.bones[n].parent else "" for n in names]
    lens = {n: rig.data.bones[n].length for n in names}
    return MP.Rig(names, np.array(W), np.array(rest), par, lens)


_HID = {}


def meshes_hidden(hide):
    """Hide the meshes while sampling bones (nothing to deform, so frame changes are instant), then
    put every one back as it was."""
    for o in bpy.context.scene.objects:
        if o.type in ("MESH", "CURVES", "VOLUME"):
            if hide:
                _HID[o.name] = o.hide_viewport
                o.hide_viewport = True
            else:
                o.hide_viewport = _HID.get(o.name, False)


# ---------------------------------------------------------------- storm dragon
STORM_CHAIN = ["Head"] + [f"S{i:02d}" for i in range(28)] + ["Tuft"]
STORM_BODY = [f"S{i:02d}" for i in range(28)] + ["Tuft"]


def hit_calm(F, hits, width=5, floor=0.45):
    """Per-frame wave strength: the wave eases down around each hit frame so a strike still lands."""
    c = np.ones(F)
    for h in hits:
        for f in range(F):
            d = abs(f + F0 - h)
            if d < width:
                c[f] = min(c[f], floor + (1 - floor) * d / width)
    return c


def storm_motion(srig, rig):
    report = {}
    share0, _, _ = MP.belly_up_share(rig, STORM_BODY)
    up, turn = MP.upright(rig, STORM_CHAIN)
    share1, _, _ = MP.belly_up_share(up, STORM_BODY)
    report["belly_up_share_before"] = round(float(share0.mean()), 3)
    report["belly_up_frames_before"] = int((share0 > 0.3).sum())
    report["belly_up_share_upright"] = round(float(share1.mean()), 3)
    new = up
    if not flag("--no-wave"):
        hits = [201, 217, 233, 249, 265, 281]          # the flurry's hit cuts land on these frames
        new = MP.body_wave(up, STORM_BODY, wavelength=3.4, period=1.15, amp_up=0.32, amp_side=0.22,
                           ramp=1.0, tail_gain=1.35, calm=hit_calm(len(up.W), hits))
        new = MP.smooth_chain(new, STORM_BODY, sigma=0.8)
    share2, _, _ = MP.belly_up_share(new, STORM_BODY)
    report["belly_up_share_after"] = round(float(share2.mean()), 3)
    report["belly_up_frames_after"] = int((share2 > 0.3).sum())
    for k, f in enumerate(range(F0, F1 + 1)):
        RR.key_pose(srig, {n: new.W[k, new.i[n]] for n in new.names}, f)
    return new, report


# ---------------------------------------------------------------- fire dragon
FIRE_FLEX = {
    # bone: (gain, lag frames, sway degrees, sway phase)
    "Neck1": (1.45, 0, 2.0, 0.0), "Neck2": (1.55, 1, 2.5, 0.5), "Neck3": (1.6, 1, 3.0, 1.0),
    "Neck4": (1.6, 2, 3.0, 1.5), "Head": (1.25, 2, 0.0, 0.0),
    # tail sway raised in the second pass: the pose eye still read the tail as stiff (3.7 deg)
    "Tail1": (1.6, 0, 5.0, 0.0), "Tail2": (1.7, 1, 6.0, 0.6), "Tail3": (1.8, 1, 7.0, 1.2),
    "Tail4": (1.9, 2, 8.0, 1.8), "Tail5": (1.9, 2, 9.0, 2.4), "Tail6": (2.0, 3, 10.0, 3.0),
    "Tail7": (2.0, 3, 11.0, 3.6), "Spade": (1.8, 4, 12.0, 4.2),
}
for sd in (".L", ".R"):
    FIRE_FLEX.update({"Wing_Arm" + sd: (1.2, 0, 0.0, 0.0), "Wing_Fore" + sd: (1.25, 1, 0.0, 0.0)})
    for i in range(1, 5):
        FIRE_FLEX[f"Wing_F{i}a" + sd] = (1.2, 1, 0.0, 0.0)
        FIRE_FLEX[f"Wing_F{i}b" + sd] = (1.35, 2, 2.5, 0.4 * i)


def fcurves(ob):
    act = ob.animation_data.action
    from bpy_extras import anim_utils
    cb = anim_utils.action_get_channelbag_for_slot(act, ob.animation_data.action_slot)
    return {(fc.data_path, fc.array_index): fc for fc in cb.fcurves}


def fire_motion(frig):
    fcs = fcurves(frig)
    rep = {}
    for n, (gain, lag, sway, ph) in FIRE_FLEX.items():
        dp = f'pose.bones["{n}"].rotation_quaternion'
        if (dp, 0) not in fcs:
            continue
        Q = np.array([[fcs[(dp, i)].evaluate(f) for i in range(4)] for f in range(F0, F1 + 1)])
        Qn = MP.flex_track(Q, gain=gain, lag=lag, sway_deg=sway, sway_axis=(0, 0, 1), sway_period=34,
                           phase=ph, max_deg=70.0)
        a0 = np.degrees(2 * np.arccos(np.clip(np.abs(Q[:, 0] / np.linalg.norm(Q, axis=1)), 0, 1)))
        a1 = np.degrees(2 * np.arccos(np.clip(np.abs(Qn[:, 0]), 0, 1)))
        rep[n] = [round(float(a0.mean()), 1), round(float(a1.mean()), 1)]
        for i in range(4):
            fc = fcs[(dp, i)]
            for k, f in enumerate(range(F0, F1 + 1)):
                fc.keyframe_points.insert(f, float(Qn[k, i]), options={"FAST"})
            fc.update()
    return rep


# ---------------------------------------------------------------- cameras
def bone_points(rig_np, k, every=1, only=None):
    idx = [rig_np.i[n] for n in only] if only else list(range(len(rig_np.names)))
    W = rig_np.W[k][idx]
    P = [W[:, :3, 3]]
    L = np.array([rig_np.lengths[rig_np.names[j]] for j in idx])
    P.append(W[:, :3, 3] + W[:, :3, 1] * L[:, None])
    return np.vstack(P)[::every]


def bulk(P, r=0.6):
    """Bone points pushed out a little in six directions, so the box covers the skin, not the bones."""
    off = np.array([(r, 0, 0), (-r, 0, 0), (0, r, 0), (0, -r, 0), (0, 0, r), (0, 0, -r)])
    return np.vstack([P] + [P + o for o in off])


CAM_SHOTS = {
    # camera: frames, dragons, fill (start, end), centre, lens range, sigma, how to place
    "Cam_Shot1": dict(frames=(1, 48), dragons=["fire"], fill=(0.16, 0.17), centre=(0.34, 0.30),
                      lens=(20, 70), sigma=8, pull=(1.12, 1.0)),
    "Cam_Shot4": dict(frames=(145, 168), dragons=["fire", "storm"], fill=(0.62, 0.62), centre=(0.5, 0.5),
                      lens=(18, 40), sigma=3, place=22.0),
    # step 47 second pass: the pose eye showed the storm dragon out of the impact shot on every frame
    # and out of its own roar for part of it
    "Cam_Shot5": dict(frames=(169, 192), dragons=["fire", "storm"], fill=(0.62, 0.62), centre=(0.5, 0.5),
                      lens=(18, 40), sigma=3),
    # the roar keeps its low camera spot and frames the front half (head, neck, chest) of the storm dragon
    # (centre set low in frame: the horns and mane stand well above the head bone, so the box needs headroom)
    "Cam_Shot8_roar": dict(frames=(337, 384), dragons=["storm"], fill=(0.6, 0.62), centre=(0.5, 0.6),
                           lens=(18, 50), sigma=5,
                           focus={"storm": ["Head", "Jaw"] + [f"S{i:02d}" for i in range(13)]}),
    # the dragons are far apart here, so a camera that holds both from the side shows two specks
    # (first full render). It now stands behind and above the fire dragon's shoulder, looking past
    # it at the storm dragon: fire big in front, storm across the gap.
    "Cam_Shot7_apart": dict(frames=(297, 336), dragons=["fire", "storm"], fill=(0.75, 0.75), centre=(0.5, 0.6),
                            lens=(18, 40), sigma=6, behind=("fire", "storm", 7.0, 3.0, 2.5)),
    # the fall: a slow pull back to wide from the side of the fall, so the camera never ends up
    # looking straight down (a pull back along a downward view climbs over the action)
    "Cam_Shot10_fall": dict(frames=(409, 480), dragons=["fire", "storm"], fill=(0.6, 0.58), centre=(0.5, 0.5),
                            lens=(18, 45), sigma=7, path=((15.0, -15.0, 34.0), (40.0, -11.0, 29.0))),
}


def key_camera(cam, mats, lenses, frames):
    cam.animation_data_clear()
    cam.data.animation_data_clear()
    cam.rotation_mode = "QUATERNION"
    prev = None
    for k, f in enumerate(range(frames[0], frames[1] + 1)):
        M = Matrix(mats[k].tolist())
        loc, q, _ = M.decompose()
        if prev is not None and prev.dot(q) < 0:
            q.negate()
        prev = q
        cam.location = loc
        cam.rotation_quaternion = q
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
        cam.data.lens = float(lenses[k])
        cam.data.keyframe_insert("lens", frame=f)


def behind_path(rigs_np, a, b, near, far, back, side, up):
    """A camera spot per frame behind and above `near`, looking past it at `far`, smoothed."""
    Cs = []
    for f in range(a, b + 1):
        pn = bone_points(rigs_np[near], f - F0).mean(0)
        pf = bone_points(rigs_np[far], f - F0).mean(0)
        h = pf - pn
        h[2] = 0
        h /= np.linalg.norm(h)
        sd = np.cross(h, (0, 0, 1))
        Cs.append(pn - h * back + sd * side + np.array((0, 0, up)))
    Cs = np.array(Cs)
    k = np.exp(-0.5 * (np.arange(-18, 19) / 6.0) ** 2)
    k /= k.sum()
    Cp = np.pad(Cs, ((18, 18), (0, 0)), mode="edge")
    return np.stack([np.convolve(Cp[:, j], k, mode="valid") for j in range(3)], 1)


def rock_hides(bvh, mats, lenses, rigs_np, dragons, a):
    """Mean share of the dragons' in-frame bone points that rock hides, over the shot (every 2nd frame)."""
    v = [FR.blocked(bvh, mats[k], lenses[k], bone_points(rigs_np[d], a + k - F0, every=3))
         for k in range(0, len(mats), 2) for d in dragons]
    return float(np.mean(v)), float(np.max(v))


def cameras(sc, rigs_np):
    rep = {}
    bvh = FR.rock_bvh(FR.rock_objects(sc))
    for cname, spec in CAM_SHOTS.items():
        cam = sc.objects[cname]
        a, b = spec["frames"]
        F = b - a + 1
        pts = []
        for f in range(a, b + 1):
            P = [bulk(bone_points(rigs_np[d], f - F0, only=spec.get("focus", {}).get(d))) for d in spec["dragons"]]
            pts.append(np.vstack(P))
        sc.frame_set(a)
        M0 = np.array(cam.matrix_world)
        C0 = M0[:3, 3]
        fwd0 = -M0[:3, 2]
        if spec.get("place"):
            # the old camera sat in the flight path: stand back along its view from the action
            tgt = np.mean([p.mean(0) for p in pts], 0)
            C0 = tgt - fwd0 / np.linalg.norm(fwd0) * spec["place"]
        if spec.get("behind"):
            near, far = spec["behind"][:2]
            C0 = behind_path(rigs_np, a, b, *spec["behind"])
            fwd0 = pts[0].mean(0) - C0[0]
        if spec.get("path"):
            a_, b_ = (np.array(p) for p in spec["path"])
            u = np.linspace(0, 1, F)
            u = u * u * (3 - 2 * u)                       # ease in and out
            C0 = a_[None] * (1 - u[:, None]) + b_[None] * u[:, None]
        fill = np.linspace(spec["fill"][0], spec["fill"][1], F)
        pull = np.linspace(*spec["pull"], F) if spec.get("pull") else None
        mats, lenses = FR.frame_shot(C0, fwd0, pts, fill=fill, centre=spec["centre"], lens_lo=spec["lens"][0],
                                     lens_hi=spec["lens"][1], sigma=spec["sigma"], pull=pull)
        hide = rock_hides(bvh, mats, lenses, rigs_np, spec["dragons"], a)
        if spec.get("behind") and hide[1] > 0.1:
            # rock in the way: try other spots around the near dragon, keep the clearest
            best = (hide, spec["behind"], mats, lenses)
            near, far, back0, side0, up0 = spec["behind"]
            for back in (back0, back0 + 3):
                for side in (side0, -side0, 2 * side0, -2 * side0):
                    for up in (up0, up0 + 3, up0 + 6):
                        Cc = behind_path(rigs_np, a, b, near, far, back, side, up)
                        m_, l_ = FR.frame_shot(Cc, pts[0].mean(0) - Cc[0], pts, fill=fill, centre=spec["centre"],
                                               lens_lo=spec["lens"][0], lens_hi=spec["lens"][1],
                                               sigma=spec["sigma"])
                        h_ = rock_hides(bvh, m_, l_, rigs_np, spec["dragons"], a)
                        if h_[1] + 0.5 * h_[0] < best[0][1] + 0.5 * best[0][0] - 1e-6:
                            best = (h_, (near, far, back, side, up), m_, l_)
            hide, chosen, mats, lenses = best
            log("camera", cname, "clear spot", chosen, "rock hides", hide)
        cov = {d: [] for d in spec["dragons"]}
        for k in range(F):
            for d in spec["dragons"]:
                cov[d].append(FR.coverage(mats[k], lenses[k], bone_points(rigs_np[d], a + k - F0)))
        key_camera(cam, mats, lenses, (a, b))
        rep[cname] = {"lens": [round(float(lenses[0]), 1), round(float(lenses[-1]), 1)],
                      "moved_m": round(float(np.linalg.norm(mats[0][:3, 3] - np.array(M0[:3, 3]))), 2),
                      "travel_m": round(float(np.linalg.norm(mats[-1][:3, 3] - mats[0][:3, 3])), 2),
                      "min_cover": {d: round(float(min(v)), 2) for d, v in cov.items()},
                      "rock_hides_mean_max": [round(hide[0], 3), round(hide[1], 3)],
                      "mean_cover": {d: round(float(np.mean(v)), 2) for d, v in cov.items()}}
        log("camera", cname, rep[cname])
    return rep


def offstage_storm(sc, srig, storm_new, cams=("Cam_Shot1", "Cam_Shot2"), until=96, dist=25.0):
    """The storyboard shows the storm dragon first in shot 3. Its hover spot sat inside the wide shot's
    view, so for the frames before shot 3 the storm dragon waits out of view: moved along the wide
    camera's left by `dist`. The jump falls on the cut to shot 3, where no camera that sees it is
    live. Coverage of both early cameras is checked after."""
    cam = sc.objects[cams[0]]
    sc.frame_set(1)
    right = np.array(cam.matrix_world)[:3, 0]
    right[2] = 0
    right /= np.linalg.norm(right)
    off = -right * dist
    W = storm_new.W.copy()
    for k, f in enumerate(range(F0, until + 1)):
        W[k, :, :3, 3] += off
        RR.key_pose(srig, {n: W[k, storm_new.i[n]] for n in storm_new.names}, f)
    # the jump back on stage happens at frame 96.5, not across 96 to 97, so the motion blur of the
    # first frame of shot 3 (which looks back to 96.75) shows no ghost of the storm dragon sliding in
    # (first full render had one)
    RR.key_pose(srig, {n: storm_new.W[until + 1 - F0, storm_new.i[n]] for n in storm_new.names}, until + 0.5)
    ad = srig.animation_data
    from bpy_extras import anim_utils
    for fc in anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves:
        for kp in fc.keyframe_points:
            if abs(kp.co.x - until) < 1e-3:
                kp.interpolation = "CONSTANT"
    moved = MP.Rig(storm_new.names, W, storm_new.rest, storm_new.parent, storm_new.lengths)
    cover = {}
    for cname in cams:
        c = sc.objects[cname]
        vals = []
        for f in range(F0, until + 1):
            sc.frame_set(f)
            live = [m for m in sorted(sc.timeline_markers, key=lambda m: m.frame) if m.frame <= f]
            if not live or live[-1].camera != c:
                continue
            vals.append(FR.coverage(np.array(c.matrix_world), c.data.lens, bone_points(moved, f - F0)))
        cover[cname] = round(float(max(vals)), 3) if vals else None
    return moved, {"offset_m": off.round(2).tolist(), "storm_on_screen_max": cover}


def fix_plan(path):
    plan = json.load(open(path))
    for sh in plan["shots"]:
        if sh["name"] == "s04_launch":
            sh["dragons"] = ["fire", "storm"]
            sh["note"] = "both dragons fly at each other (storyboard: 'both dragons'); the camera stands back so both stay in"
        if sh["name"] == "s10_fall":
            sh["frame"] = 470
            sh["note"] = ("frame 470: end of the slow pull back to wide (storyboard: 'slow pull back to wide'), "
                          "fire falling and storm above both in view")
            sh.pop("frame_fixed", None)
    json.dump(plan, open(path, "w"), indent=1)
    return plan


def main():
    base, out = arg("--base"), arg("--out")
    bpy.ops.wm.open_mainfile(filepath=base)
    sc = bpy.context.scene
    meshes_hidden(True)
    frig, srig = bpy.data.objects["Fire_Rig"], bpy.data.objects["Storm_Rig"]
    log("constraints", {pb.name: [c.type for c in pb.constraints] for pb in srig.pose.bones if pb.constraints})
    report = {}
    storm_np = sample(srig)
    log("storm sampled")
    storm_new, report["storm"] = storm_motion(srig, storm_np)
    log("storm keyed", report["storm"])
    if not flag("--no-flex"):
        report["fire_flex_deg_mean"] = fire_motion(frig)
        log("fire flexed")
    fire_np = sample(frig)
    storm_np2 = sample(srig)
    rigs_np = {"fire": fire_np, "storm": storm_np2}
    if not flag("--no-cams"):
        report["cameras"] = cameras(sc, rigs_np)
        rigs_np["storm"], report["storm_offstage"] = offstage_storm(sc, srig, rigs_np["storm"])
        log("storm offstage", report["storm_offstage"])
    np.savez_compressed(out.replace(".blend", "_bones.npz"),
                        **{k + "_world": v.W.astype(np.float32) for k, v in rigs_np.items()},
                        **{k + "_names": np.array(v.names) for k, v in rigs_np.items()},
                        **{k + "_rest": v.rest for k, v in rigs_np.items()},
                        **{k + "_parent": np.array(v.parent) for k, v in rigs_np.items()},
                        **{k + "_len": np.array([v.lengths[n] for n in v.names]) for k, v in rigs_np.items()})
    plan_path = arg("--plan", os.path.join(ROOT, "plans/env_dragon_peak.json"))
    fix_plan(plan_path)
    # motion blur: fast moves smear like a real camera instead of jumping between frames
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    meshes_hidden(False)
    sc.frame_set(F0)
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    json.dump(report, open(out.replace(".blend", "_report.json"), "w"), indent=1)
    log("saved", out)


if __name__ == "__main__":
    main()
