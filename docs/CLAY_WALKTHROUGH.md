# Clay walkthrough: building a creature as one solid body (step 37)

This is how OpenBlendEye now builds a creature from a turnaround sheet, the way a studio sculptor
blocks one in: one lump of clay, masses melted into it, thin parts seated in it, paint read off its
shape, and every round judged against the drawing. It works for any animal-like creature; the fire
dragon was the first.

## 1. Trace the sheet (`models/clay_dragon.py`, top)

Read the sheet's side view in pixels: the torso as stations (x, top, bottom, half-width), the tail,
the neck centre line with its widths, each leg's joints (shoulder, elbow, wrist, ankle, toe tip,
plus how far out to the side), the wing (root, elbow, wrist, finger tips). `W(x, y, lat)` turns a
sheet pixel into metres with one ruler (0.016 m per px), snout toward -Y, ground at z = 0.

## 2. Block in one body (`openblendeye/clay.py`)

`Clay` is a voxel field. Every mass is a signed distance shape (ball, ellipsoid, round cone, tube
along a curve, stations along a spine) blended in with a smooth union, so masses melt together with
no seam. `mesh()` runs marching cubes and returns one closed skin, each vertex labelled with the mass
it came from, and drops floating crumbs.

- The torso is two rows of stations: a wide upper row (back, shoulders) and a narrower lower row
  (ribcage floor, breastbone). One row of round stations makes a barrel, the pot-belly look.
- The head is sculpted in the same clay: cranium, a wedge snout that narrows and flattens toward
  the nose, cheekbones, jaw muscles, a hard brow ridge that overhangs the eye, carved sockets and a
  mouth line that falls toward the hinge (rising, it reads as a smile).

## 3. Anatomy kits (`openblendeye/anatomy.py`)

Muscles placed on bones the way real animals carry them, in each bone's own frame (out, along,
front): a lion-style foreleg (scapula, deltoid, triceps, biceps, forearm thick to the paw), a
digitigrade hind leg (glute, quad, hamstring, calf, shin, hock), the arm a wing grows from (flight
muscle, upper arm, forearm, elbow and wrist knuckles), an S-curved neck with side muscles, a tapering
tail. Muscle grows slower than the limb (size ** 0.6), or it swells into slabs.

## 4. Thin parts (`openblendeye/parts.py`)

What clay can't hold sharp: horns (graded from root to tip, UV v along the horn), blade spikes along
the spine, hooked claws, teeth, wing fingers, membrane panels (fans with a scalloped edge, a Coons
patch from the arm to the flank). They are seated a little into the clay surface.

## 5. Paint from shape (`openblendeye/clay_paint.py`)

Per-vertex attributes from the mesh: cavity (creases dark, convex tops lit), belly (the ventral zone
from the spine curve), seg and around (continuous arc length and angle around the spine) for chevron
belly plates, each lit at its front and shaded where the next overlaps. Scales are Voronoi cells
(finer on the head) with a rim light. The membrane is painted from its UVs: dark near the bones,
lighter toward the free edge, veins.

## 6. Judge it (every round)

1. **Trace overlay** (`models/trace_overlay.py MODEL_mesh.npz out.png`): our outline drawn straight
   into the sheet's side and front views with the same ruler. No fitting, so it shows exactly what is
   too long, too low or too far forward. Do this first.
2. **Close-ups** (`models/clay_closeup.py --center X,Y,Z --radius R`): face, chest, shoulders. The
   whole-body eyes can't see a smile, stair-stepped plates or crumbs.
3. **The eyes**: `body_views.py`, `body_eye_pairs.py`, `python -m openblendeye.body_eye` (proportion,
   outline, colour picker, lines), and the look nets on the Acer (`body_nets_acer.sh`).
4. Rank what's wrong by how much it costs the look, fix the top three, go again.

## 7. The outline trim (a tool, off by default)

`Clay.outline_trim()` with `openblendeye/sheet_outline.py` shaves clay that pokes outside the sheet's
outline (smooth, with a depth limit). It matched outlines but left flat slabs on round shoulders,
so it is off (`"trim": 0`); fix the masses using the overlay instead.

## 8. Hard edges (`openblendeye/clay.py`, round 2)

Smooth unions of round masses always read as a soft vinyl toy. Four tools cut real edges into the clay:

- `Clay.polytope(name, planes, centre, radius)`: a convex block from a list of (point, normal) planes,
  added or carved. Its faces meet at real edges. Every block needs planes on all sides, or it runs off
  as a slab (an open brow block made a helmet on the skull).
