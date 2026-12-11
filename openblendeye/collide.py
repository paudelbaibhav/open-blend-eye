"""Contact and collision check: which objects touch, which poke through, on which frame, how deep.

Two steps per frame:
1. Box check: pairs whose world bounding boxes are further apart than the tolerance are skipped.
2. Face check: for the rest, a BVH tree of each evaluated mesh in world space. Triangle
   overlap tells if surfaces cross; sample points (vertices and points along edges) tested
   inside/outside the other mesh give the depth, and their nearest distances give the gap.
3. Edge check: each edge of one mesh is cast against the other's faces, so parts of edges
   running inside the other object are found even when no corner is inside (two bars
   crossing in an X). Where edges of both objects run inside each other, the depth is the
   distance between those edges, which is how far one must move to clear the other.
   Edge-to-edge distances also refine the gap for pairs that are close but apart.

A pair is "poke-through" when something is inside the other object deeper than the
tolerance, "touching" when the surfaces meet within the tolerance, otherwise "apart".
For poke-through pairs on the image frame, the overlap (Boolean intersect) is drawn in red
on gridded front, top and camera views; touching pairs are drawn amber.

    python -m openblendeye.collide --blend scene.blend --frames 1 24 --out out
    python -m openblendeye.collide --test-scene --out out
"""

import argparse
import itertools
import json
import math
import os
import sys
import time

import bpy
import bmesh  # noqa: E402  (available once bpy is loaded)
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from openblendeye import layout  # noqa: E402
from openblendeye.grid import draw_grid  # noqa: E402

EDGE_SAMPLES = 8
NEAR = 0.05  # gaps are measured up to 5 cm; beyond that a pair is simply apart
RAY_DIRS = [Vector((1, 0.0137, 0.0071)).normalized(), Vector((-0.0093, 1, 0.0119)).normalized(),
            Vector((0.0111, -0.0067, 1)).normalized()]  # slightly off-axis so rays miss edges
GREY, AMBER, RED = (0.6, 0.6, 0.6, 1), (0.95, 0.65, 0.15, 1), (1.0, 0.02, 0.01, 1)


def world_mesh(ob, depsgraph):
    ev = ob.evaluated_get(depsgraph)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    m = ev.matrix_world
    verts = [m @ v.co for v in me.vertices]
    tris = [tuple(t.vertices) for t in me.loop_triangles]
    edges = [tuple(e.vertices) for e in me.edges]
    ev.to_mesh_clear()
    samples = list(verts)
    for a, b in edges:
        for k in range(1, EDGE_SAMPLES):
            samples.append(verts[a].lerp(verts[b], k / EDGE_SAMPLES))
    lo = Vector([min(v[i] for v in verts) for i in range(3)])
    hi = Vector([max(v[i] for v in verts) for i in range(3)])
    res = {"name": ob.name, "bvh": BVHTree.FromPolygons(verts, tris, all_triangles=True),
           "samples": samples, "min": lo, "max": hi, "tris": len(tris),
           "edges": [(verts[a], verts[b]) for a, b in edges]}
    shells = _shells(verts, tris)
    if len(shells) > 1:
        res["shells"], res["grid"] = shells, _shell_grid(shells)
    return res


SHELL_CELL = 0.01


