"""The 11 generation clips (plus the plain wide for shot 6) of the Vishnu vs
Madhu and Kaitabha reel, blocked to the direction plan
(/mnt/project-files/series/vishnu-madhu-kaitabha-direction.md, section 7 and 9).

Each clip is its own small world: what has to hold across clips is screen
direction (Madhu screen left, Kaitabha screen right, Vishnu between), scale
and timing, not one shared set. Times below are seconds inside the clip.
"""
import math
import random

import bpy
from mathutils import Quaternion, Vector

import rig
from rig import B, D, F, L, R, U, fr, v

VISHNU_FEET = 3.0          # Shesha's hoods, metres above the water
MADHU_Z = -7.0             # waist-deep: hips (7.5 m up the body) at 0.5 m
KAITABHA_Z = -7.75


# ---------------------------------------------------------------- shared poses

V_REST = {
    'arm_ur': (v(R, R, D), v(U, U, R)),    # chakra hand up beside the head
    'arm_ul': (v(L, L, D), v(U, U, L)),    # conch hand up on the other side
    'arm_dr': (v(D, D, R), v(D)),          # mace hanging
    'arm_dl': (v(D, D, L, F), v(F, D)),    # lotus held low
    'thigh_l': (v(D, L * 0.1), v(D)), 'thigh_r': (v(D, R * 0.1), v(D)),
    'chest': (0, 0, 0), 'head': (0, 0, 0), 'lids': 0.0, 'mouth': (1.0, 1.0),
}

M_READY = {
    'arm_r': (v(R, D, F), v(F, D, D)),     # mace forward and low
    'arm_l': (v(L, D, F), v(D, F)),
    'chest': (12, 0, 0), 'head': (-8, 0, 0), 'lids': 0.0, 'mouth': (1.0, 1.0),
    'thigh_l': (v(D, L * 0.25), v(D)), 'thigh_r': (v(D, R * 0.25), v(D)),
}
K_READY = {
    'arm_l': (v(L, D, F), v(F, U)),        # fists up
    'arm_r': (v(R, D, F), v(F, U)),
    'chest': (10, 0, 0), 'head': (-6, 0, 0), 'lids': 0.0, 'mouth': (1.0, 1.0),
    'thigh_l': (v(D, L * 0.25), v(D)), 'thigh_r': (v(D, R * 0.25), v(D)),
}


def merge(*ps):
    out = {}
    for p in ps:
        out.update(p)
    return out


def heave(c, t0, t1, period=1.3, amp=4.0, base=10.0, phase=0.0):
    """Chest heaving: the demons are tired, Vishnu never is."""
    t = t0
    i = 0
    while t <= t1 + 1e-6:
        c.pose(fr(t), {'chest': (base + (amp if (i + int(phase)) % 2 else -amp * 0.3), 0, 0)})
        t += period / 2
        i += 1


def talk(c, t0, t1, rate=0.12, opens=(1.0, 2.6), width=1.0):
    """Small mouth flaps for a spoken line (lip sync comes later)."""
    t, i = t0, 0
    while t < t1:
        c.pose(fr(t), {'mouth': (width, opens[i % 2])})
        t += rate
        i += 1
    c.pose(fr(t1), {'mouth': (width, 1.0)})


def ring(name, center, r0, r1, t0, t1, z=0.15, value=0.95, thick=0.12):
    """A flat growing ring on the water: shockwaves, laugh rings, ripples."""
    o = rig._mesh_obj(name, 'torus', (1, 1, 1), center, None, value)
    o.location.z = z
    for t, r in ((t0, r0), (t1, r1)):
        s = max(r * 2, 0.01)
        o.scale = (s, s, max(0.4, thick * r))
        o.keyframe_insert('scale', frame=fr(t))
    o.hide_render = True
    o.keyframe_insert('hide_render', frame=1)
    o.hide_render = False
    o.keyframe_insert('hide_render', frame=fr(t0))
    rig.set_interp(o, 'CONSTANT', 'hide_render')
    fc = o.animation_data.action.fcurves.find('scale', index=0)
    return o


def show_between(o, t0, t1):
    o.hide_render = True
    o.keyframe_insert('hide_render', frame=1)
    o.hide_render = False
    o.keyframe_insert('hide_render', frame=fr(t0))
    if t1 is not None:
        o.hide_render = True
        o.keyframe_insert('hide_render', frame=fr(t1))
    rig.set_interp(o, 'CONSTANT', 'hide_render')


def chakra_on_finger(vi, ch, t0, t1):
    rig.bake_follow(ch, vi.j['tip_ur'], fr(t0), fr(t1), offset=(0, 0, 0.32))


def flank_cast(seed=0):
    """Vishnu at centre on Shesha, facing camera; demons on his flanks,
    a little behind him, facing him (screen left Madhu, screen right Kaitabha)."""
    sh = rig.make_shesha(top=VISHNU_FEET)
    vi = rig.Char('vishnu')
    ma = rig.Char('madhu')
    ka = rig.Char('kaitabha')
    vi.place(1, loc=(0, 0, VISHNU_FEET), yaw=0, scale=1)
    ma.place(1, loc=(-9.5, 6, MADHU_Z), yaw=58, scale=1)
    ka.place(1, loc=(9.5, 6, KAITABHA_Z), yaw=-58, scale=1)
    vi.pose(1, V_REST)
    ma.pose(1, M_READY)
    ka.pose(1, K_READY)
    ch = rig.make_chakra()
    return sh, vi, ma, ka, ch


# ---------------------------------------------------------------- clip 1

def clip01():
    """Reveal: the wide stand-off. Shot 2 (0-2.0 s, slow push in),
    shot 16 (2.0-3.2 s, locked, the smug demons in endless water),
    shot 9 (3.3-4.5 s, locked, heaving, heads turn to Vishnu)."""
    sh, vi, ma, ka, ch = flank_cast()
    # Vishnu: upper right arm raised, hand open, waiting for the chakra
    raised = {'arm_ur': (v(R, U, U), v(U))}
    vi.pose(fr(0), raised)
    vi.pose(fr(5), raised)
    # the chakra arcs in from upper right of screen (world +X, high) to the finger
    s = bpy.context.scene
    path = [(0.0, (16, -4, 22)), (0.6, (10, -3, 16)), (1.2, (3, -1.5, 9.5))]
    for t, p in path:
        rig.key_loc(ch, fr(t), p)
    chakra_on_finger(vi, ch, 1.6, 5.0)
    rig.spin(ch, fr(0), fr(5), 9, axis=2)
    # demons heave 0-2.0
    heave(ma, 0.0, 2.0, base=12, phase=0)
    heave(ka, 0.0, 2.0, base=10, phase=1)
    # 2.0-3.2 smug: upright, chins up, Madhu points down at the water
    smug_m = {'chest': (-4, 0, 0), 'head': (-14, 0, 0), 'arm_l': (v(L, D, F, F), v(F, D, D)), 'mouth': (1.6, 1.0)}
    smug_k = {'chest': (-5, 0, 0), 'head': (-12, 0, 0), 'arm_l': (v(L, D), v(D)), 'arm_r': (v(R, D), v(D)), 'mouth': (1.6, 1.0)}
    ma.pose(fr(2.0), smug_m)
    ka.pose(fr(2.0), smug_k)
    ma.pose(fr(3.15), smug_m)
    ka.pose(fr(3.15), smug_k)
    # 3.3-4.5 heaving again, heads turn to Vishnu as he speaks
    back_m = {k: M_READY[k] for k in ('arm_l', 'mouth')}
    back_k = {k: K_READY[k] for k in ('arm_l', 'arm_r', 'mouth')}
    ma.pose(fr(3.35), back_m)
    ka.pose(fr(3.35), back_k)
    heave(ma, 3.35, 5.0, base=12)
    heave(ka, 3.35, 5.0, base=10, phase=1)
    target = Vector((0, 0, VISHNU_FEET + 2.4))
    ma.pose(fr(3.35), {'head': (0, -25, 0)})
    ka.pose(fr(3.35), {'head': (0, 25, 0)})
    rig.look(ma, target, fr(4.3))
    rig.look(ka, target, fr(4.3))
    talk(vi, 3.6, 4.9, opens=(1.0, 1.8))

    cam_a = rig.camera('S02', 24)
    look_pt = (0, 8, 8.5)
    rig.aim(cam_a, fr(0), (0, -26, 2.4), look_pt)
    rig.aim(cam_a, fr(2.0), (0, -23.2, 2.45), look_pt)
    cam_b = rig.camera('S16_S09', 24)
    rig.aim(cam_b, fr(2.0), (0, -23.2, 2.45), look_pt)
    rig.cut_to(cam_a, 1)
    rig.cut_to(cam_b, fr(2.0))
    return dict(dur=5.0, far=120.0, light=(0.0, 1.0))


