"""A used tubular oil lantern, made from nothing. Sizes in millimetres here, metres in the file.
   python build.py            writes model.blend next to this file"""
import bpy, math, os, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.interpolate import PchipInterpolator, CubicSpline
HERE = os.path.dirname(os.path.abspath(__file__)); rng = np.random.default_rng(11)

# ================================================================ the numbers of this lantern (mm)
T = .6                                   # sheet metal
TANK_R, TANK_H = 96.0, 50.0              # drum
TUBE_A, TUBE_B = 8.5, 12.0               # half axes of the air tubes: across, along y
TUBE_X = 94.0                            # where they stand
PLATE_Z, PLATE_R = 98.0, 53.0            # globe plate
GLOBE_Z0, GLOBE_Z1 = 98.9, 271.3
BELL_R, BELL_Z = 67.0, 278.0
CHIM_R = 26.0
HOOD_R, HOOD_Z = 48.0, 345.0
BAIL_X, BAIL_Z, BAIL_R = 112.4, 266.0, 1.8
KNOB_AZ, FILL_AZ = math.radians(20), math.radians(-40)      # from the front, to the right
WICK_TOP = 123.0

# ================================================================ helpers: shapes as numpy arrays
def rot(a): return np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
def az(a, r): return r * math.sin(a), -r * math.cos(a)       # a from the front (-Y) to the right (+X)

class Part:
    """Collects closed skins for one object."""
    def __init__(s, name, mat): s.name, s.mat, s.V, s.F, s.n = name, mat, [], [], 0
    def add(s, V, F):
        V = np.asarray(V, float).reshape(-1, 3); s.V.append(V); s.F += [tuple(int(i) + s.n for i in f) for f in F]; s.n += len(V); return s
    def map(s, f): s.V = [f(np.vstack(s.V))]; return s
PARTS = {}
def part(name, mat): PARTS[name] = Part(name, mat); return PARTS[name]

def fillet(pts, seg=2.4):
    """Polyline of (a, b[, radius]) with round corners, cut into pieces no longer than seg."""
    P = [np.array(p[:-1], float) for p in pts]; R = [p[-1] for p in pts]; out = [P[0]]
    for i in range(1, len(P) - 1):
        a, b, c, r = P[i - 1], P[i], P[i + 1], R[i]; u, v = (a - b) / np.linalg.norm(a - b), (c - b) / np.linalg.norm(c - b); w = math.acos(np.clip(u @ v, -1, 1))
        if r <= 0 or w > math.pi - .02: out.append(b); continue
        d = min(r / math.tan(w / 2), .49 * np.linalg.norm(a - b), .49 * np.linalg.norm(c - b)); r = d * math.tan(w / 2); m = (u + v) / np.linalg.norm(u + v); o = b + m * r / math.sin(w / 2); n = max(3, int(math.degrees(math.pi - w) / 11)); p, q = b + u * d - o, b + v * d - o; W = math.pi - w
        for k in range(n + 1): t = k / n; out.append(o + (math.sin((1 - t) * W) * p + math.sin(t * W) * q) / math.sin(W))
    out.append(P[-1]); return resample(np.array(out), seg)

def resample(P, seg):
    out = [P[0]]
    for a, b in zip(P[:-1], P[1:]):
        L = np.linalg.norm(b - a)
        if L < 1e-6: continue
        n = max(1, math.ceil(L / seg)); out += [a + (b - a) * k / n for k in range(1, n + 1)]
    return np.array(out)

def curl(end, start_dir, r, turn, n=16):
    """A rolled edge: goes on from `end` in direction start_dir (radians), turning by `turn` radians with radius r."""
    s = 1 if turn > 0 else -1; c = end + r * np.array([math.cos(start_dir + s * math.pi / 2), math.sin(start_dir + s * math.pi / 2)]); a0 = start_dir - s * math.pi / 2
    return np.array([c + r * np.array([math.cos(a0 + turn * k / n), math.sin(a0 + turn * k / n)]) for k in range(1, n + 1)])

def normals2(P):
    d = np.gradient(P, axis=0); d[0], d[-1] = P[1] - P[0], P[-1] - P[-2]; d /= np.linalg.norm(d, axis=1)[:, None]; return np.stack([-d[:, 1], d[:, 0]], 1), d

def sheet(P, t=T):
    """The outline of a sheet of thickness t whose middle runs along P: a closed loop, or open at the axis."""
    P = np.asarray(P, float); N, D = normals2(P); h = t / 2; cap = lambda c, n, d: [c + h * (math.cos(a) * n + math.sin(a) * d) for a in np.linspace(0, math.pi, 7)[1:-1]]; ax0, ax1 = P[0, 0] < 1e-6, P[-1, 0] < 1e-6
    A, B = P + h * N, (P - h * N)[::-1]
    if ax0: A[0, 0] = B[-1, 0] = 0
    if ax1: A[-1, 0] = B[0, 0] = 0
    out = list(A)
    if not ax1: out += cap(P[-1], N[-1], D[-1])
    out += list(B)
    if not ax0: out += cap(P[0], -N[0], -D[0])
    out = np.array(out)
    if ax0: return out, False
    if ax1: k = len(A); return np.vstack([out[k:], out[:k]]), False
    return out, True

def revolve(Q, closed, n=160, wob=None):
    """Spin an outline (r, z). Points on the axis become one point."""
    V, F, idx = [], [], []; a = np.arange(n) * 2 * math.pi / n
    for r, z in Q:
        if r < 1e-6: idx.append((len(V), 1)); V.append((0, 0, z))
        else: idx.append((len(V), n)); V += [(r * math.cos(q), r * math.sin(q), z) for q in a]
    m = len(Q)
    for i in range(m if closed else m - 1):
        (p, k), (q, l) = idx[i], idx[(i + 1) % m]
        for j in range(n):
            j2 = (j + 1) % n
            if k > 1 and l > 1: F.append((p + j, p + j2, q + j2, q + j))
            elif k == 1 and l > 1: F.append((p, q + j2, q + j))
            elif l == 1 and k > 1: F.append((p + j, p + j2, q))
    return np.array(V, float), F

def soft(Q, closed, d=.3):
    """Takes the knife edge off every corner of an outline."""
    Q = np.array(Q, float); n = len(Q); out = []
    for i in range(n):
        a, b, c = Q[i - 1], Q[i], Q[(i + 1) % n]
        if not closed and i in (0, n - 1): out.append(b); continue
        u, v = a - b, c - b; lu, lv = np.linalg.norm(u), np.linalg.norm(v); u /= lu; v /= lv
        if u @ v < -.94: out.append(b); continue
        e = min(d, .4 * lu, .4 * lv); p, q = b + u * e, b + v * e; m = (p + q) / 2; out += [p, m + (b - m) * .42, q]
    return np.array(out)

def spin(P, t=T, n=160): return revolve(*sheet(P, t), n)
def solid(P, n=96): return revolve(np.array(P, float), False, n)     # starts and ends on the axis
def ring(r, z, w, n=96, k=14): return revolve(np.array([(r + w * math.cos(q), z + w * math.sin(q)) for q in np.arange(k) * 2 * math.pi / k]), True, n)

def frames(P, closed, up=None):
    D = np.roll(P, -1, 0) - np.roll(P, 1, 0) if closed else np.gradient(P, axis=0)
    if not closed: D[0], D[-1] = P[1] - P[0], P[-1] - P[-2]
    D /= np.linalg.norm(D, axis=1)[:, None]; A = np.empty_like(P)
    if up is not None: up = np.broadcast_to(np.asarray(up, float), P.shape); A = up - (up * D).sum(1)[:, None] * D; A /= np.linalg.norm(A, axis=1)[:, None]
    else:
        a = np.cross(D[0], (.31, .17, .93)); a /= np.linalg.norm(a)
        for i in range(len(P)): a = a - (a @ D[i]) * D[i]; a /= np.linalg.norm(a); A[i] = a
        if closed:      # take out the twist
            b = A[0]; e = A[-1] - (A[-1] @ D[0]) * D[0]; w = math.atan2(np.cross(b, e) @ D[0], b @ e)
            for i in range(len(P)): q = -w * i / len(P); A[i] = A[i] * math.cos(q) + np.cross(D[i], A[i]) * math.sin(q)
    return A, np.cross(D, A), D

def sweep(P, S, closed=False, up=None, scale=None, round_ends=1.0, shape=None):
    """Closed section S (a, b) along the path P. shape(i, S) may change the section on the way."""
    P = np.asarray(P, float); A, B, D = frames(P, closed, up); m = len(S); V, F = [], []; rows = []
    for i in range(len(P)): s = S if shape is None else shape(i, S); s = s * (1 if scale is None else scale[i]); rows.append(P[i] + s[:, :1] * A[i] + s[:, 1:] * B[i])
    if not closed:
        e = min(np.abs(S).max(0)) * round_ends; pre, post = [], []; s0 = S if shape is None else shape(0, S); s1 = S if shape is None else shape(len(P) - 1, S)
        for f in (.55, .87): k = 1 - (1 - math.sqrt(max(0, 1 - f * f))) * round_ends * min(1, 1); post.append(P[-1] + D[-1] * e * f + s1[:, :1] * k * A[-1] + s1[:, 1:] * k * B[-1]); pre.append(P[0] - D[0] * e * f + s0[:, :1] * k * A[0] + s0[:, 1:] * k * B[0])
        rows = pre[::-1] + rows + post
    V = np.vstack(rows); n = len(rows)
    for i in range(n if closed else n - 1):
        for j in range(m): a, b = i * m + j, i * m + (j + 1) % m; c, d = ((i + 1) % n) * m + (j + 1) % m, ((i + 1) % n) * m + j; F.append((a, b, c, d))
    if not closed: V = np.vstack([V, rows[0].mean(0) - D[0] * e * .05, rows[-1].mean(0) + D[-1] * e * .05]); F += [(len(V) - 2, (j + 1) % m, j) for j in range(m)]; k = (n - 1) * m; F += [(len(V) - 1, k + j, k + (j + 1) % m) for j in range(m)]
    return V, F

