# From an image model to a gray 3D character: the whole move

This is the replayable recipe for turning an invented character into a gray 3D model with
OpenBlendEye: ask an image model for a turnaround sheet, cut it into views, mark a few dozen
points, and run one command. It was written while building the stocky bearded man
(`examples/stocky/`, sheet in `/mnt/project-files/open-blend-eye/character_stocky/`) so that a
separate app built on OpenBlendEye can do the same steps without anyone who was there.

The steps:

1. Get the sheet from an image model (the prompt below).
2. Fill in the character's details in the prompt.
3. Save the sheet, cut it into views, mark the points.
4. Run the recipe.
5. Read the final checks and look at the model.

## 1. The prompt

This prompt gave a usable sheet on the first try. Copy it, then change only the character's
description (section 2).

```
Character turnaround reference sheet of one original 3D game character: a short, stocky man in his 50s, about 165 cm tall, broad shoulders, round belly, thick arms and legs, bald head with a short gray beard. He wears only plain tight dark gray boxer briefs, barefoot, no accessories, no hair other than the beard.

Exactly 8 views in a single straight row, left to right: front, front-left 45 degrees, left side 90 degrees, back-left 135 degrees, back 180 degrees, back-right 225 degrees, right side 270 degrees, front-right 315 degrees. The character turns exactly 45 degrees between neighbouring views.

Same character, same body, same proportions and same size in every view. Feet on one shared ground line, top of the head on one shared line. Relaxed A-pose with arms angled 30 degrees down from the shoulders, palms facing the thighs, fingers relaxed and apart, feet shoulder-width apart, face neutral, looking straight ahead.

Orthographic camera at chest height, no perspective, no tilt. Plain flat light gray background, soft even studio lighting, no shadows on the floor. Clean neutral 3D render style, matte clay-like skin, sharp focus on face, hands and feet. Wide image, every view fully visible, nothing cropped or overlapping, no text, no labels, no numbers, no grid.
```

### Why each part is there

The 360 eye (`openblendeye/turnaround.py`) works out where a camera stood for every view, then
carves the shape that every outline agrees on. Anything in the sheet that makes the views
disagree, or hides where the camera was, costs match. Each line of the prompt removes one such
problem.

- **Exactly 8 views at 45 degrees, in a named order.** The eye starts each camera at its promised
  turn. Even steps all the way round mean every side is seen, including straight behind. Naming
  the order (front, front-left, left side ...) stops the model from mixing left and right.
- **Same character, same size in every view.** The carve keeps only what every view agrees on.
  If one view draws him wider, every other view cuts that width away.
- **One shared ground line and one shared head line.** The cut-out views are lined up by the
  ground; a common head line is a free check that the size stayed the same.
- **A-pose, arms 30 degrees down, palms to the thighs, fingers apart.** Arms away from the body
  leave a gap in every view, so arms, hands and torso carve as separate parts. Fingers apart
  let the hands' outlines show fingers. A T-pose works too, but an A-pose is what the template
  is built for.
- **Feet shoulder-width apart.** The legs need daylight between them in the front and back
  views, or they carve as one block.
- **Orthographic camera at chest height, no tilt.** With no perspective there is no camera
  distance to work out, and with no tilt every view's camera is level. The recipe's `--ortho`
  mode depends on this.
- **Plain flat light gray background, no floor shadows.** The cutter finds the figure by its
  difference from the background. A shadow under the feet becomes part of the feet.
- **Matte clay-like skin, even light.** Shading and highlights don't matter to the carve, but
  matte skin keeps the outline's edge clean and the face readable for marking the nose and ears.
- **No text, labels, numbers or grid.** Anything drawn near a figure gets cut out with it.
- **Bare body in tight briefs, barefoot.** The first build is a bare base body. Clothes come
  later as separate pieces on top of it. Loose clothes would hide the body's real outline, and
  shoes would hide the feet. Tight briefs keep the image model's content rules happy without
  changing the body's outline.
- **Height in the prompt.** A drawn sheet gives no real size. Saying "about 165 cm" keeps the
  proportions believable, and the recipe then scales him to that height (`--height 1.65`).

### What went wrong with the earlier lion sheet

The first generated sheet (the lion, `examples/lion_gen/`) was asked for with a loose prompt:

- **Uneven angles.** It had 12 views labelled at 30 degree steps, but the eye found the 210 and
  240 degree views were really drawn from beside the lion, near the 120 view. Nothing showed the
  lion from straight behind.
- **Views that disagree.** The head turned toward the viewer in four views, and the body's size
  and pose changed from view to view.
- **The result:** the best shape any carve could find matched the lion's own views only 78.8% on
  average (worst 61.4%), so no model could reach the 85% that real photos allow. The finished lion
  reached 80.5%.

The stocky man's sheet, from the prompt above, carved to 91.9% on its own views (worst 85.9%).

### What to watch for in the sheet that comes back

Checked on the stocky man's sheet:

- **Angle order and mirroring were right.** View 2 showed his left side and view 6 his right,
  as asked. Check this every time: in a front view his left hand is on the image's right.
- **The angles were close to 45 degrees, but not exact.** Left free, the eye placed the back view
  at 194 degrees and the front-left view at 33. The recipe now holds each turn within about 3
  degrees of its 45 degree step (`--az-sigma 3`), which kept all 8 views. If a future sheet still
  loses a view, the prompt can add "each view is rotated around the vertical axis only".
- **The skin came out realistic, not matte clay.** This did not hurt the carve. It only matters
  if the shading is so strong that the edge against the background is lost.
- **Briefs are part of the body's outline.** The template draws a waistband and leg hems on the
  bare body; later clothes go on top.

## 2. Filling in the character's details

