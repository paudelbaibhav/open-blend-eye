"""A gray blue-and-yellow macaw (Ara ararauna) on its stand, modelled from 11 turntable photos.

Geometry only, no materials. The photos are screenshots of one museum specimen's scan:
"Blue and Yellow Macaw (Ara ararauna)" by The Watt Institution, CC BY 4.0, via Sketchfab
(see examples/macaw/REFERENCE.md).

How it is made
- The 360 eye (openblendeye/turnaround.py) solved a camera for 8 of the photos and carved the
  shape they agree on. models/fit_macaw.py reads the body's cross-sections off that carved shape
  into examples/macaw/shape.json. The carved shape is only a guide: it is fat wherever no photo
  looks, so every part here is built on its own and checked against the photo outlines.
- Everything is built in the bird's own frame, in the eye's units (about a metre): origin at the
  ring where the stand's post meets the disc, x = the bird's left, y = back, z = up the stand.
  At the end the whole bird is scaled so that beak tip to tail tip, along the spine, is the
  species' length (87.5 cm, the middle of 85 to 90 cm), and turned to Blender's Z up.

Parts
- Stand: turned wooden disc with a raised boss, foot ring, post, round knob, neck and collar, and
  the perch: a round bar with bevelled ends, lying left to right.
- Body: head, neck and body as one smooth piece. The body is lofted through the fitted sections
  (left/right symmetric about a spine), the head is an egg turned and tipped down the way the
  bird looks down, joined by a voxel remesh and smoothed.
- Beak: hooked upper beak (a loft along a curved ridge, sharp hook at the tip) and the shorter,
  deep lower beak tucked inside the hook.
- Eyes: two small balls set into the head.
- Wings (left and right): folded, each a covert shell lying on the body's side from the shoulder
  and 8 long feather strips laid on the body, 5 of them primaries running to a tip on the tail.
- Tail: 6 pairs of long tapered feathers (rachis ridge down each), the middle pair longest,
  stacked and fanned slightly.
- Legs (left and right): short feathered-over tarsus and a zygodactyl foot: toes 2 and 3 wrap
  the front of the perch, toes 1 and 4 the back, each with knuckle pads and a curved claw.
"""

import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHAPE = os.path.join(ROOT, "examples", "macaw", "shape.json")
LENGTH_M = 0.875          # beak tip to tail tip, middle of the species' 85 to 90 cm

# Every number below is in the eye's units in the bird frame, and is something the outline
# rounds or the eye checks can push on.
P = dict(
    # stand (turned profile around the stand's axis, z up)
    disc_r=0.128, disc_bottom=-0.042, rim_top=-0.029, boss_r=0.074, boss_z=-0.012, ring_r=0.035,
    post_r=0.019, knob_z=0.057, knob_r=0.048, knob_h=0.017, neck_r=0.026, collar_r=0.042, collar_z=0.091,
    perch_z=0.1445, perch_r=0.037, perch_half=0.1388,
    # body (shrink of the carved sections: belly, side, back), neck and vent caps
    k_belly=0.97, k_side=0.93, k_back=0.90, neck_ext=0.05, vent_ext=0.045,
    # head: centre, turn (yaw, + looks to its left), tip down (pitch), roll; egg radii
    head_c=(0.012, -0.165, 0.470), head_yaw=-6.0, head_pitch=28.0, head_roll=0.0,
    head_front=0.062, head_back=0.062, head_top=0.060, head_bottom=0.060, head_w=0.058,
    # beak in the head's side plane (forward, up from the head centre): ridge arc and sizes
    beak_c=(0.040, -0.040), beak_R=0.075, beak_a0=118.0, beak_a1=-72.0, beak_depth=0.062, beak_w=0.030,
    jaw_len=0.070, jaw_depth=0.050, jaw_w=0.036,
    eye_r=0.0085, eye_dir=(0.42, 0.80, 0.42),
    # wings: band on the body's side (degrees from the belly line), tip point, thickness
    wing_lo=62.0, wing_hi=170.0, wing_start=1, wing_tip=(0.012, 0.235, 0.140), wing_t=0.012,
    # tail: root, tip, widths
    tail_root=(0.015, 0.165, 0.200), tail_tip=(0.020, 0.335, -0.120), tail_w=0.042, tail_t=0.006,
    # legs and feet
    foot_x=0.055, foot_y=-0.004, toe_r=0.0105, toe_spread=0.010, toe_front=78.0, toe_back=-72.0,
    tarsus_r=0.0115,
    # how the bird sits on the perch: turned (deg, + to its left) and leaning (deg, + to its left)
    # about the top of the perch; the feet stay on the perch, the legs follow the body
    bird_yaw=0.0, bird_lean=0.0,
)

