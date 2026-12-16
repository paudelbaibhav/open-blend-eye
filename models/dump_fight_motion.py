"""Save the Dec 13 fight's bone motion as plain arrays, so it can be moved onto new rigs (step 46).

For each rig it keeps the bone names, parents, rest matrices and lengths, and every bone's world
matrix on every frame (with the old IK solved), plus the rig object's matrix per frame.

    python models/dump_fight_motion.py --blend dragon_fight_polished.blend --out old_motion.npz [--frames 1-480]
"""

import sys
import time

import bpy
import numpy as np


def main():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]

    def arg(k, d=None):
        return a[a.index(k) + 1] if k in a else d

    bpy.ops.wm.open_mainfile(filepath=arg("--blend"))
    sc = bpy.context.scene
    # the old skins are not needed and slow every frame down
    for o in list(sc.objects):
        if o.type == "MESH":
            bpy.data.objects.remove(o)
    f0, f1 = (int(x) for x in arg("--frames", "1-480").split("-"))
    F = list(range(f0, f1 + 1))
    rigs = {"fire": bpy.data.objects["Fire_Rig"], "storm": bpy.data.objects["Storm_Rig"]}
    out = {}
    for k, r in rigs.items():
        out[k + "_names"] = np.array([b.name for b in r.data.bones])
        out[k + "_parents"] = np.array([b.parent.name if b.parent else "" for b in r.data.bones])
        out[k + "_rest"] = np.array([np.array(b.matrix_local) for b in r.data.bones])
        out[k + "_rest_len"] = np.array([b.length for b in r.data.bones])
    W = {k: np.zeros((len(F), len(r.data.bones), 4, 4)) for k, r in rigs.items()}
    O = {k: np.zeros((len(F), 4, 4)) for k in rigs}
    t = time.time()
    for i, f in enumerate(F):
        sc.frame_set(f)
        for k, r in rigs.items():
            M = np.array(r.matrix_world)
            O[k][i] = M
            for j, b in enumerate(r.pose.bones):
                W[k][i, j] = M @ np.array(b.matrix)
    for k in rigs:
        out[k + "_world"], out[k + "_obj"] = W[k], O[k]
    out["frames"] = np.array(F)
    np.savez_compressed(arg("--out"), **out)
    print(f"saved {arg('--out')} in {time.time() - t:.1f}s")


if __name__ == "__main__":
    main()