Change only the first paragraph of the prompt. Keep everything from "Exactly 8 views" on as it
is. Say, in plain words:

- who it is: "an original 3D game character", age, build (short, tall, stocky, slim, muscular);
- height in centimetres ("about 180 cm tall"); use the same number for `--height` later;
- body shape that matters for the outline: shoulders, belly, arm and leg thickness;
- head: hair or bald, beard. Short hair and short beards carve well; long loose hair hides the
  neck and shoulders, so leave it for a later piece;
- what he or she wears for the base body: "only plain tight dark gray boxer briefs, barefoot"
  for a man, "a plain tight dark gray sports top and briefs, barefoot" for a woman;
- "no accessories": glasses, jewellery and bags come later as separate pieces.

Keep it to an invented character. Don't name a real person or an existing game or film character.

## 3. After the sheet arrives: save, cut, mark

**Save it.** Put the sheet in the project files beside the other characters, for example
`/mnt/project-files/open-blend-eye/character_NAME/NAME_turnaround_sheet.png`.

**Cut it into views.** Copy `examples/stocky/split_sheet.py` to `examples/NAME/` and change its
paths. It finds the 8 figures against the fitted background, frames each one 460 px wide and the
full sheet height, fills the margins with the background, and saves
`turn_00_000deg_front.png` ... `turn_07_315deg_front_right.png` (the recipe looks for
`turn_NN_*.png`). Look at the 8 files: one whole figure in each, nothing cut off.

**Mark the points.** Write `examples/NAME/landmarks.json`: for each view, the pixel position
`[x, y]` of every point that view clearly shows. The stocky man needed 48 points:

- `hand_L`, `hand_R`: the tip of the middle finger;
- `toe_L`, `toe_R`: the tip of the big toe; `heel_L`, `heel_R`: the back of the heel, at the ground;
- `nose`: the nose tip (front, side and three-quarter views);
- `ear_L`, `ear_R`: the middle of the ear (side, back and three-quarter views).

Left and right are always the character's own. Leave a point out of a view rather than guess it
(a heel hidden behind the other foot, an ear behind the head). `examples/stocky/landmarks.json`
is a complete example for an 8-view sheet. This is the one step still done by eye: about 15
minutes for 8 views.

## 4. Run the recipe

One command, from the repository's top folder:

```
python models/make_human.py --photos /mnt/project-files/open-blend-eye/character_NAME/views \
    --out examples/NAME --height 1.65 --step 45 --ortho --az-sigma 3
```

- `--step 45 --ortho --az-sigma 3` are for a generated sheet: views 45 degrees apart, an
  orthographic camera, each turn held within 3 degrees of its step. For photos of a real person or
  a scan's turntable, leave `--ortho` and `--az-sigma` out and give the real step.
- `--height` is the character's height in metres, the same as in the prompt.
- For a bare body, put `{"outfit": "bare"}` in `examples/NAME/params.json` before running. The
  stocky man's `params.json` lists every knob that was changed for a short, stocky, bearded body,
  and each one is explained in `docs/HUMAN_LESSONS.md`. A new character starts from those values
  if the build is similar.

What it does, in order: the 360 eye solves the cameras and carves a first shape; the fit step
carves again strictly, places the marked points in 3D and measures depth; the fine step carves
the body at 4 mm, the head at 1.5 mm and the hands and feet at 2 mm; the template
(`models/human.py`) is sculpted on that shape; then the checks run as the final gate. `--from
build` reruns only the build and the gate, after a knob change.

## 5. The final checks, and what to look at

The recipe writes `examples/NAME/GATE.txt` and the pictures in `gate1/` and `gate2/`:

- **Outline match**: how much the model's outline overlaps each view's figure (shared pixels over
  pixels in either). Compare it with the guide's own match in `shape.json` (the best any shape
  carved from these views can do). Within 2 points of the guide is good.
- **Inside eye**: depth and shading of the model against what the views show inside the outline.
- **Deep Detail Check**: zoomed part-by-part scores for the face, ears, hands and feet, pass
  mark 70. Drawn sheets score low on hands and faces because the drawings are small; read the
  scores as a list of where to look, not a pass or fail.
- **Blender checks**: one skin, no holes, height, hands apart.

Then look at the gray pictures yourself, front, side, back and three-quarter, and at the head and
feet up close (`python models/look_human.py --params examples/NAME/params.json --out look.png`
with `OBE_HUMAN`, `OBE_HUMAN_PHOTOS`, `OBE_HEIGHT_M` and `OBE_ORTHO=1` set). The checks don't see
everything: a flat ledge or a seam between two parts can match the outline perfectly and still
look wrong.

## The stocky man, as a worked example

- Sheet: 8 views, cut and marked in about 15 minutes (48 points, against about 75 for the
  first human's 14 views).
- 360 eye: all 8 views used, mean match 87.3% (worst 82.2%), turns 0, 47, 92, 128, 167, 231, 267
  and 320 degrees.
- Guide carve: 91.9% (worst 85.9%).
- Template work: an orthographic mode and a bare body were new, about 45 minutes once
  (`docs/HUMAN_LESSONS.md`, lessons 21-33). The next character reuses them.
- The recipe from the views to the final gate: 10.1 minutes of machine time (7.5 with the gate's
  later skip of a repeated check).
- Final gate: 90.3% outline match (worst 84.3%), one skin, 1.65 m, no Blender problems. Deep
  Detail: face 44, ears 47 and 45, hands 22 and 34, feet 31 and 35.
- Where it still falls short: a blocky head, briefs that read like shorts, creases where the arms
  and feet join. Round by round in `examples/stocky/LOG.md`, and in `docs/BUILD_LOG.md` (step 18).
