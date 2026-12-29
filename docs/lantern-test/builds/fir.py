"""Builds one old tubular oil lantern from nothing and saves model.blend next to this file.
   python build.py            (Blender 5.3 as a Python module, numpy, scipy)
All shapes are worked out in millimetres and scaled to metres at the end. Front is -Y, standing on z = 0."""
import os, sys, math, time
import numpy as np
import bpy
from mathutils import Vector, noise as mnoise
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__))
rng = np.random.default_rng(11)
PI = math.pi; T0 = time.time()
A = lambda *p: np.array(p, float)

# ------------------------------------------------------------------ small geometry tools
def fillet(pts, rad, step=.6):
    """polyline (2D or 3D) with rounded corners, sampled about every `step` mm"""
    pts = [np.array(p, float) for p in pts]
    if np.isscalar(rad): rad = [rad] * len(pts)
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        p = pts[i]; a = pts[i - 1] - p; b = pts[i + 1] - p; la, lb = np.linalg.norm(a), np.linalg.norm(b); a /= la; b /= lb
        ang = math.acos(np.clip(np.dot(a, b), -1, 1)); turn = PI - ang
        if turn < 1e-3 or rad[i] <= 0: out.append(p); continue
        t = min(rad[i] * math.tan(turn / 2), la * .49, lb * .49); r = t / math.tan(turn / 2)
        bis = (a + b) / np.linalg.norm(a + b); c = p + bis * (r / math.sin(ang / 2)); s = p + a * t - c; e = p + b * t - c
        n = max(3, int(r * turn / step) + 1)
        for k in range(n + 1):
            f = k / n; out.append(c + (math.sin((1 - f) * turn) * s + math.sin(f * turn) * e) / math.sin(turn))
    out.append(pts[-1])
    res = [out[0]]
    for q in out[1:]:
        p = res[-1]; d = np.linalg.norm(q - p)
        if d < step * .22: continue
        n = max(1, int(math.ceil(d / step)))
        for k in range(1, n + 1): res.append(p + (q - p) * k / n)
    return np.array(res)

def smooth_path(ctrl, step=.8, closed=False):
    """Catmull-Rom through control points"""
    P = np.array(ctrl, float); n = len(P); out = []
    for i in range(n if closed else n - 1):
        if closed: a, b, c, d = P[(i - 1) % n], P[i], P[(i + 1) % n], P[(i + 2) % n]
        else: a, b, c, d = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, n - 1)]
        m = max(2, int(np.linalg.norm(c - b) / step) + 1)
        for k in range(m):
            t = k / m; out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    if not closed: out.append(P[-1])
    return np.array(out)

PARTS = []   # (name, verts, faces, material, extra attributes)
def add(name, V, F, mat, bend=1.0, **attr):
    PARTS.append(dict(name=name, V=np.array(V, float), F=F, mat=mat, bend=bend, attr=attr)); return PARTS[-1]

def grid_faces(n, m, wrap_n, wrap_m):
    i, j = np.meshgrid(np.arange(n if wrap_n else n - 1), np.arange(m if wrap_m else m - 1), indexing='ij'); i, j = i.ravel(), j.ravel()
    i2, j2 = (i + 1) % n, (j + 1) % m
    return np.stack([i * m + j, i2 * m + j, i2 * m + j2, i * m + j2], 1)

def lathe(name, prof, mat, seg=320, closed=False, mod=None, xf=None, **k):
    """turn a (r, z) profile; mod(theta, r, z) -> (r, z) lets one press ribs and knurls into it"""
    prof = np.array(prof, float); prof[:, 0] = np.maximum(prof[:, 0], 1e-3)
    th = np.arange(seg) / seg * 2 * PI
    R, Th = np.meshgrid(prof[:, 0], th, indexing='ij'); Z = np.repeat(prof[:, 1:2], seg, 1)
    if mod: R, Z = mod(Th, R, Z)
    V = np.stack([R * np.cos(Th), R * np.sin(Th), Z], -1).reshape(-1, 3)
    if xf is not None: V = xf(V)
    F = grid_faces(len(prof), seg, closed, True)[:, ::-1]
    return add(name, V, F, mat, **k)

def sheet(center, t):
    """closed outline of a metal sheet of thickness t that follows the line `center`"""
    c = np.array(center); d = np.gradient(c, axis=0); d /= np.linalg.norm(d, axis=1)[:, None]; n = np.stack([d[:, 1], -d[:, 0]], 1); h = t / 2
    a = c + n * h; b = c - n * h
    def cap(p, d0, n0): return [p + h * (math.cos(w) * n0 + math.sin(w) * d0) for w in np.linspace(0, PI, 7)[1:-1]]
    return np.array(list(a) + cap(c[-1], d[-1], n[-1]) + list(b[::-1]) + cap(c[0], -d[0], -n[0]))[::-1]

def sweep(name, path, sec, mat, U=None, closed=False, caps=True, **k):
    """sec: (M,2) outline or function(i, s, path) -> (M,2); U: direction of the first section axis per point"""
    P = np.array(path, float); n = len(P)
    T = (np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]; s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    if U is None:
        u = np.cross(T[0], A(.3, .5, .81)); u /= np.linalg.norm(u); Us = [u]
        for i in range(1, n): u = Us[-1] - T[i] * np.dot(Us[-1], T[i]); Us.append(u / np.linalg.norm(u))
        Us = np.array(Us)
        if closed:   # spread the leftover twist
            e = Us[-1] - T[0] * np.dot(Us[-1], T[0]); e /= np.linalg.norm(e); tw = math.atan2(np.dot(np.cross(e, Us[0]), T[0]), np.dot(e, Us[0]))
            for i in range(n): w = tw * i / n; Us[i] = Us[i] * math.cos(w) + np.cross(T[i], Us[i]) * math.sin(w)
    else:
        Us = np.array(U, float) if np.ndim(U) == 2 else np.repeat(np.array(U, float)[None], n, 0)
        Us = Us - T * (Us * T).sum(1)[:, None]; Us /= np.linalg.norm(Us, axis=1)[:, None]
    W = np.cross(T, Us); V = []
    for i in range(n):
        q = sec(i, s, P) if callable(sec) else sec
        V.append(P[i] + q[:, :1] * Us[i] + q[:, 1:2] * W[i])
    m = len(V[0]); V = np.concatenate(V); F = grid_faces(n, m, closed, True).tolist()
    F = [f for f in F]
    if caps and not closed: F.append(list(range(m))[::-1]); F.append([(n - 1) * m + j for j in range(m)])
    F = [f[::-1] for f in F] if False else F
    return add(name, V, F, mat, **k)

def circ(r, m=14): w = np.arange(m) / m * 2 * PI; return np.stack([r * np.cos(w), r * np.sin(w)], 1)
def wire(name, path, r, mat='wire', m=14, closed=False, **k):
    P = np.array(path, float)
    def sec(i, s, _):   # rounded cut ends
        e = r if closed else min(s[i], s[-1] - s[i]); f = 1 if e >= r else math.sqrt(max(.0, 1 - (1 - e / r) ** 2)) * .75 + .25
        return circ(r * f, m)
    return sweep(name, P, sec, mat, closed=closed, **k)

def perforated(name, cells, fmap, t, mat, K=36, **k):
    """cells: (u, v, half-u, half-v, hole radius, mm per u, mm per v); fmap(u, v, w) -> xyz, w across the thickness. Real holes."""
    V, F = [], []
    ang = np.arange(K) / K * 2 * PI + PI / K
    for (uc, vc, hu, hv, rh, mu, mv) in cells:
        cx, sx = np.cos(ang), np.sin(ang); a, b = hu * mu, hv * mv
        k_ = np.minimum(a / np.maximum(abs(cx), 1e-9), b / np.maximum(abs(sx), 1e-9)); sq = np.stack([cx * k_, sx * k_], 1)
        for q in ((1, 1), (1, -1), (-1, 1), (-1, -1)):   # put real corners in
            i = np.argmin(((sq - A(q[0] * a, q[1] * b)) ** 2).sum(1)); sq[i] = (q[0] * a, q[1] * b)
        ho = np.stack([cx, sx], 1) * rh; base = len(V); bev = min(.25 * t, .18)
        rings = [(sq, t / 2), (sq * .5 + ho * 1.0 * .5, t / 2), (ho * (1 + bev / rh * 1.0), t / 2), (ho, t / 2 - bev), (ho, -t / 2 + bev), (ho * (1 + bev / rh), -t / 2), (sq * .5 + ho * .5, -t / 2), (sq, -t / 2)]
        for q, w in rings:
            for p in q: V.append(fmap(uc + p[0] / mu, vc + p[1] / mv, w))
        for i in range(len(rings) - 1):
            for j in range(K): j2 = (j + 1) % K; F.append([base + i * K + j, base + i * K + j2, base + (i + 1) * K + j2, base + (i + 1) * K + j])
    return add(name, V, F, mat, **k)

