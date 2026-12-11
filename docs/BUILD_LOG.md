# OpenBlendEye build log

This is the whole build written up in one place: what each part of the eye does, and every step
we took to get here, in order. It is updated after each new step.

OpenBlendEye gives Claude eyes in Blender. Claude builds a scene with Python (bpy), and the eye
renders it, measures it and checks it, so mistakes are found from pictures and numbers instead
of guessed. Everything here runs on a plain CPU with no GPU: Blender 5.3.1 as a Python module
(`pip install bpy==5.3.1`, Python 3.13), with numpy and Pillow. On Linux without a desktop it
also needs Mesa's software OpenGL (see the README).

All work is on the branch `claude/project-thread-hwt7vy`.

---

# Part 1: Features

## 1. Layout views with a grid (the empty canvas eye)

**What it does:** for one frame it renders four quick gray previews: front, side and top
(orthographic, so one grid cell is a known number of metres) and the scene's own camera (with a
pixel grid). Every picture gets a numbered grid like a map, columns A, B, C and rows 1, 2, 3,
with world coordinates on the edges. It also writes `layout.json` (every camera, every object's
box and the grid cells it covers, and what was measured from the pixels) and a short
`report.txt`. With several frames, all frames share the same cameras and grid.

**Run it:**

```bash
python -m openblendeye.layout --blend myscene.blend --frame 1 --out out
python -m openblendeye.layout --test-cube --out out
python tests/test_cube.py
```

**Outputs:** `out/views/<frame>/{front,side,top,camera}.png`, a `_mask.png` per view,
`layout.json`, `report.txt`.

**Limits:** gray Workbench only, no materials; a measurement is only as fine as one pixel
(about 8 mm in the cube test at the default size).

## 2. Before and after (compare)

**What it does:** compares two frames from the same run. For each view it draws a difference
picture (red only before, green only after, gray both, an arrow from the old centre to the new)
and measures the move in metres and the turn in degrees from the pixels, with the same numbers
from the scene as a check.

**Run it:**

```bash
python -m openblendeye.layout --blend myscene.blend --frame 1 24 --out out
python -m openblendeye.compare out/views/0001 out/views/0024 --out out/diff/0001_0024
python tests/test_moving_box.py
```

**Outputs:** a difference picture per view, `diff.json`, `diff_report.txt`.

**Limits:** a square shape can't show turns that are 90 degrees apart; it measures the whole
outline, not single parts.

## 3. Contact and collision (collide), with the edge-crossing fix

**What it does:** checks every pair of mesh objects on every frame and calls each pair
**apart**, **touching** or **poke-through**, with how deep and where. Three steps: a quick box
check skips pairs that are far apart; a face check tests points of one object inside the other;
an edge check casts every edge of one object against the other's faces. The edge check is the
fix for a blind spot: two thin bars crossing in an X have no corner inside each other, so the
point check alone read 0 mm. For the worst frame it draws front, top and camera views with the
overlap volume in red.

**Run it:**

```bash
python -m openblendeye.collide --blend myscene.blend --frames 1 24 --out out
python tests/test_collision.py
python tests/test_edge_cross.py
```

**Outputs:** `out/collide/collide_report.txt`, `collide.json`, `out/collide/<frame>/{front,top,camera}.png`.

**Limits:** default tolerance 1 mm (the models use finer); objects made of many overlapping
pieces are tested piece by piece; it checks meshes, not curves or volumes.

## 4. Motion (speed, pops, foot sliding)

**What it does:** records every bone's head and tail on every frame, and finds each bone's speed,
**pops** (a frame where a point jumps off its own smooth path) and **foot sliding** (a planted
foot moving sideways). It draws a speed graph with planted frames gray, sliding orange and pops red.

**Run it:**

```bash
python -m openblendeye.motion --blend myscene.blend --frames 1 60 --out out
python tests/test_motion.py
```

**Outputs:** `out/motion/motion_report.txt`, `motion.json`, `speed_graph.png`.

**Limits:** feet are found by bone name (foot, toe, heel, ball) unless you list them; thresholds
are 1 cm for a pop and 2 mm a frame for sliding by default.

## 5. Model checks (chair and bicycle)

**What it does:** shared checks in `openblendeye/checks.py` used by each model's check script:
parts that must touch (joints), all parts joined into one piece, parts on the floor, left and
right mirroring, minimum gaps between parts, sizes against real targets, and for wheels a fit to
a plane and a circle (so a tilted, off-centre, out of round or untrue wheel is flagged). Each
model's checker lists every problem and exits with an error when anything is flagged.

