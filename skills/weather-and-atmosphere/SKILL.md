---
name: weather-and-atmosphere
description: Rules for fog, distance haze, god rays, smoke and rain in Blender so a scene feels lived in, not clean CG.
---

# Weather and atmosphere

His words: "cleanness is always not the key. Sometimes it's blurry, and sometimes fog, or sometimes smoke... raining... we should be working and learning about them."

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

Free and built in: Principled Volume (fog, haze, god rays), Mantaflow (smoke, see `effects`), particles and geometry-node simulation zones (rain), Dynamic Paint (wetmaps), Sun Position (light angle). Every rain generator found on Dec 18 is paid (Heavy Rain, Baga Rain Generator, RainFlow, Rain Generator), so rain is ours to build.

## Rules: atmosphere
- Weather must be ordinary for the place and time, and in every layer at once: sky, light, ground, subject, lens. Fog with a hard noon sun, or rain on dry ground, reads fake.
- Every outdoor wide shot gets distance haze, even on a clear day: with distance, contrast and saturation drop, colour shifts towards the sky (blue by day, warm at sunrise and sunset) and fine detail fades (aerial perspective).
- Fog in daylight: a closed box object with a volume shader around the scene, never a world volume (a world volume ignores the sun and world light; only for night or dark scenes). Blender manual.
- Scatter for white fog and smoke, absorption for black smoke; anisotropy above 0 makes fog glow when looking towards the sun.
- Keep Cycles volume bounces at 0 unless the look needs multiple scattering; more bounces cost noise and time. EEVEE has no multiple scattering.
- God rays: volume box density from about 0.1, a strong light behind a blocker (window, trees), camera facing the light; raise density only until rays show, never until the frame looks foggy. Volumes need many samples.

## Rules: rain
- Backlight the rain or it won't show: a light behind the rain, just out of frame. Flat contrast and very wide lenses make rain disappear (film rain practice, StudioBinder).
- One rain source and one wind direction. Rain crossing from different directions looks fake. Cover foreground and background.
- No hard direct sun with rain: overcast, dusk or night.
- Drops fall at up to about 10 m/s (NASA), so at our 1/48 s shutter a drop is a streak about 0.2 m long, never a round dot hanging in the air.
- Rain only in a box over what the camera sees; splashes and ripples where it lands.
- Rain means everything is wet: ground, subject, trees dripping. Load `water-and-wet-light` for wet surfaces and puddles.
- After rain, keep the wet ground: film crews wet streets on purpose for contrast and reflections.

## Rules: smoke and dust
- Load `effects` (Mantaflow scale, dissolve and density lessons from the car remake). Light smoke with the same sun as the scene; backlit smoke glows but the background must still show through.

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: haze with depth (contrast and saturation fall with distance), rain visibility (streaks brighter than behind them, one direction), rain streak length against fall speed × shutter time, volume noise.

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye, section "Cinematic realism study (Dec 18)".
