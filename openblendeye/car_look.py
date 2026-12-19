"""Quick look at a car: a few small Cycles renders in an open-air studio, one contact sheet.

The eye snapshots of the car pipeline (build log step 52). Views: front three-quarter, side, rear
three-quarter, front, top and a low wheel close-up. Lighting is the film's: a low golden sun and the
built-in sky, so paint, glass and chrome are judged in the light they will be seen in.

    python -m openblendeye.car_look car.blend out_dir [--size 480] [--samples 16] [--views a,b]
    python -m openblendeye.car_look car.blend out_dir --zebra    # reflection-line test (paint as mirror,
                                                                # striped sky): wavy stripes = lumpy surface
"""

import math
import os
import sys

import bpy  # noqa: I001
from mathutils import Vector

VIEWS = {
    # name: (azimuth deg from +x round +z, elevation deg, distance m, lens mm, target z, target x)
    "front34": (35, 9, 8.5, 50, 0.55, 0.0),
    "side": (90, 3, 10.0, 50, 0.55, 0.0),
    "rear34": (145, 10, 8.5, 50, 0.6, 0.0),
    "front": (0, 4, 9.0, 50, 0.55, 0.0),
    "top": (90, 88, 11.0, 50, 0.4, 0.0),
    "wheel": (70, 2, 2.4, 50, 0.33, 1.28),
    # step 60 detail views (not in the default sheet): door gap, headlight, cabin through the glass
    "door": (75, 6, 2.6, 50, 0.55, 0.15),
    "lamp": (28, 4, 1.9, 50, 0.60, 1.85),
    "cabin": (62, 22, 3.2, 50, 0.85, -0.15),
    "door_rear": (88, 4, 2.2, 50, 0.55, -0.55),
}
DEFAULT_VIEWS = ("front34", "side", "rear34", "front", "top", "wheel")


def look_at(cam, target):
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def studio(sun_el=12, sun_az=200, zebra=False):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("OBE_Look_Sky")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    if zebra:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Generated"], sep.inputs[0])
        m = nt.nodes.new("ShaderNodeMath")
        m.operation = "SINE"
        mm = nt.nodes.new("ShaderNodeMath")
        mm.operation = "MULTIPLY"
        mm.inputs[1].default_value = 60.0
        nt.links.new(sep.outputs["Z"], mm.inputs[0])
        nt.links.new(mm.outputs[0], m.inputs[0])
        g = nt.nodes.new("ShaderNodeMath")
        g.operation = "GREATER_THAN"
        g.inputs[1].default_value = 0.0
        nt.links.new(m.outputs[0], g.inputs[0])
        nt.links.new(g.outputs[0], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 1.0
    else:
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "MULTIPLE_SCATTERING"
        sky.sun_elevation = math.radians(sun_el)
        sky.sun_rotation = math.radians(sun_az)
        sky.sun_disc = False
        nt.links.new(sky.outputs[0], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 0.35
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    sc.render.film_transparent = zebra
    if not zebra:
        lamp = bpy.data.lights.new("Look_Sun", "SUN")
        lamp.energy = 3.0
        lamp.color = (1.0, 0.78, 0.55)
        lamp.angle = math.radians(1.0)
        sun = bpy.data.objects.new("Look_Sun", lamp)
        sc.collection.objects.link(sun)
        el, az = math.radians(sun_el), math.radians(sun_az)
        d = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
        sun.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
        gr = bpy.context.active_object
        gr.name = "Look_Ground"
        m = bpy.data.materials.new("Look_Asphalt")
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.045, 0.045, 0.047, 1)
        b.inputs["Roughness"].default_value = 0.8
        gr.data.materials.append(m)


def zebra_paint():
    """Every body surface becomes a mirror, so the striped sky draws the reflection lines."""
    mirror = bpy.data.materials.new("Zebra_Mirror")
    mirror.use_nodes = True
    b = mirror.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (1, 1, 1, 1)
    b.inputs["Metallic"].default_value = 1.0
    b.inputs["Roughness"].default_value = 0.0
    for ob in bpy.data.objects:
        if ob.type == "MESH" and ob.name.startswith("Car_Shell"):
            for i in range(len(ob.material_slots)):
                if ob.material_slots[i].material and ob.material_slots[i].material.name.startswith("OBE_Car_Body"):
                    ob.material_slots[i].material = mirror


def setup_render(size, samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x = size
    sc.render.resolution_y = int(size * 9 / 16)
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.image_settings.file_format = "PNG"


def shoot(out_dir, views, centre=(0, 0, 0), parts=False, report=None):
    sc = bpy.context.scene
    cam_d = bpy.data.cameras.new("Look_Cam")
    cam = bpy.data.objects.new("Look_Cam", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    paths = []
    for name in views:
        az, el, dist, lens, tz, tx = VIEWS[name]
        a, e = math.radians(az), math.radians(el)
        tgt = Vector((centre[0] + tx, centre[1], tz))
        cam.location = tgt + dist * Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))
        cam_d.lens = lens
        look_at(cam, tgt)
        p = os.path.join(out_dir, f"look_{name}.png")
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)
        if parts and name in ("front34", "side", "rear34"):
            r = parts_check(p, name, cam)
            print("parts", name, r, flush=True)
            if report is not None:
                report[name] = r
    return paths


