"""The find-fix-check loop (build log step 34): Blender works on the head on its own, one step at a time.

    python -m openblendeye.fix_loop OUT_DIR [--steps 12] [--start state.json]

Each round:

1. find: build the head from its knobs, render the eye views, run the form eye and the gap eye. Every
   named check that is past its line is a problem; the worst one goes first.
2. fix: the check names its knob (crown_len, horn_size, paint_mouth, ...) and which way the head is off,
   so the loop knows which way to turn it. It tries a small and a bigger turn, side by side.
3. check: both eyes run again on each try. A try is kept only if the problem got smaller, no new
   problem appeared, and neither eye's total dropped. Otherwise the head stays as it was and that
   problem is marked "stuck" after two failed rounds (it then needs a person's look).

It stops when no check is past its line, when every problem left is stuck, or after --steps rounds.
log.json has every round: the problem, the tries, their scores, kept or not. The colour eye (the
look-alike nets, on the Acer) is run afterwards on the kept steps, as a veto.
"""

import hashlib
import json
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

BASE_PAINT = {"orange": (0.85, 0.34, 0.04), "crimson": (0.26, 0.014, 0.008), "bright": (0.62, 0.05, 0.015),
              "mouth": (0.66, 0.16, 0.13), "throat": (0.12, 0.02, 0.02), "gum": (0.62, 0.20, 0.16)}
START = {"knobs": {}, "paint": {"skin_sat": 1.0, "mouth_dark": 1.0, "orange": 1.0}, "jaw": 75.0}

# fix name -> (where, knob, how it turns: "mul" or "add", the two tries, which way the measure moves
# when the knob goes up: +1 or -1)
FIXES = {
    "paint_skin": ("paint", "skin_sat", "mul", (0.15, 0.3), +1),
    "paint_orange": ("paint", "orange", "mul", (0.12, 0.25), +1),
    "paint_mouth": ("paint", "mouth_dark", "mul", (0.2, 0.4), +1),
    "paint_eye": ("knobs", "eye_orange", "add", (0.35, 0.7), -1),
    "horn_size": ("knobs", "horn_size", "mul", (0.12, 0.25), +1),
    "horn_radius": ("knobs", "horn_radius", "mul", (0.15, 0.3), +1),
    "horn_spread": ("knobs", "horn_spread", "mul", (0.08, 0.16), +1),
    "crown_len": ("knobs", "crown_len", "mul", (0.3, 0.6), +1),
    "neck_scale": ("knobs", "neck_scale", "mul", (0.1, 0.2), +1),
    "plate_size": ("knobs", "plate_size", "mul", (0.2, 0.35), +1),
    "eye_radius": ("knobs", "eye_radius", "mul", (0.12, 0.25), +1),
    "eye_spacing": ("knobs", "eye_spacing", "mul", (0.1, 0.2), +1),
    "belly_width": ("knobs", "belly_width", "mul", (0.12, 0.25), +1),
    "mouth_walls": ("knobs", "mouth_walls", "add", (0.25, 0.6), +1),
    "frill_len": ("knobs", "frill_len", "mul", (0.2, 0.4), +1),
    "jaw_depth": ("knobs", "jaw_depth", "mul", (0.25, 0.5), +1),
    "horn_tilt": ("knobs", "horn_tilt", "add", (8.0, 16.0), -1),
    "roar_deg": ("jaw", None, "add", (6.0, 12.0), +1),
}
KNOB_DEFAULT = {"eye_orange": 0.0, "horn_tilt": 0.0, "mouth_walls": 0.0}


def get(state, where, knob):
    if where == "jaw":
        return state["jaw"]
    return state[where].get(knob, KNOB_DEFAULT.get(knob, 1.0))


def turned(state, fix, direction, step):
    where, knob, how, _, _ = FIXES[fix]
    s = json.loads(json.dumps(state))
    cur = get(state, where, knob)
    new = cur * (1 + step * direction) if how == "mul" else cur + step * direction
    if fix == "mouth_walls":
        new = min(max(new, 0.0), 1.0)
    if where == "jaw":
        s["jaw"] = round(new, 2)
    else:
        s[where][knob] = round(new, 3)
    return s