def circle(r, k=12): a = np.arange(k) * 2 * math.pi / k; return np.stack([r * np.cos(a), r * np.sin(a)], 1)
def oval(a, b, k=48, p=2.0): q = np.arange(k) * 2 * math.pi / k; c, s = np.cos(q), np.sin(q); return np.stack([a * np.sign(c) * np.abs(c) ** (2 / p), b * np.sign(s) * np.abs(s) ** (2 / p)], 1)
def bar(w, t, r=.25):      # flat strip w x t with round edges
    h, k = w / 2, t / 2; r = min(r, k * .95); out = []
    for cx, cy, a0 in ((h - r, k - r, 0), (-h + r, k - r, 90), (-h + r, -k + r, 180), (h - r, -k + r, 270)): out += [(cx + r * math.cos(math.radians(a0 + d)), cy + r * math.sin(math.radians(a0 + d))) for d in (0, 30, 60, 90)]
    out = np.array(out); f = [];
    for i in range(16):
        a, b = out[i], out[(i + 1) % 16]; f.append(a)
        if np.linalg.norm(b - a) > 3: f += [a + (b - a) * q / 4 for q in (1, 2, 3)]
    return np.array(f)
def wire(P, r, closed=False, k=12, seg=2.0): P = np.asarray(P, float); return sweep(P, circle(r, k), closed)

def holed(f, nf, nu, rows, t=T, wrap=True):
    """A sheet with punched round holes. f(u, v) -> points, nf(u, v) -> normals; u in cells, v in mm along the sheet; rows = [(v0, v1, hole radius, width of a cell in mm)]."""
    V, F, seen = [], [], {}
    e = min(.16, t * .3)
    def at(u, v, off, key):
        if key not in seen: seen[key] = len(V); V.append(f(u, v) + nf(u, v) * off)
        return seen[key]
    P0 = [(k / 4, 0) for k in range(4)] + [(1, k / 4) for k in range(4)] + [(1 - k / 4, 1) for k in range(4)] + [(0, 1 - k / 4) for k in range(4)]; nc = nu if wrap else nu
    K = lambda u, v, l: (round((u % nu if wrap else u) * 1000) % (nu * 1000 if wrap else 10 ** 9), round(v * 1000), l)
    for v0, v1, rh, cw in rows:
        for c in range(nc):
            if rh:
                cv = (v0 + v1) / 2; loops = []
                for l, (off, dr) in enumerate(((t / 2, None), (t / 2, .45), (t / 2, e), (t / 2 - e, 0), (-t / 2 + e, 0), (-t / 2, e), (-t / 2, .45), (-t / 2, None))):
                    L = []
                    for x, y in P0:
                        if dr is None: u, v = c + x, v0 + y * (v1 - v0)
                        else: a = math.atan2((y - .5) * (v1 - v0), (x - .5) * cw); u, v = c + .5 + (rh + dr) * math.cos(a) / cw, cv + (rh + dr) * math.sin(a)
                        L.append(at(u, v, off, K(u, v, 0 if off > 0 else 1) if dr is None else (c, v0, l, x, y)))
                    loops.append(L)
                for A, B in zip(loops[:-1], loops[1:]): F += [(A[k], A[(k + 1) % 16], B[(k + 1) % 16], B[k]) for k in range(16)]
            else:
                for q in range(4):
                    u0, u1 = c + q / 4, c + (q + 1) / 4
                    for s, off in ((0, t / 2), (1, -t / 2)): a = [at(u, v, off, K(u, v, s)) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]; F.append(tuple(a) if s == 0 else tuple(a[::-1]))
    # the two borders
    for v, sg in ((rows[0][0], -1), (rows[-1][1], 1)):
        for c in range(nc * 4):
            u0, u1 = c / 4, (c + 1) / 4; q = [[at(u, v + (sg * t * .3 if l in 'mn' else 0), o, K(u, v, l + str(sg) if l in 'mn' else int(l))) for u in (u0, u1)] for l, o in (('0', t / 2), ('m', t * .2), ('n', -t * .2), ('1', -t / 2))]
            for (a0, a1), (b0, b1) in zip(q[:-1], q[1:]): F.append((a1, a0, b0, b1) if sg < 0 else (a0, a1, b1, b0))
    return np.array(V), F

def spun_holes(P, nu, rows, t=T):
    """The same for a profile P (r, z) spun round; rows as (v0, v1, hole radius) along the profile, holes as wide as they are high."""
    P = np.asarray(P, float); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; N, _ = normals2(P); g = lambda A, v: np.array([np.interp(v, L, A[:, 0]), np.interp(v, L, A[:, 1])])
    def ext(v): 
        p = g(P, v)
        if v < 0: p = P[0] + (P[1] - P[0]) / L[1] * v
        if v > L[-1]: d = P[-1] - P[-2]; p = P[-1] + d / np.linalg.norm(d) * (v - L[-1])
        return p
    f = lambda u, v: (lambda p, a: np.array([p[0] * math.cos(a), p[0] * math.sin(a), p[1]]))(ext(v), 2 * math.pi * u / nu); nf = lambda u, v: (lambda p, a: np.array([p[0] * math.cos(a), p[0] * math.sin(a), p[1]]))(g(N, v), 2 * math.pi * u / nu)
    R = []
    for v0, v1, rh in rows:
        if rh: R.append((v0, v1, rh, 2 * math.pi * g(P, (v0 + v1) / 2)[0] / nu))
        else: n = max(1, round((v1 - v0) / 1.6)); R += [(v0 + (v1 - v0) * k / n, v0 + (v1 - v0) * (k + 1) / n, 0, 0) for k in range(n)]
    return holed(f, nf, nu, R, t), L[-1]

