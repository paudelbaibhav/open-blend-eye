---
name: compositing-and-grade
description: Rules for Blender compositing and colour grade that make a render look like a photo or film frame: AgX, exposure, glare, grain, lens effects.
---

# Compositing and grade

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

The compositor and its glare, lens distortion and colour nodes are built in; prefer node groups we build over paid LUT packs.

## Rules
- View transform AgX (or Filmic), never Standard. Pick a look on purpose.
- Render to 32-bit EXR with passes (shadow, AO, normals, light groups) so problems can be fixed later.
- Set exposure in post when needed, especially for interiors.
- Glare or slight glow on very bright areas only.
- Grain lightly, mostly in the darks. Lens distortion, chromatic aberration and vignetting very lightly. Sun flare sparingly.
- Remove fireflies. Never ship the raw render.
- Compositing into a plate: match its light, perspective, depth of field and grain.

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: scene setup, a side-by-side of graded and raw snapshot.

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye (Claude Doc "Realism and Blender pro study guide").
