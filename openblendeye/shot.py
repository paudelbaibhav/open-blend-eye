"""Shot check: what the camera really shows of each character, frame by frame.

For every frame (or every few) it takes the camera that is live then (timeline markers bound to
cameras count, as in a cut between shots) and, for each subject, measures:

- on screen: the share of the subject inside the frame;
- cut off: the share that is in front of the camera but outside the frame edge, and which edge;
- hidden: the share inside the frame that another object covers, and which object;
- size: the subject's height and width on screen as a share of the frame's, in pixels too;
- where: its middle on screen (0..1 from the left and top), and whether it stays inside the
  action-safe area.

It flags, with frame ranges per shot: off screen, cut off (over 10%), mostly hidden (over 50%),
small (under 10% of the frame height and width). Whether the subject stays inside the
action-safe area is kept in the numbers, not flagged, since close-ups touch it on purpose. Numbers only, no
rendering; with --pictures it also draws one gray frame per shot with each subject's box.

Subjects are the skinned meshes (an Armature modifier) unless --subjects names them.

Idea from blender-ai-mcp (Patryk Ciechanski, Apache-2.0), whose scene_view_diagnostics projects a
target's points into a camera and gives its frame coverage, centring and a visible / partly
visible / hidden / outside-frame verdict from ray tests. This is our own code: it follows the cut
from shot to shot over a whole sequence, names the edge that cuts and the object that hides, and
samples the posed (skinned) surface, not the box.

    python -m openblendeye.shot --blend fight.blend [--frames 1-336] [--step 4] [--out out/shot]
                                [--subjects Fire_Dragon,Storm_Dragon] [--pictures]
"""

import json
import os
import sys
import time

import numpy as np

SAMPLES = 1500       # surface points per subject per frame
RAYS = 250           # of those, how many are tested for being covered
CUT = 0.10
HIDDEN = 0.50
SMALL = 0.10


def camera_at(scene, frame):
    """The camera live at a frame: the last camera marker at or before it, else the scene camera."""
    best = None
    for m in scene.timeline_markers:
        if m.camera is not None and m.frame <= frame and (best is None or m.frame >= best.frame):
            best = m
    return (best.camera, best.name) if best else (scene.camera, "scene camera")


def shots(scene, f0, f1):
    """(name, camera, first, last) for each stretch of frames with one camera."""
    out, cur = [], None
    for f in range(f0, f1 + 1):
        cam, name = camera_at(scene, f)
        if cur and cur[1] is cam and cur[0] == name:
            cur[3] = f
        else:
            if cur:
                out.append(tuple(cur))
            cur = [name, cam, f, f]
    if cur:
        out.append(tuple(cur))
    return out


def subjects(scene, names=None):
    if names:
        return [scene.objects[n] for n in names if n in scene.objects]
    obs = [ob for ob in scene.objects if ob.type == "MESH" and not ob.hide_render
           and any(m.type == "ARMATURE" for m in ob.modifiers)]
    return obs or [ob for ob in scene.objects if ob.type == "MESH" and not ob.hide_render]


def surface_points(ob, depsgraph, idx_cache, n=SAMPLES):
    """World positions of a fixed set of the evaluated mesh's points (the same points every frame,
    so they follow the body)."""
    ev = ob.evaluated_get(depsgraph)
    me = ev.to_mesh()
    try:
        nv = len(me.vertices)
        co = np.empty(nv * 3, np.float64)
        me.vertices.foreach_get("co", co)
    finally:
        ev.to_mesh_clear()
    co = co.reshape(-1, 3)
    key = (ob.name, nv)
    if key not in idx_cache:
        rng = np.random.default_rng(len(ob.name) * 7919 + nv)
        idx_cache[key] = np.sort(rng.choice(nv, size=min(n, nv), replace=False))
    M = np.array(ev.matrix_world)
    return co[idx_cache[key]] @ M[:3, :3].T + M[:3, 3]


def project(scene, cam, depsgraph, P):
    """Points into the camera: x, y from 0 to 1 (left to right, top to bottom) and depth (m)."""
    r = scene.render
    W = r.resolution_x * r.resolution_percentage / 100
    H = r.resolution_y * r.resolution_percentage / 100
    proj = np.array(cam.calc_matrix_camera(depsgraph, x=int(W), y=int(H), scale_x=r.pixel_aspect_x,
                                           scale_y=r.pixel_aspect_y))
    view = np.array(cam.matrix_world.inverted())
    Ph = np.c_[P, np.ones(len(P))]
    c = Ph @ view.T
    depth = -c[:, 2]
    clip = c @ proj.T
    w = np.where(np.abs(clip[:, 3]) < 1e-12, 1e-12, clip[:, 3])
    x = (clip[:, 0] / w + 1) / 2
    y = 1 - (clip[:, 1] / w + 1) / 2
    return x, y, depth, (int(W), int(H))


