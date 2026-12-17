"""The finished dragon fight (build log step 51): preview v3 plus closer key shots, a key light and the
effects, ready for the one final render.

    python models/finish_v4.py --base v3_final.blend --out fight_v4.blend [--skip-fx]

Starts from the preview v3 file (bodies, timing, cuts and look already done) and changes only what the
eyes and my own look still found wrong in v3, then adds the effects stage:

  shots    the first impact (shot 5) moves in close on the meeting heads, so the painted impact frame
           reads as two dragons and not as rock shapes; the apart shot is split, the second half a
           medium on the storm dragon heaving (it was a speck far behind the fire dragon); the strike
           is tighter; the fall is split, the second half follows the fire dragon down into the cloud
           sea from above and pulls back as it sinks (both were specks)
  light    a soft key from the camera side, on the dragons only, so they lift off the dark rock and
           the storm sky (the opening's fire dragon was a dark shape on a dark peak)
  effects  fire breath at the first impact, a shock ring where they meet, sparks at each flurry hit,
           lightning inside the storm clouds while the storm dragon roars, embers when the bolt
           strikes and an ember trail behind the falling fire dragon

Every effect is plain geometry with an emission or see-through shader keyed frame by frame (no
particle or fluid simulation), so it renders fast on the CPU, holds still between renders and takes
the scene's motion blur.
"""

import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import preview_v2 as P2  # noqa: E402
import preview_v3 as PV3  # noqa: E402
from openblendeye import framer as FR  # noqa: E402

T0 = time.time()
F0, F1 = PV3.F0, PV3.F1
UP = PV3.UP


def log(*a):
    print(f"[{time.time() - T0:6.1f}s]", *a, flush=True)


