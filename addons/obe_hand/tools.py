"""OBE Hand tools: Blender's own tools, called by name, the way an artist reaches for them.

Every tool takes plain JSON-able arguments and returns a plain dict, so the hand server
(__init__.py) can run it for a client on another machine and the eye loop can log it. Tools that
need a 3D view (sculpt strokes, viewport shots, view-dependent operators) find one in the open
Blender window and run inside it with a context override; in background Blender they say so
instead of failing silently.

Tools
    info()                                  objects, mode, counts, active object
    health(objects=None)                    openblendeye.health on the scene (flipped faces, holes...)
    select(objects, active=None)            select by name, set the active object
    mode(mode)                              OBJECT, EDIT, SCULPT ...
    op(name, params={}, mode=None)          any Blender operator, e.g. "mesh.normals_make_consistent"
    modifier(object, type, settings={}, apply=False, name=None)
    brush(name)                             pick a sculpt brush from Blender's Essentials (Draw, Clay Strips...)
    sculpt(object, points, radius, strength, brush=None, symmetry="X", invert=False, spacing=None)
                                            a real brush stroke along world-space points on the surface
    soft_move(object, at, move=None, scale=None, radius, falloff="SMOOTH", pick=0.0)
                                            proportional editing (soft selection): grab, scale a region
                                            the way an artist reshapes big forms in Edit Mode (G / S + O)
    frame(object=None, view="FRONT", fill=0.8)
                                            point the viewport at a part, like pressing numpad keys + frame
    shot(path, size=None)                   picture of what the viewport shows (what the artist sees)
    render(path, camera=None, size=512, samples=16, engine="CYCLES")
    rest_pose(armature, rest=True)          show a rig's rest pose (sculpt the modelled shape)
    brushes()                               the sculpt brushes Blender ships
    checkpoint(name) / restore(name)        save a step to disk / go back to it (keep only what helps)
    save(path)                              save the .blend
    run(code)                               last resort: a few lines of bpy, when no tool fits yet

The socket and JSON shape follow the idea of blender-mcp (ahujasid, its addon runs a socket server
inside Blender that takes {"type", "params"}); this is our own code with Blender's modelling and
sculpt tools as the tools, and no outside generators.
"""

import os
import tempfile

import bpy

CHECKPOINTS = os.environ.get("OBE_HAND_CHECKPOINTS",
                             os.path.join(tempfile.gettempdir(), "obe_hand_checkpoints"))
_LOOK = {}  # last frame() asked for, so background Blender can take the same picture with a camera
SCULPT_BRUSHES = "brushes/essentials_brushes-mesh_sculpt.blend/Brush/"


# ---------------------------------------------------------------- context
def view3d(create=True):
    """(window, area, region, space) of the biggest 3D view, or None in background Blender.
    When the open file shows no 3D view, the biggest area of the window becomes one, the way an
    artist switches an editor to the 3D Viewport, with solid shading and cavity to read the form."""
    if bpy.app.background:  # a saved screen may be listed, but nothing draws it
        return None
    wm = bpy.context.window_manager
    if create and wm.windows and not any(a.type == "VIEW_3D" for w in wm.windows for a in w.screen.areas):
        area = max(wm.windows[0].screen.areas, key=lambda a: a.width * a.height)
        area.type = "VIEW_3D"
        sp = area.spaces.active
        sp.shading.type = "SOLID"
        sp.shading.show_cavity = True
        sp.overlay.show_overlays = True
    best = None
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                reg = next((r for r in area.regions if r.type == "WINDOW"), None)
                if reg and (best is None or area.width * area.height > best[1].width * best[1].height):
                    best = (win, area, reg, area.spaces.active)
    return best


def override(need_view=False, **extra):
    v = view3d()
    if v is None:
        if need_view:
            raise RuntimeError("this tool needs Blender open with a 3D view (not background mode)")
        return bpy.context.temp_override(**extra)
    win, area, reg, sp = v
    return bpy.context.temp_override(window=win, screen=win.screen, area=area, region=reg,
                                     space_data=sp, **extra)


def obj(name):
    ob = bpy.data.objects.get(name)
    if ob is None:
        raise KeyError("no object named %r" % name)
    return ob


