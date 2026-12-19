"""Grey proxy rigs and helpers for the Vishnu vs Madhu and Kaitabha animatic.

Blender's job here is blocking, camera and timing only (Baibhav, Dec 19):
blocky grey proxies with the right proportions and silhouettes, no materials,
no simulation. Everything is built from Blender's own primitives, modifiers
and Workbench: no add-on was needed for boxes, an ocean and cameras.

Character space: a character faces -Y, up is +Z, its own left is +X.
Limb poses are given as directions in the chest's frame (F, B, U, D, L, R),
so a pose reads like a sentence: right upper arm up and forward.
"""
import math

import bpy
from mathutils import Euler, Quaternion, Vector

FPS = 24
F = Vector((0, -1, 0))
B = Vector((0, 1, 0))
U = Vector((0, 0, 1))
D = Vector((0, 0, -1))
L = Vector((1, 0, 0))   # the character's own left
R = Vector((-1, 0, 0))  # the character's own right


def fr(t):
    """Seconds into the clip -> frame number (frame 1 is t = 0)."""
    return 1 + int(round(t * FPS))


def v(*parts):
    """Sum of direction words, normalised: v(F, D, D) is forward and well down."""
    out = Vector((0, 0, 0))
    for p in parts:
        out += Vector(p)
    return out.normalized()


# ---------------------------------------------------------------- scene basics

def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.fps = FPS
    s.unit_settings.system = 'METRIC'
    return s


def grey(obj, value):
    """Object colour for Workbench (no material): a value only, to keep the
    three characters apart in silhouette."""
    obj.color = (value, value, value, 1.0)


def _mesh_obj(name, kind, size, loc, parent, value, rot=None, segs=12):
    if kind == 'box':
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
    elif kind == 'ball':
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, segments=segs, ring_count=max(6, segs // 2))
    elif kind == 'cyl':
        bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=1.0, vertices=segs)
    elif kind == 'cone':
        bpy.ops.mesh.primitive_cone_add(radius1=0.5, radius2=0.0, depth=1.0, vertices=segs)
    elif kind == 'frustum':
        bpy.ops.mesh.primitive_cone_add(radius1=0.5, radius2=0.32, depth=1.0, vertices=segs)
    elif kind == 'torus':
        bpy.ops.mesh.primitive_torus_add(major_radius=0.5, minor_radius=0.12,
                                         major_segments=24, minor_segments=8)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    if rot is not None:
        o.rotation_euler = Euler([math.radians(a) for a in rot])
    o.location = loc
    if parent is not None:
        o.parent = parent
    grey(o, value)
    return o


def empty(name, loc=(0, 0, 0), parent=None, size=0.3):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = size
    bpy.context.scene.collection.objects.link(e)
    e.location = loc
    if parent is not None:
        e.parent = parent
    e.rotation_mode = 'QUATERNION'
    return e


# ---------------------------------------------------------------- characters

SPECS = {
    # height in metres, shoulder half width, limb thickness, grey value
    'vishnu': dict(H=2.6, sh=0.15, thick=0.95, value=0.85, hips_w=0.12, head=0.13, hw=0.78),
    'madhu': dict(H=15.0, sh=0.205, thick=1.55, value=0.22, hips_w=0.15, head=0.125, hw=1.0),
    'kaitabha': dict(H=16.5, sh=0.15, thick=0.82, value=0.40, hips_w=0.11, head=0.115, hw=0.72),
}


