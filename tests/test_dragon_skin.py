"""Check the dragon skin add-on on a small rigged tube with known answers.

A 2 m tube along +Y (head at y=0, tail at y=2; the dragons' spines run tail-ward along +Y) with a 4-bone chain and a part/main_bone attribute,
like our rigging script writes. The spine UV must:
  - give u that grows from head to tail at 1 m of u per metre of body in the middle (within 10%;
    the ends shrink a little from the smoothing),
  - give v round the tube about 2*pi*r long (the circumference, within 15%),
  - mark the top as dorsal (> 0.8) and the bottom as belly.
Then the node groups and both presets must build, and a material must land on every face.

    python tests/test_dragon_skin.py
"""

import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "addons"))


def tube(bpy):
    import bmesh

    me = bpy.data.meshes.new("Tube")
    bm = bmesh.new()
    r, n_ring, n_len = 0.3, 32, 60
    rings = []
    for i in range(n_len + 1):
        y = 2.0 * i / n_len
        rings.append([bm.verts.new((r * math.sin(2 * math.pi * k / n_ring), y, 1.0 + r * math.cos(2 * math.pi * k / n_ring)))
                      for k in range(n_ring)])
    for i in range(n_len):
        for k in range(n_ring):
            a, b = rings[i][k], rings[i][(k + 1) % n_ring]
            c, d = rings[i + 1][(k + 1) % n_ring], rings[i + 1][k]
            bm.faces.new((a, d, c, b))
    bm.to_mesh(me)
    bm.free()
    return me, r


def main():
    import bpy

    from obe_dragon_skin import materials, setup, spine_uv

    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm_data = bpy.data.armatures.new("Rig")
    arm = bpy.data.objects.new("Rig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    names = ["S00", "S01", "S02", "S03"]
    prev = None
    for k, nm in enumerate(names):
        b = arm_data.edit_bones.new(nm)
        b.head = (0, 0.5 * k, 1.0)
        b.tail = (0, 0.5 * (k + 1), 1.0)
        b.parent = prev
        b.use_connect = prev is not None
        prev = b
    h = arm_data.edit_bones.new("Head")
    h.head = (0, 0, 1.0)
    h.tail = (0, -0.3, 1.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    arm["kind"] = "long"
    arm["part_names"] = ["Body", "Head"]
    arm["bone_names"] = [b.name for b in arm_data.bones]
    me, r = tube(bpy)
    ob = bpy.data.objects.new("Tube", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = arm
    V = np.array([v.co[:] for v in me.vertices])
    bn = list(arm["bone_names"])
    mb = np.array([bn.index(names[min(int(y / 0.5), 3)]) for y in V[:, 1]], np.int32)
    a = me.attributes.new("main_bone", "INT", "POINT")
    a.data.foreach_set("value", mb)
    a = me.attributes.new("part", "INT", "POINT")
    a.data.foreach_set("value", np.zeros(len(V), np.int32))

    spine_uv.apply_to_object(ob, arm, log=lambda *x: None)
    uv = np.empty(len(me.loops) * 2)
    me.uv_layers["ScaleUV"].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    lv = np.array([l.vertex_index for l in me.loops])
    y = V[lv, 1]
    mid = (y > 0.5) & (y < 1.5)
    rate = np.polyfit(y[mid], uv[mid, 0], 1)[0]
    v_span = uv[:, 1].max() - uv[:, 1].min()
    head_u = uv[y < 0.05, 0].mean()
    tail_u = uv[y > 1.95, 0].mean()
    dorsal = np.array([d.value for d in me.attributes["dorsal"].data])
    belly = np.array([d.value for d in me.attributes["belly"].data])
    top = V[:, 2] > 1.0 + 0.95 * r
    bottom = V[:, 2] < 1.0 - 0.95 * r
    fails = []
    if not tail_u > head_u:
        fails.append(f"u should grow head to tail ({head_u:.2f} -> {tail_u:.2f})")
    if abs(rate - 1.0) > 0.1:
        fails.append(f"u grows {rate:.2f} m per metre in the middle, want 1.0")
    if abs(v_span - 2 * math.pi * r) > 0.15 * 2 * math.pi * r:
        fails.append(f"v span {v_span:.2f} m, want {2 * math.pi * r:.2f}")
    if dorsal[top].min() < 0.8:
        fails.append(f"top dorsal {dorsal[top].min():.2f}, want > 0.8")
    if belly[bottom].min() < 0.9:
        fails.append(f"bottom belly {belly[bottom].min():.2f}, want > 0.9")

    preset = dict(materials.STORM)
    preset["slots"] = {"skin": ["Body", "Head"]}
    preset.pop("fur_parts")
    stats, mats = setup.dress(ob, arm, preset, atlas=True, log=lambda *x: None)
    for p in (materials.FIRE, materials.STORM):
        materials.build(p)
    for ng in ("OBE Dragon Scales", "OBE Belly Plates", "OBE Creature Eye"):
        if ng not in bpy.data.node_groups:
            fails.append(f"node group {ng} missing")
    if stats["faces"].get("skin") != len(me.polygons):
        fails.append(f"skin on {stats['faces']} of {len(me.polygons)} faces")
    if stats["atlas"]["still_flat"]:
        fails.append(f"atlas left {stats['atlas']['still_flat']} faces flat")

    print(f"u rate {rate:.2f}, v span {v_span:.2f} m, head u {head_u:.2f}, tail u {tail_u:.2f}, "
          f"top dorsal {dorsal[top].min():.2f}, bottom belly {belly[bottom].min():.2f}, atlas {stats['atlas']}")
    if fails:
        print("FAIL: " + "; ".join(fails))
        sys.exit(1)
    print("PASS: spine UV, masks, node groups, presets and atlas")


if __name__ == "__main__":
    main()
