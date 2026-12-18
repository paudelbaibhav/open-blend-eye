"""Run inside Blender on a machine with Sapling Tree Gen: grow conifers from Sapling's presets,
join each into one mesh (bark + needles), export them as one OBJ and save a side-by-side preview.

blender -b --python tools/legion_sapling.py -- <out_dir> <preset[:seed],...> [leaf_factor]
"""
import sys, os, json, time, ast
import bpy

out = sys.argv[sys.argv.index("--") + 1]
args = sys.argv[sys.argv.index("--") + 2:]
specs = args[0].split(",") if args else ["douglas_fir:1", "balsam_fir:2", "monterey_pine:3"]
leaf_k = float(args[1]) if len(args) > 1 else 1.0
os.makedirs(out, exist_ok=True)


def log(m):
    print(m, flush=True)
    open(os.path.join(out, "progress.txt"), "a").write(m + "\n")


for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
import addon_utils
addon_utils.enable("bl_ext.blender_org.sapling_tree_gen", default_set=True)
import importlib
pkg = importlib.import_module("bl_ext.blender_org.sapling_tree_gen")
pdir = os.path.join(os.path.dirname(pkg.__file__), "presets")


def mat(name, col, rough, sss=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = col
    b.inputs["Roughness"].default_value = rough
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
    return m


bark = mat("OBE_Sapling_Bark", (0.11, 0.075, 0.055, 1), 0.85)
needles = mat("OBE_Sapling_Needles", (0.035, 0.075, 0.03, 1), 0.6, 0.15)

made, rep = [], []
x = 0.0
for spec in specs:
    name, _, sd = spec.partition(":")
    t = time.time()
    src = open(os.path.join(pdir, name + ".py")).read()
    d = ast.literal_eval(src[src.index("{"):src.rindex("}") + 1])
    d["seed"] = int(sd or 0)
    d["leaves"] = max(1, int(d.get("leaves", 20) * leaf_k))
    d["showLeaves"] = True
    d["makeMesh"] = False
    d["useRig"] = False
    d["windAnim"] = False
    d["do_update"] = True
    before = set(bpy.data.objects)
    bad = []
    try:
        bpy.ops.curve.tree_add(**d)
    except TypeError as e:
        # a key the operator does not know: drop it and say which
        msg = str(e)
        bad.append(msg)
        keys = [k for k in d if k in msg]
        for k in keys:
            d.pop(k)
        bpy.ops.curve.tree_add(**d)
    new = [o for o in bpy.data.objects if o not in before]
    log(f"{name} seed {sd}: {len(new)} objects {[(o.name, o.type) for o in new]} {time.time()-t:.1f}s {bad}")
    # convert curves to mesh, give materials, join
    parts = []
    for o in new:
        if o.type not in {"CURVE", "MESH"}:
            continue
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        is_leaf = o.type == "MESH" and ("eaf" in o.name or "eaves" in o.name or len(o.data.polygons) and o.parent is not None)
        if o.type == "CURVE":
            bpy.ops.object.convert(target="MESH")
            o = bpy.context.view_layer.objects.active
        o.data.materials.clear()
        o.data.materials.append(needles if is_leaf else bark)
        parts.append((o, is_leaf))
    meshes = [o for o, _ in parts]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.join()
    tree = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    for o in list(bpy.data.objects):
        if o in new and o != tree and o.name in bpy.data.objects:
            bpy.data.objects.remove(o)
    tree.name = f"Sapling_{name}_{sd}"
    dims = list(tree.dimensions)
    tree.location = (x, 0, 0)
    x += max(dims[0], dims[1]) * 0.8 + 4
    nb = sum(1 for p in tree.data.polygons if tree.data.materials[p.material_index] == bark)
    rep.append({"tree": tree.name, "faces": len(tree.data.polygons), "bark_faces": nb,
                "size": [round(v, 1) for v in dims], "s": round(time.time() - t, 1)})
    log(f"done {rep[-1]}")
    made.append(tree)

bpy.ops.object.select_all(action="DESELECT")
for o in made:
    o.select_set(True)
bpy.ops.wm.obj_export(filepath=os.path.join(out, "sapling_conifers.obj"), export_selected_objects=True,
                      forward_axis="Y", up_axis="Z", export_materials=True, apply_modifiers=True)
json.dump(rep, open(os.path.join(out, "sapling_report.json"), "w"), indent=1)

# quick look in low sun against a warm sky, one row
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 24
try:
    sc.cycles.device = "GPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for dv in prefs.devices:
        dv.use = True
except Exception as e:
    log(f"gpu {e}")
sc.render.resolution_x, sc.render.resolution_y = 1400, 600
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.68, 0.6, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.8
bpy.ops.object.light_add(type="SUN", rotation=(1.25, 0.0, 0.9)); bpy.context.object.data.energy = 3.5
bpy.context.object.data.color = (1.0, 0.8, 0.6)
H = max(o.dimensions.z for o in made)
cx = (made[0].location.x + made[-1].location.x) / 2
bpy.ops.object.camera_add(location=(cx, -H * 2.6, H * 0.45), rotation=(1.5708, 0, 0)); sc.camera = bpy.context.object
sc.camera.data.lens = 35
sc.render.filepath = os.path.join(out, "sapling_preview.png")
bpy.ops.render.render(write_still=True)
log("preview saved")
