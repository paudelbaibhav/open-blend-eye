"""One command from a turnaround photo set to a gray human, with the checks run once or twice at
the end as a quality gate.

    python models/make_human.py --photos DIR --out examples/NAME [--height 1.78] [--step 25]
                                [--from solve|fit|fine|build] [--gates 2]
                                [--ortho --az-sigma 3]

--ortho is for a turnaround sheet drawn by an image model (orthographic views, no camera
distance to read): the 360 eye then uses a long fixed lens, holds each view's turn near its
--step (within --az-sigma degrees) and the camera tune-up is skipped (docs/CHARACTER_SHEET_GUIDE.md).

What it needs:
  DIR/turn_00_*.png .. turn_NN_*.png   views of one person standing in an A-pose, taken going round
                                       them (a 3D viewer's turntable or photos walked round), on a
                                       plain light backdrop
  OUT/landmarks.json                   the marked points: finger tips, toes, heels, nose and ears in
                                       every view that clearly shows them (examples/human/landmarks.json
                                       says how). This is the one step that is still done by eye.

What it does, in order (each step's output is kept, so --from can start later):
  1. solve   the 360 eye solves where every camera stood and carves a first shape
             (examples/human/run_human.py)
  2. fit     camera tune-up from matched spots, the guide carved again strictly, the marked points
             placed again with the tuned cameras, and the inside eye's measured spots
             (models/fit_human.py)
  3. fine    the guide carved again finely: body 4 mm, head 1.5 mm, hands and feet 2 mm
             (models/fit_human_fine.py)
  4. build   the base model (models/human.py) sculpted on this person's guide: proportions, head
             and cap, face, ears, hands, hoodie, shorts and high-top sneakers are adjustable pieces,
             set by the knobs in human.P. The knobs' defaults already hold what the first human's
             fix rounds learned (docs/HUMAN_LESSONS.md), so a new person starts from the fixed state.
  5. gate    the outline, inside-eye and Deep Detail checks, run once. If the Deep Detail Check
             says an ear or a sneaker would sit better a few millimetres away, the move is tried once
             (half of it, since the full move overshot on the first human) and kept only for the
             parts whose score rose; then the checks run a second time as the final gate.
Writes into OUT: params.json (this person's knob values), gate1/ and gate2/ check reports and
pictures, human.blend and GATE.txt (pass or the parts that still fall short).
"""

import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = sys.executable
STEPS = ["solve", "fit", "fine", "build"]
NUDGE = {"ear_L": "ear_move_L", "ear_R": "ear_move_R", "shoe_L": "shoe_move_L", "shoe_R": "shoe_move_R"}
PASS = 70.0          # a Deep Detail part passes at 70 (openblendeye/deep_detail.py)


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def run(cmd, env, log):
    t = time.perf_counter()
    log(f"$ {' '.join(cmd)}")
    p = subprocess.run(cmd, env=env, cwd=ROOT, capture_output=True, text=True)
    tail = [ln for ln in (p.stdout or "").splitlines()
            if ln.strip() and "| Saved:" not in ln and not ln.startswith("Info:")][-6:]
    for ln in tail:
        log("    " + ln)
    if p.returncode != 0:
        log((p.stderr or "")[-2000:])
        raise SystemExit(f"step failed: {' '.join(cmd)}")
    log(f"    ({time.perf_counter() - t:.0f} s)")


def gate(env, out, tag, params, log, blend=False):
    cmd = [PY, os.path.join(HERE, "check_human.py"), "--tag", tag, "--out", os.path.join(out, tag),
           "--params", params, "--sheets"] + (["--blend"] if blend else [])
    run(cmd, env, log)
    return json.load(open(os.path.join(out, tag, f"{tag}_checks.json")))


