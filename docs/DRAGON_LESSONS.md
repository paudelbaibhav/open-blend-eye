# Dragon lessons

What the first dragon (the gray fire dragon, December 12, 2026) taught, in the order it was
learned. The next dragon reads this first. Every fix here is already in `models/dragon.py`,
`models/check_dragon.py`, `models/gate_dragon.py` or `models/make_dragon.py`; a new dragon's knobs
start from the fire dragon's fitted values (`examples/dragon_fire/params.json`).

## What the sheet needs

One image with the dragon drawn 8 times in a row, at 0, 45, 90 ... 315 degrees, the first facing
you and turning so its left side comes round next. Orthographic (no perspective), the same size
and the same pose in every view, on a plain light background, no labels or shadows. A pose with
the wings half open and the tail straight back carves best. The fire dragon's sheet is about 270
pixels per view, which is enough for the big shapes and not for fine detail.

## Lessons

1. **A view can be drawn twice.** The sheet's 135 degree view (turn_03) is drawn as a second
   front-left view. The 360 eye flags it; it is kept as a check only and the fit uses the other 7.
2. **Mark wings and feet only where they read.** In the side views the wing knuckles sit at a
   different place along the body than in the other views, and the left and right feet can't be
   told apart. Mark wing knuckles and feet only in the front, back and corner views.
3. **Hold the turns near their steps.** With only three points in some side views, the eye needs
   each view's turn held within 3 degrees of its 45 degree step (`az_sigma 3`); 1 to 1.5 broke a
   side view.
4. **The carve is a blob.** With no top view the wings fill the space above the back, so the
   carved shape can't give the body's slices the way it does for a person. A dragon is built from
   a template of parts (spine tube, head, horns, spikes, four legs, bat wings, spade) whose knobs
   are fitted to the outlines.
5. **A free outline fit cheats.** Left free, the fit swelled the neck into a wedge that filled the
   gap between the wings in the drawings. Each place along the body now has its own width and
   depth bounds, and the score subtracts a shape penalty: bends in the spine and widths, a tail
   that gets wider toward the tip, and knobs far from their defaults.
6. **One up-sign per tube.** Tube rings flipped their up direction ring by ring where the path
   stands upright, which creased the legs and neck. Each tube now picks one sign.
7. **Tie the neck to the skull.** An extra point before the neck doubled the path back into a
   collar under the head. The neck's top point now sits inside the back of the skull.
8. **Move whole parts.** Knob by knob search stalls; moves of a whole wing, leg, neck or chest at
   once find a little more.
9. **Drop crumbs.** The voxel remesh leaves small loose pieces at thin tips (spike points, claw
   tips, wing tips). Islands under 1% of the largest piece are deleted, so the skin is one piece.
10. **Nothing under the ground.** Claws reached 7.5 cm below the ground. Any part point below the
    ground is flattened onto it.
11. **Keep the tail straight.** The fit bent the tail 0.5 m to one side to fill the views, which
    broke the left and right mirror match (85%). The drawn tail is straight, so the side-to-side
    bend is fixed at 0 and is no longer a knob.
12. **Shoulders grow out of the body.** Separate muscle balls at the shoulders and hips read as
    eggs and then as discs stuck on the chest. The upper leg is now one tube that starts deep
    inside the body and swells through the shoulder or hip, and the shoulder is held within 70%
    of the body's half-width there.
13. **Fit the horns on their own.** The whole-body score barely sees the horns, and they came out
    standing up. Starting them swept back and running a fit that scores only boxes round the head
    marks (`--focus snout,horn_L,horn_R,eye_L,eye_R --keys horn,head,snout,jaw,brow,frill`) gave
    horns that sweep back as drawn.
14. **The half-size fit misleads.** Gains found on half-size outlines with a coarse build did not
    carry to the full-size score. The fit can run on the full-size outlines with the fine build
    (`--full`, about 25 seconds a round).
15. **The views disagree about the wings.** No single rigid dragon matches every view: fitting the
    side views alone reaches 80% on them but drops a corner view to 48%, and moving the wing tips
    0.6 m forward raises the 225 degree view by 4 points and drops the side views by 6. So the fit
    stops near 71% against the carve's 80.6%, and the carve's own score is a blob's, not a
    dragon's. Further rounds moved the score by less than 0.1 point; that is the sign to stop.
16. **Thin wings are fine for the outline check.** The membranes are shells 3 cm thick. The outline
    check treats them as flat panels and matches them like any other part; the misses are where
    the wings point, not their thickness.
17. **The inside eye can't measure a drawing like this.** Only 4 to 18% of its spots survive the
    cross-check between views, because the drawn shading isn't consistent from view to view. It
    reports, but it is not a bar for an AI sheet. The outline check and the Deep Detail Check are.
18. **Deep Detail on a drawing scores low by nature.** Every part scored 24 to 38 (pass 70): the
    shape term is held down by the view conflict and the detail term by drawn shading. Use it to
    find a part in the wrong place (it found the right horn 7 cm off), not as a pass or fail.

## The second dragon: a long Chinese-style storm dragon (December 12, 2026)

A serpent-like dragon with no wings needs its own template (`models/long_dragon.py`, the "long"
kind; the fire dragon is the "winged" kind and builds exactly as before). The kind comes from the
marks, and shape.json records it. A new long dragon starts from the storm dragon's fitted knobs
(`examples/dragon_storm/params.json`).

19. **Pale fur needs a softer cut.** The fire dragon's cut (a pixel must stand 22 levels off the
    backdrop) dropped the storm dragon's white fur and pale antlers and left blocky outlines. The
    backdrop's noise is about 3, so 8 works. It is a setting (`--cut`, or `OBE_CUT_THRESH`),
    22 by default.
20. **Mark a walking dragon's feet as midpoints.** In a walking pose the left and right feet cross
    in the corner views and can't be told apart. One mark between each pair (foot_F, foot_H) is
    enough to solve the cameras and set the ground.
21. **Find a long dragon's middle from many points.** The line through the two foot midpoints
    turned the dragon 3 degrees and put the head 0.25 m off the middle. The middle plane is now
    fitted through every midline mark (snout, both feet, the tail, the midpoints between the eyes
    and between the antlers), then tipped so both feet sit on the ground.
22. **Let the neck turn a corner.** The winged dragon's smoothing along the spine fought the long
    dragon's upright neck and its S-wave (it cost 0.57 against scores near 0.87) and held the fit
    near 0.30. The neck's corner is left free and the wave's smoothing is light (0.08).
23. **Leave the whiskers out of the score.** They are a few pixels thin and stand apart from the
    body, so the cut keeps them out of every drawing; scoring them only counts against them.
    They are built but not scored.
24. **Drawn corner views can be drawn too short.** The 135 and 225 degree views show the hind body
    about 20 degrees foreshortened; the eye flags them and they are checks only. The 45 and 315
    degree views want the back half of the body lower than the side views do. Turning or tilting
    their cameras gained less than a point, so it is the drawings that disagree, and the fit stops
    near 75% against the carve's 82%.
25. **Round lumps read as beads, not fur.** The first mane, ruff and tuft were ellipsoids; the
    outline check was happy (75.4%), but the gray model looked like a column of bubbles behind the
    head and a string of beads down the back. Every fur part is now built from pointed locks
    (`lock()`: a tapered blade from a root buried in the body, bending back). After a refit the
    outline was the same (75.3%) and the model reads as fur. Look at the gray model, not only at
    the score.
26. **Raise a bound the fit leans on.** After the fur change the ruff's size sat on its upper bound;
    the bound went from 0.9 to 1.4 m.
27. **Blender needs EGL.** A fresh machine aborts the gate's gray renders until the Mesa EGL
    libraries are installed (`libegl1 libegl-mesa0 libgl1-mesa-dri`).
28. **The checks on a long dragon.** One skin, four feet on the ground and the mirror match (99%)
    pass. Deep Detail scores 25 to 50 and the inside eye measures too little, as on the fire
    dragon (lessons 17 and 18): use them to find a part in the wrong place, not as a pass or fail.

## Rigging and blocking (step 21)