def paint_json(p):
    out = {k: list(v) for k, v in BASE_PAINT.items()}
    s = p.get("skin_sat", 1.0)
    for k in ("crimson", "bright"):
        r, g, b = BASE_PAINT[k]
        out[k] = [min(r * s, 1.0), g / s, b / s]
    d = p.get("mouth_dark", 1.0)
    for k in ("mouth", "gum", "throat"):
        out[k] = [c * d for c in BASE_PAINT[k]]
    o = p.get("orange", 1.0)
    out["orange"] = [min(c * o, 1.0) for c in BASE_PAINT["orange"]]
    return out


def run(cmd, log):
    with open(log, "w") as f:
        r = subprocess.run(cmd, cwd=HERE, stdout=f, stderr=subprocess.STDOUT)
    if r.returncode:
        raise RuntimeError("failed: %s (see %s)" % (" ".join(cmd), log))


def form_checks(form):
    """Three named problems from the form eye's own numbers, worded like the gap eye's checks."""
    rows = []
    sv, mv = form["views"]["side"], form["views"]["mouth"]
    o, s = sv["ratios"]["snout_depth"]
    e = abs(math.log(o / s)) / 0.15
    rows.append({"check": "snout depth", "err": round(e, 2), "flag": e > 1, "sign": 1 if o > s else -1, "fix": "jaw_depth",
                 "says": "the snout is %s at the chin" % ("too deep" if o > s else "too shallow"),
                 "detail": [{"view": "side", "ours": o, "sheet": s}]})
    o, s = sv["horn_deg"], sv["horn_sheet_deg"]
    e = abs(o - s) / 6.0
    rows.append({"check": "horn angle", "err": round(e, 2), "flag": e > 1, "sign": 1 if o > s else -1, "fix": "horn_tilt",
                 "says": "the horns stand %s" % ("too upright" if o > s else "too flat"),
                 "detail": [{"view": "side", "ours": o, "sheet": s}]})
    o, s = mv["jaw_deg"], mv["jaw_sheet_deg"]
    e = abs(o - s) / 5.0
    rows.append({"check": "roar angle", "err": round(e, 2), "flag": e > 1, "sign": 1 if o > s else -1, "fix": "roar_deg",
                 "says": "the jaw opens %s" % ("too wide" if o > s else "too little"),
                 "detail": [{"view": "mouth", "ours": o, "sheet": s}]})
    return rows


def evaluate(state, out, cache):
    """Build (if the shape knobs changed), render the eye views, run both eyes. Returns the scores."""
    os.makedirs(out, exist_ok=True)
    key = hashlib.md5(json.dumps(state["knobs"], sort_keys=True).encode()).hexdigest()[:10]
    blend = os.path.join(cache, key + ".blend")
    if not os.path.exists(blend):
        run([PY, "models/sheet_head.py", "--out", blend + ".tmp.blend", "--knobs", json.dumps(state["knobs"])],
            os.path.join(out, "build.log"))
        os.replace(blend + ".tmp.blend", blend)
    pj = os.path.join(out, "paint.json")
    json.dump(paint_json(state["paint"]), open(pj, "w"))
    v = os.path.join(out, "v")
    run([PY, "models/sheet_eye_views.py", "--blend", blend, "--out", v, "--paint", pj, "--jaw", str(state["jaw"])]
        + (["--lift", str(state["lift"])] if state.get("lift") else []),
        os.path.join(out, "views.log"))
    sys.path.insert(0, HERE)
    from openblendeye import form_eye, gap_eye
    form = form_eye.judge(v, os.path.join(out, "form_overlay.png"))
    gap = gap_eye.judge(v)
    checks = gap["checks"] + form_checks(form)
    r = {"state": state, "blend": blend, "views": v, "form": form["form"], "gap": gap["gap"],
         "flags": sum(c["flag"] for c in checks), "checks": checks}
    json.dump(r, open(os.path.join(out, "scores.json"), "w"), indent=1)
    return r


def err_of(r, name):
    return next(c["err"] for c in r["checks"] if c["check"] == name)


