# OpenBlendEye build log

This is the whole build written up in one place: what each part of the eye does, and every step
we took to get here, in order. It is updated after each new step.

OpenBlendEye gives Claude eyes in Blender. Claude builds a scene with Python (bpy), and the eye
renders it, measures it and checks it, so mistakes are found from pictures and numbers instead
of guessed. Everything here runs on a plain CPU with no GPU: Blender 5.3.1 as a Python module
(`pip install bpy==5.3.1`, Python 3.13), with numpy and Pillow. On Linux without a desktop it
also needs Mesa's software OpenGL (see the README).

All work is on the branch `claude/project-thread-hwt7vy`. The inside detail eye and the Deep Detail
Check (steps 14 and 15) were built on `claude/project-thread-ekydb5` and merged back into it.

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

## 7. Turnaround eye (360 views into one shape)

**What it does:** takes photos from all round a subject (a turntable, a walk-around, frames of a
turning video) and puts them together into one 3D picture, so each side of the photo set is
mapped to where it belongs. Photo sets are never perfect, so it:

1. **cuts the subject out** of every photo (a smooth backdrop is fitted and whatever stands out
   from it is the subject);
2. **uses landmarks**, the same points marked in every view where they show (beak tip, an eye,
   the ends of a perch), with a gridded sheet and close-ups to read their pixels by eye;
3. **finds every camera**: turn, height, distance, tilt and framing per view, one shared lens, and
   every landmark's 3D position, all together (bundle adjustment). Where each camera stood is
   reported from the subject's middle;
4. **fixes imperfect shots**: tilt, zoom and off-centre framing are part of each camera (framing as
   a cropped photo, or as a pan for screenshots of a 3D viewer). A view whose points still
   disagree with the rest (the subject moved, a bad frame) is flagged and left out, a view whose
   turn is out of order is flagged, and a view with too few points is left out;
5. **carves the shape** the outlines allow (a visual hull of small cubes). A view cuts past the edge
   of its frame only where the subject doesn't reach that edge. While carving it counts how much
   each view alone would cut away; a view that cuts far more than the rest, with another view
   close by that keeps it, has a wrong outline or a moved subject and is flagged too;
6. **checks all round**: the carved shape is drawn from every solved camera and its outline
   compared with each photo (overlap per view and overall), on a contact sheet, a map of the
   cameras from above, and gray renders of the shape from new angles, top included.

**Run it:**

```bash
python tests/test_turnaround.py
python examples/bird/run_bird.py
```

**Outputs:** `cameras.json` (cameras, stations, 3D landmarks, flagged views, scores), `hull.obj`,
`contact_sheet.png`, `cameras_top.png`, `hull_views.png`, `run.txt`.

**Limits:** a carved shape is always a little too big: it can't see into hollows or under the
subject when every camera is above it, and a side no photo looks at stays uncut. Landmarks are
marked by hand. The lens can't be read from a set where the zoom changes and the points are few,
so it can be held at a known value. No scipy or OpenCV, only numpy and Pillow.

## 8. Model rounds against a turnaround (the gray macaw)

**What it does:** checks a model built from photos taken all round a subject, using the cameras the
turnaround eye solved. Each round it:

1. **draws the model from every solved camera** and compares its outline with the photo's cut-out:
   overlap per view and overall, and where the model is too big (red) or too small (blue);
2. **fits the shape numbers to the outlines** if asked (a coordinate search over about 40 numbers:
   body thickness by side, neck, head size and turn, beak, wings, tail, how the bird sits on the
   perch, stand sizes), with the views the eye left out counted lightly as a check;
3. **runs the eye's checks**: pokes between parts that should only lie side by side, every
   attachment touching (beak and eyes in the head, wings, tail and legs in the body), one piece,
   each foot's toes on the perch, and left/right symmetry (stand as built; wings and legs built
   square on the perch, since the real bird sits a little turned and leaning);
4. **sets real size** from a known length (here the species' length, beak tip to tail tip).

**Run it:** `python models/check_macaw.py [--fit N]`.

**Outputs:** `checks.txt`, `checks.json`, `macaw.blend`, `macaw_preview.png`, `macaw_views.png`,
and the refit numbers in `examples/macaw/params.json`.

**Limits:** outlines can't see hollows or anything inside the silhouette (the wing's lie on the
body, the face), so those come from plain anatomy and close-up gray renders checked by eye; and
a side no photo looks at is only as good as its neighbours.

## 9. Pedestal masking, a known backdrop and a carved skin (the gray lion)

**What it does:** three additions for a subject on a stand, photographed in a 3D viewer.

1. **A known backdrop:** `turnaround.cut_out(rgb, ..., backdrop=(r, g, b))` cuts the subject out
   against a flat backdrop colour that is given, instead of one fitted to the photo. A dark bronze
   lion on the viewer's dark backdrop was half lost by the fitted one.
2. **Pedestal left out of the score:** the stone block (from its marked corners, grown a little
   and carried below its foot) and the ground plate (its height read off the carved shape) are
   masked out of both the photo's outline and the model's before they are compared, so the model
   is scored on the animal only.
3. **The carved skin as the body:** the carved shape's own surface above the belly line is meshed,
   smoothed and kept as the body, then pulled in along its normals where the photos say (separately
   at the neck end and the rump end, top, sides and belly). Parts the outline can't see (face,
   mane locks) are built on top of it, and legs, paws and tail are built on their own.

The checks for a four-legged animal add: the two front legs and the two hind legs standing apart
all the way down, every paw's sole on the plate and none sinking, the tail clear of the hind legs
and paws, and the legs mirror images, built square on the midline.

**Run it:** `python examples/lion/run_lion.py`, then `python models/check_lion.py [--fit N]`.

**Outputs:** `checks.txt`, `checks.json`, `lion.blend`, `lion_preview.png`, `lion_views.png`, and
the refit numbers in `examples/lion/params.json`.

**Limits:** the carved skin keeps some roughness where the photos disagree (under the belly), and
between legs that hide each other the shape comes from the leg builder, not the photos.

## 10. Inside detail eye (depth, shading and regions inside the outline), with a camera tune-up

**What it does:** checks the detail inside a model's outline against photos from all round, in
four parts (`openblendeye/inside.py`):

1. **Point matcher:** for each spot inside the subject in a photo, a plane sweep along its ray
   (from just in front of the carved shape to well behind it) compares the small colour patch
   round it with the neighbouring photos (normalised cross-correlation, best two of up to four
   neighbours, sub-step refinement). Confident depths are kept only if a neighbour's own
   measurement agrees.
2. **Depth guess:** a small free monocular depth network (MiDaS v2.1 small, MIT, ONNX on CPU)
   guesses relative depth from one photo. It is scaled to the matched depths (1/depth as a line
   of the guess, robust fit), pulled onto the matches nearby, and fills only gaps that have
   matches round them. Its miss on matched spots it was not fitted to is reported.
3. **Shading check:** the model is lit to match each photo (first-order spherical harmonics fitted
   to the photo's brightness over the model's normals); light and dark patches are compared as
   fine detail (log brightness minus its blur), as a correlation and a strength ratio.
4. **Detail score per region:** each measured spot falls in a region of the model; per region:
   measured share, share within the depth tolerance, median miss, which way the model is off,
   shading match and strength, a score out of 100 and a verdict in plain words.

For hair: the mane's volume (depth), clump size (the blob scale where light and dark are
strongest) and streak direction (structure tensor), compared with the model and written as 3D
flow arrows (`flow.json`) for Blender hair curves.

**Camera tune-up** (`openblendeye/cam_tune.py`): matching needs cameras right to about a pixel. It
finds corner points in each photo, matches them in the neighbouring photos near where the carved
shape predicts (kept only if clearly best and matching back lands where it started), and moves
all cameras together (Levenberg-Marquardt, robust weights) until each pair's rays meet, with a
pull back that holds the set's size and place (pairs alone don't fix how far apart cameras are).

**Run it:** `python examples/inside_eye/run_lion_inside.py`.

**Outputs:** `inside_report.txt`, `inside_eye.json`, `flow.json`, `tuned_cameras.json`,
`inside_eye_depth.png`, `inside_eye_regions.png`, `inside_eye_shading.png`.

**Limits:** matching needs texture and good cameras; the shading check can't tell a carved fold
from a dark stain, so a blotchy patina lowers every shading match; the depth guess isn't trusted
far from matches; sides few photos see are measured least.

## 11. Deep Detail Check (each small part zoomed in)

**What it does:** scores each small part of a gray model on its own (`openblendeye/deep_detail.py`).
For each part (a set of labelled triangles, plus any landmarks marked for it) and each photo: the
part is found through the solved camera (only where it is the nearest surface), a square box
round it is cut from the photo and enlarged, and the gray model is rendered at that zoom from the
same camera, lit like the photo. Per view it measures shape (local outline overlap, weighted round
the part), place (how far the part's light and dark pattern must slide to sit on the photo's, by
masked correlation; a slide counts only if it clearly beats staying put and doesn't spoil the
outline) and detail (light and dark match inside the part). Score per view = 100 x shape² x place
x (0.5 + 0.5 x detail); the part's score is the median over the views that see it; slides from the
surest views are put together into one 3D move. Worst parts first, with a close-up sheet.

**Run it:** `deep_detail.check(views, model, parts, scale)` (the lion run above does the face and
the four paws).

