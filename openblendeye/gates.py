"""The gates: seven steps for building one thing, in an order nobody can skip.

    python -m openblendeye.gates look  GATE --work W      make this gate's pictures and numbers
    python -m openblendeye.gates pass  GATE --work W      close it (needs W/notes/GATE.md, written after looking)
    python -m openblendeye.gates state --work W           where the work stands
    python -m openblendeye.gates finish --work W          measure everything once more on the final file

GATE is one of: brief, shape, parts, surface, movement, cost, fresh. The work folder W holds

    brief.json     what is to be made (see BRIEF below)
    build.py       writes W/model.blend, always from nothing
    model.blend    one collection, named in brief.json, metres, standing on z = 0, front towards -Y
    notes/GATE.md  what you SAW in the pictures of that gate: at least three things, each with where it is
    critic.md      for the gate fresh: faults found by somebody who did not build it, one a line, starting with "- "
    answers.md     for the gate fresh: one line for each of them, starting with "- "

Why it is like this (all of it learned the hard way on a game with 20 cars, 57 km of road and nine films):
a score never passed anything there, looking did; tests stayed green while a person saw the fault at once; and
rules that were only written down were skipped. So a gate shows pictures, counts what can be counted, and stays shut
until somebody has written what they saw. That proves that somebody looked. It can't prove that they looked well.

A fault the numbers find is either mended or answered in the notes with a line "ok ID: why". IDs are printed.
"""
import argparse, hashlib, json, math, os, re, sys

GATES = ['brief', 'shape', 'parts', 'surface', 'movement', 'cost', 'fresh']
BRIEF = {'what': 'one sentence', 'collection': 'NAME', 'size_m': {'x': 0, 'y': 0, 'z': 0}, 'size_source': 'where the size comes from',
         'sources': [{'what': '', 'url': '', 'licence': ''}], 'makes_it_real': ['five'], 'gives_it_away': ['five'],
         'parts': [{'name': 'object name in the file', 'what': '', 'fixed_to': ['parts it is joined to']}],
         'moves': [{'part': 'object name', 'with': ['parts that go along'], 'kind': 'turn or slide', 'at': [0, 0, 0], 'axis': [1, 0, 0], 'from': 0, 'to': 90}],
         'used': 'where and how near it will be seen', 'budget': {'triangles': 300000}}


# ---------------------------------------------------------------- the tickets
def digest(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:16] if os.path.exists(path) else None

def folder(w, g): return os.path.join(w, 'gates', f'{GATES.index(g) + 1}_{g}')

def ticket(w, g):
    p = os.path.join(folder(w, g), 'ticket.json'); return json.load(open(p)) if os.path.exists(p) else None

def need_before(w, g):
    for q in GATES[:GATES.index(g)]:
        if not ticket(w, q): sys.exit(f'The gate "{g}" is shut: "{q}" has not been passed yet.')

def read_brief(w):
    p = os.path.join(w, 'brief.json')
    if not os.path.exists(p): sys.exit('no brief.json. It looks like this:\n' + json.dumps(BRIEF, indent=1))
    return json.load(open(p))

def save(w, g, rep):
    os.makedirs(folder(w, g), exist_ok=True); json.dump(rep, open(os.path.join(folder(w, g), 'measured.json'), 'w'), indent=1)
    print(f'\n== {g}'); [print('  ', q) for q in rep.get('said', [])]
    for f in rep['faults']: print(f'   FAULT {f["id"]}: {f["say"]}')
    print('   no fault that can be counted' if not rep['faults'] else f'   {len(rep["faults"])} to mend, or to answer in the notes with "ok ID: why"')
    for p in rep.get('pictures', []): print('   LOOK AT', p)


# ---------------------------------------------------------------- the scene
def load(w, B):
    import bpy
    p = os.path.join(w, 'model.blend')
    if not os.path.exists(p): sys.exit('no model.blend: run build.py first')
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(p)); c = bpy.data.collections.get(B['collection'])
    if not c: sys.exit(f'no collection {B["collection"]} in model.blend')
    return bpy.context.scene, [o for o in c.all_objects if not o.hide_render]

def solid(o): return o.type in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}