# ---------------------------------------------------------------- clip 2

def clip02():
    """Exchange: Madhu's charge (shot 3, 0-1.0), Vishnu's mace hits Madhu's
    jaw (shot 4, 1.2-2.5), the conch shockwave throws Kaitabha (shot 5, 3.0-4.5)."""
    sh, vi, ma, ka, ch = flank_cast()
    chakra_on_finger(vi, ch, 0, 5.0)
    rig.spin(ch, fr(0), fr(5), 8, axis=2)
    # ---- shot 3: Madhu charges left to right toward Vishnu
    crouch = {'chest': (28, 0, 0), 'head': (-25, 0, 0),
              'arm_r': (v(R, U, B, B), v(U, B)),     # mace raised over his right shoulder
              'arm_l': (v(L, F, D), v(F))}
    ma.place(fr(0), loc=(-30, 5, MADHU_Z - 0.6), yaw=88)
    ma.pose(fr(0), crouch)
    ma.place(fr(1.0), loc=(-17, 3.2, MADHU_Z), yaw=86)
    ma.pose(fr(1.0), merge(crouch, {'chest': (22, 0, 0)}))
    ma.place(fr(1.25), loc=(-4.2, 1.3, MADHU_Z), yaw=80)
    # water wall off his chest (a cone placeholder) during the charge
    # the wall of water splitting off his chest: a bow wave, two sheets in a V
    for side in (1, -1):
        wall = rig._mesh_obj(f'water_wall_{side}', 'box', (5, 0.3, 3.0), (0, 0, 0), None, 0.62, rot=(0, -20, side * 35))
        for t, x, y in ((0.0, -27.0, 5.0 + side * 2.2), (1.0, -14.0, 3.2 + side * 2.2), (1.25, -2.5, 1.4 + side * 2.2)):
            rig.key_loc(wall, fr(t), (x, y, 1.8))
        show_between(wall, 0.15, 1.15)
    cam3 = rig.camera('S03', 35)
    for t in (0.0, 0.25, 0.5, 0.75, 1.0, 1.1):
        p = rig.world_of(ma.j['chest'], fr(t))
        rig.aim(cam3, fr(t), (p.x - 1.0, -11.0, 1.8), (p.x + 1.8, p.y, 5.5))

    # ---- shot 4: Madhu's mace comes down, Vishnu's mace rises to his jaw
    ma.pose(fr(1.25), {'chest': (35, 0, 0), 'head': (-30, 0, 0),
                       'arm_r': (v(R, U, U, B), v(U, B)), 'arm_l': (v(L, F, D), v(F, D))})
    # Madhu swings down: anticipation hold, then the swing
    ma.pose(fr(1.55), {'arm_r': (v(R, U, U, B, B), v(U, B, B)), 'chest': (30, 0, 0)})
    ma.pose(fr(1.85), {'arm_r': (v(R, F, U), v(F, D)), 'chest': (50, -10, 0), 'head': (-35, 0, 0)})
    vi.pose(fr(1.3), {'chest': (0, -10, 0), 'arm_dr': (v(D, R, F), v(D, F))})
    vi.pose(fr(1.6), {'chest': (0, 20, 0), 'arm_dr': (v(D, R, R, B), v(D, B))})   # wind up, mace low behind his hip
    vi.pose(fr(1.73), {'chest': (0, 20, 0), 'arm_dr': (v(D, R, R, B), v(D, B))})  # 3 held frames
    vi.pose(fr(1.86), {'chest': (-6, -25, 0), 'arm_dr': (v(U, R, F), v(U, F, L))})  # contact
    vi.pose(fr(2.4), {'chest': (-4, -22, 0), 'arm_dr': (v(U, L, F), v(L, U))})    # finish at shoulder height across his body
    rig.look(vi, Vector((-4, 1, 7)), fr(1.4))
    # Madhu's head and upper body thrown back and to the left
    ma.pose(fr(1.86), {'head': (-25, 0, 0)})
    ma.pose(fr(2.05), {'chest': (-18, 15, 0), 'head': (-50, 20, 10), 'arm_r': (v(R, R, U), v(R, U)), 'arm_l': (v(L, U), v(L, U))})
    ma.place(fr(1.86), loc=(-4.2, 1.3, MADHU_Z), yaw=80)
    ma.place(fr(2.5), loc=(-8.5, 2.2, MADHU_Z - 0.4), yaw=80, tilt=0)
    jaw = rig.world_of(ma.j['head'], fr(1.86)) + Vector((0, 0, 0.3))
    rig.reach(vi, 'dr', jaw, fr(1.86))
    cam4 = rig.camera('S04', 50)
    rig.aim(cam4, fr(1.1), (2.0, -12.5, 5.2), (-2.0, 2.0, 5.6))
    rig.aim(cam4, fr(2.75), (2.0, -12.5, 5.2), (-2.0, 2.0, 5.6))
    rig.shake(cam4, fr(1.86), frames=4, amp=0.06)

    # ---- shot 5: Kaitabha lunges, conch blast, ring, Kaitabha thrown back right
    ka.place(fr(2.75), loc=(16, 8, KAITABHA_Z), yaw=-70)
    ka.pose(fr(2.75), {'chest': (20, 0, 0), 'arm_l': (v(L, B, U), v(U, F)), 'arm_r': (v(R, B, U), v(U, F))})
    ka.place(fr(3.45), loc=(7.5, 4.5, KAITABHA_Z), yaw=-62)
    ka.pose(fr(3.45), {'chest': (34, 0, 0), 'arm_l': (v(L, B, B, U), v(U, B)), 'arm_r': (v(R, B, B, U), v(U, B))})
    ka.place(fr(3.6), loc=(7.2, 4.4, KAITABHA_Z), yaw=-62, tilt=0)
    ka.place(fr(4.5), loc=(17, 9.5, KAITABHA_Z - 1.0), yaw=-62, tilt=-38)
    ka.pose(fr(4.3), {'chest': (-20, 0, 0), 'head': (-30, 0, 0), 'arm_l': (v(L, U, F), v(U)), 'arm_r': (v(R, U, F), v(U))})
    vi.pose(fr(2.75), {'chest': (0, 0, 0), 'arm_dr': V_REST['arm_dr'], 'arm_ul': (v(L, D, F), v(F, U, R))})
    vi.pose(fr(3.3), {'arm_ul': (v(L, F, D), v(R, U, F)), 'head': (-8, 0, 0)})   # conch at his lips
    vi.pose(fr(4.6), {'arm_ul': (v(L, F, D), v(R, U, F))})
    rig.reach(vi, 'ul', world_mouth(vi, fr(3.3)), fr(3.3), bend=0.0)
    # Madhu recovering on the left
    ma.place(fr(2.75), loc=(-11, 4, MADHU_Z - 0.4), yaw=70, tilt=0)
    ma.pose(fr(2.75), merge(M_READY, {'chest': (30, 0, 0)}))
    ma.place(fr(4.5), loc=(-12, 4.5, MADHU_Z), yaw=68)
    ma.pose(fr(4.5), M_READY)
    ring('shockwave', (0, 0, 0), 1.0, 55.0, 3.55, 4.7)
    cam5 = rig.camera('S05', 35)
    rig.aim(cam5, fr(2.75), (5, -38, 15), (2.5, 3, 4.5))
    rig.aim(cam5, fr(5.0), (5, -38, 15), (2.5, 3, 4.5))
    rig.cut_to(cam3, 1)
    rig.cut_to(cam4, fr(1.1))
    rig.cut_to(cam5, fr(2.75))
    return dict(dur=5.0, far=90.0, light=(-0.6, 0.6))


