"""Painter's light: the light a concept artist paints on a creature sheet, built for each camera
(build log step 40).

A sheet's drawings are each lit the same way relative to the viewer, whatever way the creature faces:
a warm key from high front-left, a hot rim from behind that outlines the back and the far side, a warm
bounce from the ground that lifts the belly, and a low fill so shadows stay coloured, not black. Fixed
world lights (our old studio) lit each view of the turnaround differently. painter_rig() places the
lights around the current camera, so every view gets the sheet's light.

    from openblendeye.lighting import painter_rig
    painter_rig(scene, scene.camera)                 # before each render
"""

import math

import bpy
from mathutils import Vector

PRESETS = {
    # (azimuth from the camera, degrees, + = camera left; elevation; energy; colour; sun angle)
    # the same rig with whiter lights: the warm one pushed the body's colour 25% stronger and yellower
    # than the sheet's (colour eye 63.9 to 62.4 while the picker rose); the rim keeps a little warmth
    "painter": {"key": (40, 48, 3.2, (1.0, 0.97, 0.93), 10),
                "rim": (160, 32, 4.0, (1.0, 0.88, 0.76), 6),
                "rim2": (-150, 25, 2.0, (1.0, 0.85, 0.72), 6),
                "bounce": (10, -55, 0.8, (1.0, 0.72, 0.58), 30),
                "fill": 0.35, "fill_col": (0.78, 0.77, 0.78)},
    "painter_warm": {"key": (40, 48, 3.4, (1.0, 0.93, 0.82), 10),
                "rim": (160, 32, 4.5, (1.0, 0.78, 0.55), 6),
                "rim2": (-150, 25, 2.2, (1.0, 0.70, 0.45), 6),
                "bounce": (10, -55, 1.1, (1.0, 0.50, 0.25), 30),
                "fill": 0.35, "fill_col": (0.80, 0.74, 0.72)},
    # the beauty light (build log step 41): a broad soft key (wide sun angle, soft shadow edges), a hot
    # warm rim from behind that draws the sheet's glowing edge on the spikes and wing bones, a cool sky
    # fill so the shadow sides go crimson-purple instead of flat orange, and a faint warm floor bounce
    "beauty": {"key": (45, 40, 3.4, (1.0, 0.95, 0.88), 22),
               "rim": (155, 28, 5.5, (1.0, 0.80, 0.60), 4),
               "rim2": (-150, 22, 2.6, (1.0, 0.82, 0.66), 4),
               "bounce": (10, -50, 0.6, (1.0, 0.62, 0.42), 35),
               "fill": 0.32, "fill_col": (0.74, 0.78, 0.88)},
}


def _dir(cam, az, el):
    M = cam.matrix_world
    back = Vector(M.col[2][:3])          # from the subject toward the camera
    right = Vector(M.col[0][:3])
    up = Vector((0, 0, 1))
    back.z = 0
    right.z = 0
    back.normalize()
    right.normalize()
    a, e = math.radians(az), math.radians(el)
    d = back * math.cos(a) * math.cos(e) - right * math.sin(a) * math.cos(e) + up * math.sin(e)
    return d.normalized()


def painter_rig(scene, cam, preset="painter", scale=1.0):
    """Create or move the rig's sun lights around cam; returns the light objects."""
    P = PRESETS[preset]
    obs = []
    for nm in ("key", "rim", "rim2", "bounce"):
        az, el, en, col, ang = P[nm]
        name = "OBE_Painter_" + nm
        ob = bpy.data.objects.get(name)
        if ob is None:
            ld = bpy.data.lights.new(name, "SUN")
            ob = bpy.data.objects.new(name, ld)
            scene.collection.objects.link(ob)
        ob.data.energy = en * scale
        ob.data.color = col
        ob.data.angle = math.radians(ang)
        d = _dir(cam, az, el)
        ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        obs.append(ob)
    # old fixed studio suns off, a warm low fill from the world
    for nm in ("OBE_Key", "OBE_Rim"):
        o = bpy.data.objects.get(nm)
        if o is not None:
            o.hide_render = True
    w = scene.world
    if w is not None and w.use_nodes:
        for n in w.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Color"].default_value = (*P["fill_col"], 1)
                n.inputs["Strength"].default_value = P["fill"]
    return obs
