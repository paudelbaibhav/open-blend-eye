"""A cold-blast tubular oil lantern, from nothing. python build.py -> model.blend   (GREY=1: no attributes, no materials, quick)
Sizes in metres. Front is -Y. All numbers of the shape stand in the first block: another lantern of the family is this file with others."""
import os, sys, math, time
import numpy as np
from scipy.interpolate import PchipInterpolator, splprep, splev
from scipy.spatial import cKDTree
import bpy
from mathutils import Vector, noise as mnoise
from mathutils.bvhtree import BVHTree
HERE = os.path.dirname(os.path.abspath(__file__)); GREY = 'GREY' in os.environ; T0 = time.time()
rng = np.random.default_rng(7); PI = math.pi; TAU = 2 * PI

# ------------------------------------------------------------------ numbers
SHEET = .00050                                   # sheet metal
FOUNT = [(0, .0034, 0), (.0560, .0034, .002), (.0600, 0, .0012), (.0650, 0, .0016), (.0667, .0030, .0016), (.0662, .0060, .0010), (.0650, .0072, .0010),
         (.0656, .0100, .003), (.0664, .0110, .0010), (.0664, .0126, .0010), (.0658, .0136, .0015), (.0666, .0230, .03), (.0656, .0350, .004), (.0669, .0374, .0012), (.0669, .0398, .0012), (.0650, .0418, .0015),
         (.0610, .0452, .004), (.0450, .0518, .010), (.0345, .0552, .002), (.0318, .0588, .002), (.0240, .0606, .002), (.0225, .0616, .0008), (0, .0616, 0)]
TUBE_X, TUBE_A, TUBE_B, TOP_Z, BEND = .0615, .0085, .0113, .2015, .024
HEAD = [(.0250, .1945, 0), (.0250, .1902, .0008), (.0345, .1902, .0030), (.0372, .1932, .0020), (.0372, .1990, .0010), (.0381, .2012, .0012), (.0372, .2034, .0010), (.0372, .2092, .0030), (.0325, .2118, .0030), (.0255, .2124, .0008), (.0255, .2145, 0)]
CHIMNEY = [(.0221, .1745, 0), (.0221, .2135, .003), (.0256, .2180, .0008), (.0258, .2192, 0)]
COLLAR = [(.0262, .2100, 0), (.0262, .2385, 0)]
HOOD = [(.0403, .2252, 0), (.0403, .2226, .0010), (.0424, .2226, .0010), (.0424, .2250, .0010), (.0300, .2336, .0030), (.0272, .2362, .0015), (.0264, .2450, .0050), (.0210, .2520, .0080), (.0110, .2562, .0100), (.0007, .2578, 0)]
BELL = [(.0338, .1668, 0), (.0338, .1650, .0008), (.0318, .1650, .0008), (.0312, .1700, .0012), (.0298, .1717, .0012), (.0252, .1729, .0012), (.0238, .1752, .0012), (.0238, .1868, 0)]
PLATE = [(.0201, .0752, 0), (.0206, .0745, .0004), (.0337, .0745, .0012), (.0349, .0762, .0012), (.0349, .0800, 0)]
GLOBE_T = .0020; GLOBE = [(.0758, .0300), (.080, .0304), (.086, .0327), (.095, .0364), (.106, .0391), (.116, .0399), (.127, .0393), (.138, .0372), (.148, .0337), (.156, .0302), (.163, .0280), (.1707, .0274)]
CAGE = [(.0768, .0360), (.083, .0364), (.092, .0386), (.104, .0418), (.116, .0427), (.127, .0422), (.138, .0402), (.148, .0372), (.157, .0350), (.1655, .0344)]
CAGE_R, HOOP_Z, CROSS_Z, CROSS_A = .0009, (.099, .138), .121, math.radians(35)
PIVOT_Z, SHAFT_Y, SHAFT_Z, LEVER_R, CRANK = .172, .0142, .0723, .0013, .0130
KNOB_AZ, KNOB_Z, FILL_AZ, FILL_R = math.radians(-28), .0690, math.radians(40), .0478      # from the front, right is plus
BAIL_R, BAIL_X, BAIL_TOP = .0015, .0750, .3315
FLAME = dict(z=.0918, h=.0225, a=.0078, b=.0028, glow=.92, blue=.10, light=.60)

# ------------------------------------------------------------------ small tools
def smooth(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def rounded(P, step=.0016, arc=math.radians(13)):
    """Polyline with a radius at every corner, as dense as it bends."""
    P = [np.array(p, float) for p in P]; out = [P[0][:-1]]
    for k in range(1, len(P) - 1):
        a, b, c = P[k - 1][:-1], P[k][:-1], P[k + 1][:-1]; r = P[k][-1]; u, v = a - b, c - b; lu, lv = np.linalg.norm(u), np.linalg.norm(v); u /= lu; v /= lv; ang = math.acos(np.clip(u @ v, -1, 1)); turn = PI - ang
        if r <= 0 or turn < .02: out.append(b); continue
        t = min(r / math.tan(ang / 2), lu * .495, lv * .495); r = t * math.tan(ang / 2); p, q = b + u * t, b + v * t; m = b + (u + v) / np.linalg.norm(u + v) * (r / math.sin(ang / 2)); n = max(2, int(math.ceil(turn / arc)))
        e1 = (p - m) / r; e2 = (q - m) - ((q - m) @ e1) * e1; e2 /= np.linalg.norm(e2); out += [m + r * (math.cos(turn * i / n) * e1 + math.sin(turn * i / n) * e2) for i in range(n + 1)]
    out.append(P[-1][:-1]); Q = [out[0]]
    for q in out[1:]:
        d = np.linalg.norm(q - Q[-1])
        if d < 2e-5: continue
        n = max(1, int(math.ceil(d / step))); Q += [Q[-1] + (q - Q[-1]) * i / n for i in range(1, n + 1)]
    return np.array(Q)

PARTS = {}
def put(name, V, F, mat, flip=None):
    """Keep a part; every closed piece is turned so that it faces out."""
    V = np.asarray(V, float); F = [tuple(int(i) for i in f) for f in F]; par = np.arange(len(V))
    from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
    E = np.array([(f[i], f[i - 1]) for f in F for i in range(len(f))]); _, lab = connected_components(coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), (len(V),) * 2), False); vol = np.zeros(lab.max() + 1)
    for f in F:
        for i in range(1, len(f) - 1): vol[lab[f[0]]] += V[f[0]] @ np.cross(V[f[i]], V[f[i + 1]])
    F = [f if vol[lab[f[0]]] > 0 else f[::-1] for f in F]
    if name in PARTS: v, g, m = PARTS[name]; F = g + [tuple(i + len(v) for i in f) for f in F]; V = np.vstack([v, V])
    PARTS[name] = (V, F, mat)

def grid(nu, nv, wrap):
    """Quads of nu columns (closed round if wrap) and nv rows; index = row * nu + column."""
    return [(j * nu + i, j * nu + (i + 1) % nu, (j + 1) * nu + (i + 1) % nu, (j + 1) * nu + i) for j in range(nv - 1) for i in range(nu if wrap else nu - 1)]

def solid_spin(name, prof, mat, n=192, bump=None, frame=None):
    """Closed skin of revolution whose profile begins and ends on the axis."""
    p = rounded(prof); p = p[(p[:, 0] > 1e-5)]; th = np.arange(n) * TAU / n; R, TH = p[:, 0][:, None], th[None]; r = np.repeat(R, n, 1); z = np.repeat(p[:, 1][:, None], n, 1)
    if bump: r, z = bump(r, z, np.repeat(TH, len(p), 0))
    V = np.stack([r * np.sin(TH), -r * np.cos(TH), z], -1).reshape(-1, 3); F = grid(n, len(p), True); a = len(V); V = np.vstack([V, [(0, 0, prof[0][1]), (0, 0, prof[-1][1])]]); m = (len(p) - 1) * n
    F += [(a, (i + 1) % n, i) for i in range(n)] + [(a + 1, m + i, m + (i + 1) % n) for i in range(n)]; put(name, V if frame is None else frame(V), F, mat)

