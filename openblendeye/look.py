"""One look at a .blend file: the eye's quick checks in one report.

Runs, on one open file:
  1. what is in it (objects, size, frames, cameras),
  2. model health (openblendeye.health),
  3. the shot check (openblendeye.shot) when the file has a camera and something animated,
and writes one plain-words report, look.txt, with the numbers in look.json. Nothing in the file is
changed and the file is never saved.

The photo checks (outline hints, 360 eye, inside eye, Deep Detail Check) need a photo or a sheet,
so they run from each model's own check script, not from here.

    python -m openblendeye.look --blend file.blend [--out out/look] [--step 4] [--pictures]
"""

import json
import os
import sys
import time

from openblendeye import health, shot


def contents(scene):
    import bpy
    obs = list(scene.objects)
    kinds = {}
    for ob in obs:
        kinds[ob.type.lower()] = kinds.get(ob.type.lower(), 0) + 1
    meshes = [ob for ob in obs if ob.type == "MESH"]
    animated = [ob.name for ob in obs if ob.animation_data and ob.animation_data.action]
    cams = sorted({m.camera.name for m in scene.timeline_markers if m.camera} | ({scene.camera.name} if scene.camera else set()))
    return {"file": bpy.data.filepath, "scene": scene.name, "frames": [scene.frame_start, scene.frame_end],
            "fps": scene.render.fps, "resolution": [scene.render.resolution_x, scene.render.resolution_y],
            "kinds": kinds, "points": sum(len(ob.data.vertices) for ob in meshes),
            "biggest": sorted(((ob.name, len(ob.data.vertices)) for ob in meshes), key=lambda x: -x[1])[:5],
            "animated": animated, "cameras": cams}


def words_contents(c):
    k = ", ".join(f"{v} {n}" for n, v in sorted(c["kinds"].items(), key=lambda kv: -kv[1]))
    lines = [f"{os.path.basename(c['file'])}, scene {c['scene']}: {k}; {c['points']:,} mesh points",
             "  biggest meshes: " + ", ".join(f"{n} ({v:,})" for n, v in c["biggest"])]
    if c["animated"]:
        sec = (c["frames"][1] - c["frames"][0] + 1) / max(1, c["fps"])
        lines.append(f"  animated: {', '.join(c['animated'][:8])}; frames {c['frames'][0]}-{c['frames'][1]} "
                     f"({sec:.1f} s at {c['fps']} fps), {len(c['cameras'])} camera(s)")
    return "\n".join(lines)


def run(scene, out, step=4, pictures=False, log=print):
    t = time.perf_counter()
    rep = {"contents": contents(scene)}
    parts = ["WHAT IS IN IT", words_contents(rep["contents"]), ""]
    rep["health"] = health.check_scene(scene, log=None)
    parts += ["MODEL HEALTH", health.words(rep["health"]), ""]
    if rep["contents"]["cameras"] and rep["contents"]["animated"]:
        rep["shot"] = shot.run(scene, scene.frame_start, scene.frame_end, step, log=None)
        parts += ["SHOTS (every %d frames)" % step, shot.words(rep["shot"]), ""]
        if pictures:
            rep["shot_sheet"] = shot.pictures(scene, rep["shot"], out)
    else:
        parts += ["SHOTS", "  no camera with animation in this file, so no shot check", ""]
    rep["seconds"] = round(time.perf_counter() - t, 1)
    parts.append(f"Whole look: {rep['seconds']} s")
    text = "\n".join(parts)
    if log:
        log(text)
    return rep, text


def main(argv=None):
    import bpy
    argv = sys.argv[1:] if argv is None else argv

    def arg(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default
    bpy.ops.wm.open_mainfile(filepath=arg("--blend"))
    out = arg("--out", os.path.join("out", "look"))
    os.makedirs(out, exist_ok=True)
    rep, text = run(bpy.context.scene, out, int(arg("--step", 4)), "--pictures" in argv)
    json.dump(rep, open(os.path.join(out, "look.json"), "w"), indent=1, default=str)
    open(os.path.join(out, "look.txt"), "w").write(text + "\n")


if __name__ == "__main__":
    main()