def blob(c, r, flat=(1, 1, 1), n=12, seed=0, rough=.12):
    q = np.random.default_rng(seed); V = [(0, 0, 1)]; F = []
    for i in range(1, n // 2 + 2):
        a = math.pi * i / (n // 2 + 2); V += [(math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), math.cos(a)) for b in np.arange(n) * 2 * math.pi / n]
    V.append((0, 0, -1)); V = np.array(V); m = n // 2 + 1; k = q.normal(size=(3, 3)); V = V * (1 + rough * np.sin(V @ k * 2.2 + q.uniform(0, 6, 3)).sum(1) / 3)[:, None]
    F += [(0, 1 + j, 1 + (j + 1) % n) for j in range(n)]; F += [(1 + i * n + j, 1 + (i + 1) * n + j, 1 + (i + 1) * n + (j + 1) % n, 1 + i * n + (j + 1) % n) for i in range(m - 1) for j in range(n)]; e = len(V) - 1; F += [(e, 1 + (m - 1) * n + (j + 1) % n, 1 + (m - 1) * n + j) for j in range(n)]
    return V * r * np.array(flat) + np.array(c), F

def bead(P, r, seed=0, closed=True):
    """A run of solder: thick and thin along its way."""
    P = np.asarray(P, float); n = len(P); a = np.arange(n) / n * 2 * math.pi; q = np.random.default_rng(seed); s = 1 + sum(q.uniform(.05, .15) * np.sin(a * k + q.uniform(0, 6)) for k in (2, 3, 5, 9, 14)); return sweep(P, circle(r, 10), closed, scale=s)

# ================================================================ small unevenness of the whole thing: the same field for all parts, so that joints stay joined
_w = [(rng.normal(size=3), rng.uniform(0, 6.28), rng.normal(size=3)) for _ in range(36)]
def field(P, seed0, seed1, wave, amp):
    out = np.zeros_like(P)
    for d, ph, a in _w[seed0:seed1]: d = d / np.linalg.norm(d); out += np.sin(P @ d * 2 * math.pi / wave + ph)[:, None] * a
    return out * amp / math.sqrt((seed1 - seed0) / 2)
DENTS = [((-62, -76, 27), (.63, .77, 0), 17, 2.6), ((44, -85, 40), (-.4, .9, 0), 11, 1.0), ((22, -42, 351), (-.3, .6, -.75), 13, 2.4), ((-56, -34, 296), (.8, .5, 0), 13, 1.5), ((104, -4, 205), (-1, .1, 0), 12, 1.2), ((-103, -5, 160), (1, 0, 0), 9, .9), ((70, 66, 30), (-.7, -.7, 0), 18, 2.0)]
KNOCKS = [(c, r * .85, .62) for c, _, r, _ in DENTS] + [((20, -95, 22), 12, .50), ((-86, -44, 38), 10, .5), ((88, -40, 24), 13, .45), ((3, -67, 300), 11, .42), ((52, -43, 288), 9, .5), ((-33, -30, 357), 9, .55), ((95, -13, 262), 10, .5), ((-96, -12, 118), 9, .5), ((104, 3, 150), 11, .55), ((-103, -3, 232), 10, .55), ((97, -10, 88), 8, .4), ((-30, -92, 45), 7, .5)]
def uneven(P):
    Q = P + field(P, 0, 12, 110, .32) + field(P, 12, 36, 38, .085)
    for c, d, r, h in DENTS: q = np.linalg.norm(P - np.array(c), axis=1) / r; Q += (h * np.exp(-q ** 2 * 1.6))[:, None] * (np.array(d) / np.linalg.norm(d))
    return Q

# ================================================================ the parts
def tank():
    wall = [(TANK_R - 14, 6.5, 0), (TANK_R - 6, 5.2, 3), (TANK_R - 2, 1.2, 2), (TANK_R + 1.4, .7, 1.0), (TANK_R + 1.6, 4.4, 1.0), (TANK_R, 6.4, 1.2), (TANK_R, 10.5, 2.0), (TANK_R + 1.5, 12.6, 1.8), (TANK_R, 14.7, 2.0), (TANK_R, 37.2, 2.0), (TANK_R + 1.5, 39.2, 1.8), (TANK_R, 41.2, 2.0), (TANK_R, TANK_H - 1.2, 0)]
    pre = [(0, 7.6, 0), (30, 7.2, 20), (TANK_R - 24, 6.8, 6)]; W = fillet(pre + wall, 2.0); part('tank', 'paint').add(*spin(W, T, 224))
    # folded upper seam: the top grips over the drum
    top = fillet([(TANK_R + .75, TANK_H - 5.2, 0), (TANK_R + .95, TANK_H - .6, .7), (TANK_R + 1.5, TANK_H + .7, .6), (TANK_R + .2, TANK_H + 1.3, .8), (TANK_R - 4, TANK_H + 1.0, 2), (TANK_R - 9, TANK_H + 4.3, 8), (74, 57.9, 30), (69, 58.3, 2.5), (66, 60.0, 2.5), (57, 61.2, 8), (46, 61.9, 2), (40.4, 61.3, 0)], 1.6); part('tank_top', 'paint').add(*spin(top, T, 224))
    # lap seam of the drum: a strip that follows the wall
    I = [i for i in range(len(W)) if W[i, 0] > TANK_R - .5 and 6.2 < W[i, 1] < TANK_H - 4.2]; N, _ = normals2(W); a0 = math.radians(62); hw = 4.2 / TANK_R; us = np.linspace(-1, 1, 13); lift = .66
    V, F = [], []; w = len(us)
    for s in (1, 0):
        for i in I:
            for u in us: edge = min(1, (1 - abs(u)) / .12); r = W[i] - N[i] * ((lift * (.35 + .65 * math.sqrt(max(0, 1 - (1 - edge) ** 2)))) if s else .1); x, y = az(a0 + hw * u, r[0]); V.append((x, y, r[1]))
    m = len(I); k = m * w; F = [(i * w + j, i * w + j + 1, (i + 1) * w + j + 1, (i + 1) * w + j) for i in range(m - 1) for j in range(w - 1)]; F += [tuple(q + k for q in f[::-1]) for f in F]; B = [j for j in range(w)] + [i * w + w - 1 for i in range(1, m)] + [(m - 1) * w + j for j in range(w - 2, -1, -1)] + [i * w for i in range(m - 2, 0, -1)]; F += [(B[(i + 1) % len(B)], B[i], B[i] + k, B[(i + 1) % len(B)] + k) for i in range(len(B))]
    part('tank_seam', 'paint').add(V, F)

def filler():
    c = np.array([*az(FILL_AZ, 76.5), 56.4]); n = np.array([*az(FILL_AZ, .155), .988]); n /= np.linalg.norm(n); a = np.cross(n, (0, 0, 1.)); a = a / np.linalg.norm(a) if np.linalg.norm(a) > 1e-3 else np.array([1., 0, 0]); b = np.cross(n, a); M = np.stack([a, b, n]); go = lambda V: V @ M + c
    p = part('filler_neck', 'solder_paint'); p.add(*spin(fillet([(16.5, .6, 0), (13.4, 1.3, 1.6), (11.4, 2.6, 1.4), (11.2, 7.4, 0)], 1), .7, 96)); p.map(go)
    n_ = 288; Q, F = revolve(soft([(0, 10.4), (4, 10.4), (8, 10.3), (9.2, 9.9), (10.2, 11.2), (12.0, 11.4), (13.0, 10.9), (13.55, 10.1), (13.7, 9.2), (13.7, 7.4), (13.7, 5.6), (13.5, 4.4), (13.3, 3.7), (12.9, 3.5), (12.6, 3.7), (12.4, 5), (12.4, 8.4), (0, 8.6)], False), False, n_); r = np.hypot(Q[:, 0], Q[:, 1]); k = (r > 13.4) & (Q[:, 2] > 4) & (Q[:, 2] < 10.3); s = 1 + k * .011 * np.cos(np.arctan2(Q[:, 1], Q[:, 0]) * 36); Q[:, :2] *= s[:, None]; Q[:, 2] += 0
    p = part('filler_cap', 'brass').add(Q, F)
    # it is screwed on not quite straight
    p.map(lambda V: go(V @ np.array([[1, 0, .012], [0, 1, 0], [-.012, 0, 1]])))

TUBE_PATH = lambda s: fillet([(s * 34.5, 0, 74.4, 0), (s * (TUBE_X - 1), 0, 71.6, 25), (s * (TUBE_X + .8), 0, 180, 400), (s * (TUBE_X - .5), 0, 303.5, 25), (s * 57, 0, 294.6, 0)], 2.1)
def tubes():
    for s, nm in ((-1, 'tube_L'), (1, 'tube_R')):
        P = TUBE_PATH(s); n = len(P); D = np.gradient(P, axis=0); D /= np.linalg.norm(D, axis=1)[:, None]; cur = np.linalg.norm(np.gradient(D, axis=0), axis=1); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; bend = np.convolve(np.clip(cur / .07, 0, 1), np.ones(5) / 5, 'same'); S0 = oval(TUBE_A, TUBE_B, 64, 2.25); ph = np.arctan2(S0[:, 1], S0[:, 0]); inner = np.array([[1., 0]])
        A, B, _ = frames(P, False, (0, 1, 0)); toaxis = np.sign((np.gradient(D, axis=0) * B).sum(1).sum())
        straight = [L[-1] * q for q in (.2305, .7535)]
        def shape(i, S, off=0):
            # a runs along y here, b across. Bends flatten and wrinkle on their inner side
            f = bend[i]; r = S[:, ::-1].copy(); r[:, 0] = S[:, 1]; r[:, 1] = S[:, 0]; r *= np.array([1 + .05 * f, 1 - .06 * f]); side = np.clip(-np.cos(ph) * 1.0 if toaxis < 0 else np.cos(ph), 0, 1) ** 1.5; wr = .33 * f * side * (.5 + .5 * math.sin(L[i] * 2 * math.pi / 5.4)); rib = sum(.75 * math.exp(-((L[i] - q) / 1.5) ** 2) for q in straight); seam = .5 * np.exp(-((np.angle(np.exp(1j * (ph - (math.pi - .62 if toaxis > 0 else .62))))) / .10) ** 2)
            q = 1 + (wr + rib + seam + off) / np.hypot(S[:, 0], S[:, 1]); return r * q[:, None]
        ro = [P[i] + (lambda q: q[:, :1] * A[i] + q[:, 1:] * B[i])(shape(i, S0)) for i in range(n)]; ri = [P[i] + (lambda q: q[:, :1] * A[i] + q[:, 1:] * B[i])(shape(i, S0, -T)) for i in range(n)]; m = 64; V = np.vstack(ro + ri[::-1]); N = 2 * n
        F = [(i * m + j, i * m + (j + 1) % m, ((i + 1) % N) * m + (j + 1) % m, ((i + 1) % N) * m + j) for i in range(N) for j in range(m)]; part(nm, 'paint').add(V, F)
    # solder where they enter chamber and bell
    p = part('tube_solder', 'solder_paint'); q = np.arange(72) * 2 * math.pi / 72
    for k, (s, R, z, e) in enumerate([(s, R, z, e) for s in (-1, 1) for R, z, e in ((41.2, 74.1, .7), (BELL_R - .1, 296.6, .7))]):
        S = oval(TUBE_A + e, TUBE_B + e, 72, 2.25); y = S[:, 1]; x = np.sqrt(R * R - y * y); p.add(*bead(np.stack([s * x, y, z + S[:, 0]], 1), 1.25, k))
    q = np.arange(120) * 2 * math.pi / 120; p.add(*bead(np.stack([42.0 * np.cos(q), 42.0 * np.sin(q), 0 * q + 61.9], 1), 1.0, 9))
    p = part('tube_saddles', 'solder_paint')
    for k, s in enumerate((-1, 1)):
        m = 56; hs = np.r_[0, .02, .06, np.linspace(.12, .88, 12), .94, .98, 1]; rows = []; wob = np.random.default_rng(50 + k)
        ph = wob.uniform(0, 6, 4); O = oval(1, 1, m, 2.7); an = np.arctan2(O[:, 1], O[:, 0]); lump = 1 + .05 * np.sin(2 * an + ph[0]) + .04 * np.sin(3 * an + ph[1]) + .02 * np.sin(7 * an + ph[2])
        for h in hs:
            g = 1 + .75 * (1 - h) ** 3; e = 1 - .5 * max(0, (h - .9) / .1) ** 2 - .06 * max(0, 1 - h / .03) ** 2; x = s * 67 + O[:, 0] * 9.0 * lump * g * e; y = O[:, 1] * 8.6 * lump * g * e; r = np.hypot(x, y); lo = np.interp(r, [57, 66, 69, 74, 87], [61.2, 60, 58.3, 57.9, 54.3]) - .35; up = np.interp(np.abs(x), [34, 70, 80, 88], [66.2, 64.4, 67, 72]) + .9 + .06 * y * y / 4; rows.append(np.stack([x, y, lo + (up - lo) * h], 1))
        N = len(rows); V = np.vstack(rows + [rows[0].mean(0)[None], rows[-1].mean(0)[None]]); F = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(N - 1) for j in range(m)] + [(N * m, (j + 1) % m, j) for j in range(m)] + [(N * m + 1, (N - 1) * m + j, (N - 1) * m + (j + 1) % m) for j in range(m)]; p.add(V, F)

def chamber():
    P = fillet([(41.4, 60.2, 0), (41.0, 62.5, 1), (41.0, 82.6, 2.6), (36.6, 84.4, 1.5), (34, 85.2, 1.2), (34, 97.2, 0)], 1.4); L = np.linalg.norm(np.diff(P, axis=0), axis=1).sum(); (V, F), L = spun_holes(P, 40, [(0, L - 8.3, 0), (L - 8.3, L - 3.3, 1.45), (L - 3.3, L, 0)]); p = part('air_chamber', 'paint'); p.add(V, F)
    p.add(*spin(fillet([(36.4, 84.2, 0), (24, 84.6, 1), (17.6, 84.9, 1), (17.4, 87, 0)], 2), T, 120))        # inner deck round the burner
    x, y = az(KNOB_AZ, 1); u = np.array([x, y, 0]); p.add(*sweep(resample(np.array([u * 31, u * 37.2]) + (0, 0, 91), 1), circle(2.3, 20)))     # bush for the wick rod

def stadium(a, b, k=64):      # half length a, half width b
    q = np.arange(k) * 2 * math.pi / k; s = a - b; return np.stack([np.where(np.cos(q) >= 0, s, -s) * np.clip(np.abs(np.cos(q)) * 3, 0, 1) + b * np.cos(q), b * np.sin(q)], 1)

def burner():
    n_ = 288; Q, F = revolve(soft([(16.4, 80), (19.4, 80.6), (19.8, 82), (19.8, 86), (21.3, 86.8), (21.6, 88.4), (21.6, 93.4), (21.2, 94.6), (20.4, 95), (20.4, 97.6), (19.8, 97.9), (19.2, 97.6), (19.2, 90), (16.4, 88)], True), True, n_); r = np.hypot(Q[:, 0], Q[:, 1]); s = 1 + .006 * (r > 21.2) * np.cos(np.arctan2(Q[:, 1], Q[:, 0]) * 48); Q[:, :2] *= s[:, None]; p = part('burner_collar', 'brass'); p.add(Q, F)
    p.add(*spin(fillet([(19.4, 88.6, 0), (15, 88.6, 1), (12.2, 88.6, 0)], 2), .8, 96))
    # the cone: round at its foot, a slot at its top
    prof = fillet([(21.75, 93.4, 0), (21.9, 97.6, .8), (21.5, 99.6, 1.2), (21.5, 103.5, 4), (20.2, 111.5, 12), (15.5, 118.6, 9), (9, 120.9, 5), (5, 121.2, 0)], .9); q = np.arange(96) * 2 * math.pi / 96; C = np.stack([np.cos(q), np.sin(q)], 1); S = stadium(13.2, 3.7, 96); O, closed = sheet(prof, .55); rows = []
    for r, z in O:
        t = np.clip((21.4 - r) / (21.4 - 5.0), 0, 1.03); rows.append(np.c_[C * r * (1 - t) + (S * 1.0) * t if t < 1 else S * (1 - (t - 1) * 1.2), np.full(96, z)]) 
    m = 96; N = len(rows); part('burner_cone', 'brass').add(np.vstack(rows), [(i * m + j, i * m + (j + 1) % m, ((i + 1) % N) * m + (j + 1) % m, ((i + 1) % N) * m + j) for i in range(N) for j in range(m)])
    So, Si = stadium(12.35, 2.75, 64), stadium(11.75, 2.15, 64); zs = np.r_[84, np.arange(90, 119.5, 3.2), 119.6]; R = [np.c_[So, np.full(64, z)] for z in zs] + [np.c_[(So + Si) / 2, np.full(64, 119.95)]] + [np.c_[Si, np.full(64, z)] for z in zs[::-1]] + [np.c_[(So + Si) / 2, np.full(64, 83.7)]]; N = len(R); part('wick_tube', 'brass').add(np.vstack(R), [(i * 64 + j, i * 64 + (j + 1) % 64, ((i + 1) % N) * 64 + (j + 1) % 64, ((i + 1) % N) * 64 + j) for i in range(N) for j in range(64)])
    # the wick: woven, its burnt edge uneven
    zs = np.linspace(82, WICK_TOP, 50); m = 72; S = stadium(11.35, 1.7, m); rows = []; bur = lambda x: .35 * np.sin(x * .9 + 1) + .22 * np.sin(x * 2.3) + .15 * np.sin(x * 5.1) - .010 * x * x * (np.abs(x) > 6)
    for z in zs: t = max(0, z - 119.5) / 3.1; s = S * (1, 1 - .25 * t); rows.append(np.c_[s, z + t * bur(s[:, 0])])
    rows += [np.c_[S * (.995, .68), zs[-1] + .25 + bur(S[:, 0])], np.c_[S * (.98, .5), zs[-1] + .45 + bur(S[:, 0])], np.c_[S * (.95, .2), zs[-1] + .55 + bur(S[:, 0])]]; V = np.vstack(rows + [np.array([[0, 0, 81.8], [0, 0, zs[-1] + .57 + bur(np.zeros(1))[0]]])]); N = len(rows); F = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(N - 1) for j in range(m)]; F += [(N * m, (j + 1) % m, j) for j in range(m)] 
    # top closed as a strip across, so that the long edge stays an edge
    k = (N - 1) * m; F += [(k + j, k + (j + 1) % m, k + (m // 2 - j - 1) % m, k + (m // 2 - j) % m) for j in range(-m // 4 + 1, m // 4)][:0]; F += [(N * m + 1, k + j, k + (j + 1) % m) for j in range(m)]; part('wick', 'wick').add(V, F)
    x, y = az(KNOB_AZ, 1); u = np.array([x, y, 0]); g = lambda V: np.stack([V[:, 2] * u[0] - V[:, 0] * u[1], V[:, 2] * u[1] + V[:, 0] * u[0], 91 + V[:, 1]], 1)
    p = part('wick_shaft', 'steel'); p.add(*wire(resample(np.array([u * 14, u * 66.5]) + (0, 0, 91), 2.5), 1.25, k=16))
    n_ = 224; Q, F = revolve(soft([(0, 64.2), (3, 64.2), (3.4, 64.6), (3.5, 66), (7.6, 66.3), (9.0, 66.7), (9.5, 67.4), (9.5, 69.2), (9.5, 71), (9.0, 71.8), (7.6, 72.1), (5.8, 71.5), (4, 71.2), (1.9, 71.3), (1.7, 72.4), (1.2, 72.7), (0, 72.8)], False), False, n_); r = np.hypot(Q[:, 0], Q[:, 1]); Q[:, :2] *= (1 + .016 * (r > 8.9) * np.cos(np.arctan2(Q[:, 1], Q[:, 0]) * 28))[:, None]; p = part('wick_knob', 'brass'); p.add(Q, F); p.map(g)

def globe():
    zs = [GLOBE_Z0, 103, 106, 113, 128, 148, 170, 200, 230, 252, 262, 267, GLOBE_Z1]; rs = [43.4, 43.6, 44.1, 47.0, 51.3, 53.0, 52.0, 48.2, 43.2, 38.6, 36.4, 35.8, 35.6]; f = PchipInterpolator(zs, rs); f2 = CubicSpline(np.array(zs)[[0, 3, 5, 7, 9, 12]], np.array(rs)[[0, 3, 5, 7, 9, 12]]); z = np.linspace(GLOBE_Z0 + 1, GLOBE_Z1 - 1.1, 110); r = f(z) * .75 + f2(z) * .25; r = np.convolve(np.r_[np.full(4, r[0]), r, np.full(4, r[-1])], np.ones(9) / 9, 'valid')
    th = np.interp(z, [99, 110, 150, 240, 262, 271], [3.0, 2.3, 1.9, 2.1, 2.5, 2.8]); out = np.stack([r, z], 1); N, _ = normals2(out); inn = out + N * th[:, None]; cap = lambda c, a, d: [c + a * math.cos(q) + d * math.sin(q) for q in np.linspace(0, math.pi, 10)[1:-1]]; ct, cb = (out[-1] + inn[-1]) / 2, (out[0] + inn[0]) / 2; Q = np.vstack([out, cap(ct, out[-1] - ct, np.array([0, 1.])), inn[::-1], cap(cb, inn[0] - cb, np.array([0, -1.0]))]); V, F = revolve(Q, True, 176)
    # blown, not turned: a little out of round, and it leans
    a = np.arctan2(V[:, 1], V[:, 0]); h = (V[:, 2] - 100) / 171; w = np.sin(np.clip(h, 0, 1) * math.pi); k = 1 + w * (.006 * np.sin(2 * a + .7 + h * 2) + .003 * np.sin(3 * a + h * 5) + .0016 * np.sin(5 * a - h * 14)); V[:, 0] *= k; V[:, 1] *= k; V[:, 0] += .5 * w; d = V[:, :2] / np.hypot(V[:, 0], V[:, 1])[:, None]; ins = np.arange(len(V)) // 176 >= 118; q = field(V * (1, 1, .55), 0, 12, 34, .075)[:, :1] + field(V * (1, 1, .4), 12, 24, 15, .012)[:, :1]; q2 = field(V * (1, 1, .55), 14, 26, 30, .075)[:, :1] + field(V * (1, 1, .4), 2, 12, 14, .012)[:, :1]; V[:, :2] += d * np.where(ins[:, None], q2, q) * w[:, None]; part('globe', 'glass').add(V, F); part('globe', 'glass').V = [V]; PARTS['globe'].F = F
    prof = fillet([(24.6, 96.2, 0), (24.8, 98, .7), (27, 98, .5), (43.2, 98, .4), (47.6, 98.2, .5), (48.2, 98.4, .4), (PLATE_R - 1, 98, .5), (PLATE_R, 97.6, .8), (PLATE_R + .2, 94.8, 0)], .8); L = np.linalg.norm(np.diff(prof, axis=0), axis=1).sum(); (V, F), L = spun_holes(prof, 48, [(0, 5.2, 0), (5.2, 8.8, 1.05), (8.8, 9.6, 0), (9.6, 13.4, 1.25), (13.4, 14.2, 0), (14.2, 18.2, 1.35), (18.2, L, 0)]); p = part('globe_plate', 'paint'); p.add(V, F)
    p.add(*spin(curlring(45.0, 98.1, 6.0), T, 160))
    p.add(*sweep(resample(np.array([(47., -14.6, 98.9), (52.5, -14.6, 98.9), (54.5, -14.6, 97.6), (63.5, -14.6, 97.6)]), 1.4), bar(9, 1.0), up=(0, 1, 0)))      # the lug the lever lifts
    prof = fillet([(28.6, 278.6, 0), (28.2, 272.4, 1.0), (33, 272.0, 1), (38.4, 272.0, 1.2), (39.2, 266.6, 0)], .9); prof = np.vstack([curl(prof[0], math.radians(95), .9, math.radians(-250))[::-1], prof]); part('globe_cap', 'paint').add(*spin(prof, T, 144))

def curlring(r, z, h): p = fillet([(r - .0, z, 0), (r, z + h, 0)], 1); return np.vstack([p, curl(p[-1], math.pi / 2, .8, -math.radians(240))])

def guard():
    p = part('guard_side_wires', 'steel')
    for s in (-1, 1): p.add(*wire(fillet([(s * 49.4, 0, 99.6, 0), (s * 60.2, .3 * s, 99.6, 4), (s * 60.0, -.3, 185, 60), (s * 59.7, .4, 267.2, 5), (s * 38.6, 0, 269.2, 0)], 2.2), 1.4, k=14))
    a = np.arange(180) * 2 * math.pi / 180; p = part('guard_rings', 'steel'); lo = np.stack([57.7 * np.cos(a), 57.7 * np.sin(a), 151 + .8 * np.sin(a + 1) + .35 * np.sin(3 * a)], 1); up = np.stack([57.5 * np.cos(a), 51.0 * np.sin(a), 229 + .9 * np.sin(a - .8) + .4 * np.sin(2 * a)], 1); p.add(*wire(lo, 1.05, True)); p.add(*wire(up, 1.05, True))
    p, q = part('guard_uprights', 'steel'), part('guard_solder', 'solder'); k = 0
    for d in (52, 130, 230, 308.5):
        b = math.radians(d); c, s_ = az(b, 1); w = np.array([c, s_, 0]); e = 1 / math.hypot(c / 57.5, s_ / 51.0); hz = lambda r, z: w * r + np.array([0, 0, z]); lean = np.array([-s_, c, 0]) * rng.uniform(-1.2, 1.2); P = fillet([(*hz(49.6, 99.45), 0), (*hz(56.6, 99.45), 4), (*hz(55.75, 151), 40), (*(hz(e - 1.95, 228.6) + lean), 3), (*(hz(e + 1.6, 232.2) + lean), 0)], 2.2); p.add(*wire(P, 1.0))
        q.add(*blob(hz(56.6, 151 + .8 * math.sin(math.atan2(w[1], w[0]) + 1)), 1.75, (1, 1, 1.35), 20, k, .20)); q.add(*blob(hz(e - .9, 229.4) + lean, 1.75, (1, 1, 1.3), 20, k + 20, .20)); k += 1
    for s in (-1, 1): q.add(*blob((s * 58.9, 0, 151.4), 2.0, (1, 1, 1.5), 20, k, .20)); q.add(*blob((s * 58.8, 0, 229.4), 2.0, (1, 1, 1.5), 20, k + 9, .20)); k += 1
    p = part('guides', 'steel')
    for s in (-1, 1): p.add(*wire(fillet([(s * 87.2, 2.0, 201, 0), (s * 70, 1.6, 201.4, 6), (s * 63.2, 1.3, 201.7, 1), (s * 61.6, 2.9, 201.9, 1.8), (s * 57.2, 2.9, 202.1, 2.2), (s * 57.2, -2.9, 202.3, 2.2), (s * 61.6, -2.9, 202.5, 1.8), (s * 63.2, -1.3, 202.7, 1), (s * 70, -1.4, 202.9, 6), (s * 87.2, -2.0, 203.2, 0)], 1.0), .85, k=10))

def lever():
    x, z = TUBE_X, 126.; p = part('lever_bracket', 'solder_paint'); p.add(*sweep(resample(np.array([(x - .3, -12.35, z - 13), (x - .3, -12.35, z + 11)]), 2), bar(12.5, 1.2), up=(1, 0, 0)))
    p = part('lever_pin', 'steel'); V, F = solid(soft([(0, -20.0 + 17.3), (2.2, -2.5), (3.4, -1.9), (3.9, -1.0), (3.9, -.35), (2.2, -.3), (2.2, 4.1), (0, 4.2)], False, .25), 40); p.add(np.stack([V[:, 0] + x, V[:, 2] - 16.35, V[:, 1] + z], 1), [f[::-1] for f in F])
    # the strap: cut from sheet, broad at the pivot, the thumb end curled forward
    P = fillet([(56.5, 0, 92.4, 0), (64, 0, 92.6, 6), (x - 9, 0, z - 14, 12), (x, 0, z, 14), (x + 1.6, 0, z + 34, 60), (x + 2.2, -1.2, z + 41, 6), (x + 2.4, -10.5, z + 47.5, 0)], 1.5); P[:, 1] -= 14.75; D = np.gradient(P, axis=0); D /= np.linalg.norm(D, axis=1)[:, None]; n = len(P); dp = np.linalg.norm(P - (x, -14.75, z), axis=1); e = np.arange(n) / n; w = 3.6 + 2.6 * np.exp(-(dp / 6.5) ** 2) + 1.6 * np.clip((e - .82) / .18, 0, 1) ** .8 - .3 * np.sin(e * 3)
    side = np.cross(D, np.array([0, 1., 0])); side /= np.linalg.norm(side, axis=1)[:, None]; nor = np.cross(side, D); S = bar(2, 1.0, .3); rows = []; ends = lambda i: min(1, math.sqrt(max(0, 1 - max(0, 1 - i * 1.5 / 3.4) ** 2)) + .04)
    for i in range(n): k = w[i] * min(ends(i + .15), ends(n - 1 - i + .15)); rows.append(P[i] + S[:, :1] * k * side[i] + S[:, 1:] * 1.2 * nor[i])
    m = len(S); V = np.vstack(rows + [rows[0].mean(0)[None], rows[-1].mean(0)[None]]); F = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(n - 1) for j in range(m)] + [(n * m, (j + 1) % m, j) for j in range(m)] + [(n * m + 1, (n - 1) * m + j, (n - 1) * m + (j + 1) % m) for j in range(m)]; part('lever', 'steel').add(V, F)

def head():
    # the bell: rolled edge, pressed step, shoulder, neck
    B = fillet([(BELL_R + .6, BELL_Z, 0), (BELL_R, BELL_Z + 5, 6), (BELL_R - .2, 308.5, 7), (58, 315.5, 5), (54, 315.8, 2), (50.5, 318.6, 2.5), (40, 322.2, 14), (31, 325.4, 5), (27.4, 327.4, 1.6), (26.5, 331, 0)], 1.7); B = np.vstack([curl(B[0], -math.pi / 2 - .05, 1.5, math.radians(285), 20)[::-1], B]); part('bell', 'paint').add(*spin(B, T, 192))
    c = [(CHIM_R + .2, 274.5, 0), (CHIM_R, 280, 4), (CHIM_R, 364.1, 0)]; P = fillet(c, 1.6); L = np.linalg.norm(np.diff(P, axis=0), axis=1).sum(); z0 = 274.5; a, b, h = 332.0 - z0, 338.6 - z0, 6.6; (V, F), L = spun_holes(P, 22, [(0, a, 0), (a, a + h, 2.15), (a + h, a + h + .8, 0), (a + h + .8, a + 2 * h + .8, 2.15), (a + 2 * h + .8, L, 0)]); part('chimney', 'paint').add(V, F)
    H = fillet([(0, 372.2, 0), (9, 371.8, 8), (17.5, 369.2, 5), (20.5, 366.4, 2.5), (24, 365.4, 2.5), (36, 358.2, 26), (45, 350.2, 10), (HOOD_R, HOOD_Z, 4), (HOOD_R + .2, HOOD_Z - 1.4, 0)], 1.6); H = np.vstack([H, curl(H[-1], -math.pi / 2, 1.45, -math.radians(285), 20)]); tilt = lambda V: np.c_[V[:, 0], V[:, 1], V[:, 2] + V[:, 0] * .012 - V[:, 1] * .008]; part('hood', 'paint').add(*spin(H, T, 176)).map(tilt)
    p = part('hood_rivets', 'paint')
    for d in (15, 135, 255): x, y = az(math.radians(d), 31.2); p.add(*blob((x, y, 361.5), 3.1, (1, 1, .50), 20, d, .03))
    p.map(tilt)
    # a strap over a small ring; the ring leans in it
    p = part('top_strap', 'paint'); p.add(*sweep(fillet([(-9.5, 0, 371.7, 0), (-4.2, 0, 372.7, 1.2), (-3.0, 0, 377.2, 2.0), (3.0, 0, 377.2, 2.0), (4.2, 0, 372.7, 1.2), (9.5, 0, 371.7, 0)], .8), bar(6.5, .8), up=(0, 1, 0))).map(tilt)
    a = np.arange(72) * 2 * math.pi / 72; R = 9.2; V, F = wire(np.stack([0 * a, R * np.cos(a), R * np.sin(a) + R], 1), 1.05, True); t = math.radians(17); V = np.stack([V[:, 0] * math.cos(t) + V[:, 2] * math.sin(t) - .5, V[:, 1], -V[:, 0] * math.sin(t) + V[:, 2] * math.cos(t) + 373.85], 1); part('top_ring', 'steel').add(V, F)

def bail():
    p = part('bail_ears', 'solder_paint')
    # a strap with a punched hole: along v up, u across y
    for s in (-1, 1):
        pth = fillet([(TUBE_X + 8.2, 243, 0), (TUBE_X + 8.9, 252, 3), (TUBE_X + 13.6, 257.8, 3), (TUBE_X + 14.0, 273, 0)], 1.2); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pth, axis=0), axis=1))]; N, _ = normals2(pth); W = 14.6; hv = np.interp(BAIL_Z, pth[:, 1], L)
        f = lambda u, v, s=s: np.array([s * np.interp(v, L, pth[:, 0]), (u - 1.5) * s * -W / 3 * (1 if v < hv else math.sqrt(max(.18, 1 - ((v - hv) / 8.6) ** 2))), np.interp(v, L, pth[:, 1]) + max(0, v - L[-1]) + min(0, v)]); nf = lambda u, v, s=s: np.array([s * np.interp(v, L, N[:, 0]), 0, np.interp(v, L, N[:, 1])]) * -1
        vs = [(0 + hv0, hv0 + (hv - 2.6) / 14, 0, 0) for hv0 in np.arange(14) * (hv - 2.6) / 14] + [(hv - 2.6, hv + 2.6, None, W / 3)] + [(hv + 2.6 + k * (L[-1] - hv - 2.6) / 4, hv + 2.6 + (k + 1) * (L[-1] - hv - 2.6) / 4, 0, 0) for k in range(4)]
        V, F = strap_hole(f, nf, vs, 2.05, 1.1); p.add(V, F)
    x0 = TUBE_X + 11.9; z = BAIL_Z - .13; top = 470.2; r = BAIL_X
    arch = [(r * math.copysign(abs(math.cos(t)) ** .92, math.cos(t)), 0, 352 + (top - 352) * abs(math.sin(t)) ** .92) for t in np.linspace(0, math.pi, 90)]; arch = [(x + 1.6 * math.exp(-((x - 40) / 28) ** 2), y + 2.2 * math.sin(x / 60 + .6) - 1.2, zz - 2.8 * math.exp(-((abs(x) - 17) / 7) ** 2) + 1.0 * math.exp(-(x / 9) ** 2)) for x, y, zz in arch]; leg = lambda s: [(s * x0, 0, z, 0), (s * r, 0, z, 4.5), (s * (r + .5), .2, 300, 60)]
    A = np.array(arch); R_ = fillet(leg(1) + [(A[0][0], A[0][1], A[0][2], 0)], 1.6); L_ = fillet(leg(-1) + [(A[-1][0], A[-1][1], A[-1][2], 0)], 1.6)[::-1]; P = np.vstack([R_[:-1], resample(A, 2.4), L_[1:]])
    # take the corners out of the joints of the path
    for _ in range(6): k = slice(22, -22); Q = P.copy(); Q[1:-1] = (P[:-2] + 2 * P[1:-1] + P[2:]) / 4; P[k] = Q[k]
    p = part('bail', 'steel'); p.add(*wire(P, BAIL_R, k=16))
    for s in (-1, 1): V, F = solid([(0, -.9), (2.2, -.7), (2.9, 0), (2.2, .7), (0, .9)], 24); p.add(np.stack([V[:, 2] + s * (x0 - .3), V[:, 0], V[:, 1] + z], 1), F if s > 0 else F)

