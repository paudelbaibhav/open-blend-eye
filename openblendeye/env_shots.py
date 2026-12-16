"""Render the storyboard shots of an environment build as stills, with both dragons placed, and run
the environment eye on each (build log step 45).

The dragons are the locked models, not yet rigged to the fight: each is placed where its fight rig
stands at that frame, turned the way the rig faces (fire: its Root bone; storm: head bone S00 on the
spine from S27). A plan may pitch a dragon for a shot (the fall).

    python -m openblendeye.env_shots --plan plans/env_dragon_peak.json --blend env.blend --out DIR \
        [--shots s01_wide,s03_storm_hovers] [--size 960] [--samples 48] [--save shots.blend]
"""

import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from openblendeye.environment import place  # noqa: E402
from openblendeye.env_eye import judge_shot, notes  # noqa: E402

FIRE_HEAD = None                 # fire: origin (feet) goes to the rig's Root
STORM_HEAD = (0.0, -3.03, 2.95)  # storm: its eyes go to the rig's head bone


def children(root):
    return [o for o in bpy.data.objects if o.parent == root]


def rig_pose(rig, a, b):
    M = rig.matrix_world
    return M @ rig.pose.bones[a].head, M @ rig.pose.bones[b].head


def place_dragons(sc, shot):
    fire, storm = sc.objects["Dragon_Fire"], sc.objects["Dragon_Storm"]
    fr, sr = sc.objects["Fire_Rig"], sc.objects["Storm_Rig"]
    root, head = rig_pose(fr, "Root", "Head")
    if shot.get("fire") == "ledge":
        root, head = Vector((0, 0, 30)), Vector((0, -1.1, 32.6))
    look = root + Vector((head.x - root.x, head.y - root.y, 0)).normalized() * 10
    place(fire, root, FIRE_HEAD, look, pitch=shot.get("fire_pitch", 0.0))
    sh, st = rig_pose(sr, "S00", "S27")
    look = sh + Vector((sh.x - st.x, sh.y - st.y, 0)).normalized() * 10
    place(storm, sh, STORM_HEAD, look, pitch=shot.get("storm_pitch", 0.0))


def local_points(root, n=3000):
    """Vertex samples of a placed dragon in its root's own space, to test framing without rendering."""
    dg = bpy.context.evaluated_depsgraph_get()
    from openblendeye.env_eye import points
    P = points(children(root), dg, n)
    Mi = np.array(root.matrix_world.inverted())
    return P @ Mi[:3, :3].T + Mi[:3, 3]


def shot_window(sc, shot):
    """The frames a shot's camera is cut to, from the fight file's timeline markers."""
    ms = sorted(sc.timeline_markers, key=lambda m: m.frame)
    for i, m in enumerate(ms):
        if m.camera and m.camera.name == shot["camera"]:
            end = ms[i + 1].frame - 1 if i + 1 < len(ms) else sc.frame_end
            return m.frame, end
    return shot["frame"], shot["frame"]


def pick_frame(sc, shot, eye, local):
    """Inside the shot's cut, the frame where the dragons the shot is about sit best in frame
    (on screen, not cut, a height that suits the kind of shot); ties go to the storyboard's frame."""
    from openblendeye.env_eye import project, framing
    a, b = shot_window(sc, shot)
    if shot.get("frame_fixed"):
        return shot["frame"], None
    best = None
    cam = sc.objects[shot["camera"]]
    for f in range(a, b + 1, 2):
        sc.frame_set(f)
        place_dragons(sc, shot)
        bpy.context.view_layer.update()
        sc_ = []
        for nm in shot["dragons"]:
            root = sc.objects["Dragon_Fire" if nm == "fire" else "Dragon_Storm"]
            M = np.array(root.matrix_world)
            P = local[nm] @ M[:3, :3].T + M[:3, 3]
            scr, fr = project(sc, cam, P)
            sc_.append(framing(scr, fr, shot["kind"], eye["dragon_height"])["score"])
        val = min(sc_) + 0.3 * float(np.mean(sc_)) - 0.02 * abs(f - shot["frame"])
        if best is None or val > best[0]:
            best = (val, f)
    return best[1], (a, b)


