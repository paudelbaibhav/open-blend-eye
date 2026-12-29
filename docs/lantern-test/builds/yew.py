"""One old tubular hurricane lantern, made from nothing but this code.
   /home/user/lab/env/bin/python build.py      -> model.blend next to this file
Everything is worked out in millimetres and written in metres. Front is -Y.
An azimuth 'phi' is measured from the front (-Y) towards +X."""
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
rng = np.random.default_rng(1907)
bpy.ops.wm.read_factory_settings(use_empty=True)
COL = bpy.data.collections.new('LANTERN'); bpy.context.scene.collection.children.link(COL)
rad = math.radians

# ------------------------------------------------------------------ small maths
def fade(t): return t*t*t*(t*(t*6-15)+10)
_perm = np.random.default_rng(5).permutation(256); _perm = np.concatenate([_perm]*3)
_grad = np.random.default_rng(6).normal(size=(256, 3)); _grad /= np.linalg.norm(_grad, axis=1)[:, None]
def noise(p):
    p = np.asarray(p, float); i = np.floor(p).astype(int); f = p-i; i &= 255; u = fade(f); out = 0
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                h = _perm[_perm[_perm[i[:, 0]+a]+i[:, 1]+b]+i[:, 2]+c]
                w = (u[:, 0] if a else 1-u[:, 0])*(u[:, 1] if b else 1-u[:, 1])*(u[:, 2] if c else 1-u[:, 2])
                out = out+w*np.einsum('ij,ij->i', _grad[h], f-np.array([a, b, c]))
    return out*1.6
def sstep(a, b, x): t = np.clip((x-a)/(b-a), 0, 1); return t*t*(3-2*t)
def polar(r, phi, z): return np.array([r*math.sin(rad(phi)), -r*math.cos(rad(phi)), z])

def fillet(pts, step=.5, closed=False):
    """polyline [(x, y, radius)] -> evenly spaced points with round corners. Works in 2D and 3D."""
    P = [np.array(p[:-1], float) for p in pts]; R = [p[-1] for p in pts]; n = len(P); out = []
    for i in range(n):
        if (not closed and i in (0, n-1)) or R[i] <= 0: out.append(P[i]); continue
        a, b, c = P[i-1], P[i], P[(i+1) % n]; u = a-b; v = c-b; lu, lv = np.linalg.norm(u), np.linalg.norm(v); u /= lu; v /= lv
        ang = math.acos(np.clip(u@v, -1, 1))
        if ang > math.pi-1e-3: out.append(b); continue
        t = min(R[i]/math.tan(ang/2), lu*.499, lv*.499); r = t*math.tan(ang/2); w = u+v; w /= np.linalg.norm(w); cen = b+w*(r/math.sin(ang/2))
        s, e = b+u*t-cen, b+v*t-cen; th = math.pi-ang; k = max(4, int(math.ceil(r*th/min(step, .35))), int(th/.16))
        for q in range(k+1):
            f = q/k; out.append(cen+(math.sin((1-f)*th)*s+math.sin(f*th)*e)/math.sin(th))
    if closed: out.append(out[0])
    out = np.array(out); d = np.linalg.norm(np.diff(out, axis=0), axis=1); keep = np.r_[True, d > 1e-6]; out = out[keep]; res = [out[0]]
    for a, b in zip(out[:-1], out[1:]):
        k = max(1, int(math.ceil(np.linalg.norm(b-a)/(step*1.6))))
        for q in range(1, k+1): res.append(a+(b-a)*q/k)
    res = np.array(res)
    return res[:-1] if closed else res

# ------------------------------------------------------------------ making meshes
class M:
    def __init__(s, v, f): s.v = np.asarray(v, float).reshape(-1, 3); s.f = [tuple(q) for q in f]
    def move(s, R=None, t=(0, 0, 0)):
        if R is not None: s.v = s.v@np.array(R).T
        s.v = s.v+np.array(t); return s
def join(ms):
    v, f, n = [], [], 0
    for m in ms: v.append(m.v); f += [tuple(i+n for i in q) for q in m.f]; n += len(m.v)
    return M(np.concatenate(v), f)
def grid_faces(nu, nv, cu, cv):
    f = []
    for i in range(nu if cu else nu-1):
        for j in range(nv if cv else nv-1):
            f.append((i*nv+j, i*nv+(j+1) % nv, ((i+1) % nu)*nv+(j+1) % nv, ((i+1) % nu)*nv+j))
    return f
def lathe(prof, seg=256, closed=False, holes=(), rmod=None):
    """profile (r, z) spun round z. holes: (s_mm along the profile, phi, half length along s, half width round, corner)"""
    prof = np.asarray(prof); th = np.arange(seg)*2*math.pi/seg; r, z = prof[:, 0], prof[:, 1]
    s = np.r_[0, np.cumsum(np.hypot(np.diff(r), np.diff(z)))]
    S, T = np.meshgrid(s, th, indexing='ij'); R = np.repeat(r[:, None], seg, 1); Z = np.repeat(z[:, None], seg, 1); sd = np.full(S.shape, 1e3)
    if len(holes):
        dS = np.zeros(S.shape); dT = np.zeros(S.shape); cell = max(np.median(np.diff(s)), 2*math.pi*r.max()/seg)
        for (hs, hp, a, b, c) in holes:
            x = S-hs; rr = np.interp(hs, s, r); y = ((T-rad(hp)+math.pi) % (2*math.pi)-math.pi)*rr
            near = (abs(x) < a+3) & (abs(y) < b+3); qx = np.abs(x)-(a-c); qy = np.abs(y)-(b-c); mx, my = np.maximum(qx, 0), np.maximum(qy, 0); L = np.hypot(mx, my)
            d = np.minimum(np.maximum(qx, qy), 0)+L-c; gx = np.where(L > 1e-9, mx/np.maximum(L, 1e-9), (qx > qy)*1.)*np.sign(x); gy = np.where(L > 1e-9, my/np.maximum(L, 1e-9), (qx <= qy)*1.)*np.sign(y)
            d = np.where(near, d, 1e3); hit = np.abs(d) < cell*.56; dS = np.where(hit, -d*gx, dS); dT = np.where(hit, -d*gy/rr, dT); d = np.where(hit, 0, d); sd = np.minimum(sd, d)
        S2 = S+dS; T = T+dT; R = np.interp(S2, s, r); Z = np.interp(S2, s, z)
    if rmod is not None: R = R+rmod(T, Z, R)
    v = np.stack([R*np.sin(T), -R*np.cos(T), Z], -1).reshape(-1, 3); f = grid_faces(len(prof), seg, closed, True)
    if len(holes): sd = sd.reshape(-1); f = [q for q in f if sum(sd[k] for k in q)/4 > -1e-6 and min(sd[k] for k in q) > -1e-3]
    return M(v, f)
def frames(path, closed=False, up=None):
    p = np.asarray(path); t = np.gradient(p, axis=0) if not closed else np.roll(p, -1, 0)-np.roll(p, 1, 0); t /= np.linalg.norm(t, axis=1)[:, None]
    if up is not None:
        b = np.repeat(np.array(up, float)[None], len(p), 0); n = np.cross(b, t); n /= np.linalg.norm(n, axis=1)[:, None]; return n, np.cross(t, n)
    n = np.cross(t[0], [0, 0, 1.]);
    if np.linalg.norm(n) < .1: n = np.cross(t[0], [0, 1., 0])
    n /= np.linalg.norm(n); N = [n]
    for a, b in zip(t[:-1], t[1:]):
        ax = np.cross(a, b); s = np.linalg.norm(ax); c = a@b; n = N[-1]
        if s > 1e-9: ax /= s; n = n*c+np.cross(ax, n)*s+ax*(ax@n)*(1-c)
        n = n-b*(n@b); N.append(n/np.linalg.norm(n))
    N = np.array(N)
    if closed:
        a = math.atan2(np.dot(np.cross(N[-1], N[0]), t[0]), N[-1]@N[0]); k = np.linspace(0, a, len(p))[:, None]; N = N*np.cos(k)+np.cross(t, N)*np.sin(k)
    return N, np.cross(t, N)
def sweep(path, section, closed=False, up=None, caps=True):
    """section(i, u) -> (n, 2) points in the (normal, binormal) plane"""
    p = np.asarray(path); N, B = frames(p, closed, up); n = len(p); v = []
    for i in range(n): q = section(i, i/(n-1)); v.append(p[i]+q[:, :1]*N[i]+q[:, 1:]*B[i])
    m = len(v[0]); f = grid_faces(n, m, closed, True); v = np.concatenate(v)
    if caps and not closed:
        k = len(v); v = np.concatenate([v, [v[:m].mean(0), v[-m:].mean(0)]]); f += [(k, (j+1) % m, j) for j in range(m)]+[(k+1, (n-1)*m+j, (n-1)*m+(j+1) % m) for j in range(m)]
    return M(v, f)
