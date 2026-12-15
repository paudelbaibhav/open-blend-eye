"""Free add-ons the OpenBlendEye bundle works with (not copied here; installed from Blender's own
extensions site, extensions.blender.org). All three were bundled with Blender until 4.1 and are GPL.
The hand (addons/obe_hand) drives them like any Blender tool: hand.op(name="mesh.looptools_relax", ...).

    from obe_dragon_skin import companions
    companions.status()      # which are installed and switched on in this Blender

Install (Blender 4.2+, needs internet once):
    blender --online-mode -c extension install --enable vdm_brush_baker,looptools,bool_tool
"""

COMPANIONS = {
    "vdm_brush_baker": {
        "name": "VDM Brush Baker", "license": "GPL-3.0-or-later", "maintainer": "Robin Hohnsbeen",
        "why": "bake our own stamp brushes (a scale, a horn ridge, a brow plate) from a sculpted plane, "
               "so the hand can press a whole shape in one dab instead of building it stroke by stroke",
        "operators": ["sculptplane.create", "vdmbrush.create"],
        "note": "1.0.6 names the new brush asset with a Windows path separator (Brush\\name); on Linux "
                "the bake works but the brush may need picking by name afterwards",
    },
    "looptools": {
        "name": "LoopTools", "license": "GPL-2.0-or-later", "maintainer": "Blender community",
        "why": "edge-flow cleanup before look dev: relax, space, circle, flatten, bridge loops",
        "operators": ["mesh.looptools_relax", "mesh.looptools_space", "mesh.looptools_circle",
                      "mesh.looptools_flatten", "mesh.looptools_bridge", "mesh.looptools_curve", "mesh.looptools_gstretch"],
    },
    "bool_tool": {
        "name": "Bool Tool", "license": "GPL", "maintainer": "Nika Kutsniashvili",
        "why": "quick boolean cuts and joins for hard-surface parts (armour, props, sockets for horns)",
        "operators": ["object.boolean_auto_difference", "object.boolean_auto_union",
                      "object.boolean_auto_intersect", "object.boolean_auto_slice", "object.boolean_brush_difference"],
    },
}


def status():
    """{id: True/False} for each companion: switched on in this Blender or not."""
    import bpy

    on = set(bpy.context.preferences.addons.keys())
    return {k: any(m == k or m.endswith("." + k) for m in on) for k in COMPANIONS}
