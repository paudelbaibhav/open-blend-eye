---
name: car-realism
description: Rules for a car that reads as real in a Blender film: modelling with doors and panel gaps, clear-coat paint, glass, rig and physics, and car shots.
---

# Car realism

His feedback on the car drift remake: the car was "too basic" with "no doors", "actual physics should be used", and "if it's about car, it should be more about car, and if it's about speed, then it should be more about speed."

## Before you build anything: add-on first
Baibhav's core rule: "use plugin, every time before making anything else." Search for a free add-on or extension that *generates* what you need (a generator, not an asset pack, not other people's models). Use it if found, upgrade it as our own if needed, write our own only when nothing free exists, and say which. No installs, renders or film changes unless he asks.

No free generator makes a detailed car body, so the body is modelled from blueprints with built-in tools plus Bool Tool and LoopTools. Car rig: Rigacar (free, GPL-3.0, github.com/digicreatures/rigacar) gives automatic wheel spin and baking but was last updated for Blender 3.1, so test it on our 5.3.1 before relying on it; RBC's free tier (GPL, Blender 4.0 to 5.2, one rig, car type) is the physics-based fallback; Blender's own rigid body constraints (hinge, motor, generic spring) build our own. Paid car rigs and car-paint shaders are ruled out.

## Rules: the car itself
- Real blueprints, real size in metres. Block out from simple shapes (wheel wells first), then detail.
- Separate objects from the start for every moving part: doors, bonnet, boot, wheels, steering wheel, wipers.
- Thin dark panel gaps with rounded edges between panels; door handles, mirrors, lights with inner parts, grille, badge.
- Glass with real thickness, a black ceramic border, slight tint, and an interior behind it (seats, steering wheel, dashboard).
- Tyres with sidewall bulge and tread; brake discs and callipers behind the spokes.
- Creases with a pair of supporting edge loops; clean holes; check with smooth preview.
- Check the body under a striped environment or long light tubes before colour: bad curves show at once.

## Rules: materials
- Car paint is a coloured base under a clear coat: Principled BSDF Coat on (weight 1, coat roughness about 0.03, coat IOR 1.5 as starting values to tune with the eye), base roughness 0.3 to 0.5, metallic flakes as fine noise in the base normal only.
- Restrained dirt: dust low on the sills and wheels, brake dust on rims, water spots after rain. A showroom-clean car in a drift film reads fake.
- Load `pbr-materials` and `water-and-wet-light` for rubber, chrome, glass and wet paint.

## Rules: physics
- Wheel spin matches ground speed: revolutions per second = speed ÷ (π × tyre diameter). A 0.65 m tyre at 100 km/h turns 204 degrees per frame at 24 fps, so spokes smear with motion blur on. No skating wheels.
- Weight transfer: braking dips the nose and lifts the rear, accelerating squats the rear, corners roll the body outward. Load moved = mass × deceleration × centre-of-gravity height ÷ wheelbase.
- Suspension follows the road: wheels rise over bumps, the body lags behind.
- Use a rig that works this out from the car's path for driving; rigid bodies only for bumps and crashes.

## Rules: shots
- Load `camera-and-lens` (cinematic focus, subject or speed). Design shots: long lens, shallow focus, details (badge, light, wheel, mirror, handle, exhaust). Speed shots: camera travels with the car, motion blur on, low near the road.

## Real parts on a lofted body (step 60)
- Keep the lofted shell as the design, then cut it: a seam is two plane bisects 4 to 5 mm apart with the strip removed. Booleans with thin cutter walls left stray faces; face-by-face cuts gave stair-stepped edges.
- A 4.5 mm gap is invisible from across the road on its own. Give every panel a rolled edge that falls into shadow over its last centimetre (bump plus darkening from the distance to the open edge), dark jambs behind, and a handle on each door.
- Windows read through their frame and pillars, not the glass: a B pillar between door and quarter glass, a bright or black surround, 4 mm glass with a black frit border, and a cabin behind it. Make openings see-through by the smooth glass field, not by deleting faces.
- Lamps: press the region in as a housing and lay a thick lens over it whose outline comes from the field.
- Check with `car_look --parts` (door shut lines and B pillars readable from 3/4 and side) and close views `door`, `door_rear`, `lamp`, `cabin`.
- Rigacar is in `addons/obe_rigacar` (ported to 5.3.1). It expects the car facing -Y with objects named Body, Wheel.Ft.L and so on; bake wheel spin with `anim.car_wheels_rotation_bake(frame_start, frame_end)`.

## Check with the eyes
The eyes are your tools, not workers. After each change take a quick low-resolution snapshot, look at it yourself, run the matching OpenBlendEye checks, and fix obvious mistakes before he sees anything. One full render only at the end of a stage.

Checks: real scale, bevel, car paint has a coat layer and varied roughness, wheel slip (spin against ground speed each frame), body motion (pitch on braking and accelerating, roll in corners), doors and moving parts are separate objects.

Full guide with sources: `docs/REALISM_GUIDE.md` in open-blend-eye, section "Cinematic realism study (Dec 18)".