class Char:
    """A blocky character: a root empty, joint empties and box parts."""

    def __init__(self, name):
        self.name = name
        self.sp = SPECS[name]
        self.j = {}
        self.parts = []
        self.last_q = {}
        self._build()

    # proportions, as fractions of the height
    def _build(self):
        sp, H, t, val = self.sp, self.sp['H'], self.sp['thick'], self.sp['value']
        n = self.name
        self.root = empty(f'{n}_root', size=H * 0.1)
        self.root.rotation_mode = 'XYZ'
        hip_h = 0.50 * H
        torso = 0.30 * H
        hips = empty(f'{n}_hips', (0, 0, hip_h), self.root)
        chest = empty(f'{n}_chest', (0, 0, torso * 0.45), hips)
        neck = empty(f'{n}_neck', (0, 0, torso * 0.55), chest)
        head = empty(f'{n}_head', (0, 0, 0.04 * H), neck)
        self.j.update(root=self.root, hips=hips, chest=chest, neck=neck, head=head)

        def part(nm, kind, size, loc, par, value=val, rot=None):
            o = _mesh_obj(f'{n}_{nm}', kind, size, loc, par, value, rot)
            self.parts.append(o)
            return o

        w = sp['sh'] * H
        # pelvis and torso blocks
        part('pelvis', 'box', (sp['hips_w'] * 2.1 * H, 0.10 * H * t, 0.12 * H), (0, 0, 0.0), hips)
        belly_w = w * (1.55 if n == 'madhu' else 1.5)
        part('belly', 'box', (belly_w, 0.11 * H * t, torso * 0.5), (0, 0, torso * 0.2), hips)
        part('ribs', 'box', (w * 2.0, 0.13 * H * t, torso * 0.55), (0, 0, torso * 0.25), chest)
        part('neckb', 'cyl', (0.06 * H * t, 0.06 * H * t, 0.07 * H), (0, 0, 0.0), neck)
        hs = sp['head'] * H
        o_sk = part('skull', 'ball', (hs * sp['hw'], hs * 0.85, hs), (0, 0, hs * 0.5), head)
        o_sk.modifiers.new('smooth', 'SUBSURF').levels = 1
        # face marks: eyes, lids, mouth, nose (they give the video model
        # the head turn and the eye line)
        ey, ez, ex = -hs * 0.40, hs * 0.58, hs * 0.17
        for side, sx in (('l', 1), ('r', -1)):
            part(f'eye_{side}', 'box', (hs * 0.17, hs * 0.05, hs * 0.07), (sx * ex, ey, ez), head, value=0.95)
            lid = part(f'lid_{side}', 'box', (hs * 0.20, hs * 0.06, hs * 0.11), (sx * ex, ey - hs * 0.01, ez + hs * 0.055), head, value=val * 0.8)
            self.j[f'lid_{side}'] = lid
        part('nose', 'box', (hs * 0.09, hs * 0.10, hs * 0.18), (0, ey - hs * 0.03, hs * 0.44), head)
        mouth = part('mouth', 'box', (hs * 0.30, hs * 0.05, hs * 0.04), (0, ey + hs * 0.02, hs * 0.25), head, value=0.12)
        self.j['mouth'] = mouth

        # legs
        thigh, shin = 0.245 * H, 0.235 * H
        for side, sx in (('l', 1), ('r', -1)):
            hipj = empty(f'{n}_thigh_{side}', (sx * sp['hips_w'] * 0.75 * H, 0, -0.03 * H), hips)
            part(f'thigh_{side}', 'box', (0.085 * H * t, 0.085 * H * t, thigh), (0, 0, -thigh / 2), hipj)
            knee = empty(f'{n}_shin_{side}', (0, 0, -thigh), hipj)
            part(f'shin_{side}', 'box', (0.065 * H * t, 0.065 * H * t, shin), (0, 0, -shin / 2), knee)
            ank = empty(f'{n}_foot_{side}', (0, 0, -shin), knee)
            part(f'foot_{side}', 'box', (0.06 * H * t, 0.13 * H, 0.03 * H), (0, -0.04 * H, -0.015 * H), ank)
            self.j[f'thigh_{side}'], self.j[f'shin_{side}'], self.j[f'foot_{side}'] = hipj, knee, ank

        # arms: Vishnu has four (upper and lower pairs), demons two
        sets = [('', 0.0)] if n != 'vishnu' else [('u', 0.03 * H), ('d', -0.075 * H)]
        ua, fa = 0.175 * H, 0.15 * H
        for tag, dz in sets:
            for side, sx in (('l', 1), ('r', -1)):
                key = f'{tag}{side}'
                spread = w * (1.0 if tag != 'd' else 0.92)
                sj = empty(f'{n}_arm_{key}', (sx * spread, 0.0 if tag != 'u' else 0.02 * H, torso * 0.47 + dz), chest)
                part(f'uarm_{key}', 'box', (0.065 * H * t, 0.065 * H * t, ua), (0, 0, -ua / 2), sj)
                ej = empty(f'{n}_fore_{key}', (0, 0, -ua), sj)
                part(f'farm_{key}', 'box', (0.055 * H * t, 0.055 * H * t, fa), (0, 0, -fa / 2), ej)
                hj = empty(f'{n}_hand_{key}', (0, 0, -fa), ej)
                part(f'hand_{key}', 'box', (0.055 * H * t, 0.03 * H * t, 0.07 * H), (0, 0, -0.035 * H), hj)
                tip = empty(f'{n}_tip_{key}', (0, 0, -0.075 * H), hj, size=0.05)
                self.j[f'arm_{key}'], self.j[f'fore_{key}'] = sj, ej
                self.j[f'hand_{key}'], self.j[f'tip_{key}'] = hj, tip

        # silhouette marks
        if n == 'vishnu':
            part('crown', 'frustum', (hs * 0.6, hs * 0.6, hs * 0.55), (0, hs * 0.04, hs * 1.12), head)
            part('crown_tip', 'cone', (hs * 0.25, hs * 0.25, hs * 0.35), (0, hs * 0.04, hs * 1.55), head)
            part('dhoti', 'frustum', (0.30 * H, 0.22 * H, 0.42 * H), (0, 0, -0.19 * H), hips, rot=(180, 0, 0))
            # held objects (the chakra is a free object, see make_chakra)
            part('conch', 'cone', (0.06 * H, 0.06 * H, 0.10 * H), (0, 0, -0.06 * H), self.j['hand_ul'], value=0.95)
            part('mace_shaft', 'cyl', (0.018 * H, 0.018 * H, 0.32 * H), (0, 0, -0.08 * H), self.j['hand_dr'], value=0.7)
            part('mace_head', 'ball', (0.09 * H, 0.09 * H, 0.11 * H), (0, 0, -0.25 * H), self.j['hand_dr'], value=0.7)
            part('lotus', 'cone', (0.07 * H, 0.07 * H, 0.05 * H), (0, -0.02 * H, -0.065 * H), self.j['hand_dl'], value=0.9, rot=(180, 0, 0))
        elif n == 'madhu':
            for sx in (1, -1):
                part(f'tusk_{sx}', 'cone', (hs * 0.09, hs * 0.09, hs * 0.38), (sx * hs * 0.2, ey - hs * 0.05, hs * 0.32), head, value=0.95, rot=(-20, 0, 0))
                part(f'pauldron_{sx}', 'box', (w * 0.55, 0.12 * H, 0.05 * H), (sx * w * 0.95, 0, torso * 0.52), chest, value=0.25)
            part('beard', 'box', (hs * 0.55, hs * 0.3, hs * 0.35), (0, ey + hs * 0.05, hs * 0.12), head, value=0.2)
            # new sheet (Dec 19): topknot plus long hair down the back
            part('topknot', 'ball', (hs * 0.3, hs * 0.3, hs * 0.35), (0, hs * 0.05, hs * 1.1), head, value=0.2)
            part('hair', 'box', (hs * 0.8, hs * 0.25, hs * 1.3), (0, hs * 0.42, hs * 0.1), head, value=0.2)
            # heavy spiked iron mace, right hand: shaft about a quarter of his height
            part('mace_shaft', 'cyl', (0.022 * H, 0.022 * H, 0.22 * H), (0, 0, -0.10 * H), self.j['hand_r'], value=0.22)
            part('mace_head', 'ball', (0.10 * H, 0.10 * H, 0.10 * H), (0, 0, -0.23 * H), self.j['hand_r'], value=0.22)
            for i, (rr, off) in enumerate((((90, 0, 0), (0, -1, 0)), ((-90, 0, 0), (0, 1, 0)), ((0, 90, 0), (1, 0, 0)),
                                           ((0, -90, 0), (-1, 0, 0)), ((180, 0, 0), (0, 0, -1)))):
                k = 0.062 * H
                part(f'mace_spike_{i}', 'cone', (0.025 * H, 0.025 * H, 0.04 * H),
                     (off[0] * k, off[1] * k, -0.23 * H + off[2] * k), self.j['hand_r'], value=0.22, rot=rr)
            self.j['mace_tip'] = empty(f'{n}_mace_tip', (0, 0, -0.23 * H), self.j['hand_r'], size=0.5)
        elif n == 'kaitabha':
            part('topknot', 'ball', (hs * 0.32, hs * 0.32, hs * 0.42), (0, hs * 0.05, hs * 1.12), head, value=0.25)
            for sx in (1, -1):
                part(f'strap_{sx}', 'box', (w * 2.3, 0.14 * H, 0.012 * H), (0, 0, torso * 0.2), chest, value=0.3, rot=(0, sx * 35, 0))
                key = 'l' if sx == 1 else 'r'
                part(f'gauntlet_{key}', 'box', (0.075 * H, 0.075 * H, 0.09 * H), (0, 0, -0.10 * H), self.j[f'fore_{key}'], value=0.7)

        for jn, jo in self.j.items():
            if jo.type == 'EMPTY' and jn not in ('root',):
                jo.rotation_mode = 'QUATERNION'

    # ------------------------------------------------------------ posing
    def place(self, frame, loc=None, yaw=None, scale=None, tilt=None, interp=None):
        r = self.root
        if loc is not None:
            r.location = loc
            r.keyframe_insert('location', frame=frame)
        if yaw is not None or tilt is not None:
            e = list(r.rotation_euler)
            if tilt is not None:
                e[0] = math.radians(tilt)
            if yaw is not None:
                e[2] = math.radians(yaw)
            r.rotation_euler = e
            r.keyframe_insert('rotation_euler', frame=frame)
        if scale is not None:
            r.scale = (scale, scale, scale)
            r.keyframe_insert('scale', frame=frame)

    def _key_q(self, jn, q, frame):
        o = self.j[jn]
        last = self.last_q.get(jn)
        if last is not None and last.dot(q) < 0:
            q = -q
        o.rotation_quaternion = q
        o.keyframe_insert('rotation_quaternion', frame=frame)
        self.last_q[jn] = q.copy()

    def pose(self, frame, p):
        """Key a pose. Keys:
        spine/chest/neck/head: (pitch, yaw, roll) in degrees (pitch + = lean forward)
        arm_<k>: (upper_dir, fore_dir) in chest frame; thigh_<s>: (thigh_dir, shin_dir) in hips frame
        lids: 0 open .. 1 closed;  mouth: (width, open) multipliers
        Joints not named keep their previous key."""
        for k, val in p.items():
            if k in ('hips', 'chest', 'neck', 'head'):
                pitch, yaw, roll = val
                # forward lean = rotate about X so +Z tips toward -Y
                # + pitch leans forward / looks down; yaw turns toward the character's left
                q = Euler((math.radians(pitch), math.radians(roll), math.radians(yaw)), 'XYZ').to_quaternion()
                self._key_q(k, q, frame)
            elif k.startswith('arm_') or k.startswith('thigh_'):
                upper_dir, fore_dir = val
                kk = k.split('_', 1)[1]
                fore_j = ('fore_' if k.startswith('arm_') else 'shin_') + kk
                qu = Vector((0, 0, -1)).rotation_difference(Vector(upper_dir).normalized())
                self._key_q(k, qu, frame)
                local = qu.inverted() @ Vector(fore_dir).normalized()
                qf = Vector((0, 0, -1)).rotation_difference(local)
                self._key_q(fore_j, qf, frame)
            elif k == 'lids':
                for s in ('l', 'r'):
                    lid = self.j[f'lid_{s}']
                    if not hasattr(lid, '_base'):
                        pass
                    base = lid.get('base_z')
                    if base is None:
                        lid['base_z'] = lid.location.z
                        lid['base_sz'] = lid.scale.z
                        base = lid['base_z']
                    hs = self.sp['head'] * self.sp['H']
                    lid.location.z = base - val * hs * 0.06
                    lid.keyframe_insert('location', index=2, frame=frame)
            elif k == 'mouth':
                m = self.j['mouth']
                if m.get('bx') is None:
                    m['bx'], m['bz'] = m.scale.x, m.scale.z
                wmul, omul = val
                m.scale.x = m['bx'] * wmul
                m.scale.z = m['bz'] * omul
                m.keyframe_insert('scale', frame=frame)


