"""Anatomy kits: limbs, a wing-arm, a neck and a tail sculpted into one Clay (build log step 37).

Each kit takes only joint positions (from a sheet trace, a rig or by hand) and lays down the bone
tubes AND the muscle masses real animals have on those bones, placed relative to the bones, so the
same kit fits a lion, a horse, a dragon or a big cat once its joints are given. Muscles go in with a
small blend radius, so the crease between two muscles stays (that crease is what reads as "muscled"
in a picture); bones go in with a bigger one, so the limb is one piece with the body.

Directions: the animal faces `fwd` (a world vector), its up is +Z, `side` is +1 for the animal's
left (+X here) and -1 for its right.

    foreleg(clay, "FL", shoulder, elbow, wrist, ankle, toe, side=+1, s=1.0)   # lion-style front leg
    hindleg(clay, "HL", hip, knee, hock, ankle, toe, side=+1, s=1.0)          # digitigrade hind leg
    wing_arm(clay, "WL", root, elbow, wrist, side=+1, s=1.0)                  # the arm a wing grows from
    neck(clay, pts, radii, ...)                                               # S-neck with side muscles
Each returns the points other parts hang from (claw tips and their directions, the wrist).
"""

import numpy as np

from .clay import frame

FWD = np.array((0.0, -1.0, 0.0))   # our creatures face -Y
UP = np.array((0.0, 0.0, 1.0))


