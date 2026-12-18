---
name: animation-styles
description: How to pick and keep one animation style (photoreal, stylised 3D, anime, anime look in 3D, comic-book 3D) and what each style's timing, look and effects are.
---

# Animation styles

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.


## Rule
Pick one style per film and keep every choice inside it. Mixing choices from two styles makes a shot look wrong.

| Style | Timing | Look | Effects |
| --- | --- | --- | --- |
| Photoreal | Every frame, smooth, 180-degree motion blur | Physical light and materials, film grade, grain | Simulated smoke, fluids, debris |
| Stylised 3D feature | Smooth splines, big anticipation, squash and stretch | Appealing shapes, one realistic anchor element | Simplified but plausible |
| Anime (2D) | Twos by default, ones for fast action and pans, threes or fours for heavy things, hold the key pose on impact | Flat colour, cel shadows, line art | Effects on their own frame rate |
| Anime look in 3D (Guilty Gear Xrd) | No interpolation, every frame posed, scale for squash | Step cel shading with a per-character light, hand-edited normals, inverted-hull outlines | No physics simulation |
| Comic-book 3D (Spider-Verse) | Mostly twos, some ones and threes | 3D ink lines, hatching, halftone dots, colour offset instead of depth blur | Hand-drawn effects, motion lines instead of motion blur |

Stylised studios choose "expressiveness over accuracy": they break perfect perspective on purpose. Photoreal keeps every physical rule and adds only camera imperfections.

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Check: realism level match (shape, material and motion at the same level).

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye (Claude Doc "Realism and Blender pro study guide").
