"""Mesh cleanup with Blender's own 3D Print Toolbox (GPL, by the Blender Foundation).

We don't copy the toolbox: inside Blender it is the "3D Print Toolbox" extension; outside (the bpy
module) we import it from a checkout of github.com/blender/blender-addons (object_print3d_utils),
given by ``toolbox_path`` or the OBE_PRINT3D_PATH environment variable.

``clean(ob)`` runs its Check Solid, then Clean Non-manifold (merge doubles, drop loose points and
inside faces, fill holes, fix flipped normals), then Check Solid again, and returns both reports.
"""

import os
import sys

import bpy


def _toolbox(toolbox_path=None):
    path = toolbox_path or os.environ.get("OBE_PRINT3D_PATH")
    if path and path not in sys.path:
        sys.path.insert(0, path)
    try:
        import object_print3d_utils as tb
    except ImportError:
        # installed as an extension inside Blender
        import importlib
        name = next((m for m in sys.modules if m.endswith("print3d_toolbox") or m.endswith("object_print3d_utils")), None)
        if name is None:
            raise RuntimeError("3D Print Toolbox not found: install the extension or set OBE_PRINT3D_PATH")
        tb = importlib.import_module(name)
    if not hasattr(bpy.types, "MESH_OT_print3d_check_solid"):
        try:
            tb.register()
        except ValueError:
            pass
    return tb


def _report(tb):
    try:
        return [x[0] for x in tb.report.info()]
    except Exception:
        return []


def clean(ob, threshold=1e-5, toolbox_path=None, log=print):
    tb = _toolbox(toolbox_path)
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    vl.objects.active = ob
    ob.select_set(True)
    with bpy.context.temp_override(active_object=ob, object=ob, selected_objects=[ob]):
        bpy.ops.mesh.print3d_check_solid()
    before = _report(tb)
    n0 = (len(ob.data.vertices), len(ob.data.polygons))
    with bpy.context.temp_override(active_object=ob, object=ob, selected_objects=[ob], edit_object=ob):
        bpy.ops.mesh.print3d_clean_non_manifold(threshold=threshold, sides=0)
        # the toolbox leaves the mesh in edit mode; attributes are only written back in object mode
        bpy.ops.object.mode_set(mode="OBJECT")
    with bpy.context.temp_override(active_object=ob, object=ob, selected_objects=[ob]):
        bpy.ops.mesh.print3d_check_solid()
    after = _report(tb)
    n1 = (len(ob.data.vertices), len(ob.data.polygons))
    log(f"  toolbox before: {before}")
    log(f"  toolbox after:  {after}  points {n0[0]}->{n1[0]}, faces {n0[1]}->{n1[1]}")
    return dict(before=before, after=after, points=[n0[0], n1[0]], faces=[n0[1], n1[1]])