- `Clay.chisel(point, normal, radius)`: one flat cut, bounded to a disc. Good for a small facet (the
  nose top, the jaw floor). A wide chisel on a round mass leaves a ring at its rim, so build big planes
  as polytopes instead.
- `Clay.groove(a, b, width)`: a capsule carve, for a hard line such as the lip.
- `Clay.seams(names, depth, width, pairs=...)`: a soft valley wherever two labelled masses meet, so a
  limb reads as its own form against the body. `pairs` picks which meetings crease. Inside one limb
  the seams drew rings on the thigh, so the dragon creases only limb against body (`seam_in` 0).

The fire head uses them for a wedge snout that tapers to the nose, a brow ledge with an angry V and a
chamfered outer corner, a cheekbone keel and a lip line (`hard_planes` in `models/clay_dragon.py`).

## 9. Skin break-up (`openblendeye/clay_paint.py`)

Two knobs keep the scale sheet from looking tiled: `warp` bends the scale grid with low noise, so rows
curve and sizes vary, and `mott` paints large darker and warmer patches over it.

## 10. The sculpt pass (`openblendeye/sculpt.py`, round 3)

A sculptor goes over the blocked body with a muscle brush. `muscle_pass(V, F, names, muscles)` does that
on the finished mesh from the labels alone, so it works on any creature: each muscle gets its long axis
from its own vertices, a bulge brush (full belly, pinched at both ends) and shallow fibre grooves along
that axis. Deep fibres (18 mm) painted as dark slashes, like scars; bulge-led with light fibres reads as
muscle (`sculpt` 2.5, `fibre_d` 0.5).

Scale relief: `P["relief"]` in `clay_paint.py` turns the scale and plate pattern into real displacement
on a subdivided body (`p_relief` 0.006 m, `relief_sub` 1): domed scales rising from their seams, belly
plates as shingles. The hide catches light and casts small shadows instead of being only painted.

## 11. The painter's light (`openblendeye/lighting.py`, round 4)

The sheet is painted under one warm key from the upper left, a hot rim behind the creature and a warm
bounce from the ground. `painter_rig(scene, camera, "painter")` builds that rig from Blender's own sun
lights, placed relative to each camera (so every view gets the same painted light): key 40 degrees
round and 48 up, rim 160 round, a second rim on the other side, a low warm bounce, and a warm world fill.
`body_views.py --light painter` uses it for the painted renders and the studio light for the clay ones
(the clay should show form, not mood). On the same model it raised the colour picker from 69.8 to 72.8
and the lines eye from 71 to 73. Other presets can be added to `PRESETS`.

## 12. The big-cat leg kit (`openblendeye/anatomy.py`, round 4)

New options on `foreleg` and `hindleg`, all off by default so old builds stay the same:

- `heavy`: the forearm's extensors swell high on the outside as a long wedge from the elbow, the flexors
  sit high behind, and the elbow point sticks out; the upper bone is thinner so muscle makes the shape.
- `taper`: how hard the lower leg narrows to the wrist and hock. The sheet's lower legs stay fairly
  thick (0.3); a full taper read as a deer and the eyes called the legs thin.
