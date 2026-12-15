"""Look dev of both dragons (step 27): skin, horns, eyes, belly and fur on the polished fight.

    OBE_PRINT3D_PATH=/path/to/blender-addons \
    python models/lookdev.py --blend dragon_fight_polished.blend --out OUT_DIR [--no-atlas] [--bake]
    python models/lookdev.py --blend OUT_DIR/dragon_fight_lookdev.blend --out OUT_DIR --bake-only

Opens the polished fight and changes only how the dragons look, never how they move:

1. Fire dragon cleanup with Blender's 3D Print Toolbox (Clean Non-manifold): merges the doubled
   points, drops loose points and the inside face, fixes the flipped edges. The eye's model health
   check runs before and after.
2. Spine UV for the scales on both dragons (addons/obe_dragon_skin/spine_uv.py: u runs along the
   bone chains nose to tail, v round the body, in metres, so scales keep one size) and a packed
   paint atlas "UVMap" (Blender's Minimum Stretch unwrap, conformal where it can't solve).
3. Masks (horn and spike tips, claws, eyes) and the materials from our node groups:
   OBE Dragon Scales (Voronoi scales with cracks), OBE Belly Plates, OBE Creature Eye.
   Fire: red scales with glowing orange cracks, orange belly, brown horns, red-orange wings.
   Storm: blue scales, white-gray belly, gold antlers, light blue whiskers.
4. Storm dragon fur: hair strands (Geometry Nodes on their own object) that ride the rig,
   shaped by Blender's own Essentials hair groups (Hair Curves Noise, Clump, Frizz).
5. Glow: a compositor Bloom (Glare node), since EEVEE 4.2+ has no bloom setting.
6. Optional: bake the fire dragon's colour and glow to 2K images on the paint atlas.

Saves OUT_DIR/dragon_fight_lookdev.blend and lookdev_build.json. Then run
models/lookdev_preview.py for the stills, the sheet comparison and the turntable.
"""

import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "addons"))
sys.path.insert(0, os.path.join(HERE, ".."))


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    import bpy

    from obe_dragon_skin import cleanup, fur, glow, materials, setup

    blend = arg("--blend")
    out = arg("--out", "lookdev")
    os.makedirs(out, exist_ok=True)
    log_lines = []

    def log(*a):
        s = " ".join(str(x) for x in a)
        print(s, flush=True)
        log_lines.append(s)

    t0 = time.time()
    if "--bake-only" in sys.argv:
        from obe_dragon_skin import bake

        bpy.ops.wm.open_mainfile(filepath=blend)
        fire = bpy.data.objects["Fire_Dragon"]
        for o in bpy.data.objects:
            if o.type == "MESH" and o.animation_data:
                o.animation_data_clear()
        bpy.data.objects["Fire_Rig"].data.pose_position = "REST"
        fire.hide_render = False
        paths = bake.bake(fire, os.path.join(out, "baked"), kinds=("DIFFUSE", "EMIT"), size=2048, log=log)
        with open(os.path.join(out, "lookdev_bake.json"), "w") as f:
            json.dump({"bake": paths, "seconds": round(time.time() - t0, 1)}, f, indent=1)
        return
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    report = {"source": os.path.basename(blend)}

    fire, storm = bpy.data.objects["Fire_Dragon"], bpy.data.objects["Storm_Dragon"]
    fire_rig, storm_rig = bpy.data.objects["Fire_Rig"], bpy.data.objects["Storm_Rig"]

    log("1. fire dragon cleanup (3D Print Toolbox)")
    report["cleanup"] = cleanup.clean(fire, log=log)

    for ob, arm, preset in ((fire, fire_rig, materials.FIRE), (storm, storm_rig, materials.STORM)):
        log(f"2-3. {ob.name}: spine UV, atlas, masks, materials")
        stats, mats = setup.dress(ob, arm, preset, atlas="--no-atlas" not in sys.argv, log=log)
        report[ob.name] = stats
        if preset.get("fur_parts"):
            log(f"4. {ob.name}: fur strands")
            fob = fur.add_fur(ob, arm, preset["fur_parts"], mats["fur_strands"])
            dg = bpy.context.evaluated_depsgraph_get()
            g = fob.evaluated_get(dg).evaluated_geometry()
            report["fur"] = {"object": fob.name, "strands": len(g.curves.curves) if g.curves else 0}
            log(f"  {report['fur']}")

    log("5. glow (compositor bloom)")
    glow.add_bloom(sc)
    report["glow"] = "Glare node, Bloom, threshold 1.0"

    path = os.path.join(out, "dragon_fight_lookdev.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    log(f"saved {path}")
    write_report(out, report, log_lines, t0)  # written now too, so a failed bake keeps the build's report

    if "--bake" in sys.argv:
        from obe_dragon_skin import bake

        log("6. bake fire dragon colour and glow")
        for o in bpy.data.objects:
            if o.type == "MESH" and o.animation_data:
                o.animation_data_clear()  # the saved file keeps its animation; this is a bake copy
        fire_rig.data.pose_position = "REST"
        fire.hide_render = False  # its keyed visibility was cleared with the animation; bake needs it on
        report["bake"] = bake.bake(fire, os.path.join(out, "baked"), kinds=("DIFFUSE", "EMIT"), size=2048,
                                   log=log)

    write_report(out, report, log_lines, t0)


def write_report(out, report, log_lines, t0):
    report["seconds"] = round(time.time() - t0, 1)
    with open(os.path.join(out, "lookdev_build.json"), "w") as f:
        json.dump(report, f, indent=1, default=str)
    with open(os.path.join(out, "lookdev_build.txt"), "w") as f:
        f.write("\n".join(log_lines) + "\n")


if __name__ == "__main__":
    main()
