"""Glow for emissive cracks and eyes. EEVEE lost its Bloom setting in Blender 4.2, so the glow is
made in the compositor with a Glare node set to Bloom, which works for EEVEE and Cycles alike."""

import bpy


def add_bloom(scene, threshold=1.0, size=0.5, strength=0.6):
    ng = None
    try:
        ng = scene.compositing_node_group
    except AttributeError:
        pass
    if ng is None:
        ng = bpy.data.node_groups.new("OBE Glow", "CompositorNodeTree")
        try:
            scene.compositing_node_group = ng
        except AttributeError:
            scene.use_nodes = True
            ng = scene.node_tree
    nodes = ng.nodes
    if "OBE Bloom" in nodes:
        gl = nodes["OBE Bloom"]
    else:
        rl = next((n for n in nodes if n.bl_idname == "CompositorNodeRLayers"), None) or nodes.new("CompositorNodeRLayers")
        gl = nodes.new("CompositorNodeGlare")
        gl.name = "OBE Bloom"
        out = next((n for n in nodes if n.bl_idname in ("NodeGroupOutput", "CompositorNodeComposite")), None)
        if out is None:
            try:
                ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
                out = nodes.new("NodeGroupOutput")
            except Exception:
                out = nodes.new("CompositorNodeComposite")
        ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
        ng.links.new(gl.outputs["Image"], out.inputs[0])
        rl.location, gl.location, out.location = (-300, 0), (0, 0), (300, 0)
    # Blender 5 moved the glare settings to inputs; older versions keep them as properties
    def setv(name, prop, v):
        if name in gl.inputs:
            gl.inputs[name].default_value = v
        elif hasattr(gl, prop):
            setattr(gl, prop, v)
    try:
        if "Type" in gl.inputs:
            gl.inputs["Type"].default_value = "Bloom"
        else:
            gl.glare_type = "BLOOM"
    except Exception:
        pass
    setv("Threshold", "threshold", threshold)
    setv("Size", "size", size)
    setv("Strength", "mix", strength)
    scene.render.use_compositing = True
    return gl