NANG = 32


# ----------------------------------------------------------------------------- small mesh tools

def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def catmull(points, sub=4):
    p = np.asarray(points, float)
    out = []
    for i in range(len(p) - 1):
        p0 = p[i - 1] if i else 2 * p[0] - p[1]
        p1, p2 = p[i], p[i + 1]
        p3 = p[i + 2] if i + 2 < len(p) else 2 * p[-1] - p[-2]
        for s in range(sub):
            t = s / sub
            out.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(p[-1])
    return np.array(out)


def loft(rings, caps=(True, True)):
    """Closed rings (n, m, 3) joined in order; ends closed with a centre fan."""
    rings = np.asarray(rings, float)
    n, m, _ = rings.shape
    V = list(rings.reshape(-1, 3))
    F = []
    for i in range(n - 1):
        for k in range(m):
            k1 = (k + 1) % m
            F.append((i * m + k, i * m + k1, (i + 1) * m + k1, (i + 1) * m + k))
    for end, i in ((0, 0), (1, n - 1)):
        if not caps[end]:
            continue
        c = len(V)
        V.append(rings[i].mean(0))
        for k in range(m):
            k1 = (k + 1) % m
            F.append((c, i * m + k1, i * m + k) if end == 0 else (c, i * m + k, i * m + k1))
    return np.array(V), F


def lathe(profile, origin, axis, e1, segs=64):
    """Revolve an open (r, h) profile that starts and ends on the axis (r = 0)."""
    o, ax, e1 = (np.asarray(x, float) for x in (origin, axis, e1))
    e2 = np.cross(ax, e1)
    prof = list(profile)
    inner = prof[1:-1]
    V = [o + ax * prof[0][1]]
    for j in range(segs):
        a = 2 * math.pi * j / segs
        d = e1 * math.cos(a) + e2 * math.sin(a)
        for r, h in inner:
            V.append(o + ax * h + d * r)
    V.append(o + ax * prof[-1][1])
    m = len(inner)
    top = len(V) - 1
    F = []
    for j in range(segs):
        j1 = (j + 1) % segs
        a, b = 1 + j * m, 1 + j1 * m
        F.append((0, b, a))
        for i in range(m - 1):
            F.append((a + i, b + i, b + i + 1, a + i + 1))
        F.append((a + m - 1, b + m - 1, top))
    return np.array(V), F


