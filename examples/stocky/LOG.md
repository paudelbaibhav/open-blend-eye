# The stocky man from a generated sheet: how the run went

The second person through the human template and recipe, and the first from a sheet an image
model drew (`REFERENCE.md`, `docs/CHARACTER_SHEET_GUIDE.md`). He is built as a bare base body.
Times are wall clock on a 4-core CPU with no GPU, Dec 12, 2026 (UTC).

## The time against the estimate

The first human's write-up estimated a second person at about 20 minutes of machine time plus
about 75 marked points.

| | Estimate | This run |
|---|---|---|
| Marked points | about 75 (14 views) | 48 (8 views) |
| Machine time, views to final gate | about 20 min | 10.1 min (604 s, three check runs); 7.5 min with the gate's new skip (lesson 33) |
| Rebuild and gate only (`--from build`) | 9-14 min | 5.5 min (331 s) |
| Template work for a new kind of input | none expected | about 45 min, once: an orthographic sheet and a bare body (lessons 21-33) |

Machine time per step: the 360 eye 17 s, the strict carve and depth spots 56 s, the fine carves
36 s, the build 23 s, each check run about 2.7 min (rendering 8 views and the sheets).

From the sheet arriving (06:42) to the final gate (07:39) took 57 minutes, nearly all of it new
template work that the third person won't need: cutting and marking about 10 minutes, the eye
and fit steps with the orthographic fixes about 10, the bare-body pieces and their fix rounds
about 30, the full recipe run 10, a last targeted round and the final gate 6.

## The eye and the guide

| Solve (orthographic, 400 mm lens, cameras level) | Turns (degrees) | Flagged views | Mean | Worst |
|---|---|---|---|---|
| no turn hold | 0, 33, 77, 115, 194, 217, 254, 306 | turn_01, turn_04 | 81.2% | 67.8% |
| turns held within 8° | about the same | turn_01, turn_04 | | |
| turns held within 1° | | turn_04 | 84.7% | |
| turns held within 3° (kept) | 0, 47, 92, 128, 167, 231, 267, 320 | none | 87.3% | 82.2% |

The camera tune-up then pulled the camera distances 1-2% apart and dropped the strict carve to
74.3%; without it the strict carve matches 91.9% (worst 85.9%). That is the bar for the model.

## The rounds

Each round is a gray look (`models/look_human.py`: front, side, back, three-quarter, head, foot)
or a quick outline check (`check_human.py --quick`).

| Round | What changed | What it showed |
|---|---|---|
| 1 | first build, `outfit` "bare", defaults otherwise | 90.1% outline (worst 83.9%); flat vest-like sides and square shoulders, a lid between the thighs, a collar ridge, no beard, long finger-like toes |
| 2 | `torso_half` 0.30, `shoulder_x` 0.19, `arm_cap` 0.10, `torso_from` 0.02, `neck_below_chin` 0, a beard layer | rounder torso, lid gone; a square plate on the upper chest and back, a wall round the forehead |
| 3 | `crown_dome` 0, shorter toes, the leg ending inside a taller foot | forehead wall gone; the plate still there |
| 4 | `neck_len` 0.05 | plate smaller, not gone: it was the head part's 16 cm ray cap cutting a disc out of his shoulder slope |
| 5 | `neck_r`: below the chin the head part is a neck column | the torso's flat top now showed as a shelf round the neck |
| 6 | the torso's top closes onto the neck as a shallow cone (`trap_slope` 3.5) | shoulders slope into the neck |
| 7 | the recipe end to end from the views | 90.4% (worst 84.2%); hands 21 and 26 with red edges: forearms and hands thinner than the drawings |
| 8 | bare arms grow 8 mm, tapered at the wrist; stockier hands | 90.3% (worst 84.3%); right hand 26 to 34, left 21 to 22 |

A softer face mask for the forehead was tried and changed nothing, so it was taken out again.

## The final gate

- Outline match over the 8 views: 90.3%, worst 84.3% (turn_01); the guide itself 91.9% / 85.9%.
  Per view: 93.7, 84.3, 92.9, 90.8, 90.4, 85.8, 92.4, 92.2.
- Blender: one skin of 2.8 million triangles, 1.653 m tall, soles on the ground, no problems.
- Deep Detail (pass 70): face 44, ears 47 and 45, hands 22 and 34, feet 31 and 35. The gate tried
  half of the check's move for the right ear; it scored lower and was undone.
- Inside eye: every region reads 1.3-2.8 cm too far out in depth, the legs included, which eight
  outlines pin closely. As on the first human (lesson 12) its depth reads too deep on this set,
  so the outlines and shading count for more here.

## Where it still falls short

- **The head is blocky.** Eight level views carve the skull close to an octagon, and the face's
  carving (made for a face under a cap's brim) leaves a band across the forehead and a step where
  the beard starts. The nose reads big.
- **The briefs read like shorts.** The waistband and leg hems are ridges on the body; the leg hems
  sit where shorts would end.
- **Seams where parts meet.** A crease where each arm meets the shoulder, a notch in front of the
  neck, a faint crease at each ankle.
- **Hands and feet.** Small in the drawings (the whole man is 557 px), so their detail can't be
  matched; the left hand scores 22.

## Run it

```
python examples/stocky/split_sheet.py SHEET.png VIEWS_DIR
python models/make_human.py --photos VIEWS_DIR --out examples/stocky --height 1.65 --step 45 --ortho --az-sigma 3
OBE_ORTHO=1 OBE_HUMAN=examples/stocky OBE_HUMAN_PHOTOS=VIEWS_DIR OBE_HEIGHT_M=1.65 python examples/stocky/pictures.py
```
