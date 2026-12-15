"""Plan big head-shape moves for the fire dragon, for the hand and eye loop, using proportional
editing (soft selection), the Edit Mode tool artists block proportions with before sculpting detail.

The close-up sheet's head is a wedge: the snout narrows and slopes down to a hooked nose, a heavy
brow hangs over each eye, the cheeks flare out behind the eyes and the lower jaw is slim. Ours is a
long, even, rounded box. Each move here is one of those differences, in two or three amounts, and
the eye judges every one alone and keeps it only if the head looks more like the sheet.

    python models/hand_plans/fire_head_shape.py --blend dragon.blend --out plan.json

Moves are measured in head lengths, so the same plan code fits another head through the Head frame.
"""

import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "addons"))

from obe_dragon_skin import head_details as hd  # noqa: E402


def r(v):
    return [round(float(x), 5) for x in v]


def main():
    blend, out = hd.arg("--blend"), hd.arg("--out")
    ob, arm = hd.open_scene(blend)
    H = hd.Head(ob, arm)
    P = H.real(H.W[H.upper])
    J = H.real(H.W[H.jaw])
    L = float(H.L * H.U)
    f, up, s = H.f, H.up, H.s
    tP, tJ = H.t(H.unit(P)), H.t(H.unit(J))
    te = float(H.t(H.unit(H.eye_c)))
    eyes = H.real(H.eye_pts)
    sideE = (eyes - H.real(H.eye_c)) @ s

    def at(Q, tq, t, d, band=0.012):
        sel = np.abs(tq - t) < band
        Qs = Q[sel]
        c = Qs.mean(0)
        return Qs[np.argmax((Qs - c) @ d)], c

    def eye_top(side):
        E = eyes[sideE * side > 0].mean(0)
        sel = (np.abs(tP - te) < 0.03) & (((P - E) @ s) * side > -0.01 * L)
        Q = P[sel]
        return Q[np.argmax(Q @ up + 0.4 * side * (Q @ s))], E

    def move(name, calls):
        return {"name": name, "calls": [{"type": "rest_pose", "params": {"armature": arm.name, "rest": True}}]
                + calls}

    def soft(point, mv=None, sc=None, rad=0.3, pivot=None, falloff="SMOOTH"):
        p = {"object": ob.name, "at": r(point), "radius": round(rad * L, 4), "falloff": falloff}
        if mv is not None:
            p["move"] = r(np.asarray(mv) * L)
        if sc is not None:
            p["scale"] = [round(float(x), 4) for x in sc]
        if pivot is not None:
            p["pivot"] = r(pivot)
        return {"type": "soft_move", "params": p}

    steps = []
    # 1. snout slopes down toward the nose: pull the top of the front snout down
    top85, _ = at(P, tP, 0.85, up)
    for k, a in (("small", 0.03), ("medium", 0.06), ("big", 0.10)):
        steps.append(move("snout slope %s" % k, [soft(top85, mv=-a * up, rad=0.35)]))
    # 2. nose hooks down at the very tip
    tip97, _ = at(P, tP, 0.97, up + 0.6 * f)
    for k, a in (("small", 0.025), ("big", 0.05)):
        steps.append(move("nose hook %s" % k, [soft(tip97, mv=-a * up + 0.01 * f, rad=0.15)]))
    # 3. snout narrows toward the front (the sheet's front view is a V): squeeze sideways about the
    #    snout's own middle; s is close to a world axis on this rig, so scale along that axis
    _, c80 = at(P, tP, 0.80, up)
    ax = int(np.argmax(np.abs(s)))
    for k, a in (("small", 0.88), ("big", 0.78)):
        sc = [1.0, 1.0, 1.0]
        sc[ax] = a
        steps.append(move("snout narrow %s" % k, [soft(c80, sc=sc, rad=0.35, pivot=c80)]))
    # 4. heavy brow over each eye: grab the brow above the eye forward, out and down a little
    for k, a in (("small", 0.03), ("big", 0.06)):
        calls = []
        for side in (1, -1):
            b, E = eye_top(side)
            calls.append(soft(b, mv=a * (0.6 * f - 0.5 * up + 0.5 * side * s), rad=0.12))
        steps.append(move("brow overhang %s" % k, calls))
    # 5. cheeks flare out behind the eyes
    for k, a in (("small", 0.03), ("big", 0.06)):
        calls = []
        for side in (1, -1):
            ch, _ = at(P, tP, te - 0.12, side * s - 0.3 * up)
            calls.append(soft(ch, mv=a * side * s, rad=0.18))
        steps.append(move("cheek flare %s" % k, calls))
    # 6. slimmer lower jaw: lift the jaw's underside
    jb, _ = at(J, tJ, 0.6, -up)
    for k, a in (("small", 0.025), ("big", 0.05)):
        steps.append(move("jaw slim %s" % k, [soft(jb, mv=a * up, rad=0.3)]))
    plan = {"about": "fire dragon head shape moves (soft selection), made by models/hand_plans/fire_head_shape.py",
            "object": ob.name, "armature": arm.name, "head_length": round(L, 4), "side_axis": ax,
            "steps": steps}
    with open(out, "w") as fh:
        json.dump(plan, fh, indent=1)
    print("plan", out, len(steps), "steps; head length %.3f; side %s" % (L, r(s)))


if __name__ == "__main__":
    main()
