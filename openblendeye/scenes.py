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