def mesh(o, dg):
    """World points and triangles as it is drawn."""
    import numpy as np
    e = o.evaluated_get(dg); m = e.to_mesh(); m.calc_loop_triangles(); V = np.empty(len(m.vertices) * 3); m.vertices.foreach_get('co', V); T = np.empty(len(m.loop_triangles) * 3, int); m.loop_triangles.foreach_get('vertices', T)
    M = np.array(e.matrix_world); V = V.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]; S = np.zeros(len(m.polygons), bool); m.polygons.foreach_get('use_smooth', S); e.to_mesh_clear(); return V, T.reshape(-1, 3), S

class Body:
    """One object as the pair checks need it: its tree, its box, and points on it (at most 5000, always the same ones)."""
    def __init__(s, o, dg):
        import numpy as np
        from mathutils import Vector; from mathutils.bvhtree import BVHTree
        V, T, _ = mesh(o, dg); s.name = o.name; s.ok = len(T) > 0
        if not s.ok: return
        s.tree = BVHTree.FromPolygons([Vector(v) for v in V], T.tolist(), all_triangles=True); P = np.vstack([V, V[T].mean(1)]); s.lo, s.hi = V.min(0), V.max(0); s.P = P if len(P) <= 5000 else P[np.random.default_rng(1).choice(len(P), 5000, replace=False)]

def pair(a, b):
    """(how deep one is in the other, how far apart they are, whether their surfaces cross). Metres."""
    from mathutils import Vector
    deep, gap = 0., 1.
    for p, q in ((a, b), (b, a)):
        N = p.P[((p.P > q.lo - .002) & (p.P < q.hi + .002)).all(1)]
        for v in N:
            v = Vector(v); near = q.tree.find_nearest(v)
            if near[0] is None: continue
            gap = min(gap, near[3])
            if near[3] > deep and within(q, v): deep = near[3]
    return deep, gap, len(a.tree.overlap(b.tree)) > 0

def within(q, v):
    """Inside a skin: going outwards, a ray leaves it more often than it enters. Right also where pieces of one object overlap. Two of three rays decide."""
    from mathutils import Vector
    votes = 0
    for d in (Vector((.577, .211, .789)), Vector((-.683, .641, .350)), Vector((.127, -.871, -.475))):
        d.normalize(); n, p = 0, v.copy()
        for _ in range(60):
            h = q.tree.ray_cast(p, d)
            if h[0] is None: break
            n += 1 if h[1].dot(d) > 0 else -1; p = h[0] + d * 1e-6
        votes += n > 0
    return votes >= 2

def box_gap(a, b):
    import numpy as np
    return float(np.linalg.norm(np.maximum(0, np.maximum(a.lo - b.hi, b.lo - a.hi))))

def box(objs, dg):
    import numpy as np
    P = [mesh(o, dg)[0] for o in objs if solid(o)]; P = np.vstack([p for p in P if len(p)]); return P.min(0), P.max(0)

def camera(sc, at, to, wide=None, lens=70):
    import bpy; from mathutils import Vector
    c = bpy.data.cameras.new('eye'); o = bpy.data.objects.new('eye', c); sc.collection.objects.link(o); o.location = at; o.rotation_euler = (Vector(to) - Vector(at)).to_track_quat('-Z', 'Y').to_euler(); c.clip_start = .002; c.clip_end = 1000
    if wide: c.type = 'ORTHO'; c.ortho_scale = wide
    else: c.lens = lens
    sc.camera = o; return o

def around(mid, d, az, up):
    a, e = math.radians(az), math.radians(up); return (mid[0] + d * math.sin(a) * math.cos(e), mid[1] - d * math.cos(a) * math.cos(e), mid[2] + d * math.sin(e))

def shot(sc, path, w=520, h=520):
    import bpy
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100; sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = path; bpy.ops.render.render(write_still=True); return path

