"""Tyre smoke from Blender's own fluid solver (Mantaflow), in place of hand-made puffs.

Two small emitters ride the rear tyres. They only pour smoke while the tyres slide
(the drift's own slip number), and they throw it backward the way a spinning tyre
does. A domain box covers the part of the hairpin where the car slides. The
simulation is baked once on one machine (the Legion) and read back for every frame.
"""
import math
import os

import bpy
import numpy as np
from mathutils import Vector


def _hex(h):
    h = h.lstrip("#")
    return tuple((int(h[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)


def _keys(ob, path, values, frames, index=-1, constant=False):
    for f, v in zip(frames, values):
        if index >= 0:
            getattr(ob, path)[index] = v
            ob.keyframe_insert(path, index=index, frame=f)
        else:
            setattr(ob, path, v)
            ob.keyframe_insert(path, frame=f)


def emitters(run, d, sv):
    """Two smoke sources following the rear tyres, pouring only while they slide."""
    obs = []
    vel_xy = np.gradient(run.xy, run.dt, axis=0)
    for tag in ("RL", "RR"):
        me = bpy.data.meshes.new(f"FX_V2_Emit_{tag}")
        ob = bpy.data.objects.new(f"FX_V2_Emit_{tag}", me)
        bpy.context.scene.collection.objects.link(ob)
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=sv.get("emit_r", 0.3))
        bm.to_mesh(me)
        bm.free()
        ob.hide_render = True
        ob.display_type = "WIRE"
        mod = ob.modifiers.new("Fluid", "FLUID")
        mod.fluid_type = "FLOW"
        fs = mod.flow_settings
        fs.flow_type = "SMOKE"
        fs.flow_behavior = "INFLOW"
        fs.flow_source = "MESH"
        fs.surface_distance = sv.get("surface_distance", 0.6)
        fs.smoke_color = _hex(d["colour"])[:3]
        fs.temperature = sv.get("temperature", 0.6)
        fs.use_initial_velocity = True
        fs.velocity_factor = d["carry"]
        fs.subframes = sv.get("subframes", 1)
        for i in range(run.n):
            f = i + 1
            p = run.wheel_world(i, tag)
            p.z = run.road.height_at(p.x, p.y) + 0.25
            ob.location = p
            ob.keyframe_insert("location", frame=f)
            s = float(run.slip[i])
            on = s >= 0.15
            fs.density = sv.get("density", 1.0) * min(1.0, s) if on else 0.0
            fs.keyframe_insert("density", frame=f)
            loc, rot = run.root_matrix(i)
            fwd = rot.to_matrix() @ Vector((1, 0, 0))
            v = -fwd * d["throw"] * s * sv.get("throw_k", 0.5) + Vector((0, 0, 0.4))
            fs.velocity_coord = v if on else Vector((0, 0, 0))
            fs.keyframe_insert("velocity_coord", frame=f)
        if ob.animation_data and ob.animation_data.action:
            _linear(ob.animation_data.action)
        obs.append(ob)
    return obs


def _linear(action):
    try:
        bags = [cb for l in action.layers for s in l.strips for cb in s.channelbags]
        curves = [c for b in bags for c in b.fcurves]
    except Exception:
        curves = list(getattr(action, "fcurves", []))
    for c in curves:
        for k in c.keyframe_points:
            k.interpolation = "LINEAR"


def domain(run, sv, cache_dir, f_start, f_end):
    """A box over the slide, a little wider than the smoke can drift."""
    P = []
    for i in range(run.n):
        if run.slip[i] >= 0.15:
            for tag in ("RL", "RR"):
                P.append(tuple(run.wheel_world(i, tag)))
    P = np.array(P)
    m = sv.get("margin", 7.0)
    lo = P.min(0) - np.array([m, m, 1.0])
    hi = P.max(0) + np.array([m, m, sv.get("height", 9.0)])
    lo[2] = min(lo[2], min(run.road.height_at(x, y) for x, y, _ in P[::7]) - 0.5)
    size = hi - lo
    me = bpy.data.meshes.new("FX_V2_SmokeDomain")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("FX_V2_SmokeDomain", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = Vector((lo + hi) / 2)
    ob.scale = Vector(size)
    mod = ob.modifiers.new("Fluid", "FLUID")
    mod.fluid_type = "DOMAIN"
    ds = mod.domain_settings
    ds.domain_type = "GAS"
    ds.resolution_max = sv.get("resolution", 160)
    ds.use_adaptive_domain = sv.get("adaptive", True)
    ds.adapt_margin = 4
    ds.adapt_threshold = 0.005
    ds.alpha = sv.get("alpha", 0.25)          # density buoyancy: heavy-ish smoke hangs low
    ds.beta = sv.get("beta", 0.6)             # heat lifts it
    ds.vorticity = sv.get("vorticity", 0.25)
    ds.use_dissolve_smoke = True
    ds.dissolve_speed = sv.get("dissolve", 90)
    ds.use_dissolve_smoke_log = True
    ds.use_noise = sv.get("noise", True)
    ds.noise_scale = sv.get("noise_scale", 2)
    ds.noise_strength = sv.get("noise_strength", 1.2)
    ds.time_scale = 1.0
    ds.use_collision_border_bottom = True
    ds.cache_type = "ALL"
    ds.cache_data_format = "OPENVDB"
    ds.cache_noise_format = "OPENVDB"
    ds.openvdb_cache_compress_type = "BLOSC"
    ds.cache_directory = cache_dir
    ds.cache_frame_start = f_start
    ds.cache_frame_end = f_end
    # wind from the plan blows the smoke gently down the valley
    w = sv.get("wind", None)
    if w:
        ds.gravity = (w[0], w[1], -9.81)
    ds.use_slice = False
    ob.data.materials.append(material(sv, run.d["smoke"]))
    return ob, {"size_m": [round(float(s), 1) for s in size], "voxel_m": round(float(max(size)) / ds.resolution_max, 3)}


def material(sv, d):
    mat = bpy.data.materials.new("OBE_V2_Smoke")
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    nt.links.new(pv.outputs[0], out.inputs["Volume"])
    pv.inputs["Color"].default_value = _hex(d["colour"])
    pv.inputs["Density"].default_value = sv.get("shade_density", 3.0)
    pv.inputs["Anisotropy"].default_value = d.get("anisotropy", 0.45)
    pv.inputs["Absorption Color"].default_value = (0.85, 0.82, 0.78, 1)
    return mat


def apply(plan, run, cache_dir, bake=False):
    """Mantaflow tyre smoke. bake=True runs the solver here (slow, do it on one machine)."""
    d = run.d["smoke"]
    sv = plan.get("v2", {}).get("smoke", {})
    # the old hand-made smoke stays in the file but leaves the picture
    for ob in bpy.data.objects:
        if ob.name.startswith("FX_Smoke"):
            ob.hide_render = True
            ob.hide_viewport = True
    slip_frames = [i + 1 for i in range(run.n) if run.slip[i] >= 0.15]
    if not slip_frames:
        return {"smoke": "no sliding, no smoke"}
    f0 = max(1, slip_frames[0] - 2)
    f1 = bpy.context.scene.frame_end
    em = emitters(run, d, sv)
    dom, info = domain(run, sv, os.path.abspath(cache_dir), f0, f1)
    rep = {"smoke": "mantaflow", "frames": [f0, f1], **info}
    if bake:
        bpy.context.view_layer.objects.active = dom
        for o in bpy.context.selected_objects:
            o.select_set(False)
        dom.select_set(True)
        import time
        t = time.time()
        with bpy.context.temp_override(object=dom, active_object=dom):
            r = bpy.ops.fluid.bake_all()
        rep["bake"] = str(r)
        rep["bake_s"] = round(time.time() - t, 1)
    return rep
