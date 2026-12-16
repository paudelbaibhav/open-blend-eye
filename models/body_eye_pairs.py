"""The colour eye for the WHOLE dragon (build log step 36).

    python models/body_eye_pairs.py RENDERS_DIR OUT_DIR    # cut and align the four whole-body panels
    python models/body_eye_pairs.py --score OUT_DIR         # after net.json is in (Acer): print scores
    python models/body_eye_pairs.py RENDERS_DIR OUT_DIR --plan plans/storm.json   # any creature (step 44):
                                    # its sheet and layout from the plan, the yardstick the other sheet

The look-alike eye of step 28 (DreamSim look + DISTS detail + Lab colour; likeness measured from "a
different dragon in the same style" toward the sheet), on the turnaround's four whole-body views: front,
3/4, side and back (openblendeye/sheet_layouts/fire_body.json; the sheet is those four views cut from
Baibhav's 8-view turnaround and set side by side). The yardstick "other" is the storm dragon's own
turnaround, same four views: 0% = no closer to the fire sheet than the storm dragon's drawing is,
100% = the fire sheet itself. The nets need torch, which the Acer has (models/colour_eye_acer.sh).
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from openblendeye import look_alike as LA  # noqa: E402

P = "/mnt/project-files/open-blend-eye/whole_dragon/sheet/"
SHEET, OTHER_SHEET = P + "fire_body_sheet.png", P + "storm_body_sheet.png"
LAYOUT = os.path.join(ROOT, "openblendeye", "sheet_layouts", "fire_body.json")
OTHER_LAYOUT = os.path.join(ROOT, "openblendeye", "sheet_layouts", "storm_body.json")
VIEWS = ("body_front", "body_34", "body_side", "body_back")


def prepare(renders, out, plan=None):
    sheet, layout, osheet, olayout = SHEET, LAYOUT, OTHER_SHEET, OTHER_LAYOUT
    if plan:
        sys.path.insert(0, ROOT)
        from openblendeye.creature import load
        p = load(plan)
        sheet, layout, osheet, olayout = p["sheet"], p["layout"], p["other_sheet"], p["other_layout"]
    other = os.path.join(out, "_other")
    LA.prepare(olayout, osheet, "/nonexistent", other)
    LA.prepare(layout, sheet, renders, out)
    LA.add_other(out, other)


def score(out):
    r = LA.score(out)
    res = {}
    for p in r["panels"]:
        o = p["scores"]["ours"]
        res[p["name"]] = {"likeness": o.get("likeness"), "look": o.get("look"), "detail": o.get("detail"),
                          "colour": o.get("colour"), "outline": o.get("outline")}
        print(f"{p['name']:11s} likeness {o.get('likeness')}  look {o.get('look')} detail {o.get('detail')} "
              f"colour {o.get('colour')} outline {o.get('outline')}")
    vals = [v["likeness"] for v in res.values() if v["likeness"] is not None]
    res["COLOUR"] = round(sum(vals) / max(len(vals), 1), 1)
    print("COLOUR EYE (whole dragon)", res["COLOUR"])
    json.dump(res, open(os.path.join(out, "colour_eye.json"), "w"), indent=1)
    return res


if __name__ == "__main__":
    if sys.argv[1] == "--score":
        score(sys.argv[2])
    else:
        prepare(sys.argv[1], sys.argv[2], sys.argv[sys.argv.index("--plan") + 1] if "--plan" in sys.argv else None)
