"""The studio: the same table, light, cameras and renderer for every lantern.
  python final.py lantern.blend OUT_PREFIX [--quick]
Writes OUT_PREFIX_whole.png and OUT_PREFIX_close.png. --quick is small and rough, for looking while you work.
The .blend must hold a collection called LANTERN: metres, standing on z = 0, middle at x = y = 0, front towards -Y."""
import sys, math, bpy
from mathutils import Vector
src, out, quick = sys.argv[1], sys.argv[2], '--quick' in sys.argv
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
with bpy.data.libraries.load(src, link=False) as (a, b):
    if 'LANTERN' not in a.collections: sys.exit('no collection called LANTERN in ' + src)
    b.collections = ['LANTERN']
col = b.collections[0]; sc.collection.children.link(col); bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get(); lo, hi = Vector((9, 9, 9)), Vector((-9, -9, -9))
for o in list(col.all_objects):
    if o.type == 'CAMERA' or o.hide_render: continue
    if o.type in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}:
        e = o.evaluated_get(dg); me = e.to_mesh()
        for v in me.vertices:
            p = e.matrix_world @ v.co
            for k in range(3): lo[k] = min(lo[k], p[k]); hi[k] = max(hi[k], p[k])
        e.to_mesh_clear()
size = hi - lo; mid = (lo + hi) / 2; print('size (m):', [round(q, 4) for q in size], 'lowest point:', round(lo.z, 4))
def nodes(name):
    m = bpy.data.materials.new(name); m.use_nodes = True; t = m.node_tree; return m, t.nodes, t.links, next(n for n in t.nodes if n.type == 'BSDF_PRINCIPLED')
# the table: old planks
m, N, L, P = nodes('studio_table'); co = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1.6, 22, 22); L.new(co.outputs['Object'], mp.inputs['Vector'])
no = N.new('ShaderNodeTexNoise'); no.inputs['Scale'].default_value = 3.2; no.inputs['Detail'].default_value = 9; no.inputs['Distortion'].default_value = .6; L.new(mp.outputs['Vector'], no.inputs['Vector'])
r = N.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position = .32; r.color_ramp.elements[0].color = (.055, .030, .016, 1); r.color_ramp.elements[1].position = .72; r.color_ramp.elements[1].color = (.215, .130, .072, 1); L.new(no.outputs['Fac'], r.inputs['Fac']); L.new(r.outputs['Color'], P.inputs['Base Color'])
q = N.new('ShaderNodeMapRange'); q.inputs['To Min'].default_value = .42; q.inputs['To Max'].default_value = .72; L.new(no.outputs['Fac'], q.inputs['Value']); L.new(q.outputs['Result'], P.inputs['Roughness'])
bu = N.new('ShaderNodeBump'); bu.inputs['Strength'].default_value = .35; bu.inputs['Distance'].default_value = .001; L.new(no.outputs['Fac'], bu.inputs['Height']); L.new(bu.outputs['Normal'], P.inputs['Normal'])
for k in range(-4, 9):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(.02 * (k % 3), k * .142 - .05, -.02 - .0004 * (k % 2))); o = bpy.context.object; o.scale = (2.4, .1400, .04); o.name = f'plank{k}'
    b_ = o.modifiers.new('b', 'BEVEL'); b_.width = .0025; b_.segments = 3; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True); o.data.materials.append(m)
    o.data.transform(__import__('mathutils').Matrix.Translation((k * .73, 0, 0))); o.location.x -= k * .73
# the wall behind: old plaster
m, N, L, P = nodes('studio_wall'); no = N.new('ShaderNodeTexNoise'); no.inputs['Scale'].default_value = 2.4; no.inputs['Detail'].default_value = 8; r = N.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].color = (.115, .105, .092, 1); r.color_ramp.elements[1].color = (.255, .232, .200, 1); L.new(no.outputs['Fac'], r.inputs['Fac']); L.new(r.outputs['Color'], P.inputs['Base Color']); P.inputs['Roughness'].default_value = .9
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 1.35, 1), rotation=(math.pi / 2, 0, 0)); bpy.context.object.data.materials.append(m)
# the light: an evening window on the left, a weak cool room
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND'); bg.inputs[0].default_value = (.30, .38, .52, 1); bg.inputs[1].default_value = .16
def area(at, to, w_, h_, power, colour):
    l = bpy.data.lights.new('area', 'AREA'); l.shape = 'RECTANGLE'; l.size, l.size_y = w_, h_; l.energy = power; l.color = colour; o = bpy.data.objects.new('area', l); o.location = at; o.rotation_euler = (Vector(to) - Vector(at)).to_track_quat('-Z', 'Y').to_euler(); sc.collection.objects.link(o)
area((-1.5, -.55, .95), (0, 0, .14), .75, 1.0, 22, (.86, .92, 1.0)); area((1.6, .75, 1.2), (0, 0, .15), .35, .8, 5, (1.0, .80, .58))
# camera and picture
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 24 if quick else 128; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 14; sc.cycles.transmission_bounces = 12; sc.cycles.transparent_max_bounces = 16; sc.cycles.seed = 3
sc.render.resolution_x, sc.render.resolution_y = (400, 500) if quick else (1080, 1350); sc.render.image_settings.file_format = 'PNG'
sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.view_settings.exposure = .5
def shoot(tag, target, width, height, lens, az, up):
    c = bpy.data.cameras.new(tag); c.lens = lens; c.sensor_fit = 'VERTICAL'; c.sensor_height = 30; o = bpy.data.objects.new(tag, c); sc.collection.objects.link(o)
    need = max(height, width * 1.25); d = need * lens / 30; a, e = math.radians(az), math.radians(up); o.location = Vector(target) + d * Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    o.rotation_euler = (Vector(target) - o.location).to_track_quat('-Z', 'Y').to_euler(); c.dof.use_dof = True; c.dof.focus_distance = d - min(size.x, size.y) * .3; c.dof.aperture_fstop = 8; c.clip_start = .01
    sc.camera = o; sc.render.filepath = f'{out}_{tag}.png'; bpy.ops.render.render(write_still=True); print('wrote', sc.render.filepath)
wide = math.hypot(size.x, size.y)
shoot('whole', (0, 0, mid.z), wide * 1.25, size.z * 1.22, 85, 28, 9)
shoot('close', (0, 0, lo.z + size.z * .40), wide * .62, size.z * .50, 100, -32, 14)