def skin(name, uv, F, fun, t, mat, frame=None):
    """Sheet metal: a flat pattern (uv, F) laid on the surface fun(u, v), given a thickness and a rounded edge all round, holes too."""
    uv = np.asarray(uv, float); h = 1e-5; P = fun(uv[:, 0], uv[:, 1]); du = fun(uv[:, 0] + h * 30, uv[:, 1]) - fun(uv[:, 0] - h * 30, uv[:, 1]); dv = fun(uv[:, 0], uv[:, 1] + h) - fun(uv[:, 0], uv[:, 1] - h); N = np.cross(du, dv); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-30
    n = len(P); half = {}
    for f in F:
        for i in range(len(f)): half[f[i], f[(i + 1) % len(f)]] = f
    rim = [e for e in half if (e[1], e[0]) not in half]; O = np.zeros((n, 3))
    for a, b in rim: d = P[b] - P[a]; d /= np.linalg.norm(d) + 1e-30; o = np.cross(d, (N[a] + N[b]) / 2); O[a] += o; O[b] += o
    # which way is out of the sheet: away from the face that owns the edge
    a, b = rim[0]; c = np.mean([P[i] for i in half[a, b]], 0); s = np.sign(((P[a] + P[b]) / 2 - c) @ O[a]); O *= s; ids = sorted({i for e in rim for i in e}); O[ids] /= np.linalg.norm(O[ids], axis=1)[:, None]
    V = [P + N * t / 2, P - N * t / 2]; at = {}; k = 2 * n
    for q, ang in enumerate((45, 90, 135)):
        A = math.radians(ang); V.append(P[ids] + t / 2 * (math.cos(A) * N[ids] + math.sin(A) * O[ids])); at[q] = {i: k + j for j, i in enumerate(ids)}; k += len(ids)
    G = [tuple(f) for f in F] + [tuple(i + n for i in f[::-1]) for f in F]
    for a, b in rim:
        A = [a, at[0][a], at[1][a], at[2][a], a + n]; B = [b, at[0][b], at[1][b], at[2][b], b + n]; G += [(B[i], A[i], A[i + 1], B[i + 1]) for i in range(4)]
    V = np.vstack(V); put(name, V if frame is None else frame(V), G, mat); return P, N

def spin(name, prof, mat, n=192, bands=(), bump=None, t=SHEET, frame=None, warp=None):
    """Sheet of revolution. bands: (where along the profile as a height or radius test, holes round, hole half width, half height, shift) punched as true holes."""
    p = rounded(prof); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; fr, fz = (lambda s: np.interp(s, L, p[:, 0])), (lambda s: np.interp(s, L, p[:, 1])); rows = list(L); uv, F, key = [], [], {}
    def vid(u, v):
        k = (int(round((u % TAU) / TAU * 1e6)) % 1000000, int(round(v * 1e8)))
        if k not in key: key[k] = len(uv); uv.append((u % TAU, v))
        return key[k]
    done = []
    for s0, count, ha, hb, shift in bands:
        c = n // count; R = fr(s0); half = hb * 1.45; m = max(2, int(round(2 * half / (TAU * R / n)))); s1, s2 = s0 - half, s0 + half; done.append((s1, s2))
        for k in range(count):
            u0 = (k * c + shift) * TAU / n; E = [(u0 + i * TAU / n, s1) for i in range(c)] + [(u0 + c * TAU / n, s1 + (s2 - s1) * i / m) for i in range(m)] + [(u0 + (c - i) * TAU / n, s2) for i in range(c)] + [(u0, s2 - (s2 - s1) * i / m) for i in range(m)]; E = np.array(E); cu = u0 + c * PI / n; q = E - (cu, s0); an = np.arctan2(q[:, 1] / half, q[:, 0] / (c * PI / n)); C = np.stack([cu + ha / R * np.cos(an), s0 + hb * np.sin(an)], 1); I = [[vid(*e) for e in E]]
            for w in (.45, .8, 1.): I.append([vid(*e) for e in E * (1 - w) + C * w])
            for a, b in zip(I, I[1:]): F += [(a[i], a[(i + 1) % len(a)], b[(i + 1) % len(a)], b[i]) for i in range(len(a))]
    for a, b in done: rows = [q for q in rows if not a - 2e-4 < q < b + 2e-4] + [a, b]
    rows = sorted(set(rows))
    for a, b in zip(rows, rows[1:]):
        if any(abs(a - q[0]) < 1e-9 and abs(b - q[1]) < 1e-9 for q in done): continue
        F += [(vid(i * TAU / n, a), vid((i + 1) * TAU / n, a), vid((i + 1) * TAU / n, b), vid(i * TAU / n, b)) for i in range(n)]
    def fun(u, v):
        r, z = fr(v), fz(v)
        if bump: r, z = bump(r, z, u)
        x, y = r * np.sin(u), -r * np.cos(u)
        if warp: x, y = warp(x, y, r, u)
        return np.stack([x, y, z], -1)
    return skin(name, uv, F, fun, t, mat, frame)

def along(prof, z=None, r=None):
    """Distance along a profile where it crosses this height (or radius)."""
    p = rounded(prof); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; q = p[:, 1] - z if z is not None else p[:, 0] - r; i = np.nonzero(np.diff(np.sign(q)))[0][0]; return L[i] + (L[i + 1] - L[i]) * q[i] / (q[i] - q[i + 1])

def curve(P, step=.001, k=3, closed=False):
    """Smooth line through points, evenly spaced."""
    P = np.array(P, float); tck, u = splprep(P.T, s=0, k=min(k, len(P) - 1), per=closed); q = np.array(splev(np.linspace(0, 1, 2000), tck)).T; L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]; n = max(4, int(L[-1] / step)); s = np.linspace(0, L[-1], n + 1); s = s[:-1] if closed else s; return np.stack([np.interp(s, L, q[:, i]) for i in range(3)], 1)

def sweep(name, P, sec, mat, n=16, closed=False, side=None, cap=True):
    """Pull a section along a line. sec: a radius, a list of radii, or f(angles, t) -> (n, 2). side: fixed second axis for flat curves. Ends are rounded off."""
    P = np.asarray(P, float); m = len(P); T = (np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]; th = np.arange(n) * TAU / n
    if side is not None: B = np.repeat(np.array([side], float), m, 0); A = np.cross(B, T); A /= np.linalg.norm(A, axis=1)[:, None]
    else:
        a = np.cross(T[0], (0, 0, 1) if abs(T[0][2]) < .9 else (0, 1, 0)); a /= np.linalg.norm(a); A = [a]
        for i in range(1, m): a = A[-1] - (A[-1] @ T[i]) * T[i]; A.append(a / np.linalg.norm(a))
        A = np.array(A); B = np.cross(T, A)
        if closed:      # spread the twist that is left over
            e = math.atan2(np.cross(A[-1], A[0]) @ T[0], A[-1] @ A[0]); w = np.linspace(0, e, m)[:, None]; A, B = A * np.cos(w) + B * np.sin(w), B * np.cos(w) - A * np.sin(w)
    S = [(sec(th, i / (m - 1)) if callable(sec) else np.stack([np.cos(th), np.sin(th)], 1) * (sec if np.isscalar(sec) else sec[i])) for i in range(m)]; R = [P[i] + S[i][:, :1] * A[i] + S[i][:, 1:] * B[i] for i in range(m)]
    if not closed and cap:
        r0, r1 = np.abs(S[0]).min(1).max(), np.abs(S[-1]).min(1).max(); r0, r1 = min(np.linalg.norm(S[0], axis=1)), min(np.linalg.norm(S[-1], axis=1)); lo, hi = [], []
        for q in (25, 50, 72): c, s = math.cos(math.radians(q)), math.sin(math.radians(q)); lo.insert(0, P[0] - T[0] * r0 * s + (R[0] - P[0]) * c); hi.append(P[-1] + T[-1] * r1 * s + (R[-1] - P[-1]) * c)
        tips = [P[0] - T[0] * r0, P[-1] + T[-1] * r1]; R = lo + R + hi
    V = np.vstack(R); F = grid(n, len(R), True)
    if closed: k = (len(R) - 1) * n; F += [(k + i, k + (i + 1) % n, (i + 1) % n, i) for i in range(n)]
    else:
        if not cap: tips = [P[0], P[-1]]
        a = len(V); k = (len(R) - 1) * n; V = np.vstack([V, tips]); F += [(a, (i + 1) % n, i) for i in range(n)] + [(a + 1, k + i, k + (i + 1) % n) for i in range(n)]
    put(name, V, F, mat); return R

def az(a, r, z): return (r * math.sin(a), -r * math.cos(a), z)

