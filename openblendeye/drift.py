"""Drift: the car's run through the hairpin, worked out from simple driving physics, then keyed.

How a stunt coordinator would plan it, in the order the film needs it:

1. speed: fast on the approach, hard braking before the turn, a steady slide through it, full
   throttle out (the plan's speed keys, smoothed and integrated to distance along the road).
2. line: wide on entry, a flick the wrong way to load the car, the tail kicked out, the nose
   pointing at the inside of the hairpin through the whole bend, then straightened on exit.
3. what follows from that, not keyed by hand: the body pitches under braking and squats under power,
   rolls to the outside in the bend (a spring-damper on the measured accelerations), the front wheels
   counter-steer by the slide angle, the rear wheels spin faster than the road while sliding, the
   brake lights come on with the brakes, and smoke and rubber marks come from the rear tyres only
   where they slip.
4. cameras: six shots planned like a car commercial (establish, chase, low apex, side tracking,
   high wide, exit chase), each aimed by smoothed tracking so they lag a little like an operator.

Everything comes from plans/car_drift.json ("drift" and "shots").
"""

import math
import random

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector

from .car import NT, srgb


def smooth_keys(keys, t):
    """Monotone cubic (Fritsch-Carlson) through (time, value) keys."""
    k = np.array(keys, dtype=float)
    x, y = k[:, 0], k[:, 1]
    h = np.diff(x)
    d = np.diff(y) / h
    m = np.zeros_like(y)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(y) - 1):
        m[i] = 0.0 if d[i - 1] * d[i] <= 0 else 3 * (h[i - 1] + h[i]) / ((2 * h[i] + h[i - 1]) / d[i - 1] + (h[i] + 2 * h[i - 1]) / d[i])
    t = np.clip(t, x[0], x[-1])
    i = np.clip(np.searchsorted(x, t) - 1, 0, len(h) - 1)
    u = (t - x[i]) / h[i]
    h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
    return h00 * y[i] + h10 * h[i] * m[i] + h01 * y[i + 1] + h11 * h[i] * m[i + 1]


def spring(sig, dt, freq=1.6, damp=0.55):
    """Second-order follower: how a car body settles onto its springs."""
    w = 2 * math.pi * freq
    out = np.zeros_like(sig)
    x, v = sig[0], 0.0
    for i, s in enumerate(sig):
        a = w * w * (s - x) - 2 * damp * w * v
        v += a * dt
        x += v * dt
        out[i] = x
    return out


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


