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


def toes(clay, name, ankle, toe, side, s, n=3, spread=0.5, r=0.045, dew=True, k=0.03):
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
        tl = L * (1.0 - 0.25 * abs(f))
        base = ankle + np.array((f * 0.06 * s, 0, 0))
        knuckle = base + d * tl * 0.55 + UP * 0.02 * s
        tip = base + d * tl
        tip[2] = max(tip[2], r * 0.7 * s)
        clay.tube(name, [base, knuckle, tip], [r * 1.2 * s, r * s, r * 0.75 * s], k=k)
        claws.append((tip, _u(d - UP * 0.6), r * 0.75 * s))
    if dew:  # the inner toe, high on the back of the foot
        base = ankle + np.array((-side * 0.05 * s, 0.03 * s, 0.05 * s))
        tip = base + _u(np.array((-side * 0.5, -0.6, -0.5))) * 0.12 * s
        clay.tube(name, [base, tip], [r * 0.9 * s, r * 0.6 * s], k=k)
        claws.append((tip, _u(np.array((-side * 0.3, -0.5, -0.8))), r * 0.55 * s))
    return claws


def foreleg(clay, name, shoulder, elbow, wrist, ankle, toe, side=1, s=1.0, mass=1.0, bone=1.0):
    """A lion-style front leg: scapula and shoulder cap, triceps behind the upper arm, biceps in
    front, a forearm that is thick at the elbow and slim at the wrist, a short pastern and toes."""
    S, E, W, A, T = (np.asarray(p, float) for p in (shoulder, elbow, wrist, ankle, toe))
    m = mass * s ** 0.6          # muscle grows slower than the limb, or it swells into slabs
    b = bone * s
    lb = (0.55 + 0.45 * bone) * s       # lower leg bones thicken less than the upper ones
    clay.tube(name, [S, E], [0.12 * b, 0.085 * b], k=0.08)
    clay.tube(name, [E, W, A], [0.095 * lb, 0.078 * lb, 0.08 * lb], k=0.05)
    # scapula: a broad flat mass up and back over the shoulder joint, melting into the body
    sc = S + UP * 0.22 * s - FWD * 0.05 * s
    clay.ellipsoid(name + "_scap", sc, (0.08 * m, 0.17 * m, 0.24 * m), frame(_u(S - sc + FWD * 0.1), UP), 0.10)
    muscle(clay, name + "_delt", S, E, 0.05, (0.11 * m, 0.16 * m, 0.13 * m), (0.03 * s, 0.03 * s), side, 0.045)
    muscle(clay, name + "_tri", S, E, 0.55, (0.10 * m, 0.19 * m, 0.10 * m), (0.02 * s, -0.08 * s), side, 0.04)
    muscle(clay, name + "_bic", S, E, 0.55, (0.08 * m, 0.15 * m, 0.07 * m), (0.01 * s, 0.07 * s), side, 0.04)
    muscle(clay, name + "_fore", E, W, 0.35, (0.085 * m, 0.24 * m, 0.08 * m), (0.015 * s, 0.025 * s), side, 0.03)
    muscle(clay, name + "_flex", E, W, 0.3, (0.07 * m, 0.14 * m, 0.06 * m), (0.0, -0.05 * s), side, 0.03)
    clay.ball(name + "_wrist", W + FWD * 0.02 * s, 0.085 * lb, k=0.03)
    return toes(clay, name + "_toe", A, T, side, s, r=0.05 * (0.55 + 0.45 * bone) ** 0.7)


def hindleg(clay, name, hip, knee, hock, ankle, toe, side=1, s=1.0, mass=1.0, bone=1.0):
    """A digitigrade hind leg (big cat, dog, dragon): glute over the hip, a big thigh (quadriceps in
    front, hamstrings behind) down to the knee, the calf high on the shin, a tendon down to the hock,
    a long metatarsal and toes."""
    H, K, C, A, T = (np.asarray(p, float) for p in (hip, knee, hock, ankle, toe))
    m = mass * s ** 0.6          # muscle grows slower than the limb, or it swells into slabs
    b = bone * s
    lb = (0.55 + 0.45 * bone) * s
    clay.tube(name, [H, K], [0.14 * b, 0.09 * b], k=0.09)
    clay.tube(name, [K, C], [0.095 * lb, 0.07 * lb], k=0.05)
    clay.tube(name, [C, A], [0.075 * lb, 0.08 * lb], k=0.04)
    muscle(clay, name + "_glute", H, K, -0.05, (0.13 * m, 0.22 * m, 0.17 * m), (0.03 * s, -0.08 * s), side, 0.06)
    muscle(clay, name + "_quad", H, K, 0.45, (0.14 * m, 0.27 * m, 0.13 * m), (0.03 * s, 0.07 * s), side, 0.045)
    muscle(clay, name + "_ham", H, K, 0.45, (0.12 * m, 0.26 * m, 0.12 * m), (0.02 * s, -0.10 * s), side, 0.045)
    muscle(clay, name + "_calf", K, C, 0.28, (0.08 * m, 0.18 * m, 0.08 * m), (0.01 * s, -0.05 * s), side, 0.03)
    muscle(clay, name + "_shin", K, C, 0.35, (0.06 * m, 0.16 * m, 0.05 * m), (0.01 * s, 0.035 * s), side, 0.03)
    clay.ball(name + "_hock", C - FWD * 0.03 * s, 0.08 * lb, k=0.03)
    return toes(clay, name + "_toe", A, T, side, s, r=0.05 * (0.55 + 0.45 * bone) ** 0.7)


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
