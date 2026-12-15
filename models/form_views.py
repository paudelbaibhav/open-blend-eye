"""The form eye's pictures (build log step 31): clay views of a creature's head with a see-through
background, and the head's landmarks (snout tip, eye, chin, mouth corner, horns) projected into
each picture, so openblendeye/form_eye.py can compare shape alone with the sheet.

    python models/form_views.py --blend head.blend --out DIR [--size 512] [--samples 4] [--engine workbench]
                                [--jaw 45] [--lift 20] [--only side,mouth,34,front]

Same view directions as the look-alike check (models/lookdev_preview.py): side, 3/4, front and
the side with the jaw open. Wings, legs and the tail are cut away (only in these pictures, the file
is not saved), because the sheet's head views show the head and neck alone. One gray clay material
on everything: colour cannot move this eye, only form can.
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "addons"))
sys.path.insert(0, HERE)

import lookdev_preview as LP  # noqa: E402

CUT = ("Wing_L", "Membrane_L", "Wing_R", "Membrane_R", "Leg_FL", "Leg_FR", "Leg_HL", "Leg_HR", "Spade")


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def cut_parts(ob, arm, names=CUT):
    """Delete the vertices of the named parts (wings, legs) from this picture's copy of the mesh."""
    import bmesh

    me = ob.data
    pn = list(arm["part_names"])
    part = np.empty(len(me.vertices), np.int32)
    me.attributes["part"].data.foreach_get("value", part)
    kill = np.isin(part, [pn.index(n) for n in names if n in pn])
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.where(kill)[0]], context="VERTS")
    bm.to_mesh(me)
    bm.free()
    me.update()


def landmarks(ob, arm):
    """Vertex indices of the head's landmarks (rest pose), on the dragon's left side where it matters."""
    from obe_dragon_skin import head_details as hd

    H = hd.Head(ob, arm)
    W, f, up, s = H.W, H.f, H.up, H.s
    side = W @ s
    cx = np.median(side[H.head])                 # the head's middle line
    mid = np.abs(side - cx) < 0.03 * H.L
    out = {}
    up_i = np.where(H.upper & mid)[0]
    out["snout_tip"] = int(up_i[np.argmax(W[up_i] @ f)])
    jw = np.where(H.jaw & mid)[0]
    out["chin"] = int(jw[np.argmax(W[jw] @ f - 0.6 * (W[jw] @ up))])
    ups, _ = hd.lip_lines(H)
    left = ups[(W[ups] @ s) > cx]
    out["mouth_corner"] = int(left[np.argmin(H.t(W[left]))])
    me = ob.data
    eye = np.empty(len(me.vertices) * 3, np.float32)
    me.attributes["eye"].data.foreach_get("vector", eye)
    ei = np.where(eye.reshape(-1, 3)[:, 2] > 0.3)[0]
    out["eye_L"] = [int(i) for i in ei[(W[ei] @ s) > cx]]
    out["eye_R"] = [int(i) for i in ei[(W[ei] @ s) < cx]]
    pn = list(arm["part_names"])
    tip = np.empty(len(me.vertices), np.float32)
    me.attributes["tip"].data.foreach_get("value", tip)
    for nm in ("Horn_L", "Horn_R"):
        m = np.where(H.part == pn.index(nm))[0]
        u = tip[m]
        u = (u - u.min()) / max(u.max() - u.min(), 1e-6)
        out[nm] = [int(i) for i in m[::4]]
        out[nm + "_u"] = [round(float(x), 4) for x in u[::4]]
    # brow: the ridge over the left eye, the skin point above the eye that stands out furthest
    # to the side (a heavy brow is a shelf over the eye; the top of the skull is not the brow)
    EL = W[out["eye_L"]]
    E = EL.mean(0)
    er = float(np.linalg.norm(EL - E, axis=1).max())
    d = W - E
    skin = H.part == list(arm["part_names"]).index("Head")
    near = np.where(H.upper & skin & (side > cx) & (np.abs(d @ f) < 1.5 * er) & (d @ up > 0.3 * er)
                    & (d @ up < 3.0 * er))[0]
    out["brow_L"] = int(near[np.argmax(d[near] @ s)])
    return out


def project(sc, cam, P):
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector

    rx, ry = sc.render.resolution_x, sc.render.resolution_y
    out = []
    for p in P:
        v = world_to_camera_view(sc, cam, Vector(p))
        out.append([v.x * rx, (1 - v.y) * ry])
    return np.array(out)


