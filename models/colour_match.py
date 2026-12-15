"""The paint loop (build log step 35): move each paint zone toward the colour the picker read off the sheet.

The colour picker eye (openblendeye/colour_picker.py) says, zone by zone, what colour the sheet's
head has (lit scale tops, red skin, scale shadows, belly band, hot rims, dark seams, horns, fangs, mouth)
and how much of the head each zone covers. The rendered picture is not the paint: light, shadow and
the cavity shading change every colour. So, like a painter checking a swatch against the reference:

1. render the head with the current paint,
2. pick each zone's colour off the render,
3. move that zone's paint by the gap (in Lab, so lightness, red-green and yellow-blue each move on
   their own), and move the seam knobs by how much dark ink the head shows against the sheet,
4. repeat; keep the round with the best picker score.

    python models/colour_match.py --blend head.blend --state state.json --out DIR [--rounds 4]

Writes DIR/paint.json (the best paint, for models/sheet_eye_views.py --paint) and DIR/rounds.json.
"""

import json
import os
import shutil
import subprocess
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from openblendeye import colour_picker as CP  # noqa: E402
from openblendeye import fix_loop  # noqa: E402

# picker zone -> paint name (models/clay_views.py PAINT35)
ZONES = ("red_shadow", "red_mid", "red_light", "orange_band", "orange_lit", "dark", "horn", "teeth", "mouth")
START = {"red_shadow": "#7d221d", "red_mid": "#a72e26", "red_light": "#d84638", "orange_band": "#e06f2e",
         "orange_lit": "#e66130", "dark": "#521311", "horn": "#6f4230", "teeth": "#e4d6bc", "mouth": "#c26359",
         "eye": "#f48911"}
SEAM = {"width": 0.25, "strength": 0.75, "root": 0.6, "band": 0.35, "spike": 0.0}


def hex_to_lab(h):
    px = np.array([[[int(h[5:7], 16), int(h[3:5], 16), int(h[1:3], 16)]]], np.uint8)
    L, a, b = cv2.cvtColor(px, cv2.COLOR_BGR2LAB)[0, 0].astype(float)
    return np.array([L * 100 / 255, a - 128, b - 128])


def render(blend, paint, jaw, out, lift=0.0):
    pj = os.path.join(out, "paint.json")
    json.dump(paint, open(pj, "w"), indent=1)
    v = os.path.join(out, "v")
    with open(os.path.join(out, "views.log"), "w") as f:
        r = subprocess.run([sys.executable, "models/sheet_eye_views.py", "--blend", blend, "--out", v,
                            "--paint", pj, "--jaw", str(jaw)]
                           + (["--lift", str(lift)] if lift else []), cwd=HERE, stdout=f, stderr=subprocess.STDOUT)
    if r.returncode:
        raise RuntimeError("render failed, see %s" % os.path.join(out, "views.log"))
    return v


def step(p35, seam, res, k=0.8):
    """One move: each zone's paint by k times its gap in Lab; the seams by the dark ink's share."""
    new = dict(p35)
    for z in ZONES:
        r = res["zones"].get(z)
        if not r or not r["lab"]:
            continue
        tgt = np.array(CP.sheet_palette()["palette"][z]["lab"])
        gap = tgt - np.array(r["lab"])
        lab = hex_to_lab(p35[z]) + k * gap
        lab[0] = np.clip(lab[0], 3, 97)
        new[z] = CP.lab_to_hex(lab.tolist())
    s = dict(seam)
    d = res["zones"].get("dark")
    if d:
        ratio = (d["share_sheet"] + 0.01) / (d["share"] + 0.01)
        f = float(np.clip(ratio, 0.6, 1.8)) ** 0.5
        s["width"] = float(np.clip(s["width"] * f, 0.15, 0.48))
        s["strength"] = float(np.clip(s["strength"] * f ** 0.5, 0.5, 1.0))
        s["root"] = float(np.clip(s["root"] * f ** 0.5, 0.3, 0.95))
        s["band"] = float(np.clip(s["band"] * f ** 0.5, 0.2, 0.7))
        s["spike"] = float(np.clip(s["spike"] + 0.3 * (ratio - 1), 0.0, 0.8))
    return new, s


def main():
    a = sys.argv[1:]
    arg = lambda n, dflt=None: a[a.index(n) + 1] if n in a else dflt  # noqa: E731
    blend, out = arg("--blend"), arg("--out")
    state = json.load(open(arg("--state")))
    rounds = int(arg("--rounds", 4))
    os.makedirs(out, exist_ok=True)
    base = fix_loop.paint_json(state["paint"])
    p35, seam = dict(START), dict(SEAM)
    if arg("--start"):
        st = json.load(open(arg("--start")))
        p35.update(st.get("_p35", {}))
        seam.update(st.get("_seam35", {}))
    log, best = [], None
    for i in range(rounds):
        rd = os.path.join(out, "round%d" % i)
        os.makedirs(rd, exist_ok=True)
        paint = dict(base, _p35=p35, _seam35=seam)
        v = render(blend, paint, state["jaw"], rd, state.get("lift", 0.0))
        res = CP.match(v)
        row = {"round": i, "PICKER": res["PICKER"], "p35": p35, "seam": seam,
               "zones": {z: {"de": r["de"], "share": r["share"], "share_sheet": r["share_sheet"]}
                         for z, r in res["zones"].items()}}
        log.append(row)
        print("round %d PICKER %.1f  %s" % (i, res["PICKER"], "  ".join(
            "%s %.1f" % (z, r["de"]) for z, r in res["zones"].items())), flush=True)
        if best is None or res["PICKER"] > best[0]:
            best = (res["PICKER"], paint, rd)
        p35, seam = step(p35, seam, res)
    json.dump(log, open(os.path.join(out, "rounds.json"), "w"), indent=1)
    json.dump(best[1], open(os.path.join(out, "paint.json"), "w"), indent=1)
    if os.path.exists(os.path.join(out, "v")):
        shutil.rmtree(os.path.join(out, "v"))
    shutil.copytree(os.path.join(best[2], "v"), os.path.join(out, "v"))
    print("best PICKER %.1f (%s)" % (best[0], best[2]))


if __name__ == "__main__":
    main()