def strap_hole(f, nf, rows, rh, t):
    """Three cells wide, the middle one of one row with a hole."""
    V, F, seen = [], [], {}; e = .2
    def at(u, v, off, key):
        if key not in seen: seen[key] = len(V); V.append(f(u, v) + nf(u, v) * off)
        return seen[key]
    K = lambda u, v, l: (round(u * 1000), round(v * 1000), l); P0 = [(k / 4, 0) for k in range(4)] + [(1, k / 4) for k in range(4)] + [(1 - k / 4, 1) for k in range(4)] + [(0, 1 - k / 4) for k in range(4)]; bord = {}
    def quad(q):
        F.append(tuple(q))
    for v0, v1, h, cw in rows:
        vv = [v0 + (v1 - v0) * k / 4 for k in range(5)] if h is None else [v0, v1]
        for c in range(3):
            if h is None and c == 1:
                cv = (v0 + v1) / 2; loops = []
                for l, (off, dr) in enumerate(((t / 2, None), (t / 2, e), (t / 2 - e, 0), (-t / 2 + e, 0), (-t / 2, e), (-t / 2, None))):
                    Lp = []
                    for x, y in P0:
                        if dr is None: u, v = c + x, v0 + y * (v1 - v0)
                        else: a = math.atan2((y - .5) * (v1 - v0), (x - .5) * cw); u, v = c + .5 + (rh + dr) * math.cos(a) / cw, cv + (rh + dr) * math.sin(a)
                        Lp.append(at(u, v, off, K(u, v, 0 if off > 0 else 1) if dr is None else (l, x, y)))
                    loops.append(Lp)
                for A, B in zip(loops[:-1], loops[1:]): [quad((A[k], A[(k + 1) % 16], B[(k + 1) % 16], B[k])) for k in range(16)]
            else:
                for a, b in zip(vv[:-1], vv[1:]):
                    for q in range(4):
                        u0, u1 = c + q / 4, c + (q + 1) / 4
                        for s, off in ((0, t / 2), (1, -t / 2)): I = [at(u, v, off, K(u, v, s)) for u, v in ((u0, a), (u1, a), (u1, b), (u0, b))]; quad(I if s == 0 else I[::-1])
    # outer border: a rounded wall
    vs = sorted({round(v, 6) for r in rows for v in ([r[0] + (r[1] - r[0]) * k / 4 for k in range(5)] if r[2] is None else r[:2])}); us = [k / 4 for k in range(13)]; loop = [(u, vs[0]) for u in us] + [(3, v) for v in vs[1:]] + [(u, vs[-1]) for u in us[::-1][1:]] + [(0, v) for v in vs[::-1][1:-1]]; n = len(loop)
    def mid(i, w): u, v = loop[i]; h = 1.05 / np.linalg.norm(f(3, v) - f(0, v)); return at(u + (h if u == 3 else -h if u == 0 else 0), v + (.35 if v == vs[-1] else -.35 if v == vs[0] else 0), w * t * .19, ('m', w, i))
    for i in range(n):
        j = (i + 1) % n; (u0, v0), (u1, v1) = loop[i], loop[j]; q = [(at(u0, v0, t / 2, K(u0, v0, 0)), at(u1, v1, t / 2, K(u1, v1, 0))), (mid(i, 1), mid(j, 1)), (mid(i, -1), mid(j, -1)), (at(u0, v0, -t / 2, K(u0, v0, 1)), at(u1, v1, -t / 2, K(u1, v1, 1)))]
        for (a0, a1), (b0, b1) in zip(q[:-1], q[1:]): F.append((a1, a0, b0, b1))
    return np.array(V), F