# ------------------------------------------------------------------ tank, filler, burner
DENTS = [(math.radians(12), .024, .011, .0008), (math.radians(-52), .016, .009, .0006), (math.radians(75), .028, .013, .0007), (math.radians(160), .020, .015, .0010), (math.radians(-110), .025, .012, .0007)]
def dents(r, z, u):
    d = 0
    for a, h, w, deep in DENTS: q = (np.mod(u - a + PI, TAU) - PI) * .066; d = d + deep * np.exp(-(q * q + (z - h) ** 2) / (w * w))
    side = smooth(.007, .012, z) * (1 - smooth(.033, .037, z)); wave = .00012 * np.sin(5 * u + 40 * z) + .00010 * np.sin(9 * u + 1.3) * np.sin(z * 170); top = smooth(.0425, .046, z) * (r > .034) * np.exp(-((np.mod(u - 2.6 + PI, TAU) - PI) / .32) ** 2) * np.exp(-((r - .046) / .008) ** 2) * .0009
    return r - d * side + wave * side, z - top + .00012 * np.sin(4 * u + 2) * smooth(.0425, .046, z) * smooth(.024, .034, r)
solid_spin('fount', FOUNT, 'paint', 256, dents)
f_prof = rounded(FOUNT); shoulder = f_prof[(f_prof[:, 1] > .0418)]; fount_z = lambda r: np.interp(r, shoulder[::-1, 0], shoulder[::-1, 1])

tilt = math.radians(21); c0 = np.array(az(FILL_AZ, FILL_R, float(fount_z(FILL_R)))); ax = np.array((math.sin(FILL_AZ) * math.sin(tilt), -math.cos(FILL_AZ) * math.sin(tilt), math.cos(tilt))); ex = np.cross((0, 0, 1), ax); ex /= np.linalg.norm(ex); ey = np.cross(ax, ex)
def on_filler(V): return c0 + V[:, :1] * ex + V[:, 1:2] * ey + V[:, 2:] * ax
solid_spin('filler_neck', [(0, -.003, 0), (.0118, -.003, 0), (.0118, .0004, .0004), (.0108, .0012, .0006), (.0104, .0018, .0003), (.0104, .0050, .0004), (0, .0050, 0)], 'paint', 96, None, on_filler)
def flutes(r, z, u): return r + np.where(r > .0112, .00032 * np.cos(30 * u) * smooth(.0022, .0032, z) * (1 - smooth(.0078, .0090, z)), 0), z
solid_spin('filler_cap', [(0, .0020, 0), (.0119, .0020, .0004), (.0126, .0026, .0005), (.0124, .0086, .0012), (.0100, .0096, .0006), (.0094, .0091, .0006), (.0050, .0098, .004), (0, .0100, 0)], 'brass', 240, flutes, on_filler)

def slot(a, b, n=4.):
    def f(x, y, r, u): c, s = np.sin(u), -np.cos(u); k = (np.abs(c / a) ** n + np.abs(s / b) ** n) ** (-1 / n); return k * c, k * s
    return f
def slotted(a, b, r0, r1):
    s = slot(a, b)
    def f(x, y, r, u): w = 1 - smooth(r0, r1, r); X, Y = s(x, y, r, u); g = 1 + np.clip((r - r0) / r0, 0, 9) * .5; return x * (1 - w) + X * w * g, y * (1 - w) + Y * w * g
    return f
def knurl(r, z, u): return r + np.where(r > .0200, .00025 * np.cos(40 * u), 0), z
spin('burner_collar', [(.0120, .0612, 0), (.0192, .0610, .0005), (.0206, .0618, .0005), (.0206, .0660, .0006), (.0186, .0672, .0006), (.0110, .0674, 0)], 'brass', 240, bump=knurl)
BODY = [(.0076, .0678, 0), (.0170, .0678, .0008), (.0180, .0687, .0006), (.0180, .0742, 0)]
spin('burner_body', BODY, 'brass', 160, [(along(BODY, z=.0718), 20, .0013, .0011, 0)], warp=slotted(.0074, .0020, .0076, .0150))
CONE = [(.0186, .0738, 0), (.0192, .0744, .0006), (.0188, .0772, .0008), (.0182, .0800, .003), (.0168, .0852, .006), (.0130, .0895, .006), (.0088, .0915, .002), (.0080, .0926, 0)]
spin('burner_cone', CONE, 'brass', 160, [(along(CONE, z=.0790), 20, .0012, .0012, 0)], bump=lambda r, z, u: (r, z + .0009 * np.cos(2 * u) * (1 - smooth(.009, .014, r)) * -1), warp=slotted(.0083, .0029, .0080, .0150))
f_w = slot(.0072, .0018, 6)
u = np.linspace(0, TAU, 97)[:-1]; zs = np.linspace(.0650, .0918, 14); uv = [(a, z) for z in zs for a in u]; skin('wick_tube', uv, grid(96, 14, True), lambda a, z: np.stack([*f_w(0, 0, 0, a), z], -1), SHEET, 'brass')
def wsec(th, t):
    c, s = np.cos(th), np.sin(th); k = (np.abs(c / .0011) ** 3.2 + np.abs(s / .0064) ** 3.2) ** (-1 / 3.2); q = np.stack([k * c, k * s], 1); return q * (1 - .14 * smooth(.93, 1, t))
P = np.stack([np.zeros(40), np.zeros(40), np.linspace(.0655, .0929, 40)], 1); a = len(PARTS); R = sweep('wick', P, wsec, 'wick', 72, side=(1, 0, 0))
V, F, m = PARTS['wick']; V[:, 2] += smooth(.0905, .0929, V[:, 2]) * (.0005 * np.sin(V[:, 0] * 900 + 1) + .0003 * np.sin(V[:, 0] * 2300)); PARTS['wick'] = (V, F, m)
kd = np.array((math.sin(KNOB_AZ), -math.cos(KNOB_AZ), 0)); up = np.array((0, 0, 1.)); ks = np.cross(up, kd); k0 = np.array((0, 0, KNOB_Z))
sweep('wick_shaft', [k0 + kd * q for q in np.linspace(.0028, .0560, 40)], .0010, 'brass', 14)
def on_knob(V): return k0 + kd * .0545 + V[:, :1] * ks + V[:, 1:2] * up + V[:, 2:] * kd
solid_spin('wick_knob', [(0, -.0016, 0), (.0022, -.0016, .0003), (.0025, -.0004, .0003), (.0074, -.0004, .0003), (.0085, .0000, .0003), (.0085, .0014, .0003), (.0074, .0017, .0003), (.0056, .0011, .0006), (.0030, .0011, .0005), (.0026, .0020, .0005), (0, .0021, 0)], 'brass', 240, lambda r, z, u: (r + np.where(r > .0078, .00028 * np.cos(40 * u), 0), z), on_knob)

# ------------------------------------------------------------------ air tubes, their solder, head, chimney, hood
def tube_section(th, t):
    c, s = np.cos(th), np.sin(th); k = (np.abs(c / TUBE_A) ** 2.35 + np.abs(s / TUBE_B) ** 2.35) ** (-1 / 2.35); d = lambda a: np.mod(th - a + PI, TAU) - PI
    e = smooth(.02, .10, t) * (1 - smooth(.90, .97, t)); k = k + .00060 * np.exp(-(d(PI) / .12) ** 4) + e * .00045 * np.exp(-(d(0) / .10) ** 4) + e * .00085 * (np.exp(-(d(PI / 2) / .22) ** 4) + np.exp(-(d(-PI / 2) / .22) ** 4)); return np.stack([k * c, k * s], 1)
def tube_line(sgn):
    lower = curve([(.0525, 0, .0445), (.0538, 0, .0525), (.0566, 0, .0620), (.0594, 0, .0730), (.0610, 0, .0860), (TUBE_X, 0, .1000), (TUBE_X, 0, .1150)], .0016); zb = TOP_Z - BEND; mid = [(TUBE_X, 0, z) for z in np.linspace(.1166, zb - .001, 34)]; arc = [(TUBE_X - BEND + BEND * math.cos(q), 0, zb + BEND * math.sin(q)) for q in np.linspace(0, PI / 2, 26)]; end = [(x, 0, TOP_Z) for x in (.0361, .0347, .0333)]; P = np.vstack([lower, mid, arc, end])
    k = smooth(.08, .12, P[:, 2]) * (1 - smooth(.150, .175, P[:, 2])); P[:, 0] += k * .0005 * np.sin((P[:, 2] - .1) * 60 + sgn) - .0003 * k; P[:, 0] *= sgn; return P
