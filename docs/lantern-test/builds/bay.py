"""One old tubular (cold blast) hurricane lantern, made from nothing.
  python build.py            -> writes model.blend beside this file
Working units are millimetres; meshes are written in metres. "az" is an angle round the lantern, 0 = front (-Y), + = towards +X."""
import bpy, os, math, sys
import numpy as np
from numpy import pi
HERE = os.path.dirname(os.path.abspath(__file__))
rng = np.random.default_rng(11)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
COL = bpy.data.collections.new('LANTERN'); sc.collection.children.link(COL)

# ------------------------------------------------------------------ small maths
_perm = np.random.default_rng(5).permutation(256); _perm = np.concatenate([_perm] * 3)
_grad = np.random.default_rng(6).normal(size=(256, 3)); _grad /= np.linalg.norm(_grad, axis=1)[:, None]
def noise(p, scale=1., seed=0):
    """gradient noise, about -1..1; scale = size of a blob in mm"""
    q = np.asarray(p, float) / scale + seed * 17.31 + 100.5; i = np.floor(q).astype(int); f = q - i; u = f * f * f * (f * (f * 6 - 15) + 10); out = 0
    i &= 255
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                g = _grad[_perm[_perm[_perm[i[:, 0] + a & 255] + i[:, 1] + b & 255] + i[:, 2] + c & 255]]
                w = (u[:, 0] if a else 1 - u[:, 0]) * (u[:, 1] if b else 1 - u[:, 1]) * (u[:, 2] if c else 1 - u[:, 2])
                out = out + w * (g * (f - (a, b, c))).sum(1)
    return out * 1.6
def fbm(p, scale, seed=0, octs=4): return sum(noise(p, scale / 2 ** k, seed + k) / 2 ** k for k in range(octs)) / 1.6
def ss(x, a, b): t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def az(a, r=1., z=0.): a = math.radians(a); return np.array([r * math.sin(a), -r * math.cos(a), z])
def resample(P, step, closed=False):
    P = np.asarray(P, float)
    if closed: P = np.vstack([P, P[:1]])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; n = max(int(round(d[-1] / step)), 3); t = np.linspace(0, d[-1], n + 1)
    Q = np.stack([np.interp(t, d, P[:, k]) for k in range(P.shape[1])], 1); return Q[:-1] if closed else Q
def rounded(pts, closed=False, arc=6):
    """polyline whose corners are rounded; each point (a, b, ..., radius)"""
    P = np.array([p[:-1] for p in pts], float); R = [p[-1] for p in pts]; n = len(P); out = []
    for i in range(n):
        if not closed and i in (0, n - 1): out.append(P[i]); continue
        a, b, c = P[i - 1], P[i], P[(i + 1) % n]; u, v = a - b, c - b; lu, lv = np.linalg.norm(u), np.linalg.norm(v); u, v = u / lu, v / lv
        ang = math.acos(np.clip(u @ v, -1, 1)); r = R[i]
        if r <= 0 or ang > pi - .02: out.append(b); continue
        d = min(r / math.tan(ang / 2), lu * .49, lv * .49); r = d * math.tan(ang / 2); m = (u + v) / np.linalg.norm(u + v); cen = b + m * r / math.sin(ang / 2)
        p0, p1 = b + u * d - cen, b + v * d - cen; w = pi - ang; k = max(arc, int(r * w / .5) + 1)
        for t in np.linspace(0, 1, k + 1): out.append(cen + (p0 * math.sin((1 - t) * w) + p1 * math.sin(t * w)) / math.sin(w))
    return np.array(out)
def spline(P, n=24, closed=False):
    P = np.asarray(P, float); N = len(P); out = []
    for i in range(N if closed else N - 1):
        g = (lambda k: P[k % N]) if closed else (lambda k: P[k] if 0 <= k < N else (2 * P[0] - P[1] if k < 0 else 2 * P[-1] - P[-2])); a, b, c, d = g(i - 1), g(i), g(i + 1), g(i + 2)
        for t in np.linspace(0, 1, n, endpoint=False): out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    if not closed: out.append(P[-1])
    return np.array(out)

# ------------------------------------------------------------------ years of knocks: applied to every part alike, so joints stay joined
def warp(p):
    p = p.copy(); t = ss(p[:, 2], 85, 225)
    p[:, 0] += 1.5 * t; p[:, 1] += .9 * t; p[:, 2] += -.010 * p[:, 0] * ss(p[:, 2], 180, 230)
    return p
DENTS = [(az(-12, 70, 12), 15, 1.5), (az(40, 70, 24), 21, 2.0), (az(62, 69, 10), 9, 1.1), (az(-58, 69, 26), 17, 1.6), (az(8, 60, 42), 13, 1.2), (az(-140, 70, 20), 22, 2.),
         ((76, -4, 150), 13, 1.5), ((-76, -5, 118), 11, 1.4), ((76, -3, 108), 8, .8), ((-75, -6, 172), 10, .9), (az(35, 37, 219), 10, 1.1), (az(-50, 37, 208), 9, 1.0), (az(20, 34, 249), 13, 1.6), (az(-60, 36, 247), 10, 1.4)]
def knock(p, n, amount=1., wobble=.22):
    d = np.zeros(len(p))
    for c, r, h in DENTS:
        q = np.linalg.norm(p - c, axis=1) / r; q = q * (1 + .22 * noise(p, r * .6, 3)); d -= h * np.where(q < 1, (1 - q ** 2) ** 2, 0) - h * .10 * np.exp(-((q - 1.05) / .18) ** 2)
    return p + n * (amount * d + wobble * noise(p, 26, 1) + wobble * .30 * noise(p, 8, 2))[:, None]

# ------------------------------------------------------------------ meshes
def grid_faces(nu, nv, cu, cv):
    i = np.arange(nu if cu else nu - 1); j = np.arange(nv if cv else nv - 1); I, J = np.meshgrid(i, j, indexing='ij'); I2, J2 = (I + 1) % nu, (J + 1) % nv
    return np.stack([I * nv + J, I2 * nv + J, I2 * nv + J2, I * nv + J2], -1).reshape(-1, 4)
def grid_normals(G, cu, cv):
    def diff(G, ax, c):
        if c: return np.roll(G, -1, ax) - np.roll(G, 1, ax)
        return np.gradient(G, axis=ax)
    n = np.cross(diff(G, 0, cu), diff(G, 1, cv)); return n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
def make(name, V, F, mat, smooth=True, do_warp=True, sharp=None):
    if do_warp: V = warp(V)
    if len(F) and len(F[0]) == 4 and isinstance(F, np.ndarray):
        a, b, c, d = (V[F[:, k]] - V.mean(0) for k in range(4)); vol = (np.einsum('ij,ij->i', a, np.cross(b, c)) + np.einsum('ij,ij->i', a, np.cross(c, d))).sum() / 6
        if vol < 0: F = F[:, ::-1]; print('  turned', name)      # faces must look outwards
    me = bpy.data.meshes.new(name); me.from_pydata((V * .001).tolist(), [], [list(map(int, f)) for f in F]); me.update()
    me.polygons.foreach_set('use_smooth', [smooth] * len(me.polygons))
    if sharp: me.set_sharp_from_angle(angle=math.radians(sharp))
    if mat: me.materials.append(mat)
    o = bpy.data.objects.new(name, me); COL.objects.link(o); return o
def thetas(step_mm, r, fine=None):
    """angles round a turned part; fine = [(az0, az1, step)] for places that need more points"""
    t = [];a = -180.
    while a < 180 - 1e-6:
        s = step_mm
        for lo, hi, st in (fine or []):
            if lo <= a < hi: s = st
        t.append(a); a += math.degrees(s / r)
    return np.radians(np.array(t))
def lathe(name, prof, mat, closed=False, step=.8, th=None, r_ref=None, fn=None, dent=1., wobble=.22, bend=True):
    prof = np.asarray(prof, float); th = th if th is not None else thetas(step, r_ref or prof[:, 0].max())
    G = np.stack([np.outer(np.sin(th), prof[:, 0]), -np.outer(np.cos(th), prof[:, 0]), np.tile(prof[:, 1], (len(th), 1))], -1)
    N = grid_normals(G, True, bool(closed))
    if closed == 'sheet': m = len(prof) // 2; N[:, m:] = N[:, :m][:, ::-1]      # both faces of the sheet move together
    V, Nn = G.reshape(-1, 3), N.reshape(-1, 3)
    if fn: V = V + Nn * fn(np.repeat(np.degrees(th), len(prof)), V, Nn)[:, None]
    if dent or wobble: V = knock(V, Nn, dent, wobble)
    o = make(name, V, grid_faces(len(th), len(prof), True, bool(closed)), mat, do_warp=bend); o['ring'] = len(prof); return o
