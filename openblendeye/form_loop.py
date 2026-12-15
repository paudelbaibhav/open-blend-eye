"""Form loop (build log step 31): the hand's moves judged by the form eye, a few amounts at a time.

For each stage the plan (models/hand_plans/fire_head_fix.py) offers candidate moves; each one is
applied to the current head by the hand's tools (models/apply_calls.py), pictured in clay
(models/form_views.py) and scored for shape (openblendeye/form_eye.py), side by side on all
cores. The best candidate is kept only if it beats the current head by --min-gain; the head then
moves on to the next stage. Every try, its score and its overlay picture are logged, so the
person (and the artist's own look) can check what the eye chose.

    python -m openblendeye.form_loop --start head.blend --work out --stages snout_depth,brow [--min-gain 0.3]
           [--jobs 4] [--jaw 28]
"""

import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PY = sys.executable


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def sh(cmd, log):
    with open(log, "w") as fh:
        return subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=REPO).returncode


def score(blend, d, jaw):
    os.makedirs(d, exist_ok=True)
    if sh([PY, "models/form_views.py", "--blend", blend, "--out", d, "--jaw", str(jaw)], os.path.join(d, "render.log")):
        return None
    sh([PY, "-m", "openblendeye.form_eye", d, "--json", os.path.join(d, "form.json"),
        "--overlay", os.path.join(d, "ov.png")], os.path.join(d, "eye.log"))
    try:
        return json.load(open(os.path.join(d, "form.json")))["form"]
    except (OSError, ValueError, KeyError):
        return None


def main():
    work = os.path.abspath(arg("--work", "form_loop"))
    os.makedirs(work, exist_ok=True)
    cur = os.path.join(work, "current.blend")
    if arg("--start"):
        shutil.copy(arg("--start"), cur)
    gain, jobs, jaw = float(arg("--min-gain", 0.3)), int(arg("--jobs", 4)), float(arg("--jaw", 28))
    logp = os.path.join(work, "log.json")
    log = json.load(open(logp)) if os.path.exists(logp) else {"steps": []}
    if "start" not in log:
        log["start"] = score(cur, os.path.join(work, "start"), jaw)
    base = log["steps"][-1]["now"] if log["steps"] else log["start"]
    print("start", base, flush=True)
    for st in arg("--stages").split(","):
        sd = os.path.join(work, st)
        os.makedirs(sd, exist_ok=True)
        cj = os.path.join(sd, "cands.json")
        sh([PY, "models/hand_plans/fire_head_fix.py", "--blend", cur, "--stage", st, "--out", cj],
           os.path.join(sd, "plan.log"))
        cands = json.load(open(cj))

        def one(item):
            name, calls = item
            slug = name.replace(" ", "_").replace("+", "p").replace("-", "m")
            cd = os.path.join(sd, slug)
            os.makedirs(cd, exist_ok=True)
            json.dump(calls, open(os.path.join(cd, "calls.json"), "w"))
            out = os.path.join(cd, "head.blend")
            if sh([PY, "models/apply_calls.py", "--blend", cur, "--calls", os.path.join(cd, "calls.json"),
                   "--out", out], os.path.join(cd, "apply.log")):
                return name, None, cd
            return name, score(out, cd, jaw), cd

        with ThreadPoolExecutor(jobs) as ex:
            res = list(ex.map(one, cands.items()))
        tries = {n: s for n, s, _ in res}
        good = [(s, n, d) for n, s, d in res if s is not None]
        best = max(good) if good else None
        kept = bool(best and best[0] >= base + gain)
        entry = {"stage": st, "before": base, "tries": tries, "best": best[1] if best else None,
                 "best_score": best[0] if best else None, "kept": kept}
        if kept:
            shutil.copy(os.path.join(best[2], "head.blend"), cur)
            shutil.copy(os.path.join(best[2], "ov.png"), os.path.join(sd, "kept_ov.png"))
            base = best[0]
        entry["now"] = base
        log["steps"].append(entry)
        json.dump(log, open(logp, "w"), indent=1)
        print(st, "best", entry["best"], entry["best_score"], "kept" if kept else "dropped", "->", base, flush=True)
        for n, s in sorted(tries.items(), key=lambda x: -(x[1] or 0)):
            print("   ", n, s, flush=True)


if __name__ == "__main__":
    main()
