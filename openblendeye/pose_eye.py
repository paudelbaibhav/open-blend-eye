"""Pose eye: judges how bodies move through a whole film, from the bones alone (build log step 47).

The environment eye looks at one rendered still per shot, so it missed three things Baibhav and the
step 46 review saw in the moving preview. This eye reads every frame's bones and cameras instead:

- upright: a creature's body up (its rest up, carried by each bone's turn from rest) points at the
  sky. A frame where more than 30 % of the bones that lie flat point their back at the ground is a
  belly-up frame. Bones that point straight up or down are not counted (they cannot tell).
- flex: how much a chain bends and how much that bend changes over time. Per joint, the child
  bone's signed swing (side and up-down) in its parent's frame; liveliness is how far that swing
  moves over the film (its spread, in degrees). A log-stiff body scores low.
- wave: for a long body, whether the bend runs from head to tail: each joint's bend over time is
  matched against the next joint's, and the delay that fits best should be a frame or more toward
  the tail. The share of joints where it does is the wave score.
- coverage: for every frame of every shot (not just one still), the share of each planned dragon's
  bones inside the frame. A shot passes when each planned dragon is in view on 90 % of its frames;
  "in view" is 85 % of the bones for a wide shot, 70 % medium, 45 % low and 35 % close.
- line of sight: the share of a planned dragon's in-frame bones that the set's rock hides from the
  camera (a ray from the camera to each bone point). A shot fails where rock hides more than a third
  of a dragon on more than a tenth of its frames (the first full step 47 render had a camera behind
  a rock pillar for part of the apart shot, which the bone coverage could not see).
- plan check: a dragon that is not in a shot's plan but passes close to the camera, or crosses the
  middle of the frame while in view, during that shot is flagged, because the plan (not the camera) may be wrong.

    python -m openblendeye.pose_eye --blend film.blend --plan plans/env_dragon_peak.json --out eye.json
"""

import json
import math
import os
import sys

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from openblendeye import framer as FR  # noqa: E402
from openblendeye import motion_polish as MP  # noqa: E402

CHAINS = {
    "storm": {"upright": [f"S{i:02d}" for i in range(28)] + ["Tuft"],
              "flex": [f"S{i:02d}" for i in range(28)] + ["Tuft"], "wave": True},
    "fire": {"upright": ["Chest", "Hips"],
             "flex": ["Neck1", "Neck2", "Neck3", "Neck4", "Head"], "flex2": ["Hips"] + [f"Tail{i}" for i in range(1, 8)] + ["Spade"],
             "wave": False},
}
# share of a dragon's bones that must be in frame, by shot kind: a close or low shot crops the body
IN_VIEW = {"wide": 0.85, "medium": 0.7, "close": 0.35, "low": 0.45}
# where each dragon's eyes should be: the head bone's +Y is the muzzle; it should point at the foe
GAZE = {"storm": ("Head", "fire", "Chest"), "fire": ("Head", "storm", "S04")}
GAZE_OK_DEG = 60.0     # muzzle within this of the foe reads as "looking at him"
GAZE_UP_DEG = 50.0     # muzzle pitched up past this reads as "staring at the sky"
LIVELY_DEG = {"storm": 10.0, "fire": 8.0}   # joint swing spread that reads as a loose, living body (set from the step 46 preview, which read stiff on screen)


def upright_score(rig, chain):
    share, _, _ = MP.belly_up_share(rig, chain)
    bad = share > 0.3
    return {"belly_up_frames": int(bad.sum()), "belly_up_share_mean": round(float(share.mean()), 3),
            "worst_frames": [int(f) + 1 for f in np.argsort(-share)[:5] if share[f] > 0.3],
            "score": round(100.0 * (1 - bad.mean()), 1)}


def bends(rig, chain):
    """(F, J) angle in degrees between neighbouring bones of the chain."""
    Y = np.stack([rig.W[:, rig.i[n], :3, 1] for n in chain], 1)
    Y /= np.linalg.norm(Y, axis=2, keepdims=True)
    c = np.clip((Y[:, :-1] * Y[:, 1:]).sum(2), -1, 1)
    return np.degrees(np.arccos(c))


