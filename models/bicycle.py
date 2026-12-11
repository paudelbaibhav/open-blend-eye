"""A single-speed road bicycle in bpy, built from separate parts. Gray model, no materials.

The bike stands in the XZ plane: front towards +X, up +Z, Y sideways, chain side at -Y.
The numbers below are millimetres (the scene itself is in metres). Real sizes: 700x28c
tyres on 622 mm rims, 56 cm diamond frame (73 deg head, 73.5 deg seat), 45 mm fork rake,
44/16 gearing on a 1/8 inch chain, 175 mm cranks, 42 cm drop bars.

    python models/bicycle.py --save out/bicycle.blend
"""

import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import meshkit as mk  # noqa: E402

# What the bike should measure (the eye checks these). Lengths in mm, angles in degrees.
TARGET = {
    "wheel_diameter": 676.2,      # 700x28c tyre, outside
    "wheelbase": (985, 1000),     # rear axle sits anywhere in the track-end slot
    "chainstay": (395, 420),
    "bb_drop": 70.0,
    "bb_height": 268.1,
    "head_angle": 73.0,
    "seat_angle": 73.5,
    "fork_rake": 45.0,
    "trail": (55, 62),
    "saddle_height": 730.0,       # bottom bracket centre to saddle top, along the seat tube
    "bar_width": 420.0,           # centre to centre at the drops
    "crank_length": 175.0,
    "chainline": 42.0,
    "pedal_clearance_min": 70.0,  # pedal at the bottom of the stroke to the floor
    "len_tol": 0.5, "angle_tol": 0.2, "saddle_tol": 5.0,
}

P = 12.7                 # chain pitch
ROLLER_R = 3.96          # 1/8 inch chain roller radius
SEAT_R = 4.06            # tooth valley radius
INNER_HALF = 1.59        # half the chain's inner width (3.18 mm)
PLATE_T = 0.9
TOOTH_HALF = 1.45        # half the chainring / cog thickness (2.9 mm)
CHAINLINE = -42.0        # chain centre plane (drive side is -Y)
TYRE_R = 325.0 + math.hypot(9.0, 9.5)   # tyre outside radius (338.09)
AXLE_Z = TYRE_R          # tyres stand on the floor at z = 0
BB = Vector((0.0, 0.0, AXLE_Z - 70.0))
FRONT_AXLE_X = 590.0
SLOT_FRONT_X = -math.sqrt(395.0 ** 2 - 70.0 ** 2)  # track-end slot: axle can sit at or behind this


def deg(a):
    return math.radians(a)


def axis_dir(angle):
    """Unit vector in the XZ plane leaning back from vertical: a frame tube's axis."""
    return Vector((-math.cos(deg(angle)), 0, math.sin(deg(angle))))


U_HEAD = axis_dir(73.0)
N_HEAD = Vector((U_HEAD.z, 0, -U_HEAD.x))    # forward, square to the steering axis
U_SEAT = axis_dir(73.5)
Y = Vector((0, 1, 0))
FRONT_AXLE = Vector((FRONT_AXLE_X, 0, AXLE_Z))
CROWN = FRONT_AXLE - 45.0 * N_HEAD + 368.0 * U_HEAD       # crown race seat on the steering axis
H0 = CROWN + 13.0 * U_HEAD                                 # head tube bottom (lower headset 13 mm)
H1 = H0 + 150.0 * U_HEAD                                   # head tube top


def head_pt(n, y, w):
    """Point in the steering-axis frame: n forward, y sideways, w up the axis from the crown race."""
    return CROWN + N_HEAD * n + Y * y + U_HEAD * w


# ---------------------------------------------------------------- sprockets and chain

def pitch_radius(teeth):
    return P / (2 * math.sin(math.pi / teeth))