def look(scene, depsgraph, cam, ob, P, rays=RAYS, rng=None):
    """One subject in one frame."""
    x, y, depth, (W, H) = project(scene, cam, depsgraph, P)
    front = depth > cam.data.clip_start
    inside = front & (x >= 0) & (x <= 1) & (y >= 0) & (y <= 1)
    res = {"points": int(len(P)), "in_front": int(front.sum()), "on_screen": float(inside.mean())}
    if not front.any():
        res.update(cut=0.0, hidden=0.0, height=0.0, width=0.0, flags=["behind the camera"])
        return res
    res["cut"] = float(1 - inside.sum() / front.sum())
    edges = {"left": float((front & (x < 0)).sum() / front.sum()), "right": float((front & (x > 1)).sum() / front.sum()),
             "top": float((front & (y < 0)).sum() / front.sum()), "bottom": float((front & (y > 1)).sum() / front.sum())}
    res["cut_edges"] = {k: round(v, 3) for k, v in edges.items() if v > 0.01}
    if not inside.any():
        res.update(hidden=0.0, height=0.0, width=0.0)
        return res
    xs, ys = np.clip(x[front], 0, 1), np.clip(y[front], 0, 1)
    res["box"] = [float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())]
    res["height"] = float(ys.max() - ys.min())
    res["width"] = float(xs.max() - xs.min())
    res["height_px"] = int(round(res["height"] * H))
    res["middle"] = [float(np.mean(x[inside])), float(np.mean(y[inside]))]
    sa = scene.safe_areas.action
    res["outside_action_safe"] = bool(res["box"][0] < sa[0] / 2 or res["box"][2] > 1 - sa[0] / 2
                                      or res["box"][1] < sa[1] / 2 or res["box"][3] > 1 - sa[1] / 2)
    # covered: a ray from the camera to the point must reach the point (or this object's own
    # surface right there); hitting another object first means that object covers it
    idx = np.nonzero(inside)[0]
    rng = rng or np.random.default_rng(0)
    if len(idx) > rays:
        idx = rng.choice(idx, rays, replace=False)
    origin = cam.matrix_world.translation
    from mathutils import Vector
    by, tested = {}, 0
    for i in idx:
        p = Vector(P[i])
        dvec = p - origin
        dist = dvec.length
        if dist < 1e-6:
            continue
        hit, loc, _n, _f, hob, _m = scene.ray_cast(depsgraph, origin, dvec / dist, distance=dist - 0.005)
        tested += 1
        if hit and hob is not None:
            src = getattr(hob, "original", hob)
            if src.name != ob.name:
                by[src.name] = by.get(src.name, 0) + 1
    res["rays"] = tested
    res["hidden"] = float(sum(by.values()) / max(1, tested))
    res["hidden_by"] = {k: round(v / max(1, tested), 3) for k, v in sorted(by.items(), key=lambda kv: -kv[1])}
    return res


def flags(r, cut=CUT, hidden=HIDDEN, small=SMALL):
    f = []
    if r.get("in_front", 0) == 0:
        f.append("behind the camera")
    elif r["on_screen"] == 0:
        f.append("off screen")
    else:
        if r["cut"] > cut:
            f.append("cut off" + (" at the " + "/".join(r.get("cut_edges", {})) if r.get("cut_edges") else ""))
        if r.get("hidden", 0) > hidden:
            f.append("mostly hidden")
        if r.get("height", 0) < small and r.get("width", 0) < small:
            f.append("small")
    return f


def _ranges(frames):
    out, start, prev = [], None, None
    for f in frames:
        if start is None:
            start = prev = f
        elif f - prev <= STEP_HOLDER[0]:
            prev = f
        else:
            out.append((start, prev))
            start = prev = f
    if start is not None:
        out.append((start, prev))
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in out)


STEP_HOLDER = [1]


def run(scene, f0, f1, step=1, names=None, log=print, rays=RAYS, samples=SAMPLES):
    import bpy
    STEP_HOLDER[0] = step
    obs = subjects(scene, names)
    cache, rep = {}, {"subjects": [o.name for o in obs], "shots": [], "frames": {}}
    t = time.perf_counter()
    for name, cam, a, b in shots(scene, f0, f1):
        frames = sorted(set(list(range(a, b + 1, step)) + [b]))
        shot = {"shot": name, "camera": cam.name if cam else None, "first": a, "last": b, "subjects": {}}
        for f in frames:
            scene.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            for ob in obs:
                P = surface_points(ob, dg, cache, samples)
                r = look(scene, dg, cam, ob, P, rays=rays, rng=np.random.default_rng(f))
                r["flags"] = flags(r)
                rep["frames"].setdefault(str(f), {})[ob.name] = r
                s = shot["subjects"].setdefault(ob.name, {"frames": [], "flags": {}})
                s["frames"].append(f)
                for fl in r["flags"]:
                    s["flags"].setdefault(fl, []).append(f)
        for on, s in shot["subjects"].items():
            rs = [rep["frames"][str(f)][on] for f in s["frames"]]
            s["on_screen"] = [round(min(r["on_screen"] for r in rs), 3), round(max(r["on_screen"] for r in rs), 3)]
            s["height"] = [round(min(r.get("height", 0) for r in rs), 3), round(max(r.get("height", 0) for r in rs), 3)]
            s["hidden"] = round(max(r.get("hidden", 0) for r in rs), 3)
            s["cut"] = round(max(r.get("cut", 0) for r in rs), 3)
            s["flag_ranges"] = {k: _ranges(v) for k, v in s["flags"].items()}
        rep["shots"].append(shot)
        if log:
            log(words_shot(shot))
    rep["seconds"] = round(time.perf_counter() - t, 1)
    return rep


