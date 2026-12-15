"""Candidate hand moves for the four mistakes the form eye found on the fire dragon's head (build
log step 31). Each stage offers a few amounts of one artist's move; the form loop applies each
amount, lets the form eye judge it, and keeps the best only if it beats the current head.

    python models/hand_plans/fire_head_fix.py --blend head.blend --stage snout_depth --out cands.json

Stages (what the sheet shows, against ours):
    snout_depth   the snout is a deep box at the front: lift the nose, drop the chin
    snout_len     a shorter snout: pull the front back toward the eye
    nose_hook     the nose curls over at the tip
    wedge         taper the tall snout front to a wedge (added after the old eye's check)
    brow          a heavy brow ridge pushed out over each eye
    eyes_deep     the eyes sit in under the brow, not bulging out of the skull
    horns         the horns rise up and back from the skull
    frills        the crown spikes and cheek frills in neat rows that fan back, not a cluster
    teeth         teeth sit inside the lips (shorter, rooted in the gums), not hanging like tusks
Moves are in head lengths (L) from the Head frame, so they scale with the head.
"""

import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "addons"))
sys.path.insert(0, os.path.join(HERE, ".."))

from obe_dragon_skin import head_details as hd  # noqa: E402


def r(v):
    return [round(float(x), 5) for x in v]


