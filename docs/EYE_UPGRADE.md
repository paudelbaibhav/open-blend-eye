# Eye upgrade: what we learned from other open-source eyes

December 2026. Other people have built ways for an AI to see and check a Blender scene. We read
their code (not only their READMEs), compared it with ours, and brought in the ideas that make our
eye better while staying light: plain Blender and Python, numpy, Pillow, SciPy. No ML models, no
downloads, nothing to install beyond what the eye already used.

## The projects we read

| Project | License | What it does | What we took |
|---|---|---|---|
| [blender-ai-mcp](https://github.com/PatrykIti/blender-ai-mcp) (Patryk Ciechanski) | Apache-2.0 | MCP tools for an AI in Blender: reference silhouette compare with action hints, camera view diagnostics (coverage, centring, visible / partly / hidden by ray tests), spatial relation verdicts, measure and assert tools | The idea of **outline hints** (turn an outline difference into "where and how much") and of **shot diagnostics** from ray tests |
| [BlenderLens](https://github.com/pzalutski-pixel/blenderlens-mcp) (pzalutski-pixel) | Apache-2.0 | An asset checker: broken geometry, unapplied scale, misplaced origin, UVs and textures, preview sheets | The idea of a **model health** check |
| [blender-mcp](https://github.com/ahujasid/blender-mcp) (Siddharth Ahuja) | MIT up to v2.3.4, GPL-3 from 2.4.0 | The best-known Blender MCP: viewport screenshot, a compact world-state snapshot for before/after, pick an object by clicking | The idea of a **scene snapshot and diff** (read in the MIT version; no code copied) |
| [VIGA](https://github.com/Fugtemypt123/VIGA) | MIT | Generator and verifier agents with memory; a camera investigator that orbits, zooms and isolates objects | Nothing new: our 360 eye, inside eye and Deep Detail Check already cover the investigator |
| [BlenderGym](https://github.com/richard-guyunqi/BlenderGym-Open) | not stated | A benchmark; scores with photometric loss and CLIP | Nothing: CLIP is an ML model |
| [sandraschi/blender-mcp](https://github.com/sandraschi/blender-mcp) | MIT | A "vision refine" bundle: screenshot, a few angles, a scene summary, a prompt | Nothing: our eye already measures more |
| LL3M | its own terms | Multi-agent Blender code writing | Not read: its license says that reading it accepts its terms |
| BlenderAlchemy | — | Vision-language edits of materials and lighting | Not read: the code isn't public |

Every new file is our own code, written fresh. The credits above are for ideas.

## What we built

| Piece | File | What it tells you | Tested by |
|---|---|---|---|
| Outline hints | `openblendeye/outline_hints.py` | Where, in cm, a model's outline differs from the photo: "rows 3-22% down: the model falls 3.8 cm short of the photo on the image's left", ranked biggest first, with a numbered picture | `tests/test_outline_hints.py`: four planted faults found to the millimetre (12.0, 10.0, 6.0, 5.0 cm), nothing else flagged |
| Model health | `openblendeye/health.py` | Holes, flipped patches, inside-out pieces, edges shared by 3+ faces, loose and doubled points, crumbs, unapplied or mirrored scale, far origins | `tests/test_health.py`: ten cubes and one sheet, each fault found with its exact count |
| Shot check | `openblendeye/shot.py` | For every shot of an animation (it follows the camera cuts from the markers): how much of each character is on screen, cut off and at which edge, hidden and by what, and how tall it is in the frame | `tests/test_shot.py`: half-cut cube 50.2% cut at the right, a cube behind a wall 100% hidden by the wall, a far cube small, the camera cut found |
| Scene diff | `openblendeye/scene_diff.py` | What changed between two saved files: objects added or removed, moves, points moved and where, bones, animation curves | `tests/test_scene_diff.py`: six planted changes found, nothing else |
| One look | `openblendeye/look.py` | One command runs the contents, model health and the shot check on a file and writes one report | the dragon fight file |

```
python -m openblendeye.look --blend fight.blend --pictures          # contents, health, shots
python -m openblendeye.health --blend model.blend
python -m openblendeye.shot --blend fight.blend --step 4 --pictures
python -m openblendeye.scene_diff --before old.blend --after new.blend
python models/hint_views.py --model human|stocky|fire|storm         # outline hints on a finished model
```

## Where ours goes further than the ideas we borrowed

- **Outline hints in real sizes.** blender-ai-mcp shrinks both outlines into a box before comparing,
  so a model 10% too big scores 99.9% there; ours keeps the true size and says it is too big on
  every side (76.1% overlap, six sides out). Hints come in cm or m, by rows of the figure, with
  gaps and holes (an arm joined to the body, a gap between the legs) as their own kind.
- **Shots over a whole sequence.** It follows the cut from camera to camera along the timeline,
  samples the posed, skinned body (not its box) and names the edge that cuts and the object that hides.
- **Health counts that can be trusted.** Each check is tested against a planted fault with a known
  count; an open sheet like ground or sky is said to be fine only if it is meant to be open.
- **Diff that sees reshaped meshes.** When a mesh was rebuilt with a new point count, it still says
  how much of the new surface moved and where, by matching each new point to the nearest old one.

## Before and after on our own models

**Outline check, before:** one number per view. **After:** the same number (it matches each gate)
plus ranked hints in cm.

| Model | Views | Overlap (same as its gate) | Hints | Biggest hint |
|---|---|---|---|---|
| Gray human | 14 | 92.5% | 82 | turn_10: back of the head and cap 3.8 cm short of the photo |
| Stocky man | 8 | 90.3% | 39 | turn_01: lower legs 4.2 cm short on the image's left |
| Fire dragon | 7 used + 1 check | 71.1% over the 7 used (71.0% at its gate) | 133 | turn_02: wing edge 47.5 cm short; the wing fills a gap the photo shows between the wing and the neck, 53.5 cm wide |
| Storm dragon | 6 used + 2 check | 74.6% over the 6 used (75.2% at its gate, which leaves out the whiskers) | 165 | turn_03: the body sticks out 40.3 cm past the photo |

**Model health, new:**

| File | Result |
|---|---|
| Gray human, stocky man | the body is closed and healthy; the stocky body has 38 doubled points; each eye's origin is 1.5 to 1.6 m from the eye (rotating an eye would swing it) |
| Gray fire dragon, gray storm dragon (the modelled files) | healthy: one closed skin each |
| Fire rig (after the wing and mouth fixes) | 30 flipped edges near the left shoulder, 1 inside-out piece on the right side behind the shoulder (likely part of the rebuilt wing), 1 edge shared by 3 faces and 35 loose points near the mouth, 204 doubled points |
| Storm rig | closed; 318 doubled points |
| Dragon fight file | the same fire rig faults; the peak and the clouds are open sheets, which is how they are built |

**Shot check on the 14 s dragon fight, new (every 4th frame, 33 s):** 19 shots. It confirms in
numbers what the step 23 notes said by eye, and finds more:

- The last shot (frames 297 to 336): the storm dragon starts on screen and then slides out of frame
  on the left, 94% cut off by the end. The notes called it small; it actually leaves the frame.
- Shot 1: the storm dragon is cut off at the left in frames 1 to 25 and off screen from 29; the fire
  dragon is 15 to 17% of the frame's height.
- In 8 of the 12 flurry shots (frames 193 to 288) the storm dragon is cut off by the frame edge, 13% to 66% of it.
- The fire tail swing (frame 248) hides 83% of the storm dragon behind the fire dragon.

**Scene diff, new:** the fire rig before and after the wing and mouth fixes: the mesh was rebuilt
(360,576 to 226,441 points) and 4.5% of the new surface moved more than 2 mm, at most 19.6 cm, spread
along the body. The storm rig: 0.6% moved, at most 25.1 cm, nearly all in the front 1.6 m, around
the head, where the mouth was cut. No bones or keys changed in either.

## Skipped, and why

- CLIP, vision-model scoring and SAM 3D: big ML models, against the "keep it light" rule.
- LL3M: its license makes reading the code an acceptance of its terms, so we didn't read it.
- BlenderAlchemy: no public code.
- A click-to-pick tool and an orbiting investigator: the 360 eye, the inside eye's `model_at` and the
  Deep Detail Check already do this.
- An API lookup tool (blender-mcp): useful but not part of seeing; a later pick if needed.
- Asset generators and downloads: not part of an eye.

## Limits

- Outline hints work best on figure-like outlines. On a winged creature one side's run can cover the
  wing and the tail together (fire turn_02 hint 1 spans rows 3 to 87%); the picture's numbered
  markers show where.
- The shot check samples about 1,500 points and 250 rays per character per frame, so shares are good
  to about 1 to 2%.
- Health finds faults; it doesn't fix them. The fire rig's faults are left for the dragon work.
