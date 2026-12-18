---
name: animation-timing
description: Rules for believable 3D animation timing in Blender from Lasseter's 12 principles: spacing, anticipation, overlap, arcs, physics.
---

# Animation timing

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

Free tools worth checking first: Rigify (bundled auto-rig), AnimAide (curve and timing helpers), Animation Nodes for procedural motion. Motion we create ourselves; no downloaded animation packs.

## Rules (Lasseter 1987, Pixar)
- Spacing carries weight and mood: the same two poses with 0 in-betweens read as a hit, with 10 as a slow stretch.
- Heavy things take longer to start, stop and change direction.
- The faster the action, the bigger the anticipation before it.
- Squash and stretch keeps volume: scale up on one axis, down on the other two.
- Overlap and follow-through: motion travels down the chain (hips, torso, shoulder, arm, wrist, fingers); start the next action before the last ends; appendages settle later.
- Animate one channel at a time from the root outward; keep separate path and timing curves so fast arcs stay curved.
- Ease in and out, and add holding keys before and after a jump so splines don't overshoot through the floor.
- Stage one idea at a time, readable in silhouette.
- No twins: left and right never match. Secondary action stays smaller than the main action; faces change before or after a big move.
- Physics: never lose momentum after a hit; small speed-ups are forgiven more than slow-downs; hide contact cheats from camera (O'Sullivan 2003).

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: twins, anticipation, momentum.

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye (Claude Doc "Realism and Blender pro study guide").
