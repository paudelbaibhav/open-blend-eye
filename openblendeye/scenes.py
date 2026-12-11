"""Test scenes with known answers."""

import math

import bpy
from mathutils import Vector

# The cube the eye has to find. Sizes in Blender units (metres).
# Odd numbers on purpose, so the edges do not land on grid lines or pixel edges.
TEST_CUBE = {"name": "TestCube", "size": 1.37, "center": (2.11, -0.93, 0.685)}


def build_test_cube():
    """Empty scene with one cube of known size and position, plus a shot camera."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    size = TEST_CUBE["size"]
    h = size / 2
    verts = [(x, y, z) for x in (-h, h) for y in (-h, h) for z in (-h, h)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh = bpy.data.meshes.new(TEST_CUBE["name"])
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(TEST_CUBE["name"], mesh)
    obj.location = TEST_CUBE["center"]
    scene.collection.objects.link(obj)

    cam_data = bpy.data.cameras.new("ShotCamera")
    cam_data.lens = 35
    cam = bpy.data.objects.new("ShotCamera", cam_data)
    cam.location = (8.0, -9.0, 6.0)
    target = Vector(TEST_CUBE["center"])
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.frame_set(1)
    return scene


# The box starts where the test cube sits, then moves and turns by a known amount.
MOVING_BOX = {
    "name": "MovingBox", "size": 1.37,
    "start": {"frame": 1, "center": (2.11, -0.93, 0.685), "turn_z_deg": 0.0},
    "end": {"frame": 24, "center": (-0.84, 1.27, 1.185), "turn_z_deg": 30.0},
}


def build_moving_box():
    """The test cube keyframed at two known poses: moved in X, Y and Z and turned about Z."""
    build_test_cube()
    scene = bpy.context.scene
    obj = scene.objects[TEST_CUBE["name"]]
    obj.name = obj.data.name = MOVING_BOX["name"]
    for key in ("start", "end"):
        pose = MOVING_BOX[key]
        obj.location = pose["center"]
        obj.rotation_euler = (0.0, 0.0, math.radians(pose["turn_z_deg"]))
        obj.keyframe_insert("location", frame=pose["frame"])
        obj.keyframe_insert("rotation_euler", frame=pose["frame"])
    # Aim the shot camera between the two poses so both are in the picture.
    cam = scene.camera
    a = Vector(MOVING_BOX["start"]["center"])
    b = Vector(MOVING_BOX["end"]["center"])
    cam.location = (9.0, -11.0, 7.0)
    cam.rotation_euler = (((a + b) / 2) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.frame_start, scene.frame_end = MOVING_BOX["start"]["frame"], MOVING_BOX["end"]["frame"]
    scene.frame_set(MOVING_BOX["start"]["frame"])
    return scene


# Three pairs of boxes in rows along Y. Sizes and positions in metres.
COLLISION = {
    "apart": {"a": ("ApartA", 1.0, (-1.0, -3.0, 0.5)), "b": ("ApartB", 1.0, (0.5, -3.0, 0.5)), "gap": 0.5},
    "touch": {"a": ("TouchA", 1.0, (-1.0, 0.0, 0.5)), "b": ("TouchB", 1.0, (0.0, 0.0, 0.5))},
    # The Poker slides along +X into the Wall: 0.2 m gap on frame 1, touching on frame 12,
    # 0.3 m inside on frame 24 (linear in between).
    "poke": {"wall": ("Wall", 2.0, (1.0, 3.0, 1.0)), "poker": ("Poker", 1.0),
             "keys": [(1, (-0.7, 3.0, 1.0)), (12, (-0.5, 3.0, 1.0)), (24, (-0.2, 3.0, 1.0))]},
    "frames": (1, 24),
}


def poke_truth(frame):
    """True gap (>0) or depth (<0 as negative gap) between Poker and Wall on a frame."""
    if frame <= 12:
        x = -0.7 + 0.2 * (frame - 1) / 11
    else:
        x = -0.5 + 0.3 * (frame - 12) / 12
    return 0.0 - (x + 0.5)  # Wall's -X face is at x = 0, Poker's +X face at x + 0.5


def _box(scene, name, size, center):
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=size)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = center
    scene.collection.objects.link(ob)
    return ob


def _make_linear(ob):
    action = ob.animation_data.action
    curves = []
    if hasattr(action, "layers") and action.layers:  # Blender 4.4+ layered actions
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    curves.extend(bag.fcurves)
    else:
        curves = list(action.fcurves)
    for fc in curves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def build_collision_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    c = COLLISION
    for key in ("apart", "touch"):
        for side in ("a", "b"):
            _box(scene, *c[key][side])
    _box(scene, *c["poke"]["wall"])
    poker = _box(scene, c["poke"]["poker"][0], c["poke"]["poker"][1], c["poke"]["keys"][0][1])
    for frame, loc in c["poke"]["keys"]:
        poker.location = loc
        poker.keyframe_insert("location", frame=frame)
    _make_linear(poker)

    cam_data = bpy.data.cameras.new("ShotCamera")
    cam_data.lens = 30
    cam = bpy.data.objects.new("ShotCamera", cam_data)
    cam.location = (6.5, -7.0, 6.0)
    cam.rotation_euler = (Vector((0.3, 0.3, 0.6)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.frame_start, scene.frame_end = c["frames"]
    scene.frame_set(1)
    return scene


# Motion test: an armature with three free bones, keyed on every frame (linear) from formulas,
# so every position is known exactly. 24 fps, frames 1-60.
MOTION = {
    "frames": (1, 60), "fps": 24,
    "rest": {"Foot": ((0.0, 0.0, 0.02), (0.0, 0.2, 0.02)),
             "Hand": ((0.6, 0.0, 1.2), (0.6, 0.25, 1.2)),
             "Head": ((0.0, 0.0, 1.6), (0.0, 0.0, 1.85))},
    "slide": {"bone": "Foot", "frames": (30, 34), "per_frame": 0.01},  # 1 cm a frame while planted
    "pop": {"bone": "Hand", "frame": 45, "offset": (0.0, 0.0, 0.08)},  # 8 cm off its path for one frame
    "plant_height": 0.05,
}


def _smooth(t):
    return 0.5 * (1 - math.cos(math.pi * min(max(t, 0.0), 1.0)))


def motion_offsets(frame):
    """Known offset of each bone from its rest position on a frame."""
    f = frame
    # Foot: planted 1-12, swing 12-24 (forward 0.6 m, lifted up to 0.25 m), planted 24-40 with a
    # 5 cm slide on frames 30-34, swing 40-52 (forward 0.6 m), planted 52-60.
    y, z = 0.0, 0.0
    for start, end, base in ((12, 24, 0.0), (40, 52, 0.6)):
        if f >= start:
            t = (f - start) / (end - start)
            y = base + 0.6 * _smooth(t)
            z = 0.125 * (1 - math.cos(2 * math.pi * t)) if f <= end else 0.0
    s0, s1 = MOTION["slide"]["frames"]
    if f >= s0:
        y += MOTION["slide"]["per_frame"] * (min(f, s1) - s0 + 1)
    foot = (0.0, y, z)
    # Hand: a smooth wave, with a one-frame pop.
    hand = [0.15 * math.sin(2 * math.pi * f / 48), 0.1 * math.sin(2 * math.pi * f / 32),
            0.05 * math.cos(2 * math.pi * f / 40)]
    if f == MOTION["pop"]["frame"]:
        hand = [a + b for a, b in zip(hand, MOTION["pop"]["offset"])]
    # Head: a gentle bob, the clean control.
    head = (0.02 * math.sin(2 * math.pi * f / 30), 0.0, 0.015 * math.sin(2 * math.pi * f / 12))
    return {"Foot": foot, "Hand": tuple(hand), "Head": head}


def build_motion_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = MOTION["fps"]
    arm_data = bpy.data.armatures.new("Rig")
    rig = bpy.data.objects.new("Rig", arm_data)
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name, (head, tail) in MOTION["rest"].items():
        b = arm_data.edit_bones.new(name)
        b.head, b.tail, b.roll = head, tail, 0.0
    bpy.ops.object.mode_set(mode="OBJECT")
    f0, f1 = MOTION["frames"]
    for f in range(f0, f1 + 1):
        offs = motion_offsets(f)
        for name, off in offs.items():
            pb = rig.pose.bones[name]
            # Bone axes match the armature axes for these bones (along +Y or +Z with roll 0), so
            # set the offset in armature space through the bone's rest matrix.
            rest = pb.bone.matrix_local.to_3x3()
            pb.location = rest.inverted() @ Vector(off)
            pb.keyframe_insert("location", frame=f)
    _make_linear(rig)
    scene.frame_start, scene.frame_end = f0, f1
    scene.frame_set(f0)
    return scene


# Edge-only crossings. Thin square bars (0.1 m thick, 2 m long) turned 45 degrees about their
# length, so a sharp edge runs along the top and bottom. Their middles are 0.13 m off the
# crossing point, so no corner or sampled edge point sits inside the other bar.
EDGE_CROSS = {
    "thick": 0.1, "length": 2.0, "offset": 0.13,
    "cross": {"y": 0.0, "z": 0.5, "depth": 0.02},     # bottom edge of B 2 cm below top edge of A
    "miss": {"y": 3.0, "z": 0.5, "clear": 0.005, "tilt_deg": 20.0},  # B tilted, edges 5 mm apart vertically
    "touch": {"y": -3.0},                              # two 0.5 m boxes face to face
}


def _bar(scene, name, matrix):
    ob = _box(scene, name, 1.0, (0, 0, 0))
    ob.matrix_world = matrix
    return ob


def edge_cross_truth():
    e = EDGE_CROSS
    d = e["cross"]["depth"]
    m = e["miss"]
    return {"cross_depth": d, "cross_volume": 2 * d ** 3 / 3,
            "miss_gap": m["clear"] * math.cos(math.radians(m["tilt_deg"]))}


def build_edge_cross_scene():
    from mathutils import Matrix
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    e = EDGE_CROSS
    half_diag = e["thick"] / math.sqrt(2)
    s_along_x = Matrix.Diagonal((e["length"], e["thick"], e["thick"], 1.0))
    s_along_y = Matrix.Diagonal((e["thick"], e["length"], e["thick"], 1.0))
    r_ax = Matrix.Rotation(math.radians(45), 4, "X")  # diamond section, edge on top
    r_ay = Matrix.Rotation(math.radians(45), 4, "Y")
    for key in ("cross", "miss"):
        row = e[key]
        top_a = row["z"] + half_diag
        # Bar A along X, its top edge at height top_a, passing over (0, row y).
        _bar(scene, f"{key.title()}A", Matrix.Translation((e["offset"], row["y"], row["z"])) @ r_ax @ s_along_x)
        if key == "cross":
            tilt = Matrix.Identity(4)
            target = Vector((0.0, row["y"], top_a - row["depth"]))
        else:
            tilt = Matrix.Rotation(math.radians(row["tilt_deg"]), 4, "X")
            target = Vector((0.0, row["y"], top_a + row["clear"]))
        rot = tilt @ r_ay
        # After the 45 degree turn a corner points straight down; the tilt then turns it.
        down = tilt.to_3x3() @ Vector((0, 0, -half_diag))  # centre to bottom edge
        along = (rot.to_3x3() @ Vector((0, 1, 0))).normalized()
        centre = target - down + along * e["offset"]
        _bar(scene, f"{key.title()}B", Matrix.Translation(centre) @ rot @ s_along_y)
    _box(scene, "TouchFaceA", 0.5, (-0.25, e["touch"]["y"], 0.25))
    _box(scene, "TouchFaceB", 0.5, (0.25, e["touch"]["y"], 0.25))

    cam_data = bpy.data.cameras.new("ShotCamera")
    cam_data.lens = 50
    cam = bpy.data.objects.new("ShotCamera", cam_data)
    look = Vector((0.0, 0.0, e["cross"]["z"] + half_diag - e["cross"]["depth"] / 2))
    cam.location = look + Vector((0.45, -0.55, 0.35))
    cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.frame_start = scene.frame_end = 1
    scene.frame_set(1)
    return scene
