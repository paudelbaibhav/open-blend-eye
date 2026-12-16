# Walkthrough: modelling a creature head from a character sheet (for an AI driving Blender)

This is the order studio modellers use to build a stylised head from a reference sheet, written
for an agent that drives Blender with Python (`bpy`) and cannot look at the viewport while it works.
We wrote it after the fire dragon's head stopped improving from small nudges (1% per round) and
was rebuilt from scratch in one pass (step 32 of the build log). The script that does every step
below is `models/sheet_head.py`; copy it for a new creature and change the traced numbers.

The one idea: **you do not nudge a weak model into a good one. You trace the sheet, block the big
masses to the trace, and only then add detail.** Every later step depends on the outline being right,
so the outline is checked against the sheet before any detail goes on.

## 0. What you need

- A sheet with at least a clean **side** view and a **front** view of the head, same scale, plain
  background. A 3/4 and a "mouth open" view help you judge, but you do not trace them.
- Blender with Python (`bpy` 5.x as a pip module or `blender -b --python`), numpy, Pillow.
- A render that is fast and plain: grey clay, one key light, no textures. You judge form on clay.

## 1. Set up the trace frame (the "background images" step)

Artists put the side and front views behind the orthographic viewports and line them up. An agent
does the same with numbers:

1. Crop the side and front panels from the sheet. Note the crop offset.
2. Pick three landmarks you can find in both views: the **eye**, the **nose tip** and the **jaw
   hinge** (or chin). Read their pixel positions.
3. Choose one scale `S` (world units per pixel) and one origin, and write a tiny function
   `W(x, y, lat)` that turns side-view pixels (x along the snout, y down) and front-view lateral
   pixels into a world point. In our script: `X = lat*S`, `Y = Y0 + (x-NX)*S`, `Z = Z0 - (y-NY)*S`.
4. Match the front view to the side by one distance both show (we used eye-to-chin). Front pixels
   are then scaled by that ratio (0.867 for this sheet).

From here on **every number in the model is a pixel read off the sheet**, so the model can be
checked against the sheet at any time.

## 2. Trace the outline as stations (the "block-in" curves)

Walk along the side view from nose to neck. Every 10 to 30 pixels, write one **station**: the x,
the top y, the bottom y, and the half-width read from the front view (at the top, middle and bottom
of that slice). Do this separately for:

- the **upper head** (snout and skull),
- the **lower jaw** (a separate piece, so the mouth can open),
- the **neck** (centre line and depth/width),
- the **eye** (centre and size).

Tips: put more stations where the outline bends (nose hook, brow, jaw corner). Stop the upper head
at the back of the skull; the neck starts under it.

## 3. Block the big masses

Loft each station list into a closed shell (a ring per station, a rounded square section works
well: superellipse n about 2.6). Upper head, jaw and neck are three separate shells. Then add the
**secondary masses** as soft capsules, mirrored, the way artists add clay strips: brow ridge, nose
bulb, cheek, cheekbone, chin, jaw ridge. Big shapes first; nothing smaller than an eye yet.

**Check now (blueprint check):** render the side and front orthographically with the same pixel
mapping and lay them over the sheet (`models/blueprint_check.py`). Fix stations until the outline
sits on the sheet. Do not go on until it does: this is the step our old head never had.

## 4. Merge and smooth (the remesh step)

Join the masses and **voxel remesh** (about 1/150 of the head length; we used 0.006) so they become
one clean surface, then **corrective smooth** to melt the joins. This is what sculptors do with
Dyntopo or remesh before carving. Keep a copy of the un-remeshed shells (we keep them in a hidden
`*_Base` collection) so you can rebuild.

## 5. Carve (primary sculpt strokes)

Move vertices along their normals with soft falloff, measured in sheet pixels:
eye sockets (in), nostrils (in), the mouth corner (in), the brow overhang (out and forward over the
eye). These are the strokes that give the head its expression. A few large strokes beat many small
ones.

## 6. Surface detail (tertiary)

Only now: scale plates (Voronoi cells, grooves between, a slight dome on each, bigger toward the
back), belly scutes (wide chevrons down the front of the neck), horn ridges (rings along the horn).
Mask each detail to where the sheet shows it.

## 7. Separate pieces

Things that stick out are their own objects, built along paths traced from the sheet:

- **Horns:** a tube along the traced curve (side view gives x/y, front view gives the lateral sweep),
  radius tapering to a point, ridge rings.
- **Spikes and frills:** flat blades (tube flattened about 0.5) with a base, direction and length
  per spike, read from the sheet; broad face toward the camera they show in.
- **Teeth:** cones rooted inside the lip line, upper and lower lists separate.
- **Eyes and tongue:** spheres, placed in the carved sockets.

Mirror everything that has a pair.

## 8. Make the jaw open