def frame(o, z, x=(1, 0, 0)):
    """local mm -> world: local z along `z`, origin `o`"""
    z = A(*z) / np.linalg.norm(z); x = A(*x); x = x - z * np.dot(x, z); x /= np.linalg.norm(x); y = np.cross(z, x); M = np.stack([x, y, z]); o = A(*o)
    return lambda V: np.asarray(V) @ M + o
def az(deg, r, z): a = math.radians(deg); return A(r * math.sin(a), -r * math.cos(a), z)     # 0 = front, + = to the right
def ss(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

# ------------------------------------------------------------------ the tank
tank = fillet([(0, 5), (56, 5), (61, .7), (66.5, 0), (69.6, 1.2), (69.6, 5.2), (67.2, 6.6), (66.6, 12), (66.6, 15.4), (68.2, 17.4), (66.6, 19.4), (66.4, 35.0), (66.8, 36.2), (69.4, 37.2), (69.6, 41.2), (67.4, 42.8), (64.5, 43.2), (58, 47.2), (46, 51.6), (36, 53.6), (20, 54.4), (0, 54.6)],
              [0, 5, 5, 1.4, 1.6, 1.6, 1.0, 3, 1.4, 2.6, 1.4, 1, 1, 1.4, 1.4, 1.4, 2.5, 14, 22, 12, 0, 0], .55)
lathe('tank', tank, 'paint', seg=400)
top = tank[np.argmax(tank[:, 1] > 41):]; top = top[np.argsort(top[:, 0])]
tank_z = lambda r: float(np.interp(r, top[:, 0], top[:, 1]))
# lower air chamber on the tank: the tubes blow into it, the burner sits in it
lathe('air_chamber', sheet(fillet([(35.6, 52.2), (34.4, 53.6), (34.2, 62.4), (31.5, 65.6), (25, 66.4), (24, 67.6), (23.6, 69)], [0, 1.2, 3.2, 3.2, 1.2, 1, 0], .45), .7), 'paint', closed=True)

# ------------------------------------------------------------------ the two air tubes
def tube_section(i, s, P, bends, wob):
    w = np.arange(72) / 72 * 2 * PI; c, n = np.cos(w), np.sin(w); a, b, e = 6.0, 9.4, 2.35
    x = a * np.sign(c) * abs(c) ** (2 / e); y = b * np.sign(n) * abs(n) ** (2 / e)
    k = np.ones_like(x)
    # a pressed groove down the outside, a folded seam down the inside
    fade = ss(4, 16, s[i]) * ss(4, 16, s[-1] - s[i])
    x = x - np.where(c > 0, 1, 0) * fade * 1.15 * np.exp(-(y / 2.1) ** 2)
    x = x - np.where(c < 0, 1, 0) * (.95 * ss(-1.9, -1.4, y - .6) * (1 - ss(1.6, 2.1, y - .6)))
    # crimped folds inside the two bends
    for (s0, s1) in bends:
        m = ss(s0 - 1, s0 + 5, s[i]) * (1 - ss(s1 - 5, s1 + 1, s[i]))
        if m > 0: g = abs(math.sin(PI * (s[i] - s0) / 4.3)) ** .7; x = x + m * (.95 * (g - .55)) * ss(-.15, -.75, c); y = y * (1 + m * .035 * (g - .5))
    f = max(0, 1 - min(s[i], s[-1] - s[i]) / 2.6); flare = 1.25 * f * f     # solder collar where it meets the chambers
    q = np.stack([x, y], 1); q *= (1 + flare / np.linalg.norm(q, axis=1))[:, None]
    return q
for sx, nm in ((1, 'right'), (-1, 'left')):
    lo_x, hi_x = (75.6, 72.4) if sx > 0 else (75.2, 72.9)
    pts = [(sx * 33.4, .0, 59.6), (sx * lo_x, 0, 58.6), (sx * hi_x, 0, 238.5), (sx * 38, 0, 238.5)]
    path = fillet(pts, [0, 25, 27, 0], .62)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]); T = np.gradient(path, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]
    cur = np.linalg.norm(np.gradient(T, axis=0), axis=1) > .012; idx = np.where(cur)[0]; cut = np.argmax(np.diff(idx)); bends = [(s[idx[0]], s[idx[cut]]), (s[idx[cut + 1]], s[idx[-1]])]
    U = np.cross(T, A(0, 1, 0)) * 1.0; U = U if np.dot(U[len(U) // 2], A(sx, 0, 0)) > 0 else -U
    sweep('tube_' + nm, path, lambda i, s, P, b=bends: tube_section(i, s, P, b, 0), 'paint', U=U)
    # clip that holds the tube down on the tank
    xs, zf = sx * 47.5, tank_z(49.6) + .5; sad = fillet([(xs, -16, zf - .3), (xs, -10.6, zf), (xs, -10.4, 66.2), (xs, 10.4, 66.2), (xs, 10.6, zf), (xs, 16, zf - .3)], [0, 1.2, 6.0, 6.0, 1.2, 0], .4)
    for sy in (-13.6, 13.6): lathe(f'clip_rivet_{nm}_{sy}', fillet([(0, 1.3), (1.2, 1.1), (1.9, .2), (1.9, -.6)], .5, .2), 'paint', seg=40, xf=frame((xs, sy, zf + .3), (0, 0, 1)))
    def strap(i, s, P, w=3.6, t=.45): a = np.linspace(-1, 1, 9); r = [(w * q, t) for q in a] + [(w + .35, 0)] + [(w * q, -t) for q in a[::-1]] + [(-w - .35, 0)]; return np.array(r)
    sweep('clip_' + nm, sad, strap, 'paint', U=(1, 0, 0))

# ------------------------------------------------------------------ top: air dish, chimney, hood
lathe('air_dish', sheet(fillet([(20.5, 226.6), (33, 227.4), (39.2, 230.4), (40.2, 236.6), (42.6, 237.6), (42.9, 239.8), (40.6, 241), (38.6, 243.6), (29, 248.2), (25.2, 249.2), (24.4, 251), (24.3, 253)], [0, 5, 4, 1.2, 1, 1, 1.4, 5, 5, 1.6, 1.4, 0], .5), .7), 'paint', closed=True)
R = 24.0; n = 13
perforated('chimney', [((i + .5) / n * 2 * PI, 260.4, PI / n, 7.8, 4.3, R, 1) for i in range(n)], lambda u, v, w: A((R + w) * math.cos(u), (R + w) * math.sin(u), v), .7, 'paint', K=60)
lathe('chimney_top', sheet(fillet([(24, 268.2), (24, 283), (22, 286)], 1.5, .8), .7), 'paint', closed=True, seg=200)
hood_c = fillet([(0, 296.4), (6.5, 296.2), (9.2, 294.8), (10.2, 292.4), (12.5, 291.2), (22, 288.8), (24.6, 289.3), (27.2, 287.4), (40, 281.2), (49.5, 273.4), (52.3, 269.2), (53.4, 267.6), (52.4, 266.2), (51.0, 266.9), (51.0, 268.2)], [0, 6, 2.2, 1.6, 2.2, 3, 1.6, 2.4, 26, 14, 1.2, .8, .9, .6, 0], .5)
def hood_ribs(Th, R_, Z): m = ss(29, 33, R_) * (1 - ss(45, 49, R_)); return R_, Z + .55 * m * (np.exp(-(np.sin(Th * 6) / .16) ** 2))
lathe('hood', sheet(hood_c, .7), 'paint', closed=True, seg=420, mod=hood_ribs)
# bell that holds the globe down, with its spring
bell = fillet([(20.4, 224), (20.4, 209), (22.5, 206.4)], [0, 2.5, 0], .5)
lathe('bell_neck', sheet(bell, .6), 'bare', closed=True, seg=200)
nb = 18; sl = (206.4 - 201.6) / (31.0 - 22.5)
perforated('bell_holes', [((i + .5) / nb * 2 * PI, 26.75, PI / nb, 4.25, 2.0, 26.75, 1.1) for i in range(nb)], lambda u, v, w: A((v + w * .5) * math.cos(u), (v + w * .5) * math.sin(u), 206.4 - (v - 22.5) * sl + w * .87), .6, 'bare', K=40)
lathe('bell_skirt', sheet(fillet([(31.0, 201.6), (34.6, 199.6), (35.4, 194), (36.4, 192.6), (37.6, 193.4)], [0, 2.4, 1.4, .8, 0], .45), .6), 'bare', closed=True)
t = np.linspace(0, 1, 420); turns = 3.6; w = t * turns * 2 * PI + .7; z = 207.4 + 18.2 * np.clip((t * turns - .55) / (turns - 1.1), 0, 1) + .9
wire('spring', np.stack([(22.6 + 2.2 * (1 - t)) * np.cos(w), (22.6 + 2.2 * (1 - t)) * np.sin(w), z], 1), .72, 'wire', m=10)

# ------------------------------------------------------------------ globe plate, burner
def plate_map(u, v, w): return A(v * math.cos(u), v * math.sin(u), 79.4 + w)
cells = [((i + .5) / 30 * 2 * PI, 23.0, PI / 30, 1.9, 1.25, 23, 1) for i in range(30)] + [(i / 38 * 2 * PI, 27.0, PI / 38, 2.1, 1.35, 27, 1) for i in range(38)]
perforated('globe_plate_holes', cells, plate_map, .7, 'bare', K=24)
lathe('globe_plate_rim', sheet(fillet([(29.1, 79.4), (32.8, 79.4), (34, 81.6), (35.4, 81.8), (36.4, 79.6), (39.2, 79.3), (40.4, 81), (40.5, 83.6)], [0, .8, 1, .9, .9, 1.2, 1, 0], .4), .7), 'bare', closed=True)
lathe('globe_plate_in', sheet(fillet([(21.1, 79.4), (20.0, 79.5), (19.8, 77.0)], .6, .4), .7), 'brass', closed=True, seg=200)
kn = lambda c, a, z0, z1, r0: (lambda Th, R_, Z: (R_ + a * np.where((Z > z0) & (Z < z1) & (R_ > r0), np.cos(Th * c), 0), Z))
lathe('burner_ring', fillet([(18, 66.0), (22.4, 66.2), (23.2, 67.2), (23.2, 70.4), (22.2, 71.2), (19.4, 71.4), (19, 72)], .8, .4), 'brass', seg=480, mod=kn(60, .3, 67, 70.6, 22.6))
perforated('burner_gallery', [((i + .5 * (j % 2)) / 34 * 2 * PI, 73.0 + 2.5 * j, PI / 34, 1.25, .85, 19, 1) for i in range(34) for j in range(3)], lambda u, v, w: A((19 + w) * math.cos(u), (19 + w) * math.sin(u), v), .5, 'brass', K=20)
# the cone: round below, a slot for the flat flame on top
def cone():
    prof = fillet([(19.3, 78.6), (19.4, 81.6), (18.2, 82.4), (17.55, 86.0), (13.5, 92.6), (8.5, 96.0), (7.6, 97.0)], [0, .8, .8, 3, 8, 2, 0], .5)
    m = 160; th = np.arange(m) / m * 2 * PI; loops = []
    def loop(r, z, inset):
        f = ss(17.5, 8.0, r); hx, hy = 10.0 - inset, 3.4 - inset; cx = np.cos(th); sy = np.sin(th)
        sx_ = np.sign(cx) * (hx - hy) * ss(0, .35, abs(cx)) + hy * cx; sy_ = hy * sy
        extra = (r - 7.6) * (1 - f * .6)
        x = (1 - f) * r * cx + f * (sx_ + extra * cx); y = (1 - f) * r * sy + f * (sy_ + extra * sy)
        return np.stack([x, y, np.full(m, z)], 1)
    up_, dn = [q for q in prof if q[1] >= 86.0], [q for q in prof if q[1] <= 82.7] + [A(18.146, 82.7)]
    for r, z in up_: loops.append(loop(r, z, 0))
    r, z = prof[-1]; loops += [loop(r, z + .3, .25), loop(r, z + .2, .6), loop(r, z - .5, .7)]
    for r, z in up_[::-1]: loops.append(loop(r, z - .3, .6))
    low = [loop(r, z, 0) for r, z in dn] + [loop(r - .6, z, 0) for r, z in dn[::-1]]
    return [(np.concatenate(q), grid_faces(len(q), m, True, True)[:, ::-1]) for q in (loops, low)]
for nm, (V, F) in zip(('burner_cone', 'burner_cone_foot'), cone()): add(nm, V, F, 'brass_hot')
perforated('burner_cone_holes', [((i + .5) / 26 * 2 * PI, 84.37, PI / 26, 1.68, 1.05, 17.85, 1) for i in range(26)], lambda u, v, w: A((18.2 - (v - 82.4) * .1806 - .3 + w) * math.cos(u), (18.2 - (v - 82.4) * .1806 - .3 + w) * math.sin(u), v), .6, 'brass_hot', K=28)
def stadium(hx, hy, m=40):
    w = np.arange(m) / m * 2 * PI; return np.stack([np.sign(np.cos(w)) * (hx - hy) * ss(0, .3, abs(np.cos(w))) + hy * np.cos(w), hy * np.sin(w)], 1)
sweep('wick_tube', [(0, 0, z) for z in np.arange(68, 94.6, 1)], stadium(8.6, 1.9), 'brass_hot', U=(1, 0, 0), caps=False)
wk = [(0, 0, z) for z in np.arange(80, 96.1, .5)]
def wick_sec(i, s, P): f = 1 - .35 * ss(14.6, 16.1, s[i]); q = stadium(7.8, 1.45, 90); q[:, 1] *= f * (1 + .10 * np.sin(q[:, 0] * 5.5)); return q
sweep('wick', wk, wick_sec, 'wick', U=(1, 0, 0))
# wick wheel: shaft and knob
KA = -27.0; a0 = az(KA, 17, 74.2); a1 = az(KA, 56.5, 73.4); ax = a1 - a0
wire('knob_shaft', fillet([a0, (a0 + a1) / 2 + A(0, 0, .15), a1], 0, .8), 1.25, 'brass')
lathe('shaft_gland', fillet([(0, 0), (3.4, 0), (3.6, .6), (3.6, 3.4), (2.6, 4.4), (1.3, 4.6)], .5, .3), 'brass', seg=64, xf=frame(az(KA, 18.4, 74.2), ax))
kp = fillet([(0, 2.6), (2.0, 2.6), (2.5, 1.7), (4.4, 1.2), (6.2, 1.5), (7.0, 2.6), (8.3, 2.7), (9.0, 2.0), (9.0, -.4), (8.4, -1.2), (6.8, -.9), (3, -.5), (2.6, -2.6), (1.3, -2.8)], [0, .6, .8, 2, .8, .6, .7, .6, .6, .6, 1, 1, .5, 0], .3)
lathe('knob', kp, 'brass', seg=512, mod=kn(64, .17, -9, 9, 8.3), xf=frame(a1 + ax / np.linalg.norm(ax) * .6, ax, (.2, .3, 1)))

# ------------------------------------------------------------------ the glass
gl_o = smooth_path([(31.6, 81.0), (32.2, 84.5), (35.6, 92), (42.4, 107), (46.0, 124), (45.6, 140), (41.0, 160), (35.0, 178), (31.8, 189), (31.4, 194.5), (31.6, 198.0)], .9)
d = np.gradient(gl_o, axis=0); d /= np.linalg.norm(d, axis=1)[:, None]; nn = np.stack([d[:, 1], -d[:, 0]], 1)
globe_r = lambda z: float(np.interp(z, gl_o[:, 1], gl_o[:, 0]))
gt = 1.9; gi = gl_o - nn * gt
lip = lambda p, d0, n0: [p - n0 * gt / 2 + gt / 2 * (math.cos(w) * n0 + math.sin(w) * d0) for w in np.linspace(0, PI, 9)[1:-1]]
outline = np.array(list(gl_o) + lip(gl_o[-1], d[-1], nn[-1]) + list(gi[::-1]) + lip(gi[0] + 0 * d[0], -d[0], -nn[0])[0:0] + [gi[0] - d[0] * .55 + nn[0] * .3, gi[0] - d[0] * .95 + nn[0] * .95, gl_o[0] - d[0] * .55 - nn[0] * .3])
seg = 256; inner = np.repeat(((np.arange(len(outline)) >= len(gl_o) + 3) & (np.arange(len(outline)) < len(gl_o) + 7 + len(gi))).astype(float), seg)
def glass_mod(Th, R_, Z):   # blown glass is never quite round
    q = .16 * np.sin(2 * Th + .7 + Z * .02) + .10 * np.sin(3 * Th - Z * .05) + .07 * np.sin(5 * Th + Z * .11) + .05 * np.sin(Z * .32 + 2 * np.sin(Th)); return R_ + q, Z
lathe('globe', outline, 'glass', seg=seg, closed=True, mod=glass_mod, bend=0, inner=inner)

# ------------------------------------------------------------------ guard wires
def belt(z, off):
    pts = [(math.cos(w) * (globe_r(z) + off), math.sin(w) * (globe_r(z) + off)) for w in np.linspace(0, 2 * PI, 200, False)]
    xc = np.interp(z, [58.6, 238.5], [75.4, 72.6])
    for sx in (1, -1): pts += [(sx * (xc + (6.6 + .2) * math.copysign(abs(math.cos(w)) ** .85, math.cos(w))), (9.4 + 1.5) * math.copysign(abs(math.sin(w)) ** .85, math.sin(w))) for w in np.linspace(0, 2 * PI, 60, False)]
    from scipy.spatial import ConvexHull
    pts = np.array(pts); h = pts[ConvexHull(pts).vertices]; h = np.vstack([h, h[:1]]); L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(h, axis=0), axis=1))])
    q = np.arange(0, L[-1], .8); c = np.stack([np.interp(q, L, h[:, 0]), np.interp(q, L, h[:, 1])], 1)
    from scipy.ndimage import gaussian_filter1d
    c = gaussian_filter1d(c, 2.2, axis=0, mode='wrap'); th = np.arctan2(c[:, 1], c[:, 0])
    return np.column_stack([c, z + .9 * np.sin(th + 1.1) + .5 * np.sin(3 * th)])