def hold(char, f0, f1, p):
    char.pose(f0, p)
    char.pose(f1, p)


# ---------------------------------------------------------------- set pieces

def make_ocean(size_m=60.0, repeat=10, resolution=7, choppy=0.6, scale=1.0, value=0.55, frames=(1, 121), wave_scale=0.55):
    """The plain animated water plane: Blender's built-in Ocean modifier,
    tiled to the horizon. No foam, no spray, no material."""
    me = bpy.data.meshes.new('ocean')
    o = bpy.data.objects.new('ocean', me)
    bpy.context.scene.collection.objects.link(o)
    m = o.modifiers.new('ocean', 'OCEAN')
    m.geometry_mode = 'GENERATE'
    m.resolution = resolution
    m.spatial_size = int(size_m)
    m.repeat_x = repeat
    m.repeat_y = repeat
    m.choppiness = choppy
    m.wave_scale = wave_scale
    m.wind_velocity = 18.0
    m.random_seed = 7
    m.time = 1.0
    m.keyframe_insert('time', frame=frames[0])
    m.time = 1.0 + (frames[1] - frames[0]) / FPS
    m.keyframe_insert('time', frame=frames[1])
    for fc in o.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'
    half = size_m * repeat / 2 - size_m / 2   # the first tile is centred on the origin
    o.location = (-half, -half, 0.0)
    grey(o, value)
    return o


