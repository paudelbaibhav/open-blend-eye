"""Scene diff: what really changed between two versions of a .blend file.

Takes a snapshot of each file (objects, where they stand, their size, point counts, how far the
points moved, modifiers, materials, bones and their rest pose, animation keys, cameras, timeline
markers, frame range) and lists the differences in plain words, biggest first. Use it after any
fix to check that the fix touched only what it should, for example that a wing fix moved the wing
points and not the feet, and changed no keys.

Idea from blender-mcp (Siddharth Ahuja, MIT up to v2.3.4), whose world-state snapshot gives an AI
a compact before/after view of a scene. This is our own code: it works on two saved files with no
running Blender session, compares meshes point by point (where the point count is the same) and
reports which parts of a mesh moved.

    python -m openblendeye.scene_diff --before a.blend --after b.blend [--out out/diff]
"""

import json
import os
import sys

import numpy as np

MOVE_M = 1e-4       # a point counts as moved past 0.1 mm
SHAPE_M = 2e-3      # for a rebuilt mesh: new surface over 2 mm from any old point counts as changed
REGIONS = 6         # moved points are reported by region along the mesh's longest side


def snapshot(log=None):
    """Everything worth comparing in the open file. Mesh points are kept as arrays."""
    import bpy
    sc = bpy.context.scene
    snap = {"scene": {"name": sc.name, "frames": [sc.frame_start, sc.frame_end], "fps": sc.render.fps,
                      "resolution": [sc.render.resolution_x, sc.render.resolution_y],
                      "camera": sc.camera.name if sc.camera else None,
                      "markers": sorted((m.frame, m.name, m.camera.name if m.camera else None)
                                        for m in sc.timeline_markers)},
            "objects": {}, "points": {}, "actions": {}}
    for ob in bpy.data.objects:
        o = {"type": ob.type, "parent": ob.parent.name if ob.parent else None,
             "location": [round(v, 5) for v in ob.location],
             "rotation": [round(v, 5) for v in ob.rotation_euler],
             "scale": [round(v, 5) for v in ob.scale],
             "hidden": bool(ob.hide_render),
             "modifiers": [(m.name, m.type) for m in ob.modifiers],
             "materials": [s.material.name if s.material else None for s in ob.material_slots],
             "action": ob.animation_data.action.name if ob.animation_data and ob.animation_data.action else None}
        if ob.type == "MESH":
            me = ob.data
            o.update(points=len(me.vertices), faces=len(me.polygons),
                     shape_keys=[k.name for k in me.shape_keys.key_blocks] if me.shape_keys else [],
                     groups=len(ob.vertex_groups))
            co = np.empty(len(me.vertices) * 3, np.float32)
            me.vertices.foreach_get("co", co)
            snap["points"][ob.name] = co.reshape(-1, 3)
            o["size"] = [round(float(v), 4) for v in (np.ptp(snap["points"][ob.name], 0) if len(co) else [0, 0, 0])]
        elif ob.type == "ARMATURE":
            o["bones"] = {b.name: [round(v, 4) for v in list(b.head_local) + list(b.tail_local)]
                          for b in ob.data.bones}
        elif ob.type == "CAMERA":
            o["lens"] = round(ob.data.lens, 3)
        snap["objects"][ob.name] = o
    for act in bpy.data.actions:
        keys = 0
        curves = {}
        fcs = list(getattr(act, "fcurves", []) or [])
        if not fcs:                      # Blender 5 layered actions keep curves in channel bags
            for layer in getattr(act, "layers", []):
                for strip in layer.strips:
                    for bag in getattr(strip, "channelbags", []):
                        fcs += list(bag.fcurves)
        for fc in fcs:
            kp = fc.keyframe_points
            keys += len(kp)
            if len(kp):
                co = np.empty(len(kp) * 2, np.float32)
                kp.foreach_get("co", co)
                curves[f"{fc.data_path}[{fc.array_index}]"] = co.reshape(-1, 2)
        snap["actions"][act.name] = {"curves": curves, "keys": keys,
                                     "range": [round(v, 2) for v in act.frame_range]}
    return snap


def _regions(P, moved, d, regions=REGIONS):
    """Where on the mesh the points moved: along its longest side, in equal slices."""
    axis = int(np.argmax(np.ptp(P, 0)))
    names = "xyz"[axis]
    lo, hi = P[:, axis].min(), P[:, axis].max()
    edges = np.linspace(lo, hi, regions + 1)
    out = []
    for i in range(regions):
        sel = (P[:, axis] >= edges[i]) & (P[:, axis] <= edges[i + 1])
        m = sel & moved
        if m.any():
            out.append({"slice": f"{names} {edges[i]:.2f} to {edges[i + 1]:.2f} m", "moved": int(m.sum()),
                        "share": round(float(m.sum() / max(1, sel.sum())), 3), "most_cm": round(float(d[m].max()) * 100, 2)})
    return out


