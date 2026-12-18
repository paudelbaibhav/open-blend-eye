---
name: modelling-for-realism
description: Rules for modelling objects that read as real in Blender: real scale, bevels, imperfection, edge flow.
---

# Modelling for realism

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

Generators worth checking first: Blender's free extensions (Extra Mesh Objects, Sapling Tree Gen for trees, A.N.T. Landscape for terrain) and the generator section of the awesome-blender list on GitHub.

## Rules
- Build at real size in metres; check with the N panel. Find a real measurement before you start.
- Bevel or round every edge (bevel modifier, small width, 2 to 3 segments for close-ups). Perfect edges do not exist.
- Add small inconsistencies: slightly uneven angles and thickness, seams, part lines.
- Avoid blocky base forms; add subtle curvature to large flat panels.
- Decide early what is modelled and what is faked with textures (normal map for fine detail, displacement for silhouettes).
- Keep edge flow along the shape's ridges.

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: real scale, bevel.

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye (Claude Doc "Realism and Blender pro study guide").