def sheet(files, out, across, words):
    from PIL import Image, ImageDraw, ImageFont
    I = [Image.open(f).convert('RGB') for f in files]; W, H = max(i.width for i in I), max(i.height for i in I); rows = -(-len(I) // across); S = Image.new('RGB', (across * (W + 6), rows * (H + 24)), (24, 24, 26)); d = ImageDraw.Draw(S)
    try: f = ImageFont.load_default(15)
    except TypeError: f = ImageFont.load_default()
    for k, i in enumerate(I): x, y = (k % across) * (W + 6), (k // across) * (H + 24); S.paste(i, (x, y + 20)); d.text((x + 6, y + 2), words[k], fill=(235, 235, 235), font=f)
    S.save(out); [os.remove(q) for q in files]; return out

def grey(sc, look='clay'):
    """Plain clay, or only the outline, or the wrong sides in pink. Drawn by Cycles, so that a computer without a screen or a graphics card can do it."""
    import bpy
    m = bpy.data.materials.new(look); m.use_nodes = True; N, L = m.node_tree.nodes, m.node_tree.links; [N.remove(q) for q in list(N)]; o = N.new('ShaderNodeOutputMaterial'); black = N.new('ShaderNodeEmission'); black.inputs[0].default_value = (0, 0, 0, 1)
    if look == 'outline': L.new(black.outputs[0], o.inputs[0])
    else:
        d = N.new('ShaderNodeBsdfPrincipled'); d.inputs['Base Color'].default_value = (.42, .42, .42, 1); d.inputs['Roughness'].default_value = .45
        if look == 'clay': L.new(d.outputs[0], o.inputs[0])
        else: g, x = N.new('ShaderNodeNewGeometry'), N.new('ShaderNodeMixShader'); black.inputs[0].default_value = (1, 0, .4, 1); L.new(g.outputs['Backfacing'], x.inputs[0]); L.new(d.outputs[0], x.inputs[1]); L.new(black.outputs[0], x.inputs[2]); L.new(x.outputs[0], o.inputs[0])
    sc.view_layers[0].material_override = m; sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 20; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 3
    w = bpy.data.worlds.new('grey'); sc.world = w; w.use_nodes = True; q = next(q for q in w.node_tree.nodes if q.type == 'BACKGROUND'); q.inputs[0].default_value = (.80, .82, .86, 1); q.inputs[1].default_value = .75
    if look == 'clay': l = bpy.data.lights.new('key', 'SUN'); l.energy = 2.6; l.angle = .05; k = bpy.data.objects.new('key', l); k.rotation_euler = (math.radians(50), 0, math.radians(-40)); sc.collection.objects.link(k)
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0


# ---------------------------------------------------------------- what each gate looks at
def look_brief(w, B):
    F = []; f = lambda i, s: F.append(dict(id=i, say=s))
    for k in BRIEF:
        if k not in B: f('missing_' + k, f'brief.json has no "{k}"')
    if len([q for q in B.get('makes_it_real', []) if len(q) > 12]) < 5: f('real', 'name five things that make it read as real')
    if len([q for q in B.get('gives_it_away', []) if len(q) > 12]) < 5: f('fake', 'name five things that would give it away as computer-made')
    if len(B.get('sources', [])) < 2 or any(not q.get('url') or not q.get('licence') for q in B.get('sources', [])): f('sources', 'at least two sources of the real thing, each with its address and licence')
    if min((B.get('size_m') or {'x': 0}).values()) <= 0: f('size', 'the real size, in metres')
    if len(B.get('parts', [])) < 3: f('parts', 'list every part of the real thing, as somebody would take it apart')
    names = {q['name'] for q in B.get('parts', [])}
    for q in B.get('parts', []):
        for z in q.get('fixed_to', []):
            if z not in names: f(f'fixed_{q["name"]}', f'{q["name"]} is fixed to {z}, which is no part')
    return dict(faults=F, said=[f'{len(names)} parts, {len(B.get("moves", []))} that move'])

def look_shape(w, B, pictures=True):
    import bpy, numpy as np
    sc, objs = load(w, B); dg = bpy.context.evaluated_depsgraph_get(); lo, hi = box(objs, dg); s = hi - lo; mid = (lo + hi) / 2; F = []; said = []
    for k, a in enumerate('xyz'):
        want = B['size_m'][a]; off = s[k] / want - 1; said.append(f'{a}: {s[k] * 100:.1f} cm, real {want * 100:.1f} cm ({off * 100:+.1f} %)')
        if abs(off) > .03: F.append(dict(id='size_' + a, say=f'{a} is {s[k] * 100:.1f} cm, the real one {want * 100:.1f} cm'))
    if abs(lo[2]) > .0015: F.append(dict(id='floor', say=f'its lowest point is {lo[2] * 1000:.1f} mm from the ground'))
    have = {o.name for o in objs}
    for q in B['parts']:
        if q['name'] not in have: F.append(dict(id='part_' + q['name'], say=f'{q["name"]} ({q["what"]}) is not in the file'))
    if not pictures: return dict(faults=F, said=said)
    d = folder(w, 'shape'); os.makedirs(d, exist_ok=True); grey(sc); big = max(s) * 1.12; r = max(s) * 6; views = [('front', 0, 0), ('right side', 90, 0), ('back', 180, 0), ('from above', 0, 89.9), ('front corner', 35, 20), ('back corner', 215, 20)]; fs = []
    for n, az, up in views: c = camera(sc, around(mid, r, az, up), mid, big * (1.2 if up == 20 else 1)); fs.append(shot(sc, os.path.join(d, n.replace(' ', '_') + '.png'), 560, 560))
    P = [sheet(fs, os.path.join(d, 'look_all_sides.png'), 3, [v[0] for v in views])]
    grey(sc, 'outline'); fs = []
    for n, az, up in views[:2] + views[4:5]: camera(sc, around(mid, r, az, up), mid, big * (1.2 if up == 20 else 1)); fs.append(shot(sc, os.path.join(d, 'o_' + n.replace(' ', '_') + '.png'), 560, 560))
    P.append(sheet(fs, os.path.join(d, 'look_outline_only.png'), 3, ['outline, ' + v[0] for v in views[:2] + views[4:5]])); return dict(faults=F, said=said, pictures=P)

def look_parts(w, B, pictures=True):
    import bpy, numpy as np
    from . import health
    sc, objs = load(w, B); dg = bpy.context.evaluated_depsgraph_get(); obs = [o for o in objs if solid(o)]; F = []; said = []; f = lambda i, s: F.append(dict(id=i.replace(' ', '_'), say=s))
    fixed = {frozenset((q['name'], z)) for q in B['parts'] for z in q.get('fixed_to', [])}; listed = {q['name'] for q in B['parts']}
    for o in obs:
        if o.name not in listed: f('unlisted_' + o.name, f'{o.name} is in the file and not in the brief')
    # the meshes themselves
    for o in obs:
        if o.type != 'MESH': continue
        r = health.check_object(o, dg)
        for k, q in r['faults'].items():
            if q['severity'] == 'error': f(f'{k}_{o.name}', f'{o.name}: {q["count"]} {q["say"]}' + (f', the first at {q["at"][0]}' if q.get('at') else ''))
    # hard edges: real things have none. Every edge sharper than 50 degrees that is longer than 4 mm and drawn sharp
    M = {o.name: mesh(o, dg) for o in obs}
    for o in obs:
        V, T, S = M[o.name]
        if not len(T): f('empty_' + o.name, f'{o.name} has no surface'); continue
        N = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); A = np.linalg.norm(N, axis=1); N /= A[:, None] + 1e-20; E = np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); I = np.tile(np.arange(len(T)), 3); k = np.lexsort((E[:, 1], E[:, 0])); E, I = E[k], I[k]
        same = (E[1:] == E[:-1]).all(1); a, b = I[:-1][same], I[1:][same]; e = E[:-1][same]; ln = np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1); c = (N[a] * N[b]).sum(1); ok = (A[a] > 1e-12) & (A[b] > 1e-12); hard = ok & (c < math.cos(math.radians(50))); total = ln[ok].sum(); h = ln[hard].sum()
        if h > .02 and h > .02 * max(total, 1e-9): f('hard_edges_' + o.name, f'{o.name}: {h * 100:.0f} cm of knife-sharp edge, none of it rounded')
        q = c[ok & (c < math.cos(math.radians(9))) & (c > math.cos(math.radians(50)))]
        if len(q) > 40 and not S.any(): f('facets_' + o.name, f'{o.name}: its flat facets show, the shading is not smooth')
    # what goes through what, and what hangs in the air
    built = {}
    for o in obs:
        wm = Body(o, dg)
        if wm.ok: built[o.name] = wm
    names = sorted(built); touch = {n: set() for n in names}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if box_gap(built[a], built[b]) > .002: continue
            deep, gap, cross = pair(built[a], built[b])
            if cross or deep > 0 or gap < .0006: touch[a].add(b); touch[b].add(a)
            if frozenset((a, b)) in fixed: continue
            if deep > .0004 or cross: f(f'through_{a}_{b}', f'{a} and {b} go {max(deep, .0001) * 1000:.1f} mm through each other, and the brief does not join them')
    for two in fixed:
        a, b = sorted(two)
        if a in touch and b in touch and b not in touch[a]: f(f'loose_{a}_{b}', f'{a} should be fixed to {b}, and there is air between them')
    seen, todo = set(), [min(names, key=lambda n: M[n][0][:, 2].min())] if names else []
    while todo:
        n = todo.pop()
        if n not in seen: seen.add(n); todo += touch[n] - seen
    for n in names:
        if n not in seen: f('floats_' + n, f'{n} touches nothing that stands on the ground: it hangs in the air')
    said.append(f'{len(obs)} objects, {sum(len(M[n][1]) for n in M)} triangles, {sum(len(v) for v in touch.values()) // 2} pairs touch'); P = []
    if pictures:
        d = folder(w, 'parts'); os.makedirs(d, exist_ok=True); lo, hi = box(objs, dg); mid = (lo + hi) / 2; s = hi - lo; grey(sc); fs, ws = [], []; n = 4
        for k in range(n):      # close by, from the ground up, each band from another side
            z = lo[2] + s[2] * (k + .5) / n
            for az in (25 + 40 * k, 205 + 40 * k): to = (mid[0], mid[1], z); camera(sc, around(to, max(s) * 5, az, 16), to, max(s[2] / n * 1.35, max(s[:2]) * .7) if s[2] > max(s[:2]) * .6 else max(s) / 2); fs.append(shot(sc, os.path.join(d, f'c{k}_{az}.png'), 620, 620)); ws.append(f'height {z * 100:.0f} cm, from {az % 360} degrees')
        P.append(sheet(fs, os.path.join(d, 'look_close.png'), 4, ws))
        grey(sc, 'wrong side'); fs = []
        for az, up in ((30, 15), (210, 15), (30, -30)): camera(sc, around(mid, max(s) * 6, az, up), mid, max(s) * 1.1); fs.append(shot(sc, os.path.join(d, f'b{az}_{up}.png'), 560, 560))
        P.append(sheet(fs, os.path.join(d, 'look_wrong_side.png'), 3, ['pink = the back of a surface', 'from behind', 'from below']))
    return dict(faults=F, said=said, pictures=P)