def diff(a, b):
    """Differences from snapshot a (before) to b (after), each with a size for sorting."""
    ch = []

    def add(weight, text, **kw):
        ch.append({"weight": float(weight), "say": text, **kw})
    for k in ("frames", "fps", "resolution", "camera", "markers"):
        if a["scene"][k] != b["scene"][k]:
            add(5, f"scene {k}: {a['scene'][k]} -> {b['scene'][k]}")
    A, B = a["objects"], b["objects"]
    for n in sorted(set(A) - set(B)):
        add(100, f"{n} ({A[n]['type'].lower()}) was removed")
    for n in sorted(set(B) - set(A)):
        add(100, f"{n} ({B[n]['type'].lower()}) was added")
    for n in sorted(set(A) & set(B)):
        x, y = A[n], B[n]
        for k in ("parent", "hidden", "modifiers", "materials", "action", "lens", "shape_keys", "groups"):
            if x.get(k) != y.get(k):
                add(20, f"{n}: {k} {x.get(k)} -> {y.get(k)}")
        dl = float(np.linalg.norm(np.subtract(y["location"], x["location"])))
        if dl > MOVE_M:
            add(50 * dl, f"{n} moved {dl * 100:.1f} cm")
        if max(abs(p - q) for p, q in zip(x["rotation"], y["rotation"])) > 1e-4:
            add(10, f"{n} turned: {x['rotation']} -> {y['rotation']} (radians)")
        if x["scale"] != y["scale"]:
            add(10, f"{n} scale {x['scale']} -> {y['scale']}")
        if x["type"] == "MESH":
            if (x["points"], x["faces"]) != (y["points"], y["faces"]):
                # rebuilt: match each new point to the nearest old point, so a change of shape shows
                # where it is even though the points are not the same ones
                P, Q = a["points"][n], b["points"][n]
                extra = {}
                say = (f"{n}: {x['points']:,} -> {y['points']:,} points, {x['faces']:,} -> {y['faces']:,} faces "
                       "(rebuilt")
                if len(P) and len(Q):
                    from scipy.spatial import cKDTree
                    d, _ = cKDTree(P).query(Q, workers=-1)
                    moved = d > SHAPE_M
                    say += (f"; {moved.mean():.1%} of the new surface is more than {SHAPE_M * 1000:.0f} mm "
                            f"from the old, most {d.max() * 100:.1f} cm")
                    if moved.any():
                        extra["regions"] = _regions(Q, moved, d)
                add(40, say + ")", **extra)
            else:
                P, Q = a["points"][n], b["points"][n]
                d = np.linalg.norm(Q - P, axis=1) if len(P) else np.zeros(0)
                moved = d > MOVE_M
                if moved.any():
                    add(30 + float(d.max()) * 100, f"{n}: {int(moved.sum()):,} of {len(P):,} points moved "
                        f"({moved.mean():.1%}), most {d.max() * 100:.1f} cm", regions=_regions(P, moved, d))
        if x["type"] == "ARMATURE":
            bx, by = x.get("bones", {}), y.get("bones", {})
            gone, new = sorted(set(bx) - set(by)), sorted(set(by) - set(bx))
            if gone:
                add(30, f"{n}: {len(gone)} bone(s) removed: {', '.join(gone[:8])}")
            if new:
                add(30, f"{n}: {len(new)} bone(s) added: {', '.join(new[:8])}")
            mv = [(bn, float(np.abs(np.subtract(bx[bn], by[bn])).max())) for bn in set(bx) & set(by)]
            mv = sorted([m for m in mv if m[1] > MOVE_M], key=lambda m: -m[1])
            if mv:
                add(25, f"{n}: {len(mv)} bone(s) moved in the rest pose, most {mv[0][0]} by {mv[0][1] * 100:.1f} cm")
    for n in sorted(set(a["actions"]) | set(b["actions"])):
        x, y = a["actions"].get(n), b["actions"].get(n)
        if x is None or y is None:
            add(30, f"action {n} was {'added' if x is None else 'removed'}")
            continue
        cx, cy = x["curves"], y["curves"]
        changed = []
        for c in set(cx) | set(cy):
            if c not in cx or c not in cy or cx[c].shape != cy[c].shape or np.abs(cx[c] - cy[c]).max() > 1e-5:
                changed.append(c)
        if changed or x["range"] != y["range"]:
            bones = sorted({c.split('"')[1] for c in changed if c.startswith('pose.bones["')})
            add(15 + len(changed) * 0.1, f"action {n}: {len(changed)} animation curve(s) changed, "
                f"keys {x['keys']} -> {y['keys']}, range {x['range']} -> {y['range']}"
                + (f"; bones: {', '.join(bones[:10])}" + (" ..." if len(bones) > 10 else "") if bones else ""))
    ch.sort(key=lambda c: -c["weight"])
    return ch


def words(ch, top=30):
    if not ch:
        return "no differences found"
    lines = [f"{len(ch)} difference(s), biggest first:"]
    for c in ch[:top]:
        lines.append("- " + c["say"])
        for r in c.get("regions", []):
            lines.append(f"    {r['slice']}: {r['moved']:,} points ({r['share']:.0%} of that slice), most {r['most_cm']} cm")
    if len(ch) > top:
        lines.append(f"... and {len(ch) - top} more (see diff.json)")
    return "\n".join(lines)


def compare(before, after):
    import bpy
    bpy.ops.wm.open_mainfile(filepath=before)
    a = snapshot()
    bpy.ops.wm.open_mainfile(filepath=after)
    b = snapshot()
    return diff(a, b)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv

    def arg(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default
    out = arg("--out", os.path.join("out", "diff"))
    os.makedirs(out, exist_ok=True)
    ch = compare(arg("--before"), arg("--after"))
    json.dump({"before": arg("--before"), "after": arg("--after"), "changes": ch},
              open(os.path.join(out, "diff.json"), "w"), indent=1)
    text = words(ch)
    open(os.path.join(out, "diff.txt"), "w").write(text + "\n")
    print(text)
    return ch


if __name__ == "__main__":
    main()