def parts_check(view_png, view_name, cam_obj=None):
    """Step 60 eye check, added after Baibhav saw a car whose doors and windows did not read: project the
    door shut lines and B pillars into a rendered view and measure how much each line stands out from the
    paint right beside it. A line a viewer can see differs by at least ~8% in brightness from its sides."""
    import json
    from bpy_extras.object_utils import world_to_camera_view
    from PIL import Image
    sc = bpy.context.scene
    body = bpy.data.objects.get("Car_Body")
    if not body or "obe_parts_lines" not in body:
        return {"parts": "no part lines on this car (not a car_detail car)"}
    lines = json.loads(body["obe_parts_lines"])
    im = Image.open(view_png).convert("L")
    W, H = im.size
    px = im.load()
    cam = cam_obj or sc.camera
    res = {}
    for name, pts in lines.items():
        P = [body.matrix_world @ Vector(p) for p in pts]
        uv = [world_to_camera_view(sc, cam, p) for p in P]
        vis = [(u.x * W, (1 - u.y) * H) for u in uv if 0 < u.x < 1 and 0 < u.y < 1 and u.z > 0]
        if len(vis) < 3:
            continue
        # facing test: skip lines on the far side of the car
        n_side = 1 if name.endswith("L") else -1
        to_cam = (cam.matrix_world.translation - body.matrix_world.translation)
        side_axis = body.matrix_world.to_3x3() @ Vector((0, 1, 0))
        if to_cam.dot(side_axis) * n_side < 0:
            continue
        diffs = []
        for (ax, ay), (bx, by) in zip(vis[:-1], vis[1:]):
            dx, dy = bx - ax, by - ay
            ln = math.hypot(dx, dy) or 1
            nx, ny = -dy / ln, dx / ln
            for t in (0.25, 0.5, 0.75):
                cx, cy = ax + dx * t, ay + dy * t
                def lum(x, y):
                    x, y = int(round(x)), int(round(y))
                    return px[min(max(x, 0), W - 1), min(max(y, 0), H - 1)] / 255.0
                on = min(lum(cx + nx * k, cy + ny * k) for k in (-1, 0, 1))
                off = 0.5 * (lum(cx + nx * 5, cy + ny * 5) + lum(cx - nx * 5, cy - ny * 5))
                diffs.append(abs(off - on) / max(off, 0.05))
        c = sorted(diffs)[len(diffs) // 2]
        res[name] = {"contrast": round(c, 3), "readable": c >= 0.08}
    # a viewer reads a door from one clear shut line (plus its handle); a shut line seen edge-on, at the
    # far end of a 3/4 view, is invisible on real cars too. So: every visible door needs one readable
    # shut line, and the B pillar must read.
    ok = bool(res)
    for nm in ("L", "R"):
        seams = [res[k]["readable"] for k in (f"door_front_{nm}", f"door_rear_{nm}") if k in res]
        if seams:
            ok = ok and any(seams)
        if f"b_pillar_{nm}" in res:
            ok = ok and res[f"b_pillar_{nm}"]["readable"]
    return {"view": view_name, "lines": res, "pass": ok}


def sheet(paths, out, cols=3):
    from PIL import Image, ImageDraw
    ims = [Image.open(p) for p in paths]
    w, h = ims[0].size
    rows = (len(ims) + cols - 1) // cols
    S = Image.new("RGB", (w * cols, h * rows), (20, 20, 20))
    d = ImageDraw.Draw(S)
    for i, (im, p) in enumerate(zip(ims, paths)):
        x, y = (i % cols) * w, (i // cols) * h
        S.paste(im, (x, y))
        d.text((x + 6, y + 4), os.path.basename(p)[5:-4], fill=(255, 255, 255))
    S.save(out)
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    blend, out_dir = argv[0], argv[1]

    def arg(k, d=None):
        return argv[argv.index(k) + 1] if k in argv else d
    os.makedirs(out_dir, exist_ok=True)
    zebra = "--zebra" in argv
    parts = "--parts" in argv
    views = (arg("--views") or ("front34,side,rear34" if zebra else "front34,side,rear34,front,top,wheel")).split(",")
    bpy.ops.wm.open_mainfile(filepath=blend)
    studio(zebra=zebra)
    if zebra:
        zebra_paint()
    setup_render(int(arg("--size", 480)), int(arg("--samples", 16)))
    rep = {}
    paths = shoot(out_dir, views, parts=parts, report=rep)
    if parts:
        import json
        with open(os.path.join(out_dir, "parts_check.json"), "w") as f:
            json.dump(rep, f, indent=1)
    if zebra:
        for p in paths:
            os.replace(p, p.replace("look_", "zebra_"))
        paths = [p.replace("look_", "zebra_") for p in paths]
    print("sheet", sheet(paths, os.path.join(out_dir, "zebra_sheet.png" if zebra else "look_sheet.png")))


if __name__ == "__main__":
    main()