29. **Bone heat beat skin weights built from the parts.** The template knows which part each bit of
    skin came from, so the first weights followed only each part's own bones. On the test poses
    the seams between parts jumped bone sets inside a few centimetres and tore: wings spread 33.7x
    stretch (heat 6.0x), neck turned 12.3x (heat 3.2x), tail curled 8.2x (heat 1.6x). Blender's
    automatic weights (bone heat) work on these one-piece skins, leave no vertex empty and take
    about 50 s for the fire dragon and 100 s for the storm dragon. Heat is the default.
30. **Don't patch heat with part weights.** Heat with part weights pasted over the head and horns,
    smoothed and cut to four bones a vertex, made the wings and the neck worse again (neck 12.4x).
    Mixing two methods made new seams. Keep heat exactly as Blender makes it.
31. **Measure a rig on extreme poses, not on the rest pose.** `openblendeye/skin_check.py` compares
    each edge and triangle with the rest skin (stretch, squash, collapsed triangles), counts skin
    crossing itself, and names the bone that owns each problem. Every choice in 29 to 33 was made on
    those numbers and on the heatmap pictures (red stretch, blue squash, magenta crossing).
32. **Spline IK twisted the long body.** A Bezier curve through the spine's control points, each on
    a hook empty, gave the right curve (1.6 cm off at rest), but Blender rolled the bones as the
    curve bent: a sideways S-wave turned the back half belly-up and the hind legs pointed at the sky.
    The long dragon is now posed by laying its chain along a path (`pose_dragon.path_pose`): each
    joint is where a sphere of the bone's length meets the path, so bones keep their length, and
    each bone turns the shortest way from where its parent's turn left it, so a curve in one plane
    never rolls the body. Rest error 0.5 mm. The path can be any curve and need not be measured
    by arc length.
33. **Dual quaternion skinning didn't help.** It keeps volume at a bend, but on both dragons it
    stretched as much or more (S-wave 6.7x against 5.7x, coil 3.5x against 3.4x, neck 3.4x against
    3.2x). The skins stay on linear blending.
34. **Never name a script inspect.py next to bpy.** Python found it before the standard library's
    inspect, and Blender aborted while loading ("InitGoogleLogging() twice"). Scratch scripts live
    in their own folder with plain names.
35. **Find each IK pole angle by search.** The right pole angle depends on how the bones were rolled;
    a sweep in 2 degree steps, then 0.25 degree steps, finds the angle that leaves the leg where it
    was built (front legs -173 and 173 degrees, hind legs 0; under 1 mm off).
36. **What a gray skin can't do yet.** The mouth is closed and fused, so opening the jaw stretches the
    lip skin 7 to 9 times; the wing membrane was built half folded and narrow, so fanning it open
    stretches it up to 6 to 8 times and its thin layers cross (about 6,000 triangle pairs with the
    wings spread, 8,900 folded); a deep crouch pushes the thighs into the tail. All three need
    modeling, not rigging: an open mouth, a membrane built open, room between thigh and tail.
37. **A long body's tight bends stretch at the shoulders.** A coil or a tight S-wave stretches the
    skin 3.4x and 5.7x where the neck meets the front legs (S03) and in mid-body. A gentle wave
    (the hover) stays under 2.1x with no crossing beyond the legs' own.
38. **Pose with the rig at the origin, then place it.** The pose tools speak in world directions
    ("aim the wing out and up"), so the key poses are made with each rig at the origin and facing
    its own way, recorded, and only then is the rig moved into the scene and turned.
39. **Keep each key's quaternion on the same side as the key before.** A bone's rotation read back
    from a pose can come out as q or -q; keyed as is, Blender turns the bone the long way round
    between keys. Flip it when its dot product with the last key is negative.
40. **Plant feet by measuring the skin, not the bones.** With the IK handles on the plateau the feet
    still sank 2 to 3 cm as the body crouched: the wrist pads and claws belong to the forearm and
    dip as the leg folds. Each standing key now reads the posed skin of each foot (foot, toes and
    the two bones above) and lifts that IK handle until the lowest point is 5 mm up. Feet stay 0.6
    to 1.2 cm above the rock, the rock is 5 mm under the drawn ground so touching never counts as
    crossing, and the motion eye finds no sliding.
41. **Tip the body, lift the tail.** Tipping the chest down and crouching swung the tail 15 cm into
    the rock (the collide eye found it). Each standing key lifts Tail1 by the tip and the crouch.
42. **The collide eye can't take a million-edge skin.** It samples points along every edge and ran
    the machine out of memory (16 GB). Cut each mesh to the part near the contact first (the skin
    below 0.6 m, the rock's top) and the check takes seconds.
43. **A floating dragon needs the camera below it.** With the camera above the storm dragon it sat
    on the cloud sea's horizon and read as standing on the clouds. From a camera 2.5 m below the
    plateau it floats against the sky.
44. **Count feet by rig.** Both rigs have bones named Front_Foot.L; the motion eye took the hovering
    storm dragon's feet as feet near the plateau's height and reported false slides. Feet can now
    be named as Rig:Bone.

## Mouths and wings that move (step 22)

45. **A one-piece skin has no mouth.** The voxel remesh fused the skull and jaw tubes, so opening the
    jaw pulled the skin between them up to 7.6x (fire) and 6.0x (storm). Rig weights can't fix a
    mouth that isn't there; `models/fix_dragon_rig.py` cuts one. The cut follows the lip line, the
    groove where the template's skull and jaw meet, worked out from `dragon.head`'s own formulas,
    so it needs no guessing on the skin. Points used by faces above and below the line are split in
    two; the copies under the line go with the jaw.
46. **Put the mouth's corners at the hinge, and keep the neck's share.** With the corners too far
    forward the slit stopped in the middle of the cheek and tore there (31x in a roar). Two more
    tears came from the weights: points whose part label said Body but which Head and Jaw held (the
    neck's skin runs into the head's side) broke the cut in two, and giving the head's skin all to
    Head or Jaw took the neck's share away, so turning the neck tore the seam (10.7x). The cut now
    takes any point Head and Jaw hold more than half of, only Head's and Jaw's shares are moved,
    and the slit opens in from its corners over 6% of the head's length (7.1x at the corners
    before that).
47. **A mouth lining unfolds; build it so its edges don't cross the fold.** Each lip point gets a
    ring of points into the head and back out to its lower twin. While the mouth is shut the ring
    is folded flat, so its points are spaced evenly along it and there is an odd number, one at the
    deepest point. Spaced the other way, the edges across the fold were a millimetre long shut and
    17 cm open, which read as an 18x tear. Each ring goes half way back to the corners: a fixed
    depth sent every ring near the corners to one point, a fan of slivers that shaded as streaks.
    The lining's faces wind the same way as the upper lip's skin; random winding showed dark ribs.
48. **Ease the lip off the voxel staircase.** The cut follows the remesh's 12 mm voxels in steps.
    The lip points are eased along the lip, then put on the lip line, so the lip reads as one line
    and the lining doesn't pleat at each step.
49. **The skin check measures nothing shorter than a millimetre.** Edges shorter than 1 mm (in the
    lining while the mouth is shut) count as 1 mm, so half a millimetre of movement doesn't read as
    a 30x tear. Pairs that already cross at rest, and pairs at a joint (points marked "joint": the
    lining, a membrane's edge where it sits into its finger), are counted apart from real faults.
50. **The membrane was a slab; build it again as a sheet.** The remesh fused the 3 cm membrane into
    two faces welded to the fingers and the flank, and bone heat weighted the two faces differently,
    so a spread wing stretched 6.0x and its faces passed through each other (about 7,400 triangle
    pairs). The fingers and membranes are now cut out and built again from the template's panels:
    fingers as tubes, each membrane one sheet with its thickness added on both faces. A sheet point a
    share v of the way between two fingers takes (1 - v) of one finger's bones and v of the other's,
    the same on both faces, so it fans like a hand's web. Wings spread now stretch 2.8x, and that is
    the fan opening near the knuckle: the template's rest wing is half folded (13 degrees between
    the first fingers, 37 when spread). Crossings away from the joints fell to 883.
51. **Bone heat tied the hips to the last finger.** The last finger lies along the flank, so heat gave
    the hips its weight and spreading the wing pulled them 2.9x. Finger weights are taken off the
    body, and wing weights fade out within 35 cm of the shoulder. The holes left where the wing was
    cut out are zipped shut by clipping the ear with the shortest diagonal; filling them with a fan
    made webs.