def wire(path, r, seg=20, closed=False, lump=0., ends=True):
    a = np.arange(seg)*2*math.pi/seg; c = np.stack([np.cos(a), np.sin(a)], 1); p = np.asarray(path); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    w = 1+lump*noise(np.stack([p[:, 0]*.6+7, p[:, 1]*.6, p[:, 2]*.6], 1)); T = L[-1]
    def sec(i, u):
        e = 1.
        if ends and not closed: d = min(L[i], T-L[i]); e = math.sqrt(max(.03, 1-max(0, 1-d/(r*.6))**2))
        return c*r*w[i]*e
    if ends and not closed:                      # extra rings so that the ends are round
        q = np.array([.0, .06, .18, .35, .6])*r; d = np.r_[q, L[(L > r*.7) & (L < T-r*.7)], T-q[::-1]]; p = np.stack([np.interp(d, L, p[:, k]) for k in range(3)], 1); L = d; w = np.interp(np.arange(len(p)), np.linspace(0, len(p)-1, len(w)), w)
    return sweep(p, sec, closed)
def spline(pts, step=.8, closed=False):
    P = np.array(pts, float); out = []; n = len(P); g = (lambda i: P[i % n]) if closed else (lambda i: P[min(max(i, 0), n-1)])
    for i in range(n if closed else n-1):
        a, b, c, d = g(i-1), g(i), g(i+1), g(i+2); k = max(2, int(np.linalg.norm(c-b)/step))
        for q in range(k): t = q/k; out.append(.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3))
    if not closed: out.append(P[-1])
    return np.array(out)
def plate(outline, holes=(), thick=1., bev=.22, step=.8):
    """flat sheet part from a rounded outline [(x, y, r)] with round holes (x, y, r); lies in XY, middle at z = 0"""
    c = bpy.data.curves.new('c', 'CURVE'); c.dimensions = '2D'; c.fill_mode = 'BOTH'; c.extrude = max(thick/2-bev, .01); c.bevel_depth = bev; c.bevel_resolution = 2; c.offset = -bev
    loops = [fillet(outline, step, True)]+[np.stack([x+r*np.cos(np.arange(28)*2*math.pi/28), y+r*np.sin(np.arange(28)*2*math.pi/28)], 1) for x, y, r in holes]
    for l in loops:
        s = c.splines.new('POLY'); s.points.add(len(l)-1); s.use_cyclic_u = True
        for q, p in zip(s.points, l): q.co = (p[0], p[1], 0, 1)
    o = bpy.data.objects.new('c', c); bpy.context.scene.collection.objects.link(o); dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    m = M([v.co[:] for v in me.vertices], [tuple(p.vertices) for p in me.polygons]); bpy.data.objects.remove(o); return m
def rot(axis, deg): return np.array(Matrix.Rotation(rad(deg), 3, Vector(axis) if not isinstance(axis, str) else axis))
def aim(n):
    """turns +Z to the direction n"""
    return np.array(Vector((0, 0, 1)).rotation_difference(Vector(n).normalized()).to_matrix())
def rivet(at, n, r=2., h=.9): return lathe(fillet([(0.02, h, 0), (r*.7, h*.85, r*.5), (r, 0, 0), (r, -.6, 0)], .3), 28).move(aim(n), at)

# ------------------------------------------------------------------ bends and dents that years have made
DENTS = [((-30, -58, 24), 15, 2.0), ((47, -47, 15), 10, 1.3), ((62, 18, 20), 16, 1.8), ((-12, -65, 30), 6, .7), ((74, -7, 165), 11, 1.5), ((-74, -4, 118), 9, 1.2), ((-68, -9, 188), 7, .8),
         ((26, -30, 262), 13, 1.8), ((-38, -16, 260), 9, 1.5), ((20, -28, 229), 9, .9), ((-22, -56, 46), 9, .8), ((30, -45, 49), 11, 1.0)]
def bend(v, dents):
    v = v.copy(); q = v/58.
    d = np.stack([noise(q+3.1), noise(q+17.7), .5*noise(q+31.3)], 1)*.55
    z = v[:, 2]; v += d*sstep(0, 12, z)[:, None]
    k = sstep(200, 215, z); v[:, 0] += k*(z-205)*.016; v[:, 1] += k*(z-205)*-.008            # the hood leans a little
    if dents:
        for c, r, dep in DENTS:
            c = np.array(c, float); w = np.clip(1-np.linalg.norm(v-c, axis=1)/(r*1.5), 0, 1); w = w*w*(3-2*w); n = c.copy(); n[2] = 0 if c[2] < 40 or 60 < c[2] < 240 else 25; n /= np.linalg.norm(n); v -= (w*dep)[:, None]*n
        v += .10*noise(v/9.)[:, None]*np.array([1, 1, 0])*sstep(2, 8, v[:, 2])[:, None]
    return v

SOOT = lambda v: 0*v[:, 0]
def add(name, m, mat, thick=0., dents=False, soot=None, sharp=42, cut=None, extra=None, rough_bend=True, flip=False, old=None):
    if rough_bend: m = M(bend(m.v, dents), m.f)
    me = bpy.data.meshes.new(name); me.from_pydata((m.v*.001).tolist(), [], m.f); me.update()
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-6)
    loose = [q for q in bm.verts if not q.link_faces]; bmesh.ops.delete(bm, geom=loose, context='VERTS'); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if flip: bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); COL.objects.link(o)
    if thick: s = o.modifiers.new('s', 'SOLIDIFY'); s.thickness = thick*.001; s.offset = -1; s.use_even_offset = True
    if cut is not None:
        cm = bpy.data.meshes.new('cut'); cm.from_pydata((cut.v*.001).tolist(), [], cut.f); co = bpy.data.objects.new('cut', cm); COL.objects.link(co)
        b = o.modifiers.new('b', 'BOOLEAN'); b.object = co; b.operation = 'DIFFERENCE'; b.solver = 'EXACT'
    if o.modifiers:
        bpy.context.view_layer.update(); n = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); o.data = n; me = n; n.name = name
    if cut is not None: bpy.data.objects.remove(co)
    me.shade_smooth(); me.set_sharp_from_angle(angle=rad(sharp)); me.materials.clear(); me.materials.append(mat)
    # where the shape sticks out (rubbed) and where it is hollow (dirt)
    nv = len(me.vertices); v = np.empty(nv*3); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3)*1000; nn = np.empty(nv*3); me.vertex_normals.foreach_get('vector', nn); nn = nn.reshape(-1, 3)
    e = np.empty(len(me.edges)*2, int); me.edges.foreach_get('vertices', e); e = e.reshape(-1, 2); d = v[e[:, 0]]-v[e[:, 1]]; L2 = np.maximum((d**2).sum(1), 1e-4)
    k = np.zeros(nv); c = np.zeros(nv); np.add.at(k, e[:, 0], 2*(nn[e[:, 0]]*d).sum(1)/L2); np.add.at(k, e[:, 1], -2*(nn[e[:, 1]]*d).sum(1)/L2); np.add.at(c, e[:, 0], 1); np.add.at(c, e[:, 1], 1); c = np.maximum(c, 1); k = np.clip(k/c, -3, 3)
    for _ in range(5): s = np.zeros(nv); np.add.at(s, e[:, 0], k[e[:, 1]]); np.add.at(s, e[:, 1], k[e[:, 0]]); k = .4*k+.6*s/c
    def put(nm, a): t = me.attributes.new(nm, 'FLOAT', 'POINT'); t.data.foreach_set('value', np.asarray(a, dtype=np.float32))
    put('wear', np.clip((k-.05)/.55, 0, 1)); put('cav', np.clip((-k-.02)/.20, 0, 1)); put('soot', np.clip((soot or SOOT)(v), 0, 1))
    put('old', (old or SOOT)(v))
    for nm, fn in (extra or {}).items(): put(nm, fn(v, nn))
    return o