def look_surface(w, B, pictures=True):
    import bpy
    sc, objs = load(w, B); dg = bpy.context.evaluated_depsgraph_get(); lo, hi = box(objs, dg); s = hi - lo; mid = (lo + hi) / 2; F = []; f = lambda i, q: F.append(dict(id=i.replace(' ', '_'), say=q)); mats = {}
    for o in objs:
        if not solid(o): continue
        ms = [q.material for q in o.material_slots if q.material]
        if not ms: f('bare_' + o.name, f'{o.name} has no material')
        for m in ms: mats.setdefault(m.name, (m, []))[1].append(o.name)
    for n, (m, who) in mats.items():
        p = next((q for q in m.node_tree.nodes if q.type == 'BSDF_PRINCIPLED'), None) if m.use_nodes else None
        if not p: continue
        c, r, nm = p.inputs['Base Color'], p.inputs['Roughness'], p.inputs['Normal']; glow = p.inputs['Emission Strength'].default_value > 0 or p.inputs['Emission Strength'].is_linked
        if glow: continue
        if not r.is_linked: f('one_gloss_' + n, f'{n}: one gloss all over ({r.default_value:.2f}). Nothing real is equally shiny everywhere')
        if not c.is_linked and p.inputs['Transmission Weight'].default_value < .5: f('one_colour_' + n, f'{n}: one flat colour all over')
        if not c.is_linked and max(c.default_value[:3]) > .82 and p.inputs['Transmission Weight'].default_value < .5: f('too_white_' + n, f'{n}: lighter than any real surface ({max(c.default_value[:3]):.2f})')
        if not nm.is_linked and p.inputs['Transmission Weight'].default_value < .5: f('too_smooth_' + n, f'{n}: no unevenness at all in the surface')
    if not pictures: return dict(faults=F, said=[f'{len(mats)} materials'])
    d = folder(w, 'surface'); os.makedirs(d, exist_ok=True)
    bpy.ops.mesh.primitive_plane_add(size=max(s) * 40, location=(0, 0, lo[2] - .0002)); g = bpy.context.object; m = bpy.data.materials.new('ground'); m.use_nodes = True; q = next(q for q in m.node_tree.nodes if q.type == 'BSDF_PRINCIPLED'); q.inputs['Base Color'].default_value = (.20, .18, .155, 1); q.inputs['Roughness'].default_value = .8; g.data.materials.append(m)
    wo = bpy.data.worlds.new('sky'); sc.world = wo; wo.use_nodes = True; bg = next(q for q in wo.node_tree.nodes if q.type == 'BACKGROUND'); sun = bpy.data.lights.new('sun', 'SUN'); so = bpy.data.objects.new('sun', sun); sc.collection.objects.link(so)
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 40; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 12; sc.cycles.transmission_bounces = 10; sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'None'
    lights = [('sun from the side', 3.2, (52, 0, 65), (1, .95, .88), (.42, .55, .80), .55, 0), ('open shade', 0, (0, 0, 0), (1, 1, 1), (.62, .70, .82), .9, .3), ('against a low sun', 3.0, (74, 0, 200), (1, .72, .45), (.40, .45, .60), .35, .2), ('nearly dark, its own light', 0, (0, 0, 0), (1, 1, 1), (.20, .28, .45), .06, 1.6)]
    fs, ws = [], []
    for k, (n, e, rot, col, sky, sk, ex) in enumerate(lights):
        sun.energy = e; sun.color = col; sun.angle = .02; so.rotation_euler = [math.radians(q) for q in rot]; bg.inputs[0].default_value = (*sky, 1); bg.inputs[1].default_value = sk; sc.view_settings.exposure = ex
        camera(sc, around(mid, max(s) * 3.4, 30, 14), mid, lens=70 if s[2] >= max(s[:2]) else 60); fs.append(shot(sc, os.path.join(d, f'l{k}.png'), 470, 560)); ws.append(n)
    P = [sheet(fs, os.path.join(d, 'look_four_lights.png'), 4, ws)]; sun.energy = 3.2; sun.color = (1, .95, .88); so.rotation_euler = [math.radians(q) for q in (52, 0, 65)]; bg.inputs[0].default_value = (.42, .55, .80, 1); bg.inputs[1].default_value = .55; sc.view_settings.exposure = 0; fs, ws = [], []
    for k, (h, az) in enumerate(((.15, 20), (.45, -30), (.8, 40))): to = (mid[0], mid[1], lo[2] + s[2] * h); camera(sc, around(to, max(s) * 1.25, az, 12), to, lens=85); fs.append(shot(sc, os.path.join(d, f'n{k}.png'), 620, 560)); ws.append(f'close, height {h * 100:.0f} %')
    P.append(sheet(fs, os.path.join(d, 'look_close.png'), 3, ws)); camera(sc, around(mid, max(s) * 16, 30, 6), mid, lens=70); P.append(shot(sc, os.path.join(d, 'look_far.png'), 640, 420)); return dict(faults=F, said=[f'{len(mats)} materials'], pictures=P)