def sprocket_outline(teeth, phase):
    """Tooth outline around (0, 0): a valley of radius SEAT_R at each pitch point, flanks, tips."""
    rp = pitch_radius(teeth)
    tip = P * (0.6 + 1 / math.tan(math.pi / teeth)) / 2
    half_tip = 0.9 / tip
    pts = []
    for k in range(teeth):
        th = phase + 2 * math.pi * k / teeth
        cx, cy = rp * math.cos(th), rp * math.sin(th)
        inward = th + math.pi
        valley = []
        for i in range(15):
            psi = inward + deg(-70 + 140 * i / 14)
            valley.append((cx + SEAT_R * math.cos(psi), cy + SEAT_R * math.sin(psi)))
        valley.sort(key=lambda q: (math.atan2(q[1], q[0]) - th + math.pi) % (2 * math.pi))
        pts += valley
        mid = th + math.pi / teeth
        pts += [(tip * math.cos(mid - half_tip), tip * math.sin(mid - half_tip)),
                (tip * math.cos(mid + half_tip), tip * math.sin(mid + half_tip))]
    return pts


def _hull(points):
    idx = sorted(range(len(points)), key=lambda i: points[i])

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for i in idx:
        while len(lower) >= 2 and cross(points[lower[-2]], points[lower[-1]], points[i]) <= 0:
            lower.pop()
        lower.append(i)
    for i in reversed(idx):
        while len(upper) >= 2 and cross(points[upper[-2]], points[upper[-1]], points[i]) <= 0:
            upper.pop()
        upper.append(i)
    return lower[:-1] + upper[:-1]   # counter-clockwise


def chain_rollers(xr, phase_cog, phase_ring=0.0):
    """Roller centres (x, z) around chainring and cog: the convex hull of both pitch polygons,
    with whole pitches along the two straight runs. Returns (rollers, error of the runs in mm)."""
    def pitch_pts(cx, cz, teeth, ph):
        rp = pitch_radius(teeth)
        return [(cx + rp * math.cos(ph + 2 * math.pi * k / teeth), cz + rp * math.sin(ph + 2 * math.pi * k / teeth))
                for k in range(teeth)]
    ring = pitch_pts(BB.x, BB.z, 44, phase_ring)
    cog = pitch_pts(xr, AXLE_Z, 16, phase_cog)
    pts = ring + cog
    h = _hull(pts)
    rollers, err = [], 0.0
    for a, b in zip(h, h[1:] + h[:1]):
        pa, pb = pts[a], pts[b]
        rollers.append(pa)
        if (a < 44) != (b < 44):
            L = math.dist(pa, pb)
            m = max(1, round(L / P))
            err += (L - m * P) ** 2
            for s in range(1, m):
                t = s / m
                rollers.append((pa[0] + (pb[0] - pa[0]) * t, pa[1] + (pb[1] - pa[1]) * t))
    return rollers, math.sqrt(err)


def solve_chain():
    """Rear axle position in the slot and cog turn so the chain closes with whole links."""
    best = None
    for i in range(121):
        xr = -415.0 + 25.0 * i / 120
        if xr > SLOT_FRONT_X:
            continue
        for j in range(24):
            ph = (2 * math.pi / 16) * j / 24
            rol, e = chain_rollers(xr, ph)
            if len(rol) % 2:
                continue
            if best is None or e < best[0]:
                best = (e, xr, ph)
    _, xr, ph = best
    dx, dp = 25.0 / 120, (2 * math.pi / 16) / 24
    for _ in range(8):
        cand = best
        for i in range(-10, 11):
            for j in range(-10, 11):
                x2, p2 = xr + dx * i / 10, ph + dp * j / 10
                if x2 > SLOT_FRONT_X:
                    continue
                rol, e = chain_rollers(x2, p2)
                if len(rol) % 2 == 0 and e < cand[0]:
                    cand = (e, x2, p2)
        best = cand
        _, xr, ph = best
        dx, dp = dx / 4, dp / 4
    return xr, ph, best[0]


def plate_outline(L, r=5.0, a0=50):
    return mk.arc(0, 0, r, a0, 360 - a0, 12) + mk.arc(L, 0, r, 180 + a0, 540 - a0, 12)


