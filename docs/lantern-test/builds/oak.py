"""An old hurricane oil lantern, made from nothing. Run: python build.py  ->  model.blend next to this file.
Metres, standing on z = 0, middle at x = y = 0, front towards -Y. Everything is code: shape, wear and colours."""
import os, sys, math, random
import numpy as np, bpy
from mathutils import Vector, Matrix, noise
from mathutils.bvhtree import BVHTree
HERE = os.path.dirname(os.path.abspath(__file__)); GREY = '--grey' in sys.argv
bpy.ops.wm.read_factory_settings(use_empty=True); random.seed(7); RNG = np.random.default_rng(7); pi = math.pi; sin, cos = math.sin, math.cos

# ------------------------------------------------------------ the numbers of this lantern
T = .0006                                   # sheet metal
TANK_R, TANK_H = .0925, .0600               # wall, top of the shoulder
DRUM_R, DRUM_Z0, DRUM_Z1 = .0360, .0600, .0868
TUBE_X, TUBE_A, TUBE_B = .0905, .0102, .0120    # where the side tubes stand, half thickness in x and in y
ARM_LOW, ARM_ELBOW, ARM_HIGH = .0715, .3200, .3330
PLATE_Z = .0876; GLOBE_Z0, GLOBE_H = PLATE_Z + .0004, .1715
BELL_Z = GLOBE_Z0 + GLOBE_H + .0004; HOOD_Z0, HOOD_Z1 = .2865, .3525
BAIL_Z, BAIL_X, BAIL_TOP = .2860, .1070, .4384; WIRE = .0016
LEVER_Y, LEVER_Z, CRANK = .0060, .1500, .0135
WICK_AZ = math.radians(54); EW = np.array([sin(WICK_AZ), -cos(WICK_AZ), 0]); NW = np.array([cos(WICK_AZ), sin(WICK_AZ), 0])
FILL_AZ, FILL_R = math.radians(8), .0625

# ------------------------------------------------------------ tools for shapes
class Part:
    def __init__(s): s.V, s.F, s.n = [], [], 0
    def add(s, V, F, turn=True):
        V = np.asarray(V, float); F = [tuple(f) for f in F]
        if turn:
            vol = 0.
            for f in F:
                a = V[f[0]]
                for i in range(1, len(f) - 1): vol += np.dot(a, np.cross(V[f[i]], V[f[i + 1]]))
            if vol < 0: F = [f[::-1] for f in F]
        s.V.append(V); s.F += [tuple(i + s.n for i in f) for f in F]; s.n += len(V); return s
    def verts(s): return np.vstack(s.V)
PARTS = {}
def part(n): return PARTS.setdefault(n, Part())

def fillet(P, R, step=.0025, da=11):
    """Polyline with rounded corners. P points (2 or 3 numbers), R a radius for each (ends ignored)."""
    P = [np.asarray(p, float) for p in P]; R = [R] * len(P) if np.isscalar(R) else R; out = [P[0]]
    def line(q):
        d = np.linalg.norm(q - out[-1]); n = max(1, int(math.ceil(d / step)));
        if d > 1e-7: a = out[-1]; out.extend(a + (q - a) * k / n for k in range(1, n + 1))
    for i in range(1, len(P) - 1):
        a, b = P[i - 1] - P[i], P[i + 1] - P[i]; la, lb = np.linalg.norm(a), np.linalg.norm(b); a, b = a / la, b / lb; ang = math.acos(np.clip(a @ b, -1, 1)); turn = pi - ang
        if turn < .02 or R[i] <= 0: line(P[i]); continue
        t = min(R[i] / math.tan(ang / 2), .48 * la, .48 * lb); r = t * math.tan(ang / 2); m = (a + b) / np.linalg.norm(a + b); c = P[i] + m * r / sin(ang / 2); u = P[i] + a * t - c; u /= np.linalg.norm(u); w = P[i] + b * t - c; w = w - u * (w @ u); w /= np.linalg.norm(w)
        line(P[i] + a * t); n = max(2, int(math.ceil(math.degrees(turn) / da))); out.extend(c + r * (u * cos(turn * k / n) + w * sin(turn * k / n)) for k in range(1, n + 1))
    line(P[-1]); return np.array(out)

def curl(p, head, r, side, sweep=290, n=12):
    """A rolled edge: from p, heading `head` (degrees in the r,z plane), curling with radius r to the left (+1) or right (-1)."""
    h = math.radians(head); c = np.array(p) + r * side * np.array([-sin(h), cos(h)]); a0 = math.atan2(p[1] - c[1], p[0] - c[0]); return [c + r * np.array([cos(a0 + side * math.radians(sweep) * k / n), sin(a0 + side * math.radians(sweep) * k / n)]) for k in range(1, n + 1)]

def spin(C, n):
    """Centre line (r, z) turned round z: a grid K x n x 3."""
    a = np.arange(n) * 2 * pi / n; C = np.asarray(C); return np.stack([C[:, :1] * np.cos(a), C[:, :1] * np.sin(a), np.repeat(C[:, 1:2], n, 1)], -1)

def rings(G, closed):
    K, n = G.shape[:2]; F = []
    for k in range(K if closed else K - 1):
        q = (k + 1) % K
        for j in range(n): i = (j + 1) % n; F.append((k * n + j, k * n + i, q * n + i, q * n + j))
    return F

def sheet(p, G, t=T, bump=None, M=None):
    """A sheet of thickness t whose middle is the grid G (closed round, open at both ends): closed skin with round edges."""
    d1 = np.gradient(G, axis=0); d2 = np.roll(G, -1, 1) - np.roll(G, 1, 1); N = np.cross(d2, d1); N /= np.linalg.norm(N, axis=2, keepdims=True) + 1e-12
    if bump is not None: G = G + N * bump[..., None]
    A, B = G + N * t / 2, G - N * t / 2
    def end(k, s):
        D = G[k] - G[k + (1 if s < 0 else -1)]; D /= np.linalg.norm(D, axis=1, keepdims=True) + 1e-12; return [G[k] + t / 2 * (N[k] * cos(a) + D * sin(a)) for a in (pi / 4, pi / 2, 3 * pi / 4)]
    L = np.concatenate([A, np.array(end(-1, 1)), B[::-1], np.array(end(0, -1))[::-1]]); V = L.reshape(-1, 3)
    if M is not None: V = V @ np.array(M)[:3, :3].T + np.array(M)[:3, 3]
    p.add(V, rings(L, True)); return p

def solid(p, C, n, M=None, shape=None):
    """A closed profile (r, z) round z, starting and ending near the axis."""
    G = spin(C, n)
    if shape: G = shape(G)
    V = G.reshape(-1, 3); F = rings(G, False); F += [tuple(range(n)), tuple(range(len(V) - n, len(V)))[::-1]]
    if M is not None: V = V @ np.array(M)[:3, :3].T + np.array(M)[:3, 3]
    # both caps must turn the right way: the first follows the ring order backwards
    F[-2], F[-1] = F[-2][::-1], F[-1][::-1]; p.add(V, F); return p

