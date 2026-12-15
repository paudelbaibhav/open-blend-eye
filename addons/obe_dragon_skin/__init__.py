"""OBE Dragon Skin: the first add-on of the OpenBlendEye bundle.

Scales, belly plates, eyes, horns and fur for a rigged creature, all built by script from Blender's
own nodes. Works as a Blender extension (Object menu > OBE Dragon Skin) and as plain Python modules
for the bpy pipeline (models/lookdev.py).

Modules: spine_uv (scale UV along the bones), atlas_uv (paint atlas with Minimum Stretch),
skin_nodes (the node groups), materials (presets), masks, fur (Geometry Nodes strands with
Blender's hair groups), glow (compositor bloom), bake (to image textures), cleanup (Blender's
3D Print Toolbox), preview (studio stills), head_details (fire head: crown, teeth, mouth, snout).
"""

bl_info = {
    "name": "OBE Dragon Skin",
    "author": "OpenBlendEye",
    "version": (0, 1, 0),
    "blender": (4, 2, 0),
    "location": "Object > OBE Dragon Skin",
    "description": "Procedural dragon scales, belly plates, eyes, horns and fur for rigged creatures",
    "category": "Material",
}

try:
    import bpy
except ImportError:  # outside Blender
    bpy = None

if bpy is not None:
    from bpy.props import EnumProperty

    def _rig_of(ob):
        p = ob.parent
        return p if p is not None and p.type == "ARMATURE" and "part_names" in p else None

    class OBE_OT_dress_dragon(bpy.types.Operator):
        """Give the active rigged creature its scale UV, masks and skin materials"""
        bl_idname = "obe.dress_dragon"
        bl_label = "Dress Dragon"
        bl_options = {"REGISTER", "UNDO"}
        preset: EnumProperty(name="Preset", items=[("fire", "Fire", "Red scales, glowing cracks"),
                                                   ("storm", "Storm", "Blue scales, white fur")])

        @classmethod
        def poll(cls, context):
            ob = context.active_object
            return ob is not None and ob.type == "MESH" and _rig_of(ob) is not None

        def execute(self, context):
            from . import fur, materials, setup

            ob = context.active_object
            arm = _rig_of(ob)
            p = materials.PRESETS[self.preset]
            stats, mats = setup.dress(ob, arm, p, log=lambda *a: None)
            if p.get("fur_parts"):
                fur.add_fur(ob, arm, p["fur_parts"], mats["fur_strands"])
            self.report({"INFO"}, f"Dressed {ob.name}: {stats['faces']}")
            return {"FINISHED"}

    class OBE_OT_add_bloom(bpy.types.Operator):
        """Add a compositor bloom so glowing cracks and eyes shine (EEVEE has no bloom setting)"""
        bl_idname = "obe.add_bloom"
        bl_label = "Add Glow"
        bl_options = {"REGISTER", "UNDO"}

        def execute(self, context):
            from . import glow

            glow.add_bloom(context.scene)
            return {"FINISHED"}

    class OBE_OT_head_details(bpy.types.Operator):
        """Fire preset: redder head skin, brown horns, deeper snout, red mouth, teeth and a crown of
        blade spikes (run after Dress Dragon; new pieces follow the Head and Jaw bones)"""
        bl_idname = "obe.head_details"
        bl_label = "Fire Head Details"
        bl_options = {"REGISTER", "UNDO"}

        @classmethod
        def poll(cls, context):
            ob = context.active_object
            return (ob is not None and ob.type == "MESH" and _rig_of(ob) is not None
                    and "OBE Fire Skin" in bpy.data.materials)

        def execute(self, context):
            from . import head_details

            ob = context.active_object
            head_details.run(ob, _rig_of(ob), head_details.KEPT)
            self.report({"INFO"}, f"Head details on {ob.name}: {', '.join(head_details.KEPT)}")
            return {"FINISHED"}

    class OBE_MT_skin(bpy.types.Menu):
        bl_label = "OBE Dragon Skin"
        bl_idname = "OBE_MT_skin"

        def draw(self, context):
            self.layout.operator_menu_enum("obe.dress_dragon", "preset")
            self.layout.operator("obe.head_details")
            self.layout.operator("obe.add_bloom")

    def _menu(self, context):
        self.layout.menu(OBE_MT_skin.bl_idname)

    _classes = (OBE_OT_dress_dragon, OBE_OT_head_details, OBE_OT_add_bloom, OBE_MT_skin)

    def register():
        for c in _classes:
            bpy.utils.register_class(c)
        bpy.types.VIEW3D_MT_object.append(_menu)

    def unregister():
        bpy.types.VIEW3D_MT_object.remove(_menu)
        for c in reversed(_classes):
            bpy.utils.unregister_class(c)