**Run it:**

```bash
python models/check_chair.py --out out/chair
python models/check_bicycle.py --out out/bicycle
python tests/test_chair.py        # planted mistakes must be caught
```

**Outputs:** `checks.txt` (the short list), `checks.json`, plus the layout and collide outputs.

**Limits:** the targets are written into each check script by hand.

## 6. Photo reference loop (picture to 3D model)

**What it does:** lets the builder keep looking at a real photo while making the model, instead
of working from a written description. Each round it cuts the subject out of the photo, splits
it into colour groups, matches a Blender camera to the photo (searching direction, distance,
roll, framing, and optionally model knobs such as a petal's curl), renders the gray model from
that camera, and writes the photo, the gray model and an overlap side by side (green both, red
photo only, blue model only) with a score. It can also lift points traced on the photo into 3D,
fit small parts to landmark points marked on the photo, and leave out parts the photo can't show.
The builder looks at the side by side every round, notes what differs, and changes the model.

**Run it:** see `openblendeye/photo_ref.py`, and the lily for a full example:

```bash
python models/check_lily.py --out out/lily [--fit]
python tests/test_photo_ref.py
```

**Outputs:** per round `gray.png`, `overlap.png`, `overlap_<group>.png`, `side_by_side.png`,
`match.json` (scores, camera).

**Limits:** one photo, so depth comes from knowledge of the subject and parts placed by hand; the
outline score can't see shapes inside the outline or hidden parts; small parts need landmarks;
the cut-out uses simple colour rules (no scipy or OpenCV).

---

# Part 2: Steps, in order

## Step 1: the cube (empty canvas eye)

**Goal:** prove the eye can see and measure: render gridded views of a known cube and read its
size and place back from the pixels.

**What happened:** a 1.37 m cube at (2.11, -0.93, 0.685). Every edge read within one pixel
(about 8 mm) and the grid cells read from the pictures matched the scene. Four previews in about
1 second on the CPU, under 2 seconds with Blender loading.

**Commit:** 42429b6. **Images:** `examples/cube/views/0001/`.

## Step 2: the moving box

**Goal:** see whether something moved, and by how much.

**What happened:** the cube was keyframed to a new place and turned 30 degrees. The compare
measured X -2.949 m (true -2.950), Y +2.200 m, Z +0.500 m and a 30.0 degree turn, all within one
pixel and one degree, in about 1.5 seconds.

**Commit:** 6ccab4f. **Images:** `examples/moving_box/diff/0001_0024/`.

## Step 3: collision

**Goal:** tell apart things that are apart, touching or poking through.

**What happened:** a box sliding into a wall was caught poking through on frames 13 to 24, every
depth within 1 mm (0.300 m on frame 24, overlap 0.300 m³), a face-to-face pair called touching,
no false alarms on the other 12 pairs.

**Commits:** 0eca87c, 6dbca63 (tidy). **Images:** `examples/collision/collide/`.

## Step 4: motion

**Goal:** catch animation mistakes: pops and foot sliding.

**What happened:** a test rig with a sliding foot, a waving hand with an 8 cm pop and a clean
head. The eye flagged the slide on frames 30 to 34 (5.0 cm) and the pop on frame 45 (8.0 cm),
matched every speed to within 0.01 mm/s, no false alarms, 0.05 s for 60 frames.

**Commit:** 76a10fd. **Images:** `examples/motion/motion/speed_graph.png`.

## Step 5: the edge-crossing fix

**Goal:** close a blind spot in the collision check: two thin bars
crossing in an X, with no corner inside the other.

**What happened:** before the fix the check read the X as 0 mm. After adding the edge check it
found 20.0 mm deep (overlap 5.33 cm³, true 5.33), called a near miss apart at 4.70 mm and a
touching pair touching, in about 1 ms for 15 pairs.

**Commit:** 7335021. **Images:** `examples/edge_cross/collide/`.

## Step 6: the wooden chair

**Goal:** the first real model, built from 17 parts to real sizes (seat 45 cm high, 44 x 42 cm,
88 cm tall) and corrected by the eye until clean.

**Rounds:**

1. Both back posts poked 12.5 mm into the seat (a plain rectangle seat). Fixed by notching the
   seat around the posts. The eye also found a mistake of its own (a ray crossing a triangle
   seam counted twice), fixed in `collide.py`.
2. The seat's rounded inside corners pushed 0.6 mm into a post. Fixed by rounding only the
   outside edges.
3. Clean: one piece, legs on the floor, mirrored, 44.1 x 42.0 x 88.1 cm.

**Commit:** 8391cb0. **Images:** `/mnt/project-files/open-blend-eye/chair/` (chair_preview.png,
chair_before_after.png, chair_layout_front.png), and `examples/chair/`. Full log:
`examples/chair/LOG.md`.

## Step 7: the bicycle

**Goal:** a much harder gray model, 28 parts with real road bike sizes, including a chain that
closes exactly, laced spokes and wheels that must be round and true.

**Rounds:**

1. 15 problems: tyres built inside out (sitting inside the rims, wheel 632 mm instead of 676),
   three tube ends poking into the headset, bottom bracket and front hub, a leftover disk
   breaking the frame's symmetry, a bar 0.7 mm too wide. The eye fixed four mistakes of its own
   (overlapping chain pieces, too fine roundness slices, axes read from box centres, a seatpost
   with too few rings).
2. 5 problems: the tyre profile crossing itself, the front tyre 2.6 mm from the fork crown and
   the rear 2.3 mm from the chainstays (both need 4).
3. Clean: wheelbase 999.3 mm, head 73.0 degrees, seat 73.5, trail 56.3 mm, wheels round and true
   within 0.01 mm, chain closing at 96 links.

**Commit:** dd4a8ad. **Images:** `/mnt/project-files/open-blend-eye/bicycle/` (bicycle_preview.png,
bicycle_before_after.png, bicycle_layout_front.png), and `examples/bicycle/`. Full log:
`examples/bicycle/LOG.md`.

## Step 8: the photo reference loop

**Goal:** stop modelling from imagination. Build a model from a real photo, and keep looking at
the photo during the build instead of working from a text description of it. Made a reusable
part of the eye (feature 6 above).

**What happened:** built `openblendeye/photo_ref.py` and used it on the lily (step 9). Its test
(`tests/test_photo_ref.py`) renders a known scene from a known camera, starts from a wrong
camera and must get back over 95% overlap: it got from 51% to 96.9%, within 1 degree and 2% of
the true camera. Its first run caught a real bug: the camera's framing shift was drawn the wrong
way round, so the gray render sat off to one side of the photo. Fixed; the lily's scores did not
change. With the camera right, the lily's stem ran off the left edge of the frame and the layout
report's grid naming hung on a column left of A; that is fixed too.

**Commit:** see step 9 (same commit).

## Step 9: the lily from a real photo

**Goal:** model a Citronella lily from a photo (Derek Ramsey / Chanticleer Garden, CC BY-SA 3.0),
gray, with curled and wavy tepals, hanging stamens, pistil, stem, bud and leaf, matched to the
photo and checked like the other models.

**Rounds:**

1. 62% outline match: tepals too narrow, stamens bunched together.
2. 71%: tepals fitted; the photo showed stalks, a bud and a leaf the model lacked, so they were
   traced on the photo and lifted into 3D.
3. 80%, 17 problems: filaments poking into tepal bases, tepals cutting into each other, a loose
   bud, filaments 73 mm and pistil 85 mm (too long for a real lily, because the droop was added
   on top of the length). Filaments now bend at a fixed length.
4. 81%, 8 problems: two stamens crossing, anthers matching the photo only 15%. Anther centres
   and the stigma were marked on the photo as landmarks and the stamens fitted to them.
5. 2 problems: stamens now fan and hang like the photo. Tepal 4 and 5 still cut in by 0.22 mm.
6. to 8. Twisted tepal tips and a longer bud from the photo; the twist made tepals cut into each
   other (up to 0.69 mm), fixed by limiting the twist, spacing the whorls and a penalty in the fit.
9. Clean, 81% outline match (flower head 82%, stalks 61%, anthers 37%), anthers within 8 pixels
   of the photo and the stigma within 0. Tepals 63 to 81 mm long, 112 mm across, filaments 65 mm,
   anthers 17 mm, pistil 70 mm, bud 70 mm.

**Commit:** this step's commit on `claude/project-thread-hwt7vy` (see `git log`).
**Images:** `/mnt/project-files/open-blend-eye/flower/` (lily_preview.png, lily_side_by_side.png,
lily_before_after.png, lily_reference.png), and `examples/lily/`. Full log: `examples/lily/LOG.md`.
