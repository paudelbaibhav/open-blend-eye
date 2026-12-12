"""Numbers on the motion: bone tracks, speed per frame, jerky pops and foot sliding.

For every frame it records each bone's head and tail in world space, then:
- speed: distance moved since the previous frame, in metres per second;
- pops: a point that jumps off its own path for a frame. Each frame's position is compared
  with the position predicted from the two frames on each side (a smooth curve through
  f-2, f-1, f+1, f+2); a big local miss is a pop, and the miss is roughly how far it jumped;
- foot sliding: while a foot point is planted (near the floor and not lifting or landing, on
  this frame and the one before), any sideways movement is a slide.

Writes motion/motion.json (tracks, speeds, flags), motion/motion_report.txt and
motion/speed_graph.png (speed per bone over time, planted frames shaded, slides orange,
pops red).

    python -m openblendeye.motion --blend scene.blend --frames 1 60 --out out
    python -m openblendeye.motion --test-scene --out out
"""

import argparse
import json
import math
import os
import sys
import time

import bpy
from PIL import Image, ImageDraw

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from openblendeye.grid import _font  # noqa: E402

FOOT_WORDS = ("foot", "toe", "heel", "ball")


def record(scene, frames):
    """{(armature, bone, 'head'|'tail'): [xyz per frame]} in world space."""
    tracks = {}
    arms = [ob for ob in scene.objects if ob.type == "ARMATURE"]
    for f in frames:
        scene.frame_set(f)
        for arm in arms:
            m = arm.matrix_world
            for pb in arm.pose.bones:
                for end in ("head", "tail"):
                    p = m @ getattr(pb, end)
                    tracks.setdefault((arm.name, pb.name, end), []).append((p.x, p.y, p.z))
    return tracks


def dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def pops(track, threshold):
    """[(index, miss)] where a point leaves its own smooth path for a frame."""
    n = len(track)
    miss = [0.0] * n
    for i in range(2, n - 2):
        pred = [(-track[i - 2][k] + 4 * track[i - 1][k] + 4 * track[i + 1][k] - track[i + 2][k]) / 6
                for k in range(3)]
        miss[i] = dist(track[i], pred)
    out = []
    for i in range(2, n - 2):
        if miss[i] > threshold and miss[i] >= miss[i - 1] and miss[i] >= miss[i + 1]:
            out.append((i, miss[i]))
    return out, miss


def slides(track, floor, plant_height, threshold):
    """[(index, sideways move)] for frames where the point is planted now and before, but moved.

    Planted = within plant_height of the floor and not lifting or landing (vertical move since
    the previous frame no more than the slide threshold), so take-off and landing frames,
    where a foot rightly travels, are not counted as slides.
    """
    out, planted = [], []
    for i, p in enumerate(track):
        low = p[2] - floor <= plant_height
        still_z = i == 0 or abs(p[2] - track[i - 1][2]) <= threshold
        planted.append(low and still_z)
    for i in range(1, len(track)):
        if planted[i] and planted[i - 1]:
            d = math.hypot(track[i][0] - track[i - 1][0], track[i][1] - track[i - 1][1])
            if d > threshold:
                out.append((i, d))
    return out, planted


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
    return out


def fmt_ranges(frames):
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in ranges(frames))


