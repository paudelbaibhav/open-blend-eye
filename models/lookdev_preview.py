"""Look dev previews (step 27): the close-up sheet's views rendered from our dragons, side by side
with the sheets, a short turntable of each dragon and one fight frame with the glow on.

    python models/lookdev_preview.py --blend dragon_fight_lookdev.blend --sheets DIR --out OUT_DIR
           [--samples 24] [--size 512] [--turntable 48] [--fight-frame 300]
           [--only head_front,mouth_open] [--dragons fire] [--gray] [--prefix gray_] [--transparent]

--only renders just the named views (the look-alike check uses this to add a view), --gray renders
every surface in one plain gray material with the fur hidden (a deliberately worse render, used to
test that the look-alike check scores it lower), --prefix goes in front of each file name,
--transparent saves the views with a see-through background (RGBA), so the look-alike check can cut
the dragon out exactly.
mouth_open is the side of the head in a roar: head raised 20 degrees, jaw opened 45 by the rig's Jaw bone
(--lift, --jaw; before step 31 the jaw alone opened 28).

Rest pose, plain gray studio like the sheets, Cycles on the CPU. These are checks of the look, not
final frames: no lighting stage, no effects.
"""

import math
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "addons"))
sys.path.insert(0, HERE)  # models/ (pose_dragon), also when run by a Blender program


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def world_pts(ob, mask=None, step=1):
    me = ob.data
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    V = V.reshape(-1, 3)
    if mask is not None:
        V = V[mask]
    V = V[::step]
    M = np.array(ob.matrix_world)
    return V @ M[:3, :3].T + M[:3, 3]


def attr(me, name, kind="value"):
    a = me.attributes[name]
    n = len(a.data)
    if kind == "vector":
        x = np.empty(n * 3, np.float32)
        a.data.foreach_get("vector", x)
        return x.reshape(-1, 3)
    x = np.empty(n, np.float32)
    a.data.foreach_get("value", x)
    return x


def head_axes(arm):
    M = np.array(arm.matrix_world)[:3, :3]
    b = arm.data.bones["Head"]
    f = M @ (np.array(b.tail_local) - np.array(b.head_local))
    f[2] = 0
    f /= np.linalg.norm(f)
    s = np.cross([0, 0, 1.0], f)  # the dragon's left
    return f, s


def posed_pts(ob, mask=None, step=1):
    """World points of the posed (evaluated) mesh: frames a view whose pose moves the head."""
    import bpy

    dg = bpy.context.evaluated_depsgraph_get()
    me = ob.evaluated_get(dg).to_mesh()
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    ob.evaluated_get(dg).to_mesh_clear()
    V = V.reshape(-1, 3)
    if mask is not None and len(mask) == len(V):   # a cut mesh (form_views) has only the head left
        V = V[mask]
    V = V[::step]
    M = np.array(ob.matrix_world)
    return V @ M[:3, :3].T + M[:3, 3]


def open_jaw(arm, deg, lift=0.0):
    """Rest pose everywhere except the jaw, opened by the rig's Jaw bone (pose_dragon.jaw_open).
    lift raises the head that many degrees first (the sheet's roar: the snout goes up as the jaw
    drops, so the mouth opens wide without the chin swinging back into the neck)."""
    import pose_dragon as PD

    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.scale = (1, 1, 1)
    arm.data.pose_position = "POSE"
    import bpy

    bpy.context.view_layer.update()
    if lift:
        pb = arm.pose.bones["Head"]
        side = (arm.matrix_world.to_3x3() @ pb.matrix.to_3x3()).col[0]
        before = (arm.matrix_world @ pb.tail).z
        PD.turn(arm, "Head", side, lift)
        if (arm.matrix_world @ arm.pose.bones["Head"].tail).z < before:
            PD.turn(arm, "Head", side, -2 * lift)
    PD.jaw_open(arm, deg)
    bpy.context.view_layer.update()


def az_el(d):
    d = np.asarray(d, float)
    d /= np.linalg.norm(d)
    return math.degrees(math.atan2(d[0], -d[1])), math.degrees(math.asin(d[2]))