# ------------------------------------------------------------------ scratches: one picture, drawn here, 120 mm across, repeating
def scratch_picture(n=2048, mm=120.):
    from PIL import Image, ImageDraw, ImageFilter
    r = np.random.default_rng(77); acc = np.zeros((n, n), np.float32)
    for lot, (count, lo, hi, wmax) in enumerate([(1300, 2, 11, 1), (230, 8, 38, 1), (60, 5, 30, 2)]):
        im = Image.new('L', (n, n), 0); dr = ImageDraw.Draw(im); px = n/mm
        for _ in range(count):
            x, y = r.uniform(0, n, 2); a = r.uniform(0, 2*math.pi); l = r.uniform(lo, hi)*px; bendy = r.normal(0, .22); val = int(255*r.uniform(.25, 1)**1.5); k = 14
            pts = [(x, y)]
            for q in range(k): x += math.cos(a)*l/k; y += math.sin(a)*l/k; a += bendy/k+r.normal(0, .03); pts.append((x, y))
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            for ox in (-n, 0, n):
                for oy in (-n, 0, n):
                    if max(xs)+ox < 0 or min(xs)+ox > n or max(ys)+oy < 0 or min(ys)+oy > n: continue
                    dr.line([(p[0]+ox, p[1]+oy) for p in pts], fill=val, width=int(r.integers(1, wmax+1)))
        acc = np.maximum(acc, np.asarray(im.filter(ImageFilter.GaussianBlur(.55)), np.float32)/255*(1.5 if lot < 2 else 1.3))
    acc = np.clip(acc, 0, 1)[::-1]; img = bpy.data.images.new('scratches', n, n, alpha=False, is_data=True); px = np.ones((n, n, 4), np.float32); px[..., :3] = acc[..., None]
    img.pixels.foreach_set(px.ravel()); img.update(); img.pack(); return img
SCRATCH = scratch_picture()

# ------------------------------------------------------------------ a short way to write shader nodes
class S:
    def __init__(s, name):
        s.m = bpy.data.materials.new(name); s.m.use_nodes = True; s.t = s.m.node_tree; s.t.nodes.clear(); s.out = s.t.nodes.new('ShaderNodeOutputMaterial'); s.co = None
    def n(s, kind, **k):
        q = s.t.nodes.new('ShaderNode'+kind)
        for a, b in k.items(): setattr(q, a, b)
        return q
    def l(s, sock, val):
        if isinstance(val, bpy.types.NodeSocket): s.t.links.new(val, sock)
        elif hasattr(sock.default_value, '__len__'): sock.default_value = tuple(val)+((1,) if len(val) == 3 and len(sock.default_value) == 4 else ())
        else: sock.default_value = val
    def math(s, op, a, b=0., c=None, clamp=False):
        q = s.n('Math', operation=op, use_clamp=clamp); s.l(q.inputs[0], a); s.l(q.inputs[1], b)
        if c is not None: s.l(q.inputs[2], c)
        return q.outputs[0]
    def add(s, *a):
        r = a[0]
        for b in a[1:]: r = s.math('ADD', r, b)
        return r
    def mul(s, *a):
        r = a[0]
        for b in a[1:]: r = s.math('MULTIPLY', r, b)
        return r
    def sub(s, a, b): return s.math('SUBTRACT', a, b)
    def inv(s, a): return s.math('SUBTRACT', 1., a, clamp=True)
    def ma(s, a, b, c): return s.math('MULTIPLY_ADD', a, b, c)
    def ss(s, a, b, x, lo=0., hi=1.):
        q = s.n('MapRange', interpolation_type='SMOOTHSTEP'); s.l(q.inputs['Value'], x); q.inputs['From Min'].default_value = a; q.inputs['From Max'].default_value = b; q.inputs['To Min'].default_value = lo; q.inputs['To Max'].default_value = hi; return q.outputs[0]
    def lin(s, a, b, x, lo=0., hi=1.):
        q = s.n('MapRange'); s.l(q.inputs['Value'], x); q.inputs['From Min'].default_value = a; q.inputs['From Max'].default_value = b; q.inputs['To Min'].default_value = lo; q.inputs['To Max'].default_value = hi; return q.outputs[0]
    def mix(s, f, a, b, mode='MIX'):
        q = s.n('Mix', data_type='RGBA', blend_type=mode); s.l(q.inputs[0], f); s.l(q.inputs[6], a); s.l(q.inputs[7], b); return q.outputs[2]
    def ramp(s, f, stops):
        q = s.n('ValToRGB'); s.l(q.inputs[0], f); e = q.color_ramp.elements
        while len(e) < len(stops): e.new(.5)
        for el, (p, c) in zip(e, stops): el.position = p; el.color = (*c, 1)
        return q.outputs[0]
    def attr(s, nm): return s.n('Attribute', attribute_name=nm).outputs['Fac']
    def mm(s, scale=(1, 1, 1), off=(0, 0, 0)):
        if s.co is None: s.co = s.n('TexCoord').outputs['Object']
        q = s.n('Mapping'); s.l(q.inputs['Vector'], s.co); q.inputs['Scale'].default_value = [1000*c for c in scale]; q.inputs['Location'].default_value = off; return q.outputs[0]
    def noise(s, size, detail=6, rough=.55, off=(0, 0, 0), stretch=(1, 1, 1), dist=0., lac=2.):
        q = s.n('TexNoise'); s.l(q.inputs['Vector'], s.mm(tuple(c/size for c in stretch), off)); q.inputs['Scale'].default_value = 1; q.inputs['Detail'].default_value = detail; q.inputs['Roughness'].default_value = rough; q.inputs['Distortion'].default_value = dist; q.inputs['Lacunarity'].default_value = lac; return q.outputs['Fac']
    def scratches(s, mm=120., off=(0, 0, 0), turn=0.):
        q = s.n('TexImage', image=SCRATCH, projection='BOX', projection_blend=.25); mp = s.n('Mapping');
        if s.co is None: s.co = s.n('TexCoord').outputs['Object']
        s.l(mp.inputs['Vector'], s.co); mp.inputs['Scale'].default_value = [1000/mm]*3; mp.inputs['Location'].default_value = off; mp.inputs['Rotation'].default_value = (turn, turn*.7, turn*1.3); s.l(q.inputs['Vector'], mp.outputs[0]); return s.n('RGBToBW'), q
    def scr(s, *a, **k): b, q = s.scratches(*a, **k); s.l(b.inputs[0], q.outputs[0]); return b.outputs[0]
    def up(s): q = s.n('SeparateXYZ'); s.l(q.inputs[0], s.n('NewGeometry').outputs['Normal']); return q.outputs[2]
    def bump(s, h, dist_mm=1., normal=None, strength=1.):
        q = s.n('Bump'); s.l(q.inputs['Height'], h); q.inputs['Distance'].default_value = dist_mm*.001; q.inputs['Strength'].default_value = strength
        if normal is not None: s.l(q.inputs['Normal'], normal)
        return q.outputs[0]
    def princ(s, **k):
        q = s.n('BsdfPrincipled')
        for a, b in k.items(): s.l(q.inputs[a.replace('_', ' ')], b)
        return q.outputs[0]
    def end(s, sh): s.t.links.new(sh, s.out.inputs['Surface']); return s.m

