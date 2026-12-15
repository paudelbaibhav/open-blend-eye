"""Small helpers to look at a creature's skin: a plain studio, a camera aimed from a direction,
Cycles on the CPU with denoise. For checking look dev, not for final frames."""

import math

import bpy
import numpy as np
from mathutils import Vector


def studio(scene, strength=0.6, bg=(0.78, 0.78, 0.8)):
    """A light gray studio like the close-up sheets: soft world light plus a key and a rim."""
    w = bpy.data.worlds.get("OBE_Studio") or bpy.data.worlds.new("OBE_Studio")
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bgn = nt.nodes.new("ShaderNodeBackground")
    bgn.inputs["Color"].default_value = (*bg, 1)
    bgn.inputs["Strength"].default_value = strength
    nt.links.new(bgn.outputs[0], out.inputs[0])
    scene.world = w
    for nm, rot, en, size in (("OBE_Key", (50, 0, -35), 3.0, 0.0), ("OBE_Rim", (60, 0, 150), 1.5, 0.0)):
        ob = bpy.data.objects.get(nm)
        if ob is None:
            ld = bpy.data.lights.new(nm, "SUN")
            ob = bpy.data.objects.new(nm, ld)
            scene.collection.objects.link(ob)
        ob.data.energy = en
        ob.data.angle = math.radians(8)
        ob.rotation_euler = [math.radians(a) for a in rot]
    return w


def cycles(scene, res=(960, 540), samples=48, denoise=True, threads=0):
    scene.render.engine = "CYCLES"
    c = scene.cycles
    c.device = "CPU"
    c.samples = samples
    c.use_adaptive_sampling = True
    c.use_denoising = denoise
    try:
        c.denoiser = "OPENIMAGEDENOISE"
    except TypeError:
        pass
    c.max_bounces = 6
    c.transparent_max_bounces = 16
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.threads_mode = "AUTO" if not threads else "FIXED"
    if threads:
        scene.render.threads = threads
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.image_settings.file_format = "PNG"


def world_box(obs, depsgraph):
    pts = []
    for ob in obs:
        ev = ob.evaluated_get(depsgraph)
        me = ev.to_mesh()
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        M = np.array(ev.matrix_world)
        pts.append(co @ M[:3, :3].T + M[:3, 3])
        ev.to_mesh_clear()
    P = np.concatenate(pts)
    return P.min(0), P.max(0), P


def aim_camera(scene, target_pts, azimuth, elevation=12.0, lens=50.0, margin=1.12, name="OBE_PreviewCam",
               center=None):
    """A camera looking at a set of world points from an azimuth (degrees, 0 = from the front, -Y)
    and an elevation, pulled back until all points fit with a margin."""
    cam = bpy.data.objects.get(name)
    if cam is None:
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        scene.collection.objects.link(cam)
    cam.data.lens = lens
    cam.data.sensor_width = 36
    c = np.asarray(center if center is not None else (target_pts.min(0) + target_pts.max(0)) / 2)
    az, el = math.radians(azimuth), math.radians(elevation)
    d = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    fwd = -d
    right = np.cross(fwd, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    rel = target_pts - c
    x = rel @ right
    y = rel @ up
    z = rel @ fwd
    aspect = scene.render.resolution_x / scene.render.resolution_y
    tan_h = (cam.data.sensor_width / 2) / lens
    tan_v = tan_h / aspect
    dist = 0.0
    for xi, yi, zi in ((x, y, z),):
        need = np.maximum(np.abs(xi) / tan_h, np.abs(yi) / tan_v) * margin - zi
        dist = float(need.max())
    pos = c + d * dist
    cam.location = Vector(pos)
    cam.rotation_euler = Vector(fwd).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start = 0.01
    cam.data.clip_end = dist * 4 + 50
    scene.camera = cam
    return cam


def render(scene, path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path
