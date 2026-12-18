---
name: photoreal-lighting
description: Rules for lighting a Blender scene so it reads as a photograph: HDRI or sun plus sky, dominant direction, soft shadows, colour temperature.
---

# Photoreal lighting

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

Free tools worth checking first: Sun Position (free extension, places the sun by time and place or from the HDRI), HDRI Sun Aligner, Gaffer (light manager). HDRIs we make or fetch from free CC0 sources; no paid packs.

## Rules
- Light with the real world: an HDRI, or a sun plus Sky Texture. People read gloss only under real-world-like light: one dominant direction and a few very bright sources (Fleming 2003).
- No flat, even studio light for exteriors. Let Cycles do the bounce light instead of fake fills.
- Shadows soft enough for the source: a 1-degree hard shadow was rated least real (2024 Cycles study). Raise the sun's angle or light size.
- Match sun colour and shadow sharpness to the time of day: sharp shadows plus white light means noon; golden hour is low, warm and long.
- For subjects use key, fill and rim on purpose, and leave some areas underlit so the frame has contrast.
- Set exposure so highlights roll off in AgX; never clip the sky by accident.

## Learned on the car remake (Dec 18)
- Find the sun with a sweep before a full render: 3 frames at 480 px and 10 samples for each (azimuth, height, strength) pair. A sun behind the camera at 10 degrees looked flat and overcast; a low side-back sun at 285 degrees and 15 degrees gave long shadows and warm rim light.
- Get the sun height from a real place and time (Sun Position add-on, then check it by hand with the NOAA formula: the add-on's time box can read oddly). Stelvio Pass, Sep 20, 15 degrees is about 5:48 PM local time.
- Re-meter every shot after moving the sun: one exposure per camera, keyed constant (chase -0.6, turn-in -0.4, inside track +0.6), matched by the longest shot-name key so "exit_chase" never takes "chase".

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: shadow softness, light skew, scene setup (view transform).

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye (Claude Doc "Realism and Blender pro study guide").