def main():
    import bpy

    from obe_dragon_skin import preview as pv

    blend, out = arg("--blend"), arg("--out", "lookdev_preview")
    sheets = arg("--sheets")
    samples, size = int(arg("--samples", 24)), int(arg("--size", 512))
    only = set(arg("--only").split(",")) if arg("--only") else None
    gray, prefix = "--gray" in sys.argv, arg("--prefix", "")
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene

    fight_frame = arg("--fight-frame")
    if fight_frame:
        # one frame of the fight through its own shot camera, glow on: a look check in context
        f = int(fight_frame)
        sc.frame_set(f)
        cams = sorted((m.frame, m.camera) for m in sc.timeline_markers if m.camera and m.frame <= f)
        if cams:
            sc.camera = cams[-1][1]
        pv.cycles(sc, res=(960, 540), samples=samples)
        sc.render.use_compositing = True
        sc.render.compositor_device = "CPU"  # the bloom runs on the CPU (no GPU needed)
        sc.render.use_sequencer = False
        sc.render.filepath = os.path.join(out, f"fight_frame_{f}.png")
        bpy.ops.render.render(write_still=True)
        bpy.ops.wm.open_mainfile(filepath=blend)
        sc = bpy.context.scene

    # rest pose in a plain studio
    sc.timeline_markers.clear()
    sc.render.use_compositing = False
    sc.render.use_sequencer = False
    for nm in ("Clouds", "Peak"):
        if nm in bpy.data.objects:
            bpy.data.objects[nm].hide_render = True
    for r in ("Fire_Rig", "Storm_Rig"):
        if r in bpy.data.objects:
            bpy.data.objects[r].data.pose_position = "REST"
    for o in bpy.data.objects:
        if o.type in ("MESH", "CURVES") and o.animation_data:
            o.animation_data_clear()
    pv.studio(sc)
    pv.cycles(sc, res=(size, size), samples=samples)
    if "--transparent" in sys.argv:
        sc.render.film_transparent = True
        sc.render.image_settings.color_mode = "RGBA"
    if gray:
        # the worse render: no skin, no fur, one gray clay material on everything
        mat = bpy.data.materials.new("OBE_Gray_Clay")
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (0.5, 0.5, 0.5, 1)
        bsdf.inputs["Roughness"].default_value = 0.6
        sc.view_layers[0].material_override = mat
        for o in bpy.data.objects:
            if o.type == "CURVES":
                o.hide_render = True

    def show(prefix):
        for o in bpy.data.objects:
            if o.name.startswith(("Fire_Dragon", "Storm_Dragon")):
                o.hide_render = not o.name.startswith(prefix)

    shots = {}
    which = set(arg("--dragons", "fire,storm").split(","))
    for d, rig, label in (("Fire_Dragon", "Fire_Rig", "fire"), ("Storm_Dragon", "Storm_Rig", "storm")):
        if label not in which:
            continue
        ob, arm = bpy.data.objects[d], bpy.data.objects[rig]
        me = ob.data
        pn = list(arm["part_names"])
        part = np.empty(len(me.vertices), np.int32)
        me.attributes["part"].data.foreach_get("value", part)
        sel = lambda names: np.isin(part, [pn.index(n) for n in names if n in pn])
        f, s = head_axes(arm)
        up = np.array([0, 0, 1.0])
        head = ["Head", "Horn_L", "Horn_R", "Antler_L", "Antler_R"]
        H = world_pts(ob, sel(head))
        neck_ctx = world_pts(ob, sel(["Head"]))
        eye = attr(me, "eye", "vector")
        E = world_pts(ob, eye[:, 2] > 0.3)
        E = E[np.argsort(E @ s)][-max(len(E) // 2, 1):]  # the left eye
        ec = E.mean(0)
        dorsal = attr(me, "dorsal")
        su = attr(me, "spine_u")
        body = sel(["Body"])
        mid = np.median(su[body])
        side_pts = world_pts(ob, body & (np.abs(su - mid) < 0.25) & (np.abs(dorsal) < 0.35))
        side_pts = side_pts[(side_pts - side_pts.mean(0)) @ s > 0]
        sc_c = side_pts.mean(0)
        feet = sel(["Leg_FL"])
        FL = world_pts(ob, feet)
        FL = FL[FL[:, 2] < np.percentile(FL[:, 2], 45)]
        views = [("head_front", H, f + 0.1 * up, 1.15),
                 ("head_side", np.r_[H, neck_ctx], s + 0.05 * up, 1.1),
                 ("head_34", H, f + s + 0.25 * up, 1.1),
                 ("eye", np.vstack([E, ec + 0.06 * s + 0.12 * f, ec - 0.12 * f]), s + 0.4 * f + 0.15 * up, 1.0),
                 ("scales", np.vstack([sc_c + 0.3 * up, sc_c - 0.3 * up, sc_c + 0.3 * f, sc_c - 0.3 * f]), s + 0.1 * up, 1.0),
                 ("front_foot", FL, f + 0.6 * s + 0.2 * up, 1.1)]
        if label == "fire":
            views.append(("wing", world_pts(ob, sel(["Wing_L", "Membrane_L"]), 5), s + 0.6 * up - 0.2 * f, 1.08))
        else:
            hc = H.mean(0)
            near = world_pts(ob, sel(["Head", "Mane", "Beard", "Whisker_L", "Antler_L"]), 3)
            near = near[np.linalg.norm(near - hc, axis=1) < 1.3]
            views.append(("whiskers_mane", near, s - 0.35 * f + 0.15 * up, 1.0))
            T = world_pts(ob, sel(["Tuft"]), 3)
            tc = T.mean(0)
            tail = world_pts(ob, sel(["Body", "Tuft"]), 5)
            tail = tail[np.linalg.norm(tail - tc, axis=1) < 1.0]
            views.append(("tail_tip", tail, s + 0.25 * up, 1.05))
        views.append(("full", world_pts(ob, None, 25), f + 1.3 * s + 0.45 * up, 1.08))
        # the sheet's "Head - Mouth Open": the side of the head a little toward the front, jaw open
        views.append(("mouth_open", np.r_[H, neck_ctx], s + 0.3 * f + 0.1 * up, 1.25))
        show(d)
        shots[label] = []
        for name, P, dv, margin in views:
            if only and name not in only:
                continue
            az, el = az_el(dv)
            lens = 50 if name == "full" else 70
            if name == "mouth_open":
                open_jaw(arm, float(arg("--jaw", 45)), float(arg("--lift", 20)))
                hm = sel(head)
                P = np.r_[posed_pts(ob, hm), posed_pts(ob, sel(["Head"]))]
            pv.aim_camera(sc, P, az, el, lens=lens, margin=margin)
            path = os.path.join(out, f"{prefix}{label}_{name}.png")
            pv.render(sc, path)
            if name == "mouth_open":
                arm.data.pose_position = "REST"
            shots[label].append((name, path))

        nt = int(arg("--turntable", 0))
        if nt:
            P = world_pts(ob, None, 25)
            c = (P.min(0) + P.max(0)) / 2
            r = np.linalg.norm(P - c, axis=1).max()
            frames = os.path.join(out, f"tt_{label}")
            os.makedirs(frames, exist_ok=True)
            sc.render.resolution_x, sc.render.resolution_y = 640, 400
            sc.cycles.samples = max(8, samples // 3)
            for k in range(nt):
                az = k * 360.0 / nt
                pv.aim_camera(sc, P, az, 15, lens=40, margin=1.05, center=c)
                pv.render(sc, os.path.join(frames, f"{k:03d}.png"))
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "16", "-i",
                            os.path.join(frames, "%03d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-crf", "20", os.path.join(out, f"turntable_{label}.mp4")], check=True)
            sc.render.resolution_x = sc.render.resolution_y = size
            sc.cycles.samples = samples

    if sheets:
        compare(shots, sheets, out)


def compare(shots, sheets, out):
    """Each close-up sheet on top, our renders of the same views below, labelled."""
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 26)
    except OSError:
        font = ImageFont.load_default()
    names = {"head_front": "Head - Front", "head_side": "Head - Side", "head_34": "Head - 3/4", "eye": "Eye",
             "scales": "Body scales", "front_foot": "Front foot", "wing": "Wing", "whiskers_mane": "Whiskers & mane",
             "tail_tip": "Tail tip", "full": "Whole body", "mouth_open": "Mouth open"}
    for label, sheet in (("fire", "dragon_fire/closeup/fire_closeup_sheet.png"),
                         ("storm", "dragon_storm/closeup/storm_closeup_sheet.png")):
        ref = Image.open(os.path.join(sheets, sheet)).convert("RGB")
        W = 1600
        ref = ref.resize((W, ref.height * W // ref.width))
        n = len(shots[label])
        cols = 5 if n > 8 else 4
        rows = (n + cols - 1) // cols
        cw = W // cols
        grid = Image.new("RGB", (W, rows * cw + 60), (214, 214, 216))
        dr = ImageDraw.Draw(grid)
        dr.text((16, 14), f"Ours: OBE Dragon Skin on the {label} dragon (rest pose, Cycles preview)", fill=(20, 20, 20),
                font=font)
        for k, (name, path) in enumerate(shots[label]):
            im = Image.open(path).convert("RGB").resize((cw, cw))
            x, y = (k % cols) * cw, 60 + (k // cols) * cw
            grid.paste(im, (x, y))
            dr.rectangle((x + 8, y + 8, x + 8 + int(dr.textlength(names[name], font=font)) + 14, y + 44), fill=(60, 60, 64))
            dr.text((x + 14, y + 12), names[name], fill=(255, 255, 255), font=font)
        top = Image.new("RGB", (W, ref.height + 60), (214, 214, 216))
        ImageDraw.Draw(top).text((16, 14), "Close-up sheet (target)", fill=(20, 20, 20), font=font)
        top.paste(ref, (0, 60))
        both = Image.new("RGB", (W, top.height + grid.height), (214, 214, 216))
        both.paste(top, (0, 0))
        both.paste(grid, (0, top.height))
        both.save(os.path.join(out, f"compare_{label}.png"))


if __name__ == "__main__":
    main()