def words_shot(shot):
    lines = [f"{shot['shot']} (frames {shot['first']}-{shot['last']}, {shot['camera']}):"]
    for on, s in shot["subjects"].items():
        fl = "; ".join(f"{k} in {v}" for k, v in s["flag_ranges"].items()) or "fine"
        lines.append(f"  {on}: on screen {s['on_screen'][0]:.0%}-{s['on_screen'][1]:.0%}, "
                     f"{s['height'][0]:.0%}-{s['height'][1]:.0%} of the frame's height, "
                     f"up to {s['cut']:.0%} cut off, up to {s['hidden']:.0%} hidden: {fl}")
    return "\n".join(lines)


def words(rep):
    lines = [words_shot(s) for s in rep["shots"]]
    n = sum(1 for s in rep["shots"] for v in s["subjects"].values() if v["flags"])
    lines.append(f"{len(rep['shots'])} shot(s), {len(rep['subjects'])} subject(s): {n} subject-shot(s) flagged "
                 f"({rep['seconds']:.0f} s)")
    return "\n".join(lines)


def pictures(scene, rep, out, width=480):
    """One gray frame per shot (its middle frame) with each subject's on-screen box and flags."""
    import bpy
    from PIL import Image, ImageDraw
    from openblendeye import layout
    layout.setup_workbench(scene)
    scene.render.film_transparent = False
    r = scene.render
    H = int(width * r.resolution_y / r.resolution_x)
    tiles = []
    for shot in rep["shots"]:
        f = shot["first"] + (shot["last"] - shot["first"]) // 2
        f = min(shot["subjects"][next(iter(shot["subjects"]))]["frames"], key=lambda g: abs(g - f)) \
            if shot["subjects"] else f
        scene.frame_set(f)
        path = os.path.join(out, f"_shot_{f}.png")
        cam = scene.objects.get(shot["camera"]) if shot["camera"] else scene.camera
        layout.render_to(scene, cam, width, H, path)
        im = Image.open(path).convert("RGB")
        os.remove(path)
        d = ImageDraw.Draw(im)
        colors = [(230, 80, 40), (40, 110, 230), (40, 170, 80), (180, 60, 180)]
        for k, (on, res) in enumerate(rep["frames"][str(f)].items()):
            c = colors[k % len(colors)]
            if "box" in res:
                b = res["box"]
                d.rectangle([b[0] * width, b[1] * H, b[2] * width, b[3] * H], outline=c, width=2)
            d.text((4, 4 + 13 * k), f"{on}: {res['height']:.0%} tall, {res['on_screen']:.0%} on, "
                   f"{res.get('hidden', 0):.0%} hid. {', '.join(res['flags'])}", fill=c)
        d.text((4, H - 14), f"{shot['shot']}  frame {f}", fill=(0, 0, 0))
        tiles.append(im)
    cols = 4
    rows = -(-len(tiles) // cols)
    sheet = Image.new("RGB", (cols * width, rows * H), "white")
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * width, (i // cols) * H))
    p = os.path.join(out, "shot_sheet.png")
    sheet.save(p)
    return p


def main(argv=None):
    import bpy
    argv = sys.argv[1:] if argv is None else argv

    def arg(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default
    blend = arg("--blend")
    if blend:
        bpy.ops.wm.open_mainfile(filepath=blend)
    scene = bpy.context.scene
    fr = arg("--frames", f"{scene.frame_start}-{scene.frame_end}")
    f0, f1 = (int(v) for v in fr.split("-"))
    out = arg("--out", os.path.join("out", "shot"))
    os.makedirs(out, exist_ok=True)
    names = arg("--subjects")
    rep = run(scene, f0, f1, int(arg("--step", 1)), names.split(",") if names else None)
    rep["file"] = blend
    json.dump(rep, open(os.path.join(out, "shot.json"), "w"), indent=1)
    text = words(rep)
    open(os.path.join(out, "shot.txt"), "w").write(text + "\n")
    if "--pictures" in argv:
        pictures(scene, rep, out)
    return rep


if __name__ == "__main__":
    main()