def flame():
    z0, h = 121.6, 33.0; m = 40; rows = []; ts = np.r_[0, .012, .03, np.linspace(.06, .97, 40), .99]
    for t in ts:
        w = np.interp(t, [0, .03, .12, .25, .4, .55, .7, .82, .91, .97, 1], [10.2, 11.0, 11.9, 12.3, 11.9, 10.5, 8.2, 5.7, 3.3, 1.5, .3]); d = np.interp(t, [0, .03, .15, .35, .6, .8, .93, 1], [1.5, 2.5, 4.2, 5.0, 4.2, 2.9, 1.5, .3]); rows.append(np.c_[oval(w, d, m, 1.75) * (1 + .05 * np.sin(np.arange(m) * 2 * math.pi / m + 4 * t)[:, None]) + (1.5 * t ** 1.5 + .35 * math.sin(t * 7), .3 * math.sin(t * 3)), np.full(m, z0 + h * t)])
    for k in (1, 2): 
        W = rows; rows = [W[0]] + [(W[i - 1] + 2 * W[i] + W[i + 1]) / 4 for i in range(1, len(W) - 1)] + [W[-1]]
    V = np.vstack(rows + [[rows[0].mean(0) - (0, 0, .3)], [rows[-1].mean(0) + (0, 0, .5)]]); N = len(rows); part('flame', 'flame').add(V, [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(N - 1) for j in range(m)] + [(N * m, (j + 1) % m, j) for j in range(m)] + [(N * m + 1, (N - 1) * m + j, (N - 1) * m + (j + 1) % m) for j in range(m)])