def bead(R, inside, r):
    """Solder where the rows R of a tube cross a surface: a lumpy line along the crossing."""
    R = np.array(R); n = R.shape[1]; L = []
    for j in range(n):
        q = np.array([inside(p) for p in R[:, j]]); i = np.nonzero(np.diff(np.sign(q)))[0]
        if not len(i): return
        i = i[0]; L.append(R[i, j] + (R[i + 1, j] - R[i, j]) * q[i] / (q[i] - q[i + 1]))
    L = np.array(L); m = 150; th = np.linspace(0, 1, m, endpoint=False); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.vstack([L, L[:1]]), axis=0), axis=1))]; L = np.vstack([L, L[:1]]); P = np.stack([np.interp(th * s[-1], s, L[:, k]) for k in range(3)], 1)
    for _ in range(4): P = (np.roll(P, 1, 0) + 2 * P + np.roll(P, -1, 0)) / 4
    a = rng.uniform(0, TAU, 5); w = r * (1 + .22 * np.sin(TAU * 3 * th + a[0]) + .18 * np.sin(TAU * 7 * th + a[1]) + .12 * np.sin(TAU * 13 * th + a[2]) + .06 * np.sin(TAU * 29 * th + a[3])); sweep('solder', P, list(w), 'solder', 12, closed=True)
for sgn, name in ((1, 'tube_right'), (-1, 'tube_left')):
    P = tube_line(sgn)
    def sec(th, t, sgn=sgn): q = tube_section(th, t); return q
    # first axis points outwards on both sides: side x tangent
    R = sweep(name, P, (lambda th, t, sgn=sgn: tube_section(th, t) * (1, sgn)) , 'paint', 64, side=(0, sgn, 0))
    V, F, m = PARTS[name]; q = np.array([.0100, -.0040, .128]) if sgn > 0 else None      # one dent in the right tube
    if sgn > 0: d = np.array([.0690, -.0085, .141]); w = np.exp(-((V - d) ** 2).sum(1) / .0075 ** 2); V -= w[:, None] * np.array([.8, -.6, 0]) * .0014
    bead(R, lambda p: p[2] - fount_z(math.hypot(p[0], p[1])), .00110); bead(R[25:], lambda p: math.hypot(p[0], p[1]) - .0374, .00092)
spin('head', HEAD, 'paint', 160, bump=lambda r, z, u: (r + .00018 * np.sin(3 * u + 1) * (r > .03), z + .00015 * np.sin(2 * u) * (r > .03)))
spin('chimney', CHIMNEY, 'steel', 128)
spin('vent_collar', COLLAR, 'hood', 220, [(along(COLLAR, z=.2148), 22, .0015, .0012, 0), (along(COLLAR, z=.2222), 22, .0017, .0017, 5)])
def hood_shape(r, z, u):
    brim = smooth(.029, .032, r) * (1 - smooth(.0370, .0400, r)); q = lambda a, w: np.exp(-((np.mod(u - a + PI, TAU) - PI) / w) ** 2); edge = smooth(.030, .042, r)
    return r - .0007 * edge * q(.9, .25), z + .00075 * brim * (2 * np.abs(np.cos(9 * u)) ** .8 - 1) + edge * (.0011 * q(.55, .24) - .0008 * q(-.75, .3) + .0008 * q(2.4, .3) + .0003 * np.sin(3 * u)) - .0008 * np.exp(-((r - .017) / .006) ** 2) * q(-.4, .5)
spin('hood', HOOD, 'hood', 252, bump=hood_shape)
sweep('hood_ring_staple', curve([(-.0034, 0, .2560), (-.0033, 0, .2590), (-.0022, 0, .2612), (0, 0, .2621), (.0022, 0, .2612), (.0033, 0, .2590), (.0034, 0, .2560)], .0005), .0008, 'wire', 12)
solid_spin('hood_ring_staple', [(0, .2560, 0), (.0056, .2560, 0), (.0056, .2576, .0005), (.0040, .2583, .001), (0, .2584, 0)], 'hood', 64)
hp = rounded(HOOD)[::-1]; hood_z = lambda r: np.interp(r, hp[:, 0], hp[:, 1]) + SHEET / 2
tq = np.linspace(0, TAU, 90, endpoint=False)
for a in np.radians(np.arange(2, 60, .5)):
    d = np.array((math.cos(a), 0, -math.sin(a))); P = np.array((0, 0, .2621 - .0008 - .0010)) + .0100 * d + .0100 * (-np.cos(tq)[:, None] * d + np.sin(tq)[:, None] * np.array((0, 1, 0))); rr = np.hypot(P[:, 0], P[:, 1]); gap = (P[:, 2] - .0009 - np.maximum(hood_z(rr), np.where(rr < .0062, .2585, 0))).min()
    if gap < .00025: break
    ring = P
sweep('hood_ring', ring, .0009, 'wire', 14, closed=True)

# ------------------------------------------------------------------ what goes up and down: plate, globe, bell, cage
spin('globe_plate', PLATE, 'steel', 160, [(along(PLATE, r=.0236), 40, .0010, .0010, 0), (along(PLATE, r=.0282), 40, .0010, .0010, 3)])
gf = PchipInterpolator(*np.array(GLOBE).T); gz = np.linspace(GLOBE[0][0], GLOBE[-1][0], 90)
u = np.arange(160) * TAU / 160; uv = [(a, z) for z in gz for a in u]
def globe_at(a, z): r = gf(z) + .00013 * np.sin(2 * a + 1) * np.sin(z * 60) + .00005 * np.sin(5 * a + z * 90); return np.stack([r * np.sin(a), -r * np.cos(a), z], -1)
skin('globe', uv, grid(160, 90, True), globe_at, GLOBE_T, 'glass')
spin('bell', BELL, 'steel', 160)
cf = PchipInterpolator(*np.array(CAGE).T); zc = np.linspace(CAGE[0][0], CAGE[-1][0], 90)
for face in (0, PI):
    for sgn in (1, -1):
        A = sgn * CROSS_A * np.clip((zc - CROSS_Z) / .044, -1.05, 1.05); r = cf(zc) + (.0019 * np.exp(-(A / .13) ** 2) if sgn > 0 else 0); wob = .010 * np.sin(zc * 130 + face + sgn); P = np.array([az(face + a, q, z) for a, q, z in zip(A + wob * np.sin((zc - zc[0]) / (zc[-1] - zc[0]) * PI), r, zc)]); sweep('guard_wires', P, CAGE_R, 'wire', 12)
for sgn in (1, -1): sweep('guard_wires', curve([(sgn * x, 0, z) for x, z in ((.0360, .0768), (.0415, .0818), (.0450, .0890), (.0463, .0970), (.0465, .1060), (.0465, .1180), (.0465, .1300), (.0460, .1420), (.0440, .1520), (.0400, .1600), (.0344, .1657))], .0012), CAGE_R, 'wire', 12)
for z in HOOP_Z:
    a = np.linspace(0, TAU, 200, endpoint=False); b = cf(z) + .00165; r = b + (.0465 - .00165 - b) * np.sin(a) ** 4; P = np.stack([r * np.sin(a), -r * np.cos(a), z + .0004 * np.sin(a + z * 50) + .0002 * np.sin(3 * a)], 1); sweep('guard_hoops', P, CAGE_R, 'wire', 12, closed=True)

# ------------------------------------------------------------------ lever, eyes, ears, handle
def fillet_line(P, r, step=.0012): return rounded([(*p, r) for p in P], step, math.radians(14))
s = np.array((0, -.6, .8)); base = np.array((.0730, SHAFT_Y, SHAFT_Z)); L = fillet_line([(-.0650, SHAFT_Y, SHAFT_Z), (-.0285, SHAFT_Y, SHAFT_Z), (-.0285, SHAFT_Y + CRANK, SHAFT_Z), (.0285, SHAFT_Y + CRANK, SHAFT_Z), (.0285, SHAFT_Y, SHAFT_Z), tuple(base), tuple(base + s * .0400)], .0030)
n = np.array((0, .8, .6)); c = base + s * .0400 - n * .0062; q = np.linspace(.1, math.radians(325), 40); loop = np.array([c + .0062 * (math.cos(a) * n + math.sin(a) * s) + np.array((.0012 * a / q[-1], 0, 0)) for a in q]); sweep('lift_lever', np.vstack([L, loop]), LEVER_R, 'wire', 16)
for sgn, name in ((1, 'right'), (-1, 'left')):
    x = sgn * .0595; e = 'lever_eye_' + name; P = [(x, SHAFT_Y + .0021 * math.cos(a), SHAFT_Z + .0021 * math.sin(a)) for a in np.linspace(0, TAU, 36, endpoint=False)]
    sweep(e, P, lambda th, t: np.stack([.0006 * np.cos(th), .0022 * np.sin(th)], 1) if False else np.stack([.0006 * np.sign(np.cos(th)) * np.abs(np.cos(th)) ** .7, .0020 * np.sign(np.sin(th)) * np.abs(np.sin(th)) ** .7], 1), 'solder', 16, closed=True, side=(1, 0, 0))
    P = curve([(sgn * .0545, 0, .1180), (sgn * .0520, .0004, .1180), (sgn * .0495, .0016, .1180), (sgn * .0472, .0026, .1180), (sgn * .0447, .0019, .1180), (sgn * .0439, 0, .1180), (sgn * .0447, -.0019, .1180), (sgn * .0472, -.0026, .1180), (sgn * .0495, -.0016, .1180), (sgn * .0520, -.0004, .1180), (sgn * .0545, 0, .1180)], .0006); P[:, 2] += np.linspace(-.0006, .0006, len(P)); sweep('guide_' + name, P, .00065, 'wire', 10)
    def on_ear(V, sgn=sgn): return np.stack([sgn * (TUBE_X + TUBE_A + V[:, 2]), V[:, 0], PIVOT_Z + V[:, 1]], 1)
    spin('bail_ear_' + name, [(.0082, -.0028, 0), (.0080, .0004, .0008), (.0060, .0010, .0010), (.0046, .0026, .0012), (.0023, .0028, 0)], 'paint', 64, frame=on_ear)