def frames(P, closed=False, up=None):
    P = np.asarray(P); n = len(P); D = (np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else np.gradient(P, axis=0); D /= np.linalg.norm(D, axis=1, keepdims=True); u = np.array(up if up is not None else ((0, 0, 1) if abs(D[0][2]) < .9 else (1, 0, 0)), float); u -= D[0] * (u @ D[0]); u /= np.linalg.norm(u); U = [u]
    for i in range(1, n): u = U[-1] - D[i] * (U[-1] @ D[i]); U.append(u / np.linalg.norm(u))
    U = np.array(U); return D, U, np.cross(D, U)

def sweep(p, P, r, n=12, closed=False, sec=None, up=None):
    """A wire or bar along P. r: number or one per point. sec(k, angle) -> (a, b) for any other section."""
    P = np.asarray(P, float); D, U, W = frames(P, closed, up); r = np.full(len(P), r) if np.isscalar(r) else np.asarray(r); a = np.arange(n) * 2 * pi / n; G = []
    for k in range(len(P)):
        if sec: x, y = sec(k, a)
        else: x, y = r[k] * np.cos(a), r[k] * np.sin(a)
        G.append(P[k] + x[:, None] * U[k] + y[:, None] * W[k])
    if closed:
        G = np.array(G); best = min(range(n), key=lambda s: np.linalg.norm(np.roll(G[0], s, 0) - G[-1]));
        for k in range(len(P)): s = best * (k / (len(P) - 1)) if len(P) > 1 else 0; G[k] = P[k] + sum(np.outer(q, v) for q, v in ((r[k] * np.cos(a - s * 2 * pi / n), U[k]), (r[k] * np.sin(a - s * 2 * pi / n), W[k])))
        p.add(G.reshape(-1, 3), rings(G, True)); return p
    def cap(k, s):
        o = []
        for q in (25, 50, 72): x = math.radians(q); o.append(P[k] + s * D[k] * r[k] * sin(x) + (G[k] - P[k]) * cos(x))
        return o
    if sec is None: G = cap(0, -1)[::-1] + G + cap(-1, 1)
    G = np.array(G); V = G.reshape(-1, 3); F = rings(G, False) + [tuple(range(n))[::-1], tuple(range(len(V) - n, len(V)))]; p.add(V, F); return p

def smooth_path(P, step=.0015):
    """A soft curve near the points (cubic B-spline, passes the ends)."""
    P = [np.asarray(q, float) for q in P]; P = [2 * P[0] - P[1]] + P + [2 * P[-1] - P[-2]]; out = []
    for i in range(1, len(P) - 2):
        a, b, c, d = P[i - 1:i + 3]; n = max(2, int(np.linalg.norm(c - b) / step))
        for k in range(n): t = k / n; out.append(((1 - t) ** 3 * a + (3 * t ** 3 - 6 * t * t + 4) * b + (-3 * t ** 3 + 3 * t * t + 3 * t + 1) * c + t ** 3 * d) / 6)
    out.append(P[-2]); return np.array(out)

def perforated(p, before, r0z0, r1z1, after, m, rows, hole, t=T, turn=0.):
    """Sheet turned round z with real round holes. before/after: (r, z) of the plain rows on both sides of the holes."""
    k = 16; dirs = [2 * pi * i / k for i in range(k)]; V, F, idx = [], [], {}
    (r0, z0), (r1, z1) = r0z0, r1z1; h = math.hypot(r1 - r0, z1 - z0) / rows
    def at(u, r, z): a = 2 * pi * u / m + turn; return (r * cos(a), r * sin(a), z)
    def pt(u, v, tag=None):
        key = (round((u % m) * 1000) % (m * 1000), round(v * 1000), tag)
        if key not in idx:
            if tag is None: s = v / rows; q = (r0 + (r1 - r0) * s, z0 + (z1 - z0) * s)
            else: q = tag
            idx[key] = len(V); V.append(at(u, *q))
        return idx[key]
    for i in range(m):
        for j in range(rows):
            w = 2 * pi * (r0 + (r1 - r0) * (j + .5) / rows) / m; B, M_, H = [], [], []
            for d in dirs:
                c, s = cos(d), sin(d); q = .5 / max(abs(c), abs(s)); b = (q * c, q * s); e = (hole / w * c, hole / h * s); g = tuple(e[x] + .35 * (b[x] - e[x]) for x in (0, 1))
                B.append(pt(i + .5 + b[0], j + .5 + b[1])); M_.append(pt(i + .5 + g[0], j + .5 + g[1])); H.append(pt(i + .5 + e[0], j + .5 + e[1]))
            for x in range(k): y = (x + 1) % k; F.append((B[x], B[y], M_[y], M_[x])); F.append((M_[x], M_[y], H[y], H[x]))
    us = [i + d for i in range(m) for d in (0, .293, .5, .707)]
    for side, L in ((0, before[::-1]), (rows, after)):
        prev = [pt(u, side) for u in us]
        for q in L:
            cur = [pt(u, side, tuple(q)) for u in us]; F += [(prev[x], prev[(x + 1) % len(us)], cur[(x + 1) % len(us)], cur[x]) if side else (cur[x], cur[(x + 1) % len(us)], prev[(x + 1) % len(us)], prev[x]) for x in range(len(us))]; prev = cur
    me = bpy.data.meshes.new('tmp'); me.from_pydata(V, [], F); o = bpy.data.objects.new('tmp', me); bpy.context.scene.collection.objects.link(o)
    s = o.modifiers.new('s', 'SOLIDIFY'); s.thickness = t; s.offset = 0; b = o.modifiers.new('b', 'BEVEL'); b.width = t * .24; b.segments = 2; b.limit_method = 'ANGLE'; b.angle_limit = math.radians(50)
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh(); p.add([v.co[:] for v in e.vertices], [tuple(f.vertices) for f in e.polygons]); bpy.data.objects.remove(o); return p

def blob(p, at, r, flat=(1, 1, 1), M=None, n=18, rough=.42):
    """A lump of solder."""
    C = [(r * sin(a), -r * cos(a)) for a in np.linspace(.12, pi - .12, n // 2 + 3)]; G = spin(C, n) * np.array(flat); V = G.reshape(-1, 3); s = random.random() * 99
    V = V * np.array([[1 + rough * noise.noise(Vector(v) / r * 1.1 + Vector((s, s, 0)))] for v in V])
    if M is not None: V = V @ np.array(M)[:3, :3].T
    F = rings(G, False) + [tuple(range(n))[::-1], tuple(range(len(V) - n, len(V)))]; p.add(V + np.array(at), F)

def axis_to(at, d):
    return Matrix.Translation(Vector(at)) @ Vector(d).to_track_quat('Z', 'Y').to_matrix().to_4x4()
def wob(x, s, seed): return noise.noise(Vector((x * s, seed * 3.7, seed)))
def dent(G, list_):
    """bump map for sheet(): dents given as (angle, z, wide, deep) plus the small unevenness of old sheet metal."""
    a = np.arctan2(G[..., 1], G[..., 0]); r = np.hypot(G[..., 0], G[..., 1]); H = np.zeros(a.shape); D = np.zeros(G.shape)
    for q, z, w, d in list_: x = np.abs((a - math.radians(q - 90) + pi) % (2 * pi) - pi) * r; h = d * np.exp(-((x / w) ** 2 + ((G[..., 2] - z) / w) ** 2)); D += h[..., None] * np.stack([-.9 * np.cos(a), -.9 * np.sin(a), np.full(a.shape, -.4)], -1)
    f = np.vectorize(lambda x, y, z: noise.noise(Vector((x, y, z)) * 34) * .00022 + noise.noise(Vector((x, y, z)) * 90 + Vector((5, 0, 0))) * .00007); H = f(G[..., 0], G[..., 1], G[..., 2]); G += D; return H      # dents push the whole edge, rolled rims too

# ------------------------------------------------------------ the tank
c = curl((.0977, .0032), -80, .0013, -1)[::-1]
prof = list(fillet([(.0977, .0032), (.0962, .0072), (.0926, .0098), (.0924, .0118), (.0940, .0128), (.0940, .0148), (.0923, .0158), (.0923, .0405), (.0941, .0415), (.0941, .0442), (.0918, .0468), (.0840, .0512), (.0660, .0555), (.0585, .0568), (.0565, .0582), (.0460, .0594), (.0360, .0600), (.0180, .0600)],
      [0, .003, .002, .0008, .0008, .0008, .0008, .0015, .0010, .0012, .004, .012, .01, .002, .002, .01, .005, 0], step=.0022))
G = spin(c + prof, 224); H = dent(G, [(-52, .031, .017, .0016), (22, .026, .024, .0011), (71, .034, .013, .0012), (150, .028, .03, .0016), (-20, .054, .016, .0009), (48, .0135, .011, .0009), (-75, .008, .012, .0012), (-140, .03, .02, .0012)])
a = np.arctan2(G[..., 1], G[..., 0]); seam = np.exp(-((a - math.radians(62)) / .018) ** 2) * ((G[..., 2] > .0158) & (G[..., 2] < .041) & (np.arange(len(G)) > 14)[:, None]); H += seam * .0005   # lap seam, on the right behind
sheet(part('tank'), G, T, H)
sheet(part('tank'), spin(fillet([(.0928, .0112), (.0900, .0092), (.0870, .0084), (.0200, .0080), (.0010, .0080)], .002, step=.006), 96), T)
# filler: neck and cap, leaning outwards like the shoulder it sits on
FP = np.array([FILL_R * sin(FILL_AZ), -FILL_R * cos(FILL_AZ), .0555]); FD = np.array([0, -.12, .99]); FM = axis_to(FP, FD)
sheet(part('filler_neck'), spin(fillet([(.0165, -.0006), (.0125, .0004), (.0108, .0016), (.0108, .0106)], [0, .002, .002, 0], step=.001), 56), .0007, M=FM)
CP = curl((.0148, .0042), -90, .0007, 1, 260, 8)[::-1] + list(fillet([(.0148, .0042), (.0148, .0108), (.0142, .0124), (.0128, .0126), (.0112, .0112), (.0040, .0108), (.0006, .0110)], [0, .001, .001, .0008, .001, .002, 0], step=.0008)); G = spin(CP, 160); g = np.arctan2(G[..., 1], G[..., 0]); z = G[..., 2]
H = .00042 * np.cos(g * 32) * np.clip((z - .0050) / .0012, 0, 1) * np.clip((.0117 - z) / .0012, 0, 1) * (np.hypot(G[..., 0], G[..., 1]) > .0145); sheet(part('filler_cap'), G, .0007, H, FM)
# ------------------------------------------------------------ air chamber, side tubes, feet
C = fillet([(.0405, .0601), (.0368, .0607), (.0360, .0625), (.0360, .0655), (.0369, .0666), (.0360, .0677), (.0360, .0845), (.0350, .0865), (.0325, .0868)], [0, .001, .001, .0008, .0008, .0008, .0012, .0012, 0], step=.0015); G = spin(C, 144); sheet(part('air_chamber'), G, T, dent(G, []) * .6)
SH = NW * -.0052 + np.array([0, 0, .0765]); BUSH = axis_to(SH + EW * .0345, EW); sheet(part('air_chamber'), spin(fillet([(.0062, .0008), (.0046, .0012), (.0030, .0022), (.0030, .0052)], .0008, step=.0006), 36), .0008, M=BUSH)

KNOCKS = {-1: ((.219, .008, .0022, 5.1), (.108, .010, .0015, 4.6), (.262, .009, .0011, 3.6)), 1: ((.176, .009, .0024, 3.9), (.245, .007, .0014, 2.6), (.135, .011, .0013, 5.0))}      # where they were hit: height, width, depth, angle
def tube_path(s):
    w = .0007 * s; P = fillet([(s * .0310, 0, ARM_LOW), (s * TUBE_X, 0, ARM_LOW + .0005), (s * (TUBE_X - .0005), 0, ARM_ELBOW), (s * .0300, 0, ARM_HIGH)], [0, .031, .036, 0], step=.0011, da=2.0); q = np.clip((P[:, 2] - .10) / .19, 0, 1); P[:, 0] += s * .0016 * np.sin(pi * q) ** 2 + w * np.sin(2 * pi * q); P[:, 1] += .0012 * s * np.sin(pi * q) ** 2; return P
def tube(name, s):
    P = tube_path(s); D = np.gradient(P, axis=0); L = np.linalg.norm(D, axis=1); D /= L[:, None]; K = np.gradient(D, axis=0) / L[:, None]; k = np.linalg.norm(K, axis=1); k = np.convolve(np.pad(k, 6, 'edge'), np.ones(13) / 13, 'valid'); S = np.cumsum(L); up = np.array([0, 1., 0]); D_, U, W = frames(P, up=up)
    mid = np.array([s * .05, 0, .2])
    def sec(i, a):
        inn = np.sign(W[i] @ (mid - P[i])) or 1; f = np.clip(np.sin(a) * inn, 0, 1) ** 1.3; b = min(1, k[i] / 24); cr = .0014 * b * f * (.5 + .5 * np.cos(2 * pi * S[i] / .0058)) + .0006 * b * f      # pressed creases inside the bends
        seam = .00075 * np.exp(-((a - (.62 if inn > 0 else 2 * pi - .62)) / .075) ** 2); lump = .00018 * wob(S[i], 38, 3 + s) + .0001 * wob(S[i], 120, 9 + s); knock = sum(dp * np.exp(-((P[i][2] - zz) / wd) ** 2) * np.exp(-(((a - aa + pi) % (2 * pi) - pi) / .62) ** 2) for zz, wd, dp, aa in KNOCKS[s]); q = seam - cr + lump - knock; return (TUBE_B + q) * np.cos(a), (TUBE_A + q) * np.sin(a)
    sweep(part(name), P, .01, 56, sec=sec, up=up)
tube('tube_left', -1); tube('tube_right', 1)
def joint(s, R, zc, slope, r=.0013):      # solder where a tube enters a drum
    a = np.arange(72) * 2 * pi / 72; y = (TUBE_B + .0002) * np.cos(a); z = zc + (TUBE_A + .0002) * np.sin(a); x = np.sqrt((R + .0002) ** 2 - y ** 2); z = z + slope * (x - .030); P = np.stack([s * x, y, z], 1); rr = [r * (1 + .45 * wob(q, 1.3, R * 100 + s) + .25 * wob(q, 3.1, 4 + s + zc * 50)) for q in range(72)]; w = np.hanning(9); rr = np.convolve(np.pad(rr, 4, 'wrap'), w / w.sum(), 'valid'); sweep(part('solder'), P, rr, 10, closed=True)
for s in (-1, 1):
    joint(s, DRUM_R, ARM_LOW, 0); joint(s, DRUM_R, ARM_HIGH, -.215, .0012)
    # a folded saddle: sheet bent like a small bridge between shoulder and tube
    P = fillet([(s * .0800, 0, .0508), (s * .0772, 0, .0535), (s * .0750, 0, .0612), (s * .0600, 0, .0612), (s * .0575, 0, .0570), (s * .0535, 0, .0582)], .0018, step=.0012, da=15); w, h = .0085, .0007
    sweep(part('tube_feet'), P, .001, 28, sec=lambda i, a: (np.sign(np.cos(a)) * (w - h) * (np.abs(np.cos(a)) > .2) + h * np.cos(a) + 0 * a, h * np.sin(a)), up=(0, 1, 0))
    blob(part('solder'), (s * .0675, -.0088, .0618), .0030, (1.7, .7, .55)); blob(part('solder'), (s * .0668, .0090, .0618), .0030, (1.6, .7, .55))
# ------------------------------------------------------------ burner
sheet(part('burner_collar'), spin(fillet([(.0205, .0606), (.0172, .0606), (.0168, .0590), (.0168, .0660)], .0008, step=.0015), 72), .0010)
def stadium(L, r, n=72):
    per = 4 * L + 2 * pi * r; out = []
    for i in range(n):
        s = per * i / n
        for ln, f in ((pi * r / 2, lambda q: (L + r * cos(q / r), r * sin(q / r))), (2 * L, lambda q: (L - q, r)), (pi * r, lambda q: (-L - r * sin(q / r), r * cos(q / r))), (2 * L, lambda q: (-L + q, -r)), (pi * r / 2, lambda q: (L + r * sin(q / r), -r * cos(q / r)))):
            if s <= ln: out.append(f(s)); break
            s -= ln
        else: out.append((L + r, 0.))
    return np.array(out)
def world(xy, z): return xy[:, :1] * EW + xy[:, 1:2] * NW + np.array([0, 0, 1.]) * (z if np.ndim(z) == 0 else np.asarray(z)[:, None])
G = np.array([world(stadium(.0095, .0019), z) for z in np.linspace(.0585, .1062, 22)]); sheet(part('burner_body'), G, .0005)
sheet(part('burner_body'), spin(fillet([(.0130, .0800), (.0170, .0800), (.0190, .0838), (.0357, .0838)], .001, step=.0015), 96), .0006); sheet(part('burner_body'), spin(fillet([(.0163, .0640), (.0163, .0800), (.0128, .0806)], .001, step=.002), 72), .0008)
ca = np.arange(96) * 2 * pi / 96; circ = np.stack([np.cos(ca), np.sin(ca)], 1); slot = stadium(.0095, .0050, 96); L = []
for q in fillet([(.0300, .0842), (.0288, .0850), (.0286, .0925), (.0280, .0935), (.0287, .0946), (.0280, .0985), (.0252, .1040), (.0205, .1083), (.0160, .1108)], [0, .0008, .0006, .0006, .0006, .004, .009, .009, 0], step=.0009): L.append(world(circ * q[0], q[1]))
for b in (.18, .38, .58, .76, .9, 1.): r = .0160; L.append(world(circ * r * (1 - b) + slot * b, .1108 + .0020 * math.sin(b * pi / 2) + (.0003 if b == 1 else 0)))
L.append(world(slot * .985, .1136)); G = np.array(L); sheet(part('burner_cone'), G, .0005, dent(G, []) * .4)
# the wick: woven cotton, ragged at the top
WN = 176; wickring = stadium(.0095, .00152, WN); rib = np.stack([np.ones(WN), 1 + .035 * np.cos(np.arange(WN) * 2 * pi / 8)], 1); WI = range(WN)
L = []; top = np.array([.1080 + .0006 * wob(i, .27, 2) + .0003 * wob(i, .85, 5) for i in WI])
for q in np.linspace(0, 1, 26): L.append(world(wickring * rib, .0600 + (top - .0600) * q))
for k, dz in ((.985, .00012), (.93, .00030), (.84, .00045), (.70, .00058), (.45, .00068), (.12, .00070)): L.append(world(wickring * rib * np.array([.6 + .4 * k, k]), top + dz + .0003 * (1 - k) * np.array([wob(i, .6, k * 9) for i in WI])))
G = np.array(L); V = G.reshape(-1, 3); part('wick').add(V, rings(G, False) + [tuple(range(WN))[::-1], tuple(range(len(V) - WN, len(V)))])
# axle: spur wheels against the wick, knurled knob outside
sweep(part('wick_shaft'), [SH + EW * q for q in np.linspace(-.0095, .0675, 40)], .0013, 14); KM = lambda q: axis_to(SH + EW * q, EW)
def teeth(n, d): return lambda G: G * np.stack([1 + d * np.cos(np.arctan2(G[..., 1], G[..., 0]) * n) * (np.hypot(G[..., 0], G[..., 1]) > .0024)] * 2 + [np.ones(G.shape[:2])], -1)
for q in (-.006, .005): solid(part('wick_shaft'), [(.0008, -.0006), (.0030, -.0006), (.0036, -.0003), (.0036, .0003), (.0030, .0006), (.0008, .0006)], 80, KM(q), teeth(10, .12))
CP = fillet([(.0004, -.0016), (.0030, -.0016), (.0034, -.0004), (.0062, -.0006), (.0075, -.0017), (.0090, -.0017), (.0093, -.0013), (.0093, .0013), (.0090, .0017), (.0075, .0017), (.0062, .0004), (.0034, .0006), (.0030, .0022), (.0004, .0022)], [0] + [.0004] * 12 + [0], step=.0006, da=30)
G_ = teeth(36, .022); solid(part('wick_shaft'), CP, 216, KM(.0655), lambda G: G * np.stack([1 + .022 * np.cos(np.arctan2(G[..., 1], G[..., 0]) * 36) * (np.hypot(G[..., 0], G[..., 1]) > .0086)] * 2 + [np.ones(G.shape[:2])], -1))
# ------------------------------------------------------------ globe, plate, frame, bell
rim = [tuple(q) for q in fillet([(.0425, PLATE_Z), (.0466, PLATE_Z), (.0484, PLATE_Z + .0020), (.0490, PLATE_Z + .0062)], [0, .001, .0015, 0], step=.0012)][1:] + [tuple(q) for q in curl((.0490, PLATE_Z + .0062), 85, .0009, -1, 270, 8)]
lip = [tuple(q) for q in fillet([(.0303, PLATE_Z + .0034), (.0305, PLATE_Z + .0008), (.0314, PLATE_Z)], .0007, step=.0008)][:-1]
perforated(part('globe_plate'), lip, (.0314, PLATE_Z), (.0425, PLATE_Z), rim, 22, 1, .0030, .0005)
for s in (-1, 1): sheet(part('globe_plate'), spin(fillet([(.0016, 0), (.0034, 0)], 0, step=.001), 24) + np.array([s * .0525, 0, PLATE_Z + .0022]), .0008); sweep(part('globe_plate'), [(s * .0478, 0, PLATE_Z + .0022), (s * .0502, 0, PLATE_Z + .0022)], .0022, 14, sec=lambda i, a: (.0022 * np.cos(a), .0005 * np.sin(a)), up=(0, 1, 0))
z0 = GLOBE_Z0; o = [(.0437, 0), (.0438, .010), (.0452, .020), (.0510, .038), (.0549, .056), (.0553, .070), (.0532, .090), (.0488, .113), (.0436, .134), (.0385, .150), (.0360, .160), (.0357, .1715)]
OUT = smooth_path([(r, z0 + z) for r, z in o], .0022); D = np.gradient(OUT, axis=0); D /= np.linalg.norm(D, axis=1, keepdims=True); NN = np.stack([D[:, 1], -D[:, 0]], 1); th = np.interp(OUT[:, 1], [z0, z0 + .06, z0 + .1715], [.0026, .0019, .0025]); INN = OUT - NN * th[:, None]
def lipround(a, b, d): m, h = (a + b) / 2, np.linalg.norm(a - b) / 2; u = (a - b) / np.linalg.norm(a - b); return [m + h * (u * cos(q) + np.array(d) * sin(q)) for q in np.linspace(0, pi, 10)[1:-1]]
OUT = OUT + 0; hh = th[0] / 2; OUT[:, 1] = z0 + hh + (OUT[:, 1] - z0) * (GLOBE_H - 2 * hh) / GLOBE_H; INN[:, 1] = z0 + hh + (INN[:, 1] - z0) * (GLOBE_H - 2 * hh) / GLOBE_H
C = np.array(list(OUT) + lipround(OUT[-1], INN[-1], (0, 1)) + list(INN[::-1]) + lipround(INN[0], OUT[0], (0, -1))); G = spin(C, 144)
for k in range(len(G)):      # blown glass is a little uneven, more in the belly than at the rims
    b = math.sin(pi * np.clip((C[k, 1] - z0) / GLOBE_H, 0, 1)); inner = len(OUT) + 4 < k < len(OUT) + len(INN) + 8
    for j in range(144): v = Vector(G[k, j]); q = 1 + b * (.006 * noise.noise(v * 17) + .0035 * noise.noise(v * 45 + Vector((3, 0, inner * 7)))); G[k, j, 0] *= q; G[k, j, 1] *= q
part('globe').add(G.reshape(-1, 3), rings(G, True)); GLASS_IN = (len(OUT) + 4, len(OUT) + len(INN) + 8, 144)
BZ = BELL_Z + .00025
C = curl((.0392, BZ - .0072), -90, .0009, 1, 280, 8)[::-1] + list(fillet([(.0392, BZ - .0072), (.0388, BZ - .0012), (.0375, BZ), (.0335, BZ), (.0318, BZ + .0016), (.0285, BZ + .0120), (.0258, BZ + .0190), (.0255, .3060)], [0, .002, .0012, .001, .002, .01, .008, 0], step=.0014)); G = spin(C, 120); sheet(part('globe_bell'), G, .0005, dent(G, []) * .4)
def frame_x(z): return np.interp(z, [.089, .100, .115, .155, .175, .205, .235, .2535], [.0535, .0592, .0608, .0614, .0613, .0585, .0500, .0412])
for s in (-1, 1):
    zz = np.linspace(.0960, .2520, 14); P = [(s * .0525, 0, .0868), (s * .0525, 0, .0905)] + [(s * frame_x(z), .0006 * wob(z, 40, s), z) for z in zz] + [(s * .0410, 0, .2572), (s * .0385, 0, BZ + .0014), (s * .0352, 0, BZ + .0012)]; sweep(part('globe_frame'), smooth_path(P, .0016), .0013, 12)
py = LEVER_Y - CRANK * cos(math.radians(48)); pz = LEVER_Z - CRANK * sin(math.radians(48))
a = np.arange(40) * 2 * pi / 40; ey = np.sign(np.cos(a)) * .0040 + .0026 * np.cos(a); sweep(part('globe_frame'), np.stack([np.full(40, -.0638), py + .0002 + -.0012 + np.where(np.abs(np.cos(a)) < 1e-9, 0, ey), pz + .0026 * np.sin(a)], 1), .0009, 8, closed=True)
for s in (-1, 1):       # staples on the tubes: the frame slides in them
    z = .196; P = fillet([(s * .0835, .0026, z), (s * .0572, .0028, z), (s * .0560, 0, z), (s * .0572, -.0028, z), (s * .0835, -.0026, z)], [0, .0024, .0018, .0024, 0], step=.0015, da=18); sweep(part('globe_guides'), P, .0009, 10); blob(part('solder'), (s * .0818, 0, z), .0030, (.45, 1.3, .8))
# ------------------------------------------------------------ hood
C = curl((.0522, HOOD_Z0 + .0022), -80, .0013, 1, 280, 10)[::-1] + list(fillet([(.0522, HOOD_Z0 + .0022), (.0508, HOOD_Z0 + .0052), (.0475, HOOD_Z0 + .0072), (.0445, HOOD_Z0 + .0135), (.0400, HOOD_Z0 + .0180), (.0370, HOOD_Z0 + .0200), (.0360, HOOD_Z0 + .0225), (.0360, .3115), (.0371, .3125), (.0360, .3135), (.0360, .3472), (.0368, .3482), (.0350, HOOD_Z1 - .0008), (.0320, HOOD_Z1), (.0293, HOOD_Z1), (.0285, HOOD_Z1 - .002), (.0285, .2900)],
     [0, .003, .002, .008, .004, .002, .002, .0006, .0007, .0006, .0006, .001, .0015, .001, .001, .001, 0], step=.0016)); G = spin(C, 144); H = dent(G, [(35, .2905, .010, .0014), (-25, .296, .014, .0010), (0, .33, .012, .0010), (170, .292, .012, .0016)]); H[len(C) - 42:] *= .1; G[len(C) - 42:] = spin(C, 144)[len(C) - 42:]; sheet(part('canopy'), G, T, H)
perforated(part('canopy_neck'), [(.0306, .3515), (.0306, .3530), (.0302, .3538)], (.0300, .3545), (.0300, .3630), [(.0300, .3655), (.0300, .3685), (.0300, .3712)], 22, 1, .0026, T, .1)
C = curl((.0452, .3588), -85, .0013, 1, 280, 10)[::-1] + list(fillet([(.0452, .3588), (.0448, .3612), (.0412, .3662), (.0345, .3702), (.0325, .3704), (.0308, .3722), (.0190, .3766), (.0165, .3766), (.0148, .3778), (.0014, .3786)], [0, .003, .006, .004, .001, .002, .006, .001, .001, 0], step=.0014)); G = spin(C, 144); H = dent(G, [(40, .366, .011, .0013), (-60, .360, .009, .0016), (-10, .374, .012, .0008)]); sheet(part('cap'), G, T, H)
solid(part('cap_rivet'), list(fillet([(.0003, .3755), (.0013, .3755), (.0013, .3786), (.0036, .3786), (.0036, .3798), (.0020, .3810), (.0003, .3811)], [0, .0004, .0004, .0004, .0009, .001, 0], step=.0005, da=22)), 28)
# ------------------------------------------------------------ guard wires, lever, bail
def guard(name, f):     # f = -1 front, +1 back
    for w, s in enumerate((-1, 1)):
        zu, zd = (.2370, .1230) if f < 0 else (.2340, .1260); xt = TUBE_X + .0004; y0 = f * (TUBE_B + .0014) ; off = .0033 * w; P = [(s * xt, y0, zu + .013), (s * xt, y0, zu + .007), (s * xt, y0 * 1.02, zu + .001), (s * (xt - .004), f * .0190, zu - .004)]
        n = 9
        for i in range(n): t = math.radians(24 + (156 - 24) * i / (n - 1)); q = i / (n - 1); P.append((s * .0835 * cos(t), f * (.0655 * math.sin(t) + off * math.sin(pi * q) + .0010 * wob(i, .7, w + f + 5)), zu - .006 + (zd - zu + .012) * (q + .035 * math.sin(2 * pi * q)) + .0012 * wob(i, .9, w * 2 + f)))
        P += [(-s * (xt - .004), f * .0190, zd + .004), (-s * xt, y0 * 1.02, zd - .001), (-s * xt, y0, zd - .007), (-s * xt, y0, zd - .013)]
        sweep(part(name), smooth_path(P, .0018), WIRE, 12)
        for x, z in ((s * xt, zu + .008), (-s * xt, zd - .008)): blob(part('solder'), (x, y0 - f * .0002, z), .0036, (random.uniform(.75, 1.1), .42, random.uniform(1.2, 1.9)))
guard('guard_front', -1); guard('guard_back', 1)
# lever: pin, crank, axle through the tube, handle with finger loop
hx = -.1068; ha = math.radians(-83); hd = np.array([0, -cos(ha), sin(ha)]); ax = np.array([hx, LEVER_Y, LEVER_Z]); cr = .0085; lc = ax + hd * .042; per = np.array([0, hd[2], -hd[1]])
P = [np.array([-.0628, py, pz]), np.array([-.0722, py, pz]), np.array([-.0735, LEVER_Y, LEVER_Z]), ax, ax + hd * .030]; P = list(fillet(P, [0, .0024, .0024, .0030, 0], step=.0018, da=12)); P += [lc - hd * cr * cos(t) * 1.05 + per * cr * sin(t) * (1 if True else 1) for t in np.linspace(.25, 2 * pi - .42, 30)]
sweep(part('lever'), np.vstack([P[:-30], smooth_path([P[-31]] + P[-30:], .0014)[1:]]), .0013, 12)
for x, s in ((-.0797, 1), (-.1018, -1)): sheet(part('lever_bush'), spin(np.array([(.0016, 0), (.0028, 0), (.0040, 0), (.0051, -.0001), (.0056, -.0005)]), 28), .0008, M=axis_to((x - .0002 * s, LEVER_Y, LEVER_Z), (s, 0, 0)))
for s in (-1, 1): sheet(part('bail_bushes'), spin(fillet([(.0021, .0004), (.0050, 0), (.0062, -.0010)], .0006, step=.0008), 32), .0010, M=axis_to((s * .1012, 0, BAIL_Z), (s, 0, 0))); 
P = [(-.0940, 0, BAIL_Z), (-BAIL_X, 0, BAIL_Z), (-BAIL_X, 0, BAIL_Z + .012)]; P = list(fillet(P, [0, .0036, 0], step=.002, da=12)); n = 44; A = []
for i in range(1, n): t = pi * i / n; x = -BAIL_X * cos(t); A.append((x + .0012 * wob(i, .16, 3), .0022 * math.sin(t) * wob(i, .12, 7) + .002 * math.sin(t), BAIL_Z + .012 + (BAIL_TOP - BAIL_Z - .017) * math.sin(t) ** .86 + .0050 * math.exp(-(x / .0125) ** 4) + .0016 * wob(i, .2, 11) * math.sin(t)))
Q = [(-p_[0], p_[1], p_[2]) for p_ in P[::-1]]; mid_ = smooth_path([P[-1]] + A + [Q[0]], .0022); sweep(part('bail'), np.vstack([P, mid_[1:-1], Q]), WIRE + .0001, 14)
# ------------------------------------------------------------ the flame: a thin leaf on the wick
FL = [(.1086, .0098, .0014), (.1098, .0104, .0022), (.1120, .0112, .0031), (.1150, .0119, .0038), (.1190, .0121, .0042), (.1240, .0113, .0041), (.1290, .0097, .0037), (.1340, .0077, .0031), (.1385, .0056, .0025), (.1430, .0036, .0018), (.1470, .0018, .0011), (.1500, .0004, .0003)]
z = np.linspace(.1086, .1500, 70); fl = np.array(FL); L = []; an = np.arange(56) * 2 * pi / 56
for q in z:
    w = np.interp(q, fl[:, 0], fl[:, 1]); t = np.interp(q, fl[:, 0], fl[:, 2]); h = (q - .1086) / .0414; cx = .0026 * h ** 2.2 + .0004 * math.sin(h * 7); xy = np.stack([np.sign(np.cos(an)) * np.abs(np.cos(an)) ** .9 * w + cx, np.sin(an) * t + .0007 * h * math.sin(h * 5)], 1); L.append(world(xy, q))
L = np.array(L); L[1:-1] = (L[:-2] + 2 * L[1:-1] + L[2:]) / 4; V = L.reshape(-1, 3); n = 56; part('flame').add(V, rings(L, False) + [tuple(range(n))[::-1], tuple(range(len(V) - n, len(V)))])

# ------------------------------------------------------------ nothing is quite straight: one soft warp for all parts together
def warp(V):
    V = V.copy(); z = V[:, 2]; h = np.clip((z - .05) / .33, 0, 1.2); a = .016 * h; x, y = V[:, 0] * np.cos(a) - V[:, 1] * np.sin(a), V[:, 0] * np.sin(a) + V[:, 1] * np.cos(a)
    V[:, 0] = x + .0016 * h ** 1.5 + .0004 * np.sin(z * 40); V[:, 1] = y - .0011 * h; V[:, 2] = z + .0045 * x * h; return V

low = min(warp(p.verts())[:, 2].min() for p in PARTS.values()); DATA = {}
for n, p in PARTS.items(): V = warp(p.verts()); V[:, 2] -= low; DATA[n] = V
bpy.ops.wm.read_factory_settings(use_empty=True); COL = bpy.data.collections.new('LANTERN'); bpy.context.scene.collection.children.link(COL); OBJ = {}
for n, p in PARTS.items():
    me = bpy.data.meshes.new(n); me.from_pydata(DATA[n].tolist(), [], p.F); me.validate(); me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(52)); o = bpy.data.objects.new(n, me); COL.objects.link(o); OBJ[n] = o
print({n: sum(len(f) - 2 for f in p.F) for n, p in sorted(PARTS.items(), key=lambda q: -len(q[1].F))[:12]}); print(len(OBJ), 'parts', sum(sum(len(f) - 2 for f in p.F) for p in PARTS.values()), 'triangles')
# ------------------------------------------------------------ what time did: masks measured on the finished shape
def smoothstep(x, a, b): t = np.clip((np.asarray(x) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def hemisphere(n):
    i = np.arange(n) + .5; f = pi * (1 + 5 ** .5) * i; c = np.sqrt(1 - i / n); r = np.sqrt(i / n); return np.stack([r * np.cos(f), r * np.sin(f), c], 1)
RAYS = 12 if '--rough' in sys.argv else 40
SKIP = {'globe', 'flame'}; allV, allF, k = [], [], 0
for n in OBJ:
    if n in SKIP: continue
    allV.append(DATA[n]); allF += [tuple(i + k for i in f) for f in PARTS[n].F]; k += len(DATA[n])
TREE = BVHTree.FromPolygons([Vector(v) for v in np.vstack(allV)], allF); H_ = hemisphere(RAYS)
def measure(o):
    me = o.data; n = len(me.vertices); V = np.empty(n * 3); me.vertices.foreach_get('co', V); V = V.reshape(-1, 3); N = np.empty(n * 3); me.vertices.foreach_get('normal', N); N = N.reshape(-1, 3); E = np.empty(len(me.edges) * 2, int); me.edges.foreach_get('vertices', E); E = E.reshape(-1, 2)
    d = V[E[:, 1]] - V[E[:, 0]]; l2 = (d * d).sum(1) + 1e-14; ca = -(d * N[E[:, 0]]).sum(1) / l2 * 2; cb = (d * N[E[:, 1]]).sum(1) / l2 * 2; cnt = np.bincount(E.ravel(), minlength=n) + 1e-9
    curv = (np.bincount(E[:, 0], ca, n) + np.bincount(E[:, 1], cb, n)) / cnt
    for _ in range(3): curv = (curv + (np.bincount(E[:, 0], curv[E[:, 1]], n) + np.bincount(E[:, 1], curv[E[:, 0]], n)) / cnt) / 2
    ao = np.empty(n)
    for i in range(n):
        q = Vector(N[i]); u = q.orthogonal().normalized(); w = q.cross(u); B = np.array([u, w, q]); R = H_ @ B; s = Vector(V[i]) + q * .00025; hit = 0.
        for v in R:
            h = TREE.ray_cast(s, Vector(v), .035)
            if h[0] is not None: hit += 1 - h[3] / .035
        ao[i] = hit / RAYS
    for _ in range(2): ao = (ao + (np.bincount(E[:, 0], ao[E[:, 1]], n) + np.bincount(E[:, 1], ao[E[:, 0]], n)) / cnt) / 2
    return V, N, curv, ao
def store(o, name, *ch):
    n = len(o.data.vertices); a = o.data.color_attributes.new(name, 'FLOAT_COLOR', 'POINT'); C = np.zeros((n, 4)); C[:, 3] = 1
    for i, c in enumerate(ch): C[:, i] = c
    a.data.foreach_set('color', C.astype(np.float32).ravel())

# ------------------------------------------------------------ materials
class Mat:
    def __init__(s, name):
        s.m = bpy.data.materials.new(name)
        if s.m.node_tree is None: s.m.use_nodes = True
        s.N, s.L = s.m.node_tree.nodes, s.m.node_tree.links; [s.N.remove(q) for q in list(s.N)]; s.out = s.N.new('ShaderNodeOutputMaterial'); s.geo = s.N.new('ShaderNodeNewGeometry'); s.pos = s.N.new('ShaderNodeTexCoord').outputs['Object']; s.sep = s.N.new('ShaderNodeSeparateXYZ'); s.L.new(s.pos, s.sep.inputs[0]); s.x, s.y, s.z = s.sep.outputs
        q = s.N.new('ShaderNodeSeparateXYZ'); s.L.new(s.geo.outputs['Normal'], q.inputs[0]); s.nz = q.outputs[2]
    def put(s, v, sock):
        if isinstance(v, bpy.types.NodeSocket): s.L.new(v, sock)
        elif isinstance(v, tuple) and len(v) == 3 and sock.type == 'RGBA': sock.default_value = (*v, 1)
        else: sock.default_value = v
    def m_(s, op, *a, clamp=False):
        n = s.N.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
        for i, v in enumerate(a): s.put(v, n.inputs[i])
        return n.outputs[0]
    def add(s, *a):
        r = a[0]
        for q in a[1:]: r = s.m_('ADD', r, q)
        return r
    def mul(s, *a):
        r = a[0]
        for q in a[1:]: r = s.m_('MULTIPLY', r, q)
        return r
    def sub(s, a, b): return s.m_('SUBTRACT', a, b)
    def ss(s, v, lo, hi, a=0., b=1.):
        n = s.N.new('ShaderNodeMapRange'); n.interpolation_type = 'SMOOTHSTEP'; s.put(v, n.inputs['Value']); n.inputs['From Min'].default_value = lo; n.inputs['From Max'].default_value = hi; n.inputs['To Min'].default_value = a; n.inputs['To Max'].default_value = b; return n.outputs[0]
    def mix(s, f, a, b, kind='MIX'):
        n = s.N.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.blend_type = kind; I = {q.identifier: q for q in n.inputs}; s.put(f, I['Factor_Float']); s.put(a, I['A_Color']); s.put(b, I['B_Color']); return next(q for q in n.outputs if q.identifier == 'Result_Color')
    def lerp(s, f, a, b): return s.add(s.mul(s.sub(1., f), a), s.mul(f, b))
    def noise(s, scale, detail=4., rough=.55, stretch=(1, 1, 1), shift=0., dist=0., rot=(0, 0, 0)):
        mp = s.N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = stretch; mp.inputs['Rotation'].default_value = rot; mp.inputs['Location'].default_value = (shift, shift * .7, shift * 1.3); s.L.new(s.pos, mp.inputs[0]); n = s.N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail; n.inputs['Roughness'].default_value = rough; n.inputs['Distortion'].default_value = dist; s.L.new(mp.outputs[0], n.inputs['Vector']); return n.outputs[0]
    def attr(s, name):
        n = s.N.new('ShaderNodeAttribute'); n.attribute_name = name; q = s.N.new('ShaderNodeSeparateColor'); s.L.new(n.outputs['Color'], q.inputs[0]); return (*q.outputs[:3],)
    def bump(s, h, k=1.):
        n = s.N.new('ShaderNodeBump'); n.inputs['Strength'].default_value = k; n.inputs['Distance'].default_value = 1.; s.L.new(h, n.inputs['Height']); return n.outputs[0]
    def bsdf(s, col, rough, metal, normal=None, **kw):
        p = s.N.new('ShaderNodeBsdfPrincipled'); s.put(col, p.inputs['Base Color']); s.put(rough, p.inputs['Roughness']); s.put(metal, p.inputs['Metallic'])
        if normal: s.L.new(normal, p.inputs['Normal'])
        for k, v in kw.items(): s.put(v, p.inputs[k.replace('_', ' ')])
        return p.outputs[0]
    def shader(s, kind, **kw):
        n = s.N.new(kind)
        for k, v in kw.items(): s.put(v, n.inputs[k])
        return n.outputs[0]
    def mixs(s, f, a, b): n = s.N.new('ShaderNodeMixShader'); s.put(f, n.inputs[0]); s.L.new(a, n.inputs[1]); s.L.new(b, n.inputs[2]); return n.outputs[0]
    def adds(s, a, b): n = s.N.new('ShaderNodeAddShader'); s.L.new(a, n.inputs[0]); s.L.new(b, n.inputs[1]); return n.outputs[0]
    def end(s, sh): s.L.new(sh, s.out.inputs[0]); return s.m

RUST_D, RUST_M, RUST_L = (.026, .0120, .0075), (.088, .038, .0180), (.205, .095, .042)
def rusty(M, fine, mid): return M.mix(M.ss(M.add(M.mul(fine, .5), M.mul(mid, .5)), .43, .62), M.mix(M.ss(mid, .38, .58), RUST_D, RUST_M), RUST_L)

def paint():      # blue stove enamel on sheet steel: primer, chips, rust, streaks, dust, oil, soot
    M = Mat('worn blue paint'); wear, ao, soot = M.attr('mA'); rust, heat, oil = M.attr('mB'); up, joint, _ = M.attr('mC')
    big, mid, small, fine = M.noise(26, 3), M.noise(170, 5, .64, shift=3), M.noise(620, 4, .66, shift=7), M.noise(2600, 2, .6, shift=1)
    rag = M.add(M.mul(big, .8), M.mul(mid, 1.0), M.mul(small, .45), -1.125)            # around 0, ragged at every size
    d = M.add(M.mul(wear, .46), M.mul(rust, .52), M.mul(heat, .46), M.mul(rag, 1.35), M.mul(M.ss(M.noise(13, 2, .5, shift=21), .50, .68), .15), M.mul(M.ss(wear, .0, .12), .05)); chip = M.ss(d, .380, .405); halo = M.ss(d, .18, .41)
    # the coat
    fade = M.ss(M.add(M.mul(big, .7), M.mul(mid, .3), M.mul(up, .17)), .38, .68); col = M.mix(fade, (.0180, .064, .092), (.082, .158, .176)); col = M.mix(M.mul(M.ss(small, .52, .75), .35), col, (.060, .125, .150))
    streak = M.ss(M.noise(150, 4, .6, (1, 1, .055), 5), .50, .70); run = M.mul(streak, M.ss(rust, .02, .45)); stain = M.m_('MAXIMUM', M.mul(halo, .62), M.mul(run, .75)); col = M.mix(stain, col, M.mix(mid, (.040, .019, .010), (.110, .050, .022)))
    scr = M.mul(M.m_('MAXIMUM', M.ss(M.noise(1500, 1, .5, (1, 1, .022), 11, rot=(.5, .35, .2)), .735, .775), M.ss(M.noise(1300, 1, .5, (1, .030, 1), 4, rot=(.9, .2, .7)), .745, .785)), M.ss(M.noise(38, 2, .5, shift=17), .50, .62)); col = M.mix(M.mul(scr, .55), col, (.105, .135, .145))
    # below the coat: steel where it is fresh, rust where it is old
    old = M.ss(M.add(M.mul(small, .55), M.mul(mid, .55), M.mul(ao, .5), M.mul(rust, .35), M.mul(wear, -.16)), .44, .60); under = M.mix(old, (.330, .315, .295), rusty(M, fine, small)); prim = M.mul(M.ss(d, .345, .372), M.ss(mid, .36, .50)); col = M.mix(M.mul(prim, .55), col, (.150, .150, .135)); base = M.mix(chip, col, under); metal = M.mul(chip, M.sub(1., old))
    # dirt: grease in the corners, dust on what looks up, soot over the flame, oil round the filler
    grime = M.mul(M.ss(M.add(ao, M.mul(M.sub(mid, .5), .5)), .16, .62), .82); base = M.mix(grime, base, (.020, .0145, .0100)); dust = M.mul(M.ss(up, .25, .95), M.ss(M.add(M.mul(big, .6), M.mul(small, .4)), .34, .62), .58); base = M.mix(dust, base, (.165, .135, .100))
    sk = M.mul(M.ss(M.add(soot, M.mul(M.sub(big, .5), .8), M.mul(M.sub(mid, .5), .5)), .28, .85), .94); base = M.mix(sk, base, (.0100, .0088, .0078)); wet = M.ss(M.add(oil, M.mul(M.sub(mid, .5), .55)), .30, .52); base = M.mix(M.mul(wet, .62), base, (.012, .0085, .005))
    metal = M.mul(metal, M.sub(1., grime), M.sub(1., dust), M.sub(1., sk)); r = M.add(.19, M.mul(mid, .26), M.mul(fade, .12)); r = M.lerp(chip, r, M.lerp(old, M.add(.28, M.mul(small, .25)), .82)); r = M.add(r, M.mul(dust, .55), M.mul(grime, .25), M.mul(halo, .10)); r = M.lerp(sk, r, .86); r = M.m_('MINIMUM', M.lerp(wet, r, M.add(.13, M.mul(mid, .12))), .95)
    h = M.add(M.mul(chip, -.00011), M.mul(prim, M.sub(1., chip), .00006), M.mul(chip, old, small, .00022), M.mul(small, .000022), M.mul(M.noise(1100, 2), M.sub(1., chip), .000009), M.mul(scr, -.000012), M.mul(halo, M.sub(1., chip), mid, .00007), M.mul(dust, fine, .00002))
    return M.end(M.bsdf(base, r, metal, M.bump(h), Specular_IOR_Level=.5))

def metal(name, bright, tarnish, rough, rustiness=.5, polish=0., dark=1.):      # tinned steel, brass, wire
    M = Mat(name); wear, ao, soot = M.attr('mA'); rust, heat, oil = M.attr('mB'); up, joint, hand = M.attr('mC')
    big, mid, small, fine = M.noise(34, 3, shift=2), M.noise(210, 5, .62, shift=4), M.noise(760, 3, .62, shift=9), M.noise(2700, 2, .6, shift=6); rag = M.add(M.mul(big, .8), M.mul(mid, .9), M.mul(small, .5), -1.10)
    rub = M.ss(M.add(M.mul(wear, .35), hand, M.mul(rag, .6)), .15, .75); dull = M.ss(M.add(M.mul(mid, .5), M.mul(big, .5), M.mul(rub, -.35 - polish)), .30, .56); base = M.mix(dull, bright, tarnish); base = M.mix(M.mul(heat, M.ss(mid, .3, .6), .8), base, (.105, .060, .040))
    rs = M.ss(M.add(M.mul(rust, .55), M.mul(ao, .25), M.mul(rag, 1.2), M.mul(hand, -.5), rustiness - .5), .20, .42); base = M.mix(rs, base, rusty(M, fine, small)); grime = M.mul(M.ss(M.add(ao, M.mul(M.sub(mid, .5), .5)), .20, .70), .75); base = M.mix(grime, base, (.017, .0125, .0090)); dust = M.mul(M.ss(up, .35, .95), M.ss(big, .4, .65), .30); base = M.mix(dust, base, (.150, .125, .095))
    sk = M.mul(M.ss(M.add(soot, M.mul(M.sub(big, .5), .7), M.mul(M.sub(mid, .5), .6)), .30, .85), .95); base = M.mix(sk, base, (.0100, .0088, .0078)); me = M.mul(M.sub(1., rs), M.sub(1., grime), M.sub(1., dust), M.sub(1., sk))
    r = M.add(rough, M.mul(dull, .20), M.mul(mid, .18), M.mul(heat, .1)); r = M.lerp(rs, r, .84); r = M.lerp(M.m_('MAXIMUM', dust, grime), r, .85); r = M.m_('MINIMUM', M.lerp(sk, r, .88), .95)
    h = M.add(M.mul(rs, small, .00016), M.mul(small, .00002), M.mul(rs, -.00003), M.mul(fine, .000005)); return M.end(M.bsdf(base, r, me, M.bump(h)))

def glass():      # thick clear glass; soot inside at the top, dust low down, finger marks
    M = Mat('globe glass'); soot, haze, inside = M.attr('mA'); big, mid, small, fine = M.noise(24, 4, .6, dist=.6), M.noise(140, 4, .6, shift=2), M.noise(900, 3, .6, shift=8), M.noise(2600, 2, .6, shift=3)
    lp = M.N.new('ShaderNodeLightPath').outputs; thru = M.m_('MAXIMUM', lp['Is Shadow Ray'], lp['Is Diffuse Ray'])
    clear = M.shader('ShaderNodeBsdfGlass', Color=(.965, .985, .972), Roughness=0., IOR=1.50); film = M.bsdf(M.mix(small, (.0085, .0070, .0058), (.020, .014, .010)), M.add(.7, M.mul(mid, .2)), 0., M.bump(M.mul(small, .00001)))
    wipe = M.ss(M.noise(60, 3, .5, (1, 1, .22), 6, .5), .42, .62); f = M.mul(M.ss(M.add(soot, M.mul(M.sub(big, .5), .55), M.mul(M.sub(mid, .5), .25)), .18, 1.0), M.add(.55, M.mul(wipe, .55)), .95); veil = M.mul(M.add(M.mul(haze, M.ss(M.add(M.mul(big, .5), M.mul(small, .5)), .30, .75), .075), M.mul(M.ss(small, .69, .76), .10), M.mul(M.ss(big, .50, .72), wipe, .022)), M.sub(1., inside))
    dirt = M.bsdf(M.mix(mid, (.20, .165, .125), (.30, .26, .21)), M.add(.8, M.mul(mid, .1)), 0., M.bump(M.mul(small, .00001))); g = M.mixs(veil, clear, dirt); g = M.mixs(M.mul(f, inside), g, film)
    t = M.sub(.95, M.mul(M.add(M.mul(f, inside), veil), .8)); tint = M.N.new('ShaderNodeCombineColor'); [M.put(t, q) for q in tint.inputs[:3]]; return M.end(M.mixs(thru, g, M.shader('ShaderNodeBsdfTransparent', Color=tint.outputs[0])))

def wick():
    M = Mat('wick cotton'); z = M.m_('DIVIDE', M.sub(M.z, .1040), .005); mid, small = M.noise(300, 5), M.noise(1900, 4, shift=3); burn = M.ss(M.add(z, M.mul(M.sub(mid, .5), .5)), .05, .55); glow = M.mul(M.ss(M.add(z, M.mul(M.sub(small, .5), .9)), .80, 1.25), 1.0)
    p = M.bsdf(M.mix(burn, M.mix(mid, (.30, .23, .14), (.42, .35, .25)), M.mix(small, (.006, .005, .004), (.022, .016, .012))), M.add(.85, M.mul(small, .1)), 0., M.bump(M.mul(small, .00022))); return M.end(M.adds(p, M.shader('ShaderNodeEmission', Color=(1., .16, .02), Strength=M.mul(glow, 2.2))))

FLAME_Z0, FLAME_H = .1086 - low, .0414
def flame():      # a clear leaf: its light grows with the depth one looks through, as in burning gas
    M = Mat('flame'); h = M.m_('DIVIDE', M.sub(M.z, FLAME_Z0), FLAME_H); dt = M.N.new('ShaderNodeVectorMath'); dt.operation = 'DOT_PRODUCT'; M.L.new(M.geo.outputs['Normal'], dt.inputs[0]); M.L.new(M.geo.outputs['Incoming'], dt.inputs[1]); face = M.m_('ABSOLUTE', dt.outputs['Value']); depth = M.m_('POWER', face, 2.1)
    r = M.N.new('ShaderNodeValToRGB'); M.put(h, r.inputs[0]); e = r.color_ramp.elements; e[0].position = 0.; e[0].color = (.10, .20, 1., 1); e[1].position = 1.; e[1].color = (1., .30, .045, 1)
    for q, c in ((.05, (.16, .22, .70)), (.11, (.70, .30, .16)), (.18, (1., .38, .06)), (.32, (1., .45, .055)), (.60, (1., .54, .080)), (.82, (1., .43, .045))): x = e.new(q); x.color = (*c, 1)
    k = M.N.new('ShaderNodeValToRGB'); M.put(h, k.inputs[0]); e = k.color_ramp.elements; e[0].position = 0.; e[0].color = (.006,) * 3 + (1,); e[1].position = 1.; e[1].color = (.35,) * 3 + (1,)
    for q, c in ((.05, .05), (.12, .24), (.24, .44), (.42, .80), (.62, 1.), (.84, .85)): x = e.new(q); x.color = (c, c, c, 1)
    edge = M.mix(M.ss(face, .0, .55), (1., .50, .22), (1., 1., 1.), 'MIX'); wx = M.add(M.mul(M.x, float(EW[0])), M.mul(M.y, float(EW[1]))); core = M.mul(M.ss(M.m_('ABSOLUTE', wx), 0., .0085, 1., 0.), M.ss(h, .10, .22), M.ss(h, .22, .62, 1., 0.)); s = M.mul(k.outputs[0], depth, M.sub(1., M.mul(core, .62)), FLAME_POWER); em = M.shader('ShaderNodeEmission', Color=M.mix(1., r.outputs[0], edge, 'MULTIPLY'), Strength=s); M.m.cycles.emission_sampling = 'NONE'; return M.end(M.adds(M.shader('ShaderNodeBsdfTransparent'), em))
FLAME_POWER, LIGHT_W = 3.0, .85
STEEL, DULL = (.42, .40, .375), (.165, .148, .130)
MATS = dict(paint=paint(), tin=metal('tinned steel, heat stained', STEEL, DULL, .34, .50), wire=metal('steel wire', (.40, .385, .36), (.130, .112, .096), .28, .60), bail=metal('bail wire', (.43, .41, .385), (.150, .130, .112), .24, .50, .2), cap=metal('filler cap', (.43, .41, .38), (.150, .134, .116), .30, .56, .05), brass=metal('burner brass', (.60, .39, .16), (.150, .090, .040), .28, .22), glass=glass(), wick=wick(), flame=flame())
USE = dict(globe_plate='tin', globe_bell='tin', canopy_neck='tin', cap_rivet='tin', filler_neck='tin', filler_cap='cap', burner_collar='brass', burner_body='brass', burner_cone='brass', wick_shaft='brass', wick='wick', flame='flame', globe='glass', guard_front='wire', guard_back='wire', globe_frame='wire', globe_guides='wire', lever='bail', lever_bush='tin', bail_bushes='tin', bail='bail')
FC = warp(FP[None])[0]; FC[2] -= low
for n, o in OBJ.items():
    kind = USE.get(n, 'paint'); o.data.materials.append(MATS[kind])
    if kind in ('wick', 'flame'): continue
    if kind == 'glass':
        V = DATA[n]; h = (V[:, 2] - GLOBE_Z0) / GLOBE_H; a, b, m = GLASS_IN; ins = np.zeros(len(V)); ins[a * m:b * m] = 1; az = np.arctan2(V[:, 1], V[:, 0]); store(o, 'mA', smoothstep(h + .06 * np.sin(az * 2 + 1), .40, 1.02) * 1.0 + .30 * smoothstep(.10 - h, -.05, .08), smoothstep(.45 - h, 0, .45) + .35 * smoothstep(h, .8, 1), ins); continue
    V, N, curv, ao = measure(o); z = V[:, 2]; r = np.hypot(V[:, 0], V[:, 1]); az = np.degrees(np.arctan2(V[:, 0], -V[:, 1])); up = np.clip(N[:, 2], 0, 1)
    wear = smoothstep(curv, 110, 700); rust = np.zeros(len(V)); heat = np.zeros(len(V)); soot = np.zeros(len(V)); hand = np.zeros(len(V)); oil = np.zeros(len(V))
    bell = lambda x, m, w: np.exp(-((x - m) / w) ** 2)
    rust += .35 * smoothstep(ao, .25, .6)
    if n == 'tank': rust += .75 * smoothstep(.017 - z, 0, .013) + .42 * bell(z, .0437, .0040) + .22 * smoothstep(z, .024, .042) * smoothstep(.047 - z, 0, .004) * np.clip(np.sin(np.radians(az) * 5 + 2) + .3 * np.sin(np.radians(az) * 13), 0, 1) + .25 * bell(r, .0400, .006) * (z > .05) + .40 * smoothstep(.040 - z, 0, .024) * (.5 + .5 * np.sin(np.radians(az) * 3 + 1)); wear *= 1 + .3 * np.sin(np.radians(az) * 2); oil = np.exp(-((V - FC) ** 2).sum(1) / .026 ** 2) * .75 + .62 * bell(az, 13, 5) * smoothstep(-V[:, 1], .055, .08) * smoothstep(z, .012, .055)
    if n in ('tube_left', 'tube_right'): rust += .30 * smoothstep(.095 - z, 0, .03) + .45 * bell(z, .286, .008) * (np.abs(V[:, 0]) > .095) + .20 * bell(z, .150, .010); hand = .0
    if n == 'solder': wear = np.maximum(wear, .52 + .3 * np.sin(V[:, 0] * 90 + z * 55)); rust += .12
    if n in ('canopy', 'canopy_neck', 'cap', 'cap_rivet', 'solder', 'globe_bell'): heat = .85 * smoothstep(z, .300, .372) + .25 * bell(z, .29, .008)
    if n in ('tube_left', 'tube_right'): heat = .55 * smoothstep(z, .285, .345) * smoothstep(.075 - np.abs(V[:, 0]), 0, .04)
    if n == 'canopy': inner = (r < .0335) | ((ao > .42) & (z < .31)); soot = np.where(inner, .85, .36 * smoothstep(z, .335, .352)); rust += .30 * bell(z, .2885, .004)
    if n == 'cap': soot = np.where(N[:, 2] < -.1, .95, .42 * smoothstep(.366 - z, 0, .008) + .10); rust += .2
    if n == 'canopy_neck': soot = np.full(len(V), .80); rust += .3
    if n == 'globe_bell': soot = .40 + .35 * smoothstep(ao, .1, .5) + .15 * smoothstep(z, .27, .29) + np.where(r < .0250, .6, 0); heat = np.full(len(V), .55)
    if n == 'globe_plate': rust += .25; heat = np.full(len(V), .25); soot = .15 * np.ones(len(V))
    if n in ('air_chamber',): rust += .28 + .3 * bell(z, .0605, .003)
    if n == 'burner_cone': heat = smoothstep(z, .092, .108); soot = .16 + 1.0 * smoothstep(z, .1020, .1100)
    if n == 'burner_body': soot = smoothstep(z, .095, .106)
    if n == 'bail': hand = .55 * bell(V[:, 0], 0, .045)
    if n == 'lever': hand = .55 * smoothstep(.128 - z, 0, .02)
    if n in ('wick_shaft', 'filler_cap'): hand = .16 * smoothstep(curv, 200, 900); rust += (.42 if n == 'filler_cap' else .1); soot = .18 + .1 * smoothstep(ao, .1, .4); heat += .25
    if n in ('guard_front', 'guard_back', 'globe_frame'): rust += .28 * bell(z, .180, .02) + .18
    if n in ('filler_cap', 'filler_neck'): oil += .4
    store(o, 'mA', np.clip(wear, 0, 1), ao, np.clip(soot, 0, 1)); store(o, 'mB', np.clip(rust, 0, 1), np.clip(heat, 0, 1), np.clip(oil, 0, 1)); store(o, 'mC', up, 0 * up, hand)
# the light of the flame: soft lamps of the flame's own size, unseen themselves
f = OBJ['flame']; f.visible_shadow = False; f.visible_diffuse = False
for i, (q, k) in enumerate(((.38, .45), (.62, .40), (.82, .15))):
    l = bpy.data.lights.new(f'flame_light_{i + 1}', 'POINT'); l.energy = LIGHT_W * k; l.color = (1., .47, .150); l.shadow_soft_size = .0065; o = bpy.data.objects.new(l.name, l); o.location = (*DATA['flame'][:, :2].mean(0), FLAME_Z0 + FLAME_H * q); COL.objects.link(o); o.visible_camera = o.visible_glossy = o.visible_transmission = False
bpy.context.scene.unit_settings.system = 'METRIC'
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'model.blend'), compress=True)