52. **Write weights finely.** Saved in steps of 1/250, the long dragon's coil moved points blended
    between far-apart spine bones by millimetres and its worst stretch rose from 3.4x to 4.1x.
    Weights are now saved in steps of 1/10000, and the poses the fix doesn't touch score as before.
53. **A beard hangs from the jaw, not from the throat.** Giving the beard all to Jaw tore the throat
    where it meets the neck (150x on a neck turn). Only the head's share moves to the jaw.

## The clash: two dragons fighting (step 23)

54. **A long dragon flies as a trail.** Posing each of the storm dragon's 28 spine bones by hand for
    a fight is hopeless. Its head flies a path through a few waypoints and every point of the body
    sits on the same path, a fixed distance behind the head, the way a kite's tail follows it. On
    top: a whole-body shift for being knocked back, a neck lunge that fades out within 3.2 m for a
    bite, a tail flick that fades in over the last 3.5 m, and a slow sideways wave. A dive, a loop
    or a whip round is then just a path, and the body can never kink.
55. **Fly the winged dragon about its centre of gravity.** Pose it in its own rest frame (wings,
    neck, tail, tucked legs), then turn the whole rig about the COG for yaw, pitch and roll and move
    it so the COG sits on the planned point. Turning about the root (between the feet) swings the
    body through metres for a few degrees. A standing rig flies upright with its legs hanging; pitch
    it forward 18 degrees and tuck the legs, or it looks like it is sitting in the air.
56. **Make a hit touch by sliding along the line of the blow.** Planned positions are never exact:
    the claw stops 3 m short or passes through. At each hit, find the striker's point nearest the
    target and move the whole fire dragon along that line until the skins are 2 cm apart (march,
    then halve the step). Marching along the line between the two bodies' centres never touched:
    it moved the claw 3 m and still missed by 79 cm. Use about 25,000 of the skin's points, not all.
57. **A hit's move covers only the frames near it.** Moving every key within 10 frames before and 5
    after by the hit's move made neighbouring hits move the same keys and left a 6 m jump between
    two of them (53 m/s). Now each hit moves the keys from 6 frames before to 3 after, and every key
    between two hits takes a blend of the two moves by time, so the dragon travels from one blow to
    the next. A big move (3 to 4 m) still means the plan was off; put it back into the plan.
58. **The solver follows the target.** Lowering the storm dragon's dive to pass further under the
    fire dragon made the tail hit pull the fire dragon down further (3.5 m to 4.2 m), back into the
    dive. When a crossing comes from a pose, fix the pose: the fire dragon's head was bent down into
    the passing body, and rearing it back removed the crossing.
59. **Check every shown frame for the two skins crossing.** Build a BVH tree of each posed skin and
    count overlapping triangle pairs on each drawing; where they cross, push the fire dragon out
    along the average direction from the storm's nearest points and key it again. A push of more
    than about 0.5 m shows as a pop, so treat a big push as a sign to change the plan.
60. **Key a long chain on every frame.** The storm dragon keyed every other frame with linear
    interpolation looked fine on the frames shown, but on the in-between frames its rotations,
    added up down 28 bones, threw the tail 7 m off the path. The motion eye found it; keying every
    frame costs a few seconds.
61. **On twos for the fight, and frame the cut, not the scene.** Rendering every second frame and
    holding each for two reads as a punchier fight and halves the render. Hits must land on a frame
    that is shown (odd frames here). Each hit gets two cameras, a wind-up and a strike, aimed at the
    contact point, placed by angle and distance from it; check each camera against the rock (one
    sat inside the peak) and keep 9 to 13 m back, or a wing fills the frame.

## The finish: the roar, the strike and the fall (step 24)

62. **Carry on from the saved file, don't build the film again.** Beat 3 opens beat 2's
    `dragon_fight.blend`, takes each rig's action off while it poses at the origin (so the saved keys
    don't pull the bones back on every update), puts the action back and keys only the new frames.
    The earlier beats stay exactly as they were, and the build takes 15 seconds instead of the
    40 minutes a rebuild of beats 1 and 2 would.
63. **A trail that climbs straight up hangs the body like a rope.** The first roar had the long
    dragon's head rise straight up: the neck became a pole, and when it later flew on, the body
    climbed that same vertical column, so it looked as if it hung from its head. Rise at about 55
    degrees while moving forward and the rear-up reads, and the body follows a curve it can glide on.
64. **Check which way a turn goes from the side and the front, not from the shot camera.** Seen
    from the low shot camera, the head turned -40 degrees looked level, so the sign was flipped,
    and that pointed the snout down. Two plain renders, one side on and one from the front, showed
    at once that negative lifts the storm dragon's snout. A low angle flattens up and down.
65. **Slow motion means slow wings.** Wing beats keyed 5 frames apart drove the wing tips to 35 m/s
    in a shot that is meant to be slow; at 7 frames a stroke they drop by half. The first key in the
    air also matters: right after the spring, a down-stroke at 2.3 m above the rock put the wing
    tips into the plateau (18 crossing pairs). Leave the rock with the wings up.
66. **Fall away from the rock.** The peak's faces widen with depth (about 8 m out at the cloud
    sea), so a straight drop from the middle of the gap meets the slope. Keep the forward speed from
    the charge: the body drifts about 10 m further out as it falls and passes the faces at 4.6 m or
    more (a 7 m drift left only 1.8 m and read as falling down the face). Measure the closest pass to the
    rock on every frame of the fall.
67. **Film a fall side on.** From behind, a dragon falling toward the camera drops straight down the
    screen in front of the peak and reads as landing at its foot. From the side, the drift away from
    the rock shows, and the storm dragon gliding the other way to the peak gives the shot its shape.
68. **Find out what a streak is before fixing it.** Thin vertical lines under the falling dragon
    looked like stretched skin. No skin edge was longer than 37 cm; hiding the clouds made the lines
    go away. They are Workbench's shadows on the cloud sheet, a preview artefact, not the rig.


## Polishing the motion (step 26)

69. **Look for the tool inside Blender first.** The free add-on for smoothing animation curves,
    AnimAide, is a set of sliders for a person at the Graph Editor, and its best ideas went into
    Blender itself: since 4.0 the Graph Editor has Smooth > Butterworth, a proper low-pass filter.
    It runs headless too, once a screen area is turned into a Graph Editor for the call. Our own
    part is a thin wrapper (`openblendeye/curve_polish.py`): pick the curves and the frames to hold,
    run the filter, keep quaternions whole, and measure.
70. **A filter needs a key on every frame.** Butterworth treats each key as one sample in time. On
    keys 4 to 8 frames apart it bent the fire dragon's path by up to 4 m. Put a key on every frame
    first, and check the count: `keyframe_points.insert` with the REPLACE option only replaces keys
    that are there and adds none, so the first bake changed nothing and said nothing.
71. **Turn quaternions to one side before smoothing, not only after.** A quaternion and its
    negative are the same turn, so a curve can flip sign between two frames and still look right.
    Smooth it channel by channel across that flip and the bone spins through everything in
    between. Make each key agree in sign with the one before, then smooth, then make them unit
    length again.
72. **Don't pin a hit frame while smoothing around it.** Holding the hit frames exactly and
    smoothing their neighbours made each hit a kink of its own (15 to 18 cm pops at the tail hits).
    Smooth everything, then fit the contact again, with the move eased over the frames around the
    hit.
73. **Contact and separation pull against each other near a hit.** Fitting a hit moves the fire
    dragon toward the storm dragon; the frame before can then cross, and pushing that frame apart
    opens the hit again. Do them in rounds, hits then pushes, each round only around what changed,
    until both hold (three rounds here), then a last pass for the hits (lesson 79).
74. **A chain fitted to a path can't be smoothed bone by bone.** Each of the storm dragon's 28
    spine bones is fitted to its path on every frame. Their own turns jump about from frame to
    frame while the body as a whole moves smoothly, because the jumps cancel along the chain.
    Smoothing each bone's curve on its own broke the cancelling and the body wobbled by 1.5 m a
    frame. Smooth where the joints are in the world, then lay the spine back along them.
75. **Smooth a roll as an angle.** The storm dragon's neck rolled about its own length by up to 90
    degrees in one frame, which swung the head and threw the whiskers 4.6 m. Averaging the
    sideways direction of a fast roll passes through nothing and snaps back. Measure the roll as an
    angle from a frame carried along without turning, unwrap it, filter it, and turn it back.