def speed_graph(path, frames, bones, fps):
    """One panel per bone: speed of its tail (m/s) per frame, with flags drawn on it."""
    w, ph, left, right, top_pad = 900, 150, 60, 20, 34
    h = top_pad + ph * len(bones) + 30
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    f_title, f_lab, f_small = _font(13), _font(11), _font(9)
    d.text((left, 8), f"Speed per frame (m/s, bone tail), {fps} fps.  grey = foot planted, "
                      "orange = foot sliding, red = pop", fill=(30, 30, 30), font=f_title)
    f0, f1 = frames[0], frames[-1]
    x_of = lambda f: left + (f - f0) / max(f1 - f0, 1) * (w - left - right)  # noqa: E731
    for k, (name, info) in enumerate(bones.items()):
        y0 = top_pad + k * ph
        y1 = y0 + ph - 22
        vmax = max(max(v for v in info["speed"] if v is not None) * 1.15, 0.05)
        y_of = lambda v: y1 - v / vmax * (y1 - y0 - 6)  # noqa: E731
        for f in info.get("planted", []):
            d.rectangle([x_of(f - 0.5), y0, x_of(f + 0.5), y1], fill=(225, 225, 225))
        for f in info.get("slide", []):
            d.rectangle([x_of(f - 0.5), y0, x_of(f + 0.5), y1], fill=(250, 190, 90))
        d.rectangle([left, y0, w - right, y1], outline=(150, 150, 150))
        for frac in (0.5, 1.0):
            v = vmax / 1.15 * frac
            d.line([(left, y_of(v)), (w - right, y_of(v))], fill=(215, 215, 235))
            d.text((left - 4, y_of(v)), f"{v:.2f}", fill=(90, 90, 120), font=f_small, anchor="rm")
        d.text((left - 4, y1), "0", fill=(90, 90, 120), font=f_small, anchor="rm")
        pts = [(x_of(f), y_of(v)) for f, v in zip(frames, info["speed"]) if v is not None]
        d.line(pts, fill=(40, 90, 200), width=2)
        for f in info.get("pop", []):
            i = frames.index(f)
            d.ellipse([x_of(f) - 5, y0 + 4, x_of(f) + 5, y0 + 14], fill=(220, 30, 30))
            d.line([(x_of(f), y0 + 14), (x_of(f), y1)], fill=(220, 30, 30), width=1)
            d.text((x_of(f) + 7, y0 + 3), f"pop f{f}", fill=(200, 20, 20), font=f_lab)
        d.text((left + 6, y0 + 3), name, fill=(20, 20, 20), font=f_lab)
        for f in range(f0, f1 + 1):
            if f == f0 or f % 5 == 0:
                d.line([(x_of(f), y1), (x_of(f), y1 + 4)], fill=(120, 120, 120))
                d.text((x_of(f), y1 + 5), str(f), fill=(90, 90, 90), font=f_small, anchor="ma")
    d.text(((w) / 2, h - 12), "frame", fill=(60, 60, 60), font=f_lab, anchor="mm")
    img.save(path, optimize=True)