def chain_parts(rollers):
    parts = []
    n = len(rollers)
    c = CHAINLINE
    for i, (x, z) in enumerate(rollers):
        parts.append(mk.sweep([(x, c - INNER_HALF, z), (x, c + INNER_HALF, z)], ROLLER_R, 14))
        parts.append(mk.sweep([(x, c - INNER_HALF - 2 * PLATE_T - 0.6, z), (x, c + INNER_HALF + 2 * PLATE_T + 0.6, z)],
                              1.83, 8))
        x2, z2 = rollers[(i + 1) % n]
        d = Vector((x2 - x, 0, z2 - z))
        L = d.length
        d.normalize()
        perp = Vector((-d.z, 0, d.x))
        inner = i % 2 == 0
        w_in = INNER_HALF if inner else INNER_HALF + PLATE_T
        for side in (1, -1):
            w0, w1 = sorted((c + side * w_in, c + side * (w_in + PLATE_T)))
            parts.append(mk.prism(plate_outline(L), w0, w1, origin=(x, 0, z), ea=d, eb=perp, ew=Y))
    return parts


# ---------------------------------------------------------------- wheels

def hub_profile(front):
    if front:
        half = [(10, 50), (10, 44), (7.5, 44), (7.5, 38), (14, 38), (14, 36.25), (28, 36.25), (28, 33.75), (12, 33.75)]
        left = [(2.5, 50)] + half
        right = [(r, -h) for r, h in reversed(half)] + [(2.5, -50)]
        return list(reversed(left)) + list(reversed(right))
    # rear: left side plain, right side has the cog thread and lockring
    return [(2.5, -60), (10, -60), (10, -54), (7.5, -54), (7.5, -47.5), (22, -47.5), (22, -43.5), (17, -43.5),
            (17, -36), (14, -36), (14, -31.25), (30, -31.25), (30, -28.75), (13, -28.75),
            (13, 28.75), (30, 28.75), (30, 31.25), (14, 31.25), (14, 48), (7.5, 48), (7.5, 54), (10, 54),
            (10, 60), (2.5, 60)]


RIM_PROFILE = [(296, -7.0), (299, -9.5), (316, -9.5), (316, 9.5), (299, 9.5), (296, 7.0)]


def tyre_profile():
    pts = [(316.0, 9.5)]
    a0 = math.atan2(9.5, -9.0)              # from the top bead, round the outside, to the bottom bead
    a1 = math.atan2(-9.5, -9.0)
    R = math.hypot(9.0, 9.5)
    for i in range(1, 32):
        a = a0 + (a1 - a0) * i / 32
        pts.append((325 + R * math.cos(a), R * math.sin(a)))
    pts.append((316.0, -9.5))
    return pts


def spoke(W, s, yf, theta, phi, r_h, head_out, t=2.5):
    """One spoke: J-bend head through the flange hole, straight to a nipple on the rim bed."""
    hx, hz = W.x + r_h * math.cos(theta), W.z + r_h * math.sin(theta)
    y_out, y_in = yf + s * t / 2, yf - s * t / 2
    if head_out:
        y_head, y_face, y_exit, dy = y_out + s * 1.6, y_out, y_in, -s
    else:
        y_head, y_face, y_exit, dy = y_in - s * 1.6, y_in, y_out, s
    E = Vector((hx, y_exit + dy * 3.0, hz))
    R = Vector((W.x + 296.0 * math.cos(phi), s * 2.0, W.z + 296.0 * math.sin(phi)))
    a = Vector((0, dy, 0))
    P0 = E - a * 2.0
    P2 = E + (R - E).normalized() * 2.0
    bez = [(1 - u) ** 2 * P0 + 2 * (1 - u) * u * E + u * u * P2 for u in (0.25, 0.5, 0.75)]
    along = (R - P2).normalized()
    nip = R - along * 12.0
    pts = [Vector((hx, y_head, hz)), Vector((hx, y_face, hz)), Vector((hx, y_face + dy * 0.01, hz)), P0, *bez, P2,
           nip, nip + along * 0.01, R]
    radii = [1.8, 1.8, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 2.0, 2.0]
    return mk.sweep(pts, radii, 10)