# ================================================================ into Blender
def make():
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; col = bpy.data.collections.new('LANTERN'); sc.collection.children.link(col)
    for f in (tank, filler, tubes, chamber, burner, globe, guard, lever, head, bail, flame): f()
    import bmesh; obs = []; low = 1e9; W = {}
    for p in PARTS.values(): W[p.name] = uneven(np.vstack(p.V)); low = min(low, W[p.name][:, 2].min())
    for p in PARTS.values():
        V = (W[p.name] - (0, 0, low)) / 1000; me = bpy.data.meshes.new(p.name); me.from_pydata(V.tolist(), [], p.F); bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.calc_volume(signed=True) < 0 and bmesh.ops.reverse_faces(bm, faces=bm.faces); bm.to_mesh(me); bm.free(); me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool)); me.update()
        o = bpy.data.objects.new(p.name, me); col.objects.link(o); o['mat'] = p.mat; obs.append(o)
    return sc, col, obs, low

# ================================================================ what time did to it: one number per point for each cause
def gauss(x, c, w): return np.exp(-((x - c) / w) ** 2)
def smooth01(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def causes(name, P, N):
    """edge comes from the shape. Here: wet (water stood there), drip (it ran down), soot, oil, hand. P in mm."""
    x, y, z = P.T; r = np.hypot(x, y); o = np.zeros(len(P)); wet, drip, soot, oil, hand = o + .06, o.copy(), o.copy(), o.copy(), o.copy(); fx, fy = az(FILL_AZ, 76.5)
    if name in ('tank', 'tank_seam'):
        wet += .62 * np.exp(-np.clip(z - 1.5, 0, 99) / 5.5) + .42 * gauss(z, 48.5, 3) + .22 * gauss(z, 41, 2.2) + .20 * gauss(z, 15, 2.2) + .25 * (name == 'tank_seam'); drip += np.clip((z - 8) / 38, 0, 1) ** 1.3 * (z < 47) * .9
        d = np.abs(np.angle(np.exp(1j * (np.arctan2(x, -y) - FILL_AZ)))); oil += np.exp(-(d / .20) ** 2) * (.4 + .6 * np.clip(z / 50, 0, 1)) * .9
    if name == 'tank_top': wet += .48 * gauss(r, 45, 4) + .30 * gauss(r, 68.5, 3.5) + .5 * gauss(r, 95.5, 4); oil += np.exp(-(np.hypot(x - fx, y - fy) / 23) ** 2) + .5 * gauss(r, 47, 8)
    if name.startswith('filler'): oil += .8; wet += .15
    if name.startswith('tube_') and name[5:] in 'LR': wet += .35 * gauss(z, 64, 9) + .30 * smooth01(250, 238, z) * smooth01(215, 240, z) + .35 * gauss(np.abs(x), 66, 5) * (z > 200) + .22 * gauss(np.abs(x), 45, 6); drip += smooth01(120, 245, z) * (z < 262) * .7 + .4 * gauss(z, 285, 14)
    if name in ('tube_solder', 'tube_saddles', 'bail_ears', 'lever_bracket'): wet += .30
    if name == 'air_chamber': wet += .30 * smooth01(70, 61, z) + .35 * smooth01(83, 90, z); soot += .1 * (z > 84)
    if name == 'bell': wet += .52 * np.exp(-np.clip(z - 277, 0, 99) / 5) + .42 * gauss(r, 53, 4) + .40 * gauss(r, 29, 4); drip += smooth01(284, 307, z) * (r > 60) * .85; soot += np.where((N[:, 2] < -.3) & (z > 285), .5, .55 * smooth01(50, 28, r) + .2 * smooth01(64, 45, r))
    if name == 'hood': wet += .22 + .5 * np.exp(-np.clip(z - 343, 0, 99) / 4) + .30 * gauss(r, 20, 3) + .2 * gauss(r, 5, 6); drip += .5 * smooth01(46, 26, r); soot += np.where(N[:, 2] < -.05, 1., .5 * smooth01(352, 344, z))
    if name == 'chimney': wet += .5; soot += .75
    if name in ('hood_rivets', 'top_strap'): wet += .22
    if name == 'globe_cap': wet += .35; soot += .6
    if name == 'globe_plate': wet += .30 + .25 * smooth01(47, 53, r); soot += .16 + .36 * smooth01(47, 26, r)
    if name == 'burner_cone': soot += smooth01(108, 121.0, z) * .55 + .50
    if name == 'wick_tube': soot += .8
    if name == 'bail': hand += np.exp(-(x / 34) ** 2) * (z > 300); wet += .25 * smooth01(290, 262, z)
    if name == 'wick_knob': hand += .8
    if name == 'lever': hand += smooth01(160, 170, z); wet += .2
    if name in ('guard_side_wires', 'guard_uprights', 'guard_rings'): wet += .30 * smooth01(110, 99, z) + .1; soot += .3 * smooth01(250, 270, z)
    if name != 'globe':
        for c, w, h in KNOCKS: wet += h * np.exp(-(np.linalg.norm(P - np.array(c), axis=1) / w) ** 2)
    return dict(wet=wet, drip=drip, soot=soot, oil=oil, hand=hand)

def put(me, name, v): a = me.attributes.new(name, 'FLOAT', 'POINT'); a.data.foreach_set('value', np.asarray(v, np.float32))

def measure(obs, low):
    """Edges (from the curvature of the mesh) and corners (how much is near by), point for point."""
    solids = [o for o in obs if o['mat'] not in ('glass', 'flame')]; V, F, n = [], [], 0
    for o in solids:
        me = o.data; co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); V.append(co.reshape(-1, 3)); F += [tuple(q + n for q in p.vertices) for p in me.polygons]; n += len(me.vertices)
    tree = BVHTree.FromPolygons(np.vstack(V).tolist(), F); q = np.random.default_rng(5); k = 18; g = (np.arange(k) + .5) / k; ph = np.arange(k) * 2.39996; H = np.stack([np.sqrt(g) * np.cos(ph), np.sqrt(g) * np.sin(ph), np.sqrt(1 - g)], 1)
    for o in obs:
        me = o.data; m = len(me.vertices); co = np.empty(m * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3) * 1000; N = np.empty(m * 3); me.vertices.foreach_get('normal', N); N = N.reshape(-1, 3); E = np.empty(len(me.edges) * 2, int); me.edges.foreach_get('vertices', E); E = E.reshape(-1, 2)
        a, b = E[:, 0], E[:, 1]; d = co[a] - co[b]; L2 = (d * d).sum(1) + 1e-9; cur = np.full(m, -9.); np.maximum.at(cur, a, 2 * (d * N[a]).sum(1) / L2); np.maximum.at(cur, b, -2 * (d * N[b]).sum(1) / L2)
        edge = smooth01(.12, .55, cur)
        for _ in range(2): s, c = edge.copy(), np.ones(m); np.add.at(s, a, edge[b]); np.add.at(s, b, edge[a]); np.add.at(c, a, 1); np.add.at(c, b, 1); edge = s / c
        put(me, 'edge', edge); P = co + (0, 0, low); C = causes(o.name, P, N)
        for nm, v in C.items(): put(me, nm, v)
        ao = np.ones(m)
        if o in solids and o['mat'] != 'wick':
            T1 = np.cross(N, np.where(np.abs(N[:, 2:]) < .9, (0, 0, 1.), (1., 0, 0))); T1 /= np.linalg.norm(T1, axis=1)[:, None] + 1e-12; T2 = np.cross(N, T1); S = (co + N * .06) / 1000; far = .016
            for i in range(m):
                D = H[:, :1] * T1[i] + H[:, 1:2] * T2[i] + H[:, 2:] * N[i]; p = S[i]; h = 0
                for dd in D:
                    t = tree.ray_cast(p, dd, far)[3]
                    if t is not None: h += 1 - t / far * .5
                ao[i] = 1 - h / k
            for _ in range(1): s, c = ao.copy(), np.ones(m); np.add.at(s, a, ao[b]); np.add.at(s, b, ao[a]); np.add.at(c, a, 1); np.add.at(c, b, 1); ao = s / c
        put(me, 'ao', ao)
        if o['mat'] == 'glass': rr = np.hypot(co[:, 0], co[:, 1]); put(me, 'inner', (N[:, 0] * co[:, 0] + N[:, 1] * co[:, 1] < 0).astype(float))