def main():
    out = sys.argv[1]
    a = lambda n, d=None: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d
    steps = int(a("--steps", 12))
    cache = os.path.join(out, "blends")
    os.makedirs(cache, exist_ok=True)
    state = json.load(open(a("--start"))) if a("--start") else json.loads(json.dumps(START))
    fails = {k: 2 for k in (a("--stuck") or "").split(",") if k}  # problems a run before already gave up on
    cur = evaluate(state, os.path.join(out, "r00_start"), cache)
    log = {"stuck_before": sorted(fails), "start": {"form": cur["form"], "gap": cur["gap"], "flags": cur["flags"], "checks": cur["checks"]}, "rounds": []}
    print("start FORM %.1f GAP %.1f flags %d" % (cur["form"], cur["gap"], cur["flags"]), flush=True)
    for rnd in range(1, steps + 1):
        todo = sorted([c for c in cur["checks"] if c["flag"] and fails.get(c["check"], 0) < 2 and c["fix"] in FIXES],
                      key=lambda c: -c["err"])
        if not todo:
            break
        c = todo[0]
        fix = c["fix"]
        direction = -c["sign"] * FIXES[fix][4]
        if c["check"] == "skin colour":  # a colour distance: the words say which way (duller -> more vivid)
            direction = +1 if "duller" in c["says"] else -1
        # a second go at a problem turns the knob twice as far; a try that is the head as it stands
        # (a knob at its end stop) is dropped
        grow = 2.0 if fails.get(c["check"]) else 1.0
        tries = [turned(cur["state"], fix, direction, st * grow) for st in FIXES[fix][3]]
        tries = [t for t in tries if t != cur["state"]]
        if not tries:
            fails[c["check"]] = 2
            continue
        with ThreadPoolExecutor(2) as ex:
            res = list(ex.map(lambda it: evaluate(it[1], os.path.join(out, "r%02d_%s_%d" % (rnd, fix, it[0])), cache),
                              enumerate(tries)))
        e0 = c["err"]
        ok = []
        for r in res:
            e1 = err_of(r, c["check"])
            better = e1 < e0 - max(0.15, 0.1 * e0)
            if better and r["flags"] <= cur["flags"] and r["form"] >= cur["form"] - 1.0 and r["gap"] >= cur["gap"] - 0.5:
                ok.append(r)
        row = {"round": rnd, "problem": c["check"], "says": c["says"], "err": e0, "fix": fix, "direction": direction,
               "tries": [{"state": r["state"], "err": err_of(r, c["check"]), "form": r["form"], "gap": r["gap"],
                          "flags": r["flags"], "dir": r["views"]} for r in res],
               "before": {"form": cur["form"], "gap": cur["gap"], "flags": cur["flags"]}}
        if ok:
            best = max(ok, key=lambda r: (r["gap"] + r["form"], -err_of(r, c["check"])))
            row["kept"] = best["views"]
            cur = best
        else:
            fails[c["check"]] = fails.get(c["check"], 0) + 1
            row["kept"] = None
        row["after"] = {"form": cur["form"], "gap": cur["gap"], "flags": cur["flags"]}
        log["rounds"].append(row)
        json.dump(log, open(os.path.join(out, "log.json"), "w"), indent=1)
        print("round %d %-14s err %.2f -> %s | FORM %.1f GAP %.1f flags %d" % (
            rnd, c["check"], e0, ("kept %.2f" % err_of(cur, c["check"])) if row["kept"] else "no try helped",
            cur["form"], cur["gap"], cur["flags"]), flush=True)
    log["end"] = {"form": cur["form"], "gap": cur["gap"], "flags": cur["flags"], "state": cur["state"],
                  "blend": cur["blend"], "views": cur["views"], "checks": cur["checks"],
                  "stuck": sorted(k for k, n in fails.items() if n >= 2)}
    json.dump(log, open(os.path.join(out, "log.json"), "w"), indent=1)
    print("end FORM %.1f GAP %.1f flags %d stuck %s" % (cur["form"], cur["gap"], cur["flags"], log["end"]["stuck"]))


if __name__ == "__main__":
    main()