def tube(path, radii, segs=12, up=None):
    """A tube along a path (parallel-transported rings), capped."""
    p = np.asarray(path, float)
    n = len(p)
    r = np.broadcast_to(np.asarray(radii, float), (n,))
    T = np.gradient(p, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    ref = np.asarray(up, float) if up is not None else (np.array([0, 0, 1.0]) if abs(T[0, 2]) < 0.9 else np.array([1.0, 0, 0]))
    N = unit(ref - T[0] * (ref @ T[0]))
    rings = []
    for i in range(n):
        N = unit(N - T[i] * (N @ T[i]))
        B = np.cross(T[i], N)
        a = np.linspace(0, 2 * math.pi, segs, endpoint=False)
        rings.append(p[i] + r[i] * (np.outer(np.cos(a), N) + np.outer(np.sin(a), B)))
    return loft(rings)


def join(*parts):
    V, F = [], []
    off = 0
    for v, f in parts:
        V.append(np.asarray(v, float))
        F += [tuple(i + off for i in face) for face in f]
        off += len(v)
    return np.concatenate(V), F


def rot(axis, deg):
    a = unit(axis)
    t = math.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


def blade(path, widths, thick, side, ridge=0.35, segs=10):
    """A feather: a thin blade along a path, `side` is the blade's width direction (per point),
    `thick` its thickness, with a raised rachis ridge down the middle on the +normal side."""
    p = np.asarray(path, float)
    n = len(p)
    w = np.broadcast_to(np.asarray(widths, float), (n,))
    th = np.broadcast_to(np.asarray(thick, float), (n,))
    S = np.broadcast_to(np.asarray(side, float), (n, 3))
    T = np.gradient(p, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    rings = []
    for i in range(n):
        s = unit(S[i] - T[i] * (S[i] @ T[i]))
        nn = np.cross(T[i], s)
        ring = []
        for k in range(segs):          # top edge (+nn) from one side to the other, back along the bottom
            u = -1 + 2 * k / (segs - 1)
            bump = th[i] * (0.5 + ridge * (1 - abs(u)) ** 3)
            ring.append(p[i] + s * u * w[i] + nn * bump * max(0.0, 1 - u * u) ** 0.25)
        for k in range(segs):
            u = 1 - 2 * k / (segs - 1)
            ring.append(p[i] + s * u * w[i] - nn * 0.5 * th[i] * max(0.0, 1 - u * u) ** 0.25)
        rings.append(ring)
    return loft(rings)


# ----------------------------------------------------------------------------- the parts

def stand(P):
    k = P
    knob = [(k["knob_r"] * math.cos(a), k["knob_z"] + k["knob_h"] * math.sin(a))
            for a in np.linspace(-math.pi / 2 + 0.35, math.pi / 2 - 0.35, 9)]
    prof = [(0, k["disc_bottom"]), (k["disc_r"] - 0.004, k["disc_bottom"]), (k["disc_r"], k["disc_bottom"] + 0.004),
            (k["disc_r"], k["rim_top"] - 0.003), (k["disc_r"] - 0.004, k["rim_top"]),
            (k["boss_r"] + 0.006, k["boss_z"] - 0.006), (k["boss_r"], k["boss_z"] - 0.005), (k["boss_r"] - 0.002, k["boss_z"]),
            (k["ring_r"] + 0.004, k["boss_z"]), (k["ring_r"], k["boss_z"] + 0.002), (k["ring_r"] + 0.001, -0.003),
            (k["ring_r"] - 0.002, 0.003), (k["post_r"] + 0.002, 0.006), (k["post_r"], 0.012), (k["post_r"], 0.034)]
    prof += knob
    prof += [(k["neck_r"], k["knob_z"] + k["knob_h"] + 0.004), (k["neck_r"], k["collar_z"] - 0.010),
             (k["collar_r"], k["collar_z"] - 0.004), (k["collar_r"], k["collar_z"] + 0.003),
             (k["collar_r"] - 0.006, k["collar_z"] + 0.008), (0.03, k["perch_z"] - k["perch_r"] + 0.006),
             (0, k["perch_z"])]
    base = lathe(prof, (0, 0, 0), (0, 0, 1), (1, 0, 0), segs=72)
    h, r, b = k["perch_half"], k["perch_r"], 0.004
    bar = [(0, -h), (r - b, -h), (r - b * 0.3, -h + b * 0.3), (r, -h + b), (r, h - b), (r - b * 0.3, h - b * 0.3),
           (r - b, h), (0, h)]
    perch = lathe(bar, (0, 0, k["perch_z"]), (1, 0, 0), (0, 0, 1), segs=48)
    return {"Stand": base, "Perch": perch}


def body_rings(P, shape, sub=3, nang=NANG):
    """Rings of the body loft, each (nang, 3), plus the spine frames (radii always NANG
    directions), neck end first. sub = rings per span between the fitted sections."""
    secs = shape["body"]
    pts = np.array([s["p"] for s in secs])
    R = np.array([s["r"] for s in secs])
    th = np.arange(NANG) * 2 * math.pi / NANG
    c = np.cos(th)
    k = P["k_side"] + (P["k_belly"] - P["k_side"]) * np.clip(c, 0, 1) ** 2 + (P["k_back"] - P["k_side"]) * np.clip(-c, 0, 1) ** 2
    R = R * k
    # neck end and vent end: carry on along the spine and round off
    t0 = unit(pts[0] - pts[1])
    t1 = unit(pts[-1] - pts[-2])
    ne, ve = P["neck_ext"], P["vent_ext"]
    ext0 = [(pts[0] + t0 * ne * f, R[0] * s) for f, s in ((0.5, 0.9), (1.0, 0.62))]
    ext1 = [(pts[-1] + t1 * ve * f, R[-1] * s) for f, s in ((0.45, 0.9), (0.8, 0.62), (1.0, 0.25))]
    allp = [e[0] for e in reversed(ext0)] + list(pts) + [e[0] for e in ext1]
    allR = [e[1] for e in reversed(ext0)] + list(R) + [e[1] for e in ext1]
    allp = catmull(allp, sub)
    allR = catmull(allR, sub)
    X = np.array([1.0, 0, 0])
    rings, frames = [], []
    T = np.gradient(allp, axis=0)
    for i, p in enumerate(allp):
        t = unit(T[i])
        n = unit(np.cross(t, X))
        if n[2] > 0:
            n = -n
        u = unit(np.cross(n, t)) if np.cross(n, t)[0] > 0 else -unit(np.cross(n, t))
        tho = np.arange(nang) * 2 * math.pi / nang
        r = np.interp(tho, np.append(th, 2 * math.pi), np.append(allR[i], allR[i][0]))
        rings.append(p + r[:, None] * (np.outer(np.sin(tho), u) + np.outer(np.cos(tho), n)))
        frames.append((p, t, n, u, allR[i]))
    return np.array(rings), frames


def head_frame(P):
    F0, L0, U0 = np.array([0, -1.0, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0])
    Rp = rot(L0, -P["head_pitch"])            # tip the beak down
    Ry = rot(U0, P["head_yaw"])
    Rr = rot(F0, P["head_roll"])
    M = Ry @ Rp @ Rr
    return M @ F0, M @ L0, M @ U0


def head(P, nu=28, nv=40):
    c = np.array(P["head_c"])
    f, l, u = head_frame(P)
    V, rings = [], []
    for i in range(1, nu):
        lat = -math.pi / 2 + math.pi * i / nu
        ring = []
        for j in range(nv):
            lon = 2 * math.pi * j / nv
            d = np.array([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)])  # (f, l, u)
            af = P["head_front"] if d[0] > 0 else P["head_back"]
            au = P["head_top"] if d[2] > 0 else P["head_bottom"]
            r = 1 / math.sqrt((d[0] / af) ** 2 + (d[1] / P["head_w"]) ** 2 + (d[2] / au) ** 2)
            ring.append(c + r * (d[0] * f + d[1] * l + d[2] * u))
        rings.append(ring)
    return loft(rings)


def head_point(P, d):
    """Point on the head's surface in head-frame direction d = (forward, left, up)."""
    c = np.array(P["head_c"])
    f, l, u = head_frame(P)
    d = unit(d)
    af = P["head_front"] if d[0] > 0 else P["head_back"]
    au = P["head_top"] if d[2] > 0 else P["head_bottom"]
    r = 1 / math.sqrt((d[0] / af) ** 2 + (d[1] / P["head_w"]) ** 2 + (d[2] / au) ** 2)
    return c + r * (d[0] * f + d[1] * l + d[2] * u), unit(d[0] * f + d[1] * l + d[2] * u)


def beak(P, n=36, m=18):
    c = np.array(P["head_c"])
    f, l, u = head_frame(P)
    cf, cu = P["beak_c"]
    R0 = P["beak_R"]
    a0, a1 = math.radians(P["beak_a0"]), math.radians(P["beak_a1"])
    rings = []
    for i in range(n):
        s = i / (n - 1)
        a = a0 + (a1 - a0) * s
        R = R0 * (1 - 0.10 * s ** 2)             # the hook curls a little tighter at the tip
        ridge = c + (cf + R * math.cos(a)) * f + (cu + R * math.sin(a)) * u
        inward = -(math.cos(a) * f + math.sin(a) * u)
        depth = P["beak_depth"] * (1 - s ** 2.5) ** 0.7 + 0.004    # stays deep out of the face, then hooks to a point
        width = P["beak_w"] * (1 - s ** 2.2) ** 0.8 + 0.0025
        if s < 0.25:                             # the base is broad and flares into the face
            width *= 1 + 0.9 * ((0.25 - s) / 0.25) ** 1.5
            depth *= 1 + 0.25 * ((0.25 - s) / 0.25)
        ring = []
        for k in range(m):
            ph = 2 * math.pi * k / m
            y = 0.5 * (1 - math.cos(ph))          # 0 on the ridge, 1 at the cutting edge
            x = math.sin(ph) * (0.45 + 0.55 * y ** 0.7)
            ring.append(ridge + l * x * width + inward * y * depth)
        rings.append(ring)
    upper = loft(rings)
    # lower beak: from under the upper's base, a deep scoop curving up into the hook
    base = c + (cf + R0 * math.cos(a0 - 0.55)) * f + (cu + R0 * math.sin(a0 - 0.55)) * u
    base = base - u * P["beak_depth"] * 1.05 - f * 0.012
    tipd = -(math.cos(a1 + 0.9) * f + math.sin(a1 + 0.9) * u)
    tip = c + (cf + R0 * 0.78 * math.cos(a1 + 0.75)) * f + (cu + R0 * 0.78 * math.sin(a1 + 0.75)) * u
    ctrl = [base, base + f * P["jaw_len"] * 0.45 - u * 0.010, tip + tipd * 0.004]
    path = catmull(ctrl, 12)
    rings = []
    L = len(path)
    for i in range(L):
        s = i / (L - 1)
        t = unit(path[min(i + 1, L - 1)] - path[max(i - 1, 0)])
        nrm = unit(np.cross(l, t))
        if nrm @ u < 0:
            nrm = -nrm
        depth = P["jaw_depth"] * (1 - s) ** 0.7 + 0.004
        width = P["jaw_w"] * (1 - s ** 2) ** 0.8 + 0.0025
        ring = []
        for k in range(m):
            ph = 2 * math.pi * k / m
            y = 0.5 * (1 - math.cos(ph))          # 0 at the chin keel, 1 at the top edge
            x = math.sin(ph) * (0.5 + 0.5 * y ** 0.6)
            ring.append(path[i] + l * x * width + nrm * y * depth - nrm * depth * 0.15)
        rings.append(ring)
    lower = loft(rings)
    return upper, lower


def eyes(P):
    out = {}
    df, dl, du = P["eye_dir"]
    for name, s in (("Eye_L", 1), ("Eye_R", -1)):
        p, nrm = head_point(P, (df, s * dl, du))
        c = p - nrm * P["eye_r"] * 0.45
        V, rings = [], []
        for i in range(1, 10):
            lat = -math.pi / 2 + math.pi * i / 10
            rings.append([c + P["eye_r"] * np.array([math.cos(lat) * math.cos(a), math.cos(lat) * math.sin(a), math.sin(lat)])
                          for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)])
        out[name] = loft(rings)
    return out