def frames(P, closed=False, up=None):
    T = (np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]
    if up is not None: A = np.cross(np.tile(up, (len(P), 1)), T); A /= np.linalg.norm(A, axis=1)[:, None]; return T, A, np.cross(T, A)
    a = np.cross(T[0], (0, 0, 1.) if abs(T[0, 2]) < .9 else (1., 0, 0)); a /= np.linalg.norm(a); A = [a]
    for t in T[1:]: a = a - t * (a @ t); a /= np.linalg.norm(a); A.append(a)
    A = np.array(A); B = np.cross(T, A)
    if closed:
        e = math.atan2(np.cross(A[-1], A[0]) @ T[0], A[-1] @ A[0]); w = np.linspace(0, e, len(P))[:, None]; A, B = A * np.cos(w) + B * np.sin(w), B * np.cos(w) - A * np.sin(w)
    return T, A, B
def wire(name, P, r, mat, closed=False, step=.6, sides=16, kink=.18, taper=True, bend=True):
    P = resample(P, step, closed); P = P + np.stack([noise(P, 19, 21 + k) for k in range(3)], 1) * kink
    T, A, B = frames(P, closed); ph = np.linspace(0, 2 * pi, sides, endpoint=False); rr = np.full(len(P), r)
    if taper and not closed: d = np.minimum(np.arange(len(P)), np.arange(len(P))[::-1]) * step; rr = r * np.sqrt(np.clip(1 - (1 - np.clip(d / r, 0, 1)) ** 2, .02, 1))
    G = P[:, None] + rr[:, None, None] * (np.cos(ph)[None, :, None] * A[:, None] + np.sin(ph)[None, :, None] * B[:, None])
    F = grid_faces(len(P), sides, closed, True)[:, ::-1]; return make(name, G.reshape(-1, 3), F, mat, do_warp=bend)
def boolean(o, cutters, sharp=35):
    """cut a list of solid (V, F) out of o"""
    Vs, Fs, k = [], [], 0
    for V, F in cutters: Vs.append(V); Fs += [[i + k for i in f] for f in F]; k += len(V)
    c = make('cut', np.vstack(Vs), Fs, None); m = o.modifiers.new('b', 'BOOLEAN'); m.object = c; m.operation = 'DIFFERENCE'; m.solver = 'MANIFOLD'
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); n0 = len(o.data.vertices); o.modifiers.clear(); old = o.data; o.data = me; me.name = old.name
    bpy.data.meshes.remove(old); bpy.data.objects.remove(c); print('  cut', o.name, n0, '->', len(me.vertices))
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons)); me.set_sharp_from_angle(angle=math.radians(sharp)); return o
def rod(p, d, r, L, n=20, ry=None, side=None):
    """a closed cylinder (or rounded slot, ry) along d, as V, F for boolean()"""
    d = np.asarray(d, float); d /= np.linalg.norm(d); a = np.cross(d, (0, 0, 1.) if abs(d[2]) < .9 else (1., 0, 0)); a /= np.linalg.norm(a)
    if side is not None: a = np.asarray(side, float); a -= d * (a @ d); a /= np.linalg.norm(a)
    b = np.cross(d, a); t = np.linspace(0, 2 * pi, n, endpoint=False); ex = ry or 0
    ring = [(r * math.cos(q) * a + (r * math.sin(q) + ex * np.sign(round(math.sin(q), 6))) * b) for q in t]
    V = np.array([p + x - d * L / 2 for x in ring] + [p + x + d * L / 2 for x in ring]); F = [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)] + [list(range(n))[::-1], list(range(n, 2 * n))]
    return V, F
def sheet(line, t):
    """closed profile of a sheet of thickness t along an open centre line (r, z)"""
    L = resample(line, .55); T = np.gradient(L, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]; N = np.stack([-T[:, 1], T[:, 0]], 1); return np.vstack([L - N * t / 2, (L + N * t / 2)[::-1]])      # outside upwards, inside back down
