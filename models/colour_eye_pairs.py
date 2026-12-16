"""The colour eye's pairs folder for a rebuilt head (build log step 34).

    python models/colour_eye_pairs.py RENDERS_DIR OUT_DIR       # cut and align the four head panels
    python models/colour_eye_pairs.py --score OUT_DIR            # after net.json is in (Acer): print scores

The colour eye is the look-alike eye of step 28 (DreamSim look + DISTS detail + Lab colour, likeness
measured from "a different dragon" toward the sheet), cut down to the four head panels the rebuilt head
has: head side, 3/4, front and mouth open. The storm dragon's head (the "other" yardstick) is taken
from the step 31 pairs, so scores stay on the same scale. DreamSim needs torch, which the Acer has:
the pairs folder goes there by git, models/colour_eye_acer.sh runs the nets.
"""

import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from openblendeye import look_alike as LA  # noqa: E402

SHEET = "/mnt/project-files/open-blend-eye/dragon_fire/closeup/fire_closeup_sheet.png"
LAYOUT = os.path.join(ROOT, "openblendeye", "sheet_layouts", "fire_closeup.json")
OTHER = os.path.join(ROOT, "examples", "fire_head", "pairs", "final")
HEADS = ("head_front", "head_side", "head_34", "mouth_open")
if "--heads" in sys.argv:   # e.g. --heads head_front,head_side,head_34 (a head on the whole dragon has no open jaw)
    HEADS = tuple(sys.argv[sys.argv.index("--heads") + 1].split(","))
    del sys.argv[sys.argv.index("--heads"):sys.argv.index("--heads") + 2]


def prepare(renders, out):
    lay = json.load(open(LAYOUT))
    lay["panels"] = [p for p in lay["panels"] if p["name"] in HEADS]
    tmp = os.path.join(tempfile.mkdtemp(), "fire_closeup.json")
    json.dump(lay, open(tmp, "w"))
    LA.prepare(tmp, SHEET, renders, out)
    man = json.load(open(os.path.join(out, "manifest.json")))
    for e in man["panels"]:
        t = e["name"]
        for suf in (".png", "_mask.png"):
            shutil.copy(os.path.join(OTHER, f"{t}_other{suf}"), os.path.join(out, f"{t}_other{suf}"))
        e["files"]["other"] = f"{t}_other.png"
    json.dump(man, open(os.path.join(out, "manifest.json"), "w"), indent=1)


def score(out):
    r = LA.score(out)
    res = {}
    for p in r["panels"]:
        o = p["scores"]["ours"]
        res[p["name"]] = {"likeness": o.get("likeness"), "look": o["look"], "detail": o["detail"],
                          "colour": o["colour"], "note": o.get("note")}
        print(f"{p['name']:11s} likeness {o.get('likeness'):5.1f}  look {o['look']} detail {o['detail']} colour {o['colour']}")
    res["COLOUR"] = round(sum(v["likeness"] for v in res.values()) / len(res), 1)
    print("COLOUR EYE", res["COLOUR"])
    json.dump(res, open(os.path.join(out, "colour_eye.json"), "w"), indent=1)
    return res


if __name__ == "__main__":
    if sys.argv[1] == "--score":
        score(sys.argv[2])
    else:
        prepare(sys.argv[1], sys.argv[2])