def world_mouth(vi, frame):
    p = rig.world_of(vi.j['mouth'], frame)
    return p + Vector((0, -0.15, 0))


# ---------------------------------------------------------------- clip 3

def clip03():
    """Chakra clash. Shot 1 (0-1.2, the hook: the chakra strikes Madhu's mace
    head at the lens and ricochets up and out right) and shot 8 (1.5-4.5: whip
    pan with the chakra skimming the sea, both demons catch it, it grinds,
    then spits back toward Vishnu off screen right)."""
    sh, vi, ma, ka, ch = flank_cast()
    s = bpy.context.scene
    Dp = Vector((-22, 22, 0))           # where the demons stand together, left and behind Vishnu
    cam_pos8 = Vector((-15.5, 8.5, 1.4))
    fwd = (Dp - cam_pos8)
    fwd.z = 0
    fwd.normalize()
    right = Vector((fwd.y, -fwd.x, 0))  # camera right
    m_spot = Dp - right * 4.5
    k_spot = Dp + right * 4.5
    yaw_face = math.degrees(math.atan2(-fwd.x, fwd.y))  # facing the camera's way back

    def yaw_to(src, dst):
        d = dst - src
        return math.degrees(math.atan2(d.x, -d.y))
    # ---- shot 1: Madhu at his spot, mace held across his body; the camera
    # sits low in front of his belly, under the mace, so the chakra comes
    # straight at the lens and strikes the mace head just before it.
    ma.place(fr(0), loc=(m_spot.x, m_spot.y, MADHU_Z), yaw=yaw_to(m_spot, Vector((0, 0, 0))) + 10)
    ka.place(fr(0), loc=(k_spot.x + 6, k_spot.y + 4, KAITABHA_Z), yaw=yaw_to(k_spot, Vector((0, 0, 0))))
    # backhand across his body, from his left to his right: with the camera
    # looking his way, his left is screen left, so the mace head enters from the left
    swing0 = (v(F, L * 0.55, U * 0.05), v(F, L * 0.55, U * 0.05))
    swing1 = (v(F, R * 0.25), v(F, R * 0.25))
    ma.pose(fr(0), {'arm_r': swing0, 'arm_l': (v(L, F, D), v(F, R * 0.5)), 'chest': (8, -12, 0), 'head': (8, 10, 0)})
    ma.pose(fr(0.8), {'arm_r': swing1, 'chest': (8, 6, 0)})
    ma.pose(fr(1.2), {'arm_r': (v(F, R * 0.45, D * 0.6), v(F, R * 0.45, D * 0.6)), 'chest': (6, -10, 0)})
    s.frame_set(1)
    ma.place(fr(1.3), loc=tuple(ma.root.location), yaw=math.degrees(ma.root.rotation_euler[2]))
    ka.place(fr(1.3), loc=tuple(ka.root.location), yaw=math.degrees(ka.root.rotation_euler[2]))
    M = rig.world_of(ma.j['mace_tip'], fr(0.8))
    s.frame_set(fr(0.8))
    mfwd = ma.j['chest'].matrix_world.to_3x3().normalized() @ Vector((0, -1, 0))
    mfwd.z = 0
    mfwd.normalize()
    cam1_pos = M - mfwd * 6.5 + Vector((0, 0, -1.6))
    cam1 = rig.camera('S01', 85)
    look1 = M + Vector((0, 0, 0.2))
    rig.aim(cam1, fr(0), cam1_pos, look1)
    rig.aim(cam1, fr(1.35), cam1_pos, look1)
    rig.shake(cam1, fr(0.8), frames=3, amp=0.03)
    axis = (M - cam1_pos).normalized()
    src = M + axis * 70
    cam_right = axis.cross(Vector((0, 0, 1))).normalized()
    rig.key_loc(ch, fr(0), src)
    rig.key_loc(ch, fr(0.8), M + axis * 0.5)
    rig.set_interp(ch, 'LINEAR', 'location')
    out = M + Vector((0, 0, 4)) + cam_right * 3 - axis * 0.5
    rig.key_loc(ch, fr(1.2), out)
    # sparks: a few chips flying out from the contact (placeholders)
    rnd = random.Random(3)
    for i in range(10):
        sp = rig._mesh_obj(f'spark_{i}', 'box', (0.12, 0.12, 0.12), M, None, 1.0)
        d = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.3, 1))).normalized()
        rig.key_loc(sp, fr(0.8), M)
        rig.key_loc(sp, fr(1.2), M + d * rnd.uniform(2.5, 4.0))
        show_between(sp, 0.8, 1.3)
    # ---- shot 8: demons step together and brace; chakra skims the sea and is caught
    ma.place(fr(1.35), loc=(m_spot.x - right.x * 2, m_spot.y - right.y * 2, MADHU_Z), yaw=yaw_face - 25)
    ka.place(fr(1.35), loc=(k_spot.x + right.x * 2, k_spot.y + right.y * 2, KAITABHA_Z), yaw=yaw_face + 25)
    ma.place(fr(2.1), loc=(m_spot.x, m_spot.y, MADHU_Z - 0.3), yaw=yaw_face - 30)
    ka.place(fr(2.1), loc=(k_spot.x, k_spot.y, KAITABHA_Z - 0.3), yaw=yaw_face + 30)
    catch = Dp + Vector((0, 0, 4.5)) - fwd * 1.5
    brace_m = {'chest': (18, 0, 0), 'head': (-10, 0, 0), 'thigh_l': (v(D, L * 0.4), v(D)), 'thigh_r': (v(D, R * 0.4), v(D))}
    brace_k = {'chest': (18, 0, 0), 'head': (-10, 0, 0), 'thigh_l': (v(D, L * 0.4), v(D)), 'thigh_r': (v(D, R * 0.4), v(D))}
    ma.pose(fr(1.35), merge(M_READY, {'chest': (6, 0, 0)}))
    ka.pose(fr(1.35), merge(K_READY, {'chest': (6, 0, 0)}))
    ma.pose(fr(2.1), brace_m)
    ka.pose(fr(2.1), brace_k)
    for t in (2.1, 2.3, 3.4):
        rig.reach(ma, 'r', catch + right * -1.2 + Vector((0, 0, 1.2)), fr(t))
        rig.reach(ma, 'l', catch + right * -1.5, fr(t))
        rig.reach(ka, 'l', catch + right * 1.0 + Vector((0, 0, 0.5)), fr(t))
        rig.reach(ka, 'r', catch + right * 1.0 - Vector((0, 0, 0.5)), fr(t))
    ma.pose(fr(3.7), {'chest': (-10, 0, 0), 'head': (-25, 0, 0)})
    ka.pose(fr(3.7), {'chest': (-10, 0, 0), 'head': (-25, 0, 0)})
    rig.reach(ma, 'r', catch + right * -3 + Vector((0, 0, 3)), fr(3.8))
    rig.reach(ka, 'l', catch + right * 3 + Vector((0, 0, 3)), fr(3.8))
    # chakra: from Vishnu's side (camera right), along the water, into the catch
    start8 = Vector((-8.0, 12.5, 1.2))
    ch_keys = [(1.35, start8), (1.95, start8 + (catch - start8) * 0.55 + Vector((0, 0, -0.6))), (2.3, catch)]
    for t, p in ch_keys:
        rig.key_loc(ch, fr(t), p)
    # grinding: tiny jitter in place for about a second
    rnd = random.Random(5)
    t = 2.35
    while t < 3.4:
        rig.key_loc(ch, fr(t), catch + Vector((rnd.uniform(-0.15, 0.15), rnd.uniform(-0.15, 0.15), rnd.uniform(-0.15, 0.15))))
        t += 0.08
    rig.key_loc(ch, fr(3.4), catch)
    rig.key_loc(ch, fr(4.0), Vector((6, -2, 6)))
    rig.key_loc(ch, fr(5.0), Vector((14, -8, 8)))
    rig.spin(ch, fr(0), fr(5), 14, axis=2)
    # trench in the water behind the chakra
    tr = rig._mesh_obj('trench', 'box', (1, 1.2, 0.3), start8, None, 0.7)
    tr.rotation_euler = (0, 0, math.atan2(catch.y - start8.y, catch.x - start8.x))
    for t, k in ((1.5, 0.0), (2.3, 1.0)):
        L_ = (catch - start8).length * k
        mid = start8 + (catch - start8) * (k / 2)
        tr.location = (mid.x, mid.y, 0.2)
        tr.keyframe_insert('location', frame=fr(t))
        tr.scale = (max(L_, 0.1), 1.2, 0.3)
        tr.keyframe_insert('scale', frame=fr(t))
    show_between(tr, 1.5, None)
    ring('blowout', Dp, 2.0, 30.0, 2.3, 3.3)
    cam8 = rig.camera('S08', 24)
    d0 = (start8 - cam_pos8)
    d0.z = 0
    d0 = Quaternion((0, 0, 1), math.radians(10)) @ d0.normalized()   # chakra sits right of centre
    look_start = cam_pos8 + d0 * 12 + Vector((0, 0, 0.5))
    rig.aim(cam8, fr(1.35), cam_pos8, look_start)
    rig.aim(cam8, fr(1.5), cam_pos8, look_start)
    mid_look = cam_pos8 + (start8 + (catch - start8) * 0.6 - cam_pos8)
    rig.aim(cam8, fr(1.95), cam_pos8, mid_look + Vector((0, 0, 1)))
    rig.aim(cam8, fr(2.25), cam_pos8 + Vector((0, 0, -0.4)), Dp + Vector((0, 0, 6.5)))
    rig.aim(cam8, fr(5.0), cam_pos8 + Vector((0, 0, -0.4)), Dp + Vector((0, 0, 6.5)))
    rig.shake(cam8, fr(2.3), frames=5, amp=0.08)
    rig.cut_to(cam1, 1)
    rig.cut_to(cam8, fr(1.35))
    vi.pose(fr(0), {'arm_ur': (v(R, F, U), v(F, U))})
    return dict(dur=5.0, far=70.0, light=(0.8, 0.4))