def wheel(tag, W, front):
    rev = dict(origin=W)
    mk.centre_origin(mk.obj(f"Tyre_{tag}", mk.revolve(tyre_profile(), 144, **rev)))
    mk.centre_origin(mk.obj(f"Rim_{tag}", mk.revolve(RIM_PROFILE, 144, **rev)))
    hub = mk.obj(f"Hub_{tag}", mk.revolve(hub_profile(front), 64, **rev))
    yf, r_h = (35.0, 22.0) if front else (30.0, 24.0)
    holes = []
    sets = {}
    for s, side in ((1, "L"), (-1, "R")):
        off = 0.0 if s == 1 else math.pi / 16
        for k in range(16):
            th = off + 2 * math.pi * k / 16
            holes.append(mk.sweep([(W.x + r_h * math.cos(th), s * yf - 3, W.z + r_h * math.sin(th)),
                                   (W.x + r_h * math.cos(th), s * yf + 3, W.z + r_h * math.sin(th))], 1.15, 12))
            if front:      # radial, all heads out
                sets.setdefault(f"Spokes_{tag}_{side}", []).append(spoke(W, s, s * yf, th, th, r_h, True))
            else:          # 3-cross: leading spokes heads out, trailing heads in
                lead = k % 2 == 0
                phi = th + (deg(67.5) if lead else -deg(67.5))
                name = f"Spokes_{tag}_{side}_{'out' if lead else 'in'}"
                sets.setdefault(name, []).append(spoke(W, s, s * yf, th, phi, r_h, lead))
    mk.boolean(hub, holes, "DIFFERENCE")
    mk.centre_origin(hub)
    for name, parts in sets.items():
        mk.centre_origin(mk.obj(name, *parts))


# ---------------------------------------------------------------- frame and fork

def dropout_outline(z0):
    xs = SLOT_FRONT_X
    return ([(xs + 28, z0 + 12), (xs + 20, z0 + 22), (xs - 10, z0 + 20), (xs - 38, z0 + 12), (xs - 38, z0 + 5),
             (xs, z0 + 5)] + mk.arc(xs, z0, 5, 90, -90, 13)[1:-1]
            + [(xs, z0 - 5), (xs - 38, z0 - 5), (xs - 38, z0 - 12), (xs - 10, z0 - 18), (xs + 20, z0 - 16),
               (xs + 28, z0 - 8)])


def build_frame():
    seat_top = BB + 560 * U_SEAT
    tubes = [
        mk.sweep([H1 - 22 * U_HEAD, BB + 525 * U_SEAT], 14.3, 40),          # top tube
        mk.sweep([H0 + 40 * U_HEAD, BB], 15.9, 40),                         # down tube
        mk.sweep([BB, seat_top], 14.3, 48),                                 # seat tube
        mk.sweep([BB - Y * 34, BB + Y * 34], 20.0, 48),                     # bottom bracket shell
    ]
    for s in (1, -1):
        x1 = SLOT_FRONT_X + 18             # chainstays: out from the shell, wide past the tyre, in to the track end
        cs = [(-10, 14), (-60, 25), (-130, 33), (-250, 46), (x1, 63)]
        pts = mk.smooth_path([Vector((x, s * y, BB.z + (AXLE_Z + 2 - BB.z) * (x + 10) / (x1 + 10))) for x, y in cs], 6)
        tubes.append(mk.sweep(pts, [10.0 - 4.0 * i / (len(pts) - 1) for i in range(len(pts))], 24))
        tubes.append(mk.sweep([BB + 515 * U_SEAT + Y * s * 10, Vector((SLOT_FRONT_X + 8, s * 63, AXLE_Z + 12))],
                              [8.0, 6.0], 24))                              # seatstays
        y0, y1 = sorted((s * 60, s * 66))
        tubes.append(mk.prism(dropout_outline(AXLE_Z), y0, y1))            # track ends
    frame = mk.obj("Frame", mk.sweep([H0, H1], 17.5, 48))                   # head tube
    mk.boolean(frame, tubes, "UNION")
    bores = [mk.sweep([seat_top + 5 * U_SEAT, BB + 300 * U_SEAT], 13.65, 48),
             mk.sweep([H0 - 5 * U_HEAD, H1 + 5 * U_HEAD], 15.0, 48),
             mk.sweep([BB - Y * 40, BB + Y * 40], 17.45, 48)]
    mk.boolean(frame, bores, "DIFFERENCE")
    mk.centre_origin(frame)