RUST = [(.32, (.016, .009, .007)), (.43, (.055, .021, .010)), (.52, (.150, .050, .017)), (.61, (.28, .105, .032)), (.72, (.40, .19, .075))]
def paint_material():
    s = S('old_paint'); wear, cav, soot, run = s.attr('wear'), s.attr('cav'), s.attr('soot'), s.attr('run'); up = s.up()
    n1 = s.noise(5.5, 11, .66); n2 = s.noise(42, 4, .5, (3, 9, 1)); n3 = s.noise(1.1, 8, .7, (5, 2, 8)); n4 = s.noise(13, 6, .6, (8, 8, 2))
    sc = s.scr(120.); sc2 = s.scr(70., (.3, .7, .1), .9)
    c = s.add(s.mul(s.sub(n1, .5), 1.15), s.mul(s.sub(n2, .5), 1.25), s.mul(wear, .44), s.mul(run, .10), s.attr('old'), s.mul(s.ss(.62, .95, sc), .16), s.mul(soot, .15))
    chip = s.ss(.225, .235, c); lip = s.ss(.190, .225, c); halo = s.ss(.04, .28, c)
    # what lies under the paint: dark steel, mostly gone to rust, bright only where hands keep rubbing it
    fine = s.add(s.mul(n3, .55), s.mul(n1, .45)); rust = s.ramp(fine, RUST)
    bare = s.mul(s.ss(.22, .6, wear), s.ss(.44, .58, n4)); steel = s.mix(n3, (.24, .23, .215), (.52, .50, .47))
    under = s.mix(s.mul(bare, s.ss(.35, .6, s.inv(n3))), rust, steel)
    # the paint: a tired blue green, chalky on top, thin scratches, brown tears of rust
    col = s.mix(s.ss(.3, .7, n2), (.020, .056, .054), (.034, .088, .080)); col = s.mix(s.mul(s.ss(.35, .75, n4), .5), col, (.060, .122, .109))
    chalk = s.mul(s.ss(-.1, .95, up), s.ss(.38, .60, s.add(s.mul(n4, .35), s.mul(n1, .40), s.mul(n3, .25))), .38); col = s.mix(chalk, col, (.13, .175, .155))
    col = s.mix(s.mul(s.ss(.10, .8, sc2), .42), col, (.125, .185, .168)); col = s.mix(s.mul(s.ss(.35, .9, sc), .55), col, (.10, .105, .09))
    streak = s.noise(3.2, 5, .6, (2, 2, 2), (1, 1, .035)); tears = s.mul(s.ss(.47, .62, streak), run)
    stain = s.math('MAXIMUM', s.mul(s.ss(.0, 1., halo), .42), s.mul(tears, .75)); col = s.mix(stain, col, s.mix(n3, (.075, .030, .013), (.17, .075, .028)))
    col = s.mix(s.mul(lip, .55), col, (.028, .020, .015)); col = s.mix(chip, col, under)
    dust = s.math('MINIMUM', s.add(s.mul(s.ss(.35, 1., up), s.ss(.36, .62, s.add(s.mul(n4, .5), s.mul(n3, .5))), .42), s.mul(cav, s.ss(.3, .55, n1), .62), s.mul(s.ss(.45, .7, n2), .07)), 1.); col = s.mix(dust, col, (.150, .115, .080))
    sk = s.math('MULTIPLY', soot, s.ss(.25, .55, s.add(s.mul(n4, .6), s.mul(n1, .4)), .55, 1.25), clamp=True); col = s.mix(sk, col, (.009, .008, .0075))
    ro = s.lin(.3, .7, n4, .30, .50); ro = s.add(ro, s.mul(chalk, .5), s.mul(s.ss(.2, .8, sc2), .12), s.mul(dust, .5), s.mul(stain, .22)); ru = s.lin(0, 1, s.mul(bare, .8), .82, .42)
    ro = s.add(s.mul(ro, s.inv(chip)), s.mul(ru, chip)); ro = s.math('MAXIMUM', s.math('MINIMUM', ro, .95), s.mul(sk, .85))
    h = s.add(s.mul(s.inv(chip), .17), s.mul(lip, .05), s.mul(chip, n3, .24), s.mul(s.noise(1.6, 2, .4), .020), s.mul(n3, s.add(stain, dust), .035), s.mul(sc, -.03), s.mul(sc2, -.012))
    return s.end(s.princ(Base_Color=col, Roughness=ro, Metallic=s.mul(chip, bare, .85), Specular_IOR_Level=s.ma(sk, -.35, .5), Normal=s.bump(h), IOR=1.5))

def metal_material(name, light, dark, rusty, dirt=(.05, .036, .024), rough=(.28, .55), rust_at=.30, grain=.02, tarnish=.5, spangle=0., blue=0.):
    s = S(name); wear, cav, soot = s.attr('wear'), s.attr('cav'), s.attr('soot'); up = s.up()
    n1 = s.noise(4.5, 10, .66, (4, 1, 9)); n2 = s.noise(24, 4, .55, (1, 5, 3)); n3 = s.noise(.9, 7, .7, (7, 7, 1)); n4 = s.noise(9, 6, .6, (2, 6, 6)); sc = s.scr(80., (.2, .1, .6), .5)
    col = s.mix(s.ss(.32, .68, s.add(s.mul(n4, .7), s.mul(n3, .3))), dark, light)
    if spangle:
        v = s.n('TexVoronoi'); s.l(v.inputs['Vector'], s.mm((1/spangle,)*3)); v.inputs['Scale'].default_value = 1; b = s.n('RGBToBW'); s.l(b.inputs[0], v.outputs['Color']); col = s.mix(s.mul(b.outputs[0], .35), col, dark)
    film = s.math('MULTIPLY', s.ss(.35, .65, n2), tarnish, clamp=True); col = s.mix(film, col, [d*.55 for d in dark]); col = s.mix(s.mul(s.ss(.3, .9, wear), s.ss(.3, .6, n1), .6), col, light); col = s.mix(s.mul(s.ss(.2, .8, sc), .35), col, light)
    c = s.add(s.mul(s.sub(n1, .5), 1.2), s.mul(s.sub(n2, .5), 1.1), s.mul(cav, .22), s.mul(wear, .05)); r = s.mul(s.ss(rust_at-.05, rust_at+.06, c), 1.); halo = s.ss(rust_at-.28, rust_at+.02, c)
    rc = s.ramp(s.add(s.mul(n3, .6), s.mul(n1, .4)), rusty); col = s.mix(s.mul(halo, .5), col, rusty[1][1]); col = s.mix(r, col, rc)
    d = s.math('MINIMUM', s.add(s.mul(cav, s.ss(.3, .55, n1), .85), s.mul(s.ss(.5, 1, up), s.ss(.40, .62, n4), .28)), 1.); col = s.mix(d, col, dirt)
    sk = s.math('MULTIPLY', soot, s.ss(.25, .55, s.add(s.mul(n4, .55), s.mul(n1, .45)), .45, 1.3), clamp=True); col = s.mix(sk, col, (.010, .009, .0085))
    ro = s.add(s.lin(.3, .7, n4, *rough), s.mul(film, .15), s.mul(halo, .15)); ro = s.math('MAXIMUM', ro, s.math('MAXIMUM', s.mul(r, .85), s.math('MAXIMUM', s.mul(d, .8), s.mul(sk, .88))))
    me = s.mul(s.inv(r), s.inv(s.mul(d, .9)), s.inv(s.mul(sk, .95)), s.inv(s.mul(halo, .35)))
    h = s.add(s.mul(n3, grain), s.mul(r, n3, .14), s.mul(r, .03), s.mul(n4, .03), s.mul(sc, -.02))
    return s.end(s.princ(Base_Color=col, Roughness=ro, Metallic=me, Specular_IOR_Level=s.mul(s.inv(sk), .5), Normal=s.bump(h)))

def glass_material():
    s = S('globe_glass'); soot, inner = s.attr('soot'), s.attr('inner'); lp = s.n('LightPath').outputs
    n1 = s.noise(7, 8, .62, (3, 3, 3)); n2 = s.noise(26, 4, .55, (9, 1, 4)); n3 = s.noise(1.3, 6, .65); wipe = s.noise(9, 6, .6, (1, 1, 1), (.35, .35, 1.5), .6); sc = s.scr(95., (.5, .1, .3), .3)
    smoke = s.math('MULTIPLY', s.mul(soot, inner), s.ss(.25, .62, s.add(s.mul(n1, .55), s.mul(n2, .45)), .35, 1.45), clamp=True)
    v = s.n('TexVoronoi'); s.l(v.inputs['Vector'], s.mm((.22, .22, .22))); v.inputs['Scale'].default_value = 1; v.inputs['Randomness'].default_value = 1; ring = s.mul(s.ss(.20, .27, v.outputs['Distance']), s.ss(.33, .28, v.outputs['Distance'])) ; spots = s.mul(ring, s.ss(.55, .66, n2), .05)
    film = s.math('MINIMUM', s.mul(s.inv(inner), s.add(.003, s.mul(s.ss(.44, .72, wipe), .028), s.mul(s.ss(.55, .70, n3), s.ss(.4, .7, n2), .05), spots, s.mul(s.ss(.30, .9, sc), .09), s.mul(s.attr('low'), s.ss(.3, .7, n1), .10))), .6)
    wavy = s.bump(s.add(s.mul(s.noise(22, 2, .4, (6, 6, 6), (1, 1, .45)), .30), s.mul(s.noise(5, 2, .4), .012)))
    g = s.n('BsdfRefraction'); s.l(g.inputs['Color'], (.965, .985, .972)); s.l(g.inputs['Roughness'], s.add(.012, s.mul(film, .3), s.mul(s.inv(inner), s.ss(.42, .75, wipe), .055), s.mul(s.inv(inner), s.ss(.45, .7, n1), .025))); g.inputs['IOR'].default_value = 1.51; s.l(g.inputs['Normal'], wavy)
    # what the glass mirrors is softened by grease and fine dust, what is seen through it hardly is
    gl = s.n('BsdfGlossy'); s.l(gl.inputs[0], (1, 1, 1)); s.l(gl.inputs['Roughness'], s.add(.028, s.mul(s.ss(.42, .72, wipe), .075), s.mul(s.ss(.45, .7, n1), .03))); s.l(gl.inputs['Normal'], wavy)
    fr = s.n('Fresnel'); fr.inputs['IOR'].default_value = 1.51; s.l(fr.inputs['Normal'], wavy); gm = s.n('MixShader'); s.l(gm.inputs[0], s.mul(fr.outputs[0], s.ss(.25, .8, s.add(s.mul(wipe, .5), s.mul(n3, .5)), 1., .55))); s.l(gm.inputs[1], g.outputs[0]); s.l(gm.inputs[2], gl.outputs[0]); g = gm
    d = s.n('BsdfDiffuse'); s.l(d.inputs[0], (.34, .30, .25)); tl = s.n('BsdfTranslucent'); s.l(tl.inputs[0], (.40, .34, .27)); dm = s.n('MixShader'); dm.inputs[0].default_value = .5; s.l(dm.inputs[1], d.outputs[0]); s.l(dm.inputs[2], tl.outputs[0])
    a = s.n('MixShader'); s.l(a.inputs[0], film); s.l(a.inputs[1], g.outputs[0]); s.l(a.inputs[2], dm.outputs[0])
    kt = s.n('BsdfTransparent'); s.l(kt.inputs[0], s.mix(s.ss(.0, .8, smoke), (.92, .74, .50), (.10, .045, .015))); kd = s.n('BsdfDiffuse'); s.l(kd.inputs[0], (.016, .013, .011)); kk = s.n('MixShader'); s.l(kk.inputs[0], s.ss(.35, 1., smoke, 0., .9)); s.l(kk.inputs[1], kt.outputs[0]); s.l(kk.inputs[2], kd.outputs[0])
    b = s.n('MixShader'); s.l(b.inputs[0], s.ss(.02, .5, smoke, 0., .97)); s.l(b.inputs[1], a.outputs[0]); s.l(b.inputs[2], kk.outputs[0])
    # light goes straight through for shadows, otherwise the flame could not light the metal round it
    tr = s.n('BsdfTransparent'); s.l(tr.inputs[0], s.mix(s.math('MAXIMUM', smoke, s.mul(film, .8)), (.955, .955, .945), (.16, .10, .05)))
    c = s.n('MixShader'); s.l(c.inputs[0], s.math('MAXIMUM', lp['Is Shadow Ray'], lp['Is Diffuse Ray'])); s.l(c.inputs[1], b.outputs[0]); s.l(c.inputs[2], tr.outputs[0]); return s.end(c.outputs[0])