# ---------------------------------------------------------------- clip 4 and 7 (close-ups)

def vishnu_close_cast():
    sh = rig.make_shesha(top=VISHNU_FEET)
    vi = rig.Char('vishnu')
    vi.place(1, loc=(0, 0, VISHNU_FEET), yaw=0, scale=1)
    vi.pose(1, V_REST)
    ch = rig.make_chakra()
    # the demons stay in the world, far and soft, for the eye line
    ma = rig.Char('madhu')
    ka = rig.Char('kaitabha')
    # for the eye line the demons stand a little in front of him, left and right
    ma.place(1, loc=(-11, -5, MADHU_Z), yaw=110)
    ka.place(1, loc=(11, -5, KAITABHA_Z), yaw=-110)
    ma.pose(1, M_READY)
    ka.pose(1, K_READY)
    return sh, vi, ch, ma, ka


def head_point(vi, frame, dz=0.0):
    return rig.world_of(vi.j['head'], frame) + Vector((0, 0, 0.17 + dz))


def clip04():
    """Vishnu close-up A: shot 7 (0-1.2, three-quarter to screen left, eyes
    half close, the chakra lifts off his finger), shot 12 (1.2-3.5, looking up
    screen left at Madhu, a pitying smile, then "पहले... वचन दो"), shot 17
    (3.5-5.0, locked, tiny smile, "तथास्तु" and a slight nod)."""
    sh, vi, ch, ma, ka = vishnu_close_cast()
    # shot 7: hand at frame edge (his right = screen left), chakra on a finger
    hand7 = {'arm_ur': (v(R, D, F), v(U, F, L * 0.3))}
    vi.pose(fr(0), merge(hand7, {'head': (2, -35, 0), 'lids': 0.0}))
    vi.pose(fr(0.3), {'lids': 0.0})
    vi.pose(fr(1.0), {'lids': 0.55})
    vi.pose(fr(1.2), merge(hand7, {'head': (2, -35, 0)}))
    chakra_on_finger(vi, ch, 0, 0.45)
    tip = rig.world_of(vi.j['tip_ur'], fr(0.45)) + Vector((0, 0, 0.32))
    rig.key_loc(ch, fr(1.2), tip + Vector((0, 0, 0.45)))
    rig.spin(ch, fr(0), fr(0.45), 1.5, axis=2)
    rig.spin(ch, fr(0.45), fr(1.25), 5, axis=2, start=1.5 * 2 * math.pi)
    # shot 12: looking up toward screen left at Madhu
    vi.pose(fr(1.25), {'lids': 0.15, 'mouth': (1.0, 1.0), 'head': (-14, -30, 0)})   # up, toward screen left (Madhu)
    vi.pose(fr(1.7), {'mouth': (1.0, 1.0)})
    vi.pose(fr(2.2), {'mouth': (1.35, 1.0), 'lids': 0.25})          # the pitying smile
    talk(vi, 2.6, 3.25, rate=0.13, width=1.2)                         # "पहले... वचन दो।"
    h = vi.last_q.get('head')
    vi.pose(fr(3.2), {'head': (-14, -30, 0)})
    vi.pose(fr(3.45), {'head': (-19, -30, 0)})                     # slight lift of the chin
    rig.key_loc(ch, fr(1.25), tip + Vector((0, 0, 0.45)))
    rig.key_loc(ch, fr(5.0), tip + Vector((0, 0, 0.45)))
    # shot 17: front-ish, tiny smile, nod on "तथास्तु"
    vi.pose(fr(3.5), {'head': (-4, -14, 0), 'mouth': (1.25, 1.0), 'lids': 0.2})
    vi.pose(fr(3.95), {'head': (-4, -14, 0)})
    talk(vi, 4.0, 4.5, rate=0.12, width=1.15)
    vi.pose(fr(4.6), {'head': (6, -13, 0)})
    vi.pose(fr(4.85), {'head': (-1, -14, 0)})

    cam7 = rig.camera('S07', 85)
    hp = head_point(vi, fr(0.6))
    rig.aim(cam7, fr(0), hp + Vector((0.25, -1.75, 0.05)), hp + Vector((-0.1, 0, 0.02)))
    rig.aim(cam7, fr(1.2), hp + Vector((0.22, -1.55, 0.05)), hp + Vector((-0.1, 0, 0.02)))
    cam12 = rig.camera('S12', 85)
    hp = head_point(vi, fr(2.0))
    rig.aim(cam12, fr(1.2), hp + Vector((0.12, -1.40, -0.22)), hp + Vector((-0.04, 0, 0.03)))
    rig.aim(cam12, fr(3.5), hp + Vector((0.11, -1.26, -0.20)), hp + Vector((-0.04, 0, 0.03)))
    cam17 = rig.camera('S17', 85)
    hp = head_point(vi, fr(4.2))
    rig.aim(cam17, fr(3.5), hp + Vector((-0.1, -1.40, -0.05)), hp + Vector((0, 0, -0.01)))
    rig.aim(cam17, fr(5.0), hp + Vector((-0.1, -1.40, -0.05)), hp + Vector((0, 0, -0.01)))
    rig.cut_to(cam7, 1)
    rig.cut_to(cam12, fr(1.2))
    rig.cut_to(cam17, fr(3.5))
    return dict(dur=5.0, near=1.0, far=4.0, light=(0.0, -1.0))


