"""Check the chair checks: the finished chair is clean, and planted mistakes are caught.

Builds models/chair.py, then plants four mistakes: a front leg lifted 3 mm off the floor
(so it also pokes 3 mm into the seat), a slat pushed 4 mm up into the top rail, and the
left apron moved 6 mm sideways. The clean chair must show no problem; the planted
chair must show the lifted leg, the slat poke and the broken symmetry.

    python tests/test_chair.py
"""

import os
import sys
import time

T0 = time.perf_counter()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "models"))

import bpy  # noqa: E402
import chair  # noqa: E402
from openblendeye import checks, collide  # noqa: E402


def findings(scene, out):
    fr = collide.run(scene, [1], out, tol=0.0005, image_frame=None)["frames"][1]
    legs = [ob.name for ob in checks.parts(scene) if ob.name.startswith("Leg_")]
    return {
        "pokes": {frozenset(p["objects"]): p["depth"] for p in fr["pairs"] if p["status"] == "poke-through"},
        "groups": len(checks.connections(fr)["groups"]),
        "floor": checks.floor_contact(scene, legs, tol=0.0005),
        "mirror": checks.mirror_x(scene),
    }


def main():
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "/tmp/obe_test_chair"
    rows, ok = [], True

    def check(what, good):
        nonlocal ok
        ok &= good
        rows.append(f"  {'ok  ' if good else 'FAIL'} {what}")

    clean = findings(chair.build(), os.path.join(out, "clean"))
    check("clean chair: nothing pokes through", not clean["pokes"])
    check("clean chair: one connected piece", clean["groups"] == 1)
    check("clean chair: all legs on the floor", clean["floor"]["ok"])
    check("clean chair: left and right mirror", clean["mirror"]["ok"])

    scene = chair.build()
    scene.objects["Leg_Front_R"].location.z += 0.003
    scene.objects["Slat_2"].location.z += 0.004
    scene.objects["Apron_L"].location.x += 0.006
    bpy.context.view_layer.update()
    bad = findings(scene, os.path.join(out, "planted"))
    lift = bad["floor"]["feet"]["Leg_Front_R"]
    check(f"lifted leg found {lift * 1000:.1f} mm off the floor (planted 3.0)", abs(lift - 0.003) < 0.0005)
    slat = bad["pokes"].get(frozenset({"Slat_2", "Rail_Top"}), 0)
    check(f"slat found {slat * 1000:.1f} mm into the top rail (planted 4.0)", abs(slat - 0.004) < 0.0005)
    names = {n for n, _m, _e in bad["mirror"]["unmatched"]}
    check("apron moved 6 mm breaks the mirror check", "Apron_L" in names)
    check("no other part flagged as off the floor", all(abs(z) < 0.0005 for n, z in bad["floor"]["feet"].items()
                                                         if n != "Leg_Front_R"))

    print("Chair checks test: " + ("PASS" if ok else "FAIL"))
    print("\n".join(rows))
    print(f"Total {time.perf_counter() - T0:.1f} s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