- `knots`: small muscles between the big ones (brachialis, the deltoid's lower head, the vastus).
- `tendons`: cords down the back of the forearm, the Achilles cord, cords down the long hind foot.
- `spur`: blade spurs raking back from the forearm and hock, built as spike meshes (a voxel cone lost
  its tip and vanished).
- `toe_len`, `knuckles`: longer toes with raised knuckles, pinched between, splayed wider.
- `slim` (hind): thins the thigh side to side only, so the hips narrow from behind and keep their mass
  from the side.

The key tool under them is `on_skin(clay, name, a, b, t, direction, radii, show)`: it marches from the
bone to the current skin and sinks the mass so a set part of it stands proud. Masses placed by fixed
offsets vanished inside the thick limb (the label counts showed none of the knots on the surface);
on the skin they always show. `skin_point` is the same march for anything else that must sit on the
surface (tendon ends, spur roots).

In `clay_dragon.py`: `elbow_out` pushes the elbows out and `feet_in` draws the front feet in under the
chest (the sheet's stance), `frill_jag` swaps the long fanned cheek blades for a ragged fringe of short
spikes hugging the cheek and jaw, `head_w` narrows the skull across, `hip_slim` passes `slim`.

## 13. Belly plates as shape (`plate_pass` in `openblendeye/sculpt.py`)

Painted plates shade flat under a real light. `plate_pass(V, F, mask, phase, depth, across)` takes the
same plate phase the paint uses (arc length along the spine plus the chevron term), so shape and paint
agree: each plate rises from a low front seam to a proud rear edge and steps down to the next, like
shingles, rounded across. `plates` 1.0 = a 12 mm step.

## 14. Plates along the centre profile (`profile_arc` in `models/clay_dragon.py`)

Plates were spaced by arc length along the spine. On a deep chest every skin point is nearest the same
few neck-root samples, so that arc length hardly changes over the whole chest, and the chest came out
as a smooth orange ball. A first fix followed a "belly line" found by rays from the spine; on the chest
those rays bunch up and the plate edges came out as a maze of contour lines. What works: cut the mesh
with the centre plane (x = 0, the side view), chain the cut into loops, and take the longest loop as
the profile (back, tail, belly, chest, throat). Each belly vertex takes the arc length of its nearest
point on that profile, seen from the side. The profile runs straight down the front of the chest, so
the plates come out as clean bands across it, as on the sheet. Paint and plate shape use the same
number. Any creature that is symmetric about its centre plane gets it.

## 15. Melt and the Fill brush (`on_skin` melt, `fill_pass` in `openblendeye/sculpt.py`)

Small masses laid on the skin (knots, the outer quad) now melt in by half their own thickness
(`AN.MELT`, knob `melt`). Where three masses met over a thinner leg bone, the closeups still showed
small holes in the hind thigh. The Fill brush lifts any pocket deeper than 4 mm up toward the surface
around it (40 rounds of neighbour averaging stand for "the skin past the dent"). It runs on the limbs
only, kept away from their creases with the body, so muscle separations and scale seams stay. Knots
are also kept out of the creases and the fibre grooves, which met at the ends of so small a mass.
The last of the "holes" were paint: crevice darkening at 1.25 painted every shallow dent black under
the raking painter light. At 0.6 (knob `p_cav`) the muscle separations still read and the dents don't.

## 16. Big scales that follow the body (`openblendeye/scales.py`)

The Voronoi tiles of rounds 1 to 5 were a fine even speckle; the sheet paints big overlapping scales
that run with the body. The scale tool lays them as real shape, in four steps:

1. **More surface.** The clay mesh is split once (each triangle into four, `sc_sub`), so a scale of
   5 cm gets about a dozen vertices across.
2. **Flow coordinates.** Every vertex gets a "along" and an "around" number. On the trunk (neck, chest,
   torso, tail, throat) "along" is the arc length of its nearest point on the spine, and "around" is the
   angle around the spine times the local radius, with the seam under the belly where the plates hide
   it. Each leg and wing arm does the same along its own bone chain (the chain's ends are extended by a
   metre, or the round shoulder ball fans into thin stripes). Where a limb meets the trunk the two
   families blend over a band.
3. **A shingle lattice.** Rows run along the body; each row is offset by half a scale, and each scale's
   rounded free edge lies over the root of the next row (overlap 0.42), like a roof. The scale size
   follows the body: smaller on the head end of the neck (`sc_neck`), biggest on the flanks (`sc_size`),
   small on the tail tip (`sc_tail`), limbs and wing arms smaller (`sc_limb`, `sc_wing`).
4. **Shape and paint from one source.** The lattice gives a height (dome from root to free edge), a seam,
   a free-edge rim and one tone per scale. The height moves the vertices along their normals (knob
   `scales` times 4 mm); seam, rim and tone go to the shader as attributes (`sc_seam`, `sc_rim`,
   `sc_tone`, under `sc_mask`), so the painted seam sits exactly in the carved one. The head and the
   belly plates are masked out: they keep their own patterns.

The domes catch more of the form light than the flat tiles did; the side view came out 14% brighter
than the sheet, so the scaled hide starts a step darker (`p_sc_dark`), and the per-scale tone is used
at full strength (`p_sc_tone` 1.0). The bigger mesh (1.26 million vertices) cannot take the old relief
subdivision on top (it ran out of memory), so that is switched off when scales are on.

## 17. The neck's S and the wing lift, in the trace (`NECK_S`, `WING_IN` in `models/clay_dragon.py`)

The plan said to bend the neck and lift the wings with the live brush on the Acer. They went into the
trace instead: a brush stroke on a finished mesh is lost at the next rebuild, while a trace change is
kept by every build after it. The neck's centre line now follows the sheet's side drawing, rising up and
back from the chest and then forward into the head (knob `neck_s`, 0 = the old straight column, 1 = the
sheet's line). The wings' wrists and finger tips come in toward the sheet's front drawing (`wing_in`):
at 1.0 the front wings turned into edge-on blades, at 0.5 they keep their broad membrane and still fit
the front outline better. The side outline did not move: the 3/4 neck that looked straight was mostly
the eye camera's 35 degree view, which hides the S.

## 18. The beauty light and camera (`models/beauty_render.py`, preset `beauty`)

The eye views keep the painter's light and the sheet's flat 400 mm cameras, so scores stay comparable
round to round. The pictures for a person get their own pass: a framed 3/4 hero shot from 50 degrees, a
little above eye level, with a 110 mm lens (mild perspective, as the sheet's 3/4 drawing), plus side,
front and a back 3/4. The light preset `beauty` has a broad soft key (wide sun angle), a hot warm rim
from behind that draws the glowing edge on spikes and wing bones, a cool sky fill so the shadow side
goes crimson instead of flat orange, and a faint warm floor bounce. AgX with the Punchy look at
exposure -0.8 gives the sheet's deep crimson; with Standard or at exposure 0 the body read as flat
orange plastic. A shadow-catcher floor gives the feet a shadow; the long key shadow is kept at 45% so
the picture reads like the sheet's soft floor shadow. (Linking the suns to the dragon alone, so the
floor got only the sky's shadow, dimmed the dragon itself by a third in Cycles 5.3 on the CPU; not used.)

## 19. A head grafted onto the clay body (`openblendeye/head_graft.py`)

The clay body's own head was a long ellipsoid wedge: right length, but half the sheet's depth, a horse's
head on a dragon. The best head we had was the one traced from the close-up sheet at step 35, built
alone with its own neck. Rather than re-sculpt that head a second time in clay, the graft moves it onto
the body and lets the clay melt it in:

1. `models/head_dump.py` opens the head file, applies its picked palette and saves every mesh (skull,
   jaw, horns, crown plates, frills, eyes, lids, teeth, gums, mouth) with its painted colour to one npz.
2. The head is placed by two landmarks: the eye in the close-up sheet and the eye in the turnaround's
   side view, a scale (0.60) and a nose-down pitch (2 degrees), fitted so the head's side outline
   covers the turnaround's (89% overlap, head region only). A cut plane through the head's own neck
   (close-up pixel 175,300) marks where the head stops and the body's neck takes over.
3. The skull and jaw go into the clay as signed distance fields (`add_to_clay`): one more mass in the
   same smooth union as the neck, so the join is one surface, not a collar.
4. After meshing, every clay vertex near the head is pulled onto the source head's skin and takes its
   paint (`relief_and_paint`). The pull fades across the cut and with distance, so the neck blends.
   The pull can be weaker in places (`relief`): toward the nose it is 35%, so the snout keeps the
   clay's smooth plates and not the source's fine shingles (the sheet paints the snout smooth).
5. Everything else comes over as parts with their own paint. Pieces past the cut (the source head's
   own neck spikes) are dropped; the body's crest takes over there. Cheek frills can be shrunk toward
   their roots (`frill_scale`, 0.65: the source's fan read as a lion's mane on the bigger body).

The skin shader leaves the grafted area alone where it would fight the graft: no Voronoi scale bump or
displacement under the head paint, and less of the body's form light. Knobs in `models/clay_dragon.py`:
`head_src` (0 = the old clay head), `hg_k`, `hg_pitch`, `hg_x`, `hg_y`, `hg_frill`, `hg_relief`,
`hg_relief_snout`, `hg_spike_g` (caps the yellow in the crown and frill paint), `hg_eye_emit`.

To judge a head on the whole dragon, `models/head_on_body_views.py` shoots the close-up sheet's side,
3/4 and front views around the eye with the painter's light, and `models/colour_eye_pairs.py --heads
head_front,head_side,head_34` scores them (there is no open-jaw pose on the whole dragon).

## 20. The neck mane and the back's side rows (`neck_mane` in `models/clay_dragon.py`)

The crest from step 36 marched from the spine "up and a little back" to find the skin. On the neck the
spine runs down into the chest, so that direction pointed at the withers: every neck spike went in at
the shoulders and stayed buried, and the neck read bare. Baibhav's correction (no dragon in the sheet
has a bare neck) is now `neck_mane`: plates placed on the neck's own trace stations, at the oval's
radius in the plate's direction, snapped to the skin. Each station has a broad dorsal plate swept back
and a little up, plus one either side at 70 degrees from the dorsal line that splays outward
(`mane_splay`), so the neck reads wide and fierce from the front. Plates grow toward the withers. The
old crest skips the neck (`mane_gap` past the neck's end) and carries on down the back and tail. Down
the back, a smaller spike stands either side of the crest (`back_rows`, 18 degrees out, to
`back_rows_end` of the spine), kept close to the spine because at the wing roots' width they vanished
into the wing attach.
Knobs: `neck_mane` (count), `mane_u0`, `mane_u1`, `mane_h`, `mane_side`, `mane_side_ang`, `mane_splay`,
`mane_gap`, `back_rows`, `back_rows_ang`, `back_rows_out`, `back_rows_end`.

## 21. Any creature from a plan file (`openblendeye/creature.py`, `plans/storm.json`)

Steps 36 to 43 built the fire dragon with one script full of fire-dragon numbers. Step 44 pulls the
steps apart so a second creature runs through the same order, with everything that belongs to one
creature in a plan file (JSON) and everything that is a method in a kit:

1. **Measure the sheet** (`openblendeye/sheet_trace.py`). The plan gives the sheet, the side panel's
   ruler (metres per pixel, where y=0 and z=0 sit), colour rules for backdrop, body and dark ink, and a
   hand-placed centre line from snout to tail tip. Rays go out square to that line on both sides: the
   back ray stops where the body colour ends (it steps over a pale gap up to 4 px, so a painted
   lightning streak does not end the body) and keeps walking to measure fur past the skin; the belly
   ray crosses the pale belly plates. Per spine point the plan can say which way is "back" (a neck
   that hangs from the head has its back facing the tail) and how far a ray may go (so a belly ray
   does not run down a leg). The overlay picture shows every station; check it before anything else.
2. **Block** (`creature.block`): one oval station per measured point (depth from the trace, width as
   a share of depth along the body), labelled neck / torso / tail by spine segment, smooth-joined
   into one clay volume, with depth clamped per part.
3. **Legs** from the anatomy kits (step 39) at joints placed in sheet pixels, with per-kind overrides
   (`legs.by_kind`), so front and hind legs can differ.
4. **Head** (`openblendeye/head_kit.py`): a head frame from two points (back of skull, nose tip) and
   a shape dictionary in head lengths: cranium, cheeks, snout, nose pad, nostrils, jaw, mouth slit,
   brows, eye sockets; parts for eyes, slit pupils, fangs, ears, whiskers; antlers from
   `parts.antler` (a curved beam with tines).
5. **Skin**: the same muscle, fill, subdivide, belly-plate and scale passes as the fire dragon, then
   the same paint with the plan's palette. `paint.belly_w` and `paint.belly_deep` set how wide the
   belly strip is and on which parts.
6. **Fur** (`openblendeye/fur.py`): flame-shaped locks (a flat tube that tapers and sweeps), laid as
   a mane along the back (height = the larger of the measured fur and a floor curve, capped), a ring
   round the head, cheek tufts, a beard, a chest tuft and a tail fan. All lengths are in the plan.
7. **Marks**: lightning streaks drawn as branching zigzags in the body's own length-and-around
   coordinates so they wrap the body; painted through the `streak` attribute.
8. **Eyes**: `body_views.py --prefix storm_ --cam ...`, `body_eye_pairs.py --plan`, `body_eye --zones
   storm` (zones per creature: the storm sheet has three blues, pale and beige instead of orange).

What stayed by hand: the centre line, leg joints, head points, antler points, and the fur and paint
numbers were read off the sheet by eye. The outline trim (step 37) is in the runner but off for the
storm: its sheet panels do not line up closely enough, so trimming to the side outline shaved the
legs. Turning it on needs each panel registered to the model first.

## 22. A set from a plan file (`openblendeye/environment.py`, `plans/env_dragon_peak.json`)

Step 45 builds the place the fight happens in, the same way step 44 builds a creature: the order in a
runner, every number in a plan. It opens the fight file (cameras, timeline markers, rigs), takes out
what the plan's `remove` list names, and builds:

1. **Rock** (`block`, `fuse`, `carve`, `rock`). Each rock is a list of blocks: prisms (sides, top and
   bottom radius, twist, tilt, squash, a few stacked levels) and boxes. A voxel remesh fuses them into
   one mass; `carve` then pushes each point by Voronoi facets (tall cliff faces), cracks, rock layers
   (strata) and fractal noise. A ledge box in the plan is flattened back after carving, so the fire
   dragon's landing spot stays flat. Carving writes `crack`, `ledge` and `band` attributes that the
   paint reads.
2. **Paint** (`rock_material`): layer bands from a palette, grit, dark cracks, dust on up-facing
   faces, a wet look as the storm comes in, and haze that grows with distance from the camera.
3. **Clouds**: two displaced sheets with a noise-cut, back-lit cloud shader (the cheap part for a 2 GB
   card), and one real volume box only where the cameras fly close.
4. **Sky**: Blender's sky texture under a hand-set dusk colour ramp (horizon, low, mid, zenith, a
   glow on the sun side), mixed into a dark storm sky by the scene value `obe_mood`.
5. **Storm**: a spiral cloud deck overhead (noise read through a swirl map, so the clouds are wound
   into arms instead of drawn as stripes; a small clear eye sized in metres), rain streaks, a forked
   lightning bolt (midpoint displacement) and flash lights, all driven by `obe_mood`, `obe_bolt` and
   `obe_rain` keyed on the timeline (`timeline` in the plan).
6. **Dragons**: both locked models are appended as they are and placed at the fight rigs' positions
   per shot (`env_shots.place_dragons`). They are not rigged yet, so the stills show them static.

`openblendeye/env_shots.py` renders one still per storyboard shot. It picks the frame inside the
shot's cut where the dragons the shot is about sit best in frame (or takes `frame` when
`frame_fixed` is set), and runs the environment eye (`openblendeye/env_eye.py`) on each still:

- **framing**: share of each dragon on screen, its height on screen against a range for the kind of
  shot (wide, medium, close, low), and which edges cut it;
- **scale and skyline** (wide shots): how many dragons tall the peak stands, and how jagged its
  outline is (top-edge variation and the number of tips);
- **readability**: how much each dragon differs from the ring of background around it;
- **palette**: brightness, saturation, warm share and cool top against the dusk, turning or storm
  targets in the plan.

What stayed by hand: the block list (where the summit, spires and ledge go), the dusk ramp colours,
and judging the pictures. The eye missed two things my look caught: white ghost copies of the old
dragons (lesson 196) and a spiral sky that read as plain haze (lesson 199).

## 23. Rigging a locked model again and moving a fight onto it (`openblendeye/rig_refit.py`)

Step 46 puts both locked dragons back into motion without touching their shape. The old fight
(Dec 13) was animated on rigs built for the old models; the new models are a different size and
shape, so the rigs are rebuilt and the motion is moved across.

1. **Save the old motion** (`models/dump_fight_motion.py`): every old bone's world matrix on every
   frame, with the old IK already solved, plus rest matrices, parents and lengths, in one `.npz`.
2. **New skeletons from the build data** (`fire_skeleton`, `storm_skeleton`). The fire dragon's bones
   come from the same numbers that built it (`models/clay_dragon.py`: spine curve, neck line, leg
   joints, wing root, elbow, wrist and finger tips), so they sit inside the clay. The storm dragon's come
   from its plan file (`plans/storm.json`: spine trace, leg joints, head points). A side, top and front
   picture of the bones over the mesh points checks the fit.
3. **Skin weights.** The storm dragon uses Blender's bone heat on a voxel copy of its body. The fire
   dragon's clay body is an open shell, so heat fails there (lesson 202); `fire_envelope` weights it by
   distance to the bones each region may follow (the body's `is_leg`, `is_wing` and `is_head` marks),
   smooths the weights on an even sample of the skin, and splits the head on the mouth line into Head
   and Jaw. Parts (claws, spikes, fur) copy the body's weights from the nearest face; head parts follow
   one bone; the wing membrane sits between its finger bones and blends into the flank near the body.
4. **Move the motion** (`pose_fire`, `pose_storm`): each new bone takes the old bone's change of
   world rotation from its rest (lesson 204), so lengths and rolls do not matter. The fire dragon's
   root and hips follow the old ones; its feet are centred where the old feet stood, and where it
   stands on the ledge the lowest toe is put where the old lowest toe was. The storm dragon's spine is
   laid along the old spine's path by arc length (lesson 205). Jaws open only part way (fire 0.5,
   storm 0.6), because the fused clay mouths stretch.
5. **Hold planted feet** (`pin_feet` in `models/refit_preview.py`): IK holds an ankle where its toe is
   on the ledge and still (lesson 206).
6. **Set fixes**: one scale for the whole film (each dragon at its model size), each shot's exposure
   keyed on the timeline (lesson 207), and a storm colour tint for the dusk light (lesson 208).
7. **Check and render**: pose sheets (side and top of each dragon on key frames), the skin check, the
   motion eye (pops and foot slides against the old fight), then the preview frames and
   `models/preview_eyes.py` (environment eye on each shot's frame, contact sheet, video).

What stayed by hand: the region rules for the fire skin, the jaw limits, the tint strength (judged by
eye on shots 3 and 8), and the call that the storm dragon's belly-up rolls are the old animation's own.

## 24. Making the motion read alive, and an eye that watches the whole film (step 47)

Step 46's preview moved, but the storm dragon rolled belly-up in the flurry, both bodies swung like
stiff logs, and four cameras lost a dragon. The environment eye missed all of it because it judges one
still per shot. Step 47 fixes the motion from the bones and adds an eye that reads every frame.

1. **Sample the bones** (`models/preview_v2.py`, `sample`): every bone's world matrix on every frame,
   with meshes hidden so frame changes are quick. `openblendeye/motion_polish.py` works on these
   arrays only (numpy, no Blender), so every fix can be checked before anything is keyed.
2. **Upright** (`MP.upright`): a bone's body up is its rest up turned by its pose. Only bones that lie
   flat can tell up from down, so only those (weight over 0.3) are anchors; each anchor's turn about its
   own length that brings its up to the sky is found, the turns are filled in between anchors along the
   spine, smoothed over time and held to 30 degrees per joint (lesson 210). The head is in the chain, or
   it keeps the old roll (lesson 211).
3. **Body wave** (`MP.body_wave`): a sine wave running from head to tail along the spine, up-down and
   sideways a quarter turn apart, growing toward the tail. The bones are laid again along the waved
   path at their own lengths, so nothing stretches. The wave eases on the frames where a hit lands, so
   the hits still read (lesson 212).
4. **Looser fire dragon** (`MP.flex_track`, table `FIRE_FLEX`): each neck, tail and wing bone's turn
   is made bigger (gain), delayed by a frame or more down the chain (the tip follows the root), plus a
   small sideways sway; a turn is never pushed past 70 degrees.
5. **Cameras** (`openblendeye/framer.py`): each camera is aimed and zoomed on every frame to fit the box
   around the planned dragons' bones (pushed out 0.6 m for the skin), then smoothed over time. A shot
   can keep its camera spot, stand back along its old view, follow a path (the fall), or frame only part
   of a dragon (the roar frames the storm dragon's head, neck and chest, with room above for horns).
6. **Plan fixes**: the launch shot lists both dragons; the fall shot's check frame is the end of its
   pull back. The storm dragon waits off screen until shot 3, as the storyboard shows it first there.
7. **Pose eye** (`openblendeye/pose_eye.py`): reads the saved film's bones and cameras on every frame.
   Upright (share of frames where more than 30 % of the flat bones are belly-up), flex (how far each
   joint's signed swing moves over the film, lesson 213), wave (the tail follows the head a frame or
   more later), coverage on every frame of a shot by shot kind (wide 85 %, medium 70 %, low 45 %, close
   35 % of the bones), rock blocking the view (rays from the camera to the bones, lesson 217), and a
   plan check that flags a dragon in view but missing from the plan.
8. **Loop**: run the pose eye, fix what it names, run it again. The first run on the fixed film found
   two shots nobody had listed (impact and roar) and a tail that was still stiff; the second pass fixed
   those.

What stayed by hand: the wave size and speed, the fire flex table, the stiffness thresholds (set from
the step 46 preview that read stiff on screen), and the framing numbers for each camera.

## Run it

```
python models/head_dump.py --head fire_head_s35.blend --paint paint_s35.json --out s35_head_painted.npz   # once; OBE_HEAD_NPZ points at it
python models/clay_dragon.py --out dragon.blend --knobs '{"voxel":0.011}'
python models/trace_overlay.py dragon_mesh.npz overlay.png
python models/body_views.py --blend dragon.blend --out v --size 900 --samples 48 --clay --light painter
python models/clay_compare.py cmp.png "new:v/renders" "clay:v/clay"
python models/body_eye_pairs.py v/renders examples/fire_body/pairs/NAME
python -m openblendeye.body_eye examples/fire_body/pairs/NAME
python models/head_on_body_views.py --blend dragon.blend --out h
python models/colour_eye_pairs.py --heads head_front,head_side,head_34 h/renders examples/fire_head/pairs/NAME
python models/beauty_render.py --blend dragon.blend --out beauty --size 1500 --samples 96 --shots hero,side,front,back34
python models/dump_fight_motion.py --blend dragon_fight_polished.blend --out old_motion.npz
python models/refit_preview.py --env dragon_fight_environment.blend --old old_motion.npz --out dragon_fight_preview.blend
# render the animation (Cycles, 640x360, 8 samples), frames to DIR/f_0001.png ...
python models/preview_eyes.py --blend dragon_fight_preview.blend --frames DIR --out preview
python models/preview_v2.py --base dragon_fight_preview.blend --out dragon_fight_preview_v2.blend --plan plans/env_dragon_peak.json
python openblendeye/pose_eye.py --blend dragon_fight_preview_v2.blend --plan plans/env_dragon_peak.json --out pose_eye.json
```

Any creature from a plan (step 44):

```
python -m openblendeye.creature plans/storm.json --out storm.blend --overlay trace.png [--set fur.mane.len_k=1.3]
python models/body_views.py --blend storm.blend --out v --prefix storm_ --cam "body_34=38,1;body_side=90,1" --size 720 --samples 24 --light painter
python models/body_eye_pairs.py v/renders examples/storm_body/pairs/NAME --plan plans/storm.json
python -m openblendeye.body_eye examples/storm_body/pairs/NAME --zones storm
PAIRS_ROOT=examples/storm_body/pairs bash models/body_nets_acer.sh BRANCH NAME     # on the Acer
python tests/test_creature_kits.py
```

A set from a plan (step 45):

```
python -m openblendeye.environment -- --plan plans/env_dragon_peak.json --base dragon_fight_polished.blend --fire fire_dragon_neck_spikes.blend --storm storm_dragon.blend --out env.blend
python -m openblendeye.env_shots -- --plan plans/env_dragon_peak.json --blend env.blend --out shots --size 1280 --samples 64 [--shots s08_roar,s09_strike] [--save env_final.blend]
```

## 25. Remaking a whole scene with everything learned (`models/preview_v3.py`, `models/assemble_v3.py`, step 49)

Step 47 fixed the motion and the cameras one shot at a time. The check after it found twelve problems
across the film: the storm dragon never looked at its foe, the impact never landed, the flurry cut like
a metronome, there was no held beat before any hit, the strike was flat and the fall was two specks.
Step 49 rebuilds the scene in one script, on top of step 47's file, in this order:

1. **Gaze** (`storm_gaze`): the muzzle (the head bone's +Y) is turned toward the fire dragon's chest on
   every frame, shared down the neck (S02 a fifth, S01 a third, S00 almost half, the head the rest),
   with the pitch held between 18 degrees up (30 in the roar) and 55 down, and the head's top kept up.
2. **Contact** (`contact_offsets`): at each planned hit, the closest pair of bones is found and the whole
   storm dragon is moved to meet the fire dragon, then knocked back. Then gaze again (lesson 219).
3. **Fire feet** (`pin_fire_feet`): the foot targets hold still for the take-off frames.
4. **Held beats** (`ma_warp`, `apply_warp`): one local time warp before each of the three biggest hits,
   applied to every animated curve in the scene (lesson 220).
5. **Cameras on the final motion** (`cameras`): every two-dragon shot keeps the storm dragon on the left
   and the fire dragon on the right. A camera spot is scored on that side rule, rock blocking a dragon,
   rock filling the frame (against the evaluated rock, lesson 222), and staying above the clouds and
   near its subject (lesson 221). The flurry is recut to eleven shots of mixed length and size, the
   close ones framed on the meeting point of the bodies and allowed to look up at them against the sky
   (lesson 225). New shots: an eye close-up before the strike, and a fall seen from above (lesson 224).
6. **Look**: a rim light that touches only the dragons, aimed from each frame's live camera; a deeper
   storm blue; softer rain and sky rings; a new branching bolt with its own light that pulses; the set
   flash lowered after testing each light alone (lesson 223); shorter shutter in the flurry; small
   camera jolts on the hits.
7. **The eyes and my own look at every step**: the pose eye after each build, and six rounds of quick
   snapshots without motion blur on the shots I changed. Each round found something the numbers missed.
8. **Finish** (`assemble_v3.py`): impact frames painted from the render on the three big hits and a glow
   on the bolt (lesson 226), then the mp4.