def flame_material(name, core):
    s = S(name); h, e = s.attr('h'), s.attr('edge'); lp = s.n('LightPath').outputs; geo = s.n('NewGeometry').outputs
    dn = s.n('VectorMath', operation='DOT_PRODUCT'); s.l(dn.inputs[0], geo['Normal']); s.l(dn.inputs[1], geo['Incoming']); f = s.math('ABSOLUTE', dn.outputs['Value'])
    if core:
        col = s.ramp(h, [(0, (1, .34, .03)), (.22, (1, .46, .06)), (.45, (1, .68, .17)), (.8, (1, .64, .14)), (1, (1, .48, .06))]); amp = s.mul(s.ss(.05, .66, s.ma(e, .30, h)), s.ss(1.02, .70, h, .3, 1.), s.math('POWER', f, 2.4), 1.95)
    else:
        col = s.ramp(h, [(0, (.06, .22, 1)), (.10, (.16, .24, .7)), (.20, (.9, .30, .04)), (.45, (1, .48, .06)), (1, (1, .40, .035))]); amp = s.mul(s.add(s.mul(s.ss(.0, .05, h), s.ss(.22, .06, h), .035), s.mul(s.ss(.10, .55, s.ma(e, .22, h)), s.ss(1.0, .8, h, .3, 1.), .85)), s.math('POWER', f, 1.9))
    see = s.math('MAXIMUM', lp['Is Camera Ray'], lp['Is Transmission Ray']); em = s.n('Emission'); s.l(em.inputs[0], s.mix(see, (1, .50, .17), col))
    s.l(em.inputs[1], s.add(s.mul(see, amp), s.mul(s.inv(see), FLAME_LIGHT if core else 0., s.ss(.35, .65, h)))); tr = s.n('BsdfTransparent'); a = s.n('AddShader'); s.l(a.inputs[0], em.outputs[0]); s.l(a.inputs[1], tr.outputs[0]); return s.end(a.outputs[0])
FLAME_LIGHT = 165.
def wick_material():
    s = S('wick'); t = s.attr('top'); w = s.n('TexWave', wave_type='BANDS', bands_direction='Z'); s.l(w.inputs['Vector'], s.mm((.9, .9, .9))); n = s.noise(.8, 6, .7); k = s.ss(.25, .62, s.add(t, s.mul(s.sub(n, .5), .4)))
    col = s.mix(k, s.mix(n, (.36, .27, .15), (.55, .45, .30)), (.010, .008, .007)); em = s.mul(s.ss(.80, .97, t), s.ss(.40, .62, n), 5.)
    return s.end(s.princ(Base_Color=col, Roughness=.95, Normal=s.bump(s.add(s.mul(w.outputs['Fac'], .25), s.mul(n, .3))), Emission_Color=(1, .16, .02), Emission_Strength=em))
PAINT = paint_material()
TIN = metal_material('old_tin', (.47, .46, .44), (.19, .185, .18), RUST, spangle=5., rust_at=.13, tarnish=.75)
WIRE = metal_material('old_wire', (.45, .43, .41), (.15, .14, .13), RUST, rust_at=.12, rough=(.34, .6), tarnish=.6)
STACK = metal_material('burnt_steel', (.30, .27, .25), (.10, .085, .08), RUST, rust_at=.10, rough=(.4, .65), tarnish=.7)
BRASS = metal_material('old_brass', (.52, .33, .125), (.17, .10, .038), [(.25, (.02, .014, .008)), (.42, (.05, .034, .017)), (.55, (.085, .060, .030)), (.68, (.09, .10, .065)), (.82, (.14, .19, .13))], rust_at=.30, rough=(.24, .48), tarnish=.55)
SOLDER = metal_material('solder', (.50, .50, .49), (.27, .27, .27), RUST, rust_at=.36, rough=(.32, .5), grain=.05, tarnish=.5)
GLASS = glass_material(); FLAME_IN = flame_material('flame_body', True); FLAME_OUT = flame_material('flame_edge', False); WICK = wick_material()
# ------------------------------------------------------------------ the parts
RUN = lambda top, bot: (lambda v, n: sstep(bot, top, v[:, 2])*sstep(top+4, top-1, v[:, 2])*(.5+.5*sstep(-.1, .25, noise(v*np.array([1, 1, .1])/14+4))))
# oil tank: rolled foot seam, two pressed beads, sloping shoulder, neck
tank = fillet([(.02, 5.5, 0), (57, 5.5, 1.5), (59, 1.2, 1), (62, 0, 1.2), (66.6, 0, 1.2), (66.9, 5.2, 1.1), (65, 6.3, .5), (65, 10.4, .8), (66.5, 12.1, 1.4), (65, 13.8, .8), (65, 32.2, .8), (66.4, 33.9, 1.4), (65, 35.6, .8), (65, 40.6, 5.5),
                (57.5, 44.2, 2.5), (56.2, 43.2, 1.), (53, 45.4, 2), (40, 50.2, 5), (34.6, 53.2, 1.5), (34.0, 55.5, .8)], .5)
add('tank', lathe(tank, 420), PAINT, dents=True, old=lambda v: .10*sstep(15, 3, v[:, 2])+.055*sstep(38, 43, v[:, 2])-.03, extra={'run': RUN(42, 4)})
# lap seam up the back of the tank
add('tank_seam', sweep(np.array([[0, 65.1, z] for z in np.arange(14.4, 31.8, .5)]), lambda i, u: np.stack([.55*np.sin(np.arange(24)*math.pi/12), 2.6*np.cos(np.arange(24)*math.pi/12)], 1), up=(1, 0, 0)).move(rot('Z', 4)), PAINT, dents=True, extra={'run': RUN(42, 4)})
# air box between tank and burner
SHAFT = 62.
box = fillet([(33.2, 53.6, 0), (35.6, 53.6, .7), (35.6, 55.4, .7), (33.0, 56.4, .6), (33.0, 75.2, 1.2), (35.2, 77.0, .6), (35.2, 79.2, .8), (32, 79.6, .8), (18.5, 80.6, .5), (18, 80.6, 0)], .45)
add('air_box', lathe(box, 300), PAINT, extra={'run': RUN(76, 54)}, soot=lambda v: .55*sstep(79, 80.5, v[:, 2]))
add('air_box_seam', wire([polar(33.7+.0*a, a, 54.3+.0*a) for a in np.arange(0, 360, 2.)], .9, 12, True, .5), SOLDER)

