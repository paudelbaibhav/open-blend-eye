"""Carry sculpt work between computers as a small text: only the points that moved.

The hand sculpts on the Acer; the cloud machine renders the final pictures. A whole .blend is tens
of MB, but a sculpt pass moves a few thousand points, so the change travels as base64 text
(point numbers plus moves rounded to 0.05 mm, zlib-packed), usually a few tens of kB.

    python models/mesh_delta.py make  START.blend END.blend delta.txt [--object Fire_Dragon]
    python models/mesh_delta.py apply START.blend delta.txt OUT.blend
    (or: blender -b --python models/mesh_delta.py -- make ...)
"""

import base64
import json
import sys
import zlib

import numpy as np

STEP = 5e-5  # 0.05 mm


def coords(path, name):
    import bpy

    bpy.ops.wm.open_mainfile(filepath=path)
    me = bpy.data.objects[name].data
    V = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", V)
    return V.reshape(-1, 3)


def make(start, end, out, name):
    A, B = coords(start, name), coords(end, name)
    D = np.round((B - A) / STEP).astype(np.int64)
    idx = np.nonzero(np.abs(D).max(1) > 0)[0]
    big = np.abs(D[idx]).max() if len(idx) else 0
    dt = np.int16 if big < 32767 else np.int32
    blob = zlib.compress(idx.astype(np.int32).tobytes() + D[idx].astype(dt).tobytes(), 9)
    head = {"object": name, "points": int(len(A)), "moved": int(len(idx)), "step": STEP,
            "dtype": np.dtype(dt).name, "max_move_m": float(big * STEP)}
    with open(out, "w") as fh:
        fh.write(json.dumps(head) + "\n")
        txt = base64.b64encode(blob).decode()
        for i in range(0, len(txt), 100):
            fh.write(txt[i:i + 100] + "\n")
    print("delta", out, head, "text kB", round(len(txt) / 1024, 1))


def apply(start, delta, out):
    import bpy

    with open(delta) as fh:
        head = json.loads(fh.readline())
        blob = zlib.decompress(base64.b64decode("".join(l.strip() for l in fh)))
    n = head["moved"]
    idx = np.frombuffer(blob[:4 * n], np.int32)
    D = np.frombuffer(blob[4 * n:], np.dtype(head["dtype"])).reshape(n, 3).astype(np.float64) * head["step"]
    A = coords(start, head["object"])
    assert len(A) == head["points"], "the start file has another mesh"
    A[idx] += D
    me = bpy.data.objects[head["object"]].data
    me.vertices.foreach_set("co", A.ravel())
    me.update()
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    print("applied", head)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    name = argv[argv.index("--object") + 1] if "--object" in argv else "Fire_Dragon"
    if argv[0] == "make":
        make(argv[1], argv[2], argv[3], name)
    else:
        apply(argv[1], argv[2], argv[3])