76. **Down-strokes that hang the wings straight down read as folded wings.** In the blocking every
    down-stroke dropped the wings to point at the ground, edge on to most cameras, so in flight the
    fire dragon looked as if it had tucked them away. Stopping the stroke level or a little below
    (and keeping the fingers spread) reads as flying.
77. **Turn cameras the short way round.** A look-at gives angles between -180 and 180; a key at
    -170 after one at 170 makes the camera spin the long way between them. Unwrap the camera's
    angles after keying. Also name the subjects when a file is saved on a frame where they are
    hidden, or a check picks the rock instead.
78. **A Graph Editor tool works on every selected key it can see, not only yours.** New keys come
    in selected, and our wrapper showed all objects in the Graph Editor, so the first full run also
    smoothed the flurry cameras' shake keys: on the hit frames the cameras turned 30 degrees off and
    both dragons left the frame. The shot check caught it (it said "off screen" in seven hit shots
    that were fine before). Show only the object being smoothed and clear every key in every action
    before selecting, and test it: the curve_polish test now keys a camera with a hard shake and
    checks that smoothing the rig leaves it exactly as it was.
79. **Let the hits have the last word, but only as much as stays clean.** After the rounds of hit
    fits and pushes, the last pushes had pulled two blows off target again (the tail swipe 25 cm,
    the clash 27 cm). A finishing pass takes each blow that misses by more than 4 cm and moves it the
    largest share of the full fit that leaves no crossing on any frame of its window, trying a few
    window widths. The tail swipe and the clash went back to 1.3 and 0.9 cm with no pass-through.
80. **A shot that opens on its first key starts from rest.** Shot 2 opens on the fire dragon
    already gliding in, but its first key eased out like a start, so the body crept 16 cm on the
    first frame and then jumped to 48 cm a frame. Put the first frame on the line of the next two
    and the shot opens at full speed.
81. **Let the rig lay out the scales.** A general unwrap cuts a creature into pieces of different
    sizes turned every which way, and scales follow the pieces. A UV made from the bone chains (u
    along the chain in metres, v round the body as angle times a smoothed radius) keeps every scale
    the same size and pointing down the body, with the seam hidden under the belly. Use a smoothed
    radius per point, not per face: a per-face radius broke the UV into 52,000 islands.
82. **Smooth the length coordinate a long way.** Where the neck bends sharply into the head, all
    the skin on the outside of the bend projects onto the joint and gets one u, so the scales there
    stretch into stripes. A few smoothing passes don't reach far enough; 200 passes (a sparse matrix
    makes them take a second) spread the joint out. It still shows a little behind the skull.
83. **Minimum Stretch only solves islands that open flat.** On the dragons' long islands with
    slits and loops of seam it gave up on 93% of the faces and left them flat; conformal (LSCM)
    then Smart Project catch the rest. Count the flat faces after every unwrap instead of trusting it.
84. **After edit mode, fetch layers again.** Toggling edit mode rebuilds a mesh's layers; a UV layer
    kept from before is a dead pointer, and setting it crashed Blender outright (a malloc of
    4 exabytes), not with a Python error. Look it up by name after every mode switch.
85. **Hair has to be a hair object.** Curves made by Geometry Nodes on a mesh object render as
    legacy curves, which draw nothing without a bevel: 64,000 strands, an empty picture. On a Curves
    (hair) object the same tree renders as hair in Cycles and EEVEE.
86. **Scatter fur in the rest pose.** Points scattered on the moving mesh shift every frame (face
    areas change as it bends), so the fur would crawl. Scatter on the rest positions, then carry
    each root to its spot on the deformed skin and grow it along the flow there.
87. **Bright studio light turns red into pink.** With a bright gray world and strong suns, AgX
    pulled the fire dragon's reds to pastel pink and orange, and glow strengths that looked right
    alone washed everything out. Light the check renders at the level of the sheet, keep the base
    colours' green and blue low (a crimson in linear is about 0.55, 0.03, 0.01) and let the cracks
    glow in a few places only.
88. **Prove "look only" with the scene diff.** After a look pass, the diff against the motion file
    must list only new objects, materials and the cleaned mesh: no keys, bones, cameras or markers.
    It did, so the motion is untouched by construction, not by hope.
89. **An outline score is not a look score.** Outlines matched 80 to 90% while the dragons looked
    about 20% like their sheets. Spikes, scale shape, colour and surface detail all live inside the
    outline. Show the outline, but don't count it toward "looks like".
90. **Every score needs a zero and a ruler.** Our raw score of 51 sounded like "half right" until the
    other dragon's painting of the same part scored about 40. Score a known-bad thing next to ours (here:
    another character in the same style) and report how far ours has come from it: 20% and 18%.
91. **Cut renders by their alpha, never by colour.** A gray clay dragon on a gray backdrop can't be
    cut by colour. Render with a transparent film and use the alpha; cut only the painting by its
    known flat backdrop.
92. **Use a likeness model trained on people's answers.** Plain DINO or CLIP distances say how alike
    two images are to a network; DreamSim was tuned on human choices. With it the totals came out in
    the order a person would put them (sheet > blurred sheet > ours > gray clay) on every part.
93. **When a model hub is blocked, look inside the checkpoint you can get.** torch.hub's DINO was out
    of reach from the cloud, but DreamSim's own release zip carries the DINO weights; building the
    network and loading them gave the same model without the hub.
94. **The look check scores the light too.** Fire eye and scales lost all their colour points because
    the unlit renders are a third darker than the painting. Score look dev under light close to the
    sheet's, or the check blames the skin for the lighting.

## Rebuilding a head toward its sheet (step 29)

95. **Colour and silhouette pieces first, sculpting last.** Retuning the reds (+6 points) and adding
    the crown of blade spikes (+11) did more than every snout and jaw reshape together (under 1).
    The look model reads the big masses and colour before small changes of proportion.
96. **Measure the colour gap by hue, not by eye.** Our reds looked "fine" but a Lab hue histogram
    showed a quarter of our pixels sat at orange-red where the sheet is a deeper red. A small hue
    turn (0.485 on the Hue/Saturation node) gained a point; a bigger one (0.47) went pink and lost 5.
97. **A taller part changes the framing, and the framing changes the score.** Lifting the horns made
    the auto-framed views zoom out and one view mirrored in the line-up. Keep the camera rules fixed
    for before/after, and test a change that alters the outline's size on its own.
98. **A jaw can be an open cup.** The mouth's inside wasn't faces at all: the jaw and the upper head
    are open shells, so the open mouth showed the back of the belly skin. A Backfacing switch in the
    shader coloured it red without touching the mesh.
99. **Know the ceiling before chasing a number.** The sheet's own blurred copy scores 51 to 54% alike;
    60% would need a render that beats it. Score the blurred sheet first and set targets under it.
100. **Score with both nets at the checkpoints, one net in the loop.** DreamSim alone on the cloud
    gave a try's score in 2 minutes; DISTS on the Acer at checkpoints kept the final number on the
    same method as the morning's, so before and after compare fairly.
101. **Blender 5 moved sculpt settings.** The brush size lives in
    `tool_settings.sculpt.unified_paint_settings`, brushes come from the Essentials library with
    `brush.asset_activate`, and a stroke element has no `pen_flip`. Sculpt strokes need a real 3D
    view, so they run in a Blender window, not in background Blender.
102. **Detail strokes don't move a whole-head look score.** Eight Clay Strips and Inflate strokes on
    the brow, snout and cheeks changed the score by 0.0 to 0.1. Big proportion moves (snout slope,
    nose hook, jaw) gained about a point each. Block the big forms first, as artists do.
103. **Soft selection is the artist's proportion tool and it works headless.** Edit Mode grab and
    scale with proportional editing run in background Blender, so the cloud machine can reshape
    while the Acer sculpts.
104. **Separate pieces must ride along.** Teeth and spikes are their own objects; when the skin
    moves under them they poke through. Moving each piece by the skin's move at its root keeps them
    seated and keeps their shape.
105. **A shot file can hide things from a camera render.** The fight scene keys `hide_render` per
    shot and binds cameras to timeline markers, so a plain render showed a far camera and no skin.
    Lift both for a working picture and put them back after.
