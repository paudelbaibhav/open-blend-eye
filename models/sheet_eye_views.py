"""Pictures for both eyes from a head built by models/sheet_head.py (build log step 34).

    python models/sheet_eye_views.py --blend head.blend --out DIR [--size 640] [--jaw 75] [--paint paint.json]

The form eye (step 31) was written for the old rigged dragon (form_views.py needs Fire_Dragon and
Fire_Rig). The rebuilt head has no rig, so this file makes the same pictures from it:

* side.png, 34.png, front.png, mouth.png: grey clay, see-through background (form eye)
* skull_*.png: the skin alone, no horns, spikes or teeth, neck cut at the throat (form eye's skull)
* teeth_*.png: the teeth that show past the lips (form eye's teeth check)
* colour_*.png: the painted head, same cameras (colour eye, gap eye)
* renders/fire_head_side.png etc.: the colour pictures under the names the look-alike eye reads
* landmarks.json: snout tip, eyes, brow, chin, mouth corner and the horns, projected into each picture

The jaw opens on the Jaw_Hinge empty for the mouth view. Colours come from clay_views.paint_new, with
the overrides in --paint (a JSON of colour names, see clay_views.PAINT).
"""

import json
import math
import os
import sys

import bpy  # noqa: I001
import bmesh
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "addons"))
sys.path.insert(0, HERE)

from obe_dragon_skin import preview as pv  # noqa: E402

S, NX, NY, Y0, Z0 = 0.0066, 20, 238, -1.82, 32.55
CORNER = (140.0, 244.0)
# camera directions (from the head toward the camera); snout is -Y, the near (left) side is +X
VIEWS = {"side": ((1, 0, 0.03), 1.12, 0), "34": ((0.62, -0.78, 0.08), 1.12, 0),
         "front": ((0, -1, 0.06), 1.12, 0), "mouth": ((1, -0.25, 0.08), 1.18, 1)}
LA_NAME = {"side": "head_side", "34": "head_34", "front": "head_front", "mouth": "mouth_open"}