# ---------------------------------------------------------------- tools
def info():
    ob = bpy.context.view_layer.objects.active
    out = {"file": bpy.data.filepath, "mode": bpy.context.mode, "active": ob.name if ob else None,
           "has_view": view3d() is not None, "objects": []}
    for o in bpy.context.scene.objects:
        e = {"name": o.name, "type": o.type, "visible": o.visible_get()}
        if o.type == "MESH":
            e.update(verts=len(o.data.vertices), faces=len(o.data.polygons),
                     modifiers=[m.type for m in o.modifiers])
        out["objects"].append(e)
    return out


def health(objects=None):
    import sys

    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if here not in sys.path:
        sys.path.insert(0, here)
    from openblendeye import health as h

    rep = h.check_scene(bpy.context.scene, names=objects)
    return {"words": h.words(rep), "report": rep}


def select(objects, active=None):
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for o in bpy.context.scene.objects:
        o.select_set(o.name in objects)
    bpy.context.view_layer.objects.active = obj(active or objects[0])
    return {"selected": list(objects), "active": active or objects[0]}


def mode(mode):
    with override():
        bpy.ops.object.mode_set(mode=mode)
    return {"mode": bpy.context.mode}


def op(name, params=None, mode=None):
    """Run any Blender operator by its python name, inside the 3D view when there is one."""
    cat, fn = name.split(".", 1)
    f = getattr(getattr(bpy.ops, cat), fn)
    if mode:
        _mode(mode)
    with override():
        res = f(**(params or {}))
    return {"result": sorted(res)}


def _mode(m):
    if bpy.context.view_layer.objects.active is None:  # nothing to change the mode of
        if m == "OBJECT":
            return
        raise RuntimeError("select an object before switching to %s mode" % m)
    if bpy.context.mode == m or (m == "EDIT" and bpy.context.mode.startswith("EDIT")):
        return
    with override():
        bpy.ops.object.mode_set(mode=m)


def modifier(object, type, settings=None, apply=False, name=None):
    ob = obj(object)
    m = ob.modifiers.new(name or type.title(), type)
    for k, v in (settings or {}).items():
        if k == "object":
            v = obj(v)
        setattr(m, k, v)
    out = {"modifier": m.name}
    if apply:
        select([ob.name])
        with override(active_object=ob, object=ob):
            bpy.ops.object.modifier_apply(modifier=m.name)
        out["applied"] = True
    return out


def brush(name):
    """Make one of Blender's Essentials sculpt brushes the active brush (Draw, Clay Strips, Crease,
    Smooth, Inflate, Grab, Pinch, Draw Sharp, Layer, Flatten, Scrape ...)."""
    with override(need_view=True):
        bpy.ops.brush.asset_activate(asset_library_type="ESSENTIALS",
                                     relative_asset_identifier=SCULPT_BRUSHES + name)
    b = bpy.context.tool_settings.sculpt.brush
    return {"brush": b.name if b else None}


def frame(object=None, view="FRONT", fill=0.8, target=None, direction=None, distance=None):
    """Point the viewport at a part, as an artist does before working on it: a named side
    (FRONT, RIGHT, TOP ...) and the object framed, or look along `direction` (world vector, from
    the eye toward the part) at `target`, from `distance` away."""
    from mathutils import Vector

    if direction is not None:
        _LOOK.update(target=target, direction=direction, distance=distance)
    v = view3d()
    if v is None and direction is not None:  # background Blender: shot() will use a camera
        return {"view": "direction (camera, background)"}
    win, area, reg, sp = _need_view()
    r3 = sp.region_3d
    if direction is not None:
        d = Vector(direction).normalized()
        r3.view_rotation = (-d).to_track_quat("Z", "Y")
        if target is not None:
            r3.view_location = Vector(target)
        if distance:
            r3.view_distance = float(distance)
        r3.view_perspective = "PERSP"
        area.tag_redraw()
        return {"view": "direction", "distance": r3.view_distance}
    with override(need_view=True):
        bpy.ops.view3d.view_axis(type=view)
        if object:
            prev = bpy.context.mode
            if prev != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            select([object])
            bpy.ops.view3d.view_selected()
            if prev.startswith("SCULPT"):
                bpy.ops.object.mode_set(mode="SCULPT")
    r3.view_distance /= max(fill, 0.05) / 0.8
    return {"view": view}