def _ring_r(R, th):
    idx = (th / (2 * math.pi) * NANG) % NANG
    j0 = int(idx) % NANG
    fj = idx - int(idx)
    return R[j0] * (1 - fj) + R[(j0 + 1) % NANG] * fj


def _on_body(fr, side, th, lift):
    p, t, n, u, R = fr
    d = side * math.sin(th) * u + math.cos(th) * n
    return p + d * (_ring_r(R, th) + lift), d


def covert_shell(P, frames, side, i0, i1, lo, hi, thick, K=16):
    """The covert feathers over the top of the folded wing: a smooth shell that grows out of the
    body at its front and upper edges and ends in a soft step (its trailing edge)."""
    rows = []
    n = i1 - i0
    for i in range(i0, i1 + 1):
        q = (i - i0) / n
        grow = 0.5 - 0.5 * math.cos(math.pi * min(1.0, q / 0.45))   # out of the shoulder
        ro, ri = [], []
        for k in range(K):
            v = k / (K - 1)
            th = lo + (hi - lo) * v
            edge = max(0.0, math.sin(math.pi * v)) ** 0.6
            po, _ = _on_body(frames[i], side, th, -0.004 + (0.004 + thick) * grow * edge)
            pi, _ = _on_body(frames[i], side, th, -0.006)
            ro.append(po)
            ri.append(pi)
        rows.append(ro + ri[::-1])
    return loft(rows)


