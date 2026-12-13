"""Motion polish for keyed animation: turn blocked keys into smooth motion, headless, and measure it.

Blender already ships good curve tools in its Graph Editor: the Butterworth smoothing filter (added
in Blender 4.0 by Christoph Lendenfeld, GPL like Blender itself), Gaussian smooth, ease and blend to
neighbour (several of these began life in the free AnimAide add-on by aresdevo). They are made for a
person dragging a slider in the Graph Editor, so they refuse to run from a plain bpy script: their
poll needs a Graph Editor. This module is the thin layer that lets a script use them:

- ``graph_editor()``: turns the biggest area of bpy's own background window into a Graph Editor and
  returns a context override, so ``bpy.ops.graph.*`` runs headless.
- ``bake_to_ones(ob, a, b)``: keys every frame from a to b with what the curves give there (a
  blocked shot on twos or with keys 4 frames apart becomes a pose on every frame).
- ``butterworth(ob, a, b, hold=..., ...)``: Blender's Butterworth filter on the keys between a and b,
  except the frames in ``hold`` (a hit, a foot plant), which keep their values; the filter blends in
  and out around each held frame.
- ``quat_fix(ob)``: smoothing a quaternion one number at a time can leave it a little off unit
  length; this keeps each key's quaternion on the same side as the last and of length one.
- ``jolts(scene, frames, rigs, bones)``: how jerky a move is. For each bone point it takes the second
  difference of its world position, p(f+1) - 2 p(f) + p(f-1): how much the step it takes changes from
  one frame to the next. Smooth motion keeps this small even when fast; a jolt, a snap or a pose
  that pops in makes it big. It also counts pops the way the motion eye does (a point leaving the
  smooth path through its two neighbours on each side by more than a threshold).

    python -m openblendeye.curve_polish --blend scene.blend --frames 1 240 --rigs Rig --out out
        (writes jolts.json and jolts.txt; with --smooth it also smooths every curve on the rigs
        between the frames and saves the result as smoothed.blend)
"""

import argparse
import json
import math
import os
import sys

import bpy
import numpy as np


def fcurves(ob):
    ad = ob.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "layers") and len(act.layers):
        return [c for lay in act.layers for st in lay.strips for cb in st.channelbags for c in cb.fcurves]
    return list(getattr(act, "fcurves", []))


def graph_editor():
    """A context override with a Graph Editor, usable in background mode."""
    win = bpy.context.window_manager.windows[0]
    scr = win.screen
    area = max(scr.areas, key=lambda a: a.width * a.height)
    if area.type != "GRAPH_EDITOR":
        area.type = "GRAPH_EDITOR"
    space = area.spaces.active
    space.dopesheet.show_only_selected = True    # only the object being smoothed, never the cameras
    space.dopesheet.show_hidden = True
    region = [r for r in area.regions if r.type == "WINDOW"][0]
    return dict(window=win, screen=scr, area=area, region=region)


def _only(ob):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    if ob.type == "ARMATURE":
        for pb in ob.pose.bones:          # Blender 5 keeps selection on the pose bone
            pb.select = True


def bake_to_ones(ob, a, b, curves=None, interp="BEZIER"):
    """Key every frame from a to b (inclusive) with the curves' own values there."""
    for fc in curves or fcurves(ob):
        vals = [(f, fc.evaluate(f)) for f in range(a, b + 1)]
        for f, v in vals:
            fc.keyframe_points.insert(f, v, options={"FAST"})
        for kp in fc.keyframe_points:
            if a <= kp.co[0] <= b:
                kp.interpolation = interp
                kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
        fc.update()


def _deselect_all_keys():
    """New keys come in selected, and the Graph Editor's operators work on every selected key it can
    see. Clear every key in every action first, so a smooth never reaches another object's curves
    (a camera's shake, a second rig's channels the caller left out)."""
    for act in bpy.data.actions:
        if hasattr(act, "layers") and len(act.layers):
            fcs = [c for lay in act.layers for st in lay.strips for cb in st.channelbags for c in cb.fcurves]
        else:
            fcs = list(getattr(act, "fcurves", []))
        for fc in fcs:
            fc.select = False
            for kp in fc.keyframe_points:
                kp.select_control_point = kp.select_left_handle = kp.select_right_handle = False


def select_keys(ob, a, b, hold=(), curves=None):
    """Select the keys between a and b except the held frames; returns the curves touched."""
    _deselect_all_keys()
    hold = set(int(h) for h in hold)
    chosen = set((c.data_path, c.array_index) for c in curves) if curves is not None else None
    touched = []
    for fc in fcurves(ob):
        on = chosen is None or (fc.data_path, fc.array_index) in chosen
        fc.select = on
        n = 0
        for kp in fc.keyframe_points:
            f = int(round(kp.co[0]))
            s = on and a <= f <= b and f not in hold
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = s
            n += s
        if on and n:
            touched.append(fc)
    return touched


def butterworth(ob, a, b, hold=(), cutoff=3.0, order=4, blend=1.0, blend_in_out=2, curves=None):
    """Blender's Butterworth filter (Graph Editor > Key > Smooth > Butterworth Smooth) on the keys
    between a and b, keeping the frames in hold as they are. cutoff in Hz: lower is smoother (at
    24 fps, 3 Hz keeps a wing beat of 8 frames and takes out what changes faster)."""
    _only(ob)
    touched = select_keys(ob, a, b, hold, curves)
    if not touched:
        return 0
    ctx = graph_editor()
    with bpy.context.temp_override(**ctx):
        bpy.ops.graph.butterworth_smooth(cutoff_frequency=cutoff, filter_order=order, samples_per_frame=1,
                                         blend=blend, blend_in_out=blend_in_out)
    for fc in touched:
        for kp in fc.keyframe_points:
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = False
        fc.update()
    return len(touched)