106. **Check that each machine's eye gives the same number.** The Acer first scored a different
    head because a view failed to render and an old picture filled in; the score script now stops
    when a view is missing.
107. **Riding along is not enough when the skin pulls away.** After the snout was lowered, a few
    tooth roots still showed above the skin. `seat` casts down from each piece to the skin and pushes
    the piece under it. Use it on teeth only: run on the crown, it shoved 23 spikes that sit on top
    of the skin on purpose.
108. **The eye can reward a fault.** The head with poking tooth roots scored 44.3; the clean one
    43.8. Look at a clay picture before trusting a gain, and report the clean number.
109. **Judge form with a form eye.** A colour eye can't see a snout get deeper; clay pictures, the
    outline, landmarks and a few ratios can. Big shape fixes that moved the colour eye by a point
    moved the form eye by eight.
110. **Prove an eye on a change you know before trusting it.** Opening the jaw past the sheet's gape
    made the form score fall again; a wrong-way snout scored lower. Only then did the loop use it.
111. **Two eyes beat one.** Scoring every in-between head with both eyes found the one step that the
    form eye was blind to and the colour eye hated (thin crown rows). Run both on each step, not only
    on the start and the end.
112. **Neat is not the same as like the sheet.** The rows were tidier, but the sheet's spikes are
    big chunky plates; the old crown, messier, looked and scored closer.
113. **Rotate about an axis you set, never the view.** In background Blender the view orientation is
    not the camera's; set the 3D cursor to the axis and rotate in cursor space.
114. **Know where the lip runs before placing teeth.** The upper lip line climbed the front of the
    nose pad, so teeth grew there and read as tusks. Cut the rim where it turns upward.
115. **Pose the view like the sheet.** The roar view had the jaw half open and the head level; raising
    the head and opening the jaw like the sheet fixed the horn and jaw angles without touching the mesh.
116. **Rebuild, don't nudge, when the base is wrong.** Rounds of small fixes on a weak head moved it
    about 1% each; one rebuild from the sheet moved it more than all of them together.
117. **Every number comes from the sheet.** Map sheet pixels to world space once (eye, nose tip, jaw
    hinge), then read stations, horn paths and spike bases as pixels. The model can then be checked
    against the sheet at any time, and anyone can see where each number came from.
118. **Check the outline before any detail.** Lay orthographic renders over the sheet's side and
    front views. Detail on a wrong outline is wasted.
119. **The jaw is its own piece from the start.** Built separately and hung on a hinge at the traced
    joint, it opens cleanly for the roar; a jaw cut out of one shell later never does.
120. **Big masses first, then merge.** Shells and clay-strip capsules joined by a voxel remesh and a
    smooth give a clean surface to carve, the same as remesh-then-sculpt in a studio.
121. **Old files hide parts in stills.** Shot markers switch cameras, animated visibility hides
    meshes and object-linked material slots override new ones; clear all three before a still
    render of an animated file.
122. **When a part does not read, look for what covers it before resizing it.** The eyes were not too
    small: a row of crown plates grew out of the socket. A close-up camera on the part finds this in
    one render.
123. **Root rows of spikes on landmarks, not on an outline that moves.** A row placed at "the skull's
    top line plus an offset" slides down wherever the outline drops (over the eye).
124. **Check a stamp's real size, not its formula.** The plate stamp made cells a third of the
    intended size because its seed density ignored the vertex spacing; measure the cells it made.
125. **Overlap is what makes scales read.** Grooves alone look like cracked tiles; a plate that rises
    toward its back edge (a shingle) reads as a scale.
126. **Parts on the jaw go on the hinge.** Spikes along the jaw line are separate from the skull's and
    hang on the same hinge as the jaw, or they float when the mouth opens.
127. **A score cannot drive a loop; a named problem can.** One number says "worse" but not what to
    turn. Each check needs a name, a direction and the knob that moves it.
128. **Measure the sheet and ours with the same code.** Then the sheet against itself scores zero, and
    every error is a real difference, not a quirk of the measure.
129. **Draw what the eye measured before trusting it.** The crown and horn measures were wrong until
    they were painted over the pictures and checked by eye.
130. **A stuck problem is information.** When a knob cannot move a measure, either the knob is wrong or
    the measure is (snout depth: the chin mark, not the jaw). That is where a person looks.
131. **The eyes see only what they were taught.** For every gap my look sees and the eyes miss, add a
    named check (face width found the narrow face at once); style and how a surface reads still need
    a person.
132. **Pick colours zone by zone, not for the whole head.** One "skin colour" number hid that the reds
    were right and the orange bands were 12 units off. A palette per zone (shadow, mid, lit, band, rim,
    ink) is what a painter mixes, and what a loop can move.
133. **Paint is not what the camera sees.** Light and cavity shading change every colour, so the paint
    is tuned from the render: pick the render, move the paint by the gap, render again.
134. **A pencil sketch of both pictures shows the drawing.** Grey plus colour-dodge turns the sheet and
    the render into line drawings; then "too geometric" becomes a number (how much of the outline's
    bending sits in hard corners).
135. **Pose for the picture you compare against.** A roar with only the jaw dropping hangs the teeth
    down the throat; the sheet throws the head back. Same angle between the jaws, a different read.
136. **Paint in the rest pose.** Paint that reads world positions must run before any pose, or it is
    cut on the posed mesh (the jaw's lip band was cut on the opened jaw for two steps).
137. **A measure that jumps is a fragile measure.** Crown height jumped between 0.5 and 4 on near-equal
    renders; check a flag by eye before turning a knob on it.
138. **A baby reads from the legs, not only the head.** The first whole build had an adult head on a
    long neck and still read young from the front: the chest sat twice as high off the ground as the
    sheet's. Measure the belly clearance in the front view.
139. **One knob can't satisfy two drawings that disagree.** The sheet's front view hangs the chest
    lower than its side view does. Split the difference and say so; don't chase one view.
140. **Refit the camera after a rebuild.** A view angle fitted to the old model's landmarks was 18
    degrees off for the new body; an outline sweep found it in seconds (overlap 57 to 71).
141. **The look nets plateau before the build is right.** After the second build the colour eye moved
    under 2 points while the proportion eye went 66 to 86 and the palette 54 to 61. Keep every eye.
142. **Sample the colour zones on the whole body, not only the head.** The picker found the wings 23%
    orange against the sheet's 1% from behind; my own look had called them "a bit light".
143. **Lofts and blobs build mass, not muscle.** Bigger muscle balls read as a gorilla, then as two
    round pecs; the sheet's power is in crevices and round shoulders, which needs sculpted forms or a
    shading eye, not bigger spheres.
144. **Draw the model into the sheet's own frame before trusting any score.** The look-alike pairs fit
    each cut-out to its own box, so a long wing shifts everything else; the trace overlay (same ruler,
    no fitting) showed in one picture that the horns were twice too long and the chest stuck 0.2 m out.
145. **A pot belly is a cross-section problem, not a size problem.** Shrinking the chest did nothing;
    the barrel came from round torso stations (widest at mid-height) and a fat neck root. Two rows of
    stations (wide back, narrow breastbone) gave the V the sheet has.
146. **A cookie-cutter trim is a crutch.** Carving clay by the sheet's outline matched the outline but
    left flat slabs on round shoulders. Once the masses were right, trim off scored the same or better.
    The trim stays as a tool, off by default; the overlay is what guides the masses.
147. **Muscle must not scale with the limb.** muscle x leg multiplied into 1.2 m slabs. Muscle now
    grows with the square root-ish of the limb (s ** 0.6).
148. **Look up close every round.** At whole-body size the eyes saw nothing of a smiling mouth, a dog's
    round nose, ram-ringed horns, stair-stepped belly plates or floating crumbs; close-ups showed all five.
149. **Never get "dorsal" by turning the tangent 90 degrees.** Where the spine curve doubled back (the
    neck root sat ahead of the first torso stations), the turn flipped: crest spikes grew out of the
    belly, then out of the chest. Dorsal is now "up and a little back" made square to the spine, and
    the spine skips torso stations that sit under the neck.
150. **A plate strip has a width, not an angle.** Seen from a spine point far behind, "within 37 degrees
    of straight down" covered the whole front of the chest: a round orange lamp. On the chest and belly
    the plates are now a strip of fixed width (0.2 m half-width), as painted on the sheet.
151. **The painter's key light is part of the paint.** The colour picker said dark 0.09 against the
    sheet's 0.21 and highlights at half. Darkening undersides and lighting up-facing tops (a shape
    term, not a lamp) raised the picker from 61.9 to 65.