def make_shesha(at=(0, 0, 0), top=3.0, value=0.6):
    """Shesha as a block: a coil on the water, a raised neck and seven hoods
    fanned behind and under Vishnu's feet."""
    root = empty('shesha_root', at)
    root.rotation_mode = 'XYZ'
    _mesh_obj('shesha_coil', 'torus', (6.0, 6.0, 9.0), (0, 0.6, 0.3), root, value)
    _mesh_obj('shesha_neck', 'cyl', (1.1, 1.1, top), (0, 0.6, top / 2), root, value)
    _mesh_obj('shesha_pad', 'cyl', (2.2, 1.6, 0.35), (0, 0.2, top), root, value)
    # seven raised hoods spread flat under his feet, fanned toward the front
    for i in range(7):
        a = math.radians(-66 + 22 * i)
        x, y = math.sin(a) * 1.15, 0.45 - math.cos(a) * 1.15
        _mesh_obj(f'shesha_hood_{i}', 'ball', (0.85, 1.1, 0.28), (x, y, top - 0.05), root, value, rot=(0, 0, -math.degrees(a)))
    return root


def make_chakra(radius=0.32, value=1.0):
    o = _mesh_obj('chakra', 'cyl', (radius * 2, radius * 2, radius * 0.25), (0, 0, 0), None, value, segs=24)
    o.rotation_mode = 'XYZ'
    hub = _mesh_obj('chakra_hub', 'box', (radius * 1.5, radius * 0.25, radius * 0.4), (0, 0, 0), o, 0.3)
    hub.scale = (1.5, 0.25, 1.4)  # a spoke bar, so the spin is visible
    return o


