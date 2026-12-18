---
name: water-and-wet-light
description: Rules for wet roads, puddles, water reflections, refraction, caustics and sun glare in Blender.
---

# Water and wet light

His words: "those glossy looking reflections on waters and refraction with the sun. Those matters as well."

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

Free and built in: Principled BSDF (Fresnel is automatic), Ocean modifier, Dynamic Paint wetmaps, Cycles shadow caustics, compositor Glare node. Free extensions: Glare Node Controller 2.3.3 (GPL, 4.2+), Caustics Baking Addon (Blender's extensions site; version not checked). Paid puddle, caustics and flare add-ons (Procedural Wet Puddles Master, Realpuddle Pro, Caustica, Real Caustics, Glared, Flared) are ruled out.

## Rules
- Never fake reflections with a flat metallic value. Water reflects about 2% looking straight down and glass about 4%, rising to almost 100% at grazing angles (Fresnel). Principled BSDF does this itself; it is why a wet road is a mirror towards the horizon.
- Wet is darker and glossier: lower base colour and roughness where wet, puddles near roughness 0 and flat (flatten their bump), damp darker rims round puddles, dry patches on crowns and under cover.
- Make wetness procedural (a mask from noise plus height so water sits in low spots) or from a Dynamic Paint wetmap; no painting, no UVs, no texture packs.
- At night a wet road should catch every lamp and headlight as a long vertical streak; by day wetting darkens pale concrete that would blow out. That is why crews wet streets.
- Rain on water: ripples, not a still mirror. Open water and waves from the Ocean modifier.
- Caustics with Cycles shadow caustics only where they matter (pool floor, a glass): light, caster and receiver flags on; refractive shadows only, up to 4 bounces; casters need smooth normals; no reflection caustics; not on Metal GPUs.
- Sun glare: Glare node with a high threshold so only the sun and real highlights glow. Fog Glow is softer and more physical than Bloom; Streaks or Ghosts only when the sun or a lamp is in or near the frame, and only on some shots.
- Light through water and glass bends: keep real IOR (water 1.33, glass 1.5) and real glass thickness.

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: wet ground (roughness and colour lower where wet, puddles near 0), glare restraint (share of the frame above threshold), reflections present on wet surfaces in the snapshot.

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye, section "Cinematic realism study (Dec 18)".