152. **Big flat planes are polytopes, not chisels.** A bounded chisel on a round form leaves a ring at
    its rim (a "bear ear"); a soft falloff makes more rings. A convex block of planes gives the edge
    and no rim.
153. **A polytope must be closed on every side.** One missing end plane and the block runs off across
    the skull as a slab: the first brow ledge made a helmet.
154. **Seams belong where masses meet the body.** Seams between muscles of one limb drew oval rings on
    the thigh at the size the whole dragon is seen; limb against body only keeps the legs as forms
    without making them read as armour panels.
155. **Wing membranes sag down, and the free edge curves in between fingers.** Flat panels read as
    paper; a downward bag, a deeper scallop (0.27) and thicker finger bones read as a dragon's wing at
    any size.
156. **The overlay corrects the eye's spike sizes.** The crest count came from the sheet, but the
    overlay showed the tail saw standing above the sheet's outline; 35% lower put it on the line.
157. **Know where the method stops.** After round 2 every eye moves by about a point per round. The
    sheet's look comes from sculpted detail (striated muscle, layered scale relief) and painted light;
    primitives plus a procedural shader approach it but don't reach it.
158. **A muscle reads by its belly, not its fibres.** Fibre grooves 18 mm deep painted as dark slashes
    (scars); a full belly pinched at the ends, with fibres a third as deep, read as muscle and lifted the
    lines eye from 65 to 71.
159. **Relief beats bump at a distance.** True displacement of the scale pattern on a subdivided mesh
    gives the hide small shadows and highlights that the painted scales never had.
160. **The face's width in the front view is the frills.** Fanning the cheek frills out sideways (not
    back) gave the sheet's spiky, wide dragon face from the front without widening the skull.
161. **Long claws must follow the ground.** At 1.5x the claws hooked down through the floor in the
    overlay and the leg eyes measured claws as thin legs; kept at 1x.

162. **Detail must sit on the skin, not at a fixed offset.** Knots, tendons and spurs placed at fixed
    distances from the bone vanished inside the thick bone tubes (labels showed them absent). Marching
    from the bone to the current skin (`anatomy.on_skin`) puts every detail where it shows.
163. **Thin shapes are meshes, not voxels.** Spur cones thinner than two voxels melted away in the clay;
    built as mesh blades beside the clay, they stay sharp.
164. **A tapered wrist can read as a thin leg.** Full big-cat wrist taper made the leg eye call the legs
    31% too thin, because it measures near the foot. A light taper (0.3) keeps the cat look and the bulk.
165. **Warm painted light can overshoot the palette.** A warm key and orange bounce lifted the picker
    and lines eyes but made the whole skin 25% more yellow than the sheet; a whiter key with a warm rim
    keeps the painted look without pushing the colour off.
166. **The sheet's frills are a ragged fringe, not a fan.** Short jagged spikes hugging the cheek and jaw
    match the sheet's face from the front better than fanned rows (this replaces lesson 160).
167. **Belly plates need steps, not stripes.** A stepped shingle profile from the plate pattern
    (`sculpt.plate_pass`) gives each plate a lit edge and a shadow under it, as in the sheet.
168. **Opening the wings alone is not the sheet's pose.** Rotating the wings forward made the front view
    broad like the sheet, but they hung wide and low and the outline fell 6 points; the sheet's wings are
    raised and opened together, so the wing pose needs lift, not swing alone.
169. **Look at the closeups, not only the scores.** At step 40 the eyes rose and the whole views looked
    fine, but the closeups showed a smooth orange balloon of a chest and three holes in each hind thigh.
    No eye measured either; both are the kind of flaw that spoils a first look.
170. **Pattern coordinates must follow the surface they pattern.** Belly plates spaced along the spine
    went flat wherever the skin was far from the spine (the chest). Rays from the spine bunched on the
    chest and drew a maze; the mesh's own centre profile (a plane cut) gave clean bands.
171. **Find a defect's cause before fixing it.** The thigh holes were not the creases (creases off,
    still there), not the scale relief (relief off, still there), and not the knots alone: they were
    pockets where three masses met over the thinner bone, and the crevice paint blackened them. A Fill
    brush softened the pockets; halving the crevice darkening took the rest.
172. **Small things get small brushes.** Fibre grooves made for big muscles met at the ends of a small
    knot and dug a pit; knots stay out of the fibre and crease strokes.
173. **A pattern that follows the body needs the body's own coordinates.** Scales laid in world space
    or on Voronoi cells swirl; scales laid along the spine and along each bone chain run the way the
    sheet paints them. Where two families meet (shoulder, hip), blend over a band.
174. **Extend a chain past its ends before projecting onto it.** Clamping the nearest point to the
    chain's end made every vertex of the round shoulder ball share one "along" value, and the scales
    fanned into thin stripes. A chain extended by a metre each way gave the ball proper rows.
175. **Make shape and paint from one number.** The scale lattice gives height, seam, rim and tone at
    once; the carved seam and the painted seam can never drift apart.
176. **New relief changes the colour.** Real domes catch more of the light than flat paint, and the
    side view came out 14% brighter than the sheet, so the colour eye fell even though the picture
    looked better. Measure the brightness against the sheet after any shape change, then repaint.
177. **Put a pose change where the rebuild keeps it.** A brush stroke on a finished mesh is gone at the
    next build; a change in the trace stays. Use the live hand for what the build cannot describe.
178. **Keep the eye cameras fixed; give people their own camera.** The eye views are a ruler, so they
    stay. A beauty pass with its own framing, lens, light and tone mapping is for showing the work, and
    must not be scored against old numbers.
179. **Reuse the best part instead of rebuilding it.** The clay body's head was a weak copy of a head we
    had already traced well at step 35. Grafting that head in (as a distance field in the same clay, so
    the join melts) beat any amount of nudging the old wedge.
180. **Place a graft by landmarks, then check the outline.** Two eyes and a nose gave the scale (0.62);
    a silhouette fit on the head alone gave 0.58 to 0.60. A first fit that let the source's neck mane
    vote fitted the mane, not the head, and hit its limits: score only the region that should match.
181. **A part that suits one size can look wrong at another.** The step 35 frills were right on a head
    seen alone and read as a lion's mane on the bigger whole dragon. Shrinking them toward their roots
    kept the sheet's fan without the mane.
182. **Find which layer makes a texture before changing it.** The rough snout was not the grafted
    relief (weakening it changed little); it was the body shader's Voronoi scale displacement still
    running under the head paint. Masking it out by the graft weight gave the sheet's smooth snout.
183. **Measure a part in its whole.** The head was scored alone at step 35; on the whole dragon it needs
    its own camera around the eye, on the finished model, so a better head is not hidden inside a
    whole-body score where it is a few percent of the pixels.
184. **Check that a part you built is actually visible.** The step 36 to 42 crest had neck spikes all
    along, but every one was buried in the shoulders: the march from the spine "up and back" ran
    through the withers before it found skin. Listing each spike's position against the outline found
    it in a minute; no eye had flagged it because the sheet's neck outline was matched by the hump.
185. **Place spikes from the shape they sit on.** On the neck, the trace's own oval stations give the
    skin directly (centre plus the oval's radius in the spike's direction); a march from a spine that
    passes other masses can come out anywhere.
186. **Side rows that point sideways change the front view.** A mane only reads wide from the front if
    its side plates splay out past the neck's outline; swept straight back, they hide behind the neck.
187. **Mind what else lives at that spot.** The first side rows down the back sat at the wing roots'
    width and vanished into the wing attach; closer to the spine they show between the wings.
188. **Split the recipe from the creature.** The fire dragon's steps were sound but lived in one
    script with fire numbers inside every function. Putting the order in a runner and the numbers in
    a plan file let the storm dragon go through the same steps in a day; what still had to be written
    was the parts the fire dragon never had (fur, antlers, whiskers, streaks), each as a kit.
189. **Painted marks fool a colour trace.** The storm sheet's white lightning streaks sit on the blue
    hide, so a ray that stopped at the first non-blue pixel measured the neck half as thick as drawn.
    Letting the ray step over short pale gaps fixed it; check the trace overlay before blocking.