**Outputs:** the report (worst first, each part's verdict and move) and `deep_detail.png`.

**Limits:** gray models only (no textures, hair or clothes); a part only a couple of photos see
gets a shaky score; a part whose photo is blurred or dark (paws in the plate's shadow) scores low
on detail whatever the model does.

## 12. Views that don't agree (the generated lion sheet)

**What it does:** three additions for a turnaround drawn by an image model, where each view is
drawn on its own and they don't quite fit one solid subject.

1. **Camera height held near a guess:** `turnaround.solve(..., el_abs_sigma=s)` holds every
   camera's height near `init_el` itself, not only near the others'. When all marked points lie
   nearly on one plane (four paws on the ground), looking from above and from below explain them
   almost equally, and without it the solve chose below.
2. **The bar is what the views allow:** the shape carved from all the views (no misses) is the
   most any one shape can agree with them, so its own match per view is stored with the shape
   (`guide_overlap`) and is the bar the model must reach. The bronze lion's fixed 85% bar stays
   for photos of a real object.
3. **A smooth torso:** when few views see the torso's sides, the carving is a box of flat cuts.
   With `round=1` in `lion.P` the torso is a loft through the carved sections with each outline
   kept to its first two rounds (an oval), its width, depth and rump fitted to the outlines, and the
   carved skin is kept only for the head and mane, its back edge drawn in under the torso.

The leg check also stops just under the chest when the chest hangs lower than the elbow, so a
deep chest is not taken for two legs touching.

**Run it:** `python models/fit_lion_gen.py`, then `python models/check_lion.py --example lion_gen`.

**Limits:** a rigid model can't follow a drawing that moves (a head turned toward the viewer), and
views that solve in the wrong place leave parts of the subject unseen.

---

## 13. A human template and a one-command recipe (the gray human)

**What it does:** turns a turnaround of one person into a gray human with one command, and keeps
what the first person taught as defaults so the next one needs no fix rounds.

1. **The template** (`models/human.py`, with `human_body.py`, `human_head.py`, `human_shoe.py`):
   body, legs and arms lofted through slices of the carved shape (rays per slice, a smooth curve
   fitted round them, smoothed along the part); the head carved finely, with the cap's crown
   filled out to a dome; a face carved into it (sockets, brow, cheeks, lips, chin) with eyeballs,
   almond lids and a nose; ears standing off the head with a rim, a ridge and a lobe; five-finger
   hands set on the forearm's line; a hoodie with a hood, pocket and drawstrings; cargo shorts;
   high-top sneakers whose shaft wraps the ankle and flares into the sole. All joined into one
   skin by a 1.5 mm voxel remesh. Each piece's shape is a knob in `human.P`.
2. **The recipe** (`models/make_human.py`): solve the cameras and carve (`run_human.py`), tune the
   cameras and carve strictly, place the marked points again with the tuned cameras
   (`fit_human.py`), carve the head, hands and feet finely (`fit_human_fine.py`), build, and gate.
   `OBE_HUMAN`, `OBE_HUMAN_PHOTOS` and `OBE_HEIGHT_M` point every step at another person.
3. **The gate** (`models/check_human.py`): outline match in every view, the inside eye's regions
   (face, head, hoodie, forearms, hands, shorts, legs, shoes) and the Deep Detail Check on the
   face, ears, hands and sneakers, plus Blender checks (one skin, soles on the ground). It tries
   half of a small Deep Detail move once and keeps it only where the part's score rose.
4. **The lessons** (`docs/HUMAN_LESSONS.md`): each mistake the checks caught on the first person
   and the default that fixes it.

**Run it:** `python models/make_human.py --photos DIR --out examples/NAME --height 1.78`.

**Limits:** the marked points (about 75 clicks for 14 views) are still placed by eye; a person in
other clothes needs those pieces swapped; on soft photo sets the face, ears and hands can't reach
the Deep Detail pass mark.

## 14. Generated character sheets and a bare base body (the stocky man)

**What it does:** takes a turnaround sheet that an image model drew for an invented character and
runs it through the human recipe, building a bare base body that clothes can later go on as
separate pieces. The whole move, from the prompt to the final checks, is written up for replaying
in [CHARACTER_SHEET_GUIDE.md](CHARACTER_SHEET_GUIDE.md).

1. **The prompt** (in the guide): exactly 8 views at 45 degrees in a named order, one ground and
   head line, an orthographic chest-height camera, an A-pose with fingers apart, a plain gray
   background, matte skin, no labels, a bare body in tight briefs.
2. **Orthographic sheets** (`--ortho` in `make_human.py` and `run_human.py`, `OBE_ORTHO=1`): the
   360 eye uses a long fixed lens with level cameras and holds each view's turn near its step
   (`az_sigma` in `turnaround.solve`, 3 degrees); the camera tune-up is skipped, since on drawn
   views it pulls the cameras apart.
3. **The bare outfit** (`"outfit": "bare"` in a person's `params.json`; `models/human_bare.py`):
   no cap, hoodie, shorts or sneakers; a waistband and leg hems for the briefs; bare feet with
   five toes; a beard layer; the brow placed from the nose; a neck column that the torso's top
   closes onto as a slope; bare arms grown to the outlines. The hoodie outfit stays the default.
4. **Any height and view count**: the fine carve's head box and the head's profile search scale
   with the height; the check names parts by outfit, crops round the figure and lays out any
   number of views.

**Run it:** `python models/make_human.py --photos VIEWS --out examples/NAME --height 1.65 --step 45
--ortho --az-sigma 3`, after cutting the sheet (`examples/stocky/split_sheet.py`) and marking the
points.

**Limits:** the head carves blocky from 8 level views; the briefs read like shorts' hems; creases
where the arms and feet meet the body; drawn hands and feet are too small for their detail to be
matched.

---

## 15. A dragon template, a recipe and a gate (the fire dragon)

**What it does:** builds a gray winged western dragon from a drawn 8-view turnaround sheet. A
dragon's carve is a blob (no top view, and the wings fill the space above the back), so unlike a
person it is not lofted through the carve's slices. It is a template of parts fitted to the
outlines:

1. **The template** (`models/dragon.py`): a spine tube from the snout through the neck, body and
   tail, with its own width and depth at 10 places; a head with jaw, brow and frill; two horns;
   blade spikes along the neck, back and tail; four legs that grow from deep inside the body,
   with feet, toes and claws; two bat wings (arm and finger bones, membranes as 3 cm shells); and
   a spade. Every shape is a knob in `dragon.P`. The parts are joined into one skin by a voxel
   remesh; crumbs are dropped and nothing sits under the ground.
2. **The fit** (`models/check_dragon.py`): coordinate rounds over the knobs, then moves of whole
   parts (a wing, a leg, the neck, the chest), on the score mean + a quarter of the worst view,
   minus a shape penalty that keeps it a dragon (smooth spine and widths, a tail that tapers,
   knobs near their defaults) inside bounds for each place along the body. `--full` fits on the
   full-size outlines, `--focus` scores only boxes round some marks (used for the horns). A new
   dragon starts from the fire dragon's fitted knobs.
3. **The gate** (`models/gate_dragon.py`): one skin in Blender and its checks (one piece, four
   feet on the ground, left and right mirror images), the outline check, the inside eye and the
   Deep Detail Check (head, horns, wings, feet, tail and spade, each move given in words), the
   pictures and the .blend.
4. **The recipe** (`models/make_dragon.py`): cut the sheet, 360 eye in drawn-sheet mode, frame
   and strict carve, fit, gate, in one command.

**Run it:** cut the sheet and mark the points (`examples/dragon_fire/landmarks.json` shows how),
then `python models/make_dragon.py --sheet SHEET.png --example NAME --length 6.0`.

**Limits:** when the drawn views disagree, as they do about the fire dragon's wings, the fit stops
well below the carve's score; the inside eye can't measure drawn shading; fine detail (scales,
teeth, wing fingers) is out of reach at about 270 pixels a view. Lessons in
[DRAGON_LESSONS.md](DRAGON_LESSONS.md).

---

## 16. A long-dragon template (the storm dragon)

**What it does:** builds a gray long, serpent-like dragon (Chinese-style, no wings) from a drawn
8-view sheet with the same steps and gate as the fire dragon. The template is a second kind,
chosen from the marks (foot midpoints foot_F and foot_H make a long dragon) and recorded in
shape.json, so the fire dragon builds exactly as before:

1. **The template** (`models/long_dragon.py`): a spine tube through 12 places from the head
   through an upright neck and a body in a shallow S-wave to the tail; the head (shared with the
   winged dragon); branching antlers; long whiskers; a short beard; four short legs grown from
   inside the body; and fur as pointed locks (a mane down the back, a ruff round the head, chest
   fur, the tail's tuft).
2. **The frame** (`models/fit_dragon.py`): the dragon's middle plane fitted through every midline
   mark, tipped so both feet sit on the ground.
3. **The cut** is a setting: `--cut 8` for a pale, furry dragon on a light backdrop.

**Run it:** `python models/make_dragon.py --sheet SHEET.png --example NAME --length 10 --cut 8
--full`, after marking the points as `examples/dragon_storm/landmarks.json` does. Lessons 19 to 28
in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

## 17. Rigs, a skin check and blocking (the dragon stare-down)

**What it does:** puts bones in the gray dragons, tests the rigs on extreme poses, and blocks the
first beat of the dragon fight with key poses, cameras and a rough preview.

1. **The rigs** (`models/rig_dragon.py`): bones placed from the template's own knobs, so every
   joint sits where its part was built. The fire dragon: 68 bones (58 deform): root, body, four
   neck bones, head and jaw, seven tail bones and the spade, IK legs with poles and feet that stay
   put, and wings with an arm, a forearm, four two-bone fingers and a thumb, so the membrane fans
   open and shut. The storm dragon: 65 bones: a 28-bone spine, head, jaw, three bones in each
   whisker, the tuft and IK legs riding on the spine. Skin weights are Blender's bone heat.
2. **The pose tools** (`models/pose_dragon.py`): aim, turn and move bones in world terms, mirror to
   the other side, open the jaw, and lay the long dragon's spine along any path (`path_pose`:
   bones keep their length and the body never rolls about itself).
3. **The skin check** (`openblendeye/skin_check.py`): on any posed skin, stretch and squash of every
   edge, collapsed triangles and skin crossing itself, each with the bone that owns it, and a
   heatmap (red stretch, blue squash, magenta crossing). `pose_dragon.py` runs it on seven fire
   poses and five storm poses.
4. **Blocking** (`models/stare_down.py`): the set (a jagged gray peak with a flat top, a sea of
   clouds, a dusk background), both rigs, three cameras bound to timeline markers, the key poses,
   and the checks the shot needs: feet on the rock from the posed skin, the collide eye on rock
   and skin, skin crossing itself at each key, the motion eye for pops and sliding, how readable
   the wings are in the camera, and whether the storm dragon floats. Then a Workbench preview,
   an mp4 and a contact sheet.

**Run it:** `python models/rig_dragon.py --example dragon_fire --blend fire_dragon.blend --out
fire_rig.blend` (and `dragon_storm`), `python models/pose_dragon.py --blend fire_rig.blend --out
DIR --pictures`, then `python models/stare_down.py --fire fire_rig.blend --storm storm_rig.blend
--out DIR --render`. Lessons 29 to 44 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

5. **The rig fix** (`models/fix_dragon_rig.py`, step 22): run after `rig_dragon.py`. It cuts a mouth
   along the lip line with a lining inside, and on a winged dragon builds the fingers and membranes
   again as clean pieces weighted by where they sit between the fingers. The skin check now leaves
   out pairs that already cross at rest, counts pairs at a joint apart, and measures no edge as
   shorter than 1 mm. Lessons 45 to 53.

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

**Commit:** 288a113 (with step 9).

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

**Commit:** 288a113.
**Images:** `/mnt/project-files/open-blend-eye/flower/` (lily_preview.png, lily_side_by_side.png,
lily_before_after.png, lily_reference.png), and `examples/lily/`. Full log: `examples/lily/LOG.md`.

## Step 10: the turnaround eye

**Goal:** turn a set of photos from all round a subject into one consistent 3D picture, so each
side is mapped to where it belongs even when the shots are tilted, zoomed, off centre or the
subject moved (feature 7 above). The bird model itself waits for its own go.

**What happened:** built `openblendeye/turnaround.py` and its test (`tests/test_turnaround.py`). The
test renders a bird-like figure on a perch from 12 cameras going round it, each a few degrees
off, one tilted 6 degrees, zoom changing by up to 25% and the subject drifting off centre. In
frame 7 the bird turns its head and tail; in frame 10 the cut-out loses the tail. The eye flags
frame 7 by its landmarks and frame 10 by its outline and nothing else, finds every other camera
within 0.6 degrees of turn, 0.7 of height, 0.7 of tilt and 0.5% of distance, finds the lens
within 1 mm, carves a shape that holds 99.7% of the true figure (within one cube) and covers
every good view at 86% to 91% overlap, and gets the real size from the perch within 1%.
Along the way the eye's own mistakes were: camera turns 5 to 8 degrees off at first, because a
framing shift and a move of the whole set look alike in the raw numbers (fixed by measuring
where cameras stood from the subject's middle and marking points off the middle line); the
cut-out finding nothing on a non-convex shape and filling the real gap between tail and stand
(both fixed); and a flag rule that took a view for wrong when it was simply the only one looking
from its side (fixed: such a view is noted, not flagged).

**Commit:** 17e39a5 (with step 11).

## Step 11: the turnaround eye on a real macaw

**Goal:** run the eye on 11 screenshots going round a museum scan of a blue-and-yellow macaw
("Blue and Yellow Macaw (Ara ararauna)" by The Watt Institution, CC BY 4.0, via Sketchfab), with
no top view and the tail running off the bottom of the back views.

**What happened:** 53 points marked by eye (perch ends, the stand's knob and foot ring, the white
museum tag, beak tip, eyes, wing tips). Two things only the real photos showed: the viewer frames
by panning, not by cropping, so pan framing was added (worked out for the most off-centre view,
cropped framing would put the bird's edges up to about 27 pixels off); and outside a frame's
edge the eye had been keeping cubes that only one or two views could see, so a view now cuts
past its frame's edge wherever the bird doesn't reach that edge. With that, the tilt and height
held steady (the viewer can't tilt) and every view allowed to cut, the overlap went from 72% to
89%.

**Result:**
- Cameras: 8 views solved and used, landmarks within 1.3 to 4 px. The views are not 30 degrees
  apart as the file names say: the second photo is already about 85 degrees round, and the rest
  follow in order.
- Flagged: turn_07 (its outline disagrees with turn_06, ten degrees away, so one of the two is
  off; their only points are on the stand and one wing tip). Left out: turn_04 (one point) and
  turn_05 (two points, checked only), because from behind the tail hides the stand and the head
  shows no clear point.
- Shape: 89% outline overlap on average over the used views, worst 83% (turn_06, alone on the
  back right). The views it didn't use match at 73%. Side views are close; the back is the weak
  part, carved by few views.
- Lens held at 35 mm: the outline match is the same within 1% from 30 to 55 mm, so these views
  can't pin it. No real size: no length on the bird or stand is known.

**Commit:** 17e39a5.
**Images:** `examples/bird/` (contact_sheet.png, cameras_top.png, hull_views.png, run.txt,
cameras.json, hull.obj) and `/mnt/project-files/open-blend-eye/bird/` (turnaround_contact_sheet.png,
turnaround_cameras_top.png, turnaround_shape_views.png).

## Step 12: the gray macaw

**Goal:** build the macaw from the turnaround photos as a gray 3D model, geometry only: head, hooked
beak, eye, cheek area, neck, body, folded wings with primary tips, long tapered tail, legs and
zygodactyl feet gripping the perch, and the stand. Look at the photos every round, use the solved
cameras for the 8 good views and the carved shape only as a guide, and set real size from the
species (85 to 90 cm).

**What happened:** four rounds (see `examples/macaw/LOG.md`).
- Round 1, first build from the carved sections and plain anatomy: 77.8% overlap, worst 66%. Back
  too low in the side views, head small, tail short and thin, wing tips sticking out.
- Round 2, fit to the outlines: 84.1%. Gray renders showed plate-like wings, a faceted body and
  primaries forking out behind the bird; the wing-tip landmarks sat behind the carved shape, so
  they were bad points and the real tips lie on the tail.
- Round 3, wings rebuilt as feathers lying on the body, smoother body, refit: 84.2%, worst 73.5%.
  The eye caught wing tips poking the body by 0.3 mm and a symmetry check fooled by the spine
  sitting off the stand's middle.
- Round 4: the photos behind the bird asked for it to sit 1.8 degrees turned and 1.2 degrees
  leaning; stand sizes, bigger head; close-ups showed the beak's deep base hidden in the face and
  toes like thin hoops, so the beak stays deep further out and the toes are thicker and splay
  apart. Two faults in the checks were fixed: saved numbers overriding new geometry, and leg
  symmetry counting the bird's lean. Also gray renders after a collision pass came out x-ray
  (fixed in `photo_ref.render_gray`).

**Result:** 85.5% outline overlap over the 8 used photos, worst 77.7% (turn_06, back right);
check-only views 80.5% and 71.9%. No problems: no pokes, all 10 attachments touching, one piece,
every toe 0.17 mm from the wood, stand, wings and legs mirror images. 87.5 cm beak tip to tail
tip, 61.9 cm tall, 21.2 cm across the folded wings, on a 22 cm disc. The back is the weak part;
the specimen's tail is short for the species, so at that length its body and head are large.

**Images:** `examples/macaw/` (macaw_preview.png, macaw_views.png, macaw_before_after.png,
checks.txt, LOG.md) and `/mnt/project-files/open-blend-eye/bird/` (the same three pictures).

## Step 13: the gray lion

**Goal:** find a full four-legged animal with photos from all round, and copy it as a gray model
the same way as the macaw: solve the cameras with the turnaround eye, use the carved shape as a
guide, cut away the pedestal, set a real size, and check from every view in rounds until clean.

**What happened:** the photos are 15 turntable screenshots of August Gaul's bronze lion in Poznan
(Enlil Scan, CC BY 4.0). The eye needed the backdrop's colour to cut the dark bronze out; then it
solved 14 cameras and flagged the view from straight behind, with the carved shape matching the
used views at 93%. Six rounds (see `examples/lion/LOG.md`):
- Round 1: torso lofted through the carved sections, built head, legs, paws and tail, fit to the
  outlines: 85.3%. The front legs poked each other at the paws, the hind legs too, the tail root
  sat inside a haunch, and the head was turned the wrong way.
- Round 2: paws kept on their own side, room for the tail, tail pushed back, head turn fixed:
  86.5%, the same pokes shallower.
- Round 3: leg sides kept off the middle, legs merged with the body into one skin, soles laid on
  the plate: 86.7%. Two faults in the checks themselves (metres compared with millimetres, and a
  symmetry measured off-centre).
- Round 4: checks fixed, 0 problems, but the body read as a plain tube.
- Round 5: the body rebuilt from the carved skin, carved mane locks: 86.9%, but the face was buried.
- Round 6: skin pulled back over the face, face built from whisker pads, nose bridge, nose and
  chin, locks kept off it: 86.8%, 0 problems.

**Result:** 86.8% outline overlap over the 14 used photos, worst 81.4% (turn_01); the three back
three-quarter views are around 82%, and the flagged view from behind 57% as a check. No problems:
no pokes, all attachments touching, one piece, front legs at least 24 mm apart and hind legs 23 mm,
all four paws on the plate, tail 25 mm clear, legs mirror images. Scaled to a big male lion
(the source gives no size): 1.95 m nose tip to tail root, 2.23 m to the end of the tuft, 1.26 m at
the shoulder, 60 cm across, head turned 12 degrees to its right as in the photos.

**Images:** `examples/lion/` (lion_preview.png, lion_views.png, lion_before_after.png, checks.txt,
LOG.md, and the eye's contact_sheet.png, cameras_top.png, hull_views.png) and
`/mnt/project-files/open-blend-eye/animal/lion/` (the same three pictures).

## Step 14: the inside detail eye

**Goal:** an eye that checks the detail inside the outline (outline-only checks can't see a flat
face or a lumpy mane): a point matcher with triangulated depth, a free CPU depth model for the
gaps, a shading check, a score per region, and hair as volume, clumps and flow only. Test it with
planted errors, then measure the gray lion with it (no fixes).

**What happened:**
- The test (a textured, muscled sphere, 12 cameras, planted errors: a missing nose bump, a bulge,
  shallow folds missing on one side) passed on depth first time: median miss 0.002 where a pixel
  is 0.013. The shading check first read the painted texture as detail everywhere; a finer detail
  band and finer texture fixed it. The depth guess missed by 0.10 in the gaps; it now fills only
  gaps with matches round them (miss 0.017).
- The depth model: Hugging Face was blocked from here, so MiDaS v2.1 small comes from its GitHub
  release (MIT).
- On the lion the first run said every region sticks out by 5 to 10 cm. The cause was the
  cameras: solved from hand-marked points, they were 2.6 px off, enough to put every matched depth
  centimetres off the same way. The camera tune-up (1602 automatic matches) brought them to 0.4 px,
  and the lion's own outline match went up from 86.8% to 88.7% with the tuned cameras, a sign
  they are closer to the truth. Its own test plants camera errors and checks the depth miss drops
  from 0.086 to under 0.01.

**Result on the gray lion:** The camera tune-up took the cameras from 2.6 px off to 0.4 px (1602 matches), and the model's outline match rose from 86.8% to 88.7% with them. With 2 cm as the bar, no region passes. Scores: hind legs 28, front legs 23, belly 17, mane 12, tail 5, back and flanks 3, face 2 (30% to 50% of each region measured). The model sticks out past the bronze's surface on the back and flanks by about 9.7 cm (median), likely because only the photos from the front and from behind show the body's width in outline and the one from behind was left out; the tail by 4.8 cm, the belly 4.2 cm, the mane and hind legs 2.2 cm, the front legs 9 mm. The face has wrong bumps and hollows (median miss 5.8 cm). Every region's shading is flatter than the photo (match 0.00 to 0.22): the bronze's carved folds, muscles and mane locks are missing from the gray model, though the patina's stains also pull these numbers down. The mane's clumps are the right size (about 11 cm on both), but its streaks run across the photo's (agreement -0.17).

**Commit:** 7240457 (with step 15), on `claude/project-thread-ekydb5`. **Images:**
`examples/inside_eye/` and `/mnt/project-files/open-blend-eye/animal/inside_eye/`
(inside_eye_depth.png, inside_eye_regions.png, inside_eye_shading.png).

## Step 15: the Deep Detail Check

**Goal:** a separate, general check named Deep Detail Check that finds each small part in the
photo and on the model, zooms in close, scores each part on its own and reports the worst; gray
models only; tried on the lion's face and paws.

**What happened:** the test figure (body, head, nose, ears, paws with toes) has a moved nose, a
small left ear and a toeless left paw, while the whole outline still matches 98.5%. Early runs
found no nose slide (the head's outline pulled the match to zero), then false paw slides; a
masked template, a gain test and an outline guard (with the nose's old spot filled in) fixed
them, and the 3D move is now put together from the surest views only. Final: nose 25 (wrong
place, move found within 0.026 of the planted one), small ear 39, toeless paw 63, good parts 77
to 85, worst first.

**Result on the lion:** Every part is below the pass mark of 70: back left paw 37, face 38, back right paw 39, front left paw 41, front right paw 49. All five have the outline off in close-up (80% to 87% local overlap, against 88.7% for the whole lion) and light and dark that don't match (the gray face's built features against the bronze's, and paws in the plate's shadow, where the photos show little). The back left paw is also in the wrong place: it would move about 1.9 cm up, to its left and back to sit on the photos.

**Commit:** 7240457. **Images:** `examples/inside_eye/deep_detail.png` and the same in
`/mnt/project-files/open-blend-eye/animal/inside_eye/`.

## Step 16: the gray lion from a generated sheet

**Goal:** Baibhav made a 12-view lion turnaround with an image model and asked for a model from
it with everything we have now. He also agreed that outlines alone are not enough, so an eye that
sees inside the outline comes next (not part of this step).

**What happened:** the sheet was cut into 12 views (`split_sheet.py`), and paws, noses and eyes
were marked. The eye's first solves were wrong (cameras looking from below, a shape loose beyond
tight frames); holding the camera heights and roomier frames fixed that. It used 8 views and
flagged 3; the labels proved rough (the 210 and 240 views solve beside the 120 view). The guide
was carved again with the front view added, matching the 9 views at 78.8%. Three rounds (see
`examples/lion_gen/LOG.md`):
- Round 1: the bronze lion's builder with a bigger head and the legs' tops as knobs: 80.6%, but
  the torso was a box of flat cuts and the front legs touched.
- Round 2: smooth torso loft, carved skin for head and mane only: 80.3%; a flat cut behind the
  mane, a kink on the rump, and the leg check measuring the chest.
- Round 3: mane edge drawn in, straight spine, check fixed: 80.5%, 0 problems.

**Result:** 80.5% over 9 views, worst 63.3%, against a bar of 78.8% / 61.4% (the guide's own); no
problems: no pokes, one piece, front legs at least 66 mm apart and hind legs 205 mm, paws on the
ground, tail 17 mm clear, legs mirror images. At 1.95 m nose tip to tail root it stands 1.25 m at
the middle of the back and 1.51 m at the top of the mane. The bronze lion matched its photos
better (86.8%, worst 81.4%) because real photos of one object agree with each other; these
drawings don't.

**Images:** `examples/lion_gen/` (lion_gen_preview.png, lion_gen_views.png,
lion_gen_before_after.png, checks.txt, LOG.md, and the eye's contact_sheet.png, cameras_top.png,
hull_views.png) and `/mnt/project-files/open-blend-eye/animal/lion_generated/` (the same three
pictures).

## Step 17: the gray human

**Goal:** Baibhav asked for a gray human from a 14-view scan of a man in an A-pose (OverseerThuror,
Sketchfab, CC BY 4.0), "as realistic as possible", "like carving a real human being", using the
360 eye, the inside eye and the Deep Detail Check. Then: "this is the one time we are doing", so
the learning had to become pre-made steps that make a second person much faster, with the checks
as a final gate rather than every time.

**What happened:** the inside eye and the Deep Detail Check were merged in from
`claude/project-thread-ekydb5`. The eye solved the 14 cameras and carved him; the camera tune-up,
a strict carve and a fine carve of the head, hands and feet followed. The template was built and
improved in rounds, with stage pictures shown to Baibhav along the way (`human_first_build.png`,
then `human_v2.png` to `human_v5.png` in the project files):
- First build: a rough clay stage, 90% / 89% / 92% outline match front, side and back.
- v2: marked points placed again with the tuned cameras (they were 4 cm off), smooth skin, cap
  brim, face, ears and five-finger hands: 93% / 92% / 93%.
- v3: hands bent down at the wrist, thumb along the hand, cap crown as a dome: 94% / 93% / 94%.
- v4: hood on the back, rounder face, broader nose, sneaker collars.
- v5: real high-tops, almond eyes with lids, a 1.5 mm skin so the eyes survive the join.
- Final: ears standing off the head with a ridge, knuckles and a rounded palm, then the whole
  thing run through the new one-command recipe.
Every mistake the checks caught is in `docs/HUMAN_LESSONS.md` (20 lessons) and is now a default.

**Result:** 92.5% over 14 views (worst 88.8%) against the carved shape's own 94.0%; 1.78 m; one
skin, no Blender problems. Deep Detail: face 55, ears 18 and 49, hands 35 and 32, sneakers 47 and
43 (pass 70). The recipe ran from the build to the final gate in 13.5 minutes; from new photos
it is about 20 minutes of machine time plus marking about 75 points by eye, against about three
hours of fix rounds for this first person.

**Images:** `examples/human/` (human_preview.png, human_compare.png, human_before_after.png,
human_views.png, human_inside_depth.png, human_inside_regions.png, human_inside_shading.png,
human_deep_detail.png, checks.txt, LOG.md) and `/mnt/project-files/open-blend-eye/human/` (the same
pictures, the stage pictures and human.blend).


## Step 18: the stocky man from a generated sheet, as a bare base body

**Goal:** the first real test of the human template and one-command recipe, on a different body:
an invented short, stocky, bald man in his 50s with a gray beard, from an 8-view turnaround sheet
Baibhav generated with an image model from a prompt written for it. A bare base body first, with
clothes to come later as separate pieces. Run the recipe as intended, with the checks only as the
final gate, record the time against the estimate (about 20 minutes of machine time and about 75
marked points) and what in the template had to change, and write the whole move up so that a
separate app on OpenBlendEye can replay it.

**What happened:** the sheet was cut into 8 views and 48 points marked. Left free, the 360 eye
placed the drawn views up to 27 degrees off their 45 degree steps and flagged two; holding each
turn within 3 degrees of its step kept all 8 (87.3%). The camera tune-up hurt the drawn sheet, so
it is skipped for orthographic sheets; the strict carve matched 91.9%. The template had no bare
body, so one was added as a switch (`"outfit": "bare"`) and shaped in gray looks: a wider torso
and shoulders for his build, a neck column with the torso sloping into it in place of a square
plate the head part cut into his shoulders, bare feet with toes, a beard, thicker forearms and
hands. Then the recipe ran end to end from the views in 10.1 minutes. Every change is lessons
21-33 in `docs/HUMAN_LESSONS.md`; round by round in `examples/stocky/LOG.md`.

**Result:** 90.3% outline over the 8 views (worst 84.3%) against the guide's 91.9%; 1.65 m (from
the prompt); one skin of 2.8 million triangles, no Blender problems. Deep Detail: face 44, ears 47
and 45, hands 22 and 34, feet 31 and 35 (pass 70). Time: 48 points against about 75; 10.1 minutes
of machine time from the views to the gate against about 20 (7.5 minutes now that the gate skips a
repeated check); a rebuild and gate 5.5 minutes. The new kinds of input cost about 45 minutes of
template work once. Weak: a blocky head, briefs that read like shorts, creases where the arms and
feet join.

**Images:** `examples/stocky/` (stocky_preview.png, stocky_compare.png, stocky_views.png,
stocky_deep_detail.png, stocky_inside_regions.png, checks.txt, LOG.md, REFERENCE.md and the eye's
contact_sheet.png, cameras_top.png, hull_views.png) and
`/mnt/project-files/open-blend-eye/character_stocky/` (the sheet, the views, stocky_views.png,
stocky_compare.png, stocky_preview.png, stocky_closeups.png, stocky_deep_detail.png and
stocky.blend).

The whole move from the prompt to the final checks: [CHARACTER_SHEET_GUIDE.md](CHARACTER_SHEET_GUIDE.md).

## Step 19: the gray fire dragon from a generated sheet

**Goal:** prove that an imagined creature can be modeled from an AI-generated sheet the same way
as the human: a gray, untextured red fire dragon (heavy, western, two bat wings half open, thick
neck and tail ending in a spade, tall spine spikes, two thick horns, about 6 m nose to tail), from
the 8-view sheet Baibhav generated. A learning run with no template, turned into a template and
a one-command recipe for the next dragon, with the checks as the final gate. Big shapes only;
detail comes later.

**What happened:** the sheet was cut into 8 views and marked. The 360 eye in drawn-sheet mode used
7 views and flagged the 135 degree view, which is drawn as a second front-left view. The strict
carve matched 80.6% (worst 71.0%), but as a blob. So a dragon template of parts was written and
fitted to the outlines. The checks caught a neck that swelled into a wedge between the wings,
creased legs, a collar under the head, crumbs, claws under the ground, a bent tail, egg-shaped
shoulders and standing horns; each fix is now in the template (lessons 1-14 in
[DRAGON_LESSONS.md](DRAGON_LESSONS.md)). The fit then stopped near 71% because the drawn views
disagree about where the wings point (lesson 15); last rounds moved it less than 0.1 point.

**Result:** 71.0% outline over 7 views (worst 63.1%) against the carve's 80.6% (worst 71.0%);
6.0 m snout to spade in a straight line (5.57 m along the ground), 3.19 m tall, wings 3.33 m
across; one skin of 721,200 triangles, no Blender problems. Deep Detail 24 to 38 (pass 70); the
inside eye kept too few spots to measure. About 1 hour from the sheet to the gate as a learning run; the recipe then ran from the sheet to the gate in 4.6 minutes (same 71.0%), once the points are marked. Weak: the
wings can't match the side and corner views at once, the chest and neck are slimmer than drawn,
small tail spikes and spade, no fine detail.

**Images:** `examples/dragon_fire/` (pictures/views.png, pictures/preview.png,
pictures/deep_detail.png, final_checks.txt, LOG.md, and the eye's contact_sheet.png,
cameras_top.png, hull_views.png) and `/mnt/project-files/open-blend-eye/dragon_fire/` (the sheet,
the views, fire_dragon_views.png, fire_dragon_preview.png, fire_dragon_deep_detail.png, the inside
eye's sheets, fire_dragon_checks.txt and fire_dragon.blend).

## Step 20: the gray storm dragon from a generated sheet

**Goal:** the second dragon from Baibhav's sheets: a gray, untextured blue storm dragon, a long
Chinese-style dragon (serpent-like, no wings, a slender body in a level shallow S-wave, four short
legs with claws, a tail ending in a fur tuft, branching antlers, long whiskers, a bushy mane and a
short beard, about 12 m long), from his AI-generated 8-view sheet. The fire dragon's template is
for a winged dragon, so the job was to extend the template to a serpent body without changing the
fire dragon, then build, check and record the lessons. Big shapes only.

**What happened:** the fire dragon's cut lost the pale fur and antlers, so the cut became a
setting (8 for this sheet). The feet were marked as one midpoint per pair, since the walking pose
hides which foot is which. The 360 eye used 6 views and flagged the 135 and 225 degree views
(drawn too short). The strict carve set the sheet's best at 82.1%. A frame fitted through every
midline mark replaced the foot line, which had turned the dragon 3 degrees. A new long-dragon
template (`models/long_dragon.py`) was written and fitted; the winged dragon's spine smoothing
fought the upright neck and the S-wave, and was loosened there. The fit reached 75.4% and stopped
(the last round moved 0.1 point); camera nudges gained under a point, so the gap is the drawings
disagreeing. The first gate passed, but the gray model's fur read as beads and bubbles, so all fur
became pointed locks and the model was refitted (75.3%). Lessons 19 to 28 in
[DRAGON_LESSONS.md](DRAGON_LESSONS.md). The fire dragon's check gives the same 71.1% as before.

**Result:** 75.2% outline over 6 views (worst 71.1%) against the carve's 82.1% (worst 76.2%);
9.87 m snout to tail tip in a straight line, about 12 m along the body, 4.97 m tall to the antler
tips; one skin of 1,186,896 triangles, no Blender problems, 99% mirror match. Deep Detail 25 to 50
(pass 70); the inside eye measured too little. About 40 minutes to the final gate as a learning run; the recipe then
ran from the sheet to the gate in 10.0 minutes (75.1%). Weak: the corner views want the back half
lower than the side views do, thin antlers, the tuft reads as a rosette from behind, no fine detail.

**Images:** `examples/dragon_storm/` (pictures/views.png, pictures/preview.png,
pictures/deep_detail.png, final_checks.txt, LOG.md) and
`/mnt/project-files/open-blend-eye/dragon_storm/` (the sheet, the views, storm_dragon_views.png,
storm_dragon_preview.png, storm_dragon_deep_detail.png, the inside eye's sheets,
storm_dragon_checks.txt and storm_dragon.blend).

## Step 21: rigs for both dragons and the stare-down blocking

**Goal:** the first animation test from DESIGN.md. Put bones in both gray dragons, test them on
extreme poses and fix what breaks, then block beat 1 of Baibhav's storyboard (0 to 6 s): shot 1 the
empty peak above a sea of clouds at dusk with a slow push in; shot 2 the fire dragon landing on the
peak, wings spread, roaring, with a slow low-angle dolly; shot 3 the storm dragon hovering across
the gap, held. Key poses only, gray only, a rough preview and a contact sheet. No beat 2, no detail.

**What happened:** bones were placed from the templates' own knobs (the fire dragon 68 bones, the
storm dragon 65). Weights made from the template's parts tore at their seams (up to 34x stretch on
the test poses); Blender's bone heat won on every pose and is kept as is, and a mix of the two was
worse. The storm dragon's first spine was a Spline IK curve; it rolled the body as it bent (a
sideways wave turned the back half belly-up), so the long dragon is now posed by laying its chain
along a path with the roll carried bone to bone. Dual quaternion skinning was tried on both and
didn't help. A new skin check (`openblendeye/skin_check.py`) measured every choice. The blocking
(`models/stare_down.py`) builds the set, the keys and three cameras on timeline markers. Its checks
found the tail swinging 15 cm into the rock as the body tipped (the tail now lifts), the front
feet sinking 2 to 3 cm as the body crouched (each standing key now lifts the foot from the posed
skin), the storm dragon reading as standing on the clouds (the camera went below it), and the
collide eye running out of memory on million-edge skins (it now checks the parts near the
contact). The motion eye learned to take feet by rig. Lessons 29 to 44 in
[DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Result:** 144 frames at 24 fps, rendered in Workbench at 640x360 in 5.5 minutes. Feet 0.6 to
1.2 cm above the rock on every standing frame (61 to 144), no foot sliding, no skin through the rock
(the collide eye says touching, within 1 cm), both wing tips in shot 2's frame on every key, the
wings across about half the frame. The storm dragon's lowest point stays 13.8 to 14.1 m above the
cloud sea, its head moves 28 cm, and it hovers 22.7 m from the fire dragon's snout. The motion eye
finds no pops after frame 72; the 1 to 20 cm jolts it flags are the fast wing beats and the
touchdown. Extreme poses: the fire dragon's neck turn 3.2x stretch and the curled tail 1.6x, both
with no crossing; the storm dragon's neck turn 3.0x with no crossing, the coil 3.4x. About 1 hour
15 minutes as a learning run. Weak: the closed mouth stretches 7 to 9 times when the jaw opens,
the wing membrane was built half folded so fanning it open stretches it and its layers cross
(about 6,000 triangle pairs), a deep crouch pushes the thighs into the tail, a tight coil or wave
stretches the storm dragon at the shoulders, the tucked front feet fold into themselves, the push
in of shot 1 is small, and the peak's spires are plain cones.

**Images:** `examples/dragon_fight/` (pictures/stare_down_contact.png, pictures/fire_poses.png,
pictures/storm_poses.png, the checks and the motion report) and
`/mnt/project-files/open-blend-eye/dragon_fight/` (stare_down_preview.mp4,
stare_down_contact.png, stare_down.blend, fire_rig.blend, storm_rig.blend, the pose sheets and
pictures, and the reports).

## Step 22: a mouth that opens and wings that fan open cleanly

**Goal:** fix the two rough spots in the stare-down before the faster action of beat 2: the fire
dragon's wing membrane should open and fold without stretching or folding into itself, and both
jaws should open without the skin stretching. Keep the feet checks passing and render the
stare-down again to compare. No beat 2, no detail.

**What happened:** both problems were in the one-piece skin, not the bones. The remesh had fused the
skull and jaw, so there was no mouth, and had fused the membrane into a slab welded to the fingers.
A new step, `models/fix_dragon_rig.py`, cuts the skin along the lip line (worked out from the
template's own head formulas), splits the points on it, gives the top to the head and the bottom to
the jaw, and adds a lining inside that unfolds as the jaw drops. On the fire dragon it cuts the
fingers and membranes out and builds them again from the template's panels: tubes for the
fingers, one sheet for each membrane, weighted by where each point sits between two fingers, so
both faces move together. The checks then found a chain of smaller faults, each fixed: the slit
stopping mid-cheek, the neck's share lost at the head's seam, the hips tied to the last finger,
holes filled into webs, a lining folded so tightly that its edges read as tears, rings bunching at
the corners into streaks, the storm dragon's beard tearing the throat, and weights saved too
coarsely for the long body. The skin check learned to leave out pairs that cross at rest and to
count joint pairs apart. Lessons 45 to 53 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Result:** fire dragon: roar stretch 7.6x to 1.8x; wings spread 6.0x to 2.8x (the fan opening
near the knuckle, since the rest wing is half folded) with the skin crossing itself 883 times
against about 7,400; wings folded 2.4x to 1.8x; neck turned 3.2x to 2.6x. Storm dragon: jaw open
6.0x to 3.7x with edges over 1.6x down from 4,801 to 421; its body poses score as before (coil
3.4x, S-wave 5.7x). The stare-down renders as before with the feet 0.6 to 1.2 cm above the rock,
no sliding and nothing through the rock; the skin crossing itself at the fire dragon's keys fell
from about 5,800 to 8,500 pairs to 760 to 2,000 away from the joints. About 45 minutes.
Weak: the storm dragon's mouth lining still shades with fine streaks deep inside, the whisker roots
stretch 3.7x when the jaw opens, the beard pushes into the throat, a fully spread wing still
crosses itself about 400 times at each wing arm, and the deep crouch and tight coil are as before.

**Images:** `examples/dragon_fight/pictures/` (mouths_open.png, wings_rebuilt.png,
stare_down_contact.png, fire_poses.png, storm_poses.png) and
`/mnt/project-files/open-blend-eye/dragon_fight/` (new rigs, stare_down_preview.mp4 and
stare_down_contact.png, with the earlier versions kept as *_before for comparison).


## Step 23: beat 2 blocked, the clash

**Goal:** block out beat 2 of the dragon fight (6 to 14 s, shots 4 to 7: launch, first impact, the
flurry, break apart) as a rough gray preview, the same way as the stare-down, with the same kind
of checks: feet on the rock, hits that touch, nothing through the rock or through each other, no
sliding. Blocking only: no detail, no effects, no beat 3. The wing and mouth fixes stay as they
are.

**What happened:** a new script, `models/clash.py`, builds the stare-down and carries on from its
last frame, so both beats are one timeline (frames 1 to 336). The fight is on twos: 96 drawings,
each shown for two frames. The fire dragon flies by turning its whole rig about its centre of
gravity, with wing beats, a leg tuck and neck, tail, jaw and claw poses on top. The long storm
dragon flies as a trail: its head flies a path and the body follows the same path behind it, with
a whole-body shift for knock-backs, a neck lunge for bites, a tail flick and a slow wave. The
flurry is six hits, each a wind-up cut and a strike cut of 8 frames, then one last clash.
At each hit the script reads both skins and slides the fire dragon along the line of the blow
until they are 2 cm apart, so a claw lands on the body instead of missing or passing through.
Then every shown frame is checked for the two skins crossing, and the fire dragon is pushed out
where they do. Four full runs (about 25 minutes each with the render) fixed what the checks and
the frames showed: the dive cut through the fire dragon (its head was bent down into the passing
body, so it now rears its head back), a 6 m jump between two hits (each hit's move now covers only
the frames close to it and the frames between hits blend from one move to the next), a camera
that sat inside the peak, cameras too close on the tail slam and the clash, and the storm dragon's
body bowing off its path on the in-between frames (it is now keyed on every frame). Lessons 54 to
61 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Result:** all seven hits touch, with 0.2 to 2.0 cm between the skins at the moment of the hit
(claw rake, bite, tail flick from below, tail slam, bite, claw rake, clash). On the 96 shown frames
the two skins never cross, neither dragon goes through the rock, and the storm dragon stays at
least 11.6 m above the clouds. On take-off and landing the fire dragon's feet sit 0.6 to 1.2 cm
above the rock. About 2 hours 40 minutes.
Weak: the hit solve moved the fire dragon 3 to 4.3 m from where it was planned on four of the
seven hits, so its path in the flurry is the solver's more than a choice; the last clash had to
be pushed 1.9 m apart on the clash frame to stop the wings crossing, so it reads as a near miss;
the first impact is a wide two-shot and the dragons don't read as face to face; in flight the
fire dragon's skin crosses itself about 7,000 times at the key poses (1,500 standing), mostly
where the wings fold against the body and the tucked legs; the storm dragon's legs snap into
their tuck at the launch (about 2 m in one drawing, frames 153 and 159) and its whiskers whip at
the dive (frame 231); the fire dragon jumps about 0.6 m on frame 235 where it was pushed off the
dive; the motion eye's one foot slide (frames 253 to 254) is the fire dragon in the air at the
height of the rock top, not a real slide; the storm dragon is small and far in the last shot; no effects, so the breath, bites and
impacts read only from the poses.

**Images:** `examples/dragon_fight/pictures/clash_contact.png` and
`/mnt/project-files/open-blend-eye/dragon_fight/` (clash_preview.mp4, fight_beats_1_2.mp4 with
both beats as one 14 s video, dragon_fight.blend, clash_contact.png, clash_checks.txt,
contacts.json, clash_motion_report.txt and clash_speed_graph.png).

## Step 24: beat 3 blocked, the finish

**Goal:** block out beat 3, the last beat of the dragon fight (14 to 20 s, shots 8 to 10: the
roar, the strike, the fall) as a rough gray preview, the same way as beats 1 and 2, with the same
checks, and join the whole fight into one video. Blocking only: no detail, no effects, no changes
to the earlier beats.

**What happened:** a new script, `models/finish.py`, opens the fight as beat 2 saved it
(`dragon_fight.blend`) and carries on from frame 336, so the whole fight is one timeline (frames 1
to 480). The finish is slow motion and on ones: 144 frames, each its own pose. It reuses beat 2's
tools: the fire dragon flies about its centre of gravity (`clash.fire_fly`) and the storm dragon
flies as a trail (`clash.Storm`, run from frame 336). Shot 8: a low angle on the storm dragon from
the peak's side of the gap; it rears up at about 55 degrees, throws its head back and roars, jaw
wide. Off screen the fire dragon, breathing hard on the peak, looks up, crouches and leaps at it.
Shot 9: side on across the gap; the fire dragon flies in with its jaw open, and at frame 392 it is
struck from above (the bolt is not drawn): it arches, wings flung up, legs out stiff, and hangs
there for the beat of silence. Shot 10: it goes limp, its wings trail, it tips nose down and rolls
as it falls, still carried forward, into the cloud sea; the storm dragon watches it go, then glides
over the gap to hover above the peak while the camera pulls back to wide. Five rounds fixed what
the frames and checks showed: a vertical rear-up that made the body hang like a rope, the head
turned the wrong way (checked with a side and a front render), wing tips in the plateau on the
first wing beat after the leap, wing beats too fast for slow motion, and a fall that came within
1.8 m of the rock faces and read as landing at the peak's foot (the fall now drifts further out
and is filmed side on). Lessons 62 to 68 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Result:** on all 144 frames the two skins never cross (closest 3.1 m, frame 431), neither dragon
goes through the rock, and the falling dragon passes the rock faces at 4.6 m or more. The storm
dragon stays at least 15.2 m above the clouds. The fire dragon's feet sit 0.8 to 1.0 cm above the
rock while it stands (frames 337 to 365) and the motion eye finds no slides. At the last frame 95%
of the fire dragon is below the cloud sea. The script builds in 15 seconds; checks take about 12
minutes and the render about 10. The whole fight is now one 20 s video. About 1 hour 15 minutes.
Weak: there are no effects, so the strike reads only from the fire dragon's jolt (no bolt, no white
frame, no smoke, no rain, no spiral in the clouds); the jolt is fast for slow motion (wing tips at
37 m/s on frame 393); the fire dragon's leap happens off screen between shots 8 and 9; in flight
its skin still crosses itself about 7,000 times on the wing down-strokes (as in beat 2); the storm
dragon is small in the last wide shot and its whiskers pop a few centimetres on some frames;
Workbench draws thin shadow streaks on the clouds under the fire dragon; the storm dragon's body
hangs in a curve under its raised neck in shot 9.

**Images:** `examples/dragon_fight/pictures/finish_contact.png` and
`/mnt/project-files/open-blend-eye/dragon_fight/` (finish_preview.mp4, fight_full.mp4 with all
three beats as one 20 s video, dragon_fight.blend, finish_contact.png, finish_checks.txt,
finish_motion_report.txt and finish_speed_graph.png).

## Step 25: the eye learns from other open-source eyes

(Step 24 is the beat 3 blocking, built at the same time on its own branch.)

**Goal:** stop keeping the eye at what we built ourselves: read the code of other open-source
projects that give an AI eyes in Blender, compare them with ours, and bring in what makes ours
better while staying light for simple users (no ML models, nothing beyond Blender and Python).
Test it on models we already built and show before and after.

**What happened:** seven projects read at the code level (blender-ai-mcp, BlenderLens, blender-mcp,
VIGA, BlenderGym, sandraschi's blender-mcp, and BlenderAlchemy, whose code isn't public); LL3M left
unread because reading it accepts its terms. Four ideas were worth having and were rewritten as our
own code with credit: outline hints and a shot check (from blender-ai-mcp, Apache-2.0), a model
health check (from BlenderLens, Apache-2.0) and a scene diff (from blender-mcp's world snapshot,
MIT version). One front door, `python -m openblendeye.look`, runs the contents, health and shot
check on a file in one report. Each piece has a test with planted faults of known size, and all
four pass. Then every piece ran on our own files: outline hints on the gray human, the stocky man
and both dragons; health on all of them, the two rigs and the fight file; the shot check over the
whole 14 s fight; the scene diff on the rigs before and after step 22. The fight files were only
read, never saved. The comparison, credits and what was skipped and why are in
[EYE_UPGRADE.md](EYE_UPGRADE.md).

**Result:** before, the outline check gave one number per view; now it also says where and by how
much: 82 ranked hints over the human's 14 views (for example the back of the head and cap 3.8 cm
short in turn_10), 39 for the stocky man, 133 and 165 for the dragons, with the overlap matching
each gate (92.5%, 90.3%, 71.1%, 74.6%). New findings: the fire rig has 30 flipped edges near the
left shoulder and an inside-out piece behind the right shoulder (likely the rebuilt wing), which the
modelled dragon doesn't; the storm dragon in the fight's last shot isn't only small, it slides out
of frame on the left (94% cut off by frame 336); in 8 of the 12 flurry shots the storm dragon is cut
off by the frame edge (13% to 66%); the fire dragon hides 83% of it on the tail swing. The scene diff
shows the step 22 fixes moved 4.5% of the fire dragon's surface and 0.6% of the storm dragon's
(around the head) and touched no bones or keys. About 30 minutes. Weak: on a winged creature one
outline hint can run across the wing and the tail together; the faults it found are reported, not
fixed.

**Images:** `examples/eye_upgrade/` (dragon_fight_shots.png, human_turn_10_hints.png,
fire_turn_02_hints.png and every report as text) and
`/mnt/project-files/open-blend-eye/eye_upgrade/` (all hint pictures per model, the full shot sheet,
look_dragon_fight.txt and .json).

## Step 26: motion polish of the whole fight

**Goal:** turn the gray blocking of all three beats (frames 1 to 480) into smooth motion: take out
the sudden jerks so moves ease in and out, fix the rough spots the earlier steps listed, keep the
storm dragon big and in frame in the last shot, and check every fix with the eye. Motion only: no
textures, shading, lighting, effects, new shots or story changes. The old `dragon_fight.blend`
stays as the before.

**What happened:** first a look for a free add-on that smooths animation curves. AnimAide (aresdevo,
GPL-3) is a set of sliders for a person at the Graph Editor, and its best tools are now in Blender
itself: since 4.0 the Graph Editor has Smooth > Butterworth, a proper low-pass filter. That is the
tool. It only runs with a Graph Editor open, so our part is a thin wrapper,
`openblendeye/curve_polish.py`: it turns a screen area into a Graph Editor for the call, puts a key
on every frame, smooths only the curves and frames asked for, keeps quaternions whole, and measures
jolts (how much a bone point's step changes from one frame to the next) and pops. A test with a
planted 60 cm pop passes (120 cm jolt down to 4 cm, the steady glide kept within 2 mm, a camera's
shake left exactly as it was). Then a new script, `models/polish.py`, rebuilds beat 3 from beat 2's
file with a slower strike reaction (the arch spread over 15 frames) and a storm-dragon glide that
stays in the last shot, opens the wing down-strokes (they had hung the wings straight down, which
read as folded wings), smooths every curve by group (fire body and feet 3 Hz, held where it stands
on the peak; wings 5 Hz; storm legs 2 Hz; whiskers, jaw and head 4 Hz), and smooths the storm
dragon's spine in the world (where its joints are, and its roll as an angle), because a spine
fitted to a path can't be smoothed bone by bone. Then it fits each blow back onto its target and
pushes apart any frame where the skins cross, in rounds, eased over the frames around so no fix
makes a one-frame jump, with a last pass that puts the blows back on target only as far as stays
clean. New cameras for shot 5 (closer, 32 mm), shot 8 (it now follows the fire dragon's leap
instead of losing it off screen) and shot 10 (the storm dragon stays in frame). The eye caught two
faults of our own on the way: the first full run also smoothed the flurry cameras' shake (the shot
check found both dragons off screen in seven hit shots), and a separation push had pulled two blows
off target again. Both fixed, the whole pass run again. Lessons 69 to 80 in
[DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Result:** jolts (cm, biggest in the span, before -> after): storm dragon launch 394 -> 86, first
impact 193 -> 28, flurry 455 -> 148 (typical 98 -> 40), clash 103 -> 57, roar 41 -> 9, fall 47 ->
12 with its 36 pops down to none; fire dragon landing wing beats 113 -> 79, launch 151 -> 91, first
impact 115 -> 82, flurry 307 -> 274 (typical 94 -> 62), clash 136 -> 90 (typical 81 -> 40), the
strike 100 -> 38. The skins never cross on any frame from 145 to 480 (before: 3,062 crossing pairs
on 5 frames), nothing goes through the rock (before: the fire dragon's foot on frame 152), all
seven blows land within 5 cm (the clash now meets head to head at 0.9 cm; before, the nearest
striker was 2.9 m away and it read as a near miss), the feet sit 0.6 to 1.2 cm above the rock while
it stands, and the falling dragon still passes the rock faces at 4.6 m. Per frame, only the shot 5,
8, 9 and 10 cameras differ from before; every other camera is exactly the same. In the last shot
the storm dragon is cut off only on frames 415 to 429 (before: 409 to 459, at the left and the
top). The script builds and checks in about 47 minutes; the render takes about 40. About 4 hours.

Weak: the fire dragon's tail spade still whips hard in the flurry (274 cm jolt on frame 247) and its
body has small pops of 1 to 4 cm through the flurry; the storm dragon's whiskers still flick on
frame 231; the launch on frame 150 jumps 15 cm; the storm dragon's long body is still cut off at the
left in shot 5 and in shot 7's wide (from frame 309); in the last shot the fire dragon drops out of
the bottom of the frame from frame 461, about 0.8 s before the end; the storm dragon's shoulders in
the tight coil were not changed; the skins still cross themselves on the wing down-strokes as before.

**Images:** `examples/dragon_fight/pictures/polish_contact.png` and
`/mnt/project-files/open-blend-eye/dragon_fight/` (fight_full_polished.mp4, fight_polish_compare.mp4
with before and after side by side, dragon_fight_polished.blend, polish_contact.png,
polish_checks.txt, polish_jolts.json, polish_shot_check.txt, polish_motion_report.txt).

## Step 27: look dev of both dragons (skin, horns, eyes, belly, fur)

**Goal:** the first stage after motion: give the two gray dragons their skin from the close-up
sheets (`dragon_fire/closeup/fire_closeup_sheet.png`, `dragon_storm/closeup/storm_closeup_sheet.png`)
without touching the motion. Fire dragon: red scales with glowing orange cracks, orange belly, brown
horns. Storm dragon: blue scales, white-gray belly, gold antlers, white fur. Following the add-on
rule, at each step we looked for an existing tool first, used it where it fit, and made our own where
none did; what we made is the first add-on of the bundle, `addons/obe_dragon_skin`. No lighting,
effects or final render: those are later stages.

**What we did, step by step:**

1. **Fire dragon cleanup** with Blender's own 3D Print Toolbox (found, used as is): Check Solid saw
   the same faults as our eye (1 edge with three faces, 30 flipped edges); Clean Non-manifold merged
   214 doubled points, dropped 35 loose points and the inside face, and fixed the flipped edges. After:
   0 and 0 in the toolbox, 0 errors in our model health check (226,441 -> 225,940 points). The
   toolbox leaves the mesh in edit mode, and attributes are only written back in object mode, so
   `cleanup.py` switches back before saving.
2. **UVs.** No add-on gave scales that keep one size and point down the body, so we made the
   **spine UV** (`spine_uv.py`): u runs along the bone chains from nose to tail, v round the body,
   both in metres; legs, wings and whiskers get their own chains; the seam runs under the belly
   plates. Then a normal packed **paint atlas** ("UVMap") cut along the same seams with Blender's
   built-in Minimum Stretch unwrap (found, used); where Minimum Stretch can't solve an island it falls
   back to conformal, then Smart Project. Mio3 UV was not needed.
3. **Our node groups** (`skin_nodes.py`): `OBE Dragon Scales` (Voronoi scales that lift toward the
   tail, dark gaps, cracks that glow where a noise lets them, thin veins), `OBE Belly Plates`
   (overlapping plates, straight or chevron) and `OBE Creature Eye` (iris, slit pupil, dark rim:
   our meshes have no eyeballs, so the eye is a shader mask under the brow). `materials.py` holds the
   FIRE and STORM presets and the horn, antler, membrane, whisker and fur materials; masks for horn
   and spike tips, claws and eyes are attributes on the mesh, so they ride the rig.
4. **Fur** (`fur.py`): strands on their own hair object, made by Geometry Nodes from the storm
   dragon's moving mesh: roots scattered in the rest pose (so they never jump as the body bends),
   carried to where the skin is on each frame, grown along the body's flow, then shaped by Blender's
   own Essentials hair groups (Hair Curves Noise, Clump, Frizz: found, used). 115,856 strands.
5. **Glow** (`glow.py`): a compositor Bloom (Glare node), because EEVEE in Blender 4.2+ has no bloom.
6. **Bake** (`bake.py`): the fire dragon's colour and glow baked to 2K images on the atlas in about
   20 s each on the CPU, for a weak GPU or a game engine. The procedural skin stays the source.

`models/lookdev.py` runs it all on `dragon_fight_polished.blend` and saves
`dragon_fight_lookdev.blend` (about 18 minutes on 4 CPU cores; 15 of them are the storm dragon's atlas).
`models/lookdev_preview.py` renders the sheets' views beside the sheets, a turntable of each dragon
and one fight frame with the glow on.

**Checks with the eye:** model health after: fire dragon 0 errors (a warning for 2 tiny separate
pieces), storm dragon 0 errors (310 doubled points, as before; we didn't clean it). Scene diff
against the polished file: 4 differences only, the new fur object, the fire dragon's cleaned mesh
(0.0% of its surface moved more than 2 mm) and the two dragons' materials. No key, bone, camera or
marker changed, so the motion is exactly as it was.
`tests/test_dragon_skin.py` builds the add-on on a 2 m rigged tube with known answers: u grows
1.00 m per metre along the body, v wraps 1.88 m round (2πr = 1.88), the back reads as back and the
belly as belly, and all three node groups and both presets build. It passes.

**Weak:** a swirl of scales at the nose tip and where the legs meet the body (the spine UV's poles);
stretched scales behind the fire dragon's skull and up its neck, where the neck bends sharply into
the head; the fire scales are rounded Voronoi cells, not the sheet's pointed overlapping scales;
the storm dragon's fur locks are faceted meshes under the strands, and in close-ups the strands
bristle out at the lock tips; Minimum Stretch solved only about 7% of the fire dragon's faces (the
rest are conformal), so the atlas is in many pieces with some long thin ones, fine for baking but
not yet for hand painting; no teeth, tongue or mouth inside; the eyes are flat masks.
Lessons 81 to 88 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Images:** `examples/lookdev/` (compare_fire.jpg, compare_storm.jpg) and
`/mnt/project-files/open-blend-eye/lookdev/` (dragon_fight_lookdev.blend, the preview stills,
turntable_fire.mp4, turntable_storm.mp4, the fight frame, the baked maps, the check reports).

## Step 28: the eye learns "looks like the sheet"

**Goal:** the eye scored our dragons' outlines at 80 to 90% while, to a person, they look about 20%
like their close-up sheets. One new check, nothing else (no model fixes, no renders of the fight):
for every close-up on each sheet, render the same view of our model, line the two up, and score how
alike they look, part by part, with a short note on what is most different.

**What happened:** first a look for an existing tool. Image likeness is a solved problem in research,
so nothing of ours was needed for the hard part: **DreamSim** (MIT licence, NeurIPS 2023) is a
DINO + CLIP + OpenCLIP ensemble tuned on thousands of human "which of these two looks more like the
first" answers, which is exactly our question. **DISTS** (via `piq`) is the classic texture-aware
quality score; we use it for detail when its VGG weights are at hand. LPIPS and SSIM were set aside:
they need pixel-aligned images, and a 3D render never lines up with a painting pixel for pixel.
What we wrote ourselves: the panel layouts of the two sheets, the cut-out and lining-up, a colour
score (Lab histograms) and a detail score (fine, middle and coarse texture per tile and its
direction), the yardsticks, the notes and the contact sheet.

1. **Panels** (`openblendeye/sheet_layouts/*.json`): where each close-up sits on the sheet, whether it
   is an object (a head, a foot) or a texture (eye, scales), and which of our views matches it.
   `models/lookdev_preview.py` gained `--transparent`, `--gray`, `--prefix`, `--only` and a mouth-open
   view (the jaw bone opened 28 degrees for that still, then put back).
2. **Lining up** (`look_alike.py prepare`): the sheet panel cut from its flat backdrop, ours cut by
   the render's alpha; both centred in the same square at the same size. Texture panels are a centre
   square of each. Ours is mirrored if the sheet faces the other way (the outline decides; none were).
3. **Scores**, each 100 for the sheet itself and 0 for a blank square of the sheet's average colour:
   look (DreamSim) 55%, detail 25% (DISTS and our tile detail), colour 20%. The outline match is shown
   but not counted, because it is what fooled us before.
4. **Yardsticks:** a blurred sheet (shape and colour kept, detail gone), a gray clay render of ours
   (a deliberately worse version), and **another dragon**: the other sheet's panel of the same part.
   That last one turned out to matter most (below).
5. **Output** (`look_alike.py score`): `look_alike.json`, a text report and `look_alike_sheet.png`, one
   row per close-up: sheet, ours, score, likeness and the "most different" note.

**Result:**

| | sheet | blurred sheet | ours | another dragon | gray clay |
|---|---|---|---|---|---|
| fire, score | 100 | 72 | 51 | 39 | 15 |
| storm, score | 100 | 69 | 51 | 40 | 24 |

The raw score of ours, 51, reads like "half right", but a completely different dragon painted in the
same style already gets about 40. So the honest number is how far ours has come from "another dragon"
toward the sheet: **likeness 20% for the fire dragon and 18% for the storm dragon** (the blurred
sheet is about 50%, the gray clay is below zero). That matches what a person sees.

Per part, likeness: fire head 22 to 31%, body scales 29%, foot 23%, wing 10%, eye -10% (less like the
sheet than the storm dragon's eye is). Storm head 11 to 30%, scales 37%, mane 26%, foot 20%,
eye 12%, tail tip -11%.

**What the check says is most different:** for the fire dragon, colour first: ours is duller and
darker (the eye and scales are a third darker than the sheet), then shape (the sheet's heads have
crowns of spikes and a long jaw ours doesn't; ours adds wings and neck in the frame) and flatter
surface detail. For the storm dragon, shape first on the side and mouth views (a third of the
sheet's head outline is missing, most at the top, the mane and antlers), then flatter detail (half
the middle-size detail of the sheet), and a tail tip that is far off in both colour and shape.

**Checks:** `tests/test_look_alike.py` builds a small painted "sheet" and a model of it and checks
known answers: same image 100, a duller or flatter copy loses colour or detail points, the pill
label isn't cut as part of the subject, and sheet > ours > gray. It passes.

**Network notes:** the cloud computer can't reach Hugging Face or torch.hub, so DreamSim's DINO part
is built from the weights inside DreamSim's own checkpoint (a GitHub release, which is reachable):
`look_alike_net.py` does this by itself when the hub fails. DISTS ran on the Acer's CPU, which could
download its 553 MB of VGG16 weights (slowly, about 20 minutes today); its numbers were merged into
the cloud's DreamSim results by image name. The Acer's MX130 GPU was not used: the whole job is
about a minute on a CPU, and the GPU build of torch (about 2.5 GB) would have taken hours on its line.

**Weak:** the score measures the render, so light counts: the fire close-ups are darker than the
sheet partly because look dev has no lighting yet; the storm gray render still shows a few dark fur
strands; the note names shape, surface and colour changes by area, not by body part ("misses the
spikes" is for a person to read off the contact sheet); "another dragon" needs a second sheet in the
same style, which we have here but a single character won't. Lessons 89 to 94 in
[DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Run it:**

```
python models/lookdev_preview.py --blend lookdev/dragon_fight_lookdev.blend --out renders --transparent
python models/lookdev_preview.py --blend lookdev/dragon_fight_lookdev.blend --out renders --transparent --gray --prefix gray_
python -m openblendeye.look_alike prepare --layout fire_closeup.json --sheet fire_closeup_sheet.png --renders renders --variant gray=gray_ --out la/fire
python -m openblendeye.look_alike other la/fire --from la/storm      # optional "another dragon" yardstick
python -m openblendeye.look_alike_net la/fire                        # DreamSim (and DISTS if its weights load)
python -m openblendeye.look_alike score la/fire
```

**Images:** `examples/look_alike/fire/look_alike_sheet.jpg`, `examples/look_alike/storm/look_alike_sheet.jpg`
(the lined-up pairs are in `examples/look_alike/*/pairs/`), and `/mnt/project-files/open-blend-eye/look_alike/`.

## Step 29: the fire dragon's head rebuilt toward its sheet

**Goal:** only the fire dragon's head, so it looks like its close-up sheet: shape, crown and cheek
spikes, mouth and teeth, eye, scales. Score the four head views with the look-alike check (step 28)
after every step and keep a step only if the score goes up. Target: head views above 60% alike, or
stop at a wall and say what blocks it. Body, storm dragon, lighting and the fight are not touched.

**What happened:** the plan's first step, a head shape from the sheet with a free image-to-3D
model on Hugging Face, did not happen: two models (TRELLIS.2 and Hunyuan3D-2.1) made heads from
the sheet's crops, but this computer is not allowed to download files from Hugging Face Spaces, and
having the Acer fetch them was refused by a safety check, so that route is closed. The head was
shaped from the sheet by script instead, one step at a time, on Blender's own tools (no add-on for
"crest spikes and teeth by body part" turned up; Geometry Nodes instancing could place them, but
the per-part direction rules are simpler in Python). The cloud CPU rendered and scored each try
with DreamSim (about 2 minutes a try); the Acer's CPU scored the checkpoints with DISTS, which the
cloud can't download.

| Step | Head views alike (DreamSim) | Kept? |
|---|---|---|
| Start (this morning's head) | 24% | |
| Head skin colour: stronger, brighter reds | 30.5% | yes |
| Crown of blade spikes and cheek frills | 41% | yes |
| Horns dark brown | 41.2% | yes |
| Horns lifted and curled like the sheet's | 35% | no: taller horns change the framing and one view mirrored |
| Red mouth inside, 46 ivory teeth with fangs | 41.8% | yes |
| Head views framed with the neck, like the sheet | +0.7 | no: too small to change the check's camera for |
| Snout shorter and deeper (4 shapes) | 41.2 to 42.0% | yes (mild: 0.85 long, 1.2 deep) |
| Head hue toward the sheet's deeper red | 43.0% | yes |
| Spike frills down the neck | 42.6% | no |
| Brighter glowing eye | head 43.0%, eye panel 7% to 0% | no |

**Result (full check, DreamSim plus the Acer's DISTS, the same method as step 28):**

| Head view | Before | After | Blurred sheet |
|---|---|---|---|
| Front | 22% | 42% | 54% |
| Side | 23% | 44% | 52% |
| 3/4 | 28% | 46% | 53% |
| Mouth open | 31% | 47% | 51% |
| **Head average** | **26%** | **45%** | 52% |

The whole fire dragon went from 20% to 31% alike. Body panels did not move (scales 29% before and
after), and the eye close-up went from -10% to 6% because the skin around it is now the sheet's red.

**The wall:** 60% is above what the sheet's own blurred copy scores (51 to 54%). The blurred sheet has
the sheet's exact shape, colours and framing and only loses fine detail, so a 3D head would have to
match the painting better than a soft copy of itself. Shape steps moved the score less than a point
each; what still holds it down is the surface (the sheet's small, sharp, painted scales: our detail
is 70 to 76% of the sheet's) and the neck and body colours in every head view, which this task left
alone. A fair next target is "as close as the blurred sheet" (about 52%).

**Add-on:** the kept steps are `addons/obe_dragon_skin/head_details.py`, in the menu as
Object > OBE Dragon Skin > Fire Head Details (after Dress Dragon). New pieces (Fire_Dragon_Crown,
Fire_Dragon_Teeth) carry the Armature modifier and the nearest head vertex's weights, so they follow
the Head and Jaw bones; the mouth's inside is the back of the skin, coloured red in the shader.

**Run it:**

```
python models/fire_head.py --blend lookdev/dragon_fight_lookdev.blend --out fire_head.blend
python models/lookdev_preview.py --blend fire_head.blend --out renders --transparent --dragons fire
```

**Images:** `/mnt/project-files/open-blend-eye/fire_head/` (fire_head_compare.png: sheet, before and
after; fire_look_alike_sheet.png; fire_head.blend). Lessons 95 to 100 in
[DRAGON_LESSONS.md](DRAGON_LESSONS.md).

## Step 30: the hand and eye (Blender's own tools, judged by the eye)

**Why:** Baibhav stopped the score-chasing of step 29 by script. The new aim is a "hand" that uses
Blender's real tools the way an artist does (sculpt brushes, proportional editing, modifiers), wired
to the eye in a loop: act, look, judge, keep or undo. From scratch, no image-to-3D.

**What exists already:** ahujasid/blender-mcp runs a socket server inside Blender that takes
`{"type", "params"}`. We took that idea (our own code; its tools are mostly "run this Python" plus
outside generators such as image-to-3D, which we don't use).

**What we built:**

| Piece | File | What it does |
|---|---|---|
| OBE Hand add-on | `addons/obe_hand/` | Socket server in Blender (port 9877, this computer only). In a Blender window the work runs on the main thread by a timer, so every stroke shows live on screen; in background Blender it serves one call at a time. |
| Hand tools | `addons/obe_hand/tools.py` | info, health, select, mode, any operator, modifiers, pick an Essentials brush, frame a view, **sculpt** (a real brush stroke along world points, through Blender's own brush engine), **soft_move** (Edit Mode grab/scale with proportional editing; teeth and spikes ride along with the skin), **seat** (pushes pieces such as teeth that poke out through the skin back under it), shot (viewport picture; a clay render with a camera when there is no window), render, rest pose, checkpoint/restore, save |
| Client | `openblendeye/hand.py` | `Hand().sculpt(...)` or `python -m openblendeye.hand KIND 'JSON'` |
| Eye loop | `openblendeye/hand_eye.py` | for each planned step: act, picture, save, judge with the head score, keep if it gains more than 0.3, otherwise go back to the last kept checkpoint |
| Plans | `models/hand_plans/fire_head_form.py`, `fire_head_shape.py` | moves measured in head lengths from the Head frame: brow, snout ridge, cheekbone, nostril strokes; snout slope, nose hook, snout narrow, brow overhang, cheek flare, jaw slim |
| Report | `models/hand_eye_report.py` | sheet, before and after head views with scores, plus clay views |

**Two machines:** Blender 5.3.1 now runs on the Acer with a window (sculpt strokes need a 3D view, so
brushes run there, live on its screen). My cloud machine runs the bpy module in the background, so it
takes the soft-selection moves. Both use the same eye, which gives the same 43.0 on the starting head.

**Result on the fire dragon's head (start 43.0% alike):**

| Run | Where | Moves tried | Kept | Head |
|---|---|---|---|---|
| Surface strokes (Clay Strips, Inflate) | Acer | 8 | none | 43.0 to 43.0 |
| Shape moves, pass 1 | cloud | 13 | snout slope (big), nose hook (big), slimmer jaw (big) | 43.0 to 44.3 |
| Shape moves, pass 2 (near misses again) | cloud | 6 | none | 44.3 to 44.3 |
| Teeth roots pushed back under the lowered snout (`seat`) | cloud | 1 | yes, it is a fix | 44.3 to 43.8 |

Final, clean head: **43.0 to 43.8**. Per view: side 43% to 45%, 3/4 43% to 46%, mouth open 45% to 44%,
front 42% to 40% (the front view is framed with the wings, which the head moves don't touch). The head
scored 44.3 before a few tooth roots, poking through the lowered snout, were pushed back under the skin;
the eye liked the pokes, but they were a fault, so the clean 43.8 is the honest number. The snout now slopes down to a
hooked nose and the lower jaw is slimmer, which you can see in the clay views.

**Honest reading:** brush strokes the size an artist uses for detail did not move the eye at all;
big proportion moves did, by about a point each. The eye still reads colour and framing first, so a
form change has to be large to count. The hand works; the judgment of what to sculpt next is still
the plan's, written from the sheet.

**Companion add-ons (Baibhav's yes, 15 Dec):** VDM Brush Baker, LoopTools and Bool Tool installed
and switched on in Blender on the Acer (all free, GPL, from extensions.blender.org), listed in
`addons/obe_dragon_skin/companions.py`. Scouted and left out: brush, navigation and palette helpers
made for a person at a tablet (the hand doesn't need them), RetopoFlow (mouse-driven; Blender's own
remesh tools already work from the hand), Hardflow (free but very new), and paid dragon brush packs.

**Run it:**

```
blender model.blend --python addons/obe_hand/__init__.py           # the hand, in a Blender window
python addons/obe_hand/__init__.py                                  # or in background (bpy module)
python models/hand_plans/fire_head_shape.py --blend start.blend --out plan.json
python -m openblendeye.hand_eye --plan plan.json --work run --open start.blend --score "bash models/head_score.sh"
```

**Images:** `/mnt/project-files/open-blend-eye/hand_eye/`: `hand_eye_compare.png` (sheet, before, after, scores),
`clay_side.png` and `clay_3q.png` (form only, before | after), `fire_head_hand.blend` (the improved head). Lessons 101 to 106 in
[DRAGON_LESSONS.md](DRAGON_LESSONS.md).

## Step 31: the form eye (shape, not colour) and the fire head fixed by it

**Why:** step 30 showed the look-alike eye reads colour and framing first: eight sculpt strokes moved
it by nothing. Baibhav pointed at four mistakes you can see by comparing the head with its sheet:

1. the snout is long, flat and blunt (sheet: a short deep wedge with a hooked tip);
2. no brow ridge and the eyes bulge (sheet: a heavy brow, the eye set in under it);
3. the horns lie flat and the spikes are a messy cluster (sheet: horns up and back, spikes fan back);
4. the teeth hang outside like tusks and the jaw barely drops (sheet: teeth inside, the jaw opens wide).

**The form eye** (`openblendeye/form_eye.py`, pictures by `models/form_views.py`). No AI models. Clay
renders of the head (side, 3/4, front, roar) plus a skull-only and a teeth-only pass, and 3D
landmarks on the mesh (snout tip, nose, chin, eyes, brow ridge, horn root and tip, jaw corner)
projected into each picture. Against hand-marked landmarks and traced outlines on the sheet it
measures, per view: landmark fit after lining both up (Procrustes), outline overlap and distance,
the skull outline alone, the side profile, ratios (snout length and depth, how far the brow drops
over the eye), the horn angle, the jaw angle in the roar, and how far teeth hang outside the lip.
FORM = 0.6 view fit + 0.15 crest + 0.25 the measured extras, 0 to 100. All 12 pictures and the score
take about 5 seconds on my cloud machine (Cycles, 4 samples, 512 px; the coordinator's Workbench grey
preview idea was tried, but Workbench needs a GPU and stops on my cloud machine, so it stays an option,
`--engine workbench`, for the Acer).

**Checked before trusting it:** a snout made longer (wrong way) scored below the start; the jaw opened
28, 45, 60 and 75 degrees scored 52.8, 54.5, 53.8, 51.7, so it peaks near the sheet's own gape and
falls off past it.

**The loop** (`openblendeye/form_loop.py`, `models/apply_calls.py`, plan `models/hand_plans/fire_head_fix.py`):
for each stage the plan offers a few amounts of one artist's move, done with the hand's tools
(soft-selection grab, scale and rotate, our Dragon Skin add-on steps); four candidates are built and
scored side by side; the best is kept only if it gains and my own look at the clay agrees.

**Each step, scored by both eyes** (form eye at the final settings; old look-alike eye = DreamSim on
the colour pictures, run on the Acer, which has torch; it gives the same 43.8 as step 30 on the start):

| Step | Move | Form eye | Old eye | Kept |
|---|---|---|---|---|
| start | step 30's hand head | 46.5 | 43.8 | |
| 1 | snout deepened from the lip line (scale 1.5 up) | 55.0 | 44.0 | yes |
| 2 | snout shorter (0.85), nose bump, eyes set in | 55.5 | 45.4 | yes |
| 3 | brow shelf over each eye | 58.8 | 44.1 | yes (my look; 1.1 scored a little higher but was lumpy) |
| 4 | horns turned up and back 20 degrees | 59.6 | 43.3 | yes |
| 5 | crown spikes in neat rows (new `step_frills`) | 59.5 | 40.9 | **no** (see below) |
| 6 | teeth inside, no teeth on the nose pad | 59.2 | 39.7 | replaced by 9 |
| 7 | snout front tapered to a wedge (0.65) | 59.5 | 39.8 | yes, small |
| 8 | the old crown copied back (`models/swap_piece.py`) | 59.6 | 42.9 | yes |
| 9 | teeth again: length 1.25, short fangs, inside the lip | **59.7** | **43.1** | yes, final |

The roar view is now a real roar: head raised 20 degrees and the jaw opened 45 by the rig's Jaw bone
(`lookdev_preview.py --lift --jaw`, also used by the form eye). Measured against the sheet: snout depth
0.15 to 0.59 (sheet 0.61), roar jaw 60 to 75 degrees (sheet 78), roar horn angle 20 to 29 (sheet 29),
teeth hanging out 0.12 to 0.04 (the sheet's small teeth show a little, 0.10).

**What the two eyes say:** the form eye went 46.5 to 59.7 (the step 29 head is 50.7). The old colour
eye stayed flat, 43.8 to 43.1. Running it on every in-between head showed why: it liked the snout
(up to 45.4), shrugged at the brow and horns, and clearly disliked the thin crown rows (40.9), which
the form eye saw no gain in either. So the rows were dropped and the old chunkier crown came back; the
`step_frills` step stays in the add-on as an option. With the rows gone the colour eye is back to the
start, not above it, so the shape fixes cost nothing in colour likeness but did not raise it.

**Honest limits:** the brow is only halfway (the brow drop ratio went 0.33 to 0.29, the sheet is
0.13); the front view's outline is still far off (the sheet's front is a mane, ours is wings and
spikes); horns in the side view now lean a little more than the sheet (41 against 37). The form eye
was neutral on teeth and crown, so those choices are mine, checked by the colour eye.

**Fixes made on the way:** the hand's `soft_move` rotate used the view orientation, which in
background Blender turned about the wrong axis and broke horn symmetry; it now rotates about the 3D
cursor set to the axis. Teeth: the upper lip line climbed the nose pad and put teeth there (the
"tusks" from the front); the rim now stops below it, lower teeth sit inside the upper rim's width,
and fang length is an option.

**Machines:** cloud CPU for the clay renders, the form eye and the loop (4 jobs in parallel); Acer CPU
for the DreamSim checks (pairs folders in `examples/fire_head/pairs/` sent by git); the Acer GPU was not
needed. Nothing new installed.

**Run it:**

```
python models/form_views.py --blend head.blend --out views/        # clay pictures and landmarks
python -m openblendeye.form_eye views/ --json form.json --overlay ov.png
python -m openblendeye.form_loop --start head.blend --work run --stages snout_depth,snout_len,nose_hook,brow,eyes_deep,horns,wedge,teeth
```

**Images:** `/mnt/project-files/open-blend-eye/form_eye/`: `form_eye_compare.png` (sheet, before and
after in colour and clay, both scores), `form_eye_overlay_before.png` and `_after.png` (the form eye's
own picture: sheet outline and landmarks over ours), `fire_head_form.blend` (the improved head),
`fire_head_form_frillrows.blend` (the same with the crown rows, kept for comparison). Lessons 109 to
115 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

## Step 32: the fire dragon's head rebuilt from the sheet, studio style

**Why:** small fixes to the old head moved it about 1% a round. Baibhav asked why there is no
walkthrough for this and agreed to rebuild the head properly instead of nudging it: trace the sheet,
block the big masses to the trace, then add detail, the way studio modellers work.

**What was done:** a brand-new head, built by `models/sheet_head.py` in about 5 seconds from numbers
read off the sheet (side view for the outline, front view for the widths). The order, written up as a
reusable guide in [HEAD_WALKTHROUGH.md](HEAD_WALKTHROUGH.md):

1. trace frame: eye, nose tip and jaw hinge mapped from sheet pixels to world space;
2. stations along the upper head, the separate jaw and the neck;
3. lofted shells plus mirrored clay-strip capsules (brow, nose bulb, cheeks, chin, jaw ridge);
4. a blueprint check (`models/blueprint_check.py`) that lays orthographic renders over the sheet:
   the side and front outlines now sit on the sheet's;
5. voxel remesh and smooth, then carved eye sockets, nostrils, mouth corner and brow overhang;
6. scale plates (Voronoi), chevron belly scutes, ridged horns;
7. horns traced as C-shaped tubes, crown, cheek-frill and neck spikes as blades, teeth inside the lip,
   eyes and tongue;
8. the jaw, lower teeth and tongue hang on a hinge empty at the traced jaw joint, so the mouth opens.

`models/clay_views.py` renders clay or colour (`--colour`: red skin with an orange belly and lips,
brown horns, ivory teeth, amber eyes, crevices darkened) for both the new and the old head.

**Result (my look, not a score):** a clear jump. The new head is the sheet's size and outline, with
the C-shaped horns, crown, cheek frills, neck spikes and an opening jaw; the old head was a small
blob with a stubby snout. Still rough: spikes are flat uniform blades (the sheet's are chunky,
layered plates); the scale plates barely show in colour; eyes are small and do not read; the mouth
inside is flat (no palate); the belly stripe is narrower than the sheet's.

**Machines:** cloud CPU for the builds, blueprint checks and most renders (4 at once); the Acer
built the same head from the script with its own Blender and rendered the four colour views at 24
samples in 35 seconds. The Acer could not push its pictures (no GitHub sign-in there), so the
comparison uses the cloud's colour renders. Nothing new installed.

**Not touched:** the body, the rig and the storm dragon. The new head is not attached to the body.

**Run it:**

```
python models/sheet_head.py --out head.blend
python models/blueprint_check.py --blend head.blend --out bp.png
python models/clay_views.py --blend head.blend --out views/ [--colour]
python models/clay_views.py --blend old.blend --kind old --only side --out views_old/   # old head: one view a run
```

**Images:** `/mnt/project-files/open-blend-eye/sheet_head/`: `sheet_head_compare.png` (sheet, old
head in colour and clay, new head in colour and clay; side, 3/4, front, roar),
`sheet_head_blueprint.png` (new head's outline over the sheet), `fire_head_sheet.blend` (the new
head; old files untouched). Lessons 116 to 121 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

## Step 33: the rebuilt fire head tuned toward the sheet

**Why:** after step 32 Baibhav said the new head was close and asked to tune it the rest of the way.
The four gaps from step 32: flat blade spikes, small eyes that did not read, a flat mouth inside,
and scale plates that barely showed. One thing at a time, this head only.

**What changed (all in `models/sheet_head.py`, colours in `models/clay_views.py`):**

1. **Crown and frills as chunky plates.** A new `plate_blade` builds every spike as a thick horn
   plate: a leaf outline (widest a quarter of the way up, long point), a diamond cross section with a
   ridge, the tip curling back. The crown has overlapping rows (centre, inner side, outer side, short
   under-plates between) like roof tiles. Each plate is painted crimson with an orange-lit rim near the
   base and a burnt dark tip. Jaw spikes are now their own object on the jaw hinge (they used to float
   when the mouth opened).
2. **Eyes that read.** The real reason the eyes vanished: the crown's outer side row was rooted at the
   skull's top line, which drops near the eye, so its plates grew right out of the eye socket and
   covered it (this was true of the old head too). That row now starts behind the eye. The eye is
   bigger (radius 7.5 to 9 sheet px), almond shaped, with a heavy upper lid and a thin lower lid on its
   surface, a heavier brow strip and brow overhang, and per-vertex colour: deep orange iris, yellow
   at the centre, black slit pupil, dark rim, a little glow.
3. **Mouth inside.** A long flat tongue lying in the jaw (was a squashed ball), gum rolls along both
   jaws, longer teeth that hook back with a fang pair up and down, ridges across the roof of the mouth,
   no scale plates inside the lip line, and paint that goes pink-red inside and dark toward the throat.
4. **Scales that show.** The plate stamp was making cells a third of the intended size (one seed per
   vertex area was multiplied by 6), so it read as noise. Now one seed per plate, plates 6 to 18 sheet
   px (snout to neck), seams measured to the true cell edge, plates deeper (1.1 to 1.7 px) and
   shingled: each plate rises toward its back edge so they overlap. Each vertex keeps its plate's id
   and seam distance (`scale_cell`, `scale_edge`), and the skin paint gives every plate its own shade
   of red, darkens the seams, and makes a few seams glow orange like the sheet's hot cracks. The belly
   band is wider, as on the sheet.

**Add-on search (his rule):** looked for ready Blender add-ons for creature scales, spikes, teeth and
eyes. The ones that fit (Scales And Spikes, Procedural Teeth on Superhive) are paid, so nothing was
bought or installed; the plate, eye and shingle builders above are our own and are candidates for the
OBE Dragon Skin bundle later.

**Machines:** cloud CPU for the build passes and the colour renders (3 views at a time); the Acer
built the same head from the pushed script with its own Blender 5.3.1 and rendered the four clay
views (the form check in the comparison picture's last column).

**Result (my look):** eyes now read in every view, the crown and frills read as layered plates, the
scales show on the skull and neck, and the open mouth has a tongue, gums and fangs.
**Still off:** the scales read more like cracked tiles than the sheet's rounded overlapping scales;
the crown is lower and narrower than the sheet's tall fan, and its spikes have no brown tips; the
skin is browner and flatter than the sheet's bright red with orange highlights; the eye is smaller
and yellower than the sheet's big orange eye; the roar opens less wide than the sheet (rendered at 58
degrees here) and the lower jaw is narrow; the snout lacks the sheet's hooked nose and orange lip frill.

**Run it:**

```
python models/sheet_head.py --out head.blend
python models/clay_views.py --blend head.blend --out colour/ --colour --only side,34,front,eye
python models/clay_views.py --blend head.blend --out colour/ --colour --only roar,mouth --jaw 58
```

**Images:** `/mnt/project-files/open-blend-eye/sheet_head/`: `tune_compare.png` (sheet, previous
rebuild, tuned colour, tuned clay; side, 3/4, front, roar), `tune_closeups.png` (eye and open mouth
against the sheet), `fire_head_tuned.blend` (the tuned head; `fire_head_sheet.blend` kept as it was).
Lessons 122 to 126 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

## Step 34: eyes that name the mistakes, and a loop that fixes the head on its own

**His ask (voice):** one more upgrade round on the rebuilt fire head, with both eyes run after every
change; compare the eyes with my own look (do they see what I see, what do they miss); and the real
goal: the eyes should find the same mistakes my look finds, so Blender can keep going on its own (find
a problem, fix one step, check) until no problem is left. Head only.

**1. My look first, then the eyes (baseline, the step 33 head).** I wrote my list before running any
eye: skin browner and duller than the sheet's red, horns too long, thin and upright, thin neck and
narrow belly, big cracked tiles for scales, a low narrow crown, a narrow roar with a light mouth
inside, small yellow eyes, no hooked nose or lip frill, a small head for its neck. Form eye 53.2,
colour eye 36.6 (new views without the rig: `models/sheet_eye_views.py`; the colour eye pairs are
made by `models/colour_eye_pairs.py` and its nets run on the Acer, `models/colour_eye_acer.sh`).

**2. The gap eye (`openblendeye/gap_eye.py`).** The form eye and the colour eye each give one number;
neither can say *what* is wrong, so a loop cannot act on them. The gap eye measures named things the
same way on the sheet and on ours (in units of the eye-to-snout distance, Lab colour classes, horns
found by their brown), and flags each one past its line, with words and the knob that fixes it:
skin colour, orange share, horn mass, thickness and spread, crown height, neck depth, scale size, lip
orange, eye size, colour and spacing, face width, belly width, and three for the open mouth (filled,
how light, how pink). Self test: the sheet against itself flags nothing. Three more named checks come
from the form eye's own numbers: snout depth, horn angle, roar angle. `gap_eye.draw()` paints what it
measured over both pictures, which is how I checked each measure against my own eye (crown and horn
measures were wrong at first and were fixed before the loop ran).

**3. Knobs on the head.** `models/sheet_head.py --knobs '{...}'`: crown_len, horn_size, horn_radius,
horn_spread, horn_tilt, neck_scale, eye_radius, eye_spacing, eye_orange, plate_size, belly_width,
frill_len, jaw_depth, and mouth_walls (new: a curtain of dark flesh down the middle of the mouth, hooked
to the jaw hinge, so the open mouth is no longer see-through). Paint knobs (skin, orange, mouth) and the
roar angle are set at render time.

**4. The find-fix-check loop (`openblendeye/fix_loop.py`).** Each round: worst flagged problem, turn
its knob a small and a bigger step (two tries side by side), run both eyes on each, keep a try only if
that problem got smaller, no new problem appeared and neither eye's total dropped; a problem that two
rounds could not fix is marked stuck (it needs a person's look). Two runs, 24 rounds, no hand edits
between rounds.

| | before (step 33) | after the loop |
|---|---|---|
| problems flagged (20 checks) | 12 | 4 |
| gap eye | 54.8 | 73.4 |
| form eye | 53.2 | 55.7 |
| colour eye (Acer nets) | 36.6 | 44.7 |

Kept steps, in order: crown plates 1.6 then 2.56 times longer (crown error 6.0 to 2.5; colour eye 36.6
to 40.3 on this step alone), mouth curtain (see-through mouth 4.0 to 2.4, then 1.1), horns turned back
16 degrees (horn angle 2.5 to 0.2), skin redder (1.36 to 1.17), eyes 20% wider apart (1.35 to 0.12),
cheek frills 1.8 times longer (face width 3.7 to 0.85), more orange (lip orange 1.23 to 0.82), iris
deeper orange (1.22 to 0.26), roar closed from 75 to 69 degrees (1.12 to 0.20).
Stuck (the loop gave up, needs my look): snout depth (the knob deepened the jaw but the chin mark sits
at the jaw's front point, so the measure never moved), crown height (back to 3.6 once the horns lay
back over the crown), skin colour (vivid enough for my eye, the measure wants more chroma than paint
alone gives), mouth filled (the curtain fills it but stays a flat sheet).

**5. Eyes against my look.** They agree on: crown low, skin dull, eyes yellow, mouth inside wrong,
horns too upright. They caught what my list missed: the open mouth was see-through, the eyes sat too
close together, the chin is shallow, the roar opened too wide. They miss what my look sees: the head
is narrow from the front (no check had it; I added "face width" and it flagged 3.7 at once, then the
loop fixed it), the mouth curtain is a flat sheet, the crown is smooth fins where the sheet has jagged
spikes, the frills now ring the face like a mane, scales still read as cracked tiles (the scale-size
measure moves for reasons other than the plates, so it is not trusted), the neck is a straight tube,
no hooked nose. Verdict: the eyes are better than my look at measuring (they put a number on every
named gap and never skip one), and worse at seeing: they only see what someone has taught them to
measure, and nothing about style or how a surface reads.

**Machines:** cloud CPU for builds, renders and both eye passes (two tries at a time); the Acer ran
the colour eye's nets (DreamSim, DISTS) on the baseline, the crown step and the final head.

**Images:** `/mnt/project-files/open-blend-eye/fix_loop/`: `loop_compare.png` (sheet, before, after,
four views, scores), `gap_eye_overlay.png` (what the gap eye measured, sheet over ours),
`fire_head_loop.blend` (the head after the loop, painted, jaw at 69 degrees),
`fire_head_loop_paint.json`, `loop_run1_log.json`, `loop_run2_log.json` (every round's tries and
scores). Lessons 127 to 131 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Run it:**

```
python -m openblendeye.gap_eye VIEWS_DIR              # named problems, flags, GAP score
python -m openblendeye.fix_loop OUT --steps 14        # the loop from the step 33 head
python -m openblendeye.fix_loop OUT2 --start state.json --stuck "snout depth,crown height"
```

## Step 35: a big upgrade of the fire dragon head toward the sheet's look

**Asked (Baibhav, Dec 16, by voice):** a big step, not a nudge: look closely at the sheet and fix the
fangs, the colours and "the pattern separation of color", and the angles and curves, which were "too
geometrical" where the sheet has calm hand-sketched curves; "go even hard on color scheme". Two ideas of
his on top: turn the sheet to grey and find its pencil-sketch outlines, inside lines included, as a
target; and go deep with a colour picker to get the dragon's colours region by region.

**Two new eyes (his two ideas):**

* **Colour picker eye** (`openblendeye/colour_picker.py`). Every pixel of the head goes in a zone by
  its Lab colour: horn, iris, dark seams and tips, fangs, mouth inside, the big orange bands (belly,
  lips), the small hot orange rims and seams, and the red skin cut by lightness into shadow, mid and lit
  tops. Each zone's colour is its median (the picker) and its share of the head. The sheet's palette:
  scale shadows #7d221d (23%), red skin #a72e26 (19%), lit tops #d84638 (8%), belly and lips #e06f2e
  (15%), hot rims #e66130 (2%), dark ink #521311 (15%), horns #6f4230 (10%). Ours against it in
  CIEDE2000 per zone, one PICKER score, and named checks for the loop. Sheet against itself: 99.9.
* **Line eye** (`openblendeye/line_eye.py`). A pencil sketch of each panel (grey, colour-dodge over
  its own blur, the dark strokes kept and thinned), the same for our render placed on the sheet by the
  eye and snout points. It scores the outline and the inside lines (how many of the sheet's strokes
  ours has near them), line density, how much of the outline's bending is in hard corners (the "too
  geometric" measure: the sheet bends 49% in corners, step 34 bent 60%), and which way the inside
  lines run (the scale arcs). Sheet against itself: 100.

**What changed on the head** (`models/sheet_head.py`, each a knob, 0 gives the step 34 head):

* scales: overlapping pointed shingles laid in rows like roof tiles, instead of cracked Voronoi tiles;
* plates and spikes: the spine of each plate bends back along its length and the trailing edge
  hollows, a flame or claw shape instead of a straight leaf; the cheek frills narrower and pointier;
* crown: many jagged plates of mixed length in a centre row and three side rows, standing up;
* mane: long layered curved plates down the back of the neck (the step 34 neck had a few short ones);
* neck: leans forward to the chest and widens toward it, built as level slices (a bent tube folded);
* fangs: the sheet's full rows, a long fang near the front of each jaw, every second tooth longer;
* horns: ring segments, thicker at the root;
* mouth: a hollow with cheek walls and a throat instead of one sheet;
* the roar pose (`models/sheet_eye_views.py --lift`): the upper head lifts 25 degrees on the jaw
  hinge, fading out into the neck, while the jaw drops; the angle between the jaws stays the same.
  Before, only the jaw dropped and the lower teeth hung straight down the throat, so the roar read as
  a closed mouth.

**Colour:** the paint now uses the picked palette with crisp zone edges (each scale its own shade
between shadow and mid red, lighter at the tip, a dark overlap line and a hot orange rim on its free
edge; the belly and lip bands cut sharp; every spike with a dark ink edge, an orange lit edge and a
burnt tip). Then the paint loop (`models/colour_match.py`): render, pick each zone off the render,
move that zone's paint by the gap in Lab, darken the seams by how much ink the head shows; 7 rounds,
PICKER 80.7 to 87.2. Add-ons searched for this stage: Color Helper and img2mat (free, Blender
extensions site), Palette Grabber and Color Extractor (paid, Superhive). From their listings they take
colours from a whole image; none checks a render against a reference zone by zone, so the loop is ours
and nothing new went into the bundle. LoopTools and the rest of the bundle were not needed.

**A bug found:** the eye views painted the head after the roar camera was set, so the paint (which
reads world positions) cut the jaw's lip band and belly on the opened jaw. Now it paints in the rest
pose. The step 34 head re-rendered with the fix scores colour eye 45.4, gap 71.5 (reported 44.7, 73.4).

**Scores, step 34 head to step 35 head:**

| eye | step 34 | step 35 |
|---|---|---|
| colour eye (Acer nets: DreamSim, DISTS, colour) | 44.7 | 53.9 |
| gap eye (named checks) | 73.4 | 79.0 |
| form eye (clay shape) | 55.7 | 55.5 |
| line eye (pencil sketch) | 39.4 | 41.4 |
| colour picker | 83.8 | 87.2 |

Colour eye per view: front 44.2 to 54.9, side 43.7 to 55.4, 3/4 47.6 to 55.9, roar 43.1 to 49.2. Its
colour part alone went from about 54 to 67.

**My look against the eyes.** Better, and the eyes agree: colour and zone separation, the crown, the
face width from the front, the broad chest, the open roar. Still off, the eyes flag it: the sheet has
3 times as much dark ink (14% against 5%; the seam paint is at its limit, the sheet's shading is deep
in the crevices), fewer inside lines than the sheet (x0.36), the outline still bends in hard corners
(57% against 49%: many small spikes), the snout is shallow at the chin (the chin mark problem from step
34). Still off, my look sees and the eyes do not: the fangs read as a comb (all the same white, no
gum line showing), the belly plates are smooth with no dark outline, the neck scales are smaller and
more even than the sheet's big ragged plates, the frills are flat blades seen edge on from the side,
the horns are smooth with no plate edges, the tongue does not show in the roar. I did not add checks
for these yet; the fangs and the tongue are the clearest next ones.

**Machines:** cloud CPU for builds, renders, the four cloud eyes and the paint loop (two variants at a
time); the Acer ran the colour eye's nets on the step 34 head (re-rendered) and the final head.

**Images:** `/mnt/project-files/open-blend-eye/big_upgrade/`: `big_upgrade_compare.png` (sheet,
before, after, four views, scores), `pencil_lines.png` (the line eye: sheet sketch, our sketch, both
outlines), `palette_sheet_vs_ours.png` (the picked palette, ours beside it), `fire_head_s35.blend`
(the head, unpainted; the paint is `paint_s35.json`, applied by the eye views), `state_s35.json`
(knobs, jaw 80, lift 25). Lessons 132 to 137 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Run it:**

```
python -m openblendeye.colour_picker --sheet OUT                 # the sheet's palette
python -m openblendeye.colour_picker VIEWS_DIR --swatch sw.png   # ours against it
python -m openblendeye.line_eye VIEWS_DIR --draw lines.png       # pencil sketch eye
python models/sheet_head.py --out head.blend --knobs "$(jq -c .knobs state_s35.json)"
python models/colour_match.py --blend head.blend --state state_s35.json --out cm --rounds 4
python models/sheet_eye_views.py --blend head.blend --out v --paint cm/paint.json --jaw 80 --lift 25
```

## Research note (Dec 16): four outside tools checked

Read only, nothing installed. Full notes in [TOOL_RESEARCH.md](TOOL_RESEARCH.md).

- **Poly Haven:** use it at the lighting stage. Assets CC0 and free; the official add-on is paid for
  now, so we write our own free fetch tool on their public API (HDRIs first, 1K or 2K for the Acer).
- **UniRig** (and its successor TokenRig): first-pass skeleton and skin weights; MIT; needs a CUDA GPU
  with 8 GB (14 GB for TokenRig), so cloud GPU only. Try at the rig refit only if our coded rig is slow.
- **Hunyuan3D:** newest is Hy3D 3.6 (Nov 27, 2026), hosted only; open 2.1 needs 10 to 29 GB. Image to
  3D, so not our path; at most a throwaway reference.
- **MapAnything:** Meta and CMU's photo-to-real-scene reconstruction. No use for the dragon.

## Step 36: the whole fire dragon from the sheet (head and body)

**Asked (Baibhav, Dec 16, by voice):** our dragon looks like "a child of the main dragon", small and
cute. Build the whole dragon the same way as the head, hoping for about 53% in one run (I said that was
a fair goal, not a promise). The brief: fix the proportions so it reads as a big, powerful adult; all
the eyes on every change; add a check where my own look sees a mistake the eyes miss; use the Acer and
the cloud in parallel; look for a free add-on first; no cloth, storm dragon untouched, no rig or fight
animation refit.

**Result:** colour eye on the whole dragon **41.4 to 58.8** (four views, same cameras), proportion eye
76.3 to 86.4. It now reads as a big adult (small head on a long neck, heavy chest and legs, long
tail), not a baby. It is still stiff and blocky (see "still off").

**The build** (`models/sheet_body.py`, every proportion a knob, the state in
`examples/fire_body/state_s36.json`):

* the step 35 head, placed by the sheet's snout and eye points on the turnaround's side view (it comes
  out 0.59 of the head build's size: the sheet's head is about 14% of the body's length);
* the body traced off the turnaround side view (trace frame 0.016 m per px): 19 torso stations (top,
  belly, half width from the front and back views), lofted as rounded rings; the neck root from
  inside the head's neck down into the chest; four legs in the sheet's walking stance (Catmull-Rom
  tubes through hip, knee, ankle, foot), toes and claws; shoulder, thigh and chest muscle masses;
  voxel remesh and smooth into one skin;
* separate pieces: back and tail spikes as leaning plates, the tail spade, wing membranes as a fan from
  the wrist with scalloped free edges, wing bones and claws;
* paint: the step 35 picked palette as a shader (scale cells between red shadow and red mid, lit
  tops, ink seams, a bump, crevice darkening by ambient occlusion), the orange chevron belly band down
  neck, chest, belly and tail, red membranes with a dark free edge.

**New eyes for the whole body:**

* **Whole-body colour eye** (`models/body_eye_pairs.py`, layouts `openblendeye/sheet_layouts/
  fire_body.json` and `storm_body.json`): the turnaround's front, 3/4, side and back, each against
  ours, with the storm dragon's turnaround as the "different dragon" baseline. The nets run on the Acer
  (`models/body_nets_acer.sh`, short NET lines back, `models/body_netin.py` writes them in).
* **Proportion eye** (`openblendeye/body_eye.py`): the same named measures on the sheet's mask and on
  ours. Front and back: belly clearance under the chest (long legs read as a foal), torso width, leg
  thickness, stance width. Side: clearance under the chest and the belly, leg thickness. Plus outline
  overlap per view. Sheet against itself: 100, no problems.
* **Colour picker and line eye on the body** (same file): the head picker's zones (dark ink, orange,
  red shadow, mid, lit) as share of the body and median colour, and the pencil sketch's inside line
  density and corner share.

**The loop, ten builds** (colour eye / proportion eye / picker):

| build | what changed | colour | proportion | picker |
|---|---|---|---|---|
| old dragon | the lookdev model | 42.0 (41.4 at the new 3/4 camera) | 76.3 | 44.1 |
| b1 | first build from the trace | 56.8 | 61.1 | 52.0 |
| b2, b3 | thicker legs and muscles, deeper chest, rounder torso, bigger spikes, less glow | 59.0, 59.6 | 69.1, 66.0 | 56.6, 54.3 |
| b4, b5 | proportion eye: chest keel lower, thicker shins, hind feet closer | 58.9, 58.6 | 85.7, 86.4 | 54.8, 55.0 |
| b6 | 3/4 camera refit (below), crevice shading | 57.8 | 86.4 | 50.9 |
| b7 | chest pushed forward, bigger spade: pecs looked like two balls, dropped | - | 85.2 | - |
| **b9** | picker eye: red membranes (they were orange), more ink and lit tops | **58.8** | **86.4** | **61.1** |
| b10 | membranes a little more orange | 57.9 | 86.4 | 59.0 |

b9 is the keeper: b3 is 0.8 higher on the colour eye, but its legs read long and its proportion score
is 20 points lower. The colour eye moved little after b2 (57.8 to 59.6) while the proportions and the
palette got much closer: it judges the overall look and texture more than build.

**The 3/4 camera.** The 360 eye fitted the 3/4 drawing at 53.6 degrees on the old model's landmarks.
A sweep of the outline eye over azimuth and height fits the rebuilt body best at 35 degrees, eye level
(outline overlap 57 to 71). The old model fits better there too (62 to 69), so both are compared at 35.

**What the eyes caught that I missed:** the front view's long legs under the chest (belly clearance
twice the sheet's in b1, a foal), feet too thin at the ground, hind feet too far apart from behind, the
membranes far too orange (sheet: red, 1% orange from behind; ours 23%), a third of the sheet's dark ink.

**What I see and the eyes do not (no check yet):** the first shoulder spike reads as a dark stick; the
neck is a straight column in the 3/4 view (the sheet's S curve holds the head high and forward); front
and back read as a box (the sheet shows round shoulders and dark crevices between the muscles); the
tail spade shows as a T from behind; the skin's cell noise is busy where the sheet's shading follows
the muscles.

**Still off, the eyes flag it:** the chest hangs a little low (front 0.098 against 0.128, side 0.041
against 0.059: the sheet's front and side views disagree a little, the knob can't satisfy both),
hind feet and hips still wide from behind, dark ink 9 to 18% against the sheet's 15 to 22%, fewer inside
lines than the sheet.

**Add-ons searched:** AutoCreatures, Meat Machine (muscle block-ins in geometry nodes), Blob Fusion and
Bsphere Tool are paid (Superhive), so none went into the bundle. The free path is the one we use:
lofted tubes and ellipsoids, Blender's voxel remesh and corrective smooth.

**Machines:** cloud CPU for builds (about 3 s), renders (about 50 s for four colour and four clay
views) and the four cloud eyes; the Acer ran the nets for all ten builds and the old dragon in
parallel. Blender on the Acer was not needed this round.

**Needs refitting later (not done):** the fire rig (bones sit in the old body), the fight animation,
and the wing bones and legs for the new proportions.

**Images:** `/mnt/project-files/open-blend-eye/whole_dragon/`: `whole_dragon_compare.png` (sheet,
before, after, four views, scores), `renders_vs_sheet.png`, `fire_dragon_whole_s36.blend`,
`state_s36.json`, `sheet/` (the turnaround's four views cut for the eyes). Lessons 138 to 143 in
[DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Run it:**

```
python models/sheet_body.py --head fire_head_s35.blend --paint paint_s35.json --out dragon.blend \
    --knobs "$(jq -c .knobs examples/fire_body/state_s36.json)" --bodypaint "$(jq -c .bodypaint examples/fire_body/state_s36.json)"
python models/body_views.py --blend dragon.blend --out v --clay        # front, 3/4, side, back
python models/body_eye_pairs.py v/renders examples/fire_body/pairs/NAME
python -m openblendeye.body_eye examples/fire_body/pairs/NAME           # proportion, outline, picker, lines
bash models/body_nets_acer.sh BRANCH NAME                               # on the Acer: the look nets
echo "NET ..." | python models/body_netin.py && python models/body_eye_pairs.py --score examples/fire_body/pairs/NAME
python models/body_compare.py out.png examples/fire_body/pairs/BEFORE examples/fire_body/pairs/AFTER "before" "after"
```

## Step 37: the clay dragon (one body from masses, anatomy kits, trace overlay eye)

**Why:** Baibhav's notes on step 36: wings bolted on instead of arms turning into wings, a neck split
in the middle, "polio/lego" legs with no muscle, a straight body where the sheet's belly curves, a
yellow belly band that breaks the curve, straight horns, rounded spikes, a cartoon face, loose claws,
a plain body. He handed the whole thing over to run on its own, in rounds, until it was worth showing.

**What changed in the app (works for any creature, not just this dragon):**

- `openblendeye/clay.py`: a voxel clay body. Every mass is a signed-distance shape blended in with a
  smooth union, so it melts into the body with no seam; marching cubes gives one closed skin with a
  label per vertex; floating crumbs are dropped. Also an outline trim (built, off by default).
- `openblendeye/anatomy.py`: anatomy kits on bone frames: lion-style foreleg, digitigrade hind leg,
  the arm a wing grows out of, an S-curved neck with side muscles, a tapering tail. Muscle grows
  slower than the limb.
- `openblendeye/parts.py`: horns graded root to tip, blade spikes, hooked claws, teeth, wing fingers,
  membrane fans with a scalloped edge.
- `openblendeye/clay_paint.py`: paint read off the shape: creases dark, tops lit, a key light from
  above, Voronoi scales with a rim light, belly plates as chevrons along the spine.
- `models/trace_overlay.py`: a new eye. Our outline drawn straight into the sheet's side and front
  views with the same ruler and no fitting. It showed in one picture what the fitted eyes hid.
- `models/clay_closeup.py`, `models/clay_compare.py`, `openblendeye/sheet_outline.py`.
- `models/clay_dragon.py`: the fire dragon traced from the sheet and built from all of the above.

**How it went:** 35 build rounds (c1 to c35, each about 20 s to build and render on the cloud CPU).
Big turns: the pot belly was a cross-section problem (two rows of torso stations fixed it); the outline
trim matched outlines but left slabs, so it went off; muscle times leg size made slabs; the last
round's close look found crest spikes growing out of the chest and a black line across it (a spine
curve that doubled back), and an orange lamp of a belly (plates measured by angle, not width).

**Scores (step 36 keeper b9 to step 37 final):** see the table in the report and
`examples/fire_body/pairs/clay_final2`. Colour eye 58.8 to 62.1, colour picker 61.1 to 66.2,
lines 61.1 to 62.8, proportion 86.4 to 81.2, outline 74.6 to 70.5. The proportion and outline
eyes fit each part into its own box, and the trace overlay (no fitting) shows the new side outline
sitting on the sheet's, so I trust the overlay over those two numbers here.

**Still off:** muscle reads soft (no deep crevices between masses); the face is heavy and a bit pug in
the front view; crest spikes are smaller than the sheet's; wings are flat sheets; back view hips too
wide; skin pattern too even.

**Machines:** cloud CPU for builds, renders and four cloud eyes; Acer for the look nets
(`body_nets_acer.sh`), in parallel. Nothing installed anywhere.

**Needs refitting later (not done):** the fire rig, the fight animation, the wing bones and the legs
all sit in the old step-36 body. The storm dragon is untouched.

**Images:** `/mnt/project-files/open-blend-eye/clay_dragon/`. Walkthrough:
[CLAY_WALKTHROUGH.md](CLAY_WALKTHROUGH.md). Lessons 144 to 151 in [DRAGON_LESSONS.md](DRAGON_LESSONS.md).

**Run it:**

```
python models/clay_dragon.py --out dragon.blend --knobs '{"voxel":0.011}'
python models/trace_overlay.py dragon_mesh.npz overlay.png
python models/body_views.py --blend dragon.blend --out v --size 900 --samples 48 --clay
python models/clay_compare.py cmp.png "new:v/renders" "clay:v/clay"
python models/body_eye_pairs.py v/renders examples/fire_body/pairs/NAME
python -m openblendeye.body_eye examples/fire_body/pairs/NAME
```

## Step 38: hard edges, round 2 of the clay dragon (Dec 16)

**What:** four hard-edge tools in `openblendeye/clay.py` (polytope, chisel, groove, seams), used to
rebuild the fire head as bony planes (wedge snout tapering to the nose, brow ledge with an angry V,
cheekbone keel, flat jaw floor, lip line) and to crease the limbs against the body. Crest of 40 spikes
along neck, back and tail, the tail saw lowered to the overlay. Wing membranes sag between the bones,
with deeper scallops on the free edge and thicker finger bones. Skin: bent scale rows and large painted
patches. From the eyes: slimmer legs, narrower hips, brighter wings and mid red, stronger key light.

**Scores (step 37 final2 to step 38 final3):** colour eye 62.1 to 62.9; colour picker 66.2 to 68.0;
lines 62.8 to 65.2; proportion 81.2 to 81.1; outline 70.5 to 68.7 (side 74.6 to 75.5, the overlay puts
the side outline and the tail saw on the sheet's line). Pairs in `examples/fire_body/pairs/clay_final3`.

**Still off:** next to the sheet it still reads as a clay toy. Legs are smooth tubes with no striated
muscle; scales are paint, not relief; the light is a shader's, not a painter's; the head is angular but
long and blocky in the front view; the back view hips read wide because the sheet is drawn from above.
Each round now moves the eyes by about a point (lesson 157).

**Machines:** cloud CPU for builds, renders and four eyes; Acer for the look nets. Nothing installed.

**Needs refitting later (not done):** fire rig, fight animation, wing bones, legs. Storm dragon untouched.

**Images:** `/mnt/project-files/open-blend-eye/clay_dragon/` (`clay_dragon_compare_v2.png`,
`head_closeups_v2.png`, `trace_overlay_v2.png`, `fire_dragon_clay_v2.blend`). Walkthrough sections 8
and 9 in [CLAY_WALKTHROUGH.md](CLAY_WALKTHROUGH.md); lessons 152 to 157.

## Step 39: the sculpt pass, round 3 of the clay dragon (Dec 16)

**What:** a sculpt pass on the finished mesh (`openblendeye/sculpt.py`): each limb muscle gets a full
belly pinched at its ends and light fibre grooves along its own axis, from the labels alone, so it works
on any creature. True scale relief: the scale and belly-plate pattern becomes real displacement on a
subdivided body. Cheek frills fan out sideways, which gives the sheet's wide, spiky face from the front.
Longer claws were tried and dropped (they ran through the floor in the overlay).

**Scores (step 37 final2, step 38 final3, step 39 final4):** colour eye 62.1, 62.9, 63.9; colour picker
66.2, 68.0, 69.8; lines 62.8, 65.2, 71.2; proportion 81.2, 81.1, 81.5; outline 70.5, 68.7, 68.9 (side
74.6, 75.5, 76.0). Pairs in `examples/fire_body/pairs/clay_final4`.

**Still off:** the legs are still smooth columns with patchy creases next to the sheet's knotted muscle;
the light is a shader's, flatter than the sheet's painted light; the head is long from the front; the
back view's hips read wide (the sheet is drawn from above).

**Machines:** cloud CPU for builds, renders and four eyes; Acer for the look nets. Nothing installed.

**Needs refitting later (not done):** fire rig, fight animation, wing bones, legs. Storm dragon untouched.

**Images:** `/mnt/project-files/open-blend-eye/clay_dragon/` (`clay_dragon_compare_v3.png`,
`closeups_v3.png`, `trace_overlay_v3.png`, `fire_dragon_clay_v3.blend`). Walkthrough section 10; lessons
158 to 161.

## Step 40: rounds 4 and 5 of the clay dragon, on my own (Dec 16)

**What:** Baibhav handed the dragon over fully. Round 4 added a reusable painter's light
(`openblendeye/lighting.py`: key, two rims, warm bounce, placed around each camera; `--light painter`
on `body_views.py` and `clay_closeup.py`), the big-cat leg kit (elbows out, heavier forearms with an
extensor wedge, knotted muscles and tendons placed on the skin with `anatomy.on_skin`, horn spurs as mesh
blades, longer knuckled toes, a light wrist taper), a narrower head with a ragged cheek fringe instead
of fanned frills, slimmer hips, and belly plates as real stepped shape (`sculpt.plate_pass`). Round 5
started from a step back beside the sheet and the closeups: the chest was a smooth orange balloon and
the hind thighs showed holes. Plates now follow the body's centre profile (`profile_arc`: a plane cut
of the mesh), so the chest has clean bands; a Fill brush (`sculpt.fill_pass`) lifts pockets on the
limbs; on-skin masses melt in (`melt`); knots stay out of creases and fibre strokes; crevice paint
halved (`p_cav` 0.6), which took the last of the "holes". Tried and dropped: wings swung open (outline
fell 6 points; the sheet's wings need lift too), heavier neck root and bigger scales (under a point).

**Scores (final4, final6, final8):** colour eye 63.9, 64.5, 65.0 (step 36: 58.8); picker 69.8, 74.0, 74.0;
lines 71.2, 74.7, 72.5; proportion 81.5, 83.4, 83.4; outline 68.9, 68.3, 68.3. Pairs in
`examples/fire_body/pairs/final8`.

**Still off:** the skin is an even fine speckle where the sheet has larger, clear scales; the neck is a
straight column in the 3/4 next to the sheet's thick curved neck; the wings sit lower and flatter than
the sheet's raised wings; one soft ring remains on each hind thigh. Gains per round are now about a
point: the next real step is a different method (hand sculpting with brushes, or a hand-made scale
texture), not more primitives.

**Machines:** cloud CPU for builds, renders and four eyes (two builds at once ran out of memory: one
at a time); Acer for the look nets. Nothing installed.

**Needs refitting later (not done):** fire rig, fight animation, wing bones, legs. Storm dragon untouched.

**Images:** `/mnt/project-files/open-blend-eye/clay_dragon/` (`clay_dragon_compare_v5.png`,
`closeups_v5.png`, `trace_overlay_v5.png`, `fire_dragon_clay_v5.blend`). Walkthrough sections 11 to
15; lessons 162 to 172.

## Step 41: big scales, the neck's S, the wing lift and the beauty light (Dec 16)

**What:** three new methods, after rounds 4 and 5 had flattened out at about a point each, on
Baibhav's "Do all three". (1) A scale tool (`openblendeye/scales.py`): the clay mesh is split once,
every vertex gets flow coordinates (along and around the spine for the trunk, along and around the bone
chain for each leg and wing arm), and a shingle lattice lays big overlapping scales on them, as real
relief along the normals plus seam, rim and tone attributes that the shader paints into the same
places. Head and belly plates are masked out. (2) The neck's S and the wing lift went into the trace
(`NECK_S`, `WING_IN` in `models/clay_dragon.py`) rather than as brush strokes on the Acer, so every
rebuild keeps them. (3) A beauty pass (`models/beauty_render.py`, light preset `beauty`): framed hero
3/4 with a 110 mm lens, side, front and back 3/4; soft key, hot warm rim, cool sky fill, AgX Punchy at
exposure -0.8, shadow-catcher floor. The eye views keep their old cameras and light so scores compare.

**Scores (step 40 final8, then max_s4, then max_s6 = this step):** colour eye 65.0, 63.3, 66.4;
picker 74.0, 73.2, 76.5; lines 72.5, 68.8, 71.6; proportion 83.4, 80.1, 80.1; outline 68.3, 69.9, 69.9.
max_s4 was the scales alone at their first paint: 14% brighter than the sheet on the side view, colour
eye down. The darker scaled hide (`p_sc_dark` 0.35, full per-scale tone) took it to the best colour,
picker and look-net scores so far. Proportion fell 3.3 points: the back view now reads the hind legs
thinner (0.088 vs the sheet's 0.117) and the feet farther apart; the front had the same three problems
before. Lines fell a point: the scale seams are drawn lines the sheet's painting does not have.

**Tried and dropped:** wing_in 1.0 (the front wings went edge-on, thin blades); light-linking the suns
to the dragon alone (it dimmed the dragon by a third in Cycles 5.3 CPU); relief subdivision on top of
the scales (ran out of memory at 2.5 million triangles).

**Still off:** the soft ring on each hind thigh, the hind legs thin from behind, the snout's fine
sandpaper skin, the wing membranes more orange than the sheet's red, the head smaller and plainer than
the sheet's (no lip frill, eyes small), the 3/4 eye camera still sees a straight neck (the S shows from
the side and in the hero shot).

**Machines:** cloud CPU for builds, renders, four eyes and the beauty renders (one heavy process at a
time); Acer for the look nets, twice, while the cloud rendered. Nothing installed.

**Needs refitting later (not done):** fire rig, fight animation, wing bones, legs. Storm dragon untouched.

**Images:** `/mnt/project-files/open-blend-eye/max_dragon/`. Walkthrough sections 16 to 18; lessons
173 to 178. Pairs in `examples/fire_body/pairs/max_s4` and `max_s6`.

## Step 42: the sheet-traced head grafted onto the clay dragon (Dec 16)

**What:** one head pass on the step 41 dragon, then call it max (Baibhav's "Ok proceed"). The clay
body's own head was a long, shallow wedge (a horse's head). The step 35 head, traced from the close-up
sheet and our best head so far, is now grafted onto the body (`openblendeye/head_graft.py`, walkthrough
section 19): skull and jaw go into the clay as distance fields so the neck melts in, the clay skin near
the head is pulled onto the traced skin and takes its picked paint, and horns, crown plates, frills,
eyes, lids, teeth and mouth come over as painted parts. Placed by the eye landmark, scale 0.60, pitch
2 degrees (89% side outline overlap on the head). Then three fixes from looking at the close-ups: the
cheek frills shrunk to 0.65 toward their roots (they read as a lion's mane on the big body), the
yellow capped in the crown and frill paint (the sheet's are deep red), and the snout smoothed (the body
shader's Voronoi scale displacement was still running under the head; now masked by the graft weight,
and the graft's own fine relief is pulled only 35% at the nose). Eyes glow a little (emission 0.8).
Body, scales, neck, wings and lighting are as step 41.

**Scores (step 41 max_s6 -> step 42 head_g3):** head colour eye on the whole dragon (new: close-up
sheet's side, 3/4 and front, `models/head_on_body_views.py`) 38.8 -> 50.3 (side 26.9 -> 47.7, front
45.6 -> 54.2, 3/4 43.9 -> 49.1). Whole-dragon colour eye 66.4 -> 65.8 (front 62.5 -> 61.3, others
within a point: the head is a few percent of those pictures). Picker 76.5 -> 77.2, lines 71.6 -> 72.3,
proportion 80.1 -> 80.9 (5 -> 4 problems, none on the head), outline 69.9 -> 69.5 (side 77.3 -> 74.9:
the new crown and horns stand higher than the turnaround draws them).

**Still off:** horns plain brown tubes (the sheet's are ridged and darker at the base), crown plates
stand taller than the turnaround's, the neck right behind the head is thicker than the close-up sheet
draws it, eyes small, no open-jaw pose on the whole dragon, the front frill fan is even where the
sheet's is ragged. The body's own gaps from step 41 (thin hind legs, thigh rings, orange wings) remain.

**Machines:** cloud CPU for the graft fit, builds, renders and the four body eyes (one heavy process at
a time); Acer for the look nets on three pairs folders (`models/nets_acer.sh`), while the cloud ran the
beauty pass. Nothing new installed on the Acer; OpenCV added in the cloud workspace for the line eye.

**Images:** `/mnt/project-files/open-blend-eye/head_pass/` (head_compare.png, hero_before_after.png,
beauty_*.png, trace_overlay.png, fire_dragon_head_pass.blend). Lessons 179 to 183. Pairs in
`examples/fire_head/pairs/s41_on_body`, `head_g3_on_body`, `examples/fire_body/pairs/head_g3`.

## Step 43: neck mane and more spikes on the back (Dec 16)

Baibhav's correction: no dragon body goes without spikes; spikes on the neck to make it read wide, and
a few more on the body. The old crest did have neck spikes, but they marched from the spine through
the withers and sat buried inside the shoulder clay. Now `models/clay_dragon.py` has `neck_mane()`:
plates set on the neck's own curve stations (8 rows from just behind the head to the withers), each
row a dorsal plate plus two side plates at 70 degrees splaying outward, growing toward the withers,
with alternating side size so the edge reads ragged. The body crest starts after the neck
(`mane_gap`) so the two don't overlap. Down the back, each crest station in the front 65% of the spine
now also gets a pair of side plates 18 degrees off the top line, pushed 0.03 out of the skin, at 0.75
of the crest height (walkthrough section 20). Head, scales, wings, legs and lighting are as step 42.

**Scores (step 42 head_g3 -> step 43 mane_m2):** whole-dragon colour eye 65.8 -> 66.5 (front 61.3 ->
62.5). Head colour eye on the body 50.3 -> 51.6 (front 55.4). Picker 77.2 -> 77.4, lines 72.3 ->
73.2, outline 69.5 -> 70.1, proportion 80.9 -> 80.9 (4 problems, all legs and stance: front
clearance, leg thickness in side and back, back stance).

**What changed by eye:** the front view now has the neck flanked by spikes, so it reads wider; the
back view shows rows of spikes between the wings instead of a smooth tube; the hero shows a mane
running down from the crown.

**Still off:** the side mane plates mostly hide behind the neck in the pure side view; the back rows
stop at the hips; horns plain, eyes small, thin hind legs, thigh rings and orange wings as step 42.

**Machines:** cloud CPU for builds, renders and the four body eyes; Acer for the look nets
(`models/nets_acer.sh`) while the cloud rendered. Nothing installed.

**Images:** `/mnt/project-files/open-blend-eye/neck_spikes/` (before_after.png, beauty_*.png,
fire_dragon_neck_spikes.blend). Lessons 184 to 187. Pairs in `examples/fire_body/pairs/mane_m2`,
`examples/fire_head/pairs/mane_m2_on_body`.

## Step 44: the storm dragon through the fire dragon's steps (Dec 16)

Baibhav locked the fire dragon and asked that OpenBlendEye be able to do this itself, then do the same
for the second dragon. The fire dragon's steps (sheet trace, block, clay, leg kits, scales, head, spikes,
light, eyes) lived in one script with fire numbers in every function. Now `openblendeye/creature.py`
runs the same order for any creature from a plan file (`plans/storm.json`): the sheet, its ruler and
colour rules, a centre line, leg joints, head and antler points, fur, paint, scales and cameras. New
kits for what the fire dragon never had: `sheet_trace.py` (measures depth and fur along a centre line,
steps over painted lightning), `fur.py` (flame-shaped locks: mane, ruff, cheeks, beard, chest and
tail tufts), `head_kit.py` (a head from two points and a shape table: snout, jaw, brows, slit-pupil
eyes, fangs, whiskers) and `parts.antler`. Lightning streaks are painted in the body's own
length-and-around coordinates. The eyes take a plan (`body_eye_pairs.py --plan`) and storm colour
zones (`body_eye --zones storm`: three blues, pale, beige). The fire builder is unchanged.

**Scores (old look-dev storm -> new storm, same eyes, 720 px, 24 samples, painter light):**
proportion 63.5 -> 85.2 (5 problems -> 2), outline IoU 64.5 -> 73.3 (3/4 40.0 -> 66.0, side 61.0 ->
71.9), colour picker 59.5 -> 72.8, lines 66.5 -> 74.4. Thirteen builds, all eyes after each.

**What ran alone and what needed a hand:** the runner did the trace, blocking, legs, head, skin,
scales, belly plates, fur, streaks, paint, renders and all eyes from the plan. By hand, read off the
sheet: the centre line, the leg joints, the head's two points, the antler points, and every fur,
paint and leg number in the plan (tuned over the 13 runs by looking at the eyes' numbers and the
pictures). The outline trim is off for the storm (its panels do not line up; it shaved the legs).

**Still off:** front legs short and column-like (no clear elbow in the side view); round discs on
the hind thighs; head small with a plain snout; antlers thinner and straighter than the sheet's; tail
tuft spiky instead of soft; back view shows the tail tuft end-on as a white lump; hide reads slightly
washed out (light blue share 0.11 vs 0.24 in the 3/4 view); belly plates make a V pattern down the
chest where the sheet has flat bands. Two proportion checks still flag (front clearance, side chest
height); both are fire-shaped checks that count the gap under the chest, which the storm's chest tuft
fills (lesson 193).

**Machines:** cloud CPU for builds, renders and eyes (one heavy Blender at a time); Acer for the look
nets on both pairs folders. Nothing installed anywhere.

**Images:** `/mnt/project-files/open-blend-eye/storm_dragon/` (storm_compare.png, storm_hero.png,
storm_side.png, storm_four_views.png, storm_trace_overlay.png, storm_dragon.blend, storm_plan.json).
Lessons 188 to 194, walkthrough section 21. Pairs in `examples/storm_body/pairs/before_lookdev`,
`after_s13`.

## Step 45: the dragon fight environment from a plan file (Dec 16)

Baibhav said yes to the environment plan: the storyboard's peak above a sea of clouds at dusk, the gap
the dragons fight across, and a storm finish. `openblendeye/environment.py` builds the whole set from
`plans/env_dragon_peak.json` on top of the fight file (cameras and shot markers stay as they were):

- **Rock**: the main peak, a sister spire across the gap and eleven far peaks, each a list of prism
  and box blocks fused by a voxel remesh, then carved (Voronoi cliff facets, cracks, rock layers,
  noise). The fire dragon's landing ledge is flattened back after carving. Only what the ten cameras
  see is built.
- **Paint**: grey-brown layer bands, dark cracks, dust on top faces, a wet look in the storm, and
  distance haze in the dusk or storm colour.
- **Clouds**: two cloud sheets with a back-lit cut-out shader for the far sea and one real volume box
  only near the cameras (the 2 GB GPU budget).
- **Sky**: sky texture under a dusk ramp (orange horizon to deep blue top, glow on the sun side),
  turning into a dark storm sky through the scene value `obe_mood` (0 dusk, 1 storm) keyed on the
  timeline from frame 330 to 380.
- **Storm**: spiral cloud deck overhead, rain from frame 400, a forked bolt at frames 389 to 394,
  lightning flashes in the clouds behind the storm dragon in shot 3, and a cool key light.
- **Dragons**: both locked models appended unchanged and placed at the fight rigs' positions.

`openblendeye/env_shots.py` renders one still per storyboard shot and runs a new **environment eye**
(`openblendeye/env_eye.py`): framing of each dragon, peak scale and skyline jaggedness in wide shots,
how well each dragon stands out from its background, and brightness and colour against dusk or storm
targets. It ran after every change.

**Eye (set score, mean of ten shots):** first build 82.6, second 84.0, third 86.4, final (1280 px,
64 samples) 85.6. Per shot final: wide 83.7, fire lands 81.6, storm hovers 98.5, launch 73.1, impact
95.0, flurry 91.0, apart 95.2, roar 83.2, strike 96.7, fall 58.4. The fall shot is held at frame 440
on purpose (both dragons in view before the pull back); the eye's wide-shot rule wants them smaller.

**Fixed along the way:** white unpainted copies of the dragons in the old fight poses (the old rig
meshes, drawn by Cycles despite render visibility off; now removed from the set file); a peak that
read as stacked plates (taller tapering summit, wider spires); hard stripes in the spiral sky (swirl
map) and a spiral with a huge clear hole over the roar shot (eye size in metres); a bolt that read as
a white pole (forked, thin); a storm too dark to read (lighter storm sky, cool key light).

**Still off:** the dragons are static models (no rig refit yet), so poses do not act the shots (no
landing wings, roar, launch or fall); no fire, smoke, shockwave or white-flash frames yet; in the
strike shot the spiral deck is seen edge-on as pale streaks and the flash bleaches the storm dragon;
the wide shot's flat ledge plus summit still reads a little like a tower; far peaks are flat pink
cut-outs; the launch camera never sees the fire dragon, so that still shows the storm dragon only.

**Machines:** cloud CPU only. The Acer was listed online but Desktop Commander calls stayed pending,
so nothing ran there. Blender 5.3.1 as a Python module in the cloud workspace (as earlier steps did);
nothing new installed, no outside assets.

**Files:** `/mnt/project-files/open-blend-eye/environment/` (s01 to s10 stills, contact_sheet.png,
env_eye.json, env_plan.json, dragon_fight_environment.blend). Lessons 195 to 201, walkthrough
section 22.

## Step 46: both dragon rigs refit and the fight moved into the set (Dec 16)

Baibhav said "Proceed" to the plan: refit both rigs to the locked models, move the Dec 13 fight onto
them inside the step 45 set, fix the storm dragon's washed colour and use one dragon scale, then render
a rough 20-second preview. The models' shapes were not changed.

- **Rigs** (`openblendeye/rig_refit.py`): the fire dragon's skeleton (spine, neck, jaw, four legs, two
  wings with three fingers each, tail) comes from the numbers that built it; the storm dragon's long
  spine, legs and head come from `plans/storm.json`. Bone heat works on the storm dragon's voxel copy
  but gives zero weights on the fire dragon's open clay shell, so the fire dragon is weighted by distance
  to the bones each body region may follow, smoothed on an even sample of the skin, with the jaw split
  on the mouth line. Parts copy the body's weights; the wing membrane follows its fingers and blends into
  the flank.
- **Motion** (`models/dump_fight_motion.py`, `models/refit_preview.py`): the old bones' world motion is
  saved, then each new bone takes the old bone's change of rotation from rest; the storm spine is laid
  along the old spine path by arc length. Planted feet are held by IK where a toe is on the ledge and
  still.
- **Set**: both dragons at model size (one scale for the film), each shot's exposure keyed from the
  environment plan (the set file had kept 0.5 for every shot), and a blue tint on the storm dragon's
  hide and mane that grows with how pale a colour is, tuned on shots 3 and 8.
- **Preview** (`models/preview_eyes.py`): 480 frames at 640x360 in Cycles (8 samples, denoised), the
  environment eye on each shot's frame, a contact sheet and an H.264 video.

**Eyes:** set eye on the moving preview 90.5 (stills in step 45: 85.6). Per shot: wide 82.2, fire lands
88.3, storm hovers 98.7, launch 100.0, impact 96.3, flurry 99.9, apart 82.7, roar 93.4, strike 96.8,
fall 66.2. Motion eye against the old fight: foot slides on the fire dragon 16 (70 before the IK hold;
the rest at lift-off), pops over 5 cm about the same as the old fight's fast animation. Pose sheets and
close renders at key frames: wings spread and fold, no visible tears.

**Still off:** the storm dragon rolls belly-up in the flurry (the old animation's own roll); in the
apart shot the storm dragon is out of frame; in the launch shot the camera never sees the fire dragon
(the eye scores it 100 because the plan lists the storm dragon only); the fall shot still reads too
wide (66.2); the fire dragon's feet slide a little as it lifts off; the storm dragon's belly is a little
brown under the dusk sun; fast moves pop as in the old fight; no fire, smoke, shockwave or flash yet.

**Machines:** cloud CPU only. The Acer showed offline in Desktop Commander both times it was checked.
Workbench and Eevee can't render here without a graphics library, which was not installed, so the
preview is in Cycles. Nothing new installed, no outside assets.

**Files:** `/mnt/project-files/open-blend-eye/preview/` (dragon_fight_preview.mp4, contact_sheet.png,
preview_eye.json, refit_report.json, dragon_fight_preview.blend). Lessons 202 to 209, walkthrough
section 23.

## Step 47: storm dragon upright, bodies loosened, cameras framed, and a pose eye (Dec 16)

Baibhav said "Proceed" to the step 46 rating (6 out of 10 as a preview) and added that the storm
dragon is upside down and both dragons are too stiff. Later, on the same task, he set the rule that
the eyes are for me: I look and score with them before he sees anything, so he only gets real calls.
The models' shapes were not changed.

- **Storm dragon upright** (`openblendeye/motion_polish.py`, `upright`): only spine bones that lie flat
  can say which way is up, so they are the anchors; the turn that puts each one's back to the sky is
  filled in between them, smoothed over time and held to 30 degrees a joint. The head is in the chain.
  Belly-up frames 41 to 0; mean head roll 37 to 2 degrees.
- **Body wave** (`body_wave`): a wave runs from head to tail along the storm dragon's spine, up-down and
  sideways, bigger toward the tail, bone lengths kept. It eases on the frames where a hit lands.
- **Looser fire dragon** (`flex_track`, table `FIRE_FLEX` in `models/preview_v2.py`): bigger neck, tail
  and wing turns, each a frame or more behind the one before it, plus a small sway.
- **Cameras** (`openblendeye/framer.py`): the wide, launch, impact, apart, roar and fall cameras are aimed
  and zoomed on every frame to hold the planned dragons. The storm dragon waits off screen until shot 3,
  as in the storyboard. Motion blur is on (half a frame), for the fast moves that jumped.
- **Plan**: the launch shot lists both dragons; the fall shot's check frame is the end of its pull back.
- **Pose eye** (`openblendeye/pose_eye.py`), new: reads every frame's bones and cameras. Upright, flex
  (signed joint swing), wave, coverage on every frame of a shot by shot kind, rock blocking the view
  (a ray from the camera to the bones), and dragons in a shot but missing from its plan.
- **The loop, run by me before showing anything**: the pose eye on the first v2 found the storm dragon
  out of the impact shot on every frame and out of the roar for part of it, and the fire tail still
  stiff; fixed. The first full render showed a ghost of the storm dragon on the first frame of shot 3
  (motion blur across its jump on stage) and the apart shot as two specks; the over-the-shoulder camera
  that replaced it stood behind a rock pillar for part of the shot, which taught the pose eye the rock
  check; it then picked a clear spot. Only frames 96, 97 and 297 to 336 were rendered again.

**Eyes:** pose eye 76.2 on step 46 (against its own plan) to 100.0. Step 46 failures it names: storm
belly-up on 41 frames, storm and fire neck stiff, fire tail stiff, launch missing the fire dragon,
impact without the storm dragon, apart and roar losing the storm dragon, the fall losing the fire
dragon. Set eye on the finished film 94.2 (step 46: 90.5; 90.4 scored again on this machine from its
video). Per shot: wide 83.8, fire lands 88.9, storm hovers 98.7, launch 99.4, impact 99.8, flurry
100.0, apart 97.5 (82.7), roar 92.1, strike 96.6, fall 85.0 (65.9).

**Still off:** the fire dragon is small and dark against the peak in the wide shot; the storm dragon
reads pale under the dusk sun in shots 3 and 7 and under the lightning in shot 9; at the end of the fall
both dragons are small (the storyboard's pull back to wide); the flurry's spin is a blur of blue; the
fire dragon's feet slide a little at take-off; some rain streaks near the camera are thick and bright;
no fire, smoke or shockwave yet. The stiffness thresholds (storm 10, fire 8 degrees of swing) are my
judgement from the step 46 film that read stiff.

**Machines:** cloud CPU only; the Acer was offline (Baibhav will fix it). Nothing installed: the set
eye's three scipy calls got a numpy stand-in, since this machine has no scipy. Cycles 640x360, 8 samples,
denoised, about 20 s a frame with motion blur.

**Files:** `/mnt/project-files/open-blend-eye/preview_v2/` (dragon_fight_preview_v2.mp4,
contact_sheet.png, preview_eye.json, pose_eye.json, build_report.json, dragon_fight_preview_v2.blend).
Lessons 210 to 217, walkthrough section 24.


## Step 48: fight taste, a style guide and a taste eye (Dec 16)

Step 47 belongs to the preview v2 pass running in parallel; this step touches neither the film nor that
render.

**Asked:** learn how real animators stage big fights (camera, cuts, impact frames, power shown through
light and environment, anime clashes, fog, texture), study the two C++ projects he liked, and grow real
taste, not just a list of effects.

**Made:**
- `docs/FIGHT_STYLE_GUIDE.md`: the taste principles (ma, build to the biggest moment, hide then reveal,
  the world shows the power, scale needs a ruler, contrast, clarity), editing, camera, anime craft
  (impact frames, held frames, smears, twos), scale, effects and light, lessons from cpp-motion-guide and
  cpp-3d-styles, a 13-question shot checklist, free tools that fit (none installed), the taste checks,
  the grade of the 20 s preview and what to apply first.
- `openblendeye/taste_eye.py`: 15 checks on a clip or frame folder (shot length and rhythm, cut on
  action, held beat before big moves, impact frames, camera calm and shake, values, colour, screen
  direction, touch at big moves, shot sizes, subject read, depth staging, camera height). numpy and
  Pillow only.
- `tests/test_taste_eye.py`: a metronome clip must fail rhythm and have no impact frame; a crafted clip
  with a held beat and a flash must pass. 4 of 4 pass.

**Eyes:** taste eye on the step 46 preview 61.3. Worst: impact frames 0, rhythm 0 (13 flurry shots of 8
frames in a row), held beats 33, camera 45 (locked opening, thrashing flurry camera), touch 50 (no
contact at big moves), subject read 47. Good: colour 100, values 85, shot length 91.

**My own look caught first, then the eye was taught:** the first camera check called the flurry's 15 px
claw-bolted jerk a good shake; it now penalises anything over 3% of the frame. The touch check counted
any overlap; it now weighs contact at the big moves. Both were my look finding what the eye missed.

**Still off in the film (not changed):** the impact shot has no contact, flash or recoil; the strike's
lightning lights nothing; a camera sits inside a rock near frame 368; storm sky rings; no rim light, fog
layers or FX; no extreme close shots.

**Files:** `/mnt/project-files/open-blend-eye/taste/` (taste_eye.json, taste_timeline.png, strip_impact.png,
strip_flurry.png, strip_strike.png).

## Step 49: the whole fight scene remade with everything learned (Dec 17)

Baibhav's words (Dec 17, after the check of step 47 found twelve problems): "remake the whole scene
with all the upgraded you have ever learned now." One script, `models/preview_v3.py`, builds the new
scene on top of step 47's file; `models/assemble_v3.py` paints the impact frames and makes the mp4.

- **Gaze**: the storm dragon's muzzle now points at the fire dragon on every fight frame (step 47: 0%
  of fight frames, about 120 degrees off). Shared down the neck, pitch held, head top kept up.
- **Contact**: the bodies meet at each planned hit (0.03 to 0.15 m at frames 175, 203, 219, 231, 245,
  266, 281 and 284; step 47 missed the impact by 3 m) with a sharp knock back.
- **Held beats**: a local time warp before the three biggest hits (175, 281, 389) on every animated
  curve in the scene, 726 curves.
- **Flurry recut**: eleven shots of mixed length and size (step 47: twelve equal shots), close shots on
  the meeting point of the bodies, some from below with the sky behind.
- **Cameras**: every two-dragon shot keeps storm left and fire right (screen sides swap 0 times in 19
  cuts; step 47 swapped 9 times). Spots are scored on that rule, rock in the way, rock filling the frame,
  and staying above the clouds. New: an eye close-up before the strike; the fall seen from above.
- **Look**: rim light on the dragons only, deeper storm blue, softer rain and sky rings, a new branching
  bolt with its own pulsing light, the set flash lowered, shorter shutter in the flurry, camera jolts on
  the hits.
- **Finish**: impact frames on the three big hits (ink on paper at dusk, the negative in the storm) and a
  glow on the bolt.
- **The loop, run by me before showing anything**: the pose eye after each build and six rounds of quick
  snapshots. They caught: the impact still 1 m apart (gaze ran after the contact), a flurry camera that
  sank into the cloud, an eye close-up of only the nose, the strike washed white (found by switching each
  light off on one frame: the set flash, not the bolt), the fall as two specks beside the peak, a close
  shot with only the fire dragon's flank, and a rock check that missed the peak (it read the base mesh,
  not the modified one; fixed in `openblendeye/framer.py`).

**Eyes on the finished film:** taste eye 65.5 (step 47) to 74.7. Screen direction 100, cut on action
100, camera 100, shot lengths 92.6, rhythm 88, values 85.4, shot sizes 85, impact frames 60 (3 of 5 big
moves), touch 41.1, held beats 0. The held beats read 0 because the eye counts each impact frame as a cut
and the frame after it as the peak of a move, so it never sees the hold before; the frames show the hold
(163 to 168 still, then the rush in). Teaching the eye to see an impact frame as one picture, not a cut,
is the next eye fix. Pose eye 98.5 (bodies 100, shots 97). Set eye 94.8 (step 47: 94.2).

**Still off:** the opening wide keeps the fire dragon small and dark against the peak; the storm dragon is
small and far in the apart shot; the eye close-up shows flat glowing eyes (the locked model); the fall
ends with both dragons small (the storyboard's wide); the impact shot is a medium, not a close; no fire
breath, debris or fog yet (the effects stage).

**Machines:** cloud CPU only; the Acer was offline. Nothing installed. Cycles 640x360, 8 samples,
denoised, motion blur, about 13 s a frame, 480 frames.

**Files:** `/mnt/project-files/open-blend-eye/preview_v3/` (dragon_fight_preview_v3.mp4,
contact_sheet.png, shot_eye_sheet.png, taste_eye.json, taste_timeline.png, pose_eye.json, set_eye.json,
build_report.json, dragon_fight_preview_v3.blend). Lessons 219 to 226, walkthrough section 25.

## Step 50: the taste eye sees impact frames (Dec 17)

Baibhav said yes to fixing the checker before effects. The taste eye read preview v3's held beats as 0 and counted a slow sky fill as a flash, because it took each painted impact frame for two cuts.

What changed in `openblendeye/taste_eye.py`:
- `find_inserts`: a "cut" whose picture returns within 4 frames, with painted or flash frames between, is an impact frame over one shot. The shot is not split, and the motion across it is measured from the frame before to the frame after.
- `looks_painted`: three fullest light bins hold over 60% of the frame and the frame has contrast, or the frame is very high contrast.
- `same_layout`: a cut within 6 frames after a flash is dropped when the layout stays the same once the light is matched (the bolt going out at 394 was read as a cut).
- T4 counts a value break only if it arrives suddenly or is painted.
- Tests: two new clips (an impact frame over a running shot with a hold before it; a short shot that cuts back to the first camera). 9 of 9 pass.

Preview v3, old eye then new eye: score 74.7 then 75.7. Cuts 21 then 20 (the bolt fade is no longer a cut). Impact frames found: 175, 281 and 389, all three real; the false ones at 202 (flurry shots) and 250 (open sky) are gone. T3 held beats 0 then 25 (the hold before the first hit at 175 now counts). T4 60 then 50, now honest: 3 painted frames for 6 big moves. Preview v2 is unchanged at 65.5 with no impact frames, as it should be.

What the eye now says is still off in the film, and my own look agrees: no held beat before the flurry's end move (248), the turn at 373 or the strike (388), and three big moves with no flash or hit-stop.

Files: openblendeye/taste_eye.py, tests/test_taste_eye.py. Outputs: preview_v3/taste_eye_fixed.json and taste_timeline_fixed.png.

## Step 51: the dragon fight, final film (Dec 17)

Baibhav handed the rest of the fight over ("Continue the rendering of Blender and the dragon fight. That's all your job now."). Cloud CPU only (the Legion is his; the Acer came back mid-render but there was no private way to move a 230 MB scene onto it).

What `models/finish_v4.py` adds on top of preview v3 (one script, about 37 s to build):
- Shots: the impact (shot 5) is now close on both heads; shot 7 splits into an over-the-shoulder apart shot and a storm-dragon medium (7b); the strike (9) moves in; the fall (10) gets a high sink shot following the fire dragon down into the cloud sea (10b). Shakes on the two biggest hits.
- Light: a key light kept on the dragons only (light linking), re-aimed from each camera's upper left, warm at dusk and cold in the storm; rim light re-aimed for the new cameras.
- Effects, all plain keyed geometry: fire breath (170-185, soft tubes with edge and tip fade, an orange light inside), an impact spark burst (175), sparks on every flurry hit, distant sky bolts inside the lens during the roar (341-380), a blue-white spark burst on the strike (390), embers trailing the falling fire dragon (392-480).
- The storm dragon's eye: a gold iris with a dark slit, painted onto the locked model from where the eye looks out of the head.
- Strike shot: the flash lights kept off the storm spiral, and the spiral hidden from that shot's low camera (its glowing band edges read as white stripes).

Finishing (`models/assemble_v4.py`, `models/matte_frames.py`): the impact frames are now painted from a sharp render plus an exact dragon matte, because on the final render the colour keys lost the dragons in the motion blur and fire. Soft bloom on the breath, strong bloom on the strike.

Render: Cycles CPU, 960x540, 16 samples, denoised, motion blur, about 30 to 50 s a frame, 480 frames (about 4.5 hours), then the 24 strike frames again.

Eyes, checked at every step on quick snapshots (8 snapshot rounds caught: a paper-flat breath, a solid white ring, invisible and then too thick sky bolts, white embers and sparks, a flat white eye, sky stripes, mush impact frames).
- Taste eye: 71.9 (preview v3 on the same eye: 75.7). Up: contact 50 to 86 (hits now land on a cut, flash or hit-stop), subject read 71 to 76. Down: shot sizes 84 to 51 and touch 52 to 24 (the closer framings crop the bodies, and the eye reads no wides), held beats 25 to 0 (with the camera moving into the impact, the eye no longer sees the hold before it). Impact frames 3 found for 7 big moves.
- Pose eye: 91.2 (bodies 100, shots 82.3). The shot drop is the eye's plan wanting both whole dragons in shots that now frame one dragon on purpose (7b, 10b) or the heads close (5); the plan needs updating, not the film.

Still off: the breath reads as a soft orange plume more than detailed fire; the storm dragon's dark antlers cross its face in the eye close-up; the fall ends small in the frame; no held beat before the flurry end, the turn or the strike; the opening stays wide and dark.

Files: `/mnt/project-files/open-blend-eye/final/` (dragon_fight_final.mp4, contact_sheet_final.png, taste_eye.json, taste_timeline.png, pose_eye.json, build_report.json, dragon_fight_final.blend). Lessons 232 to 239.

## Step 52: a real-world car drifting a mountain hairpin (Dec 17)

Baibhav moved on from the dragons ("proceed anything you like but perfect it what we learn and real world cars"). I picked a car of our own design, drawn from real sports-car numbers with no badge or copied model, drifting a mountain switchback at golden hour, 16 s. Everything is built from one plan file, `plans/car_drift.json`, with the dragon lessons: block to outline before detail, my look on quick snapshots at every step, one full render at the end.

What was built:
- `openblendeye/car.py`: the car from plan numbers (wheelbase, track, overhangs, tyre sizes). One lofted shell; glass, lights, seams and trim drawn by distance fields into one Principled BSDF (under the 64-closure limit). Wheels with steer and spin empties, keyed brake and day-light glow.
- `openblendeye/car_eye.py`: car eyes C1 proportion against real-car bands, C2 outline, C3 reflection lines (zebra), C4 materials (paint, glass, chrome). Car eye 91.9 (C1 99.9, C2 100, C3 87.5, C4 80.3).
- `openblendeye/road_set.py`: the road from arc length (approach, 15 m hairpin, exit), terrain cut and filled into it, cut rock bank, guardrails, spruce forest by instancing, boulders, far ridges opened toward a 10 degree sun, haze, physical sky.
- `openblendeye/drift.py`: physics-shaped drift (speed keys integrated to distance, slide angle and line keyed by place in the bend, roll and dive from a spring on the measured acceleration, counter-steer from the slide angle, rear wheelspin, brake lights), tyre marks revealed in time, smoke in four age bands of volume, six shots switched by markers (drone chase, chase, turn-in, inside track, high wide, exit chase) with ground-clamped cameras.
- `openblendeye/drift_eye.py`: C5 tyre contact, C6 physics, C7 camera per shot, and new C8 seen (is the car readable in the rendered frames).

Snapshot rounds caught: sun hidden by the far range; rock cracks like cobblestones; orbit camera inside the island hill (black frames); camera swallowed by smoke; smoke as a dark tube; island trees hiding the car in the wide; the eye not reading the wide-shot band (shot names).

Render: Cycles CPU on the cloud, 854x480, 12 samples, motion blur, about 14 s a frame without smoke and 30 to 37 s with it, 384 frames. The Acer came back mid-render; the render stayed on the cloud. My look at the final frames caught the turn-in shot ending in 9 frames of grey smoke wall; I moved the cut to the inside-track shot 9 frames earlier and re-rendered those frames.

Eyes on the final film:
- Drift eye 98.1: contact 98.9 (worst gap 3 cm), physics 99.6 (slide 42 degrees for 5.4 s, counter-steer 100%, roll outward 100%, top 79 km/h, slide 36 km/h, no frames off the road), camera 99.4, seen 94.6. Physics partly checks my own model, so it guards keying mistakes, not taste.
- Taste eye 58.2 (it is built for fights): camera 94, camera height 89, rhythm 100, values 82, cuts on action 83; impact frames and contact 0, which a drift film does not need.

Still off: the car reads as a modern muscle coupe with slab sides and a boxy tail; foreground terrain is smooth like clay; far mountains low-poly; the rock bank pale and bare; smoke a soft fog bank more than billows; the car small in the high wide; the exit shot drives through smoke for about half a second (kept on purpose); 854x480 only.

Files: `/mnt/project-files/open-blend-eye/car_drift/` (car_drift_final.mp4, contact_sheet_final.png, drift_eye.json, taste_eye.json, taste_timeline.png, car_drift_final.blend, car_look_v1.png). Lessons 240 to 248.

## Step 53: the car drift film at real-life quality (Dec 17 to 18)

Baibhav asked to make the step 52 film look real ("ray tracing level of graphic", "use all of the 3 power you have", "visit internet and see what actual high graphic look like"). Same car of our own design, same 16 s and six shots, rebuilt for a photoreal look at 1080p in Cycles, rendered across the cloud CPU and the Acer GPU.

What was built:
- `REFERENCE.md` (in the outputs folder): a 10-point target written from real car photos and high-end car renders: real sky light with a matched sun, clear coat over metal flakes, tyre and brake detail, worn road, haze, motion blur, depth of field, film grade, no clean CG surfaces.
- `openblendeye/photoreal.py` + `plans/car_photoreal.json`: the look layer over the step 52 scene. Bundled 1K CC0 HDRI (sunrise) for light and reflections, physical sky and a cloud deck for camera rays, per-shot exposure and white balance, clear-coat flake paint, tyre sidewall and brake detail, worn asphalt, far ridges smoothed and displaced with gullies, snow and forest, rock with fissures, banks with rills and stones, spruce rebuilt as dense drooping whorls, softer smoke volumes.
- `openblendeye/photo_eye.py`: photo eye with measured checks (exposure, clipping, tonal range, texture, flat areas, grain, warm and cool split, vignette) plus a flicker check per shot.
- `openblendeye/film_grade.py`: bloom, vignette, lateral chromatic aberration and per-frame grain, applied to the rendered frames.
- `models/photoreal_car.py`: render driver, one frame per run, used the same way on both machines.

Snapshot rounds caught (stills in `eye_checks/`): faceted low-poly peaks and rock cracked like mud tiles (round 1); the inside-track shot too dark and cold (rounds 1 to 5, fixed with exposure and a warmer white balance); trees as flat tiered plates, then a cone core that looked worse, then dense whorls (rounds 3 and 4); smoke with hard speckled edges (rounds 5 and 6).

Render: 1080p Cycles, 16 samples with adaptive threshold 0.05 and the denoiser, motion blur. The Acer MX130 rendered 198 frames (54 to 250 and 317, about 170 s a frame, peak memory 2.8 GB, one Blender per frame with 512 tiles), the cloud CPU 186 frames (about 185 s a frame). The cloud machine restarted twice mid-chain; the chain was rebuilt to one run per frame that skips frames on disk. Acer frames came back as lossless WebP tiles under the 7.2 MB read limit, md5 checked.

Eyes on the final film:
- Photo eye on the same six frames: old film 45.4, new film 58.5. Twelve frames across all shots: 62.4.
- Flicker steady in shots 1 to 5. Shot 6 drops 0.08 in brightness over frames 334 to 336, where the chase camera leaves the smoke cloud: real, but the smoke clears in two frames.
- My own look: the car, road and smoke read as a high-end game render, not as a photograph.

Still off: trees read as dark cut-outs against the sky; grass on the banks is flat; the headlight is a flat white strip; smoke speckles a little at 16 samples; close pass-by frames in the turn-in shot are very blurred; the dirt bank is plain beige; the car still reads as a muscle coupe with slab sides; only a 1K HDRI (Poly Haven was blocked from the cloud), so reflections are soft.

Files: `/mnt/project-files/open-blend-eye/car_photoreal/` (car_photoreal_final.mp4, contact_sheet_final.png, car_photoreal_final.blend, REFERENCE.md, glimpse/, eye_checks/ with the rounds board, raw stills and photo_eye_report.json). Lessons 249 to 258.

## Step 54: realism and Blender pro study (Dec 18)

Baibhav asked me to learn the free web the way a new animator would: free beginner-to-pro Blender courses, transcripts, tutorials, GitHub lists, open-licence textbooks and research papers on realism, then turn it into reusable skills and must-do rules. Research only: no renders, no installs on his devices, no film changes.

What was made:
- `docs/REALISM_GUIDE.md`: same text as the Claude Doc "Realism and Blender pro study guide". What realism is (perception research), a 9-stage beginner-to-pro path, rules by skill (modelling, materials, lighting, camera, animation, effects, compositing and grade, editing), 5 animation styles, 8 research papers in plain words, free books and add-on lists, 13 checks the eyes could learn, and the sites I could not reach.
- `skills/`: 10 reusable skills, one `SKILL.md` each: realism-core-rules (18 must-do rules, including his add-on-first rule), modelling-for-realism, pbr-materials, photoreal-lighting, camera-and-lens, animation-timing, animation-styles, effects, compositing-and-grade, film-editing. Each starts with "free generator add-on first, no asset packs" and ends with checks for the eyes. Same files at `/mnt/project-files/open-blend-eye/skills/`.

Not reached: YouTube (blocked from the cloud, so no transcripts), the Blender Manual (docs.blender.org refuses automated reading), Wikibooks Blender 3D Noob to Pro, some paper PDFs (abstracts only). The add-on count for the car film lives in its own task, not here.

## Step 55: our car film against a real animator's process (Dec 18)

Baibhav asked what a professional animator would have done at each step in place of what we made for the step 53 car film, and how many free add-ons we would have used instead of our own code. Research only: no installs, no renders, no film changes.

What was made: `docs/ANIMATOR_PIPELINE_COMPARE.md` (same text as the Claude Doc "Animator pipeline vs our car film"): the 16 stages a studio runs from planning to delivery, our verdict on each (1 done fully, 12 thin, 3 skipped: real-world light capture, compositing from render passes, sound), why each weak spot of the film happened, an inventory of 19 free add-ons against the 18 things we built by code (7 should have used a free tool or built-in, 2 split, 2 already built-in, 7 own code right: car body, paint, road, fog, tyre marks, eyes, engine sound), honest limits, and the top 5 changes for the next film, cheapest first (camera, sky and foliage shaders, sound, render passes plus compositor grade, environment from free generators).

Not verified: no add-on was tested on Blender 5.3.1; Flamenco needs shared storage between the Acer and the cloud; several free add-ons state no licence.

## Step 56: the car drift film again, with the realism rules and free add-ons (Dec 18)

Baibhav gave me the Legion and asked me to prove the realism study on the same car drift film. Our own car, paint, road and fog stayed; the weak parts were rebuilt with free generator add-ons, the rules from `skills/realism-core-rules` were applied, and the film was rendered on all three machines.

Add-ons used (all free, all on Blender 5.3.1 on the Legion):
- Sun Position 4.4.0: real sun height and direction for 5:48 PM, low side-back light at 285°.
- Sapling Tree Gen 1.3.4: balsam firs (4 seeds), packed as a compact npz so the cloud and Acer, which don't have the add-on, get the same trees.
- Camera Shakify 0.5.1: handheld and drone shake, baked once into `assets/cams/car_v2_cams.json` so every machine renders the same moves.
- Mantaflow (built in): tyre smoke from the rear tyres when the slip passes 0.15; the first bake filled the hairpin with fog, so it was thinned to clear in about 1.5 s.
- Engine Sound Generator (MIT, built on the cloud): engine and tyre sound driven by the car's speed and slip.
- Modular Tree 5.6.0 loaded but was dropped: its trees were too heavy for the scene.
- No add-on failed on 5.3.1. extensions.blender.org is blocked from the cloud, so every add-on came from the Legion.

Render: 1920x1080, 48 samples, AgX, 180° shutter, 384 frames.
- Legion RTX 3060 (OptiX): 355 frames, 21 to 29 s a frame on the charger. On battery it fell to 117 s a frame, so the render paused until he plugged it in and a watcher restarted it.
- Cloud CPU: 19 frames (1 to 19), about 10 minutes a frame.
- Acer: 10 frames (41 to 50) on its processor, about 14 minutes a frame; the scene did not fit in the MX130's 2 GB.
- Hand-over frames (19/20, 40/41, 50/51) checked side by side: same light, grain and trees.
- Each machine's frames were encoded to one near-lossless mp4 (`tools/frames_to_mp4.py`), carried over with `tools/bytes_png.py`, joined on the cloud, graded once (split tone) and given the sound track.

Eyes (photo eye, the same six frames 30, 90, 150, 210, 290, 350, all read from the finished mp4s):
- First car film (Dec 17): 45.4. Last film (step 53, car_photoreal): 56.9. This film: 72.2.
- Weakest frame is 350 (55.6): the trees at the end are in deep shade.

Still weak, seen with my own eyes: bare grey cut slopes on the hillsides, a pale washed sky in the chase shots, the smoke trail in the high wide shot is fainter than in the last film, and some car softness in fast moves.

Files: `/mnt/project-files/open-blend-eye/car_realism_v2/` (car_drift_v2.mp4 with sound, old_vs_new.mp4 side by side with the last film, old_vs_new_stills.jpg, photo_eye_new.txt). Lessons 259 to 265.

## Step 57: cinematic realism study, focus, weather, wet light and car detail (Dec 18)

Baibhav liked the car drift remake and gave feedback for the next films: real cinematic focus ("blurred out background and full focus on the main object. Like iPhone does"), close detail shots, reflections and refraction, a car with doors and real detail, real physics, and "cleanness is always not the key": fog, smoke, rain, wet reflections, sun glare. He asked for a study only, no renders.

Research and writing only: nothing rendered, installed or changed in any film. Added the section "Cinematic realism study (Dec 18)" to `docs/REALISM_GUIDE.md` (partner notes, focus, subject or speed, fog and haze, rain and wet ground, Fresnel, caustics and glare, car modelling, paint and physics, a free-tool table, 12 new eye checks, what couldn't be reached). New skills `weather-and-atmosphere`, `water-and-wet-light` and `car-realism`; `camera-and-lens`, `realism-core-rules` (rules 14, 19 to 21) and `effects` extended.

Main findings:
- Shallow focus on a close subject is real; the miniature effect comes from strong blur on big wide shots. Whole car sharp with a soft world comes from a long lens from further away (135 mm f/2.8 at 15 m keeps 2.1 m sharp).
- No free rain or caustics generator exists (all paid); rain is ours to build from geometry nodes, particles and Dynamic Paint; caustics from Cycles' built-in shadow caustics.
- Rigacar (free, GPL-3.0) was last updated for Blender 3.1; it needs a test on 5.3.1 before use. RBC's free tier covers Blender 4.0 to 5.2.


## Step 58: all the work gathered on one branch, with a start-here page (Dec 18)

Baibhav asked whether the repo was ready for another agent that knows nothing about it. It wasn't: nothing had been merged to `main` (by his rule), and the newest work sat across 36 side branches. He said yes to one branch that gathers everything, with a guide on top, leaving `main` untouched.

What was done, with no renders, Blender runs or installs:
- `claude/project-thread-e5fsbd` now starts from the newest branch (step 57) and merges the only three branches whose work was not already inside it: the tool research note (`docs/TOOL_RESEARCH.md`), step 48 (`docs/FIGHT_STYLE_GUIDE.md`) and step 55 (`docs/ANIMATOR_PIPELINE_COMPARE.md`). Their BUILD_LOG sections were put back in step order. The step 48 taste eye and its test were kept at the newer step 50 version, which already held them.
- Checked after the merge: every commit of every side branch is in this branch, and every file that exists on any branch exists here.
- `START_HERE.md` at the root (linked from the README): what OpenBlendEye is, the rule that the eyes are Claude's own self-check tools, what to read before Blender work, the owner's working rules, a repo map, how to run things and a branch map. `main` and the old branches are unchanged.


## Step 59: a GitHub Actions path to Kaggle's free GPU (Dec 19)

Our cloud machine has no GPU and Baibhav decided all work runs there. He saved his Kaggle key as the repo secret `KAGGLE_API` and asked for a workflow that uses it, so the key never goes through the chat. Built on `claude/kaggle-gpu-workflow`, nothing on `main`:
- `.github/workflows/kaggle-render.yml`, started by a push that changes `kaggle/job.json` on a `claude/...` branch (workflow_dispatch would need `main`).
- `tools/kaggle/drive.py` with modes auth-check, inspect, render and fetch; `tools/kaggle/kernel_template.py`, the script that runs Blender on the Kaggle GPU; `tools/kaggle/use_gpu.py`, which puts Cycles on every GPU.
- New skill `skills/kaggle-gpu-render`. No render or GPU run was started; that waits for his yes.

Checked Dec 19 with two runs, no GPU used: the `KAGGLE_API` secret signs in (a KGAT_ token), the Blender 5.3.1 Linux build is downloadable (387 MB), and his notebook "Claude" is private, set to GPU T4 x2 with internet on, and holds Kaggle's 17-line starter cell (kagglehub, numpy, pandas), no Blender yet.



## Step 61: the video model notebook "animation" on Kaggle (Dec 19)

For the series channel's mythology reels, Baibhav asked for a new Kaggle notebook named "animation" to run the video model that turns grey Blender animatics into the final look. Built on `claude/kaggle-animation-notebook`, nothing on `main`, his "Open Blend Eye" notebook untouched:
- `tools/kaggle/animation_template.py`: the notebook cell. Installs ComfyUI and ComfyUI-GGUF, downloads Wan 2.2 VACE-Fun A14B Q4_K_M GGUF (high and low noise, 10.8 GB each, QuantStack), the Wan 2.2 Lightning 4-step T2V LoRAs v1.1, umt5 fp8 and the Wan 2.1 VAE (Comfy-Org), makes a control clip and runs ComfyUI headless.
- `drive.py`: job fields `notebook_slug`, `notebook_title`, `template`, `create_new`; prints the kernel's logs (and small result clips) into the workflow log, because our cloud box can't download artifacts.

Test run 2 (run 1 stopped on a missing `torchsde`): 256x448, 33 frames, 4 steps (2 high + 2 low), shift 5, cfg 1. Worked; the figure follows the control clip. Times: install 44 s, model download 158 s, ComfyUI start 30 s, generation 162 s (both experts fit fully on one T4, about 10 s per step at this size), whole session 6.8 min. The install and download (about 4 min) repeat every session, so all clips of a reel should run in one session.

## Step 62: first full reel through Wan 2.2 VACE on both T4s (Dec 19)

Branch `claude/vishnu-reel-wan`. The repo is public, so its run logs and artifacts are too; private reel inputs and outputs now cross it sealed:
- `tools/kaggle/seal.py`: X25519 + AES-GCM sealed files. Job mode `pubkey` prints the public half of a key the workflow derives from the `KAGGLE_API` secret; inputs sealed to it go in `kaggle/private/inputs.bin`, and `drive.py` writes the private half only into the private notebook. Outputs are sealed to `output_public_key` (private half kept off GitHub) and come back as base64 of `out/outputs.bin` in the run log. `drive.py` deletes any downloaded file that could hold the notebook code.
- `tools/kaggle/vishnu_reel_template.py`: one ComfyUI per T4 (`--cuda-device`), a shared queue of clips, depth control video + one reference image per clip, 4 steps (2 high + 2 low), shift 5, cfg 1. Starts at 480x832 and drops to 368x640 when the projected time passes the budget; a hard limit stops new clips.

Result: 11 clips in one session of 66 min (setup 4 min, generation 61 min, no crash with two ComfyUIs on 31 GB RAM). Per 81-frame clip: 480x832 took 940 s (close-up) and 1470 s (busy wide); 368x640 took 450 to 630 s. So 480x832 for 11 clips needs about 2.5 h on two T4s; 368x640 fits in about 1 h.
Lessons: blurred depth at strength 0.55 frees the face but loses the framing (clip 7 jumped from close-up to medium with a visible cut-out); blocky box torsos at strength 0.8 leak into the image as grey slabs; with the 4-step LoRA at cfg 1 the negative prompt does nothing.

## Step 63: Vishnu reel v2, quality pass (Dec 19)

Baibhav asked for a much better second version, slower is fine. Lessons so far (template `tools/kaggle/vishnu_reel_v2_template.py`, scripts in `models/vishnu_reel/wan/`):
- On two T4s, full 20-step sampling at cfg 3.5 without the speed LoRA is about 2 h per 5-second clip at 480x832; not workable. Used: 8 steps, the first 3 on the high-noise expert WITHOUT the speed LoRA at cfg 3.5 (so the negative prompt works and motion is less stiff), the rest on the low-noise expert with the LoRA at cfg 1. About 35 min per clip at 480x832, plus about 6 min for a Real-ESRGAN x2plus upscale to 1080x1920 on the same GPU.
- Q5_K_M with one ComfyUI per GPU runs out of the 31 GB RAM at the expert switch; Q4_K_M works.
- Close-ups: the Blender egg head on a cylinder neck at control strength 0.75-0.8 renders as a mask on a pedestal. Now a soft synthetic bust depth (`closeup_depth.py`) at 0.45, or no control video at all.
- A dead ComfyUI could drain the whole queue; now it is restarted and the clip requeued. Still, he asked to work one clip at a time so nothing is lost: each Kaggle run makes one clip (two takes, one per GPU).