def ball(name, c, r, mat, sq=(1, 1, 1), d=(0, 0, 1), seg=28, lump=0.):
    """rivet head / blob of solder, squashed along its own axis d"""
    d = np.asarray(d, float); d /= np.linalg.norm(d); a = np.cross(d, (0, 0, 1.) if abs(d[2]) < .9 else (1., 0, 0)); a /= np.linalg.norm(a); b = np.cross(d, a)
    u = np.linspace(0, 2 * pi, seg, endpoint=False); v = np.linspace(.02, pi - .02, seg // 2); U, W = np.meshgrid(u, v, indexing='ij')
    D = (np.sin(W) * np.cos(U) * sq[0])[..., None] * a + (np.sin(W) * np.sin(U) * sq[1])[..., None] * b + (np.cos(W) * sq[2])[..., None] * d; V = (np.asarray(c) + r * D).reshape(-1, 3)
    if lump: V = V + (D.reshape(-1, 3)) * (lump * noise(V, r * .9, 9))[:, None]
    return make(name, V, grid_faces(seg, seg // 2, True, False)[:, ::-1], mat)

# ------------------------------------------------------------------ materials: a small language for shader nodes
class S:
    """a socket you can calculate with"""
    def __init__(s, g, k): s.g, s.k = g, k
    def __add__(s, o): return s.g.math('ADD', s, o)
    def __radd__(s, o): return s.g.math('ADD', o, s)
    def __sub__(s, o): return s.g.math('SUBTRACT', s, o)
    def __rsub__(s, o): return s.g.math('SUBTRACT', o, s)
    def __mul__(s, o): return s.g.math('MULTIPLY', s, o)
    def __rmul__(s, o): return s.g.math('MULTIPLY', o, s)
    def __pow__(s, o): return s.g.math('POWER', s, o)
    def abs(s): return s.g.math('ABSOLUTE', s, 0)
    def clip(s): return s.g.node('ShaderNodeClamp', Value=s)
class Mat:
    def __init__(g, name):
        g.m = bpy.data.materials.new(name); g.m.use_nodes = True; g.N, g.L = g.m.node_tree.nodes, g.m.node_tree.links; g.N.clear(); g.out = g.N.new('ShaderNodeOutputMaterial')
        g.co = g.vec('SCALE', S(g, g.N.new('ShaderNodeTexCoord').outputs['Object']), scale=1000.)   # millimetres
        g.geo = g.N.new('ShaderNodeNewGeometry'); g.nz = g.sep(S(g, g.geo.outputs['Normal']))[2]
    def put(g, sock, v):
        if isinstance(v, S): g.L.new(v.k, sock)
        elif v is not None:
            if hasattr(sock.default_value, '__len__') and not hasattr(v, '__len__'): v = [v] * len(sock.default_value)
            elif hasattr(v, '__len__') and len(sock.default_value) == 4 and len(v) == 3: v = (*v, 1)
            sock.default_value = v
    def node(g, t, out=0, attrs=None, **kw):
        n = g.N.new(t)
        for k, v in (attrs or {}).items(): setattr(n, k, v)
        for k, v in kw.items(): g.put(n.inputs[k.replace('_', ' ')], v)
        return S(g, n.outputs[out])
    def math(g, op, a, b=None, c=None):
        n = g.N.new('ShaderNodeMath'); n.operation = op; g.put(n.inputs[0], a)
        if b is not None: g.put(n.inputs[1], b)
        return S(g, n.outputs[0])
    def vec(g, op, a, b=None, scale=None):
        n = g.N.new('ShaderNodeVectorMath'); n.operation = op; g.put(n.inputs[0], a)
        if b is not None: g.put(n.inputs[1], b)
        if scale is not None: g.put(n.inputs['Scale'], scale)
        return S(g, n.outputs['Value' if op in ('LENGTH', 'DOT_PRODUCT') else 'Vector'])
    def sep(g, v): n = g.N.new('ShaderNodeSeparateXYZ'); g.put(n.inputs[0], v); return [S(g, o) for o in n.outputs]
    def comb(g, *v):
        n = g.N.new('ShaderNodeCombineXYZ')
        for i, q in enumerate(v): g.put(n.inputs[i], q)
        return S(g, n.outputs[0])
    def noise(g, size, detail=5, rough=.55, dist=0., at=None, seed=0., stretch=None, out=0):
        v = at or g.co
        if stretch: v = g.vec('MULTIPLY', v, stretch)
        v = g.vec('ADD', v, (seed * 131.7, seed * 71.3, seed * 37.9)); return g.node('ShaderNodeTexNoise', out, Vector=v, Scale=1. / size, Detail=detail, Roughness=rough, Distortion=dist)
    def cells(g, size, at=None, feature='F1', out='Color', seed=0.): return g.node('ShaderNodeTexVoronoi', out, {'feature': feature}, Vector=g.vec('ADD', at or g.co, (seed * 31.7, seed * 11.3, seed * 7.9)), Scale=1. / size)
    def attr(g, name): return g.node('ShaderNodeAttribute', 'Fac', {'attribute_name': name})
    def ss(g, x, a, b, lo=0., hi=1.): return g.node('ShaderNodeMapRange', 0, {'interpolation_type': 'SMOOTHSTEP'}, Value=x, From_Min=a, From_Max=b, To_Min=lo, To_Max=hi)
    def mix(g, f, a, b, mode='MIX'):
        n = g.N.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.blend_type = mode; g.put(n.inputs[0], f); g.put(n.inputs[6], a); g.put(n.inputs[7], b); return S(g, n.outputs[2])
    def lerp(g, f, a, b): return g.node('ShaderNodeMapRange', 0, Value=f, To_Min=a, To_Max=b)
    def ramp(g, f, stops):
        n = g.N.new('ShaderNodeValToRGB'); e = n.color_ramp.elements
        while len(e) < len(stops): e.new(.5)
        for q, (p, c) in zip(e, stops): q.position = p; q.color = (*c, 1)
        g.put(n.inputs[0], f); return S(g, n.outputs[0])
    def bump(g, h_mm): return g.node('ShaderNodeBump', 0, Strength=1., Distance=.001, Height=h_mm)
    def finish(g, sh): g.L.new(sh.k, g.out.inputs['Surface']); return g.m
    def two(g, full, col, rough, metal=0.):
        """the full surface where it is seen, a plain one of the same tone where light only bounces off it"""
        lp = g.N.new('ShaderNodeLightPath'); q = [S(g, lp.outputs[k]) for k in ('Is Camera Ray', 'Is Transmission Ray', 'Is Singular Ray')]; see = g.math('MAXIMUM', g.math('MAXIMUM', q[0], q[1]), q[2])
        return g.finish(g.mixsh(see, g.node('ShaderNodeBsdfPrincipled', 0, Base_Color=col, Roughness=rough, Metallic=metal), full))
    def mixsh(g, f, a, b):
        n = g.N.new('ShaderNodeMixShader'); g.put(n.inputs[0], f); g.L.new(a.k, n.inputs[1]); g.L.new(b.k, n.inputs[2]); return S(g, n.outputs[0])
RUST = [(.25, (.022, .010, .006)), (.45, (.075, .028, .012)), (.62, (.165, .062, .022)), (.80, (.29, .125, .045))]

def painted(name, colour=(.030, .092, .088), faded=(.085, .165, .150), seed=0., bare=0.):
    """old enamel over tinned steel. Vertex layers: wear, cvx (edges +, hollows -), ao, soot, run, oil"""
    g = Mat(name); wear, cvx, ao, soot, run, oil = (g.attr(k) for k in ('wear', 'cvx', 'ao', 'soot', 'run', 'oil'))
    big, mid0, fine = g.attr('big'), g.attr('mid'), g.noise(1.1, 4, .62, seed=seed + 3); mid = mid0 + (fine - .5) * .34
    jig = g.vec('ADD', g.co, g.vec('SCALE', g.noise(1.6, 1, out=1, seed=seed + 4), scale=1.3)); flake = g.sep(g.cells(1.25, jig, seed=seed))[0]
    f = wear + cvx * .34 + (big - .5) * .55 + (mid - .5) * .80 + (flake - .5) * .10 + (fine - .5) * .16
    chip = g.ss(f, .640, .655); near = g.ss(f, .52, .66); deep = g.ss(f, .70, .92)
    # scratches: fine lines through the paint
    def scr(rot, s, w, where):
        n = g.N.new('ShaderNodeVectorRotate'); n.rotation_type = 'EULER_XYZ'; g.put(n.inputs['Vector'], g.co); n.inputs['Rotation'].default_value = rot; q = S(g, n.outputs[0])
        l = (g.noise(1., 0, at=q, stretch=(.55, .55, .018), seed=s) - .5).abs(); return g.ss(l, w, w * .25) * where
    scratch = g.math('MAXIMUM', scr((.5, .7, .2), seed + 20, .013, g.ss(big, .47, .62)), scr((1.25, -.5, .9), seed + 27, .008, g.ss(mid0 + (.5 - big) * .6, .52, .66)))
    streak = g.noise(1., 2, .6, stretch=(.42, .42, .020), seed=seed + 8); streak = g.ss(streak, .50, .72) * run
    # colours
    fade = g.ss(big * .5 + mid * .3 + g.ss(g.nz, -.2, 1.) * .35 + (fine - .5) * .2, .35, .80)
    paint = g.mix(fade, colour, faded); paint = g.mix(g.ss(mid, .40, .62) * .30, paint, g.mix(.5, paint, (.02, .05, .05))); paint = g.mix(near * .55 * g.ss(fine, .3, .6), paint, (.085, .040, .020))
    paint = g.mix(scratch * .85, paint, (.20, .24, .22)); paint = g.mix((streak * .85).clip(), paint, g.mix(fine, (.060, .024, .010), (.17, .070, .026)))
    grain = g.noise(.55, 3, .7, seed=seed + 11); rcol = g.ramp(grain * .55 + mid * .45, RUST)
    r_here = (g.ss(mid * .5 + big * .3 + fine * .25 + (1. - ao) * .30 + wear * .20 - deep * .12, .47 + bare, .60 + bare) + g.ss(f, .72, .642) * .75).clip()   # rust creeps in from the edge of a chip
    steel = g.mix(mid, (.20, .19, .175), (.46, .44, .41)); under = g.mix(r_here, steel, rcol)
    col = g.mix(chip, paint, under)
    # what has settled on it
    grime = (g.ss(ao, .80, .25) * .75 * g.ss(mid + fine * .3, .35, .75) + g.ss(cvx, -.12, -.6) * .6).clip(); col = g.mix(grime * .85, col, (.016, .012, .009))
    dust = (g.ss(g.nz, .25, .95) * g.ss(mid0 * .6 + big * .4 + (fine - .5) * .3, .34, .66) * .42 * g.ss(ao, .1, .7) * (1. - oil)).clip(); col = g.mix(dust, col, (.23, .185, .135))
    oily = (oil * g.ss(mid + big * .5, .55, .85)).clip(); col = g.mix(oily * .70, col, (.018, .012, .007))
    sm = (soot * 1.35 - .35 + (mid - .5) * .9 + (fine - .5) * .35); sm = g.ss(sm, -.05, .75); col = g.mix(sm * .96, col, g.mix(fine, (.006, .0055, .005), (.020, .018, .016)))
    # surface
    ro = g.lerp(g.ss(1. - mid * .7 - fine * .3, .30, .70), .20, .50) + fade * .10; ro = g.lerp(chip, ro, g.lerp(r_here, .38, .88)); ro = g.lerp((dust * 1.3 + grime * .5 + streak * .5).clip(), ro, .86); ro = g.lerp(oily, ro, .22); ro = g.lerp(sm, ro, .93)
    metal = chip * (1. - r_here) * (1. - sm) * (1. - grime * .8) * (1. - dust)
    peel = g.noise(1.9, 0, seed=seed + 18)
    h = (1. - chip) * .085 + (1. - chip) * peel * .035 + near * (1. - chip) * fine * .05 + chip * r_here * grain * .20 - scratch * .03 + dust * fine * .02 + sm * grain * .05
    p = g.node('ShaderNodeBsdfPrincipled', 0, Base_Color=col, Metallic=metal, Roughness=ro, Normal=g.bump(h), Specular_IOR_Level=.45)
    plain = g.mix(g.ss(wear + cvx * .34 + (big - .5) * .55 + (mid0 - .5) * .8, .56, .74), g.mix(.5, colour, faded), (.105, .046, .021)); return g.two(p, g.mix(g.ss(soot, .3, .9), plain, (.012, .011, .010)), .55)

def bare_metal(name, base=(.40, .385, .36), dark=(.13, .12, .11), rough=(.30, .60), rust=.5, seed=0., brass=False):
    g = Mat(name); wear, cvx, ao, soot = (g.attr(k) for k in ('wear', 'cvx', 'ao', 'soot'))
    fine, grain = g.noise(.9, 3, .62, seed=seed + 3), g.noise(.45, 2, .7, seed=seed + 5); mid = g.attr('mid') + (fine - .5) * .3
    big = g.attr('big')
    tarn = g.ss(mid * .6 + big * .3 + (1. - ao) * .35 - cvx * .25 + (fine - .5) * .3, .28, .68); col = g.mix(tarn, base, dark)
    if brass: col = g.mix(g.ss(1. - mid + (1. - ao) * .25, .62, .80) * .55, col, (.045, .075, .050))      # verdigris in the corners
    ru = g.ss(mid * .55 + big * .45 + (fine - .5) * .35 + (1. - ao) * .25 + wear * .3, 1.02 - rust, 1.12 - rust); col = g.mix(ru, col, g.ramp(grain * .5 + mid * .5, RUST))
    sm = g.ss(soot * 1.35 - .35 + (mid - .5) * .9 + (fine - .5) * .35, -.05, .75); col = g.mix(sm * .95, col, (.010, .009, .008))
    gr = g.ss(ao, .55, .1) * .7; col = g.mix(gr, col, (.012, .009, .007))
    ro = g.lerp(tarn, *rough) + (fine - .5) * .15; ro = g.lerp((ru + gr).clip(), ro, .88); ro = g.lerp(sm, ro, .92)
    p = g.node('ShaderNodeBsdfPrincipled', 0, Base_Color=col, Metallic=(1. - ru) * (1. - sm) * (1. - gr * .8) * g.lerp(tarn, 1., .75), Roughness=ro, Normal=g.bump(mid * .06 + fine * .03 + ru * grain * .16 + sm * grain * .05))
    return g.two(p, g.mix(g.ss(soot, .3, .9), g.mix(.55, base, dark) if rust < .3 else g.mix(.6, dark, (.11, .05, .022)), (.012, .011, .010)), .5, .7 if rust < .3 else .3)

def glass_mat():
    g = Mat('globe_glass'); lp = g.N.new('ShaderNodeLightPath'); P = lambda k: S(g, lp.outputs[k]); inner, so0, film = g.attr('inner'), g.attr('gsoot'), g.attr('gfilm')
    fine = g.noise(1.9, 3, .7, seed=4); grit = g.noise(.42, 1, seed=6); so = (so0 + (fine - .5) * 1.1 * so0 * (1. - so0) * 2.2).clip(); runs = g.ss(g.noise(1., 1, stretch=(.55, .55, .035), seed=12), .60, .74) * .09 * (1. - inner)
    speck = g.ss(grit, .72, .80) * g.ss(fine, .46, .62) * .60 * (1. - inner); dust = (film * g.lerp(fine, .5, 1.5) + speck + runs * g.ss(film, .02, .05)).clip()
    wob = g.bump(g.noise(17, 1, seed=8) * .13 + dust * .02)
    clear = g.node('ShaderNodeBsdfGlass', 0, Color=(.965, .985, .97), Roughness=0., IOR=1.5, Normal=wob)
    d1 = g.node('ShaderNodeBsdfDiffuse', 0, Color=(.44, .39, .32), Roughness=.6); d2 = g.node('ShaderNodeBsdfTranslucent', 0, Color=(.50, .43, .34)); veil = g.mixsh(.55, d1, d2)
    black = g.node('ShaderNodeBsdfDiffuse', 0, Color=(.012, .009, .007)); see = g.mixsh(so, g.mixsh(dust, clear, veil), black)
    dim = g.mix(so0, g.mix(film, (.95, .96, .95), (.5, .45, .38)), (.01, .008, .006)); passing = g.node('ShaderNodeBsdfTransparent', 0, Color=dim)
    seen = g.math('MAXIMUM', P('Is Camera Ray'), P('Is Transmission Ray')); return g.finish(g.mixsh(seen, passing, see))

def flame_mat():
    g = Mat('flame'); t = g.attr('ht'); e = g.attr('edge'); lw = g.N.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = .5
    face = 1. - S(g, lw.outputs['Facing']); chord = face ** 1.15; front = 1. - S(g, g.geo.outputs['Backfacing'])
    # blue skirt, dim zone over the wick, white-yellow body, warmer towards tip and rim
    body = g.ramp(t, [(0., (.06, .13, .60)), (.07, (.12, .12, .34)), (.14, (.70, .19, .03)), (.25, (1., .40, .055)), (.45, (1., .66, .235)), (.72, (1., .60, .175)), (1., (1., .36, .035))])
    body = g.mix(g.ss(chord, .95, .12), body, g.mix(.88, body, (1., .24, .014)))
    amp = g.N.new('ShaderNodeFloatCurve'); c = amp.mapping.curves[0]
    for q, v in ((.06, .035), (.13, .06), (.24, .36), (.42, .95), (.72, 1.)): c.points.new(q, v)
    c.points[0].location = (0, .05); c.points[-1].location = (1, .42); amp.mapping.update(); g.put(amp.inputs['Value'], t); a = S(g, amp.outputs[0])
    lp = g.N.new('ShaderNodeLightPath'); one = S(g, lp.outputs['Is Singular Ray']); gl = S(g, lp.outputs['Is Glossy Ray']); st = a * chord * front * 21. * (1. - g.ss(t, .36, .10) * g.ss(chord, .35, .95) * .75) * (1. - gl * (1. - one * .06))      # mirror reflections see the real flame, dull metal is lit by flame_light
    em = g.node('ShaderNodeEmission', 0, Color=body, Strength=st); add = g.N.new('ShaderNodeAddShader'); g.L.new(em.k, add.inputs[0]); g.L.new(g.node('ShaderNodeBsdfTransparent').k, add.inputs[1])
    g.m.cycles.emission_sampling = 'NONE'; return g.finish(S(g, add.outputs[0]))
def glow_mat(strength):
    g = Mat('flame_light'); g.m.cycles.emission_sampling = 'FRONT'; lp = g.N.new('ShaderNodeLightPath'); return g.finish(g.mixsh(S(g, lp.outputs['Is Singular Ray']), g.node('ShaderNodeEmission', 0, Color=(1., .47, .145), Strength=strength), g.node('ShaderNodeBsdfTransparent')))
def wick_mat():
    g = Mat('wick'); z = g.sep(g.co)[2]; n = g.noise(.6, 4, seed=2); em = g.ss(z + (n - .5) * 1.2, 99.9, 100.7) * g.ss(n, .52, .66)
    weave = g.noise(.35, 2, stretch=(1, 1, .4), seed=5)
    p = g.node('ShaderNodeBsdfPrincipled', 0, Base_Color=g.mix(g.ss(z, 97., 99.), (.30, .22, .13), (.008, .007, .006)), Roughness=.95, Normal=g.bump(weave * .3), Emission_Color=(1., .22, .03), Emission_Strength=em * 2.2)
    return g.finish(p)

M_BODY = painted('enamel_body', seed=0., bare=.02); M_TUBE = painted('enamel_tubes', seed=3.3); M_HOOD = painted('enamel_hood', seed=7.1, bare=-.03)
M_WIRE = bare_metal('wire_steel', rust=.54, seed=1.); M_LEVER = bare_metal('lever_steel', rust=.42, seed=6., base=(.38, .37, .35)); M_BAIL = bare_metal('bail_steel', rust=.56, seed=4., base=(.42, .40, .37)); M_BRASS = bare_metal('brass', (.60, .39, .150), (.185, .108, .042), (.24, .50), rust=-.2, seed=8., brass=True)
M_SOLDER = bare_metal('solder', (.42, .42, .41), (.12, .115, .11), (.32, .62), rust=.35, seed=12.); M_PLATE = bare_metal('globe_plate_tin', (.42, .40, .36), (.15, .13, .11), (.32, .6), rust=.44, seed=15.)
M_GLASS, M_FLAME, M_WICK = glass_mat(), flame_mat(), wick_mat()

# ------------------------------------------------------------------ 1. the tank
def strokes(P2):
    """raised mark on the tank: an oval rim and 'No 3', drawn from lines and arcs; returns distance to the nearest stroke"""
    x, y = P2; d = np.full(len(x), 99.)
    def seg(ax, ay, bx, by):
        nonlocal d; vx, vy = bx - ax, by - ay; t = np.clip(((x - ax) * vx + (y - ay) * vy) / (vx * vx + vy * vy), 0, 1); d = np.minimum(d, np.hypot(x - ax - t * vx, y - ay - t * vy))
    def arc(cx, cy, rx, ry, a0, a1, n=20):
        t = np.radians(np.linspace(a0, a1, n)); q = [(cx + rx * math.cos(u), cy + ry * math.sin(u)) for u in t]
        for (a, b), (c, e) in zip(q, q[1:]): seg(a, b, c, e)
    seg(-10, -4.6, -10, 4.6); seg(-10, 4.6, -4, -4.6); seg(-4, -4.6, -4, 4.6); arc(.6, 1.6, 2.1, 2.1, 0, 360); seg(-1., -2.6, 2.2, -2.6)
    arc(7.6, 2.3, 2.6, 2.3, 150, -90); arc(7.6, -2.3, 2.9, 2.3, 90, -150); arc(-.6, 0, 17.5, 8.6, 0, 360, 72); return d
def tank_relief(a, V, N):
    s = np.radians(a - 4) * 69; h = np.zeros(len(a)); k = (np.abs(s) < 22) & (V[:, 0] ** 2 + V[:, 1] ** 2 > 60 ** 2) & (V[:, 2] > 6) & (V[:, 2] < 34)
    if k.any(): h[k] = .85 * ss(strokes((s[k], V[k, 2] - 19.8)), 1.15, .35)
    seam = np.abs((a - 150 + 180) % 360 - 180) * 1.2; return h + .5 * ss(seam, 2.2, 1.2) * ss(V[:, 2], 7, 9) * ss(V[:, 2], 34, 32)
tank = rounded([(0, 3.2, 0), (62, 3.2, 1.5), (65.5, 0, 1.6), (69.8, 0, 1.9), (70.9, 4.6, 1.3), (68.4, 6.4, .8), (69.6, 20, 40), (68.6, 33.6, .8), (70.9, 35, 1.1), (70.7, 38.2, 1.2), (67.6, 38.8, 1.0), (62, 44, 14), (50, 49.0, 5), (47.5, 48.2, 2), (45, 49.6, 2), (33.4, 52.4, 2.5), (33, 58, 0)])
tank = resample(tank, .42); lathe('tank', tank, M_BODY, th=thetas(.75, 70, [(-24, 32, .34)]), fn=tank_relief)
# filler neck and its cap
FC = az(-27, 55.5, 47.5); FN = az(-27, .22, 1.); FN = FN / np.linalg.norm(FN)
def lathe_at(name, prof, mat, c, d, step=.5, fn=None, roll=0., seg=None):
    prof = np.asarray(prof, float); d = np.asarray(d, float) / np.linalg.norm(d); a = np.cross(d, (0, 0, 1.) if abs(d[2]) < .99 else (0, 1., 0)); a /= np.linalg.norm(a); b = np.cross(d, a)
    n = seg or max(24, int(2 * pi * prof[:, 0].max() / step)); th = np.linspace(0, 2 * pi, n, endpoint=False) + roll; R = np.tile(prof[:, 0], (n, 1)); Z = np.tile(prof[:, 1], (n, 1)); TT = np.tile(th[:, None], (1, len(prof)))
    if fn: R, Z = fn(TT, R, Z)
    G = c + (np.cos(TT) * R)[..., None] * a + (np.sin(TT) * R)[..., None] * b + Z[..., None] * d; V = G.reshape(-1, 3); return make(name, V, grid_faces(n, len(prof), True, False), mat)
lathe_at('filler_neck', resample(rounded([(13.6, -4, 0), (13.4, 1.2, .8), (11.3, 1.9, .8), (10.2, 3.0, .5), (10.0, 9, 0)]), .35), M_BODY, FC, FN)
def knurl(n, depth, z0, z1, rmin):
    return lambda T, R, Z: (R + np.where(R > rmin, depth * (np.abs(np.sin(T * n / 2)) ** .6 - 1) * ss(Z, z0, z0 + .7) * ss(Z, z1, z1 - .7), 0), Z)
lathe_at('filler_cap', resample(rounded([(10.4, 3.3, 0), (12.6, 3.3, .4), (12.7, 9.2, 1.0), (10.6, 10.4, .6), (10.0, 9.9, .5), (4.5, 10.6, 3), (3.8, 11.8, .5), (0, 12.0, 0)]), .30), M_BRASS, FC, FN, step=.28, fn=knurl(56, .55, 3.6, 8.9, 12.2))

# ------------------------------------------------------------------ 2. air chamber on the tank, tubes, solder
lathe('air_chamber', resample(rounded([(33.9, 53.2, 0), (32.2, 53.6, .8), (30.6, 55.5, 1.2), (30.2, 59.5, 1), (31.2, 60.6, .7), (31.2, 62, .7), (30.2, 63, 1), (30.2, 73, 1.2), (33.8, 78.2, 1.5), (35.6, 79.2, .6), (35.6, 80.4, .6), (33.5, 80.6, .5), (29, 76, 0)]), .42), M_BODY, step=.55)
sect = np.r_[np.linspace(-78, 78, 39), 90 + np.array([-9, -7, -5.6, -4.6, -3.6, -2.4, 0, 2.4, 3.6, 4.6, 5.6, 7, 9]), np.linspace(102, 258, 39), 270 + np.array([-9, -7, -5.6, -4.6, -3.6, -2.4, 0, 2.4, 3.6, 4.6, 5.6, 7, 9])]; sect = np.radians(np.unique(sect))
def tube(side, seed):
    P = rounded([(29.5, 211.5, 0), (68.2, 211.5, 17), (69.8, 150, 200), (69.8, 125, 200), (68.6, 67.5, 21), (27, 67.5, 0)]); P = resample(P, .55); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; L = s[-1]
    T = np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]; Nout = np.stack([-T[:, 1], T[:, 0]], 1); cu = np.gradient(np.unwrap(np.arctan2(T[:, 1], T[:, 0])), s); Bnd = ss(np.abs(cu), .02, .045)
    S_, PH = np.meshgrid(s, sect, indexing='ij'); B2 = Bnd[:, None]; cph, sph = np.cos(PH), np.sin(PH); a = 6.4 - .5 * B2 + .5 * ss(np.minimum(S_, L - S_), 30, 5); b = 10.6
    R = (np.abs(cph / a) ** 2.5 + np.abs(sph / b) ** 2.5) ** (-1 / 2.5)
    x, y = R * cph, R * sph; q = ss(np.abs(np.degrees(np.arcsin(np.clip(np.abs(sph), 0, 1)))), 84.6, 86.0)                                       # the crimped lip where the two halves meet
    lip = 1.75 + .25 * np.sin(S_ * .31 + seed) + .15 * np.sin(S_ * 1.9 + 2 * seed); y = y + np.sign(sph) * q * lip; x = np.where(q > .5, np.clip(x, -.55, .55) + .10 * np.sin(S_ * 2 * pi / 5.2) * np.sign(sph), x)
    ends = ss(S_, 48, 56) * ss(S_, L - 52, L - 60); g1 = np.exp(-((np.abs(y) - 3.6) / 1.15) ** 4); x = x - np.where(cph > 0, 1, 0) * ends * .85 * g1                       # two pressed grooves down the outer face
    x = x + np.where(cph < 0, 1, 0) * B2 * .42 * np.sin(S_ * 2 * pi / 3.7 + .7 * np.sin(S_ * .4 + seed)) * (np.abs(cph) ** 1.5) * (.6 + .4 * np.sin(S_ * .9 + seed))                # wrinkles inside the bends
    C = P[:, None, :] + x[..., None] * Nout[:, None, :]; G = np.stack([side * C[..., 0], side * -y, C[..., 1]], -1); N = -grid_normals(G, False, True); V = knock(G.reshape(-1, 3), N.reshape(-1, 3), 1., .25)
    o = make('tube_' + ('right' if side > 0 else 'left'), V, grid_faces(len(s), len(sect), False, True)[:, ::-1], M_TUBE)
    for nm, i, ex in (('top', np.searchsorted(P[:, 0], 37.6), .7), ('low', len(P) - np.searchsorted(P[::-1, 0], 31.2), .9)):       # solder where the tube goes in
        t = np.linspace(0, 2 * pi, 150, endpoint=False); rad = (np.abs(np.cos(t) / 6.9) ** 2.5 + np.abs(np.sin(t) / 11) ** 2.5) ** (-1 / 2.5); c = np.stack([np.full(150, P[i, 0]), rad * np.sin(t), P[i, 1] + rad * np.cos(t)], 1)
        r0 = 37.2 if nm == 'top' else 30.4; c[:, 0] = np.sqrt(np.maximum(r0 ** 2 - c[:, 1] ** 2, 0)) + .35; c[:, 0] *= side; wire(f'solder_{nm}_{side}', c, 1.3, M_TUBE, closed=True, kink=.6, sides=14)
    return o
tube(1, 0.); tube(-1, 2.)

# ------------------------------------------------------------------ 3. globe plate (perforated), burner, wick, flame
plate = lathe('globe_plate', sheet(rounded([(16.2, 87.2, 0), (17.6, 86.0, .8), (27, 84.6, 1), (28.6, 82.6, .8), (33.6, 82.6, .8), (35.6, 84.4, 1.2), (39.2, 85.0, 1.2), (40.6, 87.2, 0)]), .5), M_PLATE, closed='sheet', step=.6, dent=0, wobble=.12)
boolean(plate, [rod(az(i * 360 / 26 + 3, 21.3, 85.3), (0, 0, 1), 1.55, 8) for i in range(26)] + [rod(az(i * 360 / 26 + 10, 25., 84.9), (0, 0, 1), 1.0, 8) for i in range(26)] + [rod(az(i * 360 / 20, 37.6, 84.7), (0, 0, 1), 1.1, 8) for i in range(20)])
wire('globe_plate_bead', [az(a, 41.1, 87.6) for a in np.arange(0, 360, 4)], 1.0, M_PLATE, closed=True, kink=.12)
WA = 58.   # the wick spindle points this way; the wick lies along it, so the flame is broad seen from the front left
WX, WY = az(WA), az(WA + 90)
dome = lathe('burner_dome', sheet(rounded([(18.6, 83.6, 0), (18.4, 88.2, .8), (16.6, 89.4, .8), (15.6, 93.2, 3), (12.0, 98.6, 6), (6, 101.4, 6), (0.02, 101.9, 0)]), .5), M_BRASS, closed='sheet', step=.4, dent=0, wobble=.10)
boolean(dome, [rod(np.array([0, 0, 100.]), (0, 0, 1), 2.7, 14, 28, ry=7.0, side=WY)] + [rod(az(i * 20 + 9, 16.2, 91.4), az(i * 20 + 9), .95, 6, 14, ry=.7, side=(-math.cos(math.radians(i * 20 + 9)), -math.sin(math.radians(i * 20 + 9)), 0)) for i in range(18)])
lathe('burner_gallery', resample(rounded([(18.9, 78, 0), (19.0, 84.0, .5), (20.2, 85.6, .5), (20.2, 86.6, .4), (18.7, 86.9, .3), (18.2, 84, 0)]), .3), M_BRASS, step=.35, fn=lambda a, V, N: .22 * np.sin(np.radians(a) * 60) * ss(V[:, 2], 86.2, 85.6) * ss(V[:, 2], 84.4, 85), dent=0, wobble=.06)
def slab(name, w, t, z0, z1, mat, step=.35, ragged=0.):
    """flat tube / wick: rounded oblong seen from above"""
    o = resample(rounded([(-w, -t, t * .9), (w, -t, t * .9), (w, t, t * .9), (-w, t, t * .9)], closed=True), step, True); zs = np.linspace(z0, z1, int((z1 - z0) / step) + 1); G = np.stack([np.r_[[q[0] * WX + q[1] * WY + (0, 0, z) for z in zs]] for q in o]); G = G.reshape(len(o), -1, 3)
    if ragged: G[..., 2] += ragged * noise(G.reshape(-1, 3), 1.3, 4).reshape(G.shape[:2]) * ss(G[..., 2], z1 - 1.5, z1); G += .10 * noise(G.reshape(-1, 3), .9, 6).reshape(G.shape[:2])[..., None] * WY
    caps = []; top = G[:, -1]; c = top.mean(0); 
    for k in (.75, .5, .25, .02): caps.append(np.stack([c + (p - c) * np.array([k, k, 1]) + (0, 0, ragged * .8 * noise(p[None] * (k + 1), 1.1, 8)[0]) for p in top]))
    G = np.concatenate([G] + [q[:, None] for q in caps], 1); return make(name, G.reshape(-1, 3), grid_faces(len(o), G.shape[1], True, False), mat)
slab('wick_tube', 8.7, 2.1, 80, 98.9, M_BRASS); slab('wick', 7.9, 1.35, 90, 100.5, M_WICK, .3, ragged=.55)
def flame(name, k, mat, nu, nv, z0=99.9, H=30.):
    t = np.linspace(.002, .998, nv) if nv > 20 else np.linspace(.12, .97, nv); u = np.linspace(0, 2 * pi, nu, endpoint=False); T, U = np.meshgrid(t, u, indexing='xy')
    w = 6.9 * (1 + .22 * np.sin(pi * np.clip(T / .60, 0, 1))) * np.clip(1 - T ** 2.6, 0, 1) ** .72; d = (2.0 + 2.2 * np.sin(pi * np.clip(T, 0, 1) ** .7)) * (1 - T ** 4) ** .8 * np.clip(T / .03, .45, 1) ** .5
    x = w * np.cos(U) + .9 * T ** 2 - .35 * np.sin(T * 5); y = d * np.sin(U) + .5 * T ** 2; z = z0 + H * T - (1.6 * (np.cos(U) * .55 - .25) * T ** 2) ; G = (x * k)[..., None] * WX + (y * k)[..., None] * WY; G[..., 2] = z
    o = make(name, G.reshape(-1, 3), grid_faces(nu, nv, True, False), mat); a = o.data.attributes.new('ht', 'FLOAT', 'POINT'); a.data.foreach_set('value', T.reshape(-1).astype('f')); return o
fl = flame('flame', 1., M_FLAME, 96, 80); fl.visible_diffuse = False; fl.visible_shadow = False
gl = flame('flame_light', .72, glow_mat(150.), 10, 7, 101.5, 24.); gl.visible_camera = False; gl.visible_transmission = False; gl.visible_shadow = False
# wick spindle and thumb wheel
sp = lambda r, z=68.6: WX * r + (0, 0, z)
wire('spindle', [sp(28), sp(52)], 1.15, M_BRASS, kink=0.); lathe_at('spindle_gland', resample(rounded([(5.2, 0, 0), (5.0, 1.6, .5), (3.2, 2.2, .5), (3.0, 5.4, .5), (1.2, 5.6, 0)]), .25), M_BRASS, sp(29.6), WX, step=.25)
wh = [(1.2, -2.2), (2.6, -2.0), (2.8, -.5), (8.6, -.5), (9.6, -.25), (9.6, .25), (8.6, .5), (6.6, .35), (5.6, 1.0), (3.2, 1.1), (2.4, 2.2), (0.01, 2.4)]
lathe_at('thumb_wheel', resample(rounded([(*p, .3) for p in wh]), .22), M_BRASS, sp(51.5), WX, step=.22, fn=lambda T, R, Z: (R + .30 * np.sin(T * 24) * ss(R, 7.4, 9.4), Z + .30 * np.sin(T * 12) * ss(R, 6.8, 9.2)))

# ------------------------------------------------------------------ 4. the globe
GO = np.array([(31.6, 84.2), (32.2, 90), (36.2, 98), (41.6, 108), (44.8, 120), (45.2, 131), (42.6, 144), (37.2, 157), (31.8, 167), (29.0, 174), (28.4, 180.5)]); go = spline(GO, 16)
def g_out(z): return np.interp(z, go[:, 1], go[:, 0])
T_ = np.gradient(go, axis=0); T_ /= np.linalg.norm(T_, axis=1)[:, None]; gi = go - np.stack([T_[:, 1], -T_[:, 0]], 1) * (1.9 + .5 * np.exp(-((go[:, 1] - 84) / 5) ** 2))[:, None]
rim = lambda a, b, s: [(a + b) / 2 + (a - b) / 2 * math.cos(t) + np.array([0, s]) * np.linalg.norm(a - b) / 2 * math.sin(t) for t in np.linspace(0, pi, 9)[1:-1]]
gp = np.vstack([go, rim(go[-1], gi[-1], 1), gi[::-1], rim(gi[0], go[0], -1)]); gp = resample(gp, .8, True); globe = lathe('globe', gp, M_GLASS, closed=True, step=.9, dent=0, wobble=.16)
V = np.array([v.co for v in globe.data.vertices]) * 1000; inn = np.tile((gp[:, 0] < np.interp(gp[:, 1], go[:, 1], go[:, 0]) - .95).astype('f'), len(V) // len(gp)); 
def ga(name, v): a = globe.data.attributes.new(name, 'FLOAT', 'POINT'); a.data.foreach_set('value', np.ascontiguousarray(v, 'f'))
b1, b2, z = fbm(V, 17, 61), fbm(V * (.6, .6, 1), 5, 62), V[:, 2]      # soot climbs the inside and is thick under the hood, with one tongue where the flame once ran high
tongue = np.exp(-((V[:, 0] - 17 - 4 * b1) / 9) ** 2) * (V[:, 1] < 0) * ss(z, 112, 160)
gs = (ss(z + b1 * 13 + b2 * 6 + tongue * 24, 144, 181) ** 1.35 * .95 + .16 * tongue * (1 + b2) + .05 * ss(z, 96, 86)) * inn; wipe = fbm(V * (.12, .12, .8), 5, 63, 2)
ga('inner', inn); ga('gsoot', np.clip(gs, 0, 1)); ga('gfilm', np.clip((.012 + .042 * ss(b1 * .6 + wipe * .5, -.05, .55)) * np.where(inn > .5, .55, 1) + .06 * ss(z, 94, 86) * (1 - inn), 0, 1))

# ------------------------------------------------------------------ 5. guard wires
def guard(back, flip):
    zz = np.linspace(87.6, 174.5, 44); q = (zz - zz[0]) / (zz[-1] - zz[0]); a = np.interp(zz, [zz[0], 146, zz[-1]], [-31, 0, 35]) * flip; a = np.convolve(np.pad(a, 6, 'reflect', reflect_type='odd'), np.ones(13) / 13, 'valid'); r = np.maximum(g_out(zz) + 2.6 + (1.7 if flip > 0 else 0), 41.6 + (33.4 - 41.6) * q); r = np.convolve(np.pad(r, 3, 'edge'), np.ones(7) / 7, 'valid')
    P = [az(back + b, c, d) for b, c, d in zip(a, r, zz)]; i, j = az(back + a[0], 41.6, 85.2), az(back + a[-1], 34.6, 176.6); return np.array([az(back + a[0], 38.5, 83.6), i] + P + [j, az(back + a[-1], 31.5, 178)])
for bk in (0, 180):
    for fl_ in (1, -1): wire(f'guard_{bk}_{fl_}', spline(guard(bk, fl_), 5), .85, M_WIRE, kink=.16)
def side_pts(sx): return [(sx * 77.1, 7, 146.4), (sx * 77.2, 0, 146.6), (sx * 77.1, -7, 146.5), (sx * 75.4, -13.3, 146.3), (sx * 69.8, -14.6, 146.1), (sx * 61, -14.2, 146.)]
fr = [tuple(az(a, 49.0 + 4.5 * ss(abs(a), 45, 66), 146.)) for a in np.arange(-64, 65, 8)]; R2 = side_pts(1)[::-1]; loop = fr + R2 + [(x, -y, z) for x, y, z in R2[::-1][2:]] + [(x, -y, z) for x, y, z in fr[::-1]] + [(x, -y, z) for x, y, z in side_pts(-1)[::-1][:4]] + side_pts(-1)[1:]
loop = np.array(loop); keep = [0] + [i for i in range(1, len(loop)) if np.linalg.norm(loop[i] - loop[i - 1]) > 1.5]; wire('guard_hoop', spline(loop[keep], 10, True), .95, M_WIRE, closed=True, kink=.13)
for bk in (0, 180): ball(f'guard_joint_{bk}', az(bk + .3, 47.6, 146.3), 1.9, M_SOLDER, sq=(1.35, 1.0, .75), d=az(bk), lump=.35)
# ------------------------------------------------------------------ 6. lever that lifts the globe
LP = rounded([(-33.5, 82.0, 0), (-41, 81.8, 3), (-50, 91, 9), (-69.6, 98.5, 30), (-83, 96.5, 9), (-90, 81, 5), (-94.5, 79.4, 2.4), (-95.6, 82.6, 0)]); LP = resample(LP, .5); T = np.gradient(LP, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]; N2 = np.stack([-T[:, 1], T[:, 0]], 1); s = np.linspace(0, 1, len(LP))
w = 3.3 + .9 * np.exp(-((LP[:, 0] + 69.6) / 5) ** 2) + 3.0 * ss(LP[:, 0], -82, -89); sec = resample(rounded([(-1, -.42, .14), (1, -.42, .14), (1, .42, .14), (-1, .42, .14)], closed=True), .09, True); hw = w[:, None] * sec[None, :, 0]; rib = .55 * np.exp(-((hw / 1.1) ** 2)) * (ss(s, .14, .2) * ss(s, .80, .74))[:, None]
off = sec[None, :, 1] + rib; G = np.stack([LP[:, None, 0] + off * N2[:, None, 0], -17.4 + hw - .3 * (w[:, None] - 3.3), LP[:, None, 1] + off * N2[:, None, 1]], -1); make('lift_lever', G.reshape(-1, 3), grid_faces(len(LP), len(sec), False, True), M_LEVER)
wire('lever_pin', [(-69.8, -8, 97.2), (-69.8, -20.6, 97.2)], 1.5, M_WIRE, kink=0); ball('lever_rivet', (-69.8, -21.0, 97.2), 2.9, M_WIRE, sq=(1, 1, .42), d=(0, -1, 0)); lathe_at('lever_boss', resample(rounded([(6.4, -4.5, 0), (6.2, .4, .7), (4.6, .9, .5), (3.0, 2.6, .6), (.01, 2.9, 0)]), .3), M_TUBE, np.array([-69.8, -12.0, 97.2]), (0, -1, 0), step=.35)

# ------------------------------------------------------------------ 7. bell over the globe, air drum, chimney, hood
bell = lathe('bell', sheet(rounded([(34.6, 173.4, 0), (32.6, 175.4, 1.2), (32.2, 181.5, 1.5), (30.0, 184.2, 1.5), (28.2, 190, 6), (21.5, 194.4, 3), (20.4, 197, 1.2), (20.2, 206, 0)]), .5), M_HOOD, closed='sheet', step=.6, dent=.5, wobble=.15)
boolean(bell, [rod(az(i * 18 + 4, 29.3, 187.2), az(i * 18 + 4, .9, .42), 1.75, 7) for i in range(20)]); wire('bell_bead', [az(a, 35.0, 173.2) for a in np.arange(0, 360, 4)], 1.15, M_HOOD, closed=True, kink=.15)
drum = lathe('air_drum', sheet(rounded([(36.4, 199.6, 0), (37.4, 202, 1), (37.2, 219.5, 1), (38.2, 220.8, .8), (38.2, 222.6, .8), (36.4, 224, 1.2), (27.5, 230.5, 5), (24.6, 232, 1), (24.4, 236, 0)]), .5), M_HOOD, closed='sheet', step=.6)
boolean(drum, [rod(az(i * 15 + 7, 37.3, 206.3), az(i * 15 + 7), 1.9, 6, 20, ry=1.1, side=(-math.sin(math.radians(i * 15 + 97)), math.cos(math.radians(i * 15 + 97)), 0)) for i in range(24) if abs(((i * 15 + 7) % 180) - 90) > 24]); wire('drum_bead', [az(a, 36.9, 199.4) for a in np.arange(0, 360, 4)], 1.25, M_HOOD, closed=True, kink=.15)
ch = lathe('chimney', sheet([(22.6, 228), (22.6, 246.5)], .5), M_HOOD, closed='sheet', step=.6, dent=0, wobble=.12)
boolean(ch, [rod(az(i * 30 + 12, 22.6, 239.6), az(i * 30 + 12), 1.5, 5, 20, ry=2.8, side=(math.cos(math.radians(i * 30 + 12)), math.sin(math.radians(i * 30 + 12)), 0)) for i in range(12)])
lathe('hood', sheet(rounded([(38.4, 241.6, 0), (36.4, 244.2, 2.5), (27, 249.0, 3), (25.4, 251.4, 1.5), (16, 255.4, 3), (14.6, 257.2, 1.2), (7, 259.6, 3), (0.02, 260.0, 0)]), .55), M_HOOD, closed='sheet', step=.6, dent=.7, wobble=.16); wire('hood_bead', [az(a, 38.7, 241.3) for a in np.arange(0, 360, 4)], 1.2, M_HOOD, closed=True, kink=.55)
# lifting ring in a staple on the hood
wire('staple', spline([(-5.5, 0, 258.8), (-5.0, 0, 262.6), (-2.6, 0, 265.2), (0, 0, 265.9), (2.6, 0, 265.2), (5.0, 0, 262.6), (5.5, 0, 258.8)], 8), 1.15, M_BAIL, kink=0); ball('staple_foot_a', (-5.5, 0, 259.6), 2.4, M_SOLDER, sq=(1, 1, .5), lump=.4); ball('staple_foot_b', (5.5, 0, 259.6), 2.4, M_SOLDER, sq=(1, 1, .5), lump=.4)
rc, rd = np.array([.8, 5.2, 264.4]), np.array([0, .93, .30]); rd /= np.linalg.norm(rd); wire('ring', [rc + 8.4 * (math.cos(t) * np.array([1, 0, 0]) + math.sin(t) * rd) + (0, 0, .4) for t in np.linspace(0, 2 * pi, 60, endpoint=False)], 1.15, M_BAIL, closed=True, kink=.1)

# ------------------------------------------------------------------ 8. bail and its ears
for sx in (-1, 1):
    E = np.array([sx * 74.4, 0, 193.5]); lathe_at(f'ear_{sx}', resample(rounded([(6.2, -1.4, 0), (6.2, .5, .5), (4.4, 1.0, .5), (3.6, 3.2, .8), (0.01, 3.4, 0)]), .3), M_TUBE, E, (sx, 0, 0), step=.35)
    lathe_at(f'ear_rivet_{sx}', resample(rounded([(2.2, 1.5, 0), (2.2, 7.8, 0), (3.9, 7.9, .4), (3.6, 9.2, 1.1), (0.01, 9.8, 0)]), .25), M_BAIL, E, (sx, 0, 0), step=.3)
def bail_half(sx):
    c = np.array([sx * 80.0, 0, 193.5]); eye = [c + (sx * (.75 - 1.5 * k / 26), 4.0 * math.sin(t), 4.0 * math.cos(t)) for k, t in enumerate(np.linspace(-pi * 1.72, 0, 27))]; return eye
top = 331.5; mid = [(sx_ * a, 0, b) for sx_, a, b in ((1, 81.3, 210), (1, 79.5, 236), (1, 72.5, 268), (1, 58.5, 298), (1, 40, 318), (1, 27, top - 5.4), (1, 21.5, top - 1.8), (1, 12, top - 3.4), (1, 0, top - 4.2))]
left = [(-x, y, z) for x, y, z in mid[:-1]]; P = [tuple(p) for p in bail_half(1)] + [(80.9, 1.2, 201)] + mid + left[::-1] + [(-80.9, 1.2, 201)] + [tuple(p) for p in bail_half(-1)[::-1]]
P = spline(np.array(P), 10); lean = ss(P[:, 2], 200, 330); P[:, 1] += 5. * lean + 2.2 * np.sin(P[:, 0] / 23) * lean; P[:, 2] += 1.3 * np.sin(P[:, 0] / 19 + 1) * lean; P[:, 0] += 1.8 * np.exp(-((P[:, 2] - 255) / 18) ** 2) * (P[:, 0] > 0)
wire('bail', P, 1.65, M_BAIL, kink=.5, sides=20, step=.7)

# ------------------------------------------------------------------ 9. where the years went: vertex layers that steer the paint
metal = [o for o in COL.objects if o.type == 'MESH' and o.data.materials and o.data.materials[0] not in (M_GLASS, M_FLAME, M_WICK) and o.name != 'flame_light']
print(len(metal), 'metal parts,', sum(len(o.data.vertices) for o in COL.objects), 'points')
from mathutils.bvhtree import BVHTree
def read(me):
    n = len(me.vertices); V = np.empty(n * 3, 'f'); me.vertices.foreach_get('co', V); N = np.empty(n * 3, 'f'); me.vertices.foreach_get('normal', N); return V.reshape(-1, 3).astype(float) * 1000, N.reshape(-1, 3).astype(float)
Vs, Fs, k = [], [], 0
for o in metal:
    me = o.data; me.calc_loop_triangles(); t = np.empty(len(me.loop_triangles) * 3, 'i'); me.loop_triangles.foreach_get('vertices', t); v = read(me)[0]; Vs.append(v); Fs.append(t.reshape(-1, 3) + k); k += len(v)
tree = BVHTree.FromPolygons(np.vstack(Vs).tolist(), np.vstack(Fs).tolist(), all_triangles=True)
def openness(V, N, rays=7, reach=16.):
    """how much of the sky each point sees within reach (mm): cosine-spread rays, evened out later over the neighbours"""
    n = len(V); D = rng.normal(size=(rays, n, 3)); D /= np.linalg.norm(D, axis=2, keepdims=True); D += N * 1.02; D /= np.linalg.norm(D, axis=2, keepdims=True); P = (V + N * .12).tolist(); out = np.zeros(n); cast = tree.ray_cast
    for q in D:
        h = [cast(p, d, reach)[3] for p, d in zip(P, q.tolist())]; out += [1. if e is None else (e / reach) ** .6 for e in h]
    return out / rays
def layer(me, name, v): a = me.attributes.new(name, 'FLOAT', 'POINT'); a.data.foreach_set('value', np.ascontiguousarray(np.broadcast_to(v, len(me.vertices)), 'f'))
for o in metal:
    me = o.data; n = len(me.vertices); V, No = read(me); ao = openness(V, No)
    E = np.empty(len(me.edges) * 2, 'i'); me.edges.foreach_get('vertices', E); E = E.reshape(-1, 2); deg = np.maximum(np.bincount(E.ravel(), minlength=n), 1)
    def smooth(q, k):
        for _ in range(k): q = np.stack([(np.bincount(E[:, 0], q[E[:, 1], i], n) + np.bincount(E[:, 1], q[E[:, 0], i], n)) / deg for i in range(q.shape[1])], 1) * .6 + q * .4
        return q
    sm = smooth(V, 5); cvx = np.clip(((V - sm) * No).sum(1) / .16, -1, 1); cvx = smooth(cvx[:, None], 1)[:, 0]
    ao = smooth(ao[:, None], 6)[:, 0]
    x, y, z = V.T; r = np.hypot(x, y); nm = o.name; w = .40 + .10 * fbm(V, 45, 31); so = np.zeros(n); run = np.zeros(n); oil = np.zeros(n)
    if nm == 'tank':
        w += .035 + .19 * ss(z, 12, 1) + .08 * ss(noise(V, 15, 71), .15, .55) * ss(z, 40, 30) + .10 * np.exp(-((z - 36.5) / 2.5) ** 2) + .05 * ss(z, 44, 39); run = .45 + .75 * np.exp(-np.clip(34 - z, 0, 99) / 16) * (z < 34); run = np.where(z > 38, .25, run)
        d = np.linalg.norm(V - FC, axis=1); oil = ss(d, 25, 12) + ss(np.abs(x - FC[0] * 1.22 + 1.5 * np.sin(z * .3)), 7, 2.5) * (y < -40) * ss(z, 2, 14) * .8; oil = np.clip(oil, 0, 1); run *= 1 - .7 * oil
    if nm.startswith('filler'): oil += .7; so = .42 + .30 * fbm(V, 7, 81) + .25 * (1 - ao)
    if nm.startswith('tube') or nm.startswith('ear'):
        w += .13 * ss(np.abs(x), 73, 76.5) * (z > 70) + .09 * ss(z, 188, 212) + .10 * np.exp(-((z - 146) / 7) ** 2) * ss(np.abs(x), 66, 75) + .12 * np.exp(-((np.hypot(y, z - 193)) / 11) ** 2) + .05 * ss(z, 84, 70); run = .55 * np.exp(-np.clip(192 - z, 0, 200) / 26) * (z < 192) + .7 * np.exp(-np.clip(146 - z, 0, 200) / 16) * (z < 146) + .15; so = .25 * ss(z, 200, 214)
    if nm in ('bell', 'bell_bead'): w += .20 * ss(z, 172, 192); so = .42 + .45 * ss(z, 181, 196) * (1 - .4 * ss(noise(V, 14, 41), 0, .5)); run += .4
    if nm.startswith('drum') or nm == 'air_drum': w += .15 + .08 * ss(z, 216, 230); so = .18 + .60 * ss(z, 221, 232) + .20 * np.exp(-((z - 206) / 5) ** 2); run = .8 * np.exp(-np.clip(221 - z, 0, 99) / 9)
    if nm == 'chimney': w += .3; so = .95
    if nm.startswith('hood'): w += .26 + .06 * ss(r, 20, 34); under = np.arange(n) % o['ring'] >= o['ring'] // 2 if nm == 'hood' else np.zeros(n, bool); so = np.where(under, .95, .20 + .22 * ss(r, 32, 38) + .42 * ss(fbm(V, 24, 44), -.05, .40)); run = .5
    if nm == 'air_chamber': w += .06; run = .5 * ss(z, 60, 76); oil = .35 * ss(z, 60, 53)
    if nm == 'burner_dome': so = .10 + .55 * ss(np.hypot((V @ WX) * .62, V @ WY), 9, 4) * ss(z, 95, 100) + .34 * ss(z, 91, 100)
    if nm in ('wick_tube',): so += .9
    if nm in ('globe_plate',): so += .28 + .2 * ss(noise(V, 9, 51), 0, .5)
    if nm.startswith('guard'): so += .30 * ss(z, 160, 175)
    if nm.startswith('solder') or nm.startswith('lever_boss'): w -= .1
    if nm == 'bail': w += .25 * ss(z, 225, 195) - .35 * ss(z, 318, 328)
    hs = (sum(map(ord, nm)) % 17) * 1.7; bg, md = .5 + .33 * fbm(V, 34, hs, 3), .5 + .36 * fbm(V, 7.5, hs + 5, 4)
    for k, v in (('big', bg), ('mid', md), ('wear', w), ('cvx', cvx), ('ao', ao), ('soot', so), ('run', run), ('oil', oil)): layer(me, k, v)
# stand it exactly on z = 0, and save nothing but the lantern
low = min(read(o.data)[0][:, 2].min() for o in COL.objects); print('  lifted by', round(-low, 3), 'mm')
from mathutils import Matrix
for o in COL.objects: o.data.transform(Matrix.Translation((0, 0, -low * .001)))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'model.blend'), compress=True); print('saved model.blend')