190. **Tell each part of the trace which way is up.** On an S-neck the back faces the tail, not the
    sky; one "up" for the whole body measured the neck sideways. A hint per spine point fixed it.
191. **Trimming to the outline needs the panels to line up.** The step 37 outline trim shaved the
    storm's legs because its side and front panels are drawn at slightly different scales. Off, the
    outline eye went up, not down.
192. **More fur is not closer to the sheet.** Doubling mane, ruff and beard raised the outline score
    a little but buried the face and turned the back into a white blob; the sheet's fur is a ridge, a
    ruff and a small goatee. Look at the picture, not only the number.
193. **Know what a check measures before chasing it.** The "chest too high" check counts the gap under
    the chest in fixed columns. On the storm sheet a long chest tuft fills that gap; lowering the body
    to close it made stumpy legs. A check built for one creature can mislead on another.
194. **Heavy cat muscles do not suit every leg.** The lion-style forearm swell that gave the fire
    dragon power made the storm's short legs bunch into stubs; a slimmer leg with bigger toes read
    closer to its sheet, and the proportion eye agreed (78.9 to 83.7).
195. **Build only what the cameras see.** The set is one peak, a sister spire across the gap and far
    peaks as flat cut-outs in the haze; ten cameras never see the back of the peak, so it has none.
196. **A hidden object can still show.** The old rigged dragon meshes had render visibility off but
    Cycles still drew them as white, unpainted copies in the old fight poses. Deleting them from the
    set file fixed it; the fight file keeps them for the rig refit. Check a still for shapes you did
    not place before trusting any score.
197. **Stacked prisms read as a tower.** Blocks of the same height with flat tops made the peak look
    like a stack of plates with poles on top. A summit that tapers over a long height, wider spires
    and a broad base read as one mountain; keep the flat top only where something lands.
198. **Light the storm, do not just darken it.** Turning everything dark made the storm dragon vanish
    into its sky. A cool key light from above plus a lighter storm sky kept the mood and the outline.
199. **Size sky features in metres.** Making the spiral deck bigger also made its clear eye bigger,
    so the roar shot looked straight up through the hole at plain haze. The eye and the cloud detail
    now take metres from the plan.
200. **A lightning bolt is a fork, not a tube.** A thick, gently bent tube read as a white pole; split
    the line by midpoint displacement, thin it toward the end and add a few side forks.
201. **Let the frame picker serve the story, and know when to overrule it.** Picking the frame where
    both dragons sit best fixed most shots, but on the last shot it chose the moment the falling fire
    dragon leaves the frame. The storyboard wants both in view before the pull back, so the plan fixes
    that frame and accepts a lower eye score there.


## Rigging the locked dragons again and moving the fight onto them (step 46)

202. **Bone heat needs a closed skin, and it fails quietly.** The fire dragon's clay body is an open
    shell with loose pieces; its voxel proxy fell apart into 947 bits, Blender's heat solver found no
    solution and every weight stayed zero, with only a one-line warning. After any automatic skinning,
    count the points with no weight before posing anything.
203. **Weights from region marks need smoothing across the seams.** Letting a leg point follow only
    its own leg and a body point only the spine is right inside each region and tears where they meet.
    Work out the weights on an even sample of the skin, smooth them over neighbouring samples, then
    hand every point the weights of its nearest samples. Cut the mouth after smoothing, or the upper lip
    takes some of the jaw.
204. **Move motion by world rotation change, not by copying local rotations.** The new bones have
    other lengths, rolls and parents. For each bone: new pose = old pose times old rest inverse times
    new rest. It needs no matching roll and keeps the dragon's up the same as the old one's.
205. **A shorter body on a longer path goes by arc length.** The new storm dragon is 6.8 m, the old
    rig's path 9.5 m. Lay the new spine joints along the old spine's path from the head, each bone its
    own length, and take each bone's twist from the old bone at the same distance along the path.
206. **Copied rotations lose the feet the old rig held with IK.** On longer legs the planted hind foot
    slid up to 2.7 cm a frame during the landing. Find the frames where a toe is on the ledge and nearly
    still, hold the ankle there with an IK target for those frames only, fading in and out over two
    frames. The motion eye's slides went from 70 to 16, the rest at lift-off.
207. **A set file keeps only the last exposure it rendered with.** The stills set exposure per shot
    at render time; the saved file had 0.5 everywhere, so a straight animation render lit every dusk
    shot half a stop too bright. Key each shot's exposure on the timeline before rendering a sequence.
208. **Tune a colour in the light it will be seen in.** The storm dragon's pale mane and belly read
    cream under the orange dusk sun although they read pale blue in look dev. A blue tint that grows
    with how pale a colour is, plus a small saturation lift, turned the hide blue and the mane pale
    blue without touching the shape. The first, gentle tint changed the frame by only one level in 255,
    because the warm light swamps a weak tint; judge the tint on a render of the shot itself.
209. **Edge-stretch counts overstate tears on a finely detailed clay body.** The skin check counted
    tens of thousands of stretched edges on the fire dragon in calm poses, from tiny scale and plate
    edges; close renders of the same frames showed clean skin. Use the count to find where to look,
    then look.
210. **Only a bone that lies flat can say which way is up.** A spine bone pointing straight up has no
    belly or back side to the sky, so its "upright" turn is noise. Smoothing that noise along the
    spine twisted the storm dragon's neck a full turn. Use only bones that lie flat (weight over 0.3) as
    anchors and fill in the turn between them.
211. **Put the head in the upright chain.** Righting the body without the head left the old roll on
    the head alone: mean head roll stayed 37 degrees. With the head in the chain it fell to 2 degrees.
212. **A wave on a long body needs a calm spot at each hit.** The travelling wave made the storm
    dragon look alive, but it also blurred its strikes. Ease the wave to under half on the five frames
    around each hit, so the body holds still as the blow lands.
213. **Measure a swing signed, or it reads half as big.** The first stiffness check used the plain
    angle between two bones. A tail swinging left to right through straight bends 8 degrees each way,
    but the plain angle only goes 0 to 8, so the tail still read stiff after it was loosened. The swing
    of the child bone in its parent's frame, left and right signed, measures the whole swing.
214. **Judge a shot on every frame, not on one still.** The step 46 still of the impact shot scored 96,
    but the storm dragon was out of that shot on every other frame; the roar lost the storm dragon for
    part of its length. Coverage over the whole shot found both.
215. **Check the plan too.** The launch shot scored 100 because the plan listed only the storm dragon,
    while the fire dragon crossed the middle of the frame. A dragon in view and near the action but
    missing from the plan is now a flag: the plan, not the camera, may be the thing that is wrong.
216. **Frame a tight shot on the part that matters, with room for what the bones don't show.** Framing
    the roar on the whole storm dragon made it small; framing it on the head and neck bones cut the
    horns off, because they stand well above the head bone. Frame the front half and set the box low
    in the frame.
217. **Bones can't see the set.** The over-the-shoulder camera held both dragons on every frame by the
    bone check, yet for a third of the apart shot it sat behind a rock pillar. A ray from the camera to
    each bone point against the set's rock catches it; let the camera try a few spots and keep the
    clearest before rendering anything.


218. A dragon that never looks at its foe reads as not fighting, however good the body moves. The pose eye now checks gaze: the head bone's +Y (the muzzle) against the direction to the foe, on fight frames only. The storm dragon in step 47 looked at the fire dragon on 0% of fight frames (muzzle about 120 degrees off, often pitched at the sky), because the head rides on a neck bone that stands vertical at rest. Measured, not guessed: the muzzle axis was confirmed from the head mesh (snout runs along +Y).