wire('guard_belt', belt(107.2, 5.6), 1.15, closed=True)
top_ring = np.array([(38.6 * math.cos(w), 38.6 * math.sin(w), 178.6 + .5 * math.sin(2 * w + 1)) for w in np.linspace(0, 2 * PI, 300, False)])
wire('guard_ring', top_ring, 1.0, closed=True)
for back in (0, 1):
    for k_, sgn in enumerate((1, -1)):
        pts = []
        for t in np.linspace(0, 1, 150):
            zz = 82.6 + (180.4 - 82.6) * t; a = sgn * (-62 + 124 * (t + .035 * math.sin(2 * PI * t))) + back * 180 + 1.5 * back
            r = globe_r(zz) + 2.4; r = max(r, 40.0 - 26 * t * 1.0) if t < .25 else r
            r += (2.3 if k_ else 0) * math.exp(-((t - .5) / .055) ** 2); r += (38.6 + 1.9 - r) * ss(.93, .985, t); r = max(r, 41.8) if t < .02 else r
            pts.append(az(a, r, zz))
        e = pts[-1]; er = e[:2] / np.linalg.norm(e[:2])   # hook over the ring
        for w in np.linspace(.3, PI * 1.25, 12): pts.append(A(*(er * (38.6 + 2.0 * math.cos(w))), 178.7 + 2.1 * math.sin(w) + 0))
        b = pts[0]; br = b[:2] / np.linalg.norm(b[:2])     # and round the lip of the plate
        pre = [A(*(br * r), z) for r, z in ((38.2, 78.0), (39.6, 77.7), (41.2, 78.2), (41.9, 80.0))]
        wire(f'guard_{back}{k_}', smooth_path(np.array(pre + pts[2:]), .8), .95)