def feather_strip(frames, side, i0, i1, th_c, hw, lift, thick, ext=None, nv=9, tip_round=0.18):
    """A flight feather lying on the body: a strip along body rings i0..i1 at angle th_c, half
    width hw (radians) round the body, `lift` off the skin, `thick` thick with a raised rachis.
    ext: points to carry on past the body (the strip keeps its last cross-section, narrowing to
    a rounded point). The tip is rounded over the last tip_round of the length."""
    secs = []
    for i in range(i0, i1 + 1):
        top, bot = [], []
        ramp = 0.5 - 0.5 * math.cos(math.pi * min(1.0, (i - i0) / max(1.0, 0.3 * (i1 - i0))))
        for k in range(nv):
            v = -1 + 2 * k / (nv - 1)
            th = th_c + v * hw
            bump = thick * (0.55 + 0.45 * (1 - abs(v)) ** 2) * max(0.0, 1 - v * v) ** 0.3 * max(ramp, 0.15)
            top.append(_on_body(frames[i], side, th, -0.003 + (lift + 0.003) * ramp + bump)[0])
            bot.append(_on_body(frames[i], side, th, -0.003 + (lift + 0.003) * ramp)[0])
        secs.append((np.array(top), np.array(bot)))
    if ext is not None and len(ext):
        top, bot = secs[-1]
        c0 = (top.mean(0) + bot.mean(0)) / 2
        for e in ext:
            secs.append((top - c0 + e, bot - c0 + e))
    n = len(secs)
    # arc length for the taper
    cs = np.array([(t.mean(0) + b.mean(0)) / 2 for t, b in secs])
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(cs, axis=0), axis=1))])
    L /= L[-1]
    rings = []
    for (top, bot), q, c in zip(secs, L, cs):
        w = 1.0
        if q > 1 - tip_round:
            w = max(0.0, 1 - ((q - (1 - tip_round)) / tip_round) ** 2) ** 0.5
        w = max(w, 0.06)
        mid_t, mid_b = top[nv // 2], bot[nv // 2]
        t2 = mid_t + (top - mid_t) * w
        b2 = mid_b + (bot - mid_b) * w
        rings.append(list(t2) + list(b2[::-1]))
    return loft(rings)


def wing(P, frames, side):
    """One folded wing: the covert shell over its front and top, then 8 flight feathers lying on
    the body's side like shingles, the upper (inner) ones on top. The lowest 5 are primaries and
    run on past the body to the wing tip over the tail; the upper ones (secondaries) end in a
    stepped row on the rump."""
    lo, hi = math.radians(P["wing_lo"]), math.radians(P["wing_hi"])
    i_sh = P["wing_start"] * 3 + 6             # shoulder (body ring index)
    i_end = len(frames) - 10                   # last ring on the body before the vent rounds off
    tip = np.array(P["wing_tip"]) * np.array([side, 1, 1])
    t = P["wing_t"]
    parts = [covert_shell(P, frames, side, i_sh, i_sh + int(0.55 * (i_end - i_sh)), lo + 0.04, hi, t * 0.8)]
    nf = 8
    span = (hi - lo) / nf
    for j in range(nf):                         # j = 0 lowest (outermost primary)
        th0 = lo + span * (j + 0.5)
        lift = 0.0015 + t * 0.16 * j
        i0 = i_sh + int(0.25 * (i_end - i_sh))
        prim = j < 5
        i1 = i_end if prim else i_end - 2 * (j - 4)
        ext = None
        if prim:                                # on past the body, converging over the tail
            last, _ = _on_body(frames[i_end], side, th0, lift)
            end = tip + np.array([-side * 0.004 * (4 - j), -0.016 * (4 - j), 0.010 * (4 - j)])
            mid = last + (end - last) * 0.55
            ext = catmull([last, mid, end], 4)[1:]
        parts.append(feather_strip(frames, side, i0, i1, th0, span * 0.85, lift, t * 0.32, ext))
    return join(*parts)


def tail(P):
    root = np.array(P["tail_root"])
    tip = np.array(P["tail_tip"])
    ax = unit(tip - root)
    lat = np.array([1.0, 0, 0])
    nrm = unit(np.cross(ax, lat))            # faces back and up (the tail's top side)
    if nrm[1] < 0:
        nrm = -nrm
    parts = []
    full = np.linalg.norm(tip - root)
    for j in range(6):                       # pairs, middle (j = 0) longest and on top
        length = full * (1 - 0.075 * j)
        for s in ((1,) if j == 0 else (1, -1)):
            off = lat * s * (0.006 * j) + (-nrm) * 0.0045 * j
            fan = rot(nrm, -s * 0.7 * j) @ ax
            mids = [root + off + fan * length * q + nrm * 0.012 * math.sin(math.pi * q) for q in np.linspace(0, 1, 5)]
            path = catmull(mids, 6)
            L = len(path)
            w = []
            for i in range(L):
                q = i / (L - 1)
                w.append(P["tail_w"] * (0.55 + 0.45 * math.sin(math.pi * min(q, 0.6) / 1.2)) * (1 - q ** 3) ** 0.7 * 0.5 + 0.0015)
            parts.append(blade(path, w, P["tail_t"], lat, segs=8))
            if j == 0:
                parts.append(blade(path, w, P["tail_t"], lat, segs=8))
    # with j == 0 built twice (both middle feathers lie together), drop the duplicate
    parts.pop(1)
    return join(*parts)


def pose(P):
    """The bird's turn and lean on the perch: a function moving points of the body."""
    pivot = np.array([0.0, 0.0, P["perch_z"] + P["perch_r"]])
    M = rot((0, 0, 1), P["bird_yaw"]) @ rot((0, 1, 0), -P["bird_lean"])
    return lambda pts: (np.asarray(pts, float) - pivot) @ M.T + pivot


def legs(P):
    zp, rp = P["perch_z"], P["perch_r"]
    out = {}
    for name, s in (("Leg_L", 1), ("Leg_R", -1)):
        x0 = s * P["foot_x"]
        top = pose(P)(np.array([x0 * 0.8, P["foot_y"] + 0.012, zp + rp + 0.055]))
        ankle = np.array([x0, P["foot_y"], zp + rp + P["toe_r"] + 0.010])
        tars = tube(catmull([top, (top + ankle) / 2 + np.array([0, -0.004, 0]), ankle], 4), np.linspace(P["tarsus_r"] * 1.15, P["tarsus_r"], 9), segs=14)
        # the feathered thigh over the top of the leg, sunk into the belly
        th_c = top + np.array([0, 0.004, 0.002])
        thigh = tube(catmull([top + np.array([0, -0.002, -0.028]), th_c, th_c + np.array([0, 0.010, 0.050])], 5),
                     [P["tarsus_r"] * f for f in (1.0, 1.7, 2.3, 2.7, 2.9, 3.0, 3.0, 2.8, 2.4, 1.8, 0.6)], segs=18)
        parts = [tars, thigh]
        # toes: (sideways offset, start angle, end angle); angle 0 = top of the perch, + = front
        toes = [(-s * P["toe_spread"], 8, P["toe_front"]), (s * P["toe_spread"], 8, P["toe_front"] - 6),
                (-s * P["toe_spread"] * 0.8, -8, P["toe_back"]), (s * P["toe_spread"] * 1.1, -8, P["toe_back"] + 8)]
        for dx, a0, a1 in toes:
            n = 22
            path, rad = [], []
            for i in range(n):
                q = i / (n - 1)
                a = math.radians(a0 + (a1 - a0) * q)
                rt = P["toe_r"] * (1 - 0.30 * q) * (1 + 0.08 * math.cos(q * 3 * 2 * math.pi) ** 2)
                rr = rp + rt + 0.0002
                path.append((x0 + dx * (0.2 + 1.4 * q), -rr * math.sin(a), zp + rr * math.cos(a)))   # the pair splays apart
                rad.append(rt)
            # from the ankle down onto the perch
            start = [ankle, (ankle + np.array(path[0])) / 2]
            full = np.array(start + path)
            rad = [P["toe_r"] * 1.1, P["toe_r"]] + rad
            parts.append(tube(full, rad, segs=10))
            # claw: carries on round the perch, curling in and narrowing to a point
            n = 10
            a_end = a1 + (32 if a1 > 0 else -32)
            cpath, crad = [], []
            r_last = rad[-1]
            for i in range(n):
                q = i / (n - 1)
                a = math.radians(a1 + (a_end - a1) * q)
                rc = r_last * (1 - q) ** 0.8 + 0.0006
                rr = rp + max(rc, 0.0008) + 0.0004 + 0.003 * math.sin(math.pi * q * 0.9)
                cpath.append((x0 + dx * 1.6, -rr * math.sin(a), zp + rr * math.cos(a)))
                crad.append(rc)
            parts.append(tube(cpath, crad, segs=8))
        out[name] = join(*parts)
    return out


# ----------------------------------------------------------------------------- the whole bird

def load_shape(path=SHAPE):
    return json.load(open(path))


def build(P=P, shape=None):
    """All parts as {name: (verts (n, 3), faces)} in the bird frame, eye units."""
    shape = shape or load_shape()
    parts = stand(P)
    _, frames = body_rings(P, shape)
    rings, _ = body_rings(P, shape, sub=6, nang=64)
    parts["Body"] = loft(rings)
    parts["Head"] = head(P)
    up, lo = beak(P)
    parts["Beak_upper"], parts["Beak_lower"] = up, lo
    parts.update(eyes(P))
    for name, s in (("Wing_L", 1), ("Wing_R", -1)):
        parts[name] = wing(P, frames, s)
    parts["Tail"] = tail(P)
    move = pose(P)
    for k in list(parts):
        if k not in ("Stand", "Perch"):
            parts[k] = (move(parts[k][0]), parts[k][1])
    frames = [(move(f[0]),) + tuple(f[1:]) for f in frames]
    parts.update(legs(P))
    return parts, frames


def spine_length(P, frames):
    """Beak tip to tail tip along the spine, eye units."""
    _, ridge_tip = beak_tip(P)
    hc = np.array(P["head_c"])
    body = np.array([f[0] for f in frames])
    path = [ridge_tip, hc] + list(body[2:-3]) + [np.array(P["tail_tip"])]
    return float(sum(np.linalg.norm(np.diff(np.array(path), axis=0), axis=1))), path


def beak_tip(P):
    c = np.array(P["head_c"])
    f, l, u = head_frame(P)
    cf, cu = P["beak_c"]
    a1 = math.radians(P["beak_a1"])
    R = P["beak_R"] * 0.9
    return None, c + (cf + R * math.cos(a1)) * f + (cu + R * math.sin(a1)) * u


# ----------------------------------------------------------------------------- into Blender

GROWN = [("Head", "Body"), ("Beak_upper", "Head"), ("Beak_lower", "Head"), ("Beak_lower", "Beak_upper"),
         ("Eye_L", "Head"), ("Eye_R", "Head"), ("Wing_L", "Body"), ("Wing_R", "Body"),
         ("Tail", "Body"), ("Leg_L", "Body"), ("Leg_R", "Body"), ("Stand", "Perch")]


def to_blender(parts, scale, scene=None, remesh=True):
    """Make Blender objects in metres, Z up: bird x -> X, bird y -> Y (back), z -> Z. Head and
    body become one smooth object ('Bird') by a voxel remesh; the stand and perch one ('Stand')."""
    import bmesh
    import bpy
    scene = scene or bpy.context.scene
    obs = {}
    for name, (V, F) in parts.items():
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in np.asarray(V) * scale], [], [tuple(f) for f in F])
        me.validate()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        obs[name] = ob
        for p in me.polygons:
            p.use_smooth = True
    if remesh:
        obs["Bird"] = _merge_remesh(scene, [obs.pop("Head"), obs.pop("Body")], "Bird", voxel=0.0016, smooth=30,
                                    decimate=0.35)
        obs["Stand"] = _merge_remesh(scene, [obs.pop("Stand"), obs.pop("Perch")], "Stand", voxel=None, smooth=0)
    return obs


def _merge_remesh(scene, objs, name, voxel, smooth, factor=0.5, decimate=None):
    """Join objects into one; with voxel, remesh them into one closed skin, smooth and thin it."""
    import bpy
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    import bmesh
    bm = bmesh.new()
    for o in objs:
        bm.from_mesh(o.data)
    bm.to_mesh(me)
    bm.free()
    for o in objs:
        bpy.data.objects.remove(o)
    if voxel is None:
        for p in me.polygons:
            p.use_smooth = True
        return ob
    m = ob.modifiers.new("remesh", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = voxel
    m.adaptivity = 0.0
    m.use_smooth_shade = True
    if smooth:
        s = ob.modifiers.new("smooth", "SMOOTH")
        s.factor = factor
        s.iterations = smooth
    if decimate:
        d = ob.modifiers.new("thin", "DECIMATE")
        d.ratio = decimate
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    old = ob.data
    ob.data = new
    new.name = name
    bpy.data.meshes.remove(old)
    for p in new.polygons:
        p.use_smooth = True
    return ob
