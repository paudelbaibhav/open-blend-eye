# OpenBlendEye

Giving Claude eyes in Blender: tools that let Claude build, see and correct Blender scenes through bpy.

**New here? Read [START_HERE.md](START_HERE.md) first.** It says which branch holds the latest work, the working rules and where everything lives.

See [DESIGN.md](DESIGN.md) for the design plan.

## The empty canvas eye (first piece)

For one frame it renders four cheap Workbench previews, flat grey and low resolution, that run on a plain CPU with no GPU:

- **front, side and top**: orthographic cameras whose edges sit on grid lines, so one cell is a known number of metres;
- **camera**: the scene's shot camera with a pixel grid.

Every image gets a numbered grid like a map (columns A, B, C left to right, rows 1, 2, 3 top to bottom) with the world coordinates on the edges. Next to the images it writes:

- `layout.json`: each camera's position, rotation, scale, units per pixel, grid spacing and where cell A1 sits, plus each object's box and the cells it covers, and what was measured from the pixels;
- `report.txt`: the same numbers as short text.

Output goes to `<out>/views/<frame>/{front,side,top,camera}.png`, `layout.json` and `report.txt`, plus a small `<view>_mask.png` per view (white where something is drawn) used for comparing. When you pass several frames, every frame uses the same cameras and grid.

### Run it

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
# Linux without a desktop also needs Mesa's software OpenGL:
sudo apt-get install -y libegl1 libegl-mesa0 libgl1-mesa-dri libxkbcommon0 libsm6 libxi6 libxxf86vm1