def signed_side_bend(rig, chain):
    """(F, J) sideways bend in degrees (signed: left/right of the body's own up), for the wave."""
    out = []
    for j in range(len(chain) - 1):
        a, b = rig.i[chain[j]], rig.i[chain[j + 1]]
        Ya, Yb = rig.W[:, a, :3, 1], rig.W[:, b, :3, 1]
        Za = rig.W[:, a, :3, 2]
        side = np.cross(Ya, Za)
        out.append(np.degrees(np.arcsin(np.clip((Yb * side).sum(1), -1, 1))))
    return np.stack(out, 1)


def joint_swing(rig, chain):
    """(F, J, 2) signed bend of each child bone in its parent's frame (sideways, up-down), degrees.
    Signed, so a tail swinging left-right through straight counts its whole swing (an unsigned
    angle folds that swing in half)."""
    out = []
    for j in range(len(chain) - 1):
        a, b = rig.i[chain[j]], rig.i[chain[j + 1]]
        Ra = rig.W[:, a, :3, :3]
        Yb = rig.W[:, b, :3, 1]
        Yb = Yb / np.linalg.norm(Yb, axis=1, keepdims=True)
        v = np.einsum("fji,fj->fi", Ra, Yb)            # child direction in parent's frame
        out.append(np.degrees(np.arcsin(np.clip(v[:, [0, 2]], -1, 1))))
    return np.stack(out, 1)


def flex_score(rig, chain, lively):
    B = bends(rig, chain)
    S = joint_swing(rig, chain)
    spread = np.sqrt((S.std(0) ** 2).sum(1))
    lv = float(np.median(spread))
    return {"bend_mean_deg": round(float(B.mean()), 1), "bend_spread_deg": round(lv, 2),
            "score": round(min(100.0, 100.0 * lv / lively), 1)}


def wave_score(rig, chain, max_lag=6):
    S = signed_side_bend(rig, chain)
    S = S - S.mean(0)
    ok, lags = 0, []
    for j in range(S.shape[1] - 1):
        a, b = S[:, j], S[:, j + 1]
        best, bl = -2, 0
        for lag in range(-max_lag, max_lag + 1):
            x = a[max(0, -lag):len(a) - max(0, lag)]
            y = b[max(0, lag):len(b) - max(0, -lag)]
            if x.std() < 1e-6 or y.std() < 1e-6:
                continue
            r = float(np.corrcoef(x, y)[0, 1])
            if r > best:
                best, bl = r, lag
        lags.append(bl)
        ok += bl >= 1 and best > 0.3
    share = ok / max(1, len(lags))
    return {"joints_tail_follows": round(share, 2), "median_lag_frames": float(np.median(lags)),
            "score": round(min(100.0, 100.0 * share / 0.6), 1)}


def gaze_score(rigs, d, frames):
    """Does the dragon look at its foe? Share of fight frames where the muzzle points within
    GAZE_OK_DEG of the other dragon and is not pitched up at the sky. 80% of frames = 100."""
    head, foe, foe_bone = GAZE[d]
    r, o = rigs[d], rigs[foe]
    h = r.i[head]
    Y = r.W[frames, h, :3, 1]
    t = o.W[frames, o.i[foe_bone], :3, 3] - r.W[frames, h, :3, 3]
    t = t / np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-6)
    ang = np.degrees(np.arccos(np.clip((Y * t).sum(1), -1, 1)))
    pitch = np.degrees(np.arcsin(np.clip(Y[:, 2], -1, 1)))
    ok = (ang < GAZE_OK_DEG) & (pitch < GAZE_UP_DEG)
    return {"looks_at_foe_share": round(float(ok.mean()), 3),
            "median_off_deg": round(float(np.median(ang)), 1),
            "sky_share": round(float((pitch >= GAZE_UP_DEG).mean()), 3),
            "score": round(min(100.0, 100.0 * float(ok.mean()) / 0.8), 1)}


def fight_frames(rigs, markers, max_m=60.0):
    """Frames where both dragons are on stage (within max_m) and before the fall shot."""
    a, b = rigs["storm"], rigs["fire"]
    dist = np.linalg.norm(a.W[:, a.i["S04"], :3, 3] - b.W[:, b.i["Chest"], :3, 3], axis=1)
    end = len(dist)
    for f, cam in markers:
        if "fall" in cam.lower():
            end = min(end, f - 1)
    return np.array([k for k in range(end) if dist[k] < max_m])