def fork_tip_outline():
    a, w = 45.0, -368.0       # axle in the steering frame (n, w)
    return ([(a + 12, w + 2), (a + 10, w + 18), (a, w + 24), (a - 12, w + 16), (a - 12, w - 8), (a - 4.75, w - 12),
             (a - 4.75, w)] + mk.arc(a, w, 4.75, 180, 0, 11)[1:-1] + [(a + 4.75, w), (a + 4.75, w - 12), (a + 12, w - 8)])


def build_fork():
    parts = [mk.sweep([head_pt(0, 0, -20), head_pt(0, 0, 228)], 14.3, 48)]          # steerer
    crown = mk.box((-20, -55, -25), (24, 55, 0))
    parts.append(([head_pt(v.x, v.y, v.z) for v in crown[0]], crown[1]))
    for s in (1, -1):
        path = [(2, 41, -10), (3, 42, -60), (6, 44, -180), (14, 47, -280), (28, 52, -330), (40, 54, -350)]
        pts = mk.smooth_path([head_pt(n, s * y, w) for n, y, w in path], 6)
        radii = [13 - 9 * i / (len(pts) - 1) for i in range(len(pts))]
        parts.append(mk.sweep(pts, radii, 24))
        y0, y1 = sorted((s * 50, s * 56))
        parts.append(mk.prism(fork_tip_outline(), y0, y1, origin=CROWN, ea=N_HEAD, eb=U_HEAD, ew=Y))
    fork = mk.obj("Fork", parts[0])
    mk.boolean(fork, parts[1:], "UNION")
    mk.centre_origin(fork)


def build_headset_stem_bar():
    rev = dict(origin=CROWN, axis=U_HEAD, e1=N_HEAD, e2=Y)
    mk.centre_origin(mk.obj("Headset_Lower", mk.revolve([(14.3, 0), (21, 0), (21, 13), (14.3, 13)], 64, **rev)))
    mk.centre_origin(mk.obj("Headset_Upper", mk.revolve(
        [(14.3, 163), (21, 163), (21, 171), (17, 171), (17, 191), (14.3, 191)], 64, **rev)))
    c = head_pt(0, 0, 211)
    d = (math.cos(deg(6)) * N_HEAD - math.sin(deg(6)) * U_HEAD).normalized()
    bar_c = c + 100 * d
    stem = mk.obj("Stem", mk.sweep([head_pt(0, 0, 191), head_pt(0, 0, 231)], 20.0, 48))
    mk.boolean(stem, [mk.sweep([c, bar_c], 14.0, 32), mk.sweep([bar_c - Y * 20, bar_c + Y * 20], 21.0, 48)], "UNION")
    mk.boolean(stem, [mk.sweep([head_pt(0, 0, 185), head_pt(0, 0, 240)], 14.3, 48),
                      mk.sweep([bar_c - Y * 26, bar_c + Y * 26], 15.9, 48)], "DIFFERENCE")
    mk.centre_origin(stem)
    # Drop bar: 31.8 mm in the clamp, 23.8 mm elsewhere, 420 mm wide at the drops.
    half = [(0, 0, 0), (0, -40, 0), (0, -80, 0), (0, -120, 0), (5, -160, 0), (25, -190, 0), (60, -205, -5),
            (85, -210, -25), (95, -210, -60), (85, -210, -100), (55, -210, -125), (15, -210, -135),
            (-30, -210, -135), (-70, -210, -130)]
    path = [(x, -y, z) for x, y, z in reversed(half[1:])] + half
    pts = mk.smooth_path([bar_c + Vector(p) for p in path], 5)
    for p in pts:                           # the spline overshoots the drops; keep 420 mm
        p.y = bar_c.y + max(-210.0, min(210.0, p.y - bar_c.y))
    radii = []
    for p in pts:
        a = abs((p - bar_c).y)
        radii.append(15.9 if a <= 55 else 11.9 if a >= 95 else 15.9 - 4.0 * (a - 55) / 40)
    mk.centre_origin(mk.obj("Handlebar", mk.sweep(pts, radii, 24)))
    return bar_c