Put an empty at the traced **jaw hinge** and parent the jaw, lower teeth and tongue to it (update
the view layer before parenting so the parent inverse is right). Rotating the empty opens the
mouth for the roar view. A rig can later drive this same pivot.

## 9. Judge it the way an artist does

Render clay views (side, 3/4, front, roar) next to the sheet and the previous version, and look:
is the silhouette right, are the masses right, does it read as the same character? Use scores only
as a second opinion: on this head the scores could not see form well enough to guide big moves.

## 10. Colour last

A flat colour per part (skin with a painted belly mask, horns, spikes, teeth, eyes) and crevice
darkening from Cycles' pointiness is enough to compare against the sheet. Real look dev comes after
the form is approved.

## 11. Tune toward the sheet (step 33)

Once the outline is right, tune one part at a time with a close-up camera on that part next to the
same part on the sheet:

- **If a part does not read, check what covers it first.** Our eyes were hidden by crown plates
  rooted at a moving outline. Root spike rows on landmarks (start them behind the eye).
- **Spikes are plates, not blades:** a leaf outline, a diamond section with a ridge, the tip curled
  back, a few overlapping rows, rim lit and tip dark.
- **Eyes:** almond ball with lids on its surface, a heavy brow above, and a painted iris with a slit
  pupil. The pupil and the dark rim are what make an eye read from far away.
- **Mouth:** tongue in the jaw, gum rolls, hooked teeth with a fang pair, ridged palate, no scales
  inside the lip line, colour going dark toward the throat. Anything on the jaw rides the hinge.
- **Scales:** check the stamp's real cell size; make each plate rise toward its back edge so they
  overlap; give every plate its own shade and keep the seam distance for the paint.

## 12. Let Blender find and fix on its own (step 34)

1. **Name the mistakes.** Write down what your own eye sees wrong first. For each one, write a check
   that measures it on the sheet and on the model with the same code (`openblendeye/gap_eye.py`): a
   name, a tolerance, which way is wrong, and the knob that fixes it. Run it on the sheet against
   itself: nothing should flag.
2. **Give the model knobs.** Every number the check can ask for is a knob on the build
   (`sheet_head.py --knobs`), so a fix is one rebuild, not a hand edit.
3. **Loop** (`openblendeye/fix_loop.py`): worst problem first, two sizes of fix side by side, both eyes
   on each, keep only what fixes the problem without making another; two failures mark it stuck.
4. **Compare the eyes with your own look** at the end. What you see and no check flags becomes a new
   check; what is stuck needs a person.

## 13. A big step toward the sheet's look (step 35)

1. **Read the sheet two more ways.** A colour picker per zone (`openblendeye/colour_picker.py`: the
   palette and how much of the head each colour covers) and a pencil sketch (`openblendeye/line_eye.py`:
   outline, inside lines, how calm the curves are). Run both on the sheet against itself first.
2. **Change the kind of shape, not its size**: shingle scales instead of tiles, plates that bend like
   flames, jagged crown rows, a layered mane, a leaning neck, full rows of fangs, a hollow mouth. Each
   is a knob, so the old head is always one setting away.
3. **Pose like the sheet** for each view (the roar throws the head back).
4. **Paint from the picked palette** with crisp zone edges, then let the paint loop
   (`models/colour_match.py`) match each zone's rendered colour to the sheet's.
5. **All eyes on every change**, then your own look; write down what you see that no eye flags.

## 14. The whole body (step 36)

1. **Trace the turnaround's side view** the same way as the head (a px to metre frame), plus the half
   widths from the front and back views. Place the finished head by two points (snout, eye).
2. **Block the masses**: torso rings, a neck root out of the head's neck, legs as tubes through the
   joints in the sheet's stance, muscle and chest masses; remesh and smooth into one skin. Wings,
   spikes, spade and claws stay separate pieces.
3. **Measure what makes it read adult** on the sheet and on ours with the same code
   (`openblendeye/body_eye.py`): belly clearance, leg thickness, stance, torso width, outline.
4. **Refit the cameras** to the new body before trusting any score.
5. **All eyes, every build**: look nets on the Acer, proportion, outline, picker and lines in the cloud;
   then your own look, and write down what no eye flags.

## Order in one line

trace frame → stations → big masses → blueprint check → remesh and smooth → carve → plates →
separate pieces → jaw hinge → clay compare → colour → named checks → knobs → find-fix-check loop →
picked palette and pencil lines → shape kinds → pose → paint loop → body trace → masses → proportion
eye → camera refit.

## Run it

```
python models/sheet_head.py --out head.blend                       # build (about 5 s)
python models/blueprint_check.py --blend head.blend --out bp.png   # outline over the sheet
python models/clay_views.py --blend head.blend --out views/        # clay: side, 34, front, roar
python models/clay_views.py --blend head.blend --out colour/ --colour
```

With Blender itself: `blender -b --python models/sheet_head.py -- --out head.blend`.