def main():
    photos = os.path.abspath(arg("--photos", "/mnt/project-files/open-blend-eye/human"))
    out = os.path.abspath(arg("--out", os.path.join(ROOT, "examples", "human")))
    start = STEPS.index(arg("--from", "solve"))
    gates = int(arg("--gates", "2"))
    os.makedirs(out, exist_ok=True)
    if not os.path.exists(os.path.join(out, "landmarks.json")):
        raise SystemExit(f"{out}/landmarks.json is missing: mark the finger tips, toes, heels, nose and "
                         f"ears in the views first (see examples/human/landmarks.json)")
    env = dict(os.environ, OBE_HUMAN=out, OBE_HUMAN_PHOTOS=photos, OBE_HEIGHT_M=arg("--height", "1.78"))
    ortho = "--ortho" in sys.argv
    if ortho:
        env["OBE_ORTHO"] = "1"
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)

    t0 = time.perf_counter()
    if start <= 0:
        cmd = [PY, os.path.join(ROOT, "examples", "human", "run_human.py"), "--photos", photos, "--out", out]
        if "--step" in sys.argv:
            cmd += ["--step", arg("--step", "25")]
        if ortho:
            cmd += ["--ortho", "--az-sigma", arg("--az-sigma", "3")]
        run(cmd, env, log)
    if start <= 1:
        run([PY, os.path.join(HERE, "fit_human.py"), "--photos", photos], env, log)
    if start <= 2:
        run([PY, os.path.join(HERE, "fit_human_fine.py"), "--photos", photos], env, log)

    # 4-5. build with the template's defaults (plus this person's own knobs, if any), then the gate
    params = os.path.join(out, "params.json")
    if not os.path.exists(params):
        json.dump({}, open(params, "w"))
    first = gate(env, out, "gate1", params, log, blend=True)
    if gates >= 2:
        mine = json.load(open(params))
        tried = {}
        for part, key in NUDGE.items():
            mv = first["deep_detail"].get(part, {}).get("move_m")
            if mv is None:
                continue
            d = sum(c * c for c in mv) ** 0.5
            if 0.004 < d < 0.03:
                old = mine.get(key, [0.0, 0.0, 0.0])
                tried[part] = (key, old)
                mine[key] = [o + 0.5 * c for o, c in zip(old, mv)]
        if tried:
            log("trying the Deep Detail Check's moves for: " + ", ".join(tried))
            json.dump(mine, open(params, "w"), indent=1)
            second = gate(env, out, "gate2", params, log, blend=True)
        else:
            second = first        # nothing to try: the first gate is the final one
        undo = [p for p in tried
                if second["deep_detail"][p]["score"] < first["deep_detail"][p]["score"]]
        final, tag = second, ("gate2" if tried else "gate1")
        if undo:
            log("moves that made a part worse, undone: " + ", ".join(undo))
            for p in undo:
                key, old = tried[p]
                mine[key] = old
            json.dump(mine, open(params, "w"), indent=1)
            if set(undo) == set(tried):
                # every move undone: the model is the first gate's again, so its checks stand
                # (the stocky man's run spent 2.7 minutes checking it a third time)
                final, tag = first, "gate1"
            else:
                final = gate(env, out, "gate2", params, log, blend=True)
    else:
        final, tag = first, "gate1"
    blend = os.path.join(out, tag, f"{tag}.blend")
    if os.path.exists(blend):
        shutil.copy(blend, os.path.join(out, "human.blend"))
    short = [f"{n} {p['score']:.0f}" for n, p in final["deep_detail"].items() if p["score"] < PASS]
    res = [f"outline match {final['outline']['mean']:.1%} (worst {final['outline']['worst']:.1%})",
           "Deep Detail: " + ", ".join(f"{n} {p['score']:.0f}" for n, p in final["deep_detail"].items()),
           "Blender: " + ("; ".join(final["problems"]) or "no problems"),
           ("PASS" if not short and not final["problems"] else "SHORT: " + ", ".join(short)),
           f"total {time.perf_counter() - t0:.0f} s"]
    for ln in res:
        log(ln)
    open(os.path.join(out, "GATE.txt"), "w").write("\n".join(res) + "\n\n" + "\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