def look_movement(w, B, pictures=True):
    import bpy, numpy as np
    from mathutils import Matrix, Vector
    sc, objs = load(w, B); by = {o.name: o for o in objs}; F, said, P = [], [], []; dg = bpy.context.evaluated_depsgraph_get(); fixed = {frozenset((q['name'], z)) for q in B['parts'] for z in q.get('fixed_to', [])}; d = folder(w, 'movement'); os.makedirs(d, exist_ok=True)
    if not B['moves']: return dict(faults=[dict(id='still', say='nothing moves. Is that true of the real one?')], said=[], pictures=[])
    rest = {o.name: o.matrix_world.copy() for o in objs}; lo, hi = box(objs, dg); mid = (lo + hi) / 2; s = max(hi - lo)
    if pictures: grey(sc)
    fs, ws = [], []
    for mv in B['moves']:
        go = [mv['part'], *mv.get('with', [])]; lost = [n for n in go if n not in by]
        if lost: F.append(dict(id='gone_' + lost[0], say=f'{lost[0]} is not in the file')); continue
        still = {n: Body(by[n], dg) for n in by if n not in go and solid(by[n])}; still = {n: q for n, q in still.items() if q.ok}; worst = {}; base = {}
        for a in go:
            if solid(by[a]): wa = Body(by[a], dg); base.update({(a, b): pair(wa, still[b])[0] if box_gap(wa, still[b]) < .002 else 0 for b in still})
        for k in range(7):
            v = mv['from'] + (mv['to'] - mv['from']) * k / 6; at, ax = Vector(mv['at']), Vector(mv['axis']).normalized(); X = Matrix.Translation(at) @ Matrix.Rotation(math.radians(v), 4, ax) @ Matrix.Translation(-at) if mv['kind'].startswith('turn') else Matrix.Translation(ax * v)
            for n in go: by[n].matrix_world = X @ rest[n]
            bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
            for a in go:
                if not solid(by[a]): continue
                wa = Body(by[a], dg)
                for b, wb in still.items():
                    if frozenset((a, b)) in fixed or box_gap(wa, wb) > .002: continue
                    z = pair(wa, wb)[0] - base[a, b]
                    if z > .0006 and z > worst.get((a, b), (0,))[0]: worst[a, b] = (z, v)
            if pictures and k in (0, 3, 6): camera(sc, around(mid, s * 6, 35, 15), mid, s * 2.2); fs.append(shot(sc, os.path.join(d, f'm{len(fs)}.png'), 460, 460)); ws.append(f'{mv["part"]} at {v:g}')
        for n in go: by[n].matrix_world = rest[n]
        bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); said.append(f'{mv["part"]}: {mv["kind"]} from {mv["from"]} to {mv["to"]}')
        for (a, b), (z, v) in worst.items(): F.append(dict(id=f'hits_{a}_{b}', say=f'{a} goes {z * 1000:.1f} mm into {b} at {v:g}'))
    if fs: P = [sheet(fs, os.path.join(d, 'look_moving.png'), 3, ws)]
    return dict(faults=F, said=said, pictures=P)

