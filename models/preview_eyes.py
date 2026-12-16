"""Check the moving preview (step 46): the environment eye on the rendered frame of each storyboard
shot, a contact sheet of those frames, and the frames joined into a video.

    python models/preview_eyes.py --blend dragon_fight_preview.blend --frames DIR --out DIR
        [--plan plans/env_dragon_peak.json] [--fps 24]
Frames are DIR/f_0001.png ... as rendered by Blender's animation output.
"""

import json
import os
import subprocess
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from openblendeye.env_eye import judge_shot, notes  # noqa: E402
from openblendeye.env_shots import contact  # noqa: E402


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]

    def arg(k, d=None):
        return a[a.index(k) + 1] if k in a else d

    plan = json.load(open(arg("--plan", os.path.join(ROOT, "plans/env_dragon_peak.json"))))
    fdir, out = arg("--frames"), arg("--out")
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=arg("--blend"))
    sc = bpy.context.scene
    dragons = {k: [o for o in sc.objects if o.parent and o.parent.name == r and o.type == "MESH"]
               for k, r in (("fire", "Fire_Rig"), ("storm", "Storm_Rig"))}
    rocks = [o for o in sc.objects if o.name == "Env_Peak"]
    reps, paths, labels = [], [], []
    for shot in plan["shots"]:
        f = shot["frame"]
        img = os.path.join(fdir, f"f_{f:04d}.png")
        sc.frame_set(f)
        rep = judge_shot(sc, bpy.context.evaluated_depsgraph_get(), sc.camera, img, dragons, rocks, shot, plan["eye"])
        rep["frame"] = f
        rep["notes"] = notes(rep)
        reps.append(rep)
        paths.append(img)
        labels.append(f"{shot['name']}  frame {f}  eye {rep['score']}")
        print("EYE", shot["name"], f, rep["score"], rep["notes"], flush=True)
    total = round(float(np.mean([r["score"] for r in reps])), 1)
    json.dump({"score": total, "shots": reps}, open(os.path.join(out, "preview_eye.json"), "w"), indent=1)
    contact(paths, labels, os.path.join(out, "contact_sheet.png"))
    print("PREVIEW SCORE", total, flush=True)
    fps = arg("--fps", "24")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", fps, "-i", os.path.join(fdir, "f_%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
                    os.path.join(out, "dragon_fight_preview.mp4")], check=True)
    print("video", os.path.join(out, "dragon_fight_preview.mp4"))


if __name__ == "__main__":
    main()
