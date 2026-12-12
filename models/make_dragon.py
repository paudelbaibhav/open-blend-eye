"""One command from a drawn turnaround sheet to a gray dragon, winged (western) or long (Chinese-style),
with the checks run once at the end as a quality gate.

    python models/make_dragon.py --sheet SHEET.png --example NAME [--length 6.0] [--cut 22]
                                 [--from split|solve|frame|fit|gate] [--rounds 4] [--groups 300]

The kind comes from the marks: foot_FL/FR/HL/HR make a winged dragon (models/dragon.py), the foot
midpoints foot_F/foot_H a long one (models/long_dragon.py; examples/dragon_storm/landmarks.json says
how). --cut is how far a pixel must stand out from the backdrop: 22 for the fire dragon, 8 for a pale,
furry dragon on a light backdrop (the storm dragon). The storm dragon: --length 10 --cut 8.

What it needs:
  SHEET.png                      one image with the dragon drawn 8 times in a row (0, 45, ...
                                 315 degrees, the first facing you, turning so its left comes round
                                 next), orthographic, on a plain light background
                                 (docs/DRAGON_LESSONS.md says what the sheet needs)
  examples/NAME/landmarks.json   the marked points per view: snout, eye_L/R, horn_L/R tips, wing_L/R
                                 knuckles (front, back and corner views only, see lesson 2), foot_FL/FR/
                                 HL/HR (front, back and corner views only), tail (the spade's tip).
                                 examples/dragon_fire/landmarks.json says how. Still done by eye.

What it does, in order (each step's output is kept, so --from can start later):
  1. split   cuts the sheet into views (examples/dragon_fire/split_sheet.py) into examples/NAME/views/
  2. solve   the 360 eye in drawn-sheet mode: long fixed lens, each view held near its 45-degree step
             (within 3 degrees), a first carve (examples/dragon_fire/run_dragon.py)
  3. frame   the dragon's frame from the marks (origin between the feet, x its left, y back, z up,
             snout to spade = --length metres) and the strict guide carve: its per-view overlap is the
             sheet's own best (models/fit_dragon.py)
  4. fit     the dragon template (winged: models/dragon.py, spine, head, horns, spikes, legs, bat wings,
             spade, knobs starting from the fire dragon's fitted values; long: models/long_dragon.py,
             spine, head, antlers, whiskers, beard, fur locks, short legs, tuft, knobs starting from
             the storm dragon's) fitted to the outlines: coordinate
             rounds, then whole-part moves, inside bounds that keep it a dragon (models/check_dragon.py)
  5. gate    one skin in Blender (wing membranes 3 cm thick shells), its checks (one piece, four feet on
             the ground, mirror images), the outline check, the inside eye and the Deep Detail Check,
             pictures and the .blend (models/gate_dragon.py)
Writes into examples/NAME: views/, cameras.json, shape.json, guide.npz, params.json, gate/ and GATE.txt.
"""

import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = sys.executable
STEPS = ["split", "solve", "frame", "fit", "gate"]


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def run(cmd, log, env=None):
    t = time.perf_counter()
    log("$ " + " ".join(cmd))
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env={**os.environ, **(env or {})})
    keep = [ln for ln in (p.stdout + p.stderr).splitlines() if ln.strip() and "EGL" not in ln and "Saved:" not in ln]
    for ln in keep[-12:]:
        log("    " + ln)
    log(f"    ({time.perf_counter() - t:.0f} s)")
    if p.returncode:
        raise SystemExit(f"step failed: {' '.join(cmd)}")
    return keep


def main():
    name = arg("--example", None)
    if not name:
        raise SystemExit(__doc__)
    ex = os.path.join(ROOT, "examples", name)
    views = os.path.join(ex, "views")
    os.makedirs(views, exist_ok=True)
    start = STEPS.index(arg("--from", "split"))
    lines = []
    t0 = time.perf_counter()

    def log(s):
        print(s, flush=True)
        lines.append(s)

    env = {"OBE_DRAGON_PHOTOS": views, "OBE_CUT_THRESH": arg("--cut", os.environ.get("OBE_CUT_THRESH", "22"))}
    if start <= 0:
        sheet = arg("--sheet", None)
        if not sheet:
            raise SystemExit("--sheet is needed for the split step")
        run([PY, "examples/dragon_fire/split_sheet.py", sheet, views], log, env)
    if start <= 1:
        run([PY, "examples/dragon_fire/run_dragon.py", "--photos", views, "--out", ex], log, env)
    if start <= 2:
        run([PY, "models/fit_dragon.py", "--example", name, "--photos", views, "--length", arg("--length", "6.0")],
            log, env)
    if start <= 3:
        run([PY, "models/check_dragon.py", "--example", name, "--photos", views, "--out", os.path.join(ex, "fit"),
             "--fit", arg("--rounds", "4"), "--groups", arg("--groups", "300")] + (["--full"] if "--full" in sys.argv else []),
            log, env)
    keep = run([PY, "models/gate_dragon.py", "--example", name, "--photos", views, "--out", os.path.join(ex, "gate"),
                "--tag", name, "--blend"], log, env)
    short = [ln for ln in keep if ln.startswith(("outline match", "Blender checks"))]
    log("")
    for ln in short:
        log(ln)
    log(f"total {time.perf_counter() - t0:.0f} s")
    open(os.path.join(ex, "GATE.txt"), "w").write("\n".join(lines) + "\n")
    if os.path.exists(os.path.join(ex, "gate", f"{name}.blend")):
        shutil.copy(os.path.join(ex, "gate", f"{name}.blend"), os.path.join(ex, f"{name}.blend"))


if __name__ == "__main__":
    main()