# ================================================================ materials
class M:
    """A few words for building node trees: numbers and sockets go in, sockets come out."""
    def __init__(s, name):
        s.m = bpy.data.materials.new(name); s.m.use_nodes = True; s.t = s.m.node_tree; [s.t.nodes.remove(q) for q in list(s.t.nodes)]; s.out = s.n('ShaderNodeOutputMaterial'); s.co = s.n('ShaderNodeTexCoord').outputs['Object']; s.A = {}
    def n(s, kind, **kw):
        q = s.t.nodes.new(kind); [setattr(q, k, v) for k, v in kw.items()]; return q
    def set(s, sock, v):
        if isinstance(v, bpy.types.NodeSocket): s.t.links.new(v, sock)
        elif isinstance(v, tuple) and len(v) == 3 and sock.type == 'RGBA': sock.default_value = (*v, 1)
        else: sock.default_value = v
    def math(s, op, a, b=0., c=None, clamp=False): q = s.n('ShaderNodeMath', operation=op, use_clamp=clamp); s.set(q.inputs[0], a); s.set(q.inputs[1], b); c is not None and s.set(q.inputs[2], c); return q.outputs[0]
    def add(s, *v): 
        a = v[0]
        for b in v[1:]: a = s.math('ADD', a, b)
        return a
    def mul(s, *v):
        a = v[0]
        for b in v[1:]: a = s.math('MULTIPLY', a, b)
        return a
    def inv(s, a): return s.math('SUBTRACT', 1., a)
    def step(s, a, b, x, lo=0., hi=1.): q = s.n('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP'); s.set(q.inputs['Value'], x); s.set(q.inputs['From Min'], a); s.set(q.inputs['From Max'], b); s.set(q.inputs['To Min'], lo); s.set(q.inputs['To Max'], hi); return q.outputs['Result']
    def attr(s, name):
        if name not in s.A: s.A[name] = s.n('ShaderNodeAttribute', attribute_name=name).outputs['Fac']
        return s.A[name]
    def noise(s, mm, detail=4., rough=.55, stretch=None, dist=0., shift=0.):
        """Noise whose spots are about `mm` millimetres wide, around 0.5."""
        v = s.co
        if stretch or shift: q = s.n('ShaderNodeMapping'); s.set(q.inputs['Vector'], s.co); q.inputs['Scale'].default_value = stretch or (1, 1, 1); q.inputs['Location'].default_value = (shift, shift * .7, shift * 1.3); v = q.outputs[0]
        q = s.n('ShaderNodeTexNoise'); s.set(q.inputs['Vector'], v); q.inputs['Scale'].default_value = 500. / mm; q.inputs['Detail'].default_value = detail; q.inputs['Roughness'].default_value = rough; q.inputs['Distortion'].default_value = dist; return q.outputs[0]
    def mix(s, f, a, b): q = s.n('ShaderNodeMix', data_type='RGBA'); s.set(q.inputs[0], f); s.set(q.inputs[6], a); s.set(q.inputs[7], b); return q.outputs[2]
    def shader(s, f, a, b): q = s.n('ShaderNodeMixShader'); s.set(q.inputs[0], f); s.t.links.new(a, q.inputs[1]); s.t.links.new(b, q.inputs[2]); return q.outputs[0]
    def bump(s, mm):
        """Heights in millimetres."""
        q = s.n('ShaderNodeBump'); q.inputs['Strength'].default_value = 1; q.inputs['Distance'].default_value = .001; s.set(q.inputs['Height'], mm); return q.outputs[0]
    def bsdf(s, **kw):
        q = s.n('ShaderNodeBsdfPrincipled'); [s.set(q.inputs[k.replace('_', ' ')], v) for k, v in kw.items()]; return q.outputs[0]
    def end(s, sh, where='Surface'): s.t.links.new(sh, s.out.inputs[where]); return s.m

def rust_colour(m):
    a, b = m.noise(9, 6, .65), m.noise(2.2, 5, .7); c = m.mix(m.step(.34, .66, a), (.060, .022, .010), (.190, .066, .020)); c = m.mix(m.mul(m.step(.52, .70, b), .75), c, (.330, .130, .036)); return m.mix(m.mul(m.step(.55, .38, b), .6), c, (.028, .013, .009))

def finish(m, col, rough, metal, height, dust=.5, sooty=1.):
    """Dirt in the corners, dust on what looks up, soot: the same for everything."""
    ao, soot = m.attr('ao'), m.attr('soot'); n1, n2 = m.noise(14, 7, .70, shift=.31), m.noise(3, 4, .6, shift=.77)
    dirt = m.mul(m.step(.80, .38, m.add(ao, m.mul(m.math('SUBTRACT', n1, .5), .5))), .72); col = m.mix(dirt, col, (.034, .025, .018)); rough = m.math('MAXIMUM', rough, m.mul(dirt, .78)); metal = m.mul(metal, m.inv(dirt))
    g = m.n('ShaderNodeNewGeometry'); z = m.n('ShaderNodeSeparateXYZ'); m.set(z.inputs[0], g.outputs['Normal']); d = m.mul(m.step(.45, 1.0, z.outputs[2]), m.step(.34, .66, m.add(m.mul(n1, .6), m.mul(n2, .4))), dust); col = m.mix(d, col, (.235, .200, .150)); rough = m.add(m.mul(rough, m.inv(d)), m.mul(d, .92)); metal = m.mul(metal, m.inv(d))
    k = m.mul(m.step(.08, .92, m.add(soot, m.mul(m.math('SUBTRACT', n1, .5), 1.1), m.mul(m.math('SUBTRACT', n2, .5), .5))), m.step(0., .1, soot), .94 * sooty); col = m.mix(k, col, (.0085, .0078, .0072)); rough = m.add(m.mul(rough, m.inv(k)), m.mul(k, .93)); metal = m.mul(metal, m.inv(k)); height = m.add(height, m.mul(n2, k, .06))
    return m.end(m.bsdf(Base_Color=col, Roughness=rough, Metallic=metal, Normal=m.bump(height)))

def paint(name='paint', more=0.):
    m = M(name); edge, wet, drip, oil = [m.attr(q) for q in ('edge', 'wet', 'drip', 'oil')]; half = lambda a, k: m.mul(m.math('SUBTRACT', a, .5), k)
    big, mid, small, fine = m.noise(42, 3, .5), m.noise(13, 5, .6), m.noise(4.2, 4, .6), m.noise(1.1, 3, .6)
    scr = m.mul(m.step(.685, .72, m.noise(5, 2, .5, (1.0, 1.0, .07), shift=.4)), .16); scr = m.add(scr, m.mul(m.step(.70, .73, m.noise(3.2, 2, .5, (.10, 1.0, .9), shift=2.9)), .13))
    scr = m.add(scr, m.mul(m.step(.63, .69, fine), m.step(.50, .64, mid), .32))      # pits, in swarms
    c = m.add(m.mul(edge, .40), m.mul(wet, .60), half(big, 1.0), half(mid, 1.2), half(small, .75), half(fine, .25), scr, .070 + more)
    bare = m.step(.405, .425, c); rust = m.step(.455, .56, m.add(c, half(small, .5), m.mul(wet, .10)))
    # the coat: chalky where the sun got at it, darker in blotches
    g = m.mix(m.step(.32, .68, m.add(m.mul(big, .5), m.mul(mid, .5))), (.029, .082, .062), (.060, .132, .100)); g = m.mix(m.mul(m.step(.44, .66, m.add(m.noise(24, 6, .72, shift=1.7), half(fine, .40))), .40), g, (.150, .205, .165)); g = m.mix(m.mul(m.step(.56, .72, small), .22), g, (.016, .043, .036))
    # stained by rust near the chips, and in runs
    run = m.noise(5.5, 3, .55, (1, 1, .045), dist=.15); runs = m.mul(m.step(.52, .66, run), drip, m.step(.36, .60, m.noise(30, 2, .5, shift=2.2))); stain = m.math('MINIMUM', m.add(m.mul(m.step(.24, .42, c), .52), m.mul(runs, .85)), .92); g = m.mix(stain, g, m.mix(m.step(.35, .65, mid), (.085, .038, .018), (.165, .072, .028)))
    steel = m.mix(m.step(.35, .65, small), (.150, .142, .130), (.300, .290, .272)); col = m.mix(bare, g, steel); col = m.mix(rust, col, rust_colour(m))
    ro = m.add(.235, m.mul(m.step(.3, .7, mid), .19), m.mul(stain, .22), half(fine, .12)); ro = m.mix(bare, ro, m.add(.36, m.mul(small, .25))) if False else m.add(m.mul(ro, m.inv(bare)), m.mul(bare, m.add(.34, m.mul(small, .22)))); ro = m.add(m.mul(ro, m.inv(rust)), m.mul(rust, .90))
    k = m.mul(m.step(.16, .55, m.add(oil, half(mid, .9))), .92); col = m.mix(m.mul(k, .62), col, (.020, .014, .008)); ro = m.add(m.mul(ro, m.inv(k)), m.mul(k, m.add(.20, m.mul(mid, .22))))
    metal = m.mul(bare, m.inv(rust), .92)
    h = m.add(m.mul(m.inv(bare), .085), m.mul(m.noise(1.3, 2, .5), .012), m.mul(big, .25), m.mul(rust, fine, .13), m.mul(rust, small, .16)); return finish(m, col, ro, metal, h)