def build_seatpost_saddle():
    q = BB + 730 * U_SEAT                    # saddle top on the seat tube axis
    z_c = q.z - 45                           # top of the seatpost clamp, where the rails sit
    t = (z_c - 10 - BB.z) / U_SEAT.z
    top = BB + t * U_SEAT
    post = mk.obj("Seatpost", mk.sweep([BB + (410 + (t - 410) * i / 8) * U_SEAT for i in range(9)], 13.6, 48))
    mk.boolean(post, [mk.box((top.x - 28, -20, z_c - 18), (top.x + 28, 20, z_c))], "UNION")
    mk.centre_origin(post)
    xc = top.x

    def top_z(xl):
        f = min(max((xl + 130) / 280, 0), 1)
        return q.z + 3 - 9 * f ** 1.5

    def interp(xl, xs, vs):
        for i in range(len(xs) - 1):
            if xs[i] <= xl <= xs[i + 1]:
                f = (xl - xs[i]) / (xs[i + 1] - xs[i])
                return vs[i] + (vs[i + 1] - vs[i]) * f
        return vs[0] if xl < xs[0] else vs[-1]

    def spow(v, e):
        return math.copysign(abs(v) ** e, v)
    sections = []
    for i in range(29):
        xl = -130 + 280 * i / 28
        w = interp(xl, [-130, -60, 0, 60, 120, 150], [140, 138, 110, 55, 36, 28])
        h = interp(xl, [-130, 150], [28, 14])
        if i in (0, 28):
            w, h = w * 0.6, h * 0.6
        zt = top_z(xl)
        zm = zt - h / 2
        loop = []
        for k in range(32):
            a = 2 * math.pi * k / 32
            up = math.sin(a) >= 0
            loop.append((xc + xl, (w / 2) * spow(math.cos(a), 0.5), zm + (h / 2) * spow(math.sin(a), 0.7 if up else 1.6)))
        sections.append(loop)
    saddle = mk.obj("Saddle", mk.loft(sections))
    zr = z_c + 3.5
    rails = []
    for s in (1, -1):
        path = [(-95, 38, top_z(-95) - 10), (-75, 30, zr + 12), (-55, 23, zr + 2), (-45, 21, zr), (45, 21, zr),
                (70, 16, zr + 5), (95, 10, zr + 16), (112, 7, top_z(112) - 7)]
        rails.append(mk.sweep(mk.smooth_path([(xc + x, s * y, z) for x, y, z in path], 5), 3.5, 16))
    mk.boolean(saddle, rails, "UNION")
    mk.centre_origin(saddle)


# ---------------------------------------------------------------- drivetrain

def crank_outline(L=175.0, r1=22.0, r2=13.5):
    b = math.degrees(math.asin((r1 - r2) / L))
    return mk.arc(0, 0, r1, 90 + b, 270 - b, 20) + mk.arc(L, 0, r2, -90 - b, 90 + b, 16)