def _u(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def bone_frame(a, b, side):
    """(out, along, front) unit vectors for a bone from a to b: along the bone, out to the animal's
    side, front toward where the animal faces, each square to the bone."""
    along = _u(np.asarray(b, float) - np.asarray(a, float))
    out = np.array((float(side), 0, 0))
    out = _u(out - along * (out @ along))
    front = np.cross(along, out) * side
    if front @ FWD < 0:
        front = -front
    return out, along, front


def muscle(clay, name, a, b, t, radii, off=(0, 0, 0), side=1, k=0.03, stretch=None):
    """A muscle mass on the bone a-b: centre at t along it, offset (out, front) in bone units (m),
    radii (out, along, front) in metres, long axis along the bone (or `stretch` direction)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    o, al, fr = bone_frame(a, b, side)
    c = a + (b - a) * t + o * off[0] + fr * off[1]
    axis = _u(stretch) if stretch is not None else al
    F = frame(axis, fr)            # columns (side, axis, up=front-ish)
    # radii given (out, along, front) -> frame order (side, forward, up)
    clay.ellipsoid(name, c, (radii[0], radii[1], radii[2]), F, k)
    return c


def toes(clay, name, ankle, toe, side, s, n=3, spread=0.5, r=0.045, dew=True, k=0.03, length=1.0, knuckles=False):
    """Toes fanning forward from the ankle toward `toe`; returns claw (base, direction) pairs."""
    ankle, toe = np.asarray(ankle, float), np.asarray(toe, float)
    fw = _u(toe - ankle)
    out = np.array((float(side), 0, 0))
    claws = []
    L = np.linalg.norm(toe - ankle)
    for i in range(n):
        f = (i - (n - 1) / 2) * spread            # -1 .. 1 across the foot
        d = _u(fw + out * f * 0.55 * side * np.sign(f + 1e-9) * abs(f))
        d = _u(fw + np.array((f * 0.55, 0, 0)))
        tl = L * (1.0 - 0.25 * abs(f)) * length
        base = ankle + np.array((f * 0.06 * s, 0, 0))
        knuckle = base + d * tl * 0.55 + UP * 0.02 * s
        tip = base + d * tl
        tip[2] = max(tip[2], r * 0.7 * s)
        if knuckles:
            # a raised knuckle at each joint, the toe pinched between them (a bird or lizard foot)
            k1 = base + d * tl * 0.35 + UP * 0.035 * s
            k2 = base + d * tl * 0.72 + UP * 0.025 * s
            clay.tube(name, [base, k1, k2, tip], [r * 1.25 * s, r * 0.85 * s, r * 0.8 * s, r * 0.7 * s], k=k)
            clay.ball(name, k1 + UP * 0.006 * s, r * 1.0 * s, k=k)
            clay.ball(name, k2 + UP * 0.004 * s, r * 0.85 * s, k=k)
        else:
            clay.tube(name, [base, knuckle, tip], [r * 1.2 * s, r * s, r * 0.75 * s], k=k)
        claws.append((tip, _u(d - UP * 0.6), r * 0.75 * s))
    if dew:  # the inner toe, high on the back of the foot
        base = ankle + np.array((-side * 0.05 * s, 0.03 * s, 0.05 * s))
        tip = base + _u(np.array((-side * 0.5, -0.6, -0.5))) * 0.12 * s
        clay.tube(name, [base, tip], [r * 0.9 * s, r * 0.6 * s], k=k)
        claws.append((tip, _u(np.array((-side * 0.3, -0.5, -0.8))), r * 0.55 * s))
    return claws


def skin_point(clay, start, direction, max_len=1.0):
    """March from a point inside the clay along a direction until the skin; returns the skin point
    (or the end of the march). Lets a detail sit ON the current surface, whatever is under it."""
    d = _u(direction)
    p = np.asarray(start, float)
    step = clay.h * 0.5
    for i in range(1, int(max_len / step)):
        q = p + d * step * i
        idx = np.round((q - clay.lo) / clay.h).astype(int)
        if np.any(idx < 0) or np.any(idx >= clay.n):
            return q
        if clay.d[tuple(idx)] > 0:
            return q
    return p + d * max_len


def on_skin(clay, name, a, b, t, direction, radii, show=0.5, side=1, k=0.02):
    """A muscle mass laid ON the skin: march from the bone (a-b at t) along `direction` to the skin
    and sink the mass so `show` of its depth stands proud. Masses placed by fixed offsets vanish
    inside thick limbs; these always show."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    c0 = a + (b - a) * t
    d = _u(direction)
    sp = skin_point(clay, c0, d)
    depth = radii[0]
    c = sp - d * depth * (1 - show) * 2
    _, al, fr = bone_frame(a, b, side)
    # melt it in by half its own thickness: with a small blend the masses stood on the skin like stuck
    # on pebbles, and where two or three met over a thinner bone the gap between them read as a hole
    k = max(k, MELT * min(radii))
    clay.ellipsoid(name, c, radii, frame(al, d), k)
    return c


MELT = 0.5    # on_skin blend radius as a fraction of the mass's smallest radius (0 = the given k only)


SPURS = []   # spurs a kit asked for as separate blade meshes: (base, direction, length, radius)


def _spur(clay, name, at, direction, length, r, mesh=True):
    """A horn-like spur growing out of a joint or forearm (a dragon's elbow or hock). As a mesh blade
    (default) it is queued in SPURS for the caller to build with parts.spike: thin tips survive that
    a voxel cone loses. With mesh=False it is a clay cone in the skin."""
    d = _u(direction)
    if mesh:
        SPURS.append((np.asarray(at, float), d, length, r))
    else:
        clay.cone(name, at - d * r * 0.6, at + d * length, r, r * 0.12, k=0.012)


def _tendons(clay, name, a, b, behind, out, s, r=0.016, n=2, gap=0.03):
    """Cords that stand proud of the skin on the back of a lower limb: thin tubes with a small blend,
    so they read as lines, not as mass."""
    for i in range(n):
        o = out * (i - (n - 1) / 2) * gap * s
        clay.tube(name, [a + behind + o, b + behind * 0.6 + o], [r * s, r * 0.8 * s], k=0.008)


def foreleg(clay, name, shoulder, elbow, wrist, ankle, toe, side=1, s=1.0, mass=1.0, bone=1.0,
            heavy=0.0, knots=0.0, tendons=0.0, spur=0.0, toe_len=1.0, knuckles=False, taper=None):
    """A lion-style front leg: scapula and shoulder cap, triceps behind the upper arm, biceps in
    front, a forearm that is thick at the elbow and slim at the wrist, a short pastern and toes."""
    S, E, W, A, T = (np.asarray(p, float) for p in (shoulder, elbow, wrist, ankle, toe))
    m = mass * s ** 0.6          # muscle grows slower than the limb, or it swells into slabs
    b = bone * s
    lb = (0.55 + 0.45 * bone) * s       # lower leg bones thicken less than the upper ones
    taper = heavy if taper is None else taper
    tw = 1 - 0.42 * min(taper, 1.2)    # the forearm narrows into a slim wrist (default: with heavy)
    ub = 1 - 0.25 * min(heavy, 1.2)    # heavy: thinner upper bone, so the muscles make the shape
    clay.tube(name, [S, E], [0.12 * b * ub, 0.085 * b * ub], k=0.08)
    clay.tube(name, [E, W, A], [0.095 * lb, 0.078 * lb * tw, 0.08 * lb * tw], k=0.05)
    # scapula: a broad flat mass up and back over the shoulder joint, melting into the body
    sc = S + UP * 0.22 * s - FWD * 0.05 * s
    clay.ellipsoid(name + "_scap", sc, (0.08 * m, 0.17 * m, 0.24 * m), frame(_u(S - sc + FWD * 0.1), UP), 0.10)
    muscle(clay, name + "_delt", S, E, 0.05, (0.11 * m, 0.16 * m, 0.13 * m), (0.03 * s, 0.03 * s), side, 0.045)
    muscle(clay, name + "_tri", S, E, 0.55, (0.10 * m, 0.19 * m, 0.10 * m), (0.02 * s, -0.08 * s), side, 0.04)
    muscle(clay, name + "_bic", S, E, 0.55, (0.08 * m, 0.15 * m, 0.07 * m), (0.01 * s, 0.07 * s), side, 0.04)
    o, al, fr = bone_frame(E, W, side)
    ou, alu, fru = bone_frame(S, E, side)
    if heavy <= 0:
        muscle(clay, name + "_fore", E, W, 0.35, (0.085 * m, 0.24 * m, 0.08 * m), (0.015 * s, 0.025 * s), side, 0.03)
        muscle(clay, name + "_flex", E, W, 0.3, (0.07 * m, 0.14 * m, 0.06 * m), (0.0, -0.05 * s), side, 0.03)
    else:
        # a big cat's forearm: the extensors swell high on the outside and front, a long wedge from
        # the elbow, the flexors high behind; all fade out by two thirds down, so the forearm narrows
        # hard into a slim wrist (that taper is what reads as power)
        h = heavy
        muscle(clay, name + "_ext", E, W, 0.25, (0.075 * m * h, 0.24 * m, 0.065 * m * h), (0.06 * s, 0.03 * s), side, 0.05)
        muscle(clay, name + "_fore", E, W, 0.25, (0.07 * m * h, 0.24 * m, 0.075 * m * h), (0.01 * s, 0.05 * s), side, 0.05)
        muscle(clay, name + "_flex", E, W, 0.22, (0.06 * m * h, 0.2 * m, 0.055 * m * h), (0.0, -0.065 * s), side, 0.05)
        # the elbow point (olecranon) behind the joint, out to the side: the elbow sticks out
        on_skin(clay, name + "_elbow", S, E, 0.97, -fru * 0.8 + ou * 0.6, (0.06 * s, 0.07 * s, 0.06 * s), 0.55, side, 0.03)
    if knots > 0:
        q = knots
        # knots ON the skin: the brachialis between biceps and triceps on the outside, the deltoid's
        # lower head, the triceps' long head bunching above the elbow, the forearm's top extensor
        on_skin(clay, name + "_knot", S, E, 0.6, ou, (0.05 * s * q, 0.11 * s, 0.05 * s * q), 0.5, side)
        on_skin(clay, name + "_knot2", S, E, 0.3, ou * 0.8 + fru * 0.6, (0.055 * s * q, 0.1 * s, 0.055 * s * q), 0.5, side)
        on_skin(clay, name + "_knot3", S, E, 0.75, ou * 0.6 - fru * 0.8, (0.05 * s * q, 0.09 * s, 0.05 * s * q), 0.5, side)
        on_skin(clay, name + "_knot4", E, W, 0.2, o * 0.8 + fr * 0.6, (0.045 * s * q, 0.1 * s, 0.045 * s * q), 0.5, side)
    if tendons > 0:
        # cords down the back of the forearm to the wrist, laid on the skin
        for j in (-1, 1):
            d = -fr + o * 0.35 * j
            a = skin_point(clay, E + (W - E) * 0.5, d) - _u(d) * 0.006 * s
            bb = skin_point(clay, W + (A - W) * 0.2, d) - _u(d) * 0.006 * s
            clay.tube(name + "_tend", [a, bb], [0.014 * s * tendons, 0.011 * s * tendons], k=0.008)
    if spur > 0:
        # two blade spurs on the outside of the forearm, raking back and down (the sheet's front legs)
        for t, ln in ((0.3, 0.17), (0.6, 0.12)):
            d = o * 0.85 - fr * 0.5
            base = skin_point(clay, E + (W - E) * t, d) - _u(d) * 0.02 * s
            _spur(clay, name + "_spur", base, o * 0.6 - fr * 0.6 - UP * 0.45, ln * s * spur, 0.028 * s)
    clay.ball(name + "_wrist", W + FWD * 0.02 * s, 0.085 * lb * (1 - 0.15 * min(taper, 1)), k=0.03)
    return toes(clay, name + "_toe", A, T, side, s, r=0.05 * (0.55 + 0.45 * bone) ** 0.7 * (0.85 if knuckles else 1),
                length=toe_len, knuckles=knuckles, spread=0.8 if knuckles else 0.5)


def hindleg(clay, name, hip, knee, hock, ankle, toe, side=1, s=1.0, mass=1.0, bone=1.0,
            heavy=0.0, knots=0.0, tendons=0.0, spur=0.0, toe_len=1.0, knuckles=False, slim=1.0, taper=None):
    """A digitigrade hind leg (big cat, dog, dragon): glute over the hip, a big thigh (quadriceps in
    front, hamstrings behind) down to the knee, the calf high on the shin, a tendon down to the hock,
    a long metatarsal and toes. slim < 1 thins the thigh across (side to side), not front to back:
    the hips seen from behind narrow, the thigh seen from the side keeps its mass."""
    H, K, C, A, T = (np.asarray(p, float) for p in (hip, knee, hock, ankle, toe))
    m = mass * s ** 0.6          # muscle grows slower than the limb, or it swells into slabs
    b = bone * s
    lb = (0.55 + 0.45 * bone) * s
    taper = heavy if taper is None else taper
    tw = 1 - 0.4 * min(taper, 1.2)     # a slim shin and long foot under the big thigh (default: with heavy)
    ub = 1 - 0.2 * min(heavy, 1.2)
    clay.tube(name, [H, K], [0.14 * b * ub, 0.09 * b * ub], k=0.09)
    clay.tube(name, [K, C], [0.095 * lb, 0.07 * lb * tw], k=0.05)
    clay.tube(name, [C, A], [0.075 * lb * tw, 0.08 * lb * tw], k=0.04)
    muscle(clay, name + "_glute", H, K, -0.05, (0.13 * m * slim, 0.22 * m, 0.17 * m), (0.03 * s * slim, -0.08 * s), side, 0.06)
    muscle(clay, name + "_quad", H, K, 0.45, (0.14 * m * slim, 0.27 * m, 0.13 * m), (0.03 * s * slim, 0.07 * s), side, 0.045)
    muscle(clay, name + "_ham", H, K, 0.45, (0.12 * m * slim, 0.26 * m, 0.12 * m), (0.02 * s * slim, -0.10 * s), side, 0.045)
    muscle(clay, name + "_calf", K, C, 0.28, (0.08 * m, 0.18 * m, 0.08 * m), (0.01 * s, -0.05 * s), side, 0.03)
    muscle(clay, name + "_shin", K, C, 0.35, (0.06 * m, 0.16 * m, 0.05 * m), (0.01 * s, 0.035 * s), side, 0.03)
    o, al, fr = bone_frame(K, C, side)
    ou, alu, fru = bone_frame(H, K, side)
    if heavy > 0:
        h = heavy
        # the thigh's outer sweep (vastus) and a calf that is a real ball high on the shin
        on_skin(clay, name + "_quad2", H, K, 0.6, ou * 0.7 + fru * 0.7, (0.07 * s * h, 0.17 * s, 0.07 * s * h), 0.5, side, 0.03)
        on_skin(clay, name + "_calf", K, C, 0.22, -fr, (0.065 * s * h, 0.13 * s, 0.065 * s * h), 0.55, side, 0.03)
    if knots > 0:
        q = knots
        on_skin(clay, name + "_knot", H, K, 0.3, ou, (0.06 * s * q, 0.13 * s, 0.06 * s * q), 0.5, side)
        on_skin(clay, name + "_knot2", H, K, 0.78, ou * 0.6 + fru * 0.8, (0.05 * s * q, 0.09 * s, 0.05 * s * q), 0.5, side)
        on_skin(clay, name + "_knot3", H, K, 0.55, ou * 0.6 - fru * 0.8, (0.05 * s * q, 0.12 * s, 0.05 * s * q), 0.5, side)
    if tendons > 0:
        # the Achilles cord from the calf down to the hock, and cords down the long foot
        d = -fr
        clay.tube(name + "_tend", [skin_point(clay, K + (C - K) * 0.45, d) - d * 0.006 * s,
                                   skin_point(clay, C, d) - d * 0.004 * s], [0.018 * s * tendons, 0.014 * s * tendons], k=0.008)
        of, alf, frf = bone_frame(C, A, side)
        for j in (-1, 1):
            d = frf + of * 0.4 * j
            clay.tube(name + "_tend", [skin_point(clay, C + (A - C) * 0.15, d) - _u(d) * 0.005 * s,
                                       skin_point(clay, C + (A - C) * 0.9, d) - _u(d) * 0.005 * s],
                      [0.012 * s * tendons, 0.01 * s * tendons], k=0.008)
    if spur > 0:
        d = -fr
        base = skin_point(clay, C, d) - d * 0.02 * s
        _spur(clay, name + "_spur", base, -fr * 0.8 + UP * 0.15 + o * 0.25, 0.15 * s * spur, 0.03 * s)
    clay.ball(name + "_hock", C - FWD * 0.03 * s, 0.08 * lb * (1 - 0.25 * min(taper, 1)), k=0.03)
    return toes(clay, name + "_toe", A, T, side, s, r=0.05 * (0.55 + 0.45 * bone) ** 0.7 * (0.85 if knuckles else 1),
                length=toe_len, knuckles=knuckles, spread=0.8 if knuckles else 0.5)


def wing_arm(clay, name, root, elbow, wrist, side=1, s=1.0):
    """The arm a wing grows from: a big flight muscle over the shoulder blade on the back, a thick
    upper arm, a forearm, a knuckled wrist. Fingers and membrane are thin, so they are meshes."""
    R, E, W = (np.asarray(p, float) for p in (root, elbow, wrist))
    o = np.array((float(side), 0, 0))
    clay.ellipsoid(name + "_flight", R - o * 0.06 * s - UP * 0.02 * s, (0.13 * s, 0.30 * s, 0.13 * s),
                   frame(_u(E - R), UP), 0.10)
    clay.tube(name, [R, E], [0.12 * s, 0.065 * s], k=0.08)
    muscle(clay, name + "_bic", R, E, 0.3, (0.085 * s, 0.22 * s, 0.08 * s), (0.0, 0.03 * s), side, 0.04)
    clay.tube(name, [E, W], [0.06 * s, 0.045 * s], k=0.03)
    muscle(clay, name + "_fore", E, W, 0.25, (0.055 * s, 0.17 * s, 0.05 * s), (0.0, 0.0), side, 0.025)
    clay.ball(name + "_elbow", E, 0.07 * s, k=0.03)
    clay.ball(name + "_wrist", W, 0.06 * s, k=0.03)
    return W


def neck(clay, name, pts, rw, rh, k=0.12, side_muscle=True, s=1.0):
    """An S-neck: oval stations (taller than wide) along a smooth curve, then the long muscle that
    runs down each side from behind the jaw to the chest (it is what makes a neck read as strong)."""
    from .clay import catmull
    C = catmull(pts, 4 * len(pts))
    t = np.linspace(0, 1, len(C))
    tp = np.linspace(0, 1, len(pts))
    W, Hh = np.interp(t, tp, rw), np.interp(t, tp, rh)
    idx = np.linspace(0, len(C) - 1, max(6, len(pts) * 2)).round().astype(int)
    clay.stations(name, C[idx], W[idx] * 0.97, Hh[idx] * 0.97, k=k)
    if side_muscle:
        for sd in (1, -1):
            P = []
            R = []
            for i in np.linspace(0, len(C) - 1, 6).round().astype(int):
                fw = _u(C[min(i + 1, len(C) - 1)] - C[max(i - 1, 0)])
                F = frame(fw, -FWD)
                P.append(C[i] + F[:, 0] * sd * W[i] * 0.62 + F[:, 2] * Hh[i] * 0.25)
                R.append(min(W[i], Hh[i]) * 0.42)
            clay.tube(name + "_scm", P, R, k=0.04)
    return C


def tail(clay, name, pts, rw, rh, k=0.06):
    """A tail: oval stations that thin to the tip, blended along the curve."""
    from .clay import catmull
    C = catmull(pts, 6 * len(pts))
    t = np.linspace(0, 1, len(C))
    tp = np.linspace(0, 1, len(pts))
    W, Hh = np.interp(t, tp, rw), np.interp(t, tp, rh)
    idx = np.linspace(0, len(C) - 1, len(pts) * 3).round().astype(int)
    clay.stations(name, C[idx], W[idx], Hh[idx], k=k)
    return C, W, Hh