def on_stop(V): return np.array((.0668, -.0088, .0975)) + np.stack([V[:, 2], V[:, 0], V[:, 1]], 1)
solid_spin('lever_stop', [(0, -.001, 0), (.0024, -.001, 0), (.0022, .0030, .0008), (.0012, .0046, .0012), (0, .0050, 0)], 'paint', 40, frame=on_stop)
B = [(BAIL_X - .0024, PIVOT_Z), (BAIL_X - .0016, PIVOT_Z), (BAIL_X - .0007, PIVOT_Z + .0007), (BAIL_X, PIVOT_Z + .0024), (BAIL_X + .0002, PIVOT_Z + .012), (BAIL_X + .0004, PIVOT_Z + .032), (BAIL_X, PIVOT_Z + .058)]; zt = PIVOT_Z + .058; H = BAIL_TOP - zt
arch = [(BAIL_X * math.copysign(abs(math.cos(a)) ** (2 / 2.15), math.cos(a)), zt + H * math.sin(a) ** (2 / 2.15)) for a in np.linspace(.12, PI - .12, 60)]
pts = B + arch + [(-x, z) for x, z in B[::-1]]; P = np.array([(x, 0, z) for x, z in pts]); P = curve(P, .0015); w = smooth(PIVOT_Z + .01, PIVOT_Z + .09, P[:, 2]); P[:, 2] += .0028 * np.exp(-(P[:, 0] / .0065) ** 2) * (P[:, 2] > .3) - .0009 * np.exp(-((P[:, 0] - .038) / .012) ** 2) * w; P[:, 0] += w * (.0006 * np.sin((P[:, 2] - .2) * 40)); P[:, 1] = w * (.0011 * np.sin(P[:, 0] * 45 + .6)); ln = math.radians(-2.5); d = P - (0, 0, PIVOT_Z); P = np.stack([P[:, 0], d[:, 1] * math.cos(ln) - d[:, 2] * math.sin(ln), PIVOT_Z + d[:, 1] * math.sin(ln) + d[:, 2] * math.cos(ln)], 1); sweep('bail', P, BAIL_R, 'wire', 16)

# ------------------------------------------------------------------ flame: a closed skin round the glowing gas
h = np.linspace(0, 1, 40); k = np.sqrt(np.clip(1 - np.maximum(0, (h - .25) / .75) ** 2, 0, 1)); fl = np.stack([np.zeros(40), np.zeros(40), FLAME['z'] - .001 + h * (FLAME['h'] + .0035)], 1)
def fsec(th, t, more=0.): q = max(.004, 1 - max(0, (t - .3) / .7) ** 6) ** .5 * smooth(-.9, .12, t); return np.stack([np.cos(th) * (FLAME['b'] + .0006 + more) * q, np.sin(th) * (FLAME['a'] + .0010 + more) * q], 1)
for more in (0., .0004): sweep('flame', fl + [0, 0, more], lambda th, t, more=more: fsec(th, t, more), 'flame', 40, side=(1, 0, 0), cap=False)      # two skins: a ray adds a quarter of the light at each of four crossings, so that the renderer's limit for a single bright sample is not hit

# ------------------------------------------------------------------ nothing made by hand is quite true: one soft bend for everything, so that what touches goes on touching
a = rng.uniform(0, TAU, 9)
def bend(V):
    x, y, z = V.T; w = smooth(.004, .06, z); return V + np.stack([w * (.0010 * (z - .06) / .2 + .00030 * np.sin(z * 34 + a[0]) + .00018 * np.sin(y * 60 + a[1])), w * (.0016 * (z - .06) / .2 + .00030 * np.sin(z * 29 + a[2]) + .00018 * np.sin(x * 55 + a[3])), w * (.00022 * np.sin(x * 48 + a[4]) + .00018 * np.sin(y * 52 + a[5]))], 1)
bpy.ops.wm.read_factory_settings(use_empty=True); COL = bpy.data.collections.new('LANTERN'); bpy.context.scene.collection.children.link(COL); OB = {}
for name, (V, F, mat) in PARTS.items():
    V = bend(V); me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], F); me.validate(); me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool)); me.update(); o = bpy.data.objects.new(name, me); COL.objects.link(o); OB[name] = o; o['mat'] = mat