class Run:
    """The car's state at every frame."""

    def __init__(self, plan, road):
        d = plan["drift"]
        self.d = d
        self.fps = d["fps"]
        self.n = int(round(d["seconds"] * self.fps))
        dt = 1.0 / self.fps
        self.dt = dt
        # sub-steps for the physics, then sample frames
        sub = 8
        tt = np.arange(self.n * sub) * dt / sub
        v = smooth_keys(d["speed_keys"], tt)
        s = np.concatenate([[0], np.cumsum((v[1:] + v[:-1]) / 2 * dt / sub)])
        # place the run so the turn-in lands when the plan says
        t_in = d["turn_in_time"]
        s_in = road.s_arc0 + d["turn_in_offset"]
        s += s_in - np.interp(t_in, tt, s)
        self.t = tt[::sub]
        self.v = v[::sub]
        self.s = s[::sub]
        s_rel = self.s - road.s_arc0
        arc = road.s_arc1 - road.s_arc0
        # slide angle (deg): a flick to the right, the tail out through the bend, straightened after
        b = smooth_keys(d["slip_keys"], np.clip(s_rel / arc, -1.0, 2.0))
        wob = d.get("slip_wobble", 3.0) * np.sin(self.t * 2 * math.pi * 0.55) * ease((s_rel - 5) / 10) * ease((arc + 4 - s_rel) / 10)
        self.beta = np.radians(b + wob)
        lat = smooth_keys(d["line_keys"], np.clip(s_rel / arc, -1.0, 2.0))
        self.lat = lat
        P, H, Z = [], [], []
        for si, li in zip(self.s, lat):
            c, h = road.at(si)
            P.append((c[0] - math.sin(h) * li, c[1] + math.cos(h) * li))
            H.append(h)
        self.xy = np.array(P)
        self.path_h = np.unwrap(np.array(H))
        vel = np.gradient(self.xy, dt, axis=0)
        self.vel_h = np.unwrap(np.arctan2(vel[:, 1], vel[:, 0]))
        self.yaw = self.vel_h + self.beta
        sp = np.linalg.norm(vel, axis=1)
        acc_long = np.gradient(sp, dt)
        yaw_rate = np.gradient(self.vel_h, dt)
        acc_lat = sp * yaw_rate
        self.speed = sp
        self.acc_long = acc_long
        self.acc_lat = acc_lat
        # body on its springs: nose dives under braking, rolls to the outside of the bend
        self.pitch_b = spring(np.radians(-d["pitch_per_g"] * acc_long / 9.81), dt, 1.4, 0.5)
        self.roll_b = spring(np.radians(d["roll_per_g"] * acc_lat / 9.81), dt, 1.2, 0.45)
        # front wheels: steer into the bend, minus the counter-steer that holds the slide
        wb = plan["car"]["WB"]
        kappa = np.gradient(self.vel_h, self.s + 1e-6 * np.arange(self.n))
        steer = np.arctan(wb * kappa) - self.beta * d.get("countersteer", 0.92)
        lim = math.radians(d.get("steer_limit", 38))
        self.steer = spring(np.clip(steer, -lim, lim), dt, 3.5, 0.8)
        # slip: how hard the rear tyres are spinning past the road speed
        slide = np.clip((np.abs(np.degrees(self.beta)) - 6) / 20, 0, 1)
        power = np.clip(acc_long / 3.0, 0, 1) * (sp < 16)
        self.slip = np.clip(np.maximum(slide, 0.6 * power * (self.t > t_in)), 0, 1)
        self.brake = (acc_long < -1.5).astype(float)
        R = plan["car"]["tyre_d"] / 2
        self.spin_f = np.cumsum(sp * dt) / R
        self.spin_r = np.cumsum(sp * (1 + d.get("wheelspin", 1.2) * self.slip) * dt) / R
        self.road = road
        self.plan = plan

    def frame_index(self, f):
        return min(self.n - 1, max(0, f - 1))

    def root_matrix(self, i):
        """Car root on the road surface: yaw from the slide, pitch and roll from the road's slope."""
        road = self.road
        x, y = self.xy[i]
        yaw = self.yaw[i]
        c = self.plan["car"]
        hw = c["WB"] / 2
        ht = c["track_f"] / 2
        fx, fy = math.cos(yaw), math.sin(yaw)
        lx, ly = -fy, fx
        zf = road.height_at(x + fx * hw, y + fy * hw)
        zr = road.height_at(x - fx * hw, y - fy * hw)
        zl = road.height_at(x + lx * ht, y + ly * ht)
        zrr = road.height_at(x - lx * ht, y - ly * ht)
        pitch = -math.atan2(zf - zr, 2 * hw)
        roll = math.atan2(zl - zrr, 2 * ht)
        z = (zf + zr + zl + zrr) / 4
        return Vector((x, y, z)), Euler((roll, pitch, yaw), "XYZ")

    def wheel_world(self, i, tag):
        loc, rot = self.root_matrix(i)
        c = self.plan["car"]
        sx = 1 if tag[0] == "F" else -1
        sy = 1 if tag[1] == "L" else -1
        tr = c["track_f"] if tag[0] == "F" else c["track_r"]
        local = Vector((sx * c["WB"] / 2, sy * tr / 2, 0.0))
        return loc + rot.to_matrix() @ local


# ------------------------------------------------------------------ keying the car