def bone_points(rig, k):
    W = rig.W[k]
    L = np.array([rig.lengths[n] for n in rig.names])
    return np.vstack([W[:, :3, 3], W[:, :3, 3] + W[:, :3, 1] * L[:, None]])


def shot_ranges(markers, plan, last):
    """Each plan shot's frame range: from the camera cut at or before its frame to the next cut."""
    cuts = sorted(markers)
    out = {}
    for sh in plan["shots"]:
        f = sh["frame"]
        a = max([c for c, _ in cuts if c <= f] or [1])
        nxt = [c for c, _ in cuts if c > a]
        out[sh["name"]] = (a, (nxt[0] - 1) if nxt else last)
    return out


def coverage_and_plan(rigs, cams, lens, active, plan, ranges, near_m=10.0, bvh=None):
    shots = {}
    for sh in plan["shots"]:
        a, b = ranges[sh["name"]]
        rep = {"frames": [a, b], "dragons": {}, "unplanned": []}
        for d, rig in rigs.items():
            cov, near, centre, seen, hidden = [], 0, 0, 0, []
            for f in range(a, b + 1):
                cm = cams[active[f - 1]][f - 1]
                L = lens[active[f - 1]][f - 1]
                P = bone_points(rig, f - 1)
                cov.append(FR.coverage(cm, L, P))
                S = FR.project(cm, L, P)
                dist = np.linalg.norm(P - cm[:3, 3], axis=1).min()
                near += (dist < near_m) and cov[-1] > 0.2
                seen += cov[-1] > 0.3
                if bvh is not None and d in sh["dragons"]:
                    hidden.append(FR.blocked(bvh, cm, L, P[::3]))
                inner = (S[:, 2] > 0) & (np.abs(S[:, 0] - 0.5) < 0.25) & (np.abs(S[:, 1] - 0.5) < 0.25)
                centre += inner.mean() > 0.2
            cov = np.array(cov)
            n = len(cov)
            if d in sh["dragons"]:
                good = float((cov >= IN_VIEW.get(sh.get("kind"), 0.7)).mean())
                sc_ = min(100.0, 100.0 * good / 0.9)
                v = {"in_view_share": round(good, 2), "min_cover": round(float(cov.min()), 2)}
                if hidden:
                    hs = float((np.array(hidden) > 0.33).mean())
                    v["rock_hides_share"] = round(hs, 2)
                    if hs > 0.1:
                        sc_ = min(sc_, 100.0 * (1 - hs))
                v["score"] = round(sc_, 1)
                rep["dragons"][d] = v
            elif seen / n > 0.3 and (near / n > 0.15 or centre / n > 0.3):
                rep["unplanned"].append({"dragon": d, "in_view_share": round(seen / n, 2),
                                         "near_camera_share": round(near / n, 2),
                                         "mid_frame_share": round(centre / n, 2),
                                         "note": f"{d} dragon is in this shot's action but not in its plan"})
        sc = [v["score"] for v in rep["dragons"].values()] + [40.0] * len(rep["unplanned"])
        rep["score"] = round(float(np.mean(sc)), 1) if sc else 100.0
        shots[sh["name"]] = rep
    return shots


def judge(rigs, cams, lens, active, markers, plan, last, bvh=None):
    out = {"bodies": {}}
    for d, spec in CHAINS.items():
        rig = rigs[d]
        b = {"upright": upright_score(rig, spec["upright"]),
             "flex": flex_score(rig, spec["flex"], LIVELY_DEG[d])}
        if spec.get("flex2"):
            b["flex_tail"] = flex_score(rig, spec["flex2"], LIVELY_DEG[d])
        if spec.get("wave"):
            b["wave"] = wave_score(rig, spec["flex"])
        fr = fight_frames(rigs, markers)
        if len(fr) and d in GAZE:
            b["gaze"] = gaze_score(rigs, d, fr)
        b["score"] = round(float(np.mean([v["score"] for v in b.values()])), 1)
        out["bodies"][d] = b
    ranges = shot_ranges(markers, plan, last)
    out["shots"] = coverage_and_plan(rigs, cams, lens, active, plan, ranges, bvh=bvh)
    out["score_bodies"] = round(float(np.mean([v["score"] for v in out["bodies"].values()])), 1)
    out["score_shots"] = round(float(np.mean([v["score"] for v in out["shots"].values()])), 1)
    out["score"] = round((out["score_bodies"] + out["score_shots"]) / 2, 1)
    out["notes"] = notes(out)
    return out