# ------------------------------------------------------------------ the lever that lifts the globe (right tube)
piv = A(74.8, -11.2, 96)
lev = smooth_path([(42.5, -11.6, 83.2), (50, -11.7, 87.2), (62, -11.7, 93.2), (74.8, -11.7, 96), (84, -11.7, 90.5), (88.6, -11.8, 80), (89.6, -12.3, 71.5), (90.0, -14.6, 67.0), (90.2, -19.5, 65.6), (90.3, -24.0, 66.6)], .6)
ls = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(lev, axis=0), axis=1))]); T = np.gradient(lev, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]
Yax = np.zeros_like(lev); Yax[:] = (0, -1, 0); n_ = Yax - T * (Yax * T).sum(1)[:, None]
for i in range(len(lev)):   # carry the flat face round the thumb bend
    if np.linalg.norm(n_[i]) < .7: n_[i] = np.cross(T[i], A(1, 0, .0))
    n_[i] /= np.linalg.norm(n_[i])
Wd = np.cross(n_, T)
for i in range(1, len(Wd)):
    if np.dot(Wd[i], Wd[i - 1]) < 0: Wd[i] = -Wd[i]
def lever_sec(i, s, P):
    x = s[i]; dp = np.linalg.norm(P[i] - piv); L = s[-1]; w = 3.3 + 3.6 * math.exp(-(dp / 7.5) ** 2) + 2.6 * ss(L - 17, L - 6, x)
    w *= math.sqrt(max(.02, 1 - (1 - min(1, x / 3.3)) ** 2)) * math.sqrt(max(.02, 1 - (1 - min(1, (L - x) / 5.5)) ** 2)); t = .62
    a = np.linspace(-1, 1, 21); bead = .55 * np.exp(-((a) / .28) ** 2) * ss(8, 16, dp) * ss(3, 10, L - x)
    return np.array([(w * q, t + b) for q, b in zip(a, bead)] + [(w + .5, .3), (w + .5, -.3)] + [(w * q, -t + b * .8) for q, b in zip(a[::-1], bead[::-1])] + [(-w - .5, -.3), (-w - .5, .3)])
sweep('lever', lev, lever_sec, 'wire', U=Wd)
rv = fillet([(0, 3.3), (2.2, 3.0), (3.6, 1.5), (3.7, .9), (5.2, .8), (5.3, 0), (5.2, -2.6)], [0, 2, .8, .3, .4, .2, 0], .25)
lathe('lever_rivet', rv, 'bare', seg=64, xf=frame(piv + A(0, -1.0, 0), (0, -1, 0)))
wire('lever_link', smooth_path([(47.5, -13.2, 86.6), (46.6, -13.4, 84.4), (44.5, -11.6, 81.6), (41, -9.5, 80.2), (38.6, -9.0, 80.6), (38.4, -9.0, 82.8), (40.6, -9.6, 84.6), (44, -10.2, 85.6), (47.3, -10.4, 86.6), (47.6, -13.0, 86.7)], .5), .85)
# guides of the globe plate: a wire round the left tube, a half one behind the right tube
U_ = fillet([(-38.6, -5.4, 80.6), (-55, -6.0, 80.8), (-64.5, -11.8, 81), (-83.4, -11.8, 81), (-83.4, 11.8, 81), (-64.5, 11.8, 81), (-55, 6.0, 80.8), (-38.6, 5.4, 80.6)], [0, 6, 5, 7, 7, 5, 6, 0], .5); wire('plate_guide_left', U_, 1.05)
wire('plate_guide_right', fillet([(38.6, 5.4, 80.6), (55, 6.0, 80.8), (64.5, 11.8, 81), (83.2, 11.8, 81), (83.2, 2.5, 81)], [0, 6, 5, 7, 0], .5), 1.05)