def _shells(verts, tris):
    """Split a mesh into its closed pieces (a chain is hundreds of rollers, pins and plates).
    Counting ray crossings only works piece by piece where pieces overlap or share faces."""
    parent = list(range(len(verts)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for a, b, c in tris:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[find(rc)] = ra
    groups = {}
    for t in tris:
        groups.setdefault(find(t[0]), []).append(t)
    shells = []
    for ts in groups.values():
        idx = sorted({i for t in ts for i in t})
        remap = {i: k for k, i in enumerate(idx)}
        vs = [verts[i] for i in idx]
        shells.append({"bvh": BVHTree.FromPolygons(vs, [tuple(remap[i] for i in t) for t in ts], all_triangles=True),
                       "min": Vector([min(v[i] for v in vs) for i in range(3)]),
                       "max": Vector([max(v[i] for v in vs) for i in range(3)])})
    return shells


def _cell(p):
    return tuple(int(math.floor(p[i] / SHELL_CELL)) for i in range(3))


def _shell_grid(shells):
    grid = {}
    for k, sh in enumerate(shells):
        lo, hi = _cell(sh["min"]), _cell(sh["max"])
        for i in range(lo[0], hi[0] + 1):
            for j in range(lo[1], hi[1] + 1):
                for m in range(lo[2], hi[2] + 1):
                    grid.setdefault((i, j, m), []).append(k)
    return grid


def inside_obj(b, p, reach):
    """Point inside object b: inside any one of its closed pieces."""
    if "shells" not in b:
        return inside(b["bvh"], p, reach)
    for k in b["grid"].get(_cell(p), ()):
        sh = b["shells"][k]
        if all(sh["min"][i] <= p[i] <= sh["max"][i] for i in range(3)) and \
                inside(sh["bvh"], p, (sh["max"] - sh["min"]).length * 2 + 1):
            return True
    return False


def box_gap(a, b):
    d = [max(a["min"][i] - b["max"][i], b["min"][i] - a["max"][i], 0.0) for i in range(3)]
    return math.sqrt(sum(x * x for x in d))


def inside(bvh, p, reach):
    """Point inside a closed mesh, by counting ray crossings (majority of three rays)."""
    votes = 0
    for d in RAY_DIRS:
        hits, origin = 0, p.copy()
        for k in range(64):
            loc, _n, _i, dist = bvh.ray_cast(origin, d, reach)
            if loc is None:
                break
            if k == 0 and dist <= 1e-5:
                return False  # the point lies on the surface itself: touching, not inside
            if dist > 1e-5:  # a ray crossing a shared edge reports the same spot twice: count it once
                hits += 1
            origin = loc + d * 1e-6
        votes += hits % 2
    return votes >= 2


def depth_and_gap(a, b, tol):
    """Deepest sample of a inside b, and the smallest sample distance from a to b's surface."""
    reach = (b["max"] - b["min"]).length * 2 + 1
    depth, gap, deepest = 0.0, math.inf, None
    lo = [b["min"][i] - NEAR for i in range(3)]
    hi = [b["max"][i] + NEAR for i in range(3)]
    for p in a["samples"]:
        # Only points near b's box matter: farther ones can't be inside and can't set a gap under NEAR.
        if not (lo[0] <= p[0] <= hi[0] and lo[1] <= p[1] <= hi[1] and lo[2] <= p[2] <= hi[2]):
            continue
        hit = b["bvh"].find_nearest(p)
        if hit[0] is None:
            continue
        dist = hit[3]
        gap = min(gap, dist)
        if dist > tol and all(b["min"][i] - tol <= p[i] <= b["max"][i] + tol for i in range(3)) \
                and dist > depth and inside_obj(b, p, reach):
            depth, deepest = dist, p
    return depth, min(gap, NEAR), deepest


def segment_closest(p1, q1, p2, q2):
    """Closest points between segments p1-q1 and p2-q2: (point on 1, point on 2, distance)."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = d1.dot(d1), d2.dot(d2), d2.dot(r)
    if a < 1e-15 and e < 1e-15:
        return p1, p2, (p1 - p2).length
    if a < 1e-15:
        s, t = 0.0, min(max(f / e, 0.0), 1.0)
    else:
        c = d1.dot(r)
        if e < 1e-15:
            s, t = min(max(-c / a, 0.0), 1.0), 0.0
        else:
            b = d1.dot(d2)
            den = a * e - b * b
            s = min(max((b * f - c * e) / den, 0.0), 1.0) if den > 1e-15 else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                s, t = min(max(-c / a, 0.0), 1.0), 0.0
            elif t > 1.0:
                s, t = min(max((b - c) / a, 0.0), 1.0), 1.0
    c1, c2 = p1 + d1 * s, p2 + d2 * t
    return c1, c2, (c1 - c2).length


def _seg_near_box(p, q, lo, hi, margin):
    return all(min(p[i], q[i]) <= hi[i] + margin and max(p[i], q[i]) >= lo[i] - margin for i in range(3))


def edge_inside_parts(a, b, tol):
    """Parts of a's edges that run inside b, found by casting each edge against b's faces.

    This catches crossings where no corner or sampled point of a is inside b, such as two
    bars crossing in an X along their edges. Returns [(start, end, depth of the middle)].
    """
    reach = (b["max"] - b["min"]).length * 2 + 1
    parts = []
    for p, q in a["edges"]:
        if not _seg_near_box(p, q, b["min"], b["max"], tol):
            continue
        d = q - p
        length = d.length
        if length < 1e-9:
            continue
        u = d / length
        ts, travelled, origin = [], 0.0, p.copy()
        for _ in range(64):
            loc, _n, _i, dist = b["bvh"].ray_cast(origin, u, length - travelled)
            if loc is None:
                break
            travelled += dist
            ts.append(travelled)
            travelled += 1e-7
            origin = p + u * travelled
        if not ts:
            continue  # wholly inside or outside: the point samples cover that case
        bounds = [0.0] + ts + [length]
        for t0, t1 in zip(bounds, bounds[1:]):
            if t1 - t0 < 1e-6:
                continue
            mid = p + u * ((t0 + t1) / 2)
            hit = b["bvh"].find_nearest(mid)
            if hit[0] is None or hit[3] <= tol:
                continue
            if inside_obj(b, mid, reach):
                parts.append((p + u * t0, p + u * t1, hit[3], mid))
    return parts


def edge_gap(a, b, limit):
    """Smallest distance between any edge of a and any edge of b (only edges near each other)."""
    best = limit
    ea = [e for e in a["edges"] if _seg_near_box(e[0], e[1], b["min"], b["max"], best)]
    eb = [e for e in b["edges"] if _seg_near_box(e[0], e[1], a["min"], a["max"], best)]
    for p1, q1 in ea:
        for p2, q2 in eb:
            best = min(best, segment_closest(p1, q1, p2, q2)[2])
    return best


def check_pair(a, b, tol):
    bg = box_gap(a, b)
    if bg > tol:
        return {"status": "apart", "checked": "box", "gap_at_least": round(bg, 6)}
    crossings = len(a["bvh"].overlap(b["bvh"]))
    da, ga, pa = depth_and_gap(a, b, tol)
    db, gb, pb = depth_and_gap(b, a, tol)
    depth, gap = max(da, db), min(ga, gb)
    found_by = "points"
    inside_name = a["name"] if da >= db else b["name"]
    deepest = pa if da >= db else pb
    # Edge check: parts of edges running inside the other object.
    parts_a = edge_inside_parts(a, b, tol)
    parts_b = edge_inside_parts(b, a, tol)
    for parts, name in ((parts_a, a["name"]), (parts_b, b["name"])):
        for _s, _e, dmid, mid in parts:
            if dmid > depth:
                depth, deepest, inside_name, found_by = dmid, mid, name, "edges"
    # Edge against edge: where edges of both objects run inside each other (an X crossing),
    # the depth is how far apart the two edges are, which is how far one must move to clear.
    ee = None
    for s1, e1, _d1, _m1 in parts_a:
        for s2, e2, _d2, _m2 in parts_b:
            c1, c2, dd = segment_closest(s1, e1, s2, e2)
            if ee is None or dd < ee[0]:
                ee = (dd, (c1 + c2) / 2)
    if ee and ee[0] > depth:
        depth, deepest, found_by = ee[0], ee[1], "edge against edge"
        inside_name = "both"
    if depth <= tol and gap > tol:
        gap = min(gap, edge_gap(a, b, gap))
    res = {"checked": "faces", "triangle_crossings": crossings, "depth": round(depth, 6), "gap": round(gap, 6),
           "edges_inside": len(parts_a) + len(parts_b)}
    if depth > tol:
        res["status"] = "poke-through"
        res["deepest_point"] = [round(x, 4) for x in deepest]
        res["inside"] = inside_name
        res["found_by"] = found_by
    elif gap <= tol or crossings:
        res["status"] = "touching"
    else:
        res["status"] = "apart"
    return res


def intersection_object(scene, a_name, b_name):
    """A red mesh object of the overlap volume (Boolean intersect). Returns (object, volume, box)."""
    a, b = scene.objects[a_name], scene.objects[b_name]
    dg = bpy.context.evaluated_depsgraph_get()
    ev = a.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    me.transform(ev.matrix_world)
    ob = bpy.data.objects.new(f"OBE_overlap_{a_name}_{b_name}", me)
    scene.collection.objects.link(ob)
    mod = ob.modifiers.new("intersect", "BOOLEAN")
    mod.operation = "INTERSECT"
    mod.solver = "EXACT"
    mod.object = b
    volume, verts = 0.0, []
    # EXACT can return nothing when faces of the two parts lie flush in one plane
    # (a leg flush with a seat edge); MANIFOLD handles that, so try it next.
    for solver in ("EXACT", "MANIFOLD"):
        try:
            mod.solver = solver
        except TypeError:
            continue
        dg = bpy.context.evaluated_depsgraph_get()
        bm = bmesh.new()
        bm.from_object(ob, dg)
        volume = abs(bm.calc_volume())
        verts = [v.co.copy() for v in bm.verts]
        bm.free()
        if verts:
            break
    box = None
    if verts:
        box = {"min": [round(min(v[i] for v in verts), 4) for i in range(3)],
               "max": [round(max(v[i] for v in verts), 4) for i in range(3)]}
    ob.color = RED
    ob.show_in_front = True
    return ob, volume, box


def ranges(frames):
    out, start, prev = [], None, None
    for f in frames:
        if start is None:
            start = prev = f
        elif f == prev + 1:
            prev = f
        else:
            out.append((start, prev))
            start = prev = f
    if start is not None:
        out.append((start, prev))
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in out)


def render_two_pass(scene, cam, res_x, res_y, path, overlaps):
    """Normal see-through render, then the red overlap alone, laid on top so it is never hidden."""
    secs = layout.render_to(scene, cam, res_x, res_y, path)
    base = Image.open(path).convert("RGBA")
    os.remove(path)
    if not overlaps:
        return base, secs
    hidden = [ob for ob in scene.objects if ob.type == "MESH" and ob not in overlaps and not ob.hide_render]
    sh = scene.display.shading
    for ob in hidden:
        ob.hide_render = True
    sh.show_xray, sh.light = False, "FLAT"  # the red pass is solid, pure red
    secs += layout.render_to(scene, cam, res_x, res_y, path)
    sh.show_xray, sh.light = True, "STUDIO"
    for ob in hidden:
        ob.hide_render = False
    red = Image.open(path).convert("RGBA")
    os.remove(path)
    a = red.getchannel("A").point(lambda v: int(v * 0.9))
    red.putalpha(a)
    base.alpha_composite(red)
    return base, secs


def render_marked(scene, frame, frame_result, out_dir, size, cells, cam_width, cam_cell, shot_res):
    """Gridded front/top/camera views: grey objects, amber where touching, red overlap volume."""
    scene.frame_set(frame)
    meshes = [ob for ob in scene.objects if ob.type == "MESH" and not ob.hide_render]
    touching = {n for p in frame_result["pairs"] if p["status"] == "touching" for n in p["objects"]}
    for ob in meshes:
        ob.color = AMBER if ob.name in touching else GREY
    extra = []
    for p in frame_result["pairs"]:
        if p["status"] == "poke-through":
            ob, vol, box = intersection_object(scene, *p["objects"])
            p["overlap_volume"] = round(vol, 9)
            p["overlap_box"] = box
            extra.append(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    lo = Vector([min((ob.evaluated_get(dg).matrix_world @ Vector(c))[i] for ob in meshes for c in ob.bound_box)
                 for i in range(3)])
    hi = Vector([max((ob.evaluated_get(dg).matrix_world @ Vector(c))[i] for ob in meshes for c in ob.bound_box)
                 for i in range(3)])
    plans = layout.plan_views(lo, hi, size, cells)
    layout.setup_workbench(scene)
    sh = scene.display.shading
    sh.color_type = "OBJECT"
    sh.show_xray = True
    sh.xray_alpha = 0.45
    scene.view_settings.view_transform = "Standard"  # keep red and amber saturated
    os.makedirs(out_dir, exist_ok=True)
    cam_data = bpy.data.cameras.new("OBE_Ortho")
    cam_data.type = "ORTHO"
    eye = bpy.data.objects.new("OBE_Ortho", cam_data)
    scene.collection.objects.link(eye)
    images, shot = {}, scene.camera
    legend = "red=poke-through amber=touching"
    for name in ("front", "top"):
        pl = plans[name]
        eye.location = pl["loc"]
        eye.rotation_euler = [math.radians(x) for x in pl["v"]["rot"]]
        cam_data.ortho_scale = pl["scale"]
        cam_data.clip_end = pl["clip_end"]
        img, _ = render_two_pass(scene, eye, pl["res"], pl["res"], os.path.join(out_dir, f"_{name}.png"), extra)
        step, n = pl["step"], pl["n"]
        h_ticks = [layout.fmt(pl["left"] + i * step) for i in range(n + 1)]
        v_ticks = [layout.fmt(pl["top"] - i * step) for i in range(n + 1)]
        v = pl["v"]
        title = f"{name.upper()} frame {frame}  cell {layout.fmt(step)} m  {legend}"
        draw_grid(img, pl["cell_px"], title, h_ticks, v_ticks).save(os.path.join(out_dir, f"{name}.png"),
                                                                      optimize=True)
        images[name] = f"{name}.png"
    bpy.data.objects.remove(eye)
    bpy.data.cameras.remove(cam_data)
    if shot is not None:
        ch = round(cam_width * shot_res[1] / shot_res[0])
        img, _ = render_two_pass(scene, shot, cam_width, ch, os.path.join(out_dir, "_camera.png"), extra)
        ticks_h = [str(i * cam_cell) for i in range(cam_width // cam_cell + 1)]
        ticks_v = [str(i * cam_cell) for i in range(ch // cam_cell + 1)]
        draw_grid(img, cam_cell, f"CAMERA frame {frame}  cell {cam_cell} px  {legend}", ticks_h, ticks_v).save(
            os.path.join(out_dir, "camera.png"), optimize=True)
        images["camera"] = "camera.png"
    for ob in extra:
        me = ob.data
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(me)
    return images


def run(scene, frames, out, tol=0.001, image_frame=None, size=480, cells=12, cam_width=640, cam_cell=40,
        source=""):
    t0 = time.perf_counter()
    shot_res = (scene.render.resolution_x, scene.render.resolution_y)
    result = {"tool": "OpenBlendEye collide", "blender": bpy.app.version_string, "source": source,
              "tolerance": tol, "frames": {}}
    for f in frames:
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        meshes = [world_mesh(ob, dg) for ob in scene.objects
                  if ob.type == "MESH" and not ob.hide_render and ob.visible_get()]
        pairs = []
        for a, b in itertools.combinations(meshes, 2):
            res = check_pair(a, b, tol)
            res["objects"] = [a["name"], b["name"]]
            pairs.append(res)
        result["frames"][f] = {"pairs": pairs,
                               "box_skipped": sum(p["checked"] == "box" for p in pairs),
                               "face_checked": sum(p["checked"] == "faces" for p in pairs)}
    t_check = time.perf_counter() - t0

    # Image on the frame with the deepest poke-through (or the last frame if none).
    if image_frame is None:
        best = max(((p.get("depth", 0), f) for f, fr in result["frames"].items() for p in fr["pairs"]
                    if p["status"] == "poke-through"), default=(0, frames[-1]))
        image_frame = best[1]
    t1 = time.perf_counter()
    img_dir = os.path.join(os.path.abspath(out), "collide", f"{image_frame:04d}")
    images = render_marked(scene, image_frame, result["frames"][image_frame], img_dir, size, cells,
                           cam_width, cam_cell, shot_res)
    scene.render.resolution_x, scene.render.resolution_y = shot_res
    t_images = time.perf_counter() - t1
    result["image_frame"] = image_frame
    result["images"] = {k: os.path.join("collide", f"{image_frame:04d}", v) for k, v in images.items()}
    result["seconds"] = {"check": round(t_check, 3), "check_per_frame": round(t_check / len(frames), 4),
                         "images": round(t_images, 3)}

    # Summary per pair over the frames.
    summary = {}
    for f, fr in result["frames"].items():
        for p in fr["pairs"]:
            key = " vs ".join(p["objects"])
            s = summary.setdefault(key, {"apart": [], "touching": [], "poke-through": [], "deepest": (0, None)})
            s[p["status"]].append(f)
            if p.get("depth", 0) > s["deepest"][0] and p["status"] == "poke-through":
                s["deepest"] = (p["depth"], f)
    lines = [f"OpenBlendEye contact and collision report, frames {frames[0]}-{frames[-1]}",
             f"Blender {bpy.app.version_string}, tolerance {tol * 1000:g} mm, source: {source}", ""]
    flagged = {k: s for k, s in summary.items() if s["touching"] or s["poke-through"]}
    if not flagged:
        lines.append("No objects touch or poke through on any frame.")
    for key, s in flagged.items():
        lines.append(f"{key}:")
        if s["poke-through"]:
            d, df = s["deepest"]
            fr = result["frames"][df]
            p = next(p for p in fr["pairs"] if " vs ".join(p["objects"]) == key)
            if p["inside"] == "both":
                how = "edges cross inside each other"
            else:
                how = f"{p['inside']} pokes into {[n for n in p['objects'] if n != p['inside']][0]}"
            lines.append(f"  poke-through on frames {ranges(s['poke-through'])}, deepest {d:.3f} m on frame {df}"
                         f" ({how}, found by {p['found_by']}, deepest point {tuple(p['deepest_point'])})")
            if p.get("overlap_box"):
                lines.append(f"  overlap on frame {df}: volume {p['overlap_volume']:.6g} m3, box "
                             f"{tuple(p['overlap_box']['min'])} to {tuple(p['overlap_box']['max'])}")
        if s["touching"]:
            lines.append(f"  touching on frames {ranges(s['touching'])}")
        if s["apart"]:
            lines.append(f"  apart on frames {ranges(s['apart'])}")
    n_pairs = len(summary)
    clear = n_pairs - len(flagged)
    lines += ["", f"{n_pairs} pairs per frame: {clear} never touch. "
              f"Box check skipped {result['frames'][frames[0]]['box_skipped']} of them on frame {frames[0]}.",
              f"Check took {t_check:.2f} s for {len(frames)} frames ({t_check / len(frames) * 1000:.0f} ms per frame); "
              f"images {t_images:.2f} s (frame {image_frame})."]
    result["summary"] = {k: {"apart": ranges(s["apart"]), "touching": ranges(s["touching"]),
                             "poke_through": ranges(s["poke-through"]),
                             "deepest": {"depth": s["deepest"][0], "frame": s["deepest"][1]}}
                         for k, s in summary.items()}
    os.makedirs(os.path.join(os.path.abspath(out), "collide"), exist_ok=True)
    with open(os.path.join(os.path.abspath(out), "collide", "collide.json"), "w") as fh:
        json.dump(result, fh, indent=2)
    with open(os.path.join(os.path.abspath(out), "collide", "collide_report.txt"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return result


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Find objects that touch or poke through each other.")
    p.add_argument("--blend")
    p.add_argument("--test-scene", action="store_true", help="build the collision test scene")
    p.add_argument("--frames", type=int, nargs=2, metavar=("FIRST", "LAST"), help="frame range (default: scene range)")
    p.add_argument("--tolerance", type=float, default=0.001, help="metres; closer than this counts as touching")
    p.add_argument("--image-frame", type=int, help="frame for the marked images (default: deepest poke-through)")
    p.add_argument("--out", default="out")
    a = p.parse_args(argv)
    if a.test_scene:
        from openblendeye.scenes import build_collision_scene
        scene, source = build_collision_scene(), "generated collision test"
    else:
        if a.blend:
            bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend))
        scene, source = bpy.context.scene, bpy.data.filepath or "(unsaved scene)"
    first, last = a.frames if a.frames else (scene.frame_start, scene.frame_end)
    run(scene, list(range(first, last + 1)), a.out, a.tolerance, a.image_frame, source=source)


if __name__ == "__main__":
    main()
