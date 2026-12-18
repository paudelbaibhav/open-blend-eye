---
name: camera-and-lens
description: Rules for a Blender camera that behaves like a real film camera: focal length, depth of field, shutter, framing, handheld feel.
---

# Camera and lens

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

Camera motion: check free camera-shake and rig tools before keyframing shake by hand; Blender's built-in camera rigs (Add Camera Rigs extension) for dolly and crane moves.

## Rules
- Real lens and sensor values: 35 mm full frame sensor; 24 to 35 mm wide, 50 mm normal, 85 to 135 mm for portraits and products. No extreme wide lens up close.
- 24 fps with motion blur on and shutter 0.5 (180 degrees, 1/48 s). Smaller looks stuttery, bigger looks smeared.
- Depth of field lightly, matched to the scene's real size. Strong blur turns a big scene into a toy (Held et al. 2010).
- Frame like a photographer: natural horizon, one focal point, rule of thirds, subject slightly off centre, foreground and background planned.
- Add slight pitch, tilt and yaw and a little handheld drift; a perfectly level, perfectly still camera reads as CG.
- Chase and action cameras ease in and out; no linear constant-speed moves.

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: lens sanity, miniature risk, scene setup (shutter).

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye (Claude Doc "Realism and Blender pro study guide").
