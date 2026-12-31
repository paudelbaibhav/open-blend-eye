"""Old sheet metal, wire, brass, glass and flame, made from numbers. The workshop behind the builders.

Taken from the lantern that was picked as the best of six in the blind test of December 29, 2026 (docs/lantern-test), and
made general: nothing in here knows what a lantern is. Everything is in millimetres; meshes are written in metres.
az(angle, r, z) counts angles from the front (-Y) towards +X.

    start('NAME', dents, warp)   an empty file with one collection
    lathe / sheet / lathe_at     turned parts: solid ones, thin sheet, or standing on any axis
    wire / ball / rod + boolean  wires, solder and rivets, holes cut through sheet
    painted / bare_metal / glass_mat / flame_mat / glow_mat     materials that read the wear layers
    age(objects, where)          works out edges, hollows and corners, and writes the wear layers
    save(path)                   stands it on the ground and writes the .blend
"""
import bpy, bmesh, math, os
import numpy as np
from numpy import pi
from mathutils.bvhtree import BVHTree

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
STATE = dict(col=None, dents=[], warp=None)
def start(collection, dents=(), warp=None):
    """an empty file with one collection. dents = [(point, radius, depth)] in mm; warp = function that bends every point alike"""
    bpy.ops.wm.read_factory_settings(use_empty=True); c = bpy.data.collections.new(collection); bpy.context.scene.collection.children.link(c); STATE.update(col=c, dents=list(dents), warp=warp); return c
def warp(p): return STATE['warp'](p.copy()) if STATE['warp'] else p
def knock(p, n, amount=1., wobble=.22):
    """dents in the thin sheet (each with its small raised rim), and the slight waviness no sheet is without"""
    d = np.zeros(len(p))
    for c, r, h in STATE['dents']:
        near = np.abs(p - c).max(1) < r * 1.7
        if not near.any(): continue
        P = p[near]; q = np.linalg.norm(P - c, axis=1) / r; q = q * (1 + .22 * noise(P, r * .6, 3)); d[near] -= h * np.where(q < 1, (1 - q ** 2) ** 2, 0) - h * .10 * np.exp(-((q - 1.05) / .18) ** 2)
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
def make(name, V, F, mat, smooth=True, do_warp=True, sharp=None, inside=None, shut=True):
    """one part from points (mm) and faces. Seams on the axis are welded and open ends are shut, so every part is a closed skin"""
    if do_warp: V = warp(V)
    if len(F) and len(F[0]) == 4 and isinstance(F, np.ndarray):
        a, b, c, d = (V[F[:, k]] - V.mean(0) for k in range(4)); vol = (np.einsum('ij,ij->i', a, np.cross(b, c)) + np.einsum('ij,ij->i', a, np.cross(c, d))).sum() / 6
        if vol < 0: F = F[:, ::-1]      # faces must look outwards
    me = bpy.data.meshes.new(name); me.from_pydata((V * .001).tolist(), [], [list(map(int, f)) for f in F]); me.update()
    me.polygons.foreach_set('use_smooth', [smooth] * len(me.polygons))
    if sharp: me.set_sharp_from_angle(angle=math.radians(sharp))
    if mat: me.materials.append(mat)
    o = bpy.data.objects.new(name, me); STATE['col'].objects.link(o)
    if inside is not None: q = me.attributes.new('inside', 'FLOAT', 'POINT'); q.data.foreach_set('value', np.ascontiguousarray(inside, 'f'))
    if shut and mat: close(me)
    return o