def arg(name, default=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


def new_camera(sc, name, like):
    cam = sc.objects.get(name)
    if cam is None:
        src = sc.objects[like]
        cam = src.copy()
        cam.data = src.data.copy()
        cam.name = name
        for c in src.users_collection:
            c.objects.link(cam)
    cam.animation_data_clear()
    cam.data.animation_data_clear()
    return cam


def set_marker(sc, frame, cam):
    for m in list(sc.timeline_markers):
        if m.frame == frame:
            sc.timeline_markers.remove(m)
    mk = sc.timeline_markers.new(f"F{frame:03d}", frame=frame)
    mk.camera = cam


# ================================================================ shots
def cameras(sc, rigs):
    rep = {}
    bvh = FR.rock_bvh(FR.rock_objects(sc))

    def setcam(name, a, b, mats, lenses, dragons):
        cam = sc.objects[name]
        P2.key_camera(cam, mats, lenses, (a, b))
        hide = P2.rock_hides(bvh, mats, lenses, rigs, dragons, a)
        r = {"frames": [a, b], "lens": [round(float(lenses[0]), 1), round(float(lenses[-1]), 1)],
             "rock_hides_max": round(hide[1], 3), "rock_fill": round(PV3.rock_fill(bvh, mats, lenses, reach=150.0), 2)}
        if len(dragons) == 2:
            r["storm_left_share"] = round(PV3.side_ok(mats, lenses, rigs, a), 2)
        rep[name] = r
        log("camera", name, r)

    def close_on_contact(name, a, b, r, dist, ups=(0.6, 2.0, -1.5, -3.0), fill=0.9, lens=(24, 80)):
        """A close two-shot on the meeting point: the bones near it, from the storm-left side, at the
        height with the least rock behind (the flurry closes' search)."""
        pts = []
        for f in range(a, b + 1):
            c = PV3.contact_focus(rigs, f)
            P = np.vstack([P2.bone_points(rigs[d], f - F0) for d in ("fire", "storm")])
            P = P[np.linalg.norm(P - c, axis=1) < r]
            pts.append(P2.bulk(P, 0.3) if len(P) else c[None])
        best = None
        for side in (1.0, -1.0):
            for up in ups:
                for d_ in (dist, dist * 1.3):
                    C = PV3.line_side_path(rigs, a, b, d_, up, 0.0, side)
                    mm, ll = FR.frame_shot(C, pts[0].mean(0) - C[0], pts, fill=fill, centre=(0.5, 0.5),
                                           lens_lo=lens[0], lens_hi=lens[1], sigma=2)
                    s_ = (PV3.side_ok(mm, ll, rigs, a) - PV3.rock_fill(bvh, mm, ll, reach=150.0)
                          - PV3.cam_sane(mm, pts, d_))
                    if best is None or s_ > best[0]:
                        best = (s_, mm, ll, side, up, d_)
        setcam(name, a, b, best[1], best[2], ["fire", "storm"])
        rep[name]["spot"] = [best[3], best[4], round(best[5], 1)]

    # 5 the first impact: in close on the heads and chests where they meet (v3: whole bodies across the
    # frame at 9 m, so the impact frame painted from it read as rock shapes with two small dragons)
    close_on_contact("Cam_Shot5", 169, 192, r=4.5, dist=7.0, fill=0.85, lens=(22, 70))

    # 7 apart, first half: over the fire dragon's shoulder as before, to 316
    best = None
    for side in (2.5, -2.5, 4.0, -4.0):
        for up in (0.5, 1.5):
            C = P2.behind_path(rigs, 297, 316, "fire", "storm", 7.0, side, up)
            m, l = PV3.fit(None, rigs, 297, 316, ["fire", "storm"], C, (0.75, 0.75), (0.5, 0.55), (18, 45), 6)
            s_ = PV3.side_ok(m, l, rigs, 297) - 2 * P2.rock_hides(bvh, m, l, rigs, ["fire", "storm"], 297)[1]
            if best is None or s_ > best[0]:
                best = (s_, m, l)
    setcam("Cam_Shot7_apart", 297, 316, best[1], best[2], ["fire", "storm"])
    # 7b the storm dragon thrown back across the gap, heaving: a medium of it alone, from its front-left
    # (v3: a speck far behind the fire dragon for 40 frames)
    cam = new_camera(sc, "Cam_Shot7b_storm", "Cam_Shot8_roar")
    best = None
    for side in (-4.0, -7.0, 4.0):
        for up in (1.0, -1.0):
            C = PV3.front_path(rigs, 317, 336, 12.0, side, up)
            m, l = PV3.fit(None, rigs, 317, 336, ["storm"], C, (0.62, 0.66), (0.42, 0.5), (24, 60), 5)
            pts = [PV3.pts_for(rigs, f, ["storm"]) for f in range(317, 337)]
            s_ = -PV3.rock_fill(bvh, m, l, reach=150.0) - PV3.cam_sane(m, pts, 12.0) \
                - P2.rock_hides(bvh, m, l, rigs, ["storm"], 317)[1]
            if best is None or s_ > best[0]:
                best = (s_, m, l, side, up)
    setcam("Cam_Shot7b_storm", 317, 336, best[1], best[2], ["storm"])
    rep["Cam_Shot7b_storm"]["spot"] = [best[3], best[4]]
    set_marker(sc, 317, cam)

    # 9 strike: tighter on the pair (v3: 8 m, the fire dragon small under the bolt)
    best = None
    for side in (1.0, -1.0):
        for d_ in (5.5, 7.0):
            C = PV3.line_side_path(rigs, 385, 408, d_, 1.0, 0.0, side)
            m, l = PV3.fit(None, rigs, 385, 408, ["fire", "storm"], C, (0.8, 0.8), (0.5, 0.55), (18, 55), 4)
            pts = [PV3.pts_for(rigs, f, ["fire", "storm"]) for f in range(385, 409)]
            s_ = (PV3.side_ok(m, l, rigs, 385) - P2.rock_hides(bvh, m, l, rigs, ["fire", "storm"], 385)[1]
                  - PV3.cam_sane(m, pts, d_) - 0.3 * PV3.rock_fill(bvh, m, l))
            if best is None or s_ > best[0]:
                best = (s_, m, l)
    setcam("Cam_Shot9_strike", 385, 408, best[1], best[2], ["fire", "storm"])

    # 10 fall, first half: both dragons, the storm dragon above, as v3's search found it, to 444
    cam10 = sc.objects["Cam_Shot10_fall"]
    keep = []
    for f in range(409, 445):
        sc.frame_set(f)
        keep.append((np.array(cam10.matrix_world), cam10.data.lens))
    mats = np.array([k[0] for k in keep])
    lenses = np.array([k[1] for k in keep])
    # v3 framed the pair at 0.7 of frame as they drift 26 m apart; hold the first half a little tighter
    # by a longer lens on the same path
    lenses = np.clip(lenses * np.linspace(1.15, 1.0, len(lenses)), 18, 80)
    setcam("Cam_Shot10_fall", 409, 444, mats, lenses, ["fire", "storm"])
    # 10b the sink: above the fire dragon, looking down at it falling into the cloud sea, pulling back from
    # 9 m to 26 m as it sinks: the storyboard's pull back to wide, on the dragon that lost
    cam = new_camera(sc, "Cam_Shot10b_sink", "Cam_Shot10_fall")
    best = None
    for az in np.radians(np.arange(0, 360, 30)):
        C = []
        for k, f in enumerate(range(445, 481)):
            p = P2.bone_points(rigs["fire"], f - F0).mean(0)
            R = 9.0 + 17.0 * PV3.smoothstep(k / 35)
            c = p + R * np.array((0.55 * np.cos(az), 0.55 * np.sin(az), 0.84))
            c[2] = max(c[2], PV3.CLOUD_TOP + 2.0)
            C.append(c)
        C = PV3.gsmooth(np.array(C), 4)
        m, l = PV3.fit(None, rigs, 445, 480, ["fire"], C, (0.75, 0.35), (0.5, 0.55), (20, 70), 5)
        s_ = -2 * PV3.rock_fill(bvh, m, l, reach=250.0) - P2.rock_hides(bvh, m, l, rigs, ["fire"], 445)[1]
        if best is None or s_ > best[0]:
            best = (s_, m, l, float(np.degrees(az)))
    setcam("Cam_Shot10b_sink", 445, 480, best[1], best[2], ["fire"])
    rep["Cam_Shot10b_sink"]["az"] = best[3]
    set_marker(sc, 445, cam)
    return rep


def key_light(sc, col):
    """A soft key from the camera's upper left, on the dragons only, re-aimed from the live camera every
    frame: lifts the dragons off the dark rock and the storm sky (the taste eye read a 0.13 light gap
    between a dragon and what is behind it; about 0.18 reads)."""
    li = bpy.data.objects.get("OBE_Key")
    if li is None:
        ld = bpy.data.lights.new("OBE_Key", "SUN")
        li = bpy.data.objects.new("OBE_Key", ld)
        sc.collection.objects.link(li)
    ld = li.data
    ld.angle = math.radians(25.0)        # soft
    li.light_linking.receiver_collection = col
    li.rotation_mode = "QUATERNION"
    li.animation_data_clear()
    ld.animation_data_clear()
    prevq = None
    for f in range(F0, F1 + 1):
        sc.frame_set(f)
        cam = PV3.live_camera(sc, f)
        M = np.array(cam.matrix_world)
        fwd, right, up = -M[:3, 2], M[:3, 0], M[:3, 1]
        travel = fwd * 0.8 + right * 0.45 - up * 0.4      # light travels from the camera's upper left
        travel /= np.linalg.norm(travel)
        q = Matrix(FR.look_rot(travel).tolist()).to_quaternion()
        if prevq is not None and prevq.dot(q) < 0:
            q.negate()
        prevq = q
        li.rotation_quaternion = q
        li.keyframe_insert("rotation_quaternion", frame=f)
    mood = lambda f: 0.0 if f < 330 else min(1.0, (f - 330) / 50.0)
    for f in (1, 48, 49, 330, 380, 480):
        m = mood(f)
        ld.color = (1.0 * (1 - m) + 0.7 * m, 0.8 * (1 - m) + 0.8 * m, 0.62 * (1 - m) + 1.0 * m)
        # the opening (fire dragon against the dark peak) gets the most
        ld.energy = (2.2 if f <= 48 else 1.4) * (1 - m) + 0.9 * m
        ld.keyframe_insert("color", frame=f)
        ld.keyframe_insert("energy", frame=f)
    for fc in PV3.fcurves_of(li):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT" if fc.data_path.startswith("energy") else "LINEAR"
    return {"light": li.name}


# ================================================================ effects
def soft_mat(name, ramp_cols, strength, fade_attr="fade", edge=1.5, opacity=1.0):
    """See-through emission for flames and shock shells: how solid = fade attribute x facing (edges seen
    side-on go clear, so a tube reads as a soft glowing volume, not a solid cone), colour along fade
    from tip colour (fade 0) to root colour (fade 1)."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = fade_attr
    at.attribute_type = "GEOMETRY"
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], inv.inputs[1])
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = edge
    nt.links.new(inv.outputs[0], pw.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(at.outputs["Fac"], mul.inputs[0])
    nt.links.new(pw.outputs[0], mul.inputs[1])
    mul2 = nt.nodes.new("ShaderNodeMath")
    mul2.operation = "MULTIPLY"
    mul2.inputs[1].default_value = opacity
    nt.links.new(mul.outputs[0], mul2.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, (*ramp_cols[0], 1)
    els[1].position, els[1].color = 1.0, (*ramp_cols[-1], 1)
    for i, c in enumerate(ramp_cols[1:-1], 1):
        e = els.new(i / (len(ramp_cols) - 1))
        e.color = (*c, 1)
    nt.links.new(at.outputs["Fac"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], em.inputs["Color"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mul2.outputs[0], mix.inputs[0])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m


def emission_mat(name, colour, strength, alpha_ramp=None):
    """Emission mixed with transparency. alpha_ramp=(attr) uses the mesh's 'fade' point attribute (0 to
    1) as how solid it is, so a flame can thin out toward its tip."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*colour, 1.0)
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    if alpha_ramp:
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = alpha_ramp
        at.attribute_type = "GEOMETRY"
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = 1.0
        nt.links.new(at.outputs["Fac"], mul.inputs[0])
        nt.links.new(mul.outputs[0], mix.inputs[0])
        # colour runs hot white at the root to the given colour at the tip
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*colour, 1)
        ramp.color_ramp.elements[1].color = (1.0, 0.92, 0.7, 1)
        nt.links.new(at.outputs["Fac"], ramp.inputs[0])
        nt.links.new(ramp.outputs[0], em.inputs["Color"])
    else:
        mix.inputs[0].default_value = 1.0
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m


