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