def look_cost(w, B):
    import bpy
    sc, objs = load(w, B); dg = bpy.context.evaluated_depsgraph_get(); n = {o.name: len(mesh(o, dg)[1]) for o in objs if solid(o)}; t = sum(n.values()); lim = B['budget']['triangles']; F = []; mb = sum(i.size[0] * i.size[1] * 4 for i in bpy.data.images if i.size[0]) / 1e6
    if t > lim: F.append(dict(id='triangles', say=f'{t} triangles, the brief allows {lim}. Most: ' + ', '.join(f'{k} {v}' for k, v in sorted(n.items(), key=lambda q: -q[1])[:4])))
    if t: k, v = max(n.items(), key=lambda q: q[1])
    if t and v > .5 * t and v > 50000: F.append(dict(id='heavy_' + k, say=f'{k} alone takes {100 * v // t} % of all triangles'))
    return dict(faults=F, said=[f'{t} triangles of {lim}, {mb:.0f} MB of pictures, file {os.path.getsize(os.path.join(w, "model.blend")) / 1e6:.1f} MB'])

def look_fresh(w, B):
    c, a = os.path.join(w, 'critic.md'), os.path.join(w, 'answers.md'); F = []; q = lambda p: [z for z in open(p).read().splitlines() if z.startswith('- ')] if os.path.exists(p) else []; C, A = q(c), q(a)
    if len(C) < 5: F.append(dict(id='critic', say='critic.md needs at least five faults, found by somebody who did not build it and saw only the pictures and the brief'))
    if len(A) < len(C): F.append(dict(id='answers', say=f'{len(C)} faults and {len(A)} answers in answers.md: say for each what you changed, or why it is right'))
    if os.path.exists(c) and digest(os.path.join(w, 'model.blend')) == (ticket(w, 'cost') or {}).get('model') and len(C) >= 5: F.append(dict(id='same', say='nothing in the model has changed since the critic looked'))
    return dict(faults=F, said=[f'{len(C)} faults found, {len(A)} answered'])

