"""Sheet tune (build log step 30): find the head settings that make a creature look most like its
reference sheet, and save them as the sheet's recipe.

The head steps (addons/obe_dragon_skin/head_details.py) take their colours from the sheet and their
sizes from the rig, but a painting is lit differently from our render, so a few settings (how much
brighter the skin must be, the hue nudge, saturation, value, crest and tooth length) still need fitting
per sheet. This does it by measuring instead of by eye: change one setting a step up or down, run the
head steps on the clean model, render the four head views, score them with the look-alike check, keep
the change only if the score rose. When a setting stops helping its step is halved once.

    python models/sheet_tune.py --blend clean.blend --sheet sheet.png --layout layout.json \
        --out recipes/fire.json [--start recipes/other.json] [--budget 12]

--start takes another sheet's recipe as the first guess (a new dragon starts from the fire one).
The log of every try is kept in the recipe, and a stopped run picks up where it left off.
Each try takes about 4 to 5 minutes on 4 CPU cores (render plus DreamSim).
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# setting: (neutral start, step, low, high)
SPACE = {
    "--skin-gain": (1.0, 0.15, 0.6, 2.0),
    "--hue": (0.5, 0.01, 0.45, 0.55),
    "--sat": (1.0, 0.2, 0.6, 2.0),
    "--val": (1.0, 0.15, 0.6, 1.8),
    "--crown-len": (1.5, 0.3, 0.6, 2.4),
    "--tooth-len": (1.7, 0.3, 0.8, 2.6),
}


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def key(st):
    return json.dumps({k: round(v, 4) for k, v in sorted(st.items())})


def evaluate(st, tag, blend, sheet, layout, work):
    os.makedirs(work, exist_ok=True)
    rec = os.path.join(work, tag + ".recipe.json")
    out = os.path.join(work, tag + ".blend")
    with open(rec, "w") as fh:
        json.dump({"settings": st}, fh)
    subprocess.run([sys.executable, os.path.join(HERE, "fire_head.py"), "--blend", blend, "--out", out,
                    "--recipe", rec, "--sheet", sheet, "--layout", layout], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    env = dict(os.environ, SHEET=sheet, LAYOUT=layout, WORK=work)
    res = subprocess.run(["bash", os.path.join(HERE, "head_score.sh"), tag, out], env=env,
                         capture_output=True, text=True, check=True)
    os.remove(out)
    for line in res.stdout.splitlines():
        if line.startswith("HEAD LIKENESS MEAN"):
            return float(line.split()[-1])
    raise RuntimeError(res.stdout + res.stderr)


def main():
    blend, sheet, layout, out = arg("--blend"), arg("--sheet"), arg("--layout"), arg("--out")
    budget = int(arg("--budget", 12))
    work = arg("--work", "/home/user/work/tune/" + os.path.splitext(os.path.basename(out))[0])
    names = [n for n in arg("--settings", ",".join(SPACE)).split(",") if n]

    st = {n: SPACE[n][0] for n in names}
    if arg("--start"):
        with open(arg("--start")) as fh:
            st.update({k: v for k, v in json.load(fh)["settings"].items() if k in st})
    log = {}
    if os.path.exists(out):  # pick up a stopped run
        with open(out) as fh:
            old = json.load(fh)
        log = {e["key"]: e["score"] for e in old.get("tries", [])}
        st = old["settings"]
    steps = {n: SPACE[n][1] for n in names}
    halved = set()

    def score(s):
        k = key(s)
        if k not in log:
            if len([1 for _ in log]) >= budget:
                return None
            log[k] = evaluate(s, "t%02d" % len(log), blend, sheet, layout, work)
            print("try", len(log), k, "->", log[k], flush=True)
            save()
        return log[k]

    def save():
        best_k = max(log, key=log.get)
        with open(out, "w") as fh:
            json.dump({"about": "Head settings for this sheet, found by models/sheet_tune.py; replay with "
                                "models/fire_head.py --recipe THIS --sheet SHEET --layout LAYOUT",
                       "sheet": os.path.basename(sheet), "layout": os.path.relpath(layout, ROOT),
                       "settings": json.loads(best_k), "head_likeness_dreamsim": log[best_k],
                       "tries": [{"key": k, "score": v} for k, v in log.items()]}, fh, indent=1)

    best = score(st)
    improved = True
    while improved and best is not None:
        improved = False
        for n in names:
            lo, hi = SPACE[n][2], SPACE[n][3]
            sc = 0.0
            for sgn in (1, -1):
                cand = dict(st)
                cand[n] = min(max(st[n] + sgn * steps[n], lo), hi)
                if cand[n] == st[n]:
                    continue
                sc = score(cand)
                if sc is None:
                    break
                if sc > best + 0.2:  # under 0.2 is render noise
                    st, best, improved = cand, sc, True
                    break
            else:
                if n not in halved:
                    steps[n] /= 2
                    halved.add(n)
                    improved = True
                continue
            if sc is None:
                best = None
                break
    save()
    with open(out) as fh:
        r = json.load(fh)
    print("BEST", r["head_likeness_dreamsim"], json.dumps(r["settings"]))


if __name__ == "__main__":
    main()