def steel():
    m = M('steel_wire'); edge, wet, hand = [m.attr(q) for q in ('edge', 'wet', 'hand')]; big, mid, fine = m.noise(26, 4, .6), m.noise(5, 5, .65), m.noise(1.0, 3, .6); half = lambda a, k: m.mul(m.math('SUBTRACT', a, .5), k)
    c = m.add(.40, m.mul(wet, .5), half(big, 1.3), half(mid, .9), m.mul(hand, -.45)); rust = m.step(.42, .60, c); col = m.mix(m.step(.32, .68, mid), (.150, .140, .128), (.330, .318, .300)); col = m.mix(m.mul(m.step(.25, .45, c), .55), col, (.105, .062, .036)); col = m.mix(rust, col, rust_colour(m)); col = m.mix(m.mul(hand, .5), col, (.44, .42, .39))
    ro = m.add(m.mul(m.inv(rust), m.add(.40, m.mul(mid, .22), m.mul(hand, -.14))), m.mul(rust, .88)); return finish(m, col, ro, m.mul(m.inv(rust), .95), m.add(m.mul(rust, fine, .11), m.mul(mid, .05)), .3)

def brass():
    m = M('brass'); edge, hand = m.attr('edge'), m.attr('hand'); big, mid, fine = m.noise(16, 5, .6), m.noise(4, 5, .65), m.noise(1.1, 3, .6); half = lambda a, k: m.mul(m.math('SUBTRACT', a, .5), k)
    t = m.step(.24, .72, m.add(.60, half(big, 1.3), half(mid, .9), m.mul(edge, -.20), m.mul(hand, -.10))); col = m.mix(t, (.46, .295, .125), (.105, .062, .030)); v = m.mul(m.step(.60, .70, m.noise(6, 5, .7, shift=3.1)), m.step(.95, .6, m.attr('ao')), .8); col = m.mix(v, col, (.095, .200, .150))
    ro = m.add(.31, m.mul(t, .27), m.mul(v, .35), half(fine, .12)); return finish(m, col, ro, m.mul(m.inv(v), m.add(1., m.mul(t, -.12))), m.add(m.mul(mid, .06), m.mul(fine, .012), m.mul(v, .05)), .10)

def solder():
    m = M('solder'); a, b = m.noise(4, 4, .6), m.noise(1, 3, .6); col = m.mix(m.step(.35, .65, a), (.075, .070, .064), (.22, .213, .205)); return finish(m, col, m.add(.42, m.mul(a, .3)), .85, m.add(m.mul(a, .12), m.mul(b, .02)), .35)

def wick(low):
    m = M('wick'); z = m.n('ShaderNodeSeparateXYZ'); m.set(z.inputs[0], m.co); a, b = m.noise(1.6, 4, .6), m.noise(5, 3, .6); h = m.add(z.outputs[2], m.mul(m.math('SUBTRACT', a, .5), .0016)); top = (WICK_TOP - low) / 1000; burnt = m.step(top - .0032, top - .0014, h); col = m.mix(m.step(.3, .7, b), (.30, .235, .150), (.46, .385, .27)); col = m.mix(burnt, col, (.010, .008, .007))
    X = m.math('SINE', m.mul(z.outputs[0], 6283 / 1.05)); Z = m.math('SINE', m.mul(z.outputs[2], 6283 / .95)); sh = m.bsdf(Base_Color=col, Roughness=m.add(.86, m.mul(a, .12)), Normal=m.bump(m.add(m.mul(X, Z, .11), m.mul(a, .08)))); return m.end(sh)

def glass(low):
    """Clear glass with a film on it: soot and heat bloom inside, dust and finger marks outside. For shadow rays it is simply clear, so that the flame lights what stands round it."""
    m = M('globe_glass'); inner, z = m.attr('inner'), m.n('ShaderNodeSeparateXYZ'); m.set(z.inputs[0], m.co); h = m.step(.0989, .2713, z.outputs[2]); half = lambda a, k: m.mul(m.math('SUBTRACT', a, .5), k); hh = m.math('DIVIDE', m.math('SUBTRACT', z.outputs[2], .0989), .1724)
    big, mid, small = m.noise(38, 2, .55), m.noise(11, 5, .62), m.noise(2.4, 3, .62); streak = m.noise(7, 3, .6, (1, 1, .12))
    soot = m.step(.33, .92, m.add(m.mul(hh, .92), half(big, .42), half(streak, .34), half(mid, .12))); soot = m.mul(m.math('POWER', soot, 1.2), .88, inner)
    low_ = m.step(.16, 0., hh); dust = m.add(.008, m.mul(m.step(.38, .72, mid), .022), m.mul(m.step(.52, .72, streak), .035), m.mul(low_, .10), m.mul(m.step(.60, .72, small), .022), m.mul(m.step(.66, .74, small), .13)); dust = m.mul(dust, m.add(.35, m.mul(m.inv(inner), .65)))
    g = m.bsdf(Base_Color=(.965, .985, .97), Roughness=m.add(.004, m.mul(mid, .012)), Transmission_Weight=1., IOR=1.50)
    def film(col, tr):
        a, b = m.n('ShaderNodeBsdfDiffuse'), m.n('ShaderNodeBsdfTranslucent'); m.set(a.inputs[0], col); m.set(b.inputs[0], col); return m.shader(tr, a.outputs[0], b.outputs[0])
    sh = m.shader(dust, g, film((.46, .42, .35), .55)); sh = m.shader(soot, sh, film((.030, .018, .010), .35)); clear = m.n('ShaderNodeBsdfTransparent'); m.set(clear.inputs[0], (.90, .91, .89)); lp = m.n('ShaderNodeLightPath'); return m.end(m.shader(lp.outputs['Is Shadow Ray'], sh, clear.outputs[0]))

FLAME_POWER, FLAME_GLOW = .66, .27
def flame_mat(low):
    """The flame has no skin: it is glowing gas, thicker in the middle. Blue and nearly empty at its foot, a dark core over the wick, then yellow."""
    m = M('flame_gas'); s = m.n('ShaderNodeSeparateXYZ'); m.set(s.inputs[0], m.co); z0, h = (121.6 - low) / 1000, .033; t = m.math('DIVIDE', m.math('SUBTRACT', s.outputs[2], z0), h); x = m.math('ABSOLUTE', m.math('SUBTRACT', s.outputs[0], .0003))
    r = m.n('ShaderNodeValToRGB'); e = r.color_ramp.elements; e[0].position, e[0].color = 0, (.10, .22, 1, 1); e[1].position, e[1].color = 1, (1, .22, .025, 1)
    for p, c in ((.05, (.24, .26, .62, 1)), (.13, (1, .46, .09, 1)), (.42, (1, .56, .105, 1)), (.70, (1, .43, .055, 1))): q = e.new(p); q.color = c
    m.set(r.inputs[0], t); core = m.mul(m.step(.0085, .003, x), m.step(.30, .10, t)); st = m.add(m.mul(m.step(.03, .27, t), m.step(1.0, .50, t, .07, 1.), 1350.), 55.); st = m.mul(st, m.add(1., m.mul(core, -.72)), FLAME_GLOW, m.add(1., m.mul(m.n('ShaderNodeLightPath').outputs['Is Reflection Ray'], -.5)))      # its mirror image on the smoked wall of the globe is weaker
    v = m.n('ShaderNodeEmission'); m.set(v.inputs[0], r.outputs[0]); m.set(v.inputs[1], st); return m.end(v.outputs[0], 'Volume')

def dress(sc, col, obs, low):
    measure(obs, low); Z = dict(paint=paint(), solder_paint=paint('paint_on_solder', .06), steel=steel(), brass=brass(), solder=solder(), wick=wick(low), glass=glass(low), flame=flame_mat(low))
    for o in obs: o.data.materials.append(Z[o['mat']]); del o['mat']
    # The light the flame gives, in two lamps on the same spot: one for dull surfaces, one for the shine on metal and paint.
    # The second leaves the globe out, so that the glass mirrors the flame itself and not a lamp.
    out = bpy.data.collections.new('LANTERN_globe_no_shine'); out.objects.link(bpy.data.objects['globe'])
    for nm in ('flame_light', 'flame_shine'):
        l = bpy.data.lights.new(nm, 'POINT'); l.energy = FLAME_POWER; l.color = (1, .50, .17); l.shadow_soft_size = .0075; o = bpy.data.objects.new(nm, l); o.location = (0, 0, (138 - low) / 1000); o.visible_camera = False; o.visible_transmission = False; col.objects.link(o)
        if nm == 'flame_light': o.visible_glossy = False
        else: o.visible_diffuse = False; o.light_linking.receiver_collection = out; out.collection_objects[0].light_linking.link_state = 'EXCLUDE'

if __name__ == '__main__':
    sc, col, obs, low = make()
    if '--grey' not in sys.argv: dress(sc, col, obs, low)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'model.blend')); print('triangles', sum(len(p.vertices) - 2 for o in obs for p in o.data.polygons), 'objects', len(obs))