# ------------------------------------------------------------------ handle
bz = 208.0
for sx in (1, -1):
    x0 = 73.0 + 5.2; f = frame((sx * x0, 0, bz), (sx, 0, 0), (0, 0, 1))
    lathe(f'ear_{sx}', fillet([(0, 0), (6.4, 0), (6.5, 1.0), (5.6, 2.0), (2.3, 2.4), (2.2, 6.6), (3.7, 6.7), (3.7, 7.4), (2.4, 8.7), (0, 9.1)], [0, .5, .5, .8, .6, .2, .3, .5, 1.6, 0], .25), 'bare', seg=72, xf=f)
def eye(sx, x):   # wire turned round the stud
    return [A(sx * x + sx * .9 * (1 - w / (2 * PI)), 3.7 * math.sin(w) * sx, bz - 3.7 * math.cos(w)) for w in np.linspace(-.5, 1.62 * PI, 26)]
hw = 82.9; H = 371.0
L_ = eye(-1, hw); R_ = eye(1, hw)
arc = fillet([L_[-1], A(-hw + .2, 0, bz + 13), A(-hw + 2.5, 0, H - .8), A(hw - 1.2, 0, H + .6), A(hw - .2, 0, bz + 13), R_[-1]], [0, 9, 69, 76, 9, 0], 1.0)
s_ = np.linspace(0, 1, len(arc)); arc[:, 1] += 1.6 * np.sin(s_ * PI) * np.sin(s_ * 7) + 1.2 * np.exp(-((s_ - .33) / .05) ** 2); arc[:, 2] += -1.3 * np.exp(-((s_ - .5) / .045) ** 2) + .5 * np.sin(s_ * 23) * np.sin(s_ * PI)
arc[:, 1] += (arc[:, 2] - bz) * .035
wire('handle', np.vstack([L_[:-1], arc, R_[::-1][1:]]), 1.55, m=18)

# ------------------------------------------------------------------ filler, cap and chain
FA = 36.0; fo = az(FA, 53.0, tank_z(53) - 1.0); fn = az(FA, .40, 1.0)
xf = frame(fo, fn)
lathe('filler_neck', fillet([(13.6, -.6), (12.6, .8), (10.2, 1.7), (9.7, 3.0), (9.7, 6)], [0, 1.6, 1.4, .6, 0], .35), 'paint', seg=160, xf=xf)
cap_p = fillet([(9.9, 3.2), (12.0, 3.1), (12.5, 3.7), (12.5, 8.9), (11.7, 10.0), (9.4, 10.1), (8.7, 9.4), (6, 9.7), (0, 10.4)], [0, .4, .5, .9, .8, .5, .6, 4, 0], .3)
lathe('filler_cap', cap_p, 'bare', seg=480, mod=kn(48, .3, 4.0, 9.4, 11.9), xf=xf)
cp = xf(np.array([(0, 0, 10.2)]))[0]; un = fn / np.linalg.norm(fn)
wire('cap_loop', smooth_path([cp + A(-2.6, 0, -.5), cp + un * 2.0 + A(-2.3, 0, 0), cp + un * 3.6, cp + un * 2.0 + A(2.3, 0, 0), cp + A(2.6, 0, -.5)], .4), .6, m=10)
def tank_up(p): return A(p[0], p[1], max(p[2], tank_z(math.hypot(p[0], p[1])) + 1.25))
c0 = cp + un * 3.0; c1 = A(62.5, -13.8, tank_z(63) + 2.6)
way = smooth_path([c0, c0 + A(7, 3.5, 1.0), A(44.5, -34.5, 58.0), A(49.5, -31.5, 47), A(55.5, -26.0, 46), A(58.5, -20, 46), c1], .3); way = np.array([tank_up(p) if 0 else p for p in way])
way = np.array([p if i < len(way) * .42 else tank_up(p) for i, p in enumerate(way)])
L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(way, axis=0), axis=1))]); pitch = 3.05; nl = int(L[-1] / pitch)
for i in range(nl + 1):
    q = lambda s: np.array([np.interp(s, L, way[:, j]) for j in range(3)])
    c = q(min(i * pitch, L[-1])); d_ = q(min(i * pitch + 1.2, L[-1])) - q(max(i * pitch - 1.2, 0)); d_ /= np.linalg.norm(d_)
    up = A(0, 0, 1) if abs(d_[2]) < .85 else A(1, 0, 0); sd = np.cross(d_, up); sd /= np.linalg.norm(sd); up = np.cross(sd, d_); tw = (PI / 4 if i % 2 else -PI / 4) + rng.normal(0, .15); s2 = sd * math.cos(tw) + up * math.sin(tw)
    lk = [c + d_ * (math.copysign(.95, math.cos(w)) * min(1, abs(math.cos(w)) * 3) + 1.15 * math.cos(w)) + s2 * 1.15 * math.sin(w) for w in np.linspace(0, 2 * PI, 28, False)]
    wire(f'chain_{i:02d}', lk, .42, 'wire', m=8, closed=True)
wire('chain_staple', smooth_path([c1 + A(2.2, 2.6, -2.4), c1 + A(1.0, 1.0, .6), c1 + A(-.6, -.6, 1.0), c1 + A(-1.8, -2.2, -2.6)], .4), .7, m=10)

# ------------------------------------------------------------------ years of use: slight unevenness and dents, applied to all the metal
DENTS = [((-50, -46, 24), 15, 2.4), ((30, -59, 27), 19, 2.7), ((-12, -66, 14), 12, 1.6), ((8, -52, 49), 15, 1.8), ((61, -30, 12), 9, 1.1), ((-66, 6, 30), 14, 1.6), ((-18, -44, 283), 16, 2.6), ((44, -26, 272), 13, 2.2), ((8, 40, 285), 15, 2.0), ((-80, -4, 160), 11, 1.3), ((79, -3, 134), 10, 1.0), ((-42, -10, 236), 9, .8)]
def age(V, k):
    V = V.copy(); r = np.hypot(V[:, 0], V[:, 1]) + 1e-6
    n1 = np.array([mnoise.noise_vector(Vector(p * .021 + 3.1)) for p in V]); n2 = np.array([mnoise.noise(Vector(p * .075 + 9.7)) for p in V])
    V += k * (n1 * .75 * np.array([1, 1, .55])) * ss(0, 10, V[:, 2])[:, None]
    V[:, :2] += (k * n2 * .16 / r)[:, None] * V[:, :2]
    for c, R, dp in DENTS:
        d = V - A(*c); q = np.linalg.norm(d, axis=1) / R; f = np.where(q < 1, (1 - q ** 2) ** 2, 0); dirn = A(c[0], c[1], 40 if c[2] > 260 else 0); dirn = dirn / np.linalg.norm(dirn); V -= k * dp * f[:, None] * dirn
    f = ss(262, 270, V[:, 2]) * (r < 58) * (V[:, 2] < 300) * (abs(V[:, 0]) < 60)       # the hood sits a little crooked
    V[:, 2] += f * (V[:, 0] * -.022 + V[:, 1] * .016) * k
    return V

# ------------------------------------------------------------------ into Blender
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; col = bpy.data.collections.new('LANTERN'); sc.collection.children.link(col)

class S:
    """a little algebra on shader sockets"""
    def __init__(s, g, k): s.g, s.k = g, k
    def _m(s, op, *o, clamp=False): return s.g.math(op, s, *o, clamp=clamp)
    def __add__(s, o): return s._m('ADD', o)
    __radd__ = __add__
    def __mul__(s, o): return s._m('MULTIPLY', o)
    __rmul__ = __mul__
    def __sub__(s, o): return s._m('SUBTRACT', o)
    def __rsub__(s, o): return s.g.math('SUBTRACT', o, s)
    def __pow__(s, o): return s._m('POWER', o)
    def clip(s): return s._m('ADD', 0.0, clamp=True)
    def max(s, o): return s._m('MAXIMUM', o)
    def min(s, o): return s._m('MINIMUM', o)
    def abs(s): return s._m('ABSOLUTE')