# ---- the two side tubes
HO = 66.; ZT, ZB = 229., 65.5
def tube(side):
    p = fillet([(side*31, 0, ZT, 0), (side*HO*.985, 0, ZT, 29), (side*(HO+2.2), 0, 150, 300), (side*HO*.985, 0, ZB, 23), (side*31, 0, ZB, 0)], .7); T = len(p); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    a = np.arange(120)*2*math.pi/120
    def sec(i, u):
        l = L[i]; end = min(l, L[-1]-l); c, s = np.cos(a), np.sin(a); k = 2/2.35; w = 7.6; d = 8.8
        x = w*np.sign(c)*np.abs(c)**k; y = d*np.sign(s)*np.abs(s)**k
        g = sstep(33, 42, l)*sstep(28, 36, L[-1]-l); gr = np.exp(-(x/2.0)**4)*1.15*g; y = y-np.sign(s)*gr*(np.abs(s) > .5)                 # pressed groove on front and back
        # folded seam on the side that looks at the glass
        inn = np.exp(-(y/2.3)**6)*(c*INSIDE > 0)*.95; x = x+INSIDE*inn
        # small wrinkles where the tube was bent
        bendk = K[i]; x = x+np.where(c*INSIDE > .2, .32*bendk*math.sin(l*1.25)*np.abs(c), 0)
        return np.stack([x, y], 1)
    t = np.gradient(p, axis=0); t /= np.linalg.norm(t, axis=1)[:, None]; K = np.clip(np.linalg.norm(np.gradient(t, axis=0), axis=1)/np.gradient(L)*26, 0, 1); K = np.convolve(K, np.ones(9)/9, 'same')
    N, B = frames(p, up=(0, 1, 0)); mid = T//2; INSIDE = 1 if N[mid][0]*side < 0 else -1
    # the seam and the wrinkles only show between the bends' ends, the rest is the same everywhere
    return sweep(p, sec, up=(0, 1, 0), caps=False)
for sd, nm in ((-1, 'left'), (1, 'right')):
    add('tube_'+nm, tube(sd), PAINT, dents=True, old=lambda v: .05*sstep(95, 60, v[:, 2])+.05*sstep(56, 40, np.abs(v[:, 0]))+.12*np.exp(-((np.abs(v[:, 1])-2.6)/.5)**2)*(np.abs(v[:, 0]) < HO-3)-.025, extra={'run': lambda v, n: .8*RUN(232, 70)(v, n)})
    for z, x, tag in ((ZT, 34.9, 'top'), (ZB, 33.9, 'low')):      # soldered joints
        a = np.arange(0, 2*math.pi, .09); k = 2/2.35; ys = 9.1*np.sign(np.sin(a))*np.abs(np.sin(a))**k; zs = 7.9*np.sign(np.cos(a))*np.abs(np.cos(a))**k; xs = np.sqrt(np.maximum(x*x-ys*ys*.9, 1))
        add(f'joint_{nm}_{tag}', wire(np.stack([sd*xs, ys, z+zs], 1), 1.05, 14, True, .45), PAINT, extra={'run': lambda v, n: 1.2+0*v[:, 0]}, soot=lambda v: .25*sstep(200, 240, v[:, 2]))

# ---- hood: skirt, body that takes the tubes, ring of air slots, brim, stack and cap
body = fillet([(29, 213.0, 0), (39.6, 208.6, .5), (41.4, 207.0, .8), (42.2, 208.2, .7), (40.8, 210.4, 1.), (35.6, 216.6, 3), (34.2, 219.4, 1), (34.2, 238.6, .8), (35.5, 240.2, 1.3), (34.2, 241.8, .8), (34.2, 251.6, .8), (36, 252.6, 0)], .42)
s_ = np.r_[0, np.cumsum(np.hypot(*np.diff(body, axis=0).T))]; mid = s_[np.argmin(np.abs(body[:, 1]-246.7)+100*(body[:, 0] < 33.9)+100*(body[:, 0] > 34.6))]
add('hood_body', lathe(body, 520, holes=[(mid, 7.5+15*i, 3.3, 1.55, 1.5) for i in range(24)]), PAINT, thick=.6, dents=True, old=lambda v: .10*sstep(214, 208, v[:, 2])+.07*sstep(239, 249, v[:, 2])-.02, extra={'run': RUN(243, 208)}, soot=lambda v: .55*sstep(236, 250, v[:, 2])+.8*sstep(36, 32, np.hypot(v[:, 0], v[:, 1]))*sstep(213, 209, v[:, 2]))
brim = fillet([(33.6, 252.0, 0), (43.2, 251.2, .8), (45.6, 250.2, .9), (46.6, 251.6, .8), (45.4, 253.2, 1.2), (42.0, 256.4, 4), (30, 261.4, 6), (22.4, 266.4, 3), (21.2, 270, 1.0)], .42)
add('hood_brim', lathe(brim, 360), PAINT, dents=True, old=lambda v: .10*sstep(255, 250, v[:, 2])+.03, extra={'run': RUN(266, 250)}, soot=lambda v: .95*sstep(258, 267, v[:, 2]+3*noise(v/9))+.35*sstep(250, 262, v[:, 2]))
stack = fillet([(22.6, 268.2, 0), (22.6, 269.8, .6), (20.6, 270.8, .6), (20.6, 285.0, .5), (21.5, 286.2, 0)], .42); s_ = np.r_[0, np.cumsum(np.hypot(*np.diff(stack, axis=0).T))]; m0 = s_[np.argmin(np.abs(stack[:, 1]-278.4))]
add('stack', lathe(stack, 360, holes=[(m0+dy, 11.25*(2*i+(j % 2)), 1.5, 1.5, 1.5) for j, dy in enumerate((-4.2, 0, 4.2)) for i in range(16)]), STACK, thick=.55, dents=True, soot=lambda v: .45+.55*sstep(272, 284, v[:, 2]))
cap = fillet([(20.8, 285.4, 0), (25.6, 284.3, .7), (27.6, 283.6, .8), (28.2, 285.0, .7), (26.6, 287.0, 2), (17, 292.2, 9), (6.4, 294.0, 1.2), (5.2, 295.6, 1), (.02, 296.0, 0)], .42)
add('cap', lathe(cap, 300), STACK, dents=True, soot=lambda v: .62*sstep(291, 284, v[:, 2])+.25)
add('chimney_inside', lathe(fillet([(22, 213, 0), (22, 268, 0)], 1.), 120), STACK, soot=lambda v: 1+0*v[:, 0])
add('stack_core', lathe(fillet([(13, 269, 0), (13, 285, 0)], 1.), 80), STACK, soot=lambda v: 1+0*v[:, 0])
for ph in (52, 128, 232, 308): add(f'hood_rivet{ph}', rivet(polar(34.2, ph, 235.2), polar(1, ph, 0), 1.7, .8), PAINT, extra={'run': lambda v, n: 0*v[:, 0]})

# ---- plate under the globe (moves with the lever), with air holes and turned up fingers
gp = fillet([(18.6, 86.4, 0), (18.6, 84.2, .7), (24, 83.8, 1.), (25.6, 85.4, .8), (27.6, 85.4, .8), (29.4, 83.8, 1), (38.4, 84.4, 1), (39.4, 87.0, .7), (40.6, 87.0, .5), (40.8, 85.2, 0)], .36); s_ = np.r_[0, np.cumsum(np.hypot(*np.diff(gp, axis=0).T))]; so = lambda r: s_[np.argmin(np.abs(gp[:, 0]-r)+10*(gp[:, 1] > 86))]
add('globe_plate', lathe(gp, 560, holes=[(so(32.3), 9*i, 1.15, 1.15, 1.14) for i in range(40)]+[(so(35.7), 9*i+4.5, 1.15, 1.15, 1.14) for i in range(40)]+[(so(21.6), 15*i, 1.0, 1.0, .99) for i in range(24)]), TIN, thick=.5, soot=lambda v: .25+.45*sstep(30, 20, np.hypot(v[:, 0], v[:, 1])))
for ph in (22, 112, 202, 292):
    q = fillet([(0, 34.6, 84.4, 0), (0, 31.9, 84.9, .8), (0, 32.1, 91.5, 2), (0, 33.6, 94.6, 0)], .4); hw = lambda u: 3.1*math.sqrt(max(1-max(0, (u-.72)/.28)**2, .02))
    sec = lambda i, u: np.array([[.32*math.sin(a)*1., hw(u)*np.sign(math.cos(a))*abs(math.cos(a))**.35] for a in np.arange(32)*math.pi/16]); add(f'finger{ph}', sweep(q, sec, up=(1, 0, 0)).move(rot('Z', ph)), TIN, soot=lambda v: .2+0*v[:, 0])