def main():
    blend, stage, out = hd.arg("--blend"), hd.arg("--stage"), hd.arg("--out")
    ob, arm = hd.open_scene(blend)
    H = hd.Head(ob, arm)
    W = H.real(H.W)            # world points (rest pose)
    L = float(H.L * H.U)
    f, up, s = H.f, H.up, H.s
    t = H.t(H.unit(W))
    side = W @ s
    cx = float(np.median(side[H.head]))
    mid = np.abs(side - cx) < 0.04 * L
    eye_c = H.real(H.eye_c)
    eyes = H.real(H.eye_pts)
    ax = int(np.argmax(np.abs(f)))        # the world axis nearest the snout direction

    rest = {"type": "rest_pose", "params": {"armature": arm.name, "rest": True}}

    def soft(at=None, mv=None, sc=None, rad=0.3, pick=0.0, pivot=None, rot=None, part=None, falloff="SMOOTH"):
        p = {"object": ob.name, "radius": round(rad * L, 4), "falloff": falloff}
        if at is not None:
            p["at"] = r(at)
        if pick:
            p["pick"] = round(pick * L, 4)
        if mv is not None:
            p["move"] = r(np.asarray(mv) * L)
        if sc is not None:
            p["scale"] = [round(float(x), 4) for x in sc]
        if pivot is not None:
            p["pivot"] = r(pivot)
        if rot is not None:
            p["rotate"] = r(rot[:3]) + [round(float(rot[3]), 2)]
        if part is not None:
            p["part"] = part
        return {"type": "soft_move", "params": p}

    def pick_pt(mask, score):
        i = np.where(mask)[0]
        return W[i[np.argmax(score(W[i]))]]

    seat_teeth = {"type": "seat", "params": {"objects": ["Fire_Dragon_Teeth"], "onto": ob.name}}
    cands = {}
    if stage == "snout_depth":
        nose = pick_pt(H.upper & mid & (t > 0.80) & (t < 0.95), lambda P: P @ up)
        chin = pick_pt(H.jaw & mid & (t > 0.75), lambda P: P @ f - 0.8 * (P @ up))
        # select the whole snout ahead of the eye and scale it up and down from the lip line (S Z
        # with proportional editing): a deeper box with a straight bridge, not a bump
        tip = pick_pt(H.head & mid, lambda P: P @ f)
        reach = float((tip - eye_c) @ f)
        lipz = float(np.median(W[hd.lip_lines(H)[0]] @ up))
        c = eye_c + 0.62 * reach * f
        c = c - (c @ up) * up + lipz * up
        ax_up = 2
        for k in (1.2, 1.35, 1.5):
            for pr in (0.4, 0.5):
                scv = [1.0, 1.0, 1.0]
                scv[ax_up] = k
                cands[f"deepen {k} pick{pr}"] = [rest, soft(c, sc=scv, pick=pr * reach / L, rad=0.45 * reach / L,
                                                            pivot=c), seat_teeth]
    elif stage == "wedge":
        # the deepened snout ends in a tall flat front; taper it to a wedge: squash the front of the
        # snout (upper and lower jaw) toward the lip line, most at the tip, nothing at the eye
        tip = pick_pt(H.head & mid, lambda P: P @ f)
        reach = float((tip - eye_c) @ f)
        lipz = float(np.median(W[hd.lip_lines(H)[0]] @ up))
        c = tip - (tip @ up) * up + lipz * up
        for k in (0.85, 0.75, 0.65):
            for rr in (0.6, 0.8):
                scv = [1.0, 1.0, 1.0]
                scv[2] = k
                cands[f"wedge {k} reach{rr}"] = [rest, soft(c, sc=scv, rad=rr * reach / L, pivot=c,
                                                            falloff="LINEAR"), seat_teeth]
    elif stage == "snout_len":
        tip = pick_pt(H.head & mid, lambda P: P @ f)
        e_f = float(eye_c @ f)
        reach = float(tip @ f) - e_f
        for k in (0.95, 0.9, 0.85):
            scv = [1.0, 1.0, 1.0]
            scv[ax] = k
            pv = eye_c.copy()
            cands[f"shorter {k}"] = [rest, soft(tip, sc=scv, rad=reach * 1.05 / L, pick=0.35 * reach / L,
                                                 pivot=pv, falloff="LINEAR"), seat_teeth]
    elif stage == "nose_hook":
        tip = pick_pt(H.upper & mid & (t > 0.9), lambda P: P @ f + 0.8 * (P @ up))
        for a in (0.02, 0.04, 0.06):
            cands[f"hook {a}"] = [rest, soft(tip, a * (0.6 * f - 0.8 * up) + 0.0 * s, rad=0.10), seat_teeth]
            cands[f"nose bump {a}"] = [rest, soft(tip, a * (0.4 * f + 0.9 * up), rad=0.12), seat_teeth]
    elif stage == "brow":
        calls = {}
        te = float(H.t(H.eye_c))
        for sg in (1, -1):
            E = eyes[((eyes @ s) - cx) * sg > 0].mean(0)
            near = H.upper & (np.abs(t - te) < 0.05) & ((side - cx) * sg > 0)
            # the skin just above and outside the eye: the brow ridge's place
            bp = pick_pt(near & ((W @ up) > E @ up), lambda P: -np.linalg.norm(P - (E + 0.06 * L * up), axis=1))
            calls[sg] = (bp, E)
        for a in (0.045, 0.07):
            cs = [rest]
            for sg, (bp, E) in calls.items():
                d = 0.55 * sg * s + 0.55 * f + 0.25 * up
                cs.append(soft(bp, a * d / np.linalg.norm(d), rad=0.14))
            cands[f"brow out {a}"] = cs
            cs = [rest]
            for sg, (bp, E) in calls.items():
                d = 0.5 * sg * s + 0.6 * f - 0.5 * up      # overhang: forward and down over the eye
                cs.append(soft(bp, a * d / np.linalg.norm(d), rad=0.14))
            cands[f"brow over {a}"] = cs
        # a shelf right on top of the eye (the sheet's brow sits just over the eye, not high on the
        # skull): the skin one eye-radius above the eye pushed out sideways and a little forward
        for k in (0.5, 0.8, 1.1):
            cs = [rest]
            for sg in (1, -1):
                Ei = eyes[((eyes @ s) - cx) * sg > 0]
                E = Ei.mean(0)
                er = float(np.linalg.norm(Ei - E, axis=1).max())
                skin = H.upper & ((side - cx) * sg > 0)
                bp = pick_pt(skin, lambda P: -np.linalg.norm(P - (E + 1.4 * er * up + 0.2 * er * f), axis=1))
                d = 0.75 * sg * s + 0.45 * f - 0.25 * up
                cs.append(soft(bp, k * er * d / np.linalg.norm(d) / L, rad=2.6 * er / L))
            cands[f"brow shelf {k}"] = cs
    elif stage == "eyes_deep":
        for a in (0.02, 0.035, 0.05):
            cs = [rest]
            for sg in (1, -1):
                Ei = eyes[((eyes @ s) - cx) * sg > 0]
                E = Ei.mean(0)
                er = float(np.linalg.norm(Ei - E, axis=1).max())
                cs.append(soft(E, a * (-sg * s - 0.4 * up), rad=(er * 2.2) / L, pick=er * 1.05 / L))
            cands[f"eyes in {a}"] = cs
    elif stage == "horns":
        me = ob.data
        tip = np.empty(len(me.vertices), np.float32)
        me.attributes["tip"].data.foreach_get("value", tip)
        pn = list(arm["part_names"])
        for deg in (10, 20, 30):
            for sense in (1, -1):
                cs = [rest]
                for nm in ("Horn_L", "Horn_R"):
                    m = H.part == pn.index(nm)
                    u = tip[m]
                    u = (u - u.min()) / max(u.max() - u.min(), 1e-6)
                    root = W[m][u < 0.06].mean(0)
                    cs.append(soft(rot=list(s) + [sense * deg], pivot=root, part=nm, rad=0.08))
                cands[f"horns {'+' if sense > 0 else '-'}{deg}"] = cs
    elif stage == "frills":
        # our own Dragon Skin add-on, upgraded: the crown spikes set out in rows (step_frills)
        for k in (1.2, 1.5, 1.8):
            cands[f"rows {k}"] = [rest, {"type": "details", "params": {"step": "frills", "options": {"crown-len": k},
                                                                      "replace": "Fire_Dragon_Crown"}}]
    elif stage == "teeth":
        for k in (0.8, 1.0, 1.25):
            cands[f"teeth {k}"] = [rest, {"type": "details", "params": {"step": "teeth", "options": {"tooth-len": k},
                                                                       "replace": "Fire_Dragon_Teeth"}}, seat_teeth]
        # shorter front fangs, set inside the lips
        for fang in (0.02, 0.04):
            for tin in (0.02, 0.03):
                o = {"tooth-len": 1.0, "fang": fang, "tooth-in": tin}
                cands[f"teeth in {fang} {tin}"] = [rest, {"type": "details", "params": {
                    "step": "teeth", "options": o, "replace": "Fire_Dragon_Teeth"}}, seat_teeth]
        # no long lower fangs at the front (they rose in front of the nose pad)
        o = {"tooth-len": 1.0, "fang": 0.03, "lower-fang": 0.0, "tooth-in": 0.02}
        cands["teeth in low0"] = [rest, {"type": "details", "params": {"step": "teeth", "options": o,
                                                                    "replace": "Fire_Dragon_Teeth"}}, seat_teeth]
    else:
        raise SystemExit("no stage %r" % stage)
    json.dump(cands, open(out, "w"), indent=1)
    print("CANDS", len(cands))


if __name__ == "__main__":
    main()