def notes(rep):
    n = []
    for d, b in rep["bodies"].items():
        if b["upright"]["belly_up_frames"]:
            n.append(f"{d} dragon belly-up on {b['upright']['belly_up_frames']} frames (e.g. {b['upright']['worst_frames'][:3]})")
        for k in ("flex", "flex_tail"):
            if k in b and b[k]["score"] < 75:
                n.append(f"{d} dragon {'tail' if k == 'flex_tail' else 'body/neck'} stiff: joints bend only {b[k]['bend_spread_deg']} deg over the film")
        if "gaze" in b and b["gaze"]["score"] < 75:
            g = b["gaze"]
            n.append(f"{d} dragon looks at its foe on only {int(100 * g['looks_at_foe_share'])}% of fight frames "
                     f"(muzzle {g['median_off_deg']} deg off, sky-staring {int(100 * g['sky_share'])}%)")
        if "wave" in b and b["wave"]["score"] < 75:
            n.append(f"{d} dragon has no travelling wave: tail follows on {int(100 * b['wave']['joints_tail_follows'])}% of joints")
    for s, r in rep["shots"].items():
        for d, v in r["dragons"].items():
            if v.get("rock_hides_share", 0) > 0.1:
                n.append(f"{s}: rock hides the {d} dragon on {int(100 * v['rock_hides_share'])}% of frames")
            if v["in_view_share"] < 0.68:
                n.append(f"{s}: {d} dragon in view on only {int(100 * v['in_view_share'])}% of frames")
        for u in r["unplanned"]:
            n.append(f"{s}: {u['note']} (near camera {u['near_camera_share']}, mid-frame {u['mid_frame_share']})")
    return n


def sample_blend(path):
    """Bones and cameras of every frame from a .blend (meshes hidden, so it is quick)."""
    import bpy
    bpy.ops.wm.open_mainfile(filepath=path)
    sc = bpy.context.scene
    for o in sc.objects:
        if o.type in ("MESH", "CURVES", "VOLUME"):
            o.hide_viewport = True
    rigs = {d: bpy.data.objects[n] for d, n in (("fire", "Fire_Rig"), ("storm", "Storm_Rig"))}
    camobs = [o for o in sc.objects if o.type == "CAMERA"]
    W = {d: [] for d in rigs}
    cams = {c.name: [] for c in camobs}
    lens = {c.name: [] for c in camobs}
    active = []
    for f in range(sc.frame_start, sc.frame_end + 1):
        sc.frame_set(f)
        for d, r in rigs.items():
            W[d].append([np.array(pb.matrix) for pb in r.pose.bones])
        for c in camobs:
            cams[c.name].append(np.array(c.matrix_world))
            lens[c.name].append(c.data.lens)
        active.append(sc.camera.name)
    out = {}
    for d, r in rigs.items():
        names = [pb.name for pb in r.pose.bones]
        out[d] = MP.Rig(names, np.array(W[d]), [np.array(r.data.bones[n].matrix_local) for n in names],
                        [r.data.bones[n].parent.name if r.data.bones[n].parent else "" for n in names],
                        {n: r.data.bones[n].length for n in names})
    markers = [(m.frame, m.camera.name if m.camera else "") for m in sc.timeline_markers]
    return out, cams, lens, active, markers, sc.frame_end, FR.rock_bvh(FR.rock_objects(sc))


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]

    def arg(k, d=None):
        return a[a.index(k) + 1] if k in a else d

    rigs, cams, lens, active, markers, last, bvh = sample_blend(arg("--blend"))
    plan = json.load(open(arg("--plan")))
    rep = judge(rigs, cams, lens, active, markers, plan, last, bvh=bvh)
    json.dump(rep, open(arg("--out"), "w"), indent=1)
    print("POSE EYE", rep["score"], "bodies", rep["score_bodies"], "shots", rep["score_shots"])
    for t in rep["notes"]:
        print(" -", t)


if __name__ == "__main__":
    main()
