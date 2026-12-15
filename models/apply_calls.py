"""Apply a list of hand calls to a .blend in background Blender and save the result (build log
step 31): the same tools the hand server runs (addons/obe_hand/tools.py), in one process, so the
form loop can try several amounts of a move side by side.

    python models/apply_calls.py --blend in.blend --calls calls.json --out out.blend
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "addons"))


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    import bpy

    from obe_hand import tools

    bpy.ops.wm.open_mainfile(filepath=arg("--blend"), load_ui=False)
    log = []
    for c in json.load(open(arg("--calls"))):
        log.append({"type": c["type"], "result": tools.call(c["type"], c.get("params"))})
    tools.call("rest_pose", {"armature": "Fire_Rig", "rest": False})
    tools.save(arg("--out"))
    print("APPLIED", json.dumps(log)[:2000])


if __name__ == "__main__":
    main()
