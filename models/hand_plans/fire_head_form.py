"""Plan sculpt moves for the fire dragon's head form, for the hand and eye loop.

Reads the head from the rig (rest pose) the way the head steps do, and lays out brush strokes on
the skin where the close-up sheet shows form we lack: a heavy brow ridge over each eye, a cheek
ridge under it, raised nostrils, a groove down the snout bridge, a sharper lip line. Each move is
one step of the plan, so the eye judges it alone, in a light and a strong version.

    python models/hand_plans/fire_head_form.py --blend dragon.blend --out plan.json

Points are world space on the skin, so the plan is only good for this model in this file; the
moves themselves (which brush, where on a head, how big relative to the head) carry over to any
creature through the Head frame.
"""

import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "addons"))

from obe_dragon_skin import head_details as hd  # noqa: E402


def surface(H, P, t, d, band=0.012):
    """The skin point of the head slice at t that lies furthest along direction d from the
    slice's centre line."""
    tv = H.t(P)
    sel = np.abs(tv - t) < band
    if sel.sum() < 5:
        return None
    Q = P[sel]
    c = Q.mean(0)
    i = np.argmax((Q - c) @ d)
    return Q[i]


def path(H, P, t0, t1, dir_at, n=14):
    pts = []
    for t in np.linspace(t0, t1, n):
        d = dir_at(t)
        d = d / np.linalg.norm(d)
        q = surface(H, P, t, d)
        if q is not None:
            pts.append([round(float(x), 5) for x in q])
    return pts


def main():
    import bpy

    blend, out = hd.arg("--blend"), hd.arg("--out")
    ob, arm = hd.open_scene(blend)
    H = hd.Head(ob, arm)
    P = H.real(H.W[H.upper])          # world points of the upper head (no jaw)
    Pj = H.real(H.W[H.jaw])
    L = H.L * H.U
    te = float(H.t(H.unit(H.eye_c)))
    f, up, s = H.f, H.up, H.s
    eyes = H.real(H.eye_pts)
    sideE = (eyes - H.real(H.eye_c)) @ s

    def eye_dir(side):
        E = eyes[sideE * side > 0].mean(0)
        c = P[np.abs(H.t(H.unit(P)) - te) < 0.012].mean(0)
        d = E - c
        d -= (d @ f) * f
        return d / np.linalg.norm(d)

    class Frame:  # so surface() can use H.t on world points
        def t(self, Q):
            return H.t(H.unit(Q))

    F = Frame()
    steps = []
    for side, nm in ((1, "left"), (-1, "right")):
        ed = eye_dir(side)
        steps.append(("brow ridge " + nm, "Clay Strips",
                      path(F, P, te + 0.05, te - 0.09, lambda t, ed=ed: ed + 0.7 * up), 0.035 * L))
        steps.append(("cheek ridge " + nm, "Draw Sharp",
                      path(F, P, te - 0.01, te - 0.17, lambda t, ed=ed: ed - 0.5 * up, n=12), 0.02 * L))
        steps.append(("nostril " + nm, "Inflate/Deflate",
                      path(F, P, 0.95, 0.93, lambda t, side=side: up + 0.8 * side * s, n=3), 0.025 * L))
    steps.append(("snout bridge groove", "Crease Sharp",
                  path(F, P, 0.84, 0.58, lambda t: up, n=14), 0.015 * L))
    plan = {"about": "fire dragon head form moves, made by models/hand_plans/fire_head_form.py",
            "object": ob.name, "armature": arm.name, "head_length": round(float(L), 4), "steps": []}
    setup = [{"type": "rest_pose", "params": {"armature": arm.name, "rest": True}},
             {"type": "select", "params": {"objects": [ob.name]}},
             {"type": "mode", "params": {"mode": "SCULPT"}}]
    for name, brush, pts, rad in steps:
        if len(pts) < 2 and "nostril" not in name:
            continue
        A = np.array(pts)
        c = A.mean(0)
        hc = P[np.abs(F.t(P) - F.t(c[None])[0]) < 0.012].mean(0)
        out_d = c - hc
        out_d -= (out_d @ f) * f
        out_d /= np.linalg.norm(out_d)
        for k, strength in (("light", 0.35), ("strong", 0.7)):
            invert = "groove" in name
            steps_calls = setup + [
                {"type": "frame", "params": {"direction": [round(float(x), 4) for x in -out_d],
                                             "target": [round(float(x), 4) for x in c],
                                             "distance": round(float(0.9 * L), 4)}},
                {"type": "sculpt", "params": {"object": ob.name, "points": pts, "radius": round(float(rad), 4),
                                              "strength": strength, "brush": brush, "symmetry": "",
                                              "invert": invert}}]
            plan["steps"].append({"name": "%s %s" % (name, k), "calls": steps_calls})
    with open(out, "w") as fh:
        json.dump(plan, fh, indent=1)
    print("plan", out, len(plan["steps"]), "steps; head length", plan["head_length"])
    for st in plan["steps"]:
        print(" ", st["name"], len(st["calls"][-1]["params"]["points"]), "points")
    _ = bpy


if __name__ == "__main__":
    main()