def key_car(run, root, wheels):
    body = bpy.data.objects["Car_Body"]
    brake_nodes = [n for m in bpy.data.materials if m.node_tree for n in m.node_tree.nodes if n.name == "OBE_brake"]
    brake_on = run.d.get("brake_glow", 5.0)
    for i in range(run.n):
        f = i + 1
        loc, rot = run.root_matrix(i)
        root.location = loc
        root.rotation_euler = rot
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
        body.rotation_euler = (run.roll_b[i], run.pitch_b[i], 0)
        body.keyframe_insert("rotation_euler", frame=f)
        for tag, w in wheels.items():
            front = tag[0] == "F"
            w["steer"].rotation_euler = (0, 0, run.steer[i] if front else 0.0)
            w["steer"].keyframe_insert("rotation_euler", frame=f)
            w["spin"].rotation_euler = (0, run.spin_f[i] if front else run.spin_r[i], 0)
            w["spin"].keyframe_insert("rotation_euler", frame=f)
        for nd in brake_nodes:
            nd.outputs[0].default_value = 1.0 + (brake_on - 1.0) * run.brake[i]
            nd.outputs[0].keyframe_insert("default_value", frame=f)
    for ob in [root, body] + [w[k] for w in wheels.values() for k in ("steer", "spin")]:
        if ob.animation_data and ob.animation_data.action:
            for fc in fcurves(ob.animation_data.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"


def fcurves(action):
    """F-curves of an action (Blender 5 keeps them in layers, strips and channel bags)."""
    if hasattr(action, "fcurves") and len(getattr(action, "fcurves", [])):
        return list(action.fcurves)
    out = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out += list(bag.fcurves)
    return out


# ------------------------------------------------------------------ rubber marks

def key_time_input(node_socket, n, fps):
    node_socket.default_value = 0.0
    node_socket.keyframe_insert("default_value", frame=1)
    node_socket.default_value = (n - 1) / fps
    node_socket.keyframe_insert("default_value", frame=n)
    ad = node_socket.id_data.animation_data
    for fc in fcurves(ad.action):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def tyre_marks(run, mat):
    """Ribbons under each tyre while it slips; each point carries the time it was laid down, so the
    shader reveals the mark behind the tyre as the car goes."""
    c = run.plan["car"]
    me = bpy.data.meshes.new("Set_TyreMarks")
    bm = bmesh.new()
    birth_l = bm.verts.layers.float.new("obe_birth")
    str_l = bm.verts.layers.float.new("obe_strength")
    for tag in ("RL", "RR", "FL", "FR"):
        w = c["tyre_w_r"] if tag[0] == "R" else c["tyre_w_f"]
        k = 1.0 if tag[0] == "R" else 0.35
        prev = None
        for i in range(run.n):
            strength = run.slip[i] * k
            if strength < 0.05:
                prev = None
                continue
            p = run.wheel_world(i, tag)
            q = run.wheel_world(min(i + 1, run.n - 1), tag) - run.wheel_world(max(i - 1, 0), tag)
            q.z = 0
            if q.length < 1e-4:
                continue
            q.normalize()
            side = Vector((-q.y, q.x, 0)) * (w * 0.5)
            z = run.road.height_at(p.x, p.y) + 0.006
            a = bm.verts.new((p.x + side.x, p.y + side.y, z))
            b = bm.verts.new((p.x - side.x, p.y - side.y, z))
            for v in (a, b):
                v[birth_l] = run.t[i]
                v[str_l] = strength
            if prev:
                bm.faces.new((prev[0], prev[1], b, a))
            prev = (a, b)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("Set_TyreMarks", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)
    return ob


def marks_material(run):
    mat = bpy.data.materials.new("OBE_Set_TyreMarks")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    now = t.new("ShaderNodeValue")
    now.name = "OBE_time"
    key_time_input(now.outputs[0], run.n, run.fps)
    birth = t.attr("obe_birth")
    strength = t.attr("obe_strength")
    laid = t.step(t.math("SUBTRACT", now.outputs[0], birth), 0.0, 0.08)
    tc = t.new("ShaderNodeTexCoord")
    nz = t.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 9.0
    nz.inputs["Detail"].default_value = 6.0
    t.link(tc.outputs["Object"], nz.inputs["Vector"])
    streak = t.step(nz.outputs["Fac"], 0.3, 0.65)
    alpha = t.math("MULTIPLY", t.math("MULTIPLY", laid, strength), t.math("ADD", 0.35, t.math("MULTIPLY", streak, 0.5)), clamp=True)
    alpha = t.math("MULTIPLY", alpha, 0.85)
    rubber = t.bsdf(Base_Color=(0.012, 0.012, 0.013, 1.0), Roughness=0.45)
    clear = t.new("ShaderNodeBsdfTransparent")
    t.link(t.mix_shader(alpha, clear.outputs[0], rubber.outputs[0]), out.inputs["Surface"])
    return mat


# ------------------------------------------------------------------ smoke

def smoke_points(run):
    """One point per puff: where it left the tyre, how it was thrown, when."""
    d = run.d["smoke"]
    rnd = random.Random(11)
    P, V, B, S = [], [], [], []
    for i in range(run.n):
        if run.slip[i] < 0.15:
            continue
        loc, rot = run.root_matrix(i)
        fwd = rot.to_matrix() @ Vector((1, 0, 0))
        vel = Vector((*np.gradient(run.xy, run.dt, axis=0)[i], 0.0))
        for tag in ("RL", "RR"):
            for _ in range(int(d["per_frame"] * run.slip[i] + rnd.random())):
                p = run.wheel_world(i, tag)
                p.z = run.road.height_at(p.x, p.y) + 0.15
                jit = Vector((rnd.gauss(0, 0.12), rnd.gauss(0, 0.12), rnd.uniform(0, 0.1)))
                # the spinning tyre throws smoke backward relative to the car; it keeps a little of
                # the car's own motion and loses it fast in the air
                v0 = vel * d["carry"] - fwd * d["throw"] * run.slip[i] + Vector((rnd.gauss(0, 0.5), rnd.gauss(0, 0.5), rnd.uniform(0.1, 0.5)))
                P.append(p + jit)
                V.append(v0)
                B.append(run.t[i] + rnd.uniform(0, run.dt))
                S.append(rnd.random())
    me = bpy.data.meshes.new("FX_SmokePuffs")
    me.from_pydata([tuple(p) for p in P], [], [])
    me.update()
    a = me.attributes.new("obe_v0", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", np.array([tuple(v) for v in V], dtype=np.float32).ravel())
    for nm, vals in (("obe_birth", B), ("obe_seed", S)):
        a = me.attributes.new(nm, "FLOAT", "POINT")
        a.data.foreach_set("value", np.array(vals, dtype=np.float32))
    return me


def smoke_material(run):
    d = run.d["smoke"]
    mat = bpy.data.materials.new("OBE_FX_Smoke")
    t = NT(mat)
    out = t.new("ShaderNodeOutputMaterial")
    dens = t.attr("density")
    tc = t.new("ShaderNodeTexCoord")
    now = t.new("ShaderNodeValue")
    now.name = "OBE_time"
    key_time_input(now.outputs[0], run.n, run.fps)
    nz = t.new("ShaderNodeTexNoise", noise_dimensions="4D")
    nz.inputs["Scale"].default_value = d.get("noise_scale", 0.9)
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.6
    t.link(tc.outputs["Object"], nz.inputs["Vector"])
    t.link(t.math("MULTIPLY", now.outputs[0], 0.25), nz.inputs["W"])
    billow = t.step(nz.outputs["Fac"], 0.32, 0.72)
    density = t.math("MULTIPLY", t.math("MULTIPLY", dens, billow), d["density"])
    pv = t.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = srgb(d["colour"])
    pv.inputs["Anisotropy"].default_value = d.get("anisotropy", 0.35)
    t.link(density, pv.inputs["Density"])
    t.link(pv.outputs[0], out.inputs["Volume"])
    return mat


def smoke_objects(run, mat):
    """The puffs become volumes in a few age bands; each band has its own density, so smoke thins as
    it spreads (one Points-to-Volume can only give every puff the same density)."""
    d = run.d["smoke"]
    me = smoke_points(run)
    obs = []
    for bi, (a0, a1, den) in enumerate(d["bands"]):
        ob = bpy.data.objects.new(f"FX_Smoke_{bi}", me)
        bpy.context.scene.collection.objects.link(ob)
        ng = bpy.data.node_groups.new(f"FX_Smoke_{bi}_GN", "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        N, L = ng.nodes, ng.links
        gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")

        def attr(name, kind="FLOAT"):
            n = N.new("GeometryNodeInputNamedAttribute")
            n.data_type = kind
            n.inputs["Name"].default_value = name
            return n.outputs["Attribute"]

        def m(op, a, b=None):
            n = N.new("ShaderNodeMath")
            n.operation = op
            for k, v in enumerate((a, b)):
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    n.inputs[k].default_value = v
                else:
                    L.new(v, n.inputs[k])
            return n.outputs[0]

        def vm(op, a, b):
            n = N.new("ShaderNodeVectorMath")
            n.operation = op
            for k, v in enumerate((a, b)):
                j = 3 if (op == "SCALE" and k == 1) else k
                if isinstance(v, (int, float, tuple)):
                    n.inputs[j].default_value = v
                else:
                    L.new(v, n.inputs[j])
            return n.outputs[0]

        st = N.new("GeometryNodeInputSceneTime")
        age = m("SUBTRACT", st.outputs["Seconds"], attr("obe_birth"))
        keep = m("MULTIPLY", m("GREATER_THAN", age, a0), m("LESS_THAN", age, a1))
        dele = N.new("GeometryNodeDeleteGeometry")
        dele.domain = "POINT"
        L.new(gi.outputs[0], dele.inputs["Geometry"])
        L.new(m("LESS_THAN", keep, 0.5), dele.inputs["Selection"])
        tau = d["drag_tau"]
        carry = m("MULTIPLY", m("SUBTRACT", 1.0, m("EXPONENT", m("DIVIDE", age, -tau))), tau)
        drift = vm("SCALE", attr("obe_v0", "FLOAT_VECTOR"), carry)
        wind = vm("SCALE", tuple(d["wind"]), age)
        rise = vm("SCALE", (0.0, 0.0, d["rise"]), m("POWER", age, 0.8))
        off = vm("ADD", vm("ADD", drift, wind), rise)
        setp = N.new("GeometryNodeSetPosition")
        L.new(dele.outputs[0], setp.inputs["Geometry"])
        L.new(off, setp.inputs["Offset"])
        rad = m("ADD", d["r0"], m("MULTIPLY", m("POWER", m("MAXIMUM", age, 0.0), 0.5), m("ADD", d["grow"], m("MULTIPLY", attr("obe_seed"), d["grow"] * 0.6))))
        p2v = N.new("GeometryNodePointsToVolume")
        L.new(setp.outputs[0], p2v.inputs["Points"])
        p2v.inputs["Density"].default_value = den
        if "Resolution Mode" in p2v.inputs:
            p2v.inputs["Resolution Mode"].default_value = "Size"
        elif hasattr(p2v, "resolution_mode"):
            p2v.resolution_mode = "VOXEL_SIZE"
        p2v.inputs["Voxel Size"].default_value = d["voxel"]
        L.new(rad, p2v.inputs["Radius"])
        out = p2v.outputs[0]
        if d.get("blur", 0):
            gm = N.new("GeometryNodeGridMean")
            # blur the density grid so puff edges are soft
            gg = N.new("GeometryNodeGetNamedGrid")
            gg.inputs["Name"].default_value = "density"
            L.new(out, gg.inputs["Volume"])
            L.new(gg.outputs["Grid"], gm.inputs["Grid"])
            if "Width" in gm.inputs:
                gm.inputs["Width"].default_value = d["blur"]
            sg = N.new("GeometryNodeStoreNamedGrid")
            sg.inputs["Name"].default_value = "density"
            L.new(gg.outputs["Volume"], sg.inputs["Volume"])
            L.new(gm.outputs["Grid"], sg.inputs["Grid"])
            out = sg.outputs[0]
        sm = N.new("GeometryNodeSetMaterial")
        L.new(out, sm.inputs["Geometry"])
        sm.inputs["Material"].default_value = mat
        L.new(sm.outputs[0], go.inputs[0])
        mod = ob.modifiers.new("smoke", "NODES")
        mod.node_group = ng
        obs.append(ob)
    return obs


# ------------------------------------------------------------------ cameras

def damp_series(xs, dt, half_life):
    k = 1 - 0.5 ** (dt / max(half_life, 1e-4))
    out = np.zeros_like(xs)
    out[0] = xs[0]
    for i in range(1, len(xs)):
        out[i] = out[i - 1] + (xs[i] - out[i - 1]) * k
    return out


def shake(n, dt, amp, seed):
    rnd = np.random.default_rng(seed)
    w = rnd.normal(size=(n, 3))
    return damp_series(damp_series(w, dt, 0.25), dt, 0.25) * amp * 6


def ground_z(x, y):
    """Height of the terrain (not trees) under (x, y), so no camera ends up inside the hill."""
    best = -1e9
    for name in ("Set_TerrainNear", "Set_Road"):
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        hit, loc, nrm, fi = ob.ray_cast(Vector((x, y, 3000.0)), Vector((0, 0, -1)))
        if hit:
            best = max(best, loc.z)
    return best


def shot_cameras(run, shots):
    """One camera per shot, keyed for every frame of its shot (a little before and after too, so
    motion blur sees it move); timeline markers switch cameras."""
    sc = bpy.context.scene
    road = run.road
    car = np.array([tuple(run.root_matrix(i)[0]) for i in range(run.n)])
    yaw = run.yaw
    vel_h = run.vel_h
    t = run.t
    dt = run.dt
    cams = []
    f0 = 1
    for k, sh in enumerate(shots):
        nf = int(round(sh["seconds"] * run.fps))
        i0, i1 = f0 - 1, min(run.n, f0 - 1 + nf)
        idx = np.arange(max(0, i0 - 2), min(run.n, i1 + 2))
        cam_d = bpy.data.cameras.new(f"Shot_{k + 1}_{sh['name']}")
        cam_d.lens = sh.get("lens", 35)
        cam_d.clip_start = 0.1
        cam_d.clip_end = 9000
        cam_d.sensor_width = 36
        if sh.get("dof"):
            cam_d.dof.use_dof = True
            cam_d.dof.aperture_fstop = sh["dof"]
        ob = bpy.data.objects.new(cam_d.name, cam_d)
        sc.collection.objects.link(ob)
        kind = sh["kind"]
        tgt_off = np.array(sh.get("aim_offset", [0, 0, 0.6]))
        pos = np.zeros((len(idx), 3))
        aim = car[idx] + tgt_off
        if kind == "fixed":
            pos[:] = np.array(sh["pos"])
            pos[:, 2] += max(road.height_at(sh["pos"][0], sh["pos"][1]), ground_z(sh["pos"][0], sh["pos"][1]))
        elif kind == "follow":
            # behind/beside the car along its travel direction, lagging like a chase car
            side, up = sh["side"], sh["up"]
            hd = damp_series(vel_h[idx], dt, sh.get("lag", 0.35))
            for j, i in enumerate(idx):
                u = j / max(1, len(idx) - 1)
                back = sh["back"] + (sh.get("back_end", sh["back"]) - sh["back"]) * u
                fx, fy = math.cos(hd[j]), math.sin(hd[j])
                pos[j] = car[i] + np.array([-fx * back - fy * side, -fy * back + fx * side, up])
            pos = damp_series(pos, dt, sh.get("pos_lag", 0.12))
            for j in range(len(idx)):
                pos[j, 2] = max(pos[j, 2], ground_z(pos[j, 0], pos[j, 1]) + 0.5)
            lead = sh.get("lead", 4.0)
            aim = car[idx] + np.stack([np.cos(hd) * lead, np.sin(hd) * lead, np.full(len(idx), tgt_off[2])], 1)
        elif kind == "orbit":
            # on a circle about the hairpin centre, keeping pace with the car's angle around it
            cx, cy = 0.0, road.R
            ang = np.arctan2(car[idx, 1] - cy, car[idx, 0] - cx)
            ang = np.unwrap(ang) + math.radians(sh.get("angle_lag", -8))
            rr = sh["radius"]
            pos[:, 0] = cx + rr * np.cos(ang)
            pos[:, 1] = cy + rr * np.sin(ang)
            pos[:, 2] = car[idx, 2] + sh["up"]
            for j in range(len(idx)):
                pos[j, 2] = max(pos[j, 2], ground_z(pos[j, 0], pos[j, 1]) + sh.get("clear", 1.0))
            pos = damp_series(pos, dt, 0.15)
        elif kind == "crane":
            a, b = np.array(sh["pos"], dtype=float), np.array(sh["pos_end"], dtype=float)
            a[2] += road.height_at(a[0], a[1])
            b[2] += road.height_at(b[0], b[1])
            u = ease((np.arange(len(idx)) / max(1, len(idx) - 1)))[:, None]
            pos = a + (b - a) * u
        aim = damp_series(aim, dt, sh.get("aim_lag", 0.18))
        pos = pos + shake(len(idx), dt, sh.get("shake", 0.02), 100 + k)
        for j, i in enumerate(idx):
            p = Vector(pos[j])
            ob.location = p
            dvec = Vector(aim[j]) - p
            q = dvec.to_track_quat("-Z", "Y")
            e = q.to_euler()
            ob.rotation_euler = e
            ob.keyframe_insert("location", frame=i + 1)
            ob.keyframe_insert("rotation_euler", frame=i + 1)
        if ob.animation_data:
            for fc in fcurves(ob.animation_data.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
        mk = sc.timeline_markers.new(f"S{k + 1}", frame=f0)
        mk.camera = ob
        cams.append((ob, f0, f0 + nf - 1))
        f0 += nf
    sc.camera = cams[0][0]
    return cams


def build(plan, road, root, wheels):
    run = Run(plan, road)
    sc = bpy.context.scene
    sc.render.fps = run.fps
    sc.frame_start, sc.frame_end = 1, run.n
    key_car(run, root, wheels)
    tyre_marks(run, marks_material(run))
    smoke_objects(run, smoke_material(run))
    cams = shot_cameras(run, plan["shots"])
    return run, cams


def render_setup(size, samples, blur=True):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.max_bounces = 6
    sc.cycles.volume_bounces = 1
    sc.cycles.transparent_max_bounces = 6
    sc.cycles.volume_step_rate = 2.0
    sc.render.resolution_x = size
    sc.render.resolution_y = int(round(size * 9 / 16 / 2) * 2)
    sc.render.resolution_percentage = 100
    sc.render.use_motion_blur = blur
    sc.render.motion_blur_shutter = 0.5
    sc.render.use_persistent_data = True
    sc.render.use_overwrite = False   # a stopped render picks up where it left off
    sc.render.use_placeholder = True
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.image_settings.file_format = "PNG"


def main():
    import argparse
    import json
    import os
    from . import car as carmod
    from . import road_set
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", default="drift.blend")
    ap.add_argument("--frames", nargs="*", type=int, default=[])
    ap.add_argument("--dir", default="frames")
    ap.add_argument("--size", type=int, default=480)
    ap.add_argument("--samples", type=int, default=12)
    ap.add_argument("--noblur", action="store_true")
    ap.add_argument("--anim", action="store_true")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    carmod.clean_scene()
    road = road_set.build(plan)
    root, shell, wheels, L = carmod.build(plan)
    run, cams = build(plan, road, root, wheels)
    render_setup(a.size, a.samples, not a.noblur)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))
    print("saved", a.out, "frames", run.n, flush=True)
    os.makedirs(a.dir, exist_ok=True)
    sc = bpy.context.scene
    for f in a.frames:
        sc.frame_set(f)
        for ob, f0, f1 in cams:
            if f0 <= f <= f1:
                sc.camera = ob
        sc.render.filepath = os.path.join(a.dir, f"f{f:04d}.png")
        bpy.ops.render.render(write_still=True)
        print("frame", f, flush=True)
    if a.anim:
        sc.render.filepath = os.path.join(a.dir, "f")
        bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