# ring that holds the top of the globe
hr = fillet([(21, 213.0, 0), (24.2, 211.4, 1), (29.6, 211.0, .8), (30.6, 209, .8), (30.9, 203.4, .4), (31.8, 202.6, .4), (31.4, 201.9, 0)], .4); add('globe_cap', lathe(hr, 260), TIN, thick=.5, soot=lambda v: .55*sstep(203, 212, v[:, 2])+.25)

# ---- burner
cone = fillet([(18.3, 80.4, 0), (18.3, 82.6, .6), (17.0, 83.4, .6), (17.0, 92.2, .8), (18.2, 93.2, .6), (18.2, 94.2, .6), (16.4, 95.0, 1.), (14.2, 100.6, 5), (8, 104.0, 7), (.02, 104.8, 0)], .36); s_ = np.r_[0, np.cumsum(np.hypot(*np.diff(cone, axis=0).T))]; m1 = s_[np.argmin(np.abs(cone[:, 1]-88))]
W = rot('Z', SHAFT-90)                                            # the wick lies along the shaft that turns it
slot = plate([(-10.4, -2.3, 2.2), (10.4, -2.3, 2.2), (10.4, 2.3, 2.2), (-10.4, 2.3, 2.2)], thick=20, bev=.05).move(W, (0, 0, 104))
bs = lambda v: .3+1.1*sstep(97, 103, v[:, 2]+1.5*noise(v/4))
add('burner_cone', lathe(cone, 420, holes=[(m1+dy, 7.5*(2*i+(j % 2)), .95, .95, .94) for j, dy in enumerate((-2.4, .3, 3.0)) for i in range(24)]), BRASS, thick=.45, cut=slot, soot=bs)
lp_ = fillet([(-10.6, -2.5, 2.4), (10.6, -2.5, 2.4), (10.6, 2.5, 2.4), (-10.6, 2.5, 2.4)], .3, True); rr = np.hypot(lp_[:, 0], lp_[:, 1]); zz = np.interp(rr, cone[::-1, 0], cone[::-1, 1]); add('slot_lip', wire(np.c_[lp_, zz-.05], .42, 12, True, .2).move(W), BRASS, soot=lambda v: .8+0*v[:, 0])
def flat_tube(w, d, z0, z1, thick=.5): return sweep(np.array([[0, 0, z] for z in np.linspace(z0, z1, 30)]), lambda i, u: fillet([(-w, -d, d*.8), (w, -d, d*.8), (w, d, d*.8), (-w, d, d*.8)], .4, True)[:, ::-1], up=(1, 0, 0), caps=False)
ft = flat_tube(9.0, 1.7, 80, 101.6); ft = ft if np.ptp(ft.v[:, 0]) > np.ptp(ft.v[:, 1]) else ft.move(rot('Z', 90)); add('wick_tube', ft.move(W), BRASS, thick=.4, soot=lambda v: .7+0*v[:, 0])
def wickm():
    a = np.arange(72)*2*math.pi/72; rings = []
    for z in np.r_[np.linspace(90, 103.0, 40), 103.3, 103.55, 103.7]:
        c = 1 if z < 103.01 else {103.3: .9, 103.55: .65, 103.7: .3}[round(z, 2)]; x = 8.2*np.sign(np.cos(a))*np.abs(np.cos(a))**.4*(1-(1-c)*.12); y = 1.15*np.sign(np.sin(a))*np.abs(np.sin(a))**.5*c; rings.append(np.stack([x, y, z+(.35*noise(np.stack([x*.9, y*0+3, 0*x+.5], 1))+.9*(1-(x/8.2)**2)-.6)*sstep(100, 103, z)], 1))
    v = np.concatenate(rings); return M(np.r_[v, [[0, 0, 104.1]]], grid_faces(len(rings), 72, False, True)+[(len(v), len(v)-72+j, len(v)-72+(j+1) % 72) for j in range(72)])
add('wick', wickm().move(W), WICK, extra={'top': lambda v, n: np.clip((v[:, 2]-99.5)/4.2, 0, 1)})
# shaft and thumb wheel that turn the wick
D = polar(1, SHAFT, 0); sh = lambda t, z=69.4: D*t+np.array([0, 0, z])
add('shaft', wire([sh(t) for t in np.arange(30, 57.5, .6)], 1.25, 18, lump=.1), WIRE)
add('shaft_boss', lathe(fillet([(1.5, 3.4, 0), (2.8, 3.4, .5), (3.2, 1.2, .5), (5.2, .5, .6), (5.4, -1.2, 0)], .3), 60).move(aim(D), sh(33)), BRASS)
wh = fillet([(.02, 2.6, 0), (2.2, 2.6, .5), (2.6, 1.0, .6), (7.4, .9, .3), (7.8, 1.5, .4), (8.6, 1.4, .4), (8.6, -1.4, .4), (7.8, -1.5, .4), (7.4, -.9, .3), (2.6, -1.0, .6), (2.2, -2.2, .4), (.02, -2.2, 0)], .25)
add('thumb_wheel', lathe(wh, 288, rmod=lambda T, Z, R: np.where(R > 8.0, .34*np.sign(np.cos(36*T))*np.abs(np.cos(36*T))**.5, 0)).move(aim(D), sh(55.5)), BRASS)

# ---- filler neck and cap, on the shoulder
FP = -34.; fr = 47.2; tk = tank[tank[:, 1] > 45.2]; fz = float(np.interp(fr, tk[::-1, 0], tk[::-1, 1])); fn = polar(.34, FP, .94); fa = polar(fr, FP, fz)
add('filler_neck', lathe(fillet([(13.6, -1.5, 0), (13.4, .5, .6), (11.2, 1.3, .8), (10.6, 2.4, .5), (10.6, 5, 0)], .3), 160).move(aim(fn), fa), PAINT, old=lambda v: .08+0*v[:, 0])
fc = fillet([(10.9, 2.7, 0), (12.5, 2.5, .4), (12.8, 3.1, .3), (12.8, 8.9, .7), (11.8, 9.7, .8), (10.2, 9.5, .5), (9.4, 8.7, .5), (3.2, 8.9, .6), (.02, 9.1, 0)], .28)
add('filler_cap', lathe(fc, 440, rmod=lambda T, Z, R: np.where((R > 12.4), .30*np.cos(55*T)*sstep(2.9, 3.6, Z)*sstep(9.2, 8.4, Z), 0)).move(rot('Z', 11)).move(aim(fn), fa), BRASS)
bar = plate([(-8.2, -.9, .85), (8.2, -.9, .85), (8.2, .9, .85), (-8.2, .9, .85)], thick=2.4, bev=.4).move(rot('Z', 38), (0, 0, 9.3)); add('filler_bar', bar.move(aim(fn), fa), BRASS)

# ---- the globe
out = np.array([(28.6, 87.3), (29.3, 92), (31.6, 100), (36.6, 112), (41.8, 124), (45.0, 136), (45.9, 146), (45.0, 157), (41.6, 170), (36.2, 183), (31.6, 193), (29.0, 201), (28.2, 209)]); oc = spline([(r, 0, z) for r, z in out], .5)[:, [0, 2]]
t = np.gradient(oc, axis=0); t /= np.linalg.norm(t, axis=1)[:, None]; th_ = 1.9+.5*np.sin(np.linspace(0, 7, len(oc)))*.4; ic = oc+np.c_[-t[:, 1], t[:, 0]]*th_[:, None]
lip = lambda a, b, sgn: np.array([(a+b)/2+(a-b)/2*math.cos(q)+np.array([0, sgn])*np.linalg.norm(a-b)/2*math.sin(q) for q in np.linspace(0, math.pi, 9)[1:-1]])
gprof = np.concatenate([oc, lip(oc[-1], ic[-1], 1), ic[::-1], lip(ic[0], oc[0], -1)]); OZ = oc
def isin(v, n): return ((n[:, 0]*v[:, 0]+n[:, 1]*v[:, 1]) < 0).astype(float)
def gsoot(v):
    w = noise(v/np.array([19, 19, 26.])+5); return 1.15*sstep(176, 214, v[:, 2]+11*w)**1.35+.16*sstep(160, 190, v[:, 2]+9*w)