LOOK = dict(brief=look_brief, shape=look_shape, parts=look_parts, surface=look_surface, movement=look_movement, cost=look_cost, fresh=look_fresh)


# ---------------------------------------------------------------- opening and closing
def look(w, g):
    need_before(w, g); B = read_brief(w); rep = LOOK[g](w, B); rep['model'] = digest(os.path.join(w, 'model.blend')); rep['brief'] = digest(os.path.join(w, 'brief.json')); save(w, g, rep); return rep

def answered(w, g):
    p = os.path.join(w, 'notes', g + '.md'); t = open(p).read() if os.path.exists(p) else ''; return t, {m[1] for m in re.finditer(r'^\s*[-*]?\s*ok (\S+?):\s*\S.{9,}', t, re.M)}

def close(w, g):
    need_before(w, g); p = os.path.join(folder(w, g), 'measured.json')
    if not os.path.exists(p): sys.exit(f'look first: gates look {g}')
    rep = json.load(open(p)); t, ok = answered(w, g)
    if g != 'brief' and rep['model'] != digest(os.path.join(w, 'model.blend')): sys.exit('the model has changed since you looked. Look again.')
    if g == 'brief' and rep['brief'] != digest(os.path.join(w, 'brief.json')): sys.exit('the brief has changed since you looked. Look again.')
    left = [f for f in rep['faults'] if f['id'] not in ok]
    if left: print('\n'.join(f'   FAULT {f["id"]}: {f["say"]}' for f in left)); sys.exit(f'"{g}" stays shut: {len(left)} faults are neither mended nor answered')
    if rep.get('pictures') and len([q for q in t.splitlines() if len(q.strip()) > 25 and not re.match(r'\s*[-*]?\s*ok ', q)]) < 3: sys.exit(f'"{g}" stays shut: write in notes/{g}.md what you saw in the pictures, at least three things and where they are')
    json.dump(dict(gate=g, model=rep['model'], faults=rep['faults'], answered=sorted(ok), notes=t), open(os.path.join(folder(w, g), 'ticket.json'), 'w'), indent=1); print(f'"{g}" is passed' + (f'. Next: {GATES[GATES.index(g) + 1]}' if g != GATES[-1] else '. Now: gates finish'))

