---
name: pbr-materials
description: Rules for physically based materials in Blender (Principled BSDF) that look real: albedo, roughness, wear, texture scale.
---

# PBR materials

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

Free tools worth checking first: Node Wrangler (bundled), UcuPaint and Layer Painter (layered, procedural materials), Principled-Baker. Prefer procedural node setups we build over downloaded texture packs.

## Rules
- One Principled BSDF per surface, used as designed: few parameters, 0 to 1, every combination plausible (Disney principled shading, 2012).
- Base colour well below pure white (about 0.8 brightness max) and not fully saturated.
- Roughness is never one flat number: drive it with a noise or grunge texture.
- Add restrained wear: dust in crevices, smudges, scuffs, edge wear. Subtle, not rugged.
- Make printed labels slightly soft. Check texture scale against a real reference.
- Image textures that hold data (roughness, normal, height) use Non-Color; colour textures use sRGB.
- Transparent things: colour in transmission, enough light bounces for every glass layer.

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: albedo, roughness variation, light skew (gloss only reads under real light).

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye (Claude Doc "Realism and Blender pro study guide").