def clip07():
    """Vishnu close-up B: one unbroken push from close-up to extreme close-up
    on his eyes for line 5 (shot 14, 0-4.3), then his still eyes for the kill
    (shot 19, 4.3-5.0, locked)."""
    sh, vi, ch, ma, ka = vishnu_close_cast()
    vi.pose(fr(0), {'head': (-3, -8, 0), 'mouth': (1.2, 1.0), 'lids': 0.1})
    talk(vi, 0.35, 0.9, rate=0.13, width=1.1)                    # "तो..."
    vi.pose(fr(1.15), {'lids': 0.1})
    vi.pose(fr(1.3), {'lids': 1.0})                               # slow blink before "अभी"
    vi.pose(fr(1.5), {'lids': 0.1})
    talk(vi, 1.6, 4.1, rate=0.14, width=1.1)
    vi.pose(fr(4.3), {'head': (-3, -8, 0), 'lids': 0.1})
    vi.pose(fr(5.0), {'head': (-3, -8, 0), 'lids': 0.1})
    chakra_on_finger(vi, ch, 0, 5.0)
    cam = rig.camera('S14_S19', 85)
    hp = head_point(vi, fr(2.0))
    eyes = (rig.world_of(bpy.data.objects['vishnu_eye_l'], fr(2.0)) + rig.world_of(bpy.data.objects['vishnu_eye_r'], fr(2.0))) / 2
    rig.aim(cam, fr(0), hp + Vector((-0.2, -1.55, -0.02)), hp + Vector((0, 0, -0.01)))
    rig.aim(cam, fr(4.3), eyes + Vector((-0.04, -0.42, 0.0)), eyes)
    rig.aim(cam, fr(5.0), eyes + Vector((-0.04, -0.42, 0.0)), eyes)
    rig.cut_to(cam, 1)
    return dict(dur=5.0, near=0.25, far=3.0, light=(0.0, -1.0))


# ---------------------------------------------------------------- clip 5

def clip05():
    """Shot 10: the boon offer. Medium, slightly low, slow push in. The lower
    left hand rises from the hip to chest height with the lotus, palm up,
    offered toward the demons; a gold ring spreads around him."""
    sh, vi, ma, ka, ch = flank_cast()
    # pull the demons in and back so they sit soft on both sides of the frame
    ma.place(1, loc=(-7.5, 22, MADHU_Z), yaw=20)
    ka.place(1, loc=(7.5, 22, KAITABHA_Z), yaw=-20)
    heave(ma, 0, 5, base=10)
    heave(ka, 0, 5, base=8, phase=1)
    chakra_on_finger(vi, ch, 0, 5.0)
    rig.spin(ch, fr(0), fr(5), 6, axis=2)
    vi.pose(fr(0), {'arm_dl': (v(D, D, L), v(D, F * 0.2)), 'head': (-4, 0, 0)})
    vi.pose(fr(1.6), {'arm_dl': (v(D, D, L), v(D, F * 0.2))})
    vi.pose(fr(3.4), {'arm_dl': (v(D, F, L * 0.4), v(F, F, U * 0.3, L * 0.3))})  # lotus at chest height, palm up
    vi.pose(fr(5.0), {'arm_dl': (v(D, F, L * 0.4), v(F, F, U * 0.3, L * 0.3))})
    talk(vi, 0.2, 4.6, rate=0.14)
    ring('gold_ring', (0, 0, 0), 0.5, 9.0, 1.8, 4.8, z=VISHNU_FEET + 1.0, value=1.0, thick=0.03)
    cam = rig.camera('S10', 50)
    hp = Vector((0, 0, VISHNU_FEET + 1.35))
    rig.aim(cam, fr(0), (0.4, -8.6, VISHNU_FEET + 0.6), hp + Vector((0, 0, 0.25)))
    rig.aim(cam, fr(5.0), (0.35, -7.2, VISHNU_FEET + 0.65), hp + Vector((0, 0, 0.25)))
    rig.cut_to(cam, 1)
    return dict(dur=5.0, far=40.0, light=(0.0, -1.0))


# ---------------------------------------------------------------- clip 6