python -m openblendeye.layout --blend myscene.blend --frame 1 --out out
python -m openblendeye.layout --test-cube --out out      # built-in test scene
python -m openblendeye.layout --blend myscene.blend --frame 1 24 --out out   # two frames, same grid
```

Inside a normal Blender install it also runs as `blender -b myscene.blend -P openblendeye/layout.py -- --out out`.

Options: `--size` (pixels of each orthographic view, default 480), `--cells` (about how many cells across, default 12), `--camera-width` (default 640) and `--camera-cell` (pixels per camera cell, default 40).

### Test

```bash
python tests/test_cube.py
```

It builds a 1.37 m cube centred at (2.11, -0.93, 0.685), renders the four views and checks what the eye measured from the pixels against the true numbers. Every edge must be within one pixel (about 8 mm here) and the grid cells read from the images must match the cells worked out from the scene. The latest result, images and JSON are in [examples/cube/views/0001](examples/cube/views/0001), see [test_result.txt](examples/cube/views/0001/test_result.txt).

On the cloud test machine (4 CPU cores, no GPU, Blender 5.3.1) all four previews took about 1 second, and the whole run including loading Blender under 2 seconds.

## Before and after: did something move?

`openblendeye/compare.py` compares two frames from the same run:

```bash
python -m openblendeye.layout --blend myscene.blend --frame 1 24 --out out
python -m openblendeye.compare out/views/0001 out/views/0024 --out out/diff/0001_0024
```

For each view it writes a difference image (red = only before, green = only after, grey = both, with an arrow from the old centre to the new one), plus `diff.json` and `diff_report.txt` with the move in metres and the turn in degrees measured from the pixels, and the same move from the scene data as a check. A square shape can't show turns that are 90 degrees apart.

### Test

```bash
python tests/test_moving_box.py
```

The 1.37 m cube starts at (2.11, -0.93, 0.685) on frame 1 and is keyframed to (-0.84, 1.27, 1.185), turned 30 degrees about Z, on frame 24. The test passes when the move on every axis is within one pixel and the turn within one degree. The latest run measured X -2.949 m (true -2.950), Y +2.200 m, Z +0.500 m and a 30.0 degree turn; both frames and the compare took about 1.5 seconds on CPU. Results: [examples/moving_box/diff/0001_0024](examples/moving_box/diff/0001_0024), see [test_result.txt](examples/moving_box/diff/0001_0024/test_result.txt).

## Contact and collision: what touches, what pokes through

`openblendeye/collide.py` checks every pair of mesh objects on every frame:

1. **Box check:** pairs whose bounding boxes are further apart than the tolerance (1 mm by default) are skipped.
2. **Face check:** the rest get a BVH tree of each evaluated mesh. Points on one object (its corners and points along its edges) are tested inside or outside the other, which gives how deep it pokes in, and their nearest distance gives the gap.
3. **Edge check:** every edge of one object is cast against the other's faces, so an edge running inside the other object is caught even when no corner is inside, such as two thin bars crossing in an X. Where edges of both objects run inside each other, the depth is the distance between those two edges (how far one must move to clear the other). Edge-to-edge distances also give the exact gap for pairs that are close but apart.

Each pair is reported as **apart**, **touching** (surfaces meet within the tolerance) or **poke-through**, per frame, with the depth and the deepest point. For the frame with the deepest poke-through it draws front, top and camera views with a grid: objects see-through grey, touching objects amber, and the overlap volume in solid red, with its volume and box in the report.

```bash
python -m openblendeye.collide --blend myscene.blend --frames 1 24 --out out
```

Output: `out/collide/collide_report.txt`, `collide.json` and `out/collide/<frame>/{front,top,camera}.png`.

### Test

```bash
python tests/test_collision.py
```

Three pairs of boxes: two 0.5 m apart, two touching face to face, and a 1 m Poker sliding into a 2 m Wall (0.2 m gap on frame 1, touching on frame 12, 0.3 m deep on frame 24). The latest run found the poke-through on frames 13 to 24 with every depth within 1 mm (0.300 m on frame 24, overlap volume 0.300 m³), called the face-to-face pair touching, and raised no false alarms on the other 12 pairs. The check took about 0.5 ms per frame and the marked images about 1 second. Results: [examples/collision/collide](examples/collision/collide), see [test_result.txt](examples/collision/collide/test_result.txt).

## Motion: speed, pops and foot sliding

`openblendeye/motion.py` records every bone's head and tail in world space on every frame and works out:

- **speed** per bone per frame (metres per second), drawn as a speed graph;
- **pops**: a frame where a point jumps off its own path. Each position is compared with the smooth curve through the two frames on each side; a big miss is flagged on that exact frame, with roughly how far it jumped (default threshold 1 cm);
- **foot sliding**: bones named foot, toe, heel or ball (or `--feet`) count as planted when they are within 5 cm of the floor and not lifting or landing. Any sideways movement while planted is flagged per frame, with the amount (default threshold 2 mm a frame).

```bash
python -m openblendeye.motion --blend myscene.blend --frames 1 60 --out out
```

Output: `out/motion/motion_report.txt`, `motion.json` (tracks, speeds, flags) and `speed_graph.png` (planted frames grey, sliding orange, pops red).

### Test

```bash
python tests/test_motion.py
```

A rig with three bones keyed on every frame from formulas: a Foot that is planted, swings, slides 1 cm a frame on frames 30 to 34 while planted, swings and plants again; a Hand waving with an 8 cm pop on frame 45; and a Head with a gentle bob as the clean control. The latest run flagged the slide on frames 30 to 34 (5.0 cm in total) and the pop on frame 45 (8.0 cm), matched the known speed on every frame to within 0.01 mm/s, and raised no false alarms. The motion eye took about 0.05 seconds for 60 frames. Results: [examples/motion/motion](examples/motion/motion), see [test_result.txt](examples/motion/motion/test_result.txt).

### Edge crossing test

```bash
python tests/test_edge_cross.py
```

Two thin bars turned 45 degrees about their length cross in an X, with the bottom edge of one 2 cm below the top edge of the other and no corner inside the other bar. A second X is tilted so the edges clear by 4.7 mm, and two boxes touch face to face. The latest run found the X as a poke-through 20.0 mm deep (overlap 5.33 cm³, matching the true 5.33), called the near miss apart with a 4.70 mm gap and the boxes touching, with no false alarms; the point check alone, before this fix, read the X as 0 mm. Checking all 15 pairs took about 1 ms. Results: [examples/edge_cross/collide](examples/edge_cross/collide), see [test_result.txt](examples/edge_cross/collide/test_result.txt).

## First model: a wooden chair, checked by the eye in a loop

![Chair preview](examples/chair/preview.png)

`models/chair.py` builds a simple wooden chair from 17 parts (legs running up into back posts, seat, aprons, stretchers, back rails and slats) to target sizes: seat height 45 cm, seat 44 x 42 cm, overall height 88 cm. `models/check_chair.py` runs the eye on it and lists every problem: parts poking through each other, parts that float or don't join the rest, legs off the floor, left and right not mirroring, and sizes off target (overall size read from the gridded images).

```bash
python models/check_chair.py --out out/chair      # exit code 0 when nothing is flagged
python models/render_chair.py --out out/chair.png  # Cycles on the CPU, about 40 s at 1200 x 900
python tests/test_chair.py                         # clean chair passes, planted mistakes are caught
```

It took three loops. Loop 1 found both back posts 12.5 mm inside a plain rectangle seat, so the seat was notched around them. Loop 2 found the seat's rounded inside corners pushing 0.6 mm into a post, so only outside edges are rounded now. Loop 3 came back clean. The first run also showed the eye a mistake of its own (a ray crossing a triangle seam counted twice), fixed in `collide.py`. The full log is [examples/chair/LOG.md](examples/chair/LOG.md), with each loop's output beside it and a [before and after](examples/chair/before_after.png).

## Second model: a bicycle, gray, checked by the eye in rounds

![Bicycle preview](examples/bicycle/preview.png)

`models/bicycle.py` builds a realistic adult bicycle as a gray model from 28 parts: welded diamond frame, fork, headset, stem, drop bar, seatpost, saddle, 700c wheels with hubs, rims, tyres and laced spokes (front radial, rear 3-cross), bottom bracket, cranks, chainring, cog, a 96-link chain that closes exactly on both sprockets, and pedals. `models/check_bicycle.py` checks alignment (tyres on the floor, wheels round, true and in the frame plane), collisions on all 378 part pairs, 34 joints that must touch, 24 minimum clearances, symmetry, and 16 sizes against real bike geometry.

```
python models/check_bicycle.py --out out/bicycle     # exit code 0 when nothing is flagged, about 2 min
python models/render_bicycle.py --out out/bike.png   # gray Workbench preview, a few seconds
```

It took three rounds. Round 1 found the tyres built inside out (sitting inside the rims, off the floor, wheel 632 mm instead of 676), three tube ends poking into the headset, bottom bracket and front hub, a thin leftover disk that broke the frame's symmetry, and a bar 0.7 mm too wide. Round 2 found the tyre profile still crossing itself and both tyres too close to the fork crown and chainstays. Round 3 came back clean. The bike also showed the eye four mistakes of its own (overlapping chain pieces, too fine roundness slices, axis read from box centres, a seatpost with too few rings), fixed in the tools. The full log is [examples/bicycle/LOG.md](examples/bicycle/LOG.md), with each round's output beside it and a [before and after](examples/bicycle/before_after.png).

## Photo reference loop: picture to 3D model

`openblendeye/photo_ref.py` lets the builder keep looking at a real photo while making the model, instead of working from a written description of it. Each round it:

1. cuts the subject out of the photo's background (`load_reference`, keys for blue sky, white or whatever fills the border), with optional colour groups so parts can be scored one by one (for a flower: petals, anthers, stalks);
2. matches a Blender camera to the photo (`fit_camera`): it searches the view direction, distance, roll and framing, and optionally model knobs such as a turn of the model or a petal's curl, until the model's outline sits on the photo's. The outline is drawn by projecting the mesh through the camera, so a search step needs no render;
3. renders the gray model from that camera at the photo's size and writes the round (`write_round`): `side_by_side.png` (photo, gray model, overlap), `overlap.png` (green both, red photo only, blue model only), one overlap per group, and `match.json` with the scores (overlap = both / either, plus how much of the photo the model misses and how much it adds) and the camera.

It also has `lift` (turn points traced on the photo into 3D at a chosen depth, for stems and other parts you trace by hand), landmarks (`blobs`, `match_points`, `fit_knobs`: fit small parts to points marked on the photo when their outline is too small to score), and leave-out masks for parts the photo can't show because something covers them. The scores and pictures are for looking at every round: the score says how close, the overlap says where.

```python
from openblendeye import photo_ref
ref = photo_ref.load_reference("photo.png", key="blue_sky")
cam = photo_ref.make_camera(scene, photo_ref.CamParams(distance=0.4, lens=85))
params, s = photo_ref.fit_camera(scene, cam, photo_ref.CamParams(distance=0.4, lens=85), ref, {"all": names})
photo_ref.write_round(scene, cam, ref, {"all": names}, "out/round_1", params=params)
```

Limits: one photo, so depth comes from what you know about the subject and from parts you place by hand; the outline score can't see bumps inside the outline or anything hidden; very small parts need landmarks; no scipy or OpenCV, only numpy and Pillow, so masks are simple colour rules.

### Test

```bash
python tests/test_photo_ref.py
```

It renders a box, a tilted cylinder and a cone from a known camera and uses that as the photo. The cut-out must match the true outline (98.6%), the camera search must get from a camera turned 14 degrees, raised 10, rolled 8, shifted and 20% too far back to over 95% overlap (96.9%) and within 3 degrees and 5% of the true camera, lifting pixels to 3D and back must land on the same pixels, and the landmark tools must find and pair three blobs. It runs in about 2 seconds. Its first run caught a real bug: the camera's framing shift was drawn the wrong way round, so the gray render sat off to one side of the photo.

## Third model: a lily from a real photo

![Lily: photo, gray model, overlap](examples/lily/round_9/photo/side_by_side.png)

`models/lily.py` builds a Citronella lily from the photo in [examples/lily/reference.png](examples/lily/reference.png) (Derek Ramsey / Chanticleer Garden, CC BY-SA 3.0, see [REFERENCE.md](examples/lily/REFERENCE.md); the images built from it share that license). It is gray, 27 parts: six curled, wavy, twisted tepals, six stamens hanging under their own weight, the pistil, the stalks, a bud and a leaf. `models/check_lily.py` runs the photo reference loop and the rest of the eye: pokes, every part attached, sizes against a real lily, tepals spread evenly round the axis, stamens alike, pistil on the axis, and the outline and landmark match to the photo.

```bash
python models/check_lily.py --out out/lily          # check the saved shape, about 30 s
python models/check_lily.py --out out/lily --fit    # fit camera, tepals and stamens to the photo first
python models/render_lily.py                        # gray preview from a new angle
```

It took nine rounds, from a 62% outline match to 81% (flower head 82%) with nothing flagged. The eye caught filaments poking into the tepal bases, neighbouring tepals cutting into each other, a loose bud, crossing stamens, filaments and pistil too long for a real lily, and stamens that didn't hang like the photo's. The full log is [examples/lily/LOG.md](examples/lily/LOG.md), with each round's output beside it and a [before and after](examples/lily/before_after.png).

## Turnaround eye: 360 views into one shape

![Macaw turnaround: every view with the carved outline](examples/bird/contact_sheet.png)

`openblendeye/turnaround.py` puts photos from all round a subject (a turntable, a walk-around, frames of a turning video) together into one 3D picture, and says which photos don't fit. It cuts the subject out of each photo, takes landmarks marked in every view where they show, finds every camera together (turn, height, distance, tilt, framing and a shared lens) with the landmarks' 3D positions, flags views whose points or outline disagree with the rest (the subject moved, a bad frame, a part missing from the cut-out), carves the shape all the outlines allow, and checks it from every solved camera.

```python
from openblendeye import turnaround
views = turnaround.load_views(paths, "landmarks.json")          # {view: {point: [x, y]}}
sol, hull, scores, tot = turnaround.run(views, rough_turns, lens=35.0, pan=True)
turnaround.contact_sheet(views, sol, hull, "contact_sheet.png", scores=scores)
turnaround.top_down(sol, "cameras_top.png", hull=hull)
turnaround.save_obj(hull, "hull.obj")
```

`turnaround.landmark_sheet(photo, out)` draws a photo with a labelled pixel grid and close-ups for reading landmark positions by eye. Framing is a cropped photo by default, or a pan (`pan=True`) for screenshots of a 3D viewer or a camera slid sideways. Where each camera stood is read with `sol.stations()`, measured from the subject's middle.

**On a real macaw** ([examples/bird](examples/bird), 11 screenshots of a museum scan, "Blue and Yellow Macaw (Ara ararauna)" by The Watt Institution, CC BY 4.0, via Sketchfab): 8 views solved and used, one flagged (turn_07, whose outline disagrees with its neighbour), two back views left out because the tail hides every point there. The carved shape matches the used views at 89% outline overlap on average, worst 83%. The photos turned out not to be 30 degrees apart: the second is already about 85 degrees round. See [hull_views.png](examples/bird/hull_views.png) for the shape from new angles and [run.txt](examples/bird/run.txt) for every view.

```bash
python examples/bird/run_bird.py      # about 30 s, photos in /mnt/project-files/open-blend-eye/bird
```

Limits: the carved shape is always a little too big (no camera sees into hollows or under the subject, and a side no photo looks at stays uncut); landmarks are marked by hand; with few points and changing zoom the lens can't be read, so it can be held at a known value.

### Test

```bash
python tests/test_turnaround.py
```

A bird-like figure on a perch is rendered from 12 cameras going round it, each a few degrees off, one tilted 6 degrees, zoom changing by up to 25%, the subject drifting off centre. In frame 7 it turns its head and tail; in frame 10 the cut-out loses the tail. The eye must flag frame 7 by its landmarks and frame 10 by its outline and nothing else (it does), find the other cameras within 2 degrees and 3% (0.6 degrees, 0.5%), find the lens (34.3 mm, true 35), carve a shape that holds the true figure (99.7% within one cube) and covers each good view (86% to 91%), and get real size from the perch length (1% off). It runs in about 25 seconds.

## Fourth model: a gray macaw from the 360 eye

![Gray macaw on its stand](examples/macaw/macaw_preview.png)

A blue-and-yellow macaw on its turned wooden stand, gray, geometry only, built against the 8 photos the turnaround eye solved a camera for ([examples/macaw](examples/macaw)). `models/fit_macaw.py` reads the body's cross-sections off the eye's carved shape; `models/macaw.py` builds the parts (stand and perch, body with head and neck, hooked upper and lower beak, eyes, folded wings with primaries, 11-feather tail, legs with zygodactyl feet gripping the perch); `models/check_macaw.py` runs a round: draws the model from every solved camera and scores its outline against each photo's cut-out, optionally fits about 40 shape numbers to the outlines (`--fit N`), then runs the eye's checks (pokes between parts, every attachment touching, one piece, feet on the perch, left/right symmetry) and renders the pictures.

```bash
python models/check_macaw.py            # check the saved numbers, about 80 s
python models/check_macaw.py --fit 1    # refit to the outlines first, about 3 minutes
```

**Result after 4 rounds:** 85.5% outline overlap over the 8 used photos, worst 77.7% (the back right, which only one photo shows), no problems from the eye: no pokes, all attachments touching, one piece, every toe 0.2 mm from the wood, wings and legs mirror images. Scaled to the species' length, 87.5 cm beak tip to tail tip. The eye caught: the back too low and the tail too short at first, plate-like wings, wing-tip landmarks that sat behind the bird (bad points), a beak hidden in the face, toes like hoops, and two faults in the checks themselves. Round by round in [LOG.md](examples/macaw/LOG.md); every view in [macaw_views.png](examples/macaw/macaw_views.png); [macaw_before_after.png](examples/macaw/macaw_before_after.png).

Limits: the back is the weak part (few photos look at it), there is no top view, and the specimen's tail is short for the species, so at the species' length its body and head come out large.

## Fifth model: a gray lion from the 360 eye

![Gray lion](examples/lion/lion_preview.png)

A lion standing square, gray, geometry only, built against 15 turntable photos of August Gaul's bronze lion in Poznan ("Lew, August Gaul - Poznan, Stare Zoo" by Enlil Scan, CC BY 4.0, via Sketchfab), with its stone block and ground plate cut away ([examples/lion](examples/lion)). The turnaround eye ran on the photos first (`examples/lion/run_lion.py`): 14 of 15 cameras solved and used, the view from straight behind flagged, the carved shape matching the used views at 93%. The bronze is nearly as dark as the viewer's backdrop, so the cut-out takes the backdrop's known colour (`turnaround.cut_out(..., backdrop=(25, 28, 35))`).

`models/fit_lion.py` reads the spine and the body off the eye's carved shape: its skin above the belly line becomes the body (torso, neck, mane mass). `models/lion.py` pulls that skin in where the photos say and builds the rest: the face (skull, brow, nose bridge, whisker pads, nose, chin, ears, eyes), carved mane locks, four oval legs with paws standing on the plate, and the tail with its tuft. `models/check_lion.py` runs a round: outline against every photo with the pedestal masked out of both, an optional fit of about 50 shape numbers (`--fit N`), and the eye's checks (pokes, attachments, one piece, legs standing apart, paws on the plate, tail clear of the hind legs, left/right symmetry).

```bash
python models/check_lion.py            # check the saved numbers, about 30 s
python models/check_lion.py --fit 1    # refit to the outlines first, a few minutes
```

**Result after 6 rounds:** 86.8% outline overlap over the 14 used photos, worst 81.4% (the back three-quarter views), no problems from the eye: no pokes, front legs at least 24 mm apart and hind legs 23 mm, all four paws on the plate, tail 25 mm clear of the hind legs, legs mirror images. Scaled to a big male lion, 1.95 m nose tip to tail root (the source gives no size), 1.26 m at the shoulder. The eye caught: legs poking each other at the paws and the tail root inside a haunch, the head turned the wrong way, two faults in its own checks, a body like a plain tube, and a face buried in the skin. Round by round in [LOG.md](examples/lion/LOG.md); every view in [lion_views.png](examples/lion/lion_views.png); [lion_before_after.png](examples/lion/lion_before_after.png).

Limits: the back and the gaps between the legs are the weak parts (few photos see them), the mane and face come from plain anatomy rather than the outlines, and the body skin keeps some of the carved shape's roughness under the belly.

## Inside detail eye: what the outline can't see

![Inside eye on the gray lion: regions and their scores](examples/inside_eye/inside_eye_regions.png)

Outlines only say where the edge is. Two models with the same outline can differ everywhere inside it: a flat face against a deep one, smooth flanks against muscled ones, a lumpy mane against big flowing clumps. `openblendeye/inside.py` looks inside the outline with four parts:

1. **Point matcher**: each spot inside the subject in one photo is found again in the neighbouring photos (a plane sweep along its ray, comparing small colour patches), which gives its real depth. Depths the neighbours' own measurements don't back up are dropped.
2. **Depth guess**: where matching fails (plain, smooth areas), a small free monocular depth network (MiDaS v2.1 small, MIT licence, ONNX, a fraction of a second per photo on a CPU) guesses depth from one photo. It is scaled to the matched depths, pulled onto the matches nearby, and only fills gaps that have matches round them. Optional: without it the eye uses matched depth only.
3. **Shading check**: the model is lit to match each photo (a light fitted to the photo's brightness over the model's normals), and the light and dark patches inside the outline are compared as fine detail: where the photo shows folds and muscles and the model is smooth, it says so.
4. **Detail score per region**: every measured spot falls in a region of the model (face, mane, legs, belly, back and flanks, tail), and each region gets how much was measured, the share of spots within the depth tolerance, which way the model is off (sticks out or sinks in), the shading match, and a score out of 100.

For hair there is no strand-by-strand work: for a mane it measures the volume (depth), the size of the big clumps and the direction the streaks run, and writes that flow as 3D points with directions (`flow.json`) for Blender hair curves to follow later.

**Camera tune-up** (`openblendeye/cam_tune.py`): matching needs cameras good to about a pixel, and the turnaround eye's cameras come from a few hand-marked points. On the lion they were 2.6 px off (median), which put every matched depth 8 to 10 cm too deep, all the same way. The tune-up finds corner points, matches them between neighbouring photos (checked both ways), and moves all the cameras together until each matched pair's rays meet, with a pull back that keeps the set from drifting.

```python
from openblendeye import cam_tune, inside
views = [inside.Photo(name, rgb, mask, cam, lens, pan=True, ignore=pedestal, turn=az) ...]
pairs = cam_tune.match_pairs(views, guide)            # guide: the carved shape as an inside.Mesh
cams, lens, rep = cam_tune.tune(views, pairs)
views = cam_tune.apply(views, cams, lens)
model = inside.Mesh(V, F, labels, names)              # the model, its triangles labelled by region
res = inside.run(views, model, guide, scale=m_per_unit, hair=("mane",))
inside.depth_sheet(res, "inside_eye_depth.png", [0, 3])
```

**Depth model setup (optional):** `pip install onnxruntime`, then put MiDaS v2.1 small (`model-small.onnx` from the [MiDaS v2.1 release](https://github.com/isl-org/MiDaS/releases/tag/v2_1), MIT licence) at `~/.cache/openblendeye/midas_v21_small.onnx`, or point `OBE_DEPTH_MODEL` at it.

**On the gray lion** ([examples/inside_eye](examples/inside_eye), measured only, nothing rebuilt): The camera tune-up took the cameras from 2.6 px off to 0.4 px (1602 matches), and the model's outline match rose from 86.8% to 88.7% with them. With 2 cm as the bar, no region passes. Scores: hind legs 28, front legs 23, belly 17, mane 12, tail 5, back and flanks 3, face 2 (30% to 50% of each region measured). The model sticks out past the bronze's surface on the back and flanks by about 9.7 cm (median), likely because only the photos from the front and from behind show the body's width in outline and the one from behind was left out; the tail by 4.8 cm, the belly 4.2 cm, the mane and hind legs 2.2 cm, the front legs 9 mm. The face has wrong bumps and hollows (median miss 5.8 cm). Every region's shading is flatter than the photo (match 0.00 to 0.22): the bronze's carved folds, muscles and mane locks are missing from the gray model, though the patina's stains also pull these numbers down. The mane's clumps are the right size (about 11 cm on both), but its streaks run across the photo's (agreement -0.17).

```bash
python examples/inside_eye/run_lion_inside.py     # about 10 minutes on 4 CPU cores
```

Pictures: [inside_eye_depth.png](examples/inside_eye/inside_eye_depth.png) (matched depth and the model against it), [inside_eye_regions.png](examples/inside_eye/inside_eye_regions.png), [inside_eye_shading.png](examples/inside_eye/inside_eye_shading.png); numbers in [inside_report.txt](examples/inside_eye/inside_report.txt).

Limits: depth from matching is only as good as the cameras (hence the tune-up) and needs texture; the shading check can't tell a carved fold from a dark stain, so a blotchy patina (like the bronze's) lowers every shading match; the depth guess is weak far from any match, so it isn't used there; the back of the lion, which few photos see, is measured least.

### Tests

```bash
python tests/test_inside_eye.py     # about 4 to 7 minutes
python tests/test_cam_tune.py       # about 75 s
```

`test_inside_eye.py`: a textured, muscled sphere is photographed from 12 cameras. Against the true shape, the model has planted errors: a missing nose bump at the front (0.2), a bulge at the back (0.12), and folds missing on the left (only 0.012 deep, too shallow for depth, so only the shading can catch them). The eye must match depth closely (median miss 0.002, one pixel is 0.013), fill gaps with the depth guess within 0.03, flag the front as sinking in and the back as sticking out with the right sizes, pass the left on depth but flag its shading, pass the right (a real hollow in both) and the top, and read streak direction and clump size on test images. `test_cam_tune.py`: the same sphere with every camera knocked off by up to 1.5 degrees and 2% of distance; the tune-up must halve the pixel miss, keep the cameras near where they started, and cut the depth miss from matching from 0.086 to under 0.01.

## Deep Detail Check: each small part zoomed in

![Deep Detail Check on the lion's face and paws](examples/inside_eye/deep_detail.png)

In a full-body photo a nose, an ear or a paw is a few dozen pixels out of tens of thousands, so a nose in the wrong place hardly moves the whole outline score. The Deep Detail Check (`openblendeye/deep_detail.py`) looks at each small part on its own: it finds the part in every photo through the solved camera (only where the part is the nearest surface), cuts a square close-up round it, renders the gray model at that zoom from the same camera, lit like the photo, and scores the part per view on shape (local outline overlap), place (how far its light and dark pattern has to slide to sit on the photo's) and detail (light and dark match inside it). The score is the median over the views that see it, the worst parts are listed first, and slides seen in several views are put together into one move in 3D ("the nose would move 2 cm to its left"). It works for any gray model whose triangles are labelled by part (no textures, hair or clothes).

```python
from openblendeye import deep_detail
parts = [deep_detail.Part("face", ["face"], ["nose"]), deep_detail.Part("paw FL", ["paw FL"])]
res = deep_detail.check(views, model, parts, scale=m_per_unit, landmarks=marked_points)
deep_detail.sheet(res, "deep_detail.png")
```

**On the lion's face and paws:** every part is below the pass mark of 70: back left paw 37, face 38, back right paw 39, front left paw 41, front right paw 49. All five have the outline off in close-up (80% to 87% local overlap, against 88.7% for the whole lion) and light and dark that don't match (the gray face's built features against the bronze's, and paws in the plate's shadow, where the photos show little). The back left paw is also in the wrong place: it would move about 1.9 cm up, to its left and back to sit on the photos.

### Test

```bash
python tests/test_deep_detail.py     # about 15 s
```

A simple figure (body, head, nose, ears, paws with three toes each) is photographed from 12 cameras. The model has planted errors: the nose moved, the left ear at 55% of its size, the left paw without toes. The whole outline still matches 98.5%, yet the check must flag the nose as in the wrong place and find its 3D move within 0.035 of the planted one, flag the small ear and the toeless paw, pass the head, the right ear and the right paw by a clear margin, and list the worst first. It does: nose 25, small ear 39, toeless paw 63, the good parts 77 to 85.

## Sixth model: a gray lion from a generated turnaround sheet

![Gray lion from the generated sheet](examples/lion_gen/lion_gen_preview.png)

The same lion builder, run on a different kind of source: a sheet of 12 drawings of one lion from an image model (Baibhav's own, [examples/lion_gen/REFERENCE.md](examples/lion_gen/REFERENCE.md)), labelled 0 to 330 degrees. `examples/lion_gen/split_sheet.py` cuts the sheet into 12 views, and the turnaround eye solves a camera for each from the paws, the nose and the eyes (`examples/lion_gen/run_lion_gen.py`). With only points on the ground, looking from above and from below explain them almost equally, so the solve can now hold every camera's height near a guess (`turnaround.solve(..., el_abs_sigma=1.0)`).

The eye shows that the drawings don't quite agree: the labels are rough (the 210 and 240 views solve beside the 120 view), the head turns toward the viewer in four views, and the eye uses 8 views and flags 3. `models/fit_lion_gen.py` carves the guide again with the front view added (the only view that sees the width); `models/check_lion.py --example lion_gen` builds and checks the lion against the 9 views. Because the views disagree, the bar is the guide's own match (78.8%, worst 61.4%), not the bronze lion's 85%. New in the builder: a smooth torso lofted through the carved sections when the carving is a box of flat cuts (`round` in `lion.P`), with the carved skin kept for the head and mane.

```bash
python models/fit_lion_gen.py                       # eye, guide shape and body sections, about a minute
python models/check_lion.py --example lion_gen      # check the saved numbers, about a minute
```

**Result after 3 rounds:** 80.5% outline overlap over the 9 views, worst 63.3% (turn_08), no problems from the eye. Scaled to 1.95 m nose tip to tail root like the bronze lion, it stands 1.25 m at the middle of the back. Against the bronze lion (86.8% over 14 photos, worst 81.4%), it matches its views less well because the views disagree with each other, not because the model is looser: it beats the shape carved from those same views. Round by round in [LOG.md](examples/lion_gen/LOG.md); every view in [lion_gen_views.png](examples/lion_gen/lion_gen_views.png); [lion_gen_before_after.png](examples/lion_gen/lion_gen_before_after.png).

Limits: no usable view from behind, one head pose for drawings that turn the head, and a blocky mane, since outlines say nothing about what lies inside them.

## Seventh model: a gray human, and a recipe for the next one

![Gray human from a 14-view scan](examples/human/human_preview.png)

A man in an A-pose, from 14 views about 25 degrees apart of a full-body scan ("A-Pose - Male Full Body 3D Scan" by OverseerThuror, CC BY 4.0, via Sketchfab; [examples/human/REFERENCE.md](examples/human/REFERENCE.md)). Gray only: no textures, hair or colours. He wears a hoodie, cargo shorts, a cap and high-top sneakers, so those are sculpted as gray form. The views give no size, so he is set to 1.78 m from the soles to the top of the cap.

The model is a base template, not a one-off: `models/human.py` sculpts every piece (body and limbs lofted through slices of the carved shape, head and cap, face with eyes, lids, nose and lips, ears, five-finger hands, hood and pocket, shorts, high-top sneakers) from one person's carved shape and marked points, with each piece's shape set by knobs in `human.P`. The first person was built in fix rounds with the outlines, the inside eye and the Deep Detail Check, and every mistake the checks caught is now a knob default ([docs/HUMAN_LESSONS.md](docs/HUMAN_LESSONS.md), 20 lessons). So the next person runs straight through, with the checks only as a final gate:

```bash
# mark the finger tips, toes, heels, nose and ears in each view first (OUT/landmarks.json)
python models/make_human.py --photos DIR --out examples/NAME --height 1.78
#   solve cameras and carve (about 1 min), tune cameras and carve strictly (about 8 min),
#   fine carve of head, hands and feet (about 2 min), build, then the gates (about 9 min)
python models/make_human.py --from build      # only rebuild and gate, about 9-14 min
```

The gate runs the checks once, tries half of any small Deep Detail move for the ears and sneakers, keeps only moves that raised that part's score, and runs the checks again. It writes `GATE.txt` (pass, or the parts that fall short), `params.json` and `human.blend`.

**Result:** 92.5% outline overlap over the 14 views (worst 88.8%, turn_10), against 94.0% for the carved shape itself; one skin of 3.0 million triangles, no Blender problems. Deep Detail scores, out of a pass mark of 70: face 55, ears 18 and 49, hands 35 and 32, sneakers 47 and 43. The recipe run on him from the build took 13.5 minutes. Front, side and back with close-ups against the photos in [human_compare.png](examples/human/human_compare.png); first build against final in [human_before_after.png](examples/human/human_before_after.png); every view in [human_views.png](examples/human/human_views.png); the checks in [checks.txt](examples/human/checks.txt) and round by round in [LOG.md](examples/human/LOG.md).

Limits: the views' face, hands and ears are soft and blurry up close, so their fine detail can't be matched to them, and no part reaches 70. The inside eye's depth reads the whole surface 1-2 cm too far out on this dark, soft set (its legs are pinned within millimetres by 14 outlines), so its region scores are a hint here. The left ear scores low because the check can't find it reliably in the photos; moving it where the check asks made it worse. The palm is still a simple block from the palm side.

## Eighth model: an invented character from a generated sheet, as a bare base body

![Gray stocky man from a generated 8-view sheet](examples/stocky/stocky_preview.png)

An invented short, stocky, bald man in his 50s with a gray beard, from an 8-view turnaround sheet that an image model drew from our prompt ([examples/stocky/REFERENCE.md](examples/stocky/REFERENCE.md)). He is built as a bare base body in tight briefs, so clothes can go on later as separate pieces. The sheet gives no size; the prompt said about 165 cm, so he is 1.65 m.

He is the first test of the human recipe on a new body. The recipe gained an orthographic mode for drawn sheets (a long fixed lens, level cameras, each view's turn held near its 45 degree step, no camera tune-up) and a bare outfit (`"outfit": "bare"`: briefs, bare feet with toes, a beard, a neck the shoulders slope into). The whole move, from the prompt for the image model to the final checks, is written up step by step in [docs/CHARACTER_SHEET_GUIDE.md](docs/CHARACTER_SHEET_GUIDE.md):

```bash
python examples/stocky/split_sheet.py SHEET.png VIEWS      # 8 views, then mark 48 points
python models/make_human.py --photos VIEWS --out examples/stocky --height 1.65 --step 45 --ortho --az-sigma 3
```

**Result:** 90.3% outline overlap over the 8 views (worst 84.3%) against 91.9% for the carved shape itself; one skin, no Blender problems. Deep Detail: face 44, ears 47 and 45, hands 22 and 34, feet 31 and 35 (pass 70). The recipe ran from the views to the final gate in 10.1 minutes, with 48 marked points. The sheet against the model in [stocky_compare.png](examples/stocky/stocky_compare.png), every view in [stocky_views.png](examples/stocky/stocky_views.png), the rounds and times in [LOG.md](examples/stocky/LOG.md), and what changed in the template in [docs/HUMAN_LESSONS.md](docs/HUMAN_LESSONS.md) (lessons 21-33).

Limits: eight level views carve the head blocky, the briefs read like shorts' hems, there are creases where the arms and feet join the body, and the drawn hands and feet are too small for their detail to be matched.

## Ninth model: a gray fire dragon from a generated sheet

![Gray fire dragon from a generated 8-view sheet](examples/dragon_fire/pictures/preview.png)

A heavy red western dragon with bat wings, horns, spine spikes and a spade tail, from an 8-view turnaround sheet that an image model drew. Gray only, big shapes only. The sheet gives no size; it is set to 6 m from snout to spade.

A dragon's carve is a blob (no top view, and the wings fill the space above the back), so it is built from a template of parts (`models/dragon.py`: spine, head, horns, spikes, legs, bat wings, spade) fitted to the outlines inside bounds that keep it a dragon, then gated with the outline check, the inside eye and the Deep Detail Check. The next dragon runs in one command and starts from this one's fitted knobs:

```bash
python models/make_dragon.py --sheet SHEET.png --example NAME --length 6.0   # after marking the points
```

**Result:** 71.0% outline overlap over 7 views (worst 63.1%) against 80.6% for the carved shape; one skin, no Blender problems; 6.0 m long, 3.19 m tall, wings 3.33 m across. The recipe runs from the sheet to the gate in 4.6 minutes once the points are marked. The drawn views disagree about where the wings point, which caps the match. Every view in [views.png](examples/dragon_fire/pictures/views.png), the rounds in [LOG.md](examples/dragon_fire/LOG.md), and what the build taught in [docs/DRAGON_LESSONS.md](docs/DRAGON_LESSONS.md).

## Tenth model: a gray storm dragon (a long, Chinese-style dragon) from a generated sheet

![Gray storm dragon from a generated 8-view sheet](examples/dragon_storm/pictures/preview.png)

A blue serpent-like dragon with no wings: a slender body in a shallow S-wave, four short legs, branching antlers, whiskers, a mane, a beard and a fur tuft on the tail, from an 8-view sheet that an image model drew. Gray only, big shapes only, about 12 m along the body.

It uses a second dragon template, the long kind (`models/long_dragon.py`), picked from the marks, so the fire dragon builds exactly as before. Fur is built from pointed locks rather than round lumps. The next long dragon starts from this one's fitted knobs:

```
python models/make_dragon.py --sheet SHEET.png --example NAME --length 10 --cut 8 --full   # after marking the points
```

**Result:** 75.2% outline overlap over 6 views (worst 71.1%) against 82.1% for the carved shape; one skin, no Blender problems, 99% mirror match; 9.9 m snout to tail tip in a straight line, 5.0 m tall to the antler tips. The recipe runs from the sheet to the gate in 10 minutes once the points are marked. The corner views disagree with the side views about how low the back half of the body sits, which caps the match. Every view in [views.png](examples/dragon_storm/pictures/views.png), the rounds in [LOG.md](examples/dragon_storm/LOG.md), and lessons 19 to 28 in [docs/DRAGON_LESSONS.md](docs/DRAGON_LESSONS.md).

The whole build, every eye feature and every step so far, is written up in [docs/BUILD_LOG.md](docs/BUILD_LOG.md).

## First animation test: rigs and the stare-down (beat 1 of the dragon fight)

![Contact sheet of the stare-down blocking](examples/dragon_fight/pictures/stare_down_contact.png)

Both gray dragons now have bones, and the first 6 seconds of the fight are blocked with key poses, three cameras and a rough gray preview. The fire dragon drops onto a jagged peak above a sea of clouds, beats its wings, lands, takes the weight, rises and roars; across the gap the storm dragon hovers with a slow wave running down its body.

```
python models/rig_dragon.py --example dragon_fire --blend fire_dragon.blend --out fire_rig.blend
python models/rig_dragon.py --example dragon_storm --blend storm_dragon.blend --out storm_rig.blend
python models/fix_dragon_rig.py --example dragon_fire --blend fire_rig.blend --out fire_rig.blend     # a mouth, and wings rebuilt
python models/fix_dragon_rig.py --example dragon_storm --blend storm_rig.blend --out storm_rig.blend
python models/pose_dragon.py --blend fire_rig.blend --out poses --pictures     # the extreme-pose test
python models/stare_down.py --fire fire_rig.blend --storm storm_rig.blend --out stare --render
```

**Result:** the feet stay 0.6 to 1.2 cm above the rock on every frame the fire dragon stands, with no sliding and nothing through the rock; both wing tips stay in shot 2's frame; the storm dragon floats 13.8 m above the clouds and its head moves 28 cm. The rigs were tested on extreme poses with a new skin check (stretch, squash and crossings, each with the bone that owns it): see [fire_poses.png](examples/dragon_fight/pictures/fire_poses.png), [storm_poses.png](examples/dragon_fight/pictures/storm_poses.png) and lessons 29 to 44 in [docs/DRAGON_LESSONS.md](docs/DRAGON_LESSONS.md). Then the two weak spots were fixed (`models/fix_dragon_rig.py`, lessons 45 to 53): the skin is cut along the lip line with a lining inside, so the fire dragon's roar stretches 1.8x instead of 7.6x and the storm dragon's open jaw 3.7x instead of 6.0x, and the fire dragon's fingers and membranes are built again as clean pieces, so a spread wing stretches 2.8x instead of 6.0x and the skin crosses itself 883 times instead of about 7,400. The feet checks still pass.

## Beat 2 blocked: the clash

![Contact sheet of the clash blocking](examples/dragon_fight/pictures/clash_contact.png)

The next 8 seconds of the fight (shots 4 to 7) are blocked on twos: the fire dragon leaps off the peak, the storm dragon surges across the gap, they meet, trade six blows (claw rake, bite, a tail flick from below, a tail slam, a bite, a claw rake), clash once more and are thrown apart; the fire dragon lands back on the peak breathing hard.

```
python models/clash.py --fire fire_rig.blend --storm storm_rig.blend --out clash --render
```

**Result:** all seven hits touch (0.2 to 2.0 cm between the skins), the two skins never cross on any frame shown, nothing goes through the rock, and the fire dragon's feet sit 0.6 to 1.2 cm above the rock on take-off and landing. The long dragon flies as a trail (its body follows its head's path), and each hit slides the fire dragon along the line of the blow until it touches. The checks are in [clash_checks.txt](examples/dragon_fight/clash_checks.txt), the rough spots in step 23 of [docs/BUILD_LOG.md](docs/BUILD_LOG.md), and lessons 54 to 61 in [docs/DRAGON_LESSONS.md](docs/DRAGON_LESSONS.md).

## Beat 3 blocked: the finish

![Contact sheet of the finish blocking](examples/dragon_fight/pictures/finish_contact.png)

The last 6 seconds of the fight (shots 8 to 10) are blocked in slow motion, on ones: the storm dragon rears up and roars; the fire dragon makes one last charge, is struck from above in mid-air, hangs for a beat and falls limp into the clouds; the storm dragon glides over to hover above the peak as the camera pulls back to wide. It opens beat 2's saved file and carries on from its last frame, so the whole fight is one 20 s timeline.

```
python models/finish.py --blend dragon_fight.blend --out finish --render
```

**Result:** the two skins never cross on any of the 144 frames, nothing goes through the rock, the falling dragon passes the rock faces at 4.6 m or more and ends 95% below the cloud sea, and the fire dragon's feet sit 0.8 to 1.0 cm above the rock before the leap with no sliding. The checks are in [finish_checks.txt](examples/dragon_fight/finish_checks.txt), the rough spots in step 24 of [docs/BUILD_LOG.md](docs/BUILD_LOG.md), and lessons 62 to 68 in [docs/DRAGON_LESSONS.md](docs/DRAGON_LESSONS.md).

## Eye upgrade: ideas from other open-source eyes

![Shot check on the dragon fight: each shot's middle frame, each dragon boxed with how much is on screen, cut off or hidden](examples/eye_upgrade/dragon_fight_shots.png)

We read the code of seven other projects that give an AI eyes in Blender and brought in the ideas that stay light (no ML models, nothing beyond Blender, numpy, Pillow and SciPy), each rewritten as our own code with credit. Four new checks and one front door:

- **Outline hints** (`openblendeye/outline_hints.py`, idea from blender-ai-mcp): where and by how much, in cm, a model's outline differs from the photo, ranked, with a numbered picture.
- **Model health** (`openblendeye/health.py`, idea from BlenderLens): holes, flipped patches, inside-out pieces, loose and doubled points, crumbs, unapplied scale, far origins.
- **Shot check** (`openblendeye/shot.py`, idea from blender-ai-mcp): per camera cut, how much of each character is on screen, cut off and at which edge, hidden and by what, and how big.
- **Scene diff** (`openblendeye/scene_diff.py`, idea from blender-mcp): what changed between two saved files, down to which part of a mesh moved.
- **One look** (`openblendeye/look.py`): `python -m openblendeye.look --blend file.blend --pictures` runs the contents, health and shot check in one report.

Each has a test with planted faults of known size (`tests/test_outline_hints.py`, `test_health.py`, `test_shot.py`, `test_scene_diff.py`). The comparison, credits, licenses, what we skipped and the numbers on our own models are in [docs/EYE_UPGRADE.md](docs/EYE_UPGRADE.md); the outputs are in [examples/eye_upgrade](examples/eye_upgrade).


## Motion polish: the whole fight, smoothed

![Contact sheet of the polished fight](examples/dragon_fight/pictures/polish_contact.png)

The blocked fight (all three beats, frames 1 to 480) is now smooth motion. The tool is Blender's own Butterworth filter from the Graph Editor (Smooth > Butterworth, in Blender since 4.0; the free AnimAide add-on's ideas live on there), run from a script through our thin wrapper `openblendeye/curve_polish.py`: key every frame, smooth only the chosen curves and frames, keep quaternions whole, measure jolts and pops. `models/polish.py` then fixes the rough spots (wing down-strokes that read as folded wings, a strike reaction too fast for slow motion, a leap that happened off screen, a clash that read as a near miss), smooths the long storm dragon's spine where its joints are in the world, and fits every blow back onto its target without letting the skins cross.

```
python tests/test_curve_polish.py
python models/polish.py --beats12 dragon_fight_beats_1_2.blend --out polish
python models/polish.py --render-only polish/dragon_fight_polished.blend --out polish
```

**Result:** the biggest jolts drop by up to 85% (storm dragon's first impact 193 -> 28 cm, flurry 455 -> 148, launch 394 -> 86; fire dragon's strike 100 -> 38), the two skins never cross (before: 3,062 crossing pairs), nothing goes through the rock, all seven blows land within 5 cm and the feet stay 0.6 to 1.2 cm above the rock. Numbers in [polish_checks.txt](examples/dragon_fight/polish_checks.txt) and [polish_jolts.json](examples/dragon_fight/polish_jolts.json), what is still rough in step 26 of [docs/BUILD_LOG.md](docs/BUILD_LOG.md), lessons 69 to 80 in [docs/DRAGON_LESSONS.md](docs/DRAGON_LESSONS.md).

## Look dev: skin, horns, eyes and fur (first add-on of the bundle)

![Fire dragon: close-up sheet above, our look below](examples/lookdev/compare_fire.jpg)

![Storm dragon: close-up sheet above, our look below](examples/lookdev/compare_storm.jpg)

The two dragons now have their skin. The tools are Blender's own where they fit (3D Print Toolbox for the mesh cleanup, Minimum Stretch for the paint atlas, the Essentials hair node groups for the fur, the compositor's Glare for the glow) and our own add-on, [addons/obe_dragon_skin](addons/obe_dragon_skin/README.md), where nothing did: a UV laid out by the rig so scales keep one size and point down the body, node groups for scales with glowing cracks, belly plates and eyes, presets for both dragons, fur strands that ride the rig, and a bake to images for a weak GPU. It installs in Blender 4.2+ as an extension (Object > OBE Dragon Skin).

```
OBE_PRINT3D_PATH=/path/to/blender-addons python models/lookdev.py --blend dragon_fight_polished.blend --out lookdev
python models/lookdev_preview.py --blend lookdev/dragon_fight_lookdev.blend --sheets SHEETS_DIR --out lookdev/preview --turntable 36 --fight-frame 293
```

The scene diff against the polished fight lists only the new fur, the cleaned fire dragon mesh and the materials: the motion is untouched. What is still rough is in step 27 of [docs/BUILD_LOG.md](docs/BUILD_LOG.md), lessons 81 to 88 in [docs/DRAGON_LESSONS.md](docs/DRAGON_LESSONS.md).

## Look-alike check: does it look like the sheet?

![Fire dragon against its close-up sheet, part by part](examples/look_alike/fire/look_alike_sheet.jpg)

The eye's outline checks said 80 to 90%; a person said about 20%. The new check (`openblendeye/look_alike.py`) puts each close-up of a character sheet beside the same view of our model, lines them up and scores how alike they look: DreamSim (a likeness model trained on people's judgments) for the overall look, DISTS and our own tile score for surface detail, Lab histograms for colour. Each part gets a score, a likeness and a note on what is most different. Likeness is measured from "another character in the same style" (0%) to the sheet itself (100%): today the fire dragon is 20% and the storm dragon 18%.

```
python -m openblendeye.look_alike prepare --layout fire_closeup.json --sheet fire_closeup_sheet.png --renders renders --variant gray=gray_ --out la/fire
python -m openblendeye.look_alike other la/fire --from la/storm
python -m openblendeye.look_alike_net la/fire
python -m openblendeye.look_alike score la/fire
```

Details and the numbers for every part are in step 28 of [docs/BUILD_LOG.md](docs/BUILD_LOG.md), lessons 89 to 94 in [docs/DRAGON_LESSONS.md](docs/DRAGON_LESSONS.md).
