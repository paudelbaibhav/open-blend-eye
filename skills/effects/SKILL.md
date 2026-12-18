---
name: effects
description: Rules for smoke, fire, dust, fluids and other effects in Blender so they match the film's style and read as real.
---

# Effects

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

Blender's own Mantaflow (smoke, fire, liquid) and geometry-node particle setups are free and built in; check free effect generators before writing our own. No downloaded effect packs or VDB caches made by others.

## Rules
- Effects follow the film's style: photoreal simulates; anime and comic styles draw effects by hand and avoid physics simulation.
- Scale is everything: set the domain and voxel size for the real size of the effect; small-looking smoke means wrong scale or too-fast speed.
- Light the effect with the same sun and HDRI as the scene, so smoke picks up the sky colour and shadows.
- Give effects their own timing to pull the eye; fade them, never pop them on or off.
- Enough samples or denoise so smoke edges are soft, not speckled.

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: snapshot of the effect against the background; look for hard edges, speckle and wrong scale.

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye (Claude Doc "Realism and Blender pro study guide").