class G:
    def __init__(s, name):
        s.m = bpy.data.materials.new(name); s.m.use_nodes = True; s.t = s.m.node_tree; s.t.nodes.clear(); s.out = s.n('ShaderNodeOutputMaterial'); s.co = S(s, s.n('ShaderNodeTexCoord').outputs['Object']); s.sep = s.xyz(s.co)
    def n(s, kind, **k):
        q = s.t.nodes.new(kind)
        for a, b in k.items(): setattr(q, a, b)
        return q
    def put(s, sock, v):
        if isinstance(v, S): s.t.links.new(v.k, sock)
        elif isinstance(v, (tuple, list)) and sock.type == 'RGBA' and len(v) == 3: sock.default_value = (*v, 1)
        else: sock.default_value = v
    def math(s, op, *a, clamp=False):
        q = s.n('ShaderNodeMath', operation=op, use_clamp=clamp)
        for i, v in enumerate(a): s.put(q.inputs[i], v)
        return S(s, q.outputs[0])
    def xyz(s, v): q = s.n('ShaderNodeSeparateXYZ'); s.put(q.inputs[0], v); return [S(s, o) for o in q.outputs]
    def scale(s, v): q = s.n('ShaderNodeMapping'); s.put(q.inputs['Vector'], s.co); q.inputs['Scale'].default_value = v; return S(s, q.outputs[0])
    def noise(s, sc, det=6, rough=.55, dist=0., off=0., stretch=(1, 1, 1)):
        mp = s.n('ShaderNodeMapping'); s.put(mp.inputs['Vector'], s.co); mp.inputs['Scale'].default_value = tuple(sc * q for q in stretch); mp.inputs['Location'].default_value = (off * 7.31, off * 3.17, off * 5.83)
        q = s.n('ShaderNodeTexNoise'); s.put(q.inputs['Vector'], S(s, mp.outputs[0]))
        for a, b in (('Scale', 1.), ('Detail', det), ('Roughness', rough), ('Distortion', dist)): q.inputs[a].default_value = b
        return S(s, q.outputs[0])
    def cells(s, sc, feature='F1', rnd=1.): q = s.n('ShaderNodeTexVoronoi', feature=feature); s.put(q.inputs['Vector'], s.co); q.inputs['Scale'].default_value = sc; q.inputs['Randomness'].default_value = rnd; return S(s, q.outputs['Distance'])
    def step(s, a, b, x, lo=0., hi=1.):
        q = s.n('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP'); s.put(q.inputs[0], x)
        for i, v in enumerate((a, b, lo, hi)): s.put(q.inputs[1 + i], v)
        return S(s, q.outputs[0])
    def ramp(s, x, *st):
        q = s.n('ShaderNodeValToRGB'); s.put(q.inputs[0], x); e = q.color_ramp.elements
        while len(e) < len(st): e.new(.5)
        for i, (p, c) in enumerate(st): e[i].position = p; e[i].color = (*c, 1)
        return S(s, q.outputs[0])
    def mix(s, f, a, b, mode='MIX'):
        q = s.n('ShaderNodeMix', data_type='RGBA', blend_type=mode); s.put(q.inputs[0], f); s.put(q.inputs[6], a); s.put(q.inputs[7], b); return S(s, q.outputs[2])
    def lerp(s, f, a, b): q = s.n('ShaderNodeMix', data_type='FLOAT'); s.put(q.inputs[0], f); s.put(q.inputs[2], a); s.put(q.inputs[3], b); return S(s, q.outputs[0])
    def attr(s, name): return S(s, s.n('ShaderNodeAttribute', attribute_name=name).outputs['Fac'])
    def up(s): return s.xyz(S(s, s.n('ShaderNodeNewGeometry').outputs['Normal']))[2]
    def bump(s, h, dist, strength=1., normal=None):
        q = s.n('ShaderNodeBump'); s.put(q.inputs['Height'], h); q.inputs['Distance'].default_value = dist; q.inputs['Strength'].default_value = strength
        if normal: s.put(q.inputs['Normal'], normal)
        return S(s, q.outputs[0])
    def bsdf(s, **k):
        q = s.n('ShaderNodeBsdfPrincipled')
        for a, b in k.items(): s.put(q.inputs[a.replace('_', ' ')], b)
        return S(s, q.outputs[0])
    def mixs(s, f, a, b): q = s.n('ShaderNodeMixShader'); s.put(q.inputs[0], f); s.put(q.inputs[1], a); s.put(q.inputs[2], b); return S(s, q.outputs[0])
    def done(s, sh): s.t.links.new(sh.k, s.out.inputs['Surface']); return s.m

RUST = lambda g: g.ramp(g.noise(420, 3, .65, off=4.) * .55 + g.noise(70, 2, .6, off=8.) * .45, (.34, (.020, .0085, .0045)), (.47, (.070, .024, .0095)), (.57, (.165, .058, .018)), (.70, (.270, .112, .036)))

def metal(name, paint=None, base=(.40, .39, .375), base_rough=.38, rusty=.5, chips=.5, soot_all=0., tarnish=None):
    """old metal: bare sheet, rust on it, what is left of the paint, then grime, soot and dust, each with its own thickness"""
    g = G(name); X, Y, Z = g.sep; edge, ao = g.attr('edge'), g.attr('ao'); up = g.up()
    big, mid, small, fine = g.noise(38, 2, .6, 0, 1.), g.noise(130, 3, .62, 0, 2.), g.noise(480, 4, .62, 0, 3.), g.noise(2600, 1, .6, off=5.)
    flow = g.noise(1, 3, .6, 0, 6., stretch=(260, 260, 17))           # things that ran down
    foot = g.step(.030, .0, Z); head = g.step(.215, .285, Z)
    # bare metal
    b = g.mix(g.step(.35, .7, mid), base, tuple(c * .55 for c in base)); b = g.mix(g.step(.55, .75, small) * .5, b, tuple(c * .32 for c in base))
    if tarnish: b = g.mix(g.step(.30, .56, mid * .45 + small * .25 + big * .30 - edge * .14) * .92, b, tarnish)
    b_r = g.lerp(small, base_rough - .12, base_rough + .30)
    # rust
    rf = big * .40 + mid * .38 + small * .22 + foot * .10 + head * .05 + (1 - ao) * .10
    # paint
    if paint:
        wear = big * .32 + mid * .31 + small * .31 + edge * .20 + foot * .085 + head * .07 + flow * .06
        T_ = .66 - .10 * chips
        chip = g.step(T_, T_ + .010, wear); halo = g.step(T_ - .075, T_ + .005, wear)
        rust = g.step(.40, .47, rf - edge * .10)
        pc = g.mix(g.step(.35, .70, big), paint, tuple(min(1, c * 1.65 + .018) for c in paint)); pc = g.mix(g.step(.45, .72, flow) * .40, pc, tuple(c * .45 for c in paint))
        pc = g.mix(g.step(.50, .66, g.noise(1, 3, .65, 0, 9., stretch=(90, 90, 40))) * .35, pc, (.20, .22, .19))       # chalky, sun-bleached
        pc = g.mix(halo * g.step(.35, .6, small) * .75, pc, (.075, .032, .014))                                        # rust stain round the chips
        pc = g.mix(g.step(.56, .70, flow) * g.step(.45, .62, big) * .6, pc, (.085, .036, .014))
        tone = g.noise(210, 3, .7, .8, 31.); pc = g.mix(g.step(.40, .66, tone) * .38, pc, (.012, .026, .024)); pc = g.mix(g.step(.60, .74, tone) * .35, pc, (.115, .150, .130))     # handled, blotched
        oil = g.step(.030, .012, g.math('SQRT', (X - .030) * (X - .030) + (Y + .052) * (Y + .052) + (Z - .040) * (Z - .040) * .35) + (mid - .5) * .022) * g.step(.053, .046, Z)     # years of spilt oil under the filler
        pc = g.mix(oil * .72, pc, (.010, .013, .010))
        p_r = g.lerp(mid * .5 + small * .5, .30, .66); p_r = g.lerp(g.step(.45, .7, tone), p_r, .72); p_r = g.lerp(oil * .8, p_r, .22)
        # hair scratches
        sa = g.noise(1, 1, .5, 1.2, 12., stretch=(35, 60, 310)); sb = g.noise(1, 1, .5, 1.4, 14., stretch=(240, 160, 38))
        scr = g.step(.0055, .0015, (sa - .5).abs()) * g.step(.52, .60, mid) + g.step(.0050, .0015, (sb - .5).abs()) * g.step(.54, .62, big); scr = scr.clip()
        pc = g.mix(scr * .55, pc, (.26, .26, .24))
    else:
        chip = 1.; wear = rf; halo = 0.
        rust = g.step(.60 - .22 * rusty, .70 - .22 * rusty, rf); scr = 0.
    rc = RUST(g); met = 1 - rust
    under = g.mix(rust, b, rc); u_r = g.lerp(rust, b_r, .88)
    colr = g.mix(chip, pc, under) if paint else under
    rough = g.lerp(chip, p_r, u_r) if paint else u_r
    mt = met * chip if paint else met
    # grime in corners, soot up top and by the flame, dust on what faces up
    grime = ((1 - ao) * 1.35 + (mid - .5) * .7 + (flow - .5) * .5); grime = g.step(.42, .95, grime) * .85
    colr = g.mix(grime, colr, (.018, .013, .009)); rough = g.lerp(grime, rough, .78); mt = mt * (1 - grime)
    rad = g.math('SQRT', X * X + Y * Y)
    soot = g.step(.236, .292, Z + (mid - .5) * .050 + (flow - .5) * .02) * g.step(.062, .030, rad) * .80 + soot_all * g.step(.30, .62, mid); soot = soot.clip()
    colr = g.mix(soot, colr, (.0085, .0075, .0070)); rough = g.lerp(soot, rough, .86); mt = mt * (1 - soot * .9)
    dust = g.step(.35, .95, up) * g.step(.36, .66, mid * .6 + small * .4) * .34 * g.step(.30, .75, ao)
    colr = g.mix(dust, colr, (.20, .165, .125)); rough = g.lerp(dust, rough, .92); mt = mt * (1 - dust)
    # relief, in units of .12 mm
    h = rust * (small * 1.1 + fine * .55 + mid * .6) * (chip if paint else 1.) + fine * .06 + small * .12
    if paint: h = h + (1 - chip) * 1.15 - scr * .35 + halo * (1 - chip) * rust * .45 * small
    nrm = g.bump(h, .00012, .9)
    return g.done(g.bsdf(Base_Color=colr, Metallic=mt.clip(), Roughness=rough.clip(), Normal=nrm, Specular_IOR_Level=.45))