def clip06():
    """Shot 11 (0-3.8): over Vishnu's shoulder, crane down under Madhu, 35 to
    24 mm; the laugh, Kaitabha's finger jabs at the lens on "हे मूर्ख देव".
    Shot 13 (3.8-5.0): low two-shot, 28 mm, fists slam on chests together."""
    sh = rig.make_shesha(top=VISHNU_FEET)
    vi = rig.Char('vishnu')
    ma = rig.Char('madhu')
    ka = rig.Char('kaitabha')
    ch = rig.make_chakra()
    vi.place(1, loc=(0, 0, VISHNU_FEET), yaw=180)       # facing the demons, away from us
    sh.rotation_euler = (0, 0, math.pi)
    vi.pose(1, V_REST)
    chakra_on_finger(vi, ch, 0, 5)
    # staggered in depth so a vertical frame holds both giants: Madhu nearer on
    # the left, Kaitabha further back on the right
    ma.place(1, loc=(-3.5, 15, MADHU_Z), yaw=13)
    ka.place(1, loc=(4.5, 23, KAITABHA_Z), yaw=-11)
    laugh_m = {'chest': (-22, 0, 0), 'head': (-40, 0, 0), 'mouth': (1.4, 4.0),
               'arm_r': (v(R, D, R), v(D)), 'arm_l': (v(L, D, L), v(D, F))}
    ma.pose(fr(0), merge(M_READY, {'chest': (-8, 0, 0), 'head': (-20, 0, 0), 'mouth': (1.4, 3.0)}))
    ma.pose(fr(0.8), laugh_m)
    ma.pose(fr(1.6), merge(laugh_m, {'chest': (-12, 0, 0)}))
    ma.pose(fr(2.4), laugh_m)
    ma.pose(fr(3.8), merge(laugh_m, {'chest': (-26, 0, 0)}))
    ka.pose(fr(0), merge(K_READY, {'chest': (-6, 0, 0), 'head': (-15, 0, 0), 'mouth': (1.4, 3.0)}))
    ka.pose(fr(1.2), {'chest': (-15, 0, 0), 'head': (-25, 0, 0), 'mouth': (1.4, 3.6), 'arm_l': (v(L, D), v(D)), 'arm_r': (v(R, D), v(D))})
    ka.pose(fr(1.6), {'chest': (24, 0, 0), 'head': (10, 0, 0)})          # leans down
    for c, t0 in ((ma, 0.0), (ka, 0.0)):
        talk(c, 1.6, 3.7, rate=0.12, opens=(1.5, 3.5), width=1.4)
    # the finger jabs toward the lens (toward Vishnu) on "हे मूर्ख देव"
    cam = rig.camera('S11', 35)
    start = Vector((0.5, -1.1, VISHNU_FEET + 2.7))
    end = Vector((-0.8, 6.0, 0.9))
    rig.aim(cam, fr(0), start, (0.3, 18, 7.0), lens=35)
    rig.aim(cam, fr(1.4), start + (end - start) * 0.25, (0.2, 18, 7.5), lens=31)
    rig.aim(cam, fr(3.8), end, (0.2, 18, 9.0), lens=24)
    jab_target = rig.world_of(cam, fr(2.0))
    rig.reach(ka, 'r', jab_target + Vector((0, 0, 4)), fr(1.6))
    rig.reach(ka, 'r', jab_target, fr(2.0))
    rig.reach(ka, 'r', jab_target, fr(3.6))
    ring('laugh_ring_m', (-3.5, 15, 0), 3.0, 22.0, 0.4, 2.4)
    ring('laugh_ring_k', (4.5, 23, 0), 3.0, 20.0, 1.0, 3.0)
    # shot 13: standing tall, chins up, fists on chests on one beat
    proud = {'chest': (-6, 0, 0), 'head': (-16, 0, 0), 'mouth': (1.3, 1.0)}
    for c in (ma, ka):
        c.pose(fr(3.85), merge(proud, {'arm_l': (v(L, D, F), v(F, U)), 'arm_r': (v(R, D, F), v(F, U))}))
        c.pose(fr(4.15), merge(proud, {'arm_l': (v(L, D, F), v(F, U, R * 0.3)), 'arm_r': (v(R, D, F), v(F, U, L * 0.3))}))
    for c in (ma, ka):
        sp = rig.world_of(c.j['ribs'] if 'ribs' in c.j else c.j['chest'], fr(4.4))
    for c in (ma, ka):
        chest_pt = rig.world_of(c.j['chest'], fr(4.4)) + Vector((0, -0.10 * c.sp['H'], 0.10 * c.sp['H']))
        rig.reach(c, 'l', chest_pt + Vector((1.0, 0, 0)), fr(4.4))
        rig.reach(c, 'r', chest_pt + Vector((-1.0, 0, 0)), fr(4.4))
        rig.reach(c, 'l', chest_pt + Vector((1.0, 0, 0)), fr(5.0))
        rig.reach(c, 'r', chest_pt + Vector((-1.0, 0, 0)), fr(5.0))
        talk(c, 4.4, 5.0, rate=0.12, opens=(1.5, 3.0), width=1.3)
    cam13 = rig.camera('S13', 28)
    rig.aim(cam13, fr(3.8), (-0.6, 3.6, 1.0), (-1.2, 18, 7.4))
    rig.aim(cam13, fr(5.0), (-0.6, 3.9, 1.0), (-1.2, 18, 7.4))
    rig.shake(cam13, fr(4.4), frames=3, amp=0.05)
    rig.cut_to(cam, 1)
    rig.cut_to(cam13, fr(3.8))
    return dict(dur=5.0, far=45.0, light=(0.0, 1.0))


# ---------------------------------------------------------------- clip 8

def clip08():
    """Shot 15: rage, a beat, pride back, the trick. Low two-shot, 35 mm, push in."""
    vi = rig.Char('vishnu')
    vi.place(1, loc=(0, 0, VISHNU_FEET), yaw=180)
    sh = rig.make_shesha(top=VISHNU_FEET)
    vi.pose(1, V_REST)
    for o in vi.parts:
        o.hide_render = True     # he is behind the camera here
    ma = rig.Char('madhu')
    ka = rig.Char('kaitabha')
    ma.place(1, loc=(-3.5, 15, MADHU_Z), yaw=13)
    ka.place(1, loc=(4.5, 22, KAITABHA_Z), yaw=-11)
    cam_pt = Vector((0.2, 3.0, 1.4))
    rage = {'chest': (26, 0, 0), 'head': (-12, 0, 0), 'mouth': (1.2, 3.5), 'lids': 0.0,
            'arm_r': (v(R, D, F), v(F, D, D))}
    ma.pose(fr(0), rage)
    rig.reach(ma, 'l', cam_pt + Vector((-6.0, 0, 1.0)), fr(0.2))
    talk(ma, 0.2, 1.4, rate=0.11, opens=(1.5, 4.0), width=1.2)
    ka.pose(fr(0), merge(K_READY, {'chest': (12, 0, 0), 'head': (-8, 10, 0), 'mouth': (1.2, 2.0)}))
    shoulder = rig.world_of(ma.j['arm_l'], fr(0.5))
    rig.reach(ka, 'r', shoulder + Vector((0.5, 0, 0.6)), fr(0.0))
    rig.reach(ka, 'r', shoulder + Vector((0.5, 0, 0.6)), fr(1.9))
    talk(ka, 0.2, 1.4, rate=0.13, opens=(1.2, 3.0), width=1.2)
    # the beat: both straighten, chins up
    ma.pose(fr(1.9), merge(rage, {'chest': (24, 0, 0), 'mouth': (1.0, 1.0)}))
    rig.reach(ma, 'l', cam_pt + Vector((-12.0, 0, 1.0)), fr(1.9))
    ma.pose(fr(2.7), {'chest': (-4, 0, 0), 'head': (-18, 0, 0), 'mouth': (1.5, 1.0)})
    ka.pose(fr(2.3), {'arm_r': (v(R, D), v(D))})
    ka.pose(fr(2.7), {'chest': (-4, 0, 0), 'head': (-16, -6, 0), 'mouth': (1.5, 1.0)})
    rig.reach(ma, 'l', cam_pt + Vector((-14.0, 0, 1.0)), fr(3.2))
    # Madhu's arm swings from pointing at Vishnu to pointing down at the water
    rig.reach(ma, 'l', Vector((-2.0, 9.0, 0.0)), fr(3.8))
    rig.reach(ma, 'l', Vector((-2.0, 9.0, 0.0)), fr(5.0))
    talk(ma, 3.0, 4.9, rate=0.12, opens=(1.5, 3.2), width=1.5)
    talk(ka, 3.0, 4.9, rate=0.13, opens=(1.5, 2.8), width=1.5)
    cam = rig.camera('S15', 35)
    rig.aim(cam, fr(0), cam_pt + Vector((-0.6, -0.6, 0)), (-1.8, 18, 7.6))
    rig.aim(cam, fr(5.0), cam_pt + Vector((-0.6, 1.9, 0.2)), (-1.8, 18, 7.6))
    rig.cut_to(cam, 1)
    return dict(dur=5.0, far=40.0, light=(0.0, 1.0))