def close(me):
    b = bmesh.new(); b.from_mesh(me); e = [q for q in b.edges if q.is_boundary]
    if e:
        bmesh.ops.remove_doubles(b, verts=list({v for q in e for v in q.verts}), dist=4e-5); bmesh.ops.dissolve_degenerate(b, dist=2e-6, edges=b.edges)
        e = [q for q in b.edges if q.is_boundary]
        if e:
            f = bmesh.ops.holes_fill(b, edges=e, sides=0)['faces']
            for q in e: q.smooth = False
            if f: bmesh.ops.triangulate(b, faces=f)
        bmesh.ops.recalc_face_normals(b, faces=b.faces); b.to_mesh(me)
    b.free()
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
    ins = np.tile((np.arange(len(prof)) >= len(prof) // 2).astype('f'), len(th)) if closed == 'sheet' else None
    return make(name, V, grid_faces(len(th), len(prof), True, bool(closed)), mat, do_warp=bend, inside=ins)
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
    bpy.data.meshes.remove(old); bpy.data.objects.remove(c)
    b = bmesh.new(); b.from_mesh(me); bmesh.ops.dissolve_degenerate(b, dist=1.5e-5, edges=b.edges); b.to_mesh(me); b.free()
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

def lathe_at(name, prof, mat, c, d, step=.5, fn=None, roll=0., seg=None):
    prof = np.asarray(prof, float); d = np.asarray(d, float) / np.linalg.norm(d); a = np.cross(d, (0, 0, 1.) if abs(d[2]) < .99 else (0, 1., 0)); a /= np.linalg.norm(a); b = np.cross(d, a)
    n = seg or max(24, int(2 * pi * prof[:, 0].max() / step)); th = np.linspace(0, 2 * pi, n, endpoint=False) + roll; R = np.tile(prof[:, 0], (n, 1)); Z = np.tile(prof[:, 1], (n, 1)); TT = np.tile(th[:, None], (1, len(prof)))
    if fn: R, Z = fn(TT, R, Z)
    G = c + (np.cos(TT) * R)[..., None] * a + (np.sin(TT) * R)[..., None] * b + Z[..., None] * d; V = G.reshape(-1, 3); return make(name, V, grid_faces(n, len(prof), True, False), mat)
def knurl(n, depth, z0, z1, rmin):
    return lambda T, R, Z: (R + np.where(R > rmin, depth * (np.abs(np.sin(T * n / 2)) ** .6 - 1) * ss(Z, z0, z0 + .7) * ss(Z, z1, z1 - .7), 0), Z)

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

def painted(name, colour=(.030, .092, .088), faded=(.085, .165, .150), seed=0., bare=0., chips=0., scratches=1., dusty=1., gloss=0.):
    """old enamel over tinned steel. Vertex layers: wear, cvx (edges +, hollows -), ao, soot, run, oil. chips -.2 .. .2, bare = less rust (-.2 .. .3), gloss -.15 .. .15"""
    deepc, pale = tuple(.55 * c for c in colour), tuple(.62 * c + .13 for c in faded)
    g = Mat(name); wear, cvx, ao, soot, run, oil = (g.attr(k) for k in ('wear', 'cvx', 'ao', 'soot', 'run', 'oil'))
    big, mid0, fine = g.attr('big'), g.attr('mid'), g.noise(1.1, 4, .62, seed=seed + 3); mid = mid0 + (fine - .5) * .34
    jig = g.vec('ADD', g.co, g.vec('SCALE', g.noise(1.6, 1, out=1, seed=seed + 4), scale=1.3)); flake = g.sep(g.cells(1.25, jig, seed=seed))[0]
    f = wear + cvx * .34 + (big - .5) * .55 + (mid - .5) * .80 + (flake - .5) * .10 + (fine - .5) * .16 + chips
    chip = g.ss(f, .640, .655); near = g.ss(f, .52, .66); deep = g.ss(f, .70, .92)
    # scratches: fine lines through the paint
    def scr(rot, s, w, where):
        n = g.N.new('ShaderNodeVectorRotate'); n.rotation_type = 'EULER_XYZ'; g.put(n.inputs['Vector'], g.co); n.inputs['Rotation'].default_value = rot; q = S(g, n.outputs[0])
        l = (g.noise(1., 0, at=q, stretch=(.55, .55, .018), seed=s) - .5).abs(); return g.ss(l, w, w * .25) * where
    scratch = g.math('MAXIMUM', scr((.5, .7, .2), seed + 20, .013, g.ss(big, .47, .62)), scr((1.25, -.5, .9), seed + 27, .008, g.ss(mid0 + (.5 - big) * .6, .52, .66)))
    streak = g.noise(1., 2, .6, stretch=(.42, .42, .020), seed=seed + 8); streak = g.ss(streak, .50, .72) * run
    # colours
    fade = g.ss(big * .5 + mid * .3 + g.ss(g.nz, -.2, 1.) * .35 + (fine - .5) * .2, .35, .80)
    paint = g.mix(fade, colour, faded); paint = g.mix(g.ss(mid, .40, .62) * .30, paint, g.mix(.5, paint, deepc)); paint = g.mix(near * .55 * g.ss(fine, .3, .6), paint, (.085, .040, .020))
    paint = g.mix(scratch * .85 * scratches, paint, pale); paint = g.mix((streak * .85).clip(), paint, g.mix(fine, (.060, .024, .010), (.17, .070, .026)))
    grain = g.noise(.55, 3, .7, seed=seed + 11); rcol = g.ramp(grain * .55 + mid * .45, RUST)
    r_here = (g.ss(mid * .5 + big * .3 + fine * .25 + (1. - ao) * .30 + wear * .20 - deep * .12, .47 + bare, .60 + bare) + g.ss(f, .72, .642) * .75).clip()   # rust creeps in from the edge of a chip
    steel = g.mix(mid, (.20, .19, .175), (.46, .44, .41)); under = g.mix(r_here, steel, rcol)
    col = g.mix(chip, paint, under)
    # what has settled on it
    grime = (g.ss(ao, .80, .25) * .75 * g.ss(mid + fine * .3, .35, .75) + g.ss(cvx, -.12, -.6) * .6).clip(); col = g.mix(grime * .85, col, (.016, .012, .009))
    dust = (g.ss(g.nz, .25, .95) * g.ss(mid0 * .6 + big * .4 + (fine - .5) * .3, .34, .66) * .42 * dusty * g.ss(ao, .1, .7) * (1. - oil)).clip(); col = g.mix(dust, col, (.23, .185, .135))
    oily = (oil * g.ss(mid + big * .5, .55, .85)).clip(); col = g.mix(oily * .70, col, (.018, .012, .007))
    sm = (soot * 1.35 - .35 + (mid - .5) * .9 + (fine - .5) * .35); sm = g.ss(sm, -.05, .75); col = g.mix(sm * .96, col, g.mix(fine, (.006, .0055, .005), (.020, .018, .016)))
    # surface
    ro = g.lerp(g.ss(1. - mid * .7 - fine * .3, .30, .70), .20 - gloss, .50 - gloss) + fade * .10; ro = g.lerp(chip, ro, g.lerp(r_here, .38, .88)); ro = g.lerp((dust * 1.3 + grime * .5 + streak * .5).clip(), ro, .86); ro = g.lerp(oily, ro, .22); ro = g.lerp(sm, ro, .93)
    metal = chip * (1. - r_here) * (1. - sm) * (1. - grime * .8) * (1. - dust)
    peel = g.noise(1.9, 0, seed=seed + 18)
    h = (1. - chip) * .085 + (1. - chip) * peel * .035 + near * (1. - chip) * fine * .05 + chip * r_here * grain * .20 - scratch * .03 + dust * fine * .02 + sm * grain * .05
    p = g.node('ShaderNodeBsdfPrincipled', 0, Base_Color=col, Metallic=metal, Roughness=ro, Normal=g.bump(h), Specular_IOR_Level=.45)
    plain = g.mix(g.ss(wear + cvx * .34 + (big - .5) * .55 + (mid0 - .5) * .8, .56, .74), g.mix(.5, colour, faded), (.105, .046, .021)); return g.two(p, g.mix(g.ss(soot, .3, .9), plain, (.012, .011, .010)), .55)

def bare_metal(name, base=(.40, .385, .36), dark=(.13, .12, .11), rough=(.30, .60), rust=.5, seed=0., brass=False, zinc=False):
    """bare sheet, wire or brass. zinc = the leaf pattern of galvanised sheet. rust below 0 = never"""
    g = Mat(name); wear, cvx, ao, soot = (g.attr(k) for k in ('wear', 'cvx', 'ao', 'soot'))
    fine, grain = g.noise(.9, 3, .62, seed=seed + 3), g.noise(.45, 2, .7, seed=seed + 5); mid = g.attr('mid') + (fine - .5) * .3
    big = g.attr('big')
    tarn = g.ss(mid * .6 + big * .3 + (1. - ao) * .35 - cvx * .25 + (fine - .5) * .3, .28, .68); col = g.mix(tarn, base, dark)
    if zinc:
        jig = g.vec('ADD', g.co, g.vec('SCALE', g.noise(6., 2, out=1, seed=seed + 9), scale=5.)); leaf = g.sep(g.cells(7.5, jig, seed=seed + 2))[0]; col = g.mix(.55, col, g.mix(leaf, tuple(.62 * c for c in base), tuple(1.22 * c for c in base))); tarn = (tarn * .6 + leaf * .4).clip()
    if brass: col = g.mix(g.ss(1. - mid + (1. - ao) * .25, .62, .80) * .55, col, (.045, .075, .050))      # verdigris in the corners
    ru = g.ss(mid * .55 + big * .45 + (fine - .5) * .35 + (1. - ao) * .25 + wear * .3, 1.02 - rust, 1.12 - rust); col = g.mix(ru, col, g.ramp(grain * .5 + mid * .5, RUST))
    sm = g.ss(soot * 1.35 - .35 + (mid - .5) * .9 + (fine - .5) * .35, -.05, .75); col = g.mix(sm * .95, col, (.010, .009, .008))
    gr = g.ss(ao, .55, .1) * .7; col = g.mix(gr, col, (.012, .009, .007))
    ro = g.lerp(tarn, *rough) + (fine - .5) * .15; ro = g.lerp((ru + gr).clip(), ro, .88); ro = g.lerp(sm, ro, .92)
    p = g.node('ShaderNodeBsdfPrincipled', 0, Base_Color=col, Metallic=(1. - ru) * (1. - sm) * (1. - gr * .8) * g.lerp(tarn, 1., .75), Roughness=ro, Normal=g.bump(mid * .06 + fine * .03 + ru * grain * .16 + sm * grain * .05))
    return g.two(p, g.mix(g.ss(soot, .3, .9), g.mix(.55, base, dark) if rust < .3 else g.mix(.6, dark, (.11, .05, .022)), (.012, .011, .010)), .5, .7 if rust < .3 else .3)

def glass_mat(tint=(1, 1, 1)):
    """old lamp glass. Vertex layers: inner (1 = inside face), gsoot, gfilm. tint = what a white sheet looks like through it"""
    q4 = tuple(max(c, .004) ** .25 for c in tint); g = Mat('globe_glass'); lp = g.N.new('ShaderNodeLightPath'); P = lambda k: S(g, lp.outputs[k]); inner, so0, film = g.attr('inner'), g.attr('gsoot'), g.attr('gfilm')
    fine = g.noise(1.9, 3, .7, seed=4); grit = g.noise(.42, 1, seed=6); so = (so0 + (fine - .5) * 1.1 * so0 * (1. - so0) * 2.2).clip(); runs = g.ss(g.noise(1., 1, stretch=(.55, .55, .035), seed=12), .60, .74) * .09 * (1. - inner)
    speck = g.ss(grit, .72, .80) * g.ss(fine, .46, .62) * .60 * (1. - inner); dust = (film * g.lerp(fine, .5, 1.5) + speck + runs * g.ss(film, .02, .05)).clip()
    wob = g.bump(g.noise(26, 0, seed=8) * .16 + dust * .02)
    clear = g.node('ShaderNodeBsdfGlass', 0, Color=(.965 * q4[0], .985 * q4[1], .97 * q4[2]), Roughness=0., IOR=1.5, Normal=wob)
    d1 = g.node('ShaderNodeBsdfDiffuse', 0, Color=(.44, .39, .32), Roughness=.6); d2 = g.node('ShaderNodeBsdfTranslucent', 0, Color=(.50, .43, .34)); veil = g.mixsh(.55, d1, d2)
    black = g.node('ShaderNodeBsdfDiffuse', 0, Color=(.012, .009, .007)); see = g.mixsh(so, g.mixsh(dust, clear, veil), black)
    dim = g.mix(so0, g.mix(film, tuple(.955 * c ** 2 for c in q4), (.5, .45, .38)), (.01, .008, .006)); passing = g.node('ShaderNodeBsdfTransparent', 0, Color=dim)
    seen = g.math('MAXIMUM', P('Is Camera Ray'), P('Is Transmission Ray')); return g.finish(g.mixsh(seen, passing, see))

def flame_mat(z0=99.9):
    g = Mat('flame'); t = g.attr('ht'); e = g.attr('edge'); lw = g.N.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = .5
    face = 1. - S(g, lw.outputs['Facing']); chord = face ** 1.15; front = 1. - S(g, g.geo.outputs['Backfacing'])
    # blue skirt, dim zone over the wick, white-yellow body, warmer towards tip and rim
    body = g.ramp(t, [(0., (.06, .13, .60)), (.07, (.12, .12, .34)), (.14, (.70, .19, .03)), (.25, (1., .40, .055)), (.45, (1., .66, .235)), (.72, (1., .60, .175)), (1., (1., .36, .035))])
    body = g.mix(g.ss(chord, .95, .12), body, g.mix(.88, body, (1., .24, .014)))
    amp = g.N.new('ShaderNodeFloatCurve'); c = amp.mapping.curves[0]
    for q, v in ((.06, .09), (.13, .20), (.24, .50), (.42, .95), (.72, 1.)): c.points.new(q, v)
    c.points[0].location = (0, .12); c.points[-1].location = (1, .42); amp.mapping.update(); g.put(amp.inputs['Value'], t); a = S(g, amp.outputs[0])
    lp = g.N.new('ShaderNodeLightPath'); one = S(g, lp.outputs['Is Singular Ray']); gl = S(g, lp.outputs['Is Glossy Ray']); st = a * chord * front * 21. * (1. - g.ss(t, .36, .10) * g.ss(chord, .35, .95) * .75) * (1. - gl * (1. - one * .06))      # mirror reflections see the real flame, dull metal is lit by flame_light
    em = g.node('ShaderNodeEmission', 0, Color=body, Strength=st); add = g.N.new('ShaderNodeAddShader'); g.L.new(em.k, add.inputs[0]); g.L.new(g.node('ShaderNodeBsdfTransparent').k, add.inputs[1])
    g.m.cycles.emission_sampling = 'NONE'; return g.finish(S(g, add.outputs[0]))
def glow_mat(strength):
    g = Mat('flame_light'); g.m.cycles.emission_sampling = 'FRONT'; lp = g.N.new('ShaderNodeLightPath'); return g.finish(g.mixsh(S(g, lp.outputs['Is Singular Ray']), g.node('ShaderNodeEmission', 0, Color=(1., .47, .145), Strength=strength), g.node('ShaderNodeBsdfTransparent')))
def wick_mat(z0=99.9, lit=True):
    g = Mat('wick'); z = g.sep(g.co)[2]; n = g.noise(.6, 4, seed=2); em = g.ss(z + (n - .5) * 1.2, z0, z0 + .8) * g.ss(n, .52, .66) * (1. if lit else 0.)
    weave = g.noise(.35, 2, stretch=(1, 1, .4), seed=5)
    p = g.node('ShaderNodeBsdfPrincipled', 0, Base_Color=g.mix(g.ss(z, z0 - 2.9, z0 - .9), (.30, .22, .13), (.008, .007, .006)), Roughness=.95, Normal=g.bump(weave * .3), Emission_Color=(1., .22, .03), Emission_Strength=em * 2.2)
    return g.finish(p)

# ------------------------------------------------------------------ where the years went: point layers that steer the paint and the metal
def read(me):
    n = len(me.vertices); V = np.empty(n * 3, 'f'); me.vertices.foreach_get('co', V); N = np.empty(n * 3, 'f'); me.vertices.foreach_get('normal', N); return V.reshape(-1, 3).astype(float) * 1000, N.reshape(-1, 3).astype(float)
def layer(me, name, v): a = me.attributes.get(name) or me.attributes.new(name, 'FLOAT', 'POINT'); a.data.foreach_set('value', np.ascontiguousarray(np.broadcast_to(v, len(me.vertices)), 'f'))
def layer_of(me, name):
    a = me.attributes.get(name); v = np.zeros(len(me.vertices), 'f')
    if a: a.data.foreach_get('value', v)
    return v
def openness(tree, V, N, rng, rays=7, reach=16.):
    """how much of the sky each point sees within reach (mm)"""
    n = len(V); D = rng.normal(size=(rays, n, 3)); D /= np.linalg.norm(D, axis=2, keepdims=True); D += N * 1.02; D /= np.linalg.norm(D, axis=2, keepdims=True); P = (V + N * .12).tolist(); out = np.zeros(n); cast = tree.ray_cast
    for q in D:
        h = [cast(p, d, reach)[3] for p, d in zip(P, q.tolist())]; out += [1. if e is None else (e / reach) ** .6 for e in h]
    return out / rays
def age(objects, where, seed=0):
    """writes the layers big, mid, wear, cvx, ao, soot, run, oil on every object. where(name, V, N, ao, inside, L) may change L['wear'], L['soot'], L['run'], L['oil']"""
    rng = np.random.default_rng(seed); Vs, Fs, k = [], [], 0
    for o in objects:
        me = o.data; me.calc_loop_triangles(); t = np.empty(len(me.loop_triangles) * 3, 'i'); me.loop_triangles.foreach_get('vertices', t); v = read(me)[0]; Vs.append(v); Fs.append(t.reshape(-1, 3) + k); k += len(v)
    tree = BVHTree.FromPolygons(np.vstack(Vs).tolist(), np.vstack(Fs).tolist(), all_triangles=True)
    for o in objects:
        me = o.data; n = len(me.vertices); V, No = read(me); ao = openness(tree, V, No, rng)
        E = np.empty(len(me.edges) * 2, 'i'); me.edges.foreach_get('vertices', E); E = E.reshape(-1, 2); deg = np.maximum(np.bincount(E.ravel(), minlength=n), 1)
        def smooth(q, k):
            for _ in range(k): q = np.stack([(np.bincount(E[:, 0], q[E[:, 1], i], n) + np.bincount(E[:, 1], q[E[:, 0], i], n)) / deg for i in range(q.shape[1])], 1) * .6 + q * .4
            return q
        sm = smooth(V, 5); cvx = np.clip(((V - sm) * No).sum(1) / .16, -1, 1); cvx = smooth(cvx[:, None], 1)[:, 0]; ao = smooth(ao[:, None], 6)[:, 0]
        L = dict(wear=.40 + .10 * fbm(V, 45, 31), soot=np.zeros(n), run=np.zeros(n), oil=np.zeros(n)); where(o.name, V, No, ao, layer_of(me, 'inside'), L)
        hs = (sum(map(ord, o.name)) % 17) * 1.7 + seed * 3.1; bg, md = .5 + .33 * fbm(V, 34, hs, 3), .5 + .36 * fbm(V, 7.5, hs + 5, 4)
        for k_, v in (('big', bg), ('mid', md), ('cvx', cvx), ('ao', ao), *L.items()): layer(me, k_, v)
def save(path, scale=1.):
    """stands it on z = 0 and writes the file"""
    from mathutils import Matrix
    c = STATE['col']; low = min(read(o.data)[0][:, 2].min() for o in c.objects if o.type == 'MESH')
    for o in c.objects: o.data.transform(Matrix.Scale(scale, 4) @ Matrix.Translation((0, 0, -low * .001)))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(path), compress=True)