g_ = lathe(gprof, 200, closed=True); add('globe', g_, GLASS, soot=gsoot, sharp=180, extra={'inner': isin, 'low': lambda v, n: sstep(98, 88, v[:, 2]+4*noise(v/7))})
glass_r = lambda z: np.interp(z, OZ[:, 1], OZ[:, 0])

# ---- guard wires: two that cross in front, two that cross behind, and a hoop at the widest place
def guard(p0, p1, gap):
    z = np.r_[np.linspace(88, 205, 160)]; u = (z-88)/117; ph = p0+(p1-p0)*(u-.02*np.sin(2*math.pi*u)); g = spline([(41.2, 0, 80), (41.6, 0, 86), (46.0, 0, 112), (48.3, 0, 142), (43.6, 0, 176), (35.6, 0, 200), (32.5, 0, 212)], .5); r = np.maximum(np.interp(z, g[:, 2], g[:, 0]), glass_r(z)+1.3)+gap*.8*np.sin(np.pi*np.clip(u, 0, 1))**.7; q = [polar(a, b, c) for a, b, c in zip(r, ph, z)]
    lo = [polar(39.9, p0, 81.9), polar(41.9, p0, 82.6), polar(42.0, p0+.6*(p1-p0)/60, 84.6)]; hi = [polar(33.6, p1, 208.5)]
    return spline([polar(37.6, p0, 82.4)]+lo+q[3::8]+hi, .7)
add('guard1', wire(guard(-58, 50, 1.2), 1.15, 18, lump=.07), WIRE); add('guard2', wire(guard(56, -53, 3.5), 1.15, 18, lump=.07), WIRE)
add('guard3', wire(guard(122, 230, 1.2), 1.15, 18, lump=.07), WIRE); add('guard4', wire(guard(238, 129, 3.5), 1.15, 18, lump=.07), WIRE)

# ---- lever that lifts plate and globe, on the right tube
LX = 57.2
add('lever_bracket', plate([(-5, -6.5, 1.6), (5, -6.5, 1.6), (5, 6.5, 1.6), (-5, 6.5, 1.6)], [], 1.1).move(rot('X', 90)).move(None, (HO+.5, -9.2, 97)), TIN)
for dz in (-4.4, 4.4): add(f'lever_rivet{dz}', rivet((HO+.5, -9.7, 97+dz), (0, -1, 0), 1.35, .7), TIN)
add('lever_pivot', rivet((HO+.5, -13.0, 97), (0, -1, 0), 2.6, 1.3), TIN); add('lever_pin', wire([(HO+.5, -9 - q, 97) for q in np.arange(0, 4.4, .4)], 1.5, 16), WIRE)
arm = plate([(-3.4, -4.4, 3.2), (3.4, -4.4, 3.2), (3.2, 14, 9), (3.0, 40, 20), (6.4, 50, 5), (5.4, 60, 5), (-5.4, 60, 5), (-6.4, 50, 5), (-3.0, 40, 20), (-3.2, 14, 9)], [(0, 53.4, 2.6)], 1.25, .28)
v = arm.v; w = np.clip((v[:, 1]-38)/22, 0, 1); v[:, 2] += 5.2*w**1.6; arm.v = v            # the thumb end is bent outwards
add('lever', arm.move(rot('X', 90)).move(rot('Y', 5)).move(None, (HO+.5, -11.6, 97)), TIN, dents=False)
add('lever_link', wire(spline([(HO+.5, -14.2, 101.5), (HO+.4, -12.6, 101.6), (HO-1, -11.8, 101.2), (58, -12.2, 97), (49, -13, 90), (43, -13.6, 86.6), (40.6, -13.8, 85.0), (40.0, -13.6, 81.6), (37.6, -13, 81.4)], .6), 1.0, 16, lump=.1), WIRE)
# catch wire on the tube that holds the lever up
add('lever_catch', wire(spline([(HO-9, -7, 141), (HO-9.6, -11.2, 141.4), (HO-6, -14.4, 141.6), (HO+4, -14.8, 141.8), (HO+9, -14.4, 142), (HO+11.4, -11, 142), (HO+10.6, -6.4, 142)], .6), .9, 14, lump=.1), WIRE)

# ---- ears and handle
EX = 48.5; zc = lambda x: ZT-29+math.sqrt(max(29**2-max(x-(HO*.985-29), 0)**2, 0))
for sd in (-1, 1):
    ze = zc(EX)+7.0; ear = plate([(-8.2, -2.5, .6), (8.2, -2.5, .6), (6.2, 9.5, 4), (5.4, 18.6, 5.2), (-5.4, 18.6, 5.2), (-6.2, 9.5, 4)], [(0, 12.2, 2.4)], 1.4, .3).move(rot('X', 90)).move(rot('Z', 90)).move(None, (sd*EX, 0, ze))
    add(f'ear{sd}', ear, PAINT, extra={'run': lambda v, n: .6+0*v[:, 0]}); add(f'ear_solder{sd}', wire([(sd*EX+1.3*math.cos(a), 8.1*math.sin(a), ze-.2-abs(.55*math.sin(a))) for a in np.arange(0, 2*math.pi, .08)], 1.0, 12, True, .5), PAINT, extra={'run': lambda v, n: 1.2+0*v[:, 0]})
hz = zc(EX)+7.0+12.2; R_ = 57.5; zt = 361.5-1.7; ang = np.linspace(0, math.pi, 90)
def bail():
    a = [(-EX+4.6, .6, hz+5.4), (-EX+3.4, .2, hz+2.0), (-EX+1.6, 0, hz-.9), (-EX-1.8, 0, hz-1.0), (-EX-4.6, 0, hz+1.6), (-EX-5.6, 0, hz+8), (-R_+.6, 0, hz+28)]
    arc = [(-R_*np.sign(c)*abs(c)**.92, .9*math.sin(6*q), 296+(zt-296)*math.sin(q)**.94) for q in np.linspace(.03, math.pi-.03, 40) for c in [math.cos(q)]]
    b = [(-x, y, z) for x, y, z in a[::-1]]; p = spline(a+arc+b, .9); p[:, 0] += .8*np.sin(p[:, 2]/17.)*sstep(250, 280, p[:, 2])*sstep(361, 330, p[:, 2]); return p
hn = add('handle', wire(bail(), 1.7, 22, lump=.06, ends=False), WIRE)

# ---- the flame: a flat wick gives a fan, drawn in to a soft point
def flame(k, z0, z1, name, mat, lean=.0):
    nu, nv = 90, 72; a = np.arange(nv)*2*math.pi/nv; us = np.sin(np.linspace(0, math.pi/2, nu))**1.0; rings = []
    us = 1-(1-np.linspace(0, 1, nu))**1.6
    for u in us:
        w = np.interp(u, [0, .08, .2, .35, .5, .65, .78, .88, .95, .985, 1], [7.9, 8.8, 9.8, 10.4, 10.1, 8.7, 6.5, 4.1, 2.2, 1.0, .05]); d = np.interp(u, [0, .08, .25, .5, .75, .9, .98, 1], [1.3, 2.3, 3.4, 3.6, 2.7, 1.6, .7, .05]); x = k*w*np.cos(a); y = k*d*np.sin(a); x = x+.55*u*noise(np.stack([np.sign(x)*3.3, u*3.1+0*x, 0*x+.4], 1)); zz = z0+(z1-z0)*u*(1-.035*np.exp(-((x-2.2)/1.6)**2)*u**3)
        rings.append(np.stack([x+.9*u*u+lean*math.sin(u*4), y+.3*math.sin(u*5), zz+(1-u)*(-.012*x*x if z0 < 105 else 0*x)], 1))
    R0 = np.array(rings); q = .25*R0[:-2]+.5*R0[1:-1]+.25*R0[2:]; R0[1:-1] = q; m = M(R0.reshape(-1, 3), grid_faces(nu, nv, False, True)).move(W)
    return add(name, m, mat, sharp=180, rough_bend=False, extra={'h': lambda v, n: (v[:, 2]-z0)/(z1-z0), 'edge': lambda v, n: np.clip((v@W)[:, 0]/9.5, -1, 1)**2})
flame(1.0, 103.4, 134.5, 'flame_edge', FLAME_OUT); flame(.86, 104.6, 133.4, 'flame_body', FLAME_IN)

# stand it exactly on the table
lo = min(min(v.co.z for v in o.data.vertices) for o in COL.objects)
for o in COL.objects: o.data.transform(Matrix.Translation((0, 0, -lo)))
bpy.context.view_layer.update(); print('parts', len(COL.objects), 'faces', sum(len(o.data.polygons) for o in COL.objects), 'lowest', lo)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'model.blend'), compress=True)
