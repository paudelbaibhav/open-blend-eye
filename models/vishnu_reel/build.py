"""Build one clip of the Vishnu reel animatic and snapshot or render it.

  blender -b --factory-startup -P build.py -- --clip 02 --snap 0.5,1.5,3.5 --out DIR
  blender -b --factory-startup -P build.py -- --clip 02 --render --out DIR

Renders are Workbench (grey, flat studio light, object greys, shadows), the
control format for the video model: 480 x 832 (9:16), 24 fps, plus a depth
pass (near white, far black, fixed range per clip so it does not flicker).
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rig  # noqa: E402
import clips  # noqa: E402


def args():
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    o = dict(clip='01', snap=None, render=False, out='/tmp/vr', res=(480, 832), blend=None, depth=True)
    i = 0
    while i < len(a):
        k = a[i]
        if k == '--clip':
            o['clip'] = a[i + 1]; i += 1
        elif k == '--snap':
            o['snap'] = [float(x) for x in a[i + 1].split(',')]; i += 1
        elif k == '--render':
            o['render'] = True
        elif k == '--out':
            o['out'] = a[i + 1]; i += 1
        elif k == '--res':
            w, h = a[i + 1].split('x'); o['res'] = (int(w), int(h)); i += 1
        elif k == '--blend':
            o['blend'] = a[i + 1]; i += 1
        elif k == '--nodepth':
            o['depth'] = False
        i += 1
    return o


def setup_render(s, res, info, out, depth):
    s.render.engine = 'BLENDER_WORKBENCH'
    s.render.resolution_x, s.render.resolution_y = res
    s.render.resolution_percentage = 100
    s.render.film_transparent = False
    s.render.use_motion_blur = False          # control video: sharp key poses
    s.view_settings.view_transform = 'Standard'
    sh = s.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'OBJECT'
    sh.show_shadows = False         # 5x faster on CPU; the depth pass carries the depth
    sh.shadow_intensity = 0.6
    sh.show_cavity = False
    sh.use_world_space_lighting = False   # light from the viewer side: forms read in every shot
    lx, ly = info.get('light', (0.0, 1.0))
    import math
    sh.studiolight_rotate_z = math.atan2(lx, ly)
    s.display.light_direction = (0.35, -0.25, 0.9)
    w = bpy.data.worlds.new('storm')
    w.color = (0.035, 0.037, 0.045)
    s.world = w
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGB'
    vl = s.view_layers[0]
    if depth:
        vl.use_pass_z = True
        s.use_nodes = True
        nt = s.node_tree
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        rl = nt.nodes.new('CompositorNodeRLayers')
        comp = nt.nodes.new('CompositorNodeComposite')
        nt.links.new(rl.outputs['Image'], comp.inputs['Image'])
        mr = nt.nodes.new('CompositorNodeMapRange')
        mr.inputs['From Min'].default_value = info.get('near', 0.0)
        mr.inputs['From Max'].default_value = info['far']
        mr.inputs['To Min'].default_value = 1.0
        mr.inputs['To Max'].default_value = 0.0
        mr.use_clamp = True
        nt.links.new(rl.outputs['Depth'], mr.inputs['Value'])
        fo = nt.nodes.new('CompositorNodeOutputFile')
        fo.base_path = os.path.join(out, 'depth')
        fo.format.file_format = 'PNG'
        fo.format.color_mode = 'BW'
        fo.file_slots[0].path = 'd_'
        nt.links.new(mr.outputs['Value'], fo.inputs[0])


def main():
    o = args()
    s = rig.reset_scene()
    info = clips.CLIPS[o['clip']]()
    s.frame_start = 1
    s.frame_end = rig.fr(info['dur']) - 1          # 5.0 s -> frames 1..120
    ocean = rig.make_ocean(frames=(1, s.frame_end + 1))
    far = rig._mesh_obj('far_sea', 'box', (8000, 8000, 0.1), (0, 0, -0.8), None, 0.5)
    os.makedirs(o['out'], exist_ok=True)
    setup_render(s, o['res'], info, o['out'], o['depth'] and o['render'])
    if o['blend']:
        bpy.ops.wm.save_as_mainfile(filepath=o['blend'])
    if o['snap']:
        for t in o['snap']:
            f = rig.fr(t)
            s.frame_set(f)
            s.render.filepath = os.path.join(o['out'], f"c{o['clip']}_t{t:05.2f}.png")
            bpy.ops.render.render(write_still=True)
    if o['render']:
        s.render.filepath = os.path.join(o['out'], 'grey', 'g_')
        bpy.ops.render.render(animation=True)


main()