# ---------------------------------------------------------------- clip 9

V_SEATED = {
    'thigh_l': (v(F, L, L * 0.2), v(R, R, F * 0.3)),
    'thigh_r': (v(F, R, R * 0.2), v(L, L, F * 0.3)),
    'chest': (0, 0, 0), 'head': (4, 0, 0),
}


def clip09():
    """Shot 18, the money shot. Crane from low behind the demons, far back and
    up, 24 mm, ending high and looking down. Vishnu grows from 1 to 12 times
    over 3 s as he rises and sits; from 3 to 4.3 s his lower hands lift both
    demons onto his thighs; in the last 0.7 s the chakra rises and speeds up."""
    s = bpy.context.scene
    grow = rig.empty('growth', (0, 0, 0))
    grow.rotation_mode = 'XYZ'
    sh = rig.make_shesha(top=VISHNU_FEET)
    sh.parent = grow
    vi = rig.Char('vishnu')
    vi.root.parent = grow
    vi.place(1, loc=(0, 0, VISHNU_FEET), yaw=0)
    vi.pose(fr(0), V_REST)
    ma = rig.Char('madhu')
    ka = rig.Char('kaitabha')
    ch = rig.make_chakra()
    # demons in front of him (between him and us), backs to the camera
    ma.place(fr(0), loc=(-8, -14, MADHU_Z), yaw=160, tilt=0)
    ka.place(fr(0), loc=(8, -14, KAITABHA_Z), yaw=-160, tilt=0)
    ma.pose(fr(0), merge(M_READY, {'chest': (-6, 0, 0), 'head': (-25, 0, 0), 'mouth': (1.5, 1.0)}))
    ka.pose(fr(0), merge(K_READY, {'chest': (-6, 0, 0), 'head': (-25, 0, 0), 'mouth': (1.5, 1.0)}))
    # growth: scale 1 -> 12 over 3 s, rising out of the sea; seat ends 4 m above water
    final = 12.0
    grow.scale = (1, 1, 1)
    grow.location = (0, 0, 0)
    grow.keyframe_insert('scale', frame=fr(0))
    grow.keyframe_insert('location', frame=fr(0))
    grow.scale = (final, final, final)
    seat_top_local = VISHNU_FEET
    grow.location = (0, 6, 5.5 - seat_top_local * final)
    grow.keyframe_insert('scale', frame=fr(3.0))
    grow.keyframe_insert('location', frame=fr(3.0))
    grow.keyframe_insert('scale', frame=fr(5.0))
    grow.keyframe_insert('location', frame=fr(5.0))
    # he sits cross-legged as he grows
    vi.pose(fr(1.0), {'thigh_l': (v(D, F * 0.3), v(D)), 'thigh_r': (v(D, F * 0.3), v(D))})
    vi.pose(fr(2.6), merge(V_SEATED, {'arm_dr': (v(D, F, R * 0.5), v(F, D)), 'arm_dl': (v(D, F, L * 0.5), v(F, D))}))
    vi.place(fr(1.0), loc=(0, 0, VISHNU_FEET))
    vi.place(fr(2.6), loc=(0, 0, VISHNU_FEET - 0.62 * 1.0))   # hips drop to the seat
    vi.place(fr(5.0), loc=(0, 0, VISHNU_FEET - 0.62 * 1.0))
    # the demons react: heads tilt up as he grows
    ma.pose(fr(2.0), {'head': (-45, 0, 0), 'chest': (-15, 0, 0), 'mouth': (1.0, 2.5)})
    ka.pose(fr(2.0), {'head': (-45, 0, 0), 'chest': (-15, 0, 0), 'mouth': (1.0, 2.5)})
    ma.pose(fr(3.0), {'head': (-45, 0, 0)})
    ka.pose(fr(3.0), {'head': (-45, 0, 0)})
    # lift: lower hands take them (3.0) and lay them across his thighs (4.3)
    s.frame_set(fr(3.0))
    knee_l = vi.j['shin_l'].matrix_world.translation.copy()   # his left knee (screen right)
    knee_r = vi.j['shin_r'].matrix_world.translation.copy()   # his right knee (screen left)
    hip = vi.j['hips'].matrix_world.translation.copy()
    for c, knee, arm, side in ((ma, knee_r, 'dr', -1), (ka, knee_l, 'dl', 1)):
        start_loc = Vector(c.root.location)
        c.place(fr(3.0), loc=start_loc, yaw=c.root.rotation_euler[2] * 180 / math.pi, tilt=0)
        # lying face up: the head rests on the thigh (near the knee), the body
        # drapes forward off the knee toward the sea
        head_at = knee + (hip - knee) * 0.35 + Vector((0, 0, 1.6))
        c.place(fr(3.6), loc=start_loc + Vector((0, 4, 8)), tilt=-40)
        body_len = c.sp['H'] * 0.86          # feet to head
        # tilt -90 about X lays a body face up with its head toward +Y of its
        # feet: the head rests near the knee and the body runs out toward us
        root_at = head_at + Vector((0, -body_len, 0))
        c.place(fr(4.3), loc=root_at, yaw=0, tilt=-90)
        c.place(fr(5.0), loc=root_at, yaw=0, tilt=-90)
        c.pose(fr(4.3), {'head': (-30, 0, 0), 'chest': (0, 0, 0), 'mouth': (1.0, 1.0), 'lids': 0.0,
                         'arm_l': (v(L, D), v(D)), 'arm_r': (v(R, D), v(D)),
                         'thigh_l': (v(D), v(D)), 'thigh_r': (v(D), v(D))})
        c.pose(fr(5.0), {'head': (-30, 0, 0)})
    for t in (3.0, 3.6, 4.3, 5.0):
        rig.reach(vi, 'dr', rig.world_of(ma.j['chest'], fr(t)), fr(t))
        rig.reach(vi, 'dl', rig.world_of(ka.j['chest'], fr(t)), fr(t))
    # chakra on the finger, scaling with him, then rising and speeding up
    base_scale = tuple(ch.scale)
    for f in range(fr(0), fr(4.3) + 1):
        s.frame_set(f)
        sc = grow.scale[0]
        ch.location = vi.j['tip_ur'].matrix_world.translation + Vector((0, 0, 0.32 * sc))
        ch.scale = (base_scale[0] * sc, base_scale[1] * sc, base_scale[2] * sc)
        ch.keyframe_insert('location', frame=f)
        ch.keyframe_insert('scale', frame=f)
    rig.key_loc(ch, fr(5.0), Vector(ch.location) + Vector((0, 0, 9)))
    rig.spin(ch, fr(0), fr(4.3), 5, axis=2)
    rig.spin(ch, fr(4.3), fr(5.0), 6, axis=2, start=5 * 2 * math.pi)
    cam = rig.camera('S18', 24)
    rig.aim(cam, fr(0), (0, -34, 4.0), (0, 0, 6.0))
    rig.aim(cam, fr(1.5), (0, -48, 12.0), (0, 2, 12.0))
    rig.aim(cam, fr(3.0), (0, -46, 26.0), (0, 4, 13.0))
    rig.aim(cam, fr(5.0), (0, -42, 38.0), (0, 4, 9.0))
    rig.cut_to(cam, 1)
    return dict(dur=5.0, far=160.0, light=(0.0, -1.0))


# ---------------------------------------------------------------- clip 10

