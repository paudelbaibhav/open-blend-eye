"""Drift eye: checks on the animated car, so obvious mistakes are caught before anyone watches.

C5 contact   - every tyre touches the road: the bottom of each wheel against the surface under it,
               frame by frame (floating or sinking more than a few centimetres reads at once).
C6 physics   - the drift behaves like a real one: slide angle in the range real drifters hold,
               counter-steer opposite to the slide, body rolls to the outside of the bend and dives
               under braking, speeds plausible for a hairpin, no yaw snaps, the car stays on the road.
C7 camera    - each shot keeps the car in frame, at a readable size (except the wide shots), the
               camera never sits inside the hill, it moves smoothly, the horizon stays level.

Usage:  python -m openblendeye.drift_eye drift.blend plans/car_drift.json out_dir
Writes drift_eye.json; numbers are 0-100 per check, with a words line for what is wrong.
"""

import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view


def band(v, lo, hi, soft):
    if lo <= v <= hi:
        return 100.0
    d = lo - v if v < lo else v - hi
    return float(max(0.0, 100.0 * (1 - d / soft)))


def ground_z(x, y, names=("Set_Road", "Set_TerrainNear")):
    best = None
    for n in names:
        ob = bpy.data.objects.get(n)
        if ob is None:
            continue
        hit, loc, nrm, fi = ob.ray_cast(Vector((x, y, 3000.0)), Vector((0, 0, -1)))
        if hit and (best is None or loc.z > best):
            best = loc.z
    return best


def road_z(x, y):
    ob = bpy.data.objects["Set_Road"]
    hit, loc, nrm, fi = ob.ray_cast(Vector((x, y, 3000.0)), Vector((0, 0, -1)))
    return loc.z if hit else None


