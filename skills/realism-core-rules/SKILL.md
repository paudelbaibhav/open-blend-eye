---
name: realism-core-rules
description: Must-do rules for every OpenBlendEye or Blender job, read first before any modelling, lighting, animation or render work.
---

# Realism core rules

These never get skipped. Each one came from a source in `docs/REALISM_GUIDE.md` or from Baibhav's own words.

## How we work (his rules)
1. Add-on first: search for a free generator add-on before making anything; no asset packs, no other people's models; build our own only when nothing free exists.
2. The eyes are Claude's tools: look at a snapshot and score your own work at every step; catch obvious mistakes before he sees them.
3. Explain the plan and get his yes before each stage. Start no fixes, renders or installs he didn't ask for. One thing at a time.
4. Show him only finished work (100% done) or when he asks.
5. Think as a partner: filter his ideas, say when something is wrong or can't be done.
6. Never merge to main in paudelbaibhav/open-blend-eye; work on a side branch and add a BUILD_LOG line per step.

## How a picture becomes real
7. Light and colour first. Natural light and colour drive realism most; texture detail barely matters.
8. Real-world light: HDRI or sun plus sky, one dominant direction, a few very bright sources. No flat even light.
9. Soft shadows matched to the source. Never a hard-edged sun shadow on its own.
10. Real scale in metres, real lenses, no extreme wide angle up close.
11. No perfect edges, surfaces or colours: bevel every edge, vary roughness, add light wear.
12. Base colour well under pure white (about 0.8 max); Principled BSDF used as designed.
13. Film motion: 24 fps, 180-degree shutter (motion blur on, shutter 0.5).
14. Depth-of-field blur matched to the shot's real distance: shallow focus on a close subject is the cinematic look; strong blur on a big wide shot makes a miniature.
15. Grade in AgX or Filmic, never Standard; add grain and lens effects lightly; never ship the raw render.
16. Ordinary content reads as real; strange content costs realism.
17. Keep shape, material and motion at the same level of realism.
18. Motion obeys physics: no lost momentum after a hit, anticipation before fast moves, no twins.
19. Full focus on the main object, everything else secondary (his words: "blurred out background and full focus on the main object"). Each shot is about the subject or about speed, not both ("if it's about car, it should be more about car").
20. Clean isn't real (his words: "cleanness is always not the key"): distance haze in every outdoor wide, and weather, smoke, wet ground and dirt when they fit the place and time, carried through sky, light, ground, subject and lens.
21. Real physics, not just keyframes: wheels turn at ground speed, bodies dip, squat and roll with weight, rain falls as streaks, reflections follow Fresnel.

## Skills to load for each job
- Modelling: `modelling-for-realism`
- Materials: `pbr-materials`
- Lighting: `photoreal-lighting`
- Camera and lens: `camera-and-lens`
- Animation: `animation-timing` (and `animation-styles` to pick a look)
- Effects: `effects`
- Fog, haze, god rays, rain: `weather-and-atmosphere`
- Wet ground, water, reflections, caustics, sun glare: `water-and-wet-light`
- Cars and vehicles: `car-realism`
- Compositing and grade: `compositing-and-grade`
- Editing: `film-editing`
