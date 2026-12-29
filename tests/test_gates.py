"""The gates against faults planted on purpose: a small stool with a lid that turns. The clean one passes; every planted fault is named.
    python tests/test_gates.py"""
import json, math, os, subprocess, sys, tempfile, contextlib, io
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import bpy
from openblendeye import gates

BRIEF = {'what': 'a small round stool with a lid', 'collection': 'STOOL', 'size_m': {'x': .30, 'y': .30, 'z': .43}, 'size_source': 'made up for the test',
         'sources': [{'what': 'a', 'url': 'x', 'licence': 'own'}, {'what': 'b', 'url': 'y', 'licence': 'own'}],
         'makes_it_real': ['a thing that makes it real'] * 5, 'gives_it_away': ['a thing that gives it away'] * 5,
         'parts': [{'name': 'body', 'what': 'the drum', 'fixed_to': []}, {'name': 'lid', 'what': 'the lid', 'fixed_to': ['hinge']}, {'name': 'hinge', 'what': 'the hinge', 'fixed_to': ['body']}],
         'moves': [{'part': 'lid', 'with': [], 'kind': 'turn', 'at': [0, .152, .4025], 'axis': [1, 0, 0], 'from': 0, 'to': -80}], 'used': 'in a room', 'budget': {'triangles': 60000}}

def mat(name, flat=False):
    m = bpy.data.materials.new(name); m.use_nodes = True; N, L = m.node_tree.nodes, m.node_tree.links; p = next(n for n in N if n.type == 'BSDF_PRINCIPLED')
    if not flat:
        n = N.new('ShaderNodeTexNoise'); r = N.new('ShaderNodeValToRGB'); b = N.new('ShaderNodeBump'); L.new(n.outputs['Fac'], r.inputs['Fac']); L.new(r.outputs['Color'], p.inputs['Base Color']); L.new(n.outputs['Fac'], p.inputs['Roughness']); L.new(n.outputs['Fac'], b.inputs['Height']); L.new(b.outputs['Normal'], p.inputs['Normal'])
    return m

def build(path, fault=None):
    bpy.ops.wm.read_factory_settings(use_empty=True); c = bpy.data.collections.new('STOOL'); bpy.context.scene.collection.children.link(c)
    def drum(name, r, h, z, seg=64, bevel=True, y=0., m=None):
        bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, location=(0, y, z), vertices=seg); o = bpy.context.object; o.name = name; bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        if bevel: b = o.modifiers.new('b', 'BEVEL'); b.width = .003; b.segments = 4; b.limit_method = 'ANGLE'
        bpy.ops.object.shade_smooth(); o.data.materials.append(m or mat(name, fault == 'flat paint')); [q.objects.unlink(o) for q in o.users_collection]; c.objects.link(o); return o
    up = {'in the air': .02}.get(fault, 0)
    body = drum('body', .15 if fault != 'too wide' else .17, .40, .20 + up, bevel=fault != 'knife edges')
    if fault != 'part forgotten': drum('lid', .149, .0265, .4168 + up + (.02 if fault == 'lid floats' else 0) - (.01 if fault == 'lid sunk in' else 0))
    h = drum('hinge', .004, .02, .402 + up, y=.1515)
    if fault == 'too heavy': q = body.modifiers.new('s', 'SUBSURF'); q.levels = q.render_levels = 4
    if fault == 'inside out': body.data.flip_normals()
    if fault == 'hole':
        import bmesh; b = bmesh.new(); b.from_mesh(body.data); b.faces.ensure_lookup_table(); bmesh.ops.delete(b, geom=[b.faces[5]], context='FACES_ONLY'); b.to_mesh(body.data); b.free()
    if fault == 'stranger': drum('extra', .02, .02, .01, y=-.3)
    if fault == 'lid hits': o = drum('post', .006, .30, .30, y=.10)
    bpy.ops.wm.save_as_mainfile(filepath=path)

CASES = [(None, None, None), ('too wide', 'shape', 'size_x'), ('in the air', 'shape', 'floor'), ('part forgotten', 'shape', 'part_lid'), ('knife edges', 'parts', 'hard_edges_body'), ('inside out', 'parts', 'inside_out_body'),
         ('hole', 'parts', 'open_edges_body'), ('lid floats', 'parts', 'floats_lid'), ('lid sunk in', 'parts', 'through_body_lid'), ('stranger', 'parts', 'unlisted_extra'), ('flat paint', 'surface', 'one_gloss_body'), ('too heavy', 'cost', 'triangles')]
bad = 0
def say(ok, t):
    global bad
    bad += not ok; print(('PASS ' if ok else 'FAIL ') + t, flush=True)

with tempfile.TemporaryDirectory() as W:
    json.dump(BRIEF, open(W + '/brief.json', 'w'))
    def quiet(f, *a, **k):
        with contextlib.redirect_stdout(io.StringIO()): return f(*a, **k)
    for fault, gate, want in CASES:
        quiet(build, W + '/model.blend', fault)
        if fault is None:
            for g in ('shape', 'parts', 'surface', 'movement', 'cost'):
                r = quiet(gates.LOOK[g], W, BRIEF, *(() if g == 'cost' else (False,))); say(not r['faults'], f'the clean stool, {g}: ' + (', '.join(f['say'] for f in r['faults']) or 'nothing found'))
        else:
            r = quiet(gates.LOOK[gate], W, BRIEF, *(() if gate == 'cost' else (False,))); say(any(f['id'] == want for f in r['faults']), f'{fault}: found at the gate "{gate}"' + ('' if any(f['id'] == want for f in r['faults']) else f' NOT, only {[f["id"] for f in r["faults"]]}'))
    # a post through the lid's way: listed in the brief, so only the movement can find it
    B = json.loads(json.dumps(BRIEF)); B['moves'][0].update({'from': 0, 'to': 80}); quiet(build, W + '/model.blend'); r = quiet(gates.LOOK['movement'], W, B, False); say(any(f['id'].startswith('hits_lid') for f in r['faults']), 'the lid turned the wrong way, into the drum: found at the gate "movement"')
    # the door itself
    run = lambda *a: subprocess.run([sys.executable, '-m', 'openblendeye.gates', *a, '--work', W], cwd=ROOT, capture_output=True, text=True)
    say(run('look', 'shape').returncode != 0, 'a gate cannot be opened before the one in front of it')
    run('look', 'brief'); say(run('pass', 'brief').returncode == 0, 'a full brief passes'); run('look', 'shape'); say(run('pass', 'shape').returncode != 0, 'a gate stays shut without notes of what was seen')
    os.makedirs(W + '/notes'); open(W + '/notes/shape.md', 'w').write('- the lid overhangs nothing, all round it is flush\n- from above it is a clean circle, no flat spots\n- the hinge shows as a small bump at the back\n'); say(run('pass', 'shape').returncode == 0, 'with notes it opens')
    quiet(build, W + '/model.blend', 'too wide'); run('look', 'parts'); say(run('finish').returncode != 0, 'the work is not finished while gates are open')
print('all good' if not bad else f'{bad} failed'); sys.exit(1 if bad else 0)