def run(scene, frames, out, floor=0.0, plant_height=0.05, pop_threshold=0.01, slide_threshold=0.002,
        feet=None, source=""):
    t0 = time.perf_counter()
    fps = scene.render.fps / scene.render.fps_base
    tracks = record(scene, frames)
    t_record = time.perf_counter() - t0
    out_dir = os.path.join(os.path.abspath(out), "motion")
    os.makedirs(out_dir, exist_ok=True)

    bones = {}
    for (arm, bone, end), tr in tracks.items():
        key = f"{arm}:{bone}"
        b = bones.setdefault(key, {"armature": arm, "bone": bone, "points": {}})
        speed = [None] + [dist(tr[i], tr[i - 1]) * fps for i in range(1, len(tr))]
        pp, miss = pops(tr, pop_threshold)
        is_foot = (bone in feet or key in feet) if feet else any(w in bone.lower() for w in FOOT_WORDS)
        sl, planted = slides(tr, floor, plant_height, slide_threshold) if is_foot else ([], [])
        b["foot"] = is_foot
        b["points"][end] = {
            "position": [[round(c, 6) for c in p] for p in tr],
            "speed_m_per_s": [None if s is None else round(s, 5) for s in speed],
            "path_miss_m": [round(m, 6) for m in miss],
            "pops": [{"frame": frames[i], "off_path_m": round(m, 5)} for i, m in pp],
            "planted_frames": [frames[i] for i, p in enumerate(planted) if p],
            "slides": [{"frame": frames[i], "moved_m": round(m, 5)} for i, m in sl],
        }
    t_analyse = time.perf_counter() - t0 - t_record

    # Per bone summary (head or tail flagged counts for the bone).
    lines = [f"OpenBlendEye motion report, frames {frames[0]}-{frames[-1]} at {fps:g} fps",
             f"Blender {bpy.app.version_string}, source: {source}",
             f"Pop = off its own path by more than {pop_threshold * 100:g} cm for a frame. "
             f"Slide = planted foot (within {plant_height * 100:g} cm of floor z={floor:g}) moving more than "
             f"{slide_threshold * 1000:g} mm sideways in a frame.", ""]
    graph, summary = {}, {}
    for key, b in bones.items():
        pts = b["points"]
        tail = pts.get("tail") or pts["head"]
        speeds = [s for s in tail["speed_m_per_s"] if s is not None]
        pop_frames = {}
        for end in pts.values():
            for p in end["pops"]:
                pop_frames[p["frame"]] = max(pop_frames.get(p["frame"], 0), p["off_path_m"])
        slide_frames = {}
        for end in pts.values():
            for s in end["slides"]:
                slide_frames[s["frame"]] = max(slide_frames.get(s["frame"], 0), s["moved_m"])
        planted = sorted(set(tail["planted_frames"]))
        s = {"max_speed_m_per_s": round(max(speeds), 4), "max_speed_frame": frames[tail["speed_m_per_s"].index(max(speeds))],
             "pops": [{"frame": f, "off_path_m": round(m, 4)} for f, m in sorted(pop_frames.items())],
             "slides": [{"frame": f, "moved_m": round(m, 4)} for f, m in sorted(slide_frames.items())]}
        if b["foot"]:
            s["planted"] = fmt_ranges(planted)
        if slide_frames:
            stretches = []
            for a, z in ranges(sorted(slide_frames)):
                stretches.append({"frames": [a, z], "total_m": round(sum(m for f, m in slide_frames.items()
                                                                           if a <= f <= z), 4)})
            s["slide_stretches"] = stretches
        summary[key] = s
        line = f"{key}: top speed {s['max_speed_m_per_s']:.2f} m/s on frame {s['max_speed_frame']}"
        if b["foot"]:
            line += f"; planted on frames {s['planted'] or 'none'}"
        lines.append(line)
        for p in s["pops"]:
            lines.append(f"  POP on frame {p['frame']}: jumped about {p['off_path_m'] * 100:.1f} cm off its path")
        for st in s.get("slide_stretches", []):
            a, z = st["frames"]
            fr = f"frame {a}" if a == z else f"frames {a}-{z}"
            lines.append(f"  SLIDE on {fr}: planted foot moved {st['total_m'] * 100:.1f} cm sideways")
        if not s["pops"] and not s.get("slide_stretches"):
            lines.append("  clean: no pops" + (", no sliding" if b["foot"] else ""))
        graph[key] = {"speed": tail["speed_m_per_s"],
                      "planted": planted, "slide": sorted(slide_frames), "pop": sorted(pop_frames)}
    t2 = time.perf_counter()
    speed_graph(os.path.join(out_dir, "speed_graph.png"), frames, graph, int(round(fps)))
    t_graph = time.perf_counter() - t2
    total = time.perf_counter() - t0
    lines += ["", f"Recording {t_record:.2f} s, analysis {t_analyse * 1000:.0f} ms, graph {t_graph:.2f} s, "
                  f"total {total:.2f} s for {len(frames)} frames"]
    result = {"tool": "OpenBlendEye motion", "blender": bpy.app.version_string, "source": source,
              "frames": frames, "fps": fps,
              "settings": {"floor": floor, "plant_height": plant_height, "pop_threshold": pop_threshold,
                           "slide_threshold": slide_threshold},
              "summary": summary, "bones": bones,
              "seconds": {"record": round(t_record, 3), "analyse": round(t_analyse, 4), "graph": round(t_graph, 3),
                          "total": round(total, 3)}}
    with open(os.path.join(out_dir, "motion.json"), "w") as fh:
        json.dump(result, fh, indent=1)
    with open(os.path.join(out_dir, "motion_report.txt"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return result


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Bone speeds, pops and foot sliding over a frame range.")
    p.add_argument("--blend")
    p.add_argument("--test-scene", action="store_true", help="build the motion test rig")
    p.add_argument("--frames", type=int, nargs=2, metavar=("FIRST", "LAST"))
    p.add_argument("--floor", type=float, default=0.0, help="floor height (z)")
    p.add_argument("--plant-height", type=float, default=0.05, help="metres above the floor that count as planted")
    p.add_argument("--pop", type=float, default=0.01, help="metres off its path that count as a pop")
    p.add_argument("--slide", type=float, default=0.002, help="metres per frame that count as sliding")
    p.add_argument("--feet", help="comma-separated foot bone names, or Armature:Bone for one rig's bones "
                   "(default: names with foot/toe/heel/ball)")
    p.add_argument("--out", default="out")
    a = p.parse_args(argv)
    if a.test_scene:
        from openblendeye.scenes import build_motion_scene
        scene, source = build_motion_scene(), "generated motion test"
    else:
        if a.blend:
            bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend))
        scene, source = bpy.context.scene, bpy.data.filepath or "(unsaved scene)"
    first, last = a.frames if a.frames else (scene.frame_start, scene.frame_end)
    feet = a.feet.split(",") if a.feet else None
    run(scene, list(range(first, last + 1)), a.out, a.floor, a.plant_height, a.pop, a.slide, feet, source)


if __name__ == "__main__":
    main()