def _need_view():
    v = view3d()
    if v is None:
        raise RuntimeError("this tool needs Blender open with a 3D view (not background mode)")
    return v


def sculpt(object, points, radius, strength=0.5, brush=None, symmetry="X", invert=False,
           spacing=None, pressure=1.0, passes=1):
    """A real sculpt stroke: the brush is dragged through the viewport along world points.

    points: [[x, y, z], ...] on (or near) the surface, in world space, in stroke order.
    radius: brush radius in world units (turned into screen pixels at each point).
    The stroke goes through Blender's own brush engine, so falloff, spacing, symmetry,
    dyntopo and the brush's own behaviour are Blender's."""
    from bpy_extras import view3d_utils
    from mathutils import Vector

    ob = obj(object)
    if bpy.context.view_layer.objects.active != ob or bpy.context.mode != "SCULPT":
        select([ob.name])
        _mode("SCULPT")
    if brush:
        globals()["brush"](brush)
    win, area, reg, sp = _need_view()
    rv3d = sp.region_3d
    ts = bpy.context.tool_settings
    sc = ts.sculpt
    for ax in "XYZ":
        setattr(ob, "use_mesh_mirror_" + ax.lower(), ax in (symmetry or ""))
    b = sc.brush
    b.strength = float(strength)
    if spacing:
        b.spacing = int(spacing)
    ups = getattr(sc, "unified_paint_settings", None) or getattr(ts, "unified_paint_settings")
    stroke = []
    for i, p in enumerate(points):
        P = Vector(p)
        xy = view3d_utils.location_3d_to_region_2d(reg, rv3d, P)
        if xy is None:
            continue
        side = view3d_utils.location_3d_to_region_2d(reg, rv3d, P + rv3d.view_rotation @ Vector((radius, 0, 0)))
        px = max(2.0, (side - xy).length) if side is not None else 20.0
        stroke.append({"name": "", "location": tuple(P), "mouse": (xy.x, xy.y),
                       "mouse_event": (xy.x, xy.y), "is_start": i == 0,
                       "pressure": float(pressure), "size": px, "time": float(i), "x_tilt": 0.0,
                       "y_tilt": 0.0})
    if not stroke:
        return {"dabs": 0, "note": "no point was in front of the view; frame the part first"}
    ups.use_unified_size = True
    ups.size = int(stroke[0]["size"])
    ups.use_unified_strength = False
    with override(need_view=True, active_object=ob, object=ob):
        for _ in range(int(passes)):  # an artist goes over a stroke again to build it up
            bpy.ops.sculpt.brush_stroke(stroke=stroke, mode="INVERT" if invert else "NORMAL",
                                        override_location=True)
    return {"dabs": len(stroke), "passes": int(passes), "brush": b.name,
            "radius_px": round(stroke[0]["size"], 1)}


def shot(path, size=900):
    """Picture of the viewport as the artist sees it: Blender's viewport render of the 3D view
    (solid shading with cavity, no overlays or popups), square, size pixels. In background
    Blender (no window) the same picture is taken with a camera where the last frame() looked."""
    if view3d() is None:
        return _camera_shot(path, size)
    win, area, reg, sp = _need_view()
    sc = bpy.context.scene
    r = sc.render
    old = (r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath, r.film_transparent)
    ov = sp.overlay.show_overlays
    r.resolution_x = r.resolution_y = int(size)
    r.resolution_percentage = 100
    r.film_transparent = False
    sp.overlay.show_overlays = False
    try:
        with override(need_view=True):
            bpy.ops.render.opengl(view_context=True)
        img = bpy.data.images["Render Result"]
        img.save_render(filepath=path)
    finally:
        r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath, r.film_transparent = old
        sp.overlay.show_overlays = ov
    return {"path": path}