def bake_follow(obj, target, f0, f1, offset=(0, 0, 0)):
    """Key obj's location to a target object's world position each frame."""
    s = bpy.context.scene
    for f in range(f0, f1 + 1):
        s.frame_set(f)
        obj.location = target.matrix_world.translation + Vector(offset)
        obj.keyframe_insert('location', frame=f)


def key_loc(obj, frame, loc, interp=None):
    obj.location = loc
    obj.keyframe_insert('location', frame=frame)


def spin(obj, f0, f1, turns, axis=2, start=0.0):
    obj.rotation_euler[axis] = start
    obj.keyframe_insert('rotation_euler', index=axis, frame=f0)
    obj.rotation_euler[axis] = start + turns * 2 * math.pi
    obj.keyframe_insert('rotation_euler', index=axis, frame=f1)
    fc = obj.animation_data.action.fcurves.find('rotation_euler', index=axis)
    for kp in fc.keyframe_points:
        kp.interpolation = 'LINEAR'


def set_interp(obj, kind='LINEAR', path=None):
    ad = obj.animation_data
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        if path is None or fc.data_path == path:
            for kp in fc.keyframe_points:
                kp.interpolation = kind


# ---------------------------------------------------------------- cameras

def camera(name, lens=50.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36.0
    cd.sensor_fit = 'AUTO'  # 9:16 frame: the 36 mm side is the tall side
    cd.clip_start = 0.05
    cd.clip_end = 6000
    o = bpy.data.objects.new(name, cd)
    bpy.context.scene.collection.objects.link(o)
    o.rotation_mode = 'QUATERNION'
    return o


def aim(cam, frame, pos, look_at, lens=None, roll=0.0):
    """Key a camera at a position looking at a point (plus roll in degrees)."""
    pos, look_at = Vector(pos), Vector(look_at)
    d = (look_at - pos).normalized()
    q = d.to_track_quat('-Z', 'Y')
    if roll:
        q = q @ Quaternion((0, 0, 1), math.radians(roll))
    cam.location = pos
    cam.keyframe_insert('location', frame=frame)
    prev = cam.get('lastq')
    if prev is not None and Quaternion(prev).dot(q) < 0:
        q = -q
    cam['lastq'] = list(q)
    cam.rotation_quaternion = q
    cam.keyframe_insert('rotation_quaternion', frame=frame)
    if lens is not None:
        cam.data.lens = lens
        cam.data.keyframe_insert('lens', frame=frame)


def shake(cam, f0, frames=4, amp=0.03, seed=1):
    """A short decaying shake after a hit: offsets keyed on the camera's
    delta location (so it sits on top of the move)."""
    import random
    rnd = random.Random(seed)
    for i in range(frames + 1):
        k = 1.0 - i / frames
        cam.delta_location = (rnd.uniform(-1, 1) * amp * k, rnd.uniform(-1, 1) * amp * k * 0.5, rnd.uniform(-1, 1) * amp * k)
        cam.keyframe_insert('delta_location', frame=f0 + i)
    cam.delta_location = (0, 0, 0)
    cam.keyframe_insert('delta_location', frame=f0 - 1)
    cam.keyframe_insert('delta_location', frame=f0 + frames + 1)


def cut_to(cam, frame):
    """Bind a camera from this frame on (a hard cut inside a clip)."""
    s = bpy.context.scene
    m = s.timeline_markers.new(f'cut_{cam.name}', frame=frame)
    m.camera = cam
    if frame <= s.frame_start:
        s.camera = cam


# ---------------------------------------------------------------- aiming limbs and heads

def _rot(m):
    return m.to_3x3().normalized().to_quaternion()


def reach(char, arm, target, frame, bend=0.0):
    """Point an arm at a world point at this frame (evaluates the keys so far)."""
    s = bpy.context.scene
    s.frame_set(frame)
    chest = char.j['chest'].matrix_world
    sh = char.j[f'arm_{arm}'].matrix_world.translation
    d = _rot(chest).inverted() @ (Vector(target) - sh).normalized()
    fore = d.copy()
    if bend:
        fore = (d + Vector((0, 0, bend))).normalized()
    char.pose(frame, {f'arm_{arm}': (d, fore)})


def look(char, target, frame, roll=0.0):
    """Turn the head to look at a world point at this frame."""
    s = bpy.context.scene
    s.frame_set(frame)
    neck = char.j['neck'].matrix_world
    hd = char.j['head'].matrix_world.translation
    d = _rot(neck).inverted() @ (Vector(target) - hd).normalized()
    yaw = math.degrees(math.atan2(d.x, -d.y))
    pitch = math.degrees(math.atan2(-d.z, math.hypot(d.x, d.y)))
    char.pose(frame, {'head': (pitch, yaw, roll)})


def world_of(obj, frame):
    bpy.context.scene.frame_set(frame)
    return obj.matrix_world.translation.copy()