print(sorted([(2 * len(f[1]), n) for n, f in PARTS.items()])[::-1][:16]); print('shape', sum(len(f[1]) for f in PARTS.values()), 'faces', round(time.time() - T0, 1), 's')
# ------------------------------------------------------------------ what time did, point by point: worn edges, corners that hold dirt, places that rust, soot, runs, oil, hands
def around(a, b): return (a - b + PI) % TAU - PI
def attributes():
    from numpy.linalg import norm
    data = {}; vv, ff, base = [], [], 0; dirs = rng.normal(size=(18, 3)); dirs /= norm(dirs, axis=1)[:, None]
    for name, o in OB.items():
        me = o.data; V = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', V); V = V.reshape(-1, 3); N = np.empty(len(V) * 3); me.vertices.foreach_get('normal', N); N = N.reshape(-1, 3); E = np.empty(len(me.edges) * 2, int); me.edges.foreach_get('vertices', E); data[name] = (V, N, E.reshape(-1, 2))
        if name not in ('globe', 'flame'): vv.append(V); ff += [tuple(i + base for i in p.vertices) for p in me.polygons]; base += len(V)
    tree = BVHTree.FromPolygons(np.vstack(vv).tolist(), ff)
    for name, (V, N, E) in data.items():
        o = OB[name]; me = o.data; n = len(V); x, y, z = V.T; r = np.hypot(x, y); a = np.arctan2(x, -y)          # a: angle from the front, right is plus
        def spread(q, w, k=20):
            d, i = cKDTree(V).query(V, k=min(k, n)); g = np.exp(-(d / w) ** 2); return (q[i] * g).sum(1) / g.sum(1)
        cnt = np.bincount(E.ravel(), minlength=n); S = np.zeros((n, 3)); np.add.at(S, E[:, 0], V[E[:, 1]]); np.add.at(S, E[:, 1], V[E[:, 0]]); le = norm(V[E[:, 0]] - V[E[:, 1]], axis=1); L2 = (np.bincount(E[:, 0], le ** 2, n) + np.bincount(E[:, 1], le ** 2, n)) / cnt
        k = -2 * ((S / cnt[:, None] - V) * N).sum(1) / L2 / 1000; edge = spread(smooth(.12, .8, k), .0009)      # bend per mm, outward ones only
        cav = np.zeros(n)
        if name not in ('globe', 'flame', 'wick'):
            for i in range(n):
                p, q, hit = Vector(V[i] + N[i] * .00012), N[i], 0.
                for d in dirs:
                    w = d @ q
                    if w < 0: d = -d
                    h = tree.ray_cast(p, d, .011)
                    if h[0] is not None: hit += abs(w) * (1 - h[3] / .011)
                cav[i] = hit
            cav = np.clip(cav / (np.abs(dirs @ N.T).sum(0)) * 1.5, 0, 1); cav = spread(cav, .0010)
        g = lambda q, c, w: np.exp(-((q - c) / w) ** 2); foot = sum(np.exp(-((x - s * .054) ** 2 + y ** 2 + (z - .049) ** 2) / .011 ** 2) for s in (1, -1)); big = np.array([.5 + .42 * (mnoise.noise(Vector(q / .030)) + .5 * mnoise.noise(Vector(q / .015)) + .25 * mnoise.noise(Vector(q / .0075))) for q in V + .37]); rust = np.zeros(n); soot = np.zeros(n); run = np.zeros(n); oil = np.zeros(n); hand = np.zeros(n)
        if name == 'fount':
            rust = 1.0 * (1 - smooth(.004, .013, z)) + .55 * g(z, .0386, .0024) + .8 * foot + .35 * g(r, .034, .004) * (z > .05)
            for c, w, m in ((-1.32, .10, .9), (-.95, .05, .6), (-.35, .07, .75), (.18, .035, .5), (.62, .09, .9), (1.45, .08, .9), (2.2, .1, .8), (-2.4, .1, .8)): run += m * np.exp(-(around(a, c + .02 * np.sin(z * 300)) / w) ** 2) * smooth(.004, .036, z) ** .6 * (z < .040)
            d = norm(V - c0, axis=1); down = np.exp(-(around(a, FILL_AZ) / .16) ** 2) * (z < .046) * smooth(.012, .03, z); oil = np.clip(1.1 * np.exp(-(d / .0165) ** 2) + .9 * down, 0, 1)
        if name.startswith('tube'):
            rust = .9 * foot + .5 * np.exp(-((np.abs(x) - .068) ** 2 + y ** 2 + (z - PIVOT_Z) ** 2) / .010 ** 2) + .35 * (np.abs(x) < .045) * (z > .15); run = .8 * np.exp(-(y / .003) ** 2) * (np.abs(x) > .06) * smooth(.11, .165, z) * (z < .168); hand = .5 * smooth(.10, .13, z) * (1 - smooth(.15, .17, z))
            soot = np.clip(.30 * smooth(.185, .210, z) + (.52 + .25 * np.sin(z * 90 + x * 40)) * smooth(.1, .9, -N[:, 0] * np.sign(x)) * smooth(.055, .10, z), 0, 1)
        if name == 'head': rust = .5 * (1 - smooth(.1905, .1945, z)) + .4 * smooth(.2085, .2115, z); soot = .30 + .45 * smooth(.2075, .2120, z) + .4 * (r < .031)
        if name == 'hood': rust = .9 * (z < .2262 + .001) + .45 * g(z, .2362, .0025) + .5 * smooth(.250, .258, z); soot = np.clip(1.0 * (N[:, 2] < -.15) + .36 * np.clip(np.cos(a - .5), 0, 1) * (1 - smooth(.228, .250, z)) + .16 + .3 * smooth(.246, .258, z), 0, 1)
        if name == 'vent_collar': rust = np.full(n, .5); soot = .55 + .45 * smooth(.2165, .2215, z)
        if name == 'chimney': soot = np.full(n, .9)
        if name == 'bell': soot = .30 + .5 * (N[:, 2] < -.3) + .4 * g(z, .1735, .003); rust = .5 * g(z, .1655, .0015); hand = .3 * (z > .176)
        if name == 'globe_plate': rust = .7 * smooth(.0760, .0795, z); soot = .72 * (r < .0335)
        if name in ('guard_wires', 'guard_hoops'): soot = .45 * smooth(.135, .166, z); rust = .5 * g(z, .1655, .004) + .6 * g(z, .0775, .004) + .45 * g(z, HOOP_Z[0], .002) + .45 * g(z, HOOP_Z[1], .002)
        if name == 'bail': hand = g(z, .335, .022); rust = .8 * (1 - smooth(.175, .20, z)) + .55
        if name == 'lift_lever': hand = np.exp(-((z - .108) ** 2 + (y + .010) ** 2) / .012 ** 2); rust = .35 * np.exp(-((np.abs(x) - .0595) / .004) ** 2)
        if name == 'burner_cone': soot = np.clip(.46 + .9 * smooth(.0860, .0915, z), 0, 1)
        if name == 'wick_tube': soot = smooth(.080, .090, z)
        if name == 'solder': rust = .4 * (z < .1)
        if name == 'globe':
            t = smooth(.128, .171, z + .006 * np.sin(2 * a + .8) + .003 * np.sin(5 * a)); soot = .95 * t ** 1.7 + .10 * smooth(.10, .13, z); rust = (1 - smooth(.075, .095, z)) * .9
        for key, q in dict(big=big, edge=edge, cav=cav, rust=rust, soot=soot, run=run, oil=oil, hand=hand).items(): me.attributes.new(key, 'FLOAT', 'POINT').data.foreach_set('value', np.clip(q, 0, 1).astype(np.float32))

class Mat:
    """A material written like a sum instead of a web of nodes."""
    def __init__(s, name): s.m = bpy.data.materials.new(name); s.m.use_nodes = True; s.t = s.m.node_tree; s.t.nodes.clear(); s.out = s.add('ShaderNodeOutputMaterial'); s.co = s.add('ShaderNodeTexCoord').outputs['Object']
    def add(s, kind, **kw):
        n = s.t.nodes.new(kind); [setattr(n, k, v) for k, v in kw.items()]; return n
    def put(s, sock, v):
        if isinstance(v, bpy.types.NodeSocket): s.t.links.new(v, sock)
        elif v is not None: sock.default_value = (*v, 1) if isinstance(v, tuple) and len(v) == 3 and sock.type == 'RGBA' else v
    def op(s, kind, a, b=None, clamp=False): n = s.add('ShaderNodeMath', operation=kind, use_clamp=clamp); s.put(n.inputs[0], a); s.put(n.inputs[1], b); return n.outputs[0]
    def sum(s, *w):
        """sum((weight, value), ..., constant)"""
        r = None
        for q in w: v = s.op('MULTIPLY', q[1], q[0]) if isinstance(q, tuple) else q; r = v if r is None else s.op('ADD', r, v)
        return r
    def mul(s, a, b): return s.op('MULTIPLY', a, b)
    def inv(s, a): return s.op('SUBTRACT', 1., a, True)
    def step(s, x, lo, hi, to=(0., 1.)): n = s.add('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP'); s.put(n.inputs['Value'], x); n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = lo, hi; n.inputs['To Min'].default_value, n.inputs['To Max'].default_value = to; return n.outputs['Result']
    def at(s, scale, turn=(0, 0, 0), move=(0, 0, 0)): n = s.add('ShaderNodeMapping'); s.put(n.inputs['Vector'], s.co); n.inputs['Scale'].default_value = scale; n.inputs['Rotation'].default_value = turn; n.inputs['Location'].default_value = move; return n.outputs[0]
    def noise(s, size, detail=5., rough=.55, warp=0., vec=None): n = s.add('ShaderNodeTexNoise'); s.put(n.inputs['Vector'], vec or s.co); n.inputs['Scale'].default_value = 1 / size; n.inputs['Detail'].default_value = detail; n.inputs['Roughness'].default_value = rough; n.inputs['Distortion'].default_value = warp; return n.outputs[0]
    def attr(s, name): n = s.add('ShaderNodeAttribute', attribute_name=name); return n.outputs['Fac']
    def mix(s, f, a, b): n = s.add('ShaderNodeMix', data_type='RGBA'); s.put(n.inputs[0], f); s.put(n.inputs[6], a); s.put(n.inputs[7], b); return n.outputs[2]
    def lerp(s, f, a, b): n = s.add('ShaderNodeMix', data_type='FLOAT'); s.put(n.inputs[0], f); s.put(n.inputs[2], a); s.put(n.inputs[3], b); return n.outputs[0]
    def bump(s, h, dist, strength=1., normal=None): n = s.add('ShaderNodeBump'); s.put(n.inputs['Height'], h); n.inputs['Distance'].default_value = dist; n.inputs['Strength'].default_value = strength; s.put(n.inputs['Normal'], normal); return n.outputs[0]
    def up(s): g = s.add('ShaderNodeNewGeometry'); x = s.add('ShaderNodeSeparateXYZ'); s.put(x.inputs[0], g.outputs['Normal']); return x.outputs[2]
    def principled(s, **kw):
        n = s.add('ShaderNodeBsdfPrincipled'); [s.put(n.inputs[k.replace('_', ' ')], v) for k, v in kw.items()]; return n.outputs[0]
    def done(s, sh, vol=None): s.put(s.out.inputs[0], sh) if sh else None; s.put(s.out.inputs[1], vol) if vol else None; return s.m