def loose_head(c, name):
    """Take the head parts off a character as one object group (no neck
    shown); hide the rest of the body."""
    s = bpy.context.scene
    s.frame_set(1)
    head_j = c.j['head']
    piv = rig.empty(f'{name}_headpivot', head_j.matrix_world.translation + Vector((0, 0, 0.06 * c.sp['H'])))
    piv.rotation_mode = 'XYZ'
    bpy.context.view_layer.update()
    kids = [o for o in c.parts if o.parent == head_j]
    for o in c.parts:
        if o not in kids:
            o.hide_render = True
    for o in kids:
        mw = o.matrix_world.copy()
        o.parent = piv
        o.matrix_world = mw
    return piv


def clip10():
    """Shot 20: the two heads fall slowly, turning, and sink; two ripple rings.
    3 s clip. Medium wide, slightly low, 35 mm, tilting down with the fall."""
    ma = rig.Char('madhu')
    ka = rig.Char('kaitabha')
    ma.place(1, loc=(-6, 12, 0), yaw=0)
    ka.place(1, loc=(6, 12, 0), yaw=0)
    ma.pose(1, {'lids': 1.0, 'mouth': (1.0, 1.0)})
    ka.pose(1, {'lids': 1.0, 'mouth': (1.0, 1.0)})
    hm = loose_head(ma, 'madhu')
    hk = loose_head(ka, 'kaitabha')
    for p, x0, sink_x, spin_dir in ((hm, -2.6, -3.2, 1), (hk, 2.6, 3.2, -1)):
        rig.key_loc(p, fr(0), (x0, 12, 13.5))
        rig.key_loc(p, fr(2.35), (sink_x, 12, 0.6))
        rig.key_loc(p, fr(3.0), (sink_x, 12, -3.0))
        p.rotation_euler = (math.radians(20), 0, 0)
        p.keyframe_insert('rotation_euler', frame=fr(0))
        p.rotation_euler = (math.radians(70), math.radians(25 * spin_dir), math.radians(40 * spin_dir))
        p.keyframe_insert('rotation_euler', frame=fr(3.0))
        fc = p.animation_data.action.fcurves.find('location', index=2)
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'
        ring(f'ripple_{p.name}', (sink_x, 12, 0), 1.0, 5.0, 2.35, 3.0)
    cam = rig.camera('S20', 35)
    rig.aim(cam, fr(0), (0, -5, 2.2), (0, 12, 11.0))
    rig.aim(cam, fr(3.0), (0, -5, 2.2), (0, 12, 3.0))
    rig.cut_to(cam, 1)
    return dict(dur=3.0, far=60.0, light=(0.0, 1.0))


# ---------------------------------------------------------------- clip 11

def clip11():
    """Shot 21: top-down, slow orbit and rise. Frost grows from the ripple
    rings and his lap, two peaks push up where the heads sank (2 s), ranges
    and scattered stones follow (3.5 s). Plain growing shapes, no shading."""
    grow = rig.empty('growth', (0, 6, 5.5 - VISHNU_FEET * 12))
    grow.rotation_mode = 'XYZ'
    grow.scale = (12, 12, 12)
    sh = rig.make_shesha(top=VISHNU_FEET)
    sh.parent = grow
    vi = rig.Char('vishnu')
    vi.root.parent = grow
    vi.place(1, loc=(0, 0, VISHNU_FEET - 0.62), yaw=0)
    vi.pose(1, merge(V_REST, V_SEATED, {'arm_dr': (v(D, F, R * 0.5), v(F, D)), 'arm_dl': (v(D, F, L * 0.5), v(F, D))}))
    sinks = [Vector((-30, -26, 0)), Vector((30, -26, 0))]
    for i, c in enumerate(sinks):
        ring(f'ripple_{i}', c, 6, 16, 0.0, 1.5, value=0.9)
    # frost: flat discs growing at an even speed from the rings and the lap
    for i, (c, r1) in enumerate(((sinks[0], 110), (sinks[1], 110), (Vector((0, 6, 0)), 140))):
        d = rig._mesh_obj(f'frost_{i}', 'cyl', (1, 1, 0.4), (c.x, c.y, 0.35), None, 0.95, segs=48)
        for t, r in ((0.0, 0.1), (3.5, r1 * 2)):
            d.scale = (r, r, 0.4)
            d.keyframe_insert('scale', frame=fr(t))
        rig.set_interp(d, 'LINEAR', 'scale')
    # the two peaks where the heads sank
    for i, c in enumerate(sinks):
        pk = rig._mesh_obj(f'peak_{i}', 'cone', (26, 26, 1), (c.x, c.y, 0), None, 0.7, segs=7)
        for t, h in ((2.0, 0.1), (3.0, 34.0), (5.0, 36.0)):
            pk.scale = (26, 26, h)
            pk.location.z = h / 2
            pk.keyframe_insert('scale', frame=fr(t))
            pk.keyframe_insert('location', index=2, frame=fr(t))
        show_between(pk, 2.0, None)
    rnd = random.Random(11)
    for i in range(14):
        a = rnd.uniform(0, 2 * math.pi)
        rr = rnd.uniform(45, 110)
        c = Vector((math.cos(a) * rr, math.sin(a) * rr * 0.9, 0))
        h1 = rnd.uniform(8, 18)
        w = rnd.uniform(14, 24)
        rg = rig._mesh_obj(f'range_{i}', 'cone', (w, w * 0.7, 1), c, None, 0.6, segs=6, rot=(0, 0, rnd.uniform(0, 90)))
        t0 = 3.5 + rnd.uniform(0, 0.4)
        for t, h in ((t0, 0.1), (t0 + 1.0, h1)):
            rg.scale = (w, w * 0.7, h)
            rg.location.z = h / 2
            rg.keyframe_insert('scale', frame=fr(t))
            rg.keyframe_insert('location', index=2, frame=fr(t))
        show_between(rg, t0, None)
    for i in range(40):
        a = rnd.uniform(0, 2 * math.pi)
        rr = rnd.uniform(25, 120)
        st = rig._mesh_obj(f'stone_{i}', 'box', (2.5, 2.0, 1.5), (math.cos(a) * rr, math.sin(a) * rr, 0.9), None, 0.5,
                           rot=(0, 0, rnd.uniform(0, 90)))
        show_between(st, 3.5 + rnd.uniform(0, 1.2), None)
    cam = rig.camera('S21', 28)
    rig.aim(cam, fr(0), (0, -20, 150), (0, -6, 0), roll=0)
    rig.aim(cam, fr(5.0), (30, -26, 185), (0, -6, 0), roll=-14)
    rig.cut_to(cam, 1)
    return dict(dur=5.0, near=120.0, far=200.0, light=(0.0, 1.0))


# ---------------------------------------------------------------- shot 6

def shot06():
    """Shot 6: a plain locked very wide (1 s). The night and day cycles and the
    gold horizon flashes are compositing, not Blender."""
    sh, vi, ma, ka, ch = flank_cast()
    chakra_on_finger(vi, ch, 0, 1.0)
    heave(ma, 0, 1.0)
    heave(ka, 0, 1.0, phase=1)
    cam = rig.camera('S06', 24)
    rig.aim(cam, fr(0), (0, -110, 14), (0, 0, 9))
    rig.aim(cam, fr(1.0), (0, -110, 14), (0, 0, 9))
    rig.cut_to(cam, 1)
    return dict(dur=1.0, far=200.0, light=(0.0, 1.0))


CLIPS = {
    '01': clip01, '02': clip02, '03': clip03, '04': clip04, '05': clip05, '06': clip06,
    '07': clip07, '08': clip08, '09': clip09, '10': clip10, '11': clip11, 's06': shot06,
}
