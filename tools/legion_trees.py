"""Run inside Blender on a machine with MTree: grow the pine trees and save a preview."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bpy
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
from openblendeye import trees_v2
out = sys.argv[sys.argv.index("--") + 1]
t = time.time()
args = sys.argv[sys.argv.index("--") + 2:]
seeds = tuple(int(x) for x in args[0].split(",")) if args else (11,)
dens = float(args[1]) if len(args) > 1 else 60.0
def log(m):
    print(m, flush=True)
    open(os.path.join(out, "progress.txt"), "a").write(m + "\n")
rep = trees_v2.generate(os.path.join(out, "mtree_pines.obj"), seeds=seeds, density=dens, log=log)
json.dump({"report": rep, "seconds": round(time.time() - t, 1)}, open(os.path.join(out, "mtree_report.json"), "w"), indent=1)
# quick look: the trees in a row against a grey sky
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 16
sc.render.resolution_x, sc.render.resolution_y = 1200, 500
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.6, 0.7, 0.85, 1)
bpy.ops.object.light_add(type="SUN", rotation=(0.9, 0.2, 0.6)); bpy.context.object.data.energy = 4
bpy.ops.object.camera_add(location=(22, -70, 9), rotation=(1.5, 0, 0)); sc.camera = bpy.context.object
sc.camera.data.lens = 40
sc.render.filepath = os.path.join(out, "mtree_preview.png")
bpy.ops.render.render(write_still=True)