def arg(name, default=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


def W(x, y, lat=0.0):
    return np.array((lat * S, Y0 + (x - NX) * S, Z0 - (y - NY) * S))


def to_px(co):
    return np.c_[(co[:, 1] - Y0) / S + NX, NY - (co[:, 2] - Z0) / S, co[:, 0] / S]


def world(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    ev.to_mesh_clear()
    M = np.array(ob.matrix_world)
    return V.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]


def project(sc, cam, P):
    from bpy_extras.object_utils import world_to_camera_view

    rx, ry = sc.render.resolution_x, sc.render.resolution_y
    out = []
    for p in P:
        v = world_to_camera_view(sc, cam, Vector(p))
        out.append([v.x * rx, (1 - v.y) * ry])
    return np.array(out)


def horn_u(ob):
    """0 at the horn's root, 1 at its tip: distance along the horn from its widest (root) ring."""
    P = world(ob)
    ends = P[np.argsort(np.abs(P[:, 0]))[:20]].mean(0)  # the root is the end nearest the middle line
    d = np.linalg.norm(P - ends, axis=1)
    return P, (d - d.min()) / max(d.max() - d.min(), 1e-6)


def landmarks():
    """World positions (this pose) of the form eye's landmarks."""
    sk, jw = bpy.data.objects["Head_Skull"], bpy.data.objects["Head_Jaw"]
    Ps, Pj = world(sk), world(jw)
    out = {}
    mid = np.abs(Ps[:, 0]) < 4 * S
    i = np.where(mid)[0]
    out["snout_tip"] = Ps[i[np.argmin(Ps[i, 1])]]
    mj = np.where(np.abs(Pj[:, 0]) < 4 * S)[0]
    # the chin: the jaw's front-bottom point (most forward, then lowest), in this pose
    out["chin"] = Pj[mj[np.argmax(-Pj[mj, 1] - 0.6 * Pj[mj, 2])]]
    c = W(*CORNER, 0)
    near = np.where(Ps[:, 0] > 0)[0]
    d = np.linalg.norm(Ps[near][:, 1:] - c[1:], axis=1)
    k = near[np.argsort(d)[:40]]
    out["mouth_corner"] = Ps[k[np.argmax(Ps[k, 0])]]
    for side in ("L", "R"):
        out["eye_" + side] = world(bpy.data.objects["Eye_" + side]).mean(0)
    E = out["eye_L"]
    EL = world(bpy.data.objects["Eye_L"])
    er = float(np.linalg.norm(EL - E, axis=1).max())
    dd = Ps - E
    nb = np.where((Ps[:, 0] > 0) & (np.abs(dd[:, 1]) < 1.5 * er) & (dd[:, 2] > 0.3 * er) & (dd[:, 2] < 3.0 * er))[0]
    out["brow_L"] = Ps[nb[np.argmax(dd[nb, 0])]]
    horns = {}
    for side in ("L", "R"):
        P, u = horn_u(bpy.data.objects["Horn_" + side])
        horns["Horn_" + side] = (P[::3], u[::3])
    return out, horns


def cut_neck(ob):
    """The skull pass: drop the neck below and behind the jaw, as the sheet's skull trace does."""
    P = world(ob)
    px = to_px(P)
    kill = np.where((px[:, 0] > 215) | ((px[:, 0] > 150) & (px[:, 1] > 262)))[0]
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[j] for j in kill], context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def main():
    blend, outd = arg("--blend"), arg("--out", "eye_views")
    size, samples = int(arg("--size", 640)), int(arg("--samples", 4))
    jaw = float(arg("--jaw", 75))
    only = arg("--only", "side,34,front,mouth").split(",")
    os.makedirs(os.path.join(outd, "renders"), exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=blend)
    import clay_views as CV

    if arg("--paint"):
        pj = json.load(open(arg("--paint")))
        # step 35: the picked palette and the seam knobs ride in the same file under their own keys
        CV.PAINT35.update(pj.pop("_p35", {}))
        CV.SEAM35.update(pj.pop("_seam35", {}))
        CV.GLOW35 = pj.pop("_glow35", CV.GLOW35)
        CV.PAINT.update(pj)
    sc = bpy.context.scene
    sc.render.use_compositing = sc.render.use_sequencer = False
    sc.timeline_markers.clear()
    objs = [o for o in bpy.data.objects if o.type == "MESH"]
    for o in objs:
        o.hide_render = bool(o.users_collection and o.users_collection[0].name == "Sheet_Head_Base")
    show = [o for o in objs if not o.hide_render]
    pv.studio(sc)
    pv.cycles(sc, res=(size, size), samples=samples, denoise=False)
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    hinge = bpy.data.objects["Jaw_Hinge"]

    # step 35: in the sheet's roar the head is thrown back: the upper head lifts on the jaw hinge while
    # the lower jaw drops, so the open mouth faces forward (with the jaw alone dropping 70 degrees the
    # lower teeth hang straight down the throat and the mouth reads closed). --lift DEG turns the upper
    # head up by DEG about the hinge, fading out into the neck; the jaw then opens by jaw - lift from
    # level, so the angle between the jaws stays --jaw.
    lift = float(arg("--lift", 0.0))
    lifted = {}
    if lift:
        piv = np.array(hinge.matrix_world.translation)
        th = -math.radians(lift)
        R = np.array([[1, 0, 0], [0, math.cos(th), -math.sin(th)], [0, math.sin(th), math.cos(th)]])

        def sm(x):
            x = np.clip(x, 0, 1)
            return x * x * (3 - 2 * x)

        def lift_of(o):
            n = len(o.data.vertices)
            co = np.empty(n * 3)
            o.data.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            M = np.array(o.matrix_world)
            P = co @ M[:3, :3].T + M[:3, 3]
            px = to_px(P)
            w = sm((205 - px[:, 0]) / 40.0) * sm((268 - px[:, 1]) / 14.0)
            Q = P + w[:, None] * ((P - piv) @ R.T + piv - P)
            Mi = np.linalg.inv(M)
            lifted[o.name] = (co.ravel().copy(), (Q @ Mi[:3, :3].T + Mi[:3, 3]).ravel())

        for o in objs:
            if not o.hide_render and o.parent != hinge and o.type == "MESH":
                lift_of(o)

    def pose(open_):
        for nm, (rest, up) in lifted.items():
            bpy.data.objects[nm].data.vertices.foreach_set("co", up if open_ else rest)
            bpy.data.objects[nm].data.update()
        hinge.rotation_euler = (math.radians((jaw - lift) if open_ else 0.0), 0, 0)
        bpy.context.view_layer.update()

    # cameras, fitted on the head (skull, jaw, horns, crown) in each pose
    cams, report = {}, {"landmarks": {}, "size": size, "jaw": jaw}
    for v in only:
        dv, margin, op = VIEWS[v]
        pose(op)
        P = np.vstack([world(o)[::7] for o in show])
        az, el = math.degrees(math.atan2(dv[0], -dv[1])), math.degrees(math.asin(dv[2] / np.linalg.norm(dv)))
        cam = pv.aim_camera(sc, P, az, el, lens=70, margin=margin, name="Cam_" + v)
        cams[v] = cam
        lm, horns = landmarks()
        pts = {k: project(sc, cam, [p])[0].round(1).tolist() for k, p in lm.items()}
        for k, (Hp, u) in horns.items():
            pts[k] = project(sc, cam, Hp).round(1).tolist()
            pts[k + "_u"] = [round(float(x), 4) for x in u]
        pts["_neck_cut"] = project(sc, cam, [W(250, 450, 0)])[0].round(1).tolist()
        report["landmarks"][v] = pts

    def shoot(prefix, tag=""):
        for v in only:
            pose(VIEWS[v][2])
            sc.camera = cams[v]
            pv.render(sc, os.path.join(outd, f"{prefix}{v}{tag}.png"))

    # 1 colour (the painted head), 2 clay, 3 skull alone, 4 teeth alone
    sc.view_layers[0].material_override = None
    # step 35 fix: paint in the rest pose (the paint reads world positions; painted after the mouth
    # view's camera, the jaw's lip band and belly were cut on the opened jaw, and with --lift the
    # upper lip band on the lifted head)
    pose(False)
    CV.paint_new()
    sc.cycles.samples = max(samples * 3, 12)
    sc.cycles.use_denoising = True
    shoot("colour_")
    from PIL import Image

    for v in only:
        # the look-alike eye centres the cut-out: end the neck flat where the sheet's panel ends it
        # (about 450 sheet pixels down), not at our neck's pointed end
        im = np.array(Image.open(os.path.join(outd, f"colour_{v}.png")))
        row = int(report["landmarks"][v]["_neck_cut"][1])
        im[max(row, 0):, :, 3] = 0
        Image.fromarray(im).save(os.path.join(outd, "renders", f"fire_{LA_NAME[v]}.png"))
    sc.cycles.samples, sc.cycles.use_denoising = samples, False
    mat = bpy.data.materials.new("OBE_Form_Clay")
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.55, 0.55, 0.56, 1)
    b.inputs["Roughness"].default_value = 0.65
    sc.view_layers[0].material_override = mat
    shoot("")
    skin = [bpy.data.objects["Head_Skull"], bpy.data.objects["Head_Jaw"], bpy.data.objects["Head_Skull_Lids"],
            bpy.data.objects["Eye_L"], bpy.data.objects["Eye_R"]]
    pose(False)
    cut_neck(bpy.data.objects["Head_Skull"])
    if lift:
        lift_of(bpy.data.objects["Head_Skull"])
    for o in show:
        o.hide_render = o not in skin
    shoot("skull_")
    teeth = [o for o in objs if o.name.startswith("Head_Teeth")]
    for o in show:
        o.hide_render = o not in skin + teeth
        o.is_holdout = o in skin
    shoot("teeth_")
    json.dump(report, open(os.path.join(outd, "landmarks.json"), "w"))
    print("eye views done", outd)


if __name__ == "__main__":
    main()