RUST = ((.055, .020, .009), (.150, .056, .020), (.225, .098, .038)); SOOT = (.0050, .0042, .0036); DUST = (.215, .178, .130)
def rust_colour(s): a, b = s.noise(.0045, 3, .65), s.noise(.0008, 2, .6); return s.mix(s.step(s.sum((.6, b), (.4, a)), .53, .66), s.mix(s.step(s.sum((.6, a), (.4, b)), .38, .56), RUST[0], RUST[1]), RUST[2])
def paint(name, bias=0., burnt=0.):
    s = Mat(name); edge, cav, rb, soot, run, oil, hand = (s.attr(q) for q in ('edge', 'cav', 'rust', 'soot', 'run', 'oil', 'hand')); big, mid, small, grain = s.attr('big'), s.noise(.0085, 5, .62, .4), s.noise(.0016, 3, .6), s.noise(.00028, 3, .6); up = s.up()
    wear = s.sum((.56, mid), (.26, small), (.24, edge), (.165, rb), (.05, run), (.07, hand), (.46, big), -.132 + bias); chip = s.step(wear, .622, .636); near = s.step(wear, .545, .628); halo = s.step(wear, .604, .620)
    rusty = s.step(s.sum((1., s.noise(.0042, 3, .6)), (.35, rb), (-.22, edge), (-.10, hand)), .34, .52); rusty_all = s.mul(chip, rusty); bare = s.mul(chip, s.inv(rusty))
    fade = s.step(s.sum((.50, big), (.35, mid), (.15, small), (.10, up)), .30, .76); col = s.mix(fade, (.036, .062, .051), (.105, .140, .116)); col = s.mix(s.mul(s.step(small, .52, .74), .15), col, (.135, .162, .138))
    if burnt: col = s.mix(s.mul(s.step(s.sum((.7, mid), (.5, soot)), .45, .8), burnt), col, (.062, .045, .031))
    scr = None
    for turn, k in (((.3, .5, .2), .0), ((1.1, -.4, 1.0), 9.), ((-.7, .9, 2.1), 4.)): q = s.step(s.noise(1., 1., .5, 0., s.at((3200, 3200, 45), turn, (k, k, k))), .715, .75); scr = q if scr is None else s.op('MAXIMUM', scr, q)
    scr = s.mul(scr, s.step(s.sum((1., mid), (.3, edge), (.35, hand)), .42, .62)); col = s.mix(s.mul(scr, .55), col, (.17, .19, .165)); col = s.mix(s.mul(near, .42), col, (.075, .040, .018))
    flow = s.step(s.noise(1., 4., .55, 0., s.at((420, 420, 26))), .40, .66); run_ = s.mul(s.mul(run, flow), .92); col = s.mix(run_, col, s.mix(small, (.085, .032, .011), (.20, .082, .026))); col = s.mix(s.mul(halo, .75), col, (.028, .022, .017))
    steel = s.mix(small, (.13, .12, .11), (.30, .285, .265)); col = s.mix(chip, col, s.mix(rusty, steel, rust_colour(s)))
    grime = s.mul(s.step(cav, .30, .95), s.step(s.sum((1., mid), (.4, cav)), .45, .80)); col = s.mix(s.mul(grime, .72), col, (.026, .019, .012))
    dust = s.mul(s.mul(s.step(up, .25, .95), s.step(s.sum((.55, mid), (.40, small), (.15, big), (.25, cav)), .42, .74)), s.inv(s.mul(oil, 1.2))); col = s.mix(s.mul(dust, .52), col, DUST); wet = s.mul(oil, s.step(s.sum((.7, mid), (.35, oil)), .42, .60)); col = s.mix(s.mul(wet, .50), col, (.014, .014, .010))
    black = s.step(s.sum((1., soot), (.65, mid), (.25, small)), .72, 1.25); col = s.mix(s.mul(black, .93), col, SOOT)
    ro = s.lerp(s.step(s.sum((.5, mid), (.5, small)), .35, .65), .30, .52); ro = s.lerp(s.mul(near, .5), ro, .7); ro = s.lerp(run_, ro, .78); ro = s.lerp(chip, ro, s.lerp(rusty, s.lerp(small, .28, .55), .88)); ro = s.lerp(s.mul(dust, .8), ro, .85); ro = s.lerp(grime, ro, .8); ro = s.lerp(wet, ro, .16); ro = s.lerp(black, ro, .88)
    h = s.sum((-1.0, chip), (.5, halo), (.55, s.mul(rusty_all, s.noise(.0007, 2, .65))), (.35, s.mul(rusty_all, grain)), (.16, s.noise(.0011, 2, .5)), (-.35, scr), (.18, s.mul(dust, grain)), (.25, s.mul(black, grain))); nr = s.bump(s.noise(.026, 1, .4), .0011, .55); nr = s.bump(h, .00013, .9, nr)
    return s.done(s.principled(Base_Color=col, Metallic=s.mul(bare, s.inv(black)), Roughness=ro, Normal=nr, Specular_IOR_Level=.5))

def metal(name, light, dark, bias, tint=None, green=0., dull=0.):
    """Bare metal gone dull, with rust (or verdigris), handled places and soot."""
    s = Mat(name); edge, cav, rb, soot, hand = (s.attr(q) for q in ('edge', 'cav', 'rust', 'soot', 'hand')); big, mid, small, grain = s.attr('big'), s.noise(.006, 5, .62, .3), s.noise(.0012, 3, .6), s.noise(.00025, 3, .6)
    old = s.step(s.sum((.6, mid), (.4, small), (.3, cav), (-.25, hand), (-.12, edge)), .34, .62); col = s.mix(old, light, dark)
    if tint: col = s.mix(s.mul(s.step(s.sum((.7, big), (.5, soot)), .40, .80), .7), col, tint)
    eaten = s.step(s.sum((.50, mid), (.36, small), (.24, rb), (.10, cav), (.30, big), (-.22, hand), -.13, bias), .56, .64); spot = s.mix(s.step(mid, .3, .7), (.045, .075, .055), (.10, .19, .145)) if green else rust_colour(s); eaten = s.mul(eaten, green) if green else eaten; col = s.mix(eaten, col, spot)
    grime = s.mul(s.step(cav, .35, 1.), s.step(mid, .35, .65)); col = s.mix(s.mul(grime, .7), col, (.022, .016, .010)); black = s.step(s.sum((1., soot), (.65, mid), (.25, small)), .72, 1.25); col = s.mix(s.mul(black, .94), col, SOOT)
    ro = s.lerp(old, .24 + dull, .50 + dull); ro = s.lerp(s.step(small, .4, .7), ro, .46 + dull); ro = s.lerp(hand, ro, .22); ro = s.lerp(eaten, ro, .86); ro = s.lerp(grime, ro, .75); ro = s.lerp(black, ro, .88); dull = s.op('MAXIMUM', s.op('MAXIMUM', eaten, s.mul(grime, .7)), black)
    h = s.sum((.45, eaten), (.8, s.mul(eaten, s.noise(.0006, 2, .65))), (.4, s.mul(eaten, grain)), (.12, s.noise(1., 3., .5, 0., s.at((2600, 2600, 300)))), (.25, s.mul(black, grain))); nr = s.bump(s.noise(.014, 2, .4), .0005, .5); nr = s.bump(h, .00010, .9, nr)
    return s.done(s.principled(Base_Color=col, Metallic=s.inv(dull), Roughness=ro, Normal=nr, Specular_IOR_Level=s.lerp(black, .5, .08)))