PAINT = (.036, .092, .079)
MATS = dict(
    paint=metal('LAN_paint', PAINT, chips=.76),
    bare=metal('LAN_bare', None, rusty=.50),
    wire=metal('LAN_wire', None, base=(.34, .33, .32), rusty=.72, base_rough=.42),
    brass=metal('LAN_brass', None, base=(.50, .33, .135), rusty=.0, base_rough=.40, tarnish=(.060, .036, .018)),
    brass_hot=metal('LAN_brass_hot', None, base=(.30, .18, .07), rusty=.0, base_rough=.42, tarnish=(.022, .014, .009), soot_all=.70))

def wick_mat():
    g = G('LAN_wick'); X, Y, Z = g.sep; n = g.noise(1500, 4, .7); c = g.step(.0915, .0948, Z + (n - .5) * .002)
    weave = g.math('SINE', X * 9000) * g.math('SINE', Z * 9000); em = g.n('ShaderNodeEmission'); em.inputs[0].default_value = (1, .16, .02, 1); g.put(em.inputs[1], g.step(.0953, .0960, Z) * g.step(.5, .7, n) * 5.)
    a = g.n('ShaderNodeAddShader'); b = g.bsdf(Base_Color=g.mix(c, (.38, .30, .19), (.006, .005, .005)), Roughness=.95, Normal=g.bump(weave + n, .0002)); g.t.links.new(b.k, a.inputs[0]); g.t.links.new(em.outputs[0], a.inputs[1]); return g.done(S(g, a.outputs[0]))
MATS['wick'] = wick_mat()

def glass_mat():
    g = G('LAN_glass'); X, Y, Z = g.sep; lp = g.n('ShaderNodeLightPath'); inner = g.attr('inner')
    mid, small, big = g.noise(110, 4, .6, .5, 21.), g.noise(700, 2, .65, 0, 22.), g.noise(24, 2, .55, .3, 23.)
    gl = g.n('ShaderNodeBsdfGlass'); gl.inputs['Color'].default_value = (.975, .990, .978, 1); g.put(gl.inputs['Roughness'], g.step(.45, .8, mid) * .045); gl.inputs['IOR'].default_value = 1.50
    g.put(gl.inputs['Normal'], g.bump(g.noise(42, 2, .5, off=24.) + g.noise(170, 1, .5, off=27.) * .16, .00030, .7))
    clear = g.n('ShaderNodeBsdfTransparent'); clear.inputs[0].default_value = (.93, .95, .935, 1)
    soft = g.math('MAXIMUM', S(g, lp.outputs['Is Shadow Ray']), S(g, lp.outputs['Is Diffuse Ray']))
    body = g.mixs(soft, S(g, gl.outputs[0]), S(g, clear.outputs[0]))
    # lamp black licked up the inside
    s = g.step(.128, .196, Z + (big - .5) * .070 + (mid - .5) * .034 + X * .16); soot = (s * s * (.75 + mid) + g.step(.186, .197, Z) * .15) * inner
    d1 = g.n('ShaderNodeBsdfDiffuse'); d1.inputs[0].default_value = (.010, .0075, .006, 1); t1 = g.n('ShaderNodeBsdfTransparent'); t1.inputs[0].default_value = (.27, .215, .165, 1)
    film = g.mixs(.62, S(g, t1.outputs[0]), S(g, d1.outputs[0])); body = g.mixs(soot.clip(), body, film)
    # dust and old drip marks outside
    drip = g.noise(1, 3, .6, .6, 25., stretch=(300, 300, 22))
    dust = (.009 + g.step(.50, .74, mid * .55 + small * .45) * .085 + g.step(.110, .082, Z + (mid - .5) * .02) * .09 * small + g.step(.60, .68, drip) * g.step(.45, .65, big) * .09 + g.step(.178, .196, Z) * .10) * (1 - inner)
    d2 = g.n('ShaderNodeBsdfDiffuse'); d2.inputs[0].default_value = (.36, .30, .23, 1); tr = g.n('ShaderNodeBsdfTranslucent'); tr.inputs[0].default_value = (.36, .30, .23, 1)
    return g.done(g.mixs(dust.clip(), body, g.mixs(.22, S(g, d2.outputs[0]), S(g, tr.outputs[0]))))
MATS['glass'] = glass_mat()

def flame_mat(name, ramp, power, stops, soft):
    """a clear shell that glows by the true length of flame the eye looks through at that spot, so it has soft edges and no surface"""
    g = G(name); inc = g.xyz(S(g, g.n('ShaderNodeNewGeometry').outputs['Incoming'])); t = g.attr('t'); vx, vy = inc[0] * g.attr('ia'), inc[1] * g.attr('ib')
    depth = (g.attr('px') * vx + g.attr('py') * vy).abs() * g.math('DIVIDE', 1., vx * vx + vy * vy + 1e-5)      # half the way through, in mm
    st = g.ramp(t, *[(p, (v, v, v)) for p, v in stops]); lp = g.n('ShaderNodeLightPath'); dim = 1 - S(g, lp.outputs['Is Reflection Ray']) * .94
    em = g.n('ShaderNodeEmission'); g.put(em.inputs[0], g.ramp(t, *ramp)); g.put(em.inputs[1], ((depth * .25) ** soft) * st * dim * power)
    tr = g.n('ShaderNodeBsdfTransparent'); a = g.n('ShaderNodeAddShader'); g.t.links.new(em.outputs[0], a.inputs[0]); g.t.links.new(tr.outputs[0], a.inputs[1]); return g.done(S(g, a.outputs[0]))
