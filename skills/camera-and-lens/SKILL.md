---
name: camera-and-lens
description: Rules for a Blender camera that behaves like a real film camera: focal length, depth of field, shutter, framing, handheld feel.
---

# Camera and lens

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

Camera motion: check free camera-shake and rig tools before keyframing shake by hand; Blender's built-in camera rigs (Add Camera Rigs extension) for dolly and crane moves.

Focus: the camera's own Focus Object (an Empty on the subject) is built in; Cam Tools (free, GPL, Blender 4.2+) shows the live distance to the focus target. Lens Cap (free on Gumroad, licence not stated) has autofocus with a focus speed: learn from it and rebuild ours. Photographer 5 and the paid autofocus add-ons are ruled out.

## Rules
- Real lens and sensor values: 35 mm full frame sensor; 24 to 35 mm wide, 50 mm normal, 85 to 135 mm for portraits and products. No extreme wide lens up close.
- 24 fps with motion blur on and shutter 0.5 (180 degrees, 1/48 s). Smaller looks stuttery, bigger looks smeared.
- Depth of field matched to the shot's real distance. Shallow focus on a close or medium subject is real and is the cinematic look; strong blur on a wide shot of a big scene turns it into a toy (Held et al. 2010).
- Frame like a photographer: natural horizon, one focal point, rule of thirds, subject slightly off centre, foreground and background planned.
- Add slight pitch, tilt and yaw and a little handheld drift; a perfectly level, perfectly still camera reads as CG.
- Chase and action cameras ease in and out; no linear constant-speed moves.

## Cinematic focus (the "iPhone" look, Dec 18 study)
His words: cinematic means "blurred out background and full focus on the main object. Like iPhone does." Apple built that mode by copying film focus pullers; Blender's camera is a real lens, so we get the real thing.
- Focus is direction: put it where the viewer should look. On a person the eyes, never the ear; on a car the badge, headlight or near front wheel, never empty paint.
- Always focus on an Empty parented to the subject; a fixed focus distance drifts when anything moves. Turn on the camera's Limits display to see the focus plane.
- Focus pulls: ease in and out like a hand on a focus wheel, longer pulls ramp longer, start the pull before the subject arrives, and rack to whatever a character looks at. A pull that looks deliberate breaks the shot.
- Where blur comes from (full frame, thin lens): 35 mm f/2 at 5 m barely softens the background; 85 mm f/2 at 5 m keeps only 0.4 m sharp; 135 mm f/2.8 at 15 m keeps the whole car sharp with a soft world; 100 mm f/2 at 1.5 m (badge, wheel) gives a 3 cm sharp slice and a creamy background. For "whole car sharp, world melted", step back with a long lens.
- Blades 6 to 8 for polygon bokeh, Ratio below 1 for an anamorphic look. Blur is noisy: lower the noise threshold, denoise with albedo and normal.

## Subject or speed: one per shot
His words: "if it's about car, it should be more about car, and if it's about speed, then it should be more about speed."
- About the subject: slow or still, long lens, shallow focus, light that traces its shape, close detail shots (badge, light, wheel, mirror, handle, exhaust; eyes and hands for people).
- About speed: camera travels with the subject so it stays sharp and the world smears. Motorsport photographers need 1/125 s or slower to show speed; our 1/48 s film shutter already shows it, so keep motion blur on, go low near the ground, let the ground rush past, add light shake.
- Mix both in a sequence: wide to set the place (deep focus), details for the subject, tracking shots for speed.

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: lens sanity, miniature risk (strong blur allowed close, flagged on wides), focus on subject, focus target on a key point, pull smoothness, scene setup (shutter).

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye (Claude Doc "Realism and Blender pro study guide").