LOST_CONTRAST = 40.0  # 5-95% luminance spread inside the car box, 0-255


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    blend, plan_path, out = argv[0], argv[1], argv[2]
    frames_dir = argv[3] if len(argv) > 3 else None
    os.makedirs(out, exist_ok=True)
    plan = json.load(open(plan_path))
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
    sc = bpy.context.scene
    for ob in bpy.data.objects:
        if ob.name.startswith("FX_") or ob.name.startswith("Set_Trees"):
            for m in ob.modifiers:
                m.show_viewport = False
    c = plan["car"]
    R = c["tyre_d"] / 2
    fps = sc.render.fps
    frames = list(range(sc.frame_start, sc.frame_end + 1, 2))
    root = bpy.data.objects["Car"]
    body = bpy.data.objects["Car_Body"]
    shell = bpy.data.objects["Car_Shell"]
    hubs = {t: bpy.data.objects[f"Wheel_{t}"] for t in ("FL", "FR", "RL", "RR")}
    steer = {t: bpy.data.objects[f"Wheel_{t}_Steer"] for t in ("FL", "FR")}
    markers = sorted(sc.timeline_markers, key=lambda m: m.frame)
    shots = []
    for k, m in enumerate(markers):
        end = markers[k + 1].frame - 1 if k + 1 < len(markers) else sc.frame_end
        name = plan["shots"][k]["name"] if k < len(plan.get("shots", [])) else m.name
        shots.append((name, m.camera, m.frame, end))
    rec = {"gap": [], "pos": [], "yaw": [], "roll": [], "pitch": [], "steer": [], "corners_off": [], "f": []}
    cam_rec = {s[0]: {"in": [], "size": [], "under": [], "pos": [], "roll": [], "box": []} for s in shots}
    half = plan["road"]["width"] / 2 + plan["road"]["shoulder"]
    # car corners in the root's frame (body outline at bumper height)
    Lc, Wc = c["L"], 1.86
    xf, xr = c["WB"] / 2 + c["front_overhang"], c["WB"] / 2 + c["front_overhang"] - Lc
    corners = [Vector((xf, Wc / 2, 0.3)), Vector((xf, -Wc / 2, 0.3)), Vector((xr, Wc / 2, 0.3)), Vector((xr, -Wc / 2, 0.3))]
    road_ob = bpy.data.objects["Set_Road"]
    for f in frames:
        sc.frame_set(f)
        M = root.matrix_world
        rec["f"].append(f)
        gaps = []
        for t, h in hubs.items():
            p = h.matrix_world.translation
            up = M.to_3x3() @ Vector((0, 0, 1))
            bottom = p - up * R
            rz = road_z(bottom.x, bottom.y)
            gaps.append(0.0 if rz is None else bottom.z - rz)
        rec["gap"].append(gaps)
        rec["pos"].append(tuple(M.translation))
        e = root.matrix_world.to_euler("XYZ")
        rec["yaw"].append(e.z)
        rec["roll"].append(body.rotation_euler.x)
        rec["pitch"].append(body.rotation_euler.y)
        rec["steer"].append(steer["FL"].rotation_euler.z)
        off = 0
        for q in corners:
            w = M @ q
            hit, loc, nrm, fi = road_ob.ray_cast(Vector((w.x, w.y, 3000.0)), Vector((0, 0, -1)))
            off += 0 if hit else 1
        rec["corners_off"].append(off)
        for name, cam, f0, f1 in shots:
            if not (f0 <= f <= f1):
                continue
            cr = cam_rec[name]
            pts = [world_to_camera_view(sc, cam, M @ q) for q in corners + [Vector((0, 0, 1.2)), Vector((0, 0, 0.1))]]
            xs = [p.x for p in pts]
            ys = [p.y for p in pts]
            inside = sum(1 for p in pts if 0 <= p.x <= 1 and 0 <= p.y <= 1 and p.z > 0) / len(pts)
            cr["in"].append(inside)
            cr["box"].append((f, max(0, min(xs)), min(1, max(xs)), max(0, min(ys)), min(1, max(ys))))
            cr["size"].append(max(0.0, (min(1, max(xs)) - max(0, min(xs)))) * max(0.0, (min(1, max(ys)) - max(0, min(ys)))))
            cp = cam.matrix_world.translation
            gz = ground_z(cp.x, cp.y)
            cr["under"].append(0 if gz is None else cp.z - gz)
            cr["pos"].append(tuple(cp))
            right = cam.matrix_world.to_3x3() @ Vector((1, 0, 0))
            cr["roll"].append(math.degrees(math.asin(max(-1, min(1, right.z)))))
    dt = 2.0 / fps
    gaps = np.array(rec["gap"])
    pos = np.array(rec["pos"])
    yaw = np.unwrap(np.array(rec["yaw"]))
    vel = np.gradient(pos[:, :2], dt, axis=0)
    speed = np.linalg.norm(vel, axis=1)
    vel_h = np.unwrap(np.arctan2(vel[:, 1], vel[:, 0]))
    slip = np.degrees(yaw - vel_h)
    slip = (slip + 180) % 360 - 180
    steer_d = np.degrees(np.array(rec["steer"]))
    roll_d = np.degrees(np.array(rec["roll"]))
    pitch_d = np.degrees(np.array(rec["pitch"]))
    acc = np.gradient(speed, dt)
    yaw_rate = np.gradient(vel_h, dt)
    lat = speed * yaw_rate
    res = {}
    # C5 contact
    gap_cm = np.abs(gaps) * 100
    c5 = {
        "max_gap_cm": float(gap_cm.max()),
        "mean_gap_cm": float(gap_cm.mean()),
        "frames_over_3cm": int((gap_cm.max(1) > 3).sum()),
    }
    c5["score"] = round(0.5 * band(c5["max_gap_cm"], 0, 3, 12) + 0.5 * band(c5["mean_gap_cm"], 0, 1, 4), 1)
    res["C5_contact"] = c5
    # C6 physics
    sliding = np.abs(slip) > 15
    cs = float(np.mean(np.sign(steer_d[sliding]) != np.sign(slip[sliding]))) if sliding.any() else 0.0
    roll_ok = np.abs(lat) > 3
    roll_out = float(np.mean(np.sign(roll_d[roll_ok]) == np.sign(lat[roll_ok]))) if roll_ok.any() else 1.0
    braking = acc < -2
    dive = float(np.mean(pitch_d[braking] > 0)) if braking.any() else 1.0
    yaw_acc = np.gradient(np.gradient(yaw, dt), dt)
    seg = speed[sliding] if sliding.any() else speed
    c6 = {
        "peak_slip_deg": float(np.abs(slip).max()),
        "slide_seconds": float(sliding.sum() * dt),
        "countersteer_share": round(cs, 3),
        "roll_to_outside_share": round(roll_out, 3),
        "dive_under_braking_share": round(dive, 3),
        "top_speed_kmh": float(speed.max() * 3.6),
        "slide_speed_kmh": float(np.median(seg) * 3.6),
        "max_yaw_accel_deg_s2": float(np.degrees(np.abs(yaw_acc[2:-2])).max()),
        "frames_off_road": int((np.array(rec["corners_off"]) > 0).sum()),
    }
    parts = [
        band(c6["peak_slip_deg"], 25, 50, 20),
        band(c6["slide_seconds"], 2.5, 7, 3),
        100 * c6["countersteer_share"],
        100 * c6["roll_to_outside_share"],
        100 * c6["dive_under_braking_share"],
        band(c6["top_speed_kmh"], 65, 110, 30),
        band(c6["slide_speed_kmh"], 25, 55, 20),
        band(c6["max_yaw_accel_deg_s2"], 0, 400, 400),
        band(c6["frames_off_road"], 0, 0, 10),
    ]
    c6["score"] = round(float(np.mean(parts)), 1)
    res["C6_physics"] = c6
    # C7 camera
    c7 = {}
    for name, cam, f0, f1 in shots:
        cr = cam_rec[name]
        if not cr["in"]:
            continue
        p = np.array(cr["pos"])
        v = np.linalg.norm(np.diff(p, axis=0), axis=1) / dt if len(p) > 1 else np.zeros(1)
        jerk = float(np.abs(np.diff(v)).max() / dt) if len(v) > 1 else 0.0
        wide = name in ("high_wide", "drone_chase", "establish")
        # a wide shot may show a small car, but still one a viewer can find (about 0.4% of the frame)
        s = {
            "in_frame": round(float(np.mean(cr["in"])), 3),
            "car_area": round(float(np.median(cr["size"])), 4),
            "min_clearance_m": round(float(np.min(cr["under"])), 2),
            "max_speed_change": round(jerk, 1),
            "max_roll_deg": round(float(np.max(np.abs(cr["roll"]))), 1),
        }
        sc_ = [
            100 * s["in_frame"],
            band(s["car_area"], 0.004 if wide else 0.03, 0.6, 0.02 if wide else 0.05),
            band(s["min_clearance_m"], 0.3, 1e9, 0.5),
            band(s["max_speed_change"], 0, 60, 120),
            band(s["max_roll_deg"], 0, 3, 6),
        ]
        s["score"] = round(float(np.mean(sc_)), 1)
        c7[name] = s
    c7["score"] = round(float(np.mean([v["score"] for v in c7.values()])), 1)
    res["C7_camera"] = c7
    # C8 seen: in the rendered frames, is the car still readable or lost in smoke?
    # Geometry checks cannot see volumes, so this one reads the pixels inside the car's box.
    c8 = None
    if frames_dir:
        from PIL import Image
        c8 = {}
        for name, cam, f0, f1 in shots:
            lost = []
            con = []
            for f, x0, x1, y0, y1 in cam_rec[name]["box"]:
                fp = os.path.join(frames_dir, f"f{f:04d}.png")
                if not os.path.exists(fp) or x1 - x0 < 0.01 or y1 - y0 < 0.01:
                    continue
                im = Image.open(fp).convert("L")
                W, H = im.size
                box = (int(x0 * W), int((1 - y1) * H), max(int(x0 * W) + 2, int(x1 * W)), max(int((1 - y1) * H) + 2, int((1 - y0) * H)))
                a = np.asarray(im.crop(box), dtype=float)
                c = float(np.percentile(a, 95) - np.percentile(a, 5))
                con.append(c)
                if c < LOST_CONTRAST:
                    lost.append(f)
            if con:
                c8[name] = {"min_contrast": round(min(con), 1), "lost_frames": lost,
                            "score": round(100 * (1 - len(lost) / len(con)), 1)}
        c8["score"] = round(float(np.mean([v["score"] for v in c8.values()])), 1)
        res["C8_seen"] = c8
    words = []
    if c5["max_gap_cm"] > 3:
        words.append(f"a tyre floats or sinks up to {c5['max_gap_cm']:.0f} cm")
    if c6["countersteer_share"] < 0.8:
        words.append("front wheels do not counter-steer through the whole slide")
    if c6["frames_off_road"]:
        words.append(f"car corners leave the road in {c6['frames_off_road']} checked frames")
    for n, s in c7.items():
        if n == "score":
            continue
        if s["in_frame"] < 0.9:
            words.append(f"{n}: car leaves the frame")
        if s["min_clearance_m"] < 0.3:
            words.append(f"{n}: camera inside or touching the ground")
        if s["max_roll_deg"] > 3:
            words.append(f"{n}: horizon tilts {s['max_roll_deg']:.0f} degrees")
    if c8:
        for n, v in c8.items():
            if n != "score" and v["lost_frames"]:
                words.append(f"{n}: car hidden or lost in smoke in {len(v['lost_frames'])} checked frames")
    res["words"] = words
    parts = [c5["score"], c6["score"], c7["score"]] + ([c8["score"]] if c8 else [])
    res["total"] = round(float(np.mean(parts)), 1)
    json.dump(res, open(os.path.join(out, "drift_eye.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