def fx_collection(sc):
    col = bpy.data.collections.get("OBE_FX")
    if col is None:
        col = bpy.data.collections.new("OBE_FX")
        sc.collection.children.link(col)
    for ob in list(col.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    return col


def mesh_object(col, name, verts, faces, mat, fade=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    if fade is not None:
        at = me.attributes.new("fade", "FLOAT", "POINT")
        at.data.foreach_set("value", np.asarray(fade, np.float32))
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.visible_shadow = False
    return ob


def key_visible(ob, on_frames):
    """Show the object only on the given frames (hide_render and hide_viewport keyed, constant)."""
    on = set(on_frames)
    lo, hi = min(on) - 1, max(on) + 1
    for f in (F0, lo, *sorted(on), hi):
        if f < F0 or f > F1:
            continue
        ob.hide_render = f not in on
        ob.hide_viewport = f not in on
        ob.keyframe_insert("hide_render", frame=f)
        ob.keyframe_insert("hide_viewport", frame=f)


def constant_keys(ob):
    for fc in PV3.fcurves_of(ob):
        if fc.data_path in ("hide_render", "hide_viewport"):
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def frame_of(rig_np, f, names):
    return PV3.centre(rig_np, f - F0, names)


def bone_mat(rig_np, f, name):
    return rig_np.W[f - F0, rig_np.i[name]]


def tongue_mesh(path, radii, rng, seg=14):
    """A tube along a path (N, 3) with the given radii; its surface is pushed in and out by smooth
    waves (a few sines along and around it, random phases) so the tongue billows. fade 1 at the root
    to 0 at the tip."""
    N = len(path)
    T = np.gradient(path, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    ref = np.array((0.0, 0.0, 1.0)) if abs(T[0, 2]) < 0.9 else np.array((1.0, 0.0, 0.0))
    waves = [(rng.uniform(1.5, 4.0), rng.integers(2, 5), rng.uniform(0, 6.3), rng.uniform(0.12, 0.25))
             for _ in range(4)]
    verts, fade = [], []
    for i in range(N):
        t = i / (N - 1)
        n1 = np.cross(T[i], ref)
        n1 /= np.linalg.norm(n1)
        n2 = np.cross(T[i], n1)
        for j in range(seg):
            a = 2 * math.pi * j / seg
            bump = 1.0 + sum(amp * math.sin(fa * t * 6.28 + k * a + ph) for fa, k, ph, amp in waves)
            r = radii[i] * bump
            verts.append(path[i] + r * (math.cos(a) * n1 + math.sin(a) * n2))
            fade.append((1.0 - t) ** 0.8)
    faces = []
    for i in range(N - 1):
        for j in range(seg):
            a, b = i * seg + j, i * seg + (j + 1) % seg
            faces.append((a, b, b + seg, a + seg))
    # close the root
    return np.array(verts), faces, fade


def fire_breath(sc, col, rigs, frames=range(170, 186)):
    """Fire out of the fire dragon's open jaw toward the storm dragon's face: five billowing tongues a
    frame, each a soft see-through tube (hot yellow at the mouth, orange, then dark red smoke at the
    tip), a new shape every frame so it flickers, growing then dying; an orange light rides inside.
    First snapshot: one wide cone with per-vertex jitter read as a flat white paper cut-out."""
    fr, st = rigs["fire"], rigs["storm"]
    # second snapshot: cream yellow from root to middle read as steam against the dusk sky; the yellow
    # is kept to the mouth, the body of the flame is orange to red. Third: at strength 7 the view
    # transform still bleached it to pink; 2.6 keeps the orange
    mat = soft_mat("OBE_FX_Flame", [(0.25, 0.02, 0.01), (0.9, 0.12, 0.01), (1.0, 0.3, 0.02), (1.0, 0.5, 0.06),
                                     (1.0, 0.65, 0.15)], 1.8, edge=1.8, opacity=1.0)
    # sixth snapshot: at 2.6 the whole plume still read as a pink-peach cloud; 1.8 and an orange tip
    rng = np.random.default_rng(11)
    obs = []
    n = len(frames)
    for k, f in enumerate(frames):
        Hm = bone_mat(fr, f, "Head")
        mouth = Hm[:3, 3] + Hm[:3, 1] * 0.8
        target = frame_of(st, f, ["Head", "S00", "S01"])
        d = target - mouth
        dist = np.linalg.norm(d)
        d /= dist
        grow = min(1.0, (k + 1) / 4) * (1.0 - max(0, k - n + 5) / 5)
        L = min(dist * 0.95, 1.0 + 5.5 * grow)
        side = np.cross(d, UP)
        side /= np.linalg.norm(side)
        upv = np.cross(side, d)
        verts, faces, fade = [], [], []
        for tg in range(5):
            spread = rng.normal(size=2) * 0.12
            dd = d + side * spread[0] + upv * spread[1]
            dd /= np.linalg.norm(dd)
            Lt = L * rng.uniform(0.7, 1.0)
            N = 16
            t = np.linspace(0, 1, N)
            wig = (np.outer(np.sin(t * 3 + rng.uniform(0, 6)), side)
                   + np.outer(np.cos(t * 2.5 + rng.uniform(0, 6)), upv))
            curl = wig * (0.25 * Lt * t ** 1.5)[:, None] + np.outer(0.12 * Lt * t ** 2, UP)    # heat rises
            path = mouth + dd * (t * Lt)[:, None] + curl
            radii = 0.12 + (0.35 + 0.55 * grow) * t ** 0.8 * rng.uniform(0.7, 1.1)
            v, fc, fd = tongue_mesh(path, radii, rng)
            off = len(verts)
            verts.extend(v)
            faces.extend([tuple(x + off for x in q) for q in fc])
            fade.extend(fd)
        ob = mesh_object(col, f"FX_breath_{f}", np.array(verts), faces, mat, fade)
        key_visible(ob, [f])
        constant_keys(ob)
        obs.append(ob.name)
    ld = bpy.data.lights.new("FX_breath_light", "POINT")
    li = bpy.data.objects.new("FX_breath_light", ld)
    col.objects.link(li)
    ld.color = (1.0, 0.45, 0.12)
    ld.shadow_soft_size = 1.0
    for f in range(frames[0] - 1, frames[-1] + 2):
        k = f - frames[0]
        on = 0 <= k < n
        Hm = bone_mat(fr, min(max(f, frames[0]), frames[-1]), "Head")
        li.location = Vector((Hm[:3, 3] + Hm[:3, 1] * 2.5).tolist())
        ld.energy = (3000.0 * (0.7 + 0.3 * rng.random()) * min(1.0, (k + 1) / 4)) if on else 0.0
        li.keyframe_insert("location", frame=f)
        ld.keyframe_insert("energy", frame=f)
    return {"frames": [frames[0], frames[-1]], "objects": len(obs)}


def shell_mat(name, colour, strength):
    """Clear where the surface faces the camera, glowing where it turns away (the rim): how solid =
    fade x facing^3. Second snapshot: (1 - facing) the other way round made the shell a solid disc."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*colour, 1)
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "fade"
    at.attribute_type = "GEOMETRY"
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 3.0
    nt.links.new(lw.outputs["Facing"], pw.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(at.outputs["Fac"], mul.inputs[0])
    nt.links.new(pw.outputs[0], mul.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m


def shock_ring(sc, col, rigs, f_hit=175, life=7, name="FX_shock"):
    """A shock shell that bursts out from where the bodies meet: a squashed sphere, clear in the middle
    and bright at its rim (it reads from any camera side), thinning as it grows. First snapshot: a flat
    ring read as a solid white hoop, and side-on as a white line."""
    c = PV3.contact_focus(rigs, f_hit)
    L = PV3.centre(rigs["fire"], f_hit - F0) - PV3.centre(rigs["storm"], f_hit - F0)
    L /= np.linalg.norm(L)
    R = FR.look_rot(L)
    mat = shell_mat(name + "_mat", (1.0, 0.75, 0.45), 3.0)
    out = []
    for k in range(life):
        f = f_hit + k
        t = (k + 1) / life
        r = 1.0 + 8.0 * t ** 0.55
        bm_verts, bm_faces = [], []
        nu, nv = 32, 16
        for i in range(nv + 1):
            th = math.pi * i / nv
            for j in range(nu):
                ph = 2 * math.pi * j / nu
                bm_verts.append((r * math.sin(th) * math.cos(ph), r * math.sin(th) * math.sin(ph) * 0.6,
                                 r * math.cos(th)))
        for i in range(nv):
            for j in range(nu):
                a, b = i * nu + j, i * nu + (j + 1) % nu
                bm_faces.append((a, b, b + nu, a + nu))
        V = np.array(bm_verts) @ R.T + c
        fade = np.full(len(V), (1.0 - t) ** 1.5)
        ob = mesh_object(col, f"{name}_{f}", V, bm_faces, mat, fade)
        key_visible(ob, [f])
        constant_keys(ob)
        out.append(ob.name)
    return {"hit": f_hit, "objects": len(out)}


def spark_mesh(length, width=0.03):
    """A thin streak along local +Y (motion blur stretches it further)."""
    return np.array([(-width, 0, 0), (width, 0, 0), (0, length, 0), (0, 0, width)]), \
        [(0, 1, 2), (1, 3, 2), (3, 0, 2), (0, 3, 1)]


def sparks(sc, col, rigs, hits, n=14, life=8, seed=21, colour=(1.0, 0.4, 0.08), name="FX_spark",
           at=None, speed=(9.0, 22.0), gravity=9.8, up_bias=0.3):
    """Hot sparks thrown from where the bodies meet at each hit: each flies out, falls and cools, keyed
    frame by frame (a streak object per spark, shown only while it lives)."""
    rng = np.random.default_rng(seed)
    # sixth snapshot: at 6 the view transform turned orange sparks into white dashes
    mat = emission_mat(name + "_mat", colour, 2.5)
    total = 0
    dt = 1.0 / 24
    for h in hits:
        c = at(h) if at else PV3.contact_focus(rigs, h)
        for s in range(n):
            v0 = rng.normal(size=3)
            v0[2] += up_bias
            v0 /= np.linalg.norm(v0)
            v0 *= rng.uniform(*speed)
            lv = int(life * rng.uniform(0.6, 1.0))
            v, faces = spark_mesh(rng.uniform(0.25, 0.6))
            ob = mesh_object(col, f"{name}_{h}_{s}", v, faces, mat)
            ob.rotation_mode = "QUATERNION"
            p = c.copy()
            vel = v0.copy()
            for k in range(lv + 1):
                f = h + k
                d = vel / np.linalg.norm(vel)
                q = Matrix(FR.look_rot(d).tolist()).to_quaternion() @ Matrix.Rotation(math.radians(-90), 4, "X").to_quaternion()
                ob.location = Vector(p.tolist())
                ob.rotation_quaternion = q
                sc_ = max(0.05, 1.0 - k / (lv + 1))
                ob.scale = (sc_, sc_, sc_)
                ob.keyframe_insert("location", frame=f)
                ob.keyframe_insert("rotation_quaternion", frame=f)
                ob.keyframe_insert("scale", frame=f)
                p = p + vel * dt
                vel = vel * 0.9 - UP * gravity * dt
            key_visible(ob, range(h, h + lv + 1))
            constant_keys(ob)
            total += 1
    return {"hits": list(hits), "sparks": total}


def cloud_lightning(sc, col, frames=(341, 352, 362, 370, 380)):
    """Lightning in the storm behind the storm dragon while it roars: for each flash a branching bolt
    far behind it, where the live camera sees it (left or right of the dragon), shown for two frames,
    with a big soft light over the cloud sea at its foot. First snapshot: lights alone, placed by
    chance, lit cloud the camera never saw."""
    rng = np.random.default_rng(5)
    # third snapshot: the set bolt's material is see-through unless its strike attribute is on, so the sky
    # bolts were in frame but invisible; they get a plain emission of their own
    bmat = emission_mat("FX_skybolt_mat", (0.8, 0.86, 1.0), 25.0)
    ld = bpy.data.lights.new("FX_cloud_flash", "AREA")
    ld.size = 40.0
    ld.color = (0.75, 0.82, 1.0)
    li = bpy.data.objects.new("FX_cloud_flash", ld)
    col.objects.link(li)
    ld.energy = 0.0
    ld.keyframe_insert("energy", frame=F0)
    rep = []

    def fractal(a, b, depth, rough):
        pts = [a, b]
        for _ in range(depth):
            o = [pts[0]]
            for p, q in zip(pts[:-1], pts[1:]):
                Ln = np.linalg.norm(q - p)
                nrm = rng.normal(size=3)
                nrm -= (nrm @ (q - p)) / (Ln * Ln) * (q - p)
                nrm /= max(np.linalg.norm(nrm), 1e-6)
                o += [0.5 * (p + q) + nrm * Ln * rough * rng.uniform(0.3, 1.0), q]
            pts = o
        return np.array(pts)

    for n_, f in enumerate(frames):
        sc.frame_set(f)
        cam = PV3.live_camera(sc, f)
        M = np.array(cam.matrix_world)
        fwd, right = -M[:3, 2], M[:3, 0]
        fwd_h = fwd.copy()
        fwd_h[2] = 0
        fwd_h /= np.linalg.norm(fwd_h)
        # inside the frame: 55 to 75% of the way to the left or right edge (second snapshot: placed by a
        # fixed angle, every bolt fell outside the lens)
        half = math.atan(FR.SENSOR / 2 / cam.data.lens)
        lat = (1 if n_ % 2 else -1) * math.tan(half) * rng.uniform(0.55, 0.75)
        dist = 190.0       # fourth snapshot: at 140 m the bolts read thick and near, like a drawing
        foot = M[:3, 3] + fwd_h * dist + (right - fwd_h * (right @ fwd_h)) * lat * dist
        foot[2] = 18.0
        top = foot + np.array((rng.uniform(-25, 25), rng.uniform(-25, 25), 140.0))
        cu = bpy.data.curves.new(f"FX_skybolt_{f}", "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = 0.22
        for k, (a, b, w) in enumerate([(top, foot, 1.0)] + [(None, None, 0.4)] * 2):
            if a is None:
                i0_ = int(rng.uniform(0.2, 0.5) * len(main))
                a = main[i0_]
                # branches fork out sideways and down (fourth snapshot: they ran beside the main bolt)
                b = a + right * rng.choice((-1, 1)) * rng.uniform(15, 35) - UP * rng.uniform(15, 35)
            pts = fractal(a, b, 6 if w == 1.0 else 4, 0.2)
            if w == 1.0:
                main = pts
            spl = cu.splines.new("POLY")
            spl.points.add(len(pts) - 1)
            for i, p in enumerate(pts):
                spl.points[i].co = (*p, 1.0)
                spl.points[i].radius = w * (1.0 - 0.6 * i / len(pts))
        cu.materials.append(bmat)
        ob = bpy.data.objects.new(f"FX_skybolt_{f}", cu)
        col.objects.link(ob)
        ob.visible_shadow = False
        key_visible(ob, [f, f + 1])
        constant_keys(ob)
        li.location = Vector((foot + UP * 10.0).tolist())
        li.rotation_euler = (0.0, 0.0, 0.0)          # an area light shines down its -Z
        li.keyframe_insert("location", frame=f - 1)
        li.keyframe_insert("rotation_euler", frame=f - 1)
        for k, e in enumerate((0.0, 6e5, 2e5, 0.0)):
            ld.energy = e
            ld.keyframe_insert("energy", frame=f - 1 + k)
        rep.append({"frame": f, "camera": cam.name, "foot": foot.round(1).tolist()})
    for fc in PV3.fcurves_of(ld) + PV3.fcurves_of(li):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"
    return rep


def ember_trail(sc, col, rigs, a=392, b=480, every=1, per=3, seed=31):
    """Embers shed by the burnt fire dragon as it falls: a few each frame from its back and wings, rising
    a little on the heat and fading; the bolt strike itself throws a big burst."""
    fr = rigs["fire"]
    names = ["Chest", "Hips", "Wing_Fore.L", "Wing_Fore.R", "Neck2", "Tail2"]
    rng = np.random.default_rng(seed)
    starts = []
    for f in range(a, b - 4, every):
        for _ in range(per):
            starts.append(f)
    # sixth snapshot: at 10 the embers read as white paper chips; at 3 still cream. Small, deep orange
    mat = emission_mat("FX_ember_mat", (1.0, 0.2, 0.02), 2.0)
    total = 0
    dt = 1.0 / 24
    for i, h in enumerate(starts):
        nm = names[rng.integers(len(names))]
        p = bone_mat(fr, h, nm)[:3, 3] + rng.normal(size=3) * 0.4
        # embers keep most of the dragon's fall speed, then drag slows them and heat lifts them
        if h + 1 <= F1:
            vf = (PV3.centre(fr, h + 1 - F0) - PV3.centre(fr, h - F0)) / dt
        else:
            vf = np.zeros(3)
        vel = vf * 0.6 + rng.normal(size=3) * 1.5 + UP * 1.5
        lv = int(rng.uniform(8, 16))
        v, faces = spark_mesh(rng.uniform(0.1, 0.2), 0.05)   # ember crop: big flat chips read as paper
        ob = mesh_object(col, f"FX_ember_{i}", v, faces, mat)
        ob.rotation_mode = "QUATERNION"
        for k in range(lv + 1):
            f = h + k
            if f > F1:
                break
            d = vel / (np.linalg.norm(vel) + 1e-6)
            ob.location = Vector(p.tolist())
            ob.rotation_quaternion = Matrix(FR.look_rot(d).tolist()).to_quaternion() @ \
                Matrix.Rotation(math.radians(-90), 4, "X").to_quaternion()
            s_ = max(0.05, 1.0 - k / (lv + 1))
            ob.scale = (s_, s_, s_)
            ob.keyframe_insert("location", frame=f)
            ob.keyframe_insert("rotation_quaternion", frame=f)
            ob.keyframe_insert("scale", frame=f)
            p = p + vel * dt
            vel = vel * 0.85 + UP * 2.0 * dt
        key_visible(ob, range(h, min(F1, h + lv) + 1))
        constant_keys(ob)
        total += 1
    return {"embers": total, "frames": [a, b]}


def calm_spiral_flash():
    """Snapshot 7: in the strike shot the low camera sees the storm spiral overhead, and the strike's
    flash lights its bands as bright white stripes that read as a glitch. Keep the flash lights off the
    spiral (light linking, exclude); the sea of cloud below still flashes."""
    sp = bpy.data.objects.get("Env_StormSpiral")
    if sp is None:
        return None
    col = bpy.data.collections.get("OBE_NoFlash") or bpy.data.collections.new("OBE_NoFlash")
    if sp.name not in col.objects:
        col.objects.link(sp)
    done = []
    for name in ("Env_Flash_2", "OBE_BoltLight", "FX_cloud_flash"):
        li = bpy.data.objects.get(name)
        if li is None:
            continue
        li.light_linking.receiver_collection = col
        for item in col.collection_objects:
            item.light_linking.link_state = "EXCLUDE"
        done.append(name)
    # the final render showed the stripes were the spiral's own glowing band edges too, seen only from
    # the strike shot's low camera (385 to 408). Hide the spiral from the camera in that shot alone;
    # the storm sky behind it is the world's own grey
    sp.visible_camera = True
    sp.keyframe_insert("visible_camera", frame=384)
    sp.visible_camera = False
    sp.keyframe_insert("visible_camera", frame=385)
    sp.visible_camera = True
    sp.keyframe_insert("visible_camera", frame=409)
    for fc in PV3.fcurves_of(sp):
        if fc.data_path == "visible_camera":
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"
    done.append("spiral hidden from camera 385-408")
    return done


def storm_eyes():
    """The storm dragon's eyes were flat white discs in the eye close-up (373 to 384). Paint a gold iris
    and a dark slit pupil on them: per eye (each a separate piece of the mesh) the vertices get an
    'iris' value from their place on the eye's face, read in the material."""
    ob = bpy.data.objects.get("Part_Eyes")
    m = bpy.data.materials.get("OBE_Clay_Eye")
    if ob is None or m is None:
        return None
    me = ob.data
    # work on the posed eye as it is seen in the close-up (frame 380): the mesh is a round sphere and
    # only the rig's bone scale flattens it into a lens, so rest-pose shape gives no face direction
    sc = bpy.context.scene
    keep = sc.frame_current
    sc.frame_set(380)
    oe = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mw = np.array(oe.matrix_world)
    V = np.array([v.co[:] for v in oe.data.vertices]) @ mw[:3, :3].T
    N = np.array([v.normal[:] for v in oe.data.vertices]) @ np.linalg.inv(mw[:3, :3])
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    hb = bpy.data.objects["Storm_Rig"].pose.bones["Head"]
    rw = np.array(bpy.data.objects["Storm_Rig"].matrix_world)
    head_mid = (rw @ np.append(np.array((hb.head + hb.tail) / 2), 1))[:3]
    sc.frame_set(keep)
    # split into the two eyes by connected pieces
    parent = list(range(len(V)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        parent[a] = b
    roots = np.array([find(i) for i in range(len(V))])
    val = np.zeros(len(V), np.float32)
    pieces = {}
    for r in np.unique(roots):
        idx = np.where(roots == r)[0]
        c = V[idx].mean(0)
        # the eye looks out of the skull: its face points from the head's middle through the eye.
        # (tried: mean normal, then the lens's thin axis; both put the iris on the rim, because the
        # rig squashes a round eye and its thin axis is not where it looks)
        n = c - head_mid
        n /= np.linalg.norm(n)
        up = np.array((0.0, 0.0, 1.0)) - n * n[2]
        up /= np.linalg.norm(up)
        side = np.cross(n, up)
        d = V[idx] - c
        dn = d / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-9)
        ang = np.degrees(np.arccos(np.clip(dn @ n, -1, 1)))   # 0 = the front of the eye
        lat = np.abs(dn @ side)
        v = np.where(ang < 55, 0.5, 0.0)
        v = np.where((ang < 50) & (lat < 0.22), 1.0, v)
        val[idx] = v
        pieces[int(r)] = len(idx)
    at = me.attributes.get("iris") or me.attributes.new("iris", "FLOAT", "POINT")
    at.data.foreach_set("value", val)
    nt = m.node_tree
    bsdf = [n_ for n_ in nt.nodes if n_.type == "BSDF_PRINCIPLED"][0]
    a_ = nt.nodes.new("ShaderNodeAttribute")
    a_.attribute_name = "iris"
    a_.attribute_type = "GEOMETRY"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.25, (0.9, 0.92, 0.95, 1)     # white of the eye
    els[1].position, els[1].color = 0.85, (0.02, 0.02, 0.03, 1)    # slit
    e = els.new(0.45)
    e.color = (0.95, 0.7, 0.15, 1)                                   # gold iris
    e2 = els.new(0.6)
    e2.color = (0.85, 0.5, 0.08, 1)
    nt.links.new(a_.outputs["Fac"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(ramp.outputs[0], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.6
    bsdf.inputs["Roughness"].default_value = 0.15
    return {"eyes": len(pieces), "verts_per_eye": list(pieces.values())}


def effects(sc, rigs):
    col = fx_collection(sc)
    rep = {}
    rep["breath"] = fire_breath(sc, col, rigs)
    # the shock shell read as a soap bubble in two snapshots and the painted impact frames already cover
    # 175 and 176, so the impact gets a white-hot spark burst instead (shock_ring is kept for later use)
    rep["impact_burst"] = sparks(sc, col, rigs, [175], n=36, life=10, seed=17, colour=(1.0, 0.7, 0.3),
                                 name="FX_impact", speed=(10.0, 26.0))
    flurry_hits = [h for h, _ in PV3.HITS if 190 < h < 300]
    rep["sparks"] = sparks(sc, col, rigs, flurry_hits)
    rep["cloud_lightning"] = cloud_lightning(sc, col)
    log("cloud lightning", rep["cloud_lightning"])
    fr = rigs["fire"]
    rep["strike_burst"] = sparks(sc, col, rigs, [390], n=40, life=12, seed=41, colour=(0.8, 0.9, 1.0),
                                 name="FX_strike", at=lambda h: PV3.centre(fr, h - F0, ["Chest", "Hips"]),
                                 speed=(6.0, 18.0))
    rep["embers"] = ember_trail(sc, col, rigs)
    # effects take no part in the dragon-only lights
    return rep


def main():
    base, out = arg("--base"), arg("--out")
    bpy.ops.wm.open_mainfile(filepath=base)
    sc = bpy.context.scene
    frig, srig = bpy.data.objects["Fire_Rig"], bpy.data.objects["Storm_Rig"]
    rep = {}
    rigs = PV3.resample(sc, srig, frig)
    log("sampled")
    rep["cameras"] = cameras(sc, rigs)
    rep["markers"] = sorted((m.frame, m.camera.name) for m in sc.timeline_markers)
    rep["shakes"] = PV3.shakes(sc, [175, 390])
    col = PV3.dragon_collection(sc)
    rep["rim"] = PV3.rim_light(sc, col)        # re-aimed from the new cameras
    rep["key"] = key_light(sc, col)
    rep["storm_eyes"] = storm_eyes()
    log("shots and light done")
    if arg("--skip-fx") is None and "--skip-fx" not in sys.argv:
        rep["effects"] = effects(sc, rigs)
        log("effects", rep["effects"])
        rep["calm_spiral"] = calm_spiral_flash()
    sc.frame_set(F0)
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    json.dump(rep, open(out.replace(".blend", "_report.json"), "w"), indent=1, default=str)
    log("saved", out)


if __name__ == "__main__":
    main()