def contact(paths, labels, out, cols=2, w=960):
    ims = [Image.open(p).convert("RGB") for p in paths]
    h = int(ims[0].height * w / ims[0].width)
    rows = math.ceil(len(ims) / cols)
    S = Image.new("RGB", (cols * w, rows * (h + 28)), (18, 18, 22))
    d = ImageDraw.Draw(S)
    for i, (im, lb) in enumerate(zip(ims, labels)):
        x, y = (i % cols) * w, (i // cols) * (h + 28)
        S.paste(im.resize((w, h)), (x, y + 28))
        d.text((x + 8, y + 7), lb, fill=(235, 235, 235))
    S.save(out)


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]

    def arg(k, d=None):
        return a[a.index(k) + 1] if k in a else d

    plan = json.load(open(arg("--plan")))
    out = arg("--out")
    os.makedirs(out, exist_ok=True)
    size, samples = int(arg("--size", 960)), int(arg("--samples", 48))
    want = arg("--shots")
    shots = [s for s in plan["shots"] if not want or s["name"] in want.split(",")]

    bpy.ops.wm.open_mainfile(filepath=arg("--blend"))
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    c = sc.cycles
    c.device = "CPU"
    c.samples = samples
    c.use_adaptive_sampling = True
    c.use_denoising = True
    c.max_bounces = 6
    c.transparent_max_bounces = 24
    c.volume_bounces = 1
    sc.render.resolution_x, sc.render.resolution_y = size, int(size * 9 / 16)
    sc.render.resolution_percentage = 100
    sc.render.use_persistent_data = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = plan["environment"].get("exposure", 0.0)
    sc.render.image_settings.file_format = "PNG"

    dragons = {"fire": children(sc.objects["Dragon_Fire"]), "storm": children(sc.objects["Dragon_Storm"])}
    rocks = [o for o in sc.objects if o.name.startswith(("Env_Peak", "Env_SisterSpire"))]
    reports, paths, labels = [], [], []
    local = {"fire": local_points(sc.objects["Dragon_Fire"]), "storm": local_points(sc.objects["Dragon_Storm"])}
    for shot in shots:
        f, win = pick_frame(sc, shot, plan["eye"], local)
        shot = dict(shot, frame=f)
        print("FRAME", shot["name"], f, win, flush=True)
        sc.frame_set(f)
        sc.camera = sc.objects[shot["camera"]]
        sc.view_settings.exposure = shot.get("exposure", plan["environment"].get("exposure", 0.0))
        place_dragons(sc, shot)
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        path = os.path.join(out, shot["name"] + ".png")
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        rep = judge_shot(sc, bpy.context.evaluated_depsgraph_get(), sc.camera, path, dragons,
                         [o for o in rocks if o.name == "Env_Peak"], shot, plan["eye"])
        rep["notes"] = notes(rep)
        reports.append(rep)
        paths.append(path)
        labels.append(f"{shot['name']}  beat {shot['beat']}  frame {shot['frame']}  eye {rep['score']}")
        print("EYE", shot["name"], rep["score"], rep["notes"], flush=True)
    total = round(float(np.mean([r["score"] for r in reports])), 1)
    json.dump({"score": total, "shots": reports}, open(os.path.join(out, "env_eye.json"), "w"), indent=1)
    if len(paths) > 1:
        contact(paths, labels, os.path.join(out, "contact_sheet.png"))
    print("SET SCORE", total, flush=True)
    if arg("--save"):
        bpy.ops.wm.save_as_mainfile(filepath=arg("--save"), compress=True)


if __name__ == "__main__":
    main()