def build_drivetrain(xr, phase_cog):
    clr = CHAINLINE
    # Bottom bracket: cartridge in the shell, external cups, hollow spindle.
    mk.centre_origin(mk.obj("BB", mk.revolve(
        [(6, -59), (12, -59), (12, -40), (21, -40), (21, -34), (17.4, -34), (17.4, 34), (21, 34), (21, 40),
         (12, 40), (12, 59), (6, 59)], 64, origin=BB)))
    ang = deg(-30)                            # right crank points forward and down
    pedal_pts = {}
    for side, s, a in (("R", -1, ang), ("L", 1, ang + math.pi)):
        d = Vector((math.cos(a), 0, math.sin(a)))
        perp = Vector((-d.z, 0, d.x))
        w0, w1 = sorted((s * 47, s * 59))
        crank = mk.obj(f"Crank_{side}", mk.prism(crank_outline(), w0, w1, origin=BB, ea=d, eb=perp, ew=Y))
        if side == "R":                       # five-arm spider, 130 mm bolt circle
            spider = [mk.ring_prism(mk.arc(0, 0, 30, 0, 360, 49)[:-1], 11, -47, -43.5, origin=BB)]
            for k in range(5):
                sa = a + deg(36 + 72 * k)
                sd = Vector((math.cos(sa), 0, math.sin(sa)))
                sp = Vector((-sd.z, 0, sd.x))
                out = [(20, -9), (65, -8)] + mk.arc(65, 0, 8, -90, 90, 11)[1:-1] + [(65, 8), (20, 9)]
                spider.append(mk.prism(out, -47, -43.5, origin=BB, ea=sd, eb=sp, ew=Y))
            mk.boolean(crank, spider, "UNION")
        pend = BB + 175 * d
        pedal_pts[side] = pend
        mk.boolean(crank, [mk.sweep([BB + Y * s * 38, BB + Y * s * 62], 12.0, 48),
                           mk.sweep([pend + Y * s * 62, pend + Y * s * 44], 7.1, 32)], "DIFFERENCE")
        mk.centre_origin(crank)
    ring = mk.obj("Chainring", mk.ring_prism(sprocket_outline(44, 0.0), 58, clr - TOOTH_HALF, clr + TOOTH_HALF,
                                             origin=BB))
    mk.centre_origin(ring)
    cog = mk.obj("Cog", mk.ring_prism(sprocket_outline(16, phase_cog), 17, clr - TOOTH_HALF, clr + TOOTH_HALF,
                                      origin=(xr, 0, AXLE_Z)))
    mk.centre_origin(cog)
    rollers, _ = chain_rollers(xr, phase_cog)
    chain = mk.obj("Chain", *chain_parts(rollers))
    chain["links"] = len(rollers)
    mk.centre_origin(chain)
    for side, s in (("R", -1), ("L", 1)):
        p = pedal_pts[side]
        parts = [mk.sweep([p + Y * s * 47, p + Y * s * 64], 7.0, 24),          # spindle, threads into the crank
                 mk.sweep([p + Y * s * 64, p + Y * s * 150], 10.5, 24)]         # body barrel
        for y0, y1 in ((64, 68), (146, 150)):
            parts.append(mk.box((p.x - 50, min(s * y0, s * y1), p.z - 9), (p.x + 50, max(s * y0, s * y1), p.z + 9)))
        for x0, x1 in ((43, 50), (-50, -43)):
            parts.append(mk.box((p.x + x0, min(s * 66, s * 148), p.z - 9), (p.x + x1, max(s * 66, s * 148), p.z + 9)))
            for yy in (80, 107, 134):
                for zz in (9, -9):
                    c = Vector((p.x + (x0 + x1) / 2, s * yy, p.z + zz))
                    parts.append(mk.sweep([c - Vector((0, 0, 1 if zz > 0 else -1)), c + Vector((0, 0, 3 if zz > 0 else -3))],
                                          1.5, 8))
        pedal = mk.obj(f"Pedal_{side}", parts[0])
        mk.boolean(pedal, parts[1:], "UNION")
        mk.centre_origin(pedal)
    return len(rollers)


def build(scene=None):
    """Build the bicycle in a fresh scene. Returns the scene."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    xr, ph, err = solve_chain()
    build_frame()
    build_fork()
    build_headset_stem_bar()
    build_seatpost_saddle()
    wheel("F", FRONT_AXLE, True)
    wheel("R", Vector((xr, 0, AXLE_Z)), False)
    links = build_drivetrain(xr, ph)
    scene["rear_axle_x_mm"] = xr
    scene["chain_links"] = links
    scene["chain_error_mm"] = err
    scene.frame_set(1)
    return scene


if __name__ == "__main__":
    import time
    t0 = time.perf_counter()
    sc = build()
    print(f"built {len(sc.objects)} parts in {time.perf_counter() - t0:.1f} s; rear axle x {sc['rear_axle_x_mm']:.2f} mm, "
          f"chain {sc['chain_links']} links, chain closing error {sc['chain_error_mm']:.4f} mm")
    if "--save" in sys.argv:
        path = os.path.abspath(sys.argv[sys.argv.index("--save") + 1])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=path)
        print("saved", path)