MATS['flame'] = flame_mat('LAN_flame', ((0, (.10, .22, 1)), (.09, (.22, .24, .75)), (.20, (1, .30, .03)), (.6, (1, .36, .03)), (1, (1, .28, .02))), 2.6, ((0, .10), (.10, .07), (.22, .22), (.45, .9), (.8, 1.), (1, .5)), 1.6)
MATS['flame_core'] = flame_mat('LAN_flame_core', ((0, (1, .40, .07)), (.35, (1, .58, .07)), (1, (1, .64, .09))), 5.4, ((0, 0), (.08, .03), (.22, .22), (.42, .85), (.62, 1.), (.88, .7), (1, .2)), 1.35)

def flame(name, mat, w, d, z0, z1, blunt):
    n, m = 90, 72; V, at = [], dict(t=[], px=[], py=[], ia=[], ib=[])
    for t in np.linspace(0, 1, n):
        body = max(0., 1 - t ** blunt) ** .80 * (.80 + .20 * ss(0, .30, t)) * (min(1, math.sqrt(t / .05)) if t < .05 else 1)
        a = w * body + .03; b = d * body * (.55 + .45 * ss(0, .35, t)) + .03; lean = 1.7 * t ** 2.2; sway = .4 * t * math.sin(t * 4)
        for q in np.arange(m) / m * 2 * PI:
            c = math.cos(q); V.append((a * c * (1 + .05 * c * math.sin(5 * t + .6)) + lean, b * math.sin(q) + sway, z0 + (z1 - z0) * t + 1.1 * c * t * (1 - t) * 1.6))
            for k, v in zip(('t', 'px', 'py', 'ia', 'ib'), (t, c, math.sin(q), 1 / a, 1 / b)): at[k].append(v)
    F = grid_faces(n, m, False, True).tolist(); F.append(list(range(m))[::-1]); F.append([(n - 1) * m + j for j in range(m)])
    return add(name, V, F, mat, bend=0, **{k: np.array(v) for k, v in at.items()})
flame('flame_outer', 'flame', 10.6, 5.0, 94.6, 129.5, 1.75)
flame('flame_core', 'flame_core', 9.2, 3.8, 95.4, 126.5, 1.95)

def edges_of(V, F, N, Ar):
    """how far each point stands proud of its surroundings within 1.1 mm: finds edges whatever the mesh density"""
    key = np.unique(np.round(V / .32).astype(int), axis=0, return_inverse=True)[1].ravel(); m = key.max() + 1; sa = np.bincount(key, Ar, m) + 1e-12     # thin out crowded points first
    Q = np.stack([np.bincount(key, V[:, i] * Ar, m) / sa for i in range(3)], 1); M = np.stack([np.bincount(key, N[:, i] * Ar, m) / sa for i in range(3)], 1)
    out = np.zeros(len(V)); tree = cKDTree(Q)
    for c in range(0, len(V), 20000):
        v, n = V[c:c + 20000], N[c:c + 20000]; idx = tree.query_ball_point(v, 1.15, workers=-1); ln = np.array([len(q) for q in idx]); flat = np.concatenate([np.asarray(q, int) for q in idx]); own = np.repeat(np.arange(len(v)), ln)
        ok = (n[own] * M[flat]).sum(1) > -.2; own, flat = own[ok], flat[ok]; wt = sa[flat]; h = ((v[own] - Q[flat]) * n[own]).sum(1) * wt
        out[c:c + 20000] = np.bincount(own, h, len(v)) / (np.bincount(own, wt, len(v)) + 1e-12)
    return np.clip(out / .16, 0, 1)

objs = {}
for p in PARTS:
    V = age(p['V'], p['bend']) if p['bend'] else p['V']
    me = bpy.data.meshes.new(p['name']); me.from_pydata((V * .001).tolist(), [], [list(map(int, f)) for f in p['F']]); me.validate(); me.update()
    o = bpy.data.objects.new(p['name'], me); col.objects.link(o); me.materials.append(MATS[p['mat']]); me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool))
    # make every shell face outwards
    import bmesh
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    for k, v in p['attr'].items(): at = me.attributes.new(k, 'FLOAT', 'POINT'); at.data.foreach_set('value', np.asarray(v, np.float32))
    if p['mat'] not in ('glass', 'flame', 'flame_core', 'wick'):
        nv = len(me.vertices); N = np.empty(nv * 3); me.vertices.foreach_get('normal', N); N = N.reshape(-1, 3); Ar = np.zeros(nv); fa = np.empty(len(me.polygons)); me.polygons.foreach_get('area', fa)
        lv = np.empty(len(me.loops), int); me.loops.foreach_get('vertex_index', lv); lt = np.empty(len(me.polygons), int); me.polygons.foreach_get('loop_total', lt); np.add.at(Ar, lv, np.repeat(fa / lt, lt))
        at = me.attributes.new('edge', 'FLOAT', 'POINT'); at.data.foreach_set('value', edges_of(V, None, N, Ar).astype(np.float32))
    objs[p['name']] = o
print(round(time.time() - T0), 's  parts', len(objs), 'points', sum(len(o.data.vertices) for o in objs.values()))

# how sheltered each point is (worked out by Cycles from the finished shape, with a ground plane that is thrown away again)
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 24; sc.world = bpy.data.worlds.new('w'); sc.world.light_settings.distance = .022
bpy.ops.mesh.primitive_plane_add(size=1); ground = bpy.context.object
todo = [o for o in objs.values() if 'edge' in o.data.attributes]     # one joined copy, so the scene is loaded only once
VV, NF, base = [], [], 0
for o in todo:
    c = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', c); VV.append(c.reshape(-1, 3)); NF += [[v + base for v in f.vertices] for f in o.data.polygons]; base += len(o.data.vertices)
me = bpy.data.meshes.new('joined'); me.from_pydata(np.concatenate(VV).tolist(), [], NF); me.materials.append(bpy.data.materials.new('plain')); joined = bpy.data.objects.new('joined', me); sc.collection.objects.link(joined)
me.color_attributes.active_color = me.color_attributes.new('ao', 'FLOAT_COLOR', 'POINT')
for o in objs.values(): o.hide_render = True
for o in sc.objects: o.select_set(False)
joined.select_set(True); bpy.context.view_layer.objects.active = joined
bpy.ops.object.bake(type='AO', target='VERTEX_COLORS')
c = np.empty(base * 4); me.color_attributes['ao'].data.foreach_get('color', c); c = c.reshape(-1, 4)[:, 0]; base = 0
for o in todo: n = len(o.data.vertices); o.data.attributes.new('ao', 'FLOAT', 'POINT').data.foreach_set('value', c[base:base + n].astype(np.float32)); base += n
print(round(time.time() - T0), 's  shelter', c.min(), c.mean(), c.max())
for o in objs.values(): o.hide_render = False
bpy.data.objects.remove(joined); bpy.data.materials.remove(bpy.data.materials['plain'])
bpy.data.objects.remove(ground); sc.world = None

for n_ in ('flame_outer', 'flame_core'):
    o = objs[n_]; o.visible_diffuse = o.visible_shadow = False; o.visible_volume_scatter = False
for i, (z_, pw, r_) in enumerate(((.1090, .28, .0050), (.1180, .42, .0040))):      # the light the flame gives
    l = bpy.data.lights.new(f'flame_light_{i}', 'POINT'); l.energy = pw; l.color = (1, .47, .14); l.shadow_soft_size = r_; o = bpy.data.objects.new(l.name, l); o.location = (.0004, 0, z_); o.visible_camera = o.visible_glossy = o.visible_transmission = False; col.objects.link(o)
for m in list(bpy.data.meshes):
    if not m.users: bpy.data.meshes.remove(m)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'model.blend'), compress=True)
print(round(time.time() - T0), 's  saved')