def finish(w):
    for g in GATES:
        if not ticket(w, g): sys.exit(f'not finished: "{g}" has not been passed')
    B = read_brief(w); bad = 0
    for g in ('shape', 'parts', 'surface', 'movement', 'cost'):
        rep = LOOK[g](w, B) if g == 'cost' else LOOK[g](w, B, False); _, ok = answered(w, g); left = [f for f in rep['faults'] if f['id'] not in ok]; bad += len(left); print(g, 'holds' if not left else ''); [print(f'   FAULT {f["id"]}: {f["say"]}') for f in left]
    json.dump(dict(model=digest(os.path.join(w, 'model.blend')), left=bad), open(os.path.join(w, 'gates', 'finished.json'), 'w')); sys.exit('not finished: mend these' if bad else print('finished: every gate holds on the final file'))

def state(w):
    now = digest(os.path.join(w, 'model.blend'))
    for g in GATES: t = ticket(w, g); print(f'{g:9}', 'passed' + ('' if g == 'brief' or t['model'] == now else ' (the model has changed since)') if t else 'open')

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('do', choices=['look', 'pass', 'state', 'finish']); p.add_argument('gate', nargs='?', choices=GATES); p.add_argument('--work', default='.'); a = p.parse_args(argv)
    if a.do in ('look', 'pass') and not a.gate: p.error('which gate?')
    {'look': lambda: look(a.work, a.gate), 'pass': lambda: close(a.work, a.gate), 'state': lambda: state(a.work), 'finish': lambda: finish(a.work)}[a.do]()

if __name__ == '__main__': main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else None)