def _camera_shot(path, size):
    """Background Blender has no viewport (and no GPU for Workbench here), so the same clay view is
    rendered with Cycles: a camera where frame() looked, grey clay on every mesh, a key light."""
    from mathutils import Vector

    if not _LOOK.get("direction"):
        raise RuntimeError("background shot needs frame(direction=..., target=...) first")
    sc = bpy.context.scene
    d = Vector(_LOOK["direction"]).normalized()
    tgt = Vector(_LOOK["target"])
    made = []

    def new(kind, name, data=None):
        ob = bpy.data.objects.new(name, data)
        sc.collection.objects.link(ob)
        made.append((ob, data))
        return ob

    cam = new("CAMERA", "obe_hand_look", bpy.data.cameras.new("obe_hand_look"))
    cam.data.lens = 35
    cam.location = tgt - d * float(_LOOK.get("distance") or 1.0) * 1.6
    rot = (-d).to_track_quat("Z", "Y")
    cam.rotation_euler = rot.to_euler()
    sun = new("LIGHT", "obe_hand_key", bpy.data.lights.new("obe_hand_key", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = (rot @ Vector((0, 0, 1)).rotation_difference(Vector((0.5, 0.6, 1)).normalized())).to_euler()
    clay = bpy.data.materials.new("obe_hand_clay")
    clay.diffuse_color = (0.6, 0.6, 0.6, 1)
    world = bpy.data.worlds.new("obe_hand_sky")
    world.color = (0.35, 0.35, 0.36)
    vl = bpy.context.view_layer
    r = sc.render
    old = (sc.camera, sc.world, vl.material_override, r.engine, sc.cycles.samples, r.resolution_x,
           r.resolution_y, r.resolution_percentage, r.filepath, r.use_compositing, r.use_sequencer,
           r.film_transparent)
    m = bpy.context.mode
    if m != "OBJECT":
        _mode("OBJECT")
    shown = [o for o in sc.objects if o.type == "MESH" and o.visible_get() and o.hide_render]
    # shot visibility can be keyed (hide_render animated per shot); take the key off for this picture
    keyed = [(o, o.animation_data.action, getattr(o.animation_data, "action_slot", None)) for o in shown
             if o.animation_data and o.animation_data.action]
    bound = [(mk, mk.camera) for mk in sc.timeline_markers if mk.camera]  # shot cuts pick cameras
    try:
        for mk, _ in bound:
            mk.camera = None
        for o, _, _ in keyed:
            o.animation_data.action = None
        for o in shown:  # the picture shows what the viewport shows
            o.hide_render = False
        sc.camera, sc.world, vl.material_override = cam, world, clay
        r.engine = "CYCLES"
        sc.cycles.samples = 12
        sc.cycles.use_denoising = True
        r.resolution_x = r.resolution_y = int(size)
        r.resolution_percentage = 100
        r.filepath = path
        r.use_compositing = r.use_sequencer = r.film_transparent = False
        bpy.ops.render.render(write_still=True)
    finally:
        (sc.camera, sc.world, vl.material_override, r.engine, sc.cycles.samples, r.resolution_x,
         r.resolution_y, r.resolution_percentage, r.filepath, r.use_compositing, r.use_sequencer,
         r.film_transparent) = old
        for o in shown:
            o.hide_render = True
        for mk, c in bound:
            mk.camera = c
        for o, act, slot in keyed:
            o.animation_data.action = act
            if slot is not None:
                o.animation_data.action_slot = slot
        for ob, data in made:
            kind = ob.type
            bpy.data.objects.remove(ob)
            (bpy.data.cameras if kind == "CAMERA" else bpy.data.lights).remove(data)
        bpy.data.materials.remove(clay)
        bpy.data.worlds.remove(world)
        if m.startswith("SCULPT"):
            _mode("SCULPT")
        elif m.startswith("EDIT"):
            _mode("EDIT")
    return {"path": path, "how": "camera, clay (background)", "unhid": [o.name for o in shown]}


def _coords(me):
    import numpy as np

    a = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def _islands(me):
    """Connected pieces of a mesh, as one label per vertex (each spike, tooth, horn...)."""
    import numpy as np

    n = len(me.vertices)
    par = np.arange(n)
    e = np.empty(len(me.edges) * 2, np.int64)
    me.edges.foreach_get("vertices", e)
    e = e.reshape(-1, 2)

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for a, b in e:
        ra, rb = find(a), find(b)
        if ra != rb:
            par[ra] = rb
    return np.array([find(i) for i in range(n)])


def _carry(ob, before, after, names):
    """Pieces that sit on the skin (teeth, spikes, horns as their own objects) ride along with a
    reshape: each piece moves as a whole by how much the skin under it moved, so it keeps its shape
    and stays seated, the way they would if they were part of the sculpt."""
    import numpy as np
    from mathutils import Matrix
    from mathutils.kdtree import KDTree

    M = np.array(ob.matrix_world)
    W0 = before @ M[:3, :3].T + M[:3, 3]
    D = (after - before) @ M[:3, :3].T
    moved = np.linalg.norm(D, axis=1) > 1e-7
    if not moved.any():
        return {}
    c = W0[moved].mean(0)
    reach = np.linalg.norm(W0[moved] - c, axis=1).max() * 1.5 + 0.05
    idx = np.nonzero(np.linalg.norm(W0 - c, axis=1) < reach)[0]  # skin near the change only
    kd = KDTree(len(idx))
    for j, i in enumerate(idx):
        kd.insert(W0[i], j)
    kd.balance()
    out = {}
    for nm in names:
        o = bpy.data.objects.get(nm)
        if o is None or o.type != "MESH" or o == ob:
            continue
        me = o.data
        C = _coords(me)
        N = np.array(o.matrix_world)
        Wo = C @ N[:3, :3].T + N[:3, 3]
        lab = _islands(me)
        Ninv = np.linalg.inv(N[:3, :3])
        changed = 0
        near_change = np.linalg.norm(Wo - c, axis=1) < reach
        for piece in np.unique(lab[near_change]):
            vs = np.nonzero(lab == piece)[0]
            # the piece's root: its vertex closest to the skin
            best = None
            for v in vs[:: max(1, len(vs) // 64)]:
                co, j, dist = kd.find(Wo[v])
                if best is None or dist < best[2]:
                    best = (v, j, dist)
            near = kd.find_n(Wo[best[0]], 6)
            w = np.array([1.0 / (d + 1e-5) for _, _, d in near])
            dw = sum(wi * D[idx[j]] for wi, (_, j, _) in zip(w, near)) / w.sum()
            if np.linalg.norm(dw) < 1e-7:
                continue
            C[vs] += Ninv @ dw
            changed += 1
        if changed:
            me.vertices.foreach_set("co", C.ravel())
            me.update()
            out[nm] = changed
    return out


def soft_move(object, at=None, move=None, scale=None, radius=0.1, falloff="SMOOTH", pick=0.0,
              connected=False, pivot=None, carry="auto", rotate=None, part=None):
    """Reshape a big form with proportional editing, Blender's soft selection: pick the vertices
    at `at` (world point; within `pick` of it, or just the nearest one), then grab them by `move`
    (world vector) and/or scale them by `scale` ([sx, sy, sz] along world axes, about `pivot` or
    the picked vertices' middle), with the change fading out to nothing at `radius` (world units)
    along Blender's `falloff` curve (SMOOTH, SPHERE, ROOT, SHARP, LINEAR, CONSTANT...).
    rotate: [ax, ay, az, degrees], a turn about that world axis through `pivot` (Edit Mode R).
    part: pick every vertex of a named part instead of a point (e.g. "Horn_L", from the rig's
    part_names), so a horn can be turned as a whole with only its root blending into the skull.
    This is the Edit Mode G / S / R with O switched on that artists use to block in proportions.
    carry: other objects whose pieces ride along with the skin ("auto": every mesh on the same rig)."""
    import bmesh
    from mathutils import Vector

    ob = obj(object)
    if carry == "auto":
        rig = next((m.object for m in ob.modifiers if m.type == "ARMATURE" and m.object), None)
        carry = [o.name for o in bpy.context.scene.objects if o.type == "MESH" and o != ob and rig
                 and (o.parent == rig or any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers))]
    _mode("OBJECT")
    before = _coords(ob.data)
    select([ob.name])
    _mode("EDIT")
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    inv = ob.matrix_world.inverted()
    p = inv @ Vector(at) if at is not None else None
    for v in bm.verts:
        v.select = False
    for e in bm.edges:
        e.select = False
    for f in bm.faces:
        f.select = False
    # world radius into object units (objects here are scaled evenly)
    s = ob.matrix_world.to_scale()[0]
    n = 0
    if part is not None:
        rig = next((m.object for m in ob.modifiers if m.type == "ARMATURE" and m.object), None)
        pn = list(rig["part_names"])
        _pa = ob.data.attributes["part"]
        lay = bm.verts.layers.int.get("part")
        want = pn.index(part)
        for v in bm.verts:
            if v[lay] == want:
                v.select = True
                n += 1
    elif pick and pick > 0:
        for v in bm.verts:
            if (v.co - p).length * s <= pick:
                v.select = True
                n += 1
    if n == 0 and at is not None:
        v = min(bm.verts, key=lambda v: (v.co - p).length)
        v.select = True
        n = 1
    bm.select_flush(True)
    bmesh.update_edit_mesh(ob.data)
    ts = bpy.context.tool_settings
    old_pivot = ts.transform_pivot_point
    cur = bpy.context.scene.cursor.location.copy()
    kw = dict(use_proportional_edit=True, proportional_edit_falloff=falloff,
              proportional_size=float(radius), use_proportional_connected=bool(connected))
    try:
        with override():
            if pivot is not None:
                bpy.context.scene.cursor.location = Vector(pivot)
                ts.transform_pivot_point = "CURSOR"
            if scale is not None:
                bpy.ops.transform.resize(value=tuple(scale), orient_type="GLOBAL", **kw)
            if rotate is not None:
                import math
                from mathutils import Matrix
                # turn the 3D cursor so its Z is the axis, then rotate about the cursor's Z (a VIEW
                # orientation has no view to read in background mode and turned about the wrong axis)
                crs = bpy.context.scene.cursor
                old_rot = (crs.rotation_mode, crs.rotation_quaternion.copy(), crs.rotation_euler.copy())
                crs.rotation_mode = "QUATERNION"
                crs.rotation_quaternion = Matrix(_axis_matrix(rotate[:3])).to_quaternion()
                try:
                    bpy.ops.transform.rotate(value=math.radians(rotate[3]), orient_axis="Z", orient_type="CURSOR",
                                             **kw)
                finally:
                    crs.rotation_quaternion, crs.rotation_euler = old_rot[1], old_rot[2]
                    crs.rotation_mode = old_rot[0]
            if move is not None:
                bpy.ops.transform.translate(value=tuple(move), orient_type="GLOBAL", **kw)
    finally:
        ts.transform_pivot_point = old_pivot
        bpy.context.scene.cursor.location = cur
    _mode("OBJECT")
    carried = _carry(ob, before, _coords(ob.data), carry or [])
    return {"picked": n, "radius": radius, "falloff": falloff, "carried": carried}


def _axis_matrix(axis):
    """An orientation whose Z is `axis`, so a turn about "Z" in it is a turn about that axis."""
    from mathutils import Vector
    z = Vector(axis).normalized()
    x = z.orthogonal().normalized()
    y = z.cross(x)
    return ((x.x, y.x, z.x), (x.y, y.y, z.y), (x.z, y.z, z.z))


def details(step, options=None, replace=None):
    """Run one step of our own Dragon Skin add-on (obe_dragon_skin.head_details) on the fire head:
    "teeth", "crown", "frills" ... with its options (e.g. {"tooth-len": 0.9}); `replace` names an old
    piece (object) to delete first, so the step grows a fresh one."""
    import sys
    from obe_dragon_skin import head_details as hd
    _mode("OBJECT")
    if replace and replace in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[replace], do_unlink=True)
    keep = list(sys.argv)
    for k, v in (options or {}).items():
        sys.argv += ["--" + k] if v is True else ["--" + k, str(v)]
    try:
        H = hd.Head(bpy.data.objects["Fire_Dragon"], bpy.data.objects["Fire_Rig"])
        out = getattr(hd, "step_" + step)(H)
    finally:
        sys.argv[:] = keep
    return {"step": step, "made": getattr(out, "name", None)}


def seat(objects, onto, up=(0, 0, 1), margin=0.003, reach=0.05):
    """Push pieces back under the skin where a reshape left their root poking out on top (a tooth
    root through the top of a lowered snout): any vertex with skin just below it and nothing above it
    is outside; each such piece moves down until it is back inside, plus `margin`. Tips that hang
    out below the lip have skin above them and are left alone."""
    import numpy as np
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    sk = obj(onto)
    _mode("OBJECT")
    tree = BVHTree.FromPolygons([sk.matrix_world @ v.co for v in sk.data.vertices],
                                [p.vertices[:] for p in sk.data.polygons])
    u = Vector(up).normalized()
    out = {}
    for nm in objects:
        o = obj(nm)
        me = o.data
        C = _coords(me)
        N = np.array(o.matrix_world)
        W = C @ N[:3, :3].T + N[:3, 3]
        lab = _islands(me)
        Ninv = np.linalg.inv(N[:3, :3])
        moved = 0
        for piece in np.unique(lab):
            vs = np.nonzero(lab == piece)[0]
            need = 0.0
            for v in vs:
                p = Vector(W[v])
                below = tree.ray_cast(p, -u, reach)
                if below[0] is None:
                    continue
                if tree.ray_cast(p + u * 1e-4, u, 1.0)[0] is None:  # open sky above: outside
                    need = max(need, below[3])
            if need > 0:
                C[vs] += Ninv @ (-np.array(u) * (need + margin))
                moved += 1
        if moved:
            me.vertices.foreach_set("co", C.ravel())
            me.update()
        out[nm] = moved
    return {"seated": out}


def render(path, camera=None, size=512, samples=16, engine="CYCLES"):
    sc = bpy.context.scene
    if camera:
        sc.camera = obj(camera)
    r = sc.render
    old = (r.engine, r.resolution_x, r.resolution_y, r.filepath)
    r.engine, r.resolution_x, r.resolution_y, r.filepath = engine, size, size, path
    if engine == "CYCLES":
        sc.cycles.samples = samples
    try:
        bpy.ops.render.render(write_still=True)
    finally:
        r.engine, r.resolution_x, r.resolution_y, r.filepath = old
    return {"path": path}


def rest_pose(armature, rest=True):
    """Show a rig in its rest pose (sculpt on the shape the skin was modelled in) or back in pose."""
    a = obj(armature)
    a.data.pose_position = "REST" if rest else "POSE"
    bpy.context.view_layer.update()
    return {"pose_position": a.data.pose_position}


def brushes():
    """Names of the sculpt brushes in Blender's Essentials library, for brush(name)."""
    p = None
    for kind in ("LOCAL", "SYSTEM"):
        q = os.path.join(bpy.utils.resource_path(kind), "datafiles", "assets", "brushes",
                         "essentials_brushes-mesh_sculpt.blend")
        if os.path.exists(q):
            p = q
            break
    if p is None:
        raise FileNotFoundError("Blender's essentials sculpt brushes were not found")
    with bpy.data.libraries.load(p, assets_only=True) as (src, _):
        names = sorted(src.brushes)
    return {"brushes": names}


def checkpoint(name):
    os.makedirs(CHECKPOINTS, exist_ok=True)
    p = os.path.join(CHECKPOINTS, name + ".blend")
    m = bpy.context.mode
    if m != "OBJECT":
        _mode("OBJECT")
    bpy.ops.wm.save_as_mainfile(filepath=p, copy=True, compress=False)
    if m.startswith("SCULPT"):
        _mode("SCULPT")
    return {"checkpoint": p}


def restore(name):
    p = os.path.join(CHECKPOINTS, name + ".blend")
    bpy.ops.wm.open_mainfile(filepath=p, load_ui=False)
    return {"restored": p}


def save(path):
    if bpy.context.mode != "OBJECT":
        _mode("OBJECT")
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    return {"saved": path}


def run(code):
    """Last resort while no tool fits: run a few lines of bpy and return the dict named `result`."""
    env = {"bpy": bpy}
    exec(code, env)
    return {"result": env.get("result")}


TOOLS = {f.__name__: f for f in (info, health, select, mode, op, modifier, brush, brushes, frame, sculpt,
                                 soft_move, seat, details, shot, render, rest_pose, checkpoint, restore, save, run)}


def call(kind, params=None):
    if kind not in TOOLS:
        raise KeyError("no tool %r; tools: %s" % (kind, ", ".join(TOOLS)))
    return TOOLS[kind](**(params or {}))