def glass():
    s = Mat('glass'); soot, low = s.attr('soot'), s.attr('rust'); mid, small = s.noise(.012, 6, .6, .5), s.noise(.0012, 4, .6); streak = s.noise(1., 5., .6, .3, s.at((210, 210, 38)))
    clear = s.principled(Base_Color=(.965, .985, .965), Roughness=s.lerp(s.step(mid, .4, .75), .0, .055), IOR=1.49, Transmission_Weight=1., Normal=s.bump(s.noise(.016, 2, .4), .00022, .6))
    film = s.mul(s.step(s.sum((1., soot), (.75, streak), (.25, mid)), .72, 1.55), .93); tr = s.add('ShaderNodeBsdfTransparent'); s.put(tr.inputs[0], (.30, .17, .08)); df = s.add('ShaderNodeBsdfDiffuse'); s.put(df.inputs[0], (.020, .014, .010)); a = s.add('ShaderNodeMixShader'); s.put(a.inputs[0], .55); s.put(a.inputs[1], tr.outputs[0]); s.put(a.inputs[2], df.outputs[0])
    wipe = s.step(s.noise(1., 3., .5, 1.2, s.at((60, 60, 150), (.5, .3, 0))), .40, .65); spots = s.step(small, .66, .74); dust = s.sum((.060, s.mul(s.step(mid, .42, .72), wipe)), (.12, s.mul(low, s.step(streak, .30, .65))), (.12, spots), .004); d1 = s.add('ShaderNodeBsdfDiffuse'); s.put(d1.inputs[0], (.34, .30, .24)); d2 = s.add('ShaderNodeBsdfTranslucent'); s.put(d2.inputs[0], (.40, .33, .24)); b = s.add('ShaderNodeMixShader'); s.put(b.inputs[1], d1.outputs[0]); s.put(b.inputs[2], d2.outputs[0])
    x = s.add('ShaderNodeMixShader'); s.put(x.inputs[0], s.mul(dust, .55)); s.put(x.inputs[1], clear); s.put(x.inputs[2], b.outputs[0]); q = s.add('ShaderNodeMixShader'); s.put(q.inputs[0], film); s.put(q.inputs[1], x.outputs[0]); s.put(q.inputs[2], a.outputs[0])
    lp = s.add('ShaderNodeLightPath'); thin = s.add('ShaderNodeBsdfTransparent'); s.put(thin.inputs[0], s.mix(film, s.mix(dust, (.95, .96, .95), (.72, .70, .66)), (.13, .09, .06))); z = s.add('ShaderNodeMixShader'); s.put(z.inputs[0], lp.outputs['Is Shadow Ray']); s.put(z.inputs[1], q.outputs[0]); s.put(z.inputs[2], thin.outputs[0]); return s.done(z.outputs[0])

def wick():
    s = Mat('wick'); x = s.add('ShaderNodeSeparateXYZ'); s.put(x.inputs[0], s.co); z = x.outputs[2]; n = s.noise(.0012, 4, .6); w = s.add('ShaderNodeTexWave'); s.put(w.inputs['Vector'], s.at((1, 1, 1), (0, .78, 0))); w.inputs['Scale'].default_value = 420; char = s.step(s.sum((1., z), (.0012, n)), .0888, .0912); ember = s.mul(s.step(z, .0927, .0934), s.step(n, .45, .6))
    return s.done(s.principled(Base_Color=s.mix(char, s.mix(n, (.30, .22, .13), (.46, .38, .26)), (.0035, .0028, .0025)), Roughness=s.lerp(n, .8, .97), Specular_IOR_Level=.04, Normal=s.bump(w.outputs[1], .0003, .8), Emission_Color=(1., .13, .012), Emission_Strength=s.mul(ember, 1.2)))

def flame():
    """Glowing gas, not a shell. What a volume would add up along the ray is worked out in closed form: the flame is a flat oval column whose width
    changes with height; each ray has a nearest point to its middle and a length inside. Much quicker than a volume and without grain."""
    s = Mat('flame'); F = FLAME; g = s.add('ShaderNodeNewGeometry'); x = s.add('ShaderNodeSeparateXYZ'); s.put(x.inputs[0], s.at((1, 1, 1), (0, 0, 0), tuple(-FC))); i = s.add('ShaderNodeSeparateXYZ'); s.put(i.inputs[0], g.outputs['Incoming']); div, mul = (lambda a, b: s.op('DIVIDE', a, b)), s.mul
    X = s.op('SUBTRACT', x.outputs[0], mul(s.op('POWER', s.op('MAXIMUM', x.outputs[2], 0.), 2.), 1.4)); px, py, dx, dy = div(X, F['a']), div(x.outputs[1], F['b']), div(i.outputs[0], F['a']), div(i.outputs[1], F['b']); dd = s.op('MAXIMUM', s.sum(mul(dx, dx), mul(dy, dy)), 1.); t = div(s.op('MULTIPLY', s.sum(mul(px, dx), mul(py, dy)), -1.), dd)
    qx, qy = s.sum(px, mul(t, dx)), s.sum(py, mul(t, dy)); u = s.op('SQRT', s.sum(mul(qx, qx), mul(qy, qy))); z = s.sum(x.outputs[2], mul(t, i.outputs[2]))
    top = s.sum(1.02, (-.17, s.op('POWER', s.op('ABSOLUTE', s.op('SUBTRACT', qx, .10)), 1.7)), (.050, s.op('SINE', mul(qx, 5.2))), (.022, s.op('SINE', mul(qx, 11.)))); h = div(div(z, F['h']), top)      # a broad flame with a slightly uneven top
    c = s.add('ShaderNodeFloatCurve'); s.put(c.inputs['Value'], h); cu = c.mapping.curves[0]; pts = [(0, .80), (.15, .93), (.35, 1.), (.55, .975), (.72, .87), (.85, .68), (.945, .42), (1, .05)]
    cu.points[0].location = pts[0]; cu.points[1].location = pts[-1]; [cu.points.new(*p) for p in pts[1:-1]]; c.mapping.update(); w = s.op('MAXIMUM', c.outputs[0], .02); v = div(u, w); long = mul(mul(s.op('SQRT', s.op('MAXIMUM', s.op('SUBTRACT', 1., mul(v, v)), 0.)), w), div(2., s.op('SQRT', dd)))      # metres of flame on this ray
    thick = s.op('POWER', div(long, .0060), 1.25); foot = s.step(h, .02, .46, (.05, 1.)); tip = s.step(h, .72, 1., (1., .30)); core = mul(s.step(v, .20, .80, (1., 0.)), s.step(h, .16, .44, (1., 0.))); yellow = mul(mul(mul(thick, foot), tip), s.inv(mul(core, .80))); blue = mul(mul(s.step(v, .55, .93), s.step(v, .93, 1.03, (1., 0.))), mul(s.step(h, .06, .40, (1., 0.)), s.step(h, -.03, .02)))
    col = s.mix(s.step(h, .25, .95), (1., .67, .235), (1., .55, .13)); col = s.mix(s.step(v, .45, .97), col, (1., .34, .035)); col = s.mix(s.step(h, .10, .32, (1., 0.)), col, (1., .45, .085)); lp = s.add('ShaderNodeLightPath'); dim = s.lerp(mul(lp.outputs['Is Glossy Ray'], s.inv(lp.outputs['Is Transmission Ray'])), 1., .10); dim = mul(dim, s.lerp(s.op('GREATER_THAN', lp.outputs['Ray Depth'], 3.5), 1., .4)); front = 1.
    e1 = s.add('ShaderNodeEmission'); s.put(e1.inputs[0], col); s.put(e1.inputs[1], mul(mul(mul(yellow, F['glow']), dim), front)); e2 = s.add('ShaderNodeEmission'); s.put(e2.inputs[0], (.05, .17, 1.)); s.put(e2.inputs[1], mul(mul(blue, F['blue']), front)); a = s.add('ShaderNodeAddShader'); s.put(a.inputs[0], e1.outputs[0]); s.put(a.inputs[1], e2.outputs[0]); clear = s.add('ShaderNodeBsdfTransparent'); b = s.add('ShaderNodeAddShader'); s.put(b.inputs[0], a.outputs[0]); s.put(b.inputs[1], clear.outputs[0]); s.m.cycles.emission_sampling = 'NONE'; return s.done(b.outputs[0])

if not GREY:
    attributes(); print('wear', round(time.time() - T0, 1), 's'); FC = bend(np.array([[0, 0, FLAME['z']]]))[0]
    MATS = dict(paint=paint('old_green_paint', 0., .75), hood=paint('hood_paint_burnt', .030, .85), solder=metal('solder', (.21, .21, .20), (.085, .088, .080), .01, (.035, .070, .055), dull=.24), wire=metal('wire', (.44, .44, .43), (.17, .165, .16), -.005), steel=metal('tinned_steel', (.50, .49, .46), (.20, .18, .15), -.03, (.20, .115, .055)), brass=metal('brass', (.50, .32, .12), (.15, .092, .038), .0, (.13, .070, .035), .8), glass=glass(), wick=wick(), flame=flame())
    for n, o in OB.items(): o.data.materials.append(MATS[PARTS[n][2]])
    for i, (dz, e, rad) in enumerate(((.0105, .5, .0032), (.0165, .5, .0030))):         # the light the flame gives; the glowing gas itself is what is seen
        l = bpy.data.lights.new(f'flame_light_{i}', 'POINT'); l.energy = e * FLAME['light']; l.color = (1., .36, .095); l.shadow_soft_size = rad; o = bpy.data.objects.new(l.name, l); o.location = Vector(FC) + Vector((0, 0, dz)); COL.objects.link(o); o.visible_camera = o.visible_glossy = o.visible_transmission = False
for o in OB.values():
    if 'mat' in o: del o['mat']
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'model.blend'), compress=True); print('saved', round(time.time() - T0, 1), 's')