219. A hit only reads if the bodies touch. Step 47's impact never landed: the closest the dragons came at frame 175 was 3.0 m, and several flurry hits missed by 1 to 2.8 m. Measure the closest bone pair around each planned hit and move the whole body to meet it (a quick bump in, a sharp knock back), then turn the head to the foe again, because moving the body turns the neck. Order matters: gaze, then contact, then gaze once more. Do not smooth the knock back, or it reads as a drift.
220. A held beat is a time warp on everything, not a pose. To get the pause before a big hit, resample every animated curve in the scene (bodies, cameras, lights, materials, the sky's mood) through one local warp: slow start, then a burst into the hit. Warping only the dragons leaves the camera and the flash on the old timing.
221. A camera that sees nothing wrong in its numbers can still be inside a cloud. Keep every camera above the cloud top, and hold the line between the dragons steady while they stack vertically, or the side-of-line rule flips the camera to the far side and down through the sea.
222. Check rock against the evaluated mesh. The peak's modifiers make it much bigger than its base mesh, so a line-of-sight tree built from the base mesh said a camera saw no rock while the peak filled half its frame.
223. When a shot is too bright, switch the lights off one at a time on that frame before changing anything. The strike frame looked like the new bolt light washed the dragons; one frame with each light off showed it was the set's own flash (1 MW after a boost) and the bolt light kept their colour.
224. A fall is vertical, so a camera level with the dragons sees mostly the peak. From above, looking down at the fire dragon dropping into the cloud sea, the peak shrinks to a corner and the rising camera is the storyboard's pull back.
225. A close-up against a dark rock wall loses both dragons (brown on brown). For close and extreme shots, try heights below the dragons too: from below, the sky is behind them.
226. Impact frames can be painted from the render: the dragons from the taste eye's colour keys, the rest cut to three tones at the frame's own percentiles. Fixed tone cuts turn a dark storm frame into speckle. Dusk takes ink dragons on paper; the storm takes the negative, white dragons and bolt on ink.
227. A cut detector sees a painted impact frame as two cuts. Look for the picture coming back: if 1 to 4 frames after a "cut" the frame matches the one before it again, and the frames between look painted (most pixels in three tones, strong contrast) or flash, it is an insert over one running shot, not a cut.
228. Asking only "does it come back" is not enough: a short flurry shot that returns to a camera like the one before also comes back. The painted test is what tells them apart.
229. A flat dark frame also packs its pixels into a few values. Painted needs contrast too (ink and paper), or every moody storm frame reads as an impact frame.
230. A value break must arrive suddenly. A shot whose dragons fly out and leave open sky gets brighter step by step over four frames; that is not a flash.
231. Right after a flash the light itself fades (a bolt going out). Bring both frames to the same light before comparing: if the layout is the same, it is not a cut.
232. A flame is not a cone. One wide jagged cone reads as a paper cut-out. Several soft tubes from the mouth, each a new shape every frame, with alpha that falls off toward the edges (facing) and toward the tip, read as a plume.
233. The view transform (AgX) bleaches strong emission toward white and pink. Orange flame, sparks and embers stay orange only at low strength (about 2 to 3) with a deep, saturated colour; at 6 to 10 they read as white dashes and paper chips.
234. A shock ring is hard to sell in 3D: a solid hoop reads as a white line edge-on, and a soft shell reads as a soap bubble. A burst of hot sparks plus the painted impact frames sells the hit better.
235. A background effect must be placed through the lens. A bolt placed "in the distance" was outside every camera; project into the live camera's frame first (55 to 75% toward an edge), then push it out to its distance.
236. Reusing a set object's material can hide it: the set's bolt material is see-through unless its strike value is on. A new effect gets its own simple emission material.
237. Distant lightning reads as near and drawn when it is thick and its branches run beside the main bolt. Thin it, move it further out, and fork branches sideways and down.
238. A flash light lights everything it reaches, including thin sky bands overhead, which turn into white stripes. Keep flash lights off the sky shapes with light linking (exclude).
239. To paint an iris on a squashed eye, find where the eye looks from the head, not from the mesh. The mean normal of a closed eye points nowhere, and the thin axis of a rig-squashed eye is not where it looks; the line from the head's middle through the eye is.

## Car drift film (step 52)

240. Start a real-world object from real numbers, not from a picture: a table of real cars' length, width, height, wheelbase and tyre size gave proportion bands that the eye could hold the model to, and no one car got copied.
241. A body that is one lofted shell with its graphics drawn by distance fields (glass, lights, seams, black trim) stays smooth under subdivision and can be judged by a reflection-line (zebra) test; separate glued-on panels would not.
242. Cycles allows 64 shader closures: drive one Principled BSDF with masks instead of mixing a BSDF per region.
243. Low sun means a long way to the horizon: at 6 to 10 degrees a ridge kilometres away can hide the sun completely. Shape the far range so it opens toward the sun.
244. A camera that follows the car must be clamped above the ground under it; the first look at the side-tracking shot was two black frames from inside the hill.
245. Smoke from Points to Volume gives every puff the same density; splitting the puffs into age bands, each its own volume object with its own density, lets smoke thin as it spreads, and a slow 4D noise breaks up the sphere shapes.
246. Physics-shaped motion (speed keys integrated to distance, slide angle and line keyed by place in the bend, body roll and dive from a spring on the measured acceleration, counter-steer from the slide angle) needs no hand keys and passes its own checks; the checks then guard against keying mistakes, not against taste.
247. The wide shot is where props hide the hero: trees on the hairpin island covered the car; clear the island rather than fight the camera.
248. Geometry checks cannot see volumes: the camera eye passed the turn-in shot at 99.5 while the last 9 frames were a grey wall of smoke. My own look at the final frames caught it; the drift eye now reads the pixels inside the car's box in the rendered frames (C8 seen) so it catches the same thing next time.
249. Real-life quality starts from a written target: I read how high-end car renders and real car photos are made and turned it into a 10-point checklist (REFERENCE.md: real sky light, sun matched to it, clear coat over flakes, tyre and brake detail, worn road, haze, motion blur, depth of field, film grade, no clean CG surfaces). Every look round was judged against that list, not against the old film.
250. The Read tool shows a 16-bit PNG posterized, like an oil painting; the data itself was clean. Judge renders from an 8-bit copy, and render the final frames in 8-bit so every machine writes the same thing.
251. Most of the per-frame overhead was the smoke, not the render: the noise Detail on a volume's density drives the Cycles volume octree build every frame (Detail 10 took 20 s, Detail 3 took 12 s, constant density 4.7 s). Profile the frame before blaming samples.
252. Low-poly far mountains read as CG at once; a subdivision pass plus a crater-like displacement (Voronoi F2-F1) and a gully, rock and snow shader made them read as real range at a distance.
253. Trees built as stacked plates look like christmas cones; trees rebuilt as a trunk with drooping branch clumps per tier read as spruce, and dark gaps between clumps keep them from looking like smooth lobes close up.
254. Exposure and white balance belong to the shot, not the scene: a shaded shot needs more light and a warmer balance than the sunlit ones, keyed at each cut with constant steps.
255. Desktop Commander's read_file brings an Acer PNG to the cloud byte for byte (md5 checked), so a second machine can render final frames: pack four 1080p frames in one 2x2 PNG (about 7 MB) and split them on the cloud. A 3x3 tile (16 MB) broke the connection.
256. On the Acer at 1080p a second frame in the same Blender run, and even some single frames, passed the 3 GB guard; one Blender run per frame with 512 px tiles and persistent data off brought the peak to about 2.8 GB at the same speed.
257. The Desktop Commander read breaks the connection above about 7.2 MB (7.45 and 7.97 MB tiles failed, 7.0 and 7.2 MB passed). Lossless WebP tiles are about a quarter smaller than PNG and split back to the same pixels, and the pack script drops frames from a tile until it fits.
258. The cloud machine restarts now and then without warning, and a restart kills a long render chain in the middle. One render run per frame in a loop that skips frames already on disk survives it: after a restart the same loop is started again and goes on from the first missing frame.
259. A generator add-on beats a hand-built stand-in fast: Sapling firs replaced black cone silhouettes in one step, and it was the biggest visible jump in the car film.
260. Bake anything random once (Shakify shake, Sapling seeds) and ship the result as data; then three machines render the same film.
261. A Mantaflow smoke tuned by eye on one still can still fill the whole valley later in the shot. Check a snapshot at the start, middle and end of the effect before the full render.
262. A laptop on battery quietly cuts the GPU to a quarter of its power. Check the charger before a long render and pause on battery instead of grinding on.
263. Moving finished frames as PNG costs 1.4 GB; one near-lossless mp4 per machine costs about 40 MB and keeps the look within one or two grey levels. Send every piece through the same encode so the hand-overs match.
264. Warm highlights and slightly cool shadows read as late sun; adding contrast on top of AgX crushes the shadows.
265. A faint smoke trail in the wide shot loses the story of the drift even when every close shot is better; judge the wides on their own.
