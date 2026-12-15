"""Hand and eye loop: act with Blender's own tools, look, judge, keep what helps.

The hand (addons/obe_hand, running inside an open Blender) makes one move at a time: a sculpt
stroke, an operator, a modifier. After each move the eye looks twice:

1. a viewport picture, what an artist watching the screen would see (kept for before/after);
2. a judged look: the model is saved, rendered from the sheet's views and scored with the
   look-alike check (models/head_score.sh by default).

A move is kept only if the score rises by more than --min-gain (render noise is about 0.2);
otherwise the hand goes back to the last kept state. Every move, its score and its picture are
logged, so a move that works can become a reusable tool and one that fails becomes a lesson.

    python -m openblendeye.hand_eye --plan plan.json --work out/hand_eye [--min-gain 0.3] [--open start.blend]
        [--score "bash models/head_score.sh"]

plan.json
    {"steps": [{"name": "brow ridge", "calls": [{"type": "frame", "params": {...}},
                                                 {"type": "sculpt", "params": {...}}]}, ...]}

Blender must be open with the model and the hand started (blender model.blend --python
addons/obe_hand/__init__.py), on the same computer.
"""

import json
import os
import re
import shlex
import subprocess
import sys
import time

from openblendeye.hand import Hand


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def judge(cmd, name, blend):
    res = subprocess.run(shlex.split(cmd) + [name, blend], capture_output=True, text=True)
    m = None
    for line in res.stdout.splitlines():
        if "MEAN" in line or line.startswith("SCORE"):
            m = re.findall(r"-?\d+(?:\.\d+)?", line)
    if not m:
        raise RuntimeError("the score command gave no score:\n" + res.stdout[-2000:] + res.stderr[-2000:])
    return float(m[-1]), res.stdout


def main():
    plan = json.load(open(arg("--plan")))
    work = os.path.abspath(arg("--work", "hand_eye"))
    cmd = arg("--score", "bash models/head_score.sh")
    gain = float(arg("--min-gain", 0.3))
    view = arg("--view")  # optional frame call params as json, used for every viewport picture
    os.makedirs(work, exist_ok=True)
    h = Hand()
    if arg("--open"):  # start from this file (the hand's Blender keeps its window and view)
        h.run(code="import bpy\nbpy.ops.wm.open_mainfile(filepath=%r, load_ui=False)\nresult = 1"
              % os.path.abspath(arg("--open")))
    log = {"plan": arg("--plan"), "min_gain": gain, "steps": []}

    def look(tag):
        if view:
            h.frame(**json.loads(view))
        return h.shot(path=os.path.join(work, tag + ".png"))["path"]

    def save_log():
        with open(os.path.join(work, "hand_eye.json"), "w") as fh:
            json.dump(log, fh, indent=1)

    blend = os.path.join(work, "s00_before.blend")
    h.save(path=blend)
    best, out = judge(cmd, "s00_before", blend)
    log.update(before=best, before_shot=look("s00_before"))
    h.checkpoint(name="kept")
    print("before", best, flush=True)
    for i, st in enumerate(plan["steps"], 1):
        tag = "s%02d_%s" % (i, re.sub(r"\W+", "_", st["name"]).strip("_")[:30])
        t0 = time.time()
        try:
            results = [h.call(c["type"], **c.get("params", {})) for c in st["calls"]]
        except Exception as e:
            h.restore(name="kept")
            log["steps"].append({"name": st["name"], "error": str(e)[:500]})
            save_log()
            print(tag, "failed:", e, flush=True)
            continue
        shot = look(tag)
        blend = os.path.join(work, tag + ".blend")
        h.save(path=blend)
        sc, out = judge(cmd, tag, blend)
        keep = sc > best + gain
        log["steps"].append({"name": st["name"], "score": sc, "was": best, "kept": keep, "shot": shot,
                             "results": results, "seconds": round(time.time() - t0, 1)})
        print(tag, "score", sc, "was", best, "KEEP" if keep else "undo", flush=True)
        if keep:
            best = sc
            h.checkpoint(name="kept")
        else:
            h.restore(name="kept")
            os.remove(blend)
        save_log()
    log["after"] = best
    final = os.path.join(work, "after.blend")
    h.save(path=final)
    log["after_shot"] = look("after")
    save_log()
    print("BEFORE", log["before"], "AFTER", best, flush=True)


if __name__ == "__main__":
    main()