def quat_fix(ob, a, b):
    """After smoothing quaternions one channel at a time: same hemisphere as the frame before and
    unit length on every key between a and b."""
    if ob.type != "ARMATURE":
        return
    groups = {}
    for fc in fcurves(ob):
        if fc.data_path.endswith("rotation_quaternion"):
            groups.setdefault(fc.data_path, [None] * 4)[fc.array_index] = fc
    for path, fcs in groups.items():
        if None in fcs:
            continue
        frames = sorted({int(round(kp.co[0])) for kp in fcs[0].keyframe_points if a <= kp.co[0] <= b})
        prev = None
        for f in frames:
            q = np.array([fc.evaluate(f) for fc in fcs])
            n = np.linalg.norm(q)
            if n < 1e-6:
                continue
            q = q / n
            if prev is not None and np.dot(prev, q) < 0:
                q = -q
            prev = q
            for i, fc in enumerate(fcs):
                fc.keyframe_points.insert(f, float(q[i]), options={"FAST", "REPLACE"})
        for fc in fcs:
            fc.update()


# ----------------------------------------------------------------------------- measuring


def tracks(scene, frames, rigs, bones=None):
    """{(rig, bone, end): array (frames x 3)} world positions."""
    out = {}
    for f in frames:
        scene.frame_set(f)
        for rig in rigs:
            ob = bpy.data.objects[rig]
            M = ob.matrix_world
            for pb in ob.pose.bones:
                if bones and pb.name not in bones.get(rig, [pb.name]):
                    continue
                for end in ("head", "tail"):
                    p = M @ getattr(pb, end)
                    out.setdefault((rig, pb.name, end), []).append((p.x, p.y, p.z))
    return {k: np.array(v) for k, v in out.items()}


def jolts(scene, frames, rigs, bones=None, spans=None, pop_threshold=0.02, T=None):
    """Per rig and per span of frames: the biggest jolt (second difference, cm) with its frame and
    bone, the mean of each point's biggest jolt, and the pops. Frames must be consecutive."""
    T = T if T is not None else tracks(scene, frames, rigs, bones)
    frames = list(frames)
    spans = spans or [(frames[0], frames[-1])]
    res = {}
    for rig in rigs:
        keys = [k for k in T if k[0] == rig]
        P = np.stack([T[k] for k in keys])                   # points x frames x 3
        J = np.zeros(P.shape[:2])
        J[:, 1:-1] = np.linalg.norm(P[:, 2:] - 2 * P[:, 1:-1] + P[:, :-2], axis=2)
        miss = np.zeros(P.shape[:2])
        pred = (-P[:, :-4] + 4 * P[:, 1:-3] + 4 * P[:, 3:-1] - P[:, 4:]) / 6
        miss[:, 2:-2] = np.linalg.norm(P[:, 2:-2] - pred, axis=2)
        for a, b in spans:
            i0, i1 = frames.index(max(a, frames[1])), frames.index(min(b, frames[-2]))
            sub = J[:, i0:i1 + 1]
            k, i = np.unravel_index(int(np.argmax(sub)), sub.shape)
            pm = miss[:, i0:i1 + 1]
            pop_frames = sorted({frames[i0 + j] for j in np.where((pm > pop_threshold).any(0))[0]})
            res.setdefault(rig, []).append(dict(
                span=[a, b], max_jolt_cm=round(float(sub[k, i]) * 100, 2), frame=frames[i0 + i],
                bone=f"{keys[k][1]} {keys[k][2]}", mean_peak_jolt_cm=round(float(sub.max(1).mean()) * 100, 3),
                p95_jolt_cm=round(float(np.percentile(sub, 95)) * 100, 3),
                pop_frames=len(pop_frames), worst_pop_cm=round(float(pm.max()) * 100, 2)))
    return res


def jolt_lines(res, title=""):
    lines = [title] if title else []
    for rig, rows in res.items():
        lines.append(f"{rig}:")
        for r in rows:
            lines.append(f"  frames {r['span'][0]}-{r['span'][1]}: biggest jolt {r['max_jolt_cm']:.1f} cm "
                         f"(frame {r['frame']}, {r['bone']}), 95% of jolts under {r['p95_jolt_cm']:.2f} cm, "
                         f"{r['pop_frames']} frames with a pop over 2 cm (worst {r['worst_pop_cm']:.1f} cm)")
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--blend", required=True)
    ap.add_argument("--frames", type=int, nargs=2, required=True)
    ap.add_argument("--rigs", nargs="+", required=True)
    ap.add_argument("--out", default="out")
    ap.add_argument("--smooth", action="store_true")
    ap.add_argument("--cutoff", type=float, default=3.0)
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else None)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    scene = bpy.context.scene
    os.makedirs(a.out, exist_ok=True)
    frames = list(range(a.frames[0], a.frames[1] + 1))
    if a.smooth:
        for rig in a.rigs:
            ob = bpy.data.objects[rig]
            bake_to_ones(ob, *a.frames)
            butterworth(ob, *a.frames, cutoff=a.cutoff)
            quat_fix(ob, *a.frames)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(a.out, "smoothed.blend"), compress=True)
    res = jolts(scene, frames, a.rigs)
    json.dump(res, open(os.path.join(a.out, "jolts.json"), "w"), indent=1)
    lines = jolt_lines(res, f"Jolts, frames {frames[0]}-{frames[-1]}")
    open(os.path.join(a.out, "jolts.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
