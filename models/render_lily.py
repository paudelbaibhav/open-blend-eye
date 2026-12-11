"""Gray preview of the lily from a fresh angle (not the photo's), Workbench on the CPU.

    python models/render_lily.py --out examples/lily/preview.png [--size 1400 1000] [--azimuth -35]
"""

import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "models"))

import lily  # noqa: E402
from openblendeye import photo_ref  # noqa: E402


def arg(name, default, n=1, cast=str):
    if name not in sys.argv:
        return default
    i = sys.argv.index(name)
    vals = [cast(v) for v in sys.argv[i + 1:i + 1 + n]]
    return vals[0] if n == 1 else vals


def main():
    out = arg("--out", "out/lily_preview.png")
    w, h = arg("--size", [1400, 1000], n=2, cast=int)
    turn = arg("--azimuth", -35.0, cast=float)
    state = json.load(open(os.path.join(ROOT, "examples", "lily", "shape.json")))
    scene = lily.build(state["P"])
    cp = dict(state["cam"])
    cp["target"] = (0.0, -0.005, -0.03)
    cp["azimuth"] = cp["azimuth"] + turn
    cp["elevation"] = cp["elevation"] + 12
    cp["distance"] = 0.42
    cp["lens"] = 70.0
    cp["shift_x"] = cp["shift_y"] = 0.0
    cp["roll"] = 0.0
    params = photo_ref.CamParams(**{k: (tuple(v) if isinstance(v, list) else v) for k, v in cp.items()})
    cam = photo_ref.make_camera(scene, params, name="PreviewCamera")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    photo_ref.render_gray(scene, cam, (w, h), out)
    print("Wrote", out)


if __name__ == "__main__":
    main()
