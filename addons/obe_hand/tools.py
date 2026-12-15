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

CHECKPOINTS = os.path.join(tempfile.gettempdir(), "obe_hand_checkpoints")
SCULPT_BRUSHES = "brushes/essentials_brushes-mesh_sculpt.blend/Brush/"


# ---------------------------------------------------------------- context
def view3d(create=True):
    """(window, area, region, space) of the biggest 3D view, or None in background Blender.
    When the open file shows no 3D view, the biggest area of the window becomes one, the way an
    artist switches an editor to the 3D Viewport, with solid shading and cavity to read the form."""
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
    (solid shading with cavity, no overlays or popups), square, size pixels."""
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
                                 shot, render, rest_pose, checkpoint, restore, save, run)}


def call(kind, params=None):
    if kind not in TOOLS:
        raise KeyError("no tool %r; tools: %s" % (kind, ", ".join(TOOLS)))
    return TOOLS[kind](**(params or {}))
