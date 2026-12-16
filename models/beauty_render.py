"""Beauty pictures of the clay dragon: the light and camera pass (build log step 41).

    python models/beauty_render.py --blend dragon.blend --out DIR [--size 1500] [--samples 96]
           [--shots hero,side,front] [--light beauty]

The eye views (body_views.py) stay as they are, so the scores stay comparable from round to round.
These are the pictures for a person: a framed 3/4 hero shot with a mild perspective lens (the sheet's
3/4 drawing is seen from about 50 degrees, a little above eye level), side and front; AgX tone mapping
(Punchy look, exposure -0.8: the deep crimson of the sheet instead of flat orange); a shadow-catcher floor so the feet stand on something;
and the sheet's light grey behind. Writes DIR/beauty_<shot>.png.
"""

import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "addons"))
sys.path.insert(0, ROOT)

from obe_dragon_skin import preview as pv  # noqa: E402
from openblendeye.lighting import painter_rig  # noqa: E402

# shot: (azimuth, elevation, lens mm, width, height, margin)
SHOTS = {"hero": (50.0, 7.0, 110.0, 3, 2, 1.08),
         "side": (90.0, 3.0, 200.0, 16, 9, 1.06),
         "front": (0.0, 5.0, 160.0, 4, 3, 1.06),
         "back34": (-140.0, 12.0, 110.0, 3, 2, 1.08)}
BG = (204, 204, 204)          # the sheet's grey


def arg(name, default=None):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return a[a.index(name) + 1] if name in a else default


def points(obs):
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for ob in obs:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        V = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", V)
        n = len(me.vertices)
        ev.to_mesh_clear()
        M = np.array(ob.matrix_world)
        V = V.reshape(-1, 3)[::max(1, n // 6000)]
        out.append(V @ M[:3, :3].T + M[:3, 3])
    return np.vstack(out)


def main():
    from PIL import Image
    blend, out = arg("--blend"), arg("--out", "beauty")
    size, samples = int(arg("--size", 1500)), int(arg("--samples", 96))
    shots = arg("--shots", "hero,side,front").split(",")
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    sc.timeline_markers.clear()
    for o in bpy.data.objects:
        if o.animation_data:
            o.animation_data_clear()
    keep = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render
            and not any(c.hide_render for c in o.users_collection)]
    P = points(keep)
    c = (P.min(0) + P.max(0)) / 2
    pv.studio(sc)
    for nm in ("OBE_Key", "OBE_Rim"):
        bpy.data.objects[nm].hide_render = True
    # shadow-catcher floor at the claws
    bpy.ops.mesh.primitive_plane_add(size=60, location=(c[0], c[1], float(P[:, 2].min()) + 0.002))
    fl = bpy.context.active_object
    fl.name = "OBE_Floor"
    fl.is_shadow_catcher = True
    os.makedirs(out, exist_ok=True)
    for s in shots:
        az, el, lens, w, h, mg = SHOTS[s]
        pv.cycles(sc, res=(size, int(size * h / w)), samples=samples)
        sc.render.film_transparent = True
        sc.render.image_settings.color_mode = "RGBA"
        sc.view_settings.view_transform = arg("--view", "AgX")
        sc.view_settings.look = arg("--look", "AgX - Punchy")
        sc.view_settings.exposure = float(arg("--exposure", -0.8))
        sc.cycles.max_bounces = 8
        cam = pv.aim_camera(sc, P, az, el, lens=lens, margin=mg, center=c, name="Cam_beauty_" + s)
        sc.camera = cam
        painter_rig(sc, cam, arg("--light", "beauty"), float(arg("--light_scale", 1.0)))
        raw = os.path.join(out, f"raw_{s}.png")
        pv.render(sc, raw)
        im = Image.open(raw).convert("RGBA")
        # the floor's shadow at 45%: the sheet draws only a soft shadow under the feet. (Light linking the
        # suns to the dragon alone dimmed the dragon itself by a third in Cycles 5.3 CPU, so it is not used.)
        a = np.asarray(im).astype(np.float32)
        shadow = (a[..., :3].max(-1) < 14) & (a[..., 3] < 250)
        a[..., 3] = np.where(shadow, a[..., 3] * 0.45, a[..., 3])
        im = Image.fromarray(a.round().astype(np.uint8), "RGBA")
        bg = Image.new("RGBA", im.size, (*BG, 255))
        Image.alpha_composite(bg, im).convert("RGB").save(os.path.join(out, f"beauty_{s}.png"))
        os.remove(raw)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "beauty_scene.blend"), compress=True)


if __name__ == "__main__":
    main()