def main():
    import bpy

    from obe_dragon_skin import preview as pv

    blend, outd = arg("--blend"), arg("--out", "form_views")
    size, samples = int(arg("--size", 512)), int(arg("--samples", 4))
    jaw = float(arg("--jaw", 45))
    lift = float(arg("--lift", 20))
    only = set(arg("--only", "side,mouth,34,front").split(","))
    os.makedirs(outd, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    sc.timeline_markers.clear()
    sc.render.use_compositing = False
    sc.render.use_sequencer = False
    ob, arm = bpy.data.objects["Fire_Dragon"], bpy.data.objects["Fire_Rig"]
    for o in bpy.data.objects:
        if o.type in ("MESH", "CURVES"):
            if o.animation_data:
                o.animation_data_clear()
            o.hide_render = not o.name.startswith("Fire_Dragon")
            if o.type == "CURVES":
                o.hide_render = True
    arm.data.pose_position = "REST"
    cut_parts(ob, arm)
    lm = landmarks(ob, arm)
    pv.studio(sc)
    pv.cycles(sc, res=(size, size), samples=samples, denoise=False)
    if arg("--engine", "cycles") == "workbench":
        # grey solid preview: no light paths at all, the quickest clay picture for the loop
        sc.render.engine = "BLENDER_WORKBENCH"
        sh = sc.display.shading
        sh.light, sh.color_type, sh.single_color = "STUDIO", "SINGLE", (0.55, 0.55, 0.56)
        sh.show_cavity = True
        sc.display.render_aa = "8"
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
    mat = bpy.data.materials.new("OBE_Form_Clay")
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.55, 0.55, 0.56, 1)
    b.inputs["Roughness"].default_value = 0.65
    sc.view_layers[0].material_override = mat

    f, s = LP.head_axes(arm)
    up = np.array([0, 0, 1.0])
    me = ob.data
    pn = list(arm["part_names"])
    part = np.empty(len(me.vertices), np.int32)
    me.attributes["part"].data.foreach_get("value", part)
    sel = lambda names: np.isin(part, [pn.index(n) for n in names if n in pn])
    H = LP.world_pts(ob, sel(["Head", "Horn_L", "Horn_R"]))
    neck = LP.world_pts(ob, sel(["Head"]))
    views = {"side": (np.r_[H, neck], s + 0.05 * up, 1.1, 0),
             "34": (H, f + s + 0.25 * up, 1.1, 0),
             "front": (H, f + 0.1 * up, 1.15, 0),
             "mouth": (np.r_[H, neck], s + 0.3 * f + 0.1 * up, 1.25, jaw)}
    report = {"landmarks": {}, "size": size}
    cams = {}
    for name, (P, dv, margin, jdeg) in views.items():
        if name not in only:
            continue
        if jdeg:
            LP.open_jaw(arm, jdeg, lift)
            if lift:
                P = np.r_[LP.posed_pts(ob, sel(["Head", "Horn_L", "Horn_R"])), LP.posed_pts(ob, sel(["Head"]))]
        else:
            arm.data.pose_position = "REST"
        bpy.context.view_layer.update()
        az, el = LP.az_el(dv)
        pv.aim_camera(sc, P, az, el, lens=70, margin=margin)
        cam = sc.camera
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        em = ev.to_mesh()
        V = np.empty(len(em.vertices) * 3)
        em.vertices.foreach_get("co", V)
        ev.to_mesh_clear()
        M = np.array(ob.matrix_world)
        Wp = V.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
        pts = {}
        for k, v in lm.items():
            if k.endswith("_u"):
                continue
            if isinstance(v, list):
                if k.startswith("Horn"):
                    pts[k] = project(sc, cam, Wp[v]).round(1).tolist()
                else:
                    pts[k] = project(sc, cam, Wp[v].mean(0)[None])[0].round(1).tolist()
            else:
                pts[k] = project(sc, cam, Wp[v][None])[0].round(1).tolist()
        for k in ("Horn_L_u", "Horn_R_u"):
            pts[k] = lm[k]
        report["landmarks"][name] = pts
        pv.render(sc, os.path.join(outd, f"{name}.png"))
        cams[name] = (cam.matrix_world.copy(), jdeg)
        arm.data.pose_position = "REST"
    # second pass, the skull alone: the skin with the horns and the back spikes cut away, no crown
    # spikes, no teeth (the sheet's skull outline is traced by hand under its spikes); and the
    # teeth alone, with the skin holding them out, so only the teeth that show are left
    cut_parts(ob, arm, ("Horn_L", "Horn_R", "Spikes", "Body"))   # the neck too: the sheet's neck is traced only to the throat
    crown, teeth = bpy.data.objects.get("Fire_Dragon_Crown"), bpy.data.objects.get("Fire_Dragon_Teeth")
    for name, (mw, jdeg) in cams.items():
        if jdeg:
            LP.open_jaw(arm, jdeg, lift)
            if lift:
                P = np.r_[LP.posed_pts(ob, sel(["Head", "Horn_L", "Horn_R"])), LP.posed_pts(ob, sel(["Head"]))]
        else:
            arm.data.pose_position = "REST"
        bpy.context.view_layer.update()
        sc.camera.matrix_world = mw
        for o in (crown, teeth):
            if o:
                o.hide_render = True
        pv.render(sc, os.path.join(outd, f"skull_{name}.png"))
        if teeth:
            teeth.hide_render = False
            ob.is_holdout = True
            pv.render(sc, os.path.join(outd, f"teeth_{name}.png"))
            ob.is_holdout = False
        arm.data.pose_position = "REST"
    json.dump(report, open(os.path.join(outd, "landmarks.json"), "w"))
    print("form views done", outd)


if __name__ == "__main__":
    main()
